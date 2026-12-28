"""Permanent regression tests locking in all 7 real-world blind-benchmark fixes."""

from __future__ import annotations

import io
import random
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi import HTTPException
from PIL import Image, ImageDraw

from app.api.common import validate_upload_content
from app.services import omr
from app.services.diagrams import build_question_figure, resolve_figure_spec
from app.services.distiller import parse_llm_json
from app.services.grading import evaluate_score
from app.services.layout import detect_question_regions_bgr
from app.services.parser.vision_parser import sympy_verify_arithmetic
from app.services.tiered_bank import TIERED_TEMPLATES
from app.services.variants import choice_identity, question_bank_templates
from test_learning import school as school  # noqa: PLC0414


def test_omr_reads_tilted_dark_desk_shadowed_and_40q_cards():
    """OMR corner alignment must succeed on real dark-desk phone shots, tilt, shadow, crease, and light pencil."""
    rng = random.Random(77)
    for total in (20, 40):
        truth = [rng.choice("ABCD") for _ in range(total)]
        items = [{"choices": ["A1", "B2", "C3", "D4"], "stem": f"Q{i+1}", "key": truth[i]} for i in range(total)]
        paper = SimpleNamespace(id=101, token="tok_desk_ok", manifest_version="mv_desk01", items=items, exam=None)
        pil = omr.card(paper, "SID001")
        draw = ImageDraw.Draw(pil)
        r = 14 if total > 20 else 16
        for i, ans in enumerate(truth):
            cx, cy = omr.centers(i, total=total)["ABCD".index(ans)]
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=35 if total == 20 else 120)
        gray = np.array(pil)
        h, w = gray.shape
        pad = 90
        canvas = np.full((h + 2 * pad, w + 2 * pad), 72, dtype=np.uint8)
        canvas[pad : pad + h, pad : pad + w] = gray
        ch, cw = canvas.shape
        # Perspective skew + diagonal shadow
        src = np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]])
        dst = np.float32([[cw * 0.06, ch * 0.03], [cw * 0.94, 0], [cw * 0.98, ch * 0.97], [0, ch * 0.94]])
        warped = cv2.warpPerspective(canvas, cv2.getPerspectiveTransform(src, dst), (cw, ch), borderValue=65)
        yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
        grad = 1.0 - 0.45 * np.clip((xx / cw * 0.65 + yy / ch * 0.55 - 0.2), 0.0, 1.0)
        shaded = np.clip(warped.astype(np.float32) * grad, 0, 255).astype(np.uint8)
        ok, buf = cv2.imencode(".jpg", shaded, [cv2.IMWRITE_JPEG_QUALITY, 72])
        assert ok
        tok, answers, confs, _ = omr.scan(buf.tobytes(), total=total)
        assert tok == "tok_desk_ok"
        assert answers == truth
        assert all(c >= 0.8 for c in confs)


def test_layout_strips_dark_desk_and_prevents_false_two_column_split():
    """Phone shots on dark desks must still segment questions; wide single-column strokes must not split into 2 cols."""
    paper = np.full((1200, 900, 3), 250, dtype=np.uint8)
    # Draw 4 horizontal single-column questions spanning across the page center
    for y in (90, 320, 560, 820):
        cv2.rectangle(paper, (80, y), (820, y + 36), (20, 20, 20), -1)
        cv2.rectangle(paper, (80, y + 52), (760, y + 82), (25, 25, 25), -1)
    # Surround with dark wooden desk border
    desk = np.full((1380, 1080, 3), (60, 75, 92), dtype=np.uint8)
    desk[90:1290, 90:990] = paper
    blocks = detect_question_regions_bgr(desk, max_blocks=16)
    assert len(blocks) == 4
    assert all(b["column"] == 1 for b in blocks)
    assert max(b["height_ratio"] for b in blocks) < 0.25


def test_upload_content_accepts_mismatched_valid_image_ext_and_rejects_forgeries():
    """Valid PNG bytes saved as .jpg (common WeChat/phone export) must normalize to .png; forged/PDF spoofs must 422."""
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buf, format="PNG")
    png_bytes = buf.getvalue()

    assert validate_upload_content(".jpg", png_bytes) == ".png"
    assert validate_upload_content(".png", png_bytes) == ".png"

    with pytest.raises(HTTPException) as exc1:
        validate_upload_content(".png", b"not-a-real-png")
    assert exc1.value.status_code == 422

    with pytest.raises(HTTPException) as exc2:
        validate_upload_content(".pdf", png_bytes)
    assert exc2.value.status_code == 422

    with pytest.raises(HTTPException) as exc3:
        validate_upload_content(".jpg", b"%PDF-1.4 fake pdf in jpg")
    assert exc3.value.status_code == 422


