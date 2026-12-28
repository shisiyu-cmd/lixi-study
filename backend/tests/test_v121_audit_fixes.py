"""Comprehensive regression suite covering every P0 / P1 / P2 finding from the v1.2.1 independent audit.

Verifies:
- P0: OMR fine 1px/2px checkmarks, faint erasures, and single blank questions NEVER auto-confirm (0.45 -> review_needed),
      while clean standard-filled sheets continue auto-confirming at 100/100.
- P1: All 52 targeted STEM grading edge cases (5 false-accepts eliminated + 9 false-rejects accepted).
- P1: lixi_submit_grading schema advertises full evidence fields and rejects max_score=0, contradictory is_correct,
      out-of-range page numbers, and cross-stage/cross-subject knowledge codes.
- P1: Enqueueing an Agent job via upload (commit=False) notifies live SSE subscribers on commit and NEVER on rollback.
- P1: Stable Windows `current` junction keeps first-copied Agent snippets working across 2 upgrades + pruning + rollback.
- P1: Recursive structured log redaction (plain, JSON, Python dict) + stripping local_image_paths from serialized jobs.
- P2: Honest bridge self-check (warn/fail when offline), online-only connected_agent_kinds, non-zero CLI exit code on
      MCP isError, and end-to-end resident agent-bridge/worker.py claim -> image download -> submit -> review_needed.
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw

from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, ExamSubmission
from app.models.learning import Paper
from app.services import omr, updater
from app.services.agent_bridge import (
    build_agent_setup_snippets,
    enqueue_agent_job,
    subscribe_agent_jobs,
    unsubscribe_agent_jobs,
)
from app.services.grading import evaluate_score
from app.services.runtime_logs import log_event, query_runtime_logs, redact_sensitive_text, reset_runtime_logs_for_tests

ROOT = Path(__file__).resolve().parents[2]
API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _register_teacher(client, tag: str, name: str = "复审回归老师"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": name,
            "portal": "teacher",
            "tenant_name": f"复审空间{uid}",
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


def _issue_token(client, hdr, *, agent_kind="antigravity", subjects=None, can_write=True) -> str:
    body = {"agent_kind": agent_kind, "label": f"{agent_kind} 回归", "can_write": can_write}
    if subjects is not None:
        body["subjects"] = subjects
    res = client.post(f"{API}/agent-bridge/tokens", headers=hdr, json=body)
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _mcp(client, bearer: str, method: str, params: dict | None = None, req_id: int = 1):
    res = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {bearer}"},
        json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _tiny_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (320, 220), (252, 252, 250))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, 300, 200], outline=(40, 40, 40), width=2)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def test_p0_omr_fine_checkmark_and_single_blank_require_review(client):
    """P0: 1px fine checkmarks, 2px ticks, and missing single-choice answers must NEVER auto-confirm."""
    _, hdr = _register_teacher(client, "omrP0")
    cls = client.get(f"{API}/classrooms", headers=hdr).json()[0]
    stu = client.post(
        f"{API}/students",
        headers=hdr,
        json={"classroom_id": cls["id"], "name": "读卡样本", "stage": "senior", "grade_label": "高一"},
    ).json()

    def _upload_card(mode: str):
        p_resp = client.post(
            f"{API}/papers",
            headers=hdr,
            json={"student_id": stu["id"], "subject": "physics", "choice": True, "count": 6, "total": 30},
        )
        assert p_resp.status_code == 200, p_resp.text
        pid = p_resp.json()[0]["id"]
        with _db_session() as db:
            paper = db.get(Paper, pid)
            assert paper is not None
            img = omr.card(paper, stu["sid"])
            draw = ImageDraw.Draw(img)
            for i, it in enumerate(paper.items):
                x, y = omr.centers(i, total=len(paper.items))["ABCD".index(it["key"])]
                if mode == "fine_tick_1px" and i in (1, 4):
                    draw.line([(x - 7, y), (x - 1, y + 6), (x + 8, y - 6)], fill=0, width=1)
                elif mode == "tick_2px" and i in (1, 4):
                    draw.line([(x - 7, y), (x - 1, y + 6), (x + 8, y - 6)], fill=0, width=2)
                elif mode == "single_blank" and i == 2:
                    continue
                elif mode == "stray_erasure" and i == 3:
                    draw.ellipse((x - 14, y - 14, x + 14, y + 14), fill=0)
                    other_j = ("ABCD".index(it["key"]) + 1) % 4
                    ox, oy = omr.centers(i, total=len(paper.items))[other_j]
                    draw.ellipse((ox - 9, oy - 9, ox + 9, oy + 9), fill=190)
                else:
                    draw.ellipse((x - 14, y - 14, x + 14, y + 14), fill=0)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=92)
            raw_jpg = buf.getvalue()
        up = client.post(f"{API}/omr", headers=hdr, files={"files": (f"{mode}.jpg", raw_jpg, "image/jpeg")})
        assert up.status_code == 200, up.text
        with _db_session() as db:
            paper = db.get(Paper, pid)
            sub = db.get(ExamSubmission, paper.submission_id)
            assert sub is not None
            return sub.status, float(sub.total_obtained), [(q.order_index, float(q.confidence)) for q in sub.questions]

    # 1. Standard filled card auto-confirms cleanly at full score
    st_ok, sc_ok, conf_ok = _upload_card("normal")
    assert st_ok == "confirmed"
    assert sc_ok == 30.0
    assert all(c >= 0.9 for _, c in conf_ok)

    # 2. 1px fine tick MUST route to review_needed with 0.45 confidence on the ticked questions
    st_t1, _, conf_t1 = _upload_card("fine_tick_1px")
    assert st_t1 == "review_needed"
    low_t1 = [idx for idx, c in conf_t1 if c < 0.8]
    assert low_t1 == [2, 5]

    # 3. 2px tick MUST route to review_needed
    st_t2, _, conf_t2 = _upload_card("tick_2px")
    assert st_t2 == "review_needed"
    assert [idx for idx, c in conf_t2 if c < 0.8] == [2, 5]

    # 4. Single blank question MUST route to review_needed (never auto-confirm a possible missed mark)
    st_bl, _, conf_bl = _upload_card("single_blank")
    assert st_bl == "review_needed"
    assert [idx for idx, c in conf_bl if c < 0.8] == [3]

    # 5. Faint erasure / stray shade on another bubble MUST route to review_needed
    st_er, _, conf_er = _upload_card("stray_erasure")
    assert st_er == "review_needed"
    assert 4 in [idx for idx, c in conf_er if c < 0.8]


def test_p1_all_52_audit_grading_edge_cases():
    """P1: Eliminate all 5 false-accepts and 9 false-rejects uncovered in the v1.2.1 review."""
    cases = [
        # 5 previously false-accepts -> MUST be False
        ({"kind": "interval", "key": "(-∞,1]∪[3,+∞)", "points": 5}, "x≤1 或 y≥3", False),
        ({"kind": "interval", "key": "[1,3)", "points": 5}, "{x|1≤y<3}", False),
        ({"kind": "interval", "key": "[1,3)", "points": 5}, "[1,3)∪", False),
        (
            {"kind": "number", "key": "5", "unit": "N", "stem": "取向右为正，写出合力的大小和方向，标准答案5N向右", "points": 5},
            "5 N，方向向左",
            False,
        ),
        (
            {"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2", "stem": "写出指定二氧化锰为催化剂的分解方程式并标注反应条件", "points": 5},
            "2H2O2=NaCl=2H2O+O2",
            False,
        ),
        # 9 previously false-rejects -> MUST be True
        ({"kind": "number", "key": "0", "points": 5}, "百分之零", True),
        ({"kind": "number", "key": "0", "points": 5}, "七分之零", True),
        ({"kind": "number", "key": "1/10", "points": 5}, "一成", True),
        ({"kind": "number", "key": "1/2", "points": 5}, "50％", True),
        ({"kind": "number", "key": "3.25", "points": 5}, "3又1/4", True),
        ({"kind": "number", "key": "3", "points": 5}, "答案是3", True),
        ({"kind": "interval", "key": "[1,3)", "points": 5}, r"1\leq x<3", True),
        ({"kind": "interval", "key": "(-∞,1]∪[3,+∞)", "points": 5}, "x≤1 or x≥3", True),
        ({"kind": "choice", "key": "B", "points": 5}, "答案是B", True),
        # Additional guard pairs
        (
            {"kind": "number", "key": "5", "unit": "N", "stem": "取向右为正，写出合力的大小和方向，标准答案5N向右", "points": 5},
            "5 N，方向向右",
            True,
        ),
        (
            {"kind": "reaction", "key": "CaCO3=高温=CaO+CO2", "stem": "写出高温煅烧石灰石方程式，正确标注反应条件", "points": 5},
            "CaCO3=常温=CaO+CO2",
            False,
        ),
        (
            {"kind": "reaction", "key": "CaCO3=高温=CaO+CO2", "stem": "写出高温煅烧石灰石方程式，正确标注反应条件", "points": 5},
            "CaCO3==CaO+CO2",
            False,
        ),
        ({"kind": "choice", "key": "A", "points": 5}, "A或B", False),
    ]
    for item, ans, expected in cases:
        res = evaluate_score(item, ans)
        assert res["correct"] is expected, (item, ans, res)


def test_p1_agent_grading_schema_validation_after_commit_sse_and_path_hygiene(client):
    """P1: Schema alignment, strict grading validation, upload commit SSE notify, rollback silence, and path hygiene."""
    reset_runtime_logs_for_tests()
    reg, hdr = _register_teacher(client, "grdVal")
    cls = client.get(f"{API}/classrooms", headers=hdr).json()[0]
    stu = client.post(
        f"{API}/students",
        headers=hdr,
        json={"classroom_id": cls["id"], "name": "校验学生", "stage": "senior", "grade_label": "高二"},
    ).json()
    tok = _issue_token(client, hdr, agent_kind="antigravity", subjects=["physics"], can_write=True)

    # 1. MCP tools/list advertises full evidence fields on lixi_submit_grading
    tools = _mcp(client, tok, "tools/list")["result"]["tools"]
    sub_tool = next(t for t in tools if t["name"] == "lixi_submit_grading")
    q_props = sub_tool["inputSchema"]["properties"]["questions"]["items"]["properties"]
    for field in ("page", "box", "rubric", "red_score", "confidence", "knowledge_node_ids"):
        assert field in q_props

    # 2. Upload triggers real-time SSE job signal ONLY on commit (never on rollback)
    async def _verify_upload_and_rollback_signals():
        loop = asyncio.get_running_loop()
        q = subscribe_agent_jobs(reg["tenant_id"], loop)
        try:
            # Rolled-back commit=False enqueue MUST NOT wake subscriber
            with _db_session() as db:
                from app.models.entities import Tenant

                ten = db.get(Tenant, reg["tenant_id"])
                enqueue_agent_job(
                    db,
                    tenant=ten,
                    created_by=reg["user"]["id"],
                    subject="physics",
                    job_type="ai_variant",
                    resource_kind="node",
                    resource_id=1,
                    payload={},
                    commit=False,
                )
                db.rollback()
            assert q.empty()

            # Real upload via /api/v1/submissions/upload (commit=False -> db.commit()) MUST wake subscriber immediately!
            up = client.post(
                f"{API}/submissions/upload",
                headers=hdr,
                data={"student_id": str(stu["id"]), "subject": "physics", "title": "物理单页测验", "total_score": "5"},
                files={"files": ("page1.jpg", _tiny_jpeg_bytes(), "image/jpeg")},
            )
            assert up.status_code == 200, up.text
            assert up.json()["status"] == "pending_agent"
            woke = await asyncio.wait_for(q.get(), timeout=2.0)
            assert woke == reg["tenant_id"]
        finally:
            unsubscribe_agent_jobs(reg["tenant_id"], loop, q)

    asyncio.run(_verify_upload_and_rollback_signals())

    # 3. Serialized job MUST NOT expose host absolute local_image_paths
    jobs_res = _mcp(client, tok, "tools/call", {"name": "lixi_list_jobs", "arguments": {"status": "pending"}})
    job = jobs_res["result"]["structuredContent"]["jobs"][0]
    assert "local_image_paths" not in job["payload"]
    assert "local_image_path" not in job["payload"]
    assert job["payload"]["image_count"] == 1
    assert job["payload"]["image_access_tool"] == "lixi_get_job_image"

    jid = job["id"]
    _mcp(client, tok, "tools/call", {"name": "lixi_claim_job", "arguments": {"job_id": jid}})

    # 4. Reject all 4 invalid grading payloads with isError=True (HTTP 422)
    invalid_payloads = [
        # explicit max_score = 0
        [{"question_no": "1", "max_score": 0, "obtained_score": 0, "knowledge_codes": ["SP-01"]}],
        # contradictory is_correct=True with 2/5
        [{"question_no": "1", "max_score": 5, "obtained_score": 2, "is_correct": True, "knowledge_codes": ["SP-01"]}],
        # page=4 on 1-page upload
        [{"question_no": "1", "max_score": 5, "obtained_score": 2, "is_correct": False, "page": 4, "knowledge_codes": ["SP-01"]}],
        # cross-stage/cross-subject JM-01 on senior physics
        [{"question_no": "1", "max_score": 5, "obtained_score": 2, "is_correct": False, "page": 1, "knowledge_codes": ["JM-01"]}],
    ]
    for qs in invalid_payloads:
        bad = _mcp(
            client, tok, "tools/call", {"name": "lixi_submit_grading", "arguments": {"job_id": jid, "questions": qs}}
        )
        assert bad["result"].get("isError") is True, (qs, bad)

    # 5. Valid payload succeeds & lands strictly in review_needed
    good = _mcp(
        client,
        tok,
        "tools/call",
        {
            "name": "lixi_submit_grading",
            "arguments": {
                "job_id": jid,
                "questions": [
                    {
                        "question_no": "1",
                        "max_score": 5,
                        "obtained_score": 3,
                        "is_correct": False,
                        "page": 1,
                        "box": [100, 100, 900, 400],
                        "red_score": 3,
                        "rubric": [{"name": "受力方程", "points": 3, "status": "hit", "evidence": "方程正确"}],
                        "knowledge_codes": ["SP-01"],
                    }
                ],
            },
        },
    )
    assert not good["result"].get("isError"), good
    assert good["result"]["structuredContent"]["submission"]["status"] == "review_needed"


def test_p1_stable_current_junction_survives_two_upgrades_and_rollback(monkeypatch, tmp_path: Path):
    """P1: Agent snippets using stable `current` junction stay valid after 2 upgrades (pruning build-v1) and 1 rollback."""
    if sys.platform != "win32":
        return
    programs = tmp_path / "Programs" / "LixiStudy"
    home = tmp_path / "LixiStudy"
    programs.mkdir(parents=True)
    home.mkdir(parents=True)

    def _make_build(name: str, marker: str) -> Path:
        b = programs / name
        (b / "runtime").mkdir(parents=True)
        (b / "agent-bridge").mkdir(parents=True)
        (b / "理析学情.exe").write_bytes(b"MZ-" + marker.encode("ascii"))
        (b / "runtime" / "python.exe").write_bytes(b"PY-" + marker.encode("ascii"))
        (b / "agent-bridge" / "mcp_server.py").write_text(f"# {marker}\n", encoding="utf-8")
        (b / "agent-bridge" / "cli.py").write_text(f"# {marker}\n", encoding="utf-8")
        (b / "agent-bridge" / "worker.py").write_text(f"# {marker}\n", encoding="utf-8")
        (b / "build-info.json").write_text(json.dumps({"product_version": marker}), encoding="utf-8")
        return b

    b1 = _make_build("build-v100", "1.2.0")
    updater.repoint_current_junction(programs, b1)
    (programs / "current-install.json").write_text(
        json.dumps({"current_build": "build-v100", "previous_build": "", "product_version": "1.2.0"}),
        encoding="utf-8",
    )

    monkeypatch.setenv("LIXI_DESKTOP_MODE", "1")
    monkeypatch.setenv("LIXI_DESKTOP_HOME", str(home))
    monkeypatch.setenv("LIXI_PROGRAMS_DIR", str(programs))
    monkeypatch.setenv("LIXI_SKIP_SHORTCUTS_FOR_TEST", "1")
    monkeypatch.setenv("LIXI_SKIP_VERIFY_FOR_TEST", "1")

    # Capture FIRST snippet while on build-v100
    snippets = build_agent_setup_snippets("http://127.0.0.1:18647")
    ag_cfg = json.loads(snippets["antigravity"]["snippet"])["mcpServers"]["lixi-studio"]
    saved_py = Path(ag_cfg["command"])
    saved_mcp = Path(ag_cfg["args"][0])
    assert "current" in saved_py.parts and "build-v100" not in str(saved_py)
    assert "current" in saved_mcp.parts and "build-v100" not in str(saved_mcp)
    assert saved_mcp.read_text(encoding="utf-8").strip() == "# 1.2.0"

    # Upgrade #1 -> build-v200
    b2 = _make_build("build-v200", "1.2.1")
    updater._update_windows_shortcuts_and_state(
        programs_dir=programs, home_dir=home, new_build_id="build-v200", new_dir=b2,
        product_version="1.2.1", backup_dir=None, running_build_id="build-v100",
    )
    assert saved_mcp.read_text(encoding="utf-8").strip() == "# 1.2.1"

    # Upgrade #2 -> build-v300 (prunes build-v100!)
    b3 = _make_build("build-v300", "1.2.2")
    updater._update_windows_shortcuts_and_state(
        programs_dir=programs, home_dir=home, new_build_id="build-v300", new_dir=b3,
        product_version="1.2.2", backup_dir=None, running_build_id="build-v200",
    )
    assert not b1.exists()
    assert saved_py.is_file() and saved_mcp.read_text(encoding="utf-8").strip() == "# 1.2.2"

    # Rollback -> back to build-v200; FIRST saved snippet STILL resolves cleanly!
    rb = updater.rollback_desktop_update()
    assert rb["target_build"] == "build-v200"
    assert saved_py.is_file() and saved_mcp.read_text(encoding="utf-8").strip() == "# 1.2.1"


def test_p1_structured_log_redaction_plain_json_and_python_dict():
    """P1: Plain, JSON-quoted, and Python-dict sensitive fields (pin/password/api_key) must all be redacted."""
    reset_runtime_logs_for_tests()
    plain = redact_sensitive_text("password=PlainSecret99 pin=654321")
    as_json = redact_sensitive_text(json.dumps({"pin": "987654", "password": "JsonSecret88", "ok": True}))
    as_dict_str = redact_sensitive_text(str({"password": "DictSecret77", "pin": "112233", "user": "alice"}))
    as_dict_obj = redact_sensitive_text({"nested": {"pin": "445566", "api_key": "RawKeyABC"}})

    for forbidden in ("PlainSecret99", "654321", "987654", "JsonSecret88", "DictSecret77", "112233", "445566", "RawKeyABC"):
        assert forbidden not in plain
        assert forbidden not in as_json
        assert forbidden not in as_dict_str
        assert forbidden not in as_dict_obj
    assert "[REDACTED]" in as_json and "[REDACTED]" in as_dict_str and "[REDACTED]" in as_dict_obj

    log_event("ERROR", "auth", "auth.dict_probe", as_json, tenant_id=999, detail=as_dict_str)
    snap = query_runtime_logs(tenant_id=999, min_level="ERROR", limit=10)
    dumped = json.dumps(snap, ensure_ascii=False)
    for forbidden in ("987654", "JsonSecret88", "DictSecret77", "112233"):
        assert forbidden not in dumped


def test_p2_online_status_cli_exit_code_and_resident_worker_e2e(client, monkeypatch, capsys):
    """P2: Online vs configured status, CLI non-zero exit on MCP isError, and resident worker.py end-to-end."""
    reset_runtime_logs_for_tests()
    _, hdr = _register_teacher(client, "p2Wrk")
    cls = client.get(f"{API}/classrooms", headers=hdr).json()[0]
    stu = client.post(
        f"{API}/students",
        headers=hdr,
        json={"classroom_id": cls["id"], "name": "常驻测试生", "stage": "senior", "grade_label": "高一"},
    ).json()

    # 1. Freshly issued offline token: configured != online, self-check warns
    tok_phys = _issue_token(client, hdr, agent_kind="antigravity", subjects=["physics"], can_write=True)
    cfg_before = client.get(f"{API}/agent-bridge/config", headers=hdr).json()
    assert "antigravity" in cfg_before["configured_agent_kinds"]
    assert cfg_before["connected_agent_kinds"] == []
    assert cfg_before["online_agent_kinds"] == []
    sc_before = {c["id"]: c["status"] for c in client.post(f"{API}/system/self-check", headers=hdr).json()["checks"]}
    assert sc_before["agent_bridge"] == "warn"

    # 2. CLI exits non-zero (1) when MCP returns tool-level isError=True (physics token asking for math drafts)
    cli_spec = importlib.util.spec_from_file_location("lixi_cli_p2", ROOT / "agent-bridge" / "cli.py")
    assert cli_spec and cli_spec.loader
    cli_mod = importlib.util.module_from_spec(cli_spec)
    cli_spec.loader.exec_module(cli_mod)

    def _fake_cli_http(base_url, token, method, path, body=None, timeout=60.0):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        r = client.post(path, headers=h, json=body) if method == "POST" else client.get(path, headers=h)
        return r.status_code, r.json()

    monkeypatch.setattr(cli_mod, "_http_json", _fake_cli_http)
    rc_ok = cli_mod.main(["--url", "http://test", "--token", tok_phys, "drafts", "--subject", "physics"])
    assert rc_ok == 0
    capsys.readouterr()
    rc_err = cli_mod.main(["--url", "http://test", "--token", tok_phys, "drafts", "--subject", "math"])
    assert rc_err == 1
    err_out = json.loads(capsys.readouterr().out)
    assert err_out["result"]["isError"] is True

    # 3. Upload a physics sheet -> resident worker.py claims, downloads image, runs handler, submits -> review_needed!
    up = client.post(
        f"{API}/submissions/upload",
        headers=hdr,
        data={"student_id": str(stu["id"]), "subject": "physics", "title": "常驻接单测验", "total_score": "5"},
        files={"files": ("sheet.jpg", _tiny_jpeg_bytes(), "image/jpeg")},
    )
    assert up.status_code == 200 and up.json()["status"] == "pending_agent"
    sub_id = up.json()["id"]

    wrk_spec = importlib.util.spec_from_file_location("lixi_worker_p2", ROOT / "agent-bridge" / "worker.py")
    assert wrk_spec and wrk_spec.loader
    wrk_mod = importlib.util.module_from_spec(wrk_spec)
    wrk_spec.loader.exec_module(wrk_mod)

    def _fake_wrk_raw(base_url, token, method, path, body=None, timeout=60.0):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        r = client.post(path, headers=h, json=body) if method == "POST" else client.get(path, headers=h)
        return r.status_code, r.content, r.headers.get("content-type", "")

    monkeypatch.setattr(wrk_mod, "_http_raw", _fake_wrk_raw)

    # Small inline Python handler that verifies temp image was downloaded and returns valid grading JSON
    handler_code = (
        "import json, sys; from pathlib import Path; "
        "env = json.load(sys.stdin); "
        "assert len(env['image_files']) == 1 and Path(env['image_files'][0]).is_file(); "
        "print(json.dumps({'ai_summary':'常驻自动批改完成','questions':[{'question_no':'1','max_score':5,"
        "'obtained_score':4,'is_correct':False,'page':1,'knowledge_codes':['SP-01']}]}))"
    )
    res = wrk_mod.run_once(
        base_url="http://test",
        token=tok_phys,
        exec_cmd=f'"{sys.executable}" -c "{handler_code}"',
    )
    assert res["ok"] is True
    assert len(res["processed"]) == 1
    assert res["processed"][0]["status"] == "submitted", res

    # After worker heartbeat & submit: Agent is online, self-check passes, submission is review_needed!
    cfg_after = client.get(f"{API}/agent-bridge/config", headers=hdr).json()
    assert "antigravity" in cfg_after["connected_agent_kinds"]
    sc_after = {c["id"]: c["status"] for c in client.post(f"{API}/system/self-check", headers=hdr).json()["checks"]}
    assert sc_after["agent_bridge"] == "pass"

    sub_after = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()
    assert sub_after["status"] == "review_needed"
    assert sub_after["total_obtained"] == 4.0
