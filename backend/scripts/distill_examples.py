"""Offline Phase-4 distillation script.

Populates all 252 PEP KnowledgeCards with:
  - textbook_tree_path (4-level textbook tree)
  - worked_examples (2 classic worked examples per node)
  - confusion_table (concept comparison rows)
and seeds the textbook mandatory experiment library (40 experiments) into SQLite.

Run from backend/:
    python scripts/distill_examples.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.database import SessionLocal, engine, ensure_schema_migrations
from app.core.database import Base
from app.seeds.knowledge_graph import seed_knowledge_graph
from app.services.distiller import seed_default_pep_cards
from app.services.knowledge_extras import seed_knowledge_extras


def main() -> int:
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    db = SessionLocal()
    try:
        seed_knowledge_graph(db)
        seed_default_pep_cards(db)
        stats = seed_knowledge_extras(db)
        print(
            f"知识库升维完成：enriched_cards={stats['enriched_cards']}, "
            f"experiments_created={stats['experiments_created']}"
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())