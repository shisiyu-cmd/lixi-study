"""高中数学 40 节点 · 中档 + 压轴模板 + 40 套真多选（2–3 正确项）+ 多小问压轴大题。"""

from __future__ import annotations

import math
import random
from fractions import Fraction

from .common import mc, mk, mp, pair, sq


def _sign(c: int) -> str:
    return f"+{c}" if c >= 0 else f"{c}"


# ---------------- SM-01 集合与充要条件 ----------------
def _sm01_m(rng: random.Random):
    pool = list(range(1, 8))
    rng.shuffle(pool)
    a = sorted(pool[:4])
    b = sorted(pool[2:6])
    ans = len(set(a) & set(b))
    return mk(
        f"已知集合 $A=\\{{{','.join(map(str, a))}\\}}$，$B=\\{{{','.join(map(str, b))}\\}}$，求 $A\\cap B$ 的元素个数。",
        ans,
        f"$A\\cap B=\\{{{','.join(map(str, sorted(set(a) & set(b))))}\\}}$，共 ${ans}$ 个元素。",
        [len(set(a) | set(b)), len(a), max(1, ans + 1)],
    )


def _sm01_h(rng: random.Random):
    n = rng.randint(3, 5)
    elems = "，".join(str(i) for i in range(1, n + 1))
    ans = 2**n - 1
    return mk(
        f"集合 $A=\\{{{elems}\\}}$ 的真子集个数是多少？",
        ans,
        f"含 ${n}$ 个元素的集合有 $2^{{{n}}}={2**n}$ 个子集，真子集有 $2^{{{n}}}-1={ans}$ 个。",
        [2**n, ans + 1, ans - 1],
    )


def _sm01_mc(rng: random.Random):
    return mc(
        "下列关于集合与充分必要条件的说法中，正确的有（　　）",
        [
            "空集是任何集合的子集",
            "$x>2$ 是 $x>3$ 的必要不充分条件",
            "若 $A\\subseteq B$，则 $A\\cap B=A$",
            "$x=1$ 是 $x^2=1$ 的必要不充分条件",
        ],
        "ABC",
        "空集是任何集合的子集；x>3⇒x>2 但反之不成立，故为必要不充分条件；A⊆B 时 A∩B=A；x=1 是 x²=1 的充分不必要条件，D 错误。",
    )


# ---------------- SM-02 一元二次不等式与基本不等式 ----------------
def _sm02_m(rng: random.Random):
    a = rng.randint(2, 5)
    return mk(
        f"已知 $x>0$，求 $x+\\dfrac{{{a * a}}}{{x}}$ 的最小值。",
        2 * a,
        f"由基本不等式 $x+\\dfrac{{{a * a}}}{{x}}\\ge 2\\sqrt{{{a * a}}}={2 * a}$，当 $x={a}$ 时取等号。",
        [a, 4 * a, a * a],
    )


def _sm02_h(rng: random.Random):
    r1 = rng.randint(0, 3)
    r2 = r1 + rng.randint(2, 4)
    ans = r2 - r1 - 1
    return mk(
        f"不等式 $x^2-{r1 + r2}x+{r1 * r2}<0$ 的整数解有多少个？",
        ans,
        f"原不等式化为 $(x-{r1})(x-{r2})<0$，解集为 ${r1}<x<{r2}$，其中的整数有 ${ans}$ 个。",
        [ans + 1, r2 - r1, ans - 1 if ans > 1 else ans + 2],
    )


def _sm02_mc(rng: random.Random):
    return mc(
        "下列不等式结论中，正确的有（　　）",
        [
            "若 $a>b>0$，则 $\\dfrac{1}{a}<\\dfrac{1}{b}$",
            "对任意实数 $x$，都有 $x^2+1\\ge 2x$",
            "若 $x>0$，则 $x+\\dfrac{1}{x}\\ge 2$",
            "若 $a>b$，则 $ac^2>bc^2$ 一定成立",
        ],
        "ABC",
        "同号取倒数反向，A 正确；(x-1)²≥0 恒成立，B 正确；基本不等式 x+1/x≥2（x>0），C 正确；c=0 时 ac²=bc²，D 错误。",
    )


# ---------------- SM-03 函数单调性、奇偶性与对称性 ----------------
def _sm03_m(rng: random.Random):
    a = rng.randint(1, 9)
    return mk(
        f"已知 $f(x)$ 是定义在 $\\mathbb{{R}}$ 上的奇函数，且 $f(2)={a}$，求 $f(-2)$ 的值。",
        -a,
        f"奇函数满足 $f(-x)=-f(x)$，故 $f(-2)=-f(2)=-{a}$。",
        [a, 2 * a, -2 * a],
    )


def _sm03_h(rng: random.Random):
    m = rng.randint(2, 5)
    return mk(
        f"若函数 $f(x)=x^2-2ax$ 在区间 $[{m},+\\infty)$ 上单调递增，求实数 $a$ 的最大值。",
        m,
        f"$f(x)=(x-a)^2-a^2$，对称轴为 $x=a$，在 $[a,+\\infty)$ 上递增，故需 $a\\le {m}$，$a$ 的最大值为 ${m}$。",
        [m + 1, m - 1, 2 * m],
    )


def _sm03_mc(rng: random.Random):
    return mc(
        "下列关于函数奇偶性与单调性的说法中，正确的有（　　）",
        [
            "偶函数的图象关于 $y$ 轴对称",
            "奇函数若在 $x=0$ 处有定义，则 $f(0)=0$",
            "函数 $f(x)=\\dfrac{1}{x}$ 在其定义域上单调递减",
            "若对定义域内任意 $x$ 都有 $f(-x)=f(x)$，则 $f(x)$ 为偶函数",
        ],
        "ABD",
        "偶函数关于 y 轴对称、奇函数在 0 处有定义则 f(0)=0 均正确；1/x 在 (-∞,0) 和 (0,+∞) 分别递减，但在整个定义域上不能说不减，C 错误；D 为偶函数定义，正确。",
    )


# ---------------- SM-04 指数、对数比较大小与图像 ----------------
def _sm04_m(rng: random.Random):
    p, q = rng.randint(2, 4), rng.randint(1, 3)
    return mk(
        f"计算：$\\log_2 {2 ** p}+\\log_3 {3 ** q}$。",
        p + q,
        f"$\\log_2 {2 ** p}={p}$，$\\log_3 {3 ** q}={q}$，原式 $={p}+{q}={p + q}$。",
        [p * q, p + q + 1, p - q],
    )


def _sm04_h(rng: random.Random):
    n = rng.randint(2, 4)
    return mk(
        f"计算：$\\log_2 3\\times\\log_3 {2 ** n}$。",
        n,
        f"由换底公式 $\\log_2 3\\times\\log_3 {2 ** n}=\\dfrac{{\\lg 3}}{{\\lg 2}}\\times\\dfrac{{\\lg {2 ** n}}}{{\\lg 3}}=\\log_2 {2 ** n}={n}$。",
        [n + 1, 2 * n, n * n],
    )


def _sm04_mc(rng: random.Random):
    return mc(
        "下列关于指数函数与对数函数的说法中，正确的有（　　）",
        [
            "$y=\\log_a x$（$a>1$）在 $(0,+\\infty)$ 上单调递增",
            "$y=a^x$（$a>1$）的值域为 $\\mathbb{R}$",
            "$\\log_2 3>1>\\log_3 2$",
            "$y=2^x$ 与 $y=\\log_2 x$ 的图象关于直线 $y=x$ 对称",
        ],
        "ACD",
        "a>1 时对数函数递增，A 对；指数函数值域为 (0,+∞)，B 错；log₂3>1，log₃2<1，C 对；互为反函数图象关于 y=x 对称，D 对。",
    )


# ---------------- SM-05 导数几何意义与单调性极值 ----------------
def _sm05_m(rng: random.Random):
    a, x0 = rng.randint(2, 5), rng.randint(2, 3)
    ans = 3 * x0 * x0 - a
    return mk(
        f"曲线 $y=x^3-{a}x$ 在 $x={x0}$ 处的切线斜率是多少？",
        ans,
        f"$y'=3x^2-{a}$，在 $x={x0}$ 处 $k=3\\times {x0 * x0}-{a}={ans}$。",
        [ans + 2, 3 * x0 * x0 + a, x0 * x0 - a],
    )


def _sm05_h(rng: random.Random):
    a = rng.choice([1, 2])
    ans = -4 * a**3
    return mk(
        f"求函数 $f(x)=x^3-{3 * a}x^2$ 的极小值。",
        ans,
        f"$f'(x)=3x^2-{6 * a}x=3x(x-{2 * a})$，极小值点为 $x={2 * a}$，$f({2 * a})={ans}$。",
        [4 * a**3, 0, ans + 4],
    )


def _sm05_mc(rng: random.Random):
    return mc(
        "下列关于导数与函数单调性的说法中，正确的有（　　）",
        [
            "曲线 $y=f(x)$ 在点 $x_0$ 处的切线斜率等于 $f'(x_0)$",
            "$f'(x_0)=0$ 是 $x_0$ 为极值点的充分条件",
            "若 $f'(x)>0$ 在区间 $I$ 上恒成立，则 $f(x)$ 在 $I$ 上单调递增",
            "函数 $f(x)=x^3$ 在 $x=0$ 处取得极值",
        ],
        "AC",
        "导数的几何意义即切线斜率，A 对；f'(x0)=0 只是必要条件（如 y=x³），B 错；导数大于 0 推出单调递增，C 对；y=x³ 在 0 处无极值，D 错。",
    )


# ---------------- SM-06 含参导数与零点/恒成立 ----------------
def _sm06_m(rng: random.Random):
    return mk(
        "若函数 $f(x)=\\ln x-ax$ 在 $x=1$ 处取得极值，求实数 $a$ 的值。",
        1,
        f"$f'(x)=\\dfrac{{1}}{{x}}-a$，由 $f'(1)=1-a=0$ 得 $a=1$；此时 $f'(x)=\\dfrac{{1-x}}{{x}}$，在 $x=1$ 左正右负，确为极大值点。",
        [-1, 2, 0],
    )


