"""Regression tests for M1 (B1/B2 candidate preview/apply, family_id, single-source counts,
RBAC, idempotency, concurrency, no silent cycle-back, honest actual_tier) and M2 Pilot 4
templates (SP-10 multi_choice, JP-29 experiment, JC-23 3-part essay, JB-12 3-part essay)."""

from __future__ import annotations

import itertools
import random
import re
import time
from pathlib import Path
from uuid import uuid4

from app.services.grading import evaluate_score
from app.services.diagrams import build_question_figure
from app.services.question_bank.biology_junior import _jb12_essay_2
from app.services.question_bank.chemistry_junior import _jc23_essay_2
from app.services.question_bank.physics_junior import _jp29_exp, _jp29_exp_2
from app.services.question_bank.physics_senior import _sp10_mc, _sp10_mc_2
from app.services.question_catalog import catalog_summary, family_id_of
from app.services import replacements as repl_svc
from app.services.variants import _scale_sub_questions

API = "/api/v1"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _setup_actor(client, tag: str, *, stage: str = "senior"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": f"测试师{tag}",
            "portal": "teacher",
            "tenant_name": f"测试校{uid}",
            "tenant_type": "school",
        },
    )
    assert reg.status_code == 200, reg.text
    t_hdr = {"Authorization": "Bearer " + reg.json()["access_token"]}
    cid = client.get(API + "/classrooms", headers=t_hdr).json()[0]["id"]
    stu = client.post(
        API + "/students",
        headers=t_hdr,
        json={
            "classroom_id": cid,
            "name": f"学生{tag}",
            "grade_label": "高二" if stage == "senior" else "初三",
            "stage": stage,
        },
    ).json()
    client.put(API + f"/students/{stu['id']}/pin", headers=t_hdr, json={"pin": "123456"})
    stu_tok = client.post(API + "/auth/study", json={"sid": stu["sid"], "pin": "123456"}).json()["access_token"]
    s_hdr = {"Authorization": "Bearer " + stu_tok, "X-Portal": "student"}
    return t_hdr, s_hdr, cid, stu


