"""Exam submission upload, detail, list and teacher review routes."""

from __future__ import annotations

import shutil
import uuid
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.common import lock_submission, _parse_or_error, _serialize_submission, question_totals, require_complete_scan, reserve_vision, validate_upload_content
from app.api.deps import allowed, assert_student_access, get_active_teacher_tenant, get_current_user, readable_submission
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    Tenant,
    User,
    utcnow,
)
from app.models.learning import AgentJob, Evidence, Event, Paper, Review, Share
from app.services.grading_evidence import (
    GRADING_RULE_VERSION,
    collect_question_assessments,
    collect_question_evidence_bundle,
    compose_multi_blank_review_summary,
    is_auto_generated_hit_evidence,
    strip_auto_diag_prefix,
)
from app.services.paper_scoring import find_corrupt_auto_item_reason
from app.schemas.schemas import (
    AddMissingQuestionRequest,
    SubmissionListItem,
    SubmissionOut,
    SubmissionReviewRequest,
    SubmissionTransition,
)
from app.services.agent_bridge import (
    describe_unmatched_vision_route,
    enqueue_agent_job,
    ensure_agent_route_claimable,
    has_active_agent_route,
    resolve_agent_for_job_type,
)
from app.services.ai_providers import resolve_provider_runtime
from app.services.audit import record_audit
from app.services.paper_scoring import inconsistent_rubric, reset_inconsistent_rubric
from app.services.diagnosis.engine import recompute_student_mastery
from app.services.parser.vision_parser import PageLimitError, preprocess_uploaded_files

router = APIRouter(prefix="/api/v1")


