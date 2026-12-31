"""Read-only and batch historical grading evidence assessment, isolation, and role-safe feedback helpers.

Key invariants:
- Never mutates ``ExamSubmission.questions`` (which uses ``delete-orphan`` cascade).
- Never guesses when matching persisted ``Paper.items``; requires unique ``slot_id`` or strict order+type+stem agreement.
- Never overwrites explicit teacher review overrides; preserves audit trail while flagging inconsistent analysis/hits.
- Distinguishes ``assessment`` (normal / suspect / resolved) from ``answer_state`` (usable / withheld / corrected).
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import ExamSubmission, QuestionRecord
from app.models.learning import Event, Paper
from app.services.grading import evaluate_score, split_multi_answer
from app.services.paper_scoring import (
    find_corrupt_auto_item_reason,
    find_legacy_defect_reason,
)

GRADING_RULE_VERSION = "2026-12-30-v1"

_ONLINE_AUTO_PROVIDERS = frozenset({"local", "rubric", "OMR"})

_RISK_TEXT_RE = re.compile(
    r"(?:[%％]|倍|向右|向左|向上|向下|上方|下方|偏[上下左右]|光电门|平行板电容器|\|\||->|→|⟶|===|=|\b10\^)"
)
_STALE_DIAG_RE = re.compile(r"(?:【自动判分诊断】|【教师复核结果】|漏选|少选得|答对\s*\d+\s*/\s*\d+\s*空)")
_DIAG_PREFIX_RE = re.compile(r"^(?:【自动判分诊断】|【教师复核结果】)[^　\n]*(?:[　\n]+)?")
_AUTO_HIT_EV_PREFIXES = (
    "作答：",
    "参考答案 ",
    "标准答案 ",
    "答案不符",
    "数值结果与标准答案不符",
    "未作答",
    "单位「",
    "单位换算疏漏",
    "单位换算有误",
    "单位不匹配",
    "书写格式或守恒条件不符",
    "少选得",
    "少选不得分",
    "错选",
    "有错选",
)


def is_auto_generated_hit_evidence(step: dict | None, text: str | None) -> bool:
    """Distinguish auto-generated per-blank diagnostic text from explicit teacher comments."""
    raw = str(text or "").strip()
    if not raw:
        return True
    if isinstance(step, dict):
        src = step.get("evidence_source")
        if src == "teacher":
            return False
        if src == "auto":
            return True
    if raw == "未作答":
        return True
    return raw.startswith(_AUTO_HIT_EV_PREFIXES) and not (raw.startswith("未作答") and len(raw) > 3 and raw[3] not in ("/", "（", "(", "：", "；"))


def compose_multi_blank_review_summary(
    hits: list[dict[str, Any]],
    *,
    reference_tail: str | None = None,
    is_corrupt_key: bool = False,
) -> str:
    """Rebuild an authoritative student/teacher summary from the final per-blank/step rubric hits."""
    clean_ref = "" if is_corrupt_key else strip_auto_diag_prefix(reference_tail)
    valid = [h for h in hits if isinstance(h, dict)]
    if not valid:
        return clean_ref
    total = len(valid)
    hit_cnt = sum(1 for h in valid if h.get("status") == "hit")
    miss_labels = [
        str(h.get("name") or f"第 {i} 空").strip()
        for i, h in enumerate(valid, 1)
        if h.get("status") == "miss"
    ]
    partial_labels = [
        str(h.get("name") or f"第 {i} 空").strip()
        for i, h in enumerate(valid, 1)
        if h.get("status") == "partial"
    ]
    if hit_cnt == total and not miss_labels and not partial_labels:
        return clean_ref or "教师已核对并更正为满分。"
    details: list[str] = []
    if miss_labels:
        details.append("未得分：" + "、".join(miss_labels))
    if partial_labels:
        details.append("部分得分：" + "、".join(partial_labels))
    prefix = f"【教师复核结果】答对 {hit_cnt}/{total} 空" + (f"（{'；'.join(details)}）" if details else "")
    return f"{prefix}　{clean_ref}" if clean_ref else prefix


def has_pending_rubric_marks(q: QuestionRecord) -> bool:
    return bool(
        q.evidence
        and any(
            isinstance(h, dict) and h.get("status") == "pending"
            for h in (q.evidence.hits or [])
        )
    )


def has_open_appeal(q: QuestionRecord) -> bool:
    return any(not a.resolved for a in (q.appeals or []))


def _norm_ws(text: object) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _type_compatible(qr: QuestionRecord, item: dict) -> bool:
    qt = (qr.question_type or "").strip().lower()
    is_manual = item.get("kind") == "manual"
    has_choices = bool(item.get("choices"))
    if qt == "choice":
        return has_choices and not is_manual
    if qt == "calculation":
        return is_manual or bool(item.get("sub_questions"))
    if qt == "fill":
        return not has_choices and not is_manual
    return True


def _stem_compatible(qr: QuestionRecord, item: dict) -> bool:
    q_stem = _norm_ws(qr.stem_latex)
    i_stem = _norm_ws(item.get("stem"))
    if not i_stem or not q_stem:
        return True
    prefix = i_stem[: min(24, len(i_stem))]
    if prefix and prefix in q_stem:
        return True
    q_prefix = q_stem[: min(24, len(q_stem))]
    return bool(q_prefix and q_prefix in i_stem)


def match_paper_item_for_question(
    paper: Paper | None,
    qr: QuestionRecord,
    sub: ExamSubmission | None = None,
) -> tuple[dict | None, str]:
    """Strictly match a QuestionRecord to its exact dispatched Paper item without guessing."""
    if paper is None:
        return None, "no_paper"
    if paper.submission_id != qr.submission_id:
        return None, "submission_mismatch"
    sub_obj = sub or getattr(qr, "submission", None)
    if sub_obj is not None:
        if paper.student_id != sub_obj.student_id or paper.exam_id != sub_obj.exam_id:
            return None, "scope_mismatch"
        p_exam = getattr(paper, "exam", None)
        s_exam = getattr(sub_obj, "exam", None)
        if p_exam is not None and s_exam is not None:
            if (
                p_exam.tenant_id != s_exam.tenant_id
                or p_exam.subject != s_exam.subject
                or p_exam.stage != s_exam.stage
            ):
                return None, "exam_mismatch"

    items = list(paper.items or [])
    if not items:
        return None, "empty_paper"

    # 1) Unique slot_id binding (authoritative)
    slot_id = (getattr(qr, "slot_id", None) or "").strip()
    if slot_id:
        matches = [
            it for it in items if isinstance(it, dict) and str(it.get("slot_id") or "").strip() == slot_id
        ]
        if len(matches) == 1:
            return matches[0], "slot_id"
        if len(matches) > 1:
            return None, "duplicate_slot_id"
        # Fall through ONLY when legacy paper items have no slot_id stamped at all
        if any(isinstance(it, dict) and str(it.get("slot_id") or "").strip() for it in items):
            return None, "slot_id_missing"

    # 2) Strict order + type + stem agreement fallback for legacy pre-slot_id rows
    idx = int(getattr(qr, "order_index", 0) or 0) - 1
    if not (0 <= idx < len(items)):
        return None, "order_out_of_bounds"
    cand = items[idx]
    if not isinstance(cand, dict):
        return None, "order_mismatch"
    if not _type_compatible(qr, cand) or not _stem_compatible(qr, cand):
        return None, "order_mismatch"
    return cand, "order_stem"


def _looks_like_risk_online_question(qr: QuestionRecord) -> bool:
    if qr.error_type == "待阅卷":
        return True
    blob = f"{qr.stem_latex or ''} {qr.student_answer_summary or ''}"
    return bool(_RISK_TEXT_RE.search(blob))


def _hits_disagree_with_score(qr: QuestionRecord) -> bool:
    if not qr.evidence or not qr.evidence.hits:
        return False
    hits = [h for h in qr.evidence.hits if isinstance(h, dict)]
    if not hits:
        return False
    if any(h.get("status") == "pending" for h in hits):
        return True
    total = round(sum(float(h.get("score") or 0.0) for h in hits), 2)
    return abs(total - round(float(qr.obtained_score or 0.0), 2)) > 0.01


def _load_review_override_qids(db: Session, candidate_qids: set[int]) -> set[int]:
    """Lazily check Event(kind='review') for explicit teacher score overrides on candidate questions."""
    if not candidate_qids:
        return set()
    overrides: set[int] = set()
    rows = db.query(Event.data).filter(Event.kind == "review").all()
    for (data,) in rows:
        if not isinstance(data, dict):
            continue
        qid = data.get("question")
        if qid not in candidate_qids:
            continue
        before = data.get("before")
        after = data.get("after")
        try:
            if before is not None and after is not None and abs(float(before) - float(after)) > 1e-6:
                overrides.add(int(qid))
        except (TypeError, ValueError):
            continue
    return overrides


def assess_question_record(
    qr: QuestionRecord,
    paper_item: dict | None,
    *,
    sub: ExamSubmission,
    match_status: str = "no_paper",
    has_teacher_override: bool = False,
) -> dict[str, Any]:
    """Pure, read-only assessment of one QuestionRecord against current grading rules."""
    stored = deepcopy(qr.grading_meta) if isinstance(getattr(qr, "grading_meta", None), dict) else None
    stored_ver = str(stored.get("rule_version") or "") if stored else ""
    stored_assessment = str(stored.get("assessment") or "") if stored else ""

    corrupt_reason = find_corrupt_auto_item_reason(paper_item) if isinstance(paper_item, dict) else None
    is_corrupt_key = corrupt_reason is not None

    # 1) Honor explicit resolution under current rule version (never re-suspend on restart)
    if stored and stored_ver == GRADING_RULE_VERSION and stored_assessment == "resolved":
        out = dict(stored)
        if is_corrupt_key:
            out["answer_state"] = "withheld"
        out.setdefault("answer_state", "usable")
        return out

    # 2) Honor explicitly persisted suspect under current rule version
    if stored and stored_ver == GRADING_RULE_VERSION and stored_assessment == "suspect":
        out = dict(stored)
        if is_corrupt_key:
            out["answer_state"] = "withheld"
        out.setdefault("answer_state", "usable")
        return out

    # 3) Non-online sources (free photo / VLM / demo) do not run online paper auto-grading rules
    provider = (sub.parser_provider or "").strip()
    if provider not in _ONLINE_AUTO_PROVIDERS:
        return {
            "rule_version": GRADING_RULE_VERSION,
            "assessment": "normal",
            "reason_code": None,
            "reason_detail": None,
            "answer_state": "usable",
            "effective_feedback": stored.get("effective_feedback") if stored else None,
            "match_status": match_status,
        }

    # 4) Unmatched online question
    if paper_item is None:
        if match_status in ("duplicate_slot_id", "order_mismatch", "order_out_of_bounds", "slot_id_missing") and _looks_like_risk_online_question(qr):
            return {
                "rule_version": GRADING_RULE_VERSION,
                "assessment": "suspect",
                "reason_code": "unmatched_online_item",
                "reason_detail": "该在线题与原派发试卷快照无法唯一匹配，且命中判分风险特征，请教师核对原卷",
                "answer_state": "withheld",
                "effective_feedback": None,
                "original_score": round(float(qr.obtained_score or 0.0), 2),
                "match_status": match_status,
            }
        return {
            "rule_version": GRADING_RULE_VERSION,
            "assessment": "normal",
            "reason_code": None,
            "reason_detail": None,
            "answer_state": "usable",
            "effective_feedback": stored.get("effective_feedback") if stored else None,
            "match_status": match_status,
        }

    # 5) Manual subjective item (rubric-graded by teacher)
    if paper_item.get("kind") == "manual":
        return {
            "rule_version": GRADING_RULE_VERSION,
            "assessment": "normal",
            "reason_code": None,
            "reason_detail": None,
            "answer_state": "usable",
            "effective_feedback": stored.get("effective_feedback") if stored else None,
            "match_status": match_status,
        }

    # 6) Corrupt / legacy-defect auto item (e.g. legacy SP-10, legacy SP-01, missing/invalid key)
    if is_corrupt_key:
        legacy_defect = find_legacy_defect_reason(paper_item)
        rcode = "legacy_value_mismatch" if legacy_defect else "invalid_key"
        stale_hits = _hits_disagree_with_score(qr)
        stale_text = bool(_STALE_DIAG_RE.search(str(qr.ai_analysis or "")))
        if has_teacher_override and qr.teacher_verified and not stale_hits and not stale_text:
            return {
                "rule_version": GRADING_RULE_VERSION,
                "assessment": "resolved",
                "reason_code": rcode,
                "reason_detail": corrupt_reason,
                "answer_state": "withheld",
                "effective_feedback": stored.get("effective_feedback") if stored else None,
                "original_score": round(float(qr.obtained_score or 0.0), 2),
                "match_status": match_status,
            }
        return {
            "rule_version": GRADING_RULE_VERSION,
            "assessment": "suspect",
            "reason_code": rcode,
            "reason_detail": corrupt_reason,
            "answer_state": "withheld",
            "effective_feedback": None,
            "original_score": round(float(qr.obtained_score or 0.0), 2),
            "match_status": match_status,
        }

    # 7) Healthy paper item: pure read-only re-evaluation with current grading rules
    subject = sub.exam.subject if sub.exam else None
    res = evaluate_score(
        paper_item,
        qr.student_answer_summary or "",
        max_points=float(qr.max_score or 0.0),
        subject=subject,
    )
    re_score = round(float(res.get("score") or 0.0), 2)
    orig_score = round(float(qr.obtained_score or 0.0), 2)
    re_correct = bool(res.get("correct"))
    re_needs_review = bool(res.get("needs_review"))

    score_diff = abs(re_score - orig_score) > 0.01
    correct_diff = re_correct != bool(qr.is_correct)
    review_diff = re_needs_review and sub.status == "confirmed"
    blank_diff = False
    res_details = res.get("details") or []
    ev_hits = (qr.evidence.hits if qr.evidence else None) or []
    if res_details and ev_hits and len(res_details) == len(ev_hits):
        for d_row, h_row in zip(res_details, ev_hits):
            if not isinstance(h_row, dict):
                continue
            if abs(float(d_row.get("score") or 0.0) - float(h_row.get("score") or 0.0)) > 0.01:
                blank_diff = True
                break
            if str(d_row.get("status") or "") != str(h_row.get("status") or ""):
                blank_diff = True
                break

    if score_diff or correct_diff or review_diff or blank_diff:
        if has_teacher_override:
            if _hits_disagree_with_score(qr):
                return {
                    "rule_version": GRADING_RULE_VERSION,
                    "assessment": "suspect",
                    "reason_code": "hits_score_mismatch",
                    "reason_detail": "教师曾改判本题，但逐空得分明细与题分不一致，请复核对齐",
                    "answer_state": "usable",
                    "effective_feedback": None,
                    "original_score": orig_score,
                    "recomputed_score": re_score,
                    "recomputed_correct": re_correct,
                    "recomputed_needs_review": re_needs_review,
                    "match_status": match_status,
                }
            return {
                "rule_version": GRADING_RULE_VERSION,
                "assessment": "resolved",
                "reason_code": None,
                "reason_detail": None,
                "answer_state": "corrected",
                "effective_feedback": stored.get("effective_feedback") if stored else None,
                "original_score": orig_score,
                "recomputed_score": re_score,
                "recomputed_correct": re_correct,
                "recomputed_needs_review": re_needs_review,
                "match_status": match_status,
            }

        if re_needs_review:
            rcode = str(res.get("reason_code") or "ambiguous_answer")
            detail = f"新版规则判定本题存在歧义需人工复核：{res.get('error') or '请教师核对'}"
        elif re_score > orig_score:
            rcode = "regrade_false_negative"
            detail = f"新版判分规则重算得分更高（原判 {orig_score:g}/{qr.max_score:g} 分，重算 {re_score:g}/{qr.max_score:g} 分），原判可能误扣分"
        elif re_score < orig_score:
            rcode = "regrade_false_positive"
            detail = (
                f"新版判分规则重算得分更低（原判 {orig_score:g}/{qr.max_score:g} 分，重算 {re_score:g}/{qr.max_score:g} 分："
                f"{res.get('error') or '答案不符合当前判分标准'}）"
            )
        else:
            rcode = "regrade_mismatch"
            detail = "新版判分规则重算的逐空结果或对错标记与历史记录不一致，请教师复核"

        return {
            "rule_version": GRADING_RULE_VERSION,
            "assessment": "suspect",
            "reason_code": rcode,
            "reason_detail": detail,
            "answer_state": "usable",
            "effective_feedback": None,
            "original_score": orig_score,
            "recomputed_score": re_score,
            "recomputed_correct": re_correct,
            "recomputed_needs_review": re_needs_review,
            "match_status": match_status,
        }

    return {
        "rule_version": GRADING_RULE_VERSION,
        "assessment": "normal",
        "reason_code": None,
        "reason_detail": None,
        "answer_state": "usable",
        "effective_feedback": stored.get("effective_feedback") if stored else None,
        "recomputed_score": re_score,
        "match_status": match_status,
    }


def is_question_excluded_from_mastery(qr: QuestionRecord, meta: dict[str, Any] | None) -> bool:
    if meta and meta.get("assessment") == "suspect":
        return True
    if has_open_appeal(qr):
        return True
    if has_pending_rubric_marks(qr):
        return True
    if qr.error_type == "待阅卷" and not (meta and meta.get("assessment") == "resolved"):
        return True
    return False


def collect_question_evidence_bundle(
    db: Session,
    submissions: list[ExamSubmission],
    *,
    papers_by_sub_id: dict[int, Paper] | None = None,
) -> tuple[set[int], dict[int, dict[str, Any]], dict[int, dict | None]]:
    """Batch assess all questions across ``submissions`` without mutating ORM collections.

    Returns ``(excluded_qids, meta_by_qid, item_by_qid)``.
    """
    if not submissions:
        return set(), {}, {}

    sub_ids = [s.id for s in submissions if s.id is not None]
    if papers_by_sub_id is None:
        papers_by_sub_id = {}
        if sub_ids:
            for p in db.query(Paper).filter(Paper.submission_id.in_(sub_ids)).all():
                if p.submission_id is not None:
                    papers_by_sub_id[p.submission_id] = p

    excluded_qids: set[int] = set()
    meta_by_qid: dict[int, dict[str, Any]] = {}
    item_by_qid: dict[int, dict | None] = {}
    suspect_candidates: list[tuple[ExamSubmission, QuestionRecord, dict | None, str]] = []

    for sub in submissions:
        paper = papers_by_sub_id.get(sub.id)
        for qr in (sub.questions or []):
            item, m_status = match_paper_item_for_question(paper, qr, sub)
            item_by_qid[qr.id] = item
            meta = assess_question_record(qr, item, sub=sub, match_status=m_status, has_teacher_override=False)
            meta_by_qid[qr.id] = meta
            if meta.get("assessment") == "suspect" and not (
                isinstance(qr.grading_meta, dict)
                and qr.grading_meta.get("rule_version") == GRADING_RULE_VERSION
                and qr.grading_meta.get("assessment") == "suspect"
            ):
                suspect_candidates.append((sub, qr, item, m_status))

    # Lazily check teacher override events ONLY for newly detected suspect candidates (zero overhead on clean DBs)
    if suspect_candidates:
        cand_ids = {qr.id for _, qr, _, _ in suspect_candidates if qr.id is not None}
        override_ids = _load_review_override_qids(db, cand_ids)
        if override_ids:
            for sub, qr, item, m_status in suspect_candidates:
                if qr.id in override_ids:
                    meta_by_qid[qr.id] = assess_question_record(
                        qr, item, sub=sub, match_status=m_status, has_teacher_override=True
                    )

    for sub in submissions:
        for qr in (sub.questions or []):
            if is_question_excluded_from_mastery(qr, meta_by_qid.get(qr.id)):
                excluded_qids.add(qr.id)

    return excluded_qids, meta_by_qid, item_by_qid


def collect_question_assessments(
    db: Session,
    submissions: list[ExamSubmission],
    *,
    papers_by_sub_id: dict[int, Paper] | None = None,
) -> tuple[set[int], dict[int, dict[str, Any]]]:
    excluded_qids, meta_by_qid, _ = collect_question_evidence_bundle(
        db, submissions, papers_by_sub_id=papers_by_sub_id
    )
    return excluded_qids, meta_by_qid


def strip_auto_diag_prefix(text: str | None) -> str:
    return _DIAG_PREFIX_RE.sub("", str(text or "").strip()).strip()


def derive_question_feedback(
    sub: ExamSubmission,
    q: QuestionRecord,
    *,
    role: str = "teacher",
    meta: dict[str, Any] | None = None,
    paper_item: dict | None = None,
) -> dict[str, Any]:
    """Compute role-safe feedback_state, counts_for_mastery, answer_state, display_analysis, display_parts, and rubric."""
    is_family = role in ("student", "parent")
    open_appeal = has_open_appeal(q)
    pending_marks = has_pending_rubric_marks(q)
    meta_dict = meta if isinstance(meta, dict) else (q.grading_meta if isinstance(getattr(q, "grading_meta", None), dict) else {})
    assessment = str(meta_dict.get("assessment") or "normal")
    answer_state = str(meta_dict.get("answer_state") or "usable")
    is_suspect = assessment == "suspect"
    is_resolved = assessment == "resolved"

    # Determine feedback_state
    if is_suspect and answer_state == "withheld":
        feedback_state = "pending_key_review"
    elif open_appeal:
        feedback_state = "appealed"
    elif (
        is_suspect
        or sub.status in ("pending", "parsing", "pending_agent")
        or (sub.status == "review_needed" and not q.teacher_verified)
        or q.error_type == "待阅卷"
        or pending_marks
    ):
        feedback_state = "pending_review"
    elif is_resolved and (
        meta_dict.get("resolution_action") == "corrected" or answer_state in ("corrected", "withheld")
    ):
        feedback_state = "corrected"
    else:
        feedback_state = "confirmed"

    # Determine counts_for_mastery (strictly matches diagnosis exclusion rules)
    provider = (sub.parser_provider or "").strip().lower()
    sub_confirmed_like = sub.status == "confirmed"
    counts_for_mastery = bool(
        sub_confirmed_like
        and not is_suspect
        and not open_appeal
        and not pending_marks
        and not (q.error_type == "待阅卷" and not is_resolved)
        and (not provider.startswith(("demo", "seed-demo")))
    )

    raw_rubric = list(q.evidence.hits or []) if (q.evidence and q.evidence.hits) else []
    sub_questions = list(paper_item.get("sub_questions") or []) if isinstance(paper_item, dict) else []

    # Build clean per-blank display parts ONLY for real multi-blank / experiment items (never splitting |x| in single-blank)
    is_multi_blank = bool(sub_questions) or (
        isinstance(paper_item, dict) and paper_item.get("kind") in ("multi_blank", "experiment")
    )
    display_parts: list[dict[str, Any]] = []
    split_unreliable = False
    if is_multi_blank:
        raw_ans = str(q.student_answer_summary or "")
        expected_n = max(len(sub_questions), len(raw_rubric))
        if expected_n >= 2:
            parsed_slots = split_multi_answer(raw_ans, expected_n)
            if parsed_slots is None:
                # Never fabricate empty answers for blanks 2..N when raw text cannot be cleanly split
                split_unreliable = True
                ans_slots: list[str] = []
            else:
                ans_slots = parsed_slots
        else:
            ans_slots = raw_ans.split("||") if "||" in raw_ans else [raw_ans]
        part_count = max(len(sub_questions), len(raw_rubric), len(ans_slots)) if not split_unreliable else 0
        for idx in range(part_count):
            sq = sub_questions[idx] if idx < len(sub_questions) and isinstance(sub_questions[idx], dict) else {}
            hr = raw_rubric[idx] if idx < len(raw_rubric) and isinstance(raw_rubric[idx], dict) else {}
            label = str(sq.get("label") or f"第 {idx + 1} 空").strip()
            prompt = str(sq.get("prompt") or hr.get("prompt") or "").strip()
            ans_val = ans_slots[idx].strip() if idx < len(ans_slots) else ""
            part_status = str(hr.get("status") or ("pending" if feedback_state in ("pending_key_review", "pending_review") else ("hit" if q.is_correct else "miss")))
            part_score = hr.get("score")
            part_max = hr.get("points") if hr.get("points") is not None else sq.get("points")
            part_ev = str(hr.get("evidence") or "")
            if is_family and (feedback_state in ("pending_key_review", "pending_review") or answer_state == "withheld"):
                part_ev = ""
                if feedback_state in ("pending_key_review", "pending_review"):
                    part_status = "pending"
                    part_score = None
            display_parts.append(
                {
                    "index": idx + 1,
                    "label": label,
                    "prompt": prompt,
                    "student_answer": ans_val,
                    "status": part_status,
                    "score": part_score,
                    "max_score": part_max,
                    "evidence": part_ev,
                }
            )

    # Role-safe analysis, rubric, error_type, and grading_meta
    effective_fb = (meta_dict.get("effective_feedback") or "").strip() or None
    out_error_type = q.error_type
    out_ai_analysis = q.ai_analysis
    out_display_analysis = effective_fb or q.ai_analysis
    if split_unreliable and not is_family and not out_display_analysis:
        out_display_analysis = "多空作答未能按空自动拆分，已保留原始作答供人工核对。"
    out_rubric = [dict(h) for h in raw_rubric if isinstance(h, dict)]
    # For teacher view on pending_key_review multi-blank questions with no stored hits yet, hydrate pending blanks
    # so the teacher sees explicit unselected blanks ("待核") instead of a misleading 0-score summary.
    if (
        not is_family
        and not out_rubric
        and sub_questions
        and feedback_state in ("pending_key_review", "pending_review")
        and abs(sum(float(sq.get("points") or 0) for sq in sub_questions if isinstance(sq, dict)) - float(q.max_score)) <= 0.01
    ):
        out_rubric = [
            {
                "name": str(sq.get("label") or f"第 {idx_s} 空").strip(),
                "prompt": str(sq.get("prompt") or "").strip(),
                "points": sq.get("points", 0),
                "status": "pending",
                "score": 0.0,
                "evidence": "",
            }
            for idx_s, sq in enumerate(sub_questions, 1)
            if isinstance(sq, dict)
        ]

    # Upgrade truncated legacy hit names cleanly using paper_item sub_questions when available
    if sub_questions and len(out_rubric) == len(sub_questions):
        for idx, (hr, sq) in enumerate(zip(out_rubric, sub_questions), 1):
            if not hr.get("prompt") and sq.get("prompt"):
                hr["prompt"] = str(sq.get("prompt") or "").strip()
            nm = str(hr.get("name") or "")
            if "$" in nm and nm.count("$") % 2 == 1:
                hr["name"] = str(sq.get("label") or f"第 {idx} 空").strip()
    else:
        for idx, hr in enumerate(out_rubric, 1):
            nm = str(hr.get("name") or "")
            if "$" in nm and nm.count("$") % 2 == 1:
                hr["name"] = f"第 {idx} 空"

    if is_family:
        if feedback_state == "pending_key_review":
            out_display_analysis = "这道题的参考答案正在核对，你的作答已保存。"
            out_ai_analysis = None
            out_rubric = []
            out_error_type = "待阅卷" if q.error_type == "待阅卷" else None
        elif feedback_state == "pending_review":
            out_display_analysis = "这道题正在等待老师复核，暂不计入错题与掌握度。"
            out_ai_analysis = None
            out_error_type = "待阅卷" if q.error_type == "待阅卷" else None
            if answer_state == "withheld":
                out_rubric = []
            else:
                # Preserve non-leaking step/blank statuses (e.g., pending blank 1 + hit blank 2) without exposing keys
                out_rubric = [
                    {
                        "name": str(hr.get("name") or f"第 {idx} 空"),
                        "prompt": str(hr.get("prompt") or ""),
                        "points": hr.get("points", 0),
                        "status": hr.get("status", "pending"),
                        "score": hr.get("score", 0),
                        "evidence": "" if hr.get("status") == "pending" else str(hr.get("evidence") or ""),
                    }
                    for idx, hr in enumerate(out_rubric, 1)
                ]
        elif feedback_state == "appealed":
            out_display_analysis = "你的复核申诉已提交，等待老师核对处理。"
            if answer_state == "withheld":
                out_ai_analysis = None
                out_rubric = []
        else:
            if answer_state == "withheld":
                safe_fb = effective_fb or f"教师已核对并确认本题得分（{q.obtained_score:g}/{q.max_score:g} 分）。"
                out_display_analysis = safe_fb
                out_ai_analysis = safe_fb
                out_rubric = [
                    {
                        "name": str(hr.get("name") or f"第 {idx} 空"),
                        "prompt": str(hr.get("prompt") or ""),
                        "points": hr.get("points", 0),
                        "status": hr.get("status", "hit" if q.is_correct else "miss"),
                        "score": hr.get("score", 0),
                        "evidence": "",
                    }
                    for idx, hr in enumerate(out_rubric, 1)
                ]
            else:
                out_display_analysis = effective_fb or q.ai_analysis
                out_ai_analysis = out_display_analysis
        out_grading_meta = None
    else:
        # Teacher / shared teacher view receives structured diagnostic metadata (never secrets/paths)
        out_grading_meta = {
            k: v
            for k, v in meta_dict.items()
            if k
            in (
                "rule_version",
                "assessment",
                "reason_code",
                "reason_detail",
                "answer_state",
                "effective_feedback",
                "original_score",
                "recomputed_score",
                "recomputed_correct",
                "recomputed_needs_review",
                "original_analysis",
                "resolution_action",
                "resolution_reason",
                "resolved_by",
                "resolved_at",
                "audit_batch_id",
            )
        } or None

    return {
        "feedback_state": feedback_state,
        "counts_for_mastery": counts_for_mastery,
        "answer_state": answer_state,
        "display_analysis": out_display_analysis,
        "display_parts": display_parts,
        "ai_analysis": out_ai_analysis,
        "rubric": out_rubric,
        "error_type": out_error_type,
        "grading_meta": out_grading_meta,
    }
