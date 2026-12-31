"""Depth expansion templates closing remaining multi-choice (6), experiment (9), and Gaokao math/physics essay (17) gaps.

Every template computes all answers, distractors, solutions, and rubric steps deterministically
from randomized parameters with strict algebraic consistency and Typst-clean LaTeX.
"""

from __future__ import annotations

import math
import random
from fractions import Fraction

from .common import mb, mc, mp, sq


def _fmt_frac(val: Fraction) -> str:
    """Format an exact Fraction as a clean integer or finite decimal string without floor truncation."""
    if val.denominator == 1:
        return str(val.numerator)
    s = f"{float(val):.6f}".rstrip("0").rstrip(".")
    return s


# ============================================================================
# 1. Remaining 6 Multi-Choice 3rd-Approach Templates (74/74 3-deep coverage!)
# ============================================================================
def _sm13_mc_3(rng: random.Random):
    a = rng.choice([1, 2, 3])
    side = 2 * a
    height = 2 * a
    return mc(
        f"正四棱锥 $P\\text{{-}}ABCD$ 的底面正方形边长为 ${side}$，高 $PO={height}$（$O$ 为底面中心），以 $O$ 为原点建立空间直角坐标系，下列说法正确的有（　　）",
        [
            "侧棱 $PA$ 与底面 $ABCD$ 所成角的正弦值为 $\\dfrac{\\sqrt{6}}{3}$",
            "侧面 $PAB$ 与底面 $ABCD$ 所成二面角的正切值为 $1$",
            "侧面 $PAB$ 与底面 $ABCD$ 所成二面角的余弦值为 $\\dfrac{\\sqrt{5}}{5}$",
            "向量 $\\overrightarrow{PA}$ 与 $\\overrightarrow{PC}$ 夹角的余弦值为 $\\dfrac{1}{3}$",
        ],
        "ACD",
        f"取 $O(0,0,0),A({a},-{a},0),B({a},{a},0),C(-{a},{a},0),P(0,0,{height})$。$OA=\\sqrt{{2}}\\cdot{a},PA=\\sqrt{{6}}\\cdot{a}$，故 $PA$ 与底面所成角正弦值 $\\sin\\theta=\\dfrac{{PO}}{{PA}}=\\dfrac{{2}}{{\\sqrt{{6}}}}=\\dfrac{{\\sqrt{{6}}}}{{3}}$，A 对；侧面斜高 $PM=\\sqrt{{5}}\\cdot{a}$，二面角正切值为 $\\dfrac{{PO}}{{OM}}=2$、余弦值为 $\\dfrac{{1}}{{\\sqrt{{5}}}}=\\dfrac{{\\sqrt{{5}}}}{{5}}$，B 错、C 对；$\\overrightarrow{{PA}}=({a},-{a},-{height}),\\overrightarrow{{PC}}=(-{a},{a},-{height})$，点积为 $2\\cdot{a}^2$，模积为 $6\\cdot{a}^2$，夹角余弦值为 $\\dfrac{{1}}{{3}}$，D 对。",
        tags=["直观想象", "数学运算"],
    )


def _sm28_mc_3(rng: random.Random):
    a = rng.choice([1, 2, 3])
    ab = 2 * a
    return mc(
        f"在长方体 $ABCD\\text{{-}}A_1B_1C_1D_1$ 中，$AB=AD={ab}$，$AA_1={a}$，以 $D$ 为坐标原点建立空间直角坐标系，下列说法正确的有（　　）",
        [
            f"异面直线 $AA_1$ 与 $BD$ 之间的距离为 ${a}\\sqrt{{2}}$" if a > 1 else "异面直线 $AA_1$ 与 $BD$ 之间的距离为 $\\sqrt{2}$",
            f"点 $B$ 到平面 $AB_1D_1$ 的距离为 $\\dfrac{{{a}\\sqrt{{6}}}}{{3}}$" if a > 1 else "点 $B$ 到平面 $AB_1D_1$ 的距离为 $\\dfrac{\\sqrt{6}}{3}$",
            f"截面 $\\triangle AB_1D_1$ 的面积为 ${2 * a * a}\\sqrt{{6}}$",
            "直线 $BD$ 与平面 $AB_1D_1$ 平行",
        ],
        "ABD",
        f"坐标 $A({ab},0,0),B({ab},{ab},0),D_1(0,0,{a}),B_1({ab},{ab},{a})$。$AA_1$ 垂直底面，到对角线 $BD$ 的距离即 $A$ 到 $BD$ 的距离 $\\dfrac{{{ab}}}{{\\sqrt{{2}}}}={a}\\sqrt{{2}}$，A 对；平面 $AB_1D_1$ 的法向量为 $\\vec{{n}}=(1,-1,2)$，$\\overrightarrow{{AB}}=(0,{ab},0)$，故点 $B$ 到平面距离 $d=\\dfrac{{|\\overrightarrow{{AB}}\\cdot\\vec{{n}}|}}{{|\\vec{{n}}|}}=\\dfrac{{{ab}}}{{\\sqrt{{6}}}}=\\dfrac{{{a}\\sqrt{{6}}}}{{3}}$，B 对；$S_{{\\triangle AB_1D_1}}=\\dfrac12|\\overrightarrow{{AB_1}}\\times\\overrightarrow{{AD_1}}|={a * a}\\sqrt{{6}}$，C 错；因 $BD\\parallel B_1D_1$ 且 $BD\\not\\subset$ 平面 $AB_1D_1$，故 $BD\\parallel$ 平面 $AB_1D_1$，D 对。",
        tags=["直观想象", "空间距离"],
    )


def _sp08_mc_3(rng: random.Random):
    m1, m2, v1, v2 = rng.choice([(1, 3, 6, 2), (1, 2, 4, 2), (2, 3, 6, 4)])
    p = m1 * v1
    ek1 = m1 * v1 * v1 // 2
    ek2 = m2 * v2 * v2 // 2
    ep = ek1 + ek2
    return mc(
        f"光滑水平面上静止放置质量为 $m_1={m1}\\text{{ kg}}$ 和 $m_2={m2}\\text{{ kg}}$ 的两滑块，中间夹有一根压缩的轻质弹簧（未与滑块拴接）并用细线锁定。已知弹簧储存的弹性势能为 $E_p={ep}\\text{{ J}}$，剪断细线后弹簧将两滑块弹开，下列说法正确的有（　　）",
        [
            f"弹开过程中两滑块组成的系统动量守恒，分离后各自的动量大小均为 ${p}\\text{{ kg·m/s}}$",
            f"分离后两滑块的动能相等，均为 ${ep // 2}\\text{{ J}}$",
            f"分离后质量较小的滑块速度大小为 ${v1}\\text{{ m/s}}$，动能为 ${ek1}\\text{{ J}}$",
            f"分离后质量较大的滑块速度大小为 ${v2}\\text{{ m/s}}$，两滑块动能之比 $E_{{k1}}:E_{{k2}}=m_2:m_1$",
        ],
        "ACD",
        f"水平面光滑，系统合外力为零，动量守恒 $m_1v_1=m_2v_2$，动能 $E_k=\\dfrac{{p^2}}{{2m}}$ 与质量成反比，故 $E_{{k1}}:E_{{k2}}=m_2:m_1={m2}:{m1}$。结合 $E_{{k1}}+E_{{k2}}={ep}\\text{{ J}}$ 解得 $E_{{k1}}={ek1}\\text{{ J}},E_{{k2}}={ek2}\\text{{ J}}$，$v_1={v1}\\text{{ m/s}},v_2={v2}\\text{{ m/s}}$，动量大小 $p={p}\\text{{ kg·m/s}}$。故 A、C、D 正确，B 错误。",
        tags=["科学思维", "动量与能量"],
    )


def _sp10_mc_3(rng: random.Random):
    E, r = rng.choice([(6, 1), (12, 2), (18, 3)])
    p_out_frac = Fraction(E * E, 4 * r)
    p_r_frac = Fraction(E * E, 8 * r)
    p_out_max = _fmt_frac(p_out_frac)
    p_r_max = _fmt_frac(p_r_frac)
    return mc(
        f"在闭合直流电路中，电源电动势 $E={E}\\text{{ V}}$、内阻 $r={r}\\ \\Omega$，定值电阻 $R_0={r}\\ \\Omega$ 与滑动变阻器 $R$ 串联接入电路，一平行板电容器并联在滑动变阻器 $R$ 两端。当滑动变阻器阻值 $R$ 从 $0$ 逐渐增大时，下列说法正确的有（　　）",
        [
            f"当 $R=0$ 时，电源的输出功率达到最大值 ${p_out_max}\\text{{ W}}$",
            f"当 $R={2 * r}\\ \\Omega$ 时，滑动变阻器 $R$ 消耗的电功率达到最大值 ${p_r_max}\\text{{ W}}$",
            "随着 $R$ 增大，滑动变阻器两端电压增大，平行板电容器处于充电状态",
            "随着 $R$ 增大，电源的供电效率 $\\eta$ 逐渐减小",
        ],
        "ABC",
        f"外电阻 $R_外=R_0+R\\ge r$，故当 $R=0$（即 $R_外=r$）时电源输出功率最大 $P_m=\\dfrac{{E^2}}{{4r}}={p_out_max}\\text{{ W}}$，A 对；将 $R_0$ 视为等效内阻 $r'=R_0+r={2 * r}\\ \\Omega$，当 $R=r'={2 * r}\\ \\Omega$ 时 $R$ 功率最大 $P_{{Rm}}=\\dfrac{{E^2}}{{4r'}}={p_r_max}\\text{{ W}}$，B 对；$R$ 增大则总电流减小，$U_R=E-I(r+R_0)$ 增大，电容器充电，C 对；电源效率 $\\eta=\\dfrac{{R_外}}{{R_外+r}}$ 随 $R$ 增大而增大，D 错。",
        tags=["科学思维", "电路动态分析"],
    )


