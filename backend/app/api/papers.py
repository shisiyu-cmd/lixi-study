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

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload, object_session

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
from app.services.diagrams import build_question_figure, resolve_figure_spec
from app.models.learning import Enrollment, Evidence, Paper, PaperDraft, Publication, TeacherQuestionBankItem
from app.schemas.schemas import StageType, SubjectType
from app.services import omr, preview_render
from app.services.print_layout import Layout, PreviewKind
from app.services.grading import evaluate, evaluate_score, explanation
from app.services.ai_variant import VariantUnavailable, generate_verified_ai_variant, supports_ai_variant
from app.services.catalog import PEP_BOOK_TITLES, catalog, lookup
from app.services.tiered_bank import EXAM_BLUEPRINTS
from app.services.variants import (
    _allocate_points,
    _format_innovation_entry,
    _scale_rubric,
    _scale_sub_questions,
    same_numeric_template,
    stem_family,
    band_to_tier,
    book_of,
    choice_identity,
    ensure_section_slots,
    generate,
    inject_innovation_items,
    node_progression_key,
    order_selection_by_slots,
    plan,
)
from app.services.diagnosis.engine import recompute_student_mastery
from app.services.diagnosis.mastery import confirmed_submission_clause
from app.services.diagnosis.practice import practice_points
from app.services.paper_plan import (
    compatible_innovation_count,
    compute_module_summary,
    expand_blueprint_sections,
    normalize_planned_slot,
    validate_generated_items,
    validate_planned_slots_feasibility,
)
from app.seeds.knowledge_graph import SUBJECT_LABELS

router = APIRouter(prefix="/api/v1")


@router.get("/catalog")
def search(subject: SubjectType, stage: StageType, book: int = 6, q: str = "", db: Session = Depends(get_db)):
    return lookup(db, stage, subject, book, q)


class PlannedSlot(BaseModel):
    slot_id: str | None = None
    node_id: int
    slot_kind: Literal["choice", "blank", "essay", "experiment"] | None = None
    question_kind: Literal["single_choice", "multi_choice", "blank", "experiment", "essay_multi_part"] | None = None
    min_parts: int | None = Field(default=None, ge=0, le=10)
    tier: Literal["basic", "medium", "hard"] | None = None
    band: int | None = Field(default=None, ge=35, le=90)
    points: int | None = Field(default=None, ge=1, le=100)
    section: str | None = None
    section_note: str | None = None
    is_innovation: bool = False
    locked: bool = False
    locked_fields: list[str] = Field(default_factory=list)


class Blueprint(BaseModel):
    subject: SubjectType
    mode: Literal["single", "class", "tiers", "personal"] = "single"
    student_id: int | None = None
    classroom_id: int | None = None
    count: int = Field(default=3, ge=1, le=30)
    target: int = Field(default=65, ge=35, le=90)
    book_from: int = Field(default=1, ge=1, le=6)
    book: int = Field(default=6, ge=1, le=6)
    node_id: int | None = None
    node_ids: list[int] | None = None
    weak_practice: bool = False
    practice_purpose: Literal["auto", "consolidation", "transfer", "error_retest"] = "auto"
    choice: bool = False
    total: int | None = Field(default=None, ge=1, le=200)
    blueprint: str | None = None
    paper_format: Literal["auto", "all_choice", "all_blank", "all_essay", "exam_mix", "custom_mix"] = "auto"
    choice_count: int | None = Field(default=None, ge=0, le=30)
    blank_count: int | None = Field(default=None, ge=0, le=30)
    essay_count: int | None = Field(default=None, ge=0, le=20)
    module_quota_mode: Literal["count", "score"] = "count"
    use_ai_variants: bool = False
    use_teacher_bank: bool = True
    use_open_bank: bool = False
    allow_unreviewed_dispatch: bool = False
    include_innovation: bool = False
    innovation_ratio: float = Field(default=0.0, ge=0.0, le=0.5)
    planned_slots: list[PlannedSlot] | None = None


class PlanRequest(Blueprint):
    stage: StageType | None = None
    plan_seed: int = Field(default=0, ge=0, le=10000)


from app.api.paper_helpers import _QTYPE_LABELS, _difficulty_of, _public_item, _qtype_of, _tier_band


def summary(p, role):
    from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

    draft = isinstance(p, PaperDraft)
    show = role == "teacher" or p.submission_id
    db = object_session(p)
    meta = db.get(Publication, p.exam_id) if p.exam.source_mode == "custom" else None
    raw_items = ensure_item_identities(list(p.items or []))
    mv = getattr(p, "manifest_version", None) or compute_manifest_version(
        raw_items,
        title=p.exam.title,
        stage=p.exam.stage,
        subject=p.exam.subject,
    )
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
        choice=all(i["choices"] for i in raw_items) and all(i.get("question_kind") != "multi_choice" for i in raw_items),
        omr_available=not draft and omr.supports_card(raw_items),
        due=meta.due if meta else None,
        status="draft" if draft else (db.get(ExamSubmission, p.submission_id).status if p.submission_id else "open"),
        total=p.total_score,
        revision=int(getattr(p, "revision", 1) or 1),
        manifest_version=mv,
        items=[_public_item(omr.printable_item(item), show) for item in raw_items],
    )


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

    cloned_items = [dict(it) for it in (p.items or [])]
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


def _commit_with_revision(
    db: Session,
    p,
    new_items: list[dict],
    expected_revision: int | None,
    *,
    commit: bool = True,
):
    """Atomically verify expected_revision (and unsubmitted status for Paper), update items, stamp manifest_version, and bump revision."""
    from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

    stamped_items = ensure_item_identities(new_items)
    new_mv = compute_manifest_version(
        stamped_items,
        title=p.exam.title,
        stage=p.exam.stage,
        subject=p.exam.subject,
    )
    is_draft = isinstance(p, PaperDraft)
    model_cls = PaperDraft if is_draft else Paper
    pk_col = PaperDraft.exam_id if is_draft else Paper.id
    pk_val = p.exam_id if is_draft else p.id
    cur_rev = int(getattr(p, "revision", 1) or 1)
    where_clauses = [pk_col == pk_val]
    if not is_draft:
        where_clauses.append(Paper.submission_id.is_(None))
    if expected_revision is not None:
        where_clauses.append(model_cls.revision == expected_revision)
        stmt = (
            update(model_cls)
            .where(*where_clauses)
            .values(items=stamped_items, revision=expected_revision + 1, manifest_version=new_mv)
        )
        res = db.execute(stmt)
        if res.rowcount == 0:
            db.rollback()
            fresh = db.get(model_cls, pk_val)
            if not is_draft and fresh is not None and fresh.submission_id is not None:
                raise HTTPException(409, "该试卷学生已交卷，禁止修改")
            actual = int(getattr(fresh, "revision", cur_rev) or 1) if fresh else cur_rev
            raise HTTPException(
                409,
                f"试卷版本已更新（当前第 {actual} 版，本次提交基于第 {expected_revision} 版），请重新加载或另存为私有草稿",
            )
    else:
        stmt = (
            update(model_cls)
            .where(*where_clauses)
            .values(items=stamped_items, revision=cur_rev + 1, manifest_version=new_mv)
        )
        res = db.execute(stmt)
        if res.rowcount == 0 and not is_draft:
            db.rollback()
            raise HTTPException(409, "该试卷学生已交卷，禁止修改")
    if is_draft or not db.query(Paper.id).filter(Paper.exam_id == p.exam_id, Paper.id != p.id).first():
        p.exam.total_score = sum(int(it.get("points", 5)) for it in stamped_items)
    if commit:
        db.commit()
        db.expire(p)
        db.refresh(p)
    else:
        db.flush()
        db.expire(p)
        db.refresh(p)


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


