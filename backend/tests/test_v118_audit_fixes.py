"""Comprehensive regression suite covering every P0, P1, MCP, math-template, and dialect finding in REVIEW-v1.1.7.md."""

from __future__ import annotations

import base64
import io
import json
import random
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from PIL import Image

from app.api.maintenance import _prune_backup_db_to_tenant
from app.core.database import get_db
from app.core.migrations import resolve_column_ddl
from app.main import app
from app.models.entities import Exam, ExamSubmission, KnowledgeNode, QuestionKnowledgeLink, QuestionRecord, Student, TenantMembership
from app.models.learning import AgentJob, Appeal, Assignment, Paper, TenantKnowledgeCard
from app.services import omr
from app.services.agent_bridge import build_agent_setup_snippets, has_active_agent_route
from app.services.build_info import PRODUCT_VERSION
from app.services.diagrams import build_question_figure
from app.services.paper_snapshot import class_item_statistics, compute_manifest_version, ensure_item_identities
from app.services.question_bank.junior_math_essays import _jm08_essay_1, _jm33_essay_1, _jm33_essay_2, _jm34_essay_2
from app.services.question_bank.pilot24_extensions import _sc27_essay_2, _sp27_mc_2
from app.services.question_catalog import family_id_of

API = "/api/v1"


def _db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def _png_bytes(color="white") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), color).save(buf, format="PNG")
    return buf.getvalue()


def _setup_teacher(client, tag: str, name: str = "验收老师"):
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
    tok = reg.json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    me = client.get(f"{API}/auth/me", headers=hdr).json()
    tid = me["tenants"][0]["id"]
    hdr["X-Tenant-Id"] = str(tid)
    cid = client.get(f"{API}/classrooms", headers=hdr).json()[0]["id"]
    return {"access_token": tok, "tenant_id": tid, "user": me, "classroom_id": cid}, hdr


def _create_student_with_family(client, hdr, cid: int, name: str = "学生甲", stage: str = "senior"):
    stu = client.post(
        f"{API}/students",
        headers=hdr,
        json={"classroom_id": cid, "name": name, "stage": stage, "grade_label": "高二" if stage == "senior" else "九年级"},
    ).json()
    client.put(f"{API}/students/{stu['id']}/pin", headers=hdr, json={"pin": "123456"})
    s_login = client.post(f"{API}/auth/study", json={"sid": stu["sid"], "pin": "123456"}).json()
    s_hdr = {"Authorization": f"Bearer {s_login['access_token']}", "X-Portal": "student"}

    p_uid = f"par_{uuid4().hex[:6]}"
    p_reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{p_uid}@family.test",
            "password": "Password123!",
            "full_name": f"{name}家长",
            "portal": "parent",
        },
    ).json()
    p_hdr = {"Authorization": f"Bearer {p_reg['access_token']}", "X-Portal": "parent"}
    bind = client.post(f"{API}/parent/bind", headers=p_hdr, json={"bind_code": stu["bind_code"]})
    assert bind.status_code == 200, bind.text
    return stu, s_hdr, p_hdr


# ==================== P0-1: Unsubmitted step-check must NEVER leak solution/payload/path ====================
def test_p0_1_step_check_never_leaks_solution_to_student_or_parent_and_cleans_on_cancel(client):
    reg, hdr = _setup_teacher(client, "p01")
    stu, s_hdr, p_hdr = _create_student_with_family(client, hdr, reg["classroom_id"])

    # Enable Agent route
    client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "gemini"},
    )
    client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "gemini", "subjects": ["physics"], "can_write": True},
    )

    paper = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"mode": "single", "student_id": stu["id"], "subject": "physics", "paper_format": "all_essay", "count": 1},
    ).json()[0]
    solution_text = paper["items"][0]["solution"]
    assert len(solution_text) >= 6

    step_res = client.post(
        f"{API}/papers/{paper['id']}/grade-step-photo",
        headers=s_hdr,
        data={"item_index": "0"},
        files={"file": ("hand.png", _png_bytes(), "image/png")},
    )
    assert step_res.status_code == 200, step_res.text
    body = step_res.json()
    job_out = body["agent_job"]
    assert "payload" not in job_out
    assert "prompt" not in job_out
    assert solution_text not in json.dumps(body, ensure_ascii=False)
    assert "local_image_path" not in json.dumps(body, ensure_ascii=False)

    # Both student and bound parent polling status get strictly family-safe shape
    jid = job_out["id"]
    for fam_hdr in (s_hdr, p_hdr):
        polled = client.get(f"{API}/papers/{paper['id']}/step-check-jobs/{jid}", headers=fam_hdr)
        assert polled.status_code == 200, polled.text
        pdata = polled.json()
        assert "payload" not in pdata and "prompt" not in pdata
        assert solution_text not in json.dumps(pdata, ensure_ascii=False)
        assert "local_image_path" not in json.dumps(pdata, ensure_ascii=False)

    # Grab saved file path from DB, cancel job as teacher -> temp file must be deleted!
    with _db_session() as db:
        j_row = db.get(AgentJob, jid)
        saved_path = Path(j_row.payload["local_image_path"])
        assert saved_path.is_file()

    cancel = client.post(f"{API}/agent-bridge/jobs/{jid}/cancel", headers=hdr)
    assert cancel.status_code == 200 and cancel.json()["status"] == "cancelled"
    assert not saved_path.exists(), "Cancelling step_check must delete ephemeral student photo"


