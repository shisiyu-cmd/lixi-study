"""Shared helpers for the Phase-2 structured question bank (252 nodes × medium/hard).

Every template generator returns a plain dict consumed by ``variants.generate``:
  - numeric/calculation: stem, answer, solution, distractors, rubric, unit
  - multi_choice: question_kind="multi_choice", choices(4), key(2-3 letters sorted)
  - multi_blank / experiment: question_kind + sub_questions (逐空判分)
  - essay_multi_part: question_kind + sub_questions (each with points/answer/rubric)
Optional metadata: competency_tags, figure_spec (strict whitelist param binding).
"""

from __future__ import annotations

from typing import Any, Iterable

DEFAULT_RUBRIC = [
    ("写出关键关系式或正确判断依据", 2),
    ("代入条件规范推导与运算", 2),
    ("得出正确结论并规范作答", 1),
]


def norm_rubric(rubric: Iterable[Any] | None) -> list[dict]:
    """Normalize rubric entries (tuple or dict) into [{name, points}]."""
    items: list[dict] = []
    for step in rubric or []:
        if isinstance(step, dict):
            items.append({"name": str(step["name"]), "points": max(1, int(step.get("points", 1)))})
        else:
            name, pts = step
            items.append({"name": str(name), "points": max(1, int(pts))})
    return items


def split_points(total: int, weights: list[int] | None = None) -> list[int]:
    """Split an integer point total into integer parts (all >= 1) summing exactly to total."""
    n = len(weights or [])
    if n == 0:
        return []
    total = max(total, n)
    if not weights:
        weights = [1] * n
    wsum = sum(weights) or 1
    raw = [total * w / wsum for w in weights]
    out = [max(1, int(v)) for v in raw]
    diff = total - sum(out)
    order = sorted(range(n), key=lambda i: (raw[i] - out[i], weights[i]), reverse=True)
    idx = 0
    while diff > 0:
        out[order[idx % n]] += 1
        diff -= 1
        idx += 1
    while diff < 0:
        for i in reversed(order):
            if out[i] > 1 and diff < 0:
                out[i] -= 1
                diff += 1
    return out


def sub_rubric(points: int, steps: Iterable[Any] | None = None) -> list[dict]:
    """Build a rubric for one sub-question whose points sum exactly to ``points``."""
    if not steps:
        return [{"name": "关键步骤与结论正确", "points": max(1, int(points))}]
    base = norm_rubric(steps)
    if len(base) > points:
        # Merge into a single step if there are fewer points than steps
        return [{"name": "；".join(s["name"] for s in base), "points": int(points)}]
    parts = split_points(int(points), [s["points"] for s in base])
    return [{"name": s["name"], "points": p} for s, p in zip(base, parts)]


def sq(
    prompt: str,
    answer: Any,
    points: int,
    kind: str = "text",
    unit: str = "",
    *,
    rubric: Iterable[Any] | None = None,
    label: str | None = None,
    **extra: Any,
) -> dict:
    """A single sub-question / blank inside multi_blank or essay_multi_part."""
    out = {
        "label": label or "",
        "prompt": prompt.strip(),
        "points": max(1, int(points)),
        "blank_count": int(extra.pop("blank_count", 1)),
        "kind": kind,
        "answer": str(answer),
        "unit": unit,
    }
    if rubric is not None:
        out["rubric"] = sub_rubric(int(points), rubric)
    out.update(extra)
    return out


def _norm_dist_key(val: Any) -> str:
    s = str(val).strip()
    try:
        import sympy as sp

        v = sp.nsimplify(s.replace("×", "*").replace("−", "-"), rational=True)
        if v.is_number and v.is_real:
            return f"num:{sp.simplify(v)}"
    except Exception:
        pass
    return f"str:{s.lower()}"


