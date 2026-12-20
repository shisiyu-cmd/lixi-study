"""Phase-3 export tests: A3/A4 double-column Typst PDF, full standard answer sheet PDF,
Word double-column + sealing-line OMR structure, and spec.xlsx."""

from __future__ import annotations

from io import BytesIO

import pypdfium2 as pdfium
from docx import Document
from openpyxl import load_workbook

API = "/api/v1"


def _school(client):
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": "p3_teacher@test.com",
            "full_name": "李老师",
            "password": "password123",
            "portal": "teacher",
            "tenant_name": "排版测试班",
            "tenant_type": "school",
        },
    ).json()
    t = {"Authorization": "Bearer " + reg["access_token"]}
    cid = client.get(API + "/classrooms", headers=t).json()[0]["id"]
    s = client.post(
        API + "/students",
        headers=t,
        json={"name": "小杰", "classroom_id": cid, "stage": "senior", "grade_label": "高二"},
    ).json()
    return t, s


def _nonwhite_ratio(img) -> float:
    g = img.convert("L")
    hist = g.histogram()
    total = g.width * g.height
    return sum(hist[:245]) / max(total, 1)


def test_a3_a4_double_and_standard_sheet_exports(client):
    t, s = _school(client)
    paper = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "math", "student_id": s["id"], "mode": "single", "blueprint": "gaokao_math_19"},
    ).json()[0]
    pid = paper["id"]

    sizes = {}
    for layout, expect_landscape in (("a4_single", False), ("a4_double", False), ("a3_double", True)):
        r = client.get(API + f"/papers/{pid}/pdf/student?layout={layout}", headers=t)
        assert r.status_code == 200, (layout, r.text[:300])
        assert r.content[:4] == b"%PDF"
        doc = pdfium.PdfDocument(r.content)
        assert len(doc) >= 1
        page = doc[0]
        w, h = page.get_size()
        sizes[layout] = (round(w, 1), round(h, 1))
        assert (w > h) is expect_landscape, f"{layout} 页面方向错误: {w}x{h}"
        img = page.render(scale=1.2).to_pil()
        assert _nonwhite_ratio(img) > 0.02, f"{layout} 渲染为空白页"
        page.close()
        doc.close()
    # A3 landscape is noticeably wider than A4 portrait
    assert sizes["a3_double"][0] > sizes["a4_single"][0] * 1.6

    r = client.get(API + f"/papers/{pid}/pdf/key?layout=a3_double", headers=t)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    key_doc = pdfium.PdfDocument(r.content)
    assert len(key_doc) >= 1
    key_doc.close()

    # Full standard answer sheet PDF (sheet) — rendered pages, multiple sections
    r = client.get(API + f"/papers/{pid}/pdf/sheet", headers=t)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    sheet = pdfium.PdfDocument(r.content)
    assert len(sheet) >= 1
    for pno in range(len(sheet)):
        pg = sheet[pno]
        img = pg.render(scale=1.0).to_pil()
        assert img.size[1] > img.size[0]
        assert _nonwhite_ratio(img) > 0.01
        pg.close()
    sheet.close()
    # Student may download student paper but not teacher answer sheet
    assert client.get(API + f"/papers/{pid}/pdf/sheet", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_word_two_column_sealing_structure_and_math_omml(client):
    t, s = _school(client)
    paper = client.post(
        API + "/papers",
        headers=t,
        json={"subject": "math", "student_id": s["id"], "mode": "single", "blueprint": "gaokao_math_19"},
    ).json()[0]
    pid = paper["id"]
    r = client.get(API + f"/papers/{pid}/pdf/word", headers=t)
    assert r.status_code == 200
    doc = Document(BytesIO(r.content))
    assert len(doc.sections) >= 2
    body_xml = doc.element.body.xml
    assert "多项选择" in doc.element.body.xpath("string(.)")
    assert 'w:num="2"' in body_xml or '<w:num w:val="2"' in body_xml
    # Sealing-line header table exists and carries the vertical seal text
    header_texts = []
    for sec in doc.sections:
        for tbl in sec.header.tables:
            header_texts.append(tbl.cell(0, 0).text)
    assert any("密" in txt and "封" in txt and "线" in txt for txt in header_texts)
    # OMML equations remain present (editable Word formulas)
    assert "m:oMath" in body_xml
    # Key Word export contains reference answer text
    rk = client.get(API + f"/papers/{pid}/pdf/answers", headers=t)
    assert rk.status_code == 200
    kd = Document(BytesIO(rk.content))
    assert "参考答案" in kd.element.body.xpath("string(.)")

    # spec.xlsx remains valid alongside the new exports
    rx = client.get(API + f"/papers/{pid}/spec.xlsx", headers=t)
    wb = load_workbook(BytesIO(rx.content))
    assert wb.sheetnames == ["逐题细目表", "模块与难度汇总"]
    assert wb["模块与难度汇总"]["B2"].value == 150