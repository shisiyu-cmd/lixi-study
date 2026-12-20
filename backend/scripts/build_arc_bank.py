"""Rebuild the optional translated ARC-Easy junior science pack (CC BY-SA 4.0)."""

import gzip
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

from build_science_bank import BAD, EXCLUDE, GAP, ROOT, clean, identity

BASE = "https://huggingface.co/datasets/chris0809/arc-easy-zh/resolve/4175fc6a7c1706ce4f4d8e1ffeb5415a4c460dfa/"
HASHES = {
    "train": "bf0e859627339793b67d42dc9b959a989a4bcc11da84acdfd919a6b614de3d0e",
    "validation": "1858504e46dd1f487aa12e15fde5885bc4f3fd3fb6fae82771d3f9f0553463ed",
    "test": "eb7a88f14b4eb842d78ac295ff6194d0b45b36eb6530f8aab3aa26d2956816cc",
}
ORIGINAL = "https://huggingface.co/datasets/allenai/ai2_arc/resolve/210d026faf9955653af8916fad021475a3f00453/ARC-Easy/"
ORIGINAL_HASHES = {
    "train": "b315db8a4be597dc7daa50a4e70d48dd7c990c32085629e6ccd8c926beaa80b5",
    "validation": "ed890ff1e4cef7a7140d3a30dcea3ed2c9d467c6458f447ad9ef0176d8dcbb74",
    "test": "4160597d618ae851c7eb04e281574f3f654776216ac6b6641588d64527b47177",
}
# Match main concepts before weaker context hints. Exclude earth science and senior topics.
SKIP = re.compile(
    r"地震|岩石圈|岩层|地壳|火山|构造|板块|矿物|沉积岩|风化|侵蚀|峡谷|地幔|海底扩张|地质|岩浆|断层|大陆漂移|星座|恒星|星系|宇宙|月球|月相|月亮|日食|月食|地球.*[公自]转|太阳系|行星|星云|太阳黑子|望远镜.*太空|天文|卫星|火星|木星|土星|彗星|黑洞|小行星|气象|飓风|气候带|天[气文]预报|暖锋|冷锋|龙卷风|洋流|蒸散|潮汐|地球内部|河流.*沉积|冰川|海拔.*降|经纬|经度|纬度"
    r"|法律|哪位科学家|哪种科学家|最著名|哪个科学家|众所周知|气候区|大气层|降雨量|水循环|对流层|冰河时代|石灰岩洞|岩石|化石记录.*环境|沉积物|洪水|河床|土壤.*孔隙|蜿蜒|海流|海平面|海岸线|气团|水循环|地形|穿戴|避免受伤|溅到|护目镜|实验室|意外|破裂|破碎|最安全|安全措施|有害化学|危险|热包|哪一项是事实|浓度梯度|自由能|主动运输|渗透压|受体|神经递质|基因工程|血糖|免疫|血型|心脏病|白血病|高血压|骨折|止血|血液透析|妊娠|受伤|生病|患病|皮肤癌|病人|患者|遗传病|基因突变|分子生物学|腺嘌呤|碱基配对|动量|引力.*距离|核能|放射|质量数|选择性渗透|渗透作用|氢键|化学键|等离子|化学能.*细胞|波的|声压|英寸|磅力|加仑|华氏|英里|英尺|美元|盎司|美国.*州|以下哪种单位.*最|最[新近].*发明|(?:在|截至)20\d\d年|(?:下|右|左|上)面[的所]*[图表]|[图表]片|插图|示意|参考.*材料|见下|说明如下|数据表|表格|图解|图形|图[一二]|这个图|方框|如上|[ABCD][.．:：]|[①-⑩]|哪张图|哪个图|下文|上文|下方|如下|上面|下述实验|[<>\\$#^_{}\[\]�¿]|[。；?？][。；?？]|https|\.{2}|[A-Za-z]{10}"
)
ADVANCED = re.compile(
    r"减数|有丝分裂|同源染色体|密码子|核苷酸|核糖体|氨基酸|细胞器|溶酶体|高尔基|内质网|染色单体|基因型|表型|细胞周期|孟德尔|转录|转译|基因频率|ATP|遗传漂变|群落演替|生态位|同位素|周期律|共价|离子键|原子轨道|化学键|价电子|摩尔|元素周期.*族|同一族|化学平衡|焓|同素异形|电负性|原子序数.*周期|放射性衰变|半衰期|裂变|聚变|光子|光电效应|动量|动能定理|向心|加速度|矢量|自由落体|波长|折射率|衍射|超导|熵|量子|光谱|波速|振动周期|洛伦兹|磁通|电场强度|电势|电容|牛顿第[二三23]|弹簧常数|万有引力|热力学|地球科学"
)
RULES = {
    "JB-01": "显微镜|细胞核|细胞膜|细胞壁|细胞质|液泡|叶绿体",
    "JB-02": "光合作用|呼吸作用|蒸腾|根毛|气孔|叶片|叶绿素|吸收水分|植物.*阳光",
    "JB-07": "食物[链网]|生态系统|生态平衡|栖息地|分解者|消费者|生产者|食物金字塔|捕食|猎物|种群|食草动物|食肉动物|生物圈|共生|生态环境|相互依存|食物来源|寄生|食物关系|能量金字塔|群落|营养级",
    "JB-11": "传粉|授粉|花粉|花蜜|雌蕊|胚珠|子房|开花|雄蕊|花瓣|果实",
    "JB-10": "种子|松树|蕨类|藻类|苔藓|被子植物|裸子植物",
    "JB-15": "肾脏|肾单位|排泄|泌尿|尿液",
    "JB-14": "循环系统|心血管|心脏|血管|动脉|静脉|红细胞|血小板|心率|脉搏",
    "JB-13": "呼吸系统|肺部|肺泡|呼吸道|气管|呼气|吸气|气体交换|膈肌|肺",
    "JB-03": "消化|胃|小肠|大肠|牙齿|唾液",
    "JB-12": "膳食|营养|卡路里|维生素|饮食|碳水化合物|脂肪|蛋白质",
    "JB-16": "眼睛|视觉|听觉|耳朵",
    "JB-05": "神经|大脑|脊髓|内分泌|激素|反射弧|反射动作|感觉器官",
    "JB-17": "先天|本能|行为|学习能力|肌肉|骨骼|关节|运动系统|骨头|冬眠|迁徙",
    "JB-23": "适应|化石|自然选择|进化|演化|生存优势|伪装|保护色|有利于.*生存",
    "JB-21": "染色体|DNA",
    "JB-06": "遗传|基因|变异|性状|性别|显性|隐性",
    "JB-20": "生命周期|生长周期|生物周期|繁殖|受精|变态发育|蝌蚪|幼虫|幼体|无性生殖|有性生殖|胚胎|孵化|后代",
    "JB-19": "物种|生物多样性|脊椎|哺乳|爬行动物|昆虫|鸟类|两栖|灵长类|动物界|动物分类|濒危|物种灭绝|生物分类|无脊椎",
    "JB-09": "细胞|器官系统|器官|组织层次",
    "JC-21": "pH|酸碱|石蕊|酚酞|酸性|碱性",
    "JC-18": "生锈|锈蚀|铁锈|防锈|腐蚀|合金",
    "JC-02": "质量守恒|反应物|化学方程|生成物|产物.*质量|化学反应",
    "JC-09": "化学变化|物理变化|物理性质|化学性质|物理特性|化学特性|化学过程|新的物质|化学现象|可燃性",
    "JC-17": "可再生|不可再生|化石燃料|煤炭|石油|天然气|燃烧|燃料|温室气体|温室效应|碳排放|替代能源",
    "JC-26": "水质|污水|净水|淡化|饮用水|地下水.*污染|水污染|水源.*污染",
    "JC-10": "空气污染|污染.*空气|酸雨|雾霾|大气.*组成|空气.*含量|空气.*气体|氮气",
    "JC-01": "质子|原子核|中子|原子|离子|化合价|化学式|化学符号|元素周期表|化学元素",
    "JC-04": "溶解|溶质|溶液|溶剂|饱和溶液|浓度",
    "JC-24": "蒸馏|过滤|滤纸|分离.*混合|分离.*沙|混合.*分离",
    "JC-12": "化合物|纯净物|混合物|纯物质|单质|化学物质|分子.*组成|元素.*组成|组成.*元素",
    "JC-05": "金属.*反应|金属的特性|金属.*性质|金属.*特点",
    "JC-25": "回收利用|可回收|回收.*材料|塑料|合成材料|垃圾填埋|回收.*资源",
    "JP-14": "声波|声音|音调|音高|响度|超声|回声|噪声|音叉|音量|振动.*声|音色|声速",
    "JP-17": "透镜|放大镜|凸透镜|凹透镜",
    "JP-01": "光线|光学|光的|反射光|光.*反射|反射.*光|折射|光束|色散|影子|光源|可见光|彩虹|镜子",
    "JP-12": "磁铁|磁场|电磁铁|磁力|磁性|磁极|电动机|发电机|电机",
    "JP-09": "电路|电压|电阻|电流|短路|串联|并联|电池.*灯泡",
    "JP-27": "电荷|电导体|静电|绝缘体|导电|电子转移",
    "JP-30": "电磁波|电能|太阳能电池|太阳能板|发电|无线电波|电力|电能表",
    "JP-15": "融化|熔化|凝固|熔点|沸点|凝结|冷凝|液化|汽化|升华|凝华|蒸发|物态|沸腾|结冰|水蒸气|凝固点|状态变化|物质.*状态|液态|固态",
    "JP-25": "热量|热能|导热|传热|热传递|热传导|热对流|热辐射|热膨胀|内能|热导体|隔热|分子运动|热.*转移|热.*传递|传导热",
    "JP-06": "浮力|漂浮|浮在|沉入|下沉|浮沉|排开",
    "JP-04": "密度|天平|量筒|体积.*质量|质量.*体积|测量.*质量",
    "JP-24": "滑轮|机械效率|斜面",
    "JP-07": "杠杆|简单机械|支点|力臂|机械优势|简单机器",
    "JP-23": "动能|势能|机械能|能量转化|能量转换|能量守恒|能量形式|能量变化|能量.*转变",
    "JP-03": "摩擦力|摩擦|合力|力的作用|相互作用力|受力|平衡力|不平衡力|力.*平衡|对.*施加.*力",
    "JP-19": "惯性|牛顿第一",
    "JP-13": "平均速度|运动状态|速度|路程|行驶.*距离|速度计|测量.*长度",
    "JP-18": "物体.*重量|物体.*质量|弹簧秤|测力计|重力|引力|弹力",
    "JP-05": "气压|压强|液体压力",
    "JP-08": "做功|功率|物理学.*功",
    "JP-02": "温度计|比热|温度.*升高|升高.*温度|水温|加热.*水|测量温度",
}
MATCH = [(code, re.compile(pattern)) for code, pattern in RULES.items()]
GENERAL = {
    "JB-08": r"植物|种植|幼苗|发芽|萌发|土壤.*生长|植物.*生长|根系|树根|叶子|幼苗|幼株|水草",
    "JB-19": r"青蛙|蜥蜴|鸟|蝙蝠|企鹅|熊猫|昆虫|鱼类|鸟类|鲸|海豚|北极熊|动物|兔子|狐狸|猎豹|鹿群|狮子|蝴蝶|蜜蜂|乌龟|甲虫",
    "JB-07": r"生物体|生物.*生存|生物.*环境|生物.*能量|生物.*特征|生物.*食物|生物.*相互作用",
    "JC-03": r"氧气|二氧化碳|氧元素|氢气",
}


