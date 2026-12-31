from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, Field

StageType = Literal["junior", "senior"]
SubjectType = Literal["math", "physics", "chemistry", "biology"]
TenantType = Literal["tutor", "school"]
PortalType = Literal["teacher", "parent"]


# --- Auth & Tenant ---
class RegisterRequest(BaseModel):
    phone_or_email: str = Field(..., min_length=3, max_length=120)
    full_name: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=6, max_length=100)
    portal: PortalType = "teacher"
    tenant_name: str | None = None
    tenant_type: TenantType = "tutor"


class LoginRequest(BaseModel):
    phone_or_email: str
    password: str


class TenantSummary(BaseModel):
    id: int
    name: str
    tenant_type: str
    role: str
    subjects: list[str] = []
    vision_base_url: str | None = None
    vision_model: str | None = None


class UserProfile(BaseModel):
    id: int
    phone_or_email: str
    full_name: str
    default_portal: str
    tenants: list[TenantSummary] = []


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class TenantAISettingsUpdate(BaseModel):
    provider_id: str | None = None
    vision_base_url: str | None = None
    vision_model: str | None = None


# --- Classroom & Student ---
class ClassroomCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    stage: StageType = "senior"
    grade_label: str = "高一"
    mode: Literal["tutor_group", "school_class"] = "tutor_group"


class ClassroomOut(BaseModel):
    id: int
    tenant_id: int
    name: str
    stage: str
    grade_label: str
    mode: str
    student_count: int = 0


class StudentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    classroom_id: int | None = None
    student_no: str | None = None
    stage: StageType = "senior"
    grade_label: str = "高一"
    notes: str | None = None


class StudentOut(BaseModel):
    id: int
    tenant_id: int
    classroom_id: int | None
    classroom_name: str | None = None
    name: str
    student_no: str | None
    stage: str
    grade_label: str
    sid: str
    status: str
    login_enabled: bool
    primary: bool = False
    subjects: list[str] = []
    bind_code: str
    notes: str | None
    parent_count: int = 0
    submission_count: int = 0


class BindStudentRequest(BaseModel):
    bind_code: str = Field(..., min_length=4, max_length=12)
    relation_label: str = "家长"


# --- Knowledge Graph ---
class KnowledgeNodeOut(BaseModel):
    id: int
    code: str
    stage: str
    subject: str
    module: str
    chapter: str
    name: str
    difficulty: int
    curriculum_ref: str | None = None
    book: int = 1
    book_title: str = ""
    textbook_tree_path: str = ""


class KnowledgeGraphOut(BaseModel):
    stage: str
    subject: str
    nodes: list[KnowledgeNodeOut]
    edges: list[dict]
    error_types: list[str]


# --- Exams & Submissions ---
class QuestionOut(BaseModel):
    id: int
    order_index: int
    question_no: str
    question_type: str
    stem_latex: str
    figure_desc: str | None = None
    student_answer_summary: str
    max_score: float
    obtained_score: float
    is_correct: bool
    error_type: str | None = None
    ai_analysis: str | None = None
    confidence: float
    teacher_verified: bool
    appeal: str | None = None
    appeal_id: int | None = None
    rubric: list[dict] = []
    crop: bool = False
    page: int | None = None
    box: list[int] | None = None
    figure_svg: str | None = None
    figure_caption: str | None = None
    knowledge_node_ids: list[int] = []
    knowledge_node_names: list[str] = []
    audit_flags: list[dict] = []
    feedback_state: str = "confirmed"
    counts_for_mastery: bool = True
    answer_state: str = "usable"
    display_analysis: str | None = None
    display_parts: list[dict] = []
    grading_meta: dict | None = None


class RubricMark(BaseModel):
    status: Literal["hit", "partial", "miss", "pending"]
    evidence: str = Field(default="", max_length=300)


class QuestionUpdateItem(BaseModel):
    appeal_id: int | None = None
    marks: list[RubricMark] | None = None
    id: int
    obtained_score: float
    max_score: float
    is_correct: bool
    error_type: str | None = None
    ai_analysis: str | None = None
    teacher_note: str | None = Field(default=None, max_length=2000)
    resolution_action: Literal["corrected", "confirmed_original"] | None = None
    resolution_reason: str | None = Field(default=None, max_length=300)
    knowledge_node_ids: list[int] = []
    teacher_verified: bool = True


class SubmissionTransition(BaseModel):
    expected_review_version: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=300)


class SubmissionReviewRequest(BaseModel):
    expected_review_version: str | None = None
    questions: list[QuestionUpdateItem]
    confirm: bool = True
    # Optional partial-confirm scope used by the cross-student question review desk:
    # only these question ids become teacher_verified while other scores are saved as-is.
    confirm_question_ids: list[int] | None = None
    # Explicit audited full-score adjustment when a partial scan missed questions and teacher confirms the new total_max.
    confirm_total_max_adjustment: bool = False
    adjusted_total_max: float | None = Field(default=None, gt=0, le=10000)
    adjustment_reason: str | None = Field(default=None, max_length=300)


