"""Teacher classrooms, roster students, and parent-student binding routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import allowed, family_ids, get_active_teacher_tenant, get_current_user, owner
from app.api.roster import add_student, bind, describe
from app.core.database import get_db
from app.models.entities import Classroom, ExamSubmission, Student, Tenant, TenantMembership, User
from app.models.learning import Assignment, Enrollment
from app.schemas.schemas import BindStudentRequest, ClassroomCreate, ClassroomOut, StudentCreate, StudentOut

router = APIRouter(prefix="/api/v1")


@router.get("/classrooms", response_model=list[ClassroomOut])
def list_classrooms(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    classrooms = (
        db.query(Classroom)
        .options(joinedload(Classroom.students))
        .filter(Classroom.tenant_id == tenant.id)
        .order_by(Classroom.id.asc())
        .all()
    )
    return [
        ClassroomOut(
            id=c.id,
            tenant_id=c.tenant_id,
            name=c.name,
            stage=c.stage,
            grade_label=c.grade_label,
            mode=c.mode,
            student_count=db.query(Student).filter(Student.classroom_id == c.id, allowed(db, ctx[1])).count(),
        )
        for c in classrooms
        if ctx[1].role == "owner"
        or db.query(Student).filter(allowed(db, ctx[1]), Student.classroom_id == c.id).first()
    ]


@router.post("/classrooms", response_model=ClassroomOut)
def create_classroom(
    payload: ClassroomCreate,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = owner(ctx)
    cls = Classroom(
        tenant_id=tenant.id,
        name=payload.name.strip(),
        stage=payload.stage,
        grade_label=payload.grade_label.strip(),
        mode=payload.mode,
    )
    db.add(cls)
    db.commit()
    db.refresh(cls)
    return ClassroomOut(
        id=cls.id,
        tenant_id=cls.tenant_id,
        name=cls.name,
        stage=cls.stage,
        grade_label=cls.grade_label,
        mode=cls.mode,
        student_count=0,
    )


@router.get("/students", response_model=list[StudentOut])
def list_students(
    archived: bool = False,
    classroom_id: int | None = None,
    stage: str | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    q = (
        db.query(Student)
        .options(
            joinedload(Student.classroom), selectinload(Student.submissions).joinedload(ExamSubmission.exam)
        )
        .filter(allowed(db, mem, active=False))
    )
    q = q.join(Enrollment).filter(
        Enrollment.status != "active" if archived else Enrollment.status == "active"
    )
    if classroom_id:
        q = q.filter(Student.classroom_id == classroom_id)
    if stage:
        q = q.filter(Student.stage == stage)
    assignments = db.query(Assignment).filter_by(teacher_id=mem.user_id, tenant_id=mem.tenant_id).all()
    return [describe(db, st, mem=mem, assignments=assignments) for st in q.order_by(Student.id.desc())]


@router.post("/students", response_model=StudentOut)
def create_student(payload: StudentCreate, ctx=Depends(owner), db: Session = Depends(get_db)):
    st = add_student(db, ctx[0], payload)
    db.commit()
    return describe(db, st, mem=ctx[1])


@router.post("/parent/bind", response_model=StudentOut)
def bind_student_for_parent(
    payload: BindStudentRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return bind(db, user, payload)


@router.get("/parent/students", response_model=list[StudentOut])
def list_parent_students(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [
        describe(db, s, user=user) for s in db.query(Student).filter(Student.id.in_(family_ids(db, user)))
    ]
