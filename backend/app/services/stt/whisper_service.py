from __future__ import annotations

import importlib.util
from functools import lru_cache

from app.core.config import settings


class WhisperService:
    @staticmethod
    @lru_cache(maxsize=1)
    def _load_model():
        if not settings.whisper_model_size or not importlib.util.find_spec("faster_whisper"):
            return None

        from faster_whisper import WhisperModel  # type: ignore

        return WhisperModel(
            settings.whisper_model_size,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
        )

    def transcribe(self, audio_path: str, fallback_text: str = "") -> str:
        if fallback_text.strip():
            return fallback_text.strip()

        model = self._load_model()
        if model is None:
            return ""

        segments, _ = model.transcribe(audio_path, language="ko")
        return " ".join(segment.text.strip() for segment in segments).strip()
