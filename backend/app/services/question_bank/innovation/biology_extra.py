"""Expanded Biology innovation question bank (+38 authentic parametric templates: 23 Senior + 15 Junior).

Covers all 5 Zhongkao/Gaokao innovation archetypes across 38 distinct PEP biology nodes
with authentic biomedical, molecular, ecological, agricultural, and controlled-experiment rigor.
"""

from __future__ import annotations

import random
from typing import Any

from .base import inn_mp


# ==============================================================================
# Senior Biology Expansion (+23)
# ==============================================================================


def _sb01_tech_mrna_lnp(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-01", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="生物医药·脂质纳米颗粒（LNP）递送 mRNA 跨膜机制",
        stem="【科技情境·mRNA 递送】mRNA 疫苗使用磷脂双分子层构成的脂质纳米颗粒（LNP）包裹带负电的大分子 mRNA，经胞吞作用进入人体抗原呈递细胞，随后在细胞质核糖体合成目标抗原蛋白。",
        parts=[
            ("mRNA 属于大分子核酸不能自由扩散穿过细胞膜，LNP 经胞吞进入细胞体现了细胞膜具有何种结构特点？该过程是否消耗 ATP？", "一定的流动性；消耗 ATP", 5, "text"),
            ("比较 mRNA 与 DNA 在五碳糖和特有含氮碱基上的两项差异。", "mRNA 含核糖和尿嘧啶 U，DNA 含脱氧核糖和胸腺嘧啶 T", 5, "text"),
        ],
        solution="胞吞依赖生物膜的流动性且需细胞呼吸供能（ATP）；RNA 为核糖+U，DNA 为脱氧核糖+T。",
        hints=[
            "提示1（结构特点 vs 功能特性）：流动性是结构特点，选择透过性是功能特性，切勿写混！",
            "提示2（胞吞胞吐）：大分子进出细胞必须耗能。",
            "提示3（核酸辨析）：抓“核糖/脱氧核糖”和“U/T”两大标志。",
        ],
    )


def _sb02_tech_low_temp_detergent(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-02", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="生物工程·极地低温加酶洗衣粉与酶专一性",
        stem="【科技情境·酶制剂工程】科研人员从南极冷水菌分离出低温蛋白酶与脂肪酶，制成常温冷水高效加酶洗衣粉，相比传统热水洗涤大幅节能。",
        parts=[
            ("用该加酶洗衣粉清洗真丝（主要成分为蛋白质）衣物会造成衣物损伤，说明其中起破坏作用的酶类型及体现的酶特性。", "蛋白酶；体现酶的专一性", 5, "text"),
            ("指出沸水冲泡该洗衣粉导致去污力骤降的分子原因。", "高温破坏酶蛋白的空间结构，使其永久变性失活", 5, "text"),
        ],
        solution="真丝为蛋白质，蛋白酶专一性催化肽键水解损坏衣物；沸水破坏空间构象导致不可逆失活。",
        hints=[
            "提示1（底物配对）：真丝和羊毛都是蛋白质，棉麻是纤维素。",
            "提示2（酶三大特性）：高效性、专一性、作用条件较温和。",
            "提示3（变性本质）：高温、过酸、过碱均破坏空间结构不可恢复。",
        ],
    )


def _sb03_lab_leaf_disk(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-03", stage="senior", subject="biology", innovation_type="lab_innovation",
        context_carrier="光合实验创新·沉水小圆叶片上浮法测光强影响",
        stem="【实验创新·小圆叶片上浮法】取菠菜绿叶打孔制取小圆叶片，用注射器抽气使叶片下沉，分别放入盛有等量 $1\\%$ $\\text{NaHCO}_3$ 溶液的烧杯中，改变 LED 灯与烧杯的距离观察单位时间叶片上浮数。",
        parts=[
            ("说明实验中 $1\\%$ $\\text{NaHCO}_3$ 溶液的作用以及抽气处理的目的。", "提供光合作用所需的 CO₂（维持 CO₂ 浓度稳定）；排出叶肉细胞间隙原有气体使叶片下沉", 5, "text"),
            ("指出使叶片最终上浮的气体来源（光反应或暗反应）及产生场所，并说明控制 LED 冷光源相比白炽灯的优点。", "光反应水光解产生的 O₂，场所为类囊体薄膜；LED 产热少可排除无关变量温度干扰", 5, "text"),
        ],
        solution="$\\text{NaHCO}_3$ 充当 $\\text{CO}_2$ 缓冲液；光反应在类囊体薄膜产 $\\text{O}_2$ 充满细胞间隙增大浮力；冷光源防止不同距离引起水温差异干扰实验。",
        hints=[
            "提示1（控制自变量）：改变灯距调光强，必须排除热辐射改变水温这个无关变量。",
            "提示2（产氧部位）：光反应在叶绿体类囊体薄膜发生水光解产 $\\text{O}_2$。",
            "提示3（排气泡目的）：不抽气叶片原本就漂在水面，无法观察上浮。",
        ],
        fig={"type": "photosynthesis", "params": {}, "strict_match": True},
    )


def _sb04_tech_cancer_checkpoint(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-04", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="肿瘤靶向药物·紫杉醇阻滞纺锤体抑制癌细胞有丝分裂",
        stem="【科技情境·抗肿瘤机制】抗癌药紫杉醇能特异性结合微管蛋白并稳定纺锤丝、阻止纺锤体正常解聚，从而将快速增殖的肿瘤细胞阻滞在有丝分裂中期，诱导其凋亡。",
        parts=[
            ("处于有丝分裂中期的肿瘤细胞中，染色体数∶染色单体数∶核 DNA 数之比为多少？此时染色体的排布特征是什么？", "1∶2∶2；染色体的着丝粒整齐排列在细胞中央的赤道板上", 5, "text"),
            ("指出细胞凋亡与细胞坏死的本质区别（是否受基因编程控制）。", "细胞凋亡是由基因决定的细胞自动结束生命的程序性死亡，对机体有利；坏死是极端不利因素导致的被动病理性死亡", 5, "text"),
        ],
        solution="中期着丝粒未分裂，每条染色体含 2 条姐妹染色单体和 2 个核 DNA，故比值 1∶2∶2；凋亡受基因调控，清除受损或异常细胞。",
        hints=[
            "提示1（中期最清晰）：中期染色体形态稳定、数目清晰，着丝粒排在赤道板。",
            "提示2（1∶2∶2 口诀）：前期与中期有染色单体，比值恒为 1∶2∶2；后期着丝粒分裂变为 1∶0∶1。",
            "提示3（关键词）：凋亡 = 基因决定 + 程序性死亡。",
        ],
        fig={"type": "cell_division", "params": {}, "strict_match": True},
    )


def _sb05_open_9331_ratio(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-05", stage="senior", subject="biology", innovation_type="open_ended",
        context_carrier="开放性遗传建模·9∶3∶3∶1 变式比例反推基因互作",
        stem="【开放性试题·遗传变式推理】两对独立遗传的等位基因（A/a、B/b）共同控制某作物种皮颜色，双杂合子 AaBb 自交，子代 $F_2$ 出现 15∶1（或 9∶7）的特殊性状分离比。",
        parts=[
            ("说明 $F_2$ 出现 15∶1 与 9∶7 两种分离比各自对应的基因互作表型规则。", "15∶1：只要含任一显性基因（A_B_、A_bb、aaB_）即表现显性，仅双隐性 aabb 为隐性；9∶7：必须同时含 A 和 B（A_B_）才显色，其余 3 类均不显色", 6, "text"),
            ("预测上述两种情况下，用 $F_1$（AaBb）与双隐性纯合子 aabb 测交所得后代的性状分离比。", "15∶1 对应测交 3∶1；9∶7 对应测交 1∶3", 4, "text"),
        ],
        solution="把 $9:3:3:1$ 对应到测交 $1:1:1:1$：$15:1=(9+3+3):1\\to (1+1+1):1=3:1$；$9:7=9:(3+3+1)\\to 1:(1+1+1)=1:3$。",
        hints=[
            "提示1（总份数都是 16）：只要 $F_2$ 份数之和为 16，立刻说明两对基因遵循自由组合定律！",
            "提示2（速映射测交）：把 9、3、3、1 依次替换成 1、1、1、1 即得测交比。",
            "提示3（反验验证）：9+3+3=15，3+3+1=7。",
        ],
    )