def test_b1_family_id_and_single_source_catalog_counts():
    # 1) Numeric renumbering & choice reordering keep the exact same family_id
    a1 = {
        "code": "SP-10",
        "question_kind": "multi_choice",
        "stem": "某电源的 U-I 图线纵轴截距为 12 V、斜率绝对值为 1 Ω。现接 R=3 Ω 纯电阻。",
        "choices": ["A1", "B1", "C1", "D1"],
    }
    a2 = {
        "code": "SP-10",
        "question_kind": "multi_choice",
        "stem": "某电源的 U-I 图线纵轴截距为 20 V、斜率绝对值为 2 Ω。现接 R=8 Ω 纯电阻。",
        "choices": ["D1", "A1", "C1", "B1"],
    }
    assert family_id_of(a1) == family_id_of(a2)

    # 2) Different approaches on the same node get distinct family_ids
    mc1 = _sp10_mc(random.Random(1))
    mc2 = _sp10_mc_2(random.Random(2))
    mc1["code"] = mc2["code"] = "SP-10"
    assert family_id_of(mc1) != family_id_of(mc2)

    exp1 = _jp29_exp(random.Random(1))
    exp2 = _jp29_exp_2(random.Random(2))
    exp1["code"] = exp2["code"] = "JP-29"
    assert family_id_of(exp1) != family_id_of(exp2)

    # 3) Single-source open bank count matches README.md & SOURCES.md (107,342)
    summary = catalog_summary()
    total = summary["searchable_total"]
    assert total == 107_342
    assert summary["searchable_original"] == 330
    assert summary["searchable_external"] == 107_012
    assert f"{total:,}" in (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert f"{total:,}" in (REPO_ROOT / "backend/app/seeds/open_bank/SOURCES.md").read_text(encoding="utf-8")


def test_b2_candidate_preview_apply_idempotency_conflicts_and_rbac(client):
    t1_hdr, s1_hdr, cid1, stu1 = _setup_actor(client, "cand1", stage="senior")
    t2_hdr, _, _, _ = _setup_actor(client, "cand2", stage="senior")

    # Create a private draft with explicit slots so slot_id is present
    draft_resp = client.post(
        API + "/paper-drafts",
        headers=t1_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 4,
            "target": 65,
            "book_from": 1,
            "book": 4,
        },
    )
    assert draft_resp.status_code == 200, draft_resp.text
    draft = draft_resp.json()
    did = draft["id"]
    rev0 = draft["revision"]
    slot_ref = draft["items"][0].get("slot_id") or "0"
    orig_stem = draft["items"][0]["stem"]

    # 1) Preview by slot_id (or index) is read-only and does NOT mutate revision
    prev = client.post(
        API + f"/paper-drafts/{did}/items/{slot_ref}/candidates",
        headers=t1_hdr,
        json={"mode": "same_node", "limit": 3},
    )
    assert prev.status_code == 200, prev.text
    pdata = prev.json()
    assert pdata["base_revision"] == rev0
    assert 1 <= len(pdata["candidates"]) <= 3
    fids = [c["family_id"] for c in pdata["candidates"]]
    assert len(set(fids)) == len(fids), "candidates must have distinct family_ids"
    for c in pdata["candidates"]:
        assert c["candidate_id"].startswith("cand_")
        assert c["source_label"]
        assert c["actual_tier"] in ("basic", "medium", "hard")
        assert c["change_summary"]
        assert c["item"]["stem"] != orig_stem

    # Confirm draft revision untouched by preview
    cur_draft = client.get(API + f"/paper-drafts/{did}", headers=t1_hdr).json()
    assert cur_draft["revision"] == rev0
    assert cur_draft["items"][0]["stem"] == orig_stem

    # 2) Student and cross-tenant teacher MUST be denied (403/404)
    chosen = pdata["candidates"][0]
    assert client.post(
        API + f"/paper-drafts/{did}/items/0/candidates",
        headers=s1_hdr,
        json={"mode": "same_node"},
    ).status_code == 403
    assert client.post(
        API + f"/paper-drafts/{did}/items/0/apply-candidate",
        headers=s1_hdr,
        json={"candidate_id": chosen["candidate_id"], "expected_revision": rev0},
    ).status_code == 403
    assert client.post(
        API + f"/paper-drafts/{did}/items/0/apply-candidate",
        headers=t2_hdr,
        json={"candidate_id": chosen["candidate_id"], "expected_revision": rev0},
    ).status_code in (403, 404)

    # Presentation payload never leaks answers/candidates
    pres = client.get(API + f"/paper-drafts/{did}/presentation", headers=t1_hdr)
    assert pres.status_code == 200
    pres_text = pres.text
    assert "candidates" not in pres.json()
    assert all("key" not in it and "solution" not in it for it in pres.json()["items"])
    assert chosen["candidate_id"] not in pres_text

    # 3) Apply candidate with operation_id -> exact previewed item lands & revision bumps by 1
    op_id = f"op_{uuid4().hex[:10]}"
    ap1 = client.post(
        API + f"/paper-drafts/{did}/items/0/apply-candidate",
        headers=t1_hdr,
        json={
            "candidate_id": chosen["candidate_id"],
            "expected_revision": rev0,
            "operation_id": op_id,
        },
    )
    assert ap1.status_code == 200, ap1.text
    d_after = ap1.json()
    assert d_after["revision"] == rev0 + 1
    assert d_after["items"][0]["stem"] == chosen["item"]["stem"]
    assert d_after["items"][0]["key"] == chosen["item"]["key"]

    # 4) Idempotent retry with SAME operation_id returns exact same result & NO extra revision bump
    ap_retry = client.post(
        API + f"/paper-drafts/{did}/items/0/apply-candidate",
        headers=t1_hdr,
        json={
            "candidate_id": chosen["candidate_id"],
            "expected_revision": rev0,
            "operation_id": op_id,
        },
    )
    assert ap_retry.status_code == 200, ap_retry.text
    assert ap_retry.json()["revision"] == rev0 + 1
    assert ap_retry.json()["items"][0]["stem"] == chosen["item"]["stem"]

    # 5) Stale expected_revision -> 409; expired candidate -> 410
    prev2 = client.post(
        API + f"/paper-drafts/{did}/items/1/candidates",
        headers=t1_hdr,
        json={"mode": "same_node", "limit": 2},
    ).json()
    cid_stale = prev2["candidates"][0]["candidate_id"]
    stale_res = client.post(
        API + f"/paper-drafts/{did}/items/1/apply-candidate",
        headers=t1_hdr,
        json={"candidate_id": cid_stale, "expected_revision": rev0, "operation_id": f"op_{uuid4().hex[:8]}"},
    )
    assert stale_res.status_code == 409, stale_res.text

    # Force expiry of candidate -> 410
    with repl_svc._LOCK:
        repl_svc._CANDIDATES[cid_stale].expires_at = time.time() - 5
    exp_res = client.post(
        API + f"/paper-drafts/{did}/items/1/apply-candidate",
        headers=t1_hdr,
        json={"candidate_id": cid_stale, "expected_revision": rev0 + 1, "operation_id": f"op_{uuid4().hex[:8]}"},
    )
    assert exp_res.status_code == 410, exp_res.text

    # 6) Dispatched student paper: teacher can preview/apply before submission, student gets 403,
    #    and after student submits -> teacher apply gets 409
    p_resp = client.post(
        API + "/papers",
        headers=t1_hdr,
        json={
            "mode": "single",
            "student_id": stu1["id"],
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 3,
            "target": 70,
            "book_from": 1,
            "book": 3,
        },
    )
    assert p_resp.status_code == 200, p_resp.text
    p_payload = p_resp.json()
    first_paper = p_payload[0] if isinstance(p_payload, list) else p_payload["papers"][0]
    pid = first_paper["id"]
    p_rev = first_paper["revision"]

    # Student GET paper never leaks answers/solutions
    s_view = client.get(API + f"/papers/{pid}", headers=s1_hdr)
    assert s_view.status_code == 200
    assert all("key" not in it and "solution" not in it for it in s_view.json()["items"])

    # Student denied preview & apply on their own paper
    assert client.post(
        API + f"/papers/{pid}/items/0/candidates",
        headers=s1_hdr,
        json={"mode": "same_node"},
    ).status_code == 403

    # Teacher previews before submission
    p_prev = client.post(
        API + f"/papers/{pid}/items/0/candidates",
        headers=t1_hdr,
        json={"mode": "same_node"},
    )
    assert p_prev.status_code == 200, p_prev.text
    p_cid = p_prev.json()["candidates"][0]["candidate_id"]

    # Student submits online answers -> paper becomes immutable -> apply returns 409
    sub = client.post(
        API + f"/papers/{pid}/submit",
        headers=s1_hdr,
        json={"answers": ["A", "A", "A"]},
    )
    assert sub.status_code == 200, sub.text
    after_sub = client.post(
        API + f"/papers/{pid}/items/0/apply-candidate",
        headers=t1_hdr,
        json={"candidate_id": p_cid, "expected_revision": p_rev},
    )
    assert after_sub.status_code == 409, after_sub.text


