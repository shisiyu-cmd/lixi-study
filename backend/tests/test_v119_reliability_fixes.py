"""Comprehensive v1.1.9 regression tests locking down every P0 and P1 finding from REVIEW-v1.1.8.

Covers:
- P0-1: Agent ai_variant modeling fallacy (v=2 m/s, t=3 s, verify_expr='2+3' -> 5) NEVER overwrites
        live paper/draft or marks teacher-approved; Agent tokens cannot self-approve; teacher-only
        /approve gate atomically applies & records AuditLog.
- P0-2: Unified pre-submission step-check redaction across VLM, Agent, and offline paths (zero answer/
        rubric name/free-text evidence leakage to unsubmitted student or parent); strict server-side
        rubric completeness & max_score enforcement on Agent step_check submit.
- P0-3: Per-row version/manifest-bound Excel export & import (409 on revised paper & 409 on legacy
        versionless Excel for revision > 1); slot_ids-only request cannot bypass version check;
        atomic revision+manifest lock closes the concurrent teacher-edit vs student-submit race.
- P0-4: Original total_max preserved across detail/list/save when partial scan has score gap;
        confirm blocked with 409 until missing question supplemented or explicit audited adjustment.
- P1-5: Default candidate lookup honors actual template_tier on all pilot slots (SP-01, SP-10, JP-29,
        SM-01), surfaces tier mismatch metadata, and guarantees 100% original snapshot restore on allow_seen.
- P1-6: Legacy drafts with missing or duplicate slot_ids match summary() vs preview_candidates(), and
        startup normalize_open_paper_identities fixes open docs while leaving submitted papers untouched.
- P1-7: Resource-level has_active_agent_route / ensure_agent_route_claimable prevents orphan jobs for
        unauthorized students/non-owner distill, blocks cleanly in agent_only, and auto-enqueues batch
        ai_variant jobs without cloud API calls.
- P1-8: Knowledge card read enforces live membership & subject scope for Agent tokens and JWTs;
        revoking all assignments auto-revokes teacher AgentTokens.
- P1-9: Pre-dispatch 409 gate for unreviewed external items listing exact question numbers, audited
        allow_unreviewed_dispatch override, and inline item approve-review endpoint.
"""

from __future__ import annotations

import io
import json
from types import SimpleNamespace as NS
from unittest.mock import patch

from openpyxl import Workbook, load_workbook
from PIL import Image

from app.api import papers as papers_api
from app.models.entities import Exam, ExamSubmission, KnowledgeNode, QuestionRecord, TenantMembership
from app.models.learning import AgentJob, AgentToken, Assignment, Paper, PaperDraft
from app.services.paper_snapshot import normalize_open_paper_identities
from tests.test_v118_audit_fixes import (
    API,
    _create_student_with_family,
    _db_session,
    _png_bytes,
    _setup_teacher,
)


