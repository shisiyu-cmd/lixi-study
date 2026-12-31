"""Grading & upload streaming endpoints: handwriting cleanup, crop, figure detection, batch/SSE upload, step photo grading."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.common import _parse_or_error, require_complete_scan, reserve_vision, validate_upload_content
from app.api.deps import (
    allowed,
    assert_student_access,
    get_active_teacher_tenant,
    get_current_user,
    readable_submission,
)
from app.api.learning import tenant_header
from app.api.workspace import claim_batch, record_batch_result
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
    TenantMembership,
)
from app.models.learning import (
    AgentJob,
    Evidence,
    FreeExamMasterCache,
    Paper,
)
from app.schemas.schemas import SubjectType
from app.services.agent_bridge import (
    build_agent_prompt_for_job,
    enqueue_agent_job,
    ensure_agent_route_claimable,
    has_active_agent_route,
    resolve_agent_for_job_type,
    serialize_job,
    serialize_step_check_job_for_family,
)
from app.services.ai_providers import resolve_provider_runtime
from app.services.diagnosis.engine import recompute_student_mastery
from app.services.image_tools import erase_handwriting_file
from app.services.layout import detect_figure_regions_file
from app.services.parser.vision_parser import (
    PageLimitError,
    parse_exam_images,
    preprocess_uploaded_files,
)

router = APIRouter(prefix="/api/v1")

_ALLOWED_UPLOAD_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
_MAX_SINGLE_FILE_BYTES = 25 * 1024 * 1024
_MAX_STREAM_TOTAL_BYTES = 50 * 1024 * 1024
_MAX_BATCH_TOTAL_BYTES = 120 * 1024 * 1024
_MAX_STREAM_FILES = 20


def _check_ext(filename: str | None) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTS:
        raise HTTPException(422, "仅支持 JPG、PNG、WebP 或 PDF 文件")
    return ext


def _store_submission(db, sub, parsed, node_code_to_id, task_id=None):
    sub.total_obtained = round(sum(q.obtained_score for q in parsed.questions), 2)
    # The caller supplies the declared full score, including for cached batch results.
    if not sub.total_max:
        sub.total_max = parsed.total_max
    db.add(sub)
    db.flush()
    for q in parsed.questions:
        qr = QuestionRecord(
            submission_id=sub.id,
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
            db.add(Evidence(question_id=qr.id, hits=q.rubric, page=q.page, box=q.box, red_score=q.red_score))
        valid_nids = [node_code_to_id[c] for c in dict.fromkeys(q.knowledge_codes) if c in node_code_to_id]
        link_weights = (
            [1.0] if len(valid_nids) == 1
            else [0.7, 0.3] if len(valid_nids) == 2
            else [0.6] + [round(0.4 / max(1, len(valid_nids) - 1), 3)] * (len(valid_nids) - 1)
        )
        for node_id, lw in zip(valid_nids, link_weights):
            db.add(QuestionKnowledgeLink(question_record_id=qr.id, knowledge_node_id=node_id, weight=lw))
    db.flush()
    recompute_student_mastery(db, sub.student, sub.exam.subject, commit=False)
    if task_id:
        record_batch_result(db, task_id, sub.student_id, submission_id=sub.id)
    db.commit()


def _validate_content(ext, data) -> str:
    return validate_upload_content(ext, data)


@router.get("/submissions/{submission_id}/pages/{page}/clean")
def get_clean_page(
    submission_id: int,
    page: int,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """Return handwriting/red-pen-suppressed clean copy of an uploaded exam page for mistake retries."""
    sub = (
        db.query(ExamSubmission)
        .options(joinedload(ExamSubmission.exam))
        .filter(ExamSubmission.id == submission_id)
        .first()
    )
    if not sub:
        raise HTTPException(404, "试卷记录不存在")
    readable_submission(db, user, sub, tid)

    images = sub.raw_images or []
    if page < 1 or page > len(images):
        raise HTTPException(404, "原卷页面不存在")

    rel = images[page - 1].removeprefix("/uploads/").lstrip("/")
    settings = get_settings()
    src = (settings.upload_path / rel).resolve()
    root = settings.upload_path.resolve()
    if not src.is_relative_to(root) or not src.is_file():
        raise HTTPException(404, "原卷文件缺失")

    clean_path = src.with_name(src.stem + "_clean.jpg")
    if not clean_path.is_file():
        erase_handwriting_file(src, clean_path)
    return Response(clean_path.read_bytes(), media_type="image/jpeg")


class QuestionCropBody(BaseModel):
    page: int = Field(ge=1, le=20)
    box: list[int] = Field(min_length=4, max_length=4)


@router.put("/questions/{question_id}/crop")
def update_question_crop(
    question_id: int,
    body: QuestionCropBody,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Allow teacher to manually drag-box / refine the exact original diagram region on the scanned exam page."""
    tenant, mem = ctx
    qr = db.get(QuestionRecord, question_id)
    if not qr or not qr.submission or qr.submission.tenant_id != tenant.id:
        raise HTTPException(404, "题目不存在")
    if not db.query(Student).filter(allowed(db, mem, qr.submission.exam.subject), Student.id == qr.submission.student_id).first():
        raise HTTPException(403, "无该学科复核权限")
    images = qr.submission.raw_images or []
    if body.page > len(images):
        raise HTTPException(422, "页码超出原卷范围")
    x1, y1, x2, y2 = [max(0, min(1000, int(v))) for v in body.box]
    if x2 - x1 < 15 or y2 - y1 < 15:
        raise HTTPException(422, "框选区域过小，请重新拖拽框选题目或配图")
    ev = db.get(Evidence, qr.id)
    if not ev:
        ev = Evidence(question_id=qr.id, hits=[], page=body.page, box=[x1, y1, x2, y2])
        db.add(ev)
    else:
        ev.page = body.page
        ev.box = [x1, y1, x2, y2]
    db.commit()
    return {"question_id": qr.id, "page": ev.page, "box": ev.box, "crop": True}


