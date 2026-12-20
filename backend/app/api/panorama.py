"""Cross-subject student panorama, teacher profile, and household compliance settings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import assert_student_access, get_active_teacher_tenant, get_current_user
from app.api.learning import tenant_header
from app.core.database import get_db
from app.models.learning import TeacherProfile, TenantSetting
from app.schemas.schemas import StageType, SubjectType
from app.services.diagnosis.engine import build_student_diagnosis_report

router = APIRouter(prefix="/api/v1")


@router.get("/analytics/students/{student_id}/panorama")
def get_student_cross_subject_panorama(
    student_id: int,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """
    Single-student cross-subject (Math / Physics / Chemistry / Biology) panorama view.
    Designed for multi-subject private tutors, parents, and students.
    Strictly enforces per-subject RBAC: unauthorized subjects for a single-subject teacher are omitted.
    """
    from app.seeds.knowledge_graph import SUBJECT_LABELS

    subjects_data = []
    student_meta = None
    for subj in ("math", "physics", "chemistry", "biology"):
        try:
            st, _role = assert_student_access(db, user, student_id, tid, subj)
            student_meta = st
        except HTTPException:
            continue
        rep = build_student_diagnosis_report(db, st, subject=subj)
        subjects_data.append(
            {
                "subject": subj,
                "label": SUBJECT_LABELS[subj],
                "submission_count": rep.submission_count,
                "average_score_rate": rep.average_score_rate,
                "overall_mastery": rep.overall_mastery,
                "ability_score": rep.cognitive_summary.get("ability_score", 50.0),
                "ability_level": rep.cognitive_summary.get("ability_level", "待评估"),
                "potential_gain": rep.cognitive_summary.get("potential_gain", 0.0),
                "weak_count": len(rep.weak_points),
                "strong_count": len(rep.strong_points),
                "top_weak_points": [
                    {
                        "id": w.knowledge_node_id,
                        "code": w.code,
                        "name": w.name,
                        "mastery_score": w.mastery_score,
                        "top_error_type": w.top_error_type,
                    }
                    for w in rep.weak_points[:4]
                ],
                "abilities": rep.abilities,
            }
        )

    if not student_meta:
        raise HTTPException(403, "没有权限查看该学生任何学科的学情全景")

    active_subjects = [s for s in subjects_data if s["submission_count"] > 0]
    priority_subject = (
        min(active_subjects, key=lambda s: s["overall_mastery"])["subject"] if active_subjects else (subjects_data[0]["subject"] if subjects_data else None)
    )
    return {
        "student_id": student_meta.id,
        "student_name": student_meta.name,
        "stage": student_meta.stage,
        "grade_label": student_meta.grade_label,
        "authorized_subjects": [s["subject"] for s in subjects_data],
        "priority_subject": priority_subject,
        "overall_avg_mastery": round(
            sum(s["overall_mastery"] for s in active_subjects) / len(active_subjects), 1
        ) if active_subjects else 0.0,
        "subjects": subjects_data,
    }


class TeacherProfileUpdate(BaseModel):
    subjects: list[SubjectType] = Field(min_length=1, max_length=4)
    stages: list[StageType] = Field(min_length=1, max_length=2)
    bio: str = Field(default="", max_length=240)


@router.get("/teacher/profile")
def get_teacher_profile(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = db.get(TeacherProfile, user.id)
    if not prof:
        return {
            "user_id": user.id,
            "subjects": ["math", "physics", "chemistry", "biology"],
            "stages": ["junior", "senior"],
            "bio": "",
        }
    return {
        "user_id": user.id,
        "subjects": prof.subjects or ["math", "physics", "chemistry", "biology"],
        "stages": prof.stages or ["junior", "senior"],
        "bio": prof.bio or "",
    }


@router.put("/teacher/profile")
def update_teacher_profile(
    body: TeacherProfileUpdate,
    ctx=Depends(get_active_teacher_tenant),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = db.get(TeacherProfile, user.id)
    if not prof:
        prof = TeacherProfile(user_id=user.id)
        db.add(prof)
    prof.subjects = list(dict.fromkeys(body.subjects))
    prof.stages = list(dict.fromkeys(body.stages))
    prof.bio = body.bio.strip()
    db.commit()
    return {"ok": True, "subjects": prof.subjects, "stages": prof.stages, "bio": prof.bio}


class ComplianceUpdate(BaseModel):
    show_ranking_to_family: bool


@router.get("/tenant/compliance")
def get_tenant_compliance(
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    setting = db.get(TenantSetting, tenant.id)
    return {
        "tenant_id": tenant.id,
        "can_edit": mem.role == "owner",
        "show_ranking_to_family": bool(setting.show_ranking_to_family) if setting else False,
    }


@router.put("/tenant/compliance")
def update_tenant_compliance(
    body: ComplianceUpdate,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    if mem.role != "owner":
        raise HTTPException(403, "仅教学空间管理员可修改合规展示开关")
    setting = db.get(TenantSetting, tenant.id)
    if not setting:
        setting = TenantSetting(tenant_id=tenant.id, show_ranking_to_family=body.show_ranking_to_family)
        db.add(setting)
    else:
        setting.show_ranking_to_family = body.show_ranking_to_family
    db.commit()
    return {"ok": True, "show_ranking_to_family": setting.show_ranking_to_family}
