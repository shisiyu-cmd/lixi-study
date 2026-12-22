"""Exercise review safeguards through isolated HTTP sessions."""
import json
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image

from app.api import grading_stream
from app.core.config import get_settings
from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, ExamSubmission, KnowledgeNode
from app.models.learning import Evidence, FreeExamMasterCache, TeacherQuestionBankItem
from app.services import review_hints
from app.services.parser.vision_parser import ParsedExamResult, ParsedQuestion
from test_learning import register, school  # noqa: F401

API = "/api/v1"
BATCH = API + "/submissions/batch-free"
STREAM = API + "/submissions/upload-stream"


def db_session():
    return contextmanager(app.dependency_overrides[get_db])()


def photo(color="white"):
    buf = BytesIO()
    Image.new("RGB", (350, 300), color).save(buf, "PNG")
    return ("files", ("student.png", buf.getvalue(), "image/png"))


def events(resp):
    assert resp.status_code == 200, resp.text
    return [json.loads(s[6:]) for s in resp.text.splitlines() if s.startswith("data: ")]


def args(s, batch=True):
    fields = {"student_ids": json.dumps([s["id"]])} if batch else {"student_id": s["id"]}
    return dict(title="物理周测", subject="physics", **fields)


@pytest.mark.parametrize("batch", [True, False])
def test_production_upload_rejection_and_cleanup(client, school, monkeypatch, tmp_path, batch):
    teacher, student, learner, _ = school
    settings = get_settings()
    root = tmp_path / "uploads"
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(root))
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock")
    url = BATCH if batch else STREAM
    data = args(student, batch)

    def post(**kwargs):
        return client.post(url, headers=teacher, data=data, **kwargs)

    data["demo_mode"] = True
    assert post().status_code == 403
    del data["demo_mode"]
    assert post().status_code == 422
    assert client.post(url, headers=learner, data={**data, "demo_mode": True}).status_code == 403
    field = "exam_date_str" if batch else "exam_date"
    data[field] = "2026-02-30"
    assert post(files=[photo()]).status_code == 422
    del data[field]
    assert post(files=[("files", ("a.exe", b"bad"))]).status_code == 422
    assert post(files=[("files", ("a.png", b"bad"))]).status_code == 422
    if batch:
        assert client.post(url, headers=teacher, data={**data, "student_ids": "[1,1]"}).status_code == 422
    with monkeypatch.context() as m:
        m.setattr(grading_stream, "_MAX_SINGLE_FILE_BYTES", 10)
        assert post(files=[photo()]).status_code == 413
    with monkeypatch.context() as m:
        m.setattr(grading_stream, "_MAX_BATCH_TOTAL_BYTES" if batch else "_MAX_STREAM_TOTAL_BYTES", 10)
        assert post(files=[photo()]).status_code == 413

    def failure(**kwargs):
        raise ValueError("sensitive-debug-details")

    fn = "parse_exam_images" if batch else "_parse_or_error"
    monkeypatch.setattr(grading_stream, fn, failure)
    ev = events(post(files=[photo()]))[-1]
    assert ev.get("error") or ev["stage"] == "error"
    assert "sensitive" not in str(ev)
    monkeypatch.setattr(grading_stream, fn, lambda **kw: parsed("demo-fallback(mock)"))
    ev = events(post(files=[photo()]))[-1]
    assert ev.get("error") or ev["stage"] == "error"
    assert not any(p.is_file() for p in root.rglob("*"))
    with db_session() as db:
        assert db.query(Exam).count() == db.query(ExamSubmission).count() == 0


def parsed(provider="vlm:mock", code="SP-01"):
    q = ParsedQuestion(1, "1", "calculation", "求加速度", None, "列式 a = 2", 6, 3, False,
                       "漏写单位", "应写单位", 0.8, [code], [{"name": "列式", "points": 6, "score": 3}])
    return ParsedExamResult(3, 6, "test", provider, [q], False)


