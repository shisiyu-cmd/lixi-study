"""PEP Textbook Distillation Pipeline: turn chapter text/Markdown into structured KnowledgeCards."""

from __future__ import annotations

import json
import re
from typing import Any

from openai import OpenAI
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import KnowledgeNode
from app.models.learning import KnowledgeCard
from app.seeds.knowledge_graph import STAGE_LABELS, SUBJECT_LABELS

# Rich built-in PEP distilled cards for core high-frequency Senior Physics & Junior Math nodes
DEFAULT_PEP_CARDS: dict[str, dict[str, Any]] = {
    "SP-01": {
        "textbook_book": "人教版高中物理 · 必修第一册",
        "section_title": "第二章 匀变速直线运动的研究",
        "core_concepts": [
            "速度公式 $v = v_0 + at$，位移公式 $x = v_0 t + \\frac{1}{2}at^2$，推论 $v^2 - v_0^2 = 2ax$",
            "$v-t$ 图像斜率表示加速度，图线与时间轴围成的面积表示位移",
        ],
        "applicable_conditions": ["仅适用于加速度恒定的匀变速直线运动", "刹车减速类问题必须先判停车时间 $t_0 = v_0/a$"],
        "problem_models": ["刹车提前停止陷阱模型", "逆向思维法（末速度为零的匀减速等价于初速为零匀加速）", "逐差法测加速度 $\\Delta x = aT^2$"],
        "common_pitfalls": ["未验证刹车是否已停下直接代入总时间导致位移算小甚至算负", "矢量方向未规定正方向导致 $a$ 符号写反"],
        "exam_frequency": 0.90,
    },
    "SP-03": {
        "textbook_book": "人教版高中物理 · 必修第一册",
        "section_title": "第四章 运动和力的关系（牛顿运动定律）",
        "core_concepts": [
            "牛顿第二定律 $F_{\\text{合}} = ma$，力与加速度具有瞬时性、同向性、独立性",
            "连接体与板块问题优先「先整体求加速度，再隔离求内力」",
        ],
        "applicable_conditions": ["惯性参考系、宏观低速物体", "判断板块是否相对滑动必须比较所需静摩擦力与最大静摩擦力 $\\mu mg$"],
        "problem_models": ["整体法与隔离法连接体模型", "板块临界相对滑动模型", "倾斜传送带共速前后摩擦力突变模型"],
        "common_pitfalls": ["共速后未二次检验整体加速度是否超过 $\\mu g$ 就直接默认一起运动", "隔离分析时漏掉物体间相互作用的摩擦力"],
        "exam_frequency": 0.96,
    },
    "SP-05": {
        "textbook_book": "人教版高中物理 · 必修第二册",
        "section_title": "第六章 圆周运动",
        "core_concepts": [
            "向心力 $F_n = m\\frac{v^2}{r} = m\\omega^2 r$ 是按效果命名的合力，受力分析切忌多画一个向心力",
            "竖直面轻绳/外轨最高点最小速度 $v_{\\min} = \\sqrt{gR}$；轻杆/管道最高点最小速度 $v_{\\min} = 0$",
        ],
        "applicable_conditions": ["匀速圆周运动合外力全部指向圆心；变速圆周运动仅径向合力提供向心力"],
        "problem_models": ["竖直面轻绳 vs 轻杆最高点临界模型", "圆锥摆与火车转弯临界速度模型", "水平转盘静摩擦临界滑动排序"],
        "common_pitfalls": ["把轻杆模型最高点临界速度错套成 $\\sqrt{gR}$", "最低点列式把 $T - mg = mv^2/R$ 错写成 $T = mv^2/R$"],
        "exam_frequency": 0.91,
    },
    "SP-11": {
        "textbook_book": "人教版高中物理 · 选择性必修第二册",
        "section_title": "第一章第 3 节 带电粒子在匀强磁场中的运动",
        "core_concepts": [
            "洛伦兹力不做功，仅提供向心力：$qvB = m\\frac{v^2}{R}$，得 $R = \\frac{mv}{qB}$，$T = \\frac{2\\pi m}{qB}$",
            "粒子在磁场中运动时间由轨迹圆心角 $\\theta$ 决定：$t = \\frac{\\theta}{2\\pi}T$",
        ],
        "applicable_conditions": ["初速度垂直匀强磁场方向", "微观粒子通常忽略重力，宏观带电微粒需看题干是否计重力"],
        "problem_models": ["定圆心（速度垂线交点/弦中垂线交点）→ 算半径 → 求偏向角三步法", "直线边界对称进出模型", "有界条形磁场相切临界半径 $R=d$"],
        "common_pitfalls": ["带负电粒子忘记左手定则四指指向运动反方向导致圆心画反", "将入射弦切角误当作轨迹圆心角计算时间"],
        "exam_frequency": 0.95,
    },
    "SP-12": {
        "textbook_book": "人教版高中物理 · 选择性必修第二册",
        "section_title": "第一章第 4 节 质谱仪与回旋加速器（电磁复合场）",
        "core_concepts": [
            "速度选择器平衡条件 $qE = qvB \\Rightarrow v = \\frac{E}{B}$（与电荷正负、质量、电量无关）",
            "组合场问题抓「交界处速度大小与方向」作为下一区域的初条件",
        ],
        "applicable_conditions": ["速度选择器要求粒子从指定一侧垂直射入正交电磁场"],
        "problem_models": ["速度选择器 + 偏转磁场（质谱仪）", "电场类平抛 + 磁场圆周组合场衔接", "重力电场磁场三场匀速圆周（$mg = qE$）"],
        "common_pitfalls": ["忘记照相底片落点到入口距离是轨道直径 $2R$ 而误填半径 $R$", "组合场边界速度偏转角漏算导致磁场圆心定位错位"],
        "exam_frequency": 0.94,
    },
    "JM-10": {
        "textbook_book": "人教版初中数学 · 九年级上册",
        "section_title": "第二十二章 二次函数与几何图形综合",
        "core_concepts": [
            "配方法 $y = a(x-h)^2 + k$ 确定顶点 $(h, k)$ 与对称轴 $x = h$",
            "水平底边三角形面积优先用铅垂高公式：$S = \\frac{1}{2} \\times \\text{水平宽} \\times \\text{铅垂高}$",
        ],
        "applicable_conditions": ["闭区间求最值必须判断对称轴是否在区间内部"],
        "problem_models": ["二次函数铅垂法求三角形最大面积", "等腰/直角三角形存在性「两圆一中垂线」分类讨论", "将军饮马对称求周长最小值"],
        "common_pitfalls": ["存在性问题漏掉讨论三个顶点轮流作顶角/直角顶点", "忽略自变量取值范围导致取到区间外的顶点值"],
        "exam_frequency": 0.97,
    },
    "JM-15": {
        "textbook_book": "人教版初中数学 · 九年级上册",
        "section_title": "第二十四章 圆（切线判定与垂径定理）",
        "core_concepts": [
            "切线性质：圆的切线垂直于过切点的半径（见切点连半径得 $90^\\circ$）",
            "垂径定理：垂直于弦的直径平分弦，弦半长、弦心距、半径构成直角三角形",
        ],
        "applicable_conditions": ["证切线分两类：「已知交点连半径证垂直」「未知交点作垂直证等于半径」"],
        "problem_models": ["切线长 + 勾股方程求圆半径", "直径所对圆周角 $90^\\circ$ 结合相似求线段长", "圆心角与圆周角转化"],
        "common_pitfalls": ["忘记连接圆心与切点构造直角三角形", "圆周角分类漏掉点在优弧与劣弧上的互补双解"],
        "exam_frequency": 0.95,
    },
}


