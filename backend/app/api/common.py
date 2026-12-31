"""Shared API helpers used across route modules."""

from __future__ import annotations

from datetime import date, timezone, timedelta

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from app.api.deps import SUBJECTS
from app.core.config import get_settings
from app.models.entities import (
    ExamSubmission,
    QuestionKnowledgeLink,
    Tenant,
    TenantMembership,
    User,
)
from app.models.learning import Assignment, Quota
from app.schemas.schemas import QuestionOut, SubmissionOut, TenantSummary, UserProfile
from app.services.diagrams import build_question_figure
from app.services.grading_audit import audit_question_record, audit_submission_summary
from app.services.grading_evidence import collect_question_evidence_bundle, derive_question_feedback
from app.services.parser.vision_parser import parse_exam_images


def _build_user_profile(db: Session, user: User) -> UserProfile:
    memberships = (
        db.query(TenantMembership)
        .options(joinedload(TenantMembership.tenant))
        .filter(TenantMembership.user_id == user.id)
        .all()
    )
    tenants = [
        TenantSummary(
            id=m.tenant.id,
            name=m.tenant.name,
            tenant_type=m.tenant.tenant_type,
            role=m.role,
            subjects=SUBJECTS
            if m.role == "owner"
            else sorted(
                {a.subject for a in db.query(Assignment).filter_by(tenant_id=m.tenant_id, teacher_id=user.id)}
            ),
            vision_base_url=m.tenant.vision_base_url,
            vision_model=m.tenant.vision_model,
        )
        for m in memberships
        if m.tenant
    ]
    return UserProfile(
        id=user.id,
        phone_or_email=user.phone_or_email,
        full_name=user.full_name,
        default_portal=user.default_portal,
        tenants=tenants,
    )

def review_version(sub: ExamSubmission) -> str:
    # SQLite reads UTC DateTime columns back without a timezone.
    stamp = sub.updated_at or sub.created_at
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")


def lock_submission(db: Session, sub: ExamSubmission, expected: str | None = None) -> None:
    """Serialize appeal, grading and review writes, even when only a child row changes."""
    from app.models.entities import utcnow

    conflict = "答卷或申诉已更新，请刷新并重新核对后再操作"
    if expected is not None and expected != review_version(sub):
        raise HTTPException(409, conflict)
    previous = sub.updated_at
    now = utcnow()
    stamp = previous if previous.tzinfo else previous.replace(tzinfo=timezone.utc)
    changed = max(now, stamp + timedelta(microseconds=1))
    locked = db.execute(
        update(ExamSubmission)
        .where(ExamSubmission.id == sub.id, ExamSubmission.updated_at == previous,
               ExamSubmission.status == sub.status)
        .values(updated_at=changed)
        .execution_options(synchronize_session=False)
    )
    if locked.rowcount != 1:
        raise HTTPException(409, conflict)
    db.refresh(sub, attribute_names=["updated_at"])


def question_totals(sub: ExamSubmission) -> tuple[float, float]:
    """Return ``(total_obtained, effective_total_max)`` without shrinking declared ``sub.total_max`` on partial scans."""
    if not sub.questions:
        return round(float(sub.total_obtained or 0.0), 2), round(float(sub.total_max or 0.0), 2)
    earned = round(sum(q.obtained_score for q in sub.questions), 2)
    parsed_max = round(sum(q.max_score for q in sub.questions), 2)
    stored_max = round(float(sub.total_max or 0.0), 2)
    effective_max = stored_max if stored_max > 0 else parsed_max
    return earned, effective_max