# ==================== P0-2: Bridge RBAC, config owner-lock, atomic anti-hijack, filter-before-limit ====================
def test_p0_2_bridge_rbac_owner_config_anti_hijack_and_filter_before_limit(client):
    reg, hdr = _setup_teacher(client, "p02owner", "空间管理员")
    sub_reg, _ = _setup_teacher(client, "p02sub", "数学老师")
    stu, _, _ = _create_student_with_family(client, hdr, reg["classroom_id"])

    # Add sub_reg as math-only non-owner teacher inside reg's tenant
    with _db_session() as db:
        db.add(TenantMembership(tenant_id=reg["tenant_id"], user_id=sub_reg["user"]["id"], role="teacher"))
        db.add(
            Assignment(
                tenant_id=reg["tenant_id"],
                teacher_id=sub_reg["user"]["id"],
                scope="classroom",
                target_id=reg["classroom_id"],
                subject="math",
            )
        )
        db.commit()
    sub_hdr = {"Authorization": f"Bearer {sub_reg['access_token']}", "X-Tenant-Id": str(reg["tenant_id"])}

    # Non-owner teacher CANNOT change tenant-wide agent routing config (403)
    deny_cfg = client.put(
        f"{API}/agent-bridge/config",
        headers=sub_hdr,
        json={"ai_execution_mode": "api_first", "preferred_agent": "codex"},
    )
    assert deny_cfg.status_code == 403

    # Owner creates a physics draft & physics variant job
    phys_draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 2},
    ).json()
    phys_job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={
            "job_type": "ai_variant",
            "target_agent": "any",
            "resource_kind": "draft",
            "resource_id": phys_draft["id"],
            "slot_index": 0,
        },
    ).json()

    # Math-only read-only Codex token calls lixi_open_workbench -> MUST see ZERO physics jobs!
    math_ro_tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=sub_hdr,
        json={"agent_kind": "codex", "subjects": ["math"], "can_write": False},
    ).json()["token"]
    math_ro_hdr = {"Authorization": f"Bearer {math_ro_tok}"}
    wb = client.post(
        "/mcp",
        headers=math_ro_hdr,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_open_workbench", "arguments": {}}},
    ).json()
    assert not wb["result"].get("isError")
    assert wb["result"]["structuredContent"]["jobs"] == []
    assert client.get(f"{API}/agent-bridge/jobs/{phys_job['id']}", headers=sub_hdr).status_code == 403
    assert client.post(f"{API}/agent-bridge/jobs/{phys_job['id']}/cancel", headers=sub_hdr).status_code == 403

    # Atomic claim anti-hijack: Token A claims job -> Token B cannot steal claim or submit!
    tok_a = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "codex", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    tok_b = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "gemini", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    hdr_a = {"Authorization": f"Bearer {tok_a}"}
    hdr_b = {"Authorization": f"Bearer {tok_b}"}

    assert client.post(f"{API}/agent-bridge/jobs/{phys_job['id']}/claim", headers=hdr_a).status_code == 200
    assert client.post(f"{API}/agent-bridge/jobs/{phys_job['id']}/claim", headers=hdr_b).status_code == 409
    assert (
        client.post(
            f"{API}/agent-bridge/jobs/{phys_job['id']}/submit",
            headers=hdr_b,
            json={
                "stem": "【越权提交拦截】一物体以 4 m/s 匀加速 3 s，加速度 2 m/s^2，末速度为（　　）",
                "choices": ["10", "8", "12", "14"],
                "key": "A",
                "answer_value": "10",
                "verify_expr": "4 + 2*3",
                "solution": "v = 4 + 2*3 = 10 m/s。",
            },
        ).status_code
        == 409
    )

    # Filter BEFORE limit: enqueue 12 codex jobs, then 1 gemini job -> gemini with limit=5 still finds its job!
    for _ in range(12):
        client.post(
            f"{API}/agent-bridge/jobs",
            headers=hdr,
            json={
                "job_type": "ai_variant",
                "target_agent": "codex",
                "resource_kind": "draft",
                "resource_id": phys_draft["id"],
                "slot_index": 0,
            },
        )
    gem_job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={
            "job_type": "ai_variant",
            "target_agent": "gemini",
            "resource_kind": "draft",
            "resource_id": phys_draft["id"],
            "slot_index": 0,
        },
    ).json()
    gem_next = client.get(f"{API}/agent-bridge/jobs/next?limit=5", headers=hdr_b).json()
    assert any(j["id"] == gem_job["id"] for j in gem_next)
    # Codex trying to claim gemini-targeted job is denied with 403
    assert client.post(f"{API}/agent-bridge/jobs/{gem_job['id']}/claim", headers=hdr_a).status_code == 403


