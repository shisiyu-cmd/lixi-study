"""Structured, auto-redacted runtime & diagnostics logger (in-memory ring buffer + bounded rotating JSONL).

Design goals:
- Zero secret leakage: strips Bearer tokens, lxag_/lxexp_ tokens, API keys (sk-/AIza...), passwords,
  and long numeric credentials BEFORE writing to memory or disk.
- Zero unbounded disk growth: RotatingFileHandler capped at 2 MB × 3 backups (<= 6 MB total).
- Strict tenant isolation: every request/MCP/bridge log records tenant_id when known so queries only
  expose a workspace's own events (and global system/startup entries for workspace owners).
- Safe under isolated pytest runs: derives log directory from LIXI_DESKTOP_HOME or UPLOAD_DIR parent
  so tests never pollute real desktop/backend logs.
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from threading import Lock
import traceback
from typing import Any

_RING_MAX = 600
_MAX_LOG_BYTES = 2 * 1024 * 1024
_MAX_LOG_BACKUPS = 3
_LOCK = Lock()
_RING: deque[dict[str, Any]] = deque(maxlen=_RING_MAX)
_SEQ = 0
_SUBSCRIBERS: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()

_LEVEL_RANK = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(?:api[_-]?key|secret[_-]?key|password|hashed[_-]?password|^pin$|_pin$|access[_-]?token|refresh[_-]?token|agent[_-]?token|authorization|cookie|private[_-]?key|bearer)"
)

# Redaction patterns applied to EVERY message / detail / traceback before storage.
# Handles plain key=val, JSON {"pin": "123456"}, and Python dict {'password': 'secret'} forms.
_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-+/=]{8,}"), r"\1 [REDACTED]"),
    (re.compile(r"\blxag_[A-Za-z0-9_\-]{6,}"), "lxag_[REDACTED]"),
    (re.compile(r"\blxexp_[A-Za-z0-9_\-]{6,}"), "lxexp_[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}"), "sk-[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"), "AIza[REDACTED]"),
    (
        re.compile(
            r"""(?i)(["']?(?:api[_-]?key|secret[_-]?key|password|hashed[_-]?password|pin|access[_-]?token|refresh[_-]?token|agent[_-]?token|authorization|cookie)["']?\s*[:=]\s*)(["']?)([^\s"',;}\]]{2,})\2"""
        ),
        r"\1\2[REDACTED]\2",
    ),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{12,}\.[A-Za-z0-9_\-]{12,}\.[A-Za-z0-9_\-]{8,}\b"), "[JWT_REDACTED]"),
)


def redact_sensitive_data(obj: Any, *, depth: int = 0) -> Any:
    """Recursively redact sensitive fields in dicts/lists and scrub secrets from all string leaves."""
    if depth > 8:
        return "[TRUNCATED]"
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            ks = str(k)
            if _SENSITIVE_KEY_RE.search(ks):
                out[ks] = "[REDACTED]"
            else:
                out[ks] = redact_sensitive_data(v, depth=depth + 1)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact_sensitive_data(v, depth=depth + 1) for v in obj]
    if isinstance(obj, str):
        return redact_sensitive_text(obj)
    return obj


def redact_sensitive_text(text: Any, *, max_len: int = 1200) -> str:
    """Scrub tokens, API keys, JWTs, passwords, and secrets from any log text or structured object."""
    if text is None:
        return ""
    if isinstance(text, (dict, list, tuple)):
        s = json.dumps(redact_sensitive_data(text), ensure_ascii=False)
    else:
        s = str(text)
    if not s:
        return ""
    for pat, repl in _REDACT_PATTERNS:
        s = pat.sub(repl, s)
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s


def _resolve_log_path() -> Path:
    desktop_home = (os.environ.get("LIXI_DESKTOP_HOME") or "").strip()
    if desktop_home:
        return Path(desktop_home) / "logs" / "lixi-runtime.jsonl"
    upload_dir = (os.environ.get("UPLOAD_DIR") or "").strip()
    if upload_dir:
        return Path(upload_dir).resolve().parent / "logs" / "lixi-runtime.jsonl"
    return Path(__file__).resolve().parents[2] / "data" / "logs" / "lixi-runtime.jsonl"


