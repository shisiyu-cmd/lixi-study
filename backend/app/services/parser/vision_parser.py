import base64
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI
from PIL import Image, ImageOps
import pypdfium2 as pdfium

from app.core.config import get_settings
from app.models.entities import KnowledgeNode
from app.seeds.knowledge_graph import STAGE_LABELS, SUBJECT_ERROR_TYPES, SUBJECT_LABELS


@dataclass
class ParsedQuestion:
    order_index: int
    question_no: str
    question_type: str
    stem_latex: str
    figure_desc: str | None
    student_answer_summary: str
    max_score: float
    obtained_score: float
    is_correct: bool
    error_type: str | None
    ai_analysis: str
    confidence: float
    knowledge_codes: list[str] = field(default_factory=list)
    rubric: list[dict] = field(default_factory=list)
    page: int | None = None
    box: list[int] | None = None
    red_score: float | None = None


@dataclass
class ParsedExamResult:
    total_obtained: float
    total_max: float
    summary: str
    parser_provider: str
    questions: list[ParsedQuestion]
    needs_review: bool
    failed_blocks: list[str] = field(default_factory=list)


class PageLimitError(ValueError):
    def __init__(self):
        super().__init__("每份试卷最多识别 6 页，未写入成绩，请拆分后重新上传")


def preprocess_uploaded_files(file_paths: list[Path], output_dir: Path) -> list[Path]:
    """Convert PDF pages to JPEG and normalize/resize images for efficient VLM parsing."""
    processed: list[Path] = []
    output_dir.mkdir(parents=True, exist_ok=True)

    for idx, src in enumerate(file_paths):
        suffix = src.suffix.lower()
        if suffix == ".pdf":
            pdf = pdfium.PdfDocument(str(src))
            try:
                if len(processed) + len(pdf) > 6:
                    raise PageLimitError()
                for page_i in range(len(pdf)):
                    page = pdf[page_i]
                    pil_img = page.render(scale=2.0).to_pil().convert("RGB")
                    pil_img.thumbnail((2000, 2000))
                    out_path = output_dir / f"page_{idx}_{page_i + 1}.jpg"
                    pil_img.save(out_path, format="JPEG", quality=88)
                    processed.append(out_path)
            finally:
                pdf.close()
        else:
            if len(processed) >= 6:
                raise PageLimitError()
            with Image.open(src) as img:
                img = ImageOps.exif_transpose(img).convert("RGB")
                img.thumbnail((2000, 2000))
                out_path = output_dir / f"img_{idx + 1}.jpg"
                img.save(out_path, format="JPEG", quality=88)
                processed.append(out_path)
    return processed


def _encode_image_data_url(path: Path) -> str:
    data = path.read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


from app.services.distiller import parse_llm_json
from app.services.grading_audit import audit_question_record
from app.services.layout import detect_figure_regions_file, detect_question_regions_file
from app.services.ocr_bridge import recognize_crop_local


def _extract_json_block(text: str) -> dict[str, Any]:
    return parse_llm_json(text)


def _build_prompt(
    stage: str,
    subject: str,
    knowledge_nodes: list[KnowledgeNode],
    exam_title: str,
    expected_total_score: float,
) -> str:
    stage_cn = STAGE_LABELS.get(stage, stage)
    subject_cn = SUBJECT_LABELS.get(subject, subject)
    error_types = SUBJECT_ERROR_TYPES.get(subject, ["概念理解偏差", "计算失误"])
    kg_lines = "\n".join(f"- {n.code}: [{n.module}] {n.name}" for n in knowledge_nodes)
    err_lines = "、".join(error_types)

    return f"""你是一位资深的中国{stage_cn}{subject_cn}教研员与智能阅卷分析专家。
请仔细查看学生上传的{stage_cn}{subject_cn}试卷/答题卡图片（试卷名称：{exam_title}，参考满分：{expected_total_score}）。

请逐题识别图片中的：
1. 题号、题型（choice/fill/experiment/calculation）、题干（数学/物理/化学公式请用标准 LaTeX，$...$ 包裹）；
2. 若题目包含配图（电路图、受力图、实验装置、坐标曲线、几何图形、遗传系谱图等），在 figure_desc 中简述关键信息，并务必确保 box 坐标完整框住该题的题干与配图区域（同时可额外给出 figure_box [左,上,右,下] 单独框出配图）；
3. 学生手写答案/解题步骤摘要，以及卷面已有的老师批改符号（√、×、半对、红笔扣分/得分）；禁止估算总分。只抄录已有红笔分 red_score，未标注则为 null。
若图中有评分细则，逐项抄录采分点名称、分值、答题证据及命中状态 hit/partial/miss，禁止编造分值。无细则则 rubric 为空数组。
记录题目与配图所在页 page（从 1 开始）和单题区域 box [左,上,右,下]（坐标每轴归一化到 0 至 1000，含图题目务必准确框出原图，无法定位填 null）；
4. 每题必须从下方【标准知识点列表】中选择 1-2 个最匹配的 code 填入 knowledge_codes（严禁编造列表之外的 code）；
5. 若题目失分（is_correct=false 或 obtained_score < max_score），必须从以下【学科错因列表】中选择最主要的一项填入 error_type：{err_lines}；若完全正确，error_type 填 null；
6. 给出针对该生本题作答的简明错因剖析与改进提示（ai_analysis），并评估识别置信度 confidence（0.0-1.0，字迹模糊或看不清得分时请低于 0.75）。

【标准知识点列表】：
{kg_lines}

请严格只输出一个合法 JSON 对象，不要包含多余解释文字，格式如下：
{{
  "total_obtained": 76.0,
  "total_max": 100.0,
  "summary": "2-3句话总结本次试卷整体表现与最突出薄弱点",
  "questions": [
    {{
      "question_no": "1",
      "question_type": "choice",
      "stem_latex": "题干内容（含 $LaTeX$ 公式）",
      "figure_desc": null,
      "student_answer_summary": "学生选B，正确答案为C",
      "max_score": 4.0,
      "red_score": 0.0,
      "page": 1, "box": [30, 50, 960, 205],
      "rubric": [{{"name":"列式","points":4,"status":"miss","evidence":"未列式","confidence":0.91}}],
      "is_correct": false,
      "error_type": "{error_types[0]}",
      "ai_analysis": "具体错因剖析与复习建议",
      "confidence": 0.92,
      "knowledge_codes": ["{knowledge_nodes[0].code if knowledge_nodes else "SM-01"}"]
    }}
  ]
}}"""


