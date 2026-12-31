from collections import Counter, defaultdict

from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.models.entities import (
    Exam,
    ExamSubmission,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    StudentMasterySnapshot,
    Tenant,
)
from app.schemas.schemas import (
    ClassroomWeakPointItem,
    StudentOverviewRow,
    TeacherDashboardOut,
)

from .mastery import _calculate_snapshots, _is_countable_submission
from app.services.grading_evidence import collect_question_assessments


def build_teacher_dashboard(
    db: Session,
    tenant: Tenant,
    subject: str,
    stage: str | None = None,
    classroom_id: int | None = None,
    access_filter=True,
) -> TeacherDashboardOut:
    """Aggregate student & class-level weakness analytics for the teacher workspace."""
    student_q = (
        db.query(Student)
        .options(joinedload(Student.classroom))
        .filter(Student.tenant_id == tenant.id, access_filter)
    )
    if stage:
        student_q = student_q.filter(Student.stage == stage)
    if classroom_id:
        student_q = student_q.filter(Student.classroom_id == classroom_id)
    students = student_q.order_by(Student.id.asc()).all()
    student_ids = [s.id for s in students]

    if not student_ids:
        return TeacherDashboardOut(
            tenant_name=tenant.name,
            tenant_type=tenant.tenant_type,
            subject=subject,
            stage=stage,
            classroom_id=classroom_id,
            total_students=0,
            total_submissions=0,
            pending_review_submissions=0,
            avg_mastery=0.0,
            class_weak_points=[],
            error_type_distribution={},
            student_rows=[],
        )

    # Ensure snapshots are up-to-date for students with submissions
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
            ExamSubmission.tenant_id == tenant.id,
            ExamSubmission.student_id.in_(student_ids),
            Exam.subject == subject,
        )
        .order_by(Exam.exam_date.desc(), ExamSubmission.created_at.desc())
        .all()
    )

    if get_settings().APP_ENV != "development":
        submissions = [
            sub for sub in submissions
            if (sub.parser_provider or "").strip()
            and not sub.parser_provider.strip().lower().startswith(("demo", "seed-demo"))
        ]

    excluded_qids, meta_by_qid = collect_question_assessments(db, submissions)

    subs_by_student: dict[int, list[ExamSubmission]] = defaultdict(list)
    pending_total = 0
    for sub in submissions:
        subs_by_student[sub.student_id].append(sub)
        if sub.status == "review_needed":
            pending_total += 1

    snapshots = [
        snap
        for st in students
        for snap in _calculate_snapshots(
            st,
            subject,
            [sub for sub in subs_by_student[st.id] if _is_countable_submission(sub)],
            {},
            excluded_qids=excluded_qids,
        )
    ]

    snaps_by_student: dict[int, list[StudentMasterySnapshot]] = defaultdict(list)
    node_agg: dict[int, dict] = defaultdict(
        lambda: {
            "node": None,
            "mastery_sum": 0.0,
            "student_count": 0,
            "affected_count": 0,
            "attempts": 0,
            "errors": Counter(),
        }
    )
    cohort_errors: Counter = Counter()

    for snap in snapshots:
        snaps_by_student[snap.student_id].append(snap)
        if snap.knowledge_node:
            agg = node_agg[snap.knowledge_node_id]
            agg["node"] = snap.knowledge_node
            agg["mastery_sum"] += snap.mastery_score
            agg["student_count"] += 1
            if snap.mastery_score < 75.0:
                agg["affected_count"] += 1
            agg["attempts"] += snap.attempt_count
            for k, v in (snap.error_type_counts or {}).items():
                agg["errors"][k] += v
                cohort_errors[k] += v

    class_weak_points: list[ClassroomWeakPointItem] = []
    for nid, agg in node_agg.items():
        if not agg["node"] or agg["student_count"] == 0:
            continue
        avg_m = round(agg["mastery_sum"] / agg["student_count"], 1)
        top_err = agg["errors"].most_common(1)[0][0] if agg["errors"] else None
        class_weak_points.append(
            ClassroomWeakPointItem(
                knowledge_node_id=nid,
                module=agg["node"].module,
                name=agg["node"].name,
                avg_mastery=avg_m,
                affected_student_count=agg["affected_count"],
                total_attempts=agg["attempts"],
                top_error_type=top_err,
            )
        )
    class_weak_points.sort(key=lambda x: (-x.affected_student_count, x.avg_mastery))

    student_rows: list[StudentOverviewRow] = []
    student_masteries: list[float] = []
    for st in students:
        st_subs = subs_by_student.get(st.id, [])
        st_snaps = snaps_by_student.get(st.id, [])
        latest_rate = None
        latest = next((s for s in st_subs if _is_countable_submission(s)), None)
        if latest:
            valid_qs = [q for q in (latest.questions or []) if q.id not in excluded_qids]
            if len(valid_qs) < len(latest.questions or []):
                eff_max = sum(float(q.max_score or 0.0) for q in valid_qs)
                eff_obt = sum(float(q.obtained_score or 0.0) for q in valid_qs)
                if eff_max > 0:
                    latest_rate = round(100.0 * eff_obt / eff_max, 1)
            elif latest.total_max > 0:
                latest_rate = round(100.0 * latest.total_obtained / latest.total_max, 1)
        suspect_cnt = sum(
            1
            for s in st_subs
            for q in (s.questions or [])
            if (meta_by_qid.get(q.id) or {}).get("assessment") == "suspect"
        )
        overall_m = None
        top_weak = None
        if st_snaps:
            overall_m = round(sum(s.mastery_score for s in st_snaps) / len(st_snaps), 1)
            student_masteries.append(overall_m)
            worst = min(st_snaps, key=lambda s: s.mastery_score)
            if worst.knowledge_node and worst.mastery_score < 80.0:
                top_weak = f"{worst.knowledge_node.name} ({worst.mastery_score:.0f}%)"
        pending_cnt = sum(1 for s in st_subs if s.status == "review_needed")
        student_rows.append(
            StudentOverviewRow(
                student_id=st.id,
                student_name=st.name,
                grade_label=st.grade_label,
                classroom_name=st.classroom.name if st.classroom else None,
                submission_count=len(st_subs),
                latest_score_rate=latest_rate,
                overall_mastery=overall_m,
                top_weak_point=top_weak,
                pending_review_count=pending_cnt,
                suspect_question_count=suspect_cnt,
            )
        )

    avg_mastery = round(sum(student_masteries) / len(student_masteries), 1) if student_masteries else 0.0

    return TeacherDashboardOut(
        tenant_name=tenant.name,
        tenant_type=tenant.tenant_type,
        subject=subject,
        stage=stage,
        classroom_id=classroom_id,
        total_students=len(students),
        total_submissions=len(submissions),
        pending_review_submissions=pending_total,
        avg_mastery=avg_mastery,
        class_weak_points=class_weak_points[:10],
        error_type_distribution=dict(cohort_errors),
        student_rows=student_rows,
        matrix={
            sid: {s.knowledge_node_id: s.mastery_score for s in rows}
            for sid, rows in snaps_by_student.items()
        },
    )
