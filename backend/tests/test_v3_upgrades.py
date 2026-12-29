"""V3 upgrade tests: adaptive OMR under dim lighting, flexible chemistry ions, Typst/Word LaTeX rendering,
3-tier Zhongkao/Gaokao blueprints, handwritten erasure, PEP distillation, and batch free-photo parse cache."""

from io import BytesIO
import json
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.core.database import get_db
from app.main import app
from app.models.entities import KnowledgeNode
from app.models.learning import Paper
from app.services import omr
from app.services.grading import evaluate, reaction
from app.services.image_tools import erase_handwriting_bgr
from app.services.typeset import build_word_docx, compile_exam_typst_pdf, latex_to_typst_math

import pytest

API = "/api/v1"


@pytest.fixture()
def school(client):
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": "v3_teacher@test.com",
            "full_name": "张老师",
            "password": "password123",
            "portal": "teacher",
            "tenant_name": "理析测试班",
            "tenant_type": "school",
        },
    ).json()
    t = {"Authorization": "Bearer " + reg["access_token"]}
    cid = client.get(API + "/classrooms", headers=t).json()[0]["id"]
    s = client.post(
        API + "/students",
        headers=t,
        json={"name": "小明", "classroom_id": cid, "stage": "senior", "grade_label": "高二"},
    ).json()
    client.put(API + f"/students/{s['id']}/pin", headers=t, json={"pin": "123456"})
    stu_tok = client.post(API + "/auth/study", json={"sid": s["sid"], "pin": "123456"}).json()["access_token"]
    u = {"Authorization": "Bearer " + stu_tok, "X-Portal": "student"}
    par_reg = client.post(
        API + "/auth/register",
        json={"phone_or_email": "v3_parent@test.com", "full_name": "家长", "password": "password123", "portal": "parent"},
    ).json()
    p = {"Authorization": "Bearer " + par_reg["access_token"], "X-Portal": "parent"}
    client.post(API + "/parent/bind", headers=p, json={"bind_code": s["bind_code"]})
    return t, s, u, p


def test_flexible_chemistry_reactions_with_phosphorus():
    std = reaction("Ca^2+ + 2OH^- -> Ca(OH)2")
    assert reaction("Ca2+ + 2OH- = Ca(OH)2↓") == std
    assert reaction("Ca^{2+} + 2OH^{-} -> Ca(OH)2") == std
    assert reaction("Ca²⁺ + 2OH⁻ → Ca(OH)₂↓") == std

    # Ensure Phosphorus (P) is never corrupted by charge placeholder logic
    p_std = reaction("H3PO4 + 3OH^- -> PO4^3- + 3H2O")
    assert reaction("H3PO4 + 3OH- = PO4^{3-} + 3H2O") == p_std
    assert reaction("2Fe3+ + Cu = 2Fe2+ + Cu2+") == reaction("2Fe^3+ + Cu -> 2Fe^2+ + Cu^2+")


def test_pdf_and_word_real_latex_math_rendering():
    assert "((1) / (2))" in latex_to_typst_math(r"\frac{1}{2}")
    assert "sqrt(2)" in latex_to_typst_math(r"\sqrt{2}")

    items = [
        {
            "stem": r"已知 $f(x) = \frac{x^2}{2} - \sqrt{3}x + 1$，且 $E_{测} < E_{真}$，求极值。",
            "points": 10,
            "tier": "hard",
            "unit": "",
            "choices": [],
            "key": "2",
            "solution": r"求导得 $f'(x) = x - \sqrt{3}$，代入求解。",
            "rubric": [{"name": r"正确求导 $f'(x)=x-\sqrt{3}$", "points": 5}],
        }
    ]
    pdf_bytes = compile_exam_typst_pdf(
        "高二数学测试",
        "满分 10 分",
        [{"lines": [{"text": items[0]["stem"]}, {"text": items[0]["solution"], "muted": True}]}],
    )
    assert pdf_bytes.startswith(b"%PDF")

    docx_bytes = build_word_docx("高二数学测试", "满分 10 分", items, lambda x: x["solution"], show_key=True)
    with ZipFile(BytesIO(docx_bytes)) as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        # Must contain native Word Office Math (m:oMath, m:f fraction, m:rad sqrt) and NO raw \frac
        assert "<m:oMath" in doc_xml
        assert "<m:f>" in doc_xml
        assert "<m:rad>" in doc_xml
        assert r"\frac" not in doc_xml


