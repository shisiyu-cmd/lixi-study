"""
4-Fold Deterministic Confidence Cross-Validation Engine (Grading Audit).
Verifies VLM / teacher / OMR outputs before results enter official mastery snapshots:
  Fold 1: Red-pen score vs Rubric step-sum consistency
  Fold 2: Question max/obtained sum vs Exam total score conservation
  Fold 3: Fill-in dual-channel check (Local OCR + SymPy/Pint/Chem/Formula vs VLM summary)
  Fold 4: Low confidence (< 0.80) or open student appeal auto-routing
"""

from __future__ import annotations

from typing import Any

from app.services.grading import formula_equal, reaction
from app.services.variants import equal


def _rubric_sum(hits: list[dict] | None) -> float | None:
    if not hits:
        return None
    ratios = {"hit": 1.0, "partial": 0.5, "miss": 0.0}
    total = 0.0
    valid = 0
    for h in hits:
        if not isinstance(h, dict):
            continue
        pts = h.get("points")
        st = h.get("status")
        if pts is not None and st in ratios:
            total += float(pts) * ratios[st]
            valid += 1
    return round(total, 2) if valid > 0 else None


def _answers_equivalent(a: str, b: str) -> bool:
    sa, sb = (a or "").strip(), (b or "").strip()
    if not sa or not sb:
        return True
    if sa.lower() == sb.lower():
        return True
    try:
        if equal(sa, sb) or formula_equal(sa, sb):
            return True
    except Exception:
        pass
    try:
        return reaction(sa) == reaction(sb)
    except Exception:
        return False


def audit_question_record(
    *,
    obtained_score: float,
    max_score: float,
    confidence: float,
    red_score: float | None = None,
    rubric_hits: list[dict] | None = None,
    vlm_answer: str = "",
    local_ocr_answer: str | None = None,
    has_open_appeal: bool = False,
    question_type: str = "calculation",
) -> list[dict[str, str]]:
    """Run per-question 4-fold checks and return structured audit warnings."""
    flags: list[dict[str, str]] = []

    # Fold 1: Red-pen score vs Rubric step-sum cross-check
    r_sum = _rubric_sum(rubric_hits)
    if red_score is not None and r_sum is not None and abs(float(red_score) - r_sum) > 0.5:
        flags.append(
            {
                "code": "red_vs_rubric_mismatch",
                "severity": "high",
                "message": f"红笔分({red_score:g})与采分点加总({r_sum:g})不一致，需人工复核",
            }
        )
    if r_sum is not None and abs(float(obtained_score) - r_sum) > 0.5:
        flags.append(
            {
                "code": "score_vs_rubric_mismatch",
                "severity": "medium",
                "message": f"得分({obtained_score:g})与采分点合计({r_sum:g})存在偏差",
            }
        )

    # Bound check
    if obtained_score < 0 or obtained_score > max_score + 0.01:
        flags.append(
            {
                "code": "score_out_of_bounds",
                "severity": "high",
                "message": f"得分({obtained_score:g})超出本题满分({max_score:g})范围",
            }
        )

    # Fold 3: Fill-in dual-channel check (Local OCR + SymPy vs VLM)
    if local_ocr_answer and question_type in ("fill", "choice") and not _answers_equivalent(vlm_answer, local_ocr_answer):
        flags.append(
            {
                "code": "dual_channel_mismatch",
                "severity": "high",
                "message": f"双通道识别冲突：本地OCR='{local_ocr_answer}' vs 视觉模型='{vlm_answer}'",
            }
        )

    # Fold 4: Low confidence or student appeal
    if confidence < 0.80:
        flags.append(
            {
                "code": "low_confidence",
                "severity": "medium",
                "message": f"识别置信度偏低({int(round(confidence * 100))}%)，已路由至复核队列",
            }
        )
    if has_open_appeal:
        flags.append(
            {
                "code": "student_appeal",
                "severity": "high",
                "message": "学生已发起本题得分申诉，待老师核定",
            }
        )
    return flags


def audit_submission_summary(
    questions: list[dict[str, Any]],
    total_obtained: float,
    total_max: float,
) -> dict[str, Any]:
    """
    Fold 2: Paper-level sum conservation check + aggregate audit report.
    """
    paper_flags: list[dict[str, str]] = []
    sum_obtained = round(sum(float(q.get("obtained_score", 0.0)) for q in questions), 2)
    sum_max = round(sum(float(q.get("max_score", 0.0)) for q in questions), 2)

    if questions and abs(sum_obtained - float(total_obtained)) > 0.5:
        paper_flags.append(
            {
                "code": "obtained_sum_mismatch",
                "severity": "high",
                "message": f"小题得分之和({sum_obtained:g})与卷面总分({total_obtained:g})不守恒",
            }
        )
    if questions and total_max > 0 and abs(sum_max - float(total_max)) > 1.0:
        paper_flags.append(
            {
                "code": "max_sum_mismatch",
                "severity": "medium",
                "message": f"小题满分之和({sum_max:g})与试卷设定满分({total_max:g})不一致",
            }
        )

    flagged_q_count = sum(1 for q in questions if q.get("audit_flags"))
    return {
        "passed": len(paper_flags) == 0 and flagged_q_count == 0,
        "flagged_questions": flagged_q_count,
        "paper_flags": paper_flags,
        "sum_obtained": sum_obtained,
        "sum_max": sum_max,
    }