def test_judgment_engine_blind_benchmark_cases_allow_and_deny():
    """Lock in all 25 previously false-rejected valid student answers AND the 1 chemical coefficient false-accept."""
    allow_cases = [
        ({"kind": "number", "key": "12", "points": 5}, "答：12", "math"),
        ({"kind": "number", "key": "5", "points": 5}, "x=5", "math"),
        ({"kind": "number", "key": "0.5", "points": 5}, "50%", "math"),
        ({"kind": "number", "key": "-7/2", "points": 5}, "－3.5", "math"),
        ({"kind": "number", "key": "1/2", "points": 5}, "1:2", "math"),
        ({"kind": "number", "key": "3/2", "points": 5}, "二分之三", "math"),
        ({"kind": "number", "key": "5", "points": 5}, "5。", "math"),
        ({"kind": "number", "key": "10", "unit": "Ω", "points": 4}, "10欧姆", "physics"),
        ({"kind": "number", "key": "5", "unit": "N", "points": 4}, "5N，方向向右", "physics"),
        ({"kind": "interval", "key": "[1, 3)", "points": 5}, "x∈[1,3)", "math"),
        ({"kind": "interval", "key": "[1, 3)", "points": 5}, "1≤a<3", "math"),
        ({"kind": "interval", "key": "[1, 3)", "points": 5}, "{x|1≤x<3}", "math"),
        ({"kind": "interval", "key": "[2, +∞)", "points": 5}, "x>=2", "math"),
        ({"kind": "interval", "key": "(-∞, 1)", "points": 5}, "x<1", "math"),
        ({"kind": "interval", "key": "(-∞, 0)∪(2, +∞)", "points": 5}, "x<0或x>2", "math"),
        ({"kind": "formula", "key": "T = 2*pi*sqrt(L/g)", "points": 5}, r"T=2\pi\sqrt{\frac{L}{g}}", "physics"),
        ({"kind": "polynomial", "key": "x^2 - 1", "points": 5}, "y = (x-1)(x+1)", "math"),
        ({"kind": "polynomial", "key": "t^2 + 2t", "points": 5}, "t(t+2)", "math"),
        ({"kind": "reaction", "key": "2H2O2 = 2H2O + O2", "points": 4}, "2H2O2 =MnO2= 2H2O + O2↑", "chemistry"),
        ({"kind": "reaction", "key": "2H2 + O2 = 2H2O", "points": 4}, r"2\text{H}_2 + \text{O}_2 = 2\text{H}_2\text{O}", "chemistry"),
        ({"kind": "reaction", "key": "CaCO3 + 2HCl = CaCl2 + H2O + CO2", "points": 4}, "CaCO3(s) + 2HCl(aq) = CaCl2(aq) + H2O(l) + CO2(g)", "chemistry"),
        (
            {
                "kind": "multi_blank",
                "points": 6,
                "sub_questions": [
                    {"label": "(1)", "kind": "number", "answer": "2", "points": 3},
                    {"label": "(2)", "kind": "number", "answer": "5", "points": 3},
                ],
            },
            "2，5",
            "math",
        ),
        (
            {
                "kind": "open_constraint",
                "points": 5,
                "stem": "偶函数且在x>0递增，过(0,1)",
                "open_constraints": {"var": "x", "real_domain": True, "parity": "even", "point_values": [[0, 1]], "strictly_increasing_on": "positive"},
            },
            "y = |x| + 1",
            "math",
        ),
    ]
    for item, ans, subj in allow_cases:
        res = evaluate_score(item, ans, max_points=item["points"], subject=subj)
        assert res["correct"] is True, f"Expected ACCEPT for {ans!r} vs {item}: {res}"

    deny_cases = [
        ({"kind": "reaction", "key": "2H2 + O2 = 2H2O", "points": 4}, "4H2 + 2O2 = 4H2O", "chemistry"),
        ({"kind": "interval", "key": "(-∞, 0)∪(2, +∞)", "points": 5}, "(-∞, 0]∪(2, +∞)", "math"),
        ({"kind": "number", "key": "5", "points": 5}, "我觉得不是5是6", "math"),
        ({"kind": "polynomial", "key": "x^2 + 1", "points": 5}, "t^2 + 1", "math"),
    ]
    for item, ans, subj in deny_cases:
        res = evaluate_score(item, ans, max_points=item["points"], subject=subj)
        assert res["correct"] is False, f"Expected REJECT for {ans!r} vs {item}: {res}"


