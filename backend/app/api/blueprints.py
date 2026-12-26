"""Exam blueprints and AI-verified single-node variant endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_active_teacher_tenant, get_current_user
from app.api.learning import tenant_header
from app.core.database import get_db
from app.models.entities import KnowledgeNode
from app.schemas.schemas import StageType, SubjectType
from app.services.agent_bridge import (
    build_agent_prompt_for_job,
    enqueue_agent_job,
    ensure_agent_route_claimable,
    has_active_agent_route,
    resolve_agent_for_job_type,
    serialize_job,
)
from app.services.ai_variant import generate_verified_ai_variant
from app.services.tiered_bank import EXAM_BLUEPRINTS

router = APIRouter(prefix="/api/v1")


@router.get("/blueprints")
def list_blueprints(
    stage: StageType | None = None,
    subject: SubjectType | None = None,
):
    out = []
    for bp in EXAM_BLUEPRINTS:
        if stage and bp["stage"] not in ("all", stage):
            continue
        if subject and bp["subject"] not in ("all", subject):
            continue
        out.append(bp)
    return out


class AIVariantRequest(BaseModel):
    node_id: int
    tier: Literal["basic", "medium", "hard"] = "medium"
    choice: bool = False


@router.post("/papers/ai-variant")
def create_ai_verified_variant(
    body: AIVariantRequest,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    node = db.get(KnowledgeNode, body.node_id)
    if not node:
        raise HTTPException(404, "知识点不存在")
    base_url_override = None
    model_override = None
    tenant = None
    member = None
    try:
        tenant, member = get_active_teacher_tenant(user, tid, db)
        base_url_override = tenant.vision_base_url
        model_override = tenant.vision_model
    except HTTPException:
        pass
    if tenant is not None and member is not None and ensure_agent_route_claimable(
        db, tenant, job_type="ai_variant", subject=node.subject
    ):
        pref_agent, _ = resolve_agent_for_job_type(tenant, "ai_variant")
        job = enqueue_agent_job(
            db,
            tenant=tenant,
            created_by=member.user_id,
            subject=node.subject,
            job_type="ai_variant",
            resource_kind="node",
            resource_id=node.id,
            payload={
                "node_id": node.id,
                "node_code": node.code,
                "node_name": node.name,
                "stage": node.stage,
                "subject": node.subject,
                "tier": body.tier,
                "choice": body.choice,
                "question_kind": "single_choice" if body.choice else "blank",
                "points": 5,
            },
        )
        job_out = serialize_job(job)
        job_out["prompt"] = build_agent_prompt_for_job(job)
        baseline = generate_verified_ai_variant(
            db,
            node,
            tier=body.tier,
            choice=body.choice,
            use_ai=False,
        )
        baseline["provider"] = f"agent:{pref_agent}:queued"
        baseline["agent_queued"] = True
        baseline["agent_job"] = job_out
        return baseline
    return generate_verified_ai_variant(
        db,
        node,
        tier=body.tier,
        choice=body.choice,
        base_url_override=base_url_override,
        model_override=model_override,
    )
