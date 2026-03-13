from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Exam, QuestionAudioAsset, QuestionSetVersion, StudentVoiceProfile
from app.schemas.session import (
    QuestionAudioAssetResponse,
    QuestionAudioGenerationRequest,
    QuestionAudioGenerationResponse,
)
from app.services.tts.voice_clone_service import VoiceCloneService

router = APIRouter(prefix="/professor/exams", tags=["professor"])


def _latest_confirmed_question_set(db: Session, exam_id: int) -> QuestionSetVersion:
    version = db.scalar(
        select(QuestionSetVersion)
        .where(QuestionSetVersion.exam_id == exam_id, QuestionSetVersion.status == "confirmed")
        .order_by(QuestionSetVersion.version_no.desc())
    )
    if not version:
        raise HTTPException(status_code=409, detail="Confirm questions before generating TTS assets")
    return version


def _serialize_audio_asset(asset: QuestionAudioAsset) -> QuestionAudioAssetResponse:
    return QuestionAudioAssetResponse(
        id=asset.id,
        exam_id=asset.exam_id,
        question_set_version_id=asset.question_set_version_id,
        voice_profile_id=asset.voice_profile_id,
        question_number=asset.question_number,
        script_text=asset.script_text,
        audio_path=asset.audio_path,
        provider=asset.provider,
        status=asset.status,
        duration_ms=asset.duration_ms,
        error_message=asset.error_message,
    )


@router.get("/{exam_id}/tts", response_model=list[QuestionAudioAssetResponse])
def list_question_audio_assets(
    exam_id: int,
    voice_profile_id: int = Query(...),
    db: Session = Depends(get_db),
) -> list[QuestionAudioAssetResponse]:
    assets = db.scalars(
        select(QuestionAudioAsset)
        .where(QuestionAudioAsset.exam_id == exam_id, QuestionAudioAsset.voice_profile_id == voice_profile_id)
        .order_by(QuestionAudioAsset.question_number.asc())
    ).all()
    return [_serialize_audio_asset(asset) for asset in assets]


@router.post("/{exam_id}/tts/generate", response_model=QuestionAudioGenerationResponse)
def generate_question_audio_assets(
    exam_id: int,
    payload: QuestionAudioGenerationRequest,
    db: Session = Depends(get_db),
) -> QuestionAudioGenerationResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    version = _latest_confirmed_question_set(db, exam_id)
    voice_profile = db.get(StudentVoiceProfile, payload.voice_profile_id)
    if not voice_profile or voice_profile.exam_id != exam_id:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    if voice_profile.cloning_status != "ready":
        raise HTTPException(status_code=409, detail="Clone voice profile before generating TTS assets")

    questions = version.snapshot_json.get("questions", [])
    assets: list[QuestionAudioAssetResponse] = []
    for question in questions:
        question_number = int(question["question_number"])
        script_text = str(question["prompt"]).strip()
        asset = db.scalar(
            select(QuestionAudioAsset).where(
                QuestionAudioAsset.question_set_version_id == version.id,
                QuestionAudioAsset.voice_profile_id == voice_profile.id,
                QuestionAudioAsset.question_number == question_number,
            )
        )
        if asset is None:
            asset = QuestionAudioAsset(
                exam_id=exam_id,
                question_set_version_id=version.id,
                voice_profile_id=voice_profile.id,
                question_number=question_number,
                script_text=script_text,
                status="generating",
            )
            db.add(asset)
            db.flush()
        else:
            asset.script_text = script_text
            asset.status = "generating"

        try:
            generated = VoiceCloneService.synthesize_question(
                exam_id=exam_id,
                version_no=version.version_no,
                voice_profile_id=voice_profile.id,
                speaker_asset_path=voice_profile.speaker_asset_path,
                provider=voice_profile.provider,
                question_number=question_number,
                text=script_text,
            )
            asset.audio_path = generated["audio_path"]
            asset.provider = generated["provider"]
            asset.status = generated["status"]
            asset.duration_ms = int(generated["duration_ms"])
            asset.error_message = generated.get("error_message", "")
        except Exception as exc:
            asset.provider = voice_profile.provider
            asset.status = "failed"
            asset.error_message = str(exc)
        db.add(asset)
        assets.append(_serialize_audio_asset(asset))

    db.commit()
    return QuestionAudioGenerationResponse(
        exam_id=exam_id,
        question_set_version_id=version.id,
        voice_profile_id=voice_profile.id,
        provider=voice_profile.provider,
        assets=assets,
    )
