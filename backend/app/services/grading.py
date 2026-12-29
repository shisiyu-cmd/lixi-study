"""Local checks for teacher-authored items. Never execute text supplied in a paper."""

import ast
import math
import re
import unicodedata
from collections import Counter
from typing import Literal

import sympy as sp
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.variants import _normalize_unit_str, diagnose_numeric_error, equal, value, units

ELEMENTS = set(
    (
        "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As "
        "Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho "
        "Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No "
        "Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og"
    ).split()
)


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def polynomial(raw):
    # Polynomials in a single variable (x, t, n, a, ...), with rational coefficients. Keep degree bounded.
    expr = (
        normalized(raw.replace("²", "^2").replace("³", "^3"))
        .replace("−", "-")
        .replace("－", "-")
        .replace("×", "*")
        .replace("·", "*")
        .replace("^", "**")
    )
    expr = re.sub(r"^(?:y|f\s*\(\s*[a-zA-Z]\s*\))\s*=\s*", "", expr.strip())
    var_names = sorted(set(re.findall(r"[a-zA-Z]", expr)))
    if len(var_names) > 1:
        raise ValueError
    var_name = var_names[0] if var_names else "x"
    expr = re.sub(rf"(?<=[0-9)])(?=[{var_name}(])|(?<={var_name})(?=\()", "*", expr)
    if not re.fullmatch(rf"[\d{var_name}+\-*/(). ]{{1,120}}", expr):
        raise ValueError
    tree = ast.parse(expr, mode="eval")
    if len(list(ast.walk(tree))) > 60:
        raise ValueError
    # Canonicalize variable symbol to 'x' so polynomial equivalence works for any single variable (t, n, x, ...)
    sym = sp.Symbol(var_name)

    def visit(t):
        if isinstance(t, ast.Name) and t.id == var_name:
            return sp.Poly(sym, sym, domain="QQ")
        if isinstance(t, ast.Constant) and type(t.value) in (float, int) and abs(t.value) < 1e10:
            return sp.Poly(sp.Rational(str(t.value)), sym, domain="QQ")
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.USub):
            return -visit(t.operand)
        if isinstance(t, ast.BinOp):
            a = visit(t.left)
            if isinstance(t.op, ast.Pow):
                if (
                    isinstance(t.right, ast.Constant)
                    and type(t.right.value) is int
                    and 1 <= t.right.value <= 8
                    and a.degree() * t.right.value <= 8
                ):
                    return a**t.right.value
                raise ValueError
            b = visit(t.right)
            if isinstance(t.op, ast.Add):
                return a + b
            if isinstance(t.op, ast.Sub):
                return a - b
            if isinstance(t.op, ast.Mult) and a.degree() + b.degree() <= 8:
                return a * b
            if isinstance(t.op, ast.Div) and b.degree() == 0:
                return a.quo_ground(b.LC())
        raise ValueError

    return visit(tree.body)


def _interval_endpoint(raw: str) -> sp.Expr:
    t = raw.strip()
    if t in ("-∞", "-oo", "-\\infty", "-inf"):
        return -sp.oo
    if t in ("+∞", "∞", "+oo", "oo", "+\\infty", "\\infty", "+inf", "inf"):
        return sp.oo
    v = value(t)
    if not v.is_real:
        raise ValueError
    return v


def _parse_single_interval(piece: str) -> tuple[sp.Interval, str | None]:
    s = piece.strip()
    # Bracketed interval: [a, b], (a, +∞), (-∞, b], etc.
    m = re.fullmatch(r"([\[(])([^,]+),([^,]+)([\])])", s)
    if m:
        left, a_s, b_s, right = m.groups()
        lo, hi = _interval_endpoint(a_s), _interval_endpoint(b_s)
        if lo >= hi:
            raise ValueError
        left_closed = left == "["
        right_closed = right == "]"
        if (lo == -sp.oo and left_closed) or (hi == sp.oo and right_closed):
            raise ValueError
        return sp.Interval(lo, hi, left_open=not left_closed, right_open=not right_closed), None

    # Double inequality: a <= x < b (any single variable letter)
    m = re.fullmatch(r"([^<>]+)(<=?)([a-zA-Z])(<=?)([^<>]+)", s)
    if m:
        a_s, op1, var_name, op2, b_s = m.groups()
        lo, hi = _interval_endpoint(a_s), _interval_endpoint(b_s)
        if lo >= hi:
            raise ValueError
        return sp.Interval(lo, hi, left_open=(op1 == "<"), right_open=(op2 == "<")), var_name

    # Reversed double inequality: b > x >= a
    m = re.fullmatch(r"([^<>]+)(>=?)([a-zA-Z])(>=?)([^<>]+)", s)
    if m:
        b_s, op1, var_name, op2, a_s = m.groups()
        lo, hi = _interval_endpoint(a_s), _interval_endpoint(b_s)
        if lo >= hi:
            raise ValueError
        return sp.Interval(lo, hi, left_open=(op2 == ">"), right_open=(op1 == ">")), var_name

    # Single-sided inequality: x >= a, x > a, x <= b, x < b
    m = re.fullmatch(r"([a-zA-Z])(>=|<=|>|<)([^<>]+)", s)
    if m:
        var_name, op, bound_s = m.groups()
        val = _interval_endpoint(bound_s)
        if val in (-sp.oo, sp.oo):
            raise ValueError
        if op == ">=":
            return sp.Interval(val, sp.oo, left_open=False, right_open=True), var_name
        if op == ">":
            return sp.Interval(val, sp.oo, left_open=True, right_open=True), var_name
        if op == "<=":
            return sp.Interval(-sp.oo, val, left_open=True, right_open=False), var_name
        return sp.Interval(-sp.oo, val, left_open=True, right_open=True), var_name

    # Reversed single-sided inequality: a <= x, b > x
    m = re.fullmatch(r"([^<>]+)(>=|<=|>|<)([a-zA-Z])", s)
    if m:
        bound_s, op, var_name = m.groups()
        val = _interval_endpoint(bound_s)
        if val in (-sp.oo, sp.oo):
            raise ValueError
        if op == "<=":
            return sp.Interval(val, sp.oo, left_open=False, right_open=True), var_name
        if op == "<":
            return sp.Interval(val, sp.oo, left_open=True, right_open=True), var_name
        if op == ">=":
            return sp.Interval(-sp.oo, val, left_open=True, right_open=False), var_name
        return sp.Interval(-sp.oo, val, left_open=True, right_open=True), var_name

    raise ValueError


