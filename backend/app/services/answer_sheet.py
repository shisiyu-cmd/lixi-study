"""Typst answer sheets. Dimensions are in mm and refer to a single printed panel."""

from __future__ import annotations

from contextlib import closing
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import pypdfium2 as pdfium
import qrcode
import typst

from app.services.print_layout import normalize_spacing, page_setup, resolve_sheet_size

_SHEET_PDFIUM_LOCK = Lock()


def _sheet_page_count(pdf_bytes: bytes) -> int:
    with _SHEET_PDFIUM_LOCK, closing(pdfium.PdfDocument(pdf_bytes)) as doc:
        return len(doc)


def calc_essay_box_mm(item: dict) -> int:
    points = int(item.get("points") or 10)
    count = len(item.get("sub_questions") or [])
    if points <= 6 and count <= 1:
        height = 85
    elif points <= 10 and count <= 2:
        height = 120
    elif points <= 13:
        height = 160
    elif points <= 15:
        height = 195
    else:
        height = 225
    if count >= 3:
        height = max(height, 155 + (count - 2) * 22)
    if item.get("figure_svg"):
        height += 14
    return min(246, max(85, height))


def _literal(value, limit=44):
    text = " ".join(str(value).split())
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return '#"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _header(paper, sid, root: Path):
    if getattr(paper, "token", None):
        qrcode.make(paper.token).save(root / "code.png")
        barcode = (
            '#grid(columns: (19mm, 1fr), align: center + horizon, image("code.png", width: 18mm), [卷号二维码（请勿污染折叠）#linebreak()学生 ID：'
            + _literal(sid, 12)
            + "])"
        )
    else:
        barcode = "贴条形码区（正面朝上，切勿贴出虚线框外）"
    return f"""
#block(width: 100%, stroke: 1pt, inset: 2.8mm, breakable: false)[
  #grid(columns: (1.12fr, 1fr), column-gutter: 6mm, align: horizon, [
    #text(size: 15pt, weight: "bold")[标准答题卡]
    #v(1.5mm)
    #text(size: 9pt, weight: "bold")[{_literal(paper.exam.title)}]
    #v(1.3mm)
    #text(size: 8pt)[满分 {paper.total_score:g} 分 · 卷号 {_literal(paper.id)} · 学生 ID {_literal(sid, 12)}]
    #v(2mm)
    #grid(columns: (1fr, 1fr, 1fr), [姓名 #line(length: 18mm)], [班级 #line(length: 18mm)], [座位号 #line(length: 15mm)])
    #v(1.7mm)
    #block(width: 100%, height: 22mm, radius: 1mm, stroke: (thickness: 0.55pt, dash: "dashed"))[
      #align(center + horizon)[{barcode}]
    ]
    #v(1.5mm)
    #text(size: 7.5pt)[1. 客观题须用 2B 铅笔将对应信息点涂满涂黑。2. 主观题须用 0.5mm 黑色签字笔在黑色矩形边框内作答，超出区域无效。3. 保持卡面清洁，勿折叠破损。]
  ], [
    #align(center)[*准考证号填涂区（8 位数字）*]
    #v(1mm)
    #align(center, grid(columns: (8.5mm,) * 8, rows: (7mm,) + (4.5mm,) * 10, align: center + horizon,
      ..range(8).map(i => block(width: 8.5mm, height: 7mm, stroke: 0.5pt, inset: 0.4mm, align(left + top, text(size: 5pt, fill: luma(125), str(i+1))))),
      ..range(80).map(i => bubble(str(calc.floor(i/8)), w: 6.2mm, h: 3.4mm))))
    #v(1.2mm)
    #align(center)[缺考标记 #box(width: 5mm, height: 3mm, stroke: 0.6pt) #text(size: 7.5pt)[（监考员用 2B 铅笔填涂）]]
  ])
]
"""


def _choice_group(rows):
    lines = []
    for i, item in rows:
        multi = (
            "#box(fill: black, inset: 1pt)[#text(fill: white)[多]]"
            if item.get("question_kind") == "multi_choice"
            else ""
        )
        boxes = ", ".join(
            f'bubble("{c}")'
            for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[: len(item["choices"])]
        )
        lines.append(
            f"#grid(columns: (11mm, 9mm, 1fr), rows: 6.8mm, align: center + horizon, [*{i}.*], [{multi}], stack(dir: ltr, spacing: 4mm, {boxes}))"
        )
    title = (
        f"第 {rows[0][0]}–{rows[-1][0]} 题" if len(rows) > 1 else f"第 {rows[0][0]} 题"
    )
    return (
        "#block(width: 100%, stroke: 0.7pt)[#band["
        + title
        + "]\n"
        + "\n".join(lines)
        + "]"
    )


