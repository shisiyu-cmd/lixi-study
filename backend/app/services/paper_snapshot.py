"""M4 (E1 + E2): Frozen content manifest versions, stable slot/family stamping,
print/OMR coordinate manifests, and same-question (non-merging) class analytics."""

from __future__ import annotations

import hashlib
import json
import re
import statistics
from collections import Counter, defaultdict
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models.entities import Exam, ExamSubmission, QuestionRecord
from app.models.learning import Paper, PaperDraft
from app.services import omr
from app.services.question_catalog import family_id_of

_SLOT_ID_NUM_RE = re.compile(r"^s(\d+)$")


def ensure_item_identities(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ensure every paper item carries strictly unique ``slot_id`` and ``family_id`` without rewriting historical stems."""
    max_num = 0
    for raw in items or []:
        sid = str(raw.get("slot_id") or "").strip()
        m = _SLOT_ID_NUM_RE.fullmatch(sid)
        if m:
            max_num = max(max_num, int(m.group(1)))

    used: set[str] = set()
    out: list[dict[str, Any]] = []
    for raw in items or []:
        it = dict(raw)
        sid = str(it.get("slot_id") or "").strip()
        if not sid or sid in used:
            max_num += 1
            sid = f"s{max_num}"
        it["slot_id"] = sid
        used.add(sid)
        if not it.get("family_id"):
            it["family_id"] = family_id_of(it)
        out.append(it)
    return out


def items_need_identity_normalization(items: list[dict[str, Any]] | None) -> bool:
    """Return True if any item is missing a slot_id/family_id or shares a duplicate slot_id."""
    if not isinstance(items, list) or not items:
        return False
    seen: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            return True
        sid = str(raw.get("slot_id") or "").strip()
        if not sid or sid in seen:
            return True
        seen.add(sid)
        if not str(raw.get("family_id") or "").strip():
            return True
    return False


def normalize_open_paper_identities(bind) -> int:
    """Idempotently normalize missing/duplicate slot_id, family_id, and manifest_version
    ONLY on open PaperDrafts and unsubmitted Papers (submission_id IS NULL).

    NEVER mutates already-submitted historical Paper snapshots.
    """
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.orm import Session as _Session

    tables = set(sa_inspect(bind).get_table_names())
    if "teacher_paper_drafts" not in tables and "generated_papers" not in tables:
        return 0
    updated = 0
    with _Session(bind) as db:
        if "teacher_paper_drafts" in tables:
            drafts = db.query(PaperDraft).options(joinedload(PaperDraft.exam)).all()
            for d in drafts:
                raw_items = list(d.items or [])
                if items_need_identity_normalization(raw_items) or not d.manifest_version:
                    stamp_paper_manifest(d)
                    updated += 1
        if "generated_papers" in tables:
            open_papers = (
                db.query(Paper)
                .options(joinedload(Paper.exam))
                .filter(Paper.submission_id.is_(None))
                .all()
            )
            for p in open_papers:
                raw_items = list(p.items or [])
                if items_need_identity_normalization(raw_items) or not p.manifest_version:
                    stamp_paper_manifest(p)
                    updated += 1
        if updated:
            db.commit()
    return updated


def compute_manifest_version(
    items: list[dict[str, Any]],
    *,
    title: str = "",
    stage: str = "",
    subject: str = "",
) -> str:
    """Deterministic short content fingerprint (mv_xxxxxxxxxxxx) bound to ordered items + scoring/figure rules."""
    canonical_items = []
    for idx, it in enumerate(items or []):
        subs = [
            {
                "label": s.get("label") or "",
                "prompt": s.get("prompt") or "",
                "points": s.get("points"),
                "answer": "" if s.get("answer") is None else s.get("answer"),
                "unit": s.get("unit") or "",
                **{
                    rk: s[rk]
                    for rk in (
                        "expected_direction",
                        "direction",
                        "require_direction",
                        "require_condition",
                        "allow_coefficient_multiples",
                        "require_simplest_ratio",
                        "abs_tol",
                        "rel_tol",
                    )
                    if rk in s and s[rk] is not None
                },
            }
            for s in (it.get("sub_questions") or [])
        ]
        rubric = [
            {"name": r.get("name") or "", "points": r.get("points")}
            for r in (it.get("rubric") or [])
            if isinstance(r, dict)
        ]
        fig_raw = str(it.get("figure_svg") or "")
        fig_hash = hashlib.sha256(fig_raw.encode("utf-8")).hexdigest()[:12] if fig_raw else ""
        rule_extras = {
            rk: it[rk]
            for rk in (
                "expected_direction",
                "direction",
                "require_direction",
                "require_condition",
                "allow_coefficient_multiples",
                "require_simplest_ratio",
                "abs_tol",
                "rel_tol",
            )
            if rk in it and it[rk] is not None
        }
        canonical_items.append(
            {
                "slot_id": str(it.get("slot_id") or f"s{idx + 1}"),
                "family_id": str(it.get("family_id") or family_id_of(it)),
                "node": it.get("node"),
                "code": it.get("code") or "",
                "kind": it.get("kind") or "",
                "question_kind": it.get("question_kind") or "",
                "points": it.get("points"),
                "stem": it.get("stem") or "",
                "choices": list(it.get("choices") or []),
                "key": "" if it.get("key") is None else it.get("key"),
                "unit": it.get("unit") or "",
                "partial_credit": bool(it.get("partial_credit")),
                "rubric": rubric,
                "figure_hash": fig_hash,
                "sub_questions": subs,
                **rule_extras,
            }
        )
    payload = {
        "title": title,
        "stage": stage,
        "subject": subject,
        "items": canonical_items,
    }
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:12]
    return f"mv_{digest}"


def stamp_paper_manifest(paper: Paper | PaperDraft) -> str:
    """Attach stable slot_id/family_id to items and update ``paper.manifest_version``."""
    stamped = ensure_item_identities(list(paper.items or []))
    paper.items = stamped
    exam = getattr(paper, "exam", None)
    mv = compute_manifest_version(
        stamped,
        title=getattr(exam, "title", "") if exam else "",
        stage=getattr(exam, "stage", "") if exam else "",
        subject=getattr(exam, "subject", "") if exam else "",
    )
    paper.manifest_version = mv
    return mv


def paper_manifest_payload(paper: Paper | PaperDraft, sid: str) -> dict[str, Any]:
    """Return structured content + OMR coordinate manifest for print/scan reconciliation."""
    items = ensure_item_identities(list(paper.items or []))
    mv = paper.manifest_version or compute_manifest_version(
        items,
        title=paper.exam.title,
        stage=paper.exam.stage,
        subject=paper.exam.subject,
    )
    supports_omr = omr.supports_card(items)
    n = len(items)
    slots_out = []
    for idx, it in enumerate(items):
        row: dict[str, Any] = {
            "index": idx,
            "number": idx + 1,
            "slot_id": it["slot_id"],
            "family_id": it["family_id"],
            "code": it.get("code") or "",
            "question_kind": it.get("question_kind") or ("single_choice" if it.get("choices") else "blank"),
            "points": int(it.get("points") or 5),
        }
        if supports_omr:
            pts = omr.centers(idx, total=n)
            row["omr_bubbles"] = [
                {"choice": "ABCD"[j], "x": x, "y": y, "canvas_w": omr.W, "canvas_h": omr.H}
                for j, (x, y) in enumerate(pts)
            ]
        slots_out.append(row)
    return {
        "paper_id": paper.id,
        "resource_kind": "draft" if isinstance(paper, PaperDraft) else "paper",
        "sid": sid,
        "title": paper.exam.title,
        "stage": paper.exam.stage,
        "subject": paper.exam.subject,
        "revision": int(getattr(paper, "revision", 1) or 1),
        "manifest_version": mv,
        "total_score": float(paper.total_score),
        "item_count": n,
        "supports_omr": supports_omr,
        "omr_qr_payload": f"{paper.token}:{mv}" if getattr(paper, "token", None) else None,
        "slots": slots_out,
    }


def _record_identity(q: QuestionRecord) -> str:
    """Bind class analytics strictly to rendered stem/choices + max_score + family_id so renumbered items never merge."""
    fid = (getattr(q, "family_id", None) or "").strip()
    raw = (q.stem_latex or "").strip()
    if raw:
        content_hash = hashlib.sha256(f"{raw}|{round(float(q.max_score or 0), 2)}".encode("utf-8")).hexdigest()[:12]
        return f"{fid}@{content_hash}" if fid else f"stem_{content_hash}"
    if fid:
        return fid
    return f"legacy_{q.order_index}"


def class_item_statistics(db: Session, exam: Exam, allowed_student_ids) -> dict[str, Any]:
    """Compute class item stats grouped by TRUE question identity (slot + family_id / stem).

    Never blindly merges different questions that happen to share a question number (同号异题),
    and excludes suspect / unconfirmed grading records from accuracy, error distribution, discrimination, and alpha.
    """
    from app.services.grading_evidence import collect_question_assessments

    submissions = (
        db.query(ExamSubmission)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.questions),
        )
        .filter(
            ExamSubmission.student_id.in_(allowed_student_ids),
            ExamSubmission.exam_id == exam.id,
            ExamSubmission.status == "confirmed",
        )
        .order_by(ExamSubmission.total_obtained.desc())
        .all()
    )
    n = len(submissions)
    if not n:
        return dict(count=0, items=[], alpha=None, mixed_slots=0, excluded_question_count=0)

    excluded_qids, _ = collect_question_assessments(db, submissions)
    comparable_subs = [
        s for s in submissions if s.questions and not any(q.id in excluded_qids for q in s.questions)
    ]
    comp_n = len(comparable_subs)
    max_k = max((len(s.questions) for s in submissions), default=0)
    totals = [s.total_obtained for s in comparable_subs]
    variance = statistics.pvariance(totals) if comp_n > 1 else 0.0
    group = max(1, round(comp_n * 0.27))

    # Map comparable submission_id -> rank in sorted comparable submissions for discrimination index d
    rank_of = {s.id: idx for idx, s in enumerate(comparable_subs)}

    result: list[dict[str, Any]] = []
    variances = 0.0
    all_homogeneous = True
    mixed_slots = 0

    for i in range(max_k):
        slot_qs: list[tuple[ExamSubmission, QuestionRecord]] = []
        slot_excluded = 0
        for s in submissions:
            if i < len(s.questions):
                q_row = s.questions[i]
                if q_row.id in excluded_qids:
                    slot_excluded += 1
                    continue
                slot_qs.append((s, q_row))
        if not slot_qs:
            if slot_excluded > 0:
                all_homogeneous = False
                result.append(
                    dict(
                        number=i + 1,
                        slot_id=f"s{i + 1}",
                        family_id=None,
                        same_question=True,
                        mixed_versions=False,
                        variant_count=0,
                        sample_size=0,
                        excluded_count=slot_excluded,
                        p=None,
                        d=None,
                        choices={},
                        notice="本题位全部记录均处于判分待核状态，暂不计入班级失分率。",
                    )
                )
            continue

        by_fid: dict[str, list[tuple[ExamSubmission, QuestionRecord]]] = defaultdict(list)
        for s, q in slot_qs:
            by_fid[_record_identity(q)].append((s, q))

        is_mixed = len(by_fid) > 1
        if is_mixed:
            all_homogeneous = False
            mixed_slots += 1

        if not is_mixed:
            only_fid = next(iter(by_fid))
            qs = [q for _, q in slot_qs]
            rates = [q.obtained_score / q.max_score for q in qs if q.max_score > 0]
            comp_slot_qs = [(s, q) for s, q in slot_qs if s.id in rank_of]
            if len(comp_slot_qs) == comp_n and comp_n > 1:
                variances += statistics.pvariance(q.obtained_score for _, q in comp_slot_qs)
            top_rates = [q.obtained_score / q.max_score for s, q in comp_slot_qs if rank_of[s.id] < group and q.max_score > 0]
            bot_rates = [q.obtained_score / q.max_score for s, q in comp_slot_qs if rank_of[s.id] >= comp_n - group and q.max_score > 0]
            disc = (
                round(statistics.mean(top_rates) - statistics.mean(bot_rates), 3)
                if comp_n > 1 and variance and top_rates and bot_rates and len(comp_slot_qs) == comp_n
                else None
            )
            result.append(
                dict(
                    number=i + 1,
                    slot_id=getattr(qs[0], "slot_id", None) or f"s{i + 1}",
                    family_id=only_fid,
                    same_question=True,
                    mixed_versions=False,
                    variant_count=1,
                    sample_size=len(qs),
                    excluded_count=slot_excluded,
                    p=round(statistics.mean(rates), 3) if rates else 0.0,
                    d=disc,
                    choices=Counter(
                        q.student_answer_summary or "空白"
                        for q in qs
                        if not q.is_correct and q.question_type == "choice"
                    ),
                )
            )
        else:
            # 同号异题：绝不合并不同题的选项分布与整题区分度，分别输出每个问法变体的独立统计
            variants_out = []
            for fid, pairs in sorted(by_fid.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                qs = [q for _, q in pairs]
                rates = [q.obtained_score / q.max_score for q in qs if q.max_score > 0]
                variants_out.append(
                    {
                        "family_id": fid,
                        "sample_size": len(qs),
                        "p": round(statistics.mean(rates), 3) if rates else 0.0,
                        "choices": Counter(
                            q.student_answer_summary or "空白"
                            for q in qs
                            if not q.is_correct and q.question_type == "choice"
                        ),
                    }
                )
            result.append(
                dict(
                    number=i + 1,
                    slot_id=getattr(slot_qs[0][1], "slot_id", None) or f"s{i + 1}",
                    family_id=None,
                    same_question=False,
                    mixed_versions=True,
                    variant_count=len(by_fid),
                    sample_size=len(slot_qs),
                    excluded_count=slot_excluded,
                    p=None,
                    d=None,
                    choices={},
                    variants=variants_out,
                    notice="该题位存在不同题目版本（如换题或每人一卷），已按独立问法拆分统计，未合并选项分布。",
                )
            )

    alpha = (
        round(max_k / (max_k - 1) * (1 - variances / variance), 3)
        if all_homogeneous and max_k > 1 and comp_n > 1 and variance and all(len(s.questions) == max_k for s in comparable_subs)
        else None
    )
    out = dict(
        count=n,
        comparable_count=comp_n,
        excluded_question_count=len(excluded_qids),
        items=result,
        alpha=alpha,
        homogeneous=all_homogeneous,
        mixed_slots=mixed_slots,
    )
    if excluded_qids and comp_n < n:
        out["notice"] = f"已隔离 {len(excluded_qids)} 道判分待核记录，整卷区分度与信度仅基于 {comp_n} 份完整可比答卷计算。"
    return out
