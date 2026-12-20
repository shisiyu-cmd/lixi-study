"""Exam blueprints and AI-verified single-node variant endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import KnowledgeNode
from app.schemas.schemas import StageType, SubjectType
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
    db: Session = Depends(get_db),
):
    node = db.get(KnowledgeNode, body.node_id)
    if not node:
        raise HTTPException(404, "知识点不存在")
    return generate_verified_ai_variant(db, node, tier=body.tier, choice=body.choice)
