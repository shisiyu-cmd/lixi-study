"""Phase-4 knowledge library enrichment.

Builds deterministic, curriculum-aligned content for all 252 PEP knowledge nodes:
  - four-level textbook tree path
  - classic worked examples (primary solution + fast method + takeaway)
  - confusion-analysis table (concept A vs concept B + exam cue)
  - mandatory textbook experiment library with parametric apparatus figures
"""

from __future__ import annotations

import random
import re
from collections import OrderedDict
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import KnowledgeNode
from app.models.learning import KnowledgeCard, TenantKnowledgeCard, TextbookExperiment
from app.services.diagrams import build_question_figure, resolve_figure_spec

STAGE_CN = {"junior": "初中", "senior": "高中"}
SUBJECT_CN = {"math": "数学", "physics": "物理", "chemistry": "化学", "biology": "生物"}

_APPARATUS_VOCAB = [
    "托盘天平", "弹簧测力计", "电流表", "电压表", "滑动变阻器", "电阻箱", "多用电表",
    "螺旋测微器", "游标卡尺", "刻度尺", "打点计时器", "小车", "斜面", "酒精灯", "试管",
    "烧杯", "量筒", "滴定管", "容量瓶", "锥形瓶", "分液漏斗", "温度计", "显微镜",
    "载玻片", "盖玻片", "培养皿", "恒温培养箱", "pH 计", "玻璃棒", "胶头滴管", "电源",
    "开关", "导线", "纸带", "秒表", "光电门", "单摆", "透镜", "光屏", "棱镜", "天竺葵",
]

_FIGURE_LABELS = {
    "circuit": "实验电路图",
    "gas_apparatus": "气体制备与收集装置图",
    "convex_lens": "凸透镜成像光路图",
    "pendulum": "单摆实验装置图",
    "force_incline": "斜面受力实验装置图",
    "block_pull": "水平拉动实验装置图",
}


def _split_section(section_title: str, fallback: str) -> tuple[str, str]:
    sec = (section_title or fallback or "核心专题").strip()
    m = re.match(r"^(第[一二三四五六七八九十百0-9]+章)\s*(第[一二三四五六七八九十0-9]+节)\s*(.*)$", sec)
    if m:
        chapter = f"{m.group(1)} {m.group(2)}"
        if m.group(3):
            chapter = m.group(1)
            return chapter, f"{m.group(2)} {m.group(3)}"
        return chapter, ""
    m2 = re.match(r"^(第[一二三四五六七八九十百0-9]+章)\s*(.+)$", sec)
    if m2:
        return f"{m2.group(1)} {m2.group(2)}".strip(), ""
    return sec, ""


def build_tree_path(node: KnowledgeNode, card: KnowledgeCard | None) -> str:
    stage = STAGE_CN.get(node.stage, node.stage)
    subject = SUBJECT_CN.get(node.subject, node.subject)
    book = (card.textbook_book if card and card.textbook_book else f"{stage}{subject}教材").strip()
    sec_raw = (card.section_title if card and card.section_title else node.chapter or node.module or "核心专题")
    chapter, section = _split_section(sec_raw, node.name)
    if not section:
        section = node.name or "核心知识精讲"
    parts = [f"{stage}{subject}", book, chapter, section]
    cleaned = [re.sub(r"[/]+", "／", str(p).strip()) or "未分册" for p in parts]
    return "/".join(cleaned)


def _format_answer(data: dict[str, Any]) -> str:
    kind = data.get("question_kind") or ""
    if data.get("sub_questions"):
        parts = []
        for i, sq in enumerate(data.get("sub_questions") or []):
            label = sq.get("label") or f"({i + 1})"
            ans = str(sq.get("answer", "")).strip()
            unit = str(sq.get("unit", "") or "").strip()
            parts.append(f"{label} {ans}{(' ' + unit) if unit and unit not in ans else ''}".strip())
        if parts:
            return "；".join(parts)
    if kind == "multi_choice" or data.get("key"):
        return str(data.get("key") or data.get("answer") or "").strip()
    ans = data.get("answer")
    if ans is None:
        return ""
    unit = str(data.get("unit", "") or "").strip()
    text = str(ans).strip()
    if unit and unit not in text:
        return f"{text} {unit}"
    return text