# ==================== P0-3: Protect confirmed grades, open appeals, and total_max ====================
def test_p0_3_agent_grading_cannot_overwrite_confirmed_or_shrink_total_max(client):
    reg, hdr = _setup_teacher(client, "p03")
    stu, _, _ = _create_student_with_family(client, hdr, reg["classroom_id"])
    tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "gemini", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    g_hdr = {"Authorization": f"Bearer {tok}"}

    with _db_session() as db:
        exam = Exam(
            tenant_id=reg["tenant_id"],
            created_by=reg["user"]["id"],
            subject="physics",
            stage="senior",
            source_mode="upload",
            title="已确认成绩保护卷",
            total_score=100,
        )
        db.add(exam)
        db.flush()
        sub_conf = ExamSubmission(
            tenant_id=reg["tenant_id"],
            exam_id=exam.id,
            student_id=stu["id"],
            status="confirmed",
            total_obtained=90,
            total_max=100,
            raw_images=["p1.jpg"],
        )
        db.add(sub_conf)
        db.flush()
        db.add(
            QuestionRecord(
                submission_id=sub_conf.id,
                order_index=1,
                question_no="1",
                question_type="calculation",
                stem_latex="已确认题目",
                max_score=100,
                obtained_score=90,
                is_correct=True,
                teacher_verified=True,
            )
        )
        sub_pending = ExamSubmission(
            tenant_id=reg["tenant_id"],
            exam_id=exam.id,
            student_id=stu["id"],
            status="pending_agent",
            total_obtained=0,
            total_max=100,
            raw_images=["p2.jpg"],
        )
        db.add(sub_pending)
        db.flush()
        # Simulate a stale job created BEFORE sub_conf was confirmed
        stale_job = AgentJob(
            tenant_id=reg["tenant_id"],
            created_by=reg["user"]["id"],
            subject="physics",
            job_type="grade_submission",
            target_agent="gemini",
            status="pending",
            resource_kind="submission",
            resource_id=sub_conf.id,
            payload={"submission_id": sub_conf.id},
        )
        db.add(stale_job)
        db.commit()
        sub_conf_id, sub_pending_id, stale_job_id = sub_conf.id, sub_pending.id, stale_job.id

    # Cannot create a new grade_submission job for a confirmed submission (409)
    deny_create = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={"job_type": "grade_submission", "resource_kind": "submission", "resource_id": sub_conf_id},
    )
    assert deny_create.status_code == 409

    # Even a pre-existing job CANNOT overwrite confirmed submission (409)
    deny_sub = client.post(
        f"{API}/agent-bridge/jobs/{stale_job_id}/submit",
        headers=g_hdr,
        json={"questions": [{"question_no": "1", "max_score": 5, "obtained_score": 1}]},
    )
    assert deny_sub.status_code == 409
    check_conf = client.get(f"{API}/submissions/{sub_conf_id}", headers=hdr).json()
    assert check_conf["status"] == "confirmed" and check_conf["total_obtained"] == 90.0

    # Partial Agent grading on 100-pt exam preserves total_max=100 with mismatch warning
    job_p = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={"job_type": "grade_submission", "target_agent": "gemini", "resource_kind": "submission", "resource_id": sub_pending_id},
    ).json()
    ok_p = client.post(
        f"{API}/agent-bridge/jobs/{job_p['id']}/submit",
        headers=g_hdr,
        json={"questions": [{"question_no": "1", "max_score": 10, "obtained_score": 8}]},
    )
    assert ok_p.status_code == 200, ok_p.text
    assert ok_p.json()["submission"]["total_max"] == 100.0
    assert ok_p.json()["submission"]["score_mismatch_warning"]

    # Second regrade job on already-parsed submission saves suggestions WITHOUT wiping existing QuestionRecords!
    job_re = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={"job_type": "grade_submission", "target_agent": "gemini", "resource_kind": "submission", "resource_id": sub_pending_id},
    ).json()
    re_res = client.post(
        f"{API}/agent-bridge/jobs/{job_re['id']}/submit",
        headers=g_hdr,
        json={"questions": [{"question_no": "1", "max_score": 10, "obtained_score": 3}]},
    )
    assert re_res.status_code == 200
    assert re_res.json()["submission"]["applied_directly"] is False
    still = client.get(f"{API}/submissions/{sub_pending_id}", headers=hdr).json()
    assert still["questions"][0]["obtained_score"] == 8.0


