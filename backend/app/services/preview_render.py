"""Render the very PDF used for download. Call only after checking access on each request."""

import hashlib
import io
import json
from collections import OrderedDict
from contextlib import closing
from threading import Lock

import pypdfium2 as pdfium
from fastapi import HTTPException, Response

from app.services import omr
from app.services.print_layout import Layout, PreviewKind, SpacingMode, normalize_spacing, resolve_sheet_size

_pdfs: OrderedDict[bytes, bytes] = OrderedDict()
_cache_lock = Lock()
_pdfium_lock = Lock()  # PDFium calls on different documents also need serialization.


def document(paper, sid: str, kind: PreviewKind, layout: Layout, spacing: SpacingMode = "writing"):
    sp = normalize_spacing(spacing)
    data = [
        "render_v2",
        type(paper).__name__,
        paper.exam.tenant_id,
        paper.exam.created_by,
        paper.exam.id,
        paper.id,
        sid,
        getattr(paper, "token", None),
        paper.exam.title,
        paper.exam.stage,
        paper.total_score,
        paper.items,
        kind,
        layout,
        sp,
    ]
    key = hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True).encode()
    ).digest()
    with _cache_lock:
        if key in _pdfs:
            _pdfs.move_to_end(key)
            return key.hex()[:12], _pdfs[key]
    try:
        pdf = (
            omr.sheet_pdf(paper, sid, layout, spacing=sp)
            if kind == "sheet"
            else omr.pdf(paper, sid, kind, layout=layout, spacing=sp)
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    with _cache_lock:
        pdf = _pdfs.setdefault(key, pdf)
        if len(_pdfs) > 24:
            _pdfs.popitem(last=False)
    return key.hex()[:12], pdf


def metadata(paper, sid, kind, layout, spacing: SpacingMode = "writing"):
    sp = normalize_spacing(spacing)
    revision, pdf = document(paper, sid, kind, layout, spacing=sp)
    with _pdfium_lock, closing(pdfium.PdfDocument(pdf)) as doc:
        count = len(doc)
        w, h = (round(pt * 25.4 / 72) for pt in doc.get_page_size(0))
    pages = []
    for n in range(1, count + 1):
        sheet = (n + 1) // 2
        pages.append(
            {
                "page": n,
                "sheet_no": sheet,
                "side": "front" if n % 2 else "back",
                "label": f"第 {sheet} 张 · " + ("正面" if n % 2 else "背面"),
                "sub_pages": [2 * n - 1, 2 * n] if w > h else [n],
            }
        )
    return {
        "paper_id": paper.id,
        "kind": kind,
        "layout": layout,
        "spacing": sp,
        "paper_size": resolve_sheet_size(layout),
        "orientation": "landscape" if w > h else "portrait",
        "width_mm": w,
        "height_mm": h,
        "page_count": count,
        "sheet_count": (count + 1) // 2,
        "revision": revision,
        "pages": pages,
    }


def png(paper, sid, kind, layout, page_no, scale, revision, spacing: SpacingMode = "writing"):
    sp = normalize_spacing(spacing)
    current, pdf = document(paper, sid, kind, layout, spacing=sp)
    if revision and current != revision:
        raise HTTPException(409, "试卷已更新，请刷新预览")
    with _pdfium_lock, closing(pdfium.PdfDocument(pdf)) as doc:
        if not 1 <= page_no <= len(doc):
            raise HTTPException(404, "页码超出范围")
        page = doc[page_no - 1]
        try:
            bitmap = page.render(scale=scale)
            try:
                image = bitmap.to_pil().copy()
            finally:
                bitmap.close()
        finally:
            page.close()
    buf = io.BytesIO()
    image.save(buf, "PNG", compress_level=3)
    return Response(
        buf.getvalue(),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )
