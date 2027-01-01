"""Comprehensive tests for Streaming Desktop Auto-Updater and Live SSE Log / Agent Job Streams.

Covers both ALLOW and DENY paths per AGENTS.md:
- Trusted GitHub host validation (anti-SSRF) & Zip-Slip path traversal rejection
- End-to-end streaming desktop update SSE (backup -> stream download -> SHA-256 -> extract -> stage -> relaunch handoff -> auto-prune)
- Mandatory SHA-256 mismatch rejection (deletes artifact, leaves existing build untouched)
- Safe in-app rollback to previous_build
- Strict RBAC: owner-only install/rollback, teacher read-only check, 403 for parent/student on all update & SSE stream endpoints
- Live SSE streams for redacted tenant-isolated runtime logs and Agent collaboration jobs (including pub/sub delivery)
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import sqlite3
import zipfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.database import get_db
from app.main import app
from app.models.entities import TenantMembership, User
from app.services import updater
from app.services.agent_bridge import notify_agent_jobs_changed, subscribe_agent_jobs, unsubscribe_agent_jobs
from app.services.runtime_logs import (
    entry_matches_filters,
    log_event,
    reset_runtime_logs_for_tests,
    subscribe_runtime_logs,
    unsubscribe_runtime_logs,
)

API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _register_teacher(client, tag: str, name: str = "更新测试老师"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": name,
            "portal": "teacher",
            "tenant_name": f"流式空间{uid}",
            "tenant_type": "school",
        },
    )
    assert reg.status_code == 200, reg.text
    token = reg.json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}
    me = client.get(f"{API}/auth/me", headers=hdr).json()
    tid = me["tenants"][0]["id"]
    hdr["X-Tenant-Id"] = str(tid)
    return {"access_token": token, "tenant_id": tid, "user": me}, hdr


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        ev_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith(":"):
                continue
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((ev_name, json.loads("\n".join(data_lines))))
    return events


def _make_fake_desktop_zip(path: Path, version: str = "1.2.1", wrapped: bool = True) -> tuple[bytes, str]:
    buf = io.BytesIO()
    prefix = f"LixiStudy-{version}-Windows-x64/" if wrapped else ""
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(prefix + "理析学情.exe", b"MZ-FAKE-EXE-" + version.encode("ascii"))
        zf.writestr(prefix + "web/index.html", "<html><body><div id='root'></div></body></html>")
        zf.writestr(prefix + "backend/server.py", "# fake server\n")
        zf.writestr(prefix + "runtime/python.exe", b"MZ-PY")
        zf.writestr(prefix + "WebView2Loader.dll", b"MZ-WV2")
        zf.writestr(
            prefix + "build-info.json",
            json.dumps({"product_version": version, "build_id": f"build-pkg-{version}"}),
        )
    data = buf.getvalue()
    path.write_bytes(data)
    return data, hashlib.sha256(data).hexdigest()


def test_updater_semver_host_allowlist_and_zip_slip_guards(tmp_path: Path):
    assert updater.parse_semver("v1.2.1") == (1, 2, 1)
    assert updater.is_newer_version("v1.2.1", "1.2.0") is True
    assert updater.is_newer_version("1.10.0", "1.2.9") is True
    assert updater.is_newer_version("1.2.0", "1.2.0") is False
    assert updater.is_newer_version("1.1.9", "1.2.0") is False

    # Trusted URLs allowed
    assert updater.validate_trusted_download_url(
        "https://github.com/shisiyu-cmd/lixi-study/releases/download/v1.2.1/LixiStudy-1.2.1-Windows-x64.zip"
    ).startswith("https://github.com/")
    assert updater.validate_trusted_download_url(
        "https://objects.githubusercontent.com/github-production-release-asset/12345"
    ).startswith("https://objects.githubusercontent.com/")

    # Untrusted URLs strictly rejected (anti-SSRF / supply-chain guard)
    for bad_url in (
        "http://github.com/shisiyu-cmd/lixi-study/releases/download/v1.2.1/a.zip",
        "https://evil.example.com/LixiStudy-1.2.1-Windows-x64.zip",
        "https://github.com/attacker/fake-repo/releases/download/v9.9.9/evil.zip",
        "http://127.0.0.1:8000/fake.zip",
    ):
        with pytest.raises(ValueError):
            updater.validate_trusted_download_url(bad_url)

    # Zip-Slip archive strictly rejected
    slip_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip_zip, "w") as zf:
        zf.writestr("../escaped.txt", "pwned")
    dest = tmp_path / "extract_target"
    with pytest.raises(ValueError, match="越界"):
        updater.safe_extract_zip(slip_zip, dest)
    assert not (tmp_path / "escaped.txt").exists()

    # Valid wrapped archive extracts cleanly with single top-level folder stripped
    good_zip = tmp_path / "good.zip"
    _make_fake_desktop_zip(good_zip, version="1.2.1", wrapped=True)
    ok_dest = tmp_path / "extract_ok"
    count = updater.safe_extract_zip(good_zip, ok_dest)
    assert count >= 6
    assert (ok_dest / "理析学情.exe").is_file()
    assert (ok_dest / "web" / "index.html").is_file()


def test_desktop_streaming_update_sha256_backup_rollback_and_rbac(client, monkeypatch, tmp_path: Path):
    reset_runtime_logs_for_tests()
    reg_owner, hdr_owner = _register_teacher(client, "updOwn", "更新管理员")
    reg_sub, hdr_sub = _register_teacher(client, "updSub", "普通教师")

    # Add reg_sub as non-owner teacher inside owner's tenant
    with _db_session() as db:
        u = db.get(User, reg_sub["user"]["id"])
        assert u is not None
        db.add(TenantMembership(tenant_id=reg_owner["tenant_id"], user_id=u.id, role="teacher"))
        db.commit()
    hdr_member = {"Authorization": hdr_sub["Authorization"], "X-Tenant-Id": str(reg_owner["tenant_id"])}

    # Prepare isolated fake desktop home & Programs\LixiStudy with an existing build + SQLite DB
    fake_home = tmp_path / "desktop_home"
    fake_programs = tmp_path / "programs_lixi"
    (fake_home / "data").mkdir(parents=True)
    live_db = fake_home / "data" / "study_diag.db"
    with sqlite3.connect(live_db) as conn:
        conn.execute("CREATE TABLE probe (id INTEGER PRIMARY KEY, val TEXT)")
        conn.execute("INSERT INTO probe (val) VALUES ('keep-my-data')")
        conn.commit()

    old_build = fake_programs / "build-old001"
    old_build.mkdir(parents=True)
    (old_build / "理析学情.exe").write_bytes(b"MZ-OLD")
    (old_build / "build-info.json").write_text(json.dumps({"product_version": "1.2.0"}), encoding="utf-8")

    ancient_build = fake_programs / "build-ancient0"
    ancient_build.mkdir(parents=True)
    (ancient_build / "理析学情.exe").write_bytes(b"MZ-ANCIENT")

    (fake_programs / "current-install.json").write_text(
        json.dumps({"current_build": "build-old001", "previous_build": "build-ancient0", "product_version": "1.2.0"}),
        encoding="utf-8",
    )

    zip_bytes, real_sha = _make_fake_desktop_zip(tmp_path / "release.zip", version="1.2.1", wrapped=True)
    asset_url = "https://github.com/shisiyu-cmd/lixi-study/releases/download/v1.2.1/LixiStudy-1.2.1-Windows-x64.zip"

    fake_release = {
        "tag_name": "v1.2.1",
        "name": "理析学情 v1.2.1",
        "body": "新增双向 MCP 与流式更新",
        "published_at": "2026-12-28T06:00:00Z",
        "html_url": "https://github.com/shisiyu-cmd/lixi-study/releases/tag/v1.2.1",
        "assets": [
            {
                "name": "LixiStudy-1.2.1-Windows-x64.zip",
                "size": len(zip_bytes),
                "browser_download_url": asset_url,
                "digest": f"sha256:{real_sha}",
            }
        ],
    }

    monkeypatch.setattr(updater.sys, "platform", "win32")
    monkeypatch.setenv("LIXI_DESKTOP_MODE", "1")
    monkeypatch.setenv("LIXI_DESKTOP_HOME", str(fake_home))
    monkeypatch.setenv("LIXI_PROGRAMS_DIR", str(fake_programs))
    monkeypatch.setenv("LIXI_SKIP_SHORTCUTS_FOR_TEST", "1")
    monkeypatch.setenv("LIXI_SKIP_VERIFY_FOR_TEST", "1")
    monkeypatch.setattr(updater, "_fetch_latest_release_json", lambda timeout=12.0: fake_release)
    monkeypatch.setattr(
        updater,
        "get_build_info",
        lambda: {"product_version": "1.2.0", "build_id": "build-old001", "runtime_mode": "desktop"},
    )

    class _FakeStreamResp:
        def __init__(self, payload: bytes, url: str):
            self.status_code = 200
            self._payload = payload
            self.url = url
            self.headers = {"content-length": str(len(payload))}

        def raise_for_status(self):
            return None

        def iter_bytes(self, chunk_size: int = 128 * 1024):
            for i in range(0, len(self._payload), 1024):
                yield self._payload[i : i + 1024]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, method: str, url: str, headers=None):
            return _FakeStreamResp(zip_bytes, url)

    monkeypatch.setattr(updater.httpx, "Client", _FakeClient)

    # 1. Check update (allowed for both owner & non-owner teacher)
    chk = client.get(f"{API}/system/update/check?force=true", headers=hdr_owner)
    assert chk.status_code == 200, chk.text
    chk_data = chk.json()
    assert chk_data["ok"] is True
    assert chk_data["has_update"] is True
    assert chk_data["latest_version"] == "1.2.1"
    assert chk_data["can_auto_install"] is True

    assert client.get(f"{API}/system/update/check", headers=hdr_member).status_code == 200
    # Non-owner teacher DENIED install & rollback (403)
    assert client.post(f"{API}/system/update/stream", headers=hdr_member).status_code == 403
    assert client.post(f"{API}/system/update/rollback", headers=hdr_member).status_code == 403

    # 2. SHA-256 mismatch MUST fail cleanly and create zero new build dir
    bad_release = json.loads(json.dumps(fake_release))
    bad_release["assets"][0]["digest"] = "sha256:" + ("0" * 64)
    monkeypatch.setattr(updater, "_fetch_latest_release_json", lambda timeout=12.0: bad_release)
    bad_stream = client.post(f"{API}/system/update/stream", headers=hdr_owner)
    assert bad_stream.status_code == 200
    bad_events = _parse_sse_events(bad_stream.text)
    assert bad_events[-1][0] == "error"
    assert "SHA-256" in bad_events[-1][1]["message"]
    assert not list(fake_programs.glob("build-upd*"))

    # 3. Happy path: stream update with valid SHA-256 -> backup + verify + extract + stage + prune
    monkeypatch.setattr(updater, "_fetch_latest_release_json", lambda timeout=12.0: fake_release)
    ok_stream = client.post(f"{API}/system/update/stream", headers=hdr_owner)
    assert ok_stream.status_code == 200
    ok_events = _parse_sse_events(ok_stream.text)
    stages = [ev[1].get("stage") for ev in ok_events]
    assert "checking" in stages
    assert "backup" in stages
    assert "downloading" in stages
    assert "verifying" in stages
    assert "extracting" in stages
    assert "switching" in stages
    assert ok_events[-1][0] == "done"
    done_data = ok_events[-1][1]
    assert done_data["requires_relaunch"] is True
    assert done_data["sha256"] == real_sha
    new_build = done_data["installed_build"]
    assert (fake_programs / new_build / "理析学情.exe").is_file()
    # Verified DB backup exists & intact
    backup_dir = Path(done_data["backup_dir"])
    assert (backup_dir / "study_diag.db").is_file()
    with sqlite3.connect(backup_dir / "study_diag.db") as bconn:
        assert bconn.execute("SELECT val FROM probe").fetchone() == ("keep-my-data",)
    # Previous build preserved; ancient build pruned
    assert old_build.is_dir()
    assert not ancient_build.exists()
    # Relaunch hand-off file written
    pending_relaunch = json.loads((fake_home / "pending-relaunch.json").read_text(encoding="utf-8"))
    assert pending_relaunch["build_id"] == new_build
    assert pending_relaunch["is_rollback"] is False

    # 4. In-app Rollback switches back to build-old001
    rb = client.post(f"{API}/system/update/rollback", headers=hdr_owner)
    assert rb.status_code == 200, rb.text
    assert rb.json()["target_build"] == "build-old001"
    assert rb.json()["requires_relaunch"] is True
    pending_rb = json.loads((fake_home / "pending-relaunch.json").read_text(encoding="utf-8"))
    assert pending_rb["build_id"] == "build-old001"
    assert pending_rb["is_rollback"] is True

    # 5. Web/Docker mode cannot auto-install or rollback
    monkeypatch.setenv("LIXI_DESKTOP_MODE", "0")
    web_stream = client.post(f"{API}/system/update/stream", headers=hdr_owner)
    web_events = _parse_sse_events(web_stream.text)
    assert web_events[-1][0] == "error"
    assert web_events[-1][1]["stage"] == "unsupported"
    assert client.post(f"{API}/system/update/rollback", headers=hdr_owner).status_code == 400


def test_live_sse_logs_and_agent_jobs_streams_with_isolation_and_rbac(client):
    reset_runtime_logs_for_tests()
    reg_a, hdr_a = _register_teacher(client, "sseA", "流空间A")
    reg_b, hdr_b = _register_teacher(client, "sseB", "流空间B")

    # Seed redacted logs for A and B
    secret_tok = "lxag_" + "NeverLeakInSSE1234567890"
    log_event(
        "ERROR",
        "updater",
        "updater.probe_a",
        f"Tenant A stream error with {secret_tok}",
        tenant_id=reg_a["tenant_id"],
    )
    log_event(
        "ERROR",
        "updater",
        "updater.probe_b",
        "Tenant B private stream error",
        tenant_id=reg_b["tenant_id"],
    )

    # 1. SSE Logs snapshot (once=true) enforces strict tenant isolation and redaction
    resp_a = client.get(f"{API}/system/logs/stream?level=WARNING&once=true", headers=hdr_a)
    assert resp_a.status_code == 200
    assert "text/event-stream" in resp_a.headers.get("content-type", "")
    evs_a = _parse_sse_events(resp_a.text)
    assert len(evs_a) == 1 and evs_a[0][0] == "snapshot"
    dumped_a = json.dumps(evs_a[0][1], ensure_ascii=False)
    assert "updater.probe_a" in dumped_a
    assert "Tenant B private stream error" not in dumped_a
    assert secret_tok not in dumped_a
    assert "lxag_[REDACTED]" in dumped_a

    # 2. Async real-time pub/sub delivery for runtime_logs + strict filter check
    async def _check_pubsub():
        loop = asyncio.get_running_loop()
        q_log = subscribe_runtime_logs(loop)
        q_job = subscribe_agent_jobs(reg_a["tenant_id"], loop)
        try:
            log_event("WARNING", "mcp", "mcp.live_push", "Live pushed event A", tenant_id=reg_a["tenant_id"])
            received = await asyncio.wait_for(q_log.get(), timeout=2.0)
            assert received["event"] == "mcp.live_push"
            assert entry_matches_filters(received, tenant_id=reg_a["tenant_id"], include_system=True, min_level="WARNING")
            assert not entry_matches_filters(received, tenant_id=reg_b["tenant_id"], include_system=True, min_level="INFO")

            notify_agent_jobs_changed(reg_a["tenant_id"])
            woke_tid = await asyncio.wait_for(q_job.get(), timeout=2.0)
            assert woke_tid == reg_a["tenant_id"]
        finally:
            unsubscribe_runtime_logs(loop, q_log)
            unsubscribe_agent_jobs(reg_a["tenant_id"], loop, q_job)

    asyncio.run(_check_pubsub())

    # 3. SSE Agent jobs stream (once=true)
    resp_jobs = client.get(f"{API}/agent-bridge/jobs/stream?status=all&once=true", headers=hdr_a)
    assert resp_jobs.status_code == 200
    assert "text/event-stream" in resp_jobs.headers.get("content-type", "")
    job_evs = _parse_sse_events(resp_jobs.text)
    assert len(job_evs) == 1 and job_evs[0][0] == "jobs"
    assert "jobs" in job_evs[0][1] and "pending_count" in job_evs[0][1]

    # 4. Parent & Student portals strictly 403 on ALL update and SSE stream endpoints
    st = client.post(
        f"{API}/students", headers=hdr_a, json={"name": "流式测试生", "stage": "senior", "grade_label": "高一"}
    ).json()
    par = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"par_sse_{uuid4().hex[:6]}@home.test",
            "password": "Password123!",
            "full_name": "流式家长",
            "portal": "parent",
        },
    ).json()
    par_hdr = {"Authorization": f"Bearer {par['access_token']}", "X-Portal": "parent"}
    client.put(f"{API}/students/{st['id']}/pin", headers=hdr_a, json={"pin": "123456"})
    stu_tok = client.post(f"{API}/auth/study", json={"sid": st["sid"], "pin": "123456"}).json()["access_token"]
    stu_hdr = {"Authorization": f"Bearer {stu_tok}", "X-Portal": "student"}

    for denied_hdr in (par_hdr, stu_hdr):
        assert client.get(f"{API}/system/update/check", headers=denied_hdr).status_code == 403
        assert client.post(f"{API}/system/update/stream", headers=denied_hdr).status_code == 403
        assert client.post(f"{API}/system/update/rollback", headers=denied_hdr).status_code == 403
        assert client.get(f"{API}/system/logs/stream?once=true", headers=denied_hdr).status_code == 403
        assert client.get(f"{API}/agent-bridge/jobs/stream?once=true", headers=denied_hdr).status_code == 403


def test_concurrent_agent_bridge_config_jobs_and_sse_never_lock_sqlite(tmp_path: Path):
    """Regression: opening Settings -> AI & Agent fires config + jobs + jobs/stream + logs/stream + worker/status
    simultaneously. Must never deadlock SQLite via unconditional UPDATE in reclaim_expired_agent_jobs or block
    the asyncio loop on SSE snapshot queries.
    """
    import socket
    import threading
    import time
    import urllib.request
    import uvicorn
    from sqlalchemy import create_engine, event as sa_event
    from sqlalchemy.orm import sessionmaker

    db_file = tmp_path / "concurrent_sse.db"
    eng = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 15},
        future=True,
    )

    @sa_event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    from app.core.database import Base

    Base.metadata.create_all(bind=eng)
    LocalSess = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)

    def _override_db():
        s = LocalSess()
        try:
            yield s
        finally:
            s.close()

    prev_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_db

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False, lifespan="off")
    server = uvicorn.Server(cfg)
    srv_thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    srv_thread.start()

    try:
        # Wait for server ready
        deadline = time.perf_counter() + 10.0
        while time.perf_counter() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.0) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.05)

        reg_body = json.dumps({
            "phone_or_email": f"conc_{uuid4().hex[:6]}@school.test",
            "password": "Password123!",
            "full_name": "并发验证老师",
            "portal": "teacher",
            "tenant_name": "并发验证空间",
        }).encode("utf-8")
        req_reg = urllib.request.Request(
            f"http://127.0.0.1:{port}{API}/auth/register",
            data=reg_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_reg, timeout=5.0) as r:
            reg_data = json.loads(r.read().decode("utf-8"))
        auth_hdr = {"Authorization": f"Bearer {reg_data['access_token']}", "X-Portal": "teacher"}

        results: dict[str, tuple[int, float, str]] = {}
        barrier = threading.Barrier(7)

        def _hit(key: str, path: str, stream: bool = False):
            barrier.wait(timeout=5.0)
            t0 = time.perf_counter()
            req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=auth_hdr)
            try:
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    if stream:
                        lines: list[bytes] = []
                        while True:
                            line = resp.readline()
                            if not line or line in (b"\n", b"\r\n"):
                                break
                            lines.append(line)
                        chunk = b"".join(lines)
                    else:
                        chunk = resp.read()
                    results[key] = (resp.status, time.perf_counter() - t0, chunk.decode("utf-8", errors="ignore")[:120])
                    if stream:
                        time.sleep(0.3)
            except Exception as exc:
                results[key] = (0, time.perf_counter() - t0, str(exc))

        threads = [
            threading.Thread(target=_hit, args=("config_1", f"{API}/agent-bridge/config")),
            threading.Thread(target=_hit, args=("config_2", f"{API}/agent-bridge/config")),
            threading.Thread(target=_hit, args=("jobs", f"{API}/agent-bridge/jobs?status=all&limit=12")),
            threading.Thread(target=_hit, args=("jobs_stream", f"{API}/agent-bridge/jobs/stream?status=all&limit=12", True)),
            threading.Thread(target=_hit, args=("logs_stream", f"{API}/system/logs/stream?level=INFO&limit=80", True)),
            threading.Thread(target=_hit, args=("worker", f"{API}/agent-bridge/worker/status")),
            threading.Thread(target=_hit, args=("health", "/health")),
        ]
        for th in threads:
            th.start()
        for th in threads:
            th.join(timeout=8.0)

        assert len(results) == 7, results
        for k, (code, elapsed, preview) in results.items():
            assert code == 200, f"{k} failed: status={code} elapsed={elapsed:.2f}s preview={preview!r}"
            assert elapsed < 3.5, f"{k} took too long: {elapsed:.2f}s"
        assert "event: jobs" in results["jobs_stream"][2]
        assert "event: snapshot" in results["logs_stream"][2]
    finally:
        server.should_exit = True
        srv_thread.join(timeout=5.0)
        sock.close()
        if prev_override is not None:
            app.dependency_overrides[get_db] = prev_override
        else:
            app.dependency_overrides.pop(get_db, None)
        eng.dispose()