def _sp27_mc_3(rng: random.Random):
    c0 = rng.choice([0, 2, 4])
    phi_c = c0
    phi_b = c0 + 12
    phi_d = c0 + 12
    phi_a = c0 + 24
    return mc(
        f"匀强电场所在平面内有一矩形 $ABCD$，边长 $AB=4\\text{{ cm}}$、$BC=3\\text{{ cm}}$。已知三点电势分别为 $\\varphi_A={phi_a}\\text{{ V}}$、$\\varphi_B={phi_b}\\text{{ V}}$、$\\varphi_C={phi_c}\\text{{ V}}$，下列说法正确的有（　　）",
        [
            f"顶点 $D$ 的电势为 $\\varphi_D={phi_d}\\text{{ V}}$，对角线 $BD$ 为一条等势线",
            "该匀强电场的电场强度大小为 $E=500\\text{ V/m}$",
            "该匀强电场的电场强度大小为 $E=700\\text{ V/m}$",
            "电场强度的方向垂直于对角线 $BD$ 并指向电势降低的一侧（由 $A$ 指向 $BD$ 侧）",
        ],
        "ABD",
        f"匀强电场中平行等长线段电势差相等：$\\varphi_A-\\varphi_B=\\varphi_D-\\varphi_C\\Rightarrow\\varphi_D={phi_a}-{phi_b}+{phi_c}={phi_d}\\text{{ V}}=\\varphi_B$，故 $BD$ 为等势线，A 对；沿 $AB$ 分量 $E_x=\\dfrac{{12}}{{0.04}}=300\\text{{ V/m}}$，沿 $BC$ 分量 $E_y=\\dfrac{{12}}{{0.03}}=400\\text{{ V/m}}$，合场强 $E=\\sqrt{{300^2+400^2}}=500\\text{{ V/m}}$，B 对、C 错；电场线垂直等势面 $BD$ 且由高电势指向低电势，D 对。",
        tags=["科学思维", "静电场矢量分析"],
    )


def _sp28_mc_3(rng: random.Random):
    E, r = rng.choice([(3.0, 1.0), (6.0, 2.0), (4.5, 1.5)])
    u_min = round(E / 2, 1)
    i_max = round((E - u_min) / r, 1)
    i_short = round(E / r, 1)
    return mc(
        f"在“测定电池电动势和内阻”及伏安法测电阻实验中，某电池的路端电压 $U$ 随干路电流 $I$ 变化图像纵轴起点为 ${u_min}\\text{{ V}}$，图线过 $(0,{E}\\text{{ V}})$ 和 $({i_max}\\text{{ A}},{u_min}\\text{{ V}})$ 两点。下列说法正确的有（　　）",
        [
            f"该电池的内阻为 $r=\\dfrac{{{E}}}{{{i_max}}}={round(E / i_max, 1)}\\ \\Omega$",
            f"该电池的电动势 $E={E}\\text{{ V}}$、内阻 $r={r}\\ \\Omega$，短路电流为 ${i_short}\\text{{ A}}$",
            "用电流表内接法测大电阻时，因电流表分压导致电阻测量值偏大",
            "用电流表外接法测小电阻时，因电压表分流导致电阻测量值偏小",
        ],
        "BCD",
        f"纵轴起点为 ${u_min}\\text{{ V}}$（非零），内阻应由斜率绝对值计算：$r=\\dfrac{{\\Delta U}}{{\\Delta I}}=\\dfrac{{{E}-{u_min}}}{{{i_max}}}={r}\\ \\Omega$，短路电流 $I_短=E/r={i_short}\\text{{ A}}$，故 A 错、B 对；内接法测得 $R_测=R_x+R_A>R_x$ 偏大，外接法测得 $R_测=\\dfrac{{R_x R_V}}{{R_x+R_V}}<R_x$ 偏小，C、D 对。",
        tags=["科学探究", "电学误差分析"],
    )


# ============================================================================
# 2. Remaining 9 Experiment 3rd-Approach Templates (40/40 3-deep coverage!)
# ============================================================================
def _jb08_lab_3(rng: random.Random):
    vol = rng.choice([2, 3, 4])
    temp_low = rng.choice([0, 4])
    temp_high = rng.choice([70, 80, 100])
    return mb(
        f"某同学为探究温度对唾液淀粉酶消化淀粉的影响，取甲、乙、丙三支洁净试管，各加入 ${vol}\\text{{ mL}}$ 淀粉糊和等量唾液后，分别置于 ${temp_low}^\\circ\\text{{C}}$、$37^\\circ\\text{{C}}$、${temp_high}^\\circ\\text{{C}}$ 水浴中保温 10 分钟，冷却后各滴加 2 滴碘液观察现象。",
        [
            sq("本实验探究的单一自变量是____。", "温度", 2, "text"),
            sq(f"滴加碘液后，三支试管中预期不变蓝的是____试管（填“甲”“乙”或“丙”）。", "乙", 2, "text"),
            sq("三支试管均加入等量淀粉糊和等量唾液的目的是控制____相同。", "无关变量", 2, "text"),
            sq(f"若将甲试管从 ${temp_low}^\\circ\\text{{C}}$ 移至 $37^\\circ\\text{{C}}$ 保温一段时间，淀粉能继续被分解；而将丙试管降温至 $37^\\circ\\text{{C}}$ 后淀粉不能被分解，说明高温使酶失去了____。", "活性", 2, "text"),
        ],
        f"三组唯一不同的是水浴温度，故自变量为温度；37℃ 为唾液淀粉酶最适温度，乙试管淀粉被完全分解为麦芽糖，滴加碘液不变蓝；保持底物和酶量一致是为了控制无关变量；高温破坏酶的空间结构使其永久失活。",
        tags=["科学探究", "对照实验"],
    )


def _jc10_lab_3(rng: random.Random):
    v_tube = rng.choice([20, 30, 40])
    v_syr1 = rng.choice([30, 40])
    v_total = v_tube + v_syr1
    v_o2 = v_total // 5
    v_syr2 = v_syr1 - v_o2
    return mb(
        f"某兴趣小组用密闭硬质玻璃管（容积 ${v_tube}\\text{{ mL}}$，内装足量铜粉）连接带刻度的注射器，通过加热铜粉并反复推拉注射器活塞来测定空气中氧气的体积分数。实验前注射器内空气体积为 ${v_syr1}\\text{{ mL}}$，充分反应并冷却至室温后，注射器刻度停在 ${v_syr2}\\text{{ mL}}$ 处。",
        [
            sq("硬质玻璃管中铜粉加热后由红色变为黑色，该反应的化学方程式（需注明加热条件）为____。", "2Cu+O2=加热=2CuO", 2, "reaction", require_condition=True),
            sq(f"根据实验数据计算，消耗氧气的体积为____ $\\text{{mL}}$。", str(v_o2), 2, "number", unit="mL"),
            sq("实验测得空气中氧气的体积分数为____%（填整数）。", "20", 2, "number", unit="%"),
            sq("若实验过程中未等装置冷却至室温便读取注射器刻度，测得的氧气体积分数会____（填“偏大”“偏小”或“不变”）。", "偏小", 2, "text"),
        ],
        f"铜与氧气加热生成氧化铜：$2\\text{{Cu}}+\\text{{O}}_2\\xrightarrow{{\\Delta}}2\\text{{CuO}}$；装置内原有空气总体积 $V_总={v_tube}+{v_syr1}={v_total}\\text{{ mL}}$，消耗氧气体积 ${v_syr1}-{v_syr2}={v_o2}\\text{{ mL}}$，体积分数 ${v_o2}/{v_total}=20\\%$；未冷却时气体膨胀导致剩余体积读数偏大，算出消耗氧气体积偏小。",
        tags=["科学探究", "定量误差分析"],
    )


def _jc24_lab_3(rng: random.Random):
    m_crude, m_pure = rng.choice([(5.0, 4.0), (5.0, 4.2), (10.0, 8.5), (10.0, 8.0)])
    yld = round(m_pure / m_crude * 100)
    return mb(
        f"在“粗盐中难溶性杂质的去除”定量实验中，某同学称取 ${m_crude}\\text{{ g}}$ 粗盐依次完成溶解、过滤、蒸发结晶操作，最终称得精盐质量为 ${m_pure}\\text{{ g}}$。",
        [
            sq("该同学本次实验测得粗盐中精盐的产率为____%（填整数）。", str(yld), 2, "number", unit="%"),
            sq("过滤操作中，玻璃棒的作用是____。", "引流", 2, "text"),
            sq("蒸发结晶过程中，当蒸发皿中出现____时即应停止加热，利用余热将剩余水分蒸干。", "较多固体", 2, "text"),
            sq("若蒸发过程中未用玻璃棒搅拌导致液滴飞溅，会使最终测得的精盐产率____（填“偏高”“偏低”或“不变”）。", "偏低", 2, "text"),
        ],
        f"精盐产率 $\\dfrac{{{m_pure}}}{{{m_crude}}}\\times100\\%={yld}\\%$；过滤时玻璃棒用于引流；蒸发至出现较多固体时停止加热以防爆沸飞溅；液滴飞溅损失氯化钠晶体，导致精盐质量偏小、产率偏低。",
        tags=["科学探究", "实验操作规范"],
    )


def _jp24_lab_3(rng: random.Random):
    G, h, F, s = rng.choice([(10, 0.4, 5, 1.0), (12, 0.5, 8, 1.0), (15, 0.4, 8, 1.0)])
    w_use = round(G * h, 1)
    w_tot = round(F * s, 1)
    eta = round(w_use / w_tot * 100)
    f_val = round((w_tot - w_use) / s, 1)
    return mb(
        f"在“测量斜面机械效率”实验中，用弹簧测力计沿斜面匀速向上拉动重为 $G={G}\\text{{ N}}$ 的木块，沿长 $s={s}\\text{{ m}}$、高 $h={h}\\text{{ m}}$ 的斜面从底端拉至顶端，弹簧测力计示数稳定为 $F={F}\\text{{ N}}$。",
        [
            sq("实验过程中应沿斜面____拉动木块（填运动状态）。", "匀速", 2, "text"),
            sq("本次实验所做的有用功 $W_有=$ ____ $\\text{J}$。", str(w_use), 2, "number", unit="J"),
            sq("该斜面的机械效率 $\\eta=$ ____%（填整数）。", str(eta), 2, "number", unit="%"),
            sq("木块在斜面上运动时受到的滑动摩擦力大小 $f=$ ____ $\\text{N}$。", str(f_val), 2, "number", unit="N"),
        ],
        f"匀速拉动确保测力计示数稳定；有用功 $W_有=Gh={G}\\times{h}={w_use}\\text{{ J}}$，总功 $W_总=Fs={F}\\times{s}={w_tot}\\text{{ J}}$，机械效率 $\\eta=\\dfrac{{{w_use}}}{{{w_tot}}}\\times100\\%={eta}\\%$；额外功 $W_额=W_总-W_有={round(w_tot - w_use, 1)}\\text{{ J}}$，摩擦力 $f=W_额/s={f_val}\\text{{ N}}$。",
        tags=["科学探究", "功与机械效率"],
    )


