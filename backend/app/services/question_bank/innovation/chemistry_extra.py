"""Expanded Chemistry innovation question bank (+38 authentic parametric templates: 23 Senior + 15 Junior).

Covers all 5 Zhongkao/Gaokao innovation archetypes across 38 distinct PEP chemistry nodes
with strict stoichiometry, electrochemistry, equilibrium, organic chemistry, and green-lab fidelity.
"""

from __future__ import annotations

import random
from typing import Any

from .base import inn_mp


# ==============================================================================
# Senior Chemistry Expansion (+23)
# ==============================================================================


def _sc01_lab_std_sol(rng: random.Random) -> dict[str, Any]:
    vol = rng.choice([100, 250])
    c = rng.choice([0.1, 0.2])
    m_na2co3 = round(c * (vol / 1000.0) * 106, 2)
    return inn_mp(
        code="SC-01", stage="senior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="分析化学实验·高精度标准碳酸钠溶液配制误差溯源",
        stem=f"【实验创新·定容精度】质检实验室需配制 ${vol}\\text{{ mL}}\\ {c:g}\\text{{ mol/L}}$ 基准 $\\text{{Na}}_2\\text{{CO}}_3$ 标准溶液（$M=106\\text{{ g/mol}}$）。",
        parts=[
            ("计算需准确称取无水 $\\text{Na}_2\\text{CO}_3$ 固体的质量（g）。", f"{m_na2co3:g}", 4, "number"),
            ("若转移后未洗涤烧杯与玻璃棒，以及定容摇匀后发现液面略低于刻度线又补加蒸馏水，两项操作分别使浓度偏高还是偏低？", "均偏低", 6, "text"),
        ],
        solution=f"$m=cVM={c:g}\\times {vol / 1000:g}\\times 106={m_na2co3:g}\\text{{ g}}$；未洗涤损失溶质偏低；摇匀后液面下降因瓶颈沾液属正常，再补水使体积偏大导致浓度偏低。",
        hints=[
            "提示1（核心公式）：$m = c V M$，体积换算为升。",
            "提示2（摇匀勿补水）：定容摇匀后壁挂液体导致液面微降是正常现象，严禁补水。",
            "提示3（误差归因）：一切误差皆归结到 $c=n/V$ 的分子分母变化。",
        ],
    )


def _sc02_open_ion_coexist(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-02", stage="senior", subject="chemistry", innovation_type="open_ended",
        context_carrier="开放性推理·无色强酸性废水离子共存方案诊断",
        stem="【开放性试题·废水离子排查】某无色强酸性工业废水（$\\text{pH}=1$）中拟检出离子，待选离子有：$\\text{Cu}^{2+}$、$\\text{Na}^+$、$\\text{SO}_4^{2-}$、$\\text{CO}_3^{2-}$、$\\text{NO}_3^-$、$\\text{Cl}^-$。",
        parts=[
            ("直接排除哪两种一定不能大量存在的离子，并分别说明依据。", "Cu²⁺（蓝色不符无色）、CO₃²⁻（与大量 H⁺ 反应放出 CO₂）", 5, "text"),
            ("从剩余离子中写出两组能够在该无色强酸性废水中大量共存的阴、阳离子组合。", "Na⁺ 与 SO₄²⁻、Na⁺ 与 Cl⁻（或 Na⁺ 与 NO₃⁻）", 5, "text"),
        ],
        solution="无色排除蓝色的 $\\text{Cu}^{2+}$；强酸性含大量 $\\text{H}^+$ 排除 $\\text{CO}_3^{2-}$；$\\text{Na}^+$ 与 $\\text{SO}_4^{2-}$、$\\text{Cl}^-$、$\\text{NO}_3^-$ 互不反应可大量共存。",
        hints=[
            "提示1（隐含条件先排雷）：先看“无色”（排 Cu²⁺/Fe³⁺/Fe²⁺/MnO₄⁻），再看“强酸性”（排弱酸根和 OH⁻）。",
            "提示2（离子反应四条件）：生成沉淀、气体、弱电解质或发生氧化还原均不共存。",
            "提示3（组合检验）：选定阳离子后逐一与阴离子配对核查。",
        ],
    )


def _sc03_tech_space_hydrazine(rng: random.Random) -> dict[str, Any]:
    n = rng.choice([1, 2])
    return inn_mp(
        code="SC-03", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="航天推进·肼与四氧化二氮火箭推进剂电子守恒",
        stem=f"【科技情境·火箭推进】我国运载火箭曾广泛使用肼（$\\text{{N}}_2\\text{{H}}_4$）与 $\\text{{N}}_2\\text{{O}}_4$ 作双组元推进剂，反应方程式为 $2\\text{{N}}_2\\text{{H}}_4+\\text{{N}}_2\\text{{O}}_4=3\\text{{N}}_2+4\\text{{H}}_2\\text{{O}}$。",
        parts=[
            ("指出反应中还原剂和氧化剂的化学式，并标出氮元素化合价变化。", "还原剂 N₂H₄（-2→0），氧化剂 N₂O₄（+4→0）", 5, "text"),
            (f"当有 ${n}\\text{{ mol}}$ $\\text{{N}}_2\\text{{O}}_4$ 完全反应时，求转移电子的物质的量（mol）及生成 $\\text{{N}}_2$ 的物质的量（mol）。", f"转移电子 {8 * n} mol，生成 N₂ {3 * n} mol", 5, "text"),
        ],
        solution=f"$\\text{{N}}_2\\text{{O}}_4$ 中 2 个 $+4$ 价 N 均降至 0 价，故 $1\\text{{ mol}}\\ \\text{{N}}_2\\text{{O}}_4$ 转移 8 mol 电子、生成 3 mol $\\text{{N}}_2$；${n}\\text{{ mol}}$ 对应转移 ${8 * n}\\text{{ mol}}$ 电子与 ${3 * n}\\text{{ mol}}\\ \\text{{N}}_2$。",
        hints=[
            "提示1（归中反应）：-2 价氮升到 0 价，+4 价氮降到 0 价。",
            "提示2（数清原子个数）：1 个 $\\text{N}_2\\text{O}_4$ 含 2 个氮原子，每原子降 4 价，共降 8 价。",
            "提示3（交叉检验）：2 个 $\\text{N}_2\\text{H}_4$ 共 4 个氮各升 2 价也是 8 价，守恒吻合！",
        ],
    )


def _sc05_tech_semiconductor_periodic(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-05", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="芯片材料·第三代半导体氮化镓与碳化硅元素周期律",
        stem="【科技情境·芯片半导体】芯片核心材料从第一代单晶硅（Si）发展到第三代碳化硅（SiC）与氮化镓（GaN）。碳（C）、氮（N）、硅（Si）均为短周期主族非金属元素。",
        parts=[
            ("比较原子半径大小：$r(\\text{Si})$、$r(\\text{C})$、$r(\\text{N})$，以及简单氢化物热稳定性：$\\text{CH}_4$、$\\text{NH}_3$、$\\text{SiH}_4$。", "原子半径 Si > C > N；氢化物稳定性 NH₃ > CH₄ > SiH₄", 5, "text"),
            ("指出晶体硅与碳化硅所属晶体类型，并解释碳化硅硬度高于单晶硅的结构原因。", "共价晶体（原子晶体）；C-Si 键长短于 Si-Si 键长，键能更大", 5, "text"),
        ],
        solution="同周期从左到右原子半径减小、非金属性增强，同主族从上到下半径增大、非金属性减弱；SiC 与 Si 均为共价晶体，碳原子半径小使 Si-C 键能大于 Si-Si 键能。",
        hints=[
            "提示1（位-构-性）：先定位三者在周期表的位置（C、N 第二周期，Si 第三周期）。",
            "提示2（非金属性与氢化物）：非金属性越强，简单气态氢化物越稳定。",
            "提示3（共价晶体熔硬度）：核心比较共价键键长与键能。",
        ],
    )


def _sc06_tech_co2_methanol(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-06", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="液态阳光·二氧化碳加氢制绿色甲醇平衡调控",
        stem="【科技情境·液态阳光】我国建成千吨级“液态阳光”示范项目，利用绿氢将 $\\text{CO}_2$ 合成甲醇：$\\text{CO}_2(\\text{g})+3\\text{H}_2(\\text{g})\\rightleftharpoons \\text{CH}_3\\text{OH}(\\text{g})+\\text{H}_2\\text{O}(\\text{g})\\ \\Delta H=-49.5\\text{ kJ/mol}$。",
        parts=[
            ("写出该反应的化学平衡常数表达式 $K$，并判断升高温度时 $K$ 值增大还是减小。", "K = [c(CH₃OH)·c(H₂O)] / [c(CO₂)·c³(H₂)]；升温 K 减小", 5, "text"),
            ("在不改变温度前提下，写出两条能提高 $\\text{CO}_2$ 平衡转化率的工业调控措施。", "增大体系压强、增大 H₂/CO₂ 投料比或及时分离液化甲醇与水", 5, "text"),
        ],
        solution="该反应为气体分子数减小（4→2）的放热反应；升温平衡逆移使 $K$ 减小；加压、增加另一种反应物 $\\text{H}_2$ 浓度或移走产物均可促正移提高 $\\text{CO}_2$ 转化率。",
        hints=[
            "提示1（K 仅与温度有关）：放热反应升温 $K$ 减小，吸热反应升温 $K$ 增大。",
            "提示2（注意反应物状态）：高温合成时 $\\text{H}_2\\text{O}$ 为气态，须写入 $K$ 表达式。",
            "提示3（提转化率坑点）：加更多 $\\text{CO}_2$ 自身转化率反而降低，应加另一种反应物 $\\text{H}_2$。",
        ],
        fig={"type": "chem_curve", "params": {}, "strict_match": True},
    )


