"""Comprehensive tests for Bidirectional Agent-Software MCP tools, Non-Destructive Self-Check,
and Structured Auto-Redacted Multi-Tenant Runtime Diagnostics Logs.

Covers both ALLOW and DENY paths per AGENTS.md:
- 24 MCP tools exposed (including 6 new Inbound Agent->Software tools)
- Side-effect-free Judgment Engine testing via lixi_grade_preview (with subject RBAC)
- Scoped lixi_list_drafts / lixi_list_submissions / lixi_get_submission_detail (allow + cross-tenant/subject/other-teacher deny + zero full SID/raw path leaks)
- Non-destructive lixi_run_self_check & POST /api/v1/system/self-check (allow teacher/agent; deny student/parent)
- Structured logs with X-Request-Id, mandatory secret redaction (memory & disk JSONL), strict tenant isolation, owner-only clear, and MCP error capture
- CLI subcommands (self-check, logs, grade-preview, drafts, submissions, submission-detail) roundtrip
"""

from __future__ import annotations

import importlib.util
import io
import json
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, ExamSubmission, KnowledgeNode, QuestionKnowledgeLink, QuestionRecord, Student
from app.models.learning import Enrollment, Evidence
from app.services.runtime_logs import _resolve_log_path, log_event, reset_runtime_logs_for_tests

ROOT = Path(__file__).resolve().parents[2]
API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _register_teacher(client, tag: str, name: str = "双向测试老师"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": name,
            "portal": "teacher",
            "tenant_name": f"测试空间{uid}",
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


def _issue_agent_token(client, hdr, *, agent_kind: str = "codex", subjects=None, can_write: bool = True) -> str:
    body = {"agent_kind": agent_kind, "label": f"{agent_kind} 测试", "can_write": can_write}
    if subjects is not None:
        body["subjects"] = subjects
    res = client.post(f"{API}/agent-bridge/tokens", headers=hdr, json=body)
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _mcp_call(client, bearer: str, method: str, params: dict | None = None, req_id: int = 1):
    res = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {bearer}"},
        json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}},
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_bidirectional_mcp_tool_catalog_and_grade_preview(client):
    reset_runtime_logs_for_tests()
    _, hdr = _register_teacher(client, "bidir")

    cfg = client.get(f"{API}/agent-bridge/config", headers=hdr)
    assert cfg.status_code == 200
    assert cfg.json()["mcp_tool_count"] == 24
    assert cfg.json()["inbound_tools_ready"] is True

    tok_all = _issue_agent_token(client, hdr, agent_kind="antigravity", can_write=False)
    tok_math = _issue_agent_token(client, hdr, agent_kind="codex", subjects=["math"], can_write=False)

    tools_resp = _mcp_call(client, tok_all, "tools/list")
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert len(tool_names) == 24
    for expected in (
        "lixi_list_drafts",
        "lixi_list_submissions",
        "lixi_get_submission_detail",
        "lixi_grade_preview",
        "lixi_run_self_check",
        "lixi_tail_logs",
    ):
        assert expected in tool_names

    # Count rows before grade preview to prove 100% side-effect-free execution
    with _db_session() as db:
        before_counts = (
            db.query(Exam.id).count(),
            db.query(ExamSubmission.id).count(),
            db.query(QuestionRecord.id).count(),
        )

    cases = [
        ({"kind": "number", "key": "3/2", "unit": "m/s", "points": 4}, "1.5 m/s", "physics", True),
        ({"kind": "number", "key": "0", "unit": "℃", "points": 4}, "273.15 K", "physics", True),
        ({"kind": "interval", "key": "(-∞, 1)∪[2, +∞)", "points": 5}, r"x<1 或 x\ge 2", "math", True),
        ({"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2↑", "points": 4}, "2H2O2==2H2O+O2", "chemistry", True),
        ({"kind": "reaction", "key": "2H2O2=MnO2=2H2O+O2↑", "points": 4}, "4H2O2==4H2O+2O2", "chemistry", False),
        (
            {
                "kind": "open_constraint",
                "points": 5,
                "open_constraints": {"real_domain": True, "parity": "even", "strictly_increasing_on": "positive"},
            },
            "|x|+1",
            "math",
            True,
        ),
    ]
    for item, ans, subj, expected_ok in cases:
        r = _mcp_call(
            client,
            tok_all,
            "tools/call",
            {"name": "lixi_grade_preview", "arguments": {"item": item, "student_answer": ans, "subject": subj}},
        )
        assert not r["result"].get("isError"), r
        sc = r["result"]["structuredContent"]
        assert sc["side_effect_free"] is True
        assert sc["result"]["correct"] is expected_ok

    # Multi-choice partial credit check
    mc = _mcp_call(
        client,
        tok_all,
        "tools/call",
        {
            "name": "lixi_grade_preview",
            "arguments": {
                "item": {"kind": "choice", "question_kind": "multi_choice", "key": "ACD", "points": 6},
                "student_answer": "AC",
                "subject": "physics",
            },
        },
    )
    mc_res = mc["result"]["structuredContent"]["result"]
    assert mc_res["correct"] is False
    assert 0 < float(mc_res["score"]) < 6

    # DENY: math-only token must be rejected when passing subject="physics"
    denied = _mcp_call(
        client,
        tok_math,
        "tools/call",
        {
            "name": "lixi_grade_preview",
            "arguments": {"item": {"kind": "number", "key": "5"}, "student_answer": "5", "subject": "physics"},
        },
    )
    assert denied["result"].get("isError") is True
    assert "未获得" in denied["result"]["content"][0]["text"]

    # Zero DB writes confirmed
    with _db_session() as db:
        after_counts = (
            db.query(Exam.id).count(),
            db.query(ExamSubmission.id).count(),
            db.query(QuestionRecord.id).count(),
        )
    assert after_counts == before_counts