def _part_label(index, part):
    return _literal(part.get("label") or f"({index})", 10)


def _fill_rows(rows, *, fill_scale: float = 1.0):
    pending = None
    for i, item in rows:
        parts = item.get("sub_questions") or []
        exam = item.get("question_kind") == "experiment"
        title = f"{i}. {'实验探究' if exam else '多空填空' if parts else '填空题'}（{item.get('points', 5)} 分）"
        long = item.get("kind") == "text" or re.search(
            "说明|理由|简述|方程式|设计", item.get("stem", "")
        )
        if not parts and not exam and not long:
            if pending is None:
                pending = title
            else:
                yield f"#short-pair[{pending}][{title}]"
                pending = None
            continue
        if pending:
            yield f"#short-pair[{pending}][]"
            pending = None
        if not parts:
            bh = max(20, round(28 * fill_scale))
            yield f"#block(width: 100%, height: {bh}mm, breakable: false)[*{title}* #rules(2)]"
            continue
        # Split only exceptionally long experiments and repeat the question number.
        group, height, continuation = [], 0, ""
        for n, part in enumerate(parts, 1):
            label = _part_label(n, part) + f"（{int(part.get('points') or 1)} 分）"
            prompt = str(part.get("prompt") or "")
            if re.search("画|作图|连线|光路|示意图", prompt):
                h = max(28, round(42 * fill_scale))
                rh = max(26, h - 2)
                content = f"#rect(width: 100%, height: {rh}mm, stroke: 0.5pt + luma(140), inset: 2mm)[#text(fill: luma(135))[（本题作图区）]]"
            elif (
                part.get("kind") in ("number", "formula")
                and len(str(part.get("answer") or "")) <= 16
                and not re.search("理由|说明|原因|设计|简述|方程式|如何|电路", prompt)
            ):
                h, content = max(10, round(13 * fill_scale)), "#rules(1)"
            else:
                h, content = max(18, round(26 * fill_scale)), "#rules(2)"
            if height + h > 235:
                yield _experiment(title + continuation, group)
                group, height, continuation = [], 0, "（续）"
            group.append(
                f"#grid(columns: (32mm, 1fr), rows: {h}mm, align: horizon, [{label}], [{content}])"
            )
            height += h
        yield _experiment(title + continuation, group)
    if pending:
        yield f"#short-pair[{pending}][]"


def _experiment(title, rows):
    return (
        "#block(width: 100%, stroke: 0.8pt, breakable: false)[#band["
        + title
        + "]\n#pad(x: 3mm, bottom: 1mm)[\n"
        + "\n".join(rows)
        + "]]"
    )


def _essay(
    i,
    item,
    *,
    essay_scale: float = 1.0,
    min_essay: int = 85,
    line_gap: float = 9.5,
    sketch_h: int = 26,
):
    raw_h = calc_essay_box_mm(item)
    h = raw_h if essay_scale >= 0.999 else max(min_essay, int(round(raw_h * essay_scale)))
    parts = item.get("sub_questions") or []
    summary = "  ".join(
        f"{_part_label(n, part)} {int(part.get('points') or 1)}分"
        for n, part in enumerate(parts, 1)
    )
    if len(parts) > 6 or len(summary) > 46:
        summary = f"共 {len(parts)} 小问"
    band_h = 8 if essay_scale < 0.7 else 9
    show_sketch = bool(item.get("figure_svg")) and sketch_h > 0
    top = band_h + (sketch_h + 2 if show_sketch else 0)
    count = max(2, int((h - top - 3) / line_gap))
    hints = {
        int(idx * count / len(parts)): _part_label(idx + 1, part)
        for idx, part in enumerate(parts)
    }
    lines = [
        f"#block(width: 100%, height: {h}mm, breakable: false, stroke: 1.1pt)[",
        f"#band(h: {band_h}mm)[*{i}. 解答题（{item.get('points', 10)} 分）*　#text(size: 8pt)[{summary}] #h(1fr) 请在边框内作答]",
        "#for corner in (left+top, right+top, left+bottom, right+bottom) {place(corner, rect(width: 3.5mm, height: 3.5mm, fill: black))}",
    ]
    if show_sketch:
        lines.append(
            f'#pad(x: 5mm, y: 1mm)[#rect(width: 100%, height: {sketch_h}mm, inset: 2mm, stroke: (thickness: 0.45pt, paint: luma(180), dash: "dashed"))[#text(fill: luma(150))[草图 / 受力与辅助线作图区（可选用）]]]'
        )
    for j in range(count):
        lines.append(
            f"#place(left + top, dy: {top + (j + 1) * line_gap:.1f}mm, dx: 3%, line(length: 94%, stroke: 0.35pt + luma(215)))"
        )
        if j in hints:
            lines.append(
                f"#place(left + top, dy: {top + j * line_gap + 2.5:.1f}mm, dx: 3%, text(size: 8pt, fill: luma(170))[{hints[j]}])"
            )
    lines.append("]")
    return "\n".join(lines)


