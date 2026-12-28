"""
Local OpenCV Exam Layout & Diagram Auto-Detector.
Inspired by MinerU / PaddleOCR (PP-DocLayout) / Pix2Text layout segmentation pipelines.
Uses paper-foreground desk removal, illumination-normalized adaptive binarization,
cross-stroke-safe two-column detection, and bimodal inter-question gap splitting
to segment real phone-captured & printed exam pages in <100ms on CPU (zero heavy weights).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np


def _extract_paper_region(gray: np.ndarray) -> tuple[np.ndarray, int, int]:
    """Detect bright paper polygon inside a phone photo taken on a desk/table (dark OR light beige),
    mask out outer desk triangles as white so rotated sheets NEVER clip text on any edge, and return
    ``(clean_paper_gray, x_offset, y_offset)``.
    """
    h, w = gray.shape[:2]
    mx, my = int(w * 0.012), int(h * 0.012)
    default_crop = (gray[my : max(my + 1, h - my), mx : max(mx + 1, w - mx)], mx, my)
    if h < 120 or w < 120:
        return default_crop

    bw = max(4, int(min(h, w) * 0.035))
    border_pixels = np.concatenate(
        [
            gray[:bw, :].ravel(),
            gray[h - bw :, :].ravel(),
            gray[:, :bw].ravel(),
            gray[:, w - bw :].ravel(),
        ]
    )
    inner = gray[int(h * 0.2) : int(h * 0.8), int(w * 0.2) : int(w * 0.8)]
    if inner.size == 0 or border_pixels.size == 0:
        return default_crop
    border_med = float(np.median(border_pixels))
    inner_p75 = float(np.percentile(inner, 75))
    # Trigger desk masking whenever the outer frame is noticeably darker than paper interior (even light beige desks)
    if inner_p75 - border_med < 18.0:
        return default_crop

    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    otsu_thr, _ = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thr = min(float(otsu_thr), border_med + (inner_p75 - border_med) * 0.42)
    thr = max(thr, border_med + 10.0)
    paper_mask = (blur >= thr).astype(np.uint8) * 255
    k = max(9, (min(h, w) // 45) | 1)
    paper_mask = cv2.morphologyEx(paper_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    paper_mask = cv2.morphologyEx(paper_mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))

    contours, _ = cv2.findContours(paper_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return default_crop
    best = max(contours, key=cv2.contourArea)
    area_ratio = cv2.contourArea(best) / float(h * w)
    if not (0.28 <= area_ratio <= 0.96):
        return default_crop

    # Fill the convex hull of the paper contour so corner lamp shadows inside the sheet stay included,
    # then erode slightly (1.2%) to peel off the dark paper-to-desk shadow edge without clipping rotated text!
    hull = cv2.convexHull(best)
    mask_only = np.zeros_like(paper_mask)
    cv2.drawContours(mask_only, [hull], -1, 255, thickness=cv2.FILLED)
    erode_k = max(5, (int(min(h, w) * 0.012) | 1))
    eroded = cv2.erode(mask_only, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (erode_k, erode_k)))
    bx, by, rw, rh = cv2.boundingRect(eroded)
    if rw < w * 0.40 or rh < h * 0.40:
        return default_crop

    # Paint outer desk corners outside the rotated paper polygon with local paper brightness so they never produce ink!
    cropped = gray[by : by + rh, bx : bx + rw].copy()
    sub_mask = eroded[by : by + rh, bx : bx + rw] > 0
    if np.any(sub_mask):
        paper_fill = int(np.percentile(cropped[sub_mask], 80))
        cropped[~sub_mask] = paper_fill
    return cropped, bx, by


def _find_paper_roi(gray: np.ndarray) -> tuple[int, int, int, int]:
    """Backwards-compatible ROI bounding-box wrapper over ``_extract_paper_region``."""
    paper, rx1, ry1 = _extract_paper_region(gray)
    ph, pw = paper.shape[:2]
    return (rx1, ry1, rx1 + pw, ry1 + ph)


def _binarize_exam_page(gray: np.ndarray) -> np.ndarray:
    """Illumination-robust ink binarization via coarse-scale background normalization + Otsu/adaptive union."""
    h, w = gray.shape[:2]
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    # Estimate smooth paper illumination at 1/6 scale with large closing so shadows vanish while big figures/blocks survive
    scale_div = 6 if min(h, w) >= 360 else 2
    sh, sw = max(24, h // scale_div), max(24, w // scale_div)
    small = cv2.resize(blur, (sw, sh), interpolation=cv2.INTER_AREA)
    bg_k = max(15, (min(sh, sw) // 5) | 1)
    small_bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bg_k, bg_k)))
    small_bg = cv2.GaussianBlur(small_bg, (bg_k | 1, bg_k | 1), 0)
    bg = cv2.resize(small_bg, (w, h), interpolation=cv2.INTER_LINEAR)
    norm = cv2.divide(blur, np.maximum(bg, 1), scale=255)
    # Combine global Otsu on normalized white paper with local adaptive threshold for faint strokes
    _, otsu = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    block = max(25, (min(h, w) // 28) | 1)
    adaptive = cv2.adaptiveThreshold(
        norm, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, 15
    )
    dark_mask = (norm < 220).astype(np.uint8) * 255
    return cv2.bitwise_and(cv2.bitwise_or(otsu, adaptive), dark_mask)


def detect_figure_regions_bgr(img_bgr: np.ndarray, max_regions: int = 8) -> list[dict[str, Any]]:
    """
    Detect candidate diagram/figure boxes (normalized 0..1000 [x1, y1, x2, y2]) on an exam scan page.
    Trims desk borders first and uses vertical-stroke continuity so multi-line text paragraphs are
    not misclassified as diagrams.
    """
    if img_bgr is None or img_bgr.size == 0:
        return []
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
    paper_gray, rx1, ry1 = _extract_paper_region(gray)
    ph, pw = paper_gray.shape[:2]
    if ph < 60 or pw < 60:
        return []
    page_area = float(ph * pw)

    binary = _binarize_exam_page(paper_gray)
    # Use a compact closing kernel so adjacent diagram lines/axes connect,
    # while distinct text lines (separated vertically) do NOT fuse into giant fake figure rectangles.
    kx = max(3, int(pw * 0.009))
    ky = max(3, int(ph * 0.006))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky))
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    dilated = cv2.dilate(closed, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)), iterations=1)

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates: list[dict[str, Any]] = []

    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area_ratio = (bw * bh) / page_area
        if area_ratio < 0.010 or area_ratio > 0.65:
            continue
        if bw < pw * 0.08 or bh < ph * 0.055:
            continue
        aspect = bw / max(bh, 1)
        if aspect < 0.22 or aspect > 4.8:
            continue
        roi = binary[y : y + bh, x : x + bw]
        ink_density = float(np.mean(roi > 0))
        if ink_density < 0.010 or ink_density > 0.58:
            continue

        # Measure tall connected ink strokes inside ROI: genuine diagrams (axes, triangles, circuits, graphs)
        # contain strokes spanning >= 28% of ROI height, whereas plain text lines consist of short glyphs.
        num_lbl, _, stats, _ = cv2.connectedComponentsWithStats(roi, connectivity=8)
        max_cc_h = 0
        for lbl in range(1, num_lbl):
            cc_h = int(stats[lbl, cv2.CC_STAT_HEIGHT])
            if cc_h > max_cc_h:
                max_cc_h = cc_h
        has_diagram_stroke = max_cc_h >= max(int(bh * 0.26), int(ph * 0.032))
        is_compact_fig = 0.35 <= aspect <= 2.6 and bh >= ph * 0.075 and has_diagram_stroke
        kind = "figure" if is_compact_fig else "block"

        pad_x = int(pw * 0.015)
        pad_y = int(ph * 0.015)
        gx1 = max(0, rx1 + x - pad_x)
        gy1 = max(0, ry1 + y - pad_y)
        gx2 = min(w, rx1 + x + bw + pad_x)
        gy2 = min(h, ry1 + y + bh + pad_y)

        norm_box = [
            int(round(gx1 * 1000 / w)),
            int(round(gy1 * 1000 / h)),
            int(round(gx2 * 1000 / w)),
            int(round(gy2 * 1000 / h)),
        ]
        candidates.append(
            {
                "box": norm_box,
                "kind": kind,
                "area_ratio": round(area_ratio, 3),
                "ink_density": round(ink_density, 3),
            }
        )

    candidates.sort(key=lambda c: (0 if c["kind"] == "figure" else 1, c["box"][1], c["box"][0]))
    return candidates[:max_regions]


def detect_figure_regions_file(path: Path, max_regions: int = 8) -> list[dict[str, Any]]:
    """Windows Unicode-path-safe OpenCV layout figure detector."""
    raw = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img is None:
        return []
    return detect_figure_regions_bgr(img, max_regions=max_regions)


def _merge_bands(bands: list[tuple[int, int]], max_gap: int) -> list[tuple[int, int]]:
    if not bands:
        return []
    bands = sorted(bands)
    merged = [bands[0]]
    for y1, y2 in bands[1:]:
        py1, py2 = merged[-1]
        if y1 - py2 <= max_gap:
            merged[-1] = (py1, max(py2, y2))
        else:
            merged.append((y1, y2))
    return merged


def _detect_two_column_gutter(core: np.ndarray) -> int | None:
    """
    Detect a clear central vertical gutter on A3/A4 two-column exam scans.
    Returns column split x-coordinate inside `core`, or None for single-column layouts.
    Strictly rejects false splits when printed lines or handwritten formulas cross the center
    (e.g. single-column student handwritten solution photos).
    """
    ch, cw = core.shape[:2]
    if cw < 500 or ch < 300:
        return None
    # Inspect main body region (skip narrow top cover banner / bottom page footer)
    y_top, y_bot = int(ch * 0.12), int(ch * 0.92)
    body = core[y_top:y_bot, :]
    bh = body.shape[0]
    if bh < 140:
        return None

    col_ink = (body > 0).sum(axis=0).astype(np.float32)
    z_lo, z_hi = int(cw * 0.38), int(cw * 0.62)
    # Require a genuinely empty vertical corridor (<= 0.8% of body height has ink)
    empty = col_ink <= max(2.0, bh * 0.008)
    # Bridge up to 4px of a thin vertical dashed center fold line when flanked by empty pixels
    bridged = empty.copy()
    for x in range(max(2, z_lo), min(cw - 2, z_hi)):
        if not bridged[x] and col_ink[x] <= bh * 0.16:
            left_empty = np.any(empty[max(0, x - 4) : x])
            right_empty = np.any(empty[x + 1 : min(cw, x + 5)])
            if left_empty and right_empty:
                bridged[x] = True

    best_span: tuple[int, int] | None = None
    cur_start: int | None = None
    for x in range(z_lo, z_hi):
        if bridged[x] and cur_start is None:
            cur_start = x
        elif not bridged[x] and cur_start is not None:
            if best_span is None or (x - cur_start) > (best_span[1] - best_span[0]):
                best_span = (cur_start, x)
            cur_start = None
    if cur_start is not None:
        if best_span is None or (z_hi - cur_start) > (best_span[1] - best_span[0]):
            best_span = (cur_start, z_hi)

    min_gutter_w = max(12, int(cw * 0.022))
    if not best_span or (best_span[1] - best_span[0]) < min_gutter_w:
        return None

    split_x = (best_span[0] + best_span[1]) // 2

    # Cross-stroke / cross-line guard: check the full top-to-bottom exam content (y=4%..92%)
    # to ensure no printed header/question lines or wide handwritten formulas run right across split_x!
    full_body = core[int(ch * 0.04) : int(ch * 0.92), :]
    fh = full_body.shape[0]
    h_join = cv2.dilate(
        full_body,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(9, int(cw * 0.012)), 3)),
        iterations=1,
    )
    num_lbl, _, stats, _ = cv2.connectedComponentsWithStats(h_join, connectivity=8)
    crossings = 0
    for lbl in range(1, num_lbl):
        lx = int(stats[lbl, cv2.CC_STAT_LEFT])
        lw = int(stats[lbl, cv2.CC_STAT_WIDTH])
        ly = int(stats[lbl, cv2.CC_STAT_TOP])
        lh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        # Ignore pure top centered title banner in upper 10%
        if ly + lh < int(fh * 0.11):
            continue
        if lx < split_x - 8 and (lx + lw) > split_x + 8:
            crossings += 1
    if crossings >= 1:
        return None

    # Confirm BOTH left and right halves carry substantial real content
    left_active = int((col_ink[: best_span[0]] > max(2.0, bh * 0.015)).sum())
    right_active = int((col_ink[best_span[1] :] > max(2.0, bh * 0.015)).sum())
    left_ink = float(col_ink[: best_span[0]].sum())
    right_ink = float(col_ink[best_span[1] :].sum())
    if left_active < cw * 0.12 or right_active < cw * 0.12:
        return None
    if min(left_ink, right_ink) <= 0 or max(left_ink, right_ink) / min(left_ink, right_ink) > 5.0:
        return None
    return split_x


def _extract_line_runs(strip: np.ndarray, *, row_thr: float) -> list[tuple[int, int]]:
    ch = strip.shape[0]
    row_ink = (strip > 0).sum(axis=1).astype(np.float32)
    k = max(3, int(ch * 0.0022) | 1)
    smooth = cv2.blur(row_ink.reshape(-1, 1), (1, k)).reshape(-1)
    active = smooth > row_thr
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for y, flag in enumerate(active.tolist()):
        if flag and start is None:
            start = y
        elif not flag and start is not None:
            runs.append((start, y))
            start = None
    if start is not None:
        runs.append((start, ch))
    return runs


def _adaptive_close_gap(runs: list[tuple[int, int]], ch: int) -> int:
    """Compute an intra-question vs inter-question vertical gap threshold from the page's own line spacing."""
    default_gap = max(4, int(ch * 0.016))
    if len(runs) < 4:
        return max(4, int(ch * 0.022))
    gaps = [runs[i + 1][0] - runs[i][1] for i in range(len(runs) - 1) if runs[i + 1][0] > runs[i][1]]
    if len(gaps) < 3:
        return max(4, int(ch * 0.022))
    s_gaps = sorted(gaps)
    med = float(np.median(s_gaps))
    # Detect clear bimodal gap separation (e.g., synthetic or wide-spaced blocks: intra ~30px vs inter ~90px)
    best_jump = 0.0
    best_split = None
    for a, b in zip(s_gaps, s_gaps[1:]):
        if a <= ch * 0.045 and b >= max(a * 1.45, a + 6):
            jump = b - a
            if jump > best_jump:
                best_jump = jump
                best_split = int((a + b) * 0.5)
    if best_split is not None and best_jump >= max(8.0, ch * 0.010):
        return max(4, min(int(ch * 0.040), best_split))
    # Tightly typeset real printed exam papers (like Gaokao PDFs): keep gap tight near ~1.18x median line gap
    tight = int(round(med * 1.18))
    return max(4, min(default_gap, max(tight, int(ch * 0.008))))


