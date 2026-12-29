"""Unified paper planning contracts, slot normalization, feasibility checks, and post-generation validation."""

from .contracts import (
    ALLOWED_QUESTION_KINDS_BY_SLOT,
    GRADING_KINDS,
    LEGACY_SLOT_KIND_ALIASES,
    LOCKABLE_FIELDS,
    QUESTION_KINDS,
    SLOT_KINDS,
    expand_blueprint_sections,
    grading_kind_for,
    infer_question_kind,
    normalize_planned_slot,
)
from .validate import (
    compatible_innovation_codes,
    compatible_innovation_count,
    compatible_innovation_indices,
    compute_module_summary,
    is_raw_innovation_compatible,
    validate_generated_items,
    validate_planned_slots_feasibility,
)

__all__ = [
    "ALLOWED_QUESTION_KINDS_BY_SLOT",
    "GRADING_KINDS",
    "LEGACY_SLOT_KIND_ALIASES",
    "LOCKABLE_FIELDS",
    "QUESTION_KINDS",
    "SLOT_KINDS",
    "expand_blueprint_sections",
    "grading_kind_for",
    "infer_question_kind",
    "normalize_planned_slot",
    "compatible_innovation_codes",
    "compatible_innovation_count",
    "compatible_innovation_indices",
    "compute_module_summary",
    "is_raw_innovation_compatible",
    "validate_generated_items",
    "validate_planned_slots_feasibility",
]
