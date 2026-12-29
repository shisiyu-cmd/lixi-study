"""初中物理 30 节点 · 中档 + 压轴模板 + 8 大必做实验多空题（Phase 2 全量覆盖）。"""

from __future__ import annotations

import random

from .common import mb, mk, mp, pair, sq

G = 10


def _fig(fig_type: str, **params):
    return {"type": fig_type, "params": params, "strict_match": True}


# ---------------- JP-01 光的反射、折射与凸透镜成像 ----------------
def _jp01_m(rng: random.Random):
    f, u, v = rng.choice([(10, 20, 20), (10, 30, 15), (15, 30, 30)])
    return mk(
        f"凸透镜焦距 $f={f}\\text{{ cm}}$，将物体放在距透镜 $u={u}\\text{{ cm}}$ 处，求像距 $v$。",
        v,
        f"由透镜成像规律或公式 $\\dfrac1u+\\dfrac1v=\\dfrac1f$，得 $v=\\dfrac{{uf}}{{u-f}}={v}\\text{{ cm}}$。",
        [v + 5, v // 2, u],
        unit="cm",
        fig=_fig("convex_lens", u=u, f=f),
    )


def _jp01_h(rng: random.Random):
    f, u, v = 10, 5, 10
    return mk(
        f"凸透镜焦距 $f={f}\\text{{ cm}}$，物体位于透镜前 $u={u}\\text{{ cm}}$ 处，求所成像的像距大小（虚像）。",
        v,
        f"$u<f$ 时成正立放大虚像，$\\dfrac1u+\\dfrac1v=\\dfrac1f$ 得 $v=-10\\text{{ cm}}$，像距大小为 ${v}\\text{{ cm}}$。",
        [5, 20, 15],
        unit="cm",
        fig=_fig("convex_lens", u=u, f=f),
    )


def _jp01_exp(rng: random.Random):
    return mb(
        "在“探究凸透镜成像规律”实验中，凸透镜焦距为 10 cm，光具座上依次放置蜡烛、凸透镜和光屏，并调整三者中心在同一高度。",
        [
            sq("当物距 $u=30\\text{ cm}$ 时，光屏上成倒立、缩小的____像（实/虚）", "实", 2, "text"),
            sq("上题中将蜡烛与光屏位置对调（物距 15 cm），所成像的性质是倒立、放大的____像", "实", 2, "text"),
            sq("当物距 $u=6\\text{ cm}$ 时，光屏上能否承接到像？（填“能”或“不能”）", "不能", 2, "text"),
        ],
        "u>2f 成倒立缩小实像；物距 15 cm 在 f 与 2f 之间成倒立放大实像；u<f 成正立放大虚像，光屏不能承接。",
        tags=["科学探究"],
        fig=_fig("convex_lens", u=30, f=10),
    )


# ---------------- JP-02 物态变化、比热容与热值 ----------------
def _jp02_m(rng: random.Random):
    m, dt = rng.choice([(2, 20), (5, 10), (1, 20), (2, 10)])
    ans = round(4.2e3 * m * dt / 1e5, 2)
    return mk(
        f"质量为 ${m}\\text{{ kg}}$ 的水温度升高 ${dt}\\text{{ ℃}}$，求水吸收的热量（以 $10^5\\text{{ J}}$ 为单位，$c_{{水}}=4.2\\times10^3\\text{{ J/(kg·℃)}}$）。",
        ans,
        f"$Q_{{吸}}=cm\\Delta t=4.2\\times10^3\\times {m}\\times {dt}={ans}\\times10^5\\text{{ J}}$。",
        [round(ans * 2, 2), round(ans / 2, 2), ans + 1],
    )


def _jp02_h(rng: random.Random):
    m = rng.choice([0.1, 0.2, 0.5])
    ans = round(3.0e7 * m / 1e6, 1)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"完全燃烧 ${m}\\text{{ kg}}$ 的某种燃料（热值 $q=3.0\\times10^7\\text{{ J/kg}}$），放出的热量是多少（以 $10^6\\text{{ J}}$ 为单位）？",
        ans,
        f"$Q_{{放}}=mq=3.0\\times10^7\\times {m}={ans}\\times10^6\\text{{ J}}$。",
        [ans * 2, ans / 2, 30],
    )


# ---------------- JP-03 速度计算、二力平衡与摩擦力 ----------------
def _jp03_m(rng: random.Random):
    s, t, v = rng.choice([(120, 20, 6), (240, 30, 8), (360, 60, 6), (180, 30, 6)])
    return mk(
        f"汽车在平直公路上 ${t}\\text{{ s}}$ 内行驶了 ${s}\\text{{ m}}$，求它的平均速度。",
        v,
        f"$v=\\dfrac{{s}}{{t}}=\\dfrac{{{s}}}{{{t}}}={v}\\text{{ m/s}}$。",
        [v + 2, s - t, v * 2],
        unit="m/s",
    )


def _jp03_h(rng: random.Random):
    F, F2 = rng.choice([(8, 12), (10, 15), (12, 20)])
    return mk(
        f"物体在水平面上受水平拉力 $F={F}\\text{{ N}}$ 作用时做匀速直线运动；现把拉力增大到 ${F2}\\text{{ N}}$，物体仍在地面上滑动，求此时物体受到的滑动摩擦力大小。",
        F,
        "匀速时滑动摩擦力 $f=F=" + f"{F}\\text{{ N}}$；滑动摩擦力大小只与压力和接触面粗糙程度有关，拉力增大后仍为 ${F}\\text{{ N}}$。",
        [F2, F2 - F, F * 2],
        unit="N",
    )


# ---------------- JP-04 密度测量实验与密度计算 ----------------
def _jp04_m(rng: random.Random):
    m, V, rho = rng.choice([(270, 100, 2.7), (540, 200, 2.7), (178, 20, 8.9), (89, 10, 8.9)])
    return mk(
        f"某金属块质量 $m={m}\\text{{ g}}$，体积 $V={V}\\text{{ cm}}^3$，求它的密度。",
        rho,
        f"$\\rho=\\dfrac{{m}}{{V}}=\\dfrac{{{m}}}{{{V}}}={rho}\\text{{ g/cm}}^3$。",
        [rho * 2, round(rho / 2, 2), V / 100],
        unit="g/cm^3",
    )


def _jp04_h(rng: random.Random):
    m, V, rho = rng.choice([(540, 300, 2.7), (270, 150, 2.7), (890, 150, 8.9)])
    hollow = int(V - m / rho)
    return mk(
        f"质量 $m={m}\\text{{ g}}$、体积 $V={V}\\text{{ cm}}^3$ 的铝球（$\\rho_{{铝}}=2.7\\text{{ g/cm}}^3$）是空心的，求空心部分体积（实心铝体积 $=m/\\rho$）。",
        hollow,
        f"实心体积 $V_实=\\dfrac{{{m}}}{{2.7}}={int(m / rho)}\\text{{ cm}}^3$，空心体积 $V_空={V}-{int(m / rho)}={hollow}\\text{{ cm}}^3$。",
        [hollow + 50, V, 50],
        unit="cm^3",
    )


