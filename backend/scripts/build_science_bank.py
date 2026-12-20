"""Build six independent local question packs from a pinned K12 parquet (requires pyarrow)."""

import gzip
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from fractions import Fraction
from html import unescape
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / "app/seeds/open_bank"
REV = "c99985f5280a411f3a89441ab9186c605d1fb39f"
URL = f"https://huggingface.co/datasets/zhenliuu/k12-multidisciplinary/resolve/{REV}/data/raw-00000-of-00001.parquet"
DIGEST = "10439d36085ba197bf1ae67350046e22be18e478c36145b39c0fefc2fee7ea7a"

# High school signals take precedence over general concepts shared with junior courses.
TOPICS = {
    "SP": {
        34: "能级|核衰变|核反应|原子核|氢原子|光子|光电效应|核力|半衰期|核聚变|核裂变|德布罗意|放射性|光电子|光电管|比结合能|玻尔",
        21: "双星|开普勒",
        6: "万有引力|卫星|行星|宇宙速度|天体|引力常量|同步轨道|星球|月球|空间站|飞船",
        24: "单摆|简谐|振子|受迫振动|共振|回复力",
        25: "机械波|横波|波长|衍射|多普勒|波速|波源|纵波",
        26: "折射率|全反射|偏振|干涉|临界角|薄膜干涉",
        31: "变压器|远距离输电",
        14: "交流电|交变电流|有效值|正弦式|交变电压",
        27: "电容|等势|电势",
        9: "点电荷|场强|电场|库仑|静电力|电通量",
        29: "安培力|霍尔效应",
        13: "楞次|磁通|自感|法拉第|涡流|感应电动势",
        11: "磁感应强度|洛伦兹|带电粒子|匀强磁场|带电小球|通电导线",
        10: "电动势|内阻|路端电压|闭合电路|短路电流|电阻率",
        28: "多用电表|欧姆表|表头|滑线变阻器",
        32: "热力学|分子势能|阿伏加德罗|布朗运动|分子平均动能|绝热|分子力|分子速率|气体分子|液晶|晶体与非晶体|表面张力",
        33: "理想气体|等压|等温|等容|封闭气体|气缸|气体状态|压缩.*气体",
        19: "渡河|小船|船头",
        20: "转弯|转盘",
        5: "圆周|向心|角速度|线速度|转速|离心运动",
        23: "反冲|碰撞|弹性碰撞|人船",
        8: "动量|冲量|碰后",
        16: "自由落体|竖直上抛|竖直下抛",
        4: "平抛|斜抛|抛体|曲线运动|合运动|分运动|水平抛出",
        22: "牵引力.*功率|恒定功率|机车",
        7: "动能定理|机械能守恒|负功|正功|保守力|重力做功|克服.*做功|零势能",
        18: "超重|失重|电梯",
        17: "劲度系数|胡克定律|静摩擦|弹簧振|弹簧.*压缩",
        2: "合力|分力|力的合成|矢量|正交分解|共点力|平行四边形定则|夹角",
        3: "传送带|牛顿第[二三23]|动摩擦因数|光滑斜面|光滑水平|加速度.*力|物块|轻绳|斜面体|牛顿运动定律",
        1: "加速度|位移|质点|匀加速|匀减速|匀变速|打点计时器|初速度|瞬时速度|末速度|速度变化量|速度的变化|参考系|打点纸带|v₀",
    },
    "JP": {
        16: "平面镜|镜面反射",
        17: "透镜|照相机|放大镜|近视|远视|投影仪",
        1: "光的|反射|折射|光线|影子|成像|光学|色散",
        14: "声音|声速|超声|音调|响度|音色|噪声|声波|声现象|声源|振动|回声|发声",
        15: "凝华|升华|汽化|液化|熔化|凝固|物态|沸腾|蒸发|熔点|沸点",
        26: "热机|汽油机|柴油机|冲程",
        2: "比热|热值|热量|温度计|吸热|放热",
        25: "内能|分子|扩散|热传递|热运动|温度",
        22: "漂浮|悬浮|浮沉",
        6: "浮力|浸入|排开|阿基米德|浸没|潜水艇",
        21: "大气压|气压|流速",
        20: "液体压强|连通器",
        5: "压强|压力|受力面积",
        4: "密度|天平|体积|量筒|空心",
        24: "滑轮|机械效率|斜面",
        7: "杠杆|力臂|支点|动滑轮|简单机械",
        23: "动能|势能|机械能",
        8: "功率|做功|省功",
        19: "惯性|牛顿第一",
        13: "参照物|路程|速度|刻度尺|运动状态|测量|运动.*静止|运动的快慢",
        18: "重力|弹力|测力计|力的作用|弹簧|形变",
        3: "摩擦力|平衡力|二力平衡|物体|受力|平衡状态|相互作用力",
        30: "家庭电路|安全用电|能源|电磁波|信息传递|核能|再生能源|保险丝|电能表|用电器",
        12: "电磁|磁体|磁场|磁极|发电机|电动机|磁铁|磁感线",
        10: "滑动变阻器",
        11: "电功|电热|额定|灯泡|焦耳定律",
        9: "电路|欧姆定律|短路|串联|并联",
        28: "电阻|电压",
        27: "电流|电荷|导体|绝缘体|验电器|电能",
    },
    "SC": {
        27: "同分异构|同系物|一氯代|二氯代",
        25: "卤代|C2H4|C₂H₄|C2H2|C6H6|烷烃|烯烃|炔烃|乙烯|乙炔|苯环|加成反应|取代反应|碳碳|有机物|烃的",
        26: "酯化|醛|酚|羧|银镜|官能团|乙酸|水解反应|油脂|乙醇.*氧化",
        28: "高分子|缩聚|聚合反应|氨基酸|多糖|二糖",
        8: "电解池|原电池|电极|阴极|阳极|电解质|燃料电池",
        24: "吸氧腐蚀|电化学|析氢腐蚀",
        23: "溶度积|Ksp|沉淀溶解平衡",
        22: "滴定|指示剂.*突变",
        21: "水解|离子浓度|电荷守恒|物料守恒",
        20: "弱酸|弱碱|电离平衡|电离常数|电离度|水的电离",
        2: "离子反应|离子方程式|离子.*大量共存|大量共存.*离子",
        18: "反应热|焓|热化学|键能|燃烧热|盖斯|中和热",
        6: "化学平衡|反应速率|可逆反应|平衡常数|平衡移动|正反应|平衡状态|平衡转化|恒容|活化能|活化分子",
        3: "氧化还原|氧化剂|还原剂|转移电子|电子转移|氧化性|还原性|强氧化|氧化产物|还原产物|氧化反应.*还原",
        17: "配位|晶胞|晶体类型|离子晶体|分子晶体",
        16: "电负性|电离能|原子轨道|电子排布|杂化|能级|能层|价电子",
        5: "元素周期|元素.*周期|短周期|主族|共价|离子键|化学键|电子式|电子层|原子结构示意|氢键|分子间作用力|原子半径|非金属性|同位素|核素|同素异形|原子序数|极性分子",
        11: "胶体|丁达尔|分散系",
        12: "过氧化钠|钠与水|钠单质|金属钠",
        13: "氯气|氯水|次氯酸|卤素|氯单质|氯元素",
        14: "偏铝酸|铝热|亚铁离子|铁离子|Fe³|Fe3\\+|Al3\\+|铝离子|氢氧化铝",
        15: "硫酸工业|氨气|铵盐|浓硝酸|二氧化氮|氮的固定|合成氨|浓硫酸.*铜",
        1: "物质的量|阿伏|mol|摩尔|标准状况|容量瓶|气体摩尔体积|浓度相同.*溶液|同温同压",
        10: "萃取|分液|蒸馏烧瓶|灼烧|焰色|溴水|褪色|苯|分离提纯|化学用语.*表示",
    },
    "JC": {
        9: "物理变化|化学变化|化学性质|物理性质|实验操作|实验现象",
        10: "空气|空气污染",
        11: "催化剂|制取氧气",
        13: "水的净化|硬水|软水|净水|电解水",
        14: "相对分子质量|相对原子质量|元素的质量比|原子个数比",
        15: "发生反应.*质量|恰好完全|计算.*质量",
        16: "石墨|金刚石|一氧化碳",
        17: "燃烧|灭火|能源|燃料|温室|低碳|着火点",
        18: "铁锈|生锈|冶炼|合金|金属材料",
        19: "饱和|结晶",
        20: "量筒|配制",
        21: "pH|石蕊|酚酞|指示剂",
        22: "中和反应",
        23: "化肥|氮肥|纯碱|俗名|小苏打",
        24: "除杂|粗盐|杂质|过滤|提纯",
        25: "营养|维生素|材料|健康|合成纤维|塑料|食品|蛋白质|人体|环境保护",
        1: "原子|化合价|化学式|元素|化学符号|离子|电子|质子",
        2: "守恒|方程式|配平|基本反应|置换反应|分解反应|化合反应",
        3: "氧气|二氧化碳|碳|氧化物|氢气",
        4: "溶解度|溶质|质量分数|溶液|溶解|溶剂",
        5: "金属|活动性|铁|铜|铝|锌",
        6: "盐|酸|碱|沉淀|复分解",
        7: "鉴别|区分|推断",
        12: "分子|微粒|纯净物|混合物|单质|物质|化合物",
    },
    "SB": {
        22: "突触|动作电位|神经递质|神经纤维|静息电位|膜电位|兴奋传导",
        21: "内环境|组织液|稳态|渗透压|细胞外液",
        23: "下丘脑|反馈调节|促甲状腺|胰高血糖素|抗利尿|血糖平衡",
        24: "浆细胞|淋巴细胞|细胞免疫|体液免疫|记忆细胞|免疫调节|吞噬细胞",
        9: "体液调节|神经调节|免疫系统|激素调节",
        10: "生长素|向光性|顶端优势|极性运输",
        25: "植物激素|赤霉素|细胞分裂素|脱落酸|乙烯|光敏色素",
        26: "种群|标志重捕|标记重捕|样方法|环境容纳量",
        27: "群落|演替|生态位|种间关系",
        28: "营养级|能量流动|能量传递|碳循环|生态工程|同化量|信息传递|生态系统的稳定性",
        20: "基因频率|基因型频率|遗传平衡|单基因遗传病",
        17: "连锁|交叉互换|非同源染色体|同源染色体|染色体组",
        6: "色盲|血友病|X染色体|Y染色体|伴染色体|携带者|性状分离|伴性|伴X|伴Y|果蝇|性染色体.*遗传",
        16: "测交|自交|假说演绎|杂交实验",
        5: "孟德尔|基因型|表现型|性状分离|显性基因|隐性基因|独立遗传|等位基因|分离定律|自由组合|纯合|杂合|[Aa][Aa][Bb][Bb]",
        8: "基因突变|染色体变异|基因重组|多倍体|单倍体|进化的基本单位|物种形成|生殖隔离|进化理论|共同进化|遗传多样性",
        4: "减数|有丝|染色单体|四分体|联会|细胞周期|精原细胞",
        18: "碱基|半保留|双螺旋|DNA复制|脱氧核苷酸",
        19: "密码子|翻译|转录|基因表达",
        7: "RNA|核苷酸|核酸|遗传信息|DNA分子|DNA.*含量|分子水平|染色质|染色单体",
        15: "凋亡|分化的细胞|细胞衰老|全能性|细胞癌变",
        14: "跨膜|质壁分离|主动运输|自由扩散|协助扩散|胞吐|胞吞|半透膜|载体蛋白",
        13: "自由水|结合水|还原糖|脂质|单糖|多糖|无机盐.*作用|脂肪酸",
        2: "ATP|酶的|酶与|酶促|活化能|酶活性|催化作用",
        3: "光反应|暗反应|光合速率|呼吸速率|有氧呼吸|无氧呼吸|丙酮酸|类囊体|光合色素|光照强度|光合作用.*阶段|细胞呼吸|二氧化碳固定",
        1: "细胞器|线粒体|核糖体|内质网|细胞质基质|高尔基体|真核|原核|生物膜|肽键|氨基酸|多肽|蛋白质.*结构|细胞膜.*结构|脂双层|磷脂",
    },
    "JB": {
        1: "显微镜|细胞壁|液泡|细胞结构|细胞核|细胞质|细胞膜",
        9: "细胞分裂|细胞分化|结构层次|细胞",
        10: "种子|裸子|被子植物|蕨类|苔藓|藻类|胚乳",
        11: "传粉|果实|花粉|子房|胚珠|开花",
        12: "营养|维生素|膳食|食物中",
        13: "肺泡|肺部|呼吸道|呼气|吸气|气体交换",
        14: "血型|血管|心脏|动脉|静脉|红细胞|血小板|血液",
        15: "肾脏|肾单位|尿液|肾小|泌尿|原尿",
        16: "视觉|听觉|眼球|晶状体|近视|耳蜗",
        17: "关节|骨骼|动物的行为|学习行为|先天性|运动系统",
        19: "分类|生物多样性|脊椎|哺乳|动物|哺育|濒危",
        20: "嫁接|变态发育|生殖|无性|昆虫|繁殖|受精|胚胎|发育",
        22: "性别|性染色体",
        21: "染色体|DNA",
        23: "进化|化石|自然选择",
        2: "光合作用|呼吸作用|蒸腾|气孔|根毛|植物|叶绿体|叶片",
        3: "消化|吸收|呼吸|小肠|淀粉酶|胃|唾液|食物",
        4: "循环|排泄|血液",
        5: "反射|神经|激素|人体|大脑|脊髓|青春期",
        6: "遗传|变异|基因|性状|显性|隐性",
        7: "食物链|生态|生物圈|生产者|消费者|分解者|食物网|环境|生物",
        8: "探究|对照实验|实验变量",
    },
}
RULES = {
    p: [(f"{p}-{n:02}", re.compile(s)) for n, s in d.items()] for p, d in TOPICS.items()
}