def _jp29_lab_3(rng: random.Random):
    U, I = rng.choice([(2.4, 0.3), (3.0, 0.25), (2.5, 0.5), (3.6, 0.4)])
    R = round(U / I, 1)
    P = round(U * I, 2)
    return mb(
        f"小明在“伏安法测量小灯泡电功率与电阻”实验中，连接好额定电压为 ${U}\\text{{ V}}$ 的小灯泡测量电路。闭合开关后调节滑动变阻器，当电压表示数为 ${U}\\text{{ V}}$ 时，电流表示数为 ${I}\\text{{ A}}$。",
        [
            sq("闭合开关前，为保护电路，滑动变阻器滑片应移至阻值____处。", "最大", 2, "text"),
            sq(f"小灯泡正常发光时的电阻为____ $\\Omega$。", str(R), 2, "number", unit="Ω"),
            sq(f"小灯泡的额定电功率为____ $\\text{{W}}$。", str(P), 2, "number", unit="W"),
            sq("若闭合开关后发现小灯泡不亮、电流表无示数、电压表示数接近电源电压，则电路故障最可能是小灯泡____（填“断路”或“短路”）。", "断路", 2, "text"),
        ],
        f"闭合开关前滑动变阻器置于最大阻值处；正常发光电阻 $R=U/I={U}/{I}={R}\\ \\Omega$，额定功率 $P=UI={U}\\times{I}={P}\\text{{ W}}$；灯不亮且电流表无示数为断路，电压表接近电源电压说明与电压表并联的小灯泡发生断路。",
        tags=["科学探究", "电学故障诊断"],
    )


def _sb13_lab_3(rng: random.Random):
    seed_name = rng.choice(["花生", "大豆", "小麦"])
    return mb(
        f"科研小组对{seed_name}种子在风干休眠与吸水萌发两个阶段的细胞含水量及有机物成分进行对比检测，使用斐林试剂、双缩脲试剂和苏丹Ⅲ染液开展显色实验。",
        [
            sq("与休眠种子相比，吸水萌发的种子细胞内自由水与结合水的比值会____（填“升高”或“降低”），细胞代谢速率加快。", "升高", 2, "text"),
            sq("检测组织样液中的还原糖时，加入现配的斐林试剂后还需进行____加热，才会出现砖红色沉淀。", "水浴", 2, "text"),
            sq("检测种子匀浆中的蛋白质时，应向样液中先加双缩脲试剂 A 液摇匀，再滴加少量 B 液，混合液呈____色。", "紫", 2, "text"),
            sq("用苏丹Ⅲ染液对种子子叶切片中的脂肪颗粒染色后，需用体积分数为 50% 的____溶液洗去浮色再镜检。", "酒精", 2, "text"),
        ],
        "萌发时自由水比例上升、代谢增强；斐林试剂需 50~65℃ 水浴加热生成砖红色沉淀；双缩脲试剂与肽键反应呈紫色（无需加热）；苏丹Ⅲ染色后用 50% 酒精洗去浮色，脂肪颗粒呈橘黄色。",
        tags=["科学探究", "物质鉴定实验"],
    )


def _sc01_lab_3(rng: random.Random):
    c_target, v_ml = rng.choice([(0.5, 500), (1.0, 250), (0.2, 500), (1.0, 500)])
    n_mol = round(c_target * v_ml / 1000, 3)
    # 18.4 mol/L -> pick clean concentration 10 mol/L stock or 5 mol/L stock so exact integer mL!
    c_stock = 5.0
    v_stock = round(n_mol / c_stock * 1000, 1)
    return mb(
        f"实验室需用 ${c_stock}\\text{{ mol/L}}$ 的浓溶液配制 ${v_ml}\\text{{ mL}}$ 浓度为 ${c_target}\\text{{ mol/L}}$ 的稀硫酸溶液。",
        [
            sq(f"配制该溶液所需溶质 $\\text{{H}}_2\\text{{SO}}_4$ 的物质的量为____ $\\text{{mol}}$。", str(n_mol), 2, "number", unit="mol"),
            sq(f"应量取 ${c_stock}\\text{{ mol/L}}$ 浓硫酸的体积为____ $\\text{{mL}}$。", str(v_stock), 2, "number", unit="mL"),
            sq(f"本实验必须选用的定容玻璃仪器是 ${v_ml}\\text{{ mL}}$ 的____。", "容量瓶", 2, "text"),
            sq("若定容时俯视容量瓶刻度线，所配稀硫酸的实际物质的量浓度会____（填“偏高”“偏低”或“无影响”）。", "偏高", 2, "text"),
        ],
        f"$n=cV={c_target}\\times{v_ml / 1000}={n_mol}\\text{{ mol}}$；$V_浓=n/c_浓={v_stock}\\text{{ mL}}$；定容需用 {v_ml} mL 容量瓶；俯视刻度线导致加入蒸馏水偏少、溶液体积偏小，浓度 $c=n/V$ 偏高。",
        tags=["科学探究", "溶液配制误差"],
    )


def _sp01_lab_3(rng: random.Random):
    # Fix exact printed readings first, then compute v1, v2, a directly from those exact readings
    # so every displayed datum yields finite exact decimals with zero rounding drift.
    d_cm_str, L_m_str, t1_str, t2_str = rng.choice([
        ("1.0", "0.75", "0.020", "0.005"),
        ("1.0", "0.42", "0.025", "0.010"),
        ("1.0", "0.75", "0.010", "0.005"),
        ("2.0", "0.75", "0.040", "0.010"),
        ("2.0", "0.42", "0.050", "0.020"),
        ("2.0", "0.75", "0.020", "0.010"),
    ])
    d_m = Fraction(d_cm_str) / 100
    L_m = Fraction(L_m_str)
    t1 = Fraction(t1_str)
    t2 = Fraction(t2_str)
    v1_f = d_m / t1
    v2_f = d_m / t2
    a_f = (v2_f * v2_f - v1_f * v1_f) / (2 * L_m)
    v1_s = _fmt_frac(v1_f)
    v2_s = _fmt_frac(v2_f)
    a_s = _fmt_frac(a_f)
    d_m_s = _fmt_frac(d_m)
    return mb(
        f"某同学利用气垫导轨和两个光电门测量滑块做匀加速直线运动的加速度。滑块上遮光条宽度 $d={d_cm_str}\\text{{ cm}}$，滑块先后通过相距 $L={L_m_str}\\text{{ m}}$ 的光电门 1 和光电门 2，遮光时间分别为 $t_1={t1_str}\\text{{ s}}$、$t_2={t2_str}\\text{{ s}}$。",
        [
            sq("滑块通过光电门 1 时的瞬时速度近似值 $v_1=$ ____ $\\text{m/s}$（结果保留 1 位小数）。", v1_s, 2, "number", unit="m/s"),
            sq("滑块通过光电门 2 时的瞬时速度近似值 $v_2=$ ____ $\\text{m/s}$（结果保留 1 位小数）。", v2_s, 2, "number", unit="m/s"),
            sq("由速度-位移公式算得滑块运动的加速度大小 $a=$ ____ $\\text{m/s}^2$（结果保留 1 位小数）。", a_s, 2, "number", unit="m/s^2"),
            sq("为减小用平均速度代替瞬时速度带来的系统误差，应选用宽度更____的遮光条（填“窄”或“宽”）。", "窄", 2, "text"),
        ],
        f"极短时间内平均速度近似瞬时速度：$v_1=d/t_1={d_m_s}/{t1_str}={v1_s}\\text{{ m/s}}$，$v_2=d/t_2={d_m_s}/{t2_str}={v2_s}\\text{{ m/s}}$；由 $v_2^2-v_1^2=2aL$ 得 $a=\\dfrac{{{v2_s}^2-{v1_s}^2}}{{2\\times{L_m_str}}}={a_s}\\text{{ m/s}}^2$；遮光条越窄，遮光时间越短，瞬时速度近似越准确。",
        tags=["科学探究", "光电门测加速度"],
    )


def _sp10_lab_3(rng: random.Random):
    E, r, R1, R2 = rng.choice([(3.0, 1.0, 2.0, 5.0), (6.0, 2.0, 4.0, 10.0), (4.5, 1.5, 3.0, 7.5)])
    U1 = round(E * R1 / (R1 + r), 2)
    U2 = round(E * R2 / (R2 + r), 2)
    return mb(
        f"某实验小组在缺少电流表的情况下，利用理想电压表与电阻箱（“伏阻法”）测量一节电池组的电动势 $E$ 和内阻 $r$。调节电阻箱阻值分别为 $R_1={R1}\\ \\Omega$ 和 $R_2={R2}\\ \\Omega$ 时，对应电压表示数分别为 $U_1={U1}\\text{{ V}}$ 和 $U_2={U2}\\text{{ V}}$。",
        [
            sq("根据闭合电路欧姆定律，将 $U$ 与 $R$ 的关系线性化写成 $\\dfrac{1}{U}=\\dfrac{r}{E}\\cdot\\dfrac{1}{R}+\\dfrac{1}{E}$，则 $\\dfrac{1}{U}\\text{-}\\dfrac{1}{R}$ 图像的纵截距表示____（用 $E$ 表示）。", "1/E", 2, "formula"),
            sq("代入两组实验数据解得电池组的电动势 $E=$ ____ $\\text{V}$。", str(E), 2, "number", unit="V"),
            sq("电池组的内阻 $r=$ ____ $\\Omega$。", str(r), 2, "number", unit="Ω"),
            sq("若考虑实际电压表内阻并非无穷大（电压表分流），则本实验测得的电动势测量值与真实值相比____（填“偏大”“偏小”或“相等”）。", "偏小", 2, "text"),
        ],
        f"由 $E=U+\\dfrac{{U}}{{R}}r$ 两边同除以 $EU$ 得 $\\dfrac{{1}}{{U}}=\\dfrac{{r}}{{E}}\\cdot\\dfrac{{1}}{{R}}+\\dfrac{{1}}{{E}}$，纵截距为 $1/E$；联立 $E={U1}(1+r/{R1})={U2}(1+r/{R2})$ 解得 $r={r}\\ \\Omega,E={E}\\text{{ V}}$；考虑电压表内阻 $R_V$ 并联等效电源，等效电动势 $E_测=\\dfrac{{R_V}}{{R_V+r}}E<E$，故偏小。",
        tags=["科学探究", "伏阻法测电源"],
    )