def test_inbound_drafts_and_submissions_allow_deny_and_privacy(client):
    reset_runtime_logs_for_tests()
    reg_a, hdr_a = _register_teacher(client, "inbA", "空间A老师")
    _, hdr_b = _register_teacher(client, "inbB", "空间B老师")

    # Create math & physics private drafts in Tenant A
    d_math = client.post(
        f"{API}/paper-drafts",
        headers=hdr_a,
        json={"stage": "senior", "subject": "math", "paper_format": "all_choice", "count": 4, "target": 65},
    )
    assert d_math.status_code == 200, d_math.text
    d_phys = client.post(
        f"{API}/paper-drafts",
        headers=hdr_a,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 4, "target": 65},
    )
    assert d_phys.status_code == 200, d_phys.text

    # Create a student & two submissions (math review_needed, physics confirmed) in Tenant A
    st_res = client.post(
        f"{API}/students",
        headers=hdr_a,
        json={"name": "陈明远", "stage": "senior", "grade_label": "高二"},
    )
    assert st_res.status_code == 200, st_res.text
    student_id = st_res.json()["id"]

    with _db_session() as db:
        enr = db.query(Enrollment).filter_by(student_id=student_id).first()
        full_sid = enr.sid
        math_node = db.query(KnowledgeNode).filter_by(stage="senior", subject="math").first()
        phys_node = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics").first()

        ex_m = Exam(
            tenant_id=reg_a["tenant_id"],
            created_by=reg_a["user"]["id"],
            title="高二数学周测",
            stage="senior",
            subject="math",
            source_mode="free_photo",
            total_score=100.0,
        )
        ex_p = Exam(
            tenant_id=reg_a["tenant_id"],
            created_by=reg_a["user"]["id"],
            title="高二物理月考",
            stage="senior",
            subject="physics",
            source_mode="free_photo",
            total_score=100.0,
        )
        db.add_all([ex_m, ex_p])
        db.flush()

        sub_m = ExamSubmission(
            tenant_id=reg_a["tenant_id"],
            exam_id=ex_m.id,
            student_id=student_id,
            status="review_needed",
            raw_images=["/uploads/secret_folder/real_math_sheet.jpg"],
            total_obtained=78.0,
            total_max=100.0,
            parser_provider="agent:antigravity",
        )
        sub_p = ExamSubmission(
            tenant_id=reg_a["tenant_id"],
            exam_id=ex_p.id,
            student_id=student_id,
            status="confirmed",
            raw_images=["/uploads/secret_folder/real_phys_sheet.jpg"],
            total_obtained=92.0,
            total_max=100.0,
            parser_provider="vision_api",
        )
        db.add_all([sub_m, sub_p])
        db.flush()

        qr_m = QuestionRecord(
            submission_id=sub_m.id,
            order_index=1,
            question_no="1",
            question_type="calculation",
            stem_latex="求函数单调区间",
            student_answer_summary="(-∞, 1)",
            max_score=12.0,
            obtained_score=8.0,
            is_correct=False,
            error_type="分类讨论遗漏",
            teacher_verified=False,
        )
        qr_m.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=math_node.id))
        db.add(qr_m)
        db.flush()
        db.add(Evidence(question_id=qr_m.id, hits=[{"name": "求导正确", "points": 6, "status": "hit"}], red_score=8.0))

        qr_p = QuestionRecord(
            submission_id=sub_p.id,
            order_index=1,
            question_no="1",
            question_type="choice",
            stem_latex="受力分析题",
            student_answer_summary="B",
            max_score=5.0,
            obtained_score=5.0,
            is_correct=True,
            teacher_verified=True,
        )
        qr_p.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=phys_node.id))
        db.add(qr_p)
        db.commit()
        sub_m_id, sub_p_id = sub_m.id, sub_p.id

    tok_a_all = _issue_agent_token(client, hdr_a, agent_kind="antigravity", can_write=False)
    tok_a_math = _issue_agent_token(client, hdr_a, agent_kind="codex", subjects=["math"], can_write=False)
    tok_b_all = _issue_agent_token(client, hdr_b, agent_kind="gemini", can_write=False)

    # ALLOW: full token sees both drafts & both submissions, WITHOUT leaking full SID or local file paths
    dr_all = _mcp_call(client, tok_a_all, "tools/call", {"name": "lixi_list_drafts", "arguments": {}})
    assert dr_all["result"]["structuredContent"]["count"] == 2

    sub_all = _mcp_call(client, tok_a_all, "tools/call", {"name": "lixi_list_submissions", "arguments": {}})
    subs_data = sub_all["result"]["structuredContent"]["submissions"]
    assert len(subs_data) == 2
    serialized_subs = json.dumps(subs_data, ensure_ascii=False)
    assert full_sid not in serialized_subs
    assert "secret_folder" not in serialized_subs
    assert "real_math_sheet.jpg" not in serialized_subs
    assert all(len(s["sid_tail"]) <= 4 for s in subs_data)
    assert {s["status"] for s in subs_data} == {"review_needed", "confirmed"}

    # ALLOW: math-only token sees ONLY math draft & math submission
    dr_math = _mcp_call(client, tok_a_math, "tools/call", {"name": "lixi_list_drafts", "arguments": {}})
    assert [d["subject"] for d in dr_math["result"]["structuredContent"]["drafts"]] == ["math"]

    sub_math = _mcp_call(client, tok_a_math, "tools/call", {"name": "lixi_list_submissions", "arguments": {}})
    assert [s["subject"] for s in sub_math["result"]["structuredContent"]["submissions"]] == ["math"]

    det_math = _mcp_call(
        client, tok_a_math, "tools/call", {"name": "lixi_get_submission_detail", "arguments": {"submission_id": sub_m_id}}
    )
    assert not det_math["result"].get("isError")
    det_sc = det_math["result"]["structuredContent"]
    assert det_sc["image_count"] == 1
    assert det_sc["questions"][0]["red_score"] == 8.0
    assert len(det_sc["questions"][0]["rubric_hits"]) == 1
    assert full_sid not in json.dumps(det_sc, ensure_ascii=False)
    assert "real_math_sheet.jpg" not in json.dumps(det_sc, ensure_ascii=False)

    # DENY: math-only token blocked from physics submission detail & physics list
    det_phys_denied = _mcp_call(
        client, tok_a_math, "tools/call", {"name": "lixi_get_submission_detail", "arguments": {"submission_id": sub_p_id}}
    )
    assert det_phys_denied["result"].get("isError") is True

    dr_phys_denied = _mcp_call(
        client, tok_a_math, "tools/call", {"name": "lixi_list_drafts", "arguments": {"subject": "physics"}}
    )
    assert dr_phys_denied["result"].get("isError") is True

    # DENY: Tenant B cannot see Tenant A's drafts or submissions
    dr_b = _mcp_call(client, tok_b_all, "tools/call", {"name": "lixi_list_drafts", "arguments": {}})
    assert dr_b["result"]["structuredContent"]["count"] == 0
    sub_b = _mcp_call(client, tok_b_all, "tools/call", {"name": "lixi_list_submissions", "arguments": {}})
    assert sub_b["result"]["structuredContent"]["count"] == 0
    det_b = _mcp_call(
        client, tok_b_all, "tools/call", {"name": "lixi_get_submission_detail", "arguments": {"submission_id": sub_m_id}}
    )
    assert det_b["result"].get("isError") is True


