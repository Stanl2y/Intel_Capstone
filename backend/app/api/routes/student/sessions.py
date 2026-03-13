from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from mimetypes import guess_type

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import Exam, ExamSession, ExamSessionItem, QuestionAudioAsset, QuestionSetVersion, StudentVoiceProfile
from app.schemas.exam import GeneratedQuestion
from app.schemas.session import (
    ExamSessionAnswerResponse,
    ExamSessionCreate,
    ExamSessionItemResponse,
    ExamSessionResponse,
)
from app.schemas.student import StudentVoiceProfileResponse
from app.services.grading.grading_service import GradingService
from app.services.stt.whisper_service import WhisperService

router = APIRouter(prefix="/student/exam-sessions", tags=["student"])


def _latest_confirmed_question_set(db: Session, exam_id: int) -> QuestionSetVersion:
    version = db.scalar(
        select(QuestionSetVersion)
        .where(QuestionSetVersion.exam_id == exam_id, QuestionSetVersion.status == "confirmed")
        .order_by(QuestionSetVersion.version_no.desc())
    )
    if not version:
        raise HTTPException(status_code=409, detail="Confirm questions before creating a session")
    return version


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _question_from_snapshot(snapshot: dict) -> GeneratedQuestion:
    payload = dict(snapshot)
    payload.setdefault("competency_name", "")
    payload.setdefault("question_type", "understand")
    payload.setdefault("rubric", {})
    payload.setdefault("keywords_required", [])
    payload.setdefault("deduction_criteria", [])
    payload.setdefault("model_answer", "")
    payload.setdefault("evidence_points", [])
    payload.setdefault("score_anchors", {})
    payload.setdefault("source_refs", [])
    payload["validation"] = None
    return GeneratedQuestion.model_validate(payload)


def _voice_profile_response(profile: StudentVoiceProfile) -> StudentVoiceProfileResponse:
    return StudentVoiceProfileResponse.model_validate(profile)


def _session_item_response(item: ExamSessionItem) -> ExamSessionItemResponse:
    question = _question_from_snapshot(item.question_snapshot_json)
    return ExamSessionItemResponse(
        id=item.id,
        question_number=item.question_number,
        status=item.status,
        question=question,
        question_audio_asset_id=item.question_audio_asset_id,
        answer_audio_path=item.answer_audio_path,
        answer_transcript=item.answer_transcript,
        end_reason=item.end_reason,
        score=item.score,
        max_score=item.max_score,
        rationale=item.score_rationale,
        matched_keywords=item.matched_keywords_json,
        missing_keywords=item.missing_keywords_json,
    )


def _build_final_feedback(exam: Exam, items: list[ExamSessionItem]) -> dict:
    total_obtained = sum(item.score for item in items)
    total_possible = max(sum(item.max_score for item in items), 1)
    competency_breakdown: dict[str, dict[str, int]] = {}
    for item in items:
        competency_name = str(item.question_snapshot_json.get("competency_name", "")).strip() or "미분류"
        bucket = competency_breakdown.setdefault(competency_name, {"score": 0, "max_score": 0})
        bucket["score"] += item.score
        bucket["max_score"] += item.max_score
    ordered = sorted(
        competency_breakdown.items(),
        key=lambda entry: (entry[1]["score"] / max(entry[1]["max_score"], 1)),
        reverse=True,
    )
    strengths = [name for name, _ in ordered[:2]]
    weaknesses = [name for name, _ in ordered[-2:]]
    return {
        "summary": f"{exam.title} 응시가 완료되었습니다. 총점 {round(total_obtained / total_possible * exam.total_score)} / {exam.total_score}",
        "strengths": strengths,
        "weaknesses": weaknesses,
        "competency_breakdown": competency_breakdown,
    }