def interval(raw):
    """Parse finite, unbounded (±∞), inequality, set-builder, and union real intervals into a SymPy Set."""
    pre = normalized(str(raw or "")).strip().strip("$")
    # Convert word-delimited English 'or' to union BEFORE stripping spaces (so 'x<=1 or x>=3' stays intact!)
    pre = re.sub(r"(?i)\s+or\s+", "∪", pre)
    s = (
        pre.replace(" ", "")
        .replace("≤", "<=")
        .replace("≥", ">=")
        .replace("⩽", "<=")
        .replace("⩾", ">=")
        .replace("−", "-")
        .replace("－", "-")
        .replace("，", ",")
        .replace("（", "(")
        .replace("）", ")")
        .replace("［", "[")
        .replace("］", "]")
        .replace(r"\leqslant", "<=")
        .replace(r"\geqslant", ">=")
        .replace(r"\leq", "<=")
        .replace(r"\geq", ">=")
        .replace(r"\le", "<=")
        .replace(r"\ge", ">=")
        .replace(r"\cup", "∪")
    )
    # Replace \in with ∈ ONLY as a whole command (never corrupt \infty into ∈fty!)
    s = re.sub(r"\\in(?![a-zA-Z])", "∈", s)
    s = s.replace(r"\mathbb{R}", "R")
    if not s:
        raise ValueError
    bound_var: str | None = None
    # Strip set-builder wrapper like '{x|1<=x<3}' or '{a|a>=2}' while binding the declared variable
    m_set = re.fullmatch(r"\{([a-zA-Z])[|:](.+)\}", s)
    if m_set:
        bound_var = m_set.group(1)
        s = m_set.group(2)
    # Strip membership prefix like 'x∈[1,3)' or 'a∈(-∞,0)∪(2,+∞)' or 'x∈R'
    m_mem = re.fullmatch(r"([a-zA-Z])∈(.+)", s)
    if m_mem:
        if bound_var and m_mem.group(1) != bound_var:
            raise ValueError
        bound_var = m_mem.group(1)
        s = m_mem.group(2)
    if s in ("R", "全体实数"):
        return sp.Interval(-sp.oo, sp.oo, left_open=True, right_open=True)
    # Support comma-separated or ASCII-U union of bracketed intervals like '(-∞,0),(2,+∞)' or '(-oo,0)U(2,+oo)'
    s = re.sub(r"([\]\)])\s*(?:,|[Uu])\s*([\[\(])", r"\1∪\2", s)
    # Split union strictly — reject trailing/leading/empty union operands like '[1,3)∪'
    raw_parts = re.split(r"(?:∪|或)", s)
    if not raw_parts or len(raw_parts) > 6 or any(not p for p in raw_parts):
        raise ValueError
    parsed_pairs = [_parse_single_interval(p) for p in raw_parts]
    vars_used = {v for _, v in parsed_pairs if v is not None}
    if len(vars_used) > 1:
        raise ValueError("区间不等式不可混用多个不同自变量")
    if bound_var is not None and vars_used and vars_used != {bound_var}:
        raise ValueError("集合代表元素与不等式自变量不一致")
    parsed = [iv for iv, _ in parsed_pairs]
    return parsed[0] if len(parsed) == 1 else sp.Union(*parsed)


def _composition_single(formula: str) -> Counter:
    # Ignore organic covalent bond markers '-' / '=' / '≡' inside structural formulas like CH2=CH2, CH3-CH3
    clean = formula.replace("-", "").replace("=", "").replace("≡", "")
    tokens = re.findall(r"[A-Z][a-z]?|\d+|[()]", clean)
    if "".join(tokens) != clean or not tokens:
        raise ValueError
    stack = [Counter()]
    for i, t in enumerate(tokens):
        if t.isdigit():
            if i == 0 or tokens[i - 1] == "(" or not 1 <= int(t) <= 999:
                raise ValueError
            continue
        count = int(tokens[i + 1]) if i + 1 < len(tokens) and tokens[i + 1].isdigit() else 1
        if t == "(":
            if len(stack) >= 5:
                raise ValueError
            stack.append(Counter())
        elif t == ")":
            if len(stack) < 2 or not stack[-1]:
                raise ValueError
            for element, n in stack.pop().items():
                stack[-1][element] += n * count
        elif t in ELEMENTS:
            stack[-1][t] += count
        else:
            raise ValueError
    if len(stack) != 1:
        raise ValueError
    return stack[0]


def composition(formula):
    """Count element stoichiometry, supporting hydrates (e.g., CuSO4·5H2O) and organic bonds (CH2=CH2)."""
    if "·" in formula or "⋅" in formula:
        parts = re.split(r"[·⋅]", formula)
        if not all(parts):
            raise ValueError
        total = Counter()
        for part in parts:
            m = re.fullmatch(r"(\d{0,3})(.+)", part)
            if not m:
                raise ValueError
            mult = int(m.group(1) or 1)
            for el, cnt in _composition_single(m.group(2)).items():
                total[el] += cnt * mult
        return total
    return _composition_single(formula)


_SUBSCRIPT_TRANS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_SUPERSCRIPT_ION_RE = re.compile(r"([²³⁴])?([⁺⁻])")
_COMMON_BARE_MULTICHARGE_RE = re.compile(
    r"^(Ca|Fe|Cu|Mg|Zn|Ba|Al|Cr|Mn|Pb|Sn|Hg|Ni|Co|O|S|N|CO3|SO4|SO3|PO4|Cr2O7|CrO4|S2O3|C2O4)([234])([+-])$"
)


def _normalize_chem_term(term: str) -> str:
    # Strip benign gas/precipitate arrows and physical state / concentration tags (s)/(l)/(g)/(aq)/(浓)/(稀)
    t = term.rstrip("↑↓")
    t = re.sub(r"\((?:s|l|g|aq|浓|稀)\)$", "", t)
    t = t.rstrip("↑↓")
    # Convert LaTeX subscripts like H_{2} or H_2 -> H2
    t = re.sub(r"_\{(\d{1,3})\}", r"\1", t)
    t = re.sub(r"_(\d{1,3})", r"\1", t)
    # Convert Unicode subscripts (H₂O -> H2O)
    t = t.translate(_SUBSCRIPT_TRANS)
    # Convert Unicode superscripts (Ca²⁺ -> Ca^2+, OH⁻ -> OH^-)
    sup_map = {"²": "2", "³": "3", "⁴": "4", "⁺": "+", "⁻": "-"}
    t = _SUPERSCRIPT_ION_RE.sub(
        lambda m: f"^{sup_map.get(m.group(1), '')}{sup_map[m.group(2)]}",
        t,
    )
    # Convert LaTeX brace charge notation (Ca^{2+} -> Ca^2+, OH^{-} -> OH^-)
    t = re.sub(r"\^\{(\d{0,2}[+-])\}", r"^\1", t)
    # Convert bare polyatomic/monoatomic charges without caret (e.g., Ca2+ -> Ca^2+, SO42- -> SO4^2-)
    if "^" not in t and t.endswith(("+", "-")):
        coeff_m = re.match(r"^(\d{0,3})(.*)$", t)
        if coeff_m:
            coeff, rest = coeff_m.groups()
            multi_m = _COMMON_BARE_MULTICHARGE_RE.fullmatch(rest)
            if multi_m:
                t = f"{coeff}{multi_m.group(1)}^{multi_m.group(2)}{multi_m.group(3)}"
            else:
                # Single unit charge like H+, Na+, NH4+, OH-, Cl-, NO3-
                t = f"{coeff}{rest[:-1]}^{rest[-1]}"
    return t


_PLUS_SENTINEL = "\uE000"


_REACTION_ARROW_RE = re.compile(
    r"\s*(?:"
    r"\\xrightarrow(?:\[[^\]]*\])?\{(?P<cond_tex1>[^{}]*)\}|"
    r"\\xlongequal(?:\[[^\]]*\])?\{(?P<cond_tex2>[^{}]*)\}|"
    r"--(?P<cond_dash>[^->\n+]{1,18})-->|"
    r"=(?P<cond_eq>[^=\n+]{1,18})=|"
    r"===|==|-->|->|→|⇌|⇄|<=>"
    r")\s*"
)


def _normalize_reaction_condition(raw_cond: str) -> str:
    """Normalize reaction condition / catalyst annotations while preserving distinct chemicals (e.g. MnO2 vs NaCl)."""
    c = normalized(str(raw_cond or "")).strip()
    if not c:
        return ""
    c = c.translate(_SUBSCRIPT_TRANS)
    c = re.sub(r"\\(?:text|mathrm|ce)\{([^{}]+)\}", r"\1", c)
    c = re.sub(r"_\{(\d{1,3})\}", r"\1", c)
    c = re.sub(r"_(\d{1,3})", r"\1", c)
    c = re.sub(r"[\s,，、·]+", "", c)
    aliases = {
        "△": "加热",
        "Δ": "加热",
        "加热": "加热",
        "二氧化锰": "mno2",
        "mno2": "mno2",
        "点燃": "点燃",
        "高温": "高温",
        "通电": "通电",
        "光照": "光照",
        "常温": "常温",
        "催化剂": "催化剂",
    }
    return aliases.get(c.lower(), aliases.get(c, c.lower()))


def _canonical_formula_key(formula: str) -> str:
    # Composition alone loses connectivity (ethanol and dimethyl ether are C2H6O).
    # Accept molecular shorthand only for these unambiguous textbook species.
    condensed = formula.replace("-", "")
    return {
        "CH2=CH2": "C2H4", "CH3CH3": "C2H6", "CH≡CH": "C2H2",
        "HOCH2CH3": "CH3CH2OH", "C2H5OH": "CH3CH2OH",
    }.get(condensed, condensed)