def _append_jsonl_rotating_locked(target: Path, line: str) -> None:
    """Append one JSONL line and close immediately so Windows never holds a persistent file lock.

    Rotates when the active file reaches ``_MAX_LOG_BYTES`` (2 MB × 3 backups <= 6 MB total).
    """
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and target.stat().st_size >= _MAX_LOG_BYTES:
            for idx in range(_MAX_LOG_BACKUPS, 0, -1):
                src = target if idx == 1 else target.with_name(f"{target.name}.{idx - 1}")
                dst = target.with_name(f"{target.name}.{idx}")
                if src.is_file():
                    try:
                        if dst.is_file():
                            dst.unlink()
                        src.replace(dst)
                    except OSError:
                        pass
        with target.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def log_event(
    level: str,
    category: str,
    event: str,
    message: str,
    *,
    tenant_id: int | None = None,
    request_id: str | None = None,
    status_code: int | None = None,
    duration_ms: float | None = None,
    path: str | None = None,
    detail: str | None = None,
    exc: BaseException | None = None,
) -> dict[str, Any]:
    """Record one redacted structured runtime event into the ring buffer and rotating JSONL file."""
    global _SEQ
    lvl = str(level or "INFO").upper()
    if lvl not in _LEVEL_RANK:
        lvl = "INFO"
    cat = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(category or "system"))[:32] or "system"
    ev = re.sub(r"[^a-zA-Z0-9_.:-]", "_", str(event or "event"))[:64] or "event"

    detail_text = redact_sensitive_text(detail, max_len=1400) if detail else ""
    if exc is not None:
        tb_lines = traceback.format_exception(type(exc), exc, exc.__traceback__, limit=6)
        tb_str = redact_sensitive_text("".join(tb_lines).strip(), max_len=1600)
        detail_text = f"{detail_text}\n{tb_str}".strip() if detail_text else tb_str

    safe_path = redact_sensitive_text(path, max_len=200) if path else None
    safe_msg = redact_sensitive_text(message, max_len=500)

    with _LOCK:
        _SEQ += 1
        entry: dict[str, Any] = {
            "id": _SEQ,
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": lvl,
            "category": cat,
            "event": ev,
            "message": safe_msg,
            "tenant_id": int(tenant_id) if tenant_id is not None else None,
            "request_id": (str(request_id)[:24] if request_id else None),
            "status_code": int(status_code) if status_code is not None else None,
            "duration_ms": round(float(duration_ms), 1) if duration_ms is not None else None,
            "path": safe_path,
            "detail": detail_text or None,
        }
        _RING.append(entry)
        _append_jsonl_rotating_locked(_resolve_log_path(), json.dumps(entry, ensure_ascii=False))
        subs_snapshot = list(_SUBSCRIBERS)
    for loop, queue in subs_snapshot:
        try:
            if not loop.is_closed():
                loop.call_soon_threadsafe(_enqueue_nonblocking, queue, dict(entry))
        except Exception:
            pass
    return entry


def _enqueue_nonblocking(queue: asyncio.Queue[dict[str, Any]], item: dict[str, Any]) -> None:
    try:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        queue.put_nowait(item)
    except Exception:
        pass


def subscribe_runtime_logs(loop: asyncio.AbstractEventLoop, maxsize: int = 200) -> asyncio.Queue[dict[str, Any]]:
    """Register an async queue to receive newly recorded redacted runtime log entries in real time."""
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=maxsize)
    with _LOCK:
        _SUBSCRIBERS.add((loop, q))
    return q


def unsubscribe_runtime_logs(loop: asyncio.AbstractEventLoop, q: asyncio.Queue[dict[str, Any]]) -> None:
    with _LOCK:
        _SUBSCRIBERS.discard((loop, q))


