"""Physical sheet geometry shared by Typst exams, keys and answer sheets."""

from typing import Literal

Layout = Literal["a4_single", "a4_double", "a3_double"]
PreviewKind = Literal["student", "key", "sheet"]
SpacingMode = Literal["writing", "compact"]


def normalize_spacing(spacing: str | None) -> SpacingMode:
    return "compact" if spacing == "compact" else "writing"


def resolve_sheet_size(layout: str | None) -> str:
    return "a3" if layout == "a3_double" else "a4"


def page_setup(
    layout: str,
    *,
    key: bool = False,
    sheet: bool = False,
    text_pt: float = 10.5,
    margins_override: tuple[float, float, float, float] | None = None,
) -> str:
    a3 = resolve_sheet_size(layout) == "a3"
    if margins_override is not None:
        margins = margins_override
    elif sheet:
        margins = (12, 13, 14, 14) if a3 else (12, 13, 13, 13)
    elif a3:
        margins = (14, 16, 16 if key else 26, 14)
    else:
        margins = (18, 19, 20 if key else 26.5, 18)
    top, bottom, left, right = margins
    paper = 'paper: "a3", flipped: true' if a3 else 'paper: "a4"'
    bg = []
    if a3:
        bg.append(
            'place(left + top, dx: 210mm, dy: 10mm, line(end: (0pt, 277mm), stroke: (paint: luma(175), thickness: 0.5pt, dash: "dotted")))'
        )
    if sheet:
        for x in [6, 207.5, 409] if a3 else [6, 199]:
            for y in (6, 286):
                bg.append(
                    f"place(left + top, dx: {x}mm, dy: {y}mm, rect(width: 5mm, height: 5mm, fill: black))"
                )
    elif not key:
        bg.append("""
        if calc.odd(counter(page).get().first()) {
          place(left + horizon, dx: 8mm, rotate(-90deg, reflow: true)[
            #text(size: 8.5pt, fill: luma(65))[姓名：#underline[　　　　　]　　班级：#underline[　　　　　]　　准考证号：#underline[　　　　　　　　]]
          ])
          place(left + top, dx: 16mm, dy: 12mm, line(end: (0pt, 261mm), stroke: (paint: luma(110), thickness: 0.7pt, dash: "dashed")))
          place(left + horizon, dx: 18mm, rotate(-90deg, reflow: true)[
            #text(size: 8pt, fill: luma(105))[密 — — — 封 — — — 线 — — — 内 — — — 不 — — — 要 — — — 答 — — — 题]
          ])
        }""")
    # Footers are anchored to the paper, not the asymmetric binding margins.
    label = ("A3" if a3 else "A4") + (" 答题卡" if sheet else "")
    footer = label + " · 第 #calc.ceil(p/2) 张 · #side"
    if a3:
        unit = "面" if sheet else "版"
        for x, expr in ((0, "2*p - 1"), (210, "2*p")):
            bg.append(
                f"place(left + top, dx: {x}mm, dy: 288mm, block(width: 210mm)[#align(center)[第 #({expr}) {unit}]])"
            )
        # Keep the centre registration square clear.
        if sheet:
            footer = "A3 答题卡 · 第 #calc.ceil(p/2) 张 #side"
            bg.append(
                f"place(left + top, dx: 156mm, dy: 288mm, block(width: 48mm)[#align(right)[{footer}]])"
            )
        else:
            bg.append(f"place(center + top, dy: 288mm, [{footer}])")
    else:
        bg.append(
            "place(center + top, dy: 288mm, ["
            + footer
            + "（第 #p 页 / 共 #counter(page).final().first() 页）])"
        )
    return f"""
#set text(font: ("SimSun", "Songti SC", "STSong", "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC"), size: {text_pt}pt, fill: luma(20))
#set page({paper}, margin: (top: {top}mm, bottom: {bottom}mm, left: {left}mm, right: {right}mm),
  background: context {{
    let p = counter(page).get().first()
    let side = if calc.odd(p) [正面] else [背面]
    set text(size: 8pt, fill: luma(105))
    {chr(10).join(bg)}
  }}
)
"""
