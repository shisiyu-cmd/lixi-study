"""
Batch distill ALL 99 junior & senior STEM knowledge nodes against the official PEP (人教版)
2019 High School / 2022 Junior High textbook catalog using concurrent LLM workers,
persisting the distilled corpus to backend/app/seeds/pep_distilled_cards.json.
"""

from __future__ import annotations

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings
from app.seeds.knowledge_graph import KNOWLEDGE_NODES_SEED, STAGE_LABELS, SUBJECT_LABELS
from app.seeds.pep_2025_expansion import PEP_2025_TEXTBOOK_MAP
from app.services.distiller import parse_llm_json

# Exact official PEP 2019 (Senior) & 2022 (Junior) textbook mapping for all 99 nodes
PEP_TEXTBOOK_MAP: dict[str, tuple[str, str]] = {
    # 初中数学（人教版 2022）
    "JM-01": ("人教版初中数学 · 七年级上册/下册", "第一章 有理数 & 第六章 实数"),
    "JM-02": ("人教版初中数学 · 八年级上册", "第十四章 整式的乘法与因式分解"),
    "JM-03": ("人教版初中数学 · 八年级上册/下册", "第十五章 分式 & 第十六章 二次根式"),
    "JM-04": ("人教版初中数学 · 七年级上册/下册", "第三章 一元一次方程 & 第九章 不等式与不等式组"),
    "JM-05": ("人教版初中数学 · 九年级上册", "第二十一章 一元二次方程"),
    "JM-06": ("人教版初中数学 · 八年级上册/九年级上册", "第十五章 分式方程 & 实际问题与一元二次方程"),
    "JM-07": ("人教版初中数学 · 八年级下册", "第十九章 一次函数"),
    "JM-08": ("人教版初中数学 · 九年级下册", "第二十六章 反比例函数"),
    "JM-09": ("人教版初中数学 · 九年级上册", "第二十二章 二次函数（图像性质与最值）"),
    "JM-10": ("人教版初中数学 · 九年级上册", "第二十二章 二次函数与几何综合压轴"),
    "JM-11": ("人教版初中数学 · 八年级上册", "第十二章 全等三角形"),
    "JM-12": ("人教版初中数学 · 八年级下册", "第十七章 勾股定理"),
    "JM-13": ("人教版初中数学 · 八年级下册", "第十八章 平行四边形"),
    "JM-14": ("人教版初中数学 · 九年级下册", "第二十七章 相似 & 第二十八章 锐角三角函数"),
    "JM-15": ("人教版初中数学 · 九年级上册", "第二十四章 圆"),
    "JM-16": ("人教版初中数学 · 八年级下册/九年级上册", "第二十章 数据的分析 & 第二十五章 概率初步"),
    # 高中数学（人教A版 2019）
    "SM-01": ("人教A版高中数学 · 必修第一册", "第一章 集合与常用逻辑用语"),
    "SM-02": ("人教A版高中数学 · 必修第一册", "第二章 一元二次函数、方程和不等式"),
    "SM-03": ("人教A版高中数学 · 必修第一册", "第三章 函数的概念与性质"),
    "SM-04": ("人教A版高中数学 · 必修第一册", "第四章 指数函数与对数函数"),
    "SM-05": ("人教A版高中数学 · 选择性必修第二册", "第五章 一元函数的导数及其应用（基础）"),
    "SM-06": ("人教A版高中数学 · 选择性必修第二册", "第五章 导数含参分类讨论与恒成立综合"),
    "SM-07": ("人教A版高中数学 · 必修第一册", "第五章 三角函数与恒等变换"),
    "SM-08": ("人教A版高中数学 · 必修第二册", "第六章第4节 平面向量的应用（正余弦定理）"),
    "SM-09": ("人教A版高中数学 · 必修第二册", "第六章 平面向量及其应用"),
    "SM-10": ("人教A版高中数学 · 选择性必修第二册", "第四章 数列（等差与等比数列）"),
    "SM-11": ("人教A版高中数学 · 选择性必修第二册", "第四章 数列递推通项与求和综合"),
    "SM-12": ("人教A版高中数学 · 必修第二册", "第八章 立体几何初步"),
    "SM-13": ("人教A版高中数学 · 选择性必修第一册", "第一章 空间向量与立体几何"),
    "SM-14": ("人教A版高中数学 · 选择性必修第一册", "第二章 直线和圆的方程"),
    "SM-15": ("人教A版高中数学 · 选择性必修第一册", "第三章 圆锥曲线的方程（定义与离心率）"),
    "SM-16": ("人教A版高中数学 · 选择性必修第一册", "第三章 直线与圆锥曲线综合压轴"),
    "SM-17": ("人教A版高中数学 · 选择性必修第三册", "第六章 计数原理 & 第七章 随机变量及其分布"),
    "SM-18": ("人教A版高中数学 · 必修第二册/选必三", "第九章 统计 & 第八章 成对数据的统计分析"),
    # 初中物理（人教版 2022）
    "JP-01": ("人教版初中物理 · 八年级上册", "第四章 光现象 & 第五章 透镜及其应用"),
    "JP-02": ("人教版初中物理 · 八上/九全", "第三章 物态变化 & 第十三章 内能"),
    "JP-03": ("人教版初中物理 · 八上/八下", "第一章 机械运动 & 第八章 运动和力"),
    "JP-04": ("人教版初中物理 · 八年级上册", "第六章 质量与密度"),
    "JP-05": ("人教版初中物理 · 八年级下册", "第九章 压强"),
    "JP-06": ("人教版初中物理 · 八年级下册", "第十章 浮力"),
    "JP-07": ("人教版初中物理 · 八年级下册", "第十二章 简单机械"),
    "JP-08": ("人教版初中物理 · 八年级下册", "第十一章 功和机械能"),
    "JP-09": ("人教版初中物理 · 九年级全一册", "第十五~十七章 电路与欧姆定律"),
    "JP-10": ("人教版初中物理 · 九年级全一册", "第十七章 欧姆定律（动态电路专题）"),
    "JP-11": ("人教版初中物理 · 九年级全一册", "第十八章 电功率与焦耳定律"),
    "JP-12": ("人教版初中物理 · 九年级全一册", "第二十章 电与磁"),
    # 高中物理（人教版 2019）
    "SP-01": ("人教版高中物理 · 必修第一册", "第二章 匀变速直线运动的研究"),
    "SP-02": ("人教版高中物理 · 必修第一册", "第三章 相互作用——力"),
    "SP-03": ("人教版高中物理 · 必修第一册", "第四章 运动和力的关系"),
    "SP-04": ("人教版高中物理 · 必修第二册", "第五章 抛体运动"),
    "SP-05": ("人教版高中物理 · 必修第二册", "第六章 圆周运动"),
    "SP-06": ("人教版高中物理 · 必修第二册", "第七章 万有引力与宇宙航行"),
    "SP-07": ("人教版高中物理 · 必修第二册", "第八章 机械能守恒定律"),
    "SP-08": ("人教版高中物理 · 选择性必修第一册", "第一章 动量守恒定律"),
    "SP-09": ("人教版高中物理 · 必修第三册", "第九~十章 静电场及其应用"),
    "SP-10": ("人教版高中物理 · 必修第三册", "第十一~十二章 电路及其应用与电学实验"),
    "SP-11": ("人教版高中物理 · 选择性必修第二册", "第一章 安培力与洛伦兹力"),
    "SP-12": ("人教版高中物理 · 选择性必修第二册", "第一章第4节 质谱仪与回旋加速器（电磁复合场）"),
    "SP-13": ("人教版高中物理 · 选择性必修第二册", "第二章 电磁感应"),
    "SP-14": ("人教版高中物理 · 选择性必修第二册", "第三章 交变电流"),
    "SP-15": ("人教版高中物理 · 选必一/选必三", "光、热力学定律、原子结构与核物理"),
    # 初中化学（人教版 2022）
    "JC-01": ("人教版初中化学 · 九年级上册", "第三章 物质构成的奥秘 & 第四章 化学式与化合价"),
    "JC-02": ("人教版初中化学 · 九年级上册", "第五章 化学方程式"),
    "JC-03": ("人教版初中化学 · 九年级上册", "第二章 空气氧气 & 第六章 碳和碳的氧化物"),
    "JC-04": ("人教版初中化学 · 九年级下册", "第九章 溶液"),
    "JC-05": ("人教版初中化学 · 九年级下册", "第八章 金属和金属材料"),
    "JC-06": ("人教版初中化学 · 九年级下册", "第十章 酸和碱 & 第十一章 盐 化肥"),
    "JC-07": ("人教版初中化学 · 九年级下册", "第十~十一章 物质推断、离子共存与除杂鉴别"),
    "JC-08": ("人教版初中化学 · 九年级上下册", "化学综合计算与实验科学探究"),
    # 高中化学（人教版 2019）
    "SC-01": ("人教版高中化学 · 必修第一册", "第二章第3节 物质的量"),
    "SC-02": ("人教版高中化学 · 必修第一册", "第一章第2节 离子反应"),
    "SC-03": ("人教版高中化学 · 必修第一册", "第一章第3节 氧化还原反应"),
    "SC-04": ("人教版高中化学 · 必修第一册/二册", "钠铁铝铜及氯硫氮硅元素化合物转化"),
    "SC-05": ("人教版高中化学 · 必修一/选必2", "第四章 元素周期律 & 物质结构与性质"),
    "SC-06": ("人教版高中化学 · 选择性必修1", "第一章 热化学 & 第二章 化学反应速率和化学平衡"),
    "SC-07": ("人教版高中化学 · 选择性必修1", "第三章 水溶液中的离子反应与平衡"),
    "SC-08": ("人教版高中化学 · 选择性必修1", "第四章 化学反应与电能（电化学）"),
    "SC-09": ("人教版高中化学 · 选择性必修3", "有机化学基础（官能团、同分异构与合成）"),
    "SC-10": ("人教版高中化学 · 全套综合", "无机化工工艺流程与定量实验综合"),
    # 初中生物（人教版 2022）
    "JB-01": ("人教版初中生物 · 七年级上册", "第二单元 生物体的结构层次（显微镜与细胞）"),
    "JB-02": ("人教版初中生物 · 七年级上册", "第三单元 绿色植物的光合、呼吸与蒸腾作用"),
    "JB-03": ("人教版初中生物 · 七年级下册", "第四单元 人体的营养与呼吸"),
    "JB-04": ("人教版初中生物 · 七年级下册", "第四单元 人体内物质运输与废物排出"),
    "JB-05": ("人教版初中生物 · 七下/八下", "人体生命活动的调节 & 传染病与免疫"),
    "JB-06": ("人教版初中生物 · 八年级下册", "第七单元 生物的遗传和变异"),
    "JB-07": ("人教版初中生物 · 七年级上册", "第一单元 生物和生物圈（生态系统）"),
    "JB-08": ("人教版初中生物 · 七至八年级", "科学探究与单一变量对照实验设计"),
    # 高中生物（人教版 2019）
    "SB-01": ("人教版高中生物 · 必修1《分子与细胞》", "第2~4章 组成细胞的分子、结构与跨膜运输"),
    "SB-02": ("人教版高中生物 · 必修1《分子与细胞》", "第5章第1~2节 酶的特性与 ATP"),
    "SB-03": ("人教版高中生物 · 必修1《分子与细胞》", "第5章第3~4节 细胞呼吸与光合作用综合"),
    "SB-04": ("人教版高中生物 · 必修1/必修2", "有丝分裂与减数分裂图像辨析"),
    "SB-05": ("人教版高中生物 · 必修2《遗传与进化》", "第1章 遗传因子的发现（孟德尔分离与自由组合）"),
    "SB-06": ("人教版高中生物 · 必修2《遗传与进化》", "第2章第3节 伴性遗传与人类系谱图分析"),
    "SB-07": ("人教版高中生物 · 必修2《遗传与进化》", "第3~4章 DNA复制、转录与翻译（中心法则）"),
    "SB-08": ("人教版高中生物 · 必修2《遗传与进化》", "第5~6章 基因突变、染色体变异与生物进化"),
    "SB-09": ("人教版高中生物 · 选择性必修1《稳态与调节》", "第1~4章 神经、体液与免疫调节"),
    "SB-10": ("人教版高中生物 · 选择性必修1《稳态与调节》", "第5章 植物生命活动的调节"),
    "SB-11": ("人教版高中生物 · 选择性必修2《生物与环境》", "第1~3章 种群、群落与生态系统能量流动"),
    "SB-12": ("人教版高中生物 · 选择性必修3《生物技术与工程》", "第1~3章 发酵、细胞工程与基因工程（PCR/载体）"),
}
PEP_TEXTBOOK_MAP.update(PEP_2025_TEXTBOOK_MAP)