def reaction_with_condition(raw) -> tuple[dict, str]:
    # Supports Ca^2+, Ca^{2+}, Ca2+, Ca²⁺, OH-, OH^-, ->, →, ⇌, =, ===, conditions (=点燃=, =MnO2=, --△-->),
    # LaTeX \text{}/\mathrm{}, state symbols (s)/(l)/(g)/(aq), hydrates (CuSO4·5H2O), organic bonds, and trailing ↑/↓.
    # Strictly preserves exact stoichiometric ratios AND extracts any reaction condition / catalyst for verification.
    s = normalized(raw).replace("−", "-")
    # Strip surrounding LaTeX text/math wrappers WITHOUT leaving dangling closing braces '}'
    s = s.strip("$")
    for _ in range(4):
        prev = s
        s = re.sub(r"\\(?:text|mathrm|ce)\{([^{}]+)\}", r"\1", s)
        if s == prev:
            break
    # Split into LHS and RHS using explicit arrow / condition first (preserves organic '=' double bonds!)
    cond_raw = ""
    m_arr = _REACTION_ARROW_RE.search(s)
    if m_arr:
        cond_raw = (
            m_arr.group("cond_tex1")
            or m_arr.group("cond_tex2")
            or m_arr.group("cond_dash")
            or m_arr.group("cond_eq")
            or ""
        )
        sides = [s[: m_arr.start()], s[m_arr.end() :]]
    else:
        sides = s.split("=")
    if len(sides) != 2 or not sides[0].strip() or not sides[1].strip():
        raise ValueError
    lhs_raw, rhs_raw = sides[0].replace(" ", ""), sides[1].replace(" ", "")
    if len(lhs_raw) + len(rhs_raw) > 280:
        raise ValueError

    species, balance = Counter(), Counter()
    for side, part in enumerate((lhs_raw, rhs_raw)):
        # Protect explicit + inside charges using a non-element sentinel before splitting on '+'
        part = re.sub(r"\^(\{?\d{0,2})\+(\}?)", rf"^\1{_PLUS_SENTINEL}\2", part)
        part = re.sub(r"(?<=[A-Za-z0-9)])\+(?=\+|$)", _PLUS_SENTINEL, part)
        part = re.sub(
            r"([²³⁴]?)⁺",
            lambda m: f"^{ {'²': '2', '³': '3', '⁴': '4'}.get(m.group(1), '') }{_PLUS_SENTINEL}",
            part,
        )
        for raw_term in part.split("+"):
            term = raw_term.replace(_PLUS_SENTINEL, "+")
            term = _normalize_chem_term(term)
            term = re.sub(r"\^(\d{0,2})\+", rf"^\1{_PLUS_SENTINEL}", term)
            match = re.fullmatch(
                rf"(\d{{0,3}})([A-Za-z0-9()·⋅\-=≡]+)(?:\^(\d{{0,2}})({_PLUS_SENTINEL}|-))?",
                term,
            )
            if not match:
                raise ValueError
            coeff, formula, charge, sign = match.groups()
            n = int(coeff or 1)
            z = int(charge or 1) * (1 if sign == _PLUS_SENTINEL else -1) if sign else 0
            if not n or (sign and not z):
                raise ValueError
            elements = composition(formula)
            species[(side, _canonical_formula_key(formula), z)] += n
            factor = n if not side else -n
            for symbol, count in elements.items():
                balance[symbol] += count * factor
            balance["charge"] += factor * z
    if any(balance.values()):
        raise ValueError("原子数或总电荷不守恒")
    return dict(species), _normalize_reaction_condition(cond_raw)


def reaction(raw):
    return reaction_with_condition(raw)[0]


_SAFE_FUNCS = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "sqrt": sp.sqrt,
    "ln": sp.log,
    "log": lambda x: sp.log(x, 10),
    "exp": sp.exp,
    "abs": sp.Abs,
    "Abs": sp.Abs,
}
_SAFE_CONSTS = {"pi": sp.pi, "e": sp.E}
_LATEX_SYMBOL_SUBS = (
    (r"\left", ""),
    (r"\right", ""),
    (r"\cdot", "*"),
    (r"\times", "*"),
    (r"\div", "/"),
    (r"\sin", "sin"),
    (r"\cos", "cos"),
    (r"\tan", "tan"),
    (r"\ln", "ln"),
    (r"\log", "log"),
    (r"\exp", "exp"),
    (r"\pi", "pi"),
    ("π", "pi"),
    (r"\theta", "theta"),
    ("θ", "theta"),
    (r"\alpha", "alpha"),
    ("α", "alpha"),
    (r"\beta", "beta"),
    ("β", "beta"),
    (r"\omega", "omega"),
    ("ω", "omega"),
    (r"\lambda", "lambda_"),
    ("λ", "lambda_"),
    (r"\mu", "mu"),
    ("μ", "mu"),
    (r"\rho", "rho"),
    ("ρ", "rho"),
    (r"\Delta", "Delta"),
    ("Δ", "Delta"),
)


def _split_implicit_identifier(token: str, known_symbols: set[str] | None) -> str:
    """Split adjacent physics/math variables like 'ma' -> 'm*a' or 'v0t' -> 'v0*t' using known symbols."""
    if not known_symbols or token in _SAFE_FUNCS or token in _SAFE_CONSTS or token in known_symbols:
        return token
    ordered = sorted(known_symbols | set(_SAFE_CONSTS), key=len, reverse=True)
    parts: list[str] = []
    i = 0
    while i < len(token):
        matched = None
        for sym in ordered:
            if sym and token.startswith(sym, i):
                matched = sym
                break
        if matched is None:
            return token
        parts.append(matched)
        i += len(matched)
    return "*".join(parts) if len(parts) > 1 else token


