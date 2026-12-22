"""Expanded Math innovation question bank (+40 authentic parametric templates: 25 Senior + 15 Junior).

Covers all 5 Zhongkao/Gaokao innovation archetypes across 38 distinct PEP math nodes,
including SymPy-verified open_constraint items, new-definition Gaokao Q19 models,
technology/engineering modeling, mathematical measurement/sampling lab designs, and cross-discipline items.
"""

from __future__ import annotations

import math
import random
from typing import Any

from .base import inn_mp, inn_num


# ==============================================================================
# Senior Math Expansion (+25)
# ==============================================================================


def _sm02_tech_warehouse(rng: random.Random) -> dict[str, Any]:
    area = rng.choice([400, 900, 1600])
    side = int(math.isqrt(area))
    p_min = 4 * side
    return inn_mp(
        code="SM-02", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="智慧农业·光伏连栋温室围栏最省材设计",
        stem=f"【科技情境·智慧温室】某农科所计划修建占地面积为 ${area}\\text{{ m}}^2$ 的矩形智能光伏温室，四周修建隔热围墙，设长与宽分别为 $x,y\\text{{ m}}$（$x,y>0$）。",
        parts=[
            (f"写出周长 $L(x)$ 关于 $x$ 的函数表达式并求围墙总长度的最小值（m）。", f"{p_min}", 5, "number"),
            ("写出围墙最省材时温室的长和宽，并说明基本不等式取等条件。", f"x=y={side} m（正方形）", 5, "text"),
        ],
        solution=f"由 $xy={area}$ 得 $L=2(x+y)\\ge 4\\sqrt{{xy}}=4\\times {side}={p_min}\\text{{ m}}$，当且仅当 $x=y={side}\\text{{ m}}$ 时取等号。",
        hints=[
            "提示1（建函数）：用面积关系 $y=S/x$ 消元，得到对勾函数 $L=2(x+S/x)$。",
            "提示2（一正二定三相等）：$x,y>0$ 且积 $xy$ 为定值，套用均值不等式 $x+y\\ge 2\\sqrt{xy}$。",
            "提示3（验取等）：必须检验 $x=y=\\sqrt{S}$ 落在可行域内。",
        ],
    )


def _sm03_new_def_period_sym(rng: random.Random) -> dict[str, Any]:
    a = rng.choice([1, 2, 3])
    t = 4 * a
    return inn_mp(
        code="SM-03", stage="senior", subject="math", innovation_type="new_definition",
        context_carrier="新定义探究·双对称中心生成周期函数",
        stem=f"【新定义探究·双对称性】称定义在 $\\mathbf{{R}}$ 上的函数 $f(x)$ 为“${a}$-双衡函数”，若同时满足 $f({a}-x)=f({a}+x)$ 且 $f(-x)=-f(x)$。",
        parts=[
            ("求 $f(0)$ 的值，并证明 $f(x)$ 是周期函数，求出最小正周期候选值 $T$。", f"f(0)=0，T={t}", 6, "text"),
            (f"若 $f(1)=2$，求 $f({t + 1})$ 与 $f({2 * a - 1})$ 的值。", "2，2", 6, "text"),
        ],
        solution=f"由奇函数得 $f(0)=0$；又 $f(x+{2 * a})=f({a}+(x+{a}))=f({a}-(x+{a}))=f(-x)=-f(x)$，故 $f(x+{t})=-f(x+{2 * a})=f(x)$，周期 $T={t}$；由周期性与对称性得 $f({t + 1})=f(1)=2$，$f({2 * a - 1})=f(1)=2$。",
        hints=[
            "提示1（奇偶性起点）：定义在 R 上的奇函数必过原点，立刻得 $f(0)=0$。",
            "提示2（对称推周期）：先用 $x\\mapsto x+a$ 把对称式化为 $f(x+2a)=f(-x)=-f(x)$。",
            "提示3（二次迭代）：再代换 $x\\mapsto x+2a$ 即得 $f(x+4a)=f(x)$。",
        ],
    )