# ==================== P0-4: Cancelled distill_card rejected & KnowledgeCard isolated per tenant ====================
def test_p0_4_cancelled_distill_rejected_and_knowledge_card_tenant_isolated(client, tmp_path):
    reg_a, hdr_a = _setup_teacher(client, "p04a", "空间A")
    reg_b, hdr_b = _setup_teacher(client, "p04b", "空间B")
    tok_a = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr_a,
        json={"agent_kind": "gemini", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    g_hdr_a = {"Authorization": f"Bearer {tok_a}"}

    with _db_session() as db:
        from app.models.learning import KnowledgeCard

        node = db.query(KnowledgeNode).filter_by(code="SP-01").first()
        assert node is not None
        nid = node.id
        if db.get(KnowledgeCard, nid) is None:
            db.add(
                KnowledgeCard(
                    node_id=nid,
                    textbook_book="人教版必修一",
                    section_title="匀变速直线运动",
                    core_concepts=["人教版公共基线概念"],
                    applicable_conditions=["加速度恒定"],
                    problem_models=["基本公式模型"],
                    common_pitfalls=["单位未统一"],
                    source_note="内置基线",
                )
            )
            db.commit()
        live_db_file = Path(str(db.get_bind().url.database))

    base_before = client.get(f"{API}/knowledge/cards/{nid}", headers=hdr_b).json()["card"]

    # Cancelled distill job MUST reject submit with 409
    j_cancel = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr_a,
        json={"job_type": "distill_card", "target_agent": "gemini", "resource_kind": "node", "resource_id": nid},
    ).json()
    assert client.post(f"{API}/agent-bridge/jobs/{j_cancel['id']}/cancel", headers=hdr_a).status_code == 200
    assert (
        client.post(
            f"{API}/agent-bridge/jobs/{j_cancel['id']}/submit",
            headers=g_hdr_a,
            json={"core_concepts": ["不应写入的已取消内容"]},
        ).status_code
        == 409
    )

    # Valid distill in Tenant A updates Tenant A ONLY; Tenant B & anonymous still see baseline!
    j_ok = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr_a,
        json={"job_type": "distill_card", "target_agent": "gemini", "resource_kind": "node", "resource_id": nid},
    ).json()
    sub_ok = client.post(
        f"{API}/agent-bridge/jobs/{j_ok['id']}/submit",
        headers=g_hdr_a,
        json={"core_concepts": ["空间A专属教学精讲概念XYZ"]},
    )
    assert sub_ok.status_code == 200, sub_ok.text
    card_a = client.get(f"{API}/knowledge/cards/{nid}", headers=hdr_a).json()["card"]
    card_b = client.get(f"{API}/knowledge/cards/{nid}", headers=hdr_b).json()["card"]
    card_anon = client.get(f"{API}/knowledge/cards/{nid}").json()["card"]
    assert "空间A专属教学精讲概念XYZ" in card_a["core_concepts"]
    assert "空间A专属教学精讲概念XYZ" not in card_b["core_concepts"]
    assert "空间A专属教学精讲概念XYZ" not in card_anon["core_concepts"]
    assert card_b["core_concepts"] == base_before["core_concepts"]

    # Backup DB for Tenant B must NOT contain Tenant A's TenantKnowledgeCard
    bak_db = tmp_path / "tenant_b_bak.db"
    src_conn = sqlite3.connect(str(live_db_file))
    dst_conn = sqlite3.connect(str(bak_db))
    try:
        src_conn.backup(dst_conn)
        src_conn.close()
        _prune_backup_db_to_tenant(dst_conn, int(reg_b["tenant_id"]))
        dst_conn.commit()
        rows = dst_conn.execute("SELECT tenant_id FROM tenant_knowledge_cards").fetchall()
        assert all(r[0] == reg_b["tenant_id"] for r in rows)
    finally:
        dst_conn.close()


# ==================== P0-5 & P1-1: Online submit version guard & unique slot_ids ====================
def test_p0_5_online_submit_blocks_reordered_paper_and_p1_1_unique_slot_ids(client):
    reg, hdr = _setup_teacher(client, "p05")
    stu, s_hdr, _ = _create_student_with_family(client, hdr, reg["classroom_id"])

    paper = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"mode": "single", "student_id": stu["id"], "subject": "physics", "paper_format": "all_choice", "count": 2},
    ).json()[0]
    opened_v1 = client.get(f"{API}/papers/{paper['id']}", headers=s_hdr).json()
    keys_v1 = [it["key"] for it in paper["items"]]

    # Teacher swaps Q1 and Q2 AFTER student opened v1
    reord = client.put(
        f"{API}/papers/{paper['id']}/items",
        headers=hdr,
        json={"order": [1, 0], "expected_revision": paper["revision"]},
    )
    assert reord.status_code == 200, reord.text
    assert reord.json()["revision"] == 2

    # Student submitting stale v1 expected_revision/manifest_version/slot_ids gets 409!
    stale_sub = client.post(
        f"{API}/papers/{paper['id']}/submit",
        headers=s_hdr,
        json={
            "answers": keys_v1,
            "expected_revision": opened_v1["revision"],
            "manifest_version": opened_v1["manifest_version"],
            "slot_ids": [it["slot_id"] for it in opened_v1["items"]],
        },
    )
    assert stale_sub.status_code == 409
    assert client.get(f"{API}/papers/{paper['id']}", headers=hdr).json()["submission"] is None

    # Legacy client omitting ALL version metadata against a revised (rev > 1) paper MUST land in review_needed!
    legacy_sub = client.post(
        f"{API}/papers/{paper['id']}/submit",
        headers=s_hdr,
        json={"answers": keys_v1},
    )
    assert legacy_sub.status_code == 200
    assert legacy_sub.json()["status"] == "review_needed"

    # P1-1: Delete s1 from [s1, s2, s3] and add a new item -> slot_ids strictly unique [s2, s3, s4]
    draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 3},
    ).json()
    assert [it["slot_id"] for it in draft["items"]] == ["s1", "s2", "s3"]
    d_del = client.put(
        f"{API}/paper-drafts/{draft['id']}/items",
        headers=hdr,
        json={"remove": [0], "expected_revision": draft["revision"]},
    ).json()
    assert [it["slot_id"] for it in d_del["items"]] == ["s2", "s3"]
    deleted_node_id = draft["items"][0]["node"]
    d_add_res = client.put(
        f"{API}/paper-drafts/{draft['id']}/items",
        headers=hdr,
        json={
            "add": [{"node_id": deleted_node_id, "tier": "medium", "choice": True, "points": 5}],
            "expected_revision": d_del["revision"],
        },
    )
    assert d_add_res.status_code == 200, d_add_res.text
    d_add = d_add_res.json()
    slot_ids = [it["slot_id"] for it in d_add["items"]]
    assert len(slot_ids) == 3 and len(set(slot_ids)) == 3, f"Duplicate slot_ids: {slot_ids}"
    assert slot_ids == ["s2", "s3", "s4"]

    # Replace Q3 by slot_id='s4' -> Q2 ('s3') MUST remain untouched!
    q2_stem_before = d_add["items"][1]["stem"]
    prev_s4 = client.post(
        f"{API}/paper-drafts/{draft['id']}/items/s4/candidates",
        headers=hdr,
        json={"mode": "same_node", "allow_cross_tier": True},
    ).json()
    assert prev_s4["candidates"]
    applied_s4 = client.post(
        f"{API}/paper-drafts/{draft['id']}/items/s4/apply-candidate",
        headers=hdr,
        json={"candidate_id": prev_s4["candidates"][0]["candidate_id"], "expected_revision": d_add["revision"]},
    ).json()
    assert applied_s4["items"][1]["stem"] == q2_stem_before
    assert applied_s4["items"][2]["stem"] == prev_s4["candidates"][0]["item"]["stem"]

    # Legacy duplicate slot_id ambiguity MUST raise 409 instead of silently targeting wrong item
    from app.services.replacements import resolve_item_index
    import pytest
    with pytest.raises(Exception) as exc_info:
        resolve_item_index([{"slot_id": "s2"}, {"slot_id": "s3"}, {"slot_id": "s3"}], "s3")
    assert getattr(exc_info.value, "status_code", None) == 409


