import gzip
import hashlib
from collections import Counter
from types import SimpleNamespace

from app.services.grading import evaluate_score
from app.services.open_bank import ROOT, _manifest, _pack, insert_reviewed, search
from app.services.question_bank.science_caps import review_rows
from app.services.variants import choice_identity
from test_phase2_question_bank import API, _register_school


def test_six_subject_packs_are_verifiable_and_gradable():
    counts = Counter()
    for prefix, info in _manifest().items():
        assert (
            hashlib.sha256(
                gzip.decompress((ROOT / f"K12-{prefix}.jsonl.gz").read_bytes())
            ).hexdigest()
            == info["sha256"]
        )
        rows = _pack(prefix)
        assert len(rows) == info["count"] >= 1000
        assert (
            sum(bool(row.get("solution")) for row, _ in rows.values())
            == info["solutions"]
        )
        for ref, (row, _) in rows.items():
            assert ref.startswith("K12:" + prefix + "-") and row["code"].startswith(
                prefix
            )
            counts[row["subject"]] += 1
            assert (
                len(set(map(choice_identity, row["choices"])))
                == len(row["choices"])
                == 4
            )
            assert all(row["choices"]) and row["key"] and set(row["key"]) <= set("ABCD")
            assert evaluate_score(row, row["key"], max_points=5)["score"] == 5
    assert len(counts) == 3 and min(counts.values()) >= 10000


def test_original_staged_questions_and_scoring():
    counts = Counter()
    for row in review_rows():
        counts[row["stage"], row["subject"]] += 1
        assert [s["label"] for s in row["sub_questions"]] == ["(1)", "(2)", "(3)"]
        assert row["points"] == 12
        for part, reason in zip(
            row["sub_questions"], row["solution"].splitlines(), strict=True
        ):
            assert (
                part["prompt"] and part["answer"] and reason.startswith(part["label"])
            )
            assert len(reason) > 27
            assert sum(r["points"] for r in part["rubric"]) == part["points"]
    assert counts == Counter(
        {
            ("junior", "physics"): 60,
            ("junior", "chemistry"): 38,
            ("junior", "biology"): 38,
            ("senior", "physics"): 6,
            ("senior", "chemistry"): 12,
            ("senior", "biology"): 12,
        }
    )


def test_change_choice_key_removes_stale_solution():
    r = search("chemistry", "junior", source="K12", kind="single_choice", solved=True)[
        "items"
    ][0]
    node = SimpleNamespace(id=1, name="示例", module="示例", code=r["code"])
    exam = SimpleNamespace(stage=r["stage"], subject=r["subject"])
    for key in [r["key"], next(k for k in "ABCD" if k != r["key"])]:
        items = []
        insert_reviewed(
            items,
            {"confirmed": True, "external_id": r["id"], "reviewed_key": key},
            node,
            exam,
            5,
        )
        assert items[0]["solution"] == (r["solution"] if key == r["key"] else "")


def test_teacher_adds_three_part_student_submits_to_review(client):
    t, student, u = _register_school(client, "science")
    path = (
        API
        + "/open-bank?subject=physics&stage=senior&kind=essay_multi_part&solved=true"
    )
    assert client.get(path, headers=u).status_code == 403
    data = client.get(path, headers=t).json()
    assert data["total"] == 6
    paper = client.post(
        API + "/papers",
        headers=t,
        json={
            "subject": "physics",
            "student_id": student["id"],
            "mode": "single",
            "blueprint": "gaokao_physics_std",
        },
    ).json()[0]
    row = next(
        r
        for r in data["items"]
        if all(it["stem"] != r["stem"] for it in paper["items"])
    )
    url = API + f"/papers/{paper['id']}"
    entry = {
        "node_id": paper["items"][0]["node"],
        "external_id": row["id"],
        "confirmed": True,
        "points": 2,
    }
    assert (
        client.put(url + "/items", headers=t, json={"add": [entry]}).status_code == 422
    )
    entry["points"] = 17
    new = client.put(
        url + "/items",
        headers=t,
        json={"add": [entry], "remove": list(range(len(paper["items"])))},
    ).json()
    it = new["items"][0]
    assert it["kind"] == "manual" and it["solution"] == row["solution"]
    assert (
        sum(s["points"] for s in it["sub_questions"])
        == sum(s["points"] for s in it["rubric"])
        == 17
    )
    public = client.get(url, headers=u).json()["items"][0]
    for part in [public, *public["sub_questions"]]:
        assert not {"answer", "solution", "key", "rubric"}.intersection(part)
    res = client.post(
        url + "/submit", headers=u, json={"answers": ["(1)列式 (2)推导 (3)检验"]}
    )
    assert res.status_code == 200 and res.json()["status"] == "review_needed"


