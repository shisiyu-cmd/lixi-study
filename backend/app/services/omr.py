"""Printable A4 answer sheets with four alignment marks, adaptive OMR scanning, and LaTeX PDF/Word export."""

import io
import re
import cv2
import numpy as np
import qrcode
import zxingcpp
from PIL import Image, ImageDraw, ImageFont

from app.services.diagrams import classify_figure_tier
from app.services.grading import explanation
from app.services.typeset import build_word_docx, compile_exam_typst_pdf, section_notes

W, H = 1240, 1754
MAX_ITEMS = 40
CORNERS = [(70, 70), (1170, 70), (1170, 1684), (70, 1684)]


def supports_card(items):
    return 0 < len(items) <= MAX_ITEMS and all(len(item.get("choices") or []) == 4 for item in items)


def _check_count(n: int):
    if not 1 <= n <= MAX_ITEMS:
        raise ValueError(f"OMR 识别卡支持 1 至 {MAX_ITEMS} 题，请分卷或使用普通答题卡")


def centers(i, total: int = 20):
    if total > 20:
        col = i // 20
        row = i % 20
        base_x = 195 if col == 0 else 710
        return [(base_x + 92 * j, 460 + 55 * row) for j in range(4)]
    return [(325 + 185 * j, 460 + 55 * i) for j in range(4)]


def parse_qr_payload(raw: str) -> tuple[str, str | None]:
    """Parse OMR QR payload supporting both legacy bare ``token`` and versioned ``token:mv_xxx``."""
    text = (raw or "").strip()
    if ":" in text:
        tok, mv = text.split(":", 1)
        tok = tok.strip()
        mv = mv.strip() or None
        return tok, mv
    return text, None


def card(paper, sid):
    from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

    img = Image.new("L", (W, H), 255)
    draw = ImageDraw.Draw(img)
    for x, y in CORNERS:
        draw.rectangle([x - 18, y - 18, x + 18, y + 18], fill=0)
    mv = getattr(paper, "manifest_version", None)
    if not mv:
        exam = getattr(paper, "exam", None)
        mv = compute_manifest_version(
            ensure_item_identities(list(paper.items or [])),
            title=getattr(exam, "title", "") if exam else "",
            stage=getattr(exam, "stage", "") if exam else "",
            subject=getattr(exam, "subject", "") if exam else "",
        )
    qr_payload = f"{paper.token}:{mv}" if mv else paper.token
    qr = qrcode.make(qr_payload).convert("L").resize((280, 280), Image.Resampling.NEAREST)
    img.paste(qr, (820, 100))
    font = ImageFont.load_default(size=34)
    small_font = ImageFont.load_default(size=22)
    draw.text((150, 155), f"SID   {sid}", font=font, fill=0)
    draw.text((150, 225), f"PAPER    {paper.id}", font=font, fill=0)
    draw.text((150, 295), "NAME    ___________________", font=font, fill=0)
    if mv:
        draw.text((150, 342), f"VER      {mv}", font=small_font, fill=0)
    total = len(paper.items)
    _check_count(total)
    if total > 20:
        for col in range(2):
            for j, (x, _) in enumerate(centers(col * 20, total=total)):
                draw.text((x, 385), "ABCD"[j], font=font, fill=0, anchor="mm")
        for i in range(total):
            col = i // 20
            pts = centers(i, total=total)
            y = pts[0][1]
            label_x = 120 if col == 0 else 635
            draw.text((label_x, y), str(i + 1), font=font, fill=0, anchor="mm")
            for x, _ in pts:
                draw.ellipse((x - 17, y - 17, x + 17, y + 17), outline=0, width=3)
    else:
        for j, (x, _) in enumerate(centers(0, total=total)):
            draw.text((x, 385), "ABCD"[j], font=font, fill=0, anchor="mm")
        for i in range(total):
            y = centers(i, total=total)[0][1]
            draw.text((160, y), str(i + 1), font=font, fill=0, anchor="mm")
            for x, _ in centers(i, total=total):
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


def _align_and_decode_token(data: bytes) -> tuple[str, np.ndarray]:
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
    return token, aligned


def read_bubbles(
    aligned: np.ndarray,
    *,
    total: int = 20,
    multi_choice_indices: set[int] | None = None,
) -> tuple[list[str], list[float]]:
    """Read OMR bubbles from a perspective-aligned sheet, supporting up to 40 items and multi-choice questions."""
    n = int(total)
    _check_count(n)
    multi_set = multi_choice_indices or set()
    two_col = n > 20
    patch_r = 9 if two_col else 10
    row_densities: list[list[float]] = []
    faint_marks: list[bool] = []
    for i in range(n):
        row_centers = centers(i, total=n)
        density = []
        faint = False
        for x, y in row_centers:
            patch = aligned[y - patch_r : y + patch_r, x - patch_r : x + patch_r]
            # Compare to paper immediately beside this bubble. A row-wide
            # reference confuses a horizontal lighting gradient with faint ink.
            side = np.concatenate((
                aligned[y - 10 : y + 10, x - 36 : x - 24],
                aligned[y - 10 : y + 10, x + 24 : x + 36],
            ), axis=1)
            bg_level = float(np.median(side))
            ink_cutoff = min(bg_level * 0.72, bg_level - 26.0)
            density.append(float(np.mean(patch < ink_cutoff)))
            # A visible mark below the binarization threshold is not a confident blank.
            if density[-1] < 0.15 and bg_level - float(np.median(patch)) >= 18:
                faint = True
        faint_marks.append(faint)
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
    for idx, density in enumerate(row_densities):
        hit = [j for j, v in enumerate(density) if v > hit_thresh]
        has_mid_gray = any(0.15 <= v <= hit_thresh for v in density)
        is_multi = idx in multi_set
        ambiguous = faint_marks[idx] or has_mid_gray or (not is_multi and len(hit) > 1) or (is_multi and len(hit) == 0)
        answers.append("".join("ABCD"[j] for j in hit))
        confidence.append(0.45 if ambiguous else 0.99)
    if not any(answers):
        confidence = [0.45] * n
    return answers, confidence