# Ambiguous answers, mistranslated science terms and topics beyond this collection.
REJECTED = {
    "ARC:ACTAAP_2014_7_12",
    "ARC:MEA_2010_8_19",
    "ARC:MCAS_2010_8_12008",
    "ARC:MCAS_2001_5_14",
    "ARC:Mercury_7212625",
    "ARC:MCAS_2008_8_5598",
    "ARC:Mercury_7148208",
    "ARC:MCAS_2012_8_23639",
    "ARC:ACTAAP_2007_7_33",
    "ARC:AKDE&ED_2008_8_31",
    "ARC:CSZ_2008_8_12",
    "ARC:ACTAAP_2013_5_16",
    "ARC:AKDE&ED_2008_8_5",
    "ARC:LEAP_2011_4_10297",
    "ARC:AKDE&ED_2012_8_15",
    "ARC:MCAS_2001_8_7",
}
NOTES = {}
for line in (
    Path(__file__)
    .with_name("arc_explanations.txt")
    .read_text(encoding="utf8")
    .splitlines()
):
    ref, expected, code, solution = line.split("|")
    if ref in NOTES:
        raise ValueError(f"重复解析 {ref}")
    NOTES[ref] = expected, code, solution


def classify(stem, options):
    if SKIP.search(stem) or re.search(
        "浓度梯度|主动运输|胰岛素|多肽|酶促|丙酮酸|细胞分化.*基因|碱基|突变|蛋白质合成|受体蛋白|磷脂|核苷|线粒体内膜|渗透压|中毒|致病|防毒|化学灼伤|紧急情况|药水|实验室安全|喝.*化学品|注射|人工呼吸|药物|眼睛.*冲洗|灭火器|受伤|皮肤接触|生物技术|免疫系统|辐射强度|减数分裂",
        " ".join(options),
    ):
        return
    if re.search("香水|气味.*扩散", stem):
        return "JP-25"
    if re.search("氧气和糖|二氧化碳和水转化|树木.*氧气|光合作用", stem):
        return "JB-02"
    if re.search("浮游生物|营养级|猎物", stem):
        return "JB-07"
    if re.search(
        "变质岩|火成岩|断层|核辐射|对流层|基因组|血友病|核酸|染色体突变|囊泡|胞吞|减数分裂|核反应|同位素|双螺旋|平流层|电负性|离子键|胆固醇|靶细胞",
        stem,
    ):
        return
    focus = re.split("[。.！!]", stem.rstrip("。"))[-1]
    for code, pattern in (
        ("JP-27", "电线.*覆盖|绝缘材料"),
        ("JP-25", "扩散|香水|散热|隔热"),
        ("JC-17", "化石燃料|煤炭|石油|天然气|温室效应|不可再生"),
        ("JB-17", "骨骼|肌肉系统|肌肉和|身体系统.*运动"),
        ("JB-06", "遗传|父母|隐性|显性|基因"),
        ("JB-07", "生态系统|种群|捕食|食物链|食物网"),
        ("JC-09", "化学变化|物理变化|物理性质|化学性质"),
        ("JP-23", "能量转化|能量转换|能量.*转变"),
        ("JC-24", "分离.*溶液|分离.*混合"),
    ):
        if (
            re.search(pattern, focus)
            or re.search(pattern, stem)
            and code in ("JC-17", "JB-06", "JP-27")
        ):
            return code
    if re.search(
        "变量|假设|对照组|实验设计|实验结果|控制组|重复实验", stem
    ) and re.search("植物|幼苗|发芽|生长|动物|食物|种子|昆虫|蚯蚓|鱼类|豆类", stem):
        return "JB-08"
    for text in (focus, stem):
        for code, pattern in MATCH:
            if pattern.search(text):
                return code
    for code, pattern in GENERAL.items():
        if re.search(pattern, stem):
            return code
    if re.search("下列|以下|什么|哪", stem) and re.search(
        "物质状态|热量|能量|体积|运动|物体|光|力|距离|时间|测量|反应|特性|质量|材料|化学",
        stem,
    ):
        for code, pattern in MATCH:
            if (
                not code.startswith("JB")
                and sum(bool(pattern.search(c)) for c in options) >= 2
            ):
                return code
    # A general question must have multiple options pointing to the same concept.
    for code, pattern in MATCH:
        if sum(bool(pattern.search(c)) for c in options) >= 2:
            return code


