"""Synthetic v1.2 regressions. Do not use an installed database or a live model."""
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook

from app.services.paper_scoring import align_scores, verify_scores
from app.services.diagnosis.transfer import is_observing
from tests.test_phase2_question_bank import API, _register_school


@pytest.mark.parametrize("total,parts", [(17, [7, 7, 3]), (7, [3, 3, 1]), (12, [5, 5, 2])])
def test_adjust_single_question(total, parts):
    raw = dict(kind="manual", points=total, rubric=[
        dict(name=name, points=w, status="hit") for name, w in zip("甲乙丙", (5, 5, 2))
    ])
    normalized = align_scores([raw])
    verify_scores(normalized)
    assert normalized == align_scores(normalized)
    assert [i["points"] for i in normalized[0]["rubric"]] == parts
    assert all("status" not in i for i in normalized[0]["rubric"])
    assert raw["rubric"][0]["points"] == 5
    if total != 12:
        with pytest.raises(HTTPException, match="满分"):
            verify_scores([raw])


def test_observe_only_independent_and_not_due():
    good = dict(transfer_verified=True, has_family_evidence=True, last_independent_correct=True)
    assert is_observing(good)
    for key in ["retest_due", "pending_appeal_count"]:
        assert not is_observing({**good, key: True})
    assert not is_observing({**good, "last_independent_correct": False})
    assert not is_observing({**good, "transfer_verified": False, "legacy_variant_streak": True})


def test_publish_frozen_draft(client):
    teacher, student, child = _register_school(client, "send120")
    draft = client.post(API + "/paper-drafts", headers=teacher, json=dict(
        subject="physics", stage="senior", paper_format="all_essay", target=65, count=3, use_open_bank=False
    )).json()
    root = API + "/paper-drafts/" + str(draft["id"])
    updated = client.put(root + "/items", headers=teacher, json=dict(
        points={"1": 17}, expected_revision=1
    )).json()
    assert updated["total"] == 41
    data = dict(request_key=str(uuid4()), expected_revision=1, scope="student", target=student["id"])
    send = root + "/dispatch"
    assert client.post(send, headers=teacher, json=data).status_code == 409
    data.update(expected_revision=updated["revision"])
    assert client.post(send, headers=child, json=data).status_code == 403
    assert client.post(send, headers=teacher, json={**data, "target": 999999}).status_code == 403
    first = client.post(send, headers=teacher, json=data)
    assert first.status_code == 200, first.text
    replay = client.post(send, headers=teacher, json=data).json()
    assert replay["replayed"] and first.json()["id"] == replay["id"]
    assert client.post(send, headers=teacher, json={
        **data, "scope": "classroom", "target": student["classroom_id"]
    }).status_code == 409
    papers = client.get(API + "/papers?subject=physics", headers=teacher).json()
    assert len(papers) == 1 and papers[0]["items"] == updated["items"]
    assert papers[0]["manifest_version"] == updated["manifest_version"]
    pid = API + "/papers/" + str(papers[0]["id"])
    visible = client.get(pid, headers=child).json()
    assert visible["total"] == 41
    for q in visible["items"]:
        assert not {"solution", "key", "rubric"} & q.keys()
        assert all("answer" not in sq for sq in q.get("sub_questions", []))
    assert client.put(root + "/items", headers=teacher, json=dict(
        points={"1": 7}, expected_revision=updated["revision"]
    )).is_success
    assert client.get(pid, headers=teacher).json()["items"] == updated["items"]
    result = client.post(pid + "/submit", headers=child, json=dict(
        answers=["推导"] * 3, expected_revision=1, manifest_version=visible["manifest_version"],
        slot_ids=[q["slot_id"] for q in visible["items"]]
    )).json()
    path = API + "/submissions/" + str(result["id"])
    detail = client.get(path, headers=teacher).json()
    for q in detail["questions"]:
        q["marks"] = [dict(status="hit", evidence="测试步骤") for _ in q["rubric"]]
        q["obtained_score"] = q["max_score"]
    review = client.put(path + "/review", headers=teacher, json=dict(
        questions=detail["questions"], expected_review_version=detail["review_version"], confirm=True
    ))
    assert review.is_success, review.text
    confirmed = client.get(path, headers=teacher).json()
    assert confirmed["total_obtained"] == confirmed["total_max"] == 41
    assert confirmed["status"] == "confirmed"


