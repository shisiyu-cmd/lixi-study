"""Regression checks using synthetic answers, scans and isolated tenants."""

import json
import random
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from app.api import grading_stream
from app.models.entities import ExamSubmission
from app.models.learning import Review
from app.services import grading, omr
from app.services.grading_audit import audit_question_record
from app.services.parser import vision_parser as vision
from app.services.question_bank.innovation.math import _inn_sm_open_increasing_fn
from app.services.question_bank.innovation.math_extra import _sm16_open_conic_chord
from PIL import ImageDraw
from test_learning import API, Paper, app, get_db, get_settings, register
from test_learning import school as school  # noqa: PLC0414 - pytest fixture


@pytest.mark.parametrize(
    "kind,key,unit,answer,accepted",
    [
        pytest.param("formula", "x=2", "", "2*x=4", True, id="equivalent-equations"),
        pytest.param(
            "formula", "x=2", "", "(x-2)*(x-3)=0", False, id="extra-positive-root"
        ),
        pytest.param(
            "formula", "x^2-5*x+6=0", "", "x=2", False, id="missing-positive-root"
        ),
        pytest.param("number", "1", "m", "100 cm", True, id="normal-scale"),
        pytest.param("number", "273.15", "K", "0℃", True, id="absolute-temperature"),
        pytest.param("number", "548.3", "K", "2℃", False, id="wrong-temperature"),
        pytest.param(
            "number", "10", "m/s^2", "10 m·s⁻²", True, id="negative-superscript"
        ),
        pytest.param("text", "CO", "", "Co", False, id="chemistry-capitalization"),
        pytest.param(
            "reaction",
            "CH3-CH2-OH+3O2->2CO2+3H2O",
            "",
            "CH3-O-CH3+3O2->2CO2+3H2O",
            False,
            id="different-structural-isomer",
        ),
    ],
)
def test_grade(kind, key, unit, answer, accepted):
    subject = (
        "chemistry"
        if kind in ("reaction", "text")
        else "math"
        if kind == "formula"
        else "physics"
    )
    result = grading.evaluate_score(
        {"key": key, "kind": kind, "unit": unit, "points": 5}, answer, subject=subject
    )
    assert (result["score"] == 5) is accepted, result


@pytest.mark.parametrize(
    "fn,ans,accepted",
    [
        pytest.param(_inn_sm_open_increasing_fn, "2*x+1", True, id="linear-valid"),
        pytest.param(
            _inn_sm_open_increasing_fn, "x^2+8*x+1", False, id="not-globally-increasing"
        ),
        pytest.param(
            _sm16_open_conic_chord, "(x-1)^3", False, id="cubic-is-not-a-line"
        ),
    ],
)
def test_function_family(fn, ans, accepted):
    item = fn(random.Random(1))
    res = grading.evaluate_score(item, ans)
    assert (res["ratio"] == 1) is accepted, res


def test_ocr_answer_instead_of_substring():
    flags = audit_question_record(
        obtained_score=5,
        max_score=5,
        confidence=0.98,
        vlm_answer="2",
        local_ocr_answer="题目 4 求总质量，单位千克。\n答：12",
        question_type="fill",
    )
    assert any(f["code"] == "dual_channel_mismatch" for f in flags), flags


def test_backup_redaction_and_integrity(client, school, tmp_path, monkeypatch):
    teacher, s, _, parent = school
    t2 = register(client, "owner2")
    cid = client.get(API + "/classrooms", headers=t2).json()[0]["id"]
    child = client.post(
        API + "/students", headers=t2, json={"name": "隔离乙", "classroom_id": cid}
    ).json()
    assert client.post(
        API + "/parent/bind", headers=parent, json={"bind_code": child["bind_code"]}
    ).is_success
    assert client.post(
        API + f"/family/corrections/{child['id']}",
        headers=parent,
        json={"name": "仅限乙空间", "student_no": "tenantB-only-019"},
    ).is_success
    assert not client.get(API + "/claims", headers=teacher).json()
    applicant = register(client, "applicant", "parent")
    jc = client.get(
        API + f"/classrooms/{s['classroom_id']}/join-code", headers=teacher
    ).json()["join_code"]
    assert client.post(
        API + "/classrooms/join",
        headers=applicant,
        json={"join_code": jc, "student_name": "合成申请", "student_no": "001"},
    ).is_success
    settings = get_settings()
    monkeypatch.setenv("LIXI_DESKTOP_HOME", str(tmp_path))
    monkeypatch.setattr(
        settings, "DATABASE_URL", "sqlite:///" + (tmp_path / "test.db").as_posix()
    )
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    with closing(sqlite3.connect(tmp_path / "test.db")) as src:
        assert not src.execute("PRAGMA foreign_key_check").fetchall()
    r = client.post(API + "/system/backups", headers=teacher)
    assert r.is_success, r.text[:150]
    bid = r.json()["backup"]["backup_id"]
    verified = client.post(
        API + f"/system/backups/{bid}/verify", headers=teacher
    ).json()["ok"]
    with closing(sqlite3.connect(next((tmp_path / "backups").rglob("*.db")))) as db:
        private_claims = db.execute(
            "SELECT COUNT(*) FROM learning_events WHERE kind='claim' AND data LIKE '%tenantB-only-019%'"
        ).fetchone()[0]
        broken = db.execute("PRAGMA foreign_key_check").fetchall()
    assert (private_claims, broken, verified) == (0, [], True)


