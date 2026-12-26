"""Knowledge Library API: textbook-mandatory experiment library (Phase 4)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.common import reserve_vision
from app.api.deps import bearer_scheme, check_subject, get_active_teacher_tenant, owner
from app.core.database import get_db
from app.core.security import decode_access_token
from app.schemas.schemas import KnowledgeGraphOut, KnowledgeNodeOut
from app.seeds.knowledge_graph import SUBJECT_ERROR_TYPES
from app.models.entities import KnowledgeEdge, KnowledgeNode, TenantMembership, User
from app.models.learning import Closure, KnowledgeCard, TenantKnowledgeCard
from app.services.agent_bridge import (
    build_agent_prompt_for_job,
    enqueue_agent_job,
    ensure_agent_route_claimable,
    has_active_agent_route,
    resolve_agent_for_job_type,
    serialize_job,
)
from app.services.distiller import distill_textbook_section
from app.services.knowledge_extras import list_experiments
from app.services.tiered_bank import available_tiers_for_code

router = APIRouter(prefix="/api/v1")


@router.get("/knowledge/experiments")
def get_knowledge_experiments(
    stage: Literal["junior", "senior"] | None = Query(default=None),
    subject: Literal["math", "physics", "chemistry", "biology"] | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """PEP textbook mandatory experiments: principle, parametric apparatus SVG, steps, data formula, error tips."""
    items = list_experiments(db, stage, subject)
    return {
        "stage": stage or "all",
        "subject": subject or "all",
        "count": len(items),
        "items": items,
    }


class DistillRequest(BaseModel):
    node_id: int
    textbook_book: str = Field(min_length=1, max_length=120)
    section_title: str = Field(min_length=1, max_length=160)
    raw_text: str = Field(min_length=10, max_length=12000)
    offline_only: bool = False


@router.post("/knowledge/distill")
def distill_knowledge(
    body: DistillRequest,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = owner(ctx)
    node = db.get(KnowledgeNode, body.node_id)
    if not node:
        raise HTTPException(404, "知识点不存在")
    check_subject(db, member, node.subject)
    if not body.offline_only and ensure_agent_route_claimable(
        db, tenant, job_type="distill_card", subject=node.subject, require_owner=True
    ):
        pref_agent, _ = resolve_agent_for_job_type(tenant, "distill_card")
        job = enqueue_agent_job(
            db,
            tenant=tenant,
            created_by=member.user_id,
            subject=node.subject,
            job_type="distill_card",
            resource_kind="node",
            resource_id=node.id,
            payload={
                "node_id": node.id,
                "node_code": node.code,
                "node_name": node.name,
                "stage": node.stage,
                "subject": node.subject,
                "textbook_book": body.textbook_book.strip(),
                "section_title": body.section_title.strip(),
                "raw_text": body.raw_text.strip()[:6000],
            },
        )
        job_out = serialize_job(job)
        job_out["prompt"] = build_agent_prompt_for_job(job)
        return {
            "node_id": node.id,
            "code": node.code,
            "name": node.name,
            "textbook_book": body.textbook_book.strip(),
            "section_title": body.section_title.strip(),
            "provider": f"agent:{pref_agent}:queued",
            "agent_queued": True,
            "agent_job": job_out,
        }
    return distill_textbook_section(
        db,
        node,
        body.textbook_book.strip(),
        body.section_title.strip(),
        body.raw_text.strip(),
        offline_only=body.offline_only,
        base_url_override=tenant.vision_base_url,
        model_override=tenant.vision_model,
        reserve_fn=lambda: reserve_vision(db, tenant.id, 0),
        tenant_id=tenant.id,
    )


def _resolve_optional_tenant_id(
    db: Session,
    credentials: HTTPAuthorizationCredentials | None,
    x_tenant_id: int | None,
    *,
    subject: str | None = None,
) -> int | None:
    """Resolve authenticated teacher/agent tenant ID without requiring auth on public baseline reads.

    Enforces live ``TenantMembership`` (owner/teacher), token ``subjects`` scope, and teacher ``Assignment``
    so removed members or out-of-subject tokens automatically fall back to the public baseline card ONLY.
    """
    if not credentials or not credentials.credentials:
        return None
    raw = credentials.credentials.strip()
    if raw.startswith("lxag_"):
        from app.models.learning import AgentToken, Assignment
        from app.services.agent_bridge import hash_agent_token

        tok = (
            db.query(AgentToken)
            .filter(AgentToken.token_hash == hash_agent_token(raw), AgentToken.revoked.is_(False))
            .first()
        )
        if not tok:
            return None
        mem = (
            db.query(TenantMembership)
            .filter_by(tenant_id=tok.tenant_id, user_id=tok.user_id)
            .first()
        )
        if not mem or mem.role not in ("owner", "teacher"):
            return None
        if subject:
            if tok.subjects and subject not in tok.subjects:
                return None
            if mem.role != "owner":
                has_subj = (
                    db.query(Assignment.id)
                    .filter_by(teacher_id=mem.user_id, tenant_id=mem.tenant_id, subject=subject)
                    .first()
                    is not None
                )
                if not has_subj:
                    return None
        return tok.tenant_id
    payload = decode_access_token(raw)
    if not payload or "sub" not in payload:
        return None
    try:
        uid = int(payload["sub"])
    except (TypeError, ValueError):
        return None
    user = db.get(User, uid)
    closure = db.get(Closure, uid) if user else None
    if not user or (closure and closure.closed):
        return None
    q = db.query(TenantMembership).filter(
        TenantMembership.user_id == user.id,
        TenantMembership.role.in_(["owner", "teacher"]),
    )
    if x_tenant_id is not None:
        q = q.filter(TenantMembership.tenant_id == x_tenant_id)
    mem = q.order_by(TenantMembership.id).first()
    if not mem:
        return None
    if subject and mem.role != "owner":
        from app.models.learning import Assignment

        has_subj = (
            db.query(Assignment.id)
            .filter_by(teacher_id=mem.user_id, tenant_id=mem.tenant_id, subject=subject)
            .first()
            is not None
        )
        if not has_subj:
            return None
    return mem.tenant_id


@router.get("/knowledge/cards/{node_id}")
def get_knowledge_card(
    node_id: int,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    db: Session = Depends(get_db),
):
    node = db.get(KnowledgeNode, node_id)
    if not node:
        raise HTTPException(404, "知识点不存在")
    from app.services.knowledge_extras import serialize_effective_card

    tenant_id = _resolve_optional_tenant_id(db, credentials, x_tenant_id, subject=node.subject)
    card_payload = serialize_effective_card(db, node, tenant_id=tenant_id)
    return {
        "node_id": node.id,
        "code": node.code,
        "name": node.name,
        "stage": node.stage,
        "subject": node.subject,
        "module": node.module,
        "chapter": node.chapter,
        "tiers": available_tiers_for_code(node.code),
        "card": card_payload,
    }


@router.get("/knowledge-graph", response_model=KnowledgeGraphOut)
def get_knowledge_graph(
    stage: Literal["junior", "senior"],
    subject: Literal["math", "physics", "chemistry", "biology"],
    db: Session = Depends(get_db),
):
    nodes = (
        db.query(KnowledgeNode)
        .filter(KnowledgeNode.stage == stage, KnowledgeNode.subject == subject)
        .order_by(KnowledgeNode.code.asc())
        .all()
    )
    node_ids = {n.id for n in nodes}
    edges = (
        db.query(KnowledgeEdge)
        .filter(
            KnowledgeEdge.source_node_id.in_(node_ids),
            KnowledgeEdge.target_node_id.in_(node_ids),
        )
        .all()
        if node_ids
        else []
    )
    from app.models.learning import KnowledgeCard
    from app.services.catalog import PEP_BOOK_TITLES
    from app.services.knowledge_extras import build_tree_path
    from app.services.variants import BANK

    cards = (
        {c.node_id: c for c in db.query(KnowledgeCard).filter(KnowledgeCard.node_id.in_(node_ids)).all()}
        if node_ids
        else {}
    )
    book_titles = PEP_BOOK_TITLES.get((stage, subject), {})
    node_out = []
    for n in nodes:
        volume = int(BANK[n.code][0]) if n.code in BANK else 1
        card = cards.get(n.id)
        node_out.append(
            KnowledgeNodeOut(
                id=n.id,
                code=n.code,
                stage=n.stage,
                subject=n.subject,
                module=n.module,
                chapter=n.chapter,
                name=n.name,
                difficulty=n.difficulty,
                curriculum_ref=n.curriculum_ref,
                book=volume,
                book_title=book_titles.get(volume, f"第 {volume} 册"),
                textbook_tree_path=(card.textbook_tree_path if card and card.textbook_tree_path else build_tree_path(n, card)),
            )
        )
    return KnowledgeGraphOut(
        stage=stage,
        subject=subject,
        nodes=node_out,
        edges=[
            {
                "source_node_id": e.source_node_id,
                "target_node_id": e.target_node_id,
                "relation_type": e.relation_type,
            }
            for e in edges
        ],
        error_types=SUBJECT_ERROR_TYPES.get(subject, []),
    )