# ==================== P1-2: Unreviewed open_bank items NEVER auto-confirm ====================
def test_p1_2_unreviewed_open_bank_paper_forces_review_needed(client):
    reg, hdr = _setup_teacher(client, "p12")
    stu, s_hdr, _ = _create_student_with_family(client, hdr, reg["classroom_id"])

    # Student cannot request use_open_bank=True
    stu_paper = client.post(
        f"{API}/papers",
        headers=s_hdr,
        json={"mode": "single", "student_id": stu["id"], "subject": "physics", "count": 2, "use_open_bank": True},
    ).json()[0]
    assert not any(it.get("needs_teacher_review") for it in stu_paper["items"])

    # Teacher explicitly generating an assigned paper with use_open_bank=True requires explicit risk override (409 otherwise)
    blocked_p = client.post(
        f"{API}/papers",
        headers=hdr,
        json={
            "mode": "single",
            "student_id": stu["id"],
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 6,
            "use_open_bank": True,
        },
    )
    assert blocked_p.status_code == 409
    t_paper = client.post(
        f"{API}/papers",
        headers=hdr,
        json={
            "mode": "single",
            "student_id": stu["id"],
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 6,
            "use_open_bank": True,
            "allow_unreviewed_dispatch": True,
        },
    ).json()[0]
    assert any(it.get("needs_teacher_review") for it in t_paper["items"])

    # Submitting all answers MUST route to review_needed (NEVER confirmed!)
    sub = client.post(
        f"{API}/papers/{t_paper['id']}/submit",
        headers=s_hdr,
        json={
            "answers": [it["key"] for it in t_paper["items"]],
            "expected_revision": t_paper["revision"],
        },
    )
    assert sub.status_code == 200, sub.text
    assert sub.json()["status"] == "review_needed"
    assert "外部/Agent" in (sub.json().get("ai_summary") or "")


# ==================== P1-3: Independent SymPy verification for Agent variants ====================
def test_p1_3_agent_variant_rejects_wrong_math_and_missing_verify_expr(client):
    reg, hdr = _setup_teacher(client, "p13")
    tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "codex", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    c_hdr = {"Authorization": f"Bearer {tok}"}

    draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 2},
    ).json()
    orig_stem = draft["items"][0]["stem"]
    job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={"job_type": "ai_variant", "target_agent": "codex", "resource_kind": "draft", "resource_id": draft["id"], "slot_index": 0},
    ).json()

    # Exact audit counterexample: 2 m/s * 3 s = 4 m WITHOUT verify_expr -> REJECTED (422)
    r1 = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=c_hdr,
        json={
            "stem": "【物理验算测试】物体沿直线以 2 m/s 匀速运动 3 s，其位移大小为（　　）",
            "choices": ["4 m", "6 m", "8 m", "10 m"],
            "key": "A",
            "answer_value": "4",
            "solution": "s = v*t = 4 m。",
        },
    )
    assert r1.status_code == 422

    # Trivial constant verify_expr="4" -> REJECTED (422)
    r2 = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=c_hdr,
        json={
            "stem": "【物理验算测试】物体沿直线以 2 m/s 匀速运动 3 s，其位移大小为（　　）",
            "choices": ["4 m", "6 m", "8 m", "10 m"],
            "key": "A",
            "answer_value": "4",
            "verify_expr": "4",
            "solution": "s = v*t = 4 m。",
        },
    )
    assert r2.status_code == 422

    # Wrong math verify_expr="2*3" vs answer_value="4" -> REJECTED by SymPy (422)
    r3 = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=c_hdr,
        json={
            "stem": "【物理验算测试】物体沿直线以 2 m/s 匀速运动 3 s，其位移大小为（　　）",
            "choices": ["4 m", "6 m", "8 m", "10 m"],
            "key": "A",
            "answer_value": "4",
            "verify_expr": "2*3",
            "solution": "s = 2*3 = 6 m，但故意错标 4 m。",
        },
    )
    assert r3.status_code == 422
    assert "SymPy" in r3.json()["detail"]

    # Draft remains 100% untouched!
    check_d = client.get(f"{API}/paper-drafts/{draft['id']}", headers=hdr).json()
    assert check_d["items"][0]["stem"] == orig_stem

    # Unverified preview mode saves candidate with verified=False WITHOUT mutating draft
    r4 = client.post(
        f"{API}/agent-bridge/jobs/{job['id']}/submit",
        headers=c_hdr,
        json={
            "stem": "【待审校候选】物体以 2 m/s 匀速运动 3 s，关于运动状态的描述正确的是（　　）",
            "choices": ["位移为 6 m", "速度不断增大", "加速度为 2 m/s^2", "位移为 4 m"],
            "key": "A",
            "allow_unverified_preview": True,
            "solution": "匀速直线运动位移 s = vt = 6 m。",
        },
    )
    assert r4.status_code == 200, r4.text
    assert r4.json()["job"]["result"]["verified"] is False
    assert r4.json()["job"]["result"]["applied_directly"] is False
    assert client.get(f"{API}/paper-drafts/{draft['id']}", headers=hdr).json()["items"][0]["stem"] == orig_stem

    # Multi-part essay slot cannot replace stem while leaving stale sub_questions
    essay_draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_essay", "count": 1},
    ).json()
    if essay_draft["items"][0].get("sub_questions"):
        ejob = client.post(
            f"{API}/agent-bridge/jobs",
            headers=hdr,
            json={"job_type": "ai_variant", "target_agent": "codex", "resource_kind": "draft", "resource_id": essay_draft["id"], "slot_index": 0},
        ).json()
        bad_e = client.post(
            f"{API}/agent-bridge/jobs/{ejob['id']}/submit",
            headers=c_hdr,
            json={"stem": "只替换总题干而不更新小问的非法提交内容", "key": "10", "verify_expr": "5*2", "solution": "解析内容完整。"},
        )
        assert bad_e.status_code == 422