def _split_tall_band_on_left_text(
    col_core: np.ndarray,
    y1: int,
    y2: int,
    *,
    ch: int,
    cw: int,
    max_extra: int,
) -> list[tuple[int, int]]:
    """Split an overly tall band (>24% of column height) using left-70% text valleys so right-floating diagrams don't merge questions."""
    bh = y2 - y1
    if max_extra <= 0 or bh < int(ch * 0.24):
        return [(y1, y2)]
    # Project primarily on the left 68% text zone so right-aligned figures/graphs don't bridge question gaps
    text_w = max(30, int(cw * 0.68))
    sub = col_core[y1:y2, :text_w]
    runs = _extract_line_runs(sub, row_thr=max(1.5, text_w * 0.006))
    if len(runs) < 4:
        return [(y1, y2)]
    gaps = [
        (runs[i + 1][0] - runs[i][1], runs[i][1], runs[i + 1][0])
        for i in range(len(runs) - 1)
        if runs[i + 1][0] > runs[i][1]
    ]
    if not gaps:
        return [(y1, y2)]
    med_gap = float(np.median([g[0] for g in gaps]))
    min_piece = max(int(ch * 0.055), 32)
    # Pick distinct valleys noticeably wider than normal line spacing (or widest valleys if block is huge)
    valleys = [g for g in gaps if g[0] >= max(med_gap * 1.25, med_gap + 3.0, ch * 0.009)]
    if not valleys and bh >= int(ch * 0.45):
        # Fallback for very uniformly spaced dense pages: split at the top-k largest internal gaps
        valleys = sorted(gaps, key=lambda g: g[0], reverse=True)[: min(max_extra, max(2, int(bh / (ch * 0.18))))]
    if not valleys:
        return [(y1, y2)]
    # Greedily accept widest valleys respecting min_piece separation
    chosen_cuts: list[int] = []
    for _, gy1, gy2 in sorted(valleys, key=lambda g: g[0], reverse=True):
        mid = y1 + (gy1 + gy2) // 2
        if mid - y1 < min_piece or y2 - mid < min_piece:
            continue
        if any(abs(mid - prev) < min_piece for prev in chosen_cuts):
            continue
        chosen_cuts.append(mid)
        if len(chosen_cuts) >= max_extra:
            break
    if not chosen_cuts:
        return [(y1, y2)]
    pts = [y1, *sorted(chosen_cuts), y2]
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]


