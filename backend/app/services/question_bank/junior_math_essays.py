"""Junior Math 4 blank-slot multi-part essay templates (JM-08, JM-34, JM-33, JM-09).

Each node provides TWO independent 3-part approaches (A and B) so both initial
essay generation and bidirectional replacement succeed cleanly with full rubrics.
"""

from __future__ import annotations

import math
import random

from .common import mp, sq


def _fmt_frac(num: int, den: int) -> str:
    g = math.gcd(abs(num), abs(den))
    n, d = num // g, den // g
    return str(n) if d == 1 else f"\\dfrac{{{n}}}{{{d}}}"


# ---------------- JM-08 反比例函数图像与 k 的几何意义 ----------------
def _jm08_essay_1(rng: random.Random):
    a, b = rng.choice([(2, 6), (3, 4), (2, 8), (4, 6)])
    k = a * b
    x_p = 2 * a
    y_p = b // 2
    area_tri = k * 3 // 4
    stem = (
        f"在平面直角坐标系中，反比例函数 $y=\\dfrac{{k}}{{x}}\\ (x\\ne 0)$ 的图像在第一象限的分支经过点 $A({a},{b})$ 与点 $P({x_p},m)$。"
        "过点 $A$ 分别作 $x$ 轴、$y$ 轴的垂线，垂足为 $B,C$；过点 $P$ 作 $PD\\perp x$ 轴于点 $D$。"
    )
    subs = [
        sq(
            "求反比例函数的解析式及矩形 $OBAC$ 的面积。",
            f"y = {k}/x；矩形 OBAC 的面积为 {k}。",
            3,
            "text",
            rubric=[
                (f"代入点 A({a},{b}) 求得 k={k}", 2),
                (f"写出解析式 y={k}/x 并得矩形面积 S=|k|={k}", 1),
            ],
        ),
        sq(
            "求 $m$ 的值及 $\\triangle OAP$ 的面积。",
            f"m = {y_p}；△OAP 的面积为 {area_tri}。",
            4,
            "text",
            rubric=[
                (f"代入 x={x_p} 求得 m={y_p}", 1),
                ("证明 S△OAP = S梯形ABDP（利用 S△OAB = S△OPD = k/2）", 2),
                (f"算出梯形面积 (1/2)({b}+{y_p})({x_p}-{a}) = {area_tri}", 1),
            ],
        ),
        sq(
            "若点 $Q$ 在该反比例函数第三象限分支上运动，过 $Q$ 向两坐标轴作垂线所围矩形面积是否仍等于 $|k|$？某同学说“因为 $k>0$，所以 $y$ 随 $x$ 的增大而减小”，指出这句话的遗漏条件并举反例说明。",
            f"面积仍等于 {k}；该同学漏掉了“在每个象限内”的前提，例如点 (-1,-{k}) 与点 (1,{k}) 满足 -1 < 1 但 -{k} < {k}，此时 x 增大而 y 也增大。",
            5,
            "text",
            rubric=[
                (f"指出第三象限矩形面积仍为 |k|={k}", 1),
                ("明确指出缺少“在每个象限内（或同一分支上）”的限定条件", 2),
                ("构造跨越第一、三象限的具体反例验证", 2),
            ],
        ),
    ]
    sol = (
        f"（1）将 $A({a},{b})$ 代入 $y=k/x$ 得 $k={k}$，解析式为 $y=\\dfrac{{{k}}}{{x}}$；由 $k$ 的几何意义，矩形 $OBAC$ 面积为 $|k|={k}$。"
        f"（2）$m={k}/{x_p}={y_p}$；因 $S_{{\\triangle OAB}}=S_{{\\triangle OPD}}=\\dfrac{{k}}{{2}}$，故 $S_{{\\triangle OAP}}=S_{{\\text{{梯形}}ABDP}}=\\dfrac12({b}+{y_p})({x_p}-{a})={area_tri}$。"
        f"（3）第三象限任一点 $Q(x,y)$ 满足 $|x|\\cdot|y|=|xy|=|k|={k}$，面积不变。反比例函数的单调性只在每个象限内成立，跨越象限时如 $x_1=-1<x_2=1$ 却有 $y_1=-{k}<y_2={k}$，故原表述错误。"
    )
    return mp(stem, subs, sol, tags=["数形结合", "逻辑推理"])