# ============================================================================
# 3. Senior Math 8 Single-Template Essay 2nd-Approach Templates (3-part!)
# ============================================================================
def _sm02_essay_2(rng: random.Random):
    a, b = rng.choice([(1, 4), (4, 1), (1, 9), (4, 9)])
    s_min = (int(math.isqrt(a)) + int(math.isqrt(b))) ** 2
    x_opt_num = int(math.isqrt(a))
    x_opt_den = int(math.isqrt(a)) + int(math.isqrt(b))
    g = math.gcd(x_opt_num, x_opt_den)
    x_opt = f"{x_opt_num // g}/{x_opt_den // g}"
    m_bound = s_min - 1
    stem = f"已知正实数 $x,y$ 满足 $x+y=1$，函数 $f(t)=t^2-mt+{m_bound}$。"
    subs = [
        sq(
            f"用“$1$”的代换求 $\\dfrac{{{a}}}{{x}}+\\dfrac{{{b}}}{{y}}$ 的最小值，并指出取等号时 $x$ 的值。",
            f"最小值为 {s_min}，当 x = {x_opt} 时取等。",
            4,
            "text",
            rubric=[
                (f"将原式乘以 (x+y) 展开得 {a}+{b} + {a}y/x + {b}x/y", 2),
                (f"应用基本不等式求得最小值 {s_min} 并验证 x={x_opt} 时取等", 2),
            ],
        ),
        sq(
            f"若不等式 $\\dfrac{{{a}}}{{x}}+\\dfrac{{{b}}}{{y}}\\ge m^2-3m+{s_min - 4}$ 对一切满足条件的正实数 $x,y$ 恒成立，求实数 $m$ 的取值范围。",
            "m ∈ [-1, 4]",
            4,
            "text",
            rubric=[
                ("将恒成立转化为 m^2 - 3m - 4 <= 0", 2),
                ("解一元二次不等式得 -1 <= m <= 4", 2),
            ],
        ),
        sq(
            f"若关于 $t$ 的一元二次不等式 $f(t)\\le 0$ 的解集非空，且解集中恰包含正整数解，求 $m$ 满足的判别式条件并比较 $f(t)$ 在 $m=2\\sqrt{{{m_bound}}}$ 时的零点个数。",
            f"判别式 Δ = m^2 - 4*{m_bound} >= 0，当 m = 2√{m_bound} 时 Δ = 0 恰有 1 个二重零点 t = √{m_bound}。",
            4,
            "text",
            rubric=[
                (f"写出解集非空等价于 Δ = m^2 - {4 * m_bound} >= 0", 2),
                (f"说明 m = 2√{m_bound} 时 Δ = 0 仅 1 个重根", 2),
            ],
        ),
    ]
    sol = f"（1）$\\left(\\dfrac{{{a}}}{{x}}+\\dfrac{{{b}}}{{y}}\\right)(x+y)={a + b}+\\dfrac{{{a}y}}{{x}}+\\dfrac{{{b}x}}{{y}}\\ge {a + b}+2\\sqrt{{{a * b}}}={s_min}$，当且仅当 $x={x_opt}$ 时取等。（2）恒成立即 $m^2-3m+{s_min - 4}\\le {s_min}\\Rightarrow (m-4)(m+1)\\le 0\\Rightarrow -1\\le m\\le 4$。（3）$f(t)\\le 0$ 有解需 $\\Delta=m^2-{4 * m_bound}\\ge 0$；当 $m=2\\sqrt{{{m_bound}}}$ 时 $\\Delta=0$ 恰有 1 个零点。"
    return mp(stem, subs, sol, tags=["数学运算", "逻辑推理"])


def _sm06_essay_2(rng: random.Random):
    k = rng.choice([1, 2, 3])
    stem = f"已知函数 $f(x)=a\\ln x - {k}x + {k}$ ($x>0,a\\in\\mathbb{{R}}$)。"
    subs = [
        sq(
            f"当 $a={k}$ 时，求曲线 $y=f(x)$ 在点 $(1,f(1))$ 处的切线方程。",
            "y = 0",
            3,
            "text",
            rubric=[
                (f"求导 f'(x) = {k}/x - {k} 并得 f'(1) = 0", 2),
                ("由 f(1) = 0 写出切线方程 y = 0", 1),
            ],
        ),
        sq(
            "讨论函数 $f(x)$ 在 $(0,+\\infty)$ 上的单调区间。",
            f"a <= 0 时在 (0,+∞) 单调递减；a > 0 时在 (0, a/{k}) 单增，在 (a/{k}, +∞) 单减。",
            5,
            "text",
            rubric=[
                (f"正确求导 f'(x) = (a - {k}x)/x", 1),
                ("分 a <= 0 得出单调递减", 2),
                (f"分 a > 0 得出 (0, a/{k}) 递增、(a/{k}, +∞) 递减", 2),
            ],
        ),
        sq(
            f"证明：当 $a={k}$ 时，对任意 $x>0$ 均有 $\\ln x\\le x-1$，并说明等号成立的唯一条件。",
            f"由 (2) 知 a={k} 时 f(x) 在 x=1 处取最大值 f(1)=0，故 {k}(ln x - x + 1) <= 0 即 ln x <= x - 1，当且仅当 x = 1 时取等。",
            4,
            "text",
            rubric=[
                ("利用单调性确定 x=1 为唯一极大值兼最大值点", 2),
                ("推出 f(x) <= f(1) = 0 并指明仅 x=1 取等", 2),
            ],
        ),
    ]
    sol = f"（1）$a={k}$ 时 $f(1)=0,f'(x)=\\dfrac{{{k}}}{{x}}-{k}\\Rightarrow f'(1)=0$，切线为 $y=0$。（2）$f'(x)=\\dfrac{{a-{k}x}}{{x}}$：$a\\le 0$ 时 $f'(x)<0$ 在 $(0,+\\infty)$ 递减；$a>0$ 时在 $(0,\\dfrac{{a}}{{{k}}})$ 递增、$(\\dfrac{{a}}{{{k}}},+\\infty)$ 递减。（3）当 $a={k}$ 时 $f(x)_{{\\max}}=f(1)=0$，即 ${k}(\\ln x - x + 1)\\le 0\\Rightarrow \\ln x\\le x-1$，仅当 $x=1$ 时取等。"
    return mp(stem, subs, sol, tags=["逻辑推理", "导数综合"])


def _sm08_essay_2(rng: random.Random):
    c = rng.choice([2, 4, 6])
    area_max = f"{c * c}\\sqrt{{3}}/4" if (c * c) % 4 != 0 else f"{c * c // 4}\\sqrt{{3}}"
    stem = f"在 $\\triangle ABC$ 中，内角 $A,B,C$ 的对边分别为 $a,b,c$，已知 $(a+b)(\\sin A-\\sin B)=(c-b)\\sin C$，且 $c={c}$。"
    subs = [
        sq(
            "求角 $A$ 的大小。",
            "A = π/3 (60°)",
            4,
            "text",
            rubric=[
                ("由正弦定理边化角/角化边得 a^2 - b^2 = c^2 - bc", 2),
                ("由余弦定理得 cos A = 1/2 进而 A = π/3", 2),
            ],
        ),
        sq(
            f"若 $\\triangle ABC$ 为等边三角形（$a=b=c={c}$），求 $\\triangle ABC$ 的外接圆半径 $R$。",
            f"R = {c}√3/3",
            3,
            "text",
            rubric=[
                (f"应用正弦定理 2R = c / sin C = {c} / (√3/2)", 2),
                (f"算得 R = {c}√3/3", 1),
            ],
        ),
        sq(
            f"回到一般条件 $A=\\dfrac{{\\pi}}{{3}},c={c}$，若改为已知 $a={c}$、$A=\\dfrac{{\\pi}}{{3}}$，求 $\\triangle ABC$ 面积的最大值。",
            f"最大面积为 {area_max}（当 b=c={c} 时取得）。",
            5,
            "text",
            rubric=[
                (f"由余弦定理得 {c * c} = b^2 + c^2 - bc >= bc", 2),
                (f"推出 bc <= {c * c} 且 b=c={c} 时取等", 1),
                (f"代入面积公式 S = (1/2)bc sin A 得最大值为 {area_max}", 2),
            ],
        ),
    ]
    sol = f"（1）由正弦定理得 $(a+b)(a-b)=(c-b)c\\Rightarrow b^2+c^2-a^2=bc\\Rightarrow \\cos A=\\dfrac12\\Rightarrow A=\\dfrac{{\\pi}}{{3}}$。（2）等边三角形外接圆半径 $R=\\dfrac{{{c}}}{{2\\sin 60^\\circ}}=\\dfrac{{{c}\\sqrt{{3}}}}{{3}}$。（3）当 $a={c},A=\\dfrac{{\\pi}}{{3}}$ 时，${c * c}=b^2+c^2-bc\\ge bc$，故 $S=\\dfrac{{\\sqrt{{3}}}}{{4}}bc\\le {area_max}$，当 $b=c={c}$ 时取等。"
    return mp(stem, subs, sol, tags=["数学运算", "解三角形"])


def _sm10_essay_2(rng: random.Random):
    q = rng.choice([2, 3])
    stem = f"已知数列 $\\{{a_n\\}}$ 的前 $n$ 项和为 $S_n$，且满足 $S_n={q}a_n-{q}$ ($n\\in\\mathbb{{N}}^*$)；数列 $\\{{b_n\\}}$ 满足 $b_n=\\dfrac{{1}}{{\\log_{{{q}}} a_n \\cdot \\log_{{{q}}} a_{{n+1}}}}$。"
    subs = [
        sq(
            "求数列 $\\{a_n\\}$ 的通项公式。",
            f"a_n = {q}^n / ({q}-1)（当 q=2 时 a_n = 2^n；q=3 时 a_n = (3/2)·(3/2)^(n-1)）" if q == 3 else "a_n = 2^n",
            4,
            "text",
            rubric=[
                ("令 n=1 求首项 a_1", 1),
                ("作差 S_n - S_{n-1} 推导等比递推关系", 2),
                ("写出完整通项公式", 1),
            ],
        ),
        sq(
            f"当 $a_n={q}^n$（令 $c_n=\\dfrac{{1}}{{n(n+1)}}$）时，用裂项相消法求 $\\{{c_n\\}}$ 的前 $n$ 项和 $T_n$。",
            "T_n = n / (n + 1)",
            4,
            "text",
            rubric=[
                ("裂项 c_n = 1/n - 1/(n+1)", 2),
                ("首尾相消得 T_n = 1 - 1/(n+1) = n/(n+1)", 2),
            ],
        ),
        sq(
            "求证：对任意 $n\\in\\mathbb{N}^*$，均有 $\\dfrac{1}{2}\\le T_n < 1$。",
            "T_n = 1 - 1/(n+1) 随 n 严格单调递增，故 T_n >= T_1 = 1/2 且恒小于 1。",
            4,
            "text",
            rubric=[
                ("证明 T_n = 1 - 1/(n+1) 单调递增得下界 T_1 = 1/2", 2),
                ("因 1/(n+1) > 0 严格成立证得 T_n < 1", 2),
            ],
        ),
    ]
    # Keep q=2 clean for exact a_n = 2^n without fractional base!
    if q == 3:
        # Rewrite stem cleanly for q=3 so S_n = (3/2) a_n - 3/2 => a_1 = 3, a_n = 3^n!
        stem = "已知数列 $\\{a_n\\}$ 的前 $n$ 项和为 $S_n$，满足 $2S_n=3a_n-3$ ($n\\in\\mathbb{N}^*$)；令 $c_n=\\dfrac{1}{\\log_3 a_n \\cdot \\log_3 a_{n+1}}$。"
        subs[0]["answer"] = "a_n = 3^n"
        subs[1]["prompt"] = "用裂项相消法求数列 $\\{c_n\\}$ 的前 $n$ 项和 $T_n$。"
        sol = "（1）$n=1$ 时 $2a_1=3a_1-3\\Rightarrow a_1=3$；$n\\ge 2$ 时作差得 $2a_n=3a_n-3a_{n-1}\\Rightarrow a_n=3a_{n-1}$，故 $a_n=3^n$。（2）$c_n=\\dfrac{1}{n(n+1)}=\\dfrac1n-\\dfrac{1}{n+1}$，裂项求和得 $T_n=1-\\dfrac{1}{n+1}=\\dfrac{n}{n+1}$。（3）$T_n$ 单调递增，故 $\\dfrac12=T_1\\le T_n<1$。"
    else:
        stem = "已知数列 $\\{a_n\\}$ 的前 $n$ 项和为 $S_n$，满足 $S_n=2a_n-2$ ($n\\in\\mathbb{N}^*$)；令 $c_n=\\dfrac{1}{\\log_2 a_n \\cdot \\log_2 a_{n+1}}$。"
        subs[0]["answer"] = "a_n = 2^n"
        subs[1]["prompt"] = "用裂项相消法求数列 $\\{c_n\\}$ 的前 $n$ 项和 $T_n$。"
        sol = "（1）$n=1$ 时 $a_1=2a_1-2\\Rightarrow a_1=2$；$n\\ge 2$ 时作差得 $a_n=2a_{n-1}$，故 $a_n=2^n$。（2）$c_n=\\dfrac{1}{n(n+1)}=\\dfrac1n-\\dfrac{1}{n+1}$，裂项求和得 $T_n=1-\\dfrac{1}{n+1}=\\dfrac{n}{n+1}$。（3）$T_n$ 单调递增，故 $\\dfrac12=T_1\\le T_n<1$。"
    return mp(stem, subs, sol, tags=["数学运算", "数列求和"])


