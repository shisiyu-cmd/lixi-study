"""Original numerical exercises. Only built-in callables can supply solutions."""

import ast
import random
import re
import unicodedata
from collections.abc import Callable
from functools import lru_cache
from hashlib import sha256

import pint
import sympy as sp
from ortools.sat.python import cp_model
from app.services.bank_extra import EXTRA
from app.services.diagrams import build_question_figure, resolve_figure_spec
from app.services.tiered_bank import available_tiers_for_code, pick_tier_template


@lru_cache(maxsize=1)
def question_bank_templates():
    """Phase-2 structured bank (252 nodes × medium/hard) instantiated lazily to avoid cycle imports."""
    from app.services.question_bank import build_question_bank_templates
    from app.services.tiered_bank import TierTemplate

    return build_question_bank_templates(TierTemplate)


def _is_numeric_answer(data: dict) -> bool:
    try:
        ans = data.get("answer")
        if ans is None or str(ans).strip() == "":
            return False
        return equal(str(ans), ans)
    except Exception:
        return False


def _candidate_question_bank_templates(
    code: str,
    band: int,
    *,
    slot_kind: str,
    section_title: str,
    allow_text: bool,
    rng,
    seen: set[str],
    allow_basic_structured: bool = False,
    question_kind: str | None = None,
) -> list:
    """Return all eligible Phase-2 structured templates for ``code`` ordered by best tier fit.

    Returns an empty list above band 72 (unless multi-choice/experiment or ``allow_basic_structured``)
    so the basic tier still uses foundational BANK variants first.
    """
    title = section_title or ""
    is_explicit_special = question_kind in ("multi_choice", "experiment")
    is_title_special = question_kind is None and any(word in title for word in ("多项选择", "多选", "实验"))
    if not allow_basic_structured and band > 72 and not (is_explicit_special or is_title_special):
        return []
    pool = question_bank_templates().get(code, [])
    if not pool:
        return []
    tier_pref = "basic" if band > 72 and allow_basic_structured else ("hard" if band <= 52 else "medium")

    def tier_sorted(items):
        items = list(items)
        rng.shuffle(items)  # Stable sort below only randomizes ties within the same tier/depth bucket.
        if tier_pref == "hard" and band <= 48:
            # Prefer true Gaokao-caliber high-depth templates (p_estimate <= 38) on hard/capstone slots.
            return sorted(
                items,
                key=lambda t: (
                    t.tier != tier_pref,
                    0 if t.p_estimate <= 38 else 1,
                    abs(int(t.p_estimate) - int(band)),
                ),
            )
        return sorted(items, key=lambda t: t.tier != tier_pref)

    if question_kind == "multi_choice":
        return tier_sorted([t for t in pool if t.question_style == "multi_choice"])
    if question_kind == "experiment":
        return tier_sorted([t for t in pool if t.question_style == "experiment"])
    if question_kind == "essay_multi_part":
        mp = [t for t in pool if t.question_style == "essay_multi_part"]
        num = [t for t in pool if t.question_style in ("number", "calculation")]
        return tier_sorted(mp) + tier_sorted(num)
    if question_kind == "single_choice":
        eligible = [t for t in pool if t.question_style in ("number", "calculation")]
        eligible.extend(
            t for t in pool if t.question_style == "single_choice"
            and getattr(getattr(t.generator, "__self__", None), "stem", None) not in seen
        )
        return tier_sorted(eligible)
    if question_kind == "blank":
        out = tier_sorted([t for t in pool if t.question_style in ("number", "calculation")])
        if allow_text:
            out.extend(tier_sorted([t for t in pool if t.question_style == "text"]))
        return out

    if slot_kind == "choice":
        if "多项选择" in title or "多选" in title:
            return tier_sorted([t for t in pool if t.question_style == "multi_choice"])
        eligible = [t for t in pool if t.question_style in ("number", "calculation")]
        eligible.extend(
            t for t in pool if t.question_style == "single_choice"
            and getattr(getattr(t.generator, "__self__", None), "stem", None) not in seen
        )
        return tier_sorted(eligible)

    if slot_kind == "essay":
        from app.services.paper_plan.contracts import infer_question_kind

        mp = [t for t in pool if t.question_style == "essay_multi_part"]
        exp = [t for t in pool if t.question_style == "experiment"]
        num = [t for t in pool if t.question_style in ("number", "calculation")]
        # Mixed chemistry theory slots are normalized by generate() before selection.
        # Use the planner's rule here too: an inquiry essay need not be a lab blank.
        if infer_question_kind(slot_kind, title) == "experiment":
            return tier_sorted(exp) + tier_sorted(mp) + tier_sorted(num)
        return tier_sorted(mp) + tier_sorted(num)

    # blank slot
    out = []
    if "实验" in title:
        out.extend(tier_sorted([t for t in pool if t.question_style == "experiment"]))
    out.extend(tier_sorted([t for t in pool if t.question_style in ("number", "calculation")]))
    if allow_text:
        out.extend(tier_sorted([t for t in pool if t.question_style == "text"]))
    return out


def _pick_question_bank_template(code: str, band: int, *, slot_kind: str, section_title: str, allow_text: bool, rng, seen: set[str]):
    cands = _candidate_question_bank_templates(
        code, band, slot_kind=slot_kind, section_title=section_title, allow_text=allow_text, rng=rng, seen=seen
    )
    return cands[0] if cands else None


def _template_style_available(code: str, style: str) -> bool:
    return any(t.question_style == style for t in question_bank_templates().get(code, []))


def _mixed_chemistry_problem(code, title, position):
    # In a mixed section, reserve only the theory/calculation slot. Leave labs intact.
    return (code.startswith("SC-") and "原理" in title and "实验" in title and position == 0
            or code.startswith("JC-") and "定量计算" in title and "实验" in title and position == 2)


def _flatten_section_slots(section_specs: list[dict]) -> list[tuple[str, str, str | None]]:
    from app.services.paper_plan.contracts import LEGACY_SLOT_KIND_ALIASES

    flat: list[tuple[str, str, str | None]] = []
    for sec in section_specs:
        title = str(sec.get("title", ""))
        raw_slot = str(sec.get("slot", "choice"))
        if raw_slot in LEGACY_SLOT_KIND_ALIASES:
            slot, alias_qk = LEGACY_SLOT_KIND_ALIASES[raw_slot]
        else:
            slot, alias_qk = raw_slot, None
        count = int(sec.get("count", len(sec.get("points") or []) or 1))
        per_slot_qks = sec.get("slot_question_kinds") or []
        sec_qk = sec.get("question_kind") or alias_qk
        for j in range(count):
            qk = per_slot_qks[j] if j < len(per_slot_qks) and per_slot_qks[j] else sec_qk
            flat.append((slot, title, qk))
    return flat


def ensure_section_slots(
    selection,
    pool,
    section_specs,
    *,
    innovation_only: bool = False,
    stage: str | None = None,
    subject: str | None = None,
    locked_indices: set[int] | None = None,
    plan_seed: int = 0,
):
    """Swap planned nodes so blueprint experiment / multi-choice / innovation sections are backed by real templates."""
    if not section_specs:
        return selection
    import hashlib
    from app.services.paper_plan.contracts import infer_question_kind
    from app.services.paper_plan.validate import compatible_innovation_codes, compatible_innovation_count

    if plan_seed:
        seed_bytes = hashlib.sha256(f"slots:{int(plan_seed)}:{stage or ''}:{subject or ''}".encode("utf-8")).digest()
        slot_rng: Any = random.Random(int.from_bytes(seed_bytes[:8], "big"))
    else:
        slot_rng = random

    flat = _flatten_section_slots(section_specs)
    sel = list(selection)
    locked = set(locked_indices or ())

    # For innovation_only blueprints, assign slots using MRV (most constrained slot type first)
    # strictly within the authorized pool so every slot has a genuine slot-compatible innovation item.
    if innovation_only and stage and subject:
        from collections import Counter

        used_codes: set[str] = set()
        inn_slot_usage: Counter[tuple[str, str, str]] = Counter()
        slot_qks: list[str] = []
        for idx, (slot, title, explicit_qk) in enumerate(flat[: len(sel)]):
            node, _ = sel[idx]
            sec_pos = sum(1 for s, t, _ in flat[:idx] if s == slot and t == title)
            qk = explicit_qk or infer_question_kind(slot, title, code=node.code, section_pos=sec_pos)
            slot_qks.append(qk)
            if idx in locked:
                used_codes.add(node.code)
                inn_slot_usage[(node.code, slot, qk)] += 1

        unlocked_order = sorted(
            [i for i in range(min(len(flat), len(sel))) if i not in locked],
            key=lambda i: (
                len([
                    n for n in pool
                    if n.code in compatible_innovation_codes(stage, subject, flat[i][0], slot_qks[i], innovation_only=True)
                ]),
                i,
            ),
        )
        for idx in unlocked_order:
            slot, title, _ = flat[idx]
            qk = slot_qks[idx]
            node, band = sel[idx]
            compat_codes = compatible_innovation_codes(stage, subject, slot, qk, innovation_only=True)
            candidates = [
                n
                for n in pool
                if n.code in compat_codes
                and compatible_innovation_count(stage, subject, n.code, slot, qk, innovation_only=True)
                > inn_slot_usage[(n.code, slot, qk)]
            ]
            if not candidates:
                raise ValueError(
                    f"第 {idx + 1} 题（{title or qk}）在当前教材范围内缺少兼容的创新题母题，请扩大教材范围或改用普通组卷"
                )
            chosen = min(
                candidates,
                key=lambda n: (
                    n.code in used_codes,
                    n.code != node.code,
                    getattr(n, "module", "") != getattr(node, "module", ""),
                    book_of(n),
                    getattr(n, "difficulty", 3),
                    n.code,
                ),
            )
            sel[idx] = (chosen, band)
            used_codes.add(chosen.code)
            inn_slot_usage[(chosen.code, slot, qk)] += 1

        # Re-order unlocked contiguous same-(slot, title, qk) groups strictly low->high book
        subkeys = [(flat[k][0], flat[k][1], slot_qks[k]) for k in range(min(len(flat), len(sel)))]
        i = 0
        while i < len(subkeys):
            key = subkeys[i]
            j = i + 1
            while j < len(subkeys) and subkeys[j] == key:
                j += 1
            free_idxs = [k for k in range(i, j) if k not in locked]
            if len(free_idxs) > 1:
                sec_nodes = sorted((sel[k][0] for k in free_idxs), key=node_progression_key)
                sec_bands = sorted((sel[k][1] for k in free_idxs), reverse=True)
                for k, (nd, bd) in zip(free_idxs, zip(sec_nodes, sec_bands)):
                    sel[k] = (nd, bd)
            i = j
        return sel

    used = {n.code for n, _ in sel}
    reserved: set[tuple[str, str]] = set()
    lab_index = 0
    essay_index = 0
    resolved_qks: list[str] = []
    for idx, (slot, title, explicit_qk) in enumerate(flat[: len(sel)]):
        node, band = sel[idx]
        sec_pos = sum(1 for s, t, _ in flat[:idx] if s == slot and t == title)
        qk = explicit_qk or infer_question_kind(slot, title, code=node.code, section_pos=sec_pos)
        resolved_qks.append(qk)
        if idx in locked:
            reserved.add((qk, node.code))
            continue
        preferred = ()
        if slot == "essay" and node.code.startswith("JM-") and qk == "essay_multi_part":
            want = "essay_multi_part"
        elif explicit_qk is not None:
            if explicit_qk == "experiment":
                want = "experiment"
                if node.code.startswith("SP-"):
                    preferred = (
                        ("SP-01", "SP-03", "SP-04", "SP-07", "SP-08", "SP-24")
                        if lab_index % 2 == 0
                        else ("SP-10", "SP-28", "SP-14")
                    )
                    lab_index += 1
            elif explicit_qk == "multi_choice":
                want = "multi_choice"
            elif explicit_qk == "essay_multi_part":
                if slot == "essay" and _mixed_chemistry_problem(node.code, title, sec_pos):
                    want = "essay_multi_part"
                    preferred = (
                        ("SC-06", "SC-07", "SC-18")
                        if node.code.startswith("SC-")
                        else (
                            "JC-01", "JC-02", "JC-03", "JC-06", "JC-07", "JC-08", "JC-14",
                            "JC-15", "JC-16", "JC-18", "JC-21", "JC-22",
                        )
                    )
                elif node.code.startswith(("JP-", "JB-", "SB-", "JC-", "SC-")):
                    want = "essay_multi_part"
                elif node.code.startswith(("SM-", "SP-")):
                    want = "essay_multi_part"
                    groups = (
                        (("SM-08", "SM-10"), ("SM-13",), ("SM-38",), ("SM-16", "SM-30"), ("SM-05", "SM-06", "SM-40"))
                        if node.code.startswith("SM-")
                        else (("SP-01", "SP-04"), ("SP-23", "SP-10"), ("SP-11", "SP-13"))
                    )
                    preferred = groups[essay_index % len(groups)]
                    essay_index += 1
                else:
                    continue
            else:
                continue
        elif slot == "essay" and _mixed_chemistry_problem(node.code, title, sec_pos):
            want = "essay_multi_part"
            preferred = ("SC-06", "SC-07", "SC-18") if node.code.startswith("SC-") else (
                "JC-01", "JC-02", "JC-03", "JC-06", "JC-07", "JC-08", "JC-14",
                "JC-15", "JC-16", "JC-18", "JC-21", "JC-22",
            )
        elif slot in ("blank", "essay") and "实验" in title and "实验设计" not in title:
            want = "experiment"
            if node.code.startswith("SP-"):
                preferred = (("SP-01", "SP-03", "SP-04", "SP-07", "SP-08", "SP-24")
                             if lab_index % 2 == 0 else ("SP-10", "SP-28", "SP-14"))
                lab_index += 1
        elif slot == "choice" and ("多项选择" in title or "多选" in title):
            want = "multi_choice"
        elif slot == "essay" and node.code.startswith(("JP-", "JB-", "SB-", "JC-", "SC-")):
            want = "essay_multi_part"
        elif slot == "essay" and node.code.startswith(("SM-", "SP-")):
            want = "essay_multi_part"
            groups = (
                (("SM-08", "SM-10"), ("SM-13",), ("SM-38",), ("SM-16", "SM-30"), ("SM-05", "SM-06", "SM-40"))
                if node.code.startswith("SM-") else
                (("SP-01", "SP-04"), ("SP-23", "SP-10"), ("SP-11", "SP-13"))
            )
            preferred = groups[essay_index % len(groups)]
            essay_index += 1
        else:
            continue
        candidates = [n for n in pool if _template_style_available(n.code, want)]
        if not candidates:
            if want == "essay_multi_part" and node.code.startswith(("SM-", "SP-")):
                raise ValueError("当前教材范围缺少多小问解答题，请扩大范围或改用自定义练习")
            continue
        # 初中三问已有独立的高难度模板。只靠考点默认难度排序，会使末尾大题
        # 反复命中同几个考点。与本卷普通题交换考点，保留入选弱项、各题分值和难度档。
        if want == "essay_multi_part" and node.code.startswith(("JP-", "JC-", "JB-")):
            eligible = {n.code for n in candidates if not preferred or n.code in preferred}
            available = [
                j for j, (other, _) in enumerate(sel[:idx + 1])
                if j not in locked and other.code in eligible and (want, other.code) not in reserved
                and (j == idx or (flat[j][0] in ("choice", "blank")
                     and resolved_qks[j] not in ("experiment", "multi_choice")
                     and not any(w in flat[j][1] for w in ("实验", "多项选择", "多选"))))
            ]
            if available:
                j = slot_rng.choice(available)
                chosen, other_band = sel[j]
                sel[j] = (node, other_band)
                sel[idx] = (chosen, band)
                reserved.add((want, chosen.code))
                continue
        # Never go outside the authorised book/node pool. Prefer distinct topics per section,
        # ordering ties from lower book/grade to higher book/grade.
        chosen = min(candidates, key=lambda n: (
            (want, n.code) in reserved, bool(preferred) and n.code not in preferred,
            n.code != node.code and n.code in used, n.code != node.code,
            getattr(n, "module", "") != getattr(node, "module", ""),
            book_of(n), getattr(n, "difficulty", 3), n.code,
        ))
        sel[idx] = (chosen, band)
        used.add(chosen.code)
        reserved.add((want, chosen.code))

    # Re-order nodes within every contiguous section (preserving mixed-chemistry sub-groups & explicit question_kind)
    # strictly from low-grade/earlier-book to high-grade/later-book, while keeping monotonically
    # decreasing bands (increasing difficulty).
    subkeys = [
        (
            flat[k][0],
            flat[k][1],
            resolved_qks[k],
            flat[k][0] == "essay"
            and _mixed_chemistry_problem(
                sel[k][0].code, flat[k][1], sum(1 for s, t, _ in flat[:k] if s == flat[k][0] and t == flat[k][1])
            ),
        )
        for k in range(min(len(flat), len(sel)))
    ]
    i = 0
    while i < len(subkeys):
        key = subkeys[i]
        j = i + 1
        while j < len(subkeys) and subkeys[j] == key:
            j += 1
        free_idxs = [k for k in range(i, j) if k not in locked]
        if len(free_idxs) > 1:
            sec_nodes = sorted((sel[k][0] for k in free_idxs), key=node_progression_key)
            sec_bands = sorted((sel[k][1] for k in free_idxs), reverse=True)
            for k, (nd, bd) in zip(free_idxs, zip(sec_nodes, sec_bands)):
                sel[k] = (nd, bd)
        i = j
    return sel


