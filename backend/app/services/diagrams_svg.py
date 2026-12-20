"""Shared SVG rendering primitives and safe numeric parsers for parametric STEM diagrams."""

from __future__ import annotations

import html
import math
import re


def _esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def _fmt_num(val: float, digits: int = 2) -> str:
    """Format a number cleanly without ugly floating-point tails (e.g., 5.0 -> '5')."""
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{round(val, digits):g}"


def _fmt_rad(sq_val: float) -> str:
    """Format sqrt(sq_val) cleanly (e.g., 25 -> '5', 10 -> '√10')."""
    if sq_val <= 0:
        return "0"
    r = math.sqrt(sq_val)
    if abs(r - round(r)) < 1e-6:
        return str(int(round(r)))
    if abs(sq_val - round(sq_val)) < 1e-6:
        return f"√{int(round(sq_val))}"
    return _fmt_num(r, 2)


def _svg_wrap(body: str, width: int = 340, height: int = 190) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="font-family: \'Noto Sans SC\', \'PingFang SC\', \'Microsoft YaHei\', sans-serif; background:#ffffff;">'
        "<defs>"
        '<marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#0f172a"/>'
        "</marker>"
        '<marker id="arr-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#0f766e"/>'
        "</marker>"
        '<marker id="arr-rose" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#be123c"/>'
        "</marker>"
        '<marker id="arr-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#0369a1"/>'
        "</marker>"
        "</defs>"
        f"{body}</svg>"
    )


def _extract_nums(stem: str) -> list[str]:
    cleaned = re.sub(r"\\[a-zA-Z]+", " ", stem or "")
    return re.findall(r"\d+(?:\.\d+)?", cleaned)


def _num_from(stem: str, patterns: list[str], default: float) -> float:
    for pat in patterns:
        m = re.search(pat, stem or "")
        if m:
            for g in m.groups():
                if g is not None:
                    try:
                        return float(g)
                    except (TypeError, ValueError):
                        pass
    return float(default)


def _opt_num_from(stem: str, patterns: list[str]) -> float | None:
    for pat in patterns:
        m = re.search(pat, stem or "")
        if m:
            for g in m.groups():
                if g is not None:
                    try:
                        return float(g)
                    except (TypeError, ValueError):
                        pass
    return None
