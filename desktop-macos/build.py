"""Build a self-contained macOS .app bundle and .dmg installer for 理析学情 (LixiStudy)."""

from __future__ import annotations

import argparse
import compileall
import hashlib
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
OUT = ROOT / "output" / "desktop-macos"
PRODUCT_NAME = "理析学情"
APP_BUNDLE_NAME = "理析学情.app"
EXECUTABLE_NAME = "LixiStudy"
BUNDLE_ID = "com.lixistudy.desktop"
PRODUCT_VERSION = "1.2.6"
SCHEMA_VERSION = 10

STANDALONE_PYTHONS: dict[str, tuple[str, str]] = {
    "arm64": (
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
        "cpython-3.13.18%2B20261215-aarch64-apple-darwin-install_only_stripped.tar.gz",
        "d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8",
    ),
    "x86_64": (
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
        "cpython-3.13.18%2B20261215-x86_64-apple-darwin-install_only_stripped.tar.gz",
        "f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0",
    ),
}


def run(cmd: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def detect_arch(override: str | None = None) -> str:
    raw = (override or platform.machine()).lower()
    if raw in ("arm64", "aarch64"):
        return "arm64"
    if raw in ("x86_64", "amd64"):
        return "x86_64"
    raise SystemExit(f"Unsupported macOS architecture: {raw}")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_standalone_python(arch: str, custom_tarball: Path | None = None) -> Path:
    if custom_tarball is not None:
        if not custom_tarball.is_file():
            raise SystemExit(f"Python tarball not found: {custom_tarball}")
        return custom_tarball

    url, expected_sha = STANDALONE_PYTHONS[arch]
    cache_dir = OUT / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    tar_path = cache_dir / f"python-3.13.18-macos-{arch}.tar.gz"
    if tar_path.is_file() and sha256_file(tar_path) == expected_sha:
        return tar_path

    print(f"Downloading relocatable CPython 3.13 for macOS ({arch})...", flush=True)
    tmp_path = tar_path.with_suffix(".tmp")
    with urllib.request.urlopen(url, timeout=300) as resp, tmp_path.open("wb") as out:
        shutil.copyfileobj(resp, out)
    actual = sha256_file(tmp_path)
    if actual != expected_sha:
        tmp_path.unlink(missing_ok=True)
        raise SystemExit(f"Standalone Python SHA-256 mismatch: expected {expected_sha}, got {actual}")
    tmp_path.replace(tar_path)
    return tar_path


def build_runtime(resources_dir: Path, arch: str, custom_tarball: Path | None = None) -> None:
    tar_path = ensure_standalone_python(arch, custom_tarball)
    runtime_dir = resources_dir / "runtime"
    if runtime_dir.exists():
        shutil.rmtree(runtime_dir)

    with tempfile.TemporaryDirectory() as td:
        tmp_extract = Path(td)
        with tarfile.open(tar_path, "r:gz") as tf:
            if sys.version_info >= (3, 12):
                tf.extractall(tmp_extract, filter="data")
            else:
                tf.extractall(tmp_extract)
        extracted_py = tmp_extract / "python"
        if not extracted_py.is_dir():
            raise SystemExit("Unexpected python-build-standalone archive layout (missing 'python/' root)")
        shutil.move(str(extracted_py), str(runtime_dir))

    py_bin = runtime_dir / "bin" / "python3"
    if not py_bin.is_file():
        raise SystemExit(f"Missing standalone python binary: {py_bin}")

    # Install production backend requirements directly into the relocatable runtime (skip pytest* dev packages).
    req_lines = [
        line.strip()
        for line in (ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#") and not line.strip().lower().startswith("pytest")
    ]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as rf:
        rf.write("\n".join(req_lines) + "\n")
        req_file = Path(rf.name)

    try:
        run(
            [
                str(py_bin),
                "-m",
                "pip",
                "install",
                "--no-cache-dir",
                "--disable-pip-version-check",
                "-r",
                str(req_file),
            ]
        )
    finally:
        req_file.unlink(missing_ok=True)

    # Prune caches, tests, pip, and unneeded GUI modules to keep the .app lean.
    site_pkgs = next((runtime_dir / "lib").glob("python3.*/site-packages"))
    for pattern in ("pip", "pip-*.dist-info", "tests", "_pytest", "pytest*", "ruff*", "idlelib", "tkinter", "turtledemo"):
        for match in list(site_pkgs.glob(pattern)) + list(site_pkgs.parent.glob(pattern)):
            if match.is_dir():
                shutil.rmtree(match, ignore_errors=True)
            else:
                match.unlink(missing_ok=True)
    for pycache in runtime_dir.rglob("__pycache__"):
        shutil.rmtree(pycache, ignore_errors=True)
    for pyc in runtime_dir.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    # Verify core imports inside the packaged relocatable runtime.
    run(
        [
            str(py_bin),
            "-B",
            "-c",
            "import fastapi, uvicorn, sqlalchemy, docx, typst, sympy, pint, cv2, ortools, qrcode, openpyxl, zxingcpp, pypdfium2, PIL; print('RUNTIME_OK')",
        ]
    )


def build_frontend(resources_dir: Path) -> None:
    web_out = OUT / "web"
    if not (ROOT / "frontend" / "node_modules").is_dir():
        run(["npm", "--prefix", str(ROOT / "frontend"), "ci"])
    run(
        [
            "npm",
            "--prefix",
            str(ROOT / "frontend"),
            "run",
            "build",
            "--",
            "--mode",
            "desktop",
            "--outDir",
            str(web_out),
            "--emptyOutDir",
        ]
    )
    shutil.copytree(web_out, resources_dir / "web")


def copy_backend(resources_dir: Path) -> None:
    backend_dest = resources_dir / "backend"
    shutil.copytree(
        ROOT / "backend" / "app",
        backend_dest / "app",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    shutil.copyfile(ROOT / "desktop" / "server.py", backend_dest / "server.py")
    for script_name in ("backup_db.py", "audit_grading_evidence.py"):
        src_script = ROOT / "backend" / "scripts" / script_name
        if src_script.is_file():
            (backend_dest / "scripts").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src_script, backend_dest / "scripts" / script_name)
    bridge_src = ROOT / "agent-bridge"
    if bridge_src.is_dir():
        shutil.copytree(
            bridge_src,
            resources_dir / "agent-bridge",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )


def generate_build_info(resources_dir: Path, build_id: str, arch: str) -> dict:
    try:
        git_rev = (
            subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL, timeout=5)
            .decode("utf-8", errors="ignore")
            .strip()
            or "unknown"
        )
        dirty = bool(
            subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, stderr=subprocess.DEVNULL, timeout=5)
            .decode("utf-8", errors="ignore")
            .strip()
        )
    except Exception:
        git_rev, dirty = "unknown", False

    bank_dir = resources_dir / "backend" / "app" / "seeds" / "open_bank"
    packs = sorted(bank_dir.glob("*.jsonl.gz")) if bank_dir.is_dir() else []
    digest = hashlib.sha256()
    for p in packs:
        digest.update(f"{p.name}:{p.stat().st_size};".encode("utf-8"))

    info = {
        "product_name": PRODUCT_NAME,
        "product_version": PRODUCT_VERSION,
        "build_id": build_id,
        "platform": f"macos-{arch}",
        "git_rev": git_rev,
        "git_dirty": dirty,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "schema_version": SCHEMA_VERSION,
        "question_bank_version": f"pack-{len(packs)}-{digest.hexdigest()[:8]}",
        "question_bank_packs": len(packs),
        "features": {
            "desktopCommands": True,
            "workspaceTabs": True,
            "taskCenter": True,
            "presentationWindow": True,
        },
    }
    text = json.dumps(info, ensure_ascii=False, indent=2) + "\n"
    for dest in (
        resources_dir / "build-info.json",
        resources_dir / "backend" / "build-info.json",
        resources_dir / "web" / "build-info.json",
    ):
        dest.write_text(text, encoding="utf-8")
    return info


