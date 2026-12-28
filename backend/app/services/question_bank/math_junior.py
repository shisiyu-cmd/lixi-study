"""初中数学 36 节点 · 中档 + 压轴参数化母题（Phase 2 全量覆盖）。"""

from __future__ import annotations

import random
from fractions import Fraction

from .common import mc, mk, mp, pair, sq


def _sign(c: int) -> str:
    return f"+{c}" if c >= 0 else f"{c}"


# ---------------- JM-01 有理数与实数混合运算 ----------------
def _jm01_m(rng: random.Random):
    a, b = rng.choice([(2, 2), (2, 4), (3, 3), (4, 2), (4, 4)])
    c = rng.randint(2, 4)
    ans = c * c - a**3 // b
    return mk(
        f"计算：$(-{a})^3 \\div {b} + {c} \\times {c}$。",
        ans,
        f"$(-{a})^3=-{a**3}$，原式 $=-{a**3}\\div {b}+{c*c}=-{a**3 // b}+{c*c}={ans}$。",
        [ans + 2, ans - 1, ans + a],
    )


def _jm01_h(rng: random.Random):
    k = rng.randint(1, 6)
    n = rng.randint(2, 5)
    m = rng.randint(3, 8)
    ans = 1 - n + m
    return mk(
        f"计算：$(-1)^{{{2 * k}}} - \\sqrt{{{n * n}}} + |-{m}|$。",
        ans,
        f"$(-1)^{{{2 * k}}}=1$，$\\sqrt{{{n * n}}}={n}$，$|-{m}|={m}$，原式 $=1-{n}+{m}={ans}$。",
        [ans + 1, ans - 2, 1 + n + m],
    )


# ---------------- JM-02 整式乘除与因式分解 ----------------
def _jm02_m(rng: random.Random):
    u, v = rng.randint(1, 6), rng.randint(1, 6)
    s, p = u + v, u * v
    return mk(
        f"若多项式 $x^2+{s}x+{p}$ 可因式分解为 $(x+a)(x+b)$（$a,b$ 为正整数），则 $a+b=$？",
        s,
        f"因为 $(x+{u})(x+{v})=x^2+{s}x+{p}$，所以 $a+b={u}+{v}={s}$。",
        [p, s + 2, max(1, s - 2)],
    )


def _jm02_h(rng: random.Random):
    a, b = rng.randint(2, 7), rng.randint(1, 5)
    ans = a - 2 * b
    return mk(
        f"展开 $(2x+{a})(x-{b})$，所得多项式的一次项系数是多少？",
        ans,
        f"$(2x+{a})(x-{b})=2x^2+({a}-2\\times {b})x-{a * b}$，一次项系数为 ${a}-{2 * b}={ans}$。",
        [2 * b - a, a + b, ans + 2],
    )


# ---------------- JM-03 分式化简求值与二次根式 ----------------
def _jm03_m(rng: random.Random):
    k = rng.randint(2, 6)
    ans = k - 1
    return mk(
        f"先化简，再求值：$\\dfrac{{x^2-1}}{{x+1}}$，其中 $x={k}$。",
        ans,
        f"$\\dfrac{{(x-1)(x+1)}}{{x+1}}=x-1$，代入 $x={k}$ 得 ${ans}$。",
        [k, k + 1, k - 2],
    )


def _jm03_h(rng: random.Random):
    while True:
        p, q, r = rng.randint(1, 3), rng.randint(1, 3), rng.randint(1, 3)
        a = 2 * p + 3 * q - 4 * r
        if a > 0:
            break
    return mk(
        f"化简 ${p}\\sqrt{{8}}+{q}\\sqrt{{18}}-{r}\\sqrt{{32}}$，若结果为 $a\\sqrt{{2}}$，求 $a$ 的值。",
        a,
        f"$\\sqrt{{8}}=2\\sqrt{{2}}$，$\\sqrt{{18}}=3\\sqrt{{2}}$，$\\sqrt{{32}}=4\\sqrt{{2}}$，"
        f"原式 $=({2 * p}+{3 * q}-{4 * r})\\sqrt{{2}}={a}\\sqrt{{2}}$，故 $a={a}$。",
        [a + 1, a + 2, abs(a - 1) or a + 3],
    )


# ---------------- JM-04 一元一次方程与不等式组 ----------------
def _jm04_m(rng: random.Random):
    x0 = rng.randint(2, 7)
    a = rng.randint(3, 5)
    c = a - rng.randint(1, 2)
    b = rng.randint(1, 6)
    d = (a - c) * x0 + b
    return mk(
        f"解方程：${a}x+{b}={c}x+{d}$。",
        x0,
        f"移项得 $({a}-{c})x={d}-{b}$，即 ${a - c}x={d - b}$，解得 $x={x0}$。",
        [x0 + 1, x0 - 1, 2 * x0],
    )


def _jm04_h(rng: random.Random):
    a = rng.choice([5, 7, 9])
    b = rng.randint(1, 3)
    ans = a // 2
    return mk(
        f"求不等式组 $\\begin{{cases}}2x-1<{a}\\\\ x+{b}\\ge 0\\end{{cases}}$ 的最大整数解。",
        ans,
        f"由 $2x-1<{a}$ 得 $x<{(a + 1) / 2:g}$；由 $x+{b}\\ge 0$ 得 $x\\ge -{b}$。故最大整数解为 ${ans}$。",
        [ans + 1, ans - 1, ans + 2],
    )


# ---------------- JM-05 一元二次方程与韦达定理 ----------------
def _jm05_m(rng: random.Random):
    r1, r2 = rng.randint(1, 5), rng.randint(1, 5)
    s, p = r1 + r2, r1 * r2
    return mk(
        f"若 $x_1,x_2$ 是方程 $x^2-{s}x+{p}=0$ 的两个根，求 $x_1+x_2$ 的值。",
        s,
        f"由韦达定理 $x_1+x_2=-\\dfrac{{-{s}}}{{1}}={s}$。",
        [p, s + 1, abs(r1 - r2) or s + 2],
    )


