"""Classroom join code, self-application, and teacher approval workflow."""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import enroll, get_active_teacher_tenant, get_current_user
from app.core.database import get_db
from app.models.entities import Classroom, Student, StudentParentLink
from app.models.learning import ClassJoinRequest

router = APIRouter(prefix="/api/v1")


def _classroom_join_code(cid: int, tenant_id: int) -> str:
    # Deterministic readable class join code (e.g., C104-A7F2)
    digest = hashlib.sha256(f"lx-class-{tenant_id}-{cid}".encode("utf-8")).hexdigest()[:4].upper()
    return f"C{cid}-{digest}"


@router.get("/classrooms/{cid}/join-code")
def get_classroom_join_code(
    cid: int,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    room = db.get(Classroom, cid)
    if not room or room.tenant_id != tenant.id:
        raise HTTPException(404, "班级不存在")
    return {"classroom_id": room.id, "classroom_name": room.name, "join_code": _classroom_join_code(room.id, tenant.id)}


class ClassJoinIn(BaseModel):
    join_code: str = Field(min_length=4, max_length=24)
    student_name: str = Field(min_length=1, max_length=60)
    student_no: str | None = Field(default=None, max_length=40)


@router.post("/classrooms/join")
def request_join_classroom(
    body: ClassJoinIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = body.join_code.strip().upper()
    m = code.split("-")
    if len(m) != 2 or not m[0].startswith("C") or not m[0][1:].isdigit():
        raise HTTPException(422, "班级码格式不正确（示例：C1-XXXX）")
    cid = int(m[0][1:])
    room = db.get(Classroom, cid)
    if not room or _classroom_join_code(room.id, room.tenant_id) != code:
        raise HTTPException(404, "班级码无效或班级不存在")
    req = ClassJoinRequest(
        classroom_id=room.id,
        requester_user_id=user.id,
        student_name=body.student_name.strip(),
        student_no=(body.student_no or "").strip() or None,
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return {
        "id": req.id,
        "classroom_id": room.id,
        "classroom_name": room.name,
        "student_name": req.student_name,
        "status": req.status,
    }


@router.get("/classrooms/join-requests")
def list_class_join_requests(
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    rows = (
        db.query(ClassJoinRequest, Classroom)
        .join(Classroom, ClassJoinRequest.classroom_id == Classroom.id)
        .filter(Classroom.tenant_id == tenant.id, ClassJoinRequest.status == "pending")
        .order_by(ClassJoinRequest.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "classroom_id": c.id,
            "classroom_name": c.name,
            "student_name": r.student_name,
            "student_no": r.student_no,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r, c in rows
    ]


class JoinDecision(BaseModel):
    approve: bool


@router.put("/classrooms/join-requests/{req_id}")
def review_class_join_request(
    req_id: int,
    body: JoinDecision,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    req = db.get(ClassJoinRequest, req_id)
    if not req:
        raise HTTPException(404, "申请不存在")
    room = db.get(Classroom, req.classroom_id)
    if not room or room.tenant_id != tenant.id:
        raise HTTPException(403, "无权审批该班级申请")
    if req.status != "pending":
        raise HTTPException(409, "该申请已处理")
    if not body.approve:
        req.status = "rejected"
        db.commit()
        return {"ok": True, "status": "rejected"}

    st = Student(
        tenant_id=tenant.id,
        classroom_id=room.id,
        name=req.student_name,
        student_no=req.student_no,
        stage=room.stage,
        grade_label=room.grade_label,
    )
    db.add(st)
    db.flush()
    enr = enroll(db, st)
    sid = enr.sid
    # Link requesting parent automatically if they are not already linked
    existing_link = (
        db.query(StudentParentLink)
        .filter_by(student_id=st.id, parent_user_id=req.requester_user_id)
        .first()
    )
    if not existing_link:
        db.add(StudentParentLink(student_id=st.id, parent_user_id=req.requester_user_id, relation_label="家长"))
    req.status = "approved"
    db.commit()
    return {"ok": True, "status": "approved", "student_id": st.id, "sid": sid}