def order_selection_by_slots(selection, slots: list[str] | None = None, section_specs: list[dict] | None = None):
    """Order nodes from lower grade/book to higher grade/book within each contiguous section/slot group."""
    sel = list(selection)
    if not sel:
        return sel
    if section_specs:
        from app.services.paper_plan.contracts import infer_question_kind

        flat = _flatten_section_slots(section_specs)
        base_keys = flat[: len(sel)]
        if len(base_keys) < len(sel):
            base_keys.extend([("default", "", None)] * (len(sel) - len(base_keys)))
        keys = [
            (
                base_keys[k][0],
                base_keys[k][1],
                base_keys[k][2]
                or infer_question_kind(
                    base_keys[k][0],
                    base_keys[k][1],
                    code=sel[k][0].code,
                    section_pos=sum(1 for s, t, _ in base_keys[:k] if s == base_keys[k][0] and t == base_keys[k][1]),
                ),
                base_keys[k][0] == "essay"
                and _mixed_chemistry_problem(
                    sel[k][0].code,
                    base_keys[k][1],
                    sum(1 for s, t, _ in base_keys[:k] if s == base_keys[k][0] and t == base_keys[k][1]),
                ),
            )
            for k in range(len(sel))
        ]
    elif slots:
        keys = [(s, s, False) for s in slots[: len(sel)]]
        if len(keys) < len(sel):
            keys.extend([("default", "", False)] * (len(sel) - len(keys)))
    else:
        keys = [("all", "all", False)] * len(sel)

    i = 0
    while i < len(sel):
        k0 = keys[i]
        j = i + 1
        while j < len(sel) and keys[j] == k0:
            j += 1
        sec_nodes = [sel[idx][0] for idx in range(i, j)]
        sec_bands = sorted((sel[idx][1] for idx in range(i, j)), reverse=True)
        sec_nodes.sort(key=node_progression_key)
        for offset, (nd, bd) in enumerate(zip(sec_nodes, sec_bands)):
            sel[i + offset] = (nd, bd)
        i = j
    return sel


def _scale_sub_questions(subs: list[dict], target_points: int | None) -> list[dict]:
    """Scale per-sub-question points so their sum matches the allocated paper item points."""
    subs = [dict(s) for s in subs or []]
    if not subs:
        return subs
    raw_total = sum(max(1, int(s.get("points", 1) or 1)) for s in subs)
    total = int(target_points) if target_points else raw_total
    if total == raw_total:
        return subs
    weights = [max(1, int(s.get("points", 1) or 1)) for s in subs]
    # Largest-remainder style split preserving at least 1 point per sub-question
    if total < len(subs):
        total = len(subs)
    scaled = [max(1, int(total * w / raw_total)) for w in weights]
    diff = total - sum(scaled)
    order = sorted(range(len(subs)), key=lambda i: (total * weights[i] / raw_total - scaled[i], weights[i]), reverse=True)
    idx = 0
    while diff > 0:
        scaled[order[idx % len(order)]] += 1
        diff -= 1
        idx += 1
    while diff < 0:
        for i in reversed(order):
            if scaled[i] > 1 and diff < 0:
                scaled[i] -= 1
                diff += 1
    for s, p in zip(subs, scaled):
        old = max(1, int(s.get("points", 1) or 1))
        s["points"] = int(p)
        if s.get("rubric"):
            from app.services.question_bank.common import sub_rubric

            s["rubric"] = sub_rubric(int(p), [(r.get("name", "关键步骤"), r.get("points", 1)) for r in s["rubric"]])
    return subs


_UNIT_CN_MAP = (
    ("焦耳每千克摄氏度", "J/(kg*degC)"),
    ("焦每千克摄氏度", "J/(kg*degC)"),
    ("米每二次方秒", "m/s^2"),
    ("米每平方秒", "m/s^2"),
    ("千米每小时", "km/h"),
    ("公里每小时", "km/h"),
    ("克每立方厘米", "g/cm^3"),
    ("千克每立方米", "kg/m^3"),
    ("千焦每摩尔", "kJ/mol"),
    ("焦耳每千克", "J/kg"),
    ("焦每千克", "J/kg"),
    ("千米每时", "km/h"),
    ("摩尔每升", "mol/L"),
    ("米每秒", "m/s"),
    ("米/秒²", "m/s^2"),
    ("米/秒^2", "m/s^2"),
    ("米/秒", "m/s"),
    ("千米/时", "km/h"),
    ("千米/小时", "km/h"),
    ("公里/小时", "km/h"),
    ("克/立方厘米", "g/cm^3"),
    ("千克/立方米", "kg/m^3"),
    ("摩尔/升", "mol/L"),
    ("千焦/摩尔", "kJ/mol"),
    ("焦/千克", "J/kg"),
    ("立方厘米", "cm^3"),
    ("立方米", "m^3"),
    ("平方厘米", "cm^2"),
    ("平方米", "m^2"),
    ("毫秒", "ms"),
    ("毫升", "mL"),
    ("毫米", "mm"),
    ("厘米", "cm"),
    ("分米", "dm"),
    ("千米", "km"),
    ("千克", "kg"),
    ("毫克", "mg"),
    ("分钟", "min"),
    ("小时", "h"),
    ("千欧姆", "kohm"),
    ("兆欧姆", "Mohm"),
    ("欧姆", "ohm"),
    ("摄氏度", "degC"),
    ("开尔文", "K"),
    ("牛顿", "N"),
    ("帕斯卡", "Pa"),
    ("焦耳", "J"),
    ("瓦特", "W"),
    ("伏特", "V"),
    ("安培", "A"),
    ("千帕", "kPa"),
    ("千瓦", "kW"),
    ("千焦", "kJ"),
    ("千欧", "kohm"),
    ("兆欧", "Mohm"),
    ("毫安", "mA"),
    ("毫伏", "mV"),
    ("微法", "uF"),
    ("微米", "um"),
    ("纳米", "nm"),
    ("米", "m"),
    ("秒", "s"),
    ("克", "g"),
    ("牛", "N"),
    ("焦", "J"),
    ("瓦", "W"),
    ("伏", "V"),
    ("安", "A"),
    ("欧", "ohm"),
    ("帕", "Pa"),
    ("升", "L"),
    ("度", "degree"),
)

_COUNT_CLASSIFIERS: frozenset[str] = frozenset(
    ("个", "条", "倍", "只", "次", "种", "对", "份", "根", "段", "组", "人", "粒", "颗", "株", "枚", "块", "支", "盏", "名", "道", "页")
)

# Balanced parenthesized compound unit tokens like mol/(L*s), J/(kg*degC), m/s^2, kg*m/s^2
_UNIT_ATOM = r"(?:[A-Za-zΩμ℃°]+(?:\^?-?[1-3])?|\([A-Za-zΩμ℃°]+(?:[·*⋅/][A-Za-zΩμ℃°]+(?:\^?-?[1-3])?)*\)(?:\^?-?[1-3])?)"
_UNIT_EXPR_RE = re.compile(
    rf"^(?P<num>.+?)\s*(?P<unit>{_UNIT_ATOM}(?:[·*⋅/]{_UNIT_ATOM})*)$"
)
_UNIT_SCALE_PREFIX_RE = re.compile(
    r"^(?:[×*·⋅]\s*)?10\s*(?:\^\s*\{?([+-]?\d{1,2})\}?|([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))\s+(.+)$"
)