def _sc08_new_def_na_battery(rng: random.Random) -> dict[str, Any]:
    n_e = rng.choice([0.5, 1.0, 2.0])
    m_na = round(23 * n_e, 1)
    return inn_mp(
        code="SC-08", stage="senior", subject="chemistry", innovation_type="new_definition",
        context_carrier="新能源新电池·摇椅式钠离子二次电池充放电模型",
        stem=f"【新定义电池·钠离子储能】某低成本钠离子二次电池放电时硬碳负极脱出 $\\text{{Na}}^+$（$\\text{{Na}}_x\\text{{C}}_n - x\\text{{e}}^- = x\\text{{Na}}^+ + \\text{{C}}_n$），正极普鲁士白嵌入 $\\text{{Na}}^+$，电池采用只允许 $\\text{{Na}}^+$ 通过的隔膜。",
        parts=[
            ("判断放电时 $\\text{Na}^+$ 在电解液中的迁移方向，以及充电时硬碳电极应连接外接电源的哪一极。", "放电时 Na⁺ 移向正极；充电时硬碳电极接电源负极（作阴极）", 5, "text"),
            (f"若放电过程外电路转移电子 ${n_e:g}\\text{{ mol}}$，计算穿过隔膜迁移的 $\\text{{Na}}^+$ 质量（g，取 Na 23）。", f"{m_na:g}", 5, "number"),
        ],
        solution=f"原电池内部阳离子向正极迁移；充电时“负接负、正接正”；$\\text{{Na}}^+$ 为 +1 价，转移 ${n_e:g}\\text{{ mol}}$ 电子恰迁移 ${n_e:g}\\text{{ mol}}$ $\\text{{Na}}^+$，质量 ${m_na:g}\\text{{ g}}$。",
        hints=[
            "提示1（口诀：原正电阴）：原电池阳离子移向正极，电解池阳离子移向阴极。",
            "提示2（二次电池充电）：原负极作阴极接外电源负极，原正极作阳极接外电源正极。",
            "提示3（电荷守恒）：1 mol 电子对应 1 mol 一价钠离子。",
        ],
        fig={"type": "electrochem", "params": {}, "strict_match": True},
    )


def _sc09_tech_biodegradable_pla(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-09", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="绿色高分子·可降解塑料聚乳酸（PLA）缩聚合成",
        stem="【科技情境·可降解材料】环保可降解塑料聚乳酸（PLA）由生物发酵制得的乳酸（$\\text{CH}_3\\text{CH(OH)COOH}$）经缩聚反应制得，可替代传统一次性塑料。",
        parts=[
            ("写出乳酸分子中所含两种含氧官能团的名称，并判断 $1\\text{ mol}$ 乳酸分别与足量 $\\text{Na}$ 和 $\\text{NaHCO}_3$ 反应放出气体的物质的量。", "羟基、羧基；与 Na 产 1 mol H₂，与 NaHCO₃ 产 1 mol CO₂", 6, "text"),
            ("指出乳酸合成聚乳酸的反应类型（加聚或缩聚），并说明聚乳酸在自然界易降解的化学键原因。", "缩聚反应；分子链含大量酯基易水解断裂", 4, "text"),
        ],
        solution="乳酸含羟基与羧基，均与 Na 反应产 0.5+0.5=1 mol $\\text{H}_2$，仅羧基与 $\\text{NaHCO}_3$ 反应产 1 mol $\\text{CO}_2$；脱去小分子水形成聚酯属于缩聚，酯基易水解降解。",
        hints=[
            "提示1（区分试剂活性）：Na 找所有活泼氢（-OH 与 -COOH），$\\text{NaHCO}_3$ 只找羧基。",
            "提示2（加聚 vs 缩聚）：有水等小分子副产物生成就是缩聚。",
            "提示3（结构决定性质）：聚酯主链上的酯基在微生物酶催化下易水解。",
        ],
    )


def _sc10_lab_iodometric_vc(rng: random.Random) -> dict[str, Any]:
    v_i2 = rng.choice([10.0, 20.0])
    n_vc = round(0.01 * (v_i2 / 1000.0), 5)
    m_vc_mg = round(n_vc * 176 * 1000, 1)
    return inn_mp(
        code="SC-10", stage="senior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="食品质检实验·碘量法测定鲜榨橙汁维生素 C 含量",
        stem=f"【实验创新·食品检测】利用维生素 C（$\\text{{C}}_6\\text{{H}}_8\\text{{O}}_6$，$M=176\\text{{ g/mol}}$）的还原性，用 $0.0100\\text{{ mol/L}}$ 碘标准液滴定鲜榨橙汁样品（$\\text{{C}}_6\\text{{H}}_8\\text{{O}}_6+\\text{{I}}_2=\\text{{C}}_6\\text{{H}}_6\\text{{O}}_6+2\\text{{HI}}$），消耗碘液 ${v_i2:g}\\text{{ mL}}$。",
        parts=[
            ("写出滴定应选用的指示剂名称及终点颜色变化。", "淀粉溶液，溶液由无色变为蓝色且半分钟内不褪色", 4, "text"),
            ("计算所取橙汁样品中维生素 C 的质量（mg）。", f"{m_vc_mg:g}", 6, "number"),
        ],
        solution=f"碘遇淀粉变蓝，Vc 耗尽后半滴过量 $\\text{{I}}_2$ 使溶液变蓝；$n(\\text{{Vc}})=n(\\text{{I}}_2)=0.0100\\times {v_i2 / 1000:g}={n_vc:g}\\text{{ mol}}$，质量为 ${m_vc_mg:g}\\text{{ mg}}$。",
        hints=[
            "提示1（碘量法标配）：测碘单质永远用淀粉溶液作指示剂。",
            "提示2（1∶1 计量）：1 mol Vc 恰消耗 1 mol $\\text{I}_2$。",
            "提示3（单位换算）：算出克（g）后再乘 1000 化为毫克（mg）。",
        ],
    )


def _sc12_tech_space_o2_gen(rng: random.Random) -> dict[str, Any]:
    n_o2 = rng.choice([0.5, 1.0, 2.0])
    m_na2o2 = round(2 * n_o2 * 78, 1)
    return inn_mp(
        code="SC-12", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="载人航天·空间站应急供氧剂过氧化钠定量核算",
        stem=f"【科技情境·空间站供氧】载人潜水器与应急供氧呼吸器常用 $\\text{{Na}}_2\\text{{O}}_2$（$M=78\\text{{ g/mol}}$）吸收呼出的 $\\text{{CO}}_2$ 并释放 $\\text{{O}}_2$。现需产生 ${n_o2:g}\\text{{ mol}}\\ \\text{{O}}_2$。",
        parts=[
            ("求至少需要消耗 $\\text{Na}_2\\text{O}_2$ 的质量（g）。", f"{m_na2o2:g}", 5, "number"),
            ("写出 $\\text{Na}_2\\text{O}_2$ 与水反应的离子方程式，并说明将其长期露置空气中最终变成的白色固体成分。", "2Na₂O₂+2H₂O=4Na⁺+4OH⁻+O₂↑；最终变为 Na₂CO₃", 5, "text"),
        ],
        solution=f"由 $2\\text{{Na}}_2\\text{{O}}_2\\sim \\text{{O}}_2$ 知需 $\\text{{Na}}_2\\text{{O}}_2$ ${2 * n_o2:g}\\text{{ mol}}$，质量 ${m_na2o2:g}\\text{{ g}}$；与水生成 NaOH 后吸收空气 $\\text{{CO}}_2$ 最终得 $\\text{{Na}}_2\\text{{CO}}_3$。",
        hints=[
            "提示1（2∶1 关系）：无论是与 $\\text{CO}_2$ 还是 $\\text{H}_2\\text{O}$ 反应，2 mol $\\text{Na}_2\\text{O}_2$ 都只产生 1 mol $\\text{O}_2$。",
            "提示2（拆写规则）：过氧化钠是固体氧化物，写离子方程式不能拆。",
            "提示3（长期风化终点）：NaOH 潮解后吸收 $\\text{CO}_2$ 最终变成纯碱 $\\text{Na}_2\\text{CO}_3$。",
        ],
    )