def test_batch_same_title_and_date_distinct_content(client, school, monkeypatch):
    t, st, _, _ = school
    monkeypatch.setattr(get_settings(), "VISION_API_KEY", "mock")
    monkeypatch.setattr(get_settings(), "APP_ENV", "production")
    codes = iter(["SP-01", "SP-02", "SP-03", "SP-01", "SP-01"])
    monkeypatch.setattr(grading_stream, "parse_exam_images", lambda **kw: parsed(code=next(codes)))
    data = args(st)
    for color, expected in [("white", False), ("blue", False), ("blue", True)]:
        ev, = events(client.post(BATCH, headers=t, data=data, files=[photo(color)]))
        assert ev["status"] == "review_needed" and ev["cache_reused"] == expected
    with db_session() as db:
        assert db.query(FreeExamMasterCache).count() == 2
        rows = db.query(ExamSubmission).order_by(ExamSubmission.id).all()
        assert [sub.questions[0].knowledge_links[0].knowledge_node.code for sub in rows] == ["SP-01","SP-02","SP-02"]
    other = client.post(API + "/students", headers=t,
                        json=dict(name="小红", classroom_id=st["classroom_id"], stage=st["stage"])).json()
    data["student_ids"] = json.dumps([st["id"], other["id"]])
    group = events(client.post(BATCH, headers=t, data=data, files=[photo("green"), photo("yellow")]))
    assert [v["cache_reused"] for v in group] == [False, True]
    with db_session() as db:
        assert db.query(Exam).count() == 4


def test_production_excludes_cached_demo_unlabelled_and_unconfirmed(client, school, monkeypatch):
    t, st, _, _ = school
    ev, = events(client.post(BATCH, headers=t, data={**args(st), "demo_mode": True}))
    url = API + f"/analytics/students/{st['id']}?subject=physics"
    assert client.get(url, headers=t).json()["score_trend"]
    monkeypatch.setattr(get_settings(), "APP_ENV", "production")
    with db_session() as db:
        sub = db.get(ExamSubmission, ev["submission_id"])
        for provider in ["seed-demo", "demo-mode+cached-master", "demo-fallback(timeout)", None, "", "vlm:mock"]:
            sub.parser_provider = provider
            sub.status = "review_needed" if provider == "vlm:mock" else "confirmed"
            db.commit()
            report = client.get(url, headers=t).json()
            assert not report["score_trend"] and not report["module_mastery"]
            plan = client.get(API + f"/students/{st['id']}/plan?subject=physics", headers=t).json()
            assert not plan["route"] and not plan["weak"] and not plan["passed"] and plan["due"] == 0
            dashboard = client.get(API + "/analytics/dashboard?subject=physics", headers=t).json()
            assert not dashboard["class_weak_points"] and not dashboard["matrix"]
        sub.status = "confirmed"
        db.commit()
    assert len(client.get(url, headers=t).json()["score_trend"]) == 1
    assert client.get(API + f"/students/{st['id']}/plan?subject=physics", headers=t).json()["weak"]


def test_review_hints_are_read_only_and_locked_on_confirmation(client, school, monkeypatch):
    t, st, learner, parent = school
    monkeypatch.setattr(get_settings(), "VISION_API_KEY", "mock")
    monkeypatch.setattr(grading_stream, "_parse_or_error", lambda **kw: parsed())
    ev = events(client.post(STREAM, headers=t, data=args(st, False), files=[photo()]))[-1]
    path = API + f"/submissions/{ev['submission_id']}"
    url = path + "/ai-pregrade"
    before = client.get(path, headers=t).json()
    for h in (learner, parent):
        assert client.post(url, headers=h).status_code == 403
    assert client.post(url, headers=t).json()["mode"] == "checklist"
    qid = before["questions"][0]["id"]
    class Fake:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def create(self, **kwargs):
            payload = json.loads(kwargs["messages"][1]["content"])
            assert set(payload[0]) == {"id", "stem", "steps", "answer"}
            body = json.dumps({"items":[{"id":qid, "checks":["部分命中，缺少单位"]}]})
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=body))])
    monkeypatch.setattr(review_hints, "OpenAI", Fake)
    hints = client.post(url + "?mode=model", headers=t).json()["suggestions"]
    assert "缺少单位" in hints[str(qid)][0]
    assert client.get(path, headers=t).json() == before
    with db_session() as db:
        sub = db.get(ExamSubmission, ev["submission_id"])
        sub.status = "confirmed"
        db.commit()
    for mode in ("model", "checklist"):
        assert client.post(url + "?mode=" + mode, headers=t).status_code == 409
    with db_session() as db:
        sub = db.get(ExamSubmission, ev["submission_id"])
        assert sub.status == "confirmed" and sub.total_obtained == 3
        assert db.get(Evidence, qid).hits == before["questions"][0]["rubric"]