def _sb07_new_def_central_dogma(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-07", stage="senior", subject="biology", innovation_type="new_definition",
        context_carrier="分子病毒学·逆转录病毒与中心法则信息流拓展",
        stem="【新定义拓展·中心法则】HIV 属于逆转录病毒（遗传物质为单链 RNA），侵入人体辅助性 T 细胞后利用自带逆转录酶合成 DNA 并整合至宿主染色体基因组。",
        parts=[
            ("写出 HIV 在宿主细胞内遗传信息传递的完整路径箭头图（含逆转录、复制、转录、翻译）。", "RNA → DNA（逆转录）→ DNA（复制）→ RNA（转录）→ 蛋白质（翻译）", 5, "text"),
            ("从分子特异性角度说明为何靶向抑制逆转录酶的抗艾滋病药物对正常人体细胞毒副作用较小。", "正常人体细胞不含逆转录酶也不进行逆转录过程，靶向该酶可专一阻断病毒增殖", 5, "text"),
        ],
        solution="逆转录病毒信息流补充了 $\\text{RNA}\\to\\text{DNA}$；由于人体正常细胞缺乏逆转录酶，逆转录酶抑制剂具有高选择性。",
        hints=[
            "提示1（别漏逆转录酶）：逆转录需要病毒自带的逆转录酶，但原料脱氧核苷酸和核糖体都由宿主提供。",
            "提示2（中心法则五路径）：DNA复制、转录、翻译、逆转录、RNA复制。",
            "提示3（药理逻辑）：找病毒有而人体没有的特有酶是抗病毒药物设计金标准。",
        ],
    )


def _sb09_tech_fever_homeostasis(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-09", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="临床生理·持续高热 39℃ 期间产热与散热动态平衡",
        stem="【科技情境·体温调节】人体感染流感病毒后，致热原使下丘脑体温调定点由 $37^\\circ\\text{C}$ 上移至 $39^\\circ\\text{C}$，患者依次经历“体温上升寒战期 → 持续 $39^\\circ\\text{C}$ 高热期 → 退烧大汗期”。",
        parts=[
            ("判断患者在“持续 $39^\\circ\\text{C}$ 高热期”内机体产热量与散热量的大小关系。", "产热量等于散热量（处于较高水平的新动态平衡）", 5, "text"),
            ("说明退烧大汗期机体增加散热的主要生理反应（写两条）及大量出汗后为何应补充淡盐水而非纯白开水。", "皮肤毛细血管舒张、汗腺分泌增多；出汗同时流失水分与无机盐，补淡盐水维持细胞外液渗透压稳定", 5, "text"),
        ],
        solution="只要体温稳定不变（无论是 37℃ 还是持续 39℃），产热必等于散热；体温上升期产热>散热，退烧期散热>产热。",
        hints=[
            "提示1（高频陷阱）：不要被“高热 39℃”迷惑！持续恒温期产热 = 散热！",
            "提示2（散热两大法宝）：皮肤血管舒张 + 汗腺分泌汗液。",
            "提示3（水盐平衡）：只补纯水会稀释血浆导致低渗性水肿或抽搐。",
        ],
    )


def _sb10_lab_auxin_cutting(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-10", stage="senior", subject="biology", innovation_type="lab_innovation",
        context_carrier="农业实验设计·生长素类似物促进插条生根预实验",
        stem="【实验创新·探索最适生根浓度】农林小组探究生长素类似物 2,4-D 促进月季插条生根的最适浓度，在正式细梯度实验前先进行了一轮大跨度浓度梯度的“预实验”。",
        parts=[
            ("说明开展“预实验”的两项核心目的，并写出正式实验时是否还需要设置清水空白对照组。", "为正式实验摸索可靠的浓度范围并检验实验设计的科学性与可行性（避免盲目浪费）；正式实验在已知促进区间内可不设空白对照（预实验必须设空白对照）", 6, "text"),
            ("列出插条浸泡处理法中需要保持一致的两项无关变量（例如枝条状态与处理时长）。", "插条生长状况/芽数相同、浸泡时间相同、温度与光照相同（任写两条）", 4, "text"),
        ],
        solution="预实验以较大浓度跨度框定有效区间并设蒸馏水空白对照以判别促进或抑制；正式实验在精细梯度中寻找最适峰值。",
        hints=[
            "提示1（预实验高频考点）：摸索条件 + 检验设计可行性，减少人力物力浪费。",
            "提示2（空白对照作用）：只有和清水组比较，才能判断某浓度究竟是促进还是抑制。",
            "提示3（去掉多余叶片）：插条保留少量芽（产生少量内源生长素促生根），去掉大部分叶片减少蒸腾失水。",
        ],
    )


def _sb11_cross_carbon_neutral_eco(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-11", stage="senior", subject="biology", innovation_type="cross_discipline",
        context_carrier="生态双碳跨学科·森林碳汇与碳循环温室效应",
        stem="【跨学科综合·双碳生态】“碳达峰、碳中和”核心在于使人为碳排放量与生态系统碳吸收量（碳汇）达到动态平衡。",
        parts=[
            ("指出碳元素在生物群落与非生物环境之间循环的主要形式，以及在生物群落内部沿食物链传递的形式。", "群落与无机环境间：主要以 CO₂ 形式；群落内部：以含碳有机物形式", 5, "text"),
            ("列举一条提高生态系统“碳汇”能力的生态措施，并说明生态系统的物质循环与能量流动的区别。", "植树造林/湿地修复/保护海洋蓝碳；物质循环具有全球性可反复循环，能量流动是单向流动、逐级递减的", 5, "text"),
        ],
        solution="大气 $\\text{CO}_2$ 经生产者光合作用固定进入生物群落，沿食物链以有机物传递，再经呼吸与分解返回大气；能量单向递减不可循环。",
        hints=[
            "提示1（两种形式区分）：进出大气看 $\\text{CO}_2$，吃与被吃看含碳有机物。",
            "提示2（经典对比）：物质可循环且全球性，能量单向且逐级递减。",
            "提示3（双碳两手抓）：开源（扩碳汇）+ 节流（减化石燃料燃烧）。",
        ],
        fig={"type": "ecosystem_pyramid", "params": {}, "strict_match": True},
    )


def _sb12_tech_pcr_primer(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-12", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="分子诊断·PCR 特异性引物 5'→3' 方向设计",
        stem="【科技情境·PCR 引物设计】核酸检测与基因克隆中需设计一对上游引物和下游引物分别与目的基因两条模板链的 $3'$ 端互补配对。",
        parts=[
            ("已知模板链局部序列为 $3'\\text{-TAGCTA-}5'$，写出与其互补结合的引物序列（必须标明 $5'$ 和 $3'$ 端）。", "5'-ATCGAT-3'", 5, "text"),
            ("解释 PCR 反应中为何不能只加 1 种引物，以及引物复性温度设置过低会导致什么后果。", "DNA 双链反向平行且 DNA 聚合酶只能从 3' 端延伸，需两种引物界定双向扩增边界；复性温度过低会导致引物非特异性错配结合产生杂带", 5, "text"),
        ],
        solution="遵循反向平行与 A-T、G-C 配对得 $5'\\text{-ATCGAT-}3'$；两种引物才能实现目的片段指数扩增，退火温度过低降低特异性。",
        hints=[
            "提示1（先写方向再配碱基）：模板 $3'\\to 5'$，引物必定是 $5'\\to 3'$。",
            "提示2（DNA 引物无 U）：PCR 用的引物是单链 DNA，配对用 T 不用 U！",
            "提示3（复性温度权衡）：太高结合不上（无产物），太低乱结合（非特异杂带）。",
        ],
    )