BAD = re.compile(
    r"[⋯…☐■○●◆★△▽【】]|[=＝÷×]\s*[,，．。；;]|[×÷＝=，]\s*[=＝÷×]|[<>]=?\s*[，。]|[×÷=＝]\s*$|[图表]\s*\d|<br|\.gif|\.png|\.jpg|缺失|题中图|答题卡|在线课程|题意是|关键字|已知如|背景材料|据此完成|据此回答|下列图片|下列各图|【小题|试题答案|选项是|图[甲乙丙丁①②1-9]|如图|见图|图中|下图|图示|所示|图所|图像|图象|上图|右图|左图|下列图|表中|下表|如表|表格|以下图|图形中|位置关系如下|上述材料|完成下列|回答下列|回答.*小题|下列各图|上题|小题\d|如下图|题干|题文|答案|解析|故选|应选[ABCD]|以下各题|填空|图片|选项[ABCD]|www\.|https?:|\.com|学科网|[�¿#$\\{}^_@]|\.{4}|[?？]{2}|</?[a-zA-Z][^<>]*>|[|]{2}|[.。]\s*选|略$|缺图|题号|</|<img|_{2}|□|[①②③④⑤⑥]{5,}|∶∶|[A-D][.．]\s*[A-D][.．]|[\x00-\x08]"
)
EXCLUDE = re.compile(
    r"转染|外源|载体构建|诱变|大肠杆|酿酒|发酵|培养液|培养皿|菌落|菌株|培养基|基因操作|基因转移|制备疫苗|筛选标记|基因扩增|酶切|菌种|细胞培养|细胞融合|组织培养|粗提取|基因制备|蛋白提取|同位素示踪培养|病[毒菌原]|细菌|真菌|酵母|霉菌|培养基|微生物|农杆菌|转基因|基因工程|质粒|抗生素|接种|抗药性|抗性基因|毒素|孢子|发酵|噬菌体|逆转录|工程菌|基因编辑|克隆|重组DNA|限制酶|PCR|转化实验|无菌|消毒|灭菌|染疫|流感|传染病|新冠|药物|致病|致死|肿瘤|疫苗|SARS|HIV|野生型菌|爆炸|炸弹|火药|炸药|手榴弹|雷管|剧毒|毒气|氰化|硝化甘油|加热.*密闭|危险品|急救|触电|治疗|服用|处方|农药|杀虫剂|农田施药|抗生素",
    re.IGNORECASE,
)
OFF = {
    "physics": re.compile(
        "阿伏|氧化|质子数|电子排布|离子反应|溶液|电解质|化合价|摩尔质量|原子序数|有机物|分子式|化学|mol/L|同位素.*中子数|方程式|NaCl|反应速率|物质的量|强酸|烷烃|氯化|氢氧化|硫酸|标准状况|电离能|质量分数|食物链|细胞"
    ),
    "chemistry": re.compile(
        "牛顿定律|质点|加速度|变阻器|杠杆|万有引力|有丝分裂|染色体|基因型|细胞器|速度大小"
    ),
    "biology": re.compile(
        "阿伏加德罗|化学方程式|电解池|电子排布|氧化还原|惯性|变阻器|万有引力|自由落体|质点|化合价|火山地震"
    ),
}
SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
SUP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


