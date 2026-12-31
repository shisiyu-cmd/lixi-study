"""Resolve blueprint sections, requested knowledge points and practice evidence into slots."""
from collections import Counter

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.entities import Student
from app.schemas.paper_requests import Blueprint
from app.seeds.knowledge_graph import SUBJECT_LABELS
from app.services.catalog import PEP_BOOK_TITLES, catalog
from app.services.diagnosis.practice import practice_points
from app.services.paper_plan import (
    compatible_innovation_count,
    compatible_innovation_indices,
    compute_module_summary,
    expand_blueprint_sections,
)
from app.services.tiered_bank import EXAM_BLUEPRINTS
from app.services.variants import (
    band_to_tier, book_of, ensure_section_slots, node_progression_key, order_selection_by_slots, plan,
)


def prepare_structure(b: Blueprint):
    bp_map = {item["id"]: item for item in EXAM_BLUEPRINTS}
    bp = bp_map.get(b.blueprint) if b.blueprint else None
    slots: list[str] | None = None
    if bp:
        b.count = bp["count"]
        # Honor explicit teacher difficulty override instead of silently resetting to blueprint default target_p.
        if "target" not in b.model_fields_set:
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
            plan_seed=int(getattr(b, "plan_seed", 0) or 0),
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
        # Only mark slots whose assigned node has a genuinely unused slot-compatible innovation template!
        compat_idxs_by_slot = {
            i: compatible_innovation_indices(
                stage,
                b.subject,
                selection[i][0].code,
                expanded_meta[i]["slot_kind"],
                expanded_meta[i]["question_kind"],
                innovation_only=inn_only,
            )
            for i in non_mc
        }
        essay_back = [i for i in reversed(non_mc) if effective_slots[i] == "essay" and compat_idxs_by_slot[i]]
        other_back = [i for i in reversed(non_mc) if effective_slots[i] != "essay" and compat_idxs_by_slot[i]]
        ordered_inn = essay_back + other_back
        used_inn_pool_idxs: set[int] = set()
        for i in ordered_inn:
            if len(inn_slot_set) >= target_inn:
                break
            free_idx = next((p_idx for p_idx in compat_idxs_by_slot[i] if p_idx not in used_inn_pool_idxs), None)
            if free_idx is not None:
                inn_slot_set.add(i)
                used_inn_pool_idxs.add(free_idx)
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
    from app.services.paper_plan.contracts import default_section_titles
    section_titles = default_section_titles(s["slot_kind"] for s in norm_specs)
    section_notes = {
        "choice": "在每小题给出的四个选项中，只有一项是符合题目要求的。",
        "blank": "请把最简结果（必要时带标准物理/化学单位）填写在题中横线上。",
        "essay": "解答应写出必要的文字说明、方程式和重要演算步骤。",
    }
    qk_notes = {
        "multi_choice": "在每小题给出的四个选项中，有多项符合题目要求。全部选对的得满分，选对但不全的得部分分，有选错的得 0 分。",
        "experiment": "请按实验原理、仪器读数与有效数字规范作答。",
    }
    qk_titles = {
        "multi_choice": "多项选择题",
        "experiment": "实验探究题",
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
        raw_title = (s.get("section") or "").strip()
        raw_note = (s.get("section_note") or "").strip()
        if raw_title:
            title = raw_title
        elif qk in qk_titles:
            title = qk_titles[qk]
        else:
            title = section_titles.get(sk, "一、练习题")
        if raw_note:
            note = raw_note
        elif qk in qk_notes:
            note = qk_notes[qk]
        else:
            note = section_notes.get(sk, "")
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
