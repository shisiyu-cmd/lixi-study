from __future__ import annotations

import random
from typing import Any

from ..common import mb, mk, mp, sq
from .base import _innov

# ==============================================================================
# 3. 化学创新题 (10 套: 碳中和电催化 / 锂电回收工艺 / 微型实验 / 开放性推理)
# ==============================================================================


def _inn_sc_co2_electrocatalysis(rng: random.Random) -> dict[str, Any]:
    """前沿科技：碳中和 CO2 电催化还原制甲酸/乙烯"""
    n_mol = rng.choice([1, 2, 3])
    e_mol = 2 * n_mol
    item = mb(
        "【前沿科技·碳中和电催化】我国科研团队研发单原子铜基催化剂，在酸性电解质中利用光伏绿电将 $\\text{CO}_2$ 电催化还原为甲酸（$\\text{HCOOH}$），实现碳资源高值化利用。",
        [
            sq("在电解池中，$\\text{CO}_2$ 转化为 $\\text{HCOOH}$ 发生____（填“氧化”或“还原”）反应，应在____极（填“阴”或“阳”）进行。", "还原; 阴", 4, "text"),
            sq("写出 $\\text{CO}_2$ 中碳元素的化合价为 $+4$，甲酸 $\\text{HCOOH}$ 中碳元素的化合价为____（填整数）。", "2", 3, "number"),
            sq(f"若电路中生成 ${n_mol}\\text{{ mol}}$ 甲酸（假设法拉第效率 100%），则外电路转移电子的物质的量为____ mol。", str(e_mol), 3, "number"),
        ],
        f"CO₂(+4) -> HCOOH(+2) 得 2e⁻，发生还原反应在阴极进行；生成 {n_mol} mol HCOOH 转移 {e_mol} mol 电子。",
        tags=["科技情境建模", "宏观辨识与微观探析"],
        fig={"type": "electrochem", "params": {}, "strict_match": True},
    )
    return _innov(
        item,
        code="SC-08",
        stage="senior",
        subject="chemistry",
        innovation_type="tech_context",
        context_carrier="碳中和前沿·CO₂电催化还原制甲酸",
        scaffolding_hints=[
            "提示1（判化合价）：HCOOH 中 H 为 +1、O 为 -2，由化合价代数和为 0 算出 C 为 +2。",
            "提示2（判电极）：化合价从 +4 降到 +2 是得电子还原反应，电解池中还原反应永远发生在阴极。",
            "提示3（电子守恒）：每生成 1 mol HCOOH 降 2 价转移 2 mol 电子，乘以生成摩尔数即可。",
        ],
    )


def _inn_sc_lithium_recycle(rng: random.Random) -> dict[str, Any]:
    """真实工业流程：废旧磷酸铁锂电池正极材料湿法回收"""
    item = mb(
        "【真实化工流程·锂电回收】从废旧 $\\text{LiFePO}_4$ 电池正极粉回收锂与铁的绿色工艺流程如下：正极粉 $\\xrightarrow{\\text{稀}\\text{H}_2\\text{SO}_4 + \\text{H}_2\\text{O}_2\\text{ 酸浸}}$ 滤液（含 $\\text{Li}^+, \\text{Fe}^{3+}, \\text{H}_2\\text{PO}_4^-$） $\\xrightarrow{\\text{调 pH 沉铁}}$ $\\text{FePO}_4\\downarrow$ + 含锂滤液 $\\xrightarrow{\\text{Na}_2\\text{CO}_3}$ $\\text{Li}_2\\text{CO}_3\\downarrow$。",
        [
            sq("酸浸时加入 $\\text{H}_2\\text{O}_2$ 的作用是将 $+2$ 价铁氧化为 $+3$ 价，该过程中 $\\text{H}_2\\text{O}_2$ 作____（填“氧化剂”或“还原剂”）。", "氧化剂", 3, "text"),
            sq("为提高正极粉的酸浸速率，工业上可采取的一条措施是____（写 1 条即可，如粉碎/适当升温/搅拌）。", "粉碎", 2, "text"),
            sq("写出沉锂步骤生成 $\\text{Li}_2\\text{CO}_3$ 沉淀的离子方程式 $2\\text{Li}^+ + \\text{CO}_3^{2-} = \\text{Li}_2\\text{CO}_3\\downarrow$ 中 $\\text{Li}^+$ 的化学计量数为____。", "2", 3, "number"),
        ],
        "H₂O₂ 将 Fe²⁺ 氧化为 Fe³⁺ 作氧化剂；粉碎/搅拌/适当升温提高浸出率（注意温度不可过高防 H₂O₂ 分解）；沉锂离子方程式 Li⁺ 系数为 2。",
        tags=["科技情境建模", "证据推理与模型认知"],
    )
    return _innov(
        item,
        code="SC-04",
        stage="senior",
        subject="chemistry",
        innovation_type="tech_context",
        context_carrier="新能源循环经济·废旧磷酸铁锂电池回收流程",
        scaffolding_hints=[
            "提示1（氧化还原角色）：把别人化合价升高的物质自身得电子降价，作氧化剂。",
            "提示2（化工提速套路）：固液反应提速四大法宝：粉碎增大接触面积、搅拌、适当提高酸浓度、适当升温（含 H₂O₂ 时不能高温）。",
            "提示3（电荷守恒）：Li⁺ 带 +1 电荷，CO₃²⁻ 带 -2 电荷，配平需要 2 个 Li⁺。",
        ],
    )