# Reject collapsed powers rather than guessing whether 103 means 103 or 10 cubed.
AMBIGUOUS = re.compile(
    r"(?:SO|CO|PO|NO|ClO|MnO|CrO|SiO)[0-9₀-₉]{2}[−﹣-]|(?:NH|H₃O)[0-9₀-₉]{2}\+|[×xX＊*]\s*10[1-9]|[×xX]\s*10\s*[-−]\s*\d|[O₄₃]([234][234])[-−+]|[0-9]+[.][0-9]+[×x]1[0O][a-zA-Z]|[=＝]\s*[.．。，,)]"
)
FORMULA = re.compile(
    r"Cl|Br|Na|Ca|Mg|Al|Fe|Si|Ba|Zn|Cu|Mn|Ag|Cr|Pb|Li|Sr|Ni|Au|Hg|Co|Pt|Sn|Be|He|Ne|Ar|Xe|Ti|As|Se|Cd|[HCONPFISKBVW]"
)
COMMON = re.compile(
    r"(?<![A-Za-z])(?:H2O2?|CO2|O2|N2|H2|NH3|SO2|NO2|C6H12O6|Na2CO3|CaCO3|CH4|KClO3)(?![a-zA-Z0-9])"
)


def chemistry_text(s):
    # Common monatomic ions have a superscript charge. Never treat it as stoichiometry.
    s = re.sub(
        r"(?<![A-Za-z])((?:Mg|Al|Fe|Ca|Ba|Zn|Cu|Mn|Cr|Pb|Ni|Co|Sn|Cd))([23])([+＋])(?!\d)",
        lambda m: m[1] + m[2].translate(SUP) + "⁺",
        s,
    )
    s = re.sub(
        r"(?<![A-Za-z])(?:H|C|O|N|P|Cl|Br|F|S|Na|K|Ca|Mg|Al|Fe|Si|Ba|Zn|Cu|Mn|Ag|Cr|Pb|Li|Sr|Ni|Hg|B|Co)[a-zA-Z0-9()]*",
        format_compound,
        s,
    )
    return s


