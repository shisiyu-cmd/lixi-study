"""高中化学 30 节点 · 中档 + 压轴模板 + 5 个核心实验多空题（Phase 2 全量覆盖）。"""

from __future__ import annotations

import random

from .common import mb, mk, pair, sq


# ---------------- SC-01 物质的量、NA 与溶液配制 ----------------
def _sc01_m(rng: random.Random):
    m = rng.choice([2.8, 5.6, 11.2])
    ans = round(m / 56, 3)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"${m:g}\\text{{ g}}$ 铁（摩尔质量 $56\\text{{ g/mol}}$）的物质的量是多少 mol？",
        ans,
        f"$n=\\dfrac{{m}}{{M}}=\\dfrac{{{m:g}}}{{56}}={ans}\\text{{ mol}}$。",
        [round(ans * 2, 3), round(ans / 2, 3), m],
        unit="mol",
    )


def _sc01_h(rng: random.Random):
    n = rng.choice([0.5, 1.0, 2.0])
    m = round(n * 58.5, 2)
    m = int(m) if float(m).is_integer() else m
    return mk(
        f"将 ${m:g}\\text{{ g}}$ 氯化钠（$M=58.5\\text{{ g/mol}}$）溶于水配成 $1\\text{{ L}}$ 溶液，求所得溶液的物质的量浓度。",
        n,
        f"$n(\\text{{NaCl}})=\\dfrac{{{m:g}}}{{58.5}}={n}\\text{{ mol}}$，$c=\\dfrac{{n}}{{V}}={n}\\text{{ mol/L}}$。",
        [round(n * 2, 2), round(n / 2, 2), 58.5],
        unit="mol/L",
    )


def _sc01_exp(rng: random.Random):
    return mb(
        "配制 100 mL 1.00 mol/L NaCl 溶液（NaCl 摩尔质量 58.5 g/mol）：用托盘天平称量、烧杯中溶解、冷却后转移、洗涤并定容。",
        [
            sq("需要称取 NaCl 的质量为多少？(g)", "5.85", 3, "number"),
            sq("转移溶液后，必须用蒸馏水洗涤烧杯和玻璃棒 2~3 次，并将洗涤液也注入容量瓶，否则所配浓度偏____（低/高）", "低", 2, "text"),
            sq("定容时俯视刻度线，会导致所配溶液浓度偏____（高/低）", "高", 2, "text"),
        ],
        "m=1.00×0.100×58.5=5.85 g；未洗涤溶质损失浓度偏低；俯视定容加水少浓度偏高。",
        tags=["科学探究"],
    )


# ---------------- SC-02 离子方程式与离子共存 ----------------
def _sc02_m(rng: random.Random):
    return mk(
        "向 FeCl₃ 溶液中加入足量铁粉充分反应（Fe+2Fe³⁺=3Fe²⁺），溶液颜色由黄色变为____色。",
        "浅绿|浅绿色",
        "Fe³⁺ 被还原为 Fe²⁺，FeCl₃ 溶液黄色变为 FeCl₂ 溶液浅绿色。",
        ["蓝", "无"],
        answer_kind="text",
    )


def _sc02_h(rng: random.Random):
    n = rng.choice([0.1, 0.2, 0.3])
    ans = round(n * 1.5, 2)
    return mk(
        f"向含 ${n}\\text{{ mol}}$ Fe³⁺ 的溶液中加入足量铁粉，充分反应后生成 Fe²⁺ 的物质的量是多少 mol？（Fe+2Fe³⁺=3Fe²⁺）",
        ans,
        f"由 $2\\text{{Fe}}^{{3+}}\\sim 3\\text{{Fe}}^{{2+}}$ 得 $n(\\text{{Fe}}^{{2+}})=\\dfrac{{3}}{{2}}\\times {n}={ans}\\text{{ mol}}$。",
        [n, round(n * 2, 2), round(n / 2, 2)],
        unit="mol",
    )


# ---------------- SC-03 氧化还原配平与电子守恒 ----------------
def _sc03_m(rng: random.Random):
    n = rng.choice([1, 2, 3])
    return mk(
        f"铜与浓硫酸加热反应：$\\text{{Cu}}+2\\text{{H}}_2\\text{{SO}}_4(\\text{{浓}})\\xrightarrow{{\\Delta}}\\text{{CuSO}}_4+\\text{{SO}}_2\\uparrow+2\\text{{H}}_2\\text{{O}}$。${n}\\text{{ mol}}$ Cu 完全反应转移电子的物质的量是多少 mol？",
        2 * n,
        f"Cu 由 0 价升到 +2 价，1 mol Cu 转移 2 mol e⁻，故 ${n}\\text{{ mol}}$ Cu 转移 ${2 * n}\\text{{ mol}}$ e⁻。",
        [n, 4 * n, 2 * n + 1],
        unit="mol",
    )


def _sc03_h(rng: random.Random):
    n = rng.choice([0.04, 0.08, 0.1])
    ans = round(n * 2.5, 3)
    return mk(
        f"用酸性 KMnO₄ 溶液氧化浓盐酸制备 Cl₂：$2\\text{{KMnO}}_4+16\\text{{HCl}}(\\text{{浓}})=2\\text{{KCl}}+2\\text{{MnCl}}_2+5\\text{{Cl}}_2\\uparrow+8\\text{{H}}_2\\text{{O}}$。若消耗 ${n}\\text{{ mol}}$ KMnO₄，生成 Cl₂ 的物质的量是多少 mol？",
        ans,
        f"$2\\text{{KMnO}}_4\\sim 5\\text{{Cl}}_2$，$n(\\text{{Cl}}_2)=\\dfrac{{5}}{{2}}\\times {n}={ans}\\text{{ mol}}$。",
        [n, round(n * 2, 3), round(n * 5, 3)],
        unit="mol",
    )