def _jp04_exp(rng: random.Random):
    return mb(
        "用天平和量筒测不规则小石块的密度：天平测得石块质量 $m=54.0\\text{ g}$；量筒中水体积 $V_1=40\\text{ mL}$，放入石块后总体积 $V_2=60\\text{ mL}$。",
        [
            sq("石块的体积 $V=$？(cm³)", "20", 2, "number"),
            sq("石块的密度 $\\rho=$？(g/cm³)", "2.7", 3, "number"),
            sq("若先测石块体积再测质量，石块沾水会使测得密度偏____（大/小）", "大", 2, "text"),
        ],
        "V=60-40=20 cm³；ρ=54/20=2.7 g/cm³；先测体积后沾水使质量偏大，密度偏大。",
        tags=["科学探究"],
    )


# ---------------- JP-05 固体压强、液体压强与大气压 ----------------
def _jp05_m(rng: random.Random):
    m, S, p = rng.choice([(50, 0.04, 12500), (60, 0.04, 15000), (60, 0.05, 12000)])
    return mk(
        f"质量为 ${m}\\text{{ kg}}$ 的人站在水平地面上，双脚与地面接触总面积为 ${S}\\text{{ m}}^2$（$g=10\\text{{ m/s}}^2$），求人对地面的压强。",
        p,
        f"$F=G=mg={m * 10}\\text{{ N}}$，$p=\\dfrac{{F}}{{S}}={p}\\text{{ Pa}}$。",
        [p // 2, p * 2, m * 10],
        unit="Pa",
    )


def _jp05_h(rng: random.Random):
    h = rng.choice([3, 5, 8])
    ans = h
    return mk(
        f"水深 $h={h}\\text{{ m}}$，求水底受到水的压强（以 $10^4\\text{{ Pa}}$ 为单位，$\\rho_{{水}}=1.0\\times10^3\\text{{ kg/m}}^3,g=10\\text{{ N/kg}}$）。",
        ans,
        f"$p=\\rho gh=1.0\\times10^3\\times10\\times {h}={ans}\\times10^4\\text{{ Pa}}$。",
        [h // 2 or 1, h * 2, h + 10],
    )


# ---------------- JP-06 阿基米德原理与浮沉条件 ----------------
def _jp06_m(rng: random.Random):
    V = rng.choice([100, 200, 300])
    F = V / 100
    return mk(
        f"体积为 ${V}\\text{{ cm}}^3$ 的物体浸没在水中，求它受到的浮力大小（$\\rho_{{水}}=1.0\\times10^3\\text{{ kg/m}}^3,g=10\\text{{ N/kg}}$）。",
        F,
        f"$V_排={V}\\times10^{{-6}}\\text{{ m}}^3$，$F_浮=\\rho gV_排=1.0\\times10^3\\times10\\times{V}\\times10^{{-6}}={F}\\text{{ N}}$。",
        [F * 2, F / 2, V / 50],
        unit="N",
    )


def _jp06_h(rng: random.Random):
    G0 = rng.choice([2, 3, 4])
    ans = G0 * 100
    return mk(
        f"重 $G={G0}\\text{{ N}}$ 的木块漂浮在水面上，求木块浸入水中的体积（cm³，$g=10\\text{{ N/kg}},\\rho_{{水}}=1.0\\times10^3\\text{{ kg/m}}^3$）。",
        ans,
        f"漂浮时 $F_浮=G={G0}\\text{{ N}}$，$V_排=\\dfrac{{F_浮}}{{\\rho g}}={G0 * 100}\\text{{ cm}}^3$。",
        [ans * 2, ans // 2, G0 * 10],
        unit="cm^3",
    )


def _jp06_exp(rng: random.Random):
    return mb(
        "探究“浮力大小与哪些因素有关”：将同一铁块分别浸没在水中和盐水中，测力计示数分别为 $F_1=1.5\\text{ N}$、$F_2=1.3\\text{ N}$；铁块在空气中称重 $G=3.0\\text{ N}$。",
        [
            sq("铁块在水中受到的浮力 $F_{浮水}=$？(N)", "1.5", 2, "number"),
            sq("铁块在盐水中受到的浮力 $F_{浮盐}=$？(N)", "1.7", 2, "number"),
            sq("比较两次浮力可知，在其他条件相同时，液体密度越大，浮力越____", "大", 2, "text"),
        ],
        "F浮水=G-F1=3.0-1.5=1.5 N；F浮盐=3.0-1.3=1.7 N；盐水密度大，浮力大。",
        tags=["科学探究"],
    )


# ---------------- JP-07 杠杆平衡与滑轮组机械效率 ----------------
def _jp07_m(rng: random.Random):
    F2, L2, L1, ans = rng.choice([(30, 0.2, 0.5, 12), (40, 0.15, 0.6, 10), (20, 0.3, 0.4, 15)])
    return mk(
        f"杠杆平衡时，阻力 $F_2={F2}\\text{{ N}}$，阻力臂 $L_2={L2}\\text{{ m}}$，动力臂 $L_1={L1}\\text{{ m}}$，求动力 $F_1$。",
        ans,
        f"$F_1L_1=F_2L_2$，$F_1=\\dfrac{{{F2}\\times {L2}}}{{{L1}}}={ans}\\text{{ N}}$。",
        [ans + 6, ans // 2, F2],
        unit="N",
    )


def _jp07_h(rng: random.Random):
    G0, F, n, eta = rng.choice([(90, 50, 2, 90), (80, 50, 2, 80), (120, 50, 3, 80)])
    return mk(
        f"用承担物重 ${n}$ 段绳子的滑轮组将重 ${G0}\\text{{ N}}$ 的物体匀速提升，拉力 $F={F}\\text{{ N}}$，求滑轮组的机械效率（%）。",
        eta,
        f"$\\eta=\\dfrac{{W_有}}{{W_总}}\\times100\\%=\\dfrac{{Gh}}{{F\\cdot nh}}=\\dfrac{{{G0}}}{{{n}\\times {F}}}\\times100\\%={eta}\\%$。",
        [eta - 10, 100 - eta, eta + 5],
        unit="%",
    )


# ---------------- JP-08 功、功率与机械能转化 ----------------
def _jp08_m(rng: random.Random):
    F, s = rng.choice([(10, 4), (20, 5), (30, 6), (20, 4)])
    ans = F * s
    return mk(
        f"用 $F={F}\\text{{ N}}$ 的水平拉力使物体沿力的方向移动 $s={s}\\text{{ m}}$，求拉力做的功。",
        ans,
        f"$W=Fs={F}\\times {s}={ans}\\text{{ J}}$。",
        [ans * 2, F + s, ans // 2],
        unit="J",
    )


def _jp08_h(rng: random.Random):
    G0, h, t = rng.choice([(2000, 5, 10), (1000, 5, 10), (2000, 10, 20)])
    ans = G0 * h // t
    return mk(
        f"起重机在 ${t}\\text{{ s}}$ 内将重 ${G0}\\text{{ N}}$ 的物体匀速提升 ${h}\\text{{ m}}$，求起重机的功率。",
        ans,
        f"$W=Gh={G0}\\times {h}={G0 * h}\\text{{ J}}$，$P=\\dfrac{{W}}{{t}}={ans}\\text{{ W}}$。",
        [ans // 2, ans * 2, G0],
        unit="W",
    )


# ---------------- JP-09 串并联电路与欧姆定律 ----------------
def _jp09_m(rng: random.Random):
    R1, R2, I = rng.choice([(5, 15, 0.3), (10, 20, 0.2), (6, 12, 0.5)])
    U = (R1 + R2) * I
    return mk(
        f"电阻 $R_1={R1}\\ \\Omega$ 与 $R_2={R2}\\ \\Omega$ 串联接在 $U={U:g}\\text{{ V}}$ 的电源两端，求电路中的电流。",
        I,
        f"$R_{{总}}={R1}+{R2}={R1 + R2}\\ \\Omega$，$I=\\dfrac{{U}}{{R_{{总}}}}={I}\\text{{ A}}$。",
        [round(I * 2, 2), round(I / 2, 2), R1 + R2],
        unit="A",
    )


def _jp09_h(rng: random.Random):
    R1, R2, U, I = rng.choice([(10, 15, 6, 1), (10, 10, 6, 1.2), (6, 12, 12, 3)])
    return mk(
        f"电阻 $R_1={R1}\\ \\Omega$ 与 $R_2={R2}\\ \\Omega$ 并联接在 $U={U}\\text{{ V}}$ 的电源两端，求干路电流。",
        I,
        f"$I_1=\\dfrac{{U}}{{R_1}}={U / R1:g}\\text{{ A}}$，$I_2=\\dfrac{{U}}{{R_2}}={U / R2:g}\\text{{ A}}$，干路 $I=I_1+I_2={I}\\text{{ A}}$。",
        [round(I * 2, 1), round(I / 2, 2), R1],
        unit="A",
    )


# ---------------- JP-10 滑动变阻器动态电路 ----------------
def _jp10_m(rng: random.Random):
    R0, Rv, U, I = rng.choice([(10, 10, 6, 0.3), (10, 20, 9, 0.3), (15, 15, 9, 0.3)])
    return mk(
        f"定值电阻 $R_0={R0}\\ \\Omega$ 与滑动变阻器串联接在 $U={U}\\text{{ V}}$ 电源上，若变阻器接入电阻为 ${Rv}\\ \\Omega$，求电路中的电流。",
        I,
        f"$I=\\dfrac{{U}}{{R_0+R}}=\\dfrac{{{U}}}{{{R0 + Rv}}}={I}\\text{{ A}}$。",
        [round(I * 2, 2), round(I / 2, 2), R0],
        unit="A",
    )


def _jp10_h(rng: random.Random):
    R0, Rv, U = rng.choice([(10, 20, 6), (10, 30, 8), (15, 15, 9)])
    P = round(U * U / (R0 + Rv), 2)
    return mk(
        f"定值电阻 $R_0={R0}\\ \\Omega$ 与最大阻值 ${Rv}\\ \\Omega$ 的滑动变阻器串联接在 $U={U}\\text{{ V}}$ 电源上。当变阻器接入最大阻值时，求电路消耗的总功率。",
        P,
        f"$R_{{总}}={R0 + Rv}\\ \\Omega$，$P=\\dfrac{{U^2}}{{R_{{总}}}}=\\dfrac{{{U * U}}}{{{R0 + Rv}}}={P}\\text{{ W}}$。",
        [round(P * 2, 2), round(P / 2, 2), R0],
        unit="W",
    )


# ---------------- JP-11 电功率与焦耳定律 ----------------
def _jp11_m(rng: random.Random):
    U, I, P = rng.choice([(6, 0.5, 3), (12, 0.5, 6), (12, 1, 12), (6, 1, 6)])
    return mk(
        f"某用电器两端电压 $U={U}\\text{{ V}}$，通过电流 $I={I}\\text{{ A}}$，求它的电功率。",
        P,
        f"$P=UI={U}\\times {I}={P}\\text{{ W}}$。",
        [P * 2, P // 2, U + I],
        unit="W",
    )


def _jp11_h(rng: random.Random):
    I, t = rng.choice([(2, 60), (3, 60), (2, 120), (1, 300)])
    Q = I * I * 10 * t
    return mk(
        f"阻值为 $R=10\\ \\Omega$ 的电阻通过电流 $I={I}\\text{{ A}}$，通电 ${t}\\text{{ s}}$，求产生的热量（$Q=I^2Rt$）。",
        Q,
        f"$Q=I^2Rt={I}^2\\times10\\times {t}={Q}\\text{{ J}}$。",
        [Q * 2, Q // 2, I * 10 * t],
        unit="J",
    )


def _jp11_exp(rng: random.Random):
    return mb(
        "测量小灯泡的电功率：小灯泡额定电压 2.5 V，按电路图连接后闭合开关，移动滑片使电压表示数为 2.5 V，此时电流表示数为 0.24 A。",
        [
            sq("小灯泡的额定功率 $P=$？(W)", "0.6", 3, "number"),
            sq("此时小灯泡的电阻 $R=U/I$ 约为多少？(Ω，保留一位小数)", "10.4", 2, "number"),
            sq("连接电路时开关应处于____状态（断开/闭合）", "断开", 2, "text"),
        ],
        "P=2.5×0.24=0.6 W；R=2.5/0.24≈10.4 Ω；连接电路时开关必须断开。",
        tags=["科学探究"],
    )


# ---------------- JP-12 电磁铁、电动机与电磁感应 ----------------
def _jp12_m(rng: random.Random):
    return mk(
        "通电导体在磁场中受力方向与电流方向和磁场方向都有关。若只改变电流方向，受力方向改变；若同时改变电流方向和磁场方向，受力方向相对原来如何变化？（填“相同”或“相反”）",
        "相同",
        "只改变一个因素，受力方向改变；同时改变电流方向和磁场方向两个因素，受力方向与原来相同。",
        ["相反", "不变", "无法判断"],
        answer_kind="text",
    )


def _jp12_h(rng: random.Random):
    return mk(
        "闭合电路的一部分导体在磁场中做切割磁感线运动时，电路中会产生感应电流，这一现象叫____。",
        "电磁感应",
        "闭合电路的一部分导体做切割磁感线运动产生感应电流的现象称为电磁感应（法拉第电磁感应现象）。",
        ["电流的磁效应", "通电导体受力"],
        answer_kind="text",
    )


# ---------------- JP-13 刻度尺估读、平均速度与图像 ----------------
def _jp13_m(rng: random.Random):
    s, t = rng.choice([(100, 12.5), (200, 25), (90, 15), (150, 20)])
    ans = round(s / t, 2)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"某同学跑完 ${s}\\text{{ m}}$ 用时 ${t:g}\\text{{ s}}$，求他全程的平均速度。",
        ans,
        f"$v=\\dfrac{{s}}{{t}}=\\dfrac{{{s}}}{{{t:g}}}={ans}\\text{{ m/s}}$。",
        [ans * 2, ans + 1, t],
        unit="m/s",
    )


def _jp13_h(rng: random.Random):
    s1, s2, t1, t2, ans = rng.choice([(10, 18, 2, 3, 5.6), (12, 18, 2, 4, 5), (10, 20, 2, 3, 6)])
    return mk(
        f"汽车前 ${t1}\\text{{ s}}$ 行驶了 ${s1}\\text{{ m}}$，接着 ${t2}\\text{{ s}}$ 又行驶了 ${s2}\\text{{ m}}$，求全程的平均速度。",
        ans,
        f"$v=\\dfrac{{{s1}+{s2}}}{{{t1}+{t2}}}=\\dfrac{{{s1 + s2}}}{{{t1 + t2}}}={ans}\\text{{ m/s}}$。",
        [round((s1 + s2) / t1, 2), round(s2 / t2, 2), ans + 1],
        unit="m/s",
    )


def _jp13_exp(rng: random.Random):
    return mb(
        "测量小车沿斜面下滑的平均速度：斜面长 1.20 m，小车从顶端滑到底端用时 4.0 s，测得前半程用时 2.5 s。",
        [
            sq("小车全程的平均速度 $v=$？(m/s)", "0.3", 2, "number"),
            sq("前半程的平均速度 $v_1=$？(m/s)", "0.24", 2, "number"),
            sq("计算平均速度时必须用____除以对应时间（路程/瞬时速度）", "路程", 2, "text"),
        ],
        "v=1.20/4.0=0.30 m/s；前半程 0.60 m/2.5 s=0.24 m/s；平均速度=总路程÷总时间。",
        tags=["科学探究"],
    )


# ---------------- JP-14 声现象与回声测距 ----------------
def _jp14_m(rng: random.Random):
    t = rng.choice([1, 2, 4])
    d = 340 * t // 2
    return mk(
        f"对着山崖喊一声，经过 ${t}\\text{{ s}}$ 听到回声（声速取 $340\\text{{ m/s}}$），求人离山崖的距离。",
        d,
        f"声音往返路程 $s=vt={340 * t}\\text{{ m}}$，距离 $d=\\dfrac{{s}}{{2}}={d}\\text{{ m}}$。",
        [d * 2, d // 2, 340],
        unit="m",
    )


def _jp14_h(rng: random.Random):
    n, t = rng.choice([(440, 2), (660, 2), (330, 3), (220, 2)])
    f = n // t
    return mk(
        f"音叉在 ${t}\\text{{ s}}$ 内振动了 ${n}$ 次，求它发出声音的频率。",
        f,
        f"$f=\\dfrac{{n}}{{t}}=\\dfrac{{{n}}}{{{t}}}={f}\\text{{ Hz}}$。",
        [n * t, f * 2, f // 2],
        unit="Hz",
    )


# ---------------- JP-15 熔化凝固图像与沸腾实验 ----------------
def _jp15_m(rng: random.Random):
    melt = rng.choice([48, 80, 232])
    return mk(
        f"某物质的温度—时间图像显示：加热过程中，温度升高到 ${melt}\\text{{ ℃}}$ 后保持不变一段时间，然后再升高。该物质的熔点是多少 ℃？",
        melt,
        f"晶体熔化过程中吸热但温度不变，保持不变的温度即熔点 ${melt}\\text{{ ℃}}$。",
        [melt + 10, 0, 100],
        unit="℃",
    )


def _jp15_h(rng: random.Random):
    m, dt, ans = rng.choice([(1, 50, 2.1), (1, 80, 3.36), (2, 50, 4.2)])
    return mk(
        f"质量 ${m}\\text{{ kg}}$ 的水吸热升温 ${dt}\\text{{ ℃}}$，求吸收的热量（以 $10^5\\text{{ J}}$ 为单位，$c_{{水}}=4.2\\times10^3\\text{{ J/(kg·℃)}}$）。",
        ans,
        f"$Q=cm\\Delta t=4.2\\times10^3\\times {m}\\times {dt}={ans}\\times10^5\\text{{ J}}$。",
        [round(ans * 2, 2), round(ans / 2, 2), ans + 1],
    )


def _jp15_exp(rng: random.Random):
    return mb(
        "探究水沸腾时温度变化的特点：用酒精灯加热烧杯中的水，每隔 1 min 记录一次温度，水沸腾后继续加热 3 min。",
        [
            sq("水沸腾时，继续加热温度计的示数将____（升高/不变/降低）", "不变", 2, "text"),
            sq("实验中测得水的沸点为 98 ℃，说明当地的大气压____（高于/低于）1 标准大气压", "低于", 2, "text"),
            sq("水沸腾过程中气泡在上升过程中逐渐变____（大/小）", "大", 2, "text"),
        ],
        "液体沸腾时吸热但温度不变；沸点随气压降低而降低，98℃<100℃ 说明气压低于标准大气压；沸腾时气泡上升变大。",
        tags=["科学探究"],
    )


# ---------------- JP-16 光的直线传播与平面镜成像 ----------------
def _jp16_m(rng: random.Random):
    d = rng.choice([2, 3, 5])
    return mk(
        f"物体到平面镜的距离为 ${d}\\text{{ m}}$，求物体与它在镜中所成的像之间的距离。",
        2 * d,
        f"平面镜成像时像与物到镜面距离相等，故物像距离 $=2\\times {d}={2 * d}\\text{{ m}}$。",
        [d, 4 * d, d + 2],
        unit="m",
    )


def _jp16_h(rng: random.Random):
    d, s, h, ans = rng.choice([(2, 0.5, 4, 1), (1, 0.5, 6, 3), (2, 1, 3, 1.5)])
    return mk(
        f"小孔成像实验中，物体到小孔距离 ${d}\\text{{ m}}$，小孔到光屏距离 ${s}\\text{{ m}}$，物体高 ${h}\\text{{ m}}$，求像高。",
        ans,
        f"由相似三角形，$\\dfrac{{h'}}{{h}}=\\dfrac{{{s}}}{{{d}}}$，$h'={h}\\times\\dfrac{{{s}}}{{{d}}}={ans}\\text{{ m}}$。",
        [ans * 2, ans / 2, h],
        unit="m",
    )


# ---------------- JP-17 凸透镜成像应用与动态移动 ----------------
def _jp17_m(rng: random.Random):
    f, u, v = rng.choice([(10, 15, 30), (10, 30, 15), (15, 20, 60)])
    return mk(
        f"凸透镜焦距 $f={f}\\text{{ cm}}$，物距 $u={u}\\text{{ cm}}$，求像距 $v$。",
        v,
        f"$\\dfrac1u+\\dfrac1v=\\dfrac1f$，$v=\\dfrac{{uf}}{{u-f}}={v}\\text{{ cm}}$。",
        [v // 2, v + 10, u],
        unit="cm",
        fig=_fig("convex_lens", u=u, f=f),
    )


def _jp17_h(rng: random.Random):
    f, u, v = 10, 15, 30
    ans = 2
    return mk(
        f"凸透镜焦距 $f={f}\\text{{ cm}}$，物体位于距透镜 $u={u}\\text{{ cm}}$ 处，求所成实像的放大率（像高与物高之比）。",
        ans,
        f"$v={v}\\text{{ cm}}$，放大率 $=\\dfrac{{v}}{{u}}=\\dfrac{{{v}}}{{{u}}}={ans}$。",
        [1, 0.5, 3],
        fig=_fig("convex_lens", u=u, f=f),
    )


# ---------------- JP-18 重力与弹簧测力计 ----------------
def _jp18_m(rng: random.Random):
    m, G0 = rng.choice([(0.2, 2), (0.5, 5), (2, 20), (1.5, 15)])
    return mk(
        f"质量 $m={m}\\text{{ kg}}$ 的物体受到的重力是多少（$g=10\\text{{ N/kg}}$）？",
        G0,
        f"$G=mg={m}\\times10={G0}\\text{{ N}}$。",
        [G0 // 2, G0 * 2, m],
        unit="N",
    )


def _jp18_h(rng: random.Random):
    F = rng.choice([3, 4, 5])
    return mk(
        f"弹簧测力计两端同时受到水平方向各 $F={F}\\text{{ N}}$ 的拉力而静止，求弹簧测力计的示数。",
        F,
        "弹簧测力计的示数等于挂钩端受到的拉力大小（另一端固定作用），故示数为 $" + f"{F}\\text{{ N}}$，不是 2F。",
        [2 * F, F // 2, F + 2],
        unit="N",
    )


# ---------------- JP-19 阻力对运动的影响与惯性 ----------------
def _jp19_m(rng: random.Random):
    v = rng.choice([5, 10, 15])
    return mk(
        f"一辆汽车以 ${v}\\text{{ m/s}}$ 做匀速直线运动，若它受到的一切外力同时消失，此后汽车的速度是多少 m/s？",
        v,
        f"由牛顿第一定律，运动物体不受外力时保持原来的速度做匀速直线运动，故仍为 ${v}\\text{{ m/s}}$。",
        [0, v * 2, v + 5],
        unit="m/s",
    )


def _jp19_h(rng: random.Random):
    return mk(
        "让小车从同一斜面的同一高度由静止滑下，分别在毛巾、棉布、木板表面上运动。若水平面绝对光滑（阻力为零），小车将做____运动。",
        "匀速直线",
        "阻力越小滑行越远，推理可知阻力为零时小车将做匀速直线运动。",
        ["加速直线", "静止", "减速直线"],
        answer_kind="text",
    )


# ---------------- JP-20 液体压强与帕斯卡原理 ----------------
def _jp20_m(rng: random.Random):
    h = rng.choice([0.1, 0.2, 0.5])
    ans = int(1.0e3 * 10 * h)
    return mk(
        f"水深 $h={h}\\text{{ m}}$ 处水产生的压强是多少 Pa？（$\\rho_{{水}}=1.0\\times10^3\\text{{ kg/m}}^3,g=10\\text{{ N/kg}}$）",
        ans,
        f"$p=\\rho gh=1.0\\times10^3\\times10\\times {h}={ans}\\text{{ Pa}}$。",
        [ans // 10, ans * 2, 1000],
        unit="Pa",
    )


def _jp20_h(rng: random.Random):
    F1, S1, S2, ans = rng.choice([(100, 0.01, 0.5, 5000), (200, 0.02, 0.4, 4000), (50, 0.01, 0.4, 2000)])
    return mk(
        f"液压机小活塞面积 $S_1={S1}\\text{{ m}}^2$，受压力 $F_1={F1}\\text{{ N}}$；大活塞面积 $S_2={S2}\\text{{ m}}^2$，求大活塞能产生的压力 $F_2$。",
        ans,
        f"由帕斯卡原理 $\\dfrac{{F_1}}{{S_1}}=\\dfrac{{F_2}}{{S_2}}$，$F_2={F1}\\times\\dfrac{{{S2}}}{{{S1}}}={ans}\\text{{ N}}$。",
        [ans * 2, ans // 2, F1],
        unit="N",
    )


# ---------------- JP-21 大气压与流体压强 ----------------
def _jp21_m(rng: random.Random):
    return mk(
        "已知 1 标准大气压 $p_0=1.0\\times10^5\\text{ Pa}$，能支持多高的水柱？（$\\rho_{水}=1.0\\times10^3\\text{ kg/m}^3,g=10\\text{ N/kg}$）",
        10,
        f"$h=\\dfrac{{p_0}}{{\\rho g}}=\\dfrac{{1.0\\times10^5}}{{1.0\\times10^3\\times10}}=10\\text{{ m}}$。",
        [7.6, 5, 15],
        unit="m",
    )


def _jp21_h(rng: random.Random):
    drop = rng.choice([2000, 3000, 5000])
    h = drop // 10
    return mk(
        f"在海拔一定范围内，每升高 10 m 大气压降低 100 Pa。若从山脚到山顶大气压降低了 ${drop}\\text{{ Pa}}$，求山高。",
        h,
        f"每 10 m 降低 100 Pa ⇒ 每米降低 10 Pa，山高 $h=\\dfrac{{{drop}}}{{10}}={h}\\text{{ m}}$。",
        [h * 10, h // 10, drop],
        unit="m",
    )


# ---------------- JP-22 称重法测浮力与密度 ----------------
def _jp22_m(rng: random.Random):
    G0, F = rng.choice([(5, 3), (8, 5), (10, 7), (6, 4)])
    return mk(
        f"物体在空气中称重 $G={G0}\\text{{ N}}$，将其浸没在水中时弹簧测力计示数 $F={F}\\text{{ N}}$，求物体受到的浮力。",
        G0 - F,
        f"称重法：$F_浮=G-F={G0}-{F}={G0 - F}\\text{{ N}}$。",
        [G0 + F, G0 - F + 1, F],
        unit="N",
    )


def _jp22_h(rng: random.Random):
    G0, F, ans = rng.choice([(4, 3, 4), (5, 3, 2.5), (6, 4, 3), (8, 6, 4)])
    return mk(
        f"物体在空气中称重 $G={G0}\\text{{ N}}$，浸没在水中时测力计示数 $F={F}\\text{{ N}}$，求物体的密度（以 $10^3\\text{{ kg/m}}^3$ 为单位，$\\rho_{{水}}=1.0\\times10^3\\text{{ kg/m}}^3,g=10\\text{{ N/kg}}$）。",
        ans,
        f"$F_浮=G-F={G0 - F}\\text{{ N}}$，$V=\\dfrac{{F_浮}}{{\\rho_{{水}}g}}$；$\\rho=\\dfrac{{m}}{{V}}=\\dfrac{{G}}{{G-F}}\\rho_{{水}}={ans}\\times10^3\\text{{ kg/m}}^3$。",
        [ans * 2, round(ans / 2, 2), G0 - F],
    )


# ---------------- JP-23 动能、势能与机械能转化 ----------------
def _jp23_m(rng: random.Random):
    h1, h2 = 1, rng.choice([2, 4, 9])
    return mk(
        f"同一物体分别位于离地 ${h1}\\text{{ m}}$ 和 ${h2}\\text{{ m}}$ 高处，后者重力势能是前者的多少倍？",
        h2,
        f"$E_p=mgh$ 与高度成正比，故 $\\dfrac{{E_{{p2}}}}{{E_{{p1}}}}=\\dfrac{{{h2}}}{{{h1}}}={h2}$。",
        [h2 * 2, h2 // 2, h1],
    )


def _jp23_h(rng: random.Random):
    h = rng.choice([5, 20])
    v = int((2 * G * h) ** 0.5)
    return mk(
        f"物体从高 $h={h}\\text{{ m}}$ 的光滑斜面顶端由静止滑下（$g=10\\text{{ m/s}}^2$），求到达斜面底端时的速度。",
        v,
        f"机械能守恒 $mgh=\\dfrac12mv^2$，$v=\\sqrt{{2gh}}={v}\\text{{ m/s}}$。",
        [v // 2, v + 2, h],
        unit="m/s",
        figure_spec={"type": "force_incline", "params": {"height": h, "smooth": True}, "strict_match": True},
    )


def _jp23_bounce(rng: random.Random):
    mass = rng.choice([200, 300, 400, 500])
    height = rng.choice([100, 150, 200])
    rebound = height * 3 // 5
    energy = mass * height / 10000
    return mp(
        f"用频闪相机记录质量为 {mass} g 的实心橡胶球从静止落下并反弹的过程。"
        f"球心从释放点到首次接触地面下降 {height} cm，离地后又上升 {rebound} cm。"
        "每次接触和离开地面时球心等高，忽略空气阻力和转动，取 g = 10 N/kg。",
        [
            sq("球第一次接触地面前一瞬间的动能是多少？", f"{energy:g} J", 3,
               rubric=[("换算质量和高度的单位", 1), ("用重力势能的减少量求动能", 2)]),
            sq("第一次碰撞损失了多少机械能？举出一种能量去向。", f"{energy*0.4:g} J，部分转化为内能", 4,
               rubric=[("根据反弹高度求离地动能", 2), ("求机械能差", 1), ("说明能量去向", 1)]),
            sq("若每次碰撞后保留的机械能比例相同（以球刚触地时的球心高度为零势能面），"
               "第二次弹起的高度是否超过释放高度的一半？请给出依据。",
               f"没有，第二次上升 {rebound*0.6:g} cm", 5,
               rubric=[("由两次高度求能量保留比例", 2), ("求第二次反弹高度", 2), ("比较并判断", 1)]),
        ],
        f"(1) 下落时重力势能转化为动能。动能为 {mass/1000:g} × 10 × {height/100:g} = {energy:g} J。\n"
        f"(2) 由上升高度得离地动能为 {mass/1000:g} × 10 × {rebound/100:g} = {energy*0.6:g} J。"
        f"两次动能相差 {energy*0.4:g} J，其中一部分转化为球和地面的内能。\n"
        f"(3) 质量及重力加速度不变，保留比例等于高度比 {rebound}/{height} = 0.6。"
        f"第二次上升 {rebound} × 0.6 = {rebound*0.6:g} cm，低于 {height/2:g} cm。",
    )


# ---------------- JP-24 动滑轮与机械效率实验 ----------------
def _jp24_m(rng: random.Random):
    G0, F = rng.choice([(60, 30), (100, 50), (120, 60), (80, 40)])
    return mk(
        f"不计动滑轮重和摩擦，用动滑轮提升重 $G={G0}\\text{{ N}}$ 的物体，求所需拉力 $F$。",
        F,
        f"动滑轮由 2 段绳子承担物重，$F=\\dfrac{{G}}{{2}}={F}\\text{{ N}}$。",
        [G0, G0 * 2, F * 2],
        unit="N",
    )


def _jp24_h(rng: random.Random):
    G0, F, n, eta = rng.choice([(90, 60, 2, 75), (80, 50, 2, 80), (120, 80, 2, 75)])
    return mk(
        f"用承担物重 ${n}$ 段绳子的滑轮组将重 ${G0}\\text{{ N}}$ 的物体匀速提升，拉力 $F={F}\\text{{ N}}$，求机械效率（%）。",
        eta,
        f"$\\eta=\\dfrac{{Gh}}{{F\\cdot nh}}\\times100\\%=\\dfrac{{{G0}}}{{{n}\\times {F}}}\\times100\\%={eta}\\%$。",
        [eta - 10, 100 - eta, eta + 5],
        unit="%",
    )


def _jp24_exp(rng: random.Random):
    return mb(
        "测量滑轮组的机械效率：用 1 个动滑轮和 1 个定滑轮组成承担物重 2 段绳子的滑轮组，提升重 $G=4.0\\text{ N}$ 的钩码，钩码上升 $h=0.10\\text{ m}$，弹簧测力计示数 $F=2.5\\text{ N}$。",
        [
            sq("有用功 $W_有=$？(J)", "0.4", 2, "number"),
            sq("总功 $W_总=$？(J)", "0.5", 2, "number"),
            sq("滑轮组机械效率 $\\eta=$？(%)", "80", 3, "number"),
        ],
        "W有=Gh=0.40 J；绳端移动 s=2h=0.20 m，W总=Fs=0.50 J；η=0.40/0.50=80%。",
        tags=["科学探究"],
    )


# ---------------- JP-25 内能与热量计算 ----------------
def _jp25_m(rng: random.Random):
    W = rng.choice([50, 100, 200])
    return mk(
        f"用力反复弯折铁丝，克服摩擦做功 ${W}\\text{{ J}}$，若这些功全部转化为铁丝的内能，铁丝的内能增加多少？",
        W,
        f"做功改变内能，$\\Delta U=W={W}\\text{{ J}}$。",
        [W * 2, W // 2, 0],
        unit="J",
    )


def _jp25_h(rng: random.Random):
    m, dt, ans = rng.choice([(0.5, 20, 4.2), (1, 20, 8.4), (0.5, 30, 6.3)])
    return mk(
        f"质量 ${m}\\text{{ kg}}$ 的水温度升高 ${dt}\\text{{ ℃}}$，吸收的热量是多少（以 $10^4\\text{{ J}}$ 为单位，$c_{{水}}=4.2\\times10^3\\text{{ J/(kg·℃)}}$）？",
        ans,
        f"$Q=cm\\Delta t=4.2\\times10^3\\times {m}\\times {dt}={ans}\\times10^4\\text{{ J}}$。",
        [round(ans * 2, 2), round(ans / 2, 2), ans + 1],
    )


# ---------------- JP-26 汽油机与热机效率 ----------------
def _jp26_m(rng: random.Random):
    rpm = rng.choice([1200, 1800, 2400])
    times = rpm // 120
    return mk(
        f"四冲程汽油机飞轮转速为 ${rpm}\\text{{ r/min}}$，该汽油机每秒钟对外做功多少次？",
        times,
        f"每秒转数 $\\dfrac{{{rpm}}}{{60}}={rpm // 60}$ 转；每 2 转对外做功 1 次，每秒做功 ${times}$ 次。",
        [rpm // 60, times * 2, 4],
    )


def _jp26_h(rng: random.Random):
    eta = rng.choice([25, 30, 40])
    ans = round(4.6 * eta / 100, 2)
    return mk(
        f"某汽油机效率为 ${eta}\\%$，完全燃烧 $1.0\\text{{ kg}}$ 汽油（热值 $q=4.6\\times10^7\\text{{ J/kg}}$），能输出的有用功是多少（以 $10^7\\text{{ J}}$ 为单位）？",
        ans,
        f"$Q_放=mq=4.6\\times10^7\\text{{ J}}$，$W_有=\\eta Q_放={ans}\\times10^7\\text{{ J}}$。",
        [round(ans * 2, 2), round(4.6 * (100 - eta) / 100, 2), 4.6],
    )


# ---------------- JP-27 摩擦起电与电路规律 ----------------
def _jp27_m(rng: random.Random):
    i1, i2 = rng.choice([(0.2, 0.3), (0.1, 0.4), (0.25, 0.35), (0.3, 0.3)])
    ans = round(i1 + i2, 2)
    return mk(
        f"并联电路中两条支路的电流分别为 $I_1={i1}\\text{{ A}}$、$I_2={i2}\\text{{ A}}$，求干路电流。",
        ans,
        f"并联电路干路电流等于各支路电流之和：$I={i1}+{i2}={ans}\\text{{ A}}$。",
        [round(abs(i1 - i2), 2), round(ans * 2, 2), 0.5],
        unit="A",
    )


def _jp27_h(rng: random.Random):
    n, ans = rng.choice([(1, 1.6), (2, 3.2), (2.5, 4.0)])
    return mk(
        f"毛皮摩擦过的橡胶棒得到 $N={n}\\times10^{{10}}$ 个电子，求橡胶棒所带电荷量（以 $10^{-9}\\text{{ C}}$ 为单位，$e=1.6\\times10^{-19}\\text{{ C}}$）。",
        ans,
        f"$q=Ne={n}\\times10^{{10}}\\times1.6\\times10^{{-19}}={ans}\\times10^{{-9}}\\text{{ C}}$。",
        [ans * 2, round(ans / 2, 2), n],
    )


# ---------------- JP-28 串并联电压分配与电阻定律 ----------------
def _jp28_m(rng: random.Random):
    I, R1, ans = rng.choice([(0.2, 10, 2), (0.3, 10, 3), (0.2, 20, 4)])
    return mk(
        f"两个电阻串联在电路中，电流 $I={I}\\text{{ A}}$，其中 $R_1={R1}\\ \\Omega$，求 $R_1$ 两端电压。",
        ans,
        f"$U_1=IR_1={I}\\times {R1}={ans}\\text{{ V}}$。",
        [ans * 2, ans / 2, I + R1],
        unit="V",
    )


def _jp28_h(rng: random.Random):
    k = rng.choice([2, 3])
    return mk(
        f"将一根电阻丝均匀拉长到原来的 ${k}$ 倍（体积不变），其电阻变为原来的多少倍？",
        k * k,
        f"体积不变，长度变 ${k}$ 倍则横截面积变为原来的 $\\dfrac{{1}}{{{k}}}$；由 $R=\\rho\\dfrac{{L}}{{S}}$ 得 $R'={k}^2R={k * k}R$。",
        [k, k * 2, k * k + 1],
    )


# ---------------- JP-29 伏安法测电阻与故障分析 ----------------
def _jp29_m(rng: random.Random):
    U, I, R = rng.choice([(2.5, 0.25, 10), (2.0, 0.2, 10), (3.0, 0.2, 15)])
    return mk(
        f"用伏安法测电阻，电压表示数为 $U={U}\\text{{ V}}$，电流表示数为 $I={I}\\text{{ A}}$，求待测电阻阻值。",
        R,
        f"$R=\\dfrac{{U}}{{I}}=\\dfrac{{{U}}}{{{I}}}={R}\\ \\Omega$。",
        [R * 2, R // 2, U + I],
        unit="Ω",
    )


def _jp29_h(rng: random.Random):
    return mk(
        "小灯泡标有“2.5 V 0.25 A”，现用电动势 6 V 的电源供电，需串联一个滑动变阻器使小灯泡正常发光。求滑动变阻器接入电路的阻值。",
        14,
        "灯正常发光电流 0.25 A，总电阻 R总=6/0.25=24 Ω，R灯=2.5/0.25=10 Ω，故 R滑=24-10=14 Ω。",
        [10, 24, 4],
        unit="Ω",
    )


def _jp29_exp(rng: random.Random):
    return mb(
        "用伏安法测未知电阻 Rx 的阻值：连接电路后闭合开关，电压表示数 2.4 V，电流表示数 0.30 A。",
        [
            sq("待测电阻阻值 $R_x=U/I$ 为多少？(Ω)", "8", 3, "number"),
            sq("若滑动变阻器滑片移到阻值最大处时闭合开关，这是为了起____作用", "保护电路", 2, "text"),
            sq("若闭合开关后电流表无示数、电压表示数接近电源电压，故障可能是 Rx____（断路/短路）", "断路", 2, "text"),
        ],
        "Rx=2.4/0.30=8 Ω；闭合开关前滑片置于阻值最大处保护电路；电流表无示数而电压表有示数，多半是 Rx 断路。",
        tags=["科学探究"],
    )


def _jp29_exp_2(rng: random.Random):
    U_src, U_rated, I_rated, R_rated, U_low = rng.choice(
        [
            (4.5, 2.5, 0.25, 10, 1.8),
            (6.0, 2.5, 0.25, 10, 2.0),
            (6.0, 3.0, 0.30, 10, 2.2),
            (4.5, 3.0, 0.25, 12, 2.0),
        ]
    )
    return mb(
        f"用伏安法测量额定电压为 ${U_rated:g}\\text{{ V}}$ 的小灯泡在不同电压下的电阻，电源电压恒为 $U={U_src:g}\\text{{ V}}$，小灯泡与滑动变阻器串联（如图）。闭合开关后电压表示数为 ${U_low:g}\\text{{ V}}$；调节滑动变阻器使小灯泡正常发光时，电流表示数为 ${I_rated:.2f}\\text{{ A}}$。",
        [
            sq("小灯泡正常发光时的电阻为多少？（Ω）", str(R_rated), 3, "number", unit="Ω"),
            sq(
                f"要使电压表示数由 ${U_low:g}\\text{{ V}}$ 调到 ${U_rated:g}\\text{{ V}}$，滑动变阻器接入电路的阻值应____（选填“变大”或“变小”）",
                "变小|减小",
                2,
                "text",
            ),
            sq(
                "实验中测得多组数据，发现小灯泡越亮时算出的电阻值越大，这是因为灯丝电阻随____升高而增大（选填“温度”或“电压”）",
                "温度",
                3,
                "text",
            ),
        ],
        f"（1）小灯泡正常发光时 $U_{{灯}}={U_rated:g}\\text{{ V}}$、$I={I_rated:.2f}\\text{{ A}}$，故 $R_{{灯}}=\\dfrac{{U}}{{I}}=\\dfrac{{{U_rated:g}}}{{{I_rated:.2f}}}={R_rated}\\ \\Omega$；（2）串联分压中要增大小灯泡两端电压，需减小滑动变阻器分压，故接入阻值应变小；（3）灯丝为金属导体，发光越亮温度越高，电阻随温度升高而增大，因此不能取不同亮度下电阻的平均值。",
        tags=["科学探究", "科学思维"],
        fig=_fig("circuit", U=U_src),
    )


# ---------------- JP-30 家庭电路、电磁波与电能 ----------------
def _jp30_m(rng: random.Random):
    P, t, ans = rng.choice([(500, 2, 1.0), (1000, 2, 2.0), (2000, 3, 6.0), (1500, 2, 3.0)])
    return mk(
        f"某用电器功率为 ${P}\\text{{ W}}$，正常工作 ${t}\\text{{ h}}$，消耗的电能是多少 $\\text{{kW·h}}$？",
        ans,
        f"$W=Pt=\\dfrac{{{P}}}{{1000}}\\text{{ kW}}\\times {t}\\text{{ h}}={ans}\\text{{ kW·h}}$。",
        [ans * 2, ans / 2, P / 100],
    )


def _jp30_h(rng: random.Random):
    f, lam = rng.choice([(100, 3), (300, 1), (150, 2)])
    return mk(
        f"某广播电台发射的电磁波频率为 ${f}\\text{{ MHz}}$，求该电磁波的波长（$c=3.0\\times10^8\\text{{ m/s}}$）。",
        lam,
        f"$\\lambda=\\dfrac{{c}}{{f}}=\\dfrac{{3.0\\times10^8}}{{{f}\\times10^6}}={lam}\\text{{ m}}$。",
        [lam * 2, lam * 3, 3],
        unit="m",
    )


# ---------------- 注册表 ----------------
TEMPLATES = []
TEMPLATES += pair("JP-01", _jp01_m, _jp01_h, 1, m_unit="cm", h_unit="cm")
TEMPLATES += pair("JP-02", _jp02_m, _jp02_h, 1)
TEMPLATES += pair("JP-03", _jp03_m, _jp03_h, 1, m_unit="m/s", h_unit="N")
TEMPLATES += pair("JP-04", _jp04_m, _jp04_h, 1, m_unit="g/cm^3", h_unit="cm^3")
TEMPLATES += pair("JP-05", _jp05_m, _jp05_h, 1, m_unit="Pa")
TEMPLATES += pair("JP-06", _jp06_m, _jp06_h, 1, m_unit="N", h_unit="cm^3")
TEMPLATES += pair("JP-07", _jp07_m, _jp07_h, 2, m_unit="N", h_unit="%")
TEMPLATES += pair("JP-08", _jp08_m, _jp08_h, 2, m_unit="J", h_unit="W")
TEMPLATES += pair("JP-09", _jp09_m, _jp09_h, 2, m_unit="A", h_unit="A")
TEMPLATES += pair("JP-10", _jp10_m, _jp10_h, 2, m_unit="A", h_unit="W")
TEMPLATES += pair("JP-11", _jp11_m, _jp11_h, 2, m_unit="W", h_unit="J")
TEMPLATES += pair("JP-12", _jp12_m, _jp12_h, 2, m_style="text", h_style="text")
TEMPLATES += pair("JP-13", _jp13_m, _jp13_h, 1, m_unit="m/s", h_unit="m/s")
TEMPLATES += pair("JP-14", _jp14_m, _jp14_h, 1, m_unit="m", h_unit="Hz")
TEMPLATES += pair("JP-15", _jp15_m, _jp15_h, 1, m_unit="℃")
TEMPLATES += pair("JP-16", _jp16_m, _jp16_h, 1, m_unit="m", h_unit="m")
TEMPLATES += pair("JP-17", _jp17_m, _jp17_h, 1, m_unit="cm")
TEMPLATES += pair("JP-18", _jp18_m, _jp18_h, 1, m_unit="N", h_unit="N")
TEMPLATES += pair("JP-19", _jp19_m, _jp19_h, 1, m_unit="m/s", h_style="text")
TEMPLATES += pair("JP-20", _jp20_m, _jp20_h, 1, m_unit="Pa", h_unit="N")
TEMPLATES += pair("JP-21", _jp21_m, _jp21_h, 1, m_unit="m", h_unit="m")
TEMPLATES += pair("JP-22", _jp22_m, _jp22_h, 2, m_unit="N")
TEMPLATES.append(("JP-23", "hard", 2, 40, "essay_multi_part", "", _jp23_bounce))
TEMPLATES += pair("JP-23", _jp23_m, _jp23_h, 2, h_unit="m/s")
TEMPLATES += pair("JP-24", _jp24_m, _jp24_h, 2, m_unit="N", h_unit="%")
TEMPLATES += pair("JP-25", _jp25_m, _jp25_h, 1, m_unit="J")
TEMPLATES += pair("JP-26", _jp26_m, _jp26_h, 2)
TEMPLATES += pair("JP-27", _jp27_m, _jp27_h, 2, m_unit="A")
TEMPLATES += pair("JP-28", _jp28_m, _jp28_h, 2, m_unit="V")
TEMPLATES += pair("JP-29", _jp29_m, _jp29_h, 2, m_unit="Ω", h_unit="Ω")
TEMPLATES += pair("JP-30", _jp30_m, _jp30_h, 1, h_unit="m")

# 8 大初中物理必做实验（多空题）
_EXP = [
    ("JP-01", _jp01_exp), ("JP-04", _jp04_exp), ("JP-06", _jp06_exp), ("JP-11", _jp11_exp),
    ("JP-13", _jp13_exp), ("JP-15", _jp15_exp), ("JP-24", _jp24_exp), ("JP-29", _jp29_exp),
]
for _code, _fn in _EXP:
    TEMPLATES.append((_code, "medium", 1, 62, "experiment", "", _fn))
TEMPLATES.append(("JP-29", "medium", 2, 58, "experiment", "", _jp29_exp_2))