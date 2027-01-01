"""Phase 5: Local data center, consistent full backup, isolated restore verification, and redacted diagnostics."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import secrets
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_active_teacher_tenant, owner
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Tenant, TenantMembership
from app.models.learning import AuditLog
from app.services.build_info import get_build_info, get_content_manifest

router = APIRouter(prefix="/api/v1")

_SENSITIVE_FILENAMES = {
    ".env",
    "recognition.env",
    "recognition.path",
    "session.dpapi",
    "session.key",
    "window-settings.json",
}
_EXCLUDED_DIR_NAMES = {"WebView", "backups", "__pycache__"}


def _resolve_sqlite_path() -> Path | None:
    settings = get_settings()
    url = settings.DATABASE_URL or ""
    if not url.startswith("sqlite:///") or ":memory:" in url or "mode=memory" in url:
        return None
    raw = url.split(":///", 1)[1]
    p = Path(raw)
    if not p.is_absolute():
        p = settings.backend_root / p
    return p.resolve()


def _resolve_data_root() -> Path:
    desktop_home = (os.environ.get("LIXI_DESKTOP_HOME") or "").strip()
    if desktop_home:
        return Path(desktop_home).resolve()
    db_path = _resolve_sqlite_path()
    if db_path is not None:
        return db_path.parent.parent.resolve()
    return get_settings().upload_path.parent.resolve()


def _backups_dir() -> Path:
    d = _resolve_data_root() / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _tenant_backups_dir(tenant_id: int) -> Path:
    d = _backups_dir() / f"tenant-{int(tenant_id)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_upload_rel(raw_url: str, upload_root: Path) -> Path | None:
    rel_str = str(raw_url or "").strip().removeprefix("/uploads/").lstrip("/\\")
    if not rel_str or ".." in Path(rel_str).parts:
        return None
    root_resolved = upload_root.resolve()
    candidate = (root_resolved / rel_str).resolve()
    try:
        rel = candidate.relative_to(root_resolved)
    except ValueError:
        return None
    if candidate.name in _SENSITIVE_FILENAMES:
        return None
    if any(part in _EXCLUDED_DIR_NAMES for part in rel.parts):
        return None
    if not candidate.is_file():
        return None
    return rel


def _tenant_upload_rels_from_sqlite(conn: sqlite3.Connection, tenant_id: int, upload_root: Path) -> list[Path]:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if "exam_submissions" not in tables:
        return []
    rels: dict[str, Path] = {}
    for (raw_json,) in conn.execute(
        "SELECT raw_images FROM exam_submissions WHERE tenant_id = ?", (int(tenant_id),)
    ).fetchall():
        if not raw_json:
            continue
        try:
            imgs = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
        except Exception:
            continue
        if not isinstance(imgs, list):
            continue
        for item in imgs:
            rel = _safe_upload_rel(str(item), upload_root)
            if rel is not None:
                rels[rel.as_posix()] = rel
    return [rels[k] for k in sorted(rels)]


def _tenant_upload_stats(db: Session, tenant_id: int, upload_root: Path) -> tuple[int, int]:
    if not upload_root.is_dir():
        return 0, 0
    rows = db.execute(
        text("SELECT raw_images FROM exam_submissions WHERE tenant_id = :tid"),
        {"tid": int(tenant_id)},
    ).fetchall()
    seen: set[str] = set()
    total = 0
    for (raw_val,) in rows:
        if not raw_val:
            continue
        try:
            imgs = json.loads(raw_val) if isinstance(raw_val, str) else raw_val
        except Exception:
            continue
        if not isinstance(imgs, list):
            continue
        for item in imgs:
            rel = _safe_upload_rel(str(item), upload_root)
            if rel is None:
                continue
            key = rel.as_posix()
            if key in seen:
                continue
            seen.add(key)
            try:
                total += (upload_root / rel).stat().st_size
            except OSError:
                pass
    return len(seen), total


def _unscoped_events(conn: sqlite3.Connection, tenant_id: int):
    """Actors can teach or care for children in several spaces. Check each event's target."""
    students = {r[0] for r in conn.execute("SELECT id FROM students WHERE tenant_id=?", (tenant_id,))}
    questions = {r[0] for r in conn.execute(
        "SELECT q.id FROM question_records q JOIN exam_submissions s ON s.id=q.submission_id WHERE s.tenant_id=?",
        (tenant_id,),
    )}
    for rowid, kind, raw in conn.execute("SELECT id, kind, data FROM learning_events"):
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict) and data.get("tenant", tenant_id) == tenant_id:
            if kind in ("enrollment", "claim") and type(data.get("student")) is int and data["student"] in students:
                continue
            if kind == "review" and type(data.get("question")) is int and data["question"] in questions:
                continue
            if kind == "handoff" and data.get("tenant") == tenant_id:
                continue
        # Global identity merges and unknown event types cannot establish local ownership.
        yield rowid


