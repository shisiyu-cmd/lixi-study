"""Additive tables. A legacy students row remains the local roster and submission key."""

from datetime import date, datetime
from sqlalchemy import ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.entities import Exam, Student, utcnow


class Identity(Base):
    __tablename__ = "student_identities"
    sid: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    primary_guardian: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    merged_into: Mapped[str | None]
    pin_hash: Mapped[str | None]
    version: Mapped[int] = mapped_column(default=1)
    failures: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]


class Enrollment(Base):
    __tablename__ = "enrollments"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    sid: Mapped[str] = mapped_column(ForeignKey("student_identities.sid"), index=True)
    status: Mapped[str] = mapped_column(default="active", index=True)
    identity: Mapped[Identity] = relationship()
    student: Mapped[Student] = relationship()


class Assignment(Base):
    __tablename__ = "teaching_assignments"
    __table_args__ = (UniqueConstraint("teacher_id", "tenant_id", "scope", "target_id", "subject"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scope: Mapped[str]
    target_id: Mapped[int]
    subject: Mapped[str]


class Share(Base):
    __tablename__ = "cross_tenant_shares"
    source_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    subject: Mapped[str] = mapped_column(primary_key=True)


class Event(Base):
    __tablename__ = "learning_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Closure(Base):
    __tablename__ = "account_closures"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    due: Mapped[datetime]
    closed: Mapped[bool] = mapped_column(default=False)


class Evidence(Base):
    __tablename__ = "rubric_hit_logs"
    question_id: Mapped[int] = mapped_column(ForeignKey("question_records.id"), primary_key=True)
    hits: Mapped[list] = mapped_column(JSON)
    page: Mapped[int | None]
    box: Mapped[list | None] = mapped_column(JSON)
    red_score: Mapped[float | None]


class Appeal(Base):
    __tablename__ = "score_appeals"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question_records.id"), index=True)
    actor: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str]
    resolved: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Review(Base):
    __tablename__ = "mistake_review_queue"
    question_id: Mapped[int] = mapped_column(ForeignKey("question_records.id"), primary_key=True)
    step: Mapped[int] = mapped_column(default=0)
    due: Mapped[date | None]
    stability: Mapped[float | None] = mapped_column(default=None)
    difficulty: Mapped[float | None] = mapped_column(default=None)
    last_reviewed: Mapped[date | None] = mapped_column(default=None)
    lapses: Mapped[int] = mapped_column(default=0)


class Paper(Base):
    __tablename__ = "generated_papers"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), index=True)
    items: Mapped[list] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(default=1)
    manifest_version: Mapped[str | None] = mapped_column(default=None)
    submission_id: Mapped[int | None] = mapped_column(ForeignKey("exam_submissions.id"), unique=True)
    submission = relationship("ExamSubmission")
    token: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    student: Mapped[Student] = relationship()
    exam: Mapped["Exam"] = relationship()

    @property
    def total_score(self) -> float:
        """A teacher can edit one student's paper without changing classmates' totals."""
        if self.items and all(it.get("points") is not None for it in self.items):
            return sum(float(it["points"]) for it in self.items)
        return self.exam.total_score


class PaperDraft(Base):
    """Unassigned teacher copy, separate from the student and OMR queues."""

    __tablename__ = "teacher_paper_drafts"
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True)
    exam: Mapped["Exam"] = relationship()
    items: Mapped[list] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(default=1)
    manifest_version: Mapped[str | None] = mapped_column(default=None)
    submission_id = None
    token = None

    @property
    def id(self):
        return self.exam_id

    @property
    def total_score(self):
        return sum(float(item.get("points", 5)) for item in self.items)


class DraftDispatch(Base):
    """One immutable reference per teacher request, independent of future draft edits."""
    __tablename__ = "draft_dispatches"
    __table_args__ = (UniqueConstraint("teacher_id", "request_key"),)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str]
    draft_id: Mapped[int]
    revision: Mapped[int]
    scope: Mapped[str]
    target: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Quota(Base):
    __tablename__ = "tenant_quotas"
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), primary_key=True)
    month: Mapped[str] = mapped_column(primary_key=True)
    calls: Mapped[int] = mapped_column(default=0)
    pages: Mapped[int] = mapped_column(default=0)