def _absorb_orphan_lines(bands: list[tuple[int, int]], ch: int) -> list[tuple[int, int]]:
    """Never drop a real 1-line question or wrapped trailing line (e.g. '为 ___.' / 'a = ___.').

    1. First pair adjacent thin lines (e.g. a 2-line short question like Q13) into one self-contained block.
    2. Then absorb any remaining orphan trailing line upward into its preceding question block
       (or downward only if clearly closer to the next block), leaving bottom page footers alone.
    """
    if len(bands) <= 1:
        return bands
    thin_h = max(14, int(ch * 0.022))
    max_join = max(12, int(ch * 0.032))
    out = list(bands)
    # Pass 1: pair consecutive thin lines (e.g. stem + short blank line of a 2-line question)
    i = 0
    while i + 1 < len(out):
        y1, y2 = out[i]
        ny1, ny2 = out[i + 1]
        is_footer = (i + 1 == len(out) - 1) and ny1 > int(ch * 0.91)
        if not is_footer and (y2 - y1) < thin_h and (ny2 - ny1) < thin_h and (ny1 - y2) <= max_join:
            out[i] = (y1, ny2)
            out.pop(i + 1)
            continue
        i += 1
    # Pass 2: absorb remaining single orphan continuation lines, preferring upward merge (text flows top-down)
    changed = True
    while changed and len(out) > 1:
        changed = False
        for i, (y1, y2) in enumerate(out):
            if (y2 - y1) >= thin_h:
                continue
            if i == len(out) - 1 and y1 > int(ch * 0.91):
                continue
            gap_prev = (y1 - out[i - 1][1]) if i > 0 else 10**9
            gap_next = (out[i + 1][0] - y2) if i + 1 < len(out) else 10**9
            if min(gap_prev, gap_next) <= max_join:
                if gap_prev <= max_join and gap_prev <= gap_next * 1.35:
                    out[i - 1] = (out[i - 1][0], max(out[i - 1][1], y2))
                else:
                    out[i + 1] = (min(y1, out[i + 1][0]), out[i + 1][1])
                out.pop(i)
                changed = True
                break
    return out


