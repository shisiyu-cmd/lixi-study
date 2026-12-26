"""Recheck the evidence at planning and assignment time, including after appeals."""

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import Exam, ExamSubmission, QuestionKnowledgeLink, QuestionRecord, Student
from app.services.diagnosis.cognitive import bayesian_effective_mastery, bkt_mastery_probability
from app.services.diagnosis.mastery import _calculate_snapshots, confirmed_submission_clause
from app.services.diagnosis.transfer import evaluate_transfer_evidence


def practice_points(db: Session, student: Student, subject: str) -> list[dict]:
    submissions = (
        db.query(ExamSubmission)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(
            joinedload(ExamSubmission.exam),
            selectinload(ExamSubmission.questions)
            .selectinload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
            selectinload(ExamSubmission.questions).selectinload(QuestionRecord.appeals),
        )
        .filter(
            ExamSubmission.tenant_id == student.tenant_id,
            ExamSubmission.student_id == student.id,
            Exam.tenant_id == student.tenant_id,
            Exam.subject == subject,
            Exam.stage == student.stage,
            confirmed_submission_clause(),
        )
        .order_by(Exam.exam_date.asc(), ExamSubmission.created_at.asc())
        .all()
    )
    today = date.today()
    transfer_map = evaluate_transfer_evidence(db, student, subject, submissions=submissions, today=today)
    node_obs: dict[int, list[tuple[bool, float, bool, int, int]]] = defaultdict(list)
    for sub in submissions:
        days_ago = max(0, (today - sub.exam.exam_date).days)
        for q in sub.questions:
            if q.max_score <= 0 or any(not a.resolved for a in (q.appeals or [])):
                continue
            ratio = max(0.0, min(1.0, q.obtained_score / q.max_score))
            is_ch = q.question_type == "choice"
            for lnk in q.knowledge_links:
                nd = lnk.knowledge_node
                if nd and nd.subject == subject and nd.stage == student.stage:
                    node_obs[nd.id].append((bool(q.is_correct), ratio, is_ch, sub.id, days_ago))

    points = []
    for snap in _calculate_snapshots(student, subject, submissions, {}):
        node = snap.knowledge_node
        ev = transfer_map.get(node.id) or {}
        is_retest_due = bool(ev.get("retest_due", False))
        if node.stage != student.stage or snap.total_score_possible <= 0:
            continue
        if snap.mastery_score >= 75 and not is_retest_due:
            continue
        obs = node_obs.get(node.id, [])
        bkt_p, bkt_conf = bkt_mastery_probability(obs, difficulty=node.difficulty)
        choice_only = bool(obs) and all(o[2] for o in obs)
        eff_m = bayesian_effective_mastery(
            snap.mastery_score,
            snap.attempt_count,
            bkt_p if obs else None,
            difficulty=node.difficulty,
            choice_only=choice_only,
        )
        errors = snap.error_type_counts
        # Family-aware: require >= 2 distinct families solved independently (never same-template renumbering or hint-assisted).
        # Legacy records without family_id fall back only to unassisted variant streaks.
        if ev.get("has_family_evidence"):
            recently_ok = bool(ev.get("transfer_verified") and ev.get("last_independent_correct"))
        else:
            recently_ok = bool(ev.get("legacy_variant_streak"))
        points.append({
            "knowledge_node_id": node.id,
            "code": node.code,
            "name": node.name,
            "mastery_score": snap.mastery_score,
            "effective_mastery": eff_m,
            "bkt_mastery": bkt_p if obs else None,
            "bkt_confidence": bkt_conf if obs else None,
            "conquered": False,  # This list only contains historical mastery below 75%.
            "recently_correct": recently_ok,
            "attempt_count": snap.attempt_count,
            "correct_count": snap.correct_count,
            "top_error_type": max(errors, key=errors.get) if errors else None,
            # M3 (D1) evidence breakdown
            "distinct_families_correct": int(ev.get("distinct_families_correct", 0)),
            "independent_correct_count": int(ev.get("independent_correct_count", 0)),
            "assisted_correct_count": int(ev.get("assisted_correct_count", 0)),
            "same_family_repeat_correct": bool(ev.get("same_family_repeat_correct", False)),
            "transfer_verified": bool(ev.get("transfer_verified", False)),
            "retest_due": bool(ev.get("retest_due", False)),
            "next_retest_date": ev.get("next_retest_date"),
            "last_evidence_date": ev.get("last_evidence_date"),
            "evidence_status": ev.get("evidence_status", "focus"),
            "recommended_purpose": ev.get("recommended_purpose", "consolidation"),
            "reason_text": ev.get("reason_text", "已有错题记录，原因待确认"),
            "solved_family_ids": list(ev.get("solved_family_ids") or []),
        })
    return sorted(
        points,
        key=lambda p: (
            not p["retest_due"],
            p["recently_correct"],
            p["effective_mastery"],
            p["mastery_score"],
            -p["attempt_count"],
            p["code"],
        ),
    )