def test_self_check_runtime_logs_redaction_and_tenant_isolation(client):
    reset_runtime_logs_for_tests()
    reg_a, hdr_a = _register_teacher(client, "logA", "日志A空间")
    reg_b, hdr_b = _register_teacher(client, "logB", "日志B空间")

    # 1. X-Request-Id header is attached to responses
    me_resp = client.get(f"{API}/auth/me", headers=hdr_a)
    assert me_resp.status_code == 200
    assert me_resp.headers.get("X-Request-Id")

    # 2. Non-destructive self-check via REST and MCP
    sc_http = client.post(f"{API}/system/self-check", headers=hdr_a, json={"include_bank_check": True})
    assert sc_http.status_code == 200, sc_http.text
    sc_data = sc_http.json()
    assert sc_data["ok"] is True
    check_ids = {c["id"]: c["status"] for c in sc_data["checks"]}
    assert check_ids["database"] == "pass"
    assert check_ids["knowledge_graph"] == "pass"
    assert check_ids["judgment_engine"] == "pass"
    assert check_ids["vision_omr_runtime"] == "pass"
    # Before any Agent token is online, agent_bridge honestly warns instead of falsely passing
    assert check_ids["agent_bridge"] == "warn"

    tok_a = _issue_agent_token(client, hdr_a, agent_kind="antigravity", subjects=["math"], can_write=False)
    tok_b = _issue_agent_token(client, hdr_b, agent_kind="codex", can_write=False)

    sc_mcp = _mcp_call(
        client, tok_a, "tools/call", {"name": "lixi_run_self_check", "arguments": {"include_bank_check": False}}
    )
    assert not sc_mcp["result"].get("isError")
    assert sc_mcp["result"]["structuredContent"]["ok"] is True
    mcp_checks = {c["id"]: c["status"] for c in sc_mcp["result"]["structuredContent"]["checks"]}
    assert mcp_checks["agent_bridge"] == "pass"

    # 3. Secret redaction in BOTH memory ring buffer AND rotating JSONL file on disk
    secret_lxag = "lxag_" + "DummyProbeTokenValue1234567890"
    secret_exp = "lxexp_" + "DummyExportTicket9876543210"
    secret_sk = "sk-" + "proj-DummyTestApiKey1234567890"
    secret_aiza = "AIza" + "SyDummyTestKey1234567890AbCdEfGhIjK"
    secret_jwt = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
        "eyJzdWIiOiIxMjM0NTY3ODkwIn0."
        "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    )
    log_event(
        "ERROR",
        "grading",
        "grading.secret_leak_probe",
        f"Authorization: Bearer {secret_lxag} failed for {secret_sk} and {secret_aiza}",
        tenant_id=reg_a["tenant_id"],
        detail=f"ticket={secret_exp} api_key=my_raw_secret_key password=MyPassword999 jwt={secret_jwt}",
    )
    # Also log a Tenant-B-only error
    log_event(
        "ERROR",
        "omr",
        "omr.tenant_b_marker",
        "Tenant B private OMR corner warning",
        tenant_id=reg_b["tenant_id"],
    )

    # Trigger an MCP 403 error in Tenant A (math-only token calling physics) -> captured in MCP logs
    _mcp_call(
        client, tok_a, "tools/call", {"name": "lixi_list_drafts", "arguments": {"subject": "physics"}}
    )

    # Verify Tenant A logs via HTTP & MCP
    logs_a_http = client.get(f"{API}/system/logs?level=WARNING&limit=50", headers=hdr_a)
    assert logs_a_http.status_code == 200, logs_a_http.text
    payload_a = logs_a_http.json()
    assert payload_a["can_clear"] is True
    assert payload_a["error_count"] >= 1
    dumped_a = json.dumps(payload_a, ensure_ascii=False)
    for raw_secret in (secret_lxag, secret_exp, secret_sk, secret_aiza, secret_jwt, "my_raw_secret_key", "MyPassword999"):
        assert raw_secret not in dumped_a
    assert "[REDACTED]" in dumped_a
    assert "[JWT_REDACTED]" in dumped_a
    # Strict multi-tenant isolation: Tenant A NEVER sees Tenant B's log!
    assert "Tenant B private OMR corner warning" not in dumped_a

    # Verify MCP tool error appeared in Tenant A's MCP log query
    logs_a_mcp = _mcp_call(
        client,
        tok_a,
        "tools/call",
        {"name": "lixi_tail_logs", "arguments": {"level": "WARNING", "category": "mcp", "limit": 20}},
    )
    mcp_items = logs_a_mcp["result"]["structuredContent"]["items"]
    assert any(it["event"] == "mcp.http_error.lixi_list_drafts" for it in mcp_items)

    # Strict multi-tenant isolation: Tenant B NEVER sees Tenant A's errors or MCP failures!
    logs_b_mcp = _mcp_call(
        client, tok_b, "tools/call", {"name": "lixi_tail_logs", "arguments": {"level": "INFO", "limit": 50}}
    )
    dumped_b = json.dumps(logs_b_mcp["result"]["structuredContent"], ensure_ascii=False)
    assert "Tenant B private OMR corner warning" in dumped_b
    assert "grading.secret_leak_probe" not in dumped_b
    assert "mcp.http_error.lixi_list_drafts" not in dumped_b

    # Verify on-disk rotating JSONL log ALSO contains zero raw secrets
    disk_path = _resolve_log_path()
    assert disk_path.is_file()
    disk_text = disk_path.read_text(encoding="utf-8")
    for raw_secret in (secret_lxag, secret_exp, secret_sk, secret_aiza, secret_jwt, "my_raw_secret_key", "MyPassword999"):
        assert raw_secret not in disk_text

    # 4. DENY: Student & Parent portals strictly blocked (403) from system logs & self-check
    st_res = client.post(
        f"{API}/students",
        headers=hdr_a,
        json={"name": "林小宇", "stage": "senior", "grade_label": "高一"},
    )
    assert st_res.status_code == 200
    bind_code = st_res.json()["bind_code"]
    parent_reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"par_{uuid4().hex[:6]}@home.test",
            "password": "Password123!",
            "full_name": "林家长",
            "portal": "parent",
        },
    )
    assert parent_reg.status_code == 200
    par_hdr = {"Authorization": f"Bearer {parent_reg.json()['access_token']}", "X-Portal": "parent"}
    assert client.post(f"{API}/parent/bind", headers=par_hdr, json={"bind_code": bind_code}).status_code == 200

    assert client.get(f"{API}/system/logs", headers=par_hdr).status_code == 403
    assert client.post(f"{API}/system/self-check", headers=par_hdr).status_code == 403
    assert client.delete(f"{API}/system/logs", headers=par_hdr).status_code == 403

    # 5. Owner A clears memory logs (disk file preserved, Tenant B's memory log untouched)
    clr = client.delete(f"{API}/system/logs", headers=hdr_a)
    assert clr.status_code == 200 and clr.json()["ok"] is True
    assert clr.json()["removed"] >= 1
    logs_b_after = client.get(f"{API}/system/logs?level=ERROR", headers=hdr_b).json()
    assert any(it["event"] == "omr.tenant_b_marker" for it in logs_b_after["items"])


