import os
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import (
    Exam,
    ExamAnalysis,
    ExamCompetency,
    ExamDeductionRule,
    ExamMaterial,
    ExamQuestion,
    ExamScoringPolicy,
    MaterialChunk,
    QuestionBlueprintSlot,
    QuestionCandidate,
    QuestionSetVersion,
    QuestionSourceRef,
    QuestionValidationRun,
)
from app.schemas.exam import (
    BlueprintResponse,
    BlueprintSlotResponse,
    DeductionRuleConfig,
    ExamAnalysisResponse,
    ExamCreate,
    ExamDeleteResponse,
    ExamListItemResponse,
    ExamResponse,
    ExamSettingsResponse,
    ExamSettingsUpdate,
    ExamUpdate,
    GeneratedQuestion,
    GradePreviewRequest,
    GradePreviewResponse,
    MaterialBatchUploadResponse,
    MaterialSummaryResponse,
    MaterialUploadResponse,
    QuestionGenerationResponse,
    QuestionsUpdateRequest,
    ScoringPolicyConfig,
)
from app.services.exam.analysis_service import ExamAnalysisService
from app.services.exam.blueprint_service import ExamBlueprintService
from app.services.exam.llm_helper import ExamLLMService
from app.services.exam.question_generator import QuestionGeneratorService
from app.services.grading.grading_service import GradingService
from app.services.pdf_extractor import PDFExtractorService

router = APIRouter(prefix="/professor/exams", tags=["professor"])


def _question_response_meta(exam: Exam) -> tuple[bool, str | None]:
    meta = (exam.rubric or {}).get("_meta", {})
    return bool(meta.get("confirmed")), meta.get("confirmed_at")


def _exam_list_item(exam: Exam) -> ExamListItemResponse:
    confirmed, confirmed_at = _question_response_meta(exam)
    return ExamListItemResponse(
        id=exam.id,
        title=exam.title,
        description=exam.description,
        difficulty=exam.difficulty,
        question_count=exam.question_count,
        total_score=exam.total_score,
        status=exam.status,
        material_count=len(exam.materials),
        confirmed=confirmed,
        confirmed_at=confirmed_at,
        updated_at=exam.updated_at.isoformat() if exam.updated_at else None,
    )


def _set_confirmation_meta(exam: Exam, *, confirmed: bool) -> None:
    rubric = dict(exam.rubric or {})
    meta = dict(rubric.get("_meta", {}))
    meta["confirmed"] = confirmed
    meta["confirmed_at"] = datetime.now(timezone.utc).isoformat() if confirmed else None
    rubric["_meta"] = meta
    exam.rubric = rubric


def _default_competencies(question_count: int) -> list[dict]:
    names = [
        ("개념 이해", "핵심 개념을 정확히 정의하고 설명하는 능력"),
        ("비교 분석", "관련 개념의 차이와 공통점을 설명하는 능력"),
        ("적용 및 해석", "자료 내용을 사례나 상황에 적용하는 능력"),
        ("추론 및 종합", "자료의 핵심 내용을 종합하고 추론하는 능력"),
    ]
    base = question_count // len(names)
    remainder = question_count % len(names)
    competencies = []
    for index, (name, description) in enumerate(names):
        competencies.append(
            {
                "name": name,
                "source_type": "preset",
                "description": description,
                "good_answer_traits": [],
                "common_misconceptions": [],
                "target_question_count": base + (1 if index < remainder else 0),
                "enabled": True,
            }
        )
    return competencies


def _default_scoring_policy() -> dict:
    return ScoringPolicyConfig().model_dump()


def _default_deduction_rules() -> list[dict]:
    return [
        {"name": "핵심 내용 누락", "description": "", "points_deducted": 1, "applies_to": [], "enabled": True},
        {"name": "자료 근거 부족", "description": "", "points_deducted": 1, "applies_to": [], "enabled": True},
    ]


def _settings_payload_from_exam(exam: Exam) -> ExamSettingsResponse:
    competencies = [
        {
            "id": str(item.id),
            "name": item.name,
            "source_type": item.source_type,
            "description": item.description,
            "good_answer_traits": item.good_answer_traits_json,
            "common_misconceptions": item.common_misconceptions_json,
            "target_question_count": item.target_question_count,
            "enabled": item.enabled,
        }
        for item in sorted(exam.competencies, key=lambda item: item.id)
    ]

    scoring_policy = exam.scoring_policy
    policy_payload = {
        "distribution_mode": scoring_policy.distribution_mode if scoring_policy else "weighted_by_competency",
        "partial_credit_allowed": scoring_policy.partial_credit_allowed if scoring_policy else True,
        "evidence_required": scoring_policy.evidence_required if scoring_policy else True,
        "outside_knowledge_policy": scoring_policy.outside_knowledge_policy if scoring_policy else "strictly_pdf_only",
        "default_keyword_count": {
            "min": scoring_policy.default_keyword_min if scoring_policy else 3,
            "max": scoring_policy.default_keyword_max if scoring_policy else 5,
        },
        "default_source_ref_count": {
            "min": scoring_policy.default_source_ref_min if scoring_policy else 2,
            "max": scoring_policy.default_source_ref_max if scoring_policy else 3,
        },
    }

    deduction_rules = [
        {
            "name": item.name,
            "description": item.description,
            "points_deducted": item.points_deducted,
            "applies_to": item.applies_to_json,
            "enabled": item.enabled,
        }
        for item in sorted(exam.deduction_rules, key=lambda item: item.id)
    ]

    return ExamSettingsResponse(
        exam_id=exam.id,
        difficulty=exam.difficulty,
        question_count=exam.question_count,
        total_score=exam.total_score,
        language=exam.language,
        generation_style=exam.generation_style,
        competencies=competencies,
        scoring_policy=policy_payload,
        deduction_rules=deduction_rules,
    )