def _format_solution(data: dict[str, Any], answer: str) -> str:
    solution = str(data.get("solution") or "").strip()
    if not solution:
        subs = data.get("sub_questions") or []
        solution = "；".join(
            f"{s.get('label') or f'({i + 1})'} {s.get('answer', '')}" for i, s in enumerate(subs)
        ) or answer
    if answer and answer not in solution:
        solution = f"{solution}（答案：{answer}）" if solution else answer
    return solution


def _example_stem(data: dict[str, Any]) -> str:
    stem = str(data.get("stem") or "").strip()
    choices = data.get("choices") or []
    if choices and not data.get("sub_questions"):
        labels = ["A", "B", "C", "D", "E", "F"]
        opts = [f"{labels[i]}. {str(c).strip()}" for i, c in enumerate(choices)]
        stem = f"{stem}\n" + "　　".join(opts)
    return stem


def build_worked_examples(node: KnowledgeNode, card: KnowledgeCard | None, templates: list) -> list[dict]:
    """Create 2-3 classic worked examples deterministically from the node's medium/hard templates."""
    examples: list[dict] = []
    concepts = list(card.core_concepts or []) if card else []
    models = list(card.problem_models or []) if card else []
    conditions = list(card.applicable_conditions or []) if card else []
    pitfalls = list(card.common_pitfalls or []) if card else []
    chosen: list[tuple[str, Any]] = []
    seen_tiers: set[str] = set()
    for tmpl in templates:
        if tmpl.tier in ("medium", "hard") and tmpl.tier not in seen_tiers:
            chosen.append((tmpl.tier, tmpl))
            seen_tiers.add(tmpl.tier)
        if len(chosen) >= 2:
            break
    if len(chosen) < 2 and templates:
        chosen = [(templates[i].tier, templates[i]) for i in range(min(2, len(templates)))]
    for idx, (tier, tmpl) in enumerate(chosen):
        try:
            data = tmpl.generator(random.Random(100 + idx * 17 + sum(ord(c) for c in node.code)))
        except Exception:
            continue
        if not isinstance(data, dict) or not data.get("stem"):
            continue
        answer = _format_answer(data)
        solution = _format_solution(data, answer)
        thought = []
        if concepts:
            thought.append(f"考点定位：{(concepts[idx % len(concepts)] or '').strip()}")
        if models:
            thought.append(f"模型识别：{(models[idx % len(models)] or '').strip()}")
        if conditions:
            thought.append(f"审题关键：{(conditions[idx % len(conditions)] or '').strip()}")
        if not thought:
            thought.append(f"第一步：圈画题干条件，回到「{node.name}」的核心定义与公式。")
        fast_parts = []
        if len(models) > 1:
            fast_parts.append(f"优先套用模型：{models[(idx + 1) % len(models)].strip()}")
        if pitfalls:
            fast_parts.append(f"避坑提醒：{pitfalls[idx % len(pitfalls)].strip()}")
        if not fast_parts:
            fast_parts.append("先写通式再代入数据，最后检查单位、范围与符号。")
        takeaway_src = (concepts[idx % len(concepts)] if concepts else "").strip() or answer or node.name
        examples.append(
            {
                "id": f"{node.code}-ex-{idx + 1}",
                "tier": tier,
                "title": "经典夯实例题" if idx == 0 else "压轴变式演练",
                "stem": _example_stem(data),
                "thought_process": thought,
                "solution_primary": solution,
                "solution_fast": "；".join(fast_parts) + "。",
                "key_takeaway": f"【{node.name}】{takeaway_src}",
                "answer": answer,
            }
        )
    return examples


