"""Targeted regression suite for all 12 findings in output/gemini-review/审查报告.md."""

import importlib.util
import json
import random
import sqlite3
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
import pytest

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import (
    ai_innovate_limiter,
    auth_login_fail_limiter,
    auth_login_ip_burst_limiter,
    auth_login_ip_fail_limiter,
    auth_register_limiter,
)
from app.main import app
from app.models.entities import Exam, ExamSubmission, KnowledgeNode
from app.models.learning import TeacherQuestionBankItem
from app.services import ai_variant
from app.services.diagrams import build_question_figure
from app.services.grading import evaluate_score
from app.services.parser.vision_parser import ParsedExamResult, ParsedQuestion
from app.services.question_bank.innovation_bank import INNOVATION_GENERATORS
from app.services.question_bank.physics_senior import _sp04_h
from scripts import backup_db
from test_learning import register, school  # noqa: F401

API = "/api/v1"


def _db_session():
    from contextlib import contextmanager

    return contextmanager(app.dependency_overrides[get_db])()


def _png_bytes(color="white"):
    buf = BytesIO()
    Image.new("RGB", (320, 260), color).save(buf, "PNG")
    return buf.getvalue()


# ==================== #1 SP-04 inclined projectile answer + diagram ====================
@pytest.mark.parametrize("v0,expected_t", [(4, 0.6), (8, 1.2)])
def test_01_sp04_incline_answer_distractors_grading_and_diagram(v0, expected_t):
    class FixedRng(random.Random):
        def choice(self, seq):
            return v0

    item = _sp04_h(FixedRng(0))
    assert float(item["answer"]) == pytest.approx(expected_t)
    assert f"={expected_t}\\text{{ s}}" in item["solution"]
    # Correct answer must NOT appear in distractors and all 3 distractors must be distinct
    distractors = [float(x) for x in item["distractors"]]
    assert all(abs(d - expected_t) > 1e-6 for d in distractors)
    assert len(set(distractors)) == 3

    # Grade student answer through real grading engine
    paper_item = {"kind": "number", "points": 4, "key": str(item["answer"]), "unit": item["unit"]}
    assert evaluate_score(paper_item, str(expected_t))["score"] == 4
    assert evaluate_score(paper_item, str(round(expected_t / 2, 2)))["score"] == 0

    # Diagram must draw an inclined plane polygon with angle and landing point, not flat ground height
    fig = build_question_figure("SP-04", item["stem"], figure_spec=item["figure_spec"])
    assert fig is not None
    svg, caption = fig
    assert "斜面平抛" in caption
    root = ET.fromstring(svg)
    tags = {el.tag.split("}")[-1] for el in root.iter()}
    assert "polygon" in tags and "path" in tags
    texts = " ".join("".join(el.itertext()) for el in root.iter() if el.tag.endswith("text"))
    assert "37°" in texts and f"v₀={v0} m/s" in texts and "落点 P" in texts
    assert "高度 h" not in texts


