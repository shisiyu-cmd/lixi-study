from __future__ import annotations

import random
from typing import Any

from ..common import mk, mp, sq
from .base import _innov

# ==============================================================================
# 1. 高中数学创新题 (12 套: 新定义压轴 / 结构不良开放题 / 科技建模 / 跨学科)
# ==============================================================================


def _inn_sm_divisible_seq(rng: random.Random) -> dict[str, Any]:
    """对标 2024 新课标I卷第19题: 可分数列新定义三阶探究"""
    m = rng.choice([2, 3])
    total = 4 * m + 2
    item = mp(
        f"【新定义·可分数列】对于含 ${total}$ 项的数列 $1, 2, \\dots, {total}$，若从中去掉两项 $i, j$（$1 \\le i < j \\le {total}$）后，余下的 ${total - 2}$ 项能分成 ${m}$ 个互不相交的四项等差数列，则称 $(i, j)$ 为“可分数对”。",
        [
            sq(
                "当 $m=1$（数列为 $1,2,3,4,5,6$）时，写出所有满足条件的“可分数对” $(i,j)$ 的个数。",
                "3",
                4,
                "number",
                rubric=[("列举剩余 4 项成等差的情况：(1,2),(5,6),(1,6)", 2), ("得出共 3 对", 2)],
            ),
            sq(
                f"当 $m={m}$ 时，若去掉前两项 $(1,2)$，试给出一种将余下 ${total - 2}$ 项分成 ${m}$ 组公差为 $1$ 的四项等差数列的分组方案，并说明公差为 ${m}$ 时是否存在可行分组。",
                f"按连续 4 项分组即可；公差为 {m} 时按模 {m} 同余类各取 4 项亦成立",
                6,
                "manual",
                rubric=[("给出连续四项分组方案", 3), ("按同余类构造公差为 m 的分组", 3)],
            ),
            sq(
                "证明：若 $(i, j)$ 为“可分数对”，则 $i + j$ 必与 $3$ 同余于模 $4$（即 $4 \\mid (i+j-3)$ 或满足等价模 4 必要条件），并求 $m=2$ 时可分数对至少有多少组。",
                "利用每组四项等差数列之和 mod 4 恒为 2 的不变量证明",
                7,
                "manual",
                rubric=[("建立每组四项等差数列和的模 4 不变量", 4), ("推导 (i,j) 约束并完成下界估计", 3)],
            ),
        ],
        "第(1)问：1..6 中去掉 (1,2) 得 3,4,5,6，去掉 (5,6) 得 1,2,3,4，去掉 (1,6) 得 2,3,4,5，共 3 对。第(2)问构造连续分组与同余分组。第(3)问用求和不变量证明。",
        tags=["新定义探究", "数学抽象", "逻辑推理"],
    )
    return _innov(
        item,
        code="SM-11",
        stage="senior",
        subject="math",
        innovation_type="new_definition",
        context_carrier="2024-2026 新高考第19题·可分数列",
        scaffolding_hints=[
            "提示1（读懂定义）：把 m=1 代入，数列只有 1,2,3,4,5,6，去掉 2 个数剩 4 个数，只需判断哪 4 个数能排成等差数列。",
            "提示2（寻找构造）：去掉 (1,2) 后剩下 3,4,...,4m+2，每连续 4 项自然成公差为 1 的等差数列；换公差 m 时联想按除以 m 的余数分组。",
            "提示3（提取不变量）：任一四项等差数列 a, a+d, a+2d, a+3d 的和为 4a+6d ≡ 2d (mod 4)，对比总和即可找 (i,j) 的同余限制。",
        ],
    )


