from collections import deque

from app.services.exam.llm_helper import ExamLLMService
from app.services.exam.text_quality import (
    extract_candidate_phrases,
    extract_candidate_terms,
    extract_topic_label,
    sanitize_terms,
    select_preferred_terms,
)


class ExamBlueprintService:
    QUESTION_TYPES = {"recall", "understand", "apply", "analyze", "evaluate"}

    @staticmethod
    def generate_blueprint(
        *,
        exam_id: int,
        difficulty: str,
        question_count: int,
        total_score: int,
        competencies: list[dict],
        analysis: dict,
        chunks: list[dict],
        allow_llm: bool = True,
    ) -> tuple[dict, str, str | None]:
        if allow_llm:
            try:
                provider, payload = ExamLLMService.call_json_model(
                    ExamBlueprintService._build_prompt(
                        difficulty=difficulty,
                        question_count=question_count,
                        total_score=total_score,
                        competencies=competencies,
                        analysis=analysis,
                        chunks=chunks,
                    ),
                    ExamBlueprintService._schema(),
                    temperature=0.1,
                    max_output_tokens=4096,
                )
                normalized = ExamBlueprintService._normalize_payload(
                    exam_id=exam_id,
                    payload=payload,
                    question_count=question_count,
                    total_score=total_score,
                    competencies=competencies,
                    chunks=chunks,
                    difficulty=difficulty,
                )
                return normalized, provider, None
            except Exception as exc:
                normalized = ExamBlueprintService._heuristic_blueprint(
                    exam_id=exam_id,
                    difficulty=difficulty,
                    question_count=question_count,
                    total_score=total_score,
                    competencies=competencies,
                    analysis=analysis,
                    chunks=chunks,
                )
                return normalized, "heuristic", str(exc)

        normalized = ExamBlueprintService._heuristic_blueprint(
            exam_id=exam_id,
            difficulty=difficulty,
            question_count=question_count,
            total_score=total_score,
            competencies=competencies,
            analysis=analysis,
            chunks=chunks,
        )
        return normalized, "heuristic", None

    @staticmethod
    def _build_prompt(
        *,
        difficulty: str,
        question_count: int,
        total_score: int,
        competencies: list[dict],
        analysis: dict,
        chunks: list[dict],
    ) -> str:
        competency_lines = "\n".join(
            f"- competency_id={item['id']} name={item['name']} target_question_count={item['target_question_count']} description={item['description']}"
            for item in competencies
        )
        chunk_lines = "\n".join(
            f"- chunk_id={chunk['id']} page={chunk['page_number']} keywords={chunk.get('keywords', [])}"
            for chunk in chunks[:24]
        )

        return f"""
당신은 대학 구술평가를 설계하는 시험 기획자입니다.
업로드된 PDF 분석 결과와 교수자 설정을 바탕으로 총 {question_count}문항의 시험 블루프린트를 만드십시오.

난이도:
{difficulty}

총점:
{total_score}

활성 역량:
{competency_lines}

자료 분석 요약:
{analysis}

사용 가능한 자료 청크:
{chunk_lines}

지시:
- 전체 문항 수는 정확히 {question_count}개여야 합니다.
- 전체 점수 합은 정확히 {total_score}점이어야 합니다.
- 각 슬롯은 하나의 중심 역량만 가져야 합니다.
- 모든 슬롯은 source_chunk_ids를 2개 이상 가져야 합니다.
        - question_type은 recall, understand, apply, analyze, evaluate 중 하나만 사용하십시오.
- 반드시 JSON 객체만 출력하십시오.
""".strip()

    @staticmethod
    def _schema() -> dict:
        return {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "slots": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question_number": {"type": "integer"},
                            "competency_id": {"type": "integer"},
                            "question_type": {"type": "string"},
                            "difficulty": {"type": "string"},
                            "target_score": {"type": "integer"},
                            "target_concepts": {"type": "array", "items": {"type": "string"}},
                            "coverage_keywords": {"type": "array", "items": {"type": "string"}},
                            "must_include": {"type": "array", "items": {"type": "string"}},
                            "source_chunk_ids": {"type": "array", "items": {"type": "integer"}},
                        },
                        "required": [
                            "question_number",
                            "competency_id",
                            "question_type",
                            "difficulty",
                            "target_score",
                            "target_concepts",
                            "coverage_keywords",
                            "must_include",
                            "source_chunk_ids",
                        ],
                    },
                },
            },
            "required": ["summary", "slots"],
        }

    @staticmethod
    def _normalize_payload(
        *,
        exam_id: int,
        payload: dict,
        question_count: int,
        total_score: int,
        competencies: list[dict],
        chunks: list[dict],
        difficulty: str,
    ) -> dict:
        chunk_ids = [chunk["id"] for chunk in chunks]
        fallback = ExamBlueprintService._heuristic_blueprint(
            exam_id=exam_id,
            difficulty=difficulty,
            question_count=question_count,
            total_score=total_score,
            competencies=competencies,
            analysis={},
            chunks=chunks,
        )
        slot_defaults = {slot["question_number"]: slot for slot in fallback["slots"]}
        slots = []

        for index, raw_slot in enumerate((payload.get("slots") or [])[:question_count], start=1):
            default_slot = slot_defaults.get(index, {})
            source_chunk_ids = [
                int(chunk_id)
                for chunk_id in raw_slot.get("source_chunk_ids", [])
                if int(chunk_id) in chunk_ids
            ]
            if len(source_chunk_ids) < 2:
                source_chunk_ids = default_slot.get("source_chunk_ids", [])

            target_concepts = sanitize_terms(raw_slot.get("target_concepts", []), limit=3) or default_slot.get(
                "target_concepts", []
            )
            coverage_keywords = sanitize_terms(
                raw_slot.get("coverage_keywords", []) + target_concepts,
                limit=4,
            ) or default_slot.get("coverage_keywords", [])
            must_include = [str(value).strip() for value in raw_slot.get("must_include", []) if str(value).strip()] or default_slot.get(
                "must_include", []
            )
            question_type = ExamBlueprintService._normalize_question_type(
                raw_slot.get("question_type") or default_slot.get("question_type") or "understand"
            )
            if question_type not in ExamBlueprintService.QUESTION_TYPES:
                question_type = ExamBlueprintService._normalize_question_type(default_slot.get("question_type", "understand"))

            slots.append(
                {
                    "question_number": index,
                    "competency_id": int(raw_slot.get("competency_id") or default_slot.get("competency_id") or competencies[0]["id"]),
                    "question_type": question_type,
                    "difficulty": str(raw_slot.get("difficulty") or difficulty),
                    "target_score": int(raw_slot.get("target_score") or default_slot.get("target_score") or 5),
                    "target_concepts": target_concepts,
                    "coverage_keywords": coverage_keywords,
                    "must_include": must_include,
                    "source_chunk_ids": source_chunk_ids,
                }
            )

        if len(slots) < question_count:
            existing_numbers = {slot["question_number"] for slot in slots}
            for slot in fallback["slots"]:
                if slot["question_number"] not in existing_numbers:
                    slots.append(slot)
                if len(slots) >= question_count:
                    break

        slots = sorted(slots, key=lambda slot: slot["question_number"])[:question_count]
        ExamBlueprintService._normalize_scores(slots, total_score)
        return {
            "exam_id": exam_id,
            "summary": str(payload.get("summary") or fallback["summary"]),
            "slots": slots,
        }

    @staticmethod
    def _heuristic_blueprint(
        *,
        exam_id: int,
        difficulty: str,
        question_count: int,
        total_score: int,
        competencies: list[dict],
        analysis: dict,
        chunks: list[dict],
    ) -> dict:
        active_competencies = [item for item in competencies if item.get("enabled", True)]
        if not active_competencies:
            active_competencies = [
                {
                    "id": 0,
                    "name": "개념 이해",
                    "description": "핵심 개념을 설명하는 능력",
                    "target_question_count": question_count,
                }
            ]

        planned_ids: list[int] = []
        for competency in active_competencies:
            planned_ids.extend([int(competency["id"])] * int(competency.get("target_question_count") or 0))
        if len(planned_ids) < question_count:
            fill_ids = [int(competency["id"]) for competency in active_competencies]
            while len(planned_ids) < question_count:
                planned_ids.append(fill_ids[len(planned_ids) % len(fill_ids)])
        planned_ids = planned_ids[:question_count]

        competency_map = {int(item["id"]): item for item in active_competencies}
        concept_names = select_preferred_terms(
            [concept.get("name", "") for concept in analysis.get("core_concepts", []) if concept.get("name")],
            limit=max(question_count, 12),
        )
        if len(concept_names) < 4:
            derived_terms: list[str] = []
            for chunk in chunks:
                derived_terms.extend(extract_candidate_phrases(chunk.get("text", ""), limit=4))
                derived_terms.extend(sanitize_terms(chunk.get("keywords", []), limit=4))
                derived_terms.extend(extract_candidate_terms(chunk.get("text", ""), limit=4))
                derived_terms.append(extract_topic_label(chunk.get("text", ""), chunk.get("keywords", [])))
            concept_names = select_preferred_terms(concept_names + derived_terms, limit=max(question_count, 12))

        concept_queue = deque(concept_names or ["자료 핵심 개념"])
        comparison_pairs = deque(
            [
                sanitize_terms([item.get("concept_a", ""), item.get("concept_b", "")], limit=2)
                for item in analysis.get("comparison_pairs", [])
                if sanitize_terms([item.get("concept_a", ""), item.get("concept_b", "")], limit=2)
            ]
        )
        application_topics = deque(
            sanitize_terms(
                [item.get("topic", "") for item in analysis.get("application_opportunities", [])],
                limit=max(question_count, 12),
            )
        )
        chunk_queue = deque(chunks or [{"id": 0, "page_number": 1, "keywords": ["핵심"], "text": ""}])

        slots = []
        for question_number, competency_id in enumerate(planned_ids, start=1):
            competency = competency_map[competency_id]
            first_chunk = chunk_queue[0]
            chunk_queue.rotate(-1)
            second_chunk = chunk_queue[0]
            chunk_queue.rotate(-1)
            target_concept = concept_queue[0]
            concept_queue.rotate(-1)
            question_type = ExamBlueprintService._guess_question_type(competency["name"])
            chunk_terms = select_preferred_terms(
                extract_candidate_phrases(first_chunk.get("text", ""), limit=3)
                + extract_candidate_phrases(second_chunk.get("text", ""), limit=3)
                + first_chunk.get("keywords", [])
                + second_chunk.get("keywords", [])
                + extract_candidate_terms(first_chunk.get("text", ""), limit=3)
                + extract_candidate_terms(second_chunk.get("text", ""), limit=3),
                limit=4,
            )
            if question_type == "analyze" and comparison_pairs:
                pair_terms = comparison_pairs[0]
                comparison_pairs.rotate(-1)
                target_terms = select_preferred_terms(pair_terms + chunk_terms, limit=3)
            elif question_type == "apply" and application_topics:
                application_topic = application_topics[0]
                application_topics.rotate(-1)
                target_terms = select_preferred_terms([application_topic, target_concept] + chunk_terms, limit=3)
            else:
                target_terms = select_preferred_terms([target_concept] + chunk_terms, limit=3)
            primary_topic = target_terms[0] if target_terms else extract_topic_label(first_chunk.get("text", ""), chunk_terms)
            coverage_keywords = select_preferred_terms(target_terms + chunk_terms, limit=4) or [primary_topic]
            must_include = ExamBlueprintService._default_must_include(question_type, coverage_keywords, competency["name"])

            slots.append(
                {
                    "question_number": question_number,
                    "competency_id": competency_id,
                    "question_type": question_type,
                    "difficulty": difficulty,
                    "target_score": 5,
                    "target_concepts": [primary_topic, *coverage_keywords[1:2]],
                    "coverage_keywords": coverage_keywords,
                    "must_include": must_include,
                    "source_chunk_ids": [int(first_chunk["id"]), int(second_chunk["id"])],
                }
            )

        ExamBlueprintService._normalize_scores(slots, total_score)
        return {
            "exam_id": exam_id,
            "summary": "업로드된 PDF 자료를 균형 있게 다루도록 자동 생성된 20문항 설계표",
            "slots": slots,
        }

    @staticmethod
    def _normalize_scores(slots: list[dict], total_score: int) -> None:
        if not slots:
            return
        base = total_score // len(slots)
        remainder = total_score % len(slots)
        for index, slot in enumerate(slots):
            slot["target_score"] = base + (1 if index < remainder else 0)

    @staticmethod
    def _guess_question_type(name: str) -> str:
        lowered = name.lower()
        if any(token in lowered for token in ["평가", "판단", "선택", "적합", "한계", "evaluate"]):
            return "evaluate"
        if "비교" in name or "compare" in lowered:
            return "analyze"
        if "적용" in name or "해석" in name or "apply" in lowered:
            return "apply"
        if "추론" in name or "분석" in name or "reason" in lowered or "analy" in lowered:
            return "analyze"
        if "설명" in name or "원리" in name or "explain" in lowered:
            return "understand"
        if "기억" in name or "정의" in name or "나열" in name or "recall" in lowered:
            return "recall"
        return "understand"

    @staticmethod
    def _normalize_question_type(question_type: str | None) -> str:
        lowered = str(question_type or "").strip().lower()
        legacy_map = {
            "concept": "understand",
            "compare": "analyze",
            "explain": "understand",
            "apply": "apply",
            "analyze": "analyze",
            "reason": "analyze",
            "recall": "recall",
            "understand": "understand",
            "evaluate": "evaluate",
        }
        return legacy_map.get(lowered, "understand")

    @staticmethod
    def _default_must_include(question_type: str, coverage_keywords: list[str], competency_name: str) -> list[str]:
        primary = coverage_keywords[0] if coverage_keywords else "핵심 개념"
        secondary = coverage_keywords[1] if len(coverage_keywords) > 1 else "관련 개념"

        if question_type == "recall":
            return [f"{primary}의 정의 또는 핵심 요소 제시", "짧고 정확한 핵심 개념 답변"]
        if question_type == "understand":
            return [f"{primary}의 원리 또는 흐름 설명", "자료 표현을 근거로 설명"]
        if question_type == "apply":
            return [f"{primary}를 자료 속 상황에 적용", "자료 근거를 바탕으로 해석"]
        if question_type == "analyze":
            return [f"{primary}와 {secondary}의 차이 설명", "자료 근거를 포함한 비교"]
        if question_type == "evaluate":
            return [f"{primary}의 적합성 또는 한계 판단", "판단 근거와 결론 제시"]
        return [f"{primary}의 핵심 의미 설명", f"{competency_name} 관점의 논리 제시"]