class ExamTemplate(Base):
    """Teacher-owned working copy. Published papers contain an immutable snapshot."""

    __tablename__ = "exam_parse_cache"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str]
    stage: Mapped[str]
    subject: Mapped[str]
    items: Mapped[list] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(default=1)
    archived: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Publication(Base):
    __tablename__ = "exam_publications"
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("exam_parse_cache.id"), index=True)
    version: Mapped[int]
    request_key: Mapped[str] = mapped_column(unique=True)
    due: Mapped[date | None]


class RetryLog(Base):
    __tablename__ = "mistake_retries"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question_records.id"), index=True)
    correct: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class KnowledgeCard(Base):
    """Distilled PEP textbook knowledge card attached to an atomic KnowledgeNode."""

    __tablename__ = "knowledge_cards"
    node_id: Mapped[int] = mapped_column(ForeignKey("knowledge_nodes.id"), primary_key=True)
    textbook_book: Mapped[str] = mapped_column(default="")
    section_title: Mapped[str] = mapped_column(default="")
    core_concepts: Mapped[list] = mapped_column(JSON, default=list)
    applicable_conditions: Mapped[list] = mapped_column(JSON, default=list)
    problem_models: Mapped[list] = mapped_column(JSON, default=list)
    common_pitfalls: Mapped[list] = mapped_column(JSON, default=list)
    exam_frequency: Mapped[float] = mapped_column(default=0.75)
    source_note: Mapped[str] = mapped_column(default="")
    # Phase-4 enrichment (four-level textbook tree, classic worked examples, confusion analysis table)
    textbook_tree_path: Mapped[str] = mapped_column(default="")
    worked_examples: Mapped[list] = mapped_column(JSON, default=list)
    confusion_table: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class TenantKnowledgeCard(Base):
    """Tenant-scoped textbook knowledge card override isolating custom distillations per workspace."""

    __tablename__ = "tenant_knowledge_cards"
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), primary_key=True)
    textbook_book: Mapped[str] = mapped_column(default="")
    section_title: Mapped[str] = mapped_column(default="")
    core_concepts: Mapped[list] = mapped_column(JSON, default=list)
    applicable_conditions: Mapped[list] = mapped_column(JSON, default=list)
    problem_models: Mapped[list] = mapped_column(JSON, default=list)
    common_pitfalls: Mapped[list] = mapped_column(JSON, default=list)
    exam_frequency: Mapped[float] = mapped_column(default=0.75)
    source_note: Mapped[str] = mapped_column(default="")
    textbook_tree_path: Mapped[str] = mapped_column(default="")
    worked_examples: Mapped[list] = mapped_column(JSON, default=list)
    confusion_table: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class TextbookExperiment(Base):
    """PEP curriculum mandatory experiment library (with parametric apparatus figure bindings)."""

    __tablename__ = "textbook_experiments"
    id: Mapped[int] = mapped_column(primary_key=True)
    stage: Mapped[str] = mapped_column(index=True)
    subject: Mapped[str] = mapped_column(index=True)
    node_id: Mapped[int | None] = mapped_column(default=None, index=True)
    node_code: Mapped[str] = mapped_column(default="", index=True)
    title: Mapped[str]
    principle: Mapped[str] = mapped_column(default="")
    apparatus: Mapped[list] = mapped_column(JSON, default=list)
    steps: Mapped[list] = mapped_column(JSON, default=list)
    data_formula: Mapped[str] = mapped_column(default="")
    error_tips: Mapped[str] = mapped_column(default="")
    figure_spec: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    sample_stem: Mapped[str] = mapped_column(default="")
    order_index: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class FreeExamMasterCache(Base):
    """Cached exam-level stems, knowledge points, and rubrics reused across a whole class batch."""

    __tablename__ = "free_exam_master_cache"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    cache_key: Mapped[str] = mapped_column(unique=True, index=True)
    title: Mapped[str]
    stage: Mapped[str]
    subject: Mapped[str]
    questions: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class TeacherProfile(Base):
    """Teacher professional profile declaring subjects and stages taught (for multi-subject tutors & schools)."""

    __tablename__ = "teacher_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    subjects: Mapped[list] = mapped_column(JSON, default=lambda: ["math", "physics", "chemistry", "biology"])
    stages: Mapped[list] = mapped_column(JSON, default=lambda: ["junior", "senior"])
    bio: Mapped[str] = mapped_column(default="")
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class TenantSetting(Base):
    """Tenant-level compliance & pedagogical switches (e.g., hide/show class ranking for families)."""

    __tablename__ = "tenant_settings"
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), primary_key=True)
    show_ranking_to_family: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class ClassJoinRequest(Base):
    """Student/parent self-application to join a classroom via class join code, pending teacher approval."""

    __tablename__ = "class_join_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), index=True)
    requester_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    student_name: Mapped[str]
    student_no: Mapped[str | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(default="pending", index=True)  # pending | approved | rejected
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class TeacherQuestionBankItem(Base):
    """Teacher/institution private & shared curated question bank (saved from real exams or AI innovation)."""

    __tablename__ = "teacher_question_bank"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    stage: Mapped[str] = mapped_column(default="senior", index=True)
    subject: Mapped[str] = mapped_column(index=True)
    node_id: Mapped[int | None] = mapped_column(default=None, index=True)
    node_code: Mapped[str] = mapped_column(default="")
    node_name: Mapped[str] = mapped_column(default="")
    title: Mapped[str] = mapped_column(default="")
    stem: Mapped[str]
    kind: Mapped[str] = mapped_column(default="manual")
    question_kind: Mapped[str] = mapped_column(default="essay_multi_part")
    points: Mapped[int] = mapped_column(default=10)
    choices: Mapped[list] = mapped_column(JSON, default=list)
    key: Mapped[str] = mapped_column(default="")
    solution: Mapped[str] = mapped_column(default="")
    rubric: Mapped[list] = mapped_column(JSON, default=list)
    sub_questions: Mapped[list] = mapped_column(JSON, default=list)
    figure_svg: Mapped[str | None] = mapped_column(default=None)
    figure_caption: Mapped[str | None] = mapped_column(default=None)
    is_innovation: Mapped[bool] = mapped_column(default=False, index=True)
    innovation_type: Mapped[str | None] = mapped_column(default=None)
    innovation_label: Mapped[str | None] = mapped_column(default=None)
    context_carrier: Mapped[str | None] = mapped_column(default=None)
    scaffolding_hints: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    shared_in_tenant: Mapped[bool] = mapped_column(default=True)
    source_question_id: Mapped[int | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AuditLog(Base):
    """Immutable audit trail for sensitive tenant actions (reviews, grants, deletions, settings)."""

    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(index=True)
    target_type: Mapped[str] = mapped_column(default="")
    target_id: Mapped[str] = mapped_column(default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class WorkspaceState(Base):
    """Per-user, per-tenant non-sensitive workspace tab & recent-doc pointers (port-independent)."""

    __tablename__ = "workspace_states"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), primary_key=True)
    open_tabs: Mapped[list] = mapped_column(JSON, default=list)
    active_tab_key: Mapped[str] = mapped_column(default="")
    recent_docs: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class WorkspaceCheckpoint(Base):
    """Controlled local recovery draft per user/tenant/resource. Never writes to formal grades."""

    __tablename__ = "workspace_checkpoints"
    __table_args__ = (UniqueConstraint("user_id", "tenant_id", "doc_type", "resource_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    doc_type: Mapped[str] = mapped_column(index=True)  # template_draft | review_draft | paper_edit
    resource_key: Mapped[str] = mapped_column(index=True)
    subject: Mapped[str] = mapped_column(default="")
    stage: Mapped[str] = mapped_column(default="")
    title: Mapped[str] = mapped_column(default="")
    base_revision: Mapped[int] = mapped_column(default=0)
    checkpoint_version: Mapped[int] = mapped_column(default=1)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    version_enforced: Mapped[bool] = mapped_column(default=False)
    last_operation_id: Mapped[str] = mapped_column(default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class WorkspaceCheckpointReceipt(Base):
    """Idempotent operation receipt for checkpoint writes/deletes scoped to (tenant, user, action, operation_id)."""

    __tablename__ = "workspace_checkpoint_receipts"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", "action", "operation_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(index=True)  # checkpoint_put | checkpoint_delete
    doc_type: Mapped[str] = mapped_column(default="")
    resource_key: Mapped[str] = mapped_column(default="")
    operation_id: Mapped[str] = mapped_column(index=True)
    request_digest: Mapped[str] = mapped_column(default="")
    result_version: Mapped[int] = mapped_column(default=0)
    status_code: Mapped[int] = mapped_column(default=200)
    response_body: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class WorkspaceCheckpointConflict(Base):
    """Isolated local conflict copy saved when a stale checkpoint write loses an optimistic version check."""

    __tablename__ = "workspace_checkpoint_conflicts"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    doc_type: Mapped[str] = mapped_column(index=True)
    resource_key: Mapped[str] = mapped_column(index=True)
    subject: Mapped[str] = mapped_column(default="")
    stage: Mapped[str] = mapped_column(default="")
    title: Mapped[str] = mapped_column(default="")
    base_checkpoint_version: Mapped[int] = mapped_column(default=0)
    server_checkpoint_version: Mapped[int] = mapped_column(default=0)
    base_revision: Mapped[int] = mapped_column(default=0)
    operation_id: Mapped[str] = mapped_column(default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class DesktopTask(Base):
    """Persisted background job record (batch grading / class exports) supporting resume & failed-only retry."""

    __tablename__ = "desktop_tasks"
    __table_args__ = (UniqueConstraint("tenant_id", "operation_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(default="teacher")
    subject: Mapped[str] = mapped_column(default="", index=True)
    task_type: Mapped[str] = mapped_column(index=True)  # batch_grading | class_export | backup
    title: Mapped[str] = mapped_column(default="")
    operation_id: Mapped[str] = mapped_column(index=True)
    provider_id: Mapped[str] = mapped_column(default="")
    model_name: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="queued", index=True)
    # queued | running | partial | succeeded | failed | cancelled | needs_check
    total_count: Mapped[int] = mapped_column(default=0)
    done_count: Mapped[int] = mapped_column(default=0)
    failed_count: Mapped[int] = mapped_column(default=0)
    items: Mapped[list] = mapped_column(JSON, default=list)
    error_summary: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)



class AgentToken(Base):
    """Scoped, revocable bearer token authenticating an external Agent (Antigravity/Codex/Gemini/Doubao/DeepSeek)."""

    __tablename__ = "agent_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    agent_kind: Mapped[str] = mapped_column(default="antigravity", index=True)
    label: Mapped[str] = mapped_column(default="")
    token_hash: Mapped[str] = mapped_column(unique=True, index=True)
    token_prefix: Mapped[str] = mapped_column(default="")
    subjects: Mapped[list] = mapped_column(JSON, default=list)
    can_write: Mapped[bool] = mapped_column(default=True)
    revoked: Mapped[bool] = mapped_column(default=False, index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class AgentJob(Base):
    """Agent-first collaborative AI task queue shared across the React workbench and any external Agent."""

    __tablename__ = "agent_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(default="", index=True)
    job_type: Mapped[str] = mapped_column(index=True)  # ai_variant | grade_submission | step_check | distill_card
    target_agent: Mapped[str] = mapped_column(default="any", index=True)
    status: Mapped[str] = mapped_column(default="pending", index=True)
    # pending | claimed | completed | rejected | cancelled
    claimed_by_token_id: Mapped[int | None] = mapped_column(ForeignKey("agent_tokens.id", ondelete="SET NULL"), default=None)
    claimed_by_agent: Mapped[str] = mapped_column(default="")
    resource_kind: Mapped[str] = mapped_column(default="")  # draft | paper | submission | node
    resource_id: Mapped[int | None] = mapped_column(default=None, index=True)
    slot_index: Mapped[int | None] = mapped_column(default=None)
    expected_revision: Mapped[int | None] = mapped_column(default=None)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, default=None)
    validation_error: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
