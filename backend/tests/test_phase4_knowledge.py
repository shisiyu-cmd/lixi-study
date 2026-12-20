"""Phase-4 Knowledge Library tests: enrichment, experiments API, optional embedding RRF, migration."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

from app.core.database import ensure_schema_migrations, get_db
from app.main import app
from app.models.entities import KnowledgeNode
from app.models.learning import KnowledgeCard
from app.services.catalog import lookup
from app.services.distiller import seed_default_pep_cards
from app.services.knowledge_extras import list_experiments, seed_knowledge_extras


@pytest.fixture()
def seeded(client):
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    seed_default_pep_cards(db)
    stats = seed_knowledge_extras(db)
    yield client, db, stats
    try:
        next(gen)
    except StopIteration:
        pass


def test_all_252_cards_enriched_with_examples_confusion_and_tree(seeded):
    _client, db, stats = seeded
    assert stats["enriched_cards"] == 252
    cards = db.query(KnowledgeCard).all()
    assert len(cards) == 252
    for card in cards:
        assert len(card.textbook_tree_path.split("/")) == 4
        assert len(card.worked_examples) >= 2
        for ex in card.worked_examples:
            for key in ("stem", "thought_process", "solution_primary", "solution_fast", "key_takeaway"):
                assert ex.get(key), f"missing {key} in {ex}"
            assert isinstance(ex["thought_process"], list) and ex["thought_process"]
        assert len(card.confusion_table) >= 2
        for row in card.confusion_table:
            for key in ("concept_a", "concept_b", "difference", "exam_cue"):
                assert row.get(key), f"missing {key} in {row}"


def test_knowledge_card_api_catalog_payload_and_subject_isolation(seeded):
    client, db, _stats = seeded
    node = db.query(KnowledgeNode).filter(KnowledgeNode.code == "SP-14").first()
    assert node is not None
    r = client.get(f"/api/v1/knowledge/cards/{node.id}")
    assert r.status_code == 200
    payload = r.json()["card"]
    assert payload["textbook_tree_path"].startswith("高中物理/")
    assert payload["worked_examples"] and payload["confusion_table"]
    assert payload["concept_check"]["topic"] == "峰值与有效值"
    hits = lookup(db, "senior", "physics", 6, "路端电压与内压降")
    assert hits[0]["code"] == "SP-10"
    assert hits[0]["card"]["concept_check"]["solution"]

    r2 = client.get("/api/v1/catalog?stage=senior&subject=physics&book=6&q=" + "安培力")
    assert r2.status_code == 200
    items = r2.json()
    assert items and all(it["code"].startswith("SP-") for it in items)
    assert any(it["card"] and it["card"].get("worked_examples") for it in items)

    # cross-subject query must never return another subject's node
    r3 = client.get("/api/v1/catalog?stage=senior&subject=physics&book=6&q=" + "函数")
    assert r3.status_code == 200
    assert all(it["code"].startswith("SP-") for it in r3.json())


def test_textbook_experiments_api_all_subjects_with_parametric_svg(seeded):
    client, _db, _stats = seeded
    r = client.get("/api/v1/knowledge/experiments")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] >= 40
    for it in data["items"]:
        for key in ("title", "principle", "apparatus", "steps", "data_formula", "error_tips", "figure_svg"):
            assert it.get(key), f"missing {key} in experiment {it.get('node_code')}"
        assert "<svg" in it["figure_svg"]

    r_sp = client.get("/api/v1/knowledge/experiments?stage=senior&subject=physics")
    assert r_sp.status_code == 200
    sp = r_sp.json()["items"]
    assert len(sp) >= 12
    assert all(x["stage"] == "senior" and x["subject"] == "physics" for x in sp)

    r_jp = client.get("/api/v1/knowledge/experiments?stage=junior&subject=physics")
    assert len(r_jp.json()["items"]) >= 8
    for stage, subject in (("senior", "chemistry"), ("senior", "biology"), ("junior", "biology")):
        rr = client.get(f"/api/v1/knowledge/experiments?stage={stage}&subject={subject}")
        items = rr.json()["items"]
        assert items and all(x["stage"] == stage and x["subject"] == subject for x in items)


def test_optional_embedding_rrf_fusion_and_schema_migration(seeded, monkeypatch, tmp_path: Path):
    _client, db, _stats = seeded
    from app.services import embeddings

    # Empty query / no cache -> silent fallback (no exception, empty scores)
    assert embeddings.precomputed_scores("senior", "physics", ["SP-01"], "") == {}

    # Simulate a configured pre-computed embedding channel and verify RRF fusion injects its ranking signal
    monkeypatch.setattr(embeddings, "precomputed_scores", lambda stage, subject, codes, query: {"SP-34": 0.92})
    items = lookup(db, "senior", "physics", 6, "牛顿")
    target = next((it for it in items if it["code"] == "SP-34"), None)
    assert target is not None
    assert "Embedding向量" in target["matched_in"]

    # Additive migration: legacy table missing Phase-4 columns is upgraded in place
    eng = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE knowledge_cards (node_id INTEGER PRIMARY KEY, textbook_book TEXT)"))
    ensure_schema_migrations(eng)
    cols = {c["name"] for c in inspect(eng).get_columns("knowledge_cards")}
    assert {"textbook_tree_path", "worked_examples", "confusion_table"} <= cols
    eng.dispose()

def test_enrichment_repairs_and_specific_experiment_notes(seeded):
    from app.services.knowledge_extras import ensure_card_enriched
    from app.models.entities import KnowledgeNode

    _, db, _ = seeded
    for card in db.query(KnowledgeCard):
        for row in [*card.confusion_table, *card.worked_examples]:
            for value in row.values():
                assert not isinstance(value, str) or (value.count("$") % 2 == 0 and "{{" not in value)
    labs = list_experiments(db)
    assert len({lab["error_tips"] for lab in labs}) == len(labs) == 40
    assert all(len(lab["steps"]) >= 3 for lab in labs)
    node = db.query(KnowledgeNode).filter_by(code="JM-01").one()
    card = db.query(KnowledgeCard).filter_by(node_id=node.id).one()
    source = "甲" * 54 + "$a+b$"
    card.confusion_table = [
        {"concept_a": "易错点：" + source[:56] + "…", "difference": "易错根源：" + source},
        {"concept_a": "教师手写…", "difference": "易错根源：" + source},
    ]
    assert ensure_card_enriched(db, node, card)
    assert [r["concept_a"] for r in card.confusion_table] == ["易错点：" + source, "教师手写…"]
    assert not ensure_card_enriched(db, node, card)


def test_existing_recovery_example_repair_is_idempotent(seeded):
    from app.services.knowledge_extras import ensure_card_enriched

    _, db, _ = seeded
    node = db.query(KnowledgeNode).filter_by(code="SC-10").one()
    card = db.get(KnowledgeCard, node.id)
    original = dict(card.worked_examples[0])
    old = dict(original, stem=r"处理 $100\text{ t}$ 含金属 M 20% 的矿石，最终得到纯金属 $64\text{ t}$，求金属 M 的回收率（%）。",
               solution_primary=r"回收率 $=\dfrac{64}{20}\times100\%=80\%$。", answer="80 %")
    card.worked_examples = [old, dict(original, id="teacher", stem="校本例题")]
    assert ensure_card_enriched(db, node, card)
    assert "$16" in card.worked_examples[0]["stem"]
    assert "{16}{20}" in card.worked_examples[0]["solution_primary"]
    assert card.worked_examples[1]["stem"] == "校本例题"
    assert not ensure_card_enriched(db, node, card)