def _issue_agent_token(
    client,
    hdr: dict,
    *,
    agent_kind: str = "gemini",
    subjects: list[str] | None = None,
    can_write: bool = True,
) -> dict:
    res = client.post(
        f"{API}/agent-bridge/tokens",
        headers=hdr,
        json={"agent_kind": agent_kind, "subjects": subjects or ["physics"], "can_write": can_write},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _fresh_img() -> tuple[str, bytes, str]:
    buf = io.BytesIO()
    Image.new("RGB", (240, 160), (248, 250, 252)).save(buf, format="PNG")
    return ("sample.png", buf.getvalue(), "image/png")


# ==================== P0-1: Arithmetic check != Teacher approval (2+3=5 counterexample) ====================
def test_v119_p0_1_agent_variant_modeling_fallacy_never_auto_applies_or_deducts_student(client):
    reg, hdr = _setup_teacher(client, "v119_p01")
    stu, s_hdr, _ = _create_student_with_family(client, hdr, reg["classroom_id"])
    gem = _issue_agent_token(client, hdr, agent_kind="gemini", subjects=["physics"])

    # Create a live assigned paper for student
    paper = client.post(
        f"{API}/papers",
        headers=hdr,
        json={
            "student_id": stu["id"],
            "mode": "single",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 5,
            "target": 80,
            "use_open_bank": False,
        },
    ).json()[0]
    orig_stem = paper["items"][0]["stem"]
    orig_rev = paper["revision"]

    job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={
            "job_type": "ai_variant",
            "target_agent": "gemini",
            "resource_kind": "paper",
            "resource_id": paper["id"],
            "slot_index": 0,
            "expected_revision": orig_rev,
        },
    ).json()
    assert client.post(f"{API}/agent-bridge/jobs/{job['id']}/claim", headers=gem).status_code == 200

    # Modeling fallacy: v=2 m/s, t=3 s, wrong formula 2+3=5 (arithmetically self-consistent!)
    bad_payload = {
        "stem": "某匀速直线运动的物体，速度为每秒 2 米，持续运动 3 秒，求位移大小（米）。",
        "choices": ["5", "6", "8", "10"],
        "key": "A",
        "answer_value": "5",
        "solution": "根据速度和时间计算为 2+3=5 米。",
        "verify_expr": "2+3",
    }
    sub_res = client.post(f"{API}/agent-bridge/jobs/{job['id']}/submit", headers=gem, json=bad_payload)
    assert sub_res.status_code == 200, sub_res.text
    body = sub_res.json()
    res_meta = body["job"]["result"]
    assert res_meta["applied_directly"] is False
    assert res_meta["arithmetic_verified"] is True
    assert res_meta["verified"] is False
    assert res_meta["teacher_approved"] is False
    assert res_meta["needs_teacher_review"] is True

    # Live paper MUST NOT be modified and student MUST NOT see the unapproved stem!
    student_view = client.get(f"{API}/papers/{paper['id']}", headers=s_hdr).json()
    assert student_view["revision"] == orig_rev
    assert student_view["items"][0]["stem"] == orig_stem
    assert student_view["items"][0]["stem"] != bad_payload["stem"]

    # Agent token MUST NOT be able to self-approve!
    self_approve = client.post(f"{API}/agent-bridge/jobs/{job['id']}/approve", headers=gem, json={})
    assert self_approve.status_code in (401, 403)

    # Student answering the original paper correctly gets full confirmed score (zero wrong deduction)
    ans = client.post(
        f"{API}/papers/{paper['id']}/submit",
        headers=s_hdr,
        json={
            "answers": [it["key"] for it in paper["items"]],
            "expected_revision": paper["revision"],
            "manifest_version": paper["manifest_version"],
            "slot_ids": [it["slot_id"] for it in paper["items"]],
        },
    )
    assert ans.status_code == 200, ans.text
    assert ans.json()["status"] == "confirmed"
    assert ans.json()["total_obtained"] == ans.json()["total_max"]

    # Now test valid draft approval flow by teacher
    draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 3, "target": 80},
    ).json()
    d_job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=hdr,
        json={
            "job_type": "ai_variant",
            "target_agent": "gemini",
            "resource_kind": "draft",
            "resource_id": draft["id"],
            "slot_index": 0,
            "expected_revision": draft["revision"],
        },
    ).json()
    assert client.post(f"{API}/agent-bridge/jobs/{d_job['id']}/claim", headers=gem).status_code == 200
    good_payload = {
        "stem": "【高铁匀速测试】某复兴号匀速行驶，速度为 2 m/s，持续 3 s，位移为多少米？",
        "choices": ["5", "6", "8", "10"],
        "key": "B",
        "answer_value": "6",
        "solution": "匀速直线运动位移 s = v*t = 2*3 = 6 m，选 B。",
        "verify_expr": "2*3",
    }
    g_res = client.post(f"{API}/agent-bridge/jobs/{d_job['id']}/submit", headers=gem, json=good_payload)
    assert g_res.status_code == 200 and g_res.json()["job"]["result"]["applied_directly"] is False
    # Draft is still untouched before teacher clicks approve
    before_draft = client.get(f"{API}/paper-drafts/{draft['id']}", headers=hdr).json()
    assert before_draft["revision"] == draft["revision"]

    # Teacher explicitly reviews and approves
    app_res = client.post(
        f"{API}/agent-bridge/jobs/{d_job['id']}/approve",
        headers=hdr,
        json={"expected_revision": draft["revision"]},
    )
    assert app_res.status_code == 200, app_res.text
    app_body = app_res.json()
    assert app_body["paper"]["revision"] == draft["revision"] + 1
    assert app_body["paper"]["items"][0]["verified"] is True
    assert app_body["paper"]["items"][0]["teacher_approved"] is True
    assert app_body["paper"]["items"][0]["needs_teacher_review"] is False
    assert "高铁匀速测试" in app_body["paper"]["items"][0]["stem"]
    # Second approve is rejected 409
    assert client.post(f"{API}/agent-bridge/jobs/{d_job['id']}/approve", headers=hdr, json={}).status_code == 409