def build_confusion_table(node: KnowledgeNode, card: KnowledgeCard | None) -> list[dict]:
    rows: list[dict] = []
    concepts = list(card.core_concepts or []) if card else []
    pitfalls = list(card.common_pitfalls or []) if card else []
    conditions = list(card.applicable_conditions or []) if card else []
    models = list(card.problem_models or []) if card else []
    source_pitfalls = pitfalls or [f"容易把「{node.name}」与相邻概念混用，忽略前提条件"]
    for i, pitfall in enumerate(source_pitfalls[:3]):
        concept_a = str(pitfall).strip()
        concept_b = str(concepts[i % len(concepts)]).strip() if concepts else f"{node.name}的标准定义与适用范围"
        rows.append(
            {
                "concept_a": f"易错点：{concept_a}",
                "concept_b": f"规范理解：{concept_b}",
                "difference": f"易错根源：{concept_a}",
                "exam_cue": (
                    f"题干信号：{(models[i % len(models)] if models else node.name).strip()}；"
                    f"解题前先核对：{(conditions[i % len(conditions)] if conditions else '公式适用条件与定义域/取值范围').strip()}"
                ),
            }
        )
    return rows


def _repair_notation(value):
    """Correct two malformed formulas from the original biology seed, including copied fields."""
    if isinstance(value, str):
        return (value.replace(r"$\text{V}_B_1$", r"$\text{V}_{B_1}$")
                .replace(r"$\Delta G^\circ' =", r"$\Delta G^{\circ\prime} ="))
    if isinstance(value, list):
        return [_repair_notation(v) for v in value]
    if isinstance(value, dict):
        return {k: _repair_notation(v) for k, v in value.items()}
    return value


def ensure_card_enriched(db: Session, node: KnowledgeNode, card: KnowledgeCard) -> bool:
    """Lazily fill Phase-4 enrichment fields on a card (for tests / legacy rows)."""
    changed = False
    if not (card.textbook_tree_path or "").strip():
        card.textbook_tree_path = build_tree_path(node, card)
        changed = True
    if not card.worked_examples:
        from app.services.variants import question_bank_templates

        templates = question_bank_templates().get(node.code, [])
        card.worked_examples = build_worked_examples(node, card, templates)
        changed = True
    if not card.confusion_table:
        card.confusion_table = build_confusion_table(node, card)
        changed = True
    else:
        # Only repair the old auto-generated abbreviation. Keep editorial overrides.
        rows = [dict(row) for row in card.confusion_table]
        for row in rows:
            source = row.get("difference", "").removeprefix("易错根源：")
            if len(source) > 56 and row.get("concept_a") == f"易错点：{source[:56]}…":
                row["concept_a"] = f"易错点：{source}"
        if rows != card.confusion_table:
            card.confusion_table = rows
            changed = True
    if any("{{" in str(ex) or str(ex).count("$") % 2 for ex in card.worked_examples):
        from app.services.variants import question_bank_templates

        fresh = {ex["id"]: ex for ex in build_worked_examples(node, card, question_bank_templates().get(node.code, []))}
        examples = []
        for ex in card.worked_examples:
            updated = dict(ex)
            for key, value in fresh.get(ex.get("id"), {}).items():
                old = ex.get(key)
                if isinstance(old, str) and isinstance(value, str) and ("{{" in old or old.count("$") % 2):
                    plain = re.sub(r"\{\{([^{}]*)\}\}", r"{\1}", old)
                    escaped = old.replace("{{", "{").replace("}}", "}")
                    if value.replace("$", "") in (plain.replace("$", ""), escaped.replace("$", "")):
                        updated[key] = value
            examples.append(updated)
        if examples != card.worked_examples:
            card.worked_examples = examples
            changed = True
    # Repair only the impossible values from the shipped SC-10 example.
    # Keep teachers' annotations and all other examples intact.
    if node.code == "SC-10":
        examples = list(card.worked_examples or [])
        for i, ex in enumerate(examples):
            if (ex.get("id") == "SC-10-ex-1"
                    and ex.get("stem") == r"处理 $100\text{ t}$ 含金属 M 20% 的矿石，最终得到纯金属 $64\text{ t}$，求金属 M 的回收率（%）。"):
                examples[i] = {
                    **ex,
                    "stem": ex["stem"].replace("$64", "$16"),
                    "solution_primary": ex["solution_primary"].replace(r"\dfrac{64}", r"\dfrac{16}"),
                }
        if examples != card.worked_examples:
            card.worked_examples = examples
            changed = True
    if node.code in ("SB-02", "JB-12"):
        for field in ("core_concepts", "common_pitfalls", "worked_examples", "confusion_table"):
            old = getattr(card, field)
            fixed = _repair_notation(old)
            if fixed != old:
                setattr(card, field, fixed)
                changed = True
    if changed:
        db.add(card)
        db.flush()
    return changed