# ==================== #2 Innovation node/type strict matching & safe defaults ====================
def test_02_innovation_matching_exact_subject_only_missing_type_and_legacy(client, school):
    teacher, _, _, _ = school
    with _db_session() as db:
        # Pick one exact (stage, subject, code, type) from INNOVATION_GENERATORS
        st0, sub0, code0, itype0, _ = INNOVATION_GENERATORS[0]
        exact_node = db.query(KnowledgeNode).filter_by(stage=st0, subject=sub0, code=code0).first()
        assert exact_node is not None
        # Find a node in junior physics that has NO template in INNOVATION_GENERATORS (e.g. JP-01)
        inn_codes = {(r[0], r[1], r[2]) for r in INNOVATION_GENERATORS}
        unmatched_node = (
            db.query(KnowledgeNode)
            .filter_by(stage="junior", subject="physics")
            .order_by(KnowledgeNode.code.asc())
            .all()
        )
        unmatched = next(n for n in unmatched_node if ("junior", "physics", n.code) not in inn_codes)
        # Find a different innovation type not present for exact_node
        present_types = {r[3] for r in INNOVATION_GENERATORS if r[0] == st0 and r[1] == sub0 and r[2] == code0}
        missing_type = next(t for t in ("new_definition", "tech_context", "open_ended", "lab_innovation", "cross_discipline") if t not in present_types)

    # (a) Exact match (still preview-only when client omits save_to_bank)
    r_exact = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={"node_id": exact_node.id, "background_material": "精确命中测试素材1234", "innovation_type": itype0},
    )
    assert r_exact.status_code == 200
    d_exact = r_exact.json()
    assert d_exact["node_matched"] is True and d_exact["type_matched"] is True and d_exact["verified"] is True
    assert d_exact["bank_item_id"] is None and d_exact["requires_confirmation"] is True

    # (b) Unmatched node (even if legacy client passes save_to_bank=True and omits auto_save_on_fallback)
    r_miss = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={
            "node_id": unmatched.id,
            "background_material": "未命中考点测试素材1234",
            "innovation_type": "tech_context",
            "save_to_bank": True,
        },
    )
    assert r_miss.status_code == 200
    d_miss = r_miss.json()
    assert d_miss["node_matched"] is False
    assert d_miss["verified"] is False
    assert d_miss["source_node_code"] != unmatched.code
    assert d_miss["item"]["code"] != unmatched.code
    assert d_miss["bank_item_id"] is None

    # (c) Matched node but missing requested innovation type
    r_mtype = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={
            "node_id": exact_node.id,
            "background_material": "缺指定题型测试素材1234",
            "innovation_type": missing_type,
            "save_to_bank": True,
            "auto_save_on_fallback": True,
        },
    )
    assert r_mtype.status_code == 200
    d_mtype = r_mtype.json()
    assert d_mtype["node_matched"] is True and d_mtype["type_matched"] is False and d_mtype["verified"] is False
    assert d_mtype["bank_item_id"] is None

    with _db_session() as db:
        assert db.query(TeacherQuestionBankItem).count() == 0


# ==================== #3 AI verifier rejects wrong math & missing answers ====================
def test_03_ai_verifier_rejects_wrong_answer_and_incomplete_and_flags_unverified(client, school, monkeypatch):
    teacher, _, _, _ = school
    cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=teacher).json()
    node_id = cat[0]["id"]
    settings = get_settings()
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock-key")
    monkeypatch.setattr(settings, "VISION_BASE_URL", "http://127.0.0.1:1")

    def make_client(payload_dict):
        class FakeOpenAI:
            def __init__(self, **kwargs):
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

            def _create(self, **kwargs):
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload_dict, ensure_ascii=False)))]
                )

        return FakeOpenAI

    # (a) Wrong math: 2*3 = 99 MUST be rejected and NOT saved
    monkeypatch.setattr(
        ai_variant,
        "OpenAI",
        make_client(
            {
                "stem": "某高铁匀加速通过桥面，已知初速度为 2 m/s，持续 3 s，求某数值乘积结果。",
                "context_carrier": "错算测试",
                "question_kind": "blank",
                "points": 6,
                "answer": "99",
                "verify_expr": "2*3",
                "solution": "计算 2×3 得出结果。",
            }
        ),
    )
    r_wrong = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={"node_id": node_id, "background_material": "高铁匀加速桥面情境1234", "save_to_bank": True},
    )
    assert r_wrong.status_code == 200
    d_wrong = r_wrong.json()
    assert d_wrong["is_fallback"] is True
    assert d_wrong["fallback_reason"] == "llm_verify_failed"
    assert d_wrong["bank_item_id"] is None
    assert d_wrong["item"].get("key") != "99"

    # (b) Empty answer & empty solution MUST be rejected and NOT saved
    monkeypatch.setattr(
        ai_variant,
        "OpenAI",
        make_client(
            {
                "stem": "某新能源飞行器在试验场试飞，分析其起飞阶段运动规律并计算对应物理量。",
                "context_carrier": "空答案测试",
                "question_kind": "blank",
                "points": 6,
                "answer": "",
                "solution": "",
            }
        ),
    )
    r_empty = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={"node_id": node_id, "background_material": "新能源飞行器起飞测试1234", "save_to_bank": True},
    )
    assert r_empty.status_code == 200
    assert r_empty.json()["fallback_reason"] == "llm_incomplete"
    assert r_empty.json()["bank_item_id"] is None

    # (c) Complete essay WITHOUT verify_expr -> preview accepted as unverified, NEVER auto-saved
    monkeypatch.setattr(
        ai_variant,
        "OpenAI",
        make_client(
            {
                "stem": "某深海探测器下潜过程中受流体阻力影响，请结合牛顿定律与能量守恒分析其下潜运动过程。",
                "context_carrier": "深海探测器",
                "question_kind": "essay_multi_part",
                "points": 12,
                "sub_questions": [
                    {"label": "(1)", "prompt": "求初始加速度表达式", "points": 5, "answer": "a=g-f/m", "kind": "manual"},
                    {"label": "(2)", "prompt": "分析收尾速度条件", "points": 7, "answer": "合外力为零时达最大速度", "kind": "manual"},
                ],
                "solution": "由受力分析与牛顿第二定律推导两问结论，满足合外力为零时速度最大。",
            }
        ),
    )
    r_unver = client.post(
        API + "/my-bank/ai-innovate",
        headers=teacher,
        json={"node_id": node_id, "background_material": "深海探测器下潜动力学1234", "save_to_bank": True},
    )
    assert r_unver.status_code == 200
    d_unver = r_unver.json()
    assert d_unver["is_fallback"] is False
    assert d_unver["verified"] is False
    assert d_unver["needs_teacher_review"] is True
    assert d_unver["bank_item_id"] is None

    with _db_session() as db:
        assert db.query(TeacherQuestionBankItem).count() == 0


def test_03b_ai_multipart_verification_and_edge_cases(client, school, monkeypatch):
    """Recheck P0 #1: multi-part per-subquestion verification, top-level bypass, promptless subqs, >100 pts, numeric 0."""
    teacher, _, _, _ = school
    cat = client.get(API + "/catalog?stage=senior&subject=physics&book=6", headers=teacher).json()
    node_id = cat[0]["id"]
    settings = get_settings()
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock-key")
    monkeypatch.setattr(settings, "VISION_BASE_URL", "http://127.0.0.1:1")

    def make_client(payload_dict):
        class FakeOpenAI:
            def __init__(self, **kwargs):
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

            def _create(self, **kwargs):
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload_dict, ensure_ascii=False)))]
                )

        return FakeOpenAI

    def invoke(payload_dict, bg, save_to_bank=True):
        ai_innovate_limiter.reset()
        monkeypatch.setattr(ai_variant, "OpenAI", make_client(payload_dict))
        r = client.post(
            API + "/my-bank/ai-innovate",
            headers=teacher,
            json={"node_id": node_id, "background_material": bg, "save_to_bank": save_to_bank},
        )
        assert r.status_code == 200, r.text
        return r.json()

    # (1) Q1 verified (2*3=6), Q2 unverified wrong answer 99 -> MUST NOT be verified=True or auto-saved
    d1 = invoke(
        {
            "stem": "某电磁弹射试验台测试舰载模型加速过程，请结合运动学与动力学规律回答以下两小问。",
            "context_carrier": "部分验算多问",
            "question_kind": "essay_multi_part",
            "points": 12,
            "verify_expr": "2*3",
            "sub_questions": [
                {"label": "(1)", "prompt": "求第1阶段速度大小", "points": 5, "answer": "6", "kind": "number"},
                {"label": "(2)", "prompt": "求第2阶段对应位移数值", "points": 7, "answer": "99", "kind": "number"},
            ],
            "solution": "第(1)问由公式计算得6，第(2)问进一步推导得出相应数值。",
        },
        "电磁弹射部分验算多问测试1234",
    )
    assert d1["is_fallback"] is False
    assert d1["verified"] is False
    assert d1["needs_teacher_review"] is True
    assert d1["bank_item_id"] is None
    assert "ai_innovation_partial_verified_needs_review" in d1["item"]["sandbox_checks"]

    # (2) Top-level answer="6" MUST NOT mask wrong Q1 answer="99" when verify_expr="2*3"
    d2 = invoke(
        {
            "stem": "某磁悬浮试验列车沿平直轨道启动并匀加速运行，请结合动力学规律求解下列问题。",
            "context_carrier": "顶层答案绕过",
            "question_kind": "essay_multi_part",
            "points": 12,
            "answer": "6",
            "verify_expr": "2*3",
            "sub_questions": [
                {"label": "(1)", "prompt": "求前3秒末速度", "points": 6, "answer": "99", "kind": "number"},
                {"label": "(2)", "prompt": "求全过程平均速度", "points": 6, "answer": "3", "kind": "number"},
            ],
            "solution": "按速度时间关系计算并校验两个阶段的结果。",
        },
        "磁悬浮顶层答案绕过测试1234",
    )
    assert d2["is_fallback"] is True
    assert d2["fallback_reason"] == "llm_verify_failed"
    assert d2["bank_item_id"] is None

    # (3) Q1 verified (2*3=6), Q2 explicit verify_expr="2*4" with wrong answer="99" -> whole output rejected
    d3 = invoke(
        {
            "stem": "某深空探测器在近地轨道开展变轨推进试验，分析两次点火后的速度增量变化。",
            "context_carrier": "第二问验算失败",
            "question_kind": "essay_multi_part",
            "points": 12,
            "sub_questions": [
                {"label": "(1)", "prompt": "求第一次点火速度增量", "points": 5, "answer": "6", "verify_expr": "2*3", "kind": "number"},
                {"label": "(2)", "prompt": "求第二次点火速度增量", "points": 7, "answer": "99", "verify_expr": "2*4", "kind": "number"},
            ],
            "solution": "两次点火分别应用动量定理与匀变速公式计算。",
        },
        "深空探测器第二问验算失败1234",
    )
    assert d3["is_fallback"] is True
    assert d3["fallback_reason"] == "llm_verify_failed"
    assert d3["bank_item_id"] is None

    # (4) Promptless sub-question MUST NOT be silently stripped to let Q1 pass
    d4 = invoke(
        {
            "stem": "某高速风洞测试翼型气动升力与阻力变化，请依据实验数据回答下列两问。",
            "context_carrier": "缺题干小问",
            "question_kind": "essay_multi_part",
            "points": 10,
            "sub_questions": [
                {"label": "(1)", "prompt": "求第一组工况合外力", "points": 5, "answer": "6", "verify_expr": "2*3", "kind": "number"},
                {"label": "(2)", "prompt": "", "points": 5, "answer": "8", "verify_expr": "2*4", "kind": "number"},
            ],
            "solution": "分别计算两组实验工况的受力并比较分析。",
        },
        "高速风洞缺题干小问测试1234",
    )
    assert d4["is_fallback"] is True
    assert d4["fallback_reason"] == "llm_incomplete"
    assert d4["bank_item_id"] is None

    # (5) Total points > 100 (both 4x30=120 and 2x60=120) MUST be rejected and never auto-saved
    for sq_pts_list in ([30, 30, 30, 30], [60, 60]):
        d5 = invoke(
            {
                "stem": "某大型综合实验平台对多阶段发射过程进行分步评估，请逐问完成定量计算。",
                "context_carrier": "超百分压轴",
                "question_kind": "essay_multi_part",
                "points": sum(sq_pts_list),
                "sub_questions": [
                    {"label": f"({i + 1})", "prompt": f"求第{i + 1}阶段物理量", "points": p, "answer": "6", "verify_expr": "2*3", "kind": "number"}
                    for i, p in enumerate(sq_pts_list)
                ],
                "solution": "各阶段均通过基本公式逐项求解得出结果。",
            },
            f"超百分测试_{len(sq_pts_list)}_1234",
        )
        assert d5["is_fallback"] is True
        assert d5["fallback_reason"] == "llm_incomplete"
        assert d5["bank_item_id"] is None

    with _db_session() as db:
        assert db.query(TeacherQuestionBankItem).count() == 0

    # (6) Numeric 0 answer MUST NOT be treated as empty
    d6 = invoke(
        {
            "stem": "某实验滑块在对称受力条件下到达平衡点，计算此时水平方向合外力对应的无量纲读数。",
            "context_carrier": "零值答案测试",
            "question_kind": "blank",
            "points": 6,
            "answer": 0,
            "verify_expr": "2-2",
            "solution": "两等大反向力相互抵消，故合外力读数为 0。",
        },
        "平衡点零值答案测试1234",
        save_to_bank=True,
    )
    assert d6["is_fallback"] is False
    assert d6["verified"] is True
    assert d6["item"]["key"] == "0"
    assert d6["bank_item_id"] is not None
    with _db_session() as db:
        saved_zero = db.get(TeacherQuestionBankItem, d6["bank_item_id"])
        assert saved_zero is not None and saved_zero.key == "0"

    # (7) Multi-part where ALL sub-questions pass verify_expr -> verified=True and can save
    d7 = invoke(
        {
            "stem": "某双级推进火箭在试验场依次完成两级点火加速，请分步计算两阶段速度增量读数。",
            "context_carrier": "全小问验算通过",
            "question_kind": "essay_multi_part",
            "points": 12,
            "sub_questions": [
                {"label": "(1)", "prompt": "求第一级点火末速度增量", "points": 5, "answer": 6, "verify_expr": "2*3", "kind": "number"},
                {"label": "(2)", "prompt": "求第二级点火末速度增量", "points": 7, "answer": 8, "verify_expr": "2*4", "kind": "number"},
            ],
            "solution": "第(1)问 2×3=6，第(2)问 2×4=8，均满足匀加速关系。",
        },
        "双级推进火箭全小问验算1234",
        save_to_bank=True,
    )
    assert d7["is_fallback"] is False
    assert d7["verified"] is True
    # Calculation checks allow saving, but only the teacher can approve the modeling.
    assert d7["item"]["arithmetic_verified"] is True
    assert d7["needs_teacher_review"] is True and not d7["item"]["teacher_approved"]
    assert d7["bank_item_id"] is not None
    assert [sq["answer"] for sq in d7["item"]["sub_questions"]] == ["6", "8"]


