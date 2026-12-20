"""原创三问综合题。独立母题按知识点编号定位，同一题同时供自动组卷和教师选题。"""

from functools import partial
from pathlib import Path

from . import junior_cases
from .common import mp, sq


def _problem(stem, parts, rng):
    subs, reasoning = [], []
    for i, (prompt, answer, why, method) in enumerate(parts, 1):
        points = i + 2
        rubric = [(method, points - 1), ("给出完整结论及适用条件", 1)]
        subs.append(sq(prompt, answer, points, rubric=rubric))
        reasoning.append(f"({i}) {why}")
    return mp(stem, subs, "\n".join(reasoning))


def _load(folder):
    for file in sorted(Path(__file__).with_name(folder).glob("*.txt")):
        for block in file.read_text(encoding="utf-8-sig").strip().split("\n\n"):
            head, *rows = block.splitlines()
            meta, stem = head.split("|")
            code, book, *title = meta.split(maxsplit=2)
            parts = [line.split("|") for line in rows]
            if len(parts) != 3 or any(len(p) != 4 or not all(p) for p in parts):
                raise ValueError(f"三问综合题格式错误 {code}")
            yield (
                (title[0] if title else ""),
                (
                    code,
                    "hard",
                    int(book),
                    40,
                    "essay_multi_part",
                    "",
                    partial(_problem, stem, parts),
                ),
            )


def _generate_case(code, rng):
    number = rng.randint(1, junior_cases.COUNT) if rng is not None else 1
    return _problem(*junior_cases.material(code, number), rng)


_FIXED = list(_load("science"))
_INQUIRY = list(_load("inquiry"))
TEMPLATES = [template for _, template in _FIXED + _INQUIRY] + [
    (code, "hard", book, 40, "essay_multi_part", "", partial(_generate_case, code))
    for code, (book, _, _) in junior_cases.CASES.items()
]


def _row(code, item):
    return {
        "id": "LX:" + code,
        "source": "理析原创",
        "code": code,
        "stage": "junior" if code.startswith("J") else "senior",
        "subject": {"B": "biology", "P": "physics", "C": "chemistry"}[code[1]],
        "question_kind": "essay_multi_part",
        "stem": item["stem"],
        "choices": [],
        "solution": item["solution"],
        "sub_questions": item["sub_questions"],
        "key": "",
        "points": sum(s["points"] for s in item["sub_questions"]),
    }


def junior_row(code: str, number: int):
    item = _problem(*junior_cases.material(code, number), None)
    return {
        **_row(code, item),
        "id": f"LJ:{code}:{number:03d}",
        "case_title": junior_cases.CASES[code][1],
        "variant": number,
        "variant_count": junior_cases.COUNT,
    }


def review_rows():
    for code in sorted(junior_cases.CASES):
        yield junior_row(code, 1)
    for title, (code, *_, generate) in _INQUIRY:
        yield {**_row(code, generate(None)), "id": "LI:" + code, "case_title": title}
    for _, (code, *_, generate) in _FIXED:
        yield _row(code, generate(None))
