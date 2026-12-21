from collections import Counter, defaultdict
from datetime import date

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.entities import (
    Exam,
    ExamSubmission,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    StudentMasterySnapshot,
)


def confirmed_submission_clause():
    """Only graded work eligible for real interventions, including in development."""
    provider = func.lower(func.trim(func.coalesce(ExamSubmission.parser_provider, "")))
    confirmed = ExamSubmission.status == "confirmed"
    return and_(confirmed, provider != "", ~provider.startswith("demo"), ~provider.startswith("seed-demo"))


def _countable_submission_clause():
    if get_settings().APP_ENV == "development":
        provider = func.lower(func.trim(func.coalesce(ExamSubmission.parser_provider, "")))
        confirmed = ExamSubmission.status == "confirmed"
        return or_(confirmed, provider.in_(("demo-mode", "demo-mode+cached-master", "seed-demo")))
    return confirmed_submission_clause()


def _is_countable_submission(sub: ExamSubmission) -> bool:
    provider = (sub.parser_provider or "").strip().lower()
    if get_settings().APP_ENV == "development":
        return sub.status == "confirmed" or provider in ("demo-mode", "demo-mode+cached-master", "seed-demo")
    return sub.status == "confirmed" and bool(provider) and not provider.startswith(("demo", "seed-demo"))


def recompute_student_mastery(
    db: Session, student: Student, subject: str, *, commit=True
) -> list[StudentMasterySnapshot]:
    """
    Recompute time-decayed, difficulty-weighted mastery snapshots for one student in one subject.
    """
    submissions = (
        db.query(ExamSubmission)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.questions)
            .joinedload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
        )
        .filter(
            ExamSubmission.tenant_id == student.tenant_id,
            ExamSubmission.student_id == student.id,
            Exam.subject == subject,
            _countable_submission_clause(),
        )
        .all()
    )

    # Sync snapshots in DB
    existing = {
        s.knowledge_node_id: s
        for s in db.query(StudentMasterySnapshot)
        .filter(
            StudentMasterySnapshot.student_id == student.id,
            StudentMasterySnapshot.subject == subject,
        )
        .all()
    }

    updated = _calculate_snapshots(student, subject, submissions, existing, db)
    if commit:
        db.commit()
    else:
        db.flush()
    return updated


def _calculate_snapshots(student, subject, submissions, existing, db=None):
    today = date.today()
    # node_id -> accumulators
    stats: dict[int, dict] = defaultdict(
        lambda: {
            "weighted_earned": 0.0,
            "weighted_possible": 0.0,
            "attempt_count": 0,
            "correct_count": 0,
            "raw_earned": 0.0,
            "raw_possible": 0.0,
            "errors": Counter(),
        }
    )

    for sub in submissions:
        days_ago = max(0, (today - sub.exam.exam_date).days)
        # Exponential recency weight: half-life = 45 days
        time_weight = 0.5 ** (days_ago / 45.0)

        for q in sub.questions:
            if q.max_score <= 0:
                continue
            for link in q.knowledge_links:
                node = link.knowledge_node
                if not node or node.subject != subject:
                    continue
                diff_weight = 0.8 + 0.08 * node.difficulty
                w = time_weight * diff_weight * link.weight
                acc = stats[node.id]
                acc["node"] = node
                acc["weighted_earned"] += q.obtained_score * w
                acc["weighted_possible"] += q.max_score * w
                acc["raw_earned"] += q.obtained_score
                acc["raw_possible"] += q.max_score
                acc["attempt_count"] += 1
                if q.is_correct:
                    acc["correct_count"] += 1
                elif q.error_type:
                    acc["errors"][q.error_type] += 1

    # Remove stale snapshots no longer backed by any questions
    for nid, snap in list(existing.items()):
        if nid not in stats:
            if db is not None:
                db.delete(snap)
            existing.pop(nid)

    updated: list[StudentMasterySnapshot] = []
    for nid, acc in stats.items():
        mastery = (
            round(100.0 * acc["weighted_earned"] / acc["weighted_possible"], 1)
            if acc["weighted_possible"] > 0
            else 0.0
        )
        mastery = max(0.0, min(100.0, mastery))
        snap = existing.get(nid)
        if not snap:
            snap = StudentMasterySnapshot(
                tenant_id=student.tenant_id,
                student_id=student.id,
                subject=subject,
                knowledge_node_id=nid,
            )
            if db is not None:
                db.add(snap)
            else:
                snap.knowledge_node = acc["node"]
        snap.mastery_score = mastery
        snap.attempt_count = acc["attempt_count"]
        snap.correct_count = acc["correct_count"]
        snap.total_score_earned = round(acc["raw_earned"], 2)
        snap.total_score_possible = round(acc["raw_possible"], 2)
        snap.error_type_counts = dict(acc["errors"])
        updated.append(snap)

    return updated
