"""Read-only audit, safe batch suspect-tagging, and batch rollback CLI for historical grading evidence.

Defaults strictly to READ-ONLY dry-run and prints ONLY anonymized counts (never PII, SIDs, answers, images, or tokens).
"""

from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys
import uuid

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, joinedload, selectinload, sessionmaker

from app.api.common import lock_submission, review_version
from app.core.database import ensure_schema_migrations
from app.models.entities import (
    Exam,
    ExamSubmission,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    TenantMembership,
)
from app.models.learning import Event, Paper
from app.services.audit import record_audit
from app.services.diagnosis.mastery import recompute_student_mastery
from app.services.grading_evidence import (
    GRADING_RULE_VERSION,
    collect_question_evidence_bundle,
    match_paper_item_for_question,
)


def _sqlite_path_from_url(url: str) -> Path | None:
    if not url.startswith("sqlite:///"):
        return None
    raw = url[len("sqlite:///") :]
    if raw == ":memory:":
        return None
    return Path(raw)


def _verify_sqlite_integrity(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute("PRAGMA integrity_check").fetchone()
        if not row or str(row[0]).lower() != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {row}")
    finally:
        conn.close()


def _create_sqlite_backup(db_path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    dest: Path | None = None
    for _ in range(8):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        candidate = backup_dir / f"{db_path.stem}.pre-grading-audit.{stamp}.{uuid.uuid4().hex[:8]}.db"
        try:
            fd = os.open(str(candidate), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            dest = candidate
            break
        except FileExistsError:
            continue
    if dest is None:
        raise RuntimeError("Could not allocate a unique SQLite backup file name")
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    _verify_sqlite_integrity(dest)
    return dest


def _find_zero_confirm_candidates(
    db: Session,
    subs: list[ExamSubmission],
    papers_by_sub_id: dict[int, Paper],
) -> list[dict]:
    """Read-only scan for confirmed 0-score questions that look like untouched placeholder-zero confirmations.

    Never mutates the database and never auto-converts 0 scores to full credit.
    Returns strictly anonymized IDs for teacher/admin audit review.
    """
    candidates_raw: list[tuple[ExamSubmission, QuestionRecord, dict]] = []
    qids: set[int] = set()
    for sub in subs:
        if sub.status != "confirmed":
            continue
        paper = papers_by_sub_id.get(sub.id)
        for qr in sub.questions or []:
            if float(qr.max_score or 0.0) <= 0.0 or float(qr.obtained_score or 0.0) > 0.01:
                continue
            meta = qr.grading_meta if isinstance(qr.grading_meta, dict) else None
            if not meta or meta.get("assessment") != "resolved":
                continue
            if (meta.get("resolution_reason") or "").strip():
                continue
            eff_fb = str(meta.get("effective_feedback") or "").strip()
            generic_zero_fb = (not eff_fb) or eff_fb.startswith("教师已核对并更正得分为 0/")
            hits = list(qr.evidence.hits or []) if (qr.evidence and qr.evidence.hits) else []
            if hits and not all(
                isinstance(h, dict) and h.get("status") == "miss" and not str(h.get("evidence") or "").strip()
                for h in hits
            ):
                continue
            matched_item, _ = match_paper_item_for_question(paper, qr, sub)
            has_multi = bool(isinstance(matched_item, dict) and matched_item.get("sub_questions")) or len(hits) >= 2
            is_withheld = meta.get("answer_state") == "withheld"
            # Catch BOTH generic placeholder-zero confirmations AND withheld-key records where a teacher
            # only typed commentary/notes without ever changing the placeholder 0 score or giving a resolution_reason.
            if (is_withheld and (generic_zero_fb or bool(eff_fb))) or (has_multi and generic_zero_fb):
                candidates_raw.append((sub, qr, meta))
                qids.add(qr.id)

    if not candidates_raw:
        return []

    explicit_nonzero_to_zero: set[int] = set()
    for (data,) in db.query(Event.data).filter(Event.kind == "review").all():
        if not isinstance(data, dict):
            continue
        qid = data.get("question")
        if qid not in qids:
            continue
        try:
            if float(data.get("before", 0.0)) > 0.01 and float(data.get("after", 0.0)) <= 0.01:
                explicit_nonzero_to_zero.add(int(qid))
        except (TypeError, ValueError):
            continue

    out: list[dict] = []
    for sub, qr, meta in candidates_raw:
        if qr.id in explicit_nonzero_to_zero:
            continue
        out.append(
            {
                "submission_id": sub.id,
                "exam_id": sub.exam_id,
                "question_id": qr.id,
                "question_no": qr.question_no,
                "subject": sub.exam.subject,
                "max_score": float(qr.max_score),
                "reason_code": meta.get("reason_code"),
                "resolved_at": meta.get("resolved_at"),
            }
        )
    return out


def _load_candidate_submissions(
    db: Session,
    *,
    tenant_id: int | None = None,
    subject: str | None = None,
    submission_ids: list[int] | None = None,
) -> list[ExamSubmission]:
    q = (
        db.query(ExamSubmission)
        .join(Exam, ExamSubmission.exam_id == Exam.id)
        .options(
            joinedload(ExamSubmission.exam),
            joinedload(ExamSubmission.student),
            selectinload(ExamSubmission.questions)
            .selectinload(QuestionRecord.knowledge_links)
            .joinedload(QuestionKnowledgeLink.knowledge_node),
            selectinload(ExamSubmission.questions).selectinload(QuestionRecord.appeals),
            selectinload(ExamSubmission.questions).joinedload(QuestionRecord.evidence),
        )
        .filter(ExamSubmission.status != "withdrawn")
    )
    if tenant_id is not None:
        q = q.filter(ExamSubmission.tenant_id == tenant_id)
    if subject:
        q = q.filter(Exam.subject == subject)
    if submission_ids:
        q = q.filter(ExamSubmission.id.in_(submission_ids))
    return q.order_by(ExamSubmission.id.asc()).all()


def run_audit(
    database_url: str,
    *,
    apply: bool = False,
    rollback_batch: str | None = None,
    list_zero_confirm_candidates: bool = False,
    tenant_id: int | None = None,
    subject: str | None = None,
    submission_ids: list[int] | None = None,
    batch_size: int = 25,
    backup_dir: Path | None = None,
    rule_version: str = GRADING_RULE_VERSION,
) -> dict:
    """Run read-only dry-run, explicit batched suspect tagging, or scoped batch rollback.

    Never prints or returns student names, SIDs, answer text, images, or tokens.
    """
    if apply and rollback_batch:
        raise ValueError("Cannot specify both --apply and --rollback-batch")
    if list_zero_confirm_candidates and (apply or rollback_batch):
        raise ValueError("--list-zero-confirm-candidates is read-only and cannot be combined with --apply or --rollback-batch")
    if rule_version != GRADING_RULE_VERSION:
        raise ValueError(f"Unsupported rule_version={rule_version!r}; expected {GRADING_RULE_VERSION!r}")

    db_path = _sqlite_path_from_url(database_url)
    backup_created: str | None = None
    if db_path is not None:
        if not db_path.exists():
            raise FileNotFoundError(f"SQLite database not found: {db_path}")
        if apply or rollback_batch:
            _verify_sqlite_integrity(db_path)
            bdir = backup_dir or (db_path.parent / "audit_backups")
            bpath = _create_sqlite_backup(db_path, bdir)
            backup_created = bpath.name

    engine = create_engine(database_url, future=True)
    if apply or rollback_batch:
        ensure_schema_migrations(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    # Check if grading_meta column exists even in read-only mode on legacy DBs
    has_grading_meta_col = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT grading_meta FROM question_records LIMIT 1"))
    except Exception:
        has_grading_meta_col = False

    if not has_grading_meta_col and not (apply or rollback_batch):
        engine.dispose()
        raise RuntimeError(
            "Database schema is older than SCHEMA_VERSION=9 (missing question_records.grading_meta); "
            "run against a migrated copy or startup migration before auditing."
        )

    db: Session = SessionLocal()
    try:
        if rollback_batch:
            return _run_rollback(
                db,
                rollback_batch=rollback_batch,
                backup_name=backup_created,
                tenant_id=tenant_id,
                subject=subject,
                submission_ids=submission_ids,
            )

        subs = _load_candidate_submissions(
            db, tenant_id=tenant_id, subject=subject, submission_ids=submission_ids
        )
        sub_ids = [s.id for s in subs]
        papers_by_sub_id = {
            p.submission_id: p
            for p in (db.query(Paper).filter(Paper.submission_id.in_(sub_ids)).all() if sub_ids else [])
            if p.submission_id is not None
        }
        zero_candidates = _find_zero_confirm_candidates(db, subs, papers_by_sub_id)
        if list_zero_confirm_candidates:
            return {
                "mode": "zero_confirm_candidates",
                "rule_version": GRADING_RULE_VERSION,
                "scanned_submissions": len(subs),
                "candidate_count": len(zero_candidates),
                "candidates": zero_candidates,
                "scope": {"tenant_id": tenant_id, "subject": subject, "submission_ids": submission_ids},
            }
        excluded_qids, meta_by_qid, _ = collect_question_evidence_bundle(
            db, subs, papers_by_sub_id=papers_by_sub_id
        )

        reason_counts: Counter = Counter()
        affected_sub_ids: set[int] = set()
        affected_student_subjects: set[tuple[int, str]] = set()
        affected_qids: list[int] = []
        unmatched_count = 0
        already_persisted_suspect = 0
        to_persist_by_sub: dict[int, list[tuple[int, dict]]] = {}

        for sub in subs:
            paper = papers_by_sub_id.get(sub.id)
            for qr in sub.questions or []:
                _, m_status = match_paper_item_for_question(paper, qr, sub)
                if paper is not None and m_status in (
                    "duplicate_slot_id",
                    "order_mismatch",
                    "order_out_of_bounds",
                    "slot_id_missing",
                ):
                    unmatched_count += 1
                meta = meta_by_qid.get(qr.id) or {}
                if meta.get("assessment") != "suspect":
                    continue
                rc = str(meta.get("reason_code") or "suspect")
                reason_counts[rc] += 1
                affected_sub_ids.add(sub.id)
                affected_student_subjects.add((sub.student_id, sub.exam.subject))
                affected_qids.append(qr.id)
                stored = qr.grading_meta if isinstance(qr.grading_meta, dict) else None
                if (
                    stored
                    and stored.get("rule_version") == GRADING_RULE_VERSION
                    and stored.get("assessment") == "suspect"
                    and stored.get("reason_code") == meta.get("reason_code")
                    and stored.get("answer_state") == meta.get("answer_state")
                ):
                    already_persisted_suspect += 1
                    continue
                to_persist_by_sub.setdefault(sub.id, []).append((qr.id, meta))

        summary = {
            "mode": "apply" if apply else "dry_run",
            "rule_version": GRADING_RULE_VERSION,
            "scanned_submissions": len(subs),
            "affected_submissions": len(affected_sub_ids),
            "affected_questions": len(affected_qids),
            "affected_students": len({sid for sid, _ in affected_student_subjects}),
            "snapshots_to_refresh": len(affected_student_subjects),
            "unmatched_online_questions": unmatched_count,
            "already_tagged_questions": already_persisted_suspect,
            "suspect_auto_zero_confirmations": len(zero_candidates),
            "reason_distribution": dict(sorted(reason_counts.items())),
            "backup_file": backup_created,
        }

        if not apply:
            return summary

        batch_id = f"audit-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
        updated_questions = 0
        updated_submissions = 0
        skipped_concurrent = 0
        refreshed_pairs: set[tuple[int, str]] = set()
        target_sub_ids = sorted(to_persist_by_sub.keys())

        def _resolve_actor_id(sub_obj: ExamSubmission) -> int | None:
            owner_row = (
                db.query(TenantMembership.user_id)
                .filter_by(tenant_id=sub_obj.tenant_id, role="owner")
                .first()
            )
            if owner_row:
                return int(owner_row[0])
            if sub_obj.exam and sub_obj.exam.created_by:
                return int(sub_obj.exam.created_by)
            if sub_obj.uploaded_by:
                return int(sub_obj.uploaded_by)
            return None

        for start in range(0, len(target_sub_ids), max(1, batch_size)):
            chunk = target_sub_ids[start : start + max(1, batch_size)]
            for sid in chunk:
                try:
                    sub = db.get(ExamSubmission, sid)
                    if not sub or sub.status == "withdrawn":
                        continue
                    expected_ver = review_version(sub)
                    lock_submission(db, sub, expected_ver)
                    q_by_id = {q.id: q for q in sub.questions}
                    changed_qids: list[int] = []
                    for qid, meta in to_persist_by_sub[sid]:
                        qr = q_by_id.get(qid)
                        if not qr:
                            continue
                        cur = qr.grading_meta if isinstance(qr.grading_meta, dict) else None
                        if cur and cur.get("rule_version") == GRADING_RULE_VERSION and cur.get("assessment") in ("resolved", "suspect"):
                            continue
                        tagged = deepcopy(meta)
                        tagged["audit_batch_id"] = batch_id
                        tagged["previous_grading_meta"] = deepcopy(cur) if cur else None
                        qr.grading_meta = tagged
                        changed_qids.append(qid)
                    if changed_qids:
                        actor_id = _resolve_actor_id(sub)
                        if actor_id is not None:
                            record_audit(
                                db,
                                sub.tenant_id,
                                actor_id,
                                "grading_evidence.audit_tag",
                                "submission",
                                sub.id,
                                {
                                    "batch_id": batch_id,
                                    "rule_version": GRADING_RULE_VERSION,
                                    "tagged_question_ids": changed_qids,
                                    "reason_codes": [
                                        (q_by_id[qid].grading_meta or {}).get("reason_code")
                                        for qid in changed_qids
                                    ],
                                },
                            )
                        db.flush()
                        st = db.get(Student, sub.student_id)
                        if st is not None:
                            recompute_student_mastery(db, st, sub.exam.subject, commit=False)
                            refreshed_pairs.add((st.id, sub.exam.subject))
                        db.commit()
                        updated_submissions += 1
                        updated_questions += len(changed_qids)
                    else:
                        db.rollback()
                except HTTPException as exc:
                    db.rollback()
                    if exc.status_code == 409:
                        skipped_concurrent += 1
                    else:
                        raise

        summary.update(
            {
                "batch_id": batch_id,
                "updated_submissions": updated_submissions,
                "updated_questions": updated_questions,
                "refreshed_snapshots": len(refreshed_pairs),
                "skipped_concurrent_or_error": skipped_concurrent,
            }
        )
        return summary
    finally:
        db.close()
        engine.dispose()


def _run_rollback(
    db: Session,
    *,
    rollback_batch: str,
    backup_name: str | None,
    tenant_id: int | None = None,
    subject: str | None = None,
    submission_ids: list[int] | None = None,
) -> dict:
    """Undo suspect tags added by a specific audit batch strictly within the requested scope while preserving teacher resolutions."""
    subs = _load_candidate_submissions(
        db,
        tenant_id=tenant_id,
        subject=subject,
        submission_ids=submission_ids,
    )
    reverted_questions = 0
    preserved_resolved = 0
    reverted_submissions = 0
    refreshed_pairs: set[tuple[int, str]] = set()

    for sub in subs:
        targets = []
        for qr in sub.questions or []:
            meta = qr.grading_meta if isinstance(qr.grading_meta, dict) else None
            if not meta or meta.get("audit_batch_id") != rollback_batch:
                continue
            if meta.get("assessment") == "resolved":
                preserved_resolved += 1
                continue
            targets.append(qr)
        if not targets:
            continue
        expected_ver = review_version(sub)
        lock_submission(db, sub, expected_ver)
        rev_qids: list[int] = []
        for qr in targets:
            prev_meta = (qr.grading_meta or {}).get("previous_grading_meta")
            qr.grading_meta = deepcopy(prev_meta) if isinstance(prev_meta, dict) else None
            rev_qids.append(qr.id)
        owner_row = (
            db.query(TenantMembership.user_id)
            .filter_by(tenant_id=sub.tenant_id, role="owner")
            .first()
        )
        rb_actor = (
            int(owner_row[0])
            if owner_row
            else (int(sub.exam.created_by) if sub.exam and sub.exam.created_by else sub.uploaded_by)
        )
        if rb_actor is not None:
            record_audit(
                db,
                sub.tenant_id,
                rb_actor,
                "grading_evidence.audit_rollback",
                "submission",
                sub.id,
                {
                    "rollback_batch_id": rollback_batch,
                    "reverted_question_ids": rev_qids,
                    "scope_tenant_id": tenant_id,
                    "scope_subject": subject,
                },
            )
        db.flush()
        st = db.get(Student, sub.student_id)
        if st is not None:
            recompute_student_mastery(db, st, sub.exam.subject, commit=False)
            refreshed_pairs.add((st.id, sub.exam.subject))
        db.commit()
        reverted_submissions += 1
        reverted_questions += len(rev_qids)

    return {
        "mode": "rollback",
        "rollback_batch_id": rollback_batch,
        "scope": {"tenant_id": tenant_id, "subject": subject, "submission_ids": submission_ids},
        "reverted_submissions": reverted_submissions,
        "reverted_questions": reverted_questions,
        "preserved_teacher_resolved": preserved_resolved,
        "refreshed_snapshots": len(refreshed_pairs),
        "backup_file": backup_name,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit historical grading evidence (default: read-only anonymized dry-run)."
    )
    parser.add_argument("--database-url", required=True, help="Target SQLAlchemy database URL")
    parser.add_argument("--apply", action="store_true", help="Persist suspect markers in batched transactions")
    parser.add_argument("--rollback-batch", default=None, help="Rollback suspect tags from a specific batch_id")
    parser.add_argument(
        "--list-zero-confirm-candidates",
        action="store_true",
        help="Read-only anonymized candidate list of confirmed 0-score questions without explicit teacher note/reason",
    )
    parser.add_argument("--tenant-id", type=int, default=None, help="Limit scope to one tenant ID")
    parser.add_argument("--subject", default=None, help="Limit scope to one subject")
    parser.add_argument("--batch-size", type=int, default=25, help="Batch size for --apply")
    parser.add_argument("--backup-dir", type=Path, default=None, help="Directory for pre-write SQLite backups")
    parser.add_argument("--rule-version", default=GRADING_RULE_VERSION, help="Expected grading rule version")
    args = parser.parse_args(argv)

    result = run_audit(
        args.database_url,
        apply=bool(args.apply),
        rollback_batch=args.rollback_batch,
        list_zero_confirm_candidates=bool(args.list_zero_confirm_candidates),
        tenant_id=args.tenant_id,
        subject=args.subject,
        batch_size=args.batch_size,
        backup_dir=args.backup_dir,
        rule_version=args.rule_version,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
