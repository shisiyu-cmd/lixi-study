from fastapi import HTTPException
from app.api.deps import SUBJECTS, enroll
from app.models.entities import Classroom, Student, StudentParentLink, TenantMembership, generate_bind_code
from app.models.learning import Enrollment, Assignment
from app.schemas.schemas import StudentOut


def guardians(db, sid):
    return {
        x
        for (x,) in db.query(StudentParentLink.parent_user_id)
        .join(Enrollment, Enrollment.student_id == StudentParentLink.student_id)
        .filter(Enrollment.sid == sid)
    }


def describe(db, st, *, mem=None, user=None, assignments=None):
    row = db.get(Enrollment, st.id)
    subjects = SUBJECTS
    primary = bool(user and row.identity.primary_guardian == user.id)
    admin = mem and mem.role == "owner"
    if mem and not admin:
        if assignments is None:
            assignments = db.query(Assignment).filter_by(teacher_id=mem.user_id, tenant_id=mem.tenant_id)
        subjects = sorted(
            {
                a.subject
                for a in assignments
                if a.target_id == (st.id if a.scope == "student" else st.classroom_id)
            }
        )
    return StudentOut(
        id=st.id,
        tenant_id=st.tenant_id,
        classroom_id=st.classroom_id,
        classroom_name=st.classroom.name if st.classroom else None,
        name=st.name,
        student_no=st.student_no,
        stage=st.stage,
        grade_label=st.grade_label,
        bind_code=st.bind_code if admin or primary else "",
        notes=st.notes if admin else None,
        sid=row.sid,
        status=row.status,
        login_enabled=bool(row.identity.pin_hash),
        primary=primary,
        subjects=subjects,
        parent_count=len(guardians(db, row.sid)),
        submission_count=sum(s.exam.subject in subjects for s in st.submissions),
    )


def add_student(db, tenant, payload):
    cls = None
    if payload.classroom_id is not None:
        cls = db.query(Classroom).filter_by(id=payload.classroom_id, tenant_id=tenant.id).first()
        if not cls:
            raise HTTPException(404, "指定班级不存在")
    no = (payload.student_no or "").strip() or None
    if not payload.name.strip() or (
        no and db.query(Student).filter_by(tenant_id=tenant.id, student_no=no).first()
    ):
        raise HTTPException(409, "学生姓名为空或学号重复")
    code = generate_bind_code()
    while db.query(Student).filter_by(bind_code=code).first():
        code = generate_bind_code()
    st = Student(
        tenant_id=tenant.id,
        classroom=cls,
        name=payload.name.strip(),
        student_no=no,
        stage=cls.stage if cls else payload.stage,
        grade_label=payload.grade_label.strip(),
        bind_code=code,
        notes=payload.notes,
    )
    db.add(st)
    db.flush()
    enroll(db, st)
    return st


def bind(db, user, payload):
    if user.default_portal == "student":
        raise HTTPException(403, "学生账号不能绑定孩子")
    st = db.query(Student).filter_by(bind_code=payload.bind_code.strip().upper()).first()
    if not st:
        raise HTTPException(404, "绑定码无效，请向老师核对")
    row = db.get(Enrollment, st.id)
    # Serialize guardian changes even on SQLite.
    from app.models.learning import Identity

    db.query(Identity).filter_by(sid=row.sid).update({Identity.sid: Identity.sid})
    parents = guardians(db, row.sid)
    if user.id not in parents:
        if len(parents) >= 4:
            raise HTTPException(409, "同一学生最多绑定四位家长")
        if not parents:
            row.identity.primary_guardian = user.id
        db.add(
            StudentParentLink(
                student_id=st.id,
                parent_user_id=user.id,
                relation_label=payload.relation_label.strip() or "家长",
            )
        )
        if not db.query(TenantMembership).filter_by(tenant_id=st.tenant_id, user_id=user.id).first():
            db.add(TenantMembership(tenant_id=st.tenant_id, user_id=user.id, role="parent"))
        db.commit()
    return describe(db, st, user=user)
