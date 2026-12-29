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
from app.services.paper_scoring import aligned_rubric_for_display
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


def _find_corner_marks(img: np.ndarray) -> list[tuple[float, float]]:
    """Locate the 4 solid black square corner marks even on dark wooden desks, tilt, or lamp shadows."""
    h, w = img.shape
    block = max(31, (int(min(w, h) * 0.05) | 1))

    # Build illumination-normalized image as a secondary source for heavy uneven shadows
    blur = cv2.GaussianBlur(img, (3, 3), 0)
    sh, sw = max(24, h // 6), max(24, w // 6)
    small = cv2.resize(blur, (sw, sh), interpolation=cv2.INTER_AREA)
    bg_k = max(15, (min(sh, sw) // 5) | 1)
    small_bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bg_k, bg_k)))
    bg = cv2.resize(small_bg, (w, h), interpolation=cv2.INTER_LINEAR)
    norm = cv2.divide(blur, np.maximum(bg, 1), scale=255)

    def _extract_candidates(gray_src: np.ndarray, bin_img: np.ndarray) -> list[tuple[float, float, float]]:
        # Use RETR_LIST (never RETR_EXTERNAL!) so a dark desk border framing the paper
        # never swallows the 4 alignment marks inside the white paper sheet.
        contours, _ = cv2.findContours(bin_img, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cands: list[tuple[float, float, float]] = []
        for c in contours:
            x, y, b, d = cv2.boundingRect(c)
            if not (0.011 * w < b < 0.075 * w and 0.65 < b / max(d, 1) < 1.50):
                continue
            area = cv2.contourArea(c)
            rect_fill = area / max(1.0, float(b * d))
            if rect_fill < 0.72:
                continue
            roi_bin = bin_img[y : y + d, x : x + b]
            if float(np.mean(roi_bin > 0)) < 0.68:
                continue
            # Verify the candidate sits on bright paper (clean bright halo around the solid square).
            # This rejects dark desk speckles AND QR finder patterns surrounded by dense QR modules.
            pad = max(6, int(max(b, d) * 0.35))
            ox1, oy1 = max(0, x - pad), max(0, y - pad)
            ox2, oy2 = min(w, x + b + pad), min(h, y + d + pad)
            if ox2 - ox1 <= b + 2 or oy2 - oy1 <= d + 2:
                continue
            halo_mask = np.ones((oy2 - oy1, ox2 - ox1), dtype=bool)
            ix1, iy1 = max(0, x - ox1 - 2), max(0, y - oy1 - 2)
            ix2, iy2 = min(ox2 - ox1, x - ox1 + b + 2), min(oy2 - oy1, y - oy1 + d + 2)
            halo_mask[iy1:iy2, ix1:ix2] = False
            halo_gray = gray_src[oy1:oy2, ox1:ox2][halo_mask]
            halo_bin = bin_img[oy1:oy2, ox1:ox2][halo_mask]
            if halo_gray.size < 20:
                continue
            inner_med = float(np.median(gray_src[y : y + d, x : x + b]))
            halo_p75 = float(np.percentile(halo_gray, 75))
            halo_dark_ratio = float(np.mean(halo_bin > 0))
            if halo_p75 - inner_med < 28.0 or halo_dark_ratio > 0.32:
                continue
            # Prefer squarer shapes over circles (squares have minAreaRect fill ~0.92 vs circles ~0.785)
            (_, _), (rw, rh), _ = cv2.minAreaRect(c)
            rot_fill = area / max(1.0, float(rw * rh))
            if rot_fill < 0.76:
                continue
            cx, cy = x + b / 2.0, y + d / 2.0
            cands.append((cx, cy, rot_fill))
        return cands

    def _pick_four(cands: list[tuple[float, float, float]]) -> list[tuple[float, float]] | None:
        if len(cands) < 4:
            return None
        # Deduplicate near-identical nested contours (< 1.5% image width apart)
        dedup: list[tuple[float, float, float]] = []
        min_sep = max(10.0, w * 0.015)
        for cx, cy, sc in sorted(cands, key=lambda t: t[2], reverse=True):
            if all((cx - ox) ** 2 + (cy - oy) ** 2 > min_sep * min_sep for ox, oy, _ in dedup):
                dedup.append((cx, cy, sc))
        if len(dedup) < 4:
            return None

        # Prefer high-squareness candidates (rot_fill >= 0.83) first so filled circle bubbles cannot steal a corner
        square_strict = [c for c in dedup if c[2] >= 0.83]
        pool = square_strict if len(square_strict) >= 4 else dedup
        pts = [(cx, cy) for cx, cy, _ in pool]
        # Pick the 4 extreme corners by diagonal projections (handles perspective tilt cleanly)
        tl = min(pts, key=lambda p: p[0] + p[1])
        tr = max(pts, key=lambda p: p[0] - p[1])
        br = max(pts, key=lambda p: p[0] + p[1])
        bl = min(pts, key=lambda p: p[0] - p[1])
        quad = [tl, tr, br, bl]
        if len(set(quad)) != 4:
            return None
        top_w = float(np.hypot(tr[0] - tl[0], tr[1] - tl[1]))
        bot_w = float(np.hypot(br[0] - bl[0], br[1] - bl[1]))
        left_h = float(np.hypot(bl[0] - tl[0], bl[1] - tl[1]))
        right_h = float(np.hypot(br[0] - tr[0], br[1] - tr[1]))
        avg_w = 0.5 * (top_w + bot_w)
        avg_h = 0.5 * (left_h + right_h)
        if avg_w < w * 0.35 or avg_h < h * 0.40:
            return None
        aspect = avg_w / max(avg_h, 1.0)
        # True CORNERS aspect is (1170-70)/(1684-70) = 1100/1614 = 0.681; tolerate heavy perspective tilt
        if not (0.42 <= aspect <= 1.05):
            return None
        return quad

    for gray_src, bin_img in (
        (img, cv2.adaptiveThreshold(img, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, block, 14)),
        (norm, cv2.adaptiveThreshold(norm, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, 12)),
        (norm, cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]),
    ):
        quad = _pick_four(_extract_candidates(gray_src, bin_img))
        if quad is not None:
            return quad
    return []


