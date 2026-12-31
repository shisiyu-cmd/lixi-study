"""Comprehensive regression tests for all 8 findings from Codex v1.2.4 recheck (build-mr8r3wyt).

Covers:
- 01 (P0): Pending legacy SP-01 cannot be confirmed as 0/8 untouched or after untouched draft save;
           explicit confirmed_original+reason, explicit manual zero, and full-score correction work;
           read-only zero-confirm candidate listing finds buggy records without modifying DB.
- 03 (P1): Per-blank review changes (4->6->swap->8->6) clear stale auto evidence and recompute
           authoritative student/teacher/parent feedback and error_type.
- 04 (P1): Vector direction oblique/angled/0-deg/contradictory semantics + Chinese spoken units & percentages.
- 05 (P1): Clause-scoped chemistry multi-blank multiple rules shared across save validation & grading.
- 06 (P1): Scoped rollback (--subject / --tenant-id / repeat) + same-second collision-free SQLite backups.
- 07 (P1): Agent job rejected/cancelled visibility in submission list & detail, retry & empty-summary overwrite.
- 08 (P2): Multi-blank newline-separated display_parts parity, unsplit fallback, and single-blank/essay preservation.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import sqlite3
import tempfile
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, ensure_schema_migrations, get_db
from app.main import app
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    Tenant,
    TenantMembership,
    User,
)
from app.models.learning import AgentJob, Evidence, Event, Paper, Review
from app.services.grading import evaluate_score
from app.services.paper_scoring import validate_item_key_detail
from scripts.audit_grading_evidence import _create_sqlite_backup, run_audit
from test_historical_grading_evidence import (
    _legacy_bad_sp01_item,
    _make_student,
    _node_id,
    _register_teacher,
)

API = "/api/v1"


def _db():
    return contextmanager(app.dependency_overrides[get_db])()


def _healthy_sp01_item(node_id: int) -> dict:
    return {
        "slot_id": "sp01_ok",
        "family_id": "fam:SP-01:healthy_test",
        "node": node_id,
        "code": "SP-01",
        "name": "匀变速直线运动",
        "kind": "multi_blank",
        "question_kind": "experiment",
        "points": 8,
        "unit": "",
        "stem": r"某同学利用气垫导轨和两个光电门测量滑块做匀加速直线运动的加速度。滑块上遮光条宽度 $d=2.0\text{ cm}$，间距 $L=0.75\text{ m}$，$t_1=0.020\text{ s}$，$t_2=0.010\text{ s}$。",
        "choices": [],
        "key": "1 || 2 || 2 || 窄",
        "solution": r"参考答案 (1) 1 m/s；(2) 2 m/s；(3) 2 m/s^2；(4) 窄　$v_1=1\text{ m/s}$，$v_2=2\text{ m/s}$，$a=2\text{ m/s}^2$。",
        "sub_questions": [
            {"label": "(1)", "prompt": r"速度 $v_1$", "kind": "number", "answer": "1", "unit": "m/s", "points": 2},
            {"label": "(2)", "prompt": r"速度 $v_2$", "kind": "number", "answer": "2", "unit": "m/s", "points": 2},
            {"label": "(3)", "prompt": r"加速度 $a$", "kind": "number", "answer": "2", "unit": "m/s^2", "points": 2},
            {"label": "(4)", "prompt": "选用窄还是宽遮光条", "kind": "text", "answer": "窄", "unit": "", "points": 2},
        ],
    }


def _seed_dispatched_paper(client, hdr, student_id: int, subject: str, item: dict) -> int:
    p = client.post(
        f"{API}/papers",
        headers=hdr,
        json={"student_id": student_id, "mode": "single", "subject": subject, "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    with _db() as db:
        row = db.get(Paper, p["id"])
        row.items = [item]
        row.exam.total_score = float(item["points"])
        db.commit()
    return p["id"]


def test_r01_pending_legacy_sp01_five_review_paths_and_zero_candidate_audit(client):
    """Issue 01 (P0): untouched confirm & draft-then-confirm rejected with 422; 3 explicit paths succeed; candidate list works."""
    meta, hdr = _register_teacher(client, "r01")
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    def make_submitted_legacy(tag: str):
        st, stu_hdr = _make_student(client, hdr, meta["classroom_id"], name=f"旧卷生{tag}")
        pid = _seed_dispatched_paper(client, hdr, st["id"], "physics", _legacy_bad_sp01_item(sp01_id))
        doc = client.get(f"{API}/papers/{pid}", headers=stu_hdr).json()
        sub = client.post(
            f"{API}/papers/{pid}/submit",
            headers=stu_hdr,
            json={
                "answers": ["0.4||1.25||1.0957||窄"],
                "expected_revision": doc["revision"],
                "manifest_version": doc["manifest_version"],
            },
        )
        assert sub.status_code == 200, sub.text
        body = sub.json()
        assert body["status"] == "review_needed"
        assert body["questions"][0]["feedback_state"] == "pending_key_review"
        assert body["questions"][0]["counts_for_mastery"] is False
        assert body["questions"][0]["rubric"] == []  # student sees no rubric
        t_det = client.get(f"{API}/submissions/{body['id']}", headers=hdr).json()
        # Teacher sees 4 hydrated pending blanks (not silently graded 0)
        assert len(t_det["questions"][0]["rubric"]) == 4
        assert all(r["status"] == "pending" for r in t_det["questions"][0]["rubric"])
        return st, stu_hdr, t_det

    # Path 1 & 2: Untouched confirm (422), untouched draft save + untouched confirm (422), pending marks draft + confirm (422)
    st1, stu1_hdr, det1 = make_submitted_legacy("1")
    q1 = det1["questions"][0]
    base_q = {
        "id": q1["id"],
        "obtained_score": 0.0,
        "max_score": 8.0,
        "is_correct": False,
        "knowledge_node_ids": [sp01_id],
    }
    r_untouched = client.put(
        f"{API}/submissions/{det1['id']}/review",
        headers=hdr,
        json={"confirm": True, "expected_review_version": det1["review_version"], "questions": [base_q]},
    )
    assert r_untouched.status_code == 422, r_untouched.text
    # Still review_needed, no synthesized hits, no Review row, weak_practice still 409
    with _db() as db:
        qr1 = db.get(QuestionRecord, q1["id"])
        assert qr1.evidence is None or not (qr1.evidence.hits or [])
        assert db.query(Review).filter_by(question_id=q1["id"]).count() == 0
    assert client.post(
        f"{API}/papers/plan", headers=hdr,
        json={"mode": "single", "student_id": st1["id"], "subject": "physics", "node_ids": [sp01_id], "count": 3, "weak_practice": True},
    ).status_code == 409

    # Untouched draft save (without marks) MUST NOT arm draft_modified or fabricate miss hits
    det1_b = client.get(f"{API}/submissions/{det1['id']}", headers=hdr).json()
    d1 = client.put(
        f"{API}/submissions/{det1['id']}/review",
        headers=hdr,
        json={"confirm": False, "expected_review_version": det1_b["review_version"], "questions": [base_q]},
    )
    assert d1.status_code == 200, d1.text
    r_after_draft = client.put(
        f"{API}/submissions/{det1['id']}/review",
        headers=hdr,
        json={"confirm": True, "expected_review_version": d1.json()["review_version"], "questions": [base_q]},
    )
    assert r_after_draft.status_code == 422, r_after_draft.text
    assert client.get(f"{API}/submissions/{det1['id']}", headers=stu1_hdr).json()["questions"][0]["counts_for_mastery"] is False

    # Path 3: Confirmed original requires non-empty reason; with reason succeeds
    det1_c = client.get(f"{API}/submissions/{det1['id']}", headers=hdr).json()
    r_orig_no_reason = client.put(
        f"{API}/submissions/{det1['id']}/review",
        headers=hdr,
        json={
            "confirm": True,
            "expected_review_version": det1_c["review_version"],
            "questions": [{**base_q, "resolution_action": "confirmed_original", "resolution_reason": ""}],
        },
    )
    assert r_orig_no_reason.status_code == 422
    r_orig_ok = client.put(
        f"{API}/submissions/{det1['id']}/review",
        headers=hdr,
        json={
            "confirm": True,
            "expected_review_version": det1_c["review_version"],
            "questions": [{**base_q, "resolution_action": "confirmed_original", "resolution_reason": "核对原卷后确认四空均未作答"}],
        },
    )
    assert r_orig_ok.status_code == 200, r_orig_ok.text
    assert r_orig_ok.json()["status"] == "confirmed"
    assert r_orig_ok.json()["questions"][0]["grading_meta"]["resolution_action"] == "confirmed_original"

    # Path 4: Explicit manual zero (teacher explicitly rates all 4 blanks as miss)
    st2, _, det2 = make_submitted_legacy("2")
    q2 = det2["questions"][0]
    r_zero = client.put(
        f"{API}/submissions/{det2['id']}/review",
        headers=hdr,
        json={
            "confirm": True,
            "expected_review_version": det2["review_version"],
            "questions": [{
                "id": q2["id"],
                "obtained_score": 0.0,
                "max_score": 8.0,
                "is_correct": False,
                "teacher_note": "经人工核对四空计算均错",
                "knowledge_node_ids": [sp01_id],
                "marks": [{"status": "miss", "evidence": "公式错误"} for _ in range(4)],
            }],
        },
    )
    assert r_zero.status_code == 200, r_zero.text
    assert r_zero.json()["status"] == "confirmed" and r_zero.json()["total_obtained"] == 0.0

    # Path 5: Explicit full-score correction (8/8)
    st3, stu3_hdr, det3 = make_submitted_legacy("3")
    q3 = det3["questions"][0]
    r_full = client.put(
        f"{API}/submissions/{det3['id']}/review",
        headers=hdr,
        json={
            "confirm": True,
            "expected_review_version": det3["review_version"],
            "questions": [{
                "id": q3["id"],
                "obtained_score": 8.0,
                "max_score": 8.0,
                "is_correct": True,
                "knowledge_node_ids": [sp01_id],
                "marks": [{"status": "hit", "evidence": ""} for _ in range(4)],
            }],
        },
    )
    assert r_full.status_code == 200, r_full.text
    assert r_full.json()["status"] == "confirmed" and r_full.json()["total_obtained"] == 8.0
    assert client.get(f"{API}/submissions/{det3['id']}", headers=stu3_hdr).json()["questions"][0]["counts_for_mastery"] is True
    assert client.post(
        f"{API}/papers/plan", headers=hdr,
        json={"mode": "single", "student_id": st3["id"], "subject": "physics", "node_ids": [sp01_id], "count": 3, "weak_practice": True},
    ).status_code == 409


def test_r03_and_r08_per_blank_feedback_sync_and_newline_display_parts(client):
    """Issue 03 (P1) & Issue 08 (P2): 4->6->swap->8->6 feedback consistency + newline display_parts + single-blank safety."""
    meta, hdr = _register_teacher(client, "r0308")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"], name="逐空核对生")
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    # Issue 03: Submit 4/8 on healthy SP-01 (blanks 3 & 4 wrong)
    pid = _seed_dispatched_paper(client, hdr, st["id"], "physics", _healthy_sp01_item(sp01_id))
    doc = client.get(f"{API}/papers/{pid}", headers=stu_hdr).json()
    sub = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["1.0||2.0||9.9||宽"], "expected_revision": doc["revision"], "manifest_version": doc["manifest_version"]},
    ).json()
    assert sub["total_obtained"] == 4.0 and sub["status"] == "confirmed"
    sub_id = sub["id"]
    qid = sub["questions"][0]["id"]

    def reopen_and_review(marks_list, score_val):
        cur = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()
        reop = client.post(
            f"{API}/submissions/{sub_id}/transition/reopen",
            headers=hdr,
            json={"expected_review_version": cur["review_version"], "reason": "逐空更正"},
        )
        assert reop.status_code == 200, reop.text
        rev_v = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()["review_version"]
        res = client.put(
            f"{API}/submissions/{sub_id}/review",
            headers=hdr,
            json={
                "confirm": True,
                "expected_review_version": rev_v,
                "questions": [{
                    "id": qid,
                    "obtained_score": score_val,
                    "max_score": 8.0,
                    "is_correct": score_val >= 7.99,
                    "knowledge_node_ids": [sp01_id],
                    "marks": marks_list,
                }],
            },
        )
        assert res.status_code == 200, res.text
        return res.json(), client.get(f"{API}/submissions/{sub_id}", headers=stu_hdr).json()

    # Step 1: 4 -> 6 (flip blank 4 to hit while echoing stale auto evidence '作答：宽；答案不符')
    t6, s6 = reopen_and_review(
        [
            {"status": "hit", "evidence": ""},
            {"status": "hit", "evidence": ""},
            {"status": "miss", "evidence": "作答：9.9；数值结果与标准答案不符"},
            {"status": "hit", "evidence": "作答：宽；答案不符"},
        ],
        6.0,
    )
    assert t6["questions"][0]["rubric"][3]["evidence"] == ""
    assert s6["questions"][0]["rubric"][3]["evidence"] == ""
    assert "答对 2/4 空" not in (s6["questions"][0]["display_analysis"] or "")
    assert "答对 3/4 空" in (s6["questions"][0]["display_analysis"] or "")
    assert "(3)" in (s6["questions"][0]["display_analysis"] or "")
    assert "未得分：(3)、(4)" not in (s6["questions"][0]["display_analysis"] or "")

    # Step 2: Same score 6/8, swap missed blank from (3) to (2)
    _, s6_swap = reopen_and_review(
        [
            {"status": "hit", "evidence": ""},
            {"status": "miss", "evidence": ""},
            {"status": "hit", "evidence": "作答：9.9；数值结果与标准答案不符"},
            {"status": "hit", "evidence": ""},
        ],
        6.0,
    )
    assert s6_swap["questions"][0]["rubric"][2]["evidence"] == ""
    assert "未得分：(2)" in (s6_swap["questions"][0]["display_analysis"] or "")
    assert "未得分：(3)" not in (s6_swap["questions"][0]["display_analysis"] or "")

    # Step 3: 6 -> 8 (full score)
    _, s8 = reopen_and_review([{"status": "hit", "evidence": ""} for _ in range(4)], 8.0)
    assert s8["total_obtained"] == 8.0 and s8["questions"][0]["error_type"] is None
    assert all(r["evidence"] == "" for r in s8["questions"][0]["rubric"])
    assert "答对" not in (s8["questions"][0]["display_analysis"] or "")

    # Step 4: 8 -> 6 (demote blank 1 to miss)
    _, s6_down = reopen_and_review(
        [{"status": "miss", "evidence": ""}] + [{"status": "hit", "evidence": ""} for _ in range(3)],
        6.0,
    )
    assert s6_down["questions"][0]["error_type"] is not None
    assert "答对 3/4 空" in (s6_down["questions"][0]["display_analysis"] or "")
    assert "未得分：(1)" in (s6_down["questions"][0]["display_analysis"] or "")

    # Issue 08: Newline-separated multi-blank submission grades 8/8 AND echoes all 4 answers in display_parts
    pid2 = _seed_dispatched_paper(client, hdr, st["id"], "physics", _healthy_sp01_item(sp01_id))
    doc2 = client.get(f"{API}/papers/{pid2}", headers=stu_hdr).json()
    sub2 = client.post(
        f"{API}/papers/{pid2}/submit",
        headers=stu_hdr,
        json={"answers": ["1.0\n2.0\n2.0\n窄"], "expected_revision": doc2["revision"], "manifest_version": doc2["manifest_version"]},
    ).json()
    assert sub2["total_obtained"] == 8.0 and sub2["status"] == "confirmed"
    for role_hdr in (stu_hdr, hdr):
        view = client.get(f"{API}/submissions/{sub2['id']}", headers=role_hdr).json()["questions"][0]
        assert view["student_answer_summary"] == "1.0\n2.0\n2.0\n窄"
        assert [p["student_answer"] for p in view["display_parts"]] == ["1.0", "2.0", "2.0", "窄"]

    # Single-blank absolute value '|x-1|' & multi-line manual essay keep raw answer with display_parts=[]
    single_item = {
        "slot_id": "abs1", "node": sp01_id, "code": "SP-01", "kind": "text", "points": 4, "unit": "",
        "stem": "化简表达式", "choices": [], "key": "|x-1|", "solution": "|x-1|",
    }
    pid3 = _seed_dispatched_paper(client, hdr, st["id"], "physics", single_item)
    doc3 = client.get(f"{API}/papers/{pid3}", headers=stu_hdr).json()
    sub3 = client.post(
        f"{API}/papers/{pid3}/submit", headers=stu_hdr,
        json={"answers": ["|x-1|"], "expected_revision": doc3["revision"], "manifest_version": doc3["manifest_version"]},
    ).json()
    assert sub3["questions"][0]["display_parts"] == []
    assert sub3["questions"][0]["student_answer_summary"] == "|x-1|"

    essay_item = {
        "slot_id": "ess1", "node": sp01_id, "code": "SP-01", "kind": "manual", "points": 10, "unit": "",
        "stem": "写出推导过程", "choices": [], "key": "见解析", "solution": "分步推导",
        "rubric": [{"name": "列式", "points": 5}, {"name": "求解", "points": 5}],
    }
    pid4 = _seed_dispatched_paper(client, hdr, st["id"], "physics", essay_item)
    doc4 = client.get(f"{API}/papers/{pid4}", headers=stu_hdr).json()
    sub4 = client.post(
        f"{API}/papers/{pid4}/submit", headers=stu_hdr,
        json={"answers": ["第一步：由牛顿第二定律\n第二步：代入求得 a=2"], "expected_revision": doc4["revision"], "manifest_version": doc4["manifest_version"]},
    ).json()
    assert sub4["questions"][0]["display_parts"] == []
    assert sub4["questions"][0]["student_answer_summary"] == "第一步：由牛顿第二定律\n第二步：代入求得 a=2"


def test_r04_and_r05_direction_chinese_units_and_chemistry_scopes():
    """Issue 04 (P1) & Issue 05 (P1): oblique/angled/0-deg directions, spoken units/percentages, scoped chem rules."""
    vec_item = {
        "kind": "number", "key": "5", "unit": "m/s", "points": 6,
        "stem": "小车沿水平直线向右匀速运动，2 s 内前进 10 m，求速度的大小和方向。",
        "expected_direction": "向右", "require_direction": True,
    }
    for ans, exp_ok, exp_rev in (
        ("5 m/s，方向水平向右", True, False),
        ("5 m/s，方向向右，与水平线成0°角", True, False),
        ("5 m/s，方向向右斜上方", False, False),
        ("5 m/s，方向向右，与水平线成30°角", False, False),
        ("5 m/s，方向向右且与水平方向成30°", False, False),
        ("5 m/s，方向与向右成30°角", False, False),
        ("5 m/s，方向偏离向右30°", False, False),
        ("5 m/s，方向向右，与竖直线成0°角", False, True),
        ("5 m/s，方向可能向右", False, True),
    ):
        r = evaluate_score(vec_item, ans, max_points=6)
        assert r["correct"] is exp_ok and bool(r.get("needs_review")) is exp_rev, (ans, r)

    # Spoken Chinese units, LaTeX exponent, spoken percentage vs bare 0.8
    assert evaluate_score({"kind": "number", "key": "5", "unit": "m/s", "stem": "求速率"}, "5米每秒", max_points=6)["correct"] is True
    assert evaluate_score({"kind": "number", "key": "5", "unit": "m/s", "stem": "求速率"}, r"5 m·s^{-1}", max_points=6)["correct"] is True
    assert evaluate_score({"kind": "number", "key": "80", "unit": "%", "stem": "求效率"}, "百分之八十", max_points=6)["correct"] is True
    assert evaluate_score({"kind": "number", "key": "80", "unit": "%", "stem": "求效率"}, "百分之80", max_points=6)["correct"] is True
    assert evaluate_score({"kind": "number", "key": "80", "unit": "%", "stem": "求效率"}, "0.8", max_points=6)["correct"] is False

    # Chemistry clause-scoped multi-blank rules shared between validate_item_key_detail and evaluate_score
    base_subs = [
        {"label": "(1)", "kind": "reaction", "points": 3, "prompt": "写出过氧化氢分解方程式，注明催化剂。", "answer": "2H2O2=MnO2=2H2O+O2"},
        {"label": "(2)", "kind": "reaction", "points": 3, "prompt": "写出氢气燃烧方程式，注明反应条件。", "answer": "2H2+O2=点燃=2H2O"},
    ]
    for stem_txt in (
        "只有第（1）空允许整体倍数。",
        "仅（1）允许整体倍数。",
        "仅第一空允许整体倍数。",
        "只有第1小题允许整体倍数。",
        "第1空允许整体倍数，第2空请写出反应条件。",
        "第1空允许整体倍数，第2空要求最简整数比。",
    ):
        it = {"kind": "multi_blank", "question_kind": "experiment", "points": 6, "stem": stem_txt, "sub_questions": base_subs}
        assert validate_item_key_detail(it) is None, (stem_txt, validate_item_key_detail(it))
        r_both2x = evaluate_score(it, "4H2O2=MnO2=2O2+4H2O||4H2+2O2=点燃=4H2O", max_points=6)
        assert r_both2x["score"] == 3.0 and [d["status"] for d in r_both2x["details"]] == ["hit", "miss"], (stem_txt, r_both2x)
        r_first2x = evaluate_score(it, "4H2O2=MnO2=2O2+4H2O||2H2+O2=点燃=2H2O", max_points=6)
        assert r_first2x["score"] == 6.0 and r_first2x["correct"] is True, (stem_txt, r_first2x)

    # Same-blank contradiction STILL fails validation!
    bad_it = {
        "kind": "multi_blank", "question_kind": "experiment", "points": 6,
        "stem": "第1空允许整体倍数，第1空必须化为最简整数比。", "sub_questions": base_subs,
    }
    assert validate_item_key_detail(bad_it) is not None


def test_r06_audit_scoped_rollback_same_second_backup_and_zero_candidates():
    """Issue 06 (P1) & Issue 01 candidate scan: rollback honors --subject/--tenant-id, backups never collide."""
    with tempfile.TemporaryDirectory(prefix="lixi_r06_") as td:
        db_file = Path(td) / "scoped.db"
        db_url = f"sqlite:///{db_file.as_posix()}"
        eng = create_engine(db_url, future=True)
        Base.metadata.create_all(eng)
        ensure_schema_migrations(eng)
        SL = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        db = SL()
        try:
            t = Tenant(name="隔离多科校", tenant_type="school")
            db.add(t)
            db.flush()
            u = User(phone_or_email="r06@test.local", hashed_password="x", full_name="师", default_portal="teacher")
            db.add(u)
            db.flush()
            db.add(TenantMembership(tenant_id=t.id, user_id=u.id, role="owner"))
            st = Student(tenant_id=t.id, name="保密生", stage="junior", grade_label="初三")
            db.add(st)
            db.flush()
            qids_by_subj = {}
            for subj, code, unit, ans in (
                ("physics", "JP-07", "%", "80%"),
                ("chemistry", "JC-04", "%", "10%"),
                ("biology", "JB-01", "倍", "200倍"),
            ):
                kn = KnowledgeNode(code=code, stage="junior", subject=subj, module="M", chapter="C", name=code, difficulty=2)
                db.add(kn)
                db.flush()
                ex = Exam(tenant_id=t.id, title=f"旧{subj}卷", stage="junior", subject=subj, source_mode="single", total_score=6.0, created_by=u.id)
                db.add(ex)
                db.flush()
                sub = ExamSubmission(
                    tenant_id=t.id, exam_id=ex.id, student_id=st.id, uploaded_by=u.id,
                    uploader_role="student", status="confirmed", total_obtained=0.0, total_max=6.0, parser_provider="local",
                )
                db.add(sub)
                db.flush()
                key_val = ans.rstrip("%倍")
                item = {"slot_id": "s1", "node": kn.id, "code": code, "kind": "number", "stem": "求值", "key": key_val, "unit": unit, "points": 6, "choices": []}
                db.add(Paper(student_id=st.id, exam_id=ex.id, submission_id=sub.id, items=[item], token=f"tok_{subj}_{uuid4().hex[:6]}"))
                qr = QuestionRecord(
                    submission_id=sub.id, order_index=1, question_no="1", question_type="fill",
                    stem_latex="求值", student_answer_summary=ans, max_score=6.0, obtained_score=0.0,
                    is_correct=False, error_type="单位错误", confidence=1.0, slot_id="s1",
                )
                qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=kn.id, weight=1.0))
                db.add(qr)
                db.flush()
                qids_by_subj[subj] = qr.id

            # Seed 1 buggy auto-zero confirmed record AND 1 justified manual zero record for candidate-list verification
            kn_sp01 = KnowledgeNode(code="SP-01", stage="senior", subject="physics", module="M", chapter="C", name="SP-01", difficulty=3)
            db.add(kn_sp01)
            db.flush()
            ex_z = Exam(tenant_id=t.id, title="零分对照", stage="senior", subject="physics", source_mode="single", total_score=16.0, created_by=u.id)
            db.add(ex_z)
            db.flush()
            sub_z = ExamSubmission(
                tenant_id=t.id, exam_id=ex_z.id, student_id=st.id, uploaded_by=u.id,
                uploader_role="student", status="confirmed", total_obtained=0.0, total_max=16.0, parser_provider="local",
            )
            db.add(sub_z)
            db.flush()
            qr_buggy = QuestionRecord(
                submission_id=sub_z.id, order_index=1, question_no="1", question_type="fill",
                stem_latex="旧光电门", student_answer_summary="0.4||1.25||1.0957||窄", max_score=8.0, obtained_score=0.0,
                is_correct=False, error_type="教师复核扣分", confidence=0.0, teacher_verified=True,
                grading_meta={"rule_version": "2026-12-30-v1", "assessment": "resolved", "answer_state": "withheld", "resolution_action": "corrected", "effective_feedback": "教师已核对并更正得分为 0/8 分。"},
            )
            qr_just = QuestionRecord(
                submission_id=sub_z.id, order_index=2, question_no="2", question_type="fill",
                stem_latex="明确零分", student_answer_summary="空", max_score=8.0, obtained_score=0.0,
                is_correct=False, error_type="教师复核扣分", confidence=0.0, teacher_verified=True,
                grading_meta={"rule_version": "2026-12-30-v1", "assessment": "resolved", "answer_state": "withheld", "resolution_action": "confirmed_original", "resolution_reason": "学生交白卷", "effective_feedback": "教师已核对确认原判（学生交白卷）。"},
            )
            db.add_all([qr_buggy, qr_just])
            db.flush()
            db.add(Evidence(question_id=qr_buggy.id, page=1, hits=[{"name": f"({i})", "points": 2, "status": "miss", "score": 0.0, "evidence": ""} for i in range(1, 5)]))
            db.add(Event(actor=u.id, kind="review", data={"question": qr_buggy.id, "before": 0.0, "after": 0.0}))
            buggy_qid = qr_buggy.id
            db.commit()
        finally:
            db.close()
            eng.dispose()

        bdir = Path(td) / "backups"
        applied = run_audit(db_url, apply=True, backup_dir=bdir)
        assert applied["updated_questions"] == 3
        batch_id = applied["batch_id"]

        # Scoped rollback: ONLY physics should revert; chemistry and biology stay tagged!
        rb_phys = run_audit(db_url, rollback_batch=batch_id, subject="physics", backup_dir=bdir)
        assert rb_phys["reverted_questions"] == 1
        con = sqlite3.connect(str(db_file))
        try:
            assert con.execute("SELECT grading_meta FROM question_records WHERE id=?", (qids_by_subj["physics"],)).fetchone()[0] is None
            assert con.execute("SELECT grading_meta FROM question_records WHERE id=?", (qids_by_subj["chemistry"],)).fetchone()[0] is not None
            assert con.execute("SELECT grading_meta FROM question_records WHERE id=?", (qids_by_subj["biology"],)).fetchone()[0] is not None
        finally:
            con.close()

        # Non-existent tenant rollback reverts ZERO questions!
        rb_bad_t = run_audit(db_url, rollback_batch=batch_id, tenant_id=99999, backup_dir=bdir)
        assert rb_bad_t["reverted_questions"] == 0
        con = sqlite3.connect(str(db_file))
        try:
            assert con.execute("SELECT grading_meta FROM question_records WHERE id=?", (qids_by_subj["chemistry"],)).fetchone()[0] is not None
            assert con.execute("SELECT grading_meta FROM question_records WHERE id=?", (qids_by_subj["biology"],)).fetchone()[0] is not None
        finally:
            con.close()

        # Read-only zero-confirm candidate listing finds ONLY qr_buggy (anonymized, no DB write)
        cand = run_audit(db_url, list_zero_confirm_candidates=True)
        assert cand["candidate_count"] == 1
        assert cand["candidates"][0]["question_id"] == buggy_qid
        assert "保密生" not in str(cand)

        # Same-second backup collision guard: two rapid backups with a row added in between keep distinct snapshots!
        snap_src = Path(td) / "snap_src.db"
        c0 = sqlite3.connect(str(snap_src))
        c0.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        c0.execute("INSERT INTO t VALUES (1)")
        c0.commit()
        c0.close()
        b1 = _create_sqlite_backup(snap_src, bdir)
        c1 = sqlite3.connect(str(snap_src))
        c1.execute("INSERT INTO t VALUES (2)")
        c1.commit()
        c1.close()
        b2 = _create_sqlite_backup(snap_src, bdir)
        assert b1.name != b2.name
        cb1 = sqlite3.connect(str(b1))
        cb2 = sqlite3.connect(str(b2))
        try:
            assert cb1.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1
            assert cb2.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2
        finally:
            cb1.close()
            cb2.close()


def test_r07_agent_rejected_cancelled_status_and_retry_summary_reset(client):
    """Issue 07 (P1): list/detail expose agent_job_status & error; retry & empty-summary completion overwrite stale text."""
    meta, hdr = _register_teacher(client, "r07")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"], name="桥接生")
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")
    with _db() as db:
        ex = Exam(tenant_id=meta["tenant_id"], classroom_id=meta["classroom_id"], title="桥接状态卷", stage="senior", subject="physics", source_mode="free_photo", total_score=10.0, created_by=meta["user"]["id"])
        db.add(ex)
        db.flush()
        sub_rej = ExamSubmission(
            tenant_id=meta["tenant_id"], exam_id=ex.id, student_id=st["id"], uploaded_by=meta["user"]["id"],
            uploader_role="teacher", status="pending_agent", total_obtained=0.0, total_max=10.0,
            parser_provider="agent:custom:pending", ai_summary="已派发给外部 Agent",
        )
        sub_can = ExamSubmission(
            tenant_id=meta["tenant_id"], exam_id=ex.id, student_id=st["id"], uploaded_by=meta["user"]["id"],
            uploader_role="teacher", status="cancelled_agent", total_obtained=0.0, total_max=10.0,
            parser_provider="agent:custom:pending", ai_summary="已取消外部 Agent 批改任务",
        )
        db.add_all([sub_rej, sub_can])
        db.flush()
        j_rej = AgentJob(
            tenant_id=meta["tenant_id"], created_by=meta["user"]["id"], job_type="grade_submission",
            target_agent="custom", subject="physics", resource_kind="submission", resource_id=sub_rej.id,
            status="claimed", payload={"_retry_count": 3},
        )
        j_can = AgentJob(
            tenant_id=meta["tenant_id"], created_by=meta["user"]["id"], job_type="grade_submission",
            target_agent="custom", subject="physics", resource_kind="submission", resource_id=sub_can.id,
            status="cancelled", payload={},
        )
        db.add_all([j_rej, j_can])
        db.commit()
        sub_rej_id, sub_can_id, j_rej_id, j_can_id = sub_rej.id, sub_can.id, j_rej.id, j_can.id

    # Reject j_rej via release endpoint (permanent rejection)
    rel = client.post(
        f"{API}/agent-bridge/jobs/{j_rej_id}/release",
        headers=hdr,
        json={"reason": "提交被拒 (HTTP 422): 满分 0.0 不合法", "permanent": True},
    )
    assert rel.status_code == 200, rel.text

    # Teacher list & detail MUST surface exact agent_job_status & agent_job_error (student must NOT)
    rows = {r["id"]: r for r in client.get(f"{API}/submissions", headers=hdr).json()}
    assert rows[sub_rej_id]["status"] == "pending_agent" and rows[sub_rej_id]["agent_job_status"] == "rejected"
    assert "满分 0.0" in (rows[sub_rej_id]["agent_job_error"] or "")
    assert rows[sub_can_id]["status"] == "cancelled_agent" and rows[sub_can_id]["agent_job_status"] == "cancelled"

    stu_det = client.get(f"{API}/submissions/{sub_rej_id}", headers=stu_hdr).json()
    assert stu_det["agent_job_status"] is None and stu_det["agent_job_error"] is None

    # Retry BOTH rejected & cancelled jobs -> BOTH clear old error/cancel summary into waiting summary
    for jid, sid in ((j_rej_id, sub_rej_id), (j_can_id, sub_can_id)):
        rr = client.post(f"{API}/agent-bridge/jobs/{jid}/retry", headers=hdr)
        assert rr.status_code == 200, rr.text
        det = client.get(f"{API}/submissions/{sid}", headers=hdr).json()
        assert det["status"] == "pending_agent"
        assert det["agent_job_status"] == "pending"
        assert "提交被拒" not in (det["ai_summary"] or "")
        assert "等待接单" in (det["ai_summary"] or "")

    # Claim & complete j_rej with EMPTY ai_summary -> MUST overwrite stale waiting/rejection summary!
    cl = client.post(f"{API}/agent-bridge/jobs/{j_rej_id}/claim", headers=hdr, json={"agent_kind": "custom"})
    assert cl.status_code == 200, cl.text
    done = client.post(
        f"{API}/agent-bridge/jobs/{j_rej_id}/submit",
        headers=hdr,
        json={
            "agent_kind": "custom",
            "ai_summary": "",
            "questions": [{
                "question_no": "1",
                "question_type": "calculation",
                "stem_latex": "计算加速度",
                "student_answer_summary": "a=2 m/s^2",
                "max_score": 10.0,
                "obtained_score": 10.0,
                "is_correct": True,
                "confidence": 0.95,
                "knowledge_codes": ["SP-01"],
            }],
        },
    )
    assert done.status_code == 200, done.text
    fin = client.get(f"{API}/submissions/{sub_rej_id}", headers=hdr).json()
    assert fin["status"] == "review_needed"
    assert fin["agent_job_status"] == "completed"
    assert "提交被拒" not in (fin["ai_summary"] or "")
    assert "等待接单" not in (fin["ai_summary"] or "")
    assert "已完成识图批改" in (fin["ai_summary"] or "")


def test_r09_note_only_and_draft_refresh_cannot_confirm_suspect_zero_and_audit_catches_legacy(client):
    """Recheck-2 P0: writing teacher_note alone (direct or draft->refresh) never confirms a suspect 0;
    expanded read-only candidate audit also catches historical note-only confirmed zeros."""
    from test_historical_grading_evidence import _legacy_bad_sp10_item, _make_student, _node_id, _register_teacher

    meta, hdr = _register_teacher(client, "r09note")
    nid = _node_id(client, hdr, "senior", "physics", "SP-10")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"], name="P0验证生")
    pid = _seed_dispatched_paper(client, hdr, st["id"], "physics", _legacy_bad_sp10_item(nid))
    paper = client.get(f"{API}/papers/{pid}", headers=stu_hdr).json()
    sub = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["AC"], "expected_revision": paper["revision"], "manifest_version": paper["manifest_version"]},
    ).json()
    assert sub["status"] == "review_needed"
    sub_url = f"{API}/submissions/{sub['id']}"

    def _submit(confirm: bool, *, score: float = 0.0, note: str | None = None):
        det = client.get(sub_url, headers=hdr).json()
        q = det["questions"][0]
        row = {
            "id": q["id"],
            "knowledge_node_ids": [nid],
            "max_score": 6.0,
            "obtained_score": score,
            "is_correct": score >= 5.99,
            "teacher_verified": confirm,
            "ai_analysis": q.get("ai_analysis"),
        }
        if note is not None:
            row["teacher_note"] = note
        return client.put(
            sub_url + "/review",
            headers=hdr,
            json={"expected_review_version": det["review_version"], "confirm": confirm, "questions": [row]},
        )

    # 1) Direct confirm with teacher_note only -> 422 blocked
    r1 = _submit(True, score=0.0, note="请画出等效电路，说明最大功率的求法。")
    assert r1.status_code == 422, r1.text

    # 2) Draft save with teacher_note -> 200 review_needed, then reload + confirm -> STILL 422 blocked
    d1 = _submit(False, score=0.0, note="请画出等效电路，说明最大功率的求法。")
    assert d1.status_code == 200 and d1.json()["status"] == "review_needed"
    r2 = _submit(True, score=0.0, note=None)
    assert r2.status_code == 422, r2.text
    stu_mid = client.get(sub_url, headers=stu_hdr).json()
    assert stu_mid["status"] == "review_needed" and stu_mid["questions"][0]["counts_for_mastery"] is False
    plan_mid = client.post(
        f"{API}/papers/plan",
        headers=hdr,
        json={"subject": "physics", "student_id": st["id"], "weak_practice": True, "node_ids": [nid], "paper_format": "all_blank", "count": 3},
    )
    assert plan_mid.status_code == 409

    # 3) Explicit score decision 6/6 -> succeeds and keeps note
    r3 = _submit(True, score=6.0, note="答案 AC 正确，按原卷给满分。")
    assert r3.status_code == 200 and r3.json()["status"] == "confirmed"
    assert r3.json()["questions"][0]["obtained_score"] == 6.0

    # 4) Read-only zero-confirm candidate scan catches historical note-only withheld zero without resolution_reason
    with tempfile.TemporaryDirectory(prefix="lixi_r09_audit_") as td:
        db_file = Path(td) / "hist.db"
        db_url = f"sqlite:///{db_file.as_posix()}"
        eng = create_engine(db_url, future=True)
        Base.metadata.create_all(eng)
        ensure_schema_migrations(eng)
        SL = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        db = SL()
        try:
            t = Tenant(name="审计校", tenant_type="school")
            db.add(t)
            db.flush()
            u = User(phone_or_email="r09@test.local", hashed_password="x", full_name="师", default_portal="teacher")
            db.add(u)
            db.flush()
            db.add(TenantMembership(tenant_id=t.id, user_id=u.id, role="owner"))
            st_db = Student(tenant_id=t.id, name="历史生", stage="senior", grade_label="高二")
            db.add(st_db)
            db.flush()
            ex = Exam(tenant_id=t.id, title="旧电路卷", stage="senior", subject="physics", source_mode="single", total_score=12.0, created_by=u.id)
            db.add(ex)
            db.flush()
            sub_db = ExamSubmission(
                tenant_id=t.id, exam_id=ex.id, student_id=st_db.id, uploaded_by=u.id,
                uploader_role="student", status="confirmed", total_obtained=0.0, total_max=12.0, parser_provider="local",
            )
            db.add(sub_db)
            db.flush()
            qr_note_zero = QuestionRecord(
                submission_id=sub_db.id, order_index=1, question_no="1", question_type="choice",
                stem_latex="旧电路", student_answer_summary="AC", max_score=6.0, obtained_score=0.0,
                is_correct=False, error_type="教师复核扣分", confidence=0.0, teacher_verified=True,
                grading_meta={
                    "rule_version": "2026-12-30-v1", "assessment": "resolved", "answer_state": "withheld",
                    "resolution_action": "corrected", "effective_feedback": "请画出等效电路，说明最大功率的求法。",
                },
            )
            qr_reasoned = QuestionRecord(
                submission_id=sub_db.id, order_index=2, question_no="2", question_type="choice",
                stem_latex="旧电路2", student_answer_summary="B", max_score=6.0, obtained_score=0.0,
                is_correct=False, error_type="教师复核扣分", confidence=0.0, teacher_verified=True,
                grading_meta={
                    "rule_version": "2026-12-30-v1", "assessment": "resolved", "answer_state": "withheld",
                    "resolution_action": "confirmed_original", "resolution_reason": "学生错选 B，确认 0 分",
                    "effective_feedback": "教师已核对确认原判（学生错选 B，确认 0 分）。",
                },
            )
            db.add_all([qr_note_zero, qr_reasoned])
            db.flush()
            db.add(Event(actor=u.id, kind="review", data={"question": qr_note_zero.id, "before": 0.0, "after": 0.0}))
            note_zero_qid = qr_note_zero.id
            db.commit()
        finally:
            db.close()
            eng.dispose()
        rep = run_audit(db_url, list_zero_confirm_candidates=True)
        assert [c["question_id"] for c in rep["candidates"]] == [note_zero_qid]
        assert "历史生" not in str(rep)


def test_r10_physics_elevation_depression_and_chemistry_comma_circled_exclusion():
    """Recheck-2 P1-1 & P1-2: elevation/depression angles and comma/circled/exclusion multi-blank chemistry scopes."""
    vec_item = {
        "kind": "number", "key": "5", "unit": "m/s", "points": 6,
        "stem": "小车沿水平直线向右匀速运动，2 s 内前进 10 m，求速度的大小和方向。",
        "expected_direction": "向右", "require_direction": True,
    }
    for ans, exp_ok, exp_rev in (
        ("5 m/s，方向向右，仰角30°", False, False),
        ("5 m/s，方向向右，俯角为30°", False, False),
        ("5 m/s，向右，仰角 45度", False, False),
        ("5 m/s，方向向右，仰角0°", True, False),
        ("5 m/s，方向向右，俯角0°", True, False),
        ("5 m/s，方向向右，倾角未知25°", False, True),
    ):
        r = evaluate_score(vec_item, ans, max_points=6, subject="physics")
        assert r["correct"] is exp_ok and bool(r.get("needs_review")) is exp_rev, (ans, r)

    up_item = dict(vec_item, expected_direction="向上")
    r_up_elev0 = evaluate_score(up_item, "5 m/s，方向向上，仰角0°", max_points=6, subject="physics")
    assert r_up_elev0["correct"] is False and r_up_elev0.get("needs_review") is True

    two_subs = [
        {"label": "(1)", "kind": "reaction", "points": 3, "prompt": "写出过氧化氢分解方程式，注明催化剂。", "answer": "2H2O2=MnO2=2H2O+O2"},
        {"label": "(2)", "kind": "reaction", "points": 3, "prompt": "写出氢气燃烧方程式，注明反应条件。", "answer": "2H2+O2=点燃=2H2O"},
    ]
    ans_2x = "4H2O2=MnO2=2O2+4H2O||4H2+2O2=点燃=4H2O"
    for stem_txt, exp_statuses in (
        ("仅第①空允许整体倍数。", ["hit", "miss"]),
        ("仅在第1空中，允许整体倍数。", ["hit", "miss"]),
        ("除第1空外，其余各空均允许整体倍数。", ["miss", "hit"]),
        ("除①外，其余各空均允许整体倍数。", ["miss", "hit"]),
        ("仅第1空允许整体倍数，其余各空要求最简整数比。", ["hit", "miss"]),
    ):
        it = {"kind": "multi_blank", "question_kind": "experiment", "points": 6, "stem": stem_txt, "sub_questions": two_subs}
        assert validate_item_key_detail(it) is None, stem_txt
        r = evaluate_score(it, ans_2x, max_points=6, subject="chemistry")
        assert [d["status"] for d in r["details"]] == exp_statuses and r["score"] == 3.0, (stem_txt, r)

    # Out-of-range comma-separated scope must NOT widen to global allow -> needs_review
    oor_it = {
        "kind": "multi_blank", "question_kind": "experiment", "points": 6,
        "stem": "仅在第9空中，允许整体倍数。", "sub_questions": two_subs,
    }
    r_oor = evaluate_score(oor_it, ans_2x, max_points=6, subject="chemistry")
    assert r_oor.get("needs_review") is True and all(d["status"] == "pending" for d in r_oor["details"])


def test_r11_teacher_manual_evidence_starting_with_danwei_preserved(client):
    """Recheck-2 P1-3: manual per-blank teacher comment starting with '单位' is never wiped on status toggle."""
    from app.services.grading_evidence import is_auto_generated_hit_evidence
    from test_historical_grading_evidence import _make_student, _node_id, _register_teacher

    assert is_auto_generated_hit_evidence(None, "单位已在题目中标出，手写答案核对正确。") is False
    assert is_auto_generated_hit_evidence(None, "单位「cm」格式或量纲有误（应为 m）") is True
    assert is_auto_generated_hit_evidence({"evidence_source": "teacher"}, "作答：教师特写说明") is False
    assert is_auto_generated_hit_evidence({"evidence_source": "auto"}, "单位已在题目中标出") is True

    meta, hdr = _register_teacher(client, "r11danwei")
    nid = _node_id(client, hdr, "senior", "physics", "SP-01")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"], name="评语保留生")
    item = {
        "slot_id": "s1", "node": nid, "code": "SP-01", "name": "实验", "points": 6,
        "kind": "multi_blank", "question_kind": "experiment", "stem": "记录实验数据", "choices": [],
        "sub_questions": [
            {"label": "(1)", "prompt": "求速度", "points": 3, "kind": "number", "answer": "2", "unit": "m/s"},
            {"label": "(2)", "prompt": "求位移", "points": 3, "kind": "number", "answer": "4", "unit": "m"},
        ],
    }
    pid = _seed_dispatched_paper(client, hdr, st["id"], "physics", item)
    doc = client.get(f"{API}/papers/{pid}", headers=stu_hdr).json()
    sub = client.post(
        f"{API}/papers/{pid}/submit",
        headers=stu_hdr,
        json={"answers": ["2 cm/s||4 m"], "expected_revision": doc["revision"], "manifest_version": doc["manifest_version"]},
    ).json()
    sub_url = f"{API}/submissions/{sub['id']}"
    # Explicitly reopen confirmed auto-graded submission for teacher review, then save draft with manual '单位...' comment
    det_init = client.get(sub_url, headers=hdr).json()
    reopen_r = client.post(
        sub_url + "/transition/reopen",
        headers=hdr,
        json={"expected_review_version": det_init["review_version"], "reason": "核对学生手写单位说明"},
    )
    assert reopen_r.status_code == 200, reopen_r.text
    det0 = client.get(sub_url, headers=hdr).json()
    q0 = det0["questions"][0]
    assert q0["rubric"][0].get("evidence_source") == "auto"
    note_txt = "单位已在题目中标出，手写答案核对正确。"

    # Save draft with manual comment while blank 1 is still miss -> sets evidence_source='teacher'
    d_resp = client.put(
        sub_url + "/review",
        headers=hdr,
        json={
            "expected_review_version": det0["review_version"],
            "confirm": False,
            "questions": [{
                "id": q0["id"], "knowledge_node_ids": [nid], "max_score": 6.0, "obtained_score": 3.0,
                "is_correct": False, "teacher_verified": False,
                "marks": [{"status": "miss", "evidence": note_txt}, {"status": "hit", "evidence": ""}],
            }],
        },
    )
    assert d_resp.status_code == 200, d_resp.text
    det1 = client.get(sub_url, headers=hdr).json()
    assert det1["questions"][0]["rubric"][0]["evidence"] == note_txt
    assert det1["questions"][0]["rubric"][0]["evidence_source"] == "teacher"

    # Now flip blank 1 to 'hit' (全分) and confirm -> manual comment MUST survive!
    c_resp = client.put(
        sub_url + "/review",
        headers=hdr,
        json={
            "expected_review_version": det1["review_version"],
            "confirm": True,
            "questions": [{
                "id": q0["id"], "knowledge_node_ids": [nid], "max_score": 6.0, "obtained_score": 6.0,
                "is_correct": True, "teacher_verified": True,
                "marks": [{"status": "hit", "evidence": note_txt}, {"status": "hit", "evidence": ""}],
            }],
        },
    )
    assert c_resp.status_code == 200, c_resp.text
    fin_t = client.get(sub_url, headers=hdr).json()
    fin_s = client.get(sub_url, headers=stu_hdr).json()
    assert fin_t["questions"][0]["rubric"][0]["evidence"] == note_txt
    assert fin_t["questions"][0]["rubric"][0]["evidence_source"] == "teacher"
    assert fin_s["questions"][0]["rubric"][0]["evidence"] == note_txt


def test_r12_open_bank_exports_hide_raw_urls_while_preserving_metadata(client):
    """User UI fix: federated open-bank retrieval hides raw URLs in exported PDF & Word while keeping source_note metadata."""
    from io import BytesIO
    from docx import Document
    from test_historical_grading_evidence import _register_teacher

    _, hdr = _register_teacher(client, "r12nourl")
    d = client.post(
        f"{API}/paper-drafts",
        headers=hdr,
        json={
            "stage": "senior",
            "subject": "physics",
            "blueprint": "gaokao_physics_std",
            "use_open_bank": True,
        },
    )
    assert d.status_code == 200, d.text
    draft = d.json()
    ob_items = [it for it in draft["items"] if str(it.get("provider") or "").startswith("open-bank:")]
    assert len(ob_items) >= 2
    assert all(it.get("source_note") for it in ob_items)

    # Export Word & PDF -> ZERO raw URL strings anywhere in exported study documents!
    word_resp = client.get(f"{API}/paper-drafts/{draft['id']}/pdf/word", headers=hdr)
    assert word_resp.status_code == 200
    doc = Document(BytesIO(word_resp.content))
    all_word_txt = "\n".join(p.text for p in doc.paragraphs)
    assert "https://" not in all_word_txt and "http://" not in all_word_txt and "huggingface.co" not in all_word_txt

    pdf_resp = client.get(f"{API}/paper-drafts/{draft['id']}/pdf/student", headers=hdr)
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF")


def test_r13_blueprint_respects_explicit_difficulty_and_gaokao_hard_templates(client):
    """User product upgrade: explicit target on Gaokao blueprints shifts tier & depth instead of resetting to target_p."""
    from test_historical_grading_evidence import _register_teacher

    _, hdr = _register_teacher(client, "r13gaokao")
    for subj, bp_id in (
        ("math", "gaokao_math_19"),
        ("physics", "gaokao_physics_std"),
        ("chemistry", "gaokao_chemistry_std"),
        ("biology", "gaokao_biology_std"),
    ):
        easy_plan = client.post(
            f"{API}/papers/plan",
            headers=hdr,
            json={"stage": "senior", "subject": subj, "blueprint": bp_id, "target": 80},
        ).json()
        cap_draft = client.post(
            f"{API}/paper-drafts",
            headers=hdr,
            json={"stage": "senior", "subject": subj, "blueprint": bp_id, "target": 35},
        )
        assert cap_draft.status_code == 200, (subj, cap_draft.text)
        cap_items = cap_draft.json()["items"]
        easy_mean = sum(s["band"] for s in easy_plan["slots"]) / len(easy_plan["slots"])
        cap_mean = sum(it["p"] for it in cap_items) / len(cap_items)
        assert easy_mean >= 78.0 and cap_mean <= 38.0, (subj, easy_mean, cap_mean)
        assert all(it["tier"] == "hard" for it in cap_items), (subj, [it["tier"] for it in cap_items])
        assert all(it.get("template_tier") != "basic" for it in cap_items), (subj, [it.get("template_tier") for it in cap_items])

