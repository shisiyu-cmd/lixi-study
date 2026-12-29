"""Managed local/desktop resident Agent Worker supervisor.

Strictly restricted to desktop or local development single-host runtimes and workspace owners.
Never callable from external Agent tokens, students, parents, or shared multi-tenant production servers.
Scoped tokens are passed exclusively via subprocess environment variables (``LIXI_AGENT_TOKEN``) and
never echoed in command lines, API payloads, or log lines.
"""

from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import sys
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Tenant, TenantMembership
from app.models.learning import AgentToken
from app.services.agent_bridge import create_agent_token, detect_local_agent_clis
from app.services.runtime_logs import log_event, redact_sensitive_text

RUNNER_TO_AGENT_KIND: dict[str, str] = {
    "codex": "codex",
    "gemini": "gemini",
    "claude": "claude_code",
    "exec": "custom",
}


def is_worker_host_supported() -> bool:
    """Allow local worker supervision ONLY in desktop mode, local dev mode, or explicit opt-in."""
    if os.environ.get("LIXI_DESKTOP_MODE") == "1":
        return True
    if os.environ.get("LIXI_ALLOW_LOCAL_WORKER") == "1":
        return True
    return get_settings().APP_ENV == "development"


def find_worker_script() -> Path | None:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "agent-bridge" / "worker.py",
        here.parents[2] / "agent-bridge" / "worker.py",
        Path.cwd() / "agent-bridge" / "worker.py",
        Path.cwd().parent / "agent-bridge" / "worker.py",
    ]
    for cand in candidates:
        try:
            if cand.is_file():
                return cand
        except OSError:
            continue
    return None


@dataclass
class _ManagedWorker:
    tenant_id: int
    proc: subprocess.Popen
    runner: str
    agent_kind: str
    token_id: int | None
    interval: float
    max_retries: int
    started_at: str
    stopped_at: str | None = None
    exit_code: int | None = None
    processed_count: int = 0
    failed_count: int = 0
    last_activity_at: str | None = None
    logs: deque[dict[str, str]] = field(default_factory=lambda: deque(maxlen=80))


_LOCK = threading.Lock()
_WORKERS: dict[int, _ManagedWorker] = {}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _reader_thread(mw: _ManagedWorker) -> None:
    stream = mw.proc.stdout
    if stream is not None:
        try:
            for raw_line in stream:
                line = redact_sensitive_text(raw_line.rstrip("\r\n"))
                if not line:
                    continue
                now = _utc_iso()
                with _LOCK:
                    mw.logs.append({"ts": now, "line": line[:320]})
                    mw.last_activity_at = now
                    if '"status": "submitted"' in line:
                        mw.processed_count += 1
                    elif '"status": "submit_rejected"' in line or '"status": "handler_error"' in line:
                        mw.failed_count += 1
        except Exception:
            pass
    rc = mw.proc.poll()
    if rc is None:
        try:
            rc = mw.proc.wait(timeout=2)
        except Exception:
            rc = mw.proc.poll()
    with _LOCK:
        mw.exit_code = rc
        if mw.stopped_at is None:
            mw.stopped_at = _utc_iso()
    log_event(
        "WARNING" if (rc not in (0, None, -15, 15)) else "INFO",
        "agent_bridge",
        "worker_host.exited",
        f"桌面托管 Worker（{mw.runner}）已退出，返回码 {rc}",
        tenant_id=mw.tenant_id,
    )


def _terminate_proc(proc: subprocess.Popen) -> int | None:
    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=3)
            except Exception:
                pass
        except Exception:
            pass
    return proc.poll()


def _revoke_token_quietly(db: Session | None, tenant_id: int, token_id: int | None) -> None:
    if db is None or not token_id:
        return
    try:
        tok = (
            db.query(AgentToken)
            .filter(AgentToken.id == token_id, AgentToken.tenant_id == tenant_id, AgentToken.revoked.is_(False))
            .first()
        )
        if tok is not None:
            tok.revoked = True
            db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


def _serialize(tenant_id: int, *, can_control: bool = False) -> dict[str, Any]:
    clis = detect_local_agent_clis()
    script = find_worker_script()
    with _LOCK:
        mw = _WORKERS.get(tenant_id)
        if mw is None:
            return {
                "supported": is_worker_host_supported(),
                "can_control": can_control and is_worker_host_supported(),
                "worker_script_found": script is not None,
                "detected_clis": {
                    "codex": bool(clis.get("codex")),
                    "gemini": bool(clis.get("gemini")),
                    "claude": bool(clis.get("claude_code")),
                },
                "running": False,
                "pid": None,
                "runner": "",
                "agent_kind": "",
                "token_id": None,
                "interval": 3.0,
                "max_retries": 3,
                "started_at": None,
                "stopped_at": None,
                "exit_code": None,
                "processed_count": 0,
                "failed_count": 0,
                "last_activity_at": None,
                "logs": [],
            }
        running = mw.proc.poll() is None
        if not running and mw.exit_code is None:
            mw.exit_code = mw.proc.returncode
        return {
            "supported": is_worker_host_supported(),
            "can_control": can_control and is_worker_host_supported(),
            "worker_script_found": script is not None,
            "detected_clis": {
                "codex": bool(clis.get("codex")),
                "gemini": bool(clis.get("gemini")),
                "claude": bool(clis.get("claude_code")),
            },
            "running": running,
            "pid": mw.proc.pid if running else None,
            "runner": mw.runner,
            "agent_kind": mw.agent_kind,
            "token_id": mw.token_id,
            "interval": mw.interval,
            "max_retries": mw.max_retries,
            "started_at": mw.started_at,
            "stopped_at": None if running else mw.stopped_at,
            "exit_code": None if running else mw.exit_code,
            "processed_count": mw.processed_count,
            "failed_count": mw.failed_count,
            "last_activity_at": mw.last_activity_at,
            "logs": list(mw.logs),
        }