def _sc14_tech_pcb_etch(rng: random.Random) -> dict[str, Any]:
    m_cu = rng.choice([3.2, 6.4])
    n_cu = round(m_cu / 64, 2)
    n_fe3 = round(2 * n_cu, 2)
    return inn_mp(
        code="SC-14", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="电子工业·印刷电路板 FeCl₃ 刻蚀铜与废液再生",
        stem=f"【科技情境·芯片电路板刻蚀】电子厂用 $\\text{{FeCl}}_3$ 溶液刻蚀覆铜板上的铜箔（需溶去 ${m_cu:g}\\text{{ g}}$ Cu，$M=64\\text{{ g/mol}}$），并对刻蚀废液进行循环再生。",
        parts=[
            ("写出刻蚀反应的离子方程式并计算至少消耗 $\\text{Fe}^{3+}$ 的物质的量（mol）。", f"2Fe³⁺+Cu=2Fe²⁺+Cu²⁺，{n_fe3:g} mol", 5, "text"),
            ("设计绿色回收方案：如何从含 $\\text{FeCl}_2$、$\\text{CuCl}_2$、$\\text{FeCl}_3$ 的刻蚀废液中回收金属铜并使 $\\text{FeCl}_3$ 刻蚀液循环再生？", "加过量铁粉置换并过滤得 Cu+Fe，稀盐酸溶除过量 Fe 得纯 Cu；合并含 FeCl₂ 滤液通入 Cl₂ 氧化再生 FeCl₃", 5, "text"),
        ],
        solution=f"$n(\\text{{Cu}})={n_cu:g}\\text{{ mol}}$，耗 $\\text{{Fe}}^{{3+}}$ 为 ${n_fe3:g}\\text{{ mol}}$；加过量 Fe 置换 Cu，酸洗提纯铜，滤液通 $\\text{{Cl}}_2$（或加 $\\text{{H}}_2\\text{{O}}_2$+HCl）将 $\\text{{Fe}}^{{2+}}$ 氧化回 $\\text{{Fe}}^{{3+}}$ 实现零排放循环。",
        hints=[
            "提示1（防错配平）：Cu 变 +2 价失 2 电子，故需 2 个 $\\text{Fe}^{3+}$ 降到 +2 价。",
            "提示2（循环闭环）：先用便宜铁粉收铜，再用氯气把亚铁氧化回三价铁。",
            "提示3（不引新杂）：用 $\\text{Cl}_2$ 氧化 $\\text{FeCl}_2$ 只引入体系本就有的 $\\text{Cl}^-$。",
        ],
    )


def _sc15_cross_acid_rain_bio(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-15", stage="senior", subject="chemistry", innovation_type="cross_discipline",
        context_carrier="化生环境跨学科·烟气脱硫防治酸雨与土壤酸化",
        stem="【跨学科综合·烟气脱硫】燃煤电厂排放的 $\\text{SO}_2$ 是硫酸型酸雨主因（酸雨 $\\text{pH}<5.6$），工业广泛采用石灰石-石膏法湿法脱硫（$\\text{CaCO}_3$ 浆液吸收 $\\text{SO}_2$ 并鼓入空气氧化为 $\\text{CaSO}_4\\cdot 2\\text{H}_2\\text{O}$）。",
        parts=[
            ("解释正常雨水 $\\text{pH}\\approx 5.6$ 而非 $7.0$ 的原因，并写出亚硫酸在空气中缓慢氧化为硫酸导致酸雨 $\\text{pH}$ 进一步下降的化学方程式。", "空气中 CO₂ 溶于水生成 H₂CO₃；2H₂SO₃+O₂=2H₂SO₄", 5, "text"),
            ("写出石灰石湿法脱硫并氧化为 $\\text{CaSO}_4$ 的总反应方程式，并说明脱硫副产物石膏的资源化用途。", "2CaCO₃+2SO₂+O₂=2CaSO₄+2CO₂；可用于建筑石膏板或水泥缓凝剂", 5, "text"),
        ],
        solution="正常雨水溶有 $\\text{CO}_2$ 呈弱酸性（pH≈5.6）；弱酸 $\\text{H}_2\\text{SO}_3$ 氧化为强酸 $\\text{H}_2\\text{SO}_4$ 使酸性增强、pH 下降；石灰石脱硫将有害废气转化为建材石膏。",
        hints=[
            "提示1（5.6 分界线）：记住 5.6 来自 $\\text{CO}_2$ 饱和水溶液。",
            "提示2（弱变强）：$\\text{H}_2\\text{SO}_3$ 变 $\\text{H}_2\\text{SO}_4$，同浓度氢离子浓度剧增。",
            "提示3（循环经济）：工业治理讲究“变废为宝”。",
        ],
    )


def _sc16_new_def_vsepr_hybrid(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-16", stage="senior", subject="chemistry", innovation_type="new_definition",
        context_carrier="物质结构新定义·价层电子对互斥（VSEPR）构型预测",
        stem="【新定义模型·VSEPR】价层电子对互斥理论指出：中心原子价层电子对数 = $\\sigma$ 键数 + 孤电子对数，孤电子对对成键电子对的排斥力大于成键电子对之间的排斥力。比较 $\\text{CH}_4$、$\\text{NH}_3$、$\\text{H}_2\\text{O}$ 三种分子。",
        parts=[
            ("指出三种分子中心原子的杂化轨道类型及各自的孤电子对数。", "均为 sp³ 杂化；孤电子对数依次为 0、1、2", 5, "text"),
            ("排列三者键角由大到小的顺序并依据孤电子对排斥规律解释原因。", "CH₄(109°28') > NH₃(107°) > H₂O(105°)；孤电子对数增多，排斥力增强压缩键角", 5, "text"),
        ],
        solution="三者价层电子对数均为 4（$sp^3$ 杂化），随中心原子孤电子对数由 0→1→2 增加，孤对-成键排斥增强使键角依次变小。",
        hints=[
            "提示1（价层电子对计数）：C(4+4)/2=4，N(5+3)/2=4，O(6+2)/2=4。",
            "提示2（空间构型区分）：正四面体 → 三角锥形 → V 形。",
            "提示3（排斥强度排序）：孤-孤 > 孤-成 > 成-成。",
        ],
    )


def _sc17_tech_perovskite_cell(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-17", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="光伏前沿·钙钛矿（ABO₃）太阳能电池晶胞均摊",
        stem="【科技情境·钙钛矿光伏】高效钙钛矿太阳能电池的核心骨架具有经典 $\\text{CaTiO}_3$ 立方晶胞结构：$\\text{Ca}^{2+}$ 位于立方体 8 个顶点，$\\text{Ti}^{4+}$ 位于晶胞体心，$\\text{O}^{2-}$ 位于 6 个面心。",
        parts=[
            ("用均摊法计算该晶胞中 $\\text{Ca}^{2+}$、$\\text{Ti}^{4+}$、$\\text{O}^{2-}$ 的数目之比，验证化学式 $\\text{CaTiO}_3$。", "Ca²⁺: 8×1/8=1，Ti⁴⁺: 1，O²⁻: 6×1/2=3，比例 1∶1∶3", 5, "text"),
            ("指出体心 $\\text{Ti}^{4+}$ 周围最近邻的 $\\text{O}^{2-}$ 配位数，以及该晶胞中 $\\text{Ti}^{4+}$ 到最近 $\\text{O}^{2-}$ 的距离与边长 $a$ 的关系。", "配位数 6；距离为 a/2", 5, "text"),
        ],
        solution="顶点占 1/8、体心占 1、面心占 1/2，得 $1:1:3$；体心到 6 个面心等距均为 $a/2$，形成正八面体 6 配位。",
        hints=[
            "提示1（立方均摊口诀）：顶点 1/8、棱心 1/4、面心 1/2、体心 1。",
            "提示2（空间想象）：立方体体心上下左右前后各对着 1 个面心。",
            "提示3（最近距离）：体心到面心恰好是棱长的一半。",
        ],
    )


def _sc18_tech_hydrogen_bond_energy(rng: random.Random) -> dict[str, Any]:
    # H2 + Cl2 = 2HCl: H-H 436, Cl-Cl 243, H-Cl 431 -> dH = 436+243 - 2*431 = 679 - 862 = -183 kJ/mol
    return inn_mp(
        code="SC-18", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="氢能化学·键能估算反应焓变与热化学方程式",
        stem="【科技情境·绿氢能源】已知气态分子共价键键能数据：$E(\\text{H-H})=436\\text{ kJ/mol}$，$E(\\text{Cl-Cl})=243\\text{ kJ/mol}$，$E(\\text{H-Cl})=431\\text{ kJ/mol}$。",
        parts=[
            ("利用键能公式计算反应 $\\text{H}_2(\\text{g})+\\text{Cl}_2(\\text{g})=2\\text{HCl}(\\text{g})$ 的反应焓变 $\\Delta H$（kJ/mol）。", "-183", 5, "number"),
            ("判断该反应是放热反应还是吸热反应，并说明反应物总键能与生成物总键能的大小关系。", "放热反应；反应物总键能（679 kJ/mol）小于生成物总键能（862 kJ/mol）", 5, "text"),
        ],
        solution="$\\Delta H=\\sum E(\\text{反应物})-\\sum E(\\text{生成物})=436+243-2\\times 431=-183\\text{ kJ/mol}<0$，为放热反应。",
        hints=[
            "提示1（别弄反减法）：键能算焓变是“断键吸热 − 成键放热”= 反应物总键能 − 生成物总键能！",
            "提示2（勿忘计量数）：生成 2 mol HCl 要乘以 2。",
            "提示3（符号检查）：放热反应 $\\Delta H$ 必须带负号。",
        ],
    )