def test_standard_science_blueprints_use_three_part_problems():
    from app.seeds.knowledge_graph import KNOWLEDGE_NODES_SEED
    from app.services.tiered_bank import EXAM_BLUEPRINTS
    from app.services.variants import ensure_section_slots, generate, plan

    for tag, stage in [("gaokao", "senior"), ("zhongkao", "junior")]:
        for subject in ("chemistry", "physics", "biology"):
            bp = next(b for b in EXAM_BLUEPRINTS if b["id"] == f"{tag}_{subject}_std")
            pool = [
                SimpleNamespace(
                    id=i,
                    code=v[0],
                    stage=stage,
                    subject=subject,
                    module=v[3],
                    name=v[5],
                    difficulty=v[6],
                )
                for i, v in enumerate(KNOWLEDGE_NODES_SEED, 1)
                if v[1:3] == (stage, subject)
            ]
            assert pool
            secs = bp["sections"]
            count = sum(s["count"] for s in secs)
            selection = ensure_section_slots(plan(pool, count, 60, {}), pool, secs)
            items = generate(selection, 60, False, section_specs=secs)
            assert len(items) == count
            essays = [
                it for it in items if it.get("question_kind") == "essay_multi_part"
            ]
            assert essays and all(
                e["kind"] == "manual" and len(e["sub_questions"]) >= 2 for e in essays
            ), bp["id"]
            assert sum(it["points"] for it in items) == sum(
                sum(sec["points"]) for sec in secs
            )
            assert all(
                sum(r["points"] for r in e["rubric"]) == e["points"] for e in essays
            )


def test_junior_case_space_is_distinct_and_reproducible():
    from app.services.question_bank.junior_cases import CASES, COUNT
    from app.services.question_bank.science_caps import junior_row

    assert Counter(code[:2] for code in CASES) == {"JP": 20, "JC": 20, "JB": 20}
    assert COUNT == 200
    seen = set()
    for code in CASES:
        for n in range(1, COUNT + 1):
            r = junior_row(code, n)
            assert r["id"] == f"LJ:{code}:{n:03d}"
            assert r["stem"] not in seen
            seen.add(r["stem"])
            assert all(c not in str(r) for c in ("¿", "�", "|", "None"))
            assert [s["points"] for s in r["sub_questions"]] == [3, 4, 5]
            for s, why in zip(
                r["sub_questions"], r["solution"].splitlines(), strict=True
            ):
                assert s["answer"] and len(why) > 27 and why.startswith(s["label"])
                assert sum(x["points"] for x in s["rubric"]) == s["points"]

    # 边界分别为能否刚好到达、蒸干与否、昼夜净积累严格为正。
    from app.services.question_bank.junior_cases import material

    def third(code, a, b, c):
        number = 1 + (a + 10 * b + 50 * c) * pow(73, -1, COUNT) % COUNT
        return material(code, number)[1][-1][1]

    assert "不能" in third("JP-23", 0, 0, 0)
    assert "恰好" in third("JP-23", 0, 1, 0)
    assert "1 m" in third("JP-23", 0, 2, 0)
    assert third("JC-19", 0, 0, 3).startswith("不能")
    assert "1∶4" in third("JC-19", 0, 0, 0)
    for b in range(5):
        for c in range(4):
            h = int(third("JB-26", 0, b, c).split()[0])

            def net(t, b=b, c=c):
                return t * (6 + b) - (24 - t) * (1 + c)

            assert net(h - 1) <= 0 < net(h)


