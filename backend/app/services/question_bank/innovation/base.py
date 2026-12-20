from typing import Any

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
