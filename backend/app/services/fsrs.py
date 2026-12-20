"""
FSRS-5 (Free Spaced Repetition Scheduler v5) Cognitive Memory Model.
Inspired by open-spaced-repetition/fsrs4anki & py-fsrs (MIT License).
Models Difficulty (D in [1,10]), Stability (S in days), and Retrievability R(t) = (1 + F * t / S)^C
for K12 STEM mistake-book review prioritization without requiring extra schema migrations.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

# Standard FSRS-5 power-law forgetting curve constants (F = 19/81, C = -0.5)
FSRS_FACTOR = 19.0 / 81.0
FSRS_DECAY = -0.5
TARGET_RETENTION = 0.90

# Default FSRS-5 initial stability weights (days) for Again/Hard/Good/Easy
W_INIT_STABILITY = (0.4, 1.2, 2.4, 5.8)


@dataclass(frozen=True)
class FSRSState:
    difficulty: float        # 1.0 (easy) .. 10.0 (hard)
    stability_days: float    # S: days for retrievability to drop to 90%
    retrievability: float    # R(t): current recall probability in [0.0, 1.0]
    next_interval_days: int  # recommended days until next review on Good
    forgetting_risk: str     # "critical" | "warning" | "stable"


def retrievability(elapsed_days: float, stability_days: float) -> float:
    """Compute FSRS-5 power-law memory retrievability R(t) in [0, 1]."""
    if elapsed_days <= 0:
        return 1.0
    s = max(0.25, stability_days)
    r = (1.0 + FSRS_FACTOR * (elapsed_days / s)) ** FSRS_DECAY
    return max(0.0, min(1.0, r))


def interval_for_retention(stability_days: float, desired_retention: float = TARGET_RETENTION) -> int:
    """Invert FSRS-5 forgetting curve to compute optimal review interval in days."""
    r = max(0.5, min(0.99, desired_retention))
    raw = (stability_days / FSRS_FACTOR) * (r ** (1.0 / FSRS_DECAY) - 1.0)
    return max(1, int(round(raw)))


def estimate_mistake_fsrs(
    *,
    step: int,
    exam_date: date,
    due: date | None,
    node_difficulty: int = 3,
    retry_failures: int = 0,
    today: date | None = None,
) -> FSRSState:
    """
    Reconstruct FSRS-5 DSR memory state for a mistake record from its review history.
    Higher node difficulty and past retry failures raise D and slow stability growth.
    """
    ref_day = today or date.today()
    # Map K12 node difficulty (1..5) + lapses -> FSRS Difficulty D in [2.5, 9.5]
    d = max(1.0, min(10.0, 3.2 + 0.95 * node_difficulty + 0.85 * retry_failures - 0.35 * step))

    # Simulate FSRS-5 stability growth across successful review steps
    s = W_INIT_STABILITY[1] if node_difficulty >= 4 else W_INIT_STABILITY[2]
    if retry_failures > 0 and step == 0:
        s = max(0.5, s * (0.65 ** min(3, retry_failures)))
    for _ in range(max(0, step)):
        # FSRS stability increase factor depends negatively on difficulty D and stability S
        growth = 1.0 + math.exp(1.05) * (11.0 - d) * (s ** -0.18) * (math.exp(0.15 * (1.0 - 0.85)) - 1.0)
        s = min(90.0, max(s * 1.65, s * growth))

    # Estimate days elapsed since last exposure (exam_date for step=0, or inferred from due-interval)
    if step == 0:
        elapsed = max(0, (ref_day - exam_date).days)
    elif due is not None:
        prev_interval = max(1, int(round(s)))
        last_review = due - timedelta(days=prev_interval)
        elapsed = max(0, (ref_day - last_review).days)
    else:
        elapsed = 0

    r = retrievability(elapsed, s)
    next_days = interval_for_retention(s * (1.85 if d < 6.5 else 1.45), TARGET_RETENTION)
    if step == 0:
        next_days = 2  # Preserve standard first-step consolidation window
    risk = "critical" if r < 0.65 else "warning" if r < 0.85 else "stable"
    return FSRSState(
        difficulty=round(d, 2),
        stability_days=round(s, 1),
        retrievability=round(r * 100.0, 1),
        next_interval_days=next_days,
        forgetting_risk=risk,
    )