def _normalize_unit_str(raw_unit: str) -> str:
    u = (raw_unit or "").strip()
    if not u:
        return ""
    u = re.sub(r"\^\{\s*([+-]?\d{1,2})\s*\}", r"^\1", u)
    u = (
        u.replace("％", "%")
        .replace("（", "(")
        .replace("）", ")")
        .replace("／", "/")
        .replace("⁻¹", "^-1")
        .replace("⁻²", "^-2")
        .replace("⁻³", "^-3")
        .replace("²", "^2")
        .replace("³", "^3")
        .replace("−", "-")
        .replace("－", "-")
        .replace("·", "*")
        .replace("⋅", "*")
        .replace("×", "*")
    )
    if u == "%" or u in _COUNT_CLASSIFIERS:
        return u
    for cn, en in _UNIT_CN_MAP:
        if cn in u:
            u = u.replace(cn, en)
    u = (
        u.replace("kΩ", "kohm")
        .replace("MΩ", "Mohm")
        .replace("Ω", "ohm")
        .replace("μ", "u")
        .replace("℃", "degC")
        .replace("°C", "degC")
        .replace("°", "degree")
    )
    # Normalize negative exponents like m*s^-1 -> m/s, mol*L^-1 -> mol/L
    u = re.sub(r"\*([A-Za-z]+)\^-1\b", r"/\1", u)
    u = re.sub(r"\*([A-Za-z]+)\^-([23])\b", r"/\1^\2", u)
    return u.strip()


def parse_unit_spec(raw_unit: str) -> tuple[str, sp.Expr, str]:
    """Parse a target or supplied unit string into ``(kind, scale, canonical_unit)``.

    - ``("none", 1, "")``: dimensionless / no unit
    - ``("percent", 1, "%")``: percentage points (e.g. unit='%', expected='80' <-> '80%' <-> '80 %')
    - ``("classifier", 1, "倍")``: exact Chinese countable classifier (whitelist only, never interchangeable)
    - ``("physical", 10**k, pint_unit)``: physical unit with optional leading power-of-10 scale (e.g. '10^-4 T')
    Raises ``ValueError`` if ``raw_unit`` is non-empty and unrecognized/invalid.
    """
    raw = (raw_unit or "").strip().replace("％", "%").replace("（", "(").replace("）", ")").replace("／", "/")
    if not raw:
        return "none", sp.Integer(1), ""
    if raw == "%":
        return "percent", sp.Integer(1), "%"
    if raw in _COUNT_CLASSIFIERS:
        return "classifier", sp.Integer(1), raw

    scale: sp.Expr = sp.Integer(1)
    unit_part = raw
    m_scale = _UNIT_SCALE_PREFIX_RE.fullmatch(raw)
    if m_scale:
        exp_str = m_scale.group(1) or m_scale.group(2).translate(_SUP_MAP)
        exp_i = int(exp_str)
        if not -40 <= exp_i <= 40:
            raise ValueError("单位倍率超出范围")
        scale = sp.Integer(10) ** exp_i
        unit_part = m_scale.group(3).strip()

    norm = _normalize_unit_str(unit_part)
    if not norm or norm == "%" or norm in _COUNT_CLASSIFIERS:
        if scale != 1:
            raise ValueError("单位格式无效")
        if norm == "%":
            return "percent", sp.Integer(1), "%"
        if norm in _COUNT_CLASSIFIERS:
            return "classifier", sp.Integer(1), norm
        raise ValueError("单位格式无效")
    # Validate physical unit with pint (reject garbage like '哈哈' or unbalanced parens)
    if not re.search(r"[A-Za-z]", norm):
        raise ValueError(f"无法识别单位：{raw_unit}")
    try:
        units().Unit(norm)
    except Exception as exc:
        raise ValueError(f"无法识别单位：{raw_unit}") from exc
    return "physical", scale, norm


def _split_value_and_unit(raw: str) -> tuple[str, str]:
    text = (raw or "").strip()
    if not text:
        return "", ""
    # Normalize LaTeX brace exponents, Unicode superscript exponents & fullwidth punctuation on unit tails
    probe = re.sub(r"\^\{\s*([+-]?\d{1,2})\s*\}", r"^\1", text)
    probe = (
        probe.replace("％", "%")
        .replace("（", "(")
        .replace("）", ")")
        .replace("／", "/")
        .replace("⁻¹", "^-1")
        .replace("⁻²", "^-2")
        .replace("⁻³", "^-3")
        .replace("²", "^2")
        .replace("³", "^3")
    )
    # 1. Trailing percent sign (reject repeated '%%' / '% %' by NOT stripping them)
    if probe.endswith("%"):
        head = probe[:-1].strip()
        if head and not head.endswith("%"):
            return head, "%"
        return text, ""
    # 2. Trailing Chinese compound/physical units (longest-first, so 米/秒 matches before 秒!)
    for cn, en in _UNIT_CN_MAP:
        if probe.endswith(cn):
            head = probe[: -len(cn)].strip()
            if head:
                return head, en
    # 3. Trailing Chinese countable classifiers (exact single-char whitelist, e.g. 400倍, 3个, 128条, 500只)
    if len(probe) >= 2 and probe[-1] in _COUNT_CLASSIFIERS:
        head = probe[:-1].strip()
        if head and re.search(r"[0-9)０-９]$", head):
            return head, probe[-1]
    # 4. Trailing Ω / ℃ / ° directly
    for sym, en in (("kΩ", "kohm"), ("MΩ", "Mohm"), ("Ω", "ohm"), ("℃", "degC"), ("°C", "degC"), ("°", "degree")):
        if probe.endswith(sym):
            head = probe[: -len(sym)].strip()
            if head:
                return head, en
    # 5. Trailing compound unit with Chinese numerator/denominator, e.g. J/(kg·℃) -> normalize tail after space first
    m_sp = re.fullmatch(r"(?P<num>.+?)\s+(?P<unit>[^\s]+)", probe)
    if m_sp:
        n_cand, u_cand = m_sp.group("num").strip(), m_sp.group("unit").strip()
        if u_cand and re.search(r"[A-Za-zΩμ℃°]", u_cand) and not re.fullmatch(r"[eE][+-]?\d+|pi|sqrt", u_cand, re.I):
            try:
                parse_unit_spec(u_cand)
                return n_cand, u_cand
            except ValueError:
                pass
    # 6. Glued or spaced ASCII/parenthesized physical unit tail (e.g. 0.2mol/(L·s), 5m/s, 2.5×10^-4 T, 2e8 m/s)
    m = _UNIT_EXPR_RE.fullmatch(probe)
    if not m:
        return text, ""
    num_part, unit_part = m.group("num").strip(), m.group("unit").strip()
    # Guard against matching scientific notation 'e'/'E' or 'pi' or 'sqrt' as a unit
    low_u = unit_part.lower()
    if low_u in ("pi", "sqrt", "e") or re.fullmatch(r"e[+-]?\d+", low_u):
        return text, ""
    if num_part.endswith(("e", "E")) and re.fullmatch(r"[+-]?\d+", unit_part):
        return text, ""
    # Ensure unit_part actually contains a unit letter/symbol (not pure '(2)')
    if not re.search(r"[A-Za-zΩμ℃°]", unit_part):
        return text, ""
    return num_part, unit_part


def _expand_latex_frac_and_sqrt(s: str) -> str:
    # Iteratively expand nested \frac/\dfrac/\tfrac{a}{b} and \sqrt{a} safely (max 6 passes)
    for _ in range(6):
        prev = s
        s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
        s = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", s)
        if s == prev:
            break
    # Handle Unicode √3, √(2+1), √12.5
    s = re.sub(r"√\(([^()]+)\)", r"sqrt(\1)", s)
    s = re.sub(r"√(\d+(?:\.\d+)?)", r"sqrt(\1)", s)
    return s


_SUP_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_FW_NUM_MAP = str.maketrans("０１２３４５６７８９．＋－／（）", "0123456789.+-/()")


