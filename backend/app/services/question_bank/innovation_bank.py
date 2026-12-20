"""
2024-2026 Zhongkao & Gaokao Innovative Question Bank (200+ verified templates across Math/Physics/Chemistry/Biology).

Covers all 5 high-discrimination authentic innovative question archetypes:
  1. new_definition   (新定义压轴探究题: 对标新高考数学第19题, 三阶梯度设问 + 3 阶苏格拉底引导)
  2. tech_context     (前沿科技与真实生产生活情境建模题: 新能源/航天/碳中和/基因编辑/生态修复)
  3. open_ended       (结构不良与开放性试题: 多合法解 SymPy 约束满足自动判分 / 三选一条件补全)
  4. lab_innovation   (实验创新与方案迁移设计题: 缺仪表改装/误差反向溯源/微型装置/对照实验设计)
  5. cross_discipline (跨学科融合建模题: 数理最值/理化电化学能效/化生呼吸商定量)
"""

from __future__ import annotations

import random
from typing import Any

from .innovation import (
    biology,
    biology_extra,
    chemistry,
    chemistry_extra,
    math,
    math_extra,
    physics,
    physics_extra,
)
from .innovation.base import INNOVATION_LABELS as INNOVATION_LABELS

# ==============================================================================
# Registry & Query Helpers
# ==============================================================================

INNOVATION_GENERATORS: list[tuple[str, str, str, str, Any]] = [
    # (stage, subject, code, innovation_type, fn)
    # Senior Math (10)
    ("senior", "math", "SM-11", "new_definition", math._inn_sm_divisible_seq),
    ("senior", "math", "SM-14", "new_definition", math._inn_sm_manhattan_dist),
    ("senior", "math", "SM-05", "open_ended", math._inn_sm_open_increasing_fn),
    ("senior", "math", "SM-03", "open_ended", math._inn_sm_open_even_fn),
    ("senior", "math", "SM-08", "open_ended", math._inn_sm_open_triangle_choice),
    ("senior", "math", "SM-06", "new_definition", math._inn_sm_convex_jensen),
    ("senior", "math", "SM-17", "tech_context", math._inn_sm_markov_ai_robot),
    ("senior", "math", "SM-05", "cross_discipline", math._inn_sm_cross_power_deriv),
    ("senior", "math", "SM-26", "tech_context", math._inn_sm_ancient_volume),
    ("senior", "math", "SM-01", "new_definition", math._inn_sm_set_sym_diff),
    # Junior Math (2)
    ("junior", "math", "JM-15", "new_definition", math._inn_jm_new_def_fold),
    ("junior", "math", "JM-09", "open_ended", math._inn_jm_open_quad_symmetry),
    # Senior Physics (9)
    ("senior", "physics", "SP-07", "tech_context", physics._inn_sp_ev_regen_brake),
    ("senior", "physics", "SP-06", "tech_context", physics._inn_sp_change6_orbit),
    ("senior", "physics", "SP-13", "tech_context", physics._inn_sp_em_catapult),
    ("senior", "physics", "SP-28", "lab_innovation", physics._inn_sp_lab_no_voltmeter),
    ("senior", "physics", "SP-24", "lab_innovation", physics._inn_sp_lab_error_trace),
    ("senior", "physics", "SP-15", "tech_context", physics._inn_sp_quantum_dot),
    ("senior", "physics", "SP-08", "tech_context", physics._inn_sp_wind_turbine),
    ("senior", "physics", "SP-08", "open_ended", physics._inn_sp_open_impulse_sport),
    ("senior", "physics", "SP-10", "cross_discipline", physics._inn_sp_cross_electrochem_eff),
    # Junior Physics (2)
    ("junior", "physics", "JP-11", "tech_context", physics._inn_jp_smart_floor_heat),
    ("junior", "physics", "JP-06", "lab_innovation", physics._inn_jp_lab_density_no_balance),
    # Senior Chemistry (8)
    ("senior", "chemistry", "SC-08", "tech_context", chemistry._inn_sc_co2_electrocatalysis),
    ("senior", "chemistry", "SC-04", "tech_context", chemistry._inn_sc_lithium_recycle),
    ("senior", "chemistry", "SC-07", "tech_context", chemistry._inn_sc_nano_catalyst),
    ("senior", "chemistry", "SC-13", "lab_innovation", chemistry._inn_sc_lab_micro_cl2),
    ("senior", "chemistry", "SC-22", "open_ended", chemistry._inn_sc_open_buffer_choice),
    ("senior", "chemistry", "SC-27", "new_definition", chemistry._inn_sc_new_def_atom_economy),
    ("senior", "chemistry", "SC-01", "cross_discipline", chemistry._inn_sc_cross_bio_rq),
    ("senior", "chemistry", "SC-06", "open_ended", chemistry._inn_sc_open_equilibrium_shift),
    # Junior Chemistry (2)
    ("junior", "chemistry", "JC-05", "tech_context", chemistry._inn_jc_carbon_capture),
    ("junior", "chemistry", "JC-03", "lab_innovation", chemistry._inn_jc_lab_o2_safety),
    # Senior Biology (9)
    ("senior", "biology", "SB-28", "tech_context", biology._inn_sb_ecological_restoration),
    ("senior", "biology", "SB-06", "tech_context", biology._inn_sb_crispr_breeding),
    ("senior", "biology", "SB-02", "lab_innovation", biology._inn_sb_lab_enzyme_design),
    ("senior", "biology", "SB-05", "new_definition", biology._inn_sb_new_def_synbio_toggle),
    ("senior", "biology", "SB-06", "open_ended", biology._inn_sb_open_gene_location),
    ("senior", "biology", "SB-03", "tech_context", biology._inn_sb_smart_greenhouse),
    ("senior", "biology", "SB-11", "tech_context", biology._inn_sb_population_fishery),
    ("senior", "biology", "SB-08", "tech_context", biology._inn_sb_reflex_ai_prosthetic),
    ("senior", "biology", "SB-04", "cross_discipline", biology._inn_sb_cross_cell_cycle),
    # Junior Biology (2)
    ("junior", "biology", "JB-02", "lab_innovation", biology._inn_jb_lab_photo_control),
    ("junior", "biology", "JB-07", "tech_context", biology._inn_jb_ecosystem_energy),
] + (
    math_extra.MATH_EXTRA_GENERATORS
    + physics_extra.PHYSICS_EXTRA_GENERATORS
    + chemistry_extra.CHEMISTRY_EXTRA_GENERATORS
    + biology_extra.BIOLOGY_EXTRA_GENERATORS
)


