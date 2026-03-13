import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.router import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine


def _ensure_backward_compatible_schema() -> None:
    ddl_statements = [
        "ALTER TABLE exams ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE exams ADD COLUMN IF NOT EXISTS total_score INTEGER NOT NULL DEFAULT 100",
        "ALTER TABLE exams ADD COLUMN IF NOT EXISTS language VARCHAR(20) NOT NULL DEFAULT 'ko'",
        "ALTER TABLE exams ADD COLUMN IF NOT EXISTS generation_style VARCHAR(100) NOT NULL DEFAULT 'strict_oral_exam'",
        "ALTER TABLE exams ADD COLUMN IF NOT EXISTS status VARCHAR(50) NOT NULL DEFAULT 'draft'",
        "ALTER TABLE exams ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW()",
        "ALTER TABLE exam_materials ADD COLUMN IF NOT EXISTS mime_type VARCHAR(100) NOT NULL DEFAULT 'application/pdf'",
        "ALTER TABLE exam_materials ADD COLUMN IF NOT EXISTS page_count INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE exam_materials ADD COLUMN IF NOT EXISTS extract_status VARCHAR(50) NOT NULL DEFAULT 'ready'",
        "ALTER TABLE exam_materials ADD COLUMN IF NOT EXISTS included BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE exam_materials ADD COLUMN IF NOT EXISTS source_hash VARCHAR(128) NOT NULL DEFAULT ''",
        "ALTER TABLE exam_questions ADD COLUMN IF NOT EXISTS blueprint_slot_id INTEGER",
        "ALTER TABLE exam_questions ADD COLUMN IF NOT EXISTS selected_candidate_id INTEGER",
        "ALTER TABLE exam_questions ADD COLUMN IF NOT EXISTS question_type VARCHAR(50) NOT NULL DEFAULT 'concept'",
        "ALTER TABLE exam_questions ADD COLUMN IF NOT EXISTS status VARCHAR(50) NOT NULL DEFAULT 'generated'",
        "ALTER TABLE exam_questions ADD COLUMN IF NOT EXISTS score_anchors_json JSON NOT NULL DEFAULT '{}'::json",
        "ALTER TABLE student_voice_profiles ADD COLUMN IF NOT EXISTS provider VARCHAR(100) NOT NULL DEFAULT 'browser-speech-synthesis'",
        "ALTER TABLE student_voice_profiles ADD COLUMN IF NOT EXISTS speaker_asset_path VARCHAR(500) NOT NULL DEFAULT ''",
        "ALTER TABLE student_voice_profiles ADD COLUMN IF NOT EXISTS last_error TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE student_voice_profiles ADD COLUMN IF NOT EXISTS reference_text TEXT NOT NULL DEFAULT ''",
    ]

    with engine.begin() as connection:
        for statement in ddl_statements:
            connection.execute(text(statement))


def create_app() -> FastAPI:
    app = FastAPI(title=settings.project_name)

    origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.api_prefix)

    @app.on_event("startup")
    def on_startup() -> None:
        os.makedirs(settings.upload_dir, exist_ok=True)
        Base.metadata.create_all(bind=engine)
        _ensure_backward_compatible_schema()

    return app


app = create_app()