def _jm08_essay_2(rng: random.Random):
    k, x1, x2, y_cap, x_min_int = rng.choice(
        [
            (120, 10, 15, 7, 18),
            (240, 12, 20, 11, 22),
            (180, 10, 18, 11, 17),
        ]
    )
    y1, y2 = k // x1, k // x2
    stem = (
        f"社区计划修建一座面积恒为 ${k}\\text{{ m}}^2$ 的矩形苗圃，设矩形的一边长为 $x\\text{{ m}}$，邻边长为 $y\\text{{ m}}$。"
    )
    subs = [
        sq(
            "写出 $y$ 关于 $x$ 的函数解析式及自变量 $x$ 的取值范围。",
            f"y = {k}/x（x > 0）。",
            3,
            "text",
            rubric=[
                (f"由面积 xy={k} 写出 y={k}/x", 2),
                ("正确标明实际背景下的定义域 x > 0", 1),
            ],
        ),
        sq(
            f"若受场地限制边长 $x$ 满足 ${x1}\\le x\\le {x2}$，求邻边长 $y$ 的取值范围。",
            f"{y2} ≤ y ≤ {y1}。",
            4,
            "text",
            rubric=[
                ("说明 k>0 且 x>0 时 y 随 x 增大而减小", 2),
                (f"分别代入端点 x={x1}、x={x2} 求得 {y2} ≤ y ≤ {y1}", 2),
            ],
        ),
        sq(
            f"若施工要求邻边 $y$ 不超过 ${y_cap}\\text{{ m}}$ 且 $x$ 取整数，求 $x$ 至少应为多少米？并说明为什么求整数下界时不能对 $\\dfrac{{{k}}}{{{y_cap}}}$ 四舍五入。",
            f"至少为 {x_min_int} m；因为 x ≥ {k}/{y_cap} ≈ {k / y_cap:.2f}，若四舍五入向下舍去会使 x 偏小导致 y > {y_cap} m 不达标，必须向上取整。",
            5,
            "text",
            rubric=[
                (f"列不等式 {k}/x ≤ {y_cap} 解得 x ≥ {k}/{y_cap}", 2),
                (f"向上取整得最小整数 x = {x_min_int} m", 2),
                ("说明向下舍入会导致 y 超过上限故须向上取整", 1),
            ],
        ),
    ]
    sol = (
        f"（1）由矩形面积公式 $xy={k}$ 得 $y=\\dfrac{{{k}}}{{x}}\\ (x>0)$。"
        f"（2）在第一象限内 $y$ 随 $x$ 增大而减小，当 $x={x1}$ 时 $y={y1}$，当 $x={x2}$ 时 $y={y2}$，故 ${y2}\\le y\\le {y1}$。"
        f"（3）由 $\\dfrac{{{k}}}{{x}}\\le {y_cap}$ 得 $x\\ge\\dfrac{{{k}}}{{{y_cap}}}\\approx{k / y_cap:.2f}$，取整数至少为 ${x_min_int}\\text{{ m}}$；若四舍五入取小整数，会使 $y>{y_cap}\\text{{ m}}$ 违反限值。"
    )
    return mp(stem, subs, sol, tags=["数学建模", "数学运算"])