def _sm04_cross_db_ph(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([2, 3, 4])
    db = 10 * k
    return inn_mp(
        code="SM-04", stage="senior", subject="math", innovation_type="cross_discipline",
        context_carrier="跨学科声学与化学·对数标度（分贝与pH）",
        stem=f"【跨学科综合·对数标度】声学声强级 $L=10\\lg(I/I_0)$（单位 dB），化学 $\\text{{pH}}=-\\lg c(\\text{{H}}^+)$。某静音实验室隔音改造后噪声声强降为原来的 $10^{{-{k}}}$ 倍。",
        parts=[
            ("计算隔音改造使声强级降低了多少分贝（dB）。", str(db), 5, "number"),
            (f"将常温下 $\\text{{pH}}=2$ 的强酸溶液稀释 $10^{k}$ 倍（若仍呈酸性，按 $c(\\text{{H}}^+)$ 稀释估算，取 $k\\le 4$），求稀释后溶液的 $\\text{{pH}}$。", str(2 + k), 5, "number"),
        ],
        solution=f"$\\Delta L=10\\lg(I_1/I_2)=10\\lg(10^{k})={db}\\text{{ dB}}$；强酸稀释 $10^{k}$ 倍后 $c(\\text{{H}}^+)=10^{{-{2 + k}}}\\text{{ mol/L}}$，$\\text{{pH}}={2 + k}$。",
        hints=[
            "提示1（对数差转商）：$\\lg A - \\lg B = \\lg(A/B)$，无需知道基准 $I_0$。",
            "提示2（10的幂次）：$\\lg(10^k)=k$。",
            "提示3（防酸碱越界）：强酸稀释后 pH 增大 $k$，且因 $2+k\\le 6<7$ 无需担心越过中性。",
        ],
    )


def _sm07_tech_tidal_wave(rng: random.Random) -> dict[str, Any]:
    amp = rng.choice([2, 3])
    base = rng.choice([5, 6])
    return inn_mp(
        code="SM-07", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="海洋工程·潮汐发电站水位三角函数模型",
        stem=f"【科技情境·潮汐能】某沿海潮汐电站港口水深 $h(t)={base}+{amp}\\sin\\left(\\dfrac{{\\pi}}{{6}}t\\right)$（单位 m，$t\\in[0,24]$ 为时刻，单位 h）。大型货轮安全靠泊要求水深不低于 ${base}\\text{{ m}}$。",
        parts=[
            ("求港口水深的周期 $T$（h）以及最高水深与最低水深之差（m）。", f"12 h，{2 * amp} m", 5, "text"),
            ("求全天 $[0,24]$ 内货轮能够安全靠泊的总时长（h）。", "12", 5, "number"),
        ],
        solution=f"周期 $T=2\\pi/(\\pi/6)=12\\text{{ h}}$，振幅 ${amp}$ 故高低潮差 ${2 * amp}\\text{{ m}}$；$h(t)\\ge {base}\\iff \\sin(\\pi t/6)\\ge 0$，每周期 12 h 中恰占一半 6 h，24 h 内共 12 h。",
        hints=[
            "提示1（周期公式）：$T=2\\pi/\\omega$，此处 $\\omega=\\pi/6$。",
            "提示2（潮差）：最高点 $B+A$、最低点 $B-A$，差值为 $2A$。",
            "提示3（对称性）：正弦函数一个周期内非负与非正区间长度各占半周期。",
        ],
    )


def _sm09_new_def_cosine_sim(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([3, 4])
    return inn_mp(
        code="SM-09", stage="senior", subject="math", innovation_type="new_definition",
        context_carrier="AI 检索新定义·向量余弦相似度与语义正交",
        stem=f"【新定义·AI 语义余弦相似度】在大模型向量检索中，定义两非零特征向量 $\\vec{{u}},\\vec{{v}}$ 的语义相似度为 $\\text{{sim}}(\\vec{{u}},\\vec{{v}})=\\dfrac{{\\vec{{u}}\\cdot\\vec{{v}}}}{{|\\vec{{u}}||\\vec{{v}}|}}$。已知 $\\vec{{a}}=({k},4)$（若 $k=3$ 则 $|\\vec{{a}}|=5$，取 $\\vec{{a}}=(3,4)$），$\\vec{{b}}=(m,3)$。",
        parts=[
            ("若 $\\vec{a}=(3,4)$ 与 $\\vec{b}=(m,3)$ 语义正交（$\\text{sim}=0$），求实数 $m$。", "-4", 4, "number"),
            (f"若特征向量 $\\vec{{c}}=(1,0)$ 与 $\\vec{{d}}=({k},{k})$，计算 $\\text{{sim}}(\\vec{{c}},\\vec{{d}})$（用根式表示）。", "√2/2", 6, "text"),
        ],
        solution=f"语义正交即数量积为 0：$3m+12=0\\Rightarrow m=-4$；$\\vec{{c}}\\cdot\\vec{{d}}={k}$，$|\\vec{{c}}|=1$，$|\\vec{{d}}|={k}\\sqrt{{2}}$，故 $\\text{{sim}}=\\dfrac{{\\sqrt{{2}}}}{{2}}$。",
        hints=[
            "提示1（翻译新定义）：余弦相似度就是两向量夹角的余弦值 $\\cos\\theta$。",
            "提示2（正交条件）：相似度为 0 等价于数量积 $x_1 x_2 + y_1 y_2 = 0$。",
            "提示3（模长计算）：$|\\vec{d}|=\\sqrt{k^2+k^2}=k\\sqrt{2}$。",
        ],
    )


def _sm10_tech_compound_carbon(rng: random.Random) -> dict[str, Any]:
    a1 = rng.choice([100, 200])
    d = rng.choice([20, 40])
    s5 = 5 * a1 + 10 * d
    return inn_mp(
        code="SM-10", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="双碳规划·风电装机等差增量与碳减排累计",
        stem=f"【科技情境·双碳规划】某新能源基地首年新增绿电装机 ${a1}\\text{{ MW}}$，此后每年新增装机量比上一年固定多 ${d}\\text{{ MW}}$（构成等差数列）。",
        parts=[
            ("求第 5 年当年新增装机量（MW）。", str(a1 + 4 * d), 4, "number"),
            ("求前 5 年累计新增装机总量（MW）。", str(s5), 6, "number"),
        ],
        solution=f"$a_5={a1}+4\\times {d}={a1 + 4 * d}\\text{{ MW}}$；$S_5=5\\times {a1}+\\dfrac{{5\\times 4}}{{2}}\\times {d}={s5}\\text{{ MW}}$。",
        hints=[
            "提示1（识别模型）：每年固定多 $d$ 对应公差为 $d$ 的等差数列。",
            "提示2（通项公式）：$a_n = a_1 + (n-1)d$。",
            "提示3（求和公式）：$S_n = na_1 + n(n-1)d/2$。",
        ],
    )


def _sm12_lab_folding_prism(rng: random.Random) -> dict[str, Any]:
    a = rng.choice([2, 4, 6])
    return inn_mp(
        code="SM-12", stage="senior", subject="math", innovation_type="lab_innovation",
        context_carrier="数学折纸实验·正方形对角线翻折构直二面角",
        stem=f"【数学实验探究·立体翻折】将边长为 ${a}$ 的正方形 $ABCD$ 纸片沿对角线 $BD$ 翻折，使平面 $ABD\\perp$ 平面 $CBD$，设 $O$ 为 $BD$ 中点。",
        parts=[
            ("证明翻折后 $AO\\perp$ 平面 $CBD$，并求点 $A$ 到平面 $CBD$ 的距离。", f"{a}√2/2", 5, "text"),
            ("计算翻折后线段 $AC$ 的长度，并判断 $\\triangle ABC$ 的形状。", f"{a}，等边三角形", 6, "text"),
        ],
        solution=f"$AO\\perp BD$ 且两平面垂直，由面面垂直性质得 $AO\\perp$ 平面 $CBD$，距离 $AO=\\dfrac{{\\sqrt{{2}}}}{{2}}{a}$；在 $\\text{{Rt}}\\triangle AOC$ 中 $AO=CO=\\dfrac{{\\sqrt{{2}}}}{{2}}{a}$，故 $AC=\\sqrt{{AO^2+CO^2}}={a}=AB=BC$，为等边三角形。",
        hints=[
            "提示1（找交线垂线）：翻折前后 $AO\\perp BD$ 与 $CO\\perp BD$ 长度均不变。",
            "提示2（面面垂直性质）：交线的垂线立刻垂直于另一平面。",
            "提示3（勾股求空间距）：$\\angle AOC=90^\\circ$，直接解等腰直角三角形。",
        ],
    )


def _sm13_tech_drone_sensor(rng: random.Random) -> dict[str, Any]:
    h = rng.choice([3, 6])
    return inn_mp(
        code="SM-13", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="低空经济·无人机航线与倾斜屋顶夹角测算",
        stem=f"【科技情境·低空经济】在空间直角坐标系中，某建筑斜屋顶平面过点 $O(0,0,0)$、$A({h},0,0)$、$B(0,{h},{h})$，一架巡检无人机沿向量 $\\vec{{v}}=(0,1,0)$ 方向水平飞掠。",
        parts=[
            ("求出屋顶平面 $OAB$ 的一个法向量 $\\vec{n}$。", "(0,1,-1)", 5, "text"),
            ("求无人机航向向量 $\\vec{v}$ 与屋顶平面 $OAB$ 所成角的正弦值。", "√2/2", 6, "text"),
        ],
        solution=f"$\\overrightarrow{{OA}}=({h},0,0),\\overrightarrow{{OB}}=(0,{h},{h})$，解 $\\vec{{n}}\\cdot\\overrightarrow{{OA}}=0$ 与 $\\vec{{n}}\\cdot\\overrightarrow{{OB}}=0$ 得 $\\vec{{n}}=(0,1,-1)$；线面角正弦 $\\sin\\theta=\\dfrac{{|\\vec{{v}}\\cdot\\vec{{n}}|}}{{|\\vec{{v}}||\\vec{{n}}|}}=\\dfrac{{1}}{{\\sqrt{{2}}}}=\\dfrac{{\\sqrt{{2}}}}{{2}}$。",
        hints=[
            "提示1（求法向量）：令 $\\vec{n}=(x,y,z)$ 与两条不共线边垂直。",
            "提示2（线面角公式）：$\\sin\\theta = |\\cos\\langle\\vec{v},\\vec{n}\\rangle|$（注意是正弦不是余弦）。",
            "提示3（检查范围）：线面角正弦值必在 $[0,1]$ 内。",
        ],
    )


def _sm15_tech_telescope_ellipse(rng: random.Random) -> dict[str, Any]:
    a, c = rng.choice([(5, 3), (5, 4), (13, 5)])
    b = int(math.isqrt(a * a - c * c))
    return inn_mp(
        code="SM-15", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="光学天文·椭圆反射镜双焦点聚光光路",
        stem=f"【科技情境·光学聚光】某椭圆腔激光泵浦反射镜截面标准方程为 $\\dfrac{{x^2}}{{{a * a}}}+\\dfrac{{y^2}}{{{b * b}}}=1$，光源置于左焦点 $F_1$，晶体棒置于右焦点 $F_2$，任意光线经腔壁点 $P$ 反射后必汇聚于 $F_2$。",
        parts=[
            ("求光线从 $F_1$ 出发经腔壁任意一点 $P$ 反射至 $F_2$ 的总光程 $|PF_1|+|PF_2|$ 及椭圆离心率 $e$。", f"{2 * a}，{c}/{a}", 5, "text"),
            ("若某时刻光斑 $P$ 满足 $PF_1\\perp PF_2$，求 $\\triangle PF_1F_2$ 的面积。", str(b * b), 6, "number"),
        ],
        solution=f"由椭圆定义 $|PF_1|+|PF_2|=2a={2 * a}$，$c=\\sqrt{{a^2-b^2}}={c}$，$e={c}/{a}$；焦点直角三角形面积 $S=b^2\\tan(90^\\circ/2)=b^2={b * b}$。",
        hints=[
            "提示1（定义直译）：光学聚光总光程就是椭圆第一定义常数 $2a$。",
            "提示2（焦点三角形面积）：$\\angle F_1PF_2=90^\\circ$ 时，结合 $(|PF_1|+|PF_2|)^2 - (|PF_1|^2+|PF_2|^2) = 2|PF_1||PF_2|$。",
            "提示3（二级结论）：$S_{\\triangle PF_1F_2}=b^2\\tan(\\theta/2)$，直角时等于 $b^2$。",
        ],
        fig={"type": "ellipse_conic", "params": {"a": a, "b": b}, "strict_match": True},
    )


def _sm16_open_conic_chord(rng: random.Random) -> dict[str, Any]:
    p = rng.choice([2, 4])
    return inn_num(
        code="SM-16", stage="senior", subject="math", innovation_type="open_ended",
        context_carrier="开放性解析几何·抛物线过定点直线构造",
        stem=f"【开放性试题·解析几何构造】已知抛物线 $y^2={2 * p}x$ 的焦点为 $F({p // 2},0)$。请写出一条过焦点 $F$ 且斜率大于 $0$ 的直线方程 $y=f(x)$（只需填右端关于 $x$ 的一次表达式，如 x - {p // 2}），使得直线与抛物线交于两个不同点。",
        answer=f"x - {p // 2}",
        distractors=[],
        solution=f"任意形如 $y=k(x-{p // 2})$（$k>0$）的直线均过焦点 $F({p // 2},0)$ 且与抛物线必交于两点，例如 $f(x)=x-{p // 2}$。",
        hints=[
            "提示1（过定点条件）：代入 $x=p/2$ 时必须满足 $y=0$。",
            "提示2（斜率正性）：确保函数在实数集上严格单调递增（$k>0$）。",
            "提示3（检验相交）：非水平直线过抛物线焦点必然交于不同两点。",
        ],
        points=6,
        open_constraints={
            "var": "x",
            "point_values": [[p // 2, 0]],
            "degree": 1,
            "strictly_increasing_on": "real",
        },
        fig={"type": "parabola_conic", "params": {"p": p}, "strict_match": True},
    )


def _sm18_lab_ab_test(rng: random.Random) -> dict[str, Any]:
    n = rng.choice([100, 200])
    a = int(0.6 * n)
    b = int(0.4 * n)
    return inn_mp(
        code="SM-18", stage="senior", subject="math", innovation_type="lab_innovation",
        context_carrier="数据科学实验·在线教育 A/B 抽样与均值方差评估",
        stem=f"【数据统计实验·抽样设计】某教研团队对高二 {n} 名男生与 {n} 名女生开展新旧两套刷题方案效果评估，采用分层随机抽样抽取 20 人测得实验组 5 名学生提分样本为 4, 6, 8, 6, 6。",
        parts=[
            (f"分层抽样中应从男生、女生中分别抽取多少人？若男生人数改为 {a}、女生改为 {b}，总样本 20 人时应各抽多少人？", f"各 10 人；改为男 {int(20 * a / n)} 人、女 {int(20 * b / n)} 人", 5, "text"),
            ("计算上述 5 名学生提分样本的平均数 $\\bar{x}$ 与样本方差 $s^2$。", "平均数 6，方差 1.6", 5, "text"),
        ],
        solution=f"分层抽样按比例分配；均值 $\\bar{{x}}=(4+6+8+6+6)/5=6$，总体/有偏样本方差 $s^2=[(4-6)^2+0+(8-6)^2+0+0]/5=8/5=1.6$。",
        hints=[
            "提示1（分层比例）：每层样本量 = 总样本量 × 该层占比。",
            "提示2（先求均值）：5 个数对称分布在 6 两侧，均值立刻为 6。",
            "提示3（方差公式）：高中教材样本方差按 $s^2=\\frac{1}{n}\\sum (x_i-\\bar{x})^2$ 计算。",
        ],
    )


def _sm22_cross_ac_phase(rng: random.Random) -> dict[str, Any]:
    um = rng.choice([100, 200, 311])
    return inn_mp(
        code="SM-22", stage="senior", subject="math", innovation_type="cross_discipline",
        context_carrier="数理跨学科·正弦交流电压相位平移与周期",
        stem=f"【跨学科综合·三角函数与交流电】电网交流电压波形可建模为 $u(t)={um}\\sin(100\\pi t+\\dfrac{{\\pi}}{{6}})\\text{{ V}}$（$t$ 单位 s）。",
        parts=[
            ("求该交流电压的周期 $T$（s）与频率 $f$（Hz）。", "0.02 s，50 Hz", 4, "text"),
            ("将函数 $y=\\sin(100\\pi t)$ 图像沿 $t$ 轴向哪侧平移多少秒可得到 $y=\\sin(100\\pi t+\\dfrac{\\pi}{6})$？", "向左平移 1/600 s", 6, "text"),
        ],
        solution=f"$T=2\\pi/(100\\pi)=0.02\\text{{ s}}$，$f=1/T=50\\text{{ Hz}}$；化为 $\\sin[100\\pi(t+\\dfrac{{1}}{{600}})]$，遵循左加右减，向左平移 $\\dfrac{{1}}{{600}}\\text{{ s}}$。",
        hints=[
            "提示1（周期与频率）：$T=2\\pi/\\omega$，$f=1/T$，恰为我国工频 50 Hz。",
            "提示2（平移先提系数）：务必把 $100\\pi$ 提到括号外，切忌直接写成向左平移 $\\pi/6$。",
            "提示3（验证初相）：代入 $t=-1/600$ 时相位回到 0。",
        ],
        fig={"type": "wave_shm", "params": {}, "strict_match": True},
    )


def _sm25_new_def_complex_rot(rng: random.Random) -> dict[str, Any]:
    a, b = rng.choice([(3, 4), (4, 3), (1, 2)])
    return inn_mp(
        code="SM-25", stage="senior", subject="math", innovation_type="new_definition",
        context_carrier="机器人图形学·复数乘法表示平面旋转变换",
        stem=f"【新定义·复数旋转算子】在机械臂二维姿态控制中，把平面点 $(x,y)$ 对应复数 $z=x+yi$，定义“逆时针 $90^\\circ$ 旋转算子”为 $R(z)=i\\cdot z$。已知末端初始位置对应 $z_0={a}+{b}i$。",
        parts=[
            ("计算旋转一次后的复数 $R(z_0)$ 及其对应坐标，并求模长 $|R(z_0)|$。", f"-{b}+{a}i，坐标 (-{b},{a})，模长 √{a * a + b * b}", 5, "text"),
            ("求连续作用 2026 次旋转算子后的复数 $R^{2026}(z_0)$。", f"-{a}-{b}i", 5, "text"),
        ],
        solution=f"$i({a}+{b}i)=-{b}+{a}i$，乘以单位复数 $i$ 保模长；$i^{{2026}}=i^{{4\\times 506+2}}=i^2=-1$，故 $R^{{2026}}(z_0)=-z_0=-{a}-{b}i$。",
        hints=[
            "提示1（乘法展开）：利用 $i^2=-1$ 展开 $i(a+bi)$。",
            "提示2（旋转周期）：$i^4=1$，每旋转 4 次回到原位。",
            "提示3（求余数）：$2026\\div 4$ 余 2，即旋转 $180^\\circ$ 取相反数。",
        ],
    )


def _sm27_tech_satellite_redundancy(rng: random.Random) -> dict[str, Any]:
    p = rng.choice([0.8, 0.9])
    fail = round((1 - p) ** 2, 4)
    ok = round(1 - fail, 4)
    return inn_mp(
        code="SM-27", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="航天工程·星载双冗余通信模块可靠度计算",
        stem=f"【科技情境·航天冗余】某低轨卫星搭载两套相互独立的主备通信模块，单套模块在轨正常工作的概率均为 ${p:g}$，只要至少有一套模块正常工作通信链路即保持畅通。",
        parts=[
            ("求两套模块同时失效的概率。", f"{fail:g}", 4, "number"),
            ("求卫星通信链路保持畅通的可靠度，并说明双冗余相比单模块提升了多少个百分点。", f"{ok:g}，提升了 {round((ok - p) * 100, 2):g} 个百分点", 6, "text"),
        ],
        solution=f"两模块独立，同时失效概率 $(1-{p:g})^2={fail:g}$；对立事件“至少一套正常”概率 $1-{fail:g}={ok:g}$，较单套 ${p:g}$ 提升 {round((ok - p) * 100, 2):g} 个百分点。",
        hints=[
            "提示1（正难则反）：“至少一个正常”的对立事件是“全部失效”。",
            "提示2（独立乘法）：独立事件同时发生概率等于各自概率之积。",
            "提示3（工程直觉）：冗余能把失效率平方级压低。",
        ],
    )


def _sm28_lab_cube_section(rng: random.Random) -> dict[str, Any]:
    a = rng.choice([2, 4])
    return inn_mp(
        code="SM-28", stage="senior", subject="math", innovation_type="lab_innovation",
        context_carrier="3D打印切片实验·正方体中点截面正六边形探究",
        stem=f"【空间几何实验·3D切片】在 3D 打印正方体模型（棱长 $a={a}$）时，用一个平面经过正方体 6 条棱的中点截取一个正六边形切片。",
        parts=[
            ("求该正六边形截面的每条边长。", f"{a}√2/2", 4, "text"),
            ("计算该正六边形截面的面积（保留 $\\sqrt{3}$）。", f"{3 * a * a // 4}√3", 6, "text"),
        ],
        solution=f"每条边为相邻两棱中点连线，长 $l=\\dfrac{{\\sqrt{{2}}}}{{2}}a={a // 2}\\sqrt{{2}}$；正六边形由 6 个等边三角形组成，面积 $6\\times \\dfrac{{\\sqrt{{3}}}}{{4}}l^2=\\dfrac{{3\\sqrt{{3}}}}{{4}}a^2={3 * a * a // 4}\\sqrt{{3}}$。",
        hints=[
            "提示1（中位线求边长）：相邻两棱中点构成等腰直角三角形斜边，长 $\\frac{\\sqrt{2}{2}a$。",
            "提示2（拆分正六边形）：正六边形等于 6 个边长为 $l$ 的正三角形面积之和。",
            "提示3（代值验算）：当 $a=2$ 时 $l=\\sqrt{2}$，面积 $3\\sqrt{3}$。",
        ],
        fig={"type": "solid_coords", "params": {"a": a}, "strict_match": True},
    )


def _sm30_open_circle_tangent(rng: random.Random) -> dict[str, Any]:
    r = rng.choice([2, 3, 5])
    return inn_mp(
        code="SM-30", stage="senior", subject="math", innovation_type="open_ended",
        context_carrier="开放性解析几何·圆的切线多解构造",
        stem=f"【开放性试题·切线构造】已知圆 $C:x^2+y^2={r * r}$，点 $P({r}, {r})$ 在圆外。",
        parts=[
            (f"请写出一条过点 $P({r},{r})$ 且与圆 $C$ 相切的直线方程（两条切线中任写一条即可）。", f"x={r}（或 y={r}）", 4, "text"),
            ("求出两切点 $A,B$ 构成的切点弦 $AB$ 的长度。", f"{r}√2", 6, "text"),
        ],
        solution=f"圆心 $O(0,0)$ 到直线 $x={r}$ 和 $y={r}$ 距离均为半径 ${r}$，两切点为 $({r},0)$ 与 $(0,{r})$，故切点弦 $|AB|={r}\\sqrt{{2}}$。",
        hints=[
            "提示1（先看特殊垂直/水平线）：点 $(r,r)$ 的横纵坐标恰等于半径 $r$！",
            "提示2（切点坐标）：两条切线分别切于 $x$ 轴和 $y$ 轴上的顶点。",
            "提示3（等腰直角三角形）：$|AB|$ 即两切点距离 $r\\sqrt{2}$。",
        ],
        fig={"type": "circle_tangent", "params": {"r": r}, "strict_match": True},
    )


def _sm31_cross_kepler_ellipse(rng: random.Random) -> dict[str, Any]:
    a = rng.choice([10, 20])
    c = a // 5
    return inn_mp(
        code="SM-31", stage="senior", subject="math", innovation_type="cross_discipline",
        context_carrier="数理天体跨学科·行星椭圆轨道近日点与远日点",
        stem=f"【跨学科综合·开普勒椭圆轨道】某小行星绕恒星（位于椭圆一焦点）运行，已知轨道半长轴 $a={a}\\text{{ AU}}$，半焦距 $c={c}\\text{{ AU}}$。",
        parts=[
            ("计算该轨道的离心率 $e$、近日点距离 $r_{\\min}$ 与远日点距离 $r_{\\max}$。", f"e=0.2，r_min={a - c} AU，r_max={a + c} AU", 5, "text"),
            ("求远日点距离与近日点距离之比（用 $(1+e)/(1-e)$ 验证）。", "3/2（1.5）", 5, "text"),
        ],
        solution=f"$e=c/a={c}/{a}=0.2$，$r_{{\\min}}=a-c={a - c}\\text{{ AU}}$，$r_{{\\max}}=a+c={a + c}\\text{{ AU}}$，比值 $(1+0.2)/(1-0.2)=3/2$。",
        hints=[
            "提示1（几何对应物理）：恒星在焦点上，行星距焦点最近为 $a-c$、最远为 $a+c$。",
            "提示2（离心率）：$e=c/a\\in(0,1)$ 决定轨道扁平程度。",
            "提示3（无量纲比）：$r_{\\max}/r_{\\min}=(1+e)/(1-e)$。",
        ],
        fig={"type": "ellipse_conic", "params": {}, "strict_match": True},
    )


def _sm32_tech_loran_hyperbola(rng: random.Random) -> dict[str, Any]:
    a, c = rng.choice([(3, 5), (6, 10)])
    b = int(math.isqrt(c * c - a * a))
    return inn_mp(
        code="SM-32", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="无线电导航·双曲线时差定位（TDOA）",
        stem=f"【科技情境·双曲线定位】某海事无线电定位系统在 $F_1(-{c},0)$ 与 $F_2({c},0)$ 处设两座同步信号塔，船只 $P$ 测得接收到两塔信号的距离差满足 $|PF_1|-|PF_2|={2 * a}$。",
        parts=[
            ("写出船只 $P$ 所在轨迹的标准方程（指明所在分支范围）。", f"x²/{a * a} - y²/{b * b} = 1 (x ≥ {a})", 5, "text"),
            ("求该双曲线的离心率 $e$ 与渐近线方程。", f"e={c}/{a}，y=±({b}/{a})x", 5, "text"),
        ],
        solution=f"由双曲线定义 $2a={2 * a},2c={2 * c}$，得 $b^2=c^2-a^2={b * b}$；因 $|PF_1|>|PF_2|$ 故位于右支 $x\\ge {a}$；离心率 $e={c}/{a}$，渐近线 $y=\\pm\\dfrac{{{b}}}{{{a}}}x$。",
        hints=[
            "提示1（判单支还是双支）：不带绝对值的 $|PF_1|-|PF_2|=2a>0$ 只表示靠近 $F_2$ 的右支。",
            "提示2（三量关系）：双曲线中 $c^2=a^2+b^2$（切勿与椭圆混淆）。",
            "提示3（渐近线）：焦点在 $x$ 轴时渐近线斜率为 $\\pm b/a$。",
        ],
    )


def _sm33_tech_fast_parabola(rng: random.Random) -> dict[str, Any]:
    p = rng.choice([2, 4, 6])
    return inn_mp(
        code="SM-33", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="大国重器·中国天眼 FAST 抛物面馈源舱聚焦",
        stem=f"【科技情境·中国天眼 FAST】某射电望远镜主动反射面轴截面可简化为抛物线 $x^2={2 * p}y$，平行于对称轴（$y$ 轴）的宇宙射电波经抛物面反射后全部汇聚到馈源舱（焦点 $F$）。",
        parts=[
            ("写出馈源舱焦点 $F$ 的坐标及准线方程。", f"(0, {p // 2})，y = -{p // 2}", 4, "text"),
            (f"若反射面上一点 $M$ 的纵坐标为 ${p}$，求点 $M$ 到馈源舱 $F$ 的距离。", str(p + p // 2), 6, "number"),
        ],
        solution=f"抛物线 $x^2={2 * p}y$ 开口向上，焦点 $F(0,{p // 2})$，准线 $y=-{p // 2}$；由焦半径公式 $|MF|=y_M+p/2={p}+{p // 2}={p + p // 2}$。",
        hints=[
            "提示1（判开口方向）：一次项是 $y$ 且系数为正，故焦点在 $y$ 轴正半轴。",
            "提示2（定义转化）：点到焦点距离等于点到准线距离，无需算横坐标。",
            "提示3（焦半径公式）：$|MF|=y_M + p/2$。",
        ],
    )


def _sm35_new_def_telescope_bound(rng: random.Random) -> dict[str, Any]:
    n = rng.choice([8, 15, 24])
    return inn_mp(
        code="SM-35", stage="senior", subject="math", innovation_type="new_definition",
        context_carrier="新定义探究·调和平方和的裂项放缩上界",
        stem=f"【新定义探究·放缩界】记数列 $a_k=\\dfrac{{1}}{{k^2}}$（$k\\ge 1$），前 $n$ 项和 $S_n=\\sum_{{k=1}}^n \\dfrac{{1}}{{k^2}}$。对 $k\\ge 2$ 利用放缩 $\\dfrac{{1}}{{k^2}}<\\dfrac{{1}}{{k(k-1)}}=\\dfrac{{1}}{{k-1}}-\\dfrac{{1}}{{k}}$。",
        parts=[
            (f"利用上述裂项放缩证明：对任意正整数 $n\\ge 2$，都有 $S_n < 2 - \\dfrac{{1}}{{n}}$，并写出 $n={n}$ 时的上界分数。", f"{2 * n - 1}/{n}", 6, "text"),
            ("由此说明无论项数 $n$ 多大，$S_n$ 恒小于哪个最小整数上界？", "2", 4, "number"),
        ],
        solution=f"$S_n=1+\\sum_{{k=2}}^n \\dfrac{{1}}{{k^2}} < 1+\\sum_{{k=2}}^n(\\dfrac{{1}}{{k-1}}-\\dfrac{{1}}{{k}})=1+(1-\\dfrac{{1}}{{n}})=2-\\dfrac{{1}}{{n}}<2$；当 $n={n}$ 时上界为 $\\dfrac{{{2 * n - 1}}}{{{n}}}$。",
        hints=[
            "提示1（保留首项）：$k=1$ 时 $k-1=0$ 不能放缩，务必单独保留 $a_1=1$。",
            "提示2（裂项相消）：相邻正负项两两抵消，仅剩首项 $1$ 与末项 $-1/n$。",
            "提示3（放缩严密）：因为 $1/n>0$，故严格小于 2。",
        ],
    )


def _sm36_new_def_tangent_ineq(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([1, 2])
    return inn_mp(
        code="SM-36", stage="senior", subject="math", innovation_type="new_definition",
        context_carrier="压轴同构与切线放缩·指对不等式恒成立",
        stem=f"【新定义·切线包络】定义函数 $g(x)=e^x - {k}x - 1$，利用切线放缩核心不等式 $e^t\\ge t+1$ 与 $\\ln u\\le u-1$（$u>0$）解决极值与恒成立问题。",
        parts=[
            ("当 $k=1$ 时证明 $e^x\\ge x+1$ 对一切 $x\\in\\mathbf{R}$ 恒成立，并指出取等条件。", "x=0 时取等", 5, "text"),
            (f"若不等式 $e^x\\ge ax$ 对一切 $x>0$ 恒成立，求实数 $a$ 的最大值（用 $e$ 表示）。", "e", 6, "text"),
        ],
        solution="令 $h(x)=e^x-x-1$，$h'(x)=e^x-1$ 在 $(0,+\\infty)$ 增、$(-\\infty,0)$ 减，故 $h(x)\\ge h(0)=0$；由 $e^{x-1}\\ge x$ 得 $e^x\\ge ex$，且在 $x=1$ 处取等，故 $a_{\\max}=e$。",
        hints=[
            "提示1（导数定单调）：先求一阶导找唯一零点，证明极小即最小。",
            "提示2（切线平移）：把 $e^t\\ge t+1$ 中的 $t$ 换为 $x-1$，立得 $e^{x-1}\\ge x$。",
            "提示3（验证取等）：只有同时存在取等点 $x=1$ 才能断言最大值为 $e$。",
        ],
    )


def _sm37_tech_passwd_combo(rng: random.Random) -> dict[str, Any]:
    n = rng.choice([4, 5])
    total = math.comb(n, 2) * 2
    return inn_mp(
        code="SM-37", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="信息安全·分组分配与二项展开系数校验",
        stem=f"【科技情境·信息编码】某实验室门禁采用二项校验编码与值班分组机制：从 ${n}$ 名科研人员中选 2 人分别担任正、副值班员；同时校验多项式 $(1+2x)^{n}$ 的展开式。",
        parts=[
            (f"求选出正、副值班员的不同方案总数。", str(total), 4, "number"),
            (f"求二项式 $(1+2x)^{n}$ 展开式中所有项的系数之和（用赋值法）。", str(3**n), 6, "number"),
        ],
        solution=f"有序选 2 人为 $A_{n}^2={n}\\times {n - 1}={total}$ 种；令 $x=1$ 得 $(1+2x)^{n}$ 各项系数和为 $(1+2)^{n}={3**n}$。",
        hints=[
            "提示1（排列与组合）：正、副职务有顺序差异，用排列数 $A_n^2$。",
            "提示2（赋值法）：求所有项系数和直接令变量 $x=1$。",
            "提示3（注意区分）：各项系数和 $3^n$ 不同于二项式系数和 $2^n$。",
        ],
    )


def _sm38_cross_bayes_med(rng: random.Random) -> dict[str, Any]:
    # Disease prevalence 1%, sensitivity 90%, false positive 10% -> P(D|+) = 0.009 / (0.009 + 0.099) = 1/12
    # Or prevalence 2%, sensitivity 95%, false positive 5% -> clean: prevalence 10%, sens 90%, fp 10% -> 0.09/(0.09+0.09)=1/2!
    prev, sens, fp, ans = rng.choice([
        ("10%", "90%", "10%", "1/2"),
        ("20%", "80%", "20%", "1/2"),
        ("25%", "80%", "20%", "4/7"),
    ])
    return inn_mp(
        code="SM-38", stage="senior", subject="math", innovation_type="cross_discipline",
        context_carrier="医工跨学科·传染病快检试剂贝叶斯阳性预测值",
        stem=f"【跨学科综合·医学检测与贝叶斯】某筛查人群中目标病毒感染率（先验概率）为 {prev}。所用快检试剂对感染者检出阳性的概率（灵敏度）为 {sens}，对未感染者误报阳性的概率（假阳性率）为 {fp}。",
        parts=[
            ("写出全概率公式并计算该人群中任检一人呈阳性的总概率 $P(+)$。", "0.18" if prev == "10%" else ("0.32" if prev == "20%" else "0.35"), 5, "number"),
            ("已知某人检测呈阳性，求其真正感染的条件概率 $P(\\text{感染}|+)$（写最简分数）。", ans, 6, "text"),
        ],
        solution=f"由全概率公式 $P(+)=P(D)P(+|D)+P(\\bar{{D}})P(+|\\bar{{D}})$，再由贝叶斯公式 $P(D|+)=\\dfrac{{P(D)P(+|D)}}{{P(+)}}$ 计算得 {ans}。",
        hints=[
            "提示1（画概率树）：分“感染/未感染”两支，各自再分“阳性/阴性”。",
            "提示2（全概率分母）：把两条通向阳性的分支概率相加。",
            "提示3（贝叶斯逆推）：真阳性分支除以总阳性概率，体会先验概率的重要性。",
        ],
    )


def _sm39_tech_quality_3sigma(rng: random.Random) -> dict[str, Any]:
    mu = rng.choice([50, 100])
    sig = rng.choice([2, 5])
    return inn_mp(
        code="SM-39", stage="senior", subject="math", innovation_type="tech_context",
        context_carrier="智能制造·芯片晶圆厚度正态分布 3σ 质检",
        stem=f"【科技情境·智能制造质检】某芯片产线晶圆镀膜厚度 $X\\sim N({mu},{sig}^2)$（单位 nm）。已知 $P(|X-\\mu|\\le \\sigma)\\approx 0.6827$，$P(|X-\\mu|\\le 2\\sigma)\\approx 0.9545$，$P(|X-\\mu|\\le 3\\sigma)\\approx 0.9973$。",
        parts=[
            (f"求晶圆厚度落在 $[{mu - sig}, {mu + 2 * sig}]$ 区间内的概率（保留 4 位小数）。", "0.8186", 5, "number"),
            ("若产线抽检出 1 片厚度超过 $\\mu+3\\sigma$ 的晶圆，依据 $3\\sigma$ 原则判断产线是否出现异常警报。", "出现异常警报（小概率事件发生，概率仅约 0.00135）", 5, "text"),
        ],
        solution=f"利用对称性：$P({mu - sig}\\le X\\le {mu})=0.6827/2=0.34135$，$P({mu}\\le X\\le {mu + 2 * sig})=0.9545/2=0.47725$，相加得 $0.8186$；单侧超 $3\\sigma$ 概率 $(1-0.9973)/2=0.00135$ 为小概率事件，应触发停线检修警报。",
        hints=[
            "提示1（对称拆半）：以均值 $\\mu$ 为界把区间拆成左半段和右半段。",
            "提示2（相加求概率）：左半取 $\\frac{1}{2}\\times 0.6827$，右半取 $\\frac{1}{2}\\times 0.9545$。",
            "提示3（3σ 原则）：超出 $\\mu\\pm 3\\sigma$ 视为异常小概率事件。",
        ],
    )


def _sm40_new_def_q19_subset_sum(rng: random.Random) -> dict[str, Any]:
    m = rng.choice([3, 4])
    s_max = 2**m - 1
    return inn_mp(
        code="SM-40", stage="senior", subject="math", innovation_type="new_definition",
        context_carrier="新高考第19题压轴·二进制完备表数集",
        stem=f"【新高考19题·新定义集合】称正整数有限集 $A$ 为“$N$-完备表数集”，若 $1,2,\\dots,N$ 中的每个整数均可表示为 $A$ 中若干个互异元素之和。考虑几何集合 $B_m=\\{{1,2,4,\\dots,2^{{m-1}}\\}}$（取 $m={m}$）。",
        parts=[
            (f"验证 $B_{m}$ 能表示的最大整数 $N$ 是多少？", str(s_max), 4, "number"),
            (f"若从 $B_{m}$ 中删去元素 2 换成 3，检验能否表示整数 2，并说明任何完备表数集必含元素 1 和 2（当 $N\\ge 3$）的理由。", "不能表示 2；最小正整数 1 必须入集，次小整数 2 只能由元素 2 本身给出", 6, "text"),
            ("求能表出 $1\\sim 15$ 全部整数的完备表数集所需元素个数的最小值。", "4", 4, "number"),
        ],
        solution=f"等比求和 $1+2+\\dots+2^{{{m}-1}}={s_max}$，由二进制唯一表示知 $1\\sim {s_max}$ 皆可表出；$k$ 个元素最多有 $2^k-1$ 个非空子集，要覆盖 15 个数需 $2^k-1\\ge 15\\Rightarrow k\\ge 4$。",
        hints=[
            "提示1（等比求和）：最大可表整数即集合全部元素之和 $2^m-1$。",
            "提示2（从小到大归纳）：1 只能由 1 得到，2 若不用重复元素也必须入集。",
            "提示3（子集计数下界）：$k$ 元集的非空子集仅有 $2^k-1$ 个，立刻锁定最少元素数。",
        ],
    )


# ==============================================================================
# Junior Math Expansion (+15, covering all 5 archetypes!)
# ==============================================================================


def _jm02_new_def_diff_sq(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([3, 5, 7])
    return inn_mp(
        code="JM-02", stage="junior", subject="math", innovation_type="new_definition",
        context_carrier="新中考新定义·“和谐平方差数”整式分解探究",
        stem=f"【新定义·和谐数】若一个正整数能写成两个相邻正整数的平方差 $n^2-(n-1)^2$（$n\\ge 2$），称其为“和谐数”。",
        parts=[
            (f"判断 ${2 * k - 1}$ 是否为和谐数并写出对应的平方差分解式。", f"是，{k}²-{k - 1}²={2 * k - 1}", 4, "text"),
            ("用因式分解证明：所有大于 1 的正奇数都是和谐数。", "n²-(n-1)²=(n+n-1)(n-n+1)=2n-1", 6, "text"),
        ],
        solution=f"利用平方差公式 $n^2-(n-1)^2=(2n-1)\\times 1=2n-1$，当 $n\\ge 2$ 时恰遍历一切大于 1 的正奇数；令 $2n-1={2 * k - 1}$ 得 $n={k}$。",
        hints=[
            "提示1（平方差公式）：$a^2-b^2=(a+b)(a-b)$。",
            "提示2（化简相邻差）：相邻两数差为 1，乘积直接化为两数之和 $2n-1$。",
            "提示3（反解 n）：由 $2n-1$ 等于目标奇数解出正整数 $n$。",
        ],
    )


def _jm04_tech_ev_charging(rng: random.Random) -> dict[str, Any]:
    cap = rng.choice([60, 72])
    fast_p, slow_p = 60, 12
    # Charge cap kWh within 3h using x h fast + (3-x) h slow? Better: total cost or time constraint!
    return inn_mp(
        code="JM-04", stage="junior", subject="math", innovation_type="tech_context",
        context_carrier="新能源汽车·峰谷电价错峰充电不等式优化",
        stem=f"【科技情境·错峰充电】某新能源汽车补电需充入 ${cap}\\text{{ kWh}}$ 电能。日间峰电单价 $1.2$ 元/kWh，夜间谷电单价 $0.4$ 元/kWh。车主计划总电费不超过 $40$ 元，设夜间谷电充入 $x\\text{{ kWh}}$。",
        parts=[
            ("列出一元一次不等式并求出夜间谷电至少需充入多少 kWh。", str(int(math.ceil((1.2 * cap - 40) / 0.8))), 5, "number"),
            ("若全部在夜间谷电充电，相比全部峰电可节省多少元？", f"{round(0.8 * cap, 1):g}", 5, "number"),
        ],
        solution=f"列式 $0.4x+1.2({cap}-x)\\le 40\\Rightarrow 0.8x\\ge {round(1.2 * cap - 40, 1):g}\\Rightarrow x\\ge {round((1.2 * cap - 40) / 0.8, 2):g}$；全谷电省 $(1.2-0.4)\\times {cap}={round(0.8 * cap, 1):g}$ 元。",
        hints=[
            "提示1（总量拆分）：谷电充 $x$，则峰电充总量减 $x$。",
            "提示2（解不等式）：注意移项合并 $-0.8x$ 时除以负数要变号。",
            "提示3（差价省钱）：每度电差价 0.8 元，乘总电量即最大节费。",
        ],
    )


def _jm05_open_vieta_quad(rng: random.Random) -> dict[str, Any]:
    r1 = rng.choice([2, 3])
    return inn_mp(
        code="JM-05", stage="junior", subject="math", innovation_type="open_ended",
        context_carrier="开放性代数·由根与系数关系反构一元二次方程",
        stem=f"【开放性试题·构造方程】请构造一个关于 $x$ 的一元二次方程 $x^2+px+q=0$（$p,q$ 为整数），使其满足两实根之和为 ${r1 + 1}$，且有两个不相等的正实数根。",
        parts=[
            ("写出你构造的一组 $(p,q)$ 值（例如两根取 1 和 " + str(r1) + "）并验证判别式 $\\Delta>0$。", f"p=-{r1 + 1}, q={r1}（Δ={(r1 - 1)**2}>0）", 5, "text"),
            ("若要求两实根均大于 0 且互不相等，写出参数 $q$ 的全部整数取值范围。", f"0 < q < {(r1 + 1)**2 / 4:g}", 5, "text"),
        ],
        solution=f"由韦达定理 $x_1+x_2=-p={r1 + 1}\\Rightarrow p=-{r1 + 1}$；两正根不等需 $q=x_1 x_2>0$ 且 $\\Delta=p^2-4q>0\\Rightarrow 0<q<{(r1 + 1)**2 / 4:g}$。",
        hints=[
            "提示1（先定两根再反推）：先挑一对不等正整数 $(x_1,x_2)$ 满足和为目标值。",
            "提示2（韦达定理）：$p=-(x_1+x_2)$，$q=x_1 x_2$。",
            "提示3（双约束）：两正根不等必须同时满足 $q>0$ 且 $\\Delta>0$。",
        ],
    )


def _jm06_tech_drone_delivery(rng: random.Random) -> dict[str, Any]:
    dist = rng.choice([12, 18, 24])
    v_slow = rng.choice([4, 6])
    v_fast = 2 * v_slow
    dt = round(dist / v_slow - dist / v_fast, 2)
    return inn_mp(
        code="JM-06", stage="junior", subject="math", innovation_type="tech_context",
        context_carrier="智慧物流·无人配送车与无人机效率分式方程",
        stem=f"【科技情境·智慧物流】某园区配送 ${dist}\\text{{ km}}$ 紧急医疗物资，无人机速度是地面无人车的 $2$ 倍，结果无人机比地面车少用 ${dt:g}\\text{{ h}}$ 抵达。",
        parts=[
            ("设地面无人车速度为 $x\\text{ km/h}$，列出分式方程并解出 $x$（务必检验）。", f"{v_slow}", 5, "number"),
            ("求无人机完成本次配送实际用时多少小时？", f"{round(dist / v_fast, 2):g}", 5, "number"),
        ],
        solution=f"列方程 $\\dfrac{{{dist}}}{{x}}-\\dfrac{{{dist}}}{{2x}}={dt:g}\\Rightarrow \\dfrac{{{dist}}}{{2x}}={dt:g}\\Rightarrow x={v_slow}\\text{{ km/h}}$（经检验为原方程的解）；无人机速度 ${v_fast}\\text{{ km/h}}$，用时 ${round(dist / v_fast, 2):g}\\text{{ h}}$。",
        hints=[
            "提示1（时间差建模）：慢车用时减快车用时等于节省的时间。",
            "提示2（分式方程防扣分）：解完必须写出“经检验 $x$ 是原分式方程的解且符合题意”。",
            "提示3（看清所求）：第(2)问求的是无人机用时，速度是 $2x$。",
        ],
    )


def _jm07_lab_spring_linear(rng: random.Random) -> dict[str, Any]:
    l0 = rng.choice([10, 12])
    k = rng.choice([2, 3])
    return inn_mp(
        code="JM-07", stage="junior", subject="math", innovation_type="lab_innovation",
        context_carrier="数理实践实验·弹簧伸长量数据拟合一次函数",
        stem=f"【数学实践实验·线性拟合】物理与数学跨科实验小组测量轻弹簧长度 $y$（cm）与所挂钩码质量 $x$（kg）的关系：未挂钩码时 $y={l0}\\text{{ cm}}$，挂 $2\\text{{ kg}}$ 钩码时 $y={l0 + 2 * k}\\text{{ cm}}$（弹性限度内 $0\\le x\\le 5$）。",
        parts=[
            ("求 $y$ 关于 $x$ 的一次函数解析式并写出自变量取值范围。", f"y={k}x+{l0} (0≤x≤5)", 5, "text"),
            ("若测得弹簧总长为 " + str(l0 + 4 * k) + " cm，反推所挂物体质量（kg）；若挂 8 kg 能否直接套用该解析式？", "4 kg；不能，超出弹性限度", 5, "text"),
        ],
        solution=f"由待定系数法 $b={l0}$，$k=({l0 + 2 * k}-{l0})/2={k}$，故 $y={k}x+{l0}$（$0\\le x\\le 5$）；代入 $y={l0 + 4 * k}$ 得 $x=4\\text{{ kg}}$；8 kg 超过弹性限度不可线性外推。",
        hints=[
            "提示1（截距意义）：$x=0$ 时的长度即弹簧原长 $b$。",
            "提示2（斜率意义）：每增加 1 kg 伸长的厘米数即斜率 $k$。",
            "提示3（实际定义域）：任何物理拟合模型都有适用范围。",
        ],
    )


def _jm08_cross_pressure_inv(rng: random.Random) -> dict[str, Any]:
    f_val = rng.choice([600, 800, 1200])
    s_val = rng.choice([2, 4])
    return inn_mp(
        code="JM-08", stage="junior", subject="math", innovation_type="cross_discipline",
        context_carrier="数理跨学科·雪地履带防陷与反比例压强模型",
        stem=f"【跨学科综合·压强反比例】极地科考车对水平冰面的总压力 $F={f_val}\\text{{ N}}$ 恒定，压强 $p$（Pa）与着地面积 $S$（$\\text{{m}}^2$）满足反比例函数 $p=\\dfrac{{{f_val}}}{{S}}$。",
        parts=[
            (f"当着地面积 $S={s_val}\\text{{ m}}^2$ 时，求冰面所受压强 $p$（Pa）。", str(f_val // s_val), 4, "number"),
            (f"为保证冰面安全不塌陷，要求压强不超过 ${f_val // 4}\\text{{ Pa}}$，求履带接地面积至少应设计为多少 $\\text{{m}}^2$？", "4", 6, "number"),
        ],
        solution=f"代入 $S={s_val}$ 得 $p={f_val // s_val}\\text{{ Pa}}$；因 $k={f_val}>0$，$S>0$ 时 $p$ 随 $S$ 增大而减小，由 ${f_val}/S\\le {f_val // 4}$ 得 $S\\ge 4\\text{{ m}}^2$。",
        hints=[
            "提示1（直接代值）：压强等于压力除以受力面积。",
            "提示2（反比例单调性）：$k>0$ 时第一象限内图像下降，面积越大压强越小。",
            "提示3（临界值）：令压强取上限值算出面积下限。",
        ],
    )


def _jm10_tech_arch_bridge(rng: random.Random) -> dict[str, Any]:
    span = rng.choice([12, 16])
    half = span // 2
    height = 4
    # y = -height / half^2 * x^2 + height
    # At x = half/2, y = 3/4 * height = 3! Exact integer!
    return inn_mp(
        code="JM-10", stage="junior", subject="math", innovation_type="tech_context",
        context_carrier="桥梁建筑·赵州桥抛物线拱桥通航净高建模",
        stem=f"【科技情境·拱桥通航】某抛物线形拱桥跨度（水面宽）为 ${span}\\text{{ m}}$，拱顶距水面高度为 ${height}\\text{{ m}}$。以拱顶为原点、水平方向为 $x$ 轴建立坐标系（或以水面中点为原点，记水面为 $x$ 轴、拱顶为 $(0,{height})$）。",
        parts=[
            (f"以水面中点为原点、水面为 $x$ 轴，求抛物线的解析式。", f"y=-{height}/{half * half}x²+{height}", 5, "text"),
            (f"一艘宽 ${half}\\text{{ m}}$ 的游船从桥正中央通过，船顶距水面高度为 $2.8\\text{{ m}}$，判断能否安全通过并计算该处拱桥净高（m）。", "能安全通过，该处净高 3 m", 5, "text"),
        ],
        solution=f"过点 $({half},0)$ 与 $(0,{height})$，得 $a=-{height}/{half * half}$；船宽 ${half}\\text{{ m}}$ 时船边缘在 $x=\\pm {half // 2}$，代入得 $y=-{height}\\times (1/4)+{height}=3\\text{{ m}}>2.8\\text{{ m}}$，可安全通过。",
        hints=[
            "提示1（顶点式建系）：顶点在 $(0,h)$ 时解析式最简：$y=ax^2+h$。",
            "提示2（对称半宽）：船宽 $W$ 从中央过，边缘横坐标是 $\\pm W/2$（不是 $\\pm W$）。",
            "提示3（比净高）：将半宽代入求高度与船高比较。",
        ],
    )


def _jm11_open_congruent_add(rng: random.Random) -> dict[str, Any]:
    side = rng.choice([5, 6, 8])
    return inn_mp(
        code="JM-11", stage="junior", subject="math", innovation_type="open_ended",
        context_carrier="开放性几何证明·全等三角形条件自主补全",
        stem=f"【开放性试题·补全全等条件】如图在 $\\triangle ABC$ 与 $\\triangle DEF$ 中，已知 $AB=DE={side}$，$\\angle B=\\angle E=60^\\circ$。",
        parts=[
            ("请仅补充一个边或角条件，使 $\\triangle ABC\\cong\\triangle DEF$，并注明所用的判定定理（如 SAS/ASA/AAS 任写一种）。", "BC=EF（SAS），或 ∠A=∠D（ASA），或 ∠C=∠F（AAS）", 5, "text"),
            ("说明为何不能补充 $AC=DF$ 作为充分条件来判定全等。", "SSA（边边角）不能判定两个一般三角形全等", 5, "text"),
        ],
        solution="补 $BC=EF$ 用 SAS，补 $\\angle A=\\angle D$ 用 ASA，补 $\\angle C=\\angle F$ 用 AAS；而 $AC=DF$ 构成 SSA 存在两解反例，不能判定全等。",
        hints=[
            "提示1（已有要素）：已有一组边和其邻角相等。",
            "提示2（查五大定理）：SAS 需补另一夹边；ASA/AAS 需补任意另一角。",
            "提示3（避坑 SSA）：切勿选对边 $AC=DF$。",
        ],
    )


def _jm12_lab_pythagoras_ladder(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JM-12", stage="junior", subject="math", innovation_type="lab_innovation",
        context_carrier="消防救援数学实践·云梯滑移勾股定理测算",
        stem="【数学实践实验·消防云梯】一架长 $10\\text{ m}$ 的消防云梯斜靠在竖直墙面上，初始梯底距墙脚 $6\\text{ m}$。",
        parts=[
            ("求初始状态梯顶离地面的高度（m）。", "8", 4, "number"),
            ("若梯顶沿墙下滑 $2\\text{ m}$，求梯底沿地面向外滑出的距离（m，判断梯底滑动距离是否等于梯顶下滑距离）。", "2 m（相等，由 6 m 滑至 8 m）", 6, "text"),
        ],
        solution="初始高 $\\sqrt{10^2-6^2}=8\\text{ m}$；下滑 2 m 后高为 6 m，此时底距 $\\sqrt{10^2-6^2}=8\\text{ m}$，向外滑出 $8-6=2\\text{ m}$（恰好形成 6-8-10 对称勾股数）。",
        hints=[
            "提示1（斜边不变）：云梯长度 10 m 始终是直角三角形斜边。",
            "提示2（熟记勾股数）：6-8-10 是 3-4-5 的两倍。",
            "提示3（求滑出差）：新底距减去旧底距才是滑出距离。",
        ],
    )


def _jm13_open_quad_diag(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JM-13", stage="junior", subject="math", innovation_type="open_ended",
        context_carrier="开放性几何·平行四边形升级为正方形的条件组合",
        stem="【开放性试题·四边形升级】已知四边形 $ABCD$ 是平行四边形，其对角线 $AC$ 与 $BD$ 相交于点 $O$。",
        parts=[
            ("仅添加一个条件使 $ABCD$ 成为矩形（写出 1 个即可），再另添加一个条件使其升级为正方形。", "加 AC=BD（或 ∠ABC=90°）变矩形；再加 AC⊥BD（或 AB=BC）变正方形", 6, "text"),
            ("若仅知 $AC=BD$ 且 $AC\\perp BD$，能否判定任意四边形一定是正方形？说明还缺什么前提。", "不能，还缺对角线互相平分（即平行四边形前提）", 4, "text"),
        ],
        solution="平行四边形 + 矩形特征 + 菱形特征 = 正方形；任意四边形对角线相等且垂直可能是风筝形而非正方形，必须先满足对角线互相平分。",
        hints=[
            "提示1（双重基因）：正方形 = 矩形 + 菱形。",
            "提示2（对角线视角）：互相平分→平行四边形，相等→矩形，垂直→菱形。",
            "提示3（反例检验）：把垂直且等长的两线段错开交点即可构造非正方形反例。",
        ],
    )


def _jm14_lab_mirror_height(rng: random.Random) -> dict[str, Any]:
    eye = 1.6
    d1 = rng.choice([2.0, 2.5])
    d2 = d1 * 5
    h_flag = round(eye * d2 / d1, 1)
    return inn_mp(
        code="JM-14", stage="junior", subject="math", innovation_type="lab_innovation",
        context_carrier="户外综合实践·平面镜反射与相似三角形测旗杆高",
        stem=f"【数学实践实验·测旗杆】实践小组在操场放置一块水平平面镜 $M$，小亮站在距镜面 ${d1:g}\\text{{ m}}$ 处（眼睛距地面 ${eye}\\text{{ m}}$）恰在镜中看到旗杆顶端，测得镜面距旗杆底部 ${d2:g}\\text{{ m}}$。",
        parts=[
            ("依据光学反射定律说明构成的两个直角三角形为何相似，并计算旗杆高度（m）。", f"{h_flag:g}", 6, "number"),
            ("指出该测量方法相比“标杆影子法”在阴天时的一条优势。", "不依赖太阳光照与影长，阴天室内外均可测量", 4, "text"),
        ],
        solution=f"入射角等于反射角得两锐角相等，配对直角由 AA 相似得 $\\dfrac{{H}}{{{eye}}}=\\dfrac{{{d2:g}}}{{{d1:g}}}=5\\Rightarrow H={h_flag:g}\\text{{ m}}$。",
        hints=[
            "提示1（理数融合）：反射角等于入射角 $\\Rightarrow$ 与水平镜面的夹角也相等。",
            "提示2（对应边成比例）：旗杆高对人眼高，旗杆距镜对人距镜。",
            "提示3（实践评价）：思考影子法在无阳光时无法实施的局限。",
        ],
    )


def _jm16_cross_genetics_tree(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JM-16", stage="junior", subject="math", innovation_type="cross_discipline",
        context_carrier="数生跨学科·树状图计算单基因显隐性遗传概率",
        stem="【跨学科综合·树状图与遗传】生物性状由等位基因 $A,a$ 控制（$A$ 显性）。双亲基因型均为 $Aa$，各以等概率传递 $A$ 或 $a$ 给子代。",
        parts=[
            ("用列表法或树状图写出子代全部 4 种等可能基因型结果，并求子代表现显性性状的概率。", "AA、Aa、aA、aa；显性概率 3/4", 5, "text"),
            ("若该双亲连续生育两个孩子（相互独立），求两个孩子均为隐性性状（aa）的概率。", "1/16", 5, "text"),
        ],
        solution="等可能结果共 4 种，含显性基因 $A$ 的占 3 种故为 $3/4$；单胎为 $aa$ 概率 $1/4$，两胎独立均为 $aa$ 概率 $(1/4)^2=1/16$。",
        hints=[
            "提示1（列 2×2 棋盘）：父方 $A,a$ 为行，母方 $A,a$ 为列，共 4 格。",
            "提示2（合并表型）：$AA$ 与 $Aa$ 均表现显性，占 3/4。",
            "提示3（独立事件）：两胎互不影响，概率直接相乘。",
        ],
    )


def _jm27_tech_station_min_dist(rng: random.Random) -> dict[str, Any]:
    d = rng.choice([6, 8])
    return inn_mp(
        code="JM-27", stage="junior", subject="math", innovation_type="tech_context",
        context_carrier="市政规划·“将军饮马”对称点法选最优充电站",
        stem=f"【科技情境·市政选址】一条笔直公路 $l$ 同侧有两个社区 $A,B$，到公路的垂足间距为 ${d}\\text{{ km}}$，$A$ 距公路 $2\\text{{ km}}$，$B$ 距公路 $4\\text{{ km}}$（当 $d=8$ 时两垂足距 8 km，选点 $P$ 在公路上建充电站使 $PA+PB$ 最短）。",
        parts=[
            ("简述用轴对称作图确定最优站址 $P$ 的方法。", "作 A 关于公路 l 的对称点 A'，连接 A'B 交公路 l 于点 P", 4, "text"),
            (f"计算最短路径之和 $PA+PB$ 的值（km）。", f"{10 if d == 8 else '6√2'}", 6, "text"),
        ],
        solution=f"对称转化后直角边分别为水平距 ${d}$ 与竖直距 $2+4=6$，由勾股定理 $|A'B|=\\sqrt{{{d}^2+6^2}}={'10' if d == 8 else '6\\sqrt{2}'}\\text{{ km}}$。",
        hints=[
            "提示1（化折为直）：作其中一点关于直线的对称点，使折线变线段。",
            "提示2（构造直角三角形）：水平距离不变，竖直高度为两点到直线距离之和。",
            "提示3（勾股求解）：$6^2+8^2=10^2$，$6^2+6^2=72$。",
        ],
    )


def _jm36_new_def_move_point(rng: random.Random) -> dict[str, Any]:
    v = rng.choice([1, 2])
    return inn_mp(
        code="JM-36", stage="junior", subject="math", innovation_type="new_definition",
        context_carrier="新中考动点压轴·矩形边上巡检机器人面积函数",
        stem=f"【新中考压轴·动点建模】矩形场馆 $ABCD$ 中 $AB=6\\text{{ m}},BC=8\\text{{ m}}$，巡检机器人 $P$ 从 $A$ 出发沿折线 $A\\to B\\to C$ 以 ${v}\\text{{ m/s}}$ 匀速运动，记运动时间为 $t\\text{{ s}}$。",
        parts=[
            (f"当 $P$ 在 $AB$ 段运动时，写出 $\\triangle APD$ 的面积 $S$ 关于 $t$ 的函数关系式及 $t$ 的范围。", f"S={4 * v}t (0<t≤{6 // v})", 5, "text"),
            (f"当 $P$ 运动到 $BC$ 段时，判断 $\\triangle APD$ 的面积是否随时间变化并求出该面积（$\\text{{m}}^2$）。", "不变，恒为 24 m²", 5, "text"),
        ],
        solution=f"$AB$ 段底 $AD=8$、高 $AP={v}t$，故 $S=\\frac{{1}}{{2}}\\times 8\\times {v}t={4 * v}t$；$BC$ 段 $P$ 到 $AD$ 距离恒为 $AB=6$，故面积恒为 $\\frac{{1}}{{2}}\\times 8\\times 6=24\\text{{ m}}^2$。",
        hints=[
            "提示1（分段划界）：先算出到达拐点 $B$ 的临界时刻 $t=6/v$。",
            "提示2（找定底）：以 $AD=8$ 为底边，$P$ 到 $AD$ 的垂线段就是高。",
            "提示3（等底等高）：$BC\\parallel AD$，动点在 $BC$ 上时高恒定。",
        ],
    )


def _jm15_cross_gear_arc(rng: random.Random) -> dict[str, Any]:
    r = rng.choice([6, 12])
    return inn_mp(
        code="JM-15", stage="junior", subject="math", innovation_type="cross_discipline",
        context_carrier="机械工程跨学科·圆弧齿盘转动弧长与扫过面积",
        stem=f"【跨学科综合·机械弧长】某精密分度转盘半径 $R={r}\\text{{ cm}}$，机器人驱动转盘绕圆心匀速转过 $120^\\circ$ 圆心角。",
        parts=[
            ("求转盘边缘标记点走过的弧长 $l$（结果保留 $\\pi$，单位 cm）。", f"{2 * r // 3}π", 5, "text"),
            ("求转盘上该半径扫过的扇形面积 $S$（结果保留 $\\pi$，单位 $\\text{cm}^2$）。", f"{r * r // 3}π", 5, "text"),
        ],
        solution=f"$120^\\circ$ 占整圆 $1/3$，弧长 $l=\\dfrac{{120}}{{360}}\\times 2\\pi\\times {r}={2 * r // 3}\\pi\\text{{ cm}}$；扇形面积 $S=\\dfrac{{1}}{{3}}\\pi\\times {r}^2={r * r // 3}\\pi\\text{{ cm}}^2$。",
        hints=[
            "提示1（占比直算）：$120^\\circ/360^\\circ = 1/3$，周长和面积都直接乘 $1/3$。",
            "提示2（校验公式）：可用 $S=\\frac{1}{2}lR$ 二次交叉验算。",
            "提示3（保留 π）：按题目要求保留 $\\pi$，勿擅自取 3.14。",
        ],
    )


MATH_EXTRA_GENERATORS: list[tuple[str, str, str, str, Any]] = [
    # Senior Math (+25)
    ("senior", "math", "SM-02", "tech_context", _sm02_tech_warehouse),
    ("senior", "math", "SM-03", "new_definition", _sm03_new_def_period_sym),
    ("senior", "math", "SM-04", "cross_discipline", _sm04_cross_db_ph),
    ("senior", "math", "SM-07", "tech_context", _sm07_tech_tidal_wave),
    ("senior", "math", "SM-09", "new_definition", _sm09_new_def_cosine_sim),
    ("senior", "math", "SM-10", "tech_context", _sm10_tech_compound_carbon),
    ("senior", "math", "SM-12", "lab_innovation", _sm12_lab_folding_prism),
    ("senior", "math", "SM-13", "tech_context", _sm13_tech_drone_sensor),
    ("senior", "math", "SM-15", "tech_context", _sm15_tech_telescope_ellipse),
    ("senior", "math", "SM-16", "open_ended", _sm16_open_conic_chord),
    ("senior", "math", "SM-18", "lab_innovation", _sm18_lab_ab_test),
    ("senior", "math", "SM-22", "cross_discipline", _sm22_cross_ac_phase),
    ("senior", "math", "SM-25", "new_definition", _sm25_new_def_complex_rot),
    ("senior", "math", "SM-27", "tech_context", _sm27_tech_satellite_redundancy),
    ("senior", "math", "SM-28", "lab_innovation", _sm28_lab_cube_section),
    ("senior", "math", "SM-30", "open_ended", _sm30_open_circle_tangent),
    ("senior", "math", "SM-31", "cross_discipline", _sm31_cross_kepler_ellipse),
    ("senior", "math", "SM-32", "tech_context", _sm32_tech_loran_hyperbola),
    ("senior", "math", "SM-33", "tech_context", _sm33_tech_fast_parabola),
    ("senior", "math", "SM-35", "new_definition", _sm35_new_def_telescope_bound),
    ("senior", "math", "SM-36", "new_definition", _sm36_new_def_tangent_ineq),
    ("senior", "math", "SM-37", "tech_context", _sm37_tech_passwd_combo),
    ("senior", "math", "SM-38", "cross_discipline", _sm38_cross_bayes_med),
    ("senior", "math", "SM-39", "tech_context", _sm39_tech_quality_3sigma),
    ("senior", "math", "SM-40", "new_definition", _sm40_new_def_q19_subset_sum),
    # Junior Math (+15)
    ("junior", "math", "JM-02", "new_definition", _jm02_new_def_diff_sq),
    ("junior", "math", "JM-04", "tech_context", _jm04_tech_ev_charging),
    ("junior", "math", "JM-05", "open_ended", _jm05_open_vieta_quad),
    ("junior", "math", "JM-06", "tech_context", _jm06_tech_drone_delivery),
    ("junior", "math", "JM-07", "lab_innovation", _jm07_lab_spring_linear),
    ("junior", "math", "JM-08", "cross_discipline", _jm08_cross_pressure_inv),
    ("junior", "math", "JM-10", "tech_context", _jm10_tech_arch_bridge),
    ("junior", "math", "JM-11", "open_ended", _jm11_open_congruent_add),
    ("junior", "math", "JM-12", "lab_innovation", _jm12_lab_pythagoras_ladder),
    ("junior", "math", "JM-13", "open_ended", _jm13_open_quad_diag),
    ("junior", "math", "JM-14", "lab_innovation", _jm14_lab_mirror_height),
    ("junior", "math", "JM-15", "cross_discipline", _jm15_cross_gear_arc),
    ("junior", "math", "JM-16", "cross_discipline", _jm16_cross_genetics_tree),
    ("junior", "math", "JM-27", "tech_context", _jm27_tech_station_min_dist),
    ("junior", "math", "JM-36", "new_definition", _jm36_new_def_move_point),
]
