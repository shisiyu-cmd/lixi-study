"""Managed local/desktop resident Agent Worker supervisor.

Strictly restricted to desktop or local development single-host runtimes and workspace owners.
Never callable from external Agent tokens, students, parents, or shared multi-tenant production servers.
Scoped tokens are passed exclusively via subprocess environment variables (``LIXI_AGENT_TOKEN``) and
never echoed in command lines, API payloads, or log lines.
"""

from __future__ import annotations

import atexit
import json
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
from app.core.database import SessionLocal
from app.models.entities import Tenant, TenantMembership
from app.models.learning import AgentToken
from app.services.agent_bridge import (
    AGENT_NAMES,
    create_agent_token,
    detect_local_agent_clis,
    resolve_agent_for_job_type,
)
from app.services.runtime_logs import log_event, redact_sensitive_text

MANAGED_WORKER_LABEL_PREFIX = "桌面托管 Worker ("
STARTUP_HEARTBEAT_TIMEOUT_SEC = 6.0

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
    ready: bool = False
    first_heartbeat_at: str | None = None
    last_heartbeat_at: str | None = None
    startup_error: str | None = None
    ready_event: threading.Event = field(default_factory=threading.Event)
    logs: deque[dict[str, str]] = field(default_factory=lambda: deque(maxlen=80))


_LOCK = threading.Lock()
_WORKERS: dict[int, _ManagedWorker] = {}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _revoke_token_in_fresh_session(tenant_id: int, token_id: int | None) -> None:
    if not token_id:
        return
    try:
        with SessionLocal() as db:
            _revoke_token_quietly(db, tenant_id, token_id)
    except Exception:
        pass


def cleanup_orphaned_managed_tokens(db: Session) -> int:
    """Revoke managed desktop Worker tokens left behind by previous app runs/crashes.

    Strictly scoped to tokens labeled with MANAGED_WORKER_LABEL_PREFIX that do not belong
    to a live managed Worker in this process; user-created external Agent tokens are untouched.
    """
    with _LOCK:
        live_ids = {
            mw.token_id
            for mw in _WORKERS.values()
            if mw.token_id and mw.proc.poll() is None
        }
    rows = (
        db.query(AgentToken)
        .filter(
            AgentToken.revoked.is_(False),
            AgentToken.label.like(f"{MANAGED_WORKER_LABEL_PREFIX}%"),
        )
        .all()
    )
    revoked = 0
    for row in rows:
        if row.id in live_ids:
            continue
        row.revoked = True
        revoked += 1
    if revoked:
        db.commit()
        log_event(
            "INFO",
            "agent_bridge",
            "worker_host.orphan_tokens_cleaned",
            f"启动时已自动清理 {revoked} 个失去归属的旧桌面托管 Worker 令牌（外部令牌已保留）",
        )
    return revoked


def _reader_thread(mw: _ManagedWorker) -> None:
    stream = mw.proc.stdout
    if stream is not None:
        try:
            for raw_line in stream:
                line = redact_sensitive_text(raw_line.rstrip("\r\n"))
                if not line:
                    continue
                now = _utc_iso()
                parsed: dict[str, Any] | None = None
                if line.startswith("{"):
                    try:
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            parsed = obj
                    except Exception:
                        parsed = None
                with _LOCK:
                    mw.logs.append({"ts": now, "line": line[:320]})
                    mw.last_activity_at = now
                    if parsed is not None:
                        if parsed.get("event") == "heartbeat_ok" or parsed.get("ok") is True:
                            mw.ready = True
                            if mw.first_heartbeat_at is None:
                                mw.first_heartbeat_at = now
                            mw.last_heartbeat_at = now
                            mw.startup_error = None
                            mw.ready_event.set()
                        elif parsed.get("ok") is False:
                            hb_st = parsed.get("heartbeat_status")
                            if not mw.ready:
                                mw.startup_error = (
                                    f"Worker 首次心跳失败（HTTP {hb_st}）"
                                    if hb_st
                                    else "Worker 无法连接本机服务，首次心跳失败"
                                )
                                if hb_st in (401, 403):
                                    mw.ready_event.set()
                        batch = parsed.get("processed")
                        if isinstance(batch, list):
                            for entry in batch:
                                if not isinstance(entry, dict):
                                    continue
                                st = entry.get("status")
                                if st == "submitted":
                                    mw.processed_count += 1
                                elif st in ("submit_rejected", "handler_error"):
                                    mw.failed_count += 1
                    else:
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
        mw.ready = False
        if mw.stopped_at is None:
            mw.stopped_at = _utc_iso()
        if mw.first_heartbeat_at is None and mw.startup_error is None:
            mw.startup_error = f"Worker 启动后提前退出（返回码 {rc}）"
        mw.ready_event.set()
        tok_id = mw.token_id
    # If the child exited unexpectedly on its own, revoke its ephemeral managed token immediately
    # so subsequent uploads never stall in pending_agent without a live consumer.
    _revoke_token_in_fresh_session(mw.tenant_id, tok_id)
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


