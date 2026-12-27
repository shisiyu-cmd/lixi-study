"""Regression tests for pedagogical exam progression, pre-generation knowledge-point locking,
fixed scope progression, strictly same-node non-duplicate replacement, and RBAC."""

from __future__ import annotations

import json
import os
import re
from types import SimpleNamespace
from uuid import uuid4

from app.services.variants import _stem_key, same_numeric_template, stem_family

API = "/api/v1"


def _setup_school(client, tag: str, *, stage: str = "senior"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": f"王老师{tag}",
            "portal": "teacher",
            "tenant_name": f"测试校{uid}",
            "tenant_type": "school",
        },
    ).json()
    t_hdr = {"Authorization": "Bearer " + reg["access_token"]}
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
    return t_hdr, s_hdr, {"id": cid}, stu


def _assert_section_progression(items: list[dict], *, target: int | None = None, expect_ramp: bool = True):
    """Assert within every contiguous section: book is non-decreasing (low -> high grade),
    and across the whole paper: p and difficulty_p are monotonically non-increasing (easy -> hard)."""
    assert items, "paper must contain items"
    ps = [int(it["p"]) for it in items]
    dps = [float(it["difficulty_p"]) for it in items]
    assert ps == sorted(ps, reverse=True), f"p must ramp easy->hard (non-increasing): {ps}"
    assert dps == sorted(dps, reverse=True), f"difficulty_p must ramp easy->hard: {dps}"
    if expect_ramp and len(items) >= 5:
        assert ps[0] > ps[-1], f"expected real difficulty ramp, not flat collapse: {ps}"
    if target is not None:
        mean_p = sum(ps) / len(ps)
        assert abs(mean_p - target) <= 2.0, f"mean p={mean_p} drifted > 2 from target={target}"

    # Check grade/book non-decreasing within every contiguous section
    i = 0
    while i < len(items):
        sec = items[i].get("section") or ""
        j = i + 1
        while j < len(items) and (items[j].get("section") or "") == sec:
            j += 1
        books = [int(it["book"]) for it in items[i:j]]
        # Mixed chemistry section reserves slot 0 (SC) or slot 2 (JC) for theory calculation,
        # so only check pure sections here
        if not ("原理" in sec and "实验" in sec) and not ("定量计算" in sec and "实验" in sec):
            assert books == sorted(books), f"section {sec!r} books not low->high grade: {books}"
        i = j


def test_full_scope_and_blueprint_grade_and_difficulty_progression(client):
    t_hdr, _, _, stu = _setup_school(client, "prog", stage="senior")

    # 1) Single-format papers at exact band targets (65, 80, 45) must NOT collapse flat
    for fmt in ("all_choice", "all_blank", "all_essay"):
        for target in (80, 65, 45):
            resp = client.post(
                API + "/paper-drafts",
                headers=t_hdr,
                json={
                    "stage": "senior",
                    "subject": "physics",
                    "paper_format": fmt,
                    "count": 8,
                    "target": target,
                    "book_from": 1,
                    "book": 6,
                },
            )
            assert resp.status_code == 200, resp.text
            items = resp.json()["items"]
            assert len(items) == 8
            _assert_section_progression(items, target=target, expect_ramp=True)
            # Global book progression on single-format papers
            books = [it["book"] for it in items]
            assert books == sorted(books), f"{fmt}/{target} books not globally low->high: {books}"

    # 2) Custom mixed paper progresses low->high grade and easy->hard globally and per section
    resp = client.post(
        API + "/papers",
        headers=t_hdr,
        json={
            "subject": "math",
            "mode": "single",
            "student_id": stu["id"],
            "paper_format": "custom_mix",
            "choice_count": 4,
            "blank_count": 2,
            "essay_count": 2,
            "target": 65,
            "book_from": 1,
            "book": 5,
        },
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()[0]["items"]
    assert len(items) == 8
    _assert_section_progression(items, target=65, expect_ramp=True)
    assert [it["book"] for it in items] == sorted(it["book"] for it in items)

    # 3) Official Gaokao math 19-question blueprint progresses low->high within every section & smooth difficulty ramp
    resp = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "math",
            "blueprint": "gaokao_math_19",
            "book_from": 1,
            "book": 5,
        },
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == 19
    _assert_section_progression(items, target=60, expect_ramp=True)