def _sc19_lab_rate_control(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-19", stage="senior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="动力学对照实验·硫代硫酸钠与稀硫酸浑浊计时法",
        stem="【实验创新·反应速率控制变量】某同学用 $\\text{Na}_2\\text{S}_2\\text{O}_3+\\text{H}_2\\text{SO}_4=\\text{Na}_2\\text{SO}_4+\\text{SO}_2\\uparrow+\\text{S}\\downarrow+\\text{H}_2\\text{O}$ 探究浓度与温度对速率的影响，通过观察瓶底“×”字标记被淡黄色硫沉淀遮盖所需时间衡量速率。",
        parts=[
            ("设计探究硫酸浓度影响的两组对照实验时，除改变 $\\text{H}_2\\text{SO}_4$ 体积外，为何还需补加适量蒸馏水使两组总体积相等？", "保证溶液总体积相同，从而维持另一反应物 Na₂S₂O₃ 的初始浓度恒定（单一变量）", 5, "text"),
            ("若改用等浓度同体积溶液在 $20^\\circ\\text{C}$ 和 $40^\\circ\\text{C}$ 水浴中对比，预测哪组先遮盖标记并从活化分子角度解释。", "40℃ 组先遮盖；升温提高分子平均能量，增大活化分子百分数与有效碰撞频率", 5, "text"),
        ],
        solution="补加蒸馏水固定总体积才能确保仅目标反应物浓度变化；升温既增加分子运动速率又显著提高活化分子百分数，加快沉淀生成。",
        hints=[
            "提示1（控制变量核心）：混合体系变一种组分体积，若不补水会把另一种组分浓度也一起改变！",
            "提示2（观测指标）：遮盖时间越短，反应速率越快。",
            "提示3（微观机理）：温度升高→活化分子百分数增大→有效碰撞频率剧增。",
        ],
    )


def _sc21_cross_blood_buffer(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-21", stage="senior", subject="chemistry", innovation_type="cross_discipline",
        context_carrier="化生跨学科·人体血浆 HCO₃⁻/H₂CO₃ 缓冲对稳态调节",
        stem="【跨学科综合·血浆酸碱缓冲】正常人血浆 pH 稳定在 $7.35\\sim 7.45$，核心依赖 $\\text{H}_2\\text{CO}_3/\\text{HCO}_3^-$ 缓冲对（$\\text{H}_2\\text{CO}_3\\rightleftharpoons \\text{H}^++\\text{HCO}_3^-$）。",
        parts=[
            ("剧烈运动产生大量乳酸（释放 $\\text{H}^+$）进入血液时，写出缓冲对中和过量 $\\text{H}^+$ 的离子方程式并说明最终如何排出体外。", "H⁺+HCO₃⁻=H₂CO₃=H₂O+CO₂↑，过量 CO₂ 经呼吸系统由肺呼出", 5, "text"),
            ("常温下比较 $0.1\\text{ mol/L}\\ \\text{NaHCO}_3$ 溶液中 $c(\\text{H}_2\\text{CO}_3)$ 与 $c(\\text{CO}_3^{2-})$ 的大小，并判断溶液酸碱性。", "c(H₂CO₃) > c(CO₃²⁻)，溶液呈弱碱性", 5, "text"),
        ],
        solution="缓冲对中 $\\text{HCO}_3^-$ 结合 $\\text{H}^+$ 生成 $\\text{H}_2\\text{CO}_3$ 分解为 $\\text{CO}_2$ 呼出；$\\text{NaHCO}_3$ 溶液中 $\\text{HCO}_3^-$ 水解大于电离，故显弱碱性且 $c(\\text{H}_2\\text{CO}_3)>c(\\text{CO}_3^{2-})$。",
        hints=[
            "提示1（化学平衡+呼吸）：生成碳酸不稳定，分解为二氧化碳经肺排出完成闭环。",
            "提示2（水解与电离比较）：记住 $\\text{NaHCO}_3$ 是碱性小苏打，水解占优。",
            "提示3（产物对应）：水解产物是 $\\text{H}_2\\text{CO}_3$，电离产物是 $\\text{CO}_3^{2-}$。",
        ],
    )


def _sc23_tech_heavy_metal_treat(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-23", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="环境工程·电镀废水硫化物沉淀转化除重金属 Cu²⁺",
        stem="【科技情境·重金属废水治理】电镀废水含剧毒 $\\text{Cu}^{2+}$，工业上常投加难溶的 $\\text{FeS}$ 固体（$K_{sp}(\\text{FeS})=6.3\\times 10^{-18}$）将其转化为更难溶的 $\\text{CuS}$ 沉淀（$K_{sp}(\\text{CuS})=6.3\\times 10^{-36}$）。",
        parts=[
            ("写出该沉淀转化反应的离子方程式并计算该转化反应的平衡常数 $K$。", "FeS(s)+Cu²⁺(aq)⇌CuS(s)+Fe²⁺(aq)，K = 1.0×10¹⁸", 6, "text"),
            ("从平衡常数数量级判断该转化是否趋于完全，并说明用 FeS 固体优于直接通入剧毒 $\\text{H}_2\\text{S}$ 气体的一条环保优势。", "K 极大（10¹⁸）转化极彻底；FeS 无毒不易挥发泄漏，操作安全且避免二次废气污染", 4, "text"),
        ],
        solution="$K=c(\\text{Fe}^{2+})/c(\\text{Cu}^{2+})=K_{sp}(\\text{FeS})/K_{sp}(\\text{CuS})=1.0\\times 10^{18}$，说明沉淀转化几乎进行完全。",
        hints=[
            "提示1（沉淀转化规律）：溶解度较大的沉淀易向溶度积更小的同类型沉淀转化。",
            "提示2（K 与 Ksp 关系）：分子分母同乘 $c(\\text{S}^{2-})$ 立得 $K=K_{sp}(\\text{FeS})/K_{sp}(\\text{CuS})$。",
            "提示3（安全评价）：对比固体试剂与剧毒气体 $\\text{H}_2\\text{S}$ 的储运风险。",
        ],
    )


def _sc24_lab_rust_cathode(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-24", stage="senior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="电化学实验创新·琼脂凝胶双指示剂显色观察铁钉吸氧腐蚀",
        stem="【实验创新·显色观腐蚀】将缠绕铜丝的铁钉与缠绕锌片的铁钉分别置于含酚酞和铁氰化钾 $\\text{K}_3[\\text{Fe(CN)}_6]$ 的琼脂凝胶中，观察不同区域的红蓝显色。",
        parts=[
            ("缠绕铜丝的铁钉周围出现特征蓝色沉淀（证明生成 $\\text{Fe}^{2+}$），而铜丝周围出现红色（证明生成 $\\text{OH}^-$），判断该原电池的正负极。", "铁钉作负极被加速腐蚀，铜丝作正极发生吸氧还原", 5, "text"),
            ("预测缠绕锌片的铁钉周围主要显什么颜色，并说明该现象如何证明锌对铁起到了阴极保护作用。", "铁钉周围显红色、无蓝色沉淀；说明铁作正极未生成 Fe²⁺ 受到保护", 5, "text"),
        ],
        solution="酚酞遇 $\\text{OH}^-$ 变红指示正极，铁氰化钾遇 $\\text{Fe}^{2+}$ 生成蓝色沉淀指示铁被腐蚀；缠铜加速铁腐蚀，缠锌则锌作负极保护铁钉。",
        hints=[
            "提示1（双指示剂分工）：红 = $\\text{OH}^-$（正极），蓝 = $\\text{Fe}^{2+}$（铁失电子）。",
            "提示2（金属活动性）：Zn > Fe > Cu，更活泼金属作负极。",
            "提示3（无蓝即保护）：铁周围只变红不变蓝说明铁安然无恙。",
        ],
        fig={"type": "electrochem", "params": {}, "strict_match": True},
    )


def _sc26_tech_aspirin_naoh(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-26", stage="senior", subject="chemistry", innovation_type="tech_context",
        context_carrier="药物化学·阿司匹林（乙酰水杨酸）水解耗碱定量",
        stem="【科技情境·药物分子】经典解热镇痛药阿司匹林（乙酰水杨酸，结构为邻位连有 $-\\text{COOH}$ 与 $-\\text{OOCCH}_3$ 的苯环）在加热条件下与足量 $\\text{NaOH}$ 水溶液充分反应。",
        parts=[
            ("写出阿司匹林分子中含有的两种官能团名称。", "羧基、酯基", 4, "text"),
            ("计算 $1\\text{ mol}$ 阿司匹林与足量热 $\\text{NaOH}$ 水溶液完全反应最多消耗 $\\text{NaOH}$ 的物质的量（mol）并解释原因。", "3 mol（羧基耗 1 mol，酚酯基水解生成羧酸与酚羟基共耗 2 mol）", 6, "text"),
        ],
        solution="阿司匹林 1 个 $-\\text{COOH}$ 消耗 1 mol NaOH；$-\\text{OOCCH}_3$ 为酚酯基，水解产物为乙酸（耗 1 mol）和酚羟基（再耗 1 mol），合计最多耗 3 mol NaOH。",
        hints=[
            "提示1（经典易错点）：普通醇酯耗 1 mol NaOH，酚酯耗 2 mol NaOH！",
            "提示2（看氧连谁）：酯基中的单键氧直接连在苯环上，水解后变成显酸性的酚羟基。",
            "提示3（累加核算）：1（原羧基）+ 2（酚酯基）= 3 mol。",
        ],
    )