def _replace_exam_settings(db: Session, exam: Exam, payload: ExamSettingsUpdate) -> None:
    exam.difficulty = payload.difficulty
    exam.question_count = payload.question_count
    exam.total_score = payload.total_score
    exam.language = payload.language
    exam.generation_style = payload.generation_style

    db.query(ExamCompetency).filter(ExamCompetency.exam_id == exam.id).delete(synchronize_session=False)
    db.query(ExamDeductionRule).filter(ExamDeductionRule.exam_id == exam.id).delete(synchronize_session=False)
    db.query(ExamScoringPolicy).filter(ExamScoringPolicy.exam_id == exam.id).delete(synchronize_session=False)

    competencies = payload.competencies or _default_competencies(payload.question_count)
    for item in competencies:
        db.add(
            ExamCompetency(
                exam_id=exam.id,
                name=item.name,
                source_type=item.source_type,
                description=item.description,
                good_answer_traits_json=item.good_answer_traits,
                common_misconceptions_json=item.common_misconceptions,
                target_question_count=item.target_question_count,
                enabled=item.enabled,
            )
        )

    policy = payload.scoring_policy.model_dump()
    db.add(
        ExamScoringPolicy(
            exam_id=exam.id,
            distribution_mode=policy["distribution_mode"],
            partial_credit_allowed=policy["partial_credit_allowed"],
            evidence_required=policy["evidence_required"],
            outside_knowledge_policy=policy["outside_knowledge_policy"],
            default_keyword_min=int(policy["default_keyword_count"]["min"]),
            default_keyword_max=int(policy["default_keyword_count"]["max"]),
            default_source_ref_min=int(policy["default_source_ref_count"]["min"]),
            default_source_ref_max=int(policy["default_source_ref_count"]["max"]),
            policy_json=policy,
        )
    )

    deduction_rules = payload.deduction_rules or [DeductionRuleConfig(**rule) for rule in _default_deduction_rules()]
    for item in deduction_rules:
        db.add(
            ExamDeductionRule(
                exam_id=exam.id,
                name=item.name,
                description=item.description,
                points_deducted=item.points_deducted,
                applies_to_json=item.applies_to,
                enabled=item.enabled,
            )
        )


def _clear_downstream_artifacts(db: Session, exam_id: int, *, keep_analysis: bool = False) -> None:
    db.query(QuestionValidationRun).filter(
        QuestionValidationRun.question_id.in_(
            select(ExamQuestion.id).where(ExamQuestion.exam_id == exam_id)
        )
    ).delete(synchronize_session=False)
    db.query(QuestionSourceRef).filter(
        QuestionSourceRef.question_id.in_(
            select(ExamQuestion.id).where(ExamQuestion.exam_id == exam_id)
        )
    ).delete(synchronize_session=False)
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == exam_id).delete(synchronize_session=False)
    db.query(QuestionCandidate).filter(QuestionCandidate.exam_id == exam_id).delete(synchronize_session=False)
    db.query(QuestionBlueprintSlot).filter(QuestionBlueprintSlot.exam_id == exam_id).delete(synchronize_session=False)
    if not keep_analysis:
        db.query(ExamAnalysis).filter(ExamAnalysis.exam_id == exam_id).delete(synchronize_session=False)


def _delete_material_files(materials: list[ExamMaterial]) -> None:
    for material in materials:
        try:
            if material.file_path and os.path.exists(material.file_path):
                os.remove(material.file_path)
        except OSError:
            continue


def _replace_exam_materials(db: Session, exam: Exam) -> None:
    materials = list(exam.materials)
    if not materials:
        return
    _clear_downstream_artifacts(db, exam.id, keep_analysis=False)
    _delete_material_files(materials)
    db.query(ExamMaterial).filter(ExamMaterial.exam_id == exam.id).delete(synchronize_session=False)
    _set_confirmation_meta(exam, confirmed=False)
    exam.status = "draft"
    db.add(exam)
    db.flush()


def _store_pdf_material(db: Session, exam: Exam, file: UploadFile) -> MaterialUploadResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    os.makedirs(settings.upload_dir, exist_ok=True)
    unique_name = f"{uuid.uuid4()}_{file.filename}"
    file_path = os.path.join(settings.upload_dir, unique_name)

    with open(file_path, "wb") as out:
        out.write(file.file.read())

    document = PDFExtractorService.extract_document(file_path)
    material = ExamMaterial(
        exam_id=exam.id,
        filename=file.filename,
        file_path=file_path,
        page_count=document["page_count"],
        extract_status="ready",
        included=True,
        extracted_text=document["text"],
    )
    db.add(material)
    db.flush()

    for chunk in document["chunks"]:
        db.add(
            MaterialChunk(
                material_id=material.id,
                page_number=chunk["page_number"],
                chunk_index=chunk["chunk_index"],
                text=chunk["text"],
                token_count=chunk["token_count"],
                keywords_json=chunk["keywords"],
                embedding_status="pending",
                searchable=True,
            )
        )

    return MaterialUploadResponse(
        material_id=material.id,
        filename=material.filename,
        extracted_chars=len(material.extracted_text),
        page_count=material.page_count,
        chunk_count=len(document["chunks"]),
    )


