"""高中生物 30 节点 · 与课标知识点严格对齐的中档 + 压轴模板 + 5 个核心实验多空题。"""

from __future__ import annotations

import random

from .common import mb, mk, pair, sq


# ---------------- SB-01 蛋白质核酸结构、细胞器分工与跨膜运输 ----------------
def _sb01_m(rng: random.Random):
    n, m = rng.choice([(100, 1), (100, 2), (120, 3), (80, 2)])
    return mk(
        f"${n}$ 个氨基酸脱水缩合形成 ${m}$ 条肽链，共形成多少个肽键？",
        n - m,
        f"肽键数 = 氨基酸数 - 肽链数 $={n}-{m}={n - m}$。",
        [n, n + m, n - m + 1],
        unit="个",
    )


def _sb01_h(rng: random.Random):
    a = rng.choice([15, 20, 25, 30])
    return mk(
        f"某双链 DNA 分子中腺嘌呤 A 占全部碱基的 ${a}\\%$，则鸟嘌呤 G 占全部碱基的百分比是多少？",
        50 - a,
        f"双链 DNA 中 A+G=50%，故 G%=50%-{a}%={50 - a}%。",
        [a, 50 + a, 100 - a],
        unit="%",
    )


# ---------------- SB-02 酶特性曲线与 ATP ----------------
def _sb02_m(rng: random.Random):
    return mk(
        "酶能显著加快化学反应速率，其作用机理是显著降低化学反应的____。",
        "活化能",
        "酶通过降低化学反应的活化能来加快反应速率，反应前后自身性质和数量不变。",
        ["温度", "pH"],
        answer_kind="text",
    )


def _sb02_h(rng: random.Random):
    return mk(
        "ATP（三磷酸腺苷）结构简式为 A—P~P~P，其中“~”表示高能磷酸键。ATP 水解为 ADP 时断裂的是____。",
        "高能磷酸键|高能磷酸键~",
        "ATP 水解为 ADP 时远离腺苷的那个高能磷酸键断裂，释放能量。",
        ["普通磷酸键", "肽键"],
        answer_kind="text",
    )


# ---------------- SB-03 呼吸作用与光合作用综合 ----------------
def _sb03_m(rng: random.Random):
    n = rng.choice([0.5, 1, 2])
    return mk(
        f"${n:g}\\text{{ mol}}$ 葡萄糖彻底氧化分解，消耗 O₂ 多少 mol？",
        6 * n,
        "有氧呼吸总反应式 C₆H₁₂O₆+6O₂+6H₂O→6CO₂+12H₂O+能量，1 mol 葡萄糖消耗 6 mol O₂。",
        [2 * n, 12 * n, 6],
        unit="mol",
    )


def _sb03_h(rng: random.Random):
    gross, resp, t = rng.choice([(10, 2, 4), (8, 2, 3), (12, 2, 4), (15, 3, 2)])
    net = round((gross - resp) * t, 1)
    net = int(net) if float(net).is_integer() else net
    return mk(
        f"某植物光照下总光合速率为 ${gross}\\text{{ mol/h}}$（固定 CO₂ 速率），呼吸速率为 ${resp}\\text{{ mol/h}}$。在 ${t}\\text{{ h}}$ 内该植物净固定 CO₂ 多少 mol？",
        net,
        f"净光合速率 $={gross}-{resp}={gross - resp}\\text{{ mol/h}}$，${t}\\text{{ h}}$ 净固定 $={net}\\text{{ mol}}$。",
        [gross * t, resp * t, round((gross + resp) * t, 1)],
        unit="mol",
    )


# ---------------- SB-04 有丝分裂与减数分裂 ----------------
def _sb04_m(rng: random.Random):
    return mk(
        "人的体细胞中含有 46 条染色体。在有丝分裂后期，着丝点分裂，姐妹染色单体分开成为两条染色体，此时细胞内染色体数目是多少条？",
        92,
        "有丝分裂后期染色体数目暂时加倍，46×2=92 条。",
        [46, 23, 184],
        unit="条",
    )


def _sb04_h(rng: random.Random):
    n = rng.choice([16, 24, 32])
    return mk(
        f"某动物体细胞的染色体数为 $2n={n}$。在其减数第二次分裂后期，细胞内染色体数目是多少条？",
        n,
        "减数第一次分裂后染色体数减半为 n；减数第二次分裂后期着丝点分裂，染色体数目暂时加倍恢复为 n（与体细胞相同）。",
        [n * 2, n // 2, n * 4],
        unit="条",
    )


# ---------------- SB-05 分离与自由组合定律 ----------------
def _sb05_m(rng: random.Random):
    return mk(
        "基因型为 Aa 的豌豆自交，后代显性个体中纯合子所占的比例是多少？",
        "1/3",
        "Aa×Aa 后代为 1AA:2Aa:1aa，显性个体（AA+Aa）中 AA 占 1/3。",
        ["1/2", "2/3", "1/4"],
        answer_kind="text",
    )


def _sb05_h(rng: random.Random):
    return mk(
        "基因型为 AaBb 与 aaBb 的个体杂交（两对基因独立遗传），后代中基因型为 Aabb 的个体占多少？",
        "1/8",
        "Aa×aa → Aa 占 1/2；Bb×Bb → bb 占 1/4；故 Aabb 占 1/2×1/4=1/8。",
        ["1/16", "1/4", "3/8"],
        answer_kind="text",
    )


# ---------------- SB-06 伴性遗传与系谱分析 ----------------
def _sb06_m(rng: random.Random):
    return mk(
        "人类红绿色盲为伴 X 染色体隐性遗传病。母亲为携带者（X^B X^b）、父亲色觉正常（X^B Y），他们生一个色盲男孩的概率是多少？",
        "1/4",
        "后代：X^B X^B、X^B X^b、X^B Y、X^b Y，色盲男孩 X^b Y 占 1/4。",
        ["1/2", "1/8", "3/4"],
        answer_kind="text",
    )


def _sb06_h(rng: random.Random):
    return mk(
        "抗维生素 D 佝偻病是一种患者中女性多于男性的遗传病，致病基因为显性且位于性染色体上，其遗传方式是伴____染色体显性遗传。",
        "X",
        "抗维生素D佝偻病致病基因位于 X 染色体上，为伴 X 显性遗传。",
        ["Y", "常"],
        answer_kind="text",
    )


# ---------------- SB-07 DNA 复制、转录翻译与中心法则 ----------------
def _sb07_m(rng: random.Random):
    k = rng.choice([2, 3, 4])
    return mk(
        f"一个被 ¹⁵N 标记的 DNA 分子，在含 ¹⁴N 的培养液中复制 ${k}$ 次，含亲代（¹⁵N）链的 DNA 分子有多少个？",
        2,
        "DNA 半保留复制，亲代两条 ¹⁵N 链分别进入两个子代 DNA 分子，故始终有 2 个 DNA 含亲代链。",
        [2 ** k, 1, 2 ** k - 2],
        unit="个",
    )


def _sb07_h(rng: random.Random):
    bases = rng.choice([180, 300, 600])
    return mk(
        f"一个 mRNA 分子含有 ${bases}$ 个碱基，若不考虑终止密码子等，最多能编码多少个氨基酸？",
        bases // 3,
        "mRNA 上每 3 个相邻碱基（1 个密码子）决定 1 个氨基酸，故最多 " + f"{bases // 3} 个。",
        [bases // 2, bases, bases // 6],
        unit="个",
    )


# ---------------- SB-08 基因突变、染色体变异与现代生物进化 ----------------
def _sb08_m(rng: random.Random):
    return mk(
        "基因突变是指 DNA 分子中发生碱基对的替换、增添和缺失，从而引起基因____的改变。",
        "结构|碱基序列",
        "基因突变会引起基因结构的改变（碱基序列改变），是新基因产生的途径。",
        ["数量", "表达"],
        answer_kind="text",
    )


def _sb08_h(rng: random.Random):
    return mk(
        "普通水稻是二倍体，体细胞中含有 2 个染色体组。四倍体水稻的体细胞中含有 4 个染色体组，则四倍体水稻产生的配子中含有多少个染色体组？",
        2,
        "配子中染色体组数为体细胞的一半：4÷2=2 个染色体组。",
        [4, 1, 8],
        unit="个",
    )


# ---------------- SB-09 神经调节、体液调节与免疫 ----------------
def _sb09_m(rng: random.Random):
    return mk(
        "神经纤维处于静息状态时，静息电位表现为外____内负，主要是由 K⁺ 外流形成的。",
        "正",
        "静息电位外正内负，K⁺ 外流维持；受刺激时 Na⁺ 内流形成动作电位。",
        ["负"],
        answer_kind="text",
    )


def _sb09_h(rng: random.Random):
    return mk(
        "兴奋在突触处只能单向传递，原因是神经递质只能由突触前膜释放，然后作用于突触后膜上的____。",
        "受体",
        "神经递质由突触前膜释放后作用于突触后膜特异性受体，故突触传递单向。",
        ["离子", "载体"],
        answer_kind="text",
    )


# ---------------- SB-10 生长素极性运输、两重性与植物激素实验 ----------------
def _sb10_m(rng: random.Random):
    return mk(
        "生长素的作用具有两重性：低浓度促进生长，高浓度抑制生长。植物顶端优势现象体现了生长素作用的____重性。",
        "两",
        "顶端优势中顶芽产生的生长素向下运输积累在侧芽，侧芽生长受抑制，体现两重性。",
        ["单", "专一"],
        answer_kind="text",
    )


def _sb10_h(rng: random.Random):
    return mk(
        "胚芽鞘感受单侧光刺激的部位在胚芽鞘的____，生长素横向运输也发生在此处。",
        "尖端|胚芽鞘尖端",
        "胚芽鞘尖端感受单侧光刺激，引起生长素横向运输，再向下运输使背光侧生长快。",
        ["基部", "伸长区"],
        answer_kind="text",
    )


# ---------------- SB-11 种群、群落与生态系统能量流动 ----------------
def _sb11_m(rng: random.Random):
    mark, cap, rec = rng.choice([(100, 80, 10), (80, 100, 10), (100, 60, 12)])
    return mk(
        f"调查某田鼠种群密度时，第一次捕获并标记 ${mark}$ 只，第二次捕获 ${cap}$ 只，其中带标记的有 ${rec}$ 只。该种群数量约为多少只？",
        mark * cap // rec,
        f"$N=\\dfrac{{M\\times C}}{{R}}=\\dfrac{{{mark}\\times{cap}}}{{{rec}}}={mark * cap // rec}$ 只。",
        [mark + cap, mark * rec // cap or 1, mark * cap // rec * 2],
        unit="只",
    )


def _sb11_h(rng: random.Random):
    a, b = rng.choice([(10000, 800), (10000, 1200), (50000, 4000), (20000, 1000)])
    return mk(
        f"某生态系统中第一营养级同化量为 ${a}\\text{{ kJ}}$，第二营养级同化量为 ${b}\\text{{ kJ}}$，求第一营养级到第二营养级的能量传递效率（%）。",
        round(b / a * 100, 1),
        f"传递效率 $=\\dfrac{{{b}}}{{{a}}}\\times100\\%={round(b / a * 100, 1)}\\%$。",
        [round(b / a * 1000, 1), round(b / a * 100 * 2, 1), b],
        unit="%",
    )


# ---------------- SB-12 发酵工程、PCR 与基因工程载体 ----------------
def _sb12_m(rng: random.Random):
    return mk(
        "基因工程中执行“分子手术刀”功能、能识别特定核苷酸序列并在特定位点切割 DNA 的工具酶是____。",
        "限制酶|限制性核酸内切酶",
        "基因工程工具：限制酶（分子手术刀）、DNA连接酶（分子缝合针）、载体（分子运输车）。",
        ["DNA连接酶", "解旋酶"],
        answer_kind="text",
    )


def _sb12_h(rng: random.Random):
    rounds = rng.choice([3, 4, 5])
    return mk(
        f"PCR 扩增时 DNA 分子数呈指数增长，1 个 DNA 分子经过 ${rounds}$ 轮循环后可得到多少个 DNA 分子？",
        2 ** rounds,
        f"每轮循环 DNA 数目加倍，${rounds}$ 轮后为 $2^{{{rounds}}}={2 ** rounds}$ 个。",
        [rounds * 2, 2 ** (rounds + 1), 2 ** rounds + 1],
        unit="个",
    )


# ---------------- SB-13 自由水/结合水与有机物鉴定实验 ----------------
def _sb13_m(rng: random.Random):
    free, bound = rng.choice([(90, 10), (85, 15), (80, 20), (95, 5)])
    return mk(
        f"某细胞中自由水为 ${free}\\text{{ g}}$、结合水为 ${bound}\\text{{ g}}$，求该细胞中自由水与结合水的比值。",
        round(free / bound, 2),
        f"比值 $=\\dfrac{{{free}}}{{{bound}}}={round(free / bound, 2)}$，比值越大细胞代谢越旺盛。",
        [round(bound / free, 2), free, bound],
    )


def _sb13_h(rng: random.Random):
    return mk(
        "检测生物组织中的还原糖时，使用斐林试剂并水浴加热，若含还原糖则出现____色沉淀。",
        "砖红",
        "斐林试剂与还原糖在水浴加热条件下反应生成砖红色氧化亚铜沉淀。",
        ["紫", "橘黄"],
        answer_kind="text",
    )


def _sb13_exp(rng: random.Random):
    return mb(
        "生物组织中还原糖、脂肪和蛋白质的鉴定实验：分别用斐林试剂、苏丹Ⅲ染液和双缩脲试剂检测。",
        [
            sq("检测还原糖时，斐林试剂甲液和乙液应____（先混合后使用/分别加入）后再注入样液", "先混合后使用|混合后使用", 2, "text"),
            sq("脂肪被苏丹Ⅲ染液染成____色，需用体积分数 50% 的酒精洗去浮色", "橘黄", 2, "text"),
            sq("蛋白质与双缩脲试剂发生反应，溶液呈____色", "紫", 2, "text"),
        ],
        "斐林试剂需现配现用（先混合）；脂肪被苏丹Ⅲ染成橘黄色；蛋白质与双缩脲试剂呈紫色。",
        tags=["科学探究"],
    )


# ---------------- SB-14 渗透作用、质壁分离与跨膜运输 ----------------
def _sb14_m(rng: random.Random):
    return mk(
        "植物细胞发生质壁分离的结构基础是原生质层相当于一层____膜，细胞液与外界溶液之间存在浓度差。",
        "半透",
        "原生质层（细胞膜、液泡膜及两层膜之间的细胞质）具有选择透过性，相当于半透膜。",
        ["选择透过", "全透"],
        answer_kind="text",
    )


def _sb14_h(rng: random.Random):
    return mk(
        "将哺乳动物红细胞放入质量分数为 0.9% 的 NaCl 溶液（与血浆渗透压相当）中，红细胞的形态____（填“不变”“皱缩”或“涨破”）。",
        "不变",
        "0.9% NaCl 溶液为等渗溶液，细胞内外渗透压相等，红细胞形态保持不变。",
        ["皱缩", "涨破"],
        answer_kind="text",
    )


def _sb14_exp(rng: random.Random):
    return mb(
        "观察紫色洋葱鳞片叶外表皮细胞的质壁分离与复原：先滴加 0.3 g/mL 蔗糖溶液，再滴加清水。",
        [
            sq("显微镜下观察到紫色液泡体积____（缩小/增大），原生质层与细胞壁分离，即发生质壁分离", "缩小", 2, "text"),
            sq("质壁分离时，细胞液浓度逐渐升高，吸水能力逐渐____（增强/减弱）", "增强", 2, "text"),
            sq("随后在盖玻片一侧滴加清水，另一侧用吸水纸吸引，液泡颜色变浅、体积增大，发生质壁分离____", "复原", 3, "text"),
        ],
        "外界蔗糖溶液浓度大于细胞液浓度，细胞失水，液泡缩小、颜色变深，细胞液浓度升高吸水能力增强；滴加清水后细胞吸水发生质壁分离复原。",
        tags=["科学探究"],
    )


# ---------------- SB-15 细胞分化、全能性、衰老与凋亡 ----------------
def _sb15_m(rng: random.Random):
    return mk(
        "细胞分化的实质是基因的选择性表达，在此过程中细胞的遗传物质____（填“改变”或“不变”）。",
        "不变",
        "细胞分化是基因选择性表达的结果，遗传物质不发生改变。",
        ["改变"],
        answer_kind="text",
    )


def _sb15_h(rng: random.Random):
    return mk(
        "由基因决定的细胞自动结束生命的过程，对生物体正常发育和维持内部环境稳定有重要意义，这一过程称为细胞____。",
        "凋亡",
        "细胞凋亡是由基因决定的程序性死亡；细胞坏死是病理性的非正常死亡。",
        ["坏死", "衰老"],
        answer_kind="text",
    )


# ---------------- SB-16 孟德尔豌豆杂交实验与测交 ----------------
def _sb16_m(rng: random.Random):
    return mk(
        "某显性性状植株与隐性纯合子测交，后代中显性个体与隐性个体数量接近 1:1，则该植株的基因型最可能是____。",
        "Aa",
        "测交后代显隐比约 1:1，说明待测个体产生两种等比例配子，基因型为杂合子 Aa。",
        ["AA", "aa"],
        answer_kind="text",
    )


def _sb16_h(rng: random.Random):
    return mk(
        "孟德尔选用豌豆作为遗传实验材料，原因之一是豌豆是____传粉、闭花受粉植物，自然状态下一般为纯种。",
        "自花",
        "豌豆自花传粉且闭花受粉，自然状态下为纯种，便于进行人工杂交实验。",
        ["异花", "风媒"],
        answer_kind="text",
    )


# ---------------- SB-17 萨顿假说、摩尔根果蝇实验与连锁互换 ----------------
def _sb17_m(rng: random.Random):
    return mk(
        "萨顿根据基因与染色体在行为上的平行关系，提出了基因在染色体上的假说，他使用的方法是____推理法。",
        "类比",
        "萨顿运用类比推理法提出基因位于染色体上的假说；摩尔根用假说—演绎法证明。",
        ["演绎", "归纳"],
        answer_kind="text",
    )


def _sb17_h(rng: random.Random):
    return mk(
        "摩尔根用果蝇杂交实验证明基因位于染色体上，他研究的果蝇眼色相对性状是红眼和____眼。",
        "白",
        "摩尔根发现白眼雄果蝇，通过杂交实验证明控制眼色的基因位于 X 染色体上。",
        ["黑", "红"],
        answer_kind="text",
    )


# ---------------- SB-18 碱基互补配对计算与半保留复制/PCR ----------------
def _sb18_m(rng: random.Random):
    a = rng.choice([15, 20, 25, 30])
    return mk(
        f"某双链 DNA 分子中腺嘌呤 A 占碱基总数的 ${a}\\%$，则胞嘧啶 C 占碱基总数的百分比是多少？",
        50 - a,
        "双链 DNA 中 A=T、G=C，且 A+C=50%，故 C%=50%-A%=" + f"{50 - a}%。",
        [a, 100 - a, 50 + a],
        unit="%",
    )


def _sb18_h(rng: random.Random):
    k = rng.choice([2, 3, 4])
    return mk(
        f"一个被 ¹⁵N 标记的 DNA 分子在含 ¹⁴N 的培养液中复制 ${k}$ 次，含 ¹⁴N 的 DNA 分子共有多少个？",
        2 ** k,
        "半保留复制，复制后所有子代 DNA 都含 ¹⁴N 新链，总数 $=2^" + f"{{{k}}}={2 ** k}$ 个。",
        [2, 2 ** (k - 1), 2 ** k - 2],
        unit="个",
    )


def _sb18_exp(rng: random.Random):
    return mb(
        "洋葱 DNA 粗提取与鉴定：将洋葱切碎研磨，用 NaCl 溶液溶解 DNA，加入冷酒精析出 DNA，再用二苯胺试剂沸水浴鉴定。",
        [
            sq("研磨洋葱时加入洗涤剂，作用是溶解细胞膜；加入食盐（NaCl）的作用是溶解____", "DNA", 2, "text"),
            sq("向滤液中加入体积分数 95% 的冷酒精后，DNA 会析出并____成白色丝状物", "卷曲|析出", 2, "text"),
            sq("鉴定 DNA 时，向试管中加入二苯胺试剂并沸水浴加热约 5~10 min，溶液呈____色说明含 DNA", "蓝", 2, "text"),
        ],
        "洗涤剂溶解膜脂，食盐溶解DNA；DNA不溶于冷酒精而析出；二苯胺沸水浴显蓝色。",
        tags=["科学探究"],
    )


# ---------------- SB-19 DNA 甲基化、组蛋白修饰与密码子简并性 ----------------
def _sb19_m(rng: random.Random):
    return mk(
        "密码子简并性是指一种氨基酸可以由____种密码子编码，从而在一定程度上降低基因突变对蛋白质结构的影响。",
        "多|多种|几",
        "一种氨基酸可由多种密码子编码的现象称为密码子简并性。",
        ["一|1", "零"],
        answer_kind="text",
    )


def _sb19_h(rng: random.Random):
    return mk(
        "DNA 甲基化等修饰不改变 DNA 碱基序列，但能影响基因的____，从而使表型发生可遗传变化，属于表观遗传。",
        "表达",
        "DNA甲基化、组蛋白修饰等通过影响基因转录（表达）调控表型，属于表观遗传。",
        ["复制", "数量"],
        answer_kind="text",
    )


# ---------------- SB-20 人类遗传病调查与哈迪-温伯格基因频率 ----------------
def _sb20_m(rng: random.Random):
    aa = rng.choice([10, 20, 30])
    f = round((100 - aa - 40) / 100 + 0.4 / 2, 2)
    return mk(
        f"某二倍体种群中，基因型 AA 的个体占 {100 - 40 - aa}%、Aa 占 40%、aa 占 {aa}%，求 A 基因的频率。",
        f,
        f"A 基因频率 = AA 频率 + 1/2×Aa 频率 = {round((100 - 40 - aa) / 100, 2)}+0.20={f}。",
        [round(f / 2, 2), 0.4, round(aa / 100, 2)],
    )


def _sb20_h(rng: random.Random):
    q = rng.choice([0.01, 0.02, 0.05])
    return mk(
        f"某常染色体隐性遗传病在人群中的发病率为 ${round(q * q, 4)}$（即 $1/{round(1 / (q * q))}$）。若人群处于遗传平衡，致病基因 a 的频率是多少？",
        q,
        f"隐性病 aa 频率 $q^2={round(q * q, 4)}$，故 $q={q}$。",
        [round(q * q, 4), round(1 - q, 2), round(q / 2, 3)],
    )


# ---------------- SB-21 内环境组成、理化性质与组织水肿 ----------------
def _sb21_m(rng: random.Random):
    return mk(
        "人体内环境主要由血浆、组织液和淋巴（淋巴液）组成，血细胞直接生活的内环境是____。",
        "血浆",
        "血细胞生活在血浆中，组织细胞生活在组织液中，淋巴细胞生活在淋巴和血浆中。",
        ["组织液", "淋巴"],
        answer_kind="text",
    )


def _sb21_h(rng: random.Random):
    return mk(
        "长期营养不良会导致血浆蛋白减少，血浆渗透压降低，水分更多地滞留在组织液中，从而引起____。",
        "组织水肿|水肿",
        "血浆蛋白减少使血浆渗透压降低，组织液回流减少，导致组织水肿。",
        ["贫血", "尿毒症"],
        answer_kind="text",
    )


# ---------------- SB-22 静息电位、动作电位与突触单向传递 ----------------
def _sb22_m(rng: random.Random):
    return mk(
        "神经纤维处于静息状态时，静息电位表现为外正内负，这一电位主要是由____外流形成的。",
        "K+|钾离子",
        "静息电位主要由 K⁺ 外流维持，受刺激时 Na⁺ 内流形成动作电位。",
        ["Na+|钠离子", "Cl-|氯离子"],
        answer_kind="text",
    )


def _sb22_h(rng: random.Random):
    return mk(
        "神经纤维受刺激产生动作电位时，膜电位变为外负内正，这主要是由____内流形成的。",
        "Na+|钠离子",
        "动作电位主要由 Na⁺ 内流形成；静息电位主要由 K⁺ 外流形成。",
        ["K+|钾离子", "Ca2+|钙离子"],
        answer_kind="text",
    )


# ---------------- SB-23 下丘脑—垂体—甲状腺轴与血糖水盐调节 ----------------
def _sb23_m(rng: random.Random):
    return mk(
        "寒冷环境中，人体通过神经—体液调节使甲状腺激素分泌量____（填“增加”或“减少”），从而促进新陈代谢、增加产热。",
        "增加",
        "寒冷刺激下，下丘脑分泌促甲状腺激素释放激素，最终使甲状腺激素分泌增加，产热增多。",
        ["减少"],
        answer_kind="text",
    )


def _sb23_h(rng: random.Random):
    return mk(
        "细胞外液渗透压升高时，____分泌的抗利尿激素增加，经垂体释放后促进肾小管和集合管对水的重吸收。",
        "下丘脑",
        "抗利尿激素由下丘脑分泌、垂体释放，作用于肾小管和集合管促进重吸收水。",
        ["垂体", "甲状腺"],
        answer_kind="text",
    )


# ---------------- SB-24 辅助性 T 细胞、体液免疫与二次免疫 ----------------
def _sb24_m(rng: random.Random):
    return mk(
        "在体液免疫中，B 细胞受抗原刺激后增殖分化为浆细胞，浆细胞能产生并分泌____。",
        "抗体",
        "浆细胞（效应B细胞）分泌抗体，与相应抗原特异性结合。",
        ["淋巴因子", "溶菌酶"],
        answer_kind="text",
    )


def _sb24_h(rng: random.Random):
    return mk(
        "二次免疫反应比初次免疫反应更快、更强，是因为机体在初次免疫后保留了针对该抗原的____细胞。",
        "记忆",
        "记忆细胞再次接触相同抗原时迅速增殖分化为浆细胞，产生更强免疫应答。",
        ["吞噬", "干细胞"],
        answer_kind="text",
    )


# ---------------- SB-25 植物激素协同拮抗与光敏色素 ----------------
def _sb25_m(rng: random.Random):
    return mk(
        "植物体内促进果实成熟的激素是____（填激素名称），它能促进果实中淀粉等物质转化。",
        "乙烯",
        "乙烯促进果实成熟；生长素促进生长、赤霉素促进细胞伸长、脱落酸抑制萌发。",
        ["脱落酸", "生长素"],
        answer_kind="text",
    )


def _sb25_h(rng: random.Random):
    return mk(
        "抑制种子萌发、促进叶和果实衰老脱落的植物激素是____。",
        "脱落酸",
        "脱落酸促进休眠、抑制种子萌发，促进器官衰老脱落；赤霉素解除休眠。",
        ["赤霉素", "细胞分裂素"],
        answer_kind="text",
    )


# ---------------- SB-26 样方法、标记重捕法、K/2 与种间关系 ----------------
def _sb26_m(rng: random.Random):
    return mk(
        "调查草地蒲公英等双子叶植物的种群密度，常用方法是____法。",
        "样方",
        "植物及活动能力弱的动物常用样方法；活动能力强的动物用标记重捕法。",
        ["标记重捕", "抽样检测"],
        answer_kind="text",
    )


def _sb26_h(rng: random.Random):
    return mk(
        "渔业捕捞后应使种群数量维持在 K/2 左右，因为此时种群增长速率最____（填“大”或“小”），有利于种群迅速恢复。",
        "大|快",
        "K/2 时种群增长速率最大，捕捞后维持在此水平可实现最大持续产量。",
        ["小|慢"],
        answer_kind="text",
    )


# ---------------- SB-27 群落演替、空间结构与生态位 ----------------
def _sb27_m(rng: random.Random):
    return mk(
        "火灾后的草原恢复、弃耕农田上的群落恢复，原有土壤条件基本保留，这类演替属于____演替。",
        "次生",
        "原有土壤条件基本保留、保留了种子或繁殖体的演替为次生演替；裸岩上的为初生演替。",
        ["初生"],
        answer_kind="text",
    )


def _sb27_h(rng: random.Random):
    return mk(
        "森林群落中植物在垂直方向上具有明显的分层现象，这种分层主要与____（填“光照”或“温度”）有关。",
        "光照",
        "群落垂直结构中植物分层主要取决于光照强度，动物分层依赖栖息空间和食物。",
        ["温度"],
        answer_kind="text",
    )


# ---------------- SB-28 能量流动、碳循环与生态工程 ----------------
def _sb28_m(rng: random.Random):
    a, b = rng.choice([(10000, 800), (10000, 1200), (50000, 4000), (20000, 1000)])
    return mk(
        f"某生态系统中第一营养级同化量为 ${a}\\text{{ kJ}}$，第二营养级同化量为 ${b}\\text{{ kJ}}$，第一营养级到第二营养级的能量传递效率是多少（%）？",
        round(b / a * 100, 1),
        f"传递效率 $=\\dfrac{{{b}}}{{{a}}}\\times100\\%={round(b / a * 100, 1)}\\%$。",
        [round(b / a * 1000, 1), round(b / a * 100 * 2, 1), b],
        unit="%",
    )


def _sb28_h(rng: random.Random):
    return mk(
        "碳在生物群落与非生物环境之间主要以____的形式循环，主要通过光合作用和呼吸作用实现。",
        "CO2|二氧化碳",
        "碳在群落与非生物环境间以 CO₂ 形式循环；在群落内部以含碳有机物形式流动。",
        ["有机物", "碳酸盐"],
        answer_kind="text",
    )


# ---------------- SB-29 发酵工程与微生物计数 ----------------
def _sb29_m(rng: random.Random):
    return mk(
        "制作果酒利用的微生物是____，其无氧呼吸产生酒精和 CO₂。",
        "酵母菌",
        "酵母菌无氧条件下进行酒精发酵制作果酒；醋酸菌制作果醋；乳酸菌制作泡菜。",
        ["醋酸菌", "乳酸菌"],
        answer_kind="text",
    )


def _sb29_h(rng: random.Random):
    a, b, c = rng.choice([(210, 230, 250), (180, 220, 200), (300, 280, 260), (120, 130, 140)])
    avg = (a + b + c) // 3
    return mk(
        f"用稀释涂布平板法计数某菌液，同一稀释度下三个平板的菌落数分别为 ${a}$、${b}$、${c}$，则平均菌落数为多少个？",
        avg,
        f"平均菌落数 $=\\dfrac{{{a}+{b}+{c}}}{{3}}={avg}$ 个，选取菌落数 30~300 的平板计数较准确。",
        [max(a, b, c), min(a, b, c), avg * 3],
        unit="个",
    )


def _sb29_exp(rng: random.Random):
    return mb(
        "制作果酒：将新鲜葡萄冲洗后榨汁，装入发酵瓶，留约 1/3 空间，密封并在 18~30℃ 下发酵。",
        [
            sq("发酵瓶留约 1/3 空间，目的是先让酵母菌进行有氧繁殖，同时防止发酵过程中产生的____造成发酵液溢出", "CO2|二氧化碳", 2, "text"),
            sq("果酒发酵过程中，酵母菌主要进行无氧呼吸，发酵液的 pH 会逐渐____（升高/降低）", "降低", 2, "text"),
            sq("若发酵温度过高（超过 40℃），酵母菌会死亡，导致发酵____（失败/加速）", "失败", 3, "text"),
        ],
        "留 1/3 空间供有氧繁殖并防 CO₂ 溢出；无氧呼吸产生 CO₂ 溶于水使 pH 降低；高温使酶失活、酵母菌死亡。",
        tags=["科学探究"],
    )


# ---------------- SB-30 植物组织培养、单克隆抗体与 PCR 引物 ----------------
def _sb30_m(rng: random.Random):
    return mk(
        "植物组织培养中，离体的植物组织或细胞经过脱分化形成____组织，再经再分化形成芽和根。",
        "愈伤",
        "脱分化形成排列疏松、无定形的愈伤组织；再分化形成芽、根等器官。",
        ["分生", "薄壁"],
        answer_kind="text",
    )


def _sb30_h(rng: random.Random):
    return mk(
        "单克隆抗体制备过程中，第一次筛选出杂交瘤细胞，第二次筛选的目的是获得能产生特定抗体的____细胞。",
        "杂交瘤",
        "第二次筛选通过克隆化培养和抗体检测，筛选出能产生特定抗体的杂交瘤细胞。",
        ["浆", "B淋巴"],
        answer_kind="text",
    )


def _sb30_exp(rng: random.Random):
    return mb(
        "菊花的植物组织培养：取菊花茎段作为外植体，经消毒后在无菌条件下接种到培养基，培养过程需控制适宜的激素比例和光照。",
        [
            sq("外植体接种前需用体积分数 70% 的酒精和次氯酸钠溶液进行____处理", "消毒", 2, "text"),
            sq("外植体经脱分化形成愈伤组织，再经再分化形成芽和根；在再分化阶段，培养基中生长素与细胞分裂素的比值较____（高/低）时有利于生根", "高", 2, "text"),
            sq("整个组织培养过程必须在____条件下进行，防止杂菌污染导致培养失败", "无菌", 2, "text"),
        ],
        "外植体用70%酒精和次氯酸钠消毒；再分化时生长素/细胞分裂素比值高有利于生根；全过程需无菌操作。",
        tags=["科学探究"],
    )


# ---------------- 注册表 ----------------
TEMPLATES = []
TEMPLATES += pair("SB-01", _sb01_m, _sb01_h, 1, m_unit="个", h_unit="%")
TEMPLATES += pair("SB-02", _sb02_m, _sb02_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("SB-03", _sb03_m, _sb03_h, 2, m_unit="mol", h_unit="mol")
TEMPLATES += pair("SB-04", _sb04_m, _sb04_h, 5, m_unit="条", h_unit="条")
TEMPLATES += pair("SB-05", _sb05_m, _sb05_h, 4, m_style="text", h_style="text")
TEMPLATES += pair("SB-06", _sb06_m, _sb06_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-07", _sb07_m, _sb07_h, 4, m_unit="个")
TEMPLATES += pair("SB-08", _sb08_m, _sb08_h, 5, m_style="text")
TEMPLATES += pair("SB-09", _sb09_m, _sb09_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-10", _sb10_m, _sb10_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-11", _sb11_m, _sb11_h, 6, m_unit="只", h_unit="%")
TEMPLATES += pair("SB-12", _sb12_m, _sb12_h, 5, m_style="text", h_unit="个")
TEMPLATES += pair("SB-13", _sb13_m, _sb13_h, 1, h_style="text")
TEMPLATES += pair("SB-14", _sb14_m, _sb14_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("SB-15", _sb15_m, _sb15_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("SB-16", _sb16_m, _sb16_h, 4, m_style="text", h_style="text")
TEMPLATES += pair("SB-17", _sb17_m, _sb17_h, 5, m_style="text", h_style="text")
TEMPLATES += pair("SB-18", _sb18_m, _sb18_h, 4, m_unit="%", h_unit="个")
TEMPLATES += pair("SB-19", _sb19_m, _sb19_h, 5, m_style="text", h_style="text")
TEMPLATES += pair("SB-20", _sb20_m, _sb20_h, 6)
TEMPLATES += pair("SB-21", _sb21_m, _sb21_h, 2, m_style="text", h_style="text")
TEMPLATES += pair("SB-22", _sb22_m, _sb22_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-23", _sb23_m, _sb23_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-24", _sb24_m, _sb24_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-25", _sb25_m, _sb25_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-26", _sb26_m, _sb26_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-27", _sb27_m, _sb27_h, 6, m_style="text", h_style="text")
TEMPLATES += pair("SB-28", _sb28_m, _sb28_h, 6, h_unit="%", h_style="text")
TEMPLATES += pair("SB-29", _sb29_m, _sb29_h, 5, m_style="text", h_unit="个")
TEMPLATES += pair("SB-30", _sb30_m, _sb30_h, 5, m_style="text", h_style="text")

_EXP = [
    ("SB-13", _sb13_exp), ("SB-14", _sb14_exp), ("SB-18", _sb18_exp),
    ("SB-29", _sb29_exp), ("SB-30", _sb30_exp),
]
for _code, _fn in _EXP:
    TEMPLATES.append((_code, "medium", 1, 58, "experiment", "", _fn))