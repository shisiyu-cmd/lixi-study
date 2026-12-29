"""Exercise the packaged service with disposable local credentials and storage."""

import json
import os
import queue
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx


def verify(folder: Path, profile: Path):
    token = secrets.token_urlsafe(40)
    t0 = time.perf_counter()
    # A pre-existing listener must never receive desktop traffic or credentials.
    occupied_bound = False
    with socket.socket() as occupied:
        try:
            occupied.bind(("127.0.0.1", 18647))
            occupied.listen(1)
            occupied_bound = True
        except OSError:
            pass
        py_bin = folder / ("runtime/python.exe" if sys.platform == "win32" else "runtime/bin/python3")
        popen_kwargs: dict = {
            "cwd": folder,
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "text": True,
            "encoding": "utf8",
        }
        if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        else:
            env = dict(os.environ)
            env["PYTHONPATH"] = str(folder / "backend")
            popen_kwargs["env"] = env
        with subprocess.Popen(
            [
                str(py_bin),
                "-B",
                "-X",
                "utf8",
                "backend/server.py",
                str(profile),
            ],
            **popen_kwargs,
        ) as child:
            try:
                child.stdin.write(f"{secrets.token_urlsafe(48)}\n{token}\n")
                child.stdin.flush()
                lines = queue.Queue()

                def _read_ready():
                    while True:
                        line = child.stdout.readline()
                        if not line or not line.startswith("STAGE "):
                            lines.put(line)
                            break

                threading.Thread(target=_read_ready, daemon=True).start()
                status = lines.get(timeout=180)
                service_ready_ms = int((time.perf_counter() - t0) * 1000)
                assert status.startswith("READY "), f"Service failed to start: {status!r}"
                port = int(status.split()[1])
                if occupied_bound:
                    assert port != 18647
                rt_file = profile / "desktop-runtime.json"
                assert rt_file.is_file(), "desktop-runtime.json should be published on startup"
                rt_data = json.loads(rt_file.read_text(encoding="utf-8"))
                assert rt_data["port"] == port and rt_data["url"] == f"http://127.0.0.1:{port}"
                with httpx.Client(
                    base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30
                ) as client:
                    check_http(client, token, folder, service_ready_ms, profile)
            finally:
                child.stdin.close()
                child.wait(timeout=15)
            assert child.returncode == 0
    assert not (profile / "desktop-runtime.json").exists(), "desktop-runtime.json should be cleaned on exit"
    assert (profile / "data/study_diag.db").is_file()
    assert (profile / "uploads").is_dir()


