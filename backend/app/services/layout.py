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


def detect_question_regions_bgr(img_bgr: np.ndarray, max_blocks: int = 24) -> list[dict[str, Any]]:
    """Segment a single-column exam page into ordered question bands via ink projection profiles.

    Returns normalized boxes [x1, y1, x2, y2] (0..1000) sorted top-to-bottom. Works purely on CPU
    and is Unicode-path safe when called through ``detect_question_regions_file``.
    """
    if img_bgr is None or img_bgr.size == 0:
        return []
    h, w = img_bgr.shape[:2]
    if h < 60 or w < 60:
        return []
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    # Otsu inverse binarization: dark ink -> 255, paper background -> 0
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Remove page borders / scanner edge shadows
    mx, my = int(w * 0.012), int(h * 0.012)
    core = binary[my : h - my, mx : w - mx]
    if core.size == 0:
        return []
    ch, cw = core.shape[:2]
    row_ink = (core > 0).sum(axis=1).astype(np.float32)
    # Smooth row profile to suppress scan noise speckles
    k = max(3, int(ch * 0.004) | 1)
    smooth = cv2.blur(row_ink.reshape(-1, 1), (1, k)).reshape(-1)
    row_thr = max(2.0, cw * 0.008)
    active = smooth > row_thr

    # Close row gaps inside one question (sub-lines / formula spacing / option rows)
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

    # First merge lines separated by small in-question gaps, then split/trim oversize bands
    merged = _merge_bands(bands, close_gap)
    min_h = max(10, int(ch * 0.018))
    # If too many bands, merge closest adjacent gaps until <= max_blocks
    while len(merged) > max_blocks:
        gaps = []
        for i in range(len(merged) - 1):
            gaps.append((merged[i + 1][0] - merged[i][1], i))
        if not gaps:
            break
        _, merge_idx = min(gaps)
        merged[merge_idx] = (merged[merge_idx][0], merged[merge_idx + 1][1])
        merged.pop(merge_idx + 1)

    regions: list[dict[str, Any]] = []
    line_count_hint = max(1, int(ch * 0.022 / max(1, k)))
    for y1, y2 in merged:
        if y2 - y1 < min_h:
            continue
        # Fine-tune top/bottom against local ink rows
        sub = core[y1:y2, :]
        col_ink = (sub > 0).sum(axis=0)
        col_thr = max(2, int((y2 - y1) * 0.012))
        xs = np.where(col_ink > col_thr)[0]
        if xs.size < cw * 0.12:
            continue
        x1 = int(xs[0])
        x2 = int(xs[-1]) + 1
        # Pad slightly so handwriting / annotations at edges remain inside the box
        pad_x = int(w * 0.014)
        pad_y = int(h * 0.010)
        gx1 = max(0, mx + x1 - pad_x)
        gy1 = max(0, my + y1 - pad_y)
        gx2 = min(w, mx + x2 + pad_x)
        gy2 = min(h, my + y2 + pad_y)
        if gx2 <= gx1 or gy2 <= gy1:
            continue
        box = [
            int(round(gx1 * 1000 / w)),
            int(round(gy1 * 1000 / h)),
            int(round(gx2 * 1000 / w)),
            int(round(gy2 * 1000 / h)),
        ]
        regions.append(
            {
                "box": box,
                "order": len(regions) + 1,
                "height_ratio": round((gy2 - gy1) / h, 3),
                "width_ratio": round((gx2 - gx1) / w, 3),
                "ink_density": round(float(np.mean(sub > 0)), 3),
                "line_hint": max(1, round((gy2 - gy1) / max(1, ch * 0.022))),
            }
        )
    return regions[:max_blocks]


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