def test_omr_adaptive_threshold_under_dim_uneven_lighting(client, school, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t, s, _u, _p = school
    body = dict(classroom_id=s["classroom_id"], mode="class", subject="physics", choice=True, count=5)
    task = client.post(API + "/papers", headers=t, json=body).json()[0]

    session = app.dependency_overrides[get_db]()
    db = next(session)
    paper = db.get(Paper, task["id"])
    img = omr.card(paper, s["sid"])
    expected_keys = [item["key"] for item in paper.items]
    for i, key in enumerate(expected_keys):
        x, y = omr.centers(i)["ABCD".index(key)]
        ImageDraw.Draw(img).ellipse((x - 16, y - 16, x + 16, y + 16), fill=15)
    session.close()

    # Simulate dim warm phone photo with horizontal shadow gradient (paper brightness 110..155 < old 145 cutoff!)
    arr = np.array(img, dtype=np.float32)
    h, w = arr.shape
    gradient = np.linspace(0.48, 0.62, w, dtype=np.float32)[None, :]
    dim_arr = np.clip(arr * gradient, 0, 255).astype(np.uint8)
    ok, encoded = cv2.imencode(".jpg", dim_arr, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    assert ok

    token, answers, confs, _aligned = omr.scan(encoded.tobytes())
    assert token == paper.token
    assert answers[: len(expected_keys)] == expected_keys
    assert all(c >= 0.95 for c in confs[: len(expected_keys)])


def test_handwritten_ink_erasure_removes_red_and_blue_keeps_black():
    # White canvas with black printed text + red pen circle + blue pen handwriting
    canvas = np.full((240, 320, 3), 250, dtype=np.uint8)
    cv2.rectangle(canvas, (30, 40), (110, 80), (15, 15, 15), -1)  # Black printed block
    cv2.rectangle(canvas, (140, 40), (210, 80), (20, 20, 235), -1)  # Red teacher mark (BGR)
    cv2.rectangle(canvas, (230, 40), (300, 80), (220, 50, 30), -1)  # Blue student pen (BGR)

    cleaned = erase_handwriting_bgr(canvas)
    black_patch = cleaned[50:70, 50:90].mean()
    red_patch = cleaned[50:70, 155:195].mean()
    blue_patch = cleaned[50:70, 245:285].mean()
    assert black_patch < 80, f"Black print should remain dark, got {black_patch}"
    assert red_patch > 200, f"Red pen should be erased to white paper, got {red_patch}"
    assert blue_patch > 200, f"Blue pen should be erased to white paper, got {blue_patch}"


def test_tiered_blueprints_and_pep_distillation_and_batch_cache(client, school, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t, s, u, _p = school

    # 1. Blueprint listing & generation
    bps = client.get(API + "/blueprints?stage=senior&subject=physics").json()
    assert any(b["id"] == "gaokao_physics_std" for b in bps)

    papers = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "physics", "student_id": s["id"], "mode": "single", "blueprint": "gaokao_physics_std"},
    ).json()
    assert len(papers) == 1
    assert len(papers[0]["items"]) == 15
    assert sum(it["points"] for it in papers[0]["items"]) == 100
    tiers = {it.get("tier") for it in papers[0]["items"]}
    # Must contain genuine medium or hard multi-step problems, not only basic arithmetic
    assert tiers & {"medium", "hard"}, f"Expected medium/hard tiers in blueprint, got {tiers}"

    # 2. PEP Textbook Distillation (offline deterministic mode) + enriched catalog lookup
    session = app.dependency_overrides[get_db]()
    db = next(session)
    sp11 = db.query(KnowledgeNode).filter_by(code="SP-11").first()
    sp11_id = sp11.id
    session.close()

    dist_res = client.post(
        API + "/knowledge/distill",
        headers=t,
        json={
            "node_id": sp11_id,
            "textbook_book": "人教版高中物理 · 选择性必修二",
            "section_title": "第一章第3节 带电粒子在匀强磁场中的运动",
            "raw_text": "洛伦兹力公式 F=qvB 仅改变速度方向不做功。\n注意带负电粒子左手定则四指指向运动反方向。\n典型模型：定圆心、算半径、求偏向角。",
            "offline_only": True,
        },
    )
    assert dist_res.status_code == 200
    card_res = client.get(API + f"/knowledge/cards/{sp11_id}", headers=t).json()
    assert card_res["card"] is not None
    assert "hard" in card_res["tiers"]

    # 3. Concurrent batch free-photo upload with Exam-Level Master Parse Cache + clean page endpoint
    # Create a tiny synthetic exam JPEG with a red mark
    img = np.full((300, 400, 3), 245, dtype=np.uint8)
    cv2.putText(img, "Q1", (30, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (10, 10, 10), 2)
    cv2.circle(img, (200, 80), 25, (10, 10, 230), 4)
    _, jpg = cv2.imencode(".jpg", img)

    batch_res = client.post(
        API + "/submissions/batch-free",
        headers=t,
        data={
            "subject": "physics",
            "title": "高二整班物理期中联考",
            "student_ids": json.dumps([s["id"]]),
            "demo_mode": "true",
        },
        files=[("files", ("student1.jpg", jpg.tobytes(), "image/jpeg"))],
    )
    assert batch_res.status_code == 200
    events = [json.loads(line.removeprefix("data: ")) for line in batch_res.text.splitlines() if line.startswith("data: ")]
    assert len(events) == 1
    sub_id = events[0]["submission_id"]

    # Student can fetch handwritten-erased clean copy of their own exam page
    clean_resp = client.get(API + f"/submissions/{sub_id}/pages/1/clean", headers=u)
    assert clean_resp.status_code == 200
    assert clean_resp.headers["content-type"] == "image/jpeg"
    assert len(clean_resp.content) > 500


def test_parse_llm_json_handles_unescaped_latex():
    from app.services.distiller import parse_llm_json

    raw = r"""```json
    {
      "core_concepts": ["速度位移公式 $v^2 - v_0^2 = 2ax$，分式 $\frac{1}{2}at^2$，根式 $\sqrt{2gh}$"],
      "applicable_conditions": ["夹角 $\theta \neq 90^\circ$，方向 $\rightarrow$ 为正"],
      "exam_frequency": 0.92
    }
    ```"""
    parsed = parse_llm_json(raw)
    assert r"\frac{1}{2}" in parsed["core_concepts"][0]
    assert r"\sqrt{2gh}" in parsed["core_concepts"][0]
    assert r"\theta" in parsed["applicable_conditions"][0]
    assert r"\neq" in parsed["applicable_conditions"][0]
    assert r"\rightarrow" in parsed["applicable_conditions"][0]
    assert parsed["exam_frequency"] == 0.92


def test_all_tiered_templates_and_ai_variant_endpoint(client, school, monkeypatch):
    import random
    from app.services.tiered_bank import TIERED_TEMPLATES
    from app.services.variants import equal

    # 1. Stress-test every multi-tier template across all 4 subjects
    total_templates = 0
    for code, tmpls in TIERED_TEMPLATES.items():
        for tmpl in tmpls:
            total_templates += 1
            rng = random.Random(42)
            for _ in range(5):
                item = tmpl.generator(rng)
                assert item["stem"] and item["answer"] is not None and item["solution"]
                assert tmpl.tier in ("medium", "hard")
                assert len(item.get("rubric", [])) >= 2
                ans_s = str(item["answer"])
                assert equal(ans_s, ans_s), f"Invalid answer for {code}/{tmpl.tier}: {ans_s}"
    assert total_templates >= 30

    # 2. Verify /api/v1/papers/ai-variant returns SymPy-verified structured output (offline fallback fast path)
    monkeypatch.setattr(get_settings(), "VISION_API_KEY", "")
    t, _s, _u, _p = school
    session = app.dependency_overrides[get_db]()
    db = next(session)
    node = db.query(KnowledgeNode).filter_by(code="SP-11").first()
    nid = node.id
    session.close()

    res = client.post(
        API + "/papers/ai-variant",
        headers=t,
        json={"node_id": nid, "tier": "hard", "choice": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["verified"] is True
    assert body["stem"] and body["key"] and len(body["choices"]) == 4
    assert body["key"] in ("A", "B", "C", "D")


def test_all_252_pep_cards_seeded_from_distilled_corpus(client, school):
    from app.models.learning import KnowledgeCard
    from app.services.distiller import seed_default_pep_cards

    session = app.dependency_overrides[get_db]()
    db = next(session)
    seed_default_pep_cards(db)
    total_nodes = db.query(KnowledgeNode).count()
    total_cards = db.query(KnowledgeCard).count()
    session.close()
    assert total_nodes == 252
    assert total_cards == 252


def test_v5_flexible_paper_formats_and_sectioned_exports(client, school):
    t, s, _u, _p = school

    # 1. All-choice paper (with OMR card support)
    p_choice = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "physics", "student_id": s["id"], "mode": "single", "paper_format": "all_choice", "count": 5},
    ).json()[0]
    assert len(p_choice["items"]) == 5
    assert all(len(it["choices"]) == 4 and it["kind"] == "choice" for it in p_choice["items"])
    assert p_choice["choice"] is True

    # 2. All-blank paper
    p_blank = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "physics", "student_id": s["id"], "mode": "single", "paper_format": "all_blank", "count": 4},
    ).json()[0]
    assert len(p_blank["items"]) == 4
    assert all(len(it["choices"]) == 0 and it["kind"] == "number" for it in p_blank["items"])

    # 3. All-essay paper (with step rubrics summing exactly to item points)
    p_essay = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "physics", "student_id": s["id"], "mode": "single", "paper_format": "all_essay", "count": 3, "total": 45},
    ).json()[0]
    assert len(p_essay["items"]) == 3
    assert sum(it["points"] for it in p_essay["items"]) == 45
    assert all(it["kind"] == "manual" and sum(r["points"] for r in it["rubric"]) == it["points"] for it in p_essay["items"])

    # 4. Official 2025/2026 Gaokao Math 19-question 150-point blueprint
    p_gk19 = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "math", "student_id": s["id"], "mode": "single", "blueprint": "gaokao_math_19"},
    ).json()[0]
    assert len(p_gk19["items"]) == 19
    assert sum(it["points"] for it in p_gk19["items"]) == 150
    sections = [it.get("section") for it in p_gk19["items"]]
    assert sections.count("一、单项选择题") == 8
    assert sections.count("二、多项选择与综合辨析") == 3
    assert sections.count("三、填空题") == 3
    assert sections.count("四、解答题") == 5
    assert [it["points"] for it in p_gk19["items"][-5:]] == [13, 15, 15, 17, 17]

    # 5. Custom mix (2 choice + 2 blank + 2 essay) + PDF & Word sectioned export
    p_mix = client.post(
        API + "/papers",
        headers=t,
        json={
            "subject": "chemistry",
            "student_id": s["id"],
            "mode": "single",
            "paper_format": "custom_mix",
            "choice_count": 2,
            "blank_count": 2,
            "essay_count": 2,
            "total": 60,
        },
    ).json()[0]
    assert len(p_mix["items"]) == 6
    assert sum(it["points"] for it in p_mix["items"]) == 60
    pdf_resp = client.get(API + f"/papers/{p_mix['id']}/pdf/student", headers=t)
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF")
    docx_resp = client.get(API + f"/papers/{p_mix['id']}/pdf/word", headers=t)
    assert docx_resp.status_code == 200
    with ZipFile(BytesIO(docx_resp.content)) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")
        assert "一、选择题" in xml and "二、填空题" in xml and "三、解答题" in xml


