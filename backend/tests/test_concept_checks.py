"""Regression coverage for circuit exports, concept checks and assessment isolation."""
import random
import re
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

from app.services.diagrams import build_question_figure
from app.services.grading import evaluate_score
from app.services.question_bank import physics_senior as physics
from app.services.question_bank.concept_checks import APPLIED, CHECKS, card_check
from app.services.typeset import build_word_docx, latex_to_typst_math, latex_to_unicode
from app.services.variants import BANK, choice_identity, generate, question_bank_templates


def test_legacy_control_spaces_in_both_exports():
    for tex in (r"r=1\ \Omega", r"R=9\ \Omega", r"R=9\,\Omega", r"R=9\:\Omega"):
        assert "\\" not in latex_to_typst_math(tex)
        assert "Omega" in latex_to_typst_math(tex)
        assert latex_to_unicode(tex).split()[-1] == "Ω"
    sample = physics._sp10_m(random.Random(0))
    assert sample["answer"] == 9
    sample.update(choices=["7", "8", "9", "10"], kind="choice", key="C")
    word = build_word_docx("电路", "路端电压", [sample], lambda *_: "", layout="a4_single")
    xml = ZipFile(BytesIO(word)).read("word/document.xml").decode()
    from docx import Document
    document = Document(BytesIO(word))
    stem = next(p for p in document.paragraphs if "内阻" in p.text)
    assert stem.paragraph_format.keep_with_next and stem.paragraph_format.keep_together
    assert xml.count("Ω") == 2 and "¿" not in xml and "\\" not in xml
    assert re.search(r"r=1\s*Ω", xml) and re.search(r"R=9\s*Ω", xml)
    svg, caption = build_question_figure("SP-10", sample["stem"], figure_spec=sample["figure_spec"])
    for label in ["E=10 V", "r=1 Ω", "R=9Ω"]:
        assert label in svg and label in caption
    assert ">R<" not in svg and ">A<" not in svg and ">V<" not in svg


def test_concept_questions_cover_every_code_without_answer_drift():
    assert set(CHECKS) == set(BANK)
    assert len({q.stem for q in CHECKS.values()}) == len(CHECKS)
    for code, check in CHECKS.items():
        card = card_check(code)
        assert card_check(code) == card
        assert card["choices"]["ABCD".index(card["key"])] == check.options[0]
        templates = [t for t in question_bank_templates()[code] if t.question_style == "single_choice"]
        expected = [check] + ([APPLIED[code]] if code in APPLIED else [])
        assert len(templates) == len(expected)
        for template, example in zip(templates, expected, strict=True):
            for seed in range(8):
                item = template.generator(random.Random(seed))
                assert len(set(map(choice_identity, item["choices"]))) == 4
                for letter, text in zip("ABCD", item["choices"]):
                    score = evaluate_score({**item, "kind": "choice"}, letter, max_points=4)
                    assert score["score"] == (4 if text == example.options[0] else 0)


def test_single_choice_selection_does_not_change_other_slots(monkeypatch):
    node = SimpleNamespace(code="SP-10", id=1, name="闭合电路")
    rng = random.Random(18207)
    monkeypatch.setattr("app.services.variants.random.Random", lambda: rng)
    items = [generate([node], 65, True, slots=["choice"])[0] for _ in range(32)]
    assert any(item["stem"] == CHECKS[node.code].stem for item in items)
    assert any("求路端电压" in item["stem"] for item in items)
    assert all(len(item["choices"]) == 4 and len(item["key"]) == 1 for item in items)
    for _ in range(8):
        blank = generate([node], 65, False, slots=["blank"])[0]
        assert blank["kind"] == "number" and not blank["choices"]


def test_circuit_variants_by_independent_relations():
    rng = random.Random(21)
    for _ in range(48):
        item = physics._sp10_internal(rng)
        e, load, u = map(int, re.findall(r"\d+", item["stem"]))
        assert u * (load + item["answer"]) == e * load
        item = physics._sp10_heat(rng)
        r, i, t = map(int, re.findall(r"\d+", item["stem"]))
        assert item["answer"] == i * i * r * t
        item = physics._sp10_intercept(rng)
        i, u, j, v = map(int, re.findall(r"\d+", item["stem"]))
        assert (item["answer"] - u) * j == (item["answer"] - v) * i
        item = physics._sp10_equal_power(rng)
        r, x = map(int, re.findall(r"\d+", item["stem"]))
        y = item["answer"]
        assert x != y and x * (y + r)**2 == y * (x + r)**2


def test_bank_notation_survives_word_and_pdf():
    from app.services.typeset import _latex_to_omml_inner
    import typst

    expressions = [
        r"\sqrt[3]{125}", r"\overrightarrow{AB}\cdot\overrightarrow{AC}",
        r"\vec a\cdot\vec b", r"\bar x=10", r"\Delta\Phi", r"30\%",
        r"f(x)=\begin{cases}2x+1,&x\ge 0\\ x^2,&x<0\end{cases}",
        r"\underline{\quad}\text{Al}", r"\xrightarrow{\text{点燃}}", r"H2SO4",
    ]
    for expr in expressions:
        assert "\\" not in _latex_to_omml_inner(expr)
        assert "\\" not in latex_to_typst_math(expr)
    assert "<m:deg>" in _latex_to_omml_inner(expressions[0])
    assert "<m:acc>" in _latex_to_omml_inner(expressions[1])
    assert "<m:eqArr>" in _latex_to_omml_inner(expressions[6])
    assert "⋅" in latex_to_typst_math(expressions[2])
    src = "\n\n".join("$" + latex_to_typst_math(expr) + "$" for expr in expressions)
    assert typst.compile(src.encode()).startswith(b"%PDF")


def test_recovered_metal_cannot_exceed_input():
    from app.services.question_bank.chemistry_senior import _sc10_m

    rng = random.Random(15)
    for _ in range(100):
        item = _sc10_m(rng)
        ore, percent, output = map(int, re.findall(r"\d+", item["stem"]))
        assert output * 100 <= ore * percent
        assert output * 10000 == item["answer"] * ore * percent