def _chunk_payloads_for_exam(db: Session, exam_id: int) -> list[dict]:
    stmt = (
        select(MaterialChunk, ExamMaterial)
        .join(ExamMaterial, MaterialChunk.material_id == ExamMaterial.id)
        .where(ExamMaterial.exam_id == exam_id, ExamMaterial.included.is_(True))
        .order_by(MaterialChunk.page_number.asc(), MaterialChunk.chunk_index.asc())
    )
    rows = db.execute(stmt).all()
    return [
        {
            "id": chunk.id,
            "material_id": material.id,
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "keywords": chunk.keywords_json,
            "token_count": chunk.token_count,
            "material_filename": material.filename,
        }
        for chunk, material in rows
    ]


def _load_or_generate_analysis(db: Session, exam: Exam) -> tuple[ExamAnalysis, str, str | None]:
    analysis = db.scalar(select(ExamAnalysis).where(ExamAnalysis.exam_id == exam.id))
    if analysis:
        return analysis, "stored", None

    chunks = _chunk_payloads_for_exam(db, exam.id)
    if not chunks:
        raise HTTPException(status_code=400, detail="Upload PDF material first")

    payload, generator_used, generator_error = ExamAnalysisService.analyze_exam(
        title=exam.title,
        difficulty=exam.difficulty,
        chunks=chunks,
        allow_llm=False,
    )
    analysis = ExamAnalysis(
        exam_id=exam.id,
        domain_guess=payload["domain_guess"],
        summary=payload["summary"],
        major_topics_json=payload["major_topics"],
        core_concepts_json=payload["core_concepts"],
        comparison_pairs_json=payload["comparison_pairs"],
        application_opportunities_json=payload["application_opportunities"],
        common_misconceptions_json=payload["common_misconceptions"],
        suggested_competencies_json=payload["suggested_competencies"],
    )
    db.add(analysis)

    if not exam.competencies:
        suggestions = payload.get("suggested_competencies", [])[:4]
        if suggestions:
            total = exam.question_count
            base = total // len(suggestions)
            remainder = total % len(suggestions)
            for index, item in enumerate(suggestions):
                db.add(
                    ExamCompetency(
                        exam_id=exam.id,
                        name=item.get("name", f"추천 역량 {index + 1}"),
                        source_type="llm_suggested",
                        description=item.get("description", ""),
                        good_answer_traits_json=[],
                        common_misconceptions_json=[],
                        target_question_count=base + (1 if index < remainder else 0),
                        enabled=True,
                    )
                )
    exam.status = "analysis_ready"
    db.add(exam)
    db.commit()
    db.refresh(analysis)
    return analysis, generator_used, generator_error


def _load_or_generate_blueprint(db: Session, exam: Exam) -> tuple[list[QuestionBlueprintSlot], str, str | None]:
    existing = db.scalars(
        select(QuestionBlueprintSlot)
        .where(QuestionBlueprintSlot.exam_id == exam.id)
        .order_by(QuestionBlueprintSlot.question_number.asc())
    ).all()
    if existing:
        return existing, "stored", None

    analysis, _, _ = _load_or_generate_analysis(db, exam)
    chunks = _chunk_payloads_for_exam(db, exam.id)
    if not chunks:
        raise HTTPException(status_code=400, detail="Upload PDF material first")

    competencies = db.scalars(
        select(ExamCompetency).where(ExamCompetency.exam_id == exam.id, ExamCompetency.enabled.is_(True)).order_by(ExamCompetency.id.asc())
    ).all()
    if not competencies:
        raise HTTPException(status_code=400, detail="Configure competencies first")

    analysis_payload = {
        "domain_guess": analysis.domain_guess,
        "summary": analysis.summary,
        "major_topics": analysis.major_topics_json,
        "core_concepts": analysis.core_concepts_json,
        "comparison_pairs": analysis.comparison_pairs_json,
        "application_opportunities": analysis.application_opportunities_json,
        "common_misconceptions": analysis.common_misconceptions_json,
        "suggested_competencies": analysis.suggested_competencies_json,
    }
    blueprint_payload, generator_used, generator_error = ExamBlueprintService.generate_blueprint(
        exam_id=exam.id,
        difficulty=exam.difficulty,
        question_count=exam.question_count,
        total_score=exam.total_score,
        competencies=[
            {
                "id": competency.id,
                "name": competency.name,
                "description": competency.description,
                "target_question_count": competency.target_question_count,
                "enabled": competency.enabled,
            }
            for competency in competencies
        ],
        analysis=analysis_payload,
        chunks=chunks,
        allow_llm=False,
    )

    db.query(QuestionBlueprintSlot).filter(QuestionBlueprintSlot.exam_id == exam.id).delete(synchronize_session=False)
    slots: list[QuestionBlueprintSlot] = []
    for slot in blueprint_payload["slots"]:
        row = QuestionBlueprintSlot(
            exam_id=exam.id,
            question_number=slot["question_number"],
            competency_id=slot["competency_id"],
            question_type=slot["question_type"],
            difficulty=slot["difficulty"],
            target_score=slot["target_score"],
            target_concepts_json=slot["target_concepts"],
            coverage_keywords_json=slot["coverage_keywords"],
            must_include_json=slot["must_include"],
            source_chunk_ids_json=slot["source_chunk_ids"],
            status="draft",
        )
        db.add(row)
        slots.append(row)

    exam.status = "blueprint_ready"
    db.add(exam)
    db.commit()
    for slot in slots:
        db.refresh(slot)
    return slots, generator_used, generator_error


