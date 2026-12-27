from io import BytesIO
from PIL import ImageDraw
import pytest
from test_api_and_diagnosis import _auth_header
from app.main import app
from app.core.database import get_db
from app.core.config import get_settings
from app.models.learning import Paper
from app.services.omr import card, centers
from app.services.variants import equal, BANK, generate
from types import SimpleNamespace

API = "/api/v1"


def register(c, name, role="teacher"):
    res = c.post(
        API + "/auth/register",
        json=dict(phone_or_email=name, full_name=name, password="12345678", portal=role),
    )
    return _auth_header(res.json()["access_token"])


@pytest.fixture
def school(client):
    teacher = register(client, "teacher")
    cls = client.get(API + "/classrooms", headers=teacher).json()[0]
    st = client.post(
        API + "/students", headers=teacher, json=dict(name="小明", classroom_id=cls["id"])
    ).json()
    assert len(st["sid"]) == 8 and not set(st["sid"]) & set("01ILO")
    assert client.put(API + f"/students/{st['id']}/pin", headers=teacher, json={"pin": "054321"}).is_success
    res = client.post(API + "/auth/study", json=dict(sid=st["sid"], pin="054321"))
    student = _auth_header(res.json()["access_token"])
    parent = register(client, "parent", "parent")
    assert client.post(API + "/parent/bind", headers=parent, json={"bind_code": st["bind_code"]}).is_success
    return teacher, st, student, parent


def test_permissions_and_review(client, school):
    t, s, u, p = school
    assert client.get(API + "/parent/students", headers=u).json()[0]["bind_code"] == ""
    args = dict(subject="physics", student_id=s["id"], title="试卷", demo_mode=True)
    sub = client.post(API + "/submissions/upload", headers=p, data=args).json()
    path = API + f"/submissions/{sub['id']}"
    q = sub["questions"][0]
    for h in [u, p, register(client, "guest", "parent")]:
        assert client.put(path + "/review", headers=h, json=dict(questions=[q])).status_code == 403
        assert client.get(API + "/analytics/dashboard", headers=h).status_code == 403
    assert client.post(API + f"/questions/{q['id']}/appeal", headers=u, json=dict(reason="请检查")).is_success
    latest = client.get(path, headers=t).json()
    assert latest["questions"][0]["appeal"]
    assert (
        client.put(
            path + "/review", headers=t, json=dict(questions=[{**q, "knowledge_node_ids": [99999]}])
        ).status_code
        == 422
    )
    assert client.put(path + "/review", headers=t, json=dict(questions=sub["questions"])).status_code == 409
    out = client.put(path + "/review", headers=t, json=dict(
        questions=latest["questions"], expected_review_version=latest["review_version"],
    )).json()
    assert out["status"] == "confirmed" and not out["questions"][0]["appeal"]
    other = register(client, "other")
    other["X-Tenant-Id"] = str(s["tenant_id"])
    assert client.get(path, headers=other).status_code == 403
    assignment = dict(account="other", scope="classroom", target_id=s["classroom_id"], subjects=["math"])
    assert client.put(API + "/assignments", headers=t, json=assignment).is_success
    assert client.get(path, headers=other).status_code == 403
    assert client.get(API + "/submissions", headers=other).json() == []
    assert client.get(API + "/analytics/dashboard?subject=math", headers=other).json()["total_students"] == 1
    assert client.get(API + "/analytics/dashboard?subject=physics", headers=other).status_code == 403
    assert client.post(API + "/submissions/upload", headers=other, data=args).status_code == 403
    en = API + f"/students/{s['id']}/enrollment"
    assert client.put(en, headers=t, json=dict(status="removed")).is_success
    assert client.get(API + "/analytics/dashboard", headers=t).json()["total_students"] == 0
    assert client.get(path, headers=u).is_success and client.get(path, headers=p).is_success
    assert client.put(en, headers=t, json=dict(status="active")).is_success
    assert client.get(API + "/students", headers=t).json()[0]["sid"] == s["sid"]


def test_limits(client, school):
    t, s, u, p = school
    for i in range(4):
        h = register(client, "family" + str(i), "parent")
        res = client.post(API + "/parent/bind", headers=h, json=dict(bind_code=s["bind_code"]))
        assert res.status_code == (200 if i < 3 else 409)
    assert client.put(API + f"/students/{s['id']}/pin", headers=p, json={"pin": "333333"}).is_success
    assert client.get(API + "/auth/me", headers=u).status_code == 401