def test_b2_revoked_subject_denied_between_preview_and_apply(client):
    # Principal grants a subject teacher physics access in admin's tenant; teacher creates draft &
    # previews candidates; principal revokes physics scope -> apply MUST be rejected with 403!
    admin_hdr, _, cid, _ = _setup_actor(client, "rev_admin", stage="senior")
    admin_tid = client.get(API + "/classrooms", headers=admin_hdr).json()[0]["tenant_id"]

    sub_email = f"sub_{uuid4().hex[:6]}@school.test"
    sub_reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": sub_email,
            "password": "Password123!",
            "full_name": "物科教师",
            "portal": "teacher",
            "tenant_name": f"个人空间_{uuid4().hex[:4]}",
            "tenant_type": "tutor",
        },
    )
    assert sub_reg.status_code == 200, sub_reg.text
    sub_hdr = {
        "Authorization": "Bearer " + sub_reg.json()["access_token"],
        "X-Tenant-Id": str(admin_tid),
    }

    grant = client.put(
        API + "/assignments",
        headers=admin_hdr,
        json={"account": sub_email, "scope": "classroom", "target_id": cid, "subjects": ["physics"]},
    )
    assert grant.status_code == 200, grant.text

    draft = client.post(
        API + "/paper-drafts",
        headers=sub_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 3,
            "target": 70,
            "book_from": 1,
            "book": 3,
        },
    )
    assert draft.status_code == 200, draft.text
    did = draft.json()["id"]
    rev = draft.json()["revision"]
    prev = client.post(
        API + f"/paper-drafts/{did}/items/0/candidates",
        headers=sub_hdr,
        json={"mode": "same_node"},
    )
    assert prev.status_code == 200, prev.text
    cand_id = prev.json()["candidates"][0]["candidate_id"]

    # Revoke physics permission -> restrict to math only
    upd = client.put(
        API + "/assignments",
        headers=admin_hdr,
        json={"account": sub_email, "scope": "classroom", "target_id": cid, "subjects": ["math"]},
    )
    assert upd.status_code == 200, upd.text

    # Applying the previously cached candidate MUST fail with 403
    denied = client.post(
        API + f"/paper-drafts/{did}/items/0/apply-candidate",
        headers=sub_hdr,
        json={"candidate_id": cand_id, "expected_revision": rev},
    )
    assert denied.status_code == 403, denied.text