# ==================== #7 All innovation templates & senior science capstones consistency ====================
def test_07_all_innovation_templates_and_senior_science_capstones_consistent():
    from collections import Counter
    from app.seeds.knowledge_graph import KNOWLEDGE_NODES_SEED, PEP_2025_NODES
    from app.services.question_bank import build_question_bank_templates
    from app.services.question_bank.innovation_bank import INNOVATION_LABELS
    from app.services.question_bank.senior_science_caps import TEMPLATES as SC_CAPS
    from app.services.grading import evaluate_open_constraint

    node_map = {r[0]: (r[1], r[2]) for r in list(KNOWLEDGE_NODES_SEED) + list(PEP_2025_NODES)}
    assert len(INNOVATION_GENERATORS) >= 200
    keys = set()
    buckets = Counter()
    distinct_nodes = set()
    for st, sub, code, itype, fn in INNOVATION_GENERATORS:
        key = (st, sub, code, itype)
        assert key not in keys, f"Duplicate innovation key: {key}"
        keys.add(key)
        assert code in node_map and node_map[code] == (st, sub), f"Node mismatch: {key}"
        assert itype in INNOVATION_LABELS
        buckets[(st, sub, itype)] += 1
        distinct_nodes.add(code)
        raw = fn(random.Random(42))
        assert raw.get("stem") and "{{" not in raw["stem"] and "`" not in raw["stem"], f"Bad stem: {key}"
        assert raw.get("solution") and "{{" not in raw["solution"], f"Bad solution: {key}"
        assert len(raw.get("scaffolding_hints") or []) >= 2
        raw_subqs = raw.get("sub_questions") or []
        raw_rubric = raw.get("rubric") or []
        pts, subqs, rubric = ai_variant._reconcile_points_and_rubric(
            raw_subqs, raw_rubric, int(raw.get("points") or (12 if raw_subqs else 6))
        )
        assert 1 <= pts <= 100
        if subqs:
            assert pts == sum(s["points"] for s in subqs), f"Mismatch in {key}"
        if rubric:
            assert pts == sum(r["points"] for r in rubric), f"Rubric mismatch in {key}"
        if raw.get("open_constraints"):
            assert evaluate_open_constraint(raw, str(raw["answer"]), float(pts))["correct"] is True
        if raw.get("figure_spec"):
            fig = build_question_figure(code, raw["stem"], figure_spec=raw["figure_spec"])
            assert fig is not None
            ET.fromstring(fig[0])

    assert len(distinct_nodes) >= 170
    for st in ("junior", "senior"):
        for sub in ("math", "physics", "chemistry", "biology"):
            for itype in INNOVATION_LABELS:
                assert buckets[(st, sub, itype)] >= 1, f"Empty innovation bucket: {(st, sub, itype)}"

    # Verify senior chemistry & biology multi-part capstones expanded to >= 24 each
    class _T:
        def __init__(self, code, tier, book, p_est, style, unit, fn):
            self.code, self.style, self.book = code, style, book

    reg = build_question_bank_templates(_T)
    sc_mp = sum(1 for c, ts in reg.items() if c.startswith("SC-") for t in ts if t.style == "essay_multi_part")
    sb_mp = sum(1 for c, ts in reg.items() if c.startswith("SB-") for t in ts if t.style == "essay_multi_part")
    assert sc_mp >= 24 and sb_mp >= 24
    for code, tier, book, p_est, style, unit, fn in SC_CAPS:
        it = fn(random.Random(7))
        assert len(it["sub_questions"]) == 3
        assert sum(s["points"] for s in it["sub_questions"]) == 12
        for s in it["sub_questions"]:
            assert sum(r["points"] for r in s["rubric"]) == s["points"]
        if it.get("figure_spec"):
            fig = build_question_figure(code, it["stem"], figure_spec=it["figure_spec"])
            assert fig is not None
            ET.fromstring(fig[0])