def _route_match_fields(tenant: Tenant | None, agent_kind: str, *, running: bool, ready: bool) -> dict[str, Any]:
    vis_id, vis_name = resolve_agent_for_job_type(tenant, "grade_submission")
    rea_id, rea_name = resolve_agent_for_job_type(tenant, "ai_variant")
    if not agent_kind:
        return {
            "matches_vision_route": False,
            "matches_reasoning_route": False,
            "vision_agent_effective": vis_id,
            "vision_agent_name": vis_name,
            "reasoning_agent_effective": rea_id,
            "reasoning_agent_name": rea_name,
            "route_mismatch_hint": None,
        }
    matches_vis = vis_id in ("any", agent_kind)
    matches_rea = rea_id in ("any", agent_kind)
    worker_label = AGENT_NAMES.get(agent_kind, agent_kind)
    hint: str | None = None
    if running and not matches_vis:
        hint = (
            f"托管 Worker（{worker_label}）已连接，但当前拍卷识图路由指向「{vis_name}」；"
            f"上传试卷不会派发到此 Worker。如需由它自动接单，请将识图路由切换为「{worker_label}」或「任意已接入 Agent」。"
        )
    elif running and ready and not matches_rea:
        hint = (
            f"托管 Worker（{worker_label}）可接当前识图任务，但推理/变式路由指向「{rea_name}」，"
            f"变式与提炼任务不会派发到此 Worker。"
        )
    return {
        "matches_vision_route": matches_vis,
        "matches_reasoning_route": matches_rea,
        "vision_agent_effective": vis_id,
        "vision_agent_name": vis_name,
        "reasoning_agent_effective": rea_id,
        "reasoning_agent_name": rea_name,
        "route_mismatch_hint": hint,
    }


def _serialize(tenant_id: int, *, can_control: bool = False, tenant: Tenant | None = None) -> dict[str, Any]:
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
                "ready": False,
                "state": "stopped",
                "pid": None,
                "runner": "",
                "agent_kind": "",
                "token_id": None,
                "interval": 3.0,
                "max_retries": 3,
                "started_at": None,
                "stopped_at": None,
                "first_heartbeat_at": None,
                "last_heartbeat_at": None,
                "startup_error": None,
                "exit_code": None,
                "processed_count": 0,
                "failed_count": 0,
                "last_activity_at": None,
                "logs": [],
                **_route_match_fields(tenant, "", running=False, ready=False),
            }
        running = mw.proc.poll() is None
        if not running and mw.exit_code is None:
            mw.exit_code = mw.proc.returncode
        ready = bool(running and mw.ready)
        state = (
            "online"
            if ready
            else ("starting" if running else ("error" if mw.startup_error else "stopped"))
        )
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
            "ready": ready,
            "state": state,
            "pid": mw.proc.pid if running else None,
            "runner": mw.runner,
            "agent_kind": mw.agent_kind,
            "token_id": mw.token_id,
            "interval": mw.interval,
            "max_retries": mw.max_retries,
            "started_at": mw.started_at,
            "stopped_at": None if running else mw.stopped_at,
            "first_heartbeat_at": mw.first_heartbeat_at,
            "last_heartbeat_at": mw.last_heartbeat_at,
            "startup_error": None if ready else mw.startup_error,
            "exit_code": None if running else mw.exit_code,
            "processed_count": mw.processed_count,
            "failed_count": mw.failed_count,
            "last_activity_at": mw.last_activity_at,
            "logs": list(mw.logs),
            **_route_match_fields(tenant, mw.agent_kind, running=running, ready=ready),
        }


