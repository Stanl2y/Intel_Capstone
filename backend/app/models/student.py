from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StudentVoiceProfile(Base):
    __tablename__ = "student_voice_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    reference_audio_path: Mapped[str] = mapped_column(String(500), nullable=False)
    reference_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    mood_value: Mapped[str] = mapped_column(String(100), nullable=False)
    tts_style: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    cloning_status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    provider: Mapped[str] = mapped_column(String(100), nullable=False, default="browser-speech-synthesis")
    speaker_asset_path: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