def _sc29_open_lithium_purify(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-29", stage="senior", subject="chemistry", innovation_type="open_ended",
        context_carrier="开放性工艺优化·盐湖提锂与碳酸锂热过滤洗涤",
        stem="【开放性试题·工艺流程优化】已知 $\\text{Li}_2\\text{CO}_3$ 在水中的溶解度随温度升高而**减小**（与多数盐相反）。某盐湖提锂工艺经沉锂后需对 $\\text{Li}_2\\text{CO}_3$ 沉淀进行过滤与洗涤。",
        parts=[
            ("为减少洗涤过程中 $\\text{Li}_2\\text{CO}_3$ 晶体的溶解损失，应选用热水还是冷水洗涤沉淀？说明依据。", "热水（或乙醇/饱和 Li₂CO₃ 溶液）；因 Li₂CO₃ 溶解度随温度升高而减小，热洗可减少溶解损失", 5, "text"),
            ("写出一条检验沉锂滤饼表面 $\\text{Cl}^-$ 是否已洗涤干净的实验操作与现象。", "取最后一次洗涤液少许于试管，先加稀硝酸酸化再滴加 AgNO₃ 溶液，若无白色沉淀生成则已洗净", 5, "text"),
        ],
        solution="$\\text{Li}_2\\text{CO}_3$ 溶解度负温度系数故热洗降损；检洗净套路为“取末次洗涤液+特征检杂试剂+无特征现象”。",
        hints=[
            "提示1（逆向抓题干信息）：题干加粗提示溶解度随升温减小，千万别按常规答冰水！",
            "提示2（洗涤检净模板）：取最后一次洗涤液 → 选对应杂质离子检验试剂 → 写无现象结论。",
            "提示3（防干扰）：检 $\\text{Cl}^-$ 必须先加稀硝酸排除 $\\text{CO}_3^{2-}$ 干扰。",
        ],
    )


def _sc30_lab_back_titration(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-30", stage="senior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="分析化学创新·返滴定法测定不溶补钙剂 CaCO₃ 纯度",
        stem="【实验创新·返滴定定量】某补钙片有效成分 $\\text{CaCO}_3$ 不溶于水，无法直接滴定。实验员采用返滴定法：取 $1.00\\text{ g}$ 钙片加入过量 $25.00\\text{ mL}\\ 1.00\\text{ mol/L}$ 稀盐酸充分溶解并煮沸驱除 $\\text{CO}_2$，剩余盐酸恰好消耗 $10.00\\text{ mL}\\ 1.00\\text{ mol/L}\\ \\text{NaOH}$ 标准液。",
        parts=[
            ("计算与钙片中 $\\text{CaCO}_3$ 实际反应的 $\\text{HCl}$ 物质的量（mol）及样品中 $\\text{CaCO}_3$（$M=100\\text{ g/mol}$）的质量分数（%）。", "0.0150 mol，75.0%", 6, "text"),
            ("说明加入过量盐酸后为何要先“微热煮沸驱除溶解的 $\\text{CO}_2$”再进行 $\\text{NaOH}$ 返滴定。", "防止溶解的 CO₂ 与 NaOH 反应多耗标准碱液，导致测得 CaCO₃ 含量偏低", 4, "text"),
        ],
        solution="总 HCl $0.0250\\text{ mol}$，剩余 HCl $0.0100\\text{ mol}$，实耗 HCl $0.0150\\text{ mol}$，对应 $\\text{CaCO}_3$ $0.0075\\text{ mol}$（$0.750\\text{ g}$），纯度 $75.0\\%$。",
        hints=[
            "提示1（返滴定核心）：实际耗酸 = 加入总酸 − 碱液返滴定测出的余酸。",
            "提示2（2∶1 计量）：$\\text{CaCO}_3 + 2\\text{HCl}$ 系数比 1∶2，别忘除以 2。",
            "提示3（排干扰）：$\\text{CO}_2$ 会消耗返滴定的 NaOH，使算出的余酸偏多、实耗酸偏少。",
        ],
        fig={"type": "titration_energy", "params": {}, "strict_match": True},
    )


def _sc04_open_al_fe_sep(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-04", stage="senior", subject="chemistry", innovation_type="open_ended",
        context_carrier="开放性分离设计·铝土矿中 Al₂O₃ 与 Fe₂O₃ 工业分离",
        stem="【开放性试题·金属氧化物分离】工业铝土矿主要含 $\\text{Al}_2\\text{O}_3$ 与杂质 $\\text{Fe}_2\\text{O}_3$，需设计一条常温/加热湿法分离提纯路线获得纯净 $\\text{Al(OH)}_3$。",
        parts=[
            ("利用 $\\text{Al}_2\\text{O}_3$ 的两性特点，第一步应加入足量何种试剂溶解并过滤除掉 $\\text{Fe}_2\\text{O}_3$？写出离子方程式。", "足量 NaOH 溶液；Al₂O₃+2OH⁻+3H₂O=2[Al(OH)₄]⁻", 5, "text"),
            ("向上述滤液中通入足量 $\\text{CO}_2$ 而非加入过量稀盐酸沉淀 $\\text{Al(OH)}_3$，说明选择 $\\text{CO}_2$ 的原因。", "H₂CO₃ 为弱酸，过量 CO₂ 不会溶解生成的 Al(OH)₃ 沉淀，易控量且产率高", 5, "text"),
        ],
        solution="$\\text{Al}_2\\text{O}_3$ 溶于强碱而碱性氧化物 $\\text{Fe}_2\\text{O}_3$ 不溶，实现分离；弱酸 $\\text{CO}_2$ 过量也不溶 $\\text{Al(OH)}_3$，避免强酸过量返溶成 $\\text{Al}^{3+}$。",
        hints=[
            "提示1（抓两性特征）：既溶酸又溶碱是 $\\text{Al}_2\\text{O}_3$ 区别于 $\\text{Fe}_2\\text{O}_3$ 的关键。",
            "提示2（防返溶）：制 $\\text{Al(OH)}_3$ 永远优先弱碱（氨水）或弱酸（$\\text{CO}_2$）。",
            "提示3（产物伴随）：过量 $\\text{CO}_2$ 生成的是 $\\text{HCO}_3^-$ 而非 $\\text{CO}_3^{2-}$。",
        ],
    )


def _sc07_open_salt_ph(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SC-07", stage="senior", subject="chemistry", innovation_type="open_ended",
        context_carrier="开放性原理应用·热纯碱去油污与盐类水解促进",
        stem="【开放性试题·生活化学原理】厨房中常用热纯碱（$\\text{Na}_2\\text{CO}_3$）溶液洗涤重油污，效果远好于冷水纯碱溶液。",
        parts=[
            ("写出 $\\text{Na}_2\\text{CO}_3$ 溶液显碱性的主要水解离子方程式，并说明加热提高去油污效果的两条化学原因。", "CO₃²⁻+H₂O⇌HCO₃⁻+OH⁻；盐类水解吸热，升温促水解正向移动使碱性增强，且高温加快油脂水解速率", 6, "text"),
            ("列举 1 种实验室中同样利用盐类水解或抑制水解的实际应用场景。", "配制 FeCl₃ 溶液加稀盐酸抑制水解（或明矾净水利用 Al³⁺ 水解生成胶体）", 4, "text"),
        ],
        solution="碳酸根水解吸热，升温增大 $c(\\text{OH}^-)$ 同时加速油脂在碱性条件下皂化水解；抑制水解常加对应酸，利用水解常见于净水与泡沫灭火器。",
        hints=[
            "提示1（分步写主式）：多元弱酸根水解分步进行，显碱性主要看第一步。",
            "提示2（水解必吸热）：中和放热，故其逆过程盐类水解必定吸热。",
            "提示3（联系实验）：回想配 $\\text{FeCl}_3$、明矾净水、泡沫灭火器等经典案例。",
        ],
    )


# ==============================================================================
# Junior Chemistry Expansion (+15, covering all 5 archetypes!)
# ==============================================================================


def _jc01_new_def_valence_clean(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-01", stage="junior", subject="chemistry", innovation_type="new_definition",
        context_carrier="新材料化学用语·新型净水消毒剂高铁酸钠化合价",
        stem="【新材料用语·高铁酸钠】绿色高效多功能水处理剂高铁酸钠（$\\text{Na}_2\\text{FeO}_4$）既能强氧化杀菌，其还原产物 $\\text{Fe(OH)}_3$ 胶体又能净水絮凝。",
        parts=[
            ("计算 $\\text{Na}_2\\text{FeO}_4$ 中铁元素的化合价（已知 Na 为 $+1$，O 为 $-2$）。", "+6", 4, "text"),
            ("指出 $\\text{Na}_2\\text{FeO}_4$ 属于单质、氧化物还是化合物中的盐类，并计算其中钠、铁、氧三种原子的个数比。", "盐（化合物）；2∶1∶4", 6, "text"),
        ],
        solution="设 Fe 为 $x$，则 $2(+1)+x+4(-2)=0\\Rightarrow x=+6$；含三种元素不是氧化物，由金属阳离子与酸根构成属于盐。",
        hints=[
            "提示1（代数和为零）：化合物中正负化合价代数和严格等于 0。",
            "提示2（氧化物陷阱）：氧化物只能含两种元素且其中一种是氧，高铁酸钠含三种元素不是氧化物！",
            "提示3（读右下角数字）：化学式脚标即为原子个数比。",
        ],
    )