def _serialize_submission(
    sub: ExamSubmission,
    *,
    role: str = "teacher",
    meta_by_qid: dict[int, dict] | None = None,
    item_by_qid: dict[int, dict | None] | None = None,
    db: Session | None = None,
) -> SubmissionOut:
    if meta_by_qid is None and db is not None:
        _, meta_by_qid, item_by_qid = collect_question_evidence_bundle(db, [sub])
    meta_map = meta_by_qid or {}
    item_map = item_by_qid or {}
    is_family = role in ("student", "parent")
    questions_out = []
    for q in sub.questions:
        has_crop = bool(q.evidence and q.evidence.box and sub.raw_images)
        fig_svg = None
        fig_cap = None
        if not has_crop:
            primary_code = next(
                (lnk.knowledge_node.code for lnk in q.knowledge_links if lnk.knowledge_node),
                None,
            )
            built = build_question_figure(primary_code, q.stem_latex, q.figure_desc)
            if built:
                fig_svg, fig_cap = built
        open_appeal = next((a for a in q.appeals if not a.resolved), None)
        fb = derive_question_feedback(
            sub,
            q,
            role=role,
            meta=meta_map.get(q.id),
            paper_item=item_map.get(q.id),
        )
        q_flags = audit_question_record(
            obtained_score=q.obtained_score,
            max_score=q.max_score,
            confidence=q.confidence,
            red_score=q.evidence.red_score if q.evidence else None,
            rubric_hits=fb["rubric"] if is_family else (q.evidence.hits if q.evidence else None),
            vlm_answer=q.student_answer_summary,
            has_open_appeal=bool(open_appeal),
            question_type=q.question_type,
        )
        if not is_family and (fb["grading_meta"] or {}).get("assessment") == "suspect":
            q_flags = list(q_flags) + [
                {
                    "code": (fb["grading_meta"] or {}).get("reason_code") or "grading_suspect",
                    "severity": "warning",
                    "message": (fb["grading_meta"] or {}).get("reason_detail") or "本题存在历史判分疑点，请教师复核",
                }
            ]
        questions_out.append(
            QuestionOut(
                id=q.id,
                order_index=q.order_index,
                question_no=q.question_no,
                question_type=q.question_type,
                stem_latex=q.stem_latex,
                figure_desc=q.figure_desc,
                student_answer_summary=q.student_answer_summary,
                max_score=q.max_score,
                obtained_score=q.obtained_score,
                is_correct=q.is_correct,
                error_type=fb["error_type"],
                ai_analysis=fb["ai_analysis"],
                confidence=q.confidence,
                teacher_verified=q.teacher_verified,
                rubric=fb["rubric"],
                crop=has_crop,
                page=q.evidence.page if q.evidence else None,
                box=q.evidence.box if q.evidence else None,
                figure_svg=fig_svg,
                figure_caption=fig_cap,
                appeal=open_appeal.reason if open_appeal else None,
                appeal_id=open_appeal.id if open_appeal else None,
                knowledge_node_ids=[lnk.knowledge_node_id for lnk in q.knowledge_links],
                knowledge_node_names=[lnk.knowledge_node.name for lnk in q.knowledge_links if lnk.knowledge_node],
                audit_flags=[] if is_family else q_flags,
                feedback_state=fb["feedback_state"],
                counts_for_mastery=fb["counts_for_mastery"],
                answer_state=fb["answer_state"],
                display_analysis=fb["display_analysis"],
                display_parts=fb["display_parts"],
                grading_meta=fb["grading_meta"],
            )
        )
    sub_audit = audit_submission_summary(
        [
            {
                "obtained_score": qo.obtained_score,
                "max_score": qo.max_score,
                "audit_flags": qo.audit_flags,
            }
            for qo in questions_out
        ],
        total_obtained=sub.total_obtained,
        total_max=sub.total_max,
    )
    earned, maximum = question_totals(sub)
    parsed_max = round(sum(q.max_score for q in sub.questions), 2) if sub.questions else 0.0
    exam_total_max = round(float(getattr(sub.exam, "total_score", 0.0) or maximum or parsed_max), 2)
    score_gap = round(maximum - parsed_max, 2) if sub.questions else 0.0
    has_score_gap = bool(sub.questions) and maximum > 0 and abs(maximum - parsed_max) > 0.01
    out_summary = sub.ai_summary
    if is_family and any(qo.feedback_state == "pending_key_review" for qo in questions_out):
        out_summary = "部分题目参考答案正在核对，你的作答已保存，核对完成前暂不计入错题与掌握度。"
    elif is_family and not out_summary and any(qo.feedback_state == "pending_review" for qo in questions_out):
        out_summary = "本卷正在等待老师复核，确认后会更新成绩与学情分析。"
    agent_job_id: int | None = None
    agent_job_status: str | None = None
    agent_job_error: str | None = None
    agent_target_name: str | None = None
    if not is_family and db is not None and (
        sub.status in ("pending_agent", "cancelled_agent")
        or (sub.parser_provider or "").startswith("agent:")
    ):
        from app.models.learning import AgentJob
        from app.services.agent_bridge import AGENT_NAMES

        latest_job = (
            db.query(AgentJob)
            .filter(
                AgentJob.tenant_id == sub.tenant_id,
                AgentJob.job_type == "grade_submission",
                AgentJob.resource_id == sub.id,
            )
            .order_by(AgentJob.id.desc())
            .first()
        )
        if latest_job is not None:
            agent_job_id = latest_job.id
            agent_job_status = latest_job.status
            agent_job_error = (latest_job.validation_error or "").strip() or None
            agent_target_name = AGENT_NAMES.get(latest_job.target_agent, latest_job.target_agent)
    return SubmissionOut(
        review_version=review_version(sub),
        can_withdraw=bool(sub.raw_images and sub.exam.source_mode == "free_photo"),
        id=sub.id,
        exam_id=sub.exam_id,
        exam_title=sub.exam.title,
        stage=sub.exam.stage,
        subject=sub.exam.subject,
        exam_date=sub.exam.exam_date,
        student_id=sub.student_id,
        student_name=sub.student.name,
        uploader_role=sub.uploader_role,
        status=sub.status,
        raw_images=sub.raw_images or [],
        total_obtained=earned,
        total_max=maximum,
        parsed_max=parsed_max,
        exam_total_max=exam_total_max,
        score_gap=score_gap,
        has_score_gap=has_score_gap,
        ai_summary=out_summary,
        parser_provider=sub.parser_provider,
        agent_job_id=agent_job_id,
        agent_job_status=agent_job_status,
        agent_job_error=agent_job_error,
        agent_target_name=agent_target_name,
        created_at=sub.created_at,
        questions=questions_out,
        audit_summary={} if is_family else sub_audit,
    )

