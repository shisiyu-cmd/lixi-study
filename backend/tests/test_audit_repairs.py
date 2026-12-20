"""End-to-end regression coverage for the post-Phase 6 review."""
import base64
import importlib.util
import random
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document
from docx.oxml.ns import qn
from fastapi.testclient import TestClient
from PIL import Image

from app.api.common import question_totals
from app.services.tiered_bank import available_tiers_for_code
from app.services.variants import _safe_distractors, choice_identity, question_bank_templates
from test_phase2_question_bank import API, _register_school


def test_bank_formulas_and_tiers():
    def check(obj):
        if isinstance(obj, dict):
            for value in obj.values():
                check(value)
        elif isinstance(obj, (list, tuple)):
            for value in obj:
                check(value)
        elif isinstance(obj, str):
            assert "{{" not in obj and obj.count("$") % 2 == 0, obj

    for code, templates in question_bank_templates().items():
        assert set(available_tiers_for_code(code)) == {"basic", "medium", "hard"}
        for template in templates:
            for seed in (0, 7, 42):
                check(template.generator(random.Random(seed)))


def test_rendered_choices_and_legacy_totals():
    options = ["3", *_safe_distractors(3, ["3", 3.0, "6/2", "4", "4.0"])]
    assert len(set(map(choice_identity, options))) == len(options) == 4
    sub = SimpleNamespace(total_obtained=11, total_max=26, questions=[])
    assert question_totals(sub) == (11, 26)
    sub.questions = [SimpleNamespace(obtained_score=s, max_score=m) for s, m in [(3, 6), (4, 8), (6, 12)]]
    assert question_totals(sub) == (13, 26)


@pytest.mark.parametrize("subject,bp,count,score,essays", [
    ("physics", "gaokao_physics_std", 15, 100, 3),
    ("math", "gaokao_math_19", 19, 150, 5),
])
def test_structured_paper_and_rescoring(client, subject, bp, count, score, essays):
    t, s, u = _register_school(client, "repair" + subject)
    paper = client.post(API + "/papers", headers=t, json={
        "subject": subject, "student_id": s["id"], "mode": "single", "blueprint": bp,
    }).json()[0]
    url = API + "/papers/" + str(paper["id"])
    items = paper["items"]
    assert len(items) == count and sum(it["points"] for it in items) == score
    for item in items:
        choices = item.get("choices") or []
        assert len(choices) == len(set(map(choice_identity, choices)))
    for item in items[-essays:]:
        assert len(item["sub_questions"]) >= 2
        assert sum(q["points"] for q in item["sub_questions"]) == item["points"]
    assert client.put(url + "/items", headers=u, json={"points": {"0": 7}}).status_code == 403
    result = client.put(url + "/items", headers=t, json={"points": {"0": 7, str(count - 1): 17}})
    assert result.status_code == 200, result.text[:250]
    changed = result.json()["items"]
    last = changed[-1]
    assert sum(q["points"] for q in last["sub_questions"]) == 17
    assert sum(q["points"] for q in last["rubric"]) == 17
    assert "每小题" not in changed[0]["section_note"].split("。")[0]
    if subject == "physics":
        assert "31 分" in changed[0]["section_note"]
        for layout, cols, width in [("a4_single", 1, 210), ("a4_double", 2, 210), ("a3_double", 2, 420)]:
            doc = Document(BytesIO(client.get(url + "/pdf/word?layout=" + layout, headers=t).content))
            sec = doc.sections[-1]
            assert round(sec.page_width.mm) == width and round(sec.page_height.mm) == 297
            assert sec._sectPr.xpath("./w:cols")[0].get(qn("w:num")) == str(cols)
            assert sec._sectPr.xpath("./w:pgBorders/w:left")
            assert "参考答案" not in doc.element.body.xpath("string(.)")
        invalid = dict(items[0], choices=["3", "3.0", "4", "5"])
        assert client.put(url + "/items", headers=t, json={"items": [invalid]}).status_code == 422
        assert client.put(url + "/items", headers=t, json={"items": [items[0]] * 60}).status_code == 200
        for size, status in ((61, 422), (60, 200)):
            assert client.post(url + "/submit", headers=u, json={"answers": ["A"] * size}).status_code == status


def test_optional_ocr_token_checked_before_decode(monkeypatch):
    path = Path(__file__).resolve().parents[2] / "ocr-sidecar" / "app.py"
    spec = importlib.util.spec_from_file_location("repair_sidecar", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("LOCAL_OCR_TOKEN", "isolated-test-token")
    monkeypatch.setenv("OCR_SIDECAR_DEV_MOCK", "1")
    with TestClient(module.app) as client:
        buf = BytesIO()
        Image.new("RGB", (100, 100), "white").save(buf, format="PNG")
        body = {"image_base64": base64.b64encode(buf.getvalue()).decode()}
        for auth in ("", "Bearer wrong", "Basic isolated-test-token"):
            assert client.post("/recognize", json=body, headers={"Authorization": auth}).status_code == 401
        ok = client.post("/recognize", json=body, headers={"Authorization": "Bearer isolated-test-token"})
        assert ok.status_code == 200


def test_class_paper_total_is_per_student(client):
    t, _, _ = _register_school(client, "repairclass")
    cid = client.get(API + "/classrooms", headers=t).json()[0]["id"]
    client.post(API + "/students", headers=t, json={
        "name": "同班乙", "classroom_id": cid, "stage": "senior", "grade_label": "高二",
    })
    first, second = client.post(API + "/papers", headers=t, json={
        "subject": "math", "mode": "class", "classroom_id": cid, "blueprint": "gaokao_math_19",
    }).json()
    url = API + "/papers/"
    assert first["exam"] == second["exam"]
    points = first["items"][0]["points"]
    updated = client.put(url + str(first["id"]) + "/items", headers=t, json={"points": {"0": points + 4}})
    assert updated.json()["total"] == first["total"] + 4
    assert client.get(url + str(second["id"]), headers=t).json()["total"] == second["total"]


def test_vt_graph_uses_numeric_parameters_and_preserves_half_metre():
    from app.services.diagrams import build_question_figure
    from app.services.question_bank.physics_senior import _sp01_h, _sp01_m

    motion = _sp01_m(random.Random(1))
    spec = motion["figure_spec"]
    svg, caption = build_question_figure("SP-01", motion["stem"], figure_spec=spec)
    params = spec["params"]
    assert f"v₀={params['v0']} m/s，a={params['a']} m/s²，t=4 s" in caption
    assert f"v={params['v0'] + 4 * params['a']}" in svg
    _, generic = build_question_figure("SP-01", "")
    assert "v₀=v₀" not in generic
    for seed in range(40):
        braking = _sp01_h(random.Random(seed))
        values = braking["figure_spec"]["params"]
        assert braking["answer"] == values["v0"] ** 2 / (2 * values["a"])
