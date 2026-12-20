"""Expanded Physics innovation question bank (+40 authentic parametric templates: 25 Senior + 15 Junior).

Covers all 5 Zhongkao/Gaokao innovation archetypes across 38 distinct PEP physics nodes
(intentionally keeping JP-14 unmatched so negative unmatched-node guard tests remain valid).
"""

from __future__ import annotations

import math
import random
from typing import Any

from .base import inn_mp


# ==============================================================================
# Senior Physics Expansion (+25)
# ==============================================================================


def _sp01_new_def_jerk(rng: random.Random) -> dict[str, Any]:
    j = rng.choice([2, 4])
    t = rng.choice([2, 3])
    a_end = j * t
    dv = j * t * t // 2
    return inn_mp(
        code="SP-01", stage="senior", subject="physics", innovation_type="new_definition",
        context_carrier="高铁平顺性新定义·急动度（Jerk）与 a-t 图像面积",
        stem=f"【新定义·高铁急动度】在复兴号高铁乘坐舒适度评估中，定义加速度的变化率为“急动度” $J=\\dfrac{{\\Delta a}}{{\\Delta t}}$（单位 $\\text{{m/s}}^3$）。某列车从静止启动，$0\\sim {t}\\text{{ s}}$ 内加速度由 $0$ 随时间均匀增大，急动度恒为 $J={j}\\text{{ m/s}}^3$。",
        parts=[
            (f"求第 ${t}\\text{{ s}}$ 末列车的瞬时加速度大小（$\\text{{m/s}}^2$）。", str(a_end), 4, "number"),
            (f"类比 $v-t$ 图面积求位移，利用 $a-t$ 图像面积求前 ${t}\\text{{ s}}$ 末列车的速度大小（$\\text{{m/s}}$）。", str(dv), 6, "number"),
        ],
        solution=f"$a=Jt={j}\\times {t}={a_end}\\text{{ m/s}}^2$；$a-t$ 图像为底 ${t}$、高 ${a_end}$ 的三角形，面积 $\\Delta v=\\frac{{1}}{{2}}a t={dv}\\text{{ m/s}}$。",
        hints=[
            "提示1（类比加速度）：加速度是速度变化率，急动度就是加速度的变化率。",
            "提示2（图像面积迁移）：$a-t$ 图线与时间轴围成的面积等于速度变化量 $\\Delta v$。",
            "提示3（防错公式）：变加速运动不能直接套用 $v=at$。",
        ],
    )


def _sp02_tech_cable_bridge(rng: random.Random) -> dict[str, Any]:
    m = rng.choice([1000, 2000])
    # Two symmetrical cables at 30 deg to horizontal -> 2 T sin30 = mg => T = mg!
    t_force = m * 10
    return inn_mp(
        code="SP-02", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="超级工程·斜拉桥对称钢索动态平衡受力",
        stem=f"【科技情境·斜拉桥钢索】某斜拉桥一段质量 $m={m}\\text{{ kg}}$ 的箱梁由左右两根对称钢索共同吊起，每根钢索与水平桥面夹角均为 $30^\\circ$（取 $g=10\\text{{ m/s}}^2$）。",
        parts=[
            ("求每根钢索承受的拉力大小 $T$（N）。", str(t_force), 5, "number"),
            ("若为美化桥塔降低桥塔高度，使钢索与水平面夹角减小，钢索拉力将增大还是减小？说明理由。", "增大，因 T=mg/(2sinθ) 随 θ 减小而增大", 5, "text"),
        ],
        solution=f"竖直方向平衡 $2T\\sin 30^\\circ=mg\\Rightarrow T=mg={t_force}\\text{{ N}}$；$\\theta$ 减小时 $\\sin\\theta$ 变小，故拉力 $T$ 增大。",
        hints=[
            "提示1（正交分解）：两根钢索水平分力抵消，竖直分力之和平衡重力。",
            "提示2（找准夹角）：与水平面夹角 $30^\\circ$，竖直分量乘 $\\sin 30^\\circ = 0.5$。",
            "提示3（动态趋势）：塔越矮索越平，拉力急剧增大。",
        ],
    )


def _sp03_tech_smart_conveyor(rng: random.Random) -> dict[str, Any]:
    mu = rng.choice([0.2, 0.4])
    v = rng.choice([4, 8])
    a = round(mu * 10, 1)
    t_sync = round(v / a, 2)
    x_rel = round(v * t_sync / 2, 2)
    return inn_mp(
        code="SP-03", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="智慧物流·水平高速分拣传送带划痕与加速",
        stem=f"【科技情境·智能分拣】水平高速分拣传送带以恒定速率 $v={v}\\text{{ m/s}}$ 运行，将一快递包裹无初速轻放于传送带左端，包裹与传送带间动摩擦因数 $\\mu={mu}$，$g=10\\text{{ m/s}}^2$，传送带足够长。",
        parts=[
            ("求包裹加速至与传送带共速所需时间 $t$（s）。", f"{t_sync:g}", 4, "number"),
            ("求包裹在传送带上留下的相对滑动划痕长度 $\\Delta x$（m）。", f"{x_rel:g}", 6, "number"),
        ],
        solution=f"加速度 $a=\\mu g={a:g}\\text{{ m/s}}^2$，共速时间 $t=v/a={t_sync:g}\\text{{ s}}$；传送带位移 $vt$，包裹位移 $vt/2$，相对位移 $\\Delta x=vt/2={x_rel:g}\\text{{ m}}$。",
        hints=[
            "提示1（受力分析）：水平仅受向右滑动摩擦力 $f=\\mu mg$。",
            "提示2（各自算位移）：传送带匀速 $x_带=vt$，包裹匀加速 $x_物=\\frac{1}{2}vt$。",
            "提示3（划痕即相对位移）：两者位移之差恰等于包裹自身位移。",
        ],
    )


def _sp04_tech_drone_drop(rng: random.Random) -> dict[str, Any]:
    t = rng.choice([2, 3, 4])
    h = 5 * t * t
    v0 = rng.choice([10, 15])
    x = v0 * t
    return inn_mp(
        code="SP-04", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="应急救援·无人机平抛空投救灾物资提前量",
        stem=f"【科技情境·应急空投】一架救援无人机在距地面高度 $h={h}\\text{{ m}}$ 处以水平速度 $v_0={v0}\\text{{ m/s}}$ 匀速飞行，忽略空气阻力，$g=10\\text{{ m/s}}^2$。",
        parts=[
            ("为使救灾包裹准确落入前方目标点，无人机应在距目标点水平距离多少米处提前投放？", str(x), 5, "number"),
            ("求包裹落地瞬间竖直分速度大小及速度方向与水平方向夹角的正切值。", f"{10 * t} m/s，tanθ={round(10 * t / v0, 2):g}", 5, "text"),
        ],
        solution=f"下落时间 $t=\\sqrt{{2h/g}}={t}\\text{{ s}}$，提前水平距离 $x=v_0 t={x}\\text{{ m}}$；落地竖直速度 $v_y=gt={10 * t}\\text{{ m/s}}$，$\\tan\\theta=v_y/v_0={round(10 * t / v0, 2):g}$。",
        hints=[
            "提示1（独立性原理）：下落时间只由高度决定 $t=\\sqrt{2h/g}$。",
            "提示2（惯性水平飞行）：投放瞬间包裹具有与无人机相同的水平初速度 $v_0$。",
            "提示3（速度偏角）：$\\tan\\theta=v_y/v_0$，注意与位移偏角区别。",
        ],
        fig={"type": "projectile", "params": {"v0": v0, "h": h}, "strict_match": True},
    )


def _sp05_tech_banked_track(rng: random.Random) -> dict[str, Any]:
    r = rng.choice([10, 40])
    v_min = int(math.isqrt(10 * r))
    return inn_mp(
        code="SP-05", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="游乐工程·过山车竖直圆轨道最高点安全临界",
        stem=f"【科技情境·过山车安全】某无动力过山车沿半径 $R={r}\\text{{ m}}$ 的竖直光滑圆形轨道内侧通过最高点（忽略空气阻力，$g=10\\text{{ m/s}}^2$）。",
        parts=[
            ("求过山车安全通过轨道最高点而不脱离轨道的最小速率 $v_{\\min}$（m/s）。", str(v_min), 4, "number"),
            (f"若过山车以 $v={2 * v_min}\\text{{ m/s}}$ 通过最高点，求一名质量 $50\\text{{ kg}}$ 乘客对座椅的压力大小（N）。", "1500", 6, "number"),
        ],
        solution=f"临界条件 $mg=mv_{{\\min}}^2/R\\Rightarrow v_{{\\min}}=\\sqrt{{gR}}={v_min}\\text{{ m/s}}$；以 $2v_{{\\min}}$ 通过时 $N+mg=m(4gR)/R=4mg\\Rightarrow N=3mg=1500\\text{{ N}}$。",
        hints=[
            "提示1（轻绳/内轨模型）：最高点轨道只能向下压不能向上拉，临界压力为 0。",
            "提示2（合外力提供向心力）：最高点向下合力为 $N+mg$。",
            "提示3（牛顿第三定律）：乘客对座椅压力大小等于座椅对乘客弹力。",
        ],
        fig={"type": "circular_motion", "params": {"R": r}, "strict_match": True},
    )