def _question_from_row(row: ExamQuestion, latest_validation: QuestionValidationRun | None = None) -> GeneratedQuestion:
    validation = None
    if latest_validation:
        validation = {
            "valid": latest_validation.valid,
            "scope_ok": latest_validation.scope_ok,
            "competency_ok": latest_validation.competency_ok,
            "difficulty_ok": latest_validation.difficulty_ok,
            "rubric_ok": latest_validation.rubric_ok,
            "evidence_ok": latest_validation.evidence_ok,
            "duplicate_risk": latest_validation.duplicate_risk,
            "issues": latest_validation.issues_json,
        }
    return GeneratedQuestion(
        question_number=row.question_number,
        prompt=row.prompt,
        question_type=row.question_type,
        competency_name=(row.blueprint_slot.competency.name if row.blueprint_slot and row.blueprint_slot.competency else ""),
        rubric=row.rubric,
        keywords_required=row.keywords_required,
        deduction_criteria=row.deduction_criteria,
        model_answer=row.model_answer,
        evidence_points=row.evidence_points,
        score_anchors=row.score_anchors_json,
        source_refs=[
            {
                "material_id": ref.material_id,
                "chunk_id": ref.chunk_id,
                "page_number": ref.page_number,
                "excerpt": ref.excerpt,
                "relevance_note": ref.relevance_note,
            }
            for ref in row.source_refs
        ],
        validation=validation,
    )


def _current_questions(db: Session, exam_id: int) -> list[ExamQuestion]:
    return db.scalars(
        select(ExamQuestion)
        .where(ExamQuestion.exam_id == exam_id)
        .order_by(ExamQuestion.question_number.asc())
    ).all()


@router.post("", response_model=ExamResponse)
def create_exam(payload: ExamCreate, db: Session = Depends(get_db)) -> Exam:
    exam = Exam(
        title=payload.title,
        scope=payload.scope,
        description=payload.description,
        difficulty=payload.difficulty,
        question_count=payload.question_count,
        total_score=payload.total_score,
        language=payload.language,
        generation_style=payload.generation_style,
        rubric=payload.rubric,
        status="draft",
    )
    db.add(exam)
    db.flush()

    settings_payload = ExamSettingsUpdate(
        difficulty=payload.difficulty,
        question_count=payload.question_count,
        total_score=payload.total_score,
        language=payload.language,
        generation_style=payload.generation_style,
        competencies=payload.competencies or _default_competencies(payload.question_count),
        scoring_policy=payload.scoring_policy or _default_scoring_policy(),
        deduction_rules=payload.deduction_rules or _default_deduction_rules(),
    )
    _replace_exam_settings(db, exam, settings_payload)
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return exam


@router.get("", response_model=list[ExamListItemResponse])
def list_exams(db: Session = Depends(get_db)) -> list[ExamListItemResponse]:
    exams = db.scalars(select(Exam).order_by(Exam.updated_at.desc(), Exam.id.desc())).all()
    return [_exam_list_item(exam) for exam in exams]


@router.get("/{exam_id}", response_model=ExamResponse)
def get_exam(exam_id: int, db: Session = Depends(get_db)) -> Exam:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


@router.patch("/{exam_id}", response_model=ExamResponse)
def update_exam(
    exam_id: int,
    payload: ExamUpdate,
    db: Session = Depends(get_db),
) -> Exam:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    difficulty_changed = exam.difficulty != payload.difficulty
    exam.title = payload.title
    exam.description = payload.description
    exam.difficulty = payload.difficulty
    if difficulty_changed:
        _clear_downstream_artifacts(db, exam_id, keep_analysis=False)
        _set_confirmation_meta(exam, confirmed=False)
        exam.status = "materials_ready" if exam.materials else "draft"
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return exam


@router.delete("/{exam_id}", response_model=ExamDeleteResponse)
def delete_exam(exam_id: int, db: Session = Depends(get_db)) -> ExamDeleteResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    _delete_material_files(list(exam.materials))
    db.delete(exam)
    db.commit()
    return ExamDeleteResponse(deleted=True, exam_id=exam_id)


@router.get("/{exam_id}/settings", response_model=ExamSettingsResponse)
def get_exam_settings(exam_id: int, db: Session = Depends(get_db)) -> ExamSettingsResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    return _settings_payload_from_exam(exam)


@router.put("/{exam_id}/settings", response_model=ExamSettingsResponse)
def update_exam_settings(
    exam_id: int,
    payload: ExamSettingsUpdate,
    db: Session = Depends(get_db),
) -> ExamSettingsResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    _replace_exam_settings(db, exam, payload)
    _clear_downstream_artifacts(db, exam_id, keep_analysis=False)
    _set_confirmation_meta(exam, confirmed=False)
    exam.status = "materials_ready" if exam.materials else "draft"
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return _settings_payload_from_exam(exam)