def test_fixed_scope_book_range_and_node_ids_progress_low_to_high(client):
    t_hdr, _, _, _ = _setup_school(client, "scope", stage="senior")
    cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=t_hdr).json()
    by_book: dict[int, list[dict]] = {}
    for kp in cat:
        by_book.setdefault(kp["book"], []).append(kp)

    # Pick 4 distinct books in REVERSE high-to-low order: Book 5, Book 3, Book 2, Book 1
    picked = [by_book[5][0], by_book[3][0], by_book[2][0], by_book[1][0]]
    scrambled_ids = [kp["id"] for kp in picked]
    expected_ids_set = set(scrambled_ids)

    # 1) Plan endpoint must strictly sort low-grade -> high-grade and ramp easy -> hard
    plan_res = client.post(
        API + "/papers/plan",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 6,
            "target": 65,
            "book_from": 1,
            "book": 6,
            "node_ids": scrambled_ids,
        },
    )
    assert plan_res.status_code == 200, plan_res.text
    plan_slots = plan_res.json()["slots"]
    assert len(plan_slots) == 6
    assert all(sl["node_id"] in expected_ids_set for sl in plan_slots)
    assert [sl["book"] for sl in plan_slots] == sorted(sl["book"] for sl in plan_slots)
    assert [sl["band"] for sl in plan_slots] == sorted((sl["band"] for sl in plan_slots), reverse=True)
    assert plan_slots[0]["band"] > plan_slots[-1]["band"]
    assert all(sl["book_title"] for sl in plan_slots)

    # 2) Draft generation with the same scrambled node_ids respects scope + order + ramp
    draft_res = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 6,
            "target": 65,
            "book_from": 1,
            "book": 6,
            "node_ids": scrambled_ids,
        },
    )
    assert draft_res.status_code == 200, draft_res.text
    items = draft_res.json()["items"]
    assert all(it["node"] in expected_ids_set for it in items)
    assert [it["book"] for it in items] == sorted(it["book"] for it in items)
    _assert_section_progression(items, target=65, expect_ramp=True)

    # 3) Textbook range book_from=2..book=4 keeps every item strictly inside [2, 4]
    range_res = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_blank",
            "count": 6,
            "target": 65,
            "book_from": 2,
            "book": 4,
        },
    )
    assert range_res.status_code == 200, range_res.text
    r_items = range_res.json()["items"]
    assert all(2 <= it["book"] <= 4 for it in r_items)
    assert [it["book"] for it in r_items] == sorted(it["book"] for it in r_items)

    # 4) Validation errors: book_from > book, out-of-range node_ids, wrong-subject node_ids
    assert (
        client.post(
            API + "/papers/plan",
            headers=t_hdr,
            json={"stage": "senior", "subject": "physics", "count": 4, "book_from": 4, "book": 2},
        ).status_code
        == 422
    )
    assert (
        client.post(
            API + "/papers/plan",
            headers=t_hdr,
            json={
                "stage": "senior",
                "subject": "physics",
                "count": 4,
                "book_from": 1,
                "book": 2,
                "node_ids": [by_book[5][0]["id"]],
            },
        ).status_code
        == 422
    )
    math_cat = client.get(API + "/catalog?stage=senior&subject=math&book=6", headers=t_hdr).json()
    assert (
        client.post(
            API + "/papers/plan",
            headers=t_hdr,
            json={
                "stage": "senior",
                "subject": "physics",
                "count": 4,
                "node_ids": [math_cat[0]["id"]],
            },
        ).status_code
        == 422
    )