def _jc02_tech_methanol_rocket(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-02", stage="junior", subject="chemistry", innovation_type="tech_context",
        context_carrier="杭州亚运绿色火炬·零碳甲醇燃烧质量守恒配平",
        stem="【科技情境·零碳甲醇】大型运动会主火炬采用废碳再生“零碳甲醇”（$\\text{CH}_3\\text{OH}$）作燃料，燃烧只生成二氧化碳和水。",
        parts=[
            ("写出甲醇完全燃烧并配平的化学方程式（标注点燃条件）。", "2CH₃OH + 3O₂ =点燃= 2CO₂ + 4H₂O", 5, "text"),
            ("若燃烧消耗 $32\\text{ g}$ 甲醇（相对分子质量 32），计算生成 $\\text{CO}_2$ 的质量（g）。", "44", 5, "number"),
        ],
        solution="配平得 $2\\text{CH}_3\\text{OH}+3\\text{O}_2\\xrightarrow{\\text{点燃}2\\text{CO}_2+4\\text{H}_2\\text{O}$；每 64 g 甲醇生成 88 g $\\text{CO}_2$，故 32 g 甲醇生成 44 g $\\text{CO}_2$。",
        hints=[
            "提示1（先配碳氢后配氧）：1 个甲醇含 1C、4H，先配 1 个 $\\text{CO}_2$ 和 2 个 $\\text{H}_2\\text{O}$，再把分数氧系数去分母乘 2。",
            "提示2（莫漏条件）：燃烧方程式务必写“点燃”。",
            "提示3（碳守恒速算）：1 mol 甲醇含 1 mol C，直接对应 1 mol $\\text{CO}_2$（44 g）。",
        ],
    )


def _jc04_tech_salt_lake_curve(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-04", stage="junior", subject="chemistry", innovation_type="tech_context",
        context_carrier="传统工艺智慧·“冬天捞碱、夏天晒盐”溶解度曲线",
        stem="【科技情境·盐湖化工】内蒙古盐湖流传“冬天捞碱（$\\text{Na}_2\\text{CO}_3$，溶解度随温度变化大）、夏天晒盐（$\\text{NaCl}$，溶解度受温度影响很小）”的生产智慧。",
        parts=[
            ("分别说明“冬天捞碱”和“夏天晒盐”采用的结晶方法名称及原理。", "冬天捞碱：降温结晶（冷却热饱和溶液，因纯碱溶解度随降温急剧减小）；夏天晒盐：蒸发结晶（因食盐溶解度受温度影响小，靠高温风吹蒸发水分）", 6, "text"),
            ("某温度下 $\\text{NaCl}$ 溶解度为 $36\\text{ g}$，将 $20\\text{ g}$ 食盐加入 $50\\text{ g}$ 水中充分搅拌，所得溶液总质量是多少克？", "68", 4, "number"),
        ],
        solution="陡升选降温结晶，平缓选蒸发结晶；50 g 水最多溶 18 g NaCl，余 2 g 不溶，故溶液质量为 $50+18=68\\text{ g}$。",
        hints=[
            "提示1（判饱和防多加）：溶解度按 100 g 水定义，50 g 水溶质上限立刻减半。",
            "提示2（未溶固体不算溶液）：算溶液质量只能加真正溶解的部分！",
            "提示3（结晶口诀）：陡升冷却、平缓蒸发。",
        ],
        fig={"type": "chem_curve", "params": {}, "strict_match": True},
    )


def _jc06_open_acid_base_id(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-06", stage="junior", subject="chemistry", innovation_type="open_ended",
        context_carrier="开放性鉴别·一剂区分稀盐酸、氢氧化钠与氯化钠",
        stem="【开放性试题·试剂鉴别】实验台上有三瓶失去标签的无色溶液：稀盐酸、氢氧化钠溶液和氯化钠溶液。",
        parts=[
            ("请仅选用**一种**常见指示剂或试纸将三者一次性鉴别出来，写出试剂名称及三瓶分别呈现的颜色现象。", "紫色石蕊试液（或 pH 试纸）：变红为稀盐酸、变蓝为 NaOH、不变紫为 NaCl", 6, "text"),
            ("说明为何仅用无色酚酞试液不能一次性将三者全部区分开。", "酚酞遇酸性和中性溶液均呈无色，只能检出碱性的 NaOH，无法区分稀盐酸和 NaCl", 4, "text"),
        ],
        solution="石蕊遇酸红、遇碱蓝、遇中性紫（或 pH 试纸测得 <7、>7、=7）可一次区分；酚酞只能检碱。",
        hints=[
            "提示1（区分三态）：待测物恰好涵盖酸性、碱性、中性三种。",
            "提示2（选三色指标）：石蕊和 pH 试纸在酸碱中性各显不同颜色。",
            "提示3（酚酞局限）：酚酞只在 pH>8.2 变红，酸和中性都无色。",
        ],
    )


def _jc07_open_impure_remove(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-07", stage="junior", subject="chemistry", innovation_type="open_ended",
        context_carrier="开放性除杂·不增不减易分离原则去除溶液杂质",
        stem="【开放性试题·除杂设计】现有混有少量 $\\text{CuCl}_2$ 杂质的 $\\text{FeCl}_2$ 溶液，以及混有少量 $\\text{Na}_2\\text{CO}_3$ 杂质的 $\\text{NaCl}$ 溶液，需设计除杂提纯方案。",
        parts=[
            ("去除 $\\text{FeCl}_2$ 中的少量 $\\text{CuCl}_2$，应加入过量的何种固体并过滤？写出反应方程式。", "过量铁粉；Fe+CuCl₂=FeCl₂+Cu", 5, "text"),
            ("去除 $\\text{NaCl}$ 溶液中的少量 $\\text{Na}_2\\text{CO}_3$，写出一种合适试剂（注意防引入新杂质）及现象。", "适量稀盐酸（或适量 CaCl₂ 溶液后过滤）；加稀盐酸有气泡产生至不再冒泡", 5, "text"),
        ],
        solution="除杂坚持“不增、不减、易分离”：加铁粉置换铜且生成目标溶质 $\\text{FeCl}_2$；加适量稀盐酸把 $\\text{Na}_2\\text{CO}_3$ 转为 $\\text{NaCl}$、水和 $\\text{CO}_2$ 气体。",
        hints=[
            "提示1（除杂铁律）：不引入新杂质、不消耗主成分、产物易分离。",
            "提示2（转化成主成分）：尽量让杂质反应直接变成目标物质。",
            "提示3（不能用硫酸或硝酸）：若加稀硫酸会引入新杂质 $\\text{SO}_4^{2-}$。",
        ],
    )


def _jc08_tech_caco3_curve(rng: random.Random) -> dict[str, Any]:
    m_co2 = rng.choice([2.2, 4.4])
    m_caco3 = round(m_co2 * 100 / 44, 1)
    return inn_mp(
        code="JC-08", stage="junior", subject="chemistry", innovation_type="tech_context",
        context_carrier="建材检测·鸡蛋壳/石灰石碳酸钙含量图像定量",
        stem=f"【科技情境·建材检测】环保小组称取 $12.5\\text{{ g}}$ 鸡蛋壳样品（杂质不与酸反应）加入足量稀盐酸，电子天平测得最终产生 $\\text{{CO}}_2$ 气体总质量为 ${m_co2:g}\\text{{ g}}$（Ca 40, C 12, O 16）。",
        parts=[
            ("计算该鸡蛋壳样品中 $\\text{CaCO}_3$ 的质量（g）与质量分数（%）。", f"{m_caco3:g} g，{round(m_caco3 / 12.5 * 100, 1):g}%", 6, "text"),
            ("若将样品粉碎成细粉后再加稀盐酸，最终产生的 $\\text{CO}_2$ 总质量会变大还是不变？反应速率如何变化？", "总质量不变，反应速率加快", 4, "text"),
        ],
        solution=f"由 $\\text{{CaCO}}_3\\sim \\text{{CO}}_2$（100∶44）得 $m(\\text{{CaCO}}_3)={m_caco3:g}\\text{{ g}}$，纯度 ${round(m_caco3 / 12.5 * 100, 1):g}\\%$；粉碎增大接触面积仅加快反应速率，不增加反应物总量。",
        hints=[
            "提示1（找纯净物代入）：只能把纯气体 $\\text{CO}_2$ 质量代入化学方程式计算。",
            "提示2（100∶44 速算）：生成 4.4 g $\\text{CO}_2$ 恰需 10.0 g $\\text{CaCO}_3$。",
            "提示3（速率≠产量）：粉碎只让曲线变陡，平台高度不变。",
        ],
    )


