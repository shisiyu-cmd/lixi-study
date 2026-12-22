"""
FSRS-5 (Free Spaced Repetition Scheduler v5) Stateful Cognitive Memory Model.
Inspired by open-spaced-repetition/fsrs4anki & py-fsrs (MIT License).
Models Difficulty (D in [1,10]), Stability (S in days), and Retrievability R(t) = (1 + F * t / S)^C
for K12 STEM mistake-book review prioritization with true persisted DSR updates across
Again / Hard / Good / Easy feedback ratings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

# Standard FSRS-5 power-law forgetting curve constants (F = 19/81, C = -0.5)
FSRS_FACTOR = 19.0 / 81.0
FSRS_DECAY = -0.5
TARGET_RETENTION = 0.90

# Default FSRS-5 initial stability weights (days) for Again/Hard/Good/Easy
W_INIT_STABILITY = (0.4, 1.2, 2.4, 5.8)

Rating = Literal["again", "hard", "good", "easy"]


@dataclass(frozen=True)
class FSRSState:
    difficulty: float        # 1.0 (easy) .. 10.0 (hard)
    stability_days: float    # S: days for retrievability to drop to 90%
    retrievability: float    # R(t): current recall probability in [0.0, 100.0]
    next_interval_days: int  # recommended days until next review on Good
    forgetting_risk: str     # "critical" | "warning" | "stable"


@dataclass(frozen=True)
class FSRSUpdate:
    difficulty: float
    stability_days: float
    next_due: date
    interval_days: int
    next_step: int
    next_lapses: int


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
    return max(1, min(180, int(round(raw))))


def _stability_after_recall(d: float, s: float, r: float, rating: Rating) -> float:
    """FSRS-5 recall stability growth factor, modulated by current retrievability and rating."""
    hard_pen = 0.65 if rating == "hard" else 1.0
    easy_bonus = 1.45 if rating == "easy" else 1.0
    # Lower retrievability at successful recall yields larger memory consolidation gain (spacing effect)
    gain = (
        math.exp(1.05)
        * (11.0 - d)
        * (max(0.4, s) ** -0.18)
        * (math.exp(0.22 * (1.0 - min(0.99, r))) - 1.0 + 0.14)
        * hard_pen
        * easy_bonus
    )
    min_mult = 1.15 if rating == "hard" else 1.55 if rating == "good" else 2.15
    return min(180.0, max(s * min_mult, s * (1.0 + gain)))


def estimate_mistake_fsrs(
    *,
    step: int,
    exam_date: date,
    due: date | None,
    node_difficulty: int = 3,
    retry_failures: int = 0,
    today: date | None = None,
    stored_stability: float | None = None,
    stored_difficulty: float | None = None,
    last_reviewed: date | None = None,
    lapses: int = 0,
) -> FSRSState:
    """
    Compute FSRS-5 DSR memory state for a mistake record.
    Uses real persisted (stability, difficulty, last_reviewed, lapses) whenever recorded,
    falling back gracefully to history reconstruction for legacy rows.
    """
    ref_day = today or date.today()
    total_lapses = max(0, int(lapses or 0)) + max(0, int(retry_failures or 0))

    if stored_difficulty is not None and stored_stability is not None and stored_stability > 0:
        d = max(1.0, min(10.0, float(stored_difficulty)))
        s = max(0.4, min(180.0, float(stored_stability)))
    else:
        d = max(1.0, min(10.0, 3.2 + 0.95 * node_difficulty + 0.85 * total_lapses - 0.35 * step))
        s = W_INIT_STABILITY[1] if node_difficulty >= 4 else W_INIT_STABILITY[2]
        if total_lapses > 0 and step == 0:
            s = max(0.5, s * (0.65 ** min(3, total_lapses)))
        for _ in range(max(0, step)):
            growth = 1.0 + math.exp(1.05) * (11.0 - d) * (s ** -0.18) * (math.exp(0.15 * (1.0 - 0.85)) - 1.0)
            s = min(90.0, max(s * 1.65, s * growth))

    if last_reviewed is not None:
        elapsed = max(0, (ref_day - last_reviewed).days)
    elif step == 0:
        elapsed = max(0, (ref_day - exam_date).days)
    elif due is not None:
        prev_interval = max(1, int(round(s)))
        inferred_last = due - timedelta(days=prev_interval)
        elapsed = max(0, (ref_day - inferred_last).days)
    else:
        elapsed = 0

    r = retrievability(elapsed, s)
    next_s_good = _stability_after_recall(d, s, r, "good")
    next_days = 2 if (step == 0 and last_reviewed is None) else interval_for_retention(next_s_good, TARGET_RETENTION)
    risk = "critical" if r < 0.65 else "warning" if r < 0.85 else "stable"
    return FSRSState(
        difficulty=round(d, 2),
        stability_days=round(s, 1),
        retrievability=round(r * 100.0, 1),
        next_interval_days=next_days,
        forgetting_risk=risk,
    )


def schedule_mistake_review(
    state: FSRSState,
    rating: Rating = "good",
    *,
    step: int = 0,
    lapses: int = 0,
    today: date | None = None,
) -> FSRSUpdate:
    """Apply an FSRS-5 review transition for Again / Hard / Good / Easy and return next persisted state."""
    ref_day = today or date.today()
    d = state.difficulty
    s = state.stability_days
    r = max(0.05, min(1.0, state.retrievability / 100.0))

    if rating == "again":
        new_d = min(10.0, d + 0.9)
        new_s = max(0.5, min(s * 0.45, W_INIT_STABILITY[1]))
        interval = 1
        next_step = 0
        next_lapses = lapses + 1
    elif rating == "hard":
        new_d = min(10.0, d + 0.35)
        new_s = _stability_after_recall(new_d, s, r, "hard")
        interval = max(1, min(interval_for_retention(new_s, TARGET_RETENTION), max(2, int(round(s * 1.2)))))
        next_step = step + 1
        next_lapses = lapses
    elif rating == "easy":
        new_d = max(1.0, d - 0.6)
        new_s = _stability_after_recall(new_d, s, r, "easy")
        interval = max(3, interval_for_retention(new_s, TARGET_RETENTION))
        next_step = step + 1
        next_lapses = lapses
    else:  # "good"
        # Mild mean-reversion toward neutral difficulty 5.0
        new_d = max(1.0, min(10.0, d - 0.15 + 0.05 * (5.0 - d)))
        new_s = _stability_after_recall(new_d, s, r, "good")
        interval = 2 if step == 0 else max(2, interval_for_retention(new_s, TARGET_RETENTION))
        next_step = step + 1
        next_lapses = lapses

    return FSRSUpdate(
        difficulty=round(new_d, 2),
        stability_days=round(new_s, 1),
        next_due=ref_day + timedelta(days=interval),
        interval_days=interval,
        next_step=next_step,
        next_lapses=next_lapses,
    )
