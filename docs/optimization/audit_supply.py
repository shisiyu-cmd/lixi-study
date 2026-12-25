"""Reproduce the v1.1.4 planning baseline. Run from the repo root with backend's venv.
No application server, existing DB, user profiles, network, models or uploaded files are used.
Only aggregate data, curriculum labels and blueprint IDs leave this process.
"""
import argparse
import json
import os
import random
import secrets
import sys
import tempfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.config import Settings

Settings.model_config["env_file"] = None
ORIGINAL = random.Random


class Seeded(ORIGINAL):
    """Stabilize unseeded constructors for this process only. Keep explicit seeds intact."""
    def __init__(self, x=None):
        super().__init__(random.getrandbits(64) if x is None else x)


def trial(db, node, style, multi_stats):
    from app.services.variants import generate, stem_family, same_numeric_template
    from app.api.papers import _pick_same_node_replacement, _renumber
    from fastapi import HTTPException

    band, slot, title, points, kind = {
        "basic": (80, "choice", "单项选择题", 4, "single_choice"),
        "multi": (45, "choice", "多项选择题", 6, "multi_choice"),
        "lab": (45, "blank", "实验探究题", 8, "experiment"),
        "essay": (45, "essay", "解答题", 12, "essay_multi_part"),
    }[style]
    sec = [dict(slot=slot, title=title, count=1, points=[points], note="")]
    random.seed(f"item:{node.code}:{style}")
    try:
        old = generate([(node, band)], band, slot == "choice", section_specs=sec,
                       explicit_points=[points], total_score=points)[0]
    except ValueError:
        return {"status": "generation_error"}
    valid = old.get("question_kind") == kind and (style not in ("essay", "lab") or len(old.get("sub_questions") or []) >= 2)
    if not valid:
        return {"status": "wrong_shape"}
    if style == "multi":
        multi_stats[node.subject]["items"] += 1
        for letter in "ABCD":
            multi_stats[node.subject][letter] += int(letter in old["key"])
        multi_stats[node.subject]["three_answers"] += int(len(old["key"]) == 3)
    result = {"parts": len(old.get("sub_questions") or [])}
    seen = {old["stem"]}
    key = stem_family(old["stem"])
    if style == "basic":
        try:
            reroll = _renumber(node, "basic", old, seen)
            result["reroll"] = (same_numeric_template(old["stem"], reroll["stem"])
                                and len(set(reroll["choices"])) == 4
                                and reroll["key"] in "ABCD" and bool(reroll.get("solution")))
        except HTTPException as error:
            if error.status_code != 422:
                raise
            result["reroll"] = False
    paper = SimpleNamespace(exam=SimpleNamespace(tenant_id=1, created_by=1))
    candidate = _pick_same_node_replacement(db, paper, node, old["tier"], old, seen, {key})
    if not candidate:
        result["status"] = "unavailable"
        return result

    def matches(item, blocked):
        if (item.get("node") != old["node"] or item.get("points") != points
                or stem_family(item["stem"]) in blocked or item.get("question_kind") != kind):
            return False
        if style in ("essay", "lab"):
            subs = item.get("sub_questions") or []
            return len(subs) >= 2 and sum(q["points"] for q in subs) == points
        return len(set(item.get("choices") or [])) == 4

    result["status"] = "ok" if matches(candidate, {key}) else "mismatch"
    if result["status"] == "ok":
        # Like the first strict pass on a second click, forbid A and B.
        # Do not relax the previous family, even if the real editor could cycle back to A.
        blocked = {key, stem_family(candidate["stem"])}
        third = _pick_same_node_replacement(
            db, paper, node, old["tier"], candidate, {candidate["stem"]}, blocked)
        result["third"] = bool(third and matches(third, blocked))
    return result


def inspect_templates(db):
    from app.seeds.knowledge_graph import KNOWLEDGE_NODES_SEED
    from app.services.variants import BANK, question_bank_templates, book_of
    from app.services.tiered_bank import TIERED_TEMPLATES
    from app.services.question_bank.innovation_bank import list_innovation_pool

    registry = question_bank_templates()
    innovation = Counter(x[2] for x in list_innovation_pool())
    entries, catalog = [], []
    multi_stats = {subject: Counter() for subject in ("math", "physics", "chemistry", "biology")}
    for i, (code, stage, subject, module, chapter, name, difficulty) in enumerate(sorted(KNOWLEDGE_NODES_SEED), 1):
        node = SimpleNamespace(id=i, code=code, stage=stage, subject=subject, module=module,
                               chapter=chapter, name=name, difficulty=difficulty)
        catalog.append(node)
        pool = registry[code]
        counts = Counter(q.question_style for q in pool)
        three = 0
        for q in pool:
            if q.question_style == "essay_multi_part":
                samples = [q.generator(ORIGINAL(seed)) for seed in (11, 37, 73)]
                three += int(all(len(x.get("sub_questions") or []) >= 3 for x in samples))
        entry = dict(code=code, stage=stage, subject=subject, module=module, name=name,
                     book=book_of(node), registered=len(pool), styles=dict(counts), three=three,
                     legacy=len(TIERED_TEMPLATES.get(code, [])), innovations=innovation[code])
        entry["probe"] = {s: trial(db, node, s, multi_stats) for s, kind in (
            ("basic", None), ("multi", "multi_choice"), ("lab", "experiment"), ("essay", "essay_multi_part")
        ) if kind is None or counts[kind]}
        entries.append(entry)
    assert set(x.code for x in catalog) == set(BANK) == set(registry)
    return entries, catalog, {k: v for k, v in multi_stats.items() if v}


