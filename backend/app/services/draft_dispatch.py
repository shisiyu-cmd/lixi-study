"""Issue a reviewed draft verbatim, keeping edits to each copy independent."""
from copy import deepcopy
from secrets import token_hex

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.entities import Exam
from app.models.learning import DraftDispatch, Paper
from app.services.audit import record_audit
from app.services.paper_scoring import (
    needs_approval,
    prepare_persisted_items,
    validate_auto_item_keys,
)
from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest


def publish_snapshot(db, draft, actor, members, request):
    master = draft.exam
    key = dict(request_key=str(request.request_key), teacher_id=actor)
    spec = dict(draft_id=draft.id, revision=draft.revision, scope=request.scope, target=request.target)

    def replay():
        prior = db.query(DraftDispatch).filter_by(**key).first()
        if not prior:
            return None
        if any(getattr(prior, k) != v for k, v in spec.items()):
            raise HTTPException(409, "派发请求标识已用于其他目标或版本")
        ids = {i for (i,) in db.query(Paper.student_id).filter_by(exam_id=prior.exam_id)}
        if ids != {s.id for s in members}:
            raise HTTPException(409, "派发后名单已变化，请核对作业跟踪，勿重复派发")
        return dict(id=prior.exam_id, count=len(ids), revision=prior.revision, replayed=True)

    previous = replay()
    if previous:
        return previous
    items = ensure_item_identities(deepcopy(draft.items))
    if not items or len(items) > 60:
        raise HTTPException(422, "请选择 1 至 60 题")
    items = prepare_persisted_items(items)
    validate_auto_item_keys(items, reject_legacy_defects=True)
    for i, item in enumerate(items, 1):
        if needs_approval(item):
            raise HTTPException(409, f"第 {i} 题尚未核准，请先核对并确认")
        item.pop("_recent_families", None)
        item.pop("_recent_snapshots", None)
    exam = Exam(tenant_id=master.tenant_id, stage=master.stage, subject=master.subject,
                classroom_id=members[0].classroom_id, title=master.title,
                source_mode="class" if request.scope == "classroom" else "single",
                total_score=draft.total_score, created_by=actor)
    db.add(exam)
    db.flush()
    db.add(DraftDispatch(exam_id=exam.id, **key, **spec))
    for student in members:
        paper = Paper(student_id=student.id, exam=exam, items=deepcopy(items), token=token_hex(12))
        stamp_paper_manifest(paper)
        db.add(paper)
    record_audit(db, master.tenant_id, actor, "draft.dispatch", "exam", exam.id,
                 {**spec, "count": len(members), "manifest": draft.manifest_version})
    result = dict(id=exam.id, count=len(members), revision=draft.revision, replayed=False)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        previous = replay()
        if previous:
            return previous
        raise HTTPException(409, "派发未完成，请刷新并核对名单")
    return result