def _expand_unicode_superscripts(s: str) -> str:
    return re.sub(r"([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: f"^({m.group(1).translate(_SUP_MAP)})", s)


def value(s):
    # No eval/sympify on input. Limit expression size, nesting, and powers.
    raw = ("" if s is None else str(s)).strip()
    if not raw or len(raw) > 100:
        raise ValueError
    raw = raw.strip("$").strip()
    raw = raw.translate(_FW_NUM_MAP)
    raw = raw.replace(r"\left", "").replace(r"\right", "")
    raw = raw.replace(r"\times", "*").replace(r"\cdot", "*").replace(r"\div", "/")
    raw = raw.replace(r"\pi", "pi").replace("π", "pi")
    raw = _expand_unicode_superscripts(raw)
    raw = raw.replace("×", "*").replace("·", "*").replace("⋅", "*").replace("÷", "/").replace("−", "-").replace("–", "-").replace("－", "-").replace("—", "-")
    # Normalize LaTeX brace exponents like 10^{-6} -> 10**(-6)
    raw = re.sub(r"\^\{([^{}]+)\}", r"**(\1)", raw)
    raw = raw.replace("^", "**")
    raw = _expand_latex_frac_and_sqrt(raw)
    # Normalize scientific notation like 1.5e-3 or 2E+4 -> (1.5*10**(-3))
    raw = re.sub(
        r"(?<![A-Za-z_])(\d+(?:\.\d+)?)[eE]([+-]?\d+)",
        r"(\1*10**(\2))",
        raw,
    )
    # Insert implicit multiplication: 2sqrt(3) -> 2*sqrt(3), 3pi -> 3*pi, 2(3) -> 2*(3), )( -> )*(
    raw = re.sub(r"(?<=[0-9)])(?=(?:sqrt|pi|\())", "*", raw)
    raw = re.sub(r"(?<=pi)(?=[0-9(])", "*", raw)
    if not re.fullmatch(r"(?:sqrt|pi|[0-9.+*/() -])+", raw):
        raise ValueError
    tree = ast.parse(raw, mode="eval")
    if len(list(ast.walk(tree))) > 48:
        raise ValueError

    def visit(n):
        if isinstance(n, ast.Constant) and type(n.value) in (float, int) and abs(n.value) < 1e15:
            return sp.Rational(str(n.value))
        if isinstance(n, ast.Name) and n.id == "pi":
            return sp.pi
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = visit(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == "sqrt"
            and len(n.args) == 1
        ):
            arg = visit(n.args[0])
            if arg.is_real and float(arg.evalf()) >= 0:
                return sp.sqrt(arg)
            raise ValueError
        if isinstance(n, ast.BinOp):
            a, b = visit(n.left), visit(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div) and b != 0:
                return a / b
            if (
                isinstance(n.op, ast.Pow)
                and b.is_Integer
                and not any(isinstance(nested, ast.Pow) for nested in ast.walk(n.left))
            ):
                exp_i = int(b)
                if a == 0 and exp_i <= 0:
                    raise ValueError
                # Allow physical/chemical scientific base-10 exponents (e.g. Avogadro 10^23, Planck 10^-34)
                if a == 10 and -40 <= exp_i <= 40:
                    return a**b
                if -12 <= exp_i <= 12 and not (exp_i > 6 and abs(float(a.evalf())) > 100):
                    return a**b
        raise ValueError

    return visit(tree.body)


@lru_cache
def units():
    return pint.UnitRegistry()


def _convert_physical_exact(magnitude: sp.Expr, su: str, tu: str) -> sp.Expr:
    if su == tu:
        return magnitude
    registry = units()
    zero = registry.Quantity(0, su).to(tu).magnitude
    one = registry.Quantity(1, su).to(tu).magnitude
    offset = sp.nsimplify(float(zero), tolerance=1e-9, rational=True)
    scale = sp.nsimplify(float(one - zero), tolerance=1e-9, rational=True)
    return magnitude * scale + offset


def _value_in_unit_spec(raw: str, target_spec: tuple[str, sp.Expr, str]) -> sp.Expr:
    """Parse ``raw`` into the scale and unit defined by ``target_spec``."""
    t_kind, t_scale, t_unit = target_spec
    num, supplied = _split_value_and_unit(raw)
    if not supplied:
        return value(raw)

    s_kind, s_scale, s_unit = parse_unit_spec(supplied)
    magnitude = value(num)

    if t_kind == "none":
        if s_kind == "percent":
            return magnitude / sp.Integer(100)
        # A dimensionless answer must not silently discard a physical or classifier unit.
        raise ValueError(f"无单位题目不可附带单位「{supplied}」")

    if t_kind == "percent":
        if s_kind == "percent":
            return magnitude
        raise ValueError(f"单位「{supplied}」与要求单位「%」不匹配")

    if t_kind == "classifier":
        if s_kind == "classifier" and s_unit == t_unit:
            return magnitude
        raise ValueError(f"量词「{supplied}」与要求单位「{t_unit}」不匹配")

    # t_kind == "physical"
    if s_kind != "physical":
        raise ValueError(f"单位「{supplied}」与要求单位「{t_unit}」量纲不匹配")
    eff_mag = magnitude * s_scale
    in_base = _convert_physical_exact(eff_mag, s_unit, t_unit)
    return in_base / t_scale if t_scale != 1 else in_base


def _value_in_unit(raw: str, target_unit: str = "") -> sp.Expr:
    """Convert the entire quantity, preserving exact values through affine conversions."""
    spec = parse_unit_spec(target_unit)
    return _value_in_unit_spec(raw, spec)


def parse_standard_numeric(expected, unit: str = "") -> tuple[sp.Expr, tuple[str, sp.Expr, str]]:
    """Parse and validate a standard numeric answer + optional target unit into ``(expected_value, target_spec)``.

    Pure, deterministic, reusable across save/dispatch validation AND grading:
    - Preserves numeric ``0``.
    - Normalizes compatible inline units on ``expected`` (e.g. key='5米/秒', unit='m/s' -> 5 in m/s).
    - Raises ``ValueError`` if key is empty/unparseable/non-finite or unit-incompatible (e.g. key='5 kg', unit='m/s').
    """
    exp_str = "" if expected is None else str(expected).strip()
    if not exp_str:
        raise ValueError("缺少数值标准答案")
    exp_clean = _clean_student_numeric(exp_str, has_unit=bool((unit or "").strip()))
    unit_str = (unit or "").strip()
    if unit_str:
        target_spec = parse_unit_spec(unit_str)
        exp_val = _value_in_unit_spec(exp_clean, target_spec)
    else:
        num_part, inline_u = _split_value_and_unit(exp_clean)
        if inline_u:
            inline_spec = parse_unit_spec(inline_u)
            if inline_spec[0] == "percent":
                # Bare dimensionless question whose key is e.g. '50%': store dimensionless ratio 0.5
                target_spec = ("none", sp.Integer(1), "")
                exp_val = value(num_part) / sp.Integer(100)
            else:
                target_spec = inline_spec
                exp_val = value(num_part)
        else:
            target_spec = ("none", sp.Integer(1), "")
            exp_val = value(exp_clean)
    if not exp_val.is_real or not exp_val.is_finite:
        raise ValueError("标准答案不是有限实数")
    return exp_val, target_spec


_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _parse_cn_int(word: str) -> int | None:
    if not word:
        return None
    if word == "零":
        return 0
    if word == "十":
        return 10
    total = 0
    cur = 0
    for ch in word:
        if ch in _CN_DIGITS:
            cur = _CN_DIGITS[ch]
        elif ch == "十":
            total += (cur if cur else 1) * 10
            cur = 0
        elif ch == "百":
            if not cur:
                return None
            total += cur * 100
            cur = 0
        else:
            return None
    total += cur
    return total if total > 0 else None


_DIR_PHRASE_CORE = (
    r"(?:垂直于?纸面向里|垂直于?纸面向外|沿斜面向上|沿斜面向下"
    r"|向右斜上方|向右斜下方|向左斜上方|向左斜下方|斜向右上方|斜向右下方|斜向左上方|斜向左下方"
    r"|斜向右上|斜向右下|斜向左上|斜向左下|斜向右|斜向左|斜向上|斜向下"
    r"|向右上方|向右下方|向左上方|向左下方|向右上|向右下|向左上|向左下"
    r"|右斜上方|右斜下方|左斜上方|左斜下方|右上方|右下方|左上方|左下方"
    r"|东北方向|东南方向|西北方向|西南方向|向东北|向东南|向西北|向西南"
    r"|水平向右|水平向左|竖直向上|竖直向下"
    r"|顺时针|逆时针|向右|向左|向上|向下|向东|向西|向北|向南"
    r"|朝右|朝左|朝上|朝下)"
    r"(?:\s*(?:倾斜|斜向|偏\s*[上下左右东南西北]\s*(?:约?\s*\d+(?:\.\d+)?\s*(?:°|度))?))?"
)
_DIR_CLAUSE_BODY = (
    r"(?:(?:方向(?:为|是)?)?"
    r"(?:(?:并非|不是|绝非|非|不(?:为|是)?|与|跟|同|和|偏离|偏转|可能|也许|大概|大约)\s*)?"
    + _DIR_PHRASE_CORE
    + r"(?:\s*(?:的?方向)?相反)?"
    + r"(?:\s*(?:而是|或者?|还是|且|和|、|,|，|/|并?非|不是|也?不(?:是)?|与)\s*"
    + r"(?:(?:并非|不是|绝非|非|不(?:为|是)?|与|跟|同|和|偏离|偏转|可能|也许|大概)\s*)?"
    + r"(?:"
    + _DIR_PHRASE_CORE
    + r"|(?:水平(?:线|方向|面)?|竖直(?:线|方向)?|斜面)?\s*(?:成|呈|夹角(?:为|是)?)\s*[+-]?\d+(?:\.\d+)?\s*(?:°|度)角?"
    + r"|(?:仰角|俯角|偏角|倾角|夹角)\s*(?:为|是|约)?\s*[+-]?\d+(?:\.\d+)?\s*(?:°|度)角?"
    + r")"
    + r"(?:\s*(?:的?方向)?相反)?)*"
    + r"(?:\s*[+-]?\d+(?:\.\d+)?\s*(?:°|度)角?)?)"
)
_TRAILING_DIR_EXPLICIT_RE = re.compile(
    r"(?:[\s,，、；;]+|(?<=[A-Za-z0-9°Ω℃牛顿米秒安伏欧瓦焦赫帕克升时分%％]))"
    r"方向(?:为|是)?[\u4e00-\u9fffA-Za-z0-9°.\s、，,/+-]+$"
)
_TRAILING_DIR_DIRECT_RE = re.compile(
    r"(?:[\s,，、；;]+|(?<=[A-Za-z°Ω℃牛顿米秒安伏欧瓦焦赫帕克升时分%％]))"
    + _DIR_CLAUSE_BODY
    + r"$"
)
_LEADING_DIR_RE = re.compile(r"^" + _DIR_CLAUSE_BODY + r"[\s,，、；;]+(?=[+-]?\d)")


def _strip_direction_for_numeric(s: str) -> str:
    """Strip recognized leading/trailing physics direction clauses while rejecting arbitrary non-direction prose."""
    out = _TRAILING_DIR_EXPLICIT_RE.sub("", s).strip()
    if out == s:
        out = _TRAILING_DIR_DIRECT_RE.sub("", s).strip()
    if out == s:
        out = _LEADING_DIR_RE.sub("", s).strip()
    # Only accept stripping when a numeric/symbolic quantity remains
    if out and re.search(r"\d", out):
        return out
    return s


def _clean_student_numeric(raw: str, *, has_unit: bool) -> str:
    """Safely strip common Chinese exam answer wrappers without ever accepting prose/garbage."""
    s = (raw or "").strip()
    if not s:
        return ""
    s = s.translate(_FW_NUM_MAP)
    s = (
        s.replace("－", "-")
        .replace("−", "-")
        .replace("–", "-")
        .replace("：", ":")
        .replace("，", ",")
        .replace("％", "%")
        .replace("／", "/")
    )
    # Strip trailing benign Chinese sentence punctuation (e.g. '5。')
    s = re.sub(r"[。；;]+$", "", s).strip()
    # Strip benign leading wrappers like '答：12', '答案是3', '结果为 5', 'x = 5'
    s = re.sub(r"^(?:(?:参考)?答案(?:是|为)?|答(?:是|为)?|结果(?:是|为)?|解得|解|为|是)\s*:?\s*", "", s).strip()
    s = re.sub(r"^[a-zA-Z]\s*=\s*", "", s).strip()
    # Strip recognized physics direction clauses (direction semantics/negation/conflicts are checked separately in grading.py)
    s = _strip_direction_for_numeric(s)
    # Handle mixed fractions like '3又1/4' or '-2又3/5'
    m_mix = re.fullmatch(r"([+-])?\s*(\d+)\s*又\s*(\d+)\s*/\s*(\d+)", s)
    if m_mix and int(m_mix.group(4)) != 0:
        sign = "-" if m_mix.group(1) == "-" else ""
        return f"{sign}({m_mix.group(2)}+{m_mix.group(3)}/{m_mix.group(4)})"
    # Handle Chinese spoken percentages ('百分之八十', '百分之80', '百分之25.5', '百分之零')
    m_cnpct_num = re.fullmatch(r"(负)?百分之\s*([+-]?\d+(?:\.\d+)?)", s)
    if m_cnpct_num:
        sign = "-" if m_cnpct_num.group(1) else ""
        if has_unit:
            return f"{sign}{m_cnpct_num.group(2)}%"
        return f"({sign}{m_cnpct_num.group(2)}/100)"
    m_cnpct = re.fullmatch(r"(负)?百分之([一二两三四五六七八九十百零]+)(?:点([零一二三四五六七八九]+))?", s)
    if m_cnpct:
        num = _parse_cn_int(m_cnpct.group(2))
        if num is not None:
            dec_part = ""
            if m_cnpct.group(3):
                dec_digits = "".join(str(_CN_DIGITS[ch]) for ch in m_cnpct.group(3) if ch in _CN_DIGITS)
                if len(dec_digits) == len(m_cnpct.group(3)):
                    dec_part = "." + dec_digits
            sign = "-" if m_cnpct.group(1) else ""
            if has_unit:
                return f"{sign}{num}{dec_part}%"
            return f"({sign}{num}{dec_part}/100)"
    m_cn = re.fullmatch(r"(负)?([一二两三四五六七八九十百零]+)分之([一二两三四五六七八九十百零]+)", s)
    if m_cn:
        den = _parse_cn_int(m_cn.group(2))
        num = _parse_cn_int(m_cn.group(3))
        if den and den > 0 and num is not None:
            return f"{'-' if m_cn.group(1) else ''}{num}/{den}"
    # Handle Chinese '成' / '折' ratio notation (e.g., '一成' -> 1/10, '三成五' -> 35/100, '八折' -> 8/10)
    if not has_unit:
        if s == "半成":
            return "(5/100)"
        m_cheng = re.fullmatch(r"([一二两三四五六七八九十])成([一二三四五六七八九])?", s)
        if m_cheng:
            tens = _parse_cn_int(m_cheng.group(1))
            ones = _parse_cn_int(m_cheng.group(2)) if m_cheng.group(2) else 0
            if tens is not None and ones is not None:
                return f"({tens * 10 + ones}/100)"
        m_zhe = re.fullmatch(r"([一二三四五六七八九])(?:点)?([一二三四五六七八九])?折", s)
        if m_zhe:
            tens = _parse_cn_int(m_zhe.group(1))
            ones = _parse_cn_int(m_zhe.group(2)) if m_zhe.group(2) else 0
            if tens is not None and ones is not None:
                return f"({tens * 10 + ones}/100)"
    # Handle dimensionless percentage '50%' or ratio '1:2'
    if not has_unit:
        m_pct = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*%", s)
        if m_pct:
            return f"({m_pct.group(1)}/100)"
        m_ratio = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", s)
        if m_ratio and float(m_ratio.group(2)) != 0:
            return f"({m_ratio.group(1)}/{m_ratio.group(2)})"
    return s


def equal(answer, expected, unit="", rel_tol: float = 0.0, abs_tol: float = 0.0):
    try:
        ans_str = ("" if answer is None else str(answer)).strip()
        exp_str = ("" if expected is None else str(expected)).strip()
        if not ans_str or not exp_str:
            return False
        exp_val, target_spec = parse_standard_numeric(exp_str, unit)
        ans_clean = _clean_student_numeric(ans_str, has_unit=(target_spec[0] != "none"))
        ans_val = _value_in_unit_spec(ans_clean, target_spec)
        diff = sp.simplify(ans_val - exp_val)
        if diff == 0:
            return True
        if rel_tol > 0 or abs_tol > 0:
            a_f = float(ans_val.evalf())
            e_f = float(exp_val.evalf())
            return abs(a_f - e_f) <= max(abs_tol, rel_tol * abs(e_f))
        return False
    except (
        SyntaxError,
        ValueError,
        ArithmeticError,
        TypeError,
        pint.errors.PintError,
        AttributeError,
        KeyError,
    ):
        return False


def diagnose_numeric_error(answer: str, expected, unit: str = "") -> tuple[str, str]:
    """Classify WHY a numeric answer missed so diagnostics get actionable STEM error types."""
    ans_str = ("" if answer is None else str(answer)).strip()
    exp_str = ("" if expected is None else str(expected)).strip()
    if not ans_str:
        return "未作答/时间不足", "未作答"
    try:
        exp_val, target_spec = parse_standard_numeric(exp_str, unit)
    except Exception:
        return "计算失误", "答案不符"

    ans_clean = _clean_student_numeric(ans_str, has_unit=(target_spec[0] != "none"))
    # Check if student wrote an incompatible unit/classifier with a valid numeric part
    num_part, supplied = _split_value_and_unit(ans_clean)
    if supplied and target_spec[0] != "none":
        num_valid = False
        num_val = None
        try:
            num_val = value(num_part)
            num_valid = True
        except Exception:
            num_valid = False
        if num_valid:
            try:
                _value_in_unit_spec(ans_clean, target_spec)
            except Exception:
                try:
                    if num_val is not None and sp.simplify(num_val - exp_val) == 0:
                        return "单位换算疏漏", f"数值正确但单位「{supplied}」与要求单位「{unit or target_spec[2]}」量纲不匹配"
                except Exception:
                    pass
                return "单位换算疏漏", f"单位「{supplied}」格式或量纲有误（应为 {unit or target_spec[2]}）"

    try:
        ans_val = _value_in_unit_spec(ans_clean, target_spec)
        a_f = float(ans_val.evalf())
        e_f = float(exp_val.evalf())
    except Exception:
        return "作答格式不规范", "书写格式无法解析（请填写规范数字、分数或科学计数法）"

    if e_f != 0 and abs(a_f + e_f) <= max(1e-6, 1e-4 * abs(e_f)):
        return "符号错误", "正负号相反，请检查方向约定与符号变形"

    if e_f != 0 and a_f != 0:
        ratio = abs(a_f / e_f)
        # Order of magnitude or common unit-factor errors (10^k, 3.6, 60, 1000)
        for mult in (10, 100, 1000, 1e4, 1e5, 1e6, 1e8, 3.6, 60, 3600):
            if abs(ratio - mult) / mult < 1e-3 or abs(ratio - 1.0 / mult) * mult < 1e-3:
                return "单位换算疏漏", "结果相差常见数量级或单位换算倍率，请核对单位换算"
        for factor_k in (2.0, 0.5, float(sp.pi.evalf()), 1.0 / float(sp.pi.evalf())):
            if abs(ratio - factor_k) / factor_k < 1e-3:
                return "公式系数遗漏", "结果与标准值相差 2 倍或 π 倍，请核查公式系数（如 1/2、2π）"
        if abs(a_f - e_f) <= 0.03 * abs(e_f):
            return "精度/近似处理偏差", "结果接近标准值，请检查近似位数或保留精确分数/根式"

    return "计算失误", "数值结果与标准答案不符"


# Book order is local to each stage and subject. a,b are positive integers.
BANK = {
    **EXTRA,
    "SP-01": (
        1,
        "速度随时间均匀变化，v = v₀ + at。",
        "初速度 {a} m/s，沿运动方向以 {b} m/s² 加速 3 s，末速度是多少",
        "m/s",
        lambda a, b: a + 3 * b,
    ),
    "SP-02": (
        1,
        "平衡时，两个相反方向的合力大小相等。",
        "物块静止，向右的两个水平拉力分别为 {a} N、{b} N。仅靠静摩擦力平衡，求其大小",
        "N",
        lambda a, b: a + b,
    ),
    "SP-03": (
        1,
        "先求合力，再用 F = ma。",
        "质量 {a} kg 的小车加速度为 {b} m/s²，求合力大小",
        "N",
        lambda a, b: a * b,
    ),
    "SP-04": (
        2,
        "平抛运动水平方向匀速，x = vt。",
        "小球以 {a} m/s 平抛，飞行 {b} s 落地。忽略阻力，求水平位移大小",
        "m",
        lambda a, b: a * b,
    ),
    "SP-05": (
        2,
        "向心力大小 F = mv²/r。",
        "质量 {a} kg 的小球以 {b} m/s 绕半径 {b} m 的圆做匀速圆周运动，求向心力大小",
        "N",
        lambda a, b: a * b,
    ),
    "SP-07": (
        2,
        "沿恒力方向移动时，功等于力乘位移。",
        "恒力 {a} N 与位移同向，物体移动 {b} m，求该力做的功",
        "J",
        lambda a, b: a * b,
    ),
    "SP-08": (
        4,
        "恒力的冲量大小为力与作用时间的乘积。",
        "恒力 {a} N 持续 {b} s，求冲量大小",
        "N*s",
        lambda a, b: a * b,
    ),
    "SP-09": (
        3,
        "匀强电场中，沿场强方向的电势降为 Ed。",
        "匀强电场的场强为 {a} V/m，沿场强方向移动 {b} m，电势降低多少",
        "V",
        lambda a, b: a * b,
    ),
    "SP-10": (
        3,
        "电源电动势等于路端电压与内电压之和。",
        "电源放电时路端电压 {a} V，电流 {b} A，内阻 2 Ω，求电动势",
        "V",
        lambda a, b: a + 2 * b,
    ),
    "SP-11": (
        5,
        "速度垂直于磁场时，洛伦兹力大小为 qvB。",
        "带电量 {a} μC 的粒子以 {b} m/s 垂直进入 2 T 匀强磁场，求磁场力大小",
        "uN",
        lambda a, b: 2 * a * b,
    ),
    "SP-12": (
        5,
        "速度选择器中两力平衡，E = vB。",
        "粒子在正交匀强电磁场中沿垂直于两场的方向匀速直行，速度 {a} m/s，磁感应强度 {b} T。忽略重力，求电场强度",
        "V/m",
        lambda a, b: a * b,
    ),
    "SP-13": (
        5,
        "垂直切割磁感线时 E = BLv。",
        "长 {a} m 的直导体棒以 {b} m/s 垂直切割 2 T 匀强磁场，棒、速度、磁场两两垂直，求感应电动势",
        "V",
        lambda a, b: 2 * a * b,
    ),
    "SM-01": (
        1,
        "并集中重复计数的元素要减去一次。",
        "集合 A、B 分别有 {a}、{b} 个元素，交集中恰有 1 个元素，并集有多少个元素",
        "",
        lambda a, b: a + b - 1,
    ),
    "SM-02": (
        1,
        "正数和的下界由基本不等式给出，注意验证取等条件。",
        "正数 x 满足 x > 0，求 x + {aa}/x + {b} 的最小值",
        "",
        lambda a, b: 2 * a + b,
    ),
    "SM-03": (1, "奇函数满足 f(−x) = −f(x)。", "奇函数 f 满足 f({a}) = {b}，求 f(−{a})", "", lambda a, b: -b),
    "SM-04": (1, "底数相同，幂相乘时指数相加。", r"若 $2^x = 2^{{{a}}} \times 2^{{{b}}}$，求 $x$", "", lambda a, b: a + b),
    "SM-05": (
        4,
        "切线斜率等于该点处导数值。",
        "曲线 y = x² + {b}x 在 x = {a} 处的切线斜率是多少",
        "",
        lambda a, b: 2 * a + b,
    ),
    "SM-06": (
        4,
        "向上开口的二次函数在顶点处取最小值。",
        "若 x² − {twice}x + k 对所有实数 x 都不小于 {b}，求 k 的最小值",
        "",
        lambda a, b: a * a + b,
    ),
    "SM-16": (
        3,
        "联立直线与抛物线，利用韦达定理取两根之和。",
        "直线 y = {a}x + {b} 与抛物线 y = x² 相交，求两交点的横坐标之和",
        "",
        lambda a, b: a,
    ),
    "JM-01": (1, "异号两数相加时，先比较绝对值。", "计算 −{a} + {b}", "", lambda a, b: b - a),
    "JM-04": (1, "移项后把未知数的系数化为 1。", "解方程 x − {a} = {b}，求 x", "", lambda a, b: a + b),
    "JM-09": (
        5,
        "二次项系数为正，平方项为零时取最小值。",
        "求 y = (x − {a})² + {b} 的最小值",
        "",
        lambda a, b: b,
    ),
    "JM-10": (
        5,
        "将点的横坐标代入函数求纵坐标。",
        "抛物线 y = x² + {b} 上的点横坐标为 {a}，求该点到 x 轴的距离",
        "",
        lambda a, b: a * a + b,
    ),
    "JM-15": (
        5,
        "连接切点和圆心，半径垂直于切线，再用勾股定理。",
        "P 到圆心的距离为 {five}，切线段长为 {four}，求圆半径",
        "",
        lambda a, b: 3 * a,
    ),
    "JP-03": (
        1,
        "匀速运动的路程等于速度乘时间。",
        "小车以 {a} m/s 匀速行驶 {b} s，求路程",
        "m",
        lambda a, b: a * b,
    ),
    "JP-05": (
        2,
        "固体对水平面的压力 F = pS。",
        "均匀压强 {a} Pa，受力面积 {b} m²，求压力",
        "N",
        lambda a, b: a * b,
    ),
    "JP-06": (
        2,
        "浸在液体中的物体所受浮力等于排开液体的重力。",
        "物体排开 {a} kg 水，取 g = 10 N/kg，求浮力",
        "N",
        lambda a, b: 10 * a,
    ),
    "JP-09": (
        3,
        "同一电阻两端的电压 U = IR。",
        "电阻 {a} Ω，电流 {b} A，两端电压是多少",
        "V",
        lambda a, b: a * b,
    ),
    "JP-10": (
        3,
        "串联电路的总电阻等于各电阻之和。",
        "定值电阻 {a} Ω 与变阻器串联，变阻器接入 {b} Ω，求总电阻",
        "ohm",
        lambda a, b: a + b,
    ),
    "JC-02": (
        1,
        "密闭体系中反应前后总质量不变。",
        "密闭容器内有 {a} g 和 {b} g 两种物质，反应后物质总质量是多少",
        "g",
        lambda a, b: a + b,
    ),
    "JC-04": (
        2,
        "溶质质量等于溶液质量乘质量分数。",
        "质量分数 {a}% 的食盐溶液 {hundred} g，含盐多少",
        "g",
        lambda a, b: a * b,
    ),
    "SC-01": (
        1,
        "物质的量 n = cV，体积按升代入。",
        "浓度 {a} mol/L 的溶液有 {b} L，溶质的物质的量是多少",
        "mol",
        lambda a, b: a * b,
    ),
    "SC-03": (
        1,
        "每个亚铁离子变成铁离子时失去一个电子。",
        "{a} mol Fe²⁺ 全部转化为 Fe³⁺，失去的电子是多少摩尔",
        "mol",
        lambda a, b: a,
    ),
    "SC-07": (
        3,
        "完全电离后，按化学式的下标计算离子总量。",
        "将 {a} mol NaCl 与 {b} mol CaCl₂ 完全溶于水，求氯离子的物质的量",
        "mol",
        lambda a, b: a + 2 * b,
    ),
    "SC-08": (
        3,
        "每个铜离子析出为铜需要两个电子。",
        "电解时 Cu²⁺ 得电子生成 {a} mol 铜，转移电子的物质的量是多少",
        "mol",
        lambda a, b: 2 * a,
    ),
    "JB-01": (
        1,
        "显微镜放大倍数为物镜与目镜倍数的乘积。",
        "目镜 10 倍，物镜 {a} 倍，放大倍数是多少",
        "",
        lambda a, b: 10 * a,
    ),
    "JB-06": (
        4,
        "Aa 与 Aa 杂交，子代 aa 的概率是四分之一。",
        "Aa × Aa，按孟德尔分离定律，{four} 个子代中 aa 的期望数量是多少",
        "",
        lambda a, b: a,
    ),
    "SB-01": (
        1,
        "一条无环多肽链中，肽键数比氨基酸数少 1。",
        "一条直链多肽由 {hundred} 个氨基酸组成，含几个肽键",
        "",
        lambda a, b: 100 * b - 1,
    ),
    "SB-03": (
        1,
        "总光合速率等于净光合速率与呼吸速率之和。",
        "净吸收 CO₂ 速率为 {a}，呼吸释放速率为 {b}，单位相同，求总光合固定速率",
        "",
        lambda a, b: a + b,
    ),
    "SB-05": (
        2,
        "独立遗传时，将每对基因出现目标基因型的概率相乘。",
        "AaBb 自交，两对基因独立遗传，{sixteen} 个子代中 aabb 的期望数量是多少",
        "",
        lambda a, b: a,
    ),
    "SB-06": (
        2,
        "完全显性时，显性表型中 AA 与 Aa 的比例为 1 比 2。",
        "常染色体完全显性，Aa × Aa。随机抽取 {three} 个显性子代，杂合子的期望数量是多少",
        "",
        lambda a, b: 2 * a,
    ),
}


def book_of(node) -> int:
    """Canonical grade/textbook order (1 = earliest textbook / lowest grade, up to 6 = highest)."""
    code = getattr(node, "code", "")
    entry = BANK.get(code)
    if entry:
        return int(entry[0])
    return 1


def band_to_tier(band: int) -> str:
    """Map expected passing-rate p (35..90) to pedagogical difficulty tier."""
    if band >= 73:
        return "basic"
    if band <= 52:
        return "hard"
    return "medium"


def node_progression_key(node) -> tuple[int, int, str]:
    """Canonical pedagogical order: lower grade/book -> higher grade/book, then easier -> harder."""
    return (book_of(node), int(getattr(node, "difficulty", 3) or 3), str(getattr(node, "code", "")))


def _build_ramped_bands(count: int, target: int) -> list[int]:
    """Build a smooth monotonically non-increasing p-value ramp (increasing difficulty) centered on ``target``.

    Guarantees:
    - ``bands[0] >= bands[1] >= ... >= bands[-1]`` (difficulty strictly non-decreasing from Q1 to QN)
    - ``abs(sum(bands) / count - target) <= 2`` for every ``target`` in [35, 90] and every ``count >= 1``
    - Real easy -> medium -> hard progression even when ``target`` sits exactly on 65, 80, or 45.
    """
    t = max(35, min(90, int(target)))
    if count <= 0:
        return []
    if count == 1:
        return [t]
    # Keep high-difficulty targets (<=45) genuinely inside the 'hard' band (<=52) while preserving a smooth ramp.
    if t <= 45:
        lo = max(35, t - 7)
        hi = min(52, max(lo + 4, t + 7)) if count >= 2 else t
        if t <= 37:
            lo, hi = 35, min(39, t + 4)
    else:
        half = min(18, 90 - t, t - 35)
        if half >= 4:
            hi, lo = t + half, t - half
        elif t >= 87:
            hi, lo = 90, max(82, 2 * t - 90)
        else:
            lo, hi = 35, min(43, 2 * t - 35)
    bands = [int(round(hi - (hi - lo) * i / (count - 1))) for i in range(count)]
    # Nudge gently if rounding drifted beyond ±1 while preserving strict monotonicity
    while len(bands) > 1 and sum(bands) - t * count > count:
        for idx in range(len(bands) - 1, -1, -1):
            if bands[idx] > 35 and (idx == len(bands) - 1 or bands[idx] - 1 >= bands[idx + 1]):
                bands[idx] -= 1
                break
        else:
            break
    while len(bands) > 1 and t * count - sum(bands) > count:
        for idx in range(len(bands)):
            if bands[idx] < 90 and (idx == 0 or bands[idx] + 1 <= bands[idx - 1]):
                bands[idx] += 1
                break
        else:
            break
    return bands


def plan(
    nodes,
    count,
    target,
    weights,
    module_weights: dict[str, float] | None = None,
    *,
    preferred_codes: set[str] | None = None,
    plan_seed: int = 0,
    module_quota_mode: str = "count",
    slot_points: list[int] | None = None,
):
    """
    Pedagogically ordered exam planner:
    1. Selects ``count`` knowledge nodes prioritizing weakness weights (and official module_weights
       when a Zhongkao/Gaokao blueprint is chosen, or ``preferred_codes`` for innovation-only papers).
       When equal-weight nodes span multiple textbooks, stratifies evenly from lower books to higher books
       so papers genuinely cover the grade progression (rotating within each book when ``plan_seed > 0``).
    2. Orders selected nodes strictly from lower grade/book to higher grade/book (and easier -> harder
       within the same book), BOTH for full-scope papers and for fixed knowledge-point subsets.
    3. Assigns a smooth monotonically ramping difficulty curve (high p -> low p, i.e., easy -> medium -> hard)
       whose mean stays within ±2 of ``target``.
    """
    if not nodes or count < 1:
        raise ValueError("无可行方案")

    # Step 1: Select nodes (prioritizing preferred/weakness weights)
    base_pool = list(nodes)
    is_junior_sci = all(getattr(n, "code", "").startswith(("JP-", "JC-", "JB-")) for n in base_pool)
    if is_junior_sci:
        if plan_seed:
            base_pool.sort(key=node_progression_key)
            random.Random(plan_seed).shuffle(base_pool)
        else:
            random.shuffle(base_pool)
        ranked = sorted(
            base_pool,
            key=lambda n: (
                0 if (preferred_codes and getattr(n, "code", "") in preferred_codes) else 1,
                -weights.get(n.id, 0),
            ),
        )
    else:
        base_pool.sort(key=node_progression_key)
        # Stratify equal-weight nodes evenly across books (low -> high grade) with optional rotation via plan_seed
        by_book: dict[int, list] = {}
        for n in base_pool:
            by_book.setdefault(book_of(n), []).append(n)
        books_sorted = sorted(by_book)
        if plan_seed and books_sorted:
            for bk in books_sorted:
                arr = by_book[bk]
                shift = plan_seed % len(arr)
                if shift:
                    by_book[bk] = arr[shift:] + arr[:shift]
        # Build stratified tie-break order across books: if count < len(books), pick evenly spaced books
        # from lowest to highest first (always including min & max book), then round-robin the rest.
        stratified: list = []
        if len(books_sorted) > 1 and count < len(books_sorted):
            pick_idxs = (
                [0]
                if count == 1
                else [int(round(i * (len(books_sorted) - 1) / (count - 1))) for i in range(count)]
            )
            primary_books = []
            for pi in pick_idxs:
                bk = books_sorted[pi]
                if bk not in primary_books:
                    primary_books.append(bk)
            book_order = primary_books + [bk for bk in books_sorted if bk not in primary_books]
        else:
            book_order = books_sorted
        max_len = max((len(by_book[bk]) for bk in book_order), default=0)
        for depth in range(max_len):
            for bk in book_order:
                arr = by_book[bk]
                if depth < len(arr):
                    stratified.append(arr[depth])
        ranked = sorted(
            stratified,
            key=lambda n: (
                0 if (preferred_codes and getattr(n, "code", "") in preferred_codes) else 1,
                -weights.get(n.id, 0),
            ),
        )
    selected_nodes = []
    if module_weights and len({getattr(n, "module", "") for n in nodes}) > 1:
        by_mod: dict[str, list] = {}
        for n in ranked:
            by_mod.setdefault(getattr(n, "module", ""), []).append(n)
        active_mods = {m: w for m, w in module_weights.items() if m in by_mod and w > 0}
        if active_mods:
            w_sum = sum(active_mods.values())
            if module_quota_mode == "score" and slot_points and len(slot_points) >= count:
                pts_list = sorted((int(p) for p in slot_points[:count]), reverse=True)
                total_pts = max(1, sum(pts_list))
                target_pts = {m: total_pts * w / w_sum for m, w in active_mods.items()}
                assigned_pts = {m: 0.0 for m in active_mods}
                quotas = {m: 0 for m in active_mods}
                for pt in pts_list:
                    pick_m = max(
                        active_mods,
                        key=lambda k: (target_pts[k] - assigned_pts[k], active_mods[k]),
                    )
                    quotas[pick_m] += 1
                    assigned_pts[pick_m] += pt
            else:
                raw_q = {m: count * w / w_sum for m, w in active_mods.items()}
                quotas = {m: int(v) for m, v in raw_q.items()}
                rem = count - sum(quotas.values())
                for m in sorted(active_mods, key=lambda k: raw_q[k] - quotas[k], reverse=True):
                    if rem <= 0:
                        break
                    quotas[m] += 1
                    rem -= 1
            used_ids: set[int] = set()
            for m, q_cnt in quotas.items():
                pool_m = by_mod[m]
                for i in range(q_cnt):
                    picked = pool_m[i % len(pool_m)]
                    selected_nodes.append(picked)
                    used_ids.add(picked.id)
            for n in ranked:
                if len(selected_nodes) >= count:
                    break
                if n.id not in used_ids:
                    selected_nodes.append(n)
                    used_ids.add(n.id)

    if not selected_nodes:
        if count <= len(ranked):
            selected_nodes = ranked[:count]
        else:
            selected_nodes.extend(ranked)
            rem = count - len(ranked)
            for i in range(rem):
                selected_nodes.append(ranked[i % len(ranked)])

    # Always order selected nodes from lower grade/book -> higher grade/book, then easier -> harder
    selected_nodes.sort(key=node_progression_key)

    # Step 2: Smooth monotonic difficulty ramp centered on target (within ±2)
    chosen_bands = _build_ramped_bands(len(selected_nodes), target)
    return list(zip(selected_nodes, chosen_bands))


def choice_identity(value):
    """Compare printed options, including equivalent decimal/fraction forms."""
    from fractions import Fraction

    text = str(value).strip().strip("$").replace("−", "-")
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError):
        return " ".join(text.split())