def test_mixed_assignment_sheet_has_individual_versions(client):
    t, student, _ = _register_school(client, "sheet120")
    cid = student["classroom_id"]
    assert client.post(API + "/students", headers=t, json={
        "name": "乙", "classroom_id": cid, "stage": "senior", "grade_label": "高二",
    }).is_success
    draft = client.post(API + "/paper-drafts", headers=t, json=dict(
        subject="physics", stage="senior", paper_format="all_choice", count=5, use_open_bank=False
    )).json()
    sent = client.post(API + f"/paper-drafts/{draft['id']}/dispatch", headers=t, json=dict(
        request_key=str(uuid4()), expected_revision=1, scope="classroom", target=cid
    )).json()
    assert sent["count"] == 2
    a, b = client.get(API + "/papers?subject=physics", headers=t).json()
    b = client.put(API + f"/papers/{b['id']}/items", headers=t, json=dict(
        remove=[4], expected_revision=1
    )).json()
    progress = client.get(API + "/assignments/progress?subject=physics", headers=t).json()[0]
    assert (progress["count_min"], progress["count"]) == (4, 5)
    sheet = API + f"/assignments/{sent['id']}/sheet"
    workbook = load_workbook(BytesIO(client.get(sheet, headers=t).content))
    for row in list(workbook.active.rows)[1:]:
        p = a if row[0].value == a["id"] else b
        for i, q in enumerate(p["items"]):
            row[3 + i].value = q["key"]
        if p["id"] == b["id"]:
            extra = row[7]
    def upload():
        stream = BytesIO()
        workbook.save(stream)
        return client.post(sheet, headers=t, files={"file": ("answers.xlsx", stream.getvalue())})
    extra.value = "B"
    assert upload().status_code == 422
    extra.value = None
    assert upload().json()["count"] == 2
    workbook.close()
    data = client.get(API + "/papers?brief=true&subject=physics", headers=t).json()
    assert sorted(p["count"] for p in data) == [4, 5]
    assert all(not p["items"] and p["status"] == "confirmed" for p in data)


def test_teacher_only_school_link_has_no_path_or_credentials(client):
    import base64
    from PIL import Image
    teacher, _, child = _register_school(client, "school120")
    url = API + "/system/school-entry"
    ok = {"origin": "https://school.example.org/"}
    assert client.post(url, headers=child, json=ok).status_code == 403
    for bad in ("http://example.org", "https://localhost", "https://127.0.0.1",
                "https://school.example.org/?token=test", "https://user@school.example.org"):
        assert client.post(url, headers=teacher, json={"origin": bad}).status_code == 422
    data = client.post(url, headers=teacher, json=ok).json()
    assert data["origin"] == "https://school.example.org"
    with Image.open(BytesIO(base64.b64decode(data["qr"]))) as img:
        assert img.format == "PNG"
        img.verify()


def test_legacy_repair_is_explicit_versioned_and_pending(client):
    from app.core.database import get_db
    from app.main import app
    from app.models.entities import ExamSubmission

    teacher, st, child = _register_school(client, "repair120")
    p = client.post(API + "/papers", headers=teacher, json=dict(
        subject="physics", mode="single", student_id=st["id"], count=3,
        paper_format="all_essay", target=65, use_open_bank=False
    )).json()[0]
    sub = client.post(API + f"/papers/{p['id']}/submit", headers=child,
                      json=dict(answers=["作答"] * 3, expected_revision=1)).json()
    sessions = app.dependency_overrides[get_db]()
    db = next(sessions)
    try:
        row = db.get(ExamSubmission, sub["id"])
        q = row.questions[0]
        q.evidence.hits = [dict(x, points=1) for x in q.evidence.hits[:2]]
        db.commit()
    finally:
        sessions.close()
    detail = API + f"/submissions/{sub['id']}"
    repair = detail + "/transition/repair-rubric"
    body = dict(reason="按原卷满分修正历史权重", expected_review_version=sub["review_version"])
    assert client.get(API + "/submissions", headers=teacher).json()[0]["rubric_mismatch"]
    assert client.post(repair, headers=child, json=body).status_code == 403
    assert client.post(repair, headers=teacher, json=body).is_success
    assert client.post(repair, headers=teacher, json=body).status_code == 409
    new = client.get(detail, headers=teacher).json()
    assert new["status"] == "review_needed"
    q = new["questions"][0]
    assert sum(x["points"] for x in q["rubric"]) == q["max_score"]
    assert all(x["status"] == "pending" for x in q["rubric"])


def test_challenge_families_and_independent_alternatives():
    from collections import defaultdict
    from random import Random
    from app.services.question_bank.challenge import families
    from app.services.grading import evaluate_score
    from app.services.variants import stem_family

    pool = defaultdict(set)
    for code, tier, style, generator in families():
        sample = generator(Random(19))
        assert sample["solution"] and sample["question_kind"] == style
        if style == "multi_choice":
            for seed in range(3):
                other = generator(Random(seed))
                def truth(item):
                    return {o for letter, o in zip("ABCD", item["choices"]) if letter in item["key"]}
                assert truth(sample) == truth(other)
        elif style == "experiment":
            assert evaluate_score(dict(sample, kind="multi_blank"), sample["answer"])["correct"]
        else:
            assert all(q["prompt"] and q["answer"] and q["rubric"] for q in sample["sub_questions"])
        if tier == "hard" and style in ("multi_choice", "experiment"):
            pool[code, style].add(stem_family(sample["stem"]))
    assert len(pool) >= 98 and all(len(x) >= 2 for x in pool.values())


def test_school_year_and_practice_section_titles():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.services.omr import exam_tag_for
    from app.services.paper_plan.contracts import default_section_titles

    exam = SimpleNamespace(stage="senior", created_at=datetime(2026, 8, 31, 15, 59))
    paper = SimpleNamespace(exam=exam, items=[{}])
    assert exam_tag_for(paper) == "2025—2026 学年度模拟检测"
    exam.created_at = datetime(2026, 8, 31, 16, tzinfo=timezone.utc)
    assert exam_tag_for(paper) == "2026—2027 学年度模拟检测"
    paper.items[0]["exam_tag"] = "指定模拟卷"
    assert exam_tag_for(paper) == "指定模拟卷"
    assert default_section_titles(["blank", "blank", "essay"]) == {"blank": "一、填空题", "essay": "二、解答题"}