def format_compound(m):
    t = m[0]
    if len(FORMULA.findall(t)) < 2 or re.search(r"[A-Za-z]", FORMULA.sub("", t)):
        return t
    return re.sub(r"(?<=[a-zA-Z)])\d+(?![0-9])", lambda v: v[0].translate(SUB), t)


def clean(s):
    s = re.sub(r"\s+", " ", unescape(s)).strip().replace("﹣", "−")
    s = re.sub(
        r"(?<=\d)[×x]10[-−](\d{1,2})(?!\d)", lambda m: "×10⁻" + m[1].translate(SUP), s
    )
    s = re.sub(r"(?<=\w)_([0-9]+)", lambda m: m[1].translate(SUB), s)
    s = re.sub(r"\^([+-]?\d+)", lambda m: m[1].translate(SUP), s)
    s = re.sub(r"(?<![a-zA-Z])((?:[kcdm]?m|s))[/／]s2(?!\d)", r"\1/s²", s)
    s = re.sub(
        r"(?<=\d)(\s*(?:cm|mm|dm|km|m))([23])(?![\da-zA-Z])",
        lambda m: m[1] + m[2].translate(SUP),
        s,
    )
    s = re.sub(
        r"(?<=\d)(\s*(?:mol|L|kg|m|s|K|cm))[-−]([123])(?!\d)",
        lambda m: m[1] + "⁻" + m[2].translate(SUP),
        s,
    )
    s = COMMON.sub(lambda m: m[0].translate(SUB), s)
    return s.strip()