# ---------------- SC-04 钠、铝、铁、氯、硫、氮、硅元素转化 ----------------
def _sc04_m(rng: random.Random):
    m = rng.choice([2.3, 4.6, 9.2])
    ans = round(m / 23 / 2, 3)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"${m:g}\\text{{ g}}$ 钠投入足量水中充分反应（2Na+2H₂O=2NaOH+H₂↑），生成 H₂ 的物质的量是多少 mol？",
        ans,
        f"$n(\\text{{Na}})=\\dfrac{{{m:g}}}{{23}}={round(m / 23, 3)}\\text{{ mol}}$，由 $2\\text{{Na}}\\sim\\text{{H}}_2$ 得 $n(\\text{{H}}_2)={ans}\\text{{ mol}}$。",
        [round(ans * 2, 3), round(ans / 2, 3), round(m / 23, 3)],
        unit="mol",
    )


def _sc04_h(rng: random.Random):
    v = rng.choice([2.24, 4.48, 11.2])
    ans = round(v / 22.4 * 28, 1)
    return mk(
        f"将标准状况下 ${v}\\text{{ L}}$ CO₂ 通过足量 Na₂O₂ 固体（2Na₂O₂+2CO₂=2Na₂CO₃+O₂），固体增重多少克？（每 1 mol CO₂ 反应固体增重相当于 1 mol CO 的质量 28 g）",
        ans,
        f"$n(\\text{{CO}}_2)=\\dfrac{{{v}}}{{22.4}}={round(v / 22.4, 3)}\\text{{ mol}}$，增重 $={round(v / 22.4, 3)}\\times28={ans}\\text{{ g}}$。",
        [round(ans / 2, 1), round(ans * 2, 1), v],
        unit="g",
    )


# ---------------- SC-05 元素周期律与化学键 ----------------
def _sc05_m(rng: random.Random):
    return mk(
        "某短周期主族元素的原子，K 层有 2 个电子，L 层电子数比 K 层多 4 个，该元素的原子序数是多少？",
        8,
        "K 层 2 个电子，L 层 2+4=6 个电子，核外电子总数 2+6=8，原子序数 =8（氧元素）。",
        [6, 12, 14],
    )


def _sc05_h(rng: random.Random):
    return mk(
        "二氧化硅晶体中每个 Si 原子与 4 个 O 原子形成 4 个 Si—O 共价键，则 1 mol SiO₂ 中含有 Si—O 共价键的数目为多少 NA？",
        4,
        "每个 Si 形成 4 条 Si—O 键，且每条键只属于一个 Si，故 1 mol SiO₂ 含 4 mol Si—O 键，即 4NA。",
        [2, 1, 8],
    )


# ---------------- SC-06 盖斯定律与化学平衡常数 ----------------
def _sc06_m(rng: random.Random):
    return mk(
        "已知：①C(s)+O₂(g)=CO₂(g) ΔH₁=-393.5 kJ/mol；②CO(g)+½O₂(g)=CO₂(g) ΔH₂=-283.0 kJ/mol。求反应 C(s)+½O₂(g)=CO(g) 的 ΔH。",
        -110.5,
        "由盖斯定律 ①-② 得目标反应：ΔH=ΔH₁-ΔH₂=-393.5-(-283.0)=-110.5 kJ/mol。",
        [110.5, -676.5, -283.0],
        unit="kJ/mol",
    )


def _sc06_h(rng: random.Random):
    return mk(
        "一定温度下，在容积为 1 L 的密闭容器中发生反应 N₂+3H₂⇌2NH₃，平衡时 c(N₂)=0.5 mol/L、c(H₂)=0.5 mol/L、c(NH₃)=1.0 mol/L，求该温度下的平衡常数 K。",
        16,
        "$K=\\dfrac{c^2(\\text{NH}_3)}{c(\\text{N}_2)\\cdot c^3(\\text{H}_2)}=\\dfrac{1.0^2}{0.5\\times0.5^3}=16$。",
        [8, 4, 32],
    )


# ---------------- SC-07 电离、水解与沉淀溶解平衡 ----------------
def _sc07_m(rng: random.Random):
    return mk(
        "常温下，0.1 mol/L 某弱酸 HA 溶液的 pH=3，求 HA 的电离常数 Ka（以 10⁻⁵ 为单位）。",
        1,
        "c(H⁺)=1×10⁻³ mol/L，Ka≈c²(H⁺)/c(HA)=(1×10⁻³)²/0.1=1×10⁻⁵。",
        [2, 10, 0.1],
    )


def _sc07_h(rng: random.Random):
    return mk(
        "常温下，pH=9 的 CH₃COONa 溶液中由水电离出的 c(OH⁻) 是多少（以 10⁻⁵ mol/L 为单位）？",
        1,
        "CH₃COO⁻ 水解促进水的电离，溶液中的 OH⁻ 全部来自水的电离：pOH=5，c(OH⁻)=1×10⁻⁵ mol/L。",
        [9, 0.1, 10],
    )


# ---------------- SC-08 原电池与电解池 ----------------
def _sc08_m(rng: random.Random):
    n = rng.choice([0.1, 0.2, 0.3])
    return mk(
        f"用惰性电极电解 CuSO₄ 溶液，阴极析出 ${n}\\text{{ mol}}$ 铜，电路中转移电子的物质的量是多少 mol？",
        round(2 * n, 2),
        "Cu²⁺+2e⁻=Cu，1 mol Cu 对应 2 mol e⁻，故转移电子 " + f"${round(2 * n, 2)}\\text{{ mol}}$。",
        [n, round(4 * n, 2), round(n / 2, 2)],
        unit="mol",
    )


