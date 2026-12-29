"""Regression tests for Item 4: JM-34 template fix, legacy reprint adapter, localized PDF formula fallback, and 8-blueprint export checks."""

from __future__ import annotations

import copy
import io
import random
import re
import unicodedata
import zipfile
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import pypdfium2 as pdfium
import pytest
import typst

from app.core.database import get_db
from app.main import app
from app.models.entities import Exam, KnowledgeNode
from app.models.learning import Paper
from app.services import omr, preview_render
from app.services.paper_scoring import align_scores
from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest
from app.services.question_bank.junior_math_essays import _jm34_essay_1
from app.services.question_bank.physics_junior import _jp19_m
from app.services.typeset import (
    _compile_exam_typst_with_source,
    _detect_unsubstituted_placeholders,
)
from test_learning import school as school  # noqa: PLC0414

API = "/api/v1"


def _db_ctx():
    from contextlib import contextmanager

    @contextmanager
    def _cm():
        gen = app.dependency_overrides[get_db]()
        db = next(gen)
        try:
            yield db
        finally:
            try:
                next(gen)
            except StopIteration:
                pass

    return _cm()


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    parts: list[str] = []
    with closing(pdfium.PdfDocument(pdf_bytes)) as doc:
        for i in range(len(doc)):
            page = doc[i]
            try:
                tp = page.get_textpage()
                try:
                    parts.append(tp.get_text_bounded())
                finally:
                    tp.close()
            finally:
                page.close()
    return "\n".join(parts)


def _setup_teacher_headers(client, teacher):
    me = client.get(f"{API}/auth/me", headers=teacher).json()
    tid = int(me["tenants"][0]["id"])
    return me, tid, {**teacher, "X-Tenant-Id": str(tid)}


def _assert_clean_rendered_text(text: str, *, context: str = "") -> None:
    assert "{x2}" not in text, f"{context}: leaked {{x2}}"
    assert "$x>x2$" not in text, f"{context}: leaked $x>x2$"
    assert "{v}" not in text, f"{context}: leaked {{v}}"
    assert "$" not in text, f"{context}: stray '$' leaked in rendered text: {[ln for ln in text.splitlines() if '$' in ln][:3]}"
    assert "¿" not in text, f"{context}: leaked '¿'"
    assert "\ufffd" not in text, f"{context}: leaked replacement char"
    bare_cmd = re.search(r"\\(?:dfrac|frac|sqrt|times|cdot|triangle|angle|le|ge|ne|text|mathrm)\b", text)
    assert bare_cmd is None, f"{context}: leaked bare LaTeX command {bare_cmd.group(0)}"


class _FixedChoiceRng(random.Random):
    def __init__(self, first_choice):
        super().__init__(42)
        self._first = first_choice

    def choice(self, seq):
        if self._first in seq:
            return self._first
        return seq[0]


@pytest.mark.parametrize("pair", [(2, -4), (2, -6), (1, -3)])
def test_jm34_essay_1_all_three_parameter_pairs(pair):
    x1, x2 = pair
    b = -(x1 + x2)
    y1 = x1 + b
    out = _jm34_essay_1(_FixedChoiceRng(pair))
    stem = out["stem"]
    subs = out["sub_questions"]
    sol = out["solution"]
    assert f"A({x1},{y1})" in stem
    assert f"B({x2},n)" in stem
    assert len(subs) == 3
    p3 = subs[2]["prompt"]
    a3 = subs[2]["answer"]
    assert "{x2}" not in p3 and "$x>x2$" not in p3
    assert f"$x>{x2}$" in p3
    assert r"\dfrac{k}{x}" in p3
    assert f"{x2} < x < 0 或 x > {x1}" in a3
    assert f"{x2}<x<0" in sol and f"x>{x1}" in sol


@pytest.mark.parametrize("vel", [5, 10, 15])
def test_jp19_m_velocity_placeholder_expanded(vel):
    out = _jp19_m(_FixedChoiceRng(vel))
    assert "{v}" not in out["solution"]
    assert f"${vel}\\text{{ m/s}}$" in out["solution"]


def test_detect_unsubstituted_placeholders_preserves_valid_latex():
    assert _detect_unsubstituted_placeholders(r"x>{x2}") == ["{x2}"]
    assert _detect_unsubstituted_placeholders(r"\dfrac{k}{{missing_val}}") == ["{missing_val}"]
    assert _detect_unsubstituted_placeholders(r"x+b>\dfrac{k}{x}") == []
    assert _detect_unsubstituted_placeholders(r"S_{\triangle AOB} = \dfrac{1}{2}ab") == []
    assert _detect_unsubstituted_placeholders(r"2^x = 2^{a} \times 2^{b}") == []
    assert _detect_unsubstituted_placeholders(r"\{x \mid x > 0\}") == []
    assert _detect_unsubstituted_placeholders(r"v_{max} = 10\text{ m/s}") == []


