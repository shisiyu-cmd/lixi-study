"""理析学情 · 本地 OCR / 公式识别 Sidecar（Phase 5）.

独立轻量 FastAPI 服务，提供标准 ``POST /recognize`` 接口：
  request:  {"image_base64": "...", "box": [x1,y1,x2,y2] | null, "provider": "rapidocr" | "pix2text" | "auto"}
  response: {"text": "...", "latex": "...", "confidence": 0.92, "provider": "rapidocr", "lines": [...]}

后端只需在 ``backend/.env`` 配置：
  LOCAL_OCR_URL=http://127.0.0.1:9100/recognize
  LOCAL_OCR_PROVIDER=rapidocr
零其他配置即可与 ``backend/app/services/ocr_bridge.py`` 对接。
"""

from __future__ import annotations

import base64
import hmac
import io
import os
import threading
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

app = FastAPI(title="理析学情本地 OCR Sidecar", version="1.0.0")

_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {}


class RecognizeRequest(BaseModel):
    image_base64: str = Field(min_length=16)
    box: list[int] | None = None
    provider: str = "auto"


def _decode_image(image_base64: str, box: list[int] | None) -> Image.Image:
    raw = image_base64.strip()
    if raw.startswith("data:") and "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw, validate=False)
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"无法解码图片: {type(exc).__name__}") from exc
    if box and len(box) == 4:
        w, h = img.size
        try:
            x1 = max(0, min(w - 1, int(round(float(box[0]) * w / 1000))))
            y1 = max(0, min(h - 1, int(round(float(box[1]) * h / 1000))))
            x2 = max(x1 + 1, min(w, int(round(float(box[2]) * w / 1000))))
            y2 = max(y1 + 1, min(h, int(round(float(box[3]) * h / 1000))))
        except (TypeError, ValueError):
            x1, y1, x2, y2 = 0, 0, w, h
        img = img.crop((x1, y1, x2, y2))
    return img


def _get_rapidocr():
    with _LOCK:
        if "rapidocr" not in _CACHE:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore

            _CACHE["rapidocr"] = RapidOCR()
        return _CACHE["rapidocr"]


def _get_pix2text():
    with _LOCK:
        if "pix2text" not in _CACHE:
            from pix2text import Pix2Text  # type: ignore

            _CACHE["pix2text"] = Pix2Text.from_config()
        return _CACHE["pix2text"]


def _run_rapidocr(img: Image.Image) -> dict[str, Any]:
    import numpy as np

    engine = _get_rapidocr()
    arr = np.array(img)
    result, _elapse = engine(arr)
    ordered: list[tuple[float, float, str, float]] = []
    for item in result or []:
        try:
            # RapidOCR returns [box_points, text, score]
            box_pts = item[0]
            text = str(item[1]).strip()
            score = float(item[2])
            xs = [float(p[0]) for p in box_pts]
            ys = [float(p[1]) for p in box_pts]
            ordered.append((min(ys), min(xs), text, score))
        except Exception:
            continue
    # Sort in natural reading order: top-to-bottom, then left-to-right
    ordered.sort(key=lambda row: (round(row[0] / 12.0), row[1]))
    lines: list[dict[str, Any]] = []
    for _y, _x, text, score in ordered:
        if text:
            lines.append({"text": text, "confidence": round(max(0.0, min(1.0, score)), 3)})
    text = "\n".join(x["text"] for x in lines)
    conf = sum(x["confidence"] for x in lines) / len(lines) if lines else 0.0
    return {"text": text, "latex": "", "confidence": round(conf, 3), "provider": "rapidocr", "lines": lines}


def _run_pix2text(img: Image.Image) -> dict[str, Any]:
    import numpy as np

    engine = _get_pix2text()
    arr = np.array(img)
    try:
        out = engine.recognize(arr, return_text=True)
    except TypeError:
        out = engine.recognize(arr)
    text = str(out.get("text", "")).strip() if isinstance(out, dict) else str(out).strip()
    latex = str(out.get("latex", "")).strip() if isinstance(out, dict) else ""
    if not text and latex:
        text = latex
    return {
        "text": text,
        "latex": latex,
        "confidence": 0.85 if text else 0.0,
        "provider": "pix2text",
        "lines": [{"text": text, "confidence": 0.85}] if text else [],
    }


def _dev_mock_result(img: Image.Image) -> dict[str, Any]:
    text = os.getenv("OCR_SIDECAR_MOCK_TEXT", "12+3=15").strip()
    lines = [{"text": part.strip(), "confidence": 0.91} for part in text.split("\n") if part.strip()]
    return {
        "text": text,
        "latex": os.getenv("OCR_SIDECAR_MOCK_LATEX", "").strip(),
        "confidence": 0.91 if text else 0.0,
        "provider": "dev-mock",
        "lines": lines,
    }


def recognize_image(img: Image.Image, provider: str = "auto") -> dict[str, Any]:
    """Run configured OCR engines. Exposed separately for unit testing."""
    if os.getenv("OCR_SIDECAR_DEV_MOCK", "").strip().lower() in ("1", "true", "yes"):
        return _dev_mock_result(img)
    prov = (provider or "auto").strip().lower()
    if prov in ("paddleocr", "rapid"):
        prov = "rapidocr"
    errors: list[str] = []
    if prov in ("rapidocr", "paddleocr", "auto"):
        try:
            return _run_rapidocr(img)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"rapidocr: {type(exc).__name__}")
            if prov != "auto":
                raise HTTPException(503, f"RapidOCR 不可用（请安装 rapidocr-onnxruntime）: {type(exc).__name__}") from exc
    if prov in ("pix2text", "auto"):
        try:
            return _run_pix2text(img)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"pix2text: {type(exc).__name__}")
            if prov != "auto":
                raise HTTPException(503, "Pix2Text 不可用（请安装 pix2text）") from exc
    raise HTTPException(503, "本地 OCR 引擎不可用：" + "；".join(errors or ["未安装 rapidocr-onnxruntime / pix2text"]))


@app.get("/health")
def health() -> dict[str, Any]:
    available: list[str] = []
    try:
        import rapidocr_onnxruntime  # type: ignore  # noqa: F401

        available.append("rapidocr")
    except Exception:
        pass
    try:
        import pix2text  # type: ignore  # noqa: F401

        available.append("pix2text")
    except Exception:
        pass
    if os.getenv("OCR_SIDECAR_DEV_MOCK", "").strip().lower() in ("1", "true", "yes"):
        available.append("dev-mock")
    return {"status": "ok", "available": available}


@app.post("/recognize")
def recognize(req: RecognizeRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    token = os.getenv("LOCAL_OCR_TOKEN", "").strip()
    if token:
        scheme, _, supplied = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(supplied.encode(), token.encode()):
            raise HTTPException(401, "OCR 认证失败", headers={"WWW-Authenticate": "Bearer"})
    img = _decode_image(req.image_base64, req.box)
    result = recognize_image(img, req.provider)
    result.setdefault("lines", [])
    return result