def _sb14_tech_halophyte_salt(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-14", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="耐盐碱农业·海水稻液泡膜 Na⁺/H⁺ 逆向转运蛋白耐盐",
        stem="【科技情境·耐盐碱水稻】耐盐碱“海水稻”根细胞液泡膜上存在 $\\text{H}^+$-ATP 酶（消耗 ATP 泵入 $\\text{H}^+$ 建立跨膜浓度梯度）和 $\\text{Na}^+/\\text{H}^+$ 逆向转运蛋白（顺 $\\text{H}^+$ 梯度同时将细胞质多余 $\\text{Na}^+$ 逆浓度泵入液泡）。",
        parts=[
            ("判断 $\\text{Na}^+$ 进入液泡的跨膜运输方式（协助扩散或主动运输）并指出其直接能量来源。", "主动运输（协同转运）；直接能量来自液泡膜两侧 H⁺ 的电化学浓度梯度势能（归根结底来自 ATP）", 6, "text"),
            ("说明海水稻将大量 $\\text{Na}^+$ 储存在液泡中的双重抗盐生理意义。", "既降低细胞质基质高盐对酶活性的毒害，又提高细胞液渗透压增强根细胞从盐碱地吸水能力", 4, "text"),
        ],
        solution="逆浓度梯度运输必属主动运输，驱动力来自质子泵建立的 $\\text{H}^+$ 梯度；液泡储盐兼具解毒与升高渗透压吸水双重效果。",
        hints=[
            "提示1（看浓度方向）：逆浓度梯度进入液泡，铁定是主动运输。",
            "提示2（高阶协同转运）：间接耗 ATP，直接驱动力是 $\\text{H}^+$ 浓度梯度势能。",
            "提示3（渗透压视角）：液泡溶质增多→渗透压升高→在盐碱土里也能吸到水。",
        ],
    )


def _sb16_open_mendel_verify(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-16", stage="senior", subject="biology", innovation_type="open_ended",
        context_carrier="开放性实验设计·鉴别显性高茎豌豆纯合还是杂合",
        stem="【开放性试题·纯杂合鉴别】农科院田间发现一株表现高茎（显性，D 控制）的优良豌豆植株，需设计最简便可靠的遗传实验鉴定其基因型是 DD 还是 Dd。",
        parts=[
            ("针对自花闭花授粉植物豌豆，写出最简便的实验方案及两种预期结果与结论。", "让该高茎豌豆自交：若子代全为高茎则为纯合子 DD；若子代出现矮茎（高∶矮≈3∶1）则为杂合子 Dd", 6, "text"),
            ("若研究对象换成雌雄异体的显性公牛，自交法不再可行，应改用何种交配方案？", "测交法（与多头隐性雌牛交配，观察子代是否出现隐性性状）", 4, "text"),
        ],
        solution="植物（尤其自花传粉）鉴纯杂合优先自交省去去雄套袋；动物只能采用测交且应选多头隐性异性以增大样本量减少偶然误差。",
        hints=[
            "提示1（动植物口诀）：植物优选自交，动物只能测交！",
            "提示2（答题规范）：必须完整写出“实验方案 + 预期结果 + 对应结论”。",
            "提示3（样本量意识）：动物单胎产仔少，必须与“多只”隐性个体测交。",
        ],
    )


def _sb18_cross_dna_forensics(rng: random.Random) -> dict[str, Any]:
    a_pct = rng.choice([22, 28])
    return inn_mp(
        code="SB-18", stage="senior", subject="biology", innovation_type="cross_discipline",
        context_carrier="法医物证跨学科·DNA 指纹特异性与碱基比例校验",
        stem=f"【跨学科综合·DNA 亲子鉴定】法医提取某双链 DNA 样本测得腺嘌呤 A 占全部碱基的 ${a_pct}\\%$，并通过比对多组短串联重复序列（STR）实现个体身份精准识别。",
        parts=[
            ("计算该双链 DNA 样本中胞嘧啶 C 与鸟嘌呤 G 的占比，并写出 $(A+G)/(T+C)$ 的比值。", f"C={50 - a_pct}%、G={50 - a_pct}%；(A+G)/(T+C)=1", 5, "text"),
            ("从 DNA 分子结构特点说明为何几乎每个人（除同卵双胞胎外）的 DNA 指纹都独一无二。", "DNA 分子具有多样性与特异性：不同个体碱基对（脱氧核苷酸）的特定排列顺序不同", 5, "text"),
        ],
        solution=f"双链 DNA 中 $A=T={a_pct}\\%,G=C={50 - a_pct}\\%$，嘌呤总数恒等于嘧啶总数故比值为 1；特定碱基排列顺序决定 DNA 分子特异性。",
        hints=[
            "提示1（卡伽夫法则）：双链 DNA 永远满足 $A=T, G=C, A+G=T+C=50\\%$。",
            "提示2（单双链辨析）：若 $(A+G)/(T+C)\\ne 1$，立刻推断该核酸是单链 DNA 或 RNA。",
            "提示3（DNA 指纹基础）：核心是“碱基对的特定排列顺序”。",
        ],
    )


def _sb19_tech_epigenetic_bee(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-19", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="表观遗传前沿·蜂王与工蜂同基因组不同表型机理",
        stem="【科技情境·表观遗传】蜂群中由相同受精卵发育而来的雌蜂幼虫，若持续饲喂蜂王浆则发育为可育蜂王，若仅饲喂普通花蜜花粉则发育为不育工蜂。研究证实蜂王浆抑制了幼虫体内 DNA 甲基化转移酶活性。",
        parts=[
            ("蜂王与工蜂体细胞 DNA 碱基序列完全相同但形态与繁殖能力悬殊，说明该调控机制属于哪种遗传现象及其分子机制。", "表观遗传；DNA 甲基化水平差异调控基因的选择性表达（不改变碱基序列）", 5, "text"),
            ("若人为利用 RNA 干扰敲降普通幼虫的 DNA 甲基化转移酶基因，预测幼虫将更倾向发育为蜂王还是工蜂。", "蜂王", 5, "text"),
        ],
        solution="降低 DNA 甲基化可激活发育为蜂王的关键基因表达，属典型环境因子经表观遗传修饰调控表型的案例。",
        hints=[
            "提示1（读题抓因果）：蜂王浆 → 抑制甲基化酶 → 甲基化降低 → 变蜂王。",
            "提示2（逆向推实验）：人为敲降甲基化酶与喂蜂王浆效果一致。",
            "提示3（概念定位）：DNA 序列未变 + 表达/表型改变 = 表观遗传。",
        ],
    )


def _sb20_tech_gene_freq_screen(rng: random.Random) -> dict[str, Any]:
    # q^2 = 1/10000 -> q = 1/100 -> 2pq approx 2/100 = 1/50 (or clean q^2 = 1/100 -> q=0.1, p=0.9, 2pq=0.18!)
    q_pct = rng.choice([10, 20])
    q = q_pct / 100.0
    p = round(1 - q, 2)
    aa_pct = int(round(q * q * 100))
    het_pct = int(round(2 * p * q * 100))
    return inn_mp(
        code="SB-20", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="群体遗传学·罕见常染色体隐性病携带者人群筛查",
        stem=f"【科技情境·遗传病筛查】某处于哈迪-温伯格遗传平衡的大群体中，某常染色体隐性遗传病（aa）发病率为 ${aa_pct}\\%$。",
        parts=[
            ("计算该人群中致病基因 a 的基因频率与表现正常人群中杂合携带者（Aa）所占比例（写最简分数或百分比）。", f"a 频率 {q:g}；人群总 Aa 占 {het_pct}%，正常人中 Aa 占 {round(het_pct / (100 - aa_pct) * 100, 1):g}%（{het_pct}/{100 - aa_pct}）", 6, "text"),
            ("列举两项调查人类遗传病发病率时的科学取样原则。", "在人群中随机抽样调查、调查群体足够大、优先选择发病率较高的单基因遗传病（任写两条）", 4, "text"),
        ],
        solution=f"$q=\\sqrt{{{aa_pct}\\%}}={q:g}, p={p:g}$，$2pq={het_pct}\\%$；注意“表现正常人群中”分母需扣除患病 $aa$（${100 - aa_pct}\\%$），故为 ${het_pct}/{100 - aa_pct}$。",
        hints=[
            "提示1（核心审题坑）：务必区分“整个人群中 Aa 占比 ($2pq$)”和“正常人群中 Aa 占比 ($\\frac{2pq}{p^2+2pq}$)”！",
            "提示2（先开方求 q）：由 $q^2$ 算 $q$，再算 $p=1-q$。",
            "提示3（调查区分）：查发病率在广大人群随机抽样，查遗传方式在患者家系画系谱图。",
        ],
    )


