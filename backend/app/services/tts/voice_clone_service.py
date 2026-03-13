from __future__ import annotations

import importlib.util
import math
import os
import pickle
from pathlib import Path
from typing import Any

from app.core.config import settings


class VoiceCloneService:
    _model: Any | None = None

    @staticmethod
    def _qwen_runtime_available() -> bool:
        required_modules = ("torch", "qwen_tts", "soundfile")
        return bool(settings.qwen_tts_model_path) and all(importlib.util.find_spec(name) for name in required_modules)

    @classmethod
    def _load_qwen_model(cls):
        if cls._model is not None:
            return cls._model
        if not cls._qwen_runtime_available():
            raise RuntimeError("Local Qwen3-TTS runtime is not configured")

        import torch  # type: ignore
        from qwen_tts import Qwen3TTSModel  # type: ignore

        dtype = getattr(torch, settings.qwen_tts_dtype, None)
        kwargs: dict[str, Any] = {"device_map": settings.qwen_tts_device_map}
        if dtype is not None:
            kwargs["dtype"] = dtype
        if settings.qwen_tts_attn_implementation:
            kwargs["attn_implementation"] = settings.qwen_tts_attn_implementation
        cls._model = Qwen3TTSModel.from_pretrained(settings.qwen_tts_model_path, **kwargs)
        return cls._model

    @staticmethod
    def _estimate_duration_ms(text: str) -> int:
        syllable_like_length = max(len(text.strip()), 1)
        return int(max(1800, math.ceil(syllable_like_length * 82)))

    @classmethod
    def clone_profile(
        cls,
        *,
        profile_id: int,
        reference_audio_path: str,
        reference_text: str,
    ) -> dict[str, str]:
        if cls._qwen_runtime_available():
            if not reference_text.strip() and not settings.qwen_tts_x_vector_only_mode:
                raise RuntimeError("Qwen3-TTS voice cloning requires reference_text unless x_vector_only_mode is enabled")

            model = cls._load_qwen_model()
            prompt = model.create_voice_clone_prompt(
                ref_audio=reference_audio_path,
                ref_text=reference_text.strip(),
                x_vector_only_mode=settings.qwen_tts_x_vector_only_mode,
            )
            output_dir = Path(settings.upload_dir) / "voice-clones"
            output_dir.mkdir(parents=True, exist_ok=True)
            speaker_asset_path = output_dir / f"profile_{profile_id}.pkl"
            with open(speaker_asset_path, "wb") as out:
                pickle.dump(prompt, out)
            return {
                "provider": "qwen3-tts-local",
                "speaker_asset_path": str(speaker_asset_path),
                "cloning_status": "ready",
                "last_error": "",
            }

        if not settings.allow_browser_tts_fallback:
            raise RuntimeError("Local Qwen3-TTS runtime is unavailable and browser fallback is disabled")

        return {
            "provider": "browser-speech-synthesis",
            "speaker_asset_path": reference_audio_path,
            "cloning_status": "ready",
            "last_error": "Local Qwen3-TTS runtime not configured; browser speech synthesis fallback enabled",
        }

    @classmethod
    def synthesize_question(
        cls,
        *,
        exam_id: int,
        version_no: int,
        voice_profile_id: int,
        speaker_asset_path: str,
        provider: str,
        question_number: int,
        text: str,
    ) -> dict[str, Any]:
        output_dir = Path(settings.upload_dir) / "tts" / f"exam_{exam_id}" / f"profile_{voice_profile_id}" / f"v{version_no}"
        output_dir.mkdir(parents=True, exist_ok=True)

        if provider == "qwen3-tts-local" and speaker_asset_path and os.path.exists(speaker_asset_path) and cls._qwen_runtime_available():
            import soundfile as sf  # type: ignore

            model = cls._load_qwen_model()
            with open(speaker_asset_path, "rb") as file_obj:
                voice_clone_prompt = pickle.load(file_obj)
            generated = model.generate_voice_clone(
                text=text,
                language=settings.qwen_tts_language or "ko",
                voice_clone_prompt=voice_clone_prompt,
            )
            wav, sample_rate = generated
            output_path = output_dir / f"q{question_number:02d}.wav"
            sf.write(str(output_path), wav, sample_rate)
            return {
                "provider": "qwen3-tts-local",
                "audio_path": str(output_path),
                "duration_ms": cls._estimate_duration_ms(text),
                "status": "ready",
                "error_message": "",
            }

        if not settings.allow_browser_tts_fallback:
            raise RuntimeError("No usable TTS provider available")

        return {
            "provider": "browser-speech-synthesis",
            "audio_path": "",
            "duration_ms": cls._estimate_duration_ms(text),
            "status": "ready",
            "error_message": "",
        }
