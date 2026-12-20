"""
V7 Master Architecture Spec Verification Suite:
Covers expanded 70-node tiered bank & 144-node diagrams, multi-subject science sandbox + 3-retry
self-correction, 4-fold grading audit, hybrid dense+BM25F RRF retrieval, 4-dim abilities & tri-role
narratives, cross-subject panorama RBAC isolation, teacher profile, compliance switch, class join
code approval, SSE streaming upload, step-photo rubric check, and formula workbench template.
"""

from __future__ import annotations

import io
import json
import random
from types import SimpleNamespace

from PIL import Image

from app.core.database import SessionLocal
from app.models.entities import KnowledgeNode, Student, TenantMembership
from app.models.learning import Assignment
from app.services.ai_variant import generate_verified_ai_variant, verify_variant_sandbox
from app.services.catalog import lookup
from app.services.diagrams import build_question_figure
from app.services.grading_audit import audit_question_record, audit_submission_summary
from app.services.tiered_bank import TIERED_TEMPLATES
from app.services.variants import equal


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


def _make_sample_jpeg() -> bytes:
    img = Image.new("RGB", (600, 400), "white")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_expanded_tiered_bank_and_diagrams():
    rng = random.Random(2026)
    assert len(TIERED_TEMPLATES) >= 68
    checked = 0
    for code, tmpls in TIERED_TEMPLATES.items():
        for t in tmpls:
            item = t.generator(rng)
            assert equal(str(item["answer"]), item["answer"]), f"{code} failed numeric check"
            assert item["rubric"], f"{code} missing rubric"
            checked += 1
    assert checked >= 72
    # Spot check new diagram types (solid geometry, transformer, cell division, ecosystem pyramid, titration)
    for code in ("SM-13", "SP-14", "SB-04", "SB-11", "SC-07"):
        fig = build_question_figure(code, "")
        assert fig is not None and "<svg" in fig[0]


def test_science_sandbox_and_three_retry_self_correction(client):
    with SessionLocal() as db:
        # 1. Physics boundary rejection (negative time)
        ok, err, _ = verify_variant_sandbox(
            "physics",
            {"stem": "一物体以恒定速度运动，求运动时间 t。", "verify_expr": "-5", "answer": "-5", "unit": "s"},
        )
        assert not ok and "正值" in err

        # 2. Chemistry conservation rejection
        ok, err, _ = verify_variant_sandbox(
            "chemistry",
            {
                "stem": "计算氢气与氧气反应的消耗质量。",
                "verify_expr": "18",
                "answer": "18",
                "unit": "g",
                "chemical_equation": "H2 + O2 = H2O",
            },
        )
        assert not ok and "守恒" in err

        # 3. Biology probability percentage rejection (>100)
        ok, err, _ = verify_variant_sandbox(
            "biology",
            {"stem": "求杂合子后代显性性状的理论百分比。", "verify_expr": "125", "answer": "125", "unit": ""},
        )
        assert not ok and "越界" in err

        # 4. 3-retry self-correction loop: attempt 1 fails math check, attempt 2 succeeds!
        node = db.query(KnowledgeNode).filter_by(code="SP-01").first()
        calls = {"n": 0}

        class _FakeCompletions:
            def create(self, **kwargs):
                calls["n"] += 1
                if calls["n"] == 1:
                    bad = json.dumps(
                        {
                            "stem": "汽车以初速度 $4\\text{ m/s}$ 匀加速运动 $2\\text{ s}$，加速度 $3\\text{ m/s}^2$，求末速度。",
                            "verify_expr": "4 + 3*2",
                            "answer": "99",
                            "unit": "m/s",
                            "solution": "v=10",
                            "rubric": [{"name": "列式", "points": 5}],
                        },
                        ensure_ascii=False,
                    )
                    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=bad))])
                # Second attempt receives sandbox error feedback in messages
                assert any("SymPy 数值验算不一致" in str(m.get("content", "")) for m in kwargs["messages"])
                good = json.dumps(
                    {
                        "stem": "汽车以初速度 $4\\text{ m/s}$ 匀加速运动 $2\\text{ s}$，加速度 $3\\text{ m/s}^2$，求末速度。",
                        "verify_expr": "4 + 3*2",
                        "answer": "10",
                        "unit": "m/s",
                        "solution": "$v = v_0 + at = 10\\text{ m/s}$",
                        "rubric": [{"name": "列出速度公式", "points": 2}, {"name": "算出10m/s", "points": 3}],
                    },
                    ensure_ascii=False,
                )
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=good))])

        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))
        res = generate_verified_ai_variant(
            db,
            node,
            tier="medium",
            choice=False,
            mistake_signals=["易错类型：漏写单位换算"],
            max_retries=3,
            client_override=fake_client,
        )
        assert calls["n"] == 2
        assert res["verified"] is True
        assert res["key"] == "10"
        assert res["sandbox_attempts"] == 2
        assert "sympy_numeric_exact" in res["sandbox_checks"]


