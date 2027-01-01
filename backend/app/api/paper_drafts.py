"""Private printable papers. Dispatch is an explicit, version-checked operation."""

from io import BytesIO
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import update
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session, joinedload

from app.api.deps import check_subject, get_active_teacher_tenant
from app.api.papers import (
    ApplyCandidateBody,
    CandidatePreviewBody,
    PaperItemsUpdate,
    ReplaceItemBody,
    build_items,
    clone_as_private_draft,
    filter_pool,
    paper_details,
    prepare_structure,
    presentation_payload,
    replace_question,
    revise_questions,
    specification,
    summary,
)
from app.core.database import get_db
from app.models.entities import Exam, ExamSubmission
from app.models.learning import AgentJob, Paper, PaperDraft, WorkspaceCheckpoint
from app.schemas.paper_requests import DraftRequest
from app.schemas.schemas import StageType, SubjectType
from app.services import omr, preview_render
from app.services.print_layout import Layout, PreviewKind, SpacingMode

router = APIRouter(prefix="/api/v1/paper-drafts")


def owned(db, ctx):
    tenant, member = ctx
    return (
        db.query(PaperDraft)
        .join(PaperDraft.exam)
        .options(joinedload(PaperDraft.exam))
        .filter(
            Exam.tenant_id == tenant.id,
            Exam.created_by == member.user_id,
            Exam.source_mode == "draft",
        )
    )


def draft_by_id(
    pid: int, ctx=Depends(get_active_teacher_tenant), db: Session = Depends(get_db)
):
    draft = owned(db, ctx).filter(PaperDraft.exam_id == pid).first()
    if not draft:
        raise HTTPException(404, "未找到该试卷草稿")
    check_subject(db, ctx[1], draft.exam.subject)
    return draft