def _build_demo_parse_result(
    stage: str,
    subject: str,
    knowledge_nodes: list[KnowledgeNode],
    exam_title: str,
    expected_total_score: float,
    provider_tag: str,
) -> ParsedExamResult:
    """Subject-authentic fallback/demo parser so end-to-end UX works even offline or in demo mode."""
    error_types = SUBJECT_ERROR_TYPES.get(subject, ["概念理解偏差", "计算失误"])
    code_by_idx = lambda i: knowledge_nodes[i % len(knowledge_nodes)].code if knowledge_nodes else "SM-01"

    templates: dict[str, list[dict[str, Any]]] = {
        "math": [
            {
                "question_no": "1",
                "question_type": "choice",
                "stem_latex": "已知集合 $A=\\{x\\mid x^2-3x-4\\le 0\\}$，则 $A\\cap \\mathbb{Z}$ 的元素个数为（）",
                "student_answer_summary": "学生选 C（正确），计算步骤清晰",
                "max_score": 5.0,
                "obtained_score": 5.0,
                "is_correct": True,
                "error_type": None,
                "ai_analysis": "基础不等式求解与整数点计数准确无误。",
                "confidence": 0.96,
                "node_idx": 0,
            },
            {
                "question_no": "8",
                "question_type": "choice",
                "stem_latex": "已知函数 $f(x)=\\ln x - ax$ 在 $(0, +\\infty)$ 上存在极值点，且 $f(x)\\le 0$ 恒成立，求实数 $a$ 的取值范围。",
                "student_answer_summary": "求导正确得 $f'(x)=\\frac{1}{x}-a$，但未讨论 $a\\le 0$ 情形直接代入 $x=\\frac{1}{a}$",
                "max_score": 5.0,
                "obtained_score": 0.0,
                "is_correct": False,
                "error_type": error_types[4],
                "ai_analysis": "含参导数问题漏掉参数符号分类讨论，需先按 $a\\le 0$ 与 $a>0$ 分类确定单调性。",
                "confidence": 0.89,
                "node_idx": 5 if len(knowledge_nodes) > 5 else 1,
            },
            {
                "question_no": "14",
                "question_type": "fill",
                "stem_latex": "在 $\\triangle ABC$ 中，$a=2\\sqrt{3}$，$A=60^\\circ$，则 $\\triangle ABC$ 周长的最大值为______。",
                "student_answer_summary": "写出余弦定理 $12=b^2+c^2-bc$，但配基本不等式时符号写反，错得 $4\\sqrt{3}$",
                "max_score": 5.0,
                "obtained_score": 0.0,
                "is_correct": False,
                "error_type": error_types[3],
                "ai_analysis": "思路正确但基本不等式变形出现符号失误，应由 $(b+c)^2 - 12 = 3bc \\le \\frac{3}{4}(b+c)^2$ 推出 $b+c\\le 4\\sqrt{3}$，再加 $a$ 得 $6\\sqrt{3}$。",
                "confidence": 0.72,
                "node_idx": 7 if len(knowledge_nodes) > 7 else 2,
            },
            {
                "question_no": "19",
                "question_type": "calculation",
                "stem_latex": "已知椭圆 $\\frac{x^2}{4}+\\frac{y^2}{3}=1$，过右焦点 $F$ 的直线 $l$ 交椭圆于 $A,B$ 两点，求 $|AB|$ 最小值及对应直线方程。",
                "student_answer_summary": "联立方程正确，韦达定理写出 $x_1+x_2$，弦长公式漏乘 $\\sqrt{1+k^2}$，卷面得 7/12 分",
                "max_score": 12.0,
                "obtained_score": 7.0,
                "is_correct": False,
                "error_type": error_types[1],
                "ai_analysis": "解析几何联立与判别式规范，但弦长公式记忆不牢导致后半段失分，同时需补写斜率不存在的特殊情形。",
                "confidence": 0.88,
                "node_idx": 15 if len(knowledge_nodes) > 15 else 3,
            },
        ],
        "physics": [
            {
                "question_no": "3",
                "question_type": "choice",
                "stem_latex": "倾角为 $\\theta$ 的斜面上有一质量为 $m$ 的物块在水平推力 $F$ 作用下静止，缓慢增大 $F$ 时静摩擦力的变化情况是（）",
                "student_answer_summary": "学生选 A（一直增大），忽略摩擦力可能先减小至 0 后反向增大",
                "max_score": 4.0,
                "obtained_score": 0.0,
                "is_correct": False,
                "error_type": error_types[3],
                "ai_analysis": "受力正交分解时未考虑初始摩擦力沿斜面向上，随 $F\\cos\\theta$ 增大存在零点翻转。",
                "confidence": 0.91,
                "node_idx": 1,
            },
            {
                "question_no": "11",
                "question_type": "experiment",
                "stem_latex": "测量电源电动势 $E$ 和内阻 $r$ 实验，根据 $U-I$ 图像求 $E$ 与 $r$，并分析电流表相对电源内接/外接带来的系统误差。",
                "figure_desc": "电路图为电压表直接并联在电源两端（相对电源外接），附线性递减 U-I 图像",
                "student_answer_summary": "截距与斜率计算正确，误差分析误写成“$E_{测}>E_{真}$”",
                "max_score": 8.0,
                "obtained_score": 5.0,
                "is_correct": False,
                "error_type": error_types[5],
                "ai_analysis": "电压表分流使测得电流偏小，等效电源法可知 $E_{测}<E_{真}$ 且 $r_{测}<r_{真}$。",
                "confidence": 0.74,
                "node_idx": 9 if len(knowledge_nodes) > 9 else 2,
            },
            {
                "question_no": "15",
                "question_type": "calculation",
                "stem_latex": "带电粒子以初速度 $v_0$ 垂直射入正交匀强电场 $E$ 与匀强磁场 $B$ 区域，随后进入纯磁场区做圆周运动，求打在荧光屏上的落点坐标。",
                "figure_desc": "第一象限为正交电磁场，第四象限为垂直纸面向里匀强磁场",
                "student_answer_summary": "速度选择器平衡式写对，进入磁场后半径公式 $R=\\frac{mv}{qB}$ 未找准圆心几何关系，得 6/14 分",
                "max_score": 14.0,
                "obtained_score": 6.0,
                "is_correct": False,
                "error_type": error_types[2],
                "ai_analysis": "复合场向纯磁场衔接处几何圆心定位薄弱，根源在于圆周运动向心轨迹与三角几何结合不熟。",
                "confidence": 0.87,
                "node_idx": 11 if len(knowledge_nodes) > 11 else 4,
            },
        ],
        "chemistry": [
            {
                "question_no": "4",
                "question_type": "choice",
                "stem_latex": "下列离子方程式书写正确的是：$2\\text{Fe}^{3+} + \\text{Cu} = 2\\text{Fe}^{2+} + \\text{Cu}^{2+}$ 等四项判断。",
                "student_answer_summary": "选对答案，电荷守恒与拆写判断准确",
                "max_score": 4.0,
                "obtained_score": 4.0,
                "is_correct": True,
                "error_type": None,
                "ai_analysis": "离子方程式电荷守恒与强弱电解质拆写掌握扎实。",
                "confidence": 0.95,
                "node_idx": 1,
            },
            {
                "question_no": "12",
                "question_type": "choice",
                "stem_latex": "常温下向 $20\\text{ mL } 0.1\\text{ mol}\\cdot\\text{L}^{-1}$ $\\text{CH}_3\\text{COOH}$ 溶液中滴加等浓度 $\\text{NaOH}$ 溶液，判断中性点与半中和点离子浓度大小关系。",
                "student_answer_summary": "电荷守恒列式正确，但物料守恒系数漏乘 2，选错选项",
                "max_score": 4.0,
                "obtained_score": 0.0,
                "is_correct": False,
                "error_type": error_types[3],
                "ai_analysis": "水溶液离子平衡中三大守恒（电荷、物料、质子守恒）联立变形不熟练。",
                "confidence": 0.86,
                "node_idx": 6 if len(knowledge_nodes) > 6 else 2,
            },
            {
                "question_no": "17",
                "question_type": "experiment",
                "stem_latex": "以废旧电池正极材料（含 $\\text{LiCoO}_2$）为原料酸浸还原回收钴盐的工艺流程题，写出加入 $\\text{H}_2\\text{O}_2$ 酸浸的离子方程式并解释调 pH 范围。",
                "figure_desc": "四步无机化工流程图：碱洗→酸浸还原→调pH除杂→沉钴",
                "student_answer_summary": "知道 $\\text{H}_2\\text{O}_2$ 作还原剂，但得失电子配平错误导致方程式扣 3 分，得 9/14 分",
                "max_score": 14.0,
                "obtained_score": 9.0,
                "is_correct": False,
                "error_type": error_types[0],
                "ai_analysis": "化工流程大方向正确，但氧化还原离子方程式电子守恒配平失分，需强化化合价升降法。",
                "confidence": 0.73,
                "node_idx": 9 if len(knowledge_nodes) > 9 else 3,
            },
        ],
        "biology": [
            {
                "question_no": "5",
                "question_type": "choice",
                "stem_latex": "密闭玻璃罩内植物在光照强度变化下的 $\\text{CO}_2$ 吸收速率曲线分析，判断光补偿点移动方向。",
                "figure_desc": "横轴为光照强度，纵轴为净光合速率，标注 A/B/C 三点",
                "student_answer_summary": "把净光合速率混淆为总光合速率，误判 B 点叶肉细胞光合=呼吸",
                "max_score": 4.0,
                "obtained_score": 0.0,
                "is_correct": False,
                "error_type": error_types[3],
                "ai_analysis": "整株植物光补偿点时，叶肉细胞的光合速率必须大于其自身呼吸速率，需区分“整株”与“叶肉细胞”。",
                "confidence": 0.90,
                "node_idx": 2 if len(knowledge_nodes) > 2 else 1,
            },
            {
                "question_no": "16",
                "question_type": "calculation",
                "stem_latex": "某人类单基因遗传病系谱图中，甲病为常染色体隐性遗传，乙病为伴 X 隐性遗传，求 III-2 与正常女性婚配生出两病兼患孩子的概率。",
                "figure_desc": "三代遗传系谱图，II-1 患甲病，II-4 患乙病",
                "student_answer_summary": "独立判断出两种病遗传方式，但求携带者概率时把 $\\frac{2}{3}$ 错算为 $\\frac{1}{2}$，得 6/12 分",
                "max_score": 12.0,
                "obtained_score": 6.0,
                "is_correct": False,
                "error_type": error_types[2],
                "ai_analysis": "系谱图隐性杂合子条件概率（表现正常个体中 $Aa$ 占 $\\frac{2}{3}$）是高频易错点，建议分病拆算后再相乘。",
                "confidence": 0.74,
                "node_idx": 5 if len(knowledge_nodes) > 5 else 2,
            },
        ],
    }

    items = templates.get(subject, templates["math"])
    questions: list[ParsedQuestion] = []
    for idx, item in enumerate(items, start=1):
        questions.append(
            ParsedQuestion(
                order_index=idx,
                question_no=item["question_no"],
                question_type=item["question_type"],
                stem_latex=item["stem_latex"],
                figure_desc=item.get("figure_desc"),
                student_answer_summary=item["student_answer_summary"],
                max_score=item["max_score"],
                obtained_score=item["obtained_score"],
                is_correct=item["is_correct"],
                error_type=item["error_type"],
                ai_analysis=item["ai_analysis"],
                confidence=item["confidence"],
                knowledge_codes=[code_by_idx(item["node_idx"])],
            )
        )

    total_max = sum(q.max_score for q in questions) or expected_total_score
    total_obtained = sum(q.obtained_score for q in questions)
    needs_review = any(q.confidence < 0.8 for q in questions)
    summary = (
        f"已完成《{exam_title}》{STAGE_LABELS.get(stage, stage)}{SUBJECT_LABELS.get(subject, subject)}卷面解析，"
        f"共抽取 {len(questions)} 道关键题（得分 {total_obtained:.1f}/{total_max:.1f}）。"
        f"低置信度题目已标黄，建议老师快速核对得分与知识点标签。"
    )
    return ParsedExamResult(
        total_obtained=total_obtained,
        total_max=total_max,
        summary=summary,
        parser_provider=provider_tag,
        questions=questions,
        needs_review=needs_review,
    )


def score_evidence(q, maximum):
    hits, total, earned = [], 0.0, 0.0
    confidence = float(q.get("confidence") or 0)
    red = q.get("red_score")
    if not isinstance(red, (float, int)) or not 0 <= red <= maximum:
        red = None
    for hit in q.get("rubric") or []:
        status = hit.get("status")
        points = hit.get("points")
        if (
            status not in ("hit", "partial", "miss")
            or not isinstance(points, (int, float))
            or not 0 < points <= maximum
        ):
            return [], red or 0, 0, red
        confidence = min(confidence, float(hit.get("confidence") or 0))
        score = points * {"hit": 1, "partial": 0.5, "miss": 0}[status]
        total += points
        earned += score
        hits.append(
            dict(
                name=str(hit.get("name", "")),
                status=status,
                points=points,
                score=score,
                evidence=str(hit.get("evidence", "")),
            )
        )
    if not hits or abs(total - maximum) > 0.001:
        return hits, red or 0, 0, red
    if red is not None and abs(red - earned) > 0.001:
        confidence = 0
    return hits, round(earned, 2), confidence, red


def sympy_verify_arithmetic(text: str) -> bool | None:
    """Safe zero-sympify dual-channel arithmetic sanity check for equations found in local OCR output."""
    if not text:
        return None
    from app.services.variants import equal

    for match in re.finditer(
        r"([0-9\.\(\)\+\-\*/\^×·÷−－²³⁻¹⁻²⁻³\\frac\{\}\\sqrt√π\s]{2,}=[0-9\.\(\)\+\-\*/\^×·÷−－²³⁻¹⁻²⁻³\\frac\{\}\\sqrt√π\s]{1,})",
        text,
    ):
        expr = match.group(1).strip()
        if "=" not in expr or not any(ch.isdigit() for ch in expr):
            continue
        lhs, rhs = expr.split("=", 1)
        lhs, rhs = lhs.strip(), rhs.strip()
        if not lhs or not rhs:
            continue
        try:
            from app.services.variants import value

            value(lhs)
            value(rhs)
            return bool(equal(lhs, rhs))
        except Exception:
            continue
    return None


