import * as crypto from 'node:crypto'
import type {
  ExperimentAnalysisResponse,
  ExperimentDetail,
  HealthResponse,
  HistoryItem,
  OperatorItem,
  ProjectItem,
  RunResultsResponse,
} from './types'

export interface SelectionContext {
  uri: string
  filename: string
  functionName?: string
  range: {
    startLine: number
    startCharacter: number
    endLine: number
    endCharacter: number
  }
  documentVersion: number
  originalCode: string
  isFullDocument: boolean
}

export interface WorkloadConfig {
  projectId: string
  name: string
  operatorCode: string
  rows: number
  cols: number
  inner_dim: number
  density: number | null
  seed: number
  atol: number
}

export type ApprovalState = 'none' | 'awaiting' | 'approved' | 'rejected'

export type ExecutionLifecycle =
  | 'idle'
  | 'awaiting_approval'
  | 'queued'
  | 'executing'
  | 'completed'
  | 'failed'
  | 'timed_out'

export type BenchmarkClassification =
  | 'Verified and faster'
  | 'Verified but slower'
  | 'Verified with no meaningful improvement'
  | 'Verification failed'
  | 'Execution failed'
  | 'Benchmark unavailable'

export interface WorkbenchState {
  apiUrl: string
  connected: boolean
  health: HealthResponse | null
  connectionError: string | null
  userEmail: string | undefined
  operators: OperatorItem[]
  projects: ProjectItem[]
  history: HistoryItem[]
  selection: SelectionContext | null
  workload: WorkloadConfig
  experiment: ExperimentDetail | null
  analysis: ExperimentAnalysisResponse | null
  analysisStatus: 'idle' | 'loading' | 'succeeded' | 'failed'
  analysisError: string | null
  candidateSourceId: string | null
  candidateCode: string
  candidateModifiedSinceApproval: boolean
  approvalState: ApprovalState
  executionLifecycle: ExecutionLifecycle
  activeRunId: string | null
  runResults: RunResultsResponse | null
  verifiedCandidateSha256: string | null
  verifiedExperimentId: string | null
  lastError: string | null
}

export function sha256Hex(value: string): string {
  return crypto.createHash('sha256').update(value, 'utf8').digest('hex')
}

export function createInitialWorkbenchState(apiUrl: string): WorkbenchState {
  return {
    apiUrl,
    connected: false,
    health: null,
    connectionError: null,
    userEmail: undefined,
    operators: [],
    projects: [],
    history: [],
    selection: null,
    workload: {
      projectId: '',
      name: 'Sparse GEMM optimization',
      operatorCode: 'sparse-gemm',
      rows: 64,
      cols: 64,
      inner_dim: 64,
      density: 0.25,
      seed: 1,
      atol: 1e-6,
    },
    experiment: null,
    analysis: null,
    analysisStatus: 'idle',
    analysisError: null,
    candidateSourceId: null,
    candidateCode: '',
    candidateModifiedSinceApproval: false,
    approvalState: 'none',
    executionLifecycle: 'idle',
    activeRunId: null,
    runResults: null,
    verifiedCandidateSha256: null,
    verifiedExperimentId: null,
    lastError: null,
  }
}

export function validateWorkload(config: WorkloadConfig, operators: OperatorItem[]): string[] {
  const errors: string[] = []
  if (!config.name.trim()) {
    errors.push('Experiment name is required.')
  }
  const op = operators.find(o => o.code === config.operatorCode)
  if (operators.length > 0 && !op) {
    errors.push(`Unknown operator "${config.operatorCode}".`)
  }
  for (const [label, value] of [
    ['Rows', config.rows],
    ['Columns', config.cols],
    ['Inner dimension', config.inner_dim],
  ] as const) {
    if (!Number.isInteger(value) || value < 1 || value > 512) {
      errors.push(`${label} must be an integer between 1 and 512.`)
    }
  }
  if (config.operatorCode === 'sparse-gemm') {
    if (config.density === null || !Number.isFinite(config.density) || config.density <= 0 || config.density > 1) {
      errors.push('Density for Sparse GEMM must be in (0, 1].')
    }
  } else if (config.density !== null && (!Number.isFinite(config.density) || config.density <= 0 || config.density > 1)) {
    errors.push('Density must be in (0, 1] when provided.')
  }
  if (!Number.isInteger(config.seed) || config.seed < 0 || config.seed > 2_147_483_647) {
    errors.push('Random seed must be an integer between 0 and 2147483647.')
  }
  if (!Number.isFinite(config.atol) || config.atol <= 0 || config.atol > 1) {
    errors.push('Absolute tolerance (atol) must be finite and in (0, 1].')
  }
  return errors
}

