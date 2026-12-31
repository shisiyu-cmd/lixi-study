"""Build the same evidence-based daily plan for all three portals."""

from collections import defaultdict
from datetime import date, timedelta
from sqlalchemy.orm import selectinload, joinedload

from app.models.entities import (
    Exam,
    ExamSubmission,
    QuestionKnowledgeLink,
    QuestionRecord,
    KnowledgeEdge,
    KnowledgeNode,
)
from app.models.learning import Review
from app.services.diagnosis.mastery import _calculate_snapshots, _countable_submission_clause
from app.services.grading_evidence import collect_question_assessments
from app.services.variants import BANK


def daily(db, student, subject):
    nodes = {n.id: n for n in db.query(KnowledgeNode).filter_by(subject=subject, stage=student.stage)}
    attempts = defaultdict(list)
    evidence = defaultdict(list)
    variants = defaultdict(list)
    records = (
        db.query(ExamSubmission)
        .join(Exam)
        .options(
            joinedload(ExamSubmission.exam),
            selectinload(ExamSubmission.questions)
            .selectinload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
            selectinload(ExamSubmission.questions).selectinload(QuestionRecord.appeals),
            selectinload(ExamSubmission.questions).joinedload(QuestionRecord.evidence),
        )
        .filter(
            ExamSubmission.student_id == student.id,
            ExamSubmission.tenant_id == student.tenant_id,
            Exam.tenant_id == student.tenant_id,
            Exam.subject == subject,
            Exam.stage == student.stage,
            _countable_submission_clause(),
        )
        .order_by(Exam.exam_date, ExamSubmission.id)
        .all()
    )
    excluded_qids, meta_by_qid = collect_question_assessments(db, records)
    live_snaps = _calculate_snapshots(student, subject, records, {}, excluded_qids=excluded_qids)
    mastery = {
        row.knowledge_node_id: row.mastery_score
        for row in live_snaps
        if row.knowledge_node_id in nodes
    }
    for sub in records:
        for q in sub.questions:
            if q.id in excluded_qids:
                continue
            q_meta = meta_by_qid.get(q.id) or {}
            safe_tip = (
                q_meta.get("effective_feedback")
                if q_meta.get("answer_state") == "withheld"
                else (q_meta.get("effective_feedback") or q.ai_analysis)
            )
            for link in q.knowledge_links:
                k = link.knowledge_node_id
                if k not in nodes:
                    continue
                attempts[k].append(q.is_correct)
                if (
                    sub.exam.source_mode in ("single", "class", "personal", "tiers")
                    and sub.status == "confirmed"
                ):
                    variants[k].append(q.is_correct)
                elif not q.is_correct:
                    variants[k].clear()
                if not q.is_correct:
                    steps = [s["name"] for s in q.evidence.hits if s["status"] != "hit"] if q.evidence else []
                    evidence[k].append(
                        dict(
                            qid=q.id,
                            exam=sub.exam.title,
                            number=q.question_no,
                            lost=round(q.max_score - q.obtained_score, 2),
                            error=q.error_type,
                            missed=steps,
                            tip=safe_tip,
                            submission=sub.id,
                        )
                    )
    passed = {k for k, r in variants.items() if r[-2:] == [True, True] and attempts[k][-1]}

    def state(k):
        r = attempts[k]
        if k in passed:
            return "已攻克" if mastery.get(k, 0) >= 75 else "近期连对，待巩固"
        if len(r) >= 3 and r[-3:].count(False) == 3:
            return "反复失分"
        if len(r) >= 3 and sum(a != b for a, b in zip(r[-5:], r[-5:][1:])) >= 2:
            return "波动较大"
        if evidence[k] and not r[-1]:
            return "最近失分"
        return "待巩固" if r else "未检测"

    def info(k):
        n = nodes[k]
        card = BANK.get(n.code)
        return dict(
            id=k,
            name=n.name,
            code=n.code,
            chapter=n.chapter,
            book=card[0] if card else None,
            rule=card[1] if card else None,
            mastery=mastery.get(k),
            state=state(k),
            evidence=evidence[k][-1:] or [],
        )

    weak = sorted(
        [
            k
            for k in attempts
            if evidence[k] and k not in passed and (mastery.get(k, 0) < 80 or not attempts[k][-1])
        ],
        key=lambda k: (
            mastery.get(k, 0) - min(len(evidence[k]), 3) * 5,
            -sum(i["lost"] for i in evidence[k]),
            k,
        ),
    )
    prereqs = defaultdict(list)
    for e in db.query(KnowledgeEdge).filter_by(relation_type="prerequisite"):
        if e.source_node_id in nodes and e.target_node_id in nodes:
            prereqs[e.target_node_id].append(e.source_node_id)
    route = []
    if weak:
        target = weak[0]
        direct = set(prereqs[target])
        earlier = {k for j in direct for k in prereqs[j]} - direct - {target}
        roots = [k for k in direct | earlier if k not in passed and mastery.get(k, 100) < 75]
        if roots:
            route.append(min(roots, key=lambda k: (k not in earlier, mastery[k], k)))
        elif direct:
            unknown = sorted(k for k in direct if k not in mastery and nodes[k].code in BANK)
            if unknown:
                route.append(unknown[0])
        route.append(target)
    wrong = {i["qid"] for items in evidence.values() for i in items}
    queue = {
        r.question_id: r.due
        for r in db.query(Review)
        .join(QuestionRecord)
        .join(ExamSubmission)
        .filter(ExamSubmission.student_id == student.id)
    }
    due = sum(
        1
        for sub in records
        for q in sub.questions
        if q.id in wrong
        and (queue.get(q.id, sub.exam.exam_date + timedelta(days=1)) or date.max) <= date.today()
    )
    return dict(
        route=[info(k) for k in route],
        weak=[info(k) for k in weak[:6]],
        passed=[info(k) for k in sorted(passed)],
        due=due,
    )