def _safe_distractors(answer, initial_candidates):
    from fractions import Fraction

    correct = choice_identity(answer)
    seen = {correct}
    pool = []

    def add(value):
        key = choice_identity(value)
        if key == "" or key in seen:
            return
        if isinstance(correct, Fraction) and correct >= 0 and isinstance(key, Fraction) and key <= 0:
            return
        seen.add(key)
        pool.append(str(value).strip())

    for candidate in initial_candidates:
        add(candidate)
    if len(pool) < 3 and not isinstance(correct, Fraction):
        raise ValueError("非数值选项不足，无法构造唯一干扰项")
    step = 1
    while len(pool) < 3:
        add(correct + step)
        if len(pool) < 3:
            add(correct - step)
        step += 1
    return pool


def _allocate_points(slots: list[str], total_score: float) -> list[int]:
    """Allocate realistic Zhongkao/Gaokao integer points across choice / blank / essay slots summing exactly to total_score."""
    weights = [{"choice": 1.0, "blank": 1.0, "essay": 3.0}.get(s, 1.0) for s in slots]
    w_sum = sum(weights) or 1.0
    total_int = max(len(slots), int(round(total_score)))
    raw = [total_int * w / w_sum for w in weights]
    pts = [max(1, int(v)) for v in raw]
    diff = total_int - sum(pts)
    # Distribute remainder prioritizing essays first, then blanks, then choices
    order = sorted(range(len(slots)), key=lambda i: (raw[i] - pts[i], weights[i]), reverse=True)
    idx = 0
    while diff > 0:
        pts[order[idx % len(order)]] += 1
        diff -= 1
        idx += 1
    while diff < 0:
        for i in reversed(order):
            if pts[i] > 1 and diff < 0:
                pts[i] -= 1
                diff += 1
    return pts