def serialize_card(card: KnowledgeCard | TenantKnowledgeCard | None, code: str = "") -> dict | None:
    if not card:
        return None
    from .question_bank.concept_checks import card_check

    return {
        "concept_check": card_check(code),
        "textbook_book": card.textbook_book,
        "section_title": card.section_title,
        "core_concepts": card.core_concepts or [],
        "applicable_conditions": card.applicable_conditions or [],
        "problem_models": card.problem_models or [],
        "common_pitfalls": card.common_pitfalls or [],
        "exam_frequency": card.exam_frequency,
        "source_note": card.source_note,
        "textbook_tree_path": card.textbook_tree_path or "",
        "worked_examples": card.worked_examples or [],
        "confusion_table": card.confusion_table or [],
    }


def serialize_effective_card(
    db: Session,
    node: KnowledgeNode,
    tenant_id: int | None = None,
) -> dict | None:
    """Read-only merge of global baseline KnowledgeCard with optional tenant-scoped override.

    Never writes to or commits the database during GET requests.
    """
    base_card = db.get(KnowledgeCard, node.id)
    tenant_card = db.get(TenantKnowledgeCard, (tenant_id, node.id)) if tenant_id is not None else None
    if base_card is None and tenant_card is None:
        return None

    def _pick(field: str, default: Any):
        if tenant_card is not None:
            tv = getattr(tenant_card, field, None)
            if tv not in (None, "", []):
                return tv
        if base_card is not None:
            bv = getattr(base_card, field, None)
            if bv not in (None, "", []):
                return bv
        return default

    from types import SimpleNamespace

    merged = SimpleNamespace(
        textbook_book=_pick("textbook_book", ""),
        section_title=_pick("section_title", ""),
        core_concepts=list(_pick("core_concepts", []) or []),
        applicable_conditions=list(_pick("applicable_conditions", []) or []),
        problem_models=list(_pick("problem_models", []) or []),
        common_pitfalls=list(_pick("common_pitfalls", []) or []),
        exam_frequency=float(_pick("exam_frequency", 0.75) or 0.75),
        source_note=_pick("source_note", ""),
        textbook_tree_path=_pick("textbook_tree_path", ""),
        worked_examples=list(_pick("worked_examples", []) or []),
        confusion_table=list(_pick("confusion_table", []) or []),
    )
    if not (merged.textbook_tree_path or "").strip():
        merged.textbook_tree_path = build_tree_path(node, merged)  # type: ignore[arg-type]
    if not merged.worked_examples:
        from app.services.variants import question_bank_templates

        merged.worked_examples = build_worked_examples(
            node, merged, question_bank_templates().get(node.code, [])  # type: ignore[arg-type]
        )
    if not merged.confusion_table:
        merged.confusion_table = build_confusion_table(node, merged)  # type: ignore[arg-type]
    if node.code in ("SB-02", "JB-12"):
        for field in ("core_concepts", "common_pitfalls", "worked_examples", "confusion_table"):
            setattr(merged, field, _repair_notation(getattr(merged, field)))
    return serialize_card(merged, node.code)  # type: ignore[arg-type]


def _extract_apparatus(text: str) -> list[str]:
    found = []
    for tool in _APPARATUS_VOCAB:
        if tool in text:
            found.append(tool)
            if len(found) >= 8:
                break
    return found or ["实验装置（见参数化矢量图）"]