def _sm13_essay_2(rng: random.Random):
    a = rng.choice([2, 4])
    stem = f"在直三棱柱 $ABC\\text{{-}}A_1B_1C_1$ 中，$\\angle ACB=90^\\circ$，$AC=BC=AA_1={a}$，$D$ 为棱 $AB$ 的中点。"
    subs = [
        sq(
            "证明：$CD\\perp$ 平面 $ABB_1A_1$。",
            "由等腰直角三角形三线合一得 CD ⊥ AB，又直棱柱 AA1 ⊥ 底面得 CD ⊥ AA1，故 CD ⊥ 平面 ABB1A1。",
            3,
            "text",
            rubric=[
                ("证得 CD ⊥ AB 且 CD ⊥ AA1", 2),
                ("指出 AB ∩ AA1 = A 并应用线面垂直判定定理", 1),
            ],
        ),
        sq(
            "建立空间直角坐标系，求平面 $A_1CD$ 与平面 $ABC$ 所成锐二面角的余弦值。",
            "cos θ = √3 / 3",
            5,
            "text",
            rubric=[
                (f"以 C 为原点建系并写出 A({a},0,0),B(0,{a},0),A1({a},0,{a}),D({a // 2},{a // 2},0)", 2),
                ("求出平面 A1CD 法向量 n = (1, -1, -1)", 2),
                ("代入夹角公式算得余弦值 √3/3", 1),
            ],
        ),
        sq(
            "求直线 $B_1C$ 与平面 $A_1CD$ 所成角的正弦值。",
            "sin φ = √6 / 3",
            4,
            "text",
            rubric=[
                (f"写出向量 CB1 = (0, {a}, {a}) 并算得 |CB1| = {a}√2", 1),
                (f"计算 CB1 · n = 0 - {a} - {a} = -{2 * a}", 2),
                ("代入线面角公式 sin φ = |CB1·n| / (|CB1|·|n|) = √6/3", 1),
            ],
        ),
    ]
    sol = f"（1）$AC=BC$ 且 $D$ 为 $AB$ 中点得 $CD\\perp AB$；直棱柱中 $AA_1\\perp$ 底面得 $CD\\perp AA_1$，故 $CD\\perp$ 平面 $ABB_1A_1$。（2）以 $C$ 为原点建系：$D({a // 2},{a // 2},0),A_1({a},0,{a})$，平面 $A_1CD$ 法向量 $\\vec{{n}}=(1,-1,-1)$，底面法向量 $\\vec{{m}}=(0,0,1)$，锐二面角余弦值 $\\dfrac{{1}}{{\\sqrt{{3}}}}=\\dfrac{{\\sqrt{{3}}}}{{3}}$。（3）$\\overrightarrow{{CB_1}}=(0,{a},{a})$，$|\\overrightarrow{{CB_1}}|={a}\\sqrt{{2}}$，$|\\vec{{n}}|=\\sqrt{{3}}$，点积 $\\overrightarrow{{CB_1}}\\cdot\\vec{{n}}=-{2 * a}$，故线面角正弦值 $\\sin\\varphi=\\dfrac{{|\\overrightarrow{{CB_1}}\\cdot\\vec{{n}}|}}{{|\\overrightarrow{{CB_1}}|\\cdot|\\vec{{n}}|}}=\\dfrac{{{2 * a}}}{{{a}\\sqrt{{6}}}}=\\dfrac{{\\sqrt{{6}}}}{{3}}$。"
    return mp(stem, subs, sol, tags=["直观想象", "空间向量"])


def _sm30_essay_2(rng: random.Random):
    r, d = rng.choice([(1, 2), (2, 4), (3, 6)])
    r2 = r * r
    t_len = f"{r}\\sqrt{{3}}" if r > 1 else "\\sqrt{3}"
    chord = f"{r}\\sqrt{{3}}" if r > 1 else "\\sqrt{3}"
    stem = f"已知圆 $C:x^2+y^2={r2}$，点 $P({d},0)$ 为圆外一定点，过点 $P$ 向圆 $C$ 作两条切线 $PA,PB$，切点分别为 $A,B$。"
    subs = [
        sq(
            "求切线长 $|PA|$ 以及两条切线 $PA,PB$ 的方程。",
            f"|PA| = {r}√3；切线方程为 y = ±(√3/3)(x - {d})。",
            4,
            "text",
            rubric=[
                (f"由勾股定理算得 |PA| = √({d}^2 - {r}^2) = {r}√3", 2),
                (f"由 sin(∠APC) = {r}/{d} = 1/2 得斜率 ±√3/3 并写出切线方程", 2),
            ],
        ),
        sq(
            "求切点弦 $AB$ 所在直线的方程以及弦长 $|AB|$。",
            f"切点弦方程为 x = {r / 2:g}；弦长 |AB| = {r}√3。",
            4,
            "text",
            rubric=[
                (f"利用切点弦公式 {d}x + 0·y = {r2} 得 x = {r / 2:g}", 2),
                (f"用垂径定理或等面积法算得 |AB| = {r}√3", 2),
            ],
        ),
        sq(
            f"若另一圆 $C_2:(x-{d})^2+y^2={3 * r2}$ 与圆 $C$ 相交，求两圆公共弦所在直线方程并判断两圆位置关系。",
            f"两圆相交且正交（圆心距 d={d} 满足 r1^2 + r2^2 = d^2），公共弦即切点弦 x = {r / 2:g}。",
            4,
            "text",
            rubric=[
                ("两圆方程相减消去二次项得公共弦直线", 2),
                (f"验证圆心距 {d} 满足 r1^2 + r2^2 = {r2} + {3 * r2} = {d * d}（相交且正交）", 2),
            ],
        ),
    ]
    sol = f"（1）$|PA|=\\sqrt{{|PC|^2-r^2}}=\\sqrt{{{d * d}-{r2}}}={t_len}$，因 $\\sin\\angle APC=\\dfrac{{{r}}}{{{d}}}=\\dfrac12$ 得倾斜角 $30^\\circ$，切线为 $y=\\pm\\dfrac{{\\sqrt{{3}}}}{{3}}(x-{d})$。（2）切点弦方程 ${d}x={r2}\\Rightarrow x={r / 2:g}$，弦长 $|AB|=2\\sqrt{{{r2}-({r / 2:g})^2}}={chord}$。（3）两圆相减得公共弦 $x={r / 2:g}$，且 $r_1^2+r_2^2={d * d}=|CC_2|^2$，两圆正交相交。"
    return mp(stem, subs, sol, tags=["解析几何", "圆与切线"])


def _sm38_essay_2(rng: random.Random):
    p1_pct, p2_pct = rng.choice([(60, 40), (70, 30), (50, 50)])
    d1_pct, d2_pct = 2, 5
    num1 = p1_pct * d1_pct
    num2 = p2_pct * d2_pct
    tot = num1 + num2
    g = math.gcd(num1, tot)
    bayes_num, bayes_den = num1 // g, tot // g
    p_def_pct = tot / 100.0
    stem = f"某工厂甲、乙两条产线分别生产同型号零件总数的 ${p1_pct}\\%$ 和 ${p2_pct}\\%$，已知甲产线的次品率为 ${d1_pct}\\%$，乙产线的次品率为 ${d2_pct}\\%$。现从混合产品中随机抽取 $1$ 件。"
    subs = [
        sq(
            "用全概率公式求抽到次品的概率 $P(B)$。",
            f"P(B) = {tot}/10000 = {p_def_pct / 100:g}",
            4,
            "text",
            rubric=[
                ("正确设定事件 A1/A2（产线）与 B（次品）并写出全概率公式", 2),
                (f"代入算得 P(B) = {p1_pct / 100:g}×0.02 + {p2_pct / 100:g}×0.05 = {p_def_pct / 100:g}", 2),
            ],
        ),
        sq(
            "已知抽到的这件零件是次品，用贝叶斯公式求它来自甲产线的条件概率 $P(A_1\\mid B)$。",
            f"P(A1|B) = {bayes_num}/{bayes_den}",
            4,
            "text",
            rubric=[
                ("写出贝叶斯公式 P(A1|B) = P(A1)P(B|A1) / P(B)", 2),
                (f"代入化简得 {bayes_num}/{bayes_den}", 2),
            ],
        ),
        sq(
            "若采用有放回抽样连续抽取 $100$ 件产品，记其中次品件数为 $X$，写出 $X$ 服从的分布并求数学期望 $E(X)$。",
            f"X ~ B(100, {p_def_pct / 100:g})，E(X) = {p_def_pct:g}",
            4,
            "text",
            rubric=[
                (f"指明有放回抽样服从二项分布 B(100, {p_def_pct / 100:g})", 2),
                (f"由 E(X)=np 算得期望 {p_def_pct:g}", 2),
            ],
        ),
    ]
    sol = f"（1）$P(B)={p1_pct / 100:g}\\times 0.02+{p2_pct / 100:g}\\times 0.05={p_def_pct / 100:g}$。（2）$P(A_1\\mid B)=\\dfrac{{{num1}}}{{{tot}}}=\\dfrac{{{bayes_num}}}{{{bayes_den}}}$。（3）$X\\sim B(100,{p_def_pct / 100:g})$，$E(X)=100\\times {p_def_pct / 100:g}={p_def_pct:g}$。"
    return mp(stem, subs, sol, tags=["数据分析", "贝叶斯概率"])