def _jc10_lab_o2_content(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-10", stage="junior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="实验误差溯源·传感器改进红磷测定空气氧气含量",
        stem="【实验创新·测氧含量】某小组改用封闭集气瓶内电热丝引燃足量红磷（配合压强传感器）替代传统点燃伸入法，测定空气中氧气体积分数。",
        parts=[
            ("说明改用密闭电热丝引燃相比传统点燃红磷再伸入集气瓶的一项环保与精度优势。", "全程密闭，既防止五氧化二磷白烟逸出污染空气，又避免瓶内空气受热逸出导致测量值偏大", 5, "text"),
            ("若测得进入集气瓶的水体积小于原容积的 $1/5$，写出两条可能原因。", "红磷量不足、装置漏气或未冷却至室温就打开弹簧夹（任写两条）", 5, "text"),
        ],
        solution="密闭引燃避免插塞慢导致的热空气逸出和白烟外泄；结果偏小三大原因：红磷不足、装置气密性差、未充分冷却。",
        hints=[
            "提示1（偏小找“消耗少/气压高”）：红磷少、未冷却、漏气进空气均偏小。",
            "提示2（偏大找“跑气”）：伸入太慢或止水夹未夹紧跑出空气才偏大。",
            "提示3（不能换木炭/硫）：产物是气体无法形成足够负压差。",
        ],
    )


def _jc13_tech_space_water_electro(rng: random.Random) -> dict[str, Any]:
    v_o2 = rng.choice([5, 10])
    return inn_mp(
        code="JC-13", stage="junior", subject="chemistry", innovation_type="tech_context",
        context_carrier="天宫空间站·环控生保系统电解水制氧",
        stem=f"【科技情境·空间站水循环】中国空间站通过电解净化再生水为航天员持续制取氧气，某次模拟电解水实验在正极收集到气体 ${v_o2}\\text{{ mL}}$。",
        parts=[
            ("写出正极和负极生成的气体名称，并计算负极收集到气体的体积（mL）。", f"正极氧气、负极氢气；负极体积 {2 * v_o2} mL", 5, "text"),
            ("写出电解水反应的化学方程式，并指出该实验能证明水是由哪两种元素组成的。", "2H₂O =通电= 2H₂↑ + O₂↑；水由氢元素和氧元素组成", 5, "text"),
        ],
        solution=f"“正氧负氢、氢二氧一”，正极 ${v_o2}\\text{{ mL}}\\ \\text{{O}}_2$ 对应负极 ${2 * v_o2}\\text{{ mL}}\\ \\text{{H}}_2$；由化学反应前后元素种类不变证实水由氢、氧元素组成。",
        hints=[
            "提示1（口诀）：正氧负氢，体积比 1∶2（注意质量比是 8∶1 不是 1∶2）。",
            "提示2（元素守恒）：只能说水由氢元素和氧元素组成，不能说水由氢气和氧气组成！",
            "提示3（气体检验）：氧气使带火星木条复燃，氢气燃烧淡蓝色火焰。",
        ],
    )


def _jc16_tech_co_cuo(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-16", stage="junior", subject="chemistry", innovation_type="tech_context",
        context_carrier="绿色冶金·一氧化碳还原氧化铜安全操作顺序",
        stem="【科技情境·金属冶炼】实验室模拟工业气体冶金，用一氧化碳还原氧化铜粉末（$\\text{CO}+\\text{CuO}\\xrightarrow{\\Delta}\\text{Cu}+\\text{CO}_2$），并将尾气通入澄清石灰水后接燃着的酒精灯。",
        parts=[
            ("实验开始时应先通入一会儿 CO 再点燃加热氧化铜的酒精灯，说明这一顺序的安全原因。", "排尽玻璃管内原有空气，防止 CO 与空气混合受热发生爆炸", 5, "text"),
            ("实验结束后应先熄灭加热酒精灯、继续通 CO 至冷却，说明原因并指出尾气点燃处理的目的。", "防止灼热的铜再次被空气氧化变黑；尾气燃烧是将有毒 CO 转化为无毒 CO₂ 防止污染中毒", 5, "text"),
        ],
        solution="“早出晚归”保 CO：先通气排空防爆炸，后停气防氧化回吸；尾气含剧毒 CO 必须点燃或气球收集处理。",
        hints=[
            "提示1（记忆口诀）：CO“早出晚归”，酒精灯“迟到早退”。",
            "提示2（现象对应）：黑色固体变亮红色，澄清石灰水变浑浊。",
            "提示3（环保安全）：CO 有毒不溶于水，常用燃烧法或气囊收集。",
        ],
    )


def _jc17_cross_fire_safety(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-17", stage="junior", subject="chemistry", innovation_type="cross_discipline",
        context_carrier="安全消防跨学科·燃烧三要素与精密机房二氧化碳灭火",
        stem="【跨学科综合·消防科学】文物档案库与服务器机房发生初期电气火情时，优先启用液态 $\\text{CO}_2$ 灭火器而非水基灭火器。",
        parts=[
            ("结合燃烧三个条件，写出 $\\text{CO}_2$ 灭火器灭火的两条物理/化学原理。", "液态 CO₂ 汽化吸热降低温度至着火点以下；CO₂ 密度大于空气且不助燃，覆盖可燃物隔绝氧气", 6, "text"),
            ("简述精密机房不宜用水基灭火器且档案库用 $\\text{CO}_2$ 灭火的一条额外优点。", "水导电易触电损坏精密电路；CO₂ 汽化后不留残留物不损坏档案设备", 4, "text"),
        ],
        solution="燃烧三要素缺一即可灭火：$\\text{CO}_2$ 兼具降温（汽化吸热）与隔氧双重作用，且不导电无残留。",
        hints=[
            "提示1（燃烧三条件）：可燃物、与氧气接触、温度达到着火点。",
            "提示2（精准措辞）：只能说“降低温度至着火点以下”，绝不能说“降低着火点”！",
            "提示3（安全常识）：带电与油类火灾均禁用普通水扑救。",
        ],
    )


def _jc18_lab_iron_rust(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-18", stage="junior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="对照实验设计·三支试管探究铁生锈双条件与海洋防腐",
        stem="【实验创新·铁生锈探究】某小组设置三支洁净试管放置相同铁钉：A 管放干燥剂并密封；B 管放煮沸迅速冷却的蒸馏水浸没铁钉并覆盖植物油；C 管铁钉一半浸在蒸馏水中、一半露在空气中。",
        parts=[
            ("一周后仅 C 管水面交界处铁钉严重生锈，由 A 与 C 对比、B 与 C 对比分别得出铁生锈需要什么条件？", "铁生锈需同时接触水和氧气（A/C 证需水，B/C 证需氧气）", 6, "text"),
            ("说明 B 管中蒸馏水预先“煮沸并迅速冷却”及上层“覆盖植物油”的作用。", "煮沸除去水中溶解的氧气，植物油液封隔绝空气中氧气再次溶入", 4, "text"),
        ],
        solution="单一变量两两对照证实铁生锈是铁与 $\\text{O}_2$、$\\text{H}_2\\text{O}$ 共同作用的结果；破坏任一条件（刷漆、涂油、镀层）即可防锈。",
        hints=[
            "提示1（单一变量对照）：A 有氧无水、B 有水无氧、C 兼有水氧。",
            "提示2（气体溶解度）：气体溶解度随升温减小，煮沸能赶尽水中溶氧。",
            "提示3（防锈迁移）：涂漆涂油本质是隔绝水与氧气。",
        ],
    )


def _jc22_cross_stomach_acid(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-22", stage="junior", subject="chemistry", innovation_type="cross_discipline",
        context_carrier="化生医药跨学科·胃酸过多抗酸药中和反应与 pH 曲线",
        stem="【跨学科综合·抗酸药物】人体胃液主要含稀盐酸（$\\text{pH}\\approx 1.5$），胃酸过多引起胃痛时，医学常服用含 $\\text{Al(OH)}_3$ 或 $\\text{NaHCO}_3$ 的抗酸药物，而绝不能直接服用 $\\text{NaOH}$。",
        parts=[
            ("写出 $\\text{Al(OH)}_3$ 中和胃酸的化学方程式及酸碱中和反应的微观实质。", "Al(OH)₃+3HCl=AlCl₃+3H₂O；实质是 H⁺ 与 OH⁻ 结合生成 H₂O", 5, "text"),
            ("解释为何不能用 $\\text{NaOH}$ 治胃酸，以及胃溃疡（胃壁变薄）患者为何优先选 $\\text{Al(OH)}_3$ 而慎用 $\\text{NaHCO}_3$。", "NaOH 具有强腐蚀性会灼伤消化道；NaHCO₃ 与胃酸产生大量 CO₂ 气体易引起胃胀甚至胃穿孔", 5, "text"),
        ],
        solution="酸碱中和微观实质为 $\\text{H}^++\\text{OH}^-=\\text{H}_2\\text{O}$；用药必须兼顾安全性（禁强腐蚀碱）与副作用（胃溃疡避产气）。",
        hints=[
            "提示1（配平检查）：$\\text{Al(OH)}_3$ 含 3 个氢氧根，配 3 个 HCl 生成 3 个水。",
            "提示2（区分强弱碱）：烧碱 NaOH 强腐蚀，绝不可内服。",
            "提示3（产气风险）：碳酸氢钠遇酸放 $\\text{CO}_2$ 气体增加胃内压。",
        ],
        fig={"type": "titration_energy", "params": {}, "strict_match": True},
    )