def test_workspace_reassignment(client, school):
    from test_targeted_practice import _attempt

    owner, s, u, _ = school
    _attempt(client, owner, s, u, "physics")
    h = register(client, "faculty")
    h["X-Tenant-Id"] = str(s["tenant_id"])
    other = client.post(
        API + "/students",
        headers=owner,
        json={"name": "虚构乙", "classroom_id": s["classroom_id"]},
    ).json()

    def assign(st, subjects):
        res = client.put(
            API + "/assignments",
            headers=owner,
            json={
                "account": "faculty",
                "scope": "student",
                "target_id": st["id"],
                "subjects": subjects,
            },
        )
        assert res.is_success

    assign(s, ["physics"])
    r = client.get(API + "/submissions", headers=h).json()[0]
    q = client.get(API + "/submissions/" + str(r["id"]), headers=h).json()["questions"][
        0
    ]
    exam = r["exam_id"]
    ck = {
        "subject": "physics",
        "stage": s["stage"],
        "title": "待确认",
        "payload": {
            "exam_id": exam,
            "staged": {
                f"{r['id']}:{q['id']}": {"score": 2, "question_no": q["question_no"]}
            },
        },
    }
    assert client.put(
        API + f"/workspace/checkpoints/review_draft/exam-{exam}", headers=h, json=ck
    ).is_success
    task = client.post(
        API + "/tasks",
        headers=h,
        json={
            "task_type": "batch_grading",
            "title": "甲的试卷",
            "subject": "physics",
            "items": [
                {
                    "key": f"st-{s['id']}",
                    "student_id": s["id"],
                    "label": "仅甲.jpg",
                    "status": "failed",
                }
            ],
        },
    )
    assert task.is_success
    tid = task.json()["id"]
    assign(s, [])
    assign(other, ["physics"])
    assert (
        client.get(API + "/submissions/" + str(r["id"]), headers=h).status_code == 403
    )
    assert not client.get(API + "/tasks", headers=h).json()
    assert client.post(API + f"/tasks/{tid}/retry-failed", headers=h).status_code in (
        403,
        404,
    )
    rows = client.get(API + "/workspace/checkpoints", headers=h)
    assert rows.status_code == 403 or not any(
        c["payload"].get("staged") for c in rows.json()
    )


@pytest.mark.parametrize(
    "n,shade,evidence",
    [(6, 0, False), (6, 0, True), (6, 195, False), (41, 0, False)],
    ids=["black-control", "evidence-includes-d", "faint-d", "over-40"],
)
def test_print_and_read(client, school, n, shade, evidence):
    teacher, st, _, _ = school
    task = client.post(
        API + "/papers",
        headers=teacher,
        json={
            "subject": "math",
            "student_id": st["id"],
            "count": 1,
            "paper_format": "all_choice",
        },
    ).json()[0]
    pid = task["id"]
    items = [
        {
            "node": task["items"][0]["node"],
            "kind": "choice",
            "question_kind": "single_choice",
            "choices": ["1", "2", "3", "4"],
            "key": "D",
            "stem": f"第{i + 1}个测试",
            "points": 2,
        }
        for i in range(n)
    ]
    assert client.put(
        API + f"/papers/{pid}/items", headers=teacher, json={"items": items}
    ).is_success
    pdf = client.get(API + f"/papers/{pid}/pdf/card", headers=teacher)
    if n > 40:
        assert pdf.status_code == 422
        return
    assert pdf.is_success
    with closing(app.dependency_overrides[get_db]()) as sess:
        db = next(sess)
        paper = db.get(Paper, pid)
        image = omr.card(paper, st["sid"])
        for i in range(min(n, 40)):
            x, y = omr.centers(i, total=n)[3]
            ImageDraw.Draw(image).ellipse((x - 12, y - 12, x + 12, y + 12), fill=shade)
        buf = BytesIO()
        image.save(buf, format="PNG")
        r = client.post(
            API + "/omr",
            headers=teacher,
            files={"files": ("synthetic.png", buf.getvalue(), "image/png")},
        )
        db.expire_all()
        assert paper.submission_id, r.text
        sub = db.get(ExamSubmission, paper.submission_id)
        if shade:
            assert sub.status == "review_needed"
        elif not evidence:
            assert sub.status == "confirmed"
        if not evidence:
            if shade == 0:
                assert sub.total_obtained == 2 * n
            return
        x_d = omr.centers(0, total=n)[3][0] * 1000 / omr.W
        assert sub.questions[0].evidence.box[2] >= x_d, (
            sub.questions[0].evidence.box,
            x_d,
        )


