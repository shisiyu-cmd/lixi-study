"""Phase-2 modular question bank: all 252 PEP knowledge nodes × (medium + hard) templates.

Modules:
  math_junior / math_senior
  physics_junior / physics_senior
  chemistry_junior / chemistry_senior
  biology_junior / biology_senior

Each module exposes ``TEMPLATES`` = list of (code, tier, book, p_estimate, style, unit, generator).
Styles: single_choice | number | calculation | multi_choice | experiment | essay_multi_part
"""

from __future__ import annotations

import importlib
from typing import Any

_MODULE_NAMES = [
    "math_junior",
    "math_senior",
    "physics_junior",
    "physics_senior",
    "chemistry_junior",
    "chemistry_senior",
    "biology_junior",
    "biology_senior",
    "capstones",
    "senior_science_caps",
    "science_caps",
    "pilot24_extensions",
    "junior_math_essays",
    "depth_extensions",
    "gaokao_hard",
]


def build_question_bank_templates(tier_template_cls: Any) -> dict[str, list]:
    """Instantiate TierTemplate objects for every registered bank entry."""
    registry: dict[str, list] = {}
    for name in _MODULE_NAMES:
        try:
            mod = importlib.import_module(f"{__name__}.{name}")
        except ModuleNotFoundError:
            continue
        for code, tier, book, p_est, style, unit, fn in getattr(mod, "TEMPLATES", []):
            registry.setdefault(code, []).append(
                tier_template_cls(code, tier, int(book), int(p_est), style, unit or "", fn)
            )
    from .challenge import families
    from .concept_checks import APPLIED, CHECKS

    for code, tier, style, generator in families():
        book = registry[code][0].book
        registry[code].append(tier_template_cls(code, tier, book, 46 if tier == "hard" else 64, style, "", generator))

    if set(CHECKS) != set(registry):
        raise ValueError(f"知识点与辨析题不匹配 {sorted(set(CHECKS) ^ set(registry))}")
    for code, check in (*CHECKS.items(), *APPLIED.items()):
        book = registry[code][0].book
        registry[code].append(tier_template_cls(code, "medium", book, 65, "single_choice", "", check.generate))
    return registry


def starter_templates(tier_template_cls: Any) -> list:
    """Convenience for tests: list every template in the Phase-2 bank."""
    out = []
    for tmpls in build_question_bank_templates(tier_template_cls).values():
        out.extend(tmpls)
    return out