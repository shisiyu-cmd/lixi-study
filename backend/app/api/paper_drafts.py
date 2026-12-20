"""Private printable papers. No enrollment, submission, dispatch or grading side effects."""

from io import BytesIO
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session, joinedload

from app.api.deps import check_subject, get_active_teacher_tenant
from app.api.papers import (
    Blueprint,
    PaperItemsUpdate,
    ReplaceItemBody,
    build_items,
    filter_pool,
    paper_details,
    prepare_structure,
    replace_question,
    revise_questions,
    specification,
    summary,
)
from app.core.database import get_db
from app.models.entities import Exam
from app.models.learning import PaperDraft
from app.schemas.schemas import StageType, SubjectType
from app.services import omr

router = APIRouter(prefix="/api/v1/paper-drafts")


class DraftRequest(Blueprint):
    stage: StageType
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
        full_catalog=full_catalog,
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
    draft = PaperDraft(exam=exam, items=items)
    db.add(draft)
    db.commit()
    return summary(draft, "teacher")


@router.put("/{pid}/items")
def edit(
    body: PaperItemsUpdate, draft=Depends(draft_by_id), db: Session = Depends(get_db)
):
    return revise_questions(db, draft, body)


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


@router.get("/{pid}/pdf/{kind}")
def export(
    kind: Literal["student", "key", "sheet", "zip", "word", "answers"],
    layout: Literal["a4_single", "a4_double", "a3_double"] | None = None,
    draft=Depends(draft_by_id),
):
    sid = "________"
    if kind == "sheet":
        return Response(omr.sheet_pdf(draft, sid), media_type="application/pdf")
    if kind in ("word", "answers"):
        return Response(
            omr.word(draft, sid, kind == "answers", layout=layout or "a4_double"),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    if kind == "zip":
        buf = BytesIO()
        with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
            for part in ("student", "key"):
                archive.writestr(
                    f"draft-{draft.id}-{part}.pdf", omr.pdf(draft, sid, part)
                )
        return Response(buf.getvalue(), media_type="application/zip")
    return Response(
        omr.pdf(draft, sid, kind, layout=layout or "a4_single"),
        media_type="application/pdf",
    )