def _jm05_h(rng: random.Random):
    m, n = rng.randint(2, 4), rng.randint(1, 3)
    b = n - m
    mn = m * n
    mid = f"{b:+d}x" if b != 0 else ""
    ans = m * m + n * n
    return mk(
        f"已知 $x_1,x_2$ 是方程 $x^2{mid}-{mn}=0$ 的两个根，求 $x_1^2+x_2^2$ 的值。",
        ans,
        f"方程两根为 ${m}$ 与 $-{n}$，故 $x_1^2+x_2^2={m}^2+{n}^2={ans}$（或由 $(x_1+x_2)^2-2x_1x_2$ 得）。",
        [ans + 2, (m + n) ** 2, mn],
    )


# ---------------- JM-06 分式方程与列方程解应用题 ----------------
def _jm06_m(rng: random.Random):
    a = rng.randint(1, 3)
    c = rng.randint(1, 3)
    b = a + 1
    x = a * c
    return mk(
        f"解分式方程：$\\dfrac{{{a}}}{{x}}=\\dfrac{{{b}}}{{x+{c}}}$。",
        x,
        f"去分母得 ${a}(x+{c})={b}x$，解得 $x={x}$；检验：$x={x}\\neq 0$ 且 $x+{c}\\neq 0$，符合题意。",
        [x + 1, a + c, x - 1],
    )


def _jm06_h(rng: random.Random):
    a, b, t = rng.choice([(6, 3, 2), (12, 4, 3), (10, 15, 6), (20, 5, 4)])
    return mk(
        f"一项工程，甲单独完成需要 ${a}$ 天，乙单独完成需要 ${b}$ 天。两人合作完成这项工程需要多少天？",
        t,
        f"设合作需 $x$ 天，则 $\\dfrac{{x}}{{{a}}}+\\dfrac{{x}}{{{b}}}=1$，解得 $x=\\dfrac{{{a}\\times {b}}}{{{a}+{b}}}={t}$（天）。",
        [t + 1, a + b, t + 2],
    )


