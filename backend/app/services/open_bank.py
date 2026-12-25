"""Local, teacher-reviewed imports. Never sampled by automatic paper generation."""

import gzip
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[1] / "seeds/open_bank"
SOURCES = {
    "理析原创": ("理析学情", "", "原创精讲"),
    "ARC-ZH": (
        "Clark 等 · AI2 / chris0809 译",
        "https://huggingface.co/datasets/chris0809/arc-easy-zh",
        "CC BY-SA 4.0",
    ),
    "K12": (
        "zhenliuu",
        "https://huggingface.co/datasets/zhenliuu/k12-multidisciplinary",
        "商用授权未确认",
    ),
    "GAOKAO-Bench": (
        "OpenLMLab",
        "https://github.com/OpenLMLab/GAOKAO-Bench",
        "Apache-2.0",
    ),
    "GAOKAO-MM": ("OpenMOSS", "https://github.com/OpenMOSS/GAOKAO-MM", "Apache-2.0"),
    "C-MHChem": (
        "AI4Chem",
        "https://huggingface.co/datasets/AI4Chem/C-MHChem-Benchmark-Chinese-Middle-high-school-Chemistry-Test",
        "MIT",
    ),
    "CMID": (
        "Mxode",
        "https://huggingface.co/datasets/Mxode/CMID-Chinese_Math_Instruct_Dataset",
        "CC BY-SA 4.0",
    ),
}
LABELS = {
    "essay_multi_part": "综合解答题",
    "single_choice": "单项选择题",
    "multi_choice": "多项选择题",
    "blank": "填空题",
}


def _entry(row):
    text = " ".join(
        [
            row["id"],
            row["code"],
            row.get("paper", ""),
            row.get("case_title", ""),
            row["stem"],
            *row["choices"],
            *(p["prompt"] for p in row.get("sub_questions", [])),
        ]
    )
    return row, "".join(text.casefold().split())


@lru_cache(maxsize=1)
def _index():
    from app.services.question_bank.concept_checks import review_checks
    from app.services.question_bank.science_caps import review_rows

    index = {}
    for row in (*review_rows(), *review_checks()):
        if row["id"] in index:
            raise ValueError(f"重复原创题号 {row['id']}")
        index[row["id"]] = _entry(row)
    for source in SOURCES:
        if source in ("K12", "理析原创"):
            continue
        with gzip.open(ROOT / (source + ".jsonl.gz"), "rt", encoding="utf8") as stream:
            for row in map(json.loads, stream):
                index[row["id"]] = _entry(row)
    return index


@lru_cache(maxsize=1)
def _manifest():
    return json.loads((ROOT / "K12.json").read_text(encoding="utf8"))["packs"]


@lru_cache(maxsize=1)
def _index_buckets():
    buckets: dict[tuple[str, str], list[tuple[dict, str]]] = {}
    for entry in _index().values():
        row = entry[0]
        key = (row["stage"], row["subject"])
        buckets.setdefault(key, []).append(entry)
    return buckets


@lru_cache(maxsize=8)
def _pack(prefix):
    if prefix not in _manifest():
        return {}
    with gzip.open(ROOT / f"K12-{prefix}.jsonl.gz", "rt", encoding="utf8") as stream:
        return {r["id"]: _entry(r) for r in map(json.loads, stream)}


def _prefix(stage, subject):
    return ("J" if stage == "junior" else "S") + subject[0].upper()


def search(
    subject,
    stage,
    q="",
    source="",
    kind="",
    year=None,
    offset=0,
    limit=10,
    solved=False,
    series="",
):
    series_prefix = {"inquiry": "LI:", "variants": "LJ:", "classic": "LX:"}.get(series)
    words = q.casefold().split()
    counts = Counter()
    total = 0
    page = []
    prefix = _prefix(stage, subject)
    pools = [_index_buckets().get((stage, subject), ())]
    if not series_prefix and not year and kind not in ("essay_multi_part", "blank"):
        pools.append(_pack(prefix).values())
    for pool in pools:
        for row, text in pool:
            if row["subject"] != subject or row["stage"] != stage:
                continue
            if series_prefix and not row["id"].startswith(series_prefix):
                continue
            if (kind and row["question_kind"] != kind) or (
                year and row.get("year") != year
            ):
                continue
            if solved and not row.get("solution"):
                continue
            if not all(word in text for word in words):
                continue
            counts[row["source"]] += 1
            if source and row["source"] != source:
                continue
            if offset <= total < offset + limit:
                page.append(row)
            total += 1
    return {
        "total": total,
        "counts": counts,
        "sources": SOURCES,
        "items": page,
        "size": len(_index()) + sum(x["count"] for x in _manifest().values()),
    }


