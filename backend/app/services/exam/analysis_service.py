import re
from collections import Counter

from app.services.exam.llm_helper import ExamLLMService
from app.services.exam.text_quality import (
    extract_candidate_phrases,
    extract_candidate_terms,
    extract_topic_label,
    sanitize_terms,
    select_preferred_terms,
)


class ExamAnalysisService:
    @staticmethod
    def analyze_exam(
        *,
        title: str,
        difficulty: str,
        chunks: list[dict],
        allow_llm: bool = True,
    ) -> tuple[dict, str, str | None]:
        if not chunks:
            analysis = ExamAnalysisService._heuristic_analysis(title=title, difficulty=difficulty, chunks=chunks)
            return analysis, "heuristic", "No chunks available for LLM analysis"

        if allow_llm:
            try:
                provider, payload = ExamLLMService.call_json_model(
                    ExamAnalysisService._build_prompt(title=title, difficulty=difficulty, chunks=chunks),
                    ExamAnalysisService._analysis_schema(),
                    temperature=0.1,
                    max_output_tokens=4096,
                )
                normalized = ExamAnalysisService._normalize_payload(payload)
                return normalized, provider, None
            except Exception as exc:
                analysis = ExamAnalysisService._heuristic_analysis(title=title, difficulty=difficulty, chunks=chunks)
                return analysis, "heuristic", str(exc)

        analysis = ExamAnalysisService._heuristic_analysis(title=title, difficulty=difficulty, chunks=chunks)
        return analysis, "heuristic", None

    @staticmethod
    def _build_prompt(*, title: str, difficulty: str, chunks: list[dict]) -> str:
        rendered_chunks = []
        for chunk in chunks[:16]:
            rendered_chunks.append(
                f"- chunk_id={chunk['id']} page={chunk['page_number']} keywords={chunk.get('keywords', [])}\n"
                f"  text={chunk['text'][:700]}"
            )
        corpus = "\n".join(rendered_chunks)

        return f"""
당신은 업로드된 학습 자료를 분석하는 교육 설계 전문가입니다.
도메인을 미리 가정하지 말고, 제공된 자료 내용만 바탕으로 시험 설계에 필요한 분석 결과를 만드십시오.

시험명:
{title}

요구 난이도:
{difficulty}

자료 청크:
{corpus}

지시:
- 주요 주제, 핵심 개념, 비교 가능한 개념 쌍, 적용 가능한 주제, 오개념 후보를 정리하십시오.
- 어떤 PDF가 들어오더라도 통용되는 범용 평가 역량과 자료 특화 역량을 제안하십시오.
- 반드시 JSON 객체만 출력하십시오.
""".strip()

    @staticmethod
    def _analysis_schema() -> dict:
        return {
            "type": "object",
            "properties": {
                "domain_guess": {"type": "string"},
                "summary": {"type": "string"},
                "major_topics": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "subtopics": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["name", "subtopics"],
                    },
                },
                "core_concepts": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "description": {"type": "string"},
                        },
                        "required": ["name", "description"],
                    },
                },
                "comparison_pairs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "concept_a": {"type": "string"},
                            "concept_b": {"type": "string"},
                            "difference_focus": {"type": "string"},
                        },
                        "required": ["concept_a", "concept_b", "difference_focus"],
                    },
                },
                "application_opportunities": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "topic": {"type": "string"},
                            "why_it_is_assessable": {"type": "string"},
                        },
                        "required": ["topic", "why_it_is_assessable"],
                    },
                },
                "common_misconceptions": {"type": "array", "items": {"type": "string"}},
                "suggested_competencies": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "description": {"type": "string"},
                        },
                        "required": ["name", "description"],
                    },
                },
            },
            "required": [
                "domain_guess",
                "summary",
                "major_topics",
                "core_concepts",
                "comparison_pairs",
                "application_opportunities",
                "common_misconceptions",
                "suggested_competencies",
            ],
        }

    @staticmethod
    def _normalize_payload(payload: dict) -> dict:
        return {
            "domain_guess": str(payload.get("domain_guess", "")).strip(),
            "summary": str(payload.get("summary", "")).strip(),
            "major_topics": payload.get("major_topics", []) or [],
            "core_concepts": payload.get("core_concepts", []) or [],
            "comparison_pairs": payload.get("comparison_pairs", []) or [],
            "application_opportunities": payload.get("application_opportunities", []) or [],
            "common_misconceptions": payload.get("common_misconceptions", []) or [],
            "suggested_competencies": payload.get("suggested_competencies", []) or [],
        }

    @staticmethod
    def _heuristic_analysis(*, title: str, difficulty: str, chunks: list[dict]) -> dict:
        keywords: Counter[str] = Counter()
        topic_labels: list[str] = []
        comparison_pairs: list[dict] = []
        for chunk in chunks:
            phrase_terms = extract_candidate_phrases(chunk.get("text", ""), limit=6)
            cleaned_keywords = sanitize_terms(chunk.get("keywords", []), limit=6)
            derived_terms = extract_candidate_terms(chunk.get("text", ""), limit=6)
            keywords.update(phrase_terms)
            keywords.update(cleaned_keywords)
            keywords.update(derived_terms)

            topic_label = extract_topic_label(chunk.get("text", ""), phrase_terms + cleaned_keywords + derived_terms)
            if topic_label:
                topic_labels.extend(segment.strip() for segment in topic_label.split(",") if segment.strip())

            comparison_pairs.extend(ExamAnalysisService._extract_comparison_pairs(chunk.get("text", "")))

        top_keywords = select_preferred_terms(
            [word for word, _ in keywords.most_common(16)] + topic_labels,
            limit=8,
        )
        if not top_keywords:
            top_keywords = ["자료 핵심 개념", "주요 원리", "적용 사례"]

        major_topics = [
            {"name": keyword, "subtopics": top_keywords[index + 1 : index + 3]}
            for index, keyword in enumerate(top_keywords[:4])
        ]
        core_concepts = [{"name": keyword, "description": f"{keyword}와 관련된 핵심 개념"} for keyword in top_keywords[:6]]
        comparison_pairs = comparison_pairs[:3]
        if len(comparison_pairs) == 0 and len(top_keywords) >= 2:
            comparison_pairs.append(
                {
                    "concept_a": top_keywords[0],
                    "concept_b": top_keywords[1],
                    "difference_focus": "자료에서 두 개념의 역할 또는 특징 차이",
                }
            )

        application_opportunities = [
            {
                "topic": keyword,
                "why_it_is_assessable": "자료의 개념을 실제 설명형 또는 적용형 질문으로 전개하기 적합",
            }
            for keyword in top_keywords[:3]
        ]

        suggested_competencies = [
            {"name": "개념 이해", "description": "핵심 개념을 정확히 정의하고 설명하는 능력"},
            {"name": "비교 분석", "description": "관련 개념의 차이와 공통점을 설명하는 능력"},
            {"name": "적용 및 해석", "description": "자료 내용을 사례나 문제 상황에 적용하는 능력"},
        ]
        if top_keywords:
            suggested_competencies.append(
                {
                    "name": f"{top_keywords[0]} 중심 설명",
                    "description": "자료 특화 핵심 주제를 중심으로 논리적으로 설명하는 능력",
                }
            )

        return {
            "domain_guess": title or top_keywords[0],
            "summary": f"업로드된 PDF 자료에서 {', '.join(top_keywords[:3])}을 중심으로 {difficulty} 난이도 구술평가를 설계하기 위한 분석 결과",
            "major_topics": major_topics,
            "core_concepts": core_concepts,
            "comparison_pairs": comparison_pairs,
            "application_opportunities": application_opportunities,
            "common_misconceptions": [f"{keyword}의 정의 또는 역할 혼동" for keyword in top_keywords[:4]],
            "suggested_competencies": suggested_competencies,
        }

    @staticmethod
    def _extract_comparison_pairs(text: str) -> list[dict]:
        pairs: list[dict] = []
        patterns = [
            r"([A-Za-z][A-Za-z\s-]{2,40}?) differs from ([A-Za-z][A-Za-z\s-]{2,40}?)(?: because| while|,|\\.)",
            r"([A-Za-z][A-Za-z\s-]{2,40}?) versus ([A-Za-z][A-Za-z\s-]{2,40}?)(?:,|\\.)",
        ]

        for pattern in patterns:
            for left, right in re.findall(pattern, text, flags=re.IGNORECASE):
                terms = sanitize_terms([left.strip(), right.strip()], limit=2)
                if len(terms) < 2:
                    continue
                pairs.append(
                    {
                        "concept_a": terms[0],
                        "concept_b": terms[1],
                        "difference_focus": "자료에서 두 개념의 차이와 연결 관계",
                    }
                )
        return pairs