# ==================== #9 Audit log records exact single-question confirm scope ====================
def test_09_audit_log_single_question_confirm_not_marked_all(client, school, monkeypatch):
    owner, st, _, _ = school
    settings = get_settings()
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock")

    def fake_parse(**kwargs):
        qs = [
            ParsedQuestion(i, str(i), "calculation", f"第{i}题", None, "过程", 6, 3, False, "计算失误", "解析", 0.7, ["SP-01"], [])
            for i in (1, 2, 3)
        ]
        return ParsedExamResult(9, 18, "三题卷", "vlm:mock", qs, False)

    from app.api import routes as legacy_routes

    monkeypatch.setattr(legacy_routes, "parse_exam_images", fake_parse)
    up = client.post(
        API + "/submissions/upload",
        headers=owner,
        data={"student_id": st["id"], "subject": "physics", "title": "三题审计测试"},
        files=[("files", ("p.png", _png_bytes(), "image/png"))],
    )
    assert up.status_code == 200, up.text
    sub = up.json()
    q1 = sub["questions"][0]

    # Submit only q1 with confirm=True and omit confirm_question_ids
    rev = client.put(
        API + f"/submissions/{sub['id']}/review",
        headers=owner,
        json={
            "confirm": True,
            "questions": [
                {
                    "id": q1["id"],
                    "obtained_score": 4,
                    "max_score": q1["max_score"],
                    "is_correct": False,
                    "error_type": "计算失误",
                    "knowledge_node_ids": q1["knowledge_node_ids"],
                }
            ],
        },
    )
    assert rev.status_code == 200, rev.text
    assert rev.json()["status"] == "review_needed"
    logs = client.get(API + "/audit-logs?action=submission.review_confirm", headers=owner).json()
    assert len(logs) == 1
    detail = logs[0]["detail"]
    assert detail["status_before"] == "review_needed"
    assert detail["status_after"] == "review_needed"
    assert detail["submission_confirmed"] is False
    assert detail["confirmed_question_ids"] == [q1["id"]]
    assert detail["total_question_count"] == 3
    assert detail["verified_question_count"] == 1


