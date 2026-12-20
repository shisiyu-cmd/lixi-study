"""Safe SQLite online backup utility (run before schema migrations or upgrades).

Usage:
    python scripts/backup_db.py [--db PATH] [--out-dir DIR]
"""

from __future__ import annotations

import argparse
import os
import secrets
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings


def _reserve_unique_path(out_dir: Path, stem: str) -> Path:
    """Atomically reserve a unique backup filename so same-second calls never overwrite."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for _ in range(32):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        candidate = out_dir / f"{stem}_{ts}_{secrets.token_hex(3)}.db"
        try:
            fd = os.open(str(candidate), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return candidate
        except FileExistsError:
            continue
    raise RuntimeError("无法分配唯一备份文件名")


def backup_sqlite(db_path: Path, out_dir: Path) -> Path:
    if not db_path.exists():
        raise FileNotFoundError(f"数据库文件不存在：{db_path}")
    target = _reserve_unique_path(out_dir, db_path.stem)
    try:
        with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(target)) as dst:
            src.backup(dst)
        with sqlite3.connect(str(target)) as check:
            result = check.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise RuntimeError(f"备份完整性校验失败：{result}")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="安全备份本地 SQLite 数据库")
    parser.add_argument("--db", type=Path, default=None, help="源 SQLite 文件路径（默认读取 DATABASE_URL）")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=settings.backend_root / "data" / "backups",
        help="备份输出目录",
    )
    args = parser.parse_args()
    db_path = args.db
    if db_path is None:
        url = settings.DATABASE_URL
        if not url.startswith("sqlite:///"):
            print("仅支持 SQLite 文件在线备份；PostgreSQL 请使用 pg_dump。", file=sys.stderr)
            return 2
        raw = Path(url.split(":///", 1)[1])
        db_path = raw if raw.is_absolute() else settings.backend_root / raw
    target = backup_sqlite(db_path, args.out_dir)
    print(f"备份成功并已通过 integrity_check：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
