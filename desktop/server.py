"""Private, same-origin HTTP server for the Windows and macOS desktop shells."""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import socket
import sqlite3
import sys
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path

import uvicorn
from app.core.config import Settings
from app.core.migrations import COLUMN_MIGRATIONS
from dotenv import dotenv_values
from starlette.responses import Response
from starlette.staticfiles import StaticFiles

HOST = "127.0.0.1"
PORT = 18647
WEB = Path(os.environ.get("LIXI_DESKTOP_WEB_DIR") or (Path(__file__).resolve().parents[1] / "web"))
AI_FIELDS = {
    "VISION_BASE_URL",
    "VISION_API_KEY",
    "VISION_MODEL",
    "VISION_MONTHLY_LIMIT",
    "DASHSCOPE_API_KEY",
    "ZHIPU_API_KEY",
    "BIGMODEL_API_KEY",
    "SILICONFLOW_API_KEY",
    "ARK_API_KEY",
    "VOLCENGINE_API_KEY",
    "MOONSHOT_API_KEY",
    "DEEPSEEK_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "LOCAL_OCR_URL",
    "LOCAL_OCR_TOKEN",
    "LOCAL_OCR_PROVIDER",
    "EMBEDDING_MODEL",
    "TWO_STAGE_PARSE",
    "TWO_STAGE_CONCURRENCY",
    "TWO_STAGE_MAX_BLOCKS_PER_PAGE",
}


_EXPECTED_TABLES = {
    "teacher_paper_drafts",
    "draft_dispatches",
    "audit_logs",
    "workspace_states",
    "workspace_checkpoints",
    "workspace_checkpoint_receipts",
    "workspace_checkpoint_conflicts",
    "desktop_tasks",
    "agent_tokens",
    "agent_jobs",
    "tenant_knowledge_cards",
}


def _pending_upgrade_reasons(conn: sqlite3.Connection) -> list[str]:
    reasons: list[str] = []
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    missing_tables = sorted(_EXPECTED_TABLES - tables)
    if missing_tables:
        reasons.append("tables:" + ",".join(missing_tables))
    for table, changes in COLUMN_MIGRATIONS.items():
        if table in tables:
            cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            reasons.extend(f"col:{table}.{col}" for col in changes if col not in cols)
    journal = conn.execute("PRAGMA journal_mode").fetchone()
    if not journal or str(journal[0]).lower() != "wal":
        reasons.append("journal:wal")
    # Detect open drafts / unsubmitted papers whose items need slot_id / manifest_version normalization
    def _needs_slot_norm(raw_json: str | None, mv: str | None) -> bool:
        if not mv:
            return True
        if not raw_json:
            return False
        try:
            arr = json.loads(raw_json)
        except Exception:
            return False
        if not isinstance(arr, list) or not arr:
            return False
        seen: set[str] = set()
        for it in arr:
            if not isinstance(it, dict):
                return True
            sid = str(it.get("slot_id") or "").strip()
            if not sid or sid in seen or not str(it.get("family_id") or "").strip():
                return True
            seen.add(sid)
        return False

    try:
        if "teacher_paper_drafts" in tables:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(teacher_paper_drafts)")}
            if {"items", "manifest_version"} <= cols:
                for raw_items, mv in conn.execute("SELECT items, manifest_version FROM teacher_paper_drafts"):
                    if _needs_slot_norm(raw_items, mv):
                        reasons.append("data:draft_slot_identities")
                        break
        if "generated_papers" in tables:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(generated_papers)")}
            if {"items", "manifest_version", "submission_id"} <= cols:
                for raw_items, mv in conn.execute(
                    "SELECT items, manifest_version FROM generated_papers WHERE submission_id IS NULL"
                ):
                    if _needs_slot_norm(raw_items, mv):
                        reasons.append("data:open_paper_slot_identities")
                        break
    except Exception:
        pass
    return reasons