def reserve_vision(db, tenant_id, pages):
    # Serialize the monthly counter in both SQLite and PostgreSQL.
    db.query(Tenant).filter_by(id=tenant_id).update({Tenant.name: Tenant.name})
    key = (tenant_id, date.today().strftime("%Y-%m"))
    row = db.get(Quota, key)
    if not row:
        row = Quota(tenant_id=tenant_id, month=key[1], calls=0, pages=0)
        db.add(row)
    limit = get_settings().VISION_MONTHLY_LIMIT
    if limit > 0 and row.calls >= limit:
        raise HTTPException(429, "本月视觉识别次数已用完")
    row.calls += 1
    row.pages += pages
    db.commit()

def _detect_magic_ext(data: bytes) -> str | None:
    if not data:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(b"%PDF-"):
        return ".pdf"
    return None


def validate_upload_content(ext: str, data: bytes) -> str:
    """Validate upload bytes against safe image/PDF magic bytes and return canonical extension.

    Real WeChat/QQ/phone exam images frequently save valid PNG/WEBP bytes under a '.jpg'
    filename (or vice versa). Accept valid image-to-image mismatches after verifying header
    magic bytes and Pillow decodability, while strictly rejecting empty, forged, or PDF-spoofed files.
    """
    norm_ext = (ext or "").lower()
    detected = _detect_magic_ext(data)
    if not detected:
        raise HTTPException(422, "文件为空或与扩展名不一致")
    image_exts = {".jpg", ".jpeg", ".png", ".webp"}
    if norm_ext == ".pdf":
        if detected != ".pdf":
            raise HTTPException(422, "文件为空或与扩展名不一致")
        return ".pdf"
    if norm_ext in image_exts and detected in image_exts:
        if detected != norm_ext and not (norm_ext == ".jpeg" and detected == ".jpg"):
            # Verify mismatched-extension image actually decodes cleanly via Pillow
            import io
            from PIL import Image

            try:
                with Image.open(io.BytesIO(data)) as im:
                    im.verify()
            except Exception:
                raise HTTPException(422, "文件为空或与扩展名不一致")
        return detected
    raise HTTPException(422, "文件为空或与扩展名不一致")


def _parse_or_error(**kwargs):
    # Preserve backwards-compatible monkeypatch hooks on the legacy routes facade.
    parser_fn = parse_exam_images
    try:
        from app.api import routes as _routes

        parser_fn = getattr(_routes, "parse_exam_images", parse_exam_images)
    except Exception:
        parser_fn = parse_exam_images
    try:
        return parser_fn(**kwargs)
    except Exception:
        raise HTTPException(502, "识别服务不可用，未写入试卷成绩")


def require_complete_scan(result, demo=False):
    failures = getattr(result, "failed_blocks", None)
    if failures:
        raise HTTPException(502, f"{'、'.join(failures[:6])}未能识别，整份成绩未写入，请核对后重试")
    provider = (result.parser_provider or "").strip().lower()
    if not provider or not result.questions or (not demo and provider.startswith(("demo", "seed-demo"))):
        raise HTTPException(502, "未获得有效识别结果，未写入成绩")
