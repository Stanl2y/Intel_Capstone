import json
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.exam import GeneratedQuestion, ProviderGradeResult
from app.services.exam.llm_helper import ExamLLMService


class GradingService:
    @staticmethod
    def score_answer(answer_text: str, question: GeneratedQuestion) -> dict[str, Any]:
        provider_results: list[ProviderGradeResult] = []
        provider_errors: list[str] = []

        if ExamLLMService._normalized_gemini_api_key():
            try:
                provider_results.append(GradingService._score_with_gemini(answer_text, question))
            except Exception as exc:
                provider_errors.append(f"gemini={exc}")

        if settings.cohere_api_key:
            try:
                provider_results.append(GradingService._score_with_cohere(answer_text, question))
            except Exception as exc:
                provider_errors.append(f"cohere={exc}")

        if not provider_results:
            provider_results.append(GradingService._score_with_heuristic(answer_text, question))

        final_score = round(sum(result.score for result in provider_results) / len(provider_results))
        return {
            "max_score": int(question.rubric.get("max_score", 5)),
            "final_score": final_score,
            "provider_results": provider_results,
            "provider_errors": provider_errors,
        }

    @staticmethod
    def _score_with_gemini(answer_text: str, question: GeneratedQuestion) -> ProviderGradeResult:
        prompt = GradingService._build_grading_prompt(answer_text, question)
        url, headers, params = ExamLLMService._gemini_request_target()
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseJsonSchema": GradingService._grading_schema(),
                "maxOutputTokens": 2048,
            },
        }
        timeout = httpx.Timeout(connect=10.0, write=30.0, read=float(settings.gemini_timeout_seconds), pool=10.0)
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                url,
                params=params,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        parts = data.get("candidates", [])[0].get("content", {}).get("parts", [])
        raw_text = "\n".join(part.get("text", "") for part in parts if "text" in part).strip()
        parsed = ExamLLMService._parse_json(raw_text)
        return ProviderGradeResult(provider=f"gemini:{ExamLLMService._normalized_gemini_model()}", **parsed)

    @staticmethod
    def _score_with_cohere(answer_text: str, question: GeneratedQuestion) -> ProviderGradeResult:
        prompt = GradingService._build_grading_prompt(answer_text, question)
        payload = {
            "model": settings.cohere_model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object", "schema": GradingService._grading_schema()},
            "temperature": 0,
        }
        timeout = httpx.Timeout(connect=10.0, write=30.0, read=float(settings.gemini_timeout_seconds), pool=10.0)
        with httpx.Client(timeout=timeout) as client:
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
        parsed = json.loads(raw_text)
        return ProviderGradeResult(provider=f"cohere:{settings.cohere_model}", **parsed)

    @staticmethod
    def _build_grading_prompt(answer_text: str, question: GeneratedQuestion) -> str:
        return f"""
당신은 대학 구술 평가 채점관입니다.
아래 문항과 루브릭을 기준으로 학생 답변을 채점하십시오.

문항:
{question.prompt}

최대 점수:
{question.rubric.get('max_score', 5)}

필수 키워드:
{json.dumps(question.keywords_required, ensure_ascii=False)}

감점 기준:
{json.dumps(question.deduction_criteria, ensure_ascii=False)}

모범 답안:
{question.model_answer}

학생 답변:
{answer_text}

반드시 JSON 객체로만 응답:
{{
  "score": 4,
  "rationale": "채점 근거",
  "matched_keywords": ["키워드1"],
  "missing_keywords": ["키워드2"]
}}
""".strip()

    @staticmethod
    def _grading_schema() -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "score": {"type": "integer"},
                "rationale": {"type": "string"},
                "matched_keywords": {"type": "array", "items": {"type": "string"}},
                "missing_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["score", "rationale", "matched_keywords", "missing_keywords"],
        }

    @staticmethod
    def _score_with_heuristic(answer_text: str, question: GeneratedQuestion) -> ProviderGradeResult:
        normalized_answer = answer_text.strip().lower()
        normalized_keywords = [keyword.strip() for keyword in question.keywords_required if keyword.strip()]
        matched_keywords = [
            keyword for keyword in normalized_keywords if keyword.lower() in normalized_answer
        ]
        missing_keywords = [keyword for keyword in normalized_keywords if keyword not in matched_keywords]
        max_score = int(question.rubric.get("max_score", 5))

        if not normalized_answer:
            return ProviderGradeResult(
                provider="heuristic",
                score=0,
                rationale="전사된 답변이 비어 있어 채점 기준을 충족하지 못했습니다.",
                matched_keywords=[],
                missing_keywords=normalized_keywords,
            )

        coverage = len(matched_keywords) / max(len(normalized_keywords), 1)
        score = min(max_score, max(0, round(max_score * coverage)))
        if coverage >= 0.8:
            rationale = "핵심 키워드를 대부분 포함해 문항의 주요 요구를 충족했습니다."
        elif coverage >= 0.4:
            rationale = "핵심 키워드를 일부 포함했지만, 중요한 개념이 누락되었습니다."
        else:
            rationale = "핵심 키워드 충족률이 낮아 답변 근거가 부족합니다."

        return ProviderGradeResult(
            provider="heuristic",
            score=score,
            rationale=rationale,
            matched_keywords=matched_keywords,
            missing_keywords=missing_keywords,
        )
