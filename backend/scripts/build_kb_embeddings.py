"""Pre-compute real embedding cache for the 252-node Knowledge Library.

Usage (after setting EMBEDDING_MODEL / VISION_API_KEY in backend/.env):
    python scripts/build_kb_embeddings.py

Produces backend/data/kb_embeddings.npz consumed by app/services/embeddings.py.
When EMBEDDING_MODEL is unset or the cache file is absent, the Knowledge Library
silently uses its built-in local LSA semantic channel.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import KnowledgeNode
from app.models.learning import KnowledgeCard
from app.services.embeddings import cache_path, embed_texts, is_configured


def _doc(node: KnowledgeNode, card: KnowledgeCard | None) -> str:
    parts = [node.code, node.name, node.stage, node.subject, node.module, node.chapter]
    if card:
        parts.extend(
            [
                card.textbook_book or "",
                card.section_title or "",
                " ".join(card.core_concepts or []),
                " ".join(card.applicable_conditions or []),
                " ".join(card.problem_models or []),
                " ".join(card.common_pitfalls or []),
            ]
        )
    return "\n".join(p for p in parts if p)


def main() -> int:
    if not is_configured():
        print("EMBEDDING_MODEL 未配置：知识库检索继续使用内置 LSA 语义通道（无需缓存）。")
        return 0
    import numpy as np

    db = SessionLocal()
    try:
        nodes = db.query(KnowledgeNode).order_by(KnowledgeNode.id).all()
        cards = {c.node_id: c for c in db.query(KnowledgeCard).all()}
        codes = [n.code for n in nodes]
        docs = [_doc(n, cards.get(n.id)) for n in nodes]
    finally:
        db.close()
    if not docs:
        print("知识图谱为空，请先初始化种子数据。")
        return 1
    vectors = embed_texts(docs)
    if not vectors:
        print("Embedding 提供方不可用（检查 EMBEDDING_MODEL / VISION_API_KEY / 本地 sentence-transformers 依赖）。")
        return 1
    out = cache_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        codes=np.array(codes),
        vectors=np.array(vectors, dtype=np.float32),
        model=np.array(get_settings().EMBEDDING_MODEL.strip()),
    )
    print(f"已写入 {out}：{len(codes)} 条向量，维度 {len(vectors[0])}。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())