def _sp06_new_def_lagrange_sync(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([2, 3])
    return inn_mp(
        code="SP-06", stage="senior", subject="physics", innovation_type="new_definition",
        context_carrier="深空新定义·双星共转角速度与开普勒比率",
        stem=f"【新定义·双星系统】宇宙中两颗相距 $L$ 的孤立恒星绕共同质心做匀速圆周运动（角速度 $\\omega$ 相同），质量分别为 $m_1=m$ 与 $m_2={k}m$。",
        parts=[
            (f"求两颗恒星各自做圆周运动的轨道半径之比 $r_1:r_2$。", f"{k}∶1", 4, "text"),
            (f"求两星线速度之比 $v_1:v_2$ 及向心加速度之比 $a_1:a_2$。", f"{k}∶1，{k}∶1", 6, "text"),
        ],
        solution=f"两星间万有引力互为向心力：$m_1\\omega^2 r_1=m_2\\omega^2 r_2\\Rightarrow r_1:r_2=m_2:m_1={k}:1$；因角速度相同，由 $v=\\omega r$ 与 $a=\\omega^2 r$ 知线速度比与加速度比均等于半径比 ${k}:1$。",
        hints=[
            "提示1（双星三大特点）：同周期、同角速度、向心力大小相等。",
            "提示2（反比关系）：质量越小的星离质心越远，半径越大。",
            "提示3（同 ω 推论）：$v\\propto r$，$a\\propto r$。",
        ],
    )


def _sp07_lab_energy_verify(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SP-07", stage="senior", subject="physics", innovation_type="lab_innovation",
        context_carrier="力学实验创新·智能手机光电门验证机械能守恒",
        stem="【实验创新·验证机械能守恒】某组改用气垫导轨、滑块和双光电门替代传统打点计时器验证机械能守恒，测得滑块下落过程重力势能减少量 $\\Delta E_p$ 略大于动能增加量 $\\Delta E_k$。",
        parts=[
            ("说明实验中通常出现 $\\Delta E_p$ 略大于 $\\Delta E_k$ 的主要系统误差来源，并判断实验是否必须测量重物质量 $m$。", "存在空气阻力与导轨/纸带摩擦做负功；不需要测质量 m（两侧约去）", 5, "text"),
            ("若某次数据处理意外得出 $\\Delta E_k > \\Delta E_p$，指出一种最可能的操作失误。", "释放前先松手后开电源（或给物体施加了向下的初速度）", 5, "text"),
        ],
        solution="阻力做负功消耗机械能使 $\\Delta E_p>\\Delta E_k$，而 $mgh=\\frac{1}{2}mv^2$ 两边消去 $m$ 无需测质量；若 $\\Delta E_k>\\Delta E_p$ 通常是打第一点时物体已有初速度或高度读数偏小。",
        hints=[
            "提示1（系统误差方向）：阻力只会让动能偏小，不会让动能偏大。",
            "提示2（质量消去）：比较 $gh$ 与 $v^2/2$ 即可验证守恒。",
            "提示3（反常排查）：$\\Delta E_k>\\Delta E_p$ 必是初速不为零或测量读错。",
        ],
    )


def _sp09_tech_inkjet_deflect(rng: random.Random) -> dict[str, Any]:
    v0 = rng.choice([20, 40])
    l = 0.2
    t = round(l / v0, 4)
    return inn_mp(
        code="SP-09", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="精密制造·静电喷墨打印带电微滴偏转控制",
        stem=f"【科技情境·静电喷墨】高速静电喷墨打印头中，带电墨滴以水平初速度 $v_0={v0}\\text{{ m/s}}$ 垂直进入长 $L={l}\\text{{ m}}$ 的匀强偏转电场，在电场中竖直加速度为 $a=4000\\text{{ m/s}}^2$（忽略重力）。",
        parts=[
            ("求墨滴穿越偏转极板所用的时间 $t$（s）。", f"{t:g}", 4, "number"),
            ("求墨滴离开极板时的竖直偏转位移 $y$（cm）。", f"{round(0.5 * 4000 * t * t * 100, 2):g}", 6, "number"),
        ],
        solution=f"水平匀速 $t=L/v_0={t:g}\\text{{ s}}$；竖直初速为零匀加速 $y=\\frac{{1}}{{2}}at^2={round(0.5 * 4000 * t * t, 4):g}\\text{{ m}}={round(0.5 * 4000 * t * t * 100, 2):g}\\text{{ cm}}$。",
        hints=[
            "提示1（类平抛分解）：水平方向不受电场力做匀速直线运动。",
            "提示2（竖直偏转）：$y=\\frac{1}{2}at^2$。",
            "提示3（注意单位）：结果换算成厘米（乘 100）。",
        ],
    )


def _sp10_open_circuit_design(rng: random.Random) -> dict[str, Any]:
    rx = rng.choice([5, 500])
    conn = "外接法" if rx == 5 else "内接法"
    bias = "偏小" if rx == 5 else "偏大"
    return inn_mp(
        code="SP-10", stage="senior", subject="physics", innovation_type="open_ended",
        context_carrier="开放性电路设计·伏安法内外接自主判别与误差",
        stem=f"【开放性试题·电路选型】现有待测电阻 $R_x\\approx {rx}\\ \\Omega$，电流表内阻 $R_A\\approx 1\\ \\Omega$，电压表内阻 $R_V\\approx 3000\\ \\Omega$，需用伏安法较准确测出 $R_x$。",
        parts=[
            ("判断应采用电流表内接法还是外接法，并写出定量判据 $R_x$ 与 $\\sqrt{R_A R_V}$ 的比较过程。", f"{conn}（√(R_A R_V)≈54.8 Ω）", 5, "text"),
            ("所选接法的系统误差会导致 $R_x$ 测量值偏大还是偏小？说明原因。", f"{bias}", 5, "text"),
        ],
        solution=f"临界值 $\\sqrt{{R_A R_V}}\\approx 54.8\\ \\Omega$；$R_x={rx}\\ \\Omega$ 应选{conn}（大内偏大、小外偏小），故测量值{bias}。",
        hints=[
            "提示1（几何均值判据）：拿 $R_x$ 与 $\\sqrt{R_A R_V}$ 比大小。",
            "提示2（口诀检验）：“大内偏大、小外偏小”。",
            "提示3（溯源物理）：内接法电压表多测了电流表分压，外接法电流表多测了电压表分流。",
        ],
        fig={"type": "circuit", "params": {}, "strict_match": True},
    )


def _sp11_tech_mass_spec(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([2, 4])
    return inn_mp(
        code="SP-11", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="同位素分析·质谱仪分离不同质量带电粒子",
        stem=f"【科技情境·质谱仪】两个电荷量相同（均为 $q$）、质量分别为 $m_1=m$ 与 $m_2={k}m$ 的同位素离子，从静止经同一加速电压 $U$ 加速后，垂直射入同一匀强磁场 $B$ 中偏转半圆打在照相底片上。",
        parts=[
            ("求两离子离开加速电场时的速率之比 $v_1:v_2$。", f"√{k}∶1", 5, "text"),
            ("求两离子在底片上落点到入射狭缝的距离之比 $d_1:d_2$。", f"1∶√{k}", 6, "text"),
        ],
        solution=f"由 $qU=\\frac{{1}}{{2}}mv^2$ 得 $v\\propto 1/\\sqrt{{m}}$，故 $v_1:v_2=\\sqrt{{{k}}}:1$；偏转半径 $R=\\dfrac{{mv}}{{qB}}=\\dfrac{{1}}{{B}}\\sqrt{{\\dfrac{{2mU}}{{q}}}}\\propto \\sqrt{{m}}$，直径比 $d_1:d_2=1:\\sqrt{{{k}}}$。",
        hints=[
            "提示1（动能定理）：同电压加速下两离子动能相同，质量大的速度反而慢。",
            "提示2（合并半径式）：把 $v=\\sqrt{2qU/m}$ 代入 $R=mv/(qB)$，消去 $v$ 得 $R\\propto\\sqrt{m/q}$。",
            "提示3（落点距离）：半圆轨迹落点间距等于直径 $2R$。",
        ],
        fig={"type": "magnetic_field", "params": {}, "strict_match": True},
    )


def _sp12_tech_velocity_filter(rng: random.Random) -> dict[str, Any]:
    e_val = rng.choice([2000, 4000])
    b_val = rng.choice([0.1, 0.2])
    v = int(round(e_val / b_val))
    return inn_mp(
        code="SP-12", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="粒子加速器·正交电磁场速度选择器筛选机理",
        stem=f"【科技情境·速度选择器】某正交电磁复合场速度选择器内匀强电场场强 $E={e_val}\\text{{ V/m}}$、匀强磁场磁感应强度 $B={b_val}\\text{{ T}}$，一束正负混合离子沿中轴线水平射入。",
        parts=[
            ("求能沿直线匀速穿过速度选择器的粒子速率 $v$（m/s）。", str(v), 4, "number"),
            ("该筛选速率是否与粒子的带电性质（正负）及比荷 $q/m$ 有关？若粒子从右端反向射入能否直线通过？", "与电性、比荷均无关；反向射入不能通过（电场力与洛伦兹力同向）", 6, "text"),
        ],
        solution=f"直线通过需 $qE=qvB\\Rightarrow v=E/B={v}\\text{{ m/s}}$，电量 $q$ 约去且正负电荷两力同时反向仍平衡；但反向射入时洛伦兹力反向而电场力不变，两力同向必偏转。",
        hints=[
            "提示1（二力平衡）：直线匀速条件是电场力与洛伦兹力等大反向。",
            "提示2（正负电荷检验）：电性反号使两力同时反号，依然平衡。",
            "提示3（速度反向检验）：速度反向仅改变洛伦兹力方向，不改电场力方向。",
        ],
        fig={"type": "magnetic_field", "params": {}, "strict_match": True},
    )


def _sp13_lab_lenz_damping(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SP-13", stage="senior", subject="physics", innovation_type="lab_innovation",
        context_carrier="电磁实验创新·磁铁穿过开缝铝管与闭合铝管对比",
        stem="【实验创新·电磁阻尼对比】取两根完全相同的铝管，一根完整闭合，另一根沿母线切开一条细长竖缝。将同一强磁铁分别从两管上端静止释放，观察到完整铝管中磁铁下落极慢，而开缝铝管中几乎做自由落体。",
        parts=[
            ("用楞次定律解释完整铝管中磁铁下落变慢的能量转化与受力原因。", "磁通量变化在闭合管壁激发感应涡流，涡流磁场阻碍磁铁相对运动，重力势能转化为焦耳热", 5, "text"),
            ("开缝铝管中为何仍存在感应电动势却几乎无电磁阻尼？", "切缝断开环形闭合回路，无法形成宏观大涡流，故安培阻力极小", 5, "text"),
        ],
        solution="闭合铝管形成环形涡流产生阻碍相对运动的向上磁力（来拒去留），机械能转化为内能；开缝破坏环形闭合通路，仅有电动势无大电流，阻尼消失。",
        hints=[
            "提示1（电磁感应条件）：产生电动势只需磁通变化，产生电流还需闭合回路。",
            "提示2（楞次定律）：感应电流的磁场总是阻碍相对运动。",
            "提示3（能量视角）：下落变慢意味着部分重力势能变成了铝管焦耳热。",
        ],
        fig={"type": "em_induction", "params": {}, "strict_match": True},
    )


def _sp14_tech_smart_grid(rng: random.Random) -> dict[str, Any]:
    n1, n2 = rng.choice([(1000, 100), (2000, 100)])
    ratio = n1 // n2
    u1 = 2200
    u2 = u1 // ratio
    return inn_mp(
        code="SP-14", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="智能电网·理想降压变压器动态负荷响应",
        stem=f"【科技情境·智能配电】某小区智能箱式理想变压器原、副线圈匝数分别为 $n_1={n1}$、$n_2={n2}$，原线圈接入有效值 $U_1={u1}\\text{{ V}}$ 的交流电源。",
        parts=[
            ("求副线圈空载及带载时的输出电压有效值 $U_2$（V）。", str(u2), 4, "number"),
            ("傍晚用电高峰期居民并联接入更多电器时，分析副线圈总电阻、副线圈电流 $I_2$ 及原线圈输入功率 $P_1$ 的变化。", "总电阻减小，I₂ 增大，原线圈输入功率 P₁ 随之增大", 6, "text"),
        ],
        solution=f"由 $U_1/U_2=n_1/n_2$ 得 $U_2={u2}\\text{{ V}}$；并联用电器增多使总负载电阻减小，$U_2$ 不变故 $I_2$ 增大、输出功率 $P_2$ 增大，由 $P_1=P_2$ 知输入功率随之增大。",
        hints=[
            "提示1（因果顺序）：输入电压决定输出电压，输出功率决定输入功率！",
            "提示2（并联效应）：并联支路越多，等效总电阻越小。",
            "提示3（电流方向）：$I_2$ 增大必然带动 $I_1=(n_2/n_1)I_2$ 增大。",
        ],
        fig={"type": "transformer_ac", "params": {"n1": n1, "n2": n2}, "strict_match": True},
    )


def _sp15_open_photoelectric(rng: random.Random) -> dict[str, Any]:
    w0 = rng.choice([2.0, 2.5])
    hv = w0 + 1.5
    return inn_mp(
        code="SP-15", stage="senior", subject="physics", innovation_type="open_ended",
        context_carrier="开放性近代物理·光电效应遏止电压调控方案",
        stem=f"【开放性试题·光电管调控】某光电管阴极金属逸出功 $W_0={w0:g}\\text{{ eV}}$，用光子能量 $h\\nu={hv:g}\\text{{ eV}}$ 的单色光照射时发生光电效应。",
        parts=[
            ("求光电子的最大初动能 $E_{km}$（eV）与对应的遏止电压 $U_c$（V）。", "1.5 eV，1.5 V", 5, "text"),
            ("为增大遏止电压 $U_c$，请给出 1 种可行方法并指出单纯增大入射光强度能否增大 $U_c$。", "改用更高频率（更短波长）的单色光或换用逸出功更小的金属；单纯增大光强不能增大 U_c", 5, "text"),
        ],
        solution=f"由爱因斯坦光电效应方程 $E_{{km}}=h\\nu-W_0=1.5\\text{{ eV}}$，$U_c=E_{{km}}/e=1.5\\text{{ V}}$；遏止电压仅由入射光频率和金属逸出功决定，光强只影响饱和光电流。",
        hints=[
            "提示1（方程核心）：$E_{km}=h\\nu-W_0=eU_c$。",
            "提示2（单位换算）：动能是多少 eV，遏止电压数值上就是多少 V。",
            "提示3（高频易错）：增大光强增加单位时间光子数（增大饱和电流），不增加单个光子能量。",
        ],
    )


def _sp18_lab_elevator_scale(rng: random.Random) -> dict[str, Any]:
    m = rng.choice([50, 60])
    a = rng.choice([2, 3])
    return inn_mp(
        code="SP-18", stage="senior", subject="physics", innovation_type="lab_innovation",
        context_carrier="手机传感器实验·电梯启动与制动超重失重定量",
        stem=f"【传感器实验·超重失重】某同学质量 $m={m}\\text{{ kg}}$，站在高层电梯内的电子体重计上并用手机加速度传感器记录到：启动上升阶段加速度向上 $a={a}\\text{{ m/s}}^2$，随后匀速，最后减速到站加速度向下 $a={a}\\text{{ m/s}}^2$（$g=10\\text{{ m/s}}^2$）。",
        parts=[
            ("分别计算启动加速上升与减速到站两个阶段电子秤的示数（换算为 N）。", f"{m * (10 + a)} N，{m * (10 - a)} N", 5, "text"),
            ("减速上升阶段人处于超重还是失重状态？判断该过程中人的实际重力是否发生变化。", "失重状态；实际重力不变（仅视重小于重力）", 5, "text"),
        ],
        solution=f"加速上升 $N_1=m(g+a)={m * (10 + a)}\\text{{ N}}$（超重）；减速上升加速度向下 $N_2=m(g-a)={m * (10 - a)}\\text{{ N}}$（失重）；超重失重只看加速度方向，物体真实重力始终为 $mg$。",
        hints=[
            "提示1（判据唯一）：加速度向上就超重，加速度向下就失重，与速度方向无关。",
            "提示2（牛二列式）：向上加速 $N-mg=ma$；向下加速 $mg-N=ma$。",
            "提示3（辨析概念）：真实重力不变，变化的是支持力/压力（视重）。",
        ],
    )


def _sp20_tech_centrifuge(rng: random.Random) -> dict[str, Any]:
    r1, r2 = 0.1, 0.2
    mu = 0.4
    w_crit = int(round(math.sqrt(mu * 10 / r2)))
    return inn_mp(
        code="SP-20", stage="senior", subject="physics", innovation_type="cross_discipline",
        context_carrier="理生跨学科·水平转盘与医用离心机临界滑动次序",
        stem=f"【跨学科综合·转盘离心】水平旋转平台上距转轴 $r_1={r1}\\text{{ m}}$ 和 $r_2={r2}\\text{{ m}}$ 处放有两个同材质小样本盒（动摩擦因数均为 $\\mu={mu}$，$g=10\\text{{ m/s}}^2$），随平台缓慢增大角速度 $\\omega$。",
        parts=[
            ("判断哪个样本盒先发生相对滑动并说明理由。", "外侧 r₂=0.2 m 处先滑动（所需向心力 mω²r 更大）", 4, "text"),
            ("求外侧样本盒刚要滑动时的临界角速度 $\\omega_0$（rad/s，可用根式表示）。", f"√{int(round(mu * 10 / r2))} rad/s（2√5 rad/s）", 6, "text"),
        ],
        solution=f"静摩擦力提供向心力 $f=m\\omega^2 r\\le \\mu mg\\Rightarrow \\omega_{{\\max}}=\\sqrt{{\\mu g/r}}$；半径越大临界角速度越小，故外侧先滑，$\\omega_0=\\sqrt{{0.4\\times 10/0.2}}=\\sqrt{{20}}=2\\sqrt{{5}}\\text{{ rad/s}}$。",
        hints=[
            "提示1（同轴同 ω）：同一转盘上角速度 $\\omega$ 相等。",
            "提示2（临界方程）：最大静摩擦等于所需向心力 $\\mu mg=m\\omega^2 r$，与质量无关。",
            "提示3（比较半径）：$r$ 在分母，外侧先达到最大静摩擦。",
        ],
    )


def _sp21_tech_beidou_geo(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([4, 9])
    return inn_mp(
        code="SP-21", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="北斗导航·地球同步卫星与中轨卫星周期对比",
        stem=f"【科技情境·北斗星座】北斗导航系统包含不同高度的圆轨道卫星。设甲、乙两颗卫星绕地球做匀速圆周运动的轨道半径之比 $r_甲:r_乙=1:{k}$。",
        parts=[
            ("依据开普勒第三定律求两卫星运行周期之比 $T_甲:T_乙$。", f"1∶{int(round(k ** 1.5))}", 5, "text"),
            ("求两卫星线速度之比 $v_甲:v_乙$，并说明地球同步卫星为何必定位于赤道正上方固定高度。", f"{int(round(k ** 0.5))}∶1；轨道平面必过地心且周期恒为 24 h", 5, "text"),
        ],
        solution=f"由 $T^2\\propto r^3$ 得 $T_甲:T_乙=1:{k}^{{3/2}}=1:{int(round(k**1.5))}$；由 $v=\\sqrt{{GM/r}}$ 得 $v_甲:v_乙=\\sqrt{{{k}}}:1={int(round(k**0.5))}:1$。",
        hints=[
            "提示1（高轨低速大周期）：轨道越高，线速度越小，周期越大。",
            "提示2（指数换算）：$T\\propto r^{3/2}$，$v\\propto r^{-1/2}$。",
            "提示3（同步卫星定点条件）：圆心必为地心且与地球自转同周期。",
        ],
    )


def _sp22_tech_ev_const_power(rng: random.Random) -> dict[str, Any]:
    p_kw = rng.choice([60, 80, 100])
    f_res = rng.choice([2000, 4000])
    v_max = p_kw * 1000 // f_res
    return inn_mp(
        code="SP-22", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="新能源汽车·恒定功率启动最大车速与加速度",
        stem=f"【科技情境·电车动力】某质量 $m=2000\\text{{ kg}}$ 的纯电动汽车以恒定额定功率 $P={p_kw}\\text{{ kW}}$ 在平直公路上启动，所受行驶阻力恒为 $f={f_res}\\text{{ N}}$。",
        parts=[
            ("求汽车能达到的最大行驶速度 $v_m$（m/s）。", str(v_max), 4, "number"),
            (f"求当车速为最大速度一半（${v_max // 2}\\text{{ m/s}}$）时汽车的瞬时加速度大小（$\\text{{m/s}}^2$）。", f"{round(f_res / 2000, 2):g}", 6, "number"),
        ],
        solution=f"最大速度时牵引力 $F=f$，$v_m=P/f={p_kw * 1000}/{f_res}={v_max}\\text{{ m/s}}$；车速为 $v_m/2$ 时牵引力 $F'=2f$，由 $2f-f=ma$ 得 $a=f/m={round(f_res / 2000, 2):g}\\text{{ m/s}}^2$。",
        hints=[
            "提示1（功率公式）：$P=Fv$，千万别忘把 kW 换算成 W（乘 1000）。",
            "提示2（最大速度条件）：加速度减为 0 时牵引力等于阻力。",
            "提示3（半速翻倍）：功率恒定时速度减半则牵引力翻倍为 $2f$。",
        ],
    )


def _sp23_tech_space_recoil(rng: random.Random) -> dict[str, Any]:
    m_sat = rng.choice([90, 190])
    m_gas = 10
    v_gas = 400
    v_sat = round(m_gas * v_gas / m_sat, 2)
    return inn_mp(
        code="SP-23", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="航天推进·霍尔电推反冲与动量守恒变轨",
        stem=f"【科技情境·星箭反冲】静止在太空中总质量为 ${m_sat + m_gas}\\text{{ kg}}$ 的试验卫星，向后瞬时喷出质量 $m_1={m_gas}\\text{{ kg}}$ 的推进工质，工质相对原惯性系的速度为 $v_1={v_gas}\\text{{ m/s}}$。",
        parts=[
            ("求喷气后卫星主体获得的反冲速度大小（m/s，保留两位小数）。", f"{v_sat:g}", 5, "number"),
            ("说明火箭在真空中没有空气可“反推”却依然能加速的物理原理。", "系统合外力为零动量守恒，喷出工质对火箭产生反作用推力", 5, "text"),
        ],
        solution=f"喷气前后动量守恒 $0=m_1 v_1 - m_2 v_2$，$m_2={m_sat}\\text{{ kg}}$，故 $v_2={m_gas}\\times {v_gas}/{m_sat}={v_sat:g}\\text{{ m/s}}$；推进依靠工质相互作用内力而非空气反作用。",
        hints=[
            "提示1（注意剩余质量）：喷出工质后卫星主体质量为总质量减去喷出质量！",
            "提示2（动量守恒方向）：工质与主体速度方向相反。",
            "提示3（破除误区）：真空中无空气阻力，火箭反冲效率反而更高。",
        ],
    )


def _sp25_cross_seismic_wave(rng: random.Random) -> dict[str, Any]:
    lam = rng.choice([4, 8])
    t_per = rng.choice([0.2, 0.4])
    v_wave = round(lam / t_per, 1)
    return inn_mp(
        code="SP-25", stage="senior", subject="physics", innovation_type="cross_discipline",
        context_carrier="地物跨学科·地震横波波形与质点振动互译",
        stem=f"【跨学科综合·地震监测】某地震监测台记录到沿 $x$ 轴正方向传播的一列简谐横波，测得波长 $\\lambda={lam}\\text{{ m}}$，某监测质点的振动周期 $T={t_per}\\text{{ s}}$。",
        parts=[
            ("求该列波的传播速度 $v$（m/s）。", f"{v_wave:g}", 4, "number"),
            ("判断沿波传播方向上相距 $\\lambda/2$ 的两质点振动步调关系，并说明质点是否随波迁移。", "振动步调始终完全相反；质点仅在平衡位置附近往复振动，不随波迁移", 6, "text"),
        ],
        solution=f"波速 $v=\\lambda/T={lam}/{t_per}={v_wave:g}\\text{{ m/s}}$；相距半波长的两质点相位差 $\\pi$，振动步调完全相反，机械波只传振动形式与能量不迁移质点。",
        hints=[
            "提示1（核心关系）：$v=\\lambda/T=\\lambda f$。",
            "提示2（同相反相）：整波长同相，半波长奇数倍反相。",
            "提示3（概念防错）：波速由介质决定，质点本身只上下振动。",
        ],
        fig={"type": "wave_shm", "params": {}, "strict_match": True},
    )


def _sp26_tech_optical_fiber(rng: random.Random) -> dict[str, Any]:
    n = rng.choice([1.5, 2.0])
    # For n=2.0 -> sin C = 0.5 -> C = 30 deg; for n=1.5 -> sin C = 2/3
    c_str = "30°（sin C = 0.5）" if n == 2.0 else "arcsin(2/3)（sin C = 2/3）"
    v_light = round(3.0 / n, 2)
    return inn_mp(
        code="SP-26", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="光通信·光纤全反射临界角与传输速度",
        stem=f"【科技情境·光纤通信】某高速通信光纤内芯材料的折射率为 $n={n:g}$（外包层近似按空气 $n_0=1$ 估算，真空光速 $c=3.0\\times 10^8\\text{{ m/s}}$）。",
        parts=[
            ("求光在该光纤内芯中的传播速度（用 $\\times 10^8\\text{ m/s}$ 表示）及全反射临界角正弦值 $\\sin C$。", f"{v_light:g}×10⁸ m/s，{c_str}", 5, "text"),
            ("为使光线在内芯与包层界面发生全反射，设计时内芯折射率应大于还是小于包层折射率？", "内芯折射率必须大于包层折射率（光从光密介质射向光疏介质）", 5, "text"),
        ],
        solution=f"$v=c/n={v_light:g}\\times 10^8\\text{{ m/s}}$，$\\sin C=1/n$；全反射必满足光密→光疏且入射角不小于临界角，故内芯折射率大于包层。",
        hints=[
            "提示1（介质光速）：$v=c/n$，折射率越大光速越慢。",
            "提示2（临界角公式）：$\\sin C=1/n$。",
            "提示3（双条件）：光密到光疏 + 入射角 $\\ge C$。",
        ],
        fig={"type": "refraction", "params": {"n": n}, "strict_match": True},
    )


def _sp27_tech_touchscreen_cap(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SP-27", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="消费电子·电容式压力传感器动态分析",
        stem="【科技情境·电容传感器】智能手机按键与电子秤常用平行板电容器式压力传感器：电容器与恒压直流电源保持相连（电压 $U$ 恒定），手指按压上极板使极板间距 $d$ 减小。",
        parts=[
            ("分析按压使 $d$ 减小时，电容器的电容 $C$、所带电荷量 $Q$ 和板间电场强度 $E$ 的变化趋势。", "C 增大，Q 增大，E 增大", 5, "text"),
            ("若先充满电后断开电源（保持 $Q$ 恒定），再减小间距 $d$，重新判断 $C$、板间电压 $U$ 与场强 $E$ 的变化。", "C 增大，U 减小，E 不变", 5, "text"),
        ],
        solution="由 $C=\\varepsilon S/(4\\pi kd)$ 知 $d$ 减小使 $C$ 增大。连电源 $U$ 不变，故 $Q=CU$ 增大、$E=U/d$ 增大；断电源 $Q$ 不变，故 $U=Q/C$ 减小，而 $E=4\\pi kQ/(\\varepsilon S)$ 与 $d$ 无关保持不变。",
        hints=[
            "提示1（先判不变量）：接电源 $U$ 恒定，断电源 $Q$ 恒定。",
            "提示2（决定式先看 C）：$d$ 减小立刻得 $C$ 增大。",
            "提示3（经典二级结论）：断电源只改 $d$ 时场强 $E$ 恒定不变。",
        ],
    )


def _sp31_tech_uhv_transmission(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([2, 5, 10])
    return inn_mp(
        code="SP-31", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="特高压工程·西电东送升压减损平方规律",
        stem=f"【科技情境·特高压输电】在输送电功率 $P$ 与输电导线总电阻 $R_线$ 保持不变的条件下，工程将输电电压提高为原来的 ${k}$ 倍。",
        parts=[
            ("求升压后输电线上的电流变为原来的几分之几，以及导线热损耗功率变为原来的几分之几。", f"1/{k}，1/{k * k}", 5, "text"),
            ("写出某高压输电工程输入功率 $1000\\text{ kW}$、输电电压 $50\\text{ kV}$、导线总电阻 $20\\ \\Omega$ 时的线路损耗功率（kW）。", "8", 5, "number"),
        ],
        solution=f"由 $I=P/U$ 知电流降为 $1/{k}$，损耗 $P_损=I^2 R_线\\propto 1/U^2$ 降为 $1/{k * k}$；代入得 $I=10^6/(5\\times 10^4)=20\\text{{ A}}$，$P_损=20^2\\times 20=8000\\text{{ W}}=8\\text{{ kW}}$。",
        hints=[
            "提示1（平方反比）：电压升为 $k$ 倍，热损耗降为 $1/k^2$。",
            "提示2（防错公式）：算线路热损不能用 $U^2/R_线$，要用 $I^2 R_线$。",
            "提示3（统一单位）：kW 化 W、kV 化 V 再除。",
        ],
        fig={"type": "transformer_ac", "params": {}, "strict_match": True},
    )


def _sp32_tech_heat_pump(rng: random.Random) -> dict[str, Any]:
    w = rng.choice([400, 600])
    q_loss = rng.choice([150, 200])
    du = w - q_loss
    return inn_mp(
        code="SP-32", stage="senior", subject="physics", innovation_type="tech_context",
        context_carrier="热力学工程·新能源热泵压缩机热力学第一定律",
        stem=f"【科技情境·热泵压缩】电动汽车热泵系统压缩机对气缸内一定质量的理想气体做功 $W={w}\\text{{ J}}$，同时气体向冷却套管放出热量 ${q_loss}\\text{{ J}}$。",
        parts=[
            ("应用热力学第一定律 $\\Delta U=W+Q$ 计算气体内能变化量 $\\Delta U$（J），并判断气体温度升高还是降低。", f"+{du} J，温度升高", 5, "text"),
            ("指出热泵能把低温室外空气热量“搬运”到温暖车厢是否违背热力学第二定律，并说明理由。", "不违背，因为消耗了压缩机电功引起了其他变化", 5, "text"),
        ],
        solution=f"外界做功 $W=+{w}\\text{{ J}}$，放热 $Q=-{q_loss}\\text{{ J}}$，故 $\\Delta U={w}-{q_loss}=+{du}\\text{{ J}}>0$，理想气体内能仅取决于温度故温度升高；热二律限制的是“不引起其他变化”的自发反向传热。",
        hints=[
            "提示1（严格定正负）：外界对气体做功 $W>0$，气体放热 $Q<0$。",
            "提示2（理想气体内能）：只与温度有关，$\\Delta U>0$ 即升温。",
            "提示3（热二律措辞）：关键限定语是“不引起其他变化”。",
        ],
    )


def _sp33_open_gas_sensor(rng: random.Random) -> dict[str, Any]:
    p1 = 100
    t1 = 300
    t2 = rng.choice([330, 360])
    p2 = int(round(p1 * t2 / t1))
    return inn_mp(
        code="SP-33", stage="senior", subject="physics", innovation_type="open_ended",
        context_carrier="汽车安全·胎压监测（TPMS）等容升温告警",
        stem=f"【开放性应用·胎压监测】某汽车轮胎容积近似不变，清晨气温 $27^\\circ\\text{{C}}$（$T_1={t1}\\text{{ K}}$）时胎压为 $p_1={p1}\\text{{ kPa}}$（表压按绝对气压示例计算），高速行驶后胎内温度升至 ${t2 - 273}^\\circ\\text{{C}}$（$T_2={t2}\\text{{ K}}$）。",
        parts=[
            ("求高速行驶后的胎内气压 $p_2$（kPa）。", str(p2), 5, "number"),
            ("为防止夏季暴晒高速爆胎，请提出一条基于理想气体状态方程的实用行车维护建议。", "适当降低夏季冷胎初始充气胎压（或减少气体物质的量 n / 避免胎温过高）", 5, "text"),
        ],
        solution=f"等容变化由查理定律 $p_1/T_1=p_2/T_2$ 得 $p_2={p1}\\times {t2}/{t1}={p2}\\text{{ kPa}}$；减少充气量或控制胎温可避免压强超限。",
        hints=[
            "提示1（务必换开尔文）：$T = t + 273\\text{ K}$，绝对不能直接用摄氏度相除！",
            "提示2（识别等容过程）：轮胎容积不变，应用 $p_1/T_1=p_2/T_2$。",
            "提示3（工程安全）：从 $pV=nRT$ 中的 $n$ 和 $T$ 两个变量给建议。",
        ],
    )


def _sp34_cross_c14_dating(rng: random.Random) -> dict[str, Any]:
    k = rng.choice([2, 3])
    rem_str = f"1/{2**k}"
    age = 5730 * k
    return inn_mp(
        code="SP-34", stage="senior", subject="physics", innovation_type="cross_discipline",
        context_carrier="物史考古跨学科·碳-14 半衰期测定文物年代",
        stem=f"【跨学科综合·考古定年】三星堆遗址考古中常用 $^{{14}}\\text{{C}}$ 衰变定年，其半衰期 $T_{{1/2}}=5730$ 年。测得某碳化古木样品中残留 $^{{14}}\\text{{C}}$ 含量仅为活体植物的 {rem_str}。",
        parts=[
            ("推算该古木距今的大致年代（年）。", str(age), 5, "number"),
            ("若该文物曾在高温火祭坑中长期掩埋，高温高压环境是否会改变 $^{14}\\text{C}$ 的半衰期？说明理由。", "不会改变，半衰期由原子核内部性质决定，与温度压强化学状态无关", 5, "text"),
        ],
        solution=f"由 $(1/2)^n={rem_str}$ 得经过 $n={k}$ 个半衰期，年代为 ${k}\\times 5730={age}$ 年；半衰期是核内统计规律，不受外界物理化学条件影响。",
        hints=[
            "提示1（半衰期公式）：剩余比例 $m/m_0=(1/2)^{t/T}$。",
            "提示2（找指数）：看残留分数是 $1/2$ 的几次方。",
            "提示3（核心性质）：半衰期独立于温度、压强与化合态。",
        ],
    )


# ==============================================================================
# Junior Physics Expansion (+15, intentionally skipping JP-14 for unmatched test!)
# ==============================================================================


def _jp01_tech_hud_lens(rng: random.Random) -> dict[str, Any]:
    f = rng.choice([10, 15])
    return inn_mp(
        code="JP-01", stage="junior", subject="physics", innovation_type="tech_context",
        context_carrier="智能穿戴·车载抬头显示与扫码镜头凸透镜成像",
        stem=f"【科技情境·智能摄像头】某自助快递柜扫码摄像头核心是一块焦距 $f={f}\\text{{ cm}}$ 的凸透镜，二维码需在传感器上成倒立、缩小的清晰实像。",
        parts=[
            ("写出扫码时二维码到镜头的物距 $u$ 应满足的范围（cm）。", f"u > {2 * f} cm", 4, "text"),
            ("当用户把手机靠近镜头但仍在二倍焦距以外时，镜头内部像距应调大还是调小？屏幕上的像变大还是变小？", "像距调大，像变大（物近像远像变大）", 6, "text"),
        ],
        solution=f"成倒立缩小实像需 $u>2f={2 * f}\\text{{ cm}}$；成实像时满足“物近像远像变大”，物距减小时需增大像距。",
        hints=[
            "提示1（照相机原理）：倒立缩小实像对应 $u>2f$，$f<v<2f$。",
            "提示2（动态口诀）：实像动态遵循“物近像远像变大”。",
            "提示3（生活联系）：自动对焦就是微调镜头到传感器的距离。",
        ],
        fig={"type": "convex_lens", "params": {"f": f}, "strict_match": True},
    )


def _jp02_cross_city_heat(rng: random.Random) -> dict[str, Any]:
    m = rng.choice([2, 5])
    dt = 20
    q_j = int(4200 * m * dt)
    return inn_mp(
        code="JP-02", stage="junior", subject="physics", innovation_type="cross_discipline",
        context_carrier="理地跨学科·海绵城市湿地调温与水的比热容",
        stem=f"【跨学科综合·城市热岛】城市湿地公园利用水的比热容较大（$c_水=4.2\\times 10^3\\text{{ J/(kg·}}^\\circ\\text{{C)}}$）缓解热岛效应。取质量 $m={m}\\text{{ kg}}$ 的水温度升高 $\\Delta t={dt}^\\circ\\text{{C}}$。",
        parts=[
            ("计算这部分水吸收的热量 $Q$（J）。", str(q_j), 5, "number"),
            ("解释相同光照条件下，城市湿地比水泥地面昼夜温差更小的物理原因。", "水的比热容远大于水泥，吸收或放出相同热量时温度变化 Δt=Q/(cm) 更小", 5, "text"),
        ],
        solution=f"$Q=cm\\Delta t=4200\\times {m}\\times {dt}={q_j}\\text{{ J}}$；由 $\\Delta t=Q/(cm)$ 知比热容大则吸放等量热时温变小。",
        hints=[
            "提示1（吸热公式）：$Q=cm\\Delta t$。",
            "提示2（控制变量表述）：答题必须点明“质量相等、吸放热相同时”。",
            "提示3（联系地理）：与沿海比内陆温差小同理。",
        ],
    )


def _jp03_new_def_avg_pace(rng: random.Random) -> dict[str, Any]:
    s = rng.choice([600, 1200])
    t1 = s // 6  # first half at 3 m/s -> s/2 / 3 = s/6
    t2 = s // 12  # second half at 6 m/s -> s/2 / 6 = s/12
    # v_avg = s / (s/6 + s/12) = s / (s/4) = 4 m/s! Clean exact integer!
    return inn_mp(
        code="JP-03", stage="junior", subject="physics", innovation_type="new_definition",
        context_carrier="运动穿戴新定义·配速与全程平均速度防坑计算",
        stem=f"【新定义·跑步配速】智能运动手表常用“配速”（跑每公里用时）衡量跑速。某跑者在 ${s}\\text{{ m}}$ 赛道上前一半路程速率 $3\\text{{ m/s}}$，后一半路程加速至 $6\\text{{ m/s}}$。",
        parts=[
            ("分别计算前后两半路程的用时（s）以及全程平均速度（m/s）。", f"{t1} s、{t2} s；全程平均速度 4 m/s", 6, "text"),
            ("解释为何全程平均速度不是 $(3+6)/2=4.5\\text{ m/s}$。", "前后两段用时不相等，慢速段占用时间更长，不能简单取速度算术平均", 4, "text"),
        ],
        solution=f"前半用时 $({s // 2})/3={t1}\\text{{ s}}$，后半用时 $({s // 2})/6={t2}\\text{{ s}}$，总时间 ${t1 + t2}\\text{{ s}}$，平均速度 $v={s}/{t1 + t2}=4\\text{{ m/s}}$。",
        hints=[
            "提示1（回归定义）：平均速度永远是“总路程 ÷ 总时间”。",
            "提示2（防踩坑）：等路程平均速度是调和平均 $\\frac{2v_1 v_2}{v_1+v_2}=4\\text{ m/s}$。",
            "提示3（直观理解）：速度慢那一半花的时间是快那一半的两倍。",
        ],
    )


def _jp04_open_density_id(rng: random.Random) -> dict[str, Any]:
    m = rng.choice([54, 81])
    v = m // 2.7
    return inn_mp(
        code="JP-04", stage="junior", subject="physics", innovation_type="open_ended",
        context_carrier="开放性实验鉴别·航空铝合金零件密度无损鉴定",
        stem=f"【开放性试题·材质鉴别】质检员测得一个实心金属无人机支架质量为 ${m}\\text{{ g}}$，浸没排水法测得体积为 ${int(round(v))}\\text{{ cm}}^3$。（参考密度：铝 $2.7\\text{{ g/cm}}^3$、铁 $7.9\\text{{ g/cm}}^3$）",
        parts=[
            ("计算该支架的密度并初步判断其主要材质。", "2.7 g/cm³，铝（或铝合金）", 5, "text"),
            ("若另有一同材质支架测得平均密度仅 $1.8\\text{ g/cm}^3$，提出一种合理解释与一种无损复核方法。", "内部为空心结构（或混入低密度材料）；可用超声/X光透视或按外形理论体积对比", 5, "text"),
        ],
        solution=f"$\\rho=m/V={m}/{int(round(v))}=2.7\\text{{ g/cm}}^3$ 与铝一致；平均密度偏小说明构件内部可能为空心。",
        hints=[
            "提示1（密度公式）：$\\rho=m/V$，注意克与立方厘米直接配对得 $\\text{g/cm}^3$。",
            "提示2（空心判别）：表观密度小于材料真实密度往往意味着内部空心。",
            "提示3（开放合理即可）：结合工程无损检测思路作答。",
        ],
    )


def _jp05_tech_deep_sub(rng: random.Random) -> dict[str, Any]:
    depth = rng.choice([2000, 5000, 10000])
    p_mpa = depth // 100
    return inn_mp(
        code="JP-05", stage="junior", subject="physics", innovation_type="tech_context",
        context_carrier="大国重器·“奋斗者”号深潜器耐压舱液体压强",
        stem=f"【科技情境·深海载人潜水器】我国载人潜水器下潜至水深 $h={depth}\\text{{ m}}$ 处开展科考（海水密度近似取 $\\rho=1.0\\times 10^3\\text{{ kg/m}}^3$，$g=10\\text{{ N/kg}}$）。",
        parts=[
            ("计算潜水器外壳在该深度承受的海水压强（用 MPa 表示，$1\\text{ MPa}=10^6\\text{ Pa}$）。", str(p_mpa), 5, "number"),
            ("若观察窗面积为 $0.02\\text{ m}^2$，求观察窗承受的海水压力大小（N）。", str(p_mpa * 20000), 5, "number"),
        ],
        solution=f"$p=\\rho gh=10^3\\times 10\\times {depth}={p_mpa}\\times 10^6\\text{{ Pa}}={p_mpa}\\text{{ MPa}}$；压力 $F=pS={p_mpa}\\times 10^6\\times 0.02={p_mpa * 20000}\\text{{ N}}$。",
        hints=[
            "提示1（液体压强公式）：$p=\\rho gh$，仅与液体密度和竖直深度有关。",
            "提示2（单位换算）：除以 $10^6$ 换算为兆帕 MPa。",
            "提示3（先压强后压力）：$F=pS$ 须用 Pa 乘 $\\text{m}^2$。",
        ],
    )


def _jp07_tech_exoskeleton_lever(rng: random.Random) -> dict[str, Any]:
    g_load = rng.choice([300, 600])
    n = 3
    f_pull = g_load // n
    # With efficiency 80%: F_real = G / (n * 0.8) = G / 2.4 -> pick g_load=240 or 480 for exact integer!
    g_load = rng.choice([240, 480])
    f_ideal = g_load // 3
    f_real = int(round(g_load / (3 * 0.8)))
    return inn_mp(
        code="JP-07", stage="junior", subject="physics", innovation_type="tech_context",
        context_carrier="智慧工地·建筑物料滑轮组省力与机械效率",
        stem=f"【科技情境·智能吊装】建筑工地用 3 段绳子承担动滑轮的滑轮组匀速吊起重力 $G={g_load}\\text{{ N}}$ 的建材。",
        parts=[
            ("忽略动滑轮重和摩擦时，求绳端理想拉力（N）。", str(f_ideal), 4, "number"),
            ("实际作业测得该滑轮组机械效率为 $80\\%$，求实际绳端拉力（N）并写出一条提高机械效率的办法。", f"{f_real} N；增加单次吊重或减轻动滑轮自重、加润滑油", 6, "text"),
        ],
        solution=f"理想拉力 $F_0=G/3={f_ideal}\\text{{ N}}$；由 $\\eta=G/(nF)$ 得实际拉力 $F={g_load}/(3\\times 0.8)={f_real}\\text{{ N}}$。",
        hints=[
            "提示1（认准承重段数）：$n=3$，拉力移动距离是物体升高高度的 3 倍。",
            "提示2（效率速算式）：$\\eta = W_有/W_总 = G/(nF)$。",
            "提示3（提效途径）：增大有用功占比（增物重）或减小额外功（减动滑轮重/减摩擦）。",
        ],
    )


def _jp08_tech_ev_power(rng: random.Random) -> dict[str, Any]:
    f_trac = rng.choice([1000, 1500])
    v = rng.choice([10, 20])
    p_w = f_trac * v
    return inn_mp(
        code="JP-08", stage="junior", subject="physics", innovation_type="tech_context",
        context_carrier="低碳出行·电动公交匀速巡航牵引功率与做功",
        stem=f"【科技情境·电动公交】某新能源公交车在平直道路以 $v={v}\\text{{ m/s}}$ 匀速行驶 $100\\text{{ s}}$，所受牵引力恒为 $F={f_trac}\\text{{ N}}$。",
        parts=[
            ("求牵引力的功率（W）及 $100\\text{ s}$ 内牵引力做的功（J）。", f"{p_w} W，{p_w * 100} J", 5, "text"),
            ("若车辆遇到上坡路段且电机输出功率保持不变，司机应加速还是减速以获得更大牵引力？说明依据。", "减速，由 P=Fv 知功率一定时降低车速可增大牵引力", 5, "text"),
        ],
        solution=f"功率 $P=Fv={p_w}\\text{{ W}}$，功 $W=Pt={p_w * 100}\\text{{ J}}$；由 $F=P/v$ 知减速换大牵引力。",
        hints=[
            "提示1（推导公式）：$P=W/t=Fs/t=Fv$。",
            "提示2（功与功率）：做功 $W=Pt$。",
            "提示3（生活迁移）：汽车爬坡挂低速挡正是为了减小 $v$、增大 $F$。",
        ],
    )


def _jp09_open_circuit_fault(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JP-09", stage="junior", subject="physics", innovation_type="open_ended",
        context_carrier="开放性故障排查·串联双灯故障与电压表示数推理",
        stem="【开放性试题·电路故障诊断】串联电路中接有电源（$6\\text{ V}$）、开关和两只小灯泡 $L_1,L_2$，电压表并联在 $L_1$ 两端。闭合开关后两灯均不亮，且电压表示数接近 $6\\text{ V}$。",
        parts=[
            ("判断电路最可能发生的故障位置与故障类型，并说明理由。", "L₁ 断路；两灯均不亮说明电路断路，电压表示数接近电源电压说明电压表经 L₂ 连通电源", 6, "text"),
            ("若闭合开关后仅 $L_2$ 亮、$L_1$ 不亮且电压表示数为 $0$，指出此时对应的故障。", "L₁ 短路", 4, "text"),
        ],
        solution="串联均不亮必为断路，电压表有示数说明与其并联的 $L_1$ 发生断路；仅一灯亮且其电压表归零说明被测灯 $L_1$ 短路。",
        hints=[
            "提示1（先判断还是短）：串联全灭是断路，一亮一灭是短路。",
            "提示2（电压表定位）：断路时电压表接在哪里有接近电源电压的示数，断路就在哪里。",
            "提示3（短路判据）：导线并联在灯两端分压为 0。",
        ],
        fig={"type": "circuit", "params": {}, "strict_match": True},
    )


def _jp10_tech_smart_dimmer(rng: random.Random) -> dict[str, Any]:
    u = 12
    r0 = rng.choice([10, 20])
    r_max = r0 * 2
    i_max = round(u / r0, 2)
    i_min = round(u / (r0 + r_max), 2)
    return inn_mp(
        code="JP-10", stage="junior", subject="physics", innovation_type="tech_context",
        context_carrier="智能家居·光敏电阻自动调光串联动态电路",
        stem=f"【科技情境·智能台灯】自动调光台灯简化电路由 $U={u}\\text{{ V}}$ 稳压电源、定值保护电阻 $R_0={r0}\\ \\Omega$ 与光敏电阻 $R$（阻值随光照变化范围为 $0\\sim {r_max}\\ \\Omega$）串联组成。",
        parts=[
            ("求电路中电流的最大值与最小值（A）。", f"{i_max:g} A，{i_min:g} A", 5, "text"),
            ("当环境变暗使光敏电阻 $R$ 阻值增大时，判断定值电阻 $R_0$ 两端电压及电路总功率的变化。", "R₀ 两端电压减小，电路总功率减小", 5, "text"),
        ],
        solution=f"$R=0$ 时 $I_{{\\max}}={u}/{r0}={i_max:g}\\text{{ A}}$；$R={r_max}$ 时 $I_{{\\min}}={u}/{r0 + r_max}={i_min:g}\\text{{ A}}$；$R$ 增大使总电阻增大、电流减小，故 $U_0=IR_0$ 与 $P_总=UI$ 均减小。",
        hints=[
            "提示1（串联极值）：阻值最小对应电流最大，阻值最大对应电流最小。",
            "提示2（动态链条）：$R\\uparrow \\Rightarrow R_总\\uparrow \\Rightarrow I\\downarrow \\Rightarrow U_0=IR_0\\downarrow$。",
            "提示3（总功率）：电源电压恒定时 $P_总=UI$ 与电流同增同减。",
        ],
        fig={"type": "circuit", "params": {}, "strict_match": True},
    )


def _jp12_tech_wireless_charge(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JP-12", stage="junior", subject="physics", innovation_type="tech_context",
        context_carrier="智能硬件·手机无线充电与磁悬浮电磁原理辨析",
        stem="【科技情境·电磁应用】新能源汽车无线充电板与动车牵引电机均运用了电与磁的核心规律：充电底座发射线圈通交变电流产生变化磁场，车载接收线圈由此产生感应电流为电池充电。",
        parts=[
            ("指出无线充电接收线圈产生电流所依据的物理原理及发现该现象的科学家。", "电磁感应现象，法拉第", 4, "text"),
            ("比较动车牵引电动机与风力发电机在能量转化与工作原理上的本质区别。", "电动机：电能→机械能（通电导体在磁场受力）；发电机：机械能→电能（电磁感应）", 6, "text"),
        ],
        solution="无线充电依靠变化磁场产生感应电流（法拉第电磁感应）；电动机有电源将电能化机械能，发电机无电源将机械能化电能。",
        hints=[
            "提示1（有电生力 vs 有磁生电）：无线充电接收端原本没接电源，靠磁场生电即电磁感应。",
            "提示2（能量转化）：动→电是发电机，电→动是电动机。",
            "提示3（科学家对应）：奥斯特发现电流磁效应，法拉第发现电磁感应。",
        ],
    )


def _jp17_cross_myopia_bio(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JP-17", stage="junior", subject="physics", innovation_type="cross_discipline",
        context_carrier="理生跨学科·青少年近视成像原理与凹透镜矫正",
        stem="【跨学科综合·护眼光学】青少年长时间近距离看电子屏幕易导致眼球晶状体变厚、折光能力过强，远处物体的像无法准确落在视网膜上。",
        parts=[
            ("说明近视眼看远处物体时像落在视网膜的什么位置，以及矫正近视应佩戴凸透镜还是凹透镜。", "落在视网膜前方；应佩戴凹透镜（发散光线使像后移至视网膜）", 5, "text"),
            ("指出远视眼（老花眼）的成像位置及矫正镜片类型。", "落在视网膜后方；应佩戴凸透镜（会聚光线使像前移）", 5, "text"),
        ],
        solution="近视眼折光过强像成在视网膜前，配凹透镜发散推后成像；远视眼折光过弱像成在视网膜后，配凸透镜会聚前移成像。",
        hints=[
            "提示1（口诀速记）：“近前凹，远后凸”。",
            "提示2（物理机制）：凹透镜对光线有发散作用，凸透镜有会聚作用。",
            "提示3（生物联系）：睫状体持续收缩使晶状体曲度过大导致近视。",
        ],
        fig={"type": "convex_lens", "params": {}, "strict_match": True},
    )


def _jp24_lab_pulley_eff(rng: random.Random) -> dict[str, Any]:
    g_w = rng.choice([4, 6])
    h = 0.2
    f = round(g_w / 1.6, 2)  # n=2, eta=80% -> F = G / (2*0.8) = G / 1.6
    return inn_mp(
        code="JP-24", stage="junior", subject="physics", innovation_type="lab_innovation",
        context_carrier="力学探究实验·测滑轮组机械效率误差与拉动规范",
        stem=f"【实验创新·测机械效率】实验小组用 2 段绳承重的滑轮组匀速竖直提升重 $G={g_w}\\text{{ N}}$ 的钩码升高 $h={h}\\text{{ m}}$，弹簧测力计示数为 $F={f:g}\\text{{ N}}$。",
        parts=[
            ("计算该次实验的有用功、总功和机械效率（%）。", f"有用功 {round(g_w * h, 2):g} J，总功 {round(f * 2 * h, 2):g} J，机械效率 80%", 6, "text"),
            ("说明拉动弹簧测力计时为何必须“竖直向上匀速拉动”并在运动中读数。", "只有匀速拉动才能保证拉力与阻力平衡；静止读数忽略了摩擦力会使测得效率偏高", 4, "text"),
        ],
        solution=f"$W_有=Gh={round(g_w * h, 2):g}\\text{{ J}}$，$s=2h=0.4\\text{{ m}}$，$W_总=Fs={round(f * 0.4, 2):g}\\text{{ J}}$，$\\eta=80\\%$；静止读数漏算绳轮摩擦，测得拉力偏小而效率偏高。",
        hints=[
            "提示1（找准移动距离）：2 段绳承重，$s=2h$。",
            "提示2（效率计算）：$\\eta=W_有/W_总\\times 100\\%$。",
            "提示3（实验规范）：静止时无滑动摩擦，拉力偏小导致效率虚高。",
        ],
    )


def _jp26_tech_hybrid_engine(rng: random.Random) -> dict[str, Any]:
    q_fuel = rng.choice([4.0e7, 5.0e7])
    w_out = int(0.4 * q_fuel)
    return inn_mp(
        code="JP-26", stage="junior", subject="physics", innovation_type="tech_context",
        context_carrier="汽车动力·混动专用高热效率四冲程发动机",
        stem=f"【科技情境·高效混动】某国产混动专用四冲程汽油机完全燃烧某量燃油释放热量 $Q_放={q_fuel / 1e7:g}\\times 10^7\\text{{ J}}$，对外输出有用机械功 $W={w_out / 1e7:g}\\times 10^7\\text{{ J}}$。",
        parts=[
            ("计算该发动机的热机效率（%），并指出四冲程中将内能转化为机械能的是哪一冲程。", "40%，做功冲程", 5, "text"),
            ("若该汽油机飞轮转速为 $2400\\text{ r/min}$，求每秒对外做功次数。", "20", 5, "number"),
        ],
        solution=f"$\\eta=W/Q_放=40\\%$；做功冲程内能转机械能；$2400\\text{{ r/min}}=40\\text{{ r/s}}$，四冲程飞轮每转 2 圈做功 1 次，故每秒做功 20 次。",
        hints=[
            "提示1（热机效率）：$\\eta=W_有/Q_放$，永远小于 100%。",
            "提示2（四冲程口诀）：2 圈 4 冲程 1 次做功。",
            "提示3（换算每秒）：先除以 60 把每分钟转数化为每秒转数。",
        ],
    )


def _jp29_lab_bulb_iu(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JP-29", stage="junior", subject="physics", innovation_type="lab_innovation",
        context_carrier="电学实验创新·小灯泡 I-U 曲线弯曲溯源与功率",
        stem="【实验创新·测小灯泡功率】某同学用伏安法测额定电压 $2.5\\text{ V}$ 小灯泡电功率，测得额定电压下电流为 $0.30\\text{ A}$，并发现绘制出的小灯泡 $I-U$ 图象是一条弯曲的曲线而非直线。",
        parts=[
            ("求小灯泡的额定功率（W），并判断能否用多次测量求平均值作为额定功率。", "0.75 W；不能（不同电压下实际功率不同，求平均无物理意义）", 5, "text"),
            ("解释小灯泡 $I-U$ 图象弯曲的原因。", "灯丝电阻随温度升高而增大，电压越高灯丝温度越高、电阻越大", 5, "text"),
        ],
        solution="$P_额=U_额 I_额=2.5\\times 0.30=0.75\\text{ W}$；实际功率随电压变化不可求平均；灯丝温度升高使电阻变大，故 $I-U$ 非线性。",
        hints=[
            "提示1（电功率公式）：$P=UI$。",
            "提示2（对比测阻与测功率）：测电阻多次平均减误差，测小灯泡功率多次是为了比较不同电压下的发光与实际功率。",
            "提示3（温度特性）：金属灯丝电阻随温度升高而增大。",
        ],
        fig={"type": "circuit", "params": {}, "strict_match": True},
    )


def _jp06_new_def_hydrometer(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JP-06", stage="junior", subject="physics", innovation_type="new_definition",
        context_carrier="跨学科制作新定义·自制密度计“上小下大”非均匀刻度",
        stem="【新定义制作·密度计刻度】某同学用吸管和配重做成一根自制密度计，使其分别竖直漂浮在清水（$\\rho_水=1.0\\text{ g/cm}^3$）和浓盐水（$\\rho_盐=1.2\\text{ g/cm}^3$）中。",
        parts=[
            ("比较密度计在两种液体中所受浮力大小关系，并判断浸入深度更浅的是哪种液体。", "浮力相等（均等于自身重力）；浓盐水中浸入更浅", 5, "text"),
            ("由此解释密度计刻度为何呈“上小下大”分布。", "由 ρ_液 g S h = G 得 h = G/(ρ_液 g S)，液体密度越大浸入深度 h 越小，故大刻度位于下方", 5, "text"),
        ],
        solution="漂浮时 $F_浮=G$ 恒定不变；由 $h\\propto 1/\\rho_液$ 知液体密度越大露水面越多、液面位置越靠下，因此刻度上小下大且下密上疏。",
        hints=[
            "提示1（漂浮守恒）：密度计测不同液体时自身重力不变，浮力也不变。",
            "提示2（反比推导）：$V_排=G/(\\rho_液 g)$，密度越大排开体积越小。",
            "提示3（读刻度位置）：液面停在越靠下的位置，说明该液体密度越大。",
        ],
        fig={"type": "buoyancy", "params": {}, "strict_match": True},
    )


PHYSICS_EXTRA_GENERATORS: list[tuple[str, str, str, str, Any]] = [
    # Senior Physics (+25)
    ("senior", "physics", "SP-01", "new_definition", _sp01_new_def_jerk),
    ("senior", "physics", "SP-02", "tech_context", _sp02_tech_cable_bridge),
    ("senior", "physics", "SP-03", "tech_context", _sp03_tech_smart_conveyor),
    ("senior", "physics", "SP-04", "tech_context", _sp04_tech_drone_drop),
    ("senior", "physics", "SP-05", "tech_context", _sp05_tech_banked_track),
    ("senior", "physics", "SP-06", "new_definition", _sp06_new_def_lagrange_sync),
    ("senior", "physics", "SP-07", "lab_innovation", _sp07_lab_energy_verify),
    ("senior", "physics", "SP-09", "tech_context", _sp09_tech_inkjet_deflect),
    ("senior", "physics", "SP-10", "open_ended", _sp10_open_circuit_design),
    ("senior", "physics", "SP-11", "tech_context", _sp11_tech_mass_spec),
    ("senior", "physics", "SP-12", "tech_context", _sp12_tech_velocity_filter),
    ("senior", "physics", "SP-13", "lab_innovation", _sp13_lab_lenz_damping),
    ("senior", "physics", "SP-14", "tech_context", _sp14_tech_smart_grid),
    ("senior", "physics", "SP-15", "open_ended", _sp15_open_photoelectric),
    ("senior", "physics", "SP-18", "lab_innovation", _sp18_lab_elevator_scale),
    ("senior", "physics", "SP-20", "cross_discipline", _sp20_tech_centrifuge),
    ("senior", "physics", "SP-21", "tech_context", _sp21_tech_beidou_geo),
    ("senior", "physics", "SP-22", "tech_context", _sp22_tech_ev_const_power),
    ("senior", "physics", "SP-23", "tech_context", _sp23_tech_space_recoil),
    ("senior", "physics", "SP-25", "cross_discipline", _sp25_cross_seismic_wave),
    ("senior", "physics", "SP-26", "tech_context", _sp26_tech_optical_fiber),
    ("senior", "physics", "SP-27", "tech_context", _sp27_tech_touchscreen_cap),
    ("senior", "physics", "SP-31", "tech_context", _sp31_tech_uhv_transmission),
    ("senior", "physics", "SP-32", "tech_context", _sp32_tech_heat_pump),
    ("senior", "physics", "SP-33", "open_ended", _sp33_open_gas_sensor),
    ("senior", "physics", "SP-34", "cross_discipline", _sp34_cross_c14_dating),
    # Junior Physics (+14; total +40 with 26 senior + 14 junior, keeping JP-14 unmatched)
    ("junior", "physics", "JP-01", "tech_context", _jp01_tech_hud_lens),
    ("junior", "physics", "JP-02", "cross_discipline", _jp02_cross_city_heat),
    ("junior", "physics", "JP-03", "new_definition", _jp03_new_def_avg_pace),
    ("junior", "physics", "JP-04", "open_ended", _jp04_open_density_id),
    ("junior", "physics", "JP-05", "tech_context", _jp05_tech_deep_sub),
    ("junior", "physics", "JP-06", "new_definition", _jp06_new_def_hydrometer),
    ("junior", "physics", "JP-07", "tech_context", _jp07_tech_exoskeleton_lever),
    ("junior", "physics", "JP-08", "tech_context", _jp08_tech_ev_power),
    ("junior", "physics", "JP-09", "open_ended", _jp09_open_circuit_fault),
    ("junior", "physics", "JP-10", "tech_context", _jp10_tech_smart_dimmer),
    ("junior", "physics", "JP-12", "tech_context", _jp12_tech_wireless_charge),
    ("junior", "physics", "JP-17", "cross_discipline", _jp17_cross_myopia_bio),
    ("junior", "physics", "JP-24", "lab_innovation", _jp24_lab_pulley_eff),
    ("junior", "physics", "JP-26", "tech_context", _jp26_tech_hybrid_engine),
    ("junior", "physics", "JP-29", "lab_innovation", _jp29_lab_bulb_iu),
]