def sanitize_distractors(answer: Any, distractors: Iterable[Any] | None) -> list[Any]:
    """Eliminate distractor collisions with ``answer`` and duplicates, deterministically refilling numeric options."""
    raw = list(distractors or [])
    if not raw:
        return []
    ans_key = _norm_dist_key(answer)
    seen = {ans_key}
    clean: list[Any] = []
    for d in raw:
        dk = _norm_dist_key(d)
        if dk not in seen:
            seen.add(dk)
            clean.append(d)
    if len(clean) >= 3:
        return clean

    # Deterministically synthesize distinct numeric/fraction fallbacks when parameter collisions occur
    if isinstance(answer, bool):
        return clean
    if isinstance(answer, int):
        step = max(1, abs(answer) // 4) if abs(answer) >= 8 else 1
        for delta in (step, -step, 2 * step, -2 * step, 3 * step, 1, -1, 2, 3, 5):
            cand = answer + delta
            if answer > 0 and cand <= 0:
                continue
            ck = _norm_dist_key(cand)
            if ck not in seen:
                seen.add(ck)
                clean.append(cand)
                if len(clean) >= 3:
                    break
    elif isinstance(answer, float):
        step = round(max(0.5, abs(answer) * 0.2), 2) if abs(answer) >= 2 else 0.1
        for mult in (1, -1, 2, -2, 3, 4):
            cand = round(answer + mult * step, 2)
            if answer > 0 and cand <= 0:
                continue
            ck = _norm_dist_key(cand)
            if ck not in seen:
                seen.add(ck)
                clean.append(cand)
                if len(clean) >= 3:
                    break
    elif isinstance(answer, str):
        import re

        m_frac = re.fullmatch(r"([+-]?\d+)/(\d+)", answer.strip())
        if m_frac:
            num, den = int(m_frac.group(1)), int(m_frac.group(2))
            for dn, dd in ((1, 0), (-1, 0), (0, 1), (1, 1), (2, 0), (0, 2)):
                nn, nd = num + dn, den + dd
                if nd <= 1 or (num > 0 and nn <= 0):
                    continue
                cand = f"{nn}/{nd}"
                ck = _norm_dist_key(cand)
                if ck not in seen:
                    seen.add(ck)
                    clean.append(cand)
                    if len(clean) >= 3:
                        break
    return clean


def mk(
    stem: str,
    answer: Any,
    solution: str,
    distractors: Iterable[Any] | None = None,
    rubric: Iterable[Any] | None = None,
    unit: str = "",
    *,
    tags: Iterable[str] | None = None,
    fig: dict | None = None,
    **extra: Any,
) -> dict:
    out = {
        "stem": stem.strip(),
        "answer": answer,
        "solution": solution.strip(),
        "distractors": sanitize_distractors(answer, distractors),
        "rubric": norm_rubric(rubric if rubric is not None else DEFAULT_RUBRIC),
        "unit": unit,
        "competency_tags": list(tags or []),
    }
    if fig:
        out["figure_spec"] = fig
    out.update(extra)
    return out


def pair(code, m, h, book=1, unit="", *, m_style="number", h_style="number", m_p=62, h_p=44,
         m_unit=None, h_unit=None):
    """Return the two registry rows (medium + hard) for one knowledge node."""
    return [
        (code, "medium", int(book), int(m_p), m_style, unit if m_unit is None else m_unit, m),
        (code, "hard", int(book), int(h_p), h_style, unit if h_unit is None else h_unit, h),
    ]


def mc(
    stem: str,
    choices: list[str],
    key: str,
    solution: str,
    *,
    tags: Iterable[str] | None = None,
    fig: dict | None = None,
    **extra: Any,
) -> dict:
    """Real multiple-choice question: 4 distinct options, 2-3 correct letters (sorted key)."""
    assert len(choices) == 4 and len(set(choices)) == 4, f"multi_choice needs 4 distinct choices: {choices}"
    key_norm = "".join(sorted(set(key.upper())))
    assert 2 <= len(key_norm) <= 3 and all(c in "ABCD" for c in key_norm), f"bad multi key {key}"
    out = {
        "question_kind": "multi_choice",
        "stem": stem.strip(),
        "choices": [str(c).strip() for c in choices],
        "key": key_norm,
        "answer": key_norm,
        "solution": solution.strip(),
        "distractors": [],
        "rubric": [{"name": "选对全部正确选项得满分；少选且无错选按比例得部分分", "points": 1}],
        "unit": "",
        "competency_tags": list(tags or []),
        "partial_credit": True,
    }
    if fig:
        out["figure_spec"] = fig
    out.update(extra)
    return out


def _finalize_subs(subs: list[dict], solution: str) -> list[dict]:
    out = []
    for i, sub in enumerate(subs):
        s = dict(sub)
        s["label"] = s.get("label") or f"({i + 1})"
        s["blank_count"] = int(s.get("blank_count", 1) or 1)
        s["kind"] = s.get("kind") or "text"
        s["points"] = max(1, int(s.get("points", 1) or 1))
        s["answer"] = str(s.get("answer", ""))
        s.setdefault("unit", "")
        if not s.get("rubric"):
            s["rubric"] = sub_rubric(s["points"])
        out.append(s)
    return out


def mb(
    stem: str,
    subs: list[dict],
    solution: str,
    *,
    kind: str = "experiment",
    tags: Iterable[str] | None = None,
    fig: dict | None = None,
    **extra: Any,
) -> dict:
    """Multi-blank experiment / fill-in question (auto graded per blank)."""
    norm = _finalize_subs(subs, solution)
    flat = [
        {"name": f"{s['label']} {st['name']}"[:120], "points": st["points"]}
        for s in norm
        for st in s["rubric"]
    ]
    out = {
        "question_kind": kind,
        "stem": stem.strip(),
        "sub_questions": norm,
        "answer": " || ".join(s["answer"] for s in norm),
        "solution": solution.strip(),
        "distractors": [],
        "rubric": flat,
        "unit": "",
        "competency_tags": list(tags or []),
        "partial_credit": True,
    }
    if fig:
        out["figure_spec"] = fig
    out.update(extra)
    return out


def mp(
    stem: str,
    subs: list[dict],
    solution: str,
    *,
    tags: Iterable[str] | None = None,
    fig: dict | None = None,
    **extra: Any,
) -> dict:
    """Multi-part gradient essay (新高考 15-19 题 / 压轴大题), each part has own points & rubric."""
    norm = _finalize_subs(subs, solution)
    flat = [
        {"name": f"{s['label']} {st['name']}"[:120], "points": st["points"]}
        for s in norm
        for st in s["rubric"]
    ]
    out = {
        "question_kind": "essay_multi_part",
        "stem": stem.strip(),
        "sub_questions": norm,
        "solution": solution.strip(),
        "distractors": [],
        "rubric": flat,
        "unit": "",
        "competency_tags": list(tags or []),
    }
    if fig:
        out["figure_spec"] = fig
    out.update(extra)
    return out