@router.get("")
def recent_drafts(
    subject: SubjectType,
    stage: StageType,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    check_subject(db, ctx[1], subject)
    rows = owned(db, ctx).filter(Exam.subject == subject, Exam.stage == stage)
    return [summary(row, "teacher") for row in rows.order_by(Exam.id.desc()).limit(20)]


@router.get("/{pid}")
def get_draft(draft=Depends(draft_by_id)):
    """Recover any owned draft by ID (even older than the 20 most recent drafts), enforcing tenant & subject."""
    return summary(draft, "teacher")


@router.delete("/{pid}")
def delete_draft(
    draft=Depends(draft_by_id),
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Delete an owned private paper draft without affecting any independently dispatched student copies."""
    tenant, member = ctx
    exam = draft.exam
    if exam.source_mode != "draft":
        raise HTTPException(409, "仅允许删除私有试卷草稿")
    has_assigned = (
        db.query(Paper.id).filter(Paper.exam_id == exam.id).first() is not None
        or db.query(ExamSubmission.id).filter(ExamSubmission.exam_id == exam.id).first() is not None
    )
    if has_assigned:
        raise HTTPException(409, "该记录已关联学生试卷或答卷，禁止作为草稿删除")

    draft_id = draft.id
    # Cancel any in-flight agent jobs targeting this draft so external agents cannot write back to a deleted draft.
    db.query(AgentJob).filter(
        AgentJob.tenant_id == tenant.id,
        AgentJob.resource_kind == "draft",
        AgentJob.resource_id == draft_id,
        AgentJob.status.in_(("pending", "claimed")),
    ).update(
        {"status": "cancelled", "validation_error": "所属试卷草稿已被教师删除"},
        synchronize_session=False,
    )
    # Permanently remove any private edit recovery checkpoints, receipts & conflict copies for this deleted draft.
    from app.models.learning import WorkspaceCheckpointConflict, WorkspaceCheckpointReceipt

    cp_keys = (f"draft:{draft_id}", str(draft_id))
    db.query(WorkspaceCheckpoint).filter(
        WorkspaceCheckpoint.tenant_id == tenant.id,
        WorkspaceCheckpoint.user_id == member.user_id,
        WorkspaceCheckpoint.doc_type == "paper_edit",
        WorkspaceCheckpoint.resource_key.in_(cp_keys),
    ).delete(synchronize_session=False)
    db.query(WorkspaceCheckpointConflict).filter(
        WorkspaceCheckpointConflict.tenant_id == tenant.id,
        WorkspaceCheckpointConflict.user_id == member.user_id,
        WorkspaceCheckpointConflict.doc_type == "paper_edit",
        WorkspaceCheckpointConflict.resource_key.in_(cp_keys),
    ).delete(synchronize_session=False)
    db.query(WorkspaceCheckpointReceipt).filter(
        WorkspaceCheckpointReceipt.tenant_id == tenant.id,
        WorkspaceCheckpointReceipt.user_id == member.user_id,
        WorkspaceCheckpointReceipt.doc_type == "paper_edit",
        WorkspaceCheckpointReceipt.resource_key.in_(cp_keys),
    ).delete(synchronize_session=False)

    db.delete(draft)
    db.flush()
    db.delete(exam)
    db.commit()
    return {"deleted": True, "id": draft_id}


class DraftSend(BaseModel):
    scope: Literal["student", "classroom"]
    target: int = Field(gt=0)
    request_key: UUID
    expected_revision: int = Field(ge=1)


@router.post("/{pid}/dispatch")
def dispatch_snapshot(
    body: DraftSend, draft=Depends(draft_by_id),
    ctx=Depends(get_active_teacher_tenant), db: Session = Depends(get_db),
):
    from app.api.paper_targets import recipients
    from app.services.draft_dispatch import publish_snapshot

    # Serialize sends and edits of this version (also on SQLite, which ignores FOR UPDATE).
    locked = db.execute(
        update(PaperDraft)
        .where(PaperDraft.exam_id == draft.id, PaperDraft.revision == body.expected_revision)
        .values(revision=PaperDraft.revision)
    )
    if locked.rowcount != 1:
        raise HTTPException(409, "草稿版本已更新，请重新加载并核对后派发")
    db.refresh(draft)
    members = recipients(db, ctx, draft.exam, body)
    return publish_snapshot(db, draft, ctx[1].user_id, members, body)


@router.get("/{pid}/presentation")
def draft_presentation(draft=Depends(draft_by_id)):
    """Scrubbed student-only lecture payload for a private draft."""
    return presentation_payload(draft)


@router.get("/{pid}/manifest")
def draft_manifest(draft=Depends(draft_by_id)):
    """Content version & print/OMR coordinate manifest for a private draft."""
    from app.services.paper_snapshot import paper_manifest_payload

    return paper_manifest_payload(draft, "________")


@router.post("/{pid}/clone-draft")
def clone_draft(
    draft=Depends(draft_by_id),
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    cloned = clone_as_private_draft(db, draft, tenant.id, member.user_id)
    return summary(cloned, "teacher")


@router.post("")
def create_draft(
    b: DraftRequest,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    check_subject(db, member, b.subject)
    bp, slots = prepare_structure(b)
    if b.blueprint and (
        not bp
        or bp["stage"] not in ("all", b.stage)
        or bp["subject"] not in ("all", b.subject)
    ):
        raise HTTPException(422, "请选择与学段和学科匹配的蓝图")
    pool, full_catalog = filter_pool(db, b.stage, b.subject, b)
    title, total = paper_details(b, bp, slots)
    if b.planned_slots:
        total = sum(int(sl.points or (12 if sl.slot_kind == "essay" else 5)) for sl in b.planned_slots)
    items = build_items(
        db,
        b,
        bp,
        slots,
        pool,
        b.stage,
        b.target,
        total,
        {n.id: 0 for n in pool},
        allow_ai=True,
        student_ids=[],
        tenant_id=tenant.id,
        ai_base_url=tenant.vision_base_url,
        ai_model=tenant.vision_model,
        full_catalog=full_catalog,
        created_by=member.user_id,
    )
    total = sum(int(it.get("points", 5)) for it in items)
    exam = Exam(
        tenant_id=tenant.id,
        created_by=member.user_id,
        subject=b.subject,
        stage=b.stage,
        source_mode="draft",
        title=title,
        total_score=total,
    )
    from app.services.paper_snapshot import stamp_paper_manifest

    draft = PaperDraft(exam=exam, items=items)
    stamp_paper_manifest(draft)
    db.add(draft)
    db.commit()
    out = summary(draft, "teacher")
    if b.use_ai_variants:
        from app.services.agent_bridge import (
            enqueue_batch_variant_jobs_for_doc,
            has_active_agent_route,
            serialize_job,
        )

        if has_active_agent_route(
            db,
            tenant,
            job_type="ai_variant",
            subject=b.subject,
            draft_owner_id=member.user_id,
        ):
            queued = enqueue_batch_variant_jobs_for_doc(
                db, tenant, draft, created_by=member.user_id, max_jobs=3
            )
            out["queued_agent_jobs"] = [serialize_job(j) for j in queued]
            out["ai_variant_notice"] = (
                f"已为前 {len(queued)} 道适配题自动派发 Agent 变式任务（待 Agent 回传并经教师核准后入卷）。"
                if queued
                else "当前试卷暂无支持 AI 变式的单选/填空题位，已保留本地原题。"
            )
        elif tenant.ai_execution_mode == "agent_only":
            out["queued_agent_jobs"] = []
            out["ai_variant_notice"] = (
                "当前为「仅用 Agent」模式，但暂无可认领本草稿的在线可写 Agent 令牌；"
                "已先生成本地原题（未调用云端 API），连接令牌后可随时单题派发。"
            )
    return out


@router.post("/{pid}/items/{item_ref}/approve-review")
def approve_draft_item_review(
    item_ref: str,
    expected_revision: int | None = None,
    draft=Depends(draft_by_id),
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Mark an external/unreviewed item on this draft as explicitly teacher-approved."""
    from app.api.papers import approve_item_review

    tenant, member = ctx
    return approve_item_review(db, draft, tenant.id, member.user_id, item_ref, expected_revision)


@router.put("/{pid}/items")
def edit(
    body: PaperItemsUpdate, draft=Depends(draft_by_id), db: Session = Depends(get_db)
):
    return revise_questions(db, draft, body)


@router.post("/{pid}/items/{item_ref}/candidates")
def preview_draft_candidates(
    item_ref: str,
    body: CandidatePreviewBody,
    draft=Depends(draft_by_id),
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    from app.services.replacements import preview_candidates

    tenant, member = ctx
    return preview_candidates(
        db,
        draft,
        tenant_id=tenant.id,
        actor_id=member.user_id,
        item_ref=item_ref,
        mode=body.mode,
        tier=body.tier,
        limit=body.limit,
        allow_seen=body.allow_seen,
        allow_cross_tier=body.allow_cross_tier,
        include_open_bank=body.include_open_bank,
        expected_revision=body.expected_revision,
    )


@router.post("/{pid}/items/{item_ref}/apply-candidate")
def apply_draft_candidate(
    item_ref: str,
    body: ApplyCandidateBody,
    draft=Depends(draft_by_id),
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    from app.services.replacements import apply_candidate

    tenant, member = ctx
    return apply_candidate(
        db,
        draft,
        tenant_id=tenant.id,
        actor_id=member.user_id,
        item_ref=item_ref,
        candidate_id=body.candidate_id,
        expected_revision=body.expected_revision,
        operation_id=body.operation_id,
    )


@router.post("/{pid}/items/{index}/replace")
def replace(
    index: int,
    body: ReplaceItemBody,
    draft=Depends(draft_by_id),
    db: Session = Depends(get_db),
):
    return replace_question(db, draft, index, body)


@router.get("/{pid}/spec.xlsx")
def spec(draft=Depends(draft_by_id), db: Session = Depends(get_db)):
    return specification(db, draft)


@router.get("/{pid}/preview-meta")
def preview_meta(
    response: Response, draft=Depends(draft_by_id),
    kind: PreviewKind = "student", layout: Layout = "a4_single", spacing: SpacingMode = "writing",
):
    p, sid = draft, "________"
    response.headers["Cache-Control"] = "private, no-store"
    return preview_render.metadata(p, sid, kind, layout, spacing=spacing)


@router.get("/{pid}/preview-pages/{page_no}.png")
def preview_page(
    page_no: int, draft=Depends(draft_by_id),
    kind: PreviewKind = "student", layout: Layout = "a4_single", spacing: SpacingMode = "writing",
    scale: float = Query(1.6, ge=0.5, le=2.5), revision: str | None = None,
):
    p, sid = draft, "________"
    return preview_render.png(p, sid, kind, layout, page_no, scale, revision, spacing=spacing)


@router.get("/{pid}/pdf/{kind}")
def export(
    kind: Literal["student", "key", "sheet", "zip", "zip_student", "word", "answers"],
    layout: Layout | None = None,
    spacing: SpacingMode = "writing",
    expected_revision: str | None = None,
    student_only: bool = False,
    draft=Depends(draft_by_id),
):
    sid = "________"
    if kind in ("student", "key", "sheet"):
        rev, data = preview_render.document(draft, sid, kind, layout or "a4_single", spacing=spacing)
        if expected_revision and expected_revision != rev:
            raise HTTPException(409, "试卷内容已变动，请刷新印前真页核对后再导出")
        return Response(data, media_type="application/pdf", headers={"X-Document-Revision": rev})
    if kind in ("word", "answers"):
        return Response(
            omr.word(draft, sid, kind == "answers", layout=layout or "a4_double", spacing=spacing),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    if kind in ("zip", "zip_student"):
        only_student = student_only or kind == "zip_student"
        buf = BytesIO()
        with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
            if only_student:
                parts = ("student", "sheet")
            else:
                # Older clients expect two entries when they omit the layout.
                parts = ("student", "key", "sheet") if layout else ("student", "key")
            for part in parts:
                _, data = preview_render.document(draft, sid, part, layout or "a4_single", spacing=spacing)
                suffix = "-" + (layout or "a4_single") if part == "sheet" else ""
                archive.writestr(f"draft-{draft.id}-{part}{suffix}.pdf", data)
        return Response(buf.getvalue(), media_type="application/zip")
