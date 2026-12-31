import secrets
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.learning import Appeal, Evidence
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_bind_code(length: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    tenant_type: Mapped[str] = mapped_column(String(20), nullable=False, default="tutor")  # tutor | school
    vision_base_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vision_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ai_execution_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="agent_first")  # agent_first | agent_only | api_first
    preferred_agent: Mapped[str] = mapped_column(String(40), nullable=False, default="antigravity")
    vision_agent: Mapped[str | None] = mapped_column(String(40), nullable=True)  # optional override for grade_submission / step_check
    reasoning_agent: Mapped[str | None] = mapped_column(String(40), nullable=True)  # optional override for ai_variant / innovate / distill / review_hints
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    memberships: Mapped[list["TenantMembership"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    classrooms: Mapped[list["Classroom"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    students: Mapped[list["Student"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    exams: Mapped[list["Exam"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    phone_or_email: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(80), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    default_portal: Mapped[str] = mapped_column(String(20), nullable=False, default="teacher")  # teacher | parent
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    memberships: Mapped[list["TenantMembership"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    parent_links: Mapped[list["StudentParentLink"]] = relationship(back_populates="parent_user", cascade="all, delete-orphan")


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_tenant_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="teacher")  # owner | teacher | parent
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tenant: Mapped["Tenant"] = relationship(back_populates="memberships")
    user: Mapped["User"] = relationship(back_populates="memberships")


class Classroom(Base):
    __tablename__ = "classrooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="senior")  # junior | senior
    grade_label: Mapped[str] = mapped_column(String(40), nullable=False, default="高一")
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="tutor_group")  # tutor_group | school_class
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tenant: Mapped["Tenant"] = relationship(back_populates="classrooms")
    students: Mapped[list["Student"]] = relationship(back_populates="classroom")


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    classroom_id: Mapped[int | None] = mapped_column(ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    student_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="senior")  # junior | senior
    grade_label: Mapped[str] = mapped_column(String(40), nullable=False, default="高一")
    bind_code: Mapped[str] = mapped_column(String(12), unique=True, index=True, default=generate_bind_code)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tenant: Mapped["Tenant"] = relationship(back_populates="students")
    classroom: Mapped["Classroom | None"] = relationship(back_populates="students")
    parent_links: Mapped[list["StudentParentLink"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    submissions: Mapped[list["ExamSubmission"]] = relationship(back_populates="student", cascade="all, delete-orphan")


class StudentParentLink(Base):
    __tablename__ = "student_parent_links"
    __table_args__ = (UniqueConstraint("student_id", "parent_user_id", name="uq_student_parent"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    relation_label: Mapped[str] = mapped_column(String(30), nullable=False, default="家长")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    student: Mapped["Student"] = relationship(back_populates="parent_links")
    parent_user: Mapped["User"] = relationship(back_populates="parent_links")


class KnowledgeNode(Base):
    __tablename__ = "knowledge_nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # junior | senior
    subject: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # math | physics | chemistry | biology
    module: Mapped[str] = mapped_column(String(80), nullable=False)  # 大模块，如：函数与导数、力学、有机化学
    chapter: Mapped[str] = mapped_column(String(120), nullable=False)  # 章节
    name: Mapped[str] = mapped_column(String(120), nullable=False)  # 知识点名称
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=3)  # 1-5
    curriculum_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)


class KnowledgeEdge(Base):
    __tablename__ = "knowledge_edges"
    __table_args__ = (
        UniqueConstraint("source_node_id", "target_node_id", "relation_type", name="uq_kg_edge"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # source_node is a prerequisite of target_node (source -> target)
    source_node_id: Mapped[int] = mapped_column(ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    target_node_id: Mapped[int] = mapped_column(ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    relation_type: Mapped[str] = mapped_column(String(20), nullable=False, default="prerequisite")  # prerequisite | related


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    classroom_id: Mapped[int | None] = mapped_column(ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="senior")
    subject: Mapped[str] = mapped_column(String(20), nullable=False)  # math | physics | chemistry | biology
    source_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="free_photo")  # free_photo | omr_sheet
    exam_date: Mapped[date] = mapped_column(Date, default=date.today)
    total_score: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tenant: Mapped["Tenant"] = relationship(back_populates="exams")
    submissions: Mapped[list["ExamSubmission"]] = relationship(back_populates="exam", cascade="all, delete-orphan")


class ExamSubmission(Base):
    __tablename__ = "exam_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploader_role: Mapped[str] = mapped_column(String(20), nullable=False, default="teacher")  # teacher | parent
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="review_needed")  # pending | parsing | review_needed | confirmed
    raw_images: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    total_obtained: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_max: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    parser_provider: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    exam: Mapped["Exam"] = relationship(back_populates="submissions")
    student: Mapped["Student"] = relationship(back_populates="submissions")
    questions: Mapped[list["QuestionRecord"]] = relationship(
        back_populates="submission",
        cascade="all, delete-orphan",
        order_by="QuestionRecord.order_index",
    )


class QuestionRecord(Base):
    __tablename__ = "question_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("exam_submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    question_no: Mapped[str] = mapped_column(String(30), nullable=False)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False, default="calculation")  # choice | fill | experiment | calculation
    stem_latex: Mapped[str] = mapped_column(Text, nullable=False, default="")
    figure_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    student_answer_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    obtained_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    ai_analysis: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.9)
    teacher_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    family_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    slot_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hint_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    grading_meta: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True, default=None)

    evidence: Mapped["Evidence"] = relationship(lazy="selectin")
    appeals: Mapped[list["Appeal"]] = relationship(lazy="selectin")
    submission: Mapped["ExamSubmission"] = relationship(back_populates="questions")
    knowledge_links: Mapped[list["QuestionKnowledgeLink"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
    )


class QuestionKnowledgeLink(Base):
    __tablename__ = "question_knowledge_links"
    __table_args__ = (UniqueConstraint("question_record_id", "knowledge_node_id", name="uq_q_kg"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    question_record_id: Mapped[int] = mapped_column(ForeignKey("question_records.id", ondelete="CASCADE"), nullable=False, index=True)
    knowledge_node_id: Mapped[int] = mapped_column(ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)

    question: Mapped["QuestionRecord"] = relationship(back_populates="knowledge_links")
    knowledge_node: Mapped["KnowledgeNode"] = relationship()


class StudentMasterySnapshot(Base):
    __tablename__ = "student_mastery_snapshots"
    __table_args__ = (UniqueConstraint("student_id", "knowledge_node_id", name="uq_student_kg_mastery"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    knowledge_node_id: Mapped[int] = mapped_column(ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    mastery_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)  # 0-100
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_score_earned: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_score_possible: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error_type_counts: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    knowledge_node: Mapped["KnowledgeNode"] = relationship()