def test_pre_generation_locked_plan_controls_draft_and_assigned_paper(client):
    t_hdr, _, _, stu = _setup_school(client, "lock", stage="senior")
    cat = client.get(API + "/catalog?stage=senior&subject=math&book=5", headers=t_hdr).json()

    plan_res = client.post(
        API + "/papers/plan",
        headers=t_hdr,
        json={
            "student_id": stu["id"],
            "mode": "single",
            "subject": "math",
            "paper_format": "custom_mix",
            "choice_count": 3,
            "blank_count": 1,
            "essay_count": 1,
            "target": 65,
            "book_from": 1,
            "book": 5,
            "include_innovation": True,
            "innovation_ratio": 0.2,
        },
    )
    assert plan_res.status_code == 200, plan_res.text
    slots = plan_res.json()["slots"]
    assert len(slots) == 5

    # Teacher manually locks slot 0 to a specific different Book-1 node and tweaks slot 1 points
    alt_node = next(k for k in cat if k["book"] == 1 and k["id"] != slots[0]["node_id"])
    slots[0]["node_id"] = alt_node["id"]
    slots[1]["points"] = 7

    planned_payload = [
        {
            "node_id": s["node_id"],
            "slot_kind": s["slot_kind"],
            "tier": s["tier"],
            "band": s["band"],
            "points": s["points"],
            "section": s["section"] or None,
            "section_note": s["section_note"] or None,
            "is_innovation": s["is_innovation"],
        }
        for s in slots
    ]

    # Draft honors every locked node, points, and innovation slot
    draft = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "math",
            "paper_format": "custom_mix",
            "choice_count": 3,
            "blank_count": 1,
            "essay_count": 1,
            "target": 65,
            "book_from": 1,
            "book": 5,
            "include_innovation": True,
            "innovation_ratio": 0.2,
            "planned_slots": planned_payload,
        },
    )
    assert draft.status_code == 200, draft.text
    d_items = draft.json()["items"]
    assert [it["node"] for it in d_items] == [s["node_id"] for s in slots]
    assert [it["points"] for it in d_items] == [s["points"] for s in slots]
    assert draft.json()["total"] == sum(s["points"] for s in slots)
    for it, sl in zip(d_items, slots):
        if sl["is_innovation"] and sl["has_innovation_template"]:
            assert it.get("is_innovation") is True
            assert it["node"] == sl["node_id"]

    # Assigned paper honors every locked node too
    assigned = client.post(
        API + "/papers",
        headers=t_hdr,
        json={
            "student_id": stu["id"],
            "mode": "single",
            "subject": "math",
            "paper_format": "custom_mix",
            "choice_count": 3,
            "blank_count": 1,
            "essay_count": 1,
            "target": 65,
            "book_from": 1,
            "book": 5,
            "include_innovation": True,
            "innovation_ratio": 0.2,
            "planned_slots": planned_payload,
        },
    )
    assert assigned.status_code == 200, assigned.text
    a_items = assigned.json()[0]["items"]
    assert [it["node"] for it in a_items] == [s["node_id"] for s in slots]
    assert [it["points"] for it in a_items] == [s["points"] for s in slots]

    # Reject planned_slots containing a wrong-subject node
    phy_cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=t_hdr).json()
    bad_slots = [dict(planned_payload[0], node_id=phy_cat[0]["id"])]
    assert (
        client.post(
            API + "/paper-drafts",
            headers=t_hdr,
            json={"stage": "senior", "subject": "math", "count": 1, "planned_slots": bad_slots},
        ).status_code
        == 422
    )


def test_same_node_replace_stays_on_exact_node_and_avoids_all_paper_stems(client):
    t_hdr, _, _, _ = _setup_school(client, "rep", stage="senior")
    cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=t_hdr).json()
    target_kp = next(k for k in cat if k["code"] == "SP-04")

    # 1) Create a 4-question paper ALL on the same single node (SP-04) so paper_stems has 4 stems on SP-04
    draft = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 4,
            "target": 65,
            "node_id": target_kp["id"],
        },
    )
    assert draft.status_code == 200, draft.text
    paper = draft.json()
    pid = paper["id"]
    assert len(paper["items"]) == 4
    assert len({_stem_key(it["stem"]) for it in paper["items"]}) == 4

    # Replace slot 0 five consecutive times — must ALWAYS stay on SP-04, change stem, and NEVER collide with slots 1..3
    for step in range(5):
        before = paper["items"][0]
        other_keys = {_stem_key(it["stem"]) for idx, it in enumerate(paper["items"]) if idx != 0}
        res = client.post(
            API + f"/paper-drafts/{pid}/items/0/replace",
            headers=t_hdr,
            json={"mode": "same_node"},
        )
        assert res.status_code == 200, f"step {step} failed: {res.text}"
        paper = res.json()
        after = paper["items"][0]
        assert after["node"] == before["node"] == target_kp["id"]
        assert after["code"] == "SP-04"
        assert after["points"] == before["points"]
        assert after.get("section") == before.get("section")
        assert _stem_key(after["stem"]) != _stem_key(before["stem"])
        assert _stem_key(after["stem"]) not in other_keys
        assert len(after["choices"]) == 4

    # 2) Junior science multi-part essay replacement stays on exact same node & changes stem across 3 clicks
    j_draft = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "junior",
            "subject": "physics",
            "blueprint": "zhongkao_physics_std",
            "book_from": 1,
            "book": 3,
        },
    )
    assert j_draft.status_code == 200, j_draft.text
    j_paper = j_draft.json()
    essay_idx = next(i for i, it in enumerate(j_paper["items"]) if it.get("question_kind") == "essay_multi_part")
    for step in range(3):
        before = j_paper["items"][essay_idx]
        other_keys = {_stem_key(it["stem"]) for idx, it in enumerate(j_paper["items"]) if idx != essay_idx}
        res = client.post(
            API + f"/paper-drafts/{j_paper['id']}/items/{essay_idx}/replace",
            headers=t_hdr,
            json={"mode": "same_node"},
        )
        assert res.status_code == 200, f"junior essay step {step} failed: {res.text}"
        j_paper = res.json()
        after = j_paper["items"][essay_idx]
        assert after["node"] == before["node"]
        assert after["code"] == before["code"]
        assert after["points"] == before["points"]
        assert after.get("sub_questions") and sum(s["points"] for s in after["sub_questions"]) == after["points"]
        assert _stem_key(after["stem"]) != _stem_key(before["stem"])
        assert _stem_key(after["stem"]) not in other_keys

    # 3) Senior biology multi-part capstone with teacher private-bank fallback & innovation fallback
    sb_cat = client.get(API + "/catalog?stage=senior&subject=biology&book=5", headers=t_hdr).json()
    sb03 = next(k for k in sb_cat if k["code"] == "SB-03")
    sb_draft = client.post(
        API + "/paper-drafts",
        headers=t_hdr,
        json={
            "stage": "senior",
            "subject": "biology",
            "paper_format": "all_essay",
            "count": 1,
            "target": 45,
            "node_id": sb03["id"],
        },
    )
    assert sb_draft.status_code == 200, sb_draft.text
    sb_paper = sb_draft.json()
    before_sb = sb_paper["items"][0]
    res_sb = client.post(
        API + f"/paper-drafts/{sb_paper['id']}/items/0/replace",
        headers=t_hdr,
        json={"mode": "same_node"},
    )
    assert res_sb.status_code == 200, res_sb.text
    after_sb = res_sb.json()["items"][0]
    assert after_sb["node"] == sb03["id"]
    assert after_sb["code"] == "SB-03"
    assert after_sb["points"] == before_sb["points"]
    assert _stem_key(after_sb["stem"]) != _stem_key(before_sb["stem"])