# ==================== #10 NAT-safe legit login vs failure lockout ====================
def test_10_legit_shared_ip_logins_succeed_and_failures_lockout(client):
    auth_login_fail_limiter.reset()
    auth_login_ip_fail_limiter.reset()
    auth_login_ip_burst_limiter.reset()
    # 20 distinct legit accounts from same IP all succeed
    for i in range(20):
        auth_register_limiter.reset()
        acct = f"nat_teacher_{i}@demo.com"
        reg = client.post(
            API + "/auth/register",
            json={"phone_or_email": acct, "password": "secret123", "full_name": f"老师{i}", "portal": "teacher"},
        )
        assert reg.status_code == 200
        log = client.post(API + "/auth/login", json={"phone_or_email": acct, "password": "secret123"})
        assert log.status_code == 200, f"Legit login #{i + 1} unexpectedly blocked: {log.text}"

    # 8 consecutive wrong passwords on one account -> 9th blocked with 429
    for _ in range(8):
        assert client.post(API + "/auth/login", json={"phone_or_email": "nat_teacher_0@demo.com", "password": "bad"}).status_code == 401
    assert client.post(API + "/auth/login", json={"phone_or_email": "nat_teacher_0@demo.com", "password": "bad"}).status_code == 429
    # Other legit user on same IP is still NOT locked out by one user's typos
    assert client.post(API + "/auth/login", json={"phone_or_email": "nat_teacher_1@demo.com", "password": "secret123"}).status_code == 200