def _components(rule_h: float = 10.0, short_h: float = 15.0) -> str:
    return f"""
#set text(size: 9pt, fill: black)
#set par(leading: 0.45em, spacing: 0pt)
#set block(above: 0pt, below: 0pt)
#let bubble(label, w: 7mm, h: 3.8mm) = block(width: w, height: h, stroke: 0.55pt, align(center + horizon, text(size: 8pt, label)))
#let band(body, h: 6mm) = block(width: 100%, height: h, fill: luma(242), inset: (x: 5mm), stroke: (bottom: 0.45pt), align(horizon, body))
#let rules(n) = stack(dir: ttb, ..range(n).map(i => block(width: 100%, height: {rule_h}mm, stroke: (bottom: 0.5pt + luma(95)))))
#let short-pair(a,b) = block(width: 100%, breakable: false, height: {short_h}mm, grid(columns: (1fr, 1fr), gutter: 6mm,
  [*#a* #rules(1)], if b != [] [*#b* #rules(1)] else []))
#let heading(body) = block(sticky: true, fill: black, width: 100%, inset: (x: 3mm,y: 2mm), text(fill: white, weight: "bold", body))
"""


def compile_answer_sheet_typst_pdf(paper, sid: str, layout: str = "a4_single", spacing: str = "writing") -> bytes:
    choices, blanks, essays = [], [], []
    for i, item in enumerate(paper.items, 1):
        if item.get("choices"):
            choices.append((i, item))
        elif (
            item.get("kind") == "manual"
            or item.get("question_kind") == "essay_multi_part"
        ):
            essays.append((i, item))
        else:
            blanks.append((i, item))

    is_a3 = resolve_sheet_size(layout) == "a3"
    spacing_mode = normalize_spacing(spacing)
    # Two-tier sheet spacing: writing preserves generous answering boxes (never collapsing sketch/lines unnecessarily);
    # compact trims box heights to minimize total physical sheets while preserving exact OMR bubble dimensions.
    if is_a3:
        if spacing_mode == "writing":
            profiles = [
                dict(essay_scale=1.0, min_essay=84, line_gap=9.5, sketch_h=26, fill_scale=1.0, rule_h=10.0, short_h=15.0, gap_mm=2.5, gutter_mm=16),
                dict(essay_scale=0.80, min_essay=74, line_gap=8.8, sketch_h=22, fill_scale=0.92, rule_h=9.0, short_h=14.0, gap_mm=2.2, gutter_mm=14.5),
                dict(essay_scale=0.64, min_essay=64, line_gap=8.0, sketch_h=18, fill_scale=0.84, rule_h=8.2, short_h=13.0, gap_mm=1.8, gutter_mm=13),
                dict(essay_scale=0.50, min_essay=56, line_gap=7.4, sketch_h=14, fill_scale=0.76, rule_h=7.6, short_h=12.0, gap_mm=1.4, gutter_mm=11.5),
                dict(essay_scale=0.38, min_essay=48, line_gap=6.8, sketch_h=0, fill_scale=0.68, rule_h=7.0, short_h=11.0, gap_mm=1.1, gutter_mm=10.5),
            ]
        else:
            profiles = [
                dict(essay_scale=0.68, min_essay=64, line_gap=8.2, sketch_h=18, fill_scale=0.84, rule_h=8.4, short_h=13.0, gap_mm=1.8, gutter_mm=13),
                dict(essay_scale=0.52, min_essay=54, line_gap=7.4, sketch_h=12, fill_scale=0.76, rule_h=7.6, short_h=12.0, gap_mm=1.4, gutter_mm=11.5),
                dict(essay_scale=0.38, min_essay=46, line_gap=6.8, sketch_h=0, fill_scale=0.68, rule_h=6.8, short_h=10.8, gap_mm=1.1, gutter_mm=10),
            ]
    else:
        if spacing_mode == "writing":
            profiles = [
                dict(essay_scale=1.0, min_essay=88, line_gap=9.5, sketch_h=26, fill_scale=1.0, rule_h=10.0, short_h=15.0, gap_mm=2.6, gutter_mm=18),
                dict(essay_scale=0.84, min_essay=76, line_gap=8.8, sketch_h=22, fill_scale=0.90, rule_h=9.0, short_h=13.8, gap_mm=2.1, gutter_mm=16),
            ]
        else:
            profiles = [
                dict(essay_scale=0.72, min_essay=66, line_gap=8.2, sketch_h=18, fill_scale=0.84, rule_h=8.4, short_h=13.0, gap_mm=1.8, gutter_mm=16),
                dict(essay_scale=0.56, min_essay=56, line_gap=7.4, sketch_h=12, fill_scale=0.76, rule_h=7.6, short_h=11.8, gap_mm=1.4, gutter_mm=14),
            ]

    def _compile_sheet(root: Path, hdr: str, prof: dict) -> tuple[bytes, int]:
        blocks = [hdr]
        numbers = iter("一二三")
        if choices:
            blocks.append(
                f"#heading[{next(numbers)}、选择题　#text(size: 8pt)[单选、多选均用 2B 铅笔规范填涂，标“多”为多选题]]"
            )
            for start in range(0, len(choices), 10):
                groups = [_choice_group(choices[start : start + 5])]
                if start + 5 < len(choices):
                    groups.append(_choice_group(choices[start + 5 : start + 10]))
                blocks.append(
                    "#block(width: 100%, breakable: false)[#grid(columns: (1fr, 1fr), gutter: 5mm, "
                    + ", ".join("[" + g + "]" for g in groups)
                    + ")]"
                )
        if blanks:
            blocks.append(
                f"#heading[{next(numbers)}、填空与实验探究题　#text(size: 8pt)[请在对应题号横线上规范书写公式、单位或结论]]"
            )
            blocks.extend(_fill_rows(blanks, fill_scale=float(prof["fill_scale"])))
        if essays:
            blocks.append(
                f"#heading[{next(numbers)}、解答题　#text(size: 8pt)[请在黑色矩形边框内写出必要的文字说明、方程式和重要演算步骤，超出边框无效]]"
            )
            blocks.extend(
                _essay(
                    i,
                    item,
                    essay_scale=float(prof["essay_scale"]),
                    min_essay=int(prof["min_essay"]),
                    line_gap=float(prof["line_gap"]),
                    sketch_h=int(prof["sketch_h"]),
                )
                for i, item in essays
            )
        body = f"\n#v({prof['gap_mm']}mm)\n".join(blocks)
        if is_a3:
            body = f"#columns(2, gutter: {prof['gutter_mm']}mm)[\n" + body + "\n]"
        path = root / "sheet.typ"
        path.write_text(
            page_setup(layout, sheet=True)
            + _components(float(prof["rule_h"]), float(prof["short_h"]))
            + body,
            encoding="utf-8",
        )
        pdf_bytes = typst.compile(str(path))
        return pdf_bytes, _sheet_page_count(pdf_bytes)

    with TemporaryDirectory() as folder:
        root = Path(folder)
        hdr = _header(paper, sid, root)
        if is_a3:
            last_pdf = b""
            for idx, prof in enumerate(profiles):
                pdf_bytes, pages = _compile_sheet(root, hdr, prof)
                last_pdf = pdf_bytes
                if idx == len(profiles) - 1 or pages <= 2:
                    return last_pdf
            return last_pdf
        # A4 answer sheet: if base profile hits an odd page count >= 3, check if gentler step-down saves a physical sheet
        pdf0, p0 = _compile_sheet(root, hdr, profiles[0])
        if p0 >= 3 and p0 % 2 == 1 and len(profiles) > 1:
            pdf1, p1 = _compile_sheet(root, hdr, profiles[1])
            if p1 <= p0 - 1:
                return pdf1
        return pdf0
