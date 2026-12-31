"""Publication-grade LaTeX math conversion for Typst PDF and Word (.docx) OMML export."""

from __future__ import annotations

from contextlib import closing
import io
import re
import tempfile
from pathlib import Path
from threading import Lock
from typing import Any

import pypdfium2 as pdfium
import typst

_TYPS_PDFIUM_LOCK = Lock()


def _pdf_page_count(pdf_bytes: bytes) -> int:
    with _TYPS_PDFIUM_LOCK, closing(pdfium.PdfDocument(pdf_bytes)) as doc:
        return len(doc)


def _pdf_layout_metrics(pdf_bytes: bytes, *, landscape_two_col: bool = False) -> tuple[int, int]:
    """Return (page_count, last_page_fill_pct 0..100) for smart whole-sheet utilization."""
    import numpy as np

    with _TYPS_PDFIUM_LOCK, closing(pdfium.PdfDocument(pdf_bytes)) as doc:
        n_pages = len(doc)
        if n_pages <= 0:
            return 0, 0
        page = doc[n_pages - 1]
        try:
            bmp = page.render(scale=0.35)
            try:
                arr = np.asarray(bmp.to_pil().convert("L"))
            finally:
                bmp.close()
        finally:
            page.close()
    h, w = arr.shape
    y0, y1 = int(h * 0.04), int(h * 0.92)
    if landscape_two_col and w > h:
        # Exclude left binding seal (0..7%), center A3 fold line (48..52%), and right margin (97..100%)
        left_col = arr[y0:y1, int(w * 0.07) : int(w * 0.48)]
        right_col = arr[y0:y1, int(w * 0.52) : int(w * 0.97)]
        if left_col.size == 0 or right_col.size == 0:
            return n_pages, 0
        lys = np.where(np.min(left_col, axis=1) < 238)[0]
        rys = np.where(np.min(right_col, axis=1) < 238)[0]
        l_fill = (lys[-1] / left_col.shape[0]) if len(lys) else 0.0
        r_fill = (rys[-1] / right_col.shape[0]) if len(rys) else 0.0
        return n_pages, int(round(((l_fill + r_fill) / 2.0) * 100))
    body = arr[y0:y1, int(w * 0.07) : int(w * 0.97)]
    if body.size == 0:
        return n_pages, 0
    ys = np.where(np.min(body, axis=1) < 238)[0]
    fill = int(round((ys[-1] / body.shape[0]) * 100)) if len(ys) else 0
    return n_pages, fill

from app.services.diagrams import classify_figure_tier, figure_width_mm, figure_width_pct
from app.services.print_layout import normalize_spacing, page_setup
from app.services.answer_sheet import calc_essay_box_mm as calc_essay_box_mm, compile_answer_sheet_typst_pdf as compile_answer_sheet_typst_pdf
from docx import Document
from docx.enum.section import WD_SECTION, WD_ORIENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Mm, Pt, RGBColor

MATH_TOKEN_RE = re.compile(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)")

# LaTeX command -> (typst_math, unicode_display)
SYMBOL_MAP: dict[str, tuple[str, str]] = {
    r"\alpha": ("alpha", "α"),
    r"\beta": ("beta", "β"),
    r"\gamma": ("gamma", "γ"),
    r"\delta": ("delta", "δ"),
    r"\Delta": ("Delta", "Δ"),
    r"\theta": ("theta", "θ"),
    r"\lambda": ("lambda", "λ"),
    r"\mu": ("mu", "μ"),
    r"\pi": ("pi", "π"),
    r"\rho": ("rho", "ρ"),
    r"\sigma": ("sigma", "σ"),
    r"\omega": ("omega", "ω"),
    r"\Omega": ("Omega", "Ω"),
    r"\Phi": ("Phi", "Φ"),
    r"\nu": ("nu", "ν"),
    r"\odot": ("⊙", "⊙"),
    r"\neg": ("¬", "¬"),
    r"\mapsto": ("↦", "↦"),
    r"\langle": ("⟨", "⟨"),
    r"\rangle": ("⟩", "⟩"),
    r"\ldots": ("…", "…"),
    r"\cdots": ("⋯", "⋯"),
    r"\%": ('"%"', "%"),
    r"\phi": ("phi", "φ"),
    r"\varphi": ("ϕ", "φ"),
    r"\varepsilon": ("ε", "ε"),
    r"\epsilon": ("epsilon", "ε"),
    r"\eta": ("eta", "η"),
    r"\times": ("times", "×"),
    r"\div": ("÷", "÷"),
    r"\cdot": ("⋅", "·"),
    r"\pm": ("±", "±"),
    r"\mp": ("∓", "∓"),
    r"\le": ("<=", "≤"),
    r"\leq": ("<=", "≤"),
    r"\ge": (">=", "≥"),
    r"\geq": (">=", "≥"),
    r"\ne": ("!=", "≠"),
    r"\neq": ("!=", "≠"),
    r"\approx": ("approx", "≈"),
    r"\equiv": ("equiv", "≡"),
    r"\infty": ("∞", "∞"),
    r"\circ": ("degree", "°"),
    r"\degree": ("degree", "°"),
    r"\triangle": ("△", "△"),
    r"\angle": ("angle", "∠"),
    r"\perp": ("perp", "⊥"),
    r"\parallel": ("parallel", "∥"),
    r"\cong": ("≌", "≌"),
    r"\sim": ("∼", "∽"),
    r"\to": ("->", "→"),
    r"\rightarrow": ("->", "→"),
    r"\Rightarrow": ("=>", "⇒"),
    r"\leftrightarrow": ("<->", "↔"),
    r"\rightleftharpoons": ("⇌", "⇌"),
    r"\uparrow": ("↑", "↑"),
    r"\downarrow": ("↓", "↓"),
    r"\in": ("in", "∈"),
    r"\notin": ("∉", "∉"),
    r"\cap": ("∩", "∩"),
    r"\cup": ("∪", "∪"),
    r"\subset": ("subset", "⊂"),
    r"\subseteq": ("⊆", "⊆"),
    r"\emptyset": ("emptyset", "∅"),
    r"\forall": ("forall", "∀"),
    r"\exists": ("exists", "∃"),
    r"\mid": ("|", "|"),
    r"\sin": ("sin", "sin"),
    r"\cos": ("cos", "cos"),
    r"\tan": ("tan", "tan"),
    r"\cot": ("cot", "cot"),
    r"\ln": ("ln", "ln"),
    r"\log": ("log", "log"),
    r"\lg": ("lg", "lg"),
    r"\lim": ("lim", "lim"),
    r"\max": ("max", "max"),
    r"\min": ("min", "min"),
    r"\sum": ("sum", "∑"),
    r"\int": ("integral", "∫"),
    r"\left": ("", ""),
    r"\right": ("", ""),
    # A TeX control space must not reach Typst (line break) or Word (literal slash).
    r"\ ": ('"\u2009"', "\u2009"),
    r"\:": ('"\u2009"', "\u2009"),
    r"\!": ("", ""),
    r"\,": (" ", " "),
    r"\;": (" ", " "),
    r"\quad": (" ", "  "),
    r"\{": ("{", "{"),
    r"\}": ("}", "}"),
}

BLACKBOARD_MAP = {"R": ("bb(R)", "ℝ"), "Z": ("bb(Z)", "ℤ"), "N": ("bb(N)", "ℕ"), "Q": ("bb(Q)", "ℚ"), "C": ("bb(C)", "ℂ")}


def _extract_brace_arg(s: str, pos: int) -> tuple[str, int] | None:
    while pos < len(s) and s[pos] == " ":
        pos += 1
    if pos >= len(s):
        return None
    if s[pos] != "{":
        return s[pos], pos + 1
    depth = 0
    start = pos + 1
    i = pos
    while i < len(s):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return s[start:i], i + 1
        i += 1
    return None