def test_parse_llm_json_trailing_comma_and_sympy_unicode_superscripts():
    parsed = parse_llm_json('{"questions": [{"question_no": "1", "max_score": 5,},]}')
    assert parsed["questions"][0]["max_score"] == 5

    assert sympy_verify_arithmetic("3.14×51²-3.14×49²=628") is True
    assert sympy_verify_arithmetic("800²-1600×798+798²=4") is True
    assert sympy_verify_arithmetic("800²-1600×798+798²=5") is False


def test_agent_grading_preserves_rubric_box_page_red_score_and_triggers_audit(client, school):
    teacher, st, _, _ = school
    tok = client.post(
        "/api/v1/agent-bridge/tokens",
        headers=teacher,
        json={"agent_kind": "antigravity", "subjects": ["physics"], "can_write": True},
    ).json()["token"]
    ahdr = {"Authorization": f"Bearer {tok}"}

    buf = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(buf, format="PNG")
    # Upload PNG bytes with .jpg name to also exercise mismatched-extension normalization end-to-end
    up = client.post(
        "/api/v1/submissions/upload",
        headers=teacher,
        data={"student_id": str(st["id"]), "subject": "physics", "title": "物理实拍盲测", "total_score": "10"},
        files=[("files", ("wechat_photo.jpg", buf.getvalue(), "image/jpeg"))],
    )
    assert up.status_code == 200, up.text
    sub_id = up.json()["id"]

    jobs = client.get("/api/v1/agent-bridge/jobs/next", headers=ahdr).json()
    jid = next(j["id"] for j in jobs if j.get("resource_id") == sub_id)
    assert client.post(f"/api/v1/agent-bridge/jobs/{jid}/claim", headers=ahdr).status_code == 200

    # Submit rubric sum = 4 + 0 = 4, while red_score = 8 -> Fold-1 grading_audit MUST flag mismatch!
    subm = client.post(
        f"/api/v1/agent-bridge/jobs/{jid}/submit",
        headers=ahdr,
        json={
            "questions": [
                {
                    "question_no": "1",
                    "question_type": "calculation",
                    "stem_latex": "求加速度 $a$",
                    "student_answer_summary": "列式正确，代入算错",
                    "max_score": 10,
                    "obtained_score": 4,
                    "red_score": 8,
                    "page": 1,
                    "box": [50, 80, 920, 420],
                    "is_correct": False,
                    "error_type": "计算失误",
                    "confidence": 0.92,
                    "rubric_hits": [
                        {"name": "列出牛顿第二定律", "points": 4, "status": "hit"},
                        {"name": "正确代入数值求解", "points": 6, "status": "miss"},
                    ],
                }
            ]
        },
    )
    assert subm.status_code == 200, subm.text

    det = client.get(f"/api/v1/submissions/{sub_id}", headers=teacher).json()
    q0 = det["questions"][0]
    assert len(q0["rubric"]) == 2
    assert q0["box"] == [50, 80, 920, 420]
    assert q0["page"] == 1
    assert any(f["code"] == "red_vs_rubric_mismatch" for f in q0["audit_flags"])


def test_question_bank_zero_missing_figures_and_zero_distractor_collisions():
    qb = question_bank_templates()
    jm35_data = qb["JM-35"][1].generator(random.Random(17))
    built = build_question_figure("JM-35", jm35_data["stem"], figure_spec=jm35_data.get("figure_spec"))
    assert built and "<svg" in built[0] and "30°" in built[0] and "60°" in built[0]

    for mapping in (TIERED_TEMPLATES, qb):
        for code, tmpls in mapping.items():
            for t in tmpls:
                data = t.generator(random.Random(17))
                stem = str(data.get("stem") or "")
                if any(k in stem for k in ("如图", "下图", "图所示")) and not data.get("figure_spec") and not data.get("figure_svg"):
                    assert resolve_figure_spec(code, stem, data), f"Missing figure for {code}: {stem[:80]}"
                if t.question_style in ("number", "calculation", "choice") and data.get("distractors"):
                    ans_id = choice_identity(str(data.get("answer", data.get("key"))))
                    d_ids = [choice_identity(str(d)) for d in data["distractors"]]
                    assert ans_id not in d_ids, f"Distractor collision in {code}: ans={data.get('answer')} d={data['distractors']}"