def test_old_database_has_snapshot(client, tmp_path, monkeypatch):
    from app.core.database import _REVIEW_QUEUE_MIGRATIONS

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "desktop"))
    import server

    folder = tmp_path / "data"
    folder.mkdir(exist_ok=True)
    with (
        closing(sqlite3.connect(tmp_path / "test.db")) as src,
        closing(sqlite3.connect(folder / "study_diag.db")) as db,
    ):
        src.backup(db)
        db.execute("PRAGMA journal_mode=WAL")
        for column in _REVIEW_QUEUE_MIGRATIONS:
            db.execute("ALTER TABLE mistake_review_queue DROP COLUMN " + column)
        db.commit()
    assert server.backup_before_upgrade(tmp_path) is not None


def test_recent_streak_excluded_from_auto_practice_and_retry_scheduling(client, school):
    t, s, u, _p = school
    sid = s["id"]
    node = client.get(API + "/catalog?stage=senior&subject=physics").json()[0]["id"]
    for count, ok in [(4, False), (2, True)]:
        d = client.post(
            API + "/papers",
            headers=t,
            json={
                "student_id": sid,
                "subject": "physics",
                "paper_format": "all_choice",
                "count": count,
                "node_ids": [node],
            },
        ).json()[0]
        answers = [
            it["key"] if ok else ("A" if it["key"] != "A" else "B") for it in d["items"]
        ]
        r = client.post(
            API + f"/papers/{d['id']}/submit", headers=u, json={"answers": answers}
        )
        assert r.is_success, r.text[:150]
        if not ok:
            pid = d["id"]
    rep = client.get(
        API + f"/analytics/students/{sid}?subject=physics", headers=t
    ).json()
    assert not rep["weak_points"] and not rep.get("roi_roadmap")
    assert rep["consolidation_points"][0]["mastery_status"] == "近期连对，待巩固"
    practice = client.get(
        API + f"/students/{sid}/practice-points?subject=physics", headers=t
    ).json()
    assert practice[0]["recently_correct"] and not practice[0]["conquered"]
    personal = client.post(
        API + "/papers",
        headers=t,
        json={
            "classroom_id": s["classroom_id"],
            "mode": "personal",
            "subject": "physics",
            "paper_format": "all_choice",
            "count": 3,
        },
    ).json()
    assert not any(it["code"] == practice[0]["code"] for it in personal[0]["items"])
    with closing(app.dependency_overrides[get_db]()) as sess:
        db = next(sess)
        paper = db.get(Paper, pid)
        sub = db.get(ExamSubmission, paper.submission_id)
        paper.exam.exam_date = date.today() - timedelta(days=4)
        db.commit()
        qids = [q.id for q in sub.questions]
        ans = paper.items[0]["key"]
        for i, (endpoint, body) in enumerate(
            [("retry", {"answer": ans}), ("practice", {"rating": "good"})]
        ):
            r = client.post(
                API + f"/questions/{qids[i]}/{endpoint}", headers=u, json=body
            )
            assert r.is_success, r.text[:200]
            db.expire_all()
            rec = db.get(Review, qids[i])
            assert (
                rec.step == 1
                and rec.stability
                and rec.difficulty
                and rec.last_reviewed == date.today()
            )
            assert rec.due == date.today() + timedelta(days=2)
        for step in range(2, 6):
            rec = db.get(Review, qids[0])
            rec.due = date.today()
            rec.last_reviewed = date.today() - timedelta(days=3)
            db.commit()
            assert client.post(
                API + f"/questions/{qids[0]}/retry", headers=u, json={"answer": ans}
            ).is_success
            db.expire_all()
            assert rec.step == step and rec.due > date.today()
        assert client.post(
            API + f"/questions/{qids[0]}/retry",
            headers=u,
            json={"answer": "A" if ans != "A" else "B"},
        ).is_success
        db.expire_all()
        assert (
            rec.lapses == 1
            and rec.step == 0
            and rec.due == date.today() + timedelta(days=1)
        )


