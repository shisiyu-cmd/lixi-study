"""Single-source question family identity, focus descriptors, and unified bank catalog stats (M1-B1)."""

from __future__ import annotations

from hashlib import sha256
from typing import Any

from app.services.variants import question_bank_templates, stem_family


def family_id_of(item: dict[str, Any]) -> str:
    """Compute a stable family identity that stays constant under value/option-order changes,
    and changes whenever the stem structure, sub-question prompts, figure type, or question kind changes."""
    code = str(item.get("code") or "GEN").strip().upper()
    qk = str(item.get("question_kind") or item.get("kind") or "blank").strip()
    stem_fp = stem_family(str(item.get("stem") or ""))[:16]
    sub_fps = "|".join(
        stem_family(str(sub.get("prompt") or ""))[:10]
        for sub in (item.get("sub_questions") or [])
        if isinstance(sub, dict)
    )
    fig_type = ""
    fspec = item.get("figure_spec")
    if isinstance(fspec, dict):
        fig_type = str(fspec.get("type") or "")
    raw = f"{code}|{qk}|{stem_fp}|{sub_fps}|{fig_type}"
    digest = sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"fam:{code}:{digest}"


def source_label_of(item: dict[str, Any]) -> str:
    prov = str(item.get("provider") or "")
    if prov.startswith("ai-"):
        return "AI 变式（已验算）"
    if prov.startswith("teacher-bank"):
        return "校本题库"
    if prov.startswith("open-bank:"):
        src = prov.split(":", 1)[1].strip() or "本地题包"
        return "理析原创（题包）" if src == "理析原创" else f"本地题包 · {src}（待核对）"
    if item.get("is_innovation"):
        lbl = str(item.get("innovation_label") or "").strip()
        return f"创新题库 · {lbl}" if lbl else "中高考创新题库"
    if item.get("external_id"):
        return "教师核对网题"
    return "理析原创（结构母题）"


def describe_question_focus(item: dict[str, Any]) -> str:
    """Short pedagogical focus label for candidate comparison ('原来考什么 → 现在考什么')."""
    qk = str(item.get("question_kind") or "")
    stem = str(item.get("stem") or "")
    subs = item.get("sub_questions") or []
    tags = [str(t).strip() for t in (item.get("competency_tags") or []) if str(t).strip()]
    carrier = str(item.get("context_carrier") or "").strip()

    if qk == "multi_choice":
        angle = "图像/条件综合辨析" if any(w in stem for w in ("图像", "曲线", "如图", "坐标")) else "概念与多条件综合判断"
        return f"多选题 · {angle}"
    if qk == "experiment":
        angle = "误差/故障与数据推理" if any(w in stem for w in ("误差", "故障", "偏", "异常", "温度")) else "实验操作与定量读数"
        return f"实验探究（{len(subs)} 空）· {angle}"
    if qk == "essay_multi_part" or item.get("kind") == "manual":
        if carrier:
            return f"多问解答（{max(1, len(subs))} 问）· {carrier}"
        if any(w in stem for w in ("比较", "对照", "原因", "反例", "能否")):
            return f"多问解答（{max(1, len(subs))} 问）· 证据分析与条件推理"
        return f"多问解答（{max(1, len(subs))} 问）· 建模与分步计算"
    if item.get("open_constraints"):
        return "开放构造题 · 多解约束验证"
    if item.get("figure_svg") or any(w in stem for w in ("图像", "曲线", "如图", "图线")):
        return "图文结合 · 读图分析与计算"
    if carrier:
        return f"情境建模 · {carrier}"
    if tags:
        return f"{'选择题' if item.get('choices') else '填空计算'} · {tags[0]}"
    if item.get("choices"):
        if any(w in stem for w in ("下列", "说法", "关于", "错误", "正确")):
            return "单选题 · 概念辨析"
        return "单选题 · 定量求解"
    return "填空题 · 公式与定量计算"


def catalog_summary() -> dict[str, Any]:
    """Single-source runtime inventory metrics across open-bank search and structured templates."""
    from app.services.open_bank import search as open_bank_search

    total_search = 0
    total_solved = 0
    total_original = 0
    by_scope: list[dict[str, Any]] = []
    for stage in ("junior", "senior"):
        for subject in ("math", "physics", "chemistry", "biology"):
            res = open_bank_search(stage=stage, subject=subject, limit=0)
            solved = open_bank_search(stage=stage, subject=subject, solved=True, limit=0)
            orig = int(res["counts"].get("理析原创", 0))
            total_search += int(res["total"])
            total_solved += int(solved["total"])
            total_original += orig
            by_scope.append(
                {
                    "stage": stage,
                    "subject": subject,
                    "searchable": int(res["total"]),
                    "with_solution": int(solved["total"]),
                    "original": orig,
                }
            )
    registry = question_bank_templates()
    return {
        "searchable_total": total_search,
        "searchable_external": total_search - total_original,
        "searchable_original": total_original,
        "searchable_with_solution": total_solved,
        "registered_nodes": len(registry),
        "registered_templates": sum(len(v) for v in registry.values()),
        "by_scope": by_scope,
    }