# ==================== P1-4 & P1-5: Unclaimable routes, cancel pending_agent, agent_only zero cloud API ====================
def test_p1_4_and_p1_5_routing_capability_cancel_pending_agent_and_agent_only_guard(client, monkeypatch):
    reg, hdr = _setup_teacher(client, "p14")
    stu, _, _ = _create_student_with_family(client, hdr, reg["classroom_id"])

    # Set agent_first + gemini, issue ONLY a read-only codex math token -> NOT claimable for physics grade_submission!
    client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "gemini"},
    )
    client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "codex", "subjects": ["math"], "can_write": False},
    )
    with _db_session() as db:
        from app.models.entities import Tenant

        t = db.get(Tenant, reg["tenant_id"])
        assert has_active_agent_route(db, t, job_type="grade_submission", subject="physics") is False

    # Switch to agent_only with NO claimable gemini physics token -> upload returns 409 blocker (never strands orphan job)
    client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_only", "preferred_agent": "gemini"},
    )
    blocked_up = client.post(
        f"{API}/submissions/upload",
        headers=hdr,
        data={"student_id": str(stu["id"]), "subject": "physics", "title": "无权拦截测试", "total_score": "100"},
        files=[("files", ("p.png", _png_bytes(), "image/png"))],
    )
    assert blocked_up.status_code == 409

    # Issue claimable gemini physics write token -> upload creates pending_agent, cancelling transitions to cancelled_agent!
    client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "gemini", "subjects": ["physics"], "can_write": True},
    )
    up = client.post(
        f"{API}/submissions/upload",
        headers=hdr,
        data={"student_id": str(stu["id"]), "subject": "physics", "title": "取消退回测试", "total_score": "100"},
        files=[("files", ("p.png", _png_bytes(), "image/png"))],
    ).json()
    assert up["status"] == "pending_agent"
    jobs = client.get(f"{API}/agent-bridge/jobs?status=pending", headers=hdr).json()
    gjob = next(j for j in jobs if j["resource_id"] == up["id"])
    assert client.post(f"{API}/agent-bridge/jobs/{gjob['id']}/cancel", headers=hdr).status_code == 200
    sub_after = client.get(f"{API}/submissions/{up['id']}", headers=hdr).json()
    assert sub_after["status"] == "cancelled_agent" and len(sub_after["raw_images"]) >= 1

    # P1-5: In agent_only mode, preview_candidates(mode='ai_variant') MUST make ZERO cloud API calls!
    from app.api import papers as papers_api

    called = {"n": 0}

    def _boom(*args, **kwargs):
        called["n"] += 1
        raise AssertionError("Cloud API _ai_item must NOT be called in agent_only mode!")

    monkeypatch.setattr(papers_api, "_ai_item", _boom)
    draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 2},
    ).json()
    prev_ai = client.post(
        f"{API}/paper-drafts/{draft['id']}/items/0/candidates",
        headers=hdr,
        json={"mode": "ai_variant"},
    )
    assert prev_ai.status_code == 200
    assert prev_ai.json()["reason_code"] == "agent_only_mode"
    assert called["n"] == 0