def _select_relevant_nodes(
    knowledge_nodes: list[KnowledgeNode],
    context_text: str = "",
    limit: int = 120,
) -> list[KnowledgeNode]:
    """Include all subject+stage nodes up to `limit` (no silent 80-node truncation); rank by relevance if larger."""
    if len(knowledge_nodes) <= limit:
        return knowledge_nodes
    ctx = (context_text or "").lower()
    if not ctx:
        return knowledge_nodes[:limit]

    def _score(n: KnowledgeNode) -> tuple[int, str]:
        hits = 0
        for token in (n.name, n.module, getattr(n, "chapter", "") or ""):
            t = str(token or "").lower()
            if t and t in ctx:
                hits += 3
            elif t:
                hits += sum(1 for ch in set(t) if len(ch.strip()) == 1 and ch in ctx and ord(ch) > 127) // 3
        return (-hits, n.code)

    return sorted(knowledge_nodes, key=_score)[:limit]


def _crop_region_data_url(path: Path, box: list[int] | None) -> str:
    """Crop a normalized [0..1000] exam block from a page image and encode as JPEG data URL."""
    try:
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            w, h = img.size
            if box and len(box) == 4 and w > 0 and h > 0:
                x1 = max(0, min(w - 1, int(round(float(box[0]) * w / 1000))))
                y1 = max(0, min(h - 1, int(round(float(box[1]) * h / 1000))))
                x2 = max(x1 + 1, min(w, int(round(float(box[2]) * w / 1000))))
                y2 = max(y1 + 1, min(h, int(round(float(box[3]) * h / 1000))))
                if x2 - x1 >= 16 and y2 - y1 >= 12:
                    img = img.crop((x1, y1, x2, y2))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=88)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    except Exception:
        return _encode_image_data_url(path)