def _personal_student_plan_inputs(
    db: Session,
    student: Student,
    b: Blueprint,
    bp: dict | None,
    pool: list,
    fallback_weights: dict[int, int],
) -> tuple[list, dict[int, int], list[dict], int]:
    """Build per-student weak-point pool & weights for class 'personal' mode without cross-student bleed."""
    pool_ids = {n.id for n in pool}
    weak_all = practice_points(db, student, b.subject)
    eligible = [p for p in weak_all if p["knowledge_node_id"] in pool_ids]
    recent = {p["knowledge_node_id"] for p in eligible if p["recently_correct"]}
    weak_in_pool = [p for p in eligible if not p["recently_correct"]]
    if recent and not bp and not (b.node_ids or b.node_id):
        pool = [n for n in pool if n.id not in recent] or pool
    s_weights = {n.id: 0 if n.id in recent else int(fallback_weights.get(n.id, 0)) for n in pool}
    for idx, wp in enumerate(weak_in_pool):
        nid = wp["knowledge_node_id"]
        s_weights[nid] = 1000 + (len(weak_in_pool) - idx) * 50 + int(100 - wp["mastery_score"])
    # When no fixed node scope or rigid exam blueprint is forced, focus each student's personal paper on their own weak points.
    if weak_in_pool and not bp and not (b.node_ids or b.node_id):
        weak_ids = [wp["knowledge_node_id"] for wp in weak_in_pool[: max(1, min(b.count, len(weak_in_pool)))]]
        weak_set = set(weak_ids)
        focused_pool = [n for n in pool if n.id in weak_set]
        if focused_pool:
            return focused_pool, s_weights, weak_in_pool, len(recent)
    return pool, s_weights, weak_in_pool, len(recent)


def _summarize_plan_nodes(slot_rows: list[dict]) -> list[dict]:
    order: list[int] = []
    meta: dict[int, dict] = {}
    for sl in slot_rows:
        nid = int(sl["node_id"])
        if nid not in meta:
            order.append(nid)
            meta[nid] = {"node_id": nid, "code": sl["code"], "name": sl["name"], "count": 0}
        meta[nid]["count"] += 1
    return [meta[nid] for nid in order]


def _practice_weights(db: Session, b: Blueprint, students: list[Student], pool: list) -> dict[int, int]:
    if b.mode != "single" or not b.student_id or len(students) != 1 or b.blueprint:
        raise HTTPException(422, "薄弱点专项请指定一名学生并使用非蓝图题型")
    if not (b.node_ids or b.node_id) or b.count < len(pool):
        raise HTTPException(422, "请选择薄弱点，题量至少与所选薄弱点数量相同")
    if b.planned_slots and (
        len(b.planned_slots) != b.count or {s.node_id for s in b.planned_slots} != {n.id for n in pool}
    ):
        raise HTTPException(422, "专项计划与题量或薄弱点不一致，请重新规划")
    points = practice_points(db, students[0], b.subject)
    weights = {p["knowledge_node_id"]: len(points) - idx for idx, p in enumerate(points)}
    if any(n.id not in weights for n in pool):
        raise HTTPException(409, "学生的薄弱点已变化，请刷新学情后重新选择")
    return weights


def filter_pool(db, stage: str, subject: str, b: Blueprint):
    """Filter authorized knowledge nodes by textbook range (book_from..book) and optional node_ids/node_id."""
    if b.book_from > b.book:
        raise HTTPException(422, "起始教材册别不能高于截止册别")
    full_catalog = sorted(catalog(db, stage, subject, 6), key=node_progression_key)
    full_by_id = {n.id: n for n in full_catalog}
    pool = [n for n in full_catalog if b.book_from <= book_of(n) <= b.book]
    if b.node_ids:
        wanted: list[int] = []
        seen_ids: set[int] = set()
        for raw_id in b.node_ids:
            if raw_id not in full_by_id:
                raise HTTPException(422, "所选知识点与当前学段或学科不符")
            if raw_id not in seen_ids:
                seen_ids.add(raw_id)
                wanted.append(raw_id)
        pool = [n for n in pool if n.id in seen_ids]
        if len(pool) < len(wanted):
            raise HTTPException(422, "所选知识点超出当前教材范围")
    elif b.node_id:
        pool = [n for n in pool if n.id == b.node_id]
    if not pool:
        raise HTTPException(422, "当前进度内暂无该知识点母题")
    if b.planned_slots and not {slot.node_id for slot in b.planned_slots}.issubset({n.id for n in pool}):
        raise HTTPException(422, "命题计划超出所选知识点或教材范围，请重新规划")
    pool.sort(key=node_progression_key)
    return pool, full_catalog


def _slot_section_meta(b: Blueprint, bp: dict | None, slots: list[str] | None, count: int, default_total: int):
    """Compute normalized per-slot metadata matching generate() and paper_plan contracts."""
    expanded = expand_blueprint_sections(bp, slots, count, default_total, b.choice)
    effective_slots = [x["slot_kind"] for x in expanded]
    allocated = [int(x["points"]) for x in expanded]
    sections = [(x["section"], x["section_note"]) for x in expanded]
    return effective_slots, allocated, sections, expanded


