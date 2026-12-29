"""高中物理 34 节点 · 中档 + 压轴模板 + 34 套真多选 + 12 个实验多空题 + 临界/场组合压轴多小问。"""

from __future__ import annotations

import random

from .common import mc, mb, mk, mp, pair, sq

G = 10


def _fig(fig_type: str, **params):
    return {"type": fig_type, "params": params, "strict_match": True}


# ---------------- SP-01 匀变速直线运动与 v-t 图像 ----------------
def _sp01_area(rng: random.Random):
    v0, a, t = rng.randint(2, 7), rng.choice([2, 4, 6]), rng.randint(2, 5)
    v = v0 + a * t
    x = (v0 + v) * t // 2
    return mk(
        f"小车做匀加速直线运动，速度从 {v0} m/s 均匀增至 {v} m/s，历时 {t} s。"
        "根据图中速度与时间的关系，求这段时间内小车的位移大小。",
        x,
        f"速度始终为正，图线与时间轴之间的梯形面积等于位移。平均速度为 ({v0}+{v})/2 = {(v0+v)//2} m/s，"
        f"所以位移为 {(v0+v)//2} × {t} = {x} m。",
        [v0 * t, v * t, (v0 + v) * t],
        unit="m",
        fig=_fig("vt_graph", v0=v0, a=a, t=t, mode="accel", read_area=True),
    )


