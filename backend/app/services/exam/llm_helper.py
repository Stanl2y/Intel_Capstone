import json
import re
import time
from typing import Any

import httpx

from app.core.config import settings

PINNED_GEMINI_MODEL = "gemini-3-flash-preview"


class GeminiRateLimitError(RuntimeError):
    def __init__(self, message: str, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class ExamLLMService:
    @staticmethod
    def _normalized_gemini_api_key() -> str:
        raw = (settings.gemini_api_key or "").strip()
        if not raw:
            return ""

        matches = re.findall(r"sk-[A-Za-z0-9._-]+", raw)
        if matches:
            return matches[0]

        return raw.split()[0]

    @staticmethod
    def _normalized_gemini_model() -> str:
        return PINNED_GEMINI_MODEL

    @staticmethod
    def _safe_error_message(exc: Exception) -> str:
        message = str(exc)
        message = re.sub(r"(key=)[^&\s]+", r"\1[REDACTED]", message)
        message = re.sub(r"(Bearer\s+)[A-Za-z0-9._-]+", r"\1[REDACTED]", message)
        return message

    @staticmethod
    def _timeout() -> httpx.Timeout:
        read_timeout = float(min(settings.gemini_timeout_seconds, 90))
        return httpx.Timeout(
            connect=3.0,
            write=10.0,
            read=read_timeout,
            pool=5.0,
        )

    @staticmethod
    def _join_url(base_url: str, path: str) -> str:
        return f"{base_url.rstrip('/')}/{path.lstrip('/')}"

    @staticmethod
    def _gemini_request_target() -> tuple[str, dict[str, str], dict[str, str]]:
        base_url = (settings.gemini_base_url or "https://generativelanguage.googleapis.com").strip()
        api_key = ExamLLMService._normalized_gemini_api_key()
        endpoint_path = f"/v1beta/models/{ExamLLMService._normalized_gemini_model()}:generateContent"
        url = ExamLLMService._join_url(base_url, endpoint_path)

        auth_mode = (settings.gemini_auth_mode or "auto").strip().lower()
        if auth_mode == "auto":
            auth_mode = "bearer" if api_key.startswith("sk-") else "query"

        headers: dict[str, str] = {}
        params: dict[str, str] = {}
        if auth_mode == "bearer":
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            params["key"] = api_key

        return url, headers, params

    @staticmethod
    def call_json_model(
        prompt: str,
        schema: dict[str, Any],
        *,
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> tuple[str, dict[str, Any]]:
        errors: list[str] = []

        if ExamLLMService._normalized_gemini_api_key():
            try:
                return ExamLLMService._call_gemini(prompt, schema, temperature, max_output_tokens)
            except Exception as exc:
                errors.append(f"gemini={ExamLLMService._safe_error_message(exc)}")

        if settings.cohere_api_key:
            try:
                return ExamLLMService._call_cohere(prompt, schema, temperature)
            except Exception as exc:
                errors.append(f"cohere={ExamLLMService._safe_error_message(exc)}")

        detail = "; ".join(errors) if errors else "No active LLM provider configured"
        raise RuntimeError(detail)

    @staticmethod
    def call_gemini_json_model(
        prompt: str,
        schema: dict[str, Any],
        *,
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
        retries: int = 2,
    ) -> tuple[str, dict[str, Any]]:
        if not ExamLLMService._normalized_gemini_api_key():
            raise RuntimeError("Gemini API key is not configured")

        last_error: Exception | None = None
        last_retry_after: float | None = None
        for attempt in range(retries + 1):
            try:
                return ExamLLMService._call_gemini(prompt, schema, temperature, max_output_tokens)
            except httpx.HTTPStatusError as exc:
                last_error = exc
                status_code = exc.response.status_code
                retry_after = exc.response.headers.get("retry-after")
                if retry_after:
                    try:
                        last_retry_after = float(retry_after)
                    except ValueError:
                        last_retry_after = None
                if status_code == 429 and attempt >= retries:
                    message = "Gemini rate limit exceeded"
                    if last_retry_after:
                        message += f"; retry after about {int(last_retry_after)}s"
                    raise GeminiRateLimitError(message, retry_after_seconds=last_retry_after) from exc
                if attempt >= retries or status_code not in {429, 500, 502, 503, 504}:
                    raise
                time.sleep(last_retry_after or (2.0 * (attempt + 1)))
            except httpx.TimeoutException as exc:
                last_error = exc
                if attempt >= retries:
                    raise
                time.sleep(1.5 * (attempt + 1))
            except Exception as exc:
                last_error = exc
                if attempt >= retries:
                    raise
                time.sleep(1.0 * (attempt + 1))

        raise RuntimeError(ExamLLMService._safe_error_message(last_error) if last_error else "Gemini call failed")

    @staticmethod
    def _call_gemini(
        prompt: str,
        schema: dict[str, Any],
        temperature: float,
        max_output_tokens: int | None,
    ) -> tuple[str, dict[str, Any]]:
        url, headers, params = ExamLLMService._gemini_request_target()
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
                "maxOutputTokens": max_output_tokens or settings.gemini_max_output_tokens,
            },
        }
        with httpx.Client(timeout=ExamLLMService._timeout()) as client:
            response = client.post(
                url,
                params=params,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        candidates = data.get("candidates", [])
        if not candidates:
            raise ValueError("Gemini returned no candidates")

        parts = candidates[0].get("content", {}).get("parts", [])
        raw_text = "\n".join(part.get("text", "") for part in parts if "text" in part).strip()
        if not raw_text:
            raise ValueError("Gemini returned empty content")

        try:
            parsed = ExamLLMService._parse_json(raw_text)
        except json.JSONDecodeError as exc:
            raise ValueError("Gemini returned malformed JSON") from exc

        return f"gemini:{ExamLLMService._normalized_gemini_model()}", parsed

    @staticmethod
    def _call_cohere(prompt: str, schema: dict[str, Any], temperature: float) -> tuple[str, dict[str, Any]]:
        payload = {
            "model": settings.cohere_model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object", "schema": schema},
            "temperature": temperature,
        }
        with httpx.Client(timeout=ExamLLMService._timeout()) as client:
            response = client.post(
                "https://api.cohere.com/v2/chat",
                headers={
                    "Authorization": f"Bearer {settings.cohere_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        content = data.get("message", {}).get("content", [])
        raw_text = "\n".join(item.get("text", "") for item in content if item.get("type") == "text").strip()
        if not raw_text:
            raise ValueError("Cohere returned empty content")

        return f"cohere:{settings.cohere_model}", ExamLLMService._parse_json(raw_text)

    @staticmethod
    def _parse_json(raw_text: str) -> dict[str, Any]:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.replace("```json", "").replace("```", "").strip()

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise
            parsed = json.loads(cleaned[start : end + 1])

        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object response")
        return parsed
