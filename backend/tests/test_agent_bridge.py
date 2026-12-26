"""Comprehensive tests for the Agent-First multi-Agent bridge (Antigravity, Gemini, Doubao, DeepSeek Harness, Codex).

Covers:
- Default Agent-First priority & multi-Agent selection persistence
- Scoped SHA-256 hashed Agent tokens (subject allow/deny, read-only deny, cross-tenant deny, student deny, instant revoke)
- Backup hygiene (agent_tokens scrubbed in backup DB; agent_jobs tenant-isolated)
- Full ai_variant lifecycle with deterministic SymPy, distinct-option, stem-family dedup & revision-lock gates
- Full grade_submission lifecycle over Streamable HTTP /mcp strictly enforcing review_needed (never auto-confirmed)
- OpenAI/DeepSeek tools-schema, OpenAPI 3.1 plugin manifest, SEP-1865 MCP App resource, and Antigravity plugin.json schema
- Real stdio/CLI wire roundtrip of agent-bridge/mcp_server.py and agent-bridge/cli.py
"""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from app.api.maintenance import _prune_backup_db_to_tenant
from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, ExamSubmission, KnowledgeNode
from app.models.learning import AgentJob, AgentToken
from app.services.agent_bridge import WORKBENCH_APP_URI, hash_agent_token

ROOT = Path(__file__).resolve().parents[2]
API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _setup_teacher(client, tag: str, name: str = "桥接老师"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": name,
            "portal": "teacher",
            "tenant_name": f"验收空间{uid}",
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


def _create_physics_draft(client, hdr):
    res = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 4, "target": 65},
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_agent_first_default_and_multi_agent_selection(client):
    _, hdr = _setup_teacher(client, "mode")

    cfg = client.get(f"{API}/agent-bridge/config", headers=hdr)
    assert cfg.status_code == 200, cfg.text
    data = cfg.json()
    assert data["ai_execution_mode"] == "agent_first"
    assert data["preferred_agent"] == "antigravity"
    catalog_ids = {a["id"] for a in data["agent_catalog"]}
    for required in ("antigravity", "gemini", "doubao", "deepseek_harness", "codex", "claude_code", "custom"):
        assert required in catalog_ids
    for snippet_key in ("antigravity", "codex", "gemini", "doubao", "deepseek_harness", "claude_code"):
        assert snippet_key in data["setup_snippets"]
        assert data["setup_snippets"][snippet_key]["snippet"]

    # Switch priority & preferred Agent across all requested platforms
    for mode, agent in [
        ("agent_only", "doubao"),
        ("agent_first", "deepseek_harness"),
        ("agent_first", "codex"),
        ("agent_first", "gemini"),
        ("api_first", "any"),
    ]:
        upd = client.put(
            f"{API}/agent-bridge/config",
            headers=hdr,
            json={"ai_execution_mode": mode, "preferred_agent": agent},
        )
        assert upd.status_code == 200, upd.text
        assert upd.json()["ai_execution_mode"] == mode
        assert upd.json()["preferred_agent"] == agent

    # Also surfaced in /system/ai-settings
    ai_cfg = client.get(f"{API}/system/ai-settings", headers=hdr)
    assert ai_cfg.status_code == 200
    assert ai_cfg.json()["ai_execution_mode"] == "api_first"
    assert ai_cfg.json()["preferred_agent"] == "any"

    # Unknown Agent rejected
    bad = client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "nonexistent_bot"},
    )
    assert bad.status_code == 422


