"""
Extended Zhongkao & Gaokao multi-step tiered templates (medium & hard) covering core
Junior/Senior Math, Physics, Chemistry, and Biology nodes beyond the initial 28 nodes.
All formulas are deterministically verified and use Pint-compatible units.
"""

from __future__ import annotations

import math
import random
from fractions import Fraction


def _item(
    stem: str,
    answer: int | str,
    solution: str,
    distractors: list[int | str],
    rubric: list[dict],
    unit: str = "",
) -> dict:
    from app.services.question_bank.common import sanitize_distractors

    return {
        "stem": stem,
        "answer": answer,
        "solution": solution,
        "distractors": sanitize_distractors(answer, distractors),
        "rubric": rubric,
        "unit": unit,
    }


# ==================== 初中数学 (JM) ====================

def _jm02_medium(rng: random.Random) -> dict:
    a = rng.choice([2, 3, 4, 5, 6])
    b = rng.choice([1, 2, 3, 4])
    # x + y = a, xy = b => x^2 + y^2 = a^2 - 2b
    val = a * a - 2 * b
    return _item(
        stem=f"已知实数 $x, y$ 满足 $x + y = {a}$，$xy = {b}$，利用完全平方公式变形求代数式 $x^2 + y^2$ 的值。",
        answer=val,
        solution=f"由 $(x+y)^2 = x^2 + 2xy + y^2$ 得 $x^2 + y^2 = (x+y)^2 - 2xy = {a}^2 - 2\\times {b} = {val}$。",
        distractors=[a * a + 2 * b, a * a - b, a * a, val + 2],
        rubric=[
            {"name": "正确变形 $x^2+y^2=(x+y)^2-2xy$", "points": 3},
            {"name": f"代入求得结果为 ${val}$", "points": 3},
        ],
    )


def _jm03_medium(rng: random.Random) -> dict:
    k = rng.choice([2, 3, 4, 5])
    # (x^2 - k^2)/(x - k) + (x^2 - 2kx + k^2)/(x - k) = (x+k) + (x-k) = 2x
    x_val = rng.choice([3, 4, 5, 6, 7])
    if x_val == k:
        x_val += 2
    ans = 2 * x_val
    return _item(
        stem=f"先化简分式 $\\frac{{x^2 - {k*k}}}{{x - {k}}} + \\frac{{x^2 - {2*k}x + {k*k}}}{{x - {k}}}$（$x \\neq {k}$），再代入 $x = {x_val}$ 求值。",
        answer=ans,
        solution=f"利用平方差与完全平方公式约分：原式 $= (x+{k}) + (x-{k}) = 2x$。当 $x={x_val}$ 时，原式 $= {ans}$。",
        distractors=[2 * x_val + k, 2 * x_val - k, x_val + k, x_val * x_val],
        rubric=[
            {"name": "分别因式分解并约去公因式 $(x-k)$", "points": 3},
            {"name": f"化简得 $2x$ 并代入得 ${ans}$", "points": 3},
        ],
    )


def _jm04_medium(rng: random.Random) -> dict:
    # 2x - a <= b and x + c > d -> count integer solutions
    lo = rng.choice([1, 2, 3])
    span = rng.choice([3, 4, 5])
    hi = lo + span
    # x > lo and 2x - 1 <= 2*hi - 1 => lo < x <= hi => span integer solutions
    rhs = 2 * hi - 1
    return _item(
        stem=f"求不等式组 $\\begin{{cases}} x - {lo} > 0 \\\\ 2x - 1 \\le {rhs} \\end{{cases}}$ 的所有整数解之和。",
        answer=sum(range(lo + 1, hi + 1)),
        solution=f"解第一式得 $x > {lo}$，解第二式得 $x \\le {hi}$，故整数解为 ${', '.join(str(i) for i in range(lo+1, hi+1))}$，其和为 ${sum(range(lo+1, hi+1))}$。",
        distractors=[
            sum(range(lo, hi + 1)),
            sum(range(lo + 1, hi)),
            span,
            sum(range(lo + 1, hi + 1)) + hi,
        ],
        rubric=[
            {"name": f"分别解得 $x>{lo}$ 与 $x\\le {hi}$", "points": 3},
            {"name": f"列出全部整数解并求和得 ${sum(range(lo+1, hi+1))}$", "points": 3},
        ],
    )


