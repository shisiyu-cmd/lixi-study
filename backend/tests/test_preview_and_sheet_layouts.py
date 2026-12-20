from contextlib import closing
from io import BytesIO
from zipfile import ZipFile

import pypdfium2 as pdfium
import pytest
from PIL import Image
from test_learning import school as school  # noqa: PLC0414 - pytest fixture re-export
from test_paper_drafts import DRAFTS, PAYLOAD, register

from app.services.answer_sheet import calc_essay_box_mm


def check_pdf(data, width):
    with closing(pdfium.PdfDocument(data)) as doc:
        for n in range(len(doc)):
            assert [round(v * 25.4 / 72) for v in doc.get_page_size(n)] == [width, 297]
            with closing(doc[n]) as page, closing(page.render(scale=1.2)) as bitmap:
                img = bitmap.to_pil().convert("L")
                assert (
                    min(
                        img.crop(
                            (img.width - 15, 0, img.width, img.height)
                        ).getextrema()
                    )
                    == 255
                )
                assert (
                    img.crop((40, 48, img.width - 40, img.height - 48)).getextrema()[0]
                    < 90
                )
        return len(doc)


@pytest.mark.parametrize(
    "layout,width", [("a3_double", 420), ("a4_single", 210), ("a4_double", 210)]
)
def test_draft_matching_exports_and_proofs(client, layout, width):
    teacher, _ = register(client, "printing")
    res = client.post(
        DRAFTS,
        headers=teacher,
        json={
            "subject": "physics",
            "stage": "senior",
            "blueprint": "gaokao_physics_std",
        },
    )
    root = DRAFTS + "/" + str(res.json()["id"])
    zipdata = client.get(root + "/pdf/zip?layout=" + layout, headers=teacher).content
    with ZipFile(BytesIO(zipdata)) as z:
        assert len(z.namelist()) == 3
        for kind in ["student", "sheet", "key"]:
            name = next(n for n in z.namelist() if "-" + kind in n)
            data = z.read(name)
            assert (
                data
                == client.get(
                    root + "/pdf/" + kind + "?layout=" + layout, headers=teacher
                ).content
            )
            count = check_pdf(data, width)
            params = {"layout": layout, "kind": kind}
            meta = client.get(
                root + "/preview-meta", params=params, headers=teacher
            ).json()
            assert (meta["width_mm"], meta["height_mm"]) == (width, 297)
            assert (
                meta["page_count"] == count and meta["sheet_count"] == (count + 1) // 2
            )
            assert meta["pages"][0]["sub_pages"] == ([1, 2] if width == 420 else [1])
            assert meta["pages"][-1]["side"] == ("front" if count % 2 else "back")
            params.update(scale=0.5, revision=meta["revision"])
            png = client.get(
                root + "/preview-pages/1.png", params=params, headers=teacher
            )
            with Image.open(BytesIO(png.content)) as img:
                assert img.format == "PNG" and (img.width > img.height) == (
                    width == 420
                )
            assert (
                client.get(
                    root + f"/preview-pages/{count + 1}.png",
                    params=params,
                    headers=teacher,
                ).status_code
                == 404
            )


def test_revision_and_draft_scope(client):
    teacher, _ = register(client, "editor")
    other, _ = register(client, "other")
    draft = client.post(DRAFTS, json=PAYLOAD, headers=teacher).json()
    path = DRAFTS + "/" + str(draft["id"])
    old = client.get(path + "/preview-meta", headers=teacher).json()
    png = path + "/preview-pages/1.png"
    assert client.get(png, headers=other).status_code == 404
    assert client.get(png, headers=teacher, params={"scale": 3}).status_code == 422
    original_png = client.get(png, headers=teacher).content
    assert client.put(
        path + "/items", headers=teacher, json={"points": {"0": 7}}
    ).is_success
    new = client.get(path + "/preview-meta", headers=teacher).json()
    assert old["revision"] != new["revision"]
    assert client.get(png, headers=teacher).content != original_png
    assert (
        client.get(
            png, headers=teacher, params={"revision": old["revision"]}
        ).status_code
        == 409
    )


def test_preview_access_after_cache_warmup(client, school):
    teacher, st, student, parent = school
    res = client.post(
        "/api/v1/papers",
        headers=teacher,
        json={
            "subject": "math",
            "student_id": st["id"],
            "mode": "single",
            "blueprint": "gaokao_math_19",
        },
    )
    root = "/api/v1/papers/" + str(res.json()[0]["id"])
    with ZipFile(
        BytesIO(client.get(root + "/pdf/zip?layout=a3_double", headers=teacher).content)
    ) as z:
        assert any("sheet-a3_double.pdf" in name for name in z.namelist())
        for name in z.namelist():
            check_pdf(z.read(name), 420)
    a4 = client.get(root + "/pdf/sheet?layout=a4_single", headers=teacher).content
    assert check_pdf(a4, 210) >= 4
    for role in (student, parent):
        assert client.get(root + "/pdf/sheet", headers=role).status_code == 403
    for endpoint in ["/preview-meta", "/preview-pages/1.png"]:
        path = root + endpoint + "?layout=a3_double"
        assert client.get(path).status_code == 401
        for role in (student, parent):
            assert client.get(path, headers=role).is_success
            for kind in ("key", "sheet"):
                assert (
                    client.get(path + "&kind=" + kind, headers=role).status_code == 403
                )


def test_box_space():
    parts = [{}] * 3
    assert calc_essay_box_mm({"points": 6}) == 85
    assert calc_essay_box_mm({"points": 10, "sub_questions": parts}) == 177
    assert (
        calc_essay_box_mm({"points": 16, "sub_questions": parts, "figure_svg": "svg"})
        == 239
    )
    assert calc_essay_box_mm({"points": 16, "sub_questions": parts * 2}) == 243
    assert calc_essay_box_mm({"points": 16, "sub_questions": parts * 3}) == 246


def test_ellipse_caption_does_not_give_away_eccentricity():
    from app.services.diagrams import _fig_ellipse_conic
    from app.services.omr import printable_item

    stem = "椭圆的长半轴长为 7，半焦距为 2，求椭圆的离心率"
    svg, caption = _fig_ellipse_conic(stem)
    assert (
        "0.29"
        not in svg
        + printable_item({"stem": stem, "figure_caption": caption})["figure_caption"]
    )
    old = {
        "stem": stem,
        "figure_caption": "图：椭圆定义与焦点弦模型示意图（a=7，c=2，离心率 e=0.29）",
    }
    assert "0.29" not in printable_item(old)["figure_caption"]
    assert "0.29" in old["figure_caption"]


def test_real_blank_labels_and_large_questions():
    from app.services.answer_sheet import _fill_rows

    single = "".join(_fill_rows([(1, {"kind": "number", "points": 4})]))
    assert "(1)" not in single and "(2)" not in single and "short-pair" in single
    exp = {
        "question_kind": "experiment",
        "sub_questions": [
            {"prompt": "写出公式", "kind": "formula", "points": 2},
            {"prompt": "画图", "points": 3},
            {"prompt": "解释原因", "points": 3},
        ],
    }
    rows = "".join(_fill_rows([(12, exp)]))
    for label in ('#"(1)"', '#"(2)"', '#"(3)"', "作图区"):
        assert rows.count(label) == 1
    assert "(4)" not in rows
    for pts in (15, 16, 17):
        assert calc_essay_box_mm({"points": pts}) >= 195


def test_multi_digit_exponents_on_old_and_new_papers():
    from app.services.omr import printable_item
    from app.services.variants import BANK

    old = {"code": "SM-04", "stem": "若 2^x = 2^21 × 2^16，求 x？"}
    expected = r"若 $2^x = 2^{21} \times 2^{16}$，求 $x$？"
    assert printable_item(old)["stem"] == expected
    assert BANK["SM-04"][2].format(a=21, b=16) + "？" == expected
    assert printable_item({"code": "SM-04", "stem": expected})["stem"] == expected