def test_papers(client, school):
    t, s, u, p = school
    for subject in ["math", "physics", "biology", "chemistry"]:
        r = client.post(API + "/papers", headers=p, json=dict(student_id=s["id"], subject=subject, count=5))
        assert r.is_success, r.text
        task = r.json()[0]
        assert "key" not in task["items"][0]
        url = API + f"/papers/{task['id']}"
        assert client.get(url + "/pdf/key", headers=u).status_code == 403
        master = client.get(API + "/papers?subject=" + subject, headers=t).json()[0]
        body = dict(answers=[i["key"] for i in master["items"]])
        out = client.post(url + "/submit", headers=u, json=body)
        assert out.json()["total_obtained"] == 25
        assert client.post(url + "/submit", headers=u, json=body).status_code == 409
        assert (
            client.get(API + "/analytics/students/" + str(s["id"]) + "?subject=" + subject, headers=p).json()[
                "overall_mastery"
            ]
            == 100
        )


def test_omr(client, school, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t, s, u, p = school
    body = dict(classroom_id=s["classroom_id"], mode="class", subject="math", choice=True)
    task = client.post(API + "/papers", headers=t, json=body).json()[0]
    assert client.get(API + f"/papers/{task['id']}/pdf/student", headers=u).content.startswith(b"%PDF")
    session = app.dependency_overrides[get_db]()
    db = next(session)
    paper = db.get(Paper, task["id"])
    img = card(paper, s["sid"])
    for i, item in enumerate(paper.items):
        x, y = centers(i)["ABCD".index(item["key"])]
        size = 8 if i == 0 else 17
        ImageDraw.Draw(img).ellipse((x - size, y - size, x + size, y + size), fill=0)
    session.close()
    buf = BytesIO()
    img.save(buf, format="PNG")
    res = client.post(API + "/omr", headers=t, files={"files": ("scan.png", buf.getvalue(), "image/png")})
    sub = client.get(API + "/submissions", headers=t).json()
    assert sub and sub[0]["total_obtained"] == 10 and sub[0]["low_confidence_count"] == 1, res.text
    assert client.get(API + f"/submissions/{sub[0]['id']}/pages/0", headers=u).is_success
    assert client.get(API + f"/submissions/{sub[0]['id']}/pages/0").status_code == 401


def test_bank():
    assert equal("1/2", "0.5") and equal("1/sqrt(2)", "sqrt(2)/2")
    assert equal("100 cm", "1", "m") and not equal("3s", "3", "m")
    assert not equal("1/0", "0") and not equal("hello()", "0")
    from app.seeds.knowledge_graph import KNOWLEDGE_NODES_SEED
    from app.services.grading import Item

    assert set(BANK) == {n[0] for n in KNOWLEDGE_NODES_SEED}
    for code in BANK:
        n = SimpleNamespace(id=1, name="node", code=code)
        assert len(generate([n] * 3, 80, True)) == 3
        rows = generate([n] * 20, 90, False)
        assert len({r["stem"] for r in rows}) == 20
        row = rows[0]
        Item(node=1, kind="number", stem=row["stem"], key=row["key"], unit=row["unit"], points=5)


def test_full_class(client, tmp_path, monkeypatch):
    import time
    from openpyxl import Workbook

    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t = register(client, "cohort")
    cid = client.get(API + "/classrooms", headers=t).json()[0]["id"]
    book = Workbook()
    book.active.append(["姓名", "学号"])
    for i in range(50):
        book.active.append([f"模拟学生{i}", str(1000 + i)])
    x = BytesIO()
    book.save(x)
    res = client.post(
        API + f"/classrooms/{cid}/import", headers=t, files={"file": ("students.xlsx", x.getvalue())}
    )
    assert res.json() == {"count": 50}, res.text
    body = dict(classroom_id=cid, mode="class", subject="physics", choice=True, count=10)
    tasks = client.post(API + "/papers", headers=t, json=body).json()
    assert len(tasks) == 50
    session = app.dependency_overrides[get_db]()
    db = next(session)
    files = []
    for j, p in enumerate(db.query(Paper).all()):
        img = card(p, "TEST")
        for i, item in enumerate(p.items):
            option = "ABCD".index(item["key"])
            if i < j % 10:
                option = (option + 1) % 4
            x, y = centers(i)[option]
            ImageDraw.Draw(img).ellipse((x - 17, y - 17, x + 17, y + 17), fill=0)
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=88)
        files.append(("files", (f"{j}.jpg", buf.getvalue(), "image/jpeg")))
    session.close()
    start = time.perf_counter()
    result = client.post(API + "/omr", headers=t, files=files)
    elapsed = time.perf_counter() - start
    print(f"50 synthetic OMR sheets, 500 items: {elapsed:.2f}s")
    assert result.is_success
    stats = client.get(API + "/analytics/exams/" + str(tasks[0]["exam"]), headers=t).json()
    assert stats["count"] == 50, result.text
    assert [r["p"] for r in stats["items"]] == [i / 10 for i in range(1, 11)]
    assert elapsed < 90