def _sc08_h(rng: random.Random):
    e = rng.choice([0.02, 0.04, 0.06])
    cu_mass = round(e / 2 * 64, 2)
    return mk(
        f"用惰性电极电解足量 CuSO₄ 溶液，当电路中通过 ${e}\\text{{ mol}}$ 电子时，阴极析出铜的质量是多少克？",
        cu_mass,
        f"Cu²⁺+2e⁻=Cu，$n(\\text{{Cu}})=\\dfrac{{{e}}}{{2}}={round(e / 2, 3)}\\text{{ mol}}$，$m=64\\times{round(e / 2, 3)}={cu_mass}\\text{{ g}}$。",
        [round(cu_mass / 2, 2), round(cu_mass * 2, 2), e],
        unit="g",
    )


# ---------------- SC-09 官能团与同分异构体 ----------------
def _sc09_m(rng: random.Random):
    return mk(
        "分子式为 C₄H₁₀ 的烷烃有多少种同分异构体（不考虑立体异构）？",
        2,
        "C₄H₁₀ 有正丁烷和异丁烷两种同分异构体。",
        [1, 3, 4],
    )


def _sc09_h(rng: random.Random):
    return mk(
        "分子式为 C₃H₈O 的有机物（醇或醚）有多少种同分异构体（不考虑立体异构）？",
        3,
        "C₃H₈O 有 1-丙醇、2-丙醇和甲乙醚共 3 种同分异构体。",
        [2, 4, 5],
    )


# ---------------- SC-10 化工流程与滴定计算 ----------------
def _sc10_m(rng: random.Random):
    ore = rng.choice([100, 150, 200, 250])
    pct = rng.choice([60, 70, 80, 90])
    yield_t = ore * pct // 500  # 20% metal content, then apply the recovery percentage.
    return mk(
        f"处理 ${ore}\\text{{ t}}$ 含金属 M 20% 的矿石，最终得到纯金属 ${yield_t}\\text{{ t}}$，求金属 M 的回收率（%）。",
        pct,
        f"矿石中含 M ${ore}\\times20\\%={ore * 0.2:g}\\text{{ t}}$，回收率 $=\\dfrac{{{yield_t}}}{{{ore * 0.2:g}}}\\times100\\%={pct}\\%$。",
        [pct / 5, 100 - pct, pct + 5],
        unit="%",
    )


def _sc10_h(rng: random.Random):
    c, v = rng.choice([(0.1000, 20.00), (0.1000, 25.00), (0.2000, 20.00)])
    ans = round(c * v / 25.00, 4)
    return mk(
        f"取 25.00 mL 待测盐酸，用 ${c}\\text{{ mol/L}}$ NaOH 标准溶液滴定至终点，消耗 NaOH 溶液 ${v:g}\\text{{ mL}}$，求待测盐酸的物质的量浓度（mol/L）。",
        ans,
        f"$c(\\text{{HCl}})=\\dfrac{{c(\\text{{NaOH}})\\cdot V(\\text{{NaOH}})}}{{V(\\text{{HCl}})}}=\\dfrac{{{c}\\times {v:g}}}{{25.00}}={ans}\\text{{ mol/L}}$。",
        [round(ans * 2, 4), round(ans / 2, 4), c],
        unit="mol/L",
    )


# ---------------- SC-11 物质分类与胶体 ----------------
def _sc11_m(rng: random.Random):
    return mk(
        "胶体区别于溶液的本质特征是分散质粒子直径在 1~100 nm 之间。胶体分散质粒子直径的最大值是多少 nm？",
        100,
        "胶体粒子直径介于 1~100 nm 之间，最大值为 100 nm。",
        [1, 10, 1000],
        unit="nm",
    )


def _sc11_h(rng: random.Random):
    return mk(
        "鉴别 Fe(OH)₃ 胶体与 FeCl₃ 溶液，可利用丁达尔效应：用一束光照射时，胶体中会出现一条光亮的“通路”。这种效应称为____效应。",
        "丁达尔",
        "胶体粒子对光的散射作用形成丁达尔效应，溶液无此现象。",
        ["布朗", "渗析"],
        answer_kind="text",
    )


# ---------------- SC-12 钠及其化合物 ----------------
def _sc12_m(rng: random.Random):
    m = rng.choice([2.3, 4.6, 9.2])
    ans = round(m / 23 / 2, 3)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"${m:g}\\text{{ g}}$ 钠在空气中加热完全反应生成 Na₂O₂（2Na+O₂ $\\xrightarrow{{\\Delta}}$ Na₂O₂），生成 Na₂O₂ 的物质的量是多少 mol？",
        ans,
        f"$n(\\text{{Na}})={round(m / 23, 3)}\\text{{ mol}}$，由 $2\\text{{Na}}\\sim\\text{{Na}}_2\\text{{O}}_2$ 得 $n(\\text{{Na}}_2\\text{{O}}_2)={ans}\\text{{ mol}}$。",
        [round(ans * 2, 3), round(ans / 2, 3), m],
        unit="mol",
    )


def _sc12_h(rng: random.Random):
    gain = rng.choice([2.8, 5.6, 8.4])
    vol = round(gain / 28 * 22.4, 2)
    return mk(
        f"将 CO₂ 通过足量 Na₂O₂ 固体，充分反应后固体质量增加 ${gain:g}\\text{{ g}}$。求生成的 O₂ 在标准状况下的体积（L）。",
        vol,
        f"固体增重相当于 CO 的质量，$n(\\text{{CO}})=\\dfrac{{{gain:g}}}{{28}}={round(gain / 28, 3)}\\text{{ mol}}$，生成 $n(\\text{{O}}_2)={round(gain / 28, 3)}\\text{{ mol}}$，$V={vol}\\text{{ L}}$。",
        [round(vol / 2, 2), round(vol * 2, 2), gain],
        unit="L",
    )


