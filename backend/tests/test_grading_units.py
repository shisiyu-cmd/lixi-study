"""Comprehensive unit, classifier, compound-unit, scientific notation, and full built-in bank sweep tests."""

from __future__ import annotations

import random
import types

import pytest

from app.services.grading import evaluate_score
from app.services.paper_scoring import validate_item_key_detail
from app.services.tiered_bank import TIERED_TEMPLATES
from app.services.variants import BANK, generate, question_bank_templates


def _subject_of(code: str) -> str:
    if code.startswith(("JP", "SP")):
        return "physics"
    if code.startswith(("JC", "SC")):
        return "chemistry"
    if code.startswith(("JB", "SB")):
        return "biology"
    return "math"


@pytest.mark.parametrize(
    "item,ans,subject,expect_ok,expect_review",
    [
        # Percentage & fullwidth percent
        ({"kind": "number", "key": "80", "unit": "%", "points": 6}, "80%", "physics", True, False),
        ({"kind": "number", "key": "80", "unit": "%", "points": 6}, "80％", "physics", True, False),
        ({"kind": "number", "key": "80", "unit": "%", "points": 6}, "80", "physics", True, False),
        ({"kind": "number", "key": "80", "unit": "%", "points": 6}, "0.8", "physics", False, False),
        ({"kind": "number", "key": "80", "unit": "%", "points": 6}, "80%%", "physics", False, False),
        ({"kind": "number", "key": "80", "unit": "%", "points": 6}, "80 N", "physics", False, False),
        # Chinese countable classifiers (exact match only)
        ({"kind": "number", "key": "400", "unit": "倍", "points": 6}, "400倍", "biology", True, False),
        ({"kind": "number", "key": "400", "unit": "倍", "points": 6}, "400 倍", "biology", True, False),
        ({"kind": "number", "key": "400", "unit": "倍", "points": 6}, "400", "biology", True, False),
        ({"kind": "number", "key": "400", "unit": "倍", "points": 6}, "400个", "biology", False, False),
        ({"kind": "number", "key": "400", "unit": "倍", "points": 6}, "40倍", "biology", False, False),
        ({"kind": "number", "key": "23", "unit": "条", "points": 6}, "23条", "biology", True, False),
        ({"kind": "number", "key": "23", "unit": "条", "points": 6}, "23只", "biology", False, False),
        # Parenthesized compound units
        ({"kind": "number", "key": "0.2", "unit": "mol/(L·s)", "points": 6}, "0.2 mol/(L·s)", "chemistry", True, False),
        ({"kind": "number", "key": "0.2", "unit": "mol/(L·s)", "points": 6}, "0.2 mol·L^-1·s^-1", "chemistry", True, False),
        ({"kind": "number", "key": "0.2", "unit": "mol/(L·s)", "points": 6}, "0.2 mol/L", "chemistry", False, False),
        ({"kind": "number", "key": "4200", "unit": "J/(kg·℃)", "points": 6}, "4200 J/(kg·℃)", "physics", True, False),
        ({"kind": "number", "key": "4200", "unit": "J/(kg·℃)", "points": 6}, "4.2 kJ/(kg·K)", "physics", True, False),
        # Scale-prefixed scientific units
        ({"kind": "number", "key": "2.5", "unit": "10^-4 T", "points": 6}, "2.5", "physics", True, False),
        ({"kind": "number", "key": "2.5", "unit": "10^-4 T", "points": 6}, "2.5×10^-4 T", "physics", True, False),
        ({"kind": "number", "key": "2.5", "unit": "10^-4 T", "points": 6}, "2.5e-4 T", "physics", True, False),
        ({"kind": "number", "key": "2.5", "unit": "10^-4 T", "points": 6}, "0.25 mT", "physics", True, False),
        ({"kind": "number", "key": "2.5", "unit": "10^-4 T", "points": 6}, "2.510^-4 T", "physics", False, False),
        ({"kind": "number", "key": "2", "unit": "10^8 m/s", "points": 6}, "2×10^8 m/s", "physics", True, False),
        ({"kind": "number", "key": "2", "unit": "10^8 m/s", "points": 6}, "2e8 m/s", "physics", True, False),
        ({"kind": "number", "key": "2", "unit": "10^8 m/s", "points": 6}, "2 10^8 m/s", "physics", False, False),
        # Affine temperature & zero key preservation
        ({"kind": "number", "key": 0, "unit": "℃", "points": 6}, "0", "physics", True, False),
        ({"kind": "number", "key": 0, "unit": "℃", "points": 6}, "0℃", "physics", True, False),
        ({"kind": "number", "key": 0, "unit": "℃", "points": 6}, "273.15 K", "physics", True, False),
        ({"kind": "number", "key": 0, "unit": "℃", "points": 6}, "10℃", "physics", False, False),
        # Fullwidth digits & decimal
        ({"kind": "number", "key": "2.5", "unit": "m/s", "points": 6}, "２．５ m/s", "physics", True, False),
    ],
)
def test_numeric_unit_grading_matrix(item, ans, subject, expect_ok, expect_review):
    res = evaluate_score(dict(item), ans, max_points=6, subject=subject)
    assert res["correct"] is expect_ok, (item, ans, res)
    assert bool(res.get("needs_review")) is expect_review, (item, ans, res)