def test_b2_no_silent_cycle_back_and_pilot4_sp10_mc_16_subsets(client):
    # 1) Verify all 4 parameter sets of _sp10_mc_2 mathematically + 16-subset grading on BOTH templates
    seen_stems = set()
    for seed in range(30):
        item = _sp10_mc_2(random.Random(seed))
        seen_stems.add(item["stem"])
        assert item["question_kind"] == "multi_choice"
        assert item["key"] == "ACD"
        assert len(item["choices"]) == 4 and len(set(item["choices"])) == 4
        nums = re.findall(r"\$(?:R=)?([0-9.]+)\\(?:text\{ V\}| \\Omega)", item["stem"])
        vals = [float(x) for x in nums]
        E, r, R = vals[0], vals[1], vals[2]
        assert abs(E / (R + r) - round(E / (R + r))) < 1e-9
        I = int(round(E / (R + r)))
        U = int(round(I * R))
        P_out = U * I
        P_max = (E * E) / (4 * r)
        assert P_out < P_max, "Operating point must be strictly below P_max so option B is strictly false"
        assert f"${I}\\text{{ A}}$" in item["choices"][0] and f"${U}\\text{{ V}}$" in item["choices"][0]
    assert len(seen_stems) == 4, f"expected all 4 exact parameter sets, got {len(seen_stems)}"

    # Exhaustive 16-subset grading enumeration on BOTH _sp10_mc ("ABC") and _sp10_mc_2 ("ACD") at 6 pts
    for key, tmpl in [("ABC", _sp10_mc(random.Random(1))), ("ACD", _sp10_mc_2(random.Random(1)))]:
        graded_item = dict(tmpl, points=6, kind="choice")
        key_set = set(key)
        for r_len in range(5):
            for combo in itertools.combinations("ABCD", r_len):
                ans = "".join(combo)
                res = evaluate_score(graded_item, ans, max_points=6, subject="physics")
                score, ok = res["score"], res["correct"]
                cset = set(combo)
                if cset == key_set:
                    assert score == 6.0 and ok is True
                elif cset and cset < key_set:
                    assert score == 3.0 and ok is False
                else:
                    assert score == 0.0 and ok is False

    # 2) Bidirectional replacement + NO silent cycle-back on SP-10 multi_choice via live API
    t_hdr, _, _, _ = _setup_actor(client, "sp10mc", stage="senior")
    plan = client.post(
        API + "/papers/plan",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "blueprint": "gaokao_physics_std",
            "plan_seed": 7,
        },
    )
    assert plan.status_code == 200, plan.text
    slots = plan.json()["slots"]
    # Find a multi_choice slot and lock it to SP-10
    mc_slot = next(s for s in slots if s.get("question_kind") == "multi_choice")
    sp10_nodes = client.get(API + "/knowledge-graph?stage=senior&subject=physics", headers=t_hdr).json()["nodes"]
    sp10_id = next(n["id"] for n in sp10_nodes if n["code"] == "SP-10")
    mc_slot["node_id"] = sp10_id
    mc_slot["code"] = "SP-10"
    mc_slot["locked"] = True

    draft_resp = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "blueprint": "gaokao_physics_std",
            "plan_seed": 7,
            "planned_slots": slots,
        },
    )
    assert draft_resp.status_code == 200, draft_resp.text
    draft = draft_resp.json()
    did = draft["id"]
    idx = mc_slot["index"]
    item_a = draft["items"][idx]
    assert item_a["code"] == "SP-10" and item_a["question_kind"] == "multi_choice" and item_a["points"] == 6
    fam_a = family_id_of(item_a)

    # Walk all distinct unseen SP-10 multi_choice templates (now 3-deep: A -> B -> C) without ever cycling back!
    seen_fams = {fam_a}
    cur_rev = draft["revision"]
    swaps = 0
    while True:
        prev_resp = client.post(
            API + f"/paper-drafts/{did}/items/{idx}/candidates",
            headers=t_hdr,
            json={"mode": "same_node", "allow_seen": False},
        ).json()
        if prev_resp["exhausted"]:
            p_exhausted = prev_resp
            break
        assert len(prev_resp["candidates"]) >= 1
        cand = prev_resp["candidates"][0]
        assert cand["family_id"] not in seen_fams, "allow_seen=False must NEVER silently cycle back to a seen template!"
        assert cand["item"]["question_kind"] == "multi_choice" and cand["item"]["points"] == 6
        seen_fams.add(cand["family_id"])
        applied = client.post(
            API + f"/paper-drafts/{did}/items/{idx}/apply-candidate",
            headers=t_hdr,
            json={"candidate_id": cand["candidate_id"], "expected_revision": cur_rev},
        )
        assert applied.status_code == 200, applied.text
        cur_rev = applied.json()["revision"]
        swaps += 1
        assert swaps <= 5

    assert swaps >= 2, f"Expected 3-deep SP-10 multi_choice (>=2 distinct swaps), got {swaps}"
    assert p_exhausted["exhausted"] is True
    assert p_exhausted["seen_available_count"] >= 2
    assert p_exhausted["reason_code"] == "only_seen_remaining"
    assert client.get(API + f"/paper-drafts/{did}", headers=t_hdr).json()["revision"] == cur_rev

    # Explicit allow_seen=True surfaces A with reused_seen=True!
    p3 = client.post(
        API + f"/paper-drafts/{did}/items/{idx}/candidates",
        headers=t_hdr,
        json={"mode": "same_node", "allow_seen": True},
    ).json()
    assert not p3["exhausted"]
    assert any(c["family_id"] == fam_a and c["reused_seen"] is True for c in p3["candidates"])