def _segment_column_bands(
    col_core: np.ndarray,
    *,
    x_offset: int,
    y_offset: int,
    full_w: int,
    full_h: int,
    max_blocks: int,
    column_no: int,
) -> list[dict[str, Any]]:
    ch, cw = col_core.shape[:2]
    if ch < 30 or cw < 30:
        return []
    row_thr = max(2.0, cw * 0.008)
    bands = _extract_line_runs(col_core, row_thr=row_thr)
    if not bands:
        return []

    close_gap = _adaptive_close_gap(bands, ch)
    merged = _merge_bands(bands, close_gap)
    merged = _absorb_orphan_lines(merged, ch)

    # Split overly tall merged bands (e.g., tightly typeset Gaokao pages or pages with right-aligned diagrams)
    refined: list[tuple[int, int]] = []
    for by1, by2 in merged:
        budget = max(0, max_blocks - len(refined) - (len(merged) - len(refined)))
        if (by2 - by1) >= int(ch * 0.24) and budget > 0:
            refined.extend(_split_tall_band_on_left_text(col_core, by1, by2, ch=ch, cw=cw, max_extra=min(budget, 8)))
        else:
            refined.append((by1, by2))
    merged = _absorb_orphan_lines(refined, ch)

    min_h = max(10, int(ch * 0.011))
    while len(merged) > max_blocks:
        gaps = [(merged[i + 1][0] - merged[i][1], i) for i in range(len(merged) - 1)]
        if not gaps:
            break
        _, merge_idx = min(gaps)
        merged[merge_idx] = (merged[merge_idx][0], merged[merge_idx + 1][1])
        merged.pop(merge_idx + 1)

    regions: list[dict[str, Any]] = []
    for y1, y2 in merged:
        if y2 - y1 < min_h:
            continue
        # Skip narrow centered page-number footers at the very bottom of printed exam sheets
        if y1 > int(ch * 0.92) and (y2 - y1) < int(ch * 0.025):
            continue
        sub = col_core[y1:y2, :]
        col_ink = (sub > 0).sum(axis=0)
        col_thr = max(2, int((y2 - y1) * 0.010))
        xs = np.where(col_ink > col_thr)[0]
        if xs.size < cw * 0.10:
            continue
        x1 = int(xs[0])
        x2 = int(xs[-1]) + 1
        pad_x = int(full_w * 0.012)
        pad_y = int(full_h * 0.008)
        gx1 = max(x_offset, x_offset + x1 - pad_x)
        gy1 = max(0, y_offset + y1 - pad_y)
        gx2 = min(x_offset + cw + pad_x, full_w, x_offset + x2 + pad_x)
        gy2 = min(full_h, y_offset + y2 + pad_y)
        if gx2 <= gx1 or gy2 <= gy1:
            continue
        box = [
            int(round(gx1 * 1000 / full_w)),
            int(round(gy1 * 1000 / full_h)),
            int(round(gx2 * 1000 / full_w)),
            int(round(gy2 * 1000 / full_h)),
        ]
        regions.append(
            {
                "box": box,
                "column": column_no,
                "height_ratio": round((gy2 - gy1) / full_h, 3),
                "width_ratio": round((gx2 - gx1) / full_w, 3),
                "ink_density": round(float(np.mean(sub > 0)), 3),
                "line_hint": max(1, round((gy2 - gy1) / max(1, ch * 0.022))),
            }
        )
    return regions[:max_blocks]


