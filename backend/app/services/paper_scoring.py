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


def _sub_blank_rubric_name(idx: int, part: dict) -> str:
    label = str(part.get("label") or f"({idx})").strip()
    prompt = " ".join(str(part.get("prompt") or "").split())
    ans = str(part.get("answer") or part.get("key") or "").strip()
    unit = str(part.get("unit") or "").strip()
    ans_txt = f"{ans} {unit}".strip() if ans else ""
    if prompt and ans_txt:
        return f"{label} {prompt[:28]}（答：{ans_txt[:24]}）"[:120]
    if ans_txt:
        return f"{label} 正确填写：{ans_txt[:36]}"[:120]
    if prompt:
        return f"{label} {prompt[:48]}"[:120]
    return f"{label} 填空正确"


def _build_flat_sub_rubric(parts: list[dict]) -> list[dict]:
    """Derive top-level display rubric from already-validated sub-questions without altering any part points."""
    flat: list[dict] = []
    for idx_p, part in enumerate(parts, 1):
        if part.get("rubric"):
            for step in part["rubric"]:
                flat.append(
                    {
                        "name": f"{part.get('label', '')} {step['name']}".strip()[:120],
                        "points": step["points"],
                    }
                )
        else:
            flat.append(
                {
                    "name": _sub_blank_rubric_name(idx_p, part),
                    "points": int(part["points"]) if int(part["points"]) == part["points"] else part["points"],
                }
            )
    return flat


def _valid_rubric_rows(rows: object, total: object) -> bool:
    if not isinstance(rows, list) or not rows:
        return False
    if type(total) not in (int, float) or not isfinite(total) or total <= 0:
        return False
    acc = 0.0
    for step in rows:
        if not isinstance(step, dict):
            return False
        w = step.get("points")
        if type(w) not in (int, float) or not isfinite(w) or w <= 0:
            return False
        acc += w
    return acc == total


def _align_single_item_rubric(item: dict, pts: int) -> None:
    """Align top-level rubric of a single-part item strictly to ``pts``."""
    if item.get("choices"):
        if item.get("question_kind") == "multi_choice":
            item["rubric"] = [
                {"name": f"全部选对得 {pts} 分，少选且无错选按规则得部分分，有错选得 0 分", "points": pts}
            ]
        else:
            item["rubric"] = [
                {"name": f"选对唯一正确选项得 {pts} 分，错选或不选得 0 分", "points": pts}
            ]
        return
    raw_rubric = item.get("rubric")
    if raw_rubric or item.get("kind") == "manual":
        try:
            item["rubric"] = _steps(raw_rubric or [], pts)
        except HTTPException:
            item["rubric"] = [{"name": "写出正确表达式与答案", "points": pts}]


def align_scores(items: list[dict]) -> list[dict]:
    """Never mutate the JSON loaded from an existing paper or its history."""
    out = deepcopy(items)
    for i, item in enumerate(out, 1):
        parts = item.get("sub_questions") or []
        is_structured = bool(parts) or item.get("kind") == "manual"
        pts = item.get("points")
        if is_structured:
            if type(pts) not in (float, int) or not isfinite(pts) or pts < 1 or int(pts) != pts:
                raise HTTPException(422, f"第 {i} 题满分须为正整数")
            pts_int = int(pts)
            if not isinstance(parts, list) or len(parts) > pts_int or any(not isinstance(q, dict) for q in parts):
                raise HTTPException(422, f"第 {i} 题需要为每个小问保留至少 1 分")
            if parts:
                weights = [p.get("points", 1) for p in parts]
                if any(type(w) not in (float, int) or not isfinite(w) or w <= 0 for w in weights):
                    raise HTTPException(422, f"第 {i} 题小问分值不合法")
                for part, value in zip(parts, split_points(pts_int, weights)):
                    part["points"] = value
                    if part.get("rubric") or item.get("kind") == "manual":
                        part["rubric"] = _steps(part.get("rubric") or [], value)
                # Always derive top-level rubric from aligned sub-questions so PDF/Word keys,
                # answer sheets, and auto-grading share one exact point source of truth.
                item["rubric"] = _build_flat_sub_rubric(parts)
            else:
                item["rubric"] = _steps(item.get("rubric") or [], pts_int)
        elif type(pts) in (float, int) and isfinite(pts) and pts >= 1 and int(pts) == pts:
            _align_single_item_rubric(item, int(pts))
    return out