def test_rubric_and_scope(client, school):
    from app.services.parser.vision_parser import score_evidence

    evidence = dict(
        red_score=4,
        confidence=1,
        rubric=[
            dict(name="列式", status="hit", points=2, confidence=0.92),
            dict(name="代入", status="partial", points=2, confidence=0.9),
        ],
    )
    assert score_evidence(evidence, 4)[1:] == (3, 0, 4)
    assert score_evidence({"obtained_score": 4}, 4)[1:] == (0, 0, None)
    assert equal(r"\frac{\sqrt{2}}{2}", "1/sqrt(2)")
    t, s, u, p = school
    catalog = client.get(API + "/catalog?stage=senior&subject=physics&book=1").json()
    assert all(n["book"] == 1 and n["code"].startswith("SP") for n in catalog)
    body = {"subject": "math", "student_id": s["id"], "node_id": catalog[0]["id"]}
    assert client.post(API + "/papers", headers=t, json=body).status_code == 422
    body.update(subject="physics", node_id=None, target=60, book=1, count=5)
    result = client.post(API + "/papers", headers=t, json=body).json()[0]
    assert abs(sum(n["p"] for n in result["items"]) / 5 - 60) <= 2
    assert all(n["book"] == 1 for n in result["items"])


def test_merge_share_revoke(client, school):
    t, s, u, p = school
    other = register(client, "tutor")
    cls = client.get(API + "/classrooms", headers=other).json()[0]
    target = client.post(
        API + "/students", headers=other, json=dict(name=s["name"], classroom_id=cls["id"])
    ).json()
    assert client.post(API + "/parent/bind", headers=p, json={"bind_code": target["bind_code"]}).is_success
    assert client.post(API + f"/family/merge/{s['id']}/{target['id']}", headers=p).is_success
    data = dict(student_id=s["id"], subject="math", demo_mode=True, title="期中考")
    sub = client.post(API + "/submissions/upload", headers=t, data=data).json()
    url = API + "/submissions/" + str(sub["id"])
    assert client.get(url, headers=other).status_code == 403
    path = API + f"/family/shares/{s['id']}/{target['id']}/math"
    assert client.put(path + "?enabled=true", headers=p).is_success
    assert client.get(url, headers=other).is_success
    assert (
        client.get(API + f"/submissions?student_id={target['id']}&subject=math", headers=other).json()[0][
            "id"
        ]
        == sub["id"]
    )
    assert (
        client.put(url + "/review", headers=other, json=dict(questions=sub["questions"])).status_code == 403
    )
    assert client.put(path + "?enabled=false", headers=p).is_success
    assert client.get(url, headers=other).status_code == 403


def test_account_handoff_and_closure(client, school):
    from datetime import timedelta
    from app.models.learning import Closure
    from app.api.learning import expire_accounts, now

    t, s, u, p = school
    other = register(client, "next-teacher")
    route = API + "/account/closure?cancel=false"
    assert client.put(route, headers=t).status_code == 409
    assert client.put(
        API + "/assignments",
        headers=t,
        json=dict(account="next-teacher", scope="student", target_id=s["id"], subjects=["physics"]),
    ).is_success
    assert client.post(
        API + "/account/handoff", headers=t, json=dict(account="next-teacher", password="12345678")
    ).is_success
    assert client.get(API + "/students", headers=t).status_code == 403
    other["X-Tenant-Id"] = str(s["tenant_id"])
    assert client.get(API + "/students", headers=other).json()[0]["sid"] == s["sid"]
    assert client.put(route, headers=p).is_success
    assert client.put(API + "/account/closure?cancel=true", headers=p).json() is None
    assert client.put(route, headers=p).is_success
    session = app.dependency_overrides[get_db]()
    db = next(session)
    db.query(Closure).one().due = now() - timedelta(hours=1)
    db.commit()
    expire_accounts(db)
    session.close()
    assert client.get(API + "/auth/me", headers=p).status_code == 401
    assert client.get(API + "/parent/students", headers=u).json()[0]["parent_count"] == 0