# ==================== Exam Upload, Parsing & Review ====================
@router.post("/submissions/upload", response_model=SubmissionOut)
def upload_and_parse_exam(
    student_id: int = Form(...),
    subject: Literal["math", "physics", "chemistry", "biology"] = Form(...),
    title: str = Form(...),
    exam_date_str: str | None = Form(default=None),
    total_score: float | None = Form(default=None, gt=0, le=10000),
    demo_mode: bool = Form(default=False),
    files: list[UploadFile] = File(default=[]),
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    declared_total = total_score
    total_score = total_score or 100.0
    student, role_used = assert_student_access(db, user, student_id, x_tenant_id, subject, write=True)
    tenant = db.query(Tenant).filter(Tenant.id == student.tenant_id).first()
    use_agent = (not demo_mode) and ensure_agent_route_claimable(
        db, tenant, job_type="grade_submission", subject=subject, student_id=student.id
    )
    _, _, resolved_api_key, _ = resolve_provider_runtime(
        base_url_override=tenant.vision_base_url if tenant else None,
        model_override=tenant.vision_model if tenant else None,
    )
    if demo_mode and (files or role_used == "student" or get_settings().APP_ENV != "development"):
        raise HTTPException(422, "演示模式仅限本地无图体验")
    if not demo_mode and not files:
        raise HTTPException(422, "请上传试卷并在服务端配置视觉识别，或明确选择演示模式")
    if not demo_mode and not use_agent and not resolved_api_key:
        mismatch_msg = describe_unmatched_vision_route(db, tenant, subject=subject, student_id=student.id)
        if mismatch_msg:
            raise HTTPException(422, mismatch_msg)
        raise HTTPException(422, "请上传试卷并在「账号与设置」接入 Agent 或配置视觉识别，或明确选择演示模式")
    if len(files) > 20 or sum(f.size or 0 for f in files) > 50 * 1024**2:
        raise HTTPException(413, "每次最多上传 20 个文件、共 50 MB")

    parsed_date = date.today()
    if exam_date_str:
        try:
            parsed_date = date.fromisoformat(exam_date_str)
        except ValueError:
            raise HTTPException(status_code=400, detail="考试日期格式应为 YYYY-MM-DD")

    settings = get_settings()
    batch_id = uuid.uuid4().hex[:12]
    batch_root = settings.upload_path / f"tenant_{student.tenant_id}" / batch_id
    raw_dir = batch_root / "raw"
    proc_dir = batch_root / "pages"
    saved_raw_paths: list[Path] = []
    processed_images: list[Path] = []
    max_total_bytes = 50 * 1024**2
    total_bytes = 0

    try:
        for idx, f in enumerate(files):
            if not f.filename:
                continue
            ext = Path(f.filename).suffix.lower() or ".jpg"
            if ext not in {".jpg", ".jpeg", ".png", ".webp", ".pdf"}:
                raise HTTPException(status_code=400, detail=f"不支持的文件格式：{ext}（仅支持 JPG/PNG/WEBP/PDF）")
            chunks: list[bytes] = []
            while True:
                chunk = f.file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_total_bytes:
                    raise HTTPException(413, "每次最多上传 20 个文件、共 50 MB")
                chunks.append(chunk)
            raw_bytes = b"".join(chunks)
            safe_ext = validate_upload_content(ext, raw_bytes)
            raw_dir.mkdir(parents=True, exist_ok=True)
            dst = raw_dir / f"upload_{idx + 1}{safe_ext}"
            dst.write_bytes(raw_bytes)
            saved_raw_paths.append(dst)

        if saved_raw_paths:
            try:
                processed_images = preprocess_uploaded_files(saved_raw_paths, proc_dir)
            except PageLimitError as exc:
                raise HTTPException(422, str(exc)) from exc
            except Exception:
                raise HTTPException(422, "试卷文件损坏或格式不符")
        if not demo_mode and not processed_images:
            raise HTTPException(422, "未找到可识别的页面")

        rel_image_urls = [f"/uploads/{p.relative_to(settings.upload_path).as_posix()}" for p in processed_images]

        # Fetch controlled curriculum nodes for student's stage + subject
        kg_nodes = (
            db.query(KnowledgeNode)
            .filter(KnowledgeNode.stage == student.stage, KnowledgeNode.subject == subject)
            .order_by(KnowledgeNode.code.asc())
            .all()
        )
        node_by_code = {n.code: n for n in kg_nodes}

        if use_agent and tenant is not None:
            pref_agent, pref_name = resolve_agent_for_job_type(tenant, "grade_submission")
            from app.services.image_tools import erase_handwriting_file

            for p in processed_images:
                try:
                    erase_handwriting_file(p, p.with_name(p.stem + "_clean.jpg"))
                except Exception:
                    pass
            exam = Exam(
                tenant_id=student.tenant_id,
                classroom_id=student.classroom_id,
                title=title.strip(),
                stage=student.stage,
                subject=subject,
                source_mode="free_photo",
                exam_date=parsed_date,
                total_score=total_score,
                created_by=user.id,
            )
            db.add(exam)
            db.flush()
            submission = ExamSubmission(
                tenant_id=student.tenant_id,
                exam_id=exam.id,
                student_id=student.id,
                uploaded_by=user.id,
                uploader_role=role_used,
                status="pending_agent",
                raw_images=rel_image_urls,
                total_obtained=0.0,
                total_max=total_score,
                ai_summary=f"已按全局设置自动派发给 {pref_name} 识图批改，完成后将进入待复核队列。",
                parser_provider=f"agent:{pref_agent}:pending",
            )
            db.add(submission)
            db.flush()
            enqueue_agent_job(
                db,
                tenant=tenant,
                created_by=user.id,
                subject=subject,
                job_type="grade_submission",
                resource_kind="submission",
                resource_id=submission.id,
                payload={
                    "submission_id": submission.id,
                    "exam_id": exam.id,
                    "exam_title": title.strip(),
                    "stage": student.stage,
                    "subject": subject,
                    "expected_total_score": total_score,
                    "raw_images": rel_image_urls,
                    "local_image_paths": [str(p) for p in processed_images],
                    "knowledge_nodes": [{"code": n.code, "name": n.name} for n in kg_nodes],
                },
                commit=False,
            )
            db.commit()
        else:
            if not demo_mode:
                reserve_vision(db, student.tenant_id, len(processed_images))
            parsed = _parse_or_error(
                image_paths=processed_images,
                stage=student.stage,
                subject=subject,
                knowledge_nodes=kg_nodes,
                exam_title=title.strip(),
                expected_total_score=total_score,
                base_url_override=tenant.vision_base_url if tenant else None,
                model_override=tenant.vision_model if tenant else None,
                force_demo=demo_mode,
            )
            require_complete_scan(parsed, demo_mode)
            full_score = parsed.total_max if demo_mode or declared_total is None else declared_total

            exam = Exam(
                tenant_id=student.tenant_id,
                classroom_id=student.classroom_id,
                title=title.strip(),
                stage=student.stage,
                subject=subject,
                source_mode="free_photo",
                exam_date=parsed_date,
                total_score=full_score,
                created_by=user.id,
            )
            db.add(exam)
            db.flush()

            submission = ExamSubmission(
                tenant_id=student.tenant_id,
                exam_id=exam.id,
                student_id=student.id,
                uploaded_by=user.id,
                uploader_role=role_used,
                status="review_needed",
                raw_images=rel_image_urls,
                total_obtained=sum(q.obtained_score for q in parsed.questions),
                total_max=full_score,
                ai_summary=parsed.summary,
                parser_provider=parsed.parser_provider,
            )
            db.add(submission)
            db.flush()

            for q in parsed.questions:
                qr = QuestionRecord(
                    submission_id=submission.id,
                    order_index=q.order_index,
                    question_no=q.question_no,
                    question_type=q.question_type,
                    stem_latex=q.stem_latex,
                    figure_desc=q.figure_desc,
                    student_answer_summary=q.student_answer_summary,
                    max_score=q.max_score,
                    obtained_score=q.obtained_score,
                    is_correct=q.is_correct,
                    error_type=q.error_type,
                    ai_analysis=q.ai_analysis,
                    confidence=q.confidence,
                    teacher_verified=False,
                )
                db.add(qr)
                db.flush()
                if q.rubric or q.box or q.red_score is not None:
                    db.add(Evidence(question_id=qr.id, hits=q.rubric, box=q.box, page=q.page, red_score=q.red_score))
                valid_link_nodes = [node_by_code[c] for c in dict.fromkeys(q.knowledge_codes) if c in node_by_code]
                link_weights = (
                    [1.0] if len(valid_link_nodes) == 1
                    else [0.7, 0.3] if len(valid_link_nodes) == 2
                    else [0.6] + [round(0.4 / max(1, len(valid_link_nodes) - 1), 3)] * (len(valid_link_nodes) - 1)
                )
                for node, lw in zip(valid_link_nodes, link_weights):
                    db.add(QuestionKnowledgeLink(question_record_id=qr.id, knowledge_node_id=node.id, weight=lw))

            db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(batch_root, ignore_errors=True)
        raise
    recompute_student_mastery(db, student, subject)

    loaded = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student),
            joinedload(ExamSubmission.questions)
            .joinedload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
        )
        .filter(ExamSubmission.id == submission.id)
        .first()
    )
    return _serialize_submission(loaded, role=role_used, db=db)


