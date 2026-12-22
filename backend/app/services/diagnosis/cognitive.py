"""
Bayesian Knowledge Tracing (BKT) + Time-Weighted 3PL Item Response Theory (IRT) Cognitive Diagnosis Engine.
Inspired by bigdata-ustc/EduCDM & pykt-team/pykt-toolkit (MIT License).
Distinguishes lucky guesses vs. careless slips on each knowledge node, accounts for exam-session boundaries
and memory forgetting decay, estimates latent subject ability theta (IRT-3PL MAP with recency weighting),
predicts expected exam score rate, and computes Bayesian-smoothed effective mastery to eliminate small-sample jitter.
"""

from __future__ import annotations

import math
from typing import Any


def bkt_mastery_probability(
    observations: list[tuple],
    difficulty: int = 3,
) -> tuple[float, float]:
    """
    Run sequential Bayesian Knowledge Tracing over chronological attempts on one knowledge node.
    Each observation is:
      - 3-tuple: (is_correct, score_ratio in [0,1], is_choice_question)
      - 4-tuple: (..., exam_group_id)
      - 5-tuple: (..., exam_group_id, days_ago)
    Learning transitions apply ONLY across distinct exam sessions (never between two questions in
    the same sitting), and long time gaps apply gentle forgetting decay toward the curriculum prior.
    Returns (posterior_mastery_pct, confidence_pct).
    """
    if not observations:
        return 0.0, 0.0

    # Prior knowledge calibrated by K12 curriculum difficulty (1..5)
    prior_l = max(0.15, min(0.55, 0.50 - 0.07 * difficulty))
    p_l = prior_l
    prev_group: Any = object()
    prev_days_ago: float | None = None
    eff_info = 0.0

    for idx, obs in enumerate(observations):
        is_correct = bool(obs[0])
        ratio = float(obs[1])
        is_choice = bool(obs[2])
        exam_group = obs[3] if len(obs) >= 4 else idx
        days_ago = float(obs[4]) if len(obs) >= 5 and obs[4] is not None else None

        # Cross-session transition + forgetting decay before observing the next exam's attempt
        if idx > 0 and exam_group != prev_group:
            if prev_days_ago is not None and days_ago is not None:
                gap_days = max(0.0, prev_days_ago - days_ago)
                if gap_days > 14.0:
                    retain = 0.5 ** ((gap_days - 14.0) / 75.0)
                    p_l = prior_l + (p_l - prior_l) * retain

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

        # Learning transition only happens after an exam session boundary (and stays small after misses)
        next_group = observations[idx + 1][3] if (idx + 1 < len(observations) and len(observations[idx + 1]) >= 4) else (idx + 1)
        is_session_end = idx + 1 == len(observations) or next_group != exam_group
        if is_session_end:
            p_t = 0.14 if effective_correct else 0.03
            p_l = p_post + (1.0 - p_post) * p_t
        else:
            p_l = p_post
        p_l = max(0.02, min(0.995, p_l))

        prev_group = exam_group
        if days_ago is not None:
            prev_days_ago = days_ago
        # Open-ended items carry higher diagnostic signal than 4-option guesses
        eff_info += 0.75 if is_choice else 1.05

    # Recency forgetting decay from the latest attempt to today
    if prev_days_ago is not None and prev_days_ago > 21.0:
        retain_now = 0.5 ** ((prev_days_ago - 21.0) / 75.0)
        p_l = prior_l + (p_l - prior_l) * retain_now
        p_l = max(0.02, min(0.995, p_l))

    # Confidence increases with effective diagnostic evidence (asymptotes toward 96%)
    conf = round(100.0 * (1.0 - math.exp(-0.55 * eff_info)), 1)
    return round(p_l * 100.0, 1), conf


def bayesian_effective_mastery(
    raw_mastery: float,
    attempt_count: int,
    bkt_mastery: float | None = None,
    *,
    difficulty: int = 3,
    choice_only: bool = False,
) -> float:
    """
    Bayesian-smoothed effective mastery score in [0, 100].
    Shrinks tiny-sample extremes (e.g. 1/1 lucky choice -> 100% or 0/1 slip -> 0%) toward a
    difficulty-calibrated Beta prior and blends with BKT posterior so rankings & targeted practice
    prioritize genuinely verified weak points over single-item noise.
    """
    n = max(0, int(attempt_count))
    if n == 0:
        return 0.0
    prior_m = max(52.0, min(74.0, 68.0 - 4.0 * (difficulty - 3)))
    prior_strength = 2.0 if choice_only else 1.5
    smoothed = (prior_m * prior_strength + float(raw_mastery) * n) / (prior_strength + n)
    if bkt_mastery is not None:
        # Weight BKT more strongly for small samples where guess/slip separation matters most
        bkt_w = 0.45 if n <= 2 else 0.30
        blended = (1.0 - bkt_w) * smoothed + bkt_w * float(bkt_mastery)
    else:
        blended = smoothed
    return round(max(0.0, min(100.0, blended)), 1)


