"""Pure item-presentation and blueprint metadata helpers shared by paper routes."""

from __future__ import annotations

_QTYPE_LABELS = {
    "single_choice": "单项选择题",
    "multi_choice": "多项选择题",
    "multi_blank": "多空填空题",
    "experiment": "实验探究题",
    "essay_multi_part": "解答题（多小问）",
    "blank": "填空题",
    "formula": "公式题",
    "reaction": "化学方程式题",
}


def _public_item(item: dict, show: bool) -> dict:
    """Remove answers/solutions/rubrics from an item (including nested sub_questions) when answers are hidden."""
    if "_recent_families" in item or "_recent_snapshots" in item:
        item = {k: v for k, v in item.items() if k not in ("_recent_families", "_recent_snapshots")}
    if show:
        return item
    out = {k: v for k, v in item.items() if k not in ("key", "solution", "rubric", "provider", "sandbox_checks", "sandbox_attempts")}
    if out.get("sub_questions"):
        out["sub_questions"] = [
            {k: v for k, v in sub.items() if k not in ("answer", "key", "solution", "rubric")}
            for sub in out["sub_questions"]
        ]
    return out


def _tier_band(tier: str | None) -> int:
    return {"basic": 80, "medium": 65, "hard": 45}.get(tier or "medium", 65)


def _difficulty_of(it: dict) -> float:
    if it.get("difficulty_p") is not None:
        try:
            return round(float(it["difficulty_p"]), 3)
        except (TypeError, ValueError):
            pass
    tier = str(it.get("tier") or "medium")
    return {"basic": 0.85, "medium": 0.62, "hard": 0.42}.get(tier, 0.62)


def _qtype_of(it: dict) -> str:
    qk = it.get("question_kind")
    if qk in _QTYPE_LABELS:
        return _QTYPE_LABELS[qk]
    kind = it.get("kind")
    if kind == "manual":
        return "解答题"
    if it.get("choices"):
        return "选择题"
    if kind in ("multi_blank",):
        return "多空填空题"
    return "填空题"