def parse_symbolic_expr(
    raw: str, known_symbols: set[str] | None = None, *, denominators: set[sp.Expr] | None = None
) -> sp.Expr:
    """
    STACK-inspired safe multi-variable symbolic expression parser (strict AST, zero eval/sympify).
    Supports physics & math formulas like F=ma, v0t + 1/2at^2, \\sin(\\pi/6), \\sqrt{2gh}, |x|, ln(x).
    """
    expr = normalized(str(raw or "").strip().strip("$").replace("²", "^2").replace("³", "^3"))
    expr = expr.replace("−", "-").replace("–", "-").replace("×", "*").replace("·", "*").replace("⋅", "*").replace("÷", "/")
    for src, dst in _LATEX_SYMBOL_SUBS:
        expr = expr.replace(src, dst)
    for _ in range(6):
        prev = expr
        expr = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", expr)
        expr = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", expr)
        if expr == prev:
            break
    expr = re.sub(r"√\(([^()]+)\)", r"sqrt(\1)", expr)
    expr = re.sub(r"√([A-Za-z0-9_]+)", r"sqrt(\1)", expr)
    expr = re.sub(r"\|([^|]+)\|", r"abs(\1)", expr)
    # Normalize subscripted LaTeX symbols like v_{0} -> v0, v_0 -> v0
    expr = re.sub(r"([A-Za-z])_\{([A-Za-z0-9]+)\}", r"\1\2", expr)
    expr = re.sub(r"([A-Za-z])_([0-9]+)", r"\1\2", expr)
    expr = re.sub(r"\^\{([^{}]+)\}", r"**(\1)", expr)
    expr = expr.replace("^", "**")
    # Handle LaTeX trig powers like sin**2 x or cos**2(x) -> (sin(x))**2
    expr = re.sub(r"\b(sin|cos|tan)\*\*(\d+)\s*\(([^()]+)\)", r"(\1(\3))**\2", expr)
    expr = re.sub(r"\b(sin|cos|tan)\*\*(\d+)\s+([A-Za-z0-9_]+)", r"(\1(\3))**\2", expr)
    # Handle function call without parens like sin x or sqrt x when followed by space
    expr = re.sub(r"\b(sin|cos|tan|sqrt|ln|log|exp)\s+([A-Za-z0-9_]+)", r"\1(\2)", expr)
    # Handle implicit multiplication: 2x -> 2*x, 2(x+1) -> 2*(x+1), )x -> )*x, )( -> )*(, 2pisqrt(...) -> 2*pi*sqrt(...), v0 t -> v0*t
    expr = re.sub(r"(?<=[0-9)])(?=[A-Za-z(])", "*", expr)
    expr = re.sub(r"\bpi(?=(?:sqrt|sin|cos|tan|ln|log|exp|abs|[A-Za-z0-9(]))", "pi*", expr)
    expr = re.sub(r"(?<=[A-Za-z0-9_)])\s+(?=[A-Za-z(])", "*", expr)
    if known_symbols:
        expr = re.sub(
            r"\b[A-Za-z][A-Za-z0-9_]{1,12}\b",
            lambda m: _split_implicit_identifier(m.group(0), known_symbols),
            expr,
        )
    if not expr or len(expr) > 180 or not re.fullmatch(r"[A-Za-z0-9_+\-*/(). ]+", expr):
        raise ValueError("不支持的公式字符")
    tree = ast.parse(expr, mode="eval")
    if len(list(ast.walk(tree))) > 90:
        raise ValueError("公式过长")

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float) and abs(node.value) < 1e12:
            return sp.Rational(str(node.value))
        if isinstance(node, ast.Name):
            if node.id in _SAFE_CONSTS:
                return _SAFE_CONSTS[node.id]
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,8}", node.id):
                return sp.Symbol(node.id, real=True)
            raise ValueError
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            v = visit(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
            if len(node.args) != 1:
                raise ValueError
            return _SAFE_FUNCS[node.func.id](visit(node.args[0]))
        if isinstance(node, ast.BinOp):
            l, r = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return l + r
            if isinstance(node.op, ast.Sub):
                return l - r
            if isinstance(node.op, ast.Mult):
                return l * r
            if isinstance(node.op, ast.Div):
                if r == 0:
                    raise ValueError
                if denominators is not None and r.free_symbols and r.is_zero is not False:
                    denominators.add(r)
                return l / r
            if isinstance(node.op, ast.Pow):
                if r.is_number and abs(float(r.evalf())) <= 8:
                    if denominators is not None and r.is_negative and l.free_symbols and l.is_zero is not False:
                        denominators.add(l)
                    return l**r
                raise ValueError
        raise ValueError

    return visit(tree.body)


def symbolic_formula(
    raw: str, known_symbols: set[str] | None = None, *, denominators: set[sp.Expr] | None = None
) -> sp.Expr:
    """Parse either an algebraic expression or an equation LHS = RHS (normalized to LHS - RHS)."""
    parts = [p.strip() for p in str(raw or "").split("=")]
    if len(parts) == 1:
        return sp.simplify(parse_symbolic_expr(parts[0], known_symbols=known_symbols, denominators=denominators))
    if len(parts) == 2 and parts[0] and parts[1]:
        return sp.simplify(
            parse_symbolic_expr(parts[0], known_symbols=known_symbols, denominators=denominators)
            - parse_symbolic_expr(parts[1], known_symbols=known_symbols, denominators=denominators)
        )
    raise ValueError("公式等号格式有误")


def _proportional(lhs: sp.Expr, rhs: sp.Expr) -> bool:
    if rhs == 0:
        return lhs == 0
    factor = sp.cancel(lhs / rhs)
    return bool(factor.is_number and factor.is_finite and factor.is_zero is False)


def _identical_real_roots(a: sp.Expr, b: sp.Expr, x: sp.Symbol) -> bool | None:
    """Compare both directions, ignoring multiplicity but never ignoring an extra real root."""
    if not a.is_polynomial(x) or not b.is_polynomial(x):
        return None
    if max(sp.degree(a, x), sp.degree(b, x)) > 12:
        return None
    pa, pb = sp.Poly(a, x), sp.Poly(b, x)
    if not (pa.domain.is_ZZ or pa.domain.is_QQ) or not (pb.domain.is_ZZ or pb.domain.is_QQ):
        return None
    pa, pb = pa.sqf_part(), pb.sqf_part()
    common = pa.gcd(pb)
    return all(poly.exquo(common).count_roots(-sp.oo, sp.oo) == 0 for poly in (pa, pb))


_PHYS_POS_PREFIXES = {"m", "t", "R", "V", "g", "h", "r", "L", "C", "T", "I", "U", "n"}


def _is_positive_physics_denom(expr: sp.Expr, common_syms: set[sp.Symbol]) -> bool:
    """Allow clearing strictly positive physical denominators (m, t, R, R1, R2, R1+R2, R*R1*R2, etc.) in physics formulas."""
    if expr.is_number:
        return True
    if not expr.free_symbols or not expr.free_symbols.issubset(common_syms):
        return False
    # Every symbol in denominator must be a positive physical magnitude (single letter or indexed like R1/R2/m1)
    if not all(
        (sym.name in _PHYS_POS_PREFIXES or (len(sym.name) >= 2 and sym.name[0] in _PHYS_POS_PREFIXES and sym.name[1:].isdigit()))
        for sym in expr.free_symbols
    ):
        return False
    # Only allow monomials or positive-coefficient sums/products (never R1 - R2 which can be zero!)
    expanded = sp.expand(expr)
    terms = expanded.as_ordered_terms() if expanded.is_Add else [expanded]
    for term in terms:
        coeff = term.as_coeff_Mul()[0]
        if not (coeff.is_number and float(coeff.evalf()) > 0):
            return False
    return True


def _compare_formula(student_raw: str, key_raw: str, *, physics: bool = True) -> bool | None:
    if ("=" in student_raw) != ("=" in key_raw):
        return False
    key_denominators: set[sp.Expr] = set()
    student_denominators: set[sp.Expr] = set()
    k = symbolic_formula(key_raw, denominators=key_denominators)
    s = symbolic_formula(student_raw, {sym.name for sym in k.free_symbols}, denominators=student_denominators)
    common_syms = k.free_symbols & s.free_symbols
    # Cancellation during simplification must not silently restore excluded roots.
    for d in student_denominators ^ key_denominators:
        if not (physics and _is_positive_physics_denom(d, common_syms)):
            return None
    if sp.simplify(s - k) == 0:
        return True
    if "=" not in key_raw:
        return False
    if _proportional(s, k):
        return True
    if not s.free_symbols or not k.free_symbols or s.free_symbols != k.free_symbols:
        return False
    if len(k.free_symbols) == 1:
        return _identical_real_roots(s, k, next(iter(k.free_symbols)))
    if physics:
        # Only strip a strictly positive physical denominator, never an arbitrary variable multiplier.
        sn, sd = sp.fraction(sp.together(s))
        kn, kd = sp.fraction(sp.together(k))
        if all(_is_positive_physics_denom(d, common_syms) for d in (sd, kd)) and _proportional(sn, kn):
            return True
        # For a speed expressed as a principal square root, compare the
        # *entire* squared equation. This convention never applies to x in math.
        for radical, squared in ((s, k), (k, s)):
            for v in radical.free_symbols:
                if v.name != "v" or radical.coeff(v) not in (-1, 1):
                    continue
                rhs = sp.simplify(v - radical / radical.coeff(v))
                square = sp.simplify(rhs**2)
                if (not rhs.has(v) and square.is_polynomial()
                        and sp.simplify(rhs - sp.sqrt(square)) == 0
                        and _proportional(squared, v**2 - square)):
                    return True
    if s.is_polynomial() and k.is_polynomial():
        return False
    return None


def formula_equal(student_raw: str, key_raw: str) -> bool:
    return _compare_formula(student_raw, key_raw) is True


CHECKS = {"polynomial": polynomial, "interval": interval, "reaction": reaction, "formula": symbolic_formula}

_MULTI_SEPS = re.compile(r"(?:\|\||\r?\n|；|;)")


def split_multi_answer(raw, count: int) -> list[str] | None:
    """Split a composite answer into per-blank parts. Accepts JSON array, '||', newline, '；' or ';'."""
    text = (raw or "").strip()
    if count <= 0:
        return []
    if not text:
        return [""] * count
    if text.startswith("["):
        try:
            import json

            arr = json.loads(text)
            if isinstance(arr, list) and len(arr) == count:
                return [str(x).strip() for x in arr]
        except Exception:
            pass
    parts = [p.strip() for p in _MULTI_SEPS.split(text)]
    if len(parts) == count:
        return parts
    # Fallback for common Chinese/English comma-separated blanks (only when not an interval containing '[' or '(')
    if "[" not in text and "(" not in text and "（" not in text:
        comma_parts = [p.strip() for p in re.split(r"[，,]", text)]
        if len(comma_parts) == count and all(comma_parts):
            return comma_parts
    return None


def _norm_choice_letters(raw: str) -> str:
    cleaned = normalized(raw).upper()
    # Strip benign Chinese choice phrasing/punctuation wrappers while keeping invalid symbols (e.g. 'A或B') detectable
    cleaned = re.sub(
        r"^(?:(?:参考)?答案(?:是|为|选)?|选项(?:是|为)?|故选|应选|当选|选择|全选|选填|选|为|是)[:：\s]*",
        "",
        cleaned,
    )
    cleaned = re.sub(r"[\s,，、;；.。()（）\[\]【】和与及]+", "", cleaned)
    return "".join(sorted(set(cleaned)))


_DIRECTION_TOKENS: tuple[tuple[str, str], ...] = (
    ("垂直纸面向里", "垂直纸面向里"),
    ("垂直纸面向外", "垂直纸面向外"),
    ("水平向右", "向右"),
    ("水平向左", "向左"),
    ("竖直向上", "向上"),
    ("竖直向下", "向下"),
    ("沿斜面向上", "沿斜面向上"),
    ("沿斜面向下", "沿斜面向下"),
    ("顺时针", "顺时针"),
    ("逆时针", "逆时针"),
    ("向右", "向右"),
    ("向左", "向左"),
    ("向上", "向上"),
    ("向下", "向下"),
    ("向东", "向东"),
    ("向西", "向西"),
    ("向北", "向北"),
    ("向南", "向南"),
)


def _extract_direction(text: str) -> str | None:
    s = str(text or "")
    for pat, canon in _DIRECTION_TOKENS:
        if pat in s:
            return canon
    return None


def _extract_expected_direction(key: str, stem: str, item: dict | None = None) -> str | None:
    if isinstance(item, dict):
        for field in ("expected_direction", "direction"):
            if item.get(field):
                d = _extract_direction(str(item[field]))
                if d:
                    return d
    d = _extract_direction(key)
    if d:
        return d
    # Extract direction only from explicit answer declarations in stem (never from sign-convention prefix '取向右为正')
    m = re.search(r"(?:标准答案|参考答案|答案(?:为|是)?)\s*[:：]?\s*([^。；\n]{1,36})", str(stem or ""))
    if m:
        return _extract_direction(m.group(1))
    return None


def _stem_requires_direction(stem: str, item: dict | None = None) -> bool:
    if isinstance(item, dict) and "require_direction" in item and item["require_direction"] is not None:
        return bool(item["require_direction"])
    s = str(stem or "")
    # Explicit waiver / scalar-only phrasing always disables mandatory direction check
    if re.search(
        r"(?:不(?:需要|必|用|要求|须)(?:写出?|注明|标明|说明|填写)?方向|无需(?:写出?|注明|标明|说明)?方向|只求大小|仅求大小|不考虑方向|忽略方向)",
        s,
    ):
        return False
    # Strip scalar component modifiers like '水平方向的分力大小' so '方向' modifying an axis isn't misread as asking for direction
    s_clean = re.sub(
        r"(?:水平|竖直|垂直|切线|法线|径向|沿[^，。；\n]{0,4}|[xyzXYZ]轴?)方向(?:上)?的[^，。；\n]{0,8}大小",
        "",
        s,
    )
    return bool(
        re.search(
            r"(?:大小[和与及、]方向|方向[和与及、]大小|(?:指出|写出|说明|标明|判断|确定|给出|回答|求)(?:其|它的|该力的|合力的|物体的|电流的|磁场的|速度的|加速度的|力的|运动|受力)?方向(?![的之][^，。；\n]{0,6}大小))",
            s_clean,
        )
    )


def _stem_requires_reaction_condition(stem: str, item: dict | None = None) -> bool:
    if isinstance(item, dict) and "require_condition" in item and item["require_condition"] is not None:
        return bool(item["require_condition"])
    s = str(stem or "")
    return bool(
        re.search(
            r"(?:标注|注明|标明|标出|写出|写明|包含|带上|保留|附带|不可省|必须)[^。；\n]{0,14}(?:条件|催化剂|加热|高温|点燃|通电)",
            s,
        )
    )


def _norm_text_answer(raw: str) -> str:
    s = normalized(str(raw or ""))
    s = s.replace("（", "(").replace("）", ")").replace("，", ",").replace("、", ",").replace("；", ";")
    s = re.sub(r"\s*([,;:/=+-])\s*", r"\1", s)
    s = s.rstrip("。.")
    return s


def evaluate_multi_choice(
    answer: str,
    key: str,
    max_points: float | None = None,
    partial_credit: bool = True,
    scoring_mode: str = "proportional",
) -> dict:
    """
    新高考真多选题判定：
    - 完全选对得满分；
    - 少选且所选均为正确项（正确答案的非空真子集）按比例得部分分（proportional）或固定半半分（half_if_partial，适用物理多选）；
    - 含任一错选得 0 分；空答不得分。
    返回 {correct, ratio, score, error, error_type, selected, key}。
    """
    key_norm = _norm_choice_letters(str(key or ""))
    raw = normalized(str(answer or "")).upper()
    letters = _norm_choice_letters(raw)
    if not raw or not letters:
        return {
            "correct": False,
            "ratio": 0.0,
            "score": 0.0,
            "error": "未作答",
            "error_type": "未作答/时间不足",
            "selected": "",
            "key": key_norm,
        }
    if not key_norm or any(ch not in "ABCD" for ch in letters):
        return {
            "correct": False,
            "ratio": 0.0,
            "score": 0.0,
            "error": "答案格式有误（仅可填写 A-D）",
            "error_type": "作答格式不规范",
            "selected": letters,
            "key": key_norm,
        }
    if letters == key_norm:
        return {
            "correct": True,
            "ratio": 1.0,
            "score": float(max_points) if max_points is not None else 1.0,
            "error": None,
            "error_type": None,
            "selected": letters,
            "key": key_norm,
        }
    subset = set(letters) <= set(key_norm)
    if subset and partial_credit:
        if scoring_mode == "half_if_partial":
            ratio = 0.5
            score = round(float(max_points) * 0.5, 1) if max_points is not None else 0.5
        elif max_points is not None:
            score = round(float(max_points) * len(letters) / len(key_norm), 1)
            ratio = score / float(max_points) if max_points else 0.0
        else:
            ratio = len(letters) / len(key_norm)
            score = round(ratio, 2)
        return {
            "correct": False,
            "ratio": ratio,
            "score": score,
            "error": f"部分正确：少选得 {score:g} 分（漏选 {''.join(sorted(set(key_norm) - set(letters)))}）",
            "error_type": "多选漏选/条件遗漏",
            "selected": letters,
            "key": key_norm,
        }
    if set(letters) <= set(key_norm):
        return {
            "correct": False,
            "ratio": 0.0,
            "score": 0.0,
            "error": "少选不得分",
            "error_type": "多选漏选/条件遗漏",
            "selected": letters,
            "key": key_norm,
        }
    wrong = "".join(sorted(set(letters) - set(key_norm)))
    return {
        "correct": False,
        "ratio": 0.0,
        "score": 0.0,
        "error": f"有错选 {wrong}，不得分",
        "error_type": "概念理解偏差",
        "selected": letters,
        "key": key_norm,
    }


def _sub_probe(sub: dict, *, parent_subject: str | None = None) -> dict:
    kind = sub.get("kind") or sub.get("answer_kind") or "text"
    if kind == "choice" and not sub.get("choices"):
        kind = "choice"
    raw_key = sub["answer"] if ("answer" in sub and sub["answer"] is not None) else sub.get("key", "")
    probe = {
        "kind": kind,
        "key": str(raw_key),
        "unit": str(sub.get("unit", "")),
        "stem": str(sub.get("prompt") or sub.get("stem") or ""),
        "choices": sub.get("choices") or [],
        "question_kind": sub.get("question_kind"),
        "subject": sub.get("subject") if sub.get("subject") is not None else parent_subject,
    }
    for field in (
        "require_direction",
        "expected_direction",
        "direction",
        "require_condition",
        "rel_tol",
        "abs_tol",
    ):
        if field in sub and sub[field] is not None:
            probe[field] = sub[field]
    return probe


def evaluate_multi_blank(item: dict, answer: str, max_points: float | None = None) -> dict:
    """一题多空复合填空/实验探究：按空拆解逐空调用统一的单题判分规则，并按分值汇总。"""
    subs = item.get("sub_questions") or []
    n = len(subs)
    if n == 0:
        return {"correct": False, "ratio": 0.0, "score": 0.0, "error": "题目缺少子空", "error_type": "作答格式不规范", "details": []}
    parts = split_multi_answer(answer, n)
    if parts is None:
        return {
            "correct": False,
            "ratio": 0.0,
            "score": 0.0,
            "error": f"请按 {n} 个空依次作答（用 || 或换行分隔）",
            "error_type": "作答格式不规范",
            "details": [],
        }
    raw_total = sum(float(s.get("points", 1) or 1) for s in subs) or 1.0
    target_total = float(max_points) if max_points is not None else float(
        item.get("points") or raw_total
    )
    factor = target_total / raw_total
    parent_stem = str(item.get("stem") or "")
    parent_asks_dir = _stem_requires_direction(parent_stem, item)
    parent_asks_cond = _stem_requires_reaction_condition(parent_stem, item)
    sub_handles_dir = any(
        ("require_direction" in s) or _stem_requires_direction(str(s.get("prompt") or s.get("stem") or ""), s)
        for s in subs
    )
    sub_handles_cond = any(
        ("require_condition" in s) or _stem_requires_reaction_condition(str(s.get("prompt") or s.get("stem") or ""), s)
        for s in subs
    )
    num_indices = [
        idx for idx, s in enumerate(subs) if (s.get("kind") or s.get("answer_kind") or "text") == "number"
    ]
    rxn_indices = [
        idx for idx, s in enumerate(subs) if (s.get("kind") or s.get("answer_kind") or "text") == "reaction"
    ]
    bind_dir_idx = num_indices[0] if (parent_asks_dir and not sub_handles_dir and len(num_indices) == 1) else None
    ambiguous_dir = bool(parent_asks_dir and not sub_handles_dir and len(num_indices) > 1)
    bind_cond_idx = rxn_indices[0] if (parent_asks_cond and not sub_handles_cond and len(rxn_indices) == 1) else None
    ambiguous_cond = bool(parent_asks_cond and not sub_handles_cond and len(rxn_indices) > 1)

    details = []
    earned = 0.0
    all_ok = True
    sub_err_types: Counter = Counter()
    for idx, (sub, part) in enumerate(zip(subs, parts)):
        sub_points = float(sub.get("points", 1) or 1) * factor
        probe = _sub_probe(sub, parent_subject=item.get("subject"))
        if idx == bind_dir_idx:
            probe["require_direction"] = True
            for df in ("expected_direction", "direction"):
                if df not in probe and item.get(df):
                    probe[df] = item[df]
        if idx == bind_cond_idx:
            probe["require_condition"] = True
        ok, err, err_type = _evaluate_single_detailed(probe, part)
        sub_needs_review = err_type == "待阅卷"
        if not sub_needs_review and ok and (
            (ambiguous_dir and idx in num_indices) or (ambiguous_cond and idx in rxn_indices)
        ):
            ok = False
            sub_needs_review = True
            err = "总题干含方向或条件要求但未绑定到具体子空，请教师复核"
            err_type = "待阅卷"
        s_score = sub_points if ok else 0.0
        earned += s_score
        if not ok:
            all_ok = False
            if err_type:
                sub_err_types[err_type] += 1
        expected_val = sub["answer"] if ("answer" in sub and sub["answer"] is not None) else sub.get("key", "")
        details.append(
            {
                "label": sub.get("label", ""),
                "prompt": sub.get("prompt", ""),
                "status": "pending" if sub_needs_review else ("hit" if ok else "miss"),
                "score": round(s_score, 2),
                "max_score": round(sub_points, 2),
                "expected": str(expected_val),
                "answer": part,
                "error": err or None,
                "error_type": err_type,
                "needs_review": sub_needs_review,
            }
        )
    earned = round(min(earned, target_total), 2)
    ratio = earned / target_total if target_total else 0.0
    hit_count = sum(1 for d in details if d["status"] == "hit")
    miss_labels = [d["label"] or str(i + 1) for i, d in enumerate(details) if d["status"] == "miss"]
    pending_labels = [d["label"] or str(i + 1) for i, d in enumerate(details) if d["status"] == "pending"]
    is_exp = item.get("kind") == "experiment" or item.get("question_kind") == "experiment"
    top_err_type = None
    if not all_ok:
        top_err_type = sub_err_types.most_common(1)[0][0] if sub_err_types else (
            "实验数据与误差分析偏差" if is_exp else "概念理解偏差"
        )
    err_parts = []
    if miss_labels:
        err_parts.append(f"未得分：{'、'.join(miss_labels)}")
    if pending_labels:
        err_parts.append(f"待复核：{'、'.join(pending_labels)}")
    return {
        "correct": all_ok,
        "ratio": ratio,
        "score": earned,
        "error": None if all_ok else f"答对 {hit_count}/{n} 空（{'；'.join(err_parts)}）",
        "error_type": top_err_type,
        "needs_review": bool(sub_err_types.get("待阅卷")),
        "details": details,
    }


def _evaluate_single_detailed(item: dict, answer: str) -> tuple[bool, str | None, str | None]:
    kind = item.get("kind") or ("choice" if item.get("choices") else "number")
    a = (answer or "").strip()
    if not a:
        return False, "未作答", "未作答/时间不足"
    try:
        if kind == "choice":
            letters = _norm_choice_letters(a)
            expected_letter = _norm_choice_letters(str(item["key"]))
            ok = bool(letters) and letters == expected_letter
            if ok:
                return True, None, None
            if any(ch not in "ABCD" for ch in letters):
                return False, "答案格式有误（仅可填写 A-D）", "作答格式不规范"
            stem = str(item.get("stem") or "")
            err_cat = "计算失误" if any(k in stem for k in ("求", "计算", "解得", "多少", "等于")) else "概念理解偏差"
            return False, "答案不符", err_cat
        if kind == "number":
            rel_tol = float(item.get("rel_tol") or 0.0)
            abs_tol = float(item.get("abs_tol") or 0.0)
            ok = equal(a, item["key"], item.get("unit", ""), rel_tol=rel_tol, abs_tol=abs_tol)
            if ok:
                stem_str = str(item.get("stem") or "")
                stu_dir = _extract_direction(a)
                exp_dir = _extract_expected_direction(str(item.get("key") or ""), stem_str, item)
                asks_dir = _stem_requires_direction(stem_str, item)
                if asks_dir:
                    if exp_dir:
                        if stu_dir is None:
                            return False, f"缺少方向说明（应注明{exp_dir}）", "符号错误"
                        if stu_dir != exp_dir:
                            return False, f"方向错误（应为{exp_dir}，作答为{stu_dir}）", "符号错误"
                    else:
                        if stu_dir is None:
                            return False, "缺少方向说明（题干明确要求作答方向）", "符号错误"
                        return False, "题干考查矢量方向但未设结构化方向键，请教师复核", "待阅卷"
                elif exp_dir and stu_dir and stu_dir != exp_dir:
                    return False, f"方向错误（应为{exp_dir}，作答为{stu_dir}）", "符号错误"
                return True, None, None
            err_type, err_msg = diagnose_numeric_error(a, item["key"], item.get("unit", ""))
            return False, err_msg, err_type
        if kind == "text":
            ok = _norm_text_answer(a) in [_norm_text_answer(s) for s in str(item["key"]).split("|")]
            return ok, (None if ok else "答案不符"), (None if ok else "概念理解偏差")
        if kind == "formula":
            ok = _compare_formula(a, item["key"], physics=item.get("subject") in (None, "physics"))
            if ok is None:
                return False, "无法验证公式的定义域与全部解，等待教师复核", "待阅卷"
            return ok, (None if ok else "公式与标准表达式不等价"), (None if ok else "公式/定律误用")
        if kind == "interval":
            sa = interval(a)
            sk = interval(item["key"])
            if sa == sk:
                return True, None, None
            if (
                isinstance(sa, sp.Interval)
                and isinstance(sk, sp.Interval)
                and sa.start == sk.start
                and sa.end == sk.end
            ):
                return False, "区间端点开闭（含端/不含端）有误", "边界条件/区间端点遗漏"
            return False, "区间范围不符", "分类讨论/范围求解偏差"
        if kind == "polynomial":
            ok = polynomial(a) == polynomial(item["key"])
            return ok, (None if ok else "多项式化简或系数有误"), (None if ok else "代数变形与计算失误")
        if kind == "reaction":
            a_spec, a_cond = reaction_with_condition(a)
            k_spec, k_cond = reaction_with_condition(item["key"])
            if a_spec != k_spec:
                return False, "反应物、生成物或计量数不符", "化学用语/配平错误"
            if k_cond and a_cond and a_cond != k_cond:
                return False, f"反应条件或催化剂标注有误（应为 {k_cond}，作答为 {a_cond}）", "化学用语/配平错误"
            stem_str = str(item.get("stem") or "")
            req_cond = _stem_requires_reaction_condition(stem_str, item)
            if req_cond:
                if k_cond and not a_cond:
                    return False, f"漏标反应条件或催化剂（应标注 {k_cond}）", "化学用语/配平错误"
                if not k_cond:
                    if not a_cond:
                        return False, "漏标反应条件或催化剂（题干明确要求注明条件）", "化学用语/配平错误"
                    return False, "题干要求核验反应条件但标准答案未设结构化条件，请教师复核", "待阅卷"
            return True, None, None
        return False, "等待老师按步骤评分", "待阅卷"
    except ValueError as exc:
        msg = str(exc)
        if kind == "reaction":
            return False, msg or "化学方程式格式或守恒条件不符", "化学用语/配平错误"
        if kind == "formula":
            return False, msg or "公式书写格式无法解析", "公式/定律误用"
        if kind == "interval":
            return False, "区间书写格式不规范（如 [1,3) 或 1<=x<3）", "边界条件/区间端点遗漏"
        return False, "书写格式或守恒条件不符", "作答格式不规范"
    except (SyntaxError, TypeError, ArithmeticError, sp.PolynomialError):
        return False, "书写格式或守恒条件不符", "作答格式不规范"


def _evaluate_single(item: dict, answer: str) -> tuple[bool, str | None]:
    ok, err, _err_type = _evaluate_single_detailed(item, answer)
    return ok, err


def _prep_open_expr(raw: str) -> str:
    s = (raw or "").strip().strip("$").replace("−", "-").replace("×", "*").replace("·", "*")
    s = re.sub(r"^(?:f\s*\(\s*[a-zA-Z]\s*\)|y)\s*=\s*", "", s)
    # Keep natural log 'ln(' intact (parse_symbolic_expr maps ln -> sp.log and log -> log10!)
    s = re.sub(r"\\ln\s*\(", "ln(", s)
    s = re.sub(r"\|([^|]+)\|", r"abs(\1)", s)
    s = re.sub(r"(?<![a-zA-Z0-9_])e\s*\^\s*\(([^)]+)\)", r"exp(\1)", s)
    s = re.sub(r"(?<![a-zA-Z0-9_])e\s*\^\s*([a-zA-Z0-9_]+)", r"exp(\1)", s)
    return s


def evaluate_open_constraint(item: dict, answer: str, max_points: float | None = None) -> dict:
    """开放性试题 SymPy 约束满足自动判分（零 eval）：支持多合法解（如满足单调性/奇偶性/定点条件的任意初等函数）。"""
    constraints = item.get("open_constraints") or {}
    pts = float(max_points) if max_points is not None else float(item.get("points") or 5)
    raw = (answer or "").strip()
    if not raw:
        return {"correct": False, "ratio": 0.0, "score": 0.0, "error": "未作答", "error_type": "未作答/时间不足"}
    var_name = str(constraints.get("var") or "x")
    x = sp.Symbol(var_name, real=True)
    try:
        denominators: set[sp.Expr] = set()
        expr = parse_symbolic_expr(_prep_open_expr(raw), denominators=denominators)
    except Exception:
        return {
            "correct": False,
            "ratio": 0.0,
            "score": 0.0,
            "error": "表达式格式无法解析（如 x+1、2*x^2+1、exp(x)、ln(x)、|x|）",
            "error_type": "作答格式不规范",
        }

    checks: list[tuple[str, bool]] = []
    if expr.free_symbols - {x}:
        return {"correct": False, "ratio": 0, "score": 0, "error": "只能使用指定自变量", "error_type": "作答格式不规范"}
    # Persisted items from earlier builds lacked explicit degree/domain metadata.
    stem = str(item.get("stem") or "")
    degree = constraints.get("degree")
    if degree is None:
        if "过焦点" in stem and "一次表达式" in stem:
            degree = 1
        elif "二次函数" in stem and "对称" in stem:
            degree = 2
    if degree is not None:
        checks.append((f"{degree} 次函数", bool(expr.is_polynomial(x) and sp.degree(expr, x) == degree)))

    # 1. Point value constraints f(x0) == y0
    for pt in constraints.get("point_values") or []:
        x0, y0 = float(pt[0]), float(pt[1])
        try:
            v = complex(expr.subs(x, x0).evalf())
            ok = abs(v.imag) < 1e-6 and abs(v.real - y0) < 1e-4
        except Exception:
            ok = False
        checks.append((f"定点 f({x0:g})={y0:g}", ok))

    # A handful of sample values cannot prove parity or monotonicity.
    unknown = bool(set(constraints) - {
        "degree", "var", "point_values", "real_domain", "parity",
        "strictly_increasing_on", "strictly_decreasing_on",
    })
    try:
        parity = constraints.get("parity")
        all_reals = constraints.get("real_domain") or r"\mathbb{R}" in stem
        # Keep domain restrictions from the entered expression even when SymPy
        # simplifies a quotient, e.g. x*(x-1)/(x-1) at x=1.
        for den in denominators:
            if all_reals:
                zeros = sp.solveset(den, x, domain=sp.S.Reals)
                if zeros.is_empty is None:
                    unknown = True
                elif not zeros.is_empty:
                    checks.append(("原式分母非零", False))
            else:
                unknown = True
        if all_reals:
            full = sp.calculus.util.continuous_domain(expr, x, sp.S.Reals)
            checks.append(("全实数定义域", full == sp.S.Reals))
        if parity in ("even", "odd"):
            residual = sp.simplify(expr.subs(x, -x) - (expr if parity == "even" else -expr))
            checks.append(("函数奇偶性", residual == 0))
        elif parity:
            unknown = True
        for name, sign, label in (
            ("strictly_increasing_on", 1, "严格单调递增"),
            ("strictly_decreasing_on", -1, "严格单调递减"),
        ):
            bounds = constraints.get(name)
            if bounds is None:
                continue
            if bounds == "real" or (all_reals and "对任意" in stem):
                domain = sp.S.Reals
            elif bounds == "positive" or ("二次函数" in stem and "x>0" in stem):
                domain = sp.Interval.open(0, sp.oo)
            else:
                domain = sp.Interval(*(sp.Rational(str(v)) for v in bounds))
            if sp.calculus.util.continuous_domain(expr, x, domain) != domain:
                checks.append((label, False))
                continue
            # Simplify piecewise/Abs expressions on strictly positive or negative domains before differentiating
            eff_expr = expr
            if domain.inf is not None and domain.inf >= 0:
                eff_expr = sp.refine(expr, sp.Q.positive(x))
            elif domain.sup is not None and domain.sup <= 0:
                eff_expr = sp.refine(expr, sp.Q.negative(x))
            derivative = sign * sp.diff(eff_expr, x)
            if derivative == 0:
                checks.append((label, False))
            elif derivative.is_positive:
                checks.append((label, True))
            elif derivative.is_polynomial(x) or derivative.is_rational_function(x):
                # Nonconstant rational functions cannot be flat on a subinterval.
                bad = sp.solve_univariate_inequality(derivative < 0, x, relational=False, domain=domain)
                checks.append((label, bad == sp.S.EmptySet))
            else:
                unknown = True
    except (TypeError, ValueError, NotImplementedError, ArithmeticError, sp.PolynomialError):
        unknown = True
    if unknown or not checks:
        return {
            "correct": False, "ratio": 0, "score": 0, "needs_review": True,
            "error": "题目约束无法完整验证，等待老师复核", "error_type": "待阅卷",
        }
    passed = [name for name, ok in checks if ok]
    failed = [name for name, ok in checks if not ok]
    ratio = len(passed) / len(checks)
    all_ok = len(failed) == 0
    return {
        "correct": all_ok,
        "ratio": ratio,
        "score": round(pts * ratio, 2),
        "error": None if all_ok else f"未满足约束：{'、'.join(failed)}",
        "error_type": None if all_ok else "函数性质/条件约束未满足",
    }


def evaluate_score(
    item: dict,
    answer: str,
    max_points: float | None = None,
    subject: str | None = None,
) -> dict:
    """统一评分入口：返回 correct/ratio/score/error/error_type 与逐空 details；支持多选部分分、多空逐空判分与开放约束判分。"""
    kind = item.get("kind", "choice" if item.get("choices") else "number")
    qk = item.get("question_kind") or ""
    if kind == "open_constraint" or item.get("open_constraints"):
        return evaluate_open_constraint(item, answer, max_points=max_points)
    if qk == "multi_choice" or (
        kind == "choice" and len(_norm_choice_letters(str(item.get("key", "")))) > 1
    ):
        scoring_mode = item.get("scoring_mode") or ("half_if_partial" if subject == "physics" else "proportional")
        return evaluate_multi_choice(
            answer,
            str(item.get("key", "")),
            max_points=max_points if max_points is not None else item.get("points"),
            partial_credit=bool(item.get("partial_credit", True)),
            scoring_mode=scoring_mode,
        )
    if kind in ("multi_blank", "experiment") or qk in ("multi_blank", "experiment"):
        return evaluate_multi_blank(dict(item, subject=subject or item.get("subject")), answer, max_points=max_points)
    if not (answer or "").strip():
        return {"correct": False, "ratio": 0.0, "score": 0.0, "error": "未作答", "error_type": "未作答/时间不足"}
    ok, err, err_type = _evaluate_single_detailed(dict(item, subject=subject or item.get("subject")), answer)
    pts = float(max_points) if max_points is not None else float(item.get("points") or 1)
    return {
        "correct": ok,
        "ratio": 1.0 if ok else 0.0,
        "score": pts if ok else 0.0,
        "error": err,
        "error_type": err_type,
        "needs_review": err_type == "待阅卷",
    }


def evaluate(item, answer):
    res = evaluate_score(item, answer)
    return res["correct"], res.get("error")


class Step(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    points: int = Field(ge=1, le=100)


class Item(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    kind: Literal[
        "number", "choice", "text", "polynomial", "interval", "reaction", "formula", "manual", "multi_blank"
    ]
    question_kind: str | None = None
    node: int
    stem: str = Field(min_length=1, max_length=2400)
    points: int = Field(ge=1, le=100)
    choices: list[str] = Field(default_factory=list, max_length=4)
    unit: str = Field(default="", max_length=16)
    key: str = Field(default="", max_length=240)
    solution: str = Field(default="", max_length=2000)
    rubric: list[Step] = Field(default_factory=list, max_length=10)
    partial_credit: bool = False
    sub_questions: list[dict] = Field(default_factory=list)
    competency_tags: list[str] = Field(default_factory=list)
    difficulty_p: float | None = Field(default=None, ge=0, le=1)
    figure_spec: dict | None = None

    @model_validator(mode="after")
    def validate_key(self):
        if self.kind == "manual":
            if not self.rubric or sum(s.points for s in self.rubric) != self.points:
                raise ValueError("采分点合计必须等于本题分值")
        elif self.kind == "multi_blank":
            if not self.sub_questions:
                raise ValueError("多选题空题需要至少一个子空")
        elif self.question_kind == "multi_choice":
            self.key = _norm_choice_letters(self.key)
            self.partial_credit = True
            if (
                len(self.key) < 2
                or len(set(self.key)) != len(self.key)
                or any(c not in "ABCD" for c in self.key)
            ):
                raise ValueError("多选题答案须为 A 至 D 中至少两个不同选项")
            if len(set(self.choices)) != 4 or not all(0 < len(c) <= 400 for c in self.choices):
                raise ValueError("多选题需要四个不同的选项")
        elif self.rubric or not self.key:
            raise ValueError("请填写标准答案")
        if self.kind == "choice" and self.question_kind != "multi_choice":
            self.key = self.key.upper()
            if (
                self.key not in list("ABCD")
                or len(set(self.choices)) != 4
                or not all(0 < len(c) <= 400 for c in self.choices)
            ):
                raise ValueError("单选题需要四个不同的选项和 A 至 D 的答案")
        elif self.choices and self.kind != "choice" and self.question_kind != "multi_choice":
            raise ValueError("非单选题不能有选项")
        if self.unit and self.kind != "number":
            raise ValueError("只有数值题可设置单位")
        if self.kind == "text" and any(not s.strip() for s in self.key.split("|")):
            raise ValueError("同义答案不可为空")
        try:
            if self.kind == "number":
                if self.unit:
                    norm_u = _normalize_unit_str(self.unit)
                    if not norm_u:
                        raise ValueError
                    units().Unit(norm_u)
                    self.unit = self.unit.replace("²", "^2").replace("³", "^3")
                result = value(self.key)
                if not result.is_real or not result.is_finite:
                    raise ValueError
            elif self.kind in CHECKS:
                CHECKS[self.kind](self.key)
        except Exception as exc:
            raise ValueError("标准答案格式有误，请检查单位、表达式或化学守恒") from exc
        return self


def explanation(item):
    sub_questions = item.get("sub_questions") or []
    if sub_questions:
        parts = []
        for i, sub in enumerate(sub_questions, 1):
            label = sub.get("label") or f"({i})"
            ans = sub.get("answer", sub.get("key", ""))
            unit = f" {sub['unit']}" if sub.get("unit") else ""
            parts.append(f"{label} {ans}{unit}".strip())
        key_line = "；".join(parts)
        sol = item.get("solution", "")
        return "参考答案 " + key_line + ("　" + sol if sol else "")
    if not item.get("kind"):
        return item["solution"]
    if item.get("question_kind") == "multi_choice":
        result = "参考答案 " + "".join(sorted(str(item["key"]))) + "（多选题，少选按比例得部分分）"
    else:
        result = "参考答案 " + item["key"] + (" " + item["unit"] if item["unit"] else "") if item["key"] else ""
    return "　".join(s for s in (result, item["solution"]) if s)