def detect_question_regions_bgr(img_bgr: np.ndarray, max_blocks: int = 24) -> list[dict[str, Any]]:
    """
    Segment single-column OR two-column (A3/A4 double-column) exam pages into ordered question bands.
    Automatically crops dark desk backgrounds on phone photos, applies illumination-normalized
    binarization, verifies cross-stroke safety before two-column splitting, and uses adaptive
    question-gap splitting so real exam pages segment cleanly in exact reading order.
    """
    if img_bgr is None or img_bgr.size == 0:
        return []
    h, w = img_bgr.shape[:2]
    if h < 60 or w < 60:
        return []
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
    paper_gray, rx1, ry1 = _extract_paper_region(gray)
    if paper_gray.size == 0:
        return []
    core = _binarize_exam_page(paper_gray)

    split_x = _detect_two_column_gutter(core)
    if split_x is not None:
        per_col = max(1, (max_blocks + 1) // 2)
        left_regions = _segment_column_bands(
            core[:, :split_x],
            x_offset=rx1,
            y_offset=ry1,
            full_w=w,
            full_h=h,
            max_blocks=per_col,
            column_no=1,
        )
        right_regions = _segment_column_bands(
            core[:, split_x:],
            x_offset=rx1 + split_x,
            y_offset=ry1,
            full_w=w,
            full_h=h,
            max_blocks=max(1, max_blocks - len(left_regions)),
            column_no=2,
        )
        regions = (left_regions + right_regions)[:max_blocks]
    else:
        regions = _segment_column_bands(
            core,
            x_offset=rx1,
            y_offset=ry1,
            full_w=w,
            full_h=h,
            max_blocks=max_blocks,
            column_no=1,
        )

    for idx, reg in enumerate(regions, start=1):
        reg["order"] = idx
    return regions


def detect_question_regions_file(path: Path, max_blocks: int = 24) -> list[dict[str, Any]]:
    """Windows Unicode-path-safe exam question block segmentation."""
    raw = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img is None:
        return []
    return detect_question_regions_bgr(img, max_blocks=max_blocks)


def crop_normalized_box(img_bgr: np.ndarray, box: list[int] | None) -> np.ndarray:
    """Crop an image by a normalized [0..1000] box with safe clamping."""
    if img_bgr is None or img_bgr.size == 0:
        return img_bgr
    h, w = img_bgr.shape[:2]
    if not box or len(box) != 4:
        return img_bgr
    x1 = max(0, min(w - 1, int(round(float(box[0]) * w / 1000))))
    y1 = max(0, min(h - 1, int(round(float(box[1]) * h / 1000))))
    x2 = max(x1 + 1, min(w, int(round(float(box[2]) * w / 1000))))
    y2 = max(y1 + 1, min(h, int(round(float(box[3]) * h / 1000))))
    return img_bgr[y1:y2, x1:x2]