def build_icns(resources_dir: Path, runtime_python: Path) -> None:
    """Render macOS AppIcon.icns using the bundled Pillow + native macOS iconutil."""
    with tempfile.TemporaryDirectory() as td:
        iconset = Path(td) / "AppIcon.iconset"
        iconset.mkdir()
        script = "\n".join(
            [
                "from pathlib import Path",
                "from PIL import Image, ImageDraw",
                "art = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))",
                "d = ImageDraw.Draw(art)",
                "d.rounded_rectangle((72, 72, 952, 952), 204, fill='#087c6b')",
                "d.polygon([(204, 344), (484, 422), (484, 782), (204, 704)], fill='#ffffff')",
                "d.polygon([(820, 344), (540, 422), (540, 782), (820, 704)], fill='#acfae3')",
                "d.line([(268 + x, 326 - 108 * (1 - (x / 244 - 1) ** 2)) for x in range(489)], fill='#acfae3', width=26)",
                "d.ellipse((468, 174, 556, 262), fill='#ffffff')",
                f"out = Path({str(iconset)!r})",
                "for sz in (16, 32, 128, 256, 512):",
                "    art.resize((sz, sz), Image.Resampling.LANCZOS).save(out / f'icon_{sz}x{sz}.png')",
                "    art.resize((sz * 2, sz * 2), Image.Resampling.LANCZOS).save(out / f'icon_{sz}x{sz}@2x.png')",
            ]
        )
        run([str(runtime_python), "-B", "-c", script])
        run(["iconutil", "-c", "icns", str(iconset), "-o", str(resources_dir / "AppIcon.icns")])


