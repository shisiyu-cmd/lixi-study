"""初中生物 26 节点 · 与课标知识点严格对齐的中档 + 压轴模板 + 4 个实验多空题。"""

from __future__ import annotations

import random

from .common import mb, mk, pair, sq


# ---------------- JB-01 显微镜操作与动植物细胞结构比较 ----------------
def _jb01_m(rng: random.Random):
    eyepiece, obj = rng.choice([(10, 40), (5, 40), (10, 10), (15, 40)])
    return mk(
        f"显微镜的目镜为 ${eyepiece}\\times$、物镜为 ${obj}\\times$，该显微镜的放大倍数是多少倍？",
        eyepiece * obj,
        f"显微镜放大倍数 $=$ 目镜倍数 $\\times$ 物镜倍数 $={eyepiece}\\times{obj}={eyepiece * obj}$ 倍。",
        [eyepiece + obj, eyepiece * obj * 2, eyepiece * obj // 2],
        unit="倍",
    )


def _jb01_h(rng: random.Random):
    return mk(
        "制作人的口腔上皮细胞临时装片时，为保持细胞正常形态，应在载玻片中央滴加____（填“清水”或“生理盐水”）。",
        "生理盐水",
        "动物细胞没有细胞壁，滴加 0.9% 生理盐水可维持细胞正常形态，防止吸水涨破。",
        ["清水"],
        answer_kind="text",
    )


def _jb01_exp(rng: random.Random):
    return mb(
        "制作洋葱鳞片叶内表皮细胞临时装片并用显微镜观察：擦片、滴水、取材、展平、盖片、染色。",
        [
            sq("制作植物细胞临时装片时，载玻片中央应滴加____（清水/生理盐水）", "清水", 2, "text"),
            sq("盖盖玻片时让一侧先接触水滴再缓缓放下，目的是避免产生____", "气泡", 2, "text"),
            sq("染色时在盖玻片一侧滴碘液，用吸水纸从另一侧吸引，使染液浸润标本；细胞内染色最深的结构是____", "细胞核", 3, "text"),
        ],
        "植物细胞装片滴清水；缓盖防气泡；碘液使细胞核着色最深。",
        tags=["科学探究"],
    )


# ---------------- JB-02 光合、呼吸、蒸腾综合及曲线 ----------------
def _jb02_m(rng: random.Random):
    gross, resp = rng.choice([(12, 4), (15, 5), (10, 3), (18, 6)])
    return mk(
        f"某植物在光照下总光合速率（固定 CO₂ 的速率）为 ${gross}$，呼吸作用释放 CO₂ 的速率为 ${resp}$，单位相同。求该植物的净光合速率。",
        gross - resp,
        f"净光合速率 $=$ 总光合速率 $-$ 呼吸速率 $={gross}-{resp}={gross - resp}$。",
        [gross + resp, resp, gross],
    )


def _jb02_h(rng: random.Random):
    made, used = rng.choice([(200, 50), (300, 80), (400, 120), (180, 60)])
    return mk(
        f"某植物一天中光合作用制造的有机物为 ${made}\\text{{ g}}$，呼吸作用消耗的有机物为 ${used}\\text{{ g}}$，该植物一天净积累的有机物是多少克？",
        made - used,
        f"净积累量 = 光合制造量 - 呼吸消耗量 $={made}-{used}={made - used}\\text{{ g}}$。",
        [made + used, used, made],
        unit="g",
    )


def _jb02_exp(rng: random.Random):
    return mb(
        "探究“绿叶在光下制造淀粉”的实验：暗处理→遮光→光照→脱色→漂洗→滴加碘液。",
        [
            sq("实验前把盆栽植物放在黑暗处一昼夜，目的是让叶片中原有的____运走或耗尽", "淀粉", 2, "text"),
            sq("脱色时应把叶片放入盛有酒精的小烧杯中，____（隔水/直接）加热，防止酒精燃烧", "隔水", 2, "text"),
            sq("向脱色后的叶片滴加碘液，见光部分变____色，遮光部分不变蓝", "蓝", 3, "text"),
        ],
        "暗处理耗尽原有淀粉；酒精脱色需隔水加热；见光部分进行光合作用产生淀粉，遇碘变蓝。",
        tags=["科学探究"],
    )


# ---------------- JB-03 食物消化吸收与肺泡/组织气体交换 ----------------
def _jb03_m(rng: random.Random):
    return mk(
        "淀粉在口腔中开始被消化，最终在消化道内被分解为____。",
        "葡萄糖",
        "淀粉在唾液淀粉酶作用下初步分解为麦芽糖，最终在小肠内分解为葡萄糖。",
        ["氨基酸", "甘油"],
        answer_kind="text",
    )


def _jb03_h(rng: random.Random):
    return mk(
        "人体吸入的氧气通过肺泡与血液的气体交换进入血液，经血液循环运输，最终在组织细胞的____中参与呼吸作用被利用。",
        "线粒体",
        "氧气最终在组织细胞的线粒体中参与有氧呼吸，分解有机物释放能量。",
        ["细胞核", "叶绿体"],
        answer_kind="text",
    )


# ---------------- JB-04 血液循环路径、心脏结构与尿液形成过程 ----------------
def _jb04_m(rng: random.Random):
    return mk(
        "体循环的起点是心脏的____（填“左心室”或“右心室”），终点是右心房。",
        "左心室",
        "体循环：左心室→主动脉→全身毛细血管→上、下腔静脉→右心房。",
        ["右心室"],
        answer_kind="text",
    )


def _jb04_h(rng: random.Random):
    return mk(
        "一个健康成年人每天形成原尿约 150 L，最终排出尿液约 1.5 L，则肾小管对水分的重吸收率约为多少（%）？",
        99,
        "重吸收率 $=\\dfrac{150-1.5}{150}\\times100\\%=99\\%$。",
        [1, 90, 95],
        unit="%",
    )


# ---------------- JB-05 反射弧结构、激素作用与传染病免疫 ----------------
def _jb05_m(rng: random.Random):
    return mk(
        "反射弧包括感受器、传入神经、神经中枢、传出神经和____五部分。",
        "效应器",
        "反射弧五部分：感受器→传入神经→神经中枢→传出神经→效应器。",
        ["神经节", "脊髓"],
        answer_kind="text",
    )


def _jb05_h(rng: random.Random):
    return mk(
        "若某人的传出神经受损，其他结构正常，刺激感受器后他____（填“有”或“无”）感觉，但肌肉不能收缩。",
        "有",
        "神经冲动仍可经传入神经传到大脑皮层形成感觉，但传出神经受损无法传到效应器。",
        ["无"],
        answer_kind="text",
    )


# ---------------- JB-06 基因显隐性判断与遗传图谱 ----------------
def _jb06_m(rng: random.Random):
    return mk(
        "双眼皮（A）对单眼皮（a）为显性。基因型均为 Aa 的夫妇生育一个单眼皮孩子的概率是多少（%）？",
        25,
        "Aa×Aa 后代基因型 1AA:2Aa:1aa，单眼皮 aa 占 1/4=25%。",
        [50, 75, 100],
        unit="%",
    )


def _jb06_h(rng: random.Random):
    return mk(
        "白化病为常染色体隐性遗传病。一对表现正常的夫妇均携带致病基因（Aa），他们生育一个表现正常孩子的概率是多少（%）？",
        75,
        "Aa×Aa 后代中 aa 患病占 1/4，正常（AA+Aa）占 3/4=75%。",
        [25, 50, 100],
        unit="%",
    )


# ---------------- JB-07 食物链食物网、物质循环与生态平衡 ----------------
def _jb07_m(rng: random.Random):
    return mk(
        "在“草→兔→鹰”食物链中，数量最多、能量最多的生物是____。",
        "草|生产者",
        "食物链起点是生产者，能量沿食物链逐级递减，生产者数量最多、能量最多。",
        ["兔", "鹰"],
        answer_kind="text",
    )


def _jb07_h(rng: random.Random):
    total = rng.choice([10000, 5000, 2000])
    return mk(
        f"某生态系统中生产者固定的太阳能为 ${total}\\text{{ kJ}}$，按能量传递效率 10%~20% 计算，流入初级消费者的能量最多是多少 kJ？",
        round(total * 0.2, 1),
        f"能量传递效率最高为 20%，流入初级消费者的能量最多为 ${total}\\times20\\%={round(total * 0.2, 1)}\\text{{ kJ}}$。",
        [round(total * 0.1, 1), round(total * 0.02, 1), total],
        unit="kJ",
    )


# ---------------- JB-08 单一变量原则与对照实验 ----------------
def _jb08_m(rng: random.Random):
    return mk(
        "探究“光对鼠妇分布的影响”时，实验的唯一变量应是____（填“光”或“温度”）。",
        "光",
        "单一变量原则：该实验探究光的影响，除光照外其他条件均应相同且适宜。",
        ["温度", "水分"],
        answer_kind="text",
    )


def _jb08_h(rng: random.Random):
    total, germ = rng.choice([(100, 85), (100, 92), (50, 44), (200, 170)])
    pct = round(germ / total * 100, 1)
    pct = int(pct) if float(pct).is_integer() else pct
    return mk(
        f"某小组取 ${total}$ 粒种子进行发芽实验，一周后有 ${germ}$ 粒萌发，求这批种子的发芽率（%）。",
        pct,
        f"发芽率 $=\\dfrac{{{germ}}}{{{total}}}\\times100\\%={pct}\\%$。",
        [round(100 - pct, 1), round(pct / 2, 1), total],
        unit="%",
    )


def _jb08_exp(rng: random.Random):
    return mb(
        "探究种子萌发的外界条件：取相同绿豆种子 30 粒，平均放入甲、乙、丙 3 个培养皿。甲：适量水，25℃；乙：适量水，4℃；丙：干燥，25℃。",
        [
            sq("若甲组 10 粒种子有 8 粒萌发，则本次实验发芽率是多少（%）？", "80", 3, "number"),
            sq("甲与乙对照，实验变量是____", "温度", 2, "text"),
            sq("甲与丙对照，探究的是种子萌发需要一定的____", "水分", 2, "text"),
        ],
        "发芽率=8/10=80%；甲、乙唯一不同是温度；甲、丙唯一不同是水分。",
        tags=["科学探究"],
    )


# ---------------- JB-09 细胞分裂、分化与结构层次 ----------------
def _jb09_m(rng: random.Random):
    n = rng.choice([12, 24, 32])
    return mk(
        f"某生物体细胞的染色体数目为 ${2 * n}$ 条。在细胞有丝分裂后期，染色体的着丝点分裂，细胞内染色体数目是多少条？",
        n * 4,
        f"体细胞 $2n={2 * n}$ 条，有丝分裂后期染色体数目暂时加倍为 ${4 * n}$ 条。",
        [n * 2, n, n * 6],
        unit="条",
    )


def _jb09_h(rng: random.Random):
    return mk(
        "细胞分裂产生的新细胞通过细胞分化形成不同的____（填“组织”或“系统”）。",
        "组织",
        "细胞分化的结果是形成不同的组织；组织进一步构成器官。",
        ["系统"],
        answer_kind="text",
    )


# ---------------- JB-10 植物类群与种子结构 ----------------
def _jb10_m(rng: random.Random):
    return mk(
        "苔藓植物没有真正的根，只有起固着作用的____，茎叶内没有输导组织。",
        "假根",
        "苔藓植物有茎、叶分化，但没有真正的根，只有假根。",
        ["须根", "根毛"],
        answer_kind="text",
    )


def _jb10_h(rng: random.Random):
    return mk(
        "菜豆属于双子叶植物，其种子中子叶的数目是____片。",
        "2|两",
        "双子叶植物种子有两片子叶，储存营养；单子叶植物只有一片子叶。",
        ["1|一", "3|三"],
        answer_kind="text",
    )


# ---------------- JB-11 花的结构、传粉与果实形成 ----------------
def _jb11_m(rng: random.Random):
    return mk(
        "一朵花完成传粉和受精后，子房发育成果实，子房中的胚珠发育成____。",
        "种子",
        "子房发育成果实，胚珠发育成种子，受精卵发育成胚。",
        ["胚", "果实"],
        answer_kind="text",
    )


def _jb11_h(rng: random.Random):
    return mk(
        "被子植物双受精过程中，一个精子与卵细胞结合形成受精卵，另一个精子与中央细胞（极核）结合，将来发育成____。",
        "胚乳",
        "双受精是被子植物特有的现象，受精极核发育成胚乳，受精卵发育成胚。",
        ["种皮", "胚"],
        answer_kind="text",
    )


# ---------------- JB-12 糖脂蛋白消化、维生素无机盐与膳食 ----------------
def _jb12_m(rng: random.Random):
    return mk(
        "蛋白质在消化道中开始被消化的部位是____（填“胃”或“小肠”）。",
        "胃",
        "蛋白质在胃内被胃蛋白酶初步消化，最终在小肠内分解为氨基酸。",
        ["小肠"],
        answer_kind="text",
    )


def _jb12_h(rng: random.Random):
    return mk(
        "人体缺乏维生素 C 时，毛细血管脆性增加，易患____病。",
        "坏血",
        "缺维生素C易患坏血病；缺维生素A易患夜盲症；缺钙易患佝偻病或骨质疏松。",
        ["夜盲", "脚气"],
        answer_kind="text",
    )


# ---------------- JB-13 膈肌运动与肺内气压曲线 ----------------
def _jb13_m(rng: random.Random):
    return mk(
        "吸气时，肋间肌和膈肌收缩，膈顶部下降，胸廓容积扩大，肺内气压降低，外界气体进入肺。此时膈肌处于____状态。",
        "收缩",
        "吸气时膈肌收缩、膈顶下降，胸廓扩大；呼气时膈肌舒张。",
        ["舒张"],
        answer_kind="text",
    )


def _jb13_h(rng: random.Random):
    return mk(
        "吸气过程中，气体能由外界进入肺，是因为肺内气压____（填“低于”或“高于”）外界大气压。",
        "低于|小于",
        "吸气时胸廓扩大，肺随之扩张，肺内气压低于外界大气压，气体被吸入。",
        ["高于|大于"],
        answer_kind="text",
    )


# ---------------- JB-14 血管、血液循环与安全输血 ----------------
def _jb14_m(rng: random.Random):
    return mk(
        "人体三种血管中，管壁最薄、只允许红细胞单行通过的是____血管。",
        "毛细",
        "毛细血管管壁极薄、管腔小，红细胞单行通过，便于物质交换。",
        ["动脉", "静脉"],
        answer_kind="text",
    )


def _jb14_h(rng: random.Random):
    return mk(
        "输血时应以输同型血为原则。A 型血患者急需输血但暂时没有 A 型血时，可少量缓慢输入____型血。",
        "O",
        "O 型血红细胞不含 A、B 凝集原，紧急情况下可少量缓慢输给其他血型患者。",
        ["B", "AB"],
        answer_kind="text",
    )


# ---------------- JB-15 尿液形成与血浆/原尿/尿液对比 ----------------
def _jb15_m(rng: random.Random):
    return mk(
        "原尿与血浆相比，原尿中不含有血细胞和大分子____，这是肾小球滤过作用的结果。",
        "蛋白质",
        "肾小球和肾小囊内壁滤过时，血细胞和大分子蛋白质不能滤过，故原尿中无二者。",
        ["葡萄糖", "尿素"],
        answer_kind="text",
    )


def _jb15_h(rng: random.Random):
    return mk(
        "正常人的尿液中一般不含葡萄糖，原因是原尿流经肾小管时，葡萄糖被肾小管全部____。",
        "重吸收",
        "肾小管重吸收全部葡萄糖、大部分水和部分无机盐。",
        ["滤过", "排泌"],
        answer_kind="text",
    )


# ---------------- JB-16 眼球与耳的结构、近视矫正 ----------------
def _jb16_m(rng: random.Random):
    return mk(
        "人体听觉感受器位于内耳的____（填“耳蜗”或“鼓膜”），其内的听觉感受细胞能把声波刺激转化为神经冲动。",
        "耳蜗",
        "耳蜗内有听觉感受器；鼓膜和听小骨负责传导和放大声波振动。",
        ["鼓膜"],
        answer_kind="text",
    )


def _jb16_h(rng: random.Random):
    return mk(
        "近视眼患者晶状体曲度过大或眼球前后径过长，物像落在视网膜前方，应配戴____透镜矫正。",
        "凹",
        "凹透镜有发散光线的作用，可使物像后移到视网膜上；远视眼配凸透镜。",
        ["凸"],
        answer_kind="text",
    )


# ---------------- JB-17 运动系统与动物行为 ----------------
def _jb17_m(rng: random.Random):
    return mk(
        "屈肘时，肱二头肌处于____状态，肱三头肌舒张。",
        "收缩",
        "屈肘时肱二头肌收缩、肱三头肌舒张；伸肘时相反。",
        ["舒张"],
        answer_kind="text",
    )


def _jb17_h(rng: random.Random):
    return mk(
        "蜘蛛结网、蜜蜂采蜜等行为是动物生来就有的，由体内遗传物质决定，属于____行为。",
        "先天性",
        "生来就有、由遗传物质决定的行为是先天性行为；后天学习获得的是学习行为。",
        ["学习", "社会"],
        answer_kind="text",
    )


# ---------------- JB-18 细菌、真菌与病毒 ----------------
def _jb18_m(rng: random.Random):
    return mk(
        "细菌有细胞壁、细胞膜、细胞质和 DNA 集中区，但没有成形的细胞核，属于____生物。",
        "原核",
        "无成形细胞核的生物是原核生物，细菌属于原核生物；真菌属于真核生物。",
        ["真核", "多细胞"],
        answer_kind="text",
    )


def _jb18_h(rng: random.Random):
    return mk(
        "病毒没有细胞结构，主要由蛋白质外壳和内部的____组成，必须寄生在活细胞内才能繁殖。",
        "遗传物质",
        "病毒由蛋白质外壳和内部遗传物质构成，专性寄生。",
        ["细胞膜", "细胞核"],
        answer_kind="text",
    )


# ---------------- JB-19 生物分类与生物多样性 ----------------
def _jb19_m(rng: random.Random):
    return mk(
        "生物分类等级由大到小依次是界、门、纲、目、科、属、种，其中最基本的分类单位是____。",
        "种",
        "“种”是最基本的分类单位，同种生物的共同特征最多、亲缘关系最近。",
        ["界", "属"],
        answer_kind="text",
    )


def _jb19_h(rng: random.Random):
    return mk(
        "保护生物多样性最为有效的措施是建立____，进行就地保护。",
        "自然保护区",
        "建立自然保护区是就地保护的主要形式，是保护生物多样性最有效的措施。",
        ["动物园", "植物园"],
        answer_kind="text",
    )


# ---------------- JB-20 无性生殖、变态发育与鸟卵结构 ----------------
def _jb20_m(rng: random.Random):
    return mk(
        "嫁接成功的关键是使接穗和砧木的____紧密结合，以确保水分和养分的运输。",
        "形成层",
        "形成层细胞能分裂产生新细胞，接穗与砧木形成层紧密结合才能愈合。",
        ["木质部", "树皮"],
        answer_kind="text",
    )


def _jb20_h(rng: random.Random):
    return mk(
        "家蚕的发育过程要经过受精卵、幼虫、蛹、成虫四个时期，这种发育方式属于____变态发育。",
        "完全",
        "完全变态发育经历卵、幼虫、蛹、成虫四期；蝗虫等为不完全变态。",
        ["不完全"],
        answer_kind="text",
    )


# ---------------- JB-21 染色体、DNA、基因层级与生殖细胞 ----------------
def _jb21_m(rng: random.Random):
    return mk(
        "基因是有遗传效应的____片段，主要存在于细胞核内的染色体上。",
        "DNA",
        "基因是有遗传效应的 DNA 片段；染色体主要由 DNA 和蛋白质组成。",
        ["蛋白质", "RNA"],
        answer_kind="text",
    )


def _jb21_h(rng: random.Random):
    return mk(
        "人的体细胞中含有 46 条染色体，在形成生殖细胞时染色体数目减半，人的精子中含有多少条染色体？",
        23,
        "生殖细胞中染色体数目是体细胞的一半：46÷2=23 条。",
        [46, 92, 12],
        unit="条",
    )


# ---------------- JB-22 性别决定与可遗传变异 ----------------
def _jb22_m(rng: random.Random):
    return mk(
        "人的体细胞中有 23 对染色体，其中第 23 对是性染色体。一对夫妇第二胎生男孩的概率是多少（%）？",
        50,
        "每次生育生男生女概率均为 1/2，与第一胎性别无关，故为 50%。",
        [25, 75, 100],
        unit="%",
    )


def _jb22_h(rng: random.Random):
    return mk(
        "由遗传物质改变引起的变异能够遗传给后代，称为____变异；仅由环境引起、遗传物质未改变的变异不能遗传。",
        "可遗传",
        "可遗传变异由遗传物质改变引起；不可遗传变异只由环境因素引起。",
        ["不可遗传", "环境"],
        answer_kind="text",
    )


# ---------------- JB-23 生物进化与自然选择 ----------------
def _jb23_m(rng: random.Random):
    return mk(
        "研究生物进化最直接、最重要的证据是____，它保存在不同年代的地层中。",
        "化石",
        "化石是保存在地层中的古生物遗体、遗物或生活痕迹，是研究进化最直接的证据。",
        ["基因", "胚胎"],
        answer_kind="text",
    )


def _jb23_h(rng: random.Random):
    return mk(
        "长期使用某种农药后，害虫的抗药性逐渐增强。这是因为害虫群体中原来就存在抗药性变异，农药对害虫的抗药性变异进行了____。",
        "选择|自然选择",
        "变异是不定向的，农药起了定向选择作用，抗药性个体存活并繁殖，抗药性逐代积累。",
        ["诱导", "改造"],
        answer_kind="text",
    )


# ---------------- JB-24 传染病与免疫 ----------------
def _jb24_m(rng: random.Random):
    return mk(
        "传染病流行的三个基本环节是传染源、传播途径和____。",
        "易感人群",
        "传染病流行需同时具备传染源、传播途径、易感人群三个环节。",
        ["病原体", "免疫"],
        answer_kind="text",
    )


def _jb24_h(rng: random.Random):
    return mk(
        "接种疫苗后，人体会产生相应抗体，这种针对特定病原体起作用的免疫属于____免疫。",
        "特异性",
        "疫苗刺激机体产生特异性抗体，只针对特定病原体起作用，属于特异性免疫。",
        ["非特异性", "先天性"],
        answer_kind="text",
    )


# ---------------- JB-25 安全用药与急救 ----------------
def _jb25_m(rng: random.Random):
    return mk(
        "药品包装上标有“OTC”字样的是非处方药，无需医生处方即可购买；标有“Rx”字样的是____药。",
        "处方",
        "Rx 表示处方药，必须凭执业医师处方购买；OTC 为非处方药。",
        ["非处方"],
        answer_kind="text",
    )


def _jb25_h(rng: random.Random):
    return mk(
        "动脉出血时血色鲜红、呈喷射状，应在伤口的____（填“近心端”或“远心端”）压迫止血。",
        "近心端",
        "动脉血流从心脏向外周，近心端压迫可减少出血；静脉出血在远心端压迫。",
        ["远心端"],
        answer_kind="text",
    )


# ---------------- JB-26 生态瓶与农业大棚增产探究 ----------------
def _jb26_m(rng: random.Random):
    return mk(
        "在自制密闭生态瓶中，能为消费者提供氧气和有机物的是____（填生态成分）。",
        "生产者|绿色植物",
        "生产者通过光合作用固定太阳能、产生氧气和有机物，是生态系统的基石。",
        ["消费者", "分解者"],
        answer_kind="text",
    )


def _jb26_h(rng: random.Random):
    return mk(
        "大棚种植时适当增大昼夜温差有利于增产，原因是夜间温度降低减弱了植物的____作用，减少有机物消耗。",
        "呼吸",
        "夜间无光照只进行呼吸作用，适当降温可减弱呼吸作用，减少有机物消耗，从而提高净积累量。",
        ["光合", "蒸腾"],
        answer_kind="text",
    )


def _jb26_exp(rng: random.Random):
    return mb(
        "某小组设计密闭生态瓶：透明玻璃瓶中加入河水、河泥、金鱼藻、小鱼，密封后放在有光但避免阳光直射处观察。",
        [
            sq("生态瓶中河泥里主要含有的生态成分是____（填“分解者”或“生产者”）", "分解者", 2, "text"),
            sq("将生态瓶放在有光处，金鱼藻进行光合作用，为小鱼提供氧气；若把生态瓶放在黑暗处，瓶中____浓度会迅速下降", "氧气|O2", 2, "text"),
            sq("若小鱼数量过多，生态瓶很快变浑浊、小鱼死亡，说明生态系统的自我调节能力是____（有限/无限）的", "有限", 3, "text"),
        ],
        "河泥含分解者；黑暗中光合停止、呼吸耗氧使氧气下降；生态瓶营养结构简单，自我调节能力有限。",
        tags=["科学探究"],
    )


# ---------------- 注册表 ----------------
TEMPLATES = []
TEMPLATES += pair("JB-01", _jb01_m, _jb01_h, 1, m_unit="倍", h_style="text")
TEMPLATES += pair("JB-02", _jb02_m, _jb02_h, 1, h_unit="g")
TEMPLATES += pair("JB-03", _jb03_m, _jb03_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-04", _jb04_m, _jb04_h, 1, m_style="text", h_unit="%")
TEMPLATES += pair("JB-05", _jb05_m, _jb05_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-06", _jb06_m, _jb06_h, 4, m_unit="%", h_unit="%")
TEMPLATES += pair("JB-07", _jb07_m, _jb07_h, 4, m_style="text", h_unit="kJ")
TEMPLATES += pair("JB-08", _jb08_m, _jb08_h, 1, m_style="text", h_unit="%")
TEMPLATES += pair("JB-09", _jb09_m, _jb09_h, 1, m_unit="条", h_style="text")
TEMPLATES += pair("JB-10", _jb10_m, _jb10_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-11", _jb11_m, _jb11_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-12", _jb12_m, _jb12_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-13", _jb13_m, _jb13_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-14", _jb14_m, _jb14_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-15", _jb15_m, _jb15_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-16", _jb16_m, _jb16_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-17", _jb17_m, _jb17_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-18", _jb18_m, _jb18_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-19", _jb19_m, _jb19_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-20", _jb20_m, _jb20_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-21", _jb21_m, _jb21_h, 1, m_style="text")
TEMPLATES += pair("JB-22", _jb22_m, _jb22_h, 1, m_unit="%", h_style="text")
TEMPLATES += pair("JB-23", _jb23_m, _jb23_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-24", _jb24_m, _jb24_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-25", _jb25_m, _jb25_h, 1, m_style="text", h_style="text")
TEMPLATES += pair("JB-26", _jb26_m, _jb26_h, 1, m_style="text", h_style="text")

_EXP = [("JB-01", _jb01_exp), ("JB-02", _jb02_exp), ("JB-08", _jb08_exp), ("JB-26", _jb26_exp)]
for _code, _fn in _EXP:
    TEMPLATES.append((_code, "medium", 1, 58, "experiment", "", _fn))