class AddMissingQuestionRequest(BaseModel):
    expected_review_version: str | None = None
    question_no: str = Field(min_length=1, max_length=30)
    question_type: str = Field(default="calculation", max_length=30)
    stem_latex: str = Field(min_length=2, max_length=3000)
    student_answer_summary: str = Field(default="见原卷", max_length=1000)
    max_score: float = Field(gt=0, le=1000)
    obtained_score: float = Field(ge=0, le=1000)
    error_type: str | None = Field(default=None, max_length=80)
    ai_analysis: str | None = Field(default=None, max_length=2000)
    knowledge_node_ids: list[int] = []


class SubmissionOut(BaseModel):
    can_withdraw: bool = False
    review_version: str
    id: int
    exam_id: int
    exam_title: str
    stage: str
    subject: str
    exam_date: date
    student_id: int
    student_name: str
    uploader_role: str
    status: str
    raw_images: list[str]
    total_obtained: float
    total_max: float
    parsed_max: float = 0.0
    exam_total_max: float = 0.0
    score_gap: float = 0.0
    has_score_gap: bool = False
    ai_summary: str | None = None
    parser_provider: str | None = None
    agent_job_id: int | None = None
    agent_job_status: str | None = None
    agent_job_error: str | None = None
    agent_target_name: str | None = None
    created_at: datetime
    questions: list[QuestionOut] = []
    audit_summary: dict = {}


class SubmissionListItem(BaseModel):
    rubric_mismatch: bool = False
    suspect_question_count: int = 0
    id: int
    exam_id: int
    exam_title: str
    stage: str
    subject: str
    exam_date: date
    student_id: int
    student_name: str
    classroom_name: str | None = None
    uploader_role: str
    status: str
    total_obtained: float
    total_max: float
    parsed_max: float = 0.0
    has_score_gap: bool = False
    question_count: int = 0
    low_confidence_count: int = 0
    agent_job_id: int | None = None
    agent_job_status: str | None = None
    agent_job_error: str | None = None
    agent_target_name: str | None = None
    created_at: datetime


# --- Diagnosis & Analytics ---
class PrerequisiteRootCause(BaseModel):
    target_node_id: int
    target_node_name: str
    target_mastery: float
    root_node_id: int
    root_node_name: str
    root_module: str
    root_mastery: float | None
    suggestion: str


class WeakKnowledgeItem(BaseModel):
    knowledge_node_id: int
    code: str
    module: str
    chapter: str
    name: str
    difficulty: int
    mastery_score: float
    attempt_count: int
    correct_count: int
    score_rate: float
    top_error_type: str | None = None
    bkt_mastery: float | None = None
    bkt_confidence: float | None = None
    effective_mastery: float | None = None
    mastery_status: str | None = None
    conquered: bool = False


class ModuleMasteryItem(BaseModel):
    module: str
    mastery_score: float
    attempt_count: int
    weak_count: int


class ScoreTrendItem(BaseModel):
    submission_id: int
    exam_title: str
    exam_date: date
    obtained_score: float
    max_score: float
    score_rate: float
    raw_obtained_score: float | None = None
    raw_max_score: float | None = None
    excluded_question_count: int = 0


class StudentDiagnosisReport(BaseModel):
    student_id: int
    student_name: str
    stage: str
    grade_label: str
    subject: str
    submission_count: int
    average_score_rate: float
    overall_mastery: float
    module_mastery: list[ModuleMasteryItem]
    weak_points: list[WeakKnowledgeItem]
    consolidation_points: list[WeakKnowledgeItem] = Field(default_factory=list)
    strong_points: list[WeakKnowledgeItem]
    error_type_distribution: dict[str, int]
    root_causes: list[PrerequisiteRootCause]
    score_trend: list[ScoreTrendItem]
    actionable_advice: list[str]
    abilities: dict[str, float] = {}
    evidence: list[dict] = []
    cognitive_summary: dict = {}
    narratives: dict = {}
    show_ranking: bool = False
    roi_roadmap: list[dict] = []
    growth_timeline: list[dict] = []


class ClassroomWeakPointItem(BaseModel):
    knowledge_node_id: int
    module: str
    name: str
    avg_mastery: float
    affected_student_count: int
    total_attempts: int
    top_error_type: str | None = None


class StudentOverviewRow(BaseModel):
    student_id: int
    student_name: str
    grade_label: str
    classroom_name: str | None = None
    submission_count: int
    latest_score_rate: float | None = None
    overall_mastery: float | None = None
    top_weak_point: str | None = None
    pending_review_count: int = 0
    suspect_question_count: int = 0


class TeacherDashboardOut(BaseModel):
    tenant_name: str
    tenant_type: str
    subject: str
    stage: str | None = None
    classroom_id: int | None = None
    total_students: int
    total_submissions: int
    pending_review_submissions: int
    avg_mastery: float
    class_weak_points: list[ClassroomWeakPointItem]
    error_type_distribution: dict[str, int]
    student_rows: list[StudentOverviewRow]
    matrix: dict[int, dict[int, float]] = {}