# ---------------- JM-34 反比例与直线交点求解析式及面积转化 ----------------
def _jm34_essay_1(rng: random.Random):
    x1, x2 = rng.choice([(2, -4), (2, -6), (1, -3)])
    b = -(x1 + x2)
    k = -x1 * x2
    y1, y2 = x1 + b, x2 + b
    area = b * (x1 - x2) // 2
    stem = (
        f"一次函数 $y=x+b$ 与反比例函数 $y=\\dfrac{{k}}{{x}}$ 的图像相交于点 $A({x1},{y1})$ 和第三象限的点 $B({x2},n)$，直线 $AB$ 与 $y$ 轴交于点 $C$。"
    )
    subs = [
        sq(
            "求一次函数与反比例函数的解析式，以及点 $B$ 的坐标。",
            f"一次函数 y = x + {b}，反比例函数 y = {k}/x，点 B({x2},{y2})。",
            3,
            "text",
            rubric=[
                (f"代入 A({x1},{y1}) 求得 b={b}、k={k}", 2),
                (f"求出 B({x2},{y2})", 1),
            ],
        ),
        sq(
            "求 $\\triangle AOB$ 的面积。",
            f"△AOB 的面积为 {area}。",
            4,
            "text",
            rubric=[
                (f"求出直线与 y 轴交点 C(0,{b})", 1),
                ("拆分面积 S△AOB = S△AOC + S△BOC = (1/2)|OC|(|x_A|+|x_B|)", 2),
                (f"代入算得面积 = {area}", 1),
            ],
        ),
        sq(
            (
                r"结合图像直接写出不等式 $x+b>\dfrac{k}{x}$ 的解集；"
                f"并说明若漏写 $x<0$ 或把两段合并为 $x>{x2}$ 为何错误。"
            ),
            f"解集为 {x2} < x < 0 或 x > {x1}；因为在 x=0 处反比例函数无意义且在 (0,{x1}) 区间内反比例函数图像位于直线上方，故必须以 x=0 为界分两段表示。",
            5,
            "text",
            rubric=[
                (f"完整写出两段解集 {x2} < x < 0 或 x > {x1}", 3),
                ("指出 x=0 无定义且 0 < x < x_A 时直线在反比例图像下方", 2),
            ],
        ),
    ]
    sol = (
        f"（1）代入 $A({x1},{y1})$ 得 $b={b},k={k}$，解析式为 $y=x+{b}$ 和 $y=\\dfrac{{{k}}}{{x}}$；令 $x={x2}$ 得 $B({x2},{y2})$。"
        f"（2）直线与 $y$ 轴交于 $C(0,{b})$，$S_{{\\triangle AOB}}=\\dfrac12\\times {b}\\times(|{x1}|+|{x2}|)={area}$。"
        f"（3）观察直线位于反比例函数图像上方的区段得 ${x2}<x<0$ 或 $x>{x1}$；$x=0$ 不在定义域内且 $0<x<{x1}$ 时反比例图像更高，不可合并。"
    )
    return mp(stem, subs, sol, tags=["数形结合", "分类讨论"])


def _jm34_essay_2(rng: random.Random):
    x1, x2 = rng.choice([(2, 4), (2, 6), (1, 3)])
    b = x1 + x2
    k = x1 * x2
    y1, y2 = x2, x1
    area = (x2 * x2 - x1 * x1) // 2
    xp_num, xp_den = x1 * x1 + x2 * x2, x1 + x2
    g_xp = math.gcd(xp_num, xp_den)
    xp_n, xp_d = xp_num // g_xp, xp_den // g_xp
    xp_tex = _fmt_frac(xp_num, xp_den)
    xp_plain = str(xp_n) if xp_d == 1 else f"{xp_n}/{xp_d}"
    stem = (
        f"直线 $y=-x+b$ 与反比例函数 $y=\\dfrac{{k}}{{x}}\\ (x>0)$ 的图像相交于第一象限两点 $A({x1},{y1})$ 和 $B({x2},m)$。"
    )
    subs = [
        sq(
            "求一次函数与反比例函数的解析式，以及点 $B$ 的坐标。",
            f"一次函数 y = -x + {b}，反比例函数 y = {k}/x，点 B({x2},{y2})。",
            3,
            "text",
            rubric=[
                (f"代入 A({x1},{y1}) 求得 b={b}、k={k}", 2),
                (f"求出 B({x2},{y2})", 1),
            ],
        ),
        sq(
            "求 $\\triangle OAB$ 的面积。",
            f"△OAB 的面积为 {area}。",
            4,
            "text",
            rubric=[
                (f"求直线与两轴交点 C(0,{b})、D({b},0)", 1),
                ("用割补法 S△OAB = S△OCD − S△OAC − S△OBD", 2),
                (f"算得 S△OAB = {area}", 1),
            ],
        ),
        sq(
            "在 $x$ 轴上是否存在一点 $P$，使 $PA+PB$ 的值最小？若存在，求点 $P$ 的坐标并说明作图依据。",
            f"存在；作点 A({x1},{y1}) 关于 x 轴的对称点 A'({x1},-{y1})，连接 A'B 与 x 轴交点即为 P({xp_plain}, 0)。",
            5,
            "text",
            rubric=[
                (f"作点 A 关于 x 轴对称点 A'({x1},-{y1}) 并说明两点之间线段最短", 2),
                ("写出直线 A'B 解析式并令 y=0 求解", 2),
                (f"准确求得 P({xp_plain}, 0)", 1),
            ],
        ),
    ]
    sol = (
        f"（1）由 $A({x1},{y1})$ 得 $b={b},k={k}$，解析式为 $y=-x+{b}$ 与 $y=\\dfrac{{{k}}}{{x}}$，进而 $B({x2},{y2})$。"
        f"（2）直线与坐标轴交于 $C(0,{b}),D({b},0)$，$S_{{\\triangle OAB}}=\\dfrac12\\times{b}^2-\\dfrac12\\times{b}\\times{x1}-\\dfrac12\\times{b}\\times{y2}={area}$。"
        f"（3）作 $A$ 关于 $x$ 轴的对称点 $A'({x1},-{y1})$，由 $PA+PB=PA'+PB\\ge A'B$，直线 $A'B$ 与 $x$ 轴交点为 $P\\left({xp_tex},0\\right)$。"
    )
    return mp(stem, subs, sol, tags=["数形结合", "几何直观"])