def _build_experiment_payload(node: KnowledgeNode, card: KnowledgeCard | None, tmpl: Any) -> dict:
    data = tmpl.generator(random.Random(7))
    stem = str(data.get("stem", "") or "")
    subs = list(data.get("sub_questions") or [])
    solution = str(data.get("solution", "") or "")
    answer = _format_answer(data)
    from app.services.experiment_guides import GUIDES

    *steps, error_tips = GUIDES[node.code]
    concepts = list(card.core_concepts or []) if card else []
    principle = (concepts[0] if concepts else stem or f"{node.name}的实验原理")
    spec = data.get("figure_spec") or resolve_figure_spec(node.code, stem)
    apparatus = _extract_apparatus(stem + " " + " ".join(str(s.get("prompt", "")) for s in subs) + " " + solution)
    title = f"{node.name} · 教材必做实验"
    return {
        "stage": node.stage,
        "subject": node.subject,
        "node_id": node.id,
        "node_code": node.code,
        "title": title,
        "principle": str(principle).strip(),
        "apparatus": apparatus,
        "steps": steps[:8],
        "data_formula": (solution or answer or "按实验原理式代入数据并统一单位处理。").strip(),
        "error_tips": error_tips,
        "figure_spec": spec if isinstance(spec, dict) else None,
        "sample_stem": stem,
    }


def seed_textbook_experiments(db: Session) -> int:
    from app.services.variants import question_bank_templates

    nodes_by_code = {n.code: n for n in db.query(KnowledgeNode).all()}
    cards_by_id = {c.node_id: c for c in db.query(KnowledgeCard).all()}
    templates = question_bank_templates()
    created = 0
    order = 0
    for code, tmpls in templates.items():
        exp_tmpls = [t for t in tmpls if getattr(t, "question_style", "") == "experiment"]
        if not exp_tmpls:
            continue
        node = nodes_by_code.get(code)
        if not node:
            continue
        order += 1
        tmpl = exp_tmpls[0]
        payload = _build_experiment_payload(node, cards_by_id.get(node.id), tmpl)
        row = (
            db.query(TextbookExperiment)
            .filter(TextbookExperiment.node_code == code, TextbookExperiment.stage == node.stage, TextbookExperiment.subject == node.subject)
            .first()
        )
        if row is None:
            row = TextbookExperiment(**payload, order_index=order)
            db.add(row)
            created += 1
        else:
            for k, v in payload.items():
                setattr(row, k, v)
            row.order_index = order
    db.flush()
    return created


def _generic_experiment_svg(exp: TextbookExperiment) -> str:
    """Clean parametric apparatus schematic fallback for experiments without a specialized geometry figure."""
    from html import escape

    subject_color = {
        "physics": ("#0f766e", "#ccfbf1", "#99f6e4"),
        "chemistry": ("#b45309", "#fef3c7", "#fde68a"),
        "biology": ("#15803d", "#dcfce7", "#bbf7d0"),
        "math": ("#4338ca", "#e0e7ff", "#c7d2fe"),
    }.get(exp.subject, ("#334155", "#e2e8f0", "#cbd5e1"))
    ink, bg, border = subject_color
    tools = [str(t) for t in (exp.apparatus or [])][:6] or ["实验装置"]
    chips = []
    x = 28
    for i, tool in enumerate(tools):
        w = max(86, min(150, 26 + len(tool) * 15))
        if x + w > 612:
            break
        chips.append(
            f'<rect x="{x}" y="176" width="{w}" height="34" rx="10" fill="{bg}" stroke="{border}" />'
            f'<text x="{x + w / 2}" y="198" font-size="13" text-anchor="middle" fill="{ink}" font-family="Microsoft YaHei, PingFang SC, sans-serif">{escape(tool)}</text>'
        )
        x += w + 10
    title = escape((exp.title or "教材必做实验").replace(" · 教材必做实验", ""))
    stage_cn = STAGE_CN.get(exp.stage, exp.stage)
    subject_cn = SUBJECT_CN.get(exp.subject, exp.subject)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 250" width="640" height="250">'
        '<defs><pattern id="g" width="20" height="20" patternUnits="userSpaceOnUse">'
        '<path d="M20 0H0V20" fill="none" stroke="#e2e8f0" stroke-width="0.6"/></pattern></defs>'
        '<rect width="640" height="250" rx="16" fill="#ffffff"/>'
        '<rect x="10" y="10" width="620" height="230" rx="12" fill="#f8fafc" stroke="#cbd5e1"/>'
        '<rect x="10" y="10" width="620" height="230" rx="12" fill="url(#g)" opacity="0.55"/>'
        f'<rect x="28" y="28" width="8" height="58" rx="4" fill="{ink}"/>'
        f'<text x="48" y="46" font-size="12" font-weight="700" fill="{ink}" font-family="Microsoft YaHei, PingFang SC, sans-serif">{stage_cn}{subject_cn} · 必做实验装置</text>'
        f'<text x="48" y="72" font-size="18" font-weight="700" fill="#0f172a" font-family="Microsoft YaHei, PingFang SC, sans-serif">{title}</text>'
        f'<line x1="28" y1="106" x2="612" y2="106" stroke="#cbd5e1" stroke-dasharray="6 5"/>'
        f'<circle cx="88" cy="144" r="26" fill="{bg}" stroke="{ink}" stroke-width="2.5"/>'
        f'<path d="M72 138h32M72 148h32M88 120v48" stroke="{ink}" stroke-width="2" stroke-linecap="round"/>'
        f'<text x="134" y="140" font-size="13" fill="#334155" font-family="Microsoft YaHei, PingFang SC, sans-serif">参数化装置图 · {escape(exp.node_code)}</text>'
        f'<text x="134" y="158" font-size="11.5" fill="#64748b" font-family="Microsoft YaHei, PingFang SC, sans-serif">按题干参数生成 · 配套步骤与数据处理公式</text>'
        + "".join(chips)
        + f'<text x="28" y="232" font-size="10.5" fill="#94a3b8" font-family="Microsoft YaHei, PingFang SC, sans-serif">理析学情 · 人教版教材必做实验专题库</text>'
        "</svg>"
    )