def _replace_cmd_2args(s: str, cmd: str, fmt) -> str:
    out = []
    i = 0
    n = len(s)
    clen = len(cmd)
    while i < n:
        if s.startswith(cmd, i) and (i + clen == n or not s[i + clen].isalpha()):
            arg1 = _extract_brace_arg(s, i + clen)
            if arg1:
                a, nxt = arg1
                arg2 = _extract_brace_arg(s, nxt)
                if arg2:
                    b, end = arg2
                    out.append(fmt(a, b))
                    i = end
                    continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _replace_cmd_1arg(s: str, cmd: str, fmt) -> str:
    out = []
    i = 0
    n = len(s)
    clen = len(cmd)
    while i < n:
        if s.startswith(cmd, i) and (i + clen == n or not s[i + clen].isalpha()):
            arg1 = _extract_brace_arg(s, i + clen)
            if arg1:
                a, end = arg1
                out.append(fmt(a))
                i = end
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _typst_escape_str(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


_TYPST_MATH_WORDS = {
    "frac", "sqrt", "root", "sin", "cos", "tan", "cot", "sec", "csc", "log", "ln", "lg", "exp",
    "abs", "max", "min", "lim", "sum", "prod", "int", "det", "lcm", "gcd", "mod",
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta",
    "iota", "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi", "rho", "sigma", "tau", "upsilon",
    "phi", "varphi", "chi", "psi", "omega",
    "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Phi", "Psi", "Omega",
    "arrow", "overline", "underline", "bold", "italic", "upright", "text", "bb", "cal", "frak", "roman",
    "triangle", "angle", "degree", "circ", "prime", "perp", "parallel", "infty", "emptyset",
    "subset", "subseteq", "supset", "supseteq", "in", "notin", "forall", "exists", "therefore", "because",
    "times", "dot", "dots", "cdots", "ldots", "pm", "mp", "le", "leq", "ge", "geq", "ne", "neq",
    "approx", "equiv", "sim", "cong", "propto", "to", "mapsto", "rightarrow", "leftarrow",
    "Rightarrow", "Leftarrow", "Leftrightarrow", "iff", "quad", "qquad", "space", "display", "inline",
    "cases", "mat", "vec", "hat", "bar", "tilde", "over", "under", "lr", "left", "right",
}


def _space_typst_identifiers(expr: str) -> str:
    """Split multi-letter geometry labels (e.g. ABCD -> A B C D) while preserving Typst math keywords & quoted text."""
    out: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch == '"':
            j = i + 1
            while j < n:
                if expr[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if expr[j] == '"':
                    j += 1
                    break
                j += 1
            out.append(expr[i:j])
            i = j
            continue
        if ch.isalpha() and ch.isascii():
            j = i
            while j < n and expr[j].isalpha() and expr[j].isascii():
                j += 1
            word = expr[i:j]
            if len(word) > 1 and word not in _TYPST_MATH_WORDS:
                out.append(" ".join(word))
            else:
                out.append(word)
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _case_rows(expr: str) -> tuple[str, list[str]] | None:
    left, sep, body = expr.partition(r"\begin{cases}")
    if sep and body.endswith(r"\end{cases}"):
        rows = body.removesuffix(r"\end{cases}").split(r"\\")
        return left, [row.replace("&", "").strip() for row in rows]
    return None


def _normalize_math(expr: str) -> str:
    # Legacy chemistry items store the entire formula in a math token, e.g. H2SO4.
    if re.fullmatch(r"(?:[A-Z][a-z]?\d*){2,}", expr) and re.search(r"\d", expr):
        return re.sub(r"([A-Z][a-z]?)(\d*)", lambda m: r"\mathrm{" + m[1] + "}" +
                      ("_{" + m[2] + "}" if m[2] else ""), expr)
    return re.sub(r"\\underline\{\s*\\quad\s*\}", "＿＿", expr)


def _replace_nth_root(s: str, fmt) -> str:
    """Replace \\sqrt[n]{arg} safely even when arg contains nested braces like 10^{-38}."""
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s.startswith(r"\sqrt[", i):
            close_b = s.find("]", i + 6)
            if close_b != -1 and s[i + 6 : close_b].strip().isdigit():
                deg = s[i + 6 : close_b].strip()
                arg = _extract_brace_arg(s, close_b + 1)
                if arg:
                    rad, end = arg
                    out.append(fmt(deg, rad))
                    i = end
                    continue
        out.append(s[i])
        i += 1
    return "".join(out)


def latex_to_typst_math(latex: str) -> str:
    """Safely convert common K12 STEM LaTeX math into Typst math syntax (no raw code execution)."""
    s = _normalize_math(latex.strip())
    if cases := _case_rows(s):
        left, rows = cases
        parts = [latex_to_typst_math(row).replace(',', '","') for row in rows]
        return latex_to_typst_math(left) + " cases(" + ", ".join(parts) + ")"
    # Disallow Typst directives/hashes inside math to prevent injection
    s = s.replace("#", "").replace("$", "")

    s = _replace_nth_root(s, lambda deg, rad: f" root({deg}, {rad})")
    # Separate adjacent commands before replacing them (e.g. \cdot\vec b).
    s = _replace_cmd_1arg(s, r"\xrightarrow", lambda a: f' "—{_typst_escape_str(latex_to_unicode(a))}→" ')
    # Recursively expand \frac, \sqrt, \text, \mathrm, \mathbb, \vec, \overline
    for _ in range(4):
        prev = s
        s = _replace_nth_root(s, lambda deg, rad: f" root({deg}, {rad})")
        s = _replace_cmd_2args(s, r"\frac", lambda a, b: f"(({a}) / ({b}))")
        s = _replace_cmd_2args(s, r"\dfrac", lambda a, b: f"(({a}) / ({b}))")
        s = _replace_cmd_1arg(s, r"\sqrt", lambda a: f" sqrt({a})")
        s = _replace_cmd_1arg(s, r"\text", lambda a: f'"{_typst_escape_str(a)}"')
        s = _replace_cmd_1arg(s, r"\mathrm", lambda a: f'"{_typst_escape_str(a)}"')
        s = _replace_cmd_1arg(s, r"\mathbf", lambda a: f"bold({a})")
        s = _replace_cmd_1arg(s, r"\overrightarrow", lambda a: f" arrow({a}) ")
        s = _replace_cmd_1arg(s, r"\bar", lambda a: f" overline({a}) ")
        s = _replace_cmd_1arg(s, r"\vec", lambda a: f" arrow({a}) ")
        s = _replace_cmd_1arg(s, r"\overline", lambda a: f" overline({a}) ")
        s = _replace_cmd_1arg(
            s,
            r"\mathbb",
            lambda a: BLACKBOARD_MAP.get(a.strip(), (f'"{_typst_escape_str(a)}"', a))[0],
        )
        if s == prev:
            break

    # Replace LaTeX symbol commands (longest first to avoid prefix clobbering)
    for cmd in sorted(SYMBOL_MAP, key=len, reverse=True):
        typ, _ = SYMBOL_MAP[cmd]
        if cmd.isalpha() or (cmd.startswith("\\") and cmd[1:].isalpha()):
            s = re.sub(re.escape(cmd) + r"(?![A-Za-z])", f" {typ} ", s)
        else:
            s = s.replace(cmd, f" {typ} ")

    # Convert _{...} and ^{...} into Typst _(...) and ^(...)
    def _sub_sup(match: re.Match) -> str:
        op = match.group(1)
        inner = match.group(2).strip()
        # Quote pure CJK/text subscripts like _{测} so Typst renders upright Chinese cleanly
        if re.search(r"[\u4e00-\u9fff]", inner) and '"' not in inner:
            inner = f'"{_typst_escape_str(inner)}"'
        if re.fullmatch(r"[A-Za-z]\d+", inner):
            inner = inner[0] + " " + inner[1:]
        return f"{op}({inner})"

    for _ in range(3):
        s = re.sub(r"([_^])\{([^{}]+)\}", _sub_sup, s)

    # Strip remaining braces and stray backslashes
    s = s.replace("{", "(").replace("}", ")")
    s = re.sub(r"\\[A-Za-z]+", "", s)
    # Leading isotope superscripts/subscripts like ^{15}N or ^1H need an empty base in Typst math.
    s = re.sub(r"(^|[\s=+(,;])([_^])", r'\1""\2', s)
    s = re.sub(r"\s+", " ", s).strip()
    return _space_typst_identifiers(s)


def latex_to_unicode(latex: str) -> str:
    """Readable Unicode math fallback when Typst/OMML cannot parse exotic LaTeX."""
    s = _normalize_math(latex.strip())
    if cases := _case_rows(s):
        left, rows = cases
        return latex_to_unicode(left) + "；".join(latex_to_unicode(row) for row in rows)
    s = _replace_nth_root(s, lambda deg, rad: "∛(" + rad + ")" if deg == "3" else "(" + rad + ")^(1/" + deg + ")")
    s = _replace_cmd_1arg(s, r"\xrightarrow", lambda a: f"—{latex_to_unicode(a)}→")
    for cmd, mark in ((r"\vec", "⃗"), (r"\overrightarrow", "⃗"), (r"\bar", "̄"), (r"\overline", "̄")):
        s = _replace_cmd_1arg(s, cmd, lambda a: " " + a + mark)
    for _ in range(3):
        prev = s
        s = _replace_cmd_2args(s, r"\frac", lambda a, b: f"({a})/({b})")
        s = _replace_cmd_2args(s, r"\dfrac", lambda a, b: f"({a})/({b})")
        s = _replace_cmd_1arg(s, r"\sqrt", lambda a: f"√({a})" if len(a) > 1 else f"√{a}")
        s = _replace_cmd_1arg(s, r"\text", lambda a: a)
        s = _replace_cmd_1arg(s, r"\mathrm", lambda a: a)
        s = _replace_cmd_1arg(s, r"\mathbb", lambda a: BLACKBOARD_MAP.get(a.strip(), (a, a))[1])
        if s == prev:
            break
    for cmd in sorted(SYMBOL_MAP, key=len, reverse=True):
        _, uni = SYMBOL_MAP[cmd]
        if cmd.startswith("\\") and cmd[1:].isalpha():
            s = re.sub(re.escape(cmd) + r"(?![A-Za-z])", uni, s)
        else:
            s = s.replace(cmd, uni)
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def tokenize_math_text(text: str) -> list[tuple[str, str, bool]]:
    """Return list of (kind: 'text'|'math', content, is_display)."""
    if not text:
        return []
    out: list[tuple[str, str, bool]] = []
    pos = 0
    for m in MATH_TOKEN_RE.finditer(text):
        if m.start() > pos:
            out.append(("text", text[pos : m.start()], False))
        tok = m.group(0)
        if tok.startswith("$$"):
            out.append(("math", tok[2:-2].strip(), True))
        else:
            out.append(("math", tok[1:-1].strip(), False))
        pos = m.end()
    if pos < len(text):
        out.append(("text", text[pos:], False))
    return out


def _humanize_plain_math(text: str) -> str:
    """Turn grader-friendly plain expressions like ``5*sqrt(3)`` into clean display text (``5√3``)."""
    if not text:
        return text
    out = re.sub(r"(\d+(?:/\d+)?)\s*\*\s*sqrt\(([^()]+)\)", r"\1√\2", text)
    return re.sub(r"sqrt\(([^()]+)\)", r"√\1", out)


def _detect_unsubstituted_placeholders(latex: str) -> list[str]:
    """Detect suspected unexpanded Python format variables like `{x2}` without flagging LaTeX brace args."""
    s = str(latex or "")
    if "{" not in s:
        return []
    s = s.replace(r"\{", " ").replace(r"\}", " ")
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "\\":
            j = i + 1
            while j < n and s[j].isalpha():
                j += 1
            if j == i + 1:
                i = min(n, i + 2)
                continue
            i = j
            while i < n and s[i] == " ":
                i += 1
            if i < n and s[i] == "[":
                end_b = s.find("]", i + 1)
                if end_b != -1:
                    i = end_b + 1
            for _ in range(2):
                k = i
                while k < n and s[k] == " ":
                    k += 1
                if k < n and s[k] == "{":
                    arg = _extract_brace_arg(s, k)
                    if arg is None:
                        break
                    inner, i = arg
                    out.extend(_detect_unsubstituted_placeholders(inner))
                else:
                    break
            continue
        if s[i] in ("_", "^"):
            k = i + 1
            while k < n and s[k] == " ":
                k += 1
            if k < n and s[k] == "{":
                arg = _extract_brace_arg(s, k)
                if arg is not None:
                    inner, i = arg
                    out.extend(_detect_unsubstituted_placeholders(inner))
                    continue
            i += 1
            continue
        if s[i] == "{":
            arg = _extract_brace_arg(s, i)
            if arg is not None:
                inner, nxt = arg
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", inner.strip()):
                    out.append("{" + inner.strip() + "}")
                else:
                    out.extend(_detect_unsubstituted_placeholders(inner))
                i = nxt
                continue
        i += 1
    return list(dict.fromkeys(out))


def _safe_unicode_fallback(content: str) -> str | None:
    """Convert a failing math fragment (without $ delimiters) to lossless Unicode text, or None if unsafe."""
    if _detect_unsubstituted_placeholders(content):
        return None
    uni = latex_to_unicode(content)
    if not uni:
        return None
    if "$" in uni or "¿" in uni or "\ufffd" in uni:
        return None
    if re.search(r"\\[A-Za-z]+", uni):
        return None
    return uni


def _line_to_typst(
    text: str,
    *,
    fallback_map: dict[tuple[str, bool], str] | None = None,
    collect: dict[tuple[str, bool], list[str]] | None = None,
    context: str | None = None,
) -> str:
    parts: list[str] = []
    for kind, content, is_display in tokenize_math_text(text):
        if kind == "text":
            parts.append(f'#"{_typst_escape_str(_humanize_plain_math(content))}"')
        else:
            key = (content, is_display)
            if collect is not None:
                locs = collect.setdefault(key, [])
                if context and context not in locs:
                    locs.append(context)
            if fallback_map is not None and key in fallback_map:
                parts.append(f'#"{_typst_escape_str(fallback_map[key])}"')
                continue
            tm = latex_to_typst_math(content)
            if not tm:
                continue
            if is_display:
                parts.append(f"$ {tm} $")
            else:
                parts.append(f"${tm}$")
    return "".join(parts) if parts else '#" "'


def svg_to_png_bytes(svg: str, width_pt: int = 260) -> bytes | None:
    """Render an inline SVG diagram into crisp 200-PPI PNG bytes via Typst for Word (.docx) embedding."""
    if not svg or "<svg" not in svg:
        return None
    try:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "fig.svg").write_text(svg, encoding="utf-8")
            (root / "render.typ").write_text(
                f'#set page(width: auto, height: auto, margin: 4pt)\n#image("fig.svg", width: {width_pt}pt)',
                encoding="utf-8",
            )
            out = typst.compile(str(root / "render.typ"), format="png", ppi=200)
            return out[0] if isinstance(out, list) else out
    except Exception:
        return None


def _compile_exam_typst_with_source(
    title: str,
    subtitle: str,
    sections: list[dict[str, Any]],
    *,
    exam_tag: str = "标准化测评",
    is_key: bool = False,
    section_names: list[str] | None = None,
    layout: str = "a4_single",
    spacing: str = "writing",
) -> tuple[bytes, str]:
    """
    Compile an authentic Chinese Zhongkao/Gaokao exam PDF via Typst:
    - layout: a4_single (A4 单栏) | a4_double (A4 双栏) | a3_double (A3 横向双栏骑马钉)
    - spacing: writing (留白作答：充足手写区 + 整张高利用率) | compact (省纸紧凑：控页省纸 + 清晰题距与基础作答框)
    - Left-margin vertical sealing line (密封线：装订线内不要答题 / 姓名 / 班级 / 准考证号) on student papers
    - Official top header (绝密★启用前 + 考试名称 + 学科大标题 + 满分/时长)
    - Score summary table (题号 | 一 | 二 | 三 | 四 | 总分) + 注意事项 box
    - Aligned 2x2 / 4-column choice grids, crisp vector SVG diagrams, and clean lined/boxed essay answer zones
    - Never prints [基础]/[压轴] tags on student papers
    """
    layout = layout if layout in ("a4_single", "a4_double", "a3_double") else "a4_single"
    spacing_mode = normalize_spacing(spacing)
    is_a3 = layout == "a3_double"
    is_double = layout in ("a4_double", "a3_double")
    sec_nums = ["一", "二", "三", "四"][: max(1, min(4, len(section_names or ["一"])))]
    score_cols = ", ".join(["auto"] * (len(sec_nums) + 2))
    score_hdr = ", ".join([f"[*题号*]"] + [f"[*{c}*]" for c in sec_nums] + ["[*总分*]"])
    score_empty = ", ".join(["[得分]"] + ["[]"] * (len(sec_nums) + 1))

    # Two-tier spacing profiles calibrated for high whole-sheet utilization on BOTH A3 and A4
    # without ever squeezing questions together or deleting student writing zones.
    if is_key:
        if is_a3:
            key_profiles = (
                [
                    dict(text_pt=10.0, leading=0.66, spacing=0.44, q_above=4.2, q_below=6.0,
                         margins=(12, 13, 14, 12), gutter=14, fig_scale=0.92,
                         box_scale=0.0, min_box=0, blank_gap=4, compact_cover=False, choice_rg=4.5, sec_above=5.5, sec_below=2.8, lined_box=False),
                    dict(text_pt=9.4, leading=0.58, spacing=0.34, q_above=3.2, q_below=4.6,
                         margins=(11, 12, 12.5, 11), gutter=12.5, fig_scale=0.82,
                         box_scale=0.0, min_box=0, blank_gap=3, compact_cover=True, choice_rg=3.8, sec_above=4.5, sec_below=2.2, lined_box=False),
                    dict(text_pt=9.0, leading=0.52, spacing=0.26, q_above=2.4, q_below=3.4,
                         margins=(10, 11, 11.5, 10), gutter=11, fig_scale=0.72,
                         box_scale=0.0, min_box=0, blank_gap=2, compact_cover=True, choice_rg=3.2, sec_above=3.8, sec_below=1.8, lined_box=False),
                ]
                if spacing_mode == "writing"
                else [
                    dict(text_pt=9.4, leading=0.56, spacing=0.32, q_above=3.0, q_below=4.2,
                         margins=(11, 12, 12, 11), gutter=12, fig_scale=0.80,
                         box_scale=0.0, min_box=0, blank_gap=3, compact_cover=True, choice_rg=3.5, sec_above=4.2, sec_below=2.0, lined_box=False),
                    dict(text_pt=8.9, leading=0.50, spacing=0.24, q_above=2.2, q_below=3.2,
                         margins=(10, 11, 11, 10), gutter=10.5, fig_scale=0.70,
                         box_scale=0.0, min_box=0, blank_gap=2, compact_cover=True, choice_rg=3.0, sec_above=3.5, sec_below=1.6, lined_box=False),
                ]
            )
        elif layout == "a4_double":
            key_profiles = (
                [
                    dict(text_pt=9.8, leading=0.66, spacing=0.44, q_above=4.5, q_below=6.5,
                         margins=(13, 14, 15, 13), gutter=9.5, fig_scale=0.92,
                         box_scale=0.0, min_box=0, blank_gap=4, compact_cover=False, choice_rg=4.2, sec_above=5.5, sec_below=2.8, lined_box=False),
                ]
                if spacing_mode == "writing"
                else [
                    dict(text_pt=9.3, leading=0.56, spacing=0.32, q_above=3.2, q_below=4.6,
                         margins=(11.5, 12.5, 13.5, 11.5), gutter=8.5, fig_scale=0.84,
                         box_scale=0.0, min_box=0, blank_gap=3, compact_cover=True, choice_rg=3.5, sec_above=4.2, sec_below=2.0, lined_box=False),
                ]
            )
        else:
            key_profiles = (
                [
                    dict(text_pt=10.4, leading=0.72, spacing=0.50, q_above=4.8, q_below=7.0,
                         margins=(15, 16, 17, 15), gutter=9, fig_scale=0.96,
                         box_scale=0.0, min_box=0, blank_gap=4, compact_cover=False, choice_rg=4.8, sec_above=6.0, sec_below=3.0, lined_box=False),
                ]
                if spacing_mode == "writing"
                else [
                    dict(text_pt=9.8, leading=0.60, spacing=0.36, q_above=3.4, q_below=5.0,
                         margins=(13, 14, 15, 13), gutter=9, fig_scale=0.88,
                         box_scale=0.0, min_box=0, blank_gap=3, compact_cover=True, choice_rg=3.8, sec_above=4.8, sec_below=2.2, lined_box=False),
                ]
            )
    elif is_a3:
        if spacing_mode == "writing":
            a3_w_profiles = [
                # W0: Extra-generous writing room — fills both sides of 1 A3 sheet richly!
                dict(text_pt=10.5, leading=0.76, spacing=0.52, q_above=6.2, q_below=9.0,
                     margins=(13, 14, 24, 13), gutter=15, fig_scale=1.00,
                     box_scale=1.35, min_box=96, blank_gap=14, compact_cover=False, choice_rg=5.5, sec_above=7.0, sec_below=3.5, lined_box=True),
                # W1: Standard generous writing room
                dict(text_pt=10.3, leading=0.72, spacing=0.46, q_above=5.0, q_below=7.4,
                     margins=(12.5, 13.5, 23.5, 12.5), gutter=14, fig_scale=0.96,
                     box_scale=1.08, min_box=82, blank_gap=10, compact_cover=False, choice_rg=5.0, sec_above=6.0, sec_below=3.0, lined_box=True),
                # W2: Balanced writing room for dense 19-22q papers
                dict(text_pt=10.0, leading=0.66, spacing=0.40, q_above=4.2, q_below=6.2,
                     margins=(12, 13, 23, 12), gutter=13, fig_scale=0.90,
                     box_scale=0.86, min_box=68, blank_gap=8, compact_cover=False, choice_rg=4.4, sec_above=5.0, sec_below=2.5, lined_box=True),
                # W3: Comfortable single-sheet floor for heavy 23q/8-essay papers (still keeps real lined boxes!)
                dict(text_pt=9.6, leading=0.60, spacing=0.34, q_above=3.4, q_below=5.0,
                     margins=(11, 12, 22, 11), gutter=12, fig_scale=0.84,
                     box_scale=0.66, min_box=56, blank_gap=6, compact_cover=True, choice_rg=4.0, sec_above=4.5, sec_below=2.2, lined_box=True),
            ]
        else:
            a3_c_profiles = [
                # C0: Clean compact (readable 9.8pt, clear separation, compact usable writing box)
                dict(text_pt=9.8, leading=0.60, spacing=0.36, q_above=3.4, q_below=5.0,
                     margins=(11.5, 12.5, 22.5, 11.5), gutter=13, fig_scale=0.88,
                     box_scale=0.52, min_box=46, blank_gap=5, compact_cover=True, choice_rg=4.0, sec_above=4.6, sec_below=2.2, lined_box=False),
                # C1: Tighter compact when needed to save a sheet (never below 9.5pt or 40pt box)
                dict(text_pt=9.5, leading=0.55, spacing=0.30, q_above=2.8, q_below=4.2,
                     margins=(10.5, 11.5, 21.5, 10.5), gutter=12, fig_scale=0.80,
                     box_scale=0.40, min_box=40, blank_gap=4, compact_cover=True, choice_rg=3.5, sec_above=4.0, sec_below=1.8, lined_box=False),
                # C2: High-capacity compact floor for oversized custom papers (still readable & keeps box!)
                dict(text_pt=9.2, leading=0.50, spacing=0.25, q_above=2.4, q_below=3.4,
                     margins=(10, 11, 20.5, 10), gutter=11, fig_scale=0.72,
                     box_scale=0.32, min_box=36, blank_gap=3, compact_cover=True, choice_rg=3.0, sec_above=3.5, sec_below=1.5, lined_box=False),
            ]
    elif layout == "a4_double":
        a4_w_profiles = [
            dict(text_pt=10.2, leading=0.74, spacing=0.48, q_above=5.6, q_below=8.2,
                 margins=(13, 14, 23, 13), gutter=10, fig_scale=0.98,
                 box_scale=1.28, min_box=92, blank_gap=12, compact_cover=False, choice_rg=5.0, sec_above=6.5, sec_below=3.0, lined_box=True),
            dict(text_pt=9.9, leading=0.68, spacing=0.42, q_above=4.5, q_below=6.6,
                 margins=(13, 14, 23, 13), gutter=9.5, fig_scale=0.94,
                 box_scale=0.98, min_box=76, blank_gap=9, compact_cover=False, choice_rg=4.5, sec_above=5.5, sec_below=2.5, lined_box=True),
            dict(text_pt=9.6, leading=0.62, spacing=0.36, q_above=3.6, q_below=5.4,
                 margins=(12, 13, 22, 12), gutter=9, fig_scale=0.88,
                 box_scale=0.72, min_box=60, blank_gap=6, compact_cover=True, choice_rg=4.0, sec_above=4.8, sec_below=2.2, lined_box=True),
        ]
        a4_c_profiles = [
            dict(text_pt=9.6, leading=0.58, spacing=0.34, q_above=3.2, q_below=4.6,
                 margins=(12, 13, 21.5, 12), gutter=8.5, fig_scale=0.86,
                 box_scale=0.50, min_box=46, blank_gap=4.5, compact_cover=True, choice_rg=3.6, sec_above=4.5, sec_below=2.0, lined_box=False),
            dict(text_pt=9.3, leading=0.53, spacing=0.28, q_above=2.6, q_below=3.8,
                 margins=(11, 12, 20.5, 11), gutter=8.0, fig_scale=0.78,
                 box_scale=0.38, min_box=40, blank_gap=3.5, compact_cover=True, choice_rg=3.2, sec_above=3.8, sec_below=1.6, lined_box=False),
        ]
    else:
        # a4_single
        a4_w_profiles = [
            dict(text_pt=10.8, leading=0.80, spacing=0.58, q_above=6.6, q_below=9.8,
                 margins=(15, 16, 25, 16), gutter=9, fig_scale=1.02,
                 box_scale=1.35, min_box=100, blank_gap=14, compact_cover=False, choice_rg=6.0, sec_above=7.5, sec_below=3.5, lined_box=True),
            dict(text_pt=10.5, leading=0.75, spacing=0.52, q_above=5.2, q_below=7.8,
                 margins=(15, 16, 25, 16), gutter=9, fig_scale=1.00,
                 box_scale=1.06, min_box=84, blank_gap=10, compact_cover=False, choice_rg=5.0, sec_above=6.2, sec_below=3.0, lined_box=True),
            dict(text_pt=10.1, leading=0.68, spacing=0.44, q_above=4.0, q_below=6.0,
                 margins=(13, 14, 23.5, 14), gutter=9, fig_scale=0.92,
                 box_scale=0.78, min_box=66, blank_gap=7, compact_cover=True, choice_rg=4.2, sec_above=5.0, sec_below=2.4, lined_box=True),
        ]
        a4_c_profiles = [
            dict(text_pt=10.0, leading=0.64, spacing=0.40, q_above=3.6, q_below=5.2,
                 margins=(13, 14, 23, 14), gutter=9, fig_scale=0.90,
                 box_scale=0.56, min_box=50, blank_gap=5, compact_cover=True, choice_rg=4.0, sec_above=5.0, sec_below=2.2, lined_box=False),
            dict(text_pt=9.5, leading=0.56, spacing=0.32, q_above=2.8, q_below=4.2,
                 margins=(11.5, 12.5, 21.5, 12), gutter=8.5, fig_scale=0.82,
                 box_scale=0.42, min_box=42, blank_gap=3.5, compact_cover=True, choice_rg=3.5, sec_above=4.2, sec_below=1.8, lined_box=False),
        ]

    def _build_source(
        prof: dict[str, Any],
        *,
        fallback_map: dict[tuple[str, bool], str] | None = None,
        collect: dict[tuple[str, bool], list[str]] | None = None,
    ) -> tuple[str, dict[str, str]]:
        def _lt(text: str, ctx: str) -> str:
            return _line_to_typst(text, fallback_map=fallback_map, collect=collect, context=ctx)

        compact = bool(prof["compact_cover"])
        notice_sz = 8.0 if compact else 8.8
        notice_pad = "(x: 6pt, y: 4pt)" if compact else "(x: 8pt, y: 6pt)"
        tbl_pad = "(x: 8pt, y: 2.5pt)" if compact else "(x: 10pt, y: 4pt)"
        notice_block = (
            f'#rect(width: 100%, stroke: 0.6pt + luma(150), inset: {notice_pad}, radius: 2pt)[\n'
            f'  #text(size: {notice_sz}pt, fill: luma(55))[\n'
            '    *注意事项：* 1. 答题前，考生务必将姓名、班级及学生 ID 填写在左侧密封线内及答题卡指定位置；'
            '2. 选择题请用 2B 铅笔规范填涂答题卡（或填写选项字母），非选择题请用黑色签字笔在指定区域规范书写推导过程；'
            '3. 严禁在密封线内作答，保持卷面整洁，字迹清晰。\n'
            '  ]\n'
            ']\n'
            f'#align(center, table(columns: ({score_cols}), inset: {tbl_pad}, align: center, stroke: 0.5pt + luma(140), {score_hdr}, {score_empty}))\n'
            f'#v({2.5 if compact else 4.5}pt)\n'
            if not is_key
            else '#line(length: 100%, stroke: 0.8pt + luma(150))\n#v(3pt)\n'
        )

        setup = page_setup(
            layout,
            key=is_key,
            text_pt=float(prof["text_pt"]),
            margins_override=prof["margins"],
        ) + f"""
#set par(leading: {prof["leading"]}em, spacing: {prof["spacing"]}em)
#let question(body) = layout(size => {{
  let h = measure(body, width: size.width).height
  block(width: 100%, breakable: h > 221mm, above: {prof["q_above"]}pt, below: {prof["q_below"]}pt, body)
}})
"""
        title_pt = 13.8 if compact else (15 if is_a3 else 16)
        tag_pt = 9.5 if compact else 11
        sub_pt = 8.6 if compact else 9.5
        header_typst = (
            (f'#align(left, text(size: {8 if compact else 9}pt, weight: "bold", fill: luma(70))[绝密 ★ 启用前])\n' if not is_key else "")
            + f'#align(center, text(size: {tag_pt}pt, fill: luma(60))[{_lt(exam_tag, "卷头标签")}])\n'
            + f'#align(center, text(size: {title_pt}pt, weight: "bold")[{_lt(title, "试卷标题")}])\n'
            + f'#align(center, text(size: {sub_pt}pt, fill: luma(70))[{_lt(subtitle, "试卷副标题")}])\n'
            + f'#v({1.5 if compact else 2.5}pt)\n'
            + notice_block
        )

        svg_assets: dict[str, str] = {}
        body_lines: list[str] = []
        question: list[str] = []

        def flush_question():
            if question:
                body_lines.append("#question[\n" + "\n".join(question) + "\n]")
                question.clear()

        fig_counter = 0
        current_q = "试卷正文"
        sec_title_pt = round(float(prof["text_pt"]) + 0.9, 1)
        sec_note_pt = round(max(7.8, float(prof["text_pt"]) - 1.1), 1)
        muted_pt = round(max(7.8, float(prof["text_pt"]) - 0.9), 1)
        cap_pt = round(max(7.4, float(prof["text_pt"]) - 1.6), 1)
        blank_gap = float(prof.get("blank_gap", 6))

        for sec in sections:
            flush_question()
            if sec.get("heading"):
                body_lines.append(
                    f'#v({prof["sec_above"]}pt)\n#text(size: {sec_title_pt}pt, weight: "bold")[{_lt(sec["heading"], "分节标题")}]\n#v({prof["sec_below"]}pt)'
                )
            for line in sec.get("lines", []):
                if line.get("spacer"):
                    flush_question()
                elif line.get("section_header"):
                    flush_question()
                    hdr = _lt(line["section_header"], "大题标题")
                    note = _lt(line.get("section_note", ""), "大题说明")
                    body_lines.append(
                        f'#block(sticky: true, breakable: false, above: {prof["sec_above"]}pt, below: {prof["sec_below"]}pt)[#text(size: {sec_title_pt}pt, weight: "bold")[{hdr}]　#text(size: {sec_note_pt}pt, fill: luma(75))[{note}]]'
                    )
                elif line.get("choices"):
                    ch_list = line["choices"]
                    max_len = max(len(str(c)) for c in ch_list) if ch_list else 10
                    limit = 7 if layout == "a4_double" else 14
                    cols = "1fr, " * (4 if max_len <= limit else 2 if max_len <= limit * 2 else 1)
                    cells = ", ".join(f"[{_lt(c, f'{current_q} 选项')}]" for c in ch_list)
                    ch_after = 3.5 if prof.get("lined_box") else 2.0
                    question.append(
                        f'#pad(left: 1.2em, grid(columns: ({cols}), row-gutter: {prof["choice_rg"]}pt, column-gutter: 8pt, {cells}))\n#v({ch_after}pt)'
                    )
                elif line.get("answer_box"):
                    box_scale = float(prof["box_scale"])
                    min_box = int(prof.get("min_box", 40))
                    max_box = int(prof.get("max_box", 240))
                    raw_h = int(line.get("height_pt", 110))
                    h_pt = max(min_box, min(max_box, int(round(raw_h * box_scale))))
                    guide_lines: list[str] = []
                    if prof.get("lined_box") and h_pt >= 64:
                        step_pt = 21
                        y_pt = 24
                        while y_pt <= h_pt - 10:
                            guide_lines.append(
                                f'#place(left + top, dx: 4pt, dy: {y_pt}pt, line(length: 100% - 8pt, stroke: (paint: luma(224), thickness: 0.4pt, dash: "dotted")))'
                            )
                            y_pt += step_pt
                    inner = f'#text(size: {muted_pt}pt, fill: luma(110))[解：]' + (
                        "\n" + "\n".join(guide_lines) if guide_lines else ""
                    )
                    question.append(
                        f'#v(2pt)\n#rect(width: 100%, height: {h_pt}pt, stroke: 0.45pt + luma(185), radius: 2.5pt, inset: 5pt)[{inner}]'
                    )
                elif line.get("multi_blank_labels"):
                    labels = [str(lb) for lb in line["multi_blank_labels"]]
                    if prof.get("lined_box") and len(labels) >= 2:
                        # Spacious 2-column grid with real writing clearance for multi-blank / experiment answers
                        cells = ", ".join(
                            f'[#text(size: {muted_pt}pt, fill: luma(80))[{_lt(lb, f"{current_q} 填空标签")}　#box(width: 1fr, baseline: 2pt, line(length: 100%, stroke: 0.5pt + luma(135)))]]'
                            for lb in labels
                        )
                        question.append(
                            f'#v(2pt)\n#pad(left: 1.2em, grid(columns: (1fr, 1fr), row-gutter: {max(8, round(blank_gap * 0.9))}pt, column-gutter: 12pt, {cells}))\n#v({max(3, round(blank_gap * 0.45))}pt)'
                        )
                    else:
                        blanks = "　".join(f"{lb} ____________" for lb in labels)
                        question.append(
                            f'#v(1.5pt)\n#text(size: {muted_pt}pt, fill: luma(80))[{_lt("答：" + blanks, f"{current_q} 填空标签")}]\n#v({max(2, round(blank_gap * 0.4))}pt)'
                        )
                elif line.get("fill_blank"):
                    question.append(
                        f'#v({max(1.5, round(blank_gap * 0.35))}pt)\n#pad(left: 1.2em, grid(columns: (auto, 1fr), column-gutter: 4pt, align: bottom, [#text(size: {muted_pt}pt, fill: luma(80))[答：]], [#box(width: 100%, baseline: 2pt, line(length: 100%, stroke: 0.5pt + luma(135)))]))\n#v({max(2.5, round(blank_gap * 0.55))}pt)'
                    )
                elif line.get("svg"):
                    fig_counter += 1
                    fname = f"fig_{fig_counter}.svg"
                    svg_assets[fname] = line["svg"]
                    fig_tier = line.get("figure_tier") or classify_figure_tier(
                        line.get("figure_spec"),
                        line["svg"],
                        line.get("caption", ""),
                    )
                    base_pct = figure_width_pct(fig_tier, layout, line["svg"])
                    width_pct = max(16, int(round(base_pct * float(prof["fig_scale"]))))
                    question.append(f'#align(center)[#image("{fname}", width: {width_pct}%, height: auto)]')
                    if line.get("caption"):
                        question.append(
                            f'#align(center, text(size: {cap_pt}pt, fill: luma(95))[{_lt(line["caption"], f"{current_q} 图注")}]) #parbreak()'
                        )
                elif line.get("muted"):
                    raw_t = str(line["text"])
                    field_lbl = "采分点" if raw_t.startswith("· 采分点") else "解析"
                    question.append(f'#text(size: {muted_pt}pt, fill: luma(75))[{_lt(raw_t, f"{current_q} {field_lbl}")}] #parbreak()')
                elif line.get("bold"):
                    raw_t = str(line["text"])
                    if m_q := re.match(r"^\s*(\d+)\.\s*", raw_t):
                        current_q = f"第 {m_q.group(1)} 题"
                    question.append(f'#text(weight: "bold")[{_lt(raw_t, f"{current_q} 题干")}] #parbreak()')
                else:
                    raw_t = str(line["text"])
                    if m_q := re.match(r"^\s*(\d+)\.\s*", raw_t):
                        current_q = f"第 {m_q.group(1)} 题"
                        field_lbl = "题干"
                    elif raw_t.startswith(("　", " ", "（", "(")):
                        field_lbl = "小问"
                    else:
                        field_lbl = "正文"
                    question.append(f'{_lt(raw_t, f"{current_q} {field_lbl}")} #parbreak()')

        flush_question()
        body_flow = "\n".join(body_lines)
        if is_a3:
            source = setup + f"#columns(2, gutter: {prof['gutter']}mm)[\n" + header_typst + body_flow + "\n]"
        elif is_double:
            source = setup + header_typst + f"#columns(2, gutter: {prof['gutter']}mm)[\n" + body_flow + "\n]"
        else:
            source = setup + header_typst + body_flow
        return source, svg_assets

    export_fallbacks: dict[tuple[str, bool], str] = {}
    verified_math_ok: set[tuple[str, bool]] = set()

    def _probe_math_batch(root: Path, text_pt: float, batch: list[tuple[str, bool]]) -> bool:
        if not batch:
            return True
        snippets: list[str] = []
        for content, is_display in batch:
            tm = latex_to_typst_math(content)
            if not tm:
                continue
            snippets.append(f"[$ {tm} $]" if is_display else f"[${tm}$]")
        if not snippets:
            return True
        probe_src = (
            '#set text(font: ("SimSun", "Songti SC", "STSong", "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC"), '
            f'size: {text_pt}pt, fill: luma(20))\n'
            '#set page(width: 210mm, height: auto, margin: 10mm)\n'
            + "\n".join(snippets)
            + "\n"
        )
        probe_file = root / "_math_probe.typ"
        probe_file.write_text(probe_src, encoding="utf-8")
        try:
            typst.compile(str(probe_file))
            return True
        except typst.TypstError:
            return False

    def _find_failing_math(
        root: Path,
        text_pt: float,
        candidates: list[tuple[str, bool]],
        budget: list[int],
    ) -> list[tuple[str, bool]]:
        if not candidates or budget[0] <= 0:
            return []
        budget[0] -= 1
        if _probe_math_batch(root, text_pt, candidates):
            verified_math_ok.update(candidates)
            return []
        if len(candidates) == 1:
            return candidates
        mid = len(candidates) // 2
        left = _find_failing_math(root, text_pt, candidates[:mid], budget)
        right = _find_failing_math(root, text_pt, candidates[mid:], budget)
        return left + right

    def _compile_source(
        root: Path,
        prof: dict[str, Any],
        source: str,
        svg_assets: dict[str, str],
        collected: dict[tuple[str, bool], list[str]],
    ) -> tuple[bytes, str]:
        for key, locs_list in collected.items():
            content, _is_display = key
            placeholders = _detect_unsubstituted_placeholders(content)
            if placeholders:
                locs = "、".join(locs_list or ["未知位置"])
                raise ValueError(
                    f"{locs} 含疑似未代入模板变量 {'、'.join(placeholders)}（公式片段：{content[:60]}），请教师核对后再导出"
                )
        for fname, content in svg_assets.items():
            target = root / fname
            if not target.exists():
                target.write_text(content, encoding="utf-8")
        main_typ = root / "exam.typ"
        main_typ.write_text(source, encoding="utf-8")
        try:
            return typst.compile(str(main_typ)), source
        except typst.TypstError as orig_exc:
            # Localized per-fragment isolation: NEVER rewrite healthy math fragments or whole lines!
            candidates = [k for k in collected if k not in export_fallbacks and k not in verified_math_ok]
            if not candidates:
                raise
            text_pt = float(prof["text_pt"])
            # Single batch check: if ALL math fragments compile cleanly, this is a non-math layout error.
            if _probe_math_batch(root, text_pt, candidates):
                verified_math_ok.update(candidates)
                raise
            failing = _find_failing_math(root, text_pt, candidates, [96])
            if not failing:
                raise
            for key in failing:
                content, _is_display = key
                locs = "、".join(collected.get(key) or ["未知位置"])
                placeholders = _detect_unsubstituted_placeholders(content)
                if placeholders:
                    raise ValueError(
                        f"{locs} 含疑似未代入模板变量 {'、'.join(placeholders)}（公式片段：{content[:60]}），请教师核对后再导出"
                    ) from orig_exc
                uni = _safe_unicode_fallback(content)
                if uni is None:
                    raise ValueError(
                        f"{locs} 含无法无损排版的公式片段（{content[:60]}），请教师核对后再导出"
                    ) from orig_exc
                export_fallbacks[key] = uni
            # Rebuild via _build_source with ONLY the localized failing fragment(s) degraded; never loop.
            rebuilt_source, rebuilt_assets = _build_source(prof, fallback_map=export_fallbacks, collect=None)
            for fname, content in rebuilt_assets.items():
                target = root / fname
                if not target.exists():
                    target.write_text(content, encoding="utf-8")
            main_typ.write_text(rebuilt_source, encoding="utf-8")
            return typst.compile(str(main_typ)), rebuilt_source

    def _render(root: Path, prof: dict[str, Any]) -> tuple[bytes, str, int, int]:
        collected: dict[tuple[str, bool], list[str]] = {}
        source, svg_assets = _build_source(prof, fallback_map=export_fallbacks, collect=collected)
        pdf_bytes, final_source = _compile_source(root, prof, source, svg_assets, collected)
        pages, fill = _pdf_layout_metrics(pdf_bytes, landscape_two_col=is_a3)
        return pdf_bytes, final_source, pages, fill

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        if is_key:
            last_pdf, last_src = b"", ""
            for idx, prof in enumerate(key_profiles):
                pdf_bytes, final_src, pages, _ = _render(root, prof)
                last_pdf, last_src = pdf_bytes, final_src
                if not is_a3 or idx == len(key_profiles) - 1 or pages <= 2:
                    return last_pdf, last_src
            return last_pdf, last_src

        if is_a3:
            if spacing_mode == "writing":
                # Pick the MOST spacious writing profile that fits comfortably on 1 A3 sheet (<= 2 pages).
                # Whenever the chosen 2-page profile leaves the back face under-utilized (< 58%),
                # progressively expand essay calculation boxes on top of that base profile while keeping <= 2 pages!
                def _balance_a3_writing(
                    base_prof: dict[str, Any],
                    cur_pdf: bytes,
                    cur_src: str,
                    cur_fill: int,
                ) -> tuple[bytes, str]:
                    best_pdf, best_src, best_fill = cur_pdf, cur_src, cur_fill
                    if best_fill >= 60:
                        return best_pdf, best_src
                    base_scale = float(base_prof.get("box_scale", 1.0))
                    base_qa = float(base_prof.get("q_above", 6.0))
                    base_qb = float(base_prof.get("q_below", 9.0))
                    base_bg = float(base_prof.get("blank_gap", 14.0))
                    base_crg = float(base_prof.get("choice_rg", 5.5))

                    # Stage 1: Expand ONLY essay answer boxes first (keeping Page 1 spacing stable
                    # so a boundary essay doesn't tumble onto Page 2 prematurely) + 2-step midpoint
                    # refinement between the last 2-page factor and first 3-page overflow.
                    lo_f, hi_f = 1.0, None
                    for factor in (1.20, 1.45, 1.75, 2.10, 2.50):
                        w_box = {
                            **base_prof,
                            "box_scale": round(base_scale * factor, 3),
                            "max_box": int(min(460, round(240 + (factor - 1.0) * 165))),
                        }
                        pdf_wp, src_wp, p_wp, fill_wp = _render(root, w_box)
                        if p_wp <= 2:
                            lo_f = factor
                            if fill_wp > best_fill:
                                best_pdf, best_src, best_fill = pdf_wp, src_wp, fill_wp
                            if best_fill >= 68:
                                return best_pdf, best_src
                        else:
                            hi_f = factor
                            break
                    if hi_f is not None and best_fill < 66:
                        lo, hi = lo_f, hi_f
                        for _ in range(3):
                            mid = round((lo + hi) / 2.0, 3)
                            if hi - lo < 0.04:
                                break
                            w_mid = {
                                **base_prof,
                                "box_scale": round(base_scale * mid, 3),
                                "max_box": int(min(460, round(240 + (mid - 1.0) * 165))),
                            }
                            pdf_wp, src_wp, p_wp, fill_wp = _render(root, w_mid)
                            if p_wp <= 2:
                                lo = mid
                                if fill_wp > best_fill:
                                    best_pdf, best_src, best_fill = pdf_wp, src_wp, fill_wp
                                if best_fill >= 68:
                                    return best_pdf, best_src
                            else:
                                hi = mid

                    # Stage 2: If Stage 1 still left the back face under-utilized (e.g. Q13 perched
                    # on the edge of Page 1 Col 2 while Q14+Q15 sit in Page 2 Col 3 leaving Col 4 empty),
                    # gently expand Page 1 vertical rhythm with modest essay boxes so one boundary essay
                    # flows cleanly onto Page 2, filling both Page 2 columns naturally within 2 pages!
                    if best_fill < 60:
                        for rhythm, box_mul, cap_pt in (
                            (1.16, 1.00, 260),
                            (1.30, 0.96, 260),
                            (1.44, 0.90, 250),
                            (1.24, 1.18, 300),
                            (1.38, 1.12, 300),
                        ):
                            w_flow = {
                                **base_prof,
                                "q_above": round(base_qa * rhythm, 2),
                                "q_below": round(base_qb * rhythm, 2),
                                "choice_rg": round(base_crg * min(1.35, rhythm), 2),
                                "blank_gap": round(min(22.0, base_bg * rhythm), 1),
                                "box_scale": round(base_scale * box_mul, 3),
                                "max_box": cap_pt,
                            }
                            pdf_wp, src_wp, p_wp, fill_wp = _render(root, w_flow)
                            if p_wp <= 2 and fill_wp > best_fill:
                                best_pdf, best_src, best_fill = pdf_wp, src_wp, fill_wp
                                if best_fill >= 66:
                                    break
                    return best_pdf, best_src

                pdf_w1, src_w1, p_w1, fill_w1 = _render(root, a3_w_profiles[1])
                if p_w1 <= 2:
                    if p_w1 == 1 or fill_w1 < 68:
                        pdf_w0, src_w0, p_w0, fill_w0 = _render(root, a3_w_profiles[0])
                        if p_w0 <= 2:
                            if p_w0 == 2 and fill_w0 < 60:
                                return _balance_a3_writing(a3_w_profiles[0], pdf_w0, src_w0, fill_w0)
                            return pdf_w0, src_w0
                    if p_w1 == 2 and fill_w1 < 60:
                        return _balance_a3_writing(a3_w_profiles[1], pdf_w1, src_w1, fill_w1)
                    return pdf_w1, src_w1
                pdf_w2, src_w2, p_w2, fill_w2 = _render(root, a3_w_profiles[2])
                if p_w2 <= 2:
                    if p_w2 == 2 and fill_w2 < 60:
                        return _balance_a3_writing(a3_w_profiles[2], pdf_w2, src_w2, fill_w2)
                    return pdf_w2, src_w2
                pdf_w3, src_w3, p_w3, fill_w3 = _render(root, a3_w_profiles[3])
                if p_w3 <= 2:
                    if p_w3 == 2 and fill_w3 < 60:
                        return _balance_a3_writing(a3_w_profiles[3], pdf_w3, src_w3, fill_w3)
                    return pdf_w3, src_w3
                return pdf_w1, src_w1
            else:
                # Compact A3: avoid leaving an orphan 1-question back face (fill < 52%)!
                # First try tightening one readable step (C1) to pull a lone trailing question onto page 1;
                # if it genuinely requires 2 pages, redistribute spare room on page 2 to essay boxes!
                pdf_c0, src_c0, p_c0, fill_c0 = _render(root, a3_c_profiles[0])
                if p_c0 == 1:
                    return pdf_c0, src_c0
                if p_c0 == 2:
                    if fill_c0 < 54:
                        pdf_c1, src_c1, p_c1, _ = _render(root, a3_c_profiles[1])
                        if p_c1 == 1:
                            return pdf_c1, src_c1
                        # Still needs 2 pages -> balance page 2 cleanly by giving essays more breathing room
                        best_pdf, best_src, best_fill = pdf_c0, src_c0, fill_c0
                        for b_scale, qa, qb, l_box in (
                            (0.84, 4.4, 6.4, True),
                            (1.08, 5.0, 7.4, True),
                            (1.36, 5.4, 8.0, True),
                        ):
                            c_balanced = {
                                **a3_c_profiles[0],
                                "q_above": qa,
                                "q_below": qb,
                                "box_scale": b_scale,
                                "min_box": 64,
                                "max_box": 340,
                                "lined_box": l_box,
                            }
                            pdf_cb, src_cb, p_cb, fill_cb = _render(root, c_balanced)
                            if p_cb == 2 and fill_cb > best_fill:
                                best_pdf, best_src, best_fill = pdf_cb, src_cb, fill_cb
                                if best_fill >= 64:
                                    break
                        return best_pdf, best_src
                    return pdf_c0, src_c0
                pdf_c1, src_c1, p_c1, _ = _render(root, a3_c_profiles[1])
                if p_c1 <= 2:
                    return pdf_c1, src_c1
                pdf_c2, src_c2, _, _ = _render(root, a3_c_profiles[2])
                return pdf_c2, src_c2

        # A4 single / A4 double: maximize double-sided sheet utilization (even page counts & balanced fill)
        if spacing_mode == "writing":
            pdf_w1, src_w1, p_w1, fill_w1 = _render(root, a4_w_profiles[1])
            if p_w1 == 1:
                if fill_w1 < 72:
                    pdf_w0, src_w0, p_w0, _ = _render(root, a4_w_profiles[0])
                    if p_w0 == 1:
                        return pdf_w0, src_w0
                return pdf_w1, src_w1
            if p_w1 % 2 == 1:
                # Odd page count (e.g. 3 or 5 pages -> blank back side): first see if gentle W2 saves an entire sheet.
                pdf_w2, src_w2, p_w2, _ = _render(root, a4_w_profiles[2])
                if p_w2 <= p_w1 - 1:
                    return pdf_w2, src_w2
                # Otherwise expand writing boxes cleanly with W0 to fill the paired even page (p_w1 + 1)!
                pdf_w0, src_w0, p_w0, _ = _render(root, a4_w_profiles[0])
                if p_w0 <= p_w1 + 1:
                    return pdf_w0, src_w0
                return pdf_w1, src_w1
            # Even page count (2, 4, ...): if final page still has spare room, expand writing boxes within same sheet count!
            if fill_w1 < 74:
                pdf_w0, src_w0, p_w0, _ = _render(root, a4_w_profiles[0])
                if p_w0 == p_w1:
                    return pdf_w0, src_w0
            return pdf_w1, src_w1

        # A4 compact: pull odd trailing pages down to minimum even sheet count without ever over-squeezing pointlessly
        pdf_c0, src_c0, p_c0, fill_c0 = _render(root, a4_c_profiles[0])
        if p_c0 <= 1:
            return pdf_c0, src_c0
        target = (p_c0 - 1) if (p_c0 % 2 == 1) else (p_c0 - 2 if fill_c0 < 32 and p_c0 >= 4 else p_c0)
        if target < p_c0:
            pdf_c1, src_c1, p_c1, _ = _render(root, a4_c_profiles[1])
            if p_c1 <= target:
                return pdf_c1, src_c1
        return pdf_c0, src_c0


def compile_exam_typst_pdf(
    title: str,
    subtitle: str,
    sections: list[dict[str, Any]],
    *,
    exam_tag: str = "标准化测评",
    is_key: bool = False,
    section_names: list[str] | None = None,
    layout: str = "a4_single",
    spacing: str = "writing",
) -> bytes:
    pdf_bytes, _src = _compile_exam_typst_with_source(
        title,
        subtitle,
        sections,
        exam_tag=exam_tag,
        is_key=is_key,
        section_names=section_names,
        layout=layout,
        spacing=spacing,
    )
    return pdf_bytes


# ==================== Word (.docx) Native OMML Math Renderer ====================

def _xml_escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _omml_run(text: str) -> str:
    return f'<m:r><w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr><m:t>{_xml_escape(text)}</m:t></m:r>'


def _latex_to_omml_inner(latex: str) -> str:
    """Convert K12 STEM LaTeX into native Office Math (OMML) XML nodes."""
    s = _normalize_math(latex.strip())
    if cases := _case_rows(s):
        left, rows = cases
        body = "".join(f"<m:e>{_latex_to_omml_inner(row)}</m:e>" for row in rows)
        return (_latex_to_omml_inner(left) + '<m:d><m:dPr><m:begChr m:val="{"/><m:endChr m:val=""/></m:dPr>'
                f'<m:e><m:eqArr>{body}</m:eqArr></m:e></m:d>')
    if not s:
        return ""

    # Replace simple symbols first (keep structural commands \frac, \sqrt, ^, _)
    for cmd in sorted(SYMBOL_MAP, key=len, reverse=True):
        _, uni = SYMBOL_MAP[cmd]
        if cmd.startswith("\\") and cmd[1:].isalpha():
            s = re.sub(re.escape(cmd) + r"(?![A-Za-z])", uni, s)
        else:
            s = s.replace(cmd, uni)

    s = _replace_cmd_1arg(s, r"\text", lambda a: a)
    s = _replace_cmd_1arg(s, r"\mathrm", lambda a: a)
    s = _replace_cmd_1arg(s, r"\mathbb", lambda a: BLACKBOARD_MAP.get(a.strip(), (a, a))[1])

    out: list[str] = []
    i = 0
    n = len(s)
    buf: list[str] = []

    def flush_buf():
        if buf:
            out.append(_omml_run("".join(buf)))
            buf.clear()

    while i < n:
        if s[i] == "\\":
            accent = re.match(r"\\(overrightarrow|vec|bar|overline|xrightarrow)(?![A-Za-z])", s[i:])
            if accent and (arg := _extract_brace_arg(s, i + len(accent[0]))):
                content, i = arg
                flush_buf()
                inner = _latex_to_omml_inner(content)
                if accent[1] == "xrightarrow":
                    out.append(f"<m:limUpp><m:e>{_omml_run('→')}</m:e><m:lim>{inner}</m:lim></m:limUpp>")
                else:
                    mark = "⃗" if accent[1] in ("vec", "overrightarrow") else "̅"
                    out.append(f'<m:acc><m:accPr><m:chr m:val="{mark}"/></m:accPr><m:e>{inner}</m:e></m:acc>')
                continue
        if s.startswith(r"\frac", i) or s.startswith(r"\dfrac", i):
            cmd_len = 5 if s.startswith(r"\frac", i) else 6
            arg1 = _extract_brace_arg(s, i + cmd_len)
            if arg1:
                num, nxt = arg1
                arg2 = _extract_brace_arg(s, nxt)
                if arg2:
                    den, end = arg2
                    flush_buf()
                    out.append(
                        f"<m:f><m:num>{_latex_to_omml_inner(num)}</m:num>"
                        f"<m:den>{_latex_to_omml_inner(den)}</m:den></m:f>"
                    )
                    i = end
                    continue
        if s.startswith(r"\sqrt", i):
            index = re.match(r"\[(\d+)\]", s[i+5:])
            arg1 = _extract_brace_arg(s, i + 5 + (len(index[0]) if index else 0))
            if arg1:
                rad, end = arg1
                flush_buf()
                deg = (f'<m:deg>{_omml_run(index[1])}</m:deg>' if index else
                       '<m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/>')
                out.append(f"<m:rad>{deg}<m:e>{_latex_to_omml_inner(rad)}</m:e></m:rad>")
                i = end
                continue
        if s[i] in ("^", "_") and (buf or out):
            op = s[i]
            arg1 = _extract_brace_arg(s, i + 1)
            if arg1:
                script, end = arg1
                if buf:
                    base_char = buf.pop()
                    flush_buf()
                    base_xml = _omml_run(base_char)
                else:
                    base_xml = out.pop()
                tag = "m:sSup" if op == "^" else "m:sSub"
                sub_tag = "m:sup" if op == "^" else "m:sub"
                out.append(
                    f"<{tag}><m:e>{base_xml}</m:e><{sub_tag}>{_latex_to_omml_inner(script)}</{sub_tag}></{tag}>"
                )
                i = end
                continue
        if s[i] not in ("{", "}"):
            buf.append(s[i])
        i += 1

    flush_buf()
    return "".join(out)


def _word_tokens(text: str):
    """Keep a fill-in equals sign out of OMML. Writer inserts ¿ for a missing operand."""
    for kind, content, display in tokenize_math_text(text):
        if kind == "math" and content.endswith("="):
            expr = content[:-1].rstrip()
            if expr:
                yield kind, expr, display
            yield "text", "=", False
        else:
            yield kind, content, display


def append_math_paragraph(document: Document, text: str, *, bold: bool = False, muted: bool = False, style: str | None = None):
    """Add a paragraph to a python-docx Document, converting inline $...$ into native Word OMML equations."""
    p = document.add_paragraph(style=style) if style else document.add_paragraph()
    for kind, content, _is_display in _word_tokens(text):
        if kind == "text":
            run = p.add_run(content)
            run.bold = bold
            if muted:
                run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
                run.font.size = Pt(9.5)
        else:
            inner = _latex_to_omml_inner(content)
            if inner:
                omath_xml = (
                    f'<m:oMath {nsdecls("m", "w")}>{inner}</m:oMath>'
                )
                try:
                    p._p.append(parse_xml(omath_xml))
                except Exception:
                    run = p.add_run(latex_to_unicode(content))
                    run.italic = True
    return p


def section_notes(items):
    """Recalculate each contiguous group, keeping the original scoring instructions."""
    notes = {}
    start = 0
    while start < len(items):
        first = items[start]
        end = start + 1
        while end < len(items) and items[end].get("section") == first.get("section"):
            end += 1
        if first.get("section"):
            pts = [int(q.get("points") or 5) for q in items[start:end]]
            unit = f"，每小题 {pts[0]} 分" if len(set(pts)) == 1 else ""
            tail = re.sub(r"^本(?:大)?题共[^。]*。", "", first.get("section_note") or "")
            note = f"本题共 {len(pts)} 小题{unit}，共 {sum(pts)} 分。{tail}"
            for idx in range(start, end):
                notes[idx] = note
        start = end
    return notes


def _sealing_header(section):
    # A full-height floating table expands the header in some Word readers.
    # Keep identification editable and draw the vertical seal in the page margin.
    section.header_distance = Mm(6)
    header = section.header
    header.paragraphs[0].paragraph_format.line_spacing = Pt(1)
    width = section.page_width - section.left_margin - section.right_margin
    table = header.add_table(rows=1, cols=1, width=width)
    para = table.cell(0, 0).paragraphs[0]
    para.alignment = 1
    para.paragraph_format.space_after = Pt(0)
    run = para.add_run("密封线内禁止答题　　　姓名 __________　　班级 __________　　准考证号 ______________")
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
    borders = OxmlElement("w:pgBorders")
    borders.set(qn("w:offsetFrom"), "text")
    edge = OxmlElement("w:left")
    for attr, value in (("val", "dashed"), ("sz", "8"), ("space", "16"), ("color", "666666")):
        edge.set(qn("w:" + attr), value)
    borders.append(edge)
    section._sectPr.insert_element_before(borders, "w:cols", "w:docGrid")
    seal = parse_xml(
        f'<w:pict {nsdecls("w")} xmlns:v="urn:schemas-microsoft-com:vml">'
        '<v:rect id="ExamSeal" stroked="f" filled="f" '
        'style="position:absolute;margin-left:16pt;margin-top:150pt;width:22pt;height:535pt;'
        'mso-position-horizontal-relative:page;mso-position-vertical-relative:page;z-index:-1">'
        '<v:textbox inset="0,0,0,0" style="layout-flow:vertical-ideographic">'
        '<w:txbxContent><w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
        '<w:r><w:rPr><w:color w:val="666666"/><w:sz w:val="18"/></w:rPr>'
        '<w:t>密　　封　　线　　内　　请　　勿　　答　　题</w:t>'
        '</w:r></w:p></w:txbxContent></v:textbox></v:rect></w:pict>'
    )
    header.paragraphs[0].add_run()._r.append(seal)


def build_word_docx(
    title: str,
    subtitle: str,
    items: list[dict[str, Any]],
    explanation_fn,
    *,
    show_key: bool = False,
    layout: str = "a4_double",
    exam_tag: str = "标准化测评",
    spacing: str = "writing",
) -> bytes:
    document = Document()
    if layout not in {"a4_single", "a4_double", "a3_double"}:
        raise ValueError("未知 Word 版式")
    spacing_mode = normalize_spacing(spacing)
    compact = spacing_mode == "compact"
    wide = layout == "a3_double"
    columns = 1 if layout == "a4_single" else 2
    page = document.sections[0]
    page.orientation = WD_ORIENT.LANDSCAPE if wide else WD_ORIENT.PORTRAIT
    page.page_width, page.page_height = Mm(420 if wide else 210), Mm(297)
    page.top_margin = page.bottom_margin = Mm(13 if compact else 17)
    page.left_margin, page.right_margin = Mm(19 if compact else 22), Mm(13 if compact else 16)
    margin_sum = (19 + 13) if compact else (22 + 16)
    column_mm = ((420 if wide else 210) - margin_sum - 10 * (columns - 1)) / columns
    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(9.5 if compact else 10.5)
    normal.paragraph_format.space_after = Pt(3 if compact else 5.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    if not show_key:
        _sealing_header(page)
        sec_p = document.add_paragraph()
        r0 = sec_p.add_run("绝密 ★ 启用前")
        r0.bold = True
        r0.font.size = Pt(9.5)
    tag_p = append_math_paragraph(document, exam_tag, muted=True)
    tag_p.alignment = 1
    h = document.add_heading(title + ("（教师解析与评分标准）" if show_key else ""), 0)
    h.alignment = 1
    sub_p = append_math_paragraph(document, subtitle, muted=True)
    sub_p.alignment = 1
    if not show_key:
        append_math_paragraph(
            document,
            "【注意事项】1. 答题前请核对姓名与学生 ID；2. 选择题请在答题卡或括号内规范作答，解答题须写出必要文字说明、方程式与演算步骤。",
            muted=True,
        )

    # Switch the body to a continuous two-column section (title/header remain single-column full width).
    body_sec = document.add_section(WD_SECTION.CONTINUOUS)
    cols = body_sec._sectPr.xpath("./w:cols")[0]
    cols.set(qn("w:num"), str(columns))
    cols.set(qn("w:space"), str(Mm(10).twips))
    notes = section_notes(items)
    current_section = None
    for i, item in enumerate(items, 1):
        sec = item.get("section")
        if sec and sec != current_section:
            current_section = sec
            sec_note = notes[i - 1]
            document.add_heading(f"{sec}", level=2)
            append_math_paragraph(document, sec_note, muted=True)
        score = f"（{item['points']} 分）" if item.get("points") else ""
        tier_label = (
            {"basic": "[基础] ", "medium": "[中档] ", "hard": "[压轴] "}.get(item.get("tier", ""), "")
            if show_key
            else ""
        )
        unit = (
            f"（单位 {item['unit']}）"
            if item.get("kind") and item.get("unit") and str(item["unit"]) not in str(item.get("stem", ""))
            else ""
        )
        kind_tag = (
            "（多项选择）"
            if item.get("question_kind") == "multi_choice"
            else "（实验探究）"
            if show_key and item.get("question_kind") == "experiment"
            else ""
        )
        q_line = f"{i}. {tier_label}{score}{item['stem']}{kind_tag}{unit}"
        para = append_math_paragraph(document, q_line, bold=False)
        para.paragraph_format.keep_with_next = True
        para.paragraph_format.keep_together = True

        if item.get("figure_svg"):
            fig_tier = classify_figure_tier(
                item.get("figure_spec"),
                item["figure_svg"],
                item.get("figure_caption", ""),
            )
            target_mm = figure_width_mm(fig_tier, column_mm, layout, item["figure_svg"])
            png_bytes = svg_to_png_bytes(item["figure_svg"], width_pt=max(200, int(round(target_mm * 3.2))))
            if png_bytes:
                img_p = document.add_paragraph()
                img_p.alignment = 1
                img_p.paragraph_format.keep_with_next = bool(item.get("figure_caption") or item.get("choices"))
                img_p.add_run().add_picture(io.BytesIO(png_bytes), width=Mm(target_mm))
                if item.get("figure_caption"):
                    cap_p = append_math_paragraph(document, item["figure_caption"], muted=True)
                    cap_p.alignment = 1
                    cap_p.paragraph_format.keep_with_next = bool(item.get("choices"))

        sub_qs = item.get("sub_questions") or []
        for sub in sub_qs:
            s_suffix = f"（{sub.get('points', 1)} 分）" if sub.get("points") else ""
            append_math_paragraph(document, f"　{sub.get('label', '')} {sub.get('prompt', '')}{s_suffix}")

        if item.get("choices"):
            tbl = document.add_table(rows=2, cols=2)
            tbl.autofit = False
            for column in tbl.columns:
                column.width = Mm(column_mm / 2)
                for cell in column.cells:
                    cell.width = column.width
            for idx_c, (k, v) in enumerate(zip("ABCD", item["choices"])):
                cell = tbl.cell(idx_c // 2, idx_c % 2)
                cell.text = ""
                cp = cell.paragraphs[0]
                cp.paragraph_format.keep_with_next = idx_c < 2
                cp.paragraph_format.keep_together = True
                cp.paragraph_format.space_after = Pt(3)
                for kind_tok, content_tok, _ in _word_tokens(f"{k}. {v}"):
                    if kind_tok == "text":
                        cp.add_run(content_tok)
                    else:
                        inner = _latex_to_omml_inner(content_tok)
                        if inner:
                            try:
                                cp._p.append(parse_xml(f'<m:oMath {nsdecls("m", "w")}>{inner}</m:oMath>'))
                            except Exception:
                                cp.add_run(latex_to_unicode(content_tok))

        if show_key:
            from app.services.paper_scoring import aligned_rubric_for_display

            append_math_paragraph(document, "【解析】" + explanation_fn(item), muted=True)
            for step in aligned_rubric_for_display(item):
                append_math_paragraph(
                    document,
                    f"采分点：{step['name']}（{step['points']} 分）",
                    muted=True,
                    style="List Bullet",
                )
        elif not item.get("choices") and item.get("kind") == "manual":
            pts = int(item.get("points") or 10)
            n_subs = len(sub_qs)
            blank_lines = (3 if pts < 12 else 4) if compact else (9 if (pts >= 14 or n_subs >= 3) else 7 if (pts >= 10 or n_subs >= 2) else 5)
            document.add_paragraph("解：" + ("\n" * blank_lines))
        elif not item.get("choices") and item.get("kind") == "multi_blank":
            blanks = "　".join(
                f"{sub.get('label', f'({k + 1})')} ____________" for k, sub in enumerate(sub_qs)
            )
            p_mb = document.add_paragraph(f"答：{blanks}")
            p_mb.paragraph_format.space_after = Pt(4 if compact else 10)
        elif not item.get("choices"):
            p_fb = document.add_paragraph("答：________________________________________")
            p_fb.paragraph_format.space_after = Pt(4 if compact else 10)

        # Never print raw URLs below questions on study papers; keep only a clean compact ID for manually inserted items.
        if (
            item.get("external_id")
            and not str(item.get("provider") or "").startswith("open-bank:")
            and item.get("source_note")
        ):
            append_math_paragraph(document, f"题源编号：{item['external_id']}", muted=True)

    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()