# ---------------- JM-33 垂径定理构造直角三角形与圆内接四边形 ----------------
def _jm33_essay_1(rng: random.Random):
    d, h, R = rng.choice([(3, 4, 5), (6, 8, 10), (5, 12, 13)])
    sag = R - d
    ab = 2 * h
    area = h * sag
    ac_sq = h * h + sag * sag
    stem = (
        f"如图，在 $\\odot O$ 中，半径 $R={R}$，弦 $AB$ 的弦心距 $OD={d}$（$OD\\perp AB$ 于点 $D$），延长 $OD$ 交 $\\odot O$ 于点 $C$。"
    )
    subs = [
        sq(
            "求弦 $AB$ 的长和弓形高 $CD$ 的长。",
            f"AB = {ab}，CD = {sag}。",
            3,
            "text",
            rubric=[
                (f"在 Rt△OAD 中用勾股定理求得 AD = {h}", 1),
                (f"由垂径定理得 AB = 2AD = {ab}", 1),
                (f"求得 CD = R − OD = {sag}", 1),
            ],
        ),
        sq(
            "连接 $AC,BC$，求 $\\triangle ABC$ 的面积与 $AC^2$ 的值。",
            f"S△ABC = {area}，AC² = {ac_sq}。",
            4,
            "text",
            rubric=[
                (f"由 S△ABC = (1/2)·AB·CD 算得 {area}", 2),
                (f"在 Rt△ADC 中由勾股定理算得 AC² = {h}² + {sag}² = {ac_sq}", 2),
            ],
        ),
        sq(
            "若点 $E$ 是 $\\odot O$ 上异于 $A,B$ 的任意一点，记圆心角 $\\angle AOB=2\\alpha$，用含 $\\alpha$ 的式子表示 $\\angle AEB$ 的度数，并说明理由。",
            "当点 E 在优弧 AB 上时 ∠AEB = α；当点 E 在劣弧 AB 上时 ∠AEB = 180° − α（由圆周角定理及圆内接四边形对角互补可得）。",
            5,
            "text",
            rubric=[
                ("优弧情况由圆周角定理得 ∠AEB = α", 2),
                ("劣弧情况由圆内接四边形对角互补得 ∠AEB = 180° − α", 2),
                ("明确分两种情况作答，无漏解", 1),
            ],
        ),
    ]
    sol = (
        f"（1）因 $OD\\perp AB$，由垂径定理 $AD=BD=\\sqrt{{R^2-OD^2}}=\\sqrt{{{R}^2-{d}^2}}={h}$，故 $AB={ab}$，$CD=R-OD={sag}$。"
        f"（2）$S_{{\\triangle ABC}}=\\dfrac12\\cdot AB\\cdot CD={area}$；在 $\\text{{Rt}}\\triangle ADC$ 中，$AC^2=AD^2+CD^2={h}^2+{sag}^2={ac_sq}$。"
        "（3）若 $E$ 在优弧 $AB$ 上，由同弧所对圆周角等于圆心角一半得 $\\angle AEB=\\alpha$；若 $E$ 在劣弧 $AB$ 上，取优弧上一点 $F$，四边形 $AEBF$ 内接于圆，对角互补得 $\\angle AEB=180^\\circ-\\alpha$。"
    )
    return mp(
        stem,
        subs,
        sol,
        tags=["逻辑推理", "分类讨论"],
        figure_spec={"type": "circle_chord", "params": {"R": R, "d": d, "ab": ab, "sag": sag}},
    )


def _jm33_essay_2(rng: random.Random):
    R, ab, d1, cd, d2 = rng.choice(
        [
            (5, 8, 3, 6, 4),
            (10, 16, 6, 12, 8),
            (13, 24, 5, 10, 12),
        ]
    )
    same_side = abs(d2 - d1)
    opp_side = d1 + d2
    area_same = (ab + cd) * same_side // 2
    area_opp = (ab + cd) * opp_side // 2
    stem = (
        f"在半径为 $R={R}$ 的 $\\odot O$ 中，有两条互相平行的弦 $AB={ab}$ 与 $CD={cd}$。"
    )
    subs = [
        sq(
            "分别求圆心 $O$ 到弦 $AB$ 和弦 $CD$ 的距离 $d_1,d_2$。",
            f"d₁ = {d1}，d₂ = {d2}。",
            3,
            "text",
            rubric=[
                (f"由垂径定理及勾股定理求得 d₁ = √({R}² − {ab // 2}²) = {d1}", 1),
                (f"同理求得 d₂ = √({R}² − {cd // 2}²) = {d2}", 2),
            ],
        ),
        sq(
            "求平行弦 $AB$ 与 $CD$ 之间的距离（注意分类讨论）。",
            f"两弦在圆心同侧时距离为 {same_side}；在圆心异侧时距离为 {opp_side}。",
            4,
            "text",
            rubric=[
                (f"同侧情形：|d₂ − d₁| = {same_side}", 2),
                (f"异侧情形：d₁ + d₂ = {opp_side}", 2),
            ],
        ),
        sq(
            "顺次连接四点构成圆内接四边形 $ABDC$（满足 $AB\\parallel CD$ 且 $AC,BD$ 为两腰），证明 $\\angle BAC=\\angle ABD$ 且 $AC=BD$；并分别求出两弦在圆心同侧与异侧时四边形 $ABDC$ 的面积，说明仅已知 $R,AB,CD$ 能否唯一确定该面积。",
            f"由 AB∥CD 得 ∠BAC + ∠ACD = 180°，由圆内接四边形对角互补得 ∠ABD + ∠ACD = 180°，故 ∠BAC = ∠ABD，从而弧 AC = 弧 BD、弦 AC = BD（等腰梯形）；同侧面积为 {area_same}，异侧面积为 {area_opp}，因高有 {same_side} 与 {opp_side} 两种情况故面积不唯一。",
            5,
            "text",
            rubric=[
                ("由 AB∥CD 同旁内角互补与圆内接四边形对角互补证得 ∠BAC = ∠ABD", 2),
                ("由等角对等弧（或对称性）证得 AC = BD（等腰梯形）", 1),
                (f"算出同侧面积 {area_same}、异侧面积 {area_opp} 并说明面积不唯一", 2),
            ],
        ),
    ]
    sol = (
        f"（1）由垂径定理 $d_1=\\sqrt{{{R}^2-{ab // 2}^2}}={d1}$，$d_2=\\sqrt{{{R}^2-{cd // 2}^2}}={d2}$。"
        f"（2）若两弦在圆心 $O$ 同侧，距离为 $h_1=|{d2}-{d1}|={same_side}$；若在异侧，距离为 $h_2={d1}+{d2}={opp_side}$。"
        f"（3）因 $AB\\parallel CD$，有 $\\angle BAC+\\angle ACD=180^\\circ$；又四边形 $ABDC$ 内接于 $\\odot O$，对角互补得 $\\angle ABD+\\angle ACD=180^\\circ$，故 $\\angle BAC=\\angle ABD$，进而 $\\widehat{{AC}}=\\widehat{{BD}}$、$AC=BD$。"
        f"四边形 $ABDC$ 为等腰梯形，面积 $S_1=\\dfrac12({ab}+{cd})\\times {same_side}={area_same}$，$S_2=\\dfrac12({ab}+{cd})\\times {opp_side}={area_opp}$，因存在同侧与异侧两种位置，面积不唯一。"
    )
    return mp(stem, subs, sol, tags=["逻辑推理", "分类讨论"])