def build_paper_plan(
    b: Blueprint,
    bp: dict | None,
    slots: list[str] | None,
    pool: list,
    stage: str,
    target: int,
    default_total: int,
    weights: dict[int, int],
) -> dict:
    """Determine every question's locked knowledge point, grade/book order, difficulty ramp, and points BEFORE generation."""
    from app.services.question_bank.innovation_bank import list_innovation_pool

    sec_specs = bp.get("sections") if bp else None
    mod_weights = bp.get("module_weights") if bp else None
    inn_only = bool(bp and bp.get("innovation_only"))
    inn_codes = {row[2] for row in list_innovation_pool(stage=stage, subject=b.subject)}

    pre_expanded = expand_blueprint_sections(bp, slots, b.count, default_total, b.choice)
    selection = plan(
        pool,
        b.count,
        target,
        weights,
        module_weights=mod_weights,
        preferred_codes=(inn_codes if inn_only else None),
        plan_seed=int(getattr(b, "plan_seed", 0) or 0),
        module_quota_mode=str(getattr(b, "module_quota_mode", "count") or "count"),
        slot_points=[int(x["points"]) for x in pre_expanded],
    )
    if sec_specs:
        selection = ensure_section_slots(
            selection,
            pool,
            sec_specs,
            innovation_only=inn_only,
            stage=stage,
            subject=b.subject,
        )
    selection = order_selection_by_slots(selection, slots=slots, section_specs=sec_specs)

    effective_slots, allocated, sections, expanded_meta = _slot_section_meta(
        b, bp, slots, len(selection), default_total
    )

    eff_inn_ratio = b.innovation_ratio if b.innovation_ratio > 0 else (0.2 if b.include_innovation else 0.0)
    inn_slot_set: set[int] = set()
    plan_warnings: list[str] = []
    if inn_only or eff_inn_ratio > 0:
        n_sel = len(selection)
        target_inn = n_sel if inn_only else max(1, min(n_sel, round(n_sel * min(0.5, eff_inn_ratio))))
        non_mc = [
            i
            for i in range(n_sel)
            if expanded_meta[i]["question_kind"] != "multi_choice"
        ]
        # Only mark slots whose assigned node has a genuinely slot-compatible innovation template!
        compat_counts = {
            i: compatible_innovation_count(
                stage,
                b.subject,
                selection[i][0].code,
                expanded_meta[i]["slot_kind"],
                expanded_meta[i]["question_kind"],
                innovation_only=inn_only,
            )
            for i in non_mc
        }
        essay_back = [i for i in reversed(non_mc) if effective_slots[i] == "essay" and compat_counts[i] > 0]
        other_back = [i for i in reversed(non_mc) if effective_slots[i] != "essay" and compat_counts[i] > 0]
        ordered_inn = essay_back + other_back
        used_per_key: Counter[tuple[str, str, str]] = Counter()
        for i in ordered_inn:
            if len(inn_slot_set) >= target_inn:
                break
            key = (selection[i][0].code, expanded_meta[i]["slot_kind"], expanded_meta[i]["question_kind"])
            if used_per_key[key] < compat_counts[i]:
                inn_slot_set.add(i)
                used_per_key[key] += 1
        if inn_only and len(inn_slot_set) < n_sel:
            missing_idx = next(i for i in range(n_sel) if i not in inn_slot_set)
            nd_miss = selection[missing_idx][0]
            raise ValueError(
                f"第 {missing_idx + 1} 题（{nd_miss.code} {nd_miss.name}）在当前教材范围内缺少兼容创新题，请扩大范围或改用普通组卷"
            )
        if not inn_only and len(inn_slot_set) < target_inn:
            if len(inn_slot_set) == 0:
                plan_warnings.append(
                    f"当前题型与教材范围内暂无兼容的创新题（目标 {target_inn} 道），本次将全部使用常规母题。"
                )
            else:
                plan_warnings.append(
                    f"当前题型与教材范围最多可安排 {len(inn_slot_set)} 道兼容创新题（目标 {target_inn} 道），其余题位保持常规母题。"
                )

    book_titles = PEP_BOOK_TITLES.get((stage, b.subject), {})
    title, _ = paper_details(b, bp, slots)
    slot_rows = []
    for idx, ((nd, band), sk, pts, (s_name, s_note), meta) in enumerate(
        zip(selection, effective_slots, allocated, sections, expanded_meta)
    ):
        bk = book_of(nd)
        qk = meta["question_kind"]
        has_compat_inn = compatible_innovation_count(
            stage, b.subject, nd.code, sk, qk, innovation_only=inn_only
        ) > 0
        slot_rows.append(
            {
                "index": idx,
                "slot_id": meta["slot_id"],
                "section": s_name,
                "section_note": s_note,
                "slot_kind": sk,
                "question_kind": qk,
                "grading_kind": meta["grading_kind"],
                "min_parts": int(meta["min_parts"]),
                "node_id": nd.id,
                "code": nd.code,
                "name": nd.name,
                "module": nd.module,
                "book": bk,
                "book_title": book_titles.get(bk, f"第 {bk} 册"),
                "tier": band_to_tier(int(band)),
                "band": int(band),
                "points": int(pts),
                "is_innovation": idx in inn_slot_set,
                "has_innovation_template": nd.code in inn_codes,
                "has_compatible_innovation": has_compat_inn,
                "locked": False,
                "locked_fields": [],
            }
        )
    return {
        "title": title,
        "stage": stage,
        "subject": b.subject,
        "count": len(slot_rows),
        "total": sum(r["points"] for r in slot_rows),
        "book_from": b.book_from,
        "book": b.book,
        "available_books": [{"book": k, "title": v} for k, v in sorted(book_titles.items())],
        "slots": slot_rows,
        "module_summary": compute_module_summary(slot_rows),
        "plan_warnings": plan_warnings,
    }


def _section_specs_from_planned(norm_specs: list[dict]):
    """Group contiguous normalized planned slots into section_specs preserving titles, notes, points, and per-slot question_kind."""
    section_titles = {"choice": "一、选择题", "blank": "二、填空题", "essay": "三、解答题"}
    section_notes = {
        "choice": "在每小题给出的四个选项中，只有一项是符合题目要求的。",
        "blank": "请把最简结果（必要时带标准物理/化学单位）填写在题中横线上。",
        "essay": "解答应写出必要的文字说明、方程式和重要演算步骤。",
    }
    effective_slots = [s["slot_kind"] for s in norm_specs]
    has_named = any(bool(s.get("section")) for s in norm_specs)
    has_mixed = len(set(effective_slots)) > 1
    has_special_qk = any(s["question_kind"] in ("experiment", "multi_choice", "essay_multi_part") for s in norm_specs)
    if not has_named and not has_mixed and "essay" not in effective_slots and not has_special_qk:
        return None
    specs: list[dict] = []
    for s in norm_specs:
        sk = s["slot_kind"]
        pts = int(s["points"])
        qk = s["question_kind"]
        title = (s.get("section") or "").strip() or section_titles.get(sk, "一、练习题")
        note = (s.get("section_note") or "").strip() or section_notes.get(sk, "")
        if specs and specs[-1]["slot"] == sk and specs[-1]["title"] == title:
            specs[-1]["count"] += 1
            specs[-1]["points"].append(pts)
            specs[-1]["slot_question_kinds"].append(qk)
        else:
            specs.append(
                {
                    "slot": sk,
                    "title": title,
                    "note": note,
                    "count": 1,
                    "points": [pts],
                    "slot_question_kinds": [qk],
                }
            )
    return specs


