"""Private printable papers. No enrollment, submission, dispatch or grading side effects."""

from io import BytesIO
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session, joinedload

from app.api.deps import check_subject, get_active_teacher_tenant
from app.api.papers import (
    ApplyCandidateBody,
    Blueprint,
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
from app.models.entities import Exam
from app.models.learning import PaperDraft
from app.schemas.schemas import StageType, SubjectType
from app.services import omr, preview_render
from app.services.print_layout import Layout, PreviewKind

router = APIRouter(prefix="/api/v1/paper-drafts")


class DraftRequest(Blueprint):
    stage: StageType
    weak_practice: Literal[False] = False
    mode: Literal["single"] = "single"
    student_id: None = None
    classroom_id: None = None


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
    return summary(draft, "teacher")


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
    kind: PreviewKind = "student", layout: Layout = "a4_single",
):
    p, sid = draft, "________"
    response.headers["Cache-Control"] = "private, no-store"
    return preview_render.metadata(p, sid, kind, layout)


@router.get("/{pid}/preview-pages/{page_no}.png")
def preview_page(
    page_no: int, draft=Depends(draft_by_id),
    kind: PreviewKind = "student", layout: Layout = "a4_single",
    scale: float = Query(1.6, ge=0.5, le=2.5), revision: str | None = None,
):
    p, sid = draft, "________"
    return preview_render.png(p, sid, kind, layout, page_no, scale, revision)


@router.get("/{pid}/pdf/{kind}")
def export(
    kind: Literal["student", "key", "sheet", "zip", "word", "answers"],
    layout: Layout | None = None,
    expected_revision: str | None = None,
    draft=Depends(draft_by_id),
):
    sid = "________"
    if kind in ("student", "key", "sheet"):
        rev, data = preview_render.document(draft, sid, kind, layout or "a4_single")
        if expected_revision and expected_revision != rev:
            raise HTTPException(409, "试卷内容已变动，请刷新印前真页核对后再导出")
        return Response(data, media_type="application/pdf", headers={"X-Document-Revision": rev})
    if kind in ("word", "answers"):
        return Response(
            omr.word(draft, sid, kind == "answers", layout=layout or "a4_double"),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    if kind == "zip":
        buf = BytesIO()
        with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
            # Older clients expect two entries when they omit the layout.
            for part in (("student", "key", "sheet") if layout else ("student", "key")):
                _, data = preview_render.document(draft, sid, part, layout or "a4_single")
                suffix = "-" + layout if part == "sheet" else ""
                archive.writestr(f"draft-{draft.id}-{part}{suffix}.pdf", data)
        return Response(buf.getvalue(), media_type="application/zip")