@router.get("/{exam_id}/materials", response_model=list[MaterialSummaryResponse])
def list_exam_materials(exam_id: int, db: Session = Depends(get_db)) -> list[MaterialSummaryResponse]:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    return [
        MaterialSummaryResponse(
            id=material.id,
            filename=material.filename,
            page_count=material.page_count,
            extract_status=material.extract_status,
            included=material.included,
            extracted_chars=len(material.extracted_text or ""),
            chunk_count=len(material.chunks),
        )
        for material in exam.materials
    ]


@router.post("/{exam_id}/materials/pdf", response_model=MaterialUploadResponse)
def upload_exam_pdf(
    exam_id: int,
    file: UploadFile = File(...),
    replace_existing: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> MaterialUploadResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    if replace_existing:
        _replace_exam_materials(db, exam)
    else:
        _clear_downstream_artifacts(db, exam_id, keep_analysis=False)

    response = _store_pdf_material(db, exam, file)
    _set_confirmation_meta(exam, confirmed=False)
    exam.status = "materials_ready"
    db.add(exam)
    db.commit()
    return response


@router.post("/{exam_id}/materials/pdfs", response_model=MaterialBatchUploadResponse)
def upload_exam_pdfs(
    exam_id: int,
    files: list[UploadFile] = File(...),
    replace_existing: bool = Form(default=True),
    db: Session = Depends(get_db),
) -> MaterialBatchUploadResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one PDF")

    if replace_existing:
        _replace_exam_materials(db, exam)
    else:
        _clear_downstream_artifacts(db, exam_id, keep_analysis=False)

    responses = [_store_pdf_material(db, exam, file) for file in files]
    _set_confirmation_meta(exam, confirmed=False)
    exam.status = "materials_ready"
    db.add(exam)
    db.commit()
    return MaterialBatchUploadResponse(exam_id=exam.id, replaced=replace_existing, materials=responses)


@router.delete("/{exam_id}/materials/{material_id}", response_model=list[MaterialSummaryResponse])
def delete_exam_material(
    exam_id: int,
    material_id: int,
    db: Session = Depends(get_db),
) -> list[MaterialSummaryResponse]:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    material = db.scalar(select(ExamMaterial).where(ExamMaterial.id == material_id, ExamMaterial.exam_id == exam_id))
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")

    _clear_downstream_artifacts(db, exam_id, keep_analysis=False)
    _delete_material_files([material])
    db.delete(material)
    _set_confirmation_meta(exam, confirmed=False)
    exam.status = "materials_ready" if len(exam.materials) > 1 else "draft"
    db.add(exam)
    db.commit()
    db.refresh(exam)

    return [
        MaterialSummaryResponse(
            id=row.id,
            filename=row.filename,
            page_count=row.page_count,
            extract_status=row.extract_status,
            included=row.included,
            extracted_chars=len(row.extracted_text or ""),
            chunk_count=len(row.chunks),
        )
        for row in exam.materials
    ]


@router.post("/{exam_id}/analysis", response_model=ExamAnalysisResponse)
def analyze_exam_materials(exam_id: int, db: Session = Depends(get_db)) -> ExamAnalysisResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    db.query(ExamAnalysis).filter(ExamAnalysis.exam_id == exam.id).delete(synchronize_session=False)
    db.query(QuestionBlueprintSlot).filter(QuestionBlueprintSlot.exam_id == exam.id).delete(synchronize_session=False)
    db.query(QuestionCandidate).filter(QuestionCandidate.exam_id == exam.id).delete(synchronize_session=False)
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == exam.id).delete(synchronize_session=False)

    analysis, _, _ = _load_or_generate_analysis(db, exam)
    return ExamAnalysisResponse(
        exam_id=exam.id,
        domain_guess=analysis.domain_guess,
        summary=analysis.summary,
        major_topics=analysis.major_topics_json,
        core_concepts=analysis.core_concepts_json,
        comparison_pairs=analysis.comparison_pairs_json,
        application_opportunities=analysis.application_opportunities_json,
        common_misconceptions=analysis.common_misconceptions_json,
        suggested_competencies=analysis.suggested_competencies_json,
    )


@router.get("/{exam_id}/analysis", response_model=ExamAnalysisResponse)
def get_exam_analysis(exam_id: int, db: Session = Depends(get_db)) -> ExamAnalysisResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    analysis = db.scalar(select(ExamAnalysis).where(ExamAnalysis.exam_id == exam_id))
    if not analysis:
        raise HTTPException(status_code=404, detail="Exam analysis not found")
    return ExamAnalysisResponse(
        exam_id=exam.id,
        domain_guess=analysis.domain_guess,
        summary=analysis.summary,
        major_topics=analysis.major_topics_json,
        core_concepts=analysis.core_concepts_json,
        comparison_pairs=analysis.comparison_pairs_json,
        application_opportunities=analysis.application_opportunities_json,
        common_misconceptions=analysis.common_misconceptions_json,
        suggested_competencies=analysis.suggested_competencies_json,
    )


