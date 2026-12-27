"""Teacher practice uses confirmed evidence and exact, student-specific scope."""
import pytest

from app.core.database import get_db
from app.main import app
from app.models.entities import ExamSubmission
from test_learning import API, register, school
from test_paper_progression_and_replace import _setup_school


def _attempt(client, teacher, st, student, subject, count=2):
    nodes = client.get(f"{API}/catalog?stage={st['stage']}&subject={subject}", headers=teacher).json()
    ids = [n["id"] for n in nodes[:count]]
    data = dict(student_id=st["id"], subject=subject, paper_format="all_choice", count=count, node_ids=ids)
    created = client.post(f"{API}/papers", json=data, headers=teacher)
    assert created.is_success, created.text
    paper = created.json()[0]
    sub = client.post(f"{API}/papers/{paper['id']}/submit", headers=student, json={"answers": ["X"] * count})
    assert sub.is_success, sub.text
    url = f"{API}/students/{st['id']}/practice-points?subject={subject}"
    return url, {**data, "count": 5, "weak_practice": True, "paper_format": "all_blank"}, sub.json(), nodes


@pytest.mark.parametrize("stage", ["junior", "senior"])
@pytest.mark.parametrize("subject", ["math", "physics", "chemistry", "biology"])
def test_confirmed_points_to_exclusive_assignment(client, stage, subject):
    teacher, student, _, st = _setup_school(client, "practice", stage=stage)
    url, data, _, nodes = _attempt(client, teacher, st, student, subject)
    points = client.get(url, headers=teacher).json()
    ids = set(data["node_ids"])
    assert {p["knowledge_node_id"] for p in points} == ids
    assert all(p["attempt_count"] == 1 and p["correct_count"] == p["mastery_score"] == 0 for p in points)
    plan = client.post(f"{API}/papers/plan", headers=teacher, json=data)
    assert plan.is_success, plan.text
    slots = plan.json()["slots"]
    assert len(slots) == 5 and {s["node_id"] for s in slots} == ids
    created = client.post(f"{API}/papers", headers=teacher, json={**data, "planned_slots": slots})
    assert created.is_success, created.text
    paper, = created.json()
    assert paper["student_id"] == st["id"]
    assert [i["node"] for i in paper["items"]] == [s["node_id"] for s in slots]
    assert len({i["stem"] for i in paper["items"]}) == 5
    assert all(i["solution"] and i["key"] is not None for i in paper["items"])
    view = client.get(f"{API}/papers/{paper['id']}", headers=student).json()
    assert all("key" not in i and "solution" not in i for i in view["items"])
    single = {**data, "node_ids": [nodes[0]["id"]], "count": 3}
    one = client.post(f"{API}/papers", headers=teacher, json=single)
    assert one.is_success, one.text
    assert [i["node"] for i in one.json()[0]["items"]] == single["node_ids"] * 3


def test_practice_permissions_subject_and_enrollment(client, school):
    teacher, st, student, parent = school
    url, data, _, _ = _attempt(client, teacher, st, student, "physics")
    assert client.get(url.replace("physics", "math"), headers=teacher).json() == []
    for headers in (student, parent, register(client, "other_teacher")):
        assert client.get(url, headers=headers).status_code == 403
        for route in ("/papers/plan", "/papers"):
            assert client.post(API + route, headers=headers, json=data).status_code == 403
    assert client.put(f"{API}/students/{st['id']}/enrollment", headers=teacher, json={"status": "paused"}).is_success
    assert client.get(url, headers=teacher).status_code == 403
    assert client.post(f"{API}/papers", headers=teacher, json=data).status_code == 403


def test_revalidate_subject_assignment_before_dispatch(client, school):
    owner, st, student, _ = school
    url, data, _, _ = _attempt(client, owner, st, student, "physics")
    teacher = register(client, "physics_teacher")
    teacher["X-Tenant-Id"] = str(st["tenant_id"])
    scope = dict(account="physics_teacher", scope="student", target_id=st["id"])
    assert client.put(f"{API}/assignments", headers=owner, json={**scope, "subjects": ["physics"]}).is_success
    assert len(client.get(url, headers=teacher).json()) == 2
    assert client.get(url.replace("physics", "math"), headers=teacher).status_code == 403
    plan = client.post(f"{API}/papers/plan", headers=teacher, json=data)
    assert plan.is_success
    assert client.put(f"{API}/assignments", headers=owner, json={**scope, "subjects": ["math"]}).is_success
    assert client.get(url, headers=teacher).status_code == 403
    saved = {**data, "planned_slots": plan.json()["slots"]}
    assert client.post(f"{API}/papers", headers=teacher, json=saved).status_code == 403


