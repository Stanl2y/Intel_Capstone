export interface RuntimeSourceRef {
  material_id?: number | null;
  chunk_id?: number | null;
  page_number?: number;
  excerpt?: string;
  relevance_note?: string;
}

export interface RuntimeQuestion {
  question_number: number;
  prompt: string;
  question_type: string;
  competency_name: string;
  rubric: {
    max_score?: number;
    [key: string]: unknown;
  };
  keywords_required: string[];
  deduction_criteria: string[];
  model_answer: string;
  evidence_points: string[];
  score_anchors?: Record<string, string>;
  source_refs?: RuntimeSourceRef[];
}

export interface VoiceProfile {
  id: number;
  exam_id: number;
  student_id: string;
  reference_audio_path: string;
  reference_text: string;
  mood_value: string;
  tts_style: Record<string, unknown>;
  cloning_status: string;
  provider: string;
  speaker_asset_path: string;
  last_error: string;
}

export interface QuestionAudioAsset {
  id: number;
  exam_id: number;
  question_set_version_id: number;
  voice_profile_id: number;
  question_number: number;
  script_text: string;
  audio_path: string;
  provider: string;
  status: string;
  duration_ms: number;
  error_message: string;
}

export interface QuestionAudioGenerationResponse {
  exam_id: number;
  question_set_version_id: number;
  voice_profile_id: number;
  provider: string;
  assets: QuestionAudioAsset[];
}

export interface ExamSessionItem {
  id: number;
  question_number: number;
  status: string;
  question: RuntimeQuestion;
  question_audio_asset_id: number | null;
  answer_audio_path: string;
  answer_transcript: string;
  end_reason: string;
  score: number;
  max_score: number;
  rationale: string;
  matched_keywords: string[];
  missing_keywords: string[];
}

export interface ExamSession {
  id: number;
  exam_id: number;
  exam_title: string;
  exam_difficulty: string;
  question_set_version_id: number;
  student_id: string;
  voice_profile_id: number;
  status: string;
  current_question_number: number;
  total_score: number;
  final_feedback: {
    summary?: string;
    strengths?: string[];
    weaknesses?: string[];
    competency_breakdown?: Record<string, { score: number; max_score: number }>;
    [key: string]: unknown;
  };
  launch_url: string;
  voice_profile: VoiceProfile;
  items: ExamSessionItem[];
}

export interface ExamSessionAnswerResponse {
  session: ExamSession;
  item: ExamSessionItem;
  completed: boolean;
  next_question_number: number | null;
}