def test_builtin_bank_seed29_complete_unit_sweep():
    """Every numeric field with a unit across BANK, TIERED_TEMPLATES, and question_bank_templates passes bare/unit/space and rejects wrong dimension."""
    random.seed(29)
    rng = random.Random(29)
    tested = 0
    seen_units: set[str] = set()
    failures: list[tuple] = []

    def check_field(src: str, code: str, stem: str, key, unit: str, kind: str = "number"):
        nonlocal tested
        if not unit or key is None or str(key).strip() == "":
            return
        if kind not in ("number", "fill", "calculation", "blank", "short_answer", "numeric"):
            return
        skey = str(key).strip()
        u = str(unit).strip()
        item = {
            "kind": "number",
            "answer_type": "number",
            "stem": stem,
            "key": skey,
            "unit": u,
            "points": 6,
            "node": code,
        }
        detail = validate_item_key_detail(item, require_choices_for_dispatch=False)
        if detail is not None:
            failures.append((src, code, "validate", skey, u, detail))
            return
        tested += 1
        seen_units.add(u)
        wrong_u = "kg" if ("kg" not in u and "g" not in u) else ("s" if "s" not in u else "K")
        if u == wrong_u:
            wrong_u = "K"
        # For scale-prefixed units like "10^-4 T", valid scientific syntax uses "×" or "*" (missing operator must fail!)
        if u.startswith("10^"):
            cases = [
                ("bare", skey, True),
                ("sci_times", f"{skey}×{u}", True),
                ("sci_star", f"{skey}*{u}", True),
                ("missing_op_rejected", f"{skey}{u}", False),
                ("wrong_dim", f"{skey} {wrong_u}", False),
            ]
        else:
            cases = [
                ("bare", skey, True),
                ("with_unit", f"{skey}{u}", True),
                ("with_space", f"{skey} {u}", True),
                ("wrong_dim", f"{skey} {wrong_u}", False),
            ]
        subj = _subject_of(code)
        for label, ans, expect_ok in cases:
            res = evaluate_score(item, ans, max_points=6, subject=subj)
            if expect_ok and (not res["correct"] or res.get("needs_review")):
                failures.append((src, code, label, skey, u, ans, res))
            if not expect_ok and res["correct"]:
                failures.append((src, code, label, skey, u, ans, res))

    for code in sorted(BANK.keys()):
        node = types.SimpleNamespace(
            id=1, code=code, name=code, module="", chapter="",
            stage="junior" if code.startswith("J") else "senior",
            subject=_subject_of(code), difficulty=3,
        )
        for it in generate([node], 85, False):
            if it.get("unit") and not it.get("sub_questions") and not it.get("choices"):
                check_field("BANK", code, it.get("stem", ""), it.get("key"), it.get("unit"))
            for si, sp in enumerate(it.get("sub_questions") or []):
                if sp.get("unit"):
                    check_field(
                        f"BANK.sub[{si}]", code, sp.get("prompt", ""),
                        sp.get("key", sp.get("answer")), sp.get("unit"), sp.get("answer_type", "number"),
                    )

    for src_name, mapping in (("TIERED", TIERED_TEMPLATES), ("QB", question_bank_templates())):
        for code, tlist in sorted(mapping.items()):
            for idx, tmpl in enumerate(tlist):
                q = tmpl.generator(rng)
                u = q.get("unit") or tmpl.unit
                if u and not q.get("sub_questions"):
                    check_field(f"{src_name}[{idx}]", code, q.get("stem", ""), q.get("answer"), u, tmpl.question_style)
                for si, sp in enumerate(q.get("sub_questions") or []):
                    if sp.get("unit"):
                        check_field(
                            f"{src_name}[{idx}].sub[{si}]", code, sp.get("prompt", ""),
                            sp.get("key", sp.get("answer")), sp.get("unit"), sp.get("answer_type", "number"),
                        )

    assert tested >= 230
    assert len(seen_units) >= 40
    assert failures == [], f"{len(failures)} unit sweep failures: {failures[:10]}"