def inspect_search():
    from app.services.open_bank import search
    rows = []
    for stage in ("junior", "senior"):
        for subject in ("math", "physics", "chemistry", "biology"):
            args = dict(stage=stage, subject=subject, limit=0)
            all_rows = search(**args)
            solved = search(**args, solved=True)
            assert sum(all_rows["counts"].values()) == all_rows["total"]
            rows.append(dict(stage=stage, subject=subject, total=all_rows["total"],
                             sources=dict(all_rows["counts"]), solution=solved["total"],
                             original=all_rows["counts"].get("理析原创", 0),
                             original_solution=solved["counts"].get("理析原创", 0)))
    assert sum(x["total"] for x in rows) == all_rows["size"]
    return rows


def blueprint_runs(db, catalog, repeats):
    from app.api.papers import PlanRequest, PlannedSlot, build_paper_plan, prepare_structure, build_items
    from app.services.tiered_bank import EXAM_BLUEPRINTS
    from fastapi import HTTPException

    from app.services.variants import node_progression_key
    report = []
    node_codes = {n.id: n.code for n in catalog}
    focus = {}
    classes = sorted({(n.stage, n.subject) for n in catalog})
    for bp in EXAM_BLUEPRINTS:
        for stage, subject in classes:
            if bp["stage"] not in (stage, "all") or bp["subject"] not in (subject, "all"):
                continue
            pool = [n for n in catalog if (n.stage, n.subject) == (stage, subject)]
            pool.sort(key=node_progression_key)
            for innovation in ([True] if bp.get("innovation_only") else [False, True]):
                metrics = Counter()
                examples = {}
                for seed in range(repeats):
                    random.seed(f'plan:{bp["id"]}:{stage}:{subject}:{seed}')
                    b = PlanRequest(stage=stage, subject=subject, blueprint=bp["id"], plan_seed=seed,
                                    include_innovation=innovation, innovation_ratio=0.2 if innovation else 0)
                    template, slots = prepare_structure(b)
                    weights = {n.id: 0 for n in pool}
                    metrics["runs"] += 1
                    try:
                        plan = build_paper_plan(b, template, slots, pool, stage, b.target, b.total, weights)
                        planned = plan["slots"]
                        for slot in planned:
                            name = slot["section"]
                            style = ("multi" if "多选" in name or "多项选择" in name else
                                     "lab" if "实验" in name or slot["slot_kind"] == "experiment" else
                                     "essay" if slot["slot_kind"] == "essay" else
                                     "basic" if slot["slot_kind"] == "choice" else None)
                            if style:
                                focus.setdefault(slot["code"], Counter())[style] += 1
                        b.planned_slots = [PlannedSlot(**{k: row[k] for k in PlannedSlot.model_fields}) for row in planned]
                        items = build_items(db, b, template, slots, pool, stage, b.target, b.total, weights,
                                            allow_ai=False, student_ids=[], full_catalog=pool, tenant_id=1)
                    except (ValueError, HTTPException) as error:
                        metrics["errors"] += 1
                        metrics[type(error).__name__] += 1
                        continue
                    metrics["generated"] += 1
                    metrics["slots"] += len(items)
                    metrics["count_total_mismatch"] += int(
                        len(items) != bp["count"] or sum(q.get("points", 0) for q in items) != bp["total_score"])
                    for row, item in zip(planned, items):
                        if item["node"] != row["node_id"]:
                            examples.setdefault("node", [seed, row["index"] + 1, row["code"], node_codes[item["node"]]])
                        if row["is_innovation"] and not item.get("is_innovation"):
                            examples.setdefault("innovation", [seed, row["index"] + 1, row["code"]])
                        if row["slot_kind"] == "choice":
                            metrics["choice"] += 1
                            metrics["no_options"] += int(not item.get("choices"))
                        if "实验" in row["section"] or row["slot_kind"] == "experiment":
                            metrics["lab"] += 1
                            metrics["lab_other_kind"] += int(item.get("question_kind") != "experiment")
                        metrics["node_changes"] += int(item["node"] != row["node_id"])
                        metrics["point_changes"] += int(item.get("points") != row["points"])
                        metrics["planned_innovation"] += int(row["is_innovation"])
                        metrics["actual_innovation"] += int(bool(item.get("is_innovation")))
                        metrics["missed_innovation"] += int(row["is_innovation"] and not item.get("is_innovation"))
                        if row["slot_kind"] == "essay":
                            metrics["essays"] += 1
                            metrics["under_two_parts"] += int(len(item.get("sub_questions") or []) < 2)
                        if "多选" in row["section"] or "多项选择" in row["section"]:
                            metrics["multi"] += 1
                            metrics["multi_mismatch"] += int(item.get("question_kind") != "multi_choice")
                report.append(dict(blueprint=bp["id"], stage=stage, subject=subject, innovation=innovation,
                                   examples=examples, **metrics))
    return report, focus