def test_independent_login_and_review_schedule(client, school):
    t, s, u, p = school
    args = dict(phone_or_email="student@local", password="password", sid=s["sid"], pin="054321")
    assert client.post(API + "/auth/independent", json=args).is_success
    assert client.post(API + "/auth/independent", json=args).status_code == 409
    assert client.post(API + "/auth/login", json=args).is_success
    sub = client.post(
        API + "/submissions/upload",
        headers=t,
        data=dict(
            student_id=s["id"], subject="math", demo_mode=True, title="复习样本", exam_date_str="2024-01-01"
        ),
    ).json()
    path = API + f"/students/{s['id']}/mistakes?subject=math"
    q = client.get(path, headers=u).json()[0]
    assert q["submission"] == sub["id"] and q["ready"]
    review = API + f"/questions/{q['id']}/practice"
    assert client.post(review, headers=u).is_success
    assert client.post(review, headers=u).status_code == 409
    claim = API + f"/family/corrections/{s['id']}"
    assert client.post(claim, headers=p, json=dict(name="小明同学", student_no="5201")).is_success
    record = client.get(API + "/claims", headers=t).json()[0]
    assert client.put(API + f"/claims/{record['id']}?approve=true", headers=t).is_success
    assert client.get(API + "/parent/students", headers=u).json()[0]["name"] == "小明同学"


def test_photo_review_and_quota(client, school, monkeypatch, tmp_path):
    from app.services.parser.vision_parser import ParsedQuestion, ParsedExamResult
    from PIL import Image

    t, s, u, p = school
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "VISION_MONTHLY_LIMIT", 1)
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock-only")
    buf = BytesIO()
    Image.new("RGB", (400, 600), "white").save(buf, format="PNG")
    q = ParsedQuestion(
        1,
        "1",
        "calculation",
        "求速度",
        None,
        "列式正确",
        5,
        3,
        False,
        "计算",
        "请核对单位",
        0.65,
        ["SP-01"],
        [dict(status="hit", score=3, points=3, name="列式", evidence="v=at")],
        1,
        [0, 0, 500, 500],
    )
    monkeypatch.setattr(
        "app.api.routes.parse_exam_images",
        lambda **kw: ParsedExamResult(3, 5, "模拟解析", "vlm:test", [q], True),
    )

    def send():
        return client.post(
            API + "/submissions/upload",
            headers=p,
            data=dict(subject="physics", title="物理", student_id=s["id"]),
            files={"files": ("paper.png", buf.getvalue(), "image/png")},
        )

    sub = send().json()
    assert sub["status"] == "review_needed" and sub["questions"][0]["rubric"][0]["score"] == 3
    assert send().status_code == 429
    usage = client.get(API + "/system/ai-settings", headers=t).json()
    assert usage["pages"] == usage["calls"] == 1
    import zipfile

    archive = client.get(API + "/account/export?archive=true", headers=p)
    assert len(zipfile.ZipFile(BytesIO(archive.content)).namelist()) == 2
    assert client.get(sub["raw_images"][0]).status_code == 404
    path = API + "/submissions/" + str(sub["id"])
    crop = client.get(path + "/pages/0?question=" + str(sub["questions"][0]["id"]), headers=u)
    assert Image.open(BytesIO(crop.content)).size == (200, 300)
    diag = API + f"/analytics/students/{s['id']}?subject=physics"
    assert client.get(diag, headers=u).json()["submission_count"] == 0
    assert client.put(path + "/review", headers=t, json=dict(questions=sub["questions"])).is_success
    assert client.get(diag, headers=u).json()["overall_mastery"] == 60