def fingerprint(t):
    return re.sub(
        r"[\s，。、,.;!?:：；（）()？！'‘’“”]", "", unicodedata.normalize("NFKC", t)
    ).lower()


def parse(raw):
    opts = raw["choices"]
    labels = opts["label"]
    if labels not in (list("ABCD"), list("1234")) or raw["answerKey"] not in labels:
        return
    q = clean(raw["question"])
    choices = [clean(c).rstrip("。") for c in opts["text"]]
    full = " ".join([q, *choices])
    if (
        len(choices) != 4
        or len({identity(c) for c in choices}) < 4
        or len(set(map(fingerprint, choices))) < 4
        or not 10 <= len(q) <= 340
        or not re.search("[一-龥]", q)
        or re.search(
            r"([ABCD1234][.、．]){2}|[{}\\_^$@<>\[\]¿�]|根据.*[图表]|[图表].*显示|[图表]中的|根据.*(?:以下|上述).*数据|参考.*[图表]|\.{2,}|热力学|[①-⑨]|以上皆|以上都|以上均|上述所有|如图|图示|见图|所有上述|下列哪张|下表|下图|如下|下方|[A-Za-z]{11}|^(?:这|该|上述)(?:个|些)?(?:图|实验|研究|学生|调查|结果|情况|表|项|过程|例子|信息|设计|现象|数据)",
            full,
        )
        or any(
            not 1 <= len(t) <= 148
            or BAD.search(t)
            or GAP.search(t)
            or t.count("(") + t.count("（") != t.count(")") + t.count("）")
            or t in list("ABCD")
            or t.endswith(("，", "、", "=", "÷", "×", "：", "；"))
            for t in [q, *choices]
        )
        or EXCLUDE.search(full)
        or ADVANCED.search(full)
        or re.search(
            r"中毒|医学|医疗|防护措施|流行病|疾病|病毒|药品|有毒|细胞系|癌症|感染|怀孕|废药|手术|基因改造|重组|培养|抽烟|尼古丁|致癌|燃气泄漏|汽油.*点燃|急救|辐射剂量|辐射病|抗生|酒精灯|手枪|焰火|烟花|过敏|血压|用药|服药|哮喘|肥胖|癌细胞|健康.*建议|酒精饮料|高血糖",
            full,
        )
    ):
        return
    code = classify(q, choices)
    ref = "ARC:" + raw["id"]
    if ref in REJECTED:
        return
    if ref in NOTES:
        code = NOTES[ref][1]
    if not code or (
        code.startswith("JB")
        and re.search("物体|混合物|日食|容器中.*液体|电能|声波|溶解度", q)
        and not re.search("细胞|动物|植物|生物", q)
    ):
        return
    key = "ABCD"[labels.index(raw["answerKey"])]
    result = {
        "id": ref,
        "source": "ARC-ZH",
        "subject": {"P": "physics", "C": "chemistry", "B": "biology"}[code[1]],
        "code": code,
        "stage": "junior",
        "stem": q,
        "question_kind": "single_choice",
        "choices": choices,
        "key": key,
    }
    if ref in NOTES:
        if NOTES[ref][0] != key:
            raise ValueError(f"参考答案变化 {ref}")
        result["solution"] = NOTES[ref][2]
    return result