def backup_before_upgrade(home: Path) -> Path | None:
    """Snapshot the desktop database before any pending table, column, or WAL upgrade."""
    db_file = home / "data/study_diag.db"
    if not db_file.is_file():
        return None
    with closing(sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True)) as source:
        if not _pending_upgrade_reasons(source):
            return None
        folder: Path | None = None
        for _ in range(16):
            candidate = home / "backups" / (
                datetime.now().strftime("before-upgrade-%Y%m%d-%H%M%S-%f-") + secrets.token_hex(3)
            )
            try:
                candidate.mkdir(parents=True, exist_ok=False)
                folder = candidate
                break
            except FileExistsError:
                continue
        if folder is None:
            raise RuntimeError("Could not allocate unique backup folder")
        target_db = folder / db_file.name
        with closing(sqlite3.connect(target_db)) as copy:
            source.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise RuntimeError("Database backup integrity check failed")
        link = home / "recognition.path"
        if link.is_file():
            (folder / link.name).write_bytes(link.read_bytes())
        return folder


backup_before_drafts = backup_before_upgrade


def configure(home: Path, signing_key: str) -> None:
    # Never inherit a development database or demo switch. The desktop installation
    # may link to the existing AI settings, but it does not copy the credentials.
    Settings.model_config["env_file"] = None
    for name in Settings.model_fields:
        os.environ.pop(name, None)
    config = home / "recognition.env"
    link = home / "recognition.path"
    if not config.is_file() and link.is_file():
        config = Path(link.read_text("utf-8-sig").strip())
    if config.is_file():
        values = dotenv_values(config, encoding="utf-8-sig", interpolate=False)
        for key in AI_FIELDS:
            if values.get(key):
                os.environ[key] = values[key]

    (home / "data").mkdir(exist_ok=True)
    (home / "uploads").mkdir(exist_ok=True)
    os.environ.update(
        APP_ENV="production",
        LIXI_DESKTOP_MODE="1",
        LIXI_DESKTOP_HOME=str(home),
        SECRET_KEY=signing_key,
        CORS_ORIGINS="",
        DATABASE_URL="sqlite:///" + (home / "data" / "study_diag.db").as_posix(),
        UPLOAD_DIR=str(home / "uploads"),
    )


def _cookie_value(headers: dict[bytes, bytes], name: bytes) -> bytes:
    raw = headers.get(b"cookie", b"")
    if not raw:
        return b""
    prefix = name + b"="
    for part in raw.split(b";"):
        chunk = part.strip()
        if chunk.startswith(prefix):
            return chunk[len(prefix) :].strip()
    return b""


class PrivateApp:
    """Reject ordinary browser traffic, including requests from other localhost apps."""

    def __init__(self, app, port: int, key: bytes):
        self.app = app
        self.host = f"{HOST}:{port}".encode("ascii")
        self.origin = b"http://" + self.host
        self.key = key

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        path = scope.get("path", "")
        sec_fetch = headers.get(b"sec-fetch-site", b"")
        origin = headers.get(b"origin", b"")
        header_ok = hmac.compare_digest(headers.get(b"x-lixi-session", b""), self.key)
        cookie_ok = hmac.compare_digest(_cookie_value(headers, b"lixi_desktop_session"), self.key)

        # Allow scoped local Agent clients (Antigravity / Codex / Gemini / DeepSeek Harness / Doubao)
        # to call ONLY the Agent Bridge & MCP endpoints using a revocable ``lxag_...`` Bearer token,
        # while strictly rejecting cross-site browser requests and protecting all desktop UI/API routes.
        auth_val = headers.get(b"authorization", b"").strip()
        is_agent_bearer = auth_val.lower().startswith(b"bearer lxag_")
        is_agent_release = (
            scope.get("method") == "POST"
            and re.fullmatch(r"/api/v1/agent-bridge/jobs/[1-9][0-9]*/release", path) is not None
        )
        is_agent_endpoint = (
            path == "/mcp"
            or path in ("/api/v1/agent-bridge/heartbeat", "/api/v1/agent-bridge/jobs/next")
            or is_agent_release
            or (
                path.startswith("/api/v1/agent-bridge/jobs/")
                and (path.endswith("/claim") or path.endswith("/submit") or "/images/" in path)
            )
        )
        is_agent_schema = path in (
            "/api/v1/agent-bridge/tools-schema",
            "/api/v1/agent-bridge/openapi-plugin.json",
        )
        is_one_time_export = (
            scope.get("method") == "GET"
            and path.startswith("/api/v1/agent-bridge/draft-exports/lxexp_")
            and (not origin)
            and (not sec_fetch or sec_fetch == b"none")
        )
        agent_ok = (
            is_one_time_export
            or ((not origin) and (not sec_fetch) and ((is_agent_endpoint and is_agent_bearer) or is_agent_schema))
        )

        if (
            headers.get(b"host") != self.host
            or (origin and origin != self.origin)
            or (sec_fetch and sec_fetch not in (b"same-origin", b"none"))
            or not (header_ok or cookie_ok or agent_ok)
        ):
            return await Response(status_code=403)(scope, receive, send)

        async def protected_send(message):
            if message["type"] == "http.response.start":
                extra = message.setdefault("headers", [])
                if not scope["path"].startswith("/assets/"):
                    extra.append((b"cache-control", b"no-store"))
                extra.extend(
                    [
                        (b"referrer-policy", b"no-referrer"),
                        (b"x-content-type-options", b"nosniff"),
                        (
                            b"content-security-policy",
                            (
                                b"default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                b"img-src 'self' data: blob:; font-src 'self' data:; frame-ancestors 'none'; "
                                b"object-src 'none'; base-uri 'none'; form-action 'self'"
                            ),
                        ),
                    ]
                )
            await send(message)

        return await self.app(scope, receive, protected_send)