def get_managed_worker_status(
    tenant_id: int,
    *,
    can_control: bool = False,
    tenant: Tenant | None = None,
) -> dict[str, Any]:
    return _serialize(tenant_id, can_control=can_control, tenant=tenant)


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
        label=f"{MANAGED_WORKER_LABEL_PREFIX}{runner_clean})",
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
        "stdin": subprocess.DEVNULL,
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
    mw.logs.append({"ts": mw.started_at, "line": f"已启动托管 Worker（处理器={runner_clean}，轮询间隔={poll_interval:g}s，重试上限={retries}），正在等待首次心跳…"})
    with _LOCK:
        _WORKERS[tenant.id] = mw
    threading.Thread(target=_reader_thread, args=(mw,), daemon=True).start()

    # Wait for first heartbeat on real listening servers so we never falsely report "online" when blocked.
    is_testserver = base_url.rstrip("/").lower() in ("http://testserver", "https://testserver")
    if is_testserver:
        mw.ready_event.wait(timeout=0.25)
    else:
        mw.ready_event.wait(timeout=STARTUP_HEARTBEAT_TIMEOUT_SEC)
        with _LOCK:
            still_alive = mw.proc.poll() is None
            is_ready = mw.ready
            err_msg = mw.startup_error
        if not is_ready:
            _terminate_proc(mw.proc)
            _revoke_token_quietly(db, tenant.id, tok_row.id)
            fail_reason = err_msg or (
                f"Worker 启动超时：{int(STARTUP_HEARTBEAT_TIMEOUT_SEC)} 秒内未收到首次心跳，已自动停止并回收临时令牌"
                if still_alive
                else f"Worker 启动后提前退出（返回码 {mw.proc.poll()}）"
            )
            with _LOCK:
                mw.ready = False
                mw.startup_error = fail_reason
                mw.stopped_at = _utc_iso()
                mw.exit_code = mw.proc.poll()
                mw.logs.append({"ts": mw.stopped_at, "line": fail_reason})
            log_event(
                "ERROR",
                "agent_bridge",
                "worker_host.startup_failed",
                fail_reason,
                tenant_id=tenant.id,
            )
            raise HTTPException(502, fail_reason)

    log_event(
        "INFO",
        "agent_bridge",
        "worker_host.started",
        f"空间已启动桌面托管常驻 Worker（{runner_clean}，PID {proc.pid}，ready={mw.ready}）",
        tenant_id=tenant.id,
    )
    return _serialize(tenant.id, can_control=True, tenant=tenant)


def stop_managed_worker(
    db: Session | None,
    *,
    tenant_id: int,
    can_control: bool = True,
    tenant: Tenant | None = None,
) -> dict[str, Any]:
    with _LOCK:
        mw = _WORKERS.get(tenant_id)
    if mw is not None:
        rc = _terminate_proc(mw.proc)
        with _LOCK:
            mw.exit_code = rc
            mw.ready = False
            mw.startup_error = None
            mw.stopped_at = _utc_iso()
            mw.logs.append({"ts": mw.stopped_at, "line": "已收到停止指令，Worker 已停止运行。"})
        if db is not None:
            _revoke_token_quietly(db, tenant_id, mw.token_id)
        else:
            _revoke_token_in_fresh_session(tenant_id, mw.token_id)
        log_event(
            "INFO",
            "agent_bridge",
            "worker_host.stopped",
            f"桌面托管常驻 Worker（{mw.runner}）已手动停止",
            tenant_id=tenant_id,
        )
    return _serialize(tenant_id, can_control=can_control, tenant=tenant)


def stop_all_managed_workers(db: Session | None = None) -> None:
    with _LOCK:
        workers = list(_WORKERS.values())
    for mw in workers:
        rc = _terminate_proc(mw.proc)
        with _LOCK:
            mw.exit_code = rc
            mw.ready = False
            if mw.stopped_at is None:
                mw.stopped_at = _utc_iso()
        if db is not None:
            _revoke_token_quietly(db, mw.tenant_id, mw.token_id)
        else:
            _revoke_token_in_fresh_session(mw.tenant_id, mw.token_id)


atexit.register(stop_all_managed_workers)
