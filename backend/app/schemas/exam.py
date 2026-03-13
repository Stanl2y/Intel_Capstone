from pydantic import BaseModel, Field


class CompetencyConfig(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=255)
    source_type: str = Field(default="preset")
    description: str = Field(default="")
    good_answer_traits: list[str] = Field(default_factory=list)
    common_misconceptions: list[str] = Field(default_factory=list)
    target_question_count: int = Field(default=0, ge=0, le=20)
    enabled: bool = True


class ScoringPolicyConfig(BaseModel):
    distribution_mode: str = Field(default="weighted_by_competency")
    partial_credit_allowed: bool = True
    evidence_required: bool = True
    outside_knowledge_policy: str = Field(default="strictly_pdf_only")
    default_keyword_count: dict = Field(default_factory=lambda: {"min": 3, "max": 5})
    default_source_ref_count: dict = Field(default_factory=lambda: {"min": 2, "max": 3})


class DeductionRuleConfig(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="")
    points_deducted: int = Field(default=1, ge=0, le=10)
    applies_to: list[str] = Field(default_factory=list)
    enabled: bool = True


class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    scope: str = Field(default="")
    description: str = Field(default="")
    difficulty: str = Field(default="medium")
    question_count: int = Field(default=20, ge=20, le=20)
    total_score: int = Field(default=100, ge=20, le=200)
    language: str = Field(default="ko", min_length=2, max_length=20)
    generation_style: str = Field(default="strict_oral_exam", min_length=1, max_length=100)
    rubric: dict = Field(default_factory=dict)
    competencies: list[CompetencyConfig] = Field(default_factory=list)
    scoring_policy: ScoringPolicyConfig | None = None
    deduction_rules: list[DeductionRuleConfig] = Field(default_factory=list)


class ExamUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="")
    difficulty: str = Field(default="medium")


class ExamSettingsUpdate(BaseModel):
    difficulty: str = Field(default="medium")
    question_count: int = Field(default=20, ge=20, le=20)
    total_score: int = Field(default=100, ge=20, le=200)
    language: str = Field(default="ko", min_length=2, max_length=20)
    generation_style: str = Field(default="strict_oral_exam", min_length=1, max_length=100)
    competencies: list[CompetencyConfig] = Field(default_factory=list)
    scoring_policy: ScoringPolicyConfig = Field(default_factory=ScoringPolicyConfig)
    deduction_rules: list[DeductionRuleConfig] = Field(default_factory=list)


class ExamResponse(BaseModel):
    id: int
    title: str
    scope: str
    description: str
    difficulty: str
    question_count: int
    total_score: int
    language: str
    generation_style: str
    status: str
    rubric: dict

    class Config:
        from_attributes = True


class ExamListItemResponse(BaseModel):
    id: int
    title: str
    description: str
    difficulty: str
    question_count: int
    total_score: int
    status: str
    material_count: int
    confirmed: bool
    confirmed_at: str | None = None
    updated_at: str | None = None


class ExamDeleteResponse(BaseModel):
    deleted: bool = True
    exam_id: int


class MaterialUploadResponse(BaseModel):
    material_id: int
    filename: str
    extracted_chars: int
    page_count: int = 0
    chunk_count: int = 0


class MaterialBatchUploadResponse(BaseModel):
    exam_id: int
    replaced: bool = False
    materials: list[MaterialUploadResponse] = Field(default_factory=list)


class MaterialSummaryResponse(BaseModel):
    id: int
    filename: str
    page_count: int
    extract_status: str
    included: bool
    extracted_chars: int
    chunk_count: int

    class Config:
        from_attributes = True


class ExamSettingsResponse(BaseModel):
    exam_id: int
    difficulty: str
    question_count: int
    total_score: int
    language: str
    generation_style: str
    competencies: list[CompetencyConfig]
    scoring_policy: ScoringPolicyConfig
    deduction_rules: list[DeductionRuleConfig]


class ExamAnalysisResponse(BaseModel):
    exam_id: int
    domain_guess: str
    summary: str
    major_topics: list = Field(default_factory=list)
    core_concepts: list = Field(default_factory=list)
    comparison_pairs: list = Field(default_factory=list)
    application_opportunities: list = Field(default_factory=list)
    common_misconceptions: list = Field(default_factory=list)
    suggested_competencies: list = Field(default_factory=list)


class BlueprintSlotResponse(BaseModel):
    id: int | None = None
    question_number: int
    competency_id: int | None = None
    competency_name: str = ""
    question_type: str
    difficulty: str
    target_score: int
    target_concepts: list[str] = Field(default_factory=list)
    coverage_keywords: list[str] = Field(default_factory=list)
    must_include: list[str] = Field(default_factory=list)
    source_chunk_ids: list[int] = Field(default_factory=list)
    status: str = "draft"


class BlueprintResponse(BaseModel):
    exam_id: int
    summary: str
    slots: list[BlueprintSlotResponse]


class QuestionSourceRef(BaseModel):
    material_id: int | None = None
    chunk_id: int | None = None
    page_number: int = 0
    excerpt: str = ""
    relevance_note: str = ""


class QuestionValidationSummary(BaseModel):
    valid: bool = False
    scope_ok: bool = False
    competency_ok: bool = False
    difficulty_ok: bool = False
    rubric_ok: bool = False
    evidence_ok: bool = False
    duplicate_risk: float = 0.0
    issues: list[str] = Field(default_factory=list)


class GeneratedQuestion(BaseModel):
    question_number: int
    prompt: str
    question_type: str = "understand"
    competency_name: str = ""
    rubric: dict = Field(default_factory=dict)
    keywords_required: list[str] = Field(default_factory=list)
    deduction_criteria: list[str] = Field(default_factory=list)
    model_answer: str
    evidence_points: list[str] = Field(default_factory=list)
    score_anchors: dict = Field(default_factory=dict)
    source_refs: list[QuestionSourceRef] = Field(default_factory=list)
    validation: QuestionValidationSummary | None = None


class QuestionGenerationResponse(BaseModel):
    exam_id: int
    question_count: int
    generator_used: str
    generator_error: str | None = None
    confirmed: bool = False
    confirmed_at: str | None = None
    questions: list[GeneratedQuestion]


class QuestionsUpdateRequest(BaseModel):
    questions: list[GeneratedQuestion] = Field(min_length=20, max_length=20)


class GradePreviewRequest(BaseModel):
    answer_text: str = Field(min_length=1)


class ProviderGradeResult(BaseModel):
    provider: str
    score: int
    rationale: str
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)


class GradePreviewResponse(BaseModel):
    exam_id: int
    question_number: int
    max_score: int
    final_score: int
    provider_results: list[ProviderGradeResult]
    provider_errors: list[str] = Field(default_factory=list)
