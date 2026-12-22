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
    # Only polynomials in x, with rational coefficients. Keep degree bounded before multiplying.
    expr = (
        normalized(raw.replace("²", "^2").replace("³", "^3"))
        .replace("−", "-")
        .replace("×", "*")
        .replace("^", "**")
    )
    expr = re.sub(r"(?<=[0-9)])(?=[x(])|(?<=x)(?=\()", "*", expr)
    if not re.fullmatch(r"[\dx+\-*/(). ]{1,120}", expr):
        raise ValueError
    tree = ast.parse(expr, mode="eval")
    if len(list(ast.walk(tree))) > 60:
        raise ValueError
    x = sp.Symbol("x")

    def visit(t):
        if isinstance(t, ast.Name) and t.id == "x":
            return sp.Poly(x, x, domain="QQ")
        if isinstance(t, ast.Constant) and type(t.value) in (float, int) and abs(t.value) < 1e10:
            return sp.Poly(sp.Rational(str(t.value)), x, domain="QQ")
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


def interval(raw):
    s = normalized(raw).replace(" ", "").replace("≤", "<=").replace("≥", ">=").replace("−", "-")
    m = re.fullmatch(r"([\[(])([^,]+),([^,]+)([\])])", s)
    if m:
        left, a, b, right = m.groups()
        closed = (left == "[", right == "]")
    else:
        m = re.fullmatch(r"([^<>]+)(<=?)x(<=?)([^<>]+)", s)
        if not m:
            raise ValueError
        a, left, right, b = m.groups()
        closed = (left == "<=", right == "<=")
    lo, hi = value(a), value(b)
    if not (lo.is_real and hi.is_real and lo < hi):
        raise ValueError
    return sp.Interval(lo, hi, left_open=not closed[0], right_open=not closed[1])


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
    # Strip benign gas/precipitate arrows at end of species
    t = term.rstrip("↑↓")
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
    r"\s*(?:\\xrightarrow(?:\[[^\]]*\])?\{[^{}]*\}|\\xlongequal(?:\[[^\]]*\])?\{[^{}]*\}|"
    r"===|==|--[^->\n]{0,16}-->|-->|->|→|⇌|⇄|<=>|="
    r"(?:点燃|加热|高温|通电|催化剂|光照|△|Δ|浓硫酸|水浴)[^=\n]{0,12}=)\s*"
)


def _canonical_formula_key(formula: str) -> str:
    """Canonicalize equivalent structural representations by composition + charge key when organic bonds appear."""
    if any(ch in formula for ch in ("-", "=", "≡")):
        comp = composition(formula)
        return "".join(f"{el}{cnt if cnt > 1 else ''}" for el, cnt in sorted(comp.items()))
    return formula