def norm(s):
    t = (
        unicodedata.normalize("NFC", s)
        .replace("−", "-")
        .replace("．", ".")
        .replace("，", ",")
    )
    t = re.sub(r"[\s$。()（）？?！!、]", "", t)
    return t


def identity(s):
    try:
        return str(Fraction(s.strip("$ ").replace("−", "-")))
    except (ValueError, ZeroDivisionError):
        return norm(s)


# Extend senior signals for questions whose vocabulary overlaps junior courses.
EXTRA_SENIOR = {
    "B": [
        (
            "SB-04",
            re.compile(
                "精母细胞|卵母细胞|极体|着丝|纺锤体|四分体|染色单体|细胞周期|分裂间期|联会"
            ),
        ),
        (
            "SB-06",
            re.compile(
                "性别决定方式|ZW型|色盲|致病基因|常染色体|X染色体|Y染色体|伴性|X[bBhH]|遗传系谱|携带者"
            ),
        ),
        (
            "SB-05",
            re.compile(
                "性状分离|遗传因子|稳定遗传|表现型|表型|致死基因|两对基因|独立分配|纯种|豌豆|遗传概率|显隐性关系|遗传方式|杂交|[AaBbCcDdRrYyTtHh]{2,}×[AaBbCcDdRrYyTtHh]{2,}"
            ),
        ),
        (
            "SB-03",
            re.compile(
                "叶肉细胞|三碳|五碳|C3植物|C4植物|二氧化碳浓度|呼吸强度|呼吸商|CO2浓度|还原氢|气孔导度|光能转化|叶绿体基质|同位素标记|色素的提取"
            ),
        ),
        (
            "SB-14",
            re.compile(
                "通道蛋白|水通道|细胞液浓度|载体蛋白|物质运输|跨膜|通透性|选择透过|选择性吸收|选择性.*物质"
            ),
        ),
        (
            "SB-13",
            re.compile(
                "组成细胞|组成生物|大量元素|有机物含量|干重|鲜重|元素含量|化学元素|基本单位|蔗糖.*葡萄糖|生物大分子|还原性糖|化合物|二糖|脂肪酸|多糖|糖原|检测生物组织"
            ),
        ),
        (
            "SB-01",
            re.compile(
                "多细胞生物|细胞学说|细胞的统一性|细胞器|中心体|内质网|高尔基|核膜|核孔|溶酶体|磷脂|细胞质基质|亚显微|结构模型|蛋白质合成"
            ),
        ),
        (
            "SB-07",
            re.compile(
                "DNA的|DNA.*遗传物质|脱氧核糖|遗传物质的|中心法则|遗传信息|碱基"
            ),
        ),
        (
            "SB-09",
            re.compile(
                "神经元|兴奋|反馈|体液|调节机制|抑制性|抗原呈递|免疫功能|免疫细胞|渗透压|激素分泌|激素水平|血糖浓度|水平衡|抗体.*抗原"
            ),
        ),
        (
            "SB-11",
            re.compile(
                "生物量|能量金字塔|能量传递效率|生态系统的功能|种内|种间|互利共生|能量流动|生态系统的抵抗力|生产量|样方|物种丰富度|生态位"
            ),
        ),
        ("SB-15", re.compile("胚胎发育|干细胞|凋亡|细胞衰老|细胞分化的实质|全能性")),
    ],
    "C": [
        (
            "SC-05",
            re.compile(
                "电子层|成键|最外层|[ⅠⅡⅢⅣⅤⅥⅦ]A|第.周期|同一周期|核外电子|质量数|晶体结构|共用电子对|微粒半径|分子构型|氢化物|离子半径|键角|价层电子"
            ),
        ),
        (
            "SC-15",
            re.compile(
                "NO2|硝酸|亚硫|浓硫酸|SO2|硫化氢|氮气.*反应|氮氧化物|氨水|NH3|NH4|铵根|工业制|硅酸盐工业|氮氧|氮元素|浓盐酸.*气体"
            ),
        ),
        (
            "SC-14",
            re.compile(
                "铝粉|铝箔|铁离子|亚铁|Fe[(]OH[)]|Al[(]OH[)]|铝.*NaOH|铝.*氢氧化钠|氯化铝|氯化铁|偏铝酸|Al3|Fe3|Fe2[+＋]"
            ),
        ),
        (
            "SC-18",
            re.compile(
                "吸热反应|放热反应|反应焓|能量变化|热化学方程式|反应的热量|热效应|反应的能量"
            ),
        ),
        (
            "SC-07",
            re.compile(
                "电离|溶液的pH值|等浓度|浓度相同|浓度均为|弱酸|酸碱性强弱|强碱|强酸|过量.*离子|物料守恒"
            ),
        ),
        (
            "SC-01",
            re.compile(
                "阿佛|阿伏|标况|同温同压|摩尔|[0-9]mol|物质的量|气体的体积比|平均相对分子质量|个电子|个原子|结晶水含量|气体密度.*氢气|物质浓度|量浓度"
            ),
        ),
        (
            "SC-09",
            re.compile(
                "碳原子|苯|碳链|有机化合物|同系物|二甲|烷|乙烯|丙烯|醛|酯|羟基|烃|酚|饱和碳|链状|高分子|甲酸|乙酸"
            ),
        ),
        (
            "SC-03",
            re.compile(
                "电子转移|氧化数|得失电子|氧化产物|还原产物|氧化剂|原电池|强氧化性|发生氧化|作还原|次氯酸"
            ),
        ),
    ],
    "P": [
        ("SP-16", re.compile("自由下落|自由落下|竖直上抛|竖直向上抛|从静止下落")),
        (
            "SP-02",
            re.compile(
                "反作用力|作用力与反作用|恒力|相互作用的一对力|拉力的方向|力的分解|正交分解|共点|合外力"
            ),
        ),
        (
            "SP-03",
            re.compile(
                "光滑.*斜面|光滑.*轨道|轻杆|水平恒力|撤去外力|最大静摩擦力|动力学|滑块|滑动摩擦因数|牛顿定律|动摩擦|平抛|从静止.*滑下"
            ),
        ),
        ("SP-24", re.compile("全振动|弹簧振|摆长|回复力|振幅.*周期|振动周期|固有频率")),
        (
            "SP-32",
            re.compile(
                "绝对零度|分子间.*能|温标|分子.*引力|气体.*体积|理想气体|气体对外|分子.*平均|气体.*做功|分子动理论"
            ),
        ),
        (
            "SP-09",
            re.compile("元电荷|起电.*电子|点电荷|电荷量.*倍|静电感应|静电平衡|电量子"),
        ),
        (
            "SP-01",
            re.compile(
                "匀速率|匀速.*追|第.秒末|初速|速度为零|位移|相同时刻|瞬时速率|伽利略|刹车后|匀变速"
            ),
        ),
    ],
}