def _inn_sm_manhattan_dist(rng: random.Random) -> dict[str, Any]:
    """新定义·曼哈顿距离与城市网格机器人路径"""
    r = rng.choice([2, 3, 4])
    area = 2 * r * r
    item = mp(
        "【新定义·曼哈顿距离】在智能仓储机器人网格坐标系中，定义平面两点 $P(x_1,y_1), Q(x_2,y_2)$ 之间的“折线距离”为 $d_1(P,Q)=|x_1-x_2|+|y_1-y_2|$。",
        [
            sq(
                f"已知原点 $O(0,0)$，求点集 $\\Omega=\\{{P(x,y) \\mid d_1(O,P) \\le {r}\\}}$ 所围成图形的面积。",
                str(area),
                4,
                "number",
                rubric=[("识别图形为对角线长 2r 的正方形", 2), (f"求得面积 S=2r²={area}", 2)],
            ),
            sq(
                f"已知两充电桩 $A(-{r},0), B({r},0)$，求满足 $d_1(P,A)+d_1(P,B)=2{r}$ 的动点 $P(x,y)$ 的轨迹方程描述。",
                f"线段 AB：y=0 且 -{r}<=x<={r}",
                6,
                "manual",
                rubric=[("分区域去绝对值分析 |x+r|+|x-r|>=2r", 3), ("得出 y=0 且 x∈[-r,r]", 3)],
            ),
            sq(
                "若同时规定欧氏距离 $d_2(P,Q)=\\sqrt{(x_1-x_2)^2+(y_1-y_2)^2}$，证明对任意平面两点 $P,Q$ 均有 $d_2(P,Q) \\le d_1(P,Q) \\le \\sqrt{2}\\,d_2(P,Q)$，并说明等号成立的几何意义。",
                "平方作差结合基本不等式/柯西不等式证明；左等号对应平行坐标轴，右等号对应 45° 斜线",
                7,
                "manual",
                rubric=[("证明左不等式及等号条件", 3), ("用基本不等式/柯西不等式证明右不等式及等号条件", 4)],
            ),
        ],
        f"折线距离球面 |x|+|y|<=r 是顶点在 (±r,0),(0,±r) 的正方形，面积为 2r²={area}；三角不等式与柯西不等式给出双边放缩界。",
        tags=["数学建模", "直观想象"],
    )
    return _innov(
        item,
        code="SM-14",
        stage="senior",
        subject="math",
        innovation_type="new_definition",
        context_carrier="智能仓储机器人·曼哈顿距离",
        scaffolding_hints=[
            "提示1（画草图）：在第一象限 |x|+|y|<=r 就是 x+y<=r，利用对称性补全四个象限，看看它是什么四边形。",
            "提示2（绝对值几何意义）：|x+r|+|x-r| 的最小值就是 2r，再加上 2|y| 怎么可能恰好等于 2r？",
            "提示3（不等式放缩）：令 u=|x1-x2|, v=|y1-y2|，比较 u²+v² 与 (u+v)²，再用 (u+v)² <= 2(u²+v²)。",
        ],
    )


def _inn_sm_open_increasing_fn(rng: random.Random) -> dict[str, Any]:
    """开放性试题（SymPy 约束满足自动判分）：构造满足导数与定点条件的函数"""
    c = rng.choice([1, 2, 3])
    item = mk(
        f"【开放性试题】请写出一个定义在 $\\mathbb{{R}}$ 上的初等函数 $f(x)$ 的解析式（仅写关于 $x$ 的表达式，如 $2x+{c}$），使其同时满足：① 对任意 $x\\in\\mathbb{{R}}$，$f(x)$ 严格单调递增；② 图象经过点 $(0, {c})$。",
        f"x + {c}",
        f"答案不唯一，只要满足 $f(0)={c}$ 且 $f'(x)>0$（如 $x+{c}$、$2x+{c}$、$x^3+x+{c}$、$e^x+{c - 1}$ 等）均可得分。",
        rubric=[("满足定点条件 f(0)=c", 2), ("满足全实数域严格单调递增 f'(x)>=0 且不恒为 0", 3)],
    )
    return _innov(
        item,
        code="SM-05",
        stage="senior",
        subject="math",
        innovation_type="open_ended",
        context_carrier="新高考结构开放·函数构造题",
        scaffolding_hints=[
            "提示1（先选最简族）：最简单、全实数域严格递增的函数是一次函数 kx+b（k>0）或指数函数 e^x + b。",
            "提示2（代入定点）：把 x=0 代入令 f(0)=c，即可确定常数项。",
            "提示3（自检边界）：注意二次函数 x²+c 不是全实数域递增，x³+x+c 才满足全实数域严格递增。",
        ],
        open_constraints={
            "var": "x",
            "point_values": [[0, c]],
            "strictly_increasing_on": "real",
        },
        competency_tags=["数学抽象", "逻辑推理"],
    )


