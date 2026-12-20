from typing import Any

from ..common import mk, mp, sq

INNOVATION_LABELS: dict[str, str] = {
    "new_definition": "新定义探究",
    "tech_context": "科技情境建模",
    "open_ended": "开放性试题",
    "lab_innovation": "实验创新设计",
    "cross_discipline": "跨学科综合",
}


def _innov(
    item: dict[str, Any],
    *,
    code: str,
    stage: str,
    subject: str,
    innovation_type: str,
    context_carrier: str,
    scaffolding_hints: list[str],
    open_constraints: dict[str, Any] | None = None,
    competency_tags: list[str] | None = None,
) -> dict[str, Any]:
    out = dict(item)
    out["code"] = code
    out["stage"] = stage
    out["subject"] = subject
    out["is_innovation"] = True
    out["innovation_type"] = innovation_type
    out["innovation_label"] = INNOVATION_LABELS.get(innovation_type, "高考创新题")
    out["context_carrier"] = context_carrier
    out["scaffolding_hints"] = list(scaffolding_hints[:3])
    if open_constraints:
        out["open_constraints"] = open_constraints
        out["kind"] = "open_constraint"
        out["question_kind"] = "open_ended"
    tags = list(out.get("competency_tags") or [])
    for t in (competency_tags or []) + [INNOVATION_LABELS.get(innovation_type, "创新迁移")]:
        if t and t not in tags:
            tags.append(t)
    out["competency_tags"] = tags
    return out


def inn_mp(
    *,
    code: str,
    stage: str,
    subject: str,
    innovation_type: str,
    context_carrier: str,
    stem: str,
    parts: list[tuple[str, Any, int, str]],
    solution: str,
    hints: list[str],
    fig: dict[str, Any] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Build a multi-part innovation item with exact points == sub_questions == rubric."""
    subs = [
        sq(p, a, pts, kind, rubric=[(f"第({i})问核心推理与规范结论", pts)])
        for i, (p, a, pts, kind) in enumerate(parts, 1)
    ]
    total_pts = sum(s["points"] for s in subs)
    item = mp(stem, subs, solution, tags=tags, fig=fig, points=total_pts)
    return _innov(
        item,
        code=code,
        stage=stage,
        subject=subject,
        innovation_type=innovation_type,
        context_carrier=context_carrier,
        scaffolding_hints=hints,
        competency_tags=tags,
    )


def inn_num(
    *,
    code: str,
    stage: str,
    subject: str,
    innovation_type: str,
    context_carrier: str,
    stem: str,
    answer: Any,
    distractors: list[Any],
    solution: str,
    hints: list[str],
    unit: str = "",
    points: int = 6,
    fig: dict[str, Any] | None = None,
    open_constraints: dict[str, Any] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Build a single-answer / open-constraint innovation item with exact points == rubric."""
    rubric = [("建立核心模型与关键关系式", max(1, points // 2)), ("准确计算或验证满足全部约束条件", points - max(1, points // 2))]
    item = mk(stem, answer, solution, distractors, rubric=rubric, unit=unit, tags=tags, fig=fig, points=points)
    return _innov(
        item,
        code=code,
        stage=stage,
        subject=subject,
        innovation_type=innovation_type,
        context_carrier=context_carrier,
        scaffolding_hints=hints,
        open_constraints=open_constraints,
        competency_tags=tags,
    )