JUNIOR_SIGNAL = re.compile(
    "初中|初二|初三|中考|同学|小明|小华|测力计|刻度尺|滑轮|天平|杠杆|光的反射|物态变化|温度计|运动鞋|自行车|平面镜|摩擦起电|凸透镜|压强|家庭电路|参照物|生活中|日常生活|净水|硬水|纯净物|空气成分|金属活动性|物理变化|化学变化|相对原子质量|溶质质量分数|溶解度|化学式|中和反应|生锈|化肥|碳酸钙|胃|小肠|食物链|种子|生态系统的组成|血液循环|心脏|消化|根尖|花粉|被子植物|蒸腾作用|光合作用的原料|显微镜|动脉|耳蜗|近视|草履虫|洋葱|气孔|叶脉|反射弧|骨骼|关节|营养|淀粉酶|昆虫|遗传性状|维生素"
)


def classify(subject, stem, choices):
    prefix = subject[0].upper()
    stem = stem.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉⁺⁻", "0123456789+-"))
    full = " ".join([stem, *choices]).translate(
        str.maketrans("₀₁₂₃₄₅₆₇₈₉⁺⁻", "0123456789+-")
    )
    for stage in ("S", "J"):
        if stage == "J":
            for code, pattern in EXTRA_SENIOR[prefix]:
                if pattern.search(full):
                    return code
        for txt in (stem, full):
            for code, pattern in RULES[stage + prefix]:
                if pattern.search(txt):
                    return code
    return ""


