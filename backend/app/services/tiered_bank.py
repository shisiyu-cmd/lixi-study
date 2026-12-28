"""
Genuine multi-tier (medium / hard) Zhongkao & Gaokao parameterized STEM templates.
Each template provides real multi-step reasoning, LaTeX formatting, concept-based
distractors, step rubrics, and deterministic mathematical/physical verification.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class TierTemplate:
    code: str
    tier: str  # "medium" | "hard"
    book: int
    p_estimate: int  # 35-90 design difficulty target
    question_style: str  # "choice" | "number" | "calculation"
    unit: str
    generator: Callable[[random.Random], dict]


def _make_item(
    stem: str,
    answer: int | str,
    solution: str,
    distractors: list[int | str],
    rubric: list[dict] | None = None,
    unit: str = "",
) -> dict:
    from app.services.question_bank.common import sanitize_distractors

    return {
        "stem": stem,
        "answer": answer,
        "solution": solution,
        "distractors": sanitize_distractors(answer, distractors),
        "rubric": rubric or [],
        "unit": unit,
    }


# ==================== 高中物理 (SP-01 ~ SP-15) 中档 & 压轴 ====================

def _sp01_medium(rng: random.Random) -> dict:
    v0 = rng.choice([2, 4, 6, 8, 10])
    a = rng.choice([2, 4])
    t = rng.choice([3, 4, 5])
    # x = v0*t + 0.5*a*t^2
    x = v0 * t + (a * t * t) // 2
    return _make_item(
        stem=f"某汽车以初速度 $v_0 = {v0}\\text{{ m/s}}$ 开始做匀加速直线运动，加速度大小为 $a = {a}\\text{{ m/s}}^2$，求前 $t = {t}\\text{{ s}}$ 内通过的位移大小 $x$。",
        answer=x,
        solution=f"由匀变速直线运动位移公式 $x = v_0 t + \\frac{{1}}{{2}} a t^2 = {v0}\\times {t} + \\frac{{1}}{{2}}\\times {a}\\times {t}^2 = {x}\\text{{ m}}$。",
        distractors=[v0 * t + a * t * t, v0 * t + a * t, (a * t * t) // 2, x + v0],
        rubric=[
            {"name": "正确写出位移公式 $x = v_0 t + \\frac{1}{2}at^2$", "points": 2},
            {"name": f"代入数据求得 $x = {x}\\text{{ m}}$", "points": 3},
        ],
        unit="m",
    )


def _sp01_hard(rng: random.Random) -> dict:
    a = rng.choice([2, 4, 5])
    t_stop = rng.choice([3, 4, 5])
    v0 = a * t_stop
    t_query = t_stop + rng.choice([1, 2, 3])  #刹车陷阱：查询时间超过停车时间！
    x = (v0 * t_stop) // 2
    return _make_item(
        stem=f"汽车以 $v_0 = {v0}\\text{{ m/s}}$ 的速度在平直公路上行驶，紧急刹车时加速度大小为 $a = {a}\\text{{ m/s}}^2$。求刹车后 $t = {t_query}\\text{{ s}}$ 内汽车滑行的总位移（注意判断是否已提前停下）。",
        answer=x,
        solution=f"先求停车时间 $t_0 = \\frac{{v_0}}{{a}} = \\frac{{{v0}}}{{{a}}} = {t_stop}\\text{{ s}} < {t_query}\\text{{ s}}$，说明汽车已提前静止。实际位移 $x = \\frac{{v_0^2}}{{2a}} = {x}\\text{{ m}}$。",
        distractors=[
            abs(v0 * t_query - (a * t_query * t_query) // 2),
            v0 * t_stop,
            x + a * t_stop,
            v0 * t_query,
        ],
        rubric=[
            {"name": f"判断刹车停止时间 $t_0 = v_0/a = {t_stop}\\text{{ s}} < {t_query}\\text{{ s}}$", "points": 3},
            {"name": f"代入停车时间求得实际滑行位移 $x = {x}\\text{{ m}}$", "points": 3},
        ],
        unit="m",
    )


def _sp02_medium(rng: random.Random) -> dict:
    m = rng.choice([2, 4, 5, 6, 8])
    mu_num = rng.choice([2, 3, 4])  # mu = 0.2, 0.3, 0.4
    # 水平面静摩擦上限 f_max = mu * m * g (g=10)
    f_max = mu_num * m  # 0.1*mu_num * m * 10
    pull = f_max - rng.choice([1, 2, 3])
    if pull < 2:
        pull = f_max - 1
    return _make_item(
        stem=f"质量为 $m = {m}\\text{{ kg}}$ 的木块静止在粗糙水平面上，动摩擦因数 $\\mu = 0.{mu_num}$（最大静摩擦力等于滑动摩擦力，$g = 10\\text{{ m/s}}^2$）。现用 $F = {pull}\\text{{ N}}$ 的水平拉力拉木块，求木块所受摩擦力的大小。",
        answer=pull,
        solution=f"最大静摩擦力 $f_m = \\mu mg = 0.{mu_num}\\times {m}\\times 10 = {f_max}\\text{{ N}}$。因拉力 $F = {pull}\\text{{ N}} < f_m$，木块保持静止，静摩擦力与拉力平衡，$f = F = {pull}\\text{{ N}}$。",
        distractors=[f_max, f_max - pull, f_max + pull, m * 10],
        rubric=[
            {"name": f"计算最大静摩擦力 $f_m = \\mu mg = {f_max}\\text{{ N}}$ 并判断物块静止", "points": 3},
            {"name": f"由平衡条件得出静摩擦力 $f = {pull}\\text{{ N}}$", "points": 2},
        ],
        unit="N",
    )


def _sp02_hard(rng: random.Random) -> dict:
    # 斜面 37° (sin=0.6, cos=0.8) 静止，沿斜面向上拉力 F，求静摩擦力大小
    m = rng.choice([5, 10, 15])
    # mg sin37 = 6*m, mg cos37 = 8*m
    g_down = 6 * m
    F = g_down + rng.choice([6, 12, 18])
    f = F - g_down
    return _make_item(
        stem=f"质量 $m = {m}\\text{{ kg}}$ 的物块置于倾角 $\\theta = 37^\\circ$（$\\sin 37^\\circ = 0.6,\\ \\cos 37^\\circ = 0.8$）的粗糙斜面上，受沿斜面向上的拉力 $F = {F}\\text{{ N}}$ 作用而保持静止（$g = 10\\text{{ m/s}}^2$）。求斜面对物块静摩擦力的大小。",
        answer=f,
        solution=f"重力沿斜面向下的分力 $G_1 = mg\\sin 37^\\circ = {g_down}\\text{{ N}}$。因 $F = {F}\\text{{ N}} > G_1$，物块有上滑趋势，静摩擦力沿斜面向下，大小 $f = F - G_1 = {f}\\text{{ N}}$。",
        distractors=[F + g_down, g_down, 8 * m - F if 8 * m > F else f + 10, F],
        rubric=[
            {"name": f"正交分解求出重力下滑分力 $mg\\sin 37^\\circ = {g_down}\\text{{ N}}$", "points": 3},
            {"name": "比较 $F$ 与 $mg\\sin\\theta$ 判断静摩擦力方向沿斜面向下", "points": 2},
            {"name": f"列平衡方程解得 $f = {f}\\text{{ N}}$", "points": 2},
        ],
        unit="N",
    )


def _sp03_medium(rng: random.Random) -> dict:
    m1 = rng.choice([2, 3, 4])
    m2 = rng.choice([3, 4, 6])
    a = rng.choice([2, 3, 4])
    F = (m1 + m2) * a
    T = m2 * a
    return _make_item(
        stem=f"光滑水平面上质量分别为 $m_1 = {m1}\\text{{ kg}}$、$m_2 = {m2}\\text{{ kg}}$ 的两物块用轻绳相连。现用水平向右的恒力 $F = {F}\\text{{ N}}$ 拉 $m_1$ 使两物块一起加速运动，求轻绳的拉力大小 $T$。",
        answer=T,
        solution=f"整体法：$a = \\frac{{F}}{{m_1 + m_2}} = \\frac{{{F}}}{{{m1}+{m2}}} = {a}\\text{{ m/s}}^2$。隔离 $m_2$：$T = m_2 a = {m2}\\times {a} = {T}\\text{{ N}}$。",
        distractors=[m1 * a, F, F // 2, (m1 + m2) * a - T + 2],
        rubric=[
            {"name": f"用整体法求系统加速度 $a = F/(m_1+m_2) = {a}\\text{{ m/s}}^2$", "points": 3},
            {"name": f"隔离后方物块 $m_2$ 求得绳拉力 $T = m_2 a = {T}\\text{{ N}}$", "points": 3},
        ],
        unit="N",
    )


def _sp03_hard(rng: random.Random) -> dict:
    # 板块模型临界拉脱力：质量 m 滑块叠放在质量 M 光滑地面木板上，动摩擦因数 mu
    m = rng.choice([1, 2, 3])
    M = rng.choice([3, 4, 5])
    mu_num = rng.choice([2, 3, 4])  # 0.2, 0.3, 0.4
    # 拉下方木板 M：滑块最大加速度 a_max = mu*g = mu_num
    # 临界力 F_crit = (M + m) * a_max
    a_max = mu_num
    F_crit = (M + m) * a_max
    return _make_item(
        stem=f"光滑水平面上静置质量 $M = {M}\\text{{ kg}}$ 的长木板，木板上放有质量 $m = {m}\\text{{ kg}}$ 的小物块，两者间动摩擦因数 $\\mu = 0.{mu_num}$（最大静摩擦力等于滑动摩擦力，$g = 10\\text{{ m/s}}^2$）。若水平拉力 $F$ 作用在木板 $M$ 上，为使物块与木板刚好开始发生相对滑动，求临界拉力 $F$ 的大小。",
        answer=F_crit,
        solution=f"对小物块 $m$，静摩擦力提供的最大加速度 $a_m = \\mu g = 0.{mu_num}\\times 10 = {a_max}\\text{{ m/s}}^2$。对整体临界状态 $F = (M + m)a_m = ({M}+{m})\\times {a_max} = {F_crit}\\text{{ N}}$。",
        distractors=[m * a_max, M * a_max, (M + m) * 10, F_crit + m * a_max],
        rubric=[
            {"name": f"隔离小物块求出不打滑的最大加速度 $a_m = \\mu g = {a_max}\\text{{ m/s}}^2$", "points": 4},
            {"name": f"对整体列牛顿第二定律求临界拉力 $F = (M+m)a_m = {F_crit}\\text{{ N}}$", "points": 4},
        ],
        unit="N",
    )


def _sp04_medium(rng: random.Random) -> dict:
    v0 = rng.choice([10, 15, 20])
    t = rng.choice([2, 3, 4])
    h = 5 * t * t
    x = v0 * t
    return _make_item(
        stem=f"从距地面高度 $h = {h}\\text{{ m}}$ 处以初速度 $v_0 = {v0}\\text{{ m/s}}$ 水平抛出一小球（不计空气阻力，$g = 10\\text{{ m/s}}^2$），求小球落地时的水平射程 $x$。",
        answer=x,
        solution=f"竖直方向自由落体：$h = \\frac{{1}}{{2}}gt^2 \\Rightarrow t = \\sqrt{{\\frac{{2h}}{{g}}}} = {t}\\text{{ s}}$；水平方向匀速：$x = v_0 t = {v0}\\times {t} = {x}\\text{{ m}}$。",
        distractors=[v0 * t * 2, h, v0 + 10 * t, v0 * (t + 1)],
        rubric=[
            {"name": f"由竖直方向 $h=\\frac{{1}}{{2}}gt^2$ 求得落地时间 $t={t}\\text{{ s}}$", "points": 3},
            {"name": f"由水平方向 $x=v_0 t$ 求得射程 $x={x}\\text{{ m}}$", "points": 2},
        ],
        unit="m",
    )


def _sp04_hard(rng: random.Random) -> dict:
    # 平抛落到 45° 斜面上：tan45 = (0.5*g*t^2)/(v0*t) = g*t/(2*v0) = 1 => t = 2*v0/g
    v0 = rng.choice([5, 10, 15, 20])
    t = (2 * v0) // 10
    x = v0 * t
    return _make_item(
        stem=f"从倾角为 $45^\\circ$ 的足够长斜面顶端以初速度 $v_0 = {v0}\\text{{ m/s}}$ 水平抛出一小球（$g = 10\\text{{ m/s}}^2$），求小球再次落回斜面上时的水平位移大小 $x$。",
        answer=x,
        solution=f"落回斜面时位移偏向角为 $45^\\circ$，故 $\\tan 45^\\circ = \\frac{{y}}{{x}} = \\frac{{\\frac{{1}}{{2}}gt^2}}{{v_0 t}} = \\frac{{gt}}{{2v_0}} = 1$，解得 $t = \\frac{{2v_0}}{{g}} = {t}\\text{{ s}}$，水平位移 $x = v_0 t = {x}\\text{{ m}}$。",
        distractors=[x // 2, x * 2, v0 * (t + 1), v0 * v0 // 10],
        rubric=[
            {"name": "利用位移关系 $\\tan 45^\\circ = \\frac{gt}{2v_0}$ 建立时间方程", "points": 4},
            {"name": f"解得飞行时间 $t={t}\\text{{ s}}$ 及水平位移 $x={x}\\text{{ m}}$", "points": 4},
        ],
        unit="m",
    )


def _sp05_medium(rng: random.Random) -> dict:
    m = rng.choice([1, 2, 3])
    R = rng.choice([1, 2, 4])
    v = rng.choice([4, 6, 8])
    while (v * v) % R != 0:
        v += 2
    # 竖直面最低点轻绳拉力 T = mg + m*v^2/R
    T = m * 10 + (m * v * v) // R
    return _make_item(
        stem=f"长 $R = {R}\\text{{ m}}$ 的轻绳一端固定，另一端系着质量 $m = {m}\\text{{ kg}}$ 的小球在竖直平面内做圆周运动。小球经过最低点时速度大小 $v = {v}\\text{{ m/s}}$（$g = 10\\text{{ m/s}}^2$），求此时轻绳对小球的拉力大小 $T$。",
        answer=T,
        solution=f"最低点合力提供向心力：$T - mg = m\\frac{{v^2}}{{R}}$，解得 $T = {m}\\times 10 + {m}\\times\\frac{{{v}^2}}{{{R}}} = {T}\\text{{ N}}$。",
        distractors=[(m * v * v) // R, abs((m * v * v) // R - m * 10), T + m * 10, m * 10],
        rubric=[
            {"name": "正确受力分析并列最低点向心力方程 $T - mg = m\\frac{v^2}{R}$", "points": 3},
            {"name": f"代入解得 $T = {T}\\text{{ N}}$", "points": 2},
        ],
        unit="N",
    )


def _sp05_hard(rng: random.Random) -> dict:
    # 轻绳最高点临界 + 机械能守恒求最低点最小速度平方 v_min^2 = 5gR
    R = rng.choice([2, 4, 5, 8])
    v_top_sq = 10 * R
    v_bot_sq = 50 * R
    return _make_item(
        stem=f"长为 $R = {R}\\text{{ m}}$ 的轻绳系一小球在竖直平面内做完整圆周运动（忽略阻力，$g = 10\\text{{ m/s}}^2$）。若小球恰好能通过最高点，求小球经过最低点时速度的平方 $v_{{\\text{{底}}}}^2$。",
        answer=v_bot_sq,
        solution=f"轻绳模型最高点临界条件 $mg = m\\frac{{v_{{\\text{{顶}}}}^2}}{{R}} \\Rightarrow v_{{\\text{{顶}}}}^2 = gR = {v_top_sq}\\text{{ m}}^2/\\text{{s}}^2$。由机械能守恒 $\\frac{{1}}{{2}}mv_{{\\text{{底}}}}^2 = \\frac{{1}}{{2}}mv_{{\\text{{顶}}}}^2 + mg(2R)$，得 $v_{{\\text{{底}}}}^2 = 5gR = {v_bot_sq}\\text{{ m}}^2/\\text{{s}}^2$。",
        distractors=[40 * R, 20 * R, 30 * R, v_top_sq],
        rubric=[
            {"name": "正确写出轻绳最高点临界条件 $v_{\\text{顶}}^2 = gR$", "points": 3},
            {"name": "列机械能守恒方程关联最高点与最低点速度", "points": 3},
            {"name": f"解得 $v_{{\\text{{底}}}}^2 = 5gR = {v_bot_sq}$", "points": 2},
        ],
        unit="",
    )


def _sp07_medium(rng: random.Random) -> dict:
    m = rng.choice([2, 4, 5])
    v0 = rng.choice([2, 4, 6])
    v1 = v0 + rng.choice([4, 6, 8])
    W = (m * (v1 * v1 - v0 * v0)) // 2
    return _make_item(
        stem=f"质量为 $m = {m}\\text{{ kg}}$ 的物体在合外力作用下速度由 $v_0 = {v0}\\text{{ m/s}}$ 增大到 $v_1 = {v1}\\text{{ m/s}}$，求此过程中合外力对物体所做的功 $W$。",
        answer=W,
        solution=f"由动能定理 $W = \\frac{{1}}{{2}}mv_1^2 - \\frac{{1}}{{2}}mv_0^2 = \\frac{{1}}{{2}}\\times {m}\\times ({v1}^2 - {v0}^2) = {W}\\text{{ J}}$。",
        distractors=[(m * (v1 - v0) ** 2) // 2, m * (v1 * v1 - v0 * v0), (m * v1 * v1) // 2, W + 10],
        rubric=[
            {"name": "列出动能定理 $W = \\frac{1}{2}mv_1^2 - \\frac{1}{2}mv_0^2$", "points": 2},
            {"name": f"代入计算得 $W = {W}\\text{{ J}}$", "points": 3},
        ],
        unit="J",
    )


def _sp08_hard(rng: random.Random) -> dict:
    # 完全非弹性碰撞求系统损失动能 Delta E_k = 0.5 * m1*m2/(m1+m2) * v0^2
    m1 = rng.choice([2, 4])
    m2 = m1  # 保证整除美观
    v0 = rng.choice([4, 6, 8, 10])
    v_com = v0 // 2
    loss = (m1 * v0 * v0) // 2 - ((m1 + m2) * v_com * v_com) // 2
    return _make_item(
        stem=f"光滑水平面上质量均为 $m = {m1}\\text{{ kg}}$ 的 A、B 两滑块发生正碰，碰前 A 的速度 $v_0 = {v0}\\text{{ m/s}}$，B 静止；碰后两滑块粘在一起共同运动。求碰撞过程中系统损失的机械能 $\\Delta E$。",
        answer=loss,
        solution=f"由动量守恒 $mv_0 = 2mv_{{\\text{{共}}}} \\Rightarrow v_{{\\text{{共}}}} = {v_com}\\text{{ m/s}}$。系统损失机械能 $\\Delta E = \\frac{{1}}{{2}}mv_0^2 - \\frac{{1}}{{2}}(2m)v_{{\\text{{共}}}}^2 = {loss}\\text{{ J}}$。",
        distractors=[loss * 2, loss // 2, m1 * v0, loss + m1 * v_com],
        rubric=[
            {"name": f"由动量守恒求出共速 $v_{{\\text{{共}}}} = {v_com}\\text{{ m/s}}$", "points": 3},
            {"name": f"由能量差求出机械能损失 $\\Delta E = {loss}\\text{{ J}}$", "points": 4},
        ],
        unit="J",
    )


def _sp10_medium(rng: random.Random) -> dict:
    E = rng.choice([6, 9, 12, 15])
    r = rng.choice([1, 2])
    R = rng.choice([2, 3, 4])
    while E % (R + r) != 0:
        E += 1
    I = E // (R + r)
    P_out = I * I * R
    return _make_item(
        stem=f"电源电动势 $E = {E}\\text{{ V}}$、内阻 $r = {r}\\ \\Omega$，与定值电阻 $R = {R}\\ \\Omega$ 组成闭合回路，求电源的输出功率 $P_{{\\text{{出}}}}$。",
        answer=P_out,
        solution=f"闭合电路电流 $I = \\frac{{E}}{{R+r}} = \\frac{{{E}}}{{{R}+{r}}} = {I}\\text{{ A}}$，电源输出功率 $P_{{\\text{{出}}}} = I^2 R = {I}^2\\times {R} = {P_out}\\text{{ W}}$。",
        distractors=[E * I, I * I * r, I * R, P_out + I * r],
        rubric=[
            {"name": f"由闭合电路欧姆定律求电流 $I = E/(R+r) = {I}\\text{{ A}}$", "points": 2},
            {"name": f"求输出功率 $P_{{\\text{{出}}}} = I^2 R = {P_out}\\text{{ W}}$", "points": 3},
        ],
        unit="W",
    )


def _sp11_hard(rng: random.Random) -> dict:
    # 有界磁场刚好不从右边界穿出：R = d => v_m = (q/m)*B*d
    d = rng.choice([1, 2, 3, 4])  # 单位 0.1 m -> 写成 d*0.1 m, q/m = 10^6, B = 2 T -> v_m 单位 10^5 m/s
    B = rng.choice([1, 2, 3])
    qm = rng.choice([2, 4, 5])  # q/m = qm * 10^6 C/kg
    # 设 d = 0.2 m 等，直接给出 R = d (cm) -> 保证整数：取 d = 2 m? 不，用物理合理值：
    # B = 0.2 T, d = 0.5 m, q/m = 2*10^6 C/kg => v_m = 2*10^5 m/s -> 问速度为多少 ×10^5 m/s
    val = qm * B * d  # in 10^5 m/s when d = 0.1*d m, B = B T, q/m = qm*10^6 C/kg
    return _make_item(
        stem=f"宽度为 $d = 0.{d}\\text{{ m}}$ 的有界匀强磁场，磁感应强度 $B = {B}\\text{{ T}}$，方向垂直纸面向里。比荷 $\\frac{{q}}{{m}} = {qm}\\times 10^6\\text{{ C/kg}}$ 的带正电粒子垂直左边界射入磁场（不计重力）。若粒子恰好不从右边界射出，求入射速度的最大值（结果以 $10^5\\text{{ m/s}}$ 为单位填数字）。",
        answer=val,
        solution=f"粒子轨迹恰好与右边界相切时几何半径 $R = d = 0.{d}\\text{{ m}}$。由 $qv_m B = m\\frac{{v_m^2}}{{R}}$ 得 $v_m = \\frac{{q}}{{m}}Bd = {qm}\\times 10^6 \\times {B} \\times 0.{d} = {val}\\times 10^5\\text{{ m/s}}$。",
        distractors=[val * 2, max(1, val // 2), qm * B, val + d],
        rubric=[
            {"name": "正确画出圆心并建立临界相切几何关系 $R = d$", "points": 4},
            {"name": "由洛伦兹力公式 $qvB = mv^2/R$ 导出 $v_m = qBd/m$", "points": 3},
            {"name": f"代入数值求得 $v_m = {val}\\times 10^5\\text{{ m/s}}$", "points": 2},
        ],
        unit="",
    )


def _sp12_hard(rng: random.Random) -> dict:
    # 速度选择器 + 磁场偏转半径：v = E/B1, R = mv/(qB2)
    E = rng.choice([200, 300, 400, 600])
    B1 = rng.choice([1, 2])
    v = E // B1
    B2 = rng.choice([2, 4, 5])
    # 设 m/q = 0.01*k，问打在屏上距入口距离 2R
    k = rng.choice([2, 4])  # m/q = k * 10^-2? 简化：已知比荷 q/m = 100 C/kg, 求轨道直径 D = 2R = 2mv/(qB2)
    # 确保 2*v % (100 * B2) == 0 -> 用 v = 200, 400, 600, q/m = 50 C/kg, B2 = 2 T => R = v/(q/m * B2)
    # 改为设 E = 200*c V/m, B1 = 2 T -> v = 100*c m/s; B2 = 2 T, q/m = 25 C/kg => R = 100*c / 50 = 2*c m, 直径 2R = 4*c m
    c = rng.choice([1, 2, 3, 4])
    E_val = 200 * c
    v_val = 100 * c
    R_val = 2 * c
    D_val = 4 * c
    return _make_item(
        stem=f"某质谱仪中，带电粒子（比荷 $\\frac{{q}}{{m}} = 25\\text{{ C/kg}}$）先沿直线匀速通过正交电磁场速度选择器（$E = {E_val}\\text{{ V/m}}$，$B_1 = 2\\text{{ T}}$），随后垂直进入磁感应强度 $B_2 = 2\\text{{ T}}$ 的匀强偏转磁场，经半个圆周打在照相底片上。求落点到磁场入口的距离 $L$。",
        answer=D_val,
        solution=f"速度选择器中 $qE = qvB_1 \\Rightarrow v = \\frac{{E}}{{B_1}} = {v_val}\\text{{ m/s}}$；偏转磁场中 $R = \\frac{{mv}}{{qB_2}} = \\frac{{{v_val}}}{{25\\times 2}} = {R_val}\\text{{ m}}$；落点到入口距离为轨道直径 $L = 2R = {D_val}\\text{{ m}}$。",
        distractors=[R_val, D_val * 2, v_val // 25, D_val + 2],
        rubric=[
            {"name": f"由速度选择器平衡条件 $qE=qvB_1$ 求得 $v={v_val}\\text{{ m/s}}$", "points": 3},
            {"name": f"由磁场半径公式求得 $R={R_val}\\text{{ m}}$", "points": 3},
            {"name": f"识别落点距离为直径 $L=2R={D_val}\\text{{ m}}$", "points": 2},
        ],
        unit="m",
    )


def _sp13_hard(rng: random.Random) -> dict:
    # 单杆切割恒力收尾速度：F = B^2 L^2 v / R => v_m = F R / (B^2 L^2)
    B = rng.choice([1, 2])
    L = rng.choice([1, 2])
    R = rng.choice([2, 4, 6])
    v_m = rng.choice([3, 4, 5, 6])
    F = (B * B * L * L * v_m) // R if (B * B * L * L * v_m) % R == 0 else None
    while F is None or F == 0:
        B = 2
        L = 1
        R = 2
        v_m = rng.choice([3, 4, 5, 6])
        F = (B * B * L * L * v_m) // R
    return _make_item(
        stem=f"光滑水平平行导轨间距 $L = {L}\\text{{ m}}$，左端接定值电阻 $R = {R}\\ \\Omega$，整个导轨处于竖直向下的匀强磁场 $B = {B}\\text{{ T}}$ 中。质量不计电阻的导体棒受水平向右恒力 $F = {F}\\text{{ N}}$ 从静止开始运动，求导体棒能达到的最大匀速速度 $v_m$。",
        answer=v_m,
        solution=f"匀速时恒力与安培力平衡：$F = F_{{\\text{{安}}}} = \\frac{{B^2 L^2 v_m}}{{R}}$，解得 $v_m = \\frac{{FR}}{{B^2 L^2}} = \\frac{{{F}\\times {R}}}{{{B}^2\\times {L}^2}} = {v_m}\\text{{ m/s}}$。",
        distractors=[v_m * 2, max(1, v_m // 2), F * R, v_m + B],
        rubric=[
            {"name": "写出感应电动势 $E=BLv$、电流 $I=E/R$ 与安培力 $F_{\\text{安}}=BIL$", "points": 3},
            {"name": f"由最大速度时 $F = F_{{\\text{{安}}}}$ 解得 $v_m = {v_m}\\text{{ m/s}}$", "points": 4},
        ],
        unit="m/s",
    )


# ==================== 初中数学 (JM-01 ~ JM-16) 中档 & 压轴 ====================

def _jm05_medium(rng: random.Random) -> dict:
    # 一元二次方程 x^2 - (r1+r2)x + r1*r2 = 0，求 x1^2 + x2^2
    r1 = rng.choice([1, 2, 3, 4])
    r2 = rng.choice([2, 3, 4, 5])
    s = r1 + r2
    p = r1 * r2
    ans = s * s - 2 * p
    return _make_item(
        stem=f"已知 $x_1, x_2$ 是一元二次方程 $x^2 - {s}x + {p} = 0$ 的两个实数根，求 $x_1^2 + x_2^2$ 的值。",
        answer=ans,
        solution=f"由韦达定理 $x_1+x_2 = {s}$，$x_1 x_2 = {p}$。故 $x_1^2+x_2^2 = (x_1+x_2)^2 - 2x_1 x_2 = {s}^2 - 2\\times {p} = {ans}$。",
        distractors=[s * s + 2 * p, s * s - p, s * s, ans + 2],
        rubric=[
            {"name": f"正确写出韦达定理 $x_1+x_2={s},\\ x_1 x_2={p}$", "points": 2},
            {"name": f"配方变形 $(x_1+x_2)^2 - 2x_1 x_2$ 算得 ${ans}$", "points": 3},
        ],
    )


def _jm09_medium(rng: random.Random) -> dict:
    # 二次函数 y = x^2 - 2hx + c 在闭区间 [h-1, h+3] 上的最大值与最小值之差
    h = rng.choice([1, 2, 3])
    c = rng.choice([2, 4, 5, 7])
    lo, hi = h - 1, h + 3
    y_min = c - h * h
    y_max = (hi - h) ** 2 + y_min
    diff = y_max - y_min  # always 9! Vary hi offset:
    off = rng.choice([2, 3, 4])
    hi = h + off
    y_max = off * off + y_min
    return _make_item(
        stem=f"已知二次函数 $y = x^2 - {2*h}x + {c}$，当 ${lo} \\le x \\le {hi}$ 时，求函数最大值与最小值的差。",
        answer=off * off,
        solution=f"配方得 $y = (x - {h})^2 + ({y_min})$，对称轴 $x = {h}$ 在区间 $[{lo}, {hi}]$ 内，故最小值在 $x={h}$ 处取 ${y_min}$；最远端点 $x={hi}$ 处取最大值 ${y_max}$，差值为 ${off * off}$。",
        distractors=[off * off - 1, (hi - lo) ** 2, off * 2, y_max],
        rubric=[
            {"name": f"配方确定对称轴 $x={h}$ 在给定闭区间内", "points": 2},
            {"name": f"比较端点距离求得最大值与最小值之差为 ${off * off}$", "points": 3},
        ],
    )


def _jm10_hard(rng: random.Random) -> dict:
    # 抛物线 y = -x^2 + bx + c 与 x 轴交于 A, B，顶点为 P，求三角形 PAB 面积
    # 取整数半宽 d => A=(h-d,0), B=(h+d,0), 顶点纵坐标 y_P = d^2, 面积 = 0.5 * 2d * d^2 = d^3
    h = rng.choice([1, 2, 3])
    d = rng.choice([2, 3, 4])
    b = 2 * h
    c = d * d - h * h
    area = d * d * d
    sign_c = f"+ {c}" if c > 0 else (f"- {-c}" if c < 0 else "")
    return _make_item(
        stem=f"抛物线 $y = -x^2 + {b}x {sign_c}$ 与 $x$ 轴交于 $A, B$ 两点，其顶点为 $P$，求 $\\triangle PAB$ 的面积。",
        answer=area,
        solution=f"配方得 $y = -(x - {h})^2 + {d*d}$，顶点 $P({h}, {d*d})$；令 $y=0$ 得 $x_1={h-d},\\ x_2={h+d}$，底边 $|AB| = {2*d}$。故 $S_{{\\triangle PAB}} = \\frac{{1}}{{2}}\\times {2*d}\\times {d*d} = {area}$。",
        distractors=[2 * area, d * d, 2 * d * d, area + d],
        rubric=[
            {"name": f"配方求出顶点坐标 $P({h}, {d*d})$", "points": 3},
            {"name": f"求出与 $x$ 轴交点弦长 $|AB|={2*d}$", "points": 2},
            {"name": f"计算三角形面积 $S={area}$", "points": 3},
        ],
    )


def _jm14_hard(rng: random.Random) -> dict:
    # 射影定理 / 相似直角三角形：Rt△ABC 中 CD⊥AB，AD = k*p^2, BD = k*q^2 => CD = k*p*q
    k = rng.choice([1, 2])
    p = rng.choice([2, 3])
    q = rng.choice([3, 4, 5])
    while p == q:
        q += 1
    ad = k * p * p
    bd = k * q * q
    cd = k * p * q
    return _make_item(
        stem=f"在 $\\text{{Rt}}\\triangle ABC$ 中，$\\angle ACB = 90^\\circ$，$CD \\perp AB$ 于点 $D$。若 $AD = {ad}$，$BD = {bd}$，利用相似三角形求斜边上的高 $CD$ 的长。",
        answer=cd,
        solution=f"易证 $\\triangle ACD \\sim \\triangle CBD$，故 $\\frac{{CD}}{{BD}} = \\frac{{AD}}{{CD}} \\Rightarrow CD^2 = AD\\cdot BD = {ad}\\times {bd} = {cd*cd}$，解得 $CD = {cd}$。",
        distractors=[(ad + bd) // 2, abs(bd - ad), cd + 2, ad + bd],
        rubric=[
            {"name": "由两角对应相等证明 $\\triangle ACD \\sim \\triangle CBD$", "points": 3},
            {"name": f"列比例式 $CD^2 = AD\\cdot BD$ 解得 $CD = {cd}$", "points": 3},
        ],
    )


def _jm15_hard(rng: random.Random) -> dict:
    # 圆的切线 + 垂径/勾股综合：圆 O 半径 r，点 P 在圆外，PA 切圆于 A，PO 交圆于 B，已知 PB = d, PA = t，求半径 r
    # (r + d)^2 = r^2 + t^2 => 2rd + d^2 = t^2 => r = (t^2 - d^2) / (2d)
    k = rng.choice([1, 2])
    r = rng.choice([3, 5, 8]) * k
    # 取勾股三元组 (r, t, r+d) = (3k, 4k, 5k) -> d=2k, t=4k; 或 (5k, 12k, 13k) -> d=8k, t=12k; 或 (8k, 15k, 17k) -> d=9k, t=15k
    r_base, t_base, h_base = rng.choice([(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25)])
    r = r_base * k
    t = t_base * k
    d = (h_base - r_base) * k
    return _make_item(
        stem=f"点 $P$ 在 $\\odot O$ 外，$PA$ 切 $\\odot O$ 于点 $A$，切线长 $PA = {t}$；线段 $PO$ 交 $\\odot O$ 于点 $B$，且 $PB = {d}$。求 $\\odot O$ 的半径 $r$。",
        answer=r,
        solution=f"连接 $OA$，由切线性质知 $OA \\perp PA$。在 $\\text{{Rt}}\\triangle OAP$ 中，$OA^2 + PA^2 = OP^2$，即 $r^2 + {t}^2 = (r + {d})^2$，展开得 $2\\cdot {d}r = {t*t - d*d}$，解得 $r = {r}$。",
        distractors=[t - d, r + d, t // 2, r + 2],
        rubric=[
            {"name": "连半径 $OA$ 并由切线性质得 $OA \\perp PA$", "points": 2},
            {"name": f"在 $\\text{{Rt}}\\triangle OAP$ 中列勾股方程 $r^2 + {t}^2 = (r + {d})^2$", "points": 3},
            {"name": f"解方程得半径 $r = {r}$", "points": 2},
        ],
    )


# ==================== 高中数学 / 高中化学 / 高中生物 压轴与中档精选 ====================

def _sm06_hard(rng: random.Random) -> dict:
    # 导数恒成立：f(x) = e^x - a*x >= 1 对所有 x 成立？更适合整数：f(x) = x - a*ln(x) >= b 最小值为 a - a*ln(a)
    # 经典高考题：f(x) = a*x - ln(x) 在 (0,+∞) 上单调递增的临界 -> a*x - 1 >= 0 在 [k, +∞) 恒成立，求整数最小值 a
    # 或 f(x) = x^3 - 3*a*x + 2 在 x > 0 极小值点为 x=k => 3k^2 - 3a = 0 => a = k^2, 极小值 = -2k^3 + 2
    k = rng.choice([1, 2, 3])
    a = k * k
    c = 2 * k * k * k + rng.choice([1, 3, 5])
    y_min = c - 2 * k * k * k
    return _make_item(
        stem=f"已知函数 $f(x) = x^3 - {3*a}x + {c}$，求 $f(x)$ 在区间 $(0, +\\infty)$ 上的极小值。",
        answer=y_min,
        solution=f"求导得 $f'(x) = 3x^2 - {3*a} = 3(x - {k})(x + {k})$。在 $(0, {k})$ 上 $f'(x)<0$ 单调递减，在 $({k}, +\\infty)$ 上 $f'(x)>0$ 单调递增，故极小值为 $f({k}) = {k}^3 - {3*a}\\times {k} + {c} = {y_min}$。",
        distractors=[c + 2 * k * k * k, c, k, y_min - 2],
        rubric=[
            {"name": f"正确求导 $f'(x) = 3x^2 - {3*a}$ 并求正零点 $x={k}$", "points": 3},
            {"name": "分析 $(0, k)$ 与 $(k, +\\infty)$ 单调性确定极小值点", "points": 2},
            {"name": f"代入计算极小值 $f({k}) = {y_min}$", "points": 2},
        ],
    )


def _sm16_hard(rng: random.Random) -> dict:
    # 抛物线 y^2 = 2px 焦点弦长 |AB| = x1 + x2 + p
    p = rng.choice([2, 4, 6])
    x_sum = rng.choice([6, 8, 10, 12])
    chord = x_sum + p
    return _make_item(
        stem=f"过抛物线 $y^2 = {2*p}x$ 的焦点 $F$ 作直线交抛物线于 $A(x_1, y_1),\\ B(x_2, y_2)$ 两点。若 $x_1 + x_2 = {x_sum}$，求焦点弦 $|AB|$ 的长度。",
        answer=chord,
        solution=f"由抛物线定义知 $|AF| = x_1 + \\frac{{p}}{{2}},\\ |BF| = x_2 + \\frac{{p}}{{2}}$，这里 $p = {p}$，故焦点弦长 $|AB| = x_1 + x_2 + p = {x_sum} + {p} = {chord}$。",
        distractors=[x_sum + 2 * p, x_sum + p // 2, x_sum, chord + 2],
        rubric=[
            {"name": f"确定抛物线参数 $p = {p}$ 及焦半径公式 $|AF| = x_1 + p/2$", "points": 3},
            {"name": f"求得焦点弦长 $|AB| = x_1 + x_2 + p = {chord}$", "points": 3},
        ],
    )


def _sc06_hard(rng: random.Random) -> dict:
    # 化学平衡三段式计算 K：2 L 容器中投入 n0 mol A，反应 A(g) ⇌ B(g) + C(g)，转化率 50%
    # 设 c0 = 2*k mol/L，转化一半 => 平衡时 c(A)=k, c(B)=k, c(C)=k => K = k
    k = rng.choice([1, 2, 3, 4])
    V = rng.choice([2, 4])
    n0 = 2 * k * V
    n_eq = k * V
    return _make_item(
        stem=f"恒温下向容积为 ${V}\\text{{ L}}$ 的密闭容器中充入 ${n0}\\text{{ mol}}$ 气体 $\\text{{A}}$，发生反应 $\\text{{A(g)}} \\rightleftharpoons \\text{{B(g)}} + \\text{{C(g)}}$。达到平衡时测得 $\\text{{A}}$ 的转化率为 $50\\%$，求该温度下的平衡常数 $K$（单位 $\\text{{mol}}\\cdot\\text{{L}}^{{-1}}$，填数字）。",
        answer=k,
        solution=f"初始浓度 $c_0(\\text{{A}}) = \\frac{{{n0}}}{{{V}}} = {2*k}\\text{{ mol/L}}$；转化 $50\\%$ 后平衡浓度 $c(\\text{{A}}) = c(\\text{{B}}) = c(\\text{{C}}) = {k}\\text{{ mol/L}}$。故 $K = \\frac{{c(\\text{{B}})c(\\text{{C}})}}{{c(\\text{{A}})}} = {k}$。",
        distractors=[2 * k, k * V, k * k if k > 1 else 3, k + 1],
        rubric=[
            {"name": f"列三段式求出平衡浓度 $c(\\text{{A}})=c(\\text{{B}})=c(\\text{{C}})={k}\\text{{ mol/L}}$", "points": 4},
            {"name": f"代入平衡常数表达式 $K = c(\\text{{B}})c(\\text{{C}})/c(\\text{{A}}) = {k}$", "points": 3},
        ],
    )


def _sb06_hard(rng: random.Random) -> dict:
    # 系谱图条件概率：父母正常生一患常染色体隐性病女儿，正常儿子与携带者女性婚配，生患病孩子概率 = (2/3)*(1/4) = 1/6
    # 问若统计 6*k 个此类家庭的第一个孩子，患病期望人数（确保整数且考察 2/3 易错点！）
    k = rng.choice([2, 3, 4, 5])
    total = 6 * k
    return _make_item(
        stem=f"某常染色体隐性遗传病系谱中，表型正常的一对夫妇生有一名患病女儿。他们的表型正常儿子与一名该病基因携带者（$Aa$）女性婚配。若统计 ${total}$ 个此类家庭所生的第一个孩子，患该遗传病的期望人数是多少？",
        answer=k,
        solution=f"因父母正常却生患病女儿，父母均为 $Aa$，故表型正常儿子基因型为 $Aa$ 的概率是 $\\frac{{2}}{{3}}$（易错算为 $\\frac{{1}}{{2}}$）。与 $Aa$ 婚配生出 $aa$ 孩子的概率为 $\\frac{{2}}{{3}}\\times\\frac{{1}}{{4}} = \\frac{{1}}{{6}}$，期望人数为 ${total}\\times\\frac{{1}}{{6}} = {k}$。",
        distractors=[(total * 1) // 8 or k + 1, 2 * k, 3 * k, k + 2],
        rubric=[
            {"name": "判断该病为常染色体隐性遗传且正常儿子为 $Aa$ 的概率是 $\\frac{2}{3}$", "points": 4},
            {"name": f"计算子代患病概率 $\\frac{{2}}{{3}}\\times\\frac{{1}}{{4}} = \\frac{{1}}{{6}}$ 及期望人数 ${k}$", "points": 3},
        ],
    )


def _jp06_hard(rng: random.Random) -> dict:
    # 初中物理浮力综合：密度 rho < rho_water 的实心物块浸入水中松手后漂浮，F_浮 = G = m*g（防误用全浸体积！）
    v_cm3 = rng.choice([200, 400, 500, 800])  # cm^3
    rho_num = rng.choice([6, 7, 8])  # 0.6, 0.7, 0.8 g/cm^3
    # m = rho * V (g), G = m/1000 * 10 = rho_num * v_cm3 / 1000 (N) -> 选整数: v_cm3 = 500, rho = 0.6/0.8 -> 3/4 N
    v_cm3 = rng.choice([500, 1000])
    rho_num = rng.choice([6, 8])
    f_buoy = (rho_num * v_cm3) // 1000
    f_full = v_cm3 // 100  # 全浸浮力 5 N or 10 N
    return _make_item(
        stem=f"将体积为 $V = {v_cm3}\\text{{ cm}}^3$、密度为 $\\rho = 0.{rho_num}\\times 10^3\\text{{ kg/m}}^3$ 的实心木块放入足够深的水中（$\\rho_{{\\text{{水}}}} = 1.0\\times 10^3\\text{{ kg/m}}^3,\\ g = 10\\text{{ N/kg}}$）。求木块静止时所受浮力的大小 $F_{{\\text{{浮}}}}$。",
        answer=f_buoy,
        solution=f"因 $\\rho < \\rho_{{\\text{{水}}}}$，木块静止时漂浮在水面，故 $F_{{\\text{{浮}}}} = G = \\rho V g = 0.{rho_num}\\times 10^3 \\times {v_cm3}\\times 10^{{-6}} \\times 10 = {f_buoy}\\text{{ N}}$（易错点：直接用总体积算成完全浸没浮力 ${f_full}\\text{{ N}}$）。",
        distractors=[f_full, f_full - f_buoy, f_buoy * 2, f_buoy + 1],
        rubric=[
            {"name": "比较物块密度与水密度判断最终状态为漂浮", "points": 3},
            {"name": f"由漂浮条件 $F_{{\\text{{浮}}}}=G=\\rho V g$ 求得 ${f_buoy}\\text{{ N}}$", "points": 3},
        ],
        unit="N",
    )


def _jp10_hard(rng: random.Random) -> dict:
    # 初中物理动态电路：电源 U，定值电阻 R0 与变阻器串联，电流表量程 I_max，求变阻器允许接入的最小阻值 R_min
    R0 = rng.choice([5, 6, 8, 10])
    U = rng.choice([6, 9, 12])
    # 取 I_max = 0.6 A -> R_total_min = U / 0.6 = 10, 15, 20 Ω
    R_total_min = (U * 10) // 6
    if R_total_min <= R0:
        U = 12
        R_total_min = 20
    R_min = R_total_min - R0
    return _make_item(
        stem=f"电源电压恒为 $U = {U}\\text{{ V}}$，定值电阻 $R_0 = {R0}\\ \\Omega$ 与滑动变阻器 $R$ 串联，电路中电流表量程为 $0\\sim 0.6\\text{{ A}}$。为保证电流表安全，求滑动变阻器允许接入电路的最小阻值 $R_{{\\min}}$。",
        answer=R_min,
        solution=f"电路允许最大电流 $I_{{\\max}} = 0.6\\text{{ A}}$，此时总电阻最小 $R_{{\\text{{总}}}} = \\frac{{U}}{{I_{{\\max}}}} = \\frac{{{U}}}{{0.6}} = {R_total_min}\\ \\Omega$，故 $R_{{\\min}} = R_{{\\text{{总}}}} - R_0 = {R_min}\\ \\Omega$。",
        distractors=[R_total_min, R_min + R0 * 2, max(1, R_min - 2), R0],
        rubric=[
            {"name": f"由电流表量程求最小总电阻 $R_{{\\text{{总}}}} = U/I_{{\\max}} = {R_total_min}\\ \\Omega$", "points": 3},
            {"name": f"由串联关系求得 $R_{{\\min}} = {R_min}\\ \\Omega$", "points": 3},
        ],
        unit="ohm",
    )


def _sm02_medium(rng: random.Random) -> dict:
    # 基本不等式求最值：a>0, b>0, a+b=1, 求 k/a + m/b 最小值（1的代换）
    p = rng.choice([1, 2, 3])
    q = rng.choice([2, 3, 4])
    ans = (p + q) ** 2
    return _make_item(
        stem=f"已知正实数 $a, b$ 满足 $a + b = 1$，求 $\\frac{{{p*p}}}{{a}} + \\frac{{{q*q}}}{{b}}$ 的最小值。",
        answer=ans,
        solution=f"利用“1的代换”：$\\left(\\frac{{{p*p}}}{{a}} + \\frac{{{q*q}}}{{b}}\\right)(a+b) = {p*p} + {q*q} + \\frac{{{p*p}b}}{{a}} + \\frac{{{q*q}a}}{{b}} \\ge {p*p}+{q*q}+2\\cdot {p*q} = ({p}+{q})^2 = {ans}$。",
        distractors=[p * p + q * q, 2 * p * q, (p + q) * 2, ans + p * q],
        rubric=[
            {"name": "正确乘以 $(a+b)$ 展开构造基本不等式结构", "points": 3},
            {"name": f"利用均值不等式并验证取等条件求得最小值 ${ans}$", "points": 3},
        ],
    )


def _sm10_medium(rng: random.Random) -> dict:
    # 等差数列前 n 项和性质：已知 S_n 为等差数列前 n 项和，a_3 + a_7 = 2k，求 S_9
    k = rng.choice([4, 6, 8, 10, 12])
    s9 = 9 * k
    return _make_item(
        stem=f"设 $S_n$ 为等差数列 $\\{{a_n\\}}$ 的前 $n$ 项和，若 $a_3 + a_7 = {2*k}$，求 $S_9$ 的值。",
        answer=s9,
        solution=f"由等差中项性质 $a_3 + a_7 = 2a_5 = {2*k} \\Rightarrow a_5 = {k}$，故 $S_9 = \\frac{{9(a_1+a_9)}}{{2}} = 9a_5 = {s9}$。",
        distractors=[18 * k, 5 * k, 10 * k, s9 - k],
        rubric=[
            {"name": f"由等差下标性质得出 $a_5 = {k}$", "points": 2},
            {"name": f"利用 $S_9 = 9a_5$ 求得 ${s9}$", "points": 3},
        ],
    )


def _sc03_medium(rng: random.Random) -> dict:
    # 高中化学氧化还原电子守恒：KMnO4 (+7 -> +2, 得 5e-) 氧化 Fe2+ (+2 -> +3, 失 1e-)
    n_mno4 = rng.choice([2, 3, 4, 5])  # 0.1*n mol? 直接用整数 mol 或 0.2*n -> 整数最清晰
    n_fe = 5 * n_mno4
    return _make_item(
        stem=f"酸性条件下，$\\text{{MnO}}_4^-$ 将 $\\text{{Fe}}^{{2+}}$ 完全氧化为 $\\text{{Fe}}^{{3+}}$，自身被还原为 $\\text{{Mn}}^{{2+}}$。若消耗 ${n_mno4}\\text{{ mol}}\\ \\text{{MnO}}_4^-$，求被氧化的 $\\text{{Fe}}^{{2+}}$ 的物质的量。",
        answer=n_fe,
        solution=f"$\\text{{Mn}}$ 元素化合价由 $+7$ 降至 $+2$（每摩尔得 $5\\text{{ mol }}\\text{{e}}^-$），$\\text{{Fe}}$ 由 $+2$ 升至 $+3$（失 $1\\text{{ mol }}\\text{{e}}^-$）。由得失电子守恒 $n(\\text{{Fe}}^{{2+}})\\times 1 = {n_mno4}\\times 5 = {n_fe}\\text{{ mol}}$。",
        distractors=[n_mno4 * 3, n_mno4 * 2, n_mno4 * 7, n_fe + 2],
        rubric=[
            {"name": "标出 Mn(+7→+2) 与 Fe(+2→+3) 化合价升降数", "points": 2},
            {"name": f"由得失电子守恒求得 ${n_fe}\\text{{ mol}}$", "points": 3},
        ],
        unit="mol",
    )


def _sc08_hard(rng: random.Random) -> dict:
    # 高中化学电化学：惰性电极电解 CuSO4 溶液，阳极产生 O2 (4e- ~ 1 O2)，求阴极析出 Cu (2e- ~ 1 Cu) 的物质的量
    n_o2 = rng.choice([1, 2, 3, 4])
    n_cu = 2 * n_o2
    return _make_item(
        stem=f"用惰性电极电解足量 $\\text{{CuSO}}_4$ 溶液，一段时间后阳极收集到 ${n_o2}\\text{{ mol}}\\ \\text{{O}}_2$（电极反应 $2\\text{{H}}_2\\text{{O}} - 4\\text{{e}}^- = \\text{{O}}_2\\uparrow + 4\\text{{H}}^+$）。求阴极析出金属 $\\text{{Cu}}$ 的物质的量。",
        answer=n_cu,
        solution=f"阳极每生成 $1\\text{{ mol }}\\text{{O}}_2$ 转移 $4\\text{{ mol}}$ 电子，共转移 ${4*n_o2}\\text{{ mol}}$ 电子；阴极 $\\text{{Cu}}^{{2+}} + 2\\text{{e}}^- = \\text{{Cu}}$，故析出 $\\text{{Cu}}$ 为 $\\frac{{{4*n_o2}}}{{2}} = {n_cu}\\text{{ mol}}$。",
        distractors=[n_o2, 4 * n_o2, n_cu + 1, 3 * n_o2],
        rubric=[
            {"name": f"算出电路转移总电子数为 ${4*n_o2}\\text{{ mol}}$", "points": 3},
            {"name": f"由阴极得电子守恒求得 $n(\\text{{Cu}}) = {n_cu}\\text{{ mol}}$", "points": 3},
        ],
        unit="mol",
    )


def _sb03_medium(rng: random.Random) -> dict:
    # 高中生物光合呼吸综合：光照 12h（净光合速率 a）+ 黑暗 12h（呼吸速率 b），求一昼夜有机物净积累量（以 CO2 吸收量计）
    b = rng.choice([2, 3, 4])
    a = b + rng.choice([2, 3, 4, 5])
    # 一昼夜净积累 = 12*a - 12*b
    net = 12 * (a - b)
    return _make_item(
        stem=f"某植物在适宜光照下测得净光合速率（$\\text{{CO}}_2$ 吸收速率）为 ${a}\\text{{ mg/h}}$，黑暗中呼吸速率（$\\text{{CO}}_2$ 释放速率）为 ${b}\\text{{ mg/h}}$。若一天中光照 $12\\text{{ h}}$、黑暗 $12\\text{{ h}}$，求一昼夜该植物净吸收的 $\\text{{CO}}_2$ 总量（单位 mg）。",
        answer=net,
        solution=f"白天净吸收 $12\\times {a} = {12*a}\\text{{ mg}}$，夜间呼吸消耗 $12\\times {b} = {12*b}\\text{{ mg}}$，一昼夜净积累 $= 12\\times ({a} - {b}) = {net}\\text{{ mg}}$（易错点：把净光合误当作总光合而再减去一次白天的呼吸消耗）。",
        distractors=[12 * a, 12 * (a - 2 * b) if a > 2 * b else net + 12, 12 * (a + b), net + 6],
        rubric=[
            {"name": "区分白天表观净光合与夜间呼吸消耗", "points": 3},
            {"name": f"列式 $12\\times {a} - 12\\times {b}$ 算得 ${net}\\text{{ mg}}$", "points": 3},
        ],
        unit="mg",
    )


def _sb05_hard(rng: random.Random) -> dict:
    # 高中生物自由组合 9:3:3:1 变式：两对独立基因 AaBb 自交，A_B_ 紫花、其余白花（9:7），问白花中纯合子占多少（白花 7 份中纯合子 AAbb, aaBB, aabb 共 3 份 -> 3/7 -> 给 7*k 株白花求纯合子期望数 3*k）
    k = rng.choice([2, 3, 4, 5])
    total_white = 7 * k
    homo = 3 * k
    return _make_item(
        stem=f"某植物花色受两对独立遗传的等位基因控制，仅同时含显性基因 $A$ 和 $B$（$A\\_B\\_$）时开紫花，其余基因型均开白花。让 $AaBb$ 自交得 $F_2$（紫花:白花 $= 9:7$）。若从 $F_2$ 白花植株中随机统计 ${total_white}$ 株，其中能稳定遗传（纯合子）的期望株数是多少？",
        answer=homo,
        solution=f"$F_2$ 中白花共占 $\\frac{{7}}{{16}}$，包括 $AAbb(1),\\ Aabb(2),\\ aaBB(1),\\ aaBb(2),\\ aabb(1)$，其中纯合子占白花的 $\\frac{{3}}{{7}}$。故 ${total_white}$ 株白花中纯合子期望为 ${total_white}\\times\\frac{{3}}{{7}} = {homo}$ 株。",
        distractors=[k, 2 * k, 4 * k, homo + 2],
        rubric=[
            {"name": "列出白花 7 份中的纯合子基因型 $AAbb、aaBB、aabb$ 共 3 份", "points": 4},
            {"name": f"计算期望株数 ${total_white}\\times \\frac{{3}}{{7}} = {homo}$", "points": 3},
        ],
    )


TIERED_TEMPLATES: dict[str, list[TierTemplate]] = {
    "SP-01": [
        TierTemplate("SP-01", "medium", 1, 62, "number", "m", _sp01_medium),
        TierTemplate("SP-01", "hard", 1, 42, "number", "m", _sp01_hard),
    ],
    "SP-02": [
        TierTemplate("SP-02", "medium", 1, 62, "number", "N", _sp02_medium),
        TierTemplate("SP-02", "hard", 1, 42, "number", "N", _sp02_hard),
    ],
    "SP-03": [
        TierTemplate("SP-03", "medium", 1, 62, "number", "N", _sp03_medium),
        TierTemplate("SP-03", "hard", 1, 40, "number", "N", _sp03_hard),
    ],
    "SP-04": [
        TierTemplate("SP-04", "medium", 2, 62, "number", "m", _sp04_medium),
        TierTemplate("SP-04", "hard", 2, 42, "number", "m", _sp04_hard),
    ],
    "SP-05": [
        TierTemplate("SP-05", "medium", 2, 62, "number", "N", _sp05_medium),
        TierTemplate("SP-05", "hard", 2, 40, "number", "", _sp05_hard),
    ],
    "SP-07": [TierTemplate("SP-07", "medium", 2, 62, "number", "J", _sp07_medium)],
    "SP-08": [TierTemplate("SP-08", "hard", 4, 42, "number", "J", _sp08_hard)],
    "SP-10": [TierTemplate("SP-10", "medium", 3, 62, "number", "W", _sp10_medium)],
    "SP-11": [TierTemplate("SP-11", "hard", 5, 42, "number", "", _sp11_hard)],
    "SP-12": [TierTemplate("SP-12", "hard", 5, 38, "number", "m", _sp12_hard)],
    "SP-13": [TierTemplate("SP-13", "hard", 5, 40, "number", "m/s", _sp13_hard)],
    "JP-06": [TierTemplate("JP-06", "hard", 2, 44, "number", "N", _jp06_hard)],
    "JP-10": [TierTemplate("JP-10", "hard", 3, 42, "number", "ohm", _jp10_hard)],
    "JM-05": [TierTemplate("JM-05", "medium", 5, 62, "number", "", _jm05_medium)],
    "JM-09": [TierTemplate("JM-09", "medium", 5, 60, "number", "", _jm09_medium)],
    "JM-10": [TierTemplate("JM-10", "hard", 5, 42, "number", "", _jm10_hard)],
    "JM-14": [TierTemplate("JM-14", "hard", 6, 44, "number", "", _jm14_hard)],
    "JM-15": [TierTemplate("JM-15", "hard", 5, 42, "number", "", _jm15_hard)],
    "SM-02": [TierTemplate("SM-02", "medium", 1, 60, "number", "", _sm02_medium)],
    "SM-06": [TierTemplate("SM-06", "hard", 4, 40, "number", "", _sm06_hard)],
    "SM-10": [TierTemplate("SM-10", "medium", 4, 62, "number", "", _sm10_medium)],
    "SM-16": [TierTemplate("SM-16", "hard", 3, 42, "number", "", _sm16_hard)],
    "SC-03": [TierTemplate("SC-03", "medium", 1, 62, "number", "mol", _sc03_medium)],
    "SC-06": [TierTemplate("SC-06", "hard", 4, 42, "number", "", _sc06_hard)],
    "SC-08": [TierTemplate("SC-08", "hard", 3, 42, "number", "mol", _sc08_hard)],
    "SB-03": [TierTemplate("SB-03", "medium", 1, 62, "number", "mg", _sb03_medium)],
    "SB-05": [TierTemplate("SB-05", "hard", 2, 42, "number", "", _sb05_hard)],
    "SB-06": [TierTemplate("SB-06", "hard", 2, 42, "number", "", _sb06_hard)],
}

# Merge extended multi-step Zhongkao & Gaokao templates (total 70+ core nodes)
from app.services.tiered_bank_extra import build_extra_tiered_templates as _build_extra_tiered_templates

for _k, _v in _build_extra_tiered_templates(TierTemplate).items():
    TIERED_TEMPLATES.setdefault(_k, []).extend(_v)


# Official 2025/2026 Zhongkao & Gaokao Exam Blueprint Presets (14 curated blueprints with real section & module proportions)
EXAM_BLUEPRINTS: list[dict] = [
    {
        "id": "gaokao_math_19",
        "name": "2025/2026 新高考数学 · 全国一卷 19 题规范卷",
        "exam_tag": "2025/2026 新高考全国一卷",
        "stage": "senior",
        "subject": "math",
        "count": 19,
        "total_score": 150,
        "duration_min": 120,
        "target_p": 58,
        "paper_format": "exam_mix",
        "choice_count": 11,
        "blank_count": 3,
        "essay_count": 5,
        "tier_mix": {"basic": 6, "medium": 7, "hard": 6},
        "choice": False,
        "sections": [
            {"title": "一、单项选择题", "slot": "choice", "question_kind": "single_choice", "count": 8, "points": [5] * 8, "note": "本题共 8 小题，每小题 5 分，共 40 分。在每小题给出的四个选项中，只有一项是符合题目要求的。"},
            {"title": "二、多项选择与综合辨析", "slot": "choice", "question_kind": "multi_choice", "count": 3, "points": [6] * 3, "note": "本题共 3 小题，每小题 6 分，共 18 分。对标新高考 9-11 题高区分度客观压轴。"},
            {"title": "三、填空题", "slot": "blank", "question_kind": "blank", "count": 3, "points": [5] * 3, "note": "本题共 3 小题，每小题 5 分，共 15 分。"},
            {"title": "四、解答题", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 5, "points": [13, 15, 15, 17, 17], "note": "本题共 5 小题，共 77 分（13+15+15+17+17）。解答应写出文字说明、证明过程或演算步骤。"},
        ],
        "module_weights": {"函数与导数": 0.24, "解析几何": 0.18, "三角与向量": 0.16, "立体几何": 0.14, "概率与统计": 0.12, "数列": 0.10, "预备知识": 0.06},
        "desc": "严格对标 2025/2026 新高考 8+3+3+5 架构（40+18+15+77=150 分，120 分钟，19 题压轴 17 分）",
    },
    {
        "id": "gaokao_math_essay_drill",
        "name": "新高考数学 · 五大解答压轴特训卷（15-19 题）",
        "exam_tag": "高考压轴解答专项",
        "stage": "senior",
        "subject": "math",
        "count": 5,
        "total_score": 77,
        "duration_min": 60,
        "target_p": 46,
        "paper_format": "all_essay",
        "choice_count": 0,
        "blank_count": 0,
        "essay_count": 5,
        "tier_mix": {"basic": 0, "medium": 2, "hard": 3},
        "choice": False,
        "sections": [
            {"title": "一、新高考规范解答题（15-19 题梯度）", "slot": "essay", "count": 5, "points": [13, 15, 15, 17, 17], "note": "本题共 5 小题，共 77 分。覆盖解三角形/数列、立体几何、概率统计、解析几何与函数导数/新定义压轴。"},
        ],
        "module_weights": {"函数与导数": 0.25, "解析几何": 0.20, "立体几何": 0.20, "概率与统计": 0.18, "数列": 0.17},
        "desc": "专攻新高考 5 道主观大题（13+15+15+17+17=77 分，60 分钟），全分步采分点",
    },
    {
        "id": "gaokao_math_std",
        "name": "新高考数学 · 45 分钟核心拉分卷",
        "exam_tag": "高中数学限时拉分测",
        "stage": "senior",
        "subject": "math",
        "count": 9,
        "total_score": 100,
        "duration_min": 45,
        "target_p": 60,
        "paper_format": "exam_mix",
        "choice_count": 4,
        "blank_count": 2,
        "essay_count": 3,
        "tier_mix": {"basic": 3, "medium": 3, "hard": 3},
        "choice": False,
        "sections": [
            {"title": "一、选择题", "slot": "choice", "count": 4, "points": [6, 6, 6, 6], "note": "本题共 4 小题，每小题 6 分，共 24 分。"},
            {"title": "二、填空题", "slot": "blank", "count": 2, "points": [8, 8], "note": "本题共 2 小题，每小题 8 分，共 16 分。"},
            {"title": "三、解答题", "slot": "essay", "count": 3, "points": [18, 20, 22], "note": "本题共 3 小题，共 60 分。解答应写出必要的演算与推理过程。"},
        ],
        "module_weights": {"函数与导数": 0.30, "解析几何": 0.22, "三角与向量": 0.18, "数列": 0.15, "立体几何": 0.15},
        "desc": "4 选择 + 2 填空 + 3 压轴解答（100 分，45 分钟），适合一轮复习当堂拔高",
    },
    {
        "id": "gaokao_physics_std",
        "name": "2025/2026 新高考物理 · 3+1+2 全真规范卷",
        "exam_tag": "2025/2026 新高考 3+1+2",
        "stage": "senior",
        "subject": "physics",
        "count": 15,
        "total_score": 100,
        "duration_min": 75,
        "target_p": 60,
        "paper_format": "exam_mix",
        "choice_count": 10,
        "blank_count": 2,
        "essay_count": 3,
        "tier_mix": {"basic": 5, "medium": 6, "hard": 4},
        "choice": False,
        "sections": [
            {"title": "一、单项选择题", "slot": "choice", "question_kind": "single_choice", "count": 7, "points": [4] * 7, "note": "本题共 7 小题，每小题 4 分，共 28 分。在每小题给出的四个选项中，只有一项符合题目要求。"},
            {"title": "二、多项选择与图像综合", "slot": "choice", "question_kind": "multi_choice", "count": 3, "points": [6] * 3, "note": "本题共 3 小题，每小题 6 分，共 18 分。少选得 3 分，有选错得 0 分。"},
            {"title": "三、非选择题 · 实验探究题", "slot": "blank", "question_kind": "experiment", "min_parts": 2, "count": 2, "points": [6, 9], "note": "本题共 2 小题，共 15 分（一力一电实验与数据处理）。"},
            {"title": "四、非选择题 · 综合计算题", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 3, "points": [10, 13, 16], "note": "本题共 3 小题，共 39 分（10+13+16）。解答应写出必要的文字说明、方程式和重要演算步骤。"},
        ],
        "module_weights": {"电磁学": 0.36, "运动与力": 0.22, "能量与动量": 0.16, "曲线与天体": 0.14, "热光原": 0.12},
        "desc": "严格对标 3+1+2 新高考物理（7单选+3多选+2实验+3计算=100 分，75 分钟，力电比 40%:42%）",
    },
    {
        "id": "gaokao_physics_lab_calc",
        "name": "新高考物理 · 实验+力学电磁压轴大题卷",
        "exam_tag": "高考物理非选突破",
        "stage": "senior",
        "subject": "physics",
        "count": 5,
        "total_score": 54,
        "duration_min": 45,
        "target_p": 48,
        "paper_format": "exam_mix",
        "choice_count": 0,
        "blank_count": 2,
        "essay_count": 3,
        "tier_mix": {"basic": 0, "medium": 2, "hard": 3},
        "choice": False,
        "sections": [
            {"title": "一、力学与电学实验题", "slot": "blank", "question_kind": "experiment", "min_parts": 2, "count": 2, "points": [6, 9], "note": "本题共 2 小题，共 15 分。"},
            {"title": "二、力学与电磁复合场计算大题", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 3, "points": [10, 13, 16], "note": "本题共 3 小题，共 39 分。请写出原始物理方程与临界几何关系。"},
        ],
        "module_weights": {"电磁学": 0.45, "运动与力": 0.25, "能量与动量": 0.20, "曲线与天体": 0.10},
        "desc": "2 实验 + 3 综合计算（54 分，45 分钟），专攻新高考物理主观拉分区",
    },
    {
        "id": "gaokao_chemistry_std",
        "name": "2025/2026 新高考化学 · 3+1+2 全真规范卷",
        "exam_tag": "2025/2026 新高考 3+1+2",
        "stage": "senior",
        "subject": "chemistry",
        "count": 18,
        "total_score": 100,
        "duration_min": 75,
        "target_p": 62,
        "paper_format": "exam_mix",
        "choice_count": 14,
        "blank_count": 0,
        "essay_count": 4,
        "tier_mix": {"basic": 6, "medium": 7, "hard": 5},
        "choice": False,
        "sections": [
            {"title": "一、选择题", "slot": "choice", "question_kind": "single_choice", "count": 14, "points": [3] * 14, "note": "本题共 14 小题，每小题 3 分，共 42 分。在每小题给出的四个选项中，只有一项是符合题目要求的。"},
            {"title": "二、非选择题（原理 / 流程 / 实验 / 有机）", "slot": "essay", "slot_question_kinds": ["essay_multi_part", "essay_multi_part", "experiment", "essay_multi_part"], "min_parts": 2, "count": 4, "points": [14, 15, 14, 15], "note": "本题共 4 小题，共 58 分（14+15+14+15）。涵盖反应原理、工业流程、实验探究与有机合成。"},
        ],
        "module_weights": {"化学反应原理": 0.30, "元素化合物": 0.20, "有机化学": 0.18, "化学实验与工艺": 0.14, "化学计量与反应": 0.10, "物质结构": 0.08},
        "desc": "严格对标 3+1+2 新高考化学（14 单选 42 分 + 4 大非选择题 58 分 = 100 分，75 分钟）",
    },
    {
        "id": "gaokao_biology_std",
        "name": "2025/2026 新高考生物 · 3+1+2 全真规范卷",
        "exam_tag": "2025/2026 新高考 3+1+2",
        "stage": "senior",
        "subject": "biology",
        "count": 20,
        "total_score": 100,
        "duration_min": 75,
        "target_p": 64,
        "paper_format": "exam_mix",
        "choice_count": 15,
        "blank_count": 0,
        "essay_count": 5,
        "tier_mix": {"basic": 7, "medium": 8, "hard": 5},
        "choice": False,
        "sections": [
            {"title": "一、选择题", "slot": "choice", "count": 15, "points": [3] * 15, "note": "本题共 15 小题，每小题 3 分，共 45 分。在每小题给出的四个选项中，只有一项符合题目要求。"},
            {"title": "二、非选择题（代谢 / 调节 / 生态 / 遗传 / 工程）", "slot": "essay", "count": 5, "points": [11, 11, 10, 12, 11], "note": "本题共 5 小题，共 55 分。请使用规范生物学专业术语作答。"},
        ],
        "module_weights": {"遗传与变异": 0.28, "稳态与调节": 0.24, "生态与工程": 0.20, "细胞代谢": 0.12, "细胞基础": 0.10, "细胞分裂": 0.06},
        "desc": "严格对标 3+1+2 新高考生物（15 选择 45 分 + 5 大探究解答 55 分 = 100 分，75 分钟）",
    },
    {
        "id": "zhongkao_math_std",
        "name": "2025 新课标中考数学 · 全真模拟规范卷",
        "exam_tag": "2025 初中学业水平考试",
        "stage": "junior",
        "subject": "math",
        "count": 23,
        "total_score": 120,
        "duration_min": 120,
        "target_p": 68,
        "paper_format": "exam_mix",
        "choice_count": 10,
        "blank_count": 5,
        "essay_count": 8,
        "tier_mix": {"basic": 10, "medium": 8, "hard": 5},
        "choice": False,
        "sections": [
            {"title": "一、选择题", "slot": "choice", "count": 10, "points": [3] * 10, "note": "本大题共 10 小题，每小题 3 分，共 30 分。每小题只有一个正确选项。"},
            {"title": "二、填空题", "slot": "blank", "count": 5, "points": [3] * 5, "note": "本大题共 5 小题，每小题 3 分，共 15 分。"},
            {"title": "三、解答题", "slot": "essay", "min_parts": 2, "count": 8, "points": [8, 8, 9, 9, 9, 10, 10, 12], "note": "本大题共 8 小题，共 75 分。解答时应写出必要的文字说明、证明过程或演算步骤。"},
        ],
        "module_weights": {"平面几何": 0.34, "函数": 0.26, "数与式": 0.16, "方程与不等式": 0.14, "统计与概率": 0.10},
        "desc": "标准 120 分中考卷（10选择 30 分 + 5填空 15 分 + 8解答 75 分，120 分钟，含圆切线与二次函数压轴）",
    },
    {
        "id": "zhongkao_math_final_sprint",
        "name": "中考数学 · 压轴三剑客专项卷（函数/圆/几何）",
        "exam_tag": "中考冲刺拔高专项",
        "stage": "junior",
        "subject": "math",
        "count": 6,
        "total_score": 60,
        "duration_min": 50,
        "target_p": 48,
        "paper_format": "all_essay",
        "choice_count": 0,
        "blank_count": 0,
        "essay_count": 6,
        "tier_mix": {"basic": 0, "medium": 2, "hard": 4},
        "choice": False,
        "sections": [
            {"title": "一、中考几何与函数压轴解答题", "slot": "essay", "min_parts": 2, "count": 6, "points": [8, 9, 10, 10, 11, 12], "note": "本大题共 6 小题，共 60 分。聚焦反比例、圆切线、相似三角形与二次函数动点最值。"},
        ],
        "module_weights": {"函数": 0.50, "平面几何": 0.50},
        "desc": "专攻中考后三道拉分大题（6 题 60 分，50 分钟），适合初三冲刺培优",
    },
    {
        "id": "zhongkao_physics_std",
        "name": "2025 新课标中考物理 · 全真模拟规范卷",
        "exam_tag": "2025 初中学业水平考试",
        "stage": "junior",
        "subject": "physics",
        "count": 22,
        "total_score": 100,
        "duration_min": 90,
        "target_p": 70,
        "paper_format": "exam_mix",
        "choice_count": 10,
        "blank_count": 6,
        "essay_count": 6,
        "tier_mix": {"basic": 9, "medium": 8, "hard": 5},
        "choice": False,
        "sections": [
            {"title": "一、选择题", "slot": "choice", "question_kind": "single_choice", "count": 10, "points": [3] * 10, "note": "本大题共 10 小题，每小题 3 分，共 30 分。"},
            {"title": "二、填空与作图题", "slot": "blank", "question_kind": "blank", "count": 6, "points": [3] * 6, "note": "本大题共 6 小题，每小题 3 分，共 18 分。"},
            {"title": "三、实验探究题", "slot": "essay", "question_kind": "experiment", "min_parts": 2, "count": 3, "points": [6, 9, 9], "note": "本大题共 3 小题，共 24 分（覆盖光学/热学、力学浮力压强与电学伏安法实验）。"},
            {"title": "四、综合应用与计算题", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 3, "points": [9, 9, 10], "note": "本大题共 3 小题，共 28 分。解答时须写出公式与代入单位过程。"},
        ],
        "module_weights": {"电学": 0.30, "压强与浮力": 0.20, "力学基础": 0.16, "功与机械": 0.14, "声光热": 0.14, "电与磁": 0.06},
        "desc": "标准 100 分中考物理（10选+6填+3实验+3计算，90 分钟，力电占比 80%）",
    },
    {
        "id": "zhongkao_chemistry_std",
        "name": "2025 新课标中考化学 · 70 分全真规范卷",
        "exam_tag": "2025 初中学业水平考试",
        "stage": "junior",
        "subject": "chemistry",
        "count": 17,
        "total_score": 70,
        "duration_min": 60,
        "target_p": 70,
        "paper_format": "exam_mix",
        "choice_count": 10,
        "blank_count": 4,
        "essay_count": 3,
        "tier_mix": {"basic": 7, "medium": 6, "hard": 4},
        "choice": False,
        "sections": [
            {"title": "一、选择题", "slot": "choice", "question_kind": "single_choice", "count": 10, "points": [2] * 10, "note": "本大题共 10 小题，每小题 2 分，共 20 分。"},
            {"title": "二、填空与简答题", "slot": "blank", "question_kind": "blank", "count": 4, "points": [6, 6, 6, 6], "note": "本大题共 4 小题，每小题 6 分，共 24 分。"},
            {"title": "三、实验探究与定量计算题", "slot": "essay", "slot_question_kinds": ["experiment", "experiment", "essay_multi_part"], "min_parts": 2, "count": 3, "points": [9, 9, 8], "note": "本大题共 3 小题，共 26 分（气体制取探究 + 流程分析 + 方程式定量计算）。"},
        ],
        "module_weights": {"金属与酸碱盐": 0.28, "常见物质": 0.22, "综合推理与实验": 0.20, "物质构成": 0.14, "溶液": 0.10, "化学变化": 0.06},
        "desc": "标准 70 分新课标中考化学（10单选 20 分 + 4填空 24 分 + 3实验计算 26 分，60 分钟）",
    },
    {
        "id": "zhongkao_biology_std",
        "name": "2025 新课标中考生物 · 100 分全真规范卷",
        "exam_tag": "2025 初中学业水平考试",
        "stage": "junior",
        "subject": "biology",
        "count": 20,
        "total_score": 100,
        "duration_min": 60,
        "target_p": 72,
        "paper_format": "exam_mix",
        "choice_count": 15,
        "blank_count": 3,
        "essay_count": 2,
        "tier_mix": {"basic": 9, "medium": 7, "hard": 4},
        "choice": False,
        "sections": [
            {"title": "一、单项选择题", "slot": "choice", "count": 15, "points": [3] * 15, "note": "本大题共 15 小题，每小题 3 分，共 45 分。"},
            {"title": "二、识图作答与填空题", "slot": "blank", "count": 3, "points": [10, 10, 11], "note": "本大题共 3 小题，共 31 分。结合动植物结构与生理模式图作答。"},
            {"title": "三、科学探究与资料分析题", "slot": "essay", "count": 2, "points": [12, 12], "note": "本大题共 2 小题，每小题 12 分，共 24 分。突出单一变量与对照实验分析。"},
        ],
        "module_weights": {"人体生理": 0.26, "遗传与生态": 0.24, "生命调节": 0.20, "植物生理": 0.14, "细胞与结构": 0.10, "科学探究": 0.06},
        "desc": "标准 100 分中考生物（15选择 45 分 + 3识图填空 31 分 + 2实验探究 24 分，60 分钟）",
    },
    {
        "id": "weekly_unit_check",
        "name": "45 分钟章节周测 · 标准巩固卷（全科通用）",
        "exam_tag": "日常周测规范卷",
        "stage": "all",
        "subject": "all",
        "count": 11,
        "total_score": 60,
        "duration_min": 45,
        "target_p": 70,
        "paper_format": "exam_mix",
        "choice_count": 6,
        "blank_count": 3,
        "essay_count": 2,
        "tier_mix": {"basic": 5, "medium": 4, "hard": 2},
        "choice": False,
        "sections": [
            {"title": "一、选择题", "slot": "choice", "count": 6, "points": [4] * 6, "note": "本题共 6 小题，每小题 4 分，共 24 分。"},
            {"title": "二、填空题", "slot": "blank", "count": 3, "points": [4] * 3, "note": "本题共 3 小题，每小题 4 分，共 12 分。"},
            {"title": "三、解答题", "slot": "essay", "count": 2, "points": [11, 13], "note": "本题共 2 小题，共 24 分。请写出规范解题过程。"},
        ],
        "desc": "6 选择 + 3 填空 + 2 大题（60 分，45 分钟），适合一节正课或家教每周一次阶段闭环检测",
    },
    {
        "id": "quick_omr_quiz",
        "name": "整班 10 题全单选 · OMR 极速扫卡卷（全科通用）",
        "exam_tag": "课堂 15 分钟 OMR 速测",
        "stage": "all",
        "subject": "all",
        "count": 10,
        "total_score": 50,
        "duration_min": 15,
        "target_p": 72,
        "paper_format": "all_choice",
        "choice_count": 10,
        "blank_count": 0,
        "essay_count": 0,
        "tier_mix": {"basic": 5, "medium": 3, "hard": 2},
        "choice": True,
        "sections": [
            {"title": "一、单项选择题（配套 A4 答题卡）", "slot": "choice", "count": 10, "points": [5] * 10, "note": "本题共 10 小题，每小题 5 分，共 50 分。请用 2B 铅笔规范填涂配套答题卡。"},
        ],
        "desc": "全单选配套 A4 标准 OMR 答题卡（50 分，15 分钟），考完手机拍照 30 秒整班秒批",
    },
    {
        "id": "gaokao_math_innovation",
        "name": "2025/2026 新高考数学 · 新定义压轴与创新题特训卷",
        "exam_tag": "2025/2026 新高考创新压轴特训",
        "stage": "senior",
        "subject": "math",
        "count": 6,
        "total_score": 68,
        "duration_min": 60,
        "target_p": 48,
        "paper_format": "exam_mix",
        "choice_count": 0,
        "blank_count": 2,
        "essay_count": 4,
        "tier_mix": {"basic": 0, "medium": 2, "hard": 4},
        "choice": False,
        "innovation_only": True,
        "sections": [
            {"title": "一、开放性构造与新定义小题", "slot": "blank", "question_kind": "blank", "count": 2, "points": [5, 5], "note": "本题共 2 小题，每小题 5 分，共 10 分。支持多种等价合法解。"},
            {"title": "二、新定义压轴与科技情境解答题", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 4, "points": [13, 14, 14, 17], "note": "本题共 4 小题，共 58 分。聚焦第 19 题新定义、结构不良与马尔可夫建模。"},
        ],
        "desc": "专攻新高考第 19 题新定义、开放性函数构造、结构不良三选一与 AI 机器人概率建模（6 题 68 分）",
    },
    {
        "id": "gaokao_physics_innovation",
        "name": "2025/2026 新高考物理 · 前沿科技与实验创新冲刺卷",
        "exam_tag": "2025/2026 新高考物理创新特训",
        "stage": "senior",
        "subject": "physics",
        "count": 6,
        "total_score": 60,
        "duration_min": 50,
        "target_p": 52,
        "paper_format": "exam_mix",
        "choice_count": 1,
        "blank_count": 2,
        "essay_count": 3,
        "tier_mix": {"basic": 0, "medium": 3, "hard": 3},
        "choice": False,
        "innovation_only": True,
        "sections": [
            {"title": "一、前沿科技建模题", "slot": "choice", "question_kind": "single_choice", "count": 1, "points": [6], "note": "本题 6 分，聚焦量子点/海上风电/燃料电池前沿情境。"},
            {"title": "二、实验创新与误差溯源题", "slot": "blank", "question_kind": "experiment", "min_parts": 2, "count": 2, "points": [9, 9], "note": "本题共 2 小题，共 18 分。聚焦缺仪表改装与误差反向诊断。"},
            {"title": "三、大国重器综合大题", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 3, "points": [12, 12, 12], "note": "本题共 3 小题，共 36 分。覆盖新能源车再生制动、探月变轨与电磁弹射。"},
        ],
        "desc": "覆盖新能源再生制动、探月变轨、电磁弹射、无电压表改装实验与误差溯源（6 题 60 分）",
    },
    {
        "id": "gaokao_chemistry_innovation",
        "name": "2025/2026 新高考化学 · 碳中和工艺与开放实验卷",
        "exam_tag": "2025/2026 新高考化学创新特训",
        "stage": "senior",
        "subject": "chemistry",
        "count": 6,
        "total_score": 56,
        "duration_min": 45,
        "target_p": 54,
        "paper_format": "exam_mix",
        "choice_count": 0,
        "blank_count": 3,
        "essay_count": 3,
        "tier_mix": {"basic": 0, "medium": 3, "hard": 3},
        "choice": False,
        "innovation_only": True,
        "sections": [
            {"title": "一、新定义与前沿材料填空", "slot": "blank", "question_kind": "blank", "count": 3, "points": [6, 6, 6], "note": "本题共 3 小题，共 18 分。"},
            {"title": "二、碳中和电催化、锂电回收与开放方案设计", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 3, "points": [12, 13, 13], "note": "本题共 3 小题，共 38 分。"},
        ],
        "desc": "覆盖 CO₂ 电催化还原、磷酸铁锂回收、微型制氯安全评价与工业除杂开放设计（6 题 56 分）",
    },
    {
        "id": "gaokao_biology_innovation",
        "name": "2025/2026 新高考生物 · 基因编辑、生态修复与实验设计卷",
        "exam_tag": "2025/2026 新高考生物创新特训",
        "stage": "senior",
        "subject": "biology",
        "count": 6,
        "total_score": 58,
        "duration_min": 45,
        "target_p": 54,
        "paper_format": "exam_mix",
        "choice_count": 0,
        "blank_count": 3,
        "essay_count": 3,
        "tier_mix": {"basic": 0, "medium": 3, "hard": 3},
        "choice": False,
        "innovation_only": True,
        "sections": [
            {"title": "一、前沿生物科技与基因开关探究", "slot": "blank", "question_kind": "blank", "count": 3, "points": [6, 8, 8], "note": "本题共 3 小题，共 22 分。"},
            {"title": "二、荒山生态修复与自主对照实验设计", "slot": "essay", "question_kind": "essay_multi_part", "min_parts": 2, "count": 3, "points": [12, 12, 12], "note": "本题共 3 小题，共 36 分。"},
        ],
        "desc": "覆盖 CRISPR 基因编辑、合成生物学基因开关、矿山生态修复与酶抑制自主实验设计（6 题 58 分）",
    },
]


def available_tiers_for_code(code: str) -> list[str]:
    from app.services.variants import question_bank_templates

    templates = (*TIERED_TEMPLATES.get(code, ()), *question_bank_templates().get(code, ()))
    present = {t.tier for t in templates}
    return ["basic", *(tier for tier in ("medium", "hard") if tier in present)]


def pick_tier_template(code: str, target_band: int) -> TierTemplate | None:
    """Select medium or hard template when target difficulty calls for real cognitive depth."""
    candidates = TIERED_TEMPLATES.get(code, [])
    if not candidates:
        return None
    if target_band <= 52:
        hard = [c for c in candidates if c.tier == "hard"]
        if hard:
            return hard[0]
        return candidates[-1]
    if target_band <= 72:
        med = [c for c in candidates if c.tier == "medium"]
        if med:
            return med[0]
        # If only hard exists and target is around 55-62, use hard for genuine depth
        if target_band <= 60:
            return candidates[0]
    return None
