from __future__ import annotations

import random
from typing import Any

from ..common import mb, mk, mp, sq
from .base import _innov

# ==============================================================================
# 4. 生物创新题 (11 套: 生态修复 / 基因编辑 / 合成生物学 / 实验设计 / 开放推理)
# ==============================================================================


def _inn_sb_ecological_restoration(rng: random.Random) -> dict[str, Any]:
    """2024-2026 生态热点：退化荒山/矿区生态修复工程设计"""
    item = mp(
        "【真实情境·退化荒山生态修复】某采矿废弃荒山存在水土流失与重金属污染。生态修复团队拟分阶段重建森林生态系统，优先引入本土耐旱固氮灌木与富集重金属草本植物，并构建“林下养禽—沼气池—果园”循环模式。",
        [
            sq("废弃矿山在人工干预下逐步演替为森林，该过程属于____演替（填“初生”或“次生”），人类活动改变了演替的____。", "次生; 速度和方向", 4, "text", rubric=[("判断为次生演替", 2), ("答出速度和方向", 2)]),
            sq("【生态工程原理】优先选用本土耐旱植物而非盲目引进外来速生树种，主要体现了生态工程的____原理（填“协调”或“整体”），可避免生物入侵风险。", "协调", 3, "text", rubric=[("答出协调原理", 3)]),
            sq("【开放性设问】从能量流动与物质循环角度，说明“林下养禽—沼气池—果园”模式为什么能提高经济效益并减少污染。", "实现能量多级利用提高利用率；沼渣沼液还田实现物质循环再生，减少化肥与粪污排放", 5, "manual", rubric=[("答出能量多级利用（注意不能说提高传递效率）", 3), ("答出物质循环再生减少环境污染", 2)]),
        ],
        "保留原有土壤条件的荒山演替属次生演替；本土适配体现协调原理；循环农业实现能量多级利用与物质循环再生。",
        tags=["科技情境建模", "社会责任"],
        fig={"type": "ecosystem_pyramid", "params": {}, "strict_match": True},
    )
    return _innov(
        item,
        code="SB-28",
        stage="senior",
        subject="biology",
        innovation_type="tech_context",
        context_carrier="生态文明·退化矿山生态修复与循环农业",
        scaffolding_hints=[
            "提示1（演替类型）：只要保留了原有土壤条件或植物繁殖体，就属于次生演替。",
            "提示2（高频踩坑预警）：生态农业能提高“能量利用率”，但绝不能写成提高“相邻营养级间的能量传递效率”！",
            "提示3（原理辨析）：生物与当地环境适应、不超环境容纳量对应“协调”原理。",
        ],
    )


def _inn_sb_crispr_breeding(rng: random.Random) -> dict[str, Any]:
    """前沿科技·CRISPR-Cas9 基因编辑抗病水稻育种"""
    item = mb(
        "【前沿科技·CRISPR 基因编辑】科研人员利用 CRISPR-Cas9 系统精准敲除水稻的感病基因 $S$（隐性纯合 $ss$ 表现抗病），获得杂合编辑植株 $Ss$，将其自交选育稳定遗传的抗病新品种。",
        [
            sq("Cas9 蛋白在向导 RNA（gRNA）引导下特异性切割靶 DNA 的磷酸二酯键，其功能类似于传统基因工程中的____酶。", "限制", 3, "text"),
            sq("若将基因型为 $Ss$ 的编辑水稻自交，子代中表现为抗病（$ss$）的个体比例为____%（填整数）。", "25", 3, "number"),
            sq("与传统诱变育种相比，CRISPR 基因编辑最显著的优势是能实现____（填“定向改造”或“随机突变”）。", "定向改造", 3, "text"),
        ],
        "Cas9 切割特定 DNA 序列类似限制性内切核酸酶；Ss 自交后代 ss 占 1/4=25%；基因编辑可定向精准改造靶基因。",
        tags=["科技情境建模", "科学思维"],
    )
    return _innov(
        item,
        code="SB-06",
        stage="senior",
        subject="biology",
        innovation_type="tech_context",
        context_carrier="生物育种前沿·CRISPR-Cas9 精准基因编辑",
        scaffolding_hints=[
            "提示1（类比工具酶）：能识别特定核苷酸序列并切开磷酸二酯键的工具酶是限制酶。",
            "提示2（分离定律）：Ss 自交后代基因型比例 SS:Ss:ss = 1:2:1，隐性纯合抗病占 1/4。",
            "提示3（核心优势）：诱变育种是不定向的，基因工程/基因编辑的核心优势是定向改造。",
        ],
    )