def test_round2_held_out_grading_vlm_think_and_rotated_layout():
    """Lock in all Round 2 held-out edge cases: Avogadro/superscripts, \\dfrac, R/comma unions, parallel R, (浓), <think>, rotated paper."""
    r2_allow = [
        ({"kind": "number", "key": "5/6", "points": 5}, r"\dfrac{5}{6}", "math"),
        ({"kind": "number", "key": "7/8", "points": 5}, r"\tfrac{7}{8}", "math"),
        ({"kind": "number", "key": "6.02e23", "points": 5}, r"6.02\times 10^{23}", "chemistry"),
        ({"kind": "number", "key": "1.2e-5", "points": 5}, "1.2×10⁻⁵", "physics"),
        ({"kind": "number", "key": "0.25", "points": 5}, "百分之二十五", "math"),
        ({"kind": "number", "key": "25/2", "points": 5}, "１２．５", "math"),
        ({"kind": "interval", "key": "(-∞, -1]∪[3, +∞)", "points": 5}, r"$(-\infty,-1]\cup[3,+\infty)$", "math"),
        ({"kind": "interval", "key": "(-∞, +∞)", "points": 5}, "x∈R", "math"),
        ({"kind": "interval", "key": "(-∞, 0)∪(2, +∞)", "points": 5}, "(-∞,0),(2,+∞)", "math"),
        ({"kind": "formula", "key": "s = v0*t + 1/2*a*t^2", "points": 5}, r"s = v_0 t + \frac{1}{2}at^2", "physics"),
        ({"kind": "formula", "key": "1/R = 1/R1 + 1/R2", "points": 5}, "R = R1*R2/(R1+R2)", "physics"),
        ({"kind": "formula", "key": "1", "points": 5}, r"\sin^2 x + \cos^2 x", "math"),
        ({"kind": "reaction", "key": "Cu + 4HNO3 = Cu(NO3)2 + 2NO2 + 2H2O", "points": 4}, "Cu + 4HNO3(浓) = Cu(NO3)2 + 2NO2↑ + 2H2O", "chemistry"),
        ({"kind": "choice", "question_kind": "multi_choice", "key": "ABCD", "choices": ["1", "2", "3", "4"], "points": 6}, "全选ABCD", "biology"),
    ]
    for item, ans, subj in r2_allow:
        res = evaluate_score(item, ans, max_points=item["points"], subject=subj)
        assert res["correct"] is True, f"Round 2 allow failed for {ans!r}: {res}"

    # Verify positive-denom guard still rejects subtractive/zero-prone denominators like R1 - R2
    sub_res = evaluate_score({"kind": "formula", "key": "R = R1", "points": 5}, "R*(R1-R2)/(R1-R2) = R1", max_points=5, subject="physics")
    assert sub_res["correct"] is False

    # DeepSeek-R1 / Qwen3 <think> tags with braces inside + JS line comments
    parsed = parse_llm_json('<think>集合 {x|x>0} 验算</think>\n{\n  // 识别结果\n  "questions": [{"question_no": "1", "max_score": 5}]\n}')
    assert parsed["questions"][0]["max_score"] == 5

    # Rotated paper on light-beige desk must NOT clip left-most text
    paper = np.full((1200, 900, 3), 248, dtype=np.uint8)
    for y in (220, 620):
        cv2.rectangle(paper, (90, y), (780, y + 60), (20, 20, 20), -1)
    canvas = np.full((1420, 1120, 3), (160, 185, 205), dtype=np.uint8)
    canvas[110:1310, 110:1010] = paper
    M = cv2.getRotationMatrix2D((560, 710), -6.5, 0.92)
    rot = cv2.warpAffine(canvas, M, (1120, 1420), borderValue=(155, 180, 200))
    blocks = detect_question_regions_bgr(rot, max_blocks=10)
    assert len(blocks) == 2
    assert all(b["box"][0] < 240 and b["box"][2] > 760 for b in blocks), blocks