def test_adaptive_figure_sizing_tiers_and_exports():
    from docx import Document

    from app.services.diagrams import (
        build_question_figure,
        classify_figure_tier,
        figure_width_mm,
        figure_width_pct,
    )
    from app.services.typeset import build_word_docx, compile_exam_typst_pdf

    compact_spec = {"type": "triangle", "params": {}, "strict_match": True}
    standard_spec = {"type": "circuit", "params": {}, "strict_match": True}
    detailed_spec = {
        "type": "vernier_caliper",
        "params": {"main_mm": 21, "vernier_idx": 3},
        "strict_match": True,
    }
    svg_c, cap_c = build_question_figure("JM-12", "直角三角形", figure_spec=compact_spec)
    svg_s, cap_s = build_question_figure("SP-10", "闭合电路", figure_spec=standard_spec)
    svg_d, cap_d = build_question_figure(None, "", figure_spec=detailed_spec)

    svg_ell, cap_ell = build_question_figure("SM-15", "椭圆的长半轴长为 6，半焦距为 3，求椭圆的离心率。")
    svg_cube, cap_cube = build_question_figure("SM-12", "在棱长为 2 的正方体 ABCD-A1B1C1D1 中，求点 B 到平面 AB1C 的距离的平方。")

    assert classify_figure_tier(compact_spec, svg_c, cap_c) == "compact"
    assert classify_figure_tier({"type": "ellipse_conic"}, svg_ell, cap_ell) == "compact"
    assert classify_figure_tier({"type": "solid_coords"}, svg_cube, cap_cube) == "compact"
    assert classify_figure_tier(None, svg_ell, "图：椭圆与焦点示意图") == "compact"
    assert classify_figure_tier(None, svg_cube, cap_cube) == "compact"
    assert classify_figure_tier(standard_spec, svg_s, cap_s) == "standard"
    assert classify_figure_tier(detailed_spec, svg_d, cap_d) == "detailed"
    # Fallback without figure_spec still recognizes dense instrument vs simple sketch
    assert classify_figure_tier(None, svg_d, cap_d) == "detailed"
    assert classify_figure_tier(None, svg_c, cap_c) == "compact"
    # Explicit override respected
    assert classify_figure_tier({"type": "triangle", "size": "detailed"}, svg_c, cap_c) == "detailed"

    # Tall / square SVGs are height-capped narrower than wide SVGs of the same tier
    tall_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"></svg>'
    wide_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 340 190"></svg>'
    assert figure_width_pct("compact", "a4_single", tall_svg) < figure_width_pct("compact", "a4_single", wide_svg)
    assert figure_width_mm("compact", 165.5, "a4_single", tall_svg) < figure_width_mm("compact", 165.5, "a4_single", wide_svg)

    # Percentages & mm strictly increase compact < standard < detailed on all layouts
    for layout in ("a4_single", "a4_double", "a3_double"):
        p_c, p_s, p_d = (
            figure_width_pct("compact", layout),
            figure_width_pct("standard", layout),
            figure_width_pct("detailed", layout),
        )
        assert p_c < p_s < p_d, (layout, p_c, p_s, p_d)
        col_mm = 78.0 if layout == "a4_double" else 172.0
        m_c, m_s, m_d = (
            figure_width_mm("compact", col_mm, layout),
            figure_width_mm("standard", col_mm, layout),
            figure_width_mm("detailed", col_mm, layout),
        )
        assert m_c < m_s < m_d <= col_mm, (layout, m_c, m_s, m_d)

    # Real Word (.docx) inline image widths strictly reflect compact < standard < detailed
    items = [
        {
            "stem": "简单三角形示意",
            "points": 5,
            "choices": ["1", "2", "3", "4"],
            "key": "A",
            "figure_spec": compact_spec,
            "figure_svg": svg_c,
            "figure_caption": cap_c,
        },
        {
            "stem": "标准电路示意",
            "points": 5,
            "choices": ["1", "2", "3", "4"],
            "key": "B",
            "figure_spec": standard_spec,
            "figure_svg": svg_s,
            "figure_caption": cap_s,
        },
        {
            "stem": "游标卡尺精细读数",
            "points": 6,
            "choices": [],
            "key": "21.30",
            "figure_spec": detailed_spec,
            "figure_svg": svg_d,
            "figure_caption": cap_d,
        },
    ]
    docx_bytes = build_word_docx("自适应配图测试", "副标题", items, lambda it: "解析", layout="a4_single")
    doc = Document(BytesIO(docx_bytes))
    widths_mm = [round(sh.width / 36000, 1) for sh in doc.inline_shapes]
    assert len(widths_mm) == 3
    assert widths_mm[0] < widths_mm[1] < widths_mm[2], widths_mm
    assert widths_mm[0] <= 48.0 and widths_mm[2] >= 84.0, widths_mm

    # Real Typst PDF compiles cleanly and compact figure occupies noticeably less width than detailed figure
    def _ink_span_px(svg_markup: str, tier: str) -> int:
        pdf_bytes = compile_exam_typst_pdf(
            "配图比例测试",
            "副标题",
            [{"lines": [{"text": "1. 测试题目"}, {"svg": svg_markup, "figure_tier": tier}]}],
            layout="a4_single",
        )
        with closing(pdfium.PdfDocument(pdf_bytes)) as pd, closing(pd[0]) as pg, closing(
            pg.render(scale=1.5)
        ) as bm:
            img = bm.to_pil().convert("L")
            # Sample band below header and question-1 text line (compact figures finish above 34% height)
            band = img.crop((int(img.width * 0.14), int(img.height * 0.27), int(img.width * 0.90), int(img.height * 0.65)))
            bbox = band.point(lambda p: 0 if p > 240 else 255).getbbox()
            assert bbox is not None
            return bbox[2] - bbox[0]

    span_c = _ink_span_px(svg_c, "compact")
    span_d = _ink_span_px(svg_d, "detailed")
    assert span_d > span_c * 1.45, f"expected detailed figure ({span_d}px) >> compact ({span_c}px)"
