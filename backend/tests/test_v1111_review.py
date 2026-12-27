"""Regression tests for mobile review, publication and permission boundaries."""
from types import SimpleNamespace as NS
import json

from tests.test_v118_audit_fixes import API, _setup_teacher, _create_student_with_family
from tests.test_v119_reliability_fixes import _fresh_img, _issue_agent_token


def users(client, tag):
    reg, teacher = _setup_teacher(client, tag)
    student, child, parent = _create_student_with_family(client, teacher, reg["classroom_id"])
    return teacher, student["id"], child, parent


def test_withdraw_stops_original_access_and_pending_job(client):
    teacher, sid, child, parent = users(client, "withdraw")
    agent = _issue_agent_token(client, teacher, subjects=["physics"])
    assert client.put(API + "/agent-bridge/config", headers=teacher,
                      json=dict(ai_execution_mode="agent_first", preferred_agent="gemini")).is_success
    root = API + "/submissions"
    doc = client.post(root + "/upload", headers=teacher, files=[("files", _fresh_img())],
                      data=dict(student_id=sid, subject="physics", title="撤回样本", total_score=100)).json()
    path = root + "/" + str(doc["id"])
    transition = dict(reason="学生选错", expected_review_version=doc["review_version"])
    assert doc["status"] == "pending_agent"
    job = client.get(API + "/agent-bridge/jobs", headers=teacher).json()[0]
    for actor in (child, parent):
        assert client.get(path + "/pages/0", headers=actor).status_code == 200
        assert client.post(path + "/transition/withdraw", headers=actor, json=transition).status_code == 403
    assert client.post(path + "/transition/withdraw", headers=teacher, json=transition).is_success
    for actor in (child, parent):
        assert client.get(path + "/pages/0", headers=actor).status_code == 404
        assert client.get(path, headers=actor).status_code == 404
        assert client.get(root + "?student_id=" + str(sid), headers=actor).json() == []
        assert client.get(API + "/account/export", headers=actor).json()["submissions"] == []
    assert client.post(f"{API}/agent-bridge/jobs/{job['id']}/claim", headers=agent, json={}).status_code in (403, 404, 409)


def test_review_conflict_confirmation_and_reopen(client):
    teacher, sid, child, _ = users(client, "score-version")
    root = API + "/submissions"
    d = client.post(root + "/upload", headers=teacher,
                    data=dict(student_id=sid, subject="physics", title="复核测试", demo_mode=True)).json()
    path = root + "/" + str(d["id"])

    def review(data, confirm=True):
        return client.put(path + "/review", headers=teacher, json=dict(
            questions=data["questions"], expected_review_version=data["review_version"], confirm=confirm,
        ))

    draft = review(d, False).json()
    assert review(d).status_code == 409
    confirmed = review(draft).json()
    assert confirmed["status"] == "confirmed"
    assert review(confirmed, False).status_code == 409
    extra = dict(question_no="补", stem_latex="测试题", max_score=5, obtained_score=2)
    assert client.post(path + "/questions", headers=teacher, json=extra).status_code == 409
    reopen = dict(reason="核对原本", expected_review_version=confirmed["review_version"])
    assert client.post(path + "/transition/reopen", headers=child, json=reopen).status_code == 403
    assert client.post(path + "/transition/reopen", headers=teacher, json=reopen).is_success
    before = client.get(path, headers=teacher).json()
    qid = before["questions"][0]["id"]
    assert client.post(f"{API}/questions/{qid}/appeal", headers=child, json={"reason": "请复核计分"}).is_success
    assert review(before).status_code == 409
    fresh = client.get(path, headers=teacher).json()
    assert fresh["questions"][0]["appeal_id"]
    assert review(fresh).json()["status"] == "confirmed"


