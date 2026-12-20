"""
Pluggable Local OCR & Formula Recognition Sidecar Connector.
Supports PaddleOCR (PP-StructureV3 / PP-FormulaNet), Pix2Text, or MinerU HTTP sidecars
for zero-LLM-cost fill-in dual-channel verification and high-throughput school batch scanning.
Gracefully degrades when LOCAL_OCR_URL is not configured.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from app.core.config import get_settings


def local_ocr_status() -> dict[str, Any]:
    s = get_settings()
    url = (s.LOCAL_OCR_URL or "").strip()
    return {
        "configured": bool(url),
        "provider": s.LOCAL_OCR_PROVIDER or "paddleocr",
        "endpoint": url if url else None,
    }


def recognize_crop_local(image_path: Path, box: list[int] | None = None, timeout: float = 8.0) -> dict[str, Any] | None:
    """
    Send an exam page or question crop to the configured local OCR sidecar.
    Expected sidecar response JSON: {"text": "...", "latex": "...", "confidence": 0.92}
    Returns None if sidecar is unconfigured or unreachable.
    """
    s = get_settings()
    url = (s.LOCAL_OCR_URL or "").strip()
    if not url or not image_path.exists():
        return None
    try:
        raw_bytes = image_path.read_bytes()
        payload = {
            "provider": s.LOCAL_OCR_PROVIDER or "paddleocr",
            "image_base64": base64.b64encode(raw_bytes).decode("ascii"),
            "box": box,
        }
        headers = {"Content-Type": "application/json"}
        if s.LOCAL_OCR_TOKEN.strip():
            headers["Authorization"] = f"Bearer {s.LOCAL_OCR_TOKEN.strip()}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        latex = str(body.get("latex") or "").strip()
        plain = str(body.get("text") or "").strip()
        text = str(body.get("latex") or body.get("text") or "").strip()
        conf = float(body.get("confidence", 0.85))
        return {
            "text": text,
            "text_plain": plain,
            "latex": latex,
            "confidence": max(0.0, min(1.0, conf)),
            "provider": str(body.get("provider") or s.LOCAL_OCR_PROVIDER),
            "lines": body.get("lines") or [],
        }
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None
