from pydantic import BaseModel, Field


class StudentVoiceProfileCreate(BaseModel):
    exam_id: int
    student_id: str = Field(min_length=1, max_length=100)
    mood_value: str = Field(min_length=1, max_length=100)
    tts_style: dict = Field(default_factory=dict)
    reference_text: str = Field(default="")


class StudentVoiceProfileResponse(BaseModel):
    id: int
    exam_id: int
    student_id: str
    reference_audio_path: str
    reference_text: str
    mood_value: str
    tts_style: dict
    cloning_status: str
    provider: str
    speaker_asset_path: str
    last_error: str

    class Config:
        from_attributes = True


class VoiceReferenceUploadResponse(BaseModel):
    profile_id: int
    reference_audio_path: str
    reference_text: str
    cloning_status: str


class VoiceCloneResponse(BaseModel):
    profile_id: int
    cloning_status: str
    provider: str
    speaker_asset_path: str
    last_error: str = ""