def _sm40_essay_2(rng: random.Random):
    d = rng.choice([2, 3, 4])
    stem = f"新定义：对于有限正整数集合 $A=\\{{a_1,a_2,\\dots,a_n\\}}$ ($a_1<a_2<\\dots<a_n$)，若对任意 $1\\le i<j\\le n$ 均有 $a_j-a_i\\ge {d}$，则称集合 $A$ 为“${d}$-稀疏集”。"
    subs = [
        sq(
            f"判断集合 $\\{{1,{1 + d},{1 + 2 * d}\\}}$ 与 $\\{{1,{d},{2 * d}\\}}$ 是否为“${d}$-稀疏集”，并说明理由。",
            f"前者是 {d}-稀疏集（相邻差均为 {d}）；后者不是（因为 {d} - 1 = {d - 1} < {d}）。",
            3,
            "text",
            rubric=[
                ("逐项检验相邻元素差并判断前者满足", 2),
                (f"指出后者 {d}-1={d - 1}<{d} 不满足定义", 1),
            ],
        ),
        sq(
            f"若 $A\\subseteq\\{{1,2,\\dots,20\\}}$ 为“${d}$-稀疏集”，求集合 $A$ 元素个数 $n$ 的最大值。",
            f"n_max = {(20 - 1) // d + 1}",
            4,
            "text",
            rubric=[
                (f"推导 a_n >= a_1 + (n-1)·{d} >= 1 + {d}(n-1)", 2),
                (f"解 1 + {d}(n-1) <= 20 得最大 n = {(20 - 1) // d + 1} 并给出构造样例", 2),
            ],
        ),
        sq(
            f"证明：若正整数集 $A$ 是含 $n$ 个元素的“${d}$-稀疏集”，则其所有元素之和满足 $\\sum_{{k=1}}^n a_k \\ge n + \\dfrac{{{d}n(n-1)}}{{2}}$，并指出等号成立的充要条件。",
            f"由 a_k >= 1 + (k-1)·{d} 对 k=1..n 求和即得，当且仅当 A = {{1, 1+{d}, ..., 1+(n-1)·{d}}} 时取等。",
            5,
            "text",
            rubric=[
                (f"利用递推不等式证明 a_k >= 1 + (k-1)·{d}", 2),
                (f"对 k=1..n 求等差数列和证得下界 n + {d}n(n-1)/2", 2),
                ("给出等号成立的唯一等差构造条件", 1),
            ],
        ),
    ]
    n_max = (20 - 1) // d + 1
    sol = f"（1）前者相邻差均为 ${d}$ 满足定义；后者 ${d}-1={d - 1}<{d}$ 不满足。（2）$20\\ge a_n\\ge 1+{d}(n-1)\\Rightarrow n\\le {n_max}$，取 $\\{{1,{1 + d},\\dots,{1 + (n_max - 1) * d}\\}}$ 即达最大。（3）由 $a_1\\ge 1$ 及 $a_k-a_{{k-1}}\\ge {d}$ 累加得 $a_k\\ge 1+{d}(k-1)$，求和得 $\\sum a_k\\ge n+\\dfrac{{{d}n(n-1)}}{{2}}$，仅当首项为 1 且公差为 ${d}$ 时取等。"
    return mp(stem, subs, sol, tags=["逻辑推理", "新定义压轴"])


# ============================================================================
# 4. Senior Physics 9 Single-Template Essay 2nd-Approach Templates (3-part!)
# ============================================================================
def _sp01_essay_2(rng: random.Random):
    v0, a_b, v_front = rng.choice([(20, 4, 8), (24, 4, 8), (18, 3, 6)])
    t_eq = (v0 - v_front) // a_b
    x_rear = v0 * t_eq - a_b * t_eq * t_eq // 2
    x_front = v_front * t_eq
    d_min = x_rear - x_front
    x_stop = v0 * v0 // (2 * a_b)
    stem = f"平直公路上，后车以 $v_0={v0}\\text{{ m/s}}$ 匀速行驶，突然发现前方同车道有一货车正以 $v_1={v_front}\\text{{ m/s}}$ 同向匀速行驶，后车司机立即以大小为 $a={a_b}\\text{{ m/s}}^2$ 的加速度匀减速刹车。"
    subs = [
        sq(
            "求后车刹车至完全停下所滑行的总位移大小。",
            f"x_stop = {x_stop} m",
            3,
            "text",
            rubric=[
                ("应用 0 - v0^2 = -2ax", 2),
                (f"算得 x_stop = {x_stop} m", 1),
            ],
        ),
        sq(
            "求从刹车开始经过多长时间两车速度相等。",
            f"t = {t_eq} s",
            4,
            "text",
            rubric=[
                ("列速度方程 v0 - at = v1", 2),
                (f"解得 t = {t_eq} s", 2),
            ],
        ),
        sq(
            "为避免两车相撞，后车开始刹车时与前方货车之间的初始距离 $d_0$ 至少应为多少？",
            f"d0 >= {d_min} m",
            5,
            "text",
            rubric=[
                ("指明两车共速时刻相距最近为临界不相撞条件", 2),
                (f"分别算得 x_后={x_rear} m、x_前={x_front} m", 2),
                (f"得临界距离 d0 >= {d_min} m", 1),
            ],
        ),
    ]
    sol = f"（1）$x_停=\\dfrac{{v_0^2}}{{2a}}={x_stop}\\text{{ m}}$。（2）共速时刻 $t=\\dfrac{{v_0-v_1}}{{a}}={t_eq}\\text{{ s}}$。（3）该时间内 $x_后={x_rear}\\text{{ m}},x_前={x_front}\\text{{ m}}$，故 $d_0\\ge x_后-x_前={d_min}\\text{{ m}}$。"
    return mp(
        stem,
        subs,
        sol,
        fig={"type": "vt_graph", "strict_match": True, "params": {"mode": "decel", "v0": v0, "a": a_b}},
        tags=["科学思维", "追及相遇"],
    )


def _sp03_essay_2(rng: random.Random):
    m, mu, v, L = rng.choice([(2, 0.2, 4, 10), (2, 0.4, 8, 12), (1, 0.5, 5, 8)])
    a = round(mu * 10, 1)
    t_acc = round(v / a, 2)
    x_obj = round(v * v / (2 * a), 2)
    x_belt = round(v * t_acc, 2)
    d_rel = round(x_belt - x_obj, 2)
    q_heat = round(mu * m * 10 * d_rel, 1)
    e_motor = round(q_heat + 0.5 * m * v * v, 1)
    stem = f"一足够长的水平传送带以恒定速率 $v={v}\\text{{ m/s}}$ 向右运行，将质量 $m={m}\\text{{ kg}}$ 的小物块无初速轻放在传送带左端，物块与传送带间的动摩擦因数 $\\mu={mu}$，重力加速度 $g=10\\text{{ m/s}}^2$。"
    subs = [
        sq(
            "求物块加速至与传送带共速所需时间 $t$ 及此过程物块的位移 $x_1$。",
            f"t = {t_acc} s，x1 = {x_obj} m",
            4,
            "text",
            rubric=[
                (f"由牛顿第二定律得 a = μg = {a} m/s^2", 2),
                (f"算得 t = {t_acc} s、x1 = {x_obj} m", 2),
            ],
        ),
        sq(
            "求物块在传送带上留下的划痕（相对位移）长度 $\\Delta x$。",
            f"Δx = {d_rel} m",
            4,
            "text",
            rubric=[
                (f"计算共速期间传送带位移 x_带 = vt = {x_belt} m", 2),
                (f"得相对位移 Δx = x_带 - x1 = {d_rel} m", 2),
            ],
        ),
        sq(
            "求摩擦产生的内能 $Q$ 以及驱动传送带的电动机为此多消耗的电能 $E$。",
            f"Q = {q_heat} J，E = {e_motor} J",
            4,
            "text",
            rubric=[
                (f"算得摩擦生热 Q = μmg·Δx = {q_heat} J", 2),
                (f"由能量守恒 E = Q + (1/2)mv^2 = {e_motor} J", 2),
            ],
        ),
    ]
    sol = f"（1）$a=\\mu g={a}\\text{{ m/s}}^2$，$t=v/a={t_acc}\\text{{ s}}$，$x_1=\\dfrac{{v^2}}{{2a}}={x_obj}\\text{{ m}}$。（2）$x_带=vt={x_belt}\\text{{ m}}$，$\\Delta x=x_带-x_1={d_rel}\\text{{ m}}$。（3）$Q=\\mu mg\\Delta x={q_heat}\\text{{ J}}$，$E=Q+\\dfrac12mv^2={e_motor}\\text{{ J}}$。"
    return mp(stem, subs, sol, tags=["科学思维", "传送带模型"])


def _sp04_essay_2(rng: random.Random):
    v0 = rng.choice([10, 15, 20])
    # 45° incline: tan 45° = 1 => y/x = (gt)/(2v0) = 1 => t = 2v0/g; x = 2v0^2/g; L = sqrt(2)*x
    t_land_f = Fraction(2 * v0, 10)
    x_land_f = Fraction(v0) * t_land_f
    t_far_f = Fraction(v0, 10)
    t_land = _fmt_frac(t_land_f)
    x_land = _fmt_frac(x_land_f)
    t_far = _fmt_frac(t_far_f)
    stem = f"从倾角 $\\theta=45^\\circ$ 的足够长斜面顶端 $O$ 点，以水平初速度 $v_0={v0}\\text{{ m/s}}$ 抛出一个小球（忽略空气阻力，$g=10\\text{{ m/s}}^2$）。"
    subs = [
        sq(
            "求小球落回斜面所用的飞行时间 $t$。",
            f"t = {t_land} s",
            4,
            "text",
            rubric=[
                ("由落回斜面几何关系 tan 45° = y/x = gt/(2v0) = 1", 2),
                (f"解得 t = 2v0/g = {t_land} s", 2),
            ],
        ),
        sq(
            "求落点 $P$ 到抛出点 $O$ 沿斜面的距离 $L$。",
            f"L = {x_land}√2 m",
            4,
            "text",
            rubric=[
                (f"算得水平位移 x = v0 t = {x_land} m", 2),
                (f"由 L = x / cos 45° 得 {x_land}√2 m", 2),
            ],
        ),
        sq(
            "求小球在飞行过程中距离斜面最远的时刻 $t_1$ 以及此时小球的速度大小。",
            f"t1 = {t_far} s，v = {v0}√2 m/s",
            4,
            "text",
            rubric=[
                ("指明速度方向平行于斜面（vy = v0 tan 45° = v0）时距斜面最远", 2),
                (f"算得 t1 = v0/g = {t_far} s，合速度 v = √(v0^2+v0^2) = {v0}√2 m/s", 2),
            ],
        ),
    ]
    sol = f"（1）由 $\\tan 45^\\circ=\\dfrac{{gt}}{{2v_0}}=1$ 得 $t={t_land}\\text{{ s}}$。（2）水平位移 $x=v_0t={x_land}\\text{{ m}}$，沿斜面距离 $L=\\sqrt{{2}}x={x_land}\\sqrt{{2}}\\text{{ m}}$。（3）速度平行斜面时离斜面最远：$v_y=gt_1=v_0\\Rightarrow t_1={t_far}\\text{{ s}}$，$v={v0}\\sqrt{{2}}\\text{{ m/s}}$。"
    return mp(stem, subs, sol, tags=["科学思维", "斜面平抛"])