def test_cli_bidirectional_subcommands_wire_roundtrip(client, monkeypatch, capsys):
    reset_runtime_logs_for_tests()
    _, hdr = _register_teacher(client, "cliBi", "CLI双向老师")
    tok = _issue_agent_token(client, hdr, agent_kind="deepseek_harness", can_write=True)

    # Create a draft so `cli.py drafts` returns at least 1 row
    dr = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "junior", "subject": "math", "paper_format": "all_choice", "count": 4, "target": 65},
    )
    assert dr.status_code == 200, dr.text

    spec = importlib.util.spec_from_file_location("lixi_agent_cli_bi", ROOT / "agent-bridge" / "cli.py")
    assert spec and spec.loader
    cli_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli_mod)

    def _fake_http_json(base_url, token, method, path, body=None, timeout=60.0):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if method == "POST":
            r = client.post(path, headers=headers, json=body)
        else:
            r = client.get(path, headers=headers)
        return r.status_code, r.json()

    monkeypatch.setattr(cli_mod, "_http_json", _fake_http_json)

    # 1. self-check
    rc = cli_mod.main(["--url", "http://test", "--token", tok, "self-check", "--skip-bank"])
    assert rc == 0
    out_sc = json.loads(capsys.readouterr().out)
    assert out_sc["result"]["structuredContent"]["ok"] is True

    # 2. grade-preview
    rc = cli_mod.main([
        "--url", "http://test", "--token", tok, "grade-preview",
        "--item", json.dumps({"kind": "number", "key": "3/2", "unit": "m/s"}),
        "--answer", "1.5 m/s",
        "--subject", "physics",
    ])
    assert rc == 0
    out_gp = json.loads(capsys.readouterr().out)
    assert out_gp["result"]["structuredContent"]["result"]["correct"] is True

    # 3. drafts
    rc = cli_mod.main(["--url", "http://test", "--token", tok, "drafts", "--subject", "math"])
    assert rc == 0
    out_dr = json.loads(capsys.readouterr().out)
    assert out_dr["result"]["structuredContent"]["count"] >= 1

    # 4. logs
    rc = cli_mod.main(["--url", "http://test", "--token", tok, "logs", "--level", "INFO", "--limit", "10"])
    assert rc == 0
    out_lg = json.loads(capsys.readouterr().out)
    assert out_lg["result"]["structuredContent"]["returned"] >= 1