def _snapshot_issues(conn: sqlite3.Connection, tenant_id: int) -> list[str]:
    issues = []
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        issues.append("数据库快照存在失效外键引用")
    if conn.execute("SELECT id FROM tenants").fetchall() != [(tenant_id,)]:
        issues.append("数据库快照教学空间不匹配")
    if next(_unscoped_events(conn, tenant_id), None) is not None:
        issues.append("数据库快照存在无法确认教学空间的事件")
    return issues


def _prune_backup_db_to_tenant(conn: sqlite3.Connection, tenant_id: int) -> None:
    """Strictly remove all rows belonging to other tenants so a tenant backup contains zero cross-tenant data."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if "tenants" not in tables:
        return

    tid = int(tenant_id)
    conn.execute("PRAGMA foreign_keys = OFF")

    def _delete(tbl: str, where_sql: str, params: tuple = ()) -> None:
        if tbl in tables:
            conn.execute(f"DELETE FROM {tbl} WHERE {where_sql}", params)

    # 1. Direct tenant-owned tables (always scrub credential tokens from backups)
    _delete("agent_tokens", "1 = 1")
    for tbl in (
        "agent_jobs",
        "tenant_knowledge_cards",
        "audit_logs",
        "desktop_tasks",
        "workspace_checkpoint_conflicts",
        "workspace_checkpoint_receipts",
        "workspace_checkpoints",
        "workspace_states",
        "exam_parse_cache",
        "free_exam_master_cache",
        "teacher_question_bank",
        "teaching_assignments",
        "tenant_quotas",
        "tenant_settings",
        "student_mastery_snapshots",
        "exam_submissions",
        "exams",
        "students",
        "classrooms",
        "tenant_memberships",
    ):
        _delete(tbl, "tenant_id != ?", (tid,))
    _delete("tenants", "id != ?", (tid,))

    # 2. Child tables scoped via retained classrooms, students, exams, submissions, and questions
    _delete("class_join_requests", "classroom_id NOT IN (SELECT id FROM classrooms)")
    _delete(
        "cross_tenant_shares",
        "source_id NOT IN (SELECT id FROM students) OR target_id NOT IN (SELECT id FROM students)",
    )
    _delete("enrollments", "student_id NOT IN (SELECT id FROM students)")
    _delete("student_parent_links", "student_id NOT IN (SELECT id FROM students)")
    _delete("exam_publications", "exam_id NOT IN (SELECT id FROM exams)")
    _delete("teacher_paper_drafts", "exam_id NOT IN (SELECT id FROM exams)")
    _delete(
        "generated_papers",
        "exam_id NOT IN (SELECT id FROM exams) OR student_id NOT IN (SELECT id FROM students)",
    )
    _delete("question_records", "submission_id NOT IN (SELECT id FROM exam_submissions)")
    _delete("mistake_retries", "question_id NOT IN (SELECT id FROM question_records)")
    _delete("mistake_review_queue", "question_id NOT IN (SELECT id FROM question_records)")
    _delete("question_knowledge_links", "question_record_id NOT IN (SELECT id FROM question_records)")
    _delete("rubric_hit_logs", "question_id NOT IN (SELECT id FROM question_records)")
    _delete("score_appeals", "question_id NOT IN (SELECT id FROM question_records)")
    _delete("student_identities", "sid NOT IN (SELECT sid FROM enrollments)")

    foreign_events = list(_unscoped_events(conn, tid))
    conn.executemany("DELETE FROM learning_events WHERE id = ?", [(i,) for i in foreign_events])

    # Only follow account references in retained records. Pending applications
    # have an applicant before a guardian link exists. Do not pull in other
    # profiles or closure requests merely because a user applied to a class.
    user_sources = []
    for table in tables - {"account_closures", "teacher_profiles", "learning_events"}:
        if not table.isidentifier():
            continue
        for fk in conn.execute(f'PRAGMA foreign_key_list("{table}")'):
            col = fk[3]
            if fk[2] == "users" and col.isidentifier():
                user_sources.append(f'SELECT "{col}" FROM "{table}" WHERE "{col}" IS NOT NULL')
    if not user_sources:
        raise ValueError("缺少教学空间账号关联")
    keep = " UNION ".join(user_sources)
    _delete("users", f"id NOT IN ({keep})")
    _delete("teacher_profiles", "user_id NOT IN (SELECT user_id FROM tenant_memberships)")
    _delete("account_closures", "user_id NOT IN (SELECT id FROM users)")
    _delete("learning_events", "actor NOT IN (SELECT id FROM users)")

    conn.commit()
    # Compact & scrub deleted pages from other tenants out of the physical SQLite file.
    conn.execute("VACUUM")


def _list_verified_backups(tenant_id: int) -> list[dict[str, Any]]:
    bdir = _tenant_backups_dir(tenant_id)
    out: list[dict[str, Any]] = []
    for entry in sorted(bdir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if entry.is_dir() and entry.name.startswith("full-backup-"):
            manifest_path = entry / "manifest.json"
            if not manifest_path.is_file():
                continue
            try:
                m = json.loads(manifest_path.read_text(encoding="utf-8"))
                if m.get("tenant_id") is not None and int(m["tenant_id"]) != int(tenant_id):
                    continue
                out.append(
                    {
                        "backup_id": entry.name,
                        "kind": "tenant_bundle",
                        "tenant_id": int(tenant_id),
                        "created_at": m.get("created_at"),
                        "product_version": m.get("product_version"),
                        "schema_version": m.get("schema_version"),
                        "db_bytes": int(m.get("db_bytes") or 0),
                        "upload_count": int(m.get("upload_count") or 0),
                        "upload_bytes": int(m.get("upload_bytes") or 0),
                        "verified": bool(m.get("verified", True)),
                        "excludes_secrets": True,
                    }
                )
            except Exception:
                continue
    return out[:25]


@router.get("/system/storage-info")
def get_storage_info(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, _ = owner(ctx)
    settings = get_settings()
    db_path = _resolve_sqlite_path()
    upload_path = settings.upload_path
    data_root = _resolve_data_root()
    db_bytes = db_path.stat().st_size if db_path and db_path.is_file() else 0
    upload_count, upload_bytes = _tenant_upload_stats(db, tenant.id, upload_path)
    try:
        disk = shutil.disk_usage(data_root)
        free_bytes = disk.free
        total_disk_bytes = disk.total
    except OSError:
        free_bytes = 0
        total_disk_bytes = 0
    backups = _list_verified_backups(tenant.id)
    return {
        "build": get_build_info(),
        "data_location_label": "本机受控数据目录" if os.environ.get("LIXI_DESKTOP_MODE") == "1" else "服务端工作目录",
        "db_bytes": db_bytes,
        "upload_count": upload_count,
        "upload_bytes": upload_bytes,
        "free_disk_bytes": free_bytes,
        "total_disk_bytes": total_disk_bytes,
        "backup_count": len(backups),
        "latest_backup": backups[0] if backups else None,
        "backups": backups,
        "scope_notice": f"按当前教学空间（{tenant.name}）独立备份数据库与本空间原卷附件，不包含其他教学空间数据，严格排除 .env、会话密钥、识别凭据与浏览器缓存。",
    }


@router.get("/system/backups")
def list_backups(ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant)):
    tenant, _ = owner(ctx)
    return {"backups": _list_verified_backups(tenant.id)}


@router.post("/system/backups")
def create_full_backup(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Create an atomic, checksummed, tenant-isolated backup (SQLite snapshot + tenant uploads, zero cross-tenant data or secrets)."""
    tenant, member = owner(ctx)
    db_path = _resolve_sqlite_path()
    if not db_path or not db_path.is_file():
        raise HTTPException(422, "当前运行在内存数据库模式，不支持本机磁盘备份")

    settings = get_settings()
    upload_root = settings.upload_path
    bdir = _tenant_backups_dir(tenant.id)

    # Check disk headroom (need at least 2x current DB + tenant uploads + 20MB buffer)
    _, upload_bytes = _tenant_upload_stats(db, tenant.id, upload_root)
    needed = (db_path.stat().st_size + upload_bytes) * 2 + 20 * 1024 * 1024
    try:
        if shutil.disk_usage(bdir).free < needed:
            raise HTTPException(507, "磁盘可用空间不足，已取消备份，原有备份未受影响")
    except OSError:
        pass

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    backup_id = f"full-backup-{ts}-{secrets.token_hex(3)}"
    staging = bdir / f".staging-{backup_id}"
    final_dir = bdir / backup_id
    staging.mkdir(parents=True, exist_ok=False)

    try:
        # Flush SQLite WAL, snapshot online, prune strictly to tenant.id, and VACUUM away foreign-tenant pages
        db.commit()
        target_db = staging / "study_diag.db"
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as src_conn:
            with closing(sqlite3.connect(target_db)) as dst_conn:
                src_conn.backup(dst_conn)
                _prune_backup_db_to_tenant(dst_conn, tenant.id)
                chk = dst_conn.execute("PRAGMA integrity_check").fetchone()
                if chk != ("ok",):
                    raise RuntimeError("SQLite integrity check failed")
                if _snapshot_issues(dst_conn, tenant.id):
                    raise RuntimeError("备份关联或教学空间校验失败")
                tenant_upload_rels = _tenant_upload_rels_from_sqlite(dst_conn, tenant.id, upload_root)
        db_sha = _sha256_file(target_db)
        db_size = target_db.stat().st_size

        # Copy ONLY uploads referenced by this tenant's exam submissions (never other tenants' files or secrets)
        uploads_dst = staging / "uploads"
        uploads_dst.mkdir(parents=True, exist_ok=True)
        upload_manifest: list[dict[str, Any]] = []
        total_up_bytes = 0
        if upload_root.is_dir():
            for rel in tenant_upload_rels:
                src_file = upload_root / rel
                if not src_file.is_file():
                    continue
                dst_file = uploads_dst / rel
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
                fsize = dst_file.stat().st_size
                total_up_bytes += fsize
                upload_manifest.append(
                    {
                        "path": rel.as_posix(),
                        "bytes": fsize,
                        "sha256": _sha256_file(dst_file),
                    }
                )

        build = get_build_info()
        manifest = {
            "format_version": 2,
            "scope": "tenant",
            "tenant_id": int(tenant.id),
            "backup_id": backup_id,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "product_version": build["product_version"],
            "build_id": build["build_id"],
            "schema_version": build["schema_version"],
            "db_file": "study_diag.db",
            "db_bytes": db_size,
            "db_sha256": db_sha,
            "upload_count": len(upload_manifest),
            "upload_bytes": total_up_bytes,
            "upload_files": upload_manifest,
            "excludes_secrets": True,
            "verified": True,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        staging.rename(final_dir)
    except HTTPException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise HTTPException(500, f"创建完整备份失败，原备份未受影响（{type(exc).__name__}）")

    db.add(
        AuditLog(
            tenant_id=tenant.id,
            actor_id=member.user_id,
            action="system.backup.create",
            target_type="backup",
            target_id=backup_id,
            detail={"db_bytes": db_size, "upload_count": len(upload_manifest), "tenant_scoped": True},
        )
    )
    db.commit()
    return {
        "ok": True,
        "backup": {
            "backup_id": backup_id,
            "kind": "tenant_bundle",
            "tenant_id": int(tenant.id),
            "created_at": manifest["created_at"],
            "product_version": manifest["product_version"],
            "schema_version": manifest["schema_version"],
            "db_bytes": db_size,
            "upload_count": len(upload_manifest),
            "upload_bytes": total_up_bytes,
            "verified": True,
            "excludes_secrets": True,
        },
    }


@router.post("/system/backups/{backup_id}/verify")
def verify_backup_isolated(
    backup_id: str,
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    """Dry-run restore verification inside an isolated temp folder without touching live data."""
    tenant, _ = owner(ctx)
    if "/" in backup_id or "\\" in backup_id or ".." in backup_id:
        raise HTTPException(400, "备份标识无效")
    target = _tenant_backups_dir(tenant.id) / backup_id
    if not target.exists():
        raise HTTPException(404, "未找到该备份")

    issues: list[str] = []
    checked_files = 0
    db_ok = False
    schema_version = None

    with tempfile.TemporaryDirectory(prefix="lixi-restore-verify-") as tmp:
        tmp_path = Path(tmp)
        if target.is_dir() and (target / "manifest.json").is_file():
            manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
            if manifest.get("tenant_id") is not None and int(manifest["tenant_id"]) != int(tenant.id):
                raise HTTPException(404, "未找到该备份")
            schema_version = manifest.get("schema_version")
            src_db = target / str(manifest.get("db_file") or "study_diag.db")
            if not src_db.is_file():
                issues.append("缺少数据库快照文件")
            else:
                iso_db = tmp_path / "study_diag.db"
                shutil.copy2(src_db, iso_db)
                if manifest.get("db_sha256") and _sha256_file(iso_db) != manifest["db_sha256"]:
                    issues.append("数据库快照 SHA-256 校验不匹配")
                else:
                    try:
                        with closing(sqlite3.connect(iso_db)) as conn:
                            chk = conn.execute("PRAGMA integrity_check").fetchone()
                            db_ok = chk == ("ok",)
                            if not db_ok:
                                issues.append("数据库完整性检查未通过")
                            else:
                                scope_issues = _snapshot_issues(conn, tenant.id)
                                issues.extend(scope_issues)
                                db_ok = not scope_issues
                    except Exception:
                        issues.append("无法以 SQLite 打开数据库快照")

            for entry in manifest.get("upload_files") or []:
                rel = str(entry.get("path") or "")
                if ".." in rel or rel.startswith("/"):
                    issues.append(f"非法附件路径：{rel}")
                    continue
                up_file = target / "uploads" / rel
                if not up_file.is_file():
                    issues.append(f"缺失原卷附件：{rel}")
                    continue
                if entry.get("sha256") and _sha256_file(up_file) != entry["sha256"]:
                    issues.append(f"附件校验损坏：{rel}")
                    continue
                checked_files += 1
        else:
            issues.append("不支持的备份格式")

    return {
        "backup_id": backup_id,
        "ok": db_ok and len(issues) == 0,
        "db_integrity_ok": db_ok,
        "checked_upload_files": checked_files,
        "schema_version": schema_version,
        "issues": issues,
        "verified_in_isolation": True,
    }


@router.get("/system/diagnostics")
def get_redacted_diagnostics(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Strictly redacted diagnostic summary for troubleshooting. Never exposes PII, paths, keys, or stems."""
    tenant, _ = ctx
    journal_mode = "unknown"
    try:
        row = db.execute(text("PRAGMA journal_mode")).fetchone()
        if row:
            journal_mode = str(row[0])
    except Exception:
        pass

    counts: dict[str, int] = {}
    tenant_count_queries = {
        "students": "SELECT COUNT(*) FROM students WHERE tenant_id = :tid",
        "exams": "SELECT COUNT(*) FROM exams WHERE tenant_id = :tid",
        "exam_submissions": "SELECT COUNT(*) FROM exam_submissions WHERE tenant_id = :tid",
        "generated_papers": "SELECT COUNT(*) FROM generated_papers gp JOIN exams e ON e.id = gp.exam_id WHERE e.tenant_id = :tid",
        "teacher_paper_drafts": "SELECT COUNT(*) FROM teacher_paper_drafts d JOIN exams e ON e.id = d.exam_id WHERE e.tenant_id = :tid",
        "knowledge_nodes": "SELECT COUNT(*) FROM knowledge_nodes",
        "desktop_tasks": "SELECT COUNT(*) FROM desktop_tasks WHERE tenant_id = :tid",
        "workspace_checkpoints": "SELECT COUNT(*) FROM workspace_checkpoints WHERE tenant_id = :tid",
    }
    for tbl, sql in tenant_count_queries.items():
        try:
            c = db.execute(text(sql), {"tid": int(tenant.id)}).scalar()
            counts[tbl] = int(c or 0)
        except Exception:
            counts[tbl] = -1

    recent_audit = (
        db.query(AuditLog.action, AuditLog.created_at)
        .filter(AuditLog.tenant_id == tenant.id)
        .order_by(AuditLog.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "redacted": True,
        "excludes": ["database_file", "uploads", "credentials", "student_identities", "question_stems", "file_paths"],
        "build": get_build_info(),
        "runtime": {
            "os": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": sys.version.split()[0],
            "sqlite_journal_mode": journal_mode,
        },
        "table_counts": counts,
        "recent_action_categories": [
            {"action": a, "at": dt.isoformat() if dt else None} for a, dt in recent_audit
        ],
    }


@router.get("/system/content-manifest")
def content_manifest_endpoint(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
):
    """Non-sensitive content pack + structured template SHA-256 manifest for offline verification and upgrades."""
    return get_content_manifest()
