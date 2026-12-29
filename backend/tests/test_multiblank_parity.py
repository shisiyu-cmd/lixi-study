"""Regression tests for P1 single-question vs multi-blank grading parity, direction phrasing,
chemical condition checks, tolerance propagation, student privacy, and real submission/mastery flow.
"""

from __future__ import annotations

from contextlib import contextmanager
from uuid import uuid4

import pytest

from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, KnowledgeNode
from app.models.learning import Paper
from app.services.grading import evaluate_score
from app.services.paper_items import _public_item
from app.services.paper_scoring import align_scores
from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest
from test_learning import school as school  # noqa: PLC0414

API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _make_pair(sub1: dict, *, swap: bool = False):
    single = {
        "kind": sub1["kind"],
        "key": sub1["answer"],
        "unit": sub1.get("unit", ""),
        "stem": sub1["prompt"],
        "points": 3,
    }
    for k in ("require_direction", "expected_direction", "direction", "require_condition", "rel_tol", "abs_tol"):
        if k in sub1:
            single[k] = sub1[k]

    sub2 = {"label": "(2)", "prompt": "记录次数", "kind": "number", "answer": "2", "unit": "", "points": 2}
    subs = [sub2, {**sub1, "label": "(2)"}] if swap else [{**sub1, "label": "(1)"}, sub2]
    if swap:
        subs[0]["label"] = "(1)"
    multi = {
        "kind": "multi_blank",
        "question_kind": "experiment",
        "points": 5,
        "stem": "综合实验与计算填空。",
        "sub_questions": subs,
    }
    return single, multi


PARITY_CASES = [
    # 1. Explicit direction + expected right -> right gets full, left/omit get 0
    (
        {"prompt": "两个水平力向右 8 N、向左 3 N，求合力的大小与方向。", "kind": "number", "answer": "5", "unit": "N", "points": 3, "require_direction": True, "expected_direction": "向右"},
        "5 N，方向向右",
        3.0, 5.0, False,
    ),
    (
        {"prompt": "两个水平力向右 8 N、向左 3 N，求合力的大小与方向。", "kind": "number", "answer": "5", "unit": "N", "points": 3, "require_direction": True, "expected_direction": "向右"},
        "5 N，方向向左",
        0.0, 2.0, False,
    ),
    (
        {"prompt": "两个水平力向右 8 N、向左 3 N，求合力的大小与方向。", "kind": "number", "answer": "5", "unit": "N", "points": 3, "require_direction": True, "expected_direction": "向右"},
        "5 N",
        0.0, 2.0, False,
    ),
    # 2. Direction required without reliable expected_direction -> student writes direction -> review (2nd blank still gets 2pt)
    (
        {"prompt": "两个水平力向右 8 N、向左 3 N，求合力大小，并指出方向。", "kind": "number", "answer": "5", "unit": "N", "points": 3},
        "5 N，方向向右",
        0.0, 2.0, True,
    ),
    # 3. Direction required ONLY in prompt text (no structured fields) -> omit direction gets 0
    (
        {"prompt": "两个水平力向右 8 N、向左 3 N，求合力大小，并指出方向。", "kind": "number", "answer": "5", "unit": "N", "points": 3},
        "5 N",
        0.0, 2.0, False,
    ),
    # 4. Reaction catalyst/condition required
    (
        {"prompt": "按题意写出双氧水分解方程式，箭头上必须标明催化剂二氧化锰。", "kind": "reaction", "answer": "2H2O2=MnO2=2H2O+O2", "unit": "", "points": 3, "require_condition": True},
        "2H2O2=MnO2=2H2O+O2",
        3.0, 5.0, False,
    ),
    (
        {"prompt": "按题意写出双氧水分解方程式，箭头上必须标明催化剂二氧化锰。", "kind": "reaction", "answer": "2H2O2=MnO2=2H2O+O2", "unit": "", "points": 3, "require_condition": True},
        "2H2O2=2H2O+O2",
        0.0, 2.0, False,
    ),
    (
        {"prompt": "按题意写出双氧水分解方程式，箭头上必须标明催化剂二氧化锰。", "kind": "reaction", "answer": "2H2O2=MnO2=2H2O+O2", "unit": "", "points": 3, "require_condition": True},
        "2H2O2=NaCl=2H2O+O2",
        0.0, 2.0, False,
    ),
    # 5. Scalar component phrase '水平方向的分力大小' must NOT require direction!
    (
        {"prompt": "10 N 与水平夹角 60°，求水平方向的分力大小。", "kind": "number", "answer": "5", "unit": "N", "points": 3},
        "5 N",
        3.0, 5.0, False,
    ),
    # 6. Explicit waiver '不需要写方向' must NOT require direction!
    (
        {"prompt": "求合力大小，不需要写方向。", "kind": "number", "answer": "5", "unit": "N", "points": 3},
        "5 N",
        3.0, 5.0, False,
    ),
    # 7. Numeric zero answer preserved (answer=0 must NOT be dropped as falsy!)
    (
        {"prompt": "求平衡时的合力大小。", "kind": "number", "answer": 0, "unit": "N", "points": 3},
        "0 N",
        3.0, 5.0, False,
    ),
    # 8. abs_tol inside & outside
    (
        {"prompt": "读出测量长度（允许误差 0.05 cm）。", "kind": "number", "answer": "2.50", "unit": "cm", "points": 3, "abs_tol": 0.05},
        "2.53 cm",
        3.0, 5.0, False,
    ),
    (
        {"prompt": "读出测量长度（允许误差 0.05 cm）。", "kind": "number", "answer": "2.50", "unit": "cm", "points": 3, "abs_tol": 0.05},
        "2.60 cm",
        0.0, 2.0, False,
    ),
]