export function invalidateOnWorkloadEdit(state: WorkbenchState, nextWorkload: WorkloadConfig): WorkbenchState {
  const changed =
    nextWorkload.operatorCode !== state.workload.operatorCode ||
    nextWorkload.rows !== state.workload.rows ||
    nextWorkload.cols !== state.workload.cols ||
    nextWorkload.inner_dim !== state.workload.inner_dim ||
    nextWorkload.density !== state.workload.density ||
    nextWorkload.seed !== state.workload.seed ||
    nextWorkload.atol !== state.workload.atol
  if (!changed) {
    return { ...state, workload: nextWorkload }
  }
  return {
    ...state,
    workload: nextWorkload,
    runResults: null,
    verifiedCandidateSha256: null,
    verifiedExperimentId: null,
    executionLifecycle: state.approvalState === 'approved' ? 'idle' : 'awaiting_approval',
  }
}

export function invalidateOnCandidateEdit(state: WorkbenchState, newCandidateCode: string): WorkbenchState {
  if (newCandidateCode === state.candidateCode) {
    return state
  }
  const wasApprovedOrVerified =
    state.approvalState === 'approved' ||
    state.verifiedCandidateSha256 !== null ||
    state.runResults !== null
  return {
    ...state,
    candidateCode: newCandidateCode,
    candidateModifiedSinceApproval: wasApprovedOrVerified ? true : state.candidateModifiedSinceApproval,
    approvalState: newCandidateCode.trim() ? 'awaiting' : 'none',
    executionLifecycle: newCandidateCode.trim() ? 'awaiting_approval' : 'idle',
    runResults: null,
    verifiedCandidateSha256: null,
    verifiedExperimentId: null,
  }
}

export function classifyBenchmarkOutcome(results: RunResultsResponse | null): BenchmarkClassification {
  if (!results) return 'Benchmark unavailable'
  if (results.run.status === 'failed') return 'Execution failed'
  const ver = results.verification
  if (!ver || ver.status !== 'pass') return 'Verification failed'
  const bench = results.benchmark
  if (!bench || bench.speedup === null || !Number.isFinite(bench.speedup)) {
    return 'Benchmark unavailable'
  }
  if (bench.speedup >= 1.05) return 'Verified and faster'
  if (bench.speedup <= 0.95) return 'Verified but slower'
  return 'Verified with no meaningful improvement'
}

export function mapExecutionLifecycle(
  results: RunResultsResponse | null,
  approvalState: ApprovalState,
): ExecutionLifecycle {
  if (!results) {
    return approvalState === 'awaiting' ? 'awaiting_approval' : 'idle'
  }
  const status = results.run.status
  if (status === 'queued') return 'queued'
  if (status === 'running') return 'executing'
  if (status === 'failed') {
    const code = (results.run.error_code ?? '').toLowerCase()
    const msg = (results.run.error_message ?? '').toLowerCase()
    if (code.includes('timeout') || msg.includes('timed out') || msg.includes('time budget')) {
      return 'timed_out'
    }
    return 'failed'
  }
  if (status === 'succeeded') return 'completed'
  return 'idle'
}

export function canApplyVerifiedOptimization(
  state: WorkbenchState,
  currentDocUri: string,
  currentDocVersion: number,
): { ok: true } | { ok: false; reason: string } {
  if (!state.selection) {
    return { ok: false, reason: 'No source selection captured. Run "AGNES: Analyze Selected Code" first.' }
  }
  if (state.selection.uri !== currentDocUri) {
    return { ok: false, reason: 'Active editor does not match the original file where code was captured.' }
  }
  if (state.selection.documentVersion !== currentDocVersion) {
    return {
      ok: false,
      reason: 'The original document has changed since code was captured. Re-analyze and re-verify before applying.',
    }
  }
  if (state.approvalState !== 'approved' || state.candidateModifiedSinceApproval) {
    return { ok: false, reason: 'Candidate must be explicitly approved without subsequent edits.' }
  }
  if (!state.runResults || state.runResults.run.status !== 'succeeded') {
    return { ok: false, reason: 'Candidate execution has not succeeded.' }
  }
  if (!state.runResults.verification || state.runResults.verification.status !== 'pass') {
    return { ok: false, reason: 'Numerical verification did not pass. Speedup and apply are blocked.' }
  }
  if (!state.experiment || state.verifiedExperimentId !== state.experiment.id) {
    return { ok: false, reason: 'Verification record does not match the active experiment.' }
  }
  if (
    state.workload.operatorCode !== state.experiment.operator_code ||
    state.workload.rows !== state.experiment.rows ||
    state.workload.cols !== state.experiment.cols ||
    state.workload.inner_dim !== state.experiment.inner_dim ||
    state.workload.density !== state.experiment.density ||
    state.workload.seed !== state.experiment.seed ||
    state.workload.atol !== state.experiment.atol
  ) {
    return { ok: false, reason: 'Workload configuration changed after verification. Update and re-verify first.' }
  }
  if (!state.candidateCode.trim() || sha256Hex(state.candidateCode) !== state.verifiedCandidateSha256) {
    return { ok: false, reason: 'Candidate code does not match the verified candidate hash. Re-verify first.' }
  }
  return { ok: true }
}

