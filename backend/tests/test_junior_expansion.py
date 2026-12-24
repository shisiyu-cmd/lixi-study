"""Junior science packs, reproducible keys, reviewed inserts and learner isolation."""

import gzip
import hashlib
import random
import re
from collections import Counter

from app.services.grading import evaluate_score
from app.services.open_bank import ROOT, _index, search
from app.services.question_bank.concept_checks import APPLIED, CHECKS, review_checks
from app.services.question_bank.science_caps import review_rows
from app.services.variants import question_bank_templates, stem_family
from test_phase2_question_bank import API, _register_school


def test_translated_pack_and_source_filters():
    raw = gzip.decompress((ROOT / "ARC-ZH.jsonl.gz").read_bytes())
    assert (
        hashlib.sha256(raw).hexdigest()
        == "26b9952f1ca1ed3cf1066f04fe9ea0931d5583489d11f1511112a3e82768b570"
    )
    seen = set()
    for subject, count in {"physics": 573, "chemistry": 428, "biology": 1210}.items():
        assert search(subject, "senior", source="ARC-ZH")["total"] == 0
        assert search(subject, "junior", source="ARC-ZH", solved=True)["total"] == 20
        data = search(subject, "junior", source="ARC-ZH", limit=count)
        assert len(data["items"]) == data["total"] == count
        for row in data["items"]:
            assert row["id"].startswith("ARC:") and row["code"] in APPLIED
            assert row["code"].startswith("J" + subject[0].upper())
            assert row["question_kind"] == "single_choice"
            stem = re.sub(r"\s+", "", row["stem"])
            assert stem not in seen
            seen.add(stem)
            assert evaluate_score(row, row["key"], max_points=4)["score"] == 4
            assert len(set(row["choices"])) == 4


def test_inquiry_and_applied_questions_are_distinct_and_reachable():
    junior = {c for c in CHECKS if c.startswith(("JP-", "JC-", "JB-"))}
    assert set(APPLIED) == junior and len(junior) == 82
    checks = list(review_checks())
    assert len(checks) == 164
    essays = [r for r in review_rows() if r["id"].startswith("LI:")]
    assert Counter(r["code"][:2] for r in essays) == {"JP": 13, "JC": 12, "JB": 12}
    seen = set()
    for r in essays + checks:
        assert r["stem"] not in seen
        seen.add(r["stem"])
        assert _index()[r["id"]][0] == r
        assert not re.search(r"[|¿�]", str(r))
        assert r["id"] in {
            x["id"]
            for x in search(
                r["subject"], "junior", q=r["case_title"], source="理析原创", limit=200
            )["items"]
        }
        if r["id"].startswith("LI:"):
            pool = question_bank_templates()[r["code"]]
            items = [
                t.generator(random.Random(1))
                for t in pool
                if t.question_style == "essay_multi_part"
            ]
            assert any(
                item["stem"] == r["stem"] and item["solution"] == r["solution"]
                for item in items
            )
            assert len(r["solution"].splitlines()) == 3


def test_every_junior_physics_node_has_distinct_three_part_problems():
    groups = {}
    for row in review_rows():
        if row["code"].startswith("JP-"):
            groups.setdefault(row["code"], set()).add(stem_family(row["stem"]))
    assert set(groups) == {f"JP-{i:02d}" for i in range(1, 31)}
    assert all(len(stems) >= 2 for stems in groups.values())


def test_teacher_assembles_mixed_sources_without_leaking_solutions(client):
    teacher, _, _ = _register_school(client, "expand")
    cid = client.post(
        API + "/classrooms",
        headers=teacher,
        json={"name": "验收初中班", "stage": "junior", "grade_label": "初三"},
    ).json()["id"]
    student = client.post(
        API + "/students",
        headers=teacher,
        json={
            "name": "虚构样例",
            "classroom_id": cid,
            "stage": "junior",
            "grade_label": "初三",
        },
    ).json()
    client.put(
        API + f"/students/{student['id']}/pin", headers=teacher, json={"pin": "654321"}
    )
    login = client.post(
        API + "/auth/study", json={"sid": student["sid"], "pin": "654321"}
    ).json()
    learner = {
        "Authorization": "Bearer " + login["access_token"],
        "X-Portal": "student",
    }
    route = API + "/open-bank?stage=junior&subject=physics&source=ARC-ZH&solved=true"
    assert client.get(route, headers=learner).status_code == 403
    inquiry = API + "/open-bank?stage=junior&subject=physics&kind=essay_multi_part"
    for series, count in [("inquiry", 13), ("variants", 20), ("classic", 27)]:
        reply = client.get(inquiry + "&series=" + series, headers=teacher).json()
        assert reply["total"] == count
        assert reply["counts"]["理析原创"] == count
    assert client.get(inquiry + "&series=invalid", headers=teacher).status_code == 422
    arc = client.get(route, headers=teacher).json()["items"][0]
    paper = client.post(
        API + "/papers",
        headers=teacher,
        json={
            "subject": "physics",
            "student_id": student["id"],
            "mode": "single",
            "blueprint": "zhongkao_physics_std",
        },
    ).json()[0]
    url = API + f"/papers/{paper['id']}"
    rows = [arc] + [
        next(
            r
            for r, _ in _index().values()
            if r["id"].startswith(prefix)
            and all(q["stem"] != r["stem"] for q in paper["items"])
        )
        for prefix in ("LI:JP", "LA:JP")
    ]
    entries = [
        {
            "node_id": paper["items"][0]["node"],
            "points": r.get("points", 4),
            "confirmed": True,
            "external_id": r["id"],
            "reviewed_key": r["key"],
        }
        for r in rows
    ]
    assert (
        client.put(
            url + "/items",
            headers=teacher,
            json={"add": [dict(entries[0], confirmed=False)]},
        ).status_code
        == 422
    )
    result = client.put(
        url + "/items",
        headers=teacher,
        json={"remove": list(range(len(paper["items"]))), "add": entries},
    )
    assert result.status_code == 200, result.text[:300]
    items = {i["external_id"]: i for i in result.json()["items"]}
    for row in rows:
        assert items[row["id"]]["solution"] == row["solution"]
    assert "creativecommons.org/licenses/by-sa/4.0" in items[arc["id"]]["source_note"]
    response = client.get(url, headers=learner)
    assert response.status_code == 200 and len(response.json()["items"]) == 3
    for item in response.json()["items"]:
        for part in (item, *item.get("sub_questions", [])):
            assert not {"answer", "key", "solution", "rubric"}.intersection(part)