@router.post("/submissions/{submission_id}/pages/{page}/detect-figures")
def detect_page_figures(
    submission_id: int,
    page: int,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """Auto-detect diagram & question regions on an uploaded exam page using local OpenCV layout analysis."""
    sub = (
        db.query(ExamSubmission)
        .options(joinedload(ExamSubmission.exam))
        .filter(ExamSubmission.id == submission_id)
        .first()
    )
    if not sub:
        raise HTTPException(404, "试卷记录不存在")
    readable_submission(db, user, sub, tid)
    images = sub.raw_images or []
    if page < 1 or page > len(images):
        raise HTTPException(404, "原卷页面不存在")
    rel = images[page - 1].removeprefix("/uploads/").lstrip("/")
    settings = get_settings()
    src = (settings.upload_path / rel).resolve()
    root = settings.upload_path.resolve()
    if not src.is_relative_to(root) or not src.is_file():
        raise HTTPException(404, "原卷文件缺失")
    regions = detect_figure_regions_file(src)
    return {"submission_id": submission_id, "page": page, "regions": regions}


@router.post("/submissions/batch-free")
def batch_free_photo_upload(
    subject: SubjectType = Form(...),
    title: str = Form(..., min_length=1, max_length=200),
    student_ids: str = Form(...),  # JSON list of ints matching uploaded files order
    batch_task_id: int | None = Form(None, ge=1),
    retry_task_id: int | None = Form(None, ge=1),
    exam_date_str: str | None = Form(default=None),
    total_score: float = Form(default=100.0, gt=0, le=10000),
    demo_mode: bool = Form(default=False),
    files: list[UploadFile] = File(default=[]),
    ctx=Depends(get_active_teacher_tenant),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Concurrent whole-class free-photo upload with Exam-Level Master Parse Cache + SSE streaming.
    Parses the exam stems/knowledge points ONCE into FreeExamMasterCache and reuses the master
    across all students concurrently, unifying knowledge-point tagging and cutting VLM cost.
    """
    tenant, mem = ctx
    tenant_id = tenant.id
    uploader_id = user.id
    settings = get_settings()
    if not title.strip():
        raise HTTPException(422, "请填写试卷标题")
    if demo_mode and settings.APP_ENV != "development":
        raise HTTPException(403, "生产环境已禁用模拟识别")
    try:
        sid_list = json.loads(student_ids)
        if not isinstance(sid_list, list) or any(type(x) is not int or not 0 < x < 2**63 for x in sid_list):
            raise ValueError
        if len(set(sid_list)) != len(sid_list):
            raise HTTPException(422, "同一批次不能重复选择学生")
    except ValueError:
        raise HTTPException(422, "student_ids 必须为 JSON 整数数组")

    if not sid_list or len(sid_list) > 60:
        raise HTTPException(422, "单批次支持 1~60 名学生")
    if files and len(files) != len(sid_list):
        raise HTTPException(422, "上传文件数量须与选定学生数量一致")
    if not demo_mode and (not files or not all(f.filename for f in files)):
        raise HTTPException(422, "请为每位选定学生上传一份试卷文件")

    parsed_date = date.today()
    if exam_date_str:
        try:
            parsed_date = date.fromisoformat(exam_date_str)
        except ValueError:
            raise HTTPException(422, "考试日期格式应为 YYYY-MM-DD")

    allowed_students = {
        s.id: s
        for s in db.query(Student)
        .filter(allowed(db, mem, subject), Student.id.in_(sid_list))
        .all()
    }
    missing = [sid for sid in sid_list if sid not in allowed_students]
    if missing:
        raise HTTPException(403, f"部分学生无任教权限或不在读：{missing}")

    first_student = allowed_students[sid_list[0]]
    stage = first_student.stage
    if any(allowed_students[sid].stage != stage for sid in sid_list):
        raise HTTPException(422, "同批次整班试卷的学生学段须一致")

    batch_id = uuid.uuid4().hex[:12]

    # Materialize and validate uploaded file bytes before entering SSE generator
    file_payloads: list[tuple[int, str | None, str | None, bytes | None]] = []
    total_bytes = 0
    for idx, st_id in enumerate(sid_list):
        if idx < len(files) and files[idx].filename:
            ext = _check_ext(files[idx].filename)
            raw_bytes = files[idx].file.read(_MAX_SINGLE_FILE_BYTES + 1)
            if len(raw_bytes) > _MAX_SINGLE_FILE_BYTES:
                raise HTTPException(413, "单个文件不能超过 25 MB")
            safe_ext = _validate_content(ext, raw_bytes)
            total_bytes += len(raw_bytes)
            if total_bytes > _MAX_BATCH_TOTAL_BYTES:
                raise HTTPException(413, "整批文件总大小不能超过 120 MB")
            file_payloads.append((st_id, files[idx].filename, safe_ext, raw_bytes))
        else:
            file_payloads.append((st_id, None, None, None))

    if batch_task_id and retry_task_id:
        raise HTTPException(422, "首次批改与重试不能同时指定")
    task_id = retry_task_id or batch_task_id
    original = claim_batch(db, ctx, task_id, sid_list, subject, stage, bool(retry_task_id), demo_mode) if task_id else None
    original_id = original.id if original else None
    if original:
        title, parsed_date, total_score = original.title, original.exam_date, original.total_score
    classroom_id = first_student.classroom_id
    model = tenant.vision_model
    base_url = tenant.vision_base_url
    batch_root = settings.upload_path / f"tenant_{tenant_id}" / f"batch_{batch_id}"
    saved = set()

    kg_nodes = (
        db.query(KnowledgeNode)
        .filter(KnowledgeNode.stage == stage, KnowledgeNode.subject == subject)
        .order_by(KnowledgeNode.code.asc())
        .all()
    )
    node_code_to_id = {n.code: n.id for n in kg_nodes}
    # Preserve image fingerprint so distinct exams with the same title/date never cross-contaminate,
    # while students within the same batch reuse the master via fuzzy stem similarity matching.
    fingerprint = hashlib.sha256(file_payloads[0][3] or b"").hexdigest()
    norm_title = re.sub(r"\s+", "", title.strip()).lower()
    cache_key = hashlib.sha256(json.dumps([
        tenant_id, demo_mode, stage, subject, parsed_date.isoformat(), norm_title,
        round(float(total_score), 1), model or settings.VISION_MODEL, fingerprint,
    ]).encode()).hexdigest()[:32]
    bind = db.get_bind()
    use_agent_batch = (not demo_mode) and bool(sid_list) and all(
        ensure_agent_route_claimable(
            db, tenant, job_type="grade_submission", subject=subject, student_id=st_id
        )
        for st_id in sid_list
    )
    pref_agent_batch, pref_name_batch = resolve_agent_for_job_type(tenant, "grade_submission")
    if not demo_mode and not use_agent_batch:
        _, _, resolved_batch_key_pre, _ = resolve_provider_runtime(
            base_url_override=base_url,
            model_override=model,
        )
        if not resolved_batch_key_pre:
            from app.services.agent_bridge import describe_unmatched_vision_route

            mismatch_msg = describe_unmatched_vision_route(
                db, tenant, subject=subject, student_id=sid_list[0] if sid_list else None
            )
            if mismatch_msg:
                raise HTTPException(422, mismatch_msg)

    def _preprocess_and_parse(
        st_id: int, fname: str | None, ext: str | None, raw_bytes: bytes | None, cached_master: list[dict] | None
    ):
        proc_imgs: list[Path] = []
        rel_urls: list[str] = []
        if fname and ext and raw_bytes:
            st_root = batch_root / f"st_{st_id}"
            raw_dir = st_root / "raw"
            proc_dir = st_root / "pages"
            raw_dir.mkdir(parents=True, exist_ok=True)
            dst = raw_dir / f"upload{ext}"
            dst.write_bytes(raw_bytes)
            try:
                proc_imgs = preprocess_uploaded_files([dst], proc_dir)
            except PageLimitError:
                raise
            except Exception:
                shutil.rmtree(st_root, ignore_errors=True)
                raise ValueError("图片或 PDF 文件损坏，无法解析")
            for p in proc_imgs:
                try:
                    erase_handwriting_file(p, p.with_name(p.stem + "_clean.jpg"))
                except Exception:
                    pass
            rel_urls = [f"/uploads/{p.relative_to(settings.upload_path).as_posix()}" for p in proc_imgs]

        if not demo_mode and not proc_imgs:
            raise ValueError("未提取到有效试卷页面")

        if use_agent_batch:
            return rel_urls, None, False, [str(p) for p in proc_imgs]

        if not demo_mode:
            _, _, resolved_batch_key, _ = resolve_provider_runtime(
                base_url_override=base_url,
                model_override=model,
            )
            if not resolved_batch_key:
                raise HTTPException(422, "未配置视觉识别服务")
            with Session(bind) as quota_db:
                reserve_vision(quota_db, tenant_id, len(proc_imgs))
        parsed = parse_exam_images(
            image_paths=proc_imgs,
            stage=stage,
            subject=subject,
            knowledge_nodes=kg_nodes,
            exam_title=title.strip(),
            expected_total_score=total_score,
            base_url_override=base_url,
            model_override=model,
            force_demo=demo_mode,
        )
        require_complete_scan(parsed, demo_mode)
        used = False
        if cached_master:
            def _norm_stem(s: str) -> str:
                return re.sub(r"[\s$\\{}，。,.、；;:：()（）\[\]]+", "", str(s or "")).lower()

            master_by_no = {str(m["question_no"]).strip(): m for m in cached_master}
            for q in parsed.questions:
                m = master_by_no.get(str(q.question_no).strip())
                if not (m and m.get("knowledge_codes")):
                    continue
                s_cur, s_mas = _norm_stem(q.stem_latex), _norm_stem(m.get("stem_latex", ""))
                sim = difflib.SequenceMatcher(None, s_cur, s_mas).ratio() if (s_cur and s_mas) else 0.0
                score_close = abs(float(m.get("max_score", 0)) - float(q.max_score)) <= 1.0
                if sim >= 0.72 and score_close:
                    q.knowledge_codes = m["knowledge_codes"]
                    used = True
        return rel_urls, parsed, used, [str(p) for p in proc_imgs]

    def stream():
        try:
            with Session(bind, autoflush=False, expire_on_commit=False) as sdb:
                cache = sdb.query(FreeExamMasterCache).filter_by(
                    tenant_id=tenant_id, cache_key=cache_key
                ).first()
                master = cache.questions if cache else None
                exam_id = original_id
                sdb_tenant = sdb.get(Tenant, tenant_id)

                def persist(st_id, get_result):
                    nonlocal exam_id, master
                    try:
                        rel_urls, parsed, used, local_paths = get_result()
                        # The request session can be closed by the time the stream writes.
                        # Read current membership and grants inside the submission transaction.
                        membership = sdb.query(TenantMembership).filter_by(
                            tenant_id=tenant_id, user_id=uploader_id
                        ).populate_existing().one_or_none()
                        if not membership or membership.role not in ("teacher", "owner"):
                            raise ValueError("教师授权已变更")
                        student = sdb.query(Student).filter(
                            Student.id == st_id, allowed(sdb, membership, subject), Student.stage == stage
                        ).populate_existing().one_or_none()
                        if not student:
                            raise ValueError
                        if exam_id is None:
                            exam = Exam(
                                tenant_id=tenant_id, classroom_id=classroom_id, title=title.strip(),
                                stage=stage, subject=subject, source_mode="free_photo",
                                exam_date=parsed_date, total_score=total_score, created_by=uploader_id,
                            )
                            sdb.add(exam)
                            sdb.flush()
                        if parsed is None and use_agent_batch and sdb_tenant is not None:
                            sub = ExamSubmission(
                                tenant_id=tenant_id, exam_id=exam_id or exam.id, student_id=st_id,
                                uploaded_by=uploader_id, uploader_role="teacher", status="pending_agent",
                                raw_images=rel_urls, total_obtained=0.0, total_max=total_score,
                                ai_summary=f"已自动派发给 {pref_name_batch} 识图批改，完成后将进入待复核队列。",
                                parser_provider=f"agent:{pref_agent_batch}:pending",
                            )
                            sdb.add(sub)
                            sdb.flush()
                            job = enqueue_agent_job(
                                sdb,
                                tenant=sdb_tenant,
                                created_by=uploader_id,
                                subject=subject,
                                job_type="grade_submission",
                                resource_kind="submission",
                                resource_id=sub.id,
                                payload={
                                    "submission_id": sub.id,
                                    "exam_id": sub.exam_id,
                                    "exam_title": title.strip(),
                                    "stage": stage,
                                    "subject": subject,
                                    "expected_total_score": total_score,
                                    "raw_images": rel_urls,
                                    "local_image_paths": local_paths,
                                    "knowledge_nodes": [{"code": n.code, "name": n.name} for n in kg_nodes],
                                },
                                commit=False,
                            )
                            if task_id:
                                record_batch_result(sdb, task_id, st_id, submission_id=sub.id)
                            sdb.commit()
                            saved.add(st_id)
                            exam_id = sub.exam_id
                            event = dict(
                                student_id=st_id, student_name=student.name, submission_id=sub.id,
                                score="待 Agent 批改", status="pending_agent", cache_reused=False,
                                agent_job_id=job.id, target_agent_name=pref_name_batch,
                            )
                        else:
                            sub = ExamSubmission(
                                tenant_id=tenant_id, exam_id=exam_id or exam.id, student_id=st_id,
                                uploaded_by=uploader_id, uploader_role="teacher", status="review_needed",
                                raw_images=rel_urls, ai_summary=parsed.summary,
                                total_max=parsed.total_max if demo_mode else total_score,
                                parser_provider=parsed.parser_provider + ("+cached-master" if used else ""),
                            )
                            _store_submission(sdb, sub, parsed, node_code_to_id, task_id)
                            saved.add(st_id)
                            exam_id = sub.exam_id
                            if not master and st_id == sid_list[0]:
                                master = [
                                    dict(question_no=q.question_no, stem_latex=q.stem_latex,
                                         max_score=q.max_score, knowledge_codes=q.knowledge_codes)
                                    for q in parsed.questions
                                ]
                                # Concurrent identical requests may populate the cache first.
                                try:
                                    sdb.add(FreeExamMasterCache(
                                        tenant_id=tenant_id, cache_key=cache_key, title=title.strip(),
                                        stage=stage, subject=subject, questions=master,
                                    ))
                                    sdb.commit()
                                except Exception:
                                    sdb.rollback()
                            event = dict(
                                student_id=st_id, student_name=student.name, submission_id=sub.id,
                                score=f"{sub.total_obtained:.1f}/{sub.total_max:.0f}",
                                status=sub.status, cache_reused=used,
                            )
                    except Exception as exc:
                        sdb.rollback()
                        message = "解析失败，请检查文件或视觉识别配置"
                        if isinstance(exc, HTTPException) and exc.status_code == 429:
                            message = "本月视觉识别次数已用完"
                        if isinstance(exc, PageLimitError):
                            message = str(exc)
                        if isinstance(exc, HTTPException) and exc.status_code == 502:
                            message = exc.detail
                        if task_id:
                            record_batch_result(sdb, task_id, st_id, error=message)
                            sdb.commit()
                        event = {"student_id": st_id, "error": message}
                    return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"

                remaining = file_payloads
                if not master:
                    first, *remaining = file_payloads
                    yield persist(first[0], lambda: _preprocess_and_parse(*first, None))
                with ThreadPoolExecutor(max_workers=4) as pool:
                    futures = {
                        pool.submit(_preprocess_and_parse, *payload, master): payload[0]
                        for payload in remaining
                    }
                    for future in as_completed(futures):
                        yield persist(futures[future], future.result)
        finally:
            if task_id:
                with Session(bind) as cleanup:
                    record_batch_result(cleanup, task_id, None, error="批改中断，请核对原卷和提交记录")
                    cleanup.commit()
            for st_id in set(sid_list) - saved:
                shutil.rmtree(batch_root / f"st_{st_id}", ignore_errors=True)
            if not saved:
                shutil.rmtree(batch_root, ignore_errors=True)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@router.post("/papers/{pid}/grade-step-photo")
async def grade_essay_step_photo(
    pid: int,
    item_index: int = Form(..., ge=0, le=59),
    file: UploadFile = File(...),
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """
    Student/Parent uploads a handwritten derivation photo for an essay/calculation item in a generated paper.
    Evaluates each rubric point (hit / partial / miss) via VLM rubric-anchoring when configured,
    or returns a structured self-check preview in development/offline mode.
    """
    paper = db.get(Paper, pid)
    if not paper:
        raise HTTPException(404, "试卷不存在")
    _, role_used = assert_student_access(db, user, paper.student_id, tid, paper.exam.subject, write=True)
    reveal_solution = (role_used == "teacher") or bool(paper.submission_id)
    if item_index >= len(paper.items):
        raise HTTPException(422, "题号超出范围")
    item = paper.items[item_index]
    rubric = item.get("rubric") or [{"name": "关键公式与思路列写", "points": 5}, {"name": "最终计算结果正确", "points": 5}]
    max_pts = sum(float(r.get("points", 2)) for r in rubric)

    raw_bytes = await file.read()
    if not raw_bytes or len(raw_bytes) > 12 * 1024 * 1024:
        raise HTTPException(422, "请上传 12MB 以内的清晰手写解题照片")

    # Self-checks are ephemeral. Clean up before model calls, including when offline.
    with tempfile.TemporaryDirectory(prefix="lixi-step-") as work:
        tmp_dir = Path(work)
        suffix = Path(file.filename or "step.jpg").suffix.lower() or ".jpg"
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise HTTPException(422, "请上传 JPG/PNG/WebP 照片")
        raw_path = tmp_dir / f"raw{suffix}"
        raw_path.write_bytes(raw_bytes)
        try:
            images = preprocess_uploaded_files([raw_path], tmp_dir / "proc")
            photo = images[0].read_bytes()
        except Exception:
            raise HTTPException(422, "图片格式无效，请上传 JPG/PNG/WebP 照片")

    from app.services.ai_providers import resolve_provider_runtime

    tenant = db.get(Tenant, paper.student.tenant_id)
    if tenant is not None and photo and ensure_agent_route_claimable(
        db, tenant, job_type="step_check", subject=paper.exam.subject, student_id=paper.student_id
    ):
        pref_agent, pref_name = resolve_agent_for_job_type(tenant, "step_check")
        settings = get_settings()
        step_dir = settings.upload_path / f"tenant_{tenant.id}" / "step_checks"
        step_dir.mkdir(parents=True, exist_ok=True)
        saved_step = step_dir / f"step_{uuid.uuid4().hex[:12]}.jpg"
        saved_step.write_bytes(photo)
        rel_url = f"/uploads/{saved_step.relative_to(settings.upload_path).as_posix()}"
        job = enqueue_agent_job(
            db,
            tenant=tenant,
            created_by=user.id,
            subject=paper.exam.subject,
            job_type="step_check",
            resource_kind="paper",
            resource_id=paper.id,
            slot_index=item_index,
            payload={
                "paper_id": paper.id,
                "student_id": paper.student_id,
                "slot_index": item_index,
                "stem": item.get("stem", ""),
                "solution": item.get("solution", ""),
                "rubric": rubric,
                "scaffolding_hints": list(item.get("scaffolding_hints") or []),
                "step_image_url": rel_url,
                "local_image_path": str(saved_step),
            },
        )
        if role_used == "teacher":
            job_out = serialize_job(job)
            job_out["prompt"] = build_agent_prompt_for_job(job)
        else:
            job_out = serialize_step_check_job_for_family(job, reveal_solution=reveal_solution)
        pending_hits = [
            {
                "name": (r.get("name", f"步骤{i+1}") if reveal_solution else f"步骤 {i+1}"),
                "points": float(r.get("points", 2)),
                "status": "pending",
                "evidence": f"已派发给 {pref_name} 对照采分点核对…",
            }
            for i, r in enumerate(rubric)
        ]
        return {
            "provider": f"agent:{pref_agent}:queued",
            "auto_graded": False,
            "agent_queued": True,
            "agent_job": job_out,
            "student_steps_summary": f"已按全局设置发送给 {pref_name} 核对手写解题步骤，完成后将自动刷新。",
            "hits": pending_hits,
            "earned_score": None,
            "max_score": round(max_pts, 1),
            "coaching_tip": "等待外部 Agent 对照采分点核验完毕后展示逐条反馈。",
        }

    _, base_url, api_key, resolved_model = resolve_provider_runtime(
        base_url_override=tenant.vision_base_url if tenant else None,
        model_override=tenant.vision_model if tenant else None,
    )
    if api_key and photo:
        import base64

        from openai import OpenAI

        from app.services.distiller import parse_llm_json
        from app.services.prompts import build_step_photo_rubric_prompt

        reserve_vision(db, paper.student.tenant_id, 1)
        b64 = base64.b64encode(photo).decode("ascii")
        prompt = build_step_photo_rubric_prompt(
            stem=str(item.get("stem", "")),
            solution=str(item.get("solution", "")),
            rubric=rubric,
        )
        try:
            client = OpenAI(api_key=api_key, base_url=base_url, timeout=25.0)
            resp = client.chat.completions.create(
                model=resolved_model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        ],
                    }
                ],
                temperature=0.1,
                max_tokens=900,
            )
            parsed = parse_llm_json(resp.choices[0].message.content or "")
            raw_hits = parsed.get("hits") or []
            ratios = {"hit": 1.0, "partial": 0.5, "miss": 0.0}
            if not isinstance(raw_hits, list) or len(raw_hits) != len(rubric):
                raise ValueError("采分点不完整")
            clean_hits = []
            earned = 0.0
            for idx_r, r in enumerate(rubric):
                matched = raw_hits[idx_r]
                st = matched.get("status")
                if (st not in ratios or not str(matched.get("evidence") or "").strip()
                        or str(matched.get("name") or "").strip() != str(r.get("name") or "").strip()):
                    raise ValueError("采分点缺失或不匹配")
                pts = float(r.get("points", 2))
                earned += pts * ratios[st]
                clean_hits.append(
                    {
                        "name": r.get("name", f"步骤{idx_r+1}"),
                        "points": pts,
                        "status": st,
                        "evidence": str(matched["evidence"]),
                    }
                )
            from app.services.agent_bridge import sanitize_step_check_for_audience

            raw_vlm_result = {
                "provider": f"vlm-rubric:{resolved_model}",
                "auto_graded": True,
                "student_steps_summary": str(parsed.get("student_steps_summary", "已读取手写步骤")),
                "hits": clean_hits,
                "earned_score": round(earned, 1),
                "max_score": round(max_pts, 1),
                "coaching_tip": str(parsed.get("coaching_tip", "对照采分点补全漏写公式后可再次自测。")),
            }
            return sanitize_step_check_for_audience(
                raw_vlm_result,
                rubric,
                reveal_solution=reveal_solution,
                scaffolding_hints=list(item.get("scaffolding_hints") or []),
            )
        except Exception:
            pass

    # Honest offline/fallback mode: preserve rubric structure via the same unified audience sanitizer
    from app.services.agent_bridge import sanitize_step_check_for_audience

    raw_fallback = {
        "provider": "local-rubric-selfcheck",
        "auto_graded": False,
        "student_steps_summary": "未取得完整的视觉评分结果，请人工核对。本机未保留自测照片。",
        "hits": [
            {
                "name": r.get("name", f"步骤{i+1}"),
                "points": float(r.get("points", 2)),
                "status": "pending",
                "evidence": "未取得完整评分依据，请对照解析自查该采分点",
            }
            for i, r in enumerate(rubric)
        ],
        "earned_score": None,
        "max_score": round(max_pts, 1),
        "coaching_tip": "请逐条核对主方程、代入数据与单位换算。",
    }
    return sanitize_step_check_for_audience(
        raw_fallback,
        rubric,
        reveal_solution=reveal_solution,
        scaffolding_hints=list(item.get("scaffolding_hints") or []),
    )


@router.get("/papers/{pid}/step-check-jobs/{job_id}")
def get_step_check_job_status(
    pid: int,
    job_id: int,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """Scoped status endpoint allowing student/parent/teacher to poll ONLY their own paper's step_check job."""
    paper = db.get(Paper, pid)
    if not paper:
        raise HTTPException(404, "试卷不存在")
    _, role_used = assert_student_access(db, user, paper.student_id, tid, paper.exam.subject, write=False)
    job = db.get(AgentJob, job_id)
    if not job or job.tenant_id != paper.student.tenant_id or job.job_type != "step_check" or job.resource_id != paper.id:
        raise HTTPException(404, "核对任务不存在")
    if role_used == "teacher":
        return serialize_job(job)
    return serialize_step_check_job_for_family(job, reveal_solution=bool(paper.submission_id))


@router.post("/submissions/upload-stream")
async def upload_submission_stream(
    student_id: int = Form(...),
    subject: SubjectType = Form(...),
    title: str = Form(..., min_length=1, max_length=200),
    exam_date: str | None = Form(default=None),
    total_score: float = Form(default=100.0, gt=0, le=10000),
    demo_mode: bool = Form(default=False),
    files: list[UploadFile] = File(default=[]),
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """
    SSE streaming single-submission photo upload (for Parent H5 & Student Portal).
    Streams real-time stages: preprocess -> layout_detect -> vision_audit -> done.
    """
    settings = get_settings()
    if not title.strip():
        raise HTTPException(422, "请填写试卷标题")
    if demo_mode and settings.APP_ENV != "development":
        raise HTTPException(403, "生产环境已禁用模拟识别")
    if demo_mode and files:
        raise HTTPException(422, "无图演示不可附带文件")

    student, role_used = assert_student_access(db, user, student_id, tid, subject, write=True)
    if demo_mode and role_used == "student":
        raise HTTPException(403, "学生不可提交演示卷")
    tenant = db.get(Tenant, student.tenant_id)
    try:
        parsed_date = date.fromisoformat(exam_date) if exam_date else date.today()
    except ValueError:
        raise HTTPException(422, "考试日期格式应为 YYYY-MM-DD")
    if len(files) > _MAX_STREAM_FILES:
        raise HTTPException(413, f"每次最多上传 {_MAX_STREAM_FILES} 个文件")
    buffered: list[tuple[str, str, bytes]] = []
    total_bytes = 0
    for f in files:
        if not f.filename:
            continue
        ext = _check_ext(f.filename)
        data_bytes = await f.read(_MAX_SINGLE_FILE_BYTES + 1)
        if len(data_bytes) > _MAX_SINGLE_FILE_BYTES:
            raise HTTPException(413, "单个文件不能超过 25 MB")
        safe_ext = _validate_content(ext, data_bytes)
        total_bytes += len(data_bytes)
        if total_bytes > _MAX_STREAM_TOTAL_BYTES:
            raise HTTPException(413, "单次上传总大小不能超过 50 MB")
        buffered.append((f.filename, safe_ext, data_bytes))
    if not demo_mode and not buffered:
        raise HTTPException(422, "请至少上传一张试卷照片")

    kg_nodes = (
        db.query(KnowledgeNode)
        .filter(KnowledgeNode.stage == student.stage, KnowledgeNode.subject == subject)
        .order_by(KnowledgeNode.code.asc())
        .all()
    )
    node_code_to_id = {n.code: n.id for n in kg_nodes}
    tenant_base = tenant.vision_base_url if tenant else None
    tenant_model = tenant.vision_model if tenant else None
    use_agent_stream = (not demo_mode) and ensure_agent_route_claimable(
        db, tenant, job_type="grade_submission", subject=subject, student_id=student.id
    )
    pref_agent_stream, pref_name_stream = resolve_agent_for_job_type(tenant, "grade_submission")

    def event_stream():
        yield "data: " + json.dumps({"stage": "preprocess", "progress": 20, "message": "正在自动裁边纠偏与高清预处理..."}, ensure_ascii=False) + "\n\n"
        batch_dir = settings.upload_path / f"stream_{uuid.uuid4().hex[:10]}"
        committed = False
        try:
            raw_dir = batch_dir / "raw"
            proc_dir = batch_dir / "proc"
            raw_dir.mkdir(parents=True, exist_ok=True)
            saved_raw: list[Path] = []
            for idx, (_fname, suf, data_bytes) in enumerate(buffered):
                p = raw_dir / f"upload_{idx+1}{suf}"
                p.write_bytes(data_bytes)
                saved_raw.append(p)

            processed_images: list[Path] = []
            if saved_raw:
                try:
                    processed_images = preprocess_uploaded_files(saved_raw, proc_dir)
                except PageLimitError as exc:
                    yield "data: " + json.dumps({"stage": "error", "message": str(exc)}, ensure_ascii=False) + "\n\n"
                    return
                except Exception:
                    yield "data: " + json.dumps({"stage": "error", "message": "图片格式损坏，无法解析"}, ensure_ascii=False) + "\n\n"
                    return

            regions_found = 0
            if processed_images:
                try:
                    regions_found = len(detect_figure_regions_file(processed_images[0], max_regions=6))
                except Exception:
                    regions_found = 0
            yield "data: " + json.dumps(
                {"stage": "layout_detect", "progress": 45, "message": f"版面与配图区域扫描完成（检测到 {regions_found} 处图文区块），正在逐题识别与四重置信度核验..."},
                ensure_ascii=False,
            ) + "\n\n"

            if use_agent_stream and tenant is not None and processed_images:
                for p in processed_images:
                    try:
                        erase_handwriting_file(p, p.with_name(p.stem + "_clean.jpg"))
                    except Exception:
                        pass
                rel_urls = [f"/uploads/{p.relative_to(settings.upload_path).as_posix()}" for p in processed_images]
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
                sub = ExamSubmission(
                    tenant_id=student.tenant_id,
                    exam_id=exam.id,
                    student_id=student.id,
                    uploaded_by=user.id,
                    uploader_role=role_used,
                    status="pending_agent",
                    raw_images=rel_urls,
                    total_obtained=0.0,
                    total_max=total_score,
                    ai_summary=f"已自动派发给 {pref_name_stream} 识图批改，完成后将进入教师待复核队列。",
                    parser_provider=f"agent:{pref_agent_stream}:pending",
                )
                db.add(sub)
                db.flush()
                job = enqueue_agent_job(
                    db,
                    tenant=tenant,
                    created_by=user.id,
                    subject=subject,
                    job_type="grade_submission",
                    resource_kind="submission",
                    resource_id=sub.id,
                    payload={
                        "submission_id": sub.id,
                        "exam_id": exam.id,
                        "exam_title": title.strip(),
                        "stage": student.stage,
                        "subject": subject,
                        "expected_total_score": total_score,
                        "raw_images": rel_urls,
                        "local_image_paths": [str(p) for p in processed_images],
                        "knowledge_nodes": [{"code": n.code, "name": n.name} for n in kg_nodes],
                    },
                    commit=False,
                )
                db.commit()
                committed = True
                yield "data: " + json.dumps(
                    {
                        "stage": "done",
                        "progress": 100,
                        "submission_id": sub.id,
                        "status": "pending_agent",
                        "agent_job_id": job.id,
                        "target_agent_name": pref_name_stream,
                        "score": "待 Agent 批改",
                        "question_count": 0,
                        "message": f"已按全局设置派发给 {pref_name_stream} 识图批改，完成后将自动提交教师复核。",
                    },
                    ensure_ascii=False,
                ) + "\n\n"
                return

            if not demo_mode:
                try:
                    _, _, resolved_stream_key, _ = resolve_provider_runtime(
                        base_url_override=tenant_base,
                        model_override=tenant_model,
                    )
                    if not processed_images or not resolved_stream_key:
                        raise HTTPException(422, "请上传有效页面并在「账号与设置」接入 Agent 或配置视觉识别服务")
                    reserve_vision(db, student.tenant_id, len(processed_images))
                except HTTPException as exc:
                    yield "data: " + json.dumps({"stage": "error", "message": exc.detail}, ensure_ascii=False) + "\n\n"
                    return

            try:
                parsed = _parse_or_error(
                    image_paths=processed_images,
                    stage=student.stage,
                    subject=subject,
                    knowledge_nodes=kg_nodes,
                    exam_title=title.strip(),
                    expected_total_score=total_score,
                    base_url_override=tenant_base,
                    model_override=tenant_model,
                    force_demo=demo_mode,
                )
                require_complete_scan(parsed, demo_mode)
            except Exception as exc:
                msg = exc.detail if isinstance(exc, HTTPException) else "识别服务暂不可用，未写入试卷成绩"
                yield "data: " + json.dumps({"stage": "error", "message": msg}, ensure_ascii=False) + "\n\n"
                return

            yield "data: " + json.dumps(
                {"stage": "vision_audit", "progress": 80, "message": f"识别出 {len(parsed.questions)} 道题，正在保存待复核试卷..."},
                ensure_ascii=False,
            ) + "\n\n"

            rel_urls = [f"/uploads/{p.relative_to(settings.upload_path).as_posix()}" for p in processed_images]
            exam = Exam(
                tenant_id=student.tenant_id,
                classroom_id=student.classroom_id,
                title=title.strip(),
                stage=student.stage,
                subject=subject,
                source_mode="free_photo",
                exam_date=parsed_date,
                total_score=parsed.total_max if demo_mode else total_score,
                created_by=user.id,
            )
            db.add(exam)
            db.flush()
            sub = ExamSubmission(
                tenant_id=student.tenant_id,
                exam_id=exam.id,
                student_id=student.id,
                uploaded_by=user.id,
                uploader_role=role_used,
                status="review_needed",
                raw_images=rel_urls,
                total_obtained=round(sum(q.obtained_score for q in parsed.questions), 2),
                total_max=parsed.total_max if demo_mode else total_score,
                ai_summary=parsed.summary,
                parser_provider=parsed.parser_provider,
            )
            _store_submission(db, sub, parsed, node_code_to_id)
            committed = True
            yield "data: " + json.dumps(
                {
                    "stage": "done",
                    "progress": 100,
                    "submission_id": sub.id,
                    "score": f"{sub.total_obtained:g}/{sub.total_max:g}",
                    "question_count": len(parsed.questions),
                    "message": "解析完成，已提交教师复核。",
                },
                ensure_ascii=False,
            ) + "\n\n"

        except Exception:
            db.rollback()
            yield 'data: {"stage":"error","message":"试卷处理失败，请稍后重试"}\n\n'
        finally:
            if not committed:
                shutil.rmtree(batch_dir, ignore_errors=True)

    return StreamingResponse(event_stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})