def _sp06_essay_2(rng: random.Random):
    n = rng.choice([3, 7])
    # Circular orbit 1 radius R, circular orbit 2 radius nR -> transfer ellipse semi-major axis a = (n+1)/2 * R!
    a_ratio = (n + 1) // 2
    t_ell_num = int(round(a_ratio ** 1.5)) if a_ratio in (1, 4) else None
    t_ell_txt = f"{t_ell_num} T0" if t_ell_num else f"{a_ratio}√{a_ratio} T0"
    t_ell_tex = f"{t_ell_num}T_0" if t_ell_num else f"{a_ratio}\\sqrt{{{a_ratio}}}T_0"
    stem = f"某卫星先在半径为 $R$ 的近地圆轨道 1 上做匀速圆周运动（周期为 $T_0$），随后在 $P$ 点点火加速进入椭圆转移轨道 2，最终在远地点 $Q$ 再次点火进入半径为 ${n}R$ 的高圆轨道 3。"
    subs = [
        sq(
            "已知引力常量 $G$，用 $R,T_0,G$ 表示中心天体的质量 $M$。",
            "M = 4π²R³ / (G T0²)",
            3,
            "text",
            rubric=[
                ("列万有引力提供向心力 GMm/R^2 = m(2π/T0)^2 R", 2),
                ("解得 M = 4π²R³/(G T0²)", 1),
            ],
        ),
        sq(
            f"求卫星在椭圆转移轨道 2 上运行的周期 $T_2$（用 $T_0$ 表示）。",
            f"T2 = {t_ell_txt}",
            5,
            "text",
            rubric=[
                (f"求出转移椭圆半长轴 a = (R + {n}R)/2 = {a_ratio}R", 2),
                (f"应用开普勒第三定律 (T2/T0)^2 = (a/R)^3 = {a_ratio ** 3} 解得 T2 = {t_ell_txt}", 3),
            ],
        ),
        sq(
            "比较卫星在轨道 1 过 $P$ 点与轨道 2 过 $P$ 点的速度大小 $v_{1P},v_{2P}$ 及加速度大小 $a_{1P},a_{2P}$，并说明依据。",
            "v2P > v1P（在 P 点点火加速做离心运动）；a2P = a1P（同一点所受万有引力相同）。",
            4,
            "text",
            rubric=[
                ("得出 v2P > v1P 并说明离心变轨需加速", 2),
                ("得出 a2P = a1P 并由 a = GM/R^2 说明与轨道无关", 2),
            ],
        ),
    ]
    sol = f"（1）$G\\dfrac{{Mm}}{{R^2}}=m\\dfrac{{4\\pi^2}}{{T_0^2}}R\\Rightarrow M=\\dfrac{{4\\pi^2R^3}}{{GT_0^2}}$。（2）半长轴 $a=\\dfrac{{R+{n}R}}{{2}}={a_ratio}R$，由开普勒第三定律 $T_2={t_ell_tex}$。（3）在 $P$ 点点火加速离心进入轨道 2 故 $v_{{2P}}>v_{{1P}}$；由 $a=GM/R^2$ 知同一点加速度相等 $a_{{2P}}=a_{{1P}}$。"
    return mp(stem, subs, sol, tags=["科学思维", "卫星变轨"])


def _sp07_essay_2(rng: random.Random):
    m, R, mu = rng.choice([(1, 0.4, 0.5), (2, 0.9, 0.5), (1, 1.6, 0.4)])
    v_top = round(math.sqrt(10 * R), 1)
    # Conservation from bottom to top: v_bot^2 = v_top^2 + 4gR = 5gR
    fn_bot = round(6 * m * 10, 1)
    # Horizontal rough slide from bottom speed v_bot^2 = 5gR => x = 5R / (2*mu)
    x_slide = round(5 * R / (2 * mu), 2)
    stem = f"质量 $m={m}\\text{{ kg}}$ 的小物块沿粗糙水平面滑动后冲上半径 $R={R}\\text{{ m}}$ 的竖直光滑半圆形轨道，恰好能通过最高点 $B$（$g=10\\text{{ m/s}}^2$）。物块与水平面间的动摩擦因数为 $\\mu={mu}$。"
    subs = [
        sq(
            "求物块恰好通过最高点 $B$ 时的速度大小 $v_B$。",
            f"vB = {v_top} m/s",
            3,
            "text",
            rubric=[
                ("最高点临界条件 mg = m vB^2 / R", 2),
                (f"算得 vB = √(gR) = {v_top} m/s", 1),
            ],
        ),
        sq(
            "求物块经过半圆轨道最低点 $A$ 时对轨道的压力大小 $F_N$。",
            f"FN = {fn_bot} N",
            5,
            "text",
            rubric=[
                ("由机械能守恒 (1/2)m vA^2 = (1/2)m vB^2 + mg(2R) 得 vA^2 = 5gR", 2),
                (f"在最低点 FN - mg = m vA^2 / R 解得 FN = 6mg = {fn_bot} N（由牛顿第三定律压力相等）", 3),
            ],
        ),
        sq(
            "若物块以与 $v_A$ 相等的速率改沿该粗糙水平面滑行直至停止，求其在水平面上滑行的距离 $s$。",
            f"s = {x_slide} m",
            4,
            "text",
            rubric=[
                ("由动能定理 -μmgs = 0 - (1/2)m vA^2", 2),
                (f"代入 vA^2 = 5gR 解得 s = 5R/(2μ) = {x_slide} m", 2),
            ],
        ),
    ]
    sol = f"（1）最高点临界 $mg=m\\dfrac{{v_B^2}}{{R}}\\Rightarrow v_B=\\sqrt{{gR}}={v_top}\\text{{ m/s}}$。（2）机械能守恒得 $v_A^2=5gR$，最低点 $F_N-mg=m\\dfrac{{v_A^2}}{{R}}\\Rightarrow F_N=6mg={fn_bot}\\text{{ N}}$。（3）动能定理 $-\\mu mgs=-\\dfrac12 m(5gR)\\Rightarrow s=\\dfrac{{5R}}{{2\\mu}}={x_slide}\\text{{ m}}$。"
    return mp(stem, subs, sol, tags=["科学思维", "竖直圆与动能定理"])


def _sp08_essay_2(rng: random.Random):
    m, M, h = rng.choice([(1, 3, 0.8), (2, 2, 1.8), (1, 4, 1.25)])
    v0 = round(math.sqrt(20 * h), 1)
    v_com = round(m * v0 / (m + M), 2)
    q_loss = round(0.5 * m * v0 * v0 - 0.5 * (m + M) * v_com * v_com, 2)
    stem = f"质量 $m={m}\\text{{ kg}}$ 的小物块从高 $h={h}\\text{{ m}}$ 的光滑弧形轨道顶端由静止滑下，水平滑上静止在光滑水平面上的长木板（质量 $M={M}\\text{{ kg}}$），最终物块与木板达到共同速度且未滑落（$g=10\\text{{ m/s}}^2$）。"
    subs = [
        sq(
            "求小物块滑到弧形轨道底端时的速度大小 $v_0$。",
            f"v0 = {v0} m/s",
            3,
            "text",
            rubric=[
                ("由机械能守恒 mgh = (1/2)m v0^2", 2),
                (f"解得 v0 = {v0} m/s", 1),
            ],
        ),
        sq(
            "求物块与长木板最终的共同速度大小 $v_共$。",
            f"v_共 = {v_com} m/s",
            4,
            "text",
            rubric=[
                ("水平方向动量守恒 m v0 = (m + M) v_共", 2),
                (f"解得 v_共 = {v_com} m/s", 2),
            ],
        ),
        sq(
            "求物块在木板上滑行过程中系统因摩擦产生的总内能 $Q$。",
            f"Q = {q_loss} J",
            5,
            "text",
            rubric=[
                ("写出能量守恒 Q = (1/2)m v0^2 - (1/2)(m + M) v_共^2", 3),
                (f"代入算得 Q = {q_loss} J", 2),
            ],
        ),
    ]
    sol = f"（1）$v_0=\\sqrt{{2gh}}={v0}\\text{{ m/s}}$。（2）动量守恒 $v_共=\\dfrac{{mv_0}}{{m+M}}={v_com}\\text{{ m/s}}$。（3）摩擦生热 $Q=\\dfrac12mv_0^2-\\dfrac12(m+M)v_共^2={q_loss}\\text{{ J}}$。"
    return mp(stem, subs, sol, tags=["科学思维", "板块动量能量"])


