"""Recheck the evidence at planning and assignment time, including after appeals."""

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import Exam, ExamSubmission, QuestionKnowledgeLink, QuestionRecord, Student
from app.services.diagnosis.cognitive import bayesian_effective_mastery, bkt_mastery_probability
from app.services.diagnosis.mastery import _calculate_snapshots, confirmed_submission_clause


def practice_points(db: Session, student: Student, subject: str) -> list[dict]:
    submissions = (
        db.query(ExamSubmission)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(
            joinedload(ExamSubmission.exam),
            selectinload(ExamSubmission.questions)
            .selectinload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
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
    node_obs: dict[int, list[tuple[bool, float, bool, int, int]]] = defaultdict(list)
    attempts_seq: dict[int, list[bool]] = defaultdict(list)
    variant_seq: dict[int, list[bool]] = defaultdict(list)
    for sub in submissions:
        days_ago = max(0, (today - sub.exam.exam_date).days)
        is_variant = sub.exam.source_mode in ("single", "class", "personal", "tiers")
        for q in sub.questions:
            if q.max_score <= 0:
                continue
            ratio = max(0.0, min(1.0, q.obtained_score / q.max_score))
            is_ch = q.question_type == "choice"
            for lnk in q.knowledge_links:
                nd = lnk.knowledge_node
                if nd and nd.subject == subject and nd.stage == student.stage:
                    node_obs[nd.id].append((bool(q.is_correct), ratio, is_ch, sub.id, days_ago))
                    attempts_seq[nd.id].append(bool(q.is_correct))
                    if is_variant:
                        variant_seq[nd.id].append(bool(q.is_correct))
                    elif not q.is_correct:
                        variant_seq[nd.id].clear()

    recently_correct = {
        nid for nid, seq in variant_seq.items()
        if seq[-2:] == [True, True] and attempts_seq.get(nid, [False])[-1]
    }
    points = []
    for snap in _calculate_snapshots(student, subject, submissions, {}):
        node = snap.knowledge_node
        if node.stage != student.stage or snap.mastery_score >= 75 or snap.total_score_possible <= 0:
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
        points.append({
            "knowledge_node_id": node.id,
            "code": node.code,
            "name": node.name,
            "mastery_score": snap.mastery_score,
            "effective_mastery": eff_m,
            "bkt_mastery": bkt_p if obs else None,
            "bkt_confidence": bkt_conf if obs else None,
            "conquered": False,  # This list only contains historical mastery below 75%.
            "recently_correct": node.id in recently_correct,
            "attempt_count": snap.attempt_count,
            "correct_count": snap.correct_count,
            "top_error_type": max(errors, key=errors.get) if errors else None,
        })
    return sorted(
        points,
        key=lambda p: (
            p["recently_correct"],
            p["effective_mastery"],
            p["mastery_score"],
            -p["attempt_count"],
            p["code"],
        ),
    )
