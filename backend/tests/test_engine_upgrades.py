"""Comprehensive verification for Analysis Engine, Judgment Engine, and Photo/OMR Pipeline upgrades."""

from __future__ import annotations

import io
import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.core.database import get_db
from app.main import app
from app.models.entities import (
    Exam,
    ExamSubmission,
    KnowledgeNode,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
)
from app.models.learning import Paper, Review
from app.services import omr
from app.services.diagnosis.cognitive import (
    bayesian_effective_mastery,
    bkt_mastery_probability,
    estimate_irt_2pl_theta,
)
from app.services.diagnosis.engine import build_student_diagnosis_report
from app.services.diagnosis.practice import practice_points
from app.services.fsrs import estimate_mistake_fsrs, schedule_mistake_review
from app.services.grading import (
    evaluate_multi_choice,
    evaluate_open_constraint,
    evaluate_score,
    formula_equal,
    reaction,
)
from app.services.grading_audit import audit_question_record
from app.services.layout import detect_question_regions_bgr
from app.services.parser import vision_parser
from app.services.variants import diagnose_numeric_error, equal, value


API = "/api/v1"


def _register(client, account: str, name: str, role: str = "teacher", tenant: str | None = None) -> dict:
    payload = {"phone_or_email": account, "full_name": name, "password": "Password123!", "role": role}
    if tenant:
        payload["tenant_name"] = tenant
    r = client.post(f"{API}/auth/register", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def _auth(token: str, portal: str = "teacher") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Portal": portal}


# ==================== Batch 1: Judgment Engine ====================


def test_open_constraint_ln_and_abs_bug_fixes():
    # Natural log ln(x) must pass f(1)=0, f(e)=1 (previously broken by ln -> log10 rewrite!)
    item_ln = {
        "kind": "open_constraint",
        "points": 5,
        "open_constraints": {
            "var": "x",
            "point_values": [[1, 0], [2.718281828, 1]],
            "strictly_increasing_on": [0.5, 5],
        },
    }
    res_ln = evaluate_open_constraint(item_ln, "ln(x)", 5.0)
    assert res_ln["correct"] is True and res_ln["score"] == 5.0, res_ln

    # Base-10 log(x) passes f(10)=1, fails f(e)=1
    res_log10 = evaluate_open_constraint(item_ln, "log(x)", 5.0)
    assert res_log10["correct"] is False

    # Absolute value |x| must parse cleanly (previously failed because 'Abs' wasn't in _SAFE_FUNCS!)
    item_abs = {
        "kind": "open_constraint",
        "points": 5,
        "open_constraints": {"var": "x", "parity": "even", "point_values": [[0, 1], [-2, 3]]},
    }
    res_abs = evaluate_open_constraint(item_abs, "|x| + 1", 5.0)
    assert res_abs["correct"] is True and res_abs["score"] == 5.0, res_abs

    # Injection remains blocked
    bad = evaluate_open_constraint(item_abs, "__import__('os').system('id')", 5.0)
    assert bad["correct"] is False and bad["error_type"] == "作答格式不规范"


def test_numeric_scientific_irrational_units_tolerance_and_error_diagnosis():
    # Scientific notation & negative exponents
    assert equal("1.5e-3", "0.0015")
    assert equal("2×10^-6", "2e-6")
    assert equal(r"2 \times 10^{-6}", "0.000002")
    # Irrationals, pi, Unicode radical, implicit mult
    assert equal(r"2\sqrt{3}", "2*sqrt(3)")
    assert equal("√3", "sqrt(3)")
    assert equal("2√3", "sqrt(12)")
    assert equal("3π", "3*pi")
    assert equal(r"\frac{\pi}{2}", "pi/2")
    # Compound, symbol, superscript, and Chinese units
    assert equal("72 km/h", "20", "m/s")
    assert equal("10 米/秒", "10", "m/s")
    assert equal("10 m·s⁻¹", "10", "m/s")
    assert equal("2 mol·L⁻¹", "2", "mol/L")
    assert equal("1 kΩ", "1000", "ohm")
    assert equal("500 mL", "0.5", "L")
    assert equal("20 m/s", "72 km/h")
    # Tolerance support
    assert not equal("0.333", "1/3")
    assert equal("0.333", "1/3", rel_tol=0.01)

    # Structured numeric error diagnosis
    assert diagnose_numeric_error("-10", "10", "m/s")[0] == "符号错误"
    assert diagnose_numeric_error("100", "10", "m/s")[0] == "单位换算疏漏"
    assert diagnose_numeric_error("10 kg", "10", "m/s")[0] == "单位换算疏漏"
    assert diagnose_numeric_error("5", "10")[0] == "公式系数遗漏"
    assert diagnose_numeric_error("9.9", "10")[0] == "精度/近似处理偏差"
    assert diagnose_numeric_error("42", "10")[0] == "计算失误"


def test_formula_implicit_mult_latex_and_nonlinear_equivalence():
    assert formula_equal("F = ma", "F = m*a")
    assert formula_equal("v0t + 1/2at^2", "v0*t + 1/2*a*t^2")
    assert formula_equal(r"\frac{1}{2}at^2 + v_0t", "v0*t + 0.5*a*t^2")
    assert formula_equal(r"\sin(\pi/6)", "1/2")
    assert formula_equal("v^2 = 2gh", "v = sqrt(2*g*h)")
    assert not formula_equal("v^2 = gh", "v = sqrt(2*g*h)")


def test_chemistry_hydrates_organic_and_conditions():
    assert reaction("2H2 + O2 =点燃= 2H2O") == reaction("2H2 + O2 -> 2H2O")
    assert reaction("CuSO4·5H2O --△--> CuSO4 + 5H2O") == reaction("CuSO4·5H2O -> CuSO4 + 5H2O")
    assert reaction("CH2=CH2 + H2 --催化剂--> CH3-CH3") == reaction("C2H4 + H2 -> C2H6")
    res_unbal = evaluate_score({"kind": "reaction", "key": "2H2 + O2 -> 2H2O", "points": 4}, "H2 + O2 -> H2O")
    assert res_unbal["correct"] is False
    assert res_unbal["error_type"] == "化学用语/配平错误"


def test_choice_multi_choice_interval_text_and_online_error_type(client):
    # Choice wrappers & subject-aware multi-choice scoring
    mc_math = evaluate_score(
        {"kind": "choice", "question_kind": "multi_choice", "key": "ABC", "points": 6, "partial_credit": True},
        "选A和B",
        subject="math",
    )
    assert mc_math["correct"] is False and mc_math["score"] == 4.0 and mc_math["error_type"] == "多选漏选/条件遗漏"
    mc_phys = evaluate_score(
        {"kind": "choice", "question_kind": "multi_choice", "key": "ABC", "points": 6, "partial_credit": True},
        "(A)(B)",
        subject="physics",
    )
    assert mc_phys["correct"] is False and mc_phys["score"] == 3.0 and mc_phys["error_type"] == "多选漏选/条件遗漏"
    mc_ok = evaluate_score(
        {"kind": "choice", "question_kind": "multi_choice", "key": "AB", "points": 6},
        "答案：B、A",
        subject="physics",
    )
    assert mc_ok["correct"] is True and mc_ok["score"] == 6.0 and mc_ok["error_type"] is None

    # Interval endpoint error vs range error
    iv_end = evaluate_score({"kind": "interval", "key": "[1, 3)", "points": 5}, "(1, 3)")
    assert iv_end["correct"] is False and iv_end["error_type"] == "边界条件/区间端点遗漏"

    # Text normalization tolerance
    txt_ok = evaluate_score({"kind": "text", "key": "增大，不变|变大,不变", "points": 4}, "增大, 不变。")
    assert txt_ok["correct"] is True

    # End-to-end online submission records structured error_type (NOT raw "答案不符")
    t = _register(client, "eng_b1@test.com", "判分师", "teacher", "判分班")
    th = _auth(t["access_token"])
    cid = client.get(f"{API}/classrooms", headers=th).json()[0]["id"]
    st = client.post(
        f"{API}/students", headers=th, json={"name": "小判", "classroom_id": cid, "stage": "senior", "grade_label": "高一"}
    ).json()
    client.put(f"{API}/students/{st['id']}/pin", headers=th, json={"pin": "123456"})
    sh = _auth(client.post(f"{API}/auth/study", json={"sid": st["sid"], "pin": "123456"}).json()["access_token"], "student")
    p = client.post(
        f"{API}/papers",
        headers=th,
        json={"subject": "physics", "student_id": st["id"], "mode": "single", "paper_format": "all_blank", "count": 2},
    ).json()[0]
    sub = client.post(f"{API}/papers/{p['id']}/submit", headers=sh, json={"answers": ["-999999", "not_a_number"]}).json()
    err_types = {q["error_type"] for q in sub["questions"]}
    assert "答案不符" not in err_types
    assert "作答格式不规范" in err_types


# ==================== Batch 2: Analysis Engine ====================


def test_bkt_session_boundaries_asymmetry_and_forgetting():
    # Two misses inside the SAME exam should yield lower mastery than two misses split across sessions with learning gaps
    same_exam = bkt_mastery_probability([(False, 0.0, False, 1, 0), (False, 0.0, False, 1, 0)], difficulty=3)[0]
    assert same_exam < 15.0
    # Old mastery decays over 150 days toward prior compared to fresh mastery
    fresh = bkt_mastery_probability([(True, 1.0, False, 1, 2), (True, 1.0, False, 2, 0)], difficulty=3)[0]
    stale = bkt_mastery_probability([(True, 1.0, False, 1, 180), (True, 1.0, False, 2, 150)], difficulty=3)[0]
    assert fresh > stale + 8.0


def test_irt_3pl_time_weighting_and_guessing():
    # Recent improvement (old 0 -> recent 1) must yield higher theta than recent decline (old 1 -> recent 0)
    improving = estimate_irt_2pl_theta([(0.0, 3, False, 120), (0.0, 3, False, 120), (1.0, 3, False, 1), (1.0, 3, False, 1)])
    declining = estimate_irt_2pl_theta([(1.0, 3, False, 120), (1.0, 3, False, 120), (0.0, 3, False, 1), (0.0, 3, False, 1)])
    assert improving["irt_model"] == "IRT-3PL"
    assert improving["irt_theta"] > declining["irt_theta"] + 0.4

    # 3PL choice guessing discounts lucky 1-choice hits vs verified open-ended solves
    choice_res = estimate_irt_2pl_theta([(1.0, 4, True, 0), (1.0, 4, True, 0)])
    open_res = estimate_irt_2pl_theta([(1.0, 4, False, 0), (1.0, 4, False, 0)])
    assert open_res["irt_theta"] > choice_res["irt_theta"]


def test_bayesian_effective_mastery_ranking_stage_isolation_and_fsrs(client):
    # 1 lucky choice hit (100%) has lower effective_mastery than 4/4 open solves (100%)
    lucky_eff = bayesian_effective_mastery(100.0, 1, 60.0, difficulty=4, choice_only=True)
    solid_eff = bayesian_effective_mastery(100.0, 4, 95.0, difficulty=4, choice_only=False)
    assert lucky_eff < 80.0 and solid_eff > 90.0

    # Chronic 0/3 failure has lower effective_mastery than single 0/1 slip -> ranks higher priority!
    chronic_eff = bayesian_effective_mastery(0.0, 3, 5.0, difficulty=3, choice_only=False)
    single_slip_eff = bayesian_effective_mastery(0.0, 1, 20.0, difficulty=3, choice_only=False)
    assert chronic_eff < single_slip_eff

    # End-to-end diagnosis: debiased 5-dim abilities, stage isolation, habit-error prereq skip, stateful FSRS ratings
    t = _register(client, "eng_b2@test.com", "诊断师", "teacher", "诊断班")
    th = _auth(t["access_token"])
    cid = client.get(f"{API}/classrooms", headers=th).json()[0]["id"]
    st_json = client.post(
        f"{API}/students", headers=th, json={"name": "小析", "classroom_id": cid, "stage": "senior", "grade_label": "高二"}
    ).json()
    client.put(f"{API}/students/{st_json['id']}/pin", headers=th, json={"pin": "123456"})
    sh = _auth(client.post(f"{API}/auth/study", json={"sid": st_json["sid"], "pin": "123456"}).json()["access_token"], "student")

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        st = db.get(Student, st_json["id"])
        sr_nodes = db.query(KnowledgeNode).filter_by(stage="senior", subject="physics").order_by(KnowledgeNode.code).all()
        jr_node = db.query(KnowledgeNode).filter_by(stage="junior", subject="physics").first()
        n_chronic, n_single = sr_nodes[0], sr_nodes[1]

        # Insert an old junior-stage exam -> must be excluded by stage isolation!
        ex_jr = Exam(
            tenant_id=st.tenant_id, classroom_id=st.classroom_id, title="初三旧卷",
            stage="junior", subject="physics", source_mode="free_photo",
            exam_date=date.today() - timedelta(days=5), total_score=10.0, created_by=t["user"]["id"],
        )
        db.add(ex_jr)
        db.flush()
        sub_jr = ExamSubmission(
            tenant_id=st.tenant_id, exam_id=ex_jr.id, student_id=st.id,
            uploaded_by=t["user"]["id"], uploader_role="teacher", status="confirmed",
            total_obtained=0.0, total_max=10.0, parser_provider="local",
        )
        db.add(sub_jr)
        db.flush()
        qr_jr = QuestionRecord(
            submission_id=sub_jr.id, order_index=1, question_no="1", question_type="fill",
            stem_latex="初中物理旧题", student_answer_summary="0", max_score=10.0, obtained_score=0.0,
            is_correct=False, error_type="计算失误", confidence=1.0, teacher_verified=True,
        )
        db.add(qr_jr)
        db.flush()
        db.add(QuestionKnowledgeLink(question_record_id=qr_jr.id, knowledge_node_id=jr_node.id, weight=1.0))

        # Insert confirmed senior exams: n_chronic missed 3 times, n_single missed 1 time
        first_wrong_qid = None
        for idx_e in range(3):
            ex = Exam(
                tenant_id=st.tenant_id, classroom_id=st.classroom_id, title=f"高二测验{idx_e+1}",
                stage="senior", subject="physics", source_mode="free_photo",
                exam_date=date.today() - timedelta(days=6 - idx_e * 2), total_score=10.0, created_by=t["user"]["id"],
            )
            db.add(ex)
            db.flush()
            sub = ExamSubmission(
                tenant_id=st.tenant_id, exam_id=ex.id, student_id=st.id,
                uploaded_by=t["user"]["id"], uploader_role="teacher", status="confirmed",
                total_obtained=0.0, total_max=10.0, parser_provider="local",
            )
            db.add(sub)
            db.flush()
            qr = QuestionRecord(
                submission_id=sub.id, order_index=1, question_no="1", question_type="fill",
                stem_latex="已知物体质量求加速度", student_answer_summary="0", max_score=5.0, obtained_score=0.0,
                is_correct=False, error_type="符号错误", confidence=1.0, teacher_verified=True,
            )
            db.add(qr)
            db.flush()
            if first_wrong_qid is None:
                first_wrong_qid = qr.id
            db.add(QuestionKnowledgeLink(question_record_id=qr.id, knowledge_node_id=n_chronic.id, weight=1.0))
            if idx_e == 0:
                qr2 = QuestionRecord(
                    submission_id=sub.id, order_index=2, question_no="2", question_type="fill",
                    stem_latex="求物体末速度大小", student_answer_summary="0", max_score=5.0, obtained_score=0.0,
                    is_correct=False, error_type="概念理解偏差", confidence=1.0, teacher_verified=True,
                )
                db.add(qr2)
                db.flush()
                db.add(QuestionKnowledgeLink(question_record_id=qr2.id, knowledge_node_id=n_single.id, weight=1.0))
        db.commit()

        report = build_student_diagnosis_report(db, st, "physics")
        assert report.submission_count == 3  # junior exam excluded!
        assert report.weak_points[0].knowledge_node_id == n_chronic.id  # 0/3 outranks 0/1!
        assert report.weak_points[0].effective_mastery < report.weak_points[1].effective_mastery
        # Pure habit error node (n_chronic with only '符号错误') must NOT spawn false prerequisite root causes
        assert all(rc.target_node_id != n_chronic.id for rc in report.root_causes)
        # Practice points also prioritize chronic weakness over single slip
        pp = practice_points(db, st, "physics")
        assert pp[0]["knowledge_node_id"] == n_chronic.id
    finally:
        gen.close()

    # Stateful FSRS-5 feedback ratings: 'again' vs 'easy'
    r_again = client.post(f"{API}/questions/{first_wrong_qid}/practice", headers=sh, json={"rating": "again"})
    assert r_again.status_code == 200
    assert r_again.json() == (date.today() + timedelta(days=1)).isoformat()
    gen2 = app.dependency_overrides[get_db]()
    db2 = next(gen2)
    try:
        rev = db2.get(Review, first_wrong_qid)
        assert rev is not None and rev.lapses == 1 and rev.step == 0 and rev.last_reviewed == date.today()
        assert rev.stability is not None and rev.difficulty is not None
        # Re-open due date to today to test 'easy' rating jump
        rev.due = date.today()
        db2.commit()
    finally:
        gen2.close()
    r_easy = client.post(f"{API}/questions/{first_wrong_qid}/practice", headers=sh, json={"rating": "easy"})
    assert r_easy.status_code == 200
    easy_due = date.fromisoformat(r_easy.json())
    assert (easy_due - date.today()).days >= 3


# ==================== Batch 3: Photo Layout, OCR Audit, VLM, Cache, Step Photo, OMR ====================


def test_dual_column_layout_with_dashed_fold_and_uneven_shadow():
    # Create a 1600x1100 two-column A3-like scan with a central dashed fold line and left-to-right lighting shadow
    h, w = 1100, 1600
    img = np.full((h, w, 3), 245, dtype=np.uint8)
    # Apply uneven shadow gradient across the page (brightness drops to 0.55 on left)
    grad = np.linspace(0.58, 0.98, w, dtype=np.float32)[None, :, None]
    img = np.clip(img * grad, 0, 255).astype(np.uint8)
    # Draw thin dashed fold line at x = w // 2
    for y in range(40, h - 40, 24):
        cv2.line(img, (w // 2, y), (w // 2, y + 10), (130, 130, 130), 2)
    # Draw 3 question blocks in left column and 3 in right column
    for top in (140, 440, 740):
        cv2.rectangle(img, (110, top), (710, top + 90), (20, 20, 20), -1)
        cv2.rectangle(img, (890, top), (1490, top + 90), (20, 20, 20), -1)

    blocks = detect_question_regions_bgr(img, max_blocks=16)
    assert len(blocks) == 6, f"Expected 6 dual-column blocks, got {len(blocks)}: {blocks}"
    assert [b["column"] for b in blocks] == [1, 1, 1, 2, 2, 2]
    assert [b["order"] for b in blocks] == [1, 2, 3, 4, 5, 6]
    # Left column boxes stay left of center; right column boxes stay right of center
    assert all(b["box"][2] <= 530 for b in blocks[:3])
    assert all(b["box"][0] >= 470 for b in blocks[3:])


def test_smart_dual_channel_ocr_audit_and_safe_sympy_verify():
    # Safe zero-sympify arithmetic check supports fractions and Unicode ops
    assert vision_parser.sympy_verify_arithmetic(r"\frac{1}{2} + 0.5 = 1") is True
    assert vision_parser.sympy_verify_arithmetic("2×10^-2 = 0.02") is True
    assert vision_parser.sympy_verify_arithmetic("3+4=9") is False

    # Full-block OCR + natural-language VLM summary must NOT false-flag dual_channel_mismatch
    flags_ok = audit_question_record(
        obtained_score=4.0,
        max_score=4.0,
        confidence=0.92,
        vlm_answer="学生选B，正确答案为B",
        local_ocr_answer="1. (4分) 关于加速度下列说法正确的是()\nA. 速度越大加速度越大\nB. 加速度表示速度变化快慢\n学生手写：B",
        question_type="choice",
    )
    assert not any(f["code"] == "dual_channel_mismatch" for f in flags_ok), flags_ok

    # Real conflict between concise extracted answers MUST still flag dual_channel_mismatch
    flags_conflict = audit_question_record(
        obtained_score=0.0,
        max_score=4.0,
        confidence=0.92,
        vlm_answer="学生选A，正确答案为C",
        local_ocr_answer="选B",
        question_type="choice",
    )
    assert any(f["code"] == "dual_channel_mismatch" for f in flags_conflict), flags_conflict


def test_vlm_no_rubric_red_score_and_node_selection_and_honest_step_photo(client, monkeypatch, tmp_path):
    # 1. Node selection keeps >80 nodes without silent truncation
    many_nodes = [SimpleNamespace(code=f"SP-{i:03d}", module="力学", chapter="运动", name=f"考点{i}") for i in range(1, 105)]
    picked = vision_parser._select_relevant_nodes(many_nodes, "力学 考点99", limit=120)
    assert len(picked) == 104 and any(n.code == "SP-099" for n in picked)

    # 2. Real graded paper with red_score and NO printed rubric keeps red_score & reasonable confidence (not 0!)
    pq_red = vision_parser._raw_question_to_parsed(
        {
            "question_no": "1",
            "question_type": "calculation",
            "stem_latex": "求加速度",
            "student_answer_summary": "列式正确，得 4/5 分",
            "max_score": 5.0,
            "red_score": 4.0,
            "rubric": [],
            "confidence": 0.90,
            "knowledge_codes": ["SP-01"],
        },
        1,
        {"SP-01"},
        1,
        [20, 20, 900, 200],
        None,
    )
    assert pq_red.obtained_score == 4.0 and pq_red.confidence >= 0.80

    # 3. Unmarked sheet with obtained_score and NO rubric preserves score, caps confidence <= 0.78 for review
    pq_unmarked = vision_parser._raw_question_to_parsed(
        {
            "question_no": "2",
            "question_type": "fill",
            "stem_latex": "求位移",
            "student_answer_summary": "10",
            "max_score": 5.0,
            "red_score": None,
            "obtained_score": 5.0,
            "rubric": [],
            "confidence": 0.95,
            "knowledge_codes": ["SP-01"],
        },
        2,
        {"SP-01"},
        1,
        [20, 220, 900, 400],
        None,
    )
    assert pq_unmarked.obtained_score == 5.0 and pq_unmarked.confidence <= 0.78

    # 4. Honest offline step-photo fallback: never fabricates hit/partial scores
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(get_settings(), "VISION_API_KEY", "")
    t = _register(client, "eng_b3@test.com", "阅卷师", "teacher", "阅卷班")
    th = _auth(t["access_token"])
    cid = client.get(f"{API}/classrooms", headers=th).json()[0]["id"]
    st = client.post(
        f"{API}/students", headers=th, json={"name": "小手写", "classroom_id": cid, "stage": "senior", "grade_label": "高二"}
    ).json()
    p = client.post(
        f"{API}/papers",
        headers=th,
        json={"student_id": st["id"], "subject": "physics", "paper_format": "all_essay", "count": 1},
    ).json()[0]
    img = Image.new("RGB", (400, 300), "white")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    res = client.post(
        f"{API}/papers/{p['id']}/grade-step-photo",
        headers=th,
        data={"item_index": "0"},
        files={"file": ("hand.jpg", buf.getvalue(), "image/jpeg")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["auto_graded"] is False
    assert body["earned_score"] is None
    assert all(h["status"] == "pending" for h in body["hits"])


def test_omr_multi_choice_and_over_20_questions():
    # Render a 26-question 2-column OMR card with both single-choice and multi-choice bubbles
    fake_items = [{"choices": ["1", "2", "3", "4"]} for _ in range(26)]
    fake_paper = SimpleNamespace(id=77, token="OMR-TEST-26-MULTI", items=fake_items)
    img = omr.card(fake_paper, "SID0077")
    draw = ImageDraw.Draw(img)
    expected = ["A"] * 20 + ["B", "C", "D", "AC", "BCD", "AB"]
    multi_indices = {23, 24}  # Q24 (AC) and Q25 (BCD) are true multi-choice; Q26 (AB) is single-choice double-mark!
    for i, ans in enumerate(expected):
        pts = omr.centers(i, total=26)
        for ch in ans:
            x, y = pts["ABCD".index(ch)]
            draw.ellipse((x - 14, y - 14, x + 14, y + 14), fill=15)

    ok, jpg = cv2.imencode(".jpg", np.array(img), [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    assert ok
    token, aligned, _ = omr.scan_aligned(jpg.tobytes())
    assert token == "OMR-TEST-26-MULTI"
    answers, confs = omr.read_bubbles(aligned, total=26, multi_choice_indices=multi_indices)
    assert answers == expected
    assert confs[23] == 0.99 and confs[24] == 0.99  # Clean multi-choice bubbles -> high confidence!
    assert confs[25] == 0.45  # Double-marked single-choice -> flagged ambiguous!