def test_step_photo(client, school, tmp_path, monkeypatch):
    from types import SimpleNamespace as NS

    import openai
    from app.services import ai_providers
    from PIL import Image

    t, s, u, _p = school
    pid = client.post(
        API + "/papers",
        headers=t,
        json={
            "student_id": s["id"],
            "subject": "physics",
            "paper_format": "all_essay",
            "count": 1,
        },
    ).json()[0]["id"]
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path / "test_uploads"))
    b = BytesIO()
    Image.new("RGB", (420, 350), "white").save(b, format="JPEG")

    class Model:
        def __init__(self, **kw):
            self.chat = NS(
                completions=NS(
                    create=lambda **kw: NS(
                        choices=[NS(message=NS(content='{"hits":[]}'))]
                    )
                )
            )

    monkeypatch.setattr(openai, "OpenAI", Model)
    for key in ["", "localstub"]:
        monkeypatch.setattr(
            ai_providers,
            "resolve_provider_runtime",
            lambda key=key, **k: ("stub", "http://127.0.0.1:1", key, "stub"),
        )
        r = client.post(
            API + f"/papers/{pid}/grade-step-photo",
            headers=u,
            data={"item_index": "0"},
            files={"file": ("synthetic.jpg", b.getvalue(), "image/jpeg")},
        )
        assert r.is_success, r.text[:150]
        result = r.json()
        assert not result["auto_graded"] and result["earned_score"] is None
    assert not any(p.is_file() for p in (tmp_path / "test_uploads").rglob("*"))


def test_partial(monkeypatch, tmp_path):
    from PIL import Image

    path = tmp_path / "synthetic.jpg"
    Image.new("RGB", (400, 600), "white").save(path)
    monkeypatch.setattr(
        vision,
        "detect_question_regions_file",
        lambda *a, **k: [
            {"box": [20, 20, 980, 490], "order": 1},
            {"box": [20, 520, 980, 980], "order": 2},
        ],
    )
    monkeypatch.setattr(vision, "recognize_crop_local", lambda *a, **k: None)

    class Stub:
        def __init__(self, **kw):
            self.chat = NS(completions=NS(create=self.create))

        def create(self, **kw):
            prompt = kw["messages"][0]["content"][0]["text"]
            if "第 2 个版面题块" in prompt:
                raise TimeoutError("synthetic timeout")
            question = {
                "question_no": "1",
                "question_type": "choice",
                "stem_latex": "第一道题",
                "knowledge_codes": ["SM-01"],
                "student_answer_summary": "A",
                "max_score": 5,
                "red_score": 5,
                "confidence": 0.98,
            }
            return NS(
                choices=[NS(message=NS(content=json.dumps({"question": question})))]
            )

    monkeypatch.setattr(vision, "OpenAI", Stub)
    report = vision._parse_exam_two_stage(
        [path],
        "senior",
        "math",
        [NS(code="SM-01", name="集合", module="集合")],
        "合成试卷",
        10,
        "stub",
        "http://127.0.0.1:1",
        "stub",
    )
    assert report.needs_review and report.total_max == 10 and report.failed_blocks
    from fastapi import HTTPException

    with pytest.raises(HTTPException, match="未能识别"):
        grading_stream.require_complete_scan(report, False)


