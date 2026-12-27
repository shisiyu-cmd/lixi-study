import secrets
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token, hash_password
from app.models.entities import Student, StudentParentLink, Tenant, TenantMembership, User
from app.models.learning import Assignment, Closure, Enrollment, Identity, Share

bearer_scheme = HTTPBearer(auto_error=False)
SUBJECTS = ("math", "physics", "chemistry", "biology")


def enroll(db, student, demo=False):
    sid = "SY826439" if demo else None
    while not sid or db.get(Identity, sid):
        sid = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(8))
    guardian = (
        db.query(StudentParentLink).filter_by(student_id=student.id).order_by(StudentParentLink.id).first()
    )
    identity = Identity(sid=sid, primary_guardian=guardian.parent_user_id if guardian else None)
    if demo:
        enable_login(db, identity, student, "123456")
    row = Enrollment(student=student, identity=identity)
    db.add(row)
    db.flush()
    return row


def enable_login(db, identity, student, pin):
    if not identity.user_id:
        user = User(
            phone_or_email="managed-" + secrets.token_hex(16),
            default_portal="student",
            full_name=student.name,
            hashed_password=hash_password(secrets.token_hex(24)),
        )
        db.add(user)
        db.flush()
        identity.user_id = user.id
    identity.pin_hash = hash_password(pin)
    identity.version = (identity.version or 0) + 1
    identity.failures = 0
    identity.locked_until = None


def backfill(db, demo=False):
    missing = db.query(Student).outerjoin(Enrollment).filter(Enrollment.student_id.is_(None))
    for st in missing.all():
        enroll(db, st, demo and st.bind_code == "DEMO01" and st.name == "林思远")
    db.commit()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    portal: str | None = Header(default=None, alias="X-Portal"),
    db: Session = Depends(get_db),
) -> User:
    payload = decode_access_token(credentials.credentials) if credentials else None
    user = db.get(User, int(payload["sub"])) if payload and "sub" in payload else None
    closure = db.get(Closure, user.id) if user else None
    if not user or (closure and closure.closed):
        raise HTTPException(401, "请重新登录")
    if user.default_portal == "student":
        identity = db.query(Identity).filter_by(user_id=user.id).first()
        if not identity or identity.version != payload.get("version"):
            raise HTTPException(401, "学习码已更新，请重新登录")
        portal = "student"
    user.portal = portal
    return user


def get_active_teacher_tenant(
    user: User = Depends(get_current_user),
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    db: Session = Depends(get_db),
) -> tuple[Tenant, TenantMembership]:
    q = db.query(TenantMembership).filter(
        TenantMembership.user_id == user.id, TenantMembership.role.in_(["owner", "teacher"])
    )
    if x_tenant_id is not None:
        q = q.filter_by(tenant_id=x_tenant_id)
    membership = q.order_by(TenantMembership.id).first()
    if not membership or user.portal in ("student", "parent"):
        raise HTTPException(403, "当前账号无教师工作空间权限")
    return membership.tenant, membership


def check_subject(db, mem, subject):
    if (
        mem.role != "owner"
        and not db.query(Assignment)
        .filter_by(teacher_id=mem.user_id, tenant_id=mem.tenant_id, subject=subject)
        .first()
    ):
        raise HTTPException(403, "没有该学科的任教权限")


def owner(ctx=Depends(get_active_teacher_tenant)):
    if ctx[1].role != "owner":
        raise HTTPException(403, "请联系空间管理员操作")
    return ctx


def scopes(db, membership, scope, subject=None):
    query = select(Assignment.target_id).where(
        Assignment.teacher_id == membership.user_id,
        Assignment.tenant_id == membership.tenant_id,
        Assignment.scope == scope,
    )
    if subject is not None:
        query = query.where(Assignment.subject == subject)
    return query


def allowed(db, membership, subject=None, active=True):
    conditions = [Student.tenant_id == membership.tenant_id]
    if active:
        conditions.append(Student.id.in_(select(Enrollment.student_id).where(Enrollment.status == "active")))
    if membership.role != "owner":
        conditions.append(
            or_(
                Student.id.in_(scopes(db, membership, "student", subject)),
                Student.classroom_id.in_(scopes(db, membership, "classroom", subject)),
            )
        )
    return and_(*conditions)


def family_ids(db, user):
    if user.default_portal == "student":
        sids = select(Identity.sid).where(Identity.user_id == user.id)
    else:
        sids = (
            select(Enrollment.sid)
            .join(StudentParentLink, StudentParentLink.student_id == Enrollment.student_id)
            .where(StudentParentLink.parent_user_id == user.id)
        )
    return select(Enrollment.student_id).where(Enrollment.sid.in_(sids))


def assert_student_access(db, user, student_id, x_tenant_id=None, subject=None, *, write=False):
    st = db.get(Student, student_id)
    if not st:
        raise HTTPException(404, "学生不存在")
    if user.portal not in ("parent", "student") and x_tenant_id in (None, st.tenant_id):
        mem = db.query(TenantMembership).filter_by(tenant_id=st.tenant_id, user_id=user.id).first()
        if mem and mem.role in ("owner", "teacher"):
            if db.query(Student).filter(Student.id == student_id, allowed(db, mem, subject)).first():
                return st, "teacher"
            raise HTTPException(403, "无该学生或学科的任教权限")
    if (
        user.portal != "teacher"
        and db.query(Enrollment)
        .filter(Enrollment.student_id == student_id, Enrollment.student_id.in_(family_ids(db, user)))
        .first()
    ):
        if write and db.get(Enrollment, student_id).status != "active":
            raise HTTPException(409, "档案已归档，仅可查看历史记录")
        return st, "student" if user.default_portal == "student" else "parent"
    raise HTTPException(403, "无权访问该学生档案")


def readable_submission(db, user, sub, tenant_id):
    if sub.status == "withdrawn":
        raise HTTPException(404, "答卷已撤回")
    try:
        return assert_student_access(db, user, sub.student_id, tenant_id, sub.exam.subject)
    except HTTPException as exc:
        if exc.status_code != 403 or user.portal in ("student", "parent"):
            raise
        _, mem = get_active_teacher_tenant(user, tenant_id, db)
        target = (
            db.query(Student)
            .join(Share, Share.target_id == Student.id)
            .filter(
                allowed(db, mem, sub.exam.subject),
                Share.source_id == sub.student_id,
                Share.subject == sub.exam.subject,
            )
            .first()
        )
        if not target:
            raise
        return target, "shared"
