"""Offline build. python backend/scripts/build_open_bank.py output/web-bank"""

import base64
import gzip
import io
import json
import re
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import typst
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.typeset import SYMBOL_MAP, _line_to_typst
from app.services.variants import choice_identity

OUT = ROOT / "backend/app/seeds/open_bank"
TOPICS = {
    "SM": {
        25: "复数|虚部|虚数|复平面",
        31: "椭圆",
        32: "双曲线",
        33: "抛物线.{0,20}(焦点|准线)",
        37: "二项式|展开式",
        10: "等差数列|等比数列",
        11: "数列|通项公式",
        9: "向量|数量积",
        5: "导数|极大值|极小值|极值",
        1: "集合|充分条件|必要条件|充要条件|子集|交集|并集",
        4: r"对数|指数函数|幂函数|\\log|\\ln\b",
        3: "奇函数|偶函数|单调|奇偶性|增函数|减函数",
        20: "定义域|值域|复合函数",
        13: "二面角|异面直线|法向量",
        12: "平面.{0,8}(平行|垂直)|直线.{0,8}平面",
        26: "棱锥|三棱柱|外接球|四面体",
        17: "条件概率",
        27: "独立事件|互斥事件",
        18: "回归方程|相关系数",
        2: "基本不等式|一元二次不等式",
        7: "三角函数|最小正周期|正弦函数|余弦函数",
        8: "正弦定理|余弦定理",
        29: "斜率",
        21: "零点",
        19: "全称量词|存在量词",
    },
    "JM": {
        5: "一元二次方程|判别式|两个.{0,4}实数根",
        6: "分式方程|增根",
        24: "二元一次|方程组",
        4: "一元一次|不等式组",
        8: "反比例函数",
        7: "一次函数|正比例函数",
        9: "二次函数|抛物线",
        2: "单项式|多项式|同类项|因式分解|分解因式|完全平方式|整式",
        3: "分式|二次根式",
        1: "有理数|无理数|相反数|绝对值|实数",
        17: "数轴",
        18: "科学记数法|科学计数法",
        22: "平方根|立方根",
        29: "菱形",
        13: "平行四边形",
        11: "全等",
        14: "相似三角形|相似比",
        12: "直角三角形|勾股",
        26: "三角形",
        27: "垂直平分线",
        15: "圆心角|圆周角|弧长|扇形",
        20: "余角|补角|对顶角",
        23: "平面直角坐标系|第[一二三四]象限",
        31: "方差|中位数|众数|标准差",
        32: "中心对称|轴对称",
        16: "概率",
        35: "仰角|俯角",
    },
    "SP": {
        34: "光电效应",
        31: "变压器",
        30: "导体棒",
        13: "电磁感应|磁通量",
        29: "安培力",
        11: "磁场|带电粒子",
        10: "内阻|电动势",
        9: "电场|点电荷",
        6: "卫星|行星|万有引力",
        8: "动量|冲量",
        5: "圆周运动",
        4: "平抛",
        24: "简谐|单摆",
        25: "横波|波速",
        1: "直线运动|加速度",
        17: "弹簧",
        7: "做功|动能",
        26: "折射",
        32: "热力学",
    },
    "JC": {
        9: "物理变化|化学变化|物理性质|化学性质",
        10: "空气|大气",
        11: "催化剂",
        4: "溶解度|饱和溶液",
        13: "净水|硬水|水的净化",
        14: "质量比|质量分数|化学式",
        15: "质量守恒",
        2: "方程式",
        17: "燃烧|灭火",
        18: "锈|金属",
        20: "实验操作|量筒",
        23: "化合物|单质|混合物|纯净物|氧化物",
        21: "酸碱|pH",
        22: "中和反应",
        24: "除杂",
        25: "营养|维生素",
        1: "原子|离子|元素",
        12: "分子|微粒",
    },
    "SC": {
        1: "阿伏加德罗|物质的量|mol",
        2: "离子方程式",
        3: "氧化还原|氧化剂|还原剂",
        6: "化学平衡",
        8: "原电池|电解池",
        9: "同分异构",
        5: "短周期|元素周期|电子层",
        18: "焓变|反应热",
        21: "水解",
        22: "滴定",
        25: "加成反应",
        26: "官能团|有机物|烷烃|烯烃",
    },
    "SB": {
        3: "光合|呼吸作用",
        1: "蛋白质|氨基酸",
        4: "细胞分裂|有丝分裂",
        17: "减数分裂",
        7: "转录|翻译",
        12: "DNA|RNA|核酸",
        5: "遗传|基因",
        24: "免疫|抗体",
        23: "激素",
        22: "神经|突触",
        11: "生态系统",
        26: "种群",
        27: "群落",
        2: "酶|ATP",
        14: "质壁分离",
    },
}
RULES = {
    k: [(i, re.compile(pattern)) for i, pattern in rules.items()]
    for k, rules in TOPICS.items()
}
BAD = re.compile(
    r"表格|---|天宫二号|㲴|[＊*]{2}|解析|故选|答案|解答|详解|分析[:：]|证明|求证|下表|表中|如下表|图片|截图|【解|http|^解[:：]|[¿�\x00-\x08#\x60]|<[/!a-zA-Z]+[ />]|\\(?:begin|end)|\$\$|[|]{2}|新冠|冠状病毒|如表|上题|上文|题干|此题|占位|\\boxed|MathType"
)
NOT_SCHOOL = re.compile(
    "无向图|有向图|连通分量|图论|生成函数|对称群|概率论|集合族|凸集|广义|函数空间|线性变换|子空间|对偶空间|偏序|邻域|可数集|群论|极点|矩阵|行列式|积分|微分|级数|特征值|收敛|极限|随机过程|概率密度|偏导|方差分析|分布函数|协方差|线性空间|线性相关|线性无关|同态|拓扑|微商|模运算|特征向量|多项式环|可逆|抽象代数|内积空间|正态分布|方差齐|样本均值|连续型|离散型|置信区间|随机变量|函数列|拉格朗日|拉普拉斯|实数域|实数集上连续"
)
PICTURE = re.compile(
    "见图|图中|图示|图所|如图|如右|如左|下图|上图|右图|左图|图[甲乙丙丁一二三四1-9]|所示|下列图|图形中|图像中|图象中|图案中|图标|图表|图①"
)
COMMANDS = set(SYMBOL_MAP) | {
    r"\sqrt",
    r"\frac",
    r"\dfrac",
    r"\text",
    r"\mathrm",
    r"\mathbf",
    r"\overrightarrow",
    r"\bar",
    r"\vec",
    r"\overline",
    r"\mathbb",
}


