from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class QuestionAudioAsset(Base):
    __tablename__ = "question_audio_assets"
    __table_args__ = (
        UniqueConstraint(
            "question_set_version_id",
            "voice_profile_id",
            "question_number",
            name="uq_question_audio_version_profile_question",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    question_set_version_id: Mapped[int] = mapped_column(
        ForeignKey("question_set_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    voice_profile_id: Mapped[int] = mapped_column(
        ForeignKey("student_voice_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    script_text: Mapped[str] = mapped_column(Text, nullable=False)
    audio_path: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    provider: Mapped[str] = mapped_column(String(100), nullable=False, default="browser-speech-synthesis")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExamSession(Base):
    __tablename__ = "exam_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    question_set_version_id: Mapped[int] = mapped_column(
        ForeignKey("question_set_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    voice_profile_id: Mapped[int] = mapped_column(
        ForeignKey("student_voice_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft", index=True)
    current_question_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    final_feedback_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    items: Mapped[list["ExamSessionItem"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ExamSessionItem.question_number.asc()",
    )


class ExamSessionItem(Base):
    __tablename__ = "exam_session_items"
    __table_args__ = (UniqueConstraint("session_id", "question_number", name="uq_exam_session_question_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    question_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    question_audio_asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("question_audio_assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending", index=True)
    playback_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    playback_ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    answer_audio_path: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    answer_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    answer_ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    answer_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    end_reason: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    answer_transcript: Mapped[str] = mapped_column(Text, nullable=False, default="")
    stt_status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    grading_status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score_rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    matched_keywords_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    missing_keywords_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    provider_results_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    provider_errors_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    grading_feedback_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped[ExamSession] = relationship(back_populates="items")
