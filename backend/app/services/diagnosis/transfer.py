"""M3 (D1): Transfer, consolidation, hint-assisted, appeal-safe, and delayed-retest evidence model.

Rules:
- Only confirmed, non-demo submissions with no unresolved appeals count as valid mastery/transfer evidence.
- Legacy QuestionRecords with ``family_id is None`` count toward attempt volume, NEVER falsely claimed as cross-family transfer.
- Assisted answers (``hint_used=True``) count as practice volume, NOT independent transfer evidence.
- Two or more distinct non-null ``family_id``s solved independently (``is_correct and not hint_used``) qualify for
  ``transfer_verified=True`` (transition from ``focus`` -> ``observe``), coordinated with FSRS delayed retest dates.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import Exam, ExamSubmission, QuestionKnowledgeLink, QuestionRecord, Student
from app.models.learning import Review
from app.services.diagnosis.mastery import confirmed_submission_clause
from app.services.grading_evidence import collect_question_assessments


def evaluate_transfer_evidence(
    db: Session,
    student: Student,
    subject: str,
    submissions: list[ExamSubmission] | None = None,
    *,
    today: date | None = None,
    excluded_qids: set[int] | None = None,
) -> dict[int, dict[str, Any]]:
    """Compute per-knowledge-node evidence distinguishing consolidation, transfer, hints, and retest due."""
    ref_day = today or date.today()
    if submissions is None:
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
                Exam.tenant_id == student.tenant_id,
                Exam.subject == subject,
                Exam.stage == student.stage,
                confirmed_submission_clause(),
            )
            .order_by(Exam.exam_date.asc(), ExamSubmission.created_at.asc())
            .all()
        )
    if excluded_qids is None:
        excluded_qids, _ = collect_question_assessments(db, submissions)

    q_ids = [q.id for sub in submissions for q in sub.questions if q.id]
    reviews_by_qid: dict[int, Review] = {}
    if q_ids:
        for rev in db.query(Review).filter(Review.question_id.in_(q_ids)).all():
            reviews_by_qid[rev.question_id] = rev

    buckets: dict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "confirmed_attempts": 0,
            "independent_correct_count": 0,
            "assisted_correct_count": 0,
            "wrong_count": 0,
            "pending_appeal_count": 0,
            "independent_family_counts": Counter(),
            "wrong_family_ids": set(),
            "recent_attempts": [],  # (is_correct, hint_used, family_id, is_variant, exam_date)
            "error_counts": Counter(),
            "last_evidence_date": None,
            "due_dates": [],
            "retest_due": False,
        }
    )

    for sub in submissions:
        is_variant = sub.exam.source_mode in ("single", "class", "personal", "tiers")
        ex_date = sub.exam.exam_date
        for q in sub.questions:
            if q.max_score <= 0:
                continue
            has_open_appeal = any(not a.resolved for a in (q.appeals or []))
            if not has_open_appeal and q.id in excluded_qids:
                continue
            hint_used = bool(getattr(q, "hint_used", False))
            fid = (getattr(q, "family_id", None) or "").strip() or None
            rev = reviews_by_qid.get(q.id)

            for lnk in q.knowledge_links:
                nd = lnk.knowledge_node
                if not nd or nd.subject != subject or nd.stage != student.stage:
                    continue
                b = buckets[nd.id]
                if has_open_appeal:
                    b["pending_appeal_count"] += 1
                    continue
                b["confirmed_attempts"] += 1
                if b["last_evidence_date"] is None or (ex_date and ex_date > b["last_evidence_date"]):
                    b["last_evidence_date"] = ex_date
                b["recent_attempts"].append((bool(q.is_correct), hint_used, fid, is_variant, ex_date))

                if q.is_correct:
                    if hint_used:
                        b["assisted_correct_count"] += 1
                    else:
                        b["independent_correct_count"] += 1
                        if fid:
                            b["independent_family_counts"][fid] += 1
                else:
                    b["wrong_count"] += 1
                    if fid:
                        b["wrong_family_ids"].add(fid)
                    if q.error_type and q.error_type != "待阅卷":
                        b["error_counts"][q.error_type] += 1

                if rev and rev.due is not None:
                    b["due_dates"].append(rev.due)
                    if rev.due <= ref_day:
                        b["retest_due"] = True

    out: dict[int, dict[str, Any]] = {}
    for nid, b in buckets.items():
        fam_counts: Counter = b["independent_family_counts"]
        distinct_fams = sorted(fam_counts.keys())
        distinct_count = len(distinct_fams)
        same_family_repeat = distinct_count == 1 and max(fam_counts.values()) >= 2
        transfer_verified = distinct_count >= 2

        recent = b["recent_attempts"]
        last_indep_ok = bool(recent and recent[-1][0] and not recent[-1][1])
        has_any_family_id = any(r[2] is not None for r in recent if r[3])

        # True trailing consecutive independent-correct streak (resets to 0 on any wrong or hint_used!)
        trailing_indep_streak = 0
        for ok_r, hint_r, _fid_r, _isv_r, _dt_r in reversed(recent):
            if ok_r and not hint_r:
                trailing_indep_streak += 1
            else:
                break

        trailing_same_family_streak = 0
        if recent and recent[-1][0] and not recent[-1][1] and recent[-1][2]:
            last_fid = recent[-1][2]
            for ok_r, hint_r, fid_r, _isv_r, _dt_r in reversed(recent):
                if ok_r and not hint_r and fid_r == last_fid:
                    trailing_same_family_streak += 1
                else:
                    break

        # Check legacy fallback ONLY when variant records have no family_id (never override family-aware check)
        legacy_variant_streak = False
        if not has_any_family_id:
            vseq = [r[0] and not r[1] for r in recent if r[3]]
            legacy_variant_streak = len(vseq) >= 2 and vseq[-2:] == [True, True] and last_indep_ok

        # Compute next_due FIRST so delayed 3-day retest due dates actually trigger retest_due!
        next_due: date | None = min(b["due_dates"]) if b["due_dates"] else None
        if next_due is None and transfer_verified and b["last_evidence_date"]:
            next_due = b["last_evidence_date"] + timedelta(days=3)
        retest_due = bool(b["retest_due"] or (next_due is not None and next_due <= ref_day))

        # Evidence status
        if retest_due:
            status = "retest_due"
        elif transfer_verified and last_indep_ok:
            status = "observe"
        else:
            status = "focus"

        # Recommended practice purpose
        top_err = b["error_counts"].most_common(1)[0][0] if b["error_counts"] else None
        if status == "retest_due":
            rec_purpose = "error_retest"
        elif same_family_repeat or (distinct_count == 1 and last_indep_ok):
            rec_purpose = "transfer"
        elif top_err and b["wrong_count"] >= 2:
            rec_purpose = "error_retest"
        elif distinct_count == 1:
            rec_purpose = "transfer"
        else:
            rec_purpose = "consolidation"

        # Transparent, evidence-backed Chinese explanation (never fabricated)
        if status == "retest_due":
            reason = f"延迟复测已到期（共 {b['confirmed_attempts']} 次已确认作答" + (
                f"，高频错因：{top_err}）" if top_err else "，错因待确认）"
            )
        elif transfer_verified and last_indep_ok:
            reason = f"已在 {distinct_count} 种不同问法下独立答对，可转入观察并在 {next_due.isoformat() if next_due else '3 天后'} 延迟复测"
        elif same_family_repeat:
            if trailing_same_family_streak >= 2:
                reason = f"同一问法近期已连对 {trailing_same_family_streak} 次，尚未完成跨问法迁移检验，建议切换新问法"
            else:
                reason = f"同一问法累计独立答对 {max(fam_counts.values())} 次（当前连对 {trailing_indep_streak} 次），尚未完成跨问法迁移检验，建议切换新问法"
        elif b["assisted_correct_count"] > 0 and b["independent_correct_count"] == 0:
            reason = f"近期 {b['assisted_correct_count']} 次正确作答使用了提示，尚缺独立作答证据，建议不看提示重测"
        elif b["wrong_count"] > 0:
            if top_err:
                reason = f"已确认作答 {b['confirmed_attempts']} 次中失分 {b['wrong_count']} 次，高频错因：{top_err}"
            else:
                reason = f"已确认作答 {b['confirmed_attempts']} 次中失分 {b['wrong_count']} 次，原因待确认"
        else:
            reason = f"已确认作答 {b['confirmed_attempts']} 次，待继续补充不同问法证据"

        out[nid] = {
            "confirmed_attempts": b["confirmed_attempts"],
            "independent_correct_count": b["independent_correct_count"],
            "assisted_correct_count": b["assisted_correct_count"],
            "wrong_count": b["wrong_count"],
            "pending_appeal_count": b["pending_appeal_count"],
            "distinct_families_correct": distinct_count,
            "same_family_repeat_correct": same_family_repeat,
            "consecutive_independent_streak": trailing_indep_streak,
            "trailing_same_family_streak": trailing_same_family_streak,
            "transfer_verified": transfer_verified,
            "has_family_evidence": has_any_family_id,
            "legacy_variant_streak": legacy_variant_streak,
            "last_independent_correct": last_indep_ok,
            "retest_due": retest_due,
            "next_retest_date": next_due.isoformat() if next_due else None,
            "last_evidence_date": b["last_evidence_date"].isoformat() if b["last_evidence_date"] else None,
            "evidence_status": status,
            "recommended_purpose": rec_purpose,
            "reason_text": reason,
            "solved_family_ids": distinct_fams,
            "wrong_family_ids": sorted(b["wrong_family_ids"]),
        }
    return out


def is_observing(evidence: dict) -> bool:
    """A due retest takes priority over a past success, including for legacy records."""
    if evidence.get("retest_due") or evidence.get("pending_appeal_count"):
        return False
    if evidence.get("has_family_evidence"):
        return bool(evidence.get("transfer_verified") and evidence.get("last_independent_correct"))
    return bool(evidence.get("legacy_variant_streak"))
