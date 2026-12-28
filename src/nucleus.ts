export type NucleusOperatorCode =
  | 'sparse-gemm'
  | 'blocked-gemm'
  | 'dot-product'
  | 'layer-normalization'
  | 'tree-reduction'
  | 'prefix-scan'
  | 'fir-convolution'
  | 'finite-difference'

export type NucleusFunctionName =
  | 'sparse_gemm'
  | 'dense_gemm'
  | 'dot_product'
  | 'layer_norm'
  | 'tree_reduction'
  | 'prefix_scan'
  | 'fir_convolution'
  | 'finite_difference'

export const NUCLEUS_SUPPORTED_OPERATORS: Record<
  NucleusOperatorCode,
  { entryPoint: NucleusFunctionName; label: string }
> = {
  'sparse-gemm': { entryPoint: 'sparse_gemm', label: 'Sparse GEMM' },
  'blocked-gemm': { entryPoint: 'dense_gemm', label: 'Blocked GEMM' },
  'dot-product': { entryPoint: 'dot_product', label: 'Dot product' },
  'layer-normalization': { entryPoint: 'layer_norm', label: 'Layer normalization' },
  'tree-reduction': { entryPoint: 'tree_reduction', label: 'Tree reduction' },
  'prefix-scan': { entryPoint: 'prefix_scan', label: 'Prefix scan' },
  'fir-convolution': { entryPoint: 'fir_convolution', label: 'FIR convolution' },
  'finite-difference': { entryPoint: 'finite_difference', label: 'Finite difference' },
}

export const NUCLEUS_DEFAULTS = {
  top_p: 0.9,
  temperature: 0.7,
  max_tokens: 4096,
  num_candidates: 5 as const,
}

export function getNucleusOperatorSpec(
  code: string | null | undefined,
): { code: NucleusOperatorCode; entryPoint: NucleusFunctionName; label: string } | null {
  if (!code || !(code in NUCLEUS_SUPPORTED_OPERATORS)) return null
  const typed = code as NucleusOperatorCode
  return { code: typed, ...NUCLEUS_SUPPORTED_OPERATORS[typed] }
}

export function isActiveBatchStatus(status: string | null | undefined): boolean {
  return status === 'queued' || status === 'generating' || status === 'verifying'
}

export interface BatchCandidateLike {
  candidate_id: string
  generation_status: string
  validation_status: string
  is_duplicate: boolean
  evaluation?: {
    execution_status: string
    verification_status: string
    speedup: number | null
    rank: number | null
    measurement_verified?: boolean | null
    measurement_status?: string | null
    measurement_trust_state?: string | null
  } | null
}

export interface BatchLike {
  batch_id: string
  status: string
  requested_candidates: number
  generated_candidates: number
  unique_candidates: number
  failed_candidates: number
  candidates: BatchCandidateLike[]
}

export function isCandidateVerified(candidate: BatchCandidateLike): boolean {
  return (
    candidate.evaluation?.execution_status === 'succeeded' &&
    candidate.evaluation?.verification_status === 'pass'
  )
}

export function verifiedSpeedup(candidate: BatchCandidateLike): number | null {
  if (!isCandidateVerified(candidate)) return null
  if (candidate.evaluation?.measurement_verified === false) return null
  const canonical = candidate.evaluation?.measurement_status
  const legacy = candidate.evaluation?.measurement_trust_state
  if (canonical != null && legacy != null && canonical !== legacy) return null
  const trustState = canonical ?? legacy
  if (typeof trustState === 'string' && trustState !== 'MEASUREMENT_VERIFIED') return null
  const s = candidate.evaluation?.speedup
  return typeof s === 'number' && Number.isFinite(s) && s > 0 ? s : null
}

export interface BatchOutcomeSummary {
  kind: 'active' | 'empty' | 'failed' | 'partial' | 'succeeded'
  headline: string
  passedCount: number
  failedEvalCount: number
  failedGenCount: number
  duplicateCount: number
  invalidCount: number
}