export type WorkflowStage = 'analyze' | 'experiment' | 'optimize' | 'results'

export function computeActiveStage(state: WorkbenchState): WorkflowStage {
  if (state.runResults || state.executionLifecycle === 'queued' || state.executionLifecycle === 'executing') {
    return 'results'
  }
  if (state.candidateCode.trim().length > 0 || state.candidateSourceId !== null) {
    return 'optimize'
  }
  if (state.analysis !== null || state.experiment !== null) {
    return 'experiment'
  }
  return 'analyze'
}

export function formatExperimentReportMarkdown(state: WorkbenchState): string {
  const exp = state.experiment
  const res = state.runResults
  const ver = res?.verification
  const bench = res?.benchmark
  const env = res?.run.execution_environment ?? {}
  const verifiedPass = ver?.status === 'pass' && res?.run.status === 'succeeded'
  const benchClass = classifyBenchmarkOutcome(res)

  const lines: string[] = [
    '# AGNES OperatorLab — Experiment Report',
    '',
    `- **Experiment ID:** ${exp?.id ?? '—'}`,
    `- **Name:** ${exp?.name ?? state.workload.name}`,
    `- **Operator:** ${exp?.operator_code ?? state.workload.operatorCode}`,
    `- **Dimensions (m×n×k):** ${exp?.rows ?? state.workload.rows}×${exp?.cols ?? state.workload.cols}×${exp?.inner_dim ?? state.workload.inner_dim}`,
    `- **Density:** ${exp?.density ?? state.workload.density ?? '—'}`,
    `- **Seed:** ${exp?.seed ?? state.workload.seed}`,
    `- **Tolerance (atol):** ${ver?.atol ?? exp?.atol ?? state.workload.atol}`,
    `- **Timestamp:** ${res?.run.finished_at ?? exp?.updated_at ?? new Date().toISOString()}`,
    '',
    '## Numerical Verification',
    `- **Status:** ${ver?.status?.toUpperCase() ?? 'NOT RUN'}`,
    `- **Maximum Absolute Error:** ${ver?.max_abs_error ?? '—'}`,
    `- **Oracle:** ${ver?.oracle ?? '—'}`,
    '',
    '## Benchmark Measurements',
    `- **Outcome:** ${benchClass}`,
    `- **Baseline Median:** ${bench ? `${(bench.baseline_median_seconds * 1000).toFixed(3)} ms` : '—'}`,
    `- **Candidate Median:** ${bench ? `${(bench.candidate_median_seconds * 1000).toFixed(3)} ms` : '—'}`,
    `- **Verified Speedup:** ${verifiedPass && bench?.speedup != null ? `${bench.speedup.toFixed(3)}×` : '— (withheld unless verified)'}`,
    `- **Baseline Peak Memory:** ${bench ? `${bench.baseline_peak_tracemalloc_bytes} B` : '—'}`,
    `- **Candidate Peak Memory:** ${bench ? `${bench.candidate_peak_tracemalloc_bytes} B` : '—'}`,
    `- **Repetitions:** ${bench ? bench.candidate_sample_seconds.length : '—'}`,
    `- **Environment:** Python ${String(env.python ?? '—')}, NumPy ${String(env.numpy ?? '—')}, SciPy ${String(env.scipy ?? '—')}, Sandbox ${String(env.sandbox ?? '—')}`,
    '',
    '## Source Hashes',
    `- **Original SHA-256:** ${state.selection ? sha256Hex(state.selection.originalCode) : '—'}`,
    `- **Candidate SHA-256:** ${state.candidateCode.trim() ? sha256Hex(state.candidateCode) : '—'}`,
  ]
  return lines.join('\n')
}
