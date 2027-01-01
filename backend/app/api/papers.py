import io
import json
import random
import re
import secrets
import statistics
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import allowed, assert_student_access, check_subject, get_active_teacher_tenant, get_current_user
from app.api.learning import tenant_header
from app.api.common import _serialize_submission
from app.core.database import get_db
from app.core.config import get_settings
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionRecord,
    QuestionKnowledgeLink,
    Student,
    StudentMasterySnapshot,
    Tenant,
)
from app.models.learning import Enrollment, Evidence, Paper, PaperDraft, Publication
from app.schemas.schemas import StageType, SubjectType
from app.services import omr, preview_render
from app.services.print_layout import Layout, PreviewKind, SpacingMode
from app.services.grading import evaluate_score, explanation
from app.services.ai_variant import VariantUnavailable, supports_ai_variant
from app.services.catalog import lookup
from app.services.variants import _scale_sub_questions, stem_family, book_of, choice_identity
from app.services.diagnosis.engine import recompute_student_mastery
from app.services.diagnosis.mastery import live_student_weakness_weights
from app.services.diagnosis.practice import practice_points
from app.services.grading_evidence import GRADING_RULE_VERSION
from app.seeds.knowledge_graph import SUBJECT_LABELS

from app.schemas.paper_requests import Blueprint, PlannedSlot, PlanRequest
from app.services.paper_plan.builder import (
    _personal_student_plan_inputs, _practice_weights, _summarize_plan_nodes,
    build_paper_plan, filter_pool, paper_details, prepare_structure,
)
from app.services.paper_assembly import _ai_item, _mistake_signals, build_items
from app.services.paper_variations import (
    _format_original_row, _generate_single_item, _is_replacement_compatible,
    _pick_same_node_replacement, _renumber,
)
from app.services.paper_documents import _commit_with_revision, summary
from app.services.paper_scoring import (
    align_scores,
    find_corrupt_auto_item_reason,
    find_legacy_defect_reason,
    needs_approval,
    prepare_persisted_items,
    validate_auto_item_keys,
    verify_scores,
)
from app.services.paper_items import _QTYPE_LABELS, _difficulty_of, _public_item, _qtype_of, _tier_band

router = APIRouter(prefix="/api/v1")


@router.get("/catalog")
def search(subject: SubjectType, stage: StageType, book: int = 6, q: str = "", db: Session = Depends(get_db)):
    return lookup(db, stage, subject, book, q)


def presentation_payload(p) -> dict:
    """Strictly scrubbed student-facing lecture payload. NEVER leaks keys, solutions, rubrics, names, or SIDs."""
    items_out = []
    for idx, raw in enumerate(p.items or []):
        item = omr.printable_item(raw)
        subs = []
        for s in item.get("sub_questions") or []:
            if isinstance(s, dict):
                subs.append({"label": str(s.get("label") or ""), "prompt": str(s.get("prompt") or "")})
        hints = [str(h) for h in (item.get("scaffolding_hints") or []) if h]
        items_out.append(
            {
                "index": idx,
                "section": str(item.get("section") or ""),
                "stem": str(item.get("stem") or ""),
                "choices": list(item.get("choices") or []),
                "figure_svg": item.get("figure_svg") or None,
                "figure_caption": str(item.get("figure_caption") or ""),
                "sub_questions": subs,
                "scaffolding_hints": hints,
                "points": int(item.get("points") or 5),
                "module": str(item.get("module") or ""),
                "name": str(item.get("name") or ""),
            }
        )
    return {
        "id": p.id,
        "mode": p.exam.source_mode,
        "title": p.exam.title,
        "subject": p.exam.subject,
        "stage": p.exam.stage,
        "revision": int(getattr(p, "revision", 1) or 1),
        "items": items_out,
    }


def clone_as_private_draft(db: Session, p, tenant_id: int, user_id: int, suffix: str = "（副本）") -> PaperDraft:
    """Clone any accessible paper/draft into a fresh private draft owned by user_id."""
    from app.services.paper_snapshot import stamp_paper_manifest

    cloned_items = align_scores([dict(it) for it in (p.items or [])])
    total = sum(int(it.get("points", 5)) for it in cloned_items)
    base_title = p.exam.title or "专项练习"
    title = base_title if base_title.endswith(suffix) else f"{base_title}{suffix}"
    exam = Exam(
        tenant_id=tenant_id,
        created_by=user_id,
        subject=p.exam.subject,
        stage=p.exam.stage,
        source_mode="draft",
        title=title[:120],
        total_score=total,
    )
    draft = PaperDraft(exam=exam, items=cloned_items, revision=1)
    stamp_paper_manifest(draft)
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


def access(db, user, tid, pid, write=False):
    p = db.get(Paper, pid)
    if not p:
        raise HTTPException(404, "试卷不存在")
    _, role = assert_student_access(db, user, p.student_id, tid, p.exam.subject, write=write)
    return p, role


