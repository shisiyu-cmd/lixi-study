"""
Parametric Scientific SVG Diagram Engine for Zhongkao & Gaokao STEM (Math / Physics / Chemistry / Biology).
Generates crisp, print-ready technical diagrams (matching Chinese exam aesthetics) computed with exact
analytical geometry and strict stem-to-figure matching so diagrams are never distorted or mismatched.
"""

from __future__ import annotations

import html
import math
import re
from typing import Any, Literal


from app.services.diagrams_svg import (
    _esc,
    _extract_nums,
    _fmt_num,
    _fmt_rad,
    _num_from,
    _opt_num_from,
    _svg_wrap,
)


# ==================== Physics Diagrams ====================


def _extract_vt_kinematics(stem: str) -> tuple[str | None, str | None, str | None]:
    """Extract v0 (m/s), a (m/s^2), and t (s) strictly with explicit units/labels; never confuse widths/distances."""
    s = str(stem or "")
    v0_m = re.search(
        r"(?:初速度|速度|v_0|v₀)[^，。；\n]{0,12}?\$?\s*(\d+(?:\.\d+)?)\s*(?:\\text\{\s*m/s\s*\}|m/s|m·s\^?-?1|m\\cdot s\^?\{?-1\}?)",
        s,
    )
    if not v0_m:
        v0_m = re.search(
            r"(?:以|为)\s*\$?\s*(\d+(?:\.\d+)?)\s*(?:\\text\{\s*m/s\s*\}|m/s|m·s\^?-?1)",
            s,
        )
    a_m = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:\\text\{\s*m/s\^?2\s*\}|m/s\^?2|m/s²|m·s\^?-?2|m\\cdot s\^?\{?-2\}?)",
        s,
    )
    t_m = re.search(
        r"(?:经过|加速|减速|刹车|运动|历时|用时|时间(?:为|是)?)\s*\$?\s*(\d+(?:\.\d+)?)\s*(?:\\text\{\s*s\s*\}|s(?![a-zA-Z0-9^²/·]))",
        s,
    )
    if not t_m:
        t_m = re.search(
            r"(?<!t_1=)(?<!t_2=)(?<!m/)(?<!\d)(\d+(?:\.\d+)?)\s*(?:\\text\{\s*s\s*\}|s(?![a-zA-Z0-9^²/·]))\s*(?:后|内|时|末)",
            s,
        )
    return (
        v0_m.group(1) if v0_m else None,
        a_m.group(1) if a_m else None,
        t_m.group(1) if t_m else None,
    )


def _fig_vt_graph(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    stem_clean = (stem or "").strip()
    # Never fabricate a v-t chart from photogate / air-track / ticker-tape lab measurements
    if stem_clean and not params and any(k in stem_clean for k in ("光电门", "遮光条", "气垫导轨", "纸带", "打点计时器")):
        raise ValueError("Photogate / tape lab prompt does not match v-t graph")
    is_decel = params.get("mode") == "decel" or any(k in stem_clean for k in ("刹车", "减速", "制动", "停下"))
    ex_v0, ex_a, ex_t = _extract_vt_kinematics(stem_clean) if stem_clean else (None, None, None)
    if stem_clean and not params and ex_v0 is None and ex_a is None and not any(
        k in stem_clean for k in ("v-t", "v–t", "v—t", "速度-时间", "速度随时间")
    ):
        raise ValueError("Insufficient explicit unit-validated kinematic parameters for v-t graph")
    v0_s = str(params.get("v0", ex_v0 if ex_v0 is not None else "v₀"))
    a_s = str(params.get("a", ex_a if ex_a is not None else "a"))
    t_s = str(params.get("t", params.get("t_code", ex_t if ex_t is not None else "t")))

    if params.get("mode") == "accelerate_brake":
        # The original trip has no cruising phase. Only label givens, since
        # both the peak speed and the distance are asked for in the problem.
        a, duration, brake = float(a_s), float(t_s), float(params["brake"])
        if not all(math.isfinite(n) and n > 0 for n in (a, duration, brake)):
            raise ValueError("Invalid movement parameters")
        peak = round(54 + 216 * duration / (duration + a * duration / brake))
        line = (
            f'<path d="M54 154 L{peak} 44 L270 154" stroke="#0f766e" stroke-width="2.4" fill="none"/>'
            f'<line x1="{peak}" y1="44" x2="{peak}" y2="154" stroke="#64748b" stroke-dasharray="4 3"/>'
            f'<text x="{peak}" y="170" text-anchor="middle" font-size="11">{_fmt_num(duration)}</text>'
            '<text x="270" y="170" text-anchor="middle" font-size="11">T</text>'
        )
        cap = "图：小车先加速后刹车的速度变化（前两问）"
    elif is_decel:
        try:
            t_stop = round(float(v0_s) / max(0.1, float(a_s)), 1)
            t_stop_label = f"t₀={_fmt_num(t_stop)}s"
        except Exception:
            t_stop_label = "t₀"
        line = (
            '<polygon points="54,154 54,48 252,154" fill="#ccfbf1" opacity="0.55"/>'
            '<line x1="54" y1="48" x2="252" y2="154" stroke="#0f766e" stroke-width="2.4"/>'
            '<circle cx="54" cy="48" r="3.2" fill="#0f172a"/>'
            '<circle cx="252" cy="154" r="3.2" fill="#0f172a"/>'
            f'<text x="46" y="52" text-anchor="end" font-size="11" fill="#0f172a">v₀={_esc(v0_s)}</text>'
            f'<text x="252" y="170" text-anchor="middle" font-size="11" fill="#0f172a">{_esc(t_stop_label)}</text>'
            f'<text x="158" y="84" font-size="10" fill="#be123c">斜率 = −{_esc(a_s)} m/s²</text>'
            '<text x="116" y="138" font-size="10.5" fill="#0f766e">阴影面积 = 位移 x</text>'
        )
        cap = f"图：匀减速直线运动 v-t 图像（v₀={v0_s} m/s，a={a_s} m/s²）"
    else:
        try:
            v_end = round(float(v0_s) + float(a_s) * float(t_s), 1)
            v_end_label = "v" if "末速度" in (stem or "") else f"v={_fmt_num(v_end)}"
            y_start = round(154 - 110 * float(v0_s) / max(float(v_end), 1.0))
        except Exception:
            v_end_label = "v"
            y_start = 108
        line = (
            f'<polygon points="54,154 54,{y_start} 260,44 260,154" fill="#e0f2fe" opacity="0.6"/>'
            f'<line x1="54" y1="{y_start}" x2="260" y2="44" stroke="#0369a1" stroke-width="2.4"/>'
            '<line x1="260" y1="44" x2="260" y2="154" stroke="#64748b" stroke-width="1.2" stroke-dasharray="4 3"/>'
            '<line x1="54" y1="44" x2="260" y2="44" stroke="#64748b" stroke-width="1.2" stroke-dasharray="4 3"/>'
            f'<text x="46" y="{y_start + 4}" text-anchor="end" font-size="11" fill="#0f172a">{_esc(v0_s)}</text>'
            f'<text x="46" y="48" text-anchor="end" font-size="11" fill="#0f172a">{_esc(v_end_label)}</text>'
            f'<text x="260" y="170" text-anchor="middle" font-size="11" fill="#0f172a">t={_esc(t_s)}s</text>'
        )
        if params.get("read_area"):
            cap = "图：小车的速度随时间变化的图像"
        else:
            line += '<text x="148" y="128" font-size="10.5" fill="#0369a1">梯形面积 = 位移 x</text>'
            cap = f"图：匀加速直线运动 v-t 图像（v₀={v0_s} m/s，a={a_s} m/s²，t={t_s} s）"

    if v0_s == "v₀" or a_s == "a" or (not is_decel and t_s == "t"):
        cap = "图：匀变速直线运动 v-t 示意图（斜率表示加速度，图线与时间轴之间的有向面积表示位移）"
        line = line.replace("v₀=v₀", "v₀").replace("t=ts", "t").replace("−a m/s²", "−a")
    body = (
        '<line x1="54" y1="164" x2="54" y2="20" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<line x1="44" y1="154" x2="310" y2="154" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<text x="60" y="23" text-anchor="start" font-size="10.5" font-style="italic" fill="#0f172a">v/(m·s⁻¹)</text>'
        '<text x="314" y="158" font-size="11" font-style="italic" fill="#0f172a">t/s</text>'
        '<text x="44" y="168" font-size="11" fill="#0f172a">O</text>'
        + line
    )
    return _svg_wrap(body), cap


def _extract_explicit_incline_angle(text: str) -> int | None:
    """Extract an incline angle ONLY when explicitly stated with an angle unit or angle keyword."""
    s = str(text or "")
    m = re.search(
        r"(?:倾角|夹角|角度|θ|α)\s*(?:为|是|=)?\s*\$?\s*(\d{1,2})\s*(?:\^?\\?circ|°|\\degree|度)",
        s,
    )
    if not m:
        m = re.search(r"(?<!\d)(15|30|37|45|53|60)\s*(?:\^?\\?circ|°|\\degree|度)", s)
    if m:
        val = int(m.group(1))
        if 10 <= val <= 75:
            return val
    return None


def _extract_explicit_height_m(text: str) -> float | None:
    """Extract incline height h in meters when explicitly specified in stem."""
    return _opt_num_from(
        text or "",
        [
            r"(?:高(?:度为?)?|斜面高)\s*\$?\s*h\s*=\s*([\d.]+)\s*(?:\\text\{\s*m\s*\}|m|米)",
            r"\bh\s*=\s*([\d.]+)\s*(?:\\text\{\s*m\s*\}|m|米)",
            r"(?:从|由)高\s*\$?\s*([\d.]+)\s*(?:\\text\{\s*m\s*\}|m|米)\s*(?:的)?(?:光滑|粗糙)?斜面",
        ],
    )


def _draw_exact_incline(
    deg: int,
    *,
    mass_label: str = "m",
    angle_label: str | None = None,
    force_label: str = "f / F",
    show_along_force: bool = True,
    horizontal_F: float | None = None,
    height_label: str | None = None,
    B_val: Any = None,
    L_val: Any = None,
) -> str:
    """Draw a geometrically exact inclined plane where the block rotation matches atan2(rise, base)."""
    deg = max(20, min(60, int(deg)))
    rad = math.radians(deg)
    # Fit triangle strictly preserving tan(rad) = rise / base_len inside canvas
    max_base, max_rise = 196.0, 118.0
    if max_base * math.tan(rad) <= max_rise:
        base_len = max_base
        rise = base_len * math.tan(rad)
    else:
        rise = max_rise
        base_len = rise / math.tan(rad)

    x0 = round((340.0 - base_len) / 2.0 - 8.0, 1)
    y0 = 160.0
    x1, y1 = x0 + base_len, y0
    x2, y2 = x1, y0 - rise
    actual_deg = math.degrees(math.atan2(rise, base_len))

    # Block bottom-center sits strictly on hypotenuse at parameter t=0.52
    t = 0.52
    mx = x0 + base_len * t
    my = y0 - rise * t
    # Block center in world coords (normal offset = 12 px perpendicular to slope)
    nx, ny = -math.sin(rad), -math.cos(rad)
    cx = mx + 12.0 * nx
    cy = my + 12.0 * ny

    arc_r = min(38.0, base_len * 0.34)
    ax = x0 + arc_r * math.cos(rad)
    ay = y0 - arc_r * math.sin(rad)
    ang_txt = angle_label or f"{deg}°"
    lbl_x = x0 + arc_r + 8.0
    lbl_y = y0 - 7.0

    # Normal force tip & gravity tip in world coords
    n_len = 46.0
    ntx, nty = cx + n_len * nx, cy + n_len * ny
    mg_end_y = min(176.0, cy + 48.0)

    parts = [
        f'<line x1="24" y1="{y0}" x2="316" y2="{y0}" stroke="#0f172a" stroke-width="2"/>',
        f'<polygon points="{x0:.1f},{y0:.1f} {x1:.1f},{y1:.1f} {x2:.1f},{y2:.1f}" fill="#f8fafc" stroke="#0f172a" stroke-width="1.8"/>',
        # Right angle mark at bottom-right of ramp
        f'<polyline points="{x1 - 10:.1f},{y0:.1f} {x1 - 10:.1f},{y0 - 10:.1f} {x1:.1f},{y0 - 10:.1f}" fill="none" stroke="#94a3b8" stroke-width="1"/>',
        f'<path d="M {x0 + arc_r:.1f},{y0:.1f} A {arc_r:.1f},{arc_r:.1f} 0 0 0 {ax:.1f},{ay:.1f}" fill="none" stroke="#0f172a" stroke-width="1.2"/>',
        f'<text x="{lbl_x:.1f}" y="{lbl_y:.1f}" font-size="11" fill="#0f172a">{_esc(ang_txt)}</text>',
        # Block rotated by EXACT -actual_deg so bottom edge lies flush on hypotenuse
        f'<g transform="translate({mx:.1f},{my:.1f}) rotate({-actual_deg:.2f})">',
        '<rect x="-24" y="-24" width="48" height="24" rx="1.5" fill="#e2e8f0" stroke="#0f172a" stroke-width="1.8"/>',
        f'<text x="0" y="-8" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0f172a">{_esc(mass_label)}</text>',
        "</g>",
        # Normal vector N (drawn in world coordinates so text stays upright!)
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ntx:.1f}" y2="{nty:.1f}" stroke="#0f766e" stroke-width="1.8" marker-end="url(#arr-teal)"/>',
        f'<text x="{ntx - 10:.1f}" y="{max(16.0, nty - 4):.1f}" font-size="11" font-weight="bold" fill="#0f766e">N</text>',
        # Gravity mg vertically down
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx:.1f}" y2="{mg_end_y:.1f}" stroke="#0f172a" stroke-width="1.8" marker-end="url(#arr)"/>',
        f'<text x="{cx + 7:.1f}" y="{mg_end_y - 3:.1f}" font-size="11" fill="#0f172a">mg</text>',
    ]

    if horizontal_F is not None:
        # Horizontal pushing force F pressing toward incline
        fx1 = max(24.0, cx - 64.0)
        fx2 = cx - 22.0
        parts += [
            f'<line x1="{fx1:.1f}" y1="{cy:.1f}" x2="{fx2:.1f}" y2="{cy:.1f}" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>',
            f'<text x="{fx1:.1f}" y="{cy - 8:.1f}" font-size="10.5" font-weight="bold" fill="#be123c">F={_fmt_num(float(horizontal_F))} N</text>',
        ]
    elif show_along_force:
        # Along-slope force f / F (drawn only when friction, pulling force, or B-field current is present)
        ux, uy = math.cos(rad), -math.sin(rad)
        fx2 = cx + 52.0 * ux
        fy2 = cy + 52.0 * uy
        parts += [
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{fx2:.1f}" y2="{fy2:.1f}" stroke="#be123c" stroke-width="1.8" marker-end="url(#arr-rose)"/>',
            f'<text x="{min(308.0, fx2 + 6):.1f}" y="{max(16.0, fy2 - 4):.1f}" font-size="10.5" font-weight="bold" fill="#be123c">{_esc(force_label)}</text>',
        ]

    if height_label:
        hx = min(306.0, x1 + 14.0)
        parts += [
            f'<line x1="{x1:.1f}" y1="{y2:.1f}" x2="{hx + 4:.1f}" y2="{y2:.1f}" stroke="#64748b" stroke-width="1" stroke-dasharray="3,2"/>',
            f'<line x1="{hx:.1f}" y1="{y2 + 2:.1f}" x2="{hx:.1f}" y2="{y0 - 2:.1f}" stroke="#0369a1" stroke-width="1.2" stroke-dasharray="3,2"/>',
            f'<text x="{min(334.0, hx + 6):.1f}" y="{(y2 + y0) / 2 + 4:.1f}" font-size="10" font-weight="bold" fill="#0369a1">{_esc(height_label)}</text>',
        ]

    if B_val is not None:
        bx = min(296.0, x1 + 26.0)
        parts += [
            f'<line x1="{bx:.1f}" y1="126" x2="{bx:.1f}" y2="62" stroke="#0369a1" stroke-width="2" marker-end="url(#arr-blue)"/>',
            f'<text x="{bx:.1f}" y="52" text-anchor="middle" font-size="10.5" fill="#0369a1">B={_esc(str(B_val))} T</text>',
        ]
        if L_val is not None:
            parts.append(f'<text x="170" y="180" text-anchor="middle" font-size="10" fill="#475569">斜面导轨宽 L={_esc(str(L_val))} m</text>')

    return "".join(parts)


def _fig_mechanics_block(stem: str) -> tuple[str, str]:
    text = stem or ""
    if any(k in text for k in ("斜面", "倾角", "θ", "30°", "37°", "45°", "53°")):
        explicit_deg = _extract_explicit_incline_angle(text)
        deg = explicit_deg if explicit_deg is not None else 30
        ang_lbl = f"{explicit_deg}°" if explicit_deg is not None else "θ"
        m_val = _opt_num_from(text, [r"m\s*=\s*([\d.]+)", r"质量为?\s*\$?\s*([\d.]+)"])
        mass_lbl = f"{_fmt_num(m_val)}kg" if m_val is not None else "m"
        h_val = _extract_explicit_height_m(text)
        height_lbl = f"h={_fmt_num(h_val)}m" if h_val is not None else None
        f_horiz = _opt_num_from(text, [r"水平推力[^0-9]*([\d.]+)"])
        is_smooth = "光滑" in text
        has_friction = any(k in text for k in ("粗糙", "摩擦", "μ", "动摩擦"))
        has_pull = any(k in text for k in ("拉力", "牵引力", "外力", "恒力", "沿斜面向上拉", "沿斜面向下推", "推力", "F=", "F ="))
        show_along = (has_friction or has_pull) if is_smooth else True
        if not show_along and not has_friction and not has_pull:
            along_lbl = ""
        elif has_friction and not has_pull:
            along_lbl = "f"
        elif has_pull and not has_friction:
            along_lbl = "F"
        else:
            along_lbl = "f / F"
        body = _draw_exact_incline(
            deg,
            mass_label=mass_lbl,
            angle_label=ang_lbl,
            force_label=along_lbl or "f / F",
            show_along_force=show_along,
            horizontal_F=f_horiz,
            height_label=height_lbl,
        )
        if is_smooth and not show_along:
            extra = f"（h={_fmt_num(h_val)} m）" if h_val is not None else ""
            cap = f"图：{'倾角 ' + ang_lbl + ' ' if explicit_deg is not None else ''}光滑斜面下滑示意图{extra}"
        else:
            cap = f"图：倾角 {ang_lbl} 斜面物块受力分析示意图"
        return _svg_wrap(body), cap

    if any(k in text for k in ("轻绳", "连接体", "相连", "m_1", "m₁")):
        m1 = _opt_num_from(text, [r"m_?1\s*=\s*([\d.]+)"])
        m2 = _opt_num_from(text, [r"m_?2\s*=\s*([\d.]+)"])
        F = _opt_num_from(text, [r"F\s*=\s*([\d.]+)"])
        return _fig_blocks_connected(text, {
            **({"m1": f"{_fmt_num(m1)} kg"} if m1 is not None else {}),
            **({"m2": f"{_fmt_num(m2)} kg"} if m2 is not None else {}),
            **({"F": _fmt_num(F)} if F is not None else {}),
        })

    if any(k in text for k in ("木板", "板块", "叠放", "滑块在长木板")):
        body = (
            '<line x1="28" y1="146" x2="312" y2="146" stroke="#0f172a" stroke-width="2"/>'
            + "".join(f'<line x1="{x}" y1="146" x2="{x-8}" y2="155" stroke="#94a3b8" stroke-width="1"/>' for x in range(38, 310, 14))
            + '<rect x="78" y="102" width="124" height="44" rx="2" fill="#f1f5f9" stroke="#0f172a" stroke-width="1.8"/>'
            '<text x="140" y="129" text-anchor="middle" font-size="12" font-weight="bold" fill="#0f172a">M（木板）</text>'
            '<rect x="116" y="70" width="48" height="32" rx="2" fill="#ccfbf1" stroke="#0f766e" stroke-width="1.8"/>'
            '<text x="140" y="90" text-anchor="middle" font-size="12" font-weight="bold" fill="#0f766e">m</text>'
            '<line x1="202" y1="124" x2="278" y2="124" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-rose)"/>'
            '<text x="242" y="114" font-size="12" font-weight="bold" fill="#be123c">F</text>'
            '<line x1="226" y1="64" x2="274" y2="64" stroke="#0f172a" stroke-width="1.5" marker-end="url(#arr)"/>'
            '<text x="250" y="56" text-anchor="middle" font-size="11" fill="#0f172a">a</text>'
        )
        return _svg_wrap(body), "图：板块叠放动力学示意图"

    # Default single block pulled on horizontal plane
    m_val = _opt_num_from(text, [r"m\s*=\s*([\d.]+)", r"质量为?\s*\$?\s*([\d.]+)"])
    f_val = _opt_num_from(text, [r"F\s*=\s*([\d.]+)", r"拉力[^0-9]*([\d.]+)"])
    return _fig_block_pull(text, {
        **({"mass": f"{_fmt_num(m_val)} kg"} if m_val is not None else {}),
        **({"F": _fmt_num(f_val)} if f_val is not None else {}),
    })


def _fig_force_incline(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    text = stem or ""
    param_angle = params.get("angle")
    explicit_deg = int(param_angle) if param_angle is not None else _extract_explicit_incline_angle(text)
    deg = explicit_deg if explicit_deg is not None else 30
    ang_lbl = f"{explicit_deg}°" if explicit_deg is not None else "θ"
    mass = params.get("mass")
    mass_lbl = f"{_fmt_num(float(mass))}kg" if isinstance(mass, (int, float)) else (str(mass) if mass else "m")
    height = params.get("height")
    if height is None:
        height = _extract_explicit_height_m(text)
    height_lbl = f"h={_fmt_num(float(height))}m" if isinstance(height, (int, float)) else (str(height) if height else None)
    has_field = "B" in params
    f_horiz = params.get("F_horizontal")
    is_smooth = bool(params.get("smooth")) or ("光滑" in text)
    has_friction = bool(params.get("mu") is not None) or any(k in text for k in ("粗糙", "摩擦", "μ", "动摩擦"))
    has_pull = bool(params.get("F_along") is not None) or any(k in text for k in ("拉力", "牵引力", "外力", "恒力", "F=", "F ="))
    show_along = has_field or (has_friction or has_pull if is_smooth else True)
    force_lbl = "I" if has_field else ("f" if (has_friction and not has_pull) else "F" if (has_pull and not has_friction) else "f / F")
    body = _draw_exact_incline(
        deg,
        mass_label=mass_lbl,
        angle_label=ang_lbl,
        force_label=force_lbl,
        show_along_force=show_along,
        horizontal_F=float(f_horiz) if f_horiz is not None else None,
        height_label=height_lbl,
        B_val=params.get("B"),
        L_val=params.get("L"),
    )
    if is_smooth and not show_along:
        extra = f"（h={_fmt_num(float(height))} m）" if isinstance(height, (int, float)) else ""
        cap = f"图：{'倾角 ' + ang_lbl + ' ' if explicit_deg is not None else ''}光滑斜面下滑示意图{extra}"
    else:
        cap = f"图：倾角 {ang_lbl} 斜面上{'导体棒' if has_field else '物块'}受力分析示意图" + (
            f"（B={params['B']} T）" if has_field else ""
        )
    return _svg_wrap(body), cap


def _fig_block_pull(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    mass = params.get("mass")
    force = params.get("F")
    mu = params.get("mu")
    m_txt = f"m={mass} kg" if isinstance(mass, (int, float)) else (f"m={mass}" if mass else "m")
    f_txt = f"F={force} N" if force is not None else "F"
    show_fric = mu is not None or any(k in (stem or "") for k in ("粗糙", "摩擦", "μ"))
    body = (
        '<line x1="24" y1="142" x2="316" y2="142" stroke="#0f172a" stroke-width="2"/>'
        + "".join(f'<line x1="{x}" y1="142" x2="{x - 8}" y2="151" stroke="#94a3b8" stroke-width="1"/>' for x in range(34, 314, 14))
        + '<rect x="108" y="92" width="108" height="50" rx="2" fill="#f1f5f9" stroke="#0f172a" stroke-width="1.8"/>'
        + f'<text x="162" y="122" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#0f172a">{_esc(m_txt)}</text>'
        + '<line x1="216" y1="117" x2="294" y2="117" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-rose)"/>'
        + f'<text x="255" y="107" text-anchor="middle" font-size="11" font-weight="bold" fill="#be123c">{_esc(f_txt)}</text>'
        + (
            '<line x1="108" y1="136" x2="52" y2="136" stroke="#0f766e" stroke-width="1.8" marker-end="url(#arr-teal)"/>'
            + f'<text x="76" y="128" text-anchor="middle" font-size="10.5" fill="#0f766e">{"f (μ=" + str(mu) + ")" if mu is not None else "f"}</text>'
            if show_fric
            else ""
        )
        + '<text x="170" y="174" text-anchor="middle" font-size="10" fill="#475569">水平面物体受力与运动示意图</text>'
    )
    cap = f"图：水平面上物体受水平拉力 {f_txt} 的受力/运动示意图" if force is not None else "图：水平面上物体受水平拉力的受力/运动示意图"
    return _svg_wrap(body), cap


def _fig_blocks_connected(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    m1 = params.get("m1")
    m2 = params.get("m2")
    F = params.get("F")
    m1_txt = f"m₁={m1} kg" if isinstance(m1, (int, float)) else (f"m₁={m1}" if m1 else "m₁")
    m2_txt = f"m₂={m2} kg" if isinstance(m2, (int, float)) else (f"m₂={m2}" if m2 else "m₂")
    f_txt = f"F={F} N" if F is not None else "F"
    body = (
        '<line x1="24" y1="142" x2="316" y2="142" stroke="#0f172a" stroke-width="2"/>'
        + "".join(f'<line x1="{x}" y1="142" x2="{x - 8}" y2="151" stroke="#94a3b8" stroke-width="1"/>' for x in range(34, 314, 14))
        + '<rect x="52" y="94" width="76" height="48" rx="2" fill="#f1f5f9" stroke="#0f172a" stroke-width="1.8"/>'
        + f'<text x="90" y="122" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">{_esc(m1_txt)}</text>'
        + '<rect x="160" y="94" width="76" height="48" rx="2" fill="#ccfbf1" stroke="#0f766e" stroke-width="1.8"/>'
        + f'<text x="198" y="122" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f766e">{_esc(m2_txt)}</text>'
        + '<line x1="128" y1="118" x2="160" y2="118" stroke="#0f172a" stroke-width="2"/>'
        + '<text x="144" y="110" text-anchor="middle" font-size="10" fill="#475569">T</text>'
        + '<line x1="236" y1="118" x2="304" y2="118" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-rose)"/>'
        + f'<text x="270" y="108" text-anchor="middle" font-size="11" font-weight="bold" fill="#be123c">{_esc(f_txt)}</text>'
        + '<text x="170" y="174" text-anchor="middle" font-size="10" fill="#475569">水平轻绳连接体受力与加速度示意图</text>'
    )
    return _svg_wrap(body), "图：水平连接体受力与加速度示意图"


def _fig_projectile(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    text = stem or ""
    v0 = params.get("v0")
    h = params.get("h")
    incline = params.get("incline")
    if v0 is None:
        v0 = _opt_num_from(text, [r"v_?0?\s*=\s*([\d.]+)", r"(?:初速度|水平速度)\s*(?:为|是|=)?\s*([\d.]+)"])
    if incline is None and any(k in text for k in ("斜面", "倾角")):
        incline = _opt_num_from(text, [r"倾角[^0-9]{0,8}([\d.]+)\s*(?:\^?\\?circ|°)", r"(\d+(?:\.\d+)?)\s*(?:\^?\\?circ|°)[^。；\n]{0,8}斜面"])
        if incline is None:
            incline = 37
    v0_txt = f"v₀={_fmt_num(float(v0))} m/s" if v0 is not None else "v₀"

    if incline is not None:
        deg = max(15.0, min(60.0, float(incline)))
        rad = math.radians(deg)
        # Incline apex A=(58, 38), ground y=160; landing point P lies strictly on slope line A->B.
        ax, ay = 58.0, 38.0
        by = 160.0
        dy = by - ay
        bx = min(306.0, ax + dy / math.tan(rad))
        # Landing point at 72% along the incline
        t_frac = 0.72
        px = ax + (bx - ax) * t_frac
        py = ay + (by - ay) * t_frac
        # Quadratic Bezier control point (cx, cy) = ((ax+px)/2, ay) gives horizontal launch tangent at A
        cx, cy = (ax + px) / 2.0, ay
        deg_txt = f"{_fmt_num(deg)}°"
        arc_r = 28.0
        arc_x = bx - arc_r
        arc_y = by
        slope_ang = math.atan2(by - ay, bx - ax)
        arc_ex = bx - arc_r * math.cos(slope_ang)
        arc_ey = by - arc_r * math.sin(slope_ang)
        body = (
            f'<polygon points="{ax:.1f},{ay:.1f} {ax:.1f},{by:.1f} {bx:.1f},{by:.1f}" '
            'fill="#f1f5f9" stroke="#0f172a" stroke-width="1.8" stroke-linejoin="round"/>'
            f'<line x1="28" y1="{by:.1f}" x2="318" y2="{by:.1f}" stroke="#0f172a" stroke-width="2"/>'
            f'<path d="M {arc_x:.1f},{arc_y:.1f} A {arc_r:.1f},{arc_r:.1f} 0 0 1 {arc_ex:.1f},{arc_ey:.1f}" '
            'fill="none" stroke="#0369a1" stroke-width="1.4"/>'
            f'<text x="{bx - 42:.1f}" y="{by - 6:.1f}" text-anchor="end" font-size="10.5" font-weight="bold" fill="#0369a1">{_esc(deg_txt)}</text>'
            f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="5" fill="#0f766e"/>'
            f'<line x1="{ax + 5:.1f}" y1="{ay:.1f}" x2="{ax + 68:.1f}" y2="{ay:.1f}" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>'
            f'<text x="{ax + 38:.1f}" y="{ay - 10:.1f}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#be123c">{_esc(v0_txt)}</text>'
            f'<path d="M {ax:.1f},{ay:.1f} Q {cx:.1f},{cy:.1f} {px:.1f},{py:.1f}" fill="none" stroke="#0f766e" stroke-width="2.2" stroke-dasharray="6 4"/>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.8" fill="#0f172a"/>'
            f'<text x="{px + 10:.1f}" y="{py - 4:.1f}" font-size="10" fill="#0f172a">落点 P</text>'
            '<text x="170" y="180" text-anchor="middle" font-size="10.5" fill="#475569">斜面平抛运动轨迹示意图</text>'
        )
        bits = [f"θ={deg_txt}"]
        if v0 is not None:
            bits.append(f"v₀={_fmt_num(float(v0))} m/s")
        return _svg_wrap(body), f"图：斜面平抛运动轨迹示意图（{'，'.join(bits)}）"

    if h is None:
        h = _opt_num_from(text, [r"\bh\s*=\s*([\d.]+)", r"(?:高(?:度)?|距地面)\s*(?:为|是|=)?\s*([\d.]+)\s*(?:m|米)"])
    h_txt = f"h={_fmt_num(float(h))} m" if h is not None else "高度 h"
    body = (
        '<rect x="24" y="64" width="66" height="92" fill="#f1f5f9" stroke="#0f172a" stroke-width="1.6"/>'
        '<line x1="24" y1="156" x2="318" y2="156" stroke="#0f172a" stroke-width="2"/>'
        '<circle cx="90" cy="58" r="5.5" fill="#0f766e"/>'
        '<line x1="96" y1="58" x2="156" y2="58" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>'
        f'<text x="128" y="46" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#be123c">{_esc(v0_txt)}</text>'
        '<path d="M 90,58 Q 204,58 268,154" fill="none" stroke="#0f766e" stroke-width="2.2" stroke-dasharray="6 4"/>'
        '<circle cx="268" cy="154" r="3.5" fill="#0f172a"/>'
        '<line x1="96" y1="166" x2="262" y2="166" stroke="#475569" stroke-width="1.2" marker-start="url(#arr)" marker-end="url(#arr)"/>'
        '<text x="179" y="182" text-anchor="middle" font-size="10.5" fill="#0f172a">水平位移 x</text>'
        f'<text x="57" y="114" text-anchor="middle" font-size="10.5" fill="#475569">{_esc(h_txt)}</text>'
    )
    bits = []
    if v0 is not None:
        bits.append(f"v₀={_fmt_num(float(v0))} m/s")
    if h is not None:
        bits.append(f"h={_fmt_num(float(h))} m")
    cap = "图：平抛运动轨迹与位移示意图" + (f"（{'，'.join(bits)}）" if bits else "")
    return _svg_wrap(body), cap


def _fig_circular_motion(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    text = stem or ""
    R = params.get("R")
    if R is None:
        R = _opt_num_from(text, [r"R\s*=\s*([\d.]+)", r"(?:半径|长为)[^0-9]*([\d.]+)"])
    v = params.get("v")
    r_lbl = f"R={_fmt_num(float(R))} m" if R is not None else "R"
    body = (
        '<circle cx="165" cy="98" r="60" fill="none" stroke="#0f172a" stroke-width="1.8" stroke-dasharray="5 3"/>'
        '<circle cx="165" cy="98" r="3" fill="#0f172a"/>'
        '<text x="174" y="102" font-size="11.5" fill="#0f172a">O</text>'
        '<line x1="165" y1="98" x2="165" y2="38" stroke="#0f766e" stroke-width="1.8"/>'
        f'<text x="172" y="72" font-size="10.5" fill="#0f766e">{_esc(r_lbl)}</text>'
        '<circle cx="165" cy="38" r="5.5" fill="#be123c"/>'
        '<line x1="171" y1="38" x2="225" y2="38" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>'
        '<text x="210" y="29" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#be123c">v_A</text>'
        '<text x="148" y="29" text-anchor="end" font-size="10.5" fill="#0f172a">最高点 A</text>'
        '<circle cx="165" cy="158" r="4.8" fill="#0f766e"/>'
        '<text x="176" y="174" font-size="10.5" fill="#0f172a">最低点 B</text>'
    )
    bits = []
    if R is not None:
        bits.append(f"R={_fmt_num(float(R))} m")
    if v is not None:
        bits.append(f"v={_fmt_num(float(v))} m/s")
    cap = "图：竖直平面圆周运动临界模型示意图" + (f"（{'，'.join(bits)}）" if bits else "")
    return _svg_wrap(body), cap


def _fig_magnetic_field(stem: str) -> tuple[str, str]:
    is_combo = any(k in (stem or "") for k in ("复合", "速度选择器", "质谱仪", "电场"))
    if is_combo:
        # Box y: 20..170 (height 150). Particle enters at y=86, curves down with r=34 -> bottom at y=154 < 170!
        crosses = [
            f'<text x="{x}" y="{y}" font-size="12" fill="#94a3b8">×</text>'
            for x in range(172, 306, 28)
            for y in range(42, 162, 26)
        ]
        left = (
            '<line x1="30" y1="48" x2="144" y2="48" stroke="#0f172a" stroke-width="2.4"/>'
            '<line x1="30" y1="124" x2="144" y2="124" stroke="#0f172a" stroke-width="2.4"/>'
            '<text x="87" y="40" text-anchor="middle" font-size="10.5" fill="#be123c">+ + +  E ↓</text>'
            '<text x="87" y="140" text-anchor="middle" font-size="10.5" fill="#0369a1">− − −</text>'
            '<line x1="18" y1="86" x2="154" y2="86" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>'
            '<text x="82" y="78" text-anchor="middle" font-size="10.5" fill="#0f766e">v = E/B</text>'
            '<rect x="156" y="20" width="160" height="150" fill="#f8fafc" fill-opacity="0.45" stroke="#334155" stroke-width="1.4" stroke-dasharray="4 3"/>'
            '<path d="M 156,86 A 34,34 0 0 1 190,120 A 34,34 0 0 1 156,154" fill="none" stroke="#be123c" stroke-width="2.2"/>'
            '<circle cx="156" cy="120" r="2.6" fill="#0f172a"/>'
            '<text x="200" y="124" font-size="10.5" font-weight="bold" fill="#be123c">R = mv/(qB)</text>'
            '<text x="298" y="38" font-size="12" font-weight="bold" fill="#0f172a">B</text>'
        )
        return _svg_wrap("".join(crosses) + left), "图：速度选择器与偏转磁场（电磁复合场）示意图"

    crosses = [
        f'<text x="{x}" y="{y}" font-size="12" fill="#94a3b8">×</text>'
        for x in range(104, 304, 30)
        for y in range(44, 162, 28)
    ]
    body = (
        '<rect x="88" y="22" width="224" height="148" fill="#f8fafc" stroke="#334155" stroke-width="1.5" stroke-dasharray="5 3"/>'
        + "".join(crosses)
        + '<line x1="26" y1="142" x2="86" y2="142" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>'
        '<text x="54" y="132" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f766e">q, v₀</text>'
        '<path d="M 88,142 A 50,50 0 0 0 138,92 A 50,50 0 0 0 88,42" fill="none" stroke="#be123c" stroke-width="2.4"/>'
        '<circle cx="88" cy="92" r="3" fill="#0f172a"/>'
        '<line x1="88" y1="92" x2="131" y2="67" stroke="#0f172a" stroke-width="1.2" stroke-dasharray="3 2"/>'
        '<text x="112" y="88" font-size="11" fill="#0f172a">R</text>'
        '<text x="292" y="40" font-size="12" font-weight="bold" fill="#0f172a">B</text>'
    )
    return _svg_wrap(body), "图：带电粒子在匀强磁场中做圆周运动轨迹示意图"


def _fig_em_induction(stem: str) -> tuple[str, str]:
    text = stem or ""
    L_v = _opt_num_from(text, [r"(?:长|相距|长度)\s*L?\s*=\s*([\d.]+)", r"L\s*=\s*([\d.]+)"])
    B_v = _opt_num_from(text, [r"B\s*=\s*([\d.]+)"])
    v_v = _opt_num_from(text, [r"v_?0?\s*=\s*([\d.]+)"])
    crosses = "".join(
        f'<text x="{x}" y="{y}" font-size="12" fill="#94a3b8">×</text>'
        for x in range(118, 290, 34)
        for y in range(66, 136, 30)
    )
    L_s = f"L={_fmt_num(L_v)}" if L_v is not None else "L"
    B_s = f"B={_fmt_num(B_v)}" if B_v is not None else "B"
    v_s = f"v={_fmt_num(v_v)}" if v_v is not None else "v"
    body = (
        crosses
        + '<line x1="68" y1="54" x2="296" y2="54" stroke="#0f172a" stroke-width="2.2"/>'
        '<line x1="68" y1="138" x2="296" y2="138" stroke="#0f172a" stroke-width="2.2"/>'
        '<line x1="68" y1="54" x2="68" y2="76" stroke="#0f172a" stroke-width="2"/>'
        '<rect x="58" y="76" width="20" height="40" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        '<text x="48" y="100" text-anchor="end" font-size="12" font-weight="bold" fill="#0f172a">R</text>'
        '<line x1="68" y1="116" x2="68" y2="138" stroke="#0f172a" stroke-width="2"/>'
        '<line x1="196" y1="46" x2="196" y2="146" stroke="#0f766e" stroke-width="4"/>'
        f'<text x="196" y="38" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f766e">导体棒 {_esc(L_s)}</text>'
        '<line x1="202" y1="96" x2="262" y2="96" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-rose)"/>'
        f'<text x="234" y="88" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#be123c">{_esc(v_s)}</text>'
        f'<text x="296" y="42" text-anchor="end" font-size="11.5" font-weight="bold" fill="#0f172a">{_esc(B_s)}</text>'
    )
    vals = []
    if L_v is not None:
        vals.append(f"L={_fmt_num(L_v)} m")
    if B_v is not None:
        vals.append(f"B={_fmt_num(B_v)} T")
    if v_v is not None:
        vals.append(f"v₀={_fmt_num(v_v)} m/s")
    cap = "图：导体棒在导轨上垂直切割磁感线示意图" + (f"（{'，'.join(vals)}）" if vals else "")
    return _svg_wrap(body), cap


def _fig_circuit(stem: str) -> tuple[str, str]:
    """Three authentic circuit topologies: Parallel, Junior Series/Rheostat, and Senior Closed Circuit (E, r)."""
    text = stem or ""
    r1 = _opt_num_from(text, [r"R_?1\s*=\s*([\d.]+)", r"R_?0\s*=\s*([\d.]+)"])
    r2 = _opt_num_from(text, [r"R_?2\s*=\s*([\d.]+)"])
    u_v = _opt_num_from(text, [r"U\s*=\s*([\d.]+)"])
    e_v = _opt_num_from(text, [r"E\s*=\s*([\d.]+)"])
    r_int = _opt_num_from(text, [r"内阻\s*r?\s*=\s*([\d.]+)", r"(?<![A-Za-z])r\s*=\s*([\d.]+)"])
    R_ext = _opt_num_from(text, [r"(?:外电阻|定值电阻)\s*R_?\d?\s*=\s*([\d.]+)", r"R\s*=\s*([\d.]+)"])

    is_parallel = "并联" in text and "电压表并联" not in text
    is_senior = bool(e_v is not None or r_int is not None or "电动势" in text or "内阻" in text)
    is_rheostat = any(k in text for k in ("滑动变阻器", "滑片", "变阻器"))
    is_ohm_lab = any(k in text for k in ("伏安法", "小灯泡", "待测电阻", "电流表外接", "电流表内接"))

    # 1. Parallel circuit (R1 || R2)
    if is_parallel and not is_senior:
        r1_lbl = f"R₁={_fmt_num(r1)}Ω" if r1 is not None else "R₁"
        r2_lbl = f"R₂={_fmt_num(r2)}Ω" if r2 is not None else "R₂"
        u_lbl = f"U={_fmt_num(u_v)} V" if u_v is not None else "电源 U"
        body = (
            # Outer rails + parallel branches
            '<path d="M 62,150 L 62,36 L 278,36 L 278,150 L 62,150" fill="none" stroke="#0f172a" stroke-width="1.8"/>'
            '<line x1="62" y1="88" x2="278" y2="88" stroke="#0f172a" stroke-width="1.8"/>'
            '<circle cx="62" cy="88" r="3" fill="#0f172a"/><circle cx="278" cy="88" r="3" fill="#0f172a"/>'
            # R1 upper branch
            '<rect x="134" y="25" width="72" height="22" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
            f'<text x="170" y="40" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0f172a">{_esc(r1_lbl)}</text>'
            # R2 middle branch
            '<rect x="134" y="77" width="72" height="22" fill="#f0fdfa" stroke="#0f766e" stroke-width="1.8"/>'
            f'<text x="170" y="92" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0f766e">{_esc(r2_lbl)}</text>'
            # Main-line ammeter
            '<circle cx="278" cy="120" r="13" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
            '<text x="278" y="124" text-anchor="middle" font-size="11.5" font-weight="bold">A</text>'
            # Battery at bottom
            '<rect x="148" y="141" width="44" height="18" fill="#ffffff"/>'
            '<line x1="163" y1="136" x2="163" y2="164" stroke="#0f172a" stroke-width="2.4"/>'
            '<line x1="177" y1="143" x2="177" y2="157" stroke="#0f172a" stroke-width="3.6"/>'
            f'<text x="170" y="180" text-anchor="middle" font-size="10" fill="#0f172a">{_esc(u_lbl)}</text>'
        )
        return _svg_wrap(body), f"图：并联电路示意图（{r1_lbl} 与 {r2_lbl} 并联，{u_lbl}）"

    # 2. Junior Series / Rheostat circuit (no E, r)
    if not is_senior and (r1 is not None or r2 is not None or u_v is not None or is_rheostat) and not is_ohm_lab:
        left_lbl = f"R₁={_fmt_num(r1)}Ω" if (r1 is not None and r2 is not None) else (f"R₀={_fmt_num(r1)}Ω" if r1 is not None else "R₀")
        right_lbl = f"R₂={_fmt_num(r2)}Ω" if r2 is not None else ("R(滑变)" if is_rheostat else "R")
        u_lbl = f"电源 U={_fmt_num(u_v)} V" if u_v is not None else "电源 U"
        body = (
            '<rect x="58" y="42" width="224" height="106" fill="none" stroke="#0f172a" stroke-width="1.8"/>'
            '<rect x="148" y="139" width="44" height="18" fill="#ffffff"/>'
            '<line x1="163" y1="134" x2="163" y2="162" stroke="#0f172a" stroke-width="2.4"/>'
            '<line x1="177" y1="141" x2="177" y2="155" stroke="#0f172a" stroke-width="3.6"/>'
            f'<text x="170" y="178" text-anchor="middle" font-size="10" fill="#0f172a">{_esc(u_lbl)}</text>'
            '<rect x="82" y="31" width="66" height="22" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
            f'<text x="115" y="46" text-anchor="middle" font-size="10.5" font-weight="bold">{_esc(left_lbl)}</text>'
            '<rect x="186" y="31" width="68" height="22" fill="#f0fdfa" stroke="#0f766e" stroke-width="1.8"/>'
            f'<text x="220" y="46" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0f766e">{_esc(right_lbl)}</text>'
            + (
                '<line x1="220" y1="12" x2="220" y2="29" stroke="#be123c" stroke-width="1.8" marker-end="url(#arr-rose)"/>'
                '<text x="229" y="20" font-size="10.5" font-weight="bold" fill="#be123c">P</text>'
                if is_rheostat
                else ""
            )
            + '<circle cx="282" cy="95" r="13" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
            '<text x="282" y="99" text-anchor="middle" font-size="11.5" font-weight="bold">A</text>'
            '<path d="M 74,42 L 74,90 L 156,90 L 156,42" fill="none" stroke="#0369a1" stroke-width="1.4"/>'
            '<circle cx="115" cy="90" r="12" fill="#ffffff" stroke="#0369a1" stroke-width="1.6"/>'
            '<text x="115" y="94" text-anchor="middle" font-size="11" font-weight="bold" fill="#0369a1">V</text>'
        )
        return _svg_wrap(body), f"图：串联电路示意图（{left_lbl} 与 {right_lbl} 串联，{u_lbl}）"

    # 3. Senior closed circuit / volt-ammeter experiment
    e_lab = f"E={_fmt_num(e_v)} V" if e_v is not None else "E"
    r_lab = f"r={_fmt_num(r_int)} Ω" if r_int is not None else "r"
    r0_lab = f"R={_fmt_num(R_ext)}Ω" if R_ext is not None else ("Rₓ(待测)" if is_ohm_lab else "R₀")
    if is_senior and not (is_ohm_lab or is_rheostat or is_parallel or r1 or r2):
        # The source already contains r. Only one external load belongs on this loop.
        load_label = r0_lab if R_ext is not None else "R"
        body = (
            '<rect x="73" y="96" width="194" height="75" rx="8" fill="#f0fdfa" '
            'stroke="#0f766e" stroke-dasharray="4 3"/>'
            '<path d="M 107 136 H 44 V 48 H 296 V 136 H 125" fill="none" stroke="#0f172a" stroke-width="2"/>'
            '<rect x="125" y="33" width="90" height="30" fill="white" stroke="#0f172a" stroke-width="2"/>'
            f'<text x="170" y="53" text-anchor="middle" font-size="13">{_esc(load_label)}</text>'
            '<path d="M 107 119 V 153 M 125 127 V 145" stroke="#0f172a" stroke-width="3"/>'
            '<rect x="175" y="123" width="72" height="26" fill="white" stroke="#0f172a" stroke-width="2"/>'
            f'<text x="211" y="140" text-anchor="middle" font-size="12">{_esc(r_lab)}</text>'
            f'<text x="116" y="113" text-anchor="middle" font-size="12">{_esc(e_lab)}</text>'
            '<text x="170" y="165" text-anchor="middle" font-size="11" fill="#115e59">电源</text>'
        )
        return _svg_wrap(body), f"图：闭合电路（{e_lab}，{r_lab}，外电阻 {load_label}）"

    top_right = "R(滑变)" if (is_rheostat or is_ohm_lab) else "R"
    if is_ohm_lab and not is_senior:
        src_caption = f"电源 U={_fmt_num(u_v)} V" if u_v is not None else "电源 U"
        load_caption = "小灯泡 L" if "小灯泡" in text else r0_lab
    else:
        src_caption = f"电源（{e_lab}，{r_lab}）"
        load_caption = r0_lab
    body = (
        '<rect x="58" y="42" width="224" height="106" fill="none" stroke="#0f172a" stroke-width="1.8"/>'
        '<rect x="148" y="139" width="44" height="18" fill="#ffffff"/>'
        '<line x1="163" y1="134" x2="163" y2="162" stroke="#0f172a" stroke-width="2.4"/>'
        '<line x1="177" y1="141" x2="177" y2="155" stroke="#0f172a" stroke-width="3.6"/>'
        f'<text x="170" y="178" text-anchor="middle" font-size="10" fill="#0f172a">{_esc(src_caption)}</text>'
        '<rect x="84" y="31" width="60" height="22" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        f'<text x="114" y="46" text-anchor="middle" font-size="10.5" font-weight="bold">{_esc(load_caption)}</text>'
        '<rect x="184" y="31" width="68" height="22" fill="#f0fdfa" stroke="#0f766e" stroke-width="1.8"/>'
        f'<text x="218" y="46" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0f766e">{_esc(top_right)}</text>'
        + (
            '<line x1="218" y1="12" x2="218" y2="29" stroke="#be123c" stroke-width="1.8" marker-end="url(#arr-rose)"/>'
            '<text x="227" y="20" font-size="10.5" font-weight="bold" fill="#be123c">P</text>'
            if (is_rheostat or is_ohm_lab)
            else ""
        )
        + '<circle cx="282" cy="95" r="13" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        '<text x="282" y="99" text-anchor="middle" font-size="11.5" font-weight="bold">A</text>'
        '<path d="M 76,42 L 76,90 L 152,90 L 152,42" fill="none" stroke="#0369a1" stroke-width="1.4"/>'
        '<circle cx="114" cy="90" r="12" fill="#ffffff" stroke="#0369a1" stroke-width="1.6"/>'
        '<text x="114" y="94" text-anchor="middle" font-size="11" font-weight="bold" fill="#0369a1">V</text>'
    )
    if is_ohm_lab:
        cap = "图：伏安法测电阻/小灯泡电阻实验电路示意图（电流表外接、电压表并联待测元件）"
    elif e_v is not None or r_int is not None or R_ext is not None:
        cap = f"图：闭合电路与电阻电路示意图（{e_lab}，{r_lab}，外电阻 {r0_lab}）"
    else:
        cap = "图：闭合电路与电表示数分析电路图"
    return _svg_wrap(body), cap


def _fig_buoyancy_or_optics(stem: str) -> tuple[str, str]:
    text = stem or ""
    if any(k in text for k in ("透镜", "焦距", "物距")):
        return _fig_convex_lens(text)
    if any(k in text for k in ("折射", "反射", "入射角")):
        return _fig_refraction(text)
    is_float = "漂浮" in text
    block_y = 60 if is_float else 92
    body = (
        '<path d="M 102,38 L 102,162 L 238,162 L 238,38" fill="none" stroke="#0f172a" stroke-width="2.2"/>'
        '<rect x="104" y="76" width="132" height="84" fill="#e0f2fe" opacity="0.8"/>'
        '<line x1="104" y1="76" x2="236" y2="76" stroke="#0284c7" stroke-width="1.8"/>'
        f'<rect x="144" y="{block_y}" width="52" height="40" fill="#cbd5e1" stroke="#0f172a" stroke-width="1.8"/>'
        f'<line x1="170" y1="{block_y}" x2="170" y2="{block_y - 34}" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>'
        f'<text x="178" y="{block_y - 20}" font-size="11" font-weight="bold" fill="#0f766e">F浮</text>'
        f'<line x1="170" y1="{block_y + 40}" x2="170" y2="{min(156, block_y + 62)}" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>'
        f'<text x="178" y="{min(155, block_y + 58)}" font-size="11" font-weight="bold" fill="#be123c">G</text>'
        '<text x="248" y="120" font-size="11" fill="#0369a1">ρ液, h</text>'
    )
    cap = "图：物体漂浮受力平衡示意图" if is_float else "图：液体压强与物体浸没浮力受力示意图"
    return _svg_wrap(body), cap


# ==================== Math Diagrams ====================


def _fig_parabola(stem: str) -> tuple[str, str]:
    text = stem or ""
    # Detect opening direction from stem: negative leading coefficient -> downward, else upward
    down = bool(re.search(r"y\s*=\s*-\s*(?:\d*\s*x\^2|\(x)", text)) or "开口向下" in text
    has_moving = any(k in text for k in ("动点", "铅垂", "三角形", "面积"))

    # Compute true mathematical parabola polyline inside x in [58, 282]
    vx = 170.0
    if down:
        vy = 42.0
        a_px = 0.0095  # opens downward (y increases downward in SVG)
        axis_y = 138.0
    else:
        vy = 148.0
        a_px = -0.0095  # opens upward
        axis_y = 104.0

    pts = []
    for x in range(60, 281, 4):
        y = vy + a_px * (x - vx) ** 2
        if 20 <= y <= 172:
            pts.append(f"{x},{y:.1f}")

    # Real x-axis roots if parabola crosses axis_y
    dy_root = (axis_y - vy) / a_px
    roots_svg = ""
    if dy_root > 0:
        dx_r = math.sqrt(dy_root)
        xa, xb = vx - dx_r, vx + dx_r
        if 56 < xa < xb < 286:
            roots_svg = (
                f'<circle cx="{xa:.1f}" cy="{axis_y}" r="3" fill="#0f172a"/>'
                f'<circle cx="{xb:.1f}" cy="{axis_y}" r="3" fill="#0f172a"/>'
                f'<text x="{xa - 10:.1f}" y="{axis_y + 15}" font-size="11">A</text>'
                f'<text x="{xb + 5:.1f}" y="{axis_y + 15}" font-size="11">B</text>'
            )
            if has_moving and down:
                px = vx + 24.0
                py = vy + a_px * (px - vx) ** 2
                roots_svg += (
                    f'<polygon points="{xa:.1f},{axis_y} {xb:.1f},{axis_y} {px:.1f},{py:.1f}" fill="#fef3c7" fill-opacity="0.6" stroke="#d97706" stroke-width="1.5"/>'
                    f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{axis_y}" stroke="#be123c" stroke-width="1.5" stroke-dasharray="4 3"/>'
                    f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="#be123c"/>'
                    f'<text x="{px + 8:.1f}" y="{py - 4:.1f}" font-size="10.5" font-weight="bold" fill="#be123c">P(动点)</text>'
                )

    v_lbl_y = vy - 10 if down else vy + 16
    body = (
        f'<line x1="34" y1="{axis_y}" x2="312" y2="{axis_y}" stroke="#0f172a" stroke-width="1.5" marker-end="url(#arr)"/>'
        '<line x1="84" y1="174" x2="84" y2="18" stroke="#0f172a" stroke-width="1.5" marker-end="url(#arr)"/>'
        f'<text x="315" y="{axis_y + 4}" font-size="11" font-style="italic">x</text>'
        '<text x="72" y="24" font-size="11" font-style="italic">y</text>'
        f'<text x="72" y="{axis_y + 14}" font-size="11">O</text>'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="#0f766e" stroke-width="2.2"/>'
        f'<line x1="{vx}" y1="24" x2="{vx}" y2="170" stroke="#94a3b8" stroke-width="1.1" stroke-dasharray="4 3"/>'
        f'<circle cx="{vx}" cy="{vy}" r="3.2" fill="#0f766e"/>'
        f'<text x="{vx + 6}" y="{v_lbl_y}" font-size="10.5" fill="#0f766e">顶点</text>'
        + roots_svg
    )
    cap = "图：开口向下的二次函数图像示意图" if down else "图：开口向上的二次函数图像示意图"
    return _svg_wrap(body), cap


def _fig_circle_tangent(stem: str) -> tuple[str, str]:
    # Exact tangent geometry: circle center O(126, 92), radius r=52, angle -36 deg to T
    ox, oy, r = 126.0, 92.0, 52.0
    ang = math.radians(-38.0)
    tx, ty = ox + r * math.cos(ang), oy + r * math.sin(ang)
    # Tangent direction perpendicular to OT: (-sin(ang), cos(ang)) going down-right
    ux, uy = -math.sin(ang), math.cos(ang)
    pt_len = 104.0
    px, py = tx + pt_len * ux, ty + pt_len * uy
    # Exact right-angle square at T (size 10)
    rx_in, ry_in = -math.cos(ang) * 10.0, -math.sin(ang) * 10.0
    tx_in, ty_in = ux * 10.0, uy * 10.0
    ra1 = (tx + rx_in, ty + ry_in)
    ra2 = (tx + rx_in + tx_in, ty + ry_in + ty_in)
    ra3 = (tx + tx_in, ty + ty_in)

    body = (
        f'<circle cx="{ox}" cy="{oy}" r="{r}" fill="#f8fafc" stroke="#0f172a" stroke-width="2"/>'
        f'<circle cx="{ox}" cy="{oy}" r="2.8" fill="#0f172a"/>'
        f'<text x="{ox - 13}" y="{oy + 4}" font-size="11.5" font-weight="bold">O</text>'
        f'<line x1="{ox}" y1="{oy}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="#0f766e" stroke-width="1.8"/>'
        f'<text x="{(ox + tx) / 2 - 8:.1f}" y="{(oy + ty) / 2 - 5:.1f}" font-size="11" font-weight="bold" fill="#0f766e">r</text>'
        f'<polyline points="{ra1[0]:.1f},{ra1[1]:.1f} {ra2[0]:.1f},{ra2[1]:.1f} {ra3[0]:.1f},{ra3[1]:.1f}" fill="none" stroke="#0f766e" stroke-width="1.1"/>'
        f'<line x1="{tx:.1f}" y1="{ty:.1f}" x2="{px:.1f}" y2="{py:.1f}" stroke="#be123c" stroke-width="2"/>'
        f'<line x1="{ox}" y1="{oy}" x2="{px:.1f}" y2="{py:.1f}" stroke="#0f172a" stroke-width="1.4" stroke-dasharray="4 3"/>'
        f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="3.2" fill="#be123c"/>'
        f'<text x="{tx + 8:.1f}" y="{ty - 6:.1f}" font-size="11" fill="#be123c">T(切点)</text>'
        f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.2" fill="#0f172a"/>'
        f'<text x="{px + 7:.1f}" y="{py + 4:.1f}" font-size="11.5" font-weight="bold">P</text>'
        '<text x="170" y="178" text-anchor="middle" font-size="10" fill="#475569">切线性质：OT ⊥ PT，OP² = r² + PT²</text>'
    )
    return _svg_wrap(body), "图：圆的切线性质与垂径直角三角形示意图"


def _fig_hyperbola(stem: str) -> tuple[str, str]:
    # Exact y = k / x curve with rectangle area S = |k|
    ox, oy = 74.0, 152.0
    k_px = 4200.0
    pts = []
    for dx in range(36, 224, 4):
        dy = k_px / dx
        if dy <= 122:
            pts.append(f"{ox + dx:.1f},{oy - dy:.1f}")
    px_rel = 78.0
    py_rel = k_px / px_rel
    px, py = ox + px_rel, oy - py_rel
    body = (
        f'<line x1="36" y1="{oy}" x2="306" y2="{oy}" stroke="#0f172a" stroke-width="1.5" marker-end="url(#arr)"/>'
        f'<line x1="{ox}" y1="174" x2="{ox}" y2="20" stroke="#0f172a" stroke-width="1.5" marker-end="url(#arr)"/>'
        f'<text x="310" y="{oy + 4}" font-size="11" font-style="italic">x</text>'
        f'<text x="{ox - 12}" y="24" font-size="11" font-style="italic">y</text>'
        f'<text x="{ox - 12}" y="{oy + 14}" font-size="11">O</text>'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="#0f766e" stroke-width="2.2"/>'
        f'<rect x="{ox}" y="{py:.1f}" width="{px_rel:.1f}" height="{py_rel:.1f}" fill="#ccfbf1" fill-opacity="0.6" stroke="#0f766e" stroke-width="1.4" stroke-dasharray="4 3"/>'
        f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="#be123c"/>'
        f'<text x="{px + 8:.1f}" y="{py - 5:.1f}" font-size="11" font-weight="bold" fill="#be123c">P(x, y)</text>'
        f'<text x="{ox + px_rel / 2:.1f}" y="{oy - py_rel / 2 + 4:.1f}" text-anchor="middle" font-size="11" fill="#0f766e">S = |k|</text>'
    )
    return _svg_wrap(body), "图：反比例函数 y=k/x 图像与 k 的几何意义"


def _fig_ellipse_conic(stem: str) -> tuple[str, str]:
    text = stem or ""
    a_v = _opt_num_from(text, [r"(?:长半轴长?|a)\s*(?:为|=)?\s*\$?\s*([\d.]+)"])
    c_v = _opt_num_from(text, [r"(?:半焦距|c)\s*(?:为|=)?\s*\$?\s*([\d.]+)"])
    eq_m = re.search(
        r"(?:\\dfrac\{x\^2\}\{(\d+)\}\s*\+\s*(?:\\dfrac\{y\^2\}\{(\d+)\}|y\^2)|x\^2/(\d+)\s*\+\s*(?:y\^2/(\d+)|y\^2))",
        text,
    )
    if eq_m:
        dx = float(eq_m.group(1) or eq_m.group(3))
        dy = float(eq_m.group(2) or eq_m.group(4) or 1.0)
        a2, b2 = max(dx, dy), min(dx, dy)
        a_val = math.sqrt(a2)
        c_val = math.sqrt(max(a2 - b2, 0.0))
    elif a_v is not None:
        a_val = a_v
        c_val = c_v if c_v is not None else a_val * 0.6
    else:
        a_val, c_val = 5.0, 3.0
    if a_val <= 0:
        a_val = 5.0
    c_val = min(c_val, a_val * 0.98)
    ratio = max(0.2, min(0.95, c_val / a_val))
    rx = 104.0
    ry = max(30.0, min(68.0, rx * math.sqrt(max(1.0 - ratio * ratio, 0.08))))
    cx, cy = 170.0, 94.0
    fdx = rx * ratio

    # Exact parametric points A and B strictly ON the ellipse!
    t1, t2 = -1.05, 0.65
    ax, ay = cx + rx * math.cos(t1), cy + ry * math.sin(t1)
    bx, by = cx + rx * math.cos(t2), cy + ry * math.sin(t2)
    # Slight extension beyond A and B along the chord line
    dx_ab, dy_ab = bx - ax, by - ay
    lx1, ly1 = ax - 0.14 * dx_ab, ay - 0.14 * dy_ab
    lx2, ly2 = bx + 0.14 * dx_ab, by + 0.14 * dy_ab

    asks_e = "离心率" in text
    footer = f"a={_fmt_num(a_val)}，c={_fmt_num(c_val)}" if asks_e else f"a={_fmt_num(a_val)}，c={_fmt_num(c_val)}，e={c_val / a_val:.2f}"
    body = (
        f'<line x1="28" y1="{cy}" x2="314" y2="{cy}" stroke="#0f172a" stroke-width="1.4" marker-end="url(#arr)"/>'
        '<line x1="170" y1="168" x2="170" y2="16" stroke="#0f172a" stroke-width="1.4" marker-end="url(#arr)"/>'
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry:.1f}" fill="#f8fafc" fill-opacity="0.55" stroke="#0f766e" stroke-width="2.2"/>'
        f'<circle cx="{cx - fdx:.1f}" cy="{cy}" r="3.2" fill="#0f172a"/>'
        f'<text x="{cx - fdx:.1f}" y="{cy + 16}" text-anchor="middle" font-size="11">F₁</text>'
        f'<circle cx="{cx + fdx:.1f}" cy="{cy}" r="3.2" fill="#0f172a"/>'
        f'<text x="{cx + fdx:.1f}" y="{cy + 16}" text-anchor="middle" font-size="11">F₂</text>'
        f'<line x1="{lx1:.1f}" y1="{ly1:.1f}" x2="{lx2:.1f}" y2="{ly2:.1f}" stroke="#be123c" stroke-width="1.7"/>'
        f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="3.2" fill="#be123c"/>'
        f'<text x="{ax + 7:.1f}" y="{ay - 6:.1f}" font-size="11" font-weight="bold" fill="#be123c">A</text>'
        f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="3.2" fill="#be123c"/>'
        f'<text x="{bx + 8:.1f}" y="{by + 8:.1f}" font-size="11" font-weight="bold" fill="#be123c">B</text>'
        f'<text x="170" y="182" text-anchor="middle" font-size="9.5" fill="#475569">{_esc(footer)}</text>'
    )
    cap = f"图：椭圆定义与焦点弦模型示意图（a={_fmt_num(a_val)}，c={_fmt_num(c_val)}，离心率 e={c_val / a_val:.2f}）"
    return _svg_wrap(body), cap


def _fig_triangle(stem: str) -> tuple[str, str]:
    text = stem or ""
    is_right = any(k in text for k in ("直角三角形", "Rt\\triangle", "Rt△", "直角边", "斜边", "90^\\circ", "90°"))
    if is_right:
        # Crisp right triangle with right angle at C(86, 148), A(86, 46), B(254, 148)
        body = (
            '<polygon points="86,148 254,148 86,46" fill="#f8fafc" stroke="#0f172a" stroke-width="2"/>'
            '<polyline points="86,134 100,134 100,148" fill="none" stroke="#0f766e" stroke-width="1.4"/>'
            '<text x="72" y="156" font-size="12" font-weight="bold">C</text>'
            '<text x="260" y="156" font-size="12" font-weight="bold">B</text>'
            '<text x="74" y="42" font-size="12" font-weight="bold">A</text>'
            '<text x="68" y="102" font-size="11" fill="#475569">b</text>'
            '<text x="170" y="166" text-anchor="middle" font-size="11" fill="#475569">a</text>'
            '<text x="182" y="90" font-size="11" fill="#0f766e">c</text>'
        )
        return _svg_wrap(body), "图：直角三角形几何性质示意图（∠C=90°）"

    a_v = _opt_num_from(text, [r"(?<![A-Za-z])a\s*=\s*([\d.]+)"])
    b_v = _opt_num_from(text, [r"(?<![A-Za-z])b\s*=\s*([\d.]+)"])
    c_v = _opt_num_from(text, [r"(?<![A-Za-z])c\s*=\s*([\d.]+)"])
    a_lbl = f"a={_fmt_num(a_v)}" if a_v is not None else "a"
    b_lbl = f"b={_fmt_num(b_v)}" if b_v is not None else "b"
    c_lbl = f"c={_fmt_num(c_v)}" if c_v is not None else "c"
    body = (
        '<polygon points="62,150 272,150 132,40" fill="#f8fafc" stroke="#0f172a" stroke-width="2"/>'
        '<line x1="132" y1="40" x2="132" y2="150" stroke="#0f766e" stroke-width="1.4" stroke-dasharray="4 3"/>'
        '<polyline points="132,138 144,138 144,150" fill="none" stroke="#0f766e" stroke-width="1.2"/>'
        '<text x="48" y="156" font-size="12" font-weight="bold">B</text>'
        '<text x="278" y="156" font-size="12" font-weight="bold">C</text>'
        '<text x="128" y="32" font-size="12" font-weight="bold">A</text>'
        '<text x="136" y="165" font-size="10.5" fill="#0f766e">D</text>'
        f'<text x="80" y="90" text-anchor="end" font-size="11" fill="#475569">{_esc(c_lbl)}</text>'
        f'<text x="214" y="90" font-size="11" fill="#475569">{_esc(b_lbl)}</text>'
        f'<text x="188" y="168" text-anchor="middle" font-size="11" fill="#475569">{_esc(a_lbl)}</text>'
    )
    return _svg_wrap(body), "图：三角形几何性质与解三角形示意图"


def _fig_elevation_tower(stem: str, params: dict | None = None) -> tuple[str, str]:
    """Exact-angle elevation-of-tower schematic (A -> B -> C horizontal ground, vertical tower CD)."""
    params = params or {}
    d_val = _opt_num_from(stem or "", [r"前进\s*\$?([\d.]+)\$?\s*m", r"AB\s*=\s*\$?([\d.]+)"])
    d_s = _fmt_num(params.get("d", d_val)) if (params.get("d") is not None or d_val is not None) else "d"
    a1 = float(params.get("a1", 30.0))
    a2 = float(params.get("a2", 60.0))
    if not (5.0 <= a1 < a2 <= 80.0):
        a1, a2 = 30.0, 60.0
    cx, cy = 264.0, 152.0
    h_px = 110.0
    # Clamp horizontal span safely inside [42, 264] while keeping exact tan(a1), tan(a2)
    ac_raw = h_px / math.tan(math.radians(a1))
    if ac_raw > 210.0:
        h_px *= 210.0 / ac_raw
    ac = h_px / math.tan(math.radians(a1))
    bc = h_px / math.tan(math.radians(a2))
    dy = cy - h_px
    ax = cx - ac
    bx = cx - bc
    # Angle arcs at A and B
    r_arc = 24.0
    a1_rad, a2_rad = math.radians(a1), math.radians(a2)
    a1_x, a1_y = ax + r_arc * math.cos(a1_rad), cy - r_arc * math.sin(a1_rad)
    a2_x, a2_y = bx + r_arc * math.cos(a2_rad), cy - r_arc * math.sin(a2_rad)
    mid_ab = 0.5 * (ax + bx)
    body = (
        f'<line x1="32" y1="{cy:.1f}" x2="294" y2="{cy:.1f}" stroke="#0f172a" stroke-width="1.8"/>'
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx:.1f}" y2="{dy:.1f}" stroke="#0f766e" stroke-width="2.6"/>'
        f'<line x1="{ax:.1f}" y1="{cy:.1f}" x2="{cx:.1f}" y2="{dy:.1f}" stroke="#0f172a" stroke-width="1.6"/>'
        f'<line x1="{bx:.1f}" y1="{cy:.1f}" x2="{cx:.1f}" y2="{dy:.1f}" stroke="#0f172a" stroke-width="1.6" stroke-dasharray="5 3"/>'
        f'<polyline points="{cx - 12:.1f},{cy:.1f} {cx - 12:.1f},{cy - 12:.1f} {cx:.1f},{cy - 12:.1f}" fill="none" stroke="#0f766e" stroke-width="1.3"/>'
        f'<path d="M {ax + r_arc:.1f},{cy:.1f} A {r_arc:.1f},{r_arc:.1f} 0 0,0 {a1_x:.1f},{a1_y:.1f}" fill="none" stroke="#be123c" stroke-width="1.4"/>'
        f'<path d="M {bx + r_arc:.1f},{cy:.1f} A {r_arc:.1f},{r_arc:.1f} 0 0,0 {a2_x:.1f},{a2_y:.1f}" fill="none" stroke="#be123c" stroke-width="1.4"/>'
        f'<circle cx="{ax:.1f}" cy="{cy:.1f}" r="2.6" fill="#0f172a"/>'
        f'<circle cx="{bx:.1f}" cy="{cy:.1f}" r="2.6" fill="#0f172a"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.6" fill="#0f766e"/>'
        f'<circle cx="{cx:.1f}" cy="{dy:.1f}" r="2.6" fill="#0f766e"/>'
        f'<text x="{ax - 6:.1f}" y="{cy + 16:.1f}" font-size="12" font-weight="bold">A</text>'
        f'<text x="{bx - 4:.1f}" y="{cy + 16:.1f}" font-size="12" font-weight="bold">B</text>'
        f'<text x="{cx + 5:.1f}" y="{cy + 16:.1f}" font-size="12" font-weight="bold">C</text>'
        f'<text x="{cx + 6:.1f}" y="{dy + 4:.1f}" font-size="12" font-weight="bold" fill="#0f766e">D</text>'
        f'<text x="{cx + 10:.1f}" y="{0.5 * (cy + dy) + 4:.1f}" font-size="12" font-style="italic" fill="#0f766e">h</text>'
        f'<text x="{ax + 29:.1f}" y="{cy - 5:.1f}" font-size="10.5" fill="#be123c">{int(round(a1))}°</text>'
        f'<text x="{bx + 25:.1f}" y="{cy - 11:.1f}" font-size="10.5" fill="#be123c">{int(round(a2))}°</text>'
        f'<text x="{mid_ab:.1f}" y="{cy + 18:.1f}" text-anchor="middle" font-size="11" fill="#475569">{_esc(d_s)} m</text>'
    )
    cap = f"图：双仰角测塔高示意图（∠DAC={int(round(a1))}°，∠DBC={int(round(a2))}°，AB={d_s} m）"
    return _svg_wrap(body), cap


# ==================== Chemistry Diagrams ====================


def _fig_electrochem(stem: str) -> tuple[str, str]:
    body = (
        '<rect x="52" y="58" width="236" height="104" rx="4" fill="#f0f9ff" stroke="#0f172a" stroke-width="2"/>'
        '<line x1="170" y1="58" x2="170" y2="162" stroke="#0f766e" stroke-width="2.4" stroke-dasharray="6 3"/>'
        '<text x="170" y="178" text-anchor="middle" font-size="10" font-weight="bold" fill="#0f766e">离子交换膜</text>'
        '<rect x="92" y="42" width="14" height="90" fill="#475569" stroke="#0f172a" stroke-width="1.5"/>'
        '<rect x="234" y="42" width="14" height="90" fill="#b45309" stroke="#0f172a" stroke-width="1.5"/>'
        '<path d="M 99,42 L 99,22 L 241,22 L 241,42" fill="none" stroke="#0f172a" stroke-width="1.8"/>'
        '<rect x="142" y="12" width="56" height="20" rx="3" fill="#ffffff" stroke="#0f172a" stroke-width="1.5"/>'
        '<text x="170" y="26" text-anchor="middle" font-size="10" font-weight="bold">电源/负载</text>'
        '<line x1="108" y1="15" x2="136" y2="15" stroke="#be123c" stroke-width="1.6" marker-end="url(#arr-rose)"/>'
        '<text x="120" y="11" font-size="10" fill="#be123c">e⁻</text>'
        '<text x="99" y="150" text-anchor="middle" font-size="10" fill="#0f172a">负极/阳极</text>'
        '<text x="241" y="150" text-anchor="middle" font-size="10" fill="#0f172a">正极/阴极</text>'
    )
    return _svg_wrap(body), "图：原电池/电解池及离子交换膜装置示意图"


def _fig_chem_curve(stem: str) -> tuple[str, str]:
    # Shifted y-axis right to x=62 and left-aligned top label so nothing clips!
    body = (
        '<line x1="62" y1="162" x2="62" y2="24" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<line x1="54" y1="154" x2="314" y2="154" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<path d="M 64,48 C 118,58 156,94 292,96" fill="none" stroke="#be123c" stroke-width="2.2"/>'
        '<path d="M 64,150 C 120,138 156,104 292,102" fill="none" stroke="#0f766e" stroke-width="2.2"/>'
        '<line x1="200" y1="30" x2="200" y2="154" stroke="#64748b" stroke-width="1.2" stroke-dasharray="4 3"/>'
        '<text x="236" y="88" font-size="10.5" fill="#be123c">反应物 / v正</text>'
        '<text x="236" y="120" font-size="10.5" fill="#0f766e">生成物 / v逆</text>'
        '<text x="200" y="170" text-anchor="middle" font-size="10.5" fill="#0f172a">t₁(平衡点)</text>'
        '<text x="10" y="20" text-anchor="start" font-size="10.5" fill="#0f172a">c / 速率</text>'
        '<text x="316" y="158" font-size="10.5">t / T</text>'
    )
    return _svg_wrap(body), "图：化学反应平衡/溶解度变化曲线示意图"


# ==================== Biology Diagrams ====================


def _fig_photosynthesis(stem: str) -> tuple[str, str]:
    body = (
        '<line x1="60" y1="166" x2="60" y2="22" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<line x1="48" y1="126" x2="310" y2="126" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<path d="M 60,154 L 122,126 C 172,100 202,52 246,48 L 296,48" fill="none" stroke="#0f766e" stroke-width="2.4"/>'
        '<circle cx="60" cy="154" r="3.4" fill="#be123c"/><text x="68" y="160" font-size="10" fill="#be123c">A(呼吸速率)</text>'
        '<circle cx="122" cy="126" r="3.4" fill="#0f172a"/><text x="124" y="142" font-size="10">B(光补偿点)</text>'
        '<circle cx="246" cy="48" r="3.4" fill="#0f766e"/><text x="246" y="38" text-anchor="middle" font-size="10" fill="#0f766e">C(光饱和点)</text>'
        '<line x1="246" y1="48" x2="246" y2="126" stroke="#64748b" stroke-width="1.2" stroke-dasharray="4 3"/>'
        '<text x="10" y="20" text-anchor="start" font-size="10">CO₂吸收</text>'
        '<text x="308" y="142" text-anchor="end" font-size="10">光照强度</text>'
    )
    return _svg_wrap(body), "图：净光合速率随光照强度变化曲线（A/B/C特征点）"


def _fig_pedigree(stem: str) -> tuple[str, str]:
    body = (
        '<text x="28" y="46" font-size="11" font-weight="bold">Ⅰ</text>'
        '<rect x="96" y="30" width="22" height="22" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        '<line x1="118" y1="41" x2="188" y2="41" stroke="#0f172a" stroke-width="1.6"/>'
        '<circle cx="200" cy="41" r="11" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        '<line x1="153" y1="41" x2="153" y2="76" stroke="#0f172a" stroke-width="1.6"/>'
        '<line x1="94" y1="76" x2="212" y2="76" stroke="#0f172a" stroke-width="1.6"/>'
        '<line x1="94" y1="76" x2="94" y2="94" stroke="#0f172a" stroke-width="1.6"/>'
        '<line x1="153" y1="76" x2="153" y2="94" stroke="#0f172a" stroke-width="1.6"/>'
        '<line x1="212" y1="76" x2="212" y2="94" stroke="#0f172a" stroke-width="1.6"/>'
        '<text x="28" y="110" font-size="11" font-weight="bold">Ⅱ</text>'
        '<rect x="83" y="94" width="22" height="22" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        '<circle cx="153" cy="105" r="11" fill="#0f172a" stroke="#0f172a" stroke-width="1.8"/>'
        '<rect x="201" y="94" width="22" height="22" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        '<text x="153" y="138" text-anchor="middle" font-size="10" fill="#be123c">无中生有（隐性遗传示例）</text>'
        '<rect x="82" y="156" width="12" height="12" fill="#ffffff" stroke="#0f172a" stroke-width="1.4"/>'
        '<text x="98" y="166" font-size="10">正常男</text>'
        '<circle cx="162" cy="162" r="6" fill="#0f172a"/>'
        '<text x="172" y="166" font-size="10">患病女</text>'
    )
    return _svg_wrap(body), "图：人类单基因遗传系谱分析示意图"


def _fig_solid_geometry(stem: str) -> tuple[str, str]:
    body = (
        '<polygon points="104,136 216,136 254,102 142,102" fill="#f8fafc" stroke="#0f172a" stroke-width="1.6"/>'
        '<line x1="142" y1="102" x2="179" y2="28" stroke="#64748b" stroke-width="1.4" stroke-dasharray="4 3"/>'
        '<line x1="104" y1="136" x2="179" y2="28" stroke="#0f172a" stroke-width="1.8"/>'
        '<line x1="216" y1="136" x2="179" y2="28" stroke="#0f172a" stroke-width="1.8"/>'
        '<line x1="254" y1="102" x2="179" y2="28" stroke="#0f172a" stroke-width="1.8"/>'
        '<line x1="179" y1="28" x2="179" y2="119" stroke="#be123c" stroke-width="1.6" stroke-dasharray="4 3"/>'
        '<circle cx="179" cy="119" r="2.8" fill="#be123c"/>'
        '<text x="179" y="20" text-anchor="middle" font-size="11.5" font-weight="bold">P</text>'
        '<text x="92" y="144" font-size="11" font-weight="bold">A</text>'
        '<text x="220" y="144" font-size="11" font-weight="bold">B</text>'
        '<text x="260" y="106" font-size="11" font-weight="bold">C</text>'
        '<text x="148" y="96" font-size="11" font-weight="bold" fill="#475569">D</text>'
        '<text x="186" y="84" font-size="11" fill="#be123c" font-style="italic">h</text>'
        '<text x="170" y="172" text-anchor="middle" font-size="10" fill="#475569">空间几何体高线与底面关系示意图</text>'
    )
    return _svg_wrap(body), "图：立体几何空间体（正四棱锥/柱体）示意图"


def _fig_wave_shm(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    if params.get("kind") == "pendulum":
        return _fig_pendulum(stem, {"l": params.get("L", 1.0)})
    pts = []
    for i in range(0, 121):
        x = 50 + i * 2.1
        y = 95 - 42 * math.sin(i * 2 * math.pi / 60)
        pts.append(f"{x:.1f},{y:.1f}")
    poly = " ".join(pts)
    body = (
        '<line x1="48" y1="164" x2="48" y2="20" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<line x1="38" y1="95" x2="314" y2="95" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        f'<polyline points="{poly}" fill="none" stroke="#0369a1" stroke-width="2.2"/>'
        '<line x1="81.5" y1="53" x2="207.5" y2="53" stroke="#be123c" stroke-width="1.2" stroke-dasharray="4 3"/>'
        '<text x="144" y="45" text-anchor="middle" font-size="10.5" fill="#be123c">波长 λ / 周期 T</text>'
        '<text x="38" y="26" text-anchor="end" font-size="11" font-style="italic">y</text>'
        '<text x="314" y="112" text-anchor="end" font-size="11" font-style="italic">x / t</text>'
        '<text x="40" y="56" text-anchor="end" font-size="10">+A</text>'
        '<text x="40" y="138" text-anchor="end" font-size="10">−A</text>'
    )
    cap = "图：简谐振动 / 机械波正弦波形示意图"
    extra = []
    if params.get("lam") is not None:
        extra.append(f"λ={params['lam']} m")
    if params.get("v") is not None:
        extra.append(f"v={params['v']} m/s")
    if extra:
        cap += f"（{'，'.join(extra)}）"
    return _svg_wrap(body), cap


def _fig_titration_energy(stem: str) -> tuple[str, str]:
    is_energy = any(k in (stem or "") for k in ("焓", "活化能", "吸热", "放热", "催化", "能量"))
    if is_energy:
        body = (
            '<line x1="54" y1="158" x2="54" y2="20" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
            '<line x1="44" y1="150" x2="310" y2="150" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
            '<path d="M 64,82 L 112,82 C 140,82 148,36 174,36 C 200,36 212,122 240,122 L 294,122" fill="none" stroke="#0f172a" stroke-width="2.2"/>'
            '<path d="M 112,82 C 142,82 152,58 174,58 C 196,58 208,122 240,122" fill="none" stroke="#0f766e" stroke-width="1.8" stroke-dasharray="5 3"/>'
            '<line x1="174" y1="82" x2="174" y2="36" stroke="#be123c" stroke-width="1.4" marker-end="url(#arr-rose)"/>'
            '<text x="180" y="50" font-size="10" fill="#be123c">Ea(活化能)</text>'
            '<text x="72" y="74" font-size="10">反应物</text>'
            '<text x="246" y="114" font-size="10">生成物</text>'
            '<text x="218" y="72" font-size="10" fill="#0f766e">加催化剂</text>'
            '<text x="48" y="24" text-anchor="end" font-size="10">能量</text>'
            '<text x="308" y="166" text-anchor="end" font-size="10">反应历程</text>'
        )
        return _svg_wrap(body), "图：化学反应能量变化与催化剂活化能曲线"
    body = (
        '<line x1="50" y1="158" x2="50" y2="20" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<line x1="40" y1="150" x2="310" y2="150" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<path d="M 54,136 C 122,134 156,128 168,118 L 178,48 C 190,38 225,34 294,32" fill="none" stroke="#0369a1" stroke-width="2.4"/>'
        '<line x1="50" y1="84" x2="173" y2="84" stroke="#be123c" stroke-width="1.2" stroke-dasharray="4 3"/>'
        '<circle cx="173" cy="84" r="3.5" fill="#be123c"/>'
        '<text x="182" y="88" font-size="10" fill="#be123c">滴定突跃终点(pH=7)</text>'
        '<text x="44" y="24" text-anchor="end" font-size="10">pH</text>'
        '<text x="308" y="166" text-anchor="end" font-size="10">V(标准液)/mL</text>'
    )
    return _svg_wrap(body), "图：酸碱中和滴定 pH 变化与突跃曲线"


def _fig_cell_division(stem: str) -> tuple[str, str]:
    body = (
        '<line x1="52" y1="158" x2="52" y2="20" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<line x1="42" y1="150" x2="310" y2="150" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>'
        '<polyline points="56,104 96,104 128,54 202,54 202,104 246,104 246,128 292,128" fill="none" stroke="#0f766e" stroke-width="2.2"/>'
        '<polyline points="56,104 176,104 176,54 202,54 202,104 292,104" fill="none" stroke="#be123c" stroke-width="1.8" stroke-dasharray="5 3"/>'
        '<text x="44" y="58" text-anchor="end" font-size="10">4n</text>'
        '<text x="44" y="108" text-anchor="end" font-size="10">2n</text>'
        '<text x="44" y="132" text-anchor="end" font-size="10">n</text>'
        '<text x="134" y="44" font-size="10" fill="#0f766e">核DNA曲线</text>'
        '<text x="208" y="44" font-size="10" fill="#be123c">着丝粒分裂加倍</text>'
        '<text x="308" y="166" text-anchor="end" font-size="10">分裂时期</text>'
    )
    return _svg_wrap(body), "图：细胞有丝分裂/减数分裂染色体与核 DNA 数目变化曲线"


def _fig_ecosystem_pyramid(stem: str) -> tuple[str, str]:
    body = (
        '<polygon points="62,152 278,152 250,118 90,118" fill="#ccfbf1" stroke="#0f766e" stroke-width="1.6"/>'
        '<polygon points="90,118 250,118 222,84 118,84" fill="#e0f2fe" stroke="#0369a1" stroke-width="1.6"/>'
        '<polygon points="118,84 222,84 194,50 146,50" fill="#fef3c7" stroke="#b45309" stroke-width="1.6"/>'
        '<polygon points="146,50 194,50 170,22" fill="#ffe4e6" stroke="#be123c" stroke-width="1.6"/>'
        '<text x="170" y="140" text-anchor="middle" font-size="11" fill="#0f172a">第一营养级（生产者 100%）</text>'
        '<text x="170" y="106" text-anchor="middle" font-size="11" fill="#0f172a">第二营养级（10%~20%）</text>'
        '<text x="170" y="72" text-anchor="middle" font-size="10" fill="#0f172a">第三营养级</text>'
        '<text x="170" y="172" text-anchor="middle" font-size="10" fill="#475569">能量沿食物链逐级递减金字塔模型</text>'
    )
    return _svg_wrap(body), "图：生态系统营养级能量传递金字塔示意图"


def _fig_transformer_ac(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    text = stem or ""
    n1v = params.get("n1")
    n2v = params.get("n2")
    u1v = params.get("U1")
    u2v = params.get("U2")
    if n1v is None:
        v = _opt_num_from(text, [r"n_?1\s*=\s*(\d+)", r"原线圈[^0-9]{0,8}(\d+)\s*匝"])
        n1v = int(v) if v is not None else None
    if n2v is None:
        v = _opt_num_from(text, [r"n_?2\s*=\s*(\d+)", r"副线圈[^0-9]{0,8}(\d+)\s*匝"])
        n2v = int(v) if v is not None else None
    if u1v is None:
        u1v = _opt_num_from(text, [r"U_?1\s*=\s*([\d.]+)", r"原线圈接[^0-9]{0,12}([\d.]+)\s*V"])
    if u2v is None:
        u2v = _opt_num_from(text, [r"U_?2\s*=\s*([\d.]+)", r"副线圈接电压表读数为\s*([\d.]+)\s*V"])

    lab1 = f"n₁={n1v}匝" if n1v is not None else "n₁, U₁"
    lab2 = f"n₂={n2v}匝" if n2v is not None else "n₂, U₂"
    bits = []
    if n1v is not None:
        bits.append(f"n₁={n1v} 匝")
    if n2v is not None:
        bits.append(f"n₂={n2v} 匝")
    if u1v is not None:
        bits.append(f"U₁={_fmt_num(float(u1v))} V")
    if u2v is not None:
        bits.append(f"U₂={_fmt_num(float(u2v))} V")
    extra = f"（{'，'.join(bits)}）" if bits else ""

    # Cleanly closed primary circuit (AC source on left) & closed secondary circuit (load R on right)
    primary_coil = "M 134,54 " + " ".join(f"A 6,7 0 0 0 134,{54 + (k + 1) * 14}" for k in range(5))
    secondary_coil = "M 206,62 " + " ".join(f"A 6,8 0 0 1 206,{62 + (k + 1) * 16}" for k in range(4))
    body = (
        # Iron core (laminated frame)
        '<rect x="136" y="42" width="68" height="96" rx="2" fill="#e2e8f0" stroke="#0f172a" stroke-width="2"/>'
        '<rect x="152" y="58" width="36" height="64" fill="#ffffff" stroke="#0f172a" stroke-width="1.5"/>'
        # Primary loop fully wired to AC source at x=66
        '<polyline points="134,54 66,54 66,76" fill="none" stroke="#0369a1" stroke-width="1.8"/>'
        '<polyline points="66,104 66,124 134,124" fill="none" stroke="#0369a1" stroke-width="1.8"/>'
        f'<path d="{primary_coil}" fill="none" stroke="#0369a1" stroke-width="2.2"/>'
        '<circle cx="66" cy="90" r="14" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>'
        '<text x="66" y="95" text-anchor="middle" font-size="14" font-weight="bold">~</text>'
        # Secondary loop fully wired to resistor R at x=270
        '<polyline points="206,62 270,62 270,74" fill="none" stroke="#0f766e" stroke-width="1.8"/>'
        '<polyline points="270,112 270,126 206,126" fill="none" stroke="#0f766e" stroke-width="1.8"/>'
        f'<path d="{secondary_coil}" fill="none" stroke="#0f766e" stroke-width="2.2"/>'
        '<rect x="261" y="74" width="18" height="38" fill="#fef3c7" stroke="#0f172a" stroke-width="1.6"/>'
        '<text x="287" y="97" font-size="11.5" font-weight="bold">R</text>'
        f'<text x="128" y="34" text-anchor="end" font-size="10.5" font-weight="bold" fill="#0369a1">{_esc(lab1)}</text>'
        f'<text x="212" y="34" text-anchor="start" font-size="10.5" font-weight="bold" fill="#0f766e">{_esc(lab2)}</text>'
        '<text x="170" y="166" text-anchor="middle" font-size="10" fill="#475569">理想变压器：U₁/U₂ = n₁/n₂，P₁ = P₂</text>'
    )
    cap = f"图：理想变压器原副线圈与负载电路示意图{extra}"
    return _svg_wrap(body), cap


# ==================== Phase-2 Precision Diagram Builders ====================


def _fig_convex_lens(stem: str, params: dict | None = None) -> tuple[str, str]:
    """Convex lens ray diagram computed live from u and f (1/u + 1/v = 1/f), strictly bounded inside viewBox."""
    params = params or {}
    u = max(0.5, float(params.get("u", _num_from(stem, [r"u\s*=\s*([\d.]+)", r"物距[^0-9]*([\d.]+)"], 30))))
    f = max(0.5, float(params.get("f", _num_from(stem, [r"f\s*=\s*([\d.]+)", r"焦距[^0-9]*([\d.]+)"], 10))))
    lens_x, axis_y, h_obj = 168.0, 98.0, 26.0
    asks_v = any(k in (stem or "") for k in ("求像距", "像距 v"))

    if abs(u - f) < 1e-6:
        v = None
        kind = "不成像（折射光平行射出）"
        scale = min(4.2, 120.0 / max(u, f, 1e-6))
    else:
        v = u * f / (u - f)
        if v > 0:
            size = "等大" if abs(u - 2 * f) < 1e-6 else ("放大" if f < u < 2 * f else "缩小")
            kind = f"成倒立、{size}的实像"
        else:
            kind = "成正立、放大的虚像"
        scale = min(4.2, 124.0 / max(u, abs(v), 1e-6), 60.0 / max(f, 1e-6))
        scale = max(scale, 0.5)

    x_obj = max(28.0, lens_x - u * scale)
    y_tip = axis_y - h_obj
    f_left = max(22.0, lens_x - f * scale)
    f_right = min(318.0, lens_x + f * scale)

    parts = [
        f'<line x1="16" y1="{axis_y}" x2="324" y2="{axis_y}" stroke="#64748b" stroke-width="1.1" stroke-dasharray="6 4"/>',
        f'<path d="M {lens_x:.1f},24 Q {lens_x + 14:.1f},{axis_y} {lens_x:.1f},170 Q {lens_x - 14:.1f},{axis_y} {lens_x:.1f},24 Z" '
        'fill="#e0f2fe" stroke="#0369a1" stroke-width="1.7"/>',
        f'<text x="{lens_x:.1f}" y="184" text-anchor="middle" font-size="10" fill="#0369a1">凸透镜 (f={_fmt_num(f)})</text>',
        f'<line x1="{lens_x:.1f}" y1="36" x2="{lens_x:.1f}" y2="160" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 3"/>',
        f'<circle cx="{f_left:.1f}" cy="{axis_y}" r="2.6" fill="#0f172a"/>'
        f'<text x="{f_left:.1f}" y="{axis_y + 15}" text-anchor="middle" font-size="10" fill="#0f172a">F</text>',
        f'<circle cx="{f_right:.1f}" cy="{axis_y}" r="2.6" fill="#0f172a"/>'
        f'<text x="{f_right:.1f}" y="{axis_y + 15}" text-anchor="middle" font-size="10" fill="#0f172a">F′</text>',
        # Object arrow
        f'<line x1="{x_obj:.1f}" y1="{axis_y}" x2="{x_obj:.1f}" y2="{y_tip:.1f}" stroke="#0f172a" stroke-width="2.2" marker-end="url(#arr)"/>',
        f'<text x="{x_obj:.1f}" y="{y_tip - 6:.1f}" text-anchor="middle" font-size="10" fill="#0f172a">物</text>',
        f'<text x="{(x_obj + lens_x) / 2:.1f}" y="{axis_y + 28}" text-anchor="middle" font-size="9.5" fill="#475569">u={_fmt_num(u)}</text>',
    ]
    if v is None:
        slope = h_obj / max(lens_x - x_obj, 1.0)
        y_end = min(172.0, axis_y + slope * (312 - lens_x))
        parts += [
            f'<line x1="{x_obj:.1f}" y1="{y_tip:.1f}" x2="{lens_x:.1f}" y2="{y_tip:.1f}" stroke="#be123c" stroke-width="1.6"/>',
            f'<line x1="{lens_x:.1f}" y1="{y_tip:.1f}" x2="312" y2="{y_end:.1f}" stroke="#be123c" stroke-width="1.6" marker-end="url(#arr-rose)"/>',
            f'<line x1="{x_obj:.1f}" y1="{y_tip:.1f}" x2="312" y2="{y_end:.1f}" stroke="#0f766e" stroke-width="1.4"/>',
            '<text x="242" y="54" font-size="10" fill="#be123c">折射光平行射出</text>',
        ]
    elif v > 0:
        # Real inverted image on the right
        x_img = min(312.0, lens_x + v * scale)
        h_img = max(-62.0, min(62.0, -(v / u) * h_obj))
        y_img = axis_y - h_img
        parts += [
            f'<line x1="{x_obj:.1f}" y1="{y_tip:.1f}" x2="{lens_x:.1f}" y2="{y_tip:.1f}" stroke="#be123c" stroke-width="1.6"/>',
            f'<line x1="{lens_x:.1f}" y1="{y_tip:.1f}" x2="{x_img:.1f}" y2="{y_img:.1f}" stroke="#be123c" stroke-width="1.6"/>',
            f'<line x1="{x_obj:.1f}" y1="{y_tip:.1f}" x2="{x_img:.1f}" y2="{y_img:.1f}" stroke="#0f766e" stroke-width="1.5"/>',
            f'<line x1="{x_img:.1f}" y1="{axis_y}" x2="{x_img:.1f}" y2="{y_img:.1f}" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-rose)"/>',
            f'<text x="{x_img:.1f}" y="{min(176.0, y_img + 15):.1f}" text-anchor="middle" font-size="10" fill="#be123c">实像</text>',
        ]
        if not asks_v:
            parts.append(f'<text x="{(lens_x + x_img) / 2:.1f}" y="{axis_y - 8}" text-anchor="middle" font-size="9.5" fill="#475569">v={v:.1f}</text>')
    else:
        # Virtual upright magnified image on the LEFT: real rays go right, dashed extensions meet at virtual image
        x_img = max(24.0, lens_x + v * scale)
        h_img = min(64.0, (abs(v) / u) * h_obj)
        y_img = axis_y - h_img
        # Real ray 1: (x_obj, y_tip) -> (lens_x, y_tip) -> through F' to right edge
        slope1 = (axis_y - y_tip) / max(f_right - lens_x, 1.0)
        r1_end_y = min(168.0, y_tip + slope1 * (308.0 - lens_x))
        # Real ray 2: (x_obj, y_tip) -> through (lens_x, axis_y) to right
        slope2 = (axis_y - y_tip) / max(lens_x - x_obj, 1.0)
        r2_end_y = min(168.0, axis_y + slope2 * (308.0 - lens_x))
        parts += [
            f'<line x1="{x_obj:.1f}" y1="{y_tip:.1f}" x2="{lens_x:.1f}" y2="{y_tip:.1f}" stroke="#be123c" stroke-width="1.6"/>',
            f'<line x1="{lens_x:.1f}" y1="{y_tip:.1f}" x2="308" y2="{r1_end_y:.1f}" stroke="#be123c" stroke-width="1.6" marker-end="url(#arr-rose)"/>',
            f'<line x1="{x_obj:.1f}" y1="{y_tip:.1f}" x2="308" y2="{r2_end_y:.1f}" stroke="#0f766e" stroke-width="1.5" marker-end="url(#arr-teal)"/>',
            # Backward dashed extensions to virtual image
            f'<line x1="{lens_x:.1f}" y1="{y_tip:.1f}" x2="{x_img:.1f}" y2="{y_img:.1f}" stroke="#be123c" stroke-width="1.2" stroke-dasharray="4 3"/>',
            f'<line x1="{x_obj:.1f}" y1="{y_tip:.1f}" x2="{x_img:.1f}" y2="{y_img:.1f}" stroke="#0f766e" stroke-width="1.2" stroke-dasharray="4 3"/>',
            f'<line x1="{x_img:.1f}" y1="{axis_y}" x2="{x_img:.1f}" y2="{y_img:.1f}" stroke="#be123c" stroke-width="2" stroke-dasharray="4 2" marker-end="url(#arr-rose)"/>',
            f'<text x="{x_img:.1f}" y="{max(16.0, y_img - 6):.1f}" text-anchor="middle" font-size="10" fill="#be123c">虚像</text>',
        ]

    caption = f"图：凸透镜成像光路（u={_fmt_num(u)} cm，f={_fmt_num(f)} cm，v={f'{v:.1f}' if v is not None else '∞'} cm，{kind}）"
    return _svg_wrap("".join(parts), 340, 190), caption


def _fig_refraction(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    n = max(1.01, float(params.get("n", _num_from(stem, [r"折射率[^0-9]*([\d.]+)", r"n\s*=\s*([\d.]+)"], 1.5))))
    inc = max(10.0, min(80.0, float(params.get("i", _num_from(stem, [r"入射角[^0-9]*([\d.]+)", r"i\s*=\s*([\d.]+)"], 45)))))
    sx = math.sin(math.radians(inc)) / n
    tir = sx > 1.0
    refr = None if tir else math.degrees(math.asin(sx))
    ox, oy = 170.0, 102.0
    inc_rad = math.radians(inc)
    ray_len = 86.0
    start = (ox - ray_len * math.sin(inc_rad), oy - ray_len * math.cos(inc_rad))
    refl_end = (ox + 78 * math.sin(inc_rad), oy - 78 * math.cos(inc_rad))

    # Place i label cleanly at half-angle bisector
    i_bis = inc_rad / 2.0
    ix, iy = ox - 42.0 * math.sin(i_bis), oy - 42.0 * math.cos(i_bis)

    parts = [
        f'<rect x="20" y="{oy}" width="300" height="76" fill="#e0f2fe" opacity="0.55"/>',
        f'<line x1="20" y1="{oy}" x2="320" y2="{oy}" stroke="#0f172a" stroke-width="2"/>',
        f'<line x1="{ox}" y1="18" x2="{ox}" y2="176" stroke="#64748b" stroke-width="1.2" stroke-dasharray="5 3"/>',
        '<text x="26" y="34" font-size="10" fill="#475569">空气（n≈1）</text>',
        f'<text x="26" y="146" font-size="10" fill="#0369a1">介质 n={_fmt_num(n)}</text>',
        f'<line x1="{start[0]:.1f}" y1="{start[1]:.1f}" x2="{ox}" y2="{oy}" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>',
        f'<line x1="{ox}" y1="{oy}" x2="{refl_end[0]:.1f}" y2="{refl_end[1]:.1f}" stroke="#64748b" stroke-width="1.4" stroke-dasharray="5 3"/>',
        f'<text x="{max(26.0, start[0] - 8):.1f}" y="{max(20.0, start[1] - 4):.1f}" font-size="10" fill="#be123c">入射光线</text>',
        f'<text x="{min(266.0, refl_end[0] + 6):.1f}" y="{max(20.0, refl_end[1] - 4):.1f}" font-size="10" fill="#475569">反射光线</text>',
        f'<path d="M {ox},{oy - 24} A 24,24 0 0 0 {ox - 24 * math.sin(inc_rad):.1f},{oy - 24 * math.cos(inc_rad):.1f}" fill="none" stroke="#be123c" stroke-width="1.2"/>',
        f'<text x="{ix:.1f}" y="{iy:.1f}" text-anchor="middle" font-size="10" fill="#be123c">i={_fmt_num(inc)}°</text>',
    ]
    if tir:
        parts.append(f'<text x="{ox + 16}" y="148" font-size="11" font-weight="bold" fill="#be123c">发生全反射（无折射光）</text>')
        caption = f"图：光的全反射光路（n={_fmt_num(n)}，入射角 i={_fmt_num(inc)}°，发生全反射）"
    else:
        rr = math.radians(refr)
        rend = (ox + 74 * math.sin(rr), oy + 74 * math.cos(rr))
        r_bis = rr / 2.0
        # Place r label clearly to the right of the refracted ray to avoid any line collision
        rx_lbl = ox + 48.0 * math.sin(rr) + 26.0
        ry_lbl = oy + 48.0 * math.cos(rr)
        parts += [
            f'<line x1="{ox}" y1="{oy}" x2="{rend[0]:.1f}" y2="{rend[1]:.1f}" stroke="#0f766e" stroke-width="2.2" marker-end="url(#arr-teal)"/>',
            f'<path d="M {ox},{oy + 26} A 26,26 0 0 0 {ox + 26 * math.sin(rr):.1f},{oy + 26 * math.cos(rr):.1f}" fill="none" stroke="#0f766e" stroke-width="1.2"/>',
            f'<text x="{rx_lbl:.1f}" y="{ry_lbl:.1f}" font-size="10" fill="#0f766e">r={refr:.1f}°</text>',
            f'<text x="{rend[0] + 10:.1f}" y="{min(174.0, rend[1] + 4):.1f}" font-size="10" fill="#0f766e">折射光线</text>',
        ]
        caption = f"图：光的折射光路（n={_fmt_num(n)}，i={_fmt_num(inc)}°，由 n=sin i/sin r 得 r={refr:.1f}°）"
    return _svg_wrap("".join(parts), 340, 190), caption


def _fig_vernier_caliper(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    text = stem or ""
    precision = 0.05 if ("0.05" in text or "20分度" in text or "20 分度" in text or params.get("precision") == 0.05) else 0.1
    if "reading" in params and "main_mm" not in params:
        val = float(params["reading"])
        main = math.floor(val)
        idx = int(round((val - main) / precision))
    else:
        main = float(params.get("main_mm", _num_from(text, [r"主尺[^0-9]*([\d.]+)", r"读数[^0-9]*([\d.]+)"], 21)))
        if "vernier_idx" in params:
            idx = int(params["vernier_idx"])
        else:
            frac = main - math.floor(main)
            if frac > 1e-6:
                idx = int(round(frac / precision))
                main = math.floor(main)
            else:
                idx = 3
    reading = main + idx * precision
    divs = int(round(1.0 / precision))
    start_cm = max(0, int(main // 10) - 1)
    x0, px_per_mm = 36.0, 5.4
    parts = [
        '<text x="20" y="22" font-size="10" font-weight="bold" fill="#0f172a">主尺（cm）</text>',
        '<rect x="20" y="34" width="300" height="44" fill="#f8fafc" stroke="#0f172a" stroke-width="1.6"/>',
    ]
    for mm in range(0, 51):
        x = x0 + mm * px_per_mm
        if x > 314:
            break
        if mm % 10 == 0:
            h = 18
            parts.append(f'<text x="{x:.1f}" y="48" text-anchor="middle" font-size="9" font-weight="bold" fill="#0f172a">{start_cm + mm // 10}</text>')
        elif mm % 5 == 0:
            h = 13
        else:
            h = 8
        parts.append(f'<line x1="{x:.1f}" y1="78" x2="{x:.1f}" y2="{78 - h}" stroke="#0f172a" stroke-width="0.9"/>')

    # Vernier scale directly below main scale with exact physical pitch (1 - precision) * px_per_mm
    v_offset_mm = max(2.0, min(28.0, main - start_cm * 10 + idx * precision))
    vx = x0 + v_offset_mm * px_per_mm
    v_step = (1.0 - precision) * px_per_mm
    v_width = divs * v_step + 16.0
    parts.append(f'<rect x="{vx - 8:.1f}" y="80" width="{min(320 - (vx - 8), v_width):.1f}" height="34" fill="#ecfeff" stroke="#0f766e" stroke-width="1.5"/>')
    for i in range(divs + 1):
        x = vx + i * v_step
        if x > 316:
            break
        h = 14 if (i % 5 == 0 or i == idx) else 9
        col = "#be123c" if i == idx else "#0f766e"
        sw = 1.4 if i == idx else 0.9
        parts.append(f'<line x1="{x:.1f}" y1="80" x2="{x:.1f}" y2="{80 + h}" stroke="{col}" stroke-width="{sw}"/>')
        if i % (5 if divs <= 10 else 10) == 0:
            parts.append(f'<text x="{x:.1f}" y="109" text-anchor="middle" font-size="8.5" fill="#0f766e">{i}</text>')

    mark_x = vx + idx * v_step
    parts += [
        f'<line x1="{mark_x:.1f}" y1="54" x2="{mark_x:.1f}" y2="118" stroke="#be123c" stroke-width="1.2" stroke-dasharray="3 2"/>',
        f'<text x="20" y="136" font-size="10" fill="#0f766e">游标尺（{divs} 分度，精度 {precision:g} mm，第 {idx} 格对齐）</text>',
        f'<text x="170" y="164" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">读数 = {main:g} mm + {idx}×{precision:g} mm = {reading:.2f} mm</text>',
    ]
    return _svg_wrap("".join(parts), 340, 180), f"图：游标卡尺读数示意图（读数 {reading:.2f} mm）"


def _fig_micrometer(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    text = stem or ""
    if "reading" in params and "fixed_mm" not in params:
        val = float(params["reading"])
        fixed = math.floor(val * 2.0) / 2.0
        thimble = int(round((val - fixed) * 100))
    else:
        fixed = float(params.get("fixed_mm", _num_from(text, [r"固定刻度[^0-9]*([\d.]+)"], 5.5)))
        thimble = int(params.get("thimble_div", _num_from(text, [r"可动刻度[^0-9]*([\d.]+)"], 23)))
    reading = fixed + thimble * 0.01

    parts = [
        '<text x="26" y="24" font-size="10" font-weight="bold" fill="#0f172a">固定刻度（mm，含 0.5 mm 半刻度）</text>',
        '<text x="212" y="42" font-size="9.5" font-weight="bold" fill="#0369a1">可动刻度（0.01 mm/格）</text>',
        # Sleeve (fixed scale)
        '<rect x="26" y="68" width="184" height="44" rx="5" fill="#f8fafc" stroke="#0f172a" stroke-width="1.8"/>',
        '<line x1="26" y1="90" x2="210" y2="90" stroke="#0f172a" stroke-width="1.2"/>',
        # Thimble (movable scale)
        '<rect x="206" y="52" width="84" height="76" rx="8" fill="#e0f2fe" stroke="#0369a1" stroke-width="1.8"/>',
        '<rect x="290" y="66" width="24" height="48" rx="4" fill="#cbd5e1" stroke="#0f172a" stroke-width="1.5"/>',
    ]
    # Fixed ticks cleanly separated from top label (numbers at y=60, ticks at y=68..90 and 90..102)
    for i in range(0, 13):
        x = 42 + i * 13
        if x > 202:
            break
        if i % 2 == 0:
            parts.append(f'<line x1="{x}" y1="74" x2="{x}" y2="90" stroke="#0f172a" stroke-width="1.1"/>')
            parts.append(f'<text x="{x}" y="62" text-anchor="middle" font-size="9" font-weight="bold" fill="#0f172a">{i // 2}</text>')
        else:
            parts.append(f'<line x1="{x}" y1="90" x2="{x}" y2="103" stroke="#475569" stroke-width="1"/>')

    # Thimble scale centered on reading
    base_div = (thimble // 5) * 5
    for k in range(-4, 5):
        y = 90 - k * 7.2
        div_val = (base_div + k) % 50
        w = 18 if div_val % 5 == 0 else 11
        parts.append(f'<line x1="206" y1="{y:.1f}" x2="{206 + w}" y2="{y:.1f}" stroke="#0369a1" stroke-width="1"/>')
        if div_val % 5 == 0:
            parts.append(f'<text x="230" y="{y + 3:.1f}" font-size="8.5" fill="#0369a1">{div_val}</text>')

    parts += [
        '<line x1="186" y1="90" x2="204" y2="90" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>',
        f'<text x="170" y="162" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">读数 = {fixed:g} mm + {thimble}×0.01 mm = {reading:.3f} mm</text>',
    ]
    return _svg_wrap("".join(parts), 340, 180), f"图：螺旋测微器读数示意图（读数 {reading:.3f} mm）"


def _fig_multimeter(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    text = stem or ""
    reading = float(params.get("reading", params.get("value", _num_from(text, [r"(?:读数|示数)[^0-9]*([\d.]+)"], 7.5))))
    full = float(params.get("range", max(15.0, reading * 2.0 if reading > 15 else 15.0)))
    kind = str(params.get("kind", "电阻" if "电阻" in text else "直流电压"))
    frac = max(0.0, min(1.0, reading / max(full, 1e-6)))
    cx, cy, rad = 170.0, 144.0, 96.0
    angle = math.pi * (1.0 - frac)
    px, py = cx + (rad - 12) * math.cos(angle), cy - (rad - 12) * math.sin(angle)
    parts = [
        '<rect x="30" y="14" width="280" height="164" rx="12" fill="#f8fafc" stroke="#0f172a" stroke-width="2"/>',
        f'<path d="M {cx - rad},{cy} A {rad},{rad} 0 0 1 {cx + rad},{cy}" fill="none" stroke="#0f172a" stroke-width="2"/>',
        f'<text x="{cx - rad - 8:.1f}" y="{cy + 4}" text-anchor="end" font-size="10" font-weight="bold" fill="#0f172a">0</text>',
        f'<text x="{cx + rad + 8:.1f}" y="{cy + 4}" text-anchor="start" font-size="10" font-weight="bold" fill="#0f172a">{_fmt_num(full)}</text>',
        f'<text x="{cx}" y="{cy - rad - 10:.1f}" text-anchor="middle" font-size="10" fill="#475569">{_fmt_num(full / 2)}（表盘均匀刻度）</text>',
    ]
    for k in range(11):
        a = math.pi * (1.0 - k / 10)
        tick_in = rad - (10 if k % 5 == 0 else 6)
        x1, y1 = cx + tick_in * math.cos(a), cy - tick_in * math.sin(a)
        x2, y2 = cx + rad * math.cos(a), cy - rad * math.sin(a)
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#0f172a" stroke-width="1.2"/>')
    parts += [
        f'<line x1="{cx}" y1="{cy}" x2="{px:.1f}" y2="{py:.1f}" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-rose)"/>',
        f'<circle cx="{cx}" cy="{cy}" r="6" fill="#0f172a"/>',
        f'<text x="170" y="168" text-anchor="middle" font-size="10.5" font-weight="bold">读数为 {_fmt_num(reading)}（满量程 {_fmt_num(full)}，{_esc(kind)}）</text>',
    ]
    return _svg_wrap("".join(parts), 340, 190), f"图：多用电表表盘读数示意图（{kind}量程 {_fmt_num(full)}，读数 {_fmt_num(reading)}）"


def _fig_gas_apparatus(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    gas = (
        str(params.get("gas", ""))
        .replace("₂", "2")
        .replace("₃", "3")
        .strip()
        .upper()
    )
    if not gas:
        text = stem or ""
        if "氯气" in text or "Cl₂" in text or "Cl2" in text:
            gas = "CL2"
        elif "氨气" in text or "NH₃" in text or "NH3" in text:
            gas = "NH3"
        elif "氧气" in text or "O₂" in text or "O2" in text or "高锰酸钾" in text or "过氧化氢" in text:
            gas = "O2"
        else:
            gas = "CO2"
    info = {
        "CO2": ("稀盐酸 + 大理石", "向上排空气法", "CO₂", "澄清石灰水验满"),
        "O2": ("H₂O₂ + MnO₂", "向上排空气法", "O₂", "带火星木条验满"),
        "CL2": ("MnO₂ + 浓盐酸(△)", "向上排空气法", "Cl₂", "NaOH 尾气吸收"),
        "NH3": ("NH₄Cl + Ca(OH)₂(△)", "向下排空气法", "NH₃", "防倒吸吸收"),
    }.get(gas, ("反应物", "向上排空气法", gas, "尾气处理"))

    # Clean conical flask + deep delivery tube reaching near bottom (upward) or through open bottom to top (downward)
    parts = [
        # Conical generator flask
        '<path d="M 52,60 L 76,60 L 76,90 L 106,144 Q 108,154 96,154 L 32,154 Q 20,154 22,144 L 52,90 Z" fill="#f0f9ff" stroke="#0f172a" stroke-width="1.8"/>',
        '<path d="M 30,122 L 98,122 L 106,144 Q 108,154 96,154 L 32,154 Q 20,154 22,144 Z" fill="#bae6fd" opacity="0.75"/>',
        '<rect x="54" y="54" width="20" height="10" rx="1" fill="#cbd5e1" stroke="#0f172a" stroke-width="1.4"/>',
        f'<text x="64" y="174" text-anchor="middle" font-size="9.5" fill="#0f172a">{_esc(info[0])}</text>',
    ]
    if gas == "NH3":
        # Downward air displacement: inverted bottle open at bottom; tube routes under and enters upward into top of bottle
        parts += [
            '<path d="M 156,142 L 156,52 Q 156,44 164,44 L 204,44 Q 212,44 212,52 L 212,142" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>',
            '<path d="M 64,54 L 64,34 L 128,34 L 128,154 L 176,154 L 176,58" fill="none" stroke="#0f172a" stroke-width="2"/>',
            f'<text x="194" y="102" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#0369a1">{_esc(info[2])}</text>',
            f'<text x="184" y="174" text-anchor="middle" font-size="9.5" fill="#475569">{_esc(info[1])}</text>',
            # Inverted funnel anti-suckback beaker connected from open bottle mouth
            '<path d="M 196,140 L 196,154 L 236,154 L 236,96 L 274,96 L 274,104" fill="none" stroke="#0f172a" stroke-width="1.6"/>',
            '<polygon points="256,120 292,120 274,104" fill="none" stroke="#0f172a" stroke-width="1.6"/>',
            '<path d="M 248,120 L 248,154 L 300,154 L 300,120" fill="#e0f2fe" stroke="#0f172a" stroke-width="1.6"/>',
            f'<text x="274" y="174" text-anchor="middle" font-size="9.5" fill="#0f172a">{_esc(info[3])}</text>',
        ]
    else:
        # Upward air displacement: upright bottle with delivery tube reaching near bottom (y=142) + vent tube from top stopper
        parts += [
            '<rect x="154" y="68" width="58" height="86" rx="4" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/>',
            '<rect x="166" y="62" width="34" height="10" rx="1" fill="#cbd5e1" stroke="#0f172a" stroke-width="1.4"/>',
            # Long inlet tube down to near bottom
            '<path d="M 64,54 L 64,34 L 176,34 L 176,144" fill="none" stroke="#0f172a" stroke-width="2"/>',
            f'<text x="193" y="114" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#0369a1">{_esc(info[2])}</text>',
            f'<text x="183" y="174" text-anchor="middle" font-size="9.5" fill="#475569">{_esc(info[1])}</text>',
            # Short outlet tube from top stopper to tail beaker
            '<path d="M 192,62 L 192,38 L 274,38 L 274,142" fill="none" stroke="#0f172a" stroke-width="1.8"/>',
            '<path d="M 248,112 L 248,154 L 300,154 L 300,112" fill="#fef3c7" stroke="#0f172a" stroke-width="1.6"/>',
            '<line x1="248" y1="126" x2="300" y2="126" stroke="#d97706" stroke-width="1.2"/>',
            f'<text x="274" y="174" text-anchor="middle" font-size="9.5" fill="#0f172a">{_esc(info[3])}</text>',
        ]
    caption = f"图：{info[2]} 的实验室制取与收集装置（{info[0]}；{info[1]}；{info[3]}）"
    return _svg_wrap("".join(parts), 340, 190), caption


def _fig_organic_skeletal(stem: str, params: dict | None = None) -> tuple[str, str]:
    """Exact textbook skeletal / structural formulas with chemically valid 120° bond angles & atom junctions."""
    params = params or {}
    text = stem or ""
    mol = str(params.get("molecule", params.get("name", ""))).lower()
    if not mol or mol not in ("benzene", "ethyl_acetate", "acetic_acid", "ethene", "methane", "ethanol"):
        merged = text + " " + mol
        if "苯" in merged or "benzene" in merged.lower():
            mol = "benzene"
        elif "乙酸乙酯" in merged or "ethyl" in merged.lower() or "酯化" in merged:
            mol = "ethyl_acetate"
        elif "乙酸" in merged or "acetic" in merged.lower():
            mol = "acetic_acid"
        elif "乙烯" in merged or "ethene" in merged.lower():
            mol = "ethene"
        elif "甲烷" in merged or "methane" in merged.lower():
            mol = "methane"
        else:
            mol = "ethanol"

    if mol == "benzene":
        cx, cy, r = 170.0, 90.0, 46.0
        pts = [f"{cx + r * math.cos(math.radians(60 * k - 30)):.1f},{cy + r * math.sin(math.radians(60 * k - 30)):.1f}" for k in range(6)]
        body = (
            f'<polygon points="{" ".join(pts)}" fill="#f0fdfa" stroke="#0f172a" stroke-width="2"/>'
            f'<circle cx="{cx}" cy="{cy}" r="26" fill="none" stroke="#0f766e" stroke-width="1.6"/>'
            '<text x="170" y="166" text-anchor="middle" font-size="11" fill="#0f766e">苯环（C₆H₆，平面正六边形）</text>'
        )
        return _svg_wrap(body), "图：苯的键线式/环状结构示意图"

    if mol == "ethene":
        body = (
            '<line x1="126" y1="86" x2="214" y2="86" stroke="#0f172a" stroke-width="2.2"/>'
            '<line x1="126" y1="95" x2="214" y2="95" stroke="#0f766e" stroke-width="2.2"/>'
            '<text x="108" y="95" text-anchor="middle" font-size="13" font-weight="bold" fill="#0f172a">CH₂</text>'
            '<text x="234" y="95" text-anchor="middle" font-size="13" font-weight="bold" fill="#0f172a">CH₂</text>'
            '<text x="170" y="148" text-anchor="middle" font-size="11" fill="#0f766e">乙烯 CH₂=CH₂（平面结构，键角 120°）</text>'
        )
        return _svg_wrap(body), "图：乙烯碳碳双键键线式示意图"

    if mol == "methane":
        # True 3D tetrahedral CH4 with wedge & dashed bonds + explicit C and H atoms
        body = (
            '<line x1="170" y1="92" x2="170" y2="42" stroke="#0f172a" stroke-width="2"/>'
            '<line x1="170" y1="92" x2="226" y2="112" stroke="#0f172a" stroke-width="2"/>'
            '<polygon points="170,92 122,126 114,116" fill="#0f172a"/>'
            '<line x1="170" y1="92" x2="128" y2="74" stroke="#64748b" stroke-width="1.8" stroke-dasharray="4 3"/>'
            '<circle cx="170" cy="92" r="11" fill="#ffffff"/>'
            '<text x="170" y="97" text-anchor="middle" font-size="13" font-weight="bold">C</text>'
            '<text x="170" y="34" text-anchor="middle" font-size="12" font-weight="bold" fill="#0f766e">H</text>'
            '<text x="236" y="118" font-size="12" font-weight="bold" fill="#0f766e">H</text>'
            '<text x="108" y="132" text-anchor="middle" font-size="12" font-weight="bold" fill="#0f766e">H</text>'
            '<text x="118" y="74" text-anchor="end" font-size="12" font-weight="bold" fill="#64748b">H</text>'
            '<text x="170" y="168" text-anchor="middle" font-size="10.5" fill="#0f766e">甲烷 CH₄（正四面体结构，键角 109°28′）</text>'
        )
        return _svg_wrap(body), "图：甲烷正四面体结构示意图"

    if mol == "acetic_acid":
        # CH3(82,124) -- C(138,94) (=O at 138,44) -- OH(194,124)
        body = (
            '<line x1="88" y1="122" x2="142" y2="92" stroke="#0f172a" stroke-width="2.2"/>'
            '<line x1="138" y1="92" x2="138" y2="48" stroke="#0f172a" stroke-width="2"/>'
            '<line x1="146" y1="92" x2="146" y2="48" stroke="#0f766e" stroke-width="2"/>'
            '<line x1="142" y1="92" x2="196" y2="122" stroke="#0f172a" stroke-width="2.2"/>'
            '<text x="142" y="40" text-anchor="middle" font-size="13" font-weight="bold" fill="#be123c">O</text>'
            '<text x="72" y="132" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#334155">CH₃</text>'
            '<text x="212" y="130" text-anchor="start" font-size="12.5" font-weight="bold" fill="#0f766e">OH</text>'
            '<text x="170" y="172" text-anchor="middle" font-size="10.5" fill="#0f766e">乙酸 CH₃COOH 键线式（含羧基 —COOH）</text>'
        )
        return _svg_wrap(body), "图：乙酸键线式示意图（含 —COOH 羧基）"

    if mol == "ethyl_acetate":
        # Exact CH3(62,124) -- C(118,94) [=O(118,44)] -- O(174,124) -- CH2(230,94) -- CH3(286,124)
        body = (
            '<line x1="66" y1="122" x2="118" y2="94" stroke="#0f172a" stroke-width="2.2"/>'
            '<line x1="114" y1="94" x2="114" y2="48" stroke="#0f172a" stroke-width="2"/>'
            '<line x1="122" y1="94" x2="122" y2="48" stroke="#0f766e" stroke-width="2"/>'
            '<line x1="118" y1="94" x2="174" y2="122" stroke="#0f172a" stroke-width="2.2"/>'
            '<line x1="174" y1="122" x2="230" y2="94" stroke="#0f172a" stroke-width="2.2"/>'
            '<line x1="230" y1="94" x2="282" y2="122" stroke="#0f172a" stroke-width="2.2"/>'
            # White knockout behind ester oxygen so bonds meet O cleanly!
            '<circle cx="174" cy="122" r="10" fill="#ffffff"/>'
            '<text x="174" y="127" text-anchor="middle" font-size="13" font-weight="bold" fill="#be123c">O</text>'
            '<text x="118" y="40" text-anchor="middle" font-size="13" font-weight="bold" fill="#be123c">O</text>'
            '<text x="52" y="132" text-anchor="middle" font-size="10.5" fill="#475569">CH₃</text>'
            '<text x="294" y="132" text-anchor="middle" font-size="10.5" fill="#475569">CH₃</text>'
            '<text x="170" y="172" text-anchor="middle" font-size="10.5" fill="#0f766e">乙酸乙酯 CH₃COOCH₂CH₃ 键线式（含酯基 —COO—）</text>'
        )
        return _svg_wrap(body), "图：乙酸乙酯键线式示意图（含酯基 —COO—）"

    # Ethanol CH3-CH2-OH
    body = (
        '<polyline points="82,126 140,92 198,126" fill="none" stroke="#0f172a" stroke-width="2.4"/>'
        '<text x="214" y="131" text-anchor="start" font-size="13" font-weight="bold" fill="#0f766e">OH</text>'
        '<text x="82" y="144" text-anchor="middle" font-size="10" fill="#475569">CH₃</text>'
        '<text x="140" y="80" text-anchor="middle" font-size="10" fill="#475569">CH₂</text>'
        '<text x="170" y="174" text-anchor="middle" font-size="10" fill="#0f766e">乙醇 CH₃CH₂OH 键线式（拐点与端点为碳，省略 C—H）</text>'
    )
    return _svg_wrap(body), "图：乙醇键线式示意图（含 —OH 羟基）"


def _fig_reflex_arc(stem: str, params: dict | None = None) -> tuple[str, str]:
    """Clean biology reflex arc schematic with symmetric butterfly gray matter and zero text overlap."""
    parts = [
        # Receptor (skin)
        '<path d="M 18,96 Q 34,82 50,96" fill="none" stroke="#0f172a" stroke-width="2"/>',
        '<circle cx="34" cy="86" r="3.5" fill="#be123c"/>',
        '<text x="34" y="114" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#0f172a">感受器</text>',
        # Afferent neuron with dorsal root ganglion
        '<path d="M 34,86 C 64,66 106,62 146,74" fill="none" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>',
        '<ellipse cx="86" cy="68" rx="11" ry="6.5" fill="#ffe4e6" stroke="#be123c" stroke-width="1.5"/>',
        '<text x="86" y="48" text-anchor="middle" font-size="9.5" fill="#be123c">传入神经(神经节)</text>',
        # Spinal cord oval + symmetric butterfly H-shaped gray matter
        '<rect x="140" y="42" width="66" height="86" rx="22" fill="#f8fafc" stroke="#0f172a" stroke-width="1.8"/>',
        '<path d="M 156,58 Q 168,78 173,78 Q 178,78 190,58 Q 186,85 190,112 Q 178,92 173,92 Q 168,92 156,112 Q 160,85 156,58 Z" fill="#fecdd3" stroke="#e11d48" stroke-width="1"/>',
        '<text x="173" y="30" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#0f172a">神经中枢(脊髓灰质)</text>',
        # Efferent neuron to effector
        '<path d="M 186,100 C 216,110 240,112 268,108" fill="none" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>',
        '<text x="234" y="130" text-anchor="middle" font-size="9.5" fill="#0f766e">传出神经</text>',
        # Effector muscle
        '<path d="M 272,96 Q 298,84 322,102 Q 298,120 272,114 Z" fill="#fecdd3" stroke="#be123c" stroke-width="1.6"/>',
        '<text x="296" y="136" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#be123c">效应器(肌肉)</text>',
        '<text x="170" y="172" text-anchor="middle" font-size="9.5" fill="#475569">传导路径：感受器 → 传入神经 → 神经中枢 → 传出神经 → 效应器</text>',
    ]
    return _svg_wrap("".join(parts), 340, 190), "图：反射弧结构模式图（感受器→传入神经→神经中枢→传出神经→效应器）"


def _fig_solid_coords(stem: str, params: dict | None = None) -> tuple[str, str]:
    """True 3D oblique-projection right-handed coordinate cube: x strictly along DA, y along DC, z along DD₁."""
    # Origin D = (128, 114); standard Chinese textbook oblique projection:
    # +x (DA) goes down-left (-0.54, +0.42), +y (DC) goes right (+1.0, 0), +z (DD1) goes straight up (0, -1.0)
    ox, oy = 128.0, 112.0
    L = 78.0

    def p(x: float, y: float, z: float) -> tuple[float, float]:
        return (ox + (-0.54 * x + 1.0 * y) * L, oy + (0.42 * x - 1.0 * z) * L)

    D, A, B, C = p(0, 0, 0), p(1, 0, 0), p(1, 1, 0), p(0, 1, 0)
    D1, A1, B1, C1 = p(0, 0, 1), p(1, 0, 1), p(1, 1, 1), p(0, 1, 1)
    X_end, Y_end, Z_end = p(1.48, 0, 0), p(0, 1.52, 0), p(0, 0, 1.28)

    def ln(u: tuple[float, float], v: tuple[float, float], dashed: bool = False) -> str:
        st = 'stroke="#64748b" stroke-width="1.3" stroke-dasharray="4 3"' if dashed else 'stroke="#0f172a" stroke-width="1.8"'
        return f'<line x1="{u[0]:.1f}" y1="{u[1]:.1f}" x2="{v[0]:.1f}" y2="{v[1]:.1f}" {st}/>'

    parts = [
        # Hidden edges from D (DA, DC, DD1) dashed
        ln(D, A, True), ln(D, C, True), ln(D, D1, True),
        # Visible edges
        ln(A, B), ln(B, C), ln(A, A1), ln(B, B1), ln(C, C1),
        ln(D1, A1), ln(A1, B1), ln(B1, C1), ln(C1, D1),
        # Exact right-handed axes strictly colinear with DA, DC, DD1!
        f'<line x1="{D[0]:.1f}" y1="{D[1]:.1f}" x2="{X_end[0]:.1f}" y2="{X_end[1]:.1f}" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>',
        f'<line x1="{D[0]:.1f}" y1="{D[1]:.1f}" x2="{Y_end[0]:.1f}" y2="{Y_end[1]:.1f}" stroke="#0369a1" stroke-width="2" marker-end="url(#arr-blue)"/>',
        f'<line x1="{D[0]:.1f}" y1="{D[1]:.1f}" x2="{Z_end[0]:.1f}" y2="{Z_end[1]:.1f}" stroke="#be123c" stroke-width="2" marker-end="url(#arr-rose)"/>',
        f'<text x="{X_end[0] - 12:.1f}" y="{X_end[1] + 8:.1f}" font-size="11.5" font-weight="bold" fill="#0f766e">x</text>',
        f'<text x="{Y_end[0] + 6:.1f}" y="{Y_end[1] + 4:.1f}" font-size="11.5" font-weight="bold" fill="#0369a1">y</text>',
        f'<text x="{Z_end[0] - 12:.1f}" y="{Z_end[1] + 4:.1f}" font-size="11.5" font-weight="bold" fill="#be123c">z</text>',
        # Clean non-overlapping vertex labels
        f'<text x="{D[0] - 12:.1f}" y="{D[1] - 4:.1f}" font-size="10.5" font-weight="bold">D</text>',
        f'<text x="{A[0] - 14:.1f}" y="{A[1] + 4:.1f}" font-size="10.5" font-weight="bold">A</text>',
        f'<text x="{B[0] + 6:.1f}" y="{B[1] + 10:.1f}" font-size="10.5" font-weight="bold">B</text>',
        f'<text x="{C[0] + 5:.1f}" y="{C[1] - 5:.1f}" font-size="10.5" font-weight="bold">C</text>',
        f'<text x="{D1[0] - 18:.1f}" y="{D1[1] - 2:.1f}" font-size="10.5" font-weight="bold">D₁</text>',
        f'<text x="{A1[0] - 16:.1f}" y="{A1[1] + 2:.1f}" font-size="10.5" font-weight="bold">A₁</text>',
        f'<text x="{B1[0] + 6:.1f}" y="{B1[1] + 4:.1f}" font-size="10.5" font-weight="bold">B₁</text>',
        f'<text x="{C1[0] + 5:.1f}" y="{C1[1] - 4:.1f}" font-size="10.5" font-weight="bold">C₁</text>',
        '<text x="170" y="182" text-anchor="middle" font-size="9.5" fill="#475569">以 D 为原点，DA、DC、DD₁ 分别为 x、y、z 轴建立空间直角坐标系</text>',
    ]
    return _svg_wrap("".join(parts), 340, 190), "图：正方体 ABCD-A₁B₁C₁D₁ 建系坐标图（D 为原点）"


def _fig_population_curve(stem: str, params: dict | None = None) -> tuple[str, str]:
    parts = [
        '<line x1="48" y1="162" x2="48" y2="22" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>',
        '<line x1="38" y1="154" x2="318" y2="154" stroke="#0f172a" stroke-width="1.6" marker-end="url(#arr)"/>',
        '<path d="M 56,152 C 118,152 134,146 164,112 C 194,78 220,52 296,50" fill="none" stroke="#0f766e" stroke-width="2.4"/>',
        '<line x1="48" y1="50" x2="296" y2="50" stroke="#be123c" stroke-width="1.2" stroke-dasharray="5 3"/>',
        '<text x="302" y="54" font-size="11" font-weight="bold" fill="#be123c">K</text>',
        '<line x1="48" y1="102" x2="298" y2="102" stroke="#64748b" stroke-width="1.1" stroke-dasharray="4 3"/>',
        '<text x="302" y="106" font-size="10" fill="#475569">K/2</text>',
        '<circle cx="174" cy="102" r="3.4" fill="#be123c"/>',
        '<text x="182" y="96" font-size="10" fill="#be123c">增长速率最大</text>',
        '<text x="10" y="18" text-anchor="start" font-size="10">种群数量 N</text>',
        '<text x="314" y="170" text-anchor="end" font-size="10">时间 t</text>',
    ]
    return _svg_wrap("".join(parts), 340, 190), "图：种群“S”形增长曲线（K 为环境容纳量，K/2 时增长速率最大）"


def _fig_circle_line(stem: str, params: dict | None = None) -> tuple[str, str]:
    """Exact circle-line intersection geometry: half_chord = sqrt(R^2 - dpx^2)."""
    params = params or {}
    r = params.get("r")
    d = params.get("d")
    text = stem or ""
    r_disp: str | None = None
    if r is None:
        m = re.search(r"x(?:\^2|²)\s*\+\s*y(?:\^2|²)\s*=\s*(\d+)", text)
        if m:
            r2 = float(m.group(1))
            r = math.sqrt(r2)
            r_disp = _fmt_rad(r2)
        else:
            r = _num_from(text, [r"半径[^0-9]*([\d.]+)"], 5.0)
    if d is None:
        m = re.search(r"(-?\d*)x\s*([+-]\s*\d*)y\s*([+-]\s*\d+)?\s*=\s*0", text)
        if m:
            def _coef(s: str, default: float) -> float:
                s = (s or "").replace(" ", "")
                if s in ("", "+"):
                    return default
                if s == "-":
                    return -default
                return float(s)
            a = _coef(m.group(1), 1.0)
            b = _coef(m.group(2), 1.0)
            c = float((m.group(3) or "0").replace(" ", "")) if m.group(3) else 0.0
            if a * a + b * b > 0:
                d = abs(c) / math.sqrt(a * a + b * b)
        if d is None:
            d = _num_from(text, [r"距离[^0-9]*([\d.]+)"], round(r * 0.4, 1))
    r = max(1.0, float(r))
    d = max(0.0, float(d))
    r_str = r_disp or _fmt_num(r)
    d_str = _fmt_num(d)

    cx, cy, R = 160.0, 92.0, 58.0
    dpx = min(R + 24.0, (d / r) * R)
    ly = cy + dpx
    # EXACT Pythagorean chord half-length: sqrt(R^2 - dpx^2)
    half = math.sqrt(max(R * R - dpx * dpx, 0.0)) if d < r else 0.0

    parts = [
        f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="#f8fafc" stroke="#0f172a" stroke-width="2"/>',
        f'<circle cx="{cx}" cy="{cy}" r="2.8" fill="#0f172a"/>',
        f'<text x="{cx - 13}" y="{cy + 4}" font-size="11" font-weight="bold">O</text>',
        f'<line x1="24" y1="{ly:.1f}" x2="316" y2="{ly:.1f}" stroke="#be123c" stroke-width="1.6"/>',
        f'<text x="322" y="{ly + 4:.1f}" font-size="10.5" font-style="italic" fill="#be123c">l</text>',
        f'<line x1="{cx}" y1="{cy}" x2="{cx}" y2="{ly:.1f}" stroke="#0f766e" stroke-width="1.7" stroke-dasharray="4 3"/>',
        f'<text x="{cx - 6}" y="{(cy + ly) / 2 + 4:.1f}" text-anchor="end" font-size="10" fill="#0f766e">d={_esc(d_str)}</text>',
    ]
    if d < r:
        x1, x2 = cx - half, cx + half
        parts += [
            # Highlighted chord strictly between the two circle intersection points!
            f'<line x1="{x1:.1f}" y1="{ly:.1f}" x2="{x2:.1f}" y2="{ly:.1f}" stroke="#be123c" stroke-width="3"/>',
            f'<circle cx="{x1:.1f}" cy="{ly:.1f}" r="3" fill="#be123c"/>',
            f'<circle cx="{x2:.1f}" cy="{ly:.1f}" r="3" fill="#0369a1"/>',
            f'<line x1="{cx}" y1="{cy}" x2="{x2:.1f}" y2="{ly:.1f}" stroke="#0369a1" stroke-width="1.6"/>',
            f'<text x="{(cx + x2) / 2 + 8:.1f}" y="{(cy + ly) / 2 - 4:.1f}" font-size="10" font-weight="bold" fill="#0369a1">r={_esc(r_str)}</text>',
            f'<polyline points="{cx},{ly - 10:.1f} {cx + 10},{ly - 10:.1f} {cx + 10},{ly:.1f}" fill="none" stroke="#0f766e" stroke-width="1"/>',
        ]
        caption = f"图：圆 O（r={r_str}）与直线 l 相交，圆心到直线距离 d={d_str}（弦心距构造直角三角形）"
    elif abs(d - r) < 1e-6:
        parts.append(f'<circle cx="{cx}" cy="{ly:.1f}" r="3" fill="#be123c"/>')
        caption = f"图：圆 O（r={r_str}）与直线 l 相切（圆心到直线距离 d={d_str}）"
    else:
        parts.append(f'<text x="{cx + 12}" y="{min(182.0, ly + 18):.1f}" font-size="10" fill="#475569">d={_esc(d_str)} &gt; r={_esc(r_str)}，相离</text>')
        caption = f"图：圆 O（r={r_str}）与直线 l 相离（圆心到直线距离 d={d_str}）"
    return _svg_wrap("".join(parts), 340, 190), caption


def _fig_parabola_conic(stem: str, params: dict | None = None) -> tuple[str, str]:
    """Exact parabola y^2 = 2px = (4*f)x in normalized pixel coordinates so P, F, and directrix l satisfy |PF| == |PH|."""
    params = params or {}
    val = float(params.get("four_p", _num_from(stem, [r"y\^2\s*=\s*(\d+)\s*x"], 16)))
    if val <= 0:
        val = 16.0
    p_focus = val / 4.0  # F = (p_focus, 0), directrix x = -p_focus

    # Work directly in pixel focal distance f_px = 34 px so every parabola y^2 = 4*f_px*x fills canvas cleanly!
    ox, oy, f_px = 104.0, 96.0, 34.0
    pts = []
    for y_rel in range(-66, 67, 2):
        x_rel = (y_rel * y_rel) / (4.0 * f_px)
        x = ox + x_rel
        y = oy - y_rel
        if x <= 314:
            pts.append(f"{x:.1f},{y:.1f}")

    fx, fy = ox + f_px, oy
    dx_direct = ox - f_px
    # Point P strictly ON the parabola at y_rel = +50 -> x_rel = 2500 / 136 = 18.38? Wait: use y_rel = 64 -> x_rel = 4096/136 = 30.1; let's use f_px=26 so x_rel = 62^2/104 = 37 -> even nicer:
    f_px = 28.0
    pts = []
    for y_rel in range(-68, 69, 2):
        x = ox + (y_rel * y_rel) / (4.0 * f_px)
        y = oy - y_rel
        if x <= 314:
            pts.append(f"{x:.1f},{y:.1f}")
    fx, fy = ox + f_px, oy
    dx_direct = ox - f_px
    py_rel = 58.0
    px = ox + (py_rel * py_rel) / (4.0 * f_px)
    py = oy - py_rel

    parts = [
        f'<line x1="26" y1="{oy}" x2="322" y2="{oy}" stroke="#0f172a" stroke-width="1.4" marker-end="url(#arr)"/>',
        f'<line x1="{ox}" y1="166" x2="{ox}" y2="18" stroke="#0f172a" stroke-width="1.4" marker-end="url(#arr)"/>',
        f'<text x="325" y="{oy + 4}" font-size="10.5" font-style="italic">x</text>',
        f'<text x="{ox - 10}" y="22" font-size="10.5" font-style="italic">y</text>',
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="#0f766e" stroke-width="2.2"/>',
        f'<line x1="{dx_direct:.1f}" y1="22" x2="{dx_direct:.1f}" y2="164" stroke="#be123c" stroke-width="1.5" stroke-dasharray="5 3"/>',
        f'<text x="{dx_direct:.1f}" y="16" text-anchor="middle" font-size="10" fill="#be123c">准线 x=−{_fmt_num(p_focus)}</text>',
        f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="3.2" fill="#0369a1"/>',
        f'<text x="{fx + 6:.1f}" y="{fy + 15:.1f}" font-size="10" font-weight="bold" fill="#0369a1">F({_fmt_num(p_focus)},0)</text>',
        # Exact focal radius PF and perpendicular PH to directrix
        f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{fx:.1f}" y2="{fy:.1f}" stroke="#0369a1" stroke-width="1.6"/>',
        f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{dx_direct:.1f}" y2="{py:.1f}" stroke="#be123c" stroke-width="1.6"/>',
        f'<polyline points="{dx_direct + 8:.1f},{py:.1f} {dx_direct + 8:.1f},{py + 8:.1f} {dx_direct:.1f},{py + 8:.1f}" fill="none" stroke="#be123c" stroke-width="1"/>',
        f'<circle cx="{dx_direct:.1f}" cy="{py:.1f}" r="2.8" fill="#be123c"/>',
        f'<text x="{dx_direct - 12:.1f}" y="{py + 4:.1f}" font-size="10" fill="#be123c">H</text>',
        f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="#0f172a"/>',
        f'<text x="{px + 7:.1f}" y="{py - 4:.1f}" font-size="10.5" font-weight="bold">P</text>',
        '<text x="170" y="182" text-anchor="middle" font-size="9.5" fill="#475569">抛物线定义：|PF| = |PH|（点 P 到准线 l 的距离）</text>',
    ]
    return _svg_wrap("".join(parts), 340, 190), f"图：抛物线 y²={_fmt_num(val)}x 定义转化（F({_fmt_num(p_focus)},0)，准线 x=−{_fmt_num(p_focus)}）"


def _fig_pendulum(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    length = float(params.get("l", _num_from(stem, [r"摆长[^0-9]*([\d.]+)", r"l\s*=\s*([\d.]+)"], 1.0)))
    px, py = 170.0, 28.0
    Lp = 110.0
    ang = math.radians(24)
    bx, by = px + Lp * math.sin(ang), py + Lp * math.cos(ang)
    arc_r = 38.0
    ax, ay = px + arc_r * math.sin(ang), py + arc_r * math.cos(ang)
    body = (
        '<line x1="96" y1="28" x2="244" y2="28" stroke="#0f172a" stroke-width="3"/>'
        + "".join(f'<line x1="{x}" y1="28" x2="{x - 8}" y2="16" stroke="#64748b" stroke-width="1"/>' for x in range(104, 244, 16))
        + f'<line x1="{px}" y1="{py}" x2="{px}" y2="{py + Lp}" stroke="#94a3b8" stroke-width="1.3" stroke-dasharray="5 3"/>'
        + f'<line x1="{px}" y1="{py}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#0f172a" stroke-width="2"/>'
        + f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="11" fill="#0f766e" stroke="#0f172a" stroke-width="1.6"/>'
        + f'<path d="M {px},{py + arc_r} A {arc_r},{arc_r} 0 0 0 {ax:.1f},{ay:.1f}" fill="none" stroke="#be123c" stroke-width="1.3"/>'
        + f'<text x="{px + 10}" y="{py + arc_r + 14}" font-size="11" font-style="italic" fill="#be123c">θ</text>'
        + f'<text x="{(px + bx) / 2 + 16:.1f}" y="{(py + by) / 2 - 2:.1f}" font-size="11" font-weight="bold" fill="#0f766e">l={_fmt_num(length)} m</text>'
        + '<text x="170" y="176" text-anchor="middle" font-size="10" fill="#475569">单摆在小角度下做简谐运动：T = 2π√(l/g)</text>'
    )
    return _svg_wrap(body), f"图：单摆振动模型示意图（摆长 l={_fmt_num(length)} m）"


def _fig_efield_deflection(stem: str, params: dict | None = None) -> tuple[str, str]:
    params = params or {}
    E = params.get("E", "E")
    B = params.get("B")
    if B is not None and "E" not in params:
        body = (
            '<line x1="60" y1="52" x2="288" y2="52" stroke="#0f172a" stroke-width="2.2"/>'
            '<line x1="60" y1="136" x2="288" y2="136" stroke="#0f172a" stroke-width="2.2"/>'
            '<text x="174" y="40" text-anchor="middle" font-size="10.5" fill="#be123c">+ + + + + + +（E）</text>'
            '<text x="174" y="154" text-anchor="middle" font-size="10.5" fill="#0369a1">− − − − − − −</text>'
            + "".join(f'<text x="{x}" y="{y}" font-size="12" fill="#94a3b8">×</text>' for x in range(236, 286, 24) for y in range(72, 130, 24))
            + '<line x1="24" y1="94" x2="130" y2="94" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>'
            + '<text x="46" y="84" font-size="10.5" fill="#0f766e">v₀</text>'
            + f'<text x="292" y="92" text-anchor="end" font-size="10.5" fill="#0369a1">B={_esc(str(B))} T</text>'
            + '<text x="170" y="176" text-anchor="middle" font-size="9.5" fill="#475569">速度选择器：电场力与洛伦兹力平衡，qvB=qE</text>'
        )
        return _svg_wrap(body), f"图：速度选择器/电磁复合场示意图（E、B={B} T）"
    v0 = params.get("v0", "v₀")
    L = params.get("L", "L")
    body = (
        '<line x1="70" y1="58" x2="270" y2="58" stroke="#0f172a" stroke-width="2.4"/>'
        '<line x1="70" y1="138" x2="270" y2="138" stroke="#0f172a" stroke-width="2.4"/>'
        f'<text x="170" y="46" text-anchor="middle" font-size="10.5" fill="#be123c">+ + + + + + +（E={_esc(str(E))} V/m）</text>'
        '<text x="170" y="156" text-anchor="middle" font-size="10.5" fill="#0369a1">− − − − − − −</text>'
        '<line x1="26" y1="82" x2="70" y2="82" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>'
        f'<text x="30" y="72" font-size="10.5" fill="#0f766e">v₀={_esc(str(v0))}</text>'
        '<path d="M 70,82 Q 180,82 248,128" fill="none" stroke="#be123c" stroke-width="2.2"/>'
        f'<text x="170" y="174" text-anchor="middle" font-size="9.5" fill="#475569">板长 L={_esc(str(L))} m，带电粒子在匀强电场中偏转</text>'
    )
    return _svg_wrap(body), f"图：带电粒子在平行板电场中的偏转示意图（E={E} V/m，板长 L={L} m，v₀={v0}）"


def _fig_circle_chord(stem: str, params: dict | None = None) -> tuple[str, str]:
    """Parametric perpendicular-bisector chord diagram (⊙O, chord AB, OD⊥AB, sagitta CD)."""
    params = params or {}
    R = float(params.get("R") or _num_from(stem, [r"R\s*=\s*([\d.]+)", r"半径[^0-9]*([\d.]+)"], 5))
    d = float(params.get("d") or _num_from(stem, [r"OD\s*=\s*([\d.]+)", r"弦心距[^0-9]*([\d.]+)"], 3))
    d = max(0.2 * R, min(0.88 * R, d))
    cx, cy, r_px = 170.0, 92.0, 68.0
    dy = r_px * (d / max(R, 1e-6))
    dx = math.sqrt(max(1.0, r_px * r_px - dy * dy))
    ax, ay = cx - dx, cy + dy
    bx, by = cx + dx, cy + dy
    dx_pt, dy_pt = cx, cy + dy
    cx_pt, cy_pt = cx, cy + r_px
    body = (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_px:.1f}" fill="#f8fafc" stroke="#0f172a" stroke-width="1.9"/>'
        f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#0369a1" stroke-width="2.2"/>'
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx_pt:.1f}" y2="{cy_pt:.1f}" stroke="#0f766e" stroke-width="1.8"/>'
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" stroke="#64748b" stroke-width="1.4" stroke-dasharray="4 3"/>'
        f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{cx_pt:.1f}" y2="{cy_pt:.1f}" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="3 3"/>'
        f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{cx_pt:.1f}" y2="{cy_pt:.1f}" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="3 3"/>'
        f'<rect x="{dx_pt:.1f}" y="{dy_pt - 8:.1f}" width="8" height="8" fill="none" stroke="#0f766e" stroke-width="1.2"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.8" fill="#0f172a"/>'
        f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="2.8" fill="#0369a1"/>'
        f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="2.8" fill="#0369a1"/>'
        f'<circle cx="{dx_pt:.1f}" cy="{dy_pt:.1f}" r="2.6" fill="#0f766e"/>'
        f'<circle cx="{cx_pt:.1f}" cy="{cy_pt:.1f}" r="2.8" fill="#be123c"/>'
        f'<text x="{cx - 10:.1f}" y="{cy - 6:.1f}" font-size="11.5" font-weight="bold" fill="#0f172a">O</text>'
        f'<text x="{ax - 14:.1f}" y="{ay + 4:.1f}" font-size="11.5" font-weight="bold" fill="#0369a1">A</text>'
        f'<text x="{bx + 6:.1f}" y="{by + 4:.1f}" font-size="11.5" font-weight="bold" fill="#0369a1">B</text>'
        f'<text x="{dx_pt + 11:.1f}" y="{dy_pt - 4:.1f}" font-size="11" font-weight="bold" fill="#0f766e">D</text>'
        f'<text x="{cx_pt + 6:.1f}" y="{cy_pt + 13:.1f}" font-size="11.5" font-weight="bold" fill="#be123c">C</text>'
        f'<text x="{(cx + ax) / 2 - 14:.1f}" y="{(cy + ay) / 2 - 4:.1f}" font-size="10.5" fill="#475569">R={_fmt_num(R)}</text>'
        f'<text x="{cx + 6:.1f}" y="{(cy + dy_pt) / 2 + 4:.1f}" font-size="10.5" fill="#0f766e">d={_fmt_num(d)}</text>'
    )
    return _svg_wrap(body), f"图：⊙O 垂径定理示意图（R={_fmt_num(R)}，OD={_fmt_num(d)}，OD⊥AB 于 D，延长 OD 交圆于 C）"


# ==================== Whitelist dispatch ====================

FIGURE_TYPES: dict[str, Any] = {
    "vt_graph": _fig_vt_graph,
    "circle_chord": _fig_circle_chord,
    "mechanics_block": lambda stem, p: _fig_mechanics_block(stem),
    "force_incline": _fig_force_incline,
    "block_pull": _fig_block_pull,
    "blocks_connected": _fig_blocks_connected,
    "projectile": _fig_projectile,
    "circular_motion": _fig_circular_motion,
    "magnetic_field": lambda stem, p: _fig_magnetic_field(stem),
    "efield_deflection": _fig_efield_deflection,
    "em_induction": lambda stem, p: _fig_em_induction(stem),
    "circuit": lambda stem, p: _fig_circuit(stem),
    "buoyancy": lambda stem, p: _fig_buoyancy_or_optics(stem),
    "parabola": lambda stem, p: _fig_parabola(stem),
    "circle_tangent": lambda stem, p: _fig_circle_tangent(stem),
    "inverse_k": lambda stem, p: _fig_hyperbola(stem),
    "ellipse_conic": lambda stem, p: _fig_ellipse_conic(stem),
    "triangle": lambda stem, p: _fig_triangle(stem),
    "elevation_tower": _fig_elevation_tower,
    "electrochem": lambda stem, p: _fig_electrochem(stem),
    "chem_curve": lambda stem, p: _fig_chem_curve(stem),
    "photosynthesis": lambda stem, p: _fig_photosynthesis(stem),
    "pedigree": lambda stem, p: _fig_pedigree(stem),
    "solid_geometry": lambda stem, p: _fig_solid_geometry(stem),
    "wave_shm": _fig_wave_shm,
    "titration_energy": lambda stem, p: _fig_titration_energy(stem),
    "cell_division": lambda stem, p: _fig_cell_division(stem),
    "ecosystem_pyramid": lambda stem, p: _fig_ecosystem_pyramid(stem),
    "transformer_ac": _fig_transformer_ac,
    "transformer": _fig_transformer_ac,
    # Precision figures
    "convex_lens": _fig_convex_lens,
    "refraction": _fig_refraction,
    "vernier_caliper": _fig_vernier_caliper,
    "micrometer": _fig_micrometer,
    "multimeter": _fig_multimeter,
    "gas_apparatus": _fig_gas_apparatus,
    "organic_skeletal": _fig_organic_skeletal,
    "reflex_arc": _fig_reflex_arc,
    "solid_coords": _fig_solid_coords,
    "population_curve": _fig_population_curve,
    "circle_line": _fig_circle_line,
    "parabola_conic": _fig_parabola_conic,
    "pendulum": _fig_pendulum,
}


def _resolve_selector(selector: str, stem: str) -> str | None:
    text = stem or ""
    if selector == "optics_selector":
        if any(k in text for k in ("凸透镜", "透镜", "焦距", "物距", "成像")):
            return "convex_lens"
        if any(k in text for k in ("折射", "全反射", "入射角", "折射率")):
            return "refraction"
        return None
    if selector == "organic_selector":
        if any(k in text for k in ("甲烷", "乙烯", "苯", "乙醇", "乙酸", "乙酸乙酯", "酯化")):
            return "organic_skeletal"
        return None
    return selector


_CONCEPT_JUDGMENT_RE = re.compile(r"下列说法|正确的有|错误的是|正确的是|说法中|下列关于.+说法")

# Explicit strict whitelist: code -> ordered list of (keywords_any, figure_type_or_selector).
# When stem is empty (Knowledge Card preview / capability probe), the first rule is used as textbook schematic.
# When stem is non-empty (actual exam question), keywords_any MUST match so unrelated questions NEVER get wrong figures!
NODE_FIGURE_RULES: dict[str, list[tuple[tuple[str, ...], str]]] = {
    # ---- Math ----
    "JM-08": [(("反比例", "双曲线", "PA\\perp", "矩形", "面积"), "inverse_k")],
    "JM-09": [(("抛物线", "二次函数", "图象", "图像"), "parabola")],
    "JM-10": [(("抛物线", "二次函数", "顶点"), "parabola")],
    "JM-12": [(("三角形", "△", "直角边", "斜边", "勾股"), "triangle")],
    "JM-14": [(("三角形", "△", "Rt", "\\sin", "\\cos", "\\tan"), "triangle")],
    "JM-15": [(("切线",), "circle_tangent"), (("弦", "半径", "圆心", "直径"), "circle_line")],
    "JM-33": [(("切线",), "circle_tangent"), (("弦", "半径", "圆心", "直径"), "circle_line")],
    "JM-34": [(("反比例",), "inverse_k")],
    "JM-35": [(("仰角", "塔高", "测得"), "elevation_tower"), (("直角三角形", "Rt", "三角形", "△"), "triangle")],
    "SM-08": [(("三角形", "△", "余弦定理", "正弦定理"), "triangle")],
    "SM-12": [(("正方体", "长方体", "棱柱", "棱锥"), "solid_coords")],
    "SM-13": [(("正方体", "长方体", "棱柱", "棱锥", "四面体"), "solid_coords")],
    "SM-14": [(("圆心", "直线", "弦长", "x^2+y^2", "半径"), "circle_line")],
    "SM-15": [(("椭圆",), "ellipse_conic")],  # NEVER attach ellipse to hyperbola!
    "SM-16": [(("椭圆",), "ellipse_conic"), (("抛物线",), "parabola_conic")],
    "SM-22": [(("图像", "图象", "曲线", "波形"), "wave_shm")],
    "SM-26": [(("正方体", "长方体", "棱长", "外接球"), "solid_coords")],
    "SM-28": [(("正方体", "长方体", "棱柱", "棱锥", "截面"), "solid_coords")],
    "SM-30": [(("切线",), "circle_tangent"), (("圆", "直线", "弦"), "circle_line")],
    "SM-31": [(("椭圆",), "ellipse_conic")],
    "SM-33": [(("抛物线",), "parabola_conic")],
    # ---- Senior Physics ----
    "SP-01": [(("初速度", "加速度", "刹车", "匀加速", "匀减速", "v-t", "打点"), "vt_graph")],
    "SP-02": [(("斜面", "倾角", "木块", "滑块", "物块"), "mechanics_block")],
    "SP-03": [(("斜面", "轻绳", "连接体", "木板", "滑块", "物块", "木块"), "mechanics_block")],
    "SP-04": [(("平抛", "水平抛出", "水平速度"), "projectile")],
    "SP-05": [(("竖直", "最高点", "最低点", "轻绳", "轻杆", "圆环"), "circular_motion")],
    "SP-07": [(("斜面", "滑块", "轨道"), "mechanics_block")],
    "SP-10": [(("电动势", "内阻", "串联", "并联", "滑动变阻器", "伏安法", "路端电压"), "circuit")],
    "SP-11": [(("磁场", "磁感应强度", "洛伦兹力", "粒子", "速度选择器", "质谱仪"), "magnetic_field")],
    "SP-12": [(("磁场", "速度选择器", "质谱仪", "复合场", "偏转"), "magnetic_field")],
    "SP-13": [(("导轨", "导体棒", "切割磁感线", "匀强磁场"), "em_induction")],
    "SP-14": [(("变压器", "原线圈", "副线圈", "匝"), "transformer_ac")],
    "SP-15": [(("凸透镜", "透镜", "折射", "全反射"), "optics_selector")],
    "SP-20": [(("竖直", "最高点", "最低点", "轻绳", "轻杆"), "circular_motion")],
    "SP-24": [(("单摆", "摆长"), "pendulum")],
    "SP-25": [(("简谐", "横波", "波长", "波形", "波速"), "wave_shm")],
    "SP-26": [(("折射", "入射角", "折射率", "全反射"), "refraction")],
    "SP-28": [(("伏安法", "小灯泡", "待测电阻", "滑动变阻器", "电路"), "circuit")],
    "SP-31": [(("变压器", "原线圈", "副线圈", "输电"), "transformer_ac")],
    # ---- Junior Physics ----
    "JP-01": [(("凸透镜", "透镜", "焦距", "物距", "折射", "入射角"), "optics_selector")],
    "JP-06": [(("浮力", "浸没", "漂浮", "液体压强", "阿基米德"), "buoyancy")],
    "JP-09": [(("串联", "并联", "电路", "滑动变阻器"), "circuit")],
    "JP-10": [(("串联", "并联", "滑动变阻器", "电路"), "circuit")],
    "JP-11": [(("串联", "并联", "滑动变阻器", "电路"), "circuit")],
    "JP-17": [(("凸透镜", "焦距", "物距", "像距"), "convex_lens")],
    "JP-22": [(("浮力", "浸没", "漂浮", "液面"), "buoyancy")],
    "JP-27": [(("串联", "并联", "滑动变阻器", "电路"), "circuit")],
    "JP-28": [(("串联", "并联", "滑动变阻器", "电路"), "circuit")],
    "JP-29": [(("串联", "并联", "滑动变阻器", "电路"), "circuit")],
    "JP-30": [(("串联", "并联", "滑动变阻器", "电路"), "circuit")],
    # ---- Chemistry ----
    "JC-03": [(("制取", "收集", "装置", "排空气", "排水法", "导管"), "gas_apparatus")],
    "JC-04": [(("溶解度曲线", "曲线", "图像"), "chem_curve")],
    "JC-11": [(("制取", "收集", "装置", "排空气", "尾气"), "gas_apparatus")],
    "JC-19": [(("溶解度曲线", "曲线", "图像"), "chem_curve")],
    "JC-22": [(("滴定", "pH曲线", "中和滴定", "突跃"), "titration_energy")],
    "SC-06": [(("平衡", "速率", "曲线", "图像", "平衡点"), "chem_curve")],
    "SC-07": [(("滴定", "pH", "活化能", "焓", "催化剂", "曲线"), "titration_energy")],
    "SC-08": [(("原电池", "电解池", "电极", "离子交换膜", "负极", "正极"), "electrochem")],
    "SC-13": [(("制取", "收集", "装置", "尾气", "氯气"), "gas_apparatus")],
    "SC-15": [(("制取", "收集", "装置", "尾气", "氨气"), "gas_apparatus")],
    "SC-19": [(("平衡", "曲线", "图像"), "chem_curve")],
    "SC-20": [(("平衡", "速率", "曲线", "图像"), "chem_curve")],
    "SC-22": [(("滴定", "突跃", "pH曲线"), "titration_energy")],
    "SC-24": [(("原电池", "电解池", "电极", "离子交换膜"), "electrochem")],
    "SC-25": [(("甲烷", "乙烯", "苯", "乙醇", "乙酸", "乙酸乙酯"), "organic_selector")],
    "SC-26": [(("甲烷", "乙烯", "苯", "乙醇", "乙酸", "乙酸乙酯"), "organic_selector")],
    "SC-27": [(("乙醇", "乙酸", "乙酸乙酯", "酯化"), "organic_selector")],
    "SC-28": [(("乙醇", "乙酸", "乙酸乙酯", "酯化"), "organic_selector")],
    "SC-30": [(("滴定", "突跃", "pH"), "titration_energy")],
    # ---- Biology ----
    "JB-02": [(("光照", "光合", "补偿点", "饱和点", "CO₂"), "photosynthesis")],
    "JB-06": [(("系谱", "家族", "患病", "遗传病"), "pedigree")],
    "JB-07": [(("营养级", "金字塔", "食物链", "能量传递"), "ecosystem_pyramid")],
    "JB-09": [(("有丝分裂", "减数分裂", "染色体", "DNA", "着丝粒"), "cell_division")],
    "SB-03": [(("光照", "光合", "补偿点", "饱和点", "呼吸速率"), "photosynthesis")],
    "SB-04": [(("有丝分裂", "减数分裂", "染色体", "DNA", "着丝粒"), "cell_division")],
    "SB-06": [(("系谱", "家族", "患病", "遗传病"), "pedigree")],
    "SB-11": [(("种群", "S型", "S形", "环境容纳量", "K/2", "K值"), "population_curve")],
    "SB-26": [(("种群", "S型", "S形", "环境容纳量", "K/2", "K值"), "population_curve")],
    "SB-28": [(("营养级", "金字塔", "食物链", "能量传递"), "ecosystem_pyramid")],
}


def resolve_figure_spec(code: str | None, stem: str = "", figure_desc: str | None = None) -> dict[str, Any] | None:
    """Return a strict whitelist figure_spec when the stem truly matches a visual scenario, else None."""
    text = f"{stem or ''} {figure_desc or ''}".strip()
    rules = NODE_FIGURE_RULES.get(code or "")
    if not rules:
        return None

    # Empty stem = textbook schematic / Knowledge Card preview / capability probe
    if not text:
        default_type = rules[0][1]
        if default_type == "optics_selector":
            default_type = "convex_lens"
        elif default_type == "organic_selector":
            default_type = "ethanol"
            return {"type": "organic_skeletal", "params": {"molecule": "ethanol"}, "strict_match": True}
        if default_type in FIGURE_TYPES:
            return {"type": default_type, "params": {}, "strict_match": True}
        return None

    # Never slap an auto-fallback specific figure onto conceptual / judgment multiple-choice questions!
    if _CONCEPT_JUDGMENT_RE.search(text):
        return None

    # Guard against mismatched static equilibrium / unrelated scenarios
    if code == "SP-01" and any(k in text for k in ("光电门", "遮光条", "气垫导轨", "纸带", "打点计时器")):
        return None
    if code == "SP-02" and "两个水平拉力" in text:
        return None
    if code in ("JM-12", "JM-14") and any(k in text for k in ("竹竿", "旗杆", "影长", "楼高")):
        return None
    if code == "SM-30" and "公切线" in text:
        return None

    for keywords, fig_type in rules:
        if keywords and not any(k in text for k in keywords):
            continue
        resolved = _resolve_selector(fig_type, text)
        if resolved and resolved in FIGURE_TYPES:
            return {"type": resolved, "params": {}, "strict_match": True}
    return None


def build_question_figure(
    code: str | None,
    stem: str = "",
    figure_desc: str | None = None,
    figure_spec: dict[str, Any] | None = None,
) -> tuple[str, str] | None:
    """Return (svg_markup, caption) only when a whitelisted figure_spec applies. Never attach unrelated figures."""
    text = f"{stem or ''} {figure_desc or ''}"
    spec = figure_spec or resolve_figure_spec(code, stem, figure_desc)
    if not spec:
        return None
    fig_type = str(spec.get("type") or "")
    fig_type = _resolve_selector(fig_type, text) or fig_type
    fn = FIGURE_TYPES.get(fig_type)
    if fn is None:
        return None
    params = spec.get("params") if isinstance(spec.get("params"), dict) else {}
    try:
        return fn(text, params)
    except Exception:
        return None


# ==================== Adaptive Visual Complexity Sizing ====================

FigureTier = Literal["compact", "standard", "detailed"]

# Simple schematics that only need a concise visual anchor to understand the prompt
COMPACT_FIGURE_TYPES: frozenset[str] = frozenset({
    "triangle",
    "elevation_tower",
    "circle_chord",
    "circle_line",
    "circle_tangent",
    "inverse_k",
    "parabola",
    "parabola_conic",
    "ellipse_conic",
    "solid_coords",
    "solid_geometry",
    "pendulum",
    "block_pull",
    "circular_motion",
    "projectile",
    "refraction",
    "organic_skeletal",
    "buoyancy",
    "ecosystem_pyramid",
    "population_curve",
    "vt_graph",
})

# High-detail / instrument-reading / multi-apparatus / multi-region figures requiring larger print space
DETAILED_FIGURE_TYPES: frozenset[str] = frozenset({
    "vernier_caliper",
    "micrometer",
    "multimeter",
    "gas_apparatus",
    "electrochem",
    "pedigree",
    "cell_division",
    "reflex_arc",
    "magnetic_field",
    "em_induction",
    "blocks_connected",
})

_SVG_TEXT_RE = re.compile(r"<text\b", re.IGNORECASE)
_SVG_SHAPE_RE = re.compile(r"<(?:line|path|circle|rect|polygon|ellipse|polyline)\b", re.IGNORECASE)
_SVG_IMAGE_RE = re.compile(r"<image\b", re.IGNORECASE)
_SVG_VIEWBOX_RE = re.compile(
    r'\bviewBox=["\']\s*[+-]?\d+(?:\.\d+)?[\s,]+[+-]?\d+(?:\.\d+)?[\s,]+(\d+(?:\.\d+)?)[\s,]+(\d+(?:\.\d+)?)\s*["\']',
    re.IGNORECASE,
)
_SVG_DIM_W_RE = re.compile(r'\bwidth=["\'](\d+(?:\.\d+)?)', re.IGNORECASE)
_SVG_DIM_H_RE = re.compile(r'\bheight=["\'](\d+(?:\.\d+)?)', re.IGNORECASE)

_DETAILED_CAPTION_HINTS = (
    "游标卡尺", "螺旋测微器", "多用电表", "表盘", "系谱", "反射弧",
    "原电池", "电解池", "离子交换膜", "制取", "装置", "复合场",
    "速度选择器", "导轨", "分裂", "连接体", "板块叠放",
)
_COMPACT_CAPTION_HINTS = (
    "键线式", "单摆", "切线", "反比例", "金字塔", "v-t", "圆心到直线", "直角三角形",
    "椭圆", "正方体", "长方体", "建系", "立体几何", "平抛", "圆周运动", "折射", "种群",
)


def _svg_aspect_ratio(svg: str = "") -> float:
    """Return width/height aspect ratio of an SVG/embedded image, defaulting to 340/190."""
    markup = svg or ""
    mv = _SVG_VIEWBOX_RE.search(markup)
    if mv:
        w, h = float(mv.group(1)), float(mv.group(2))
        if w > 0 and h > 0:
            return max(0.55, min(3.2, w / h))
    mw = _SVG_DIM_W_RE.search(markup)
    mh = _SVG_DIM_H_RE.search(markup)
    if mw and mh:
        w, h = float(mw.group(1)), float(mh.group(1))
        if w > 0 and h > 0:
            return max(0.55, min(3.2, w / h))
    return 340.0 / 190.0


def classify_figure_tier(
    figure_spec: dict[str, Any] | None = None,
    svg: str = "",
    caption: str = "",
) -> FigureTier:
    """Classify a diagram into compact / standard / detailed based on semantic type and SVG detail density."""
    if isinstance(figure_spec, dict):
        explicit = figure_spec.get("size") or figure_spec.get("tier")
        if explicit in ("compact", "standard", "detailed"):
            return explicit

    markup = svg or ""
    cap = caption or ""

    # Embedded raster photos/scans (e.g., open-bank PNG figures)
    if _SVG_IMAGE_RE.search(markup):
        mw = _SVG_DIM_W_RE.search(markup)
        mh = _SVG_DIM_H_RE.search(markup)
        w = float(mw.group(1)) if mw else 360.0
        h = float(mh.group(1)) if mh else 220.0
        if w >= 420 or (h > 0 and w / h >= 1.9):
            return "detailed"
        if w <= 260:
            return "compact"
        return "standard"

    n_texts = len(_SVG_TEXT_RE.findall(markup))
    n_shapes = len(_SVG_SHAPE_RE.findall(markup))
    fig_type = str((figure_spec or {}).get("type") or "")

    if fig_type in DETAILED_FIGURE_TYPES:
        return "detailed"
    if fig_type in COMPACT_FIGURE_TYPES:
        return "standard" if (n_texts >= 16 or n_shapes >= 36) else "compact"
    if fig_type in FIGURE_TYPES:
        if n_texts >= 14 or n_shapes >= 36 or any(k in cap for k in _DETAILED_CAPTION_HINTS):
            return "detailed"
        return "standard"

    # Legacy / custom SVGs without figure_spec
    if any(k in cap for k in _DETAILED_CAPTION_HINTS) or n_texts >= 14 or n_shapes >= 34:
        return "detailed"
    if any(k in cap for k in _COMPACT_CAPTION_HINTS) or (n_texts <= 7 and n_shapes <= 14):
        return "compact"
    return "standard"


def figure_max_height_mm(tier: str | None, layout: str = "a4_single") -> float:
    """Vertical height cap in mm so square/tall diagrams never dominate half a page."""
    t = tier if tier in ("compact", "standard", "detailed") else "standard"
    if layout == "a4_double":
        return {"compact": 26.0, "standard": 35.0, "detailed": 48.0}[t]
    return {"compact": 30.0, "standard": 42.0, "detailed": 56.0}[t]


def figure_width_pct(tier: str | None, layout: str = "a4_single", svg: str = "") -> int:
    """Column-relative Typst image width (%) adapted to visual detail density, column width, and aspect ratio."""
    t = tier if tier in ("compact", "standard", "detailed") else "standard"
    if layout == "a4_double":
        base_pct = {"compact": 54, "standard": 68, "detailed": 86}[t]
        col_mm = 78.0
    elif layout == "a3_double":
        base_pct = {"compact": 26, "standard": 35, "detailed": 50}[t]
        col_mm = 181.0
    else:
        base_pct = {"compact": 28, "standard": 38, "detailed": 54}[t]
        col_mm = 165.5
    if not svg:
        return base_pct
    aspect = _svg_aspect_ratio(svg)
    max_w_by_h = figure_max_height_mm(t, layout) * aspect
    cap_pct = int(round((max_w_by_h / col_mm) * 100.0))
    floor_pct = 36 if layout == "a4_double" else 18
    return max(floor_pct, min(base_pct, cap_pct))


def figure_width_mm(tier: str | None, column_mm: float, layout: str = "a4_double", svg: str = "") -> float:
    """Physical Word (.docx) image width in mm adapted to visual detail density, column width, and aspect ratio."""
    t = tier if tier in ("compact", "standard", "detailed") else "standard"
    if layout == "a4_double":
        target = {"compact": 42.0, "standard": 53.0, "detailed": 67.0}[t]
        floor_mm = 30.0
        capped = min(target, max(floor_mm, column_mm - 3.0))
    else:
        target = {"compact": 46.0, "standard": 63.0, "detailed": 89.0}[t]
        floor_mm = 34.0
        capped = min(target, max(floor_mm, column_mm - 4.0))
    if not svg:
        return capped
    aspect = _svg_aspect_ratio(svg)
    max_w_by_h = figure_max_height_mm(t, layout) * aspect
    return max(floor_mm, min(capped, round(max_w_by_h, 1)))
