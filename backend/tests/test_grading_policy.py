"""Key validation, physics oblique/angled direction, chemistry ratio/inheritance, and cross-entry parity tests."""

from __future__ import annotations

import pytest

from app.services.grading import evaluate_score
from app.services.paper_scoring import validate_item_key_detail
from app.services.paper_snapshot import compute_manifest_version


@pytest.mark.parametrize(
    "item,expect_valid",
    [
        # Valid keys including numeric 0
        ({"kind": "number", "key": 0, "unit": "m/s", "stem": "求速度", "points": 5}, True),
        ({"kind": "number", "key": "80", "unit": "%", "stem": "求效率", "points": 5}, True),
        ({"kind": "choice", "question_kind": "single_choice", "choices": ["1", "2", "3", "4"], "key": "B", "points": 4}, True),
        ({"kind": "choice", "question_kind": "multi_choice", "choices": ["1", "2", "3", "4"], "key": "AC", "points": 6}, True),
        ({"kind": "manual", "stem": "证明题", "key": "", "rubric": [{"name": "步骤", "points": 6}], "points": 6}, True),
        # Invalid keys blocked
        ({"kind": "number", "key": "", "unit": "m/s", "stem": "缺键", "points": 5}, False),
        ({"kind": "number", "key": "5 kg", "unit": "m/s", "stem": "量纲不符", "points": 5}, False),
        ({"kind": "choice", "question_kind": "single_choice", "choices": ["1", "2", "3", "4"], "key": "AB", "points": 4}, False),
        ({"kind": "choice", "question_kind": "single_choice", "choices": ["1", "2", "3", "4"], "key": "E", "points": 4}, False),
        ({"kind": "choice", "question_kind": "multi_choice", "choices": ["1", "2", "3", "4"], "key": "AA", "points": 6}, False),
        ({"kind": "choice", "question_kind": "single_choice", "choices": ["1", "1", "3", "4"], "key": "A", "points": 4}, False),
        ({"kind": "choice", "question_kind": "single_choice", "choices": ["1", "", "3", "4"], "key": "A", "points": 4}, False),
        ({"kind": "text", "key": "正确|", "stem": "空白同义项", "points": 4}, False),
        ({"kind": "reaction", "key": "4H2O2=MnO2=4H2O+2O2", "stem": "写化学方程式", "points": 6}, False),
        (
            {
                "kind": "reaction",
                "key": "2H2O2=MnO2=2H2O+O2",
                "stem": "允许整体倍数，但要求最简整数比",
                "allow_coefficient_multiples": True,
                "require_simplest_ratio": True,
                "points": 6,
            },
            False,
        ),
    ],
)
def test_unified_key_validator(item, expect_valid):
    detail = validate_item_key_detail(item, require_choices_for_dispatch=True)
    if expect_valid:
        assert detail is None, (item, detail)
    else:
        assert detail is not None, f"Expected invalid key to be rejected: {item}"


def test_single_choice_never_upgrades_to_multichoice_at_grading():
    bad = {"kind": "choice", "question_kind": "single_choice", "choices": ["1", "2", "3", "4"], "key": "AB", "points": 4}
    res = evaluate_score(bad, "A", max_points=4, subject="physics")
    assert res["needs_review"] is True
    assert res["score"] == 0.0
    assert res.get("reason_code") == "invalid_key"


def test_manifest_version_reflects_scoring_rules():
    base = [{"slot_id": "s1", "kind": "reaction", "stem": "双氧水分解", "key": "2H2O2=MnO2=2H2O+O2", "points": 6}]
    mv1 = compute_manifest_version(base, title="T", stage="junior", subject="chemistry")
    alt = [{**base[0], "allow_coefficient_multiples": True}]
    mv2 = compute_manifest_version(alt, title="T", stage="junior", subject="chemistry")
    assert mv1 != mv2