def _mistake_signals(db, student_ids, subject, tenant_id):
    if not student_ids or tenant_id is None:
        return {}
    sig_by_node: dict[int, list[str]] = defaultdict(list)
    recent_wrong = (
        db.query(QuestionRecord)
        .join(ExamSubmission, QuestionRecord.submission_id == ExamSubmission.id)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(joinedload(QuestionRecord.knowledge_links), joinedload(QuestionRecord.evidence))
        .filter(
            ExamSubmission.student_id.in_(student_ids),
            ExamSubmission.tenant_id == Exam.tenant_id,
            confirmed_submission_clause(),
            Exam.subject == subject,
            Exam.tenant_id == tenant_id,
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
    return sig_by_node


def _ai_item(db, node, old, tier, excluded, signals, base_url, model):
    ai = generate_verified_ai_variant(
        db, node, tier=tier, choice=bool(old.get("choices")), source_item=old,
        excluded_families=excluded, require_ai=True, mistake_signals=signals,
        base_url_override=base_url, model_override=model,
    )
    if (not str(ai.get("provider") or "").startswith("ai-verified:") or not ai.get("verified")
            or not ai.get("solution") or not str(ai.get("key") or "").strip()
            or not _is_replacement_compatible(ai, old, excluded)):
        raise VariantUnavailable("AI 未返回合格的同考点新题，已保留原题。")
    # Only copy slot metadata. Old grading rules, source notes and diagrams may contain answers.
    item = {key: old[key] for key in (
        "node", "code", "name", "module", "book", "points", "kind", "question_kind",
        "section", "section_note", "duration_min", "exam_tag", "p", "difficulty_p",
    ) if key in old}
    item.update({key: ai[key] for key in (
        "stem", "choices", "key", "unit", "solution", "provider", "sandbox_checks",
        "sandbox_attempts", "verified", "figure_svg", "figure_caption", "figure_spec",
    ) if key in ai})
    item["tier"] = tier
    item["rubric"] = _scale_rubric(ai["rubric"], int(old.get("points") or 5), node.name, ai["key"], ai.get("unit", "")) if ai.get("rubric") else []
    if old.get("choices"):
        item["unit"] = ""
    return item


def _recent_30d_stem_families(
    db: Session,
    *,
    tenant_id: int | None,
    subject: str,
    student_ids: list[int],
    created_by: int | None = None,
    days: int = 30,
) -> set[str]:
    """Collect stem_family hashes from recent 30-day confirmed papers/submissions (or teacher drafts) for dedup."""
    from datetime import UTC, datetime, timedelta
    from sqlalchemy import func

    cutoff = datetime.now(UTC) - timedelta(days=days)
    seen: set[str] = set()
    if student_ids:
        recent_papers = (
            db.query(Paper)
            .join(Exam, Paper.exam_id == Exam.id)
            .filter(
                Paper.student_id.in_(student_ids),
                Exam.subject == subject,
                Exam.created_at >= cutoff,
            )
            .all()
        )
        for rp in recent_papers:
            for it in rp.items or []:
                s = str(it.get("stem") or "").strip()
                if s:
                    seen.add(stem_family(s))
        prov_lower = func.lower(func.coalesce(ExamSubmission.parser_provider, ""))
        recent_subs = (
            db.query(ExamSubmission)
            .join(Exam, ExamSubmission.exam_id == Exam.id)
            .options(joinedload(ExamSubmission.questions))
            .filter(
                ExamSubmission.student_id.in_(student_ids),
                Exam.subject == subject,
                ExamSubmission.status == "confirmed",
                ~prov_lower.like("demo%"),
                ~prov_lower.like("seed-demo%"),
                ExamSubmission.created_at >= cutoff,
            )
            .all()
        )
        for rs in recent_subs:
            for q in rs.questions:
                s = str(q.stem_latex or "").strip()
                if s:
                    seen.add(stem_family(s))
    elif tenant_id is not None and created_by is not None:
        recent_drafts = (
            db.query(PaperDraft)
            .join(Exam, PaperDraft.exam_id == Exam.id)
            .filter(
                Exam.tenant_id == tenant_id,
                Exam.created_by == created_by,
                Exam.subject == subject,
                Exam.created_at >= cutoff,
            )
            .all()
        )
        for rd in recent_drafts:
            for it in rd.items or []:
                s = str(it.get("stem") or "").strip()
                if s:
                    seen.add(stem_family(s))
    return seen


def _merge_retrieved_into_slot(old: dict, cand: dict) -> dict:
    """Place a retrieved School Bank or Open Bank item into an existing slot preserving blueprint invariants."""
    out = dict(cand)
    points = int(old.get("points") or out.get("points") or 5)
    out["points"] = points
    for k in ("section", "section_note", "duration_min", "exam_tag", "slot_id", "p", "difficulty_p"):
        if old.get(k) is not None and (k in ("section", "section_note", "duration_min", "exam_tag", "slot_id") or out.get(k) is None):
            out[k] = old[k]
    if out.get("sub_questions"):
        subs = _scale_sub_questions(out["sub_questions"], points)
        out["sub_questions"] = subs
        if out.get("kind") == "manual":
            out["rubric"] = [
                {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
                for s in subs
                for r in (s.get("rubric") or [])
            ]
    return out


def build_items(
    db,
    b,
    bp,
    slots,
    pool,
    stage,
    target,
    default_total,
    weights,
    *,
    allow_ai,
    student_ids,
    full_catalog: list | None = None,
    ai_base_url: str | None = None,
    ai_model: str | None = None,
    tenant_id: int | None = None,
    created_by: int | None = None,
):
    try:
        sec_specs = bp.get("sections") if bp else None
        dur_min = bp.get("duration_min") if bp else None
        ex_tag = bp.get("exam_tag") if bp else None
        inn_only = bool(bp and bp.get("innovation_only"))
        eff_inn_ratio = b.innovation_ratio if b.innovation_ratio > 0 else (0.2 if b.include_innovation else 0.0)

        if b.planned_slots:
            if len(b.planned_slots) < 1 or len(b.planned_slots) > 30:
                raise HTTPException(422, "命题计划题量须在 1~30 题之间")
            pool_by_id = {n.id: n for n in pool}
            catalog_by_id = {n.id: n for n in (full_catalog or pool)}
            default_sk = "choice" if b.choice else ("essay" if b.paper_format == "all_essay" else "blank")
            bp_meta_list = (
                expand_blueprint_sections(bp, slots, len(b.planned_slots), default_total, b.choice)
                if bp
                else None
            )
            selection = []
            norm_specs: list[dict] = []
            locked_inn_indices: list[int] = []
            band_shift = int(target) - int(b.target)
            sec_counts: Counter[tuple[str, str]] = Counter()
            for idx, sl in enumerate(b.planned_slots):
                nd = catalog_by_id.get(sl.node_id)
                if not nd:
                    raise HTTPException(422, "命题计划中包含非当前学段/学科的知识点")
                if nd.id not in pool_by_id or not (b.book_from <= book_of(nd) <= b.book):
                    raise HTTPException(422, "命题计划中的知识点超出当前教材或选题范围")
                bp_meta = bp_meta_list[idx] if (bp_meta_list and idx < len(bp_meta_list)) else None
                raw_dict = sl.model_dump()
                sec_key = (str(raw_dict.get("slot_kind") or default_sk), str(raw_dict.get("section") or ""))
                sec_pos = sec_counts[sec_key]
                sec_counts[sec_key] += 1
                spec = normalize_planned_slot(
                    raw_dict,
                    idx,
                    default_slot_kind=(slots[idx] if slots and idx < len(slots) else default_sk),
                    blueprint_meta=bp_meta,
                    code=nd.code,
                    section_pos=sec_pos,
                )
                if inn_only:
                    spec["is_innovation"] = True
                base_band = sl.band if sl.band is not None else _tier_band(sl.tier)
                eff_band = max(35, min(90, int(base_band) + band_shift))
                selection.append((nd, eff_band))
                norm_specs.append(spec)
                if spec["is_innovation"]:
                    locked_inn_indices.append(idx)

            validate_planned_slots_feasibility(norm_specs, pool, stage, b.subject, innovation_only=inn_only)
            explicit_slots = [s["slot_kind"] for s in norm_specs]
            explicit_qks = [s["question_kind"] for s in norm_specs]
            explicit_points = [int(s["points"]) for s in norm_specs]
            custom_secs = _section_specs_from_planned(norm_specs)
            generated_items = generate(
                selection,
                target,
                all(sk == "choice" for sk in explicit_slots),
                slots=explicit_slots,
                slot_question_kinds=explicit_qks,
                total_score=sum(explicit_points),
                section_specs=custom_secs,
                duration_min=dur_min,
                exam_tag=ex_tag,
                explicit_points=explicit_points,
            )
            if locked_inn_indices or inn_only:
                generated_items = inject_innovation_items(
                    generated_items,
                    pool,
                    stage,
                    b.subject,
                    innovation_ratio=eff_inn_ratio,
                    innovation_only=inn_only,
                    locked_indices=locked_inn_indices if locked_inn_indices else None,
                    slot_specs=norm_specs,
                    strict_slot_node=True,
                )
            validate_generated_items(generated_items, norm_specs, strict_innovation=True)
        else:
            plan_res = build_paper_plan(b, bp, slots, pool, stage, target, default_total, weights)
            pool_by_id = {n.id: n for n in pool}
            norm_specs = list(plan_res["slots"])
            selection = [(pool_by_id[row["node_id"]], row["band"]) for row in norm_specs]
            locked_inn_indices = [row["index"] for row in norm_specs if row["is_innovation"]]
            explicit_slots = [row["slot_kind"] for row in norm_specs]
            explicit_qks = [row["question_kind"] for row in norm_specs]
            explicit_points = [int(row["points"]) for row in norm_specs]
            generated_items = generate(
                selection,
                target,
                b.choice,
                slots=explicit_slots,
                slot_question_kinds=explicit_qks,
                total_score=sum(explicit_points),
                section_specs=sec_specs,
                duration_min=dur_min,
                exam_tag=ex_tag,
                explicit_points=explicit_points,
            )
            if locked_inn_indices or inn_only:
                generated_items = inject_innovation_items(
                    generated_items,
                    pool,
                    stage,
                    b.subject,
                    innovation_ratio=eff_inn_ratio,
                    innovation_only=inn_only,
                    locked_indices=locked_inn_indices if locked_inn_indices else None,
                    slot_specs=norm_specs,
                    strict_slot_node=True,
                )
            validate_generated_items(generated_items, norm_specs, strict_innovation=True)
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    # --- Unified Bank Retrieval during automatic paper assembly ---
    node_by_id_all = {n.id: n for n in (full_catalog or pool)}
    live_fams = {stem_family(str(row.get("stem") or "")) for row in generated_items if row.get("stem")}
    recent_30d_fams = (
        _recent_30d_stem_families(
            db,
            tenant_id=tenant_id,
            subject=b.subject,
            student_ids=list(student_ids or []),
            created_by=created_by,
        )
        if (getattr(b, "use_teacher_bank", True) or getattr(b, "use_open_bank", False))
        else set()
    )
    filled_by_bank: set[int] = set()

    # 1) School / Teacher Private Bank priority retrieval (strict tenant & sharing isolation + 30-day dedup)
    if getattr(b, "use_teacher_bank", True) and tenant_id is not None:
        tb_rows = (
            db.query(TeacherQuestionBankItem)
            .filter(
                TeacherQuestionBankItem.tenant_id == tenant_id,
                TeacherQuestionBankItem.stage == stage,
                TeacherQuestionBankItem.subject == b.subject,
            )
            .all()
        )
        tb_rows = [
            r for r in tb_rows
            if r.shared_in_tenant or (created_by is not None and r.created_by == created_by)
        ]
        if tb_rows:
            tb_by_code: dict[str, list[TeacherQuestionBankItem]] = defaultdict(list)
            tb_by_nid: dict[int, list[TeacherQuestionBankItem]] = defaultdict(list)
            for r in tb_rows:
                if r.node_code:
                    tb_by_code[str(r.node_code).upper()].append(r)
                if r.node_id:
                    tb_by_nid[int(r.node_id)].append(r)
            rng_tb = random.Random()
            for idx, it in enumerate(generated_items):
                nd = node_by_id_all.get(it.get("node"))
                if not nd:
                    continue
                slot_qk = str(
                    it.get("question_kind")
                    or ("essay_multi_part" if it.get("sub_questions") else ("single_choice" if it.get("choices") else "blank"))
                )
                want_inn = bool(it.get("is_innovation"))
                cands_raw = list({
                    r.id: r for r in (*tb_by_nid.get(nd.id, ()), *tb_by_code.get(nd.code.upper(), ()))
                }.values())
                if not cands_raw:
                    continue
                rng_tb.shuffle(cands_raw)
                for row in cands_raw:
                    if want_inn and not row.is_innovation:
                        continue
                    r_qk = str(row.question_kind or ("single_choice" if row.choices else "blank"))
                    if r_qk != slot_qk:
                        continue
                    if it.get("sub_questions") and not row.sub_questions:
                        continue
                    sf = stem_family(row.stem)
                    if sf in live_fams or sf in recent_30d_fams:
                        continue
                    cand: dict = {
                        "node": nd.id,
                        "code": nd.code,
                        "name": nd.name,
                        "module": nd.module,
                        "book": book_of(nd),
                        "stem": row.stem,
                        "kind": row.kind,
                        "question_kind": r_qk,
                        "points": int(it.get("points") or 5),
                        "tier": str(getattr(row, "tier", None) or it.get("tier") or "medium"),
                        "choices": list(row.choices or []),
                        "key": row.key or "",
                        "unit": str(getattr(row, "unit", "") or ""),
                        "solution": row.solution or "",
                        "rubric": list(row.rubric or []),
                        "sub_questions": list(row.sub_questions or []),
                        "partial_credit": r_qk == "multi_choice",
                        "verified": True,
                        "provider": f"teacher-bank:{row.id}",
                    }
                    if row.figure_svg:
                        cand["figure_svg"] = row.figure_svg
                        cand["figure_caption"] = row.figure_caption or ""
                    if row.is_innovation:
                        cand["is_innovation"] = True
                        cand["innovation_type"] = row.innovation_type
                        cand["innovation_label"] = row.innovation_label
                        cand["context_carrier"] = row.context_carrier
                        cand["scaffolding_hints"] = list(row.scaffolding_hints or [])
                    generated_items[idx] = _merge_retrieved_into_slot(it, cand)
                    live_fams.add(sf)
                    filled_by_bank.add(idx)
                    break

    # 2) Local 107k Open-Bank clean solved retrieval (strict code + kind + solution + 30-day dedup +待核对 tag)
    if getattr(b, "use_open_bank", False):
        from app.services.open_bank import sample_clean_open_bank_items

        ob_budget = max(2, len(generated_items) // 2)
        rng_ob = random.Random()
        # Prioritize multi_choice first (thinnest built-in pool), then single_choice & essay_multi_part
        eligible_indices: list[tuple[int, int, str]] = []
        for idx, it in enumerate(generated_items):
            if idx in filled_by_bank or it.get("is_innovation"):
                continue
            qk = str(
                it.get("question_kind")
                or ("essay_multi_part" if it.get("sub_questions") else ("single_choice" if it.get("choices") else "blank"))
            )
            if qk not in ("multi_choice", "single_choice", "essay_multi_part"):
                continue
            prio = 0 if qk == "multi_choice" else (1 if qk == "single_choice" else 2)
            eligible_indices.append((prio, idx, qk))
        eligible_indices.sort(key=lambda x: (x[0], x[1]))

        used_ob = 0
        for _, idx, qk in eligible_indices:
            if used_ob >= ob_budget:
                break
            it = generated_items[idx]
            nd = node_by_id_all.get(it.get("node"))
            if not nd:
                continue
            picked = sample_clean_open_bank_items(
                nd,
                qk,
                points=int(it.get("points") or 5),
                tier=str(it.get("tier") or "medium"),
                exclude_stem_families=live_fams | recent_30d_fams,
                limit=1,
                rng=rng_ob,
            )
            if not picked:
                continue
            cand = picked[0]
            generated_items[idx] = _merge_retrieved_into_slot(it, cand)
            live_fams.add(stem_family(cand["stem"]))
            filled_by_bank.add(idx)
            used_ob += 1

    if b.use_ai_variants and allow_ai:
        from app.services.agent_bridge import has_active_agent_route

        t_obj = db.get(Tenant, tenant_id) if tenant_id else None
        if t_obj is not None and (
            t_obj.ai_execution_mode == "agent_only"
            or has_active_agent_route(
                db,
                t_obj,
                job_type="ai_variant",
                subject=b.subject,
                draft_owner_id=created_by if not student_ids else None,
                student_id=student_ids[0] if len(student_ids) == 1 else None,
            )
        ):
            # When Agent routing or agent_only mode is active, never call cloud API Key during paper assembly.
            allow_ai = False
    if b.use_ai_variants and allow_ai:
        signals = _mistake_signals(db, student_ids, b.subject, tenant_id)
        node_by_id = {n.id: n for n in pool}
        ai_budget = 3
        for idx, it in enumerate(generated_items):
            if not ai_budget:
                break
            nd = node_by_id.get(it["node"])
            if not nd or not supports_ai_variant(it):
                continue
            ai_budget -= 1
            try:
                generated_items[idx] = _ai_item(
                    db, nd, it, it.get("tier") or "medium",
                    {stem_family(row["stem"]) for row in generated_items},
                    signals.get(nd.id, []), ai_base_url, ai_model,
                )
            except VariantUnavailable:
                # The original local item already fulfils the blueprint.
                continue
    if b.weak_practice:
        if len(generated_items) != b.count or {it["node"] for it in generated_items} != {n.id for n in pool}:
            raise HTTPException(422, "未能覆盖所选薄弱点，请调整题型或题量")
    return generated_items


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
    stats = defaultdict(dict)
    if students:
        for snap in db.query(StudentMasterySnapshot).filter(
            StudentMasterySnapshot.subject == b.subject,
            StudentMasterySnapshot.student_id.in_([s.id for s in students]),
        ):
            stats[snap.student_id][snap.knowledge_node_id] = int(100 - snap.mastery_score)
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
            cache[target] = generated_items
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
                if bool(it_u.get("needs_teacher_review"))
                or (str(it_u.get("provider") or "").startswith("agent:") and not bool(it_u.get("teacher_approved")))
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
    kind: PreviewKind = "student", layout: Layout = "a4_single",
):
    p, sid = _preview_access(db, user, tid, pid, kind)
    response.headers["Cache-Control"] = "private, no-store"
    return preview_render.metadata(p, sid, kind, layout)


@router.get("/papers/{pid}/preview-pages/{page_no}.png")
def preview_page(
    page_no: int, pid: int, user=Depends(get_current_user), tid: int | None = tenant_header,
    db: Session = Depends(get_db),
    kind: PreviewKind = "student", layout: Layout = "a4_single",
    scale: float = Query(1.6, ge=0.5, le=2.5), revision: str | None = None,
):
    p, sid = _preview_access(db, user, tid, pid, kind)
    return preview_render.png(p, sid, kind, layout, page_no, scale, revision)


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
    kind: Literal["student", "key", "card", "sheet", "zip", "word", "answers"],
    layout: Layout | None = None,
    expected_revision: str | None = None,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    p, role = access(db, user, tid, pid)
    if role != "teacher" and kind not in ("student", "word"):
        raise HTTPException(403, "仅老师可下载解析和答题卡")
    sid = db.get(Enrollment, p.student_id).sid
    if kind in ("student", "key", "sheet"):
        rev, data = preview_render.document(p, sid, kind, layout or "a4_single")
        if expected_revision and expected_revision != rev:
            raise HTTPException(409, "试卷内容已变动，请刷新印前真页核对后再导出")
        return Response(data, media_type="application/pdf", headers={"X-Document-Revision": rev})
    if kind in ("word", "answers"):
        return Response(
            omr.word(p, sid, kind == "answers", layout=layout or "a4_double"),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    if kind == "card" and not omr.supports_card(p.items):
        raise HTTPException(422, f"OMR 识别卡只支持 1 至 {omr.MAX_ITEMS} 道四选项单选或多选题，请分卷或使用普通答题卡")
    if kind == "zip":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for item in db.query(Paper).filter_by(exam_id=p.exam_id):
                _, item_role = access(db, user, tid, item.id)
                if item_role != "teacher":
                    raise HTTPException(403, "无权导出该试卷")
                sid = db.get(Enrollment, item.student_id).sid
                for part in ("student", "key", "sheet"):
                    _, data = preview_render.document(item, sid, part, layout or "a4_single")
                    suffix = "-" + (layout or "a4_single") if part == "sheet" else ""
                    z.writestr(f"{sid}-{item.id}-{part}{suffix}.pdf", data)
                if omr.supports_card(item.items):
                    z.writestr(f"{sid}-{item.id}-card.pdf", omr.pdf(item, sid, "card"))
        return Response(buf.getvalue(), media_type="application/zip")
    return Response(omr.pdf(p, sid, kind, layout=layout or "a4_single"), media_type="application/pdf")


def _generate_single_item(
    node: KnowledgeNode,
    tier: str | None,
    like: dict,
    *,
    exclude_stems: set[str] | None = None,
    allow_basic_structured: bool = False,
    accept_stem=None,
) -> dict:
    """Generate one replacement item matching the old item's 题型/分值 while avoiding excluded stems."""
    band = _tier_band(tier)
    points = int(like.get("points") or 5)
    qk = like.get("question_kind")
    is_mc = qk == "multi_choice"
    is_exp = qk == "experiment" or like.get("kind") == "multi_blank"
    is_essay = like.get("kind") == "manual" or qk == "essay_multi_part"
    is_text = like.get("kind") == "text"

    kw = dict(
        exclude_stems=exclude_stems,
        explicit_points=[points],
        allow_basic_structured=allow_basic_structured,
        accept_stem=accept_stem,
    )
    if is_mc:
        sec = [{"slot": "choice", "title": "多项选择与综合辨析", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, True, total_score=points, section_specs=sec, **kw)[0]
    elif is_exp:
        sec = [{"slot": "blank", "title": "实验探究题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec, **kw)[0]
    elif is_essay:
        sec = [{"slot": "essay", "title": "解答题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec, **kw)[0]
    elif tier != "basic" and is_text:
        sec = [{"slot": "blank", "title": "填空题", "note": "", "count": 1, "points": [points]}]
        item = generate([(node, band)], band, False, total_score=points, section_specs=sec, **kw)[0]
    elif like.get("choices") and not is_mc:
        item = generate([(node, band)], band, True, **kw)[0]
        item["kind"] = "choice"
    else:
        item = generate([(node, band)], band, False, **kw)[0]
        if not is_text:
            item["kind"] = "number"
    item["points"] = points
    item["book"] = book_of(node)
    if tier:
        item["tier"] = tier
    if not item.get("kind"):
        item["kind"] = "number"
    for k in ("section", "section_note", "duration_min", "exam_tag"):
        if like.get(k) is not None:
            item[k] = like[k]
    return item


def _is_replacement_compatible(cand: dict | None, old: dict, paper_stem_keys: set[str]) -> bool:
    """Validate freshness against ALL paper stems, unique options, and question-style compatibility."""
    if not cand or not str(cand.get("stem", "")).strip():
        return False
    if stem_family(cand["stem"]) in paper_stem_keys:
        return False
    opts = cand.get("choices") or []
    if opts and len(set(map(choice_identity, opts))) != len(opts):
        return False
    old_qk = old.get("question_kind")
    cand_qk = cand.get("question_kind")
    if old_qk == "multi_choice":
        return cand_qk == "multi_choice" and len(opts) >= 4
    if old.get("choices"):
        return (len(opts) == 4 and cand_qk in ("single_choice", None)
                and cand.get("key") in ("A", "B", "C", "D"))
    if old.get("kind") == "multi_blank" or old_qk in ("experiment", "multi_blank"):
        return bool(cand.get("sub_questions")) and cand.get("kind") == "multi_blank" and cand_qk == old_qk
    if old.get("kind") == "manual" and cand.get("kind") != "manual":
        return False
    if not old.get("sub_questions") and cand.get("sub_questions"):
        return False
    if old.get("sub_questions"):
        if not cand.get("sub_questions"):
            return False
        if old.get("kind") == "manual":
            return cand.get("kind") == "manual" or cand_qk == "essay_multi_part"
        return True
    if opts:
        return False
    if old.get("kind") in ("number", "text", "formula", "reaction"):
        return old["kind"] == cand.get("kind", "number")
    return True


def _format_original_row(row: dict, node: KnowledgeNode, old: dict, rng: random.Random) -> dict:
    """Convert one verified 理析原创 row into a full paper item matching slot points and metadata."""
    points = int(old.get("points") or row.get("points") or 5)
    qk = row.get("question_kind") or ("single_choice" if row.get("choices") else "essay_multi_part")
    item: dict = {
        "node": node.id,
        "code": node.code,
        "name": node.name,
        "module": node.module,
        "book": book_of(node),
        "stem": row["stem"],
        "unit": str(row.get("unit") or ""),
        "solution": str(row.get("solution") or ""),
        "question_kind": qk,
        "points": points,
        "verified": True,
        "choices": list(row.get("choices") or []),
        "key": str(row.get("key") or ""),
        "rubric": list(row.get("rubric") or []),
    }
    if qk == "essay_multi_part" or row.get("sub_questions"):
        subs = _scale_sub_questions(row.get("sub_questions") or [], points)
        item["kind"] = "manual"
        item["key"] = ""
        item["sub_questions"] = subs
        item["rubric"] = [
            {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
            for s in subs
            for r in (s.get("rubric") or [])
        ]
    elif item["choices"]:
        # Shuffle choices while preserving correct key
        if item["key"] in ("A", "B", "C", "D") and len(item["choices"]) == 4:
            correct_text = item["choices"]["ABCD".index(item["key"])]
            shuffled = list(item["choices"])
            rng.shuffle(shuffled)
            item["choices"] = shuffled
            item["key"] = "ABCD"[shuffled.index(correct_text)]
        item["kind"] = "choice"
    else:
        item["kind"] = "number"
    fspec = resolve_figure_spec(node.code, item["stem"])
    if fspec:
        fig = build_question_figure(node.code, item["stem"], figure_spec=fspec)
        if fig:
            item["figure_spec"] = fspec
            item["figure_svg"], item["figure_caption"] = fig
    return item


def _pick_same_node_replacement(
    db: Session,
    p,
    node: KnowledgeNode,
    tier: str,
    old: dict,
    paper_stems: set[str],
    paper_stem_keys: set[str],
    include_open_bank: bool = False,
) -> dict | None:
    """Multi-source strictly same-node replacement avoiding EVERY stem currently on the paper."""
    from app.services.question_bank.concept_checks import APPLIED, CHECKS
    from app.services.question_bank.innovation_bank import list_innovation_pool
    from app.services.question_bank.junior_cases import CASES as JUNIOR_CASES, COUNT as JUNIOR_COUNT
    from app.services.question_bank.science_caps import junior_row, review_rows

    rng = random.Random()
    points = int(old.get("points") or 5)

    def try_innovation() -> dict | None:
        if old.get("question_kind") == "multi_choice":
            return None
        inn_pool = [r for r in list_innovation_pool(stage=node.stage, subject=node.subject) if r[2] == node.code]
        if not inn_pool:
            return None
        rng.shuffle(inn_pool)
        for _, _, _, _, fn in inn_pool:
            for attempt in range(6):
                try:
                    raw_inn = dict(fn(random.Random(rng.randint(1, 10**7))))
                    cand = _format_innovation_entry(raw_inn, old, node, seed_idx=rng.randint(1, 10**6) + attempt)
                except Exception:
                    continue
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        return None

    def try_structured(tiers_to_try: list[str], allow_basic_struct: bool) -> dict | None:
        for t_cand in tiers_to_try:
            for _ in range(4):
                try:
                    cand = _generate_single_item(
                        node,
                        t_cand,
                        old,
                        exclude_stems=paper_stems,
                        allow_basic_structured=allow_basic_struct,
                        accept_stem=lambda stem: stem_family(stem) not in paper_stem_keys,
                    )
                except ValueError:
                    break
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        return None

    def try_original_verified() -> dict | None:
        if old.get("question_kind") == "multi_choice":
            return None
        # 1) Junior science 200-variant original verified multi-part cases
        if old.get("sub_questions") and node.code in JUNIOR_CASES:
            sample_nums = rng.sample(range(1, JUNIOR_COUNT + 1), min(24, JUNIOR_COUNT))
            for num in sample_nums:
                row = junior_row(node.code, num)
                cand = _format_original_row(row, node, old, rng)
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        # 2) Original verified capstone review rows (LX / LI / LJ)
        if old.get("sub_questions"):
            matching_rows = [r for r in review_rows() if r.get("code") == node.code]
            rng.shuffle(matching_rows)
            for row in matching_rows:
                cand = _format_original_row(row, node, old, rng)
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        # 3) Original concept checks for single-choice items
        if old.get("choices"):
            for check_map in (CHECKS, APPLIED):
                chk = check_map.get(node.code)
                if not chk:
                    continue
                item_data = chk.generate(rng)
                cand = {
                    "node": node.id,
                    "code": node.code,
                    "name": node.name,
                    "module": node.module,
                    "book": book_of(node),
                    "stem": item_data["stem"],
                    "choices": list(item_data["choices"]),
                    "key": item_data["key"],
                    "solution": item_data["solution"],
                    "unit": "",
                    "rubric": item_data.get("rubric") or [],
                    "kind": "choice",
                    "question_kind": "single_choice",
                    "points": points,
                    "verified": True,
                }
                if item_data.get("figure_spec"):
                    fig = build_question_figure(node.code, cand["stem"], figure_spec=item_data["figure_spec"])
                    if fig:
                        cand["figure_spec"] = item_data["figure_spec"]
                        cand["figure_svg"], cand["figure_caption"] = fig
                if _is_replacement_compatible(cand, old, paper_stem_keys):
                    return cand
        return None

    def try_teacher_bank() -> dict | None:
        rows = (
            db.query(TeacherQuestionBankItem)
            .filter(
                TeacherQuestionBankItem.tenant_id == p.exam.tenant_id,
                TeacherQuestionBankItem.stage == node.stage,
                TeacherQuestionBankItem.subject == node.subject,
                (TeacherQuestionBankItem.node_id == node.id) | (TeacherQuestionBankItem.node_code == node.code),
            )
            .all()
        )
        rows = [r for r in rows if r.shared_in_tenant or r.created_by == p.exam.created_by]
        rng.shuffle(rows)
        for row in rows:
            cand: dict = {
                "node": node.id,
                "code": node.code,
                "name": node.name,
                "module": node.module,
                "book": book_of(node),
                "stem": row.stem,
                "kind": row.kind,
                "question_kind": row.question_kind,
                "points": points,
                "choices": list(row.choices or []),
                "key": row.key or "",
                "solution": row.solution or "",
                "unit": "",
                "rubric": list(row.rubric or []),
                "verified": True,
            }
            if row.sub_questions:
                subs = _scale_sub_questions(row.sub_questions, points)
                cand["sub_questions"] = subs
                if cand["kind"] == "manual":
                    cand["rubric"] = [
                        {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
                        for s in subs
                        for r in (s.get("rubric") or [])
                    ]
            elif cand["kind"] == "manual":
                cand["rubric"] = _scale_rubric(cand["rubric"], points, node.name, cand["key"], "")
            if row.figure_svg:
                cand["figure_svg"] = row.figure_svg
                cand["figure_caption"] = row.figure_caption or ""
            if row.is_innovation:
                cand["is_innovation"] = True
                cand["innovation_type"] = row.innovation_type
                cand["innovation_label"] = row.innovation_label
                cand["context_carrier"] = row.context_carrier
                cand["scaffolding_hints"] = list(row.scaffolding_hints or [])
            if _is_replacement_compatible(cand, old, paper_stem_keys):
                return cand
        return None

    def try_parametric_bank() -> dict | None:
        if old.get("sub_questions") or old.get("question_kind") in ("multi_choice", "experiment") or old.get("kind") == "multi_blank":
            return None
        is_choice = bool(old.get("choices"))
        is_essay = old.get("kind") == "manual" or old.get("question_kind") == "essay_multi_part"
        slot_kind = "choice" if is_choice else ("essay" if is_essay else "blank")
        try:
            cand = generate(
                [(node, 80)],
                80,
                is_choice,
                slots=[slot_kind],
                total_score=points,
                exclude_stems=paper_stems,
                explicit_points=[points],
                allow_basic_structured=False,
            )[0]
        except ValueError:
            return None
        return cand if _is_replacement_compatible(cand, old, paper_stem_keys) else None

    # Search strictly on THIS node across all verified same-node sources
    if old.get("is_innovation"):
        found = try_innovation()
        if found:
            return found

    found = try_structured([tier], allow_basic_struct=False)
    if found:
        return found
    if tier == "basic":
        found = try_structured(["basic"], allow_basic_struct=True)
        if found:
            return found

    if not old.get("is_innovation"):
        found = try_innovation()
        if found:
            return found

    found = try_original_verified()
    if found:
        return found

    found = try_teacher_bank()
    if found:
        return found

    if include_open_bank:
        from app.services.open_bank import sample_clean_open_bank_items

        qk_ob = str(
            old.get("question_kind")
            or ("essay_multi_part" if old.get("sub_questions") else ("single_choice" if old.get("choices") else "blank"))
        )
        ob_cands = sample_clean_open_bank_items(
            node,
            qk_ob,
            points=points,
            tier=tier,
            exclude_stem_families=paper_stem_keys,
            limit=3,
            rng=rng,
        )
        for cand in ob_cands:
            if _is_replacement_compatible(cand, old, paper_stem_keys):
                return cand

    other_tiers = [t for t in ("medium", "hard", "basic") if t != tier]
    found = try_structured(other_tiers, allow_basic_struct=True)
    if found:
        return found

    return try_parametric_bank()


def _renumber(node, tier: str, old: dict, paper_stems: set[str]) -> dict:
    """Replay a matching local generator. Never edit arbitrary numerals in a stem or answer."""
    if (old.get("external_id") or old.get("is_innovation") or str(old.get("provider") or "").startswith("ai-")
            or old.get("kind") not in (None, "", "number", "choice", "multi_blank", "manual")
            or old.get("question_kind") == "multi_choice" or old.get("open_constraints")):
        raise HTTPException(422, "该题不支持本地改数，已保留原题。")
    original = old["stem"]
    for _ in range(4):
        try:
            cand = _generate_single_item(
                node, tier, old, exclude_stems=paper_stems, allow_basic_structured=True,
                accept_stem=lambda stem: same_numeric_template(original, stem),
            )
        except ValueError:
            break
        if not _is_replacement_compatible(cand, old, set()) or not same_numeric_template(original, cand["stem"]):
            continue
        # A multipart template must keep every prompt, mark allocation and answer format.
        def structure(item):
            return [(stem_family(s.get("prompt", "")), s.get("points"), s.get("kind"))
                    for s in item.get("sub_questions") or []]

        if structure(cand) != structure(old) or not cand.get("solution"):
            continue
        if old.get("figure_svg") and not cand.get("figure_svg"):
            # Old rate-only questions sometimes carried an unrelated equilibrium chart.
            if node.code != "SC-19" or (old.get("figure_spec") or {}).get("type") != "chem_curve":
                continue
        return cand
    raise HTTPException(422, "没有匹配的可改数模板或新参数，已保留原题。")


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
    target["needs_teacher_review"] = False
    target["teacher_approved"] = True
    target["verified"] = True
    target["approved_by"] = actor_id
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
    return replace_question(db, p, index, body)


def replace_question(db, p, index, body):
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
    manual = any(i.get("kind") == "manual" for i in p.items)
    unreviewed_external = any(
        bool(i.get("needs_teacher_review"))
        or (str(i.get("provider") or "").startswith("agent:") and not bool(i.get("teacher_approved")))
        for i in p.items
    )
    if p.submission_id:
        raise HTTPException(409, "这份练习已提交")
    if any(
        len(a) > (3000 if i.get("kind") == "manual" else 600 if i.get("kind") == "multi_blank" else 240)
        for i, a in zip(p.items, answers)
    ):
        raise HTTPException(422, "答案过长")
    total = p.total_score
    scores = [round(total * i / len(answers), 2) for i in range(len(answers) + 1)]
    review_reasons: list[str] = []
    if unreviewed_external:
        review_reasons.append("本卷含未经教师核准的外部/Agent 题目，已转入待复核队列，确认后才计入正式掌握度。")
    if force_review_reason:
        review_reasons.append(force_review_reason)
    needs_review_overall = bool(
        manual or unreviewed_external or force_review_reason or (confidence and min(confidence) < 0.8)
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
    for i, (item, answer) in enumerate(zip(p.items, answers)):
        human = item.get("kind") == "manual"
        points = item.get("points", round(scores[i + 1] - scores[i], 2))
        needs_review = human
        if human:
            ok, error, err_type, earned = False, "等待老师按步骤评分", "待阅卷", 0.0
            grade_detail = None
        else:
            grade_result = evaluate_score(item, answer, max_points=points, subject=p.exam.subject)
            ok, error = grade_result["correct"], grade_result.get("error")
            err_type = grade_result.get("error_type")
            earned = grade_result["score"]
            grade_detail = grade_result.get("details")
            needs_review = bool(grade_result.get("needs_review"))
            if needs_review:
                sub.status = "review_needed"
        stem = item["stem"] + (f"（单位 {item['unit']}）" if item.get("kind") and item["unit"] else "")
        sub_text = " ".join(
            f"{s.get('label', '')} {s.get('prompt', '')}".strip() for s in (item.get("sub_questions") or [])
        )
        base_expl = explanation(item)
        diag_note = f"【自动判分诊断】{error}　" if (not human and not ok and error) else ""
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
            ai_analysis=diag_note + base_expl,
            confidence=0 if needs_review else confidence[i] if confidence else 1,
            family_id=str(item.get("family_id") or family_id_of(item)),
            slot_id=str(item.get("slot_id") or f"s{i + 1}"),
            hint_used=bool(hints_used[i]) if hints_used and i < len(hints_used) else False,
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
            total_items = len(p.items)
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
    return _serialize_submission(sub)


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
