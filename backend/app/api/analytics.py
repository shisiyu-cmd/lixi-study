"""Teacher dashboard and student diagnosis analytics routes."""

from __future__ import annotations

from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.deps import allowed, assert_student_access, get_active_teacher_tenant, get_current_user
from app.core.database import get_db
from app.models.entities import Tenant, TenantMembership, User
from app.models.learning import Assignment
from app.schemas.schemas import StudentDiagnosisReport, TeacherDashboardOut
from app.seeds.knowledge_graph import SUBJECT_LABELS
from app.services.diagnosis.engine import build_student_diagnosis_report, build_teacher_dashboard
from app.services.weekly_report import compile_weekly_parent_report_pdf

router = APIRouter(prefix="/api/v1")


@router.get("/analytics/dashboard", response_model=TeacherDashboardOut)
def get_teacher_dashboard(
    subject: Literal["math", "physics", "chemistry", "biology"] = "physics",
    stage: Literal["junior", "senior"] | None = None,
    classroom_id: int | None = None,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = ctx
    if (
        ctx[1].role != "owner"
        and not db.query(Assignment)
        .filter_by(tenant_id=tenant.id, teacher_id=ctx[1].user_id, subject=subject)
        .first()
    ):
        raise HTTPException(403, "没有该科任教权限")
    return build_teacher_dashboard(
        db,
        tenant,
        subject=subject,
        stage=stage,
        classroom_id=classroom_id,
        access_filter=allowed(db, ctx[1], subject),
    )


@router.get("/analytics/students/{student_id}", response_model=StudentDiagnosisReport)
def get_student_diagnosis(
    student_id: int,
    subject: Literal["math", "physics", "chemistry", "biology"] = "physics",
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    student, _ = assert_student_access(db, user, student_id, x_tenant_id, subject)
    return build_student_diagnosis_report(db, student, subject=subject)


@router.get("/students/{student_id}/weekly-report.pdf")
def export_weekly_parent_report_pdf(
    student_id: int,
    subject: Literal["math", "physics", "chemistry", "biology"] = "physics",
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export printable anti-anxiety weekly parent progress & ROI report PDF (RBAC protected)."""
    student, _ = assert_student_access(db, user, student_id, x_tenant_id, subject)
    report = build_student_diagnosis_report(db, student, subject=subject)
    subj_label = SUBJECT_LABELS.get(subject, subject)
    pdf_bytes = compile_weekly_parent_report_pdf(report, subj_label)
    fname = quote(f"{student.name}-{subj_label}-每周学情简报.pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=weekly_report.pdf; filename*=UTF-8''{fname}"},
    )
