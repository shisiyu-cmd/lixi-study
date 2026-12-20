import io
import json
import random
import secrets
import statistics
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, object_session

from app.api.deps import allowed, assert_student_access, get_active_teacher_tenant, get_current_user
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
)
from app.services.diagrams import build_question_figure, resolve_figure_spec
from app.models.learning import Enrollment, Evidence, Paper, PaperDraft, Publication
from app.schemas.schemas import StageType, SubjectType
from app.services import omr
from app.services.grading import evaluate, evaluate_score, explanation
from app.services.ai_variant import generate_verified_ai_variant
from app.services.catalog import lookup, catalog
from app.services.tiered_bank import EXAM_BLUEPRINTS
from app.services.variants import _scale_sub_questions, choice_identity, ensure_section_slots, generate, inject_innovation_items, plan
from app.services.diagnosis.engine import recompute_student_mastery
from app.seeds.knowledge_graph import SUBJECT_LABELS

router = APIRouter(prefix="/api/v1")


@router.get("/catalog")
def search(subject: SubjectType, stage: StageType, book: int = 6, q: str = "", db: Session = Depends(get_db)):
    return lookup(db, stage, subject, book, q)


class Blueprint(BaseModel):
    subject: SubjectType
    mode: Literal["single", "class", "tiers", "personal"] = "single"
    student_id: int | None = None
    classroom_id: int | None = None
    count: int = Field(default=3, ge=1, le=30)
    target: int = Field(default=65, ge=35, le=90)
    book: int = Field(default=6, ge=1, le=6)
    node_id: int | None = None
    choice: bool = False
    total: int | None = Field(default=None, ge=1, le=200)
    blueprint: str | None = None
    paper_format: Literal["auto", "all_choice", "all_blank", "all_essay", "exam_mix", "custom_mix"] = "auto"
    choice_count: int | None = Field(default=None, ge=0, le=30)
    blank_count: int | None = Field(default=None, ge=0, le=30)
    essay_count: int | None = Field(default=None, ge=0, le=20)
    use_ai_variants: bool = False
    include_innovation: bool = False
    innovation_ratio: float = Field(default=0.0, ge=0.0, le=0.5)


from app.api.paper_helpers import _QTYPE_LABELS, _difficulty_of, _public_item, _qtype_of, _tier_band


def summary(p, role):
    draft = isinstance(p, PaperDraft)
    show = role == "teacher" or p.submission_id
    db = object_session(p)
    meta = db.get(Publication, p.exam_id) if p.exam.source_mode == "custom" else None
    return dict(
        id=p.id,
        exam=p.exam_id,
        title=p.exam.title,
        mode=p.exam.source_mode,
        name="未派发" if draft else p.student.name,
        student_id=None if draft else p.student_id,
        subject=p.exam.subject,
        stage=p.exam.stage,
        submission=p.submission_id,
        choice=all(i["choices"] for i in p.items) and all(i.get("question_kind") != "multi_choice" for i in p.items),
        due=meta.due if meta else None,
        status="draft" if draft else (db.get(ExamSubmission, p.submission_id).status if p.submission_id else "open"),
        total=p.total_score,
        items=[_public_item(item, show) for item in p.items],
    )


def access(db, user, tid, pid, write=False):
    p = db.get(Paper, pid)
    if not p:
        raise HTTPException(404, "试卷不存在")
    _, role = assert_student_access(db, user, p.student_id, tid, p.exam.subject, write=write)
    return p, role