def test_v5_figures_in_generated_papers_exports_and_manual_crop(client, school, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t, s, u, _p = school

    # Exercise a topic with parameterized v-t diagrams. Three unconstrained
    # questions can legitimately all be text-only, especially after bank additions.
    nodes = client.get(API + "/catalog?stage=senior&subject=physics", headers=t).json()
    node_id = next(n["id"] for n in nodes if n["code"] == "SP-01")
    response = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "physics", "student_id": s["id"], "node_ids": [node_id],
              "mode": "single", "paper_format": "all_essay", "count": 3},
    )
    assert response.is_success, response.text
    p_phys = response.json()[0]
    assert len(p_phys["items"]) == 3
    assert all(it["node"] == node_id for it in p_phys["items"])
    assert all(it.get("figure_svg", "").startswith("<svg") for it in p_phys["items"])
    for item in p_phys["items"]:
        assert item["section"] == "一、解答题"
        spec = item["figure_spec"]
        assert spec["strict_match"] and spec["type"] == "vt_graph"
        params = spec["params"]
        if params.get("mode") == "accelerate_brake":
            assert params["brake"] == 2 * params["a"]
            assert f"{params['t']} s" in item["stem"] and f">{params['t']}</text>" in item["figure_svg"]
            assert "L198 44 L270 154" in item["figure_svg"]
        else:
            assert params.get("mode") == "decel"
            assert f"v_0={params['v0']}" in item["stem"] and f"v₀={params['v0']}" in item["figure_svg"]
            assert f"a={params['a']}" in item["stem"] and f"−{params['a']} m/s²" in item["figure_svg"]
    # Deterministically verify the accelerate_brake capstone diagram regardless of random draw
    import random as _rand
    from app.services.diagrams import build_question_figure
    from app.services.question_bank.capstones import braking as _sp01_braking

    cap_raw = _sp01_braking(_rand.Random(7))
    cap_spec = cap_raw["figure_spec"]
    cap_params = cap_spec["params"]
    cap_svg, _ = build_question_figure("SP-01", cap_raw["stem"], figure_spec=cap_spec)
    assert cap_spec["strict_match"] and cap_spec["type"] == "vt_graph"
    assert cap_params["brake"] == 2 * cap_params["a"]
    assert f"{cap_params['t']} s" in cap_raw["stem"] and f">{cap_params['t']}</text>" in cap_svg
    assert "L198 44 L270 154" in cap_svg
    pdf_bytes = client.get(API + f"/papers/{p_phys['id']}/pdf/student", headers=t).content
    assert pdf_bytes.startswith(b"%PDF")
    import pypdfium2 as pdfium
    from contextlib import closing
    sheet_bytes = client.get(API + f"/papers/{p_phys['id']}/pdf/sheet", headers=t).content
    with closing(pdfium.PdfDocument(sheet_bytes)) as sheet:
        text = "".join(page.get_textpage().get_text_bounded() for page in sheet)
        assert "一、解答题" in "".join(text.split())
    docx_bytes = client.get(API + f"/papers/{p_phys['id']}/pdf/word", headers=t).content
    with ZipFile(BytesIO(docx_bytes)) as zf:
        media_files = [n for n in zf.namelist() if n.startswith("word/media/")]
        assert len(media_files) >= 1, f"Expected embedded diagram PNG in Word docx, got {zf.namelist()}"

    # 2. Uploaded scanned exam supports PUT /questions/{id}/crop + original & clean crop endpoints
    img = np.full((400, 500, 3), 248, dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (220, 180), (15, 15, 15), 2)
    cv2.circle(img, (130, 110), 30, (15, 15, 220), 3)  # red mark
    _, jpg = cv2.imencode(".jpg", img)
    batch_resp = client.post(
        API + "/submissions/batch-free",
        headers=t,
        data={
            "subject": "physics",
            "title": "带图原卷测试",
            "student_ids": json.dumps([s["id"]]),
            "demo_mode": "true",
        },
        files=[("files", ("scan.jpg", jpg.tobytes(), "image/jpeg"))],
    )
    assert batch_resp.status_code == 200
    ev0 = [json.loads(ln.removeprefix("data: ")) for ln in batch_resp.text.splitlines() if ln.startswith("data: ")][0]
    sub = client.get(API + f"/submissions/{ev0['submission_id']}", headers=t).json()
    q0 = sub["questions"][0]
    # Before manual crop, visual physics question still provides fallback figure_svg
    assert q0["figure_svg"] and "<svg" in q0["figure_svg"]

    # Teacher manually boxes the original diagram region on page 1
    crop_put = client.put(
        API + f"/questions/{q0['id']}/crop",
        headers=t,
        json={"page": 1, "box": [50, 50, 480, 480]},
    )
    assert crop_put.status_code == 200
    assert crop_put.json()["crop"] is True

    # Reload submission detail -> crop is now True and both original & handwriting-erased crops work
    reloaded = client.get(API + f"/submissions/{sub['id']}", headers=t).json()
    assert reloaded["questions"][0]["crop"] is True
    raw_crop = client.get(API + f"/submissions/{sub['id']}/pages/0?question={q0['id']}", headers=t)
    clean_crop = client.get(API + f"/submissions/{sub['id']}/pages/0?question={q0['id']}&clean=true", headers=u)
    assert raw_crop.status_code == 200 and raw_crop.headers["content-type"] == "image/jpeg"
    assert clean_crop.status_code == 200 and clean_crop.headers["content-type"] == "image/jpeg"


def test_v6_oss_deep_optimizations(client, school, monkeypatch, tmp_path):
    """Verify FSRS-5 memory scheduler, BKT+IRT-2PL diagnosis, BM25F graph search, OpenCV layout detector, and STACK formula grading."""
    from datetime import date, timedelta
    from app.services.fsrs import estimate_mistake_fsrs
    from app.services.diagnosis.cognitive import bkt_mastery_probability, estimate_irt_2pl_theta
    from app.services.grading import formula_equal
    from app.services.layout import detect_figure_regions_bgr

    # 1. FSRS-5 DSR model: retrievability drops with elapsed days, stability grows with step
    st_fresh = estimate_mistake_fsrs(step=0, exam_date=date.today(), due=date.today(), node_difficulty=4)
    st_old = estimate_mistake_fsrs(step=0, exam_date=date.today() - timedelta(days=10), due=date.today(), node_difficulty=4)
    st_step2 = estimate_mistake_fsrs(step=2, exam_date=date.today() - timedelta(days=10), due=date.today() + timedelta(days=3), node_difficulty=4)
    assert st_fresh.retrievability == 100.0
    assert st_old.retrievability < 65.0 and st_old.forgetting_risk == "critical"
    assert st_step2.stability_days > st_fresh.stability_days

    # 2. BKT + IRT-2PL cognitive diagnosis
    bkt_choice_once, _ = bkt_mastery_probability([(True, 1.0, True)], difficulty=4)
    bkt_open_twice, conf2 = bkt_mastery_probability([(True, 1.0, False), (True, 1.0, False)], difficulty=4)
    # Lucky guess on 1 choice must yield lower BKT mastery than 2 verified open-ended solves
    assert bkt_choice_once < bkt_open_twice and conf2 > 50.0
    irt_high = estimate_irt_2pl_theta([(1.0, 5, False), (1.0, 4, False), (1.0, 3, False)])
    irt_low = estimate_irt_2pl_theta([(0.0, 2, False), (0.0, 3, False), (0.2, 2, False)])
    assert irt_high["irt_theta"] > 0.5 and irt_low["irt_theta"] < -0.5
    assert irt_high["predicted_score_rate"] > irt_low["predicted_score_rate"]

    # 3. STACK-inspired multi-variable symbolic formula equivalence (zero eval!)
    assert formula_equal("t*(v0 + 0.5*a*t)", "v0*t + 1/2*a*t^2")
    assert formula_equal("a = F/m", "F = m*a")
    assert formula_equal("sin(pi/6)", "1/2")
    assert not formula_equal("v0*t + a*t^2", "v0*t + 1/2*a*t^2")
    assert evaluate({"kind": "formula", "key": "F = m*a", "choices": [], "unit": ""}, "a = F / m")[0] is True

    # 4. Local OpenCV exam diagram auto-detector
    page_img = np.full((900, 700, 3), 250, dtype=np.uint8)
    cv2.rectangle(page_img, (120, 180), (460, 420), (20, 20, 20), 3)
    cv2.circle(page_img, (290, 300), 75, (20, 20, 20), 2)
    regions = detect_figure_regions_bgr(page_img)
    assert len(regions) >= 1 and regions[0]["kind"] == "figure"

    # 5. BM25F + STEM synonym search + cognitive_summary + detect-figures API E2E
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    t, s, u, _p = school
    # Searching synonym "铅垂高" should rank JM-10 (二次函数综合) near top via BM25F + synonym expansion
    hits = client.get(API + "/catalog?stage=junior&subject=math&book=6&q=铅垂高").json()
    assert hits and any(h["code"] in ("JM-09", "JM-10") for h in hits[:3])

    # Student report includes cognitive_summary + BKT fields on tested nodes
    _, jpg = cv2.imencode(".jpg", page_img)
    batch_resp = client.post(
        API + "/submissions/batch-free",
        headers=t,
        data={"subject": "physics", "title": "V6认知与图区测试", "student_ids": json.dumps([s["id"]]), "demo_mode": "true"},
        files=[("files", ("page1.jpg", jpg.tobytes(), "image/jpeg"))],
    )
    ev0 = [json.loads(ln.removeprefix("data: ")) for ln in batch_resp.text.splitlines() if ln.startswith("data: ")][0]
    det = client.post(API + f"/submissions/{ev0['submission_id']}/pages/1/detect-figures", headers=t).json()
    assert len(det["regions"]) >= 1

    diag = client.get(API + f"/analytics/students/{s['id']}?subject=physics", headers=t).json()
    assert "irt_theta" in diag["cognitive_summary"] and diag["cognitive_summary"]["bkt_tracked_nodes"] >= 1
    mistakes = client.get(API + f"/students/{s['id']}/mistakes?subject=physics", headers=u).json()
    assert mistakes and "retrievability" in mistakes[0] and "stability_days" in mistakes[0]
