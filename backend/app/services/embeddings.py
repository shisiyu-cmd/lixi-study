"""Optional real embedding retrieval channel with pre-computed NPZ cache.

When ``EMBEDDING_MODEL`` is configured (e.g. DashScope text-embedding-v3 through the
OpenAI-compatible endpoint, or a local sentence-transformers / bge-small-zh model),
Knowledge Library retrieval fuses a real embedding ranking with BM25F + LSA via RRF.
When unset or unavailable, callers silently fall back to the existing local LSA layer.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from app.core.config import get_settings

_QUERY_CACHE: dict[tuple[str, str], list[float] | None] = {}


def cache_path() -> Path:
    return get_settings().backend_root / "data" / "kb_embeddings.npz"


def is_configured() -> bool:
    return bool((get_settings().EMBEDDING_MODEL or "").strip())


def _embed_via_openai_compatible(texts: list[str], model: str) -> list[list[float]] | None:
    from app.services.ai_providers import resolve_provider_runtime

    _, resolved_base, resolved_key, _ = resolve_provider_runtime()
    settings = get_settings()
    api_key = (resolved_key or settings.VISION_API_KEY or "").strip()
    base_url = (resolved_base or settings.VISION_BASE_URL or "").strip().rstrip("/")
    if not api_key or not base_url:
        return None
    try:
        import httpx

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        resp = httpx.post(
            f"{base_url}/embeddings",
            headers=headers,
            json={"model": model, "input": texts, "encoding_format": "float"},
            timeout=15.0,
        )
        if resp.status_code >= 400:
            return None
        data = resp.json().get("data") or []
        data.sort(key=lambda x: int(x.get("index", 0)))
        vectors = [list(map(float, row.get("embedding") or [])) for row in data]
        return vectors if len(vectors) == len(texts) and all(vectors) else None
    except Exception:
        return None


def _embed_via_local(texts: list[str], model: str) -> list[list[float]] | None:
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore

        model_path = Path(model)
        if not (model_path.exists() or "/" in model or model.startswith(("BAAI", "bge", "paraphrase"))):
            return None
        st = SentenceTransformer(str(model_path) if model_path.exists() else model)
        arr = st.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [list(map(float, row)) for row in arr]
    except Exception:
        return None


def embed_texts(texts: list[str]) -> list[list[float]] | None:
    """Embed a batch of texts with the configured provider; returns None when unavailable."""
    model = (get_settings().EMBEDDING_MODEL or "").strip()
    if not model or not texts:
        return None
    # Provider hints: DashScope / OpenAI-compatible cloud models go through HTTP; local paths/models via ST.
    lower = model.lower()
    if lower.startswith(("text-embedding", "qwen", "embedding-")) or "dashscope" in get_settings().VISION_BASE_URL:
        vecs = _embed_via_openai_compatible(texts, model)
        if vecs:
            return vecs
    vecs = _embed_via_local(texts, model)
    if vecs:
        return vecs
    return _embed_via_openai_compatible(texts, model)


def embed_query(text: str) -> list[float] | None:
    model = (get_settings().EMBEDDING_MODEL or "").strip()
    if not model or not text.strip():
        return None
    key = (model, text.strip())
    if key in _QUERY_CACHE:
        return _QUERY_CACHE[key]
    vecs = embed_texts([text.strip()])
    vec = vecs[0] if vecs else None
    _QUERY_CACHE[key] = vec
    return vec


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-9 or nb <= 1e-9:
        return 0.0
    return dot / (na * nb)


def precomputed_scores(stage: str, subject: str, codes: list[str], query: str) -> dict[str, float]:
    """Cosine scores from ``backend/data/kb_embeddings.npz`` for the filtered node set only (zero cross-subject bleed)."""
    if not is_configured() or not codes or not query:
        return {}
    path = cache_path()
    if not path.exists():
        return {}
    try:
        import numpy as np

        data = np.load(path, allow_pickle=False)
        stored_model = str(data["model"]) if "model" in data.files else ""
        if stored_model and stored_model != (get_settings().EMBEDDING_MODEL or "").strip():
            return {}
        cache_codes = [str(c) for c in data["codes"].tolist()]
        vectors = data["vectors"]
        index = {c: i for i, c in enumerate(cache_codes)}
        qv = embed_query(query)
        if not qv:
            return {}
        allowed = set(codes)
        scores: dict[str, float] = {}
        for code in allowed:
            if code in index:
                v = vectors[index[code]].tolist()
                sim = _cosine(qv, v)
                if sim > 0.1:
                    scores[code] = sim
        return scores
    except Exception:
        return {}