"""Unified slot contract & normalization shared by blueprints, plan responses, drafts, papers, and legacy clients."""

from __future__ import annotations

from typing import Any

SLOT_KINDS: tuple[str, ...] = ("choice", "blank", "essay")
LEGACY_SLOT_KIND_ALIASES: dict[str, tuple[str, str]] = {
    "experiment": ("blank", "experiment"),
}
QUESTION_KINDS: tuple[str, ...] = (
    "single_choice",
    "multi_choice",
    "blank",
    "experiment",
    "essay_multi_part",
)
GRADING_KINDS: tuple[str, ...] = (
    "choice",
    "multi_choice",
    "number",
    "text",
    "multi_blank",
    "manual",
    "open_constraint",
)
ALLOWED_QUESTION_KINDS_BY_SLOT: dict[str, set[str]] = {
    "choice": {"single_choice", "multi_choice"},
    "blank": {"blank", "experiment"},
    "essay": {"essay_multi_part", "experiment"},
}
LOCKABLE_FIELDS: tuple[str, ...] = ("node", "question_kind", "points", "tier", "innovation")

def default_section_titles(slots):
    """Number only the sections actually present, in their original order."""
    labels = {"choice": "选择题", "blank": "填空题", "essay": "解答题"}
    return {slot: number + "、" + labels[slot]
            for number, slot in zip("一二三", dict.fromkeys(slots))}



_SECTION_NOTES = {
    "choice": "在每小题给出的四个选项中，只有一项是符合题目要求的。",
    "blank": "请把最简结果（必要时带标准物理/化学单位）填写在题中横线上。",
    "essay": "解答应写出必要的文字说明、方程式和重要演算步骤。",
}


def grading_kind_for(question_kind: str, slot_kind: str = "blank") -> str:
    if question_kind == "single_choice":
        return "choice"
    if question_kind == "multi_choice":
        return "multi_choice"
    if question_kind == "experiment":
        return "multi_blank"
    if question_kind == "essay_multi_part":
        return "manual"
    if slot_kind == "choice":
        return "choice"
    if slot_kind == "essay":
        return "manual"
    return "number"


def _is_mixed_chemistry_theory_slot(code: str, title: str, section_pos: int) -> bool:
    return (
        code.startswith("SC-") and "原理" in title and "实验" in title and section_pos == 0
    ) or (
        code.startswith("JC-") and "定量计算" in title and "实验" in title and section_pos == 2
    )


def infer_question_kind(
    slot_kind: str,
    section_title: str = "",
    *,
    code: str = "",
    section_pos: int = 0,
) -> str:
    title = (section_title or "").strip()
    if slot_kind == "choice":
        if "多项选择" in title or "多选" in title:
            return "multi_choice"
        return "single_choice"
    if slot_kind == "essay":
        if _is_mixed_chemistry_theory_slot(code, title, section_pos):
            return "essay_multi_part"
        if "实验" in title and "实验设计" not in title:
            return "experiment"
        return "essay_multi_part"
    if "实验" in title:
        return "experiment"
    return "blank"


def _allocate_points_fallback(slots: list[str], total_score: int) -> list[int]:
    from app.services.variants import _allocate_points

    return [int(p) for p in _allocate_points(slots, total_score)]


def expand_blueprint_sections(
    bp: dict[str, Any] | None,
    slots: list[str] | None,
    count: int,
    default_total: int,
    default_choice: bool,
) -> list[dict[str, Any]]:
    """Expand a blueprint (or custom slot format) into normalized per-slot contract dicts."""
    sec_specs = bp.get("sections") if bp else None
    expanded: list[dict[str, Any]] = []
    if sec_specs:
        for sec in sec_specs:
            sec_title = str(sec.get("title", ""))
            sec_note = str(sec.get("note", ""))
            raw_slot = str(sec.get("slot", "choice"))
            sec_pts = sec.get("points") or []
            sec_cnt = int(sec.get("count", len(sec_pts) or 1))
            per_slot_qks = sec.get("slot_question_kinds") or []
            sec_qk = sec.get("question_kind")
            sec_min_parts = sec.get("min_parts")

            if raw_slot in LEGACY_SLOT_KIND_ALIASES:
                norm_slot, alias_qk = LEGACY_SLOT_KIND_ALIASES[raw_slot]
            elif raw_slot in SLOT_KINDS:
                norm_slot, alias_qk = raw_slot, None
            else:
                raise ValueError(f"蓝图节「{sec_title}」使用了不支持的答题区类型：{raw_slot}")

            for j in range(sec_cnt):
                pt = int(sec_pts[j]) if j < len(sec_pts) else None
                explicit_qk = (
                    per_slot_qks[j]
                    if j < len(per_slot_qks) and per_slot_qks[j]
                    else (sec_qk or alias_qk)
                )
                qk = explicit_qk or infer_question_kind(norm_slot, sec_title, section_pos=j)
                if qk not in ALLOWED_QUESTION_KINDS_BY_SLOT[norm_slot]:
                    raise ValueError(f"蓝图节「{sec_title}」题型 {qk} 与答题区 {norm_slot} 冲突")
                min_parts = (
                    int(sec_min_parts)
                    if sec_min_parts is not None
                    else (2 if qk == "experiment" else 0)
                )
                expanded.append(
                    {
                        "slot_id": f"s{len(expanded) + 1}",
                        "slot_kind": norm_slot,
                        "question_kind": qk,
                        "grading_kind": grading_kind_for(qk, norm_slot),
                        "min_parts": min_parts,
                        "section": sec_title,
                        "section_note": sec_note,
                        "points": pt,
                        "locked": False,
                        "locked_fields": [],
                    }
                )

    if expanded and len(expanded) >= count:
        trimmed = expanded[:count]
        if any(row["points"] is None for row in trimmed):
            alloc = _allocate_points_fallback([r["slot_kind"] for r in trimmed], default_total or 100)
            for r, p in zip(trimmed, alloc):
                r["points"] = int(p)
        return trimmed

    raw_slots = list(slots) if slots else [("choice" if default_choice else "blank") for _ in range(count)]
    if len(raw_slots) < count:
        raw_slots.extend(["choice" if default_choice else "blank"] * (count - len(raw_slots)))
    raw_slots = raw_slots[:count]

    norm_slots: list[tuple[str, str | None]] = []
    for rs in raw_slots:
        if rs in LEGACY_SLOT_KIND_ALIASES:
            norm_slots.append(LEGACY_SLOT_KIND_ALIASES[rs])
        elif rs in SLOT_KINDS:
            norm_slots.append((rs, None))
        else:
            raise ValueError(f"不支持的答题区类型：{rs}")

    slot_only = [s for s, _ in norm_slots]
    allocated = (
        _allocate_points_fallback(slot_only, default_total)
        if (slots and default_total)
        else [max(1, int(round((default_total or 5 * count) / max(1, count))))] * count
    )
    titles = default_section_titles(slot_only)
    has_mixed = len(titles) > 1
    out: list[dict[str, Any]] = []
    for idx, ((sk, alias_qk), pts) in enumerate(zip(norm_slots, allocated)):
        s_name = titles[sk] if (has_mixed or sk == "essay" or slots) else ""
        s_note = _SECTION_NOTES[sk] if s_name else ""
        qk = alias_qk or infer_question_kind(sk, s_name)
        out.append(
            {
                "slot_id": f"s{idx + 1}",
                "slot_kind": sk,
                "question_kind": qk,
                "grading_kind": grading_kind_for(qk, sk),
                "min_parts": 2 if qk == "experiment" else 0,
                "section": s_name,
                "section_note": s_note,
                "points": int(pts),
                "locked": False,
                "locked_fields": [],
            }
        )
    return out


def normalize_planned_slot(
    raw: dict[str, Any],
    idx: int,
    *,
    default_slot_kind: str = "blank",
    blueprint_meta: dict[str, Any] | None = None,
    code: str = "",
    section_pos: int = 0,
) -> dict[str, Any]:
    """Normalize a single incoming planned slot (new or legacy client) and reject contradictory enums."""
    pos_label = f"第 {idx + 1} 题"
    raw_sk = raw.get("slot_kind")
    raw_qk = raw.get("question_kind")
    section = str(raw.get("section") or "").strip()
    section_note = str(raw.get("section_note") or "").strip()

    alias_qk: str | None = None
    if raw_sk is None or raw_sk == "":
        slot_kind = (blueprint_meta or {}).get("slot_kind") or default_slot_kind
        if slot_kind in LEGACY_SLOT_KIND_ALIASES:
            slot_kind, alias_qk = LEGACY_SLOT_KIND_ALIASES[slot_kind]
    elif raw_sk in LEGACY_SLOT_KIND_ALIASES:
        slot_kind, alias_qk = LEGACY_SLOT_KIND_ALIASES[str(raw_sk)]
    elif raw_sk in SLOT_KINDS:
        slot_kind = str(raw_sk)
    else:
        raise ValueError(f"{pos_label}使用了不支持的答题区类型：{raw_sk}")

    if raw_qk is not None and raw_qk != "":
        if str(raw_qk) not in QUESTION_KINDS:
            raise ValueError(f"{pos_label}使用了不支持的题型：{raw_qk}")
        question_kind = str(raw_qk)
        if alias_qk and question_kind != alias_qk:
            raise ValueError(f"{pos_label}题型冲突：slot_kind={raw_sk} 与 question_kind={question_kind} 不兼容")
    elif alias_qk:
        question_kind = alias_qk
    elif blueprint_meta and blueprint_meta.get("slot_kind") == slot_kind and blueprint_meta.get("question_kind"):
        # Legacy client omitted question_kind: recover from the version-matched blueprint without clearing locks.
        question_kind = str(blueprint_meta["question_kind"])
    else:
        question_kind = infer_question_kind(slot_kind, section, code=code, section_pos=section_pos)

    if question_kind not in ALLOWED_QUESTION_KINDS_BY_SLOT[slot_kind]:
        raise ValueError(
            f"{pos_label}题型冲突：答题区 {slot_kind} 不支持题型 {question_kind}"
        )

    raw_min_parts = raw.get("min_parts")
    if blueprint_meta and blueprint_meta.get("question_kind") == question_kind and raw_min_parts is not None:
        raw_min_parts = max(int(raw_min_parts), int(blueprint_meta.get("min_parts") or 0))
    if raw_min_parts is not None:
        min_parts = int(raw_min_parts)
        if min_parts < 0 or min_parts > 10:
            raise ValueError(f"{pos_label}的最少小问数必须在 0~10 之间")
        if question_kind in ("single_choice", "multi_choice", "blank") and min_parts > 0:
            raise ValueError(f"{pos_label}为单空/选择题，不能要求 {min_parts} 个小问")
    elif blueprint_meta and blueprint_meta.get("question_kind") == question_kind and blueprint_meta.get("min_parts"):
        min_parts = int(blueprint_meta["min_parts"])
    else:
        min_parts = 2 if question_kind == "experiment" else 0

    raw_locked_fields = raw.get("locked_fields") or []
    if not isinstance(raw_locked_fields, list):
        raise ValueError(f"{pos_label}的 locked_fields 必须为数组")
    locked_fields: list[str] = []
    for fld in raw_locked_fields:
        s_fld = str(fld).strip()
        if s_fld not in LOCKABLE_FIELDS:
            raise ValueError(f"{pos_label}包含不支持的锁定字段：{s_fld}")
        if s_fld not in locked_fields:
            locked_fields.append(s_fld)
    locked = bool(raw.get("locked")) or bool(locked_fields)
    if locked and not locked_fields:
        locked_fields = ["node", "question_kind", "points"]

    slot_id = str(raw.get("slot_id") or "").strip() or (blueprint_meta or {}).get("slot_id") or f"s{idx + 1}"
    pts_val = raw.get("points")
    if pts_val is None:
        pts_val = (blueprint_meta or {}).get("points") or (12 if slot_kind == "essay" else 5)
    points = int(pts_val)
    if points < 1 or points > 100:
        raise ValueError(f"{pos_label}的分值必须在 1~100 之间")

    is_innovation = bool(raw.get("is_innovation"))
    if question_kind == "multi_choice" and is_innovation:
        raise ValueError(f"{pos_label}为多项选择题，不支持标记为创新题")

    return {
        "slot_id": slot_id,
        "node_id": int(raw["node_id"]),
        "slot_kind": slot_kind,
        "question_kind": question_kind,
        "grading_kind": grading_kind_for(question_kind, slot_kind),
        "min_parts": min_parts,
        "points": points,
        "tier": raw.get("tier"),
        "band": raw.get("band"),
        "section": section or (blueprint_meta or {}).get("section") or "",
        "section_note": section_note or (blueprint_meta or {}).get("section_note") or "",
        "is_innovation": is_innovation,
        "locked": locked,
        "locked_fields": locked_fields,
    }