def _inn_sb_lab_enzyme_design(rng: random.Random) -> dict[str, Any]:
    """生物实验创新设计：自主设计对照实验验证新型抑制剂类型"""
    item = mp(
        "【实验创新设计·酶抑制机制探究】已知某物质 X 可抑制淀粉酶活性。有两种假说：假说一（竞争性抑制，与底物竞争活性中心，增大底物浓度可解除抑制）；假说二（非竞争性抑制，改变酶空间结构，增大底物浓度无法解除抑制）。",
        [
            sq("写出本验证实验的自变量和需要保持相同且适宜的 2 项无关变量。", "自变量：底物（淀粉）浓度及是否加入物质 X；无关变量：温度、pH、酶浓度、反应时间", 4, "manual", rubric=[("指出自变量为底物浓度与物质X有无", 2), ("写出温度/pH/酶量等2项无关变量", 2)]),
            sq("简述实验设计思路，并预测支持“假说一（竞争性抑制）”的预期实验结果。", "设置加 X 与不加 X 两组，在梯度递增的高底物浓度下测反应速率；若底物足够高时加 X 组最大速率趋近对照组，则支持假说一", 6, "manual", rubric=[("设计对照+梯度增大底物浓度", 3), ("准确写出高底物浓度下抑制被解除的预期结果", 3)]),
        ],
        "通过不断增大底物浓度观察酶促反应最大速率能否恢复到无抑制剂水平，即可区分竞争性与非竞争性抑制。",
        tags=["实验创新设计", "科学探究"],
    )
    return _innov(
        item,
        code="SB-02",
        stage="senior",
        subject="biology",
        innovation_type="lab_innovation",
        context_carrier="新高考高频实验设计·竞争性/非竞争性酶抑制区分",
        scaffolding_hints=[
            "提示1（抓假说差异点）：两个假说的唯一分水岭是“高浓度底物能不能把抑制剂挤走”。",
            "提示2（控制变量）：自变量就是底物浓度梯度 + 是否加 X；温度、pH、酶量必须严格等量且适宜。",
            "提示3（写预期结果）：结论要与假说一一对应——“若……则支持假说一”。",
        ],
    )


def _inn_sb_new_def_synbio_toggle(rng: random.Random) -> dict[str, Any]:
    """新定义·合成生物学双稳态基因开关（负反馈与正反馈）"""
    item = mb(
        "【新定义·合成生物学基因开关】科研人员在大肠杆菌中构建人工“基因拨动开关”：基因 A 表达的阻遏蛋白 $P_A$ 抑制基因 B 的转录，基因 B 表达的阻遏蛋白 $P_B$ 抑制基因 A 的转录（双向互抑）。",
        [
            sq("当向培养基加入诱导剂使蛋白 $P_A$ 失活时，基因 B 的转录水平会____（填“升高”或“降低”）。", "升高", 3, "text"),
            sq("基因 B 表达增强产生大量 $P_B$ 后，会进一步____（填“促进”或“抑制”）基因 A 的表达，从而把细胞锁定在“高 B 低 A”状态。", "抑制", 3, "text"),
            sq("上述“双重负调控导致状态被持续放大并锁定”的调控机制在系统效应上等价于____反馈（填“正”或“负”）。", "正", 3, "text"),
        ],
        "P_A 失活解除对 B 的抑制→B 表达升高→P_B 增多进一步抑制 A→状态自我维持锁定，两重抑制叠加呈现正反馈双稳态效应。",
        tags=["新定义探究", "生命观念"],
    )
    return _innov(
        item,
        code="SB-05",
        stage="senior",
        subject="biology",
        innovation_type="new_definition",
        context_carrier="合成生物学·人工基因拨动开关",
        scaffolding_hints=[
            "提示1（顺着箭头推）：P_A 原本压着 B，现在 P_A 失活了，B 被解放所以转录升高。",
            "提示2（第二步链式反应）：B 升高产生更多 P_B，而 P_B 专门压制 A，于是 A 更低。",
            "提示3（负负得正）：A 越低 → B 越高 → A 更低，变化被持续放大并锁定，这属于正反馈。",
        ],
    )


