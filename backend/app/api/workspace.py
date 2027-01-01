"""Desktop workspace session state, controlled recovery checkpoints, and persisted background tasks."""

from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import allowed as student_scope, check_subject, get_active_teacher_tenant
from app.core.database import get_db
from app.models.entities import Exam, ExamSubmission, Student, Tenant, TenantMembership, utcnow
from app.models.learning import (
    DesktopTask,
    WorkspaceCheckpoint,
    WorkspaceCheckpointConflict,
    WorkspaceCheckpointReceipt,
    WorkspaceState,
)

SUBJECTS = ("math", "physics", "chemistry", "biology")

router = APIRouter(prefix="/api/v1")

ALLOWED_DOC_TYPES = {"template_draft", "review_draft", "paper_edit"}
ALLOWED_TASK_TYPES = {"batch_grading", "class_export", "backup"}
ALLOWED_TASK_STATUSES = {
    "queued",
    "running",
    "partial",
    "succeeded",
    "failed",
    "cancelled",
    "needs_check",
}
_MAX_CHECKPOINT_BYTES = 256 * 1024


def _allowed_subjects(db: Session, member: TenantMembership) -> set[str]:
    if member.role == "owner":
        return set(SUBJECTS)
    from app.models.learning import Assignment

    assigned = {
        s
        for (s,) in db.query(Assignment.subject)
        .filter(Assignment.tenant_id == member.tenant_id, Assignment.teacher_id == member.user_id)
        .all()
    }
    return assigned


def _sanitize_tab_entry(raw: dict[str, Any]) -> dict[str, Any] | None:
    key = str(raw.get("key") or "").strip()[:120]
    kind = str(raw.get("kind") or "").strip()[:32]
    if not key or not kind:
        return None
    return {
        "key": key,
        "kind": kind,  # paper_draft | paper | template | review | module
        "resourceId": raw.get("resourceId"),
        "subject": str(raw.get("subject") or "")[:24],
        "stage": str(raw.get("stage") or "")[:24],
        "title": str(raw.get("title") or "")[:80],
        "layout": str(raw.get("layout") or "")[:24],
        "viewMode": str(raw.get("viewMode") or "")[:24],
        "selectedIndex": int(raw.get("selectedIndex") or 0),
        "pageIndex": int(raw.get("pageIndex") or 0),
        "zoom": raw.get("zoom") if isinstance(raw.get("zoom"), (str, int, float)) else "page",
        "scrollY": int(raw.get("scrollY") or 0),
        "revision": int(raw.get("revision") or 0),
        "updatedAt": str(raw.get("updatedAt") or "")[:40],
    }


class WorkspaceStateUpdate(BaseModel):
    open_tabs: list[dict[str, Any]] = Field(default_factory=list, max_length=6)
    active_tab_key: str = Field(default="", max_length=120)
    recent_docs: list[dict[str, Any]] = Field(default_factory=list, max_length=20)