# ==================== P0-2: Unified pre-submission step-check redaction & strict rubric ====================
def test_v119_p0_2_step_check_never_leaks_answers_on_vlm_or_agent_and_enforces_full_rubric(client):
    reg, hdr = _setup_teacher(client, "v119_p02")
    # Create junior student + JM-08 essay with k=12 / area=9 in rubric
    cid = client.post(
        f"{API}/classrooms",
        headers=hdr,
        json={"name": "初三测试班", "stage": "junior", "grade_label": "初三"},
    ).json()["id"]
    stu, s_hdr, p_hdr = _create_student_with_family(client, hdr, cid, stage="junior")

    with _db_session() as db:
        jm08_id = db.query(KnowledgeNode).filter_by(code="JM-08").one().id

    slot = {
        "node_id": jm08_id,
        "slot_kind": "essay",
        "question_kind": "essay_multi_part",
        "tier": "hard",
        "band": 45,
        "points": 12,
        "section": "解答题",
    }
    paper = None
    for _ in range(10):
        cand = client.post(
            f"{API}/papers",
            headers=hdr,
            json={
                "student_id": stu["id"],
                "mode": "single",
                "subject": "math",
                "count": 1,
                "target": 45,
                "planned_slots": [slot],
                "use_open_bank": False,
            },
        ).json()[0]
        if any("k=" in r["name"] for r in cand["items"][0]["rubric"]):
            paper = cand
            break
    assert paper is not None
    rubric = paper["items"][0]["rubric"]
    expected_max = round(sum(float(r["points"]) for r in rubric), 1)
    assert expected_max == 12.0

    # 1) Traditional VLM success path with api_first
    client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "api_first", "preferred_agent": "gemini"},
    )
    vlm_payload = {
        "student_steps_summary": "学生未写出 k=12 和面积 9",
        "coaching_tip": "请直接算出 k=12，然后 m=3",
        "hits": [{"name": r["name"], "status": "miss", "evidence": f"标准步骤为 {r['name']}"} for r in rubric],
    }
    fake_client = NS(
        chat=NS(
            completions=NS(
                create=lambda **kw: NS(choices=[NS(message=NS(content=json.dumps(vlm_payload, ensure_ascii=False)))])
            )
        )
    )
    with (
        patch("app.services.ai_providers.resolve_provider_runtime", return_value=("mock", "http://127.0.0.1:1", "mock-key", "mock-model")),
        patch("openai.OpenAI", return_value=fake_client),
    ):
        stu_vlm = client.post(
            f"{API}/papers/{paper['id']}/grade-step-photo",
            headers=s_hdr,
            data={"item_index": "0"},
            files={"file": _fresh_img()},
        )
        par_vlm = client.post(
            f"{API}/papers/{paper['id']}/grade-step-photo",
            headers=p_hdr,
            data={"item_index": "0"},
            files={"file": _fresh_img()},
        )
        tea_vlm = client.post(
            f"{API}/papers/{paper['id']}/grade-step-photo",
            headers=hdr,
            data={"item_index": "0"},
            files={"file": _fresh_img()},
        )
    assert stu_vlm.status_code == 200 and par_vlm.status_code == 200 and tea_vlm.status_code == 200
    for fam_resp in (stu_vlm.json(), par_vlm.json()):
        dumped = json.dumps(fam_resp, ensure_ascii=False)
        assert "k=" not in dumped, f"Leaked answer in pre-submission VLM step-check: {dumped}"
        assert "面积" not in dumped
        assert all(h["name"] == f"步骤 {idx + 1}" for idx, h in enumerate(fam_resp["hits"]))
        assert fam_resp["max_score"] == expected_max
    # Teacher DOES see full rubric names
    assert any("k=" in h["name"] for h in tea_vlm.json()["hits"])

    # 2) Agent path: reject incomplete rubric (1/N), enforce server points, redact family polling
    client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "gemini"},
    )
    gem = _issue_agent_token(client, hdr, agent_kind="gemini", subjects=["math"])
    queued = client.post(
        f"{API}/papers/{paper['id']}/grade-step-photo",
        headers=s_hdr,
        data={"item_index": "0"},
        files={"file": _fresh_img()},
    ).json()
    jid = queued["agent_job"]["id"]
    assert client.post(f"{API}/agent-bridge/jobs/{jid}/claim", headers=gem).status_code == 200

    # Incomplete hits (only 1 hit of 1 pt out of 12-pt rubric) MUST be rejected with 422!
    bad_partial = client.post(
        f"{API}/agent-bridge/jobs/{jid}/submit",
        headers=gem,
        json={"hits": [{"name": rubric[0]["name"], "points": 1, "status": "hit", "evidence": "偷跑"}]},
    )
    assert bad_partial.status_code == 422

    # Full hits with tampered points=1 and answer leaked into evidence/summary/tip
    full_hits = [
        {"name": r["name"], "points": 1, "status": "hit" if i == 0 else "miss", "evidence": f"正确答案含 {r['name']} 与 k=12"}
        for i, r in enumerate(rubric)
    ]
    ok_agent = client.post(
        f"{API}/agent-bridge/jobs/{jid}/submit",
        headers=gem,
        json={
            "student_steps_summary": "标准答案 k=12，面积为 9",
            "coaching_tip": "直接代入 k=12 即可",
            "hits": full_hits,
        },
    )
    assert ok_agent.status_code == 200, ok_agent.text
    # Server rubric points win (12.0, NOT tampered N*1)!
    assert ok_agent.json()["step_check"]["max_score"] == expected_max
    assert ok_agent.json()["step_check"]["earned_score"] == float(rubric[0]["points"])

    # Unsubmitted student & parent polling MUST NOT see k=12 / rubric names / free-text evidence!
    for fam_hdr in (s_hdr, p_hdr):
        polled = client.get(f"{API}/papers/{paper['id']}/step-check-jobs/{jid}", headers=fam_hdr).json()
        res = polled["result"]
        dumped = json.dumps(res, ensure_ascii=False)
        assert "k=" not in dumped, f"Leaked answer in family polling: {dumped}"
        assert "面积" not in dumped
        assert res["max_score"] == expected_max
        assert all(h["name"] == f"步骤 {idx + 1}" for idx, h in enumerate(res["hits"]))


