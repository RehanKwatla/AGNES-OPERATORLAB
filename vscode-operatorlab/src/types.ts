export interface OperatorItem {
  id?: string
  code: string
  name: string
  category: string
  summary: string
  complexity: string
  executable: boolean
}

export interface ProjectItem {
  id: string
  name: string
  description: string
  status: string
}

export interface ExperimentItem {
  id: string
  project_id: string
  operator_id: string
  operator_code: string
  operator_name: string
  name: string
  language: string
  status: string
  rows: number
  cols: number
  inner_dim: number
  density: number | null
  seed: number
  dtype: string
  atol: number
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user: {
    id: string
    email: string
    display_name: string
  }
}

export interface CandidateGenerationRequest {
  source_code: string
  function_name: 'sparse_gemm'
  language: 'Python'
  instructions?: string
  top_p?: number
  temperature?: number
  max_tokens?: number
  num_candidates?: 5
}

export interface CandidateEvaluation {
  execution_status: 'succeeded' | 'failed' | 'rejected' | 'skipped'
  verification_status: 'pass' | 'fail' | 'error' | 'not_run'
  rejection_reason: string | null
  oracle: string | null
  atol: number | null
  max_abs_error: number | null
  max_rel_error: number | null
  mean_abs_error: number | null
  baseline_median_seconds: number | null
  candidate_median_seconds: number | null
  baseline_min_seconds: number | null
  candidate_min_seconds: number | null
  speedup: number | null
  runtime_improvement_percent: number | null
  rank: number | null
}

export interface CandidateSummary {
  candidate_id: string
  batch_id: string
  experiment_id: string
  content_sha256: string
  normalized_sha256: string | null
  is_duplicate: boolean
  duplicate_of_candidate_id: string | null
  generation_status: 'succeeded' | 'failed'
  validation_status: 'valid' | 'invalid_syntax' | 'invalid_signature' | 'empty' | 'malformed' | 'not_validated'
  validation_error: string | null
  model_name: string
  response_id: string | null
  prompt_tokens: number | null
  completion_tokens: number | null
  temperature: number
  top_p: number
  max_tokens: number
  strategy_note: string | null
  error_code: string | null
  error_message: string | null
  evaluation: CandidateEvaluation | null
  created_at: string
}

export interface CandidateDetail extends CandidateSummary {
  source_code: string
  cases: Array<Record<string, unknown>> | null
}

export interface CandidateBatchResponse {
  batch_id: string
  experiment_id: string
  operator_code: string
  function_name: string
  prompt_version: string
  model_name: string
  status: 'queued' | 'generating' | 'verifying' | 'succeeded' | 'partial' | 'failed'
  requested_candidates: number
  generated_candidates: number
  unique_candidates: number
  failed_candidates: number
  fallback_used: boolean
  fallback_reason: string | null
  has_valid_winner: boolean
  winner_candidate_id: string | null
  no_winner_reason: string | null
  error_code: string | null
  error_message: string | null
  rq_job_id: string | null
  candidates: CandidateSummary[]
}

export interface LocalAnalysisResult {
  detectedOperator: string
  compatibleWithBackend: boolean
  functionName: string | null
  parameters: string[]
  bottlenecks: string[]
  opportunities: string[]
  summary: string
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}