@pytest.mark.parametrize("sub1,ans1,exp_single,exp_multi,exp_review", PARITY_CASES)
def test_single_vs_multiblank_parity(sub1, ans1, exp_single, exp_multi, exp_review):
    single, multi = _make_pair(sub1, swap=False)
    r_s = evaluate_score(single, ans1, max_points=3)
    r_m = evaluate_score(multi, f"{ans1} || 2", max_points=5)

    assert r_s["score"] == exp_single, (sub1, ans1, r_s)
    assert bool(r_s.get("needs_review")) is exp_review, (sub1, ans1, r_s)
    assert r_m["score"] == exp_multi, (sub1, ans1, r_m)
    assert bool(r_m.get("needs_review")) is exp_review, (sub1, ans1, r_m)
    assert r_m["details"][0]["score"] == r_s["score"]
    assert r_m["details"][1]["score"] == 2.0  # Second blank never polluted by first blank's constraints!


def test_multiblank_second_wrong_swapped_order_and_student_privacy():
    sub1 = {
        "prompt": "两个水平力向右 8 N、向左 3 N，求合力的大小与方向。",
        "kind": "number",
        "answer": "5",
        "unit": "N",
        "points": 3,
        "require_direction": True,
        "expected_direction": "向右",
    }
    _, multi = _make_pair(sub1, swap=False)
    # First right (3pt), second wrong (0pt) -> 3/5
    r_2nd_wrong = evaluate_score(multi, "5 N，方向向右 || 99", max_points=5)
    assert r_2nd_wrong["score"] == 3.0 and r_2nd_wrong["details"][0]["status"] == "hit" and r_2nd_wrong["details"][1]["status"] == "miss"

    # Swapped order: blank 1 is count (2pt), blank 2 is vector direction (3pt)
    _, swapped = _make_pair(sub1, swap=True)
    r_sw_ok = evaluate_score(swapped, "2 || 5 N，方向向右", max_points=5)
    r_sw_bad = evaluate_score(swapped, "2 || 5 N，方向向左", max_points=5)
    assert r_sw_ok["score"] == 5.0 and r_sw_bad["score"] == 2.0

    # Parent-stem direction requirement with 2 ambiguous numeric blanks -> routes to review!
    ambig_parent = {
        "kind": "multi_blank",
        "question_kind": "experiment",
        "points": 5,
        "stem": "求下列两空的力学结果，并指出方向。",
        "subject": "physics",
        "sub_questions": [
            {"label": "(1)", "prompt": "合力数值", "kind": "number", "answer": "5", "unit": "N", "points": 3},
            {"label": "(2)", "prompt": "加速度数值", "kind": "number", "answer": "2", "unit": "m/s^2", "points": 2},
        ],
    }
    res_ambig = evaluate_score(ambig_parent, "5 N || 2 m/s^2", max_points=5, subject="physics")
    assert res_ambig["needs_review"] is True
    assert any(d["status"] == "pending" for d in res_ambig["details"])

    # Student-facing _public_item MUST strip expected_direction, direction, require_direction, answer, key!
    pub = _public_item(multi, show=False)
    pub_sub = pub["sub_questions"][0]
    for forbidden in ("expected_direction", "direction", "require_direction", "require_condition", "answer", "key"):
        assert forbidden not in pub_sub