@router.get("/students/{student_id}/practice-points")
def get_practice_points(
    student_id: int,
    subject: SubjectType,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    st, role = assert_student_access(db, user, student_id, tid, subject, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅任课教师可查看专项出题建议")
    return practice_points(db, st, subject)


@router.post("/papers/plan")
def plan_paper(
    b: PlanRequest,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    """Preview & lock per-question knowledge points, grade progression, difficulty ramp, and points BEFORE generation."""
    _, mem = get_active_teacher_tenant(user, tid, db)
    check_subject(db, mem, b.subject)
    bp, slots = prepare_structure(b)

    students: list[Student] = []
    if b.mode == "single" and b.student_id:
        st, _ = assert_student_access(db, user, b.student_id, tid, b.subject, write=True)
        students = [st]
        stage = st.stage
    elif b.mode != "single" and b.classroom_id:
        students = (
            db.query(Student)
            .filter(allowed(db, mem, b.subject), Student.classroom_id == b.classroom_id)
            .all()
        )
        if not students:
            raise HTTPException(403, "该班没有获授权的在读学生")
        stage = students[0].stage
    elif b.stage:
        stage = b.stage
    else:
        raise HTTPException(422, "请指定学段、学生或班级")

    if b.blueprint and (
        not bp or bp["stage"] not in ("all", stage) or bp["subject"] not in ("all", b.subject)
    ):
        raise HTTPException(422, "请选择与学段和学科匹配的蓝图")

    pool, _ = filter_pool(db, stage, b.subject, b)
    stats = live_student_weakness_weights(db, students, b.subject) if students else defaultdict(dict)
    weights = {
        n.id: round(statistics.mean(s.get(n.id, 0) for s in stats.values())) if stats else 0 for n in pool
    }
    if b.weak_practice:
        weights = _practice_weights(db, b, students, pool)
    _, default_total = paper_details(b, bp, slots)
    try:
        res = build_paper_plan(b, bp, slots, pool, stage, b.target, default_total, weights)
        if b.mode == "personal" and students:
            personal_auto = not (b.node_ids or b.node_id)
            res["personal_auto"] = personal_auto
            student_plans = []
            for s in students:
                s_pool, s_weights, weak_in_pool, recent_count = _personal_student_plan_inputs(
                    db, s, b, bp, pool, stats[s.id]
                )
                s_plan = build_paper_plan(b, bp, slots, s_pool, stage, b.target, default_total, s_weights)
                student_plans.append(
                    {
                        "student_id": s.id,
                        "student_name": s.name,
                        "weak_count": len(weak_in_pool),
                        "consolidation_count": recent_count,
                        "personalized": bool(weak_in_pool),
                        "nodes": _summarize_plan_nodes(s_plan["slots"]),
                    }
                )
            res["student_plans"] = student_plans
        return res
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.post("/papers")
def create(
    b: Blueprint,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    bp, slots = prepare_structure(b)
    if b.mode == "single" and b.student_id:
        st, role = assert_student_access(db, user, b.student_id, tid, b.subject, write=True)
        if role != "teacher" and (
            b.weak_practice
            or b.count > (3 if role == "student" else 5)
            or b.total
            or b.choice
            or slots
            or b.planned_slots
        ):
            raise HTTPException(403, "家庭端仅可生成个人巩固小卷")
        if role != "teacher" and b.use_open_bank:
            b = b.model_copy(update={"use_open_bank": False})
        students = [st]
    elif b.mode != "single" and b.classroom_id:
        tenant, mem = get_active_teacher_tenant(user, tid, db)
        role = "teacher"
        students = (
            db.query(Student)
            .filter(allowed(db, mem, b.subject), Student.classroom_id == b.classroom_id)
            .all()
        )
        if not students:
            raise HTTPException(403, "该班没有获授权的在读学生")
    else:
        raise HTTPException(422, "请选择学生或班级")
    st = students[0]
    if b.blueprint and (
        not bp or bp["stage"] not in ("all", st.stage) or bp["subject"] not in ("all", b.subject)
    ):
        raise HTTPException(422, "请选择与学段和学科匹配的蓝图")
    pool, full_catalog = filter_pool(db, st.stage, b.subject, b)
    stats = live_student_weakness_weights(db, students, b.subject)
    weights = {
        n.id: round(statistics.mean(s.get(n.id, 0) for s in stats.values())) if stats else 0 for n in pool
    }
    title, default_total = paper_details(b, bp, slots)
    if b.weak_practice:
        weights = _practice_weights(db, b, students, pool)
        title = f"{SUBJECT_LABELS[b.subject]}专项练习 · {pool[0].name}" + (f"等{len(pool)}项" if len(pool) > 1 else "")
    if b.planned_slots:
        default_total = sum(int(sl.points or (12 if sl.slot_kind == "essay" else 5)) for sl in b.planned_slots)
    exam = Exam(
        tenant_id=st.tenant_id,
        classroom_id=st.classroom_id,
        title=title,
        subject=b.subject,
        stage=st.stage,
        source_mode=b.mode,
        total_score=default_total,
        created_by=user.id,
    )
    db.add(exam)
    db.flush()
    from app.services.diagnosis.transfer import evaluate_transfer_evidence
    from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest
    from app.services.question_catalog import family_id_of
    from types import SimpleNamespace

    exam_tenant = db.get(Tenant, st.tenant_id)
    cache = {}
    papers = []
    node_by_id = {n.id: n for n in full_catalog}
    for s in students:
        target = b.target
        if b.mode == "tiers":
            loss = statistics.mean(stats[s.id].values()) if stats[s.id] else 35
            target = 45 if loss <= 20 else 80 if loss >= 45 else 65
        if target not in cache or b.mode == "personal":
            b_for_student = b
            if b.mode == "personal":
                s_pool, s_weights, weak_in_pool, _ = _personal_student_plan_inputs(db, s, b, bp, pool, stats[s.id])
                if b.planned_slots and any(sl.locked for sl in b.planned_slots) and any(not sl.locked for sl in b.planned_slots):
                    # Preserve teacher-locked common class slots while personalizing unlocked slots from student evidence
                    s_plan = build_paper_plan(
                        b.model_copy(update={"planned_slots": None}), bp, slots, s_pool, st.stage, target, default_total, s_weights
                    )
                    merged_slots = []
                    for idx_sl, sl in enumerate(b.planned_slots):
                        if sl.locked or idx_sl >= len(s_plan["slots"]):
                            merged_slots.append(sl)
                        else:
                            row = s_plan["slots"][idx_sl]
                            merged_slots.append(
                                sl.model_copy(update={"node_id": row["node_id"], "locked": False})
                            )
                    b_for_student = b.model_copy(update={"planned_slots": merged_slots})
                    locked_nids = {sl.node_id for sl in merged_slots if sl.locked}
                    s_pool_ids = {n.id for n in s_pool}
                    s_pool = list(s_pool) + [n for n in pool if n.id in locked_nids and n.id not in s_pool_ids]
                elif b.planned_slots:
                    s_pool = pool
                    s_weights = stats[s.id]
            else:
                s_pool = pool
                s_weights = weights
            generated_items = build_items(
                db, b_for_student, bp, slots, s_pool, st.stage, target, default_total,
                s_weights,
                allow_ai=role == "teacher",
                tenant_id=st.tenant_id,
                student_ids=[s.id] if b.mode in ("single", "personal") else [x.id for x in students],
                full_catalog=full_catalog,
                ai_base_url=exam_tenant.vision_base_url if exam_tenant else None,
                ai_model=exam_tenant.vision_model if exam_tenant else None,
                created_by=user.id if role == "teacher" else None,
            )
            generated_items = ensure_item_identities(generated_items)
            # M3 transfer & error_retest preference: prefer unseen/fresh variants for transfer or error_retest nodes
            if b.mode in ("single", "personal") and b.practice_purpose in ("transfer", "auto", "error_retest"):
                ev_map = evaluate_transfer_evidence(db, s, b.subject)
                dummy_paper = SimpleNamespace(exam=exam)
                paper_stems = {str(it.get("stem") or "").strip() for it in generated_items if it.get("stem")}
                paper_keys = {stem_family(st_s) for st_s in paper_stems}
                for idx_it, it in enumerate(generated_items):
                    ev = ev_map.get(it.get("node"))
                    if not ev:
                        continue
                    want_transfer = b.practice_purpose == "transfer" or (
                        b.practice_purpose == "auto" and ev.get("recommended_purpose") == "transfer"
                    )
                    want_error_retest = b.practice_purpose == "error_retest" or (
                        b.practice_purpose == "auto" and ev.get("recommended_purpose") == "error_retest"
                    )
                    if not (want_transfer or want_error_retest):
                        continue
                    avoid_fids = set(ev.get("solved_family_ids") or [])
                    if want_error_retest:
                        avoid_fids |= set(ev.get("wrong_family_ids") or [])
                    cur_fid = it.get("family_id") or family_id_of(it)
                    if avoid_fids and cur_fid in avoid_fids:
                        nd = node_by_id.get(it["node"])
                        if not nd:
                            continue
                        cand = _pick_same_node_replacement(
                            db, dummy_paper, nd, str(it.get("tier") or "medium"), it, paper_stems, paper_keys
                        )
                        if cand and family_id_of(cand) not in avoid_fids:
                            cand["slot_id"] = it.get("slot_id") or f"s{idx_it + 1}"
                            cand["family_id"] = family_id_of(cand)
                            cand["practice_purpose"] = "error_retest" if want_error_retest else "transfer"
                            generated_items[idx_it] = cand
                            paper_stems.add(str(cand.get("stem") or "").strip())
                            paper_keys.add(stem_family(str(cand.get("stem") or "")))
                        elif want_error_retest:
                            it["practice_purpose"] = "error_retest_fallback"
                    elif want_error_retest:
                        it["practice_purpose"] = "error_retest"
            cache[target] = align_scores(generated_items)
            verify_scores(cache[target])
        p = Paper(student_id=s.id, exam_id=exam.id, items=ensure_item_identities(cache[target]), token=secrets.token_hex(12))
        p.exam = exam
        stamp_paper_manifest(p)
        db.add(p)
        papers.append(p)
    if papers and b.planned_slots:
        exam.total_score = sum(int(it.get("points", 5)) for it in papers[0].items)
    if role == "teacher" and papers:
        unreviewed_nums = sorted(
            {
                idx_u + 1
                for p_u in papers
                for idx_u, it_u in enumerate(p_u.items or [])
                if needs_approval(it_u)
            }
        )
        if unreviewed_nums:
            if not b.allow_unreviewed_dispatch:
                db.rollback()
                nums_text = "、".join(str(n) for n in unreviewed_nums[:12]) + (" 等" if len(unreviewed_nums) > 12 else "")
                raise HTTPException(
                    409,
                    f"待派发试卷包含 {len(unreviewed_nums)} 道未经教师核对的外部/AI 题目（第 {nums_text} 题）；"
                    "请先保存为草稿逐题核准，或在确认风险后勾选「带着待复核标记派发」（将记录审计日志，学生答卷仍强制进入待复核）。",
                )
            from app.services.audit import record_audit

            record_audit(
                db,
                st.tenant_id,
                user.id,
                "paper.dispatch_with_unreviewed_items",
                "exam",
                exam.id,
                {
                    "unreviewed_count": len(unreviewed_nums),
                    "unreviewed_question_numbers": unreviewed_nums,
                    "paper_count": len(papers),
                    "subject": b.subject,
                },
            )
    db.commit()
    out_list = [summary(p, role) for p in papers]
    if role == "teacher" and b.use_ai_variants and exam_tenant is not None and papers:
        from app.services.agent_bridge import (
            enqueue_batch_variant_jobs_for_doc,
            has_active_agent_route,
            serialize_job,
        )

        queued_total = 0
        for p_item, out_item in zip(papers, out_list):
            if has_active_agent_route(
                db,
                exam_tenant,
                job_type="ai_variant",
                subject=b.subject,
                student_id=p_item.student_id,
            ):
                q_jobs = enqueue_batch_variant_jobs_for_doc(
                    db, exam_tenant, p_item, created_by=user.id, max_jobs=3
                )
                queued_total += len(q_jobs)
                out_item["queued_agent_jobs"] = [serialize_job(j) for j in q_jobs]
                if q_jobs:
                    out_item["ai_variant_notice"] = (
                        f"已为前 {len(q_jobs)} 题自动派发 Agent 变式任务（经教师核准后才会更新卷面）。"
                    )
        if queued_total == 0 and exam_tenant.ai_execution_mode == "agent_only":
            out_list[0]["ai_variant_notice"] = (
                "当前为「仅用 Agent」模式，但暂无可认领本卷学生的在线可写 Agent 令牌；"
                "已先生成本地原题（未调用云端 API）。"
            )
    return out_list


@router.get("/papers")
def papers(
    brief: bool = False,
    student_id: int | None = None,
    subject: SubjectType = "physics",
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    q = db.query(Paper).join(Exam).filter(Exam.subject == subject)
    if student_id:
        _, role = assert_student_access(db, user, student_id, tid, subject)
        q = q.filter(Paper.student_id == student_id)
    else:
        _, mem = get_active_teacher_tenant(user, tid, db)
        role = "teacher"
        q = q.filter(Paper.student_id.in_(select(Student.id).where(allowed(db, mem, subject))))
    rows = q.options(joinedload(Paper.student), joinedload(Paper.exam),
                     joinedload(Paper.submission).load_only(ExamSubmission.status)).order_by(Paper.id.desc()).limit(1000).all()
    custom = {p.exam_id for p in rows if p.exam.source_mode == "custom"}
    due = dict(db.query(Publication.exam_id, Publication.due).filter(Publication.exam_id.in_(custom)).all()) if custom else {}
    return [summary(p, role, brief=brief, due_by_exam=due) for p in rows]


@router.get("/papers/{pid}")
def detail(
    pid: int, user=Depends(get_current_user), tid: int | None = tenant_header, db: Session = Depends(get_db)
):
    p, role = access(db, user, tid, pid)
    return summary(p, role)


@router.get("/papers/{pid}/manifest")
def paper_manifest(
    pid: int, user=Depends(get_current_user), tid: int | None = tenant_header, db: Session = Depends(get_db)
):
    from app.services.paper_snapshot import paper_manifest_payload

    p, role = access(db, user, tid, pid)
    if role != "teacher":
        raise HTTPException(403, "仅老师可查看试卷版本与题卡坐标清单")
    enr = db.get(Enrollment, p.student_id)
    return paper_manifest_payload(p, enr.sid if enr else "________")


def _preview_access(db, user, tid, pid, kind):
    p, role = access(db, user, tid, pid)
    if role != "teacher" and kind != "student":
        raise HTTPException(403, "仅老师可预览解析和答题卡")
    sid = db.get(Enrollment, p.student_id).sid
    return p, sid


@router.get("/papers/{pid}/preview-meta")
def preview_meta(
    response: Response, pid: int, user=Depends(get_current_user), tid: int | None = tenant_header,
    db: Session = Depends(get_db),
    kind: PreviewKind = "student", layout: Layout = "a4_single", spacing: SpacingMode = "writing",
):
    p, sid = _preview_access(db, user, tid, pid, kind)
    response.headers["Cache-Control"] = "private, no-store"
    return preview_render.metadata(p, sid, kind, layout, spacing=spacing)


@router.get("/papers/{pid}/preview-pages/{page_no}.png")
def preview_page(
    page_no: int, pid: int, user=Depends(get_current_user), tid: int | None = tenant_header,
    db: Session = Depends(get_db),
    kind: PreviewKind = "student", layout: Layout = "a4_single", spacing: SpacingMode = "writing",
    scale: float = Query(1.6, ge=0.5, le=2.5), revision: str | None = None,
):
    p, sid = _preview_access(db, user, tid, pid, kind)
    return preview_render.png(p, sid, kind, layout, page_no, scale, revision, spacing=spacing)


@router.get("/papers/{pid}/presentation")
def get_paper_presentation(
    pid: int,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid)
    if role != "teacher":
        raise HTTPException(403, "仅老师可开启课堂讲解模式")
    return presentation_payload(p)


@router.post("/papers/{pid}/clone-draft")
def clone_paper_to_draft(
    pid: int,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid)
    if role != "teacher":
        raise HTTPException(403, "仅老师可复制为私有草稿")
    tenant, member = get_active_teacher_tenant(user, tid, db)
    check_subject(db, member, p.exam.subject)
    draft = clone_as_private_draft(db, p, tenant.id, member.user_id)
    return summary(draft, "teacher")


@router.get("/papers/{pid}/pdf/{kind}")
def download(
    pid: int,
    kind: Literal["student", "key", "card", "sheet", "zip", "zip_student", "word", "answers"],
    layout: Layout | None = None,
    spacing: SpacingMode = "writing",
    expected_revision: str | None = None,
    student_only: bool = False,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid)
    if role != "teacher" and kind not in ("student", "word"):
        raise HTTPException(403, "仅老师可下载解析和答题卡")
    sid = db.get(Enrollment, p.student_id).sid
    if kind in ("student", "key", "sheet"):
        rev, data = preview_render.document(p, sid, kind, layout or "a4_single", spacing=spacing)
        if expected_revision and expected_revision != rev:
            raise HTTPException(409, "试卷内容已变动，请刷新印前真页核对后再导出")
        return Response(data, media_type="application/pdf", headers={"X-Document-Revision": rev})
    if kind in ("word", "answers"):
        return Response(
            omr.word(p, sid, kind == "answers", layout=layout or "a4_double", spacing=spacing),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    if kind == "card" and not omr.supports_card(p.items):
        raise HTTPException(422, f"OMR 识别卡只支持 1 至 {omr.MAX_ITEMS} 道四选项单选或多选题，请分卷或使用普通答题卡")
    if kind in ("zip", "zip_student"):
        only_student = student_only or kind == "zip_student"
        parts = ("student", "sheet") if only_student else ("student", "key", "sheet")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for item in db.query(Paper).filter_by(exam_id=p.exam_id).order_by(Paper.id.asc()):
                _, item_role = access(db, user, tid, item.id)
                if item_role != "teacher":
                    raise HTTPException(403, "无权导出该试卷")
                enr = db.get(Enrollment, item.student_id)
                stu_sid = enr.sid if enr else "________"
                safe_name = re.sub(r'[\\/:*?"<>|\s]+', "", str(getattr(item.student, "name", "") or ""))[:20]
                prefix = f"{safe_name}-{stu_sid}-{item.id}" if (only_student and safe_name) else f"{stu_sid}-{item.id}"
                for part in parts:
                    _, data = preview_render.document(item, stu_sid, part, layout or "a4_single", spacing=spacing)
                    suffix = "-" + (layout or "a4_single") if part == "sheet" else ""
                    z.writestr(f"{prefix}-{part}{suffix}.pdf", data)
                if omr.supports_card(item.items):
                    z.writestr(f"{prefix}-card.pdf", omr.pdf(item, stu_sid, "card"))
        return Response(buf.getvalue(), media_type="application/zip")
    try:
        return Response(omr.pdf(p, sid, kind, layout=layout or "a4_single", spacing=spacing), media_type="application/pdf")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class ReplaceItemBody(BaseModel):
    mode: Literal["same_node", "same_module", "renumber", "ai_variant"] = "same_node"
    tier: Literal["basic", "medium", "hard"] | None = None
    include_open_bank: bool = False
    expected_revision: int | None = None


class CandidatePreviewBody(BaseModel):
    mode: Literal["same_node", "same_module", "renumber", "ai_variant"] = "same_node"
    tier: Literal["basic", "medium", "hard"] | None = None
    limit: int = Field(default=3, ge=1, le=5)
    allow_seen: bool = False
    allow_cross_tier: bool = False
    include_open_bank: bool = False
    expected_revision: int | None = None


class ApplyCandidateBody(BaseModel):
    candidate_id: str = Field(min_length=4, max_length=64)
    expected_revision: int = Field(ge=1)
    operation_id: str | None = Field(default=None, max_length=64)


@router.post("/papers/{pid}/items/{item_ref}/candidates")
def preview_paper_candidates(
    pid: int,
    item_ref: str,
    body: CandidatePreviewBody,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    from app.services.replacements import preview_candidates

    p, role = access(db, user, tid, pid, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅老师可预览替换候选")
    return preview_candidates(
        db,
        p,
        tenant_id=p.exam.tenant_id,
        actor_id=user.id,
        item_ref=item_ref,
        mode=body.mode,
        tier=body.tier,
        limit=body.limit,
        allow_seen=body.allow_seen,
        allow_cross_tier=body.allow_cross_tier,
        include_open_bank=body.include_open_bank,
        expected_revision=body.expected_revision,
    )


@router.post("/papers/{pid}/items/{item_ref}/apply-candidate")
def apply_paper_candidate(
    pid: int,
    item_ref: str,
    body: ApplyCandidateBody,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    from app.services.replacements import apply_candidate

    p, role = access(db, user, tid, pid, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅老师可应用替换候选")
    return apply_candidate(
        db,
        p,
        tenant_id=p.exam.tenant_id,
        actor_id=user.id,
        item_ref=item_ref,
        candidate_id=body.candidate_id,
        expected_revision=body.expected_revision,
        operation_id=body.operation_id,
    )


def approve_item_review(
    db: Session,
    p: Paper | PaperDraft,
    tenant_id: int,
    actor_id: int,
    item_ref: str | int,
    expected_revision: int | None = None,
) -> dict:
    """Explicit teacher sign-off for an external/unreviewed item on an open draft or paper."""
    from app.services.audit import record_audit
    from app.services.paper_snapshot import ensure_item_identities
    from app.services.replacements import resolve_item_index

    if isinstance(p, Paper) and p.submission_id:
        raise HTTPException(409, "这份练习已提交，禁止修改")
    items = ensure_item_identities(list(p.items or []))
    idx = resolve_item_index(items, item_ref)
    target = dict(items[idx])
    validate_auto_item_keys([target], reject_legacy_defects=True)
    target["needs_teacher_review"] = False
    target["teacher_approved"] = True
    target["verified"] = True
    target["approved_by"] = actor_id
    target["verification_status"] = "teacher_approved"
    items[idx] = target
    _commit_with_revision(db, p, items, expected_revision, commit=False)
    record_audit(
        db,
        tenant_id,
        actor_id,
        "paper.item_teacher_approve",
        "draft" if isinstance(p, PaperDraft) else "paper",
        p.exam_id if isinstance(p, PaperDraft) else p.id,
        {
            "slot_index": idx,
            "slot_id": target.get("slot_id"),
            "provider": target.get("provider"),
            "revision": int(getattr(p, "revision", 1) or 1),
        },
    )
    db.commit()
    db.refresh(p)
    return summary(p, "teacher")


@router.post("/papers/{pid}/items/{item_ref}/approve-review")
def approve_paper_item_review(
    pid: int,
    item_ref: str,
    expected_revision: int | None = None,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅老师可核准题目")
    return approve_item_review(db, p, p.exam.tenant_id, user.id, item_ref, expected_revision)


@router.post("/papers/{pid}/items/{index}/replace")
def replace_item(
    pid: int,
    index: int,
    body: ReplaceItemBody,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅老师可修改试卷题目")
    if p.submission_id:
        raise HTTPException(409, "这份练习已提交，禁止修改")
    return replace_question(db, p, index, body, actor_id=user.id)


def replace_question(db, p, index, body, *, actor_id=None):
    items = list(p.items or [])
    if index < 0 or index >= len(items):
        raise HTTPException(422, "题号超出范围")
    if body.expected_revision is not None and body.expected_revision != int(p.revision or 1):
        raise HTTPException(409, "试卷版本已更新，请重新加载后再换题。")
    old = dict(items[index])
    node = db.get(KnowledgeNode, old.get("node"))
    if not node:
        raise HTTPException(422, "原题知识点不存在")
    if node.subject != p.exam.subject or node.stage != p.exam.stage:
        raise HTTPException(422, "替换题目学科或学段不一致")
    tier = body.tier or str(old.get("tier") or "medium")
    if tier not in ("basic", "medium", "hard"):
        tier = "medium"

    paper_stems = {str(it.get("stem", "")).strip() for it in items if it.get("stem")}
    paper_stem_keys = {stem_family(s) for s in paper_stems}
    points = int(old.get("points") or 5)

    # Prefer a fresh family across consecutive clicks. The current paper is always excluded.
    history = old.get("_recent_families")
    recent = [key for key in history[-4:] if isinstance(key, str) and len(key) == 64] if isinstance(history, list) else []
    new_item: dict | None = None
    if body.mode == "renumber":
        if body.tier and body.tier != old.get("tier", tier):
            raise HTTPException(422, "一键改数保留原难度，请用换题调整难度。")
        new_item = _renumber(node, tier, old, paper_stems)
    elif body.mode == "ai_variant":
        if not supports_ai_variant(old):
            raise HTTPException(422, "AI 智能变式支持单选题和数值填空题，已保留原题。")
        tenant = db.get(Tenant, p.exam.tenant_id)
        if tenant is not None and (tenant.ai_execution_mode or "agent_first") == "agent_only":
            from app.services.agent_bridge import selected_agent_info

            _, pref_name, _ = selected_agent_info(tenant)
            raise HTTPException(422, f"当前为「仅用 Agent」模式（目标：{pref_name}），请点击「请 {pref_name} 变式」通过 Agent 通道生成。")
        students = [p.student_id] if isinstance(p, Paper) else []
        signals = _mistake_signals(db, students, node.subject, p.exam.tenant_id)
        try:
            new_item = _ai_item(
                db, node, old, tier, paper_stem_keys, signals.get(node.id, []),
                tenant.vision_base_url if tenant else None, tenant.vision_model if tenant else None,
            )
        except VariantUnavailable as exc:
            raise HTTPException(422, str(exc)) from exc
    elif body.mode == "same_module":
        pool = (
            db.query(KnowledgeNode)
            .filter_by(stage=node.stage, subject=node.subject, module=node.module)
            .all()
        )
        others = [n for n in pool if n.id != node.id]
        random.shuffle(others)
        candidates_nodes = others + [node]
        for target_node in candidates_nodes[:12]:
            if target_node.subject != p.exam.subject:
                continue
            try:
                cand = _generate_single_item(target_node, tier, old, exclude_stems=paper_stems)
            except ValueError:
                continue
            if _is_replacement_compatible(cand, old, paper_stem_keys):
                new_item = cand
                break
        if new_item is None:
            raise HTTPException(422, "该模块在当前条件下暂无更多不重复题目，请更换难度或模式")
    else:
        if body.include_open_bank:
            from app.services.open_bank import inspect_open_bank_status

            ob_st = inspect_open_bank_status(node.stage, node.subject)
            if not ob_st["available"]:
                raise HTTPException(422, ob_st["message"] or "所选外部题包不可用，已拒绝静默替换。")
        # Strictly same_node replacement across all verified same-node pools, avoiding every stem on the paper
        # Relax only the history, oldest first. Never relax the live paper constraint.
        for offset in range(len(recent) + 1):
            blocked = paper_stem_keys.union(recent[offset:])
            new_item = (
                _pick_same_node_replacement(db, p, node, tier, old, paper_stems, blocked, True)
                if body.include_open_bank
                else _pick_same_node_replacement(db, p, node, tier, old, paper_stems, blocked)
            )
            if new_item:
                break
        if new_item is None:
            raise HTTPException(422, f"知识点「{node.name}」暂无其他同题型母题，已保留原题。可调整难度或补充校本题库。")

    opts = (new_item or {}).get("choices") or []
    if len(set(map(choice_identity, opts))) != len(opts):
        raise HTTPException(422, "变式含重复选项，已保留原题")
    if old.get("sub_questions") and not (new_item or {}).get("sub_questions"):
        raise HTTPException(422, "该知识点缺少同题型变式，已保留原题")
    new_item = dict(new_item or old)
    if body.mode != "same_module":
        if body.mode != "renumber":
            recent.append(stem_family(old["stem"]))
        if recent:
            new_item["_recent_families"] = recent[-4:]
        new_item["node"] = node.id
        new_item["code"] = node.code
        new_item["name"] = node.name
        new_item["module"] = node.module
        new_item["book"] = book_of(node)
    new_item["points"] = points
    new_item["tier"] = tier
    if tier == old.get("tier") and old.get("difficulty_p") is not None:
        new_item["difficulty_p"] = old["difficulty_p"]
        if old.get("p") is not None:
            new_item["p"] = old["p"]
    else:
        b_val = _tier_band(tier)
        new_item["p"] = b_val
        new_item["difficulty_p"] = round(min(0.95, max(0.05, b_val / 100.0)), 2)
    for k in ("section", "section_note", "duration_min", "exam_tag"):
        if old.get(k) is not None:
            new_item[k] = old[k]
    if new_item.get("sub_questions"):
        subs = _scale_sub_questions(new_item["sub_questions"], points)
        new_item["sub_questions"] = subs
        if new_item.get("kind") == "manual":
            new_item["rubric"] = [
                {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
                for s in subs
                for r in (s.get("rubric") or [])
            ]
    if old.get("external_id") and new_item.get("external_id") == old.get("external_id") and new_item["stem"] != old["stem"]:
        new_item.pop("external_id", None)
        new_item.pop("source_note", None)
        if new_item.get("figure_svg") == old.get("figure_svg"):
            new_item.pop("figure_svg", None)
    if body.mode == "ai_variant" and isinstance(p, Paper):
        from app.services.agent_bridge import stage_direct_variant
        return stage_direct_variant(db, p, actor_id, index, new_item)
    new_item["slot_id"] = old.get("slot_id") or f"s{index + 1}"
    validate_auto_item_keys([new_item], reject_legacy_defects=True)
    items[index] = new_item
    _commit_with_revision(db, p, items, getattr(body, "expected_revision", None))
    return summary(p, "teacher")


class PaperItemsUpdate(BaseModel):
    items: list[dict] | None = None
    order: list[int] | None = None
    points: dict[str, int] | None = None
    remove: list[int] | None = None
    add: list[dict] | None = None
    expected_revision: int | None = None


@router.put("/papers/{pid}/items")
def update_items(
    pid: int,
    body: PaperItemsUpdate,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid, write=True)
    if role != "teacher":
        raise HTTPException(403, "仅老师可编辑试卷")
    if p.submission_id:
        raise HTTPException(409, "这份练习已提交，禁止修改")
    return revise_questions(db, p, body)


def revise_questions(db, p, body):
    current = [dict(it) for it in (p.items or [])]

    if body.items is not None:
        if len(body.items) < 1 or len(body.items) > 60:
            raise HTTPException(422, "试卷题目数量须在 1~60 题之间")
        new_items: list[dict] = []
        for raw in body.items:
            if not isinstance(raw, dict) or not raw.get("stem") or not raw.get("node"):
                raise HTTPException(422, "题目数据不完整")
            item = dict(raw)
            if "external_id" in item:
                original = next((it for it in current if it.get("external_id") == item["external_id"]), None)
                if not original or any(it.get("external_id") == item["external_id"] for it in new_items):
                    raise HTTPException(422, "新增网络题请使用核题入口")
                item = dict(original, points=item.get("points", original["points"]))
            pts = item.get("points", 5)
            try:
                pts = int(pts)
            except (TypeError, ValueError):
                raise HTTPException(422, "题目分值必须为正整数")
            if pts < 1 or pts > 100:
                raise HTTPException(422, "单题分值须在 1~100 之间")
            item["points"] = pts
            new_items.append(item)
    else:
        new_items = current
        if body.remove:
            for idx in sorted(set(body.remove), reverse=True):
                if idx < 0 or idx >= len(new_items):
                    raise HTTPException(422, "删除题号超出范围")
                new_items.pop(idx)
        if body.order is not None:
            if len(body.order) != len(new_items) or sorted(body.order) != list(range(len(new_items))):
                raise HTTPException(422, "题序必须为 0 到 N-1 的完整排列")
            new_items = [new_items[i] for i in body.order]
        if body.points:
            for k, v in body.points.items():
                try:
                    idx = int(k)
                    pts = int(v)
                except (TypeError, ValueError):
                    raise HTTPException(422, "分值参数格式有误")
                if idx < 0 or idx >= len(new_items) or pts < 1 or pts > 100:
                    raise HTTPException(422, "题号或分值超出范围")
                new_items[idx] = dict(new_items[idx])
                new_items[idx]["points"] = pts
        if body.add:
            for entry in body.add:
                if not isinstance(entry, dict):
                    raise HTTPException(422, "新增题目格式有误")
                node_id = entry.get("node_id") or entry.get("node")
                try:
                    node = db.get(KnowledgeNode, int(node_id)) if node_id else None
                except (TypeError, ValueError):
                    raise HTTPException(422, "新增题目知识点格式不正确")
                if not node or node.subject != p.exam.subject:
                    raise HTTPException(422, "新增题目知识点不存在或学科不符")
                tier = entry.get("tier") or "medium"
                if "external_id" in entry and type(entry.get("points", 5)) is not int:
                    raise HTTPException(422, "单题分值必须为正整数")
                try:
                    pts = int(entry.get("points", 5))
                except (TypeError, ValueError):
                    raise HTTPException(422, "单题分值必须为正整数")
                if pts < 1 or pts > 100:
                    raise HTTPException(422, "单题分值须在 1~100 之间")
                if "external_id" in entry:
                    from app.services.open_bank import insert_reviewed

                    insert_reviewed(new_items, entry, node, p.exam, pts)
                    continue
                like = {
                    "kind": entry.get("kind"),
                    "question_kind": entry.get("question_kind"),
                    "choices": entry.get("choices") or [],
                    "points": pts,
                    "section": entry.get("section"),
                }
                item = _generate_single_item(node, tier, like)
                item["points"] = pts
                if entry.get("section"):
                    item["section"] = entry["section"]
                new_items.append(item)
        if not new_items:
            raise HTTPException(422, "试卷至少保留 1 道题")
        if len(new_items) > 60:
            raise HTTPException(422, "试卷题目数量不能超过 60 题")
        # Ensure each item has an integer points field
        for i, it in enumerate(new_items):
            it = dict(it)
            pts = int(it.get("points", 5) or 5)
            if pts < 1 or pts > 100:
                raise HTTPException(422, "单题分值须在 1~100 之间")
            it["points"] = pts
            new_items[i] = it

    allowed_nodes = {node_id for (node_id,) in db.query(KnowledgeNode.id).filter_by(
        subject=p.exam.subject, stage=p.exam.stage
    )}
    for item in new_items:
        if not isinstance(item.get("node"), int) or item["node"] not in allowed_nodes:
            raise HTTPException(422, "题目知识点必须与试卷学科和学段一致")
        item.setdefault("unit", "")
        item.setdefault("key", "")
        item.setdefault("solution", "")
        item.setdefault("choices", [])
        choices = item.get("choices") or []
        if choices and len(set(map(choice_identity, choices))) != len(choices):
            raise HTTPException(422, "同一道题的选项不能重复")
    validate_auto_item_keys(new_items)
    new_items = align_scores(new_items)
    from app.services.typeset import section_notes

    for i, note in section_notes(new_items).items():
        new_items[i]["section_note"] = note
    _commit_with_revision(db, p, new_items, getattr(body, "expected_revision", None))
    return summary(p, "teacher")


@router.get("/papers/{pid}/spec.xlsx")
def export_spec_xlsx(
    pid: int,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid)
    if role != "teacher":
        raise HTTPException(403, "仅老师可导出双向细目表")
    return specification(db, p)


def specification(db, p):
    items = list(p.items or [])
    node_by_id = {n.id: n for n in db.query(KnowledgeNode).filter(KnowledgeNode.id.in_([it.get("node") for it in items if it.get("node")]))}
    wb = Workbook()
    ws = wb.active
    ws.title = "逐题细目表"
    bold = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="0F766E")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws.merge_cells("A1:H1")
    ws["A1"] = f"双向细目表 · {p.exam.title}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A1"].alignment = Alignment(horizontal="center")
    headers = ["题号", "大题", "题型", "模块", "知识点", "核心素养", "难度系数", "分值"]
    ws.append([])
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=3, column=c)
        cell.font = bold
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    total_score = 0
    module_stat: dict[str, dict] = defaultdict(lambda: {"count": 0, "score": 0, "diff": []})
    tier_stat: dict[str, dict] = defaultdict(lambda: {"count": 0, "score": 0, "diff": []})
    tier_label = {"basic": "基础题", "medium": "中档题", "hard": "压轴题"}

    for i, it in enumerate(items, 1):
        node = node_by_id.get(it.get("node"))
        module = it.get("module") or (node.module if node else "")
        kp = f"{it.get('code', node.code if node else '')} {it.get('name', node.name if node else '')}".strip()
        tags = it.get("competency_tags") or []
        diff = _difficulty_of(it)
        pts = int(it.get("points", 5) or 5)
        total_score += pts
        row = [
            i,
            it.get("section") or "",
            _qtype_of(it),
            module,
            kp,
            "、".join(map(str, tags)) if tags else "—",
            diff,
            pts,
        ]
        ws.append(row)
        r = ws.max_row
        for c in range(1, 9):
            ws.cell(row=r, column=c).border = border
            ws.cell(row=r, column=c).alignment = Alignment(vertical="center", wrap_text=(c in (2, 5, 6)))
        module_stat[module]["count"] += 1
        module_stat[module]["score"] += pts
        module_stat[module]["diff"].append(diff)
        tier = str(it.get("tier") or "medium")
        if tier not in tier_label:
            tier = "medium"
        tier_stat[tier]["count"] += 1
        tier_stat[tier]["score"] += pts
        tier_stat[tier]["diff"].append(diff)

    footer_row = ws.max_row + 1
    ws.cell(row=footer_row, column=1, value="合计")
    ws.cell(row=footer_row, column=2, value=f"共 {len(items)} 题")
    ws.cell(row=footer_row, column=4, value="总分")
    ws.cell(row=footer_row, column=7, value="平均难度")
    avg_diff = round(sum(_difficulty_of(it) for it in items) / len(items), 3) if items else 0
    ws.cell(row=footer_row, column=8, value=total_score)
    ws.cell(row=footer_row, column=7, value=avg_diff)
    for c in range(1, 9):
        ws.cell(row=footer_row, column=c).font = Font(bold=True)
        ws.cell(row=footer_row, column=c).border = border
    widths = [7, 22, 16, 16, 34, 22, 11, 8]
    for idx, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = w

    # ---- Sheet 2: 模块分值占比与难度梯度汇总 ----
    ws2 = wb.create_sheet("模块与难度汇总")
    ws2.merge_cells("A1:E1")
    ws2["A1"] = "模块分值占比与难度梯度汇总"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A1"].alignment = Alignment(horizontal="center")
    ws2["A2"] = "试卷总分"
    ws2["B2"] = total_score
    ws2["C2"] = f"共 {len(items)} 题"

    ws2.append([])
    ws2.append(["模块", "题数", "总分", "分值占比", "平均难度系数"])
    r0 = ws2.max_row
    for c in range(1, 6):
        cell = ws2.cell(row=r0, column=c)
        cell.font = bold
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = border
    mod_start = ws2.max_row + 1
    for mod, st in sorted(module_stat.items(), key=lambda kv: -kv[1]["score"]):
        avg_d = round(sum(st["diff"]) / len(st["diff"]), 3) if st["diff"] else 0
        ws2.append([mod or "未分模块", st["count"], st["score"], round(st["score"] / total_score, 4) if total_score else 0, avg_d])
        rr = ws2.max_row
        ws2.cell(row=rr, column=4).number_format = "0.0%"
        for c in range(1, 6):
            ws2.cell(row=rr, column=c).border = border
    mod_end = ws2.max_row
    ws2.append(["合计", f"=SUM(B{mod_start}:B{mod_end})", f"=SUM(C{mod_start}:C{mod_end})", f"=SUM(D{mod_start}:D{mod_end})", ""])
    tr = ws2.max_row
    for c in range(1, 6):
        ws2.cell(row=tr, column=c).font = Font(bold=True)
        ws2.cell(row=tr, column=c).border = border
    ws2.cell(row=tr, column=4).number_format = "0.0%"

    ws2.append([])
    ws2.append(["难度梯度", "题数", "总分", "分值占比", "平均难度系数"])
    h2 = ws2.max_row
    for c in range(1, 6):
        cell = ws2.cell(row=h2, column=c)
        cell.font = bold
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = border
    tier_start = ws2.max_row + 1
    for tier in ("basic", "medium", "hard"):
        st = tier_stat.get(tier, {"count": 0, "score": 0, "diff": []})
        avg_d = round(sum(st["diff"]) / len(st["diff"]), 3) if st["diff"] else 0
        ws2.append([tier_label[tier], st["count"], st["score"], round(st["score"] / total_score, 4) if total_score else 0, avg_d])
        rr = ws2.max_row
        ws2.cell(row=rr, column=4).number_format = "0.0%"
        for c in range(1, 6):
            ws2.cell(row=rr, column=c).border = border
    tier_end = ws2.max_row
    ws2.append(["合计", f"=SUM(B{tier_start}:B{tier_end})", f"=SUM(C{tier_start}:C{tier_end})", f"=SUM(D{tier_start}:D{tier_end})", ""])
    tr2 = ws2.max_row
    for c in range(1, 6):
        ws2.cell(row=tr2, column=c).font = Font(bold=True)
        ws2.cell(row=tr2, column=c).border = border
    ws2.cell(row=tr2, column=4).number_format = "0.0%"
    for idx, w in enumerate([22, 10, 10, 12, 16], 1):
        ws2.column_dimensions[get_column_letter(idx)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = quote(f"双向细目表-{p.id}.xlsx")
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=paper_spec.xlsx; filename*=UTF-8''{filename}"},
    )


def grade(
    db,
    p,
    user,
    answers,
    confidence=None,
    image=None,
    *,
    role="student",
    pages=None,
    commit=True,
    hints_used=None,
    force_review_reason: str | None = None,
    expected_revision: int | None = None,
    expected_manifest_version: str | None = None,
):
    if len(answers) != len(p.items):
        raise HTTPException(422, "答案数量不符")
    grading_items = prepare_persisted_items(p.items)
    manual = any(i.get("kind") == "manual" for i in grading_items)
    unreviewed_external = any(needs_approval(i) for i in grading_items)
    if p.submission_id:
        raise HTTPException(409, "这份练习已提交")
    if any(
        len(a) > (3000 if i.get("kind") == "manual" else 600 if i.get("kind") == "multi_blank" else 240)
        for i, a in zip(grading_items, answers)
    ):
        raise HTTPException(422, "答案过长")
    total = p.total_score
    scores = [round(total * i / len(answers), 2) for i in range(len(answers) + 1)]
    review_reasons: list[str] = []
    if unreviewed_external:
        review_reasons.append("本卷含未经教师核准的外部/Agent 题目，已转入待复核队列，确认后才计入正式掌握度。")
    if force_review_reason:
        review_reasons.append(force_review_reason)
    corrupt_reasons = {
        idx: reason
        for idx, it in enumerate(grading_items)
        for reason in (find_corrupt_auto_item_reason(it),)
        if reason
    }
    if corrupt_reasons:
        nums = "、".join(f"第 {idx + 1} 题" for idx in sorted(corrupt_reasons))
        review_reasons.append(f"本卷 {nums} 存在历史参考答案异常或缺失，已转入待复核队列，确认后才计入正式掌握度。")
    needs_review_overall = bool(
        manual
        or unreviewed_external
        or corrupt_reasons
        or force_review_reason
        or (confidence and min(confidence) < 0.8)
    )
    lock_rev = expected_revision if expected_revision is not None else int(getattr(p, "revision", 1) or 1)
    lock_mv = expected_manifest_version if expected_manifest_version is not None else getattr(p, "manifest_version", None)
    sub = ExamSubmission(
        tenant_id=p.exam.tenant_id,
        exam_id=p.exam_id,
        student_id=p.student_id,
        uploaded_by=user.id,
        uploader_role="teacher" if image else role,
        raw_images=pages or [],
        total_max=total,
        status="review_needed" if needs_review_overall else "confirmed",
        parser_provider="OMR" if image else "rubric" if manual else "local",
        total_obtained=0,
        ai_summary=" ".join(review_reasons) if review_reasons else None,
    )
    db.add(sub)
    db.flush()
    where_lock = [
        Paper.id == p.id,
        Paper.submission_id.is_(None),
        Paper.revision == lock_rev,
    ]
    if lock_mv:
        where_lock.append(Paper.manifest_version == lock_mv)
    if not db.query(Paper).filter(*where_lock).update({"submission_id": sub.id}, synchronize_session=False):
        db.rollback()
        fresh = db.get(Paper, p.id)
        if fresh is not None and fresh.submission_id is not None:
            raise HTTPException(409, "这份练习已提交")
        raise HTTPException(
            409,
            "交卷过程中试卷已被教师修订，已保留你的作答，请刷新试卷核对题序后再提交",
        )
    if image:
        path = get_settings().upload_path / f"tenant_{sub.tenant_id}" / "omr" / (p.token + ".jpg")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image)
        sub.raw_images = ["/uploads/" + path.relative_to(get_settings().upload_path).as_posix()]
    for i, (item, answer) in enumerate(zip(grading_items, answers)):
        human = item.get("kind") == "manual"
        points = item.get("points", round(scores[i + 1] - scores[i], 2))
        corrupt_reason = corrupt_reasons.get(i)
        needs_review = human or bool(corrupt_reason)
        grade_reason_code: str | None = None
        if human:
            ok, error, err_type, earned = False, "等待老师按步骤评分", "待阅卷", 0.0
            grade_detail = None
        elif corrupt_reason:
            ok, error, err_type, earned = False, corrupt_reason, "待阅卷", 0.0
            grade_detail = None
            grade_reason_code = "legacy_value_mismatch" if find_legacy_defect_reason(item) else "invalid_key"
            sub.status = "review_needed"
        else:
            grade_result = evaluate_score(item, answer, max_points=points, subject=p.exam.subject)
            ok, error = grade_result["correct"], grade_result.get("error")
            err_type = grade_result.get("error_type")
            earned = grade_result["score"]
            grade_detail = grade_result.get("details")
            grade_reason_code = grade_result.get("reason_code")
            needs_review = bool(grade_result.get("needs_review"))
            if needs_review:
                sub.status = "review_needed"
        stem = item["stem"] + (f"（单位 {item.get('unit')}）" if item.get("kind") and item.get("unit") else "")
        sub_text = " ".join(
            f"{s.get('label', '')} {s.get('prompt', '')}".strip() for s in (item.get("sub_questions") or [])
        )
        base_expl = "" if corrupt_reason else explanation(item)
        diag_note = f"【自动判分诊断】{error}　" if (not human and not corrupt_reason and not ok and error) else ""
        if corrupt_reason:
            q_analysis = None
            q_meta = {
                "rule_version": GRADING_RULE_VERSION,
                "assessment": "suspect",
                "reason_code": grade_reason_code or "invalid_key",
                "reason_detail": corrupt_reason,
                "answer_state": "withheld",
                "effective_feedback": None,
                "original_score": 0.0,
            }
        elif human:
            q_analysis = base_expl or None
            q_meta = {
                "rule_version": GRADING_RULE_VERSION,
                "assessment": "normal",
                "reason_code": None,
                "reason_detail": None,
                "answer_state": "usable",
                "effective_feedback": None,
            }
        elif needs_review:
            q_analysis = base_expl or None
            q_meta = {
                "rule_version": GRADING_RULE_VERSION,
                "assessment": "suspect",
                "reason_code": grade_reason_code or "needs_review",
                "reason_detail": error or "本题答案存在歧义，需要教师人工复核",
                "answer_state": "usable",
                "effective_feedback": None,
                "original_score": round(float(earned), 2),
            }
        else:
            q_analysis = (diag_note + base_expl).strip() or None
            q_meta = {
                "rule_version": GRADING_RULE_VERSION,
                "assessment": "normal",
                "reason_code": None if ok else grade_reason_code,
                "reason_detail": None if ok else error,
                "answer_state": "usable",
                "effective_feedback": None,
            }
        from app.services.question_catalog import family_id_of

        qr = QuestionRecord(
            submission_id=sub.id,
            order_index=i + 1,
            question_no=str(i + 1),
            question_type="calculation" if human else "choice" if item["choices"] else "fill",
            stem_latex=stem + (" " + sub_text if sub_text else "") + "  " + "   ".join(
                f"{a}. {v}" for a, v in zip("ABCD", item["choices"])
            ),
            student_answer_summary=answer,
            max_score=points,
            obtained_score=round(float(earned), 2),
            is_correct=ok,
            error_type=None if ok else err_type,
            ai_analysis=q_analysis,
            confidence=0 if needs_review else confidence[i] if confidence else 1,
            family_id=str(item.get("family_id") or family_id_of(item)),
            slot_id=str(item.get("slot_id") or f"s{i + 1}"),
            hint_used=bool(hints_used[i]) if hints_used and i < len(hints_used) else False,
            grading_meta=q_meta,
        )
        qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=item["node"]))
        if human:
            qr.evidence = Evidence(
                hits=[dict(**step, status="pending", score=0, evidence="") for step in item["rubric"]]
            )
        elif grade_detail:
            qr.evidence = Evidence(
                page=1,
                hits=[
                    {
                        "name": (
                            str(d.get("label") or "").strip()
                            if str(d.get("label") or "").strip() and "$" not in str(d.get("label") or "")
                            else f"第 {idx_d} 空"
                        ),
                        "prompt": str(d.get("prompt") or "").strip(),
                        "points": d.get("max_score", 0),
                        "status": d["status"],
                        "score": d["score"],
                        "evidence": "" if d["status"] == "hit" else f"作答：{d.get('answer', '')}；{d.get('error') or ''}",
                        "evidence_source": "auto",
                    }
                    for idx_d, d in enumerate(grade_detail, 1)
                ],
            )
        if image:
            total_items = len(grading_items)
            pts = omr.centers(i, total=total_items)
            y = pts[0][1]
            x1_px = max(40, pts[0][0] - 90) if total_items > 20 else 80
            x2_px = min(omr.W - 40, pts[-1][0] + 45)
            qr.evidence = Evidence(
                page=1,
                box=[int(x1_px * 1000 / omr.W), int((y - 27) * 1000 / omr.H), int(x2_px * 1000 / omr.W), int((y + 27) * 1000 / omr.H)],
                hits=[],
            )
        db.add(qr)
        sub.total_obtained += qr.obtained_score
    sub.total_obtained = round(sub.total_obtained, 2)
    db.flush()
    recompute_student_mastery(db, p.student, p.exam.subject, commit=commit)
    return _serialize_submission(sub, role=role, db=db)


class Answers(BaseModel):
    answers: list[str] = Field(max_length=60)
    hints_used: list[bool] | None = Field(default=None, max_length=60)
    expected_revision: int | None = Field(default=None, ge=1)
    manifest_version: str | None = Field(default=None, max_length=64)
    slot_ids: list[str] | None = Field(default=None, max_length=60)


def validate_submission_version(p: Paper, payload: Answers) -> str | None:
    """Verify paper revision / manifest_version / slot_ids before grading.

    Raises 409 Conflict whenever client version metadata disagrees with the live paper
    (preventing silently misgraded answers after teacher reordering/editing).
    For legacy clients omitting all version fields on a modified paper (revision > 1),
    returns a force_review_reason so the submission is routed to review_needed instead of auto-confirmed.
    """
    from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

    cur_rev = int(getattr(p, "revision", 1) or 1)
    live_items = list(p.items or [])
    cur_mv = p.manifest_version or compute_manifest_version(
        ensure_item_identities(live_items),
        title=p.exam.title,
        stage=p.exam.stage,
        subject=p.exam.subject,
    )
    cur_slots = [str(it.get("slot_id") or f"s{i + 1}") for i, it in enumerate(live_items)]
    has_version_meta = (
        payload.expected_revision is not None
        or bool(payload.manifest_version)
    )
    if payload.expected_revision is not None and payload.expected_revision != cur_rev:
        raise HTTPException(
            409,
            f"试卷已更新至第 {cur_rev} 版（你打开时为第 {payload.expected_revision} 版），已保留作答，请刷新试卷核对题序后再提交",
        )
    if payload.manifest_version and payload.manifest_version != cur_mv:
        raise HTTPException(
            409,
            "试卷题目或顺序已被教师修订，已保留你的作答，请刷新试卷核对题号后再提交",
        )
    if payload.slot_ids is not None and list(payload.slot_ids) != cur_slots:
        raise HTTPException(
            409,
            "试卷题序已调整，已保留你的作答，请刷新试卷核对题号后再提交",
        )
    if not has_version_meta and cur_rev > 1:
        return f"交卷请求未携带试卷版本号且该卷已修订至第 {cur_rev} 版，已转入待复核队列，请核对题序后确认。"
    return None


@router.post("/papers/{pid}/submit")
def submit(
    pid: int,
    payload: Answers,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid, True)
    if role != "student":
        raise HTTPException(403, "请使用本人学生账号作答")
    if any(not a.strip() for a in payload.answers):
        raise HTTPException(422, "请完成所有题目后再提交")
    force_review = validate_submission_version(p, payload)
    return grade(
        db,
        p,
        user,
        payload.answers,
        hints_used=payload.hints_used,
        force_review_reason=force_review,
        expected_revision=payload.expected_revision if payload.expected_revision is not None else int(getattr(p, "revision", 1) or 1),
        expected_manifest_version=payload.manifest_version or getattr(p, "manifest_version", None),
    )


@router.post("/omr")
def batch(
    files: list[UploadFile] = File(...),
    ctx=Depends(get_active_teacher_tenant),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if len(files) > 100 or sum(f.size or 0 for f in files) > 150_000_000:
        raise HTTPException(413, "最多 100 份、150 MB")
    tenant_id = ctx[0].id
    data = [(f.filename, f.file.read()) for f in files]
    bind = db.get_bind()

    def stream():
        from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

        with ThreadPoolExecutor(max_workers=4) as pool, Session(bind, autoflush=False) as db:
            jobs = {pool.submit(omr.scan_aligned_versioned, raw): name for name, raw in data}
            for job in as_completed(jobs):
                try:
                    token, card_mv, aligned, img = job.result()
                    p = db.query(Paper).filter_by(token=token).first()
                    if not p or not omr.supports_card(p.items) or p.exam.tenant_id != tenant_id:
                        raise ValueError("卷号不匹配")
                    access(db, user, tenant_id, p.id, True)
                    omr_force_review: str | None = None
                    if card_mv:
                        cur_mv = p.manifest_version or compute_manifest_version(
                            ensure_item_identities(list(p.items or [])),
                            title=p.exam.title,
                            stage=p.exam.stage,
                            subject=p.exam.subject,
                        )
                        if card_mv != cur_mv:
                            raise ValueError("题卡版本与当前试卷不一致，已阻止自动确认，请核对最新印前版本后重扫")
                    elif int(getattr(p, "revision", 1) or 1) > 1:
                        omr_force_review = "旧版无版本码答题卡遇到已修订试卷，已转入待复核队列，请人工核对题序后确认。"
                    n = len(p.items)
                    multi_indices = {
                        idx
                        for idx, it in enumerate(p.items)
                        if it.get("question_kind") == "multi_choice" or len(str(it.get("key") or "").strip()) > 1
                    }
                    answers, conf = omr.read_bubbles(aligned, total=n, multi_choice_indices=multi_indices)
                    sub = grade(
                        db,
                        p,
                        user,
                        answers[:n],
                        conf[:n],
                        img,
                        force_review_reason=omr_force_review,
                        expected_revision=int(getattr(p, "revision", 1) or 1),
                        expected_manifest_version=card_mv or getattr(p, "manifest_version", None),
                    )
                    msg = f"{sub.student_name} · {sub.total_obtained}/{sub.total_max} · " + (
                        "待复核" if sub.status == "review_needed" else "已批改"
                    )
                except Exception as exc:
                    db.rollback()
                    msg = (
                        exc.detail
                        if isinstance(exc, HTTPException)
                        else str(exc)
                        if isinstance(exc, ValueError)
                        else "读取失败"
                    )
                yield "data: " + json.dumps({"file": jobs[job], "message": msg}) + "\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@router.get("/analytics/exams/{exam_id}")
def paper_stats(exam_id: int, ctx=Depends(get_active_teacher_tenant), db: Session = Depends(get_db)):
    from app.services.paper_snapshot import class_item_statistics

    exam = db.get(Exam, exam_id)
    if not exam or exam.tenant_id != ctx[0].id or exam.source_mode not in ("class", "custom", "tiers", "personal"):
        raise HTTPException(404, "请选择同一份整班试卷")
    ids = select(Student.id).where(allowed(db, ctx[1], exam.subject, active=False))
    return class_item_statistics(db, exam, ids)