def _sb22_tech_local_anesthesia(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-22", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="神经药理·局麻药利多卡因阻断 Na⁺ 通道镇痛机理",
        stem="【科技情境·无痛麻醉】牙科局部麻醉药利多卡因能特异性结合并阻塞痛觉传入神经纤维细胞膜上的电压门控 $\\text{Na}^+$ 通道，从而暂时阻断痛觉上传大脑皮层。",
        parts=[
            ("解释利多卡因阻断 $\\text{Na}^+$ 通道后无法产生痛觉的电位机理，并指出痛觉最终形成的神经中枢部位。", "阻断 Na⁺ 内流使神经纤维无法去极化产生动作电位（神经冲动），兴奋无法传导至大脑皮层；痛觉中枢位于大脑皮层", 6, "text"),
            ("某人脚底扎钉感到剧痛并迅速缩脚，判断“感到痛”是否属于反射，并说明理由。", "不属于反射，因为仅经历感受器→传入神经→大脑皮层，未经过完整的反射弧（无传出神经与效应器参与）", 4, "text"),
        ],
        solution="动作电位依赖 $\\text{Na}^+$ 快速内流；任何感觉形成于大脑皮层且因缺少传出神经和效应器，都不属于反射。",
        hints=[
            "提示1（动作电位引擎）：$\\text{Na}^+$ 内流是产生动作电位的直接原因。",
            "提示2（感觉≠反射）：只有走完“感受器→传入→神经中枢→传出→效应器”五环才叫反射。",
            "提示3（中枢定位）：缩脚反射中枢在脊髓，痛觉形成在大脑皮层。",
        ],
    )


def _sb23_tech_space_fluid_shift(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-23", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="航天医学·微重力失重引发抗利尿激素分泌变化",
        stem="【科技情境·航天生理】航天员初入微重力太空环境时，下肢血液向胸腔头部转移使心房感受器误判“血容量过多”，反射性抑制下丘脑-垂体系统释放抗利尿激素（ADH），引起早期排尿量增多。",
        parts=[
            ("指出抗利尿激素的合成部位、释放部位及其作用的靶器官。", "下丘脑合成、垂体释放；靶器官为肾小管和集合管", 5, "text"),
            ("解释抗利尿激素分泌减少导致尿量增多的原因，并说明人体产生渴觉的中枢位于何处。", "肾小管和集合管对水分的重吸收减弱，尿量增多；渴觉中枢位于大脑皮层", 5, "text"),
        ],
        solution="ADH 下丘脑合成、垂体后叶释放，促进肾小管集合管重吸收水；ADH 减少使水重吸收下降、尿量增加；渴觉产生于大脑皮层。",
        hints=[
            "提示1（合成≠释放）：高频必考——ADH 是下丘脑合成、垂体释放！",
            "提示2（靶器官）：记住“肾小管和集合管”。",
            "提示3（中枢分工）：水盐调节中枢在下丘脑，渴觉中枢在大脑皮层。",
        ],
    )


def _sb24_tech_car_t_tumor(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-24", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="免疫前沿·CAR-T 细胞免疫疗法清除肿瘤靶细胞",
        stem="【科技情境·CAR-T 疗法】CAR-T 疗法将患者自身 T 细胞体外改造，装上能精准识别肿瘤表面抗原的嵌合受体（CAR），扩增回输后高效清除癌细胞。",
        parts=[
            ("人体免疫系统清除体内癌变细胞主要体现了免疫系统的哪一项基本功能（防御、自稳还是监视）？", "免疫监视", 4, "text"),
            ("指出直接裂解肿瘤靶细胞所属的免疫方式（体液免疫或细胞免疫）及起直接杀伤作用的效应细胞名称。", "细胞免疫，细胞毒性 T 细胞", 6, "text"),
        ],
        solution="清除突变癌细胞属于免疫监视；细胞毒性 T 细胞密切接触并裂解靶细胞属于细胞免疫。",
        hints=[
            "提示1（三大功能区分）：抗病原体 = 免疫防御；清衰老损伤自身细胞 = 免疫自稳；清癌变细胞 = 免疫监视。",
            "提示2（新版教材术语）：现行人教版称为“细胞毒性 T 细胞”（不再称效应 T 细胞）。",
            "提示3（自体回输优点）：用患者自身 T 细胞可避免免疫排斥反应。",
        ],
    )


def _sb25_lab_hormone_seed(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-25", stage="senior", subject="biology", innovation_type="lab_innovation",
        context_carrier="植物激素实验·赤霉素与脱落酸拮抗调控种子萌发",
        stem="【实验创新·植物激素协同拮抗】农业科研中发现：水稻成熟期遇持续阴雨易出现穗上发芽（胎萌），经测定穗发芽品种种子内脱落酸（ABA）含量偏低而赤霉素（GA）含量偏高。",
        parts=[
            ("说明赤霉素（GA）与脱落酸（ABA）在调控种子萌发上的相互关系（协同或相抗衡），并写出各自对萌发的作用。", "相抗衡（拮抗）；GA 促进种子萌发、打破休眠，ABA 抑制种子萌发、维持休眠", 5, "text"),
            ("为防止水稻收获前阴雨天穗发芽减产，结合植物激素调节提出一条育种或喷施措施。", "培育高 ABA/低 GA 敏感性抗穗发芽品种，或适时喷施适量脱落酸类似物维持休眠", 5, "text"),
        ],
        solution="GA 诱导淀粉酶合成促进萌发，ABA 抑制萌发维持休眠，两者作用相抗衡；调控二者比值可防控胎萌。",
        hints=[
            "提示1（五大激素口诀）：赤霉素破休眠促萌发，脱落酸促休眠抑萌发，乙烯促果实成熟。",
            "提示2（决定萌发的不是单一绝对值）：种子萌发往往取决于 GA/ABA 相对比值。",
            "提示3（联系农业）：抑制穗发芽即增强 ABA 效应或减弱 GA 效应。",
        ],
    )


def _sb26_open_quadrat_error(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-26", stage="senior", subject="biology", innovation_type="open_ended",
        context_carrier="开放性生态调查·样方法取样原则与压线个体计数规范",
        stem="【开放性试题·种群密度调查】生态实习小组用 $1\\text{ m}\\times 1\\text{ m}$ 样方调查校园草地蒲公英种群密度，测得 5 个样方内的株数分别为 6、8、7、9、5。",
        parts=[
            ("计算该草地蒲公英种群密度估算值（$\\text{株/m}^2$），并写出样方法取样必须遵循的核心原则及常用取样法（写 1 种）。", "7 株/m²；随机取样原则；五点取样法（或等距取样法）", 5, "text"),
            ("面对恰好压在样方四条边界线上的蒲公英，写出规范的计数原则并说明若四条边全部计入会导致结果偏大还是偏小。", "计上不计下、计左不计右（相邻两边及其夹角）；四边全计会导致估算值偏大", 5, "text"),
        ],
        solution="平均密度 $(6+8+7+9+5)/5=7\\text{ 株/m}^2$；随机取样避免主观偏向密处，压线只计相邻两边及夹角防止重复多计。",
        hints=[
            "提示1（随机取样是灵魂）：切忌专挑蒲公英长得密的地方放样方。",
            "提示2（压线计数口诀）：“计上不计下，计左不计右”。",
            "提示3（适用对象）：样方法适用于植物和活动能力弱、范围小的动物（如蚜虫、跳蝻）。",
        ],
    )