def test_m2_pilot4_jp29_exp_figure_grading_and_bidirectional_replace(client):
    # 1) Verify all 4 parameter sets, SVG accuracy (no senior E,r / no answer leakage), and per-blank grading
    stems = set()
    for seed in range(30):
        raw = _jp29_exp_2(random.Random(seed))
        stems.add(raw["stem"])
        assert raw["question_kind"] == "experiment"
        subs = raw["sub_questions"]
        assert len(subs) == 3 and sum(s["points"] for s in subs) == 8
        fig = build_question_figure("JP-29", raw["stem"], figure_spec=raw["figure_spec"])
        assert fig is not None
        svg, caption = fig
        assert "电源 U=" in svg and "小灯泡 L" in svg
        assert "电动势" not in svg and "电源（E" not in svg
        assert "温度" not in svg and "变小" not in svg
        assert "伏安法" in caption

        # Grade all-right, synonym, partial-right, all-wrong
        graded = dict(raw, points=8, kind="multi_blank")
        ans0 = subs[0]["answer"]
        r_full = evaluate_score(graded, f"{ans0} || 变小 || 温度", max_points=8, subject="physics")
        assert r_full["score"] == 8.0 and r_full["correct"] is True
        r_syn = evaluate_score(graded, f"{ans0} || 减小 || 温度", max_points=8, subject="physics")
        assert r_syn["score"] == 8.0 and r_syn["correct"] is True
        r_part = evaluate_score(graded, f"{ans0} || 变小 || 电压", max_points=8, subject="physics")
        assert r_part["score"] == 5.0 and r_part["correct"] is False
        r_zero = evaluate_score(graded, "999 || 变大 || 电压", max_points=8, subject="physics")
        assert r_zero["score"] == 0.0 and r_zero["correct"] is False
    assert len(stems) == 4

    # 2) Bidirectional replacement on JP-29 experiment via live API
    t_hdr, _, _, _ = _setup_actor(client, "jp29lab", stage="junior")
    jp_nodes = client.get(API + "/knowledge-graph?stage=junior&subject=physics", headers=t_hdr).json()["nodes"]
    jp29 = next(n for n in jp_nodes if n["code"] == "JP-29")
    plan = client.post(
        API + "/papers/plan",
        headers=t_hdr,
        json={
            "stage": "junior",
            "subject": "physics",
            "blueprint": "zhongkao_physics_std",
            "plan_seed": 3,
        },
    ).json()
    slots = plan["slots"]
    lab_slot = (
        next((s for s in slots if s.get("question_kind") == "experiment" and s.get("code") == "JP-29"), None)
        or next(s for s in slots if s.get("question_kind") == "experiment")
    )
    lab_slot["node_id"] = jp29["id"]
    lab_slot["code"] = "JP-29"
    lab_slot["locked"] = True

    draft = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "junior",
            "subject": "physics",
            "blueprint": "zhongkao_physics_std",
            "plan_seed": 3,
            "planned_slots": slots,
        },
    ).json()
    did = draft["id"]
    idx = lab_slot["index"]
    it_a = draft["items"][idx]
    assert it_a["code"] == "JP-29" and it_a["question_kind"] == "experiment"
    pts = it_a["points"]
    assert sum(s["points"] for s in it_a["sub_questions"]) == pts

    prev = client.post(
        API + f"/paper-drafts/{did}/items/{idx}/candidates",
        headers=t_hdr,
        json={"mode": "same_node"},
    ).json()
    assert not prev["exhausted"]
    cand = prev["candidates"][0]
    assert cand["family_id"] != family_id_of(it_a)
    assert cand["item"]["question_kind"] == "experiment"
    assert sum(s["points"] for s in cand["item"]["sub_questions"]) == pts


