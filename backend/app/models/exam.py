from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    difficulty: Mapped[str] = mapped_column(String(50), nullable=False)
    question_count: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    total_score: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    language: Mapped[str] = mapped_column(String(20), nullable=False, default="ko")
    generation_style: Mapped[str] = mapped_column(String(100), nullable=False, default="strict_oral_exam")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft", index=True)
    rubric: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    materials: Mapped[list["ExamMaterial"]] = relationship(back_populates="exam", cascade="all, delete-orphan")
    analysis: Mapped["ExamAnalysis | None"] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
        uselist=False,
    )
    competencies: Mapped[list["ExamCompetency"]] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
    )
    scoring_policy: Mapped["ExamScoringPolicy | None"] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
        uselist=False,
    )
    deduction_rules: Mapped[list["ExamDeductionRule"]] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
    )
    blueprint_slots: Mapped[list["QuestionBlueprintSlot"]] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
    )
    questions: Mapped[list["ExamQuestion"]] = relationship(back_populates="exam", cascade="all, delete-orphan")
    candidate_questions: Mapped[list["QuestionCandidate"]] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
    )
    question_set_versions: Mapped[list["QuestionSetVersion"]] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
    )


class ExamMaterial(Base):
    __tablename__ = "exam_materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False, default="application/pdf")
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extract_status: Mapped[str] = mapped_column(String(50), nullable=False, default="ready", index=True)
    included: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_hash: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    exam: Mapped[Exam] = relationship(back_populates="materials")
    chunks: Mapped[list["MaterialChunk"]] = relationship(back_populates="material", cascade="all, delete-orphan")
    question_source_refs: Mapped[list["QuestionSourceRef"]] = relationship(
        back_populates="material",
        cascade="all, delete-orphan",
    )


class MaterialChunk(Base):
    __tablename__ = "material_chunks"
    __table_args__ = (UniqueConstraint("material_id", "page_number", "chunk_index", name="uq_material_chunk_page"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    material_id: Mapped[int] = mapped_column(
        ForeignKey("exam_materials.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    keywords_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    embedding_status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    searchable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    material: Mapped[ExamMaterial] = relationship(back_populates="chunks")


class ExamAnalysis(Base):
    __tablename__ = "exam_analysis"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    domain_guess: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    major_topics_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    core_concepts_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    comparison_pairs_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    application_opportunities_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    common_misconceptions_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    suggested_competencies_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    exam: Mapped[Exam] = relationship(back_populates="analysis")


class ExamCompetency(Base):
    __tablename__ = "exam_competencies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, default="preset")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    good_answer_traits_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    common_misconceptions_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    target_question_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    exam: Mapped[Exam] = relationship(back_populates="competencies")
    blueprint_slots: Mapped[list["QuestionBlueprintSlot"]] = relationship(back_populates="competency")
    candidates: Mapped[list["QuestionCandidate"]] = relationship(back_populates="competency")


class ExamScoringPolicy(Base):
    __tablename__ = "exam_scoring_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    distribution_mode: Mapped[str] = mapped_column(String(50), nullable=False, default="weighted_by_competency")
    partial_credit_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    evidence_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    outside_knowledge_policy: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="strictly_pdf_only",
    )
    default_keyword_min: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    default_keyword_max: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    default_source_ref_min: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    default_source_ref_max: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    policy_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    exam: Mapped[Exam] = relationship(back_populates="scoring_policy")


class ExamDeductionRule(Base):
    __tablename__ = "exam_deduction_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    points_deducted: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    applies_to_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    exam: Mapped[Exam] = relationship(back_populates="deduction_rules")


class QuestionBlueprintSlot(Base):
    __tablename__ = "question_blueprint_slots"
    __table_args__ = (UniqueConstraint("exam_id", "question_number", name="uq_exam_blueprint_question_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    competency_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_competencies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    question_type: Mapped[str] = mapped_column(String(50), nullable=False, default="understand")
    difficulty: Mapped[str] = mapped_column(String(50), nullable=False, default="medium")
    target_score: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    target_concepts_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    coverage_keywords_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    must_include_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_chunk_ids_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft")

    exam: Mapped[Exam] = relationship(back_populates="blueprint_slots")
    competency: Mapped["ExamCompetency | None"] = relationship(back_populates="blueprint_slots")
    candidates: Mapped[list["QuestionCandidate"]] = relationship(
        back_populates="blueprint_slot",
        cascade="all, delete-orphan",
    )
    selected_questions: Mapped[list["ExamQuestion"]] = relationship(back_populates="blueprint_slot")


class QuestionCandidate(Base):
    __tablename__ = "question_candidates"
    __table_args__ = (UniqueConstraint("blueprint_slot_id", "candidate_index", name="uq_blueprint_candidate_index"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    blueprint_slot_id: Mapped[int] = mapped_column(
        ForeignKey("question_blueprint_slots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    competency_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_competencies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    candidate_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[str] = mapped_column(String(50), nullable=False, default="understand")
    target_score: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    keywords_required_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deduction_criteria_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    model_answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_points_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    acceptable_answer_traits_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    common_misconceptions_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    score_anchors_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source_refs_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    generator_model: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    exam: Mapped[Exam] = relationship(back_populates="candidate_questions")
    blueprint_slot: Mapped[QuestionBlueprintSlot] = relationship(back_populates="candidates")
    competency: Mapped["ExamCompetency | None"] = relationship(back_populates="candidates")
    finalized_questions: Mapped[list["ExamQuestion"]] = relationship(back_populates="selected_candidate")


class ExamQuestion(Base):
    __tablename__ = "exam_questions"
    __table_args__ = (UniqueConstraint("exam_id", "question_number", name="uq_exam_question_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    blueprint_slot_id: Mapped[int | None] = mapped_column(
        ForeignKey("question_blueprint_slots.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    selected_candidate_id: Mapped[int | None] = mapped_column(
        ForeignKey("question_candidates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[str] = mapped_column(String(50), nullable=False, default="understand")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="generated")
    rubric: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    keywords_required: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    deduction_criteria: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    model_answer: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_points: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    score_anchors_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    exam: Mapped[Exam] = relationship(back_populates="questions")
    blueprint_slot: Mapped["QuestionBlueprintSlot | None"] = relationship(back_populates="selected_questions")
    selected_candidate: Mapped["QuestionCandidate | None"] = relationship(back_populates="finalized_questions")
    source_refs: Mapped[list["QuestionSourceRef"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
    )
    validation_runs: Mapped[list["QuestionValidationRun"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
    )


class QuestionSourceRef(Base):
    __tablename__ = "question_source_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("exam_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id: Mapped[int] = mapped_column(
        ForeignKey("exam_materials.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id: Mapped[int | None] = mapped_column(
        ForeignKey("material_chunks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    relevance_note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    question: Mapped[ExamQuestion] = relationship(back_populates="source_refs")
    material: Mapped[ExamMaterial] = relationship(back_populates="question_source_refs")


class QuestionValidationRun(Base):
    __tablename__ = "question_validation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("exam_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    validator_model: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scope_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    competency_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    difficulty_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rubric_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duplicate_risk: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    issues_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    question: Mapped[ExamQuestion] = relationship(back_populates="validation_runs")


class QuestionSetVersion(Base):
    __tablename__ = "question_set_versions"
    __table_args__ = (UniqueConstraint("exam_id", "version_no", name="uq_exam_question_set_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft")
    snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    exam: Mapped[Exam] = relationship(back_populates="question_set_versions")