def _inn_sm_open_even_fn(rng: random.Random) -> dict[str, Any]:
    """开放性试题（SymPy 约束满足自动判分）：构造满足偶函数与两点约束的函数"""
    b = rng.choice([1, 2])
    a = rng.choice([1, 2, 3])
    y1 = a + b
    item = mk(
        f"【开放性试题】请写出一个定义在 $\\mathbb{{R}}$ 上的偶函数 $f(x)$ 的解析式（如 ${a}x^2+{b}$），使其满足：① $f(-x)=f(x)$；② $f(0)={b}$；③ $f(1)={y1}$。",
        f"{a}*x^2 + {b}",
        f"答案不唯一，例如 $f(x)={a}x^2+{b}$、$f(x)={a}x^4+{b}$ 或 $f(x)={a}|x|+{b}$ 均满足偶函数与两定点条件。",
        rubric=[("验证偶函数 f(-x)=f(x)", 2), ("验证 f(0) 与 f(1) 均成立", 3)],
    )
    return _innov(
        item,
        code="SM-03",
        stage="senior",
        subject="math",
        innovation_type="open_ended",
        context_carrier="新高考结论开放·对称函数构造",
        scaffolding_hints=[
            "提示1（偶函数积木）：x²、x⁴、|x|、cos(x) 都是偶函数，常数也是偶函数。",
            "提示2（设待定系数）：设 f(x)=k·x² + m，代入 x=0 和 x=1 即可算出 k 和 m。",
            "提示3（核验）：确认表达式不含奇次项（如 x、x³）。",
        ],
        open_constraints={
            "var": "x",
            "parity": "even",
            "real_domain": True,
            "point_values": [[0, b], [1, y1]],
        },
        competency_tags=["数学抽象"],
    )


def _inn_sm_open_triangle_choice(rng: random.Random) -> dict[str, Any]:
    """结构不良试题：三选一条件补全解三角形"""
    a = rng.choice([4, 6])
    b = a // 2
    item = mp(
        f"【结构不良试题】在 $\\triangle ABC$ 中，内角 $A,B,C$ 所对的边分别为 $a,b,c$，已知 $a={a}$，$b={b}\\sqrt{{3}}$，请从下列三个条件中任选一个补充在横线上并作答（若选多个，按第一选择计分）：\n① $C=30^\\circ$；② $\\triangle ABC$ 面积 $S={b * b}\\sqrt{{3}}$ 且 $C$ 为锐角；③ $c={b}$。",
        [
            sq(
                "写出你所选条件序号，并求边 $c$ 或角 $C$ 的大小。",
                f"选①得 c={b}；选②得 C=60° 或 c=2√3；选③得 C=30°",
                6,
                "manual",
                rubric=[("正确代入所选条件列余弦定理/面积公式", 3), ("准确求解剩余边或角", 3)],
            ),
            sq(
                "在所选条件下，判断 $\\triangle ABC$ 是否为直角三角形，并求其外接圆半径 $R$。",
                f"若选①或③：b²+c²=a² 为直角三角形，R={b}",
                7,
                "manual",
                rubric=[("利用勾股定理或正弦定理验证角大小", 3), ("由 2R=a/sinA 求得外接圆半径 R", 4)],
            ),
        ],
        f"选①时由余弦定理 c²=a²+b²-2ab cos30°={b**2} 得 c={b}，且 b²+c²=a² 为直角三角形，外接圆半径 R=a/2={b}；选②或③同理可解。",
        tags=["逻辑推理", "数学运算"],
    )
    return _innov(
        item,
        code="SM-08",
        stage="senior",
        subject="math",
        innovation_type="open_ended",
        context_carrier="新高考结构不良·三选一解三角形",
        scaffolding_hints=[
            "提示1（选最优条件）：条件①和③都能直接套余弦定理，计算最简洁；选②需先用 S=1/2 ab sinC 求出 sinC。",
            "提示2（发现特殊关系）：算出 c 后，立刻检查 a²、b²、c² 是否满足勾股定理。",
            "提示3（外接圆半径）：直角三角形外接圆半径就是斜边一半；一般三角形用正弦定理 2R=a/sinA。",
        ],
    )


