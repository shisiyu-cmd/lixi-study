"""Recheck the evidence at planning and assignment time, including after appeals."""

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import Exam, ExamSubmission, QuestionKnowledgeLink, QuestionRecord, Student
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
            confirmed_submission_clause(),
        )
        .all()
    )
    points = []
    for snap in _calculate_snapshots(student, subject, submissions, {}):
        node = snap.knowledge_node
        if node.stage != student.stage or snap.mastery_score >= 75 or snap.total_score_possible <= 0:
            continue
        errors = snap.error_type_counts
        points.append({
            "knowledge_node_id": node.id,
            "code": node.code,
            "name": node.name,
            "mastery_score": snap.mastery_score,
            "attempt_count": snap.attempt_count,
            "correct_count": snap.correct_count,
            "top_error_type": max(errors, key=errors.get) if errors else None,
        })
    return sorted(points, key=lambda p: (p["mastery_score"], -p["attempt_count"], p["code"]))