export function summarizeBatchOutcome(batch: BatchLike): BatchOutcomeSummary {
  const passedCount = batch.candidates.filter(isCandidateVerified).length
  const failedEvalCount = batch.candidates.filter(
    c =>
      c.evaluation &&
      !isCandidateVerified(c) &&
      c.evaluation.execution_status !== 'skipped',
  ).length
  const failedGenCount = batch.candidates.filter(c => c.generation_status === 'failed').length
  const duplicateCount = batch.candidates.filter(c => c.is_duplicate).length
  const invalidCount = batch.candidates.filter(
    c => c.generation_status === 'succeeded' && c.validation_status !== 'valid',
  ).length

  if (isActiveBatchStatus(batch.status)) {
    return {
      kind: 'active',
      headline: `Batch ${batch.status} — polling backend for ${batch.requested_candidates} candidates…`,
      passedCount,
      failedEvalCount,
      failedGenCount,
      duplicateCount,
      invalidCount,
    }
  }
  if (batch.candidates.length === 0) {
    return {
      kind: 'empty',
      headline: 'Batch completed with no candidate records returned.',
      passedCount,
      failedEvalCount,
      failedGenCount,
      duplicateCount,
      invalidCount,
    }
  }
  if (batch.status === 'failed') {
    return {
      kind: 'failed',
      headline: `Batch failed — ${failedGenCount} generation failure(s), ${passedCount} verified.`,
      passedCount,
      failedEvalCount,
      failedGenCount,
      duplicateCount,
      invalidCount,
    }
  }
  if (batch.status === 'partial' || failedGenCount > 0 || failedEvalCount > 0) {
    return {
      kind: 'partial',
      headline: `Partial batch — ${batch.generated_candidates}/${batch.requested_candidates} generated, ${passedCount} verified, ${failedGenCount + failedEvalCount} failed.`,
      passedCount,
      failedEvalCount,
      failedGenCount,
      duplicateCount,
      invalidCount,
    }
  }
  return {
    kind: 'succeeded',
    headline: `Batch completed — ${batch.generated_candidates}/${batch.requested_candidates} generated, ${batch.unique_candidates} unique, ${passedCount} verified.`,
    passedCount,
    failedEvalCount,
    failedGenCount,
    duplicateCount,
    invalidCount,
  }
}

export function isValidBatchResponse(value: unknown): value is BatchLike {
  if (!value || typeof value !== 'object') return false
  const obj = value as Record<string, unknown>
  return (
    typeof obj.batch_id === 'string' &&
    typeof obj.status === 'string' &&
    typeof obj.requested_candidates === 'number' &&
    Array.isArray(obj.candidates)
  )
}

export function formatBatchError(err: unknown): string {
  if (err && typeof err === 'object') {
    const code = (err as { code?: unknown }).code
    const status = (err as { status?: unknown }).status
    const message = (err as { message?: unknown }).message
    if (code === 'batch_in_progress' || status === 409) {
      return 'A Nucleus Sampling batch is already running for this experiment. Wait for it to finish or refresh.'
    }
    if (code === 'unsupported_operator') {
      return typeof message === 'string' && message
        ? message
        : 'This operator is not enabled for Nucleus Sampling batch generation.'
    }
    if (code === 'rate_limited' || status === 429) {
      return 'Generation rate limit reached. Please wait a moment and retry.'
    }
    if (code === 'agnes_unconfigured') {
      return 'AGNES_API_KEY is not configured on the backend server.'
    }
    if (code === 'feature_disabled') {
      return 'Nucleus Sampling batch generation is disabled on this server.'
    }
    if (code === 'queue_unavailable') {
      return 'Background worker queue (Redis) is currently unavailable.'
    }
    if (typeof message === 'string' && message.trim()) {
      return message
    }
  }
  return 'Could not complete Nucleus Sampling batch generation.'
}