def test_class_groups(client, school, monkeypatch):
    t, s, _u, _p = school
    s2 = client.post(
        API + "/students",
        headers=t,
        json={"name": "同班乙", "classroom_id": s["classroom_id"]},
    ).json()
    queue = iter(["ok", "timeout", "duplicate"])

    def analyze(**kw):
        case = next(queue)
        if case == "timeout":
            raise TimeoutError("simulated")
        q = vision._raw_question_to_parsed(
            {
                "question_no": "1",
                "question_type": "fill",
                "stem_latex": "已知一物体从静止开始做匀加速直线运动，求2秒后的速度。",
                "knowledge_codes": ["SP-01"] * (2 if case == "duplicate" else 1),
                "max_score": 5,
                "red_score": 3,
                "confidence": 0.95,
            },
            1,
            {"SP-01"},
            1,
            None,
            None,
        )
        assert q.knowledge_codes == ["SP-01"]
        return vision.ParsedExamResult(3, 5, "synthetic", "demo-mode", [q], True)

    monkeypatch.setattr(grading_stream, "parse_exam_images", analyze)

    ids = [s["id"], s2["id"]]
    items = [{"key": f"st-{i}", "student_id": i} for i in ids]
    create = client.post(
        API + "/tasks",
        headers=t,
        json={
            "task_type": "batch_grading",
            "title": "测试补传",
            "subject": "physics",
            "items": items,
        },
    )
    assert create.is_success, create.text
    tid = create.json()["id"]

    def batch(targets, retry=True):
        form = {
            "subject": "physics",
            "student_ids": json.dumps(targets),
            "title": "重新提交" if retry else "原批次",
            "total_score": "5",
            "demo_mode": "true",
        }
        form["retry_task_id" if retry else "batch_task_id"] = str(tid)
        return client.post(API + "/submissions/batch-free", headers=t, data=form)

    result = batch(ids, False)
    assert result.is_success, result.text
    status = client.get(API + "/tasks", headers=t).json()[0]
    assert [it["status"] for it in status["items"]] == ["succeeded", "failed"], (
        result.text
    )
    assert (
        client.put(API + f"/tasks/{tid}", headers=t, json={"items": items}).status_code
        == 409
    )
    for _ in range(2):
        retried = client.post(API + f"/tasks/{tid}/retry-failed", headers=t)
        assert retried.is_success, retried.text
        assert retried.json()["retried_keys"] == [items[1]["key"]]
    assert batch(ids).status_code == 409
    assert batch(ids[1:], False).status_code == 409
    result = batch(ids[1:])
    assert result.is_success, result.text
    assert batch(ids[1:]).status_code == 409
    status = client.get(API + "/tasks", headers=t).json()[0]
    assert status["status"] == "succeeded", result.text
    with closing(app.dependency_overrides[get_db]()) as sess:
        db = next(sess)
        rows = db.query(ExamSubmission).order_by(ExamSubmission.id).all()
        assert [sub.student_id for sub in rows] == ids
        assert len({sub.exam_id for sub in rows}) == 1
        assert rows[1].exam.title == "原批次"
        assert [it["submission_id"] for it in status["items"]] == [
            sub.id for sub in rows
        ]


def test_cancelled_denominator_is_not_an_equivalence_proof():
    result = grading.evaluate_score(
        {"kind": "formula", "key": "x=2"}, "(x-2)^2/(x-2)=0", subject="math"
    )
    assert not result["correct"] and result["needs_review"]
    item = _inn_sm_open_increasing_fn(random.Random(1))
    assert not grading.evaluate_score(item, "(2*x+1)*(x-1)/(x-1)")["correct"]


def test_two_column_mixed_multi_choice_and_faint_evidence():
    import numpy as np

    items = [{"choices": ["A", "B", "C", "D"], "question_kind": "multi_choice"}] * 25
    assert omr.supports_card(items)
    image = omr.card(NS(id=1, items=items, token="sample"), "synthetic")
    blank, conf = omr.read_bubbles(np.array(image), total=len(items))
    assert not any(blank) and max(conf) < 0.8
    for i in range(25):
        for j in (1, 3):
            x, y = omr.centers(i, total=25)[j]
            ImageDraw.Draw(image).ellipse(
                (x - 12, y - 12, x + 12, y + 12), fill=195 if i == 24 and j == 3 else 0
            )
    answers, confidence = omr.read_bubbles(
        np.array(image), total=25, multi_choice_indices=set(range(25))
    )
    assert answers[:24] == ["BD"] * 24 and min(confidence[:24]) > 0.95
    assert confidence[-1] < 0.8


def test_scan_page_limit_and_invalid_outputs(tmp_path):
    from fastapi import HTTPException
    from PIL import Image

    src = tmp_path / "seven.pdf"
    page = Image.new("RGB", (160, 200), "white")
    page.save(src, format="PDF", save_all=True, append_images=[page] * 6)
    with pytest.raises(vision.PageLimitError):
        vision.preprocess_uploaded_files([src], tmp_path / "pages")
    assert not list((tmp_path / "pages").glob("*.jpg"))
    for provider, rows in [
        ("vlm", []),
        ("seed-demo", [object()]),
        ("demo-mode", [object()]),
    ]:
        with pytest.raises(HTTPException, match="未获得有效识别结果"):
            grading_stream.require_complete_scan(
                NS(parser_provider=provider, questions=rows)
            )
