from __future__ import annotations

import random
from typing import Any

from ..common import mb, mk, mp, sq
from .base import _innov

# ==============================================================================
# 2. 物理创新题 (11 套: 前沿科技情境 / 实验方案创新 / 开放性误差 / 跨学科)
# ==============================================================================


def _inn_sp_ev_regen_brake(rng: random.Random) -> dict[str, Any]:
    """2025 热点科技情境：新能源汽车再生制动能量回收"""
    m = rng.choice([1500, 2000])
    v0 = rng.choice([20, 30])
    eta_pct = rng.choice([60, 75])
    ek_kj = m * v0 * v0 // 2000
    rec_kj = ek_kj * eta_pct // 100
    item = mp(
        f"【科技情境·新能源车再生制动】某国产新能源汽车总质量 $m={m}\\text{{ kg}}$，在平直测试道上以 $v_0={v0}\\text{{ m/s}}$ 匀速行驶。开启“单踏板再生制动”模式后，驱动电机转为发电机向动力电池充电直至停下，制动能量回收效率为 $\\eta={eta_pct}\\%$（忽略空气阻力）。",
        [
            sq("求汽车开始制动时的初动能 $E_{k0}$（单位 kJ）。", str(ek_kj), 4, "number", unit="kJ", rubric=[("写出动能公式 Ek=1/2 mv₀²", 2), (f"换算 kJ 得 {ek_kj} kJ", 2)]),
            sq("求本次再生制动过程中充入动力电池的电能 $E_{\\text{电}}$（单位 kJ）。", str(rec_kj), 4, "number", unit="kJ", rubric=[("应用能量回收效率 E电=η·Ek0", 2), (f"求得 {rec_kj} kJ", 2)]),
            sq("若汽车改为以恒定加速度大小 $a=2.5\\text{ m/s}^2$ 匀减速停下，求制动滑行距离 $x$（单位 m），并简述再生制动如何通过电磁感应产生制动力矩。", str(v0 * v0 // 5), 6, "number", unit="m", rubric=[("由 v₀²=2ax 求得滑行距离", 3), ("说明切割磁感线产生感应电流受安培阻力矩（楞次定律）", 3)]),
        ],
        f"Ek0=1/2×{m}×{v0}²={ek_kj} kJ；回收电能={rec_kj} kJ；滑行距离 x={v0}²/(2×2.5)={v0 * v0 // 5} m；本质为电磁阻尼。",
        tags=["科学思维", "物理建模"],
    )
    return _innov(
        item,
        code="SP-07",
        stage="senior",
        subject="physics",
        innovation_type="tech_context",
        context_carrier="新能源汽车·再生制动能量回收",
        scaffolding_hints=[
            "提示1（信息降噪）：“再生制动”本质是机械能转化为电能，忽略空气阻力时损失的机械能就是初动能。",
            "提示2（注意单位）：算出的动能单位是 J，题干问的是 kJ，别忘记除以 1000。",
            "提示3（电磁原理）：发电机线圈在磁场中转动产生感应电流，由楞次定律安培力总是阻碍相对运动，从而产生制动力。",
        ],
    )


def _inn_sp_change6_orbit(rng: random.Random) -> dict[str, Any]:
    """2024-2026 航天前沿：嫦娥六号环月轨道变轨与能量比较"""
    R = rng.choice([1800, 2000])
    v1 = rng.choice([1600, 1800])
    item = mp(
        f"【科技情境·探月工程变轨】我国探月探测器在距月球表面一定高度的圆轨道Ⅰ（轨道半径 $r_1={R}\\text{{ km}}$）以速率 $v_1={v1}\\text{{ m/s}}$ 匀速运行。探测器在近月点 $P$ 点点火减速，进入椭圆过渡轨道Ⅱ（近月点到月心距离 $r_2={R // 2}\\text{{ km}}$，远月点为 $P$）。",
        [
            sq("探测器在圆轨道Ⅰ上运行时的向心加速度大小表达式为 $a_1=$？用 $v_1, r_1$ 表示。", "v_1^2/r_1", 3, "formula", rubric=[("写出 a=v²/r", 3)]),
            sq("由开普勒第三定律，求椭圆轨道Ⅱ的半长轴 $a_{\\text{Ⅱ}}$（单位 km）以及轨道Ⅱ与轨道Ⅰ周期之比 $T_{\\text{Ⅱ}}/T_{\\text{Ⅰ}}$（保留根式或小数均可）。", str(int(0.75 * R)), 5, "number", unit="km", rubric=[(f"半长轴 a=(r1+r2)/2={int(0.75 * R)} km", 3), ("套用 T²∝a³ 求周期比", 2)]),
            sq("比较探测器在轨道Ⅰ经过 $P$ 点与在轨道Ⅱ经过 $P$ 点时的加速度大小及机械能大小，并说明理由。", "加速度相等（同一点万有引力相等），轨道Ⅱ机械能小于轨道Ⅰ（P点减速制动）", 6, "manual", rubric=[("由牛二 a=GM/r² 说明 P 点加速度相等", 3), ("由 P 点向前喷气减速说明轨道Ⅱ机械能更小", 3)]),
        ],
        f"半长轴 a=({R}+{R // 2})/2={int(0.75 * R)} km；同一位置万有引力相同故加速度相等；变轨减速导致机械能减小。",
        tags=["物理建模", "科学推理"],
    )
    return _innov(
        item,
        code="SP-06",
        stage="senior",
        subject="physics",
        innovation_type="tech_context",
        context_carrier="探月工程·嫦娥六号环月变轨",
        scaffolding_hints=[
            "提示1（区分高度与半径）：题干给的 r1、r2 已经是到月心的距离，椭圆半长轴就是 (r1 + r2) / 2。",
            "提示2（高频陷阱）：同一点 P 无论在哪个轨道，到月心距离相同，所受万有引力就相同，加速度一定相等。",
            "提示3（变轨能量）：从高圆轨切入低椭圆轨需要在 P 点向运动方向喷气减速，外力做负功，机械能减小。",
        ],
    )


def _inn_sp_em_catapult(rng: random.Random) -> dict[str, Any]:
    """科技情境·航母电磁弹射器模型"""
    L = rng.choice([80, 100])
    v = rng.choice([60, 80])
    a = v * v // (2 * L)
    m = 20000
    F_kn = m * a // 1000
    item = mp(
        f"【科技情境·电磁弹射】某航母电磁弹射器轨道有效长度 $L={L}\\text{{ m}}$，将质量 $m=2.0\\times10^4\\text{{ kg}}$ 的舰载机从静止匀加速弹射至离舰速度 $v={v}\\text{{ m/s}}$（忽略阻力，视为恒力加速）。",
        [
            sq("求舰载机在弹射轨道上的加速度大小 $a$（单位 m/s²）。", str(a), 4, "number", unit="m/s^2", rubric=[("由 v²=2aL 求解", 2), (f"得 a={a} m/s²", 2)]),
            sq("求电磁弹射系统对舰载机的恒定推力大小 $F$（单位 kN）。", str(F_kn), 4, "number", unit="kN", rubric=[("由 F=ma 计算并换算 kN", 4)]),
            sq("若直线电机驱动磁场可视为磁感应强度 $B=2.0\\text{ T}$、有效导体长度 $d=4.0\\text{ m}$ 的安培力模型，估算瞬时所需等效驱动电流 $I$（单位 kA），并说明为何实际系统需采用超级电容/飞轮储能供电。", str(F_kn // 8), 6, "number", unit="kA", rubric=[("由 F=BId 求得等效电流", 3), ("说明短时峰值功率极大需脉冲储能缓冲", 3)]),
        ],
        f"a={v}²/(2×{L})={a} m/s²；F=ma={F_kn} kN；I=F/(Bd)={F_kn // 8} kA。",
        tags=["物理建模", "科学态度与责任"],
    )
    return _innov(
        item,
        code="SP-13",
        stage="senior",
        subject="physics",
        innovation_type="tech_context",
        context_carrier="福建舰·电磁弹射动力学与安培力建模",
        scaffolding_hints=[
            "提示1（运动学建模）：从静止到速度 v 走过距离 L，直接用无时间公式 v² = 2aL。",
            "提示2（力电桥接）：电磁弹射的推力在简化模型中就是安培力 F = BId，注意 kN 与 kA 的量纲匹配。",
            "提示3（工程思维）：估算瞬时功率 P=Fv 达到百兆瓦级，普通电网无法瞬时直供，因此需要飞轮/电容脉冲储能。",
        ],
    )


def _inn_sp_lab_no_voltmeter(rng: random.Random) -> dict[str, Any]:
    """实验创新设计：缺电压表时用定值电阻+电流表改装测电源电动势与内阻"""
    r0 = rng.choice([2, 4])
    E = rng.choice([3, 6])
    item = mb(
        "【实验创新·缺仪表改装】实验桌上没有电压表，某小组利用两只电流表 $\\text{A}_1$（已知内阻 $r_1=100\\ \\Omega$）、$\\text{A}_2$、定值电阻箱 $R_0$（调至 $R_0=900\\ \\Omega$）与滑动变阻器 $R$ 测量电池电动势 $E$ 和内阻 $r$。",
        [
            sq("将电流表 $\\text{A}_1$ 与电阻箱 $R_0$ ____（填“串联”或“并联”）即可改装成量程更大的电压表。", "串联", 3, "text"),
            sq("改装后该支路总电阻 $R_V=$？(Ω)", "1000", 3, "number"),
            sq("以 $\\text{A}_1$ 示数 $I_1$ 为纵轴、干路电流 $I_2$ 为横轴描点得直线，纵截距为 $b$，则电动势表达式 $E=$？（用 $b, R_V$ 表示，如 $1000b$）", "1000*b", 4, "formula"),
        ],
        "电流表串联大电阻改装为电压表，总内阻 R_V=100+900=1000 Ω；由 E=I_1·R_V + I_2·r 得纵截距 b=E/R_V，故 E=1000b。",
        tags=["实验创新设计", "科学探究"],
        fig={"type": "circuit", "params": {}, "strict_match": True},
    )
    return _innov(
        item,
        code="SP-28",
        stage="senior",
        subject="physics",
        innovation_type="lab_innovation",
        context_carrier="电学实验创新·无电压表改装法测 E 与 r",
        scaffolding_hints=[
            "提示1（改装原理）：电流表量程小、内阻已知，要当电压表用就需要串联分压电阻。",
            "提示2（写出线性方程）：闭合电路欧姆定律 E = U + Ir，其中路端电压 U = I₁(r₁ + R₀)。",
            "提示3（对应截距）：把 I₁ 单独放左边，令横轴电流 I₂=0 时的纵截距 b 就是 E / R_V。",
        ],
    )


def _inn_sp_lab_error_trace(rng: random.Random) -> dict[str, Any]:
    """实验创新·误差反向溯源（测重力加速度偏大/偏小归因）"""
    item = mb(
        "【实验创新·误差反向溯源】某同学用单摆测当地重力加速度 $g$，测得结果比标准值偏大。请根据公式 $g=\\dfrac{4\\pi^2 L}{T^2}$ 诊断可能的实验操作失误。",
        [
            sq("若摆长误将摆线长直接当作 $L$（忘加小球半径），测得的 $g$ 会偏____（填“大”或“小”）。", "小", 2, "text"),
            sq("若数全振动次数时将 $n$ 次误记为 $n+1$ 次，算出的周期 $T$ 偏____，导致 $g$ 偏大（填“大”或“小”）。", "小", 3, "text"),
            sq("为消除摆球半径测量误差，可改变摆线长 $l$ 测多组 $T$，作 $T^2\\text{-}l$ 图线，若图线斜率为 $k$，则 $g=$？（用 $k$ 与 $\\pi$ 表示）", "4*pi^2/k", 4, "formula"),
        ],
        "g=4π²L/T²：L 偏小使 g 偏小；误多计一次使 T=t/(n+1) 偏小从而 g 偏大；T²=(4π²/g)l + const，斜率 k=4π²/g 故 g=4π²/k。",
        tags=["实验创新设计", "科学探究"],
        fig={"type": "pendulum", "params": {"l": 1.0}, "strict_match": True},
    )
    return _innov(
        item,
        code="SP-24",
        stage="senior",
        subject="physics",
        innovation_type="lab_innovation",
        context_carrier="单摆测 g·误差反向诊断与斜率消差法",
        scaffolding_hints=[
            "提示1（看公式分子分母）：g = 4π²L / T²，分子 L 偏小会让 g 偏小，分母 T 偏小会让 g 偏大。",
            "提示2（周期计算）：T = 总时间 t / 次数 N，分母 N 记大了，T 就会变小。",
            "提示3（图像斜率）：把 T² 写成关于摆线长 l 的一次函数 T² = (4π²/g)(l + r)，常数项 r 不影响斜率！",
        ],
    )


def _inn_sp_quantum_dot(rng: random.Random) -> dict[str, Any]:
    """前沿科技·2023诺奖量子点发光与光子能量"""
    e2 = rng.choice([2.4, 2.8])
    e1 = rng.choice([0.4, 0.8])
    de = round(e2 - e1, 1)
    item = mk(
        f"【前沿科技·量子点显示】半导体量子点（2023 诺贝尔化学奖）的发光波长可由纳米尺寸精确调控。某绿色量子点两能级能量差对应激发态 $E_2={e2}\\text{{ eV}}$、基态 $E_1={e1}\\text{{ eV}}$，求从 $E_2$ 跃迁回 $E_1$ 辐射单个光子的能量（单位 eV）。",
        de,
        f"由玻尔频率条件 $h\\nu = E_2 - E_1 = {e2} - {e1} = {de}\\text{{ eV}}$。",
        [round(e2 + e1, 1), e2, round(de / 2, 2)],
        unit="eV",
        tags=["前沿科技", "物理观念"],
    )
    return _innov(
        item,
        code="SP-15",
        stage="senior",
        subject="physics",
        innovation_type="tech_context",
        context_carrier="诺奖前沿·量子点显示能级跃迁",
        scaffolding_hints=[
            "提示1（剥离科技外壳）：量子点发光的物理本质仍是分立能级之间的光子跃迁。",
            "提示2（能级公式）：从高能级 E₂ 跃迁到低能级 E₁ 辐射的光子能量 ΔE = E₂ - E₁。",
            "提示3（检查单位）：题干和问题单位均为 eV，直接相减即可无需换算焦耳。",
        ],
    )


def _inn_sp_wind_turbine(rng: random.Random) -> dict[str, Any]:
    """碳中和情境·风力发电机流体动量与功率建模"""
    rho = 1.2
    A = rng.choice([50, 100])
    v = rng.choice([10, 20])
    p_kw = int(0.5 * rho * A * (v ** 3) // 1000)
    item = mk(
        f"【科技情境·双碳风电】某海上风力发电机叶片扫风面积 $A={A}\\text{{ m}}^2$，垂直吹来的风速 $v={v}\\text{{ m/s}}$，空气密度 $\\rho=1.2\\text{{ kg/m}}^3$。求每秒流经叶片扫风面的空气具有的风能功率 $P$（单位 kW，提示：$\\Delta m=\\rho A v \\Delta t$）。",
        p_kw,
        f"单位时间流过空气质量 $m/t=\\rho Av$，风能功率 $P=\\dfrac{{1}}{{2}}\\rho A v^3 = 0.5\\times1.2\\times {A}\\times {v}^3 = {p_kw}\\text{{ kW}}$。",
        [p_kw * 2, p_kw // 2, int(rho * A * v * v // 1000)],
        unit="kW",
        tags=["物理建模", "科学态度与责任"],
    )
    return _innov(
        item,
        code="SP-08",
        stage="senior",
        subject="physics",
        innovation_type="tech_context",
        context_carrier="碳中和海上风电·流体微元建模",
        scaffolding_hints=[
            "提示1（建圆柱微元）：时间 Δt 内流过面积 A 的空气柱长度是 v·Δt，体积 V = A·v·Δt。",
            "提示2（算动能除时间）：ΔEk = 1/2 (ρAvΔt) v²，除以 Δt 得到功率与风速的三次方成正比！",
            "提示3（换算单位）：结果是 W，除以 1000 化为 kW。",
        ],
    )


def _inn_sp_open_impulse_sport(rng: random.Random) -> dict[str, Any]:
    """生活开放情境·体育缓冲垫动量定理"""
    m = rng.choice([60, 70])
    v = rng.choice([4, 6])
    dt = 0.5
    f_avg = int(m * v / dt + m * 10)
    item = mp(
        f"【生活情境·跳高海绵垫缓冲】质量 $m={m}\\text{{ kg}}$ 的运动员从高处落到海绵垫上，刚接触海绵垫时速度大小 $v={v}\\text{{ m/s}}$（竖直向下），经 $t={dt}\\text{{ s}}$ 速度减为零（$g=10\\text{{ m/s}}^2$）。",
        [
            sq("求缓冲过程中海绵垫对运动员的平均支持力大小 $F$（单位 N）。", str(f_avg), 5, "number", unit="N", rubric=[("列动量定理 (F-mg)t=mv", 3), (f"算出 F={f_avg} N", 2)]),
            sq("【开放性设问】结合动量定理，另举 1 个日常生活或交通工程中“延长作用时间以减小冲击力”的实例，并写出物理依据。", "如汽车安全气囊/防撞吸能区/包装气泡膜：动量变化量 Δp 一定时，增大 Δt 减小平均冲击力 F=Δp/Δt", 4, "manual", rubric=[("举出合理工程/生活实例", 2), ("用 F=Δp/Δt 准确解释", 2)]),
        ],
        f"取向上为正：(F-mg)t=0-(-mv)，得 F=mg+mv/t={m * 10}+{int(m * v / dt)}={f_avg} N。",
        tags=["物理观念", "科学态度与责任"],
    )
    return _innov(
        item,
        code="SP-08",
        stage="senior",
        subject="physics",
        innovation_type="open_ended",
        context_carrier="体育缓冲与交通安全·开放性动量定理",
        scaffolding_hints=[
            "提示1（别漏重力）：缓冲过程中运动员同时受重力和支持力，合力冲量是 (F - mg)t。",
            "提示2（定正方向）：规定向上为正方向，初速度为 -v，末速度为 0，动量变化量 Δp = +mv。",
            "提示3（开放作答）：安全气囊、跳远沙坑、快递泡沫箱均属于“Δp 一定，延长 Δt 减小 F”。",
        ],
    )


def _inn_jp_smart_floor_heat(rng: random.Random) -> dict[str, Any]:
    """中考科技情境：智能恒温电热垫双挡位电路"""
    r1 = rng.choice([44, 55])
    p_high = 220 * 220 // r1
    item = mk(
        f"【中考生活科技·双挡温控】某便携电热毯接在 $220\\text{{ V}}$ 家庭电路中，内部有两根电阻丝，高温挡时仅接入 $R_1={r1}\\ \\Omega$，低温挡时 $R_1$ 与 $R_2$ 串联。求该电热毯高温挡的额定电功率（单位 W）。",
        p_high,
        f"高温挡电路总电阻最小，仅 $R_1$ 工作，$P_{{\\text{{高}}}}=\\dfrac{{U^2}}{{R_1}}=\\dfrac{{220^2}}{{{r1}}}={p_high}\\text{{ W}}$。",
        [p_high // 2, p_high * 2, 220 * r1],
        unit="W",
        tags=["物理建模", "生活应用"],
    )
    return _innov(
        item,
        code="JP-11",
        stage="junior",
        subject="physics",
        innovation_type="tech_context",
        context_carrier="中考高频情境·多挡位温控家电",
        scaffolding_hints=[
            "提示1（挡位判断）：家庭电路电压 U=220V 恒定，由 P=U²/R 可知电阻越小功率越大（高温挡）。",
            "提示2（锁定阻值）：高温挡仅 R₁ 接入，直接把 U=220V 和 R₁ 代入 P=U²/R₁。",
            "提示3（验算数量级）：220² = 48400，除以 44 得 1100 W，除以 55 得 880 W。",
        ],
    )


def _inn_jp_lab_density_no_balance(rng: random.Random) -> dict[str, Any]:
    """中考实验创新：无天平仅用量筒和水测小瓷碗密度"""
    v1 = 50
    v2 = rng.choice([75, 80])
    v3 = rng.choice([60, 62])
    rho = round((v2 - v1) / (v3 - v1), 2)
    item = mb(
        f"【中考实验创新·漂浮法测密度】没有天平，某同学仅用量筒和水测一块小橡皮泥的密度：① 量筒装水体积 $V_1={v1}\\text{{ mL}}$；② 将橡皮泥捏成碗状漂浮在水面，液面升至 $V_2={v2}\\text{{ mL}}$；③ 将橡皮泥揉成实心团沉底，液面为 $V_3={v3}\\text{{ mL}}$。",
        [
            sq("橡皮泥的质量 $m=$？（提示：漂浮时 $G=F_{\\text{浮}}$，单位 g）", str(v2 - v1), 3, "number"),
            sq("实心橡皮泥的体积 $V=$？（单位 cm³）", str(v3 - v1), 2, "number"),
            sq("橡皮泥的密度 $\\rho=$？（单位 g/cm³，保留两位小数）", f"{rho:g}", 3, "number"),
        ],
        f"漂浮排水 V排=V2-V1={v2 - v1} cm³ 故 m={v2 - v1} g；沉底体积 V=V3-V1={v3 - v1} cm³；ρ=m/V={rho:g} g/cm³。",
        tags=["实验创新设计", "科学探究"],
        fig={"type": "buoyancy", "params": {}, "strict_match": True},
    )
    return _innov(
        item,
        code="JP-06",
        stage="junior",
        subject="physics",
        innovation_type="lab_innovation",
        context_carrier="中考实验创新·无天平一漂一沉法测密度",
        scaffolding_hints=[
            "提示1（漂浮称质量）：物体漂浮时 F浮 = G，即 ρ水·g·(V2-V1) = mg，所以质量数值上就等于排开水的体积！",
            "提示2（沉底测体积）：揉成实心沉底后，液面上升的 V3 - V1 就是橡皮泥自身的实心体积。",
            "提示3（求密度）：用第(1)空的质量除以第(2)空的体积即可。",
        ],
    )


def _inn_sp_cross_electrochem_eff(rng: random.Random) -> dict[str, Any]:
    """跨学科（理化融合）：氢燃料电池电动势与化学能效率"""
    u_work = rng.choice([0.8, 0.9])
    e_theo = 1.2
    eff = int(round(u_work / e_theo * 100))
    item = mk(
        f"【跨学科·理化融合】某质子交换膜氢氧燃料电池的理论电动势为 $E=1.2\\text{{ V}}$，在外接负载工作时因极化效应测得输出路端电压 $U={u_work}\\text{{ V}}$。估算该燃料电池此刻的电压效率 $\\eta=\\dfrac{{U}}{{E}}\\times 100\\%$（保留整数，单位 %）。",
        eff,
        f"电压效率 $\\eta = \\dfrac{{{u_work}}}{{1.2}}\\times 100\\% \\approx {eff}\\%$（剩余能量转化为焦耳热与过电势损耗）。",
        [eff - 10, min(99, eff + 10), 100 - eff],
        unit="%",
        tags=["跨学科综合", "能量观念"],
    )
    return _innov(
        item,
        code="SP-10",
        stage="senior",
        subject="physics",
        innovation_type="cross_discipline",
        context_carrier="氢能燃料电池·闭合电路与电化学效率融合",
        scaffolding_hints=[
            "提示1（物理等效）：燃料电池理论电动势 E 对应物理电源电动势，输出电压 U 对应路端电压。",
            "提示2（代入比值）：直接用路端电压 U 除以理论电动势 E 再乘 100%。",
            "提示3（能量去向）：U<E 的差值正是电池内阻和电化学极化消耗掉的能量。",
        ],
    )