def seed_default_pep_cards(db: Session) -> int:
    from pathlib import Path

    nodes_by_code = {n.code: n for n in db.query(KnowledgeNode).all()}
    seed_file = Path(__file__).resolve().parents[1] / "seeds" / "pep_distilled_cards.json"
    corpus: dict[str, dict[str, Any]] = dict(DEFAULT_PEP_CARDS)
    if seed_file.is_file():
        try:
            loaded = json.loads(seed_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                corpus.update(loaded)
        except Exception:
            pass

    created = 0
    for code, data in corpus.items():
        node = nodes_by_code.get(code)
        if not node:
            continue
        existing_card = db.get(KnowledgeCard, node.id)
        if existing_card:
            # Upgrade placeholder/fallback cards when richer distilled cards become available
            if "回退原因" in str(existing_card.common_pitfalls or "") or (
                existing_card.source_note == "人教版新课标规则蒸馏"
                and data.get("source_note", "") != "人教版新课标规则蒸馏"
            ):
                existing_card.textbook_book = data.get("textbook_book", existing_card.textbook_book)
                existing_card.section_title = data.get("section_title", existing_card.section_title)
                existing_card.core_concepts = data.get("core_concepts", existing_card.core_concepts)
                existing_card.applicable_conditions = data.get(
                    "applicable_conditions", existing_card.applicable_conditions
                )
                existing_card.problem_models = data.get("problem_models", existing_card.problem_models)
                existing_card.common_pitfalls = data.get("common_pitfalls", existing_card.common_pitfalls)
                existing_card.exam_frequency = float(data.get("exam_frequency", existing_card.exam_frequency))
                existing_card.source_note = data.get("source_note", "人教版新课标教研蒸馏卡")
                created += 1
            continue
        db.add(
            KnowledgeCard(
                node_id=node.id,
                textbook_book=data.get("textbook_book", ""),
                section_title=data.get("section_title", ""),
                core_concepts=data.get("core_concepts", []),
                applicable_conditions=data.get("applicable_conditions", []),
                problem_models=data.get("problem_models", []),
                common_pitfalls=data.get("common_pitfalls", []),
                exam_frequency=float(data.get("exam_frequency", 0.8)),
                source_note=data.get("source_note", "人教版新课标教研蒸馏卡"),
            )
        )
        created += 1
    if created:
        db.commit()
    return created


_LATEX_ESC_RE = re.compile(
    r'\\\\|\\(?=(?:frac|forall|theta|times|tan|text|tau|triangle|to\b|rightarrow|Rightarrow|rho|right|beta|bar|binom|big|neq|ne\b|nu|nabla|not|[^"\\/bfnrtu]))'
)


def parse_llm_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    # Strip <think>...</think> reasoning blocks emitted by DeepSeek-R1 / Qwen3 thinking models
    text = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.S)
    if m:
        text = m.group(1)
    else:
        s, e = text.find("{"), text.rfind("}")
        if s != -1 and e > s:
            text = text[s : e + 1]
    fixed = _LATEX_ESC_RE.sub(lambda m: m.group(0) if m.group(0) == r"\\" else r"\\", text)
    # Strip standalone '//' comment lines and trailing commas before closing '}' or ']'
    fixed = re.sub(r"(?m)^\s*//.*$", "", fixed)
    fixed = re.sub(r",(\s*[}\]])", r"\1", fixed)
    return json.loads(fixed)


