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
from app.services.build_info import get_build_info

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


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _dir_stats(root: Path) -> tuple[int, int]:
    if not root.is_dir():
        return 0, 0
    count = 0
    size = 0
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        if f.name in _SENSITIVE_FILENAMES:
            continue
        if any(part in _EXCLUDED_DIR_NAMES for part in f.relative_to(root).parts):
            continue
        count += 1
        try:
            size += f.stat().st_size
        except OSError:
            pass
    return count, size


def _list_verified_backups() -> list[dict[str, Any]]:
    bdir = _backups_dir()
    out: list[dict[str, Any]] = []
    for entry in sorted(bdir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if entry.is_dir() and entry.name.startswith("full-backup-"):
            manifest_path = entry / "manifest.json"
            if not manifest_path.is_file():
                continue
            try:
                m = json.loads(manifest_path.read_text(encoding="utf-8"))
                out.append(
                    {
                        "backup_id": entry.name,
                        "kind": "full_bundle",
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
        elif entry.is_file() and entry.suffix == ".db" and entry.name.startswith("study_diag_"):
            st = entry.stat()
            out.append(
                {
                    "backup_id": entry.name,
                    "kind": "db_snapshot",
                    "created_at": datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "product_version": "",
                    "schema_version": None,
                    "db_bytes": st.st_size,
                    "upload_count": 0,
                    "upload_bytes": 0,
                    "verified": True,
                    "excludes_secrets": True,
                }
            )
    return out[:25]


@router.get("/system/storage-info")
def get_storage_info(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    owner(ctx)
    settings = get_settings()
    db_path = _resolve_sqlite_path()
    upload_path = settings.upload_path
    data_root = _resolve_data_root()
    db_bytes = db_path.stat().st_size if db_path and db_path.is_file() else 0
    upload_count, upload_bytes = _dir_stats(upload_path)
    try:
        disk = shutil.disk_usage(data_root)
        free_bytes = disk.free
        total_disk_bytes = disk.total
    except OSError:
        free_bytes = 0
        total_disk_bytes = 0
    backups = _list_verified_backups()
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
        "scope_notice": "完整备份包含本机数据库与原卷附件，严格排除 .env、会话密钥、识别凭据与浏览器缓存。",
    }


@router.get("/system/backups")
def list_backups(ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant)):
    owner(ctx)
    return {"backups": _list_verified_backups()}


@router.post("/system/backups")
def create_full_backup(
    ctx: tuple[Tenant, TenantMembership] = Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    """Create an atomic, checksummed full backup (SQLite online snapshot + uploads, excluding all secrets)."""
    tenant, member = owner(ctx)
    db_path = _resolve_sqlite_path()
    if not db_path or not db_path.is_file():
        raise HTTPException(422, "当前运行在内存数据库模式，不支持本机磁盘备份")

    settings = get_settings()
    upload_root = settings.upload_path
    bdir = _backups_dir()

    # Check disk headroom (need at least 2x current DB + uploads + 20MB buffer)
    _, upload_bytes = _dir_stats(upload_root)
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
        # Flush SQLite WAL & create consistent online backup
        db.commit()
        target_db = staging / "study_diag.db"
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as src_conn:
            with closing(sqlite3.connect(target_db)) as dst_conn:
                src_conn.backup(dst_conn)
                chk = dst_conn.execute("PRAGMA integrity_check").fetchone()
                if chk != ("ok",):
                    raise RuntimeError("SQLite integrity check failed")
        db_sha = _sha256_file(target_db)
        db_size = target_db.stat().st_size

        # Copy uploads strictly excluding sensitive files / caches
        uploads_dst = staging / "uploads"
        uploads_dst.mkdir(parents=True, exist_ok=True)
        upload_manifest: list[dict[str, Any]] = []
        total_up_bytes = 0
        if upload_root.is_dir():
            for src_file in sorted(upload_root.rglob("*")):
                if not src_file.is_file():
                    continue
                if src_file.name in _SENSITIVE_FILENAMES:
                    continue
                rel = src_file.relative_to(upload_root)
                if any(part in _EXCLUDED_DIR_NAMES for part in rel.parts):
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
            "format_version": 1,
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
            detail={"db_bytes": db_size, "upload_count": len(upload_manifest)},
        )
    )
    db.commit()
    return {
        "ok": True,
        "backup": {
            "backup_id": backup_id,
            "kind": "full_bundle",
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
    owner(ctx)
    if "/" in backup_id or "\\" in backup_id or ".." in backup_id:
        raise HTTPException(400, "备份标识无效")
    target = _backups_dir() / backup_id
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
        elif target.is_file() and target.suffix == ".db":
            iso_db = tmp_path / "study_diag.db"
            shutil.copy2(target, iso_db)
            try:
                with closing(sqlite3.connect(iso_db)) as conn:
                    chk = conn.execute("PRAGMA integrity_check").fetchone()
                    db_ok = chk == ("ok",)
                    if not db_ok:
                        issues.append("数据库完整性检查未通过")
            except Exception:
                issues.append("无法以 SQLite 打开数据库快照")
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
    for tbl in (
        "students",
        "exams",
        "exam_submissions",
        "generated_papers",
        "teacher_paper_drafts",
        "knowledge_nodes",
        "desktop_tasks",
        "workspace_checkpoints",
    ):
        try:
            c = db.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar()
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
