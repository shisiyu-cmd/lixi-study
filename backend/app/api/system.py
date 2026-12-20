"""AI settings and vision connectivity test routes."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.common import reserve_vision
from app.api.deps import get_active_teacher_tenant, owner
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Tenant, TenantMembership
from app.models.learning import Quota
from app.schemas.schemas import TenantAISettingsUpdate
from app.services.ocr_bridge import local_ocr_status
from app.services.parser.vision_parser import test_vision_connection

router = APIRouter(prefix="/api/v1")


@router.get("/system/ai-settings")
def get_ai_settings(
    db: Session = Depends(get_db),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    tenant, _ = ctx
    settings = get_settings()
    usage = db.get(Quota, (tenant.id, date.today().strftime("%Y-%m")))
    return {
        "calls": usage.calls if usage else 0,
        "pages": usage.pages if usage else 0,
        "limit": settings.VISION_MONTHLY_LIMIT,
        "has_api_key": bool(settings.VISION_API_KEY.strip()),
        "effective_base_url": settings.VISION_BASE_URL,
        "effective_model": tenant.vision_model or settings.VISION_MODEL,
        "tenant_base_url": tenant.vision_base_url,
        "tenant_model": tenant.vision_model,
        "fallback_demo_enabled": False,
        "local_ocr": local_ocr_status(),
    }


@router.put("/system/ai-settings")
def update_ai_settings(
    payload: TenantAISettingsUpdate,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = owner(ctx)
    if payload.vision_base_url and payload.vision_base_url.strip() != get_settings().VISION_BASE_URL:
        raise HTTPException(400, "服务地址仅允许在服务器配置")
    tenant.vision_base_url = (payload.vision_base_url or "").strip() or None
    tenant.vision_model = (payload.vision_model or "").strip() or None
    db.commit()
    return {"ok": True, "vision_base_url": tenant.vision_base_url, "vision_model": tenant.vision_model}


@router.post("/system/test-vision")
def test_vision(
    db: Session = Depends(get_db),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    tenant, _ = owner(ctx)
    if get_settings().VISION_API_KEY.strip():
        reserve_vision(db, tenant.id, 0)
    return test_vision_connection(
        base_url_override=tenant.vision_base_url,
        model_override=tenant.vision_model,
    )