def test_four_fold_grading_audit():
    flags = audit_question_record(
        obtained_score=6.0,
        max_score=10.0,
        confidence=0.72,
        red_score=8.0,
        rubric_hits=[{"name": "列式", "points": 5, "status": "hit"}, {"name": "求解", "points": 5, "status": "miss"}],
        vlm_answer="12",
        local_ocr_answer="15",
        has_open_appeal=True,
        question_type="fill",
    )
    codes = {f["code"] for f in flags}
    assert "red_vs_rubric_mismatch" in codes
    assert "dual_channel_mismatch" in codes
    assert "low_confidence" in codes
    assert "student_appeal" in codes

    summary = audit_submission_summary(
        [{"obtained_score": 6.0, "max_score": 10.0, "audit_flags": flags}],
        total_obtained=9.0,
        total_max=10.0,
    )
    assert summary["passed"] is False
    assert any(pf["code"] == "obtained_sum_mismatch" for pf in summary["paper_flags"])


def test_hybrid_dense_bm25f_rrf_retrieval(client):
    # Paraphrased / natural language query should accurately rank relevant senior physics nodes with 0 cross-subject leak
    with SessionLocal() as db:
        hits = lookup(db, "senior", "physics", 6, "斜面上滑块静止受摩擦力的平衡条件")
        assert len(hits) >= 1
        top_codes = [h["code"] for h in hits[:4]]
        assert "SP-02" in top_codes or "SP-03" in top_codes
        assert all(h["code"].startswith("SP-") for h in hits)


