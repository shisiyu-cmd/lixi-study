"""初中化学 26 节点 · 中档 + 压轴模板 + 6 个核心实验多空题（Phase 2 全量覆盖）。"""

from __future__ import annotations

import random

from .common import mb, mk, mp, pair, sq


# ---------------- JC-01 原子结构、化合价与化学式 ----------------
def _jc01_m(rng: random.Random):
    name, val = rng.choice([("KMnO4", 7), ("H2SO4", 6), ("HNO3", 5), ("KClO3", 5)])
    return mk(
        f"在化合物 ${name}$ 中，中心非氧元素（Mn、S、N、Cl）的化合价为多少（正价，填数值）？",
        val,
        f"化合物中各元素正负化合价代数和为 0，氧为 -2、氢/钾为 +1，求得该元素化合价为 +${val}$。",
        [val + 1, val - 1, val + 2],
    )


def _jc01_h(rng: random.Random):
    return mk(
        "某氧化物化学式为 $R_2O_3$，其中 $R$ 元素与氧元素的质量比为 $7:3$，求 $R$ 的相对原子质量。",
        56,
        f"$\\dfrac{{2A_r}}{{3\\times16}}=\\dfrac{{7}}{{3}}$，解得 $A_r=56$（为铁元素）。",
        [27, 64, 52],
    )


# ---------------- JC-02 质量守恒与方程式配平 ----------------
def _jc02_m(rng: random.Random):
    return mk(
        "配平化学方程式：$\\underline{\\quad}\\text{Al}+\\underline{\\quad}\\text{CuSO}_4=\\underline{\\quad}\\text{Al}_2(\\text{SO}_4)_3+\\underline{\\quad}\\text{Cu}$，配平后 $\\text{Al}$ 前的化学计量数是多少？",
        2,
        "根据原子守恒配平为 2Al+3CuSO₄=Al₂(SO₄)₃+3Cu，Al 前系数为 2。",
        [1, 3, 4],
    )


def _jc02_h(rng: random.Random):
    m = rng.choice([12.25, 24.5, 49.0])
    o2 = round(m * 96 / 245, 2)
    return mk(
        f"加热 ${m:g}\\text{{ g}}$ 氯酸钾（含少量二氧化锰作催化剂）使其完全分解，理论上生成氧气多少克？（$2\\text{{KClO}}_3\\xrightarrow{{\\Delta}}2\\text{{KCl}}+3\\text{{O}}_2\\uparrow$）",
        o2,
        f"$245:96={m:g}:m(\\text{{O}}_2)$，解得 $m(\\text{{O}}_2)={o2}\\text{{ g}}$。",
        [round(o2 * 2, 2), round(o2 / 2, 2), round(m / 10, 2)],
        unit="g",
    )