def reaction(raw):
    # Supports Ca^2+, Ca^{2+}, Ca2+, Ca²⁺, OH-, OH^-, ->, →, ⇌, =, ===, conditions (=点燃=, --△-->),
    # hydrates (CuSO4·5H2O), organic bonds (CH2=CH2), and trailing ↑/↓.
    s = normalized(raw).replace("−", "-")
    # Strip surrounding LaTeX text/math wrappers
    s = s.strip("$").replace(r"\text{", "").replace(r"\mathrm{", "")
    # Split into LHS and RHS using explicit arrow / condition first (preserves organic '=' double bonds!)
    if _REACTION_ARROW_RE.search(s):
        sides = _REACTION_ARROW_RE.split(s, maxsplit=1)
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
    common = math.gcd(*species.values())
    return {k: v // common for k, v in species.items()}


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


def parse_symbolic_expr(raw: str, known_symbols: set[str] | None = None) -> sp.Expr:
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
        expr = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", expr)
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
    # Handle implicit multiplication: 2x -> 2*x, 2(x+1) -> 2*(x+1), )x -> )*x, )( -> )*(
    expr = re.sub(r"(?<=[0-9)])(?=[A-Za-z(])", "*", expr)
    # Handle function call without parens like sin x or sqrt x when followed by space
    expr = re.sub(r"\b(sin|cos|tan|sqrt|ln|log|exp)\s+([A-Za-z0-9_]+)", r"\1(\2)", expr)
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
                return l / r
            if isinstance(node.op, ast.Pow):
                if r.is_number and abs(float(r.evalf())) <= 8:
                    return l**r
                raise ValueError
        raise ValueError

    return visit(tree.body)


def symbolic_formula(raw: str, known_symbols: set[str] | None = None) -> sp.Expr:
    """Parse either an algebraic expression or an equation LHS = RHS (normalized to LHS - RHS)."""
    parts = [p.strip() for p in str(raw or "").split("=")]
    if len(parts) == 1:
        return sp.simplify(parse_symbolic_expr(parts[0], known_symbols=known_symbols))
    if len(parts) == 2 and parts[0] and parts[1]:
        return sp.simplify(
            parse_symbolic_expr(parts[0], known_symbols=known_symbols)
            - parse_symbolic_expr(parts[1], known_symbols=known_symbols)
        )
    raise ValueError("公式等号格式有误")


def _same_positive_zero_set(s_expr: sp.Expr, k_expr: sp.Expr) -> bool:
    """Verify nonlinear equivalent equations (e.g. v^2 = 2gh <=> v = sqrt(2gh)) on positive domain."""
    syms = sorted(s_expr.free_symbols | k_expr.free_symbols, key=lambda s: s.name)
    if not syms or len(syms) > 6 or s_expr.free_symbols != k_expr.free_symbols:
        return False
    # Try solving k_expr == 0 for a variable that appears cleanly, then verify s_expr == 0 at those solutions
    for target in syms:
        others = [sym for sym in syms if sym != target]
        try:
            sols = sp.solve(sp.Eq(k_expr, 0), target)
        except Exception:
            continue
        if not sols or len(sols) > 2:
            continue
        matched_any = False
        for sol in sols:
            ok_all = True
            valid_probes = 0
            for seed in (2.3, 3.7, 5.1):
                subs = {sym: sp.Float(seed + 0.43 * i) for i, sym in enumerate(others)}
                try:
                    t_val = complex(sp.N(sol.subs(subs)))
                    if abs(t_val.imag) > 1e-6 or t_val.real <= 1e-6:
                        continue
                    subs[target] = sp.Float(t_val.real)
                    res = complex(sp.N(s_expr.subs(subs)))
                    valid_probes += 1
                    if abs(res.imag) > 1e-5 or abs(res.real) > 1e-5:
                        ok_all = False
                        break
                except Exception:
                    ok_all = False
                    break
            if ok_all and valid_probes >= 2:
                matched_any = True
                break
        if matched_any:
            return True
    return False


def formula_equal(student_raw: str, key_raw: str) -> bool:
    """Check symbolic equivalence of expressions or equations (e.g. F=ma <=> a=F/m, v^2=2gh <=> v=sqrt(2gh))."""
    k_expr = symbolic_formula(key_raw)
    known = {sym.name for sym in k_expr.free_symbols}
    s_expr = symbolic_formula(student_raw, known_symbols=known)
    if sp.simplify(s_expr - k_expr) == 0:
        return True
    # For equations (both have '='), allow sign flip, algebraic rearrangement, or positive-domain nonlinear equivalence
    if "=" in student_raw and "=" in key_raw:
        if sp.simplify(s_expr + k_expr) == 0:
            return True
        try:
            ratio = sp.simplify(s_expr / k_expr)
            if ratio.is_zero is False and (
                ratio.is_number or not ratio.free_symbols.isdisjoint(s_expr.free_symbols | k_expr.free_symbols)
            ):
                syms = sorted(s_expr.free_symbols | k_expr.free_symbols, key=lambda s: s.name)
                if len(syms) <= 6:
                    for seed in (2.3, 3.7, 5.1):
                        subs = {sym: sp.Float(seed + 0.41 * i) for i, sym in enumerate(syms)}
                        if abs(complex(sp.N((s_expr / ratio - k_expr).subs(subs)))) > 1e-6:
                            break
                    else:
                        return True
        except Exception:
            pass
        return _same_positive_zero_set(s_expr, k_expr)
    return False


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
    return None


def _norm_choice_letters(raw: str) -> str:
    cleaned = normalized(raw).upper()
    # Strip benign Chinese choice phrasing/punctuation wrappers while keeping invalid symbols detectable
    cleaned = re.sub(r"^(?:答案|选项|选择|选|为|是)[:：\s]*", "", cleaned)
    cleaned = re.sub(r"[\s,，、;；.。()（）\[\]【】和与及]+", "", cleaned)
    return "".join(sorted(set(cleaned)))


def _norm_text_answer(raw: str) -> str:
    s = normalized(str(raw or ""))
    s = s.replace("（", "(").replace("）", ")").replace("，", ",").replace("、", ",").replace("；", ";")
    s = re.sub(r"\s*([,;:/=+-])\s*", r"\1", s)
    s = s.rstrip("。.")
    return s.lower()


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


def _sub_probe(sub: dict) -> dict:
    kind = sub.get("kind") or sub.get("answer_kind") or "text"
    if kind == "choice" and not sub.get("choices"):
        kind = "choice"
    return {
        "kind": kind,
        "key": str(sub.get("answer", sub.get("key", ""))),
        "unit": str(sub.get("unit", "")),
        "choices": sub.get("choices") or [],
        "question_kind": sub.get("question_kind"),
    }


def evaluate_multi_blank(item: dict, answer: str, max_points: float | None = None) -> dict:
    """一题多空复合填空/实验探究：按空拆解逐空调用 numeric/formula/interval/reaction/text/choice 判定，并按分值汇总。"""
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
    details = []
    earned = 0.0
    all_ok = True
    sub_err_types: Counter = Counter()
    for sub, part in zip(subs, parts):
        sub_points = float(sub.get("points", 1) or 1) * factor
        probe = _sub_probe(sub)
        if sub.get("rel_tol"):
            probe["rel_tol"] = sub["rel_tol"]
        ok, err, err_type = _evaluate_single_detailed(probe, part)
        s_score = sub_points if ok else 0.0
        earned += s_score
        if not ok:
            all_ok = False
            if err_type:
                sub_err_types[err_type] += 1
        details.append(
            {
                "label": sub.get("label", ""),
                "prompt": sub.get("prompt", ""),
                "status": "hit" if ok else "miss",
                "score": round(s_score, 2),
                "max_score": round(sub_points, 2),
                "expected": str(sub.get("answer", sub.get("key", ""))),
                "answer": part,
                "error": err or None,
                "error_type": err_type,
            }
        )
    earned = round(min(earned, target_total), 2)
    ratio = earned / target_total if target_total else 0.0
    miss_labels = [d["label"] or str(i + 1) for i, d in enumerate(details) if d["status"] == "miss"]
    is_exp = item.get("kind") == "experiment" or item.get("question_kind") == "experiment"
    top_err_type = None
    if not all_ok:
        top_err_type = sub_err_types.most_common(1)[0][0] if sub_err_types else (
            "实验数据与误差分析偏差" if is_exp else "概念理解偏差"
        )
    return {
        "correct": all_ok,
        "ratio": ratio,
        "score": earned,
        "error": None if all_ok else f"答对 {n - len(miss_labels)}/{n} 空（未得分：{'、'.join(miss_labels)}）",
        "error_type": top_err_type,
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
                return True, None, None
            err_type, err_msg = diagnose_numeric_error(a, item["key"], item.get("unit", ""))
            return False, err_msg, err_type
        if kind == "text":
            ok = _norm_text_answer(a) in [_norm_text_answer(s) for s in str(item["key"]).split("|")]
            return ok, (None if ok else "答案不符"), (None if ok else "概念理解偏差")
        if kind == "formula":
            ok = formula_equal(a, item["key"])
            return ok, (None if ok else "公式与标准表达式不等价"), (None if ok else "公式/定律误用")
        if kind == "interval":
            sa = interval(a)
            sk = interval(item["key"])
            if sa == sk:
                return True, None, None
            if sa.start == sk.start and sa.end == sk.end:
                return False, "区间端点开闭（含端/不含端）有误", "边界条件/区间端点遗漏"
            return False, "区间范围不符", "分类讨论/范围求解偏差"
        if kind == "polynomial":
            ok = polynomial(a) == polynomial(item["key"])
            return ok, (None if ok else "多项式化简或系数有误"), (None if ok else "代数变形与计算失误")
        if kind == "reaction":
            ok = reaction(a) == reaction(item["key"])
            return ok, (None if ok else "反应物、生成物或计量数不符"), (None if ok else "化学用语/配平错误")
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
        expr = parse_symbolic_expr(_prep_open_expr(raw))
    except Exception:
        return {
            "correct": False,
            "ratio": 0.0,
            "score": 0.0,
            "error": "表达式格式无法解析（如 x+1、2*x^2+1、exp(x)、ln(x)、|x|）",
            "error_type": "作答格式不规范",
        }

    checks: list[tuple[str, bool]] = []
    # 1. Point value constraints f(x0) == y0
    for pt in constraints.get("point_values") or []:
        x0, y0 = float(pt[0]), float(pt[1])
        try:
            v = complex(expr.subs(x, x0).evalf())
            ok = abs(v.imag) < 1e-6 and abs(v.real - y0) < 1e-4
        except Exception:
            ok = False
        checks.append((f"定点 f({x0:g})={y0:g}", ok))

    # 2. Parity constraints (even / odd)
    parity = constraints.get("parity")
    if parity in ("even", "odd"):
        ok_par = True
        for sample_x in (0.5, 1.3, 2.7):
            try:
                vp = complex(expr.subs(x, sample_x).evalf())
                vn = complex(expr.subs(x, -sample_x).evalf())
                if abs(vp.imag) > 1e-6 or abs(vn.imag) > 1e-6:
                    ok_par = False
                    break
                if parity == "even" and abs(vp.real - vn.real) > 1e-4:
                    ok_par = False
                    break
                if parity == "odd" and abs(vp.real + vn.real) > 1e-4:
                    ok_par = False
                    break
            except Exception:
                ok_par = False
                break
        checks.append(("偶函数对称性" if parity == "even" else "奇函数对称性", ok_par))

    # 3. Strict monotonicity on [lo, hi]
    for key_name, direction, label in (
        ("strictly_increasing_on", 1, "严格单调递增"),
        ("strictly_decreasing_on", -1, "严格单调递减"),
    ):
        bounds = constraints.get(key_name)
        if bounds and len(bounds) == 2:
            lo, hi = float(bounds[0]), float(bounds[1])
            samples = [lo + (hi - lo) * i / 12.0 for i in range(13)]
            ok_mono = True
            prev: float | None = None
            for sx in samples:
                try:
                    v = complex(expr.subs(x, sx).evalf())
                    if abs(v.imag) > 1e-6 or not math.isfinite(v.real):
                        ok_mono = False
                        break
                    if prev is not None:
                        if direction == 1 and not (v.real > prev + 1e-6):
                            ok_mono = False
                            break
                        if direction == -1 and not (v.real < prev - 1e-6):
                            ok_mono = False
                            break
                    prev = v.real
                except Exception:
                    ok_mono = False
                    break
            checks.append((label, ok_mono))

    if not checks:
        return {"correct": True, "ratio": 1.0, "score": round(pts, 2), "error": None, "error_type": None}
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
        return evaluate_multi_blank(item, answer, max_points=max_points)
    if not (answer or "").strip():
        return {"correct": False, "ratio": 0.0, "score": 0.0, "error": "未作答", "error_type": "未作答/时间不足"}
    ok, err, err_type = _evaluate_single_detailed(item, answer)
    pts = float(max_points) if max_points is not None else float(item.get("points") or 1)
    return {
        "correct": ok,
        "ratio": 1.0 if ok else 0.0,
        "score": pts if ok else 0.0,
        "error": err,
        "error_type": err_type,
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