@router.post("/{exam_id}/blueprint/generate", response_model=BlueprintResponse)
def generate_exam_blueprint(exam_id: int, db: Session = Depends(get_db)) -> BlueprintResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    db.query(QuestionBlueprintSlot).filter(QuestionBlueprintSlot.exam_id == exam.id).delete(synchronize_session=False)
    db.query(QuestionCandidate).filter(QuestionCandidate.exam_id == exam.id).delete(synchronize_session=False)
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == exam.id).delete(synchronize_session=False)
    slots, _, _ = _load_or_generate_blueprint(db, exam)
    competency_names = {item.id: item.name for item in exam.competencies}
    return BlueprintResponse(
        exam_id=exam.id,
        summary="시험 블루프린트를 자동 생성했습니다.",
        slots=[
            BlueprintSlotResponse(
                id=slot.id,
                question_number=slot.question_number,
                competency_id=slot.competency_id,
                competency_name=competency_names.get(slot.competency_id, ""),
                question_type=slot.question_type,
                difficulty=slot.difficulty,
                target_score=slot.target_score,
                target_concepts=slot.target_concepts_json,
                coverage_keywords=slot.coverage_keywords_json,
                must_include=slot.must_include_json,
                source_chunk_ids=slot.source_chunk_ids_json,
                status=slot.status,
            )
            for slot in slots
        ],
    )


@router.get("/{exam_id}/blueprint", response_model=BlueprintResponse)
def get_exam_blueprint(exam_id: int, db: Session = Depends(get_db)) -> BlueprintResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    slots = db.scalars(
        select(QuestionBlueprintSlot)
        .where(QuestionBlueprintSlot.exam_id == exam_id)
        .order_by(QuestionBlueprintSlot.question_number.asc())
    ).all()
    if not slots:
        raise HTTPException(status_code=404, detail="Blueprint not found")
    competency_names = {item.id: item.name for item in exam.competencies}
    return BlueprintResponse(
        exam_id=exam.id,
        summary="저장된 블루프린트",
        slots=[
            BlueprintSlotResponse(
                id=slot.id,
                question_number=slot.question_number,
                competency_id=slot.competency_id,
                competency_name=competency_names.get(slot.competency_id, ""),
                question_type=slot.question_type,
                difficulty=slot.difficulty,
                target_score=slot.target_score,
                target_concepts=slot.target_concepts_json,
                coverage_keywords=slot.coverage_keywords_json,
                must_include=slot.must_include_json,
                source_chunk_ids=slot.source_chunk_ids_json,
                status=slot.status,
            )
            for slot in slots
        ],
    )


@router.post("/{exam_id}/generate-questions", response_model=QuestionGenerationResponse)
def generate_questions(exam_id: int, db: Session = Depends(get_db)) -> QuestionGenerationResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    slots, _, _ = _load_or_generate_blueprint(db, exam)
    chunks = _chunk_payloads_for_exam(db, exam.id)
    if not chunks:
        raise HTTPException(status_code=400, detail="Upload PDF material first")

    chunk_map = {chunk["id"]: chunk for chunk in chunks}
    competencies = {
        item.id: {
            "id": item.id,
            "name": item.name,
            "description": item.description,
        }
        for item in exam.competencies
    }
    scoring_policy = _settings_payload_from_exam(exam).scoring_policy.model_dump()
    deduction_rules = [item.model_dump() for item in _settings_payload_from_exam(exam).deduction_rules]

    generation_result = QuestionGeneratorService.generate_structured_questions(
        difficulty=exam.difficulty,
        slots=[
            {
                "question_number": slot.question_number,
                "competency_id": slot.competency_id,
                "question_type": slot.question_type,
                "difficulty": slot.difficulty,
                "target_score": slot.target_score,
                "target_concepts": slot.target_concepts_json,
                "coverage_keywords": slot.coverage_keywords_json,
                "must_include": slot.must_include_json,
                "source_chunk_ids": slot.source_chunk_ids_json,
            }
            for slot in slots
        ],
        competencies_by_id=competencies,
        chunks_by_id=chunk_map,
        scoring_policy=scoring_policy,
        deduction_rules=deduction_rules,
    )

    if generation_result.degraded or len(generation_result.questions) != len(slots):
        detail = generation_result.generator_error or "Gemini question generation did not complete successfully"
        raise HTTPException(status_code=502, detail=ExamLLMService._safe_error_message(RuntimeError(detail)))

    invalid_questions = [
        question.question_number
        for question in generation_result.questions
        if not question.validation or not question.validation.valid
    ]
    if invalid_questions:
        raise HTTPException(
            status_code=502,
            detail=f"Generated questions failed validation: {invalid_questions}",
        )

    db.query(QuestionValidationRun).filter(
        QuestionValidationRun.question_id.in_(select(ExamQuestion.id).where(ExamQuestion.exam_id == exam.id))
    ).delete(synchronize_session=False)
    db.query(QuestionSourceRef).filter(
        QuestionSourceRef.question_id.in_(select(ExamQuestion.id).where(ExamQuestion.exam_id == exam.id))
    ).delete(synchronize_session=False)
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == exam.id).delete(synchronize_session=False)
    db.query(QuestionCandidate).filter(QuestionCandidate.exam_id == exam.id).delete(synchronize_session=False)

    slot_map = {slot.question_number: slot for slot in slots}
    stored_questions: list[GeneratedQuestion] = []
    for question in generation_result.questions:
        slot = slot_map[question.question_number]
        candidate = QuestionCandidate(
            exam_id=exam.id,
            blueprint_slot_id=slot.id,
            competency_id=slot.competency_id,
            candidate_index=1,
            prompt=question.prompt,
            question_type=question.question_type,
            target_score=int(question.rubric.get("max_score", slot.target_score)),
            keywords_required_json=question.keywords_required,
            deduction_criteria_json=question.deduction_criteria,
            model_answer=question.model_answer,
            evidence_points_json=question.evidence_points,
            acceptable_answer_traits_json=[],
            common_misconceptions_json=[],
            score_anchors_json=question.score_anchors,
            source_refs_json=[ref.model_dump() for ref in question.source_refs],
            generator_model=generation_result.generator_used,
            is_selected=True,
        )
        db.add(candidate)
        db.flush()

        question_row = ExamQuestion(
            exam_id=exam.id,
            blueprint_slot_id=slot.id,
            selected_candidate_id=candidate.id,
            question_number=question.question_number,
            prompt=question.prompt,
            question_type=question.question_type,
            status="validated" if question.validation and question.validation.valid else "generated",
            rubric=question.rubric,
            keywords_required=question.keywords_required,
            deduction_criteria=question.deduction_criteria,
            model_answer=question.model_answer,
            evidence_points=question.evidence_points,
            score_anchors_json=question.score_anchors,
        )
        db.add(question_row)
        db.flush()

        for ref in question.source_refs:
            material_id = ref.material_id
            if material_id is None and ref.chunk_id and ref.chunk_id in chunk_map:
                material_id = chunk_map[ref.chunk_id]["material_id"]
            if material_id is None:
                continue
            db.add(
                QuestionSourceRef(
                    question_id=question_row.id,
                    material_id=material_id,
                    chunk_id=ref.chunk_id,
                    page_number=ref.page_number,
                    excerpt=ref.excerpt,
                    relevance_note=ref.relevance_note,
                )
            )

        if question.validation:
            db.add(
                QuestionValidationRun(
                    question_id=question_row.id,
                    validator_model="heuristic",
                    valid=question.validation.valid,
                    scope_ok=question.validation.scope_ok,
                    competency_ok=question.validation.competency_ok,
                    difficulty_ok=question.validation.difficulty_ok,
                    rubric_ok=question.validation.rubric_ok,
                    evidence_ok=question.validation.evidence_ok,
                    duplicate_risk=question.validation.duplicate_risk,
                    issues_json=question.validation.issues,
                )
            )
        stored_questions.append(question)

    _set_confirmation_meta(exam, confirmed=False)
    all_valid = all(question.validation and question.validation.valid for question in stored_questions)
    exam.status = "questions_validated" if all_valid else "questions_generated"
    db.add(exam)
    db.commit()

    confirmed, confirmed_at = _question_response_meta(exam)
    return QuestionGenerationResponse(
        exam_id=exam.id,
        question_count=len(stored_questions),
        generator_used=generation_result.generator_used,
        generator_error=generation_result.generator_error,
        confirmed=confirmed,
        confirmed_at=confirmed_at,
        questions=stored_questions,
    )