def prepare_structure(b: Blueprint):
    bp_map = {item["id"]: item for item in EXAM_BLUEPRINTS}
    bp = bp_map.get(b.blueprint) if b.blueprint else None
    slots: list[str] | None = None
    if bp:
        b.count = bp["count"]
        b.target = bp["target_p"]
        b.total = bp["total_score"]
        b.choice = bp["choice"]
        b.paper_format = bp.get("paper_format", "exam_mix")
        if b.choice_count is None and b.blank_count is None and b.essay_count is None:
            b.choice_count = bp.get("choice_count", 0)
            b.blank_count = bp.get("blank_count", 0)
            b.essay_count = bp.get("essay_count", 0)

    if b.paper_format == "all_choice":
        b.choice = True
        slots = ["choice"] * b.count
    elif b.paper_format == "all_blank":
        b.choice = False
        slots = ["blank"] * b.count
    elif b.paper_format == "all_essay":
        b.choice = False
        slots = ["essay"] * b.count
    elif b.paper_format in ("exam_mix", "custom_mix"):
        cc = b.choice_count or 0
        bc = b.blank_count or 0
        ec = b.essay_count or 0
        if cc + bc + ec == 0:
            # Default balanced Zhongkao/Gaokao ratio based on count
            ec = max(1, b.count // 4)
            bc = max(1, b.count // 4)
            cc = max(0, b.count - ec - bc)
        total_mix = cc + bc + ec
        if total_mix < 1 or total_mix > 30:
            raise HTTPException(422, "自定义题型总数须在 1~30 题之间")
        b.count = total_mix
        b.choice = ec == 0 and bc == 0 and cc > 0
        slots = ["choice"] * cc + ["blank"] * bc + ["essay"] * ec
    return bp, slots


def paper_details(b, bp, slots):
    fmt_label = {
        "all_choice": "全选择",
        "all_blank": "全填空",
        "all_essay": "全解答大题",
        "exam_mix": bp["name"].split("·")[-1].strip() if bp else "中高考模范卷",
        "custom_mix": "自定义配比卷",
    }.get(b.paper_format, "")
    base_title = (
        SUBJECT_LABELS[b.subject]
        + {"single": "专项练习", "class": "全班重测", "tiers": "分层练习", "personal": "个性化练习"}[b.mode]
    )
    title = f"{base_title} · {fmt_label}" if fmt_label else base_title
    default_total = (
        b.total
        if b.total
        else (
            sum({"choice": 5, "blank": 5, "essay": 12}.get(s, 5) for s in slots)
            if slots
            else 5 * b.count
        )
    )
    return title, default_total


def build_items(db, b, bp, slots, pool, stage, target, default_total, weights, *, allow_ai, student_ids):
    try:
        mod_weights = bp.get("module_weights") if bp else None
        sec_specs = bp.get("sections") if bp else None
        dur_min = bp.get("duration_min") if bp else None
        ex_tag = bp.get("exam_tag") if bp else None
        selection = plan(
            pool,
            b.count,
            target,
            weights,
            module_weights=mod_weights,
        )
        selection = ensure_section_slots(selection, pool, sec_specs)
        generated_items = generate(
            selection,
            target,
            b.choice,
            slots=slots,
            total_score=default_total,
            section_specs=sec_specs,
            duration_min=dur_min,
            exam_tag=ex_tag,
        )
        inn_only = bool(bp and bp.get("innovation_only"))
        eff_inn_ratio = b.innovation_ratio if b.innovation_ratio > 0 else (0.2 if b.include_innovation else 0.0)
        if inn_only or eff_inn_ratio > 0:
            generated_items = inject_innovation_items(
                generated_items,
                pool,
                stage,
                b.subject,
                innovation_ratio=eff_inn_ratio,
                innovation_only=inn_only,
            )
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if b.use_ai_variants and allow_ai:
        # Collect direct mistake signals from grading engine to plant targeted traps in up to 3 core items
        sig_by_node: dict[int, list[str]] = defaultdict(list)
        recent_wrong = (
            db.query(QuestionRecord)
            .join(ExamSubmission, QuestionRecord.submission_id == ExamSubmission.id)
            .join(Exam, ExamSubmission.exam_id == Exam.id)
            .options(joinedload(QuestionRecord.knowledge_links), joinedload(QuestionRecord.evidence))
            .filter(
                ExamSubmission.student_id.in_(student_ids),
                Exam.subject == b.subject,
                QuestionRecord.is_correct.is_(False),
            )
            .order_by(QuestionRecord.id.desc())
            .limit(40)
            .all()
        )
        for rq in recent_wrong:
            sigs = []
            if rq.error_type:
                sigs.append(f"易错类型：{rq.error_type}")
            if rq.evidence and rq.evidence.hits:
                for h in rq.evidence.hits:
                    if h.get("status") in ("miss", "partial") and h.get("name"):
                        sigs.append(f"漏写步骤：{h['name']}")
            for lnk in rq.knowledge_links:
                sig_by_node[lnk.knowledge_node_id].extend(sigs)
        node_by_id = {n.id: n for n in pool}
        ai_budget = 3
        for idx_item, it in enumerate(generated_items):
            if ai_budget <= 0:
                break
            nd = node_by_id.get(it["node"])
            if not nd or it.get("sub_questions") or it.get("question_kind") == "multi_choice":
                continue
            is_ch = bool(it.get("choices"))
            is_es = it.get("kind") == "manual"
            ai_tier = "hard" if it.get("tier") == "hard" or is_es else "medium"
            ai_var = generate_verified_ai_variant(
                db, nd, tier=ai_tier, choice=is_ch, mistake_signals=sig_by_node.get(nd.id, [])
            )
            opts = ai_var.get("choices") or []
            if is_ch and (len(opts) != 4 or len(set(map(choice_identity, opts))) != 4):
                continue
            if ai_var.get("provider", "").startswith("ai-verified"):
                it["stem"] = ai_var["stem"]
                it["solution"] = ai_var["solution"]
                it["unit"] = ai_var["unit"]
                it["provider"] = ai_var["provider"]
                it["sandbox_checks"] = ai_var.get("sandbox_checks", [])
                if is_ch and ai_var.get("choices"):
                    it["choices"] = ai_var["choices"]
                    it["key"] = ai_var["key"]
                elif not is_es:
                    it["key"] = ai_var["key"]
                if ai_var.get("rubric"):
                    it["rubric"] = ai_var["rubric"]
                if ai_var.get("figure_svg"):
                    it["figure_svg"] = ai_var["figure_svg"]
                    it["figure_caption"] = ai_var.get("figure_caption", "")
            ai_budget -= 1
    return generated_items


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
        if role != "teacher" and (b.count > (3 if role == "student" else 5) or b.total or b.choice or slots):
            raise HTTPException(403, "家庭端仅可生成个人巩固小卷")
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
    pool = catalog(db, st.stage, b.subject, b.book)
    if b.node_id:
        pool = [n for n in pool if n.id == b.node_id]
    if not pool:
        raise HTTPException(422, "当前进度内暂无该知识点母题")
    stats = defaultdict(dict)
    for snap in db.query(StudentMasterySnapshot).filter(
        StudentMasterySnapshot.subject == b.subject,
        StudentMasterySnapshot.student_id.in_([s.id for s in students]),
    ):
        stats[snap.student_id][snap.knowledge_node_id] = int(100 - snap.mastery_score)
    weights = {
        n.id: round(statistics.mean(s.get(n.id, 0) for s in stats.values())) if stats else 0 for n in pool
    }
    title, default_total = paper_details(b, bp, slots)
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
    cache = {}
    papers = []
    for s in students:
        target = b.target
        if b.mode == "tiers":
            loss = statistics.mean(stats[s.id].values()) if stats[s.id] else 35
            target = 45 if loss <= 20 else 80 if loss >= 45 else 65
        if target not in cache or b.mode == "personal":
            generated_items = build_items(
                db, b, bp, slots, pool, st.stage, target, default_total,
                stats[s.id] if b.mode == "personal" else weights,
                allow_ai=role == "teacher",
                student_ids=[s.id] if b.mode in ("single", "personal") else [x.id for x in students],
            )
            cache[target] = generated_items
        p = Paper(student_id=s.id, exam_id=exam.id, items=cache[target], token=secrets.token_hex(12))
        db.add(p)
        papers.append(p)
    db.commit()
    return [summary(p, role) for p in papers]


@router.get("/papers")
def papers(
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
    return [summary(p, role) for p in q.order_by(Paper.id.desc()).limit(1000)]


@router.get("/papers/{pid}")
def detail(
    pid: int, user=Depends(get_current_user), tid: int | None = tenant_header, db: Session = Depends(get_db)
):
    p, role = access(db, user, tid, pid)
    return summary(p, role)


@router.get("/papers/{pid}/pdf/{kind}")
def download(
    pid: int,
    kind: Literal["student", "key", "card", "sheet", "zip", "word", "answers"],
    layout: Literal["a4_single", "a4_double", "a3_double"] | None = None,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid)
    if role != "teacher" and kind not in ("student", "word"):
        raise HTTPException(403, "仅老师可下载解析和答题卡")
    sid = db.get(Enrollment, p.student_id).sid
    if kind == "sheet":
        return Response(omr.sheet_pdf(p, sid), media_type="application/pdf")
    if kind in ("word", "answers"):
        return Response(
            omr.word(p, sid, kind == "answers", layout=layout or "a4_double"),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    if kind == "card" and not all(q["choices"] for q in p.items):
        raise HTTPException(422, "仅全单选试卷支持答题卡")
    if kind == "zip":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for item in db.query(Paper).filter_by(exam_id=p.exam_id):
                access(db, user, tid, item.id)
                sid = db.get(Enrollment, item.student_id).sid
                for part in (
                    ["student", "key", "card"]
                    if all(q["choices"] for q in item.items)
                    else ["student", "key"]
                ):
                    z.writestr(f"{sid}-{item.id}-{part}.pdf", omr.pdf(item, sid, part))
        return Response(buf.getvalue(), media_type="application/zip")
    return Response(omr.pdf(p, sid, kind, layout=layout or "a4_single"), media_type="application/pdf")


def _generate_single_item(node: KnowledgeNode, tier: str | None, like: dict) -> dict:
    """Generate one replacement item matching the old item's题型/分值 as closely as possible."""
    band = _tier_band(tier)
    points = int(like.get("points") or 5)
    qk = like.get("question_kind")
    is_mc = qk == "multi_choice"
    is_exp = qk == "experiment" or like.get("kind") == "multi_blank"
    is_essay = like.get("kind") == "manual" or qk == "essay_multi_part"
    is_text = like.get("kind") == "text"

    if is_mc:
        sec = [{"slot": "choice", "title": "多项选择与综合辨析", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, True, total_score=points, section_specs=sec)[0]
    elif is_exp:
        sec = [{"slot": "blank", "title": "实验探究题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec)[0]
    elif is_essay:
        sec = [{"slot": "essay", "title": "解答题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec)[0]
    elif tier != "basic" and is_text:
        sec = [{"slot": "blank", "title": "填空题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec)[0]
    elif like.get("choices") and not is_mc:
        item = generate([(node, band)], band, True)[0]
        item["kind"] = "choice"
    else:
        item = generate([(node, band)], band, False)[0]
        if not is_text:
            item["kind"] = "number"
    item["points"] = points
    if tier:
        item["tier"] = tier
    if not item.get("kind"):
        item["kind"] = "number"
    for k in ("section", "section_note", "duration_min", "exam_tag"):
        if like.get(k) is not None:
            item[k] = like[k]
    return item


class ReplaceItemBody(BaseModel):
    mode: Literal["same_node", "same_module", "ai_variant"] = "same_node"
    tier: Literal["basic", "medium", "hard"] | None = None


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
    return replace_question(db, p, index, body)


def replace_question(db, p, index, body):
    items = list(p.items or [])
    if index < 0 or index >= len(items):
        raise HTTPException(422, "题号超出范围")
    old = dict(items[index])
    node = db.get(KnowledgeNode, old.get("node"))
    if not node:
        raise HTTPException(422, "原题知识点不存在")
    tier = body.tier or str(old.get("tier") or "medium")
    if tier not in ("basic", "medium", "hard"):
        tier = "medium"

    new_item: dict | None = None
    if body.mode == "ai_variant" and not old.get("sub_questions") and old.get("question_kind") not in ("multi_choice", "experiment") and old.get("kind") != "multi_blank":
        ai = generate_verified_ai_variant(
            db,
            node,
            tier=tier,
            choice=bool(old.get("choices")) and old.get("question_kind") != "multi_choice",
        )
        cand = dict(old)
        for key in ("stem", "solution", "unit", "rubric", "provider", "verified", "sandbox_checks", "sandbox_attempts"):
            if key in ai:
                cand[key] = ai[key]
        if old.get("choices"):
            cand["choices"] = list(ai.get("choices") or old.get("choices") or [])
            cand["key"] = ai.get("key", old.get("key", ""))
            cand["unit"] = ""
        else:
            cand["key"] = ai.get("key", old.get("key", ""))
        cand["tier"] = tier
        cand.pop("figure_svg", None)
        cand.pop("figure_caption", None)
        cand.pop("figure_spec", None)
        if ai.get("figure_svg"):
            cand["figure_svg"] = ai["figure_svg"]
            cand["figure_caption"] = ai.get("figure_caption", "")
        if ai.get("figure_spec"):
            cand["figure_spec"] = ai["figure_spec"]
        cand["node"] = node.id
        cand["code"] = node.code
        cand["name"] = node.name
        cand["module"] = node.module
        new_item = cand
    else:
        target_node = node
        if body.mode == "same_module":
            pool = (
                db.query(KnowledgeNode)
                .filter_by(stage=node.stage, subject=node.subject, module=node.module)
                .all()
            )
            if pool:
                target_node = random.choice(pool)
        for _ in range(8):
            cand = _generate_single_item(target_node, tier, old)
            # Ensure the replaced item remains linked to a same-subject node
            if target_node.subject != p.exam.subject:
                raise HTTPException(422, "替换题目学科不一致")
            if cand.get("stem") != old.get("stem"):
                new_item = cand
                break
            new_item = cand
        if new_item and new_item.get("stem") == old.get("stem"):
            raise HTTPException(422, "该知识点在当前条件下暂无更多不重复变式，请更换难度或模式")

    opts = (new_item or {}).get("choices") or []
    if len(set(map(choice_identity, opts))) != len(opts):
        raise HTTPException(422, "变式含重复选项，已保留原题")
    if old.get("sub_questions") and not (new_item or {}).get("sub_questions"):
        raise HTTPException(422, "该知识点缺少同题型变式，已保留原题")
    new_item = dict(new_item or old)
    new_item["node"] = node.id if body.mode != "same_module" else new_item.get("node", node.id)
    new_item.setdefault("points", old.get("points", 5))
    if old.get("external_id") and new_item["stem"] != old["stem"]:
        new_item.pop("external_id", None)
        new_item.pop("source_note", None)
        if new_item.get("figure_svg") == old.get("figure_svg"):
            new_item.pop("figure_svg", None)
    items[index] = new_item
    p.items = items
    db.commit()
    db.refresh(p)
    return summary(p, "teacher")


class PaperItemsUpdate(BaseModel):
    items: list[dict] | None = None
    order: list[int] | None = None
    points: dict[str, int] | None = None
    remove: list[int] | None = None
    add: list[dict] | None = None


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
        parts = item.get("sub_questions")
        if parts:
            if item["points"] < len(parts):
                raise HTTPException(422, "分值不能少于小问数量")
            item["sub_questions"] = _scale_sub_questions(parts, item["points"])
            if item.get("kind") == "manual":
                item["rubric"] = [
                    {"name": f"{part.get('label', '')} {step['name']}".strip()[:120], "points": step["points"]}
                    for part in item["sub_questions"] for step in part.get("rubric", [])
                ]
        if item.get("kind") == "manual":
            # Don't carry a previous student's assessed marks into a new submission.
            steps = item.get("rubric") or [{"name": "按解答过程与结论评分", "points": item["points"]}]
            item["rubric"] = [
                {"name": step["name"], "points": step["points"]} for step in steps
                if isinstance(step, dict) and isinstance(step.get("name"), str)
                and isinstance(step.get("points"), (float, int)) and step["points"] > 0
            ]
            if len(steps) != len(item["rubric"]):
                raise HTTPException(422, "请检查解答题采分点")
    from app.services.typeset import section_notes

    for i, note in section_notes(new_items).items():
        new_items[i]["section_note"] = note
    total = sum(int(it.get("points", 5)) for it in new_items)
    p.items = new_items
    if isinstance(p, PaperDraft) or not db.query(Paper.id).filter(Paper.exam_id == p.exam_id, Paper.id != p.id).first():
        p.exam.total_score = total
    db.commit()
    db.refresh(p)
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


def grade(db, p, user, answers, confidence=None, image=None, *, role="student", pages=None, commit=True):
    if len(answers) != len(p.items):
        raise HTTPException(422, "答案数量不符")
    manual = any(i.get("kind") == "manual" for i in p.items)
    if p.submission_id:
        raise HTTPException(409, "这份练习已提交")
    if any(
        len(a) > (3000 if i.get("kind") == "manual" else 600 if i.get("kind") == "multi_blank" else 240)
        for i, a in zip(p.items, answers)
    ):
        raise HTTPException(422, "答案过长")
    total = p.total_score
    scores = [round(total * i / len(answers), 2) for i in range(len(answers) + 1)]
    sub = ExamSubmission(
        tenant_id=p.exam.tenant_id,
        exam_id=p.exam_id,
        student_id=p.student_id,
        uploaded_by=user.id,
        uploader_role="teacher" if image else role,
        raw_images=pages or [],
        total_max=total,
        status="review_needed" if manual or (confidence and min(confidence) < 0.8) else "confirmed",
        parser_provider="OMR" if image else "rubric" if manual else "local",
        total_obtained=0,
    )
    db.add(sub)
    db.flush()
    if not db.query(Paper).filter_by(id=p.id, submission_id=None).update({"submission_id": sub.id}):
        db.rollback()
        raise HTTPException(409, "这份练习已提交")
    if image:
        path = get_settings().upload_path / f"tenant_{sub.tenant_id}" / "omr" / (p.token + ".jpg")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image)
        sub.raw_images = ["/uploads/" + path.relative_to(get_settings().upload_path).as_posix()]
    for i, (item, answer) in enumerate(zip(p.items, answers)):
        human = item.get("kind") == "manual"
        points = item.get("points", round(scores[i + 1] - scores[i], 2))
        if human:
            ok, error, earned = False, "等待老师按步骤评分", 0.0
            grade_detail = None
        else:
            grade_result = evaluate_score(item, answer, max_points=points)
            ok, error = grade_result["correct"], grade_result.get("error")
            earned = grade_result["score"]
            grade_detail = grade_result.get("details")
        stem = item["stem"] + (f"（单位 {item['unit']}）" if item.get("kind") and item["unit"] else "")
        sub_text = " ".join(
            f"{s.get('label', '')} {s.get('prompt', '')}".strip() for s in (item.get("sub_questions") or [])
        )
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
            error_type="待阅卷" if human else error,
            ai_analysis=explanation(item),
            confidence=0 if human else confidence[i] if confidence else 1,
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
                        "name": f"{d.get('label', '')} {d.get('prompt', '')}".strip()[:80],
                        "points": d.get("max_score", 0),
                        "status": d["status"],
                        "score": d["score"],
                        "evidence": "" if d["status"] == "hit" else f"作答：{d.get('answer', '')}；{d.get('error') or ''}",
                    }
                    for d in grade_detail
                ],
            )
        if image:
            y = omr.centers(i)[0][1]
            qr.evidence = Evidence(
                page=1, box=[80, int((y - 27) * 1000 / omr.H), 850, int((y + 27) * 1000 / omr.H)], hits=[]
            )
        db.add(qr)
        sub.total_obtained += qr.obtained_score
    sub.total_obtained = round(sub.total_obtained, 2)
    db.flush()
    recompute_student_mastery(db, p.student, p.exam.subject, commit=commit)
    return _serialize_submission(sub)


class Answers(BaseModel):
    answers: list[str] = Field(max_length=60)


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
    return grade(db, p, user, payload.answers)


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
        with ThreadPoolExecutor(max_workers=4) as pool, Session(bind, autoflush=False) as db:
            jobs = {pool.submit(omr.scan, raw): name for name, raw in data}
            for job in as_completed(jobs):
                try:
                    token, answers, conf, img = job.result()
                    p = db.query(Paper).filter_by(token=token).first()
                    if not p or not all(i["choices"] for i in p.items) or p.exam.tenant_id != tenant_id:
                        raise ValueError("卷号不匹配")
                    access(db, user, tenant_id, p.id, True)
                    n = len(p.items)
                    sub = grade(db, p, user, answers[:n], conf[:n], img)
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
    exam = db.get(Exam, exam_id)
    if not exam or exam.tenant_id != ctx[0].id or exam.source_mode not in ("class", "custom"):
        raise HTTPException(404, "请选择同一份整班试卷")
    ids = select(Student.id).where(allowed(db, ctx[1], exam.subject, active=False))
    submissions = (
        db.query(ExamSubmission)
        .options(joinedload(ExamSubmission.questions))
        .filter(
            ExamSubmission.student_id.in_(ids),
            ExamSubmission.exam_id == exam_id,
            ExamSubmission.status == "confirmed",
        )
        .order_by(ExamSubmission.total_obtained.desc())
        .all()
    )
    n = len(submissions)
    if not n:
        return dict(count=0, items=[], alpha=None)
    k = len(submissions[0].questions)
    totals = [s.total_obtained for s in submissions]
    variance = statistics.pvariance(totals)
    group = max(1, round(n * 0.27))
    result = []
    variances = 0
    for i in range(k):
        qs = [s.questions[i] for s in submissions]
        rates = [q.obtained_score / q.max_score for q in qs]
        variances += statistics.pvariance(q.obtained_score for q in qs)
        result.append(
            dict(
                number=i + 1,
                p=round(statistics.mean(rates), 3),
                d=round(statistics.mean(rates[:group]) - statistics.mean(rates[-group:]), 3)
                if n > 1 and variance
                else None,
                choices=Counter(
                    q.student_answer_summary or "空白"
                    for q in qs
                    if not q.is_correct and q.question_type == "choice"
                ),
            )
        )
    alpha = round(k / (k - 1) * (1 - variances / variance), 3) if k > 1 and variance else None
    return dict(count=n, items=result, alpha=alpha)
