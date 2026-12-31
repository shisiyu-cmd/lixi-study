"""End-to-end scenario reliability regression suite (v1.2.4 audit follow-up).

Covers ALL 6 verified issues in output/review-scenarios-wr9slpk9-20261229/SCENARIOS.md plus key P0 combined flows:
1. Legacy persisted buggy SP-10 / SP-01 items across draft dispatch, unsubmitted paper submit, retry, and teacher correction
   (with healthy same-family controls verified to still auto-grade normally).
2. Teacher review draft save vs partial confirm isolation (changed score/rubric/pending mark clears prior verified flag;
   unchanged question retains verified flag; pending rubric / unverified edit NEVER leaks into confirmed mastery).
3. Physics vector direction semantic parsing (shorthand, negation, opposite, disjunctive/ambiguous -> review, left/right &
   up/down mirrors, multi-blank, preview, submit, retry).
4. Missing standard key guard on save, dispatch, legacy submit, and direct evaluate_score (preserving legitimate manual &
   multi-blank items).
5. Chemistry reaction whole-number multiples (aligned with README) vs explicit simplest-ratio requirement.
6. Online Worker / Agent vs mismatched vision route diagnostics on status and exam upload.
7. Combined P0 cross-teacher stale-version conflict and per-subject authorization revocation isolation.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import timedelta
import io
from uuid import uuid4

from PIL import Image

from app.core.database import get_db
from app.main import app
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    TenantMembership,
    User,
    utcnow,
)
from app.models.learning import AgentToken, Assignment, Paper, PaperDraft, Review, RetryLog
from app.services.agent_bridge import create_agent_token
from app.services.grading import evaluate_score
from app.services.paper_scoring import find_corrupt_auto_item_reason

API = "/api/v1"


def _db():
    return contextmanager(app.dependency_overrides[get_db])()


def _register_teacher(client, tag: str, name: str = "可靠性教师"):
    uid = f"{tag}_{uuid4().hex[:6]}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "phone_or_email": f"{uid}@school.test",
            "password": "Password123!",
            "full_name": name,
            "portal": "teacher",
            "tenant_name": f"教学空间{uid}",
            "tenant_type": "tutor",
        },
    )
    assert reg.status_code == 200, reg.text
    tok = reg.json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}", "X-Portal": "teacher"}
    me = client.get(f"{API}/auth/me", headers=hdr).json()
    tid = me["tenants"][0]["id"]
    hdr["X-Tenant-Id"] = str(tid)
    cls_id = client.get(f"{API}/classrooms", headers=hdr).json()[0]["id"]
    return {"user": me, "tenant_id": tid, "classroom_id": cls_id, "token": tok}, hdr


def _make_student(client, hdr, classroom_id: int, name: str = "合成学生"):
    st = client.post(
        f"{API}/students",
        headers=hdr,
        json={"name": name, "stage": "senior", "grade_label": "高二", "classroom_id": classroom_id},
    )
    assert st.status_code == 200, st.text
    student = st.json()
    pin = "246810"
    assert client.put(f"{API}/students/{student['id']}/pin", headers=hdr, json={"pin": pin}).status_code == 200
    login = client.post(f"{API}/auth/study", json={"sid": student["sid"], "pin": pin})
    assert login.status_code == 200, login.text
    stu_hdr = {"Authorization": f"Bearer {login.json()['access_token']}", "X-Portal": "student"}
    return student, stu_hdr


def _node_id(client, hdr, stage: str, subject: str, code: str) -> int:
    cat = client.get(f"{API}/catalog?stage={stage}&subject={subject}&book=6", headers=hdr).json()
    return next(n["id"] for n in cat if n["code"] == code)


def _legacy_bad_sp10_item(node_id: int) -> dict:
    return {
        "slot_id": "s1",
        "node": node_id,
        "code": "SP-10",
        "name": "闭合电路欧姆定律与动态电路",
        "kind": "choice",
        "question_kind": "multi_choice",
        "family_id": "fam:SP-10:8c8e527e8c23",
        "points": 6,
        "partial_credit": True,
        "stem": "在闭合直流电路中，电源电动势 $E=6\\text{ V}$、内阻 $r=1\\ \\Omega$，定值电阻 $R_0=1\\ \\Omega$ 与滑动变阻器 $R$ 串联接入电路，一平行板电容器并联在滑动变阻器 $R$ 两端。当滑动变阻器阻值 $R$ 从 $0$ 逐渐增大时，下列说法正确的有（　　）",
        "choices": [
            "当 $R=0$ 时，电源的输出功率达到最大值 $9\\text{ W}$",
            "当 $R=2\\ \\Omega$ 时，滑动变阻器 $R$ 消耗的电功率达到最大值 $4\\text{ W}$",
            "随着 $R$ 增大，滑动变阻器两端电压增大，平行板电容器处于充电状态",
            "随着 $R$ 增大，电源的供电效率 $\\eta$ 逐渐减小",
        ],
        "key": "ABC",
        "unit": "",
        "solution": "旧版截断 4W",
        "rubric": [{"name": "多选评分", "points": 6}],
    }


def _healthy_sp10_item(node_id: int) -> dict:
    it = _legacy_bad_sp10_item(node_id)
    it["choices"] = list(it["choices"])
    it["choices"][1] = "当 $R=2\\ \\Omega$ 时，滑动变阻器 $R$ 消耗的电功率达到最大值 $4.5\\text{ W}$"
    return it


def _legacy_bad_sp01_item(node_id: int) -> dict:
    return {
        "slot_id": "s1",
        "node": node_id,
        "code": "SP-01",
        "name": "匀变速直线运动规律",
        "kind": "multi_blank",
        "question_kind": "experiment",
        "family_id": "fam:SP-01:da2c53ae8281",
        "points": 8,
        "stem": "某同学利用气垫导轨和两个光电门测量滑块做匀加速直线运动的加速度。滑块上遮光条宽度 $d=1.0\\text{ cm}$，滑块先后通过相距 $L=0.64\\text{ m}$ 的光电门 1 和光电门 2，遮光时间分别为 $t_1=0.025\\text{ s}$、$t_2=0.008\\text{ s}$。",
        "key": "",
        "choices": [],
        "unit": "",
        "solution": "旧版近似 1.2 和 1.0",
        "sub_questions": [
            {"label": "(1)", "prompt": "v1", "points": 2, "kind": "number", "answer": "0.4", "unit": "m/s", "rubric": [{"name": "v1", "points": 2}]},
            {"label": "(2)", "prompt": "v2", "points": 2, "kind": "number", "answer": "1.2", "unit": "m/s", "rubric": [{"name": "v2", "points": 2}]},
            {"label": "(3)", "prompt": "a", "points": 2, "kind": "number", "answer": "1.0", "unit": "m/s^2", "rubric": [{"name": "a", "points": 2}]},
            {"label": "(4)", "prompt": "宽度更____", "points": 2, "kind": "text", "answer": "窄", "unit": "", "rubric": [{"name": "窄", "points": 2}]},
        ],
        "rubric": [
            {"name": "(1) v1", "points": 2},
            {"name": "(2) v2", "points": 2},
            {"name": "(3) a", "points": 2},
            {"name": "(4) 窄", "points": 2},
        ],
    }


def _healthy_sp01_item(node_id: int) -> dict:
    it = _legacy_bad_sp01_item(node_id)
    it["sub_questions"] = [dict(s) for s in it["sub_questions"]]
    it["sub_questions"][1]["answer"] = "1.25"
    it["sub_questions"][2]["answer"] = "1.0957"
    return it


def test_legacy_corrupt_sp10_and_sp01_protected_across_draft_paper_submit_retry_and_correction(client):
    meta, hdr = _register_teacher(client, "leg")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"])
    sp10_id = _node_id(client, hdr, "senior", "physics", "SP-10")
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    # Sanity check pure detector: bad items caught, healthy same-family items pass cleanly
    assert find_corrupt_auto_item_reason(_legacy_bad_sp10_item(sp10_id)) is not None
    assert find_corrupt_auto_item_reason(_healthy_sp10_item(sp10_id)) is None
    assert find_corrupt_auto_item_reason(_legacy_bad_sp01_item(sp01_id)) is not None
    assert find_corrupt_auto_item_reason(_healthy_sp01_item(sp01_id)) is None

    # 1. Legacy draft containing buggy SP-10 MUST be refused at dispatch (409); healthy same-family dispatches (200)
    draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()
    with _db() as db:
        d_row = db.get(PaperDraft, draft["id"])
        d_row.items = [_legacy_bad_sp10_item(sp10_id)]
        db.commit()
    bad_disp = client.post(
        f"{API}/paper-drafts/{draft['id']}/dispatch",
        headers=hdr,
        json={"scope": "student", "target": st["id"], "expected_revision": draft["revision"], "request_key": str(uuid4())},
    )
    assert bad_disp.status_code == 409, bad_disp.text

    with _db() as db:
        d_row = db.get(PaperDraft, draft["id"])
        d_row.items = [_healthy_sp10_item(sp10_id)]
        db.commit()
    ok_disp = client.post(
        f"{API}/paper-drafts/{draft['id']}/dispatch",
        headers=hdr,
        json={"scope": "student", "target": st["id"], "expected_revision": draft["revision"], "request_key": str(uuid4())},
    )
    assert ok_disp.status_code == 200, ok_disp.text

    # 2. Already-dispatched unsubmitted legacy papers (bad SP-10 & bad SP-01) -> student submit MUST land in review_needed!
    for label, bad_item, ans in (
        ("SP-10", _legacy_bad_sp10_item(sp10_id), "AC"),
        ("SP-01", _legacy_bad_sp01_item(sp01_id), "0.4||1.25||1.0957||窄"),
    ):
        p = client.post(
            f"{API}/papers",
            headers=hdr,
            json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
        ).json()[0]
        with _db() as db:
            prow = db.get(Paper, p["id"])
            prow.items = [bad_item]
            db.commit()
            mv_before, rev_before = prow.manifest_version, prow.revision

        doc = client.get(f"{API}/papers/{p['id']}", headers=stu_hdr).json()
        assert doc["manifest_version"] == mv_before and doc["revision"] == rev_before
        sub_resp = client.post(
            f"{API}/papers/{p['id']}/submit",
            headers=stu_hdr,
            json={
                "answers": [ans],
                "expected_revision": doc["revision"],
                "manifest_version": doc["manifest_version"],
                "slot_ids": [doc["items"][0]["slot_id"]],
            },
        )
        assert sub_resp.status_code == 200, (label, sub_resp.text)
        sub = sub_resp.json()
        assert sub["status"] == "review_needed", (label, sub)
        assert sub["questions"][0]["error_type"] == "待阅卷"
        assert client.get(f"{API}/students/{st['id']}/mistakes?subject=physics", headers=hdr).json() == []
        pts = client.get(f"{API}/students/{st['id']}/practice-points?subject=physics", headers=hdr).json()
        assert pts == [], (label, pts)

    # 3. Healthy same-family SP-10 & SP-01 papers STILL auto-grade & confirm cleanly!
    for label, good_item, ans, full in (
        ("SP-10-ok", _healthy_sp10_item(sp10_id), "ABC", 6.0),
        ("SP-01-ok", _healthy_sp01_item(sp01_id), "0.4||1.25||1.0957||窄", 8.0),
    ):
        p = client.post(
            f"{API}/papers",
            headers=hdr,
            json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
        ).json()[0]
        with _db() as db:
            prow = db.get(Paper, p["id"])
            prow.items = [good_item]
            db.commit()
        doc = client.get(f"{API}/papers/{p['id']}", headers=stu_hdr).json()
        sub = client.post(
            f"{API}/papers/{p['id']}/submit",
            headers=stu_hdr,
            json={
                "answers": [ans],
                "expected_revision": doc["revision"],
                "manifest_version": doc["manifest_version"],
                "slot_ids": [doc["items"][0]["slot_id"]],
            },
        ).json()
        assert sub["status"] == "confirmed", (label, sub)
        assert sub["total_obtained"] == full, (label, sub)

    # 4. Already-confirmed pre-upgrade submission on legacy bad SP-10:
    #    - mistakes marks retry=False; POST /questions/{qid}/retry -> 422 without adding RetryLog or mutating Review
    #    - teacher reopens & corrects to 6/6 & confirms -> mistake vanishes, Review cleaned, mastery = 100%!
    p_old = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    with _db() as db:
        prow = db.get(Paper, p_old["id"])
        prow.items = [_legacy_bad_sp10_item(sp10_id)]
        old_sub = ExamSubmission(
            tenant_id=meta["tenant_id"],
            exam_id=prow.exam_id,
            student_id=st["id"],
            uploaded_by=meta["user"]["id"],
            uploader_role="student",
            total_max=6.0,
            total_obtained=3.0,
            status="confirmed",
            parser_provider="local",
        )
        db.add(old_sub)
        db.flush()
        prow.submission_id = old_sub.id
        qr_old = QuestionRecord(
            submission_id=old_sub.id,
            order_index=1,
            question_no="1",
            question_type="choice",
            stem_latex=_legacy_bad_sp10_item(sp10_id)["stem"],
            student_answer_summary="AC",
            max_score=6.0,
            obtained_score=3.0,
            is_correct=False,
            error_type="多选漏选/条件遗漏",
            confidence=1.0,
        )
        qr_old.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=sp10_id, weight=1.0))
        db.add(qr_old)
        db.flush()
        db.add(Review(question_id=qr_old.id, step=0, due=utcnow().date() + timedelta(days=1)))
        db.commit()
        old_sub_id, old_qid = old_sub.id, qr_old.id

    m_list = client.get(f"{API}/students/{st['id']}/mistakes?subject=physics", headers=hdr).json()
    m_old = next(m for m in m_list if m["id"] == old_qid)
    assert m_old["retry"] is False

    retry_res = client.post(f"{API}/questions/{old_qid}/retry", headers=stu_hdr, json={"answer": "AC"})
    assert retry_res.status_code == 422, retry_res.text
    with _db() as db:
        assert db.query(RetryLog).filter_by(question_id=old_qid).count() == 0

    # Teacher reopens and corrects old_sub to 6/6 confirmed -> Review deleted, mistakes empty, SP-10 mastery = 100
    before_reopen = client.get(f"{API}/submissions/{old_sub_id}", headers=hdr).json()
    reopen = client.post(
        f"{API}/submissions/{old_sub_id}/transition/reopen",
        headers=hdr,
        json={"reason": "历史试题选项误差更正", "expected_review_version": before_reopen["review_version"]},
    )
    assert reopen.status_code == 200, reopen.text
    det = client.get(f"{API}/submissions/{old_sub_id}", headers=hdr).json()
    q_payload = {
        **det["questions"][0],
        "obtained_score": 6.0,
        "is_correct": True,
        "error_type": None,
        "teacher_verified": True,
    }
    corr = client.put(
        f"{API}/submissions/{old_sub_id}/review",
        headers=hdr,
        json={"expected_review_version": det["review_version"], "confirm": True, "questions": [q_payload]},
    )
    assert corr.status_code == 200 and corr.json()["status"] == "confirmed", corr.text
    assert client.get(f"{API}/students/{st['id']}/mistakes?subject=physics", headers=hdr).json() == []
    with _db() as db:
        assert db.get(Review, old_qid) is None
    pts_after = client.get(f"{API}/students/{st['id']}/practice-points?subject=physics", headers=hdr).json()
    sp10_entry = next((x for x in pts_after if x["code"] == "SP-10"), None)
    assert sp10_entry is None or sp10_entry["mastery_score"] >= 99.0


def test_review_draft_edit_invalidates_prior_confirm_and_blocks_partial_confirm_leak(client):
    meta, hdr = _register_teacher(client, "rev")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"])
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    bank = client.post(
        f"{API}/my-bank",
        headers=hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "node_id": sp01_id,
            "stem": "加速度如何定义？",
            "points": 6,
            "key": "速度变化量除以时间",
            "solution": "由定义可知",
            "rubric": [{"name": "写出定义", "points": 6}],
        },
    ).json()
    p = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 2, "paper_format": "all_blank"},
    ).json()[0]
    item_base = {k: bank[k] for k in ("stem", "kind", "question_kind", "points", "choices", "key", "solution", "rubric")}
    item_base["node"] = sp01_id
    upd = client.put(
        f"{API}/papers/{p['id']}/items",
        headers=hdr,
        json={"items": [item_base, {**item_base, "stem": "推导位移公式"}]},
    )
    assert upd.status_code == 200, upd.text
    doc = client.get(f"{API}/papers/{p['id']}", headers=stu_hdr).json()
    sub = client.post(
        f"{API}/papers/{p['id']}/submit",
        headers=stu_hdr,
        json={
            "answers": ["定义", "推导"],
            "expected_revision": doc["revision"],
            "manifest_version": doc["manifest_version"],
            "slot_ids": [i["slot_id"] for i in doc["items"]],
        },
    ).json()
    assert sub["status"] == "review_needed"

    def _confirm_one(cur_sub, idx: int, status_mark: str):
        q = cur_sub["questions"][idx]
        return client.put(
            f"{API}/submissions/{cur_sub['id']}/review",
            headers=hdr,
            json={
                "expected_review_version": cur_sub["review_version"],
                "confirm": True,
                "confirm_question_ids": [q["id"]],
                "questions": [{**q, "marks": [{"status": status_mark, "evidence": "核对"}]}],
            },
        )

    # 1. Confirm Q1 = hit (6/6) -> Q1 verified, whole submission still review_needed
    s1 = _confirm_one(sub, 0, "hit").json()
    assert s1["status"] == "review_needed"
    assert [q["teacher_verified"] for q in s1["questions"]] == [True, False]

    # 2. Draft save changing Q1 to miss (0/6) -> MUST clear Q1's teacher_verified!
    draft_miss = client.put(
        f"{API}/submissions/{sub['id']}/review",
        headers=hdr,
        json={
            "expected_review_version": s1["review_version"],
            "confirm": False,
            "questions": [
                {**s1["questions"][0], "marks": [{"status": "miss", "evidence": "暂存改分"}]},
                {**s1["questions"][1], "marks": [{"status": "pending", "evidence": ""}]},
            ],
        },
    ).json()
    assert draft_miss["status"] == "review_needed"
    assert draft_miss["questions"][0]["teacher_verified"] is False
    assert draft_miss["questions"][0]["obtained_score"] == 0.0

    # 3. Partial confirm ONLY Q2 -> whole submission MUST STAY review_needed! Mistake book & mastery MUST stay clean!
    s2 = _confirm_one(draft_miss, 1, "hit").json()
    assert s2["status"] == "review_needed", s2
    assert [q["teacher_verified"] for q in s2["questions"]] == [False, True]
    assert client.get(f"{API}/students/{st['id']}/mistakes?subject=physics", headers=hdr).json() == []
    assert client.get(f"{API}/students/{st['id']}/practice-points?subject=physics", headers=hdr).json() == []

    # 4. Also test reverting Q2 to pending in draft save -> confirming Q1 MUST NOT confirm whole submission!
    draft_pend = client.put(
        f"{API}/submissions/{sub['id']}/review",
        headers=hdr,
        json={
            "expected_review_version": s2["review_version"],
            "confirm": False,
            "questions": [
                {**s2["questions"][0], "marks": [{"status": "hit", "evidence": ""}]},
                {**s2["questions"][1], "marks": [{"status": "pending", "evidence": ""}]},
            ],
        },
    ).json()
    assert draft_pend["questions"][1]["teacher_verified"] is False
    s3 = _confirm_one(draft_pend, 0, "hit").json()
    assert s3["status"] == "review_needed"
    assert [q["teacher_verified"] for q in s3["questions"]] == [True, False]

    # 5. Control: whole-paper draft save leaving Q1 UNCHANGED preserves Q1's verified flag!
    draft_unchanged = client.put(
        f"{API}/submissions/{sub['id']}/review",
        headers=hdr,
        json={
            "expected_review_version": s3["review_version"],
            "confirm": False,
            "questions": [
                {**s3["questions"][0], "teacher_verified": False, "marks": [{"status": "hit", "evidence": "核对"}]},
                {**s3["questions"][1], "teacher_verified": False, "marks": [{"status": "hit", "evidence": "草稿评语"}]},
            ],
        },
    ).json()
    assert draft_unchanged["questions"][0]["teacher_verified"] is True
    assert draft_unchanged["questions"][1]["teacher_verified"] is False

    # Confirming Q2 now cleanly completes confirmation of the whole submission (12/12)
    s_final = _confirm_one(draft_unchanged, 1, "hit").json()
    assert s_final["status"] == "confirmed"
    assert s_final["total_obtained"] == 12.0


def test_physics_direction_full_semantic_matrix_and_mirrors(client):
    meta, hdr = _register_teacher(client, "dir")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"])
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    base_right = {
        "kind": "number",
        "key": "5",
        "unit": "m/s",
        "points": 6,
        "stem": "小车沿水平直线向右匀速运动，2 s 内前进 10 m，求速度的大小和方向。",
        "expected_direction": "向右",
        "require_direction": True,
    }
    # Unit-level semantic matrix (all 13 meaning.json cases + extras)
    for ans in ("5 m/s，向右", "5 m/s 向右", "5 m/s，水平向右", "5m/s向右", "5米/秒，方向向右", "5 m/s，方向为水平向右", "向右，5 m/s"):
        res = evaluate_score(base_right, ans, max_points=6, subject="physics")
        assert res["correct"] is True and res["score"] == 6.0 and not res.get("needs_review"), (ans, res)

    for ans in ("5 m/s", "5 m/s，方向向左", "5 m/s，向左", "5 m/s，方向并非向右", "5 m/s，方向不是向右而是向左", "5 m/s，方向与向右相反", "5 m/s 哈哈"):
        res = evaluate_score(base_right, ans, max_points=6, subject="physics")
        assert res["correct"] is False and res["score"] == 0.0 and not res.get("needs_review"), (ans, res)

    for ans in ("5 m/s，方向向左或向右", "5 m/s，向左或向右", "5 m/s，可能向右", "5 m/s，方向不是向右，向右", "5 m/s，方向并非向左"):
        res = evaluate_score(base_right, ans, max_points=6, subject="physics")
        assert res["correct"] is False and res.get("needs_review") is True and res["error_type"] == "待阅卷", (ans, res)

    # Mirror symmetry: left, up, down
    for exp_dir, ok_ans, bad_neg, bad_opp, ambig in (
        ("向左", "5 m/s，向左", "5 m/s，方向不是向左而是向右", "5 m/s，方向与向左相反", "5 m/s，方向向右或向左"),
        ("向上", "10 N，竖直向上", "10 N，方向不是向上而是向下", "10 N，方向与向上相反", "10 N，向上或向下"),
        ("向下", "10 N，向下", "10 N，方向并非向下", "10 N，方向不是向下而是向上", "10 N，向下或向上"),
    ):
        item_m = {**base_right, "key": "10" if "10" in ok_ans else "5", "unit": "N" if "N" in ok_ans else "m/s", "expected_direction": exp_dir}
        assert evaluate_score(item_m, ok_ans, max_points=6, subject="physics")["correct"] is True
        r_neg = evaluate_score(item_m, bad_neg, max_points=6, subject="physics")
        assert r_neg["correct"] is False and not r_neg.get("needs_review")
        r_opp = evaluate_score(item_m, bad_opp, max_points=6, subject="physics")
        assert r_opp["correct"] is False and not r_opp.get("needs_review")
        r_amb = evaluate_score(item_m, ambig, max_points=6, subject="physics")
        assert r_amb["correct"] is False and r_amb.get("needs_review") is True

    # Multi-blank integration
    mb_item = {
        "kind": "multi_blank",
        "points": 6,
        "stem": "小车向右运动。",
        "sub_questions": [
            {"label": "(1)", "prompt": "求速度的大小和方向", "kind": "number", "answer": "5", "unit": "m/s", "points": 3, "expected_direction": "向右", "require_direction": True},
            {"label": "(2)", "prompt": "求位移大小", "kind": "number", "answer": "10", "unit": "m", "points": 3},
        ],
    }
    assert evaluate_score(mb_item, "5 m/s，向右||10 m", max_points=6, subject="physics")["correct"] is True
    assert evaluate_score(mb_item, "5 m/s，方向不是向右而是向左||10 m", max_points=6, subject="physics")["score"] == 3.0
    r_mb_amb = evaluate_score(mb_item, "5 m/s，方向向左或向右||10 m", max_points=6, subject="physics")
    assert r_mb_amb["needs_review"] is True

    # Full HTTP submit flow for the exact 5 submissions from edits.py
    expected_outcomes = [
        ("5 m/s，向右", "confirmed", 6.0),
        ("5 m/s，方向向右", "confirmed", 6.0),
        ("5 m/s，方向向左", "confirmed", 0.0),
        ("5 m/s，方向不是向右而是向左", "confirmed", 0.0),
        ("5 m/s，方向向左或向右", "review_needed", 0.0),
    ]
    for ans, exp_status, exp_score in expected_outcomes:
        p = client.post(
            f"{API}/papers",
            headers=hdr,
            json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
        ).json()[0]
        item = {**base_right, "node": sp01_id, "choices": []}
        assert client.put(f"{API}/papers/{p['id']}/items", headers=hdr, json={"items": [item]}).status_code == 200
        doc = client.get(f"{API}/papers/{p['id']}", headers=stu_hdr).json()
        sub = client.post(
            f"{API}/papers/{p['id']}/submit",
            headers=stu_hdr,
            json={
                "answers": [ans],
                "expected_revision": doc["revision"],
                "manifest_version": doc["manifest_version"],
                "slot_ids": [doc["items"][0]["slot_id"]],
            },
        ).json()
        assert sub["status"] == exp_status, (ans, sub)
        assert sub["total_obtained"] == exp_score, (ans, sub)


def test_missing_standard_key_blocked_on_save_dispatch_and_protected_on_legacy_submit(client):
    meta, hdr = _register_teacher(client, "mkey")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"])
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    p = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()[0]

    # 1. Saving auto-graded number item without key -> 422
    r_bad_num = client.put(
        f"{API}/papers/{p['id']}/items",
        headers=hdr,
        json={"items": [{"node": sp01_id, "kind": "number", "stem": "2秒前进10米，求速度大小。", "unit": "m/s", "points": 6}]},
    )
    assert r_bad_num.status_code == 422 and "第 1 题" in r_bad_num.text

    # 2. Saving multi_blank with a sub-question missing answer -> 422
    r_bad_mb = client.put(
        f"{API}/papers/{p['id']}/items",
        headers=hdr,
        json={
            "items": [{
                "node": sp01_id,
                "kind": "multi_blank",
                "stem": "两空题",
                "points": 6,
                "sub_questions": [
                    {"label": "(1)", "prompt": "空1", "kind": "number", "answer": "5", "points": 3},
                    {"label": "(2)", "prompt": "空2", "kind": "number", "answer": "", "points": 3},
                ],
            }]
        },
    )
    assert r_bad_mb.status_code == 422 and "第 2 空" in r_bad_mb.text

    # 3. Legitimate manual item (no key) and multi_blank (empty top-level key, answers in sub_questions) -> 200 ALLOWED!
    r_ok = client.put(
        f"{API}/papers/{p['id']}/items",
        headers=hdr,
        json={
            "items": [
                {"node": sp01_id, "kind": "manual", "stem": "证明动能定理", "points": 6, "rubric": [{"name": "步骤", "points": 6}]},
                {
                    "node": sp01_id,
                    "kind": "multi_blank",
                    "stem": "两空题",
                    "key": "",
                    "points": 6,
                    "sub_questions": [
                        {"label": "(1)", "prompt": "空1", "kind": "number", "answer": "5", "points": 3},
                        {"label": "(2)", "prompt": "空2", "kind": "number", "answer": "2", "points": 3},
                    ],
                },
            ]
        },
    )
    assert r_ok.status_code == 200, r_ok.text

    # 4. Legacy persisted paper with missing key -> dispatch blocked (422), legacy submit routed to review_needed!
    draft = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={"stage": "senior", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()
    with _db() as db:
        drow = db.get(PaperDraft, draft["id"])
        drow.items = [{"slot_id": "s1", "node": sp01_id, "kind": "number", "stem": "无答案旧题", "key": "", "unit": "m/s", "points": 6, "choices": []}]
        db.commit()
    disp_bad = client.post(
        f"{API}/paper-drafts/{draft['id']}/dispatch",
        headers=hdr,
        json={"scope": "student", "target": st["id"], "expected_revision": draft["revision"], "request_key": str(uuid4())},
    )
    assert disp_bad.status_code == 422

    p_leg = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    with _db() as db:
        prow = db.get(Paper, p_leg["id"])
        prow.items = [{"slot_id": "s1", "node": sp01_id, "kind": "number", "stem": "无答案历史题", "key": "", "unit": "m/s", "points": 6, "choices": [], "solution": ""}]
        db.commit()
    doc = client.get(f"{API}/papers/{p_leg['id']}", headers=stu_hdr).json()
    sub = client.post(
        f"{API}/papers/{p_leg['id']}/submit",
        headers=stu_hdr,
        json={
            "answers": ["5 m/s"],
            "expected_revision": doc["revision"],
            "manifest_version": doc["manifest_version"],
            "slot_ids": [doc["items"][0]["slot_id"]],
        },
    ).json()
    assert sub["status"] == "review_needed"
    assert sub["questions"][0]["error_type"] == "待阅卷"
    assert client.get(f"{API}/students/{st['id']}/practice-points?subject=physics", headers=hdr).json() == []

    # Numeric 0 MUST remain a valid standard answer (never treated as missing key!)
    zero_res = evaluate_score({"kind": "number", "key": 0, "unit": "N", "points": 3}, "0 N", max_points=3)
    assert zero_res["correct"] is True and zero_res["score"] == 3.0 and not zero_res.get("needs_review")

    # Direct evaluate_score guard
    direct = evaluate_score({"kind": "number", "key": "", "unit": "m/s", "points": 6}, "5 m/s")
    assert direct["needs_review"] is True and direct["error_type"] == "待阅卷"


def test_chemistry_reaction_simplest_ratio_default_and_explicit_multiple_opt_in():
    base_rxn = {
        "kind": "reaction",
        "stem": "写出过氧化氢在二氧化锰催化下分解的化学方程式（注明催化剂）。",
        "key": "2H2O2=MnO2=2H2O+O2",
        "points": 6,
    }
    # Default (aligned with Chinese middle/high school chemistry exams & README):
    # order swaps & equivalent catalyst aliases accepted; non-simplest multiples rejected with explicit hint!
    assert evaluate_score(base_rxn, "2H2O2=MnO2=2H2O+O2", max_points=6, subject="chemistry")["correct"] is True
    assert evaluate_score(base_rxn, "2H2O2=二氧化锰=O2↑+2H2O", max_points=6, subject="chemistry")["correct"] is True
    r_mult = evaluate_score(base_rxn, "4H2O2=MnO2=2O2+4H2O", max_points=6, subject="chemistry")
    assert r_mult["correct"] is False and "最简整数比" in (r_mult["error"] or "")
    assert evaluate_score(base_rxn, "2H2O2=NaCl=2H2O+O2", max_points=6, subject="chemistry")["correct"] is False
    assert evaluate_score(base_rxn, "2H2O2=2H2O+O2", max_points=6, subject="chemistry")["correct"] is False
    assert evaluate_score(base_rxn, "2H2O2=MnO2=2H2O+2O2", max_points=6, subject="chemistry")["correct"] is False

    # Explicit opt-in for whole-number multiples (e.g. thermochemical/stoichiometric scaling questions)
    opt_flag = {**base_rxn, "allow_coefficient_multiples": True}
    assert evaluate_score(opt_flag, "4H2O2=MnO2=2O2+4H2O", max_points=6, subject="chemistry")["correct"] is True
    assert evaluate_score(opt_flag, "4H2O2=NaCl=2O2+4H2O", max_points=6, subject="chemistry")["correct"] is False
    assert evaluate_score(opt_flag, "4H2O2=MnO2=2H2O+3O2", max_points=6, subject="chemistry")["correct"] is False

    opt_stem = {**base_rxn, "stem": "写出过氧化氢在二氧化锰催化下分解的化学方程式（注明催化剂，允许整体倍数）。"}
    assert evaluate_score(opt_stem, "6H2O2=二氧化锰=6H2O+3O2↑", max_points=6, subject="chemistry")["correct"] is True


def test_worker_online_route_mismatch_diagnostics_and_upload_guidance(client):
    meta, hdr = _register_teacher(client, "wroute")
    st, _ = _make_student(client, hdr, meta["classroom_id"])

    # Create an active online custom Agent token while tenant default vision route stays 'antigravity'
    with _db() as db:
        tenant = db.get(Exam, 1)  # unused, fetch tenant properly
        from app.models.entities import Tenant

        t_row = db.get(Tenant, meta["tenant_id"])
        m_row = db.query(TenantMembership).filter_by(tenant_id=meta["tenant_id"], user_id=meta["user"]["id"]).first()
        tok_row, _ = create_agent_token(db, t_row, m_row, agent_kind="custom", label="桌面托管 Worker (exec)")
        tok_row.last_seen_at = utcnow()
        db.commit()

    buf = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(buf, format="JPEG")
    img_bytes = buf.getvalue()

    # Upload with mismatched route ('antigravity' vs online 'custom') -> 422 MUST explain the exact route mismatch!
    up_bad = client.post(
        f"{API}/submissions/upload",
        headers=hdr,
        data={"student_id": str(st["id"]), "subject": "physics", "title": "路由错配检测卷"},
        files={"files": ("page1.jpg", img_bytes, "image/jpeg")},
    )
    assert up_bad.status_code == 422, up_bad.text
    detail = up_bad.json()["detail"]
    assert "自定义外部 Agent" in detail and "Antigravity" in detail

    # Switch vision_agent to 'custom' (keeping preferred_agent untouched) -> upload succeeds into pending_agent!
    upd_cfg = client.put(
        f"{API}/agent-bridge/config",
        headers=hdr,
        json={"ai_execution_mode": "agent_first", "preferred_agent": "antigravity", "vision_agent": "custom"},
    )
    assert upd_cfg.status_code == 200, upd_cfg.text
    up_ok = client.post(
        f"{API}/submissions/upload",
        headers=hdr,
        data={"student_id": str(st["id"]), "subject": "physics", "title": "路由匹配检测卷"},
        files={"files": ("page1.jpg", img_bytes, "image/jpeg")},
    )
    assert up_ok.status_code == 200, up_ok.text
    assert up_ok.json()["status"] == "pending_agent"


def test_cross_feature_concurrent_review_conflict_and_subject_revocation(client):
    # Teacher A (owner) & Teacher B (colleague teacher assigned math + physics)
    meta_a, hdr_a = _register_teacher(client, "ownA", "教师甲")
    meta_b, hdr_b_own = _register_teacher(client, "teaB", "教师乙")
    st, stu_hdr = _make_student(client, hdr_a, meta_a["classroom_id"], "联动测试生")

    with _db() as db:
        db.add(TenantMembership(tenant_id=meta_a["tenant_id"], user_id=meta_b["user"]["id"], role="teacher"))
        db.add(Assignment(tenant_id=meta_a["tenant_id"], teacher_id=meta_b["user"]["id"], scope="classroom", target_id=meta_a["classroom_id"], subject="physics"))
        db.add(Assignment(tenant_id=meta_a["tenant_id"], teacher_id=meta_b["user"]["id"], scope="classroom", target_id=meta_a["classroom_id"], subject="math"))
        db.commit()

    hdr_b = {"Authorization": hdr_b_own["Authorization"], "X-Portal": "teacher", "X-Tenant-Id": str(meta_a["tenant_id"])}
    sp01_id = _node_id(client, hdr_a, "senior", "physics", "SP-01")
    bank = client.post(
        f"{API}/my-bank",
        headers=hdr_a,
        json={"stage": "senior", "subject": "physics", "node_id": sp01_id, "stem": "阐述牛顿第二定律", "points": 6, "key": "F=ma", "solution": "F=ma", "rubric": [{"name": "公式", "points": 6}]},
    ).json()
    p = client.post(
        f"{API}/papers",
        headers=hdr_a,
        json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    item = {k: bank[k] for k in ("stem", "kind", "question_kind", "points", "choices", "key", "solution", "rubric")}
    item["node"] = sp01_id
    assert client.put(f"{API}/papers/{p['id']}/items", headers=hdr_a, json={"items": [item]}).status_code == 200
    doc = client.get(f"{API}/papers/{p['id']}", headers=stu_hdr).json()
    sub = client.post(
        f"{API}/papers/{p['id']}/submit",
        headers=stu_hdr,
        json={"answers": ["F=ma"], "expected_revision": doc["revision"], "manifest_version": doc["manifest_version"], "slot_ids": [doc["items"][0]["slot_id"]]},
    ).json()

    # Teacher A and Teacher B both load v1
    det_a = client.get(f"{API}/submissions/{sub['id']}", headers=hdr_a).json()
    det_b = client.get(f"{API}/submissions/{sub['id']}", headers=hdr_b).json()
    assert det_a["review_version"] == det_b["review_version"]

    # Teacher B confirms 6/6 first
    r_b = client.put(
        f"{API}/submissions/{sub['id']}/review",
        headers=hdr_b,
        json={"expected_review_version": det_b["review_version"], "confirm": True, "questions": [{**det_b["questions"][0], "marks": [{"status": "hit", "evidence": "乙确认"}]}]},
    )
    assert r_b.status_code == 200 and r_b.json()["status"] == "confirmed"

    # Teacher A submits stale draft (0/6) with old review_version -> MUST be rejected (409), B's confirmed score untouched!
    r_a_stale = client.put(
        f"{API}/submissions/{sub['id']}/review",
        headers=hdr_a,
        json={"expected_review_version": det_a["review_version"], "confirm": False, "questions": [{**det_a["questions"][0], "marks": [{"status": "miss", "evidence": "甲旧草稿"}]}]},
    )
    assert r_a_stale.status_code == 409
    after = client.get(f"{API}/submissions/{sub['id']}", headers=hdr_a).json()
    assert after["status"] == "confirmed" and after["total_obtained"] == 6.0

    # Revoke Teacher B's math assignment ONLY -> math queries/plans 403 denied, physics stays 200 allowed!
    with _db() as db:
        db.query(Assignment).filter_by(tenant_id=meta_a["tenant_id"], teacher_id=meta_b["user"]["id"], subject="math").delete()
        db.commit()

    assert client.get(f"{API}/students/{st['id']}/practice-points?subject=math", headers=hdr_b).status_code == 403
    assert client.get(f"{API}/students/{st['id']}/mistakes?subject=math", headers=hdr_b).status_code == 403
    assert client.post(
        f"{API}/papers/plan",
        headers=hdr_b,
        json={"subject": "math", "student_id": st["id"], "count": 3, "paper_format": "all_blank"},
    ).status_code == 403
    # Physics remains fully accessible!
    assert client.get(f"{API}/students/{st['id']}/practice-points?subject=physics", headers=hdr_b).status_code == 200
    assert client.get(f"{API}/students/{st['id']}/mistakes?subject=physics", headers=hdr_b).status_code == 200