def make_assignment(client, school, manual=False):
    from uuid import uuid4

    t, s, u, p = school
    node = client.get(API + "/catalog?stage=senior&subject=math").json()[0]["id"]
    items = [
        dict(node=node, kind=k, stem=k, points=5, key=key)
        for k, key in [("polynomial", "(x+2)^2"), ("interval", "(1,3]"), ("text", "二|2")]
    ]
    if manual:
        items.append(
            dict(
                node=node,
                kind="manual",
                stem="写出过程",
                points=7,
                rubric=[dict(name="列式", points=3), dict(name="求解", points=4)],
            )
        )
    body = dict(title="测验", subject="math", stage="senior", items=items)
    base = API + "/templates"
    r = client.post(base, headers=t, json=body)
    assert r.is_success, r.text
    pk = r.json()["id"]
    v = r.json()["version"]
    url = base + f"/{pk}/dispatch"
    args = dict(version=v, target=s["classroom_id"], scope="classroom", request_key=str(uuid4()))
    assert client.post(url, headers=p, json=args).status_code == 403
    dispatch = client.post(url, headers=t, json=args)
    assert dispatch.is_success, dispatch.text
    assert client.post(url, headers=t, json=args).status_code == 409
    body.update(version=v, title="新标题")
    assert client.post(base + f"?template_id={pk}", headers=t, json=body).json()["version"] == v + 1
    assert client.post(base + f"?template_id={pk}", headers=t, json=body).status_code == 409
    assert client.post(base + f"/{pk}/archive", headers=t).is_success
    progress = client.get(API + "/assignments/progress?subject=math", headers=t).json()[0]
    assert progress["title"] == "测验" and progress["students"][0]["status"] == "open"
    task = client.get(API + "/papers?subject=math&student_id=" + str(s["id"]), headers=u).json()[0]
    assert all(not set(q) & {"key", "rubric", "solution"} for q in task["items"])
    return API + "/papers/" + str(task["id"]), progress["id"], node


def test_manual_and_remedy(client, school, monkeypatch, tmp_path):
    import json
    from PIL import Image
    from docx import Document

    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t, s, u, p = school
    url, eid, node = make_assignment(client, school, True)
    assert client.get(url + "/pdf/answers", headers=u).status_code == 403
    assert Document(BytesIO(client.get(url + "/pdf/word", headers=u).content)).paragraphs
    assert Document(BytesIO(client.get(url + "/pdf/answers", headers=t).content)).paragraphs
    img = BytesIO()
    Image.new("RGB", (500, 600), "white").save(img, format="PNG")
    args = dict(
        data=dict(answers=json.dumps(dict(answers=["x*x+4*x+4", "1<x<=3", "错", ""]))),
        files={"files": ("1.png", img.getvalue())},
    )
    assert client.post(url + "/entry", headers=p, **args).status_code == 403
    res = client.post(url + "/entry", headers=t, **args)
    assert res.is_success, res.text
    sub = res.json()
    assert sub["status"] == "review_needed" and sub["total_obtained"] == 10 and len(sub["raw_images"]) == 1
    st = API + f"/students/{s['id']}"
    plan = st + "/plan?subject=math"
    assert client.get(plan, headers=u).json()["weak"] == []
    path = API + f"/submissions/{sub['id']}/review"
    qs = sub["questions"]
    assert client.put(path, headers=t, json=dict(questions=qs)).status_code == 422
    qs[-1].update(
        obtained_score=7,
        marks=[dict(status="hit", evidence="方程正确"), dict(status="partial", evidence="算错")],
    )
    reviewed = client.put(path, headers=t, json=dict(questions=qs))
    assert reviewed.is_success, reviewed.text
    assert reviewed.json()["total_obtained"] == 15 and reviewed.json()["status"] == "confirmed"
    assert client.get(plan, headers=p).json()["route"][-1]["evidence"][0]["missed"] == ["求解"]
    retry = API + f"/questions/{qs[2]['id']}/retry"
    assert client.post(retry, headers=p, json={"answer": "2"}).status_code == 403
    assert client.post(retry, headers=u, json={"answer": "2"}).json()["correct"]

    def train():
        return client.post(st + "/remedy", headers=u, json=dict(subject="math", target=node)).json()

    task = train()
    assert task["id"] == train()["id"]
    master = client.get(API + "/papers?subject=math", headers=t).json()[0]
    assert client.post(
        API + f"/papers/{task['id']}/submit",
        headers=u,
        json=dict(answers=[q["key"] for q in master["items"]]),
    ).is_success
    assert client.get(plan, headers=u).json()["passed"]


def test_excel_entry(client, school):
    from openpyxl import load_workbook

    t, s, u, p = school
    paper, eid, _ = make_assignment(client, school)
    url = API + f"/assignments/{eid}/sheet"
    book = load_workbook(BytesIO(client.get(url, headers=t).content))
    sheet = book.active
    sheet["D2"] = "=12"

    def submit():
        stream = BytesIO()
        book.save(stream)
        return client.post(url, headers=t, files={"file": ("test.xlsx", stream.getvalue())})

    assert submit().status_code == 422
    sheet["D2"] = "x^2+4x+4"
    sheet["E2"] = "(1,3]"
    sheet["F2"] = "二"
    assert submit().json() == dict(count=1, reviews=0)
    assert submit().status_code == 409
    assert (
        client.get(API + "/assignments/progress?subject=math", headers=t).json()[0]["students"][0]["score"]
        == 15
    )