# ---------------- SC-13 氯及其化合物 ----------------
def _sc13_m(rng: random.Random):
    m = rng.choice([8.7, 17.4, 43.5])
    ans = round(m / 87, 3)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"${m:g}\\text{{ g}}$ MnO₂ 与足量浓盐酸共热反应（MnO₂+4HCl(浓) $\\xrightarrow{{\\Delta}}$ MnCl₂+Cl₂↑+2H₂O），生成 Cl₂ 的物质的量是多少 mol？（M(MnO₂)=87 g/mol）",
        ans,
        f"$n(\\text{{MnO}}_2)=\\dfrac{{{m:g}}}{{87}}={ans}\\text{{ mol}}$，由方程式得 $n(\\text{{Cl}}_2)={ans}\\text{{ mol}}$。",
        [round(ans * 2, 3), round(ans / 2, 3), m],
        unit="mol",
    )


def _sc13_h(rng: random.Random):
    m = rng.choice([14.3, 28.6, 7.15])
    ans = round(m / 143, 3)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"漂白粉的有效成分为 Ca(ClO)₂，长期放置在空气中会失效：Ca(ClO)₂+CO₂+H₂O=CaCO₃↓+2HClO。若含 Ca(ClO)₂ ${m:g}\\text{{ g}}$ 的漂白粉完全失效，至少需要吸收 CO₂ 多少 mol？（M=143）",
        ans,
        f"$n(\\text{{Ca(ClO)}}_2)=\\dfrac{{{m:g}}}{{143}}={ans}\\text{{ mol}}$，与 CO₂ 按 1:1 反应，故需 CO₂ ${ans}\\text{{ mol}}$。",
        [round(ans * 2, 3), round(ans / 2, 3), m],
        unit="mol",
    )


def _sc13_exp(rng: random.Random):
    return mb(
        "实验室用二氧化锰与浓盐酸共热制取氯气，并用向上排空气法收集。",
        [
            sq("制取装置中，浓盐酸应通过____（分液漏斗/长颈漏斗）缓慢滴入圆底烧瓶", "分液漏斗", 2, "text"),
            sq("多余的氯气有毒，必须用 NaOH 溶液吸收，不能直接排入空气，这是因为氯气能与碱反应生成____和次氯酸盐", "氯化物|盐", 2, "text"),
            sq("若 17.4 g MnO₂ 与足量浓盐酸完全反应，生成 Cl₂ 在标准状况下的体积为多少升？", "4.48", 3, "number"),
        ],
        "分液漏斗可控制盐酸滴加速度；尾气用 NaOH 吸收生成 NaCl 和 NaClO；0.2 mol MnO₂ 生成 0.2 mol Cl₂，体积 4.48 L。",
        tags=["科学探究"],
    )


# ---------------- SC-14 铁三角与铝的两性 ----------------
def _sc14_m(rng: random.Random):
    m = rng.choice([8.0, 16.0, 32.0])
    ans = round(m / 160 * 2, 3)
    ans = int(ans) if float(ans).is_integer() else ans
    return mk(
        f"${m:g}\\text{{ g}}$ Fe₂O₃ 与足量稀盐酸反应生成 FeCl₃（Fe₂O₃+6HCl=2FeCl₃+3H₂O），生成 Fe³⁺ 的物质的量是多少 mol？",
        ans,
        f"$n(\\text{{Fe}}_2\\text{{O}}_3)=\\dfrac{{{m:g}}}{{160}}={round(m / 160, 3)}\\text{{ mol}}$，含 Fe 原子 $2\\times$，故 $n(\\text{{Fe}}^{{3+}})={ans}\\text{{ mol}}$。",
        [round(ans / 2, 3), round(ans * 2, 3), m],
        unit="mol",
    )


def _sc14_h(rng: random.Random):
    c, v = rng.choice([(0.1, 200), (0.2, 100), (0.1, 400)])
    n_al = c * v / 1000
    ans = round(n_al * 4, 4)
    return mk(
        f"向 {v} mL {c} mol/L AlCl₃ 溶液中逐滴加入过量 NaOH 溶液，最终生成偏铝酸钠（Al³⁺+4OH⁻=AlO₂⁻+2H₂O），共消耗 NaOH 的物质的量是多少 mol？",
        ans,
        f"$n(\\text{{Al}}^{{3+}})={c}\\times{v / 1000}={round(n_al, 4)}\\text{{ mol}}$，由 1:4 关系得 $n(\\text{{NaOH}})={ans}\\text{{ mol}}$。",
        [round(ans / 4, 4), round(ans * 2, 4), round(n_al, 4)],
        unit="mol",
    )


# ---------------- SC-15 硫、氮及其化合物 ----------------
def _sc15_m(rng: random.Random):
    n = rng.choice([0.05, 0.1, 0.2])
    return mk(
        f"${n}\\text{{ mol}}$ 铜与足量浓硫酸加热反应（Cu+2H₂SO₄(浓) $\\xrightarrow{{\\Delta}}$ CuSO₄+SO₂↑+2H₂O），转移电子的物质的量是多少 mol？",
        round(2 * n, 2),
        "Cu→Cu²⁺ 失 2e⁻，1 mol Cu 转移 2 mol e⁻，故转移 " + f"${round(2 * n, 2)}\\text{{ mol}}$。",
        [n, round(4 * n, 2), round(n / 2, 2)],
        unit="mol",
    )


def _sc15_h(rng: random.Random):
    v = rng.choice([2.24, 4.48, 11.2])
    ans = round(v / 22.4 / 0.5, 3)
    return mk(
        f"标准状况下 ${v}\\text{{ L}}$ NH₃ 溶于水配成 500 mL 氨水，求所得氨水中 NH₃ 的物质的量浓度（mol/L）。",
        ans,
        f"$n=\\dfrac{{{v}}}{{22.4}}={round(v / 22.4, 3)}\\text{{ mol}}$，$c=\\dfrac{{n}}{{0.5}}={ans}\\text{{ mol/L}}$。",
        [round(ans / 2, 3), round(ans * 2, 3), v],
        unit="mol/L",
    )