@router.get("/submissions", response_model=list[SubmissionListItem])
def list_submissions(
    subject: str | None = None,
    student_id: int | None = None,
    status_filter: str | None = None,
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(ExamSubmission)
        .join(Exam)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student).joinedload(Student.classroom),
            joinedload(ExamSubmission.questions),
        )
    )
    role = "teacher"
    if student_id is not None:
        st, role = assert_student_access(db, user, student_id, x_tenant_id, subject)
    if role == "teacher":
        tenant, mem = get_active_teacher_tenant(
            user, x_tenant_id or (st.tenant_id if student_id else None), db
        )
        own = and_(
            ExamSubmission.tenant_id == tenant.id,
            ExamSubmission.student_id.in_(
                select(Student.id).where(allowed(db, mem, Exam.subject)).correlate(Exam)
            ),
        )
        if student_id:
            shared = select(Share.source_id).where(
                Share.target_id == student_id,
                Share.subject == Exam.subject,
                Share.target_id.in_(select(Student.id).where(allowed(db, mem, Exam.subject)).correlate(Exam)),
            )
            q = q.filter(
                or_(and_(own, ExamSubmission.student_id == student_id), ExamSubmission.student_id.in_(shared))
            )
        else:
            q = q.filter(own)
    else:
        q = q.filter(ExamSubmission.student_id == student_id)

    if subject:
        q = q.filter(Exam.subject == subject)
    if status_filter:
        q = q.filter(ExamSubmission.status == status_filter)

    q = q.filter(ExamSubmission.status != "withdrawn")
    subs = q.order_by(Exam.exam_date.desc(), ExamSubmission.created_at.desc())
    subs = (subs if status_filter in ("review_needed", "pending_agent") else subs.limit(100)).all()
    _, meta_by_qid = collect_question_assessments(db, subs) if role == "teacher" else (set(), {})
    latest_jobs_by_sub: dict[int, tuple[int, str, str | None, str]] = {}
    if role == "teacher" and subs:
        from app.models.learning import AgentJob
        from app.services.agent_bridge import AGENT_NAMES

        agent_sub_ids = [
            s.id for s in subs if s.status in ("pending_agent", "cancelled_agent") or (s.parser_provider or "").startswith("agent:")
        ]
        if agent_sub_ids:
            for aj in (
                db.query(AgentJob)
                .filter(AgentJob.job_type == "grade_submission", AgentJob.resource_id.in_(agent_sub_ids))
                .order_by(AgentJob.id.desc())
                .all()
            ):
                if aj.resource_id is not None and aj.resource_id not in latest_jobs_by_sub:
                    latest_jobs_by_sub[aj.resource_id] = (
                        aj.id,
                        aj.status,
                        (aj.validation_error or "").strip() or None,
                        AGENT_NAMES.get(aj.target_agent, aj.target_agent),
                    )
    return [
        SubmissionListItem(
            id=s.id,
            exam_id=s.exam_id,
            exam_title=s.exam.title,
            stage=s.exam.stage,
            subject=s.exam.subject,
            exam_date=s.exam.exam_date,
            student_id=s.student_id,
            student_name=s.student.name,
            classroom_name=s.student.classroom.name if s.student.classroom else None,
            uploader_role=s.uploader_role,
            status=s.status,
            total_obtained=earned,
            total_max=maximum,
            parsed_max=parsed_max,
            has_score_gap=bool(s.questions) and maximum > 0 and abs(maximum - parsed_max) > 0.01,
            rubric_mismatch=role == "teacher" and bool(inconsistent_rubric(s)),
            suspect_question_count=sum(
                1
                for q_item in s.questions
                if (meta_by_qid.get(q_item.id) or {}).get("assessment") == "suspect"
            ) if role == "teacher" else 0,
            question_count=len(s.questions),
            low_confidence_count=sum(
                1 for q_item in s.questions if q_item.confidence < 0.8 and not q_item.teacher_verified
            ),
            agent_job_id=latest_jobs_by_sub[s.id][0] if s.id in latest_jobs_by_sub else None,
            agent_job_status=latest_jobs_by_sub[s.id][1] if s.id in latest_jobs_by_sub else None,
            agent_job_error=latest_jobs_by_sub[s.id][2] if s.id in latest_jobs_by_sub else None,
            agent_target_name=latest_jobs_by_sub[s.id][3] if s.id in latest_jobs_by_sub else None,
            created_at=s.created_at,
        )
        for s in subs
        for earned, maximum in [question_totals(s)]
        for parsed_max in [round(sum(q_item.max_score for q_item in s.questions), 2) if s.questions else 0.0]
    ]


@router.get("/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission_detail(
    submission_id: int,
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student),
            joinedload(ExamSubmission.questions)
            .joinedload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
        )
        .filter(ExamSubmission.id == submission_id)
        .first()
    )
    if not sub:
        raise HTTPException(status_code=404, detail="试卷记录不存在")
    _, role = readable_submission(db, user, sub, x_tenant_id)
    return _serialize_submission(sub, role=role, db=db)