def _sp11_essay_2(rng: random.Random):
    # Particle enters strip magnetic field of width d perpendicular to boundary
    d_cm = rng.choice([5, 10])
    # R = 2d => sin(theta) = d/R = 1/2 => deflection angle 30° = π/6!
    r_cm = 2 * d_cm
    stem = f"一质量为 $m$、电荷量为 $q$ 的带正电粒子以速度 $v$ 垂直左边界射入宽度为 $d={d_cm}\\text{{ cm}}$ 的条形匀强磁场区域（磁感应强度大小为 $B$，方向垂直纸面向里），粒子恰好从右边界穿出，已知其轨道半径满足 $R=2d={r_cm}\\text{{ cm}}$（不计粒子重力）。"
    subs = [
        sq(
            "写出洛伦兹力提供向心力的方程，并用 $m,v,q,d$ 表示磁感应强度 $B$ 的大小。",
            "B = mv / (2qd)",
            4,
            "text",
            rubric=[
                ("列出 qvB = mv^2 / R 得 R = mv/(qB)", 2),
                ("代入 R = 2d 解得 B = mv/(2qd)", 2),
            ],
        ),
        sq(
            "求粒子穿出右边界时速度方向的偏转角 $\\theta$ 以及粒子在磁场中运动的时间 $t$（用 $d,v$ 或 $m,q,B$ 表示）。",
            "θ = 30° (π/6)，t = πm / (6qB) = πd / (3v)",
            4,
            "text",
            rubric=[
                ("由几何关系 sin θ = d/R = 1/2 得 θ = 30° (π/6)", 2),
                ("由 t = (θ/2π)T = πm/(6qB)（或弧长 Rθ/v = πd/(3v)）求出时间", 2),
            ],
        ),
        sq(
            "若保持粒子入射速度和方向不变，仅增大磁感应强度，求粒子恰好不能从右边界穿出时的临界磁感应强度 $B_0$（用 $B$ 表示）。",
            "B0 = 2B（对应临界半径 R0 = d）",
            4,
            "text",
            rubric=[
                ("指出粒子轨迹与右边界相切时临界半径 R0 = d", 2),
                ("由 R = mv/(qB) 反比关系得 B0 = 2B", 2),
            ],
        ),
    ]
    sol = f"（1）由 $qvB=m\\dfrac{{v^2}}{{R}}$ 及 $R=2d$ 得 $B=\\dfrac{{mv}}{{2qd}}$。（2）$\\sin\\theta=\\dfrac{{d}}{{R}}=\\dfrac12\\Rightarrow\\theta=30^\\circ=\\dfrac{{\\pi}}{{6}}$，运动时间 $t=\\dfrac{{\\theta}}{{2\\pi}}\\cdot\\dfrac{{2\\pi m}}{{qB}}=\\dfrac{{\\pi m}}{{6qB}}=\\dfrac{{\\pi d}}{{3v}}$。（3）恰好不能穿出右边界时轨迹与右边界相切，$R_0=d=R/2$，故临界磁感应强度 $B_0=2B$。"
    return mp(stem, subs, sol, tags=["科学思维", "有界磁场临界"])


def _sp15_essay_2(rng: random.Random):
    T1, T2, L1 = rng.choice([(300, 360, 20), (300, 450, 20), (280, 350, 24)])
    L2 = round(L1 * T2 / T1, 1)
    dL = round(L2 - L1, 1)
    stem = f"一导热性能良好的竖直汽缸开口向上固定在水平地面上，横截面积为 $S$ 的光滑轻活塞封闭了一定质量的理想气体。初始环境热力学温度 $T_1={T1}\\text{{ K}}$、外界大气压强恒为 $p_0$ 时，活塞距缸底高度为 $L_1={L1}\\text{{ cm}}$。现缓慢升高环境温度至 $T_2={T2}\\text{{ K}}$。"
    subs = [
        sq(
            "说明升温过程中封闭气体经历的等值变化类型，并求末态活塞距缸底的高度 $L_2$。",
            f"等压膨胀过程；L2 = {L2} cm。",
            4,
            "text",
            rubric=[
                ("因轻活塞光滑平衡，气体压强恒为 p0，属等压变化", 2),
                (f"由盖-吕萨克定律 L1/T1 = L2/T2 解得 L2 = {L2} cm", 2),
            ],
        ),
        sq(
            "用 $p_0,S$ 和计算出的位移写出此过程中气体对外界做的功 $W_外$。",
            f"W_外 = {dL / 100:g} p0 S（单位 J，其中 S 取 m²）",
            4,
            "text",
            rubric=[
                (f"算得活塞上升高度 ΔL = {dL} cm = {dL / 100:g} m", 2),
                (f"写出气体对外做功 W_外 = p0 S ΔL = {dL / 100:g} p0 S", 2),
            ],
        ),
        sq(
            "结合热力学第一定律判断该过程中气体是吸热还是放热，并比较吸收/放出的热量 $|Q|$ 与对外做功 $W_外$ 的大小关系。",
            "吸热，且吸收的热量 Q 大于对外做的功 W_外（因为理想气体温度升高 ΔU > 0，故 Q = ΔU + W_外 > W_外）。",
            4,
            "text",
            rubric=[
                ("指明理想气体内能仅与温度有关，升温则 ΔU > 0", 2),
                ("由 ΔU = Q + W（W = -W_外 < 0）推出 Q = ΔU + W_外 > W_外，必吸热", 2),
            ],
        ),
    ]
    sol = f"（1）活塞平衡压强恒为 $p_0$，由盖-吕萨克定律 $\\dfrac{{L_1}}{{T_1}}=\\dfrac{{L_2}}{{T_2}}\\Rightarrow L_2={L2}\\text{{ cm}}$。（2）上升位移 $\\Delta L={dL}\\text{{ cm}}={dL / 100:g}\\text{{ m}}$，对外做功 $W_外=p_0 S\\Delta L={dL / 100:g}p_0 S$。（3）温度升高故 $\\Delta U>0$，由热力学第一定律 $\\Delta U=Q-W_外$ 得 $Q=\\Delta U+W_外>W_外>0$，气体吸热且吸热量大于对外做功。"
    return mp(stem, subs, sol, tags=["科学思维", "热力学第一定律"])


def _sp23_essay_2(rng: random.Random):
    m, M, L, v_man = rng.choice([(60, 180, 4.0, 3.0), (50, 150, 4.0, 3.0), (60, 120, 3.0, 2.0)])
    x_boat = round(m * L / (m + M), 2)
    x_man = round(L - x_boat, 2)
    v_boat = round(m * v_man / M, 2)
    w_tot = round(0.5 * m * v_man * v_man + 0.5 * M * v_boat * v_boat, 1)
    stem = f"平静水面上静止停放一艘质量 $M={M}\\text{{ kg}}$、长 $L={L}\\text{{ m}}$ 的小船，质量 $m={m}\\text{{ kg}}$ 的人站在船头（忽略水的阻力）。"
    subs = [
        sq(
            "若人从船头缓慢走到船尾停下，求此过程中小船和人相对地面的水平位移大小 $x_船,x_人$。",
            f"x_船 = {x_boat} m，x_人 = {x_man} m",
            4,
            "text",
            rubric=[
                ("应用人船模型动量守恒 m x_人 = M x_船 且 x_人 + x_船 = L", 2),
                (f"解得 x_船 = {x_boat} m、x_人 = {x_man} m", 2),
            ],
        ),
        sq(
            f"停稳后，人从船尾相对地面以 $v_人={v_man}\\text{{ m/s}}$ 的水平速度向船后方跳出，求跳离瞬间小船获得的速度大小 $v_船$。",
            f"v_船 = {v_boat} m/s",
            4,
            "text",
            rubric=[
                ("水平方向动量守恒 0 = M v_船 - m v_人", 2),
                (f"解得 v_船 = {v_boat} m/s", 2),
            ],
        ),
        sq(
            "求人在起跳瞬间所做的总功 $W$。",
            f"W = {w_tot} J",
            4,
            "text",
            rubric=[
                ("由功能关系 W = (1/2)m v_人^2 + (1/2)M v_船^2", 2),
                (f"代入算得 W = {w_tot} J", 2),
            ],
        ),
    ]
    sol = f"（1）由人船模型 $x_船=\\dfrac{{mL}}{{m+M}}={x_boat}\\text{{ m}}$，$x_人=L-x_船={x_man}\\text{{ m}}$。（2）反冲动量守恒 $v_船=\\dfrac{{mv_人}}{{M}}={v_boat}\\text{{ m/s}}$。（3）人做功等于系统增加的总动能：$W=\\dfrac12mv_人^2+\\dfrac12Mv_船^2={w_tot}\\text{{ J}}$。"
    return mp(stem, subs, sol, tags=["科学思维", "人船模型与反冲"])


TEMPLATES = [
    # 6 remaining multi-choice (74/74 3-deep, matched to companion medium tier)
    ("SM-13", "medium", 3, 56, "multi_choice", "", _sm13_mc_3),
    ("SM-28", "medium", 3, 54, "multi_choice", "", _sm28_mc_3),
    ("SP-08", "medium", 2, 56, "multi_choice", "", _sp08_mc_3),
    ("SP-10", "medium", 3, 56, "multi_choice", "", _sp10_mc_3),
    ("SP-27", "medium", 3, 56, "multi_choice", "", _sp27_mc_3),
    ("SP-28", "medium", 3, 56, "multi_choice", "", _sp28_mc_3),
    # 9 remaining experiments (40/40 3-deep, matched to companion medium tier)
    ("JB-08", "medium", 1, 66, "experiment", "", _jb08_lab_3),
    ("JC-10", "medium", 1, 64, "experiment", "", _jc10_lab_3),
    ("JC-24", "medium", 2, 62, "experiment", "", _jc24_lab_3),
    ("JP-24", "medium", 2, 64, "experiment", "", _jp24_lab_3),
    ("JP-29", "medium", 2, 62, "experiment", "", _jp29_lab_3),
    ("SB-13", "medium", 1, 64, "experiment", "", _sb13_lab_3),
    ("SC-01", "medium", 1, 62, "experiment", "", _sc01_lab_3),
    ("SP-01", "medium", 1, 64, "experiment", "", _sp01_lab_3),
    ("SP-10", "medium", 3, 56, "experiment", "", _sp10_lab_3),
    # 8 Senior Math 3-part essays
    ("SM-02", "hard", 1, 50, "essay_multi_part", "", _sm02_essay_2),
    ("SM-06", "hard", 1, 44, "essay_multi_part", "", _sm06_essay_2),
    ("SM-08", "hard", 2, 52, "essay_multi_part", "", _sm08_essay_2),
    ("SM-10", "hard", 2, 50, "essay_multi_part", "", _sm10_essay_2),
    ("SM-13", "hard", 3, 50, "essay_multi_part", "", _sm13_essay_2),
    ("SM-30", "hard", 3, 48, "essay_multi_part", "", _sm30_essay_2),
    ("SM-38", "hard", 2, 50, "essay_multi_part", "", _sm38_essay_2),
    ("SM-40", "hard", 1, 42, "essay_multi_part", "", _sm40_essay_2),
    # 9 Senior Physics 3-part essays
    ("SP-01", "hard", 1, 52, "essay_multi_part", "", _sp01_essay_2),
    ("SP-03", "hard", 1, 50, "essay_multi_part", "", _sp03_essay_2),
    ("SP-04", "hard", 2, 52, "essay_multi_part", "", _sp04_essay_2),
    ("SP-06", "hard", 2, 52, "essay_multi_part", "", _sp06_essay_2),
    ("SP-07", "hard", 2, 50, "essay_multi_part", "", _sp07_essay_2),
    ("SP-08", "hard", 2, 48, "essay_multi_part", "", _sp08_essay_2),
    ("SP-11", "hard", 3, 46, "essay_multi_part", "", _sp11_essay_2),
    ("SP-15", "hard", 4, 52, "essay_multi_part", "", _sp15_essay_2),
    ("SP-23", "hard", 2, 50, "essay_multi_part", "", _sp23_essay_2),
]