def api_probe(app, db):
    from fastapi.testclient import TestClient
    from app.api.papers import PlannedSlot
    from app.seeds.knowledge_graph import seed_knowledge_graph

    seed_knowledge_graph(db)
    db.commit()
    client = TestClient(app)  # No lifespan, synthetic identity in the disposable DB only.
    prefix = "/api/v1"
    result = {}
    try:
        reg = client.post(prefix + "/auth/register", json={
            "phone_or_email": "roadmap@school.test", "full_name": "样例教师",
            "password": secrets.token_urlsafe(15) + "a9X", "portal": "teacher",
            "tenant_name": "测量学校", "tenant_type": "school",
        })
        reg.raise_for_status()
        headers = {"Authorization": "Bearer " + reg.json()["access_token"]}
        for bp in ("gaokao_physics_innovation", "gaokao_physics_std"):
            body = dict(stage="senior", subject="physics", blueprint=bp, book_from=1,
                        book=6, include_innovation=True, innovation_ratio=0.2)
            plan = client.post(prefix + "/papers/plan", json=body, headers=headers)
            plan.raise_for_status()
            body["planned_slots"] = [
                {k: row[k] for k in PlannedSlot.model_fields} for row in plan.json()["slots"]
            ]
            draft = client.post(prefix + "/paper-drafts", json=body, headers=headers)
            row = result[bp] = dict(plan=plan.status_code, draft=draft.status_code)
            if draft.status_code == 422:
                details = draft.json()["detail"]
                row["fields"] = [e["loc"] for e in details] if isinstance(details, list) else []
                continue
            draft.raise_for_status()
            obj = draft.json()
            row["count"] = len(obj["items"])
            row["score"] = obj["total"]
            index = next((i for i, q in enumerate(obj["items"]) if q.get("question_kind") == "multi_choice"), None)
            if index is not None:
                path = prefix + "/paper-drafts/" + str(obj["id"])
                changed = client.post(f"{path}/items/{index}/replace", headers=headers, json={
                    "mode": "same_node", "expected_revision": obj["revision"],
                })
                after = client.get(path, headers=headers)
                after.raise_for_status()
                row["replace_multi"] = changed.status_code
                row["intact"] = all(obj[k] == after.json()[k] for k in ("items", "revision"))
    finally:
        client.close()
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, help="New JSON report path")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error("Use 1 to 100 seeds.")
    if args.output.exists():
        parser.error("Choose a new destination so earlier measurements are retained.")
    with tempfile.TemporaryDirectory(prefix="lixi-roadmap-") as tmp:
        os.environ.update(APP_ENV="development", DATABASE_URL="sqlite:///"+Path(tmp, "demo.db").as_posix(),
                          UPLOAD_DIR=str(Path(tmp, "uploads")), SECRET_KEY=secrets.token_urlsafe(36),
                          VISION_API_KEY="", VISION_BASE_URL="http://127.0.0.1:1", LOCAL_OCR_URL="", LOCAL_OCR_TOKEN="",
                          REDIS_URL="", EMBEDDING_MODEL="", VISION_MONTHLY_LIMIT="0")
        from app.main import app  # Register models only. Never start the server or its lifespan.
        from app.core.database import Base, engine, SessionLocal
        from app.services.build_info import PRODUCT_VERSION
        assert engine.url.get_backend_name() == "sqlite" and Path(engine.url.database).resolve().parent == Path(tmp).resolve()
        try:
            Base.metadata.create_all(engine)
            with SessionLocal() as db, patch.object(random, "Random", Seeded):
                nodes, catalog, multi_stats = inspect_templates(db)
                blueprints, focus = blueprint_runs(db, catalog, args.repeats)
                search = inspect_search()
                for node in nodes:
                    node["plan_hits"] = focus.get(node["code"], {})
            with SessionLocal() as db:
                probe = api_probe(app, db)
        finally:
            engine.dispose()
    data = dict(version=PRODUCT_VERSION, repeats=args.repeats, nodes=nodes, blueprints=blueprints,
                search=search, api=probe, multi_stats=multi_stats)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8") as file:
        json.dump(data, file, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        file.write("\n")
    print(len(nodes), "nodes,", sum(x["runs"] for x in blueprints), "paper generation attempts,",
          sum(x["total"] for x in search), "search entries")


if __name__ == "__main__":
    main()