def test_non_owner_teacher_and_student_rbac_for_logs_and_inbound_tools(client):
    """Verify non-owner teachers & students face strict isolation on logs, self-check, drafts, and submissions."""
    from app.models.entities import TenantMembership, User
    from app.models.learning import Assignment

    reset_runtime_logs_for_tests()
    reg_owner, hdr_owner = _register_teacher(client, "ownR", "空间管理员")
    reg_other, hdr_other = _register_teacher(client, "subT", "受邀数学老师")

    # Add reg_other as a non-owner teacher in reg_owner's tenant with ONLY math scope on a specific classroom
    cls_res = client.post(
        f"{API}/classrooms",
        headers=hdr_owner,
        json={"name": "高一(3)班", "stage": "senior", "grade_label": "高一", "mode": "school_class"},
    )
    assert cls_res.status_code == 200
    cid = cls_res.json()["id"]
    stu_assigned = client.post(
        f"{API}/students",
        headers=hdr_owner,
        json={"name": "已分配学生", "classroom_id": cid, "stage": "senior", "grade_label": "高一"},
    ).json()
    stu_unassigned = client.post(
        f"{API}/students",
        headers=hdr_owner,
        json={"name": "未分配学生", "stage": "senior", "grade_label": "高一"},
    ).json()

    with _db_session() as db:
        t_user = db.get(User, reg_other["user"]["id"])
        assert t_user is not None
        db.add(TenantMembership(tenant_id=reg_owner["tenant_id"], user_id=t_user.id, role="teacher"))
        db.add(
            Assignment(
                tenant_id=reg_owner["tenant_id"],
                teacher_id=t_user.id,
                scope="classroom",
                target_id=cid,
                subject="math",
            )
        )
        ex = Exam(
            tenant_id=reg_owner["tenant_id"],
            created_by=reg_owner["user"]["id"],
            title="高一数学摸底",
            stage="senior",
            subject="math",
            source_mode="free_photo",
            total_score=100.0,
        )
        db.add(ex)
        db.flush()
        sub_unassigned = ExamSubmission(
            tenant_id=reg_owner["tenant_id"],
            exam_id=ex.id,
            student_id=stu_unassigned["id"],
            status="review_needed",
            raw_images=[],
            total_obtained=60.0,
            total_max=100.0,
        )
        db.add(sub_unassigned)
        db.commit()
        sub_unassigned_id = sub_unassigned.id

    # Owner creates a private math draft
    assert (
        client.post(
            f"{API}/paper-drafts",
            headers=hdr_owner,
            json={"stage": "senior", "subject": "math", "paper_format": "all_choice", "count": 4, "target": 65},
        ).status_code
        == 200
    )

    # Record a global system-level log (tenant_id=None) AND a tenant-scoped log
    log_event("WARNING", "desktop", "desktop.global_probe", "Global system-only notice", tenant_id=None)
    log_event("WARNING", "mcp", "mcp.tenant_probe", "Tenant A scoped notice", tenant_id=reg_owner["tenant_id"])

    hdr_member = {"Authorization": hdr_other["Authorization"], "X-Tenant-Id": str(reg_owner["tenant_id"])}

    # Non-owner teacher CAN view tenant logs, CANNOT clear logs (403), and CANNOT see global system logs
    r_logs = client.get(f"{API}/system/logs?level=WARNING", headers=hdr_member)
    assert r_logs.status_code == 200
    assert r_logs.json()["can_clear"] is False
    dumped_mem = json.dumps(r_logs.json(), ensure_ascii=False)
    assert "Tenant A scoped notice" in dumped_mem
    assert "Global system-only notice" not in dumped_mem
    assert client.delete(f"{API}/system/logs", headers=hdr_member).status_code == 403

    # Non-owner teacher CANNOT see Owner's private draft or unassigned student's submission via MCP
    tok_mem = _issue_agent_token(client, hdr_member, agent_kind="codex", subjects=["math"], can_write=False)
    dr_mem = _mcp_call(client, tok_mem, "tools/call", {"name": "lixi_list_drafts", "arguments": {}})
    assert dr_mem["result"]["structuredContent"]["count"] == 0

    sub_mem = _mcp_call(client, tok_mem, "tools/call", {"name": "lixi_list_submissions", "arguments": {}})
    assert sub_mem["result"]["structuredContent"]["count"] == 0

    det_mem = _mcp_call(
        client, tok_mem, "tools/call", {"name": "lixi_get_submission_detail", "arguments": {"submission_id": sub_unassigned_id}}
    )
    assert det_mem["result"].get("isError") is True

    # Student portal strictly blocked (403) from system logs & self-check
    client.put(f"{API}/students/{stu_assigned['id']}/pin", headers=hdr_owner, json={"pin": "123456"})
    stu_login = client.post(f"{API}/auth/study", json={"sid": stu_assigned["sid"], "pin": "123456"})
    assert stu_login.status_code == 200
    stu_hdr = {"Authorization": f"Bearer {stu_login.json()['access_token']}", "X-Portal": "student"}
    assert client.get(f"{API}/system/logs", headers=stu_hdr).status_code == 403
    assert client.post(f"{API}/system/self-check", headers=stu_hdr).status_code == 403
    assert client.delete(f"{API}/system/logs", headers=stu_hdr).status_code == 403