def parse(x):
    s = x["subject"]
    if (
        s not in OFF
        or x["images"]
        or x["table"]
        or x["sub_questions"]
        or len(x["options"]) != 4
    ):
        return
    if [a["label"] for a in x["options"]] != list("ABCD"):
        return
    key = "".join(sorted("".join(x["answer"])))
    if not re.fullmatch("[ABCD]{1,3}", key) or len(set(key)) != len(key):
        return
    q = clean(x["question"])
    q = re.sub(r"^根据问题描述，回答下面的问题。 *", "", q)
    q = re.sub(
        r"^(?:\d{1,3}\s*【题文】[.．]?|\d{1,3}\s*[.．、](?!\d)|【题文】)\s*", "", q
    )
    q = re.sub(r"(?:选项是[:：]|选项[:：])$", "", q).strip().replace("[]", "")
    if ("多选" in q and len(key) == 1) or ("单选" in q and len(key) > 1):
        return
    opts = [clean(a["text"]) for a in x["options"]]
    if not 7 <= len(q) <= 480 or any(
        not c or len(c) > 185 or not re.search("[A-Za-z0-9一-龥①-⑨α-ωΩ]", c)
        for c in opts
    ):
        return
    full = " ".join([q, *opts])
    if re.search(
        r"(?i)(?:&\w+;|\s{1,3}\.\.\.|\[\s*\]|\bnull\b|https?|@|data:|[a-z]{12,}|[\u200b\ufeff])",
        full,
    ):
        return
    if (
        AMBIGUOUS.search(full)
        or BAD.search(full)
        or EXCLUDE.search(full)
        or OFF[s].search(full)
    ):
        return
    if re.search(
        r"[\[【(（]$|[=<>→×÷+]$|^([=×÷]|[.．、])(?!\d)|[A-D]选项|选[ABCD]项|选出.{0,4}项填入",
        q,
    ):
        return
    if any(
        c.endswith(("=", "，", "、", "÷", "×", "∶", "和", "与", "的", "→"))
        or c in list("ABCD甲乙丙丁")
        or re.fullmatch(r"[A-D][.、．]?", c)
        or c.count("(") + c.count("（") != c.count(")") + c.count("）")
        for c in opts
    ):
        return
    if q.count("(") + q.count("（") != q.count(")") + q.count("）"):
        return
    if s == "chemistry":
        q = chemistry_text(q)
        opts = [chemistry_text(c) for c in opts]
    ids = [identity(c) for c in opts]
    if len(set(ids)) != 4:
        return
    text = clean(x["explanation"])
    if EXCLUDE.search(text) or re.search("故选项?[A-D]、[A-D]", text) and len(key) == 1:
        return
    declared = re.search(
        r"(?:【答案】|在线课程|答案[:：])\s*([ABCD]{1,4})(?![A-Z])", text
    )
    if declared and "".join(sorted(declared[1])) != key:
        return
    sol = ""
    if "【解析】" in text:
        sol = text.split("【解析】", 1)[1].strip()
    elif x["source_file"] == "merge_multiple_choice":
        sol = text
    sol = re.sub(r"^(试题分析|试题解析|解答|解|分析|试题)[:：]?", "", sol)
    sol = re.split(
        r"【考点】|【点评】|【名师|【详解】|考点[:：]|点评[:：]|名师点睛|【题型】|【分析】|【知识点】",
        sol,
    )[0].strip()
    conclusions = re.findall(
        r"(?:故选|故答案为|应选|正确选项为|所以选|故本题选)[：:是 ]*([ABCD]{1,4})(?![A-Z])",
        sol,
    )
    if conclusions and "".join(sorted(conclusions[-1])) != key:
        return
    chk = re.sub("答案|故选|解析", "", sol)
    if (
        not 28 <= len(sol) <= 750
        or BAD.search(chk)
        or re.search(
            r"在线课程|练习册|本题选项|略。|\\.|\[.*?\]|侵权|公众号|版权|考查|【|</|……|故$|[，,=：:]$|本试题",
            sol,
        )
    ):
        sol = ""
    if AMBIGUOUS.search(sol):
        sol = ""
    if s == "chemistry" and sol:
        sol = chemistry_text(sol)
    code = classify(s, q, opts + [sol])
    if not code:
        return
    if code[0] == "J" and re.search(
        "减数|生物大分子|磷脂|稳态|染色体变异|三磷酸|内质网|细胞周期|着丝|肽链|胚胎干细胞|受体蛋白|细胞免疫|动物细胞工程|光合色素|单倍体|溶酶体|纺锤|亚显微|物质跨膜|植物激素|密码子|核糖|细胞呼吸|呼吸商|染色单体|互补配对|调节机制|细胞凋亡|一定条件下.*平衡|离子浓度|活性电极|同分异构|酸性高锰酸|硫代硫酸|亚硫酸|铵根离子|HNO3|双键|羧基|共价|酸碱滴定|卤素|键角|硝基|芳香族|烃|原电池|醛|乙烯|氢键|合成氨|核素|配位|π键|中心原子|向心|速度变化率|相对论|简谐|加速度|分子势能|弹性碰撞|热力学|动量|磁通量|电容器",
        full + sol,
    ):
        return
    stage = "senior" if code[0] == "S" else "junior"
    fingerprint = norm(q), tuple(sorted(ids))
    correct = tuple(sorted(ids["ABCD".index(a)] for a in key))
    row = {
        "id": f"K12:{code[:2]}-{x['id'][4:20]}",
        "source": "K12",
        "stage": stage,
        "subject": s,
        "code": code,
        "stem": q,
        "choices": opts,
        "key": key,
        "question_kind": "multi_choice" if len(key) > 1 else "single_choice",
    }
    if sol:
        row["solution"] = sol
    return fingerprint, correct, row


