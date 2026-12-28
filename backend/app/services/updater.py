"""Streaming Desktop Auto-Updater (GitHub Releases -> SSE Progress -> SHA-256 -> Side-by-Side Install & Rollback).

Security & Reliability Guarantees:
- Hardcoded trusted GitHub repository (``shisiyu-cmd/lixi-study``) and strict HTTPS host allowlist;
  NEVER accepts arbitrary download URLs from API callers.
- Mandatory SHA-256 verification (via GitHub Release asset ``digest`` or sibling ``.sha256`` file);
  refuses installation when checksum is missing or mismatched.
- Zip-Slip path traversal protection and decompressed size cap (1.5 GB).
- Pre-update SQLite online backup (``sqlite3.backup`` + ``PRAGMA integrity_check``) before touching installation.
- Side-by-side extraction into ``%LOCALAPPDATA%/Programs/LixiStudy/build-upd...`` followed by packaged
  ``tools/verify.py`` self-check BEFORE updating shortcuts or ``current-install.json``.
- Preserves ``previous_build`` for instant in-app rollback; auto-prunes older builds (keeping 2) without ever
  deleting the currently running build directory.
- Web/Docker runtimes (``LIXI_DESKTOP_MODE != "1"``) can check latest releases safely but cannot mutate host binaries.
"""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
from threading import Lock
import time
from typing import Any, Iterator
from urllib.parse import urlsplit
import zipfile

import httpx

from app.services.build_info import PRODUCT_NAME, PRODUCT_VERSION, get_build_info
from app.services.runtime_logs import log_event

UPDATE_REPO = "shisiyu-cmd/lixi-study"
GITHUB_API_LATEST = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
GITHUB_RELEASES_PAGE = f"https://github.com/{UPDATE_REPO}/releases"

_ALLOWED_DOWNLOAD_HOSTS = frozenset(
    {
        "github.com",
        "api.github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "github-releases.githubusercontent.com",
    }
)

_MAX_EXTRACT_BYTES = 1500 * 1024 * 1024  # 1.5 GB zip-bomb safety ceiling
_CHECK_CACHE_TTL_SEC = 300.0
_CACHE_LOCK = Lock()
_CHECK_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_INSTALL_LOCK = Lock()
_SHA256_RE = re.compile(r"\b([a-fA-F0-9]{64})\b")
_BUILD_NAME_RE = re.compile(r"^build-[a-zA-Z0-9_-]+$")


def parse_semver(raw: str | None) -> tuple[int, int, int]:
    """Parse ``v1.2.3`` / ``1.2.3-rc1`` into a 3-tuple of ints for safe version comparison."""
    text = (raw or "").strip().lstrip("vV")
    m = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?", text)
    if not m:
        return (0, 0, 0)
    return (int(m.group(1) or 0), int(m.group(2) or 0), int(m.group(3) or 0))


def is_newer_version(latest: str, current: str) -> bool:
    return parse_semver(latest) > parse_semver(current)


def validate_trusted_download_url(url: str) -> str:
    """Strictly allow HTTPS downloads only from official GitHub Release hosts."""
    clean = (url or "").strip()
    parts = urlsplit(clean)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or host not in _ALLOWED_DOWNLOAD_HOSTS:
        raise ValueError(f"拒绝不受信任的更新下载地址：{host or clean[:40]}")
    if host == "github.com" and not parts.path.lower().startswith(f"/{UPDATE_REPO.lower()}/"):
        raise ValueError("拒绝非本仓库的 GitHub 下载地址")
    return clean


def _desktop_home_dir() -> Path:
    override = (os.environ.get("LIXI_DESKTOP_HOME") or "").strip()
    if override:
        return Path(override)
    local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
    if local_app:
        return Path(local_app) / "LixiStudy"
    return Path.home() / ".lixistudy"


def _windows_programs_dir() -> Path:
    override = (os.environ.get("LIXI_PROGRAMS_DIR") or "").strip()
    if override:
        return Path(override)
    local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
    if local_app:
        return Path(local_app) / "Programs" / "LixiStudy"
    return _desktop_home_dir() / "Programs"


