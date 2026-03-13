from fastapi import APIRouter

from app.api.routes.health import router as health_router
from app.api.routes.professor.exams import router as professor_exam_router
from app.api.routes.professor.tts import router as professor_tts_router
from app.api.routes.student.sessions import router as student_session_router
from app.api.routes.student.voice_profile import router as student_voice_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(professor_exam_router)
api_router.include_router(professor_tts_router)
api_router.include_router(student_voice_router)
api_router.include_router(student_session_router)