@pytest.mark.parametrize(
    "ans,expect_score,expect_ok,expect_review",
    [
        ("5 m/s，向右", 6.0, True, False),
        ("5 m/s，方向向右", 6.0, True, False),
        ("5 m/s，方向向右上方", 0.0, False, False),
        ("5 m/s，方向向右偏上30°", 0.0, False, False),
        ("5 m/s，方向向上偏右30°", 0.0, False, False),
        ("5 m/s，方向不是向右而是向左", 0.0, False, False),
        ("5 m/s，方向与向右相反", 0.0, False, False),
        ("5 m/s", 0.0, False, False),
        ("5 m/s，向右或向左", 0.0, False, True),
        ("5 m/s，可能向右", 0.0, False, True),
    ],
)
def test_physics_direction_oblique_negation_and_ambiguity(ans, expect_score, expect_ok, expect_review):
    item = {
        "kind": "number",
        "stem": "求速度的大小和方向。",
        "key": "5",
        "unit": "m/s",
        "expected_direction": "向右",
        "require_direction": True,
        "points": 6,
    }
    res = evaluate_score(item, ans, max_points=6, subject="physics")
    assert res["score"] == expect_score, (ans, res)
    assert res["correct"] is expect_ok, (ans, res)
    assert bool(res.get("needs_review")) is expect_review, (ans, res)


@pytest.mark.parametrize(
    "stem,extra,ans,expect_score,expect_ok,expect_review",
    [
        # Single reaction: default deny, explicit deny, explicit allow
        ("写出过氧化氢制氧气的化学方程式。", {}, "4H2O2=MnO2=2O2+4H2O", 0.0, False, False),
        ("写出化学方程式（不允许整体倍数）。", {}, "4H2O2=MnO2=2O2+4H2O", 0.0, False, False),
        ("写出化学方程式（不要求最简整数比）。", {}, "4H2O2=MnO2=2O2+4H2O", 6.0, True, False),
        ("写出化学方程式（允许整体倍数）。", {"allow_coefficient_multiples": False}, "4H2O2=MnO2=2O2+4H2O", 0.0, False, True),
        ("写出化学方程式（允许整体倍数）。", {}, "4H2O2=FeCl3=2O2+4H2O", 0.0, False, False),
        ("写出化学方程式（允许整体倍数）。", {}, "4H2O2=MnO2=O2+4H2O", 0.0, False, False),
    ],
)
def test_chemistry_single_reaction_policies(stem, extra, ans, expect_score, expect_ok, expect_review):
    item = {
        "kind": "reaction",
        "stem": stem,
        "key": "2H2O2=MnO2=2H2O+O2",
        "points": 6,
        **extra,
    }
    res = evaluate_score(item, ans, max_points=6, subject="chemistry")
    assert res["score"] == expect_score, (stem, extra, ans, res)
    assert res["correct"] is expect_ok, (stem, extra, ans, res)
    assert bool(res.get("needs_review")) is expect_review, (stem, extra, ans, res)


def test_chemistry_multiblank_policy_inheritance_and_override():
    # Parent allows multiples, sub-blank unspecified -> 4 + 2 = 6/6
    item_parent_allow = {
        "kind": "multi_blank",
        "stem": "完成下列两空（反应式允许整体倍数）。",
        "points": 6,
        "sub_questions": [
            {"label": "(1)", "prompt": "写出化学方程式", "kind": "reaction", "answer": "2H2O2=MnO2=2H2O+O2", "points": 4},
            {"label": "(2)", "prompt": "生成氧气质量", "kind": "number", "answer": "32", "unit": "g", "points": 2},
        ],
    }
    r1 = evaluate_score(item_parent_allow, "4H2O2=MnO2=2O2+4H2O || 32 g", max_points=6, subject="chemistry")
    assert r1["score"] == 6.0 and r1["correct"] is True

    # Parent allows multiples, sub-blank explicitly requires simplest ratio -> 0 + 2 = 2/6
    item_sub_override = {
        "kind": "multi_blank",
        "stem": "完成下列两空（反应式允许整体倍数）。",
        "points": 6,
        "sub_questions": [
            {
                "label": "(1)",
                "prompt": "写出最简整数比化学方程式",
                "kind": "reaction",
                "answer": "2H2O2=MnO2=2H2O+O2",
                "require_simplest_ratio": True,
                "points": 4,
            },
            {"label": "(2)", "prompt": "生成氧气质量", "kind": "number", "answer": "32", "unit": "g", "points": 2},
        ],
    }
    r2 = evaluate_score(item_sub_override, "4H2O2=MnO2=2O2+4H2O || 32", max_points=6, subject="chemistry")
    assert r2["score"] == 2.0 and r2["correct"] is False