def test_m2_pilot4_jc23_and_jb12_3part_essays_rubric_and_replace(client):
    # 1) Verify both new 3-part essay templates across all parameter sets & blueprint point scaling
    for fn, expected_variants in [(_jc23_essay_2, 3), (_jb12_essay_2, 4)]:
        stems = set()
        for seed in range(30):
            raw = fn(random.Random(seed))
            stems.add(raw["stem"])
            assert raw["question_kind"] == "essay_multi_part"
            subs = raw["sub_questions"]
            assert len(subs) == 3
            assert sum(s["points"] for s in subs) == 12
            for s in subs:
                assert s["answer"].strip()
                assert sum(r["points"] for r in s["rubric"]) == s["points"]
            # Scaling to other blueprint scores (10 pt, 14 pt) keeps exact sub-question & rubric sums
            for target_pts in (10, 12, 14):
                scaled = _scale_sub_questions(subs, target_pts)
                assert sum(s["points"] for s in scaled) == target_pts
                for s in scaled:
                    assert sum(r["points"] for r in s["rubric"]) == s["points"]
        assert len(stems) == expected_variants

    # 2) Bidirectional same-node replacement on JC-23 & JB-12 3-part essays
    t_hdr, _, _, _ = _setup_actor(client, "jcjb3p", stage="junior")
    for subject, bp_id, code in [
        ("chemistry", "zhongkao_chemistry_std", "JC-23"),
        ("biology", "zhongkao_biology_std", "JB-12"),
    ]:
        nodes = client.get(API + f"/knowledge-graph?stage=junior&subject={subject}", headers=t_hdr).json()["nodes"]
        target = next(n for n in nodes if n["code"] == code)
        plan = client.post(
            API + "/papers/plan",
            headers=t_hdr,
            json={"stage": "junior", "subject": subject, "blueprint": bp_id, "plan_seed": 2},
        ).json()
        slots = plan["slots"]
        es_slot = (
            next((s for s in slots if s.get("question_kind") == "essay_multi_part" and s.get("code") == code), None)
            or next(s for s in slots if s.get("question_kind") == "essay_multi_part")
        )
        es_slot["node_id"] = target["id"]
        es_slot["code"] = code
        es_slot["locked"] = True

        draft = client.post(
            API + "/paper-drafts",
            headers=t_hdr,
            json={
                "stage": "junior",
                "subject": subject,
                "blueprint": bp_id,
                "plan_seed": 2,
                "planned_slots": slots,
            },
        )
        assert draft.status_code == 200, draft.text
        d_json = draft.json()
        did = d_json["id"]
        idx = es_slot["index"]
        it_a = d_json["items"][idx]
        assert it_a["code"] == code and len(it_a.get("sub_questions") or []) == 3
        fam_a = family_id_of(it_a)

        p1 = client.post(
            API + f"/paper-drafts/{did}/items/{idx}/candidates",
            headers=t_hdr,
            json={"mode": "same_node"},
        ).json()
        assert not p1["exhausted"], f"{code} should have a second independent 3-part essay"
        cand_b = p1["candidates"][0]
        assert cand_b["family_id"] != fam_a
        assert len(cand_b["item"].get("sub_questions") or []) == 3
        assert sum(s["points"] for s in cand_b["item"]["sub_questions"]) == it_a["points"]

        # Apply B, then verify allow_seen=True can bring back A (bidirectional)
        ap = client.post(
            API + f"/paper-drafts/{did}/items/{idx}/apply-candidate",
            headers=t_hdr,
            json={"candidate_id": cand_b["candidate_id"], "expected_revision": d_json["revision"]},
        )
        assert ap.status_code == 200, ap.text
        p2 = client.post(
            API + f"/paper-drafts/{did}/items/{idx}/candidates",
            headers=t_hdr,
            json={"mode": "same_node", "allow_seen": True},
        ).json()
        assert any(c["family_id"] == fam_a for c in p2["candidates"])