def _jm06_medium(rng: random.Random) -> dict:
    # 工程分式方程：甲单独做需 t1 天，乙比甲慢 d 天，合作需 ... -> 改为行程问题
    v = rng.choice([40, 50, 60])
    dv = rng.choice([10, 20])
    t_fast = rng.choice([2, 3, 4])
    dist = (v + dv) * t_fast
    # Make dist divisible by v too: pick LCM
    v1 = rng.choice([4, 6, 8, 10]) * 5  # 20, 30, 40, 50
    v2 = v1 + v1 // 2  # 30, 45, 60, 75
    t2 = rng.choice([2, 4])
    s = v2 * t2
    t1 = s // v1
    dt = t1 - t2
    return _item(
        stem=f"甲、乙两地相距 ${s}\\text{{ km}}$，动车速度是普通列车的 $1.5$ 倍，从甲地到乙地动车比普通列车少用 ${dt}\\text{{ h}}$。列分式方程求普通列车的速度（单位 km/h）。",
        answer=v1,
        solution=f"设普通列车速度为 $v\\text{{ km/h}}$，则 $\\frac{{{s}}}{{v}} - \\frac{{{s}}}{{1.5v}} = {dt}$，化简得 $\\frac{{{s}}}{{3v}} = {dt}$，解得 $v = {v1}$。经检验符合题意。",
        distractors=[v2, v1 + 10, max(5, v1 - 10), s // (dt + 1)],
        rubric=[
            {"name": f"设未知数并列出分式方程 $\\frac{{{s}}}{{v}}-\\frac{{{s}}}{{1.5v}}={dt}$", "points": 3},
            {"name": f"解方程并验根得 $v={v1}\\text{{ km/h}}$", "points": 3},
        ],
        unit="km/h",
    )


def _jm07_medium(rng: random.Random) -> dict:
    k = rng.choice([2, 3, 4])
    b = rng.choice([4, 6, 8, 12])
    # y = -k*x + b 与两坐标轴围成三角形面积 = b^2 / (2k) -> 选 k 整除 b^2/2
    if (b * b) % (2 * k) != 0:
        b = 2 * k * rng.choice([1, 2])
    area = (b * b) // (2 * k)
    return _item(
        stem=f"已知一次函数 $y = -{k}x + {b}$ 的图像分别交 $x$ 轴、$y$ 轴于点 $A$、$B$，求 $\\triangle AOB$（$O$ 为坐标原点）的面积。",
        answer=area,
        solution=f"令 $y=0$ 得 $x=\\frac{{{b}}}{{{k}}}$，即 $OA=\\frac{{{b}}}{{{k}}}$；令 $x=0$ 得 $OB={b}$。故 $S_{{\\triangle AOB}} = \\frac{{1}}{{2}}\\cdot OA\\cdot OB = \\frac{{{b}^2}}{{2\\times {k}}} = {area}$。",
        distractors=[area * 2, b * k, b + k, area + b],
        rubric=[
            {"name": f"求得坐标轴截距 $OA=\\frac{{{b}}}{{{k}}},\\ OB={b}$", "points": 3},
            {"name": f"求得三角形面积 $S={area}$", "points": 3},
        ],
    )


def _jm08_hard(rng: random.Random) -> dict:
    k = rng.choice([6, 8, 10, 12, 16])
    # 反比例函数 y=k/x 上一点 P，PA⊥x轴，PB⊥y轴，△OPA 面积=k/2，矩形面积=k，加上对称两点面积
    # 点 A 在第一象限，B 与 A 关于原点对称，AC⊥x轴 => S_△ABC = |k|
    return _item(
        stem=f"正比例函数 $y=mx$（$m>0$）与反比例函数 $y=\\frac{{{k}}}{{x}}$ 的图像交于 $A, B$ 两点，过点 $A$ 作 $AC \\perp x$ 轴于点 $C$，连接 $BC$，求 $\\triangle ABC$ 的面积。",
        answer=k,
        solution=f"由反比例函数中心对称性知 $OA=OB$，故 $S_{{\\triangle AOC}} = S_{{\\triangle BOC}} = \\frac{{1}}{{2}}|k| = {k//2}$，因此 $S_{{\\triangle ABC}} = 2 S_{{\\triangle AOC}} = |k| = {k}$。",
        distractors=[k // 2, k * 2, k + 2, max(1, k - 2)],
        rubric=[
            {"name": "由对称性得出 $O$ 为 $AB$ 中点，故 $S_{\\triangle ABC}=2S_{\\triangle AOC}$", "points": 3},
            {"name": f"结合 $k$ 的几何意义 $S_{{\\triangle AOC}}=\\frac{{1}}{{2}}|k|$ 求得面积为 ${k}$", "points": 3},
        ],
    )


def _jm11_medium(rng: random.Random) -> dict:
    ab = rng.choice([5, 6, 7, 8, 9])
    ac = rng.choice([4, 5, 6])
    bc = rng.choice([6, 7, 8])
    perim = ab + ac + bc
    return _item(
        stem=f"在 $\\triangle ABC$ 与 $\\triangle DEF$ 中，$AB=DE={ab}\\text{{ cm}}$，$\\angle A=\\angle D$，$AC=DF={ac}\\text{{ cm}}$，且 $EF={bc}\\text{{ cm}}$。先判定两三角形全等，再求 $\\triangle ABC$ 的周长。",
        answer=perim,
        solution=f"由 SAS 判定 $\\triangle ABC \\cong \\triangle DEF$，从而对应边 $BC=EF={bc}\\text{{ cm}}$，周长 $C = {ab}+{ac}+{bc} = {perim}\\text{{ cm}}$。",
        distractors=[perim - 2, perim + 2, ab + ac, ab + bc],
        rubric=[
            {"name": "利用 SAS 证明 $\\triangle ABC \\cong \\triangle DEF$ 并得出 $BC=EF$", "points": 3},
            {"name": f"求得周长 ${perim}\\text{{ cm}}$", "points": 3},
        ],
        unit="cm",
    )


def _jm12_hard(rng: random.Random) -> dict:
    # 勾股定理折叠/最短路径问题：直角三角形 3-4-5 / 6-8-10 / 5-12-13
    triples = [(6, 8, 10), (9, 12, 15), (5, 12, 13), (8, 15, 17)]
    a, b, c = rng.choice(triples)
    # Rt△ABC 斜边高 h = a*b/c -> 选 (15,20,25) 或求斜边中线+面积
    # 改：折叠矩形长为 b，宽为 a，对角线长 c，求折痕/或 Rt△ 面积 + 斜边之和
    # 用简洁整解：直角边 a, b，斜边 c，点 D 在斜边上使 AD=AC=a，求 BD = c - a
    ans = c - a
    return _item(
        stem=f"在 $\\text{{Rt}}\\triangle ABC$ 中，$\\angle C=90^\\circ$，$AC={a}\\text{{ cm}}$，$BC={b}\\text{{ cm}}$。将 $\\triangle ABC$ 沿过点 $A$ 的折痕折叠，使直角边 $AC$ 恰好落在斜边 $AB$ 上，点 $C$ 落于点 $D$ 处，求线段 $BD$ 的长。",
        answer=ans,
        solution=f"由勾股定理得斜边 $AB = \\sqrt{{{a}^2+{b}^2}} = {c}\\text{{ cm}}$。由折叠性质知 $AD=AC={a}\\text{{ cm}}$，故 $BD = AB - AD = {c}-{a} = {ans}\\text{{ cm}}$。",
        distractors=[c, b - a, a, c - b],
        rubric=[
            {"name": f"由勾股定理求得斜边 $AB={c}\\text{{ cm}}$", "points": 3},
            {"name": f"由折叠得 $AD=AC={a}\\text{{ cm}}$，算得 $BD={ans}\\text{{ cm}}$", "points": 3},
        ],
        unit="cm",
    )


def _jm13_medium(rng: random.Random) -> dict:
    d1 = rng.choice([6, 8, 10, 12])
    d2 = rng.choice([8, 12, 16])
    # 菱形对角线 d1, d2 => 面积 = d1*d2/2
    area = (d1 * d2) // 2
    return _item(
        stem=f"已知菱形 $ABCD$ 的两条对角线长分别为 $AC={d1}\\text{{ cm}}$、$BD={d2}\\text{{ cm}}$，求该菱形的面积。",
        answer=area,
        solution=f"菱形对角线互相垂直，面积 $S = \\frac{{1}}{{2}} AC \\cdot BD = \\frac{{1}}{{2}}\\times {d1}\\times {d2} = {area}\\text{{ cm}}^2$。",
        distractors=[d1 * d2, d1 + d2, area // 2, area + d1],
        rubric=[
            {"name": "应用菱形面积公式 $S=\\frac{1}{2}d_1 d_2$", "points": 2},
            {"name": f"算得面积为 ${area}\\text{{ cm}}^2$", "points": 3},
        ],
        unit="cm^2",
    )


def _jm16_medium(rng: random.Random) -> dict:
    base = rng.choice([80, 84, 86, 90])
    d = rng.choice([2, 3, 4])
    # 5 numbers: base-2d, base-d, base, base+d, base+2d -> variance = (4+1+0+1+4)d^2 / 5 = 2*d^2
    nums = [base - 2 * d, base - d, base, base + d, base + 2 * d]
    var = 2 * d * d
    return _item(
        stem=f"某小组 5 名同学的理科小测成绩分别为 ${', '.join(map(str, nums))}$（分），求这组数据的方差 $s^2$。",
        answer=var,
        solution=f"平均数 $\\bar{{x}} = {base}$；方差 $s^2 = \\frac{{1}}{{5}}[(-{2*d})^2+(-{d})^2+0^2+{d}^2+({2*d})^2] = \\frac{{{10*d*d}}}{{5}} = {var}$。",
        distractors=[10 * d * d, d * d, 4 * d * d, base],
        rubric=[
            {"name": f"求得样本平均数 $\\bar{{x}}={base}$", "points": 2},
            {"name": f"代入方差公式算得 $s^2={var}$", "points": 4},
        ],
    )


# ==================== 高中数学 (SM) ====================

def _sm01_medium(rng: random.Random) -> dict:
    lo = rng.choice([1, 2, 3])
    hi = lo + rng.choice([3, 4, 5])
    # A = {x | x^2 - (lo+hi)x + lo*hi <= 0} = [lo, hi], B = {x in Z | x > lo} => |A ∩ B| = hi - lo
    ans = hi - lo
    return _item(
        stem=f"已知集合 $A = \\{{x \\mid x^2 - {lo+hi}x + {lo*hi} \\le 0\\}}$，$B = \\{{x \\in \\mathbb{{Z}} \\mid x > {lo}\\}}$，求集合 $A \\cap B$ 中元素的个数。",
        answer=ans,
        solution=f"解不等式得 $A = [{lo}, {hi}]$，故 $A \\cap B = \\{{{', '.join(str(i) for i in range(lo+1, hi+1))}\\}}$，共有 ${ans}$ 个元素。",
        distractors=[ans + 1, max(1, ans - 1), hi, lo + hi],
        rubric=[
            {"name": f"解二次不等式得 $A=[{lo},{hi}]$", "points": 3},
            {"name": f"结合整数集求交集元素个数为 ${ans}$", "points": 3},
        ],
    )


def _sm03_medium(rng: random.Random) -> dict:
    a = rng.choice([2, 3, 4, 5])
    b = rng.choice([1, 2, 3, 5])
    # 奇函数 f(x) 满足 f(x) = x^2 + ax (x>0), 求 f(-b) = -f(b) = -(b^2 + ab)
    ans = -(b * b + a * b)
    return _item(
        stem=f"已知定义在 $\\mathbb{{R}}$ 上的奇函数 $f(x)$ 在 $x > 0$ 时满足 $f(x) = x^2 + {a}x$，求 $f(-{b})$ 的值。",
        answer=ans,
        solution=f"因 $f(x)$ 为奇函数，故 $f(-{b}) = -f({b}) = -({b}^2 + {a}\\times {b}) = {ans}$。",
        distractors=[-ans, b * b - a * b, -(b * b - a * b), ans - a],
        rubric=[
            {"name": f"应用奇函数性质 $f(-{b})=-f({b})$", "points": 2},
            {"name": f"代入解析式算得 $f(-{b})={ans}$", "points": 3},
        ],
    )


def _sm04_medium(rng: random.Random) -> dict:
    base = rng.choice([2, 3])
    p = rng.choice([2, 3, 4])
    q = rng.choice([1, 2, 3])
    # log_base(base^p) + base^q
    ans = p + base**q
    return _item(
        stem=f"计算指对数混合式的值：$\\log_{{{base}}} {base**p} + {base}^{{{q}}} - \\log_{{{base}}} 1$。",
        answer=ans,
        solution=f"由对数运算性质得 $\\log_{{{base}}}{base**p} = {p}$，$\\log_{{{base}}}1 = 0$，${base}^{{{q}}} = {base**q}$，故原式 $= {p} + {base**q} = {ans}$。",
        distractors=[ans - 1, ans + 1, p * (base**q), p + base * q],
        rubric=[
            {"name": f"分别求得对数项 ${p}$、$0$ 及指数项 ${base**q}$", "points": 3},
            {"name": f"合并得最终结果 ${ans}$", "points": 2},
        ],
    )


def _sm05_hard(rng: random.Random) -> dict:
    # f(x) = x^3 - 3*k^2*x + c => f'(x) = 3(x-k)(x+k), 极大值 f(-k) = 2k^3 + c
    k = rng.choice([1, 2, 3])
    c = rng.choice([2, 4, 5, 7])
    val = 2 * (k**3) + c
    return _item(
        stem=f"已知函数 $f(x) = x^3 - {3*k*k}x + {c}$，利用导数分析其单调区间，并求函数 $f(x)$ 的极大值。",
        answer=val,
        solution=f"$f'(x) = 3x^2 - {3*k*k} = 3(x-{k})(x+{k})$。当 $x < -{k}$ 时 $f'(x)>0$，$-{k}<x<{k}$ 时 $f'(x)<0$，故在 $x=-{k}$ 处取得极大值 $f(-{k}) = (-{k})^3 - {3*k*k}(-{k}) + {c} = {val}$。",
        distractors=[c - 2 * (k**3), c, val + k, 3 * k * k + c],
        rubric=[
            {"name": f"求导 $f'(x)=3(x-{k})(x+{k})$ 并列出单调区间", "points": 4},
            {"name": f"确定极大值点 $x=-{k}$ 并算出极大值 ${val}$", "points": 4},
        ],
    )


def _sm07_medium(rng: random.Random) -> dict:
    # y = A sin(wx + phi) + B 最大值 A+B，最小正周期 T = 2pi/w
    A = rng.choice([2, 3, 4])
    B = rng.choice([1, 2, 3, 5])
    # 结合辅助角公式: f(x) = a sin x + b cos x + c，(3,4,5) 或 (6,8,10)
    a, b, r = rng.choice([(3, 4, 5), (6, 8, 10), (5, 12, 13)])
    ans = r + B
    return _item(
        stem=f"利用辅助角公式化简函数 $f(x) = {a}\\sin x + {b}\\cos x + {B}$，并求函数 $f(x)$ 在 $\\mathbb{{R}}$ 上的最大值。",
        answer=ans,
        solution=f"$f(x) = \\sqrt{{{a}^2+{b}^2}}\\sin(x+\\varphi) + {B} = {r}\\sin(x+\\varphi) + {B}$，故最大值为 ${r}+{B}={ans}$。",
        distractors=[a + b + B, r, r - B, ans + 2],
        rubric=[
            {"name": f"应用辅助角公式化为 ${r}\\sin(x+\\varphi)+{B}$", "points": 3},
            {"name": f"求得最大值 ${ans}$", "points": 3},
        ],
    )


def _sm09_medium(rng: random.Random) -> dict:
    # 平面向量数量积与坐标运算 (SM-09)
    a1 = rng.choice([1, 2, 3])
    a2 = rng.choice([2, 3, 4])
    b1 = rng.choice([2, 3, 4])
    b2 = rng.choice([-1, 1, 2])
    dot = a1 * b1 + a2 * b2
    return _item(
        stem=f"已知平面向量 $\\vec{{a}}=({a1}, {a2})$，$\\vec{{b}}=({b1}, {b2})$，求向量 $\\vec{{a}} + \\vec{{b}}$ 与 $\\vec{{a}}$ 的数量积 $(\\vec{{a}}+\\vec{{b}})\\cdot\\vec{{a}}$。",
        answer=a1 * a1 + a2 * a2 + dot,
        solution=f"$\\vec{{a}}+\\vec{{b}}=({a1+b1}, {a2+b2})$，故 $(\\vec{{a}}+\\vec{{b}})\\cdot\\vec{{a}} = {a1+b1}\\times {a1} + {a2+b2}\\times {a2} = {a1*a1 + a2*a2 + dot}$。",
        distractors=[dot, a1 * a1 + a2 * a2, a1 * a1 + a2 * a2 - dot, dot + a1 + a2],
        rubric=[
            {"name": f"求得 $\\vec{{a}}+\\vec{{b}}=({a1+b1},{a2+b2})$", "points": 2},
            {"name": f"由数量积坐标公式得 ${a1*a1 + a2*a2 + dot}$", "points": 4},
        ],
    )


def _sm11_hard(rng: random.Random) -> dict:
    # 递推数列与裂项相消求和 (SM-11): a_n = 1/(n(n+1)) => S_n = n/(n+1), ask (n+1)*S_n = n or S_n = n/(n+1)
    n = rng.choice([4, 5, 6, 8, 9, 10])
    ans = f"{n}/{n+1}"
    return _item(
        stem=f"已知数列 $\\{{a_n\\}}$ 的通项公式为 $a_n = \\frac{{1}}{{n(n+1)}}$，记其前 $n$ 项和为 $S_n$，利用裂项相消法求 $S_{{{n}}}$ 的值（用最简分数表示）。",
        answer=ans,
        solution=f"因 $a_n = \\frac{{1}}{{n}} - \\frac{{1}}{{n+1}}$，裂项相消得 $S_{{{n}}} = \\left(1-\\frac{{1}}{{2}}\\right)+\\left(\\frac{{1}}{{2}}-\\frac{{1}}{{3}}\\right)+\\cdots+\\left(\\frac{{1}}{{{n}}}-\\frac{{1}}{{{n+1}}}\\right) = 1 - \\frac{{1}}{{{n+1}}} = \\frac{{{n}}}{{{n+1}}}$。",
        distractors=[f"{n-1}/{n}", f"1/{n+1}", f"{n+1}/{n+2}", f"{n}/{n+2}"],
        rubric=[
            {"name": "正确裂项 $a_n = \\frac{1}{n} - \\frac{1}{n+1}$", "points": 4},
            {"name": f"相消合并求得 $S_{{{n}}} = \\frac{{{n}}}{{{n+1}}}$", "points": 4},
        ],
    )


def _sm13_hard(rng: random.Random) -> dict:
    # 正四棱锥外接球/体积：底面边长 a，高 h => V = a^2 * h / 3
    a = rng.choice([3, 6, 9])
    h = rng.choice([4, 5, 7, 8])
    vol = (a * a * h) // 3
    return _item(
        stem=f"已知正四棱锥 $P-ABCD$ 的底面正方形边长为 ${a}$，顶点 $P$ 到底面的高为 $h={h}$，求该正四棱锥的体积 $V$。",
        answer=vol,
        solution=f"底面积 $S = {a}^2 = {a*a}$，正四棱锥体积 $V = \\frac{{1}}{{3}} S h = \\frac{{1}}{{3}}\\times {a*a}\\times {h} = {vol}$。",
        distractors=[a * a * h, (a * a * h) // 2, a * h, vol + a],
        rubric=[
            {"name": f"算得底面积 $S={a*a}$", "points": 2},
            {"name": f"代入棱锥体积公式 $V=\\frac{{1}}{{3}}Sh={vol}$", "points": 4},
        ],
    )


def _sm17_medium(rng: random.Random) -> dict:
    # 排列组合/二项式展开系数: (x + a)^n 中 x^(n-2) 项系数 = C(n,2)*a^2
    n = rng.choice([4, 5, 6])
    a = rng.choice([2, 3])
    coeff = math.comb(n, 2) * (a * a)
    return _item(
        stem=f"在二项式 $(x + {a})^{{{n}}}$ 的展开式中，求含 $x^{{{n-2}}}$ 项的系数。",
        answer=coeff,
        solution=f"通项 $T_{{r+1}} = C_{{{n}}}^r x^{{{n}-r}} \\cdot {a}^r$，令 $r=2$，系数为 $C_{{{n}}}^2 \\cdot {a}^2 = {math.comb(n,2)}\\times {a*a} = {coeff}$。",
        distractors=[math.comb(n, 2) * a, math.comb(n, 3) * (a**3), n * a * a, coeff + a],
        rubric=[
            {"name": f"写出展开式通项 $T_{{r+1}}=C_{{{n}}}^r x^{{{n}-r}}{a}^r$", "points": 3},
            {"name": f"令 $r=2$ 求得系数为 ${coeff}$", "points": 3},
        ],
    )


def _sm18_hard(rng: random.Random) -> dict:
    # 离散型随机变量期望：二项分布 X ~ B(n, p), E(2X+c) = 2np + c
    n = rng.choice([10, 12, 15, 20])
    # p = 1/5 or 2/5 or 1/2 -> make np integer
    if n % 5 == 0:
        p_num, p_den = rng.choice([(1, 5), (2, 5), (3, 5)])
    else:
        p_num, p_den = rng.choice([(1, 2), (1, 3), (2, 3)])
    c = rng.choice([1, 3, 5])
    ex = (n * p_num) // p_den
    ans = 2 * ex + c
    return _item(
        stem=f"设随机变量 $X \\sim B\\left({n}, \\frac{{{p_num}}}{{{p_den}}}\\right)$，记 $Y = 2X + {c}$，求随机变量 $Y$ 的数学期望 $E(Y)$。",
        answer=ans,
        solution=f"由二项分布期望公式得 $E(X) = np = {n}\\times \\frac{{{p_num}}}{{{p_den}}} = {ex}$，再由线性性质得 $E(Y) = 2E(X) + {c} = {ans}$。",
        distractors=[ex + c, 2 * ex, 4 * ex + c, ex],
        rubric=[
            {"name": f"由 $X\\sim B(n,p)$ 求得 $E(X)=np={ex}$", "points": 3},
            {"name": f"利用 $E(2X+{c})=2E(X)+{c}$ 求得 ${ans}$", "points": 3},
        ],
    )


def _sm40_hard(rng: random.Random) -> dict:
    # 2025/2026 新高考数学19题：新定义集合/数列的项数与极值综合
    k = rng.choice([3, 4, 5, 6])
    # 定义"差比数列"前 k 项和 S_k = k*(k+1) + k = k*(k+2)
    ans = k * (k + 2)
    return _item(
        stem=f"【新定义压轴】若数列 $\\{{a_n\\}}$ 满足对任意 $n \\ge 1$ 有 $a_n = 2n + 1$，称由前 $k$ 项构成的和 $T_k = \\sum_{{i=1}}^{{k}} a_i$ 为该数列的 $k$ 阶特征值。当 $k = {k}$ 时，求特征值 $T_{{{k}}}$。",
        answer=ans,
        solution=f"数列 $a_n = 2n+1$ 首项 $a_1=3$，公差 $d=2$，前 ${k}$ 项和 $T_{{{k}}} = \\frac{{{k}(3 + {2*k+1})}}{{2}} = {k}({k}+2) = {ans}$。",
        distractors=[k * k, k * (k + 1), (k + 1) * (k + 1), ans + 2],
        rubric=[
            {"name": "识别新定义数列的等差结构（首项 3、公差 2）", "points": 4},
            {"name": f"由求和公式算得 $T_{{{k}}}={ans}$", "points": 4},
        ],
    )


# ==================== 初中物理 (JP) ====================

def _jp01_medium(rng: random.Random) -> dict:
    f = rng.choice([10, 12, 15, 20])
    # 物距 u = 2f 时成等大倒立实像，像距 v = 2f，物像间距 L = 4f
    ans = 4 * f
    return _item(
        stem=f"在“探究凸透镜成像规律”实验中，所用凸透镜的焦距为 $f = {f}\\text{{ cm}}$。当光屏上成倒立、等大的清晰实像时，求蜡烛与光屏之间的距离 $L$。",
        answer=ans,
        solution=f"成倒立等大实像的条件为 $u = v = 2f = {2*f}\\text{{ cm}}$，故蜡烛与光屏间距 $L = u + v = 4f = {ans}\\text{{ cm}}$。",
        distractors=[2 * f, 3 * f, f, 5 * f],
        rubric=[
            {"name": f"判定等大实像条件 $u=v=2f={2*f}\\text{{ cm}}$", "points": 3},
            {"name": f"求得物像间距 $L=u+v={ans}\\text{{ cm}}$", "points": 3},
        ],
        unit="cm",
    )


def _jp02_medium(rng: random.Random) -> dict:
    m = rng.choice([1, 2, 3, 5])
    dt = rng.choice([20, 30, 40, 50])
    # Q = c*m*dt (c_water = 4.2 kJ/(kg*C) -> kJ)
    q_kj = int(round(4.2 * m * dt))
    return _item(
        stem=f"将质量为 $m = {m}\\text{{ kg}}$ 的水加热，水温升高 $\\Delta t = {dt}\\ ^\\circ\\text{{C}}$，已知水的比热容 $c = 4.2\\times 10^3\\text{{ J/(kg}}\\cdot^\\circ\\text{{C)}}$，求水吸收的热量 $Q$（单位 kJ）。",
        answer=q_kj,
        solution=f"由吸热公式 $Q = cm\\Delta t = 4.2\\times 10^3\\times {m}\\times {dt}\\text{{ J}} = {q_kj}\\text{{ kJ}}$。",
        distractors=[q_kj * 10, q_kj // 2, int(round(2.1 * m * dt)), q_kj + 42],
        rubric=[
            {"name": "正确写出吸热公式 $Q=cm\\Delta t$", "points": 2},
            {"name": f"代入数据并换算单位得 $Q={q_kj}\\text{{ kJ}}$", "points": 4},
        ],
        unit="kJ",
    )


def _jp05_hard(rng: random.Random) -> dict:
    h_cm = rng.choice([10, 15, 20, 25, 30])
    # p = rho*g*h (rho=1000, g=10 => p = 1000 * 10 * h_cm/100 = 100 * h_cm Pa)
    p = 100 * h_cm
    return _item(
        stem=f"柱形容器内装有深度为 $h = {h_cm}\\text{{ cm}}$ 的清水（$\\rho_{{\\text{{水}}}} = 1.0\\times 10^3\\text{{ kg/m}}^3,\\ g = 10\\text{{ N/kg}}$），求水对容器底部的压强 $p$。",
        answer=p,
        solution=f"先换算深度 $h = {h_cm}\\text{{ cm}} = {h_cm/100}\\text{{ m}}$，由液体压强公式 $p = \\rho gh = 10^3\\times 10\\times {h_cm/100} = {p}\\text{{ Pa}}$。",
        distractors=[p * 100, p // 10, p * 10, p + 500],
        rubric=[
            {"name": f"将深度换算为标准单位 $h={h_cm/100}\\text{{ m}}$", "points": 2},
            {"name": f"由 $p=\\rho gh$ 算得 ${p}\\text{{ Pa}}$", "points": 4},
        ],
        unit="Pa",
    )


def _jp07_hard(rng: random.Random) -> dict:
    G = rng.choice([240, 300, 360, 480])
    n = rng.choice([2, 3])
    F = G // n + rng.choice([20, 30, 40])
    # 机械效率 eta = G / (n*F) * 100% -> pick exact percentage
    n = 3
    G = rng.choice([240, 360, 480])
    # want G/(3F) = 80% => 3F = G / 0.8 => F = G / 2.4 = 5G/12
    F = (5 * G) // 12
    eta = 80
    if rng.random() < 0.5:
        # 75%: 3F = 4G/3 -> pick G divisible by 9: 270, 360, 450
        G = rng.choice([270, 360, 450])
        F = (4 * G) // 9
        eta = 75
    return _item(
        stem=f"用由 $n={n}$ 段绳子承担动滑轮重的滑轮组匀速提升重 $G={G}\\text{{ N}}$ 的物体，绳子自由端拉力为 $F={F}\\text{{ N}}$。求该滑轮组的机械效率 $\\eta$（填入百分号前的整数数值，如 80）。",
        answer=eta,
        solution=f"滑轮组机械效率 $\\eta = \\frac{{W_{{\\text{{有}}}}}}{{W_{{\\text{{总}}}}}} = \\frac{{Gh}}{{F\\cdot nh}} = \\frac{{{G}}}{{{n}\\times {F}}} \\times 100\\% = {eta}\\%$。",
        distractors=[100 - eta, eta - 10, min(95, eta + 10), 60],
        rubric=[
            {"name": "正确写出滑轮组机械效率公式 $\\eta=\\frac{G}{nF}$", "points": 3},
            {"name": f"代入数据算得 $\\eta={eta}\\%$", "points": 3},
        ],
    )


def _jp08_medium(rng: random.Random) -> dict:
    F = rng.choice([200, 300, 400, 500])
    v = rng.choice([2, 3, 4, 5])
    P = F * v
    return _item(
        stem=f"一台电动小车在水平路面上受 $F = {F}\\text{{ N}}$ 的牵引力，以 $v = {v}\\text{{ m/s}}$ 的速度匀速直线行驶，求牵引力做功的功率 $P$。",
        answer=P,
        solution=f"由功率公式 $P = \\frac{{W}}{{t}} = Fv = {F}\\times {v} = {P}\\text{{ W}}$。",
        distractors=[F // v, P * 2, F + v, P // 2],
        rubric=[
            {"name": "应用功率推导式 $P=Fv$", "points": 2},
            {"name": f"代入算得 $P={P}\\text{{ W}}$", "points": 3},
        ],
        unit="W",
    )


def _jp09_hard(rng: random.Random) -> dict:
    R1 = rng.choice([4, 6, 8, 10])
    R2 = rng.choice([6, 8, 10, 12])
    I = rng.choice([1, 2])
    U = I * (R1 + R2)
    U1 = I * R1
    return _item(
        stem=f"将阻值为 $R_1={R1}\\ \\Omega$ 和 $R_2={R2}\\ \\Omega$ 的两只定值电阻串联接在电压恒为 $U={U}\\text{{ V}}$ 的电源两端，求定值电阻 $R_1$ 两端的电压 $U_1$。",
        answer=U1,
        solution=f"串联总电阻 $R = R_1+R_2 = {R1+R2}\\ \\Omega$，电路电流 $I = \\frac{{U}}{{R}} = {I}\\text{{ A}}$，故 $U_1 = IR_1 = {U1}\\text{{ V}}$。",
        distractors=[U - U1, U, U1 * 2, max(1, U1 - 2)],
        rubric=[
            {"name": f"求串联总电阻 $R={R1+R2}\\ \\Omega$ 与电流 $I={I}\\text{{ A}}$", "points": 3},
            {"name": f"由欧姆定律求得 $U_1=IR_1={U1}\\text{{ V}}$", "points": 3},
        ],
        unit="V",
    )


def _jp11_hard(rng: random.Random) -> dict:
    I = rng.choice([1, 2, 3])
    R = rng.choice([5, 10, 15, 20])
    t = rng.choice([10, 20, 30])
    Q = I * I * R * t
    return _item(
        stem=f"某电热丝电阻 $R={R}\\ \\Omega$，通入恒定电流 $I={I}\\text{{ A}}$，持续通电 $t={t}\\text{{ s}}$，由焦耳定律求电热丝产生的热量 $Q$。",
        answer=Q,
        solution=f"由焦耳定律 $Q = I^2 R t = {I}^2 \\times {R} \\times {t} = {Q}\\text{{ J}}$。",
        distractors=[I * R * t, I * I * R, Q * 2, Q // 2],
        rubric=[
            {"name": "正确写出焦耳定律 $Q=I^2Rt$", "points": 2},
            {"name": f"代入数据算得 $Q={Q}\\text{{ J}}$", "points": 4},
        ],
        unit="J",
    )


# ==================== 高中物理 (SP) ====================

def _sp06_hard(rng: random.Random) -> dict:
    # 天体运动黄金代换 GM=gR^2，第一宇宙速度或轨道周期比 T1/T2 = (r1/r2)^(3/2)
    k = rng.choice([4, 9])  # r2 = k * r1 => T2/T1 = k^(3/2) = 8 or 27
    t1 = rng.choice([2, 3, 4])
    ratio = int(round(k ** 1.5))
    t2 = t1 * ratio
    return _item(
        stem=f"绕同一中心天体做匀速圆周运动的两颗卫星 $A$、$B$，其轨道半径之比为 $r_A : r_B = 1 : {k}$。已知卫星 $A$ 的运行周期 $T_A = {t1}\\text{{ h}}$，利用开普勒第三定律求卫星 $B$ 的运行周期 $T_B$。",
        answer=t2,
        solution=f"由开普勒第三定律 $\\frac{{r_A^3}}{{T_A^2}} = \\frac{{r_B^3}}{{T_B^2}}$ 得 $T_B = T_A \\left(\\frac{{r_B}}{{r_A}}\\right)^{{3/2}} = {t1}\\times {k}^{{3/2}} = {t1}\\times {ratio} = {t2}\\text{{ h}}$。",
        distractors=[t1 * k, t1 * k * k, t1 * int(math.isqrt(k)), t2 + t1],
        rubric=[
            {"name": "列出开普勒第三定律 $\\frac{r_A^3}{T_A^2}=\\frac{r_B^3}{T_B^2}$", "points": 3},
            {"name": f"代入半径比求得 $T_B={t2}\\text{{ h}}$", "points": 4},
        ],
        unit="h",
    )


def _sp09_hard(rng: random.Random) -> dict:
    # 匀强电场加速+电势差做功：qU = 1/2 m v^2
    q_u = rng.choice([2, 4, 8])  # q=2,4,8 (简化比荷) -> 设 U 与 m
    v = rng.choice([4, 6, 8, 10])
    m = rng.choice([2, 4])
    ek = (m * v * v) // 2
    q = rng.choice([1, 2])
    U = ek // q
    return _item(
        stem=f"质量 $m={m}\\times 10^{{-6}}\\text{{ kg}}$、电荷量 $q={q}\\times 10^{{-6}}\\text{{ C}}$ 的带电粒子从静止开始经电势差为 $U$ 的匀强电场加速后，获得速度 $v={v}\\text{{ m/s}}$（忽略重力）。求加速电势差 $U$。",
        answer=U,
        solution=f"由动能定理 $qU = \\frac{{1}}{{2}}mv^2$，得 $U = \\frac{{mv^2}}{{2q}} = \\frac{{{m}\\times {v}^2}}{{2\\times {q}}} = {U}\\text{{ V}}$。",
        distractors=[U * 2, U // 2, m * v // q, U + v],
        rubric=[
            {"name": "列出电场加速动能定理 $qU=\\frac{1}{2}mv^2$", "points": 3},
            {"name": f"代入数据算得 $U={U}\\text{{ V}}$", "points": 4},
        ],
        unit="V",
    )


def _sp14_hard(rng: random.Random) -> dict:
    # 理想变压器：U1/U2 = n1/n2, I1/I2 = n2/n1, P1 = P2
    k = rng.choice([2, 4, 5, 10])
    u2 = rng.choice([22, 36, 44, 55])
    u1 = k * u2
    r_load = rng.choice([11, 18, 22])
    if u2 % r_load != 0:
        u2 = r_load * rng.choice([2, 3, 4])
        u1 = k * u2
    i2 = u2 // r_load
    p_in = u2 * i2
    return _item(
        stem=f"一理想变压器原、副线圈匝数比为 $n_1 : n_2 = {k} : 1$，原线圈接入有效值 $U_1 = {u1}\\text{{ V}}$ 的正弦交流电，副线圈接阻值 $R = {r_load}\\ \\Omega$ 的纯电阻负载。求原线圈的输入功率 $P_1$。",
        answer=p_in,
        solution=f"由变压比 $\\frac{{U_1}}{{U_2}} = \\frac{{n_1}}{{n_2}}$ 得 $U_2 = {u2}\\text{{ V}}$；副线圈输出功率 $P_2 = \\frac{{U_2^2}}{{R}} = {p_in}\\text{{ W}}$；理想变压器 $P_1 = P_2 = {p_in}\\text{{ W}}$。",
        distractors=[p_in * k, p_in // k if p_in >= k else p_in + k, u2 * r_load, u1 * i2],
        rubric=[
            {"name": f"由变压比求得副线圈电压有效值 $U_2={u2}\\text{{ V}}$", "points": 3},
            {"name": f"由 $P_1=P_2=U_2^2/R$ 求得输入功率 $P_1={p_in}\\text{{ W}}$", "points": 4},
        ],
        unit="W",
    )


def _sp15_medium(rng: random.Random) -> dict:
    # 理想气体等温变化玻意耳定律 p1 V1 = p2 V2
    p1 = rng.choice([100, 120, 150, 200])
    v1 = rng.choice([2, 3, 4, 6])
    v2 = rng.choice([1, 2, 3])
    while (p1 * v1) % v2 != 0 or v2 == v1:
        v2 = 2
        v1 = 4
    p2 = (p1 * v1) // v2
    return _item(
        stem=f"一定质量的理想气体在温度不变的条件下，初态压强 $p_1 = {p1}\\text{{ kPa}}$、体积 $V_1 = {v1}\\text{{ L}}$，缓慢压缩至体积 $V_2 = {v2}\\text{{ L}}$，求末态气体压强 $p_2$。",
        answer=p2,
        solution=f"由玻意耳定律 $p_1 V_1 = p_2 V_2$ 得 $p_2 = \\frac{{{p1}\\times {v1}}}{{{v2}}} = {p2}\\text{{ kPa}}$。",
        distractors=[(p1 * v2) // v1 if v1 else p1, p1 + v1 * 10, p2 // 2, p2 * 2],
        rubric=[
            {"name": "写出等温过程玻意耳定律 $p_1 V_1 = p_2 V_2$", "points": 3},
            {"name": f"代入数据算得 $p_2={p2}\\text{{ kPa}}$", "points": 3},
        ],
        unit="kPa",
    )


# ==================== 初中化学 (JC) ====================

def _jc02_medium(rng: random.Random) -> dict:
    # 质量守恒定律密闭容器反应计算：A + B -> C + D
    mA = rng.choice([10, 16, 20, 24])
    mB = rng.choice([8, 12, 18, 22])
    mC = rng.choice([6, 10, 14])
    mD = mA + mB - mC
    return _item(
        stem=f"密闭容器内发生反应 $A + B \\rightarrow C + D$。若 ${mA}\\text{{ g}}$ 物质 $A$ 与 ${mB}\\text{{ g}}$ 物质 $B$ 恰好完全反应，生成 ${mC}\\text{{ g}}$ 物质 $C$，依据质量守恒定律求生成物质 $D$ 的质量。",
        answer=mD,
        solution=f"依据质量守恒定律，参加反应的各物质质量总和等于生成的各物质质量总和：$m_D = {mA} + {mB} - {mC} = {mD}\\text{{ g}}$。",
        distractors=[mA + mB + mC, abs(mA - mB) + mC, mD + 4, max(1, mD - 4)],
        rubric=[
            {"name": "正确表述并列出质量守恒关系 $m_A+m_B=m_C+m_D$", "points": 3},
            {"name": f"算得 $m_D={mD}\\text{{ g}}$", "points": 3},
        ],
        unit="g",
    )


def _jc04_hard(rng: random.Random) -> dict:
    # 溶液稀释与溶质质量分数计算：将 m1 g 浓度 w1% 的溶液稀释成 w2% 需要加水质量
    w1, w2 = rng.choice([(20, 10), (30, 10), (20, 5), (25, 10)])
    m1 = rng.choice([40, 50, 100])
    # m1 * w1 = (m1 + m_water) * w2 => m_water = m1 * (w1 - w2) / w2
    if (m1 * (w1 - w2)) % w2 != 0:
        m1 = 100
    m_water = (m1 * (w1 - w2)) // w2
    return _item(
        stem=f"实验室需将 ${m1}\\text{{ g}}$ 溶质质量分数为 ${w1}\\%$ 的氯化钠溶液稀释为 ${w2}\\%$ 的稀溶液，求需要加入蒸馏水的质量。",
        answer=m_water,
        solution=f"稀释前后溶质质量不变：${m1}\\times {w1}\\% = ({m1}+m_{{\\text{{水}}}})\\times {w2}\\%$，解得需加水 $m_{{\\text{{水}}}} = {m_water}\\text{{ g}}$。",
        distractors=[m1 + m_water, m_water // 2, m1 * w1 // 100, m_water + 20],
        rubric=[
            {"name": "抓住稀释前后溶质质量守恒列方程", "points": 3},
            {"name": f"算得需加蒸馏水 ${m_water}\\text{{ g}}$", "points": 3},
        ],
        unit="g",
    )


def _jc08_hard(rng: random.Random) -> dict:
    # 碳酸钙与稀盐酸反应：CaCO3(100) + 2HCl -> CaCl2 + H2O + CO2(44)
    n = rng.choice([1, 2, 3, 4])
    m_caco3 = 25 * n  # 25, 50, 75, 100 g
    m_co2 = 11 * n  # 11, 22, 33, 44 g
    return _item(
        stem=f"将含碳酸钙 ${m_caco3}\\text{{ g}}$ 的石灰石样品（杂质不与酸反应）与足量稀盐酸充分反应（$\\ce{{CaCO3 + 2HCl = CaCl2 + H2O + CO2 ^}}$），求理论上生成 $\\ce{{CO2}}$ 气体的质量（已知 $M(\\ce{{CaCO3}})=100,\\ M(\\ce{{CO2}})=44$）。",
        answer=m_co2,
        solution=f"由化学方程式质量比 $\\frac{{100}}{{44}} = \\frac{{{m_caco3}}}{{m(\\ce{{CO2}})}}$，解得 $m(\\ce{{CO2}}) = {m_co2}\\text{{ g}}$。",
        distractors=[m_co2 * 2, m_caco3 - m_co2, m_co2 + 11, max(2, m_co2 - 5)],
        rubric=[
            {"name": "写出化学方程式并标出 $\\ce{CaCO3}$ 与 $\\ce{CO2}$ 质量比 $100:44$", "points": 3},
            {"name": f"列比例式求得生成 $\\ce{{CO2}}$ 质量为 ${m_co2}\\text{{ g}}$", "points": 4},
        ],
        unit="g",
    )


# ==================== 高中化学 (SC) ====================

def _sc01_medium(rng: random.Random) -> dict:
    # 物质的量浓度配制：配制 V mL c mol/L 的 NaOH(M=40) 溶液需称量 NaOH 质量
    c = rng.choice([1, 2, 3])
    v_ml = rng.choice([250, 500])
    # m = c * (v_ml/1000) * 40
    m = (c * v_ml * 40) // 1000
    return _item(
        stem=f"实验室需配制 ${v_ml}\\text{{ mL}}$ 浓度为 ${c}\\text{{ mol/L}}$ 的 $\\ce{{NaOH}}$ 溶液（$M(\\ce{{NaOH}})=40\\text{{ g/mol}}$），求需用托盘天平称取 $\\ce{{NaOH}}$ 固体的质量。",
        answer=m,
        solution=f"溶质物质的量 $n = cV = {c}\\times {v_ml/1000} = {c*v_ml/1000:g}\\text{{ mol}}$，故质量 $m = nM = {m}\\text{{ g}}$。",
        distractors=[m * 2, m // 2, c * 40, m + 10],
        rubric=[
            {"name": f"将体积换算为 ${v_ml/1000}\\text{{ L}}$ 并算得 $n=cV$", "points": 3},
            {"name": f"由 $m=nM$ 求得需称取 ${m}\\text{{ g}}$", "points": 3},
        ],
        unit="g",
    )


def _sc07_hard(rng: random.Random) -> dict:
    # 常温下强酸强碱混合 pH 或水的离子积 Kw=10^-14 计算
    ph = rng.choice([2, 3, 4])
    # 稀释 100 倍（体积变为 100 倍）后强酸 pH = ph + 2
    ans = ph + 2
    return _item(
        stem=f"常温下，将 $\\text{{pH}} = {ph}$ 的稀盐酸溶液加水稀释至原体积的 $100$ 倍（忽略体积变化），求稀释后溶液的 $\\text{{pH}}$。",
        answer=ans,
        solution=f"盐酸为强酸完全电离，稀释 $100$ 倍后 $c(\\ce{{H+}})$ 变为原来的 $10^{{-2}}$，故 $\\text{{pH}} = {ph} + \\lg 100 = {ans}$。",
        distractors=[ph + 1, ph * 2, 14 - ans, ph + 3],
        rubric=[
            {"name": "判断强酸完全电离，$c(\\ce{H+})$ 缩小为原来的 $1/100$", "points": 3},
            {"name": f"计算 $\\text{{pH}} = -\\lg c(\\ce{{H+}}) = {ans}$", "points": 3},
        ],
    )


def _sc10_hard(rng: random.Random) -> dict:
    # 氧化还原滴定定量计算：MnO4- + 5Fe2+ + 8H+ = Mn2+ + 5Fe3+ + 4H2O
    c_mn = rng.choice([1, 2])  # 0.01*c_mn -> use integer mmol
    v_mn = rng.choice([10, 20, 25])  # mL of 0.02 mol/L KMnO4 -> n_MnO4 = 0.02 * v_mn mmol = 0.2*v_mn / 10
    # Keep exact integer mmol: n(KMnO4) = k mmol => n(Fe2+) = 5k mmol
    k = rng.choice([2, 3, 4, 5, 6])
    n_fe = 5 * k
    return _item(
        stem=f"【滴定定量分析】在酸性条件下，用 $\\ce{{KMnO4}}$ 标准溶液滴定待测液中的 $\\ce{{Fe^2+}}$，反应为 $\\ce{{MnO4^- + 5Fe^2+ + 8H+ = Mn^2+ + 5Fe^3+ + 4H2O}}$。若达到滴定终点时恰好消耗 $\\ce{{KMnO4}}$ 的物质的量为 ${k}\\text{{ mmol}}$，求待测液中 $\\ce{{Fe^2+}}$ 的物质的量（单位 mmol）。",
        answer=n_fe,
        solution=f"由离子方程式计量数之比 $n(\\ce{{Fe^2+}}) = 5\\,n(\\ce{{MnO4^-}}) = 5\\times {k} = {n_fe}\\text{{ mmol}}$。",
        distractors=[k, 3 * k, 8 * k, n_fe + 5],
        rubric=[
            {"name": "依据电子守恒确定计量关系 $\\ce{MnO4^-} \\sim 5\\ce{Fe^2+}$", "points": 3},
            {"name": f"求得 $n(\\ce{{Fe^2+}}) = {n_fe}\\text{{ mmol}}$", "points": 4},
        ],
        unit="mmol",
    )


# ==================== 初中生物 (JB) ====================

def _jb02_medium(rng: random.Random) -> dict:
    resp = rng.choice([2, 3, 4, 5])
    net = rng.choice([6, 8, 10, 12])
    gross = resp + net
    return _item(
        stem=f"某绿色植物在黑暗条件下的呼吸作用消耗速率为 ${resp}\\text{{ mg/h}}$（以 $\\ce{{CO2}}$ 计），在适宜光照下的净光合吸收速率为 ${net}\\text{{ mg/h}}$。求该植物在此时光照下的真正（总）光合作用速率。",
        answer=gross,
        solution=f"真正光合速率 $=$ 净光合速率 $+$ 呼吸速率 $= {net} + {resp} = {gross}\\text{{ mg/h}}$。",
        distractors=[net - resp, net, resp, gross + resp],
        rubric=[
            {"name": "写出总光合、净光合与呼吸速率的关系式", "points": 3},
            {"name": f"算得真正光合速率为 ${gross}\\text{{ mg/h}}$", "points": 3},
        ],
    )


def _jb06_medium(rng: random.Random) -> dict:
    # 杂合子 Aa x Aa 后代显性/隐性比例计算（百分比整数）
    ask_dom = rng.choice([True, False])
    ans = 75 if ask_dom else 25
    target = "显性性状" if ask_dom else "隐性性状"
    return _item(
        stem=f"已知人类某相对性状由常染色体上一对等位基因 $A/a$ 控制，显性基因 $A$ 对隐性基因 $a$ 完全显性。若一对表现正常的杂合子夫妇（基因型均为 $Aa$）生育子女，求其子女表现为{target}的理论百分比（填入百分号前的整数，如 50）。",
        answer=ans,
        solution=f"亲代 $Aa \\times Aa$，子代基因型及比例为 $AA:Aa:aa = 1:2:1$，其中显性占 $75\\%$、隐性占 $25\\%$，故{target}占 ${ans}\\%$。",
        distractors=[100 - ans, 50, 0, 100],
        rubric=[
            {"name": "写出遗传图解 $Aa\\times Aa \\rightarrow 1AA:2Aa:1aa$", "points": 3},
            {"name": f"正确求得{target}概率为 ${ans}\\%$", "points": 3},
        ],
    )


# ==================== 高中生物 (SB) ====================

def _sb04_hard(rng: random.Random) -> dict:
    n2 = rng.choice([4, 6, 8, 12, 16])  # 2n chromosomes
    # 有丝分裂后期染色体数 = 4n = 2 * n2
    ans = 2 * n2
    return _item(
        stem=f"已知某二倍体动物体细胞染色体数为 $2n = {n2}$ 条，求该动物体细胞在有丝分裂后期时细胞内的染色体总数（单位：条）。",
        answer=ans,
        solution=f"有丝分裂后期着丝粒分裂，姐妹染色单体分开成为染色体，细胞内染色体数目暂时加倍为 $4n = 2\\times {n2} = {ans}$ 条。",
        distractors=[n2, n2 // 2, 4 * n2, ans - 2],
        rubric=[
            {"name": "说明有丝分裂后期着丝粒分裂导致染色体数目加倍", "points": 3},
            {"name": f"求得染色体数为 ${ans}$ 条", "points": 3},
        ],
    )


def _sb07_hard(rng: random.Random) -> dict:
    # DNA 半保留复制第 k 代含母链的 DNA 分子占比 / 碱基数计算
    # DNA 分子含 2N 个碱基，其中 A = a 个 => C = N - a，复制 k 次需游离胞嘧啶 (2^k - 1)*C
    a_cnt = rng.choice([100, 150, 200, 300])
    total = rng.choice([1000, 1200, 1600])
    c_cnt = total // 2 - a_cnt
    k = rng.choice([2, 3])
    need_c = ((2**k) - 1) * c_cnt
    return _item(
        stem=f"某双链 DNA 分子共含碱基 ${total}$ 个，其中腺嘌呤（A）有 ${a_cnt}$ 个。该 DNA 分子连续半保留复制 ${k}$ 次，求此过程共需要消耗游离的胞嘧啶脱氧核苷酸（C）多少个？",
        answer=need_c,
        solution=f"由碱基互补配对原则 $A=T={a_cnt}$，故 $C=G=\\frac{{{total}}}{{2}}-{a_cnt}={c_cnt}$ 个。复制 ${k}$ 次共需游离 C 为 $(2^{{{k}}}-1)\\times {c_cnt} = {need_c}$ 个。",
        distractors=[(2**k) * c_cnt, k * c_cnt, ((2**k) - 1) * a_cnt, c_cnt],
        rubric=[
            {"name": f"由 $A+C=\\frac{{1}}{{2}}$ 总碱基数求得 $C={c_cnt}$", "points": 3},
            {"name": f"代入公式 $(2^{{{k}}}-1)\\cdot C$ 求得 ${need_c}$ 个", "points": 4},
        ],
    )


def _sb11_hard(rng: random.Random) -> dict:
    # 生态系统能量传递效率（10%~20%）：最高传递效率20%流向第三营养级
    e1 = rng.choice([500, 1000, 1500, 2000, 2500])
    # 按 20% 传递两级（第一 -> 第三营养级）：E3_max = e1 * 0.2 * 0.2 = e1 / 25
    ans = e1 // 25
    return _item(
        stem=f"某草原生态系统中生产者固定的太阳能总量为 ${e1}\\text{{ kJ}}$，按能量传递效率最高值 $20\\%$ 计算，第三营养级生物最多可同化的能量为多少（单位 kJ）？",
        answer=ans,
        solution=f"能量沿食物链逐级递减，第一营养级到第三营养级经过 2 次传递，最多同化能量 $E_3 = {e1}\\times 20\\%\\times 20\\% = {ans}\\text{{ kJ}}$。",
        distractors=[e1 // 5, e1 // 100, e1 // 10, ans * 2],
        rubric=[
            {"name": "确定第一至第三营养级经过两次能量传递且最高效率取 $20\\%$", "points": 3},
            {"name": f"算得 $E_3={e1}\\times 0.2^2={ans}\\text{{ kJ}}$", "points": 3},
        ],
        unit="kJ",
    )


def build_extra_tiered_templates(TierTemplateCls) -> dict[str, list]:
    """Build extended multi-step templates mapped by node code."""
    raw = {
        "JM-02": [("medium", 1, 66, "calculation", "", _jm02_medium)],
        "JM-03": [("medium", 2, 62, "calculation", "", _jm03_medium)],
        "JM-04": [("medium", 1, 64, "calculation", "", _jm04_medium)],
        "JM-06": [("medium", 2, 60, "calculation", "km/h", _jm06_medium)],
        "JM-07": [("medium", 3, 62, "calculation", "", _jm07_medium)],
        "JM-08": [("hard", 4, 48, "calculation", "", _jm08_hard)],
        "JM-11": [("medium", 2, 64, "calculation", "cm", _jm11_medium)],
        "JM-12": [("hard", 3, 50, "calculation", "cm", _jm12_hard)],
        "JM-13": [("medium", 3, 66, "calculation", "cm^2", _jm13_medium)],
        "JM-16": [("medium", 4, 65, "calculation", "", _jm16_medium)],
        "SM-01": [("medium", 1, 68, "calculation", "", _sm01_medium)],
        "SM-03": [("medium", 1, 64, "calculation", "", _sm03_medium)],
        "SM-04": [("medium", 1, 65, "calculation", "", _sm04_medium)],
        "SM-05": [("hard", 4, 46, "calculation", "", _sm05_hard)],
        "SM-07": [("medium", 1, 62, "calculation", "", _sm07_medium)],
        "SM-09": [("medium", 2, 64, "calculation", "", _sm09_medium)],
        "SM-11": [("hard", 4, 48, "calculation", "", _sm11_hard)],
        "SM-13": [("hard", 2, 50, "calculation", "", _sm13_hard)],
        "SM-17": [("medium", 5, 62, "calculation", "", _sm17_medium)],
        "SM-18": [("hard", 5, 48, "calculation", "", _sm18_hard)],
        "SM-40": [("hard", 5, 40, "calculation", "", _sm40_hard)],
        "JP-01": [("medium", 1, 66, "calculation", "cm", _jp01_medium)],
        "JP-02": [("medium", 3, 65, "calculation", "kJ", _jp02_medium)],
        "JP-05": [("hard", 2, 52, "calculation", "Pa", _jp05_hard)],
        "JP-07": [("hard", 2, 48, "calculation", "", _jp07_hard)],
        "JP-08": [("medium", 2, 66, "calculation", "W", _jp08_medium)],
        "JP-09": [("hard", 3, 50, "calculation", "V", _jp09_hard)],
        "JP-11": [("hard", 3, 50, "calculation", "J", _jp11_hard)],
        "SP-06": [("hard", 2, 48, "calculation", "h", _sp06_hard)],
        "SP-09": [("hard", 3, 46, "calculation", "V", _sp09_hard)],
        "SP-14": [("hard", 5, 46, "calculation", "W", _sp14_hard)],
        "SP-15": [("medium", 6, 60, "calculation", "kPa", _sp15_medium)],
        "JC-02": [("medium", 1, 68, "calculation", "g", _jc02_medium)],
        "JC-04": [("hard", 2, 52, "calculation", "g", _jc04_hard)],
        "JC-08": [("hard", 2, 48, "calculation", "g", _jc08_hard)],
        "SC-01": [("medium", 1, 66, "calculation", "g", _sc01_medium)],
        "SC-07": [("hard", 3, 48, "calculation", "", _sc07_hard)],
        "SC-10": [("hard", 5, 45, "calculation", "mmol", _sc10_hard)],
        "JB-02": [("medium", 1, 64, "calculation", "", _jb02_medium)],
        "JB-06": [("medium", 4, 62, "calculation", "", _jb06_medium)],
        "SB-04": [("hard", 1, 50, "calculation", "", _sb04_hard)],
        "SB-07": [("hard", 2, 46, "calculation", "", _sb07_hard)],
        "SB-11": [("hard", 4, 48, "calculation", "kJ", _sb11_hard)],
    }
    out: dict[str, list] = {}
    for code, specs in raw.items():
        out[code] = [
            TierTemplateCls(code=code, tier=t, book=bk, p_estimate=p, question_style=st, unit=u, generator=fn)
            for t, bk, p, st, u, fn in specs
        ]
    return out