def _align_and_decode_token(data: bytes) -> tuple[str, np.ndarray]:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError("无效图片")
    corners = _find_corner_marks(img)
    if len(corners) != 4:
        raise ValueError("请保留四角定位块")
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
            dens = float(np.mean(patch < ink_cutoff))
            density.append(dens)
            # Detect faint shading, erasures, AND fine 1px pen/pencil ticks inside the bubble
            # (a 1px checkmark keeps the median white while darkening the 5th/10th percentiles sharply).
            if dens < 0.15:
                med_drop = bg_level - float(np.median(patch))
                p05_drop = bg_level - float(np.percentile(patch, 5))
                p10_drop = bg_level - float(np.percentile(patch, 10))
                if (
                    med_drop >= 18.0
                    or (dens >= 0.03 and p05_drop >= 45.0)
                    or (p05_drop >= 55.0 and p10_drop >= 28.0)
                ):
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
        # Never auto-confirm a blank OMR row or any row with faint/fine-stroke/erasure ink or multi-bubble conflict.
        ambiguous = faint_marks[idx] or has_mid_gray or (len(hit) == 0) or (not is_multi and len(hit) > 1)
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


_JM34_LEGACY_STEM_RE = re.compile(
    r"一次函数\s*\$y=x\+b\$\s*与反比例函数\s*\$y=\\d?frac\{k\}\{x\}\$\s*的图像相交于点\s*"
    r"\$A\((\d+),(\d+)\)\$\s*和第三象限的点\s*\$B\((-\d+),n\)\$"
)
_JM34_LEGACY_PROMPT_PLACEHOLDER = "$x>{x2}$"