@router.get("/{exam_id}/questions", response_model=QuestionGenerationResponse)
def get_questions(exam_id: int, db: Session = Depends(get_db)) -> QuestionGenerationResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    rows = _current_questions(db, exam.id)
    questions = []
    for row in rows:
        latest_validation = row.validation_runs[-1] if row.validation_runs else None
        questions.append(_question_from_row(row, latest_validation))

    confirmed, confirmed_at = _question_response_meta(exam)
    return QuestionGenerationResponse(
        exam_id=exam.id,
        question_count=len(questions),
        generator_used="stored",
        generator_error=None,
        confirmed=confirmed,
        confirmed_at=confirmed_at,
        questions=questions,
    )


@router.put("/{exam_id}/questions", response_model=QuestionGenerationResponse)
def update_questions(
    exam_id: int,
    payload: QuestionsUpdateRequest,
    db: Session = Depends(get_db),
) -> QuestionGenerationResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    slots = db.scalars(
        select(QuestionBlueprintSlot)
        .where(QuestionBlueprintSlot.exam_id == exam.id)
        .order_by(QuestionBlueprintSlot.question_number.asc())
    ).all()
    if len(slots) != exam.question_count:
        raise HTTPException(
            status_code=409,
            detail=(
                "Question blueprint is missing or stale. "
                "Regenerate questions after changing materials or settings before saving edits."
            ),
        )
    slot_map = {slot.question_number: slot for slot in slots}

    chunks = _chunk_payloads_for_exam(db, exam.id)
    chunk_map = {chunk["id"]: chunk for chunk in chunks}

    db.query(QuestionValidationRun).filter(
        QuestionValidationRun.question_id.in_(select(ExamQuestion.id).where(ExamQuestion.exam_id == exam.id))
    ).delete(synchronize_session=False)
    db.query(QuestionSourceRef).filter(
        QuestionSourceRef.question_id.in_(select(ExamQuestion.id).where(ExamQuestion.exam_id == exam.id))
    ).delete(synchronize_session=False)
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == exam.id).delete(synchronize_session=False)

    ordered_questions = sorted(payload.questions, key=lambda question: question.question_number)
    used_prompts: set[str] = set()
    for question in ordered_questions:
        validation = QuestionGeneratorService._validate_question(question, chunk_map, used_prompts)
        used_prompts.add(question.prompt.strip())
        slot = slot_map.get(question.question_number)
        if slot is None:
            raise HTTPException(
                status_code=409,
                detail=f"Question blueprint slot is missing for Q{question.question_number}. Regenerate questions first.",
            )
        question_row = ExamQuestion(
            exam_id=exam.id,
            blueprint_slot_id=slot.id,
            selected_candidate_id=None,
            question_number=question.question_number,
            prompt=question.prompt,
            question_type=question.question_type,
            status="edited",
            rubric=question.rubric,
            keywords_required=question.keywords_required,
            deduction_criteria=question.deduction_criteria,
            model_answer=question.model_answer,
            evidence_points=question.evidence_points,
            score_anchors_json=question.score_anchors,
        )
        db.add(question_row)
        db.flush()

        for ref in question.source_refs:
            material_id = ref.material_id
            if material_id is None and ref.chunk_id and ref.chunk_id in chunk_map:
                material_id = chunk_map[ref.chunk_id]["material_id"]
            if material_id is None:
                continue
            db.add(
                QuestionSourceRef(
                    question_id=question_row.id,
                    material_id=material_id,
                    chunk_id=ref.chunk_id,
                    page_number=ref.page_number,
                    excerpt=ref.excerpt,
                    relevance_note=ref.relevance_note,
                )
            )

        db.add(
            QuestionValidationRun(
                question_id=question_row.id,
                validator_model="manual-edit",
                valid=validation.valid,
                scope_ok=validation.scope_ok,
                competency_ok=validation.competency_ok,
                difficulty_ok=validation.difficulty_ok,
                rubric_ok=validation.rubric_ok,
                evidence_ok=validation.evidence_ok,
                duplicate_risk=validation.duplicate_risk,
                issues_json=validation.issues,
            )
        )
        question.validation = validation

    _set_confirmation_meta(exam, confirmed=False)
    exam.status = "questions_generated"
    db.add(exam)
    db.commit()

    return QuestionGenerationResponse(
        exam_id=exam.id,
        question_count=len(ordered_questions),
        generator_used="manual-edit",
        generator_error=None,
        confirmed=False,
        confirmed_at=None,
        questions=ordered_questions,
    )