def _write_runtime_endpoint(home: Path, port: int) -> Path:
    """Publish the active local desktop loopback URL (non-sensitive) for MCP stdio auto-discovery."""
    import json
    from datetime import timezone

    target = home / "desktop-runtime.json"
    tmp = home / f".desktop-runtime.{os.getpid()}.tmp"
    payload = {
        "url": f"http://{HOST}:{port}",
        "host": HOST,
        "port": int(port),
        "pid": os.getpid(),
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)
    return target


def _clear_runtime_endpoint(home: Path) -> None:
    import json

    target = home / "desktop-runtime.json"
    try:
        if not target.is_file():
            return
        data = json.loads(target.read_text(encoding="utf-8"))
        if int(data.get("pid") or 0) == os.getpid():
            target.unlink(missing_ok=True)
    except Exception:
        pass


class DesktopServer(uvicorn.Server):
    def __init__(self, config, home: Path):
        super().__init__(config)
        self._desktop_home = home

    async def startup(self, sockets=None):
        await super().startup(sockets)
        if self.started and not self.should_exit:
            active_port = int(sockets[0].getsockname()[1])
            try:
                _write_runtime_endpoint(self._desktop_home, active_port)
            except Exception:
                pass
            try:
                from app.services.runtime_logs import log_event

                log_event(
                    "INFO",
                    "desktop",
                    "desktop.ready",
                    f"桌面端本机服务就绪（127.0.0.1:{active_port}，PID={os.getpid()}）",
                )
            except Exception:
                pass
            print("READY " + str(active_port), flush=True)


def main():
    # Only anonymous pipes carry keys. stdout is reserved for the readiness handshake.
    signing_key = sys.stdin.readline().strip()
    token = sys.stdin.readline().strip()
    if len(signing_key) < 40 or len(token) < 40:
        raise RuntimeError("Missing desktop session")
    home = Path(sys.argv[1]).resolve()
    print("STAGE 正在检查数据目录与运行配置…", flush=True)
    configure(home, signing_key)
    print("STAGE 正在核验数据结构与备份快照…", flush=True)
    backup_before_upgrade(home)
    del signing_key
    print("STAGE 正在加载题库与教学引擎…", flush=True)
    from app.main import app

    app.mount("/", StaticFiles(directory=WEB, html=True))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((HOST, PORT))
        except OSError:
            # Never attach to an unrelated process that has claimed our preferred port.
            sock.bind((HOST, 0))
        port = sock.getsockname()[1]
        server = DesktopServer(
            uvicorn.Config(
                PrivateApp(app, port, token.encode("ascii")),
                host=HOST,
                port=port,
                proxy_headers=False,
                access_log=False,
                log_level="error",
                ws="none",
                timeout_graceful_shutdown=5,
                lifespan="on",
            ),
            home,
        )
        finished = threading.Event()

        def watch_window():
            # EOF also happens if Windows terminates the desktop host unexpectedly.
            sys.stdin.buffer.read(1)
            server.should_exit = True
            if not finished.wait(10):
                _clear_runtime_endpoint(home)
                os._exit(1)

        threading.Thread(target=watch_window, daemon=True).start()
        try:
            server.run(sockets=[sock])
        finally:
            try:
                from app.services.worker_host import stop_all_managed_workers

                stop_all_managed_workers()
            except Exception:
                pass
            _clear_runtime_endpoint(home)
            finished.set()


if __name__ == "__main__":
    main()
