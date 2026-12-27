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
                with httpx.Client(
                    base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30
                ) as client:
                    check_http(client, token, folder, service_ready_ms)
            finally:
                child.stdin.close()
                child.wait(timeout=15)
            assert child.returncode == 0
    assert (profile / "data/study_diag.db").is_file()
    assert not list((profile / "uploads").iterdir())


def check_http(client: httpx.Client, token: str, folder: Path, service_ready_ms: int):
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