def _scale_rubric(rubric: list[dict], target_points: int, rule: str, ans_str: str, unit: str) -> list[dict]:
    """Ensure essay rubric steps sum exactly to target_points so rubric grading stays 100% consistent."""
    if not rubric:
        rubric = [
            {"name": f"写出核心原理或关系式（{rule[:40]}）", "points": 2},
            {"name": "代入题设条件并规范列式推导", "points": 2},
            {"name": f"得出正确数值结论 {ans_str} {unit}".strip(), "points": 1},
        ]
    base_sum = sum(max(1, int(r.get("points", 1))) for r in rubric)
    scaled = [
        {"name": str(r["name"]), "points": max(1, int(round(target_points * max(1, int(r.get("points", 1))) / base_sum)))}
        for r in rubric
    ]
    diff = target_points - sum(s["points"] for s in scaled)
    i = 0
    while diff > 0:
        scaled[i % len(scaled)]["points"] += 1
        diff -= 1
        i += 1
    while diff < 0:
        changed = False
        for s in reversed(scaled):
            if s["points"] > 1 and diff < 0:
                s["points"] -= 1
                diff += 1
                changed = True
        if not changed:
            break
    return scaled


def _stem_key(text: str) -> str:
    """Normalize a question stem for deduplication across unit/instruction suffixes."""
    s = str(text or "").strip()
    s = re.sub(r"（请写出[^）]*）$", "", s).strip()
    s = re.sub(r"（单位[^）]*）$", "", s).strip()
    return s.rstrip("？?。 ")


# Paper editing has stricter rules than generating a drill with repeated practice.
_NUMBER = re.compile(r"[+\-−]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-]?\d+)?")


def _stem_text(stem: str) -> str:
    # BANK appends a question mark at render time, sometimes after an inline unit.
    # Strip terminal punctuation before as well as after removing the unit suffix.
    text = unicodedata.normalize("NFKC", _stem_key(str(stem or "").rstrip("？?。 ")))
    text = re.sub(r"\\(?:text|mathrm|mathbf|mathit)\s*\{([^{}]*)\}", r"\1", text)
    return re.sub(r"[\s$]|\\[,;!]", "", text).rstrip("。?!")


def stem_family(stem: str) -> str:
    """Ignore values, spacing, math delimiters and trailing answer instructions."""
    text = _stem_text(stem)
    text = re.sub(r"\\[dt]?frac\{[+\-]?\d+\}\{\d+\}", "#", text)
    # A paper can remember a few recent families without retaining discarded private stems.
    normalized = _NUMBER.sub("#", text).replace("#/#", "#")
    return sha256(normalized.encode()).hexdigest()


def same_numeric_template(original: str, candidate: str) -> bool:
    """Only accept new numerical data, never a changed operator or a new question."""
    a, b = _stem_text(original), _stem_text(candidate)
    return a != b and re.sub(r"\d+(?:\.\d+)?", "#", a) == re.sub(r"\d+(?:\.\d+)?", "#", b)


