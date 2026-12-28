"""Comprehensive allow & deny tests for Windows desktop MCP tools, node_ids draft creation, one-time export URLs, and port discovery."""

from contextlib import closing
import importlib.util
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import pypdfium2 as pdfium

from app.core.database import get_db
from app.main import app
from app.models.entities import TenantMembership
from app.models.learning import Assignment
from test_learning import school as school  # noqa: PLC0414
from test_paper_drafts import register


def _is_mcp_denied(resp) -> bool:
    if resp.status_code != 200:
        return True
    body = resp.json()
    return "error" in body or bool((body.get("result") or {}).get("isError"))


def _rpc(client, headers, name: str, arguments: dict | None = None, req_id: int = 1):
    return client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        },
    )


def test_mcp_desktop_read_draft_node_ids_and_one_time_export_allow_and_deny(client, school):
    teacher, st, student_hdr, parent_hdr = school
    other_teacher, _ = register(client, "mcp_other_tenant")

    # Issue a physics-only writable token and a physics-only read-only token
    phys_write_res = client.post(
        "/api/v1/agent-bridge/tokens",
        headers=teacher,
        json={"agent_kind": "claude_code", "subjects": ["physics"], "can_write": True},
    ).json()
    phys_write = {"Authorization": f"Bearer {phys_write_res['token']}"}

    phys_ro_res = client.post(
        "/api/v1/agent-bridge/tokens",
        headers=teacher,
        json={"agent_kind": "claude_code", "subjects": ["physics"], "can_write": False},
    ).json()
    phys_ro = {"Authorization": f"Bearer {phys_ro_res['token']}"}

    # 1. tools/list exposes all 4 new tools alongside existing tools
    listed = client.post(
        "/mcp",
        headers=phys_write,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert listed.status_code == 200
    tool_names = {t["name"] for t in listed.json()["result"]["tools"]}
    assert {
        "lixi_teacher_scope",
        "lixi_search_catalog_and_bank",
        "lixi_create_draft",
        "lixi_get_draft_detail",
        "lixi_get_draft_export_url",
    } <= tool_names

    # 2. lixi_teacher_scope: returns only physics scope & active student with sid_tail (no full SID/PIN/secrets)
    scope_res = _rpc(client, phys_write, "lixi_teacher_scope")
    assert scope_res.status_code == 200
    sc = scope_res.json()["result"]["structuredContent"]
    assert sc["allowed_subjects"] == ["physics"]
    assert sc["can_write"] is True
    assert any(row["student_id"] == st["id"] and len(row["sid_tail"]) == 4 for row in sc["students"])
    raw_scope = json.dumps(sc, ensure_ascii=False)
    assert st["sid"] not in raw_scope  # full SID must not be leaked
    # Denials on teacher_scope: unauthorized subject, student/parent portal, teacher-in-parent-portal, forged tenant header
    assert _is_mcp_denied(_rpc(client, phys_write, "lixi_teacher_scope", {"subject": "math"}))
    assert _rpc(client, student_hdr, "lixi_teacher_scope").status_code == 403
    assert _rpc(client, parent_hdr, "lixi_teacher_scope").status_code == 403
    assert _rpc(client, {**teacher, "X-Portal": "parent"}, "lixi_teacher_scope").status_code == 403
    # Forged X-Tenant-Id / X-Portal headers must be completely ignored for lxag_ tokens
    spoofed = _rpc(
        client,
        {**phys_write, "X-Tenant-Id": other_teacher["X-Tenant-Id"], "X-Portal": "student"},
        "lixi_teacher_scope",
    )
    assert spoofed.status_code == 200
    assert spoofed.json()["result"]["structuredContent"]["tenant"]["id"] == sc["tenant"]["id"]
    assert spoofed.json()["result"]["structuredContent"]["tenant"]["id"] != int(other_teacher["X-Tenant-Id"])

    # 3. lixi_search_catalog_and_bank: distinguishes structured_nodes vs external_open_bank_references
    search_res = _rpc(
        client,
        phys_write,
        "lixi_search_catalog_and_bank",
        {"subject": "physics", "stage": "senior", "query": "SP-01", "include_open_bank": True, "limit": 5},
    )
    assert search_res.status_code == 200
    sb = search_res.json()["result"]["structuredContent"]
    assert sb["structured_nodes"] and sb["structured_nodes"][0]["code"] == "SP-01"
    assert sb["structured_nodes"][0]["source_category"] == "structured_template_catalog"
    assert sb["structured_nodes"][0]["structured_template_count"] >= 1
    for ext in sb["external_open_bank_references"]:
        assert ext["source_category"] == "external_open_bank_reference"
        assert ext["needs_teacher_review"] is True
    # Unauthorized subject denied
    assert _is_mcp_denied(_rpc(client, phys_write, "lixi_search_catalog_and_bank", {"subject": "math"}))

    # 4. lixi_create_draft with targeted node_ids: read-only denied, wrong subject/node denied, valid allowed
    sp01_id = sb["structured_nodes"][0]["node_id"]
    assert _is_mcp_denied(
        _rpc(client, phys_ro, "lixi_create_draft", {"stage": "senior", "subject": "physics", "node_ids": [sp01_id], "count": 3})
    )
    assert _is_mcp_denied(
        _rpc(client, phys_write, "lixi_create_draft", {"stage": "senior", "subject": "physics", "node_ids": [999999], "count": 3})
    )
    created_res = _rpc(
        client,
        phys_write,
        "lixi_create_draft",
        {"stage": "senior", "subject": "physics", "node_ids": [sp01_id], "paper_format": "all_choice", "count": 3},
    )
    assert created_res.status_code == 200
    created = created_res.json()["result"]["structuredContent"]
    draft_id = created["id"]
    assert len(created["items"]) == 3
    assert all(it["node"] == sp01_id for it in created["items"])

    # 5. lixi_get_draft_detail: owner reads without solutions by default; other tenant denied
    detail_res = _rpc(client, phys_ro, "lixi_get_draft_detail", {"draft_id": draft_id})
    assert detail_res.status_code == 200
    det = detail_res.json()["result"]["structuredContent"]
    assert det["draft_id"] == draft_id and det["count"] == 3 and det["revision"] == 1
    assert "solution" not in det["items"][0] and "key" not in det["items"][0]

    detail_with_sol = _rpc(
        client, phys_ro, "lixi_get_draft_detail", {"draft_id": draft_id, "include_solutions": True}
    ).json()["result"]["structuredContent"]
    assert detail_with_sol["items"][0]["key"] is not None

    other_tok = client.post(
        "/api/v1/agent-bridge/tokens",
        headers=other_teacher,
        json={"agent_kind": "claude_code", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    other_hdr = {"Authorization": f"Bearer {other_tok}"}
    assert _is_mcp_denied(_rpc(client, other_hdr, "lixi_get_draft_detail", {"draft_id": draft_id}))

    # 6. lixi_get_draft_export_url: default student A3 PDF has NO answers and is strictly single-use
    exp_res = _rpc(client, phys_ro, "lixi_get_draft_export_url", {"draft_id": draft_id})
    assert exp_res.status_code == 200
    exp = exp_res.json()["result"]["structuredContent"]
    assert exp["kind"] == "student" and exp["layout"] == "a3_double"
    assert exp["answers_included"] is False and exp["single_use"] is True
    exp_path = "/api/v1/agent-bridge/draft-exports/" + exp["url"].split("/draft-exports/", 1)[1]

    dl1 = client.get(exp_path)
    assert dl1.status_code == 200 and dl1.content.startswith(b"%PDF")
    with closing(pdfium.PdfDocument(dl1.content)) as doc:
        assert len(doc) <= 2
        extracted = "".join(p.get_textpage().get_text_bounded() for p in doc)
        assert "参考答案与解析" not in extracted
    # Second download of single-use link is rejected
    assert client.get(exp_path).status_code == 404

    # Explicit teacher key PDF DOES contain answers (confirming true student/key separation)
    key_exp = _rpc(
        client, phys_ro, "lixi_get_draft_export_url", {"draft_id": draft_id, "kind": "key", "layout": "a3_double"}
    ).json()["result"]["structuredContent"]
    assert key_exp["answers_included"] is True
    key_path = "/api/v1/agent-bridge/draft-exports/" + key_exp["url"].split("/draft-exports/", 1)[1]
    key_dl = client.get(key_path)
    assert key_dl.status_code == 200 and key_dl.content.startswith(b"%PDF")
    with closing(pdfium.PdfDocument(key_dl.content)) as key_doc:
        key_text = "".join(p.get_textpage().get_text_bounded() for p in key_doc)
        assert "答案" in key_text or "解析" in key_text

    # Word export also succeeds without answers
    word_exp = _rpc(
        client, phys_ro, "lixi_get_draft_export_url", {"draft_id": draft_id, "kind": "word", "layout": "a4_double"}
    ).json()["result"]["structuredContent"]
    word_path = "/api/v1/agent-bridge/draft-exports/" + word_exp["url"].split("/draft-exports/", 1)[1]
    word_dl = client.get(word_path)
    assert word_dl.status_code == 200 and word_dl.content.startswith(b"PK")
    with ZipFile(BytesIO(word_dl.content)) as zf:
        xml_txt = zf.read("word/document.xml").decode("utf-8", errors="ignore")
        assert "参考答案" not in xml_txt

    # 7. Editing draft invalidates previously issued export link (409); revoking token invalidates link (403)
    stale_exp = _rpc(client, phys_ro, "lixi_get_draft_export_url", {"draft_id": draft_id}).json()["result"]["structuredContent"]
    stale_path = "/api/v1/agent-bridge/draft-exports/" + stale_exp["url"].split("/draft-exports/", 1)[1]
    assert client.put(f"/api/v1/paper-drafts/{draft_id}/items", headers=teacher, json={"points": {"0": 8}}).is_success
    assert client.get(stale_path).status_code == 409

    revoked_exp = _rpc(client, phys_ro, "lixi_get_draft_export_url", {"draft_id": draft_id}).json()["result"]["structuredContent"]
    revoked_path = "/api/v1/agent-bridge/draft-exports/" + revoked_exp["url"].split("/draft-exports/", 1)[1]
    assert client.delete(f"/api/v1/agent-bridge/tokens/{phys_ro_res['id']}", headers=teacher).is_success
    assert client.get(revoked_path).status_code == 403
    assert _rpc(client, phys_ro, "lixi_teacher_scope").status_code == 401


def test_mcp_export_ticket_denied_after_subject_revocation(client):
    owner, _ = register(client, "mcp_sub_owner")
    colleague_base, uid = register(client, "mcp_sub_colleague")
    tid = int(owner["X-Tenant-Id"])
    db = next(app.dependency_overrides[get_db]())
    try:
        db.add(TenantMembership(tenant_id=tid, user_id=uid, role="teacher"))
        assignment = Assignment(tenant_id=tid, teacher_id=uid, scope="classroom", target_id=1, subject="physics")
        db.add(assignment)
        db.commit()
        colleague = {**colleague_base, "X-Tenant-Id": str(tid)}
        tok = client.post(
            "/api/v1/agent-bridge/tokens",
            headers=colleague,
            json={"agent_kind": "claude_code", "subjects": ["physics"], "can_write": True},
        ).json()["token"]
        c_hdr = {"Authorization": f"Bearer {tok}"}
        draft_id = _rpc(
            client, c_hdr, "lixi_create_draft", {"stage": "senior", "subject": "physics", "count": 3}
        ).json()["result"]["structuredContent"]["id"]
        exp = _rpc(client, c_hdr, "lixi_get_draft_export_url", {"draft_id": draft_id}).json()["result"]["structuredContent"]
        exp_path = "/api/v1/agent-bridge/draft-exports/" + exp["url"].split("/draft-exports/", 1)[1]
        # Revoke colleague's physics subject before download
        db.delete(assignment)
        db.commit()
    finally:
        db.close()

    assert client.get(exp_path).status_code == 403
    assert _is_mcp_denied(_rpc(client, c_hdr, "lixi_get_draft_detail", {"draft_id": draft_id}))


def test_mcp_stdio_bridge_discovers_only_loopback_desktop_runtime(tmp_path, monkeypatch):
    bridge_file = Path(__file__).resolve().parents[2] / "agent-bridge" / "mcp_server.py"
    spec = importlib.util.spec_from_file_location("_test_mcp_bridge", bridge_file)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    monkeypatch.setenv("LIXI_DESKTOP_HOME", str(tmp_path))
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    rt = tmp_path / "desktop-runtime.json"

    # Valid loopback desktop port is discovered
    rt.write_text(json.dumps({"url": "http://127.0.0.1:19421", "port": 19421, "pid": 1234}), encoding="utf-8")
    assert mod.discover_desktop_url() == "http://127.0.0.1:19421"
    assert mod.resolve_target_url("auto") == "http://127.0.0.1:19421"

    # Malicious non-loopback URL must be strictly ignored
    rt.write_text(json.dumps({"url": "https://evil.example:443", "port": 443, "pid": 1234}), encoding="utf-8")
    assert mod.discover_desktop_url() is None