def test_multiblank_mcp_preview_and_real_submission_review_to_mastery_flow(client, school):
    """Verify MCP lixi_grade_preview parity AND real student submit -> review_needed -> confirm -> SP-01 practice."""
    teacher, st, stu_hdr, _ = school
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    t_hdr = {**teacher, "X-Tenant-Id": str(tid)}

    tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=t_hdr,
        json={"agent_kind": "antigravity", "label": "多空MCP", "subjects": ["physics"], "can_write": True},
    ).json()["token"]

    # 1. MCP lixi_grade_preview parity check
    sub1 = {
        "prompt": "两个水平力向右 8 N、向左 3 N，求合力大小，并指出方向。",
        "kind": "number",
        "answer": "5",
        "unit": "N",
        "points": 3,
    }
    single, multi = _make_pair(sub1, swap=False)
    m_single = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {tok}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_grade_preview", "arguments": {"item": single, "student_answer": "5 N，方向向右", "subject": "physics"}}},
    ).json()["result"]["structuredContent"]["result"]
    m_multi = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {tok}"},
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "lixi_grade_preview", "arguments": {"item": multi, "student_answer": "5 N，方向向右 || 2", "subject": "physics"}}},
    ).json()["result"]["structuredContent"]["result"]
    assert m_single["needs_review"] is True and m_single["score"] == 0.0
    assert m_multi["needs_review"] is True and m_multi["score"] == 2.0 and m_multi["details"][0]["status"] == "pending"

    # 2. Real student submission with an unstructured direction blank -> lands in review_needed, NO weak points yet!
    with _db_session() as db:
        sp01 = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics", code="SP-01").first()
        assert sp01 is not None
        item = {
            "node": sp01.id,
            "code": sp01.code,
            "name": sp01.name,
            "module": sp01.module,
            "tier": "medium",
            "kind": "multi_blank",
            "question_kind": "experiment",
            "points": 5,
            "unit": "",
            "stem": "力学综合填空。",
            "choices": [],
            "key": "5 || 2",
            "solution": "5 N 向右；2 次。",
            "sub_questions": [
                {"label": "(1)", "prompt": "两个水平力向右 8 N、向左 3 N，求合力大小，并指出方向。", "kind": "number", "answer": "5", "unit": "N", "points": 3},
                {"label": "(2)", "prompt": "记录次数", "kind": "number", "answer": "2", "unit": "", "points": 2},
            ],
        }
        items = ensure_item_identities(align_scores([item]))
        exam = Exam(
            tenant_id=tid, classroom_id=st["classroom_id"], stage="senior", subject="physics",
            source_mode="single", created_by=me["id"], title="多空方向复核卷", total_score=5,
        )
        p = Paper(student_id=st["id"], exam=exam, items=items, token="mb" + uuid4().hex[:18])
        stamp_paper_manifest(p)
        db.add(p)
        db.commit()
        pid = p.id

    # Unsubmitted student GET hides answer/direction fields
    stu_p = client.get(f"{API}/papers/{pid}", headers=stu_hdr).json()
    assert "answer" not in stu_p["items"][0]["sub_questions"][0]

    sub_res = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["5 N，方向向右 || 2"], "expected_revision": stu_p["revision"], "manifest_version": stu_p["manifest_version"]},
    )
    assert sub_res.status_code == 200, sub_res.text
    sub = sub_res.json()
    assert sub["status"] == "review_needed"
    assert sub["total_obtained"] == 2.0
    assert sub["questions"][0]["rubric"][0]["status"] == "pending"
    assert sub["questions"][0]["rubric"][0]["score"] == 0.0
    assert sub["questions"][0]["rubric"][1]["status"] == "hit"
    assert sub["questions"][0]["rubric"][1]["score"] == 2.0

    # Prior to teacher confirmation: SP-01 MUST NOT appear in student's weak points!
    plan_before = client.get(f"{API}/students/{st['id']}/plan?subject=physics", headers=t_hdr).json()
    assert not any(w.get("code") == "SP-01" for w in (plan_before.get("weak") or []))

    # Teacher confirms 2/5 (marks blank 1 missed) -> SP-01 enters weak points -> Agent creates 3 targeted items!
    q0 = dict(sub["questions"][0])
    q0["obtained_score"] = 2.0
    q0["is_correct"] = False
    q0["error_type"] = "符号错误"
    q0["marks"] = [
        {"status": "miss", "evidence": "方向说明不完整"},
        {"status": "hit", "evidence": "记录次数正确"},
    ]
    rev_res = client.put(f"{API}/submissions/{sub['id']}/review", headers=t_hdr, json={"questions": [q0]})
    assert rev_res.status_code == 200, rev_res.text
    assert rev_res.json()["status"] == "confirmed"

    plan_after = client.get(f"{API}/students/{st['id']}/plan?subject=physics", headers=t_hdr).json()
    sp01_weak = [w for w in (plan_after.get("weak") or []) if w.get("code") == "SP-01"]
    assert sp01_weak

    draft_mcp = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "lixi_create_draft",
                "arguments": {"stage": "senior", "subject": "physics", "node_ids": [sp01_weak[0]["id"]], "count": 3},
            },
        },
    ).json()["result"]["structuredContent"]
    assert len(draft_mcp["items"]) == 3 and all(it["code"] == "SP-01" for it in draft_mcp["items"])