def _sc15_exp(rng: random.Random):
    return mb(
        "氨气的制备与喷泉实验：实验室加热氯化铵与氢氧化钙混合固体制取氨气，并用向下排空气法收集。",
        [
            sq("收集氨气时不能使用向上排空气法，说明氨气的密度比空气____", "小", 2, "text"),
            sq("喷泉实验前需要先检查装置气密性并将烧瓶干燥；将胶头滴管中的水挤入烧瓶后，打开止水夹，烧瓶中会形成喷泉，说明氨气极易____于水", "溶于水|溶解", 2, "text"),
            sq("实验室制取氨气的化学方程式为 2NH₄Cl+Ca(OH)₂ $\\xrightarrow{\\Delta}$ CaCl₂+2NH₃↑+2X，则 X 的化学式为____", "H2O", 3, "text"),
        ],
        "NH₃ 密度小于空气，用向下排空气法；NH₃ 极易溶于水形成喷泉；由原子守恒得 X 为 H₂O。",
        tags=["科学探究"],
    )


# ---------------- SC-16 物质结构与元素周期律 ----------------
def _sc16_m(rng: random.Random):
    return mk(
        "乙烯分子 CH₂=CH₂ 中，C 原子采用 sp² 杂化，1 个乙烯分子中 σ 键的数目是多少？",
        5,
        "乙烯中 1 个 C=C 含 1 个 σ 键和 1 个 π 键，4 个 C—H σ 键共 5 个 σ 键。",
        [4, 6, 1],
    )


def _sc16_h(rng: random.Random):
    return mk(
        "比较氮、氧两种元素第一电离能的大小，较大的是____（填元素符号）。",
        "N",
        "N 的 2p 轨道为半充满 2p³ 稳定结构，第一电离能反而大于 O。",
        ["O"],
        answer_kind="text",
    )


# ---------------- SC-17 配合物与晶体结构 ----------------
def _sc17_m(rng: random.Random):
    return mk(
        "NaCl 晶胞中 Na⁺ 和 Cl⁻ 均按面心立方排列，利用均摊法求一个 NaCl 晶胞中 Cl⁻ 的数目。",
        4,
        "Cl⁻ 位于 8 个顶点和 6 个面心：8×1/8+6×1/2=4。",
        [8, 6, 3],
    )


def _sc17_h(rng: random.Random):
    return mk(
        "某金属晶体为面心立方堆积，晶胞棱长 a=400 pm（4×10⁻⁸ cm），金属摩尔质量 M=64 g/mol，阿伏加德罗常数取 6.0×10²³ mol⁻¹，求该金属的密度（g/cm³，保留两位小数）。",
        6.67,
        "面心立方晶胞含 4 个原子：ρ=4M/(N_A·a³)=4×64/(6.0×10²³×(4×10⁻⁸)³)≈6.67 g/cm³。",
        [3.33, 13.33, 2.67],
        unit="g/cm^3",
    )


# ---------------- SC-18 热化学方程式、燃烧热与中和热 ----------------
def _sc18_m(rng: random.Random):
    return mk(
        "已知断裂 1 mol H—H 键吸热 436 kJ，1 mol Cl—Cl 键吸热 243 kJ，形成 1 mol H—Cl 键放热 431 kJ。求反应 H₂+Cl₂=2HCl 的反应热 ΔH。",
        -183,
        "断键吸热：436+243=679 kJ；成键放热：2×431=862 kJ；ΔH=679-862=-183 kJ/mol。",
        [183, -679, -862],
        unit="kJ/mol",
    )


def _sc18_h(rng: random.Random):
    return mk(
        "强酸与强碱的稀溶液发生中和反应的中和热 ΔH=-57.3 kJ/mol。含 0.5 mol H₂SO₄ 的稀硫酸与足量 NaOH 稀溶液完全反应，放出热量多少 kJ？",
        57.3,
        "0.5 mol H₂SO₄ 可提供 1 mol H⁺，与 1 mol OH⁻ 生成 1 mol H₂O，放热 57.3 kJ。",
        [114.6, 28.65, 0.5],
        unit="kJ",
    )


# ---------------- SC-19 速率、活化能与化学平衡 ----------------
def _sc19_m(rng: random.Random):
    v, dt, vol = rng.choice([(0.8, 2, 2), (0.4, 2, 2), (1.2, 3, 2)])
    ans = round(v / vol / dt, 3)
    return mk(
        f"在容积为 {vol} L 的密闭容器中发生反应 2SO₂+O₂⇌2SO₃，${dt}\\text{{ s}}$ 内 SO₂ 的物质的量减少了 ${v:g}\\text{{ mol}}$，求 ${dt}\\text{{ s}}$ 内 SO₂ 的平均反应速率（mol/(L·s)）。",
        ans,
        f"$v(\\text{{SO}}_2)=\\dfrac{{\\Delta n}}{{V\\cdot\\Delta t}}=\\dfrac{{{v:g}}}{{{vol}\\times{dt}}}={ans}\\text{{ mol/(L·s)}}$。",
        [round(ans * 2, 3), round(ans / 2, 3), round(v / dt, 3)],
        unit="mol/(L·s)",
    )


def _sc19_h(rng: random.Random):
    alpha = rng.choice([40, 50, 60])
    a = alpha / 100
    K = round((a * a) / ((1 - a) * (1 - a)), 2)
    return mk(
        f"一定温度下在 1 L 密闭容器中发生反应 CO(g)+H₂O(g)⇌CO₂(g)+H₂(g)，起始时 CO 和 H₂O 各 1 mol，平衡时 CO 的转化率为 ${alpha}\\%$，求该温度下的平衡常数 K。",
        K,
        f"平衡时各物质的量：CO {1 - a:g}、H₂O {1 - a:g}、CO₂ {a:g}、H₂ {a:g}，$K=\\dfrac{{{a:g}\\times{a:g}}}{{{1 - a:g}\\times{1 - a:g}}}={K}$。",
        [round((1 - a) / a, 2), round(a * a, 2), round(1 / a, 2)],
    )