def test_bank_search_edit_and_revoke(client, school):
    owner, st, _, _ = school
    t = register(client, "second")
    t["X-Tenant-Id"] = str(st["tenant_id"])
    assignment = dict(account="second", scope="classroom", target_id=st["classroom_id"], subjects=["physics"])
    assert client.put(API + "/assignments", headers=owner, json=assignment).is_success
    url = API + "/my-bank"
    item = dict(stem="求电流", title="A_1%独特", subject="physics", stage="senior")
    result = client.post(url, headers=t, json=item)
    assert result.is_success, result.text
    row = result.json()
    path = url + "/" + str(row["id"])
    with db_session() as db:
        for i in range(125):
            db.add(TeacherQuestionBankItem(tenant_id=st["tenant_id"], created_by=row["created_by"],
                title="A1", stem=f"第{i}题", subject="physics", stage="senior"))
        valid = db.query(KnowledgeNode).filter_by(code="SP-03").one().id
        wrong = db.query(KnowledgeNode).filter_by(code="JP-01").one().id
        db.commit()
    assert client.get(url, headers=t).json()["count"] == 126
    assert len(client.get(url+"?offset=120", headers=t).json()["items"]) == 6
    assert client.get(url, params={"q":"%"}, headers=t).json()["items"][0]["id"] == row["id"]
    assert client.get(url, params={"q":"独特"}, headers=t).json()["count"] == 1
    assert client.put(path, headers=t, json={"node_id":wrong}).status_code == 422
    patch = {"node_id":valid, "title":"物理", "key":"10", "solution":"由欧姆定律"}
    assert client.put(path, headers=t, json=patch).json()["node_code"] == "SP-03"
    assert client.get(url+"?subject=math", headers=t).status_code == 403
    assert client.post(url, headers=t, json={**item, "subject":"math"}).status_code == 403
    assignment["subjects"] = ["math"]
    assert client.put(API + "/assignments", headers=owner, json=assignment).is_success
    assert client.get(url+"?subject=physics", headers=t).status_code == 403
    assert client.put(path, headers=t, json=patch).status_code == 403
    assert client.delete(path, headers=t).status_code == 403
    assert client.delete(path, headers=owner).is_success


def test_school_bank_to_submission_partial_confirmation(client, school):
    teacher, st, learner, _ = school
    with db_session() as db:
        node = db.query(KnowledgeNode).filter_by(stage=st["stage"], subject="physics").first().id
    bank = client.post(API + "/my-bank", headers=teacher, json={
        "stage":st["stage"], "subject":"physics", "node_id":node, "stem":"说明理由", "points":6,
        "key":"由定义可知", "solution":"核对定义", "rubric":[{"name":"论证","points":6,"score":5,"status":"hit"}],
    }).json()
    paper = client.post(API + "/papers",headers=teacher, json={
        "student_id":st["id"],"mode":"single","subject":"physics","count":3,"paper_format":"all_blank"
    }).json()[0]
    url = API + f"/papers/{paper['id']}"
    item = {k:bank[k] for k in ("stem","kind","question_kind","points","choices","key","solution","rubric")}
    item["node"] = node
    resp = client.put(url+"/items",headers=teacher,json={"items":[item,{**item,"stem":"给出推导"}]})
    assert resp.is_success, resp.text
    submitted = client.post(url+"/submit", headers=learner, json={"answers":["第一步","第二步"]})
    assert submitted.is_success,submitted.text
    detail = submitted.json()
    path = API + f"/submissions/{detail['id']}/review"
    first, second = detail["questions"]
    def review(q):
        payload = {**q,"marks":[{"status":"partial","evidence":"缺单位"}]}
        return client.put(path,headers=teacher,json={"confirm_question_ids":[q["id"]],"questions":[payload]}).json()
    one = review(first)
    assert one["status"] == "review_needed" and one["questions"][0]["obtained_score"] == 3
    assert one["questions"][1]["rubric"][0]["status"] == "pending"
    two = review(second)
    assert two["status"] == "confirmed" and two["total_obtained"] == 6


