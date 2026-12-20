"""Original concept checks shared by the knowledge library and single-choice papers.

UTF-8 rows: node | focus | question | correct | distractor × 3 | reasoning.
The first option is the source of truth. Only shuffled options leave this module.
"""

from dataclasses import dataclass
from pathlib import Path
from random import Random


@dataclass(frozen=True)
class ConceptCheck:
    code: str
    topic: str
    stem: str
    options: tuple[str, ...]
    solution: str

    def generate(self, rng: Random) -> dict:
        options = list(self.options)
        rng.shuffle(options)
        item = {
            "stem": self.stem,
            "choices": options,
            "key": "ABCD"[options.index(self.options[0])],
            "solution": self.solution,
            "question_kind": "single_choice",
            "competency_tags": [self.topic],
            "rubric": [{"name": self.topic, "points": 1}],
        }
        if self.code == "SM-14":
            item["figure_spec"] = {
                "type": "circle_line",
                "params": {"r": 5, "d": 3},
                "strict_match": True,
            }
        return item


def _load(folder: str) -> dict[str, ConceptCheck]:
    checks = {}
    for path in sorted(Path(__file__).with_name(folder).glob("*.txt")):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            fields = [field.strip() for field in line.split("|")]
            if len(fields) != 8 or not all(fields) or len(set(fields[3:7])) != 4:
                raise ValueError(f"辨析题格式或选项错误 {path.name}:{i}")
            code, topic, stem, *options, solution = fields
            if code in checks:
                raise ValueError(f"重复辨析题编号 {code}")
            checks[code] = ConceptCheck(code, topic, stem, tuple(options), solution)
    return checks


CHECKS = _load("checks")
APPLIED = _load("applied_checks")


def review_checks():
    """Expose each junior science check once with a stable answer order."""
    subjects = {"JP": "physics", "JC": "chemistry", "JB": "biology"}
    for tag, bank in (("LA", APPLIED), ("LC", CHECKS)):
        for code, check in bank.items():
            if code[:2] in subjects:
                item = check.generate(Random(tag + code if tag == "LA" else code))
                yield {
                    "id": f"{tag}:{code}",
                    "source": "理析原创",
                    "subject": subjects[code[:2]],
                    "stage": "junior",
                    "code": code,
                    "case_title": check.topic,
                    "question_kind": "single_choice",
                    "stem": item["stem"],
                    "choices": item["choices"],
                    "key": item["key"],
                    "solution": item["solution"],
                }


def card_check(code: str) -> dict | None:
    check = CHECKS.get(code)
    if not check:
        return None
    # Stable on reload and independent from the order used on an assigned paper.
    data = check.generate(Random(code))
    return {k: data[k] for k in ("stem", "choices", "key", "solution")} | {
        "topic": check.topic
    }
