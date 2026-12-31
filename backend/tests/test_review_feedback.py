"""Authoritative review scoring consistency, multi-blank validation, role-safe feedback, and raw-LaTeX cleanup tests."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from app.core.config import get_settings
from app.models.entities import (
    Exam,
    ExamSubmission,
    QuestionKnowledgeLink,
    QuestionRecord,
    Student,
    StudentParentLink,
    TenantMembership,
    User,
    utcnow,
)
from app.models.learning import Assignment, Evidence, Paper, Review
from tests.test_v124_scenario_reliability import (
    API,
    _db,
    _legacy_bad_sp01_item,
    _legacy_bad_sp10_item,
    _make_student,
    _node_id,
    _register_teacher,
)


def _create_bound_parent(client, teacher_hdr, student_id, suffix="p1"):
    # Register parent user and bind via student's invite/parent link directly in test DB
    phone = f"parent_{suffix}_{uuid4().hex[:6]}@test.local"
    r = client.post(
        f"{API}/auth/register",
        json={"phone_or_email": phone, "password": "Password123!", "full_name": f"家长{suffix}", "default_portal": "parent"},
    )
    assert r.status_code == 200, r.text
    p_tok = r.json()["access_token"]
    p_uid = r.json()["user"]["id"]
    with _db() as db:
        db.add(StudentParentLink(student_id=student_id, parent_user_id=p_uid, relation_label="家长"))
        db.commit()
    return p_uid, {"Authorization": f"Bearer {p_tok}"}


def test_multiblank_review_4_to_6_validation_and_atomic_rollback(client):
    """4/8 -> 6/8 without marks => 422; marks sum 6 + score 8 => 422 & zero partial writes; hit/hit/miss/hit + 6 => 200 (6/8)."""
    meta, hdr = _register_teacher(client, "mb68")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"])
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    p = client.post(
        f"{API}/papers", headers=hdr,
        json={"student_id": st["id"], "mode": "single", "subject": "physics", "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    mb_item = {
        "slot_id": "s1",
        "node": sp01_id,
        "code": "SP-01",
        "name": "匀变速",
        "kind": "multi_blank",
        "question_kind": "experiment",
        "stem": "光电门四空测试。",
        "points": 8,
        "choices": [],
        "key": "0.5||2.0||2.5||窄",
        "unit": "",
        "solution": "0.5; 2.0; 2.5; 窄",
        "sub_questions": [
            {"label": "(1)", "prompt": "第一空速度 $v_1 = \\frac{d}{t_1}$ 的测量数值为", "kind": "number", "answer": "0.5", "unit": "m/s", "points": 2},
            {"label": "(2)", "prompt": "第二空速度 $v_2 = \\frac{d}{t_2}$ 的测量数值为", "kind": "number", "answer": "2.0", "unit": "m/s", "points": 2},
            {"label": "(3)", "prompt": "第三空加速度 $a = \\frac{v_2^2 - v_1^2}{2L}$ 为", "kind": "number", "answer": "2.5", "unit": "m/s^2", "points": 2},
            {"label": "(4)", "prompt": "减小误差应选用更窄还是更宽的遮光条", "kind": "text", "answer": "窄", "points": 2},
        ],
    }
    with _db() as db:
        prow = db.get(Paper, p["id"])
        prow.items = [mb_item]
        db.commit()

    doc = client.get(f"{API}/papers/{p['id']}", headers=stu_hdr).json()
    sub = client.post(
        f"{API}/papers/{p['id']}/submit", headers=stu_hdr,
        json={"answers": ["0.5 || 2.0 || 9.9 || 宽"], "expected_revision": doc["revision"], "manifest_version": doc["manifest_version"]},
    ).json()
    assert sub["status"] == "confirmed" and sub["total_obtained"] == 4.0
    # Section 7 check: hit names MUST NOT contain truncated unbalanced LaTeX '$'
    for h in sub["questions"][0]["rubric"]:
        assert h["name"].count("$") % 2 == 0 and "$" not in h["name"]
        assert h.get("prompt")

    # Reopen for teacher review
    det0 = client.get(f"{API}/submissions/{sub['id']}", headers=hdr).json()
    assert client.post(
        f"{API}/submissions/{sub['id']}/transition/reopen", headers=hdr,
        json={"reason": "核对实验题第四空得分", "expected_review_version": det0["review_version"]},
    ).status_code == 200
    det = client.get(f"{API}/submissions/{sub['id']}", headers=hdr).json()
    q0 = det["questions"][0]

    # 1) Total-only 6/8 without marks -> 422!
    r_no_marks = client.put(
        f"{API}/submissions/{sub['id']}/review", headers=hdr,
        json={
            "expected_review_version": det["review_version"],
            "confirm": True,
            "questions": [{**q0, "obtained_score": 6.0, "is_correct": False, "marks": None}],
        },
    )
    assert r_no_marks.status_code == 422 and "第 1 题" in r_no_marks.text

    # 2) Marks sum 6 (hit/hit/miss/hit), obtained_score 8 -> 422 & zero partial DB writes!
    r_mismatch = client.put(
        f"{API}/submissions/{sub['id']}/review", headers=hdr,
        json={
            "expected_review_version": det["review_version"],
            "confirm": True,
            "questions": [{
                **q0,
                "obtained_score": 8.0,
                "is_correct": True,
                "marks": [
                    {"status": "hit", "evidence": ""},
                    {"status": "hit", "evidence": ""},
                    {"status": "miss", "evidence": "加速度计算错"},
                    {"status": "hit", "evidence": "第四空核对通过"},
                ],
            }],
        },
    )
    assert r_mismatch.status_code == 422 and "第 1 题" in r_mismatch.text
    after_fail = client.get(f"{API}/submissions/{sub['id']}", headers=hdr).json()
    assert after_fail["status"] == "review_needed" and after_fail["total_obtained"] == 4.0

    # 3) Consistent marks hit/hit/miss/hit + obtained_score 6.0 -> 200 (6/8)!
    r_ok = client.put(
        f"{API}/submissions/{sub['id']}/review", headers=hdr,
        json={
            "expected_review_version": after_fail["review_version"],
            "confirm": True,
            "questions": [{
                **q0,
                "obtained_score": 6.0,
                "is_correct": False,
                "marks": [
                    {"status": "hit", "evidence": ""},
                    {"status": "hit", "evidence": ""},
                    {"status": "miss", "evidence": "加速度计算错"},
                    {"status": "hit", "evidence": "第四空核对通过"},
                ],
            }],
        },
    )
    assert r_ok.status_code == 200, r_ok.text
    fin = r_ok.json()
    assert fin["status"] == "confirmed" and fin["total_obtained"] == 6.0
    assert [h["score"] for h in fin["questions"][0]["rubric"]] == [2.0, 2.0, 0.0, 2.0]


def test_legacy_sp10_and_sp01_teacher_correction_withholds_stale_feedback_for_student_and_parent(client):
    """After teacher corrects legacy SP-10 (3/6 -> 6/6) and SP-01 (4/8 -> 8/8), student & parent see ZERO stale keys/errors."""
    meta, hdr = _register_teacher(client, "corr")
    st, stu_hdr = _make_student(client, hdr, meta["classroom_id"])
    _, par_hdr = _create_bound_parent(client, hdr, st["id"], "corrp")
    sp10_id = _node_id(client, hdr, "senior", "physics", "SP-10")
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")

    with _db() as db:
        ex = Exam(
            tenant_id=meta["tenant_id"], classroom_id=meta["classroom_id"],
            title="历史电路与光电门旧卷", stage="senior", subject="physics", source_mode="single",
            total_score=14.0, created_by=meta["user"]["id"],
        )
        db.add(ex)
        db.flush()
        sub = ExamSubmission(
            tenant_id=meta["tenant_id"], exam_id=ex.id, student_id=st["id"],
            uploaded_by=meta["user"]["id"], uploader_role="student", status="confirmed",
            total_obtained=7.0, total_max=14.0, parser_provider="local",
        )
        db.add(sub)
        db.flush()
        it10 = {**_legacy_bad_sp10_item(sp10_id), "slot_id": "s1"}
        it01 = {**_legacy_bad_sp01_item(sp01_id), "slot_id": "s2"}
        db.add(Paper(student_id=st["id"], exam_id=ex.id, submission_id=sub.id, items=[it10, it01], token="corrtok" + uuid4().hex[:8]))

        q1 = QuestionRecord(
            submission_id=sub.id, order_index=1, question_no="1", question_type="choice",
            stem_latex=it10["stem"], student_answer_summary="AC", max_score=6.0, obtained_score=3.0,
            is_correct=False, error_type="多选漏选", ai_analysis="【自动判分诊断】漏选 B，少选得 3 分。参考答案 ABC",
            confidence=1.0, slot_id="s1",
        )
        q1.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=sp10_id, weight=1.0))
        q2 = QuestionRecord(
            submission_id=sub.id, order_index=2, question_no="2", question_type="fill",
            stem_latex=it01["stem"], student_answer_summary="0.4||1.25||1.0957||窄", max_score=8.0, obtained_score=4.0,
            is_correct=False, error_type="计算失误", ai_analysis="【自动判分诊断】答对 2/4 空。参考速度 1.2 m/s，加速度 1.0 m/s²",
            confidence=1.0, slot_id="s2",
        )
        q2.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=sp01_id, weight=1.0))
        q2.evidence = Evidence(
            page=1,
            hits=[
                {"name": "(1)", "points": 2, "status": "hit", "score": 2.0, "evidence": ""},
                {"name": "(2)", "points": 2, "status": "miss", "score": 0.0, "evidence": "参考答案 1.2"},
                {"name": "(3)", "points": 2, "status": "miss", "score": 0.0, "evidence": "参考答案 1.0"},
                {"name": "(4)", "points": 2, "status": "hit", "score": 2.0, "evidence": ""},
            ],
        )
        db.add_all([q1, q2])
        db.flush()
        db.add(Review(question_id=q1.id, step=0, due=utcnow().date()))
        db.add(Review(question_id=q2.id, step=0, due=utcnow().date()))
        db.commit()
        sub_id, q1_id, q2_id = sub.id, q1.id, q2.id

    # Before teacher correction: student & parent MUST see pending_key_review, ai_analysis=None, rubric=[], NO stale errors!
    for role_hdr in (stu_hdr, par_hdr):
        pre = client.get(f"{API}/submissions/{sub_id}", headers=role_hdr).json()
        for q_out in pre["questions"]:
            assert q_out["feedback_state"] == "pending_key_review"
            assert q_out["counts_for_mastery"] is False
            assert q_out["answer_state"] == "withheld"
            assert q_out["ai_analysis"] is None
            assert q_out["rubric"] == []
            assert q_out["grading_meta"] is None

    # Teacher reopens -> trying to confirm unchanged without resolution_reason MUST fail 422!
    t_pre = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()
    assert client.post(
        f"{API}/submissions/{sub_id}/transition/reopen", headers=hdr,
        json={"reason": "核对历史错题", "expected_review_version": t_pre["review_version"]},
    ).status_code == 200
    t_open = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()
    r_blind = client.put(
        f"{API}/submissions/{sub_id}/review", headers=hdr,
        json={"expected_review_version": t_open["review_version"], "confirm": True, "questions": t_open["questions"]},
    )
    assert r_blind.status_code == 422

    # Teacher corrects Q1 -> 6/6 and Q2 -> 8/8 (with full-score sync across all 4 blanks) and confirms
    r_fix = client.put(
        f"{API}/submissions/{sub_id}/review", headers=hdr,
        json={
            "expected_review_version": t_open["review_version"],
            "confirm": True,
            "questions": [
                {**t_open["questions"][0], "obtained_score": 6.0, "is_correct": True, "error_type": None, "teacher_note": "最大功率实为 4.5 W，选 AC 满分。"},
                {**t_open["questions"][1], "obtained_score": 8.0, "is_correct": True, "error_type": None, "marks": [{"status": "hit", "evidence": ""} for _ in range(4)], "teacher_note": "按题干读数核算，四空全部正确。"},
            ],
        },
    )
    assert r_fix.status_code == 200, r_fix.text
    fixed = r_fix.json()
    assert fixed["status"] == "confirmed" and fixed["total_obtained"] == 14.0
    assert [h["score"] for h in fixed["questions"][1]["rubric"]] == [2.0, 2.0, 2.0, 2.0]

    # Student & parent re-login views: clean corrected feedback, ZERO stale text, answer_state still withheld for corrupt key!
    for role_hdr in (stu_hdr, par_hdr):
        post = client.get(f"{API}/submissions/{sub_id}", headers=role_hdr).json()
        assert post["total_obtained"] == 14.0
        for q_out in post["questions"]:
            assert q_out["feedback_state"] == "corrected"
            assert q_out["counts_for_mastery"] is True
            assert q_out["answer_state"] == "withheld"
            blob = f"{q_out.get('display_analysis') or ''} {q_out.get('ai_analysis') or ''} {q_out.get('rubric')}"
            for forbidden in ("漏选 B", "少选得 3 分", "答对 2/4 空", "1.2", "1.0"):
                assert forbidden not in blob, (forbidden, blob)
        assert client.get(f"{API}/students/{st['id']}/mistakes?subject=physics", headers=role_hdr).json() == []

    # Review queue cleaned and restart/re-read stays resolved (never re-suspends!)
    with _db() as db:
        assert db.get(Review, q1_id) is None and db.get(Review, q2_id) is None
    re_t = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()
    assert all((q["grading_meta"] or {}).get("assessment") == "resolved" for q in re_t["questions"])


def test_section8c_role_permissions_single_blank_pipes_and_prod_demo_rejection(client, monkeypatch):
    """Verify multi-role allow/deny boundaries, preserve |x| on single-blank display_parts, and reject demo in production."""
    meta1, hdr1 = _register_teacher(client, "perm1")
    st1, stu1_hdr = _make_student(client, hdr1, meta1["classroom_id"], name="学生一")
    st2, stu2_hdr = _make_student(client, hdr1, meta1["classroom_id"], name="同班同学")
    par_uid, par_hdr = _create_bound_parent(client, hdr1, st1["id"], "bp")
    meta_other, hdr_other = _register_teacher(client, "perm2")

    # Add same-tenant math-only teacher (no physics assignment) & a physics teacher whose assignment gets revoked
    math_t = client.post(
        f"{API}/auth/register",
        json={"phone_or_email": f"mt_{uuid4().hex[:6]}@t.local", "password": "Password123!", "full_name": "数学师", "default_portal": "teacher"},
    ).json()
    rev_t = client.post(
        f"{API}/auth/register",
        json={"phone_or_email": f"rt_{uuid4().hex[:6]}@t.local", "password": "Password123!", "full_name": "撤权师", "default_portal": "teacher"},
    ).json()
    with _db() as db:
        db.add(TenantMembership(tenant_id=meta1["tenant_id"], user_id=math_t["user"]["id"], role="teacher"))
        db.add(TenantMembership(tenant_id=meta1["tenant_id"], user_id=rev_t["user"]["id"], role="teacher"))
        db.add(Assignment(tenant_id=meta1["tenant_id"], teacher_id=math_t["user"]["id"], scope="classroom", target_id=meta1["classroom_id"], subject="math"))
        a_rev = Assignment(tenant_id=meta1["tenant_id"], teacher_id=rev_t["user"]["id"], scope="classroom", target_id=meta1["classroom_id"], subject="physics")
        db.add(a_rev)
        db.commit()
        rev_assign_id = a_rev.id

    mt_hdr = {"Authorization": f"Bearer {math_t['access_token']}", "X-Tenant-Id": str(meta1["tenant_id"])}
    rt_hdr = {"Authorization": f"Bearer {rev_t['access_token']}", "X-Tenant-Id": str(meta1["tenant_id"])}

    # Create a single-blank math submission containing "|x| + |y|" (must NOT split display_parts!) and a physics submission
    sp01_id = _node_id(client, hdr1, "senior", "physics", "SP-01")
    sm01_id = _node_id(client, hdr1, "senior", "math", "SM-01")

    p_math = client.post(
        f"{API}/papers", headers=hdr1,
        json={"student_id": st1["id"], "mode": "single", "subject": "math", "node_ids": [sm01_id], "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    with _db() as db:
        pm = db.get(Paper, p_math["id"])
        pm.items = [{"slot_id": "s1", "node": sm01_id, "code": "SM-01", "kind": "text", "stem": "化简绝对值", "key": "|x|+|y|", "unit": "", "points": 5, "choices": [], "solution": "|x|+|y|"}]
        db.commit()
    dm = client.get(f"{API}/papers/{p_math['id']}", headers=stu1_hdr).json()
    sm_sub = client.post(
        f"{API}/papers/{p_math['id']}/submit", headers=stu1_hdr,
        json={"answers": ["|x|+|y|"], "expected_revision": dm["revision"], "manifest_version": dm["manifest_version"]},
    ).json()
    assert sm_sub["questions"][0]["student_answer_summary"] == "|x|+|y|"
    assert sm_sub["questions"][0]["display_parts"] == []

    p_phy = client.post(
        f"{API}/papers", headers=hdr1,
        json={"student_id": st1["id"], "mode": "single", "subject": "physics", "node_ids": [sp01_id], "count": 1, "paper_format": "all_blank"},
    ).json()[0]
    dp = client.get(f"{API}/papers/{p_phy['id']}", headers=stu1_hdr).json()
    sp_sub = client.post(
        f"{API}/papers/{p_phy['id']}/submit", headers=stu1_hdr,
        json={"answers": ["999999"], "expected_revision": dp["revision"], "manifest_version": dp["manifest_version"]},
    ).json()
    sub_id = sp_sub["id"]

    # Allowed before revocation: subject teacher, rev_t (before revoke), self student, bound parent
    assert client.get(f"{API}/submissions/{sub_id}", headers=hdr1).status_code == 200
    assert client.get(f"{API}/submissions/{sub_id}", headers=rt_hdr).status_code == 200
    assert client.get(f"{API}/submissions/{sub_id}", headers=stu1_hdr).status_code == 200
    assert client.get(f"{API}/submissions/{sub_id}", headers=par_hdr).status_code == 200

    # Denied: classmate, other-subject same-tenant teacher, other-tenant teacher
    assert client.get(f"{API}/submissions/{sub_id}", headers=stu2_hdr).status_code == 403
    assert client.get(f"{API}/submissions/{sub_id}", headers=mt_hdr).status_code == 403
    assert client.get(f"{API}/submissions/{sub_id}", headers=hdr_other).status_code == 403

    # Revoke physics assignment & unbind parent -> immediate 403 on detail, practice-points, and targeted plan!
    with _db() as db:
        db.delete(db.get(Assignment, rev_assign_id))
        db.query(StudentParentLink).filter_by(student_id=st1["id"], parent_user_id=par_uid).delete()
        db.commit()
    assert client.get(f"{API}/submissions/{sub_id}", headers=rt_hdr).status_code == 403
    assert client.get(f"{API}/students/{st1['id']}/practice-points?subject=physics", headers=rt_hdr).status_code == 403
    assert client.get(f"{API}/submissions/{sub_id}", headers=par_hdr).status_code == 403

    # Production environment rejects demo_mode upload without real images
    monkeypatch.setattr(get_settings(), "APP_ENV", "production")
    demo_r = client.post(
        f"{API}/submissions/upload",
        headers=hdr1,
        data={"student_id": str(st1["id"]), "subject": "physics", "title": "生产演示拒绝", "demo_mode": "true"},
    )
    assert demo_r.status_code in (403, 422), demo_r.text


def test_rubric_name_never_truncates_latex_and_hit_scrubs_stale_miss_evidence(client):
    """Multi-blank rubric names preserve intact $...$ LaTeX on PDF/Word export, and flipping miss->hit scrubs stale '参考答案 ...'."""
    from app.services.paper_scoring import aligned_rubric_for_display
    from app.services import omr

    item = {
        "slot_id": "sp01_export",
        "node": 1,
        "code": "SP-01",
        "name": "匀变速直线运动",
        "kind": "multi_blank",
        "question_kind": "experiment",
        "points": 8,
        "stem": r"滑块遮光条宽 $d=2.0\text{ cm}$，两光电门间距 $L=0.75\text{ m}$。",
        "choices": [],
        "key": "0.5 || 2.0 || 2.5 || 窄",
        "solution": r"$v_1=0.5\text{ m/s}$，$v_2=2.0\text{ m/s}$，$a=2.5\text{ m/s}^2$，选窄遮光条。",
        "sub_questions": [
            {"label": "(1)", "prompt": r"速度 $v_1=\frac{d}{t_1}$", "kind": "number", "answer": "0.5", "unit": "m/s", "points": 2},
            {"label": "(2)", "prompt": r"速度 $v_2=\frac{d}{t_2}$", "kind": "number", "answer": "2.0", "unit": "m/s", "points": 2},
            {"label": "(3)", "prompt": r"加速度 $a = \frac{v_2^2-v_1^2}{2L}$", "kind": "number", "answer": "2.5", "unit": "m/s^2", "points": 2},
            {"label": "(4)", "prompt": "选用更窄还是更宽遮光条", "kind": "text", "answer": "窄", "unit": "", "points": 2},
        ],
    }
    rubric = aligned_rubric_for_display(item)
    assert len(rubric) == 4
    r3_name = rubric[2]["name"]
    assert r3_name.count("$") % 2 == 0
    assert r"$a = \frac{v_2^2-v_1^2}{2L}$" in r3_name
    # Render real PDF student vs key and verify answer separation and zero broken LaTeX source
    from types import SimpleNamespace
    paper_obj = SimpleNamespace(
        id=99, items=[item], total_score=8,
        exam=SimpleNamespace(title="导出测试", stage="senior", subject="physics"),
    )
    stu_pdf = omr.pdf(paper_obj, "S001", "student")
    key_pdf = omr.pdf(paper_obj, "S001", "key")
    assert stu_pdf[:4] == b"%PDF" and key_pdf[:4] == b"%PDF"
    import pypdfium2 as pdfium
    stu_doc = pdfium.PdfDocument(stu_pdf)
    key_doc = pdfium.PdfDocument(key_pdf)
    try:
        stu_txt = "\n".join(stu_doc[i].get_textpage().get_text_bounded() for i in range(len(stu_doc)))
        key_txt = "\n".join(key_doc[i].get_textpage().get_text_bounded() for i in range(len(key_doc)))
    finally:
        stu_doc.close()
        key_doc.close()
    assert "2.5 m/s" not in stu_txt and "选窄遮光条" not in stu_txt
    assert "\\frac" not in key_txt and "$a" not in key_txt
    assert "2.5 m/s" in key_txt

    # Flipping a miss blank carrying stale '参考答案 1.2' to hit scrubs stale evidence server-side
    meta, hdr = _register_teacher(client, "evscrub")
    st, _ = _make_student(client, hdr, meta["classroom_id"], name="证据清零生")
    sp01_id = _node_id(client, hdr, "senior", "physics", "SP-01")
    with _db() as db:
        ex = Exam(tenant_id=meta["tenant_id"], classroom_id=meta["classroom_id"], title="证据清零卷", stage="senior", subject="physics", source_mode="single", total_score=4.0, created_by=meta["user"]["id"])
        db.add(ex)
        db.flush()
        sub = ExamSubmission(tenant_id=meta["tenant_id"], exam_id=ex.id, student_id=st["id"], uploaded_by=meta["user"]["id"], uploader_role="student", status="review_needed", total_obtained=2.0, total_max=4.0, parser_provider="local")
        db.add(sub)
        db.flush()
        qr = QuestionRecord(submission_id=sub.id, order_index=1, question_no="1", question_type="experiment", stem_latex="实验", student_answer_summary="0.4||1.25", max_score=4.0, obtained_score=2.0, is_correct=False, confidence=1.0, slot_id="s1")
        qr.knowledge_links.append(QuestionKnowledgeLink(knowledge_node_id=sp01_id, weight=1.0))
        db.add(qr)
        db.flush()
        db.add(Evidence(question_id=qr.id, page=1, hits=[
            {"name": "(1)", "points": 2, "status": "hit", "score": 2.0, "evidence": ""},
            {"name": "(2)", "points": 2, "status": "miss", "score": 0.0, "evidence": "参考答案 1.2"},
        ]))
        db.commit()
        sub_id, qid = sub.id, qr.id

    rv = client.get(f"{API}/submissions/{sub_id}", headers=hdr).json()["review_version"]

    r = client.put(
        f"{API}/submissions/{sub_id}/review",
        headers=hdr,
        json={
            "confirm": True,
            "expected_review_version": rv,
            "questions": [{
                "id": qid, "obtained_score": 4.0, "max_score": 4.0, "is_correct": True,
                "knowledge_node_ids": [sp01_id],
                "marks": [{"status": "hit", "evidence": ""}, {"status": "hit", "evidence": "参考答案 1.2"}],
            }],
        },
    )
    assert r.status_code == 200, r.text
    hits_out = r.json()["questions"][0]["rubric"]
    assert hits_out[1]["status"] == "hit" and hits_out[1]["evidence"] == ""
