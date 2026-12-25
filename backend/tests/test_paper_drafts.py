from io import BytesIO
from zipfile import ZipFile

from app.core.database import get_db
from app.main import app
from app.models.entities import TenantMembership
from app.models.learning import Assignment

API = "/api/v1"
DRAFTS = API + "/paper-drafts"
SCOPE = {"subject": "physics", "stage": "senior"}
PAYLOAD = dict(**SCOPE, paper_format="all_choice", count=4, total=20)


def register(client, tag):
    res = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"{tag}@draft.test",
            "full_name": "测试老师",
            "password": "sample-password",
            "portal": "teacher",
            "tenant_type": "tutor",
        },
    ).json()
    return {
        "Authorization": "Bearer " + res["access_token"],
        "X-Portal": "teacher",
        "X-Tenant-Id": str(res["user"]["tenants"][0]["id"]),
    }, res["user"]["id"]


def test_zero_roster_generate_edit_print_without_dispatch(client):
    h, _ = register(client, "start")
    res = client.post(DRAFTS, headers=h, json=PAYLOAD)
    assert res.status_code == 200, res.text
    paper = res.json()
    assert paper["mode"] == "draft" and paper["student_id"] is None
    assert len(paper["items"]) == 4 and paper["total"] == 20
    path = DRAFTS + "/" + str(paper["id"])
    updated = client.put(path + "/items", headers=h, json={"points": {"0": 7}})
    assert updated.json()["total"] == 22
    assert client.get(DRAFTS, params=SCOPE, headers=h).json()[0]["total"] == 22
    for kind in ["student", "key", "sheet"]:
        assert client.get(path + "/pdf/" + kind, headers=h).content.startswith(b"%PDF")
    for kind in ["word", "answers"]:
        with ZipFile(
            BytesIO(client.get(path + "/pdf/" + kind, headers=h).content)
        ) as doc:
            assert b"________" in doc.read("word/document.xml")
    assert client.get(path + "/spec.xlsx", headers=h).content.startswith(b"PK")
    with ZipFile(BytesIO(client.get(path + "/pdf/zip", headers=h).content)) as z:
        assert len(z.namelist()) == 2
    for url in [
        "/students",
        "/papers?subject=physics",
        "/assignments/progress?subject=physics",
    ]:
        assert client.get(API + url, headers=h).json() == []
    assert (
        client.post(DRAFTS, headers=h, json=dict(PAYLOAD, student_id=1)).status_code
        == 422
    )
    assert client.post(API + "/papers", headers=h, json=PAYLOAD).status_code == 422


def test_drafts_recheck_teacher_owner_space_and_subject(client):
    h, _ = register(client, "private")
    other, uid = register(client, "other")
    pid = client.post(DRAFTS, headers=h, json=PAYLOAD).json()["id"]
    path = DRAFTS + "/" + str(pid)
    for headers, status in [
        (other, 404),
        ({**h, "X-Portal": "parent"}, 403),
        ({**h, "X-Portal": "student"}, 403),
        ({**other, "X-Tenant-Id": h["X-Tenant-Id"]}, 403),
    ]:
        assert client.get(path + "/pdf/key", headers=headers).status_code == status
        assert (
            client.put(
                path + "/items", headers=headers, json={"remove": [0]}
            ).status_code
            == status
        )
    db = next(app.dependency_overrides[get_db]())
    tid = int(h["X-Tenant-Id"])
    db.add(TenantMembership(tenant_id=tid, user_id=uid, role="teacher"))
    assignment = Assignment(
        tenant_id=tid, teacher_id=uid, scope="classroom", target_id=1, subject="physics"
    )
    db.add(assignment)
    db.commit()
    colleague = {**other, "X-Tenant-Id": str(tid)}
    assert client.get(path + "/spec.xlsx", headers=colleague).status_code == 404
    assert (
        client.post(
            DRAFTS, headers=colleague, json=dict(PAYLOAD, subject="math")
        ).status_code
        == 403
    )
    own_id = client.post(DRAFTS, headers=colleague, json=PAYLOAD).json()["id"]
    db.delete(assignment)
    db.commit()
    db.close()
    assert client.get(DRAFTS, params=SCOPE, headers=colleague).status_code == 403
    assert (
        client.get(f"{DRAFTS}/{own_id}/pdf/key", headers=colleague).status_code == 403
    )


