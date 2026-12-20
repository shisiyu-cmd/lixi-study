"""Printable A4 answer sheets with four alignment marks, adaptive OMR scanning, and LaTeX PDF/Word export."""

import io
import cv2
import numpy as np
import qrcode
import zxingcpp
from PIL import Image, ImageDraw, ImageFont

from app.services.grading import explanation
from app.services.typeset import build_word_docx, compile_exam_typst_pdf, section_notes

W, H = 1240, 1754
CORNERS = [(70, 70), (1170, 70), (1170, 1684), (70, 1684)]


def centers(i):
    return [(325 + 185 * j, 460 + 55 * i) for j in range(4)]


def card(paper, sid):
    img = Image.new("L", (W, H), 255)
    draw = ImageDraw.Draw(img)
    for x, y in CORNERS:
        draw.rectangle([x - 18, y - 18, x + 18, y + 18], fill=0)
    qr = qrcode.make(paper.token).convert("L").resize((280, 280), Image.Resampling.NEAREST)
    img.paste(qr, (820, 100))
    font = ImageFont.load_default(size=34)
    draw.text((150, 155), f"SID   {sid}", font=font, fill=0)
    draw.text((150, 225), f"PAPER    {paper.id}", font=font, fill=0)
    draw.text((150, 295), "NAME    ___________________", font=font, fill=0)
    for j, (x, _) in enumerate(centers(0)):
        draw.text((x, 385), "ABCD"[j], font=font, fill=0, anchor="mm")
    for i in range(len(paper.items)):
        y = centers(i)[0][1]
        draw.text((160, y), str(i + 1), font=font, fill=0, anchor="mm")
        for x, _ in centers(i):
            draw.ellipse((x - 19, y - 19, x + 19, y + 19), outline=0, width=3)
    return img


def _decode_qr_robust(crop: np.ndarray) -> str:
    """Try direct zxingcpp, CLAHE-enhanced, adaptive-binarized, and OpenCV QRCodeDetector fallbacks."""
    for candidate in (
        crop,
        cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(crop),
        cv2.adaptiveThreshold(crop, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10),
    ):
        barcode = zxingcpp.read_barcode(candidate, formats=zxingcpp.BarcodeFormat.QRCode)
        if barcode and barcode.text:
            return barcode.text
        text, _, _ = cv2.QRCodeDetector().detectAndDecode(candidate)
        if text:
            return text
    return ""