def _extract_json(raw: str) -> dict[str, Any]:
    return parse_llm_json(raw)


def _offline_distill(
    node: KnowledgeNode,
    textbook_book: str,
    section_title: str,
    raw_text: str,
) -> dict[str, Any]:
    """Deterministic structured distillation fallback when offline or without API key."""
    lines = [ln.strip(" -•·\t") for ln in raw_text.splitlines() if ln.strip()]
    concepts = [ln for ln in lines if any(k in ln for k in ("定义", "定律", "公式", "=", "等于", "性质", "原理"))][:4]
    if not concepts:
        concepts = lines[:3] or [f"{node.name} 核心概念与公式应用"]
    pitfalls = [ln for ln in lines if any(k in ln for k in ("注意", "易错", "陷阱", "切忌", "不要", "忽略", "必须"))][:3]
    if not pitfalls:
        pitfalls = [f"审题需核对「{node.name}」的适用边界条件与单位规范"]
    models = [ln for ln in lines if any(k in ln for k in ("模型", "方法", "题型", "步骤", "分类", "图像"))][:3]
    if not models:
        models = [f"{node.chapter} · 典型综合应用模型"]
    conditions = [ln for ln in lines if any(k in ln for k in ("条件", "适用", "范围", "前提", "忽略"))][:2]
    if not conditions:
        conditions = [f"严格遵循人教版教材「{section_title}」规定条件"]
    return {
        "textbook_book": textbook_book,
        "section_title": section_title,
        "core_concepts": concepts,
        "applicable_conditions": conditions,
        "problem_models": models,
        "common_pitfalls": pitfalls,
        "exam_frequency": round(min(0.98, 0.55 + 0.08 * node.difficulty), 2),
        "provider": "local-rule-distiller",
    }