def _inn_sc_nano_catalyst(rng: random.Random) -> dict[str, Any]:
    """前沿新材料·纳米催化剂降低活化能与平衡移动辨析"""
    ea1 = rng.choice([120, 150])
    ea2 = rng.choice([65, 80])
    diff = ea1 - ea2
    item = mk(
        f"【前沿材料·纳米催化】在合成氨新体系中，某双金属纳米催化剂将反应正反应活化能由 $E_{{a1}}={ea1}\\text{{ kJ/mol}}$ 降低至 $E_{{a2}}={ea2}\\text{{ kJ/mol}}$。求加入该催化剂后，正反应活化能降低的数值（单位 kJ/mol，并思考其是否改变反应焓变 $\\Delta H$）。",
        diff,
        f"活化能降低值 $\\Delta E_a = {ea1} - {ea2} = {diff}\\text{{ kJ/mol}}$；催化剂同等程度降低正逆反应活化能，**不改变**反应焓变 $\\Delta H$ 与化学平衡常数 $K$。",
        [ea1 + ea2, ea2, diff // 2],
        unit="kJ/mol",
        fig={"type": "titration_energy", "params": {}, "strict_match": True},
        tags=["科技情境建模", "变化观念与平衡思想"],
    )
    return _innov(
        item,
        code="SC-07",
        stage="senior",
        subject="chemistry",
        innovation_type="tech_context",
        context_carrier="新材料催化·活化能与反应历程曲线",
        scaffolding_hints=[
            "提示1（看图识量）：活化能是反应物能量到过渡态峰顶的高度差。",
            "提示2（避坑核心）：催化剂只改路径降峰高，不改起点和终点，所以 ΔH 与平衡转化率都不变。",
            "提示3（计算）：直接用原活化能减去催化后活化能即可。",
        ],
    )


def _inn_sc_lab_micro_cl2(rng: random.Random) -> dict[str, Any]:
    """化学实验创新·微型一体化装置制氯气与尾气安全评价"""
    item = mb(
        "【实验创新·绿色微型实验】为减少传统 $\\text{Cl}_2$ 制备实验的有毒气体泄漏，某同学改用带支管具支试管（内放 $\\text{KMnO}_4$ 固体与浓盐酸常温反应）串联湿润淀粉-KI 试纸与 $\\text{NaOH}$ 棉球进行微型实验。",
        [
            sq("与 $\\text{MnO}_2$ 和浓盐酸共热相比，改用 $\\text{KMnO}_4$ 的突出优点是____（填“无需加热”或“不产生气体”）。", "无需加热", 3, "text"),
            sq("通入 $\\text{Cl}_2$ 后湿润淀粉-KI 试纸变为____色，证明氧化性 $\\text{Cl}_2 > \\text{I}_2$。", "蓝", 2, "text"),
            sq("尾气 $\\text{NaOH}$ 棉球吸收 $\\text{Cl}_2$ 生成 $\\text{NaCl}$、$\\text{NaClO}$ 和水，该反应中氧化剂与还原剂的物质的量之比为____（填整数）。", "1", 3, "number"),
        ],
        "KMnO₄ 氧化性更强无需加热即可制 Cl₂；Cl₂ 置换出 I₂ 使淀粉变蓝；Cl₂ 与 NaOH 歧化反应中氧化剂与还原剂均为 Cl₂ 且比例 1:1。",
        tags=["实验创新设计", "科学探究与创新意识"],
        fig={"type": "gas_apparatus", "params": {"gas": "CL2"}, "strict_match": True},
    )
    return _innov(
        item,
        code="SC-13",
        stage="senior",
        subject="chemistry",
        innovation_type="lab_innovation",
        context_carrier="绿色化学·微型氯气制取与性质一体化实验",
        scaffolding_hints=[
            "提示1（反应条件）：KMnO₄ 是强氧化剂，与浓盐酸常温即可剧烈产生 Cl₂，省去了酒精灯加热。",
            "提示2（特征现象）：Cl₂ 把 I⁻ 氧化为 I₂，碘单质遇淀粉立刻显蓝色。",
            "提示3（歧化配平）：Cl₂ + 2NaOH = NaCl(-1) + NaClO(+1) + H₂O，一升一降各占一半，比值为 1。",
        ],
    )


def _inn_sc_open_buffer_choice(rng: random.Random) -> dict[str, Any]:
    """化学开放性推理·工业除杂试剂自主选择"""
    item = mp(
        "【开放性试题·除杂方案设计】在精制 $\\text{CuSO}_4$ 溶液时，溶液中混有少量 $\\text{Fe}^{3+}$ 杂质。已知 $\\text{Fe}^{3+}$ 完全沉淀的 pH 为 3.2，$\\text{Cu}^{2+}$ 开始沉淀的 pH 为 4.7。",
        [
            sq("为将溶液 pH 调至 3.2~4.7 使 $\\text{Fe}^{3+}$ 沉淀且不引入新杂质，请写出 1 种可选用的固体试剂化学式（如 $\\text{CuO}$、$\\text{Cu(OH)}_2$、$\\text{CuCO}_3$ 任写其一）。", "CuO", 4, "text", rubric=[("写出不引入新杂质的含铜碱性氧化物/氢氧化物/碳酸盐", 4)]),
            sq("请从化学平衡移动角度简述加入所选固体能促使 $\\text{Fe}^{3+}$ 转化为 $\\text{Fe(OH)}_3$ 沉淀的原理。", "消耗 H⁺ 使 Fe³⁺+3H₂O⇌Fe(OH)₃+3H⁺ 水解平衡正向移动", 5, "manual", rubric=[("写出 Fe³⁺ 水解平衡", 2), ("说明固体消耗 H⁺ 促进水解平衡正移", 3)]),
        ],
        "可选 CuO、Cu(OH)₂、CuCO₃ 或 Cu₂(OH)₂CO₃，均只引入目标阳离子 Cu²⁺ 并消耗 H⁺ 促进 Fe³⁺ 水解沉淀。",
        tags=["开放性试题", "变化观念与平衡思想"],
    )
    return _innov(
        item,
        code="SC-22",
        stage="senior",
        subject="chemistry",
        innovation_type="open_ended",
        context_carrier="化工除杂·试剂开放选择与水解平衡",
        scaffolding_hints=[
            "提示1（不引新杂原则）：溶液本来就含 Cu²⁺ 和 SO₄²⁻，所以调 pH 消耗 H⁺ 的试剂只能含 Cu 元素和 O/H/CO₃。",
            "提示2（写出水解平衡）：Fe³⁺ + 3H₂O ⇌ Fe(OH)₃ + 3H⁺。",
            "提示3（勒夏特列原理）：CuO 消耗右边的 H⁺，平衡向右移动生成红褐色 Fe(OH)₃ 沉淀。",
        ],
    )


def _inn_sc_new_def_atom_economy(rng: random.Random) -> dict[str, Any]:
    """新定义·绿色化学原子利用率计算"""
    item = mk(
        "【新定义·原子经济性】绿色化学定义“原子利用率”$=\\dfrac{\\text{目标产物的相对分子质量}}{\\text{全部反应物的相对分子质量之和}}\\times 100\\%$。工业上用乙烯与水加成制乙醇：$\\text{C}_2\\text{H}_4 + \\text{H}_2\\text{O} \\xrightarrow{\\text{催化剂}} \\text{C}_2\\text{H}_5\\text{OH}$，求该路线的原子利用率（单位 %）。",
        100,
        "加成反应所有反应物原子全部进入目标产物乙醇中，无副产物，原子利用率为 $\\dfrac{46}{28+18}\\times 100\\% = 100\\%$。",
        [60, 75, 85],
        unit="%",
        fig={"type": "organic_skeletal", "params": {"molecule": "ethanol"}, "strict_match": True},
        tags=["新定义探究", "科学态度与责任"],
    )
    return _innov(
        item,
        code="SC-27",
        stage="senior",
        subject="chemistry",
        innovation_type="new_definition",
        context_carrier="绿色化学·原子利用率新定义",
        scaffolding_hints=[
            "提示1（识别反应类型）：化合反应和加成反应只有一种产物，没有副产物。",
            "提示2（代定义验算）：C₂H₄=28，H₂O=18，目标产物乙醇 C₂H₅OH=46。",
            "提示3（结论）：46 / (28+18) × 100% = 100%，这正是绿色化学追求的理想反应。",
        ],
    )


def _inn_sc_cross_bio_rq(rng: random.Random) -> dict[str, Any]:
    """跨学科（化生融合）：呼吸商 RQ 与葡萄糖氧化计量"""
    item = mk(
        "【跨学科·化生融合】生物学与化学中定义呼吸商 $\\text{RQ}=\\dfrac{\\text{释放}\\text{CO}_2\\text{的物质的量}}{\\text{消耗}\\text{O}_2\\text{的物质的量}}$。已知葡萄糖完全有氧氧化方程式 $\\text{C}_6\\text{H}_{12}\\text{O}_6 + 6\\text{O}_2 \\to 6\\text{CO}_2 + 6\\text{H}_2\\text{O}$，求以葡萄糖为唯一底物有氧呼吸时的呼吸商 $\\text{RQ}$。",
        1,
        "由化学计量数可知消耗 6 mol O₂ 恰好生成 6 mol CO₂，故 $\\text{RQ}=\\dfrac{6}{6}=1$（而脂肪因氢氧比高，完全氧化时 RQ≈0.7）。",
        [0.7, 1.5, 2],
        tags=["跨学科综合", "生命观念"],
    )
    return _innov(
        item,
        code="SC-01",
        stage="senior",
        subject="chemistry",
        innovation_type="cross_discipline",
        context_carrier="化生交叉·细胞有氧呼吸商 RQ 定量计算",
        scaffolding_hints=[
            "提示1（看计量数）：化学方程式的系数之比就等于气体的物质的量之比。",
            "提示2（代入定义）：分子取 CO₂ 系数 6，分母取 O₂ 系数 6。",
            "提示3（拓展联想）：若底物换成脂肪（C/H 比例高、含氧少），耗氧多产 CO₂ 少，RQ 会小于 1。",
        ],
    )


def _inn_jc_carbon_capture(rng: random.Random) -> dict[str, Any]:
    """中考科技情境：太空空间站“萨巴蒂尔”CO2 再生系统"""
    m_co2 = rng.choice([44, 88])
    m_h2o = m_co2 * 36 // 44
    item = mk(
        f"【中考科技情境·天宫空间站】我国空间站生命保障系统利用“萨巴蒂尔反应”将航天员呼出的 $\\text{{CO}}_2$ 转化为再生水：$\\text{{CO}}_2 + 4\\text{{H}}_2 \\xrightarrow{{\\text{{催化剂}}}} \\text{{CH}}_4 + 2\\text{{H}}_2\\text{{O}}$。若处理 ${m_co2}\\text{{ g}}$ 二氧化碳，理论上可生成水的质量是多少（单位 g）？",
        m_h2o,
        f"相对分子质量：$\\text{{CO}}_2=44$，$2\\text{{H}}_2\\text{{O}}=36$。处理 ${m_co2}\\text{{ g}}$ 二氧化碳可生成水 $\\dfrac{{{m_co2}}}{{44}}\\times 36={m_h2o}\\text{{ g}}$。",
        [m_h2o // 2, m_co2, m_h2o + 18],
        unit="g",
        tags=["科技情境建模", "定量计算"],
    )
    return _innov(
        item,
        code="JC-05",
        stage="junior",
        subject="chemistry",
        innovation_type="tech_context",
        context_carrier="天宫空间站·CO₂循环再生水系统",
        scaffolding_hints=[
            "提示1（抓核心方程式）：背景是空间站，但计算只依赖题干给出的配平方程式。",
            "提示2（找质量比）：1 份 CO₂（44）对应 2 份 H₂O（2×18=36），别漏乘系数 2！",
            "提示3（列比例）：44 : 36 = m(CO₂) : m(H₂O)。",
        ],
    )


def _inn_jc_lab_o2_safety(rng: random.Random) -> dict[str, Any]:
    """中考实验创新：便携家用制氧机双仓原理与安全评价"""
    item = mb(
        "【中考实验创新·便携制氧机】某家用简易制氧机分为反应仓（放入过碳酸钠固体与 $\\text{MnO}_2$，加水产生 $\\text{O}_2$）和加湿过滤仓（盛有适量蒸馏水，氧气经长导管通入水中鼓泡再由短导管输出）。",
        [
            sq("反应仓中 $\\text{MnO}_2$ 在过氧化氢分解制氧中的作用是____（填“催化剂”或“反应物”）。", "催化剂", 2, "text"),
            sq("氧气通过加湿过滤仓时，除了湿润氧气，还能通过观察____来判断氧气的输出速率。", "气泡速率", 3, "text"),
            sq("若将加湿仓的长短导管接反（短进长出），会引发的安全问题是____（填“水被压出”或“停止反应”）。", "水被压出", 3, "text"),
        ],
        "MnO₂ 起催化作用加快分解；通过水中产生气泡的快慢观测供氧速率；若短进长出，仓内气压增大将把水从长导管压出。",
        tags=["实验创新设计", "生活应用"],
        fig={"type": "gas_apparatus", "params": {"gas": "O2"}, "strict_match": True},
    )
    return _innov(
        item,
        code="JC-03",
        stage="junior",
        subject="chemistry",
        innovation_type="lab_innovation",
        context_carrier="中考真题热点·家用便携制氧机装置剖析",
        scaffolding_hints=[
            "提示1（迁移洗气瓶）：加湿过滤仓本质就是实验室里的万能洗气瓶，洗气/加湿必须“长进短出”。",
            "提示2（观察功能）：气体无色无味，通过水鼓泡可以把看不见的气流变成直观的气泡快慢。",
            "提示3（逆向思考）：如果短管进气，气体会把水面往下压，把水从插在水底的长管里顶出来！",
        ],
    )


def _inn_sc_open_equilibrium_shift(rng: random.Random) -> dict[str, Any]:
    """化学开放性设问：工业合成甲醇增产策略"""
    item = mp(
        "【开放性试题·绿色甲醇合成】利用 $\\text{CO}_2$ 加氢合成绿色甲醇：$\\text{CO}_2(g) + 3\\text{H}_2(g) \\rightleftharpoons \\text{CH}_3\\text{OH}(g) + \\text{H}_2\\text{O}(g)\\quad \\Delta H < 0$。",
        [
            sq("从化学平衡移动原理出发，写出 2 条既能提高 $\\text{CO}_2$ 平衡转化率又能加快或保持较快反应速率的合理工业调控措施（开放作答）。", "增大压强；适当提高 H₂/CO₂ 投料比；及时分离产物甲醇和水", 5, "manual", rubric=[("提出增压/提高H₂比例/分离产物等正确策略", 3), ("避免只答单纯降温而忽略速率过慢的矛盾", 2)]),
            sq("在恒容密闭容器中，若初始按 $n(\\text{CO}_2):n(\\text{H}_2)=1:3$ 投料，下列能说明反应达到平衡的是：压强不再变化（填“是”或“否”）。", "是", 3, "text", rubric=[("前后气体分子数 4!=2，恒容压强不变说明达平衡", 3)]),
        ],
        "该反应为气体分子数减小（4→2）的放热反应，增压、增大 H₂ 比例或及时分离产物均促进正移；恒容下气体总物质的量随反应变化，故压强不变可作平衡判据。",
        tags=["开放性试题", "变化观念与平衡思想"],
    )
    return _innov(
        item,
        code="SC-06",
        stage="senior",
        subject="chemistry",
        innovation_type="open_ended",
        context_carrier="碳捕集制绿色甲醇·开放工业条件优化",
        scaffolding_hints=[
            "提示1（看分子数变化）：左边 1+3=4 份气体，右边 1+1=2 份气体，增压既提速率又促平衡右移。",
            "提示2（工业思维）：单纯降温虽有利放热反应平衡右移，但速率太慢，常配合高效催化剂与适中温度。",
            "提示3（平衡判据）：变量不变即平衡——恒容时总物质的量变化，因此总压强是变量。",
        ],
    )
