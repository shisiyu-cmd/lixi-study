from collections import Counter, defaultdict
from datetime import date

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.models.entities import (
    Exam,
    ExamSubmission,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    StudentMasterySnapshot,
)
from app.services.grading_evidence import collect_question_assessments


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
            selectinload(ExamSubmission.questions)
            .selectinload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
            selectinload(ExamSubmission.questions).selectinload(QuestionRecord.appeals),
            selectinload(ExamSubmission.questions).joinedload(QuestionRecord.evidence),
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

    excluded_qids, _ = collect_question_assessments(db, submissions)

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

    updated = _calculate_snapshots(
        student, subject, submissions, existing, db, excluded_qids=excluded_qids
    )
    if commit:
        db.commit()
    else:
        db.flush()
    return updated


def live_student_weakness_weights(
    db: Session,
    students: list[Student],
    subject: str,
) -> dict[int, dict[int, int]]:
    """Compute live per-student node weakness weights (100 - mastery) strictly from valid non-suspect evidence."""
    if not students:
        return {}
    by_id = {s.id: s for s in students}
    submissions = (
        db.query(ExamSubmission)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(
            joinedload(ExamSubmission.exam),
            selectinload(ExamSubmission.questions)
            .selectinload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
            selectinload(ExamSubmission.questions).selectinload(QuestionRecord.appeals),
            selectinload(ExamSubmission.questions).joinedload(QuestionRecord.evidence),
        )
        .filter(
            ExamSubmission.student_id.in_(list(by_id.keys())),
            Exam.subject == subject,
            confirmed_submission_clause(),
        )
        .all()
    )
    excluded_qids, _ = collect_question_assessments(db, submissions)
    subs_by_student: dict[int, list[ExamSubmission]] = defaultdict(list)
    for sub in submissions:
        st = by_id.get(sub.student_id)
        if st and sub.tenant_id == st.tenant_id and sub.exam and sub.exam.stage == st.stage:
            subs_by_student[st.id].append(sub)

    out: dict[int, dict[int, int]] = defaultdict(dict)
    for st in students:
        snaps = _calculate_snapshots(
            st, subject, subs_by_student.get(st.id, []), {}, excluded_qids=excluded_qids
        )
        for snap in snaps:
            out[st.id][snap.knowledge_node_id] = int(100 - snap.mastery_score)
    return out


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


def _calculate_snapshots(
    student,
    subject,
    submissions,
    existing,
    db=None,
    *,
    excluded_qids: set[int] | None = None,
):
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
            if q.max_score <= 0 or (excluded_qids and q.id in excluded_qids):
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
