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
  function_name:
    | 'sparse_gemm'
    | 'dot_product'
    | 'layer_norm'
    | 'dense_gemm'
    | 'tree_reduction'
    | 'prefix_scan'
    | 'fir_convolution'
    | 'finite_difference'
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
  operatorCode?: string | null
  executable?: boolean
  compatibleWithBackend: boolean
  functionName: string | null
  parameters: string[]
  bottlenecks: string[]
  opportunities: string[]
  summary: string
}

export interface IntelligentAnalysisRequest {
  source_code: string
  operator_hint?: string | null
  rows?: number | null
  cols?: number | null
  inner_dim?: number | null
  density?: number | null
  use_ai?: boolean
}

export interface IntelligentAnalysisResponse {
  static: {
    detected_operator: string
    operator_code: string | null
    executable: boolean
    candidate_generation_supported: boolean
    function_name: string | null
    parameters: string[]
    data_structures: string[]
    loop_nesting_depth: number
    complexity_estimate: string
    memory_pattern: string
    findings: Array<{ severity: string; category: string; title: string; evidence: string; measured: false }>
    recommended_strategies: Array<{ id: string; name: string; category: string; rationale: string; trade_offs: string }>
    suggested_experiment: {
      operator_code: string | null
      rows: number
      cols: number
      inner_dim: number
      density: number | null
      dtype: string
      atol: number
    } | null
  }
  ai_status: 'completed' | 'skipped' | 'unavailable' | 'malformed'
  ai_summary: string | null
  bottleneck_analysis: string[]
  optimization_recommendations: string[]
  trade_offs: string[]
  uncertainty_note: string | null
  model: string | null
  prompt_version: string | null
  measured: false
  duration_ms: number
}

export interface ExperimentCreateRequest {
  project_id: string
  operator_id: string
  name: string
  language?: string
  rows: number
  cols: number
  inner_dim: number
  density?: number | null
  seed?: number
  dtype?: 'float64'
  atol?: number
  source?: { filename: string; content: string; origin?: 'editor' | 'upload' }
}

export interface StrategyClassification {
  category: string
  name: string
  description: string
  trade_offs: string
  evidence_source: 'ast_verified'
  ast_signals: string[]
  claimed_note: string | null
  claim_matches_ast: boolean | null
}

export interface BatchDiversityReport {
  total_candidates: number
  valid_unique_candidates: number
  exact_duplicates: number
  near_duplicate_pairs: Array<{ candidate_a_id: string; candidate_b_id: string; ast_similarity: number }>
  strategy_coverage: Record<string, number>
  distinct_strategies: number
  mean_pairwise_similarity: number | null
  diversity_score: number
  diagnostics: string[]
}

export interface BenchmarkStability {
  sample_count: number
  median_seconds: number | null
  min_seconds: number | null
  max_seconds: number | null
  iqr_seconds: number | null
  cv: number | null
  rating: 'stable' | 'moderate' | 'noisy' | 'insufficient_samples'
}

export interface CandidateIntelligenceItem {
  candidate_id: string
  strategy: StrategyClassification
  diff_added_lines: number
  diff_removed_lines: number
  verification_status: string
  execution_status: string
  outcome_explanation: string
  speedup: number | null
  rank: number | null
  stability: BenchmarkStability | null
}

export interface BatchIntelligenceReport {
  batch_id: string
  status: string
  diversity: BatchDiversityReport
  candidates: CandidateIntelligenceItem[]
  winner_summary: string
  measured_evidence_only: true
}

export interface HealthResponse {
  status: string
  agnes_configured?: boolean
  rq_async?: boolean
}

export interface SourceArtifactItem {
  id: string
  role: 'baseline' | 'suggestion' | string
  filename: string
  language: string
  content: string
  content_sha256: string
  origin: string
  model_name: string | null
  model_metadata: Record<string, unknown> | null
  created_at: string
}

export interface ExperimentDetail extends ExperimentItem {
  objective: string
  sources: SourceArtifactItem[]
  created_at: string
  updated_at: string
}

export interface ExperimentAnalysisFinding {
  severity: string
  title: string
  evidence: string
  action: string
  measured: boolean
}

export interface ExperimentAnalysisResponse {
  summary: string
  findings: ExperimentAnalysisFinding[]
  model: string
  prompt_version: string
  prompt_tokens: number | null
  completion_tokens: number | null
  duration_ms: number
  retry_count: number
}

export interface SuggestionResponse {
  source_id: string
  content: string
  parent_source_id: string
  model: string
  prompt_version: string
  prompt_tokens: number | null
  completion_tokens: number | null
  duration_ms: number
  retry_count: number
}

export interface ReviewResponse {
  source_id: string
  decision: 'approved' | 'rejected'
  verification_status: string | null
}

export interface RunStatusResponse {
  id: string
  status: 'queued' | 'running' | 'succeeded' | 'failed' | string
  error_code: string | null
  error_message: string | null
  started_at: string | null
  finished_at: string | null
}

export interface RunVerificationResponse {
  id: string
  run_id: string
  oracle: string
  atol: number
  status: 'pass' | 'fail' | 'error' | string
  max_abs_error: number | null
  max_rel_error: number | null
  mean_abs_error: number | null
  execution_status: string | null
  cases: Array<Record<string, unknown>>
  created_at: string
}

export interface RunBenchmarkResponse {
  id: string
  run_id: string
  baseline_kernel_id: string
  candidate_kernel_id: string
  timing_method: string
  memory_method: string
  baseline_sample_seconds: number[]
  candidate_sample_seconds: number[]
  baseline_median_seconds: number
  candidate_median_seconds: number
  baseline_min_seconds: number
  candidate_min_seconds: number
  baseline_peak_tracemalloc_bytes: number
  candidate_peak_tracemalloc_bytes: number
  baseline_peak_rss_bytes: number | null
  candidate_peak_rss_bytes: number | null
  speedup: number | null
  runtime_improvement_percent: number | null
  memory_reduction_percent: number | null
  created_at: string
}

export interface RunResultsResponse {
  run: {
    id: string
    experiment_id: string
    status: string
    error_code: string | null
    error_message: string | null
    config_snapshot: Record<string, unknown>
    execution_environment: Record<string, unknown> | null
    started_at: string | null
    finished_at: string | null
  }
  verification: RunVerificationResponse | null
  benchmark: RunBenchmarkResponse | null
}

export interface HistoryItem {
  experiment_id: string
  name: string
  project_id: string
  project_name: string
  operator_id: string
  operator_name: string
  status: string
  run_id: string | null
  run_status: string | null
  verification_status: string | null
  speedup: number | null
  updated_at: string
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