# ---------------- SC-20 弱电解质电离常数与稀释 ----------------
def _sc20_m(rng: random.Random):
    return mk(
        "常温下将 pH=3 的盐酸加水稀释 1000 倍，求稀释后溶液的 pH。",
        6,
        "pH=3 时 c(H⁺)=1×10⁻³ mol/L，稀释 1000 倍后 c(H⁺)=1×10⁻⁶ mol/L，pH=6。",
        [3, 5, 9],
    )


def _sc20_h(rng: random.Random):
    return mk(
        "常温下，0.1 mol/L 某弱酸 HA 溶液的 pH=4，求 HA 的电离常数 Ka（以 10⁻⁷ 为单位）。",
        1,
        "c(H⁺)=1×10⁻⁴ mol/L，Ka≈c²(H⁺)/c(HA)=(1×10⁻⁴)²/0.1=1×10⁻⁷。",
        [1.5, 10, 0.1],
    )


# ---------------- SC-21 盐类水解与三大守恒 ----------------
def _sc21_m(rng: random.Random):
    return mk(
        "常温下 0.1 mol/L CH₃COONa 溶液中，c(Na⁺) 与 c(CH₃COO⁻) 的大小关系是：c(Na⁺)____c(CH₃COO⁻)（填“>”“<”或“=”）。",
        ">",
        "CH₃COO⁻ 部分水解，故 c(Na⁺)>c(CH₃COO⁻)。",
        ["<", "="],
        answer_kind="text",
    )


def _sc21_h(rng: random.Random):
    return mk(
        "常温下，pH=11 的 Na₂CO₃ 溶液中，由水电离出的 c(OH⁻) 是多少（以 10⁻³ mol/L 为单位）？",
        1,
        "Na₂CO₃ 水解促进水的电离，溶液中的 OH⁻ 全部来自水的电离，pOH=3，c(OH⁻)=1×10⁻³ mol/L。",
        [11, 0.1, 10],
    )


# ---------------- SC-22 酸碱中和滴定 ----------------
def _sc22_m(rng: random.Random):
    c, v = rng.choice([(0.1000, 18.00), (0.1000, 22.00), (0.2000, 15.00)])
    ans = round(c * v / 20.00, 4)
    return mk(
        f"用 ${c}\\text{{ mol/L}}$ 盐酸标准溶液滴定 20.00 mL NaOH 待测液，滴定至终点消耗盐酸 ${v:g}\\text{{ mL}}$，求待测 NaOH 溶液的物质的量浓度（mol/L）。",
        ans,
        f"$c(\\text{{NaOH}})=\\dfrac{{{c}\\times {v:g}}}{{20.00}}={ans}\\text{{ mol/L}}$。",
        [round(ans * 2, 4), round(ans / 2, 4), c],
        unit="mol/L",
    )


def _sc22_h(rng: random.Random):
    return mk(
        "用 NaOH 标准溶液滴定醋酸溶液，应选用____作指示剂（填“酚酞”或“甲基橙”），滴定终点的现象是溶液由无色变为浅红色且半分钟不褪色。",
        "酚酞",
        "NaOH 滴定醋酸生成 CH₃COONa，溶液显弱碱性，应选在碱性范围变色的酚酞作指示剂。",
        ["甲基橙"],
        answer_kind="text",
    )


def _sc22_exp(rng: random.Random):
    return mb(
        "酸碱中和滴定实验：用 0.1000 mol/L 盐酸标准溶液滴定 20.00 mL 未知浓度的 NaOH 溶液，以甲基橙为指示剂。",
        [
            sq("滴定前需用标准盐酸润洗酸式滴定管 2~3 次，否则测定结果（NaOH 浓度）偏____（高/低）", "高", 2, "text"),
            sq("滴定终点时溶液颜色由____色变为橙色（或红色）且半分钟不褪色", "黄", 2, "text"),
            sq("滴定中消耗标准盐酸 18.00 mL，则 NaOH 溶液的浓度为多少 mol/L？", "0.09", 3, "number"),
        ],
        "未润洗使标准酸被稀释，消耗体积偏大，结果偏高；甲基橙在碱性中呈黄色、终点橙色；c(NaOH)=0.1000×18.00/20.00=0.09 mol/L。",
        tags=["科学探究"],
    )


# ---------------- SC-23 溶度积 Ksp 与沉淀转化 ----------------
def _sc23_m(rng: random.Random):
    return mk(
        "常温下 AgCl 的 Ksp=1.8×10⁻¹⁰，求其饱和溶液中 c(Ag⁺)（以 10⁻⁵ mol/L 为单位，保留两位小数）。",
        1.34,
        "设溶解度为 s，则 s²=Ksp，s=√1.8×10⁻⁵≈1.34×10⁻⁵ mol/L。",
        [1.8, 0.9, 3.6],
    )


def _sc23_h(rng: random.Random):
    return mk(
        "已知 Ksp(AgCl)=1.8×10⁻¹⁰，Ksp(AgI)=8.3×10⁻¹⁷。向 AgCl 悬浊液中加入 KI 溶液，AgCl 转化为 AgI 的平衡常数 K≈Ksp(AgCl)/Ksp(AgI)，K 约为多少（以 10⁶ 为单位，保留一位小数）？",
        2.2,
        "AgCl(s)+I⁻⇌AgI(s)+Cl⁻，K=c(Cl⁻)/c(I⁻)=Ksp(AgCl)/Ksp(AgI)=1.8×10⁻¹⁰/8.3×10⁻¹⁷≈2.2×10⁶。",
        [4.6, 1.1, 22.0],
    )


# ---------------- SC-24 电化学腐蚀与金属防护 ----------------
def _sc24_m(rng: random.Random):
    return mk(
        "钢铁发生吸氧腐蚀时，正极反应为 O₂+2H₂O+4e⁻=4OH⁻。若消耗 1 mol O₂，转移电子的物质的量是多少 mol？",
        4,
        "由电极反应式，1 mol O₂ 得到 4 mol e⁻。",
        [2, 1, 8],
        unit="mol",
    )