# ==================== #11 Single upload DB commit failure cleans up files ====================
def test_11_single_upload_db_failure_cleans_up_files(client, school, monkeypatch, tmp_path):
    owner, st, _, _ = school
    settings = get_settings()
    root = tmp_path / "db_fail_uploads"
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(root))
    monkeypatch.setattr(settings, "VISION_API_KEY", "mock")

    from app.api import routes as legacy_routes
    from sqlalchemy.orm import Session

    monkeypatch.setattr(
        legacy_routes,
        "parse_exam_images",
        lambda **kw: ParsedExamResult(
            3, 6, "db失败测试", "vlm:mock",
            [ParsedQuestion(1, "1", "calculation", "求力", None, "答", 6, 3, False, "计算失误", "析", 0.9, ["SP-01"], [])],
            False,
        ),
    )

    real_commit = Session.commit
    calls = {"n": 0}

    def boom_on_exam_commit(self):
        # First commit is inside reserve_vision; fail on the ExamSubmission commit
        calls["n"] += 1
        if calls["n"] >= 2:
            raise RuntimeError("simulated-db-commit-failure")
        return real_commit(self)

    monkeypatch.setattr(Session, "commit", boom_on_exam_commit)
    with pytest.raises(RuntimeError, match="simulated-db-commit-failure"):
        client.post(
            API + "/submissions/upload",
            headers=owner,
            data={"student_id": st["id"], "subject": "physics", "title": "DB失败清理测试"},
            files=[("files", ("scan.png", _png_bytes(), "image/png"))],
        )
    assert not any(p.is_file() for p in root.rglob("*"))
    with _db_session() as db:
        assert db.query(Exam).count() == 0 and db.query(ExamSubmission).count() == 0