def topic(prefix, stem):
    return next((f"{prefix}-{n:02}" for n, p in RULES[prefix] if p.search(stem)), "")


def clean(t):
    t = (
        re.sub(r"\s+", " ", t.strip())
        .replace(r"\leqslant", r"\leq")
        .replace(r"\geqslant", r"\geq")
    )
    t = re.sub(r"\\(?:left|right)\b", "", t)
    t = re.sub(r"\\(?:qquad|quad|,|;|!)", " ", t)
    t = re.sub(r"\$\s*([^$]*?)\s*\$", lambda m: "$" + m[1] + "$" if m[1] else " ", t)
    return t.replace("{~", "{").strip()


def valid(t):
    if not t or BAD.search(t) or t.count("$") % 2 or "{{" in t:
        return False
    if re.search(r"[\\{}_^]", re.sub(r"\$[^$]*\$", "", t)):
        return False
    return all(c in COMMANDS for c in re.findall(r"\\[a-zA-Z]+", t))


def split(q):
    parts = re.split(r"(?<![A-Za-z])([ABCD])\s*[.．、:：]\s*", q)
    if parts[1::2] == list("ABCD") and not re.search(r"\n\s*\S", parts[-1].strip()):
        return [clean(x) for x in parts[::2]]


def records(folder, verified):
    with zipfile.ZipFile(folder / "gaokao-mm.zip") as archive:
        for f in sorted(p for p in verified if p.name.endswith("_MCQs.json")):
            source = f.name.split("-2010")[0]
            subject = f.name.split("_")[1].lower()
            for r in json.loads(f.read_text("utf8"))["example"]:
                parts = split(
                    re.sub(
                        r"^\s*\d+\s*[.．、]\s*[(（]\s*\d+\s*分\s*[）)]",
                        "",
                        r["question"],
                    )
                )
                if not parts or len(r["answer"]) != 1:
                    continue
                parts[0] = re.sub(r"^\d+[.．、]\s+(?!\d)", "", parts[0])
                extra = {"year": int(r["year"]), "paper": clean(r["category"])}
                if source == "GAOKAO-MM":
                    if len(r["picture"]) != 1:
                        continue
                    raw = archive.read(
                        archive.namelist()[0] + r["picture"][0].removeprefix("../")
                    )
                    with Image.open(io.BytesIO(raw)) as img:
                        if (
                            img.format != "PNG"
                            or len(raw) > 160000
                            or max(img.size) > 2200
                        ):
                            continue
                        extra.update(
                            width=img.width,
                            height=img.height,
                            png=base64.b64encode(raw).decode(),
                        )
                        img.verify()
                ref = (
                    f.stem.split("_", 1)[1].removesuffix("_MCQs")
                    + "-"
                    + str(r["index"])
                )
                yield source, ref, subject, parts, r["answer"][0], extra
    for line, s in enumerate(
        (folder / "C-MHChem.jsonl").read_text("utf8").splitlines(), 1
    ):
        if s.strip():
            r = json.loads(s)
            parts = [
                re.sub(
                    r"~(\d+)~",
                    lambda m: m[1].translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")),
                    clean(r[k]).strip("* "),
                )
                for k in ("question", "A", "B", "C", "D")
            ]
            if not any(re.search(r"[~*]|常下|水的H=|\.{3}", p) for p in parts):
                yield "C-MHChem", str(line), "chemistry", parts, r["answer"], {}
    with (folder / "cmid.jsonl").open(encoding="utf8") as stream:
        for s in stream:
            r = json.loads(s)
            q = r["query"].strip()
            if (
                len(q) > 530
                or NOT_SCHOOL.search(q)
                or BAD.search(q)
                or PICTURE.search(q)
            ):
                continue
            answers = re.findall(
                r"\\boxed\{\s*([ABCD]|-?\d{1,7}(?:\.\d{1,5})?)\s*\}", r["response"]
            )
            if len(answers) != 1 or r["response"].count(r"\boxed") != 1:
                continue
            key = answers[0]
            if key in "ABCD":
                parts = split(q)
                if not parts:
                    continue
            else:
                if len(q) > 155 or not re.search(r"求|多少|等于|几|为[（( ]|[?？]", q):
                    continue
                if re.search(
                    r"[\n①②③]|[(（]1[)）]|[A-D][.．、]|[?？].+\S|分别|可能的|所有|单位|精确|保留|估算|约为|百分|小数点|%|几分之|填空|填入|写出|哪些|证明|解方程|解不等式|下列|以下|哪个|哪项|选项|至少列|[，,]再|是否|判断|并求|并说明|为什么|化简|根号|多选|选择|[元米克吨升度秒时天个]？",
                    q,
                ):
                    continue
                parts = [clean(q)]
            yield "CMID", r["id"], "math", parts, key, {}


def rows(folder, verified):
    seen, conflicts = {}, set()
    for source, ref, subject, parts, key, extra in records(folder, verified):
        stem, *choices = parts
        if choices == list("ABCD") or (source == "CMID" and r"\lim" in stem):
            continue
        if (
            len(stem) < 6
            or not all(map(valid, parts))
            or ("png" not in extra and any(PICTURE.search(p) for p in parts))
        ):
            continue
        if choices and (
            not re.fullmatch("[A-D]{1,3}", key) or "".join(sorted(set(key))) != key
        ):
            continue
        code = topic("S" + subject[0].upper(), stem)
        stage = "senior"
        if source in ("C-MHChem", "CMID") and not code:
            stage = "junior"
            code = topic("J" + subject[0].upper(), stem)
            if not code and source == "CMID":
                continue

        def norm(x):
            return re.sub(r"[\s$]+", "", x).replace("−", "-")

        opts = [norm(c) for c in choices]
        if len(set(map(choice_identity, opts))) != len(opts):
            continue
        fingerprint = (norm(stem), tuple(sorted(opts)), extra.get("png"))
        answer = sorted(opts["ABCD".index(k)] for k in key) if choices else key
        if fingerprint in seen:
            if answer != seen[fingerprint][0]:
                conflicts.add(fingerprint)
            continue
        kind = (
            "blank"
            if not choices
            else "single_choice"
            if len(key) == 1
            else "multi_choice"
        )
        row = dict(
            id=source + ":" + ref,
            source=source,
            stage=stage,
            subject=subject,
            code=code,
            stem=stem,
            choices=choices,
            key=key,
            question_kind=kind,
            **extra,
        )
        seen[fingerprint] = (answer, row)
    return [r for k, (_, r) in seen.items() if k not in conflicts]


def renderable(data):
    formulas = sorted(
        {
            m
            for r in data
            for p in [r["stem"], *r["choices"]]
            for m in re.findall(r"\$([^$]+)\$", p)
        }
    )
    js = """
    const katex=require('katex')
    const equations=JSON.parse(require('fs').readFileSync(0,'utf8'))
    console.log(JSON.stringify(equations.filter(f=>{
      try {katex.renderToString(f,{throwOnError:true,strict:'error',trust:false});return false}
      catch {return true}
    })))
    """
    invalid = set(
        json.loads(
            subprocess.check_output(
                ["node", "-e", js],
                cwd=ROOT / "frontend",
                input=json.dumps(formulas).encode(),
            )
        )
    )

    def probe(chunk):
        if not chunk:
            return
        try:
            typst.compile(
                "\n\n".join(_line_to_typst("$" + f + "$") for f in chunk).encode()
            )
        except typst.TypstError:
            if len(chunk) == 1:
                invalid.add(chunk[0])
            else:
                mid = len(chunk) // 2
                probe(chunk[:mid])
                probe(chunk[mid:])

    for i in range(0, len(formulas), 300):
        probe(formulas[i : i + 300])
    print("formula checks", len(formulas), "rejected", len(invalid))
    return [
        r
        for r in data
        if not any(
            m in invalid
            for p in [r["stem"], *r["choices"]]
            for m in re.findall(r"\$([^$]+)\$", p)
        )
    ]


if __name__ == "__main__":
    from fetch_open_bank import inputs

    folder = Path(sys.argv[1])
    data = rows(folder, list(inputs(folder)))
    print("candidates", len(data), flush=True)
    data = renderable(data)
    assert len({r["id"] for r in data}) == len(data) > 0
    OUT.mkdir(parents=True, exist_ok=True)
    packs = defaultdict(list)
    for row in data:
        packs[row["source"]].append(row)
    for name, items in packs.items():
        items.sort(key=lambda r: -r.get("year", 0))
        payload = "\n".join(
            json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in items
        )
        blob = gzip.compress(payload.encode(), mtime=0)
        (OUT / (name + ".jsonl.gz")).write_bytes(blob)
        print(name, len(items), len(blob), sha256(blob).hexdigest())
    print(Counter((r["stage"], r["subject"], r["question_kind"]) for r in data))