def scan(data):
    """
    Perspective-align A4 OMR sheet and detect bubble marks using local row-adaptive contrast
    thresholding so real phone photos under dim/uneven lighting scan reliably.
    """
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError("无效图片")
    h, w = img.shape
    binary = cv2.adaptiveThreshold(img, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 61, 15)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    marks = []
    for c in contours:
        x, y, b, d = cv2.boundingRect(c)
        if 0.012 * w < b < 0.065 * w and 0.7 < b / d < 1.4 and cv2.contourArea(c) > 0.7 * b * d:
            marks.append((x + b / 2, y + d / 2))
    if len(marks) < 4:
        raise ValueError("请保留四角定位块")
    corners = [
        min(marks, key=lambda pt: (pt[0] - x) ** 2 + (pt[1] - y) ** 2)
        for x, y in [(0, 0), (w, 0), (w, h), (0, h)]
    ]
    if len(set(corners)) != 4:
        raise ValueError("定位失败")
    mat = cv2.getPerspectiveTransform(np.float32(corners), np.float32(CORNERS))
    aligned = cv2.warpPerspective(img, mat, (W, H))

    crop = aligned[90:390, 810:1110]
    token = _decode_qr_robust(crop)
    if not token:
        raise ValueError("二维码模糊，请将纸张竖向正放")

    # Local row-adaptive thresholding + OMRChecker-inspired global bimodal largest-gap clustering
    bg_x_strips = [(220, 275), (400, 445), (585, 630), (770, 815), (955, 1020)]
    row_densities: list[list[float]] = []
    for i in range(20):
        row_centers = centers(i)
        cy = row_centers[0][1]
        bg_samples = np.concatenate(
            [aligned[cy - 12 : cy + 12, x0:x1].ravel() for x0, x1 in bg_x_strips]
        )
        bg_level = float(np.percentile(bg_samples, 75))
        ink_cutoff = min(bg_level * 0.72, bg_level - 26.0)
        density = []
        for x, y in row_centers:
            patch = aligned[y - 10 : y + 10, x - 10 : x + 10]
            density.append(float(np.mean(patch < ink_cutoff)))
        row_densities.append(density)

    # Global largest-gap bimodal check: adapts smoothly when a whole sheet is marked with light 2B pencil
    flat_vals = sorted(v for row in row_densities for v in row)
    hit_thresh = 0.60
    max_val = flat_vals[-1] if flat_vals else 0.0
    if 0.35 <= max_val <= 0.62:
        best_gap, best_mid = 0.0, 0.60
        for a, b in zip(flat_vals, flat_vals[1:]):
            if a < 0.20 and b >= 0.32 and (b - a) > best_gap:
                best_gap = b - a
                best_mid = (a + b) * 0.5
        if best_gap >= 0.20:
            hit_thresh = max(0.28, min(0.50, best_mid))

    answers, confidence = [], []
    for density in row_densities:
        hit = [j for j, v in enumerate(density) if v > hit_thresh]
        ambiguous = len(hit) > 1 or any(0.15 <= v <= hit_thresh for v in density)
        answers.append("".join("ABCD"[j] for j in hit))
        confidence.append(0.45 if ambiguous else 0.99)
    return token, answers, confidence, cv2.imencode(".jpg", aligned)[1].tobytes()


def question_title(i, item, *, show_tier: bool = False):
    score = f"（{item['points']} 分）" if item.get("points") else ""
    tier = (
        {"basic": "[基础] ", "medium": "[中档] ", "hard": "[压轴] "}.get(item.get("tier", ""), "")
        if show_tier
        else ""
    )
    unit = (
        f"（单位 {item['unit']}）"
        if item.get("kind") and item.get("unit") and str(item["unit"]) not in str(item.get("stem", ""))
        else ""
    )
    kind_tag = ""
    if item.get("question_kind") == "multi_choice":
        kind_tag = "（多项选择）"
    elif show_tier and item.get("question_kind") == "experiment":
        kind_tag = "（实验探究）"
    return f"{i}. {tier}{score}{item['stem']}{kind_tag}{unit}"


def pdf(paper, sid, kind, layout="a4_single"):
    if kind == "card":
        buf = io.BytesIO()
        card(paper, sid).save(buf, format="PDF", resolution=150)
        return buf.getvalue()

    is_key = kind == "key"
    first_item = paper.items[0] if paper.items else {}
    exam_tag = first_item.get("exam_tag") or (
        "2025—2026 学年度模拟检测" if paper.exam.stage == "senior" else "2025—2026 学年度学业水平测试"
    )
    duration = first_item.get("duration_min") or (
        120 if paper.total_score >= 120 else 75 if paper.total_score >= 90 else 45
    )
    title = f"{paper.exam.title}" + ("（教师解析与评分标准）" if is_key else "")
    subtitle = f"满分：{paper.total_score:g} 分　　考试时间：{duration} 分钟　　学生 ID：{sid}　　卷号：{paper.id}"

    lines = []
    notes = section_notes(paper.items)
    current_section = None
    section_names: list[str] = []
    for i, item in enumerate(paper.items, 1):
        sec = item.get("section")
        if sec and sec != current_section:
            current_section = sec
            section_names.append(sec)
            sec_note = notes[i - 1]
            lines.append({"section_header": sec, "section_note": sec_note})
        lines.append({"text": question_title(i, item, show_tier=is_key), "bold": False})
        if item.get("figure_svg"):
            lines.append({"svg": item["figure_svg"], "caption": item.get("figure_caption", "")})
        sub_qs = item.get("sub_questions") or []
        for sub in sub_qs:
            suffix = f"（{sub.get('points', 1)} 分）" if sub.get("points") else ""
            lines.append({"text": f"　{sub.get('label', '')} {sub.get('prompt', '')}{suffix}", "bold": False})
        if item.get("choices"):
            lines.append({"choices": [f"{a}. {b}" for a, b in zip("ABCD", item["choices"])]})
        if is_key:
            lines.append({"text": "【参考答案与解析】" + explanation(item), "muted": True})
            for s in item.get("rubric", []):
                lines.append({"text": f"· 采分点：{s['name']}（{s['points']} 分）", "muted": True})
        elif not item.get("choices") and item.get("kind") == "manual":
            lines.append({"answer_box": True, "height_pt": 96 if (item.get("points", 0) >= 12) else 72})
        elif not item.get("choices") and item.get("kind") == "multi_blank":
            blanks = "　".join(
                f"{sub.get('label', f'({k + 1})')} ____________" for k, sub in enumerate(sub_qs)
            )
            lines.append({"text": f"答：{blanks}", "muted": True})
        elif not item.get("choices"):
            lines.append({"text": "答：________________________________________", "muted": True})
        if item.get("source_note") and item.get("external_id"):
            lines.append({"text": item["source_note"], "muted": True})
        lines.append({"spacer": True})

    return compile_exam_typst_pdf(
        title,
        subtitle,
        [{"lines": lines}],
        exam_tag=exam_tag,
        is_key=is_key,
        section_names=section_names,
        layout=layout,
    )


