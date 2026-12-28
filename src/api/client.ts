// Production requests use the same-origin /api rewrite in vercel.json.
// A stale VITE_API_URL must not bypass that proxy and trigger browser CORS.
const base = import.meta.env.DEV ? (import.meta.env.VITE_API_URL ?? '') : ''

export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export async function request<T>(
  path: string,
  options: { method?: string; token?: string | null; body?: unknown; timeoutMs?: number; signal?: AbortSignal } = {},
): Promise<T> {
  const headers: Record<string, string> = {}
  if (options.token) headers.Authorization = `Bearer ${options.token}`
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  const controller = new AbortController()
  const timeoutMs = options.timeoutMs ?? 90_000
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)
  const onExternalAbort = () => controller.abort()
  if (options.signal) {
    if (options.signal.aborted) controller.abort()
    else options.signal.addEventListener('abort', onExternalAbort, { once: true })
  }
  let response: Response
  try {
    response = await fetch(`${base}${path}`, {
      method: options.method ?? 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    })
  } catch (err) {
    if (err instanceof Error && err.name === 'AbortError') {
      throw new ApiError(504, 'request_timeout', `Request timed out after ${Math.round(timeoutMs / 1000)}s.`)
    }
    throw err
  } finally {
    window.clearTimeout(timer)
    if (options.signal) options.signal.removeEventListener('abort', onExternalAbort)
  }
  if (response.status === 204) return undefined as T
  const text = await response.text()
  let payload: { error?: { code?: string; message?: string } } = {}
  if (text) {
    try {
      payload = JSON.parse(text) as { error?: { code?: string; message?: string } }
    } catch {
      throw new ApiError(response.status, 'malformed_response', text.slice(0, 200))
    }
  }
  if (!response.ok) {
    throw new ApiError(response.status, payload.error?.code ?? 'request_failed', payload.error?.message ?? response.statusText)
  }
  return payload as T
}