def _sb29_lab_ferment_oxygen(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-29", stage="senior", subject="biology", innovation_type="lab_innovation",
        context_carrier="传统发酵工程·果酒转果醋温氧条件切换与防杂菌",
        stem="【实验创新·果酒果醋联产】利用同一发酵罐先将葡萄汁发酵制葡萄酒，再直接通气升温转化制葡萄醋。",
        parts=[
            ("对比果酒发酵（酵母菌）与果醋发酵（醋酸菌）在通气条件和适宜温度上的核心差异。", "果酒：后期无氧（密封）、18~30℃；果醋：全程持续通入无菌氧气、30~35℃", 5, "text"),
            ("解释果酒发酵初期为何要留约 $1/3$ 发酵瓶空间，以及发酵期间每隔一段时间拧松瓶盖放气却不能完全打开的原因。", "留空间既供初期酵母菌有氧呼吸大量繁殖，又防发酵产气汁液溢出；拧松放 CO₂ 防炸瓶，不完全打开防空气中氧气和杂菌进入", 5, "text"),
        ],
        solution="酵母菌兼性厌氧先通气繁殖后密封产酒，醋酸菌严格好氧且最适温更高；排气操作需兼顾泄压与防污染。",
        hints=[
            "提示1（代谢类型）：酵母菌兼性厌氧真核，醋酸菌严格好氧原核。",
            "提示2（温度台阶）：果醋温度（30~35℃）明显高于果酒（18~30℃）。",
            "提示3（1/3 空间双作用）：增殖供氧 + 防泡沫溢出。",
        ],
    )


def _sb30_tech_monoclonal_ab(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-30", stage="senior", subject="biology", innovation_type="tech_context",
        context_carrier="生物制药·单克隆抗体“生物导弹”两次筛选原理",
        stem="【科技情境·靶向单抗】单克隆抗体药物凭借高度特异性被誉为“生物导弹”，其制备核心是将经特定抗原免疫的小鼠 B 淋巴细胞与骨髓瘤细胞融合。",
        parts=[
            ("简述制备流程中第一次筛选（选择培养基）与第二次筛选（克隆化培养+抗体检测）各自的目标细胞。", "第一次筛选出融合的杂交瘤细胞（淘汰未融合细胞与同种融合细胞）；第二次筛选出能分泌所需特定抗体的杂交瘤细胞", 6, "text"),
            ("列举单克隆抗体的两项突出优点，并写出动物细胞融合相比植物体细胞杂交特有的一种诱导方法。", "特异性强、灵敏度高、可大量制备（任写两条）；灭活病毒诱导法", 4, "text"),
        ],
        solution="两次筛选层层聚焦：先选杂交瘤（兼顾无限增殖与产抗体潜能），再选专一产目标抗体的克隆；动物融合特有灭活病毒法。",
        hints=[
            "提示1（两次筛选绝不混淆）：一选杂交瘤，二选产特定抗体的杂交瘤。",
            "提示2（融合细胞特性）：既能像瘤细胞无限增殖，又能像 B 细胞产特异性抗体。",
            "提示3（动植物融合差异）：PEG 与电融合动植物通用，灭活病毒仅用于动物细胞。",
        ],
    )


def _sb08_open_breeding_select(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="SB-08", stage="senior", subject="biology", innovation_type="open_ended",
        context_carrier="开放性农业育种·杂交育种与单倍体育种方案权衡",
        stem="【开放性试题·育种方案设计】现有高产易倒伏小麦（DDRR）和低产抗倒伏小麦（ddrr）两个纯合亲本，需快速培育出稳定遗传的高产抗倒伏新品种（DDrr）。",
        parts=[
            ("设计比传统杂交育种显著缩短年限的育种方案（写出育种名称及核心三步流程）。", "单倍体育种：亲本杂交得 F₁（DdRr）→ 取 F₁ 花药离体培养得单倍体幼苗 → 秋水仙素处理幼苗加倍筛选 DDrr", 6, "text"),
            ("说明传统杂交育种需多年连续自交筛选，而单倍体育种只需 2 年即可获得纯合子的遗传学原因。", "单倍体经秋水仙素加倍后所得二倍体每对基因均为纯合，自交后代不发生性状分离", 4, "text"),
        ],
        solution="单倍体育种结合杂交、花药离体培养与秋水仙素加倍，一步到位获得纯合子，显著缩短育种年限。",
        hints=[
            "提示1（认清目标纯合子）：DDrr 含显性基因 D，传统杂交 $F_2$ 里会有 DDrr 和 Ddrr 混杂需继续自交。",
            "提示2（单倍体两步法）：花药离体培养（植物组织培养）+ 秋水仙素处理幼苗（注意单倍体不结种子，不能处理种子！）。",
            "提示3（核心优点）：明显缩短育种年限。",
        ],
    )


# ==============================================================================
# Junior Biology Expansion (+15, covering all 5 archetypes!)
# ==============================================================================


def _jb01_lab_microscope_focus(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-01", stage="junior", subject="biology", innovation_type="lab_innovation",
        context_carrier="显微实验创新·高倍镜视野调亮与洋葱表皮气泡排查",
        stem="【实验创新·显微操作】小敏用显微镜观察洋葱鳞片叶内表皮临时装片时，发现物像位于视野左下方且较暗，视野中还混有圆黑边气泡。",
        parts=[
            ("要将该物像移至视野中央并换用高倍镜观察，玻片应向哪个方向移动？换高倍镜后视野变暗应如何调节反光镜和光圈？", "向左下方移动玻片；换用凹面反光镜和较大光圈", 5, "text"),
            ("换高倍镜后发现物像略模糊，应调节粗准焦螺旋还是细准焦螺旋？制作装片时如何盖盖玻片才能有效避免产生气泡？", "调节细准焦螺旋；使盖玻片一侧先接触水滴再缓缓放下", 5, "text"),
        ],
        solution="显微镜成倒像“偏哪往哪移”；高倍镜视野变暗用凹面镜+大光圈，且严禁动粗准焦螺旋防压碎玻片；斜放缓盖防气泡。",
        hints=[
            "提示1（倒像口诀）：“偏哪往哪移”——像在左下，玻片就往左下推。",
            "提示2（高倍镜三步）：移中央 → 转转换器 → 调亮+调细准焦螺旋。",
            "提示3（洋葱内表皮无叶绿体）：切勿把洋葱内表皮画上叶绿体！",
        ],
    )


def _jb03_tech_diet_digestion(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-03", stage="junior", subject="biology", innovation_type="tech_context",
        context_carrier="营养健康·三大营养物质消化起点与小肠绒毛结构",
        stem="【科技情境·科学膳食】健康管理 App 分析一份早餐包含全麦面包（淀粉）、水煮蛋（蛋白质）和牛油果（脂肪），追踪三类营养物质在人体消化道内的化学性消化进程。",
        parts=[
            ("依次写出淀粉、蛋白质、脂肪在消化道中**开始**被化学性消化的器官名称以及三者共同彻底消化的主要场所。", "淀粉始于口腔、蛋白质始于胃、脂肪始于小肠；共同主要场所均为小肠", 5, "text"),
            ("写出胆汁由哪个器官分泌，并说明胆汁中虽不含消化酶却能显著促进脂肪消化的作用机理。", "肝脏分泌；胆汁将大脂肪滴乳化成微小脂肪微粒，大幅增大与脂肪酶的接触面积", 5, "text"),
        ],
        solution="三类大分子起点各异（口/胃/小肠），终点皆在小肠彻底分解为葡萄糖、氨基酸、甘油和脂肪酸并由小肠绒毛吸收；胆汁乳化属物理消化。",
        hints=[
            "提示1（三起点口诀）：淀口、蛋胃、脂小肠。",
            "提示2（常见陷阱）：胆汁是肝脏分泌、胆囊储存的，不含任何消化酶！",
            "提示3（结构适应功能）：小肠长、环形皱襞和小肠绒毛极大增加吸收面积。",
        ],
    )