def distill_textbook_section(
    db: Session,
    node: KnowledgeNode,
    textbook_book: str,
    section_title: str,
    raw_text: str,
    *,
    offline_only: bool = False,
    base_url_override: str | None = None,
    model_override: str | None = None,
    reserve_fn: Any = None,
    tenant_id: int | None = None,
) -> dict[str, Any]:
    """
    Distill raw PEP textbook chapter/section text into a structured KnowledgeCard
    (copyright-safe pedagogical paraphrasing: core concepts, applicable conditions,
    problem models, and common pitfalls).
    """
    from app.services.ai_providers import resolve_provider_runtime
    from app.services.prompts import build_textbook_distill_prompt

    _, base_url, api_key, resolved_model = resolve_provider_runtime(
        base_url_override=base_url_override,
        model_override=model_override,
    )
    result: dict[str, Any] | None = None

    if not offline_only and api_key and base_url:
        stage_cn = STAGE_LABELS.get(node.stage, node.stage)
        subj_cn = SUBJECT_LABELS.get(node.subject, node.subject)
        prompt = build_textbook_distill_prompt(
            stage_cn=stage_cn,
            subj_cn=subj_cn,
            node_code=node.code,
            node_name=node.name,
            textbook_book=textbook_book,
            section_title=section_title,
            raw_text=raw_text,
        )
        if callable(reserve_fn):
            reserve_fn()
        try:
            client = OpenAI(api_key=api_key, base_url=base_url, timeout=45.0)
            resp = client.chat.completions.create(
                model=resolved_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
            )
            parsed = _extract_json(resp.choices[0].message.content or "")
            result = {
                "textbook_book": textbook_book,
                "section_title": section_title,
                "core_concepts": list(parsed.get("core_concepts", []))[:6],
                "applicable_conditions": list(parsed.get("applicable_conditions", []))[:4],
                "problem_models": list(parsed.get("problem_models", []))[:5],
                "common_pitfalls": list(parsed.get("common_pitfalls", []))[:5],
                "exam_frequency": max(0.1, min(1.0, float(parsed.get("exam_frequency", 0.75)))),
                "provider": f"llm:{resolved_model}",
            }
        except Exception:
            result = None

    if result is None:
        result = _offline_distill(node, textbook_book, section_title, raw_text)

    if tenant_id is not None:
        from app.models.learning import TenantKnowledgeCard

        card = db.get(TenantKnowledgeCard, (tenant_id, node.id))
        if not card:
            card = TenantKnowledgeCard(tenant_id=tenant_id, node_id=node.id)
            db.add(card)
    else:
        card = db.get(KnowledgeCard, node.id)
        if not card:
            card = KnowledgeCard(node_id=node.id)
            db.add(card)
    card.textbook_book = result["textbook_book"]
    card.section_title = result["section_title"]
    card.core_concepts = result["core_concepts"]
    card.applicable_conditions = result["applicable_conditions"]
    card.problem_models = result["problem_models"]
    card.common_pitfalls = result["common_pitfalls"]
    card.exam_frequency = result["exam_frequency"]
    card.source_note = f"蒸馏入库 ({result['provider']})"
    db.commit()
    return {
        "node_id": node.id,
        "code": node.code,
        "name": node.name,
        **result,
    }