def _session_response(db: Session, session: ExamSession) -> ExamSessionResponse:
    exam = db.get(Exam, session.exam_id)
    voice_profile = db.get(StudentVoiceProfile, session.voice_profile_id)
    items = db.scalars(
        select(ExamSessionItem)
        .where(ExamSessionItem.session_id == session.id)
        .order_by(ExamSessionItem.question_number.asc())
    ).all()
    if not exam or not voice_profile:
        raise HTTPException(status_code=404, detail="Session dependencies not found")
    return ExamSessionResponse(
        id=session.id,
        exam_id=session.exam_id,
        exam_title=exam.title,
        exam_difficulty=exam.difficulty,
        question_set_version_id=session.question_set_version_id,
        student_id=session.student_id,
        voice_profile_id=session.voice_profile_id,
        status=session.status,
        current_question_number=session.current_question_number,
        total_score=session.total_score,
        final_feedback=session.final_feedback_json or {},
        launch_url=f"/student/sessions/{session.id}",
        voice_profile=_voice_profile_response(voice_profile),
        items=[_session_item_response(item) for item in items],
    )


@router.post("", response_model=ExamSessionResponse)
def create_exam_session(payload: ExamSessionCreate, db: Session = Depends(get_db)) -> ExamSessionResponse:
    exam = db.get(Exam, payload.exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    version = _latest_confirmed_question_set(db, payload.exam_id)
    voice_profile = db.get(StudentVoiceProfile, payload.voice_profile_id)
    if not voice_profile or voice_profile.exam_id != payload.exam_id:
        raise HTTPException(status_code=404, detail="Voice profile not found")

    assets = db.scalars(
        select(QuestionAudioAsset)
        .where(
            QuestionAudioAsset.question_set_version_id == version.id,
            QuestionAudioAsset.voice_profile_id == voice_profile.id,
            QuestionAudioAsset.status == "ready",
        )
        .order_by(QuestionAudioAsset.question_number.asc())
    ).all()
    questions = version.snapshot_json.get("questions", [])
    if len(assets) != len(questions):
        raise HTTPException(status_code=409, detail="Generate TTS assets before creating a session")

    asset_map = {asset.question_number: asset for asset in assets}
    session = ExamSession(
        exam_id=payload.exam_id,
        question_set_version_id=version.id,
        student_id=voice_profile.student_id,
        voice_profile_id=voice_profile.id,
        status="ready",
        current_question_number=1,
    )
    db.add(session)
    db.flush()

    for question in questions:
        number = int(question["question_number"])
        db.add(
            ExamSessionItem(
                session_id=session.id,
                question_number=number,
                question_snapshot_json=question,
                question_audio_asset_id=asset_map.get(number).id if number in asset_map else None,
                status="pending",
                max_score=int(question.get("rubric", {}).get("max_score", 5)),
            )
        )

    db.commit()
    db.refresh(session)
    return _session_response(db, session)


@router.get("/{session_id}", response_model=ExamSessionResponse)
def get_exam_session(session_id: int, db: Session = Depends(get_db)) -> ExamSessionResponse:
    session = db.get(ExamSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return _session_response(db, session)


@router.get("/{session_id}/items/{question_number}/question-audio")
def get_question_audio(
    session_id: int,
    question_number: int,
    db: Session = Depends(get_db),
) -> FileResponse:
    item = db.scalar(
        select(ExamSessionItem).where(
            ExamSessionItem.session_id == session_id,
            ExamSessionItem.question_number == question_number,
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Session item not found")
    if not item.question_audio_asset_id:
        raise HTTPException(status_code=404, detail="Question audio asset is not attached to this session item")

    asset = db.get(QuestionAudioAsset, item.question_audio_asset_id)
    if not asset or not asset.audio_path:
        raise HTTPException(status_code=404, detail="Question audio file is unavailable")
    if not os.path.exists(asset.audio_path):
        raise HTTPException(status_code=404, detail="Question audio file does not exist on disk")

    media_type, _ = guess_type(asset.audio_path)
    return FileResponse(
        asset.audio_path,
        media_type=media_type or "application/octet-stream",
        filename=os.path.basename(asset.audio_path),
    )


@router.post("/{session_id}/start", response_model=ExamSessionResponse)
def start_exam_session(session_id: int, db: Session = Depends(get_db)) -> ExamSessionResponse:
    session = db.get(ExamSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status in {"completed", "aborted"}:
        raise HTTPException(status_code=409, detail="Session is already closed")
    session.status = "in_progress"
    session.started_at = session.started_at or datetime.now(timezone.utc)
    session.current_question_number = max(session.current_question_number, 1)
    db.add(session)
    db.commit()
    db.refresh(session)
    return _session_response(db, session)


@router.post("/{session_id}/items/{question_number}/answer-audio", response_model=ExamSessionAnswerResponse)
def submit_answer_audio(
    session_id: int,
    question_number: int,
    answer_audio: UploadFile = File(...),
    answer_transcript: str = Form(default=""),
    end_reason: str = Form(default=""),
    answer_started_at: str = Form(default=""),
    answer_ended_at: str = Form(default=""),
    answer_duration_ms: int = Form(default=0),
    playback_started_at: str = Form(default=""),
    playback_ended_at: str = Form(default=""),
    db: Session = Depends(get_db),
) -> ExamSessionAnswerResponse:
    session = db.get(ExamSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    item = db.scalar(
        select(ExamSessionItem).where(
            ExamSessionItem.session_id == session_id,
            ExamSessionItem.question_number == question_number,
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Session item not found")

    question = _question_from_snapshot(item.question_snapshot_json)

    output_dir = os.path.join(settings.upload_dir, "sessions", f"session_{session.id}")
    os.makedirs(output_dir, exist_ok=True)
    extension = os.path.splitext(answer_audio.filename or "")[1] or ".webm"
    audio_path = os.path.join(output_dir, f"q{question_number:02d}_{uuid.uuid4().hex}{extension}")
    with open(audio_path, "wb") as out:
        out.write(answer_audio.file.read())

    item.status = "transcribing"
    item.answer_audio_path = audio_path
    item.end_reason = end_reason
    item.answer_started_at = _parse_timestamp(answer_started_at)
    item.answer_ended_at = _parse_timestamp(answer_ended_at)
    item.answer_duration_ms = answer_duration_ms
    item.playback_started_at = _parse_timestamp(playback_started_at)
    item.playback_ended_at = _parse_timestamp(playback_ended_at)

    transcript = WhisperService().transcribe(audio_path, fallback_text=answer_transcript)
    item.answer_transcript = transcript
    item.stt_status = "completed" if transcript else "empty"
    item.status = "grading"

    scored = GradingService.score_answer(transcript, question)
    provider_results = scored["provider_results"]
    provider_errors = scored["provider_errors"]
    primary_result = provider_results[0]
    item.score = int(scored["final_score"])
    item.max_score = int(scored["max_score"])
    item.score_rationale = primary_result.rationale
    item.matched_keywords_json = primary_result.matched_keywords
    item.missing_keywords_json = primary_result.missing_keywords
    item.provider_results_json = [result.model_dump() for result in provider_results]
    item.provider_errors_json = provider_errors
    item.grading_feedback_json = {
        "rationale": primary_result.rationale,
        "matched_keywords": primary_result.matched_keywords,
        "missing_keywords": primary_result.missing_keywords,
    }
    item.grading_status = "completed"
    item.status = "graded"
    db.add(item)

    items = db.scalars(
        select(ExamSessionItem)
        .where(ExamSessionItem.session_id == session_id)
        .order_by(ExamSessionItem.question_number.asc())
    ).all()
    is_last_question = question_number == len(items)
    if is_last_question:
        exam = db.get(Exam, session.exam_id)
        session.status = "completed"
        session.submitted_at = datetime.now(timezone.utc)
        session.finished_at = session.submitted_at
        if exam:
            total_obtained = sum(row.score for row in items)
            total_possible = max(sum(row.max_score for row in items), 1)
            session.total_score = round(total_obtained / total_possible * exam.total_score)
            session.final_feedback_json = _build_final_feedback(exam, items)
    else:
        session.status = "in_progress"
        session.current_question_number = question_number + 1
    db.add(session)
    db.commit()
    db.refresh(session)
    db.refresh(item)

    return ExamSessionAnswerResponse(
        session=_session_response(db, session),
        item=_session_item_response(item),
        completed=session.status == "completed",
        next_question_number=None if session.status == "completed" else session.current_question_number,
    )


@router.get("/{session_id}/result", response_model=ExamSessionResponse)
def get_exam_session_result(session_id: int, db: Session = Depends(get_db)) -> ExamSessionResponse:
    session = db.get(ExamSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "completed":
        raise HTTPException(status_code=409, detail="Session is not completed yet")
    return _session_response(db, session)