@router.post("/submissions/{submission_id}/transition/{action}")
def transition_submission(
    submission_id: int,
    action: Literal["withdraw", "reopen", "repair-rubric"],
    payload: SubmissionTransition,
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.get(ExamSubmission, submission_id)
    if not sub or sub.status == "withdrawn":
        raise HTTPException(404, "答卷不存在或已撤回")
    student, role = assert_student_access(db, user, sub.student_id, x_tenant_id, sub.exam.subject, write=True)
    if role != "teacher" or student.tenant_id != sub.tenant_id:
        raise HTTPException(403, "仅任课教师可操作")
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(422, "请填写操作原因")
    before = sub.status
    lock_submission(db, sub, payload.expected_review_version)
    adjustments = []
    if action == "repair-rubric":
        adjustments = reset_inconsistent_rubric(sub)
    elif action == "withdraw":
        if sub.exam.source_mode != "free_photo" or not sub.raw_images:
            raise HTTPException(422, "只能撤回拍卷记录")
        # Retain the teacher's original for audit, revoke online access and outstanding work.
        sub.status = "withdrawn"
        for job in db.query(AgentJob).filter(
            AgentJob.tenant_id == sub.tenant_id, AgentJob.resource_kind == "submission",
            AgentJob.resource_id == sub.id, AgentJob.status.in_(("pending", "claimed")),
        ):
            job.status = "cancelled"
    else:
        if before != "confirmed":
            raise HTTPException(409, "只有已确认答卷可重开复核")
        sub.status = "review_needed"
        for q in sub.questions:
            q.teacher_verified = False
    record_audit(db, student.tenant_id, user.id, f"submission.{action}", "submission", sub.id,
                 {"reason": reason, "from": before, "to": sub.status, "rubrics": adjustments})
    db.flush()
    recompute_student_mastery(db, student, sub.exam.subject, commit=False)
    db.commit()
    return {"status": sub.status}


def _has_pending_rubric_marks(q: QuestionRecord) -> bool:
    return bool(
        q.evidence
        and any(
            isinstance(h, dict) and h.get("status") == "pending"
            for h in (q.evidence.hits or [])
        )
    )


def _question_ready_for_confirmation(
    sub: ExamSubmission,
    q: QuestionRecord,
    confirm_scope: set[int] | None,
    *,
    meta: dict | None = None,
) -> bool:
    """Ensure no unresolved appeal, suspect grading item, pending rubric step, unverified draft edit, or 待阅卷 enters official mastery."""
    if any(not a.resolved for a in q.appeals):
        return False
    if _has_pending_rubric_marks(q):
        return False
    if meta and meta.get("assessment") == "suspect":
        return False
    if q.teacher_verified:
        return True
    if q.error_type == "待阅卷":
        return False
    return bool(
        not (sub.parser_provider or "").startswith(("vlm:", "vlm-two-stage:"))
        and (confirm_scope is None or sub.parser_provider in ("rubric", "OMR", "local"))
        and float(q.confidence or 0.0) >= 0.8
    )


@router.put("/submissions/{submission_id}/review", response_model=SubmissionOut)
def review_submission(
    submission_id: int,
    payload: SubmissionReviewRequest,
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student),
            joinedload(ExamSubmission.questions).joinedload(QuestionRecord.knowledge_links),
        )
        .filter(ExamSubmission.id == submission_id)
        .first()
    )
    if not sub:
        raise HTTPException(status_code=404, detail="试卷记录不存在")

    student, role = assert_student_access(db, user, sub.student_id, x_tenant_id, sub.exam.subject, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅任课老师可复核分数")
    if sub.status == "confirmed":
        raise HTTPException(409, "已确认答卷为只读，请先明确重开复核")
    if sub.status != "review_needed":
        raise HTTPException(409, "等待所选 Agent 完成识图批改后才可复核确认")
    q_map = {q.id: q for q in sub.questions}

    ids = {q.id for q in payload.questions}
    if not ids or len(ids) != len(payload.questions) or not ids <= q_map.keys():
        raise HTTPException(422, "题号无效或重复")
    confirm_scope = set(payload.confirm_question_ids) if payload.confirm_question_ids is not None else None
    if confirm_scope is not None and (not confirm_scope or not confirm_scope <= ids):
        raise HTTPException(422, "请指定本次提交中的有效题号")
    valid_nodes = {
        i for (i,) in db.query(KnowledgeNode.id).filter_by(subject=sub.exam.subject, stage=sub.exam.stage)
    }
    if payload.confirm_total_max_adjustment and not payload.confirm:
        raise HTTPException(422, "暂存不能更改原卷满分")
    if any(not set(item.knowledge_node_ids) <= valid_nodes for item in payload.questions):
        raise HTTPException(422, "知识点不属于该学科或学段")
    lock_submission(db, sub, payload.expected_review_version)
    if payload.confirm and inconsistent_rubric(sub):
        raise HTTPException(409, "原采分点与满分不符，请先重新分配采分点后复核")
    _, meta_by_qid, item_by_qid = collect_question_evidence_bundle(db, [sub])
    status_before = sub.status
    confirmed_ids: list[int] = []
    for item in payload.questions:
        qr = q_map[item.id]
        verified_for_q = bool(payload.confirm and (confirm_scope is None or qr.id in confirm_scope))
        prev_obtained = float(qr.obtained_score)
        prev_max = float(qr.max_score)
        prev_is_correct = bool(qr.is_correct)
        prev_error_type = qr.error_type
        prev_analysis = qr.ai_analysis
        prev_nodes = [lk.knowledge_node_id for lk in sorted(qr.knowledge_links, key=lambda l: l.id)]
        prev_hits = [
            (h.get("status"), h.get("score"), h.get("evidence", ""))
            for h in ((qr.evidence.hits or []) if qr.evidence else [])
            if isinstance(h, dict)
        ]

        q_meta = dict(meta_by_qid.get(qr.id) or {})
        matched_item = item_by_qid.get(qr.id)
        is_corrupt_key = bool(isinstance(matched_item, dict) and find_corrupt_auto_item_reason(matched_item) is not None)
        is_manual_rubric = bool(
            sub.parser_provider == "rubric"
            and qr.evidence
            and qr.evidence.hits
            and (matched_item is None or matched_item.get("kind") == "manual")
        )
        # Authoritative per-step / per-blank weights (recovering from Paper.items when legacy corrupt item lacked hits)
        auth_steps: list[dict] = []
        if qr.evidence and qr.evidence.hits:
            auth_steps = [dict(h) for h in qr.evidence.hits if isinstance(h, dict)]
        elif isinstance(matched_item, dict) and matched_item.get("sub_questions"):
            sub_qs = [sq for sq in (matched_item.get("sub_questions") or []) if isinstance(sq, dict)]
            if sub_qs and abs(sum(float(sq.get("points") or 0) for sq in sub_qs) - float(qr.max_score)) <= 0.01:
                auth_steps = [
                    {
                        "name": str(sq.get("label") or f"第 {idx_s} 空").strip(),
                        "prompt": str(sq.get("prompt") or "").strip(),
                        "points": sq.get("points", 0),
                        "status": "pending",
                        "score": 0.0,
                        "evidence": "",
                    }
                    for idx_s, sq in enumerate(sub_qs, 1)
                ]

        # Track explicit teacher intent BEFORE any missing-evidence fallback synthesis so untouched
        # placeholder zeros on suspect/pending_key_review items can never masquerade as teacher edits.
        score_changed = abs(float(item.obtained_score) - prev_obtained) > 1e-6
        explicit_note: str | None = None
        if item.teacher_note is not None:
            explicit_note = item.teacher_note.strip()
        elif item.ai_analysis is not None and item.ai_analysis.strip() != (prev_analysis or "").strip():
            explicit_note = item.ai_analysis.strip()

        user_submitted_marks = False
        user_marks_changed = False
        pending_fallback_sync: list[dict] | None = None

        if is_manual_rubric:
            if abs(sum(float(h.get("points", 0)) for h in auth_steps) - float(qr.max_score)) > 0.01:
                db.rollback()
                raise HTTPException(409, f"第 {qr.question_no} 题原采分点合计与满分不同，请先核对原卷，本次没有改写成绩")
            if not item.marks or len(auth_steps) != len(item.marks):
                db.rollback()
                raise HTTPException(422, f"第 {qr.question_no} 题请逐项评定采分点")
            judged = []
            for step, mark in zip(auth_steps, item.marks):
                if mark.status == "pending" and verified_for_q:
                    db.rollback()
                    raise HTTPException(422, f"第 {qr.question_no} 题确认前请评定全部采分点")
                score = round(float(step["points"]) * {"hit": 1.0, "partial": 0.5, "miss": 0.0, "pending": 0.0}[mark.status], 2)
                ev_txt = mark.evidence
                prev_ev = str(step.get("evidence") or "")
                prev_st = str(step.get("status") or "")
                ev_src = step.get("evidence_source")
                if mark.status != prev_st and ev_txt == prev_ev and is_auto_generated_hit_evidence(step, prev_ev):
                    ev_txt = ""
                    ev_src = "teacher"
                elif ev_txt != prev_ev:
                    ev_src = "teacher"
                judged.append(dict(step, status=mark.status, score=score, evidence=ev_txt, evidence_source=ev_src or "teacher"))
            marks_sum = round(sum(h["score"] for h in judged), 2)
            qr.evidence.hits = judged
            item.obtained_score = marks_sum
            score_changed = abs(float(item.obtained_score) - prev_obtained) > 1e-6
            user_submitted_marks = True
            judged_tuples = [(h.get("status"), h.get("score"), h.get("evidence", "")) for h in judged]
            user_marks_changed = judged_tuples != prev_hits
            if item.error_type in (None, "待阅卷"):
                item.error_type = "未完整命中采分点"
        elif item.marks is not None:
            if not auth_steps:
                db.rollback()
                raise HTTPException(422, f"第 {qr.question_no} 题没有逐空/采分点结构，不能提交逐项标记")
            if len(auth_steps) != len(item.marks):
                db.rollback()
                raise HTTPException(
                    422,
                    f"第 {qr.question_no} 题逐空/采分点数量不匹配（应为 {len(auth_steps)} 项，收到 {len(item.marks)} 项）",
                )
            judged = []
            for step, mark in zip(auth_steps, item.marks):
                if mark.status == "pending" and verified_for_q:
                    db.rollback()
                    raise HTTPException(422, f"第 {qr.question_no} 题确认前请评定全部子空/采分点")
                score = round(float(step.get("points", 0)) * {"hit": 1.0, "partial": 0.5, "miss": 0.0, "pending": 0.0}[mark.status], 2)
                ev_txt = mark.evidence
                prev_ev = str(step.get("evidence") or "")
                prev_st = str(step.get("status") or "")
                ev_src = step.get("evidence_source")
                # Scrub stale auto-generated per-blank diagnostic text whenever the teacher changes a blank's
                # verdict (or marks a blank as hit while carrying old auto miss text).
                if (
                    (mark.status != prev_st or mark.status == "hit")
                    and ev_txt == prev_ev
                    and is_auto_generated_hit_evidence(step, prev_ev)
                ):
                    ev_txt = ""
                    ev_src = "teacher"
                elif ev_txt != prev_ev:
                    ev_src = "teacher"
                judged.append(dict(step, status=mark.status, score=score, evidence=ev_txt, evidence_source=ev_src or "teacher"))
            marks_sum = round(sum(h["score"] for h in judged), 2)
            if abs(round(float(item.obtained_score), 2) - marks_sum) > 0.01:
                db.rollback()
                raise HTTPException(
                    422,
                    f"第 {qr.question_no} 题总分（{item.obtained_score:g} 分）与各空/采分点合计（{marks_sum:g} 分）不一致",
                )
            if qr.evidence is None:
                qr.evidence = Evidence(question_id=qr.id, page=1, hits=judged)
                db.add(qr.evidence)
            else:
                qr.evidence.hits = judged
            item.obtained_score = marks_sum
            score_changed = abs(float(item.obtained_score) - prev_obtained) > 1e-6
            user_submitted_marks = True
            judged_tuples = [(h.get("status"), h.get("score"), h.get("evidence", "")) for h in judged]
            user_marks_changed = judged_tuples != prev_hits
        elif auth_steps and len(auth_steps) >= 2:
            # Multi-blank objective question without per-blank marks:
            # validate consistency first and defer fallback hit synthesis until AFTER the suspect gate passes!
            target_s = round(float(item.obtained_score), 2)
            max_s = round(float(qr.max_score), 2)
            if abs(target_s - max_s) <= 0.01:
                pending_fallback_sync = [
                    dict(h, status="hit", score=round(float(h.get("points", 0)), 2), evidence="", evidence_source="teacher")
                    for h in auth_steps
                ]
            elif abs(target_s) <= 0.01:
                pending_fallback_sync = [
                    dict(h, status="miss", score=0.0, evidence="", evidence_source="teacher")
                    for h in auth_steps
                ]
            else:
                existing_hits_ok = bool(
                    qr.evidence
                    and qr.evidence.hits
                    and not any(isinstance(h, dict) and h.get("status") == "pending" for h in qr.evidence.hits)
                    and abs(sum(float(h.get("score") or 0.0) for h in qr.evidence.hits if isinstance(h, dict)) - target_s) <= 0.01
                )
                if not existing_hits_ok:
                    db.rollback()
                    raise HTTPException(
                        422,
                        f"第 {qr.question_no} 题为多空题，改为部分得分（{target_s:g}/{max_s:g} 分）时请逐空指定各空对错",
                    )
        elif qr.evidence and qr.evidence.hits and verified_for_q and any(
            isinstance(h, dict) and h.get("status") == "pending" for h in qr.evidence.hits
        ):
            resolved_status = "hit" if abs(float(item.obtained_score) - float(item.max_score)) <= 0.01 else "miss"
            pending_fallback_sync = [
                (
                    dict(
                        h,
                        status=resolved_status,
                        score=h.get("points", 0) if resolved_status == "hit" else 0,
                        evidence="",
                        evidence_source="teacher",
                    )
                    if isinstance(h, dict) and h.get("status") == "pending"
                    else h
                )
                for h in qr.evidence.hits
            ]

        if sub.parser_provider in ("local", "rubric", "OMR") and item.max_score != qr.max_score:
            db.rollback()
            raise HTTPException(422, "派发后不允许单独调整题目满分")
        if not 0 <= item.obtained_score <= item.max_score <= 10000 or item.max_score <= 0:
            db.rollback()
            raise HTTPException(422, "分值超出范围")
        db.add(
            Event(
                actor=user.id,
                kind="review",
                data={"question": qr.id, "before": prev_obtained, "after": item.obtained_score},
            )
        )
        if verified_for_q:
            for appeal in qr.appeals:
                if appeal.resolved:
                    continue
                if item.appeal_id != appeal.id or not payload.expected_review_version:
                    db.rollback()
                    raise HTTPException(409, "存在尚未核对的学生申诉，请刷新后重新确认")
                appeal.resolved = True
        ordered_nids = list(dict.fromkeys(item.knowledge_node_ids))
        next_is_correct = abs(float(item.obtained_score) - float(item.max_score)) <= 1e-2
        next_error_type = None if next_is_correct else (
            None if item.error_type == "待阅卷" and verified_for_q else item.error_type
        )
        if not next_is_correct and verified_for_q and next_error_type is None and (prev_error_type == "待阅卷" or prev_is_correct):
            next_error_type = "教师复核扣分"

        # Explicit teacher-intent flags BEFORE applying any deferred fallback hit synthesis
        has_explicit_marks_decision = bool(
            user_submitted_marks
            and item.marks
            and all(m.status != "pending" for m in item.marks)
            and (user_marks_changed or not prev_hits or any(st == "pending" for st, _, _ in prev_hits))
        )
        hits_changed = user_marks_changed

        # Suspect / historical review resolution gate (evaluated STRICTLY on explicit teacher actions!)
        was_suspect = q_meta.get("assessment") == "suspect"
        stored_prev_meta = qr.grading_meta if isinstance(qr.grading_meta, dict) else {}
        draft_already_modified = bool(stored_prev_meta.get("draft_modified"))

        if was_suspect:
            updated_meta = dict(q_meta)
            updated_meta.setdefault("original_score", prev_obtained)
            if prev_analysis and "original_analysis" not in updated_meta:
                updated_meta["original_analysis"] = prev_analysis
            if verified_for_q:
                res_action = item.resolution_action
                res_reason = (item.resolution_reason or "").strip()
                # Writing a teacher note / explanation alone is NEVER a grading decision for a suspect/pending item!
                did_correct = bool(
                    score_changed
                    or has_explicit_marks_decision
                    or draft_already_modified
                    or (res_action == "corrected" and bool(res_reason))
                )
                if res_action == "confirmed_original" and not res_reason:
                    db.rollback()
                    raise HTTPException(422, f"第 {qr.question_no} 题保留原判时请填写核对理由")
                if not did_correct and res_action != "confirmed_original":
                    db.rollback()
                    raise HTTPException(
                        422,
                        f"第 {qr.question_no} 题存在历史判分待核疑点，请修改得分/逐空结果，或明确选择保留原判并填写核对理由（仅填写教师讲解不会自动确认零分）",
                    )
                # Gate passed: now safely apply any deferred fallback hit synthesis
                if pending_fallback_sync is not None:
                    if qr.evidence is None:
                        qr.evidence = Evidence(question_id=qr.id, page=1, hits=pending_fallback_sync)
                        db.add(qr.evidence)
                    else:
                        qr.evidence.hits = pending_fallback_sync
                updated_meta["rule_version"] = GRADING_RULE_VERSION
                updated_meta["assessment"] = "resolved"
                updated_meta["resolution_action"] = (
                    "confirmed_original"
                    if (res_action == "confirmed_original" and not score_changed and not has_explicit_marks_decision)
                    else "corrected"
                )
                if res_reason:
                    updated_meta["resolution_reason"] = res_reason
                updated_meta["resolved_by"] = user.id
                updated_meta["resolved_at"] = utcnow().isoformat()
                updated_meta.pop("draft_modified", None)
                updated_meta["answer_state"] = "withheld" if is_corrupt_key else ("corrected" if did_correct else "usable")
                final_hits = list(qr.evidence.hits or []) if (qr.evidence and qr.evidence.hits) else []
                if explicit_note:
                    eff_fb = explicit_note
                elif updated_meta["resolution_action"] == "confirmed_original":
                    eff_fb = f"教师已核对确认原判（{res_reason}）。" if res_reason else "教师已核对确认原判。"
                elif final_hits and len(final_hits) >= 2:
                    eff_fb = compose_multi_blank_review_summary(
                        final_hits,
                        reference_tail=prev_analysis,
                        is_corrupt_key=is_corrupt_key,
                    )
                elif next_is_correct:
                    eff_fb = "教师已核对并更正为满分。"
                else:
                    eff_fb = (
                        f"教师已核对并更正得分为 {item.obtained_score:g}/{item.max_score:g} 分（{res_reason}）。"
                        if res_reason
                        else f"教师已核对并更正得分为 {item.obtained_score:g}/{item.max_score:g} 分。"
                    )
                updated_meta["effective_feedback"] = eff_fb
                qr.grading_meta = updated_meta
                meta_by_qid[qr.id] = updated_meta
                qr.ai_analysis = eff_fb
            else:
                # Draft save NEVER auto-resolves a suspect question and NEVER fabricates miss hits when untouched!
                # Writing only a teacher note in draft does NOT mark the score as modified (prevents note->draft->confirm zeroing).
                if score_changed or has_explicit_marks_decision:
                    if pending_fallback_sync is not None:
                        if qr.evidence is None:
                            qr.evidence = Evidence(question_id=qr.id, page=1, hits=pending_fallback_sync)
                            db.add(qr.evidence)
                        else:
                            qr.evidence.hits = pending_fallback_sync
                    updated_meta["draft_modified"] = True
                if explicit_note:
                    updated_meta["effective_feedback"] = explicit_note
                    qr.ai_analysis = explicit_note
                qr.grading_meta = updated_meta
                meta_by_qid[qr.id] = updated_meta
        else:
            if pending_fallback_sync is not None and (score_changed or verified_for_q):
                if qr.evidence is None:
                    qr.evidence = Evidence(question_id=qr.id, page=1, hits=pending_fallback_sync)
                    db.add(qr.evidence)
                else:
                    qr.evidence.hits = pending_fallback_sync
                hits_changed = True
            if score_changed or hits_changed or (explicit_note is not None):
                updated_meta = dict(q_meta)
                updated_meta.setdefault("original_score", prev_obtained)
                if prev_analysis and "original_analysis" not in updated_meta:
                    updated_meta["original_analysis"] = prev_analysis
                updated_meta["rule_version"] = GRADING_RULE_VERSION
                updated_meta["assessment"] = "resolved" if verified_for_q else updated_meta.get("assessment", "normal")
                updated_meta["answer_state"] = "withheld" if is_corrupt_key else "corrected"
                final_hits = list(qr.evidence.hits or []) if (qr.evidence and qr.evidence.hits) else []
                if explicit_note is not None and explicit_note != "":
                    updated_meta["effective_feedback"] = explicit_note
                    qr.ai_analysis = explicit_note
                elif score_changed or hits_changed:
                    if final_hits and len(final_hits) >= 2:
                        eff_fb = compose_multi_blank_review_summary(
                            final_hits,
                            reference_tail=prev_analysis,
                            is_corrupt_key=is_corrupt_key,
                        )
                        updated_meta["effective_feedback"] = eff_fb
                        qr.ai_analysis = eff_fb
                    elif is_corrupt_key:
                        eff_fb = (
                            "教师已核对并更正为满分。"
                            if next_is_correct
                            else f"教师已核对并更正得分为 {item.obtained_score:g}/{item.max_score:g} 分。"
                        )
                        updated_meta["effective_feedback"] = eff_fb
                        qr.ai_analysis = eff_fb
                    elif next_is_correct and not prev_is_correct:
                        cleaned = strip_auto_diag_prefix(prev_analysis)
                        updated_meta["effective_feedback"] = cleaned or "教师已核对并更正为满分。"
                        qr.ai_analysis = updated_meta["effective_feedback"]
                    elif not next_is_correct:
                        cleaned = strip_auto_diag_prefix(prev_analysis)
                        eff_fb = f"【教师复核结果】本题得分 {item.obtained_score:g}/{item.max_score:g} 分" + (
                            f"　{cleaned}" if cleaned else ""
                        )
                        updated_meta["effective_feedback"] = eff_fb
                        qr.ai_analysis = eff_fb
                qr.grading_meta = updated_meta
                meta_by_qid[qr.id] = updated_meta

        substantive_changed = (
            score_changed
            or abs(float(item.max_score) - prev_max) > 1e-6
            or next_error_type != prev_error_type
            or ordered_nids != prev_nodes
            or hits_changed
            or (explicit_note is not None and explicit_note != "")
        )

        qr.obtained_score = round(float(item.obtained_score), 2)
        qr.max_score = round(float(item.max_score), 2)
        qr.is_correct = next_is_correct
        qr.error_type = next_error_type
        if verified_for_q:
            qr.teacher_verified = True
            confirmed_ids.append(qr.id)
        elif substantive_changed or _has_pending_rubric_marks(qr):
            # Substantive draft edit (or reverting a rubric step to pending) invalidates prior confirmation
            # until the teacher explicitly confirms this question again. Unchanged questions keep their verified flag.
            qr.teacher_verified = False
            if float(qr.confidence or 0.0) >= 0.8:
                qr.confidence = 0.5

        # Replace knowledge links (preserving ordered primary/secondary weights)
        db.query(QuestionKnowledgeLink).filter(QuestionKnowledgeLink.question_record_id == qr.id).delete()
        rev_weights = (
            [1.0] if len(ordered_nids) == 1
            else [0.7, 0.3] if len(ordered_nids) == 2
            else [0.6] + [round(0.4 / max(1, len(ordered_nids) - 1), 3)] * (len(ordered_nids) - 1)
        )
        for nid, lw in zip(ordered_nids, rev_weights):
            db.add(QuestionKnowledgeLink(question_record_id=qr.id, knowledge_node_id=nid, weight=lw))

    parsed_max = round(sum(q.max_score for q in sub.questions), 2)
    expected_full = round(float(sub.total_max or sub.exam.total_score or parsed_max), 2)
    has_gap = bool(sub.questions) and expected_full > 0 and abs(parsed_max - expected_full) > 0.01

    sub.total_obtained = round(sum(q.obtained_score for q in sub.questions), 2)

    if payload.confirm_total_max_adjustment:
        target_max = round(
            float(payload.adjusted_total_max if payload.adjusted_total_max is not None else parsed_max),
            2,
        )
        if abs(target_max - parsed_max) > 0.01:
            db.rollback()
            raise HTTPException(
                422,
                f"调整后的原卷满分（{target_max} 分）必须与当前已识别题目满分合计（{parsed_max} 分）一致",
            )
        prev_total_max = expected_full
        sub.total_max = target_max
        has_gap = False
        record_audit(
            db,
            student.tenant_id,
            user.id,
            "submission.total_max_adjusted",
            "submission",
            sub.id,
            {
                "total_max_before": prev_total_max,
                "total_max_after": target_max,
                "exam_total_score": float(sub.exam.total_score or 0.0),
                "parsed_max": parsed_max,
                "reason": (payload.adjustment_reason or "").strip(),
            },
        )
    elif has_gap:
        # Preserve original declared full score — NEVER silently shrink 100 pts to 5 pts!
        sub.total_max = expected_full
        all_would_verify = all(
            _question_ready_for_confirmation(sub, q, confirm_scope, meta=meta_by_qid.get(q.id))
            for q in sub.questions
        )
        if payload.confirm and (confirm_scope is None or all_would_verify):
            db.rollback()
            gap_val = round(expected_full - parsed_max, 2)
            raise HTTPException(
                409,
                f"当前已识别题目满分合计 {parsed_max} 分，与原卷满分 {expected_full} 分相差 {gap_val} 分；"
                "请先补齐漏识别题目，或显式勾选「确认调整原卷满分」后再确认入库",
            )
        if sub.status != "confirmed":
            sub.status = "review_needed"
    else:
        sub.total_max = parsed_max

    if (
        payload.confirm
        and not has_gap
        and all(_question_ready_for_confirmation(sub, q, confirm_scope, meta=meta_by_qid.get(q.id)) for q in sub.questions)
    ):
        sub.status = "confirmed"
        corrected_qids = [q.id for q in sub.questions if q.is_correct]
        if corrected_qids:
            db.query(Review).filter(Review.question_id.in_(corrected_qids)).delete(synchronize_session=False)
        # Clear stale pre-review warning summary once fully confirmed by teacher
        if sub.ai_summary and any(
            kw in sub.ai_summary for kw in ("待复核队列", "历史参考答案异常", "未经教师核准", "已被教师修订")
        ):
            sub.ai_summary = None

    if payload.confirm:
        record_audit(
            db,
            student.tenant_id,
            user.id,
            "submission.review_confirm",
            "submission",
            sub.id,
            {
                "status_before": status_before,
                "status_after": sub.status,
                "submission_confirmed": sub.status == "confirmed",
                "confirmed_question_ids": sorted(confirmed_ids),
                "submitted_question_ids": sorted(ids),
                "total_question_count": len(sub.questions),
                "verified_question_count": sum(1 for q in sub.questions if q.teacher_verified),
                "total_obtained": sub.total_obtained,
                "total_max": sub.total_max,
                "parsed_max": parsed_max,
                "has_score_gap": has_gap,
            },
        )
    db.flush()
    db.expire(sub, ["questions"])
    for record in q_map.values():
        db.expire(record, ["knowledge_links"])
    recompute_student_mastery(db, student, sub.exam.subject, commit=False)
    db.commit()

    reloaded = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student),
            joinedload(ExamSubmission.questions)
            .joinedload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
        )
        .filter(ExamSubmission.id == sub.id)
        .first()
    )
    return _serialize_submission(reloaded, role="teacher", db=db)


