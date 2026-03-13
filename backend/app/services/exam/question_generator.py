import json
from dataclasses import dataclass

from app.core.config import settings
from app.schemas.exam import GeneratedQuestion, QuestionSourceRef, QuestionValidationSummary
from app.services.exam.llm_helper import ExamLLMService, GeminiRateLimitError
from app.services.exam.text_quality import (
    contains_low_quality_language,
    extract_candidate_phrases,
    extract_candidate_terms,
    extract_topic_label,
    looks_like_sentence_fragment,
    select_preferred_terms,
    sanitize_terms,
)


@dataclass
class QuestionGenerationResult:
    questions: list[GeneratedQuestion]
    generator_used: str
    generator_error: str | None = None
    degraded: bool = False


class QuestionGeneratorService:
    @staticmethod
    def generate_structured_questions(
        *,
        difficulty: str,
        slots: list[dict],
        competencies_by_id: dict[int, dict],
        chunks_by_id: dict[int, dict],
        scoring_policy: dict,
        deduction_rules: list[dict],
    ) -> QuestionGenerationResult:
        questions: list[GeneratedQuestion] = []
        providers: list[str] = []
        errors: list[str] = []
        used_prompts: set[str] = set()
        # Reduce batch size from 5 to 3 to prevent LLM context dilution (Lost in the middle problem)
        batch_size = min(len(slots), 3) if slots else 1
        rate_limited = False

        for batch_start in range(0, len(slots), batch_size):
            slot_batch = slots[batch_start : batch_start + batch_size]

            try:
                provider, batch_questions = QuestionGeneratorService._generate_batch_questions(
                    difficulty=difficulty,
                    slots=slot_batch,
                    competencies_by_id=competencies_by_id,
                    chunks_by_id=chunks_by_id,
                    scoring_policy=scoring_policy,
                    deduction_rules=deduction_rules,
                )
                providers.append(provider)
            except GeminiRateLimitError as exc:
                errors.append(str(exc))
                rate_limited = True
                break
            except Exception as batch_exc:
                errors.append(f"Q{slot_batch[0]['question_number']}~Q{slot_batch[-1]['question_number']}={batch_exc}")
                break

            for slot, question in zip(slot_batch, batch_questions):
                validation = QuestionGeneratorService._validate_question(question, chunks_by_id, used_prompts)
                if not validation.valid and QuestionGeneratorService._should_attempt_repair(validation):
                    competency = competencies_by_id.get(slot["competency_id"], {})
                    try:
                        repair_provider, repaired_question = QuestionGeneratorService._repair_question_with_llm(
                            difficulty=difficulty,
                            slot=slot,
                            competency=competency,
                            question=question,
                            validation=validation,
                            chunks_by_id=chunks_by_id,
                            scoring_policy=scoring_policy,
                            deduction_rules=deduction_rules,
                        )
                        providers.append(repair_provider)
                        question = repaired_question
                        validation = QuestionGeneratorService._validate_question(question, chunks_by_id, used_prompts)
                    except GeminiRateLimitError as exc:
                        errors.append(str(exc))
                        rate_limited = True
                        break
                    except Exception as repair_exc:
                        errors.append(f"Q{slot['question_number']} repair={repair_exc}")
                if not validation.valid:
                    errors.append(f"Q{slot['question_number']} validation={','.join(validation.issues)}")
                    continue
                question.validation = validation
                questions.append(question)
                used_prompts.add(question.prompt.strip())
            if rate_limited:
                break

        degraded = bool(errors) or len(questions) != len(slots)
        generator_used = "+".join(sorted(set(providers))) if providers else "none"
        return QuestionGenerationResult(
            questions=questions,
            generator_used=generator_used,
            generator_error="; ".join(errors) if errors else None,
            degraded=degraded,
        )

    @staticmethod
    def generate_questions(
        source_text: str,
        difficulty: str,
        question_count: int = 20,
        rubric_base: dict | None = None,
    ) -> QuestionGenerationResult:
        pseudo_chunks = {
            1: {
                "id": 1,
                "material_id": 0,
                "page_number": 1,
                "text": source_text[:1500],
                "keywords": ["핵심", "자료"],
            }
        }
        slots = [
            {
                "question_number": number,
                "competency_id": 0,
                "competency_name": "개념 이해",
                "question_type": "understand",
                "difficulty": difficulty,
                "target_score": rubric_base.get("max_score", 5) if isinstance(rubric_base, dict) else 5,
                "target_concepts": ["핵심 개념"],
                "coverage_keywords": ["핵심 개념", "자료 근거"],
                "must_include": ["자료 근거 설명"],
                "source_chunk_ids": [1, 1],
            }
            for number in range(1, question_count + 1)
        ]
        return QuestionGeneratorService.generate_structured_questions(
            difficulty=difficulty,
            slots=slots,
            competencies_by_id={0: {"name": "개념 이해", "description": "핵심 개념 설명"}},
            chunks_by_id=pseudo_chunks,
            scoring_policy={
                "default_keyword_count": {"min": 3, "max": 5},
                "default_source_ref_count": {"min": 2, "max": 2},
            },
            deduction_rules=[{"name": "자료 근거 부족", "points_deducted": 1}],
        )

    @staticmethod
    def _generate_slot_question(
        *,
        difficulty: str,
        slot: dict,
        competency: dict,
        chunks_by_id: dict[int, dict],
        scoring_policy: dict,
        deduction_rules: list[dict],
    ) -> tuple[str, GeneratedQuestion]:
        provider, questions = QuestionGeneratorService._generate_batch_questions(
            difficulty=difficulty,
            slots=[slot],
            competencies_by_id={slot["competency_id"]: competency},
            chunks_by_id=chunks_by_id,
            scoring_policy=scoring_policy,
            deduction_rules=deduction_rules,
        )
        return provider, questions[0]

    @staticmethod
    def _generate_batch_questions(
        *,
        difficulty: str,
        slots: list[dict],
        competencies_by_id: dict[int, dict],
        chunks_by_id: dict[int, dict],
        scoring_policy: dict,
        deduction_rules: list[dict],
    ) -> tuple[str, list[GeneratedQuestion]]:
        if not slots:
            return "none", []
        provider, payload = ExamLLMService.call_gemini_json_model(
            QuestionGeneratorService._build_batch_prompt(
                difficulty=difficulty,
                slots=slots,
                competencies_by_id=competencies_by_id,
                chunks_by_id=chunks_by_id,
                scoring_policy=scoring_policy,
                deduction_rules=deduction_rules,
            ),
            QuestionGeneratorService._batch_schema(),
            temperature=0.2,
            max_output_tokens=min(settings.gemini_max_output_tokens, 8192),
            retries=0,
        )
        raw_questions = payload.get("questions", [])
        ordered_questions: list[dict] = []
        question_map = {}
        for raw_item in raw_questions:
            if not isinstance(raw_item, dict):
                continue
            item = dict(raw_item)
            ordered_questions.append(item)
            try:
                number = int(item.get("question_number", 0))
            except (TypeError, ValueError):
                number = 0
            if number:
                question_map[number] = item

        missing_numbers = [slot["question_number"] for slot in slots if slot["question_number"] not in question_map]
        returned_numbers = []
        for item in ordered_questions:
            try:
                returned_numbers.append(int(item.get("question_number", 0)))
            except (TypeError, ValueError):
                returned_numbers.append(0)

        # Gemini sometimes renumbers each batch as 1..N even when slots are 7..9 or 16..18.
        # When that happens, preserve slot ordering and rewrite the response numbers to the requested ones.
        if missing_numbers and len(ordered_questions) == len(slots):
            sequential_numbers = list(range(1, len(ordered_questions) + 1))
            if returned_numbers == sequential_numbers:
                question_map = {}
                for slot, item in zip(slots, ordered_questions):
                    aligned_item = dict(item)
                    aligned_item["question_number"] = slot["question_number"]
                    question_map[slot["question_number"]] = aligned_item

        normalized_questions = []
        for slot in slots:
            competency = competencies_by_id.get(slot["competency_id"], {})
            item = question_map.get(slot["question_number"])
            if item is None:
                raise ValueError(f"Gemini response missing question_number={slot['question_number']}")
            normalized_questions.append(
                QuestionGeneratorService._normalize_question_payload(item, slot, competency, chunks_by_id)
            )

        return provider, normalized_questions

    @staticmethod
    def _repair_question_with_llm(
        *,
        difficulty: str,
        slot: dict,
        competency: dict,
        question: GeneratedQuestion,
        validation: QuestionValidationSummary,
        chunks_by_id: dict[int, dict],
        scoring_policy: dict,
        deduction_rules: list[dict],
    ) -> tuple[str, GeneratedQuestion]:
        source_chunks = [chunks_by_id[chunk_id] for chunk_id in slot["source_chunk_ids"] if chunk_id in chunks_by_id]
        keyword_limits = scoring_policy.get("default_keyword_count", {}) if isinstance(scoring_policy, dict) else {}
        deduction_rule_names = [rule.get("name", "감점 규칙") for rule in deduction_rules[:2]]
        cognitive_level = QuestionGeneratorService._map_cognitive_level(
            slot.get("question_type", "understand"),
            competency.get("name", slot.get("competency_name", "")),
        )
        rendered_chunks = "\n".join(
            f"- chunk_id={chunk['id']} material_id={chunk['material_id']} page={chunk['page_number']} keywords={chunk.get('keywords', [])}\n"
            f"  excerpt={chunk['text'][:280]}"
            for chunk in source_chunks
        )
        prompt = f"""
당신은 20년 경력의 전공 대학교수이자, 구술평가(Oral Exam) 전문 출제위원입니다.
아래의 기존 문항은 검증에 실패했습니다. 기존 문항을 참고하되 그대로 복사하지 말고, 같은 슬롯 목적을 만족하도록 새 문항으로 다시 작성하십시오.

━━━ 구술 문항 품질 기준 (매우 중요) ━━━

[1] 인지 수준
  - recall     : 정의·나열
  - understand : 설명·재서술
  - apply      : 적용·계산
  - analyze    : 비교·분해
  - evaluate   : 판단·선택
→ 이번 슬롯의 인지 수준은 {cognitive_level} 입니다. 질문 동사와 답변 요구 범위가 이에 맞아야 합니다.

[2] 구술 적합성
  - 학생이 말을 하면서 생각을 정리할 수 있도록, 대화형 구어체(존댓말)로 물어보세요.
  - 학생이 1~2분 안에 말로 답할 수 있는 범위로 제한하십시오.
  - 수식, 표, 코드 작성 없이 말로 답할 수 있어야 합니다.

[3] 안티패턴 (절대 금지)
  - "예/아니오"로 끝나는 닫힌 질문 금지.
  - 정답이 하나의 고유명사나 수치로 끝나는 질문 금지.
  - 메타 단어("강의 자료에 따르면", "수업 시간에 배운") 기입 금지.

이번 슬롯:
- 문항 번호: {slot['question_number']}
- 문항 유형(내부): {slot['question_type']}
- 문항 유형(인지수준): {cognitive_level}
- 목표 배점: {slot['target_score']}
- 목표 개념: {slot.get('target_concepts', [])}
- 반드시 포함할 포인트: {slot.get('must_include', [])}
- 평가 역량 이름: {competency.get('name', slot.get('competency_name', '자료 기반 설명'))}
- 평가 역량 설명: {competency.get('description', '')}

제공 자료 청크:
{rendered_chunks}

기존 문항(JSON):
{json.dumps(question.model_dump(), ensure_ascii=False)}

실패 사유 (수정 시 해결 필요):
{validation.issues}

━━━ 출력 필드 지시 ━━━
- prompt         : 학생에게 그대로 읽어줄 대화형 질문 (1문장, 존댓말, 자연스러운 구어체)
- keywords_required : 답변에 반드시 등장해야 할 핵심 개념어 {keyword_limits.get('min', 3)}~{keyword_limits.get('max', 5)}개
- model_answer   : 이상적인 답변 2~4문장
- evidence_points: 채점자가 참고할 좋은 답변의 논리 흐름 포인트 2~3개
- deduction_criteria: 최대 2개, 각 항목은 {{"reason":"...", "points_deducted":1}} 형식
- score_anchors  : 루브릭(채점 기준). full/partial/zero 각각 명확한 가이드를 작성.
- source_refs    : 위 제공된 chunk_id만 사용! (relevance_note 포함)

━━━ 절대 규칙 ━━━
- 기존 문장을 재사용하지 말고 새롭게 작성하십시오.
- 제공된 자료 청크 안에서만 출제하십시오.
- 반드시 JSON 객체만 출력하십시오.

━━━ 시험 설정 ━━━
- 난이도: {difficulty}
- 키워드 수: {keyword_limits.get('min', 3)}~{keyword_limits.get('max', 5)}개
- 전역 감점 규칙: {deduction_rule_names}
""".strip()

        provider, payload = ExamLLMService.call_gemini_json_model(
            prompt,
            QuestionGeneratorService._single_question_schema(),
            temperature=0.2,
            max_output_tokens=2048,
            retries=1,
        )
        repaired = QuestionGeneratorService._normalize_question_payload(payload, slot, competency, chunks_by_id)
        return provider, repaired

    @staticmethod
    def _build_batch_prompt(
        *,
        difficulty: str,
        slots: list[dict],
        competencies_by_id: dict[int, dict],
        chunks_by_id: dict[int, dict],
        scoring_policy: dict,
        deduction_rules: list[dict],
    ) -> str:
        keyword_limits = scoring_policy.get("default_keyword_count", {}) if isinstance(scoring_policy, dict) else {}
        deduction_rule_names = [rule.get("name", "감점 규칙") for rule in deduction_rules[:2]]
        intro_patterns = [
            "~이 발생하는 근본적인 이유는 무엇인가요?",
            "~와 ~는 어떤 점에서 다른가요?",
            "~에서 ~가 없다면 어떤 문제가 생기나요?",
            "~을 사용하는 것이 적합한 상황은 어떤 경우인가요?",
            "~의 동작 과정을 순서대로 말씀해 주세요.",
            "~에서 성능에 가장 큰 영향을 주는 요소는 무엇인가요?",
        ]
        slot_blocks = []
        for slot in slots:
            competency = competencies_by_id.get(slot["competency_id"], {})
            cognitive_level = QuestionGeneratorService._map_cognitive_level(
                slot.get("question_type", "understand"),
                competency.get("name", slot.get("competency_name", "")),
            )
            source_chunks = [chunks_by_id[chunk_id] for chunk_id in slot["source_chunk_ids"] if chunk_id in chunks_by_id]
            rendered_chunks = "\n".join(
                f"  - chunk_id={chunk['id']} material_id={chunk['material_id']} page={chunk['page_number']} keywords={chunk.get('keywords', [])}\n"
                f"    excerpt={chunk['text'][:280]}"
                for chunk in source_chunks
            )
            slot_blocks.append(
                f"""
[SLOT {slot['question_number']}]
- 문항 유형(내부): {slot['question_type']}
- 문항 유형(인지수준): {cognitive_level}
- 목표 배점: {slot['target_score']}
- 목표 개념: {slot.get('target_concepts', [])}
- 반드시 포함할 포인트: {slot.get('must_include', [])}
- 평가 역량 이름: {competency.get('name', slot.get('competency_name', '자료 기반 설명'))}
- 평가 역량 설명: {competency.get('description', '')}
- 출제 근거 자료:
{rendered_chunks}
""".strip()
            )

        return f"""
당신은 20년 경력의 전공 대학교수이자, 구술평가(Oral Exam) 전문 출제위원입니다.
학생들의 단순 암기를 넘어서, 개념의 본질과 응용력을 깊이 있게 묻는 고품질의 구술시험 문제를 출제해야 합니다.
아래 슬롯별로 구술 시험 문항을 작성하십시오.

━━━ 구술 문항 품질 기준 (매우 중요) ━━━

[1] 인지 수준 (각 슬롯의 question_type에 명시됨)
  - recall     : 정의·나열 ("~란 무엇인가", "~의 핵심 특징을 세 가지 말해보세요")
  - understand : 설명·재서술 ("~의 작동 원리를 설명해 보세요", "~이 왜 필요한지 이유를 말씀해 주세요")
  - apply      : 적용·계산 ("실제 ~상황에서 이 기술을 어떻게 적용할 수 있을까요?")
  - analyze    : 비교·분해 ("~와 ~의 차이점은 무엇이며, 각각의 장단점은 무엇인가요?")
  - evaluate   : 판단·선택 ("~방식의 한계는 무엇이며, 어떤 상황에서 더 적합한 모델을 선택해야 할까요?")

[2] 구술 적합성
  - 학생이 말을 하면서 생각을 정리할 수 있도록, 대화형 구어체(존댓말)로 물어보세요.
  - 학생이 1~2분 안에 말로 답할 수 있는 범위로 한정하십시오.
  - 수식·표·코드 작성 없이 언어로만 답 가능해야 합니다.

[3] 안티패턴 (절대 금지)
  - "예/아니오"로 끝나는 닫힌 질문 금지.
  - 슬라이드나 교재의 문장을 그대로 읽는 듯한 딱딱한 어투 금지.
  - 정답이 하나의 고유명사·수치로 끝나는 단답형 질문 금지.
  - 메타 단어("강의 자료에 따르면", "슬라이드 15페이지를 보면", "수업 시간에 배운") 절대 사용 금지.

[4] 모범 출력 예시 (Few-shot)
{{
  "question_number": 1,
  "prompt": "관계형 데이터베이스에서 트랜잭션의 특성인 ACID 중 Isolation(고립성)이 위배되었을 때 발생할 수 있는 문제점들을 실제 데이터 손실 상황을 예로 들어 설명해 주시겠어요?",
  "keywords_required": ["Dirty Read", "Non-repeatable Read", "Phantom Read", "동시성 제어"],
  "deduction_criteria": [
    {{"reason": "고립성의 정의만 설명하고 실제 발생 가능한 문제점(예: Dirty Read)을 언급하지 않음", "points_deducted": 2}},
    {{"reason": "문제 상황에 대한 구체적인 예시(데이터 손실 등)가 부족함", "points_deducted": 1}}
  ],
  "model_answer": "고립성이 위배되면 여러 트랜잭션이 동시에 실행될 때 데이터의 일관성이 깨지는 문제가 발생합니다. 대표적으로 아직 커밋되지 않은 데이터를 다른 트랜잭션이 읽어가는 Dirty Read가 발생해, 이후 롤백 시 잘못된 데이터로 작업하는 데 치명적인 오류가 생길 수 있습니다. 또한 같은 쿼리를 두 번 실행했는데 중간에 다른 트랜잭션이 값을 수정해서 결과가 달라지는 Non-repeatable Read나, 데이터가 추가되어 없던 결과가 나타나는 Phantom Read가 발생하여 계좌 이체 시스템 등에서 심각한 데이터 손실이나 무결성 훼손을 겪을 수 있습니다.",
  "evidence_points": [
    "Isolation(고립성) 위배 시 동시성 제어가 실패하여 일관성이 깨짐을 설명함",
    "Dirty Read, Non-repeatable Read, Phantom Read 중 구체적인 현상을 하나 이상 들어 설명함"
  ],
  "score_anchors": {{
    "full": "고립성의 개념과 이로 인해 발생하는 구체적인 문제(예: Dirty Read)를 정확한 예시와 함께 설명함",
    "partial": "고립성 문제는 언급했으나, 구체적인 현상이나 예시가 부족하거나 명확하지 않음",
    "zero": "고립성의 개념을 오해하거나, 전혀 관련 없는 데이터베이스 개념을 설명함"
  }},
  "source_refs": [
    {{"chunk_id": 105, "relevance_note": "ACID 특성 및 Isolation 레벨 설명 부분"}}
  ]
}}

━━━ 출력 필드 지시 ━━━
- question_number : 각 항목의 [SLOT N] 번호를 그대로 사용. 배치 내 순번(1,2,3)으로 다시 매기지 마십시오.
- prompt         : 학생에게 그대로 읽어줄 대화형 질문 (1문장, 존댓말, 자연스러운 구어체)
- keywords_required : 답변에 반드시 등장해야 할 핵심 개념어 ({keyword_limits.get('min', 3)}~{keyword_limits.get('max', 5)}개)
- model_answer   : 이상적인 답변 (2~4문장, 완전한 서술형)
- evidence_points: 채점자가 참고할 좋은 답변의 논리 흐름 포인트 (2~3개)
- deduction_criteria : 감점 대상 (최대 2개, 각 항목은 {{"reason":"...", "points_deducted":1}} 형식)
- score_anchors  : 루브릭(채점 기준). full/partial/zero 각각 명확한 채점 가이드를 작성.
- source_refs    : 반드시 제공된 chunk_id만 사용! 각 ref는 chunk_id와 relevance_note만 포함.

━━━ 시험 설정 ━━━
- 난이도: {difficulty}
- 키워드 수: {keyword_limits.get('min', 3)}~{keyword_limits.get('max', 5)}개
- 전역 감점 규칙 기준: {deduction_rule_names}

━━━ 요청 슬롯 ━━━
아래 {len(slots)}개 슬롯 모두에 대해 철저하게 문항을 작성하여 JSON Arrays만 응답하십시오.

{chr(10).join(slot_blocks)}
""".strip()

    @staticmethod
    def _map_cognitive_level(question_type: str, competency_name: str = "") -> str:
        normalized = QuestionGeneratorService._normalize_question_type(question_type)
        lowered_competency = competency_name.lower()
        if normalized == "analyze" and any(token in lowered_competency for token in ["평가", "판단", "선택", "한계", "적합"]):
            return "evaluate"
        return normalized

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
    def _batch_schema() -> dict:
        single_question_schema = QuestionGeneratorService._single_question_schema()
        return {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": single_question_schema,
                },
            },
            "required": ["questions"],
        }

    @staticmethod
    def _single_question_schema() -> dict:
        return {
            "type": "object",
            "properties": {
                "question_number": {"type": "integer"},
                "prompt": {"type": "string"},
                "keywords_required": {"type": "array", "items": {"type": "string"}},
                "deduction_criteria": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "reason": {"type": "string"},
                            "points_deducted": {"type": "integer"},
                        },
                        "required": ["reason", "points_deducted"],
                    },
                },
                "model_answer": {"type": "string"},
                "evidence_points": {"type": "array", "items": {"type": "string"}},
                "score_anchors": {
                    "type": "object",
                    "properties": {
                        "full": {"type": "string"},
                        "partial": {"type": "string"},
                        "zero": {"type": "string"},
                    },
                    "required": ["full", "partial", "zero"],
                },
                "source_refs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "chunk_id": {"type": "integer"},
                            "relevance_note": {"type": "string"},
                        },
                        "required": ["chunk_id", "relevance_note"],
                    },
                },
            },
            "required": [
                "question_number",
                "prompt",
                "keywords_required",
                "deduction_criteria",
                "model_answer",
                "evidence_points",
                "score_anchors",
                "source_refs",
            ],
        }

    @staticmethod
    def _normalize_question_payload(
        payload: dict,
        slot: dict,
        competency: dict,
        chunks_by_id: dict[int, dict],
    ) -> GeneratedQuestion:
        source_refs = []
        for raw_ref in payload.get("source_refs", []):
            chunk = chunks_by_id.get(int(raw_ref.get("chunk_id", 0)))
            if chunk is None:
                continue
            source_refs.append(
                QuestionSourceRef(
                    material_id=chunk.get("material_id"),
                    chunk_id=int(raw_ref.get("chunk_id", 0)),
                    page_number=int(chunk.get("page_number", 0)),
                    excerpt=chunk.get("text", "")[:180],
                    relevance_note=str(raw_ref.get("relevance_note", "")).strip() or "자료 근거",
                )
            )

        deduped_refs: list[QuestionSourceRef] = []
        seen_chunk_ids: set[int] = set()
        for ref in source_refs:
            if ref.chunk_id is None or ref.chunk_id in seen_chunk_ids:
                continue
            seen_chunk_ids.add(ref.chunk_id)
            deduped_refs.append(ref)
        source_refs = deduped_refs[:2]
        if len(source_refs) < 2:
            for chunk_id in slot.get("source_chunk_ids", []):
                chunk = chunks_by_id.get(chunk_id)
                if chunk is None or chunk_id in seen_chunk_ids:
                    continue
                seen_chunk_ids.add(chunk_id)
                source_refs.append(
                    QuestionSourceRef(
                        material_id=chunk.get("material_id"),
                        chunk_id=int(chunk_id),
                        page_number=int(chunk.get("page_number", 0)),
                        excerpt=chunk.get("text", "")[:180],
                        relevance_note="문항 생성에 사용된 기본 자료 근거",
                    )
                )
                if len(source_refs) >= 2:
                    break

        deduction_criteria = []
        for item in payload.get("deduction_criteria", []):
            reason = str(item.get("reason", "")).strip()
            points = item.get("points_deducted")
            if reason:
                deduction_criteria.append(f"{reason} (-{points})" if points is not None else reason)

        evidence_points = [str(value).strip() for value in payload.get("evidence_points", []) if str(value).strip()]
        if len(evidence_points) < 2:
            fallback_points = [
                f"{concept}를 자료 근거와 함께 설명함"
                for concept in sanitize_terms(slot.get("target_concepts", []) + slot.get("coverage_keywords", []), limit=3)
            ]
            for point in fallback_points:
                if point not in evidence_points:
                    evidence_points.append(point)
                if len(evidence_points) >= 2:
                    break

        keyword_candidates = [str(value).strip() for value in payload.get("keywords_required", []) if str(value).strip()]
        keyword_candidates.extend(slot.get("target_concepts", []))
        keyword_candidates.extend(slot.get("coverage_keywords", []))
        keyword_candidates.extend(extract_candidate_phrases(str(payload.get("prompt", "")), limit=4))
        keyword_candidates.extend(extract_candidate_terms(str(payload.get("prompt", "")), limit=4))
        for ref in source_refs:
            chunk = chunks_by_id.get(ref.chunk_id or 0)
            if chunk is None:
                continue
            keyword_candidates.extend(chunk.get("keywords", []))
            keyword_candidates.extend(extract_candidate_phrases(chunk.get("text", ""), limit=3))
            keyword_candidates.extend(extract_candidate_terms(chunk.get("text", ""), limit=3))
        keywords_required = select_preferred_terms(keyword_candidates, limit=5)
        if len(keywords_required) < 3:
            fallback_keywords = sanitize_terms(
                slot.get("target_concepts", [])
                + [extract_topic_label(chunks_by_id[chunk_id].get("text", ""), chunks_by_id[chunk_id].get("keywords", []))
                   for chunk_id in slot.get("source_chunk_ids", []) if chunk_id in chunks_by_id]
                + ["핵심 개념", "자료 근거", "논리 설명"],
                limit=5,
            )
            keywords_required = sanitize_terms(keywords_required + fallback_keywords, limit=5)

        return GeneratedQuestion(
            question_number=slot["question_number"],
            prompt=str(payload.get("prompt", "")).strip(),
            question_type=QuestionGeneratorService._normalize_question_type(slot.get("question_type", "understand")),
            competency_name=str(competency.get("name", slot.get("competency_name", ""))).strip(),
            rubric={"max_score": int(slot.get("target_score", 5))},
            keywords_required=keywords_required,
            deduction_criteria=deduction_criteria,
            model_answer=str(payload.get("model_answer", "")).strip(),
            evidence_points=evidence_points,
            score_anchors=payload.get("score_anchors", {}) or {},
            source_refs=source_refs,
        )

    @staticmethod
    def _fallback_question(
        *,
        difficulty: str,
        slot: dict,
        competency: dict,
        chunks_by_id: dict[int, dict],
        scoring_policy: dict,
        deduction_rules: list[dict],
    ) -> GeneratedQuestion:
        source_chunks = [chunks_by_id[chunk_id] for chunk_id in slot["source_chunk_ids"] if chunk_id in chunks_by_id]
        first_chunk = source_chunks[0] if source_chunks else {"text": "", "page_number": 0, "material_id": None, "id": None}
        second_chunk = source_chunks[1] if len(source_chunks) > 1 else first_chunk
        competency_name = competency.get("name", slot.get("competency_name", "자료 기반 설명"))
        question_type = QuestionGeneratorService._normalize_question_type(slot.get("question_type", "understand"))
        concepts = QuestionGeneratorService._select_question_topics(slot, source_chunks)
        primary_topic = concepts[0]
        secondary_topic = concepts[1] if len(concepts) > 1 else "관련 개념"
        must_include = [str(value).strip() for value in slot.get("must_include", []) if str(value).strip()]

        default_keywords = sanitize_terms(
            concepts + ["핵심 논리", "자료 근거", "주요 개념"],
            limit=max(3, int(scoring_policy.get("default_keyword_count", {}).get("max", 5) or 5)),
        )
        while len(default_keywords) < 3:
            fallback_term = ["핵심 논리", "자료 근거", "개념 설명"][len(default_keywords)]
            if fallback_term not in default_keywords:
                default_keywords.append(fallback_term)

        source_refs = [
            QuestionSourceRef(
                material_id=chunk.get("material_id"),
                chunk_id=chunk.get("id"),
                page_number=chunk.get("page_number", 0),
                excerpt=chunk.get("text", "")[:180],
                relevance_note=f"{primary_topic}와 관련된 자료 근거",
            )
            for chunk in [first_chunk, second_chunk]
        ]
        evidence_points = QuestionGeneratorService._build_fallback_evidence_points(
            question_type=question_type,
            primary_topic=primary_topic,
            secondary_topic=secondary_topic,
            must_include=must_include,
        )

        return GeneratedQuestion(
            question_number=slot["question_number"],
            prompt=QuestionGeneratorService._build_fallback_prompt(
                question_type=question_type,
                primary_topic=primary_topic,
                secondary_topic=secondary_topic,
                competency_name=competency_name,
                difficulty=difficulty,
                variant=slot["question_number"] % 3,
            ),
            question_type=question_type,
            competency_name=competency_name,
            rubric={"max_score": int(slot.get("target_score", 5))},
            keywords_required=default_keywords,
            deduction_criteria=[
                f"{rule.get('name', '핵심 내용 누락')} (-{rule.get('points_deducted', 1)})"
                for rule in deduction_rules[:2]
            ]
            or ["핵심 내용 누락 (-1)", "자료 근거 부족 (-1)"],
            model_answer=QuestionGeneratorService._build_fallback_model_answer(
                question_type=question_type,
                primary_topic=primary_topic,
                secondary_topic=secondary_topic,
                competency_name=competency_name,
                must_include=must_include,
            ),
            evidence_points=evidence_points,
            score_anchors={
                "full": f"{primary_topic}에 대한 핵심 설명과 자료 근거가 모두 정확함",
                "partial": "핵심 개념은 언급했지만 근거 또는 논리 전개가 부족함",
                "zero": "핵심 개념을 잘못 설명하거나 자료 범위를 벗어남",
            },
            source_refs=source_refs,
        )

    @staticmethod
    def _validate_question(
        question: GeneratedQuestion,
        chunks_by_id: dict[int, dict],
        used_prompts: set[str],
    ) -> QuestionValidationSummary:
        issues: list[str] = []
        scope_ok = bool(question.source_refs)
        competency_ok = bool(question.competency_name)
        difficulty_ok = True
        meaningful_keywords = select_preferred_terms(question.keywords_required, limit=5)
        prompt_terms = select_preferred_terms(
            question.keywords_required
            + extract_candidate_phrases(question.prompt, limit=3)
            + extract_candidate_terms(question.prompt, limit=5),
            limit=5,
        )
        available_chunk_count = len(chunks_by_id)
        required_ref_count = 2 if available_chunk_count >= 2 else 1
        rubric_ok = bool(question.prompt and question.model_answer and meaningful_keywords and question.deduction_criteria)
        evidence_ok = (
            len(question.evidence_points) >= 2
            and len(question.source_refs) >= required_ref_count
            and all(ref.excerpt.strip() for ref in question.source_refs)
        )

        if question.prompt.strip() in used_prompts:
            issues.append("중복 문항으로 보이는 프롬프트")
        if not scope_ok:
            issues.append("자료 근거(source_refs)가 없습니다.")
        if not competency_ok:
            issues.append("문항의 평가 역량이 비어 있습니다.")
        if not rubric_ok:
            issues.append("채점 가능한 핵심 필드가 부족합니다.")
        if not evidence_ok:
            issues.append("근거 포인트 또는 source refs가 부족합니다.")
        if len(meaningful_keywords) < 3:
            issues.append("핵심 키워드 품질이 낮습니다.")
        if len(prompt_terms) < 2:
            issues.append("문항 주제가 불명확합니다.")
        if any(looks_like_sentence_fragment(keyword) for keyword in question.keywords_required):
            issues.append("키워드에 부자연스러운 문장 조각이 포함되어 있습니다.")
        if contains_low_quality_language(question.prompt) or any(contains_low_quality_language(keyword) for keyword in question.keywords_required):
            issues.append("문항에 메타/노이즈 단어가 포함되어 있습니다.")

        invalid_refs = [ref for ref in question.source_refs if ref.chunk_id and ref.chunk_id not in chunks_by_id]
        if invalid_refs:
            issues.append("존재하지 않는 source ref가 포함되어 있습니다.")
            scope_ok = False

        duplicate_risk = 1.0 if question.prompt.strip() in used_prompts else 0.0
        valid = not issues
        return QuestionValidationSummary(
            valid=valid,
            scope_ok=scope_ok,
            competency_ok=competency_ok,
            difficulty_ok=difficulty_ok,
            rubric_ok=rubric_ok,
            evidence_ok=evidence_ok,
            duplicate_risk=duplicate_risk,
            issues=issues,
        )

    @staticmethod
    def _should_attempt_repair(validation: QuestionValidationSummary) -> bool:
        repairable_markers = (
            "핵심 키워드 품질",
            "문항 주제가 불명확",
            "메타/노이즈",
            "문장 조각",
        )
        return any(marker in issue for issue in validation.issues for marker in repairable_markers)

    @staticmethod
    def _select_question_topics(slot: dict, source_chunks: list[dict]) -> list[str]:
        candidates = sanitize_terms(
            slot.get("target_concepts", [])
            + slot.get("coverage_keywords", [])
            + [keyword for chunk in source_chunks for keyword in chunk.get("keywords", [])]
            + [extract_topic_label(chunk.get("text", ""), chunk.get("keywords", [])) for chunk in source_chunks]
            + [term for chunk in source_chunks for term in extract_candidate_terms(chunk.get("text", ""), limit=4)],
            limit=4,
        )
        if candidates:
            return candidates
        if source_chunks:
            return [extract_topic_label(source_chunks[0].get("text", ""), source_chunks[0].get("keywords", []))]
        return ["자료 핵심 개념"]

    @staticmethod
    def _build_fallback_prompt(
        *,
        question_type: str,
        primary_topic: str,
        secondary_topic: str,
        competency_name: str,
        difficulty: str,
        variant: int = 0,
    ) -> str:
        question_type = QuestionGeneratorService._normalize_question_type(question_type)
        if question_type == "analyze":
            if variant == 1:
                return (
                    f"업로드된 자료를 바탕으로 {primary_topic}와 {secondary_topic}의 역할과 연결 관계를 대비하여 설명하고, "
                    f"핵심 차이를 {competency_name} 관점에서 답하시오. "
                    f"(난이도: {difficulty})"
                )
            if variant == 2:
                return (
                    f"업로드된 자료에서 {primary_topic}와 {secondary_topic}가 각각 어떤 맥락에서 중요하게 다뤄지는지 비교하고, "
                    f"판단 근거를 {competency_name} 관점에서 설명하시오. "
                    f"(난이도: {difficulty})"
                )
            return (
                f"업로드된 자료를 바탕으로 {primary_topic}와 {secondary_topic}를 비교하고, "
                f"차이와 공통점을 {competency_name} 관점에서 설명하시오. "
                f"(난이도: {difficulty})"
            )
        if question_type == "apply":
            if variant == 1:
                return (
                    f"업로드된 자료에서 제시된 {primary_topic}를 실제 사례에 적용한다고 가정하고, "
                    f"어떻게 해석할지 {competency_name} 관점에서 설명하시오. "
                    f"(난이도: {difficulty})"
                )
            if variant == 2:
                return (
                    f"업로드된 자료를 바탕으로 {primary_topic}가 주어진 상황에 어떤 의미를 가지는지 해석하고, "
                    f"판단 근거를 {competency_name} 관점에서 답하시오. "
                    f"(난이도: {difficulty})"
                )
            return (
                f"업로드된 자료에서 제시된 {primary_topic}를 활용해 관련 상황이나 사례를 해석하고, "
                f"판단 근거를 {competency_name} 관점에서 설명하시오. "
                f"(난이도: {difficulty})"
            )
        if question_type == "evaluate":
            if variant == 1:
                return (
                    f"업로드된 자료를 바탕으로 {primary_topic}를 사용하는 것이 적절한 경우를 판단하고, "
                    f"그 이유를 {competency_name} 관점에서 설명하시오. "
                    f"(난이도: {difficulty})"
                )
            return (
                f"업로드된 자료를 바탕으로 {primary_topic}의 한계 또는 선택 기준을 판단하고, "
                f"결론에 이르는 근거를 {competency_name} 관점에서 답하시오. "
                f"(난이도: {difficulty})"
            )
        if question_type == "understand":
            if variant == 1:
                return (
                    f"업로드된 자료를 바탕으로 {primary_topic}가 전개되는 과정을 설명하고, "
                    f"중요한 단계를 {competency_name} 관점에서 정리하시오. "
                    f"(난이도: {difficulty})"
                )
            return (
                f"업로드된 자료를 바탕으로 {primary_topic}의 원리 또는 전개 과정을 설명하고, "
                f"핵심 포인트를 {competency_name} 관점에서 답하시오. "
                f"(난이도: {difficulty})"
            )
        if question_type == "recall":
            return (
                f"업로드된 자료를 바탕으로 {primary_topic}가 무엇인지 간단히 말하고, "
                f"핵심 요소를 {competency_name} 관점에서 정리하시오. "
                f"(난이도: {difficulty})"
            )
        if variant == 1:
            return (
                f"업로드된 자료를 바탕으로 {primary_topic}의 정의와 특징을 설명하고, "
                f"자료 전체에서 어떤 의미를 가지는지 {competency_name} 관점에서 답하시오. "
                f"(난이도: {difficulty})"
            )
        return (
            f"업로드된 자료를 바탕으로 {primary_topic}의 핵심 의미와 역할을 설명하고, "
            f"{competency_name} 관점에서 중요한 이유를 답하시오. "
            f"(난이도: {difficulty})"
        )

    @staticmethod
    def _build_fallback_model_answer(
        *,
        question_type: str,
        primary_topic: str,
        secondary_topic: str,
        competency_name: str,
        must_include: list[str],
    ) -> str:
        question_type = QuestionGeneratorService._normalize_question_type(question_type)
        base = [f"자료에서 제시된 {primary_topic}의 핵심 의미를 먼저 설명한다."]
        if question_type == "recall":
            base.append(f"{primary_topic}의 정의나 핵심 요소를 짧고 정확하게 제시한다.")
        elif question_type == "analyze":
            base.append(f"{primary_topic}와 {secondary_topic}의 차이와 공통점을 자료 표현에 근거해 정리한다.")
        elif question_type == "apply":
            base.append(f"{primary_topic}를 자료 속 사례나 상황에 연결해 해석한다.")
        elif question_type == "evaluate":
            base.append(f"{primary_topic}의 적합성이나 한계를 판단하고 그 근거를 제시한다.")
        elif question_type == "understand":
            base.append(f"{primary_topic}의 원리 또는 과정이 어떻게 전개되는지 설명한다.")
        else:
            base.append(f"{primary_topic}가 자료 전체에서 어떤 역할을 하는지 설명한다.")
        if must_include:
            base.append(f"답변에는 {must_include[0]}를 포함한다.")
        base.append(f"마지막으로 자료 근거를 들어 {competency_name} 관점의 핵심 논지를 정리한다.")
        return " ".join(base)

    @staticmethod
    def _build_fallback_evidence_points(
        *,
        question_type: str,
        primary_topic: str,
        secondary_topic: str,
        must_include: list[str],
    ) -> list[str]:
        question_type = QuestionGeneratorService._normalize_question_type(question_type)
        points = [f"{primary_topic}의 핵심 의미를 정확히 설명함"]
        if question_type == "recall":
            points.append(f"{primary_topic}의 정의 또는 핵심 요소를 정확히 제시함")
        elif question_type == "analyze":
            points.append(f"{primary_topic}와 {secondary_topic}의 차이 또는 공통점을 구분함")
        elif question_type == "apply":
            points.append(f"{primary_topic}를 자료 속 사례 또는 상황에 연결해 해석함")
        elif question_type == "evaluate":
            points.append(f"{primary_topic}의 적합성 또는 한계를 근거와 함께 판단함")
        else:
            points.append("자료 근거를 인용하거나 요약해 설명함")
        if must_include:
            points.append(must_include[0])
        return points[:3]