def _inn_sm_convex_jensen(rng: random.Random) -> dict[str, Any]:
    """新定义·下凸函数与琴生不等式背景压轴题"""
    a = rng.choice([2, 3])
    item = mp(
        "【新定义·下凸函数】若函数 $f(x)$ 在区间 $I$ 上二阶可导且满足 $f''(x) \\ge 0$，则称 $f(x)$ 为 $I$ 上的“下凸函数”。已知下凸函数满足割线在切线上方：$f\\left(\\dfrac{x_1+x_2}{2}\\right) \\le \\dfrac{f(x_1)+f(x_2)}{2}$。",
        [
            sq(
                f"判断函数 $g(x)=e^x+{a}x^2$ 在 $\\mathbb{{R}}$ 上是否为下凸函数，并求 $g''(0)$ 的值。",
                str(1 + 2 * a),
                4,
                "number",
                rubric=[("求二阶导 g''(x)=e^x+2a>0 判定为下凸函数", 2), (f"算出 g''(0)={1 + 2 * a}", 2)],
            ),
            sq(
                "利用下凸函数性质，证明对任意正数 $x, y$ 均有 $e^{\\frac{x+y}{2}} \\le \\dfrac{e^x+e^y}{2}$，并写出等号成立条件。",
                "由 f(x)=e^x 二阶导恒正直接应用下凸不等式，当且仅当 x=y 取等",
                6,
                "manual",
                rubric=[("验证 f''(x)=e^x>0", 2), ("套用不等式并给出 x=y 取等条件", 4)],
            ),
            sq(
                "已知 $x_1, x_2 > 0$ 且 $x_1 + x_2 = 2$，求 $M = \\ln(x_1) + \\ln(x_2)$ 的最大值（提示：考察 $-\\ln x$ 的凹凸性）。",
                "0",
                7,
                "number",
                rubric=[("构造 h(x)=-ln x 验证 h''(x)=1/x²>0 为下凸函数", 3), ("得出 -(ln x1+ln x2)/2 >= -ln 1=0 故最大值为 0", 4)],
            ),
        ],
        f"g''(x)=e^x+{2 * a}>0 为下凸函数，g''(0)={1 + 2 * a}；h(x)=-ln x 为下凸函数，故 ln x1+ln x2 <= 2 ln((x1+x2)/2) = 0。",
        tags=["新定义探究", "逻辑推理"],
    )
    return _innov(
        item,
        code="SM-06",
        stage="senior",
        subject="math",
        innovation_type="new_definition",
        context_carrier="高等数学背景·凹凸函数新定义",
        scaffolding_hints=[
            "提示1（直接求二阶导）：先算一阶导 g'(x)，再求一次导得 g''(x)，看它是否恒大于等于 0。",
            "提示2（套定义）：把 f(x)=e^x 代入题干给出的下凸不等式即可，不必重新从零证明。",
            "提示3（反号转化）：ln x 二阶导是 -1/x² < 0，所以 -ln x 才是下凸函数，应用定义时别忘乘 -1 变号。",
        ],
    )


def _inn_sm_markov_ai_robot(rng: random.Random) -> dict[str, Any]:
    """科技情境建模·具身智能机器人巡检马尔可夫转移概率"""
    p_pct = rng.choice([60, 80])
    p = p_pct / 100.0
    q = round(1.0 - p, 2)
    p2 = round(p * p + q * q, 4)
    item = mp(
        f"【科技情境·具身智能巡检】某实验室具身智能机器人在 A、B 两个工位间巡检。初始第 0 次位于 A 工位；每次巡检结束后，有 ${p_pct}\\%$ 的概率留在原工位，有 ${int(round(q * 100))}\\%$ 的概率切换到另一工位。记第 $n$ 次巡检后位于 A 工位的概率为 $P_n$。",
        [
            sq("求第 1 次和第 2 次巡检后机器人在 A 工位的概率 $P_2$（用小数表示）。", f"{p2:g}", 5, "number", rubric=[("由全概率公式 P2=P1·p+(1-P1)·q", 3), (f"算出 P2={p2:g}", 2)]),
            sq("建立 $P_{n+1}$ 与 $P_n$ 的递推关系式，并证明 $\\{P_n - \\dfrac{1}{2}\\}$ 是等比数列。", f"P_{{n+1}}={round(p - q, 2):g}P_n+{q:g}，公比为 {round(p - q, 2):g}", 6, "manual", rubric=[("写出全概率递推式", 3), ("配凑常数 1/2 证得等比数列", 3)]),
            sq("求 $P_n$ 的通项公式，并说明当巡检次数 $n\\to\\infty$ 时，机器人在 A 工位稳态概率的物理/统计意义。", "P_n = 1/2 + (1/2)(p-q)^n，趋近 1/2（对称平稳分布）", 6, "manual", rubric=[("写出通项公式", 3), ("指出 n->∞ 时收敛到 1/2", 3)]),
        ],
        f"P1={p:g}，P2={p:g}²+{q:g}²={p2:g}；递推 P_{{n+1}}=(2p-1)P_n+(1-p)，故 P_{{n+1}}-1/2=(2p-1)(P_n-1/2)。",
        tags=["数学建模", "数据分析"],
    )
    return _innov(
        item,
        code="SM-17",
        stage="senior",
        subject="math",
        innovation_type="tech_context",
        context_carrier="具身智能机器人·马尔可夫链概率递推",
        scaffolding_hints=[
            "提示1（全概率拆解）：第 2 次在 A 只有两种可能：第 1 次在 A 且留下，或第 1 次在 B 且切换回 A。",
            "提示2（构造等比）：把递推式写成 P_{n+1} = k P_n + b 后，设 P_{n+1} - c = k(P_n - c) 解出不动点 c=1/2。",
            "提示3（长期趋势）：因为 |2p-1|<1，所以当 n 很大时 (2p-1)^n 趋近于 0。",
        ],
    )