def _sm06_h(rng: random.Random):
    stem = "已知函数 $f(x)=x^3-3x+a$。"
    subs = [
        sq(
            "求 $f(x)$ 的极大值点与极小值点；",
            "极大值点 x=-1，极小值点 x=1",
            4,
            "text",
            rubric=[("求导 f'(x)=3x²-3 并求零点", 2), ("结合导数符号判断极值点", 2)],
        ),
        sq(
            "若 $f(x)=0$ 有三个不同实根，求 $a$ 的取值范围；",
            "-2<a<2",
            5,
            "text",
            rubric=[("极大值 f(-1)=a+2>0", 2), ("极小值 f(1)=a-2<0", 2), ("综合得 -2<a<2", 1)],
        ),
        sq(
            "当 $a=4$ 时，求曲线 $y=f(x)$ 在点 $x=1$ 处的切线方程；",
            "y=2",
            4,
            "text",
            rubric=[("求 f(1)=2 与 f'(1)=0", 2), ("写出切线方程 y=2", 2)],
        ),
    ]
    sol = "$f'(x)=3(x²-1)$，极值点 x=-1、1；极大值 a+2、极小值 a-2，故 -2<a<2；a=4 时 f(1)=2，f'(1)=0，切线 y=2。"
    return mp(stem, subs, sol, tags=["逻辑推理", "数学运算"])


def _sm06_mc(rng: random.Random):
    return mc(
        "下列关于导数应用的说法中，正确的有（　　）",
        [
            "若 $f'(x)\\ge 0$ 在区间上恒成立，则 $f(x)$ 在该区间上单调不减",
            "函数在极值点处的导数一定等于 0",
            "函数 $f(x)=e^x-x$ 在 $\\mathbb{R}$ 上有最小值",
            "若 $f''(x_0)>0$，则 $x_0$ 一定是 $f(x)$ 的极小值点",
        ],
        "AC",
        "f'≥0 且不恒为 0 时单调不减，A 对；不可导点也可能取极值，B 错；f'(x)=e^x-1=0 得 x=0 且为最小值点，C 对；还需 f'(x0)=0，D 错。",
    )


# ---------------- SM-07 三角函数图像性质与恒等变换 ----------------
def _sm07_m(rng: random.Random):
    return mk(
        "计算：$\\sin\\dfrac{\\pi}{12}\\cos\\dfrac{\\pi}{12}$。",
        "1/4",
        "由二倍角公式，原式 $=\\dfrac{1}{2}\\sin\\dfrac{\\pi}{6}=\\dfrac{1}{2}\\times\\dfrac{1}{2}=\\dfrac{1}{4}$。",
        ["1/2", "sqrt(3)/4", "sqrt(3)/2"],
    )


def _sm07_h(rng: random.Random):
    k = rng.choice([2, 3, 4])
    return mk(
        f"已知函数 $f(x)=2\\sin(\\omega x)$（$\\omega>0$）的最小正周期为 $\\dfrac{{2\\pi}}{{{k}}}$，求 $\\omega$ 的值。",
        k,
        f"由 $T=\\dfrac{{2\\pi}}{{\\omega}}=\\dfrac{{2\\pi}}{{{k}}}$ 得 $\\omega={k}$。",
        [k + 1, 2 * k, k - 1],
    )


def _sm07_mc(rng: random.Random):
    return mc(
        "下列关于三角函数的说法中，正确的有（　　）",
        [
            "$y=\\sin x$ 的图象关于原点对称",
            "$y=\\cos x$ 是奇函数",
            "$y=\\tan x$ 的最小正周期为 $\\pi$",
            "$y=\\sin 2x$ 的图象可由 $y=\\sin x$ 的图象向右平移 $\\dfrac{\\pi}{2}$ 个单位得到",
        ],
        "AC",
        "sin x 为奇函数关于原点对称，A 对；cos x 为偶函数，B 错；tan x 周期为 π，C 对；y=sin(x-π/2)=-cos x≠sin 2x，D 错。",
    )


# ---------------- SM-08 正余弦定理与最值范围 ----------------
def _sm08_m(rng: random.Random):
    a, b = rng.choice([(3, 4), (4, 6), (5, 6), (3, 5)])
    ans = a * a + b * b - a * b
    return mk(
        f"在 $\\triangle ABC$ 中，$a={a}$，$b={b}$，$C=60^\\circ$，求 $c^2$ 的值。",
        ans,
        f"由余弦定理 $c^2=a^2+b^2-2ab\\cos C={a}^2+{b}^2-{a}\\times {b}={ans}$。",
        [ans + 2, a * a + b * b, ans - a * b],
    )


def _sm08_h(rng: random.Random):
    k = rng.choice([1, 2])
    a, b, c = 4 * k, 5 * k, 6 * k
    area = f"{15 * k * k}*sqrt(7)/4"
    height = f"{5 * k}*sqrt(7)/4"
    stem = f"在 $\\triangle ABC$ 中，$a={a}$，$b={b}$，$c={c}$。"
    subs = [
        sq(
            "求 $\\cos C$ 的值；",
            "1/8",
            3,
            "number",
            rubric=[("由余弦定理列式", 2), ("算得 1/8", 1)],
        ),
        sq(
            "求 $\\triangle ABC$ 的面积；",
            area,
            4,
            "text",
            rubric=[("由 sin²C+cos²C=1 得 sinC", 2), ("代入 S=1/2 ab sinC", 2)],
        ),
        sq(
            "求 $c$ 边上的高 $h_c$；",
            height,
            4,
            "text",
            rubric=[("由等面积法 h_c=2S/c", 2), ("化简得结果", 2)],
        ),
    ]
    sol = (
        f"$\\cos C=\\dfrac{{a^2+b^2-c^2}}{{2ab}}=\\dfrac{{16+25-36}}{{40}}=\\dfrac{{1}}{{8}}$，$\\sin C=\\dfrac{{3\\sqrt{{7}}}}{{8}}$。"
        f"$S=\\dfrac{{1}}{{2}}ab\\sin C={area}$，$h_c=\\dfrac{{2S}}{{c}}={height}$。"
    )
    return mp(stem, subs, sol, tags=["逻辑推理", "数学运算"])


def _sm08_mc(rng: random.Random):
    return mc(
        "下列关于解三角形的说法中，正确的有（　　）",
        [
            "在 $\\triangle ABC$ 中，若 $a>b$，则 $\\sin A>\\sin B$",
            "余弦定理 $c^2=a^2+b^2-2ab\\cos C$ 对任意三角形成立",
            "在 $\\triangle ABC$ 中，若 $\\sin A=\\sin B$，则 $A=B$",
            "在 $\\triangle ABC$ 中，$A>B$ 是 $\\cos A>\\cos B$ 的充分条件",
        ],
        "ABC",
        "由正弦定理 a>b⇔sinA>sinB，A 对；余弦定理适用于任意三角形，B 对；三角形中 sinA=sinB 只能 A=B，C 对；在 (0,π) 上 y=cos x 递减，A>B⇒cosA<cosB，D 错。",
    )


# ---------------- SM-09 平面向量数量积与坐标运算 ----------------
def _sm09_m(rng: random.Random):
    a1, a2, b1, b2 = rng.randint(-3, 4), rng.randint(-3, 4), rng.randint(-3, 4), rng.randint(-3, 4)
    ans = a1 * b1 + a2 * b2
    return mk(
        f"已知向量 $\\vec a=({a1},{a2})$，$\\vec b=({b1},{b2})$，求 $\\vec a\\cdot\\vec b$ 的值。",
        ans,
        f"$\\vec a\\cdot\\vec b={a1}\\times({b1})+{a2}\\times({b2})={ans}$。",
        [a1 * b2 + a2 * b1, ans + 2, ans - 1],
    )


def _sm09_h(rng: random.Random):
    a1, a2, k = rng.randint(1, 4), rng.randint(1, 4), rng.randint(2, 3)
    ans = k * a1
    return mk(
        f"已知向量 $\\vec a=({a1},{a2})$，$\\vec b=(x,{k * a2})$。若 $\\vec a\\parallel\\vec b$，求 $x$ 的值。",
        ans,
        f"由 $\\vec a\\parallel\\vec b$ 得 ${a1}\\times{k * a2}-{a2}x=0$，解得 $x={ans}$。",
        [k * a2, a1, ans + 1],
    )


def _sm09_mc(rng: random.Random):
    return mc(
        "下列关于平面向量的说法中，正确的有（　　）",
        [
            "若 $\\vec a\\cdot\\vec b=0$，则 $\\vec a=\\vec 0$ 或 $\\vec b=\\vec 0$",
            "$\\vec a\\cdot\\vec b=\\vec b\\cdot\\vec a$",
            "$|\\vec a|=\\sqrt{\\vec a\\cdot\\vec a}$",
            "若 $\\vec a\\parallel\\vec b$，则 $|\\vec a\\cdot\\vec b|=|\\vec a||\\vec b|$",
        ],
        "BCD",
        "a·b=0 还可能两向量垂直，A 错；数量积满足交换律，B 对；|a|²=a·a，C 对；共线时夹角 0 或 π，|cosθ|=1，D 对。",
    )


# ---------------- SM-10 等差与等比数列 ----------------
def _sm10_m(rng: random.Random):
    a1, d = rng.randint(1, 5), rng.randint(2, 4)
    ans = a1 + 9 * d
    return mk(
        f"已知等差数列 $\\{{a_n\\}}$ 的首项 $a_1={a1}$，公差 $d={d}$，求 $a_{10}$。",
        ans,
        f"$a_{{10}}=a_1+9d={a1}+9\\times {d}={ans}$。",
        [ans + d, a1 + 10 * d, ans - 2],
    )