def _sp01_m(rng: random.Random):
    v0, a, t = rng.choice([2, 4, 6]), rng.choice([2, 4]), 4
    x = v0 * t + a * t * t // 2
    return mk(
        f"一辆汽车以初速度 $v_0={v0}\\text{{ m/s}}$ 做匀加速直线运动，加速度 $a={a}\\text{{ m/s}}^2$，求前 $t={t}\\text{{ s}}$ 内的位移 $x$。",
        x,
        f"$x=v_0t+\\dfrac12at^2={v0}\\times {t}+\\dfrac12\\times {a}\\times {t}^2={x}\\text{{ m}}$。",
        [v0 * t, a * t * t // 2, x - v0],
        unit="m",
        fig=_fig("vt_graph", v0=v0, a=a, t=t, mode="accel"),
    )


def _sp01_h(rng: random.Random):
    a, t_stop = rng.choice([2, 4, 5]), rng.choice([3, 4])
    v0 = a * t_stop
    t_q = t_stop + rng.randint(1, 2)
    x = v0 * t_stop / 2
    x = int(x) if x.is_integer() else x
    return mk(
        f"汽车以 $v_0={v0}\\text{{ m/s}}$ 行驶，紧急刹车加速度大小为 $a={a}\\text{{ m/s}}^2$，求刹车后 $t={t_q}\\text{{ s}}$ 内滑行的总位移。",
        x,
        f"停车时间 $t_0=\\dfrac{{v_0}}{{a}}={t_stop}\\text{{ s}}<{t_q}\\text{{ s}}$，车已停止；位移 $x=\\dfrac{{v_0^2}}{{2a}}={x}\\text{{ m}}$。",
        [v0 * t_q - a * t_q * t_q // 2, v0 * t_stop, x + a * t_stop],
        unit="m",
        fig=_fig("vt_graph", v0=v0, a=a, t_code=t_stop, mode="decel"),
    )


def _sp01_mc(rng: random.Random):
    return mc(
        "关于匀变速直线运动的 $v\\text{-}t$ 图像，下列说法正确的有（　　）",
        [
            "图线的斜率表示加速度",
            "图线与时间轴围成的面积表示位移",
            "匀速直线运动的 $v\\text{-}t$ 图线是一条倾斜直线",
            "加速度为负值时，物体速度一定减小",
        ],
        "AB",
        "v-t 图斜率即加速度、面积即位移，A、B 正确；匀速运动图线为水平直线，C 错；加速度为负但速度也为负时速度增大，D 错。",
    )


def _sp01_exp(rng: random.Random):
    return mb(
        "某同学用打点计时器研究小车做匀变速直线运动，得到一条点迹清晰的纸带。已知打点周期 $T=0.02\\text{ s}$，每 5 个计时点取一个计数点，测得相邻计数点间距依次为 $x_1=4.00\\text{ cm}$、$x_2=5.20\\text{ cm}$、$x_3=6.40\\text{ cm}$。",
        [
            sq("相邻计数点间的时间间隔 $T'=$？(s)", "0.1", 2, "number"),
            sq("打第 2 个计数点时小车的瞬时速度 $v_2$（由 $x_1,x_2$ 算）(m/s)", "0.46", 3, "number"),
            sq("小车的加速度 $a$（用逐差法 $a=\\dfrac{x_3-x_1}{2T'^2}$）(m/s²)", "1.2", 3, "number"),
        ],
        "T'=5×0.02=0.1 s；v₂=(x₁+x₂)/(2T')=0.46 m/s；a=(6.40-4.00)×10⁻²/(2×0.01)=1.2 m/s²。",
        tags=["科学探究"],
    )


# ---------------- SP-02 受力分析、正交分解与动态平衡 ----------------
def _sp02_m(rng: random.Random):
    m = rng.choice([2, 4, 5])
    angle = rng.choice([37, 53])
    f = round(m * G * (0.6 if angle == 37 else 0.8), 1)
    f_int = int(f) if float(f).is_integer() else f
    return mk(
        f"质量为 $m={m}\\text{{ kg}}$ 的物块静止在倾角为 ${angle}^\\circ$ 的斜面上（$g=10\\text{{ m/s}}^2$），求斜面对物块的摩擦力大小。",
        f_int,
        f"沿斜面方向平衡：$f=mg\\sin{angle}^\\circ={m}\\times 10\\times {0.6 if angle == 37 else 0.8:g}={f_int}\\text{{ N}}$。",
        [m * G * (0.8 if angle == 37 else 0.6), m * G, int(f_int) + 2],
        unit="N",
        fig=_fig("force_incline", angle=angle, mass=m),
    )


def _sp02_h(rng: random.Random):
    m = rng.choice([2, 4])
    F = rng.choice([10, 15])
    ans = round(m * G * 0.8 + F * 0.6, 1)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"质量为 $m={m}\\text{{ kg}}$ 的物块静止在倾角 $37^\\circ$ 的斜面上，用水平推力 $F={F}\\text{{ N}}$ 压向斜面一侧（$g=10\\text{{ m/s}}^2$），求斜面对物块的支持力大小。",
        ans,
        f"垂直斜面方向：$N=mg\\cos37^\\circ+F\\sin37^\\circ={m}\\times10\\times0.8+{F}\\times0.6={ans}\\text{{ N}}$。",
        [m * G * 0.8, F * 0.8, ans + 4],
        unit="N",
        fig=_fig("force_incline", angle=37, mass=m, F_horizontal=F),
    )


def _sp02_mc(rng: random.Random):
    return mc(
        "关于受力分析与共点力平衡，下列说法正确的有（　　）",
        [
            "物体受三个共点力平衡时，任意两个力的合力与第三个力等大反向",
            "正交分解时应使尽可能多的力落在坐标轴上",
            "静摩擦力的方向一定与物体运动方向相反",
            "物体做匀速直线运动时，所受合外力一定为零",
        ],
        "ABD",
        "三力平衡时两力合力与第三力平衡，A 对；正交分解原则 B 对；静摩擦力方向可与运动方向相同（如传送带带动物体），C 错；匀速直线运动合力为零，D 对。",
    )


# ---------------- SP-03 牛顿第二定律与连接体 ----------------
def _sp03_m(rng: random.Random):
    m, mu10, F, a = rng.choice([(2, 2, 16, 6), (4, 2, 32, 6), (2, 3, 16, 5), (5, 2, 30, 4)])
    mu = mu10 / 10
    return mk(
        f"质量为 $m={m}\\text{{ kg}}$ 的物体在水平面上受水平拉力 $F={F}\\text{{ N}}$，动摩擦因数 $\\mu={mu}$（$g=10\\text{{ m/s}}^2$），求物体的加速度。",
        a,
        f"$F-\\mu mg={F}-{mu}\\times {m}\\times 10={F - int(mu * m * 10)}\\text{{ N}}$，$a=\\dfrac{{F_合}}{{m}}={a}\\text{{ m/s}}^2$。",
        [a + 1, a - 1, F // m],
        unit="m/s^2",
        fig=_fig("block_pull", mass=m, F=F, mu=mu),
    )


def _sp03_h(rng: random.Random):
    m1, m2 = rng.choice([(2, 3), (1, 3), (3, 2), (2, 4)])
    k = rng.choice([2, 3])
    F = (m1 + m2) * k
    T = m1 * k
    return mk(
        f"光滑水平面上，质量 $m_1={m1}\\text{{ kg}}$ 与 $m_2={m2}\\text{{ kg}}$ 的两物块用轻绳相连，用水平拉力 $F={F}\\text{{ N}}$ 拉物块 $m_2$，求轻绳张力 $T$。",
        T,
        f"整体：$a=\\dfrac{{F}}{{m_1+m_2}}={k}\\text{{ m/s}}^2$；隔离 $m_1$：$T=m_1a={T}\\text{{ N}}$。",
        [m2 * k, F // 2, T + 2],
        unit="N",
        fig=_fig("blocks_connected", m1=m1, m2=m2, F=F),
    )


def _sp03_mc(rng: random.Random):
    return mc(
        "关于牛顿运动定律，下列说法正确的有（　　）",
        [
            "物体的加速度方向一定与所受合外力方向相同",
            "物体的质量越大，惯性越小",
            "超重时物体的重力变大了",
            "作用力与反作用力总是大小相等、方向相反",
        ],
        "AD",
        "牛二定律中 a 与 F合 同向，A 对；质量是惯性唯一量度，质量越大惯性越大，B 错；超重时重力不变、视重变大，C 错；牛三定律 D 对。",
    )


def _sp03_exp(rng: random.Random):
    return mb(
        "在“探究加速度与力、质量的关系”实验中，用打点计时器（每 5 个点取一个计数点，$T'=0.1\\text{ s}$）得到纸带，相邻计数点间距依次为 $x_1=3.20\\text{ cm}$、$x_2=4.00\\text{ cm}$、$x_3=4.80\\text{ cm}$。",
        [
            sq("小车的加速度 $a=\\dfrac{x_3-x_1}{2T'^2}=$？(m/s²)", "0.8", 3, "number"),
            sq("本实验保持小车质量不变、改变拉力 $F$ 探究 $a$ 与 $F$ 的关系，采用的科学方法是____", "控制变量法", 2, "text"),
            sq("为使细绳拉力近似等于砂桶总重力，应让砂桶质量远____小车质量（大于/小于）", "小于", 2, "text"),
        ],
        "a=(4.80-3.20)×10⁻²/(2×0.1²)=0.8 m/s²；实验用控制变量法；需满足 m砂≪M车。",
        tags=["科学探究"],
    )


# ---------------- SP-04 运动的合成与分解及平抛运动 ----------------
def _sp04_m(rng: random.Random):
    v0, h = rng.choice([(5, 20), (10, 20), (15, 45), (10, 45)])
    t = int((2 * h / G) ** 0.5)
    x = v0 * t
    return mk(
        f"小球以 $v_0={v0}\\text{{ m/s}}$ 的水平速度抛出，从高 $h={h}\\text{{ m}}$ 处平抛落地（不计阻力，$g=10\\text{{ m/s}}^2$），求水平位移大小。",
        x,
        f"$t=\\sqrt{{\\dfrac{{2h}}{{g}}}}=\\sqrt{{\\dfrac{{2\\times {h}}}{{10}}}}={t}\\text{{ s}}$，$x=v_0t={v0}\\times {t}={x}\\text{{ m}}$。",
        [x + v0, v0 * t * 2, v0 * t - v0],
        unit="m",
        fig=_fig("projectile", v0=v0, h=h),
    )


def _sp04_h(rng: random.Random):
    v0 = rng.choice([4, 8])
    t = round(2 * v0 * 0.75 / G, 2)
    return mk(
        f"从倾角 $37^\\circ$ 的斜面顶端以 $v_0={v0}\\text{{ m/s}}$ 水平抛出一小球，小球恰好落在斜面上。求飞行时间 $t$（$g=10\\text{{ m/s}}^2,\\tan37^\\circ=0.75$）。",
        t,
        f"落到斜面：$\\tan37^\\circ=\\dfrac{{\\frac12gt^2}}{{v_0t}}=\\dfrac{{gt}}{{2v_0}}$，故 $t=\\dfrac{{2v_0\\tan37^\\circ}}{{g}}={t}\\text{{ s}}$。",
        [round(t / 2, 2), round(v0 / G, 2), round(t * 1.5, 2)],
        unit="s",
        fig=_fig("projectile", v0=v0, incline=37),
    )


def _sp04_mc(rng: random.Random):
    return mc(
        "关于平抛运动，下列说法正确的有（　　）",
        [
            "平抛运动是匀变速曲线运动",
            "平抛运动的初速度越大，落地时间越长",
            "平抛运动的水平位移由初速度和抛出高度共同决定",
            "平抛运动过程中速度方向时刻改变，但加速度不变",
        ],
        "ACD",
        "平抛只受重力，加速度恒为 g，是匀变速曲线运动，A 对、D 对；落地时间只由高度决定，B 错；水平位移 x=v₀√(2h/g)，C 对。",
    )


def _sp04_exp(rng: random.Random):
    return mb(
        "某同学用如图装置研究平抛运动，斜槽末端水平，频闪光源闪光周期 $T=0.1\\text{ s}$，测得小球从斜槽末端抛出后在相邻闪光时刻的水平位移均为 $x=0.20\\text{ m}$，竖直高度差依次为 $y_1=0.05\\text{ m}$、$y_2=0.15\\text{ m}$（$g=10\\text{ m/s}^2$）。",
        [
            sq("小球水平初速度 $v_0$ 为多少？(m/s)", "2", 2, "number"),
            sq("由竖直方向 $\\Delta y=gT^2$ 验证的 $g$ 值是多少？(m/s²)", "10", 2, "number"),
            sq("斜槽末端是否必须保持水平？为保证小球做平抛运动，末端切线应沿____方向", "水平", 2, "text"),
        ],
        "v₀=x/T=2 m/s；Δy=y₂-y₁=0.10 m=gT² ⇒ g=10 m/s²；末端切线必须水平。",
        tags=["科学探究"],
    )


# ---------------- SP-05 向心力与竖直面圆周临界 ----------------
def _sp05_m(rng: random.Random):
    R, v, m = rng.choice([(1, 4, 1), (1, 5, 2), (2, 6, 1), (2, 8, 2)])
    ans = m * (v * v // R - G)
    return mk(
        f"质量 $m={m}\\text{{ kg}}$ 的小球在竖直光滑圆轨道内侧最高点以速度 $v={v}\\text{{ m/s}}$ 通过，轨道半径 $R={R}\\text{{ m}}$（$g=10\\text{{ m/s}}^2$），求轨道对小球压力大小。",
        ans,
        f"在最高点：$mg+N=m\\dfrac{{v^2}}{{R}}$，$N=m\\left(\\dfrac{{v^2}}{{R}}-g\\right)={ans}\\text{{ N}}$。",
        [m * G, ans + m, m * v * v // R],
        unit="N",
        fig=_fig("circular_motion", R=R, v=v, m=m),
    )


def _sp05_h(rng: random.Random):
    m = rng.choice([0.5, 1, 2])
    ans = 6 * m * G
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"质量 $m={m:g}\\text{{ kg}}$ 的小球系在轻绳一端，在竖直平面内做圆周运动，小球恰好能通过最高点（$g=10\\text{{ m/s}}^2$）。求小球运动到最低点时绳的拉力大小。",
        ans,
        "恰好过最高点 $v_1=\\sqrt{gR}$；由机械能守恒 $v_2^2=v_1^2+4gR=5gR$；最低点 $T-mg=m\\dfrac{v_2^2}{R}$，得 $T=6mg=" + f"{ans}" + "\\text{ N}$。",
        [5 * m * G, 4 * m * G, ans + 10],
        unit="N",
        fig=_fig("circular_motion", model="rope", mass=m),
    )


def _sp05_mc(rng: random.Random):
    return mc(
        "关于圆周运动，下列说法正确的有（　　）",
        [
            "匀速圆周运动是匀变速曲线运动",
            "向心力只改变速度方向，不改变速度大小",
            "竖直面内轻绳模型最高点的最小速度为 $\\sqrt{gR}$",
            "做圆周运动的物体所受合力一定指向圆心",
        ],
        "BC",
        "匀速圆周加速度方向时刻改变，不是匀变速，A 错；向心力垂直速度只改方向，B 对；轻绳最高点临界 mg=mv²/R 得 v=√(gR)，C 对；变速圆周运动合力不指向圆心，D 错。",
    )


# ---------------- SP-06 天体运动、卫星变轨与宇宙速度 ----------------
def _sp06_m(rng: random.Random):
    a = rng.choice([2, 3])
    k = rng.choice([2, 3, 4])
    b = k * a * a
    return mk(
        f"某行星的半径是地球的 ${a}$ 倍，质量是地球的 ${b}$ 倍。不计自转，该行星表面重力加速度是地球表面重力加速度的多少倍？",
        k,
        f"$g=\\dfrac{{GM}}{{R^2}}$，故 $\\dfrac{{g'}}{{g}}=\\dfrac{{b}}{{{a}^2}}=\\dfrac{{{b}}}{{{a * a}}}={k}$。",
        [b, a, k + 1],
    )


def _sp06_h(rng: random.Random):
    n = rng.choice([2, 3])
    return mk(
        f"某卫星沿圆轨道绕地球运行，若轨道半径变为原来的 ${n * n}$ 倍，其线速度变为原来的多少倍？",
        f"1/{n}",
        f"$v=\\sqrt{{\\dfrac{{GM}}{{r}}}}$，半径变为 ${n * n}$ 倍时 $v'=\\dfrac{{v}}{{\\sqrt{{{n * n}}}}}=\\dfrac{{v}}{{{n}}}$。",
        [f"{n}", f"1/{n * n}", f"{n * n}"],
    )


def _sp06_mc(rng: random.Random):
    return mc(
        "关于人造卫星与宇宙速度，下列说法正确的有（　　）",
        [
            "第一宇宙速度约为 $7.9\\text{ km/s}$",
            "卫星的轨道半径越大，周期越大",
            "地球同步卫星可以定点在北京上空",
            "卫星在椭圆轨道上近地点速度大于远地点速度",
        ],
        "ABD",
        "第一宇宙速度 7.9 km/s，A 对；由 T=2π√(r³/GM) 半径越大周期越大，B 对；同步卫星必须在赤道上空，C 错；近地点速度大于远地点，D 对。",
    )


# ---------------- SP-07 动能定理与机械能守恒 ----------------
def _sp07_m(rng: random.Random):
    h = rng.choice([5, 20, 45])
    v = int((2 * G * h) ** 0.5)
    return mk(
        f"小球从高 $h={h}\\text{{ m}}$ 的光滑斜面顶端由静止滑下（$g=10\\text{{ m/s}}^2$），求滑到底端时的速度大小。",
        v,
        f"由机械能守恒 $mgh=\\dfrac12mv^2$，得 $v=\\sqrt{{2gh}}={v}\\text{{ m/s}}$。",
        [v // 2, v + 5, h],
        unit="m/s",
        figure_spec={"type": "force_incline", "params": {"height": h, "smooth": True}, "strict_match": True},
    )


def _sp07_h(rng: random.Random):
    v0, mu = rng.choice([(10, 0.2), (10, 0.25), (8, 0.2), (20, 0.2)])
    ans = round(v0 * v0 / (2 * mu * G), 1)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"物体以 $v_0={v0}\\text{{ m/s}}$ 的初速度在粗糙水平面上滑行，动摩擦因数 $\\mu={mu}$（$g=10\\text{{ m/s}}^2$），求滑行的最大距离。",
        ans,
        f"由动能定理 $-\\mu mg x=0-\\dfrac12mv_0^2$，得 $x=\\dfrac{{v_0^2}}{{2\\mu g}}={ans}\\text{{ m}}$。",
        [ans + 5, ans // 2, ans * 2],
        unit="m",
    )


def _sp07_mc(rng: random.Random):
    return mc(
        "关于功与能，下列说法正确的有（　　）",
        [
            "合外力对物体做正功，物体动能一定增加",
            "做匀速圆周运动的物体机械能一定守恒",
            "只有重力做功时，物体的机械能守恒",
            "摩擦力对物体一定做负功",
        ],
        "AC",
        "动能定理：合外力做正功动能增加，A 对；匀速圆周运动中势能可能变化（如竖直面），机械能不一定守恒，B 错；只有重力做功机械能守恒，C 对；摩擦力也可做正功（传送带），D 错。",
    )


def _sp07_exp(rng: random.Random):
    return mb(
        "验证机械能守恒定律实验：打点计时器打出纸带，取连续三段点 O、A、B、C，测得 OA=12.00 cm、AB=19.00 cm、AC=40.00 cm，相邻计数点时间间隔 T=0.04 s，重物质量 m=0.20 kg（g=9.8 m/s²，结果保留两位有效数字）。",
        [
            sq("打 B 点时重物的瞬时速度 $v_B$（由 AC 段求）(m/s)", "5.0", 3, "number"),
            sq("从 O 到 B 重力势能减少量 $\\Delta E_p$（J）", "0.23", 3, "number"),
            sq("若实验得到 $\\Delta E_p$ 略大于 $\\Delta E_k$，主要原因是存在____阻力", "空气/摩擦", 2, "text"),
        ],
        "v_B=AC/(2T)=0.40/(0.08)=5.0 m/s；ΔEp=mg·OB=0.2×9.8×0.12≈0.235 J≈0.23 J；阻力做功使动能的增加量略小。",
        tags=["科学探究"],
    )


# ---------------- SP-08 动量定理与碰撞 ----------------
def _sp08_m(rng: random.Random):
    m, h, dt = rng.choice([(1, 5, 0.1), (2, 5, 0.2), (1, 20, 0.2), (2, 20, 0.4)])
    v = int((2 * G * h) ** 0.5)
    ans = m * G + m * v / dt
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"质量 $m={m}\\text{{ kg}}$ 的物体从高 $h={h}\\text{{ m}}$ 处自由下落，与地面作用 $\\Delta t={dt}\\text{{ s}}$ 后静止（$g=10\\text{{ m/s}}^2$）。求地面对物体的平均作用力大小。",
        ans,
        f"落地速度 $v=\\sqrt{{2gh}}={v}\\text{{ m/s}}$；取向上为正：$(F-mg)\\Delta t=0-(-mv)$，得 $F=mg+\\dfrac{{mv}}{{\\Delta t}}={ans}\\text{{ N}}$。",
        [m * v / dt, m * G, ans + 10],
        unit="N",
    )


def _sp08_h(rng: random.Random):
    m1, v1, m2 = rng.choice([(2, 6, 4), (4, 10, 6), (3, 8, 5), (2, 9, 4)])
    v = m1 * v1 // (m1 + m2)
    return mk(
        f"光滑水平面上，质量 $m_1={m1}\\text{{ kg}}$ 的小球以 $v_1={v1}\\text{{ m/s}}$ 的速度与静止的质量 $m_2={m2}\\text{{ kg}}$ 的小球发生完全非弹性碰撞（粘在一起），求碰后共同速度。",
        v,
        f"动量守恒：$m_1v_1=(m_1+m_2)v$，$v=\\dfrac{{{m1}\\times {v1}}}{{{m1}+{m2}}}={v}\\text{{ m/s}}$。",
        [v * 2, v + 1, v1 // 2],
        unit="m/s",
    )


def _sp08_mc(rng: random.Random):
    return mc(
        "关于动量与碰撞，下列说法正确的有（　　）",
        [
            "系统所受合外力为零时，系统动量守恒",
            "弹性碰撞过程中动量和动能都守恒",
            "完全非弹性碰撞损失的动能最多",
            "动量守恒时机械能一定守恒",
        ],
        "ABC",
        "动量守恒条件 A 对；弹性碰撞动能守恒 B 对；完全非弹性碰撞粘在一起损失动能最多，C 对；碰后形变生热等机械能减少，D 错。",
    )


def _sp08_exp(rng: random.Random):
    return mb(
        "验证动量守恒定律实验：入射球质量 $m_1=0.040\\text{ kg}$，被碰球质量 $m_2=0.020\\text{ kg}$。碰前入射球落点平均位置距斜槽末端水平距离 $OP=0.30\\text{ m}$，碰后入射球落点 $OM=0.10\\text{ m}$，被碰球落点 $ON=0.40\\text{ m}$。",
        [
            sq("碰前系统动量大小 $p=m_1\\cdot OP$（kg·m，取三位有效数字）", "0.012", 3, "number"),
            sq("碰后系统动量大小 $p'=m_1\\cdot OM+m_2\\cdot ON$（kg·m）", "0.012", 3, "number"),
            sq("若两球碰撞为弹性碰撞，则实验时斜槽末端必须保持____", "水平", 2, "text"),
        ],
        "p=0.040×0.30=0.012 kg·m；p'=0.040×0.10+0.020×0.40=0.012 kg·m；平抛要求末端水平。",
        tags=["科学探究"],
    )


# ---------------- SP-09 库仑定律与带电粒子在电场中偏转 ----------------
def _sp09_m(rng: random.Random):
    q1, q2, c = rng.choice([(2, 3, 1), (2, 4, 2), (3, 2, 1)])
    F = round(0.9 * q1 * q2 / (c * c), 2)
    F = int(F) if float(F).is_integer() else F
    return mk(
        f"真空中两点电荷电荷量分别为 $q_1={q1}\\times10^{{-6}}\\text{{ C}}$、$q_2={q2}\\times10^{{-6}}\\text{{ C}}$，相距 $r={c * 10}\\text{{ cm}}$。求它们之间的库仑力大小（$k=9.0\\times10^9\\text{{ N·m}}^2/\\text{{C}}^2$）。",
        F,
        f"$F=k\\dfrac{{q_1q_2}}{{r^2}}=9.0\\times10^9\\times\\dfrac{{{q1 * q2}\\times10^{{-12}}}}{{({c * 0.1})^2}}={F}\\text{{ N}}$。",
        [round(F * 2, 2), round(F / 2, 2), round(F + 1, 2)],
        unit="N",
    )


def _sp09_h(rng: random.Random):
    return mk(
        "质量为 $m=1.0\\times10^{-6}\\text{ kg}$、电荷量为 $q=1.0\\times10^{-6}\\text{ C}$ 的带电粒子以 $v_0=10\\text{ m/s}$ 沿垂直电场方向射入匀强电场，场强 $E=200\\text{ N/C}$，板长 $L=0.5\\text{ m}$（不计重力）。求粒子射出电场时的侧移量 $y$。",
        0.25,
        "$a=\\dfrac{qE}{m}=200\\text{ m/s}^2$，$t=\\dfrac{L}{v_0}=0.05\\text{ s}$，$y=\\dfrac12at^2=0.25\\text{ m}$。",
        [0.5, 0.125, 0.2],
        unit="m",
        fig=_fig("efield_deflection", E=200, L=0.5, v0=10),
    )


def _sp09_mc(rng: random.Random):
    return mc(
        "关于静电场，下列说法正确的有（　　）",
        [
            "电场强度是矢量，方向与正电荷受力方向相同",
            "电场线越密的地方电场强度越大",
            "同种电荷相互吸引，异种电荷相互排斥",
            "沿电场线方向电势逐渐降低",
        ],
        "ABD",
        "场强方向规定 A 对；电场线疏密反映场强，B 对；同种电荷相斥，C 错；沿电场线电势降低，D 对。",
    )


# ---------------- SP-10 闭合电路欧姆定律与电学实验 ----------------
def _sp10_m(rng: random.Random):
    I, R = rng.choice([(2, 5), (2, 8), (3, 4), (1, 9)])
    r = 1
    E = I * (R + r)
    U = I * R
    return mk(
        f"电源电动势 $E={E}\\text{{ V}}$，内阻 $r={r}\\ \\Omega$，外电阻 $R={R}\\ \\Omega$，求路端电压。",
        U,
        f"$I=\\dfrac{{E}}{{R+r}}={I}\\text{{ A}}$，$U=IR={U}\\text{{ V}}$。",
        [E, U + 2, U - 2],
        unit="V",
        fig=_fig("circuit", E=E, r=r, R=R),
    )


def _sp10_h(rng: random.Random):
    E, r, P = rng.choice([(6, 1, 9), (8, 2, 8), (12, 3, 12), (10, 2, 12.5)])
    return mk(
        f"电源电动势 $E={E}\\text{{ V}}$，内阻 $r={r}\\ \\Omega$，外电路电阻 $R$ 可调，求电源输出的最大功率。",
        P,
        f"当 $R=r$ 时输出功率最大，$P_{{\\max}}=\\dfrac{{E^2}}{{4r}}=\\dfrac{{{E * E}}}{{{4 * r}}}={P}\\text{{ W}}$。",
        [round(E * E / (2 * r), 1), round(E * E / r, 1), round(P / 2, 2)],
        unit="W",
    )



def _sp10_internal(rng: random.Random):
    i, r, load = rng.randint(1, 3), rng.randint(1, 3), rng.randint(4, 9)
    u = i * load
    e = u + i * r
    return mk(
        f"电源电动势 $E={e}\\text{{ V}}$，接入 $R={load}\\ \\Omega$ 的定值电阻后，"
        f"路端电压为 {u} V。求电源内阻（单位 Ω）。",
        r,
        f"先由外电路求 $I=U/R={i}\\text{{ A}}$。内压降为 {e-u} V，"
        f"故 $r=(E-U)/I={r}\\ \\Omega$。",
        [load, r + load, r + 0.5], unit="Ω",
    )


def _sp10_heat(rng: random.Random):
    i, r, t = rng.randint(2, 4), rng.randint(1, 3), rng.choice([10, 15, 20, 30])
    return mk(
        f"电源内阻 $r={r}\\ \\Omega$，向外电路持续供电，电流恒为 {i} A。"
        f"{t} s 内电源内部产生多少焦耳的热量？",
        i*i*r*t,
        f"焦耳定律只取内阻，不计外电路。$Q=I^2rt={i}^2\\times {r}\\times {t}={i*i*r*t}\\text{{ J}}$。",
        [i*r*t, i*i*r, i*r], unit="J",
    )


def _sp10_intercept(rng: random.Random):
    r, i1 = rng.randint(1, 3), rng.randint(1, 2)
    i2 = i1 + rng.randint(1, 2)
    e = rng.choice([15, 18, 21, 24])
    u1, u2 = e-i1*r, e-i2*r
    return mk(
        "某电源的电动势和内阻恒定。改变负载，用理想电表测得两组数据："
        f"电流 {i1} A 时路端电压 {u1} V，电流 {i2} A 时路端电压 {u2} V。"
        "断开负载后，理想电压表跨接电源两端，读数为多少伏？",
        e,
        f"由 $U=E-Ir$ 得 $r=({u1}-{u2})/({i2}-{i1})={r}\\ \\Omega$。"
        f"开路时电流为零，读数等于 $E={u1}+{i1}\\times {r}={e}\\text{{ V}}$。",
        [u1, u2, e+r], unit="V",
    )


def _sp10_equal_power(rng: random.Random):
    r, factor = rng.choice([(2, 2), (3, 3), (4, 2), (4, 4), (6, 2), (6, 3), (6, 6)])
    small, large = r // factor, r * factor
    return mk(
        f"同一电源的内阻 $r={r}\\ \\Omega$，电动势不变且非零。先接 {small} Ω 的纯电阻，"
        "换成另一阻值不同的纯电阻后，电源输出功率相等。求第二个电阻的阻值（单位 Ω）。",
        large,
        "由 $P=E^2R/(R+r)^2$，输出功率相等时，两次的 $R+2r+r^2/R$ 相等。"
        f"排除同一阻值后得 $R_1R_2=r^2$，故 $R_2={r}^2/{small}={large}\\ \\Omega$。",
        [small, r, large+small], unit="Ω",
    )


def _sp10_exp(rng: random.Random):
    return mb(
        "用伏安法测定一节干电池的电动势和内阻，改变滑动变阻器得到两组数据：$U_1=1.40\\text{ V},I_1=0.20\\text{ A}$；$U_2=1.20\\text{ V},I_2=0.40\\text{ A}$。",
        [
            sq("电源电动势 $E=$？(V)", "1.6", 3, "number"),
            sq("电源内阻 $r=$？(Ω)", "1", 2, "number"),
            sq("考虑电压表分流作用，内阻测量值比真实值偏____（大/小）", "小", 2, "text"),
        ],
        "由 U=E-Ir 得 r=(1.40-1.20)/(0.40-0.20)=1 Ω，E=1.40+0.20×1=1.6 V；电压表分流使 I 偏小，r 测量值偏小。",
        tags=["科学探究"],
    )


def _sp10_mc(rng: random.Random):
    return mc(
        "关于闭合电路欧姆定律，下列说法正确的有（　　）",
        [
            "闭合电路中 $I=\\dfrac{E}{R+r}$",
            "路端电压随外电阻增大而增大",
            "电源短路电流为 $I=\\dfrac{E}{r}$",
            "电源输出功率随外电阻增大一定增大",
        ],
        "ABC",
        "闭合电路欧姆定律 A 对；U=E-Ir，R 增大 I 减小 U 增大，B 对；短路 R=0 得 I=E/r，C 对；输出功率在 R=r 时最大，D 错。",
    )


def _sp10_mc_2(rng: random.Random):
    E, r, R = rng.choice([(12, 1, 3), (10, 1, 4), (20, 2, 8), (16, 2, 6)])
    I = E // (R + r)
    U = I * R
    P_out = U * I
    P_in = I * I * r
    eta = R * 100 // (R + r)
    P_max = (E * E) // (4 * r)
    return mc(
        f"某电源的路端电压与电流关系（$U\\text{{-}}I$）图线纵轴截距为 ${E}\\text{{ V}}$、斜率绝对值为 ${r}\\ \\Omega$。现将该电源与阻值 $R={R}\\ \\Omega$ 的纯电阻接成闭合电路（不计导线电阻），下列说法正确的有（　　）",
        [
            f"此时电路中的电流为 ${I}\\text{{ A}}$，路端电压为 ${U}\\text{{ V}}$",
            f"此时电源输出功率已达到最大值 ${P_max}\\text{{ W}}$",
            f"此时电源的输出效率为 ${eta}\\%$，内阻发热功率为 ${P_in}\\text{{ W}}$",
            "若将外电阻 $R$ 继续增大，电源输出效率增大，但输出功率减小",
        ],
        "ACD",
        f"由 $U\\text{{-}}I$ 图线知电动势 $E={E}\\text{{ V}}$、内阻 $r={r}\\ \\Omega$。接入纯电阻 $R={R}\\ \\Omega$ 后，$I=\\dfrac{{E}}{{R+r}}={I}\\text{{ A}}$、$U=IR={U}\\text{{ V}}$，A 对；此时输出功率 $P_{{出}}=UI={P_out}\\text{{ W}}$，而最大输出功率 $P_{{\\max}}=\\dfrac{{E^2}}{{4r}}={P_max}\\text{{ W}}$ 仅在 $R=r={r}\\ \\Omega$ 时取得，故 B 错；输出效率 $\\eta=\\dfrac{{R}}{{R+r}}={eta}\\%$，内阻发热功率 $P_{{内}}=I^2r={P_in}\\text{{ W}}$，C 对；因当前 $R={R}\\ \\Omega > r={r}\\ \\Omega$，继续增大 $R$ 时效率 $\\eta=\\dfrac{{1}}{{1+r/R}}$ 单调增大，而外电阻进一步偏离 $r$ 使输出功率减小，D 对。",
        tags=["科学思维", "推理论证"],
    )


# ---------------- SP-11 安培力、洛伦兹力与磁场圆周 ----------------
def _sp11_m(rng: random.Random):
    m, q, B, v, r = rng.choice(
        [
            (1e-6, 1e-4, 0.5, 100, 2),
            (2e-6, 1e-4, 0.5, 100, 4),
            (1e-6, 2e-4, 0.5, 100, 1),
        ]
    )
    return mk(
        f"质量 $m={m:g}\\text{{ kg}}$、电荷量 $q={q:g}\\text{{ C}}$ 的带电粒子以速度 $v={v}\\text{{ m/s}}$ 垂直射入磁感应强度 $B={B}\\text{{ T}}$ 的匀强磁场，求粒子做匀速圆周运动的半径。",
        r,
        f"$qvB=m\\dfrac{{v^2}}{{r}}$，$r=\\dfrac{{mv}}{{qB}}={r}\\text{{ m}}$。",
        [r * 2, r + 1, r // 2 or 1],
        unit="m",
    )


def _sp11_h(rng: random.Random):
    return mk(
        "电子以速度 $v=1.0\\times10^{7}\\text{ m/s}$ 垂直射入宽度 $d=0.2\\text{ m}$ 的匀强磁场，恰好不从另一侧边界射出。已知电子比荷 $q/m=2.0\\times10^{11}\\text{ C/kg}$，求磁感应强度 $B$（以 $10^{-4}\\text{ T}$ 为单位）。",
        2.5,
        "临界条件 $r=d$，由 $r=\\dfrac{mv}{qB}$ 得 $B=\\dfrac{v}{(q/m)d}=\\dfrac{1.0\\times10^7}{2.0\\times10^{11}\\times0.2}=2.5\\times10^{-4}\\text{ T}$。",
        [1.25, 5, 2.0],
        unit="10^-4 T",
    )


def _sp11_mc(rng: random.Random):
    return mc(
        "关于磁场对运动电荷的作用，下列说法正确的有（　　）",
        [
            "洛伦兹力对运动电荷不做功",
            "洛伦兹力的方向一定与速度方向垂直",
            "电荷垂直射入匀强磁场时做匀速圆周运动",
            "安培力的方向可用右手定则判断",
        ],
        "ABC",
        "洛伦兹力垂直速度不做功 A、B 对；v⊥B 时做匀速圆周运动 C 对；安培力用左手定则，D 错。",
    )


# ---------------- SP-12 带电粒子在复合场/组合场中的运动 ----------------
def _sp12_m(rng: random.Random):
    E, B = rng.choice([(200, 0.5), (200, 0.4), (300, 0.6), (400, 0.8)])
    ans = int(E / B)
    return mk(
        f"速度选择器中匀强电场 $E={E}\\text{{ V/m}}$，匀强磁场 $B={B}\\text{{ T}}$，求能沿直线通过的粒子速度大小。",
        ans,
        f"电场力与洛伦兹力平衡：$qE=qvB$，$v=\\dfrac{{E}}{{B}}={ans}\\text{{ m/s}}$。",
        [E * B, ans // 2, ans + 100],
        unit="m/s",
        fig=_fig("efield_deflection", E=E, B=B),
    )


def _sp12_h(rng: random.Random):
    return mk(
        "带电粒子经电压 $U=45\\text{ V}$ 加速后垂直进入磁感应强度 $B=0.2\\text{ T}$ 的匀强磁场，已知粒子比荷 $q/m=1.0\\times10^3\\text{ C/kg}$，求粒子在磁场中做圆周运动的半径。",
        1.5,
        "加速：$qU=\\dfrac12mv^2$，$v=\\sqrt{2(q/m)U}=300\\text{ m/s}$；在磁场中 $r=\\dfrac{mv}{qB}=\\dfrac{v}{(q/m)B}=1.5\\text{ m}$。",
        [0.75, 3, 2],
        unit="m",
    )


def _sp12_mc(rng: random.Random):
    return mc(
        "关于带电粒子在复合场中的运动，下列说法正确的有（　　）",
        [
            "速度选择器只能选择速度大小与方向均合适的粒子",
            "粒子在速度选择器中沿直线运动时满足 $qE=qvB$",
            "带电粒子在复合场中一定做匀速直线运动",
            "回旋加速器利用电场加速、磁场使粒子偏转",
        ],
        "ABD",
        "速度选择器要求速度方向与 E、B 垂直且大小 E/B，A、B 对；复合场中轨迹取决于受力，不一定匀速直线，C 错；回旋加速器原理 D 对。",
    )


# ---------------- SP-13 法拉第电磁感应定律与导轨 ---------------
def _sp13_m(rng: random.Random):
    B, L, v = rng.choice([(0.5, 0.4, 10), (0.4, 0.5, 20), (0.5, 0.6, 10)])
    ans = round(B * L * v, 2)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"长 $L={L}\\text{{ m}}$ 的导体棒在磁感应强度 $B={B}\\text{{ T}}$ 的匀强磁场中以 $v={v}\\text{{ m/s}}$ 垂直切割磁感线，求产生的感应电动势大小。",
        ans,
        f"$E=BLv={B}\\times {L}\\times {v}={ans}\\text{{ V}}$。",
        [ans * 2, ans / 2, B + L + v],
        unit="V",
        fig=_fig("em_induction", B=B, L=L, v=v),
    )


def _sp13_h(rng: random.Random):
    m, v0 = rng.choice([(0.1, 10), (0.1, 20), (0.2, 10)])
    ans = m * v0 * v0 // 2
    return mk(
        f"光滑水平导轨相距 $L=0.4\\text{{ m}}$，处在 $B=0.5\\text{{ T}}$ 的竖直匀强磁场中，导体棒质量 $m={m}\\text{{ kg}}$，以初速度 $v_0={v0}\\text{{ m/s}}$ 滑行直到停止（电阻 $R=2\\ \\Omega$，导轨电阻不计）。求回路中产生的总焦耳热。",
        ans,
        f"由能量守恒，导体棒动能全部转化为焦耳热：$Q=\\dfrac12mv_0^2=\\dfrac12\\times {m}\\times {v0}^2={ans}\\text{{ J}}$。",
        [ans * 2, ans // 2, m * v0],
        unit="J",
        fig=_fig("em_induction", B=0.5, L=0.4, v=v0),
    )


def _sp13_mc(rng: random.Random):
    return mc(
        "关于电磁感应，下列说法正确的有（　　）",
        [
            "感应电流的磁场总要阻碍引起感应电流的磁通量变化",
            "法拉第电磁感应定律为 $E=n\\dfrac{\\Delta\\Phi}{\\Delta t}$",
            "导体棒垂直切割磁感线时 $E=BLv$（B、L、v 两两垂直）",
            "穿过回路的磁通量越大，感应电动势越大",
        ],
        "ABC",
        "楞次定律 A 对；法拉第定律 B 对；切割式 C 对；感应电动势由磁通量变化率决定而非磁通量大小，D 错。",
    )


# ---------------- SP-14 交变电流与变压器 ----------------
def _sp14_m(rng: random.Random):
    n2, U2 = rng.choice([(55, 11), (110, 22), (220, 44), (1100 // 10, 22)])
    U1 = 220
    n1 = 1100
    U2 = U1 * n2 // n1
    return mk(
        f"理想变压器原线圈匝数 $n_1={n1}$，接 $U_1={U1}\\text{{ V}}$ 交流电，副线圈匝数 $n_2={n2}$，求副线圈输出电压 $U_2$。",
        U2,
        f"$\\dfrac{{U_1}}{{U_2}}=\\dfrac{{n_1}}{{n_2}}$，$U_2=\\dfrac{{{n2}}}{{{n1}}}\\times {U1}={U2}\\text{{ V}}$。",
        [U2 * 2, U2 // 2, U1],
        unit="V",
        fig=_fig("transformer", n1=n1, n2=n2, U1=U1),
    )


def _sp14_h(rng: random.Random):
    N, B, S, omega = rng.choice([(100, 0.5, 0.02, 100), (50, 0.5, 0.02, 100)])
    Em = N * B * S * omega
    ans = f"{Em // 2}*sqrt(2)"
    return mk(
        f"交流发电机矩形线圈匝数 $N={N}$，面积 $S={S}\\text{{ m}}^2$，在磁感应强度 $B={B}\\text{{ T}}$ 的匀强磁场中以角速度 $\\omega={omega}\\text{{ rad/s}}$ 匀速转动。求感应电动势的有效值。",
        ans,
        f"最大值 $E_m=NBS\\omega={Em}\\text{{ V}}$，有效值 $E=\\dfrac{{E_m}}{{\\sqrt2}}={ans}\\text{{ V}}$。",
        [f"{Em}", f"{Em}*sqrt(2)", f"{Em // 2}"],
        unit="V",
    )


def _sp14_mc(rng: random.Random):
    return mc(
        "关于交变电流与变压器，下列说法正确的有（　　）",
        [
            "交流电的有效值是根据电流的热效应定义的",
            "理想变压器 $\\dfrac{U_1}{U_2}=\\dfrac{n_1}{n_2}$",
            "理想变压器可以改变交变电流的频率",
            "理想变压器的输入功率等于输出功率",
        ],
        "ABD",
        "有效值按热效应定义 A 对；理想变压器电压比等于匝数比，B 对；变压器不改变频率，C 错；理想变压器无损耗 P入=P出，D 对。",
    )


def _sp14_exp(rng: random.Random):
    return mb(
        "探究变压器电压与匝数关系的实验：原线圈接学生电源交流 12 V，测得原线圈匝数 400 匝，副线圈接电压表读数为 3.0 V。",
        [
            sq("副线圈匝数约为多少？", "100", 3, "number"),
            sq("若在原、副线圈间插入铁芯，副线圈电压将____（增大/减小/不变）", "增大", 2, "text"),
            sq("实验中使用交流电源而不用直流电源的原因是变压器利用____原理工作", "电磁感应", 2, "text"),
        ],
        "U₁/U₂=n₁/n₂ ⇒ n₂=400×3/12=100 匝；加铁芯磁通量增强，副线圈电压增大；变压器基于电磁感应。",
        tags=["科学探究"],
    )


# ---------------- SP-15 理想气体、全反射与光电效应 ----------------
def _sp15_m(rng: random.Random):
    hnu, w0 = rng.choice([(4.5, 2.0), (5.0, 2.0), (6.0, 2.5), (5.0, 2.5)])
    ans = round(hnu - w0, 2)
    return mk(
        f"用能量为 ${hnu}\\text{{ eV}}$ 的光子照射逸出功为 ${w0}\\text{{ eV}}$ 的金属，求逸出光电子的最大初动能（eV）。",
        ans,
        f"光电效应方程 $E_k=h\\nu-W_0={hnu}-{w0}={ans}\\text{{ eV}}$。",
        [round(hnu + w0, 2), round(ans / 2, 2), round(w0, 2)],
        unit="eV",
    )


def _sp15_h(rng: random.Random):
    stem = "一定质量的理想气体经历如下过程：状态 A 的压强 $p_A=2.0\\times10^5\\text{ Pa}$、体积 $V_A=2\\text{ L}$、温度 $T_A=300\\text{ K}$；先等容升温到 $T_B=600\\text{ K}$ 到达状态 B，再等压膨胀到 $V_C=4\\text{ L}$ 到达状态 C。"
    subs = [
        sq(
            "求状态 B 的压强（以 $10^5\\text{ Pa}$ 为单位）；",
            "4",
            4,
            "number",
            rubric=[("等容过程 pA/TA=pB/TB", 2), ("解得 pB=4×10^5 Pa", 2)],
        ),
        sq(
            "求状态 C 的温度 $T_C$（K）；",
            "1200",
            4,
            "number",
            rubric=[("B→C 等压 VB/TB=VC/TC", 2), ("解得 TC=1200 K", 2)],
        ),
        sq(
            "从状态 A 到状态 B，气体吸热还是放热？",
            "吸热",
            3,
            "text",
            rubric=[("等容 W=0", 1), ("温度升高内能增加 ΔU>0", 1), ("由 ΔU=Q 得吸热", 1)],
        ),
    ]
    sol = "$p_B=p_A T_B/T_A=4.0\\times10^5$ Pa；$T_C=T_B V_C/V_B=1200$ K；A→B 等容 W=0，ΔU>0，故 Q>0 吸热。"
    return mp(stem, subs, sol, tags=["科学思维", "推理论证"])


def _sp15_mc(rng: random.Random):
    return mc(
        "关于光电效应，下列说法正确的有（　　）",
        [
            "入射光频率大于极限频率时才能发生光电效应",
            "最大初动能随入射光频率增大而增大",
            "光电效应具有瞬时性",
            "饱和光电流与入射光强度无关",
        ],
        "ABC",
        "光电效应条件 A 对；Ek=hν-W0 随 ν 增大而增大，B 对；光电效应几乎瞬时发生，C 对；饱和光电流随光强增大而增大，D 错。",
    )


# ---------------- SP-16 自由落体、竖直上抛与追及相遇 ----------------
def _sp16_m(rng: random.Random):
    t = rng.choice([3, 4])
    ans = 10 * t - 5
    return mk(
        f"物体从高为 $5\\times {t}^2\\text{{ m}}$ 处自由下落（$g=10\\text{{ m/s}}^2$），求落地前最后 $1\\text{{ s}}$ 内的位移。",
        ans,
        f"总时间 $t={t}\\text{{ s}}$；最后 1 s 位移 $=\\dfrac12g t^2-\\dfrac12g(t-1)^2={ans}\\text{{ m}}$。",
        [ans + 5, ans - 5, 5 * t],
        unit="m",
    )


def _sp16_h(rng: random.Random):
    v0, t = rng.choice([(20, 2), (20, 3), (30, 3), (30, 2)])
    ans = v0 * t - 5 * t * t
    return mk(
        f"将小球以 $v_0={v0}\\text{{ m/s}}$ 竖直上抛（不计阻力，$g=10\\text{{ m/s}}^2$），求抛出后 $t={t}\\text{{ s}}$ 时小球离抛出点的高度。",
        ans,
        f"$h=v_0t-\\dfrac12gt^2={v0}\\times {t}-5\\times {t}^2={ans}\\text{{ m}}$。",
        [ans + 5, ans - 5, v0 * t],
        unit="m",
    )


def _sp16_mc(rng: random.Random):
    return mc(
        "关于自由落体与竖直上抛运动，下列说法正确的有（　　）",
        [
            "自由落体运动是初速度为零的匀加速直线运动",
            "自由落体加速度随物体质量增大而增大",
            "竖直上抛最高点速度为零，加速度也为零",
            "初速度为零的匀加速直线运动，连续相等时间内的位移之比为 $1:3:5$",
        ],
        "AD",
        "自由落体仅受重力，A 对；g 与质量无关，B 错；最高点加速度仍为 g，C 错；比例推论 D 对。",
    )


# ---------------- SP-17 胡克定律、摩擦力与整体隔离 ----------------
def _sp17_m(rng: random.Random):
    k, x = rng.choice([(100, 0.1), (200, 0.05), (200, 0.1), (100, 0.05)])
    ans = round(k * x, 2)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"弹簧劲度系数 $k={k}\\text{{ N/m}}$，挂上物体后伸长 $x={x}\\text{{ m}}$（在弹性限度内），求弹簧弹力大小。",
        ans,
        f"由胡克定律 $F=kx={k}\\times {x}={ans}\\text{{ N}}$。",
        [ans + 2, ans / 2, k],
        unit="N",
    )


def _sp17_h(rng: random.Random):
    m1, m2, k = rng.choice([(2, 3, 2), (1, 3, 2), (3, 2, 2), (2, 4, 3)])
    F = (m1 + m2) * k
    ans = m1 * k
    return mk(
        f"光滑水平面上，质量 $m_1={m1}\\text{{ kg}}$ 的物块 A 与质量 $m_2={m2}\\text{{ kg}}$ 的物块 B 紧靠在一起，用水平力 $F={F}\\text{{ N}}$ 推 A，求 A 对 B 的作用力大小。",
        ans,
        f"整体：$a=\\dfrac{{F}}{{m_1+m_2}}={k}\\text{{ m/s}}^2$；隔离 B：$F_{{AB}}=m_2a={m2}\\times {k}={ans}\\text{{ N}}$。",
        [m2 * k, F // 2, ans + 2],
        unit="N",
    )


def _sp17_mc(rng: random.Random):
    return mc(
        "关于弹力与摩擦力，下列说法正确的有（　　）",
        [
            "弹簧弹力满足胡克定律 $F=kx$（弹性限度内）",
            "静摩擦力大小总等于 $\\mu N$",
            "整体法与隔离法结合可求连接体内力",
            "滑动摩擦力大小与接触面积有关",
        ],
        "AC",
        "胡克定律 A 对；静摩擦力随外力变化，最大静摩擦才近似等于 μN，B 错；整体隔离求内力 C 对；滑动摩擦力与面积无关，D 错。",
    )


# ---------------- SP-18 超重失重与瞬时突变 ----------------
def _sp18_m(rng: random.Random):
    m, a = rng.choice([(40, 2), (50, 2), (60, 3), (50, 1)])
    ans = m * (G + a)
    return mk(
        f"质量 $m={m}\\text{{ kg}}$ 的人站在电梯内的体重计上，电梯以 $a={a}\\text{{ m/s}}^2$ 的加速度匀加速上升（$g=10\\text{{ m/s}}^2$），求体重计的示数。",
        ans,
        f"$N-mg=ma$，$N=m(g+a)={m}\\times({G}+{a})={ans}\\text{{ N}}$。",
        [m * G, m * (G - a), ans + 20],
        unit="N",
    )


def _sp18_h(rng: random.Random):
    m, a = rng.choice([(40, 2), (50, 2), (60, 3), (50, 1)])
    ans = m * (G - a)
    return mk(
        f"质量 $m={m}\\text{{ kg}}$ 的人站在电梯内的体重计上，电梯以 $a={a}\\text{{ m/s}}^2$ 的加速度匀减速上升（$g=10\\text{{ m/s}}^2$），求体重计的示数。",
        ans,
        f"减速上升加速度向下：$mg-N=ma$，$N=m(g-a)={ans}\\text{{ N}}$。",
        [m * G, m * (G + a), ans - 20],
        unit="N",
    )


def _sp18_mc(rng: random.Random):
    return mc(
        "关于超重与失重，下列说法正确的有（　　）",
        [
            "超重是指物体的重力变大了",
            "超重时物体具有向上的加速度",
            "失重时物体具有向下的加速度",
            "完全失重时物体不受重力",
        ],
        "BC",
        "超重/失重是视重变化，重力不变，A 错；超重加速度向上，B 对；失重加速度向下，C 对；完全失重物体仍受重力，D 错。",
    )


# ---------------- SP-19 小船渡河与速度分解 ----------------
def _sp19_m(rng: random.Random):
    d, v = rng.choice([(120, 4), (150, 5), (180, 6), (160, 4)])
    t = d // v
    return mk(
        f"河宽 $d={d}\\text{{ m}}$，船在静水中的速度 $v_船={v}\\text{{ m/s}}$，水流速度 $v_水=3\\text{{ m/s}}$。求小船渡河的最短时间。",
        t,
        f"船头垂直河岸时间最短：$t=\\dfrac{{d}}{{v_船}}=\\dfrac{{{d}}}{{{v}}}={t}\\text{{ s}}$。",
        [t + 10, d // (v + 3), t // 2],
        unit="s",
    )


def _sp19_h(rng: random.Random):
    d = rng.choice([120, 160])
    t = d // 4
    return mk(
        f"河宽 $d={d}\\text{{ m}}$，水流速度 $v_水=3\\text{{ m/s}}$，船在静水中速度 $v_船=5\\text{{ m/s}}$。若要使渡河位移最短（等于河宽），求渡河时间。",
        t,
        "船速大于水速，合速度可垂直河岸：$v_合=\\sqrt{v_船^2-v_水^2}=4\\text{ m/s}$，$t=\\dfrac{d}{v_合}=" + f"{t}\\text{{ s}}$。",
        [d // 5, d // 3, t + 10],
        unit="s",
    )


def _sp19_mc(rng: random.Random):
    return mc(
        "关于小船渡河与速度分解，下列说法正确的有（　　）",
        [
            "小船渡河时间最短时，船头应垂直河岸",
            "水流速度不影响最短渡河时间",
            "最短渡河位移一定等于河宽",
            "绳端速度分解应按实际运动效果进行分解",
        ],
        "ABD",
        "最短时间船头垂直河岸 A 对；渡河时间 t=d/v船，与水速无关 B 对；船速小于水速时最短位移大于河宽，C 错；速度分解按实际效果 D 对。",
    )


# ---------------- SP-20 圆锥摆、转盘临界与火车转弯 ----------------
def _sp20_m(rng: random.Random):
    r, mu, omega = rng.choice([(0.2, 0.5, 5), (0.5, 0.2, 2), (0.125, 0.2, 4)])
    return mk(
        f"水平转盘上距转轴 $r={r}\\text{{ m}}$ 处放一物块，物块与转盘间最大静摩擦力等于滑动摩擦力，动摩擦因数 $\\mu={mu}$（$g=10\\text{{ m/s}}^2$）。求物块随转盘转动而不滑动的最大角速度。",
        omega,
        f"$\\mu mg=m\\omega^2r$，$\\omega=\\sqrt{{\\dfrac{{\\mu g}}{{r}}}}={omega}\\text{{ rad/s}}$。",
        [omega + 1, omega // 2 or 1, omega * 2],
        unit="rad/s",
    )


def _sp20_h(rng: random.Random):
    m = rng.choice([1, 2])
    ans = 12.5 * m
    return mk(
        f"圆锥摆的摆球质量 $m={m}\\text{{ kg}}$，摆线与竖直方向的夹角为 $37^\\circ$（$g=10\\text{{ m/s}}^2$），求摆线的拉力大小。",
        ans,
        f"竖直方向 $T\\cos37^\\circ=mg$，$T=\\dfrac{{mg}}{{0.8}}={ans}\\text{{ N}}$。",
        [m * G, ans + 2, 0.6 * m * G],
        unit="N",
    )


def _sp20_mc(rng: random.Random):
    return mc(
        "关于圆周运动实例分析，下列说法正确的有（　　）",
        [
            "圆锥摆的向心力由重力和拉力的合力提供",
            "水平转盘上随盘转动的物体，静摩擦力提供向心力",
            "火车转弯处外轨略高于内轨，可利用支持力与重力的合力提供向心力",
            "匀速圆周运动的向心加速度方向保持不变",
        ],
        "ABC",
        "圆锥摆合力水平指向圆心 A 对；转盘静摩擦力提供向心力 B 对；铁路外轨高于内轨 C 对；向心加速度方向时刻改变，D 错。",
    )


# ---------------- SP-21 开普勒定律与卫星 ----------------
def _sp21_m(rng: random.Random):
    n = rng.choice([2, 3])
    return mk(
        f"某行星绕太阳运行的圆轨道半径变为原来的 ${n * n}$ 倍，其公转周期变为原来的多少倍？",
        n**3,
        f"由开普勒第三定律 $\\dfrac{{r^3}}{{T^2}}=k$，$T'=T\\left(\\dfrac{{r'}}{{r}}\\right)^{{3/2}}=T\\times {n}^3={n ** 3}T$。",
        [n * n, n, n**3 + 1],
    )


def _sp21_h(rng: random.Random):
    return mk(
        "已知地球半径 $R=6.4\\times10^6\\text{ m}$，表面重力加速度 $g=10\\text{ m/s}^2$，求近地卫星的第一宇宙速度（km/s）。",
        8,
        f"$mg=m\\dfrac{{v^2}}{{R}}$，$v=\\sqrt{{gR}}=\\sqrt{{10\\times6.4\\times10^6}}=8000\\text{{ m/s}}=8\\text{{ km/s}}$。",
        [7.9, 11.2, 16],
        unit="km/s",
    )


def _sp21_mc(rng: random.Random):
    return mc(
        "关于天体运动，下列说法正确的有（　　）",
        [
            "开普勒第三定律 $\\dfrac{a^3}{T^2}=k$ 对绕同一中心天体的行星成立",
            "黄金代换公式为 $GM=gR^2$（忽略自转）",
            "地球同步卫星的运行周期等于地球自转周期",
            "所有卫星的环绕速度都大于第一宇宙速度",
        ],
        "ABC",
        "开普勒第三定律 A 对；黄金代换 B 对；同步卫星周期等于地球自转周期，C 对；环绕速度最大为第一宇宙速度，D 错。",
    )


# ---------------- SP-22 机车启动与摩擦生热 ----------------
def _sp22_m(rng: random.Random):
    P, f = rng.choice([(60000, 3000), (80000, 4000), (60000, 2000), (80000, 2000)])
    ans = P // f
    return mk(
        f"汽车额定功率 $P={P // 1000}\\text{{ kW}}$，所受阻力恒为 $f={f}\\text{{ N}}$，求汽车能达到的最大速度。",
        ans,
        f"最大速度时牵引力等于阻力：$v_m=\\dfrac{{P}}{{f}}=\\dfrac{{{P}}}{{{f}}}={ans}\\text{{ m/s}}$。",
        [ans // 2, ans + 5, ans * 2],
        unit="m/s",
    )


def _sp22_h(rng: random.Random):
    return mk(
        "汽车质量 $m=2000\\text{ kg}$，以恒定功率 $P=40\\text{ kW}$ 从静止启动，阻力恒为 $f=2000\\text{ N}$。经 $t=10\\text{ s}$ 速度达到 $v=10\\text{ m/s}$，求此过程中汽车的位移 $x$。",
        150,
        f"由动能定理 $Pt-fx=\\dfrac12mv^2$：$40000\\times10-2000x=\\dfrac12\\times2000\\times100$，解得 $x=150\\text{{ m}}$。",
        [100, 200, 125],
        unit="m",
    )


def _sp22_mc(rng: random.Random):
    return mc(
        "关于机车启动与摩擦生热，下列说法正确的有（　　）",
        [
            "恒定功率启动时，汽车最终做匀速直线运动，速度 $v_m=P/f$",
            "匀加速启动阶段，汽车牵引力恒定",
            "滑动摩擦力产生的热量 $Q=f\\cdot x_{相对}$",
            "汽车速度最大时，加速度最大",
        ],
        "ABC",
        "恒功率启动达最大速度后匀速，A 对；匀加速启动牵引力不变，B 对；摩擦生热等于摩擦力乘相对路程，C 对；速度最大时加速度为零，D 错。",
    )


# ---------------- SP-23 碰撞、人船与反冲 ----------------
def _sp23_m(rng: random.Random):
    m, M, L, x = rng.choice([(60, 120, 3, 1), (60, 180, 4, 1), (80, 120, 5, 2), (50, 150, 4, 1)])
    return mk(
        f"质量 $m={m}\\text{{ kg}}$ 的人站在质量 $M={M}\\text{{ kg}}$、长 $L={L}\\text{{ m}}$ 的静止小船上，人从船头走到船尾（忽略水的阻力），求船移动的距离。",
        x,
        f"人船模型 $mx=M X$，且 $x+X=L$，得 $X=\\dfrac{{mL}}{{M+m}}={x}\\text{{ m}}$。",
        [x + 1, x * 2, L - x],
        unit="m",
    )


def _sp23_h(rng: random.Random):
    m1, v1, m2, ans = rng.choice([(2, 30, 3, 20), (3, 20, 2, 30), (2, 10, 3, 20)])
    return mk(
        f"静止的物体炸成两块，质量 $m_1={m1}\\text{{ kg}}$ 的碎片以 $v_1={v1}\\text{{ m/s}}$ 的速度飞出，求质量 $m_2={m2}\\text{{ kg}}$ 的另一块的速度大小。",
        ans,
        f"反冲过程动量守恒：$0=m_1v_1-m_2v_2$，$v_2=\\dfrac{{{m1}\\times {v1}}}{{{m2}}}={ans}\\text{{ m/s}}$。",
        [ans // 2, ans + 5, m1 * v1],
        unit="m/s",
    )


def _sp23_mc(rng: random.Random):
    return mc(
        "关于碰撞与反冲，下列说法正确的有（　　）",
        [
            "人船模型中人船系统水平方向动量守恒",
            "反冲运动遵循动量守恒定律",
            "弹性碰撞中动量和动能都守恒",
            "人船模型中人与船位移大小相等",
        ],
        "ABC",
        "人船系统水平合外力为零，动量守恒，A 对；反冲动量守恒 B 对；弹性碰撞动能、动量守恒，C 对；位移大小与质量成反比，D 错。",
    )


# ---------------- SP-24 简谐运动与单摆 ----------------
def _sp24_m(rng: random.Random):
    L, T = rng.choice([(1, 2), (2.25, 3), (4, 4)])
    return mk(
        f"单摆摆长为 ${L:g}\\text{{ m}}$，取 $g=\\pi^2\\text{{ m/s}}^2$，求其振动周期。",
        T,
        f"$T=2\\pi\\sqrt{{\\dfrac{{L}}{{g}}}}=2\\sqrt{{{L:g}}}={T}\\text{{ s}}$。",
        [T + 1, T // 2, 2],
        unit="s",
        fig=_fig("wave_shm", kind="pendulum", L=L),
    )


def _sp24_h(rng: random.Random):
    k, m, omega = rng.choice([(100, 1, 10), (400, 4, 10), (100, 4, 5), (400, 1, 20)])
    A = 0.05
    ans = round(omega * A, 2)
    return mk(
        f"弹簧振子劲度系数 $k={k}\\text{{ N/m}}$，振子质量 $m={m}\\text{{ kg}}$，振幅 $A={A}\\text{{ m}}$，求振子的最大速度。",
        ans,
        f"$\\omega=\\sqrt{{\\dfrac{{k}}{{m}}}}={omega}\\text{{ rad/s}}$，$v_m=\\omega A={ans}\\text{{ m/s}}$。",
        [round(ans * 2, 2), omega, A],
        unit="m/s",
    )


def _sp24_exp(rng: random.Random):
    return mb(
        "用单摆测定重力加速度：摆线长约 1 m，测得摆长 $L=1.00\\text{ m}$，使摆球做小角度摆动，测得 50 次全振动总时间 $t=100.0\\text{ s}$。",
        [
            sq("单摆的周期 $T=$？(s)", "2.0", 2, "number"),
            sq("取 $\\pi^2=10$，重力加速度 $g=\\dfrac{4\\pi^2L}{T^2}=$？(m/s²)", "10", 3, "number"),
            sq("摆球应选用体积较____、密度较大的金属球（大/小）", "小", 2, "text"),
        ],
        "T=t/50=2.0 s；g=4π²L/T²=4×10×1/4=10 m/s²；为减小空气阻力影响，摆球应体积小、密度大。",
        tags=["科学探究"],
    )


def _sp24_mc(rng: random.Random):
    return mc(
        "关于简谐运动，下列说法正确的有（　　）",
        [
            "简谐运动的回复力满足 $F=-kx$",
            "单摆的周期与摆球质量无关",
            "弹簧振子的周期与振幅有关",
            "简谐运动物体在平衡位置时速度最大",
        ],
        "ABD",
        "回复力 F=-kx，A 对；单摆周期 T=2π√(L/g) 与质量无关，B 对；弹簧振子周期与振幅无关，C 错；平衡位置速度最大，D 对。",
    )


# ---------------- SP-25 波的图像与振动图像 ----------------
def _sp25_m(rng: random.Random):
    v, lam = rng.choice([(20, 4), (10, 2), (16, 4), (20, 8)])
    ans = v // lam
    return mk(
        f"一列简谐横波的波速 $v={v}\\text{{ m/s}}$，波长 $\\lambda={lam}\\text{{ m}}$，求它的频率。",
        ans,
        f"$f=\\dfrac{{v}}{{\\lambda}}=\\dfrac{{{v}}}{{{lam}}}={ans}\\text{{ Hz}}$。",
        [ans * 2, ans + 1, lam],
        unit="Hz",
        fig=_fig("wave_shm", kind="wave", lam=lam, v=v),
    )


def _sp25_h(rng: random.Random):
    lam, v = rng.choice([(4, 10), (8, 20), (8, 10), (4, 20)])
    ans = round(lam / v, 2)
    return mk(
        f"一列简谐横波的波长 $\\lambda={lam}\\text{{ m}}$，波速 $v={v}\\text{{ m/s}}$，求波的周期。",
        ans,
        f"$T=\\dfrac{{\\lambda}}{{v}}=\\dfrac{{{lam}}}{{{v}}}={ans}\\text{{ s}}$。",
        [round(v / lam, 2), round(ans * 2, 2), lam],
        unit="s",
    )


def _sp25_mc(rng: random.Random):
    return mc(
        "关于机械波，下列说法正确的有（　　）",
        [
            "横波中质点的振动方向与波的传播方向垂直",
            "波速由介质决定",
            "波的频率由波源决定",
            "波从一种介质进入另一种介质时频率改变",
        ],
        "ABC",
        "横波定义 A 对；波速由介质决定，B 对；频率由波源决定，C 对；跨介质频率不变，波速、波长改变，D 错。",
    )


# ---------------- SP-26 折射、全反射与双缝干涉 ----------------
def _sp26_m(rng: random.Random):
    n, ans = rng.choice([(1.5, 2), (2, 1.5)])
    return mk(
        f"某介质对真空的折射率为 ${n}$，光在真空中的速度为 $c=3.0\\times10^8\\text{{ m/s}}$，求光在该介质中传播的速度（以 $10^8\\text{{ m/s}}$ 为单位）。",
        ans,
        f"$v=\\dfrac{{c}}{{n}}=\\dfrac{{3.0\\times10^8}}{{{n}}}={ans}\\times10^8\\text{{ m/s}}$。",
        [round(3 * n, 2), 1, 2.5],
        unit="10^8 m/s",
    )


def _sp26_h(rng: random.Random):
    lam = rng.choice([500, 600, 700])
    ans = round(lam / 200, 2)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"双缝干涉实验中，双缝间距 $d=0.2\\text{{ mm}}$，缝到屏的距离 $L=1.0\\text{{ m}}$，入射光波长 $\\lambda={lam}\\text{{ nm}}$，求相邻亮条纹的间距（mm）。",
        ans,
        f"$\\Delta x=\\dfrac{{L\\lambda}}{{d}}=\\dfrac{{1.0\\times{lam}\\times10^{{-9}}}}{{0.2\\times10^{{-3}}}}=\\dfrac{{{lam}}}{{200}}\\text{{ mm}}={ans}\\text{{ mm}}$。",
        [ans + 1, lam / 100, ans / 2],
        unit="mm",
    )


def _sp26_mc(rng: random.Random):
    return mc(
        "关于光的折射与干涉，下列说法正确的有（　　）",
        [
            "光从光密介质射向光疏介质时可能发生全反射",
            "全反射临界角满足 $\\sin C=\\dfrac{1}{n}$",
            "双缝干涉条纹间距与波长成正比",
            "光从一种介质进入另一种介质时频率改变",
        ],
        "ABC",
        "全反射条件 A 对；临界角公式 B 对；Δx=Lλ/d 与 λ 成正比，C 对；频率不变，D 错。",
    )


def _sp26_exp(rng: random.Random):
    return mb(
        "用双缝干涉测光的波长：双缝间距 $d=0.20\\text{ mm}$，双缝到光屏距离 $L=1.00\\text{ m}$，测得第 1 条亮纹到第 6 条亮纹的中心距离为 $x=15.00\\text{ mm}$。",
        [
            sq("相邻亮条纹间距 $\\Delta x$ 为多少？(mm)", "3", 2, "number"),
            sq("所测光波的波长 $\\lambda=\\dfrac{d\\Delta x}{L}$ 为多少？(nm)", "600", 3, "number"),
            sq("若将双缝间距 $d$ 增大，条纹间距将____（变大/变小/不变）", "变小", 2, "text"),
        ],
        "Δx=15.00/5=3.0 mm；λ=dΔx/L=0.20×10⁻³×3.0×10⁻³/1.00=6.0×10⁻⁷ m=600 nm；d 增大 Δx 变小。",
        tags=["科学探究"],
    )


# ---------------- SP-27 电场线与电容器动态 ----------------
def _sp27_m(rng: random.Random):
    k = rng.choice([2, 3])
    return mk(
        f"平行板电容器始终与电源相连，板间电压不变。若将两板间距离变为原来的 $\\dfrac{{1}}{{{k}}}$，则板间电场强度变为原来的多少倍？",
        k,
        f"与电源相连 U 不变，$E=\\dfrac{{U}}{{d}}$，$d'=\\dfrac{{d}}{{{k}}}$ ⇒ $E'={k}E$，变为原来的 ${k}$ 倍。",
        [f"1/{k}", k * k, k - 1],
    )


def _sp27_h(rng: random.Random):
    W, q, U = rng.choice([(1e-4, 1e-5, 10), (2e-4, 1e-5, 20), (3e-4, 1e-5, 30)])
    return mk(
        f"电荷量 $q=1.0\\times10^{{-5}}\\text{{ C}}$ 的正电荷从 A 点移到 B 点，电场力做功 $W={W:g}\\text{{ J}}$，求 A、B 两点间的电势差 $U_{{AB}}$（V）。",
        U,
        f"$U_{{AB}}=\\dfrac{{W}}{{q}}=\\dfrac{{{W:g}}}{{1.0\\times10^{{-5}}}}={U}\\text{{ V}}$。",
        [U * 2, U // 2, 1],
        unit="V",
    )


def _sp27_mc(rng: random.Random):
    return mc(
        "关于静电场与电容器，下列说法正确的有（　　）",
        [
            "沿电场线方向电势逐渐降低",
            "在同一等势面上移动电荷时电场力不做功",
            "电容器充电后与电源断开，增大板间距，板间电场强度不变",
            "电场强度大的地方电势一定高",
        ],
        "ABC",
        "沿场强方向电势降低 A 对；等势面上移动不做功 B 对；断开后 Q 不变，$E=\\dfrac{Q}{\\varepsilon S}$ 对；电势高低与场强大小无必然联系，D 错。",
    )


# ---------------- SP-28 电表改装与电源输出功率 ----------------
def _sp28_m(rng: random.Random):
    U = rng.choice([3, 6, 9])
    Rg, Ig = 100, 0.001
    R = int(U / Ig - Rg)
    return mk(
        f"电流表内阻 $R_g={Rg}\\ \\Omega$，满偏电流 $I_g=1\\text{{ mA}}$。将其改装成量程为 ${U}\\text{{ V}}$ 的电压表，需串联一个多大的电阻？",
        R,
        f"$R=\\dfrac{{U}}{{I_g}}-R_g=\\dfrac{{{U}}}{{0.001}}-{Rg}={R}\\ \\Omega$。",
        [R + 100, R - 100, int(U / Ig)],
        unit="Ω",
    )


def _sp28_h(rng: random.Random):
    E, r, P = rng.choice([(10, 2, 12.5), (6, 1, 9), (12, 3, 12), (8, 2, 8)])
    return mk(
        f"电源电动势 $E={E}\\text{{ V}}$，内阻 $r={r}\\ \\Omega$，外电阻可调，求电源的最大输出功率。",
        P,
        f"当 $R=r$ 时输出功率最大，$P_{{\\max}}=\\dfrac{{E^2}}{{4r}}={P}\\text{{ W}}$。",
        [round(P * 2, 1), round(E * E / r, 1), round(P / 2, 1)],
        unit="W",
    )


def _sp28_exp(rng: random.Random):
    return mb(
        "用伏安法测小灯泡电阻：电压表示数 $U=2.50\\text{ V}$，电流表示数 $I=0.20\\text{ A}$。小灯泡电阻较小，采用电流表外接法。",
        [
            sq("小灯泡的电阻测量值 $R=U/I=$？(Ω)", "12.5", 3, "number"),
            sq("由于电压表分流，电阻测量值比真实值偏____（大/小）", "小", 2, "text"),
            sq("测小阻值电阻应采用电流表____接法（内/外）", "外", 2, "text"),
        ],
        "R=2.50/0.20=12.5 Ω；外接法电压表分流使电流测量值偏大，R 测量偏小；小电阻用外接法误差小。",
        tags=["科学探究"],
    )


def _sp28_mc(rng: random.Random):
    return mc(
        "关于电表改装与伏安法，下列说法正确的有（　　）",
        [
            "给电流表串联电阻可以改装成电压表",
            "测量小电阻时电流表外接法误差较小",
            "电源输出功率最大时外电阻等于内阻",
            "电源输出功率最大时路端电压为零",
        ],
        "ABC",
        "串联分压改装电压表 A 对；外接法适合小电阻，B 对；R=r 时输出功率最大，C 对；此时路端电压为 E/2，D 错。",
    )


# ---------------- SP-29 安培力平衡、霍尔与回旋加速器 ----------------
def _sp29_m(rng: random.Random):
    qm, B, R, v = rng.choice([(1e4, 0.5, 0.4, 2000), (2e4, 0.5, 0.4, 4000), (1e4, 1.0, 0.2, 2000)])
    return mk(
        f"回旋加速器中粒子比荷 $q/m=1.0\\times10^4\\text{{ C/kg}}$，磁感应强度 $B={B}\\text{{ T}}$（或按题设），D 形盒半径 $R={R}\\text{{ m}}$，求粒子获得的最大速度（m/s）。",
        v,
        f"最大速度时轨道半径 $r=R$：$v_m=\\dfrac{{qBR}}{{m}}=(q/m)BR=(q/m)\\times {B}\\times {R}={v}\\text{{ m/s}}$。",
        [v // 2, v * 2, 1000],
        unit="m/s",
    )


def _sp29_h(rng: random.Random):
    return mk(
        "倾角 $37^\\circ$ 的光滑斜面上垂直放置一根质量 $m=0.06\\text{ kg}$、长 $L=0.5\\text{ m}$ 的导体棒，空间有垂直斜面向上的匀强磁场 $B=0.4\\text{ T}$。给导体棒通垂直棒方向的电流使其静止，求电流大小（$g=10\\text{ m/s}^2$）。",
        1.8,
        "$mg\\sin37^\\circ=BIL$，$I=\\dfrac{mg\\sin37^\\circ}{BL}=\\dfrac{0.06\\times10\\times0.6}{0.4\\times0.5}=1.8\\text{ A}$。",
        [1.2, 3.6, 0.9],
        unit="A",
        fig=_fig("force_incline", angle=37, mass=0.06, B=0.4, L=0.5),
    )


def _sp29_mc(rng: random.Random):
    return mc(
        "关于磁场应用，下列说法正确的有（　　）",
        [
            "霍尔元件工作时载流子受到洛伦兹力作用",
            "回旋加速器加速粒子的最大动能与加速电压无关",
            "回旋加速器中的磁场用来加速粒子",
            "电动机利用了通电导体在磁场中受到安培力的原理",
        ],
        "ABD",
        "霍尔效应载流子受洛伦兹力偏转，A 对；最大动能由 R、B 决定与 U 无关，B 对；磁场使粒子回旋偏转，电场才加速，C 错；电动机原理为安培力，D 对。",
    )


# ---------------- SP-30 法拉第电磁感应定律、感生电场 ----------------
def _sp30_m(rng: random.Random):
    n, dphi, dt, E = rng.choice([(100, 0.02, 0.2, 10), (50, 0.01, 0.1, 5), (200, 0.01, 0.2, 10)])
    return mk(
        f"匝数 $n={n}$ 的线圈中，磁通量在 $\\Delta t={dt}\\text{{ s}}$ 内均匀变化 $\\Delta\\Phi={dphi}\\text{{ Wb}}$，求线圈中产生的感应电动势。",
        E,
        f"$E=n\\dfrac{{\\Delta\\Phi}}{{\\Delta t}}={n}\\times\\dfrac{{{dphi}}}{{{dt}}}={E}\\text{{ V}}$。",
        [E * 2, E // 2, n * dphi],
        unit="V",
    )


def _sp30_h(rng: random.Random):
    n, S, rate, E = rng.choice([(50, 0.02, 0.4, 0.4), (100, 0.01, 0.2, 0.2), (100, 0.02, 0.1, 0.2)])
    return mk(
        f"匝数 $n={n}$、面积 $S={S}\\text{{ m}}^2$ 的线圈处在均匀变化的磁场中，磁感应强度变化率为 $\\dfrac{{\\Delta B}}{{\\Delta t}}={rate}\\text{{ T/s}}$，求感应电动势。",
        E,
        f"$E=nS\\dfrac{{\\Delta B}}{{\\Delta t}}={n}\\times {S}\\times {rate}={E}\\text{{ V}}$。",
        [E * 2, round(E / 2, 2), round(n * rate, 2)],
        unit="V",
    )


def _sp30_mc(rng: random.Random):
    return mc(
        "关于电磁感应现象，下列说法正确的有（　　）",
        [
            "穿过闭合回路的磁通量发生变化时会产生感应电流",
            "自感现象属于电磁感应现象",
            "涡流可用于电磁炉加热",
            "感应电动势大小与磁通量变化率无关",
        ],
        "ABC",
        "磁通量变化产生感应电流 A 对；自感是电磁感应，B 对；涡流加热应用 C 对；E=nΔΦ/Δt 与变化率有关，D 错。",
    )


# ---------------- SP-31 变压器与远距离输电 ----------------
def _sp31_m(rng: random.Random):
    P_kW, U_kV, R, loss_kW, I = rng.choice([(100, 10, 10, 1, 10), (200, 20, 4, 0.4, 10), (200, 10, 5, 2, 20)])
    return mk(
        f"某电站输送功率 $P={P_kW}\\text{{ kW}}$，输电电压 $U={U_kV}\\text{{ kV}}$，输电线总电阻 $R={R}\\ \\Omega$，求输电线上损耗的功率（kW）。",
        loss_kW,
        f"$I=\\dfrac{{P}}{{U}}={I}\\text{{ A}}$，$\\Delta P=I^2R={I}^2\\times {R}\\text{{ W}}={loss_kW}\\text{{ kW}}$。",
        [loss_kW * 2, round(loss_kW / 2, 2), round(I * R / 1000, 3)],
        unit="kW",
    )


def _sp31_h(rng: random.Random):
    return mk(
        "理想变压器原线圈接 $U_1=220\\text{ V}$ 交流电，原、副线圈匝数分别为 $n_1=1100$、$n_2=110$，副线圈接 $R=11\\ \\Omega$ 的电阻。求原线圈中的电流 $I_1$。",
        0.2,
        "U₂=22 V，I₂=U₂/R=2 A，P=U₂I₂=44 W，理想变压器 P₁=P₂ ⇒ I₁=P/U₁=0.2 A。",
        [2, 0.4, 0.1],
        unit="A",
        fig=_fig("transformer", n1=1100, n2=110, U1=220),
    )


def _sp31_mc(rng: random.Random):
    return mc(
        "关于变压器与远距离输电，下列说法正确的有（　　）",
        [
            "变压器只能改变交变电流的电压，不能改变恒定电流电压",
            "远距离输电采用高压可以减小输电线上的功率损耗",
            "理想变压器原、副线圈中电流的频率相同",
            "升压变压器的副线圈电流一定大于原线圈电流",
        ],
        "ABC",
        "变压器原理为电磁感应，A 对；高压输电减小 I 从而减小线损，B 对；变压器不改变频率，C 对；升压变压器副线圈电流小于原线圈，D 错。",
    )


# ---------------- SP-32 热力学第一定律与油膜法 ----------------
def _sp32_m(rng: random.Random):
    Q, W, dU = rng.choice([(200, 80, 120), (300, 120, 180), (150, 60, 90), (240, 100, 140)])
    return mk(
        f"一定质量的气体吸收热量 $Q={Q}\\text{{ J}}$，同时对外做功 $W={W}\\text{{ J}}$，求气体内能的增加量 $\\Delta U$。",
        dU,
        f"热力学第一定律 $\\Delta U=Q-W={Q}-{W}={dU}\\text{{ J}}$。",
        [Q + W, W, dU + 20],
        unit="J",
    )


def _sp32_h(rng: random.Random):
    V, S, ans = rng.choice([("1.0×10^{-10}", "0.10", 1), ("2.0×10^{-10}", "0.20", 1), ("1.0×10^{-10}", "0.05", 2)])
    return mk(
        f"用油膜法估测油酸分子大小：一滴油酸酒精溶液中纯油酸的体积 $V={V}\\text{{ m}}^3$，在水面上散开形成的单分子油膜面积 $S={S}\\text{{ m}}^2$，求油酸分子的直径（以 nm 为单位）。",
        ans,
        f"$d=\\dfrac{{V}}{{S}}={ans}\\times10^{{-9}}\\text{{ m}}={ans}\\text{{ nm}}$。",
        [ans * 2, ans / 2, 10],
        unit="nm",
    )


def _sp32_exp(rng: random.Random):
    return mb(
        "用油膜法估测油酸分子的大小：向浅盘水面撒痱子粉，滴入一滴油酸酒精溶液（含纯油酸 $V=1.0\\times10^{-10}\\text{ m}^3$），待油膜稳定后用方格纸测得油膜面积 $S=0.10\\text{ m}^2$。",
        [
            sq("估算油酸分子的直径 $d=V/S=$？(nm)", "1", 3, "number"),
            sq("该实验将油膜视为____排列的单分子层（紧密/疏松）", "紧密", 2, "text"),
            sq("若痱子粉撒得过厚，测得分子直径将偏____（大/小）", "大", 2, "text"),
        ],
        "d=1.0×10⁻¹⁰/0.10=1.0×10⁻⁹ m=1 nm；油膜按紧密单分子层处理；痱子粉过厚阻碍油酸展开，面积偏小，直径偏大。",
        tags=["科学探究"],
    )


def _sp32_mc(rng: random.Random):
    return mc(
        "关于热学基本规律，下列说法正确的有（　　）",
        [
            "做功和热传递都可以改变物体的内能",
            "气体对外做功，其内能一定减少",
            "热量不能自发地从低温物体传到高温物体",
            "第一类永动机违反能量守恒定律，因而不可能制成",
        ],
        "ACD",
        "改变内能两种方式 A 对；气体对外做功同时吸热时内能可能不变或增大，B 错；热力学第二定律表述 C 对；第一类永动机违背能量守恒，D 对。",
    )


# ---------------- SP-33 气体状态方程与变质量模型 ----------------
def _sp33_m(rng: random.Random):
    k = rng.choice([2, 3, 4])
    return mk(
        f"一定质量的理想气体做等温变化，初始压强 $p_1=1.0\\times10^5\\text{{ Pa}}$，体积 $V_1=6\\text{{ L}}$。若体积压缩为 $V_2=\\dfrac{{6}}{{{k}}}\\text{{ L}}$，求末压强（以 $10^5\\text{{ Pa}}$ 为单位）。",
        k,
        f"等温变化 $p_1V_1=p_2V_2$，$p_2={k}\\times10^5\\text{{ Pa}}$。",
        [k + 1, k * k, 1],
    )


def _sp33_h(rng: random.Random):
    m = rng.choice([10, 20, 30])
    ans = round(1 + m / 100, 2)
    return mk(
        f"竖直放置的气缸截面积 $S=0.01\\text{{ m}}^2$，活塞质量 $m={m}\\text{{ kg}}$，外界大气压 $p_0=1.0\\times10^5\\text{{ Pa}}$（$g=10\\text{{ m/s}}^2$）。求活塞静止时封闭气体的压强（以 $10^5\\text{{ Pa}}$ 为单位）。",
        ans,
        f"$p=p_0+\\dfrac{{mg}}{{S}}=1.0\\times10^5+\\dfrac{{{m}\\times10}}{{0.01}}\\text{{ Pa}}={ans}\\times10^5\\text{{ Pa}}$。",
        [round(ans + 0.1, 2), round(1 - m / 100, 2), 1],
    )


def _sp33_mc(rng: random.Random):
    return mc(
        "关于理想气体状态变化，下列说法正确的有（　　）",
        [
            "一定质量的理想气体满足 $\\dfrac{pV}{T}=$常量",
            "等温压缩时气体压强增大",
            "等容升温时气体压强增大",
            "气体压强只由气体分子数目决定",
        ],
        "ABC",
        "理想气体状态方程 A 对；等温压缩 V 减小 p 增大，B 对；等容升温 p 增大，C 对；压强还与温度和体积有关，D 错。",
    )


# ---------------- SP-34 光电效应、原子能级与半衰期 ----------------
def _sp34_m(rng: random.Random):
    m0, n = rng.choice([(8, 2), (16, 2), (16, 3), (32, 3), (8, 3)])
    ans = m0 // (2**n)
    return mk(
        f"某种放射性同位素质量为 ${m0}\\text{{ g}}$，经过 ${n}$ 个半衰期后还剩多少克？",
        ans,
        f"剩余质量 $m=m_0\\left(\\dfrac12\\right)^n={m0}\\times\\left(\\dfrac12\\right)^{n}={ans}\\text{{ g}}$。",
        [ans * 2, m0 // 2, ans + 1],
        unit="g",
    )


def _sp34_h(rng: random.Random):
    return mk(
        "氢原子处于 $n=3$ 能级向 $n=2$ 能级跃迁，辐射光子的能量为多少 eV？（已知 $E_n=-\\dfrac{13.6}{n^2}\\text{ eV}$）",
        1.89,
        "$E_3=-1.51\\text{ eV}$，$E_2=-3.40\\text{ eV}$，$\\Delta E=E_3-E_2=1.89\\text{ eV}$。",
        [3.4, 1.51, 2.55],
        unit="eV",
    )


def _sp34_exp(rng: random.Random):
    return mb(
        "光电效应实验中，用光子能量为 $2.5\\text{ eV}$ 的光照射逸出功为 $2.0\\text{ eV}$ 的某金属表面。",
        [
            sq("光电子的最大初动能 $E_{km}=$？(eV)", "0.5", 3, "number"),
            sq("只增大入射光强度，光电子的最大初动能____（增大/减小/不变）", "不变", 2, "text"),
            sq("为使该金属发生光电效应的遏止电压 $U_c=$？(V)", "0.5", 3, "number"),
        ],
        "Ekmax=2.5-2.0=0.5 eV；最大初动能只由频率决定与光强无关；eUc=Ekmax ⇒ Uc=0.5 V。",
        tags=["科学探究"],
    )


def _sp34_mc(rng: random.Random):
    return mc(
        "关于原子物理与光电效应，下列说法正确的有（　　）",
        [
            "光电效应现象表明光具有粒子性",
            "氢原子跃迁吸收或辐射光子的能量必须等于两能级差",
            "半衰期是统计规律，对大量原子核才适用",
            "重核裂变过程质量亏损，质量不守恒",
        ],
        "ABC",
        "光电效应说明光具有粒子性 A 对；玻尔理论能级差 B 对；半衰期统计性 C 对；裂变质量亏损但质量数守恒、能量守恒，并非质量不守恒（相对论质能），D 错。",
    )


# ---------------- 注册表 ----------------
TEMPLATES = []
TEMPLATES.append(("SP-01", "basic", 1, 80, "number", "m", _sp01_area))
TEMPLATES += pair("SP-01", _sp01_m, _sp01_h, 1, m_unit="m", h_unit="m")
TEMPLATES += pair("SP-02", _sp02_m, _sp02_h, 1, m_unit="N", h_unit="N")
TEMPLATES += pair("SP-03", _sp03_m, _sp03_h, 1, m_unit="m/s^2", h_unit="N")
TEMPLATES += pair("SP-04", _sp04_m, _sp04_h, 2, m_unit="m", h_unit="s")
TEMPLATES += pair("SP-05", _sp05_m, _sp05_h, 2, m_unit="N", h_unit="N")
TEMPLATES += pair("SP-06", _sp06_m, _sp06_h, 2)
TEMPLATES += pair("SP-07", _sp07_m, _sp07_h, 2, m_unit="m/s", h_unit="m")
TEMPLATES += pair("SP-08", _sp08_m, _sp08_h, 2, m_unit="N", h_unit="m/s")
TEMPLATES += pair("SP-09", _sp09_m, _sp09_h, 3, m_unit="N", h_unit="m")
TEMPLATES += pair("SP-10", _sp10_m, _sp10_h, 3, m_unit="V", h_unit="W")
TEMPLATES += pair("SP-11", _sp11_m, _sp11_h, 3, m_unit="m", h_unit="10^-4 T")
TEMPLATES += pair("SP-12", _sp12_m, _sp12_h, 3, m_unit="m/s", h_unit="m")
TEMPLATES += pair("SP-13", _sp13_m, _sp13_h, 3, m_unit="V", h_unit="J")
TEMPLATES += pair("SP-14", _sp14_m, _sp14_h, 3, m_unit="V", h_unit="V")
TEMPLATES += pair("SP-15", _sp15_m, _sp15_h, 4, m_unit="eV", h_style="essay_multi_part")
TEMPLATES += pair("SP-16", _sp16_m, _sp16_h, 1, m_unit="m", h_unit="m")
TEMPLATES += pair("SP-17", _sp17_m, _sp17_h, 1, m_unit="N", h_unit="N")
TEMPLATES += pair("SP-18", _sp18_m, _sp18_h, 1, m_unit="N", h_unit="N")
TEMPLATES += pair("SP-19", _sp19_m, _sp19_h, 2, m_unit="s", h_unit="s")
TEMPLATES += pair("SP-20", _sp20_m, _sp20_h, 2, m_unit="rad/s", h_unit="N")
TEMPLATES += pair("SP-21", _sp21_m, _sp21_h, 2)
TEMPLATES += pair("SP-22", _sp22_m, _sp22_h, 2, m_unit="m/s", h_unit="m")
TEMPLATES += pair("SP-23", _sp23_m, _sp23_h, 2, m_unit="m", h_unit="m/s")
TEMPLATES += pair("SP-24", _sp24_m, _sp24_h, 2, m_unit="s", h_unit="m/s")
TEMPLATES += pair("SP-25", _sp25_m, _sp25_h, 4, m_unit="Hz", h_unit="s")
TEMPLATES += pair("SP-26", _sp26_m, _sp26_h, 4, m_unit="10^8 m/s", h_unit="mm")
TEMPLATES += pair("SP-27", _sp27_m, _sp27_h, 3, h_unit="V")
TEMPLATES += pair("SP-28", _sp28_m, _sp28_h, 3, m_unit="Ω", h_unit="W")
TEMPLATES += pair("SP-29", _sp29_m, _sp29_h, 3, m_unit="m/s", h_unit="A")
TEMPLATES += pair("SP-30", _sp30_m, _sp30_h, 3, m_unit="V", h_unit="V")
TEMPLATES += pair("SP-31", _sp31_m, _sp31_h, 3, m_unit="kW", h_unit="A")
TEMPLATES += pair("SP-32", _sp32_m, _sp32_h, 4, m_unit="J", h_unit="nm")
TEMPLATES += pair("SP-33", _sp33_m, _sp33_h, 4)
TEMPLATES += pair("SP-34", _sp34_m, _sp34_h, 4, m_unit="g", h_unit="eV")

# 34 套真多选（力学图像、电磁感应、交流电、光电效应等全覆盖，2–3 正确项）
_MC = {
    "SP-01": _sp01_mc, "SP-02": _sp02_mc, "SP-03": _sp03_mc, "SP-04": _sp04_mc, "SP-05": _sp05_mc,
    "SP-06": _sp06_mc, "SP-07": _sp07_mc, "SP-08": _sp08_mc, "SP-09": _sp09_mc, "SP-10": _sp10_mc,
    "SP-11": _sp11_mc, "SP-12": _sp12_mc, "SP-13": _sp13_mc, "SP-14": _sp14_mc, "SP-15": _sp15_mc,
    "SP-16": _sp16_mc, "SP-17": _sp17_mc, "SP-18": _sp18_mc, "SP-19": _sp19_mc, "SP-20": _sp20_mc,
    "SP-21": _sp21_mc, "SP-22": _sp22_mc, "SP-23": _sp23_mc, "SP-24": _sp24_mc, "SP-25": _sp25_mc,
    "SP-26": _sp26_mc, "SP-27": _sp27_mc, "SP-28": _sp28_mc, "SP-29": _sp29_mc, "SP-30": _sp30_mc,
    "SP-31": _sp31_mc, "SP-32": _sp32_mc, "SP-33": _sp33_mc, "SP-34": _sp34_mc,
}
for _code, _fn in _MC.items():
    TEMPLATES.append((_code, "medium", 1, 50, "multi_choice", "", _fn))

# 12 个高中物理必做实验（多空实验题）
_EXP = [
    ("SP-01", _sp01_exp), ("SP-03", _sp03_exp), ("SP-04", _sp04_exp),
    ("SP-07", _sp07_exp), ("SP-08", _sp08_exp), ("SP-10", _sp10_exp), ("SP-14", _sp14_exp),
    ("SP-24", _sp24_exp), ("SP-26", _sp26_exp), ("SP-28", _sp28_exp), ("SP-32", _sp32_exp),
    ("SP-34", _sp34_exp),
]
for _code, _fn in _EXP:
    TEMPLATES.append((_code, "medium", 1, 60, "experiment", "", _fn))
# Independent inverse, energy, measurement and equal-output problems.
TEMPLATES += pair("SP-10", _sp10_internal, _sp10_intercept, 3, m_unit="Ω", h_unit="V")
TEMPLATES += pair("SP-10", _sp10_heat, _sp10_equal_power, 3, m_unit="J", h_unit="Ω")
TEMPLATES.append(("SP-10", "medium", 3, 52, "multi_choice", "", _sp10_mc_2))