def _jc24_lab_crude_salt(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-24", stage="junior", subject="chemistry", innovation_type="lab_innovation",
        context_carrier="精制实验顺序设计·粗盐去除 Ca²⁺、Mg²⁺、SO₄²⁻ 试剂次序",
        stem="【实验创新·粗盐精制】为除去粗盐水中可溶性杂质 $\\text{CaCl}_2$、$\\text{MgCl}_2$ 和 $\\text{Na}_2\\text{SO}_4$，需依次加入过量的 $\\text{BaCl}_2$、$\\text{NaOH}$、$\\text{Na}_2\\text{CO}_3$ 溶液，过滤后再加适量稀盐酸并蒸发。",
        parts=[
            ("指出加入顺序中 $\\text{Na}_2\\text{CO}_3$ 与 $\\text{BaCl}_2$ 的先后约束并说明理由。", "Na₂CO₃ 必须在 BaCl₂ 之后加入，以同步除去原 Ca²⁺ 和过量引入的 Ba²⁺", 5, "text"),
            ("说明“过滤”步骤为何必须安排在“加适量稀盐酸”之前。", "防止过量稀盐酸将滤渣中难溶的 CaCO₃、BaCO₃、Mg(OH)₂ 重新溶解回溶液", 5, "text"),
        ],
        solution="后加 $\\text{Na}_2\\text{CO}_3$ 一举除净 $\\text{Ca}^{2+}$ 与过量 $\\text{Ba}^{2+}$；必须先过滤除净沉淀，再加稀盐酸中和过量 $\\text{OH}^-$ 与 $\\text{CO}_3^{2-}$。",
        hints=[
            "提示1（一箭双雕）：$\\text{Na}_2\\text{CO}_3$ 既除钙又除过量钡，所以绝不能排在 $\\text{BaCl}_2$ 前面。",
            "提示2（最后才加酸）：稀盐酸负责清扫过量的碱和碳酸钠，若过滤前加酸会把沉淀全溶掉！",
            "提示3（挥发优势）：过量微量 HCl 在蒸发结晶时随水蒸气挥发不残留。",
        ],
    )


def _jc26_cross_water_purifier(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-26", stage="junior", subject="chemistry", innovation_type="cross_discipline",
        context_carrier="跨学科实践·自制便携净水器层级滤料功能与硬水鉴别",
        stem="【跨学科实践·自制净水器】项目式学习中同学们用矿泉水瓶自上而下依次铺设小卵石、石英砂、活性炭和蓬松棉制作简易净水器，净化浑浊河水。",
        parts=[
            ("分别说明石英砂与活性炭在净水器中的核心作用（注明物理变化还是化学变化）。", "石英砂过滤不溶性泥沙杂质，活性炭利用疏松多孔结构吸附色素与异味；均属于物理变化", 5, "text"),
            ("经过该简易净水器得到的澄清滤液是否为纯净物？写出鉴别硬水与软水的常用试剂及现象。", "不是纯净物（仍含可溶性钙镁矿物质）；加肥皂水振荡，泡沫多浮渣少为软水，泡沫少浮渣多为硬水", 5, "text"),
        ],
        solution="过滤与吸附均不能除去可溶性离子故所得为混合物；生活常用肥皂水辨硬软水，煮沸可降低硬水硬度。",
        hints=[
            "提示1（粒径由粗到细）：小卵石→石英砂→活性炭逐级拦截防堵塞。",
            "提示2（净水程度排序）：静置 < 过滤 < 吸附 < 蒸馏（仅蒸馏得纯水）。",
            "提示3（肥皂水判据）：软水泡沫多，硬水浮渣多。",
        ],
    )


def _jc05_open_metal_activity(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JC-05", stage="junior", subject="chemistry", innovation_type="open_ended",
        context_carrier="开放性实验方案·验证 Fe、Cu、Ag 三种金属活动性顺序",
        stem="【开放性试题·金属活动性验证】现有铁丝、铜丝、银丝以及硫酸亚铁溶液、硫酸铜溶液、硝酸银溶液若干，请仅选 3 种试剂（“两金夹一盐”或“两盐夹一金”）一次性验证 $\\text{Fe}>\\text{Cu}>\\text{Ag}$。",
        parts=[
            ("写出你设计的“两金夹一盐”或“两盐夹一金”试剂组合（任选一套）。", "铁丝、银丝、硫酸铜溶液（或铜丝、硫酸亚铁溶液、硝酸银溶液）", 5, "text"),
            ("描述按你所选方案实验时观察到的关键现象及对应结论。", "铁丝表面析出红色固体溶液变浅绿证 Fe>Cu，银丝无现象证 Cu>Ag（或铜丝在硝酸银中析出银白色固体溶液变蓝证 Cu>Ag，在硫酸亚铁中无现象证 Fe>Cu）", 5, "text"),
        ],
        solution="按活动性排序取中间金属配两端盐，或取两端金属配中间盐，均只需两次对比即可完整确定 $\\text{Fe}>\\text{Cu}>\\text{Ag}$。",
        hints=[
            "提示1（排序选中间）：先排顺序 Fe > Cu > Ag，抓中间元素 Cu。",
            "提示2（黄金法则）：“两金夹一盐”（Fe、Ag + $\\text{CuSO}_4$）或“两盐夹一金”（Cu + $\\text{FeSO}_4$、$\\text{AgNO}_3$）。",
            "提示3（现象写完整）：别漏写溶液颜色变化（浅绿/蓝色）。",
        ],
    )


CHEMISTRY_EXTRA_GENERATORS: list[tuple[str, str, str, str, Any]] = [
    # Senior Chemistry (+23)
    ("senior", "chemistry", "SC-01", "lab_innovation", _sc01_lab_std_sol),
    ("senior", "chemistry", "SC-02", "open_ended", _sc02_open_ion_coexist),
    ("senior", "chemistry", "SC-03", "tech_context", _sc03_tech_space_hydrazine),
    ("senior", "chemistry", "SC-04", "open_ended", _sc04_open_al_fe_sep),
    ("senior", "chemistry", "SC-05", "tech_context", _sc05_tech_semiconductor_periodic),
    ("senior", "chemistry", "SC-06", "tech_context", _sc06_tech_co2_methanol),
    ("senior", "chemistry", "SC-07", "open_ended", _sc07_open_salt_ph),
    ("senior", "chemistry", "SC-08", "new_definition", _sc08_new_def_na_battery),
    ("senior", "chemistry", "SC-09", "tech_context", _sc09_tech_biodegradable_pla),
    ("senior", "chemistry", "SC-10", "lab_innovation", _sc10_lab_iodometric_vc),
    ("senior", "chemistry", "SC-12", "tech_context", _sc12_tech_space_o2_gen),
    ("senior", "chemistry", "SC-14", "tech_context", _sc14_tech_pcb_etch),
    ("senior", "chemistry", "SC-15", "cross_discipline", _sc15_cross_acid_rain_bio),
    ("senior", "chemistry", "SC-16", "new_definition", _sc16_new_def_vsepr_hybrid),
    ("senior", "chemistry", "SC-17", "tech_context", _sc17_tech_perovskite_cell),
    ("senior", "chemistry", "SC-18", "tech_context", _sc18_tech_hydrogen_bond_energy),
    ("senior", "chemistry", "SC-19", "lab_innovation", _sc19_lab_rate_control),
    ("senior", "chemistry", "SC-21", "cross_discipline", _sc21_cross_blood_buffer),
    ("senior", "chemistry", "SC-23", "tech_context", _sc23_tech_heavy_metal_treat),
    ("senior", "chemistry", "SC-24", "lab_innovation", _sc24_lab_rust_cathode),
    ("senior", "chemistry", "SC-26", "tech_context", _sc26_tech_aspirin_naoh),
    ("senior", "chemistry", "SC-29", "open_ended", _sc29_open_lithium_purify),
    ("senior", "chemistry", "SC-30", "lab_innovation", _sc30_lab_back_titration),
    # Junior Chemistry (+15)
    ("junior", "chemistry", "JC-01", "new_definition", _jc01_new_def_valence_clean),
    ("junior", "chemistry", "JC-02", "tech_context", _jc02_tech_methanol_rocket),
    ("junior", "chemistry", "JC-04", "tech_context", _jc04_tech_salt_lake_curve),
    ("junior", "chemistry", "JC-05", "open_ended", _jc05_open_metal_activity),
    ("junior", "chemistry", "JC-06", "open_ended", _jc06_open_acid_base_id),
    ("junior", "chemistry", "JC-07", "open_ended", _jc07_open_impure_remove),
    ("junior", "chemistry", "JC-08", "tech_context", _jc08_tech_caco3_curve),
    ("junior", "chemistry", "JC-10", "lab_innovation", _jc10_lab_o2_content),
    ("junior", "chemistry", "JC-13", "tech_context", _jc13_tech_space_water_electro),
    ("junior", "chemistry", "JC-16", "tech_context", _jc16_tech_co_cuo),
    ("junior", "chemistry", "JC-17", "cross_discipline", _jc17_cross_fire_safety),
    ("junior", "chemistry", "JC-18", "lab_innovation", _jc18_lab_iron_rust),
    ("junior", "chemistry", "JC-22", "cross_discipline", _jc22_cross_stomach_acid),
    ("junior", "chemistry", "JC-24", "lab_innovation", _jc24_lab_crude_salt),
    ("junior", "chemistry", "JC-26", "cross_discipline", _jc26_cross_water_purifier),
]