def test_agent_token_security_rbac_cross_tenant_and_backup_scrubbing(client, tmp_path):
    reg_a, hdr_a = _setup_teacher(client, "secA", "空间A老师")
    reg_b, hdr_b = _setup_teacher(client, "secB", "空间B老师")

    # Student role cannot access agent-bridge management
    cid = client.get(f"{API}/classrooms", headers=hdr_a).json()[0]["id"]
    stu_res = client.post(
        f"{API}/students",
        headers=hdr_a,
        json={"classroom_id": cid, "name": "测试学生甲", "stage": "senior", "grade_label": "高二"},
    )
    assert stu_res.status_code == 200, stu_res.text
    stu_obj = stu_res.json()
    client.put(f"{API}/students/{stu_obj['id']}/pin", headers=hdr_a, json={"pin": "123456"})
    stu_login = client.post(f"{API}/auth/study", json={"sid": stu_obj["sid"], "pin": "123456"})
    assert stu_login.status_code == 200, stu_login.text
    stu_hdr = {"Authorization": f"Bearer {stu_login.json()['access_token']}", "X-Portal": "student"}
    assert client.get(f"{API}/agent-bridge/config", headers=stu_hdr).status_code == 403
    assert client.post(f"{API}/agent-bridge/tokens", headers=stu_hdr, json={"agent_kind": "codex"}).status_code == 403

    # Issue physics-only writable token for Tenant A
    tok_res = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_a,
        json={"agent_kind": "codex", "label": "物理专用 Codex", "subjects": ["physics"], "can_write": True},
    )
    assert tok_res.status_code == 200, tok_res.text
    raw_phys = tok_res.json()["token"]
    tok_id = tok_res.json()["id"]
    assert raw_phys.startswith("lxag_")

    # Verify DB stores ONLY SHA-256 hash, never raw token
    with _db_session() as db:
        row = db.get(AgentToken, tok_id)
        assert row is not None
        assert row.token_hash == hash_agent_token(raw_phys)
        assert raw_phys not in (row.token_prefix or "")
        live_db_file = Path(str(db.get_bind().url.database))

    phys_hdr = {"Authorization": f"Bearer {raw_phys}"}
    hb = client.post(f"{API}/agent-bridge/heartbeat", headers=phys_hdr)
    assert hb.status_code == 200
    assert hb.json()["ok"] is True

    # Allowed subject via MCP: physics draft succeeds
    ok_draft = client.post(
        "/mcp",
        headers=phys_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "lixi_create_draft", "arguments": {"stage": "senior", "subject": "physics", "count": 3}},
        },
    )
    assert ok_draft.status_code == 200
    assert not ok_draft.json()["result"].get("isError")

    # Denied subject via MCP: math draft rejected (403 mapped to MCP isError=True)
    deny_math = client.post(
        "/mcp",
        headers=phys_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "lixi_create_draft", "arguments": {"stage": "senior", "subject": "math", "count": 3}},
        },
    )
    assert deny_math.status_code == 200
    assert deny_math.json()["result"]["isError"] is True
    assert "未获得 math 学科授权" in deny_math.json()["result"]["content"][0]["text"]

    # Read-only token cannot claim or create draft
    ro_res = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_a,
        json={"agent_kind": "gemini", "label": "只读审阅", "subjects": ["physics"], "can_write": False},
    )
    assert ro_res.status_code == 200
    ro_hdr = {"Authorization": f"Bearer {ro_res.json()['token']}"}
    draft_a = _create_physics_draft(client, hdr_a)
    job_a = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr_a,
        json={"job_type": "ai_variant", "target_agent": "any", "resource_kind": "draft", "resource_id": draft_a["id"], "slot_index": 0},
    ).json()
    assert client.get(f"{API}/agent-bridge/jobs/next", headers=ro_hdr).status_code == 200
    assert client.post(f"{API}/agent-bridge/jobs/{job_a['id']}/claim", headers=ro_hdr).status_code == 403

    # Cross-tenant isolation: Tenant B's token cannot see or claim Tenant A's job
    tok_b = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_b,
        json={"agent_kind": "codex", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    draft_b = _create_physics_draft(client, hdr_b)
    job_b = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr_b,
        json={"job_type": "ai_variant", "target_agent": "any", "resource_kind": "draft", "resource_id": draft_b["id"], "slot_index": 0},
    ).json()
    b_hdr = {"Authorization": f"Bearer {tok_b}"}
    b_jobs = client.get(f"{API}/agent-bridge/jobs/next", headers=b_hdr).json()
    assert all(j["id"] != job_a["id"] for j in b_jobs)
    assert client.post(f"{API}/agent-bridge/jobs/{job_a['id']}/claim", headers=b_hdr).status_code == 404

    # Backup hygiene: tenant backup DB must scrub ALL agent_tokens and prune other-tenant agent_jobs
    bak_db = tmp_path / "pruned_tenant_a.db"
    src_conn = sqlite3.connect(str(live_db_file))
    conn = sqlite3.connect(str(bak_db))
    try:
        src_conn.backup(conn)
        src_conn.close()
        assert conn.execute("SELECT COUNT(*) FROM agent_tokens").fetchone()[0] >= 2
        _prune_backup_db_to_tenant(conn, int(reg_a["tenant_id"]))
        conn.commit()
        tok_cnt = conn.execute("SELECT COUNT(*) FROM agent_tokens").fetchone()[0]
        assert tok_cnt == 0, "Backup DB must never contain agent_tokens!"
        job_ids = {r[0] for r in conn.execute("SELECT id FROM agent_jobs").fetchall()}
        assert job_a["id"] in job_ids and job_b["id"] not in job_ids
        tenants_in_bak = conn.execute("SELECT COUNT(*) FROM tenants").fetchone()[0]
        assert tenants_in_bak == 1
    finally:
        conn.close()

    # Instant revocation
    rev = client.delete(f"{API}/agent-bridge/tokens/{tok_id}", headers=hdr_a)
    assert rev.status_code == 200 and rev.json()["revoked"] is True
    assert client.post(f"{API}/agent-bridge/heartbeat", headers=phys_hdr).status_code == 401