def scan(data, *, total: int = 20, multi_choice_indices: set[int] | None = None):
    """
    Perspective-align A4 OMR sheet and detect bubble marks using local row-adaptive contrast
    thresholding so real phone photos under dim/uneven lighting scan reliably.
    """
    raw_qr, aligned = _align_and_decode_token(data)
    token, _ = parse_qr_payload(raw_qr)
    answers, confidence = read_bubbles(aligned, total=total, multi_choice_indices=multi_choice_indices)
    return token, answers, confidence, cv2.imencode(".jpg", aligned)[1].tobytes()


def scan_aligned(data):
    """Align sheet and decode bare QR token once so legacy callers preserve exact contract."""
    raw_qr, aligned = _align_and_decode_token(data)
    token, _ = parse_qr_payload(raw_qr)
    return token, aligned, cv2.imencode(".jpg", aligned)[1].tobytes()


def scan_aligned_versioned(data):
    """Align sheet and return ``(token, manifest_version, aligned_img, jpg_bytes)`` for version-checked OMR."""
    raw_qr, aligned = _align_and_decode_token(data)
    token, card_mv = parse_qr_payload(raw_qr)
    return token, card_mv, aligned, cv2.imencode(".jpg", aligned)[1].tobytes()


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


def printable_item(item):
    """Repair old bank output for display without rewriting stored papers."""
    if item.get("code") == "SM-04":
        stem = item.get("stem") or ""
        if match := re.match(r"若 2\^x = 2\^(\d+) × 2\^(\d+)，求 x", stem):
            a, b = match.groups()
            text = rf"若 $2^x = 2^{{{a}}} \times 2^{{{b}}}$，求 $x$"
            return {**item, "stem": text + stem[match.end():]}
    if ("离心率" in item.get("stem", "") and
            (item.get("figure_caption") or "").startswith("图：椭圆定义与焦点弦模型示意图")):
        return {**item, "figure_caption": "图：椭圆与焦点示意图"}
    return item


def exam_tag_for(paper):
    if paper.items and paper.items[0].get("exam_tag"):
        return paper.items[0]["exam_tag"]
    # Reprints must stay in the school year when the paper was created.
    stamp = getattr(paper.exam, "created_at", None)
    label = "模拟检测" if paper.exam.stage == "senior" else "学业水平测试"
    if stamp is None:
        return label
    from datetime import timedelta, timezone
    local = (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).astimezone(timezone(timedelta(hours=8)))
    start = local.year if local.month >= 9 else local.year - 1
    return f"{start}—{start+1} 学年度{label}"


def pdf(paper, sid, kind, layout="a4_single"):
    if kind == "card":
        buf = io.BytesIO()
        card(paper, sid).save(buf, format="PDF", resolution=150)
        return buf.getvalue()

    is_key = kind == "key"
    first_item = paper.items[0] if paper.items else {}
    exam_tag = exam_tag_for(paper)
    duration = first_item.get("duration_min") or (
        120 if paper.total_score >= 120 else 75 if paper.total_score >= 90 else 45
    )
    title = f"{paper.exam.title}" + ("（教师解析与评分标准）" if is_key else "")
    subtitle = f"满分：{paper.total_score:g} 分　　考试时间：{duration} 分钟　　学生 ID：{sid}　　卷号：{paper.id}"

    lines = []
    notes = section_notes(paper.items)
    current_section = None
    section_names: list[str] = []
    for i, item in enumerate(map(printable_item, paper.items), 1):
        sec = item.get("section")
        if sec and sec != current_section:
            current_section = sec
            section_names.append(sec)
            sec_note = notes[i - 1]
            lines.append({"section_header": sec, "section_note": sec_note})
        lines.append({"text": question_title(i, item, show_tier=is_key), "bold": False})
        if item.get("figure_svg"):
            fig_tier = classify_figure_tier(
                item.get("figure_spec"),
                item["figure_svg"],
                item.get("figure_caption", ""),
            )
            lines.append({
                "svg": item["figure_svg"],
                "caption": item.get("figure_caption", ""),
                "figure_tier": fig_tier,
            })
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
    exam_tag = exam_tag_for(paper)
    duration = first_item.get("duration_min") or (
        120 if paper.total_score >= 120 else 75 if paper.total_score >= 90 else 45
    )
    subtitle = f"满分：{paper.total_score:g} 分　　考试时间：{duration} 分钟　　学生 ID：{sid}　　卷号：{paper.id}"
    return build_word_docx(
        paper.exam.title,
        subtitle,
        [printable_item(item) for item in paper.items],
        explanation,
        show_key=show_key,
        layout=layout,
        exam_tag=exam_tag,
    )


def sheet_pdf(paper, sid: str, layout: str = "a4_single") -> bytes:
    """Printable answer booklet. The fixed-grid OMR card remains independent."""
    from app.services.typeset import compile_answer_sheet_typst_pdf

    return compile_answer_sheet_typst_pdf(paper, sid, layout)
