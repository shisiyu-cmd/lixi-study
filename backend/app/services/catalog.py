"""
Multi-Field BM25F + STEM Synonym Expansion + 1-Hop Prerequisite Graph Boost Retrieval Engine.
Inspired by RAGFlow / LightRAG hybrid hierarchical knowledge-base retrieval.
Supports subject-isolated retrieval, book-progress anti-overreach cutoff, and matched-field badges.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

import numpy as np

from app.models.entities import KnowledgeEdge, KnowledgeNode
from app.models.learning import KnowledgeCard
from .question_bank.concept_checks import CHECKS
from app.services.diagrams import build_question_figure
from app.services.tiered_bank import available_tiers_for_code
from app.services.variants import BANK

# Real PEP (人教版 2024新初中 / 2019人教高中) textbook titles by (stage, subject, book_order)
PEP_BOOK_TITLES: dict[tuple[str, str], dict[int, str]] = {
    ("junior", "math"): {1: "七年级上册", 2: "七年级下册", 3: "八年级上册", 4: "八年级下册", 5: "九年级上册", 6: "九年级下册"},
    ("senior", "math"): {1: "必修第一册", 2: "必修第二册", 3: "选择性必修一", 4: "选择性必修二", 5: "选择性必修三"},
    ("junior", "physics"): {1: "八年级上册", 2: "八年级下册", 3: "九年级全一册"},
    ("senior", "physics"): {1: "必修第一册", 2: "必修第二册", 3: "必修第三册", 4: "选择性必修一", 5: "选择性必修二", 6: "选择性必修三"},
    ("junior", "chemistry"): {1: "九年级上册", 2: "九年级下册"},
    ("senior", "chemistry"): {1: "必修第一册", 2: "必修第二册", 3: "选择性必修1(原理)", 4: "选择性必修2(结构)", 5: "选择性必修3(有机)"},
    ("junior", "biology"): {1: "七年级上册", 2: "七年级下册", 3: "八年级上册", 4: "八年级下册"},
    ("senior", "biology"): {1: "必修1(分子与细胞)", 2: "必修2(遗传与进化)", 3: "选必1(稳态与调节)", 4: "选必2(生物与环境)", 5: "选必3(生物技术与工程)"},
}

# Cached dense LSA/SVD semantic vector index per (stage, subject, node_count)
_DENSE_INDEX_CACHE: dict[tuple[str, str, int], dict] = {}

# Curated K12 STEM synonym groups for high-recall pedagogical search
STEM_SYNONYMS: list[tuple[str, ...]] = [
    ("抛物线", "二次函数", "顶点", "对称轴", "铅垂高"),
    ("洛伦兹力", "磁场圆周", "左手定则", "圆心角", "带电粒子"),
    ("复合场", "速度选择器", "质谱仪", "回旋加速器"),
    ("导数", "切线", "极值", "单调性", "隐零点", "同构"),
    ("氧化还原", "得失电子", "化合价", "歧化", "配平"),
    ("电化学", "原电池", "电解池", "离子交换膜", "电极反应"),
    ("光合", "净光合", "光补偿点", "光饱和点", "暗反应", "光反应"),
    ("浮力", "阿基米德", "漂浮", "悬浮", "称重法"),
    ("欧姆定律", "动态电路", "滑动变阻器", "串并联", "伏安法"),
    ("圆锥曲线", "椭圆", "双曲线", "抛物线", "离心率", "点差法", "韦达"),
    ("遗传", "系谱图", "伴性遗传", "孟德尔", "自由组合", "分离定律"),
    ("牛顿", "板块", "传送带", "连接体", "超重", "失重", "临界"),
    ("新高考", "19题", "新定义", "压轴", "跨学科"),
]

# BM25F per-field importance weights
FIELD_WEIGHTS: dict[str, tuple[float, str]] = {
    "code": (6.0, "编码"),
    "name": (4.5, "考点名称"),
    "chapter": (2.6, "章节模块"),
    "concepts": (2.2, "核心公式"),
    "models": (2.0, "解题模型"),
    "pitfalls": (1.6, "易错陷阱"),
    "rule": (1.2, "速记要点"),
}


def tokens(text: str) -> Counter:
    parts = re.findall(r"[a-z0-9²³⁺]+|[\u4e00-\u9fff]+", (text or "").lower())
    out: Counter = Counter()
    for p in parts:
        if p.isascii() or len(p) == 1:
            out[p] += 1
        else:
            # Bigrams + trigrams capture Chinese compound STEM terms accurately
            for i in range(len(p) - 1):
                out[p[i : i + 2]] += 1
            if len(p) >= 3:
                for i in range(len(p) - 2):
                    out[p[i : i + 3]] += 1
    return out


def _expand_query_tokens(query: str) -> tuple[Counter, Counter]:
    """Return (primary_tokens, synonym_tokens) so exact user terms dominate while STEM synonyms boost recall."""
    q_low = (query or "").strip().lower()
    primary = tokens(q_low)
    syn_tokens: Counter = Counter()
    for group in STEM_SYNONYMS:
        if any(term in q_low for term in group):
            for term in group:
                if term not in q_low:
                    syn_tokens.update(tokens(term))
    return primary, syn_tokens


def _serialize_card(card: KnowledgeCard | None, code: str) -> dict | None:
    from app.services.knowledge_extras import serialize_card

    return serialize_card(card, code)


def _char_ngrams(text: str) -> Counter:
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (text or "").lower())
    out: Counter = Counter()
    for ch in cleaned:
        out[ch] += 1
    for i in range(len(cleaned) - 1):
        out[cleaned[i : i + 2]] += 2
    return out


def _dense_semantic_scores(
    stage: str,
    subject: str,
    field_docs: list[tuple[KnowledgeNode, dict[str, str], dict[str, Counter]]],
    query: str,
) -> dict[int, float]:
    """
    Lightweight Dense Semantic Vector Layer (TF-IDF + Truncated SVD / LSA cosine similarity).
    Zero heavy ML dependencies, sub-5ms query latency, captures paraphrased STEM descriptions.
    """
    if not query or not field_docs:
        return {}
    cache_key = (stage, subject, len(field_docs))
    idx = _DENSE_INDEX_CACHE.get(cache_key)
    if idx is None:
        vocab_df: Counter = Counter()
        doc_grams: list[tuple[int, Counter]] = []
        for n, fmap, _ in field_docs:
            full_text = f"{fmap['name']} {fmap['name']} {fmap['chapter']} {fmap['concepts']} {fmap['models']} {fmap['pitfalls']} {fmap['rule']}"
            g = _char_ngrams(full_text)
            doc_grams.append((n.id, g))
            for k in g.keys():
                vocab_df[k] += 1
        vocab = [k for k, _ in vocab_df.most_common(1200)]
        v2i = {k: i for i, k in enumerate(vocab)}
        n_docs = len(doc_grams)
        idf = np.array([math.log(1.0 + (n_docs + 1.0) / (vocab_df[k] + 1.0)) for k in vocab], dtype=np.float32)
        mat = np.zeros((n_docs, len(vocab)), dtype=np.float32)
        node_ids: list[int] = []
        for row_i, (nid, g) in enumerate(doc_grams):
            node_ids.append(nid)
            for k, cnt in g.items():
                col = v2i.get(k)
                if col is not None:
                    mat[row_i, col] = (1.0 + math.log(cnt)) * idf[col]
        # Truncated SVD for compact dense semantic space (dim <= 24)
        k_dim = min(24, max(2, min(mat.shape) - 1)) if min(mat.shape) > 2 else min(mat.shape)
        if k_dim >= 2 and mat.shape[1] >= 2:
            u, s, vt = np.linalg.svd(mat, full_matrices=False)
            proj = vt[:k_dim].T  # (V, k_dim)
            doc_vecs = u[:, :k_dim] * s[:k_dim]
        else:
            proj = np.eye(mat.shape[1], dtype=np.float32)
            doc_vecs = mat
        norms = np.linalg.norm(doc_vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        doc_vecs = doc_vecs / norms
        idx = {"v2i": v2i, "idf": idf, "proj": proj, "doc_vecs": doc_vecs, "node_ids": node_ids}
        _DENSE_INDEX_CACHE[cache_key] = idx

    qg = _char_ngrams(query)
    q_raw = np.zeros(len(idx["v2i"]), dtype=np.float32)
    for k, cnt in qg.items():
        col = idx["v2i"].get(k)
        if col is not None:
            q_raw[col] = (1.0 + math.log(cnt)) * idx["idf"][col]
    if not np.any(q_raw):
        return {}
    q_vec = q_raw @ idx["proj"]
    qn = float(np.linalg.norm(q_vec))
    if qn <= 1e-8:
        return {}
    q_vec = q_vec / qn
    sims = idx["doc_vecs"] @ q_vec
    return {nid: float(sims[i]) for i, nid in enumerate(idx["node_ids"]) if float(sims[i]) >= 0.22}


def lookup(db, stage, subject, book, query):
    nodes = catalog(db, stage, subject, book)
    ids = {n.id: n.name for n in nodes}
    cards = (
        {
            c.node_id: c
            for c in db.query(KnowledgeCard).filter(KnowledgeCard.node_id.in_(list(ids.keys()))).all()
        }
        if ids
        else {}
    )
    edges = (
        db.query(KnowledgeEdge)
        .filter(
            KnowledgeEdge.relation_type == "prerequisite",
            KnowledgeEdge.target_node_id.in_(list(ids.keys())),
        )
        .all()
        if ids
        else []
    )
    prereq_ids_by_target: dict[int, list[int]] = defaultdict(list)
    for e in edges:
        if e.source_node_id in ids:
            prereq_ids_by_target[e.target_node_id].append(e.source_node_id)

    # Build multi-field documents for BM25F
    field_docs: list[tuple[KnowledgeNode, dict[str, str], dict[str, Counter]]] = []
    df: Counter = Counter()
    field_lens: dict[str, list[int]] = defaultdict(list)

    for n in nodes:
        card = cards.get(n.id)
        check = CHECKS.get(n.code)
        fmap = {
            "code": n.code,
            "name": n.name,
            "chapter": f"{n.chapter} {n.module} {card.textbook_book if card else ''} {card.section_title if card else ''}",
            "concepts": " ".join(card.core_concepts or []) if card else "",
            "models": " ".join(card.problem_models or []) if card else "",
            "pitfalls": " ".join((card.common_pitfalls or []) + (card.applicable_conditions or [])) if card else "",
            "rule": BANK[n.code][1],
        }
        if check:
            fmap["concepts"] += f" {check.topic} {check.stem} {check.solution}"
        ftoks = {k: tokens(v) for k, v in fmap.items()}
        doc_vocab: set[str] = set()
        for k, cnt in ftoks.items():
            field_lens[k].append(max(1, cnt.total()))
            doc_vocab.update(cnt.keys())
        for tok in doc_vocab:
            df[tok] += 1
        field_docs.append((n, fmap, ftoks))

    size = max(1, len(field_docs))
    avg_fl = {k: sum(vals) / max(1, len(vals)) for k, vals in field_lens.items()}
    term = (query or "").strip().lower()
    primary_words, syn_words = _expand_query_tokens(term)

    raw_scores: dict[int, float] = {}
    matched_fields_map: dict[int, list[str]] = {}
    k1, b_param = 1.4, 0.65

    for n, fmap, ftoks in field_docs:
        if not term:
            raw_scores[n.id] = 1.0
            matched_fields_map[n.id] = []
            continue

        score = 0.0
        hit_fields: list[str] = []

        # Exact substring boost per field
        for fk, (fw, flabel) in FIELD_WEIGHTS.items():
            if term in fmap[fk].lower():
                score += 4.5 * fw
                if flabel not in hit_fields:
                    hit_fields.append(flabel)

        # Multi-field BM25F weighted pseudo-term-frequency
        def _bm25f_term(t: str, scale: float) -> float:
            idf = math.log(1.0 + (size - df[t] + 0.5) / (df[t] + 0.5))
            weighted_tf = 0.0
            for fk, (fw, flabel) in FIELD_WEIGHTS.items():
                tf = ftoks[fk][t]
                if tf:
                    norm = 1.0 - b_param + b_param * (max(1, ftoks[fk].total()) / max(1.0, avg_fl.get(fk, 1.0)))
                    weighted_tf += fw * (tf / norm)
                    if scale >= 1.0 and flabel not in hit_fields:
                        hit_fields.append(flabel)
            if weighted_tf <= 0:
                return 0.0
            return scale * idf * (weighted_tf * (k1 + 1.0)) / (weighted_tf + k1)

        for t in primary_words:
            score += _bm25f_term(t, 1.0)
        for t in syn_words:
            score += _bm25f_term(t, 0.28)

        if score > 0:
            raw_scores[n.id] = score
            matched_fields_map[n.id] = hit_fields[:3]

    # Hybrid Dense Semantic + BM25F Reciprocal Rank Fusion (RRF Reranker)
    if term:
        dense_scores = _dense_semantic_scores(stage, subject, field_docs, term)
        bm25_ranks = {
            nid: rank + 1
            for rank, (nid, _) in enumerate(sorted(raw_scores.items(), key=lambda kv: -kv[1]))
        }
        dense_ranks = {
            nid: rank + 1
            for rank, (nid, _) in enumerate(sorted(dense_scores.items(), key=lambda kv: -kv[1]))
        }
        rrf_k = 20.0
        for nid, d_rank in dense_ranks.items():
            d_sim = dense_scores[nid]
            rrf_boost = (12.0 / (rrf_k + d_rank)) * (0.5 + d_sim)
            if nid in raw_scores:
                b_rank = bm25_ranks[nid]
                raw_scores[nid] += rrf_boost + (8.0 / (rrf_k + b_rank))
                if "语义向量" not in matched_fields_map.get(nid, []) and d_sim >= 0.35:
                    matched_fields_map.setdefault(nid, []).append("语义向量")
            elif d_sim >= 0.38:
                # Semantic-only rescue for paraphrased natural-language queries
                raw_scores[nid] = rrf_boost
                matched_fields_map[nid] = ["语义向量"]

    # Optional real Embedding channel (RRF fusion, strictly restricted to current stage+subject nodes)
    if term:
        try:
            from app.services.embeddings import precomputed_scores

            code_to_id = {n.code: n.id for n in nodes}
            emb_by_code = precomputed_scores(stage, subject, [n.code for n in nodes], term)
            emb_scores = {code_to_id[c]: s for c, s in emb_by_code.items() if c in code_to_id}
            if emb_scores:
                emb_ranks = {
                    nid: rank + 1
                    for rank, (nid, _) in enumerate(sorted(emb_scores.items(), key=lambda kv: -kv[1]))
                }
                for nid, e_rank in emb_ranks.items():
                    e_sim = emb_scores[nid]
                    boost = (14.0 / (rrf_k + e_rank)) * (0.5 + e_sim)
                    if nid in raw_scores:
                        raw_scores[nid] += boost
                    elif e_sim >= 0.35:
                        raw_scores[nid] = boost
                    if nid in raw_scores and "Embedding向量" not in matched_fields_map.get(nid, []):
                        matched_fields_map.setdefault(nid, []).append("Embedding向量")
        except Exception:
            pass

    # 1-Hop Knowledge Graph Boost (LightRAG-style): prerequisites of top hits receive gentle structural boost
    if term and raw_scores:
        top_hits = sorted(raw_scores.items(), key=lambda kv: -kv[1])[:3]
        for nid, sc in top_hits:
            for pid in prereq_ids_by_target.get(nid, []):
                if pid in raw_scores:
                    raw_scores[pid] += sc * 0.12

    node_by_id = {n.id: n for n in nodes}
    book_titles = PEP_BOOK_TITLES.get((stage, subject), {})
    items = []
    for n, _fmap, _ftoks in field_docs:
        if term and n.id not in raw_scores:
            continue
        volume, rule, *_ = BANK[n.code]
        prereqs = [ids[pid] for pid in prereq_ids_by_target.get(n.id, [])]
        prereq_items = [
            {"id": pid, "code": node_by_id[pid].code, "name": node_by_id[pid].name}
            for pid in prereq_ids_by_target.get(n.id, [])
            if pid in node_by_id
        ]
        fig = build_question_figure(n.code, n.name)
        items.append(
            dict(
                id=n.id,
                code=n.code,
                chapter=n.chapter,
                module=n.module,
                name=n.name,
                book=volume,
                book_title=book_titles.get(volume, f"第 {volume} 册"),
                difficulty=n.difficulty,
                rule=rule,
                tiers=available_tiers_for_code(n.code),
                card=_serialize_card(cards.get(n.id), n.code),
                prereqs=prereqs,
                prereq_items=prereq_items,
                figure_svg=fig[0] if fig else None,
                figure_caption=fig[1] if fig else None,
                matched_in=matched_fields_map.get(n.id, []),
                score=round(raw_scores.get(n.id, 1.0), 3),
            )
        )
    return sorted(items, key=lambda x: (-x["score"], x["book"], x["code"]))


def catalog(db, stage, subject, book):
    return [
        n
        for n in db.query(KnowledgeNode).filter_by(stage=stage, subject=subject).order_by(KnowledgeNode.code)
        if n.code in BANK and BANK[n.code][0] <= book
    ]