# ---------------- JM-07 一次函数图像性质与应用 ----------------
def _jm07_m(rng: random.Random):
    k = rng.randint(2, 5)
    b = rng.choice([-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
    return mk(
        f"一次函数 $y={k}x{_sign(b)}$ 的图象与 $y$ 轴交点的纵坐标是多少？",
        b,
        f"令 $x=0$，得 $y={b}$，故交点的纵坐标为 ${b}$。",
        [b + 1, b - 1, k],
    )


def _jm07_h(rng: random.Random):
    k, b = rng.choice([2, 3]), rng.randint(1, 5)
    ans = 3 * k + b
    return mk(
        f"已知一次函数 $y=kx+b$ 的图象经过点 $(0,{b})$ 和 $(1,{k + b})$，求当 $x=3$ 时 $y$ 的值。",
        ans,
        f"由 $x=0$ 时 $y={b}$ 得 $b={b}$；代入 $(1,{k + b})$ 得 $k+b={k + b}$，故 $k={k}$。所以 $y={k}x+{b}$，当 $x=3$ 时 $y={ans}$。",
        [k * 3, ans + 2, ans - 2],
    )


# ---------------- JM-08 反比例函数图像与 k 的几何意义 ----------------
def _jm08_m(rng: random.Random):
    a, b = rng.randint(1, 5), rng.randint(1, 6)
    return mk(
        f"反比例函数 $y=\\dfrac{{k}}{{x}}$ 的图象经过点 $({a},{b})$，求 $k$ 的值。",
        a * b,
        f"将点 $({a},{b})$ 代入得 $k=xy={a}\\times {b}={a * b}$。",
        [a + b, a * b + 2, a * b - 2],
    )


def _jm08_h(rng: random.Random):
    s = rng.randint(2, 6)
    return mk(
        f"点 $P$ 在反比例函数 $y=\\dfrac{{k}}{{x}}$（$k>0$）的图象上，过点 $P$ 作 $PA\\perp x$ 轴于点 $A$。若 $\\triangle OPA$ 的面积为 ${s}$，求 $k$ 的值。",
        2 * s,
        f"由 $k$ 的几何意义，$S_{{\\triangle OPA}}=\\dfrac{{1}}{{2}}|k|={s}$，且 $k>0$，故 $k={2 * s}$。",
        [s, 2 * s + 1, s + 2],
    )


# ---------------- JM-09 二次函数图像性质与最值 ----------------
def _jm09_m(rng: random.Random):
    a = rng.randint(1, 4)
    c = rng.randint(1, 5)
    b = a * a + c
    return mk(
        f"求二次函数 $y=x^2-{2 * a}x+{b}$ 的最小值。",
        c,
        f"$y=(x-{a})^2+{c}$，当 $x={a}$ 时取最小值 ${c}$。",
        [c + 1, b, c - 1],
    )


def _jm09_h(rng: random.Random):
    a, c = rng.randint(1, 3), rng.randint(1, 5)
    ans = a * a + c
    return mk(
        f"当 $0\\le x\\le {a + 2}$ 时，求二次函数 $y=-x^2+{2 * a}x+{c}$ 的最大值。",
        ans,
        f"$y=-(x-{a})^2+{ans}$，对称轴 $x={a}\\in[0,{a + 2}]$，故最大值为 ${ans}$。",
        [c, ans + 2, ans - 1],
    )


# ---------------- JM-10 二次函数与几何图形综合压轴 ----------------
def _jm10_m(rng: random.Random):
    m, n = rng.randint(1, 3), rng.randint(2, 4)
    return mk(
        f"抛物线 $y=(x-{m})^2-{n * n}$ 与 $x$ 轴交于 $A、B$ 两点，求线段 $AB$ 的长度。",
        2 * n,
        f"令 $y=0$ 得 $(x-{m})^2={n * n}$，即 $x={m}\\pm {n}$，故 $AB=2\\times {n}={2 * n}$。",
        [n, 2 * n + 1, m + n],
    )


def _jm10_h(rng: random.Random):
    m, n = rng.choice([(1, 2), (2, 3), (1, 3)])
    a, b = m - n, m + n
    c_y = m * m - n * n
    area = n * abs(c_y)
    p_y = n * (m - n)
    stem = (
        f"已知抛物线 $y=(x-{m})^2-{n * n}$ 与 $x$ 轴交于 $A、B$ 两点（$A$ 在左），与 $y$ 轴交于点 $C$，顶点为 $D$。"
    )
    subs = [
        sq(
            "求顶点 $D$ 及点 $A、B$ 的坐标；",
            f"D({m},{-n * n})，A({a},0)，B({b},0)",
            4,
            "text",
            rubric=[("由顶点式直接写出顶点坐标", 2), ("分别令 y=0 解得 A、B 横坐标", 2)],
        ),
        sq(
            "求 $\\triangle ABC$ 的面积；",
            str(area),
            4,
            "number",
            rubric=[("求出 C 点坐标及 AB 长度", 2), ("用面积公式算得结果", 2)],
        ),
        sq(
            "点 $P$ 是抛物线对称轴上的动点，求使 $PA+PC$ 最小时点 $P$ 的坐标。",
            f"P({m},{p_y})",
            5,
            "text",
            rubric=[("利用对称性把 PA 转化为 PB", 2), ("求出直线 BC 解析式并联立 x=对称轴", 3)],
        ),
    ]
    sol = (
        f"顶点 $D({m},{-n * n})$，令 $y=0$ 得 $A({a},0)、B({b},0)$，$C(0,{c_y})$。"
        f"$S_{{\\triangle ABC}}=\\dfrac{{1}}{{2}}\\times {2 * n}\\times {abs(c_y)}={area}$。"
        f"点 $A$ 关于对称轴 $x={m}$ 的对称点为 $B$，连接 $BC$ 交对称轴于 $P$，得 $P({m},{p_y})$。"
    )
    return mp(stem, subs, sol, tags=["直观想象", "数学运算", "逻辑推理"])


# ---------------- JM-11 全等三角形判定与辅助线构造 ----------------
def _jm11_m(rng: random.Random):
    a = rng.choice([40, 50, 60, 70])
    b = rng.choice([50, 60, 70])
    if a + b >= 180:
        b = 50
    c = 180 - a - b
    return mk(
        f"已知 $\\triangle ABC\\cong\\triangle DEF$，$\\angle A={a}^\\circ$，$\\angle B={b}^\\circ$，求 $\\angle F$ 的度数。",
        c,
        f"全等三角形对应角相等，$\\angle F=\\angle C=180^\\circ-{a}^\\circ-{b}^\\circ={c}^\\circ$。",
        [a, b, c + 10],
    )


def _jm11_h(rng: random.Random):
    ab, ac, bc, bd = rng.choice([(6, 4, 5, 3), (9, 3, 8, 6), (10, 6, 8, 5), (8, 4, 6, 4)])
    return mk(
        f"在 $\\triangle ABC$ 中，$AD$ 平分 $\\angle BAC$ 交 $BC$ 于点 $D$，$AB={ab}$，$AC={ac}$，$BC={bc}$，求 $BD$ 的长。",
        bd,
        f"由角平分线性质 $\\dfrac{{BD}}{{DC}}=\\dfrac{{AB}}{{AC}}=\\dfrac{{{ab}}}{{{ac}}}$，故 $BD=\\dfrac{{{ab}}}{{{ab}+{ac}}}\\times {bc}={bd}$。",
        [bc - bd, bd + 1, ab],
    )


# ---------------- JM-12 勾股定理与特殊直角三角形 ----------------
def _jm12_m(rng: random.Random):
    k = rng.randint(1, 4)
    return mk(
        f"直角三角形的两条直角边长分别为 ${3 * k}$ 和 ${4 * k}$，求斜边的长。",
        5 * k,
        f"由勾股定理，斜边 $=\\sqrt{{({3 * k})^2+({4 * k})^2}}={5 * k}$。",
        [7 * k, 5 * k + 1, 12 * k],
    )


def _jm12_h(rng: random.Random):
    c = rng.choice([6, 8, 10, 12])
    return mk(
        f"在 $\\mathrm{{Rt}}\\triangle ABC$ 中，$\\angle C=90^\\circ$，$\\angle A=30^\\circ$，斜边 $AB={c}$，求 $BC$ 的长。",
        c // 2,
        f"直角三角形中 $30^\\circ$ 角所对的直角边等于斜边的一半，故 $BC=\\dfrac{{1}}{{2}}AB={c // 2}$。",
        [c // 2 + 1, c, c // 2 - 1 if c // 2 > 1 else c],
    )


# ---------------- JM-13 平行四边形与特殊四边形证明 ----------------
def _jm13_m(rng: random.Random):
    a = rng.choice([50, 60, 70, 80])
    return mk(
        f"在平行四边形 $ABCD$ 中，$\\angle A={a}^\\circ$，求 $\\angle B$ 的度数。",
        180 - a,
        f"平行四边形邻角互补，$\\angle B=180^\\circ-\\angle A={180 - a}^\\circ$。",
        [a, 180 - a + 10, 90],
    )


def _jm13_h(rng: random.Random):
    ab = rng.randint(3, 6)
    return mk(
        f"矩形 $ABCD$ 的对角线 $AC、BD$ 相交于点 $O$，若 $\\angle AOB=60^\\circ$，$AB={ab}$，求 $AC$ 的长。",
        2 * ab,
        f"矩形对角线相等且互相平分，故 $OA=OB$；又 $\\angle AOB=60^\\circ$，所以 $\\triangle AOB$ 为等边三角形，$OA=AB={ab}$，$AC=2OA={2 * ab}$。",
        [ab, ab + 2, 3 * ab],
    )


# ---------------- JM-14 相似三角形与锐角三角函数 ----------------
def _jm14_m(rng: random.Random):
    k = rng.randint(2, 6)
    return mk(
        f"在 $\\mathrm{{Rt}}\\triangle ABC$ 中，$\\angle C=90^\\circ$，$\\sin A=\\dfrac{{3}}{{5}}$，$BC={3 * k}$，求斜边 $AB$ 的长。",
        5 * k,
        f"$\\sin A=\\dfrac{{BC}}{{AB}}=\\dfrac{{3}}{{5}}$，所以 $AB=\\dfrac{{5}}{{3}}BC={5 * k}$。",
        [4 * k, 5 * k + 2, 3 * k],
    )


def _jm14_h(rng: random.Random):
    k = rng.randint(1, 3)
    return mk(
        f"同一时刻，一根高 ${3 * k}$ m 的竹竿影长为 ${2 * k}$ m，某旗杆的影长为 ${6 * k}$ m，求旗杆的高度。",
        9 * k,
        f"设旗杆高 $h$ m，由相似得 $\\dfrac{{h}}{{{6 * k}}}=\\dfrac{{{3 * k}}}{{{2 * k}}}$，解得 $h={9 * k}$（m）。",
        [12 * k, 6 * k, 9 * k + 2],
        unit="m",
    )


# ---------------- JM-15 圆周角、切线证明与弧长扇形面积 ----------------
def _jm15_m(rng: random.Random):
    r, d, chord = rng.choice([(5, 3, 8), (10, 6, 16), (13, 5, 24), (25, 7, 48)])
    return mk(
        f"$\\odot O$ 的半径为 ${r}$，圆心到一条弦的距离为 ${d}$，求这条弦的长。",
        chord,
        f"由垂径定理，半弦长 $=\\sqrt{{{r}^2-{d}^2}}={chord // 2}$，故弦长为 ${chord}$。",
        [chord // 2, chord + 2, chord - 2],
    )


def _jm15_h(rng: random.Random):
    stem = "$AB$ 是 $\\odot O$ 的直径，弦 $CD\\perp AB$ 于点 $E$，$BE=2$，$CD=8$。"
    subs = [
        sq(
            "求 $\\odot O$ 的半径 $r$；",
            "5",
            3,
            "number",
            rubric=[("由垂径定理得 CE=4 并设半径为 r", 2), ("列 r²=(r-2)²+16 解得 r=5", 2)],
        ),
        sq(
            "求 $\\tan\\angle CAB$ 的值；",
            "1/2",
            4,
            "number",
            rubric=[("求出 AE=8", 2), ("由 CE/AE 得 tan∠CAB=1/2", 2)],
        ),
        sq(
            "设 $P$ 为优弧 $CB$ 上一动点，求 $\\triangle CBP$ 面积的最大值。",
            "5*sqrt(5)+10",
            6,
            "text",
            rubric=[("求出 BC=2√5 及圆心到 BC 距离 2√5", 3), ("最大高为 5+2√5 并算出面积", 3)],
        ),
    ]
    sol = (
        "设半径 $r$，则 $OE=r-2$，$CE=4$，由 $r^2=(r-2)^2+16$ 得 $r=5$。"
        "$AE=AB-BE=10-2=8$，故 $\\tan\\angle CAB=\\dfrac{CE}{AE}=\\dfrac{4}{8}=\\dfrac{1}{2}$。"
        "弦 $BC=2\\sqrt{5}$，圆心到 $BC$ 距离为 $2\\sqrt{5}$，面积最大时高为 $5+2\\sqrt{5}$，最大面积 $=5\\sqrt{5}+10$。"
    )
    return mp(stem, subs, sol, tags=["直观想象", "逻辑推理", "数学运算"])


# ---------------- JM-16 统计量分析与概率 ----------------
def _jm16_m(rng: random.Random):
    a = rng.randint(4, 9)
    data = [a - 2, a - 1, a, a + 1, a + 2]
    rng.shuffle(data)
    return mk(
        f"求数据 ${'，'.join(map(str, data))}$ 的平均数。",
        a,
        f"平均数 $=\\dfrac{{{'+'.join(map(str, data))}}}{{5}}={a}$。",
        [a + 1, a - 1, a + 2],
    )


def _jm16_h(rng: random.Random):
    r, w = rng.choice([(3, 2), (4, 2), (4, 3), (2, 3)])
    total = (r + w) * (r + w - 1) // 2
    same = r * (r - 1) // 2 + w * (w - 1) // 2
    f = Fraction(same, total)
    ans = f"{f.numerator}/{f.denominator}"
    return mk(
        f"袋中装有 ${r}$ 个红球和 ${w}$ 个白球（除颜色外完全相同），任摸两个球（不放回），求两球颜色相同的概率。",
        ans,
        f"总情况数 $C_{{{r + w}}}^2={total}$，同色情况数 $C_{{{r}}}^2+C_{{{w}}}^2={same}$，概率 $=\\dfrac{{{same}}}{{{total}}}={ans}$。",
        ["1/2", "2/5", "3/5"],
    )


# ---------------- JM-17 数轴相反数与绝对值 ----------------
def _jm17_m(rng: random.Random):
    a, b = rng.randint(-6, -2), rng.randint(2, 7)
    return mk(
        f"数轴上点 $A$ 表示 ${a}$，点 $B$ 表示 ${b}$，求线段 $AB$ 的长。",
        b - a,
        f"$AB=|{b}-({a})|={b - a}$。",
        [b + a if b + a else 1, b - a + 1, abs(a)],
    )


def _jm17_h(rng: random.Random):
    c, r = rng.randint(2, 6), rng.randint(2, 5)
    return mk(
        f"若 $|x-{c}|={r}$，求方程所有解的和。",
        2 * c,
        f"方程的解为 $x={c}\\pm {r}$，即 ${c + r}$ 与 ${c - r}$，其和为 ${2 * c}$（或由对称性得 $2\\times {c}$）。",
        [c, 2 * c + 1, 0],
    )


# ---------------- JM-18 科学记数法与乘方 ----------------
def _jm18_m(rng: random.Random):
    n = rng.randint(3, 6)
    a = rng.randint(1, 9)
    num = "0." + "0" * (n - 1) + str(a)
    return mk(
        f"将 ${num}$ 用科学记数法表示为 ${a}\\times 10^n$，求 $n$ 的值。",
        -n,
        f"${num}={a}\\times 10^{{-{n}}}$，故 $n=-{n}$。",
        [n, -n + 1, -n - 1],
    )


def _jm18_h(rng: random.Random):
    a = rng.choice([2, 4])
    b, c = rng.randint(2, 5), rng.randint(3, 6)
    ans = -a**3 // 4 + b * c
    return mk(
        f"计算：$(-{a})^3\\times\\left(-\\dfrac{{1}}{{2}}\\right)^2+{b}\\times|-{c}|$。",
        ans,
        f"$(-{a})^3=-{a**3}$，$\\left(-\\dfrac{{1}}{{2}}\\right)^2=\\dfrac{{1}}{{4}}$，原式 $=-{a**3 // 4}+{b * c}={ans}$。",
        [ans + 4, ans - 2, -a**3 // 4 - b * c],
    )


# ---------------- JM-19 代数式求值与合并同类项 ----------------
def _jm19_m(rng: random.Random):
    x = rng.choice([2, 3, -2, -3])
    ans = 4 * x * x + 2 * x
    return mk(
        f"先化简，再求值：$3x^2-2x+x^2+4x$，其中 $x={x}$。",
        ans,
        f"原式 $=4x^2+2x$，代入 $x={x}$ 得 $4\\times {x * x}+2\\times({x})={ans}$。",
        [ans + 2, x * x + x, ans - 4],
    )


def _jm19_h(rng: random.Random):
    s, p = rng.randint(5, 9), rng.randint(2, 6)
    ans = s * s - 2 * p
    return mk(
        f"已知 $a+b={s}$，$ab={p}$，求 $a^2+b^2$ 的值。",
        ans,
        f"$a^2+b^2=(a+b)^2-2ab={s}^2-2\\times {p}={ans}$。",
        [s * s + 2 * p, s * s, ans - 2],
    )


# ---------------- JM-20 线段中点与余角补角 ----------------
def _jm20_m(rng: random.Random):
    ab_len = rng.choice([6, 8, 10, 12, 14, 16])
    return mk(
        f"点 $C$ 是线段 $AB$ 的中点，$AB={ab_len}$，求 $AC$ 的长。",
        ab_len // 2,
        f"$AC=\\dfrac{{1}}{{2}}AB={ab_len // 2}$。",
        [ab_len, ab_len // 2 + 2, ab_len // 2 - 2],
    )


def _jm20_h(rng: random.Random):
    k = rng.choice([3, 4])
    x = 90 * (k - 2) // (k - 1)
    return mk(
        f"已知一个角的补角是它的余角的 ${k}$ 倍，求这个角的度数。",
        x,
        f"设该角为 $x^\\circ$，则 $180-x={k}(90-x)$，解得 $x={x}$。",
        [x + 10, 90 - x, k * x],
    )


# ---------------- JM-21 平行线判定与拐点模型 ----------------
def _jm21_m(rng: random.Random):
    a = rng.choice([50, 60, 70, 80, 100, 110])
    return mk(
        f"两条平行线被第三条直线所截，一对同旁内角中一个角为 ${a}^\\circ$，求另一个角的度数。",
        180 - a,
        f"两直线平行，同旁内角互补，故另一个角为 $180^\\circ-{a}^\\circ={180 - a}^\\circ$。",
        [a, 180 - a + 10, 90],
    )


def _jm21_h(rng: random.Random):
    a, b = rng.randint(20, 50), rng.randint(20, 50)
    return mk(
        f"已知 $AB\\parallel CD$，点 $E$ 在两平行线之间，连接 $AE、CE$。若 $\\angle BAE={a}^\\circ$，$\\angle DCE={b}^\\circ$，求 $\\angle AEC$ 的度数。",
        a + b,
        f"过 $E$ 作 $EF\\parallel AB$，则 $\\angle AEC=\\angle BAE+\\angle DCE={a}^\\circ+{b}^\\circ={a + b}^\\circ$。",
        [abs(a - b), 180 - a - b, a + b + 10],
    )


# ---------------- JM-22 平方根、立方根与无理数估值 ----------------
def _jm22_m(rng: random.Random):
    a, b = rng.randint(2, 9), rng.randint(2, 6)
    return mk(
        f"计算：$\\sqrt{{{a * a}}}-\\sqrt[3]{{{b ** 3}}}$。",
        a - b,
        f"$\\sqrt{{{a * a}}}={a}$，$\\sqrt[3]{{{b ** 3}}}={b}$，原式 $={a}-{b}={a - b}$。",
        [a + b, a - b + 1, a - b - 1],
    )


def _jm22_h(rng: random.Random):
    n = rng.randint(4, 9)
    big = (n + 1) ** 2
    num = n * n + rng.randint(1, min(2 * n, big - n * n - 1))
    return mk(
        f"不用计算器，估计 $\\sqrt{{{num}}}$ 的整数部分是多少？",
        n,
        f"因为 ${n}^2={n * n}<{num}<{(n + 1) ** 2}={big}$，所以 ${n}<\\sqrt{{{num}}}<{n + 1}$，整数部分为 ${n}$。",
        [n + 1, n - 1, num // 2],
    )


# ---------------- JM-23 象限符号、平移与距离 ----------------
def _jm23_m(rng: random.Random):
    x = rng.choice([-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6])
    y = rng.choice([-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6])
    return mk(
        f"点 $P({x},{y})$ 到 $x$ 轴的距离是多少？",
        abs(y),
        f"点到 $x$ 轴的距离等于纵坐标的绝对值，即 $|{y}|={abs(y)}$。",
        [abs(x), abs(y) + 1, abs(x) + abs(y)],
    )


def _jm23_h(rng: random.Random):
    x0, y0 = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4]), rng.choice([-4, -3, -2, 2, 3, 4])
    m, n = rng.randint(1, 4), rng.randint(1, 4)
    ans = (x0 - m) + (y0 + n)
    return mk(
        f"将点 $A({x0},{y0})$ 向左平移 ${m}$ 个单位长度，再向上平移 ${n}$ 个单位长度得到点 $A'$，求点 $A'$ 的横、纵坐标之和。",
        ans,
        f"$A'({x0 - m},{y0 + n})$，横纵坐标之和为 ${x0 - m}+({y0 + n})={ans}$。",
        [ans + 2, ans - 2, x0 + y0],
    )


# ---------------- JM-24 二元一次方程组 ----------------
def _jm24_m(rng: random.Random):
    x0, y0 = rng.randint(2, 7), rng.randint(1, 5)
    s, d = x0 + y0, x0 - y0
    return mk(
        f"解方程组 $\\begin{{cases}}x+y={s}\\\\ x-y={d}\\end{{cases}}$，求 $x$ 的值。",
        x0,
        f"两式相加得 $2x={s + d}$，解得 $x={x0}$。",
        [y0, x0 + 1, x0 - 1],
    )


def _jm24_h(rng: random.Random):
    t = rng.randint(5, 9)
    k = 3 * t - 5
    return mk(
        f"已知关于 $x,y$ 的方程组 $\\begin{{cases}}2x+y=5\\\\ x+2y=k\\end{{cases}}$ 的解满足 $x+y={t}$，求 $k$ 的值。",
        k,
        f"两式相加得 $3(x+y)=5+k$，即 $3\\times {t}=5+k$，解得 $k={k}$。",
        [3 * t + 5, k + 2, k - 2],
    )


# ---------------- JM-25 不等式组整数解与含参范围 ----------------
def _jm25_m(rng: random.Random):
    p = rng.randint(3, 6)
    return mk(
        f"求不等式 $2x-3\\le {2 * p + 1}$ 的正整数解的个数。",
        p + 2,
        f"由 $2x-3\\le {2 * p + 1}$ 得 $2x\\le {2 * p + 4}$，即 $x\\le {p + 2}$，正整数解为 $1,2,\\ldots,{p + 2}$，共 ${p + 2}$ 个。",
        [p, p + 1, p + 3],
    )


def _jm25_h(rng: random.Random):
    n = rng.choice([4, 5, 6])
    ans = n - 2
    return mk(
        f"关于 $x$ 的不等式组 $\\begin{{cases}}x\\ge a\\\\ x<{n}\\end{{cases}}$ 恰有 2 个整数解，求整数 $a$ 的最大值。",
        ans,
        f"不等式组的整数解只能是 ${n - 2}$ 和 ${n - 1}$，所以 ${n - 3}<a\\le {ans}$，整数 $a$ 的最大值为 ${ans}$。",
        [ans + 1, ans - 1, n - 1],
    )


# ---------------- JM-26 三角形三边关系与中位线 ----------------
def _jm26_m(rng: random.Random):
    a, b = rng.randint(3, 6), rng.randint(5, 9)
    return mk(
        f"三角形的两边长分别为 ${a}$ 和 ${b}$，第三边长为整数，求第三边长的最大值。",
        a + b - 1,
        f"设第三边为 $x$，则 $|{b}-{a}|<x<{a}+{b}$，整数 $x$ 的最大值为 ${a + b - 1}$。",
        [a + b, a + b - 2, abs(b - a)],
    )


def _jm26_h(rng: random.Random):
    sides = rng.choice([(4, 5, 7, 8), (5, 5, 6, 8), (6, 8, 10, 12), (7, 8, 9, 12)])
    a, b, c, mid = sides
    return mk(
        f"一个三角形的三边长分别为 ${a}、{b}、{c}$，连接三边中点得到一个小三角形，求小三角形的周长。",
        mid,
        f"三角形中位线等于第三边的一半，故小三角形三边分别为原三边的一半，周长 $=\\dfrac{{{a}+{b}+{c}}}{{2}}={mid}$。",
        [mid * 2, mid + 2, mid - 2],
    )


# ---------------- JM-27 垂直平分线、三线合一与将军饮马 ----------------
def _jm27_m(rng: random.Random):
    ac, bc = rng.randint(8, 12), rng.randint(5, 8)
    return mk(
        f"在 $\\triangle ABC$ 中，$AB$ 的垂直平分线交 $AC$ 于点 $D$，连接 $BD$。若 $AC={ac}$，$BC={bc}$，求 $\\triangle BCD$ 的周长。",
        ac + bc,
        f"垂直平分线上的点到两端距离相等，$BD=AD$。$\\triangle BCD$ 周长 $=BC+CD+DB=BC+CD+DA=BC+AC={ac}+{bc}={ac + bc}$。",
        [ac, bc, ac + bc + 2],
    )


def _jm27_h(rng: random.Random):
    k = rng.randint(1, 3)
    return mk(
        f"在平面直角坐标系中，点 $A(0,{2 * k})$，点 $B({4 * k},{k})$，点 $P$ 是 $x$ 轴上的动点，求 $PA+PB$ 的最小值。",
        5 * k,
        f"作 $A$ 关于 $x$ 轴的对称点 $A'(0,-{2 * k})$，则 $PA+PB\\ge A'B=\\sqrt{{({4 * k})^2+({3 * k})^2}}={5 * k}$。",
        [4 * k, 5 * k + 1, 7 * k],
    )


# ---------------- JM-28 分式有意义条件与负整数指数幂 ----------------
def _jm28_m(rng: random.Random):
    a = rng.randint(2, 6)
    return mk(
        f"若分式 $\\dfrac{{x-{a}}}{{x+3}}$ 的值为 0，求 $x$ 的值。",
        a,
        f"分子为 0 得 $x={a}$，此时分母 $x+3={a + 3}\\neq 0$，符合题意。",
        [a + 1, -3, a - 1],
    )


def _jm28_h(rng: random.Random):
    p = rng.choice([2, 3])
    ans = f"{1 - 2**p}/{2**p}"
    return mk(
        f"计算：$2^{{-{p}}}+(\\pi-3)^0-\\left(\\dfrac{{1}}{{2}}\\right)^{{-1}}$。",
        ans,
        f"原式 $=\\dfrac{{1}}{{{2**p}}}+1-2=\\dfrac{{1}}{{{2**p}}}-1={ans}$。",
        ["-1/2", "-3/4", "-1"],
    )


# ---------------- JM-29 矩形菱形正方形 ----------------
def _jm29_m(rng: random.Random):
    d1, d2, side = rng.choice([(6, 8, 5), (12, 16, 10), (10, 24, 13)])
    return mk(
        f"菱形的两条对角线长分别为 ${d1}$ 和 ${d2}$，求菱形的边长。",
        side,
        f"菱形对角线互相垂直平分，边长 $=\\sqrt{{({d1 // 2})^2+({d2 // 2})^2}}={side}$。",
        [d1, side + 1, side + 2],
    )


def _jm29_h(rng: random.Random):
    k = rng.choice([2, 4, 6])
    return mk(
        f"矩形 $ABCD$ 中，$AB={3 * k}$，$BC={4 * k}$，对角线 $AC、BD$ 相交于点 $O$，求 $\\triangle AOB$ 的周长。",
        8 * k,
        f"矩形对角线相等且互相平分，$AC=5\\times {k}$，$AO=BO=\\dfrac{{5}}{{2}}\\times {k}$，周长 $={3 * k}+{5 * k}={8 * k}$。",
        [12 * k, 5 * k, 8 * k + 2],
    )


# ---------------- JM-30 一次函数与坐标轴交点、面积 ----------------
def _jm30_m(rng: random.Random):
    a, c = rng.randint(1, 3), rng.randint(2, 5)
    b = a * c
    return mk(
        f"一次函数 $y=-{a}x+{b}$ 的图象与 $x$ 轴交点的横坐标是多少？",
        c,
        f"令 $y=0$ 得 $-{a}x+{b}=0$，解得 $x={c}$。",
        [b, c + 1, a],
    )


def _jm30_h(rng: random.Random):
    k = rng.choice([1, 2])
    c = rng.choice([2, 4, 6])
    b = k * c
    area = b * b // (2 * k)
    return mk(
        f"直线 $y={k}x+{b}$ 与 $x$ 轴、$y$ 轴围成一个三角形，求这个三角形的面积。",
        area,
        f"直线与两坐标轴交于 $(-{c},0)$、$(0,{b})$，面积 $=\\dfrac{{1}}{{2}}\\times {c}\\times {b}={area}$。",
        [area + 2, c * b, area // 2],
    )


# ---------------- JM-31 中位数众数方差加权平均 ----------------
def _jm31_m(rng: random.Random):
    m = rng.randint(4, 9)
    data = [m - 2, m - 1, m, m + 1, m + 2]
    rng.shuffle(data)
    return mk(
        f"求数据 ${'，'.join(map(str, data))}$ 的中位数。",
        m,
        f"将数据从小到大排列为 ${m - 2}，{m - 1}，{m}，{m + 1}，{m + 2}$，最中间的数是 ${m}$，故中位数为 ${m}$。",
        [m + 1, m - 1, m + 2],
    )


def _jm31_h(rng: random.Random):
    a, b, c = rng.choice([70, 80, 90, 100]), rng.choice([70, 80, 90, 100]), rng.choice([70, 80, 90, 100])
    total = int(round(0.4 * a + 0.3 * b + 0.3 * c))
    return mk(
        f"某学生平时成绩 ${a}$ 分（占 40%），期中成绩 ${b}$ 分（占 30%），期末成绩 ${c}$ 分（占 30%），求他的总评成绩。",
        total,
        f"总评 $=40\\%\\times {a}+30\\%\\times {b}+30\\%\\times {c}={total}$（分）。",
        [total + 5, total - 5, a],
    )


# ---------------- JM-32 旋转、中心对称与手拉手模型 ----------------
def _jm32_m(rng: random.Random):
    a, b = rng.randint(1, 6), rng.randint(1, 6)
    return mk(
        f"将点 $A({a},{b})$ 绕原点顺时针旋转 $90^\\circ$ 得到点 $A'$，求点 $A'$ 的横坐标。",
        b,
        f"点 $(x,y)$ 绕原点顺时针旋转 $90^\\circ$ 后为 $(y,-x)$，故 $A'({b},-{a})$，横坐标为 ${b}$。",
        [-a, a, b + 1],
    )


def _jm32_h(rng: random.Random):
    n = rng.choice([4, 5, 6, 8, 9, 10])
    return mk(
        f"正 ${n}$ 边形绕它的中心至少旋转多少度才能与原来的图形重合？",
        360 // n,
        f"正 ${n}$ 边形的中心角为 $\\dfrac{{360^\\circ}}{{{n}}}={360 // n}^\\circ$，故至少旋转 ${360 // n}^\\circ$。",
        [360 // n + 10, 180 // n, 360 // n * 2],
    )


# ---------------- JM-33 垂径定理与圆内接四边形 ----------------
def _jm33_m(rng: random.Random):
    a = rng.choice([50, 60, 70, 80, 100])
    return mk(
        f"圆内接四边形 $ABCD$ 中，$\\angle A={a}^\\circ$，求 $\\angle C$ 的度数。",
        180 - a,
        f"圆内接四边形对角互补，$\\angle C=180^\\circ-\\angle A={180 - a}^\\circ$。",
        [a, 180 - a + 10, 90],
    )


def _jm33_h(rng: random.Random):
    r, d, chord = rng.choice([(10, 6, 16), (13, 5, 24), (25, 7, 48)])
    return mk(
        f"$\\odot O$ 的半径为 ${r}$，圆心到弦 $AB$ 的距离为 ${d}$，求弦 $AB$ 的长。",
        chord,
        f"由垂径定理，$AB=2\\sqrt{{{r}^2-{d}^2}}={chord}$。",
        [chord // 2, chord + 2, chord - 2],
    )


# ---------------- JM-34 反比例与直线交点、面积 ----------------
def _jm34_m(rng: random.Random):
    a = rng.randint(1, 4)
    m = rng.randint(2, 4)
    b = a * m
    return mk(
        f"反比例函数 $y=\\dfrac{{k}}{{x}}$ 与正比例函数 $y={m}x$ 的图象交于点 $({a},{b})$，求 $k$ 的值。",
        a * b,
        f"将点 $({a},{b})$ 代入反比例函数得 $k=xy={a}\\times {b}={a * b}$。",
        [m, a + b, a * b + 2],
    )


def _jm34_h(rng: random.Random):
    while True:
        p, q = rng.randint(1, 4), rng.randint(1, 4)
        if p != q:
            break
    k = p * q
    c = q - p
    line = f"y=x{_sign(c)}"
    return mk(
        f"反比例函数 $y=\\dfrac{{{k}}}{{x}}$ 与一次函数 ${line}$ 的图象交于 $A、B$ 两点，求 $A、B$ 两点横坐标之差的绝对值。",
        p + q,
        f"联立得 $x^2{_sign(c)}x-{k}=0$，即 $(x-{p})(x+{q})=0$，两根为 ${p}$ 与 $-{q}$，故 $|x_A-x_B|={p}+{q}={p + q}$。",
        [abs(p - q), p + q + 1, k],
    )


# ---------------- JM-35 特殊角三角函数与解直角三角形 ----------------
def _jm35_m(rng: random.Random):
    return mk(
        "计算：$2\\sin 30^\\circ+\\tan 45^\\circ-\\cos 60^\\circ$。",
        "3/2",
        "$\\sin 30^\\circ=\\dfrac{1}{2}$，$\\tan 45^\\circ=1$，$\\cos 60^\\circ=\\dfrac{1}{2}$，原式 $=2\\times\\dfrac{1}{2}+1-\\dfrac{1}{2}=\\dfrac{3}{2}$。",
        ["1", "1/2", "2"],
    )


def _jm35_h(rng: random.Random):
    d = rng.choice([20, 30, 40])
    ans = f"{d // 2}*sqrt(3)"
    return mk(
        f"如图，在 $A$ 处测得塔顶的仰角为 $30^\\circ$，沿水平方向前进 ${d}$ m 到达 $B$ 处，测得塔顶仰角为 $60^\\circ$，求塔高 $h$。",
        ans,
        f"设塔高 $h$，则 $\\dfrac{{h}}{{\\tan 30^\\circ}}-\\dfrac{{h}}{{\\tan 60^\\circ}}={d}$，即 $h(\\sqrt{{3}}-\\dfrac{{\\sqrt{{3}}}}{{3}})={d}$，解得 $h={ans}$（m）。",
        [f"{d // 2}", f"{d}*sqrt(3)", f"{d // 2}*sqrt(2)"],
        unit="m",
        fig={"type": "elevation_tower", "params": {"d": d, "a1": 30, "a2": 60}},
    )


# ---------------- JM-36 几何动点、存在性与跨学科建模 ----------------
def _jm36_m(rng: random.Random):
    v1, v2 = rng.choice([40, 50, 60]), rng.choice([40, 50, 60])
    t = rng.randint(1, 3)
    dist = (v1 + v2) * t
    return mk(
        f"A、B 两地相距 ${dist}$ km，甲车从 A 地以 ${v1}$ km/h 出发，乙车同时从 B 地以 ${v2}$ km/h 相向出发，经过多少小时两车相遇？",
        t,
        f"相遇时间 $t=\\dfrac{{{dist}}}{{{v1}+{v2}}}={t}$（h）。",
        [t + 1, t + 2, t - 1 if t > 1 else t + 3],
        unit="h",
    )


def _jm36_h(rng: random.Random):
    a = rng.choice([6, 8])
    max_s = a * a // 4
    t_max = a // 2
    stem = (
        f"在 $\\mathrm{{Rt}}\\triangle ABC$ 中，$\\angle C=90^\\circ$，$AC={a}$ cm，$BC=12$ cm。"
        "点 $P$ 从点 $A$ 出发沿 $AC$ 向 $C$ 以 1 cm/s 的速度运动，同时点 $Q$ 从点 $C$ 出发沿 $CB$ 向 $B$ 以 2 cm/s 的速度运动，"
        "运动时间为 $t$ s（$0\\le t\\le 6$）。"
    )
    subs = [
        sq(
            "用含 $t$ 的代数式表示 $\\triangle PCQ$ 的面积 $S$；",
            f"S=t({a}-t)",
            3,
            "text",
            rubric=[("用 t 表示 PC=a-t 与 CQ=2t", 2), ("代入面积公式并化简", 1)],
        ),
        sq(
            "当 $t=2$ 时，求 $S$ 的值；",
            str(2 * (a - 2)),
            3,
            "number",
            rubric=[("代入 t=2", 1), ("算得面积", 2)],
        ),
        sq(
            "当 $t$ 为何值时 $S$ 最大？并求最大值。",
            f"t={t_max} 时，最大值为 {max_s}",
            4,
            "text",
            rubric=[("配方得 S=-(t-a/2)²+最大值", 2), ("求出 t 与最大值", 2)],
        ),
    ]
    sol = f"$PC={a}-t$，$CQ=2t$，$S=\\dfrac{{1}}{{2}}({a}-t)\\cdot 2t=t({a}-t)=-t^2+{a}t$；当 $t={t_max}$ 时最大，最大值为 ${max_s}$。"
    return mp(stem, subs, sol, tags=["数学建模", "数学运算"])


TEMPLATES = []
TEMPLATES += pair("JM-01", _jm01_m, _jm01_h, 1)
TEMPLATES += pair("JM-02", _jm02_m, _jm02_h, 1)
TEMPLATES += pair("JM-03", _jm03_m, _jm03_h, 1)
TEMPLATES += pair("JM-04", _jm04_m, _jm04_h, 1)
TEMPLATES += pair("JM-05", _jm05_m, _jm05_h, 1)
TEMPLATES += pair("JM-06", _jm06_m, _jm06_h, 1)
TEMPLATES += pair("JM-07", _jm07_m, _jm07_h, 2)
TEMPLATES += pair("JM-08", _jm08_m, _jm08_h, 2)
TEMPLATES += pair("JM-09", _jm09_m, _jm09_h, 2)
TEMPLATES += pair("JM-10", _jm10_m, _jm10_h, 2, h_style="essay_multi_part")
TEMPLATES += pair("JM-11", _jm11_m, _jm11_h, 2)
TEMPLATES += pair("JM-12", _jm12_m, _jm12_h, 2)
TEMPLATES += pair("JM-13", _jm13_m, _jm13_h, 2)
TEMPLATES += pair("JM-14", _jm14_m, _jm14_h, 3)
TEMPLATES += pair("JM-15", _jm15_m, _jm15_h, 3, h_style="essay_multi_part")
TEMPLATES += pair("JM-16", _jm16_m, _jm16_h, 3)
TEMPLATES += pair("JM-17", _jm17_m, _jm17_h, 1)
TEMPLATES += pair("JM-18", _jm18_m, _jm18_h, 1)
TEMPLATES += pair("JM-19", _jm19_m, _jm19_h, 1)
TEMPLATES += pair("JM-20", _jm20_m, _jm20_h, 2)
TEMPLATES += pair("JM-21", _jm21_m, _jm21_h, 2)
TEMPLATES += pair("JM-22", _jm22_m, _jm22_h, 1)
TEMPLATES += pair("JM-23", _jm23_m, _jm23_h, 2)
TEMPLATES += pair("JM-24", _jm24_m, _jm24_h, 2)
TEMPLATES += pair("JM-25", _jm25_m, _jm25_h, 2)
TEMPLATES += pair("JM-26", _jm26_m, _jm26_h, 2)
TEMPLATES += pair("JM-27", _jm27_m, _jm27_h, 2)
TEMPLATES += pair("JM-28", _jm28_m, _jm28_h, 1)
TEMPLATES += pair("JM-29", _jm29_m, _jm29_h, 2)
TEMPLATES += pair("JM-30", _jm30_m, _jm30_h, 2)
TEMPLATES += pair("JM-31", _jm31_m, _jm31_h, 3)
TEMPLATES += pair("JM-32", _jm32_m, _jm32_h, 2)
TEMPLATES += pair("JM-33", _jm33_m, _jm33_h, 3)
TEMPLATES += pair("JM-34", _jm34_m, _jm34_h, 2)
TEMPLATES += pair("JM-35", _jm35_m, _jm35_h, 3)
TEMPLATES += pair("JM-36", _jm36_m, _jm36_h, 3, h_style="essay_multi_part")