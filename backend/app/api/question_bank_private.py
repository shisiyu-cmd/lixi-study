"""V3 Teacher Private Question Bank, 30-Day Anti-Duplicate Preflight Check & Subjective AI Pre-Grading."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.common import _serialize_submission, reserve_vision
from app.api.deps import (
    assert_student_access,
    get_active_teacher_tenant,
    get_current_user,
)
from app.api.learning import tenant_header
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Tenant,
    TenantMembership,
    User,
)
from app.models.learning import Assignment, Paper, TeacherQuestionBankItem
from app.schemas.schemas import StageType, SubjectType
from app.core.rate_limit import ai_innovate_limiter
from app.models.learning import AuditLog
from app.services.agent_bridge import (
    build_agent_prompt_for_job,
    enqueue_agent_job,
    ensure_agent_route_claimable,
    has_active_agent_route,
    resolve_agent_for_job_type,
    serialize_job,
)
from app.services.ai_variant import generate_innovative_question
from app.services.audit import record_audit
from app.services.diagrams import build_question_figure
from app.services.review_hints import review_hints

router = APIRouter(prefix="/api/v1")


@router.get("/open-bank")
def search_open_bank(
    subject: SubjectType,
    stage: StageType,
    q: str = Query("", max_length=80),
    code: str = Query("", max_length=20),
    source: str = Query("", max_length=32),
    kind: Literal["", "single_choice", "multi_choice", "blank","essay_multi_part"] = "",
    solved: bool = False,
    series: Literal["", "inquiry", "variants", "classic"] = "",
    year: int | None = Query(None, ge=2010, le=2023),
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=20),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    from app.services.open_bank import search

    _check_subject(db, ctx, subject)
    return search(subject, stage, q, source, kind, year, offset, limit, solved, series, code=code)


@router.get("/open-bank/stats")
def open_bank_node_stats(
    subject: SubjectType,
    stage: StageType,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Per-node O(1) counts (total, solved, clean_solved) across the 107k open-bank packs."""
    from app.services.open_bank import code_stats

    _check_subject(db, ctx, subject)
    return code_stats(stage, subject)