def _jb04_cross_oxygen_circ(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-04", stage="junior", subject="biology", innovation_type="cross_discipline",
        context_carrier="医理跨学科·静脉注射药物随血液循环抵达病灶路径",
        stem="【跨学科综合·靶向输液】医生为扁桃体发炎（位于咽部组织）的患者在手背静脉注射抗生素，药物随血液循环被输送至扁桃体毛细血管发挥杀菌作用。",
        parts=[
            ("追踪药物从手背静脉出发，先后经过心脏四个腔室的顺序，并指出至少需经过心脏几次才能到达扁桃体？", "右心房→右心室→（肺循环）→左心房→左心室；需经过心脏 2 次", 6, "text"),
            ("说明心脏左心室壁比右心室壁明显更厚的结构与功能相适应意义。", "左心室需将血液泵至全身各处（体循环路径远、阻力大），厚实心肌提供更强收缩动力", 4, "text"),
        ],
        solution="手背静脉→上腔静脉→右心房→右心室→肺动脉→肺部毛细血管→肺静脉→左心房→左心室→主动脉→颈动脉→扁桃体，共经心脏 2 次。",
        hints=[
            "提示1（永远右进左出）：静脉血回右心房，经肺变动脉血回左心房，再由左心室射入主动脉去全身。",
            "提示2（次数统计）：到达除肺以外的全身器官都必须绕心脏 2 次。",
            "提示3（心脏结构）：四腔中左心室壁最厚，心房与心室间有瓣膜防倒流。",
        ],
    )


def _jb05_tech_vaccine_reflex(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-05", stage="junior", subject="biology", innovation_type="tech_context",
        context_carrier="公共卫生·接种疫苗预防传染病与非/条件反射",
        stem="【科技情境·疾控免疫】冬季流感高发季，社区呼吁高危人群及时接种流感疫苗、戴口罩勤洗手，并对确诊患者居家隔离。",
        parts=[
            ("分别指出“确诊患者居家隔离”、“戴口罩勤洗手”、“接种流感疫苗”对应预防传染病三大措施中的哪一项。", "隔离患者：控制传染源；戴口罩勤洗手：切断传播途径；接种疫苗：保护易感人群", 6, "text"),
            ("从免疫学角度看，注射的流感疫苗相当于抗原还是抗体？由此获得的免疫力属于特异性免疫还是非特异性免疫？", "抗原；特异性免疫", 4, "text"),
        ],
        solution="疫苗为灭活或减毒病原体成分，作为抗原刺激人体淋巴细胞产生针对该病毒的特异性抗体，属特异性免疫。",
        hints=[
            "提示1（三措施对号入座）：管病人 = 控传染源；管环境与飞沫 = 断传播途径；管健康人 = 保易感人群。",
            "提示2（疫苗是抗原）：疫苗不是直接送抗体，而是训练人体自己造抗体。",
            "提示3（专一性）：打流感疫苗不能防乙肝，故为特异性免疫。",
        ],
    )


def _jb06_open_trait_predict(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-06", stage="junior", subject="biology", innovation_type="open_ended",
        context_carrier="开放性家族分析·双眼皮父母生出单眼皮孩子遗传推理",
        stem="【开放性试题·家庭性状推理】人类眼睑性状中双眼皮（A）对单眼皮（a）为显性。一对均为双眼皮的夫妇生下了一个单眼皮女儿。",
        parts=[
            ("推断这对夫妇的基因型，并计算他们再生一个孩子为双眼皮的概率。", "夫妇均为 Aa；再生双眼皮概率为 3/4（75%）", 5, "text"),
            ("若该单眼皮女儿成年后通过美容手术割成双眼皮，这种变异属于可遗传变异还是不可遗传变异？说明理由。", "不可遗传变异，仅改变表型未改变体内遗传物质（基因型仍为 aa）", 5, "text"),
        ],
        solution="“无中生有为隐性”，单眼皮女儿 aa 的两个 a 必各来自父母，故父母均为 Aa；再生显性概率 3/4；手术不改 DNA 不可遗传。",
        hints=[
            "提示1（无中生有口诀）：双亲同表型生出不同表型，新冒出来的就是隐性，双亲必皆为杂合子。",
            "提示2（独立胎次）：第一胎结果不影响第二胎概率。",
            "提示3（可遗传判据）：看遗传物质（DNA/染色体）是否改变。",
        ],
        fig={"type": "pedigree", "params": {}, "strict_match": True},
    )


def _jb08_lab_mold_control(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-08", stage="junior", subject="biology", innovation_type="lab_innovation",
        context_carrier="生活探究实验·面包发霉条件对照设计与重复性",
        stem="【实验创新·食品防霉】某小组探究温度和水分对面包霉菌生长的影响，取 3 块大小相同的同种面包：甲组湿润放 $25^\\circ\\text{C}$；乙组烘干放 $25^\\circ\\text{C}$；丙组湿润放 $4^\\circ\\text{C}$ 冰箱。",
        parts=[
            ("要探究“温度对霉菌生长的影响”，应选择哪两组作为对照？写出该对照实验的单一变量。", "甲组与丙组；唯一变量是温度", 5, "text"),
            ("能否直接用乙组与丙组作对照得出结论？说明理由并给出一条减小实验偶然误差的改进建议。", "不能，乙组与丙组同时存在水分和温度两个变量违背单一变量原则；每组多设几块面包做重复实验取平均", 5, "text"),
        ],
        solution="甲-乙对照查水分，甲-丙对照查温度，乙-丙双变量不可对照；增加重复组可降低个体偶然误差。",
        hints=[
            "提示1（单一变量黄金律）：两组之间只能有一个条件不同，其余条件完全相同。",
            "提示2（找公共对照组）：甲组分别与乙、丙仅差 1 个变量。",
            "提示3（避免偶然性）：生物实验绝不能只放 1 粒种子或 1 只小鼠，要多设重复。",
        ],
    )


def _jb09_new_def_stem_cell(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-09", stage="junior", subject="biology", innovation_type="new_definition",
        context_carrier="再生医学新定义·造血干细胞分裂与分化形成组织",
        stem="【新定义应用·干细胞治疗】临床上通过移植健康人的造血干细胞治疗白血病，造血干细胞可在患者骨髓内持续产生红细胞、白细胞和血小板。",
        parts=[
            ("造血干细胞数量增多依靠细胞分裂，而形成形态功能各异的红细胞和白细胞依靠什么生理过程？该过程中细胞核内的遗传物质是否改变？", "细胞分化；遗传物质不发生改变", 5, "text"),
            ("写出人体从细胞到个体的结构层次，并指出植物体比人体少了哪一个结构层次。", "细胞→组织→器官→系统→人体；植物体没有“系统”这一层次", 5, "text"),
        ],
        solution="细胞分裂增数量、细胞分化变形态功能（产生组织）且遗传物质不变；植物结构层次为细胞→组织→器官→植物体，无系统。",
        hints=[
            "提示1（分裂 vs 分化）：数量变多 = 分裂；样子和功能变多样 = 分化。",
            "提示2（高频陷阱）：分化后基因并没丢，只是不同细胞开启的基因不同，遗传物质相同。",
            "提示3（结构层次对比）：动物有系统，植物无系统。",
        ],
        fig={"type": "cell_division", "params": {}, "strict_match": True},
    )