def _sc24_h(rng: random.Random):
    return mk(
        "海船船体上镶嵌锌块以防止钢铁腐蚀，是因为锌的金属活动性比铁____（填“强”或“弱”），锌作负极被腐蚀而保护铁。",
        "强",
        "牺牲阳极法：锌比铁活泼，作为负极（阳极）优先失电子被腐蚀，保护铁。",
        ["弱"],
        answer_kind="text",
    )


# ---------------- SC-25 有机反应类型 ----------------
def _sc25_m(rng: random.Random):
    return mk(
        "1 mol 甲烷与足量氯气在光照条件下发生完全取代反应生成 CCl₄，需要消耗 Cl₂ 的物质的量是多少 mol？",
        4,
        "CH₄+4Cl₂→CCl₄+4HCl，1 mol CH₄ 完全取代需 4 mol Cl₂。",
        [1, 2, 3],
        unit="mol",
    )


def _sc25_h(rng: random.Random):
    return mk(
        "1 mol 苯与足量氢气在催化剂作用下完全加成生成环己烷，需要消耗 H₂ 的物质的量是多少 mol？",
        3,
        "苯环完全加成需 3 mol H₂：C₆H₆+3H₂→C₆H₁₂。",
        [1, 2, 6],
        unit="mol",
    )


# ---------------- SC-26 醇、醛、羧酸与酯 ----------------
def _sc26_m(rng: random.Random):
    return mk(
        "1 mol 乙醛发生银镜反应（CH₃CHO+2Ag(NH₃)₂OH→CH₃COONH₄+2Ag↓+3NH₃+H₂O），生成银的物质的量是多少 mol？",
        2,
        "1 mol 醛基还原出 2 mol Ag，故生成 2 mol Ag。",
        [1, 4, 0.5],
        unit="mol",
    )


def _sc26_h(rng: random.Random):
    return mk(
        "1 mol 硬脂酸甘油酯（油脂）在 NaOH 溶液中完全皂化，消耗 NaOH 的物质的量是多少 mol？",
        3,
        "油脂含 3 个酯基，1 mol 甘油三酯完全水解消耗 3 mol NaOH。",
        [1, 2, 6],
        unit="mol",
    )


# ---------------- SC-27 不饱和度与核磁共振氢谱 ----------------
def _sc27_m(rng: random.Random):
    return mk(
        "苯环（C₆H₆）的不饱和度 Ω 是多少？",
        4,
        "Ω=1 个环+3 个双键=4。",
        [3, 5, 2],
    )


def _sc27_h(rng: random.Random):
    return mk(
        "对二甲苯分子高度对称，其核磁共振氢谱（¹H-NMR）中有多少组峰？",
        2,
        "对二甲苯有苯环上 4 个等价 H 和 2 个甲基共 6 个等价 H，故有 2 组峰。",
        [3, 4, 1],
    )


# ---------------- SC-28 糖类、氨基酸与高分子 ----------------
def _sc28_m(rng: random.Random):
    return mk(
        "1 mol 葡萄糖（C₆H₁₂O₆）完全氧化生成 CO₂ 的物质的量是多少 mol？",
        6,
        "由碳原子守恒，1 mol C₆H₁₂O₆ 生成 6 mol CO₂。",
        [3, 12, 5],
        unit="mol",
    )


def _sc28_h(rng: random.Random):
    n = rng.choice([4, 5, 8, 10])
    return mk(
        f"由 ${n}$ 个氨基酸分子缩合形成一条多肽链，脱去水分子的数目是多少个？",
        n - 1,
        f"n 个氨基酸缩合成一条肽链形成 n-1 个肽键，脱去 ${n - 1}$ 个水分子。",
        [n, n + 1, n - 2],
    )


# ---------------- SC-29 无机化工流程分析 ----------------
def _sc29_m(rng: random.Random):
    return mk(
        "用稀硫酸浸取含铜矿石时，为提高铜的浸出速率和浸出率，下列措施中不合理的是（ ），请填写该措施的编号：①粉碎矿石 ②适当加热 ③不断搅拌 ④增大矿石粒径。",
        "④",
        "增大粒径会减小固液接触面积，降低浸出速率；①②③均可提高浸出率。",
        ["①", "②"],
        answer_kind="text",
    )


def _sc29_h(rng: random.Random):
    return mk(
        "已知常温下 Ksp(Fe(OH)₃)=1.0×10⁻³⁸。要使溶液中 Fe³⁺ 完全沉淀（c(Fe³⁺)≤1.0×10⁻⁵ mol/L），需调节溶液 pH 至少为多少？（提示：c³(OH⁻)=Ksp/c(Fe³⁺)）",
        3,
        "c³(OH⁻)=1.0×10⁻³⁸/1.0×10⁻⁵=1.0×10⁻³³，c(OH⁻)=1.0×10⁻¹¹ mol/L，pOH=11，pH=14-11=3。",
        [5, 7, 11],
    )


# ---------------- SC-30 氧化还原滴定与纯度计算 ----------------
def _sc30_m(rng: random.Random):
    n = rng.choice([0.02, 0.04, 0.1])
    ans = round(n * 2.5, 3)
    return mk(
        f"用酸性 KMnO₄ 滴定草酸：2MnO₄⁻+5H₂C₂O₄+6H⁺=2Mn²⁺+10CO₂↑+8H₂O。若消耗 ${n}\\text{{ mol}}$ KMnO₄，相当于 H₂C₂O₄ 的物质的量是多少 mol？",
        ans,
        f"$2\\text{{MnO}}_4^-\\sim5\\text{{H}}_2\\text{{C}}_2\\text{{O}}_4$，$n(\\text{{H}}_2\\text{{C}}_2\\text{{O}}_4)=\\dfrac{{5}}{{2}}\\times {n}={ans}\\text{{ mol}}$。",
        [n, round(n * 2, 3), round(n * 5, 3)],
        unit="mol",
    )