@router.get("/open-bank/junior/{code}")
def preview_junior_variant(
    code: str,
    variant: int = Query(1, ge=1),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    from app.services.open_bank import junior_variant

    subj = {"JP": "physics", "JC": "chemistry", "JB": "biology"}.get(code[:2])
    if subj:
        _check_subject(db, ctx, subj)
    return junior_variant(code, variant)


def _serialize_bank_item(it: TeacherQuestionBankItem) -> dict[str, Any]:
    return {
        "id": it.id,
        "tenant_id": it.tenant_id,
        "created_by": it.created_by,
        "stage": it.stage,
        "subject": it.subject,
        "node_id": it.node_id,
        "node_code": it.node_code,
        "node_name": it.node_name,
        "title": it.title,
        "stem": it.stem,
        "kind": it.kind,
        "question_kind": it.question_kind,
        "points": it.points,
        "choices": it.choices or [],
        "key": it.key,
        "solution": it.solution,
        "rubric": it.rubric or [],
        "sub_questions": it.sub_questions or [],
        "figure_svg": it.figure_svg,
        "figure_caption": it.figure_caption,
        "is_innovation": bool(it.is_innovation),
        "innovation_type": it.innovation_type,
        "innovation_label": it.innovation_label,
        "context_carrier": it.context_carrier,
        "scaffolding_hints": it.scaffolding_hints or [],
        "tags": it.tags or [],
        "shared_in_tenant": bool(it.shared_in_tenant),
        "source_question_id": it.source_question_id,
        "created_at": it.created_at.isoformat() if it.created_at else None,
    }


def _norm_stem_fp(stem: str) -> str:
    s = re.sub(r"\s+", "", str(stem or "")).lower()
    s = re.sub(r"[\d.]+", "#", s)
    return s[:96]


def _allowed_teacher_subjects(db: Session, tenant_id: int, mem: TenantMembership) -> set[str] | None:
    if mem.role == "owner":
        return None
    return {
        row[0]
        for row in db.query(Assignment.subject)
        .filter_by(tenant_id=tenant_id, teacher_id=mem.user_id)
        .distinct()
        .all()
    }


def _check_subject(db, ctx, subject):
    tenant, member = ctx
    subjects = _allowed_teacher_subjects(db, tenant.id, member)
    if subjects is not None and subject not in subjects:
        raise HTTPException(403, "没有该科任教权限")


def _bank_node(db, node_id, stage, subject):
    node = db.get(KnowledgeNode, node_id)
    if not node or node.subject != subject or (stage and node.stage != stage):
        raise HTTPException(422, "考点必须属于当前学科和学段")
    return node


@router.get("/my-bank")
def list_private_bank(
    subject: SubjectType | None = None,
    stage: StageType | None = None,
    innovation_only: bool = False,
    q: str = Query("", max_length=120),
    offset: int = Query(0, ge=0),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    allowed_subjects = _allowed_teacher_subjects(db, tenant.id, mem)
    if allowed_subjects is not None:
        if subject and subject not in allowed_subjects:
            raise HTTPException(403, "没有该科任教权限")
        if not allowed_subjects:
            return {"count": 0, "items": []}
    query = db.query(TeacherQuestionBankItem).filter(
        TeacherQuestionBankItem.tenant_id == tenant.id,
        or_(
            TeacherQuestionBankItem.created_by == mem.user_id,
            TeacherQuestionBankItem.shared_in_tenant.is_(True),
        ),
    )
    if allowed_subjects is not None:
        query = query.filter(TeacherQuestionBankItem.subject.in_(allowed_subjects))
    if subject:
        query = query.filter(TeacherQuestionBankItem.subject == subject)
    if stage:
        query = query.filter(TeacherQuestionBankItem.stage == stage)
    if innovation_only:
        query = query.filter(TeacherQuestionBankItem.is_innovation.is_(True))
    kw = q.strip().lower()
    if kw:
        query = query.filter(
            or_(
                func.lower(func.coalesce(TeacherQuestionBankItem.stem, "")).contains(kw, autoescape=True),
                func.lower(func.coalesce(TeacherQuestionBankItem.title, "")).contains(kw, autoescape=True),
                func.lower(TeacherQuestionBankItem.node_code).contains(kw, autoescape=True),
                func.lower(func.coalesce(TeacherQuestionBankItem.node_name, "")).contains(kw, autoescape=True),
                func.lower(func.coalesce(TeacherQuestionBankItem.context_carrier, "")).contains(kw, autoescape=True),
            )
        )
    items = query.order_by(TeacherQuestionBankItem.created_at.desc(), TeacherQuestionBankItem.id.desc()).offset(offset).limit(120).all()
    return {"count": query.count(), "items": [
        {**_serialize_bank_item(it), "can_manage": it.created_by == mem.user_id or mem.role == "owner"}
        for it in items
    ]}


class BankItemCreate(BaseModel):
    source_question_id: int | None = None
    stage: StageType | None = None
    subject: SubjectType | None = None
    node_id: int | None = None
    title: str = ""
    stem: str = ""
    kind: str = "manual"
    question_kind: str = "essay_multi_part"
    points: int = Field(default=10, ge=1, le=100)
    choices: list[str] = Field(default_factory=list)
    key: str = ""
    solution: str = ""
    rubric: list[dict] = Field(default_factory=list)
    sub_questions: list[dict] = Field(default_factory=list)
    figure_svg: str | None = None
    figure_caption: str | None = None
    is_innovation: bool = False
    innovation_type: str | None = None
    innovation_label: str | None = None
    context_carrier: str | None = None
    scaffolding_hints: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    shared_in_tenant: bool = True


@router.post("/my-bank")
def save_to_private_bank(
    body: BankItemCreate,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    user: User = Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """Save a curated question manually OR one-click capture from a reviewed exam QuestionRecord."""
    tenant, _ = ctx
    if body.source_question_id:
        qr = (
            db.query(QuestionRecord)
            .options(
                joinedload(QuestionRecord.submission).joinedload(ExamSubmission.exam),
                joinedload(QuestionRecord.knowledge_links).joinedload(QuestionKnowledgeLink.knowledge_node),
                joinedload(QuestionRecord.evidence),
            )
            .filter(QuestionRecord.id == body.source_question_id)
            .first()
        )
        if not qr or not qr.submission or qr.submission.tenant_id != tenant.id:
            raise HTTPException(404, "原卷题目不存在或无权访问")
        sub = qr.submission
        _check_subject(db, ctx, sub.exam.subject)
        assert_student_access(db, user, sub.student_id, tid, sub.exam.subject)
        first_node = qr.knowledge_links[0].knowledge_node if qr.knowledge_links else None
        stem = (body.stem or qr.stem_latex or "").strip()
        if not stem:
            raise HTTPException(422, "题干为空，无法收录")
        svg, cap = None, None
        if first_node:
            fig = build_question_figure(first_node.code, stem, qr.figure_desc)
            if fig:
                svg, cap = fig
        item = TeacherQuestionBankItem(
            tenant_id=tenant.id,
            created_by=user.id,
            stage=sub.exam.stage,
            subject=sub.exam.subject,
            node_id=first_node.id if first_node else None,
            node_code=first_node.code if first_node else "",
            node_name=first_node.name if first_node else "",
            title=body.title or f"源自《{sub.exam.title}》第{qr.question_no}题",
            stem=stem,
            kind="choice" if qr.question_type == "choice" else "manual",
            question_kind="single_choice" if qr.question_type == "choice" else "essay_multi_part",
            points=max(1, int(round(qr.max_score or body.points))),
            choices=body.choices,
            key=body.key,
            solution=body.solution or qr.ai_analysis or "",
            rubric=body.rubric or [
                {"name": step["name"], "points": step["points"]}
                for step in ((qr.evidence.hits or []) if qr.evidence else [])
                if step.get("name") and step.get("points")
            ],
            sub_questions=body.sub_questions,
            figure_svg=body.figure_svg or svg,
            figure_caption=body.figure_caption or cap or qr.figure_desc,
            is_innovation=body.is_innovation,
            innovation_type=body.innovation_type,
            innovation_label=body.innovation_label,
            context_carrier=body.context_carrier,
            scaffolding_hints=body.scaffolding_hints,
            tags=body.tags or ([qr.error_type] if qr.error_type else []),
            shared_in_tenant=body.shared_in_tenant,
            source_question_id=qr.id,
        )
    else:
        if not body.stem.strip() or not body.subject:
            raise HTTPException(422, "请填写学科与题干")
        _check_subject(db, ctx, body.subject)
        node = _bank_node(db, body.node_id, body.stage, body.subject) if body.node_id is not None else None
        stage_val = body.stage or (node.stage if node else "senior")
        item = TeacherQuestionBankItem(
            tenant_id=tenant.id,
            created_by=user.id,
            stage=stage_val,
            subject=body.subject,
            node_id=node.id if node else None,
            node_code=node.code if node else "",
            node_name=node.name if node else "",
            title=body.title or (body.context_carrier or (node.name if node else "校本收录题")),
            stem=body.stem.strip(),
            kind=body.kind,
            question_kind=body.question_kind,
            points=body.points,
            choices=body.choices,
            key=body.key,
            solution=body.solution,
            rubric=body.rubric,
            sub_questions=body.sub_questions,
            figure_svg=body.figure_svg,
            figure_caption=body.figure_caption,
            is_innovation=body.is_innovation,
            innovation_type=body.innovation_type,
            innovation_label=body.innovation_label,
            context_carrier=body.context_carrier,
            scaffolding_hints=body.scaffolding_hints,
            tags=body.tags,
            shared_in_tenant=body.shared_in_tenant,
        )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _serialize_bank_item(item)


class BankItemUpdate(BaseModel):
    node_id: int | None = Field(default=None, gt=0)
    title: str | None = Field(default=None, max_length=200)
    stem: str | None = Field(default=None, min_length=1, max_length=4000)
    points: int | None = Field(default=None, ge=1, le=100)
    key: str | None = Field(default=None, max_length=500)
    solution: str | None = Field(default=None, max_length=4000)
    shared_in_tenant: bool | None = None


@router.put("/my-bank/{item_id}")
def update_private_bank_item(
    item_id: int,
    body: BankItemUpdate,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    item = db.get(TeacherQuestionBankItem, item_id)
    if not item or item.tenant_id != tenant.id:
        raise HTTPException(404, "题库条目不存在")
    _check_subject(db, ctx, item.subject)
    if item.created_by != mem.user_id and mem.role != "owner":
        raise HTTPException(403, "仅创建者或空间管理员可编辑")
    if body.node_id is not None:
        node = _bank_node(db, body.node_id, item.stage, item.subject)
        item.node_id, item.node_code, item.node_name = node.id, node.code, node.name
    if body.stem is not None and not body.stem.strip():
        raise HTTPException(422, "题干不能为空")
    if body.points is not None and body.points != item.points and (item.sub_questions or item.rubric):
        raise HTTPException(422, "含采分点的题目请在组卷时调整分值")
    if body.key is not None and body.key != item.key and item.choices:
        keys = body.key.strip().upper()
        if (not keys or not set(keys).issubset("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[:len(item.choices)])
                or len(set(keys)) != len(keys)
                or (item.question_kind == "single_choice" and len(keys) != 1)):
            raise HTTPException(422, "请按选项字母填写正确答案")
        body.key = "".join(sorted(keys))
    for field in ("title", "stem", "points", "key", "solution", "shared_in_tenant"):
        val = getattr(body, field)
        if val is not None:
            setattr(item, field, val)
    db.commit()
    db.refresh(item)
    return _serialize_bank_item(item)


@router.delete("/my-bank/{item_id}")
def delete_private_bank_item(
    item_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    item = db.get(TeacherQuestionBankItem, item_id)
    if not item or item.tenant_id != tenant.id:
        raise HTTPException(404, "题库条目不存在")
    _check_subject(db, ctx, item.subject)
    if item.created_by != mem.user_id and mem.role != "owner":
        raise HTTPException(403, "仅创建者或空间管理员可删除")
    record_audit(db, tenant.id, mem.user_id, "bank.delete", "bank_item", item_id, {"subject": item.subject, "title": item.title[:80]})
    db.delete(item)
    db.commit()
    return {"ok": True, "deleted_id": item_id}


class AIInnovateRequest(BaseModel):
    node_id: int
    background_material: str = Field(min_length=4, max_length=1200)
    innovation_type: Literal["new_definition", "tech_context", "open_ended", "lab_innovation", "cross_discipline"] = "tech_context"
    save_to_bank: bool = False
    auto_save_on_fallback: bool = False


@router.post("/my-bank/ai-innovate")
def synthesize_innovative_question(
    body: AIInnovateRequest,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Synthesize a Gaokao/Zhongkao innovative question preview from teacher-pasted material.

    Defaults to preview-only (save_to_bank=False). Only auto-saves if explicitly requested AND
    the result is verified, node-matched, and type-matched (never auto-saves unverified/mismatched items).
    """
    tenant, _ = ctx
    ai_innovate_limiter.check(f"ai-inn:{tenant.id}:{user.id}")
    node = db.get(KnowledgeNode, body.node_id)
    if not node:
        raise HTTPException(404, "知识点不存在")
    _check_subject(db, ctx, node.subject)
    if ensure_agent_route_claimable(db, tenant, job_type="innovate_question", subject=node.subject):
        pref_agent, _ = resolve_agent_for_job_type(tenant, "innovate_question")
        job = enqueue_agent_job(
            db,
            tenant=tenant,
            created_by=user.id,
            subject=node.subject,
            job_type="innovate_question",
            resource_kind="node",
            resource_id=node.id,
            payload={
                "node_id": node.id,
                "node_code": node.code,
                "node_name": node.name,
                "stage": node.stage,
                "subject": node.subject,
                "innovation_type": body.innovation_type,
                "background_material": body.background_material.strip(),
            },
        )
        job_out = serialize_job(job)
        job_out["prompt"] = build_agent_prompt_for_job(job)
        return {
            "agent_queued": True,
            "agent_job": job_out,
            "provider": f"agent:{pref_agent}:queued",
            "item": None,
            "saved_id": None,
            "verified": False,
            "needs_teacher_review": True,
            "is_fallback": False,
            "fallback_reason": "",
            "verify_error": "",
            "node_matched": True,
            "type_matched": True,
            "source_node_code": node.code,
        }
    from app.services.ai_providers import resolve_provider_runtime

    _, _, resolved_api_key, _ = resolve_provider_runtime(
        base_url_override=tenant.vision_base_url,
        model_override=tenant.vision_model,
    )
    if resolved_api_key:
        reserve_vision(db, tenant.id, 1)
    generated = generate_innovative_question(
        db,
        node,
        body.background_material,
        innovation_type=body.innovation_type,
        stage=node.stage,
        base_url_override=tenant.vision_base_url,
        model_override=tenant.vision_model,
    )
    verified = bool(generated.get("verified"))
    is_fallback = bool(generated.get("is_fallback"))
    node_matched = bool(generated.get("node_matched", False))
    type_matched = bool(generated.get("type_matched", False))
    pts = int(generated.get("points") if generated.get("points") is not None else 12)
    points_valid = 1 <= pts <= 100
    should_save = (
        body.save_to_bank
        and verified
        and node_matched
        and type_matched
        and points_valid
        and (not is_fallback or body.auto_save_on_fallback)
    )
    saved_id = None
    if should_save:
        rec = TeacherQuestionBankItem(
            tenant_id=tenant.id,
            created_by=user.id,
            stage=node.stage,
            subject=node.subject,
            node_id=node.id,
            node_code=node.code,
            node_name=node.name,
            title=generated.get("context_carrier") or f"{node.name}·{generated.get('innovation_label', '创新题')}",
            stem=generated["stem"],
            kind=generated.get("kind", "manual"),
            question_kind=generated.get("question_kind", "essay_multi_part"),
            points=pts,
            choices=generated.get("choices") or [],
            key="" if generated.get("key") is None else str(generated.get("key")),
            solution=str(generated.get("solution") or ""),
            rubric=generated.get("rubric") or [],
            sub_questions=generated.get("sub_questions") or [],
            figure_svg=generated.get("figure_svg"),
            figure_caption=generated.get("figure_caption"),
            is_innovation=True,
            innovation_type=generated.get("innovation_type"),
            innovation_label=generated.get("innovation_label"),
            context_carrier=generated.get("context_carrier"),
            scaffolding_hints=generated.get("scaffolding_hints") or [],
            tags=[*(generated.get("competency_tags") or []),
                  *(["AI 待核准"] if generated.get("needs_teacher_review") else [])],
            shared_in_tenant=True,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        saved_id = rec.id
    return {
        "item": generated,
        "bank_item_id": saved_id,
        "verified": verified,
        "needs_teacher_review": bool(generated.get("needs_teacher_review", not verified)),
        "is_fallback": is_fallback,
        "fallback_reason": generated.get("fallback_reason", ""),
        "verify_error": generated.get("verify_error", ""),
        "node_matched": node_matched,
        "type_matched": type_matched,
        "source_node_code": generated.get("source_node_code", ""),
        "requires_confirmation": saved_id is None,
    }


@router.get("/audit-logs")
def list_audit_logs(
    action: str = Query("", max_length=60),
    limit: int = Query(50, ge=1, le=200),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    if mem.role != "owner":
        raise HTTPException(403, "仅空间管理员可查看审计日志")
    query = db.query(AuditLog).filter(AuditLog.tenant_id == tenant.id)
    if action.strip():
        query = query.filter(AuditLog.action == action.strip())
    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "actor_id": r.actor_id,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


class PreflightRequest(BaseModel):
    paper_id: int | None = None
    draft_id: int | None = None
    days: int = Field(default=30, ge=1, le=180)


@router.post("/papers/preflight-check")
def preflight_check_paper(
    body: PreflightRequest,
    user: User = Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """30-day anti-duplicate check + syllabus/innovation/reading health audit for a paper OR private draft."""
    from sqlalchemy import func
    from app.models.learning import PaperDraft

    cutoff = datetime.now(UTC) - timedelta(days=body.days)
    seen_fps: set[str] = set()
    doc_id: int
    items: list[dict]

    if body.draft_id is not None:
        tenant, mem = get_active_teacher_tenant(user, tid, db)
        draft = db.get(PaperDraft, body.draft_id)
        if not draft or draft.exam.tenant_id != tenant.id or draft.exam.created_by != user.id:
            raise HTTPException(404, "试卷草稿不存在")
        _check_subject(db, (tenant, mem), draft.exam.subject)
        doc_id = draft.id
        items = list(draft.items or [])
        recent_drafts = (
            db.query(PaperDraft)
            .join(Exam, PaperDraft.exam_id == Exam.id)
            .filter(
                Exam.tenant_id == tenant.id,
                Exam.created_by == user.id,
                Exam.subject == draft.exam.subject,
                PaperDraft.exam_id != draft.exam_id,
                Exam.created_at >= cutoff,
            )
            .all()
        )
        for rd in recent_drafts:
            for it in rd.items or []:
                fp = _norm_stem_fp(it.get("stem", ""))
                if fp:
                    seen_fps.add(fp)
    elif body.paper_id is not None:
        p = db.get(Paper, body.paper_id)
        if not p:
            raise HTTPException(404, "试卷不存在")
        assert_student_access(db, user, p.student_id, tid, p.exam.subject)
        doc_id = p.id
        items = list(p.items or [])

        recent_papers = (
            db.query(Paper)
            .join(Exam, Paper.exam_id == Exam.id)
            .filter(
                Paper.student_id == p.student_id,
                Paper.id != p.id,
                Exam.subject == p.exam.subject,
                Exam.created_at >= cutoff,
            )
            .all()
        )
        for rp in recent_papers:
            for it in rp.items or []:
                fp = _norm_stem_fp(it.get("stem", ""))
                if fp:
                    seen_fps.add(fp)

        prov_lower = func.lower(func.coalesce(ExamSubmission.parser_provider, ""))
        recent_subs = (
            db.query(ExamSubmission)
            .join(Exam, ExamSubmission.exam_id == Exam.id)
            .options(joinedload(ExamSubmission.questions))
            .filter(
                ExamSubmission.student_id == p.student_id,
                Exam.subject == p.exam.subject,
                ExamSubmission.status == "confirmed",
                ~prov_lower.like("demo%"),
                ~prov_lower.like("seed-demo%"),
                ExamSubmission.created_at >= cutoff,
            )
            .all()
        )
        for rs in recent_subs:
            for q in rs.questions:
                fp = _norm_stem_fp(q.stem_latex)
                if fp:
                    seen_fps.add(fp)
    else:
        raise HTTPException(422, "请提供 paper_id 或 draft_id")
    dup_indices: list[int] = []
    inn_count = 0
    total_chars = 0
    fig_count = 0
    for idx, it in enumerate(items):
        stem = str(it.get("stem") or "")
        total_chars += len(stem)
        if it.get("figure_svg"):
            fig_count += 1
        if it.get("is_innovation") or it.get("innovation_type"):
            inn_count += 1
        if _norm_stem_fp(stem) in seen_fps:
            dup_indices.append(idx)

    n = max(len(items), 1)
    inn_ratio = round(inn_count / n, 3)
    avg_chars = round(total_chars / n, 1)
    warnings: list[str] = []
    if dup_indices:
        scope_label = f"近 {body.days} 天已建草稿" if body.draft_id is not None else f"该生近 {body.days} 天做过的题目"
        warnings.append(f"第 {'、'.join(str(i + 1) for i in dup_indices)} 题与{scope_label}高度重复，建议点「换一题」。")
    if len(items) >= 6 and inn_count == 0:
        warnings.append("本卷暂未包含高考创新题（新定义/科技情境/开放性试题），建议开启创新题配比或插入 1–2 道创新压轴。")
    if avg_chars > 260:
        warnings.append(f"题均阅读字数较高（{avg_chars:.0f} 字），注意把控考试时间。")

    health = max(40, 100 - len(dup_indices) * 12 - (8 if len(items) >= 6 and inn_count == 0 else 0))
    return {
        "paper_id": doc_id,
        "draft_id": body.draft_id,
        "item_count": len(items),
        "duplicate_count": len(dup_indices),
        "duplicate_indices": dup_indices,
        "innovation_count": inn_count,
        "innovation_ratio": inn_ratio,
        "figure_count": fig_count,
        "avg_reading_chars": avg_chars,
        "health_score": health,
        "warnings": warnings,
    }


@router.post("/submissions/{submission_id}/ai-pregrade")
def ai_pregrade_subjective_submission(
    submission_id: int,
    mode: Literal["checklist", "model"] = "checklist",
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    user: User = Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """Subjective AI step-by-step pre-grading: evaluates rubric steps and flags low-confidence steps for fast review."""
    tenant, _ = ctx
    sub = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.questions).joinedload(QuestionRecord.evidence),
            joinedload(ExamSubmission.questions)
            .joinedload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
        )
        .filter(ExamSubmission.id == submission_id, ExamSubmission.tenant_id == tenant.id)
        .first()
    )
    if not sub:
        raise HTTPException(404, "提交记录不存在")
    assert_student_access(db, user, sub.student_id, tid, sub.exam.subject, write=True)
    if sub.status != "review_needed":
        raise HTTPException(409, "仅待复核试卷可以生成核验建议")
    detail = _serialize_submission(sub, role="teacher", db=db)
    if mode == "model" and ensure_agent_route_claimable(
        db, tenant, job_type="review_hints", subject=sub.exam.subject, student_id=sub.student_id
    ):
        if (sub.parser_provider or "").lower().startswith(("demo", "seed-demo")):
            raise HTTPException(422, "演示答卷仅提供本地核验清单")
        local_hints = review_hints(detail.questions, "checklist", tenant.vision_model, lambda: None)
        prompts = []
        for q in detail.questions:
            if q.teacher_verified or q.appeal or q.question_type not in {
                "essay", "essay_multi_part", "calculation", "manual", "experiment", "解答题", "计算题", "实验题"
            }:
                continue
            ans = (q.student_answer_summary or "").strip()
            steps = [h["name"] for h in q.rubric if h.get("name")]
            if ans not in {"", "未作答", "空白"} and steps:
                prompts.append({"id": q.id, "stem": q.stem_latex, "answer": ans, "steps": steps})
        job_out = None
        if prompts:
            job = enqueue_agent_job(
                db,
                tenant=tenant,
                created_by=user.id,
                subject=sub.exam.subject,
                job_type="review_hints",
                resource_kind="submission",
                resource_id=sub.id,
                payload={
                    "submission_id": sub.id,
                    "exam_title": sub.exam.title,
                    "questions": prompts,
                },
            )
            job_out = serialize_job(job)
            job_out["prompt"] = build_agent_prompt_for_job(job)
        return {
            "mode": "agent",
            "agent_queued": bool(job_out),
            "agent_job": job_out,
            "pregraded_questions": len(local_hints),
            "flagged_steps": sum(len(rows) for rows in local_hints.values()),
            "suggestions": local_hints,
            "submission": detail,
        }
    if mode == "model":
        from app.services.ai_providers import resolve_provider_runtime

        _, _, resolved_api_key, _ = resolve_provider_runtime(
            base_url_override=tenant.vision_base_url,
            model_override=tenant.vision_model,
        )
        if not resolved_api_key:
            raise HTTPException(422, "尚未配置模型，请在「账号与设置」接入 Agent 或使用本地核验清单")
        if (sub.parser_provider or "").lower().startswith(("demo", "seed-demo")):
            raise HTTPException(422, "演示答卷仅提供本地核验清单")
    # Never assign scores, replace Evidence or resolve appeals from this endpoint.
    suggestions = review_hints(
        detail.questions,
        mode,
        tenant.vision_model,
        lambda: reserve_vision(db, tenant.id, 0),
        base_url_override=tenant.vision_base_url,
    )
    return {
        "mode": mode,
        "pregraded_questions": len(suggestions),
        "flagged_steps": sum(len(rows) for rows in suggestions.values()),
        "suggestions": suggestions,
        "submission": detail,
    }