def test_b2_honest_actual_tier_never_rewrites_cross_tier_as_hard(client):
    t_hdr, _, _, _ = _setup_actor(client, "tier_honest", stage="junior")
    draft = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "junior",
            "subject": "biology",
            "paper_format": "all_blank",
            "count": 3,
            "target": 45,
            "book_from": 1,
            "book": 4,
        },
    )
    assert draft.status_code == 200, draft.text
    d = draft.json()
    did = d["id"]
    # Pick the hardest slot (tier == "hard")
    hard_idx = next(i for i, it in enumerate(d["items"]) if it.get("tier") == "hard")

    strict_prev = client.post(
        API + f"/paper-drafts/{did}/items/{hard_idx}/candidates",
        headers=t_hdr,
        json={"mode": "same_node", "tier": "hard", "allow_cross_tier": False},
    )
    assert strict_prev.status_code == 200, strict_prev.text
    sp = strict_prev.json()
    for c in sp["candidates"]:
        assert c["actual_tier"] == "hard"
        assert c["item"]["tier"] == "hard"
        assert c["tier_matched"] is True

    relaxed_prev = client.post(
        API + f"/paper-drafts/{did}/items/{hard_idx}/candidates",
        headers=t_hdr,
        json={"mode": "same_node", "tier": "hard", "allow_cross_tier": True},
    )
    assert relaxed_prev.status_code == 200, relaxed_prev.text
    rp = relaxed_prev.json()
    assert len(rp["candidates"]) >= 1
    for c in rp["candidates"]:
        assert c["actual_tier"] == c["item"]["tier"]
        assert c["tier_matched"] == (c["actual_tier"] == "hard")
    # At least one cross-tier candidate should honestly report medium or basic rather than fake "hard"
    if sp["cross_tier_available_count"] > 0:
        assert any(c["actual_tier"] in ("medium", "basic") and not c["tier_matched"] for c in rp["candidates"])