def test_a1_physics_innovation_plan_draft_dispatch_legacy_and_renamed_section(client):
    from app.services.grading import evaluate_score

    h, _ = register(client, "a1phys")
    cid = client.get(API + "/classrooms", headers=h).json()[0]["id"]
    student = client.post(
        API + "/students",
        headers=h,
        json={"name": "物理测试生", "classroom_id": cid, "stage": "senior", "grade_label": "高三"},
    ).json()

    # 1) Plan response emits normalized 3-way slot_kind + explicit question_kind/min_parts/slot_id
    base_req = {
        "stage": "senior",
        "subject": "physics",
        "blueprint": "gaokao_physics_innovation",
        "book_from": 1,
        "book": 6,
        "include_innovation": True,
        "innovation_ratio": 0.2,
    }
    plan_res = client.post(API + "/papers/plan", headers=h, json=base_req)
    assert plan_res.status_code == 200, plan_res.text
    plan_data = plan_res.json()
    slots = plan_data["slots"]
    assert len(slots) == 6 and plan_data["total"] == 60
    assert [s["slot_kind"] for s in slots] == ["choice", "blank", "blank", "essay", "essay", "essay"]
    assert [s["question_kind"] for s in slots] == [
        "single_choice", "experiment", "experiment", "essay_multi_part", "essay_multi_part", "essay_multi_part"
    ]
    assert [s["points"] for s in slots] == [6, 9, 9, 12, 12, 12]
    assert all(s["is_innovation"] and s["slot_id"] for s in slots)

    def _verify_physics_innovation_paper(paper_obj: dict, expected_slots: list[dict]):
        items = paper_obj["items"]
        assert len(items) == 6 and paper_obj["total"] == 60
        assert [it["points"] for it in items] == [s["points"] for s in expected_slots]
        assert [it["node"] for it in items] == [s["node_id"] for s in expected_slots]
        assert all(it.get("is_innovation") for it in items)
        for idx_i, (it, sl) in enumerate(zip(items, expected_slots)):
            if sl["question_kind"] == "single_choice":
                assert len(it["choices"]) == 4 and it["key"] in "ABCD"
            elif sl["question_kind"] == "experiment":
                assert it["question_kind"] == "experiment" and it["kind"] == "multi_blank"
                subs = it["sub_questions"]
                assert len(subs) >= 2 and sum(s["points"] for s in subs) == it["points"]
                right_ans = " || ".join(str(s["answer"]).split("|")[0] for s in subs)
                ok_res = evaluate_score(it, right_ans, max_points=it["points"], subject="physics")
                assert ok_res["correct"] and ok_res["score"] == float(it["points"]), f"slot {idx_i}: {ok_res}"
                bad_res = evaluate_score(it, " || ".join(["999999"] * len(subs)), max_points=it["points"], subject="physics")
                assert not bad_res["correct"] and bad_res["score"] == 0.0
            else:
                assert len(it.get("sub_questions") or []) >= 2

    # 2) New-client draft & student dispatch roundtrip
    new_payload = {
        **base_req,
        "planned_slots": [
            {
                "slot_id": s["slot_id"],
                "node_id": s["node_id"],
                "slot_kind": s["slot_kind"],
                "question_kind": s["question_kind"],
                "min_parts": s["min_parts"],
                "tier": s["tier"],
                "band": s["band"],
                "points": s["points"],
                "section": s["section"],
                "section_note": s["section_note"],
                "is_innovation": s["is_innovation"],
                "locked": True,
                "locked_fields": ["node", "question_kind", "points"],
            }
            for s in slots
        ],
    }
    draft_res = client.post(DRAFTS, headers=h, json=new_payload)
    assert draft_res.status_code == 200, draft_res.text
    _verify_physics_innovation_paper(draft_res.json(), slots)

    dispatch_payload = {k: v for k, v in new_payload.items() if k != "stage"}
    dispatch_payload.update(student_id=student["id"], mode="single")
    disp_res = client.post(API + "/papers", headers=h, json=dispatch_payload)
    assert disp_res.status_code == 200, disp_res.text
    _verify_physics_innovation_paper(disp_res.json()[0], slots)

    # 3) Legacy client sending raw slot_kind="experiment" & omitting question_kind/min_parts/slot_id
    legacy_slots = [
        {
            "node_id": s["node_id"],
            "slot_kind": "experiment" if s["question_kind"] == "experiment" else s["slot_kind"],
            "tier": s["tier"],
            "band": s["band"],
            "points": s["points"],
            "section": s["section"],
            "section_note": s["section_note"],
            "is_innovation": s["is_innovation"],
        }
        for s in slots
    ]
    legacy_draft = client.post(DRAFTS, headers=h, json={**base_req, "planned_slots": legacy_slots})
    assert legacy_draft.status_code == 200, legacy_draft.text
    _verify_physics_innovation_paper(legacy_draft.json(), slots)

    legacy_disp = client.post(
        API + "/papers",
        headers=h,
        json={**{k: v for k, v in base_req.items() if k != "stage"}, "student_id": student["id"], "mode": "single", "planned_slots": legacy_slots},
    )
    assert legacy_disp.status_code == 200, legacy_disp.text
    _verify_physics_innovation_paper(legacy_disp.json()[0], slots)

    # 4) Renamed section title (no "实验" word!) + swapped slot order still preserves experiment & grading contract
    renamed_swapped = [dict(new_payload["planned_slots"][i]) for i in [1, 2, 0, 3, 4, 5]]
    for s in renamed_swapped:
        if s["question_kind"] == "experiment":
            s["section"] = "一、随堂探究题"
    swapped_res = client.post(DRAFTS, headers=h, json={**base_req, "planned_slots": renamed_swapped})
    assert swapped_res.status_code == 200, swapped_res.text
    _verify_physics_innovation_paper(swapped_res.json(), [slots[i] for i in [1, 2, 0, 3, 4, 5]])

    # 5) Contradictory enums & unknown locked_fields are cleanly rejected with 422
    bad_combo = [dict(x) for x in new_payload["planned_slots"]]
    bad_combo[0]["slot_kind"] = "choice"
    bad_combo[0]["question_kind"] = "experiment"
    assert client.post(DRAFTS, headers=h, json={**base_req, "planned_slots": bad_combo}).status_code == 422

    bad_lock = [dict(x) for x in new_payload["planned_slots"]]
    bad_lock[0]["locked_fields"] = ["invalid_field"]
    assert client.post(DRAFTS, headers=h, json={**base_req, "planned_slots": bad_lock}).status_code == 422

    # 6) Standard physics blueprint plan -> draft stays intact (15 items, 100 pts)
    std_req = {"stage": "senior", "subject": "physics", "blueprint": "gaokao_physics_std", "book_from": 1, "book": 6}
    std_plan = client.post(API + "/papers/plan", headers=h, json=std_req)
    assert std_plan.status_code == 200, std_plan.text
    std_draft = client.post(DRAFTS, headers=h, json={**std_req, "planned_slots": std_plan.json()["slots"]})
    assert std_draft.status_code == 200, std_draft.text
    assert len(std_draft.json()["items"]) == 15 and std_draft.json()["total"] == 100