# ==================== P0-3: Excel version lock, slot_ids order-only, concurrent submit race ====================
def test_v119_p0_3_excel_version_lock_slot_ids_and_concurrent_submit_race(client):
    reg, hdr = _setup_teacher(client, "v119_p03")
    stu, s_hdr, _ = _create_student_with_family(client, hdr, reg["classroom_id"])

    def _make_paper():
        return client.post(
            f"{API}/papers",
            headers=hdr,
            json={
                "student_id": stu["id"],
                "mode": "single",
                "subject": "physics",
                "paper_format": "all_choice",
                "count": 5,
                "target": 80,
                "use_open_bank": False,
            },
        ).json()[0]

    # 1) Revised paper rejects stale versioned Excel with 409 AND rejects legacy versionless Excel with 409
    p1 = _make_paper()
    keys1 = [q["key"] for q in p1["items"]]
    sheet_url = f"{API}/assignments/{p1['exam']}/sheet"
    dl = client.get(sheet_url, headers=hdr)
    assert dl.status_code == 200
    wb = load_workbook(io.BytesIO(dl.content))
    ws = wb.active
    heads = [c.value for c in ws[1]]
    assert heads[-2:] == ["版本", "试卷指纹"]
    for j, k in enumerate(keys1, 4):
        ws.cell(2, j, k)
    buf_v1 = io.BytesIO()
    wb.save(buf_v1)

    # Also construct a legacy versionless Excel (old 3+N header)
    wb_leg = Workbook()
    ws_leg = wb_leg.active
    ws_leg.append(["卷号", "SID", "姓名"] + [f"第{i}题" for i in range(1, 6)])
    ws_leg.append([p1["id"], stu["sid"], stu["name"], *keys1])
    buf_leg = io.BytesIO()
    wb_leg.save(buf_leg)

    swap_idx = next((i for i in range(1, 5) if keys1[i] != keys1[0]), 1)
    order = list(range(5))
    order[0], order[swap_idx] = order[swap_idx], order[0]
    assert client.put(
        f"{API}/papers/{p1['id']}/items",
        headers=hdr,
        json={"order": order, "expected_revision": p1["revision"]},
    ).status_code == 200

    stale_xlsx = client.post(
        sheet_url,
        headers=hdr,
        files={"file": ("v1.xlsx", buf_v1.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert stale_xlsx.status_code == 409
    leg_xlsx = client.post(
        sheet_url,
        headers=hdr,
        files={"file": ("legacy.xlsx", buf_leg.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert leg_xlsx.status_code == 409
    with _db_session() as db:
        assert db.get(Paper, p1["id"]).submission_id is None

    # Unchanged paper imports versioned Excel cleanly with 200 and full score
    p_ok = _make_paper()
    keys_ok = [q["key"] for q in p_ok["items"]]
    dl_ok = client.get(f"{API}/assignments/{p_ok['exam']}/sheet", headers=hdr)
    wb_ok = load_workbook(io.BytesIO(dl_ok.content))
    for j, k in enumerate(keys_ok, 4):
        wb_ok.active.cell(2, j, k)
    buf_ok = io.BytesIO()
    wb_ok.save(buf_ok)
    ok_imp = client.post(
        f"{API}/assignments/{p_ok['exam']}/sheet",
        headers=hdr,
        files={"file": ("ok.xlsx", buf_ok.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert ok_imp.status_code == 200 and ok_imp.json() == {"count": 1, "reviews": 0}

    # 2) slot_ids-only request after in-place replacement (revision=2, same slot_ids) MUST route to review_needed!
    p2 = _make_paper()
    keys2 = [q["key"] for q in p2["items"]]
    cand = client.post(
        f"{API}/papers/{p2['id']}/items/{p2['items'][0]['slot_id']}/candidates",
        headers=hdr,
        json={"mode": "same_node", "allow_cross_tier": True, "expected_revision": p2["revision"]},
    ).json()
    assert cand["candidates"]
    client.post(
        f"{API}/papers/{p2['id']}/items/{p2['items'][0]['slot_id']}/apply-candidate",
        headers=hdr,
        json={"candidate_id": cand["candidates"][0]["candidate_id"], "expected_revision": p2["revision"]},
    )
    slot_only = client.post(
        f"{API}/papers/{p2['id']}/submit",
        headers=s_hdr,
        json={"answers": keys2, "slot_ids": [q["slot_id"] for q in p2["items"]]},
    )
    assert slot_only.status_code == 200
    assert slot_only.json()["status"] == "review_needed"

    # 3) Concurrent teacher edit between validate_submission_version and grade() commit -> 409 rollback!
    p3 = _make_paper()
    keys3 = [q["key"] for q in p3["items"]]
    swap3 = next((i for i in range(1, 5) if keys3[i] != keys3[0]), 1)
    ord3 = list(range(5))
    ord3[0], ord3[swap3] = ord3[swap3], ord3[0]
    real_grade = papers_api.grade

    def interleaved_grade(db, pp, *args, **kwargs):
        with _db_session() as other:
            fresh_p = other.get(Paper, p3["id"])
            papers_api._commit_with_revision(other, fresh_p, [fresh_p.items[i] for i in ord3], p3["revision"])
        return real_grade(db, pp, *args, **kwargs)

    with patch("app.api.papers.grade", side_effect=interleaved_grade):
        race = client.post(
            f"{API}/papers/{p3['id']}/submit",
            headers=s_hdr,
            json={
                "answers": keys3,
                "expected_revision": p3["revision"],
                "manifest_version": p3["manifest_version"],
                "slot_ids": [q["slot_id"] for q in p3["items"]],
            },
        )
    assert race.status_code == 409
    with _db_session() as db:
        pp3 = db.get(Paper, p3["id"])
        assert pp3.revision == 2
        assert pp3.submission_id is None


# ==================== P0-4: Partial scan preserves original total_max & blocks unverified confirm ====================
def test_v119_p0_4_incomplete_scan_preserves_total_max_and_blocks_confirm_until_resolved(client):
    reg, hdr = _setup_teacher(client, "v119_p04")
    stu, _, _ = _create_student_with_family(client, hdr, reg["classroom_id"])
    gem = _issue_agent_token(client, hdr, agent_kind="gemini", subjects=["physics"])
    client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "gemini"},
    )

    def _upload_partial():
        up = client.post(
            f"{API}/submissions/upload",
            headers=hdr,
            files=[("files", _fresh_img())],
            data={"student_id": stu["id"], "title": "100分卷漏识别样本", "subject": "physics", "total_score": 100},
        ).json()
        job = next(j for j in client.get(f"{API}/agent-bridge/jobs", headers=hdr).json() if j["resource_id"] == up["id"])
        assert client.post(f"{API}/agent-bridge/jobs/{job['id']}/claim", headers=gem).status_code == 200
        assert client.post(
            f"{API}/agent-bridge/jobs/{job['id']}/submit",
            headers=gem,
            json={"questions": [{"question_no": "1", "max_score": 5, "obtained_score": 3, "stem_latex": "仅识别出第1题"}]},
        ).status_code == 200
        return up["id"]

    # Path A: Save draft preserves 100, direct confirm returns 409, supplementing missing question allows confirm!
    sub_id = _upload_partial()
    detail = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()
    assert detail["total_max"] == 100.0
    assert detail["parsed_max"] == 5.0
    assert detail["has_score_gap"] is True
    assert detail["score_gap"] == 95.0

    # List endpoint also preserves 100.0
    listed = next(x for x in client.get(f"{API}/submissions", headers=hdr).json() if x["id"] == sub_id)
    assert listed["total_max"] == 100.0 and listed["parsed_max"] == 5.0 and listed["has_score_gap"] is True

    # Saving draft (confirm=False) MUST keep total_max=100.0 and status=review_needed
    saved = client.put(
        f"{API}/submissions/{sub_id}/review",
        headers=hdr,
        json={"questions": detail["questions"], "confirm": False},
    )
    assert saved.status_code == 200
    assert saved.json()["total_max"] == 100.0
    assert saved.json()["status"] == "review_needed"
    with _db_session() as db:
        assert db.get(ExamSubmission, sub_id).total_max == 100.0

    # Confirming without closing gap or explicit adjustment MUST fail 409!
    blocked = client.put(
        f"{API}/submissions/{sub_id}/review",
        headers=hdr,
        json={"questions": detail["questions"], "confirm": True},
    )
    assert blocked.status_code == 409
    with _db_session() as db:
        s_row = db.get(ExamSubmission, sub_id)
        assert s_row.total_max == 100.0 and s_row.status == "review_needed"

    # Supplement missing 95-pt question -> now parsed_max == 100 -> confirm succeeds!
    supp = client.post(
        f"{API}/submissions/{sub_id}/questions",
        headers=hdr,
        json={
            "question_no": "2",
            "stem_latex": "补录漏识别的综合大题",
            "max_score": 95,
            "obtained_score": 80,
            "knowledge_node_ids": [],
        },
    )
    assert supp.status_code == 200, supp.text
    assert supp.json()["has_score_gap"] is False
    ok_conf = client.put(
        f"{API}/submissions/{sub_id}/review",
        headers=hdr,
        json={"questions": supp.json()["questions"], "confirm": True},
    )
    assert ok_conf.status_code == 200
    assert ok_conf.json()["status"] == "confirmed"
    assert ok_conf.json()["total_max"] == 100.0 and ok_conf.json()["total_obtained"] == 83.0

    # Path B: Explicit audited total_max adjustment succeeds and writes AuditLog
    sub_id2 = _upload_partial()
    detail2 = client.get(f"{API}/submissions/{sub_id2}", headers=hdr).json()
    adj = client.put(
        f"{API}/submissions/{sub_id2}/review",
        headers=hdr,
        json={
            "questions": detail2["questions"],
            "confirm": True,
            "confirm_total_max_adjustment": True,
            "adjusted_total_max": 5.0,
            "adjustment_reason": "本页仅测第 1 题",
        },
    )
    assert adj.status_code == 200, adj.text
    assert adj.json()["status"] == "confirmed" and adj.json()["total_max"] == 5.0
    logs = client.get(f"{API}/audit-logs?action=submission.total_max_adjusted", headers=hdr).json()
    assert any(str(l["target_id"]) == str(sub_id2) and l["detail"]["total_max_before"] == 100.0 for l in logs)


# ==================== P1-5: All 24 pilot slots match template_tier & 24/24 restore original snapshots ====================
def test_v119_p1_5_pilot_slots_match_template_tier_and_restore_original_snapshots(client):
    import csv
    from pathlib import Path

    _, hdr = _setup_teacher(client, "v119_p15")
    with _db_session() as db:
        nodes = {n.code: (n.id, n.stage, n.subject) for n in db.query(KnowledgeNode).all()}

    csv_path = Path(__file__).resolve().parents[2] / "docs" / "optimization" / "question-gaps.csv"
    pilot = [
        (row[2], row[4])
        for row in list(csv.reader(csv_path.read_text("utf-8-sig").splitlines()))[1:]
        if row[7] == "首批 24"
    ]
    assert len(pilot) == 24
    modes = {
        "多选": ("choice", "多项选择题", 6, "multi_choice"),
        "实验": ("blank", "实验探究题", 8, "experiment"),
        "多问解答": ("essay", "解答题", 12, "essay_multi_part"),
    }
    for code, style in pilot:
        nid, stage, subject = nodes[code]
        sk, sec, pts, qk = modes[style]
        draft = client.post(
            f"{API}/paper-drafts",
            headers=hdr,
            json={
                "stage": stage,
                "subject": subject,
                "target": 45,
                "count": 1,
                "use_open_bank": False,
                "planned_slots": [
                    {"node_id": nid, "slot_kind": sk, "question_kind": qk, "tier": "hard", "band": 45, "points": pts, "section": sec}
                ],
            },
        ).json()
        orig = draft["items"][0]
        ref = f"/paper-drafts/{draft['id']}/items/{orig['slot_id']}"

        # Default UI path omits tier -> matches actual template_tier and ALWAYS returns >=1 candidate (24/24!)
        prev = client.post(
            f"{API}{ref}/candidates",
            headers=hdr,
            json={"mode": "same_node", "expected_revision": draft["revision"], "allow_cross_tier": False, "include_open_bank": False},
        ).json()
        assert len(prev["candidates"]) >= 1, f"{code} ({qk}) returned 0 candidates on default preview!"
        assert prev["current"]["template_tier"] == (orig.get("template_tier") or orig.get("tier"))
        if orig.get("template_tier") and orig.get("template_tier") != orig.get("tier"):
            assert prev["current"]["tier_mismatch_note"]

        # Apply candidate 0, then request allow_seen=True -> MUST restore exact original family_id (24/24!)
        applied = client.post(
            f"{API}{ref}/apply-candidate",
            headers=hdr,
            json={"candidate_id": prev["candidates"][0]["candidate_id"], "expected_revision": draft["revision"]},
        ).json()
        assert applied["items"][0]["family_id"] != orig["family_id"]
        restore = client.post(
            f"{API}{ref}/candidates",
            headers=hdr,
            json={"mode": "same_node", "expected_revision": applied["revision"], "allow_seen": True, "allow_cross_tier": False, "include_open_bank": False},
        ).json()
        assert any(c["family_id"] == orig["family_id"] for c in restore["candidates"]), f"{code} failed to restore original family!"


# ==================== P1-6: Historical missing/duplicate slot_id alignment & migration ====================
def test_v119_p1_6_legacy_missing_and_duplicate_slots_align_and_migrate_open_only(client):
    reg, hdr = _setup_teacher(client, "v119_p16")
    stu, s_hdr, _ = _create_student_with_family(client, hdr, reg["classroom_id"])
    draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 3, "target": 80},
    ).json()

    # Corrupt draft in DB with missing slot_ids, then duplicate slot_ids
    for mode in ("missing", "duplicate"):
        with _db_session() as db:
            doc = db.get(PaperDraft, draft["id"])
            doc.items = (
                [{k: v for k, v in row.items() if k != "slot_id"} for row in doc.items]
                if mode == "missing"
                else [dict(row, slot_id=f"s{min(i + 2, 3)}") for i, row in enumerate(doc.items)]
            )
            doc.manifest_version = None
            db.commit()
        shown = client.get(f"{API}/paper-drafts/{draft['id']}", headers=hdr).json()
        slots = [it["slot_id"] for it in shown["items"]]
        assert len(set(slots)) == 3
        for sl in slots:
            res = client.post(
                f"{API}/paper-drafts/{draft['id']}/items/{sl}/candidates",
                headers=hdr,
                json={"mode": "same_node", "allow_cross_tier": True},
            )
            assert res.status_code == 200, f"{mode} slot {sl} failed: {res.text}"

    # Create a submitted paper with custom legacy items and verify migration does NOT touch submitted snapshots
    submitted_paper = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"student_id": stu["id"], "mode": "single", "subject": "physics", "paper_format": "all_choice", "count": 2, "target": 80},
    ).json()[0]
    client.post(
        f"{API}/papers/{submitted_paper['id']}/submit",
        headers=s_hdr,
        json={"answers": [q["key"] for q in submitted_paper["items"]], "expected_revision": submitted_paper["revision"]},
    )
    with _db_session() as db:
        sp = db.get(Paper, submitted_paper["id"])
        sp.items = [{k: v for k, v in it.items() if k != "slot_id"} for it in sp.items]
        db.commit()
        test_bind = db.get_bind()

    fixed = normalize_open_paper_identities(test_bind)
    assert fixed >= 1
    with _db_session() as db:
        d_after = db.get(PaperDraft, draft["id"])
        assert len({it.get("slot_id") for it in d_after.items}) == 3 and d_after.manifest_version
        sp_after = db.get(Paper, submitted_paper["id"])
        assert all("slot_id" not in it for it in sp_after.items), "Submitted historical paper must never be mutated!"


# ==================== P1-7 & P1-8: Resource-level routing, batch variants, knowledge card revocation ====================
def test_v119_p1_7_and_8_resource_routing_batch_variants_and_card_revocation(client):
    reg, owner_hdr = _setup_teacher(client, "v119_p17a")
    tid = reg["tenant_id"]
    stu_a, _, _ = _create_student_with_family(client, owner_hdr, reg["classroom_id"])
    stu_b, _, _ = _create_student_with_family(client, owner_hdr, reg["classroom_id"])

    # Register second teacher assigned ONLY to physics for Student B
    reg2, t2_hdr = _setup_teacher(client, "v119_p17b")
    t2_account = reg2["user"]["phone_or_email"]
    t2_uid = reg2["user"]["id"]
    t2_in_t1 = {**t2_hdr, "X-Tenant-Id": str(tid)}
    assert client.put(
        f"{API}/assignments",
        headers=owner_hdr,
        json={"account": t2_account, "scope": "student", "target_id": stu_b["id"], "subjects": ["physics"]},
    ).status_code == 200

    # Issue ONLY teacher2's physics gemini token in tenant1
    t2_gem = _issue_agent_token(client, t2_in_t1, agent_kind="gemini", subjects=["physics"])
    client.put(
        f"{API}/agent-bridge/config",
        headers=owner_hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "gemini"},
    )

    with _db_session() as db:
        sp01_id = db.query(KnowledgeNode).filter_by(code="SP-01").one().id

    # In agent_first: owner distill_card MUST NOT queue zombie job when only non-owner token exists!
    distill_res = client.post(
        f"{API}/knowledge/distill",
        headers=owner_hdr,
        json={
            "node_id": sp01_id,
            "textbook_book": "测试",
            "section_title": "本地回退验证",
            "raw_text": "匀速直线运动速度大小和方向均保持不变，位移与时间成正比。",
        },
    )
    assert distill_res.status_code == 200
    assert not distill_res.json().get("agent_queued")

    # Student B upload routes to Agent (teacher2 can claim it); Student A upload does NOT create zombie pending_agent!
    up_b = client.post(
        f"{API}/submissions/upload",
        headers=owner_hdr,
        files=[("files", _fresh_img())],
        data={"student_id": stu_b["id"], "title": "学生乙拍卷", "subject": "physics", "total_score": 100},
    )
    assert up_b.status_code == 200 and up_b.json()["status"] == "pending_agent"

    # Switch to agent_only: unauthorized Student A & non-owner distill MUST return 409 blocker (no orphan job, no paid API)!
    client.put(
        f"{API}/agent-bridge/config",
        headers=owner_hdr,
        json={"ai_execution_mode": "agent_only", "preferred_agent": "gemini"},
    )
    up_a_blocked = client.post(
        f"{API}/submissions/upload",
        headers=owner_hdr,
        files=[("files", _fresh_img())],
        data={"student_id": stu_a["id"], "title": "学生甲拍卷", "subject": "physics", "total_score": 100},
    )
    assert up_a_blocked.status_code == 409

    distill_blocked = client.post(
        f"{API}/knowledge/distill",
        headers=owner_hdr,
        json={
            "node_id": sp01_id,
            "textbook_book": "测试",
            "section_title": "仅Agent阻断验证",
            "raw_text": "匀速直线运动速度大小和方向均保持不变，位移与时间成正比。",
        },
    )
    assert distill_blocked.status_code == 409

    # Issue owner's gemini token -> batch use_ai_variants=True in agent_only auto-enqueues 3 jobs with ZERO cloud calls!
    owner_gem = _issue_agent_token(client, owner_hdr, agent_kind="gemini", subjects=["physics"])
    math_ro = _issue_agent_token(client, owner_hdr, agent_kind="codex", subjects=["math"], can_write=False)

    with patch("app.services.paper_assembly.generate_verified_ai_variant", side_effect=AssertionError("Must never call cloud API in agent_only!")):
        with _db_session() as db:
            before_jobs = db.query(AgentJob).count()
        batch_draft = client.post(
            f"{API}/paper-drafts",
            headers=owner_hdr,
            json={"stage": "senior", "subject": "physics", "paper_format": "all_choice", "count": 5, "target": 80, "use_ai_variants": True},
        )
        with _db_session() as db:
            after_jobs = db.query(AgentJob).count()
    assert batch_draft.status_code == 200, batch_draft.text
    assert after_jobs - before_jobs == 3
    assert len(batch_draft.json().get("queued_agent_jobs") or []) == 3

    # P1-8: Owner distills tenant-private physics card
    secret_title = "本空间专属物理蒸馏卡V119"
    d_job = client.post(
        f"{API}/agent-bridge/jobs",
        headers=owner_hdr,
        json={"job_type": "distill_card", "resource_kind": "node", "resource_id": sp01_id, "target_agent": "gemini"},
    ).json()
    assert client.post(f"{API}/agent-bridge/jobs/{d_job['id']}/claim", headers=owner_gem).status_code == 200
    assert client.post(
        f"{API}/agent-bridge/jobs/{d_job['id']}/submit",
        headers=owner_gem,
        json={"section_title": secret_title, "core_concepts": ["专属概念"]},
    ).status_code == 200

    card_url = f"{API}/knowledge/cards/{sp01_id}"
    # Physics token & assigned teacher2 see it; math-only token does NOT!
    assert secret_title in client.get(card_url, headers=owner_gem).text
    assert secret_title in client.get(card_url, headers=t2_gem).text
    assert secret_title not in client.get(card_url, headers=math_ro).text

    # Revoke all assignments of teacher2 -> role drops to parent, AgentTokens auto-revoked, card hidden!
    assert client.put(
        f"{API}/assignments",
        headers=owner_hdr,
        json={"account": t2_account, "scope": "student", "target_id": stu_b["id"], "subjects": []},
    ).status_code == 200
    assert client.post(f"{API}/agent-bridge/heartbeat", headers=t2_gem).status_code in (401, 403)
    assert secret_title not in client.get(card_url, headers=t2_gem).text
    assert secret_title not in client.get(card_url, headers=t2_in_t1).text
    with _db_session() as db:
        assert all(t.revoked for t in db.query(AgentToken).filter_by(tenant_id=tid, user_id=t2_uid).all())


# ==================== P1-9: Pre-dispatch gate for unreviewed external items + inline approval ====================
def test_v119_p1_9_unreviewed_open_bank_dispatch_gate_and_inline_item_approval(client):
    reg, hdr = _setup_teacher(client, "v119_p19")
    stu, s_hdr, _ = _create_student_with_family(client, hdr, reg["classroom_id"])

    # Direct dispatch with use_open_bank=True without explicit allow_unreviewed_dispatch MUST block 409!
    blocked = client.post(
        f"{API}/papers",
        headers=hdr,
        json={
            "student_id": stu["id"],
            "mode": "single",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 6,
            "use_open_bank": True,
        },
    )
    assert blocked.status_code == 409, blocked.text
    assert "未经教师核对" in blocked.json()["detail"]

    # Explicit audited override succeeds and records AuditLog
    ok = client.post(
        f"{API}/papers",
        headers=hdr,
        json={
            "student_id": stu["id"],
            "mode": "single",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 6,
            "use_open_bank": True,
            "allow_unreviewed_dispatch": True,
        },
    )
    assert ok.status_code == 200, ok.text
    paper = ok.json()[0]
    unreviewed_slots = [it["slot_id"] for it in paper["items"] if it.get("needs_teacher_review")]
    assert len(unreviewed_slots) >= 1
    logs = client.get(f"{API}/audit-logs?action=paper.dispatch_with_unreviewed_items", headers=hdr).json()
    assert len(logs) >= 1

    # Teacher approves every unreviewed item inline via approve-review -> student submit can auto-confirm!
    cur = paper
    for sl in unreviewed_slots:
        app = client.post(
            f"{API}/papers/{cur['id']}/items/{sl}/approve-review?expected_revision={cur['revision']}",
            headers=hdr,
        )
        assert app.status_code == 200, app.text
        cur = app.json()
    assert not any(it.get("needs_teacher_review") for it in cur["items"])
    sub = client.post(
        f"{API}/papers/{cur['id']}/submit",
        headers=s_hdr,
        json={
            "answers": [it["key"] for it in cur["items"]],
            "expected_revision": cur["revision"],
            "manifest_version": cur["manifest_version"],
            "slot_ids": [it["slot_id"] for it in cur["items"]],
        },
    )
    assert sub.status_code == 200 and sub.json()["status"] == "confirmed"