def test_panorama_rbac_narratives_compliance_and_join_code(client):
    owner_t = _register(client, "v7owner@demo.com", "王老师", "teacher", "理析精研")
    h_owner = _auth(owner_t["access_token"], "teacher")

    # Teacher profile update
    p_res = client.put(
        "/api/v1/teacher/profile",
        headers=h_owner,
        json={"subjects": ["math", "physics"], "stages": ["senior"], "bio": "高中数理专家"},
    )
    assert p_res.status_code == 200
    assert p_res.json()["subjects"] == ["math", "physics"]

    # Compliance toggle (default False -> True -> False)
    c0 = client.get("/api/v1/tenant/compliance", headers=h_owner)
    assert c0.status_code == 200 and c0.json()["show_ranking_to_family"] is False
    c1 = client.put("/api/v1/tenant/compliance", headers=h_owner, json={"show_ranking_to_family": True})
    assert c1.status_code == 200 and c1.json()["show_ranking_to_family"] is True

    # Create classroom & get join code
    cls = client.post(
        "/api/v1/classrooms",
        headers=h_owner,
        json={"name": "高二(1)班", "stage": "senior", "grade_label": "高二", "mode": "school_class"},
    ).json()
    jc = client.get(f"/api/v1/classrooms/{cls['id']}/join-code", headers=h_owner).json()["join_code"]

    # Parent requests to join classroom via join code
    par = _register(client, "v7parent@demo.com", "陈妈妈", "parent")
    h_par = _auth(par["access_token"], "parent")
    jr = client.post(
        "/api/v1/classrooms/join",
        headers=h_par,
        json={"join_code": jc, "student_name": "陈小宇", "student_no": "202601"},
    )
    assert jr.status_code == 200
    req_id = jr.json()["id"]

    # Owner approves join request -> student created & linked to parent automatically
    reqs = client.get("/api/v1/classrooms/join-requests", headers=h_owner).json()
    assert any(r["id"] == req_id for r in reqs)
    app_res = client.put(f"/api/v1/classrooms/join-requests/{req_id}", headers=h_owner, json={"approve": True})
    assert app_res.status_code == 200
    st_id = app_res.json()["student_id"]

    # Parent streams a demo upload via SSE endpoint
    sse = client.post(
        "/api/v1/submissions/upload-stream",
        headers=h_par,
        data={"student_id": str(st_id), "subject": "physics", "title": "流式期中测", "demo_mode": "true"},
    )
    assert sse.status_code == 200
    assert '"stage": "done"' in sse.text

    # Diagnosis report includes tri-role narratives, 4-dim abilities, and show_ranking=True
    diag = client.get(f"/api/v1/analytics/students/{st_id}?subject=physics", headers=h_par).json()
    assert diag["narratives"]["parent"]["tonight_plan"]
    assert diag["narratives"]["student"]["badge_level"]
    assert diag["narratives"]["teacher"]["headline"]
    assert diag["show_ranking"] is True
    assert set(diag["abilities"].keys()).issubset({"概念理解", "模型公式", "推理计算", "实验图像", "情境创新"})

    # Cross-subject panorama: owner sees all 4 subjects
    pano_owner = client.get(f"/api/v1/analytics/students/{st_id}/panorama", headers=h_owner).json()
    assert len(pano_owner["authorized_subjects"]) == 4

    # Single-subject teacher only sees authorized subject in panorama (strict RBAC!)
    sub_t = _register(client, "v7math@demo.com", "刘数学", "teacher", "外部")
    tenant_id = owner_t["user"]["tenants"][0]["id"]
    assign_res = client.put(
        "/api/v1/assignments",
        headers=h_owner,
        json={"account": "v7math@demo.com", "scope": "student", "target_id": st_id, "subjects": ["math"]},
    )
    assert assign_res.status_code == 200
    h_sub = _auth(sub_t["access_token"], "teacher", tenant_id=tenant_id)
    pano_sub = client.get(f"/api/v1/analytics/students/{st_id}/panorama", headers=h_sub)
    assert pano_sub.status_code == 200, pano_sub.text
    assert pano_sub.json()["authorized_subjects"] == ["math"]

    # Generate essay paper & verify step-photo rubric grading endpoint
    papers = client.post(
        "/api/v1/papers",
        headers=h_owner,
        json={"student_id": st_id, "subject": "physics", "paper_format": "all_essay", "count": 2},
    ).json()
    pid = papers[0]["id"]
    step_res = client.post(
        f"/api/v1/papers/{pid}/grade-step-photo",
        headers=h_par,
        data={"item_index": "0"},
        files={"file": ("steps.jpg", _make_sample_jpeg(), "image/jpeg")},
    )
    assert step_res.status_code == 200
    body = step_res.json()
    assert len(body["hits"]) >= 1 and body["max_score"] > 0

    # Custom workbench template with new 'formula' multi-variable symbolic kind
    cat = client.get("/api/v1/catalog?stage=senior&subject=physics&book=6&q=SP-01", headers=h_owner).json()
    sp01_id = cat[0]["id"]
    tmpl = client.post(
        "/api/v1/templates",
        headers=h_owner,
        json={
            "title": "物理公式专项",
            "stage": "senior",
            "subject": "physics",
            "version": 0,
            "items": [
                {
                    "kind": "formula",
                    "node": sp01_id,
                    "stem": "写出匀变速直线运动位移公式（用 v0, t, a 表示）",
                    "points": 5,
                    "choices": [],
                    "unit": "",
                    "key": "v0*t + 1/2*a*t^2",
                    "solution": "x = v0*t + 1/2*a*t^2",
                    "rubric": [],
                }
            ],
        },
    )
    assert tmpl.status_code == 200
