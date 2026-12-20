"""Printable Weekly Parent Progress & ROI Report PDF rendered cleanly via Typst."""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Any

import typst


def _t_esc(text: Any) -> str:
    s = str(text or "").replace("\\", "\\\\")
    for ch in ("#", "$", "*", "_", "`", "<", ">", "@", "[", "]"):
        s = s.replace(ch, "\\" + ch)
    return s.replace("\n", " ")


def compile_weekly_parent_report_pdf(report: Any, subject_label: str) -> bytes:
    """Compile a 1-2 page anti-anxiety weekly parent report PDF with ROI roadmap and growth trajectory."""
    today_str = date.today().isoformat()
    parent_nar = (report.narratives or {}).get("parent") or {}
    cog = report.cognitive_summary or {}
    abilities = report.abilities or {}
    roi = report.roi_roadmap or []
    growth = report.growth_timeline or []
    plan_items = parent_nar.get("tonight_plan") or report.actionable_advice or ["保持每天 15 分钟错题复盘节奏。"]

    ability_rows = "\n".join(
        f"  [{_t_esc(k)}], [{v:.1f}%], [{_t_esc('优势保持' if v >= 80 else '稳步巩固' if v >= 65 else '优先提升')}],"
        for k, v in abilities.items()
    ) or "  [综合掌握], [--], [等待更多试卷数据],"

    roi_rows = "\n".join(
        f"  [{_t_esc(r.get('name', ''))}], [{_t_esc(r.get('module', ''))}], "
        f"[{r.get('current_mastery', 0):.0f}% -> {r.get('target_mastery', 80):.0f}%], "
        f"[+{r.get('expected_point_gain', 0):g} 分], [{_t_esc(r.get('effort_level', '稳攻坚'))}],"
        for r in roi[:5]
    ) or "  [当前暂无薄弱短板], [--], [>=75%], [--], [保持状态],"

    growth_rows = "\n".join(
        f"  [{_t_esc(g.get('exam_date', ''))}], [{_t_esc(g.get('exam_title', ''))}], "
        f"[{g.get('obtained_score', 0):g} / {g.get('max_score', 0):g}], [{g.get('score_rate', 0):.1f}%], "
        f"[{('+' + str(g['delta_vs_prev']) + '%') if (g.get('delta_vs_prev') is not None and g['delta_vs_prev'] >= 0) else (str(g['delta_vs_prev']) + '%' if g.get('delta_vs_prev') is not None else '基线')}],"
        for g in growth[-6:]
    ) or "  [--], [暂无历史考试记录], [--], [--], [--],"

    plan_bullets = "\n".join(f"- {_t_esc(p)}" for p in plan_items[:4])
    potential = cog.get("potential_gain", 0)
    ability_score = cog.get("ability_score", "--")

    typ_src = f'''
#set page(paper: "a4", margin: (x: 18mm, y: 16mm))
#set text(font: ("Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "SimHei"), size: 10pt, fill: rgb("#1e293b"))
#set par(leading: 0.72em)

#box(width: 100%, fill: rgb("#0f766e"), radius: 8pt, inset: 14pt)[
  #text(fill: white, size: 15pt, weight: "bold")[理析学情 · 每周学情与提分规划简报]
  #v(3pt)
  #text(fill: rgb("#ccfbf1"), size: 9.5pt)[
    学生：{_t_esc(report.student_name)}　｜　年级：{_t_esc(report.grade_label)}　｜　学科：{_t_esc(subject_label)}　｜　生成日期：{today_str}
  ]
]

#v(10pt)
#grid(
  columns: (1fr, 1fr, 1fr, 1fr),
  gutter: 8pt,
  box(fill: rgb("#f8fafc"), stroke: 0.8pt + rgb("#cbd5e1"), radius: 6pt, inset: 9pt)[
    #text(size: 8.5pt, fill: rgb("#64748b"))[综合掌握度] \
    #text(size: 15pt, weight: "bold", fill: rgb("#0f766e"))[{report.overall_mastery:.1f}%]
  ],
  box(fill: rgb("#f8fafc"), stroke: 0.8pt + rgb("#cbd5e1"), radius: 6pt, inset: 9pt)[
    #text(size: 8.5pt, fill: rgb("#64748b"))[近期平均得分率] \
    #text(size: 15pt, weight: "bold", fill: rgb("#0f172a"))[{report.average_score_rate:.1f}%]
  ],
  box(fill: rgb("#f0fdfa"), stroke: 0.8pt + rgb("#99f6e4"), radius: 6pt, inset: 9pt)[
    #text(size: 8.5pt, fill: rgb("#0f766e"))[Top3 靶向提分空间] \
    #text(size: 15pt, weight: "bold", fill: rgb("#0f766e"))[+{potential:g} 分]
  ],
  box(fill: rgb("#f8fafc"), stroke: 0.8pt + rgb("#cbd5e1"), radius: 6pt, inset: 9pt)[
    #text(size: 8.5pt, fill: rgb("#64748b"))[IRT 能力指数] \
    #text(size: 15pt, weight: "bold", fill: rgb("#0369a1"))[{_t_esc(ability_score)}]
  ],
)

#v(10pt)
#text(size: 11.5pt, weight: "bold", fill: rgb("#0f172a"))[一、 家长专属去焦虑解读]
#v(4pt)
#box(width: 100%, fill: rgb("#f8fafc"), stroke: 0.7pt + rgb("#e2e8f0"), radius: 6pt, inset: 10pt)[
  *整体评价*：{_t_esc(parent_nar.get("headline", ""))} \
  *核心失分区*：{_t_esc(parent_nar.get("core_loss_detail", ""))} \
  *先修溯源*：{_t_esc(parent_nar.get("root_cause_plain", ""))} \
  *习惯提示*：{_t_esc(parent_nar.get("habit_alert", ""))}
]

#v(10pt)
#text(size: 11.5pt, weight: "bold", fill: rgb("#0f172a"))[二、 提分 ROI 优先沙盘（先补哪块最划算）]
#v(4pt)
#table(
  columns: (2.2fr, 1.3fr, 1.3fr, 0.9fr, 0.9fr),
  inset: 6pt,
  stroke: 0.5pt + rgb("#cbd5e1"),
  fill: (_, row) => if row == 0 {{ rgb("#f1f5f9") }} else {{ white }},
  [*知识点*], [*所属模块*], [*掌握度目标*], [*预计提分*], [*策略*],
{roi_rows}
)

#v(10pt)
#text(size: 11.5pt, weight: "bold", fill: rgb("#0f172a"))[三、 五维学科能力与创新迁移画像]
#v(4pt)
#table(
  columns: (2fr, 1fr, 1.5fr),
  inset: 6pt,
  stroke: 0.5pt + rgb("#cbd5e1"),
  fill: (_, row) => if row == 0 {{ rgb("#f1f5f9") }} else {{ white }},
  [*能力维度*], [*当前表现*], [*阶段建议*],
{ability_rows}
)

#v(10pt)
#text(size: 11.5pt, weight: "bold", fill: rgb("#0f172a"))[四、 近阶段测验成长轨迹]
#v(4pt)
#table(
  columns: (1.1fr, 2.3fr, 1fr, 0.9fr, 0.9fr),
  inset: 6pt,
  stroke: 0.5pt + rgb("#cbd5e1"),
  fill: (_, row) => if row == 0 {{ rgb("#f1f5f9") }} else {{ white }},
  [*日期*], [*试卷名称*], [*卷面得分*], [*得分率*], [*环比变化*],
{growth_rows}
)

#v(10pt)
#text(size: 11.5pt, weight: "bold", fill: rgb("#0f172a"))[五、 本周可执行家庭陪伴清单]
#v(4pt)
#box(width: 100%, fill: rgb("#f0fdfa"), stroke: 0.7pt + rgb("#99f6e4"), radius: 6pt, inset: 10pt)[
{plan_bullets}
]
'''
    with tempfile.TemporaryDirectory(prefix="lixi_weekly_") as td:
        p = Path(td) / "weekly_report.typ"
        p.write_text(typ_src, encoding="utf-8")
        return typst.compile(str(p))