def _sc30_h(rng: random.Random):
    return mk(
        "称取 1.00 g 含 Na₂C₂O₄ 的样品，用 0.0200 mol/L 酸性 KMnO₄ 溶液滴定至终点，消耗 KMnO₄ 溶液 25.00 mL。已知关系式 2MnO₄⁻~5C₂O₄²⁻，M(Na₂C₂O₄)=134 g/mol，求样品中 Na₂C₂O₄ 的质量分数（%）。",
        16.75,
        "n(KMnO₄)=0.0200×0.02500=5.00×10⁻⁴ mol，n(C₂O₄²⁻)=2.5×n=1.25×10⁻³ mol，m=1.25×10⁻³×134=0.1675 g，质量分数 16.75%。",
        [8.38, 33.5, 16.0],
        unit="%",
    )


def _sc30_exp(rng: random.Random):
    return mb(
        "用酸性 KMnO₄ 标准溶液滴定双氧水：2MnO₄⁻+5H₂O₂+6H⁺=2Mn²⁺+5O₂↑+8H₂O。取 10.00 mL 双氧水稀释后，用 0.0200 mol/L KMnO₄ 溶液滴定，消耗 20.00 mL。",
        [
            sq("滴定过程中，酸性 KMnO₄ 溶液应盛装在____（酸式/碱式）滴定管中", "酸式", 2, "text"),
            sq("滴定终点时的现象是溶液由无色变为____色且半分钟内不褪色", "紫|浅紫|紫红", 3, "text"),
            sq("所取 10.00 mL 双氧水中 H₂O₂ 的物质的量为多少 mol？(保留四位有效数字)", "0.0010", 3, "number"),
        ],
        "KMnO₄ 强氧化性会腐蚀碱式滴定管橡胶管，用酸式滴定管；终点呈紫红色；n(MnO₄⁻)=4.00×10⁻⁴ mol，n(H₂O₂)=2.5×n=1.00×10⁻³ mol。",
        tags=["科学探究"],
    )


# ---------------- 注册表 ----------------
TEMPLATES = []
TEMPLATES += pair("SC-01", _sc01_m, _sc01_h, 1, m_unit="mol", h_unit="mol/L")
TEMPLATES += pair("SC-02", _sc02_m, _sc02_h, 1, m_style="text", h_unit="mol")
TEMPLATES += pair("SC-03", _sc03_m, _sc03_h, 1, m_unit="mol", h_unit="mol")
TEMPLATES += pair("SC-04", _sc04_m, _sc04_h, 1, m_unit="mol", h_unit="g")
TEMPLATES += pair("SC-05", _sc05_m, _sc05_h, 2)
TEMPLATES += pair("SC-06", _sc06_m, _sc06_h, 2, m_unit="kJ/mol")
TEMPLATES += pair("SC-07", _sc07_m, _sc07_h, 2)
TEMPLATES += pair("SC-08", _sc08_m, _sc08_h, 2, m_unit="mol", h_unit="g")
TEMPLATES += pair("SC-09", _sc09_m, _sc09_h, 3)
TEMPLATES += pair("SC-10", _sc10_m, _sc10_h, 3, m_unit="%", h_unit="mol/L")
TEMPLATES += pair("SC-11", _sc11_m, _sc11_h, 1, m_unit="nm", h_style="text")
TEMPLATES += pair("SC-12", _sc12_m, _sc12_h, 1, m_unit="mol", h_unit="L")
TEMPLATES += pair("SC-13", _sc13_m, _sc13_h, 1, m_unit="mol", h_unit="mol")
TEMPLATES += pair("SC-14", _sc14_m, _sc14_h, 2, m_unit="mol", h_unit="mol")
TEMPLATES += pair("SC-15", _sc15_m, _sc15_h, 2, m_unit="mol", h_unit="mol/L")
TEMPLATES += pair("SC-16", _sc16_m, _sc16_h, 2, h_style="text")
TEMPLATES += pair("SC-17", _sc17_m, _sc17_h, 3, h_unit="g/cm^3")
TEMPLATES += pair("SC-18", _sc18_m, _sc18_h, 2, m_unit="kJ/mol", h_unit="kJ")
TEMPLATES += pair("SC-19", _sc19_m, _sc19_h, 2, m_unit="mol/(L·s)")
TEMPLATES += pair("SC-20", _sc20_m, _sc20_h, 2)
TEMPLATES += pair("SC-21", _sc21_m, _sc21_h, 2, m_style="text")
TEMPLATES += pair("SC-22", _sc22_m, _sc22_h, 3, m_unit="mol/L", h_style="text")
TEMPLATES += pair("SC-23", _sc23_m, _sc23_h, 3)
TEMPLATES += pair("SC-24", _sc24_m, _sc24_h, 3, m_unit="mol", h_style="text")
TEMPLATES += pair("SC-25", _sc25_m, _sc25_h, 3, m_unit="mol", h_unit="mol")
TEMPLATES += pair("SC-26", _sc26_m, _sc26_h, 3, m_unit="mol", h_unit="mol")
TEMPLATES += pair("SC-27", _sc27_m, _sc27_h, 3)
TEMPLATES += pair("SC-28", _sc28_m, _sc28_h, 3, m_unit="mol")
TEMPLATES += pair("SC-29", _sc29_m, _sc29_h, 3, m_style="text")
TEMPLATES += pair("SC-30", _sc30_m, _sc30_h, 3, m_unit="mol", h_unit="%")

_EXP = [
    ("SC-01", _sc01_exp), ("SC-13", _sc13_exp), ("SC-15", _sc15_exp),
    ("SC-22", _sc22_exp), ("SC-30", _sc30_exp),
]
for _code, _fn in _EXP:
    TEMPLATES.append((_code, "medium", 1, 58, "experiment", "", _fn))