def _jb11_tech_smart_pollination(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-11", stage="junior", subject="biology", innovation_type="tech_context",
        context_carrier="现代设施农业·大棚熊蜂授粉与果实种子发育对应",
        stem="【科技情境·熊蜂授粉】设施草莓与番茄大棚内引入熊蜂辅助传粉，可大幅减少畸形果、提高坐果率与果实品质。",
        parts=[
            ("一朵桃花或番茄花要结出果实和种子，必须依次经历哪两个关键生理过程？", "传粉和受精", 4, "text"),
            ("写出受精完成后，花中**子房壁**与**胚珠**分别发育成的果实结构名称；一个西瓜里有多粒西瓜籽，说明其子房内含有多个什么结构？", "子房壁→果皮，胚珠→种子；子房内含多个胚珠", 6, "text"),
        ],
        solution="传粉受精后子房发育为果实、子房壁发育为果皮、胚珠发育为种子、受精卵发育为胚；多粒种子对应多个胚珠。",
        hints=[
            "提示1（发育连线）：子房→果实，子房壁→果皮，胚珠→种子，受精卵→胚。",
            "提示2（数量对应）：多少粒种子就至少需要多少个胚珠和多少粒花粉。",
            "提示3（阴雨减产原因）：大田阴雨影响昆虫或风力传粉，需人工辅助授粉。",
        ],
    )


def _jb13_cross_lung_pressure(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-13", stage="junior", subject="biology", innovation_type="cross_discipline",
        context_carrier="理生跨学科·膈肌运动与肺内气压变化呼吸模型",
        stem="【跨学科综合·呼吸力学】某小组用玻璃钟罩、Y 形管、小气球和底部橡皮膜制作模拟人体呼吸运动模型，向下拉橡皮膜时小气球迅速膨胀。",
        parts=[
            ("模型中底部橡皮膜模拟人体的什么结构？向下拉橡皮膜模拟吸气还是呼气，此时肺内气压大于还是小于外界大气压？", "膈（膈肌）；模拟吸气；肺内气压小于外界大气压", 6, "text"),
            ("吸入的氧气经肺泡进入血液，以及血液中二氧化碳进入肺泡，所依赖的共同物理原理是什么？", "气体扩散作用（气体由高浓度向低浓度扩散）", 4, "text"),
        ],
        solution="吸气时膈肌与肋间肌收缩→胸廓扩大→肺扩张→肺内气压低于大气压→气体入肺；肺泡与血液气体交换靠气体扩散。",
        hints=[
            "提示1（口诀：吸缩扩小入）：吸气时膈肌收缩下降、胸廓扩大、肺内压变小、气体进入。",
            "提示2（区分两类交换）：肺与外界靠呼吸运动（气压差），肺泡与血液靠气体扩散。",
            "提示3（对应部件）：橡皮膜 = 膈，气球 = 肺，玻璃罩 = 胸廓。",
        ],
    )


def _jb15_tech_urine_report(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-15", stage="junior", subject="biology", innovation_type="tech_context",
        context_carrier="临床体检解读·尿常规异常定位肾小球与肾小管病变",
        stem="【科技情境·体检报告解读】医院尿常规化验单显示：甲患者尿液中检出红细胞与大分子蛋白质；乙患者尿液中检出较多葡萄糖（但空腹血糖和胰岛素均正常）。",
        parts=[
            ("分别推断甲、乙两名患者肾单位中最可能发生病变的部位名称。", "甲：肾小球（滤过膜通透性异常增大）；乙：肾小管（重吸收葡萄糖功能障碍）", 6, "text"),
            ("健康人原尿中含有的全部葡萄糖是在肾单位的哪一部位被重新吸收回血液的？", "肾小管", 4, "text"),
        ],
        solution="肾小球滤过作用阻止血细胞和大分子蛋白进入原尿，异常则出现血尿/蛋白尿；肾小管重吸收全部葡萄糖、大部分水和部分无机盐。",
        hints=[
            "提示1（定位口诀）：尿里有血/蛋白找肾小球；血糖正常却尿糖找肾小管。",
            "提示2（三液对比）：血浆（有大分子蛋白和糖）→ 原尿（无大分子蛋白，有糖）→ 尿液（二者皆无）。",
            "提示3（区分糖尿病）：若伴随高血糖、胰岛素不足则是胰岛病变而非肾小管。",
        ],
    )


def _jb18_tech_yogurt_microbe(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-18", stage="junior", subject="biology", innovation_type="tech_context",
        context_carrier="食品生物技术·自制酸奶乳酸菌与酵母菌结构对比",
        stem="【科技情境·发酵食品】家庭自制酸奶依赖乳酸菌无氧发酵产乳酸，而蒸馒头依赖酵母菌发酵产生二氧化碳使面团蓬松。",
        parts=[
            ("从细胞结构角度指出乳酸菌（细菌）与酵母菌（真菌）最本质的区别。", "乳酸菌无成形的细胞核（原核生物），酵母菌有成形的细胞核（真核生物）", 5, "text"),
            ("制作酸奶时将鲜奶煮沸后为何必须冷却至约 $40^\\circ\\text{C}$ 再接种乳酸菌，且发酵容器需加盖密封？", "防高温杀死接种的乳酸菌；乳酸菌发酵产乳酸需无氧环境（密封隔氧）", 5, "text"),
        ],
        solution="细菌与真菌核心差异在于有无成形细胞核；高温杀菌后冷却防烫死菌种，密封提供厌氧条件。",
        hints=[
            "提示1（一字定乾坤）：细菌 = 无成形细胞核；真菌 = 有成形细胞核；病毒 = 无细胞结构。",
            "提示2（发酵搭档）：酸奶/泡菜用乳酸菌（无氧），馒头/酿酒用酵母菌。",
            "提示3（冷却再接种）：切忌滚烫牛奶直接倒菌粉。",
        ],
    )


def _jb22_open_sex_chrom(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-22", stage="junior", subject="biology", innovation_type="open_ended",
        context_carrier="科普辟谣·人的性别决定与生男生女均等概率",
        stem="【开放性科普·性别决定】一对健康夫妇已生育两个男孩，准备生育三孩时有人认为“前面连生两男，第三胎生女孩的概率会远高于 50%”。",
        parts=[
            ("写出正常男性体细胞、精子以及女性卵细胞各自的染色体组成（标明常染色体数与性染色体）。", "男体细胞：22对+XY；精子：22条+X 或 22条+Y；卵细胞：22条+X", 5, "text"),
            ("科学反驳上述错误观点，说明第三胎生女孩的理论概率及决定胎儿性别的受精时刻。", "概率仍为 50%（1/2）；两种精子与卵细胞结合机会均等且各胎相互独立，性别在受精卵形成瞬间即已决定", 5, "text"),
        ],
        solution="男性产生含 X 与含 Y 两种等概率精子，与仅含 X 的卵细胞随机结合，每胎生男生女概率恒为 50% 且彼此独立。",
        hints=[
            "提示1（体细胞成对、生殖细胞减半）：体细胞写“22对+XY/XX”，精子卵细胞写“22条+X/Y”。",
            "提示2（独立事件）：每次受精都是重新独立抽签，概率恒 1/2。",
            "提示3（纠偏时机）：性别在受精卵形成瞬间决定，与母亲无关。",
        ],
    )


def _jb24_tech_antibiotic_virus(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-24", stage="junior", subject="biology", innovation_type="tech_context",
        context_carrier="合理用药科普·抗生素对病毒无效与自然选择耐药菌",
        stem="【科技情境·合理用药】部分人患普通病毒性感冒时习惯自行服用青霉素、阿莫西林等抗生素（抗菌药），医生明确指出该做法不仅无效，滥用还会加剧超级耐药菌产生。",
        parts=[
            ("从病原体结构差异解释为何青霉素等抗生素能杀灭细菌却对感冒病毒无效。", "抗生素主要破坏细菌细胞壁或抑制细菌繁殖，而病毒无细胞结构（无细胞壁），抗生素无法起效", 5, "text"),
            ("用达尔文自然选择学说说明滥用抗生素导致细菌耐药性增强的原因（判断耐药变异是在用药前还是用药后产生的）。", "耐药变异在用药前就已随机存在，抗生素对细菌起了定向选择作用，保留耐药个体并逐代积累", 5, "text"),
        ],
        solution="病毒无细胞结构不受抗生素作用；变异是不定向且预先存在的，抗生素只是定向选择环境因子而非诱导变异。",
        hints=[
            "提示1（病毒结构）：蛋白质外壳 + 内部遗传物质，没有细胞膜和细胞壁。",
            "提示2（进化高频大坑）：绝不能说“抗生素使细菌产生了耐药变异”！变异在先、选择在后！",
            "提示3（安全用药）：抗生素属处方药（Rx），必须遵医嘱规范使用。",
        ],
    )