def get_managed_worker_status(tenant_id: int, *, can_control: bool = False) -> dict[str, Any]:
    return _serialize(tenant_id, can_control=can_control)


def start_managed_worker(
    db: Session,
    *,
    tenant: Tenant,
    member: TenantMembership,
    base_url: str,
    runner: str,
    exec_cmd: str = "",
    subjects: list[str] | None = None,
    interval: float = 3.0,
    max_retries: int = 3,
) -> dict[str, Any]:
    if not is_worker_host_supported():
        raise HTTPException(403, "仅桌面端或本地部署环境支持一键托管本机常驻 Worker")
    script = find_worker_script()
    if script is None:
        raise HTTPException(500, "未找到随包 agent-bridge/worker.py 脚本，请检查安装完整性")

    runner_clean = (runner or "").strip().lower()
    if runner_clean not in ("codex", "gemini", "claude", "exec"):
        raise HTTPException(422, "不支持的 Worker 处理器类型，请选择 codex / gemini / claude / exec")

    exec_clean = (exec_cmd or "").strip()
    if runner_clean == "exec":
        if not exec_clean or len(exec_clean) > 300:
            raise HTTPException(422, "自定义 exec 模式必须填写有效的本地处理器命令（1~300 字符）")
    else:
        if not shutil.which(runner_clean):
            raise HTTPException(
                422,
                f"本机 PATH 中未检测到 `{runner_clean}` CLI，请先安装对应命令行工具，或切换为自定义处理器命令。",
            )

    # Stop any previous managed worker & revoke its ephemeral token first
    stop_managed_worker(db, tenant_id=tenant.id, can_control=True)

    agent_kind = RUNNER_TO_AGENT_KIND[runner_clean]
    poll_interval = max(1.0, min(60.0, float(interval)))
    retries = max(1, min(10, int(max_retries)))

    tok_row, raw_token = create_agent_token(
        db,
        tenant=tenant,
        member=member,
        agent_kind=agent_kind,
        label=f"桌面托管 Worker ({runner_clean})",
        subjects=subjects,
        can_write=True,
    )

    cmd = [
        sys.executable,
        "-B",
        "-X",
        "utf8",
        str(script),
        "--url",
        base_url.rstrip("/"),
        "--interval",
        f"{poll_interval:g}",
        "--max-retries",
        str(retries),
    ]
    if runner_clean == "exec":
        cmd.extend(["--exec", exec_clean])
    else:
        cmd.extend(["--runner", runner_clean])

    child_env = os.environ.copy()
    child_env["LIXI_AGENT_TOKEN"] = raw_token
    child_env["PYTHONUTF8"] = "1"
    child_env["PYTHONUNBUFFERED"] = "1"

    popen_kwargs: dict[str, Any] = {
        "cwd": str(script.parent.parent),
        "env": child_env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        proc = subprocess.Popen(cmd, **popen_kwargs)
    except Exception as exc:
        _revoke_token_quietly(db, tenant.id, tok_row.id)
        raise HTTPException(500, f"启动本机 Worker 失败：{redact_sensitive_text(str(exc))[:160]}") from exc

    mw = _ManagedWorker(
        tenant_id=tenant.id,
        proc=proc,
        runner=runner_clean,
        agent_kind=agent_kind,
        token_id=tok_row.id,
        interval=poll_interval,
        max_retries=retries,
        started_at=_utc_iso(),
    )
    mw.logs.append({"ts": mw.started_at, "line": f"已启动托管 Worker（处理器={runner_clean}，轮询间隔={poll_interval:g}s，重试上限={retries}）"})
    with _LOCK:
        _WORKERS[tenant.id] = mw
    threading.Thread(target=_reader_thread, args=(mw,), daemon=True).start()
    log_event(
        "INFO",
        "agent_bridge",
        "worker_host.started",
        f"空间已启动桌面托管常驻 Worker（{runner_clean}，PID {proc.pid}）",
        tenant_id=tenant.id,
    )
    return _serialize(tenant.id, can_control=True)


def stop_managed_worker(db: Session | None, *, tenant_id: int, can_control: bool = True) -> dict[str, Any]:
    with _LOCK:
        mw = _WORKERS.get(tenant_id)
    if mw is not None:
        rc = _terminate_proc(mw.proc)
        with _LOCK:
            mw.exit_code = rc
            mw.stopped_at = _utc_iso()
            mw.logs.append({"ts": mw.stopped_at, "line": "已收到停止指令，Worker 已停止运行。"})
        _revoke_token_quietly(db, tenant_id, mw.token_id)
        log_event(
            "INFO",
            "agent_bridge",
            "worker_host.stopped",
            f"桌面托管常驻 Worker（{mw.runner}）已手动停止",
            tenant_id=tenant_id,
        )
    return _serialize(tenant_id, can_control=can_control)


def stop_all_managed_workers() -> None:
    with _LOCK:
        workers = list(_WORKERS.values())
    for mw in workers:
        _terminate_proc(mw.proc)


atexit.register(stop_all_managed_workers)