def checked_file(path, url, sha):
    if not path.exists():
        with urlopen(url, timeout=45) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError(f"下载校验失败 {path.name}")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(f"快照校验失败 {path.name}")
    return path


def pairs(folder, split, sha):
    import pyarrow.parquet as pq

    file = split + "-00000-of-00001.parquet"
    src = checked_file(folder / file, ORIGINAL + file, ORIGINAL_HASHES[split])
    originals = {r["id"]: r for r in pq.read_table(src).to_pylist()}
    name = f"ARC-Easy_{split}.zh.jsonl"
    path = checked_file(folder / ("arc-" + name), BASE + name, sha)
    for line in path.read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        ref = originals.get(row["id"])
        if (
            not ref
            or ref["answerKey"] != row["answerKey"]
            or ref["choices"]["label"] != row["choices"]["label"]
        ):
            continue
        if re.search(
            r"\b(?:graph|diagram|picture|illustration|drawing|figure|map|table below|shown below|chart|photograph)\b",
            ref["question"],
            re.IGNORECASE,
        ):
            continue

        # Do not accept translations which dropped or changed a numerical condition.
        def numbers(x):
            return sorted(
                re.findall(r"[0-9]+(?:\.[0-9]+)?", x.replace(",", "").replace("，", ""))
            )

        if numbers(ref["question"]) != numbers(row["question"]):
            continue
        if any(
            numbers(a) != numbers(b)
            for a, b in zip(ref["choices"]["text"], row["choices"]["text"], strict=True)
        ):
            continue
        yield row