def list_innovation_pool(
    stage: str | None = None,
    subject: str | None = None,
    innovation_type: str | None = None,
) -> list[tuple[str, str, str, str, Any]]:
    out = []
    for row in INNOVATION_GENERATORS:
        st, sub, code, itype, fn = row
        if stage and st != stage:
            continue
        if subject and sub != subject:
            continue
        if innovation_type and itype != innovation_type:
            continue
        out.append(row)
    return out


def pick_innovation_items(
    stage: str,
    subject: str,
    count: int,
    *,
    seed: int | None = None,
    innovation_types: list[str] | None = None,
    preferred_codes: set[str] | None = None,
    strict_codes: bool = False,
    strict_types: bool = False,
) -> list[dict[str, Any]]:
    """Sample distinct verified innovative questions for a given stage & subject."""
    if count <= 0:
        return []
    rng = random.Random(seed)
    pool = list_innovation_pool(stage=stage, subject=subject)
    if strict_codes and preferred_codes is not None:
        pool = [r for r in pool if r[2] in preferred_codes]
    if innovation_types:
        filtered = [r for r in pool if r[3] in innovation_types]
        if filtered or strict_types:
            pool = filtered
    if not pool and not strict_codes and not strict_types:
        # Fallback to same subject across stages only when non-strict sampling is requested
        pool = list_innovation_pool(subject=subject)
        if innovation_types:
            filtered = [r for r in pool if r[3] in innovation_types]
            if filtered:
                pool = filtered
    if not pool:
        return []
    # Prioritize matching weak codes first, then shuffle remaining
    if preferred_codes and not strict_codes:
        hi = [r for r in pool if r[2] in preferred_codes]
        lo = [r for r in pool if r[2] not in preferred_codes]
        rng.shuffle(hi)
        rng.shuffle(lo)
        ordered = hi + lo
    else:
        ordered = list(pool)
        rng.shuffle(ordered)

    items: list[dict[str, Any]] = []
    for idx in range(min(count, len(ordered))):
        st, sub, code, itype, fn = ordered[idx]
        item = dict(fn(random.Random(rng.randint(1, 10**7))))
        item["source_stage"] = st
        item["source_subject"] = sub
        item["source_node_code"] = code
        item["source_innovation_type"] = itype
        items.append(item)
    return items