def _build_two_stage_block_prompt(
    stage: str,
    subject: str,
    knowledge_nodes: list[KnowledgeNode],
    exam_title: str,
    block_index: int,
    page: int,
    box: list[int],
    local_ocr_text: str | None,
    sympy_check: bool | None,
    ocr_provider: str | None,
) -> str:
    stage_cn = STAGE_LABELS.get(stage, stage)
    subject_cn = SUBJECT_LABELS.get(subject, subject)
    error_types = SUBJECT_ERROR_TYPES.get(subject, ["概念理解偏差", "计算失误"])
    selected_nodes = _select_relevant_nodes(knowledge_nodes, f"{exam_title} {local_ocr_text or ''}", limit=120)
    kg_lines = "\n".join(f"- {n.code}: [{n.module}] {n.name}" for n in selected_nodes)
    err_lines = "、".join(error_types)
    ocr_note = (
        f"本地 OCR Sidecar 参考文本（provider={ocr_provider or 'local'}）：\n{local_ocr_text[:1200]}\n"
        f"SymPy 算式核验结果：{sympy_check}\n"
        if local_ocr_text
        else "未启用或未取得本地 OCR 文本；请直接读取图像。\n"
    )
    return f"""你是一位资深中国{stage_cn}{subject_cn}教研员，正在执行「两段式精细阅卷」的单题采分点锚定。
试卷：《{exam_title}》，第 {page} 页，第 {block_index} 个版面题块，版面坐标 box={box}（0-1000 归一化）。
本题块已由版面分析切分并裁剪为上方图片；请只解析这一个题块，不要臆造其他题目。
{ocr_note}
要求：
1. 识别题号、题型 choice/fill/experiment/calculation、题干（LaTeX 用 $...$）、配图说明；
2. 抄录学生作答摘要与卷面已有红笔分 red_score（无则 null），禁止估算总分；
3. 逐项给出采分点 rubric（name/points/status=hit|partial|miss/evidence/confidence），各采分点 points 之和必须等于 max_score；
   若为客观/短填空，请优先用本地 OCR 文本与 SymPy 核验结果交叉确认学生答案，再按确定性判分结果填写 rubric；
4. 从下方标准知识点列表选 1-2 个 code；失分题从错因列表选主要一项；
5. 若这个区域不是有效题目（卷头/说明/空白/纯图），请返回 {{"question": null}}。

【标准知识点列表】：
{kg_lines}

【学科错因列表】：{err_lines}

严格只输出一个 JSON 对象：
{{"question": {{
  "question_no": "1", "question_type": "choice", "stem_latex": "...", "figure_desc": null,
  "student_answer_summary": "...", "max_score": 5.0, "red_score": null,
  "rubric": [{{"name":"采分点","points":5.0,"status":"hit","evidence":"...","confidence":0.92}}],
  "is_correct": true, "error_type": null, "ai_analysis": "...", "confidence": 0.92,
  "knowledge_codes": ["{knowledge_nodes[0].code if knowledge_nodes else 'SM-01'}"]
}}}}"""


