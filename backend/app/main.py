from contextlib import asynccontextmanager
import secrets
import time
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.deps import backfill
from app.services.build_info import PRODUCT_VERSION
from app.services.runtime_logs import log_event
from app.api.learning import expire_accounts, router as learning_router
import asyncio
from contextlib import suppress
from app.api.agent_bridge import router as agent_bridge_router
from app.api.blueprints import router as blueprints_router
from app.api.classroom_join import router as classroom_join_router
from app.api.grading_stream import router as grading_stream_router
from app.api.knowledge import router as knowledge_router
from app.api.maintenance import router as maintenance_router
from app.api.panorama import router as panorama_router
from app.api.papers import router as papers_router
from app.api.paper_drafts import router as drafts_router
from app.api.question_bank_private import router as private_bank_router
from app.api.routes import router as api_router
from app.api.workbench import router as workbench_router
from app.api.workspace import router as workspace_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine, ensure_schema_migrations
from app.seeds.demo_data import seed_demo_workspace
from app.seeds.knowledge_graph import seed_knowledge_graph
from app.services.distiller import seed_default_pep_cards


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if _app.dependency_overrides:
        yield
        return
    if settings.APP_ENV != "development" and (
        len(settings.SECRET_KEY) < 32 or settings.SECRET_KEY.startswith(("dev-secret", "change-this"))
    ):
        raise RuntimeError("请在后端配置独立的 SECRET_KEY")
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    db = SessionLocal()
    try:
        seed_knowledge_graph(db)
        seed_default_pep_cards(db)
        from app.services.knowledge_extras import seed_knowledge_extras

        seed_knowledge_extras(db)
        demo = settings.APP_ENV == "development"
        if demo:
            seed_demo_workspace(db)
        backfill(db, demo)
        expire_accounts(db)
        from app.services.worker_host import cleanup_orphaned_managed_tokens

        cleanup_orphaned_managed_tokens(db)
    finally:
        db.close()

    async def cleanup():
        while True:
            await asyncio.sleep(3600)
            with SessionLocal() as session:
                expire_accounts(session)

    task = asyncio.create_task(cleanup())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


settings = get_settings()
app = FastAPI(
    title=settings.APP_NAME,
    version=PRODUCT_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _classify_request_category(path: str) -> str:
    if path == "/mcp":
        return "mcp"
    if "/agent-bridge/" in path:
        return "agent_bridge"
    if "/omr" in path:
        return "omr"
    if "/submissions" in path or "/grading" in path:
        return "grading"
    if "/paper-drafts" in path or "/papers" in path:
        return "paper"
    if "/knowledge" in path:
        return "knowledge"
    if "/auth/" in path:
        return "auth"
    if "/system/update" in path:
        return "updater"
    if "/system/" in path or "/maintenance" in path:
        return "system"
    return "http"


class StructuredDiagnosticsMiddleware:
    """Pure ASGI diagnostics middleware (zero BaseHTTPMiddleware task-group overhead on SSE streams)."""

    def __init__(self, asgi_app):
        self.app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)

        hdrs = {k.lower(): v.decode("latin-1") for k, v in (scope.get("headers") or ())}
        req_id = hdrs.get("x-request-id") or secrets.token_hex(4)
        state = scope.setdefault("state", {})
        state["request_id"] = req_id
        t0 = time.perf_counter()
        raw_tid = hdrs.get("x-tenant-id")
        req_tid = int(raw_tid) if raw_tid and raw_tid.isdigit() else None
        method = str(scope.get("method") or "GET")
        path = str(scope.get("path") or "/")
        cat = _classify_request_category(path)
        status_code: int | None = None

        async def send_wrapper(message):
            nonlocal status_code
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status") or 200)
                headers = list(message.get("headers") or ())
                headers.append((b"x-request-id", req_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            ms = (time.perf_counter() - t0) * 1000.0
            eff_tid = state.get("tenant_id", req_tid)
            log_event(
                "ERROR",
                cat,
                "http.unhandled_exception",
                f"{method} {path} 发生未捕获异常：{type(exc).__name__}: {exc}",
                tenant_id=eff_tid,
                request_id=req_id,
                status_code=500,
                duration_ms=ms,
                path=f"{method} {path}",
                exc=exc,
            )
            raise

        if status_code is not None and status_code >= 400:
            ms = (time.perf_counter() - t0) * 1000.0
            eff_tid = state.get("tenant_id", req_tid)
            if status_code >= 500:
                log_event(
                    "ERROR",
                    cat,
                    "http.5xx",
                    f"{method} {path} 返回 HTTP {status_code}",
                    tenant_id=eff_tid,
                    request_id=req_id,
                    status_code=status_code,
                    duration_ms=ms,
                    path=f"{method} {path}",
                )
            elif not (path == "/api/v1/auth/me" and status_code == 401):
                log_event(
                    "WARNING",
                    cat,
                    "http.4xx",
                    f"{method} {path} 返回 HTTP {status_code}",
                    tenant_id=eff_tid,
                    request_id=req_id,
                    status_code=status_code,
                    duration_ms=ms,
                    path=f"{method} {path}",
                )


app.add_middleware(StructuredDiagnosticsMiddleware)

app.include_router(api_router)
app.include_router(learning_router)
app.include_router(papers_router)
app.include_router(drafts_router)
app.include_router(private_bank_router)
app.include_router(blueprints_router)
app.include_router(knowledge_router)
app.include_router(grading_stream_router)
app.include_router(panorama_router)
app.include_router(classroom_join_router)
app.include_router(workbench_router)
app.include_router(workspace_router)
app.include_router(maintenance_router)
app.include_router(agent_bridge_router)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME}


@app.get("/ready", include_in_schema=False)
def readiness():
    from fastapi import HTTPException
    from sqlalchemy import text
    from app.services.shared_candidates import connection

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM draft_dispatches WHERE 1=0"))
        cache = connection()
        if cache is not None:
            cache.ping()
    except Exception as exc:
        raise HTTPException(503, "服务准备中") from exc
    return {"status": "ready", "version": PRODUCT_VERSION}
