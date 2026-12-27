"""Scoring invariants shared by creation, revision, dispatch and grading."""
from copy import deepcopy
from math import isfinite

from fastapi import HTTPException

from app.services.question_bank.common import sub_rubric, split_points


def _steps(raw, points):
    if not isinstance(raw, list) or any(
        not isinstance(step, dict) or not isinstance(step.get("name"), str) or not step["name"].strip()
        or type(step.get("points")) not in (float, int) or not isfinite(step["points"]) or step["points"] <= 0
        for step in raw
    ):
        raise HTTPException(422, "请检查解答题的采分点名称及分值")
    if raw and sum(step["points"] for step in raw) == points:
        return [dict(name=s["name"], points=s["points"]) for s in raw]
    return sub_rubric(points, raw)


def align_scores(items: list[dict]) -> list[dict]:
    """Never mutate the JSON loaded from an existing paper or its history."""
    out = deepcopy(items)
    for i, item in enumerate(out, 1):
        if not item.get("sub_questions") and item.get("kind") != "manual":
            continue
        pts = item.get("points")
        if type(pts) not in (float, int) or not isfinite(pts) or pts < 1 or int(pts) != pts:
            raise HTTPException(422, f"第 {i} 题满分须为正整数")
        pts = int(pts)
        parts = item.get("sub_questions") or []
        if not isinstance(parts, list) or len(parts) > pts or any(not isinstance(q, dict) for q in parts):
            raise HTTPException(422, f"第 {i} 题需要为每个小问保留至少 1 分")
        if parts:
            weights = [p.get("points", 1) for p in parts]
            if any(type(w) not in (float, int) or not isfinite(w) or w <= 0 for w in weights):
                raise HTTPException(422, f"第 {i} 题小问分值不合法")
            for part, value in zip(parts, split_points(pts, weights)):
                part["points"] = value
                if part.get("rubric") or item.get("kind") == "manual":
                    part["rubric"] = _steps(part.get("rubric") or [], value)
        if item.get("kind") == "manual":
            if parts:
                item["rubric"] = [
                    dict(name=f"{p.get('label', '')} {s['name']}".strip()[:120], points=s["points"])
                    for p in parts for s in p["rubric"]
                ]
            else:
                item["rubric"] = _steps(item.get("rubric") or [], pts)
    return out


def verify_scores(items):
    for i, item in enumerate(items, 1):
        parts = item.get("sub_questions") or []
        groups = [(parts, item.get("points"))] if parts else []
        if item.get("kind") == "manual":
            groups.append((item.get("rubric") or [], item.get("points")))
        groups.extend((p["rubric"], p.get("points")) for p in parts if p.get("rubric"))
        for rows, total in groups:
            weights = [s.get("points") for s in rows]
            if (not rows or any(type(w) not in (int, float) or not isfinite(w) or w <= 0 for w in weights)
                    or sum(weights) != total):
                raise HTTPException(409, f"第 {i} 题采分点或小问与满分不符，请教师重新保存分值后再继续")


def inconsistent_rubric(sub):
    if sub.parser_provider != "rubric":
        return []
    return [q for q in sub.questions if q.evidence and
            sum(h["points"] for h in q.evidence.hits) != q.max_score]


def reset_inconsistent_rubric(sub):
    """Only called after an explicit teacher decision on a pending submission."""
    if sub.status != "review_needed":
        raise HTTPException(409, "已确认的成绩需先重开复核")
    audit = []
    for question in inconsistent_rubric(sub):
        hits = question.evidence.hits
        points = question.max_score
        if not hits or points <= 0 or int(points) != points:
            raise HTTPException(422, "原始评分标准不完整，无法按比例重分")
        steps = _steps(hits, int(points))
        audit.append({"question": question.id, "before": [h["points"] for h in hits],
                      "after": [step["points"] for step in steps], "previous_score": question.obtained_score})
        question.evidence.hits = [dict(step, status="pending", score=0, evidence="") for step in steps]
        question.teacher_verified = False
        question.obtained_score = 0
        question.is_correct = False
        question.confidence = 0
        question.error_type = "待阅卷"
    if not audit:
        raise HTTPException(409, "当前没有需要重新分配的采分点")
    sub.total_obtained = round(sum(q.obtained_score for q in sub.questions), 2)
    return audit


def needs_approval(item: dict) -> bool:
    return bool(item.get("needs_teacher_review")) or (
        str(item.get("provider") or "").startswith(("agent:", "ai-verified:", "ai-innovation:"))
        and not item.get("teacher_approved")
    )
