"""
V3.0 Comprehensive Test Suite:
1. Innovation Question Bank (44 authentic templates across 4 subjects x 5 archetypes)
2. SymPy Constraint-Satisfaction Open-Ended Auto-Grader (zero eval)
3. Innovation Blueprints & Ratio Injection + Student Scaffolding Hint Privacy
4. Teacher Private & School Question Bank + AI Innovation Synthesizer + Strict RBAC
5. 30-Day Anti-Duplicate Paper Preflight Check + Subjective AI Step Pre-Grading
6. 5th Ability Dim (情境创新), Score-Gain ROI Sandbox, Longitudinal Growth & Weekly Parent PDF
"""

from __future__ import annotations

import os
import random

from app.services.grading import evaluate_open_constraint, evaluate_score
from app.services.question_bank.innovation_bank import (
    INNOVATION_GENERATORS,
    INNOVATION_LABELS,
    list_innovation_pool,
)


def _register(client, account: str, name: str, role: str, tenant: str | None = None) -> dict:
    payload = {"phone_or_email": account, "full_name": name, "password": "Password123!", "role": role}
    if tenant:
        payload["tenant_name"] = tenant
    r = client.post("/api/v1/auth/register", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def _auth(token: str, portal: str = "teacher", tenant_id: int | None = None) -> dict[str, str]:
    h = {"Authorization": f"Bearer {token}", "X-Portal": portal}
    if tenant_id is not None:
        h["X-Tenant-Id"] = str(tenant_id)
    return h


def test_innovation_bank_all_templates_integrity():
    assert len(INNOVATION_GENERATORS) >= 40
    subjects_seen: set[str] = set()
    types_seen: set[str] = set()
    rng = random.Random(2026)

    for idx, (st, sub, code, itype, gen_fn) in enumerate(INNOVATION_GENERATORS):
        subjects_seen.add(sub)
        types_seen.add(itype)
        assert itype in INNOVATION_LABELS
        item = gen_fn(rng)
        assert item.get("stem") and "{{" not in item["stem"] and "`" not in item["stem"], f"Template {idx} ({code}) stem invalid"
        assert item.get("solution"), f"Template {idx} ({code}) missing solution"
        assert item.get("is_innovation") is True
        assert item.get("innovation_type") == itype
        assert item.get("innovation_label") == INNOVATION_LABELS[itype]
        assert item.get("context_carrier"), f"Template {idx} ({code}) missing context_carrier"
        hints = item.get("scaffolding_hints") or []
        assert len(hints) >= 2, f"Template {idx} ({code}) should provide multi-step scaffolding hints"

    assert subjects_seen == {"math", "physics", "chemistry", "biology"}
    assert types_seen == {
        "new_definition",
        "tech_context",
        "open_ended",
        "lab_innovation",
        "cross_discipline",
    }
    assert len(list_innovation_pool(subject="math")) >= 10
    assert len(list_innovation_pool(subject="physics")) >= 10


def test_open_constraint_sympy_autograder_no_eval():
    # Constraint: strictly increasing on R and f(0) = 1
    item_inc = {
        "kind": "open_constraint",
        "points": 5,
        "open_constraints": {
            "var": "x",
            "point_values": [[0, 1]],
            "strictly_increasing_on": [-3, 3],
        },
    }
    for valid_expr in ("x + 1", "x^3 + x + 1", "2*x + 1", "exp(x)"):
        res = evaluate_open_constraint(item_inc, valid_expr, 5.0)
        assert res["correct"] is True and res["score"] == 5.0, f"{valid_expr} should pass: {res}"

    for bad_expr in ("x^2 + 1", "x + 2", "-x + 1", "1"):
        res = evaluate_open_constraint(item_inc, bad_expr, 5.0)
        assert res["correct"] is False and res["score"] < 5.0, f"{bad_expr} should fail: {res}"

    # Constraint: even function and f(0) = -2
    item_even = {
        "kind": "open_constraint",
        "points": 5,
        "open_constraints": {
            "var": "x",
            "parity": "even",
            "point_values": [[0, -2]],
        },
    }
    res_e = evaluate_open_constraint(item_even, "x^2 - 2", 5.0)
    assert res_e["correct"] is True and res_e["score"] == 5.0
    res_o = evaluate_open_constraint(item_even, "x^3 - 2", 5.0)
    assert res_o["correct"] is False

    # Security: code-injection string must fail safely without evaluating Python builtins
    res_sec = evaluate_open_constraint(item_inc, "__import__('os').system('echo hack')", 5.0)
    assert res_sec["correct"] is False and res_sec["score"] == 0.0

    # Integration with evaluate_score
    res_all = evaluate_score(item_inc, "x^3 + x + 1")
    assert res_all["correct"] is True and res_all["score"] == 5.0


def test_innovation_blueprints_and_ratio_injection(client):
    teacher = _register(client, "v3_inn_teacher@demo.com", "王创新", "teacher", "创新教研室")
    t_hdr = _auth(teacher["access_token"], "teacher")

    # Create senior student
    s_res = client.post(
        "/api/v1/students",
        headers=t_hdr,
        json={"name": "林思远", "stage": "senior", "grade_label": "高三", "subjects": ["math", "physics"]},
    )
    assert s_res.status_code == 200, s_res.text
    student = s_res.json()

    # Verify innovation blueprints are exposed
    bp_res = client.get("/api/v1/blueprints?stage=senior&subject=math", headers=t_hdr)
    assert bp_res.status_code == 200
    bp_ids = {b["id"] for b in bp_res.json()}
    assert "gaokao_math_innovation" in bp_ids

    # Generate pure innovation blueprint paper
    p1_res = client.post(
        "/api/v1/papers",
        headers=t_hdr,
        json={
            "student_id": student["id"],
            "mode": "single",
            "subject": "math",
            "blueprint": "gaokao_math_innovation",
            "paper_format": "exam_mix",
            "count": 6,
            "choice_count": 2,
            "blank_count": 2,
            "essay_count": 2,
            "total": 50,
            "include_innovation": True,
            "innovation_ratio": 0.4,
        },
    )
    assert p1_res.status_code == 200, p1_res.text
    paper1 = p1_res.json()[0]
    inn_items = [it for it in paper1["items"] if it.get("is_innovation")]
    assert len(inn_items) >= 2, "Innovation blueprint must produce innovation items"
    assert any(it.get("scaffolding_hints") for it in inn_items)

    # Activate student account via PIN and verify public paper view strips keys/solutions but keeps scaffolding hints
    assert client.put(f"/api/v1/students/{student['id']}/pin", headers=t_hdr, json={"pin": "054321"}).status_code == 200
    act = client.post("/api/v1/auth/study", json={"sid": student["sid"], "pin": "054321"})
    assert act.status_code == 200, act.text
    s_hdr = _auth(act.json()["access_token"], "student")
    s_papers = client.get(f"/api/v1/papers?subject=math&student_id={student['id']}", headers=s_hdr)
    assert s_papers.status_code == 200
    s_paper = s_papers.json()[0]
    for it in s_paper["items"]:
        assert not it.get("key"), "Student public view must never leak answer key"
        assert not it.get("solution"), "Student public view must never leak full solution"
    assert any(it.get("scaffolding_hints") for it in s_paper["items"])


def test_private_bank_crud_ai_innovate_and_strict_rbac(client):
    t1 = _register(client, "v3_bank_t1@demo.com", "张老师", "teacher", "一中教研组")
    t2 = _register(client, "v3_bank_t2@demo.com", "李老师", "teacher", "二中教研组")
    h1 = _auth(t1["access_token"], "teacher")
    h2 = _auth(t2["access_token"], "teacher")

    s_res = client.post(
        "/api/v1/students",
        headers=h1,
        json={"name": "陈明", "stage": "senior", "grade_label": "高二", "subjects": ["physics"]},
    )
    assert s_res.status_code == 200
    student = s_res.json()
    assert client.put(f"/api/v1/students/{student['id']}/pin", headers=h1, json={"pin": "054321"}).status_code == 200
    act = client.post("/api/v1/auth/study", json={"sid": student["sid"], "pin": "054321"})
    assert act.status_code == 200, act.text
    s_hdr = _auth(act.json()["access_token"], "student")

    # Student must be blocked (403) from private question bank
    assert client.get("/api/v1/my-bank", headers=s_hdr).status_code == 403
    assert client.post("/api/v1/my-bank", headers=s_hdr, json={"stem": "test"}).status_code == 403

    # Teacher 1 saves a manual item
    c_res = client.post(
        "/api/v1/my-bank",
        headers=h1,
        json={
            "subject": "physics",
            "stage": "senior",
            "title": "电磁炮动力学原创题",
            "stem": "某电磁弹射轨道间距 $L=0.5\\,\\text{m}$，恒定电流 $I=2000\\,\\text{A}$，匀强磁场 $B=1\\,\\text{T}$，求安培力大小。",
            "points": 10,
            "kind": "number",
            "key": "1000",
            "solution": "由 $F=BIL=1\\times 2000\\times 0.5=1000\\,\\text{N}$。",
            "is_innovation": True,
            "innovation_type": "tech_context",
            "context_carrier": "航母电磁弹射",
        },
    )
    assert c_res.status_code == 200, c_res.text
    created = c_res.json()
    bank_id = created["id"]

    # Teacher 1 sees it in their bank
    l1 = client.get("/api/v1/my-bank?subject=physics&innovation_only=true", headers=h1)
    assert l1.status_code == 200
    assert any(it["id"] == bank_id for it in l1.json()["items"])

    # Teacher 2 (different tenant) must NOT see or delete Teacher 1's bank item
    l2 = client.get("/api/v1/my-bank?subject=physics", headers=h2)
    assert l2.status_code == 200
    assert all(it["id"] != bank_id for it in l2.json()["items"])
    del_cross = client.delete(f"/api/v1/my-bank/{bank_id}", headers=h2)
    assert del_cross.status_code in (403, 404)

    # AI Hotspot Innovator (fallback or LLM) saves directly to bank
    cat = client.get("/api/v1/catalog?stage=senior&subject=physics&book=6", headers=h1).json()
    node_id = cat[0]["id"]
    ai_res = client.post(
        "/api/v1/my-bank/ai-innovate",
        headers=h1,
        json={
            "node_id": node_id,
            "background_material": "2025年嫦娥六号返回器采用半弹道跳跃式再入大气层减速方案",
            "innovation_type": "tech_context",
            "save_to_bank": False,
        },
    )
    assert ai_res.status_code == 200, ai_res.text
    ai_data = ai_res.json()
    assert ai_data["item"]["is_innovation"] is True
    assert ai_data["bank_item_id"] is None
    assert ai_data["requires_confirmation"] is True

    # Teacher 1 can delete their own item
    assert client.delete(f"/api/v1/my-bank/{bank_id}", headers=h1).status_code == 200


def test_preflight_dedup_ai_pregrade_diagnosis_and_weekly_pdf(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    t1 = _register(client, "v3_full_t1@demo.com", "周老师", "teacher", "理析实验校")
    t_other = _register(client, "v3_full_t2@demo.com", "外校老师", "teacher", "外校")
    h1 = _auth(t1["access_token"], "teacher")
    h_other = _auth(t_other["access_token"], "teacher")

    s_res = client.post(
        "/api/v1/students",
        headers=h1,
        json={"name": "苏小禾", "stage": "senior", "grade_label": "高三", "subjects": ["math"]},
    )
    assert s_res.status_code == 200
    student = s_res.json()

    # 1) Create two papers with identical custom item -> preflight-check must flag duplicate within 30 days
    p1 = client.post(
        "/api/v1/papers",
        headers=h1,
        json={
            "student_id": student["id"],
            "mode": "single",
            "subject": "math",
            "paper_format": "all_blank",
            "count": 3,
            "include_innovation": True,
            "innovation_ratio": 0.35,
        },
    ).json()[0]
    p2 = client.post(
        "/api/v1/papers",
        headers=h1,
        json={
            "student_id": student["id"],
            "mode": "single",
            "subject": "math",
            "paper_format": "all_blank",
            "count": 3,
        },
    ).json()[0]
    # Copy first item of p1 into p2 so we guarantee an exact duplicate fingerprint
    dup_items = [p1["items"][0]] + p2["items"][1:]
    put_res = client.put(f"/api/v1/papers/{p2['id']}/items", headers=h1, json={"items": dup_items})
    assert put_res.status_code == 200, put_res.text

    pf_res = client.post("/api/v1/papers/preflight-check", headers=h1, json={"paper_id": p2["id"]})
    assert pf_res.status_code == 200, pf_res.text
    pf = pf_res.json()
    assert pf["duplicate_count"] >= 1
    assert 0 in pf["duplicate_indices"]
    assert 0 <= pf["health_score"] <= 100

    # Cross-tenant preflight must be blocked
    assert client.post("/api/v1/papers/preflight-check", headers=h_other, json={"paper_id": p2["id"]}).status_code == 403

    # 2) Submit two sequential demo exams so longitudinal growth timeline has delta_vs_prev
    sub1_res = client.post(
        "/api/v1/submissions/upload",
        headers=h1,
        data={
            "student_id": str(student["id"]),
            "subject": "math",
            "title": "高三一模数学",
            "exam_date": "2026-03-01",
            "total_score": "150",
            "demo_mode": "true",
        },
    )
    assert sub1_res.status_code == 200, sub1_res.text
    sub1 = sub1_res.json()
    assert sub1["status"] == "review_needed"

    # Run AI subjective pre-grading -> must keep status="review_needed"
    pre_res = client.post(f"/api/v1/submissions/{sub1['id']}/ai-pregrade", headers=h1)
    assert pre_res.status_code == 200, pre_res.text
    pre_data = pre_res.json()
    assert pre_data["submission"]["status"] == "review_needed"
    for q in pre_data["submission"]["questions"]:
        for step in q.get("rubric") or []:
            assert isinstance(step.get("score"), (int, float)), f"Pregraded rubric step missing numeric score: {step}"
    # Cross-tenant cannot pregrade (403/404 tenant isolation)
    assert client.post(f"/api/v1/submissions/{sub1['id']}/ai-pregrade", headers=h_other).status_code in (403, 404)

    # Capture a question from sub1 into teacher's private bank
    first_qid = sub1["questions"][0]["id"]
    cap_res = client.post("/api/v1/my-bank", headers=h1, json={"source_question_id": first_qid})
    assert cap_res.status_code == 200, cap_res.text
    # Cross-tenant teacher must NOT capture sub1's question
    assert client.post("/api/v1/my-bank", headers=h_other, json={"source_question_id": first_qid}).status_code in (403, 404)

    # Confirm sub1 (lower score)
    confirm_qs1 = [
        {
            **q,
            "obtained_score": round(q["max_score"] * (0.3 if i < 2 else 0.8), 1),
            "is_correct": False if i < 2 else (round(q["max_score"] * 0.8, 1) >= q["max_score"] * 0.99),
            "error_type": q["error_type"] or ("审题条件遗漏" if i == 0 else None),
        }
        for i, q in enumerate(sub1["questions"])
    ]
    r1 = client.put(f"/api/v1/submissions/{sub1['id']}/review", headers=h1, json={"questions": confirm_qs1})
    assert r1.status_code == 200, r1.text

    # Submit and confirm sub2 (higher score -> positive longitudinal delta)
    sub2 = client.post(
        "/api/v1/submissions/upload",
        headers=h1,
        data={
            "student_id": str(student["id"]),
            "subject": "math",
            "title": "高三二模数学",
            "exam_date": "2026-04-01",
            "total_score": "150",
            "demo_mode": "true",
        },
    ).json()
    confirm_qs2 = [
        {
            **q,
            "obtained_score": round(q["max_score"] * (0.6 if i == 0 else 1.0), 1),
            "is_correct": False if i == 0 else True,
            "error_type": "计算失误" if i == 0 else None,
        }
        for i, q in enumerate(sub2["questions"])
    ]
    r2 = client.put(f"/api/v1/submissions/{sub2['id']}/review", headers=h1, json={"questions": confirm_qs2})
    assert r2.status_code == 200, r2.text

    # 3) Check V3 diagnosis: 5th ability "情境创新", roi_roadmap, growth_timeline
    diag_res = client.get(f"/api/v1/analytics/students/{student['id']}?subject=math", headers=h1)
    assert diag_res.status_code == 200, diag_res.text
    diag = diag_res.json()
    assert "情境创新" in diag["abilities"], f"Missing 5th ability dim: {diag['abilities']}"
    assert len(diag["abilities"]) >= 5
    assert isinstance(diag.get("roi_roadmap"), list) and len(diag["roi_roadmap"]) >= 1
    assert diag["roi_roadmap"][0]["expected_point_gain"] > 0
    assert isinstance(diag.get("growth_timeline"), list) and len(diag["growth_timeline"]) == 2
    assert diag["growth_timeline"][0]["delta_vs_prev"] is None
    assert diag["growth_timeline"][1]["delta_vs_prev"] > 0

    # 4) Weekly Parent Report PDF export + RBAC deny check
    pdf_res = client.get(f"/api/v1/students/{student['id']}/weekly-report.pdf?subject=math", headers=h1)
    assert pdf_res.status_code == 200, pdf_res.text
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content[:4] == b"%PDF"
    assert len(pdf_res.content) > 2000

    # Unauthorized cross-tenant teacher must be blocked on weekly PDF
    pdf_deny = client.get(f"/api/v1/students/{student['id']}/weekly-report.pdf?subject=math", headers=h_other)
    assert pdf_deny.status_code in (403, 404)


def test_a2_no_silent_node_drift_honest_innovation_plan_and_unsolvable_rejection(client):
    teacher = _register(client, "a2_plan_teacher@demo.com", "陈规划", "teacher", "精准教研室")
    h = _auth(teacher["access_token"], "teacher")

    # 1) gaokao_biology_innovation across 10 seeds: ZERO node drift (SB-13 -> SB-11 bug eliminated!)
    for seed in range(10):
        req = {
            "stage": "senior",
            "subject": "biology",
            "blueprint": "gaokao_biology_innovation",
            "book_from": 1,
            "book": 5,
            "plan_seed": seed,
            "include_innovation": True,
            "innovation_ratio": 0.2,
        }
        pr = client.post("/api/v1/papers/plan", headers=h, json=req)
        assert pr.status_code == 200, f"seed={seed}: {pr.text}"
        slots = pr.json()["slots"]
        assert len(slots) == 6 and all(s["is_innovation"] for s in slots)
        assert "SB-13" not in {s["code"] for s in slots}
        dr = client.post("/api/v1/paper-drafts", headers=h, json={**req, "planned_slots": slots})
        assert dr.status_code == 200, f"seed={seed}: {dr.text}"
        items = dr.json()["items"]
        assert [it["node"] for it in items] == [s["node_id"] for s in slots], f"seed={seed} drifted!"
        assert [it["points"] for it in items] == [s["points"] for s in slots]
        assert all(it.get("is_innovation") for it in items)

    # 2) quick_omr_quiz with soft include_innovation=True: planned_innovation == actual_innovation (no silent drop)
    omr_req = {
        "stage": "senior",
        "subject": "biology",
        "blueprint": "quick_omr_quiz",
        "book_from": 1,
        "book": 5,
        "include_innovation": True,
        "innovation_ratio": 0.2,
    }
    omr_plan = client.post("/api/v1/papers/plan", headers=h, json=omr_req)
    assert omr_plan.status_code == 200, omr_plan.text
    omr_plan_data = omr_plan.json()
    planned_inn_cnt = sum(1 for s in omr_plan_data["slots"] if s["is_innovation"])
    omr_draft = client.post(
        "/api/v1/paper-drafts",
        headers=h,
        json={**omr_req, "planned_slots": omr_plan_data["slots"]},
    )
    assert omr_draft.status_code == 200, omr_draft.text
    actual_inn_cnt = sum(1 for it in omr_draft.json()["items"] if it.get("is_innovation"))
    assert actual_inn_cnt == planned_inn_cnt
    if planned_inn_cnt < 2:
        assert omr_plan_data.get("plan_warnings"), "Expected honest warning when fewer compatible innovation slots exist"

    # 3) Narrowed textbook range with no compatible physics innovation experiments must fail cleanly (422), NOT escape books!
    narrow_res = client.post(
        "/api/v1/papers/plan",
        headers=h,
        json={
            "stage": "senior",
            "subject": "physics",
            "blueprint": "gaokao_physics_innovation",
            "book_from": 1,
            "book": 2,
        },
    )
    assert narrow_res.status_code == 422

    # 4) Explicitly locked incompatible node + is_innovation=True returns pinpointed 422 (no silent node swap!)
    bio_cat = client.get("/api/v1/catalog?stage=senior&subject=biology&book=5", headers=h).json()
    sb13 = next(k for k in bio_cat if k["code"] == "SB-13")
    bio_plan = client.post(
        "/api/v1/papers/plan",
        headers=h,
        json={"stage": "senior", "subject": "biology", "blueprint": "gaokao_biology_innovation", "book_from": 1, "book": 5},
    ).json()
    tampered = [dict(s) for s in bio_plan["slots"]]
    tampered[3]["node_id"] = sb13["id"]
    tampered[3]["locked"] = True
    tampered[3]["locked_fields"] = ["node", "innovation"]
    rej = client.post(
        "/api/v1/paper-drafts",
        headers=h,
        json={
            "stage": "senior",
            "subject": "biology",
            "blueprint": "gaokao_biology_innovation",
            "book_from": 1,
            "book": 5,
            "planned_slots": tampered,
        },
    )
    assert rej.status_code == 422
    assert "第 4 题" in rej.json()["detail"] and "SB-13" in rej.json()["detail"]

    # 5) Score-based module quota mode + module_summary ratios
    mod_res = client.post(
        "/api/v1/papers/plan",
        headers=h,
        json={
            "stage": "senior",
            "subject": "physics",
            "blueprint": "gaokao_physics_std",
            "book_from": 1,
            "book": 6,
            "module_quota_mode": "score",
        },
    )
    assert mod_res.status_code == 200, mod_res.text
    ms = mod_res.json()["module_summary"]
    assert ms and sum(m["count"] for m in ms) == 15 and sum(m["points"] for m in ms) == 100
    assert abs(sum(m["score_ratio"] for m in ms) - 1.0) < 0.02

    # 6) RBAC: student portal must be denied on /papers/plan and /paper-drafts
    stu = client.post(
        "/api/v1/students",
        headers=h,
        json={"name": "权限生", "stage": "senior", "grade_label": "高三", "subjects": ["biology"]},
    ).json()
    client.put(f"/api/v1/students/{stu['id']}/pin", headers=h, json={"pin": "054321"})
    s_tok = client.post("/api/v1/auth/study", json={"sid": stu["sid"], "pin": "054321"}).json()["access_token"]
    s_hdr = _auth(s_tok, "student")
    assert client.post("/api/v1/papers/plan", headers=s_hdr, json=omr_req).status_code == 403
    assert client.post("/api/v1/paper-drafts", headers=s_hdr, json=omr_req).status_code == 403