def test_junior_variant_calculations_from_displayed_data():
    """Recompute using the numbers visible to a student, independently of the generator."""
    import re
    from math import ceil

    from app.services.question_bank.junior_cases import COUNT, material

    def values(line):
        return [float(x) for x in re.findall(r"[0-9]+(?:\.[0-9]+)?", line)]

    for n in range(1, COUNT + 1):
        stem, parts = material("JC-18", n)
        mass, percent, recovery, purity, _, _ = values(stem)
        iron = mass * percent / 100 * 112 / 160
        assert values(parts[0][1]) == [iron]
        assert abs(values(parts[1][1])[0] - iron * recovery / purity) <= 0.005001
        assert abs(values(parts[2][1])[0] - mass * 5 / recovery) <= 0.005001

        stem, parts = material("JP-29", n)
        low_i, low_u, rated_i, rated_u, _, _, source = values(stem)
        low_r, rated_r = values(parts[0][1])
        assert abs(low_r - low_u / low_i) <= 0.005001
        assert abs(rated_r - rated_u / rated_i) <= 0.005001
        assert abs(values(parts[1][1])[0] - (source - rated_u) / rated_i) < 1e-8

        stem, parts = material("JP-13", n)
        first, t, stop, last, target, limit = values(stem)
        assert abs(values(parts[0][1])[1] - first / (t - stop)) <= 0.005001
        max_time = (first + last) / target - t
        assert abs(values(parts[1][1])[0] - max_time) <= 0.000501
        assert parts[2][1].startswith("能") == (max_time + 1e-8 >= last / limit)

        stem, parts = material("JC-23", n)
        p, q, mass, bag, *_ = values(stem)
        equivalent = mass * p * 136 / (100 * q)
        assert abs(values(parts[1][1])[0] - equivalent) <= 0.000501
        assert values(parts[2][1]) == [ceil(equivalent / bag)]

        stem, parts = material("JB-11", n)
        flowers, _, n1, s1, n2, s2 = values(stem)
        assert values(parts[0][1]) == [100 * n1 / flowers]
        assert values(parts[1][1]) == [n2 * s2 - n1 * s1]

        stem, parts = material("JB-20", n)
        _, egg, larva, pupa, life, start, days = values(stem.split("按完整天计")[0])
        adult = egg + larva + pupa
        for i, shift in ((1, 0), (2, 2)):
            overlap = set(range(int(adult), int(adult + life))) & set(
                range(int(start - shift), int(start + days - shift))
            )
            assert values(parts[i][1]) == [len(overlap)]


def test_junior_variant_preview_and_insert(client):
    t, _, student = _register_school(client, "juniorcases")
    path = API + "/open-bank/junior/"
    assert client.get(path + "JP-13?variant=2", headers=student).status_code == 403
    for suffix in ("JP-13?variant=0", "JP-13?variant=201", "SM-01", "JC-99"):
        assert client.get(path + suffix, headers=t).status_code == 422
    cid = client.post(
        API + "/classrooms",
        headers=t,
        json={"name": "模拟初中班", "stage": "junior", "grade_label": "初三"},
    ).json()["id"]
    junior = client.post(
        API + "/students",
        headers=t,
        json={
            "name": "示例学生",
            "classroom_id": cid,
            "stage": "junior",
            "grade_label": "初三",
        },
    ).json()
    assert junior["stage"] == "junior"
    for code, subject in (
        ("JP-13", "physics"),
        ("JC-01", "chemistry"),
        ("JB-11", "biology"),
    ):
        result = client.get(
            API
            + f"/open-bank?stage=junior&subject={subject}&kind=essay_multi_part&solved=true",
            headers=t,
        ).json()
        assert result["total"] == (60 if subject == "physics" else 38)
        r = client.get(path + code + "?variant=200", headers=t).json()
        assert r["variant"] == r["variant_count"] == 200
        by_title = client.get(
            API + f"/open-bank?stage=junior&subject={subject}&q=" + r["case_title"],
            headers=t,
        ).json()
        first = next(x for x in by_title["items"] if x["code"] == code)
        assert first["stem"] != r["stem"] and first["variant"] == 1
        p = client.post(
            API + "/papers",
            headers=t,
            json={
                "subject": subject,
                "student_id": junior["id"],
                "mode": "single",
                "blueprint": f"zhongkao_{subject}_std",
            },
        ).json()[0]
        url = API + f"/papers/{p['id']}/items"
        entry = {
            "node_id": p["items"][0]["node"],
            "external_id": r["id"],
            "confirmed": True,
            "points": 14,
        }
        for invalid in (
            "LJ:JP-13:000",
            "LJ:JC-01:201",
            "LJ:JB-11:1",
            "LJ:JP-13:001" if subject != "physics" else "LJ:JB-11:001",
        ):
            assert (
                client.put(
                    url, headers=t, json={"add": [dict(entry, external_id=invalid)]}
                ).status_code
                == 422
            )
        resp = client.put(
            url,
            headers=t,
            json={"add": [entry], "remove": list(range(len(p["items"])))},
        )
        assert resp.status_code == 200, resp.text[:250]
        item = resp.json()["items"][0]
        assert item["stem"] == r["stem"] and item["solution"] == r["solution"]
        assert item["external_id"] == r["id"]
        assert sum(q["points"] for q in item["sub_questions"]) == 14
        assert [q["answer"] for q in item["sub_questions"]] == [
            q["answer"] for q in r["sub_questions"]
        ]
        assert client.put(url, headers=t, json={"add": [entry]}).status_code == 409