def test_reject_stale_plan_wrong_student_and_out_of_scope_items(client, school):
    teacher, st, student, _ = school
    url, data, sub, nodes = _attempt(client, teacher, st, student, "physics")
    other = client.post(f"{API}/students", headers=teacher, json={"name": "同学", "classroom_id": st["classroom_id"]}).json()
    assert client.get(url.replace(f"/{st['id']}/", f"/{other['id']}/"), headers=teacher).json() == []
    slots = client.post(f"{API}/papers/plan", headers=teacher, json=data).json()["slots"]
    bad = [{**s, "node_id": nodes[2]["id"]} for s in slots]
    for changes, status in [
        ({"count": 1}, 422),
        ({"node_ids": []}, 422),
        ({"student_id": other["id"]}, 409),
        ({"planned_slots": slots[:1]}, 422),
        ({"planned_slots": [slots[0]] * 5}, 422),
        ({"planned_slots": bad}, 422),
        ({"planned_slots": bad, "weak_practice": False}, 422),
        ({"subject": "chemistry"}, 422),
        ({"mode": "class", "classroom_id": st["classroom_id"]}, 422),
    ]:
        r = client.post(f"{API}/papers", headers=teacher, json={**data, **changes})
        assert r.status_code == status, r.text
    question_id = sub["questions"][0]["id"]
    assert client.post(f"{API}/questions/{question_id}/appeal", headers=student, json={"reason": "请核对评分"}).is_success
    assert client.get(url, headers=teacher).json() == []
    assert client.post(f"{API}/papers", headers=teacher, json={**data, "planned_slots": slots}).status_code == 409
    assert len(client.get(f"{API}/papers?subject=physics", headers=teacher).json()) == 1


@pytest.mark.parametrize("provider,status", [("demo-mode", "confirmed"), ("seed-demo", "confirmed"), ("local", "review_needed")])
def test_exclude_demo_pending_and_stale_snapshots_from_practice_and_ai(client, school, monkeypatch, provider, status):
    teacher, st, student, _ = school
    url, data, sub, _ = _attempt(client, teacher, st, student, "physics")
    sessions = app.dependency_overrides[get_db]()
    db = next(sessions)
    try:
        record = db.get(ExamSubmission, sub["id"])
        record.parser_provider = provider
        record.status = status
        for q in record.questions:
            q.error_type = "不应采纳"
        db.commit()
    finally:
        sessions.close()
    assert client.get(url, headers=teacher).json() == []
    assert client.post(f"{API}/papers/plan", headers=teacher, json=data).status_code == 409
    calls = []

    def variant(*args, mistake_signals, **kwargs):
        calls.append(mistake_signals)
        return {}

    monkeypatch.setattr("app.services.paper_assembly.generate_verified_ai_variant", variant)
    res = client.post(f"{API}/papers", headers=teacher, json={**data, "weak_practice": False, "use_ai_variants": True})
    assert res.is_success, res.text
    assert calls and all(not signals for signals in calls)


def test_class_personal_mode_plans_distinct_weak_points_per_student(client, school):
    teacher, stu_a, hdr_a, _ = school
    cid = stu_a["classroom_id"]
    stu_b = client.post(
        f"{API}/students",
        headers=teacher,
        json={"name": "乙同学", "classroom_id": cid, "stage": stu_a["stage"], "grade_label": "高一"},
    ).json()
    assert client.put(f"{API}/students/{stu_b['id']}/pin", headers=teacher, json={"pin": "123456"}).is_success
    tok_b = client.post(f"{API}/auth/study", json={"sid": stu_b["sid"], "pin": "123456"}).json()["access_token"]
    hdr_b = {"Authorization": "Bearer " + tok_b, "X-Portal": "student"}

    nodes = client.get(f"{API}/catalog?stage={stu_a['stage']}&subject=physics", headers=teacher).json()
    n0, n1, n2 = nodes[0]["id"], nodes[1]["id"], nodes[2]["id"]

    # Give Student A mistakes on nodes[0], nodes[1]; Student B mistake ONLY on nodes[2]
    pa = client.post(
        f"{API}/papers",
        headers=teacher,
        json={"student_id": stu_a["id"], "subject": "physics", "paper_format": "all_choice", "count": 2, "node_ids": [n0, n1]},
    ).json()[0]
    assert client.post(f"{API}/papers/{pa['id']}/submit", headers=hdr_a, json={"answers": ["X", "X"]}).is_success

    pb = client.post(
        f"{API}/papers",
        headers=teacher,
        json={"student_id": stu_b["id"], "subject": "physics", "paper_format": "all_choice", "count": 1, "node_ids": [n2]},
    ).json()[0]
    assert client.post(f"{API}/papers/{pb['id']}/submit", headers=hdr_b, json={"answers": ["X"]}).is_success

    # 1) Plan endpoint returns distinct per-student weak-point coverage summary
    plan_req = {
        "mode": "personal",
        "classroom_id": cid,
        "subject": "physics",
        "paper_format": "all_blank",
        "count": 3,
    }
    plan_res = client.post(f"{API}/papers/plan", headers=teacher, json=plan_req)
    assert plan_res.is_success, plan_res.text
    pdata = plan_res.json()
    assert pdata["personal_auto"] is True
    by_stu = {row["student_id"]: row for row in pdata["student_plans"]}
    assert {nd["node_id"] for nd in by_stu[stu_a["id"]]["nodes"]} == {n0, n1}
    assert {nd["node_id"] for nd in by_stu[stu_b["id"]]["nodes"]} == {n2}

    # 2) Dispatching class 'personal' mode without fixed planned_slots creates distinct personalized papers
    dispatched = client.post(f"{API}/papers", headers=teacher, json=plan_req)
    assert dispatched.is_success, dispatched.text
    papers_by_stu = {p["student_id"]: p for p in dispatched.json()}
    assert {it["node"] for it in papers_by_stu[stu_a["id"]]["items"]} == {n0, n1}
    assert {it["node"] for it in papers_by_stu[stu_b["id"]]["items"]} == {n2}
    assert {it["node"] for it in papers_by_stu[stu_a["id"]]["items"]} != {
        it["node"] for it in papers_by_stu[stu_b["id"]]["items"]
    }