@router.post("/submissions/{submission_id}/questions", response_model=SubmissionOut)
def add_missing_question(
    submission_id: int,
    payload: AddMissingQuestionRequest,
    x_tenant_id: int | None = Header(default=None, alias="X-Tenant-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allow teachers to manually supplement missed questions during review so partial scans can reach full score."""
    sub = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student),
            joinedload(ExamSubmission.questions).joinedload(QuestionRecord.knowledge_links),
        )
        .filter(ExamSubmission.id == submission_id)
        .first()
    )
    if not sub:
        raise HTTPException(status_code=404, detail="试卷记录不存在")
    student, role = assert_student_access(db, user, sub.student_id, x_tenant_id, sub.exam.subject, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅任课老师可补充漏识别题目")
    if sub.status != "review_needed":
        raise HTTPException(409, "只有待复核的答卷可补题，请先核对当前状态")
    lock_submission(db, sub, payload.expected_review_version)
    if sub.parser_provider in ("local", "rubric", "OMR"):
        raise HTTPException(422, "在线派发试卷不支持手动增题")
    if payload.obtained_score > payload.max_score:
        raise HTTPException(422, "得分不能超过该题满分")
    qno = payload.question_no.strip()
    if any((q.question_no or "").strip() == qno for q in sub.questions):
        raise HTTPException(409, f"题号 {qno} 已存在，请使用不重复的题号")

    valid_nodes = {
        i for (i,) in db.query(KnowledgeNode.id).filter_by(subject=sub.exam.subject, stage=sub.exam.stage)
    }
    ordered_nids = list(dict.fromkeys(payload.knowledge_node_ids))
    if not set(ordered_nids) <= valid_nodes:
        raise HTTPException(422, "知识点不属于该学科或学段")

    next_order = max((q.order_index for q in sub.questions), default=0) + 1
    is_correct = payload.obtained_score >= payload.max_score - 1e-6
    qr = QuestionRecord(
        submission_id=sub.id,
        order_index=next_order,
        question_no=qno,
        question_type=payload.question_type.strip() or "calculation",
        stem_latex=payload.stem_latex.strip(),
        student_answer_summary=payload.student_answer_summary.strip() or "见原卷",
        max_score=round(float(payload.max_score), 2),
        obtained_score=round(float(payload.obtained_score), 2),
        is_correct=is_correct,
        error_type=None if is_correct else (payload.error_type or None),
        ai_analysis=(payload.ai_analysis or "").strip() or None,
        confidence=1.0,
        teacher_verified=True,
    )
    rev_weights = (
        [1.0] if len(ordered_nids) == 1
        else [0.7, 0.3] if len(ordered_nids) == 2
        else [0.6] + [round(0.4 / max(1, len(ordered_nids) - 1), 3)] * (len(ordered_nids) - 1)
    )
    for nid, lw in zip(ordered_nids, rev_weights):
        qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=nid, weight=lw))
    db.add(qr)
    db.flush()

    sub.total_obtained = round(sum(q.obtained_score for q in sub.questions) + qr.obtained_score, 2)
    parsed_after = round(sum(q.max_score for q in sub.questions) + qr.max_score, 2)
    if sub.total_max <= 0:
        sub.total_max = parsed_after
    record_audit(
        db,
        student.tenant_id,
        user.id,
        "submission.question_supplement",
        "submission",
        sub.id,
        {
            "question_no": qno,
            "max_score": qr.max_score,
            "obtained_score": qr.obtained_score,
            "parsed_max_after": parsed_after,
            "total_max": sub.total_max,
        },
    )
    db.commit()
    db.expire(sub, ["questions"])
    reloaded = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student),
            joinedload(ExamSubmission.questions)
            .joinedload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
        )
        .filter(ExamSubmission.id == sub.id)
        .first()
    )
    return _serialize_submission(reloaded, role="teacher", db=db)