# ---------------- JM-09 二次函数图像性质与最值问题 ----------------
def _jm09_essay_1(rng: random.Random):
    x1, x2, h, k_v, c, pq_x, pq_max, lo, hi, y_lo, y_hi = rng.choice(
        [
            (-2, 4, 1, 9, 8, 2, 4, 2, 5, -7, 8),
            (-1, 3, 1, 4, 3, 1.5, 2.25, 2, 4, -5, 3),
            (-1, 5, 2, 9, 5, 2.5, 6.25, 3, 6, -7, 8),
        ]
    )
    b = x1 + x2
    b_str = f"+{b}x" if b > 0 else f"{b}x"
    stem = (
        f"抛物线 $y=-x^2+bx+c$ 与 $x$ 轴交于 $A({x1},0)$、$B({x2},0)$ 两点，与 $y$ 轴交于点 $C$。"
    )
    subs = [
        sq(
            "求该抛物线的解析式、对称轴及顶点坐标。",
            f"y = -x² {b_str} + {c}，对称轴为直线 x = {h}，顶点坐标为 ({h},{k_v})。",
            3,
            "text",
            rubric=[
                (f"由两根写出 y = -(x−{x1})(x−{x2}) = -x² {b_str} + {c}", 2),
                (f"配方法求得对称轴 x={h} 及顶点 ({h},{k_v})", 1),
            ],
        ),
        sq(
            "点 $P$ 是第一象限抛物线上一点，过 $P$ 作 $PQ\\parallel y$ 轴交直线 $BC$ 于点 $Q$，求线段 $PQ$ 的最大值。",
            f"当 x = {pq_x:g} 时，PQ 取得最大值 {pq_max:g}。",
            4,
            "text",
            rubric=[
                (f"求出 C(0,{c}) 及直线 BC 解析式", 1),
                ("表示竖直距离 PQ = y_P − y_Q 为开口向下的二次函数", 2),
                (f"配方求得 x={pq_x:g} 时 PQ_max = {pq_max:g}", 1),
            ],
        ),
        sq(
            f"求当 ${lo}\\le x\\le {hi}$ 时函数 $y$ 的最大值与最小值；并说明为何不能直接把顶点纵坐标 ${k_v}$ 当作该区间上的最大值。",
            f"最大值为 {y_hi}（x={lo}），最小值为 {y_lo}（x={hi}）；因为对称轴 x={h} 不在闭区间 [{lo},{hi}] 内，函数在该区间单调递减，最值在端点处取得。",
            5,
            "text",
            rubric=[
                (f"判断对称轴 x={h} 位于区间 [{lo},{hi}] 左侧且开口向下，故区间内单调递减", 2),
                (f"代入端点算得最大值 {y_hi}、最小值 {y_lo}", 2),
                ("说明顶点横坐标不在给定区间内故不能取顶点纵坐标", 1),
            ],
        ),
    ]
    sol = (
        f"（1）$y=-(x-{x1})(x-{x2})=-x^2{b_str}+{c}=-(x-{h})^2+{k_v}$，对称轴 $x={h}$，顶点 $({h},{k_v})$。"
        f"（2）$C(0,{c}),B({x2},0)$，由 $PQ=y_P-y_Q=-x^2+{x2}x=-(x-{pq_x:g})^2+{pq_max:g}$，在 $0<x<{x2}$ 内于 $x={pq_x:g}$ 处取最大值 ${pq_max:g}$。"
        f"（3）区间 $[{lo},{hi}]$ 在对称轴 $x={h}$ 右侧，抛物线开口向下故单调递减：$y_{{\\max}}=y({lo})={y_hi}$，$y_{{\\min}}=y({hi})={y_lo}$；顶点不在定义区间内，不能直接取 ${k_v}$。"
    )
    return mp(stem, subs, sol, tags=["数形结合", "数学运算"])


