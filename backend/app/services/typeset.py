"""Publication-grade LaTeX math conversion for Typst PDF and Word (.docx) OMML export."""

from __future__ import annotations

import io
import re
import tempfile
from pathlib import Path
from typing import Any

import typst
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


def latex_to_typst_math(latex: str) -> str:
    """Safely convert common K12 STEM LaTeX math into Typst math syntax (no raw code execution)."""
    s = _normalize_math(latex.strip())
    if cases := _case_rows(s):
        left, rows = cases
        parts = [latex_to_typst_math(row).replace(',', '","') for row in rows]
        return latex_to_typst_math(left) + " cases(" + ", ".join(parts) + ")"
    # Disallow Typst directives/hashes inside math to prevent injection
    s = s.replace("#", "").replace("$", "")

    s = re.sub(r"\\sqrt\[(\d+)\]\{([^{}]+)\}", r" root(\1,\2)", s)
    # Separate adjacent commands before replacing them (e.g. \cdot\vec b).
    s = _replace_cmd_1arg(s, r"\xrightarrow", lambda a: f' "—{_typst_escape_str(latex_to_unicode(a))}→" ')
    # Recursively expand \frac, \sqrt, \text, \mathrm, \mathbb, \vec, \overline
    for _ in range(4):
        prev = s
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
    s = re.sub(r"\s+", " ", s).strip()
    return _space_typst_identifiers(s)


def latex_to_unicode(latex: str) -> str:
    """Readable Unicode math fallback when Typst/OMML cannot parse exotic LaTeX."""
    s = _normalize_math(latex.strip())
    if cases := _case_rows(s):
        left, rows = cases
        return latex_to_unicode(left) + "；".join(latex_to_unicode(row) for row in rows)
    s = re.sub(r"\\sqrt\[(\d+)\]\{([^{}]+)\}", lambda m: "∛(" + m[2] + ")" if m[1] == "3"
               else "(" + m[2] + ")^(1/" + m[1] + ")", s)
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


def _line_to_typst(text: str) -> str:
    parts: list[str] = []
    for kind, content, is_display in tokenize_math_text(text):
        if kind == "text":
            parts.append(f'#"{_typst_escape_str(_humanize_plain_math(content))}"')
        else:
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


