import os
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import Exam, StudentVoiceProfile
from app.schemas.student import (
    StudentVoiceProfileCreate,
    VoiceCloneResponse,
    VoiceReferenceUploadResponse,
    StudentVoiceProfileResponse,
)
from app.services.tts.voice_clone_service import VoiceCloneService

router = APIRouter(prefix="/students/voice-profiles", tags=["student"])


@router.get("", response_model=list[StudentVoiceProfileResponse])
def list_voice_profiles(
    exam_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[StudentVoiceProfile]:
    query = db.query(StudentVoiceProfile)
    if exam_id is not None:
        query = query.filter(StudentVoiceProfile.exam_id == exam_id)
    return query.order_by(StudentVoiceProfile.id.asc()).all()


@router.get("/{profile_id}", response_model=StudentVoiceProfileResponse)
def get_voice_profile(profile_id: int, db: Session = Depends(get_db)) -> StudentVoiceProfile:
    profile = db.get(StudentVoiceProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    return profile


@router.post("", response_model=StudentVoiceProfileResponse)
def create_voice_profile(payload: StudentVoiceProfileCreate, db: Session = Depends(get_db)) -> StudentVoiceProfile:
    exam = db.get(Exam, payload.exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    profile = StudentVoiceProfile(
        exam_id=payload.exam_id,
        student_id=payload.student_id,
        reference_audio_path="",
        reference_text=payload.reference_text,
        mood_value=payload.mood_value,
        tts_style=payload.tts_style,
        cloning_status="pending",
        provider="qwen3-tts-local",
        speaker_asset_path="",
        last_error="",
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.post("/{profile_id}/reference-audio", response_model=VoiceReferenceUploadResponse)
def upload_reference_audio(
    profile_id: int,
    reference_audio: UploadFile = File(...),
    reference_text: str = Form(default=""),
    db: Session = Depends(get_db),
) -> VoiceReferenceUploadResponse:
    profile = db.get(StudentVoiceProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Voice profile not found")

    os.makedirs(settings.upload_dir, exist_ok=True)
    unique_name = f"voice_{uuid.uuid4()}_{reference_audio.filename}"
    audio_path = os.path.join(settings.upload_dir, unique_name)

    with open(audio_path, "wb") as out:
        out.write(reference_audio.file.read())

    profile.reference_audio_path = audio_path
    profile.reference_text = reference_text.strip() or profile.reference_text
    profile.cloning_status = "uploaded"
    profile.last_error = ""
    db.commit()
    db.refresh(profile)

    return VoiceReferenceUploadResponse(
        profile_id=profile.id,
        reference_audio_path=profile.reference_audio_path,
        reference_text=profile.reference_text,
        cloning_status=profile.cloning_status,
    )


@router.post("/{profile_id}/clone", response_model=VoiceCloneResponse)
def clone_voice_profile(profile_id: int, db: Session = Depends(get_db)) -> VoiceCloneResponse:
    profile = db.get(StudentVoiceProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    if not profile.reference_audio_path:
        raise HTTPException(status_code=400, detail="Upload reference audio first")

    profile.cloning_status = "cloning"
    db.add(profile)
    db.commit()

    try:
        cloned = VoiceCloneService.clone_profile(
            profile_id=profile.id,
            reference_audio_path=profile.reference_audio_path,
            reference_text=profile.reference_text,
        )
        profile.provider = cloned["provider"]
        profile.speaker_asset_path = cloned["speaker_asset_path"]
        profile.cloning_status = cloned["cloning_status"]
        profile.last_error = cloned.get("last_error", "")
    except Exception as exc:
        profile.cloning_status = "failed"
        profile.last_error = str(exc)
    db.add(profile)
    db.commit()
    db.refresh(profile)

    return VoiceCloneResponse(
        profile_id=profile.id,
        cloning_status=profile.cloning_status,
        provider=profile.provider,
        speaker_asset_path=profile.speaker_asset_path,
        last_error=profile.last_error,
    )