def test_junior_essay_rotation_preserves_selected_nodes_and_slots(monkeypatch):
    from app.services import variants

    nodes = [
        SimpleNamespace(code=code, id=i)
        for i, code in enumerate(("JP-13", "JP-20", "JP-25", "JP-11"))
    ]
    selection = list(zip(nodes, [90, 80, 65, 45]))
    sections = [
        {"slot": "choice", "title": "单选", "count": 2},
        {"slot": "essay", "title": "综合应用", "count": 2},
    ]
    # Force the first eligible topic. Only the input order changes, never the set of selected nodes.
    monkeypatch.setattr(variants.random, "choice", lambda items: items[0])
    swapped = variants.ensure_section_slots(selection, nodes, sections)
    assert {n.id for n, _ in swapped} == {n.id for n in nodes}
    assert len({n.code for n, _ in swapped[-2:]}) == 2
    assert swapped[2][0].code == "JP-13"
    assert [b for _, b in swapped] == [90, 80, 65, 45]
    monkeypatch.setattr(variants.random, "shuffle", lambda items: items.reverse())
    ranked = variants.plan(nodes, 2, 65, {0: 100})
    assert [node.id for node, _ in ranked] == [0, 3]


def test_inquiry_essay_slots_preserve_planned_question_kind():
    """These four topics offer both lab blanks and multi-part essays."""
    from app.seeds.knowledge_graph import KNOWLEDGE_NODES_SEED
    from app.services.paper_plan.contracts import infer_question_kind
    from app.services.tiered_bank import EXAM_BLUEPRINTS
    from app.services.variants import generate

    bp = next(b for b in EXAM_BLUEPRINTS if b["id"] == "zhongkao_biology_std")
    section = bp["sections"][-1]
    assert infer_question_kind(section["slot"], section["title"]) == "essay_multi_part"
    topics = {
        v[0]: SimpleNamespace(id=i, code=v[0], stage=v[1], subject=v[2],
                              module=v[3], name=v[5], difficulty=v[6])
        for i, v in enumerate(KNOWLEDGE_NODES_SEED, 1)
        if v[0] in {"JB-01", "JB-02", "JB-08", "JB-26"}
    }
    for codes in (("JB-01", "JB-02"), ("JB-08", "JB-26")):
        selection = [(topics[code], 60) for code in codes]
        for spec in (section, {**section, "title": "实验设计与探究"}):
            rows = generate(selection, 60, False, section_specs=[spec])
            assert [q["code"] for q in rows] == list(codes)
            assert [q["points"] for q in rows] == [12, 12]
            assert all(q["question_kind"] == "essay_multi_part" and q["kind"] == "manual"
                       and len(q["sub_questions"]) >= 2 and sum(s["points"] for s in q["rubric"]) == 12
                       for q in rows)
        for spec in ({**section, "title": "实验探究题"}, {**section, "question_kind": "experiment"}):
            labs = generate(selection, 60, False, section_specs=[spec])
            assert [q["question_kind"] for q in labs] == ["experiment", "experiment"]