def _inn_sb_open_gene_location(rng: random.Random) -> dict[str, Any]:
    """生物开放性遗传推理：一次杂交实验定位基因在常染色体还是 X 染色体"""
    item = mp(
        "【开放性遗传设计】已知果蝇红眼对白眼为显性，控制该性状的基因可能位于常染色体上，也可能仅位于 X 染色体上。实验室现有纯合红眼雌雄、纯合白眼雌雄果蝇若干。",
        [
            sq("请设计**一次杂交实验**来判断该基因的位置，写出你选用的亲本表现型组合（雌 × 雄）。", "白眼雌蝇 × 红眼雄蝇（隐雌 × 显雄）", 4, "text", rubric=[("选出唯一最优组合：白眼雌 × 红眼雄", 4)]),
            sq("请分别写出支持“位于常染色体上”和“仅位于 X 染色体上”的预期子一代（$F_1$）表现型结果。", "若 F1 雌雄全为红眼，则在常染色体上；若 F1 雌蝇全为红眼、雄蝇全为白眼，则仅位于 X 染色体上", 6, "manual", rubric=[("写出常染色体预期结果：雌雄均红眼", 3), ("写出伴 X 预期结果：雌红雄白交叉遗传", 3)]),
        ],
        "经典“隐雌 × 显雄”一次杂交即可区分：若在 X 染色体上，$X^a X^a \\times X^A Y \\to X^A X^a$（雌红）、$X^a Y$（雄白）；若在常染色体上，$aa \\times AA \\to Aa$（雌雄全红）。",
        tags=["开放性试题", "科学思维"],
        fig={"type": "pedigree", "params": {}, "strict_match": True},
    )
    return _innov(
        item,
        code="SB-06",
        stage="senior",
        subject="biology",
        innovation_type="open_ended",
        context_carrier="遗传学经典开放设计·一次杂交基因定位",
        scaffolding_hints=[
            "提示1（黄金口诀）：已知显隐性判断常/伴 X，首选“隐性雌 × 显性雄”。",
            "提示2（写出两种配子）：分别按 aa×AA 和 XᵃXᵃ×XᴬY 写出 F₁ 基因型。",
            "提示3（看性别差异）：若性状与性别绑定（雌全显、雄全隐），就在 X 染色体上。",
        ],
    )


def _inn_sb_smart_greenhouse(rng: random.Random) -> dict[str, Any]:
    """真实农业情境：智能植物工厂光谱与 CO2 调控净光合速率"""
    r_resp = rng.choice([2, 3])
    p_net = rng.choice([8, 10, 12])
    p_gross = r_resp + p_net
    item = mk(
        f"【农业科技情境·智能植物工厂】在垂直农场 LED 补光系统中，测得某生菜在完全黑暗条件下 $\\text{{CO}}_2$ 释放速率为 ${r_resp}\\ \\mu\\text{{mol/(m}}^2\\cdot\\text{{s)}}$，在红蓝光配比 3:1 饱和光照下从环境中吸收 $\\text{{CO}}_2$ 的速率为 ${p_net}\\ \\mu\\text{{mol/(m}}^2\\cdot\\text{{s)}}$。求此时该生菜叶肉细胞的总光合速率（固定 $\\text{{CO}}_2$ 速率）。",
        p_gross,
        f"总光合速率 = 净光合速率（从外界吸收）+ 呼吸速率（黑暗释放）$= {p_net} + {r_resp} = {p_gross}\\ \\mu\\text{{mol/(m}}^2\\cdot\\text{{s)}}$。",
        [p_net - r_resp, p_net, p_gross + r_resp],
        fig={"type": "photosynthesis", "params": {}, "strict_match": True},
        tags=["科技情境建模", "生命观念"],
    )
    return _innov(
        item,
        code="SB-03",
        stage="senior",
        subject="biology",
        innovation_type="tech_context",
        context_carrier="智慧农业·植物工厂总/净光合速率",
        scaffolding_hints=[
            "提示1（区分关键词）：“从环境中吸收”是净光合速率，“固定/制造”是总光合速率。",
            "提示2（找呼吸速率）：完全黑暗时植物只做呼吸作用，释放 CO₂ 速率就是呼吸速率。",
            "提示3（核心等式）：总光合 = 净光合 + 呼吸。",
        ],
    )