def test_variant_job_verification_gates_and_revision_lock(client):
    _, hdr = _setup_teacher(client, "var")
    draft = _create_physics_draft(client, hdr)
    orig_stem = draft["items"][0]["stem"]

    ds_tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "deepseek_harness", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    doubao_tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "doubao", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    ds_hdr = {"Authorization": f"Bearer {ds_tok}"}
    db_hdr = {"Authorization": f"Bearer {doubao_tok}"}

    job_res = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={
            "job_type": "ai_variant",
            "target_agent": "deepseek_harness",
            "resource_kind": "draft",
            "resource_id": draft["id"],
            "slot_index": 0,
            "expected_revision": draft["revision"],
        },
    )
    assert job_res.status_code == 200, job_res.text
    job = job_res.json()
    assert job["target_agent"] == "deepseek_harness"
    assert f"#{job['id']}" in job["prompt"]

    # Targeted job is visible to deepseek_harness, hidden from doubao
    assert len(client.get(f"{API}/agent-bridge/jobs/next", headers=db_hdr).json()) == 0
    next_jobs = client.get(f"{API}/agent-bridge/jobs/next", headers=ds_hdr).json()
    assert len(next_jobs) == 1 and next_jobs[0]["id"] == job["id"]

    # Claim
    claim = client.post(f"{API}/agent-bridge/jobs/{job['id']}/claim", headers=ds_hdr)
    assert claim.status_code == 200 and claim.json()["status"] == "claimed"

    # Gate 1: Reject duplicate choices
    bad_dup = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=ds_hdr,
        json={
            "stem": "高铁列车进站前由高速匀减速滑行并记录位移与时间关系，求 4 s 末瞬时速度大小。",
            "choices": ["12 m/s", "12 m/s", "18 m/s", "24 m/s"],
            "key": "A",
            "solution": "根据匀变速直线运动速度时间公式可得末速度为 12 m/s。",
        },
    )
    assert bad_dup.status_code == 422

    # Gate 2: Reject mismatched SymPy answer_value
    bad_sympy = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=ds_hdr,
        json={
            "stem": "复兴号动车以 20 m/s 进站并以 2 m/s^2 匀减速，4 s 末速度是多少？",
            "choices": ["12", "14", "16", "18"],
            "key": "B",
            "answer_value": "12",
            "solution": "v = 20 - 2*4 = 12 m/s，故应选 A，此处故意误标 B 验证本地拦截。",
        },
    )
    assert bad_sympy.status_code == 422
    assert "验算不通过" in bad_sympy.json()["detail"]

    # Gate 3: Reject same-family renumbering (exact same stem template)
    bad_same = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=ds_hdr,
        json={
            "stem": orig_stem,
            "choices": ["11", "22", "33", "44"],
            "key": "A",
            "answer_value": "11",
            "solution": "这是直接复用原题干模板，必须被本地题族去重拦截。",
        },
    )
    assert bad_same.status_code == 422
    assert "同一问法模板" in bad_same.json()["detail"]

    # Gate 4: Valid contextual variant passes arithmetic sandbox & lands in teacher-approval queue (NEVER silently overwrites draft)
    good = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=ds_hdr,
        json={
            "stem": "【高铁制动情境】某动车进站测试中初速度为 $28\\,\\text{m/s}$，恒定刹车加速度大小为 $4\\,\\text{m/s}^2$，经过 $3\\,\\text{s}$ 时的瞬时速度大小为（单位：$\\text{m/s}$）（　　）",
            "choices": ["16", "12", "20", "40"],
            "key": "A",
            "answer_value": "16",
            "verify_expr": "28 - 4*3",
            "solution": "刹车未停止时间 $t_0=28/4=7\\,\\text{s}>3\\,\\text{s}$，由 $v=v_0-at=28-4\\times 3=16\\,\\text{m/s}$，选 A。",
            "context_carrier": "高铁进站制动测试",
        },
    )
    assert good.status_code == 200, good.text
    gdata = good.json()
    assert gdata["job"]["status"] == "completed"
    assert gdata["job"]["result"]["applied_directly"] is False
    assert gdata["job"]["result"]["arithmetic_verified"] is True
    assert gdata["job"]["result"]["verified"] is False
    assert gdata["paper"]["revision"] == draft["revision"]

    # Teacher explicitly approves & applies the validated candidate
    approved = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/approve",
        headers=hdr,
        json={"expected_revision": draft["revision"]},
    )
    assert approved.status_code == 200, approved.text
    adata = approved.json()
    assert adata["paper"]["revision"] == draft["revision"] + 1
    assert adata["paper"]["items"][0]["provider"] == "agent:deepseek_harness"
    assert adata["paper"]["items"][0]["verified"] is True
    assert adata["paper"]["items"][0]["teacher_approved"] is True
    assert "高铁制动情境" in adata["paper"]["items"][0]["stem"]
    # Old mismatched diagram from the original problem must never bleed into a brand-new scenario variant
    assert not adata["paper"]["items"][0].get("figure_svg")

    # Gate 5: Optimistic revision conflict returns 409 when expected_revision is stale
    stale_job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={
            "job_type": "ai_variant",
            "target_agent": "deepseek_harness",
            "resource_kind": "draft",
            "resource_id": draft["id"],
            "slot_index": 0,
            "expected_revision": draft["revision"],  # stale revision!
        },
    ).json()
    conflict = client.post(
        f"{API}/agent-bridge/jobs/{stale_job['id']}/submit",
        headers=ds_hdr,
        json={
            "stem": "【舰载机弹射情境】舰载机由静止开始匀加速，加速度为 $15\\,\\text{m/s}^2$，经过 $2\\,\\text{s}$ 达到的速度大小为（单位：$\\text{m/s}$）（　　）",
            "choices": ["30", "15", "45", "60"],
            "key": "A",
            "answer_value": "30",
            "verify_expr": "15 * 2",
            "solution": "由 $v=at=15\\times 2=30\\,\\text{m/s}$，选 A。",
        },
    )
    assert conflict.status_code == 409