def generate(
    nodes,
    target,
    choice,
    *,
    slots: list[str] | None = None,
    slot_question_kinds: list[str | None] | None = None,
    total_score: float | None = None,
    section_specs: list[dict] | None = None,
    duration_min: int | None = None,
    exam_tag: str | None = None,
    exclude_stems: set[str] | None = None,
    explicit_points: list[int] | None = None,
    allow_basic_structured: bool = False,
    accept_stem: Callable[[str], bool] | None = None,
):
    from app.services.paper_plan.contracts import LEGACY_SLOT_KIND_ALIASES

    seen = {_stem_key(s) for s in (exclude_stems or ()) if str(s).strip()}
    raw_seen = {str(s).strip() for s in (exclude_stems or ()) if str(s).strip()}

    def eligible(stem: str) -> bool:
        return _stem_key(stem) not in seen and (accept_stem is None or accept_stem(stem))

    result = []
    rng = random.Random()

    explicit_sections: list[tuple[str, str, str, int | None, str | None]] = []
    if section_specs:
        for sec in section_specs:
            sec_title = str(sec.get("title", ""))
            sec_note = str(sec.get("note", ""))
            raw_sec_slot = str(sec.get("slot", "choice"))
            if raw_sec_slot in LEGACY_SLOT_KIND_ALIASES:
                sec_slot, alias_qk = LEGACY_SLOT_KIND_ALIASES[raw_sec_slot]
            else:
                sec_slot, alias_qk = raw_sec_slot, None
            sec_pts = sec.get("points") or []
            sec_cnt = int(sec.get("count", len(sec_pts) or 1))
            per_slot_qks = sec.get("slot_question_kinds") or []
            sec_qk = sec.get("question_kind") or alias_qk
            for j in range(sec_cnt):
                pt = int(sec_pts[j]) if j < len(sec_pts) else None
                qk = per_slot_qks[j] if j < len(per_slot_qks) and per_slot_qks[j] else sec_qk
                explicit_sections.append((sec_slot, sec_title, sec_note, pt, qk))

    if explicit_sections and len(explicit_sections) >= len(nodes):
        effective_slots = [x[0] for x in explicit_sections[: len(nodes)]]
        effective_qks = [x[4] for x in explicit_sections[: len(nodes)]]
        allocated = [x[3] for x in explicit_sections[: len(nodes)]]
        if any(p is None for p in allocated):
            allocated = _allocate_points(effective_slots, total_score or 100)
    else:
        raw_slots = list(slots) if slots else [("choice" if choice else "blank") for _ in nodes]
        if len(raw_slots) < len(nodes):
            raw_slots.extend(["choice" if choice else "blank"] * (len(nodes) - len(raw_slots)))
        effective_slots = []
        effective_qks = []
        for rs in raw_slots[: len(nodes)]:
            if rs in LEGACY_SLOT_KIND_ALIASES:
                sk, alias_qk = LEGACY_SLOT_KIND_ALIASES[rs]
                effective_slots.append(sk)
                effective_qks.append(alias_qk)
            else:
                effective_slots.append(rs)
                effective_qks.append(None)
        allocated = _allocate_points(effective_slots[: len(nodes)], total_score) if (slots and total_score) else None
    if slot_question_kinds:
        for i_qk, qk_val in enumerate(slot_question_kinds[: len(nodes)]):
            if qk_val is not None:
                effective_qks[i_qk] = qk_val
    if explicit_points and len(explicit_points) >= len(nodes):
        allocated = [int(p) for p in explicit_points[: len(nodes)]]

    from app.services.paper_plan.contracts import default_section_titles
    section_titles = default_section_titles(effective_slots[: len(nodes)])
    section_notes = {
        "choice": "在每小题给出的四个选项中，只有一项是符合题目要求的。",
        "blank": "请把最简结果（必要时带标准物理/化学单位）填写在题中横线上。",
        "essay": "解答应写出必要的文字说明、方程式和重要演算步骤。",
    }
    has_mixed = len(set(effective_slots[: len(nodes)])) > 1

    for idx, candidate in enumerate(nodes):
        node, band = candidate if isinstance(candidate, tuple) else (candidate, target)
        slot_kind = effective_slots[idx]
        explicit_qk = effective_qks[idx] if idx < len(effective_qks) else None
        is_choice = slot_kind == "choice"
        is_essay = slot_kind == "essay"
        item_points = allocated[idx] if allocated else None
        if explicit_sections and idx < len(explicit_sections):
            section_name = explicit_sections[idx][1]
            section_note = explicit_sections[idx][2]
        else:
            section_name = section_titles[slot_kind] if (has_mixed or is_essay or slots) else None
            section_note = section_notes[slot_kind] if section_name else None

        # 1) Phase-2 structured question bank (true multi-choice / experiment multi-blank / essay multi-part)
        template_title = section_name or ""
        if explicit_qk is None and is_essay and explicit_sections and _mixed_chemistry_problem(
            node.code, template_title, sum(s[1] == section_name for s in explicit_sections[:idx])
        ):
            template_title = "综合计算题"
        qb_candidates = _candidate_question_bank_templates(
            node.code,
            min(band, 72) if is_essay else band,
            slot_kind=slot_kind,
            section_title=template_title,
            allow_text=bool(slots or explicit_sections),
            rng=rng,
            seen=raw_seen,
            allow_basic_structured=allow_basic_structured,
            question_kind=explicit_qk,
        )
        qb_tmpl = None
        picked = None
        for cand_tmpl in qb_candidates:
            for _ in range(18):
                item_data = cand_tmpl.generator(rng)
                opts = item_data.get("choices") or []
                if opts and len({choice_identity(v) for v in opts}) != len(opts):
                    continue
                if eligible(item_data["stem"]):
                    qb_tmpl = cand_tmpl
                    picked = item_data
                    break
            if picked is not None:
                break
        slot_diff_p = round(min(0.95, max(0.05, band / 100.0)), 2)
        slot_tier = band_to_tier(band)
        if qb_tmpl is not None and picked is not None:
            seen.add(_stem_key(picked["stem"]))
            raw_seen.add(str(picked["stem"]).strip())
            style = qb_tmpl.question_style
            qk = picked.get("question_kind") or {
                "multi_choice": "multi_choice",
                "experiment": "experiment",
                "essay_multi_part": "essay_multi_part",
                "text": "blank",
            }.get(style, "single_choice" if is_choice else "blank")
            entry = dict(
                node=node.id,
                code=node.code,
                name=node.name,
                module=getattr(node, "module", ""),
                book=book_of(node),
                tier=slot_tier,
                template_tier=qb_tmpl.tier,
                question_kind=qk,
                competency_tags=list(picked.get("competency_tags") or []),
                difficulty_p=slot_diff_p,
                solution=picked["solution"],
                p=band,
                verified=True,
            )
            stem_out = picked["stem"]
            unit = str(picked.get("unit", "") or "")

            if style in ("single_choice", "multi_choice") or qk == "multi_choice":
                entry.update(
                    stem=stem_out,
                    choices=[str(c) for c in picked["choices"]],
                    key=str(picked["key"]),
                    unit="",
                    partial_credit=qk == "multi_choice",
                    rubric=picked.get("rubric") or [],
                    kind="choice",
                )
            elif style == "essay_multi_part" or qk == "essay_multi_part":
                subs = _scale_sub_questions(picked.get("sub_questions") or [], item_points or 12)
                flat = [
                    {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
                    for s in subs
                    for r in (s.get("rubric") or [])
                ]
                entry.update(
                    stem=stem_out,
                    choices=[],
                    key="",
                    unit="",
                    kind="manual",
                    sub_questions=subs,
                    rubric=flat,
                )
            elif style == "experiment" or qk in ("experiment", "multi_blank"):
                subs = _scale_sub_questions(picked.get("sub_questions") or [], item_points if slots or explicit_sections else None)
                entry.update(
                    question_kind="experiment" if style == "experiment" else qk,
                    stem=stem_out,
                    choices=[],
                    key="",
                    unit="",
                    kind="multi_blank",
                    sub_questions=subs,
                    rubric=picked.get("rubric") or [],
                    partial_credit=True,
                )
            elif style == "text" or picked.get("answer_kind") == "text":
                entry.update(
                    stem=stem_out,
                    choices=[],
                    key=str(picked["answer"]),
                    unit="",
                    kind="text",
                    rubric=picked.get("rubric") or [],
                )
            else:
                ans = picked["answer"]
                if not equal(str(ans), ans):
                    raise ValueError("数值校验失败")
                if is_choice:
                    d_pool = [str(v) for v in _safe_distractors(ans, picked.get("distractors", []))]
                    ans_s = str(ans)
                    opt_pool = [ans_s] + [x for x in d_pool if x != ans_s][:3]
                    choices = list(opt_pool)
                    rng.shuffle(choices)
                    key = "ABCD"[choices.index(ans_s)]
                    stem_final = stem_out + (f"（单位 {unit}）" if unit and unit not in stem_out else "")
                    entry.update(
                        stem=stem_final,
                        choices=choices,
                        key=key,
                        unit="",
                        kind="choice" if (slots or explicit_sections) else "",
                        rubric=picked.get("rubric", []),
                    )
                else:
                    stem_final = stem_out + (f"（单位 {unit}）" if unit and unit not in stem_out else "")
                    if is_essay and "请写出" not in stem_final and "（要求写出" not in stem_final:
                        stem_final += "（请写出必要的文字说明、方程式和重要演算步骤）"
                    rubric_out = (
                        _scale_rubric(picked.get("rubric", []), item_points or 10, node.name, str(ans), unit)
                        if is_essay
                        else picked.get("rubric", [])
                    )
                    entry.update(
                        stem=stem_final,
                        choices=[],
                        key="" if is_essay else str(ans),
                        unit=unit,
                        rubric=rubric_out,
                    )
                    if is_essay:
                        entry["kind"] = "manual"
                        entry["question_kind"] = "essay_multi_part"
                    elif slots or explicit_sections:
                        entry["kind"] = "number"
                    else:
                        entry.pop("kind", None)
            if not entry.get("kind"):
                entry.pop("kind", None)
            if item_points is not None:
                entry["points"] = item_points
                # Re-scale sub-question/rubric points once final item points are known
                if entry.get("kind") == "manual" and entry.get("sub_questions"):
                    subs = _scale_sub_questions(entry["sub_questions"], item_points)
                    entry["sub_questions"] = subs
                    entry["rubric"] = [
                        {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
                        for s in subs
                        for r in (s.get("rubric") or [])
                    ]
            if section_name:
                entry["section"] = section_name
            if section_note:
                entry["section_note"] = section_note
            if idx == 0 and duration_min:
                entry["duration_min"] = duration_min
            if idx == 0 and exam_tag:
                entry["exam_tag"] = exam_tag
            figure_spec = picked.get("figure_spec")
            if style not in ("essay_multi_part", "single_choice") and not figure_spec:
                figure_spec = resolve_figure_spec(node.code, entry["stem"])
            if figure_spec:
                entry["figure_spec"] = figure_spec
            fig = build_question_figure(node.code, entry["stem"], figure_spec=figure_spec) if figure_spec else None
            if fig:
                entry["figure_svg"], entry["figure_caption"] = fig
            result.append(entry)
            continue
        elif qb_candidates and qb_candidates[0].question_style in ("essay_multi_part", "multi_choice", "experiment"):
            raise ValueError("指定范围内不重复的结构化题目不足，请增加知识点")
        # 2) Legacy multi-tier (medium / hard) Zhongkao/Gaokao template fallback
        effective_band = min(band, 52) if is_essay else band
        tier_tmpl = pick_tier_template(node.code, effective_band)
        if tier_tmpl is not None:
            picked = None
            for _ in range(18):
                item_data = tier_tmpl.generator(rng)
                opts = item_data.get("choices") or []
                if opts and len({choice_identity(v) for v in opts}) != len(opts):
                    continue
                if eligible(item_data["stem"]):
                    picked = item_data
                    break
            if picked is not None:
                seen.add(_stem_key(picked["stem"]))
                raw_seen.add(str(picked["stem"]).strip())
                ans = picked["answer"]
                if not equal(str(ans), ans):
                    raise ValueError("数值校验失败")
                unit = picked.get("unit", "")
                if is_choice:
                    d_pool = _safe_distractors(ans, picked.get("distractors", []))
                    choices = [str(v) for v in rng.sample([ans] + rng.sample(d_pool, 3), 4)]
                else:
                    choices = []
                stem_out = picked["stem"] + (f"（单位 {unit}）" if unit and unit not in picked["stem"] else "")
                if is_essay and "请写出" not in stem_out and "（要求写出" not in stem_out:
                    stem_out = stem_out + "（请写出必要的文字说明、方程式和重要演算步骤）"
                rubric_out = (
                    _scale_rubric(picked.get("rubric", []), item_points or 10, node.name, str(ans), unit)
                    if is_essay
                    else picked.get("rubric", [])
                )
                entry = dict(
                    node=node.id,
                    code=node.code,
                    name=node.name,
                    module=getattr(node, "module", ""),
                    book=book_of(node),
                    tier=slot_tier,
                    template_tier=tier_tmpl.tier,
                    difficulty_p=slot_diff_p,
                    stem=stem_out,
                    unit=unit,
                    choices=choices,
                    key="" if is_essay else ("ABCD"[choices.index(str(ans))] if is_choice else str(ans)),
                    solution=picked["solution"],
                    rubric=rubric_out,
                    p=band,
                )
                if is_essay:
                    entry["kind"] = "manual"
                    entry["question_kind"] = "essay_multi_part"
                elif slots or explicit_sections:
                    entry["kind"] = "choice" if is_choice else "number"
                    entry["question_kind"] = "single_choice" if is_choice else "blank"
                else:
                    entry["question_kind"] = "single_choice" if is_choice else "blank"
                entry["verified"] = True
                if item_points is not None:
                    entry["points"] = item_points
                if section_name:
                    entry["section"] = section_name
                if section_note:
                    entry["section_note"] = section_note
                if idx == 0 and duration_min:
                    entry["duration_min"] = duration_min
                if idx == 0 and exam_tag:
                    entry["exam_tag"] = exam_tag
                fig = build_question_figure(node.code, stem_out)
                if fig:
                    entry["figure_spec"] = resolve_figure_spec(node.code, stem_out)
                    entry["figure_svg"], entry["figure_caption"] = fig
                result.append(entry)
                continue

        # Basic tier (all 252 nodes) or fallback when requesting >10 unique stems on a single node
        book, rule, stem, unit, solve = BANK[node.code]
        values = list(range(2, 23 + (90 - band) // 2))
        random.shuffle(values)
        for i, a in enumerate(values):
            b = values[(i + 1) % len(values)]
            text = stem.format(
                a=a,
                b=b,
                aa=a * a,
                twice=2 * a,
                three=3 * a,
                four=4 * a,
                five=5 * a,
                hundred=100 * b,
                sixteen=16 * a,
                cu=64 * a,
            )
            if eligible(text):
                break
        else:
            raise ValueError("题目组合不足，请增加知识点")
        seen.add(_stem_key(text))
        raw_seen.add(text.strip())
        answer = solve(a, b)
        if solve(sp.Integer(a), sp.Integer(b)) != answer or not equal(str(answer), answer):
            raise ValueError("数值校验失败")
        d_pool = _safe_distractors(
            answer,
            [answer - 1, answer + 1, answer + 2, answer + 3, abs(a - b), a + b, a * b],
        )
        choices = (
            [str(v) for v in random.sample([answer] + random.sample(d_pool, 3), 4)] if is_choice else []
        )
        stem_final = text + "？" + (f"（单位 {unit}）" if unit else "")
        if is_essay:
            stem_final = stem_final + "（请写出完整的列式依据与计算推导过程）"
        entry = dict(
            node=node.id,
            code=node.code,
            name=node.name,
            module=getattr(node, "module", ""),
            book=book,
            tier=slot_tier,
            template_tier="basic",
            difficulty_p=slot_diff_p,
            stem=stem_final,
            unit=unit,
            choices=choices,
            key="" if is_essay else ("ABCD"[choices.index(str(answer))] if is_choice else str(answer)),
            solution=f"{rule} 答案为 {answer} {unit}".strip(),
            p=band,
        )
        if node.code == "SP-01":
            entry["solution"] = f"沿运动方向取正方向，末速度 v = v₀ + at = {a} + {b} × 3 = {answer} m/s。"
        if is_essay:
            entry["kind"] = "manual"
            entry["question_kind"] = "essay_multi_part"
            entry["rubric"] = _scale_rubric([], item_points or 10, rule, str(answer), unit)
        elif slots or explicit_sections:
            entry["kind"] = "choice" if is_choice else "number"
            entry["question_kind"] = "single_choice" if is_choice else "blank"
        else:
            entry["question_kind"] = "single_choice" if is_choice else "blank"
        entry["verified"] = True
        if item_points is not None:
            entry["points"] = item_points
        if section_name:
            entry["section"] = section_name
        if section_note:
            entry["section_note"] = section_note
        if idx == 0 and duration_min:
            entry["duration_min"] = duration_min
        if idx == 0 and exam_tag:
            entry["exam_tag"] = exam_tag
        fig = build_question_figure(node.code, stem_final)
        if fig:
            entry["figure_spec"] = resolve_figure_spec(node.code, stem_final)
            entry["figure_svg"], entry["figure_caption"] = fig
        result.append(entry)
    return result


def _format_innovation_entry(raw_inn: dict, base: dict, nd, *, seed_idx: int = 0) -> dict:
    """Convert one innovation_bank item into a paper item while preserving slot points, section, and tier monotonicity."""
    item_pts = int(base.get("points") or 5)
    qk = raw_inn.get("question_kind") or ("open_ended" if raw_inn.get("open_constraints") else "blank")
    subqs = raw_inn.get("sub_questions") or []
    is_multi_blank = qk in ("multi_blank", "experiment")
    is_essay = qk == "essay_multi_part"
    is_open = bool(raw_inn.get("open_constraints"))

    scaled_subs = _scale_sub_questions(subqs, item_pts) if subqs else []

    if is_open:
        kind_val = "open_constraint"
        key_val = str(raw_inn.get("answer", ""))
        choices_val = []
    elif is_multi_blank:
        kind_val = "multi_blank"
        key_val = " || ".join(str(s.get("answer", "")) for s in scaled_subs)
        choices_val = []
    elif is_essay:
        kind_val = "manual"
        key_val = ""
        choices_val = []
    elif base.get("choices") and raw_inn.get("distractors"):
        ans = raw_inn.get("answer", "")
        d_pool = _safe_distractors(ans, raw_inn.get("distractors", []))
        if len(d_pool) >= 3:
            rng_c = random.Random(42 + seed_idx)
            choices_val = [str(v) for v in rng_c.sample([ans] + rng_c.sample(d_pool, 3), 4)]
            kind_val = "choice"
            qk = "single_choice"
            key_val = "ABCD"[choices_val.index(str(ans))]
        else:
            kind_val = "number"
            key_val = str(ans)
            choices_val = []
    else:
        kind_val = "number"
        key_val = str(raw_inn.get("answer", ""))
        choices_val = []

    base_tier = str(base.get("tier") or "medium")
    tier_rank = {"basic": 0, "medium": 1, "hard": 2}
    inn_tier = "hard" if (raw_inn.get("innovation_type") == "new_definition" or is_essay) else "medium"
    final_tier = base_tier if tier_rank.get(base_tier, 1) >= tier_rank.get(inn_tier, 1) else inn_tier

    code_val = nd.code if nd else raw_inn.get("code", base.get("code", ""))
    rubric_val = (
        [
            {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
            for s in scaled_subs
            for r in (s.get("rubric") or [])
        ]
        if (is_essay and scaled_subs)
        else (
            _scale_rubric(raw_inn.get("rubric", []), item_pts, raw_inn.get("context_carrier", ""), key_val, raw_inn.get("unit", ""))
            if is_essay
            else raw_inn.get("rubric", [])
        )
    )
    p_val = int(base.get("p") or 55)
    entry = dict(
        node=nd.id if nd else base["node"],
        code=code_val,
        name=nd.name if nd else base.get("name", ""),
        module=getattr(nd, "module", "") if nd else base.get("module", ""),
        book=int(BANK[code_val][0]) if code_val in BANK else base.get("book", 1),
        tier=final_tier,
        difficulty_p=round(min(0.95, max(0.05, p_val / 100.0)), 2),
        stem=raw_inn["stem"],
        unit=raw_inn.get("unit", ""),
        choices=choices_val,
        key=key_val,
        solution=raw_inn.get("solution", ""),
        rubric=rubric_val,
        p=p_val,
        kind=kind_val,
        question_kind=qk,
        verified=True,
        points=item_pts,
        is_innovation=True,
        innovation_type=raw_inn.get("innovation_type"),
        innovation_label=raw_inn.get("innovation_label"),
        context_carrier=raw_inn.get("context_carrier"),
        scaffolding_hints=raw_inn.get("scaffolding_hints") or [],
        competency_tags=raw_inn.get("competency_tags") or [],
    )
    if scaled_subs:
        entry["sub_questions"] = scaled_subs
    if raw_inn.get("open_constraints"):
        entry["open_constraints"] = raw_inn["open_constraints"]
    for k in ("section", "section_note", "duration_min", "exam_tag"):
        if base.get(k) is not None:
            entry[k] = base[k]

    fspec = raw_inn.get("figure_spec")
    fig = build_question_figure(entry["code"], entry["stem"], figure_spec=fspec)
    if fig:
        entry["figure_spec"] = fspec or resolve_figure_spec(entry["code"], entry["stem"])
        entry["figure_svg"], entry["figure_caption"] = fig
    return entry


def inject_innovation_items(
    result: list[dict],
    nodes_pool: list,
    stage: str,
    subject: str,
    *,
    innovation_ratio: float = 0.0,
    innovation_only: bool = False,
    seed: int | None = None,
    locked_indices: list[int] | None = None,
    slot_specs: list[dict] | None = None,
    strict_slot_node: bool = True,
) -> list[dict]:
    """Blend verified 2024-2026 Zhongkao/Gaokao innovative questions into a generated paper.

    Strictly respects each slot's pre-determined knowledge point and slot/question compatibility,
    and NEVER silently swaps to another knowledge point or silently degrades a required slot.
    """
    from app.services.paper_plan.validate import is_raw_innovation_compatible
    from app.services.question_bank.innovation_bank import pick_innovation_items

    if not result:
        return result
    if not innovation_only and innovation_ratio <= 0 and not locked_indices:
        return result

    n = len(result)
    target_cnt = len(locked_indices) if locked_indices is not None else (
        n if innovation_only else max(1, min(n, round(n * min(0.5, innovation_ratio))))
    )
    node_by_code = {getattr(nd, "code", ""): nd for nd in (nodes_pool or [])}
    out = [dict(x) for x in result]
    used_stems = {str(it.get("stem", "")).strip() for it in out}
    rng = random.Random(seed)

    # Choose target slots: explicit locked_indices or back-most capstone slots first
    if locked_indices is not None:
        candidate_slots = [i for i in locked_indices if 0 <= i < n]
    elif innovation_only:
        candidate_slots = list(range(n))
    else:
        essay_idxs = [
            i for i in range(n - 1, -1, -1)
            if out[i].get("kind") == "manual" or out[i].get("question_kind") in ("essay_multi_part", "experiment", "multi_blank")
        ]
        other_idxs = [i for i in range(n - 1, -1, -1) if i not in essay_idxs]
        candidate_slots = essay_idxs + other_idxs

    injected = 0
    for slot_idx in candidate_slots:
        if injected >= target_cnt:
            break
        base = out[slot_idx]
        spec = slot_specs[slot_idx] if (slot_specs and slot_idx < len(slot_specs)) else None
        slot_code = str(base.get("code") or "")
        if not slot_code:
            continue
        slot_kind = (
            spec["slot_kind"]
            if spec
            else ("choice" if base.get("choices") else ("essay" if base.get("kind") == "manual" else "blank"))
        )
        question_kind = (
            spec["question_kind"]
            if spec
            else str(base.get("question_kind") or ("single_choice" if slot_kind == "choice" else "blank"))
        )
        if question_kind == "multi_choice":
            if strict_slot_node and (innovation_only or (spec and spec.get("is_innovation"))):
                raise ValueError(f"第 {slot_idx + 1} 题（{slot_code}）为多选题，不支持创新题注入")
            continue

        # Strictly look up innovation templates on THIS slot's locked knowledge point only!
        cands = pick_innovation_items(
            stage,
            subject,
            12,
            seed=rng.randint(1, 10**6),
            preferred_codes={slot_code},
            strict_codes=True,
        )
        chosen_raw = None
        for c in cands:
            if str(c.get("stem", "")).strip() in used_stems:
                continue
            if not is_raw_innovation_compatible(c, slot_kind, question_kind, innovation_only=innovation_only):
                continue
            chosen_raw = c
            break
        if chosen_raw is None:
            if strict_slot_node and (innovation_only or (spec and spec.get("is_innovation"))):
                raise ValueError(
                    f"第 {slot_idx + 1} 题（{slot_code}）缺少与题型 {question_kind} 兼容的创新题，已拒绝静默换考点或降级"
                )
            continue
        nd = node_by_code.get(slot_code)
        entry = _format_innovation_entry(chosen_raw, base, nd, seed_idx=(seed or 42) + slot_idx)
        out[slot_idx] = entry
        used_stems.add(str(entry["stem"]).strip())
        injected += 1
    return out