def _repair_legacy_jm34_item(item: dict) -> dict:
    """Strictly repair persisted legacy JM-34 essay_1 prompt placeholder on a copy without mutating DB JSON."""
    if item.get("code") != "JM-34" or item.get("choices"):
        return item
    if item.get("kind") != "manual" and item.get("question_kind") not in ("essay", "essay_multi_part"):
        return item
    subs = item.get("sub_questions")
    if not isinstance(subs, list) or len(subs) != 3 or not isinstance(subs[2], dict):
        return item
    p3 = str(subs[2].get("prompt") or "")
    if _JM34_LEGACY_PROMPT_PLACEHOLDER not in p3 or "结合图像直接写出不等式" not in p3:
        return item
    m = _JM34_LEGACY_STEM_RE.search(str(item.get("stem") or ""))
    if not m:
        return item
    x1, y1, x2 = int(m.group(1)), int(m.group(2)), int(m.group(3))
    # Verify exact mathematical consistency of _jm34_essay_1: x1 > 0, x2 < 0, b = -(x1+x2) => y1 = x1 + b = -x2
    if not (x1 > 0 and x2 < 0 and y1 == -x2):
        return item
    # If answer/solution already mentions an explicit bound "< x < 0", ensure it agrees with stem x2 (never guess on conflict)
    for text_field in (subs[2].get("answer"), item.get("solution")):
        if not text_field:
            continue
        am = re.search(r"(-\d+)\s*<\s*x\s*<\s*0", str(text_field))
        if am and int(am.group(1)) != x2:
            return item
    new_subs = [dict(s) if isinstance(s, dict) else s for s in subs]
    new_subs[2]["prompt"] = p3.replace(_JM34_LEGACY_PROMPT_PLACEHOLDER, f"$x>{x2}$", 1)
    return {**item, "sub_questions": new_subs}


def printable_item(item):
    """Repair old bank output for display without rewriting stored papers."""
    if item.get("code") == "SM-04":
        stem = item.get("stem") or ""
        if match := re.match(r"若 2\^x = 2\^(\d+) × 2\^(\d+)，求 x", stem):
            a, b = match.groups()
            text = rf"若 $2^x = 2^{{{a}}} \times 2^{{{b}}}$，求 $x$"
            return {**item, "stem": text + stem[match.end():]}
    if item.get("code") == "JM-34":
        return _repair_legacy_jm34_item(item)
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


def pdf(paper, sid, kind, layout="a4_single", spacing="writing"):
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
            for s in aligned_rubric_for_display(item):
                lines.append({"text": f"· 采分点：{s['name']}（{s['points']} 分）", "muted": True})
        elif not item.get("choices") and item.get("kind") == "manual":
            pts = int(item.get("points") or 10)
            n_subs = len(sub_qs)
            base_h = 156 if (pts >= 14 or n_subs >= 3) else 128 if (pts >= 10 or n_subs >= 2) else 96
            lines.append({"answer_box": True, "height_pt": base_h})
        elif not item.get("choices") and item.get("kind") == "multi_blank":
            labels = [str(sub.get("label") or f"({k + 1})") for k, sub in enumerate(sub_qs)] or ["(1)", "(2)"]
            lines.append({"multi_blank_labels": labels})
        elif not item.get("choices"):
            lines.append({"fill_blank": True})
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
        spacing=spacing,
    )


def word(paper, sid, show_key, layout="a4_double", spacing="writing"):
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
        spacing=spacing,
    )


def sheet_pdf(paper, sid: str, layout: str = "a4_single", spacing: str = "writing") -> bytes:
    """Printable answer booklet. The fixed-grid OMR card remains independent."""
    from app.services.typeset import compile_answer_sheet_typst_pdf

    return compile_answer_sheet_typst_pdf(paper, sid, layout, spacing=spacing)