@router.get("/workspace/state")
def get_workspace_state(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    allowed = _allowed_subjects(db, member)
    row = db.get(WorkspaceState, (member.user_id, tenant.id))
    if not row:
        return {"open_tabs": [], "active_tab_key": "", "recent_docs": [], "updated_at": None}

    def _keep(item: dict[str, Any]) -> bool:
        subj = str(item.get("subject") or "")
        return not subj or subj in allowed

    tabs = [t for t in (row.open_tabs or []) if isinstance(t, dict) and _keep(t)][:6]
    recents = [r for r in (row.recent_docs or []) if isinstance(r, dict) and _keep(r)][:20]
    active_key = row.active_tab_key if any(t.get("key") == row.active_tab_key for t in tabs) else (tabs[0]["key"] if tabs else "")
    return {
        "open_tabs": tabs,
        "active_tab_key": active_key,
        "recent_docs": recents,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.put("/workspace/state")
def save_workspace_state(
    body: WorkspaceStateUpdate,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    allowed = _allowed_subjects(db, member)
    seen_tabs: set[str] = set()
    clean_tabs: list[dict[str, Any]] = []
    for raw in body.open_tabs[:6]:
        if not isinstance(raw, dict):
            continue
        t = _sanitize_tab_entry(raw)
        if not t or t["key"] in seen_tabs:
            continue
        if t["subject"] and t["subject"] not in allowed:
            continue
        seen_tabs.add(t["key"])
        clean_tabs.append(t)

    seen_rec: set[str] = set()
    clean_rec: list[dict[str, Any]] = []
    for raw in body.recent_docs[:20]:
        if not isinstance(raw, dict):
            continue
        r = _sanitize_tab_entry(raw)
        if not r or r["key"] in seen_rec:
            continue
        if r["subject"] and r["subject"] not in allowed:
            continue
        seen_rec.add(r["key"])
        clean_rec.append(r)

    row = db.get(WorkspaceState, (member.user_id, tenant.id))
    if not row:
        row = WorkspaceState(user_id=member.user_id, tenant_id=tenant.id)
        db.add(row)
    row.open_tabs = clean_tabs
    row.active_tab_key = body.active_tab_key if body.active_tab_key in seen_tabs else (clean_tabs[0]["key"] if clean_tabs else "")
    row.recent_docs = clean_rec
    row.updated_at = utcnow()
    db.commit()
    return {
        "ok": True,
        "open_tabs": row.open_tabs,
        "active_tab_key": row.active_tab_key,
        "recent_docs": row.recent_docs,
        "updated_at": row.updated_at.isoformat(),
    }


class CheckpointPayload(BaseModel):
    subject: str = Field(default="", max_length=24)
    stage: str = Field(default="", max_length=24)
    title: str = Field(default="", max_length=120)
    base_revision: int = Field(default=0, ge=0)
    expected_checkpoint_version: int | None = Field(default=None, ge=0)
    operation_id: str | None = Field(default=None, max_length=80)
    save_conflict_copy: bool = Field(default=True)
    payload: dict[str, Any] = Field(default_factory=dict)


def _checkpoint_digest(parts: dict[str, Any]) -> str:
    canonical = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _serialize_conflict(c: WorkspaceCheckpointConflict, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": c.id,
        "doc_type": c.doc_type,
        "resource_key": c.resource_key,
        "subject": c.subject,
        "stage": c.stage,
        "title": c.title,
        "base_checkpoint_version": int(c.base_checkpoint_version or 0),
        "server_checkpoint_version": int(c.server_checkpoint_version or 0),
        "base_revision": int(c.base_revision or 0),
        "operation_id": c.operation_id or "",
        "payload": payload,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


def _record_conflict_copy(
    db: Session,
    *,
    tenant_id: int,
    user_id: int,
    doc_type: str,
    resource_key: str,
    body: CheckpointPayload,
    server_version: int,
) -> int | None:
    if not body.save_conflict_copy:
        return None
    copy_row = WorkspaceCheckpointConflict(
        tenant_id=tenant_id,
        user_id=user_id,
        doc_type=doc_type,
        resource_key=resource_key,
        subject=body.subject,
        stage=body.stage,
        title=body.title.strip()[:120],
        base_checkpoint_version=int(body.expected_checkpoint_version or 0),
        server_checkpoint_version=int(server_version),
        base_revision=int(body.base_revision or 0),
        operation_id=(body.operation_id or "").strip()[:80],
        payload=body.payload,
        created_at=utcnow(),
    )
    db.add(copy_row)
    db.flush()
    # Keep at most 10 newest conflict copies per (user, tenant, doc_type, resource_key)
    stale_ids = [
        cid
        for (cid,) in db.query(WorkspaceCheckpointConflict.id)
        .filter(
            WorkspaceCheckpointConflict.tenant_id == tenant_id,
            WorkspaceCheckpointConflict.user_id == user_id,
            WorkspaceCheckpointConflict.doc_type == doc_type,
            WorkspaceCheckpointConflict.resource_key == resource_key,
        )
        .order_by(WorkspaceCheckpointConflict.id.desc())
        .offset(10)
        .all()
    ]
    if stale_ids:
        db.query(WorkspaceCheckpointConflict).filter(
            WorkspaceCheckpointConflict.id.in_(stale_ids)
        ).delete(synchronize_session=False)
    return copy_row.id


def _review_payload(db, member, subject, payload):
    """Staged keys are submission:question, never student:question."""
    if member.role == "owner":
        return payload
    staged = payload.get("staged")
    exam_id = payload.get("exam_id")
    if not subject or not isinstance(staged, dict) or type(exam_id) is not int:
        return None
    visible = {sid for (sid,) in (
        db.query(ExamSubmission.id)
        .join(Student, Student.id == ExamSubmission.student_id)
        .join(Exam, Exam.id == ExamSubmission.exam_id)
        .filter(student_scope(db, member, subject), ExamSubmission.tenant_id == member.tenant_id,
                Exam.tenant_id == member.tenant_id, Exam.id == exam_id, Exam.subject == subject)
    )}
    visible_ids = {str(i) for i in visible}
    entries = {k: entry for k, entry in staged.items() if k.partition(":")[0] in visible_ids}
    if not entries:
        return None
    result = {**payload, "staged": entries}
    if result.get("activeStudentId") not in visible:
        result.pop("activeStudentId", None)
    return result


@router.get("/workspace/checkpoints")
def list_checkpoints(
    doc_type: str | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    allowed = _allowed_subjects(db, member)
    q = db.query(WorkspaceCheckpoint).filter(
        WorkspaceCheckpoint.user_id == member.user_id,
        WorkspaceCheckpoint.tenant_id == tenant.id,
        WorkspaceCheckpoint.is_deleted.is_(False),
    )
    if doc_type:
        if doc_type not in ALLOWED_DOC_TYPES:
            raise HTTPException(422, "不支持的恢复点类型")
        q = q.filter(WorkspaceCheckpoint.doc_type == doc_type)
    rows = q.order_by(WorkspaceCheckpoint.updated_at.desc()).limit(30).all()
    out = []
    for r in rows:
        if r.subject and r.subject not in allowed:
            continue
        payload = r.payload
        if r.doc_type == "review_draft":
            payload = _review_payload(db, member, r.subject, payload)
            if not payload:
                continue
        out.append(
            {
                "id": r.id,
                "doc_type": r.doc_type,
                "resource_key": r.resource_key,
                "subject": r.subject,
                "stage": r.stage,
                "title": r.title,
                "base_revision": r.base_revision,
                "checkpoint_version": int(r.checkpoint_version or 1),
                "version_enforced": bool(r.version_enforced),
                "payload": payload,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
        )
    return out


@router.get("/workspace/checkpoints/{doc_type}/{resource_key}")
def get_checkpoint(
    doc_type: str,
    resource_key: str,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(422, "不支持的恢复点类型")
    clean_key = resource_key.strip()[:80]
    if not clean_key:
        raise HTTPException(422, "恢复点标识不能为空")
    tenant, member = ctx
    allowed = _allowed_subjects(db, member)
    row = (
        db.query(WorkspaceCheckpoint)
        .filter_by(
            user_id=member.user_id,
            tenant_id=tenant.id,
            doc_type=doc_type,
            resource_key=clean_key,
        )
        .first()
    )
    if not row:
        return {
            "exists": False,
            "is_deleted": False,
            "doc_type": doc_type,
            "resource_key": clean_key,
            "checkpoint_version": 0,
            "version_enforced": False,
            "payload": None,
            "updated_at": None,
        }
    if row.subject and row.subject not in allowed:
        raise HTTPException(403, "当前账号无权查看该学科暂存记录")
    if row.is_deleted:
        return {
            "exists": True,
            "is_deleted": True,
            "id": row.id,
            "doc_type": row.doc_type,
            "resource_key": row.resource_key,
            "subject": row.subject,
            "stage": row.stage,
            "title": row.title,
            "base_revision": row.base_revision,
            "checkpoint_version": int(row.checkpoint_version or 1),
            "version_enforced": bool(row.version_enforced),
            "payload": None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
    payload = row.payload
    if row.doc_type == "review_draft":
        payload = _review_payload(db, member, row.subject, payload)
        if not payload:
            raise HTTPException(403, "暂存记录包含当前无权复核的答卷")
    return {
        "exists": True,
        "is_deleted": False,
        "id": row.id,
        "doc_type": row.doc_type,
        "resource_key": row.resource_key,
        "subject": row.subject,
        "stage": row.stage,
        "title": row.title,
        "base_revision": row.base_revision,
        "checkpoint_version": int(row.checkpoint_version or 1),
        "version_enforced": bool(row.version_enforced),
        "payload": payload,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _checkpoint_replay(db, key, digest):
    if not key["operation_id"]:
        return None
    receipt = db.query(WorkspaceCheckpointReceipt).filter_by(**key).first()
    if not receipt:
        return None
    if receipt.request_digest != digest:
        raise HTTPException(409, detail={"code": "operation_id_conflict", "message": "操作标识已用于其他内容，请核对后重试。"})
    if receipt.status_code != 200:
        raise HTTPException(receipt.status_code, detail=receipt.response_body)
    return receipt.response_body


def _checkpoint_commit(db, key, digest, resource, reply, status=200):
    if key["operation_id"]:
        db.add(WorkspaceCheckpointReceipt(
            **key, doc_type=resource["doc_type"], resource_key=resource["resource_key"],
            request_digest=digest, status_code=status, response_body=reply,
            result_version=reply.get("checkpoint_version", reply.get("current_checkpoint_version", 0)),
            created_at=utcnow(),
        ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # A concurrent retry may have committed both the effect and its receipt.
        replay = _checkpoint_replay(db, key, digest)
        if replay is not None:
            return replay
        raise
    if status != 200:
        raise HTTPException(status, detail=reply)
    return reply


def _mutate_checkpoint(db, tenant, member, doc_type, resource_key, operation_id, expected, body=None):
    deleting = body is None
    resource = dict(tenant_id=tenant.id, user_id=member.user_id, doc_type=doc_type, resource_key=resource_key)
    key = dict(tenant_id=tenant.id, user_id=member.user_id,
               action="checkpoint_delete" if deleting else "checkpoint_put", operation_id=operation_id)
    request = dict(action=key["action"], doc_type=doc_type, resource_key=resource_key, expected_checkpoint_version=expected)
    if body is not None:
        request.update(subject=body.subject, stage=body.stage, title=body.title.strip()[:120],
                       base_revision=body.base_revision, payload=body.payload)
        if not body.save_conflict_copy:
            request["save_conflict_copy"] = False
    digest = _checkpoint_digest(request)
    allowed = _allowed_subjects(db, member)

    def current():
        row = db.query(WorkspaceCheckpoint).filter_by(**resource).populate_existing().first()
        if row and row.subject and row.subject not in allowed:
            raise HTTPException(403, "当前账号无权操作该学科暂存记录")
        if row and doc_type == "review_draft" and not row.is_deleted and member.role != "owner":
            if _review_payload(db, member, row.subject, row.payload) != row.payload:
                raise HTTPException(403, "暂存记录包含已不在当前复核范围内的答卷，无法整体替换")
        return row

    row = current()
    replay = _checkpoint_replay(db, key, digest)
    if replay is not None:
        return replay
    ref = f"/api/v1/workspace/checkpoints/{doc_type}/{resource_key}"
    if row and (row.version_enforced or row.is_deleted) and expected is None:
        raise HTTPException(428, detail={
            "code": "checkpoint_version_required", "resource_ref": ref,
            "message": "该暂存记录已启用版本保护。请保留输入，刷新或升级客户端后继续。",
            "current_checkpoint_version": row.checkpoint_version, "is_deleted": row.is_deleted,
        })
    # An old client can update an unprotected row only if it has not changed since our read.
    version = expected if expected is not None else (row.checkpoint_version if row else 0)
    now = utcnow()
    values = dict(updated_at=now, payload={} if deleting else body.payload,
                  is_deleted=deleting, version_enforced=deleting or expected is not None,
                  last_operation_id=operation_id, checkpoint_version=version + 1)
    if not deleting:
        values.update(subject=body.subject, stage=body.stage, title=body.title.strip()[:120],
                      base_revision=body.base_revision)
    written = False
    if version == 0 and row is None:
        # Create a tombstone even when a debounced first save is still in flight.
        row = WorkspaceCheckpoint(**resource, **values)
        db.add(row)
        try:
            db.flush()
            written = True
        except IntegrityError:
            db.rollback()
            if not current():
                raise
    elif version > 0 and row and row.checkpoint_version == version:
        result = db.execute(
            update(WorkspaceCheckpoint).where(
                WorkspaceCheckpoint.id == row.id, WorkspaceCheckpoint.tenant_id == tenant.id,
                WorkspaceCheckpoint.user_id == member.user_id, WorkspaceCheckpoint.doc_type == doc_type,
                WorkspaceCheckpoint.resource_key == resource_key, WorkspaceCheckpoint.checkpoint_version == version,
            ).values(**values).execution_options(synchronize_session=False)
        )
        written = result.rowcount == 1

    if not written:
        db.rollback()
        row = current()
        replay = _checkpoint_replay(db, key, digest)
        if replay is not None:
            return replay
        current_version = row.checkpoint_version if row else 0
        is_deleted = not row or row.is_deleted
        detail = {
            "code": "checkpoint_conflict", "current_checkpoint_version": current_version,
            "is_deleted": is_deleted, "resource_ref": ref,
            "message": "暂存记录已清理，请核对后继续。" if is_deleted else "暂存记录已更新，本次未覆盖，请先核对。",
        }
        if not deleting:
            detail["conflict_id"] = _record_conflict_copy(
                db, tenant_id=tenant.id, user_id=member.user_id, doc_type=doc_type,
                resource_key=resource_key, body=body, server_version=current_version,
            )
            if detail["conflict_id"]:
                detail["message"] += "已为你保留冲突副本。"
        return _checkpoint_commit(db, key, digest, resource, detail, 409)

    reply = {"ok": True, "checkpoint_version": version + 1, "updated_at": now.isoformat()}
    if deleting:
        reply["is_deleted"] = True
    else:
        reply.update(id=row.id, doc_type=doc_type, resource_key=resource_key,
                     version_enforced=values["version_enforced"])
    return _checkpoint_commit(db, key, digest, resource, reply)


@router.put("/workspace/checkpoints/{doc_type}/{resource_key}")
def upsert_checkpoint(
    doc_type: str,
    resource_key: str,
    body: CheckpointPayload,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(422, "不支持的恢复点类型")
    clean_key = resource_key.strip()[:80]
    if not clean_key:
        raise HTTPException(422, "恢复点标识不能为空")
    tenant, member = ctx
    # Always re-verify subject and review scope BEFORE checking receipts or mutating state
    if body.subject:
        if body.subject not in SUBJECTS:
            raise HTTPException(422, "学科无效")
        check_subject(db, member, body.subject)
    if doc_type == "review_draft" and _review_payload(db, member, body.subject, body.payload) != body.payload:
        raise HTTPException(403, "暂存记录包含当前无权复核的答卷")
    encoded = json.dumps(body.payload, ensure_ascii=False).encode("utf-8")
    if len(encoded) > _MAX_CHECKPOINT_BYTES:
        raise HTTPException(413, "暂存数据超出限制（256 KB）")

    return _mutate_checkpoint(db, tenant, member, doc_type, clean_key,
                              (body.operation_id or "").strip(), body.expected_checkpoint_version, body)


@router.delete("/workspace/checkpoints/{doc_type}/{resource_key}")
def delete_checkpoint(
    doc_type: str,
    resource_key: str,
    expected_checkpoint_version: int | None = Query(default=None, ge=0),
    operation_id: str | None = Query(default=None, max_length=80),
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(422, "不支持的恢复点类型")
    clean_key = resource_key.strip()[:80]
    if not clean_key:
        raise HTTPException(422, "恢复点标识不能为空")
    tenant, member = ctx
    return _mutate_checkpoint(db, tenant, member, doc_type, clean_key,
                              (operation_id or "").strip(), expected_checkpoint_version)


@router.get("/workspace/checkpoint-conflicts")
def list_checkpoint_conflicts(
    doc_type: str | None = None,
    resource_key: str | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    allowed = _allowed_subjects(db, member)
    q = db.query(WorkspaceCheckpointConflict).filter(
        WorkspaceCheckpointConflict.user_id == member.user_id,
        WorkspaceCheckpointConflict.tenant_id == tenant.id,
    )
    if doc_type:
        if doc_type not in ALLOWED_DOC_TYPES:
            raise HTTPException(422, "不支持的恢复点类型")
        q = q.filter(WorkspaceCheckpointConflict.doc_type == doc_type)
    if resource_key:
        q = q.filter(WorkspaceCheckpointConflict.resource_key == resource_key.strip()[:80])
    rows = q.order_by(WorkspaceCheckpointConflict.created_at.desc()).limit(30).all()
    out = []
    for c in rows:
        if c.subject and c.subject not in allowed:
            continue
        payload = c.payload
        if c.doc_type == "review_draft":
            payload = _review_payload(db, member, c.subject, payload)
            if not payload:
                continue
        out.append(_serialize_conflict(c, payload))
    return out


@router.delete("/workspace/checkpoint-conflicts/{conflict_id}")
def delete_checkpoint_conflict(
    conflict_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    row = (
        db.query(WorkspaceCheckpointConflict)
        .filter_by(id=conflict_id, tenant_id=tenant.id, user_id=member.user_id)
        .first()
    )
    if not row:
        raise HTTPException(404, "冲突副本不存在")
    if row.subject and row.subject not in _allowed_subjects(db, member):
        raise HTTPException(403, "当前账号无权删除该学科冲突副本")
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Phase 4: Persisted Background Task Queue (Idempotent, Resumable, Failed-Only Retry)
# ---------------------------------------------------------------------------


class TaskItemPayload(BaseModel):
    key: str = Field(..., min_length=1, max_length=80)
    label: str = Field(default="", max_length=120)
    student_id: int | None = None
    submission_id: int | None = None
    status: Literal["queued", "running", "succeeded", "failed", "cancelled", "needs_check"] = "queued"
    error: str = Field(default="", max_length=240)
    attempts: int = Field(default=0, ge=0)


class TaskCreateBody(BaseModel):
    task_type: Literal["batch_grading", "class_export", "backup"]
    subject: str = Field(default="", max_length=24)
    title: str = Field(..., min_length=1, max_length=140)
    operation_id: str | None = Field(default=None, max_length=80)
    provider_id: str = Field(default="", max_length=40)
    model_name: str = Field(default="", max_length=80)
    items: list[TaskItemPayload] = Field(default_factory=list, max_length=200)


class TaskUpdateBody(BaseModel):
    status: Literal["queued", "running", "partial", "succeeded", "failed", "cancelled", "needs_check"] | None = None
    items: list[TaskItemPayload] | None = Field(default=None, max_length=200)
    error_summary: str | None = Field(default=None, max_length=240)


def _serialize_task(t: DesktopTask) -> dict[str, Any]:
    return {
        "id": t.id,
        "task_type": t.task_type,
        "subject": t.subject,
        "title": t.title,
        "operation_id": t.operation_id,
        "provider_id": t.provider_id,
        "model_name": t.model_name,
        "status": t.status,
        "total_count": t.total_count,
        "done_count": t.done_count,
        "failed_count": t.failed_count,
        "items": t.items or [],
        "error_summary": t.error_summary or "",
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def _recompute_task_counts(t: DesktopTask, explicit_status: str | None = None) -> None:
    items = t.items or []
    t.total_count = len(items)
    t.done_count = sum(1 for it in items if it.get("status") == "succeeded")
    t.failed_count = sum(1 for it in items if it.get("status") == "failed")
    needs_check = sum(1 for it in items if it.get("status") == "needs_check")
    if explicit_status and explicit_status in ALLOWED_TASK_STATUSES:
        t.status = explicit_status
        return
    if not items:
        return
    if needs_check > 0:
        t.status = "needs_check"
    elif any(it.get("status") == "running" for it in items):
        t.status = "running"
    elif t.done_count == t.total_count:
        t.status = "succeeded"
    elif t.failed_count == t.total_count:
        t.status = "failed"
    elif t.done_count > 0 and t.failed_count > 0:
        t.status = "partial"
    elif any(it.get("status") == "queued" for it in items):
        t.status = "queued"


def task_student_id(item: dict) -> int | None:
    sid = item.get("student_id")
    if sid is None:
        key = str(item.get("key", "")).removeprefix("st-")
        if key.isascii() and key.isdigit() and len(key) <= 18:
            sid = int(key)
    return sid if type(sid) is int and 0 < sid < 2**63 else None


def _task_visible(db, member, task, cache=None):
    # Treat a batch as a unit. A partially redacted list could shift the
    # positional mapping of uploaded files to students during a retry.
    if member.role == "owner" or not task.items:
        return True
    if not task.subject:
        return False
    if cache is None:
        cache = {}
    if task.subject not in cache:
        cache[task.subject] = {sid for (sid,) in db.query(Student.id).filter(student_scope(db, member, task.subject))}
    return all(task_student_id(it) in cache[task.subject] for it in task.items)


def _owned_task(db: Session, task_id: int, ctx: tuple[Tenant, TenantMembership]) -> DesktopTask:
    tenant, member = ctx
    task = (
        db.query(DesktopTask)
        .filter(
            DesktopTask.id == task_id,
            DesktopTask.tenant_id == tenant.id,
            DesktopTask.user_id == member.user_id,
        )
        .first()
    )
    if not task:
        raise HTTPException(404, "任务不存在或无权访问")
    if task.subject:
        check_subject(db, member, task.subject)
    if not _task_visible(db, member, task):
        raise HTTPException(403, "任务中有学生已超出当前任教范围")
    return task


def claim_batch(db: Session, ctx, task_id: int, student_ids: list[int], subject: str,
                stage: str, retry: bool, demo: bool) -> Exam | None:
    """Claim the exact ordered upload list once, before any model call."""
    task = _owned_task(db, task_id, ctx)
    if task.task_type != "batch_grading" or task.subject != subject:
        raise HTTPException(409, "任务或学科不匹配")
    queued = [row for row in task.items if row["status"] == "queued"]
    if (not queued or [task_student_id(row) for row in queued] != student_ids
            or any((row.get("attempts", 0) > 0) != retry for row in queued)
            or (not retry and len(queued) != len(task.items))):
        raise HTTPException(409, "批改名单或顺序已变化，请在任务中心刷新")
    original = None
    for row in task.items:
        if row["status"] != "succeeded":
            continue
        saved = db.get(ExamSubmission, row["submission_id"]) if row.get("submission_id") else None
        if (not saved or saved.tenant_id != task.tenant_id or saved.student_id != task_student_id(row)
                or saved.uploaded_by != task.user_id or saved.exam.created_by != task.user_id
                or saved.exam.tenant_id != task.tenant_id or saved.exam.source_mode != "free_photo"
                or saved.exam.subject != subject or saved.exam.stage != stage
                or (saved.parser_provider or "").lower().startswith("demo") != demo
                or (original and original.id != saved.exam_id)):
            raise HTTPException(409, "无法核实原考试，已停止重试")
        original = saved.exam
    if original and db.query(ExamSubmission.id).filter(
        ExamSubmission.exam_id == original.id, ExamSubmission.student_id.in_(student_ids)
    ).first():
        raise HTTPException(409, "原考试已有该学生的答卷，请先核对")
    items = [
        {**it, "status": "running", "attempts": max(1, it.get("attempts", 0))}
        if it["status"] == "queued" else it for it in task.items
    ]
    changed = db.query(DesktopTask).filter_by(id=task.id, updated_at=task.updated_at).update(
        {"items": items, "status": "running", "updated_at": utcnow()}, synchronize_session=False
    )
    if not changed:
        raise HTTPException(409, "任务已经变更，请刷新")
    db.commit()
    return original


def record_batch_result(db: Session, task_id: int, student_id: int | None, *,
                        submission_id: int | None = None, error: str = ""):
    """Persist each receipt with its submission, even if the WebView disconnects."""
    task = db.get(DesktopTask, task_id, populate_existing=True)
    if task is None:
        return
    items = []
    for row in task.items:
        if row["status"] == "running" and (student_id is None or task_student_id(row) == student_id):
            status = "needs_check" if student_id is None else "succeeded" if submission_id else "failed"
            row = {**row, "status": status, "submission_id": submission_id, "error": error[:240]}
        items.append(row)
    if task.items != items:
        task.items = items
        _recompute_task_counts(task)


@router.get("/tasks")
def list_tasks(
    subject: str | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    allowed = _allowed_subjects(db, member)
    q = db.query(DesktopTask).filter(
        DesktopTask.tenant_id == tenant.id,
        DesktopTask.user_id == member.user_id,
    )
    if subject:
        if subject not in allowed:
            raise HTTPException(403, "未获得该学科权限")
        q = q.filter(DesktopTask.subject == subject)
    rows = q.order_by(DesktopTask.updated_at.desc()).limit(40).all()
    cache = {}
    return [_serialize_task(t) for t in rows
            if (not t.subject or t.subject in allowed) and _task_visible(db, member, t, cache)]


@router.post("/tasks")
def create_task(
    body: TaskCreateBody,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, member = ctx
    if body.subject:
        if body.subject not in SUBJECTS:
            raise HTTPException(422, "学科无效")
        check_subject(db, member, body.subject)
    op_id = (body.operation_id or "").strip() or f"op-{secrets.token_hex(8)}"
    # Idempotency: identical (tenant_id, operation_id) returns the existing task instead of duplicating.
    existing = (
        db.query(DesktopTask)
        .filter(DesktopTask.tenant_id == tenant.id, DesktopTask.operation_id == op_id)
        .first()
    )
    if existing:
        if existing.user_id != member.user_id:
            raise HTTPException(409, "操作标识已被其他任务占用")
        return _serialize_task(_owned_task(db, existing.id, ctx))

    items = [it.model_dump() for it in body.items]
    task = DesktopTask(
        tenant_id=tenant.id,
        user_id=member.user_id,
        role=member.role,
        subject=body.subject,
        task_type=body.task_type,
        title=body.title.strip()[:140],
        operation_id=op_id,
        provider_id=body.provider_id.strip()[:40],
        model_name=body.model_name.strip()[:80],
        status="queued",
        items=items,
    )
    if not _task_visible(db, member, task):
        raise HTTPException(403, "任务学生不在当前任教范围")
    _recompute_task_counts(task)
    db.add(task)
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


@router.put("/tasks/{task_id}")
def update_task(
    task_id: int,
    body: TaskUpdateBody,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    task = _owned_task(db, task_id, ctx)
    if task.task_type == "batch_grading":
        raise HTTPException(409, "批改进度由服务端记录，请从任务中心重试或取消")
    if body.items is not None:
        task.items = [it.model_dump() for it in body.items]
    if body.error_summary is not None:
        task.error_summary = body.error_summary[:240]
    _recompute_task_counts(task, body.status)
    task.updated_at = utcnow()
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


@router.post("/tasks/{task_id}/retry-failed")
def retry_failed_items(
    task_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Reset ONLY failed items back to queued; succeeded and needs_check items are NEVER re-dispatched."""
    task = _owned_task(db, task_id, ctx)
    if any(it.get("status") == "running" for it in task.items or []):
        raise HTTPException(409, "本批仍有正在处理的答卷")
    updated: list[dict[str, Any]] = []
    retried_keys: list[str] = []
    for raw in task.items or []:
        item = dict(raw)
        if item.get("status") == "queued" and item.get("attempts", 0) > 0:
            retried_keys.append(item["key"])
        elif item.get("status") == "failed":
            item["status"] = "queued"
            item["error"] = ""
            item["attempts"] = int(item.get("attempts") or 0) + 1
            retried_keys.append(str(item.get("key") or ""))
        updated.append(item)
    if not retried_keys:
        raise HTTPException(409, "当前没有可重试的失败项（已成功或待核对项不会自动重发）")
    if task.items == updated:
        return {"ok": True, "retried_keys": retried_keys, "task": _serialize_task(task)}
    task.items = updated
    task.error_summary = ""
    _recompute_task_counts(task, "queued")
    task.updated_at = utcnow()
    db.commit()
    db.refresh(task)
    return {"ok": True, "retried_keys": retried_keys, "task": _serialize_task(task)}


@router.post("/tasks/{task_id}/cancel")
def cancel_task(
    task_id: int,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Cancel only remaining queued items; already-succeeded items remain untouched."""
    task = _owned_task(db, task_id, ctx)
    updated = []
    for raw in task.items or []:
        item = dict(raw)
        if item.get("status") == "queued":
            item["status"] = "cancelled"
        updated.append(item)
    task.items = updated
    _recompute_task_counts(task, "cancelled")
    task.updated_at = utcnow()
    db.commit()
    db.refresh(task)
    return {"ok": True, "task": _serialize_task(task)}