def compile_exam_typst_pdf(
    title: str,
    subtitle: str,
    sections: list[dict[str, Any]],
    *,
    exam_tag: str = "2025—2026 学年度标准化测评",
    is_key: bool = False,
    section_names: list[str] | None = None,
    layout: str = "a4_single",
) -> bytes:
    """
    Compile an authentic Chinese Zhongkao/Gaokao exam PDF via Typst:
    - layout: a4_single (A4 单栏) | a4_double (A4 双栏) | a3_double (A3 横向双栏骑马钉)
    - Left-margin vertical sealing line (密封线：装订线内不要答题 / 姓名 / 班级 / 准考证号) on student papers
    - Official top header (绝密★启用前 + 考试名称 + 学科大标题 + 满分/时长)
    - Score summary table (题号 | 一 | 二 | 三 | 四 | 总分) + 注意事项 box
    - Aligned 2x2 / 4-column choice grids, crisp vector SVG diagrams, and clean boxed essay answer zones
    - Never prints [基础]/[压轴] tags on student papers
    """
    layout = layout if layout in ("a4_single", "a4_double", "a3_double") else "a4_single"
    is_a3 = layout == "a3_double"
    is_double = layout in ("a4_double", "a3_double")
    sec_nums = ["一", "二", "三", "四"][: max(1, min(4, len(section_names or ["一"])))]
    score_cols = ", ".join(["auto"] * (len(sec_nums) + 2))
    score_hdr = ", ".join([f"[*题号*]"] + [f"[*{c}*]" for c in sec_nums] + ["[*总分*]"])
    score_empty = ", ".join(["[得分]"] + ["[]"] * (len(sec_nums) + 1))

    sealing_bg = (
        '  background: context if counter(page).get().first() == 1 {\n'
        '    place(left + horizon, dx: 0.75cm, rotate(-90deg, reflow: true)[\n'
        '      #text(size: 8.5pt, fill: luma(85))[\n'
        '        姓名：#underline[　　　　　]　　班级：#underline[　　　　]　　准考证号：#underline[　　　　　　]　　\n'
        '      ]\n'
        '    ])\n'
        '    place(left + top, dx: 1.55cm, dy: 1.4cm, line(start: (0pt, 0pt), end: (0pt, 26.8cm), stroke: (paint: luma(110), thickness: 0.7pt, dash: "dashed")))\n'
        '    place(left + horizon, dx: 1.72cm, rotate(-90deg, reflow: true)[\n'
        '      #text(size: 8pt, fill: luma(115))[— — — — 密 — — — — 封 — — — — 线 — — — — 内 — — — — 不 — — — — 要 — — — — 答 — — — — 题 — — — —]\n'
        '    ])\n'
        '  },\n'
        if not is_key
        else ""
    )

    left_margin = "2.65cm" if not is_key else "2.0cm"
    if is_a3:
        left_margin = "2.45cm" if not is_key else "1.8cm"
    notice_block = (
        '#rect(width: 100%, stroke: 0.6pt + luma(150), inset: (x: 8pt, y: 6pt), radius: 2pt)[\n'
        '  #text(size: 8.8pt, fill: luma(55))[\n'
        '    *注意事项：* 1. 答题前，考生务必将姓名、班级及学生 ID 填写在左侧密封线内及答题卡指定位置；'
        '2. 选择题请用 2B 铅笔规范填涂答题卡（或填写选项字母），非选择题请用黑色签字笔在指定区域规范书写推导过程；'
        '3. 严禁在密封线内作答，保持卷面整洁，字迹清晰。\n'
        '  ]\n'
        ']\n'
        f'#align(center, table(columns: ({score_cols}), inset: (x: 10pt, y: 4pt), align: center, stroke: 0.5pt + luma(140), {score_hdr}, {score_empty}))\n'
        '#v(4pt)\n'
        if not is_key
        else '#line(length: 100%, stroke: 0.8pt + luma(150))\n#v(4pt)\n'
    )

    page_geom = (
        'paper: "a3", flipped: true, margin: (top: 1.5cm, bottom: 1.6cm, left: '
        + left_margin
        + ', right: 1.8cm)'
        if is_a3
        else 'paper: "a4", margin: (top: 1.8cm, bottom: 1.9cm, left: '
        + left_margin
        + ', right: 1.8cm)'
    )
    header_typst = (
        f'#set page({page_geom},\n'
        + sealing_bg
        + '  footer: context align(center, text(size: 8.5pt, fill: luma(120))[第 #counter(page).display() 页（共 #counter(page).final().first() 页）]))\n'
        '#set text(font: ("SimSun", "Microsoft YaHei", "Noto Sans CJK SC"), size: 10.5pt, fill: luma(20))\n'
        '#set par(leading: 0.82em, spacing: 0.68em)\n'
        + ('#align(left, text(size: 9pt, weight: "bold", fill: luma(70))[绝密 ★ 启用前])\n' if not is_key else "")
        + f'#align(center, text(size: 11pt, fill: luma(60))[{_line_to_typst(exam_tag)}])\n'
        + f'#align(center, text(size: 16pt, weight: "bold")[{_line_to_typst(title)}])\n'
        + f'#align(center, text(size: 9.5pt, fill: luma(70))[{_line_to_typst(subtitle)}])\n'
        + '#v(2pt)\n'
        + notice_block
    )

    svg_assets: dict[str, str] = {}
    body_lines: list[str] = []
    fig_counter = 0
    for sec in sections:
        if sec.get("heading"):
            body_lines.append(f'#v(6pt)\n#text(size: 11.5pt, weight: "bold")[{_line_to_typst(sec["heading"])}]\n#v(2pt)')
        for line in sec.get("lines", []):
            if line.get("spacer"):
                body_lines.append("#v(5pt)")
            elif line.get("section_header"):
                hdr = _line_to_typst(line["section_header"])
                note = _line_to_typst(line.get("section_note", ""))
                body_lines.append(
                    f'#v(6pt)\n#block(breakable: false)[#text(size: 11.5pt, weight: "bold")[{hdr}]　#text(size: 9.2pt, fill: luma(75))[{note}]]\n#v(2pt)'
                )
            elif line.get("choices"):
                ch_list = line["choices"]
                max_len = max(len(str(c)) for c in ch_list) if ch_list else 10
                cols = "1fr, 1fr, 1fr, 1fr" if max_len <= 14 else "1fr, 1fr"
                cells = ", ".join(f"[{_line_to_typst(c)}]" for c in ch_list)
                body_lines.append(f'#pad(left: 1.2em, grid(columns: ({cols}), row-gutter: 5pt, column-gutter: 10pt, {cells}))')
            elif line.get("answer_box"):
                h_pt = int(line.get("height_pt", 76))
                body_lines.append(
                    f'#rect(width: 100%, height: {h_pt}pt, stroke: 0.45pt + luma(195), radius: 2pt, inset: 6pt)[#text(size: 9.5pt, fill: luma(110))[解：]]'
                )
            elif line.get("svg"):
                fig_counter += 1
                fname = f"fig_{fig_counter}.svg"
                svg_assets[fname] = line["svg"]
                body_lines.append(f'#align(center)[#image("{fname}", width: 50%)]')
                if line.get("caption"):
                    body_lines.append(
                        f'#align(center, text(size: 8.5pt, fill: luma(95))[{_line_to_typst(line["caption"])}]) #parbreak()'
                    )
            elif line.get("muted"):
                body_lines.append(f'#text(size: 9.5pt, fill: luma(75))[{_line_to_typst(line["text"])}] #parbreak()')
            elif line.get("bold"):
                body_lines.append(f'#text(weight: "bold")[{_line_to_typst(line["text"])}] #parbreak()')
            else:
                body_lines.append(f'{_line_to_typst(line["text"])} #parbreak()')

    body_flow = "\n".join(body_lines)
    if is_double:
        gutter = "1.4cm" if is_a3 else "1.0cm"
        # Header spans the full page width; body flows in two balanced columns below.
        source = header_typst + f"\n#columns(2, gutter: {gutter})[\n{body_flow}\n]"
    else:
        source = header_typst + "\n" + body_flow
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for fname, content in svg_assets.items():
            (root / fname).write_text(content, encoding="utf-8")
        main_typ = root / "exam.typ"
        main_typ.write_text(source, encoding="utf-8")
        try:
            return typst.compile(str(main_typ))
        except Exception:
            fallback_lines: list[str] = [
                '#set page(paper: "a4", margin: 2cm)',
                '#set text(font: ("Microsoft YaHei", "Noto Sans CJK SC", "SimSun"), size: 10.5pt)',
                f'#align(center, text(size: 15pt, weight: "bold")[#"{_typst_escape_str(latex_to_unicode(title))}"])',
                f'#align(center)[#"{_typst_escape_str(latex_to_unicode(subtitle))}"]',
                '#line(length: 100%, stroke: 0.5pt + luma(180))',
            ]
            fb_fig = 0
            for sec in sections:
                if sec.get("heading"):
                    fallback_lines.append(
                        f'#text(weight: "bold")[#"{_typst_escape_str(latex_to_unicode(sec["heading"]))}"] #parbreak()'
                    )
                for line in sec.get("lines", []):
                    if line.get("spacer"):
                        fallback_lines.append("#v(6pt)")
                    elif line.get("svg"):
                        fb_fig += 1
                        fname = f"fig_{fb_fig}.svg"
                        if fname in svg_assets:
                            fallback_lines.append(f'#align(center)[#image("{fname}", width: 54%)]')
                    else:
                        clean = "".join(
                            latex_to_unicode(c) if k == "math" else c
                            for k, c, _ in tokenize_math_text(line.get("text", ""))
                        )
                        fallback_lines.append(f'#"{_typst_escape_str(clean)}" #parbreak()')
            fb_typ = root / "fallback.typ"
            fb_typ.write_text("\n".join(fallback_lines), encoding="utf-8")
            return typst.compile(str(fb_typ))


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
    exam_tag: str = "2025—2026 学年度标准化测评",
) -> bytes:
    document = Document()
    if layout not in {"a4_single", "a4_double", "a3_double"}:
        raise ValueError("未知 Word 版式")
    wide = layout == "a3_double"
    columns = 1 if layout == "a4_single" else 2
    page = document.sections[0]
    page.orientation = WD_ORIENT.LANDSCAPE if wide else WD_ORIENT.PORTRAIT
    page.page_width, page.page_height = Mm(420 if wide else 210), Mm(297)
    page.top_margin = page.bottom_margin = Mm(18)
    page.left_margin, page.right_margin = Mm(22), Mm(16)
    column_mm = ((420 if wide else 210) - 38 - 10 * (columns - 1)) / columns
    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10.5)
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
            png_bytes = svg_to_png_bytes(item["figure_svg"])
            if png_bytes:
                img_p = document.add_paragraph()
                img_p.alignment = 1
                img_p.paragraph_format.keep_with_next = bool(item.get("figure_caption") or item.get("choices"))
                img_p.add_run().add_picture(io.BytesIO(png_bytes), width=Mm(min(90, column_mm - 3)))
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
            append_math_paragraph(document, "【解析】" + explanation_fn(item), muted=True)
            for step in item.get("rubric", []):
                append_math_paragraph(
                    document,
                    f"采分点：{step['name']}（{step['points']} 分）",
                    muted=True,
                    style="List Bullet",
                )
        elif not item.get("choices") and item.get("kind") == "manual":
            document.add_paragraph("解：\n\n\n\n")
        elif not item.get("choices") and item.get("kind") == "multi_blank":
            blanks = "　".join(
                f"{sub.get('label', f'({k + 1})')} ____________" for k, sub in enumerate(sub_qs)
            )
            document.add_paragraph(f"答：{blanks}")
        elif not item.get("choices"):
            document.add_paragraph("答：________________________________________")

        if item.get("source_note") and item.get("external_id"):
            append_math_paragraph(document, item["source_note"], muted=True)

    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()
