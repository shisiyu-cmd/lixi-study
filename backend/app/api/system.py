"""AI settings, provider/model discovery, and vision connectivity test routes."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.common import reserve_vision
from app.api.deps import get_active_teacher_tenant, owner
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Tenant, TenantMembership
from app.models.learning import AgentToken, Quota
from app.schemas.schemas import TenantAISettingsUpdate
from app.services.agent_bridge import (
    detect_local_agent_clis,
    has_active_agent_route,
    resolve_agent_for_job_type,
    selected_agent_info,
    serialize_token,
)
from app.services.ai_providers import (
    fetch_available_models,
    resolve_provider_runtime,
    serialize_providers,
    validate_provider_selection,
)
from app.services.build_info import get_build_info
from app.services.ocr_bridge import local_ocr_status
from app.services.parser.vision_parser import test_vision_connection
from app.services.updater import check_for_updates, rollback_desktop_update, stream_desktop_update

router = APIRouter(prefix="/api/v1")


@router.post("/system/school-entry")
def school_entry(origin: str = Body(..., embed=True, max_length=253), ctx=Depends(get_active_teacher_tenant)):
    """Encode only a public login origin, with no session material or outbound requests."""
    import base64
    import io
    import re
    from urllib.parse import urlsplit

    import qrcode

    try:
        match = re.fullmatch(r"https://([a-zA-Z0-9.-]+)(?::[0-9]{1,5})?/?", origin)
        parsed = urlsplit(origin)
        hostname = parsed.hostname or ""
        if (not match or parsed.port == 0 or "." not in hostname
                or not re.fullmatch(r"[a-z]{2,63}", hostname.split(".")[-1])
                or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                       for label in hostname.split("."))):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "只填写学校 HTTPS 域名和可选端口，请去掉路径、参数和登录信息")
    clean = origin.rstrip("/").lower()
    image = io.BytesIO()
    qrcode.make(clean).save(image, format="PNG")
    return {"origin": clean, "qr": base64.b64encode(image.getvalue()).decode("ascii")}


@router.get("/system/build-info")
def system_build_info():
    """Return safe non-sensitive build/version/schema/question-bank metadata."""
    return get_build_info()


@router.get("/system/update/check")
def check_system_update(
    request: Request,
    force: bool = False,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    """Check GitHub Releases for a newer desktop version (cached 5 min unless force=true)."""
    tenant, _ = ctx
    request.state.tenant_id = tenant.id
    return check_for_updates(force=force, tenant_id=tenant.id)


@router.post("/system/update/stream")
def stream_system_update(
    request: Request,
    force_reinstall: bool = False,
    ctx: tuple[Tenant, TenantMembership] = Depends(owner),
):
    """Stream desktop update progress (SSE): download/resume -> SHA-256 -> backup -> extract -> verify -> stage."""
    tenant, _ = ctx
    request.state.tenant_id = tenant.id
    return StreamingResponse(
        stream_desktop_update(tenant_id=tenant.id, force_reinstall=force_reinstall),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/system/update/rollback")
def rollback_system_update(
    request: Request,
    ctx: tuple[Tenant, TenantMembership] = Depends(owner),
):
    """Stage a safe rollback to ``previous_build`` (Windows desktop owner-only)."""
    tenant, _ = ctx
    request.state.tenant_id = tenant.id
    try:
        return rollback_desktop_update(tenant_id=tenant.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except RuntimeError as exc:
        raise HTTPException(500, str(exc))


@router.get("/system/ai-settings")
def get_ai_settings(
    db: Session = Depends(get_db),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    tenant, _ = ctx
    settings = get_settings()
    usage = db.get(Quota, (tenant.id, date.today().strftime("%Y-%m")))
    provider_id, eff_base_url, api_key, eff_model = resolve_provider_runtime(
        base_url_override=tenant.vision_base_url,
        model_override=tenant.vision_model,
    )
    vis_eff, vis_name = resolve_agent_for_job_type(tenant, "grade_submission")
    rea_eff, rea_name = resolve_agent_for_job_type(tenant, "ai_variant")
    return {
        "ai_execution_mode": tenant.ai_execution_mode or "agent_first",
        "preferred_agent": tenant.preferred_agent or "antigravity",
        "vision_agent": tenant.vision_agent or "",
        "vision_agent_effective": vis_eff,
        "vision_agent_name": vis_name,
        "reasoning_agent": tenant.reasoning_agent or "",
        "reasoning_agent_effective": rea_eff,
        "reasoning_agent_name": rea_name,
        "calls": usage.calls if usage else 0,
        "pages": usage.pages if usage else 0,
        "limit": settings.VISION_MONTHLY_LIMIT,
        "has_api_key": bool(api_key),
        "provider_id": provider_id,
        "effective_base_url": eff_base_url,
        "effective_model": eff_model,
        "tenant_base_url": tenant.vision_base_url,
        "tenant_model": tenant.vision_model,
        "providers": serialize_providers(),
        "fallback_demo_enabled": False,
        "local_ocr": local_ocr_status(),
    }


@router.get("/system/ai-models")
def list_ai_models(
    provider_id: str | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    tenant, _ = ctx
    try:
        return fetch_available_models(
            provider_id=provider_id,
            base_url_override=None if provider_id else tenant.vision_base_url,
            current_model=tenant.vision_model,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.put("/system/ai-settings")
def update_ai_settings(
    payload: TenantAISettingsUpdate,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = owner(ctx)
    try:
        spec, canonical_url = validate_provider_selection(
            provider_id=payload.provider_id,
            base_url=payload.vision_base_url,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    tenant.vision_base_url = canonical_url
    tenant.vision_model = (payload.vision_model or "").strip() or spec.default_model
    db.commit()
    return {
        "ok": True,
        "provider_id": spec.id,
        "vision_base_url": tenant.vision_base_url,
        "vision_model": tenant.vision_model,
    }


@router.post("/system/test-vision")
def test_vision(
    payload: TenantAISettingsUpdate | None = Body(default=None),
    force_api: bool = False,
    db: Session = Depends(get_db),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    tenant, _ = owner(ctx)
    if not force_api and payload is None and (
        tenant.ai_execution_mode == "agent_only" or has_active_agent_route(db, tenant)
    ):
        pref_id, pref_name, mode = selected_agent_info(tenant)
        vis_id, vis_name = resolve_agent_for_job_type(tenant, "grade_submission")
        rea_id, rea_name = resolve_agent_for_job_type(tenant, "ai_variant")
        active_tokens = (
            db.query(AgentToken)
            .filter(AgentToken.tenant_id == tenant.id, AgentToken.revoked.is_(False))
            .all()
        )
        clis = detect_local_agent_clis()

        def _check_channel(target_id: str, target_name: str) -> tuple[bool, str]:
            matches = [
                serialize_token(t)
                for t in active_tokens
                if (target_id == "any" or t.agent_kind == target_id) and t.can_write
            ]
            on = [t for t in matches if t["online"]]
            cli_ok = bool(clis.get(target_id))
            if on:
                return True, f"「{target_name}」已在线（活跃可写令牌 {len(on)} 个）"
            if matches or cli_ok:
                return True, f"「{target_name}」已就绪（可写令牌 {len(matches)} 个）"
            return False, f"「{target_name}」尚未签发可写令牌"

        if vis_id != rea_id:
            vis_ok, vis_msg = _check_channel(vis_id, vis_name)
            rea_ok, rea_msg = _check_channel(rea_id, rea_name)
            all_ok = vis_ok and rea_ok
            tail = (
                "识图与推理双路 Agent 均已就绪，免 API Key。"
                if all_ok
                else "请为缺少令牌的目标 Agent 签发令牌后再使用对应功能。"
            )
            return {
                "ok": all_ok,
                "mode": "agent",
                "message": f"双路分流检测：识图通道{vis_msg}；推理通道{rea_msg}。{tail}",
            }

        matching = [serialize_token(t) for t in active_tokens if pref_id == "any" or t.agent_kind == pref_id]
        online = [t for t in matching if t["online"]]
        cli_ready = bool(clis.get(pref_id))
        if online:
            return {
                "ok": True,
                "mode": "agent",
                "message": f"所选 Agent「{pref_name}」已在线连接（活跃令牌 {len(online)} 个），全站 7 项 AI 调用均自动走该 Agent（免 API Key）。",
            }
        if matching or cli_ready:
            return {
                "ok": True,
                "mode": "agent",
                "message": f"所选 Agent「{pref_name}」已启用（已签发令牌 {len(matching)} 个），全站 AI 任务将自动派发到该 Agent 队列并等待其通过 MCP/HTTP 回写。",
            }
        return {
            "ok": False,
            "mode": "agent",
            "message": f"当前为「{mode}」模式（目标 Agent：{pref_name}），尚未签发该 Agent 令牌，请点击上方「签发 Agent 令牌」完成接入。",
        }
    base_override = tenant.vision_base_url
    model_override = tenant.vision_model
    if payload is not None:
        if payload.provider_id or payload.vision_base_url:
            try:
                _, base_override = validate_provider_selection(
                    provider_id=payload.provider_id,
                    base_url=payload.vision_base_url,
                )
            except ValueError as exc:
                raise HTTPException(400, str(exc))
        if payload.vision_model and payload.vision_model.strip():
            model_override = payload.vision_model.strip()
    _, _, api_key, _ = resolve_provider_runtime(
        base_url_override=base_override,
        model_override=model_override,
    )
    if api_key:
        reserve_vision(db, tenant.id, 0)
    return test_vision_connection(
        base_url_override=base_override,
        model_override=model_override,
    )
