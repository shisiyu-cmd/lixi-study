"""One typed plan contract for the bridge and HTTP clients."""
from typing import Literal
from pydantic import BaseModel, Field

from app.schemas.schemas import StageType, SubjectType


class PlannedSlot(BaseModel):
    slot_id: str | None = None
    node_id: int
    slot_kind: Literal["choice", "blank", "essay", "experiment"] | None = None
    question_kind: Literal["single_choice", "multi_choice", "blank", "experiment", "essay_multi_part"] | None = None
    min_parts: int | None = Field(default=None, ge=0, le=10)
    tier: Literal["basic", "medium", "hard"] | None = None
    band: int | None = Field(default=None, ge=35, le=90)
    points: int | None = Field(default=None, ge=1, le=100)
    section: str | None = None
    section_note: str | None = None
    is_innovation: bool = False
    locked: bool = False
    locked_fields: list[str] = Field(default_factory=list)


class Blueprint(BaseModel):
    subject: SubjectType
    mode: Literal["single", "class", "tiers", "personal"] = "single"
    student_id: int | None = None
    classroom_id: int | None = None
    count: int = Field(default=3, ge=1, le=30)
    target: int = Field(default=65, ge=35, le=90)
    book_from: int = Field(default=1, ge=1, le=6)
    book: int = Field(default=6, ge=1, le=6)
    node_id: int | None = None
    node_ids: list[int] | None = None
    weak_practice: bool = False
    practice_purpose: Literal["auto", "consolidation", "transfer", "error_retest"] = "auto"
    choice: bool = False
    total: int | None = Field(default=None, ge=1, le=200)
    blueprint: str | None = None
    paper_format: Literal["auto", "all_choice", "all_blank", "all_essay", "exam_mix", "custom_mix"] = "auto"
    choice_count: int | None = Field(default=None, ge=0, le=30)
    blank_count: int | None = Field(default=None, ge=0, le=30)
    essay_count: int | None = Field(default=None, ge=0, le=20)
    module_quota_mode: Literal["count", "score"] = "count"
    use_ai_variants: bool = False
    use_teacher_bank: bool = True
    use_open_bank: bool = False
    allow_unreviewed_dispatch: bool = False
    include_innovation: bool = False
    innovation_ratio: float = Field(default=0.0, ge=0.0, le=0.5)
    planned_slots: list[PlannedSlot] | None = None


class PlanRequest(Blueprint):
    stage: StageType | None = None
    plan_seed: int = Field(default=0, ge=0, le=10000)


class DraftRequest(Blueprint):
    stage: StageType
    weak_practice: Literal[False] = False
    mode: Literal["single"] = "single"
    student_id: None = None
    classroom_id: None = None