def test_localized_fallback_preserves_same_line_and_neighbor_math_and_rejects_placeholders():
    # 1. One failing but safely degradable math fragment ($CO2 + H2O$) on the SAME line as a healthy fraction ($\dfrac{1}{2}$)
    sections = [
        {
            "lines": [
                {"text": r"1. （5 分）若 $\dfrac{1}{2} + \dfrac{1}{3} = x$，且产物写作 $CO2 + H2O$，求 $x$。"},
                {"fill_blank": True},
                {"spacer": True},
                {"text": r"2. （5 分）已知反比例函数 $y=\dfrac{k}{x}$ 与 $x^2 - 4x + 3 = 0$，求交点。"},
                {"fill_blank": True},
                {"spacer": True},
            ]
        }
    ]
    pdf_bytes, final_src = _compile_exam_typst_with_source(
        "局部公式降级测试", "满分：10 分", sections, layout="a4_single", spacing="writing"
    )
    assert len(pdf_bytes) > 1000
    # Rebuilt Typst source MUST keep healthy math on SAME line and neighbor question in native Typst math!
    assert "$((1) / (2)) + ((1) / (3)) = x$" in final_src
    assert "$y=((k) / (x))$" in final_src
    # Only the failing fragment is degraded cleanly (no $ delimiters inside quotes!)
    assert '#"CO2 + H2O"' in final_src
    assert "$C O2" not in final_src

    text = _extract_pdf_text(pdf_bytes)
    _assert_clean_rendered_text(text, context="localized_fallback")
    assert "CO2 + H2O" in text

    # 2. Suspected unsubstituted template variable -> fail loudly with question number & placeholder name!
    bad_placeholder_sections = [
        {
            "lines": [
                {"text": r"22. （12 分）反比例函数综合题。"},
                {"text": r"　(3) 并说明把两段合并为 $x>{x2}$ 为何错误。（5 分）"},
                {"spacer": True},
            ]
        }
    ]
    with pytest.raises(ValueError) as exc_ph:
        _compile_exam_typst_with_source(
            "未代入变量拦截", "满分：12 分", bad_placeholder_sections, layout="a4_single", spacing="writing"
        )
    assert "第 22 题" in str(exc_ph.value) and "{x2}" in str(exc_ph.value)

    # 3. Unrenderable raw LaTeX command inside failing fragment -> fail loudly with question number!
    bad_cmd_sections = [
        {
            "lines": [
                {"text": r"7. （5 分）计算 $\weirdmacro{a} + x1$ 的值。"},
                {"spacer": True},
            ]
        }
    ]
    with pytest.raises(ValueError) as exc_cmd:
        _compile_exam_typst_with_source(
            "不可无损公式拦截", "满分：5 分", bad_cmd_sections, layout="a4_single", spacing="writing"
        )
    assert "第 7 题" in str(exc_cmd.value)

    # 4. Non-math Typst error (broken SVG) MUST raise TypstError, NOT be masked by math fallback!
    bad_svg_sections = [
        {
            "lines": [
                {"text": r"1. （5 分）已知 $y=\dfrac{1}{x}$。"},
                {"svg": "<svg><not-valid-xml"},
                {"spacer": True},
            ]
        }
    ]
    with pytest.raises(typst.TypstError):
        _compile_exam_typst_with_source(
            "非数学错误不掩盖", "满分：5 分", bad_svg_sections, layout="a4_single", spacing="writing"
        )


def _build_fixed_junior_math_paper_with_jm34(client, t_hdr, *, legacy_broken: bool = False):
    """Build a deterministic junior math paper via real draft API containing fractions + JM-34 essay_1."""
    r = client.post(
        f"{API}/paper-drafts",
        headers=t_hdr,
        json={"stage": "junior", "subject": "math", "blueprint": "zhongkao_math_std"},
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    with _db_ctx() as db:
        jm34 = db.query(KnowledgeNode).filter_by(stage="junior", subject="math", code="JM-34").first()
        assert jm34 is not None
        jm34_info = (jm34.id, jm34.code, jm34.name, jm34.module)

    q_jm34 = _jm34_essay_1(_FixedChoiceRng((2, -6)))
    if legacy_broken:
        q_jm34["sub_questions"][2]["prompt"] = (
            r"结合图像直接写出不等式 $x+b>\dfrac{k}{x}$ 的解集；"
            "并说明若漏写 $x<0$ 或把两段合并为 $x>{x2}$ 为何错误。"
        )
    q_jm34.update(
        {
            "node": jm34_info[0],
            "code": jm34_info[1],
            "name": jm34_info[2],
            "module": jm34_info[3],
            "tier": "hard",
            "kind": "manual",
            "section": items[-1].get("section") or "三、解答题",
            "section_note": items[-1].get("section_note") or "",
            "question_kind": "essay",
            "points": 12,
        }
    )
    items = list(items[:-1]) + [q_jm34]
    items = ensure_item_identities(align_scores(items))
    return items, jm34_info[0]


def test_legacy_jm34_reprint_word_preview_presentation_and_db_immutability(client, school):
    teacher, st, stu_hdr, _ = school
    me, tid, t_hdr = _setup_teacher_headers(client, teacher)

    legacy_items, _ = _build_fixed_junior_math_paper_with_jm34(client, t_hdr, legacy_broken=True)
    assert "{x2}" in legacy_items[-1]["sub_questions"][2]["prompt"]

    with _db_ctx() as db:
        exam = Exam(
            tenant_id=tid,
            classroom_id=st["classroom_id"],
            stage="junior",
            subject="math",
            source_mode="single",
            created_by=me["id"],
            title="初中数学旧卷重印测试",
            total_score=sum(int(it.get("points") or 5) for it in legacy_items),
        )
        p = Paper(student_id=st["id"], exam=exam, items=copy.deepcopy(legacy_items), token="jm" + uuid4().hex[:18])
        stamp_paper_manifest(p)
        db.add(p)
        db.commit()
        pid = p.id
        orig_items = copy.deepcopy(p.items)
        orig_mv = p.manifest_version
        orig_rev = p.revision

    # 1. Student detail, teacher detail, and classroom presentation all display repaired $x>-6$
    stu_view = client.get(f"{API}/papers/{pid}", headers=stu_hdr).json()
    assert "$x>-6$" in stu_view["items"][-1]["sub_questions"][2]["prompt"]
    assert "{x2}" not in stu_view["items"][-1]["sub_questions"][2]["prompt"]
    assert "answer" not in stu_view["items"][-1]["sub_questions"][2]

    pres_view = client.get(f"{API}/papers/{pid}/presentation", headers=t_hdr).json()
    assert "$x>-6$" in pres_view["items"][-1]["sub_questions"][2]["prompt"]
    assert "{x2}" not in pres_view["items"][-1]["sub_questions"][2]["prompt"]

    # 2. Preview meta + preview page PNG + PDF student/key match revision & render cleanly without mutating manifest_version
    meta = client.get(
        f"{API}/papers/{pid}/preview-meta?kind=student&layout=a3_double&spacing=writing", headers=t_hdr
    ).json()
    assert meta["revision"] and meta["revision"] != orig_mv
    pg1 = client.get(
        f"{API}/papers/{pid}/preview-pages/1.png?kind=student&layout=a3_double&spacing=writing&revision={meta['revision']}",
        headers=t_hdr,
    )
    assert pg1.status_code == 200 and pg1.content.startswith(b"\x89PNG")
    pdf_stu = client.get(
        f"{API}/papers/{pid}/pdf/student?layout=a3_double&spacing=writing&expected_revision={meta['revision']}",
        headers=t_hdr,
    )
    assert pdf_stu.status_code == 200
    assert pdf_stu.headers.get("X-Document-Revision") == meta["revision"]
    txt_stu = _extract_pdf_text(pdf_stu.content)
    _assert_clean_rendered_text(txt_stu, context="legacy_jm34_student_pdf")
    assert "【参考答案与解析】" not in txt_stu
    assert "采分点" not in txt_stu

    pdf_key = client.get(
        f"{API}/papers/{pid}/pdf/key?layout=a4_single&spacing=writing", headers=t_hdr
    )
    assert pdf_key.status_code == 200
    txt_key = _extract_pdf_text(pdf_key.content)
    _assert_clean_rendered_text(txt_key, context="legacy_jm34_key_pdf")
    assert "【参考答案与解析】" in txt_key and "采分点" in txt_key

    # 3. Word student & teacher key have native OMML math and zero leaked placeholders
    for endpoint, is_key in (("word", False), ("answers", True)):
        w_res = client.get(f"{API}/papers/{pid}/pdf/{endpoint}?layout=a4_double&spacing=writing", headers=t_hdr)
        assert w_res.status_code == 200
        with zipfile.ZipFile(io.BytesIO(w_res.content)) as zf:
            xml = zf.read("word/document.xml").decode("utf-8")
        assert "<m:oMath" in xml
        assert "{x2}" not in xml and "$x>x2$" not in xml and "¿" not in xml
        if not is_key:
            assert "【解析】" not in xml and "采分点" not in xml
        else:
            assert "【解析】" in xml and "采分点" in xml

    # 4. Persisted DB JSON, revision, and manifest_version remain 100% untouched!
    with _db_ctx() as db:
        reloaded = db.get(Paper, pid)
        assert reloaded.items == orig_items
        assert "{x2}" in reloaded.items[-1]["sub_questions"][2]["prompt"]
        assert reloaded.revision == orig_rev
        assert reloaded.manifest_version == orig_mv

    # 5. Ambiguous legacy JM-34 (stem B(-6,n) disagrees with answer -4 < x < 0) -> printable_item refuses to guess!
    ambig = copy.deepcopy(legacy_items[-1])
    ambig["sub_questions"][2]["answer"] = "解集为 -4 < x < 0 或 x > 2"
    out_ambig = omr.printable_item(ambig)
    assert "{x2}" in out_ambig["sub_questions"][2]["prompt"]
    fake_paper = SimpleNamespace(
        id=999,
        total_score=12,
        token="ambig",
        items=[ambig],
        exam=SimpleNamespace(title="歧义题检查", stage="junior", subject="math", created_at=None),
    )
    with pytest.raises(ValueError) as exc_ambig:
        omr.pdf(fake_paper, "SID001", "student", layout="a4_single", spacing="writing")
    assert "第 1 题" in str(exc_ambig.value) and "{x2}" in str(exc_ambig.value)


@pytest.fixture()
def fixed_junior_math_paper(client, school):
    teacher, _, _, _ = school
    me, tid, t_hdr = _setup_teacher_headers(client, teacher)
    items, _ = _build_fixed_junior_math_paper_with_jm34(client, t_hdr, legacy_broken=False)
    return SimpleNamespace(
        id=1001,
        total_score=sum(int(it.get("points") or 5) for it in items),
        token="jmfixed12variants",
        items=items,
        exam=SimpleNamespace(
            id=1001,
            tenant_id=tid,
            created_by=int(me["id"]),
            title="初中数学标准全真模拟卷",
            stage="junior",
            subject="math",
            created_at=None,
        ),
    )


@pytest.mark.parametrize("layout", ["a4_single", "a3_double"])
@pytest.mark.parametrize("spacing", ["writing", "compact"])
@pytest.mark.parametrize("kind", ["student", "key", "sheet"])
def test_junior_math_12_pdf_variants_clean(fixed_junior_math_paper, layout, spacing, kind):
    rev, pdf_bytes = preview_render.document(fixed_junior_math_paper, "STU-1001", kind, layout, spacing=spacing)
    assert rev and len(pdf_bytes) > 1500
    text = _extract_pdf_text(pdf_bytes)
    _assert_clean_rendered_text(text, context=f"jm_{layout}_{spacing}_{kind}")
    if kind in ("student", "sheet"):
        assert "【参考答案与解析】" not in text
        assert "采分点" not in text
    if kind == "student":
        # Verify JM-34 3rd sub-question rendered cleanly with -6 and neighboring questions (10..15) intact
        norm_text = unicodedata.normalize("NFKC", text)
        assert "结合图像直接写出不等式" in norm_text
        assert "B(−6" in norm_text or "B(-6" in norm_text
        assert "x > −6" in norm_text or "x > -6" in norm_text or "x>−6" in norm_text or "x>-6" in norm_text
        for qn in ("10.", "11.", "12.", "13.", "14.", "15."):
            assert qn in norm_text
    if kind == "key":
        assert "【参考答案与解析】" in text and "采分点" in text


def test_junior_math_word_student_and_key_omml_clean(fixed_junior_math_paper):
    for show_key in (False, True):
        docx_bytes = omr.word(fixed_junior_math_paper, "STU-1001", show_key=show_key, layout="a4_double", spacing="writing")
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
            xml = zf.read("word/document.xml").decode("utf-8")
        assert "<m:oMath" in xml
        assert "{x2}" not in xml and "$x>x2$" not in xml and "¿" not in xml and "$" not in xml
        if not show_key:
            assert "【解析】" not in xml and "采分点" not in xml
        else:
            assert "【解析】" in xml and "采分点" in xml


def _parse_teacher_key_questions(text: str) -> list[tuple[int, int, int]]:
    """Return [(qno, declared_pts, sum_of_rubric_pts)] from rendered teacher key PDF text."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    q_re = re.compile(r"^(\d+)\.\s*(?:\[(?:基础|中档|压轴)\]\s*)?（(\d+)\s*分）")
    r_pts_re = re.compile(r"（(\d+)\s*分）")
    records: list[tuple[int, int, int]] = []
    cur_q: int | None = None
    cur_pts: int = 0
    cur_rsum: int = 0
    in_rubric_buf: list[str] | None = None

    def flush_rubric():
        nonlocal cur_rsum, in_rubric_buf
        if in_rubric_buf is not None:
            joined = " ".join(in_rubric_buf)
            matches = r_pts_re.findall(joined)
            if matches:
                cur_rsum += int(matches[-1])
            in_rubric_buf = None

    for ln in lines:
        mq = q_re.match(ln)
        if mq:
            flush_rubric()
            if cur_q is not None:
                records.append((cur_q, cur_pts, cur_rsum))
            cur_q = int(mq.group(1))
            cur_pts = int(mq.group(2))
            cur_rsum = 0
            continue
        if cur_q is None:
            continue
        if ln.startswith("· 采分点：") or ln.startswith("·采分点："):
            flush_rubric()
            in_rubric_buf = [ln]
        elif in_rubric_buf is not None:
            # Skip page headers/footers wrapped between rubric fragments
            if ln.startswith(("A4 ·", "A3 ·", "第 ", "一、", "二、", "三、", "四、")):
                flush_rubric()
            else:
                in_rubric_buf.append(ln)
    flush_rubric()
    if cur_q is not None:
        records.append((cur_q, cur_pts, cur_rsum))
    return records


STANDARD_8_BLUEPRINTS = [
    ("junior", "math", "zhongkao_math_std"),
    ("junior", "physics", "zhongkao_physics_std"),
    ("junior", "chemistry", "zhongkao_chemistry_std"),
    ("junior", "biology", "zhongkao_biology_std"),
    ("senior", "math", "gaokao_math_19"),
    ("senior", "physics", "gaokao_physics_std"),
    ("senior", "chemistry", "gaokao_chemistry_std"),
    ("senior", "biology", "gaokao_biology_std"),
]


def test_all_8_standard_blueprints_teacher_key_rubrics_and_answer_separation(client, school):
    teacher, _, _, _ = school
    _, _, t_hdr = _setup_teacher_headers(client, teacher)
    total_questions_checked = 0

    for stage, subject, bp_id in STANDARD_8_BLUEPRINTS:
        r = client.post(
            f"{API}/paper-drafts",
            headers=t_hdr,
            json={"stage": stage, "subject": subject, "blueprint": bp_id},
        )
        assert r.status_code == 200, (bp_id, r.text)
        draft = r.json()
        did = draft["id"]
        items = draft["items"]

        stu_pdf = client.get(f"{API}/paper-drafts/{did}/pdf/student?layout=a4_single&spacing=writing", headers=t_hdr)
        key_pdf = client.get(f"{API}/paper-drafts/{did}/pdf/key?layout=a4_single&spacing=writing", headers=t_hdr)
        sht_pdf = client.get(f"{API}/paper-drafts/{did}/pdf/sheet?layout=a4_single&spacing=writing", headers=t_hdr)
        assert stu_pdf.status_code == 200, (bp_id, stu_pdf.text)
        assert key_pdf.status_code == 200, (bp_id, key_pdf.text)
        assert sht_pdf.status_code == 200, (bp_id, sht_pdf.text)

        stu_txt = _extract_pdf_text(stu_pdf.content)
        key_txt = _extract_pdf_text(key_pdf.content)
        sht_txt = _extract_pdf_text(sht_pdf.content)

        _assert_clean_rendered_text(stu_txt, context=f"{bp_id}_student")
        _assert_clean_rendered_text(key_txt, context=f"{bp_id}_key")
        _assert_clean_rendered_text(sht_txt, context=f"{bp_id}_sheet")

        assert "【参考答案与解析】" not in stu_txt and "采分点" not in stu_txt
        assert "【参考答案与解析】" not in sht_txt and "采分点" not in sht_txt

        parsed = _parse_teacher_key_questions(key_txt)
        assert len(parsed) == len(items), f"{bp_id}: parsed {len(parsed)} != {len(items)}"
        assert [q for q, _, _ in parsed] == list(range(1, len(items) + 1)), f"{bp_id}: non-sequential qnos"
        for qno, declared_pts, rubric_sum in parsed:
            assert rubric_sum == declared_pts, (
                f"{bp_id} Q{qno}: rubric sum {rubric_sum} != declared {declared_pts}"
            )
        total_questions_checked += len(parsed)

    assert total_questions_checked >= 130