def test_plan_and_locked_slots_rbac_boundaries(client):
    t_hdr, s_hdr, _, stu = _setup_school(client, "rbac", stage="senior")
    cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=t_hdr).json()

    # Student cannot call /papers/plan
    r1 = client.post(
        API + "/papers/plan",
        headers=s_hdr,
        json={"student_id": stu["id"], "subject": "physics", "count": 3},
    )
    assert r1.status_code == 403

    # Student cannot bypass family limits with planned_slots
    r2 = client.post(
        API + "/papers",
        headers=s_hdr,
        json={
            "student_id": stu["id"],
            "mode": "single",
            "subject": "physics",
            "count": 2,
            "planned_slots": [{"node_id": cat[0]["id"], "points": 10}, {"node_id": cat[1]["id"], "points": 10}],
        },
    )
    assert r2.status_code == 403

    # Cross-tenant teacher must be denied on /papers/plan for another school's student
    member_uid = f"sub_{uuid4().hex[:6]}"
    t2 = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"{member_uid}@school.test",
            "password": "Password123!",
            "full_name": "李物理老师",
            "portal": "teacher",
            "tenant_name": f"另一校{member_uid}",
            "tenant_type": "school",
        },
    ).json()
    t2_hdr = {"Authorization": "Bearer " + t2["access_token"]}
    r3 = client.post(
        API + "/papers/plan",
        headers=t2_hdr,
        json={"student_id": stu["id"], "mode": "single", "subject": "physics", "count": 3},
    )
    assert r3.status_code in (403, 404)


def _movement_draft(client, tag):
    teacher, learner, _, _ = _setup_school(client, tag)
    cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=teacher).json()
    node = next(k for k in cat if k["code"] == "SP-01")
    res = client.post(API + "/paper-drafts", headers=teacher, json={
        "stage": "senior", "subject": "physics", "node_id": node["id"],
        "count": 1, "target": 80, "paper_format": "all_choice",
    })
    assert res.status_code == 200, res.text
    paper = res.json()
    assert "末速度" in paper["items"][0]["stem"], paper["items"][0]["stem"]
    return teacher, learner, paper, API + f"/paper-drafts/{paper['id']}"