def build(folder):
    folder.mkdir(exist_ok=True, parents=True)
    prior = set()
    for file in sorted(ROOT.glob("*.jsonl.gz")):
        if file.name == "ARC-ZH.jsonl.gz":
            continue
        with gzip.open(file, "rt", encoding="utf8") as f:
            prior.update(fingerprint(json.loads(line)["stem"]) for line in f)
    seen = {}
    rejected = set()
    for split, sha in HASHES.items():
        for row in pairs(folder, split, sha):
            item = parse(row)
            if not item:
                continue
            fp = fingerprint(item["stem"])
            if fp in prior:
                continue
            if fp in seen:
                rejected.add(fp)
                continue
            seen[fp] = item
    rows = [item for fp, item in seen.items() if fp not in rejected]
    rows.sort(key=lambda r: (not r.get("solution"), r["id"]))
    assert len({r["id"] for r in rows}) == len(rows) > 1000
    assert {r["id"] for r in rows if r.get("solution")} == set(NOTES)
    payload = "\n".join(
        json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows
    ).encode()
    (ROOT / "ARC-ZH.jsonl.gz").write_bytes(gzip.compress(payload, mtime=0))
    print(
        Counter(row["subject"] for row in rows),
        len(rows),
        hashlib.sha256(payload).hexdigest(),
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