def stream(path):
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    if not path.exists():
        with urlopen(URL, timeout=120) as resp, path.open("xb") as f:
            while chunk := resp.read(1024 * 1024):
                f.write(chunk)
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("快照校验失败")
    cols = [
        "id",
        "subject",
        "question",
        "options",
        "answer",
        "explanation",
        "images",
        "table",
        "sub_questions",
        "source_file",
    ]
    for batch in pq.ParquetFile(path).iter_batches(batch_size=8192, columns=cols):
        ok = pc.and_(
            pc.equal(pc.list_value_length(batch["images"]), 0),
            pc.equal(pc.list_value_length(batch["table"]), 0),
        )
        yield from batch.filter(ok).to_pylist()


def build(path):
    seen, conflicts = {}, set()
    prior = set()
    for f in ROOT.glob("*.jsonl.gz"):
        if f.name.startswith("K12-"):
            continue
        with gzip.open(f) as stream_in:
            for r in map(json.loads, stream_in):
                if r["subject"] != "math":
                    prior.add(
                        (norm(r["stem"]), tuple(sorted(map(identity, r["choices"]))))
                    )
    for raw in stream(path):
        result = parse(raw)
        if not result:
            continue
        fp, key, r = result
        if fp in prior:
            continue
        if fp in seen:
            previous, old = seen[fp]
            if key != previous:
                conflicts.add(fp)
            if old.get("solution") or not r.get("solution"):
                continue
        seen[fp] = key, r
    packs = defaultdict(list)
    for fp, (_, r) in seen.items():
        if fp not in conflicts:
            packs[r["code"][:2]].append(r)
    print("conflicts", len(conflicts))
    save_packs(packs)


# OCR can lose entire fractions while leaving punctuation or an equals sign behind.
GAP = re.compile(
    r"[，,：:；;。]\s*[，,。．；;]|[，,：:；;。]\s*[=＝÷×]|[=＝]\s*[=＝。，,、；;．]"
    r"|[一-龥]\s+[=＝]\s*[A-Za-z]|(?:定律|定理|公式|可得|可知|得出|得|根据|则|有|解得|式子)\s*[=＝]"
    r"|[=＝÷×]\s*(?:故|则|所以|因此|即|代入|可知|解得)|(?:根据|代入|由|因为|利用)\s*[，,。]"
    r"|[=＝]\s*(?:kg|cm|m/s|N|J|W|V|mL|mol|km|Ω)(?![a-zA-Z])|(?:[a-zA-Z]\s*)?[×÷]\s*$"
)


def save_packs(packs):
    assert set(packs) == set(TOPICS)
    manifest = {}
    for prefix, candidates in sorted(packs.items()):
        rows = []
        for item in candidates:
            if any(GAP.search(t) for t in (item["stem"], *item["choices"])):
                continue
            if GAP.search(item.get("solution", "")):
                item.pop("solution", None)
            rows.append(item)
        rows.sort(
            key=lambda x: (
                not x.get("solution"),
                prefix[0] == "J" and not JUNIOR_SIGNAL.search(x["stem"]),
                x["id"],
            )
        )
        assert len({x["id"] for x in rows}) == len(rows)
        data = "\n".join(
            json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in rows
        ).encode()
        (ROOT / f"K12-{prefix}.jsonl.gz").write_bytes(
            gzip.compress(data, compresslevel=5, mtime=0)
        )
        manifest[prefix] = {
            "count": len(rows),
            "solutions": sum("solution" in r for r in rows),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        print(
            prefix,
            len(rows),
            sum("solution" in r for r in rows),
            Counter(x["question_kind"] for x in rows),
        )
    (ROOT / "K12.json").write_text(
        json.dumps({"url": URL, "sha256": DIGEST, "packs": manifest}, indent=2) + "\n",
        encoding="utf8",
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
