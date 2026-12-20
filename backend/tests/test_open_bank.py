from io import BytesIO

from app.services.grading import evaluate_score
from app.services.open_bank import SOURCES, _index
from app.services.variants import choice_identity
from docx import Document
from test_phase2_question_bank import API, _register_school


def test_import_integrity():
    entries = _index()
    assert len(entries) >= 10000
    assert {r["source"] for r, _ in entries.values()} == set(SOURCES) - {"K12"}
    for r, _ in entries.values():
        if r["question_kind"] == "essay_multi_part":
            assert len(r["sub_questions"]) == 3 and r["solution"]
            continue
        assert r["key"] and r["stem"] and r["stem"].count("$") % 2 == 0
        assert ("png" in r) == (r["source"] == "GAOKAO-MM")
        if r["choices"]:
            assert (
                len(set(map(choice_identity, r["choices"]))) == len(r["choices"]) == 4
            )
            assert set(r["key"]) <= set("ABCD")
        else:
            float(r["key"])


def test_review_insert_and_protect(client):
    t, s, u = _register_school(client, "onlinebank")
    url = (
        API
        + "/open-bank?stage=senior&subject=physics&source=GAOKAO-MM&kind=multi_choice"
    )
    assert client.get(url, headers=u).status_code == 403
    assert client.get(url, headers={**t, "X-Tenant-Id": "987654"}).status_code == 403
    data = client.get(url, headers=t).json()
    assert data["total"] > 1
    r = data["items"][0]
    assert (
        r["png"] and client.get(url + "&q=" + r["id"], headers=t).json()["total"] == 1
    )
    paper = client.post(
        API + "/papers",
        headers=t,
        json={
            "subject": "physics",
            "student_id": s["id"],
            "mode": "single",
            "blueprint": "gaokao_physics_std",
        },
    ).json()[0]
    path = API + "/papers/" + str(paper["id"])
    entry = {
        "node_id": paper["items"][0]["node"],
        "external_id": r["id"],
        "points": 6,
        "reviewed_key": r["key"],
        "stem": "伪造题干",
        "key": "伪造答案",
    }

    def add(headers, **extra):
        return client.put(
            path + "/items", headers=headers, json={"add": [{**entry, **extra}]}
        )

    assert add(u, confirmed=True).status_code == 403
    assert add(t).status_code == 422
    wrong = client.get(API + "/open-bank?stage=senior&subject=math", headers=t).json()[
        "items"
    ][0]
    assert add(t, confirmed=True, external_id=wrong["id"]).status_code == 422
    assert add(t, confirmed=True, reviewed_key="AA").status_code == 422
    updated = add(t, confirmed=True).json()
    assert updated["total"] == paper["total"] + 6
    assert add(t, confirmed=True).status_code == 409
    item = next(it for it in updated["items"] if it.get("external_id") == r["id"])
    assert item["stem"] == r["stem"] and item["key"] == r["key"]
    assert evaluate_score(item, r["key"])["score"] == 6
    assert 0 < evaluate_score(item, r["key"][0])["score"] < 6
    public = client.get(path, headers=u).json()
    assert all("key" not in it and "solution" not in it for it in public["items"])
    assert client.get(path + "/pdf/key", headers=u).status_code == 403
    pdf = client.get(path + "/pdf/student", headers=u)
    assert pdf.content.startswith(b"%PDF")
    doc = Document(BytesIO(client.get(path + "/pdf/word", headers=u).content))
    assert doc.inline_shapes and any(r["id"] in p.text for p in doc.paragraphs)
    assert not any("参考答案" in p.text for p in doc.paragraphs)


def test_math_key_review_submit_and_lock(client):
    t, s, u = _register_school(client, "cmidtest")
    paper = client.post(
        API + "/papers",
        headers=t,
        json={
            "subject": "math",
            "student_id": s["id"],
            "mode": "single",
            "blueprint": "gaokao_math_19",
        },
    ).json()[0]
    path = API + "/papers/" + str(paper["id"])
    url = API + "/open-bank?subject=math&stage=senior&source=CMID&kind=blank"
    r = client.get(url, headers=t).json()["items"][0]
    reviewed = "17" if r["key"] != "17" else "18"
    entry = {
        "external_id": r["id"],
        "node_id": paper["items"][0]["node"],
        "points": 7,
        "confirmed": True,
        "reviewed_key": reviewed,
    }
    wrong = client.get(url.replace("senior", "junior"), headers=t).json()["items"][0]
    assert (
        client.put(
            path + "/items",
            headers=t,
            json={"add": [{**entry, "external_id": wrong["id"]}]},
        ).status_code
        == 422
    )
    updated = client.put(path + "/items", headers=t, json={"add": [entry]}).json()
    item = next(it for it in updated["items"] if it.get("external_id") == r["id"])
    assert item["key"] == reviewed and "CC BY-SA 4.0" in item["source_note"]
    assert client.get(url, headers=t).json()["items"][0]["key"] == r["key"]
    assert (
        client.post(path + "/submit", headers=u, json={"answers": [""]}).status_code
        == 422
    )
    remove = [i for i, it in enumerate(updated["items"]) if it != item]
    assert (
        client.put(path + "/items", headers=t, json={"remove": remove}).json()["total"]
        == 7
    )
    answers = [reviewed]
    res = client.post(path + "/submit", headers=u, json={"answers": answers})
    assert res.status_code == 200 and res.json()["total_obtained"] == 7
    assert (
        client.put(path + "/items", headers=t, json={"remove": [0]}).status_code == 409
    )


def test_fill_in_equals_keeps_fraction_and_avoids_empty_omml_operand():
    from app.services.typeset import append_math_paragraph

    doc = Document()
    para = append_math_paragraph(doc, r"小车的加速度 $a=\dfrac{x_3-x_1}{2T'^2}=$？(m/s²)")
    assert "<m:f>" in para._p.xml
    assert para.text == "小车的加速度 =？(m/s²)"