def estimate_irt_2pl_theta(
    responses: list[tuple],
) -> dict[str, Any]:
    """
    Estimate latent subject ability theta in [-3.0, +3.0] via time-weighted 3PL IRT MAP
    (Newton-Raphson with standard normal prior N(0, 1)).
    Each response is:
      - 3-tuple: (score_ratio in [0,1], difficulty 1..5, is_choice)
      - 4-tuple: (score_ratio in [0,1], difficulty 1..5, is_choice, days_ago)
    Multiple-choice items include pseudo-guessing parameter c = 0.22; older exams decay smoothly
    with a 60-day half-life (floor 0.25) so recent progress lifts ability estimates promptly.
    """
    if not responses:
        return {
            "irt_theta": 0.0,
            "irt_model": "IRT-3PL",
            "ability_score": 50.0,
            "predicted_score_rate": 50.0,
            "ability_level": "待评估",
        }

    # Map K12 node difficulty 1..5 -> IRT difficulty b in [-1.6, +1.6]
    items: list[tuple[float, float, float, float, float]] = []
    for resp in responses:
        r = max(0.0, min(1.0, float(resp[0])))
        diff = float(resp[1])
        is_choice = bool(resp[2])
        days_ago = max(0.0, float(resp[3])) if len(resp) >= 4 and resp[3] is not None else 0.0
        b = (diff - 3.0) * 0.8
        a = 0.95 if is_choice else 1.15
        c = 0.22 if is_choice else 0.0
        w = max(0.25, 0.5 ** (days_ago / 60.0)) if days_ago > 0 else 1.0
        items.append((r, b, a, c, w))

    theta = 0.0
    for _ in range(15):
        grad = -theta  # derivative of log N(0, 1) prior
        info = 1.0     # Fisher information (always positive -> stable ascent!)
        for r, b, a, c, w in items:
            z = max(-12.0, min(12.0, a * (theta - b)))
            sig = 1.0 / (1.0 + math.exp(-z))
            p = max(1e-6, min(1.0 - 1e-6, c + (1.0 - c) * sig))
            dp = a * (1.0 - c) * sig * (1.0 - sig)
            grad += w * ((r - p) / (p * (1.0 - p))) * dp
            info += w * (dp * dp) / (p * (1.0 - p))
        if info < 1e-9:
            break
        step = max(-0.75, min(0.75, grad / info))
        theta = max(-3.0, min(3.0, theta + step))
        if abs(step) < 1e-4:
            break

    # Predicted score rate on a standard balanced Zhongkao/Gaokao paper (mixed choice + non-choice)
    benchmark = ((-1.2, 0.22), (-0.4, 0.22), (0.0, 0.0), (0.6, 0.0), (1.2, 0.0))
    pred = sum(c + (1.0 - c) / (1.0 + math.exp(-1.1 * (theta - b))) for b, c in benchmark) / len(benchmark)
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
        "irt_model": "IRT-3PL",
        "ability_score": ability_score,
        "predicted_score_rate": round(pred * 100.0, 1),
        "ability_level": level,
    }


estimate_irt_3pl_theta = estimate_irt_2pl_theta


def estimate_potential_gain(weak_points: list[Any], total_scale: float = 100.0) -> float:
    """
    Estimate realistic exam score gain (out of 100) if student masters top 3 weak points
    up to 85% proficiency, weighted by curriculum difficulty and attempt frequency.
    """
    if not weak_points:
        return 0.0
    top3 = sorted(
        weak_points,
        key=lambda w: (
            getattr(w, "effective_mastery", None) if getattr(w, "effective_mastery", None) is not None else w.mastery_score
        ),
    )[:3]
    gain = 0.0
    for w in top3:
        eff = getattr(w, "effective_mastery", None)
        base = float(eff if eff is not None else w.mastery_score)
        gap = max(0.0, 85.0 - base) / 100.0
        weight = (0.06 + 0.015 * getattr(w, "difficulty", 3)) * total_scale
        gain += gap * weight
    return round(min(28.0, gain), 1)
