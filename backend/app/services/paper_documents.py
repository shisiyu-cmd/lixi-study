"""Shared paper presentation and optimistic writes for HTTP, agents and replacements."""
from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session, object_session

from app.models.learning import Paper, PaperDraft, Publication
from app.services import omr
from app.services.paper_items import _public_item
from app.services.paper_scoring import align_scores, verify_scores


def summary(p, role, *, brief=False, due_by_exam=None):
    from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

    draft = isinstance(p, PaperDraft)
    show = role == "teacher" or p.submission_id
    db = object_session(p)
    due = None
    if p.exam.source_mode == "custom":
        if due_by_exam is None:
            meta = db.get(Publication, p.exam_id)
            due = meta.due if meta else None
        else:
            due = due_by_exam.get(p.exam_id)
    raw_items = ensure_item_identities(list(p.items or []))
    mv = getattr(p, "manifest_version", None) or compute_manifest_version(
        raw_items,
        title=p.exam.title,
        stage=p.exam.stage,
        subject=p.exam.subject,
    )
    return dict(
        id=p.id,
        exam=p.exam_id,
        title=p.exam.title,
        exam_tag=omr.exam_tag_for(p),
        mode=p.exam.source_mode,
        name="未派发" if draft else p.student.name,
        student_id=None if draft else p.student_id,
        subject=p.exam.subject,
        stage=p.exam.stage,
        submission=p.submission_id,
        choice=all(i["choices"] for i in raw_items) and all(i.get("question_kind") != "multi_choice" for i in raw_items),
        omr_available=not draft and omr.supports_card(raw_items),
        due=due,
        status="draft" if draft else (p.submission.status if p.submission_id else "open"),
        total=p.total_score,
        revision=int(getattr(p, "revision", 1) or 1),
        manifest_version=mv,
        count=len(raw_items),
        items=[] if brief else [_public_item(omr.printable_item(item), show) for item in raw_items],
    )


def _commit_with_revision(
    db: Session,
    p,
    new_items: list[dict],
    expected_revision: int | None,
    *,
    commit: bool = True,
):
    """Atomically verify expected_revision (and unsubmitted status for Paper), update items, stamp manifest_version, and bump revision."""
    from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

    stamped_items = ensure_item_identities(align_scores(new_items))
    verify_scores(stamped_items)
    new_mv = compute_manifest_version(
        stamped_items,
        title=p.exam.title,
        stage=p.exam.stage,
        subject=p.exam.subject,
    )
    is_draft = isinstance(p, PaperDraft)
    model_cls = PaperDraft if is_draft else Paper
    pk_col = PaperDraft.exam_id if is_draft else Paper.id
    pk_val = p.exam_id if is_draft else p.id
    cur_rev = int(getattr(p, "revision", 1) or 1)
    where_clauses = [pk_col == pk_val]
    if not is_draft:
        where_clauses.append(Paper.submission_id.is_(None))
    expected = cur_rev if expected_revision is None else expected_revision
    stmt = (
        update(model_cls)
        .where(*where_clauses, model_cls.revision == expected)
        .values(items=stamped_items, revision=expected + 1, manifest_version=new_mv)
    )
    if db.execute(stmt).rowcount != 1:
        db.rollback()
        fresh = db.get(model_cls, pk_val)
        if not is_draft and fresh is not None and fresh.submission_id is not None:
            raise HTTPException(409, "该试卷学生已交卷，禁止修改")
        actual = int(getattr(fresh, "revision", cur_rev) or 1) if fresh else cur_rev
        raise HTTPException(
            409,
            f"试卷版本已更新（当前第 {actual} 版，本次提交基于第 {expected} 版），请重新加载或另存为私有草稿",
        )
    if is_draft or not db.query(Paper.id).filter(Paper.exam_id == p.exam_id, Paper.id != p.id).first():
        p.exam.total_score = sum(int(it.get("points", 5)) for it in stamped_items)
    if commit:
        db.commit()
        db.expire(p)
        db.refresh(p)
    else:
        db.flush()
        db.expire(p)
        db.refresh(p)
