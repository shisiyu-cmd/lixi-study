"""Pre-generation feasibility checks, innovation slot compatibility, and post-generation invariant validation."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from functools import lru_cache
from typing import Any


def _profile_from_raw(raw_inn: dict[str, Any], code: str, itype: str) -> dict[str, Any]:
    qk = str(raw_inn.get("question_kind") or ("open_ended" if raw_inn.get("open_constraints") else ""))
    subs = raw_inn.get("sub_questions") or []
    gradable_subs = bool(subs) and all(str(s.get("answer") or "").strip() for s in subs)
    distractors = raw_inn.get("distractors") or []
    choices = raw_inn.get("choices") or []
    has_choice = (len(choices) == 4) or (len(distractors) >= 3 and str(raw_inn.get("answer", "")).strip() != "")
    return {
        "code": code,
        "innovation_type": itype,
        "question_kind": qk,
        "sub_count": len(subs),
        "has_gradable_subs": gradable_subs,
        "has_choice": has_choice,
        "has_open_constraints": bool(raw_inn.get("open_constraints")),
    }


@lru_cache(maxsize=16)
def _innovation_profiles(stage: str, subject: str) -> tuple[dict[str, Any], ...]:
    from app.services.question_bank.innovation_bank import list_innovation_pool

    out: list[dict[str, Any]] = []
    for idx, (_st, _sub, code, itype, fn) in enumerate(list_innovation_pool(stage=stage, subject=subject)):
        raw = fn(random.Random(101 + idx))
        out.append(_profile_from_raw(raw, code, itype))
    return tuple(out)


def _profile_compatible(
    prof: dict[str, Any],
    slot_kind: str,
    question_kind: str,
    *,
    innovation_only: bool = False,
) -> bool:
    if question_kind == "multi_choice":
        return False
    if slot_kind == "choice":
        return bool(prof["has_choice"])
    if question_kind == "experiment":
        return (
            prof["question_kind"] == "experiment"
            and bool(prof["has_gradable_subs"])
            and int(prof["sub_count"]) >= 2
        )
    if slot_kind == "essay":
        if prof["question_kind"] == "essay_multi_part":
            return True
        if innovation_only and prof["sub_count"] >= 2 and prof["question_kind"] != "experiment":
            return True
        return False
    # Regular blank slot
    if prof["question_kind"] == "essay_multi_part":
        return False
    return True


def is_raw_innovation_compatible(
    raw_inn: dict[str, Any],
    slot_kind: str,
    question_kind: str,
    *,
    innovation_only: bool = False,
) -> bool:
    code = str(raw_inn.get("source_node_code") or raw_inn.get("code") or "")
    itype = str(raw_inn.get("source_innovation_type") or raw_inn.get("innovation_type") or "")
    prof = _profile_from_raw(raw_inn, code, itype)
    return _profile_compatible(prof, slot_kind, question_kind, innovation_only=innovation_only)


def compatible_innovation_codes(
    stage: str,
    subject: str,
    slot_kind: str,
    question_kind: str,
    *,
    innovation_only: bool = False,
) -> set[str]:
    return {
        p["code"]
        for p in _innovation_profiles(stage, subject)
        if _profile_compatible(p, slot_kind, question_kind, innovation_only=innovation_only)
    }


def compatible_innovation_indices(
    stage: str,
    subject: str,
    code: str,
    slot_kind: str,
    question_kind: str,
    *,
    innovation_only: bool = False,
) -> tuple[int, ...]:
    return tuple(
        idx
        for idx, p in enumerate(_innovation_profiles(stage, subject))
        if p["code"] == code and _profile_compatible(p, slot_kind, question_kind, innovation_only=innovation_only)
    )


def compatible_innovation_count(
    stage: str,
    subject: str,
    code: str,
    slot_kind: str,
    question_kind: str,
    *,
    innovation_only: bool = False,
) -> int:
    return len(
        compatible_innovation_indices(
            stage, subject, code, slot_kind, question_kind, innovation_only=innovation_only
        )
    )


def _has_regular_template(code: str, style: str) -> bool:
    from app.services.variants import question_bank_templates

    return any(t.question_style == style for t in question_bank_templates().get(code, ()))


def validate_planned_slots_feasibility(
    slot_specs: list[dict[str, Any]],
    pool: list[Any],
    stage: str,
    subject: str,
    *,
    innovation_only: bool = False,
) -> None:
    """Verify before generation that every hard constraint on planned slots has an authorized compatible source."""
    pool_by_id = {n.id: n for n in pool}
    used_inn_pool_idxs: set[int] = set()

    for idx, sp in enumerate(slot_specs):
        pos = f"第 {idx + 1} 题"
        nd = pool_by_id.get(sp["node_id"])
        if nd is None:
            raise ValueError(f"{pos}指定的知识点不在当前教材范围或学科内，请重新规划")
        sk = sp["slot_kind"]
        qk = sp["question_kind"]
        want_inn = bool(sp.get("is_innovation")) or innovation_only

        if qk == "multi_choice":
            if want_inn:
                raise ValueError(f"{pos}（{nd.code}）为多项选择题，不支持创新题标记")
            if not _has_regular_template(nd.code, "multi_choice"):
                raise ValueError(f"{pos}（{nd.code} {nd.name}）当前暂无多项选择题母题，请更换考点或题型")
            continue

        if want_inn:
            compat_idxs = compatible_innovation_indices(stage, subject, nd.code, sk, qk, innovation_only=innovation_only)
            avail = len(compat_idxs)
            if avail <= 0:
                kind_cn = {
                    "single_choice": "选择",
                    "experiment": "实验",
                    "essay_multi_part": "多问解答",
                    "blank": "填空",
                }.get(qk, qk)
                raise ValueError(
                    f"{pos}（{nd.code} {nd.name}）缺少兼容的{kind_cn}创新题母题，无法静默替换，请更换考点、扩大教材范围或取消创新标记"
                )
            free_idx = next((p_idx for p_idx in compat_idxs if p_idx not in used_inn_pool_idxs), None)
            if free_idx is None:
                raise ValueError(
                    f"{pos}（{nd.code} {nd.name}）同一考点最多仅有 {avail} 道兼容创新题，请更换考点或减少重复安排"
                )
            used_inn_pool_idxs.add(free_idx)
            continue

        if qk == "experiment" and not _has_regular_template(nd.code, "experiment"):
            raise ValueError(f"{pos}（{nd.code} {nd.name}）当前暂无实验题母题，请更换考点或调整题型")


def validate_generated_items(
    items: list[dict[str, Any]],
    slot_specs: list[dict[str, Any]],
    *,
    strict_innovation: bool = True,
) -> None:
    """Assert post-generation hard constraints so silent node/type/point/grading drift can never pass."""
    if len(items) != len(slot_specs):
        raise ValueError(f"成卷题量（{len(items)}）与命题计划（{len(slot_specs)}）不一致")

    for idx, (item, spec) in enumerate(zip(items, slot_specs)):
        pos = f"第 {idx + 1} 题"
        if int(item.get("node", -1)) != int(spec["node_id"]):
            raise ValueError(
                f"{pos}成卷考点（{item.get('code')}）与锁定计划不一致，已中止生成"
            )
        if int(item.get("points", 0)) != int(spec["points"]):
            raise ValueError(
                f"{pos}成卷分值（{item.get('points')}）与计划分值（{spec['points']}）不一致"
            )
        sk = spec["slot_kind"]
        qk = spec["question_kind"]
        min_parts = int(spec.get("min_parts") or 0)

        if sk == "choice":
            choices = item.get("choices") or []
            if len(choices) != 4 or not str(item.get("key") or "").strip():
                raise ValueError(f"{pos}应为选择题，但未生成完整的 4 个选项与答案")
            if qk == "multi_choice":
                if item.get("question_kind") != "multi_choice" or len(str(item.get("key") or "")) < 2:
                    raise ValueError(f"{pos}应为多项选择题，但成卷题型不匹配")
        elif qk == "experiment":
            subs = item.get("sub_questions") or []
            req_parts = max(2, min_parts)
            if item.get("question_kind") != "experiment" or len(subs) < req_parts:
                raise ValueError(f"{pos}应为含至少 {req_parts} 个可判分空位的实验题，成卷结构不符")
            if any(not str(s.get("answer") or "").strip() for s in subs):
                raise ValueError(f"{pos}实验题存在缺少标准答案的子空，无法自动逐空判分")
            if sum(int(s.get("points") or 0) for s in subs) != int(spec["points"]):
                raise ValueError(f"{pos}实验题逐空分值之和与本题总分不一致")
        elif min_parts > 0:
            subs = item.get("sub_questions") or []
            if len(subs) < min_parts:
                raise ValueError(f"{pos}要求至少 {min_parts} 个小问，实际生成 {len(subs)} 问")

        if strict_innovation and spec.get("is_innovation") and not item.get("is_innovation"):
            raise ValueError(f"{pos}计划为创新题，但未能生成兼容创新题，已拒绝静默降级")

        # Attach stable slot identity for downstream replacement, snapshot, and grading linkage.
        if spec.get("slot_id"):
            item["slot_id"] = spec["slot_id"]


def compute_module_summary(slot_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarize module distribution by both question count and score share."""
    total_cnt = max(1, len(slot_rows))
    total_pts = max(1, sum(int(r.get("points") or 0) for r in slot_rows))
    acc: dict[str, dict[str, int]] = defaultdict(lambda: {"count": 0, "points": 0})
    order: list[str] = []
    for row in slot_rows:
        mod = str(row.get("module") or "未分组")
        if mod not in acc:
            order.append(mod)
        acc[mod]["count"] += 1
        acc[mod]["points"] += int(row.get("points") or 0)
    return [
        {
            "module": mod,
            "count": acc[mod]["count"],
            "points": acc[mod]["points"],
            "count_ratio": round(acc[mod]["count"] / total_cnt, 3),
            "score_ratio": round(acc[mod]["points"] / total_pts, 3),
        }
        for mod in order
    ]