def test_equivalence():
    from app.services.grading import evaluate, Item

    for kind, key, good, bad in [
        ("reaction", "2H2 + O2 -> 2H2O", "O2 + 2H2 -> 2H2O", "H2 + O2 -> H2O"),
        ("interval", "[1,2)", "1<=x<2", "(1,2)"),
        ("polynomial", "x(x+1)", "x^2+x", "x^2+2x"),
    ]:
        item = Item(kind=kind, key=key, node=1, stem="test", points=5).model_dump()
        assert evaluate(item, good)[0]
        assert not evaluate(item, bad)[0]


def test_master_validation_and_privacy(client, school):
    from uuid import uuid4
    from datetime import date, timedelta

    t, s, u, p = school
    other = register(client, "another-teacher")
    path = API + "/templates"
    node = client.get(API + "/catalog?stage=senior&subject=physics").json()[0]["id"]
    q = client.get(path + "/sample", params={"node": node, "kind": "choice"}, headers=t).json()
    assert len(set(q["choices"])) == 4
    body = dict(title="校验", subject="physics", stage="senior", items=[q])
    for invalid in (
        dict(node=-1),
        dict(choices=["同"] * 4),
        dict(kind="manual", choices=[], rubric=[dict(name="一", points=2)]),
    ):
        assert client.post(path, headers=t, json={**body, "items": [{**q, **invalid}]}).status_code == 422
    saved = client.post(path, headers=t, json=body).json()
    pk = saved["id"]
    assert client.get(path + "?subject=physics&stage=senior", headers=other).json() == []
    args = dict(version=saved["version"], scope="student", target=s["id"], request_key=str(uuid4()))
    publish = path + f"/{pk}/dispatch"
    assert client.post(publish, headers=other, json=args).status_code == 404
    assert (
        client.post(
            publish, headers=t, json={**args, "due": str(date.today() - timedelta(days=1))}
        ).status_code
        == 422
    )
    exam = client.post(publish, headers=t, json={**args, "due": str(date.today())}).json()
    pid = client.get(API + "/assignments/progress?subject=physics", headers=t).json()[0]["students"][0]["id"]
    route = API + f"/papers/{pid}"
    assert client.get(route, headers=other).status_code == 403
    assert client.get(API + f"/assignments/{exam['id']}/sheet", headers=other).status_code == 404
    assert "key" not in client.get(route, headers=p).json()["items"][0]
    assert client.get(route, headers=u).json()["due"] == str(date.today())
    assert client.get(route + "/pdf/student", headers=u).content.startswith(b"%PDF")
    assert client.get(route + "/pdf/card", headers=t).content.startswith(b"%PDF")


def test_retry_schedule_and_appeal(client, school):
    from datetime import date, timedelta
    from app.models.learning import Review

    t, s, u, p = school
    url, eid, node = make_assignment(client, school)
    sub = client.post(url + "/submit", headers=u, json={"answers": ["0", "0", "0"]}).json()
    qid = sub["questions"][2]["id"]
    path = API + f"/questions/{qid}"
    db = next(app.dependency_overrides[get_db]())
    db.add(Review(question_id=qid, due=date.today(), step=0))
    db.commit()
    db.close()
    for answer, correct, days in [("2", True, 2), ("二", True, 2), ("1", False, 1)]:
        r = client.post(path + "/retry", headers=u, json=dict(answer=answer)).json()
        assert r["correct"] == correct and r["next"] == str(date.today() + timedelta(days=days))
    assert client.get(API + f"/submissions/{sub['id']}", headers=u).json()["total_obtained"] == 0
    assert len(client.get(API + "/account/export", headers=u).json()["retries"]) == 3
    assert client.post(path + "/appeal", headers=u, json=dict(reason="申请复核")).is_success
    assert client.post(path + "/retry", headers=u, json=dict(answer="2")).status_code == 422
    assert client.get(API + f"/students/{s['id']}/plan?subject=math", headers=p).json()["weak"] == []
    dashboard = client.get(API + "/analytics/dashboard?subject=math", headers=t).json()
    assert (
        dashboard["student_rows"][0]["latest_score_rate"] is None
        and dashboard["pending_review_submissions"] == 1
    )