def test_replace_and_renumber_are_distinct_local_operations(client, monkeypatch):
    teacher, learner, paper, path = _movement_draft(client, "movement")
    url = path + "/items/0/replace"
    original = paper["items"][0]
    monkeypatch.setattr("app.services.paper_assembly.generate_verified_ai_variant", lambda *a, **kw: 1 / 0)
    assert client.post(url, headers=learner, json={"mode": "renumber"}).status_code == 403
    res = client.post(url, headers=teacher, json={"mode": "renumber", "expected_revision": paper["revision"]})
    assert res.status_code == 200, res.text
    revised = res.json()
    item = revised["items"][0]
    assert same_numeric_template(original["stem"], item["stem"])
    v0, a = map(int, re.findall(r"\d+", item["stem"])[:2])
    assert item["choices"]["ABCD".index(item["key"])] == str(v0 + a * 3)
    assert str(v0 + a * 3) in item["solution"]
    assert len(set(item["choices"])) == 4
    assert item["figure_svg"] and str(v0) in item["figure_caption"]
    assert revised["revision"] == paper["revision"] + 1
    first_families = {stem_family(item["stem"])}
    for step in range(20):
        before = item
        res = client.post(url, headers=teacher, json={"mode": "same_node"})
        assert res.status_code == 200, res.text
        item = res.json()["items"][0]
        assert stem_family(before["stem"]) != stem_family(item["stem"])
        assert all(item.get(k) == original.get(k) for k in ("code", "node", "question_kind", "points", "section", "tier"))
        assert len(set(item["choices"])) == 4
        assert "_recent_families" not in item
        if step < 3:
            assert stem_family(item["stem"]) not in first_families
            first_families.add(stem_family(item["stem"]))
        if step == 0:
            assert "位移" in item["stem"]
            assert "梯形面积" not in item["figure_svg"]
            v0, v, t = map(int, re.findall(r"\d+", item["stem"])[:3])
            assert item["choices"]["ABCD".index(item["key"])] == str((v0 + v) * t // 2)
            assert item["figure_svg"] and "梯形" in item["solution"]
    last = res.json()
    monkeypatch.setattr("app.api.papers._pick_same_node_replacement", lambda *args: None)
    res = client.post(url, headers=teacher, json={"mode": "same_node"})
    assert res.status_code == 422 and "保留原题" in res.json()["detail"]
    assert client.get(path, headers=teacher).json() == last


def test_ai_edit_requires_actual_verified_new_question(client, monkeypatch):
    teacher, _, paper, path = _movement_draft(client, "ai_edit")
    url = path + "/items/0/replace"
    original = paper["items"][0]
    api_key = ""
    monkeypatch.setattr("app.services.ai_providers.resolve_provider_runtime",
                        lambda **kw: ("test", "http://127.0.0.1:1", api_key, "fake"))
    assert client.post(url, headers=teacher, json={"mode": "ai_variant"}).status_code == 422
    assert client.get(path, headers=teacher).json() == paper
    calls = []
    api_key = "fake"
    same = {"stem": re.sub(r"\d+", "3", original["stem"]), "verify_expr": "3+3*3", "answer": "12",
            "distractors": ["6", "9", "18"], "unit": "m/s", "solution": "末速度为 3+3×3=12 m/s。"}
    new = {"stem": "小车沿直线匀加速，速度在 4 s 内由 2 m/s 增至 14 m/s，求位移大小（单位 m）。",
           "verify_expr": "(2+14)*4/2", "answer": "32", "distractors": ["8", "16", "56"],
           "unit": "m", "solution": "平均速度为 8 m/s，乘以时间 4 s，位移为 32 m。"}

    def reply(**kwargs):
        calls.append(kwargs["messages"][0]["content"])
        data = same if len(calls) <= 4 else new
        message = SimpleNamespace(content=json.dumps(data, ensure_ascii=False))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=reply)))
    monkeypatch.setattr("app.services.ai_variant.OpenAI", lambda **kwargs: fake)
    assert client.post(url, headers=teacher, json={"mode": "ai_variant", "expected_revision": 0}).status_code == 409
    assert not calls
    res = client.post(url, headers=teacher, json={"mode": "ai_variant"})
    assert res.status_code == 422 and len(calls) == 3
    assert client.get(path, headers=teacher).json() == paper
    assert original["stem"] in calls[0] and "SP-01" in calls[0]
    res = client.post(url, headers=teacher, json={"mode": "ai_variant"})
    assert res.status_code == 200, res.text
    item = res.json()["items"][0]
    assert item["stem"] == new["stem"] and item["solution"] == new["solution"]
    assert item["provider"] == "ai-verified:fake" and item["sandbox_attempts"] == 2
    assert item["choices"]["ABCD".index(item["key"])] == "32"
    assert not item.get("figure_svg") and item["points"] == original["points"]
    assert client.post(url, headers=teacher, json={"mode": "renumber"}).status_code == 422
    assert client.get(path, headers=teacher).json() == res.json()


def test_basic_bank_renumber_handles_units_before_and_after_question_mark():
    from app.api.papers import _renumber
    from app.services.variants import BANK, generate

    assert stem_family("已知气体体积为 12 L，求压强（单位 10⁵ Pa）？") == stem_family(
        "已知气体体积为 35 L，求压强？（单位 10⁵ Pa）"
    )
    for index, code in enumerate(sorted(BANK), 1):
        node = SimpleNamespace(id=index, code=code, name=code, module=code)
        old = generate([(node, 80)], 80, True, slots=["choice"], explicit_points=[4])[0]
        if code == "SC-19":
            assert not old.get("figure_svg")
            old.update(figure_svg="<svg/>", figure_spec={"type": "chem_curve"})
        item = _renumber(node, "basic", old, {old["stem"]})
        assert same_numeric_template(old["stem"], item["stem"]), code
        assert item["code"] == code and item["points"] == 4
        assert len(set(item["choices"])) == 4 and item["key"] in "ABCD" and item["solution"]
        if code == "SC-19":
            assert not item.get("figure_svg")