# ==================== P1-6 & P1-7: Delayed retest due, streak, photo hints, manifest & class stats ====================
def test_p1_6_and_p1_7_diagnosis_retest_due_photo_hints_and_class_stats(client):
    reg, hdr = _setup_teacher(client, "p16")
    stu, s_hdr, _ = _create_student_with_family(client, hdr, reg["classroom_id"])
    stu_b, _, _ = _create_student_with_family(client, hdr, reg["classroom_id"], name="学生乙")

    # 1) Delayed 3-day retest due on a node with mastery >= 75% (solved 2 distinct families 5 days ago)
    with _db_session() as db:
        node = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics").first()
        assert node is not None
        nid = node.id
        old_day = date.today() - timedelta(days=5)
        exam_old = Exam(
            tenant_id=reg["tenant_id"],
            created_by=reg["user"]["id"],
            subject="physics",
            stage="senior",
            source_mode="single",
            title="五天前迁移练习",
            exam_date=old_day,
            total_score=10,
        )
        db.add(exam_old)
        db.flush()
        sub_old = ExamSubmission(
            tenant_id=reg["tenant_id"],
            exam_id=exam_old.id,
            student_id=stu["id"],
            status="confirmed",
            total_obtained=10,
            total_max=10,
            parser_provider="local",
        )
        db.add(sub_old)
        db.flush()
        for idx, fid in enumerate(("fam_alpha_1", "fam_beta_2"), 1):
            qr = QuestionRecord(
                submission_id=sub_old.id,
                order_index=idx,
                question_no=str(idx),
                question_type="choice",
                stem_latex=f"题目{idx}",
                max_score=5,
                obtained_score=5,
                is_correct=True,
                family_id=fid,
                slot_id=f"s{idx}",
                hint_used=False,
            )
            qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=nid))
            db.add(qr)
        db.commit()

    pts = client.get(f"{API}/students/{stu['id']}/practice-points?subject=physics", headers=hdr).json()
    p_due = next((x for x in pts if x["knowledge_node_id"] == nid), None)
    assert p_due is not None, "Retest-due node with mastery >= 75 must remain in practice_points!"
    assert p_due["retest_due"] is True and p_due["evidence_status"] == "retest_due"

    # 2) Attachment submission (/papers/{pid}/entry) preserves hints_used AND enforces expected_revision!
    p_ent = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"mode": "single", "student_id": stu["id"], "subject": "physics", "paper_format": "all_choice", "count": 1},
    ).json()[0]
    bad_ent = client.post(
        f"{API}/papers/{p_ent['id']}/entry",
        headers=s_hdr,
        data={"answers": json.dumps({"answers": [p_ent["items"][0]["key"]], "expected_revision": 999, "hints_used": [True]})},
        files=[("files", ("work.png", _png_bytes(), "image/png"))],
    )
    assert bad_ent.status_code == 409
    ok_ent = client.post(
        f"{API}/papers/{p_ent['id']}/entry",
        headers=s_hdr,
        data={"answers": json.dumps({"answers": [p_ent["items"][0]["key"]], "expected_revision": p_ent["revision"], "hints_used": [True]})},
        files=[("files", ("work.png", _png_bytes(), "image/png"))],
    )
    assert ok_ent.status_code == 200, ok_ent.text
    with _db_session() as db:
        q_ent = db.query(QuestionRecord).filter_by(submission_id=ok_ent.json()["id"]).first()
        assert q_ent is not None and q_ent.hint_used is True

    # 3) compute_manifest_version detects unit, figure_svg, and rubric changes
    base_item = [{"slot_id": "s1", "node": nid, "stem": "求速度", "key": "6", "unit": "m/s", "points": 5, "rubric": [{"name": "公式", "points": 5}]}]
    mv0 = compute_manifest_version(base_item)
    mv_unit = compute_manifest_version([{**base_item[0], "unit": "km/h"}])
    mv_fig = compute_manifest_version([{**base_item[0], "figure_svg": "<svg></svg>"}])
    mv_rub = compute_manifest_version([{**base_item[0], "rubric": [{"name": "改采分点", "points": 5}]}])
    assert len({mv0, mv_unit, mv_fig, mv_rub}) == 4

    # 4) class_item_statistics NEVER merges renumbered same-family items with different stems/choices!
    with _db_session() as db:
        ex_cls = Exam(
            tenant_id=reg["tenant_id"],
            created_by=reg["user"]["id"],
            subject="physics",
            stage="senior",
            source_mode="class",
            title="同族改数区分测试",
            total_score=5,
        )
        db.add(ex_cls)
        db.flush()
        for sid, stem_txt, ans in [
            (stu["id"], "v0=2, a=3, t=4  A. 14   B. 10   C. 8   D. 6", "A"),
            (stu_b["id"], "v0=5, a=2, t=3  A. 11   B. 9   C. 7   D. 5", "B"),
        ]:
            s_row = ExamSubmission(
                tenant_id=reg["tenant_id"],
                exam_id=ex_cls.id,
                student_id=sid,
                status="confirmed",
                total_obtained=5 if ans == "A" else 0,
                total_max=5,
            )
            db.add(s_row)
            db.flush()
            db.add(
                QuestionRecord(
                    submission_id=s_row.id,
                    order_index=1,
                    question_no="1",
                    question_type="choice",
                    stem_latex=stem_txt,
                    student_answer_summary=ans,
                    max_score=5,
                    obtained_score=5 if ans == "A" else 0,
                    is_correct=(ans == "A"),
                    family_id="same_template_fam_xyz",
                    slot_id="s1",
                )
            )
        db.commit()
        stats = class_item_statistics(db, ex_cls, [stu["id"], stu_b["id"]])
        assert stats["mixed_slots"] == 1
        assert stats["items"][0]["same_question"] is False
        assert stats["items"][0]["mixed_versions"] is True
        assert stats["items"][0]["variant_count"] == 2


