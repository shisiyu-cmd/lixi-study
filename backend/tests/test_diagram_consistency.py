"""Regression checks ensuring generated SVG diagrams are valid XML with matching visible labels and geometry."""

import re
import xml.etree.ElementTree as ET

import pytest

from app.services.diagrams import build_question_figure

SVG_NS = "{http://www.w3.org/2000/svg}"


def _visible_texts(root: ET.Element) -> list[str]:
    out: list[str] = []
    for el in root.iter():
        if el.tag == f"{SVG_NS}text" or el.tag == "text":
            txt = "".join(el.itertext()).strip()
            if txt:
                out.append(txt)
    return out


CASES = [
    (
        "SP-01",
        "一质点做匀变速直线运动，初速度 v_0 = 2 m/s，加速度 a = 3 m/s^2，求 t = 4 s 时的速度与 v-t 图像面积。",
        ["v", "t"],
        [],
        {"line"},
    ),
    (
        "SP-02",
        "质量为 m = 2 kg 的物块置于倾角 θ = 30° 的斜面上处于静止状态，求斜面支持力与摩擦力。",
        ["30°"],
        [],
        {"polygon", "line"},
    ),
    (
        "SP-04",
        "一物体从高处以初速度 v_0 = 10 m/s 水平抛出，重力加速度 g = 10 m/s^2，求平抛轨迹。",
        ["v₀=10 m/s", "高度 h"],
        ["h=0"],
        {"path", "rect"},
    ),
    (
        "SP-04",
        "从倾角 37° 的斜面顶端以 v_0 = 8 m/s 水平抛出一小球，小球恰好落在斜面上。",
        ["37°", "v₀=8 m/s", "落点 P"],
        ["h=0", "高度 h"],
        {"polygon", "path"},
    ),
    (
        "SP-10",
        "电源电动势 E = 6 V，内阻 r = 1 Ω，外接定值电阻 R_1 = 2 Ω 与滑动变阻器串联，求电流。",
        ["6"],
        [],
        {"line", "rect"},
    ),
    (
        "SM-33",
        "已知抛物线 y^2 = 4x 的焦点为 F，过 F 的直线交抛物线于 A、B 两点。",
        ["F"],
        [],
        {"path", "line"},
    ),
    (
        "SM-15",
        "椭圆方程 x^2/25 + y^2/9 = 1，焦点 F_1、F_2。",
        ["F"],
        [],
        {"ellipse", "line"},
    ),
    (
        "SC-08",
        "原电池装置中锌电极为负极，铜电极为正极，含离子交换膜。",
        ["负极", "正极"],
        [],
        {"rect", "line"},
    ),
    (
        "SB-03",
        "研究植物光合作用强度与光照强度关系曲线图。",
        ["光照"],
        [],
        {"path", "line"},
    ),
]

NEGATIVE_CASES = [
    ("SP-02", "下列说法正确的是：静摩擦力一定大于滑动摩擦力。"),
    ("SM-15", "双曲线方程 x^2/16 - y^2/9 = 1，求渐近线方程。"),
    ("JP-03", "质量为 2 kg 的木箱在水平推力 10 N 作用下匀速运动，求滑动摩擦力。"),
]


@pytest.mark.parametrize("code,stem,expected_texts,forbidden_texts,expected_shapes", CASES)
def test_svg_well_formed_visible_labels_and_geometry(code, stem, expected_texts, forbidden_texts, expected_shapes):
    res = build_question_figure(code, stem)
    assert res is not None, f"Expected figure for {code}"
    svg, caption = res
    assert isinstance(caption, str) and caption.strip()
    assert not re.search(r"\b(NaN|Infinity|-Infinity|None)\b", svg), f"Invalid value in SVG for {code}"
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    vb = root.attrib.get("viewBox", "").split()
    assert len(vb) == 4 and float(vb[2]) > 0 and float(vb[3]) > 0

    visible = " | ".join(_visible_texts(root))
    for tok in expected_texts:
        assert tok in visible, f"Expected visible SVG <text> token {tok!r} in {visible!r} for {code}"
    for bad in forbidden_texts:
        assert bad not in visible and bad not in caption, f"Forbidden token {bad!r} appeared in {visible!r} / {caption!r}"

    tags = {el.tag.replace(SVG_NS, "") for el in root.iter()}
    for shape in expected_shapes:
        assert shape in tags, f"Expected geometry element <{shape}> in SVG for {code}, got {tags}"


@pytest.mark.parametrize("code,stem", NEGATIVE_CASES)
def test_unrelated_or_concept_stem_gets_no_figure(code, stem):
    assert build_question_figure(code, stem) is None