def word(paper, sid, show_key, layout="a4_double"):
    first_item = paper.items[0] if paper.items else {}
    exam_tag = first_item.get("exam_tag") or "2025—2026 学年度标准化测评"
    duration = first_item.get("duration_min") or (
        120 if paper.total_score >= 120 else 75 if paper.total_score >= 90 else 45
    )
    subtitle = f"满分：{paper.total_score:g} 分　　考试时间：{duration} 分钟　　学生 ID：{sid}　　卷号：{paper.id}"
    return build_word_docx(
        paper.exam.title,
        subtitle,
        paper.items,
        explanation,
        show_key=show_key,
        layout=layout,
        exam_tag=exam_tag,
    )


def _cn_font(size: int, bold: bool = False):
    import os

    candidates = [
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def sheet_pdf(paper, sid: str) -> bytes:
    """Full standalone standard Zhongkao/Gaokao answer sheet PDF (kind='sheet'):
    准考证号/SID 8位涂点阵 + 缺考标记 + 客观题涂卡区(单选/多选) + 填空/实验多空横线区 + 主观题扫描框(四角定位黑块)."""
    items = list(paper.items or [])
    pages: list[Image.Image] = []
    page_no = [0]
    state = {"img": None, "draw": None, "y": 80}

    Wp, Hp = 1240, 1754
    ML, MR = 82, Wp - 82
    MB = Hp - 84
    f_big = _cn_font(34, True)
    f_title = _cn_font(25, True)
    f_md = _cn_font(21)
    f_sm = _cn_font(17)
    f_xs = _cn_font(15)
    f_box = _cn_font(19, True)

    def new_page():
        state["img"] = Image.new("L", (Wp, Hp), 255)
        state["draw"] = ImageDraw.Draw(state["img"])
        pages.append(state["img"])
        page_no[0] += 1
        state["y"] = 74

    new_page()
    draw = state["draw"]
    # ---- Cover / candidate information ----
    draw.text((ML, 60), f"标准答题卡 · {paper.exam.title}", font=f_big, fill=0)
    draw.text(
        (ML, 108),
        f"满分 {paper.total_score:g} 分　卷号 #{paper.id}　学生 ID {sid}　请在各题规定区域作答",
        font=f_sm,
        fill=60,
    )
    draw.rectangle([ML, 142, MR, 216], outline=0, width=2)
    draw.text((ML + 18, 158), "姓名：____________________", font=f_md, fill=0)
    draw.text((ML + 330, 158), "班级：________________", font=f_md, fill=0)
    draw.text((ML + 600, 158), "座位号：____________", font=f_md, fill=0)
    draw.rectangle([ML + 835, 150, MR - 14, 208], outline=0, width=2)
    draw.text((ML + 855, 166), "缺考标记 [ ] 监考员填涂", font=f_sm, fill=0)

    # Candidate number grid (8-digit barcode fill grid + QR code)
    top = 244
    draw.text((ML, top), "准考证号 / SID 填涂区（8 位，请用 2B 铅笔规范填涂）", font=f_title, fill=0)
    if paper.token:
        qr_img = qrcode.make(paper.token).convert("L").resize((150, 150), Image.Resampling.NEAREST)
        state["img"].paste(qr_img, (ML, top + 42))
        draw.text((ML, top + 202), "卷号二维码（扫描用）", font=f_xs, fill=80)
    else:
        draw.text((ML, top + 90), "通用答题卡", font=f_title, fill=0)
        draw.text((ML, top + 140), "请手工登记成绩", font=f_sm, fill=60)
    gx0 = ML + 320
    draw.text((gx0, top + 38), "注意事项：1. 客观题用 2B 铅笔填涂方框；2. 主观题用 0.5mm 黑色签字笔在边框内作答；3. 保持卡面清洁，勿折叠。", font=f_xs, fill=70)
    # 8 digit boxes
    for d in range(8):
        x = gx0 + 52 + d * 68
        draw.rectangle([x, top + 70, x + 42, top + 104], outline=0, width=2)
        draw.text((x + 21, top + 118), f"{d + 1}", font=f_xs, fill=70, anchor="mm")
        for v in range(10):
            cy = top + 146 + v * 33
            draw.ellipse([x + 11, cy - 12, x + 35, cy + 12], outline=0, width=2)
            draw.text((x + 23, cy), str(v), font=f_xs, fill=0, anchor="mm")
    state["y"] = top + 146 + 9 * 33 + 44

    def ensure_space(height: int):
        if state["y"] + height > MB:
            new_page()

    def section_title(text: str, first_height: int):
        ensure_space(54 + first_height)
        d = state["draw"]
        d.rectangle([ML, state["y"], MR, state["y"] + 38], fill=0)
        d.text((ML + 16, state["y"] + 18), text, font=f_md, fill=255, anchor="lm")
        state["y"] += 54

    choice_items = [(i, it) for i, it in enumerate(items, 1) if it.get("choices")]
    fill_items = [
        (i, it)
        for i, it in enumerate(items, 1)
        if not it.get("choices") and it.get("kind") != "manual" and it.get("question_kind") != "essay_multi_part"
    ]
    essay_items = [
        (i, it)
        for i, it in enumerate(items, 1)
        if it.get("kind") == "manual" or it.get("question_kind") == "essay_multi_part"
    ]

    if choice_items:
        block_w = (MR - ML - 26) // 2
        block_h = 44 + 5 * 40 + 12
        section_title("一、客观题涂卡区（多选题标注“多”，请按试卷要求填涂）", block_h)
        col_x = [ML, ML + block_w + 26]
        for bi in range(0, len(choice_items), 5):
            chunk = choice_items[bi : bi + 5]
            if bi % 10 == 0:
                ensure_space(block_h)
                row_y = state["y"]
                col = 0
            else:
                col = 1
            d = state["draw"]
            bx = col_x[col]
            d.rectangle([bx, row_y, bx + block_w, row_y + block_h], outline=0, width=2)
            d.text(
                (bx + 12, row_y + 8),
                f"第 {chunk[0][0]}~{chunk[-1][0]} 题",
                font=_cn_font(17, True),
                fill=0,
            )
            for k, (qno, it) in enumerate(chunk):
                ry = row_y + 38 + k * 40
                d.text((bx + 14, ry + 12), f"{qno}.", font=f_box, fill=0, anchor="lm")
                is_multi = it.get("question_kind") == "multi_choice"
                if is_multi:
                    d.text((bx + 52, ry + 12), "多", font=_cn_font(15, True), fill=0, anchor="lm")
                for j, letter in enumerate("ABCD"):
                    ox = bx + 84 + j * 96
                    d.rectangle([ox, ry, ox + 46, ry + 26], outline=0, width=2)
                    d.text((ox + 23, ry + 13), letter, font=f_xs, fill=0, anchor="mm")
            if col == 1:
                state["y"] = row_y + block_h + 16
        if len(choice_items) % 10 != 0 and len(choice_items) % 10 <= 5:
            state["y"] += block_h + 16

    if fill_items:
        for qno, it in fill_items:
            subs = it.get("sub_questions") or []
            n_lines = max(len(subs), 2)
            h = 42 + n_lines * 40
            if qno == fill_items[0][0]:
                section_title("二、填空与实验作答区（请在对应题号横线上规范书写）", h + 12)
            ensure_space(h + 12)
            d = state["draw"]
            y0 = state["y"]
            d.rectangle([ML, y0, MR, y0 + h], outline=0, width=2)
            tag = "实验探究" if it.get("question_kind") == "experiment" else "填空题"
            d.text((ML + 14, y0 + 20), f"{qno}. {tag}（{it.get('points', 5)} 分）", font=f_box, fill=0, anchor="lm")
            if subs:
                for k, sub in enumerate(subs):
                    sy = y0 + 54 + k * 40
                    label = sub.get("label") or f"({k + 1})"
                    # Refer to the printed question by part number. Never truncate TeX into a bitmap.
                    d.text((ML + 18, sy), f"{label}（{sub.get('points', 1)} 分）", font=f_xs, fill=0, anchor="lm")
                    d.line([ML + 156, sy + 12, MR - 18, sy + 12], fill=0, width=1)
            else:
                for k in range(n_lines):
                    sy = y0 + 57 + k * 40
                    d.text((ML + 18, sy), f"({k + 1})", font=f_xs, fill=0, anchor="lm")
                    d.line([ML + 72, sy + 12, MR - 18, sy + 12], fill=0, width=1)
            state["y"] += h + 14

    if essay_items:
        for qno, it in essay_items:
            subs = it.get("sub_questions") or []
            points = int(it.get("points") or 10)
            h = max(230, min(360, 160 + points * 12))
            if qno == essay_items[0][0]:
                section_title("三、主观解答题作答区（黑色边框内作答，超出边框无效）", h + 16)
            ensure_space(h + 16)
            d = state["draw"]
            y0 = state["y"]
            x0, x1 = ML, MR
            d.rectangle([x0, y0, x1, y0 + h], outline=0, width=3)
            # Four fiducial black blocks for scan cropping
            for cx, cy in ((x0 + 8, y0 + 8), (x1 - 26, y0 + 8), (x0 + 8, y0 + h - 26), (x1 - 26, y0 + h - 26)):
                d.rectangle([cx, cy, cx + 18, cy + 18], fill=0)
            d.text((x0 + 38, y0 + 24), f"{qno}. 解答题（{points} 分）", font=f_box, fill=0, anchor="lm")
            sub_text = ""
            if subs:
                sub_text = "　".join(
                    f"{s.get('label') or f'({i})'} {s.get('points', 1)} 分" for i, s in enumerate(subs, 1)
                )
            if sub_text:
                d.text((x0 + 38, y0 + 52), sub_text, font=f_xs, fill=60, anchor="lm")
            line_y = y0 + (80 if sub_text else 62)
            while line_y < y0 + h - 22:
                d.line([x0 + 26, line_y, x1 - 26, line_y], fill=205, width=1)
                line_y += 34
            state["y"] += h + 16

    # Page footers
    total_pages = len(pages)
    for idx, img in enumerate(pages, 1):
        dd = ImageDraw.Draw(img)
        dd.text((Wp // 2, Hp - 40), f"第 {idx} 页（共 {total_pages} 页）", font=f_sm, fill=80, anchor="mm")

    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", resolution=150, save_all=True, append_images=pages[1:])
    buf.seek(0)
    return buf.getvalue()