def compile_swift_shell(app_dir: Path, arch: str) -> None:
    sources = sorted(str(p) for p in (SRC / "Sources").glob("*.swift"))
    if not sources:
        raise SystemExit("No Swift sources found under desktop-macos/Sources")
    bin_path = app_dir / "Contents" / "MacOS" / EXECUTABLE_NAME
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    target = f"{arch}-apple-macosx12.0"
    run(
        [
            "swiftc",
            "-swift-version",
            "5",
            "-O",
            "-target",
            target,
            "-framework",
            "AppKit",
            "-framework",
            "WebKit",
            "-framework",
            "Security",
            *sources,
            "-o",
            str(bin_path),
        ]
    )


def write_info_plist(app_dir: Path, build_info: dict) -> None:
    plist = {
        "CFBundleDevelopmentRegion": "zh_CN",
        "CFBundleDisplayName": PRODUCT_NAME,
        "CFBundleExecutable": EXECUTABLE_NAME,
        "CFBundleIconFile": "AppIcon",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": PRODUCT_NAME,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": build_info["product_version"],
        "CFBundleVersion": f"{build_info['product_version']}.{build_info['git_rev']}",
        "LSApplicationCategoryType": "public.app-category.education",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSPrincipalClass": "NSApplication",
        "NSAppTransportSecurity": {
            "NSAllowsLocalNetworking": True,
        },
    }
    plist_path = app_dir / "Contents" / "Info.plist"
    with plist_path.open("wb") as fh:
        plistlib.dump(plist, fh)


def codesign_app(app_dir: Path) -> None:
    run(["codesign", "--force", "--deep", "--sign", "-", str(app_dir)])
    run(["codesign", "--verify", "--strict", str(app_dir)])


def verify_packaged_app(resources_dir: Path) -> None:
    # Run desktop/verify.py using the packaged standalone runtime itself so zero host packages are required!
    py_bin = resources_dir / "runtime" / "bin" / "python3"
    run([str(py_bin), "-B", str(ROOT / "desktop" / "verify.py"), str(resources_dir)])


def create_dmg(app_dir: Path, dmg_path: Path) -> None:
    dmg_path.parent.mkdir(parents=True, exist_ok=True)
    if dmg_path.exists():
        dmg_path.unlink()
    with tempfile.TemporaryDirectory() as td:
        stage = Path(td) / "dmg-stage"
        stage.mkdir()
        shutil.copytree(app_dir, stage / APP_BUNDLE_NAME, symlinks=True)
        os.symlink("/Applications", stage / "Applications")
        run(
            [
                "hdiutil",
                "create",
                "-volname",
                PRODUCT_NAME,
                "-srcfolder",
                str(stage),
                "-ov",
                "-format",
                "UDZO",
                str(dmg_path),
            ]
        )


def main() -> None:
    if sys.platform != "darwin":
        raise SystemExit("desktop-macos/build.py must be executed on macOS (or via GitHub Actions macos-latest).")

    parser = argparse.ArgumentParser(description="Build self-contained macOS .app and .dmg for 理析学情.")
    parser.add_argument("--arch", choices=["arm64", "x86_64"], default=None, help="Target architecture (default: host)")
    parser.add_argument("--python-tarball", type=Path, default=None, help="Optional local python-build-standalone tarball")
    parser.add_argument("--skip-dmg", action="store_true", help="Build and verify .app only without creating .dmg")
    args = parser.parse_args()

    arch = detect_arch(args.arch)
    OUT.mkdir(parents=True, exist_ok=True)
    build_id = "macos-" + arch + "-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    stage_dir = OUT / build_id
    app_dir = stage_dir / APP_BUNDLE_NAME
    resources_dir = app_dir / "Contents" / "Resources"
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    resources_dir.mkdir(parents=True, exist_ok=True)

    build_runtime(resources_dir, arch, args.python_tarball)
    build_frontend(resources_dir)
    copy_backend(resources_dir)
    root_license = ROOT / "LICENSE"
    if root_license.is_file():
        shutil.copyfile(root_license, resources_dir / "LICENSE")
    build_info = generate_build_info(resources_dir, build_id, arch)
    compileall.compile_dir(resources_dir / "backend", quiet=1)
    build_icns(resources_dir, resources_dir / "runtime" / "bin" / "python3")
    compile_swift_shell(app_dir, arch)
    write_info_plist(app_dir, build_info)
    codesign_app(app_dir)
    verify_packaged_app(resources_dir)

    print(f"macOS .app ready: {app_dir}", flush=True)
    if not args.skip_dmg:
        dmg_name = f"LixiStudy-{PRODUCT_VERSION}-macOS-{arch}.dmg"
        dmg_path = OUT / dmg_name
        create_dmg(app_dir, dmg_path)
        sha = sha256_file(dmg_path)
        (dmg_path.with_suffix(".dmg.sha256")).write_text(f"{sha}  {dmg_name}\n", encoding="utf-8")
        print(f"macOS .dmg ready: {dmg_path} ({dmg_path.stat().st_size / 1048576:.1f} MB, sha256={sha})", flush=True)


if __name__ == "__main__":
    main()