# ==================== P1-8, P1-9, MCP 2025-03-26, Scoped Image, PG Dialect ====================
def test_p1_8_math_templates_p1_9_tiers_and_mcp_compliance(client):
    # 1) JM-08 domain consistency, JM-33 diagram + geometric consistency, JM-34/SP-27/SC-27 clean formatting
    rng = random.Random(42)
    jm08 = _jm08_essay_1(rng)
    assert "x\\ne 0" in jm08["stem"]

    for seed in range(15):
        j33_1 = _jm33_essay_1(random.Random(seed))
        assert j33_1.get("figure_spec") and j33_1["figure_spec"]["type"] == "circle_chord"
        fig = build_question_figure("JM-33", j33_1["stem"], figure_spec=j33_1["figure_spec"])
        assert fig is not None and "<svg" in fig[0] and ">O<" in fig[0] and ">C<" in fig[0]

    for seed in range(15):
        j33_2 = _jm33_essay_2(random.Random(seed))
        assert "70^\\circ" not in j33_2["solution"] and "65^\\circ" not in j33_2["solution"] and "75^\\circ" not in j33_2["solution"]
        assert "等腰梯形" in j33_2["solution"]

    j34 = _jm34_essay_2(rng)
    assert "\\dfrac" not in j34["sub_questions"][2]["answer"]
    assert "**" not in _sp27_mc_2(rng)["stem"]
    assert "**" not in _sc27_essay_2(rng)["stem"]

    # 2) Strict tier filter on multi_choice/experiment & allow_seen determinism
    reg, hdr = _setup_teacher(client, "p19")
    d_mc = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "blueprint": "gaokao_physics_std"},
    ).json()
    mc_idx = next(i for i, it in enumerate(d_mc["items"]) if it.get("question_kind") == "multi_choice")
    prev_mc = client.post(
        f"{API}/paper-drafts/{d_mc['id']}/items/{mc_idx}/candidates",
        headers=hdr,
        json={"mode": "same_node", "allow_cross_tier": False},
    ).json()
    for c in prev_mc["candidates"]:
        assert c["tier_matched"] is True

    # 3) MCP 2025-03-26 compliance: GET /mcp -> 405, notifications/cancelled -> 202, missing params -> -32602, version -> 1.1.8
    tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "antigravity", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    a_hdr = {"Authorization": f"Bearer {tok}"}

    get_mcp = client.get("/mcp")
    assert get_mcp.status_code == 405 and get_mcp.headers.get("allow") == "POST"

    notif = client.post("/mcp", headers=a_hdr, json={"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
    assert notif.status_code == 202

    bad_params = client.post(
        "/mcp",
        headers=a_hdr,
        json={"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": "lixi_claim_job", "arguments": {}}},
    )
    assert bad_params.status_code == 200
    assert bad_params.json()["error"]["code"] == -32602

    init_r = client.post("/mcp", headers=a_hdr, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).json()
    assert init_r["result"]["serverInfo"]["version"] == PRODUCT_VERSION

    # 4) Scoped image fetch tool lixi_get_job_image (allow authorized, deny unauthorized subject)
    stu, _, _ = _create_student_with_family(client, hdr, reg["classroom_id"])
    client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_only", "preferred_agent": "antigravity"},
    )
    up = client.post(
        f"{API}/submissions/upload",
        headers=hdr,
        data={"student_id": str(stu["id"]), "subject": "physics", "title": "图片受限接口测试", "total_score": "100"},
        files=[("files", ("img.png", _png_bytes("red"), "image/png"))],
    ).json()
    gjob = next(j for j in client.get(f"{API}/agent-bridge/jobs", headers=hdr).json() if j["resource_id"] == up["id"])

    img_rpc = client.post(
        "/mcp",
        headers=a_hdr,
        json={"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "lixi_get_job_image", "arguments": {"job_id": gjob["id"], "image_index": 0}}},
    ).json()
    assert not img_rpc["result"].get("isError")
    assert img_rpc["result"]["content"][0]["type"] == "image"
    assert len(base64.b64decode(img_rpc["result"]["content"][0]["data"])) > 100

    img_http = client.get(f"{API}/agent-bridge/jobs/{gjob['id']}/images/0", headers=a_hdr)
    assert img_http.status_code == 200 and len(img_http.content) > 100

    # Math-only token denied fetching physics job image
    math_tok = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": "antigravity", "subjects": ["math"], "can_write": False},
    ).json()["token"]
    assert client.get(f"{API}/agent-bridge/jobs/{gjob['id']}/images/0", headers={"Authorization": f"Bearer {math_tok}"}).status_code == 403

    # 5) Setup snippets use absolute script & python paths
    snips = build_agent_setup_snippets("http://127.0.0.1:18647")
    assert '"args": ["agent-bridge/mcp_server.py"]' not in snips["antigravity"]["snippet"]
    assert "mcp_server.py" in snips["antigravity"]["snippet"]

    # 6) PostgreSQL boolean migration dialect
    assert resolve_column_ddl("question_records", "hint_used", "INTEGER NOT NULL DEFAULT 0", "postgresql") == "BOOLEAN NOT NULL DEFAULT FALSE"
    assert resolve_column_ddl("question_records", "hint_used", "INTEGER NOT NULL DEFAULT 0", "sqlite") == "INTEGER NOT NULL DEFAULT 0"
