"""Image enhancement and handwritten/red-pen ink erasure for clean mistake-notebook retries."""

from __future__ import annotations

from pathlib import Path
import cv2
import numpy as np


def erase_handwriting_file(src_path: Path, dst_path: Path) -> Path:
    """
    Remove colored teacher grading marks (red/pink) and student blue/purple pen handwriting
    while preserving crisp black printed exam text and thick black diagrams.
    Uses byte-buffer decode/encode so Windows non-ASCII (Chinese) file paths always work.
    """
    raw = np.frombuffer(src_path.read_bytes(), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("无法读取试卷图片")

    cleaned = erase_handwriting_bgr(img)
    ok, encoded = cv2.imencode(".jpg", cleaned, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    if not ok:
        raise ValueError("去手写图片编码失败")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_bytes(encoded.tobytes())
    return dst_path


def erase_handwriting_bgr(img: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)

    # 1. Detect red/magenta teacher markings and blue/indigo/purple/green student pen ink
    red_mask = ((h <= 14) | (h >= 162)) & (s >= 42) & (v >= 35)
    blue_mask = (h >= 92) & (h <= 148) & (s >= 38) & (v >= 30)
    green_mask = (h >= 38) & (h <= 85) & (s >= 55) & (v >= 35)
    ink_mask = ((red_mask | blue_mask | green_mask).astype(np.uint8)) * 255

    # Dilate slightly to cover anti-aliased pen halos
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    ink_mask = cv2.dilate(ink_mask, kernel, iterations=1)

    # 2. Inpaint colored ink smoothly from surrounding paper background
    out = cv2.inpaint(img, ink_mask, 5, cv2.INPAINT_TELEA) if np.any(ink_mask) else img.copy()

    # 3. Gentle paper brightness normalization that preserves thick black printed diagrams
    gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
    paper_ref = max(float(np.percentile(gray, 90)), 160.0)
    scale = min(1.35, 250.0 / paper_ref)
    norm = np.clip(gray.astype(np.float32) * scale, 0, 255).astype(np.uint8)
    return cv2.cvtColor(norm, cv2.COLOR_GRAY2BGR)
