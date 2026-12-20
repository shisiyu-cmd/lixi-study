"""Single-source build, schema, question-bank, and desktop feature metadata."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

PRODUCT_NAME = "理析学情"
PRODUCT_VERSION = "1.1.0"
SCHEMA_VERSION = 2

DEFAULT_FEATURES: dict[str, bool] = {
    "desktopCommands": True,
    "workspaceTabs": True,
    "taskCenter": True,
    "presentationWindow": True,
}


def _repo_or_package_root() -> Path:
    # backend/app/services/build_info.py -> backend/ -> root
    return Path(__file__).resolve().parents[2]


def _compute_question_bank_signature() -> dict[str, Any]:
    bank_dir = Path(__file__).resolve().parents[1] / "seeds" / "open_bank"
    if not bank_dir.is_dir():
        return {"version": "unknown", "pack_count": 0}
    packs = sorted(bank_dir.glob("*.jsonl.gz"))
    digest = hashlib.sha256()
    for p in packs:
        st = p.stat()
        digest.update(f"{p.name}:{st.st_size};".encode("utf-8"))
    return {
        "version": f"pack-{len(packs)}-{digest.hexdigest()[:8]}",
        "pack_count": len(packs),
    }


def _detect_git_meta() -> tuple[str, bool]:
    root = _repo_or_package_root().parent
    try:
        rev = (
            subprocess.check_output(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=root,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            .decode("utf-8", errors="ignore")
            .strip()
        )
        dirty_out = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=root,
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).decode("utf-8", errors="ignore")
        return rev or "unknown", bool(dirty_out.strip())
    except Exception:
        return "unknown", False


def _find_build_info_file() -> Path | None:
    backend_dir = _repo_or_package_root()
    candidates = [
        backend_dir / "build-info.json",
        backend_dir.parent / "build-info.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


@lru_cache(maxsize=1)
def get_build_info() -> dict[str, Any]:
    """Return safe non-sensitive build/version metadata (never includes paths or secrets)."""
    runtime_mode = "desktop" if os.environ.get("LIXI_DESKTOP_MODE") == "1" else "web"
    bank = _compute_question_bank_signature()
    info_file = _find_build_info_file()
    if info_file is not None:
        try:
            raw = json.loads(info_file.read_text(encoding="utf-8"))
            features = dict(DEFAULT_FEATURES)
            if isinstance(raw.get("features"), dict):
                for k in DEFAULT_FEATURES:
                    if k in raw["features"]:
                        features[k] = bool(raw["features"][k])
            return {
                "product_name": str(raw.get("product_name") or PRODUCT_NAME),
                "product_version": str(raw.get("product_version") or PRODUCT_VERSION),
                "build_id": str(raw.get("build_id") or "packaged"),
                "git_rev": str(raw.get("git_rev") or "unknown"),
                "git_dirty": bool(raw.get("git_dirty", False)),
                "built_at": str(raw.get("built_at") or ""),
                "schema_version": int(raw.get("schema_version") or SCHEMA_VERSION),
                "question_bank_version": str(raw.get("question_bank_version") or bank["version"]),
                "question_bank_packs": int(raw.get("question_bank_packs") or bank["pack_count"]),
                "runtime_mode": runtime_mode,
                "features": features,
            }
        except Exception:
            pass

    git_rev, git_dirty = _detect_git_meta()
    return {
        "product_name": PRODUCT_NAME,
        "product_version": PRODUCT_VERSION,
        "build_id": "dev-local",
        "git_rev": git_rev,
        "git_dirty": git_dirty,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "schema_version": SCHEMA_VERSION,
        "question_bank_version": bank["version"],
        "question_bank_packs": bank["pack_count"],
        "runtime_mode": runtime_mode,
        "features": dict(DEFAULT_FEATURES),
    }