def _jm09_essay_2(rng: random.Random):
    cost, p0, q0, slope, x_opt, w_opt, x_cap, w_cap = rng.choice(
        [
            (40, 50, 300, 10, 60, 4000, 55, 3750),
            (30, 40, 240, 8, 50, 3200, 45, 3000),
            (20, 30, 200, 5, 45, 3125, 40, 3000),
        ]
    )
    intercept = q0 + slope * p0
    stem = (
        f"某文创产品进价为每件 {cost} 元。市场调研表明：当售价定为每件 {p0} 元时，每月可售出 {q0} 件；"
        f"在此基础上，售价每上涨 1 元，月销量就减少 {slope} 件。设售价为每件 $x$ 元（$x\\ge {cost}$），月利润为 $W$ 元。"
    )
    subs = [
        sq(
            "写出月销量 $y$（件）与售价 $x$ 的函数关系式，以及月利润 $W$ 关于 $x$ 的二次函数解析式。",
            f"y = -{slope}x + {intercept}；W = (x − {cost})(-{slope}x + {intercept}) = -{slope}(x − {x_opt})² + {w_opt}。",
            3,
            "text",
            rubric=[
                (f"正确写出月销量 y = {q0} − {slope}(x − {p0}) = -{slope}x + {intercept}", 1),
                ("正确列出月利润 W = (单件利润)×(月销量) 并化简", 2),
            ],
        ),
        sq(
            "若不对售价设上限，定价为多少元时月利润最大？最大月利润是多少元？",
            f"定价为 {x_opt} 元时月利润最大，最大月利润为 {w_opt} 元。",
            4,
            "text",
            rubric=[
                (f"配方得 W = -{slope}(x − {x_opt})² + {w_opt}", 2),
                (f"结合二次项系数 -{slope} < 0 得 x = {x_opt} 时 W_max = {w_opt} 元", 2),
            ],
        ),
        sq(
            f"若按规定该商品售价不得超过 {x_cap} 元，求此限制条件下的最大月利润，并说明限制区间为何改变了最优定价位置。",
            f"当 x = {x_cap} 元时取得最大月利润 {w_cap} 元；因为最优顶点 x = {x_opt} 超出允许范围 [{cost},{x_cap}]，在允许区间内 W 随 x 增大而单调递增，故应在右端点 x = {x_cap} 取最大值。",
            5,
            "text",
            rubric=[
                (f"比较约束上限 {x_cap} 与对称轴 {x_opt}，指出顶点不在允许区间内", 2),
                (f"说明在 [{cost},{x_cap}] 上函数单调递增，在右端点 x = {x_cap} 取最大值", 2),
                (f"代入算得 W({x_cap}) = {w_cap} 元", 1),
            ],
        ),
    ]
    sol = (
        f"（1）$y={q0}-{slope}(x-{p0})=-{slope}x+{intercept}$，$W=(x-{cost})(-{slope}x+{intercept})=-{slope}(x-{x_opt})^2+{w_opt}$。"
        f"（2）因 $-{slope}<0$，抛物线开口向下，当 $x={x_opt}$ 时取得无约束最大利润 ${w_opt}$ 元。"
        f"（3）在 ${cost}\\le x\\le {x_cap}$ 内，区间全部位于对称轴 $x={x_opt}$ 左侧，$W$ 随 $x$ 增大而增大，故当 $x={x_cap}$ 时取得最大月利润 $({x_cap}-{cost})\\times({intercept}-{slope}\\times{x_cap})={w_cap}$ 元。"
    )
    return mp(stem, subs, sol, tags=["数学建模", "数学运算"])


TEMPLATES = [
    ("JM-08", "hard", 4, 44, "essay_multi_part", "", _jm08_essay_1),
    ("JM-08", "hard", 4, 42, "essay_multi_part", "", _jm08_essay_2),
    ("JM-34", "hard", 4, 44, "essay_multi_part", "", _jm34_essay_1),
    ("JM-34", "hard", 4, 42, "essay_multi_part", "", _jm34_essay_2),
    ("JM-33", "hard", 5, 44, "essay_multi_part", "", _jm33_essay_1),
    ("JM-33", "hard", 5, 42, "essay_multi_part", "", _jm33_essay_2),
    ("JM-09", "hard", 5, 44, "essay_multi_part", "", _jm09_essay_1),
    ("JM-09", "hard", 5, 42, "essay_multi_part", "", _jm09_essay_2),
]