def prepare_persisted_items(items: list[dict]) -> list[dict]:
    """Read-only compatibility adapter for legacy persisted papers/drafts during submit or dispatch.

    - Never mutates the caller's list or persisted DB JSON.
    - NEVER auto-rescales manual rubrics, sub-question points, or sub-step rubrics; any real scoring
      conflict still raises HTTP 409 via strict ``verify_scores``.
    - Only rebuilds mismatched top-level display ``rubric`` on auto-graded items whose true scoring
      fields (points, sub_questions, nested rubrics) are already strictly valid.
    """
    out = deepcopy(items)
    for item in out:
        if not isinstance(item, dict):
            continue
        if item.get("kind") == "manual":
            # Manual items rely directly on rubric for teacher scoring: never auto-repair.
            continue
        pts = item.get("points")
        pts_valid_int = type(pts) in (int, float) and isfinite(pts) and pts >= 1 and int(pts) == pts
        parts = item.get("sub_questions")
        if parts:
            # Auto-graded multi_blank / experiment: ONLY repair missing/mismatched top-level display rubric
            # when sub-question points & any nested sub-rubrics are ALREADY strictly valid.
            if not pts_valid_int or not isinstance(parts, list) or any(not isinstance(q, dict) for q in parts):
                continue
            part_pts = [q.get("points") for q in parts]
            if any(type(w) not in (int, float) or not isfinite(w) or w <= 0 for w in part_pts):
                continue
            if sum(part_pts) != pts:
                continue
            nested_ok = all(
                _valid_rubric_rows(q["rubric"], q.get("points"))
                for q in parts
                if q.get("rubric")
            )
            if not nested_ok:
                continue
            if not _valid_rubric_rows(item.get("rubric"), pts):
                item["rubric"] = _build_flat_sub_rubric(parts)
        elif pts_valid_int and item.get("rubric") and not _valid_rubric_rows(item.get("rubric"), pts):
            # Auto-graded single item (choice / blank / formula / reaction / interval): rebuild top-level display rubric only.
            _align_single_item_rubric(item, int(pts))
    verify_scores(out)
    return out


def aligned_rubric_for_display(item: dict) -> list[dict]:
    """Return a display-ready rubric whose point sum strictly matches ``item['points']``."""
    pts = item.get("points")
    raw = item.get("rubric") or []
    parts = item.get("sub_questions") or []
    if type(pts) in (int, float) and isfinite(pts) and pts >= 1 and int(pts) == pts:
        pts_int = int(pts)
        # If sub_questions exist, verify both total sum AND step/part alignment
        if parts:
            try:
                aligned = align_scores([item])[0]
                return aligned.get("rubric") or []
            except HTTPException:
                pass
        elif raw and all(
            isinstance(s, dict) and type(s.get("points")) in (int, float) and isfinite(s["points"]) and s["points"] > 0
            for s in raw
        ) and sum(s["points"] for s in raw) == pts_int:
            return raw
        else:
            try:
                aligned = align_scores([item])[0]
                return aligned.get("rubric") or []
            except HTTPException:
                pass
    return raw


def verify_scores(items):
    for i, item in enumerate(items, 1):
        parts = item.get("sub_questions") or []
        groups = [(parts, item.get("points"))] if parts else []
        if item.get("kind") == "manual" or parts:
            groups.append((item.get("rubric") or [], item.get("points")))
        elif item.get("rubric") and item.get("points") is not None:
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