def _figure(row):
    # Only embed the validated local PNG, never markup supplied by a client.
    w, h = int(row["width"]), int(row["height"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<image width="{w}" height="{h}" xlink:href="data:image/png;base64,{row["png"]}"/></svg>'
    )


def junior_variant(code: str, number: int):
    from app.services.question_bank.junior_cases import CASES, COUNT
    from app.services.question_bank.science_caps import junior_row

    if code not in CASES or not 1 <= number <= COUNT:
        raise HTTPException(422, "综合题编号或组号不存在")
    return junior_row(code, number)


def _resolve(ref: str, exam):
    if not isinstance(ref, str):
        raise HTTPException(422, "题源编号不存在")
    match = re.fullmatch(r"LJ:(J[BCP]-[0-9]{2}):([0-9]{3})", ref)
    if match:
        return junior_variant(match[1], int(match[2]))
    pool = _pack(_prefix(exam.stage, exam.subject)) if ref.startswith("K12:") else _index()
    if ref not in pool:
        raise HTTPException(422, "题源编号不存在")
    return pool[ref][0]


def insert_reviewed(items, entry, node, exam, points):
    ref = entry["external_id"]
    r = _resolve(ref, exam)
    if (exam.subject, exam.stage) != (r["subject"], r["stage"]):
        raise HTTPException(422, "网络题的学科、学段必须与当前试卷一致")
    if any(
        it.get("external_id") == ref
        or (it["stem"] == r["stem"] and it.get("choices", []) == r["choices"])
        for it in items
    ):
        raise HTTPException(409, "此题已在试卷中")
    if entry.get("confirmed") is not True:
        raise HTTPException(422, "请先核对题目、答案及知识点")
    kind = r["question_kind"]
    raw_key = str(entry.get("reviewed_key", "")).strip()
    if kind == "essay_multi_part" and points < len(r["sub_questions"]):
        raise HTTPException(422, "总分不能少于小问数")
    if kind == "blank":
        from app.services.variants import value as _eval_val

        key = raw_key
        if not key or len(key) > 64:
            raise HTTPException(422, "答案格式不符合题型")
        try:
            parsed_val = _eval_val(key)
            if not getattr(parsed_val, "is_real", False):
                raise ValueError("not real")
        except Exception:
            raise HTTPException(422, "答案格式不符合题型")
    else:
        key = raw_key.upper()
        pattern = {
            "essay_multi_part": "",
            "single_choice": "[A-D]",
            "multi_choice": "[A-D]{2,4}",
        }
        if not re.fullmatch(pattern[kind], key) or (
            kind == "multi_choice" and len(set(key)) != len(key)
        ):
            raise HTTPException(422, "答案格式不符合题型")
        if kind == "multi_choice":
            key = "".join(sorted(key))
    author, url, license_name = SOURCES[r["source"]]
    note = f"{ref} · {author} · {license_name}（整理） {url}"
    if r["source"] == "理析原创":
        note = f"{ref} · 理析原创"
    if r["source"] in ("CMID", "ARC-ZH"):
        note += " https://creativecommons.org/licenses/by-sa/4.0/"
    item = {
        "node": node.id,
        "code": node.code,
        "name": node.name,
        "module": node.module,
        "points": points,
        "external_id": ref,
        "source_note": note,
        "stem": r["stem"],
        "choices": r["choices"],
        "key": key,
        "solution": r.get("solution", "") if key == r["key"] else "",
        "unit": "",
        "rubric": [],
        "question_kind": kind,
        "partial_credit": kind == "multi_choice",
        "kind": "choice" if r["choices"] else "number",
        "verified": False,
    }
    if kind == "essay_multi_part":
        item.update(kind="manual", tier="hard", sub_questions=r["sub_questions"])
    if "png" in r:
        item.update(figure_svg=_figure(r), figure_caption="")
    for i in reversed(range(len(items))):
        old = items[i]
        old_kind = old.get("question_kind") or (
            "single_choice" if old.get("choices") else None
        )
        if old_kind == kind and old.get("section"):
            item["section"] = old["section"]
            items.insert(i + 1, item)
            return
    item["section"] = "补充题 · " + LABELS[kind]
    items.append(item)