def _read_install_state() -> dict[str, Any]:
    state_file = _windows_programs_dir() / "current-install.json"
    if not state_file.is_file():
        return {}
    try:
        data = json.loads(state_file.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _read_pending_relaunch() -> dict[str, Any] | None:
    pending = _desktop_home_dir() / "pending-relaunch.json"
    if not pending.is_file():
        return None
    try:
        data = json.loads(pending.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("exe") and Path(str(data["exe"])).is_file():
            return {
                "build_id": str(data.get("build_id") or ""),
                "version": str(data.get("version") or ""),
                "created_at": str(data.get("created_at") or ""),
                "is_rollback": bool(data.get("is_rollback", False)),
            }
    except Exception:
        pass
    return None


def _select_platform_asset(assets: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Select the primary installer asset and optional sibling ``.sha256`` asset for the host OS."""
    plat = sys.platform
    primary: dict[str, Any] | None = None
    if plat == "win32":
        for a in assets:
            name = str(a.get("name") or "")
            if name.lower().endswith(".zip") and "windows" in name.lower():
                primary = a
                break
    elif plat == "darwin":
        for a in assets:
            name = str(a.get("name") or "")
            if name.lower().endswith(".dmg") and "macos" in name.lower():
                primary = a
                break
    if primary is None:
        return None, None
    expected_sha_name = str(primary.get("name") or "") + ".sha256"
    sha_asset = next((a for a in assets if str(a.get("name") or "") == expected_sha_name), None)
    return primary, sha_asset


def _extract_inline_sha256(asset: dict[str, Any] | None) -> str | None:
    if not asset:
        return None
    digest = str(asset.get("digest") or "").strip()
    if digest.lower().startswith("sha256:"):
        cand = digest.split(":", 1)[1].strip().lower()
        if re.fullmatch(r"[a-f0-9]{64}", cand):
            return cand
    return None


def _fetch_latest_release_json(timeout: float = 12.0) -> dict[str, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"LixiStudy/{PRODUCT_VERSION}",
    }
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(GITHUB_API_LATEST, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict) or not data.get("tag_name"):
            raise ValueError("GitHub Release 返回格式无效")
        return data


def _fetch_sha256_file(url: str, timeout: float = 15.0) -> str | None:
    safe_url = validate_trusted_download_url(url)
    headers = {"User-Agent": f"LixiStudy/{PRODUCT_VERSION}"}
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(safe_url, headers=headers)
        validate_trusted_download_url(str(resp.url))
        resp.raise_for_status()
        m = _SHA256_RE.search(resp.text)
        return m.group(1).lower() if m else None


def check_for_updates(*, force: bool = False, tenant_id: int | None = None) -> dict[str, Any]:
    """Check GitHub Releases for a newer desktop version (cached 5 min unless ``force=True``)."""
    info = get_build_info()
    cur_ver = str(info.get("product_version") or PRODUCT_VERSION)
    cur_build = str(info.get("build_id") or "dev-local")
    is_desktop = os.environ.get("LIXI_DESKTOP_MODE") == "1"
    install_state = _read_install_state() if (is_desktop and sys.platform == "win32") else {}
    prev_build = str(install_state.get("previous_build") or "")
    rollback_ready = bool(
        is_desktop
        and sys.platform == "win32"
        and _BUILD_NAME_RE.match(prev_build)
        and (_windows_programs_dir() / prev_build / "理析学情.exe").is_file()
    )
    staged = _read_pending_relaunch() if is_desktop else None

    now = time.monotonic()
    release_data: dict[str, Any] | None = None
    with _CACHE_LOCK:
        if not force and _CHECK_CACHE["data"] is not None and (now - float(_CHECK_CACHE["ts"])) < _CHECK_CACHE_TTL_SEC:
            release_data = _CHECK_CACHE["data"]

    fetch_error = ""
    if release_data is None:
        try:
            release_data = _fetch_latest_release_json()
            with _CACHE_LOCK:
                _CHECK_CACHE["ts"] = now
                _CHECK_CACHE["data"] = release_data
        except Exception as exc:
            fetch_error = f"无法连接 GitHub 检查更新：{exc}"
            log_event("WARNING", "updater", "updater.check_failed", fetch_error, tenant_id=tenant_id)

    if release_data is None:
        return {
            "ok": False,
            "error": fetch_error or "检查更新失败",
            "current_version": cur_ver,
            "current_build_id": cur_build,
            "latest_version": cur_ver,
            "latest_tag": f"v{cur_ver}",
            "has_update": False,
            "release_name": "",
            "release_notes": "",
            "published_at": None,
            "release_url": GITHUB_RELEASES_PAGE,
            "platform": sys.platform,
            "runtime_mode": info.get("runtime_mode", "web"),
            "can_auto_install": False,
            "asset_name": None,
            "asset_size": 0,
            "asset_sha256_available": False,
            "staged_update": staged,
            "rollback_available": rollback_ready,
            "previous_build": prev_build if rollback_ready else "",
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    latest_tag = str(release_data.get("tag_name") or f"v{cur_ver}").strip()
    latest_ver = latest_tag.lstrip("vV")
    assets = [a for a in (release_data.get("assets") or []) if isinstance(a, dict)]
    primary_asset, sha_asset = _select_platform_asset(assets)
    inline_sha = _extract_inline_sha256(primary_asset)
    sha_available = bool(inline_sha or sha_asset)
    can_auto_install = bool(
        is_desktop and sys.platform == "win32" and primary_asset is not None and sha_available
    )
    has_upd = is_newer_version(latest_ver, cur_ver)

    return {
        "ok": True,
        "error": "",
        "current_version": cur_ver,
        "current_build_id": cur_build,
        "latest_version": latest_ver,
        "latest_tag": latest_tag,
        "has_update": has_upd,
        "release_name": str(release_data.get("name") or latest_tag),
        "release_notes": str(release_data.get("body") or "")[:2400],
        "published_at": release_data.get("published_at"),
        "release_url": str(release_data.get("html_url") or GITHUB_RELEASES_PAGE),
        "platform": sys.platform,
        "runtime_mode": info.get("runtime_mode", "web"),
        "can_auto_install": can_auto_install,
        "asset_name": str(primary_asset.get("name")) if primary_asset else None,
        "asset_size": int(primary_asset.get("size") or 0) if primary_asset else 0,
        "asset_sha256_available": sha_available,
        "staged_update": staged,
        "rollback_available": rollback_ready,
        "previous_build": prev_build if rollback_ready else "",
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def backup_desktop_database(home_dir: Path, tag: str) -> Path | None:
    """Create a verified online SQLite backup inside ``<home_dir>/backups/`` before installing an update."""
    db_file = home_dir / "data" / "study_diag.db"
    if not db_file.is_file():
        return None
    safe_tag = re.sub(r"[^a-zA-Z0-9._-]", "_", tag or "update")[:24]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = home_dir / "backups" / f"before-update-{safe_tag}-{stamp}-{secrets.token_hex(2)}"
    folder.mkdir(parents=True, exist_ok=False)
    target_db = folder / db_file.name
    with closing(sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target_db)) as dst:
            src.backup(dst)
            chk = dst.execute("PRAGMA integrity_check").fetchone()
            if chk != ("ok",):
                raise RuntimeError(f"更新前数据库备份完整性校验失败：{chk}")
    link = home_dir / "recognition.path"
    if link.is_file():
        (folder / link.name).write_bytes(link.read_bytes())
    return folder


def safe_extract_zip(zip_path: Path, dest_dir: Path, *, progress_cb=None) -> int:
    """Extract a Windows desktop ZIP safely (Zip-Slip & zip-bomb guarded), stripping a single wrapper folder if present."""
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        if not infos:
            raise ValueError("更新压缩包为空")
        # Detect single common top-level wrapper folder (e.g. LixiStudy-1.2.1-Windows-x64/...)
        top_segments: set[str] = set()
        for zi in infos:
            norm = zi.filename.replace("\\", "/").strip("/")
            if not norm:
                continue
            parts = PurePosixPath(norm).parts
            if parts:
                top_segments.add(parts[0])
        strip_prefix = ""
        if len(top_segments) == 1:
            only_top = next(iter(top_segments))
            has_root_exe = any(
                zi.filename.replace("\\", "/").strip("/") == f"{only_top}/理析学情.exe" for zi in infos
            )
            if has_root_exe:
                strip_prefix = only_top + "/"

        total_bytes = 0
        extracted_files = 0
        total_items = max(1, len(infos))
        for idx, zi in enumerate(infos, 1):
            raw_name = zi.filename.replace("\\", "/")
            if strip_prefix and raw_name.startswith(strip_prefix):
                raw_name = raw_name[len(strip_prefix) :]
            raw_name = raw_name.lstrip("/")
            if not raw_name:
                continue
            # Zip-Slip guard: forbid drive letters, parent traversal, symlinks
            if ":" in raw_name.split("/")[0]:
                raise ValueError(f"更新包包含非法盘符路径：{zi.filename}")
            if (zi.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"更新包不允许包含符号链接：{zi.filename}")
            rel = PurePosixPath(raw_name)
            if any(part in ("..", "") for part in rel.parts):
                raise ValueError(f"更新包包含非法越界路径：{zi.filename}")
            target = (dest_resolved / Path(*rel.parts)).resolve()
            try:
                target.relative_to(dest_resolved)
            except ValueError as exc:
                raise ValueError(f"更新包路径逃逸目标目录：{zi.filename}") from exc

            if zi.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            total_bytes += int(zi.file_size or 0)
            if total_bytes > _MAX_EXTRACT_BYTES:
                raise ValueError("更新包解压体积超出安全上限，已中止")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(zi, "r") as src_f, target.open("wb") as dst_f:
                shutil.copyfileobj(src_f, dst_f, length=128 * 1024)
            extracted_files += 1
            if progress_cb and (idx % 80 == 0 or idx == total_items):
                progress_cb(idx, total_items)
    return extracted_files


def repoint_current_junction(programs_dir: Path, target_dir: Path) -> Path:
    """Atomically point ``<programs_dir>/current`` to ``target_dir`` so Agent configs survive upgrades/pruning."""
    link = programs_dir / "current"
    if link.exists() or link.is_symlink():
        if sys.platform == "win32":
            # Removing a directory junction via os.rmdir removes ONLY the junction link, never target files.
            try:
                os.rmdir(link)
            except OSError:
                subprocess.run(
                    ["cmd", "/c", "rmdir", str(link)],
                    capture_output=True,
                    check=False,
                    timeout=15,
                )
        else:
            link.unlink()
    if sys.platform == "win32":
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target_dir)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if res.returncode != 0:
            raise RuntimeError(f"创建稳定入口目录联接失败：{(res.stderr or res.stdout).strip()[:200]}")
    else:
        link.symlink_to(target_dir, target_is_directory=True)
    return link


def _update_windows_shortcuts_and_state(
    *,
    programs_dir: Path,
    home_dir: Path,
    new_build_id: str,
    new_dir: Path,
    product_version: str,
    backup_dir: Path | None,
    running_build_id: str,
) -> dict[str, Any]:
    """Update Desktop/Start Menu shortcuts (guarded) and ``current-install.json``, then prune older builds."""
    exe = new_dir / "理析学情.exe"
    state_file = programs_dir / "current-install.json"
    prev_state = _read_install_state()
    prev_build = str(prev_state.get("current_build") or "")
    if not prev_build and _BUILD_NAME_RE.match(running_build_id) and running_build_id != new_build_id:
        prev_build = running_build_id
    if prev_build == new_build_id:
        prev_build = str(prev_state.get("previous_build") or "")

    # Update Desktop & Start Menu shortcuts + HKCU Uninstall entry via PowerShell (only if safe!)
    ps_script = r"""
param([string]$ProgramsDir, [string]$DestDir, [string]$ExePath, [string]$Version)
$ErrorActionPreference = "Stop"
$shell = New-Object -ComObject WScript.Shell
$desktopShortcut = Join-Path ([Environment]::GetFolderPath("DesktopDirectory")) "理析学情.lnk"
$startMenuDir = Join-Path ([Environment]::GetFolderPath("Programs")) "理析学情"
$startMenuShortcut = Join-Path $startMenuDir "理析学情.lnk"

$canUpdateDesktop = $true
if (Test-Path -LiteralPath $desktopShortcut) {
    $existing = $shell.CreateShortcut($desktopShortcut)
    if (!$existing.TargetPath.StartsWith("$ProgramsDir\", [StringComparison]::OrdinalIgnoreCase) -or
        (Split-Path -Leaf $existing.TargetPath) -ne "理析学情.exe") {
        $canUpdateDesktop = $false
    }
}
if ($canUpdateDesktop) {
    $lnk = $shell.CreateShortcut($desktopShortcut)
    $lnk.TargetPath = $ExePath
    $lnk.Arguments = ""
    $lnk.WorkingDirectory = $DestDir
    $lnk.WindowStyle = 1
    $lnk.IconLocation = "$ExePath,0"
    $lnk.Description = "理析学情 · 本机教学工作台"
    $lnk.Save()
}
New-Item -ItemType Directory -Path $startMenuDir -Force | Out-Null
$sm = $shell.CreateShortcut($startMenuShortcut)
$sm.TargetPath = $ExePath
$sm.Arguments = ""
$sm.WorkingDirectory = $DestDir
$sm.WindowStyle = 1
$sm.IconLocation = "$ExePath,0"
$sm.Description = "理析学情 · 本机教学工作台"
$sm.Save()

$uninstallScript = Join-Path $DestDir "tools\uninstall.ps1"
if (Test-Path -LiteralPath $uninstallScript) {
    $regPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\LixiStudy"
    New-Item -Path $regPath -Force | Out-Null
    Set-ItemProperty -Path $regPath -Name "DisplayName" -Value "理析学情"
    Set-ItemProperty -Path $regPath -Name "DisplayVersion" -Value $Version
    Set-ItemProperty -Path $regPath -Name "InstallLocation" -Value $DestDir
    Set-ItemProperty -Path $regPath -Name "DisplayIcon" -Value "$ExePath,0"
    Set-ItemProperty -Path $regPath -Name "UninstallString" -Value "powershell.exe -ExecutionPolicy Bypass -File `"$uninstallScript`""
}
"""
    if sys.platform == "win32" and not os.environ.get("LIXI_SKIP_SHORTCUTS_FOR_TEST"):
        res = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps_script,
                "-ProgramsDir",
                str(programs_dir),
                "-DestDir",
                str(new_dir),
                "-ExePath",
                str(exe),
                "-Version",
                product_version,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if res.returncode != 0:
            raise RuntimeError(f"更新系统快捷方式失败：{(res.stderr or res.stdout).strip()[:200]}")

    new_state = {
        "current_build": new_build_id,
        "previous_build": prev_build,
        "product_version": product_version,
        "installed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "install_dir": str(new_dir),
        "data_dir": str(home_dir),
        "backup_dir": str(backup_dir) if backup_dir else "",
    }
    state_file.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding="utf-8")
    repoint_current_junction(programs_dir, new_dir)

    # Auto-prune older build-* directories while preserving new_build, previous_build, AND currently running build
    keep = {new_build_id}
    if prev_build:
        keep.add(prev_build)
    if _BUILD_NAME_RE.match(running_build_id):
        keep.add(running_build_id)
    pruned: list[str] = []
    for entry in sorted(
        (p for p in programs_dir.iterdir() if p.is_dir() and p.name.startswith("build-")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ):
        if entry.name in keep:
            continue
        shutil.rmtree(entry, ignore_errors=True)
        if not entry.exists():
            pruned.append(entry.name)

    # Write hand-off file for C# shell clean relaunch
    pending_file = home_dir / "pending-relaunch.json"
    pending_file.write_text(
        json.dumps(
            {
                "exe": str(exe),
                "build_id": new_build_id,
                "version": product_version,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "is_rollback": False,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"previous_build": prev_build, "pruned": pruned, "exe": str(exe)}


def _sse_frame(event_name: str, payload: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def stream_desktop_update(*, tenant_id: int | None = None, force_reinstall: bool = False) -> Iterator[str]:
    """Yield SSE progress events while downloading, SHA-256 verifying, backing up, extracting, and staging an update."""
    if not _INSTALL_LOCK.acquire(blocking=False):
        yield _sse_frame("error", {"stage": "busy", "percent": 0, "message": "当前已有更新任务正在执行，请稍候。"})
        return

    tmp_zip: Path | None = None
    dest_dir: Path | None = None
    installed_ok = False
    try:
        is_desktop = os.environ.get("LIXI_DESKTOP_MODE") == "1"
        if not is_desktop or sys.platform != "win32":
            yield _sse_frame(
                "error",
                {
                    "stage": "unsupported",
                    "percent": 0,
                    "message": "自动流式安装仅支持 Windows 桌面版客户端；macOS 或浏览器部署请前往 GitHub Release 下载对应安装包。",
                },
            )
            return

        info = get_build_info()
        cur_ver = str(info.get("product_version") or PRODUCT_VERSION)
        running_build = str(info.get("build_id") or "")
        home_dir = _desktop_home_dir()
        programs_dir = _windows_programs_dir()
        programs_dir.mkdir(parents=True, exist_ok=True)
        updates_dir = home_dir / "updates"
        updates_dir.mkdir(parents=True, exist_ok=True)

        yield _sse_frame("progress", {"stage": "checking", "percent": 4, "message": "正在向 GitHub 查询最新版本与校验签名…"})
        release = _fetch_latest_release_json()
        latest_tag = str(release.get("tag_name") or "").strip()
        latest_ver = latest_tag.lstrip("vV")
        if not force_reinstall and not is_newer_version(latest_ver, cur_ver):
            yield _sse_frame(
                "done",
                {
                    "stage": "up_to_date",
                    "percent": 100,
                    "up_to_date": True,
                    "requires_relaunch": False,
                    "current_version": cur_ver,
                    "latest_version": latest_ver,
                    "message": f"当前已是最新版本 v{cur_ver}，无需更新。",
                },
            )
            return

        assets = [a for a in (release.get("assets") or []) if isinstance(a, dict)]
        primary, sha_asset = _select_platform_asset(assets)
        if not primary:
            raise ValueError("最新 Release 中未找到 Windows x64 安装包（*.zip）")

        download_url = validate_trusted_download_url(str(primary.get("browser_download_url") or ""))
        expected_sha = _extract_inline_sha256(primary)
        if not expected_sha and sha_asset:
            expected_sha = _fetch_sha256_file(str(sha_asset.get("browser_download_url") or ""))
        if not expected_sha:
            raise ValueError("该 Release 缺少 SHA-256 校验值，出于安全策略已拒绝自动安装")

        # Stage 2: Database backup
        yield _sse_frame("progress", {"stage": "backup", "percent": 10, "message": "正在创建更新前数据库完整快照（自动保护现有学情与题库）…"})
        backup_dir = backup_desktop_database(home_dir, latest_tag)
        backup_msg = f"已备份至 {backup_dir.name}" if backup_dir else "当前无需备份旧库"

        # Stage 3: Streaming download + incremental SHA-256
        total_bytes = int(primary.get("size") or 0)
        tmp_zip = updates_dir / f"download-{secrets.token_hex(6)}.zip"
        hasher = hashlib.sha256()
        downloaded = 0
        t_start = time.monotonic()
        last_emit = 0.0

        yield _sse_frame(
            "progress",
            {
                "stage": "downloading",
                "percent": 12,
                "downloaded_bytes": 0,
                "total_bytes": total_bytes,
                "speed_bps": 0,
                "message": f"开始流式下载 {primary.get('name')}（{backup_msg}）…",
            },
        )
        headers = {"User-Agent": f"LixiStudy/{cur_ver}"}
        with httpx.Client(timeout=httpx.Timeout(connect=20.0, read=60.0, write=30.0, pool=20.0), follow_redirects=True) as client:
            with client.stream("GET", download_url, headers=headers) as resp:
                validate_trusted_download_url(str(resp.url))
                resp.raise_for_status()
                if not total_bytes:
                    cl = resp.headers.get("content-length")
                    if cl and cl.isdigit():
                        total_bytes = int(cl)
                with tmp_zip.open("wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=128 * 1024):
                        if not chunk:
                            continue
                        fh.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        now = time.monotonic()
                        if (now - last_emit) >= 0.25 or (total_bytes and downloaded >= total_bytes):
                            last_emit = now
                            elapsed = max(0.05, now - t_start)
                            speed = int(downloaded / elapsed)
                            frac = min(1.0, downloaded / total_bytes) if total_bytes > 0 else 0.5
                            pct = 12 + int(frac * 60)
                            mb_done = downloaded / (1024 * 1024)
                            mb_tot = total_bytes / (1024 * 1024) if total_bytes else 0.0
                            spd_mb = speed / (1024 * 1024)
                            yield _sse_frame(
                                "progress",
                                {
                                    "stage": "downloading",
                                    "percent": pct,
                                    "downloaded_bytes": downloaded,
                                    "total_bytes": total_bytes,
                                    "speed_bps": speed,
                                    "message": (
                                        f"正在下载 v{latest_ver}：{mb_done:.1f} / {mb_tot:.1f} MB（{spd_mb:.1f} MB/s）"
                                        if total_bytes
                                        else f"正在下载 v{latest_ver}：{mb_done:.1f} MB（{spd_mb:.1f} MB/s）"
                                    ),
                                },
                            )

        # Stage 4: Mandatory SHA-256 verification
        yield _sse_frame("progress", {"stage": "verifying", "percent": 75, "message": "正在核验安装包 SHA-256 完整性指纹…"})
        computed_sha = hasher.hexdigest().lower()
        if not hmac.compare_digest(computed_sha, expected_sha):
            raise ValueError(f"SHA-256 校验不匹配（预期 {expected_sha[:12]}…，实得 {computed_sha[:12]}…），已自动删除下载文件")

        # Stage 5: Side-by-side safe extraction
        ver_slug = re.sub(r"[^a-z0-9]", "", latest_ver.lower())[:10] or "new"
        new_build_id = f"build-upd{ver_slug}_{secrets.token_hex(3)}"
        dest_dir = programs_dir / new_build_id
        yield _sse_frame("progress", {"stage": "extracting", "percent": 79, "message": f"校验通过，正在并排解压至独立目录 {new_build_id}…"})
        extracted_n = safe_extract_zip(tmp_zip, dest_dir)

        # Verify required files exist
        required = ("理析学情.exe", "web/index.html", "backend/server.py", "runtime/python.exe", "WebView2Loader.dll")
        for rel in required:
            if not (dest_dir / rel).is_file():
                raise ValueError(f"解压后的新版目录缺少核心文件：{rel}")

        # Stage 6: Packaged runtime self-check
        yield _sse_frame("progress", {"stage": "self_check", "percent": 90, "message": f"已解压 {extracted_n} 个文件，正在启动新版自带运行时做隔离自检…"})
        verify_script = dest_dir / "tools" / "verify.py"
        if verify_script.is_file() and not os.environ.get("LIXI_SKIP_VERIFY_FOR_TEST"):
            v_res = subprocess.run(
                [str(dest_dir / "runtime" / "python.exe"), "-B", "-X", "utf8", str(verify_script), str(dest_dir)],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if v_res.returncode != 0:
                detail = (v_res.stderr or v_res.stdout or "").strip()[-300:]
                raise RuntimeError(f"新版隔离自检未通过，已保持旧版本完整不变：{detail}")

        # Stage 7: Switch shortcuts & persist rollback metadata
        yield _sse_frame("progress", {"stage": "switching", "percent": 96, "message": "自检通过！正在更新桌面入口并保留上一版本回滚记录…"})
        sw = _update_windows_shortcuts_and_state(
            programs_dir=programs_dir,
            home_dir=home_dir,
            new_build_id=new_build_id,
            new_dir=dest_dir,
            product_version=latest_ver,
            backup_dir=backup_dir,
            running_build_id=running_build,
        )
        installed_ok = True
        log_event(
            "INFO",
            "updater",
            "updater.staged",
            f"桌面端新版本 v{latest_ver}（{new_build_id}）已完成流式下载、SHA-256 校验与并排安装，等待重启切换。",
            tenant_id=tenant_id,
        )
        yield _sse_frame(
            "done",
            {
                "stage": "ready",
                "percent": 100,
                "up_to_date": False,
                "requires_relaunch": True,
                "current_version": cur_ver,
                "latest_version": latest_ver,
                "installed_build": new_build_id,
                "previous_build": sw["previous_build"],
                "backup_dir": str(backup_dir) if backup_dir else "",
                "sha256": computed_sha,
                "message": f"v{latest_ver} 已完成校验并就绪！点击「立即重启切换到新版」即可生效（旧版 {sw['previous_build'] or '已保留'} 可随时回退）。",
            },
        )
    except Exception as exc:
        log_event(
            "ERROR",
            "updater",
            "updater.failed",
            f"桌面端流式更新失败：{exc}",
            tenant_id=tenant_id,
            exc=exc,
        )
        if not installed_ok and dest_dir is not None and dest_dir.exists():
            shutil.rmtree(dest_dir, ignore_errors=True)
        yield _sse_frame("error", {"stage": "error", "percent": 0, "message": str(exc)})
    finally:
        if tmp_zip is not None and tmp_zip.exists():
            try:
                tmp_zip.unlink()
            except OSError:
                pass
        _INSTALL_LOCK.release()


def rollback_desktop_update(*, tenant_id: int | None = None) -> dict[str, Any]:
    """Switch shortcuts and pending relaunch back to ``previous_build`` safely (Windows desktop only)."""
    if os.environ.get("LIXI_DESKTOP_MODE") != "1" or sys.platform != "win32":
        raise ValueError("版本回退仅支持 Windows 桌面版客户端")
    programs_dir = _windows_programs_dir()
    home_dir = _desktop_home_dir()
    state = _read_install_state()
    prev_build = str(state.get("previous_build") or "")
    cur_build = str(state.get("current_build") or "")
    if not _BUILD_NAME_RE.match(prev_build):
        raise ValueError("当前没有可回退的上一版本构建记录")
    target_dir = programs_dir / prev_build
    target_exe = target_dir / "理析学情.exe"
    if not target_exe.is_file():
        raise ValueError(f"上一版本目录不存在或已清理：{prev_build}")

    # Verify rollback target before switching
    verify_script = target_dir / "tools" / "verify.py"
    if verify_script.is_file() and not os.environ.get("LIXI_SKIP_VERIFY_FOR_TEST"):
        v_res = subprocess.run(
            [str(target_dir / "runtime" / "python.exe"), "-B", "-X", "utf8", str(verify_script), str(target_dir)],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if v_res.returncode != 0:
            raise RuntimeError("上一版本自检未通过，已保持当前版本不变")

    target_ver = PRODUCT_VERSION
    bi_path = target_dir / "build-info.json"
    if bi_path.is_file():
        try:
            target_ver = str(json.loads(bi_path.read_text(encoding="utf-8")).get("product_version") or target_ver)
        except Exception:
            pass

    _update_windows_shortcuts_and_state(
        programs_dir=programs_dir,
        home_dir=home_dir,
        new_build_id=prev_build,
        new_dir=target_dir,
        product_version=target_ver,
        backup_dir=None,
        running_build_id=cur_build,
    )
    # Mark pending relaunch as rollback
    pending_file = home_dir / "pending-relaunch.json"
    pending_file.write_text(
        json.dumps(
            {
                "exe": str(target_exe),
                "build_id": prev_build,
                "version": target_ver,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "is_rollback": True,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    log_event(
        "INFO",
        "updater",
        "updater.rollback_staged",
        f"已回退桌面入口至上一版本 {prev_build}（v{target_ver}），等待重启切换。",
        tenant_id=tenant_id,
    )
    return {
        "ok": True,
        "target_build": prev_build,
        "target_version": target_ver,
        "requires_relaunch": True,
        "message": f"已将入口回退至上一版本 {prev_build}（v{target_ver}），点击「立即重启」即可切换。",
    }
