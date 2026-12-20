"""
Bayesian Knowledge Tracing (BKT) + 2PL Item Response Theory (IRT) Cognitive Diagnosis Engine.
Inspired by bigdata-ustc/EduCDM & pykt-team/pykt-toolkit (MIT License).
Distinguishes lucky guesses vs. careless slips on each knowledge node, estimates latent subject
ability theta (IRT-2PL MAP), predicts expected exam score rate, and quantifies score gain potential.
"""

from __future__ import annotations

import math
from typing import Any


def bkt_mastery_probability(
    observations: list[tuple[bool, float, bool]],
    difficulty: int = 3,
) -> tuple[float, float]:
    """
    Run sequential Bayesian Knowledge Tracing over chronological attempts on one knowledge node.
    Each observation is (is_correct, score_ratio in [0,1], is_choice_question).
    Returns (posterior_mastery_pct, confidence_pct).
    """
    if not observations:
        return 0.0, 0.0

    # Prior knowledge & learning transition calibrated by K12 curriculum difficulty (1..5)
    p_l = max(0.15, min(0.55, 0.50 - 0.07 * difficulty))
    p_t = 0.14  # probability of learning transition between consecutive exams

    for is_correct, ratio, is_choice in observations:
        # Choice questions have ~0.25 random guess rate; open-ended/calculation has ~0.04
        p_g = 0.25 if is_choice else 0.04
        p_s = 0.12 if difficulty >= 4 else 0.08
        effective_correct = is_correct or ratio >= 0.80
        if effective_correct:
            num = p_l * (1.0 - p_s)
            den = num + (1.0 - p_l) * p_g
        else:
            num = p_l * p_s
            den = num + (1.0 - p_l) * (1.0 - p_g)
        p_post = num / den if den > 1e-9 else p_l
        # Partial credit nudges posterior proportionally
        if not effective_correct and 0.25 < ratio < 0.80:
            p_post = 0.65 * p_post + 0.35 * ratio
        p_l = p_post + (1.0 - p_post) * p_t
        p_l = max(0.02, min(0.995, p_l))

    # Confidence increases with independent observations (asymptotes toward 96%)
    conf = round(100.0 * (1.0 - math.exp(-0.55 * len(observations))), 1)
    return round(p_l * 100.0, 1), conf


def estimate_irt_2pl_theta(
    responses: list[tuple[float, int, bool]],
) -> dict[str, Any]:
    """
    Estimate latent subject ability theta in [-3.0, +3.0] via 2PL IRT MAP (Newton-Raphson
    with standard normal prior N(0, 1)).
    Each response is (score_ratio in [0,1], difficulty 1..5, is_choice).
    """
    if not responses:
        return {
            "irt_theta": 0.0,
            "ability_score": 50.0,
            "predicted_score_rate": 50.0,
            "ability_level": "待评估",
        }

    # Map K12 node difficulty 1..5 -> IRT difficulty b in [-1.6, +1.6]
    items = [
        (
            max(0.0, min(1.0, r)),
            (diff - 3.0) * 0.8,
            1.15 if not is_choice else 0.95,  # discrimination a_j
        )
        for r, diff, is_choice in responses
    ]

    theta = 0.0
    for _ in range(12):
        grad = -theta  # derivative of log N(0, 1) prior
        hess = -1.0
        for r, b, a in items:
            z = max(-12.0, min(12.0, a * (theta - b)))
            p = 1.0 / (1.0 + math.exp(-z))
            grad += a * (r - p)
            hess -= (a * a) * p * (1.0 - p)
        if abs(hess) < 1e-9:
            break
        step = max(-0.8, min(0.8, grad / (-hess)))
        theta = max(-3.0, min(3.0, theta + step))
        if abs(step) < 1e-4:
            break

    # Predicted score rate on a standard balanced Zhongkao/Gaokao paper (b in {-1.2, -0.4, 0.0, 0.6, 1.2})
    benchmark_b = (-1.2, -0.4, 0.0, 0.6, 1.2)
    pred = sum(1.0 / (1.0 + math.exp(-1.1 * (theta - b))) for b in benchmark_b) / len(benchmark_b)
    ability_score = round(50.0 + 16.0 * theta, 1)
    ability_score = max(5.0, min(99.0, ability_score))

    level = (
        "拔尖培优"
        if theta >= 1.2
        else "良好稳健"
        if theta >= 0.35
        else "中等待突破"
        if theta >= -0.45
        else "基础需夯实"
    )
    return {
        "irt_theta": round(theta, 2),
        "ability_score": ability_score,
        "predicted_score_rate": round(pred * 100.0, 1),
        "ability_level": level,
    }


def estimate_potential_gain(weak_points: list[Any], total_scale: float = 100.0) -> float:
    """
    Estimate realistic exam score gain (out of 100) if student masters top 3 weak points
    up to 85% proficiency, weighted by curriculum difficulty and attempt frequency.
    """
    if not weak_points:
        return 0.0
    top3 = sorted(weak_points, key=lambda w: w.mastery_score)[:3]
    gain = 0.0
    for w in top3:
        gap = max(0.0, 85.0 - float(w.mastery_score)) / 100.0
        weight = (0.06 + 0.015 * getattr(w, "difficulty", 3)) * total_scale
        gain += gap * weight
    return round(min(28.0, gain), 1)