def test_direct_model_cannot_replace_published_item_before_approval(client, monkeypatch):
    teacher, sid, child, parent = users(client, "direct-safe")
    doc = client.post(API + "/papers", headers=teacher, json=dict(
        student_id=sid, subject="physics", count=5, mode="single", target=80,
        paper_format="all_choice", use_open_bank=False,
    )).json()[0]
    url = API + "/papers/" + str(doc["id"])
    wrong = dict(stem="某物体匀速直线运动，每秒2米，运动3秒，求位移大小（米）。",
                 answer="5", verify_expr="2+3", distractors=["6", "8", "10"], unit="",
                 solution="根据速度和时间，计算得到2+3=5米。")
    monkeypatch.setattr("app.services.ai_providers.resolve_provider_runtime",
                        lambda **kw: ("mock", "http://127.0.0.1:1", "mock", "fake"))
    response = NS(choices=[NS(message=NS(content=json.dumps(wrong, ensure_ascii=False)))])
    monkeypatch.setattr("app.services.ai_variant.OpenAI",
                        lambda **kw: NS(chat=NS(completions=NS(create=lambda **kw: response))))
    result = client.post(url + "/items/0/replace", headers=teacher,
                         json=dict(mode="ai_variant", expected_revision=doc["revision"])).json()
    assert result["items"] == doc["items"]
    job = result["pending_variant_id"]
    assert client.get(API + "/agent-bridge/approvals", headers=teacher).json()["total"] == 1
    for actor in (child, parent):
        assert client.get(url, headers=actor).json()["items"][0]["stem"] != wrong["stem"]
    edited = client.put(url + "/items", headers=teacher, json=dict(
        expected_revision=doc["revision"], order=[1, 0, 2, 3, 4],
    )).json()
    approve = f"{API}/agent-bridge/jobs/{job}/approve"
    for rev in (doc["revision"], edited["revision"]):
        assert client.post(approve, headers=teacher, json=dict(expected_revision=rev)).status_code == 409
    assert client.get(url, headers=teacher).json()["items"] == edited["items"]
    assert client.get(API + "/agent-bridge/approvals", headers=teacher).json()["total"] == 0


def test_hidden_item_has_no_verification_or_approval_metadata():
    from app.api.paper_helpers import _public_item
    private = dict(key="A", verify_expr="2*3", approved_by=88, approved_at="now", answer_value="6",
                   arithmetic_verified=True, teacher_approved=True, solution="6", rubric=["6"])
    test = dict(stem="题干", sub_questions=[dict(label="(1)", prompt="求位移", **private)], **private)
    assert _public_item(test, False) == dict(stem="题干", sub_questions=[dict(label="(1)", prompt="求位移")])
    assert _public_item(test, True)["key"] == "A"


def test_declared_score_wins_even_when_vision_returns_a_short_paper(client, monkeypatch):
    from app.services.parser.vision_parser import ParsedQuestion, ParsedExamResult

    teacher, sid, _, _ = users(client, "short-score")
    runtime = ("mock", "http://127.0.0.1:1", "mock", "mock")
    monkeypatch.setattr("app.api.submissions.resolve_provider_runtime", lambda **kw: runtime)
    question = ParsedQuestion(1, "1", "calculation", "求速度", None, "计算", 5, 3, False,
                              "计算", "请核对单位", 0.65, ["SP-01"], [], 1, None)
    monkeypatch.setattr("app.api.routes.parse_exam_images",
                        lambda **kw: ParsedExamResult(3, 5, "模拟解析", "vlm:test", [question], True))
    root = API + "/submissions"
    response = client.post(root + "/upload", headers=teacher, files=[("files", _fresh_img())],
                           data=dict(student_id=sid, subject="physics", title="原卷100分", total_score=100))
    assert response.is_success, response.text
    doc = response.json()
    assert (doc["exam_total_max"], doc["total_max"], doc["parsed_max"], doc["score_gap"]) == (100, 100, 5, 95)
    assert client.put(f"{root}/{doc['id']}/review", headers=teacher,
                      json=dict(questions=doc["questions"], confirm=True)).status_code == 409


def test_independent_batch_candidates_survive_prior_approval(client):
    teacher, _, _, _ = users(client, "batch-slots")
    agent = _issue_agent_token(client, teacher, subjects=["physics"])
    bridge = API + "/agent-bridge"
    client.put(bridge + "/config", headers=teacher, json=dict(ai_execution_mode="agent_only", preferred_agent="gemini"))
    doc = client.post(API + "/paper-drafts", headers=teacher, json=dict(
        stage="senior", subject="physics", count=5, target=80, paper_format="all_choice",
        use_open_bank=False, use_ai_variants=True,
    )).json()
    first, second = doc["queued_agent_jobs"][:2]
    for j, stem, expr in (
        (first, "匀速直线运动的物体在每秒2米的速度下运动3秒，求位移大小（米）。", "2*3"),
        (second, "小车从每秒2米加速到每秒8米，求速度的变化量（米每秒）。", "8-2"),
    ):
        path = bridge + "/jobs/" + str(j["id"])
        assert client.post(path + "/claim", headers=agent, json={}).is_success
        result = client.post(path + "/submit", headers=agent, json=dict(
            stem=stem, choices=["5", "6", "8", "10"], key="B", answer_value="6",
            solution=f"代入题中所给数据，得到 {expr}=6。", verify_expr=expr,
        ))
        assert result.is_success, result.text
        approved = client.post(path + "/approve", headers=teacher, json=dict(expected_revision=doc["revision"]))
        assert approved.is_success, approved.text
        doc = approved.json()["paper"]
        assert doc["items"][j["slot_index"]]["stem"] == stem
    assert doc["items"][first["slot_index"]]["teacher_approved"] is True