def extract_json(raw: str) -> dict:
    return parse_llm_json(raw)


def distill_one(client: OpenAI, model: str, node_tuple: tuple) -> tuple[str, dict]:
    code, stage, subject, module, chapter, name, diff = node_tuple
    tb_book, sec_title = PEP_TEXTBOOK_MAP.get(code, (f"人教版{STAGE_LABELS[stage]}{SUBJECT_LABELS[subject]}", chapter))
    stage_cn = STAGE_LABELS[stage]
    subj_cn = SUBJECT_LABELS[subject]

    prompt = f"""你是资深中国{stage_cn}{subj_cn}教研组长。请严格依据人教版新课标教材（{tb_book} · {sec_title}），围绕知识点「{name}」（模块：{module}，难度 {diff}/5）蒸馏一张高密度、可直接用于中高考备考和错题诊断的原创结构化精讲卡（公式和化学式请使用标准 LaTeX $...$ 包裹）。

严格只输出合法 JSON 对象，不要多余解释：
{{
  "core_concepts": ["核心定义/定律/公式（含 $LaTeX$）1", "核心结论2", "核心结论3"],
  "applicable_conditions": ["适用边界与前提条件1", "边界条件2"],
  "problem_models": ["中高考高频解题模型1", "解题模型2", "实验或综合模型3"],
  "common_pitfalls": ["学生最易失分陷阱1", "高频误区2", "审题/计算避坑3"],
  "exam_frequency": 0.88
}}"""

    for attempt in range(2):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=1500,
            )
            data = extract_json(resp.choices[0].message.content or "")
            return code, {
                "textbook_book": tb_book,
                "section_title": sec_title,
                "core_concepts": [str(x) for x in data.get("core_concepts", [])][:4],
                "applicable_conditions": [str(x) for x in data.get("applicable_conditions", [])][:3],
                "problem_models": [str(x) for x in data.get("problem_models", [])][:4],
                "common_pitfalls": [str(x) for x in data.get("common_pitfalls", [])][:4],
                "exam_frequency": round(max(0.4, min(0.99, float(data.get("exam_frequency", 0.8)))), 2),
                "source_note": f"人教版新课标蒸馏 ({model})",
            }
        except Exception as exc:
            if attempt == 1:
                return code, {
                    "textbook_book": tb_book,
                    "section_title": sec_title,
                    "core_concepts": [f"{name}核心定律、公式及推导要点"],
                    "applicable_conditions": [f"适用范围严格限定于人教版「{sec_title}」课标要求"],
                    "problem_models": [f"{module}常规建模与综合分析"],
                    "common_pitfalls": [f"审题条件遗漏及单位/符号规范失误（回退原因：{type(exc).__name__}）"],
                    "exam_frequency": round(min(0.95, 0.55 + 0.08 * diff), 2),
                    "source_note": "人教版新课标规则蒸馏",
                }
            time.sleep(1.0)
    raise RuntimeError("unreachable")


def main():
    settings = get_settings()
    out_path = ROOT / "app" / "seeds" / "pep_distilled_cards.json"
    existing: dict[str, dict] = {}
    if out_path.is_file():
        existing = json.loads(out_path.read_text(encoding="utf-8"))

    todo = [n for n in KNOWLEDGE_NODES_SEED if n[0] not in existing or "回退原因" in str(existing.get(n[0]))]
    print(f"Total nodes: {len(KNOWLEDGE_NODES_SEED)}, already distilled: {len(existing)}, to distill: {len(todo)}", flush=True)

    client = OpenAI(api_key=settings.VISION_API_KEY, base_url=settings.VISION_BASE_URL, timeout=60.0)
    model = settings.VISION_MODEL

    done = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {pool.submit(distill_one, client, model, node): node[0] for node in todo}
        for fut in as_completed(futures):
            code, card = fut.result()
            existing[code] = card
            done += 1
            if done % 10 == 0 or done == len(todo):
                print(f"Distilled {done}/{len(todo)} (latest: {code})", flush=True)
                out_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")

    out_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(existing)} distilled PEP cards to {out_path}")


if __name__ == "__main__":
    main()