def test_single_upload_hardening_and_cleanup(client, school, monkeypatch, tmp_path):
    teacher, st, _, _ = school
    settings = get_settings()
    root = tmp_path / "single_uploads"
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(root))
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock")
    url = API + "/submissions/upload"
    data = {"student_id": st["id"], "subject": "physics", "title": "单份加固测验"}
    assert client.post(url, headers=teacher, data=data, files=[("files", ("fake.png", b"not-a-png"))]).status_code == 422
    assert not any(p.is_file() for p in root.rglob("*"))
    from app.api import routes as legacy_routes
    monkeypatch.setattr(legacy_routes, "parse_exam_images", lambda **kw: parsed("demo-fallback(mock)"))
    assert client.post(url, headers=teacher, data=data, files=[photo()]).status_code == 502
    assert not any(p.is_file() for p in root.rglob("*"))
    with db_session() as db:
        assert db.query(Exam).count() == db.query(ExamSubmission).count() == 0


def test_open_bank_subject_rbac(client, school):
    owner, st, _, _ = school
    t = register(client, "restricted_ob")
    t["X-Tenant-Id"] = str(st["tenant_id"])
    assignment = dict(account="restricted_ob", scope="classroom", target_id=st["classroom_id"], subjects=["physics"])
    assert client.put(API + "/assignments", headers=owner, json=assignment).is_success
    assert client.get(API + "/open-bank?stage=senior&subject=physics", headers=t).status_code == 200
    assert client.get(API + "/open-bank?stage=senior&subject=math", headers=t).status_code == 403
    assert client.get(API + "/open-bank/junior/JP-08?variant=1", headers=t).status_code == 200
    assert client.get(API + "/open-bank/junior/JC-01?variant=1", headers=t).status_code == 403
    assignment["subjects"] = ["math"]
    assert client.put(API + "/assignments", headers=owner, json=assignment).is_success
    assert client.get(API + "/open-bank?stage=senior&subject=physics", headers=t).status_code == 403
    assert client.get(API + "/open-bank/junior/JP-08?variant=1", headers=t).status_code == 403
    assert client.get(API + "/open-bank?stage=senior&subject=math", headers=t).status_code == 200


@pytest.mark.parametrize("endpoint", [API + "/submissions/upload", STREAM, BATCH])
def test_missing_block_prevents_partial_grades(
    client, school, tmp_path, monkeypatch, endpoint
):
    from app.api import submissions

    t, s, *_ = school
    settings = get_settings()
    root = tmp_path / "uploads"
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(root))
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock")

    def incomplete(**kwargs):
        result = parsed()
        result.failed_blocks = ["第1页第2块（坐标 [1,2,55,120]）"]
        return result

    monkeypatch.setattr(grading_stream, "parse_exam_images", incomplete)
    monkeypatch.setattr(grading_stream, "_parse_or_error", incomplete)
    monkeypatch.setattr(submissions, "_parse_or_error", incomplete)
    res = client.post(
        endpoint, headers=t, data=args(s, endpoint == BATCH), files=[photo()]
    )
    if endpoint in (BATCH, STREAM):
        assert "第1页第2块" in str(events(res)[-1])
    else:
        assert res.status_code == 502 and "第1页第2块" in res.text
    with db_session() as db:
        assert db.query(Exam).count() == db.query(ExamSubmission).count() == 0
    assert not any(p.is_file() for p in root.rglob("*"))