@router.post("/{exam_id}/questions/confirm", response_model=QuestionGenerationResponse)
def confirm_questions(exam_id: int, db: Session = Depends(get_db)) -> QuestionGenerationResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    rows = _current_questions(db, exam.id)
    if len(rows) != exam.question_count:
        raise HTTPException(status_code=400, detail=f"Expected {exam.question_count} questions before confirmation")
    missing_slot_questions = [
        row.question_number for row in rows if row.blueprint_slot_id is None or row.blueprint_slot is None
    ]
    if missing_slot_questions:
        missing_label = ", ".join(f"Q{number}" for number in missing_slot_questions)
        raise HTTPException(
            status_code=409,
            detail=(
                f"Question blueprint link is missing for {missing_label}. "
                "Regenerate questions after changing materials or settings."
            ),
        )

    chunks = _chunk_payloads_for_exam(db, exam.id)
    chunk_map = {chunk["id"]: chunk for chunk in chunks}
    used_prompts: set[str] = set()
    validated_questions: list[GeneratedQuestion] = []
    for row in rows:
        question = _question_from_row(row)
        validation = QuestionGeneratorService._validate_question(question, chunk_map, used_prompts)
        used_prompts.add(question.prompt.strip())
        if not validation.valid:
            raise HTTPException(
                status_code=400,
                detail=f"Q{question.question_number} validation failed: {', '.join(validation.issues)}",
            )
        validated_questions.append(question)

    _set_confirmation_meta(exam, confirmed=True)
    exam.status = "questions_confirmed"
    db.add(exam)
    db.flush()

    latest_version = db.scalar(
        select(func.max(QuestionSetVersion.version_no)).where(QuestionSetVersion.exam_id == exam.id)
    ) or 0
    db.add(
        QuestionSetVersion(
            exam_id=exam.id,
            version_no=int(latest_version) + 1,
            status="confirmed",
            snapshot_json={
                "exam_id": exam.id,
                "confirmed_at": (exam.rubric.get("_meta", {}) or {}).get("confirmed_at"),
                "questions": [question.model_dump() for question in validated_questions],
            },
        )
    )
    db.commit()

    confirmed, confirmed_at = _question_response_meta(exam)
    return QuestionGenerationResponse(
        exam_id=exam.id,
        question_count=len(validated_questions),
        generator_used="confirmed",
        generator_error=None,
        confirmed=confirmed,
        confirmed_at=confirmed_at,
        questions=validated_questions,
    )


@router.post("/{exam_id}/questions/{question_number}/grade-preview", response_model=GradePreviewResponse)
def grade_preview(
    exam_id: int,
    question_number: int,
    payload: GradePreviewRequest,
    db: Session = Depends(get_db),
) -> GradePreviewResponse:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    row = db.scalar(
        select(ExamQuestion).where(
            ExamQuestion.exam_id == exam_id,
            ExamQuestion.question_number == question_number,
        )
    )
    if not row:
        raise HTTPException(status_code=404, detail="Question not found")

    question = GeneratedQuestion(
        question_number=row.question_number,
        prompt=row.prompt,
        question_type=row.question_type,
        competency_name="",
        rubric=row.rubric,
        keywords_required=row.keywords_required,
        deduction_criteria=row.deduction_criteria,
        model_answer=row.model_answer,
        evidence_points=row.evidence_points,
        score_anchors=row.score_anchors_json,
        source_refs=[],
        validation=None,
    )

    scored = GradingService.score_answer(payload.answer_text, question)
    return GradePreviewResponse(
        exam_id=exam_id,
        question_number=question_number,
        max_score=scored["max_score"],
        final_score=scored["final_score"],
        provider_results=scored["provider_results"],
        provider_errors=scored["provider_errors"],
    )
