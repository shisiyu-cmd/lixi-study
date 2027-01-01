"""Build a self-contained Windows x64 app using the project's locked backend environment."""

import argparse
import compileall
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
OUT = ROOT / "output" / "desktop"
PRODUCT_NAME = "理析学情"
PRODUCT_VERSION = "1.2.6"
SCHEMA_VERSION = 10
VERSION = "1.0.4402.50"
SHA256 = "ce932a5fc2e49a050839434eec3d31f8ff0b7cb8e2ffcc79cb541b256f4b1f2b"
CSC = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"


def icon(path, png_path=None):
    # Render at 4x supersampling (1024x1024) and downsample every ICO frame with LANCZOS
    # so desktop shortcuts, taskbar, titlebar, and splash icons stay razor-sharp at 100%-200% DPI.
    s = 1024
    hi = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(hi)
    draw.rounded_rectangle((8, 8, s - 9, s - 9), 224, fill="#087c6b")
    draw.rounded_rectangle((20, 20, s - 21, s - 21), 212, outline="#149684", width=10)
    draw.polygon([(160, 330), (480, 420), (480, 838), (160, 748)], fill="#ffffff")
    draw.polygon([(864, 330), (544, 420), (544, 838), (864, 748)], fill="#b2f7e4")
    pts = [(232 + x, 308 - int(round(124 * (1 - (x / 280.0 - 1) ** 2)))) for x in range(0, 561, 4)]
    draw.line(pts, fill="#b2f7e4", width=30, joint="curve")
    draw.ellipse((466, 138, 558, 230), fill="#ffffff")

    frames = []
    for dim in (256, 128, 64, 48, 40, 32, 24, 20, 16):
        frames.append(hi.resize((dim, dim), Image.Resampling.LANCZOS))
    frames[0].save(path, format="ICO", append_images=frames[1:])
    if png_path is not None:
        frames[0].save(png_path, format="PNG", optimize=True)


def webview(folder):
    pkg = OUT / "webview2.nupkg"
    if not pkg.is_file() or hashlib.sha256(pkg.read_bytes()).hexdigest() != SHA256:
        url = (
            "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/"
            f"{VERSION}/microsoft.web.webview2.{VERSION}.nupkg"
        )
        with urllib.request.urlopen(url, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != SHA256:
            raise ValueError("WebView2 SDK checksum mismatch")
        pkg.write_bytes(data)
    with ZipFile(pkg) as z:
        for member in (
            "lib/net462/Microsoft.Web.WebView2.Core.dll",
            "lib/net462/Microsoft.Web.WebView2.WinForms.dll",
            "runtimes/win-x64/native/WebView2Loader.dll",
            "LICENSE.txt",
        ):
            name = (
                Path(member).name if member != "LICENSE.txt" else "WebView2-LICENSE.txt"
            )
            (folder / name).write_bytes(z.read(member))


def runtime(folder):
    base = Path(sys.base_prefix)
    site = Path(sys.prefix) / "Lib/site-packages"
    if (
        sys.prefix == sys.base_prefix
        or not (site / "fastapi").exists()
        or sys.maxsize < 2**32
    ):
        raise SystemExit("Run with backend\\.venv\\Scripts\\python.exe (x64)")
    lib = folder / "Lib"
    folder.mkdir()
    version = f"python{sys.version_info.major}{sys.version_info.minor}"
    for name in [
        "python.exe",
        "python3.dll",
        version + ".dll",
        "LICENSE.txt",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
    ]:
        shutil.copyfile(base / name, folder / name)
    shutil.copytree(
        base / "DLLs",
        folder / "DLLs",
        ignore=shutil.ignore_patterns(
            "_test*", "*_test.*", "_tkinter.*", "tk*.dll", "tcl*.dll"
        ),
    )
    shutil.copytree(
        base / "Lib",
        lib,
        ignore=shutil.ignore_patterns(
            "site-packages",
            "__pycache__",
            "test",
            "idlelib",
            "ensurepip",
            "tkinter",
            "turtledemo",
            "venv",
            "*.pyc",
        ),
    )
    shutil.copytree(
        site,
        lib / "site-packages",
        ignore=shutil.ignore_patterns(
            "__pycache__",
            "*.pyc",
            "tests",
            "pip",
            "pip-*.dist-info",
            "pytest*",
            "_pytest",
            "ruff*",
            "direct_url.json",
        ),
    )
    (folder / (version + "._pth")).write_text(
        ".\nDLLs\nLib\nLib/site-packages\n../backend\n", encoding="ascii"
    )


def generate_build_info(folder: Path) -> dict:
    try:
        git_rev = (
            subprocess.check_output(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=ROOT,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            .decode("utf-8", errors="ignore")
            .strip()
            or "unknown"
        )
        dirty_out = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).decode("utf-8", errors="ignore")
        git_dirty = bool(dirty_out.strip())
    except Exception:
        git_rev, git_dirty = "unknown", False

    bank_dir = folder / "backend/app/seeds/open_bank"
    packs = sorted(bank_dir.glob("*.jsonl.gz")) if bank_dir.is_dir() else []
    digest = hashlib.sha256()
    for p in packs:
        digest.update(f"{p.name}:{p.stat().st_size};".encode("utf-8"))
    info = {
        "product_name": PRODUCT_NAME,
        "product_version": PRODUCT_VERSION,
        "build_id": folder.name,
        "git_rev": git_rev,
        "git_dirty": git_dirty,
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
        folder / "build-info.json",
        folder / "backend/build-info.json",
        folder / "web/build-info.json",
    ):
        dest.write_text(text, encoding="utf-8")
    return info


def compile_shell(folder, build_info: dict):
    webview(folder)
    icon(OUT / "app.ico", png_path=folder / "app-icon.png")
    meta_cs = OUT / "BuildMetadata.generated.cs"
    ver = build_info.get("product_version", PRODUCT_VERSION)
    asm_ver = ver + ".0" if ver.count(".") == 2 else ver
    info_ver = f"{ver}+{build_info.get('build_id', 'local')}.{build_info.get('git_rev', 'dev')}"
    meta_cs.write_text(
        "using System.Reflection;\n"
        f'[assembly: AssemblyVersion("{asm_ver}")]\n'
        f'[assembly: AssemblyFileVersion("{asm_ver}")]\n'
        f'[assembly: AssemblyInformationalVersion("{info_ver}")]\n',
        encoding="utf-8",
    )
    cs_files = [str(p) for p in sorted(SRC.rglob("*.cs"))] + [str(meta_cs)]
    subprocess.run(
        [
            str(CSC),
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/codepage:65001",
            "/reference:System.Windows.Forms.dll",
            "/reference:System.Drawing.dll",
            "/reference:System.Security.dll",
            "/reference:System.Web.Extensions.dll",
            "/reference:Microsoft.Web.WebView2.Core.dll",
            "/reference:Microsoft.Web.WebView2.WinForms.dll",
            "/win32icon:" + str(OUT / "app.ico"),
            "/win32manifest:" + str(SRC / "app.manifest"),
            "/out:理析学情.exe",
            *cs_files,
        ],
        cwd=folder,
        check=True,
    )


def backend(folder):
    # Only application code and public teaching material belong in the installation.
    source = ROOT / "backend/app"
    for src in source.rglob("*"):
        if not src.is_file() or "__pycache__" in src.parts:
            continue
        if src.suffix not in {".py", ".txt", ".json", ".md"} and not src.name.endswith(
            ".jsonl.gz"
        ):
            continue
        dest = folder / "app" / src.relative_to(source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    shutil.copyfile(SRC / "server.py", folder / "server.py")
    for script_name in ("backup_db.py", "audit_grading_evidence.py"):
        src_script = ROOT / "backend/scripts" / script_name
        if src_script.is_file():
            (folder / "scripts").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src_script, folder / "scripts" / script_name)
    if len(list((folder / "app/seeds/open_bank").glob("*.jsonl.gz"))) < 11:
        raise FileNotFoundError(
            "Incomplete local question packs. See backend/app/seeds/open_bank/SOURCES.md"
        )


def prune_old_builds(out_dir: Path, keep_names: set[str], keep_count: int = 2) -> list[str]:
    """Keep the newest ``keep_count`` packaged build-* folders in output/desktop to avoid unbounded disk growth."""
    if keep_count <= 0 or not out_dir.is_dir():
        return []
    builds = sorted(
        (p for p in out_dir.iterdir() if p.is_dir() and p.name.startswith("build-")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    retained = set(keep_names)
    for b in builds:
        if len(retained) >= keep_count:
            break
        retained.add(b.name)
    removed: list[str] = []
    for b in builds:
        if b.name in retained:
            continue
        shutil.rmtree(b, ignore_errors=True)
        if not b.exists():
            removed.append(b.name)
    for lnk in out_dir.glob("before-build-*.lnk"):
        bname = lnk.stem.removeprefix("before-")
        if bname not in retained:
            lnk.unlink(missing_ok=True)
    return removed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reuse-web",
        action="store_true",
        help="Use an existing desktop-mode web build",
    )
    parser.add_argument(
        "--keep-builds",
        type=int,
        default=2,
        help="Number of recent build-* folders to retain in output/desktop (default: 2, 0 to keep all)",
    )
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.reuse_web:
        subprocess.run(
            [
                "npm.cmd",
                "run",
                "build",
                "--",
                "--mode",
                "desktop",
                "--outDir",
                "../output/desktop/web",
                "--emptyOutDir",
            ],
            cwd=ROOT / "frontend",
            check=True,
        )
    folder = Path(tempfile.mkdtemp(prefix="build-", dir=OUT))
    print(folder, flush=True)
    shutil.copytree(OUT / "web", folder / "web")
    backend(folder / "backend")
    bridge_src = ROOT / "agent-bridge"
    if bridge_src.is_dir():
        shutil.copytree(
            bridge_src,
            folder / "agent-bridge",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    runtime(folder / "runtime")
    root_license = ROOT / "LICENSE"
    if root_license.is_file():
        shutil.copyfile(root_license, folder / "LICENSE")
    build_info = generate_build_info(folder)
    tools = folder / "tools"
    tools.mkdir(exist_ok=True)
    for script_name in ("verify.py", "uninstall.ps1", "rollback.ps1"):
        sp = SRC / script_name
        if sp.is_file():
            shutil.copyfile(sp, tools / script_name)
    # Keep the installed runtime read-only and avoid recompiling thousands of
    # dependencies on every launch. The source paths stored in bytecode are relative.
    for tree in (folder / "runtime/Lib", folder / "backend"):
        if not compileall.compile_dir(tree, stripdir=str(folder), quiet=1):
            raise RuntimeError(f"Could not compile {tree}")
    compile_shell(folder, build_info)
    subprocess.run([str(folder / "runtime/python.exe"), str(tools / "verify.py"), str(folder)], check=True)
    (OUT / "latest.txt").write_text(folder.name, encoding="ascii")
    pruned = prune_old_builds(OUT, {folder.name}, keep_count=args.keep_builds)
    if pruned:
        print(f"Pruned {len(pruned)} older build(s) in {OUT}: {', '.join(pruned)}")
    print("Windows package ready:", folder)


if __name__ == "__main__":
    main()
