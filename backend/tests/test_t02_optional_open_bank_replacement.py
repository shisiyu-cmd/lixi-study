"""Regression suite for T02: local replacement works without optional external open-bank packs,
while explicit external source selection honestly reports missing/empty/corrupt packs without silent fallback."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import uuid

import pytest

from app.services import open_bank

API = "/api/v1"


def _setup_teacher_and_sp10_draft(client):
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": "t02_teacher@test.local",
            "password": "StrongPassword!123",
            "portal": "teacher",
            "full_name": "T02测试教师",
            "tenant_type": "school",
            "tenant_name": "T02物理空间",
        },
    ).raise_for_status().json()
    headers = {"Authorization": "Bearer " + reg["access_token"]}
    groups = client.get(API + "/classrooms", headers=headers).raise_for_status().json()
    st = client.post(
        API + "/students",
        headers=headers,
        json={"name": "测试生甲", "stage": "senior", "grade_label": "高二", "classroom_id": groups[0]["id"]},
    ).raise_for_status().json()

    nodes = client.get(API + "/catalog", params={"stage": "senior", "subject": "physics"}, headers=headers).raise_for_status().json()
    sp10 = next(n for n in nodes if n["code"] == "SP-10")
    draft = client.post(
        API + "/paper-drafts",
        headers=headers,
        json={
            "stage": "senior",
            "subject": "physics",
            "count": 3,
            "paper_format": "all_choice",
            "node_ids": [sp10["id"]],
            "use_open_bank": False,
        },
    ).raise_for_status().json()
    # Also dispatch an independent paper snapshot so we can assert replacement on draft never mutates dispatched paper
    client.post(
        API + f"/paper-drafts/{draft['id']}/dispatch",
        headers=headers,
        json={"scope": "student", "target": st["id"], "expected_revision": draft["revision"], "request_key": str(uuid.uuid4())},
    ).raise_for_status()
    papers = client.get(API + "/papers?subject=physics", headers=headers).raise_for_status().json()
    return headers, draft, papers[0]


def _create_mcp_token(client, headers) -> str:
    res = client.post(
        API + "/agent-bridge/tokens",
        headers=headers,
        json={"agent_kind": "codex", "label": "T02-MCP", "subjects": ["physics"], "can_write": True},
    ).raise_for_status().json()
    return res["token"]


def _mcp_call(client, mcp_token: str, tool_name: str, arguments: dict):
    resp = client.post(
        "/mcp",
        headers={"Authorization": "Bearer " + mcp_token},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        },
    ).raise_for_status().json()
    assert "error" not in resp, resp
    return resp["result"]["structuredContent"]


@pytest.mark.parametrize("pack_mode", ["missing", "empty", "corrupt"])
def test_local_replacement_succeeds_and_explicit_open_bank_refuses_silent_fallback(
    client, tmp_path: Path, monkeypatch, pack_mode: str
):
    headers, draft, dispatched_before = _setup_teacher_and_sp10_draft(client)
    mcp_token = _create_mcp_token(client, headers)

    pack_dir = tmp_path / f"open_bank_{pack_mode}"
    pack_dir.mkdir(parents=True, exist_ok=True)
    if pack_mode == "empty":
        (pack_dir / "K12.json").write_text(json.dumps({"packs": {}}), encoding="utf-8")
        for src in open_bank.SOURCES:
            if src not in ("K12", "理析原创"):
                (pack_dir / f"{src}.jsonl.gz").write_bytes(gzip.compress(b""))
    elif pack_mode == "corrupt":
        (pack_dir / "K12.json").write_text("{broken json", encoding="utf-8")
        for src in open_bank.SOURCES:
            if src not in ("K12", "理析原创"):
                (pack_dir / f"{src}.jsonl.gz").write_bytes(b"not-a-valid-gzip-stream")

    monkeypatch.setattr(open_bank, "ROOT", pack_dir)
    open_bank.clear_caches()

    # 1) include_open_bank=False -> HTTP local replacement MUST succeed without crashing
    http_local = client.post(
        API + f"/paper-drafts/{draft['id']}/items/0/candidates",
        headers=headers,
        json={"mode": "same_node", "expected_revision": draft["revision"], "allow_cross_tier": True, "include_open_bank": False},
    )
    assert http_local.status_code == 200, http_local.text
    body_local = http_local.json()
    assert body_local["open_bank_status"]["status"] == pack_mode
    assert body_local["open_bank_status"]["available"] is False
    assert body_local["open_bank_available_count"] == 0
    assert len(body_local["candidates"]) >= 1

    # 2) MCP lixi_preview_candidates with include_open_bank=False -> consistent local candidates & status
    mcp_local = _mcp_call(
        client,
        mcp_token,
        "lixi_preview_candidates",
        {"draft_id": draft["id"], "item_ref": "0", "mode": "same_node", "allow_cross_tier": True, "include_open_bank": False},
    )
    assert mcp_local["open_bank_status"]["status"] == pack_mode
    assert len(mcp_local["candidates"]) >= 1

    # 3) Explicit include_open_bank=True -> MUST refuse silent local substitution on BOTH HTTP and MCP
    exp_reason = f"open_bank_{pack_mode}"
    http_ext = client.post(
        API + f"/paper-drafts/{draft['id']}/items/0/candidates",
        headers=headers,
        json={"mode": "same_node", "expected_revision": draft["revision"], "allow_cross_tier": True, "include_open_bank": True},
    ).raise_for_status().json()
    assert http_ext["candidates"] == []
    assert http_ext["exhausted"] is True
    assert http_ext["reason_code"] == exp_reason
    assert http_ext["open_bank_status"]["status"] == pack_mode

    mcp_ext = _mcp_call(
        client,
        mcp_token,
        "lixi_preview_candidates",
        {"draft_id": draft["id"], "item_ref": "0", "mode": "same_node", "allow_cross_tier": True, "include_open_bank": True},
    )
    assert mcp_ext["candidates"] == []
    assert mcp_ext["reason_code"] == exp_reason

    # 4) Direct /papers/{id}/items/0/replace with include_open_bank=True MUST reject with 422 instead of silent fallback
    rep_fail = client.post(
        API + f"/papers/{dispatched_before['id']}/items/0/replace",
        headers=headers,
        json={"mode": "same_node", "include_open_bank": True, "expected_revision": dispatched_before["revision"]},
    )
    assert rep_fail.status_code == 422

    # 5) Apply local candidate on draft -> succeeds, preserves node & total points, bumps revision, leaves dispatched paper intact
    cand = body_local["candidates"][0]
    applied = client.post(
        API + f"/paper-drafts/{draft['id']}/items/0/apply-candidate",
        headers=headers,
        json={"candidate_id": cand["candidate_id"], "expected_revision": draft["revision"], "operation_id": f"t02-op-{pack_mode}"},
    ).raise_for_status().json()
    assert applied["revision"] == draft["revision"] + 1
    assert applied["items"][0]["code"] == "SP-10"
    assert applied["total"] == draft["total"]

    dispatched_after = client.get(API + "/papers?subject=physics", headers=headers).raise_for_status().json()[0]
    assert dispatched_after["items"] == dispatched_before["items"]
    assert dispatched_after["revision"] == dispatched_before["revision"]


def test_complete_open_bank_packs_report_ready_and_serve_candidates(client):
    """Positive control: when the full 11 external packs are present, status is ready and include_open_bank works."""
    open_bank.clear_caches()
    st = open_bank.inspect_open_bank_status("senior", "physics")
    assert st["status"] == "ready"
    assert st["available"] is True
    assert st["external_row_count"] > 1000

    headers, draft, _ = _setup_teacher_and_sp10_draft(client)
    res_off = client.post(
        API + f"/paper-drafts/{draft['id']}/items/0/candidates",
        headers=headers,
        json={"mode": "same_node", "expected_revision": draft["revision"], "include_open_bank": False},
    ).raise_for_status().json()
    assert res_off["open_bank_status"]["status"] == "ready"
    assert res_off["open_bank_available_count"] > 0

    res_on = client.post(
        API + f"/paper-drafts/{draft['id']}/items/0/candidates",
        headers=headers,
        json={"mode": "same_node", "expected_revision": draft["revision"], "include_open_bank": True},
    ).raise_for_status().json()
    assert len(res_on["candidates"]) >= 1
    assert any(str(c["item"].get("provider") or "").startswith("open-bank:") for c in res_on["candidates"])


@pytest.mark.parametrize("bad", [{"code": None}, {"stage": None}, {"choices": None}, {"sub_questions": [{}]}])
def test_bad_row_isolated_from_local_replacement(client, tmp_path, monkeypatch, bad):
    headers, draft, _ = _setup_teacher_and_sp10_draft(client)
    root = tmp_path / "schema-error"
    root.mkdir()
    row = dict(id="fixture", source="ARC-ZH", stage="junior", subject="math", code="JM-01",
               stem="Synthetic", question_kind="single_choice", choices=["1", "2", "3", "4"])
    invalid = {**row, "id": "bad", **bad}
    payload = "\n".join(json.dumps(x) for x in (row, invalid)).encode()
    (root / "ARC-ZH.jsonl.gz").write_bytes(gzip.compress(payload))
    monkeypatch.setattr(open_bank, "ROOT", root)
    open_bank.clear_caches()
    for linked in (False, True):
        data = client.post(
            API + f"/paper-drafts/{draft['id']}/items/0/candidates", headers=headers,
            json={"mode": "same_node", "expected_revision": draft["revision"], "allow_cross_tier": True,
                  "include_open_bank": linked},
        ).raise_for_status().json()
        assert data["open_bank_status"]["corrupt_packs"] == ["ARC-ZH"]
        assert bool(data["candidates"]) is not linked
        assert "fixture" not in open_bank._index()