def _inn_sm_cross_power_deriv(rng: random.Random) -> dict[str, Any]:
    """跨学科融合（数理结合）：用导数求光伏电池最大输出功率"""
    E = rng.choice([6, 12])
    r = rng.choice([2, 3])
    pmax = (E * E) // (4 * r)
    item = mk(
        f"【跨学科·数理融合】某微型光伏电池的等效电动势 $E={E}\\text{{ V}}$、内阻 $r={r}\\ \\Omega$，外接负载电阻 $R>0$ 时输出功率为 $P(R)=\\dfrac{{E^2 R}}{{(R+r)^2}}$。利用导数求外电阻 $R$ 取何值时输出功率最大，并求最大输出功率（单位 W）。",
        pmax,
        f"求导 $P'(R)=E^2\\dfrac{{(R+r)^2-2R(R+r)}}{{(R+r)^4}}=E^2\\dfrac{{r-R}}{{(R+r)^3}}$，令 $P'(R)=0$ 得 $R=r={r}\\ \\Omega$，此时 $P_{{\\max}}=\\dfrac{{E^2}}{{4r}}={pmax}\\text{{ W}}$。",
        [pmax * 2, E * E // r, pmax + r],
        unit="W",
        tags=["数学建模", "科学思维"],
    )
    return _innov(
        item,
        code="SM-05",
        stage="senior",
        subject="math",
        innovation_type="cross_discipline",
        context_carrier="光伏电池最大功率追踪(MPPT)·数理导数融合",
        scaffolding_hints=[
            "提示1（函数抽象）：把 P 看作关于自变量 R（R>0）的分式函数，套用商的求导法则。",
            "提示2（找驻点）：分子化简后会出现因子 (r - R)，由此判断先增后减的单调性。",
            "提示3（代回验算）：将 R=r 代入 P(R)，注意分母是 (2r)²=4r²。",
        ],
    )


def _inn_sm_ancient_volume(rng: random.Random) -> dict[str, Any]:
    """传统文化与立体几何创新：祖暅原理与《九章算术》阳马/鳖臑"""
    a = rng.choice([3, 6])
    vol = a * a * a // 3
    item = mk(
        f"【传统文化·《九章算术》】我国古代数学名著《九章算术》中将底面为矩形且一条侧棱垂直于底面的四棱锥称为“阳马”。现有一个棱长为 ${a}$ 的正方体，沿其体对角线剖分出一个底面为边长 ${a}$ 的正方形、高为 ${a}$ 的“阳马”，求该“阳马”的体积。",
        vol,
        f"由《九章算术》阳马体积公式（等价于四棱锥体积公式）$V=\\dfrac{{1}}{{3}}Sh=\\dfrac{{1}}{{3}}\\times {a}^2\\times {a}={vol}$。",
        [a * a * a, a * a * a // 2, a * a * a // 6],
        tags=["数学文化", "直观想象"],
    )
    return _innov(
        item,
        code="SM-26",
        stage="senior",
        subject="math",
        innovation_type="tech_context",
        context_carrier="传统文化·《九章算术》阳马模型",
        scaffolding_hints=[
            "提示1（翻译古语）：“阳马”就是底面为矩形、一条侧棱垂直底面的四棱锥。",
            "提示2（确定底和高）：底面是正方体的一个面（面积 a²），高就是垂直于该面的棱长 a。",
            "提示3（防漏系数）：锥体体积一定要乘 1/3，恰好三个全等阳马拼成一个正方体。",
        ],
    )


def _inn_sm_set_sym_diff(rng: random.Random) -> dict[str, Any]:
    """新定义·集合对称差运算"""
    n = rng.choice([4, 5])
    item = mk(
        f"【新定义·集合对称差】定义集合 $A$ 与 $B$ 的“对称差”为 $A \\triangle B = (A \\setminus B) \\cup (B \\setminus A)$。已知 $A=\\{{1, 2, \\dots, {n}\\}}$，$B=\\{{2, 3, \\dots, {n + 2}\\}}$，求 $A \\triangle B$ 的元素个数。",
        3,
        f"$A\\setminus B=\\{{1\\}}$，$B\\setminus A=\\{{{n + 1}, {n + 2}\\}}$，故 $A\\triangle B=\\{{1, {n + 1}, {n + 2}\\}}$，共 $3$ 个元素。",
        [2, 4, n - 1],
        tags=["新定义探究", "数学抽象"],
    )
    return _innov(
        item,
        code="SM-01",
        stage="senior",
        subject="math",
        innovation_type="new_definition",
        context_carrier="集合新运算·对称差",
        scaffolding_hints=[
            "提示1（翻译符号）：A\\B 表示“属于 A 但不属于 B 的元素”。",
            "提示2（分别列举）：先找出只在 A 不在 B 的元素，再找出只在 B 不在 A 的元素。",
            "提示3（求并计数）：对称差就是“把两个集合的公共部分挖掉后剩下的全部元素”。",
        ],
    )


def _inn_jm_new_def_fold(rng: random.Random) -> dict[str, Any]:
    """中考数学新定义：点关于图形的“关联距离”"""
    r = rng.choice([2, 3, 4])
    ans = 2 * r
    item = mk(
        f"【中考新定义·关联点】在平面直角坐标系中，对于 $\\odot O$（半径为 ${r}$）和点 $P$，若 $\\odot O$ 上存在点 $Q$ 使得 $PQ={r}$，则称点 $P$ 为 $\\odot O$ 的“关联点”。求满足条件的所有“关联点”到原点 $O$ 的最大距离。",
        ans,
        f"以圆上任一点 $Q$ 为圆心、${r}$ 为半径画圆，点 $P$ 满足 $0 \\le OP \\le OQ + PQ = {r}+{r}={ans}$，故最大距离为 ${ans}$。",
        [r, r + 1, 3 * r],
        tags=["新定义探究", "直观想象"],
    )
    return _innov(
        item,
        code="JM-15",
        stage="junior",
        subject="math",
        innovation_type="new_definition",
        context_carrier="北京/名校中考压轴·圆的关联点新定义",
        scaffolding_hints=[
            "提示1（画动圆）：固定圆上一点 Q，到 Q 距离为 r 的点 P 组成一个小圆。",
            "提示2（三角不等式）：在 △OPQ 中，OP <= OQ + PQ，当 O、Q、P 共线且 Q 在中间时取最大。",
            "提示3（代值）：OQ=r，PQ=r，最大距离就是 2r。",
        ],
    )


def _inn_jm_open_quad_symmetry(rng: random.Random) -> dict[str, Any]:
    """中考开放性试题（SymPy 约束满足）：构造开口向下且过定点的抛物线"""
    c = rng.choice([2, 3, 4])
    item = mk(
        f"【中考开放性试题】请写出一个二次函数 $y=f(x)$ 的表达式（如 $-x^2+{c}$），使其满足：① 图象关于 $y$ 轴对称；② 当 $x>0$ 时 $y$ 随 $x$ 的增大而减小；③ 图象经过点 $(0, {c})$。",
        f"-x^2 + {c}",
        f"满足偶函数、开口向下且常数项为 ${c}$ 即可，如 $-x^2+{c}$、$-2x^2+{c}$ 等均正确。",
        rubric=[("对称轴为 y 轴且开口向下", 2), ("常数项满足 f(0)=c", 2)],
    )
    return _innov(
        item,
        code="JM-09",
        stage="junior",
        subject="math",
        innovation_type="open_ended",
        context_carrier="中考开放性填空·二次函数构造",
        scaffolding_hints=[
            "提示1（看对称性）：关于 y 轴对称的二次函数不含一次项，形如 y = ax² + c。",
            "提示2（看增减性）：x>0 时 y 随 x 增大而减小，说明抛物线开口向下（a<0）。",
            "提示3（代定点）：过 (0, c) 直接确定常数项就是 c。",
        ],
        open_constraints={
            "var": "x",
            "parity": "even",
            "point_values": [[0, c]],
            "degree": 2,
            "strictly_decreasing_on": "positive",
        },
        competency_tags=["数学抽象"],
    )