def check_http(client: httpx.Client, token: str, folder: Path, service_ready_ms: int, profile: Path):
    t_http = time.perf_counter()
    assert client.get("/").status_code == 403
    # Verify private desktop session cookie auth (used by macOS WKWebView) also succeeds and enforces Origin/Sec-Fetch-Site
    assert (
        client.get("/", headers={"Cookie": f"lixi_desktop_session={token}"}).status_code
        == 200
    )
    assert (
        client.get(
            "/",
            headers={
                "Cookie": f"lixi_desktop_session={token}",
                "Sec-Fetch-Site": "cross-site",
            },
        ).status_code
        == 403
    )
    client.headers["X-Lixi-Session"] = token
    assert (
        client.get("/", headers={"Origin": "https://example.invalid"}).status_code
        == 403
    )
    assert '<div id="root">' in client.get("/").raise_for_status().text
    http_ready_ms = int((time.perf_counter() - t_http) * 1000)
    build_meta = client.get("/api/v1/system/build-info").raise_for_status().json()
    assert build_meta.get("runtime_mode") == "desktop", build_meta
    pkg_info_file = folder / "build-info.json"
    if pkg_info_file.is_file():
        expected = json.loads(pkg_info_file.read_text(encoding="utf-8"))
        assert build_meta["build_id"] == expected["build_id"], (build_meta, expected)
        assert build_meta["product_version"] == expected["product_version"], (build_meta, expected)
    assert client.get("/api/v1/auth/me").status_code == 401
    login = (
        client.post(
            "/api/v1/auth/register",
            json={
                "phone_or_email": "teacher@desktop.test",
                "password": secrets.token_urlsafe(16),
                "full_name": "桌面测试",
                "portal": "teacher",
                "tenant_type": "tutor",
            },
        )
        .raise_for_status()
        .json()
    )
    client.headers.update(
        {
            "X-Tenant-Id": str(login["user"]["tenants"][0]["id"]),
            "Authorization": "Bearer " + login["access_token"],
            "X-Portal": "teacher",
        }
    )
    assert client.get("/ready").raise_for_status().json()["version"] == build_meta["product_version"]
    # Installed API and bundled question generators must preserve a reviewed draft.
    student = client.post("/api/v1/students", json=dict(
        name="隔离样本", stage="senior", grade_label="高二",
        classroom_id=client.get("/api/v1/classrooms").raise_for_status().json()[0]["id"],
    )).raise_for_status().json()
    draft = client.post("/api/v1/paper-drafts", json=dict(
        subject="physics", stage="senior", count=3, paper_format="all_essay", target=65,
    )).raise_for_status().json()
    path = "/api/v1/paper-drafts/" + str(draft["id"])
    edited = client.put(path + "/items", json=dict(
        points={"1": 17}, expected_revision=draft["revision"]
    )).raise_for_status().json()
    assert sum(r["points"] for r in edited["items"][1]["rubric"]) == 17
    from uuid import uuid4
    issue = dict(request_key=str(uuid4()), expected_revision=edited["revision"], scope="student", target=student["id"])
    assert client.post(path + "/dispatch", json=issue).raise_for_status().json()["count"] == 1
    assert client.post(path + "/dispatch", json=issue).raise_for_status().json()["replayed"]
    copies = client.get("/api/v1/papers?subject=physics").raise_for_status().json()
    assert len(copies) == 1 and copies[0]["items"] == edited["items"]
    assert copies[0]["manifest_version"] == edited["manifest_version"]
    assert draft["exam_tag"] == edited["exam_tag"] and "学年度" in draft["exam_tag"]
    assert "学年度" in copies[0]["exam_tag"]

    for subject in ("physics", "chemistry", "biology"):
        result = (
            client.get(
                "/api/v1/open-bank",
                params={
                    "subject": subject,
                    "stage": "junior",
                    "kind": "essay_multi_part",
                    "limit": 1,
                },
            )
            .raise_for_status()
            .json()
        )
        assert result["size"] >= 107308 and result["total"] >= 38
        assert len(result["items"][0]["sub_questions"]) == 3

    # Verify Agent-First Bridge inside desktop isolation: unauthenticated /mcp is 403, scoped lxag_ token succeeds without desktop session header
    agent_cfg = client.get("/api/v1/agent-bridge/config").raise_for_status().json()
    assert agent_cfg["ai_execution_mode"] == "agent_first"
    issued = (
        client.post(
            "/api/v1/agent-bridge/tokens",
            json={"agent_kind": "antigravity", "subjects": ["physics"], "can_write": True},
        )
        .raise_for_status()
        .json()
    )
    with httpx.Client(base_url=str(client.base_url), trust_env=False, timeout=15) as ext_agent:
        assert ext_agent.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"}).status_code == 403
        mcp_ok = ext_agent.post(
            "/mcp",
            headers={"Authorization": f"Bearer {issued['token']}"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert mcp_ok.status_code == 200 and mcp_ok.json()["result"]["serverInfo"]["name"] == "lixi-studio-mcp"
        # External Agent token must NEVER bypass desktop private isolation for non-bridge endpoints
        assert ext_agent.get("/", headers={"Authorization": f"Bearer {issued['token']}"}).status_code == 403

        # Verify stdio auto-discovery + new read-only/draft/export MCP tools inside packaged desktop runtime
        import importlib.util

        mcp_bridge_path = folder / "agent-bridge" / "mcp_server.py"
        if mcp_bridge_path.is_file():
            old_home = os.environ.get("LIXI_DESKTOP_HOME")
            os.environ["LIXI_DESKTOP_HOME"] = str(profile)
            try:
                spec = importlib.util.spec_from_file_location("_verify_mcp_bridge", mcp_bridge_path)
                bridge_mod = importlib.util.module_from_spec(spec)
                assert spec and spec.loader
                spec.loader.exec_module(bridge_mod)
                scope_res = bridge_mod.forward_jsonrpc(
                    "auto",
                    issued["token"],
                    "antigravity",
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "lixi_teacher_scope", "arguments": {}}},
                )
                assert scope_res and scope_res["result"]["structuredContent"]["allowed_subjects"] == ["physics"]
                exp_res = bridge_mod.forward_jsonrpc(
                    "auto",
                    issued["token"],
                    "antigravity",
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "lixi_get_draft_export_url", "arguments": {"draft_id": draft["id"], "kind": "student", "layout": "a3_double"}},
                    },
                )
                exp_url = exp_res["result"]["structuredContent"]["url"]
                assert "/api/v1/agent-bridge/draft-exports/lxexp_" in exp_url
                # Cross-site browser requests to one-time export URL must be blocked by PrivateApp (403)
                assert ext_agent.get(exp_url, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
                # Direct one-time download succeeds with a valid PDF, then second attempt is rejected (404)
                dl_ok = ext_agent.get(exp_url)
                assert dl_ok.status_code == 200 and dl_ok.content.startswith(b"%PDF")
                assert ext_agent.get(exp_url).status_code == 404

                # Verify bidirectional Inbound MCP tools (self-check, grade-preview, tail-logs) & PrivateApp block
                assert ext_agent.get("/api/v1/system/logs", headers={"Authorization": f"Bearer {issued['token']}"}).status_code == 403
                sc_mcp = bridge_mod.forward_jsonrpc(
                    "auto",
                    issued["token"],
                    "antigravity",
                    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "lixi_run_self_check", "arguments": {"include_bank_check": True}}},
                )
                assert sc_mcp and sc_mcp["result"]["structuredContent"]["ok"] is True
                gp_mcp = bridge_mod.forward_jsonrpc(
                    "auto",
                    issued["token"],
                    "antigravity",
                    {
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {
                            "name": "lixi_grade_preview",
                            "arguments": {"item": {"kind": "number", "key": "3/2", "unit": "m/s"}, "student_answer": "1.5 m/s", "subject": "physics"},
                        },
                    },
                )
                assert gp_mcp and gp_mcp["result"]["structuredContent"]["result"]["correct"] is True
                lg_mcp = bridge_mod.forward_jsonrpc(
                    "auto",
                    issued["token"],
                    "antigravity",
                    {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "lixi_tail_logs", "arguments": {"level": "INFO", "limit": 20}}},
                )
                assert lg_mcp and lg_mcp["result"]["structuredContent"]["returned"] >= 1
                assert issued["token"] not in json.dumps(lg_mcp, ensure_ascii=False)
            finally:
                if old_home is None:
                    os.environ.pop("LIXI_DESKTOP_HOME", None)
                else:
                    os.environ["LIXI_DESKTOP_HOME"] = old_home

        # Verify packaged worker.py E2E through live PrivateApp: success, crash->pending->recover, 422->rejected->retry->recover, and RBAC blocks
        worker_script = folder / "agent-bridge" / "worker.py"
        if worker_script.is_file():
            import io as _io
            from PIL import Image as _Image

            img_buf = _io.BytesIO()
            _Image.new("RGB", (240, 160), (250, 250, 248)).save(img_buf, format="JPEG", quality=88)
            jpg_bytes = img_buf.getvalue()
            sub_ids = []
            for label in ("verify_ok", "verify_crash", "verify_422"):
                up = client.post(
                    "/api/v1/submissions/upload",
                    data={"student_id": str(student["id"]), "subject": "physics", "title": label, "total_score": "5"},
                    files={"files": (f"{label}.jpg", jpg_bytes, "image/jpeg")},
                ).raise_for_status().json()
                assert up["status"] == "pending_agent"
                sub_ids.append(up["id"])

            jobs_before = ext_agent.get(
                "/api/v1/agent-bridge/jobs/next",
                headers={"Authorization": f"Bearer {issued['token']}"},
            ).raise_for_status().json()
            assert len(jobs_before) >= 3
            jid_ok, jid_crash, jid_422 = [j["id"] for j in jobs_before[:3]]

            # Security checks through live PrivateApp: Agent token MUST be rejected (403) on teacher-only cancel/retry & cross-origin release
            assert ext_agent.post(f"/api/v1/agent-bridge/jobs/{jid_ok}/cancel", headers={"Authorization": f"Bearer {issued['token']}"}).status_code == 403
            assert ext_agent.post(f"/api/v1/agent-bridge/jobs/{jid_ok}/retry", headers={"Authorization": f"Bearer {issued['token']}"}).status_code == 403
            assert ext_agent.post(
                f"/api/v1/agent-bridge/jobs/{jid_ok}/release",
                headers={"Authorization": f"Bearer {issued['token']}", "Origin": "https://evil.invalid"},
                json={"reason": "bad-origin", "retryable": True},
            ).status_code == 403

            py_bin = folder / ("runtime/python.exe" if sys.platform == "win32" else "runtime/bin/python3")
            wrk_env = {**os.environ, "LIXI_AGENT_TOKEN": issued["token"]}
            handler_1 = (
                f"import json, sys; env=json.load(sys.stdin); jid=env['job']['id']; "
                f"sys.exit(2) if jid=={jid_crash} else "
                f"print(json.dumps({{'questions':[{{'question_no':'1','max_score':5,'confidence':95,'knowledge_codes':['SP-01']}}]}})) if jid=={jid_422} else "
                f"print(json.dumps({{'ai_summary':'OK','questions':[{{'question_no':'1','max_score':5,'obtained_score':4,'is_correct':False,'confidence':0.91,'page':1,'knowledge_codes':['SP-01']}}]}}))"
            )
            p1 = subprocess.run(
                [str(py_bin), "-B", str(worker_script), "--url", str(client.base_url), "--once", "--exec", f'"{py_bin}" -c "{handler_1}"'],
                env=wrk_env, capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
            assert p1.returncode == 1, (p1.returncode, p1.stdout, p1.stderr)
            r1 = json.loads(p1.stdout)
            by_id = {x["job_id"]: x for x in r1["processed"]}
            assert by_id[jid_ok]["status"] == "submitted"
            assert by_id[jid_crash]["status"] == "handler_error" and by_id[jid_crash]["release_http_status"] == 200 and by_id[jid_crash]["release_ok"] is True and by_id[jid_crash]["released_to"] == "pending"
            assert by_id[jid_422]["status"] == "submit_rejected" and by_id[jid_422]["http_status"] == 422 and by_id[jid_422]["release_http_status"] == 200 and by_id[jid_422]["release_ok"] is True and by_id[jid_422]["released_to"] == "rejected"

            # Healthy pass 2: automatically recovers crashed job (retry_count=1 -> completed), leaves rejected job paused!
            handler_ok = (
                "import json, sys; json.load(sys.stdin); "
                "print(json.dumps({'ai_summary':'恢复成功','questions':[{'question_no':'1','max_score':5,"
                "'obtained_score':4,'is_correct':False,'confidence':0.92,'page':1,'knowledge_codes':['SP-01']}]}))"
            )
            p2 = subprocess.run(
                [str(py_bin), "-B", str(worker_script), "--url", str(client.base_url), "--once", "--exec", f'"{py_bin}" -c "{handler_ok}"'],
                env=wrk_env, capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
            assert p2.returncode == 0, (p2.returncode, p2.stdout, p2.stderr)
            r2 = json.loads(p2.stdout)
            assert [x["job_id"] for x in r2["processed"]] == [jid_crash] and r2["processed"][0]["status"] == "submitted"

            # Teacher retries rejected job -> retry_count resets to 0 -> pass 3 completes it!
            retried_j = client.post(f"/api/v1/agent-bridge/jobs/{jid_422}/retry").raise_for_status().json()
            assert retried_j["status"] == "pending" and retried_j["retry_count"] == 0
            p3 = subprocess.run(
                [str(py_bin), "-B", str(worker_script), "--url", str(client.base_url), "--once", "--exec", f'"{py_bin}" -c "{handler_ok}"'],
                env=wrk_env, capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
            assert p3.returncode == 0, (p3.returncode, p3.stdout, p3.stderr)
            r3 = json.loads(p3.stdout)
            assert [x["job_id"] for x in r3["processed"]] == [jid_422] and r3["processed"][0]["status"] == "submitted"
            for sid_sub in sub_ids:
                assert client.get(f"/api/v1/submissions/{sid_sub}").raise_for_status().json()["status"] == "review_needed"
            # Formal mastery/weak-points must remain clean prior to teacher confirmation
            diag_before_confirm = client.get(f"/api/v1/students/{student['id']}/plan?subject=physics").raise_for_status().json()
            assert diag_before_confirm.get("weak") == []

    # Verify desktop UI self-check & redacted runtime logs endpoints + live SSE streams + on-disk JSONL hygiene
    ui_sc = client.post("/api/v1/system/self-check", json={"include_bank_check": True}).raise_for_status().json()
    assert ui_sc["ok"] is True
    ui_logs = client.get("/api/v1/system/logs?level=INFO&limit=30").raise_for_status().json()
    assert ui_logs["returned"] >= 1
    sse_logs = client.get("/api/v1/system/logs/stream?level=INFO&once=true").raise_for_status()
    assert "text/event-stream" in sse_logs.headers.get("content-type", "") and "event: snapshot" in sse_logs.text
    sse_jobs = client.get("/api/v1/agent-bridge/jobs/stream?status=all&once=true").raise_for_status()
    assert "text/event-stream" in sse_jobs.headers.get("content-type", "") and "event: jobs" in sse_jobs.text
    log_jsonl = profile / "logs" / "lixi-runtime.jsonl"
    assert log_jsonl.is_file(), "Desktop runtime JSONL log should be written under profile/logs"
    assert issued["token"] not in log_jsonl.read_text(encoding="utf-8")
    print(
        f"Packaged API, isolation, Agent bridge, shutdown and question bank checks passed "
        f"(build={build_meta.get('build_id')}, service_ready_ms={service_ready_ms}, http_ready_ms={http_ready_ms})."
    )


if __name__ == "__main__":
    package = Path(sys.argv[1]).resolve()
    for path in ("uploads", "data", "backend/data", "backend/uploads"):
        assert not (package / path).exists(), path
    for item in package.rglob("*"):
        assert item.name not in {".env", "recognition.path", "session.dpapi"}, item
        assert item.suffix.lower() not in {
            ".db",
            ".sqlite",
            ".sqlite3",
            ".log",
            ".bak",
            ".key",
        }
    with tempfile.TemporaryDirectory(prefix="lixi-check-") as tmp:
        verify(package, Path(tmp))