# ==================== #12 Unique same-second backups + desktop upgrade auto-backup ====================
def test_12_same_second_backups_unique_and_desktop_upgrade_snapshot(tmp_path, monkeypatch):
    # (a) Frozen same-microsecond timestamp still creates two distinct intact backups
    src = tmp_path / "study_diag.db"
    out_dir = tmp_path / "backups"
    with sqlite3.connect(str(src)) as c:
        c.execute("CREATE TABLE kv (v INTEGER)")
        c.execute("INSERT INTO kv VALUES (1)")
        c.commit()

    class FrozenDT:
        @staticmethod
        def now():
            return datetime(2026, 12, 20, 12, 0, 0, 123456)

    monkeypatch.setattr(backup_db, "datetime", FrozenDT)
    b1 = backup_db.backup_sqlite(src, out_dir)
    with sqlite3.connect(str(src)) as c:
        c.execute("UPDATE kv SET v = 2")
        c.commit()
    b2 = backup_db.backup_sqlite(src, out_dir)
    assert b1 != b2 and b1.exists() and b2.exists()
    with sqlite3.connect(str(b1)) as c1, sqlite3.connect(str(b2)) as c2:
        assert c1.execute("SELECT v FROM kv").fetchone() == (1,)
        assert c2.execute("SELECT v FROM kv").fetchone() == (2,)

    # (b) Desktop backup_before_upgrade snapshots an old DB that already has teacher_paper_drafts
    #     but lacks audit_logs / WAL mode, then skips once upgraded.
    desktop_server_path = Path(__file__).resolve().parents[2] / "desktop" / "server.py"
    spec = importlib.util.spec_from_file_location("desktop_server_mod", desktop_server_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    home = tmp_path / "desktop_home"
    (home / "data").mkdir(parents=True)
    old_db = home / "data" / "study_diag.db"
    with sqlite3.connect(str(old_db)) as c:
        c.execute("PRAGMA journal_mode=DELETE")
        c.execute("CREATE TABLE teacher_paper_drafts (exam_id INTEGER PRIMARY KEY)")
        c.execute("INSERT INTO teacher_paper_drafts VALUES (7)")
        c.commit()

    snap_dir = mod.backup_before_upgrade(home)
    assert snap_dir is not None and (snap_dir / "study_diag.db").is_file()
    with sqlite3.connect(str(snap_dir / "study_diag.db")) as sc:
        assert sc.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert sc.execute("SELECT exam_id FROM teacher_paper_drafts").fetchall() == [(7,)]

    # Upgrade DB to current schema (WAL + expected tables + current migration columns) -> no redundant backup
    with sqlite3.connect(str(old_db)) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("ALTER TABLE teacher_paper_drafts ADD COLUMN revision INTEGER NOT NULL DEFAULT 1")
        c.execute("ALTER TABLE teacher_paper_drafts ADD COLUMN manifest_version TEXT")
        for tbl in ("audit_logs", "workspace_states", "workspace_checkpoints", "desktop_tasks", "agent_tokens", "agent_jobs", "tenant_knowledge_cards"):
            c.execute(f"CREATE TABLE IF NOT EXISTS {tbl} (id INTEGER PRIMARY KEY)")
        c.commit()
    # v1.1.11 -> v1.2 creates the snapshot dispatch table, so this still needs a backup.
    assert mod.backup_before_upgrade(home) is not None
    with sqlite3.connect(str(old_db)) as c:
        c.execute("CREATE TABLE draft_dispatches (exam_id INTEGER PRIMARY KEY)")
        c.commit()
    # v1.2.5 (schema v9) -> v2.0 transition (schema v10) adds checkpoint versioning columns & tables.
    assert mod.backup_before_upgrade(home) is not None
    with sqlite3.connect(str(old_db)) as c:
        c.execute("ALTER TABLE workspace_checkpoints ADD COLUMN checkpoint_version INTEGER NOT NULL DEFAULT 1")
        c.execute("ALTER TABLE workspace_checkpoints ADD COLUMN is_deleted INTEGER NOT NULL DEFAULT 0")
        c.execute("ALTER TABLE workspace_checkpoints ADD COLUMN version_enforced INTEGER NOT NULL DEFAULT 0")
        c.execute("ALTER TABLE workspace_checkpoints ADD COLUMN last_operation_id TEXT NOT NULL DEFAULT ''")
        c.execute("CREATE TABLE IF NOT EXISTS workspace_checkpoint_receipts (id INTEGER PRIMARY KEY)")
        c.execute("CREATE TABLE IF NOT EXISTS workspace_checkpoint_conflicts (id INTEGER PRIMARY KEY)")
        c.commit()
    assert mod.backup_before_upgrade(home) is None