# ---------------- JC-03 氧气与二氧化碳实验室制取 ----------------
def _jc03_m(rng: random.Random):
    m = rng.choice([50, 100, 200])
    co2 = round(m * 44 / 100, 1)
    co2 = int(co2) if float(co2).is_integer() else co2
    return mk(
        f"取 ${m}\\text{{ g}}$ 碳酸钙与足量稀盐酸充分反应，最多生成二氧化碳多少克？",
        co2,
        f"$\\text{{CaCO}}_3+2\\text{{HCl}}=\\text{{CaCl}}_2+\\text{{H}}_2\\text{{O}}+\\text{{CO}}_2\\uparrow$，$100:44={m}:m(\\text{{CO}}_2)$，得 ${co2}\\text{{ g}}$。",
        [co2 // 2 or 1, round(co2 * 2, 1), m // 2],
        unit="g",
    )


def _jc03_h(rng: random.Random):
    co2 = rng.choice([4.4, 8.8, 13.2])
    caco3 = round(co2 * 100 / 44, 1)
    return mk(
        f"实验室要制取 ${co2:g}\\text{{ g}}$ 二氧化碳，至少需要碳酸钙多少克（与足量稀盐酸反应）？",
        caco3,
        f"由 $\\text{{CaCO}}_3+2\\text{{HCl}}=\\text{{CaCl}}_2+\\text{{H}}_2\\text{{O}}+\\text{{CO}}_2\\uparrow$ 得 $m(\\text{{CaCO}}_3)=\\dfrac{{100}}{{44}}\\times {co2:g}={caco3:g}\\text{{ g}}$。",
        [round(caco3 / 2, 1), round(caco3 * 2, 1), co2],
        unit="g",
    )


def _jc03_exp(rng: random.Random):
    return mb(
        "实验室制取二氧化碳并探究其性质：用大理石与稀盐酸反应，收集气体后进行检验。",
        [
            sq("收集二氧化碳时不能用排水法，说明二氧化碳能____于水", "溶于水|溶解", 2, "text"),
            sq("验满方法：将燃着的木条放在集气瓶____，木条熄灭则已满", "瓶口", 2, "text"),
            sq("若用 100 g 碳酸钙与足量稀盐酸反应，最多生成 CO₂ 质量为多少克？", "44", 3, "number"),
        ],
        "CO₂ 溶于水且密度比空气大，用向上排空气法收集；验满时木条置于瓶口；100 g CaCO₃ 生成 44 g CO₂。",
        tags=["科学探究"],
    )


# ---------------- JC-04 溶解度曲线与溶质质量分数 ----------------
def _jc04_m(rng: random.Random):
    solute, water, pct = rng.choice([(20, 80, 20), (25, 75, 25), (10, 90, 10), (30, 70, 30)])
    return mk(
        f"将 ${solute}\\text{{ g}}$ 某物质完全溶解在 ${water}\\text{{ g}}$ 水中，求所得溶液中溶质的质量分数（%）。",
        pct,
        f"$\\omega=\\dfrac{{{solute}}}{{{solute}+{water}}}\\times100\\%={pct}\\%$。",
        [pct + 5, pct // 2 or 1, 100 - pct],
        unit="%",
    )


def _jc04_h(rng: random.Random):
    S, pct = rng.choice([(25, 20.0), (50, 33.3), (60, 37.5), (80, 44.4)])
    return mk(
        f"$t^\\circ\\text{{C}}$ 时，某物质的溶解度为 ${S}\\text{{ g}}$，求该温度下其饱和溶液的溶质质量分数（%，保留一位小数）。",
        pct,
        f"$\\omega=\\dfrac{{{S}}}{{100+{S}}}\\times100\\%\\approx{pct}\\%$。",
        [round(S / 100 * 100, 1), round(pct / 2, 1), round(100 - pct, 1)],
        unit="%",
    )


# ---------------- JC-05 金属活动性顺序与滤液滤渣 ----------------
def _jc05_m(rng: random.Random):
    m = rng.choice([2.8, 5.6, 11.2])
    h2 = round(m * 2 / 56, 2)
    return mk(
        f"${m:g}\\text{{ g}}$ 铁粉与足量稀盐酸充分反应，生成氢气多少克？",
        h2,
        f"$\\text{{Fe}}+2\\text{{HCl}}=\\text{{FeCl}}_2+\\text{{H}}_2\\uparrow$，$56:2={m:g}:m(\\text{{H}}_2)$，得 ${h2:g}\\text{{ g}}$。",
        [round(h2 * 2, 2), round(h2 / 2, 2), m],
        unit="g",
    )


def _jc05_h(rng: random.Random):
    return mk(
        "取铜锌合金 10 g 放入足量稀硫酸中，充分反应后生成 0.2 g 氢气，求合金中锌的质量分数（%）。",
        65.0,
        "Zn+H₂SO₄=ZnSO₄+H₂↑，生成 0.2 g H₂ 需 Zn 6.5 g，质量分数 $=6.5/10\\times100\\%=65\\%$。",
        [32.5, 35.0, 65.0],
        unit="%",
    )


# ---------------- JC-06 酸碱盐性质与复分解反应 ----------------
def _jc06_m(rng: random.Random):
    m = rng.choice([20, 40, 80])
    nacl = round(m * 58.5 / 40, 2)
    return mk(
        f"${m}\\text{{ g}}$ 氢氧化钠与足量稀盐酸恰好完全反应，生成氯化钠多少克？",
        nacl,
        f"$\\text{{NaOH}}+\\text{{HCl}}=\\text{{NaCl}}+\\text{{H}}_2\\text{{O}}$，$40:58.5={m}:m(\\text{{NaCl}})$，得 ${nacl:g}\\text{{ g}}$。",
        [round(nacl / 2, 2), round(nacl * 2, 2), m],
        unit="g",
    )


def _jc06_h(rng: random.Random):
    return mk(
        "向一定量的硫酸钠溶液中加入过量氯化钡溶液，充分反应后过滤、洗涤、干燥，得到 23.3 g 白色沉淀。求参加反应的硫酸钠质量。",
        14.2,
        "Na₂SO₄+BaCl₂=BaSO₄↓+2NaCl，BaSO₄ 233 对应 Na₂SO₄ 142，23.3 g 沉淀对应 Na₂SO₄ 14.2 g。",
        [7.1, 23.3, 28.4],
        unit="g",
    )


# ---------------- JC-07 框图推断、离子共存与除杂 ----------------
def _jc07_m(rng: random.Random):
    return mk(
        "除去 NaCl 溶液中混有的少量 Na₂CO₃，可向溶液中滴加适量____直到不再产生气泡。",
        "稀盐酸|盐酸|HCl",
        "Na₂CO₃+2HCl=2NaCl+H₂O+CO₂↑，既除去碳酸钠又不引入新杂质。",
        ["氢氧化钙", "氯化钡"],
        answer_kind="text",
    )


def _jc07_h(rng: random.Random):
    return mk(
        "粗盐提纯中，若粗盐中含有 14.2 g Na₂SO₄，完全除去它理论上需要 BaCl₂ 多少克？（Na₂SO₄+BaCl₂=BaSO₄↓+2NaCl）",
        20.8,
        "Na₂SO₄ 142 与 BaCl₂ 208 恰好按 1:1 反应，14.2 g Na₂SO₄ 对应 BaCl₂ 20.8 g。",
        [10.4, 14.2, 41.6],
        unit="g",
    )


# ---------------- JC-08 综合化学计算 ----------------
def _jc08_m(rng: random.Random):
    m = rng.choice([18, 36, 72])
    o2 = round(m * 32 / 36, 1)
    o2 = int(o2) if float(o2).is_integer() else o2
    return mk(
        f"电解 ${m}\\text{{ g}}$ 水，理论上可得到氧气多少克？",
        o2,
        f"$2\\text{{H}}_2\\text{{O}}\\xrightarrow{{\\text{{通电}}}}2\\text{{H}}_2\\uparrow+\\text{{O}}_2\\uparrow$，$36:32={m}:m(\\text{{O}}_2)$，得 ${o2}\\text{{ g}}$。",
        [round(o2 / 2, 1), round(o2 * 2, 1), m],
        unit="g",
    )


def _jc08_h(rng: random.Random):
    total, pct = rng.choice([(12.5, 80.0), (15.0, 66.7), (20.0, 50.0)])
    return mk(
        f"取石灰石样品 ${total}\\text{{ g}}$ 与足量稀盐酸充分反应（杂质不反应），共产生 4.4 g 二氧化碳，求石灰石中碳酸钙的质量分数（%，保留一位小数）。",
        pct,
        "由 CO₂ 4.4 g 得 CaCO₃ 10 g，质量分数 $=10/" + f"{total}\\times100\\%\\approx{pct}\\%$。",
        [round(pct / 2, 1), round(100 - pct, 1), total],
        unit="%",
    )


# ---------------- JC-09 物理变化/化学变化与实验基本操作 ----------------
def _jc09_m(rng: random.Random):
    return mk(
        "下列变化属于物理变化还是化学变化：水结成冰属于____。",
        "物理变化|物理",
        "水结冰只是状态改变，没有新物质生成，属于物理变化。",
        ["化学变化"],
        answer_kind="text",
    )


def _jc09_h(rng: random.Random):
    return mk(
        "给试管中的液体加热时，液体体积不能超过试管容积的多少（填最简分数）？",
        "1/3",
        "给试管中液体加热时液体体积不超过试管容积的 1/3，且试管口不能对着人。",
        ["1/2", "2/3"],
    )


# ---------------- JC-10 红磷测定空气中氧气含量 ----------------
def _jc10_m(rng: random.Random):
    air = rng.choice([100, 200, 500])
    o2 = round(air * 0.21, 1)
    o2 = int(o2) if float(o2).is_integer() else o2
    return mk(
        f"空气中氧气体积分数约为 21%，${air}\\text{{ mL}}$ 空气中约含氧气多少毫升？",
        o2,
        f"$V(\\text{{O}}_2)={air}\\times21\\%={o2}\\text{{ mL}}$。",
        [o2 // 2 or 1, round(o2 * 2, 1), air // 5],
        unit="mL",
    )


def _jc10_h(rng: random.Random):
    return mk(
        "红磷燃烧的化学方程式为 $4\\text{P}+5\\text{O}_2\\xrightarrow{\\text{点燃}}2\\text{P}_2\\text{O}_5$。若消耗红磷 31 g，需要氧气多少克？",
        40,
        "4P 质量 124，5O₂ 质量 160，$124:160=31:m(\\text{O}_2)$，得氧气 40 g。",
        [20, 32, 62],
        unit="g",
    )


def _jc10_exp(rng: random.Random):
    return mb(
        "用红磷燃烧法测定空气中氧气含量：在集气瓶中加入少量水，用弹簧夹夹紧乳胶管，点燃红磷后伸入瓶中并塞紧瓶塞。",
        [
            sq("红磷燃烧产生大量____（白烟/白雾），冷却后打开弹簧夹", "白烟", 2, "text"),
            sq("集气瓶中水的作用之一是吸收生成的五氧化二磷并____降温", "降温", 2, "text"),
            sq("若实验结果测得氧气体积分数明显小于 1/5，可能原因是红磷量____（不足/过量）", "不足", 2, "text"),
        ],
        "红磷燃烧生成 P₂O₅ 固体小颗粒形成白烟；水吸热降温并吸收白烟；红磷不足会使氧气消耗不完全导致结果偏小。",
        tags=["科学探究"],
    )


# ---------------- JC-11 制氧装置与催化特性 ----------------
def _jc11_m(rng: random.Random):
    m = rng.choice([15.8, 31.6, 63.2])
    o2 = round(m * 32 / 316, 2)
    return mk(
        f"加热 ${m:g}\\text{{ g}}$ 高锰酸钾使其完全分解，生成氧气多少克？",
        o2,
        "2KMnO₄ △ K₂MnO₄+MnO₂+O₂↑，316 份质量 KMnO₄ 生成 32 份质量 O₂，故生成 " + f"${o2:g}\\text{{ g}}$。",
        [round(o2 / 2, 2), round(o2 * 2, 2), m],
        unit="g",
    )


def _jc11_h(rng: random.Random):
    m = rng.choice([17, 34, 68])
    o2 = round(m * 32 / 68, 1)
    o2 = int(o2) if float(o2).is_integer() else o2
    return mk(
        f"${m}\\text{{ g}}$ 过氧化氢溶液（含 H₂O₂ ${m}\\text{{ g}}$）在二氧化锰催化下完全分解，生成氧气多少克？",
        o2,
        "2H₂O₂ MnO₂ 2H₂O+O₂↑，68 份 H₂O₂ 生成 32 份 O₂，故生成 " + f"${o2}\\text{{ g}}$ 氧气。",
        [round(o2 / 2, 1), round(o2 * 2, 1), m],
        unit="g",
    )


def _jc11_exp(rng: random.Random):
    return mb(
        "实验室用高锰酸钾制取氧气，实验步骤包括：检查装置气密性、装药品、固定装置、点燃酒精灯加热、用排水法收集、移出导管、熄灭酒精灯。",
        [
            sq("加热高锰酸钾时试管口要塞一团棉花，目的是防止粉末进入____", "导管", 2, "text"),
            sq("用排水法收集氧气，当集气瓶口有气泡____冒出时说明已集满", "向外", 2, "text"),
            sq("实验结束时，必须先把导管移出水面再熄灭酒精灯，防止水槽中的水____进入试管使试管炸裂", "倒吸", 2, "text"),
        ],
        "试管口棉花防止高锰酸钾粉末随气流进入导管；气泡向外冒出说明集满；先撤导管后熄灯防止倒吸。",
        tags=["科学探究"],
    )


# ---------------- JC-12 微粒性质与原子结构 ----------------
def _jc12_m(rng: random.Random):
    z = rng.choice([11, 12, 13])
    return mk(
        f"某金属原子核电荷数为 ${z}$，在化学反应中失去 1 个电子形成阳离子，该阳离子核外电子数是多少？",
        z - 1,
        f"核电荷数 = 质子数 = 核外电子数 = {z}，失去 1 个电子后核外电子数为 {z - 1}。",
        [z, z + 1, z - 2],
    )


def _jc12_h(rng: random.Random):
    p, n = rng.choice([(6, 6), (6, 7), (8, 8), (11, 12)])
    return mk(
        f"某原子的质子数为 ${p}$，中子数为 ${n}$，该原子的相对原子质量约为多少？",
        p + n,
        f"相对原子质量 $\\approx$ 质子数 + 中子数 $={p}+{n}={p + n}$。",
        [p, n, p + n + 2],
    )


# ---------------- JC-13 过滤、硬软水与电解水 ----------------
def _jc13_m(rng: random.Random):
    v = rng.choice([5, 10, 15])
    return mk(
        f"电解水实验中，与电源正极相连的试管内收集到氧气 ${v}\\text{{ mL}}$，则负极试管内理论上收集到氢气多少毫升？",
        2 * v,
        "电解水正氧负氢，氢气与氧气体积比约为 2:1，故氢气为 " + f"${2 * v}\\text{{ mL}}$。",
        [v, v // 2 or 1, 3 * v],
        unit="mL",
    )


def _jc13_h(rng: random.Random):
    return mk(
        "用肥皂水区分硬水和软水：加肥皂水振荡后，产生泡沫较少、浮渣较多的是____。",
        "硬水",
        "硬水中含较多可溶性钙、镁化合物，与肥皂水作用易产生浮渣、泡沫少。",
        ["软水"],
        answer_kind="text",
    )


# ---------------- JC-14 化学式相关计算 ----------------
def _jc14_m(rng: random.Random):
    name, mr = rng.choice([("H2O", 18), ("CO2", 44), ("NaOH", 40), ("CaCO3", 100), ("NH3", 17)])
    return mk(
        f"计算 ${name}$ 的相对分子质量。",
        mr,
        f"将化学式中各原子的相对原子质量乘以原子个数后求和，得 ${name}$ 的相对分子质量为 {mr}。",
        [mr + 2, mr - 2, mr * 2],
    )


def _jc14_h(rng: random.Random):
    return mk(
        "求硝酸铵 $\\text{NH}_4\\text{NO}_3$ 中氮元素的质量分数（%）。",
        35.0,
        "NH₄NO₃ 相对分子质量 80，含 2 个 N（共 28），氮元素质量分数 $=28/80\\times100\\%=35\\%$。",
        [17.5, 46.7, 28.0],
        unit="%",
    )


# ---------------- JC-15 质量守恒与未知化学式 ----------------
def _jc15_m(rng: random.Random):
    water = rng.choice([18, 36, 72])
    h2 = round(water * 4 / 36, 1)
    h2 = int(h2) if float(h2).is_integer() else h2
    return mk(
        f"在反应 $2\\text{{H}}_2+\\text{{O}}_2\\xrightarrow{{\\text{{点燃}}}}2\\text{{H}}_2\\text{{O}}$ 中，生成 ${water}\\text{{ g}}$ 水需要氢气多少克？",
        h2,
        f"$2\\text{{H}}_2\\sim2\\text{{H}}_2\\text{{O}}$，质量比 $4:36$，生成 {water} g 水需 H₂ " + f"${h2}\\text{{ g}}$。",
        [round(h2 / 2, 1), round(h2 * 2, 1), water],
        unit="g",
    )


def _jc15_h(rng: random.Random):
    return mk(
        "在化学反应 $2\\text{X}+\\text{O}_2\\xrightarrow{\\text{点燃}}2\\text{MgO}$ 中，根据质量守恒定律推断 X 的化学式为____。",
        "Mg",
        "反应前后 Mg、O 原子数目相等，2X 中含 2 个 Mg 原子，故 X 为 Mg。",
        ["MgO", "Mg2"],
        answer_kind="text",
    )


# ---------------- JC-16 碳单质与碳的氧化物还原 ----------------
def _jc16_m(rng: random.Random):
    c = rng.choice([1.2, 3.0, 6.0])
    cu = round(c * 128 / 12, 1)
    cu = int(cu) if float(cu).is_integer() else cu
    return mk(
        f"木炭与足量氧化铜在高温下充分反应：$\\text{{C}}+2\\text{{CuO}}\\xrightarrow{{\\text{{高温}}}}2\\text{{Cu}}+\\text{{CO}}_2\\uparrow$。若消耗碳 ${c:g}\\text{{ g}}$，生成铜多少克？",
        cu,
        f"$12:128={c:g}:m(\\text{{Cu}})$，生成铜 ${cu}\\text{{ g}}$。",
        [round(cu / 2, 1), round(cu * 2, 1), c],
        unit="g",
    )


def _jc16_h(rng: random.Random):
    cuo = rng.choice([8.0, 16.0, 20.0])
    cu = round(cuo * 64 / 80, 1)
    cu = int(cu) if float(cu).is_integer() else cu
    return mk(
        f"用足量一氧化碳还原 ${cuo:g}\\text{{ g}}$ 氧化铜（$\\text{{CO}}+\\text{{CuO}}\\xrightarrow{{\\Delta}}\\text{{Cu}}+\\text{{CO}}_2$），生成铜多少克？",
        cu,
        f"$80:64={cuo:g}:m(\\text{{Cu}})$，生成铜 ${cu:g}\\text{{ g}}$。",
        [round(cu / 2, 1), round(cu * 2, 1), cuo],
        unit="g",
    )


# ---------------- JC-17 燃烧条件、灭火原理与能源 ----------------
def _jc17_m(rng: random.Random):
    return mk(
        "燃烧需要同时满足三个条件：可燃物、与氧气（或空气）接触、温度达到可燃物的____。",
        "着火点",
        "燃烧三条件缺一不可，温度必须达到可燃物的着火点。",
        ["熔点", "沸点"],
        answer_kind="text",
    )


def _jc17_h(rng: random.Random):
    m = rng.choice([8, 16, 32])
    o2 = m * 4
    return mk(
        f"甲烷完全燃烧的化学方程式为 $\\text{{CH}}_4+2\\text{{O}}_2\\xrightarrow{{\\text{{点燃}}}}\\text{{CO}}_2+2\\text{{H}}_2\\text{{O}}$。完全燃烧 ${m}\\text{{ g}}$ 甲烷需要氧气多少克？",
        o2,
        f"$16:64={m}:m(\\text{{O}}_2)$，需要氧气 ${o2}\\text{{ g}}$。",
        [o2 // 2, o2 * 2, m * 2],
        unit="g",
    )


# ---------------- JC-18 高炉炼铁与铁生锈 ----------------
def _jc18_m(rng: random.Random):
    ore = rng.choice([80, 160, 200])
    fe = round(ore * 112 / 160, 1)
    fe = int(fe) if float(fe).is_integer() else fe
    return mk(
        f"高炉炼铁的反应为 $\\text{{Fe}}_2\\text{{O}}_3+3\\text{{CO}}\\xrightarrow{{\\text{{高温}}}}2\\text{{Fe}}+3\\text{{CO}}_2$。理论上 ${ore}\\text{{ t}}$ 氧化铁可炼出铁多少吨？",
        fe,
        f"$160:112={ore}:m(\\text{{Fe}})$，可得铁 ${fe}\\text{{ t}}$。",
        [fe // 2, fe * 2, ore],
        unit="t",
    )


def _jc18_h(rng: random.Random):
    return mk(
        "铁制品在潮湿空气中生锈，是铁同时与氧气和____发生缓慢氧化的结果。",
        "水|水蒸气",
        "铁生锈是铁与氧气、水共同作用的结果，三者缺一不可。",
        ["二氧化碳", "氮气"],
        answer_kind="text",
    )


# ---------------- JC-19 饱和溶液与结晶除杂 ----------------
def _jc19_m(rng: random.Random):
    S, pct = rng.choice([(20, 16.7), (25, 20.0), (40, 28.6), (50, 33.3)])
    return mk(
        f"$t^\\circ\\text{{C}}$ 时某物质的溶解度为 ${S}\\text{{ g}}$，则该温度下其饱和溶液的溶质质量分数为多少（%，保留一位小数）？",
        pct,
        f"$\\omega=\\dfrac{{{S}}}{{100+{S}}}\\times100\\%\\approx{pct}\\%$。",
        [S, round(pct / 2, 1), round(100 - pct, 1)],
        unit="%",
    )


def _jc19_h(rng: random.Random):
    S = rng.choice([30, 40, 50])
    return mk(
        f"$t^\\circ\\text{{C}}$ 时某物质的溶解度为 ${S}\\text{{ g}}$，在该温度下将 60 g 该物质加入 100 g 水中，充分搅拌后所得溶液的质量是多少克？",
        100 + S,
        f"60 g > {S} g，固体不能完全溶解，所得饱和溶液质量 $=100+{S}={100 + S}\\text{{ g}}$。",
        [160, 100 + S // 2, 140],
        unit="g",
    )


# ---------------- JC-20 溶液配制与误差分析 ----------------
def _jc20_m(rng: random.Random):
    total = rng.choice([50, 100, 150, 200])
    pct = rng.choice([10, 20])
    mass = total * pct // 100
    return mk(
        f"配制 ${total}\\text{{ g}}$ 溶质质量分数为 ${pct}\\%$ 的氯化钠溶液，需要氯化钠多少克？",
        mass,
        f"$m(\\text{{NaCl}})={total}\\times{pct}\\%={mass}\\text{{ g}}$。",
        [mass * 2, total - mass, mass // 2 or 1],
        unit="g",
    )


def _jc20_h(rng: random.Random):
    m, p1, p2, ans = rng.choice([(50, 20, 10, 50), (100, 20, 10, 100), (100, 10, 5, 100), (50, 20, 5, 150)])
    return mk(
        f"将 ${m}\\text{{ g}}$ 溶质质量分数为 ${p1}\\%$ 的溶液稀释为 ${p2}\\%$ 的溶液，需要加水多少克？",
        ans,
        f"稀释前后溶质不变：${m}\\times{p1}\\%=({m}+x)\\times{p2}\\%$，解得需加水 $x={ans}\\text{{ g}}$。",
        [ans // 2, ans * 2, m],
        unit="g",
    )


def _jc20_exp(rng: random.Random):
    return mb(
        "配制 60 g 溶质质量分数为 10% 的氯化钠溶液：步骤为计算、称量、量取、溶解、装瓶贴签。",
        [
            sq("需要氯化钠的质量为多少？(g)", "6", 2, "number"),
            sq("需要水的体积约为多少？(mL，水的密度 1 g/mL)", "54", 2, "number"),
            sq("量取水时若仰视量筒读数，会导致所配溶液溶质质量分数偏____（大/小）", "小", 3, "text"),
        ],
        "NaCl=60×10%=6 g；水 60-6=54 g，即 54 mL；仰视读数时实际量取水偏多，溶质质量分数偏小。",
        tags=["科学探究"],
    )


# ---------------- JC-21 酸碱指示剂与 pH ----------------
def _jc21_m(rng: random.Random):
    return mk(
        "某溶液 pH=3，呈酸性，向其中滴入紫色石蕊试液后溶液显____色。",
        "红",
        "pH<7 显酸性，酸性溶液使紫色石蕊变红。",
        ["蓝", "无"],
        answer_kind="text",
    )


def _jc21_h(rng: random.Random):
    return mk(
        "向 100 g 溶质质量分数为 98% 的浓硫酸中加水，配制成溶质质量分数为 20% 的稀硫酸，需要加水多少克？",
        390,
        "溶质质量 =100×98%=98 g，稀释后溶液总质量 =98÷20%=490 g，需加水 490-100=390 g。",
        [195, 490, 98],
        unit="g",
    )


# ---------------- JC-22 酸碱中和反应与 pH 曲线 ----------------
def _jc22_m(rng: random.Random):
    return mk(
        "向 40 g 溶质质量分数为 20% 的氢氧化钠溶液中加入稀盐酸至恰好完全反应，消耗 HCl 多少克？（NaOH+HCl=NaCl+H₂O）",
        7.3,
        "NaOH 质量 =40×20%=8 g；40 份 NaOH 消耗 36.5 份 HCl，8 g NaOH 消耗 HCl 7.3 g。",
        [3.65, 14.6, 8.0],
        unit="g",
    )


def _jc22_h(rng: random.Random):
    return mk(
        "向稀盐酸中逐滴加入氢氧化钠溶液，溶液的 pH 逐渐增大。当两者恰好完全中和时，溶液的 pH 等于多少？",
        7,
        "强酸强碱恰好中和生成 NaCl 和水，NaCl 溶液呈中性，常温下 pH=7。",
        [3, 10, 5],
    )


def _jc22_exp(rng: random.Random):
    return mb(
        "酸碱中和反应实验：在烧杯中加入 10 mL 稀盐酸，滴加 2 滴酚酞试液，再用胶头滴管逐滴滴加氢氧化钠溶液并不断搅拌。",
        [
            sq("滴加酚酞后溶液呈____色（无/红），说明稀盐酸不能使酚酞变色", "无", 2, "text"),
            sq("当溶液颜色恰好由无色变为粉红色且半分钟不褪色时，说明恰好完全中和，此时溶液 pH____7（>、< 或 =）", ">", 2, "text"),
            sq("从微观角度看，中和反应的实质是 H⁺ 与 OH⁻ 结合生成____分子", "H2O|水", 3, "text"),
        ],
        "酚酞在酸性中无色；NaOH 稍过量时酚酞变红，pH>7；中和反应实质 H⁺+OH⁻=H₂O。",
        tags=["科学探究"],
    )


# ---------------- JC-23 常见盐的性质与化肥 ----------------
def _jc23_m(rng: random.Random):
    m = rng.choice([5.3, 10.6, 21.2])
    co2 = round(m * 44 / 106, 2)
    return mk(
        f"足量稀盐酸与 ${m:g}\\text{{ g}}$ 碳酸钠充分反应，生成二氧化碳多少克？（Na₂CO₃+2HCl=2NaCl+H₂O+CO₂↑）",
        co2,
        f"106 份 Na₂CO₃ 生成 44 份 CO₂，${m:g}\\text{{ g}}$ Na₂CO₃ 生成 ${co2:g}\\text{{ g}}$ CO₂。",
        [round(co2 / 2, 2), round(co2 * 2, 2), m],
        unit="g",
    )


def _jc23_h(rng: random.Random):
    return mk(
        "求硝酸铵 $\\text{NH}_4\\text{NO}_3$ 中氮元素的质量分数（%）。",
        35.0,
        "相对分子质量 80，含氮 28，氮的质量分数 $=28/80\\times100\\%=35\\%$。",
        [17.5, 46.7, 28.0],
        unit="%",
    )


def _jc23_essay_2(rng: random.Random):
    k = rng.choice([1, 2, 3])
    m_a = round(10.6 * k, 1)
    m_b = round(8.4 * k, 1)
    m_co2 = round(4.4 * k, 1)
    hcl_a = round(7.3 * k, 2)
    hcl_b = round(3.65 * k, 2)
    stem = (
        "农技站检测两包失去标签的白色化肥样品（分别为 $\\text{NH}_4\\text{Cl}$ 与 $\\text{K}_2\\text{SO}_4$），"
        f"同时比较甲（纯 $\\text{{Na}}_2\\text{{CO}}_3$，质量 ${m_a:g}\\text{{ g}}$）与乙（纯 $\\text{{NaHCO}}_3$，质量 ${m_b:g}\\text{{ g}}$）"
        "与足量稀盐酸反应的性质。（相对原子质量：H—1，C—12，N—14，O—16，Na—23，Cl—35.5，K—39，S—32）"
    )
    subs = [
        sq(
            "写出鉴别 $\\text{NH}_4\\text{Cl}$ 与 $\\text{K}_2\\text{SO}_4$ 的一种化学实验方法、现象及结论，并指明它们所属的化肥类别。",
            "分别取样加熟石灰研磨（或加 NaOH 溶液微热），产生有刺激性气味气体的是 NH₄Cl，无明显现象的是 K₂SO₄（或加 BaCl₂ 溶液产生白色沉淀的是 K₂SO₄）；NH₄Cl 为氮肥，K₂SO₄ 为钾肥。",
            3,
            "text",
            rubric=[
                ("给出正确鉴别试剂与操作", 1),
                ("现象与结论一一对应准确", 1),
                ("准确判断 NH₄Cl 为氮肥、K₂SO₄ 为钾肥", 1),
            ],
        ),
        sq(
            f"分别向 ${m_a:g}\\text{{ g}}$ 纯 $\\text{{Na}}_2\\text{{CO}}_3$ 与 ${m_b:g}\\text{{ g}}$ 纯 $\\text{{NaHCO}}_3$ 中加入足量稀盐酸至完全反应，求两份样品各自生成 $\\text{{CO}}_2$ 的质量以及各自消耗 $\\text{{HCl}}$ 溶质的质量。",
            f"两份样品均生成 CO₂ {m_co2:g} g；Na₂CO₃ 消耗 HCl {hcl_a:g} g，NaHCO₃ 消耗 HCl {hcl_b:g} g。",
            4,
            "text",
            rubric=[
                ("正确写出两个反应的化学方程式", 1),
                (f"求得两份样品均生成 CO₂ {m_co2:g} g", 1),
                (f"求得 Na₂CO₃ 消耗 HCl {hcl_a:g} g", 1),
                (f"求得 NaHCO₃ 消耗 HCl {hcl_b:g} g", 1),
            ],
        ),
        sq(
            "① 若改取等质量的纯 $\\text{Na}_2\\text{CO}_3$ 与纯 $\\text{NaHCO}_3$ 分别与足量稀盐酸反应，哪一种产生的 $\\text{CO}_2$ 更多？结合第（2）问数据说明理由；② 有农户想把 $\\text{NH}_4\\text{Cl}$ 与草木灰（主要成分 $\\text{K}_2\\text{CO}_3$，水溶液呈碱性）混合施用以同时补充氮、钾元素，该做法是否合理？请说明依据并给出改进建议。",
            "① 等质量时 NaHCO₃ 产生的 CO₂ 更多（生成等量 CO₂ 所需 NaHCO₃ 质量更小，84 < 106）；② 不合理，草木灰呈碱性，与铵态氮肥 NH₄Cl 混合会放出氨气（NH₃）降低肥效，应分时分开施用或改用尿素等非铵态氮肥。",
            5,
            "text",
            rubric=[
                ("判断等质量时 NaHCO₃ 产生 CO₂ 更多并结合相对分子质量或第(2)问数据说明", 2),
                ("指出混施不合理及草木灰与铵态氮肥反应放出 NH₃ 导致氮元素流失", 2),
                ("提出可行改进建议（分开分时施用或改用尿素等）", 1),
            ],
        ),
    ]
    sol = (
        "（1）铵盐与碱反应放出有刺激性气味的氨气（使湿润红色石蕊试纸变蓝），故取样加熟石灰研磨（或加 NaOH 溶液加热），有刺激性气味气体的是 NH₄Cl（氮肥），无明显现象的是 K₂SO₄（钾肥）；也可用 BaCl₂ 溶液检验 SO₄²⁻ 白色沉淀区分。"
        f"（2）由 $\\text{{Na}}_2\\text{{CO}}_3+2\\text{{HCl}}=2\\text{{NaCl}}+\\text{{H}}_2\\text{{O}}+\\text{{CO}}_2\\uparrow$（106∶73∶44）得 ${m_a:g}\\text{{ g}}$ $\\text{{Na}}_2\\text{{CO}}_3$ 消耗 HCl ${hcl_a:g}\\text{{ g}}$、生成 $\\text{{CO}}_2$ ${m_co2:g}\\text{{ g}}$；"
        f"由 $\\text{{NaHCO}}_3+\\text{{HCl}}=\\text{{NaCl}}+\\text{{H}}_2\\text{{O}}+\\text{{CO}}_2\\uparrow$（84∶36.5∶44）得 ${m_b:g}\\text{{ g}}$ $\\text{{NaHCO}}_3$ 消耗 HCl ${hcl_b:g}\\text{{ g}}$、同样生成 $\\text{{CO}}_2$ ${m_co2:g}\\text{{ g}}$。"
        f"（3）① 由（2）知，生成等量 ${m_co2:g}\\text{{ g}}$ $\\text{{CO}}_2$ 仅需 ${m_b:g}\\text{{ g}}$ $\\text{{NaHCO}}_3$，少于所需的 ${m_a:g}\\text{{ g}}$ $\\text{{Na}}_2\\text{{CO}}_3$（相对式量 $84<106$），因此足量稀盐酸条件下等质量的 $\\text{{NaHCO}}_3$ 产 $\\text{{CO}}_2$ 更多；"
        "② 不合理。草木灰主要成分 $\\text{K}_2\\text{CO}_3$ 溶液显碱性，与铵态氮肥 $\\text{NH}_4\\text{Cl}$ 混用会发生反应放出 $\\text{NH}_3$，造成氮肥失效；应将二者错开时间分开施用，或用尿素代替铵态氮肥。"
    )
    return mp(stem, subs, sol, tags=["科学探究", "证据推理"])


# ---------------- JC-24 粗盐提纯与除杂顺序 ----------------
def _jc24_m(rng: random.Random):
    return mk(
        "要除去粗盐中不溶性的泥沙，粗盐提纯的主要步骤为：溶解、____、蒸发结晶。",
        "过滤",
        "粗盐提纯：溶解→过滤（除去泥沙）→蒸发结晶。",
        ["降温结晶", "蒸馏"],
        answer_kind="text",
    )


def _jc24_h(rng: random.Random):
    return mk(
        "除去粗盐可溶性杂质（含 Ca²⁺、Mg²⁺、SO₄²⁻）时，加入的 BaCl₂ 溶液必须在 Na₂CO₃ 溶液之____加入（前/后），以保证过量的 Ba²⁺ 能被除去。",
        "前",
        "BaCl₂ 需在 Na₂CO₃ 之前加入，使过量 Ba²⁺ 和 Ca²⁺ 都被随后过量的 Na₂CO₃ 除去，过滤后再加适量盐酸。",
        ["后"],
        answer_kind="text",
    )


def _jc24_exp(rng: random.Random):
    return mb(
        "粗盐提纯中过滤操作的要点：“一贴、二低、三靠”。若过滤后发现滤液仍然浑浊，分析可能原因。",
        [
            sq("滤纸边缘应低于漏斗边缘，液面应低于滤纸边缘，这体现了“二____”的要求", "低", 2, "text"),
            sq("若过滤后滤液仍浑浊，可能原因是滤纸____（破损/太厚）", "破损", 2, "text"),
            sq("蒸发结晶时应不断搅拌，当蒸发皿中出现较多固体时停止加热，利用余热将剩余水分____", "蒸干", 2, "text"),
        ],
        "过滤时滤纸紧贴漏斗内壁、液面和滤纸边缘均低于相应边缘；滤液浑浊多因滤纸破损或液面高于滤纸边缘；蒸发时出现较多固体停止加热。",
        tags=["科学探究"],
    )


# ---------------- JC-25 营养素、微量元素与合成材料 ----------------
def _jc25_m(rng: random.Random):
    return mk(
        "维生素 C 的化学式为 $\\text{C}_6\\text{H}_8\\text{O}_6$，求它的相对分子质量。",
        176,
        "相对分子质量 $=12\\times6+1\\times8+16\\times6=72+8+96=176$。",
        [172, 180, 88],
    )


def _jc25_h(rng: random.Random):
    return mk(
        "人体缺少____元素会引起贫血，缺乏维生素 C 会引起坏血病。（填元素名称）",
        "铁|铁元素",
        "铁是血红蛋白的重要组成元素，缺铁易患缺铁性贫血。",
        ["钙", "锌"],
        answer_kind="text",
    )


# ---------------- JC-26 水质检测、净水与海洋资源 ----------------
def _jc26_m(rng: random.Random):
    return mk(
        "自来水厂净水过程中，活性炭层的主要作用是____（填“吸附”“消毒”或“过滤”）。",
        "吸附",
        "活性炭具有疏松多孔结构，能吸附水中的色素和异味。",
        ["消毒", "过滤"],
        answer_kind="text",
    )


def _jc26_h(rng: random.Random):
    return mk(
        "取 1000 g 海水，测得其中含氯化钠 35 g，求该海水中氯化钠的质量分数（%）。",
        3.5,
        f"$\\omega=\\dfrac{{35}}{{1000}}\\times100\\%={3.5}\\%$。",
        [35, 0.35, 7],
        unit="%",
    )


# ---------------- 注册表 ----------------
TEMPLATES = []
TEMPLATES += pair("JC-01", _jc01_m, _jc01_h, 1)
TEMPLATES += pair("JC-02", _jc02_m, _jc02_h, 1, h_unit="g")
TEMPLATES += pair("JC-03", _jc03_m, _jc03_h, 1, m_unit="g", h_unit="g")
TEMPLATES += pair("JC-04", _jc04_m, _jc04_h, 1, m_unit="%", h_unit="%")
TEMPLATES += pair("JC-05", _jc05_m, _jc05_h, 1, m_unit="g", h_unit="%")
TEMPLATES += pair("JC-06", _jc06_m, _jc06_h, 2, m_unit="g", h_unit="g")
TEMPLATES += pair("JC-07", _jc07_m, _jc07_h, 2, m_style="text", h_unit="g")
TEMPLATES += pair("JC-08", _jc08_m, _jc08_h, 2, m_unit="g", h_unit="%")
TEMPLATES += pair("JC-09", _jc09_m, _jc09_h, 1, m_style="text")
TEMPLATES += pair("JC-12", _jc12_m, _jc12_h, 1)
TEMPLATES += pair("JC-10", _jc10_m, _jc10_h, 1, m_unit="mL", h_unit="g")
TEMPLATES += pair("JC-11", _jc11_m, _jc11_h, 1, m_unit="g", h_unit="g")
TEMPLATES += pair("JC-13", _jc13_m, _jc13_h, 1, m_unit="mL", h_style="text")
TEMPLATES += pair("JC-14", _jc14_m, _jc14_h, 2, h_unit="%")
TEMPLATES += pair("JC-15", _jc15_m, _jc15_h, 1, m_unit="g", h_style="text")
TEMPLATES += pair("JC-16", _jc16_m, _jc16_h, 2, m_unit="g", h_unit="g")
TEMPLATES += pair("JC-17", _jc17_m, _jc17_h, 1, m_style="text", h_unit="g")
TEMPLATES += pair("JC-18", _jc18_m, _jc18_h, 2, m_unit="t", h_style="text")
TEMPLATES += pair("JC-19", _jc19_m, _jc19_h, 2, m_unit="%", h_unit="g")
TEMPLATES += pair("JC-20", _jc20_m, _jc20_h, 2, m_unit="g", h_unit="g")
TEMPLATES += pair("JC-21", _jc21_m, _jc21_h, 2, m_style="text", h_unit="g")
TEMPLATES += pair("JC-22", _jc22_m, _jc22_h, 2, m_unit="g")
TEMPLATES += pair("JC-23", _jc23_m, _jc23_h, 2, m_unit="g", h_unit="%")
TEMPLATES += pair("JC-24", _jc24_m, _jc24_h, 2, m_style="text", h_style="text")
TEMPLATES += pair("JC-25", _jc25_m, _jc25_h, 2, h_style="text")
TEMPLATES += pair("JC-26", _jc26_m, _jc26_h, 2, m_style="text", h_unit="%")

_EXP = [
    ("JC-03", _jc03_exp), ("JC-10", _jc10_exp), ("JC-11", _jc11_exp),
    ("JC-20", _jc20_exp), ("JC-22", _jc22_exp), ("JC-24", _jc24_exp),
]
for _code, _fn in _EXP:
    TEMPLATES.append((_code, "medium", 1, 60, "experiment", "", _fn))
TEMPLATES.append(("JC-23", "hard", 2, 42, "essay_multi_part", "", _jc23_essay_2))