def _sm10_h(rng: random.Random):
    q = rng.choice([2, 3])
    ans = sum(q**i for i in range(6))
    return mk(
        f"已知等比数列 $\\{{a_n\\}}$ 的首项 $a_1=1$，公比 $q={q}$，求前 6 项和 $S_6$。",
        ans,
        f"$S_6=\\dfrac{{a_1(1-q^6)}}{{1-q}}=\\dfrac{{1-{q ** 6}}}{{1-{q}}}={ans}$。",
        [ans + q, q**6, ans // 2],
    )


def _sm10_mc(rng: random.Random):
    return mc(
        "下列关于数列的说法中，正确的有（　　）",
        [
            "等差数列中 $a_n=a_1+(n-1)d$",
            "等比数列中 $a_n=a_1q^n$",
            "若数列 $\\{a_n\\}$ 满足 $a_{n+1}-a_n$ 为常数，则它是等差数列",
            "等比数列前 $n$ 项和公式 $S_n=\\dfrac{a_1(1-q^n)}{1-q}$ 对 $q=1$ 也成立",
        ],
        "AC",
        "等差通项为 a1+(n-1)d，A 对；等比通项为 a1q^{n-1}，B 错；差为常数即等差，C 对；q=1 时分母为 0，应 Sn=na1，D 错。",
    )


# ---------------- SM-11 递推通项与错位相减/裂项求和 ----------------
def _sm11_m(rng: random.Random):
    n = rng.randint(5, 9)
    ans = f"{n}/{n + 1}"
    return mk(
        f"求数列 $\\left\\{{\\dfrac{{1}}{{k(k+1)}}\\right\\}}$ 的前 ${n}$ 项和 $S_{n}$。",
        ans,
        f"$\\dfrac{{1}}{{k(k+1)}}=\\dfrac{{1}}{{k}}-\\dfrac{{1}}{{k+1}}$，裂项相消得 $S_n=1-\\dfrac{{1}}{{{n + 1}}}={ans}$。",
        ["1/2", f"{n - 1}/{n}", f"{n}/{n + 2}"],
    )


def _sm11_h(rng: random.Random):
    n = rng.randint(3, 5)
    ans = (n - 1) * 2**n + 1
    return mk(
        f"已知数列 $a_k=k\\cdot 2^{{k-1}}$，求其前 ${n}$ 项和 $S_{{{n}}}$ 的值。",
        ans,
        f"用错位相减法得 $S_n=(n-1)2^n+1$，代入 $n={n}$ 得 ${ans}$。",
        [n * 2**n + 1, (n - 1) * 2 ** (n - 1) + 1, ans - 2**n],
    )


def _sm11_mc(rng: random.Random):
    return mc(
        "下列关于数列求和方法的中，正确的有（　　）",
        [
            "错位相减法适用于“等差×等比”型数列求和",
            "裂项相消中 $\\dfrac{1}{n(n+1)}=\\dfrac{1}{n}-\\dfrac{1}{n+1}$",
            "若 $a_{n+1}-a_n=2n$，可用累加法求通项",
            "累乘法适用于 $a_{n+1}=a_n+2n$ 型数列",
        ],
        "ABC",
        "错位相减用于等差×等比型，A 对；裂项公式正确，B 对；差为 f(n) 时用累加法，C 对；D 描述的是累加法而非累乘法，D 错。",
    )


# ---------------- SM-12 空间线面平行与垂直判定 ----------------
def _sm12_m(rng: random.Random):
    return mk(
        "在正方体 $ABCD-A_1B_1C_1D_1$ 中，异面直线 $AB_1$ 与 $BC_1$ 所成角的大小是多少度？",
        60,
        "连接 $AD_1$，则 $AD_1\\parallel BC_1$，△AB₁D₁ 为等边三角形，故所成角为 60°。",
        [45, 90, 30],
    )


def _sm12_h(rng: random.Random):
    return mk(
        "在正方体 $ABCD-A_1B_1C_1D_1$ 中，直线 $A_1B$ 与平面 $ABCD$ 所成角的大小是多少度？",
        45,
        "A₁ 在平面 ABCD 上的射影为 A，∠A₁BA 即线面角，$\\tan\\angle A_1BA=\\dfrac{A_1A}{AB}=1$，故为 45°。",
        [30, 60, 90],
    )


def _sm12_mc(rng: random.Random):
    return mc(
        "下列关于空间线面位置关系的说法中，正确的有（　　）",
        [
            "垂直于同一条直线的两条直线一定平行",
            "若 $a\\parallel\\alpha$，$b\\subset\\alpha$，则 $a\\parallel b$",
            "垂直于同一个平面的两条直线平行",
            "若 $l\\perp\\alpha$，$l\\subset\\beta$，则 $\\alpha\\perp\\beta$",
        ],
        "CD",
        "垂直于同一直线的两直线可能相交/异面，A 错；线面平行时直线与平面内直线可能异面，B 错；C 为线面垂直性质定理，正确；面面垂直判定定理，D 正确。",
    )


# ---------------- SM-13 空间向量求线面角、二面角与距离 ----------------
def _sm13_m(rng: random.Random):
    return mk(
        "直线 $l$ 的方向向量为 $\\vec d=(1,0,0)$，平面 $\\alpha$ 的法向量为 $\\vec n=(1,1,0)$，求直线 $l$ 与平面 $\\alpha$ 所成角的大小（度）。",
        45,
        "$\\sin\\theta=|\\cos\\langle\\vec d,\\vec n\\rangle|=\\dfrac{1}{\\sqrt2}=\\dfrac{\\sqrt2}{2}$，故线面角为 $45^\\circ$。",
        [30, 60, 90],
    )


def _sm13_h(rng: random.Random):
    a, b, c = rng.randint(-2, 2), rng.randint(-2, 2), rng.randint(-2, 2)
    k = rng.randint(1, 4)
    d = 3 * k - (a + 2 * b + 2 * c)
    return mk(
        f"求点 $P({a},{b},{c})$ 到平面 $x+2y+2z{_sign(d)}=0$ 的距离。",
        k,
        f"距离 $d=\\dfrac{{|{a}+2\\times({b})+2\\times({c}){_sign(d)}|}}{{\\sqrt{{1^2+2^2+2^2}}}}=\\dfrac{{{3 * k}}}{{3}}={k}$。",
        [k + 1, 3 * k, k - 1 if k > 1 else k + 2],
    )


def _sm13_mc(rng: random.Random):
    return mc(
        "下列关于空间向量应用的说法中，正确的有（　　）",
        [
            "用方向向量与法向量求线面角时，$\\sin\\theta=|\\cos\\langle\\vec d,\\vec n\\rangle|$",
            "二面角的余弦值一定为正数",
            "点到平面的距离等于斜线段向量在法向量方向投影的绝对值",
            "若直线的方向向量与平面的法向量垂直，则直线与平面平行或在平面内",
        ],
        "ACD",
        "线面角公式 A 正确；二面角余弦可正可负（需结合图形判断锐钝），B 错；C 为点面距向量公式，正确；方向向量⊥法向量 ⇒ 方向向量平行平面，直线与平面平行或在面内，D 正确。",
    )


# ---------------- SM-14 直线与圆的位置关系 ----------------
def _sm14_m(rng: random.Random):
    c = rng.choice([5, 10, 15])
    return mk(
        f"求圆 $x^2+y^2=25$ 的圆心到直线 $3x+4y-{c}=0$ 的距离。",
        c // 5,
        f"圆心 $(0,0)$，$d=\\dfrac{{|{-c}|}}{{\\sqrt{{3^2+4^2}}}}={c // 5}$。",
        [c // 5 + 1, c, c // 5 - 1 if c > 5 else c // 5 + 2],
    )


def _sm14_h(rng: random.Random):
    k = rng.choice([1, 2])
    ans = f"{2 * k}*sqrt(5)"
    return mk(
        f"直线 $x+2y-{5 * k}=0$ 被圆 $x^2+y^2={10 * k * k}$ 截得的弦长是多少？",
        ans,
        f"圆心到直线距离 $d=\\dfrac{{{5 * k}}}{{\\sqrt5}}=\\sqrt5\\times {k}$，半径 $r=\\sqrt{{10}}\\times {k}$，弦长 $=2\\sqrt{{r^2-d^2}}={ans}$。",
        [f"{k}*sqrt(5)", f"{2 * k}*sqrt(10)", f"{4 * k}*sqrt(5)"],
    )


def _sm14_mc(rng: random.Random):
    return mc(
        "下列关于直线与圆的位置关系的说法中，正确的有（　　）",
        [
            "直线与圆相交时，圆心到直线的距离小于半径",
            "过圆上一点的切线有且只有一条",
            "两圆圆心距大于两半径之和时两圆相交",
            "弦长公式为 $l=2\\sqrt{r^2-d^2}$",
        ],
        "ABD",
        "相交 ⇔ d<r，A 对；圆上一点切线唯一，B 对；圆心距大于半径和应外离，C 错；D 为垂径定理弦长公式，正确。",
        fig={"type": "circle_line", "params": {"r": 5, "d": 3}, "strict_match": True},
    )


# ---------------- SM-15 椭圆、双曲线与抛物线离心率 ----------------
def _sm15_m(rng: random.Random):
    a = rng.randint(5, 9)
    c = rng.randint(2, a - 1)
    f = Fraction(c, a)
    return mk(
        f"椭圆的长半轴长为 ${a}$，半焦距为 ${c}$，求椭圆的离心率。",
        f"{f.numerator}/{f.denominator}",
        f"$e=\\dfrac{{c}}{{a}}=\\dfrac{{{c}}}{{{a}}}={f.numerator}/{f.denominator}$。",
        ["1/2", "2/3", f"{f.numerator}/{f.denominator + 1}"],
    )


def _sm15_h(rng: random.Random):
    return mk(
        "求双曲线 $\\dfrac{x^2}{9}-\\dfrac{y^2}{16}=1$ 的离心率。",
        "5/3",
        "由 $a^2=9,b^2=16$ 得 $a=3,c=\\sqrt{9+16}=5$，$e=\\dfrac{c}{a}=\\dfrac{5}{3}$。",
        ["4/3", "5/4", "3/5"],
    )


def _sm15_mc(rng: random.Random):
    return mc(
        "下列关于圆锥曲线的说法中，正确的有（　　）",
        [
            "椭圆的离心率 $e\\in(0,1)$",
            "双曲线 $\\dfrac{x^2}{a^2}-\\dfrac{y^2}{b^2}=1$ 的渐近线为 $y=\\pm\\dfrac{b}{a}x$",
            "抛物线 $y^2=2px$ 的焦点坐标为 $(\\dfrac{p}{2},0)$",
            "双曲线的离心率满足 $0<e<1$",
        ],
        "ABC",
        "椭圆离心率 0<e<1，A 对；双曲线渐近线方程正确，B 对；抛物线焦点坐标正确，C 对；双曲线 e>1，D 错。",
    )


# ---------------- SM-16 直线与圆锥曲线联立、韦达与定点 ----------------
def _sm16_m(rng: random.Random):
    return mk(
        "直线 $y=x-1$ 与椭圆 $\\dfrac{x^2}{4}+y^2=1$ 相交于两点，求这两点横坐标之和。",
        "8/5",
        "联立得 $5x^2-8x=0$，故 $x_1+x_2=\\dfrac{8}{5}$。",
        ["2", "4/5", "8/3"],
    )


def _sm16_h(rng: random.Random):
    stem = "已知椭圆 $C:\\dfrac{x^2}{4}+\\dfrac{y^2}{3}=1$，右焦点为 $F$，直线 $l:y=x-1$ 与椭圆交于 $A、B$ 两点，$O$ 为原点。"
    subs = [
        sq("求椭圆 $C$ 的离心率；", "1/2", 3, "number", rubric=[("求 c=1", 1), ("e=c/a=1/2", 2)]),
        sq(
            "求弦长 $|AB|$；",
            "24/7",
            5,
            "text",
            rubric=[("联立得 7x²-8x-8=0 并写出韦达", 2), ("用弦长公式 √(1+k²)|x1-x2| 算得 24/7", 3)],
        ),
        sq(
            "求 $\\triangle AOB$ 的面积；",
            "6*sqrt(2)/7",
            5,
            "text",
            rubric=[("求 O 到直线距离 d=1/√2", 2), ("S=1/2·|AB|·d 得结果", 3)],
        ),
    ]
    sol = "c=1，e=1/2；联立得 7x²-8x-8=0，|AB|=√2·√((8/7)²+32/7)=24/7；O 到 l 距离 1/√2，S=6√2/7。"
    return mp(stem, subs, sol, tags=["逻辑推理", "数学运算"])


def _sm16_mc(rng: random.Random):
    return mc(
        "下列关于直线与圆锥曲线的说法中，正确的有（　　）",
        [
            "直线与椭圆相交时，联立消元所得一元二次方程的判别式 $\\Delta>0$",
            "对一元二次方程 $ax^2+bx+c=0$，有两根时 $x_1+x_2=-\\dfrac{b}{a}$，$x_1x_2=\\dfrac{c}{a}$",
            "弦长公式 $|AB|=\\sqrt{1+k^2}|x_1-x_2|$",
            "直线与圆锥曲线只有一个公共点时，直线一定与曲线相切",
        ],
        "ABC",
        "相交对应 Δ>0，A 对；韦达定理正确，B 对；弦长公式正确，C 对；直线与双曲线渐近线平行时也只有一个交点但不相切，D 错。",
    )


# ---------------- SM-17 排列组合、条件概率与分布列 ----------------
def _sm17_m(rng: random.Random):
    n = rng.randint(4, 7)
    ans = math.comb(n, 2)
    return mk(
        f"从 ${n}$ 名同学中任选 2 名参加座谈会，共有多少种不同的选法？",
        ans,
        f"$C_{{{n}}}^2=\\dfrac{{{n}\\times {n - 1}}}{{2}}={ans}$ 种。",
        [n * (n - 1), ans * 2, n + 2],
    )


def _sm17_h(rng: random.Random):
    r, w = rng.choice([(3, 2), (4, 2), (5, 3), (3, 4)])
    f = Fraction(r - 1, r + w - 1)
    ans = f"{f.numerator}/{f.denominator}"
    return mk(
        f"袋中有 ${r}$ 个红球和 ${w}$ 个白球（除颜色外相同），不放回地摸两次，已知第一次摸到红球，求第二次也摸到红球的概率。",
        ans,
        f"第一次摸走一个红球后剩 ${r - 1}$ 红 ${w}$ 白，共 ${r + w - 1}$ 个，概率 $=\\dfrac{{{r - 1}}}{{{r + w - 1}}}={ans}$。",
        ["1/2", "2/3", "3/5"],
    )


def _sm17_mc(rng: random.Random):
    return mc(
        "下列关于概率事件的说法中，正确的有（　　）",
        [
            "互斥事件一定是对立事件",
            "对立事件一定互斥",
            "若 $A、B$ 相互独立，则 $P(AB)=P(A)P(B)$",
            "对任意事件 $A$ 都有 $0\\le P(A)\\le 1$",
        ],
        "BCD",
        "互斥不一定对立（对立要求并事件为全集），A 错；对立一定互斥，B 对；独立事件乘法公式 C 对；概率基本性质 D 对。",
    )


# ---------------- SM-18 抽样统计、线性回归与独立性检验 ----------------
def _sm18_m(rng: random.Random):
    a, b = rng.choice([(3, 2), (4, 3), (5, 3), (2, 3)])
    total = 10 * (a + b)
    ans = 10 * a
    return mk(
        f"某校共有男生与女生人数之比为 ${a}:{b}$，用分层抽样从中抽取 ${total}$ 人，应抽取男生多少人？",
        ans,
        f"抽样比相同，男生人数 $=\\dfrac{{{a}}}{{{a}+{b}}}\\times {total}={ans}$。",
        [10 * b, ans + 5, total // 2],
    )


def _sm18_h(rng: random.Random):
    d = rng.choice([2, 4, 6])
    a = rng.randint(1, 5)
    data = [a, a + d, a + 2 * d, a + 3 * d]
    ans = 5 * d * d // 4
    return mk(
        f"求数据 ${a}，{a + d}，{a + 2 * d}，{a + 3 * d}$ 的方差。",
        ans,
        f"平均数 $\\bar x={a + 1.5 * d:g}$，方差 $s^2=\\dfrac{{1}}{{4}}\\sum(x_i-\\bar x)^2=\\dfrac{{5}}{{4}}d^2={ans}$。",
        [ans * 2, d * d, ans + d],
    )


def _sm18_mc(rng: random.Random):
    return mc(
        "下列关于统计与回归分析的说法中，正确的有（　　）",
        [
            "回归直线一定经过样本中心点 $(\\bar x,\\bar y)$",
            "残差平方和越小，回归模型拟合效果越好",
            "相关系数 $r$ 可以取任意实数",
            "独立性检验中 $K^2$ 越大，认为两个分类变量有关联的把握越大",
        ],
        "ABD",
        "回归直线过样本中心点，A 对；残差平方和越小拟合越好，B 对；相关系数满足 |r|≤1，C 错；K² 越大越拒绝独立性假设，D 对。",
    )


# ---------------- SM-19 全称量词与存在量词 ----------------
def _sm19_m(rng: random.Random):
    c = rng.randint(1, 3)
    ans = c * c + 1
    return mk(
        f"若命题“$\\forall x\\in\\mathbb{{R}}$，$x^2-{2 * c}x+a>0$”为真命题，求整数 $a$ 的最小值。",
        ans,
        f"$x^2-{2 * c}x+a=(x-{c})^2+a-{c * c}>0$ 恒成立，需 $a>{c * c}$，故最小整数 $a={ans}$。",
        [c * c, ans + 1, 1],
    )


def _sm19_h(rng: random.Random):
    return mk(
        "若命题“$\\forall x\\in[1,2]$，$x^2-ax+1>0$”为真命题，求整数 $a$ 的最大值。",
        1,
        "$a<x+\\dfrac{1}{x}$ 在 $[1,2]$ 恒成立，而 $x+\\dfrac{1}{x}$ 在 $[1,2]$ 上最小值为 2（x=1），故 $a<2$，整数 $a$ 最大为 1。",
        [2, 0, 3],
    )


def _sm19_mc(rng: random.Random):
    return mc(
        "下列关于命题否定的说法中，正确的有（　　）",
        [
            "命题“$\\forall x\\in\\mathbb{R}$，$x^2\\ge 0$”的否定是“$\\exists x\\in\\mathbb{R}$，$x^2<0$”",
            "命题“$\\exists x\\in\\mathbb{R}$，$x^2+1\\le 0$”是真命题",
            "“所有正方形都是矩形”的否定是“存在正方形不是矩形”",
            "若 $p$ 是真命题，则 $\\neg p$ 是假命题",
        ],
        "ACD",
        "全称命题的否定是存在命题且否定结论，A 对；x²+1≤0 无实解，B 错；全称命题否定为存在命题，C 对；真命题的否定为假，D 对。",
    )


# ---------------- SM-20 定义域值域与分段函数 ----------------
def _sm20_m(rng: random.Random):
    c, m = rng.randint(1, 4), rng.choice([3, 4])
    ans = (m - 1) ** 2 + c - 1
    return mk(
        f"求函数 $f(x)=x^2-2x+{c}$ 在区间 $[0,{m}]$ 上的最大值。",
        ans,
        f"$f(x)=(x-1)^2+{c - 1}$，对称轴 $x=1$，区间端点 $x={m}$ 离对称轴更远，最大值 $f({m})={ans}$。",
        [c, ans + 1, (c * 2)],
    )


def _sm20_h(rng: random.Random):
    n = rng.randint(1, 3)
    ans = 2 * n * n + 1
    return mk(
        f"已知分段函数 $f(x)=\\begin{{cases}}2x+1,&x\\ge 0\\\\ x^2,&x<0\\end{{cases}}$，求 $f(f(-{n}))$ 的值。",
        ans,
        f"$f(-{n})={n * n}$，$f({n * n})=2\\times {n * n}+1={ans}$。",
        [2 * n + 1, n * n, ans + 2],
    )


def _sm20_mc(rng: random.Random):
    return mc(
        "下列关于函数概念的说法中，正确的有（　　）",
        [
            "函数 $y=\\sqrt{x-1}+\\dfrac{1}{x-2}$ 的定义域为 $[1,2)\\cup(2,+\\infty)$",
            "函数 $y=x^2$ 在 $[0,+\\infty)$ 上的值域是 $[0,+\\infty)$",
            "分段函数在定义域的不同部分可以用不同解析式表示",
            "定义域相同的两个函数一定是同一函数",
        ],
        "ABC",
        "需 x≥1 且 x≠2，A 对；y=x² 在 [0,+∞) 值域 [0,+∞)，B 对；分段函数定义即如此，C 对；同一函数还要求对应关系相同，D 错。",
    )


# ---------------- SM-21 幂函数、零点存在定理与二分法 ----------------
def _sm21_m(rng: random.Random):
    c = rng.randint(3, 5)
    return mk(
        f"函数 $f(x)=x^3+x-{c}$ 的零点所在区间是 $(n,n+1)$，其中 $n$ 为整数，求 $n$ 的值。",
        1,
        f"$f(1)=2-{c}<0$，$f(2)=10-{c}>0$，且 $f(x)$ 在 $\\mathbb{{R}}$ 上单调递增，故零点在 $(1,2)$ 内，$n=1$。",
        [0, 2, 3],
    )


def _sm21_h(rng: random.Random):
    return mk(
        "用二分法求函数 $f(x)=x^2-2$ 在区间 $[1,2]$ 内的零点，经过 2 次二分后所得区间的长度为多少？",
        "1/4",
        "初始区间长度为 1，每次二分区间长度减半，2 次后长度为 $\\dfrac{1}{2^2}=\\dfrac{1}{4}$。",
        ["1/2", "1/8", "1/3"],
    )


def _sm21_mc(rng: random.Random):
    return mc(
        "下列关于零点与幂函数的说法中，正确的有（　　）",
        [
            "若 $f(a)f(b)<0$ 且 $f(x)$ 在 $[a,b]$ 上连续，则 $f(x)$ 在 $(a,b)$ 内有零点",
            "若 $f(a)f(b)>0$，则 $(a,b)$ 内一定没有零点",
            "幂函数 $y=x^\\alpha$ 的图象都过点 $(1,1)$",
            "函数 $y=x^3$ 在定义域上只有一个零点",
        ],
        "ACD",
        "零点存在定理 A 正确；f(a)f(b)>0 时也可能有偶数个零点，B 错；幂函数在 x=1 处均为 1，C 对；y=x³ 仅零点 x=0，D 对。",
    )


# ---------------- SM-22 y=Asin(ωx+φ) ----------------
def _sm22_m(rng: random.Random):
    return mk(
        "函数 $f(x)=2\\sin\\left(2x+\\dfrac{\\pi}{6}\\right)$ 的最大值是多少？",
        2,
        "正弦函数最大值为 1，故 $f(x)$ 的最大值为 $2\\times 1=2$。",
        [1, 4, -2],
    )


def _sm22_h(rng: random.Random):
    A, B = rng.randint(1, 3), rng.randint(0, 2)
    ans = A + B
    return mk(
        f"求函数 $f(x)={A}\\sin 2x+{B}$ 在区间 $[0,\\dfrac{{\\pi}}{{2}}]$ 上的最大值。",
        ans,
        f"$x\\in[0,\\dfrac{{\\pi}}{{2}}]$ 时 $2x\\in[0,\\pi]$，$\\sin 2x\\in[0,1]$，最大值 $={A}+{B}={ans}$。",
        [A, B, ans + 1],
    )


def _sm22_mc(rng: random.Random):
    return mc(
        "下列关于三角函数图象变换的说法中，正确的有（　　）",
        [
            "$y=A\\sin(\\omega x+\\varphi)$ 的最小正周期为 $\\dfrac{2\\pi}{|\\omega|}$",
            "将 $y=\\sin 2x$ 的图象向左平移 $\\dfrac{\\pi}{6}$ 个单位得 $y=\\sin\\left(2x+\\dfrac{\\pi}{3}\\right)$",
            "把 $y=\\sin x$ 图象的横坐标伸长为原来的 2 倍得到 $y=\\sin 2x$",
            "函数 $y=\\sin(2x+\\varphi)$ 为偶函数时 $\\varphi=\\dfrac{\\pi}{2}+k\\pi$（$k\\in\\mathbb{Z}$）",
        ],
        "ABD",
        "周期公式 A 对；左移 π/6 得 sin[2(x+π/6)]=sin(2x+π/3)，B 对；横坐标伸长 2 倍得 y=sin(x/2)，C 错；需 φ=π/2+kπ 使 sin(2x+φ)=±cos2x，D 对。",
    )


# ---------------- SM-23 二倍角降幂合一变形 ----------------
def _sm23_m(rng: random.Random):
    return mk(
        "计算：$\\cos^2\\dfrac{\\pi}{8}-\\sin^2\\dfrac{\\pi}{8}$。",
        "sqrt(2)/2",
        "由二倍角公式，原式 $=\\cos\\dfrac{\\pi}{4}=\\dfrac{\\sqrt{2}}{2}$。",
        ["1/2", "sqrt(3)/2", "1"],
    )


def _sm23_h(rng: random.Random):
    a = rng.randint(2, 4)
    ans = f"{a}*sqrt(2)"
    return mk(
        f"求函数 $f(x)={a}\\sin x+{a}\\cos x$ 的最大值。",
        ans,
        f"$f(x)={a}\\sqrt{{2}}\\sin\\left(x+\\dfrac{{\\pi}}{{4}}\\right)$，最大值为 ${ans}$。",
        [a, 2 * a, f"{a}*sqrt(3)"],
    )


def _sm23_mc(rng: random.Random):
    return mc(
        "下列关于三角恒等变换的式子中，正确的有（　　）",
        [
            "$\\sin 2x=2\\sin x\\cos x$",
            "$\\cos 2x=\\cos^2x-\\sin^2x=2\\cos^2x-1$",
            "$a\\sin x+b\\cos x=\\sqrt{a^2+b^2}\\sin(x+\\varphi)$（其中 $\\tan\\varphi=\\dfrac{b}{a}$）",
            "$\\tan 2x=2\\tan x$",
        ],
        "ABC",
        "二倍角正弦、余弦公式 A、B 正确；辅助角公式 C 正确；tan2x=2tanx/(1-tan²x)，D 错。",
    )


# ---------------- SM-24 向量投影与极化恒等式 ----------------
def _sm24_m(rng: random.Random):
    p, q = rng.randint(1, 5), rng.randint(1, 5)
    r = rng.randint(2, 4)
    return mk(
        f"已知向量 $\\vec a=({p},{q})$，$\\vec b=({r},0)$，求 $\\vec a$ 在 $\\vec b$ 方向上的投影。",
        p,
        f"投影 $=\\dfrac{{\\vec a\\cdot\\vec b}}{{|\\vec b|}}=\\dfrac{{{p}\\times {r}}}{{{r}}}={p}$。",
        [q, p + r, p * r],
    )


def _sm24_h(rng: random.Random):
    dot, half, ans = rng.choice([(7, 3, 4), (9, 4, 5), (16, 3, 5), (12, 2, 4)])
    return mk(
        f"在 $\\triangle ABC$ 中，$M$ 为 $BC$ 的中点，$\\overrightarrow{{AB}}\\cdot\\overrightarrow{{AC}}={dot}$，$BC={2 * half}$，求中线 $AM$ 的长。",
        ans,
        f"由极化恒等式 $\\overrightarrow{{AB}}\\cdot\\overrightarrow{{AC}}=AM^2-\\left(\\dfrac{{BC}}{{2}}\\right)^2$，得 $AM^2={dot}+{half}^2={ans * ans}$，所以 $AM={ans}$。",
        [ans + 1, ans - 1, dot],
    )


def _sm24_mc(rng: random.Random):
    return mc(
        "下列关于平面向量结论的说法中，正确的有（　　）",
        [
            "若 $\\vec a\\cdot\\vec b>0$，则 $\\vec a$ 与 $\\vec b$ 的夹角一定为锐角",
            "在 $\\triangle ABC$ 中，$M$ 为 $BC$ 中点，则 $\\overrightarrow{AB}\\cdot\\overrightarrow{AC}=AM^2-\\dfrac{BC^2}{4}$",
            "三点 $A、B、C$ 共线的充要条件是存在实数 $\\lambda$ 使 $\\overrightarrow{AB}=\\lambda\\overrightarrow{AC}$",
            "若 $\\vec a\\cdot\\vec b=|\\vec a||\\vec b|$，则 $\\vec a$ 与 $\\vec b$ 同向共线",
        ],
        "BCD",
        "a·b>0 时夹角也可为 0（同向共线不是锐角），A 错；B 为极化恒等式，正确；C 为共线向量定理（A 显然），正确；D 由 cosθ=1 得同向，正确。",
    )


# ---------------- SM-25 复数 ----------------
def _sm25_m(rng: random.Random):
    a, b = rng.randint(1, 5), rng.randint(1, 5)
    ans = a + b
    return mk(
        f"计算复数 $z=({a}+{b}i)(1-i)$ 的实部。",
        ans,
        f"$z=({a}+{b}i)(1-i)=({a}+{b})+({b}-{a})i$，实部为 ${a}+{b}={ans}$。",
        [b - a, a, a - b],
    )


def _sm25_h(rng: random.Random):
    return mk(
        "已知复数 $z=\\dfrac{3+4i}{1-2i}$，求 $|z|^2$ 的值。",
        5,
        "$|z|^2=\\dfrac{|3+4i|^2}{|1-2i|^2}=\\dfrac{25}{5}=5$。",
        [25, 1, 5 * 5],
    )


def _sm25_mc(rng: random.Random):
    return mc(
        "下列关于复数的说法中，正确的有（　　）",
        [
            "复数 $z=a+bi$ 为纯虚数的充要条件是 $a=0$ 且 $b\\ne 0$",
            "$z\\cdot\\bar z=|z|^2$",
            "若 $z^2$ 为实数，则 $z$ 为实数或纯虚数",
            "$|z_1+z_2|=|z_1|+|z_2|$ 对任意复数 $z_1,z_2$ 恒成立",
        ],
        "ABC",
        "纯虚数定义 A 对；共轭乘积模平方 B 对；z² 实部 a²-b²=0 ⇒ a=±b，对应实数或纯虚数（b=0 或 a=0），C 对；模满足三角不等式而非恒等于，D 错。",
    )


# ---------------- SM-26 柱锥台表面积体积与外接球 ----------------
def _sm26_m(rng: random.Random):
    a = rng.choice([2, 4, 6])
    ans = 3 * a * a
    return mk(
        f"正方体的棱长为 ${a}$，求其外接球表面积与 $\\pi$ 的比值。",
        ans,
        f"正方体外接球直径等于体对角线 $\\sqrt{{3}}a$，$R=\\dfrac{{\\sqrt3 a}}{{2}}$，$S=4\\pi R^2=3\\pi a^2$，比值为 $3\\times {a}^2={ans}$。",
        [4 * a * a, ans + 2, a * a],
    )


def _sm26_h(rng: random.Random):
    k = rng.choice([1, 2])
    r, h, l = 3 * k, 4 * k, 5 * k
    ans = r * l
    return mk(
        f"圆锥的底面半径为 ${r}$，高为 ${h}$，求其侧面积与 $\\pi$ 的比值。",
        ans,
        f"母线 $l=\\sqrt{{{r}^2+{h}^2}}={l}$，侧面积 $S=\\pi rl={ans}\\pi$，比值为 ${ans}$。",
        [r * h, ans + 5, 2 * r * r],
    )


def _sm26_mc(rng: random.Random):
    return mc(
        "下列关于空间几何体度量公式的说法中，正确的有（　　）",
        [
            "球的体积公式为 $V=\\dfrac{4}{3}\\pi R^3$",
            "圆锥侧面积公式为 $S=\\pi rl$（$l$ 为母线长）",
            "棱长为 $a$ 的正方体外接球直径为 $\\sqrt3 a$",
            "锥体的体积是等底等高柱体体积的 3 倍",
        ],
        "ABC",
        "球体积公式正确，A 对；圆锥侧面积公式正确，B 对；正方体外接球直径等于体对角线 √3a，C 对；锥体体积是柱体的 1/3，D 错。",
    )


# ---------------- SM-27 互斥、对立与相互独立事件 ----------------
def _sm27_m(rng: random.Random):
    p, q = rng.choice([(0.4, 0.5), (0.6, 0.5), (0.8, 0.5), (0.4, 0.6)])
    ans = round(p * q, 2)
    return mk(
        f"已知事件 $A、B$ 相互独立，$P(A)={p}$，$P(B)={q}$，求 $P(AB)$。",
        ans,
        f"$P(AB)=P(A)P(B)={p}\\times {q}={ans}$。",
        [round(p + q, 2), round(p * (1 - q), 2), round(1 - p * q, 2)],
    )


def _sm27_h(rng: random.Random):
    p, q = rng.choice([(0.6, 0.7), (0.5, 0.6), (0.6, 0.8), (0.9, 0.5)])
    ans = round(1 - (1 - p) * (1 - q), 3)
    return mk(
        f"甲、乙两人独立地各射击一次，命中概率分别为 ${p}$ 和 ${q}$，求至少有一人命中的概率。",
        ans,
        f"至少一人命中概率 $=1-P(\\text{{均未命中}})=1-(1-{p})(1-{q})={ans}$。",
        [round(p * q, 3), round(p + q - p * q, 3), round((1 - p) * (1 - q), 3)],
    )


def _sm27_mc(rng: random.Random):
    return mc(
        "下列关于事件关系的说法中，正确的有（　　）",
        [
            "若 $A、B$ 互斥，则 $P(A+B)=P(A)+P(B)$",
            "若 $A、B$ 对立，则 $P(A)+P(B)=1$",
            "若 $A、B$ 相互独立，则 $P(AB)=P(A)P(B)$",
            "互斥事件一定相互独立",
        ],
        "ABC",
        "互斥事件并概率等于和，A 对；对立事件和为全集，B 对；独立事件乘法公式 C 对；互斥事件一般不能同时发生，不独立（非零概率时），D 错。",
    )


# ---------------- SM-28 空间向量求距离与截面 ----------------
def _sm28_m(rng: random.Random):
    p = rng.choice([3, 6])
    return mk(
        f"平面 $\\alpha$ 的一个法向量为 $\\vec n=(1,2,2)$，点 $A$ 是平面 $\\alpha$ 内一点，$\\overrightarrow{{AP}}=({p},0,0)$，求点 $P$ 到平面 $\\alpha$ 的距离。",
        p // 3,
        f"$d=\\dfrac{{|\\overrightarrow{{AP}}\\cdot\\vec n|}}{{|\\vec n|}}=\\dfrac{{{p}}}{{3}}={p // 3}$。",
        [p, p // 3 + 1, 3],
    )


def _sm28_h(rng: random.Random):
    a = rng.choice([2, 4])
    ans = a * a // 2
    return mk(
        f"在棱长为 ${a}$ 的正方体 $ABCD-A_1B_1C_1D_1$ 中，求点 $B$ 到平面 $AB_1C$ 的距离的平方。",
        ans,
        "以 A 为原点建系，平面 AB₁C 的法向量可取 (-1,1,0)，B(a,0,0) 到平面距离 $d=\\dfrac{a}{\\sqrt2}$，故 $d^2=\\dfrac{a^2}{2}=" + str(ans) + "$。",
        [a * a, ans + 2, a * a // 4],
    )


def _sm28_mc(rng: random.Random):
    return mc(
        "下列关于空间向量求距离的说法中，正确的有（　　）",
        [
            "点 $P$ 到平面的距离 $d=\\dfrac{|\\overrightarrow{AP}\\cdot\\vec n|}{|\\vec n|}$（A 在平面内）",
            "平面的法向量不唯一，但任意两个法向量互相平行",
            "异面直线的距离可通过求两直线公垂向量的投影得到",
            "两平面的法向量平行，则两平面一定重合",
        ],
        "ABC",
        "点面距公式 A 对；法向量差非零常数倍，故互相平行，B 对；C 为异面直线距离向量求法，对；法向量平行两平面可能平行，D 错。",
    )


# ---------------- SM-29 直线倾斜角斜率与对称变换 ----------------
def _sm29_m(rng: random.Random):
    dx = 2
    k = rng.choice([2, 3, 4])
    x1 = rng.randint(-2, 3)
    y1 = rng.randint(-2, 3)
    x2, y2 = x1 + dx, y1 + k * dx
    return mk(
        f"求经过点 $({x1},{y1})$ 和 $({x2},{y2})$ 的直线的斜率。",
        k,
        f"$k=\\dfrac{{{y2}-({y1})}}{{{x2}-({x1})}}={k}$。",
        [k + 1, dx, k * 2],
    )


def _sm29_h(rng: random.Random):
    a = rng.randint(2, 5)
    b = rng.randint(0, 4)
    ans = a + 1
    return mk(
        f"点 $P({a},{b})$ 关于直线 $y=x+1$ 的对称点为 $P'$，求 $P'$ 的纵坐标。",
        ans,
        f"关于 $y=x+1$ 对称：$P'(x,y)\\mapsto(y-1,x+1)$，故 $P'({b - 1},{a + 1})$，纵坐标为 ${ans}$。",
        [b - 1, a, ans + 1],
    )


def _sm29_mc(rng: random.Random):
    return mc(
        "下列关于直线方程的说法中，正确的有（　　）",
        [
            "直线的倾斜角取值范围是 $[0,\\pi)$",
            "倾斜角为锐角的直线，其斜率一定为正",
            "点关于直线对称时，对称轴垂直平分对称点连线",
            "两条平行直线的斜率一定相等",
        ],
        "ABC",
        "倾斜角范围 [0,π) 且斜率 tanθ 在锐角为正，A、B 对；轴对称性质 C 对；垂直于 x 轴的平行线斜率不存在，不能说斜率相等，D 错。",
    )


# ---------------- SM-30 圆的切线、弦长与两圆位置 ----------------
def _sm30_m(rng: random.Random):
    x0, y0 = rng.choice([(3, 4), (4, 3)])
    ans = f"-{x0}/{y0}"
    return mk(
        f"求圆 $x^2+y^2=25$ 在点 $({x0},{y0})$ 处的切线斜率。",
        ans,
        f"过圆上点 $({x0},{y0})$ 的切线方程为 ${x0}x+{y0}y=25$，斜率为 ${ans}$。",
        ["-1", f"-{y0}/{x0}", f"{x0}/{y0}"],
    )


def _sm30_h(rng: random.Random):
    d = rng.randint(1, 4)
    ans = {1: 1, 2: 2, 3: 3, 4: 4}[d]
    return mk(
        f"圆 $x^2+y^2=4$ 与圆 $(x-{d})^2+y^2=1$ 的公切线条数是多少？",
        ans,
        f"两圆半径分别为 2 和 1，圆心距为 ${d}$；${d}={1 if d == 1 else 2 if d == 2 else 3}$ 时分别对应内切（1条）、相交（2条）、外切（3条）、外离（4条），故公切线 ${ans}$ 条。",
        [1, 2, 4],
    )


def _sm30_mc(rng: random.Random):
    return mc(
        "下列关于圆的方程与位置关系的说法中，正确的有（　　）",
        [
            "过圆外一点可以作圆的两条切线",
            "圆内接四边形的对角互补",
            "两圆相切时公切线条数一定为 3 条",
            "圆 $x^2+y^2=r^2$ 上点 $(x_0,y_0)$ 处切线方程为 $x_0x+y_0y=r^2$",
        ],
        "ABD",
        "圆外一点有两条切线，A 对；圆内接四边形对角互补，B 对；内切时只有 1 条公切线，C 错；D 为圆的切线方程，正确。",
    )


# ---------------- SM-31 椭圆焦点三角形与点差法 ----------------
def _sm31_m(rng: random.Random):
    a, k = 5, rng.randint(2, 4)
    ans = 2 * a - k
    return mk(
        f"椭圆 $\\dfrac{{x^2}}{{25}}+\\dfrac{{y^2}}{{9}}=1$ 的两个焦点为 $F_1,F_2$，点 $P$ 在椭圆上，若 $|PF_1|={k}$，求 $|PF_2|$。",
        ans,
        f"由椭圆定义 $|PF_1|+|PF_2|=2a=10$，故 $|PF_2|=10-{k}={ans}$。",
        [ans + 1, k + 10, ans - 1],
    )


def _sm31_h(rng: random.Random):
    frac, y0str, slope = rng.choice([("\\dfrac{1}{4}", "1/4", "-1"), ("\\dfrac{1}{2}", "1/2", "-1/2")])
    return mk(
        f"椭圆 $\\dfrac{{x^2}}{{4}}+y^2=1$ 的一条弦 $AB$ 的中点为 $M\\left(1,{frac}\\right)$，求弦 $AB$ 所在直线的斜率。",
        slope,
        f"由点差法 $k_{{AB}}\\cdot k_{{OM}}=-\\dfrac{{b^2}}{{a^2}}=-\\dfrac{{1}}{{4}}$，而 $k_{{OM}}={y0str}$，故 $k_{{AB}}={slope}$。",
        ["1/2", "2", "-1/4"],
    )


def _sm31_mc(rng: random.Random):
    return mc(
        "下列关于椭圆的说法中，正确的有（　　）",
        [
            "椭圆的离心率越大，椭圆越扁",
            "椭圆上一点与两焦点构成的三角形周长为 $2a+2c$",
            "点差法可用于求椭圆中点弦的斜率",
            "椭圆上的点到焦点的最大距离为 $a$",
        ],
        "ABC",
        "e 越大越扁，A 对；焦点三角形周长 PF1+PF2+F1F2=2a+2c，B 对；点差法求中点弦斜率，C 对；最大距离为 a+c，D 错。",
    )


# ---------------- SM-32 双曲线定义与渐近线 ----------------
def _sm32_m(rng: random.Random):
    return mk(
        "求双曲线 $\\dfrac{x^2}{16}-\\dfrac{y^2}{9}=1$ 的离心率。",
        "5/4",
        "$a=4,b=3,c=\\sqrt{16+9}=5$，$e=\\dfrac{c}{a}=\\dfrac{5}{4}$。",
        ["3/4", "5/3", "4/5"],
    )


def _sm32_h(rng: random.Random):
    return mk(
        "双曲线 $\\dfrac{x^2}{16}-\\dfrac{y^2}{9}=1$ 的一个焦点到其一条渐近线的距离是多少？",
        3,
        "双曲线焦点到渐近线的距离等于虚半轴长 $b=3$。",
        [4, 5, 2],
    )


def _sm32_mc(rng: random.Random):
    return mc(
        "下列关于双曲线的说法中，正确的有（　　）",
        [
            "双曲线 $\\dfrac{x^2}{a^2}-\\dfrac{y^2}{b^2}=1$ 的渐近线为 $y=\\pm\\dfrac{b}{a}x$",
            "双曲线焦点到渐近线的距离等于 $b$",
            "双曲线中 $c^2=a^2+b^2$",
            "双曲线的离心率可以等于 1",
        ],
        "ABC",
        "渐近线方程 A 对；焦点到渐近线距离为 b，B 对；双曲线 c²=a²+b²，C 对；双曲线 e>1，D 错。",
    )


# ---------------- SM-33 抛物线定义与焦点弦 ----------------
def _sm33_m(rng: random.Random):
    p = rng.choice([4, 8])
    d = rng.choice([5, 7, 9])
    ans = d - p // 2
    return mk(
        f"抛物线 $y^2={2 * p}x$ 上一点 $P$ 到焦点的距离为 ${d}$，求点 $P$ 的横坐标。",
        ans,
        f"焦点 $(\\dfrac{{{p}}}{{2}},0)$，准线 $x=-\\dfrac{{{p}}}{{2}}$；由抛物线定义 $x_P+\\dfrac{{{p}}}{{2}}={d}$，解得 $x_P={ans}$。",
        [d, d + p // 2, ans + 2],
    )


def _sm33_h(rng: random.Random):
    return mk(
        "抛物线 $y^2=4x$ 的焦点弦与 $x$ 轴正方向夹角为 $60^\\circ$，求该焦点弦的长度。",
        "16/3",
        "抛物线 $y^2=2px$ 中 $p=2$，焦点弦长 $=\\dfrac{2p}{\\sin^2\\theta}=\\dfrac{4}{\\sin^2 60^\\circ}=\\dfrac{16}{3}$。",
        ["4", "8/3", "16/5"],
    )


def _sm33_mc(rng: random.Random):
    return mc(
        "下列关于抛物线的说法中，正确的有（　　）",
        [
            "抛物线 $y^2=2px$ 的准线方程为 $x=-\\dfrac{p}{2}$",
            "抛物线上的点到焦点的距离等于它到准线的距离",
            "过抛物线的焦点弦中，通径最短，长度为 $2p$",
            "抛物线是轴对称图形，有两条对称轴",
        ],
        "ABC",
        "准线方程 A 对；抛物线定义 B 对；通径为最短焦点弦且长 2p，C 对；抛物线只有一条对称轴，D 错。",
    )


# ---------------- SM-34 等差数列下标和与前 n 项和最值 ----------------
def _sm34_m(rng: random.Random):
    s = rng.choice([8, 10, 12, 14])
    return mk(
        f"等差数列 $\\{{a_n\\}}$ 中，$a_2+a_8={s}$，求 $a_5$ 的值。",
        s // 2,
        f"由下标和性质 $a_2+a_8=2a_5$，故 $a_5=\\dfrac{{{s}}}{{2}}={s // 2}$。",
        [s, s // 2 + 1, s // 4],
    )


def _sm34_h(rng: random.Random):
    a1 = rng.choice([8, 9, 10, 11, 12])
    d = rng.choice([-2, -3])
    best = 0
    cur = 0
    for n in range(1, 20):
        term = a1 + (n - 1) * d
        if term <= 0:
            break
        cur += term
        best = max(best, cur)
    return mk(
        f"已知等差数列 $\\{{a_n\\}}$ 的首项 $a_1={a1}$，公差 $d={d}$，求前 $n$ 项和 $S_n$ 的最大值。",
        best,
        f"通项 $a_n={a1}{d:+d}(n-1)$，当 $a_n\\ge 0$ 时累加最大，得 $S_n$ 最大值为 ${best}$。",
        [best + 2, best - 2, a1],
    )


def _sm34_mc(rng: random.Random):
    return mc(
        "下列关于等差数列性质的说法中，正确的有（　　）",
        [
            "若 $m+n=p+q$，则 $a_m+a_n=a_p+a_q$",
            "等差数列前 $n$ 项和的最值可能在 $a_n$ 变号处取得",
            "等比数列中若 $m+n=p+q$，则 $a_ma_n=a_pa_q$（各项非零）",
            "等差数列的公差必须大于 0",
        ],
        "ABC",
        "下标和性质 A 对；Sn 随项变号处取最值，B 对；等比数列下标积性质（非零）C 对；公差可为正、负或 0，D 错。",
    )


# ---------------- SM-35 放缩法与数学归纳法 ----------------
def _sm35_m(rng: random.Random):
    k = rng.randint(3, 6)
    ans = 2 * k + 1
    return mk(
        f"用数学归纳法证明 $1+3+5+\\cdots+(2n-1)=n^2$，从 $n=k$ 到 $n=k+1$ 时，左边需要增加的项为 $2k+1$。当 $k={k}$ 时，需要增加的项是多少？",
        ans,
        f"第 $k+1$ 个奇数为 $2(k+1)-1=2k+1$，代入 $k={k}$ 得 ${ans}$。",
        [ans + 2, 2 * k, k * k],
    )


def _sm35_h(rng: random.Random):
    n = rng.choice([5, 8, 10])
    f = Fraction(2 * n - 1, n)
    ans = f"{f.numerator}/{f.denominator}"
    return mk(
        f"用放缩 $\\dfrac{{1}}{{k^2}}<\\dfrac{{1}}{{k(k-1)}}$ 证明 $1+\\dfrac{{1}}{{2^2}}+\\cdots+\\dfrac{{1}}{{{n}^2}}<2-\\dfrac{{1}}{{{n}}}$，当 $n={n}$ 时，右边上界为多少？",
        ans,
        f"右边 $=2-\\dfrac{{1}}{{{n}}}={ans}$。",
        ["1", "2", f"{n - 1}/{n}"],
    )


def _sm35_mc(rng: random.Random):
    return mc(
        "下列关于数列不等式证明方法的说法中，正确的有（　　）",
        [
            "数学归纳法证明需验证初始值并完成由 $n=k$ 到 $n=k+1$ 的递推",
            "$\\dfrac{1}{k^2}<\\dfrac{1}{k(k-1)}=\\dfrac{1}{k-1}-\\dfrac{1}{k}$（$k\\ge 2$）",
            "$\\dfrac{1}{k(k+1)}=\\dfrac{1}{k}-\\dfrac{1}{k+1}$",
            "用放缩法证明不等式时，可随意放大或缩小",
        ],
        "ABC",
        "数学归纳法两步骤 A 对；两个裂项放缩公式 B、C 正确；放缩必须保持不等号方向且适度，D 错。",
    )


# ---------------- SM-36 指对同构、切线放缩与隐零点 ----------------
def _sm36_m(rng: random.Random):
    return mk(
        "求函数 $f(x)=\\ln x-x$（$x>0$）的最大值。",
        -1,
        f"$f'(x)=\\dfrac{{1}}{{x}}-1=0$ 得 $x=1$，在 $(0,1)$ 增、$(1,+\\infty)$ 减，最大值 $f(1)=-1$。",
        [0, 1, -2],
    )


def _sm36_h(rng: random.Random):
    return mk(
        "若对任意 $x>0$，不等式 $\\ln x\\le ax-1$ 恒成立，求正实数 $a$ 的最小值。",
        1,
        "分离参数 $a\\ge\\dfrac{1+\\ln x}{x}$，设 $g(x)=\\dfrac{1+\\ln x}{x}$，$g'(x)=-\\dfrac{\\ln x}{x^2}$，最大值 $g(1)=1$，故 $a$ 最小值为 1。",
        ["1/2", "2", "e"],
    )


def _sm36_mc(rng: random.Random):
    return mc(
        "下列关于导数与不等式放缩的说法中，正确的有（　　）",
        [
            "$\\ln x\\le x-1$ 对 $x>0$ 恒成立，且仅当 $x=1$ 时取等号",
            "$e^x\\ge x+1$ 对任意实数 $x$ 恒成立，且仅当 $x=0$ 时取等号",
            "若 $f'(x_0)=0$，则 $x_0$ 一定是 $f(x)$ 的极值点",
            "同构变形应保持等式或不等式两边结构对应一致",
        ],
        "ABD",
        "两个常用切线放缩 A、B 正确；f'(x0)=0 还需左右变号才为极值点，C 错；同构需结构一致，D 对。",
    )


# ---------------- SM-37 分组分配、二项式定理 ----------------
def _sm37_m(rng: random.Random):
    n = rng.choice([5, 6, 7])
    k = rng.choice([2, 3])
    if k > n:
        k = 2
    ans = math.comb(n, k)
    return mk(
        f"$(1+x)^{{{n}}}$ 的展开式中，$x^{{{k}}}$ 的系数是多少？",
        ans,
        f"通项 $T_{{k+1}}=C_{{{n}}}^k x^k$，故 $x^{{{k}}}$ 的系数为 $C_{{{n}}}^{{{k}}}={ans}$。",
        [ans + 2, ans * 2, n + k],
    )


def _sm37_h(rng: random.Random):
    return mk(
        "将 4 名同学分成两组，每组 2 人，分别派往甲、乙两地，共有多少种不同的安排方法？",
        6,
        f"先从 4 人中选 2 人去甲地有 $C_4^2=6$ 种，其余 2 人去乙地，故共有 6 种。",
        [3, 12, 24],
    )


def _sm37_mc(rng: random.Random):
    return mc(
        "下列关于二项式定理与排列组合的说法中，正确的有（　　）",
        [
            "二项展开式通项为 $T_{k+1}=C_n^k a^{n-k}b^k$",
            "$(a+b)^n$ 的展开式共有 $n+1$ 项",
            "展开式各项二项式系数之和为 $2^n$",
            "含 $n$ 个元素的集合有 $2^n$ 个真子集",
        ],
        "ABC",
        "通项公式 A 对；展开式项数 n+1，B 对；二项式系数和 2^n，C 对；真子集个数为 2^n-1，D 错。",
    )


# ---------------- SM-38 条件概率与全概率/贝叶斯 ----------------
def _sm38_m(rng: random.Random):
    p, q = rng.choice([(0.4, 0.5), (0.5, 0.6), (0.8, 0.5), (0.6, 0.5)])
    ans = round(p * q, 2)
    return mk(
        f"已知 $P(A)={p}$，$P(B|A)={q}$，求 $P(AB)$。",
        ans,
        f"由乘法公式 $P(AB)=P(A)P(B|A)={p}\\times {q}={ans}$。",
        [round(p + q, 2), round(q, 2), round(1 - ans, 2)],
    )


def _sm38_h(rng: random.Random):
    ra, wa, rb, wb = rng.choice([(3, 2, 2, 3), (4, 1, 2, 3), (3, 2, 1, 4)])
    num = Fraction(ra, 2 * (ra + wa))
    den = num + Fraction(rb, 2 * (rb + wb))
    p = num / den
    ans = f"{p.numerator}/{p.denominator}"
    return mk(
        f"甲袋有 {ra} 红 {wa} 白，乙袋有 {rb} 红 {wb} 白，任选一袋后从中摸一球，若摸到红球，求它来自甲袋的概率。",
        ans,
        f"由贝叶斯公式 $P(甲|红)=\\dfrac{{\\dfrac12\\cdot\\dfrac{{{ra}}}{{{ra + wa}}}}}{{\\dfrac12\\cdot\\dfrac{{{ra}}}{{{ra + wa}}}+\\dfrac12\\cdot\\dfrac{{{rb}}}{{{rb + wb}}}}}={ans}$。",
        ["1/2", "2/5", "3/4"],
    )


def _sm38_mc(rng: random.Random):
    return mc(
        "下列关于条件概率与全概率公式的说法中，正确的有（　　）",
        [
            "$P(B|A)=\\dfrac{P(AB)}{P(A)}$（$P(A)>0$）",
            "全概率公式 $P(B)=\\sum P(A_i)P(B|A_i)$（$A_i$ 为样本空间划分）",
            "贝叶斯公式可用于由结果反推原因的概率",
            "$P(B|A)$ 一定等于 $P(A|B)$",
        ],
        "ABC",
        "条件概率定义 A 对；全概率公式 B 对；贝叶斯逆概率 C 对；P(B|A) 与 P(A|B) 一般不相等，D 错。",
    )


# ---------------- SM-39 期望方差与二项分布、正态分布 ----------------
def _sm39_m(rng: random.Random):
    n, p = rng.choice([(10, 0.3), (20, 0.4), (5, 0.2), (25, 0.4)])
    ans = round(n * p, 2)
    return mk(
        f"随机变量 $X\\sim B({n},{p})$，求 $E(X)$。",
        ans,
        f"二项分布期望 $E(X)=np={n}\\times {p}={ans}$。",
        [round(n * p * (1 - p), 2), ans + 1, n],
    )


def _sm39_h(rng: random.Random):
    e, d, a = rng.randint(1, 3), rng.randint(2, 4), rng.choice([2, 3])
    ans = a * a * d
    return mk(
        f"已知随机变量 $X$ 满足 $E(X)={e}$，$D(X)={d}$，求 $D({a}X+1)$。",
        ans,
        f"$D(aX+b)=a^2D(X)$，故 $D({a}X+1)={a}^2\\times {d}={ans}$。",
        [a * d, ans + 2, d],
    )


def _sm39_mc(rng: random.Random):
    return mc(
        "下列关于随机变量数字特征的说法中，正确的有（　　）",
        [
            "$E(aX+b)=aE(X)+b$",
            "$D(aX+b)=a^2D(X)$",
            "二项分布 $B(n,p)$ 的期望为 $np$",
            "正态分布的方差为 $\\sigma$",
        ],
        "ABC",
        "期望线性性质 A 对；方差线性性质 B 对；二项分布期望 np，C 对；正态分布标准差为 σ、方差为 σ²，D 错。",
    )


# ---------------- SM-40 新定义压轴三问 ----------------
def _sm40_m(rng: random.Random):
    a, b = rng.randint(2, 4), rng.randint(2, 4)
    ans = a + b - a * b
    return mk(
        f"定义新运算：$a\\odot b=a+b-ab$。计算 $ {a}\\odot {b}$ 的值。",
        ans,
        f"$ {a}\\odot {b}={a}+{b}-{a}\\times {b}={ans}$。",
        [a * b - a - b, a + b, ans + 2],
    )


def _sm40_h(rng: random.Random):
    stem = "定义：若数列 $\\{a_n\\}$ 满足 $a_{n+1}=2a_n+1$，则称 $\\{a_n\\}$ 为“倍加数列”。已知 $a_1=1$。"
    subs = [
        sq("求 $a_3$ 的值；", "7", 4, "number", rubric=[("$a_2=3$", 2), ("$a_3=7$", 2)]),
        sq(
            "证明数列 $\\{a_n+1\\}$ 是等比数列；",
            "$a_{n+1}+1=2(a_n+1)$，且 $a_1+1=2$，故是首项为 2、公比为 2 的等比数列",
            5,
            "text",
            rubric=[("递推式两边同加 1", 2), ("说明首项与公比", 2), ("得出等比结论", 1)],
        ),
        sq(
            "求数列 $\\{a_n\\}$ 的前 $n$ 项和 $S_n$。",
            "$S_n=2^{n+1}-n-2$",
            6,
            "text",
            rubric=[("由(2)得 $a_n=2^n-1$", 3), ("分组求和得 $S_n=2^{n+1}-n-2$", 3)],
        ),
    ]
    sol = "$a_2=3,a_3=7$；$a_{n+1}+1=2(a_n+1)$，故 $a_n+1=2^n$，$a_n=2^n-1$，$S_n=(2^{n+1}-2)-n=2^{n+1}-n-2$。"
    return mp(stem, subs, sol, tags=["逻辑推理", "数学抽象"])


def _sm40_mc(rng: random.Random):
    return mc(
        "下列关于集合运算与新定义的理解中，正确的有（　　）",
        [
            "$A\\cap(B\\cup C)=(A\\cap B)\\cup(A\\cap C)$",
            "理解新定义运算时，应先明确运算的对象、范围与结果",
            "递推 $a_{n+1}=2a_n+1$ 可变形为 $a_{n+1}+1=2(a_n+1)$",
            "任意新定义运算都一定满足结合律",
        ],
        "ABC",
        "交对并满足分配律，A 对；新定义需先明确对象与法则，B 对；C 为配方变形，正确；新定义运算不一定满足结合律，D 错。",
    )


# ---------------- 注册表 ----------------
TEMPLATES = []
TEMPLATES += pair("SM-01", _sm01_m, _sm01_h, 1)
TEMPLATES += pair("SM-02", _sm02_m, _sm02_h, 1)
TEMPLATES += pair("SM-03", _sm03_m, _sm03_h, 1)
TEMPLATES += pair("SM-04", _sm04_m, _sm04_h, 1)
TEMPLATES += pair("SM-05", _sm05_m, _sm05_h, 1)
TEMPLATES += pair("SM-06", _sm06_m, _sm06_h, 1, h_style="essay_multi_part")
TEMPLATES += pair("SM-07", _sm07_m, _sm07_h, 2)
TEMPLATES += pair("SM-08", _sm08_m, _sm08_h, 2, h_style="essay_multi_part")
TEMPLATES += pair("SM-09", _sm09_m, _sm09_h, 2)
TEMPLATES += pair("SM-10", _sm10_m, _sm10_h, 2)
TEMPLATES += pair("SM-11", _sm11_m, _sm11_h, 2)
TEMPLATES += pair("SM-12", _sm12_m, _sm12_h, 3)
TEMPLATES += pair("SM-13", _sm13_m, _sm13_h, 3)
TEMPLATES += pair("SM-14", _sm14_m, _sm14_h, 3)
TEMPLATES += pair("SM-15", _sm15_m, _sm15_h, 3)
TEMPLATES += pair("SM-16", _sm16_m, _sm16_h, 3, h_style="essay_multi_part")
TEMPLATES += pair("SM-17", _sm17_m, _sm17_h, 3)
TEMPLATES += pair("SM-18", _sm18_m, _sm18_h, 3)
TEMPLATES += pair("SM-19", _sm19_m, _sm19_h, 1)
TEMPLATES += pair("SM-20", _sm20_m, _sm20_h, 1)
TEMPLATES += pair("SM-21", _sm21_m, _sm21_h, 1)
TEMPLATES += pair("SM-22", _sm22_m, _sm22_h, 2)
TEMPLATES += pair("SM-23", _sm23_m, _sm23_h, 2)
TEMPLATES += pair("SM-24", _sm24_m, _sm24_h, 2)
TEMPLATES += pair("SM-25", _sm25_m, _sm25_h, 1)
TEMPLATES += pair("SM-26", _sm26_m, _sm26_h, 3)
TEMPLATES += pair("SM-27", _sm27_m, _sm27_h, 3)
TEMPLATES += pair("SM-28", _sm28_m, _sm28_h, 3)
TEMPLATES += pair("SM-29", _sm29_m, _sm29_h, 3)
TEMPLATES += pair("SM-30", _sm30_m, _sm30_h, 3)
TEMPLATES += pair("SM-31", _sm31_m, _sm31_h, 3)
TEMPLATES += pair("SM-32", _sm32_m, _sm32_h, 3)
TEMPLATES += pair("SM-33", _sm33_m, _sm33_h, 3)
TEMPLATES += pair("SM-34", _sm34_m, _sm34_h, 2)
TEMPLATES += pair("SM-35", _sm35_m, _sm35_h, 2)
TEMPLATES += pair("SM-36", _sm36_m, _sm36_h, 1)
TEMPLATES += pair("SM-37", _sm37_m, _sm37_h, 2)
TEMPLATES += pair("SM-38", _sm38_m, _sm38_h, 2)
TEMPLATES += pair("SM-39", _sm39_m, _sm39_h, 2)
TEMPLATES += pair("SM-40", _sm40_m, _sm40_h, 1, h_style="essay_multi_part")

# 40 套真多选（每个高中数知识节点一套，2–3 个正确项）
_MC_FUNCS = {
    "SM-01": _sm01_mc, "SM-02": _sm02_mc, "SM-03": _sm03_mc, "SM-04": _sm04_mc,
    "SM-05": _sm05_mc, "SM-06": _sm06_mc, "SM-07": _sm07_mc, "SM-08": _sm08_mc,
    "SM-09": _sm09_mc, "SM-10": _sm10_mc, "SM-11": _sm11_mc, "SM-12": _sm12_mc,
    "SM-13": _sm13_mc, "SM-14": _sm14_mc, "SM-15": _sm15_mc, "SM-16": _sm16_mc,
    "SM-17": _sm17_mc, "SM-18": _sm18_mc, "SM-19": _sm19_mc, "SM-20": _sm20_mc,
    "SM-21": _sm21_mc, "SM-22": _sm22_mc, "SM-23": _sm23_mc, "SM-24": _sm24_mc,
    "SM-25": _sm25_mc, "SM-26": _sm26_mc, "SM-27": _sm27_mc, "SM-28": _sm28_mc,
    "SM-29": _sm29_mc, "SM-30": _sm30_mc, "SM-31": _sm31_mc, "SM-32": _sm32_mc,
    "SM-33": _sm33_mc, "SM-34": _sm34_mc, "SM-35": _sm35_mc, "SM-36": _sm36_mc,
    "SM-37": _sm37_mc, "SM-37b": None, "SM-38": _sm38_mc, "SM-39": _sm39_mc, "SM-40": _sm40_mc,
}
for _code, _fn in _MC_FUNCS.items():
    if _code == "SM-37b" or _fn is None:
        continue
    TEMPLATES.append((_code, "medium", 1, 52, "multi_choice", "", _fn))