def serialize_experiment(exp: TextbookExperiment) -> dict:
    fig = None
    if exp.sample_stem or exp.figure_spec:
        fig = build_question_figure(exp.node_code, exp.sample_stem or exp.title, figure_spec=exp.figure_spec)
    if fig:
        svg, caption = fig
    else:
        svg, caption = _generic_experiment_svg(exp), "实验装置示意图（参数化）"
    return {
        "id": exp.id,
        "stage": exp.stage,
        "subject": exp.subject,
        "node_id": exp.node_id,
        "node_code": exp.node_code,
        "title": exp.title,
        "principle": exp.principle,
        "apparatus": exp.apparatus or [],
        "steps": exp.steps or [],
        "data_formula": exp.data_formula,
        "error_tips": exp.error_tips,
        "figure_spec": exp.figure_spec,
        "figure_svg": svg,
        "figure_caption": caption,
    }


def seed_knowledge_extras(db: Session) -> dict[str, int]:
    """Populate all cards with worked examples / confusion tables / tree paths and seed experiments."""
    nodes = db.query(KnowledgeNode).all()
    cards = {c.node_id: c for c in db.query(KnowledgeCard).all()}
    enriched = 0
    for node in nodes:
        card = cards.get(node.id)
        if not card:
            continue
        if ensure_card_enriched(db, node, card):
            enriched += 1
    created = seed_textbook_experiments(db)
    db.commit()
    return {"enriched_cards": enriched, "experiments_created": created}


def list_experiments(db: Session, stage: str | None = None, subject: str | None = None) -> list[dict]:
    if db.query(TextbookExperiment).count() == 0:
        seed_textbook_experiments(db)
        db.commit()
    q = db.query(TextbookExperiment)
    if stage:
        q = q.filter(TextbookExperiment.stage == stage)
    if subject:
        q = q.filter(TextbookExperiment.subject == subject)
    rows = q.order_by(TextbookExperiment.order_index, TextbookExperiment.id).all()
    # Deduplicate by (stage, subject, title) while preserving order
    seen: OrderedDict[tuple, dict] = OrderedDict()
    for row in rows:
        key = (row.stage, row.subject, row.title)
        if key not in seen:
            seen[key] = serialize_experiment(row)
    return list(seen.values())