def _raw_question_to_parsed(
    q: dict[str, Any],
    order_index: int,
    valid_codes: set[str],
    page: int | None,
    fallback_box: list[int] | None,
    local_ocr_ans: str | None,
) -> ParsedQuestion:
    codes = list(dict.fromkeys(c for c in (q.get("knowledge_codes") or []) if c in valid_codes))
    max_s = float(q.get("max_score", 5.0) or 5.0)
    hits, obt_s, conf, red = score_evidence(q, max_s)
    if not hits and not q.get("rubric"):
        raw_conf = float(q.get("confidence") or 0.0)
        if red is not None:
            # Real graded paper with teacher red-pen mark but no printed rubric
            obt_s = round(float(red), 2)
            conf = min(raw_conf or 0.82, 0.85)
        elif isinstance(q.get("obtained_score"), (int, float)):
            # Unmarked student paper pre-graded by VLM -> preserve score, cap confidence for teacher review
            obt_s = max(0.0, min(max_s, float(q.get("obtained_score"))))
            conf = min(raw_conf or 0.72, 0.78)

    def _parse_box(raw_b: Any) -> list[int] | None:
        if isinstance(raw_b, list) and len(raw_b) == 4:
            try:
                vals = [max(0, min(1000, int(round(float(v))))) for v in raw_b]
                if vals[0] < vals[2] and vals[1] < vals[3]:
                    return vals
            except (TypeError, ValueError):
                return None
        return None

    box = list(fallback_box) if fallback_box else _parse_box(q.get("box"))
    fig_box = _parse_box(q.get("figure_box"))
    if box and fig_box:
        box = [min(box[0], fig_box[0]), min(box[1], fig_box[1]), max(box[2], fig_box[2]), max(box[3], fig_box[3])]
    elif fig_box and not box:
        box = fig_box
    if not (isinstance(page, int) and 1 <= page <= 6 and box):
        page = box = None
    if not 0 <= obt_s <= max_s <= 10000 or max_s <= 0:
        raise ValueError("分值越界")
    is_corr = abs(obt_s - max_s) < 0.01
    conf = conf if codes else 0.0
    q_audit = audit_question_record(
        obtained_score=obt_s,
        max_score=max_s,
        confidence=conf,
        red_score=red,
        rubric_hits=hits,
        vlm_answer=str(q.get("student_answer_summary", "")),
        local_ocr_answer=local_ocr_ans,
        question_type=str(q.get("question_type", "calculation")),
    )
    if any(f.get("severity") == "high" for f in q_audit):
        conf = min(conf, 0.72)
    return ParsedQuestion(
        order_index=order_index,
        question_no=str(q.get("question_no", order_index)),
        question_type=str(q.get("question_type", "calculation")),
        stem_latex=str(q.get("stem_latex", "")),
        figure_desc=q.get("figure_desc"),
        student_answer_summary=str(q.get("student_answer_summary", "")),
        max_score=max_s,
        obtained_score=obt_s,
        is_correct=is_corr,
        error_type=None if is_corr else q.get("error_type"),
        ai_analysis=str(q.get("ai_analysis", "")),
        confidence=max(0.0, min(1.0, conf)),
        knowledge_codes=codes,
        rubric=hits,
        page=page,
        box=box,
        red_score=red,
    )


def _parse_exam_two_stage(
    image_paths: list[Path],
    stage: str,
    subject: str,
    knowledge_nodes: list[KnowledgeNode],
    exam_title: str,
    expected_total_score: float,
    api_key: str,
    base_url: str,
    model: str,
) -> ParsedExamResult | None:
    """Two-stage pipeline: layout segmented blocks + local OCR/SymPy pre-check + per-block concurrent VLM."""
    settings = get_settings()
    valid_codes = {n.code for n in knowledge_nodes}
    max_blocks = max(1, int(getattr(settings, "TWO_STAGE_MAX_BLOCKS_PER_PAGE", 16) or 16))
    jobs: list[dict[str, Any]] = []
    for page_idx, path in enumerate(image_paths, start=1):
        try:
            blocks = detect_question_regions_file(path, max_blocks=max_blocks)
        except Exception:
            blocks = []
        if not blocks:
            blocks = [{"box": [18, 18, 982, 982], "order": 1}]
        for b in blocks[:max_blocks]:
            box = b.get("box")
            if not (isinstance(box, list) and len(box) == 4):
                continue
            local_text: str | None = None
            provider_name: str | None = None
            try:
                ocr_res = recognize_crop_local(path, box=box, timeout=4.0)
                if ocr_res and ocr_res.get("text"):
                    local_text = str(ocr_res["text"]).strip()
                    provider_name = str(ocr_res.get("provider") or "local")
            except Exception:
                local_text = None
            jobs.append(
                {
                    "page": page_idx,
                    "order": int(b.get("order", len(jobs) + 1)),
                    "box": box,
                    "path": path,
                    "local_text": local_text,
                    "ocr_provider": provider_name,
                    "sympy_check": sympy_verify_arithmetic(local_text or ""),
                    "block_index": len(jobs) + 1,
                }
            )
    if not jobs:
        return None

    def _run_block(job: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
        import time

        prompt = _build_two_stage_block_prompt(
            stage,
            subject,
            knowledge_nodes,
            exam_title,
            job["block_index"],
            job["page"],
            job["box"],
            job["local_text"],
            job["sympy_check"],
            job["ocr_provider"],
        )
        data_url = _crop_region_data_url(job["path"], job["box"])
        last_err: str | None = None
        backoff_delays = (0.35, 0.9)
        for attempt in range(3):
            try:
                client = OpenAI(api_key=api_key, base_url=base_url, timeout=90.0)
                resp = client.chat.completions.create(
                    model=model,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": data_url}},
                            ],
                        }
                    ],
                    temperature=0.1,
                )
                raw_text = resp.choices[0].message.content or ""
                data = _extract_json_block(raw_text)
                if not isinstance(data, dict):
                    last_err = "输出非 JSON 对象"
                else:
                    q = data.get("question")
                    if q is None and ("stem_latex" in data or "question_no" in data):
                        q = data
                    if "question" in data and q is None:
                        return job, None, None  # explicit non-question region
                    if isinstance(q, dict) and q:
                        return job, q, None
                    last_err = "题目数据不完整"
            except Exception as exc:  # keep other blocks alive and retry transient failures
                last_err = f"{type(exc).__name__}: {exc}"
            if attempt < len(backoff_delays):
                time.sleep(backoff_delays[attempt])
        return job, None, last_err or "题目块识别失败"

    concurrency = max(1, min(int(getattr(settings, "TWO_STAGE_CONCURRENCY", 4) or 4), len(jobs)))
    outcomes: list[tuple[dict[str, Any], dict[str, Any] | None, str | None]] = []
    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="exam-block") as pool:
        futures = [pool.submit(_run_block, job) for job in jobs]
        for fut in as_completed(futures):
            outcomes.append(fut.result())
    outcomes.sort(key=lambda item: (item[0]["page"], item[0]["order"], item[0]["block_index"]))

    parsed: list[ParsedQuestion] = []
    failures: list[str] = []
    for job, raw_q, err in outcomes:
        ref = f"第{job['page']}页第{job['order']}块（坐标 {job['box']}）"
        if not raw_q:
            if err:
                failures.append(ref)
            continue
        try:
            pq = _raw_question_to_parsed(
                raw_q,
                len(parsed) + 1,
                valid_codes,
                job["page"],
                job["box"],
                job["local_text"],
            )
            parsed.append(pq)
        except Exception:
            failures.append(ref)
    if not parsed and not failures:
        return None
    sum_obt = round(sum(q.obtained_score for q in parsed), 2)
    sum_max = round(sum(q.max_score for q in parsed), 2)
    total_max = sum_max or expected_total_score
    needs_review = bool(failures) or any(q.confidence < 0.8 for q in parsed)
    ocr_used = any(job.get("local_text") for job in jobs)
    summary = (
        f"已完成《{exam_title}》两段式精细解析：版面切块 {len(jobs)} 个，识别有效题目 {len(parsed)} 道"
        f"（得分 {sum_obt:.1f}/{sum_max:.1f}）。"
        + ("客观/短填空已结合本地 OCR 与 SymPy 双通道交叉核验。" if ocr_used else "建议对低置信度题目快速复核。")
    )
    if failures:
        summary = f"识别未完成，{'、'.join(failures)}未能解析。请核对原图后重试。"
        total_max = expected_total_score
    return ParsedExamResult(
        failed_blocks=failures,
        total_obtained=sum_obt,
        total_max=total_max,
        summary=summary,
        parser_provider=f"vlm-two-stage:{model}" + ("+local-ocr" if ocr_used else ""),
        questions=parsed,
        needs_review=needs_review,
    )


