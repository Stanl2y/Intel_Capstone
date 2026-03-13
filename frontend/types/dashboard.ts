export interface ProjectSummary {
  id: number;
  title: string;
  description: string;
  difficulty: string;
  question_count: number;
  total_score: number;
  status: string;
  material_count: number;
  confirmed: boolean;
  confirmed_at: string | null;
  updated_at: string | null;
}

export interface Exam {
  id: number;
  title: string;
  scope: string;
  description: string;
  difficulty: string;
  question_count: number;
  total_score: number;
  language: string;
  generation_style: string;
  status: string;
  rubric: Record<string, unknown>;
}

export interface MaterialSummary {
  id: number;
  filename: string;
  page_count: number;
  extract_status: string;
  included: boolean;
  extracted_chars: number;
  chunk_count: number;
}

export interface GeneratedQuestion {
  question_number: number;
  prompt: string;
  question_type: string;
  competency_name: string;
  rubric: {
    max_score?: number;
    [key: string]: number | undefined;
  };
  keywords_required: string[];
  deduction_criteria: string[];
  model_answer: string;
  evidence_points: string[];
  validation?: {
    valid: boolean;
    issues: string[];
  } | null;
  valid: boolean;
  issues: string[];
}

export interface QuestionResponse {
  exam_id: number;
  question_count: number;
  generator_used: string;
  generator_error: string | null;
  confirmed: boolean;
  confirmed_at: string | null;
  questions: GeneratedQuestion[];
}

export interface CreateProjectState {
  title: string;
  description: string;
  difficulty: string;
}

export interface ProjectFormState {
  title: string;
  description: string;
  difficulty: string;
}