def _jb26_cross_greenhouse_yield(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-26", stage="junior", subject="biology", innovation_type="cross_discipline",
        context_carrier="智慧农学跨学科·现代温室增产与昼夜温差调控",
        stem="【跨学科综合·智慧大棚增产】现代智能蔬菜大棚在白天自动补光并适度通入 $\\text{CO}_2$ 气肥、升高棚温，夜间则开启通风显著降低棚内温度，使果蔬产量与含糖量大幅提升。",
        parts=[
            ("分别说明白天通入 $\\text{CO}_2$ 与夜间适当降温提高果蔬产量的生理学原理。", "白天增加 CO₂ 原料促进光合作用合成更多有机物；夜间无光只进行呼吸作用，降温可抑制呼吸减少有机物消耗", 6, "text"),
            ("若大棚内长期积水导致土壤板结缺氧，蔬菜容易烂根死亡，解释其细胞呼吸原因。", "根部缺氧无法正常进行有氧呼吸，无氧呼吸产生酒精毒害根细胞并供能不足导致烂根", 4, "text"),
        ],
        solution="增产核心 = 白天“开源”（强光合多制造）+ 夜间“节流”（降温弱呼吸少消耗）；及时松土排水保证根部有氧呼吸。",
        hints=[
            "提示1（净积累公式）：有机物净积累 = 光合制造 − 呼吸消耗。",
            "提示2（新疆哈密瓜特别甜）：同理，昼夜温差大，白天高光合、夜间低消耗。",
            "提示3（农田松土）：增加土壤含氧量，促根部呼吸吸收无机盐。",
        ],
        fig={"type": "photosynthesis", "params": {}, "strict_match": True},
    )


def _jb07_open_eco_bottle(rng: random.Random) -> dict[str, Any]:
    return inn_mp(
        code="JB-07", stage="junior", subject="biology", innovation_type="open_ended",
        context_carrier="开放性生态制作·密闭生态瓶成分设计与稳定性维持",
        stem="【开放性制作·自制生态瓶】同学们计划用透明玻璃瓶、河泥、池塘水、金鱼藻和小型孔雀鱼制作一个能长期维持平衡的密闭微型生态系统。",
        parts=[
            ("分别指出生态瓶中金鱼藻、小鱼、河泥微生物各自扮演的生态系统生物成分角色。", "金鱼藻：生产者；小鱼：消费者；河泥微生物：分解者", 5, "text"),
            ("为提高生态瓶存活时长，给出两条科学的养护摆放与配比建议（如光照与动植物比例）。", "放在散射光充足处（避免阳光直射暴晒升温）；植物量明显多于动物量（保证氧气与有机物供应）且勿装满水留空气层", 5, "text"),
        ],
        solution="完整生态系统需非生物物质能量 + 生产者、消费者、分解者；散射光提供持续能量且不过热，生产者足量支撑消费者。",
        hints=[
            "提示1（四大组成）：阳光空气水 + 生产、消费、分解缺一不可。",
            "提示2（避暴晒坑）：必须放散射光处，不能放暗处（不能光合）也不能暴晒（水温飙升闷死鱼）。",
            "提示3（营养级比例）：生产者远多于消费者才能维持能量金字塔稳定。",
        ],
        fig={"type": "ecosystem_pyramid", "params": {}, "strict_match": True},
    )


BIOLOGY_EXTRA_GENERATORS: list[tuple[str, str, str, str, Any]] = [
    # Senior Biology (+23)
    ("senior", "biology", "SB-01", "tech_context", _sb01_tech_mrna_lnp),
    ("senior", "biology", "SB-02", "tech_context", _sb02_tech_low_temp_detergent),
    ("senior", "biology", "SB-03", "lab_innovation", _sb03_lab_leaf_disk),
    ("senior", "biology", "SB-04", "tech_context", _sb04_tech_cancer_checkpoint),
    ("senior", "biology", "SB-05", "open_ended", _sb05_open_9331_ratio),
    ("senior", "biology", "SB-07", "new_definition", _sb07_new_def_central_dogma),
    ("senior", "biology", "SB-08", "open_ended", _sb08_open_breeding_select),
    ("senior", "biology", "SB-09", "tech_context", _sb09_tech_fever_homeostasis),
    ("senior", "biology", "SB-10", "lab_innovation", _sb10_lab_auxin_cutting),
    ("senior", "biology", "SB-11", "cross_discipline", _sb11_cross_carbon_neutral_eco),
    ("senior", "biology", "SB-12", "tech_context", _sb12_tech_pcr_primer),
    ("senior", "biology", "SB-14", "tech_context", _sb14_tech_halophyte_salt),
    ("senior", "biology", "SB-16", "open_ended", _sb16_open_mendel_verify),
    ("senior", "biology", "SB-18", "cross_discipline", _sb18_cross_dna_forensics),
    ("senior", "biology", "SB-19", "tech_context", _sb19_tech_epigenetic_bee),
    ("senior", "biology", "SB-20", "tech_context", _sb20_tech_gene_freq_screen),
    ("senior", "biology", "SB-22", "tech_context", _sb22_tech_local_anesthesia),
    ("senior", "biology", "SB-23", "tech_context", _sb23_tech_space_fluid_shift),
    ("senior", "biology", "SB-24", "tech_context", _sb24_tech_car_t_tumor),
    ("senior", "biology", "SB-25", "lab_innovation", _sb25_lab_hormone_seed),
    ("senior", "biology", "SB-26", "open_ended", _sb26_open_quadrat_error),
    ("senior", "biology", "SB-29", "lab_innovation", _sb29_lab_ferment_oxygen),
    ("senior", "biology", "SB-30", "tech_context", _sb30_tech_monoclonal_ab),
    # Junior Biology (+15)
    ("junior", "biology", "JB-01", "lab_innovation", _jb01_lab_microscope_focus),
    ("junior", "biology", "JB-03", "tech_context", _jb03_tech_diet_digestion),
    ("junior", "biology", "JB-04", "cross_discipline", _jb04_cross_oxygen_circ),
    ("junior", "biology", "JB-05", "tech_context", _jb05_tech_vaccine_reflex),
    ("junior", "biology", "JB-06", "open_ended", _jb06_open_trait_predict),
    ("junior", "biology", "JB-07", "open_ended", _jb07_open_eco_bottle),
    ("junior", "biology", "JB-08", "lab_innovation", _jb08_lab_mold_control),
    ("junior", "biology", "JB-09", "new_definition", _jb09_new_def_stem_cell),
    ("junior", "biology", "JB-11", "tech_context", _jb11_tech_smart_pollination),
    ("junior", "biology", "JB-13", "cross_discipline", _jb13_cross_lung_pressure),
    ("junior", "biology", "JB-15", "tech_context", _jb15_tech_urine_report),
    ("junior", "biology", "JB-18", "tech_context", _jb18_tech_yogurt_microbe),
    ("junior", "biology", "JB-22", "open_ended", _jb22_open_sex_chrom),
    ("junior", "biology", "JB-24", "tech_context", _jb24_tech_antibiotic_virus),
    ("junior", "biology", "JB-26", "cross_discipline", _jb26_cross_greenhouse_yield),
]
