"""Curated independent families, preserving the textbook book of each registry node."""
from functools import partial
from . import challenge_essays, challenge_labs, challenge_math, challenge_physics
from .common import mb, mc, mp, sq


def _choice(fields, rng):
    stem, *options, key, explanation = fields
    order = list(range(4))
    rng.shuffle(order)
    answer = "".join("ABCD"[i] for i, j in enumerate(order) if "ABCD"[j] in key)
    return mc(stem + "下列说法正确的是（多选）。", [options[j] for j in order],
              answer, explanation + "故选" + answer + "。", tags=["推理论证", "条件辨析"])


def _experiment(fields, rng):
    stem, *prompts, explanation = fields
    subs = []
    for i, prompt in enumerate(prompts):
        text, answer = prompt.rsplit("=", 1)
        kind = "number" if answer.replace(".", "", 1).isdigit() else "text"
        subs.append(sq(text, answer, (2, 3, 3)[i], kind))
    return mb(stem, subs, explanation, tags=["实验数据分析", "证据推理"])


def _essay(fields, rng):
    stem, *questions = fields
    subs, solutions = [], []
    for i, question in enumerate(questions):
        task, marking = question.rsplit("=", 1)
        prompt, solution = task.split("=", 1)
        points = (3, 4, 5)[i]
        subs.append(sq(prompt, solution, points, rubric=[(marking, points - 1), ("结论完整且适用于题设", 1)]))
        solutions.append(f"（{i + 1}）{solution}")
    return mp(stem, subs, "\n".join(solutions), tags=["综合应用", "推理论证"])


def families():
    for rows, prefix, style, generator, tier, width in (
        (challenge_math.ROWS, "SM-", "multi_choice", _choice, "hard", 7),
        (challenge_physics.ROWS, "SP-", "multi_choice", _choice, "hard", 7),
        (challenge_labs.ROWS, "", "experiment", _experiment, "hard", 5),
        (challenge_essays.ROWS, "", "essay_multi_part", _essay, "hard", 4),
        (challenge_essays.MIDDLE, "", "essay_multi_part", _essay, "medium", 4),
    ):
        for line in rows.strip().splitlines():
            code, *fields = line.split("|")
            if len(fields) != width or not all(fields):
                raise ValueError(f"题库字段不完整 {prefix}{code}")
            yield prefix + code, tier, style, partial(generator, tuple(fields))