def _inn_sb_population_fishery(rng: random.Random) -> dict[str, Any]:
    """生态实践情境：长江十年禁渔与最大持续捕捞量 K/2 模型"""
    k_val = rng.choice([800, 1000, 1200])
    target = k_val // 2
    item = mk(
        f"【生态实践·可持续渔业】某水域某种鱼类的环境容纳量 $K={k_val}$ 万尾，其种群增长符合“S”形曲线。为实现最大持续捕捞量并保证种群快速恢复，每次捕捞后应使该鱼类种群数量维持在多少万尾左右？",
        target,
        f"“S”形增长曲线在 $K/2={target}$ 万尾时种群增长速率最大，捕捞后维持在 $K/2$ 处既能持续获益又利于种群快速恢复。",
        [k_val, k_val // 4, int(k_val * 0.75)],
        fig={"type": "population_curve", "params": {"K": k_val}, "strict_match": True},
        tags=["科技情境建模", "社会责任"],
    )
    return _innov(
        item,
        code="SB-11",
        stage="senior",
        subject="biology",
        innovation_type="tech_context",
        context_carrier="长江禁渔与渔业资源·S形曲线 K/2 应用",
        scaffolding_hints=[
            "提示1（区分 K 与 K/2）：K 值时增长速率为 0，K/2 时增长速率达到最大。",
            "提示2（捕捞策略）：捕捞“后”剩在 K/2，种群恢复最快（注意害虫防治则要控制在 K/2 之前）。",
            "提示3（计算）：直接把环境容纳量 K 除以 2。",
        ],
    )


def _inn_sb_reflex_ai_prosthetic(rng: random.Random) -> dict[str, Any]:
    """前沿医工结合：脑机接口与神经反射弧传导"""
    item = mb(
        "【前沿医工·神经接口】在脊髓损伤康复研究中，脑机接口绕过受损脊髓将大脑运动皮层指令直连外骨骼驱动肌肉运动，同时利用反射弧测试仪检测膝跳反射通路完整性。",
        [
            sq("在完整膝跳反射弧中，兴奋只能由感受器传向效应器而不能逆向传导，关键原因是兴奋在____处的传递是单向的。", "突触", 3, "text"),
            sq("若某患者传出神经受损但脊髓和大脑完好，针刺其足底皮肤时，该患者____（填“有”或“无”）痛觉，____（填“能”或“不能”）缩腿。", "有; 不能", 4, "text"),
            sq("神经纤维受刺激产生动作电位时，细胞膜外电位由正变负，主要原因是____离子大量内流（填化学符号，如 Na+）。", "Na+", 3, "text"),
        ],
        "突触处神经递质只能由突触前膜释放作用于突触后膜，故单向传递；传出神经受损不影响传入至大脑皮层产生痛觉，但无法驱动效应器缩腿；动作电位由 Na⁺ 内流引起。",
        tags=["科技情境建模", "生命观念"],
        fig={"type": "reflex_arc", "params": {}, "strict_match": True},
    )
    return _innov(
        item,
        code="SB-08",
        stage="senior",
        subject="biology",
        innovation_type="tech_context",
        context_carrier="脑机接口与康复医学·反射弧与电位传导",
        scaffolding_hints=[
            "提示1（单向传递部位）：神经纤维上可双向传导，只有神经元之间的“突触”是单向传递。",
            "提示2（画路径断电）：痛觉在大脑皮层形成（走感受器→传入→脊髓上行），缩腿要走传出神经→肌肉。",
            "提示3（离子通道）：静息电位靠 K⁺ 外流，动作电位靠 Na⁺ 内流。",
        ],
    )


def _inn_jb_lab_photo_control(rng: random.Random) -> dict[str, Any]:
    """中考生物实验创新：透明塑料袋套叶验证光合作用原料 CO2"""
    item = mb(
        "【中考实验创新·对照验证】某同学将一株天竺葵先暗处理 24 小时，再将叶片 A 罩入盛有 $\\text{NaOH}$ 溶液的透明袋，叶片 B 罩入盛有等量清水的透明袋，光照 4 小时后脱色滴加碘液。",
        [
            sq("实验前进行暗处理 24 小时的目的是将叶片中原有的____转运和耗尽。", "淀粉", 2, "text"),
            sq("本实验的变量是____（填“二氧化碳”或“光照”），其中作为对照组的是叶片____（填“A”或“B”）。", "二氧化碳; B", 4, "text"),
            sq("滴加碘液后，变蓝的叶片是____（填“A”或“B”）。", "B", 2, "text"),
        ],
        "暗处理消耗原有淀粉排除干扰；NaOH 吸收袋内 CO₂，故变量为 CO₂，清水组 B 为对照且能光合产淀粉遇碘变蓝。",
        tags=["实验创新设计", "科学探究"],
    )
    return _innov(
        item,
        code="JB-02",
        stage="junior",
        subject="biology",
        innovation_type="lab_innovation",
        context_carrier="中考实验创新·天竺葵光合原料对照实验",
        scaffolding_hints=[
            "提示1（暗处理必背）：防止叶片原来存的淀粉干扰碘液显色结果。",
            "提示2（抓 NaOH 功能）：氢氧化钠溶液专门吸收二氧化碳，所以 A 袋缺 CO₂、B 袋正常。",
            "提示3（找对照组）：保持自然正常条件（盛清水）的 B 组是对照组，能正常合成淀粉变蓝。",
        ],
    )


def _inn_jb_ecosystem_energy(rng: random.Random) -> dict[str, Any]:
    """中考生态情境·湿地食物链能量流动极值"""
    mass = rng.choice([1000, 2000])
    min_top = mass // 100
    item = mk(
        f"【中考生态情境·湿地保护】某城市湿地公园存在食物链“水草 → 小鱼 → 白鹭”。若该食物链中水草固定了 ${mass}\\text{{ kJ}}$ 的太阳能，按生态学能量传递效率 $10\\%\\sim 20\\%$ 估算，白鹭至少能获得多少千焦的能量（单位 kJ）？",
        min_top,
        f"求“至少”获得能量应按最低传递效率 $10\\%$ 计算：${mass}\\times 10\\%\\times 10\\%={min_top}\\text{{ kJ}}$。",
        [min_top * 4, mass // 10, min_top * 2],
        unit="kJ",
        fig={"type": "ecosystem_pyramid", "params": {}, "strict_match": True},
        tags=["科技情境建模", "生命观念"],
    )
    return _innov(
        item,
        code="JB-07",
        stage="junior",
        subject="biology",
        innovation_type="tech_context",
        context_carrier="城市湿地公园·食物链能量流动极值",
        scaffolding_hints=[
            "提示1（数营养级跃迁）：水草(1) → 小鱼(2) → 白鹭(3)，一共经过 2 次传递。",
            "提示2（选极值效率）：已知起点求终点“至少”，每次都按最小效率 10% 乘。",
            "提示3（计算）：乘两次 0.1 就是除以 100。",
        ],
    )


def _inn_sb_cross_cell_cycle(rng: random.Random) -> dict[str, Any]:
    """跨学科（数生结合）：细胞周期比例与显微镜视野计数推断"""
    t_total = rng.choice([20, 24])
    m_cnt = rng.choice([10, 15])
    total_cnt = 100
    t_m = round(t_total * m_cnt / total_cnt, 1)
    t_m_ans = int(t_m) if float(t_m).is_integer() else t_m
    item = mk(
        f"【跨学科·数生统计】用显微镜观察某肿瘤细胞有丝分裂装片，随机统计了 ${total_cnt}$ 个细胞，其中处于分裂期（M 期）的细胞有 ${m_cnt}$ 个。已知该细胞一个完整细胞周期为 ${t_total}\\text{{ h}}$，利用概率频率近似原理估算分裂期（M 期）持续时间（单位 h）。",
        t_m_ans,
        f"各时期细胞数占总数的比例近似等于该时期占细胞周期的时间比例：$t_M \\approx {t_total}\\times\\dfrac{{{m_cnt}}}{{{total_cnt}}}={t_m_ans}\\text{{ h}}$。",
        [round(t_total - t_m, 1), m_cnt, round(t_m * 2, 1)],
        unit="h",
        fig={"type": "cell_division", "params": {}, "strict_match": True},
        tags=["跨学科综合", "数据分析"],
    )
    return _innov(
        item,
        code="SB-04",
        stage="senior",
        subject="biology",
        innovation_type="cross_discipline",
        context_carrier="生物统计建模·细胞周期时长估算",
        scaffolding_hints=[
            "提示1（几何概型思想）：视野里处于某时期的细胞越多，说明该时期在周期里占比越长。",
            "提示2（列比例式）：分裂期时间 / 总周期 = 分裂期细胞数 / 统计总细胞数。",
            "提示3（检验常识）：细胞分裂间期通常占 90% 左右，分裂期只占很小一部分。",
        ],
    )
