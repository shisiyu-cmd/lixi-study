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
            Exam.stage == student.stage,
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


def _effective_link_weights(links: list[QuestionKnowledgeLink], subject: str) -> list[tuple[QuestionKnowledgeLink, float]]:
    """Normalize multi-node attribution so composite questions don't double-count secondary nodes."""
    relevant = [lnk for lnk in links if lnk.knowledge_node and lnk.knowledge_node.subject == subject]
    if not relevant:
        return []
    if len(relevant) == 1:
        return [(relevant[0], float(relevant[0].weight or 1.0))]
    # If legacy uniform weights (all ~1.0), assign primary/secondary attribution (0.7/0.3 or 0.6/0.25/0.15)
    raw_weights = [float(lnk.weight or 1.0) for lnk in relevant]
    if all(abs(w - 1.0) < 1e-6 for w in raw_weights):
        ordered = sorted(relevant, key=lambda lnk: lnk.id or 0)
        if len(ordered) == 2:
            split = (0.7, 0.3)
        else:
            rest = round(0.4 / max(1, len(ordered) - 1), 3)
            split = (0.6,) + (rest,) * (len(ordered) - 1)
        return list(zip(ordered, split))
    total_w = sum(raw_weights) or 1.0
    return [(lnk, w / total_w) for lnk, w in zip(relevant, raw_weights)]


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
        if sub.exam and sub.exam.stage != student.stage:
            continue
        days_ago = max(0, (today - sub.exam.exam_date).days)
        # Exponential recency weight: half-life = 45 days
        time_weight = 0.5 ** (days_ago / 45.0)

        for q in sub.questions:
            if q.max_score <= 0:
                continue
            for link, attr_weight in _effective_link_weights(list(q.knowledge_links or []), subject):
                node = link.knowledge_node
                if not node or node.subject != subject or node.stage != student.stage:
                    continue
                diff_weight = 0.8 + 0.08 * node.difficulty
                w = time_weight * diff_weight * attr_weight
                acc = stats[node.id]
                acc["node"] = node
                acc["weighted_earned"] += q.obtained_score * w
                acc["weighted_possible"] += q.max_score * w
                acc["raw_earned"] += q.obtained_score
                acc["raw_possible"] += q.max_score
                acc["attempt_count"] += 1
                if q.is_correct:
                    acc["correct_count"] += 1
                elif q.error_type and attr_weight >= 0.45:
                    # Only attribute error_type to primary node(s) so composite questions don't pollute secondary nodes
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
