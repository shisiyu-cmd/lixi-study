"""AI settings, provider/model discovery, and vision connectivity test routes."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.common import reserve_vision
from app.api.deps import get_active_teacher_tenant, owner
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Tenant, TenantMembership
from app.models.learning import Quota
from app.schemas.schemas import TenantAISettingsUpdate
from app.services.ai_providers import (
    fetch_available_models,
    resolve_provider_runtime,
    serialize_providers,
    validate_provider_selection,
)
from app.services.build_info import get_build_info
from app.services.ocr_bridge import local_ocr_status
from app.services.parser.vision_parser import test_vision_connection

router = APIRouter(prefix="/api/v1")


@router.get("/system/build-info")
def system_build_info():
    """Return safe non-sensitive build/version/schema/question-bank metadata."""
    return get_build_info()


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
    return {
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
    db: Session = Depends(get_db),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    tenant, _ = owner(ctx)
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
