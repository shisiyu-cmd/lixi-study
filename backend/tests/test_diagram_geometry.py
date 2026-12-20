"""Geometric fidelity & strict stem-to-figure matching regression tests for diagrams.py."""

from __future__ import annotations

import math
import re
from xml.etree import ElementTree as ET

from app.services.diagrams import FIGURE_TYPES, build_question_figure, resolve_figure_spec


def test_conceptual_and_unrelated_questions_never_get_auto_figures():
    cases = [
        ("SM-14", "下列关于直线与圆的位置关系的说法中，正确的有（　　）"),
        ("SM-15", "求双曲线 $\\dfrac{x^2}{9}-\\dfrac{y^2}{16}=1$ 的离心率。"),
        ("SM-31", "下列关于椭圆的说法中，正确的有（　　）"),
        ("SM-30", "圆 $x^2+y^2=4$ 与圆 $(x-1)^2+y^2=1$ 的公切线条数是多少？"),
        ("SP-05", "关于圆周运动，下列说法正确的有（　　）"),
        ("JM-14", "同一时刻，一根高 9 m 的竹竿影长为 6 m，某旗杆的影长为 18 m，求旗杆的高度。"),
        ("JP-11", "某用电器两端电压 $U=6\\text{ V}$，通过电流 $I=0.5\\text{ A}$，求它的电功率。"),
        ("JC-04", "实验室需将 40 g 溶质质量分数为 20% 的氯化钠溶液稀释为 10% 的稀溶液，求加水量。"),
    ]
    for code, stem in cases:
        assert resolve_figure_spec(code, stem) is None, f"{code} 不应误配图: {stem}"
        assert build_question_figure(code, stem) is None


def test_circle_line_chord_endpoints_lie_strictly_on_circumference_and_unicode_r():
    svg, cap = build_question_figure("SM-14", "求圆 $x^2+y^2=25$ 的圆心到直线 $3x+4y-15=0$ 的距离。")
    m_c = re.search(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="#f8fafc"', svg)
    assert m_c
    cx, cy, R = map(float, m_c.groups())
    m_ch = re.search(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#be123c" stroke-width="3"', svg)
    assert m_ch
    x1, y1, x2, y2 = map(float, m_ch.groups())
    assert abs(math.hypot(x1 - cx, y1 - cy) - R) < 0.6
    assert abs(math.hypot(x2 - cx, y2 - cy) - R) < 0.6
    assert "r=5" in cap and "d=3" in cap

    # Unicode x²+y²=16 must parse r=4 cleanly (not fallback r=5)
    _, cap_u = build_question_figure("SM-14", "圆 C 的方程为 x²+y²=16，圆心到直线 l 的距离为 2。")
    assert "r=4" in cap_u and "d=2" in cap_u


def test_parabola_conic_point_P_in_bounds_and_equidistant_from_focus_and_directrix():
    svg, cap = build_question_figure(None, "", figure_spec={"type": "parabola_conic", "params": {"four_p": 8}, "strict_match": True})
    assert "F(2,0)" in cap
    # Extract P->F line (blue) and P->H line (red)
    m_pf = re.search(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#0369a1" stroke-width="1.6"', svg)
    m_ph = re.search(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#be123c" stroke-width="1.6"', svg)
    assert m_pf and m_ph
    px, py, fx, fy = map(float, m_pf.groups())
    px2, py2, hx, hy = map(float, m_ph.groups())
    assert 0 < px < 340 and 0 < py < 190
    assert abs(px - px2) < 0.2 and abs(py - py2) < 0.2
    dist_pf = math.hypot(px - fx, py - fy)
    dist_ph = math.hypot(px - hx, py - hy)
    assert abs(dist_pf - dist_ph) < 1.0


def test_incline_block_rotation_matches_exact_triangle_angle():
    for deg in (30, 37, 45, 53):
        svg, _ = build_question_figure(None, "", figure_spec={"type": "force_incline", "params": {"angle": deg, "mass": 2}, "strict_match": True})
        m_poly = re.search(r'<polygon points="([\d.]+),([\d.]+) ([\d.]+),([\d.]+) ([\d.]+),([\d.]+)"', svg)
        m_rot = re.search(r'rotate\((-?[\d.]+)\)', svg)
        assert m_poly and m_rot
        x0, y0, x1, y1, x2, y2 = map(float, m_poly.groups())
        slope_deg = math.degrees(math.atan2(y0 - y2, x1 - x0))
        block_deg = -float(m_rot.group(1))
        assert abs(slope_deg - deg) < 0.5
        assert abs(block_deg - slope_deg) < 0.2


def test_circuit_parabola_and_projectile_match_stem_semantics():
    # Parallel junior circuit must not show high-school (E, r)
    svg_par, cap_par = build_question_figure("JP-09", "电阻 $R_1=6\\ \\Omega$ 与 $R_2=12\\ \\Omega$ 并联接在 $U=12\\text{ V}$ 的电源两端。")
    assert "并联" in cap_par and "R₁=6Ω" in svg_par and "R₂=12Ω" in svg_par and "E，" not in svg_par

    # Parabola opening direction
    _, cap_up = build_question_figure("JM-09", "求二次函数 $y=x^2-2x+2$ 的最小值。")
    _, cap_dn = build_question_figure("JM-09", "求二次函数 $y=-x^2+6x+1$ 的最大值。")
    assert "开口向上" in cap_up and "开口向下" in cap_dn

    # Projectile parses v0=10 even when h=20 comes first in stem
    svg_proj, cap_proj = build_question_figure("SP-04", "从高 $h=20\\text{ m}$ 处以初速度 $v_0=10\\text{ m/s}$ 水平抛出小球。")
    assert "v₀=10" in svg_proj and "h=20" in svg_proj and "v₀=10" in cap_proj


def test_all_registered_figure_types_produce_valid_xml_without_nan():
    for ftype in sorted(FIGURE_TYPES):
        res = build_question_figure("SP-01", "", figure_spec={"type": ftype, "params": {}, "strict_match": True})
        assert res is not None, f"{ftype} returned None"
        svg, cap = res
        assert "NaN" not in svg and "inf" not in svg.lower()
        ET.fromstring(svg)
        assert cap
