"""
Local OpenCV Exam Layout & Diagram Auto-Detector.
Inspired by MinerU / PaddleOCR (PP-DocLayout) / Pix2Text layout segmentation pipelines.
Uses adaptive binarization + morphological closing + contour aspect/ink-density heuristics
to detect diagram/figure regions and question bands in <80ms on CPU (zero heavy weights).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np


def detect_figure_regions_bgr(img_bgr: np.ndarray, max_regions: int = 8) -> list[dict[str, Any]]:
    """
    Detect candidate diagram/figure boxes (normalized 0..1000 [x1, y1, x2, y2]) on an exam scan page.
    Filters out tiny text lines, thin page borders, and solid dark margins.
    """
    if img_bgr is None or img_bgr.size == 0:
        return []
    h, w = img_bgr.shape[:2]
    page_area = float(h * w)

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    # Adaptive inverse threshold catches diagrams under uneven phone lighting
    binary = cv2.adaptiveThreshold(
        blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 11
    )

    # Dilate with moderate rectangular kernel to connect adjacent figure lines/labels without merging whole page
    kx = max(5, int(w * 0.018))
    ky = max(5, int(h * 0.016))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky))
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    dilated = cv2.dilate(closed, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)), iterations=1)

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates: list[dict[str, Any]] = []

    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area_ratio = (bw * bh) / page_area
        # Keep genuine figure/question blocks (between 1.5% and 78% of page area)
        if area_ratio < 0.015 or area_ratio > 0.78:
            continue
        if bw < w * 0.10 or bh < h * 0.06:
            continue
        aspect = bw / max(bh, 1)
        if aspect < 0.22 or aspect > 5.5:
            continue
        # Check raw ink density inside the bounding box (diagrams have 1.5%..55% ink pixels)
        roi = binary[y : y + bh, x : x + bw]
        ink_density = float(np.mean(roi > 0))
        if ink_density < 0.012 or ink_density > 0.60:
            continue

        # Expand slightly by 1.5% padding so labels/axes aren't clipped
        pad_x = int(w * 0.015)
        pad_y = int(h * 0.015)
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(w, x + bw + pad_x)
        y2 = min(h, y + bh + pad_y)

        norm_box = [
            int(round(x1 * 1000 / w)),
            int(round(y1 * 1000 / h)),
            int(round(x2 * 1000 / w)),
            int(round(y2 * 1000 / h)),
        ]
        # Classify as "figure" (tall/square compact diagram) vs "block" (wide question band)
        kind = "figure" if (0.4 <= aspect <= 2.8 and bh >= h * 0.09) else "block"
        candidates.append(
            {
                "box": norm_box,
                "kind": kind,
                "area_ratio": round(area_ratio, 3),
                "ink_density": round(ink_density, 3),
            }
        )

    # Sort top-to-bottom, preferring figures first when overlapping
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
    dark_mask = (norm < 222).astype(np.uint8) * 255
    return cv2.bitwise_and(cv2.bitwise_or(otsu, adaptive), dark_mask)


def _detect_two_column_gutter(core: np.ndarray) -> int | None:
    """
    Detect a clear central vertical gutter on A3/A4 two-column exam scans.
    Returns column split x-coordinate inside `core`, or None for single-column layouts.
    Tolerates a thin 1-4px vertical dashed fold line running down the center of the gutter.
    """
    ch, cw = core.shape[:2]
    if cw < 320 or ch < 200:
        return None
    # Inspect main body region (skip top cover banner / bottom page footer)
    y_top, y_bot = int(ch * 0.14), int(ch * 0.92)
    body = core[y_top:y_bot, :]
    bh = body.shape[0]
    if bh < 100:
        return None

    col_ink = (body > 0).sum(axis=0).astype(np.float32)
    # Search central zone 36%..64% for a low-ink gutter valley
    z_lo, z_hi = int(cw * 0.36), int(cw * 0.64)
    # A column is "empty" if <= 1.2% of body height has ink
    empty = col_ink <= max(2.0, bh * 0.012)
    # Bridge up to 4px of a thin vertical dashed center fold line when flanked by empty pixels
    bridged = empty.copy()
    for x in range(max(2, z_lo), min(cw - 2, z_hi)):
        if not bridged[x] and col_ink[x] <= bh * 0.18:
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

    min_gutter_w = max(8, int(cw * 0.018))
    if not best_span or (best_span[1] - best_span[0]) < min_gutter_w:
        return None

    split_x = (best_span[0] + best_span[1]) // 2
    # Confirm BOTH left and right halves carry substantial real content
    left_active = int((col_ink[: best_span[0]] > max(2.0, bh * 0.015)).sum())
    right_active = int((col_ink[best_span[1] :] > max(2.0, bh * 0.015)).sum())
    left_ink = float(col_ink[: best_span[0]].sum())
    right_ink = float(col_ink[best_span[1] :].sum())
    if left_active < cw * 0.10 or right_active < cw * 0.10:
        return None
    if min(left_ink, right_ink) <= 0 or max(left_ink, right_ink) / min(left_ink, right_ink) > 6.0:
        return None
    return split_x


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
    row_ink = (col_core > 0).sum(axis=1).astype(np.float32)
    k = max(3, int(ch * 0.004) | 1)
    smooth = cv2.blur(row_ink.reshape(-1, 1), (1, k)).reshape(-1)
    row_thr = max(2.0, cw * 0.008)
    active = smooth > row_thr

    close_gap = max(4, int(ch * 0.022))
    bands: list[tuple[int, int]] = []
    start: int | None = None
    for y, flag in enumerate(active.tolist()):
        if flag and start is None:
            start = y
        elif not flag and start is not None:
            bands.append((start, y))
            start = None
    if start is not None:
        bands.append((start, ch))
    if not bands:
        return []

    merged = _merge_bands(bands, close_gap)
    min_h = max(10, int(ch * 0.018))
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
        sub = col_core[y1:y2, :]
        col_ink = (sub > 0).sum(axis=0)
        col_thr = max(2, int((y2 - y1) * 0.012))
        xs = np.where(col_ink > col_thr)[0]
        if xs.size < cw * 0.12:
            continue
        x1 = int(xs[0])
        x2 = int(xs[-1]) + 1
        pad_x = int(full_w * 0.012)
        pad_y = int(full_h * 0.010)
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
    Uses illumination-normalized adaptive binarization + automatic central gutter detection so
    uneven phone lighting and two-column papers segment in exact reading order (left col -> right col).
    """
    if img_bgr is None or img_bgr.size == 0:
        return []
    h, w = img_bgr.shape[:2]
    if h < 60 or w < 60:
        return []
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
    binary = _binarize_exam_page(gray)

    # Remove page borders / scanner edge shadows
    mx, my = int(w * 0.012), int(h * 0.012)
    core = binary[my : h - my, mx : w - mx]
    if core.size == 0:
        return []

    split_x = _detect_two_column_gutter(core)
    if split_x is not None:
        per_col = max(1, (max_blocks + 1) // 2)
        left_regions = _segment_column_bands(
            core[:, :split_x],
            x_offset=mx,
            y_offset=my,
            full_w=w,
            full_h=h,
            max_blocks=per_col,
            column_no=1,
        )
        right_regions = _segment_column_bands(
            core[:, split_x:],
            x_offset=mx + split_x,
            y_offset=my,
            full_w=w,
            full_h=h,
            max_blocks=max(1, max_blocks - len(left_regions)),
            column_no=2,
        )
        regions = (left_regions + right_regions)[:max_blocks]
    else:
        regions = _segment_column_bands(
            core,
            x_offset=mx,
            y_offset=my,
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