export type Project = { id: string; name: string; description: string; status: string; experiment_count: number; last_run_at: string | null }
export type Operator = { id: string; code: string; name: string; category: string; summary: string; tag: string; symbol: string; complexity?: string; executable: boolean; generation_enabled?: boolean; generation_disabled_reason?: string | null }
export type Source = { id: string; role: string; filename: string; content: string; origin: string; model_name: string | null; model_metadata: Record<string, unknown> | null }
export type Experiment = { id: string; project_id: string; operator_id: string; operator_name: string; name: string; status: string; rows: number; cols: number; inner_dim: number; density: number | null; seed: number; atol: number; sources: Source[] }
export type HistoryItem = { experiment_id: string; name: string; project_name: string; operator_name: string; status: string; run_id: string | null; run_status: string | null; verification_status: string | null; speedup: number | null; updated_at: string }
export type ActivityItem = { id: string; title: string; detail: string; created_at: string }
export type OnboardingTourStatus = 'pending' | 'completed' | 'dismissed'
export type Settings = { user_id?: string; email: string; display_name: string; role: string; timezone: 'Asia/Kolkata' | 'UTC' | 'America/Los_Angeles'; default_language: string; default_objective: string; default_atol: number; require_verification: boolean; reduced_motion: boolean; onboarding_tour_status?: OnboardingTourStatus }
export type Finding = { severity: string; title: string; evidence: string; action: string; measured: boolean }
export type Analysis = { summary: string; findings: Finding[]; model: string; prompt_version: string; prompt_tokens: number | null; completion_tokens: number | null; duration_ms: number; retry_count: number }
export type RunSummary = { id: string; experiment_id: string; status: string; error_code: string | null; error_message: string | null; started_at: string | null; finished_at: string | null; created_at: string }
export type UsageSummary = { window: string; total_runs: number; succeeded_runs: number; failed_runs: number; verified_passes: number; cpu_seconds: number; throughput: Array<{ date: string; runs: number }> }
export type RunResults = {
  run: { id: string; status: string; error_message: string | null; execution_environment: Record<string, unknown> | null }
  verification: { status: string; max_abs_error: number | null; max_rel_error: number | null; mean_abs_error: number | null; execution_status: string | null; atol: number; cases: Array<Record<string, unknown>> } | null
  benchmark: {
    baseline_median_seconds: number | null
    candidate_median_seconds: number | null
    baseline_sample_seconds: number[] | null
    candidate_sample_seconds: number[] | null
    baseline_min_seconds: number | null
    candidate_min_seconds: number | null
    speedup: number | null
    runtime_improvement_percent: number | null
    memory_reduction_percent: number | null
    baseline_peak_rss_bytes: number | null
    candidate_peak_rss_bytes: number | null
    baseline_peak_tracemalloc_bytes: number | null
    candidate_peak_tracemalloc_bytes: number | null
    measurement_verified?: boolean | null
    measurement_method?: string | null
    measurement_status?: 'UNVERIFIED' | 'MEASUREMENT_PENDING' | 'MEASUREMENT_VERIFIED' | 'MEASUREMENT_FAILED' | null
    measurement_trust_state?: 'UNVERIFIED' | 'MEASUREMENT_PENDING' | 'MEASUREMENT_VERIFIED' | 'MEASUREMENT_FAILED' | null
    baseline_metadata: {
      schema_version: number
      source_id: string | null
      source_sha256: string | null
      selection_reason: string
      validity_status: 'valid' | 'missing' | 'hash_mismatch'
      source_created_at: string | null
      source_age_seconds: number | null
      expiry_status: 'no_expiry_policy_defined'
      warmup_calls_excluded: number | null
      sample_count: number
      workload_fingerprint: string
      environment_fingerprint: string
      previous_run_comparability: 'comparable' | 'not_comparable' | 'no_previous_run' | 'unknown'
      previous_run_id: string | null
    } | null
    reliability: {
      status: 'stable' | 'noisy' | 'insufficient_data'
      sample_counts: { baseline: number | null; candidate: number | null }
      raw_sample_counts: { baseline: number | null; candidate: number | null }
      finite_sample_counts: { baseline: number | null; candidate: number | null }
      invalid_sample_counts: { baseline: number | null; candidate: number | null }
      raw_samples_status: 'populated' | 'partial' | 'empty' | 'missing'
      sample_validity_status: 'valid' | 'invalid' | 'empty' | 'missing'
      minimum_samples_required: number
      baseline_coefficient_of_variation: number | null
      candidate_coefficient_of_variation: number | null
      coefficient_of_variation_threshold: number
      outlier_method: 'modified_z_score_mad'
      outlier_threshold: number
      baseline_outlier_count: number | null
      candidate_outlier_count: number | null
      high_load_per_cpu_threshold: number
      host_load_per_effective_cpu: number | null
      host_available_memory_ratio: number | null
      observed_signals: string[]
      comparison_status: string
      raw_samples_retained: boolean
    } | null
  } | null
}
export type ScalingSweepPoint = {
  size: number
  execution_status: string
  verification_status: string
  max_abs_error: number | null
  baseline_median_seconds: number | null
  candidate_median_seconds: number | null
  baseline_peak_tracemalloc_bytes: number | null
  candidate_peak_tracemalloc_bytes: number | null
  speedup: number | null
  runtime_improvement_percent: number | null
}
export type ScalingSweepResponse = {
  experiment_id: string
  operator_code: string
  atol: number
  points: ScalingSweepPoint[]
}
export type CompareRunSide = {
  run_id: string
  execution_status: string
  verification_status: string | null
  successful_optimization: boolean
  speedup: number | null
  candidate_median_seconds: number | null
  max_abs_error: number | null
}
export type CompareRunsResponse = {
  left: CompareRunSide
  right: CompareRunSide
}
export type CandidateEvaluation = {
  execution_status: string
  verification_status: string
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
  baseline_sample_seconds: number[] | null
  candidate_sample_seconds: number[] | null
  baseline_peak_tracemalloc_bytes: number | null
  candidate_peak_tracemalloc_bytes: number | null
  speedup: number | null
  runtime_improvement_percent: number | null
  rank: number | null
  execution_environment: Record<string, unknown> | null
  measurement_verified?: boolean | null
  measurement_method?: string | null
  measurement_status?: 'UNVERIFIED' | 'MEASUREMENT_PENDING' | 'MEASUREMENT_VERIFIED' | 'MEASUREMENT_FAILED' | null
  measurement_trust_state?: 'UNVERIFIED' | 'MEASUREMENT_PENDING' | 'MEASUREMENT_VERIFIED' | 'MEASUREMENT_FAILED' | null
}
export type CandidateSummary = {
  candidate_id: string
  batch_id: string
  experiment_id: string
  content_sha256: string
  normalized_sha256: string | null
  is_duplicate: boolean
  duplicate_of_candidate_id: string | null
  generation_status: string
  validation_status: string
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
export type CandidateDetail = CandidateSummary & {
  source_code: string
  cases: Array<Record<string, unknown>> | null
}
export type CandidateBatch = {
  batch_id: string
  experiment_id: string
  operator_code: string
  function_name: string
  prompt_version: string
  model_name: string
  status: string
  requested_candidates: number
  generated_candidates: number
  unique_candidates: number
  failed_candidates: number
  fallback_used: boolean
  fallback_reason: string | null
  sampling_configuration: Record<string, unknown>
  has_valid_winner: boolean
  winner_candidate_id: string | null
  no_winner_reason: string | null
  error_code: string | null
  error_message: string | null
  rq_job_id: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
  candidates: CandidateSummary[]
  token_usage: BatchTokenUsage
}
export type ProviderRequestUsage = {
  request_index: number
  provider_name: string
  model_name: string
  response_id: string | null
  candidate_ids: string[]
  request_status: 'succeeded' | 'failed'
  usage_status: 'reported' | 'partial' | 'usage_unavailable'
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  cached_tokens: number | null
  retry_count: number | null
  error_code: string | null
}
export type CandidateTokenUsage = {
  candidate_id: string
  request_index: number
  usage_status: 'reported' | 'partial' | 'usage_unavailable' | 'shared_request'
  aggregation_scope: 'candidate_request' | 'shared_provider_request'
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  cached_tokens: number | null
}
export type BatchTokenUsage = {
  usage_status: 'pending' | 'reported' | 'partial' | 'usage_unavailable'
  request_count: number
  failed_request_count: number
  missing_usage_requests: number
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  cached_tokens: number | null
  total_tokens_source: 'provider_reported' | null
  requests: ProviderRequestUsage[]
  candidate_usage: CandidateTokenUsage[]
}
export type CandidateBatchRequest = {
  source_code: string
  function_name: string
  language?: 'Python'
  instructions?: string
  top_p?: number
  temperature?: number
  max_tokens?: number
  num_candidates?: 5
}

export const api = {
  health: () =>
    request<{
      status: string
      agnes_configured?: boolean
      rq_async?: boolean
      sandbox_backend?: string
      sandbox_os_isolation_policy?: string
      sandbox_bwrap_available?: boolean
      sandbox_isolation_verified?: boolean
    }>('/api/v1/health'),
  register: (body: { email: string; password: string; display_name: string }) => request<{ access_token: string; user: { id?: string; display_name: string; email: string } }>('/api/v1/auth/register', { method: 'POST', body }),
  login: (body: { email: string; password: string }) => request<{ access_token: string; user: { id?: string; display_name: string; email: string } }>('/api/v1/auth/login', { method: 'POST', body }),
  me: (token: string) => request<{ id?: string; display_name: string; email: string; workspace_id: string }>('/api/v1/auth/me', { token }),
  changePassword: (token: string, current_password: string, new_password: string) => request<{ status: string }>('/api/v1/auth/password', { method: 'PATCH', token, body: { current_password, new_password } }),
  operators: () => request<{ items: Operator[] }>('/api/v1/operators?limit=100'),
  projects: (token: string) => request<{ items: Project[] }>('/api/v1/projects?limit=100', { token }),
  createProject: (token: string, name: string, description: string) => request<Project>('/api/v1/projects', { method: 'POST', token, body: { name, description } }),
  updateProject: (token: string, projectId: string, body: { name?: string; description?: string; status?: 'active' | 'archived' }) => request<Project>(`/api/v1/projects/${projectId}`, { method: 'PATCH', token, body }),
  deleteProject: (token: string, projectId: string) => request<void>(`/api/v1/projects/${projectId}`, { method: 'DELETE', token }),
  experiments: (token: string, projectId?: string) => request<{ items: Experiment[] }>(`/api/v1/experiments?limit=100${projectId ? `&project_id=${encodeURIComponent(projectId)}` : ''}`, { token }),
  createExperiment: (token: string, body: Record<string, unknown>) => request<Experiment>('/api/v1/experiments', { method: 'POST', token, body }),
  updateExperiment: (token: string, experimentId: string, body: Record<string, unknown>) => request<Experiment>(`/api/v1/experiments/${experimentId}`, { method: 'PATCH', token, body }),
  deleteExperiment: (token: string, experimentId: string) => request<void>(`/api/v1/experiments/${experimentId}`, { method: 'DELETE', token }),
  updateBaselineSource: (token: string, experimentId: string, filename: string, content: string, origin: 'upload' | 'editor' = 'editor') => request<Experiment>(`/api/v1/experiments/${experimentId}/source`, { method: 'PUT', token, body: { filename, content, origin } }),
  saveCandidate: (token: string, experimentId: string, content: string) => request<Experiment>(`/api/v1/experiments/${experimentId}/candidate`, { method: 'POST', token, body: { filename: 'candidate.py', content, origin: 'editor' } }),
  experiment: (token: string, experimentId: string) => request<Experiment>(`/api/v1/experiments/${experimentId}`, { token }),
  analyze: (token: string, experimentId: string) => request<Analysis>(`/api/v1/experiments/${experimentId}/analysis`, { method: 'POST', token }),
  suggest: (token: string, experimentId: string) => request<{ source_id: string; content: string }>(`/api/v1/experiments/${experimentId}/suggestions`, { method: 'POST', token }),
  review: (token: string, sourceId: string, decision: 'approved' | 'rejected') => request<{ decision: string }>(`/api/v1/sources/${sourceId}/review`, { method: 'POST', token, body: { decision, note: '' } }),
  reviewStatus: (token: string, sourceId: string) =>
    request<{
      source_id: string
      decision: 'pending' | 'approved' | 'rejected' | 'stale'
      approval_valid: boolean
      invalidation_reason: string | null
      approved_by_user_id?: string | null
      approved_at?: string | null
    }>(`/api/v1/sources/${sourceId}/review`, { token }),
  generateCandidates: (token: string, experimentId: string, body: CandidateBatchRequest) =>
    request<CandidateBatch>(`/api/v1/experiments/${experimentId}/candidates/generate`, { method: 'POST', token, body }),
  candidateBatch: (token: string, batchId: string) =>
    request<CandidateBatch>(`/api/v1/candidates/batches/${batchId}`, { token }),
  candidateBatchIntelligence: (token: string, batchId: string) =>
    request<Record<string, unknown>>(`/api/v1/candidates/batches/${batchId}/intelligence`, { token }),
  candidateDetail: (token: string, candidateId: string) =>
    request<CandidateDetail>(`/api/v1/candidates/${candidateId}`, { token }),
  createRun: (token: string, experimentId: string) => request<{ id: string; status: string }>('/api/v1/runs', { method: 'POST', token, body: { experiment_id: experimentId } }),
  experimentRuns: (token: string, experimentId: string) => request<{ items: RunSummary[] }>(`/api/v1/experiments/${experimentId}/runs?limit=20`, { token }),
  rerun: (token: string, runId: string) => request<{ id: string; status: string }>(`/api/v1/runs/${runId}/rerun`, { method: 'POST', token }),
  cancelRun: (token: string, runId: string) => request<RunSummary>(`/api/v1/runs/${runId}/cancel`, { method: 'POST', token }),
  runStatus: (token: string, runId: string) => request<{ status: string }>(`/api/v1/runs/${runId}/status`, { token }),
  runResults: (token: string, runId: string) => request<RunResults>(`/api/v1/runs/${runId}/results`, { token }),
  runScalingSweep: (token: string, experimentId: string, sizes: number[] = [64, 128, 256, 512]) => request<ScalingSweepResponse>(`/api/v1/experiments/${experimentId}/scaling-sweep`, { method: 'POST', token, body: { sizes } }),
  compareRuns: (token: string, leftRunId: string, rightRunId: string) => request<CompareRunsResponse>(`/api/v1/benchmarks/compare?left=${encodeURIComponent(leftRunId)}&right=${encodeURIComponent(rightRunId)}`, { token }),
  history: (token: string) => request<{ items: HistoryItem[] }>('/api/v1/history?limit=100', { token }),
  usage: (token: string, window: '7d' | '30d' | '90d' = '7d') => request<UsageSummary>(`/api/v1/usage?window=${window}`, { token }),
  activity: (token: string) => request<{ items: ActivityItem[] }>('/api/v1/activity?limit=20', { token }),
  settings: (token: string) => request<Settings>('/api/v1/settings', { token }),
  saveSettings: (token: string, body: Partial<Settings>) => request<Settings>('/api/v1/settings', { method: 'PATCH', token, body }),
  historyCsv: async (token: string, params?: { q?: string; status?: string }) => {
    const query = new URLSearchParams()
    if (params?.q) query.set('q', params.q)
    if (params?.status) query.set('status', params.status)
    const suffix = query.toString() ? `?${query.toString()}` : ''
    const response = await fetch(`${base}/api/v1/history.csv${suffix}`, { headers: { Authorization: `Bearer ${token}` } })
    if (!response.ok) throw new ApiError(response.status, 'export_failed', 'History export failed.')
    return response.text()
  },
}