def parse_exam_images(
    image_paths: list[Path],
    stage: str,
    subject: str,
    knowledge_nodes: list[KnowledgeNode],
    exam_title: str,
    expected_total_score: float = 100.0,
    base_url_override: str | None = None,
    model_override: str | None = None,
    force_demo: bool = False,
) -> ParsedExamResult:
    """
    Pluggable Vision LLM exam parser.
    Uses OpenAI-compatible multimodal endpoint (e.g., Alibaba Cloud Bailian Qwen-VL / Gemini / GLM-4V).
    Falls back gracefully to subject-authentic demo output if force_demo=True or API fails when VISION_FALLBACK_DEMO=True.
    """
    settings = get_settings()
    from app.services.ai_providers import resolve_provider_runtime

    _, base_url, api_key, model = resolve_provider_runtime(
        base_url_override=base_url_override,
        model_override=model_override,
    )

    if len(image_paths) > 6:
        raise PageLimitError()
    if force_demo or not api_key or not image_paths:
        return _build_demo_parse_result(
            stage=stage,
            subject=subject,
            knowledge_nodes=knowledge_nodes,
            exam_title=exam_title,
            expected_total_score=expected_total_score,
            provider_tag="demo-mode",
        )

    try:
        if getattr(settings, "TWO_STAGE_PARSE", True):
            try:
                two_stage = _parse_exam_two_stage(
                    image_paths,
                    stage,
                    subject,
                    knowledge_nodes,
                    exam_title,
                    expected_total_score,
                    api_key,
                    base_url,
                    model,
                )
                if two_stage is not None:
                    return two_stage
            except Exception:
                # Any layout/two-stage failure gracefully falls through to the whole-page VLM parser
                pass

        prompt = _build_prompt(stage, subject, knowledge_nodes, exam_title, expected_total_score)
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for img_path in image_paths:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": _encode_image_data_url(img_path)},
                }
            )
        valid_codes = {n.code for n in knowledge_nodes}
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=90.0)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": content}],
            temperature=0.1,
        )
        raw_text = resp.choices[0].message.content or ""
        data = _extract_json_block(raw_text)

        parsed_questions: list[ParsedQuestion] = []
        for idx, q in enumerate(data.get("questions", []), start=1):
            codes = list(dict.fromkeys(c for c in (q.get("knowledge_codes") or []) if c in valid_codes))

            max_s = float(q.get("max_score", 5.0) or 5.0)
            hits, obt_s, conf, red = score_evidence(q, max_s)
            if not hits and not q.get("rubric"):
                raw_conf = float(q.get("confidence") or 0.0)
                if red is not None:
                    obt_s = round(float(red), 2)
                    conf = min(raw_conf or 0.82, 0.85)
                elif isinstance(q.get("obtained_score"), (int, float)):
                    obt_s = max(0.0, min(max_s, float(q.get("obtained_score"))))
                    conf = min(raw_conf or 0.72, 0.78)
            page = q.get("page")
            if isinstance(page, float) and page.is_integer():
                page = int(page)

            def _parse_box(raw_b):
                if isinstance(raw_b, list) and len(raw_b) == 4:
                    try:
                        vals = [max(0, min(1000, int(round(float(v))))) for v in raw_b]
                        if vals[0] < vals[2] and vals[1] < vals[3]:
                            return vals
                    except (TypeError, ValueError):
                        return None
                return None

            box = _parse_box(q.get("box"))
            fig_box = _parse_box(q.get("figure_box"))
            if box and fig_box:
                box = [min(box[0], fig_box[0]), min(box[1], fig_box[1]), max(box[2], fig_box[2]), max(box[3], fig_box[3])]
            elif fig_box and not box:
                box = fig_box

            if not (isinstance(page, int) and 1 <= page <= len(image_paths) and box):
                page = box = None

            # OpenCV local layout fallback (MinerU/PaddleOCR-style) when VLM omits box on a figure question
            if box is None and q.get("figure_desc") and image_paths:
                try:
                    auto_regions = detect_figure_regions_file(image_paths[0], max_regions=6)
                    if auto_regions:
                        pick_idx = min(idx - 1, len(auto_regions) - 1)
                        page = 1
                        box = auto_regions[pick_idx]["box"]
                except Exception:
                    pass
            if not 0 <= obt_s <= max_s <= 10000 or max_s <= 0:
                raise ValueError("分值越界")
            is_corr = obt_s == max_s
            conf = conf if codes else 0
            # 4-Fold Cross-Validation right after VLM parsing (Fold 1 red vs rubric + Fold 3 optional local OCR dual-channel)
            local_ocr_ans: str | None = None
            if page and box and str(q.get("question_type", "")) in ("fill", "choice") and 1 <= page <= len(image_paths):
                ocr_res = recognize_crop_local(image_paths[page - 1], box=box)
                if ocr_res and ocr_res.get("text"):
                    local_ocr_ans = ocr_res["text"]
            q_audit = audit_question_record(
                obtained_score=obt_s,
                max_score=max_s,
                confidence=conf,
                red_score=red,
                rubric_hits=hits,
                vlm_answer=str(q.get("student_answer_summary", "")),
                local_ocr_answer=local_ocr_ans,
                question_type=str(q.get("question_type", "calculation")),
            )
            if any(f["severity"] == "high" for f in q_audit):
                conf = min(conf, 0.72)
            parsed_questions.append(
                ParsedQuestion(
                    order_index=idx,
                    question_no=str(q.get("question_no", idx)),
                    question_type=str(q.get("question_type", "calculation")),
                    stem_latex=str(q.get("stem_latex", "")),
                    figure_desc=q.get("figure_desc"),
                    student_answer_summary=str(q.get("student_answer_summary", "")),
                    max_score=max_s,
                    obtained_score=obt_s,
                    is_correct=is_corr,
                    error_type=None if is_corr else q.get("error_type"),
                    ai_analysis=str(q.get("ai_analysis", "")),
                    confidence=max(0.0, min(1.0, conf)),
                    knowledge_codes=codes,
                    rubric=hits,
                    page=page,
                    box=box,
                    red_score=red,
                )
            )

        if not parsed_questions:
            raise ValueError("Model returned empty questions array")

        sum_obt = sum(q.obtained_score for q in parsed_questions)
        sum_max = sum(q.max_score for q in parsed_questions)
        total_obtained = float(data["total_obtained"]) if data.get("total_obtained") is not None else sum_obt
        total_max = float(data.get("total_max", sum_max) or sum_max)
        score_mismatch = abs(total_obtained - sum_obt) > 0.01 or abs(total_max - sum_max) > 0.01
        if score_mismatch:
            for question in parsed_questions:
                question.confidence = min(question.confidence, 0.79)
        needs_review = score_mismatch or any(q.confidence < 0.8 for q in parsed_questions)

        return ParsedExamResult(
            total_obtained=total_obtained,
            total_max=total_max,
            summary=str(data.get("summary", "AI 已完成卷面识别与薄弱点挂载。")),
            parser_provider=f"vlm:{model}",
            questions=parsed_questions,
            needs_review=needs_review,
        )
    except Exception as exc:
        if settings.VISION_FALLBACK_DEMO:
            return _build_demo_parse_result(
                stage=stage,
                subject=subject,
                knowledge_nodes=knowledge_nodes,
                exam_title=exam_title,
                expected_total_score=expected_total_score,
                provider_tag=f"demo-fallback({type(exc).__name__})",
            )
        raise


def test_vision_connection(
    base_url_override: str | None = None, model_override: str | None = None
) -> dict[str, Any]:
    """Quick lightweight connectivity check for the configured Vision LLM endpoint."""
    from app.services.ai_providers import resolve_provider_runtime

    _, base_url, api_key, model = resolve_provider_runtime(
        base_url_override=base_url_override,
        model_override=model_override,
    )

    if not api_key:
        return {
            "ok": False,
            "base_url": base_url,
            "model": model,
            "message": "当前供应商未配置 API Key，请在后端 .env 或桌面 recognition.env 中配置后再测试",
        }

    try:
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=15.0)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "请回复 OK"}],
            max_tokens=10,
        )
        reply = (resp.choices[0].message.content or "").strip()
        return {"ok": True, "base_url": base_url, "model": model, "message": f"连接成功，模型响应：{reply}"}
    except Exception as exc:
        return {
            "ok": False,
            "base_url": base_url,
            "model": model,
            "message": f"连接失败：{type(exc).__name__}: {exc}",
        }