def entry_matches_filters(
    row: dict[str, Any],
    *,
    tenant_id: int,
    include_system: bool = True,
    min_level: str = "INFO",
    category: str | None = None,
    query: str | None = None,
) -> bool:
    """Apply identical strict tenant isolation and level/category/query filters for REST & live SSE."""
    row_tid = row.get("tenant_id")
    if row_tid is not None:
        if int(row_tid) != int(tenant_id):
            return False
    elif not include_system:
        return False

    lvl_key = str(min_level or "INFO").upper()
    min_rank = _LEVEL_RANK.get(lvl_key, 20)
    row_lvl = str(row.get("level") or "INFO").upper()
    if _LEVEL_RANK.get(row_lvl, 20) < min_rank:
        return False

    cat_filter = (category or "").strip().lower()
    row_cat = str(row.get("category") or "system")
    if cat_filter and cat_filter != "all" and row_cat.lower() != cat_filter:
        return False

    q_low = (query or "").strip().lower()
    if q_low:
        hay = " ".join(
            str(row.get(k) or "") for k in ("event", "message", "detail", "path", "category", "request_id")
        ).lower()
        if q_low not in hay:
            return False
    return True


def _hydrate_from_disk_if_empty_locked() -> None:
    """When a process restarts fresh, preload the tail of the current JSONL log into the ring buffer."""
    global _SEQ
    if _RING:
        return
    path = _resolve_log_path()
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-_RING_MAX:]
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            if isinstance(row, dict) and "message" in row:
                _SEQ = max(_SEQ, int(row.get("id") or 0))
                _RING.append(row)
    except Exception:
        pass


def query_runtime_logs(
    *,
    tenant_id: int,
    include_system: bool = True,
    min_level: str = "INFO",
    category: str | None = None,
    query: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Return newest-first tenant-isolated redacted runtime logs and summary counts."""
    lvl_key = str(min_level or "INFO").upper()
    min_rank = _LEVEL_RANK.get(lvl_key, 20)
    cat_filter = (category or "").strip().lower()
    q_low = (query or "").strip().lower()
    cap = max(1, min(200, int(limit or 50)))

    with _LOCK:
        _hydrate_from_disk_if_empty_locked()
        snapshot = list(_RING)

    visible: list[dict[str, Any]] = []
    err_count = 0
    warn_count = 0
    categories_seen: set[str] = set()
    last_error: dict[str, Any] | None = None

    for row in reversed(snapshot):
        row_tid = row.get("tenant_id")
        if row_tid is not None:
            if int(row_tid) != int(tenant_id):
                continue
        elif not include_system:
            continue

        row_lvl = str(row.get("level") or "INFO").upper()
        row_cat = str(row.get("category") or "system")
        categories_seen.add(row_cat)
        if row_lvl in ("ERROR", "CRITICAL"):
            err_count += 1
            if last_error is None:
                last_error = {
                    "id": row.get("id"),
                    "ts": row.get("ts"),
                    "category": row_cat,
                    "event": row.get("event"),
                    "message": row.get("message"),
                    "path": row.get("path"),
                }
        elif row_lvl == "WARNING":
            warn_count += 1

        if _LEVEL_RANK.get(row_lvl, 20) < min_rank:
            continue
        if cat_filter and cat_filter != "all" and row_cat.lower() != cat_filter:
            continue
        if q_low:
            hay = " ".join(
                str(row.get(k) or "") for k in ("event", "message", "detail", "path", "category", "request_id")
            ).lower()
            if q_low not in hay:
                continue
        if len(visible) < cap:
            visible.append(row)

    log_path = _resolve_log_path()
    is_desktop = os.environ.get("LIXI_DESKTOP_MODE") == "1"
    return {
        "items": visible,
        "returned": len(visible),
        "error_count": err_count,
        "warning_count": warn_count,
        "last_error": last_error,
        "categories": sorted(categories_seen),
        "log_file": str(log_path) if is_desktop else log_path.name,
    }


def clear_memory_logs(*, tenant_id: int) -> int:
    """Clear in-memory log entries belonging to ``tenant_id`` (preserves on-disk rotated audit history)."""
    removed = 0
    with _LOCK:
        kept = deque(maxlen=_RING_MAX)
        for row in _RING:
            if row.get("tenant_id") == tenant_id:
                removed += 1
            else:
                kept.append(row)
        _RING.clear()
        _RING.extend(kept)
    log_event("INFO", "system", "logs.cleared_memory", f"空间管理员已清空面板内存日志（共 {removed} 条，磁盘轮转日志已保留）", tenant_id=tenant_id)
    return removed


def reset_runtime_logs_for_tests() -> None:
    """Test helper to reset in-memory log ring buffer cleanly between isolated test runs."""
    global _SEQ
    with _LOCK:
        _RING.clear()
        _SEQ = 0
