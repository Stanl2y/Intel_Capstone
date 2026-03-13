from pydantic import BaseModel, Field

from app.schemas.exam import GeneratedQuestion
from app.schemas.student import StudentVoiceProfileResponse


class QuestionAudioGenerationRequest(BaseModel):
    voice_profile_id: int


class QuestionAudioAssetResponse(BaseModel):
    id: int
    exam_id: int
    question_set_version_id: int
    voice_profile_id: int
    question_number: int
    script_text: str
    audio_path: str
    provider: str
    status: str
    duration_ms: int
    error_message: str = ""

    class Config:
        from_attributes = True


class QuestionAudioGenerationResponse(BaseModel):
    exam_id: int
    question_set_version_id: int
    voice_profile_id: int
    provider: str
    assets: list[QuestionAudioAssetResponse] = Field(default_factory=list)


class ExamSessionCreate(BaseModel):
    exam_id: int
    voice_profile_id: int


class ExamSessionItemResponse(BaseModel):
    id: int
    question_number: int
    status: str
    question: GeneratedQuestion
    question_audio_asset_id: int | None = None
    answer_audio_path: str = ""
    answer_transcript: str = ""
    end_reason: str = ""
    score: int = 0
    max_score: int = 0
    rationale: str = ""
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)


class ExamSessionResponse(BaseModel):
    id: int
    exam_id: int
    exam_title: str
    exam_difficulty: str
    question_set_version_id: int
    student_id: str
    voice_profile_id: int
    status: str
    current_question_number: int
    total_score: int = 0
    final_feedback: dict = Field(default_factory=dict)
    launch_url: str
    voice_profile: StudentVoiceProfileResponse
    items: list[ExamSessionItemResponse] = Field(default_factory=list)


class ExamSessionAnswerResponse(BaseModel):
    session: ExamSessionResponse
    item: ExamSessionItemResponse
    completed: bool
    next_question_number: int | None = None
