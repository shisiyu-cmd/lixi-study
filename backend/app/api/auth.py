"""Authentication routes: register, login, current profile."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.common import _build_user_profile
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import (
    auth_login_fail_limiter,
    auth_login_ip_burst_limiter,
    auth_login_ip_fail_limiter,
    auth_register_limiter,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import Classroom, Tenant, TenantMembership, User
from app.models.learning import Closure, Identity
from app.schemas.schemas import LoginRequest, RegisterRequest, TokenResponse, UserProfile

router = APIRouter(prefix="/api/v1")


@router.post("/auth/register", response_model=TokenResponse)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    auth_register_limiter.check(f"reg:{client_ip}")
    if (
        len(payload.phone_or_email.strip()) < 3
        or not payload.full_name.strip()
        or payload.phone_or_email.startswith(("managed-", "closed-"))
    ):
        raise HTTPException(422, "请填写有效姓名和账号")
    if db.query(User).filter(User.phone_or_email == payload.phone_or_email.strip()).first():
        raise HTTPException(status_code=400, detail="该手机号或邮箱已被注册")

    user = User(
        phone_or_email=payload.phone_or_email.strip(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        default_portal=payload.portal,
    )
    db.add(user)
    db.flush()

    if payload.portal == "teacher":
        t_name = (payload.tenant_name or f"{payload.full_name.strip()}的教学空间").strip()
        tenant = Tenant(name=t_name, tenant_type=payload.tenant_type)
        db.add(tenant)
        db.flush()
        db.add(TenantMembership(tenant_id=tenant.id, user_id=user.id, role="owner"))
        # Create a sensible default group/class so teacher can immediately add students
        default_cls = Classroom(
            tenant_id=tenant.id,
            name="默认1对1辅导组" if payload.tenant_type == "tutor" else "默认教学班",
            stage="senior",
            grade_label="高一",
            mode="tutor_group" if payload.tenant_type == "tutor" else "school_class",
        )
        db.add(default_cls)

    db.commit()
    closure = db.get(Closure, user.id)
    if closure and closure.closed:
        raise HTTPException(401, "账号已注销")
    identity = db.query(Identity).filter_by(user_id=user.id).first()
    token = create_access_token(str(user.id), {"version": identity.version} if identity else None)
    return TokenResponse(access_token=token, user=_build_user_profile(db, user))


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    acct = payload.phone_or_email.strip().lower()
    acct_key = f"login:{client_ip}:{acct}"
    ip_key = f"login-ip:{client_ip}"
    # NAT-safe burst cap + failure-based lockout so legit school/office logins aren't blocked
    auth_login_ip_burst_limiter.check(ip_key)
    auth_login_fail_limiter.check_only(acct_key)
    auth_login_ip_fail_limiter.check_only(ip_key)

    user = db.query(User).filter(User.phone_or_email == payload.phone_or_email.strip()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        auth_login_fail_limiter.record(acct_key)
        auth_login_ip_fail_limiter.record(ip_key)
        raise HTTPException(status_code=401, detail="账号或密码错误")
    auth_login_fail_limiter.clear_key(acct_key)
    closure = db.get(Closure, user.id)
    if closure and closure.closed:
        raise HTTPException(401, "账号已注销")
    identity = db.query(Identity).filter_by(user_id=user.id).first()
    token = create_access_token(str(user.id), {"version": identity.version} if identity else None)
    return TokenResponse(access_token=token, user=_build_user_profile(db, user))


@router.get("/auth/me", response_model=UserProfile)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _build_user_profile(db, user)