def test_mcp_grading_strictly_lands_in_review_needed_and_protocol_discovery(client):
    reg, hdr = _setup_teacher(client, "grade")
    cid = client.get(f"{API}/classrooms", headers=hdr).json()[0]["id"]
    stu = client.post(
        f"{API}/students",
        headers=hdr,
        json={"classroom_id": cid, "name": "拍卷测试生", "stage": "senior", "grade_label": "高二"},
    ).json()

    # Create a pending exam submission in test DB
    with _db_session() as db:
        tenant_id = reg["tenant_id"]
        node = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics").first()
        assert node is not None
        exam = Exam(
            tenant_id=tenant_id,
            created_by=reg["user"]["id"],
            subject="physics",
            stage="senior",
            source_mode="upload",
            title="物理周测拍卷",
            total_score=10,
        )
        db.add(exam)
        db.flush()
        sub = ExamSubmission(
            tenant_id=tenant_id,
            exam_id=exam.id,
            student_id=stu["id"],
            status="pending",
            raw_images=["sample_page_1.jpg"],
        )
        db.add(sub)
        db.commit()
        sub_id = sub.id
        node_code = node.code

    db_tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "doubao", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    db_hdr = {"Authorization": f"Bearer {db_tok}"}

    job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={"job_type": "grade_submission", "target_agent": "doubao", "resource_kind": "submission", "resource_id": sub_id},
    ).json()

    # Out-of-bounds score must be rejected
    bad_grade = client.post(
        "/mcp",
        headers=db_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_grading",
                "arguments": {
                    "job_id": job["id"],
                    "questions": [{"question_no": "1", "max_score": 5, "obtained_score": 9}],
                },
            },
        },
    )
    assert bad_grade.status_code == 200
    assert bad_grade.json()["result"]["isError"] is True

    # Valid Agent grading writes strictly review_needed & teacher_verified=False
    ok_grade = client.post(
        "/mcp",
        headers=db_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_grading",
                "arguments": {
                    "job_id": job["id"],
                    "ai_summary": "第 1 题正确，第 2 题单位换算漏乘 10^-2。",
                    "questions": [
                        {
                            "question_no": "1",
                            "max_score": 5,
                            "obtained_score": 5,
                            "is_correct": True,
                            "student_answer_summary": "A",
                            "knowledge_codes": [node_code],
                        },
                        {
                            "question_no": "2",
                            "max_score": 5,
                            "obtained_score": 2,
                            "is_correct": False,
                            "error_type": "calculation",
                            "student_answer_summary": "40",
                            "ai_analysis": "厘米未换算为米导致偏差",
                            "knowledge_codes": [node_code],
                        },
                    ],
                },
            },
        },
    )
    assert ok_grade.status_code == 200, ok_grade.text
    res_sc = ok_grade.json()["result"]["structuredContent"]
    assert res_sc["submission"]["status"] == "review_needed"
    assert res_sc["submission"]["total_obtained"] == 7.0

    # Double-check via Teacher Submission detail API
    detail = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()
    assert detail["status"] == "review_needed"
    assert detail["parser_provider"] == "agent:doubao"
    assert len(detail["questions"]) == 2
    assert all(q["teacher_verified"] is False for q in detail["questions"])

    # Protocol discovery: OpenAI tools-schema, OpenAPI 3.1, MCP initialize/tools/resources
    ts = client.get(f"{API}/agent-bridge/tools-schema")
    assert ts.status_code == 200
    t_names = {t["function"]["name"] for t in ts.json()["tools"]}
    assert {"lixi_list_jobs", "lixi_claim_job", "lixi_submit_variant", "lixi_submit_grading", "lixi_create_draft"} <= t_names

    oa = client.get(f"{API}/agent-bridge/openapi-plugin.json")
    assert oa.status_code == 200
    assert oa.json()["openapi"] == "3.1.0"
    assert "/mcp" in oa.json()["paths"]

    init_r = client.post("/mcp", headers=db_hdr, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_r.status_code == 200
    assert init_r.json()["result"]["serverInfo"]["name"] == "lixi-studio-mcp"

    notif_r = client.post("/mcp", headers=db_hdr, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert notif_r.status_code == 202

    tools_r = client.post("/mcp", headers=db_hdr, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    wb_tool = next(t for t in tools_r.json()["result"]["tools"] if t["name"] == "lixi_open_workbench")
    assert wb_tool["_meta"]["ui"]["resourceUri"] == WORKBENCH_APP_URI
    assert wb_tool["_meta"]["com.google.antigravity/ui"]["entrypoints"]

    res_list = client.post("/mcp", headers=db_hdr, json={"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
    assert res_list.json()["result"]["resources"][0]["uri"] == WORKBENCH_APP_URI

    res_read = client.post(
        "/mcp",
        headers=db_hdr,
        json={"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": WORKBENCH_APP_URI}},
    )
    html = res_read.json()["result"]["contents"][0]["text"]
    assert "ui/initialize" in html and "lixi_list_jobs" in html


def test_agent_bridge_package_files_stdio_and_cli_wire_protocol(client, monkeypatch):
    """Validate standalone agent-bridge/ plugin manifest, stdio MCP bridge, and JSON CLI."""
    plugin_json = ROOT / "agent-bridge" / "configs" / "antigravity-plugin" / "plugin.json"
    manifest = json.loads(plugin_json.read_text(encoding="utf-8"))
    allowed_keys = {"name", "description", "logo", "suggestedPrompts", "displayName", "version", "author", "homepage", "repository", "disabled"}
    assert set(manifest.keys()) <= allowed_keys
    assert manifest["name"] == "lixi-studio"
    assert len(manifest["suggestedPrompts"]) == 3
    assert (ROOT / "agent-bridge" / "configs" / "antigravity-plugin" / "mcp_server.py").exists()
    assert (ROOT / "agent-bridge" / "configs" / "antigravity-plugin" / "skills" / "lixi-studio" / "SKILL.md").exists()

    _, hdr = _setup_teacher(client, "wire")
    tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "antigravity", "subjects": ["physics", "math"], "can_write": True},
    ).json()["token"]

    # Load agent-bridge/mcp_server.py dynamically and route its urllib calls through FastAPI TestClient
    spec_mcp = importlib.util.spec_from_file_location("lixi_mcp_server", ROOT / "agent-bridge" / "mcp_server.py")
    mcp_mod = importlib.util.module_from_spec(spec_mcp)
    spec_mcp.loader.exec_module(mcp_mod)

    class _FakeResp:
        def __init__(self, status: int, body: bytes):
            self.status = status
            self._body = body

        def read(self):
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=60.0):
        path = req.full_url.replace("http://testserver", "")
        headers = dict(req.header_items())
        method = req.get_method()
        data = req.data
        r = client.request(method, path, headers=headers, content=data)
        return _FakeResp(r.status_code, r.content)

    monkeypatch.setattr(mcp_mod.urllib.request, "urlopen", _fake_urlopen)

    # Simulate stdio session: initialize -> notification -> tools/list -> ping
    stdin_lines = "\n".join([
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
    ]) + "\n"
    fake_in = io.StringIO(stdin_lines)
    fake_out = io.StringIO()
    monkeypatch.setattr(sys, "stdin", fake_in)
    monkeypatch.setattr(sys, "stdout", fake_out)
    rc = mcp_mod.run_stdio_loop("http://testserver", tok, "antigravity")
    assert rc == 0
    out_msgs = [json.loads(line) for line in fake_out.getvalue().strip().splitlines()]
    # Notification emits no response, so exactly 3 JSON-RPC responses
    assert [m["id"] for m in out_msgs] == [1, 2, 3]
    assert out_msgs[0]["result"]["serverInfo"]["name"] == "lixi-studio-mcp"
    assert len(out_msgs[2]["result"]["tools"]) >= 8

    # Also test agent-bridge/cli.py heartbeat + tools-schema
    spec_cli = importlib.util.spec_from_file_location("lixi_agent_cli", ROOT / "agent-bridge" / "cli.py")
    cli_mod = importlib.util.module_from_spec(spec_cli)
    spec_cli.loader.exec_module(cli_mod)
    monkeypatch.setattr(cli_mod.urllib.request, "urlopen", _fake_urlopen)

    cli_out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", cli_out)
    rc_hb = cli_mod.main(["--url", "http://testserver", "--token", tok, "heartbeat"])
    assert rc_hb == 0
    assert json.loads(cli_out.getvalue())["ok"] is True

    cli_out2 = io.StringIO()
    monkeypatch.setattr(sys, "stdout", cli_out2)
    rc_ts = cli_mod.main(["--url", "http://testserver", "tools-schema"])
    assert rc_ts == 0
    assert len(json.loads(cli_out2.getvalue())["tools"]) >= 8


def _sample_png_bytes() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_all_seven_ai_capabilities_route_through_selected_agent_zero_api_key(client):
    """Picking an Agent in Settings routes ALL 7 AI calls across the entire app through that Agent (0 API Key)."""
    reg, hdr = _setup_teacher(client, "all7", "全站Agent老师")
    cid = client.get(f"{API}/classrooms", headers=hdr).json()[0]["id"]
    stu = client.post(
        f"{API}/students",
        headers=hdr,
        json={"classroom_id": cid, "name": "全站验收生", "stage": "senior", "grade_label": "高二"},
    ).json()
    client.put(f"{API}/students/{stu['id']}/pin", headers=hdr, json={"pin": "123456"})
    stu_tok = client.post(f"{API}/auth/study", json={"sid": stu["sid"], "pin": "123456"}).json()["access_token"]
    stu_hdr = {"Authorization": f"Bearer {stu_tok}", "X-Portal": "student"}

    # Before issuing an Agent token, global_routing_active is False (keeps unconfigured fail-closed intact)
    cfg0 = client.get(f"{API}/agent-bridge/config", headers=hdr).json()
    assert cfg0["global_routing_active"] is False

    # Select Gemini in Settings & issue a scoped token -> ALL 7 capabilities flip to -> Gemini
    upd = client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "gemini"},
    )
    assert upd.status_code == 200
    tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "gemini", "label": "全站 Gemini", "subjects": ["physics", "math"], "can_write": True},
    ).json()["token"]
    g_hdr = {"Authorization": f"Bearer {tok}"}

    cfg1 = client.get(f"{API}/agent-bridge/config", headers=hdr).json()
    assert cfg1["global_routing_active"] is True
    assert len(cfg1["routing_matrix"]) == 7
    assert all(r["route"] == "agent" and r["target_agent"] == "gemini" for r in cfg1["routing_matrix"])

    # Capability #7: Connectivity test routes through selected Agent (0 API Key)
    tv = client.post(f"{API}/system/test-vision", headers=hdr)
    assert tv.status_code == 200 and tv.json()["ok"] is True and tv.json()["mode"] == "agent"

    # Lookup a senior physics node
    with _db_session() as db:
        node = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics").first()
        assert node is not None
        node_id, node_code = node.id, node.code

    # Capability #1A: Single exam photo upload (/submissions/upload) routes through Gemini
    png = _sample_png_bytes()
    up_res = client.post(
        f"{API}/submissions/upload",
        headers=hdr,
        data={"student_id": str(stu["id"]), "subject": "physics", "title": "高二物理月考卷", "total_score": "100"},
        files=[("files", ("exam1.png", png, "image/png"))],
    )
    assert up_res.status_code == 200, up_res.text
    sub = up_res.json()
    assert sub["status"] == "pending_agent"
    assert sub["parser_provider"] == "agent:gemini:pending"
    # Cannot confirm while still pending_agent with no questions
    assert client.put(f"{API}/submissions/{sub['id']}/review", headers=hdr, json={"questions": [], "confirm": True}).status_code == 409

    # Capability #1B & #1C: SSE upload-stream & batch-free also route through Gemini (0 API Key)
    stream_res = client.post(
        f"{API}/submissions/upload-stream",
        headers=hdr,
        data={"student_id": str(stu["id"]), "subject": "physics", "title": "家长端拍卷", "total_score": "100"},
        files=[("files", ("p1.png", png, "image/png"))],
    )
    assert stream_res.status_code == 200 and '"status": "pending_agent"' in stream_res.text

    batch_res = client.post(
        f"{API}/submissions/batch-free",
        headers=hdr,
        data={"subject": "physics", "title": "整班自由拍卷", "student_ids": json.dumps([stu["id"]]), "total_score": "100"},
        files=[("files", ("b1.png", png, "image/png"))],
    )
    assert batch_res.status_code == 200 and '"status": "pending_agent"' in batch_res.text

    # Gemini pulls the grading job via MCP and submits grading -> lands strictly in review_needed
    jobs_res = client.post(
        "/mcp",
        headers=g_hdr,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_list_jobs", "arguments": {"status": "pending", "job_type": "grade_submission"}}},
    ).json()
    grade_job = next(j for j in jobs_res["result"]["structuredContent"]["jobs"] if j["resource_id"] == sub["id"])
    assert grade_job["target_agent"] == "gemini"

    g_sub = client.post(
        "/mcp",
        headers=g_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_grading",
                "arguments": {
                    "job_id": grade_job["id"],
                    "ai_summary": "主方程列写正确，计算漏掉负号。",
                    "questions": [
                        {
                            "question_no": "1",
                            "question_type": "calculation",
                            "stem_latex": "求斜面滑块加速度",
                            "student_answer_summary": "a = g sin30 = 5 m/s^2",
                            "max_score": 10,
                            "obtained_score": 7,
                            "is_correct": False,
                            "error_type": "calculation",
                            "knowledge_codes": [node_code],
                        }
                    ],
                },
            },
        },
    ).json()
    assert not g_sub["result"].get("isError")
    detail_after = client.get(f"{API}/submissions/{sub['id']}", headers=hdr).json()
    assert detail_after["status"] == "review_needed"
    assert detail_after["parser_provider"] == "agent:gemini"
    qid = detail_after["questions"][0]["id"]

    # Attach rubric steps to that question so Capability #2 (review_hints) exercises full subjective rubric check
    from app.models.learning import Evidence

    with _db_session() as db:
        db.add(Evidence(question_id=qid, hits=[{"name": "受力分析与主方程", "points": 5}, {"name": "代入计算结论", "points": 5}]))
        db.commit()

    # Capability #2: Review page AI pregrade (?mode=model) routes through Gemini & stays strictly read-only
    pre_res = client.post(f"{API}/submissions/{sub['id']}/ai-pregrade?mode=model", headers=hdr)
    assert pre_res.status_code == 200, pre_res.text
    pre_data = pre_res.json()
    assert pre_data["mode"] == "agent" and pre_data["agent_queued"] is True
    hints_job_id = pre_data["agent_job"]["id"]
    assert pre_data["agent_job"]["target_agent"] == "gemini"

    hints_sub = client.post(
        "/mcp",
        headers=g_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_review_hints",
                "arguments": {
                    "job_id": hints_job_id,
                    "items": [{"id": qid, "checks": ["命中：已正确列出牛顿第二定律方程", "部分命中：漏写方向符号"]}],
                },
            },
        },
    ).json()
    assert not hints_sub["result"].get("isError")
    # Confirm read-only invariant: score & review_needed status unchanged!
    still_review = client.get(f"{API}/submissions/{sub['id']}", headers=hdr).json()
    assert still_review["status"] == "review_needed"
    assert still_review["questions"][0]["obtained_score"] == 7.0
    job_hints_check = client.get(f"{API}/agent-bridge/jobs/{hints_job_id}", headers=hdr).json()
    assert job_hints_check["status"] == "completed"
    assert str(qid) in job_hints_check["result"]["suggestions"]

    # Capability #3: Knowledge Library single-node AI variant (/papers/ai-variant) routes through Gemini
    var_res = client.post(f"{API}/papers/ai-variant", headers=hdr, json={"node_id": node_id, "tier": "medium", "choice": True})
    assert var_res.status_code == 200, var_res.text
    var_data = var_res.json()
    assert var_data["agent_queued"] is True
    var_job_id = var_data["agent_job"]["id"]
    var_sub = client.post(
        "/mcp",
        headers=g_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_variant",
                "arguments": {
                    "job_id": var_job_id,
                    "stem": "【磁悬浮测试情境】磁悬浮试验车以 $18\\,\\text{m/s}$ 匀减速制动，加速度大小 $3\\,\\text{m/s}^2$，经过 $4\\,\\text{s}$ 时速度大小为（　　）",
                    "choices": ["6 m/s", "9 m/s", "12 m/s", "30 m/s"],
                    "key": "A",
                    "answer_value": "6",
                    "verify_expr": "18 - 3*4",
                    "solution": "由 $v=v_0-at=18-3\\times 4=6\\,\\text{m/s}$，故选 A。",
                },
            },
        },
    ).json()
    assert not var_sub["result"].get("isError")
    assert client.get(f"{API}/agent-bridge/jobs/{var_job_id}", headers=hdr).json()["result"]["variant"]["provider"] == "agent:gemini"

    # Capability #4: Private Bank AI Innovative Question (/my-bank/ai-innovate) routes through Gemini
    inn_res = client.post(
        f"{API}/my-bank/ai-innovate",
        headers=hdr,
        json={"node_id": node_id, "background_material": "2026年国产高铁再生制动能量回收测试场景", "innovation_type": "tech_context"},
    )
    assert inn_res.status_code == 200, inn_res.text
    inn_data = inn_res.json()
    assert inn_data["agent_queued"] is True
    inn_job_id = inn_data["agent_job"]["id"]
    inn_sub = client.post(
        "/mcp",
        headers=g_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_innovate_question",
                "arguments": {
                    "job_id": inn_job_id,
                    "stem": "【高铁再生制动探究】某列复兴号测试列车质量为 $m$，由 $v_0$ 匀减速至静止，测得制动距离为 $x$，试求平均制动力及再生回收能量表达式。",
                    "solution": "由动能定理 $-F x = 0 - \\frac{1}{2}mv_0^2$ 得 $F=\\frac{mv_0^2}{2x}$。",
                    "key": "F=mv_0^2/(2x)",
                    "points": 12,
                    "context_carrier": "高铁再生制动",
                },
            },
        },
    ).json()
    assert not inn_sub["result"].get("isError")
    inn_done = client.get(f"{API}/agent-bridge/jobs/{inn_job_id}", headers=hdr).json()
    assert inn_done["status"] == "completed" and inn_done["result"]["item"]["provider"] == "agent:gemini"

    # Capability #5: Knowledge Library Textbook Distillation (/knowledge/distill) routes through Gemini
    dis_res = client.post(
        f"{API}/knowledge/distill",
        headers=hdr,
        json={
            "node_id": node_id,
            "textbook_book": "人教版高中物理必修第一册",
            "section_title": "匀变速直线运动规律",
            "raw_text": "物体沿直线做匀变速运动时，速度随时间均匀变化，位移等于速度时间图像与时间轴围成的面积。",
        },
    )
    assert dis_res.status_code == 200, dis_res.text
    assert dis_res.json()["agent_queued"] is True
    dis_job_id = dis_res.json()["agent_job"]["id"]
    dis_sub = client.post(
        "/mcp",
        headers=g_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_knowledge_card",
                "arguments": {
                    "job_id": dis_job_id,
                    "core_concepts": ["匀变速直线运动速度与位移关系"],
                    "applicable_conditions": ["加速度恒定且运动方向未反向停顿"],
                    "problem_models": ["刹车停顿时间预判模型"],
                    "common_pitfalls": ["未先求停车时间直接代公式"],
                },
            },
        },
    ).json()
    assert not dis_sub["result"].get("isError")
    card_after = client.get(f"{API}/knowledge/cards/{node_id}", headers=hdr).json()
    assert "Gemini" in (card_after["card"]["source_note"] or "")

    # Capability #6: Student handwritten step photo check (/papers/{pid}/grade-step-photo) routes through Gemini
    paper_res = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"mode": "single", "student_id": stu["id"], "subject": "physics", "paper_format": "all_essay", "count": 1, "target": 65},
    )
    assert paper_res.status_code == 200, paper_res.text
    paper = paper_res.json()[0]
    step_res = client.post(
        f"{API}/papers/{paper['id']}/grade-step-photo",
        headers=stu_hdr,
        data={"item_index": "0"},
        files={"file": ("handwriting.png", png, "image/png")},
    )
    assert step_res.status_code == 200, step_res.text
    step_data = step_res.json()
    assert step_data["agent_queued"] is True
    step_job_id = step_data["agent_job"]["id"]
    assert step_data["agent_job"]["target_agent"] == "gemini"

    # Student can poll their own step-check job status safely
    st_poll0 = client.get(f"{API}/papers/{paper['id']}/step-check-jobs/{step_job_id}", headers=stu_hdr)
    assert st_poll0.status_code == 200 and st_poll0.json()["status"] == "pending"

    # Gemini submits complete rubric hits matching server rubric via MCP -> auto_graded=True & temp photo cleaned
    paper_rubric = paper["items"][0]["rubric"]
    expected_earned = round(
        sum(float(r["points"]) * (1.0 if i == 0 else 0.5) for i, r in enumerate(paper_rubric)),
        1,
    )
    step_sub = client.post(
        "/mcp",
        headers=g_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "lixi_submit_step_check",
                "arguments": {
                    "job_id": step_job_id,
                    "student_steps_summary": "列出了主方程并完成求解",
                    "coaching_tip": "书写规范，注意补充单位。",
                    "hits": [
                        {
                            "name": r["name"],
                            "points": r["points"],
                            "status": "hit" if i == 0 else "partial",
                            "evidence": "第一行方程正确" if i == 0 else "数值正确但缺单位",
                        }
                        for i, r in enumerate(paper_rubric)
                    ],
                },
            },
        },
    ).json()
    assert not step_sub["result"].get("isError")
    st_poll1 = client.get(f"{API}/papers/{paper['id']}/step-check-jobs/{step_job_id}", headers=stu_hdr).json()
    assert st_poll1["status"] == "completed"
    assert st_poll1["result"]["earned_score"] == expected_earned
    assert st_poll1["result"]["provider"] == "agent:gemini"

