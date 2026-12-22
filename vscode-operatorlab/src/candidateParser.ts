import type { CandidateBatchResponse, CandidateSummary } from './types'

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export function isVerifiedPass(candidate: CandidateSummary): boolean {
  const ev = candidate.evaluation
  return Boolean(ev && ev.execution_status === 'succeeded' && ev.verification_status === 'pass')
}

export function formatSpeedup(candidate: CandidateSummary): string {
  if (!isVerifiedPass(candidate) || candidate.evaluation?.speedup == null) {
    return '—'
  }
  return `${Number(candidate.evaluation.speedup).toFixed(3)}×`
}

export function formatRuntimeMs(seconds: number | null | undefined, verified: boolean): string {
  if (!verified || seconds == null || !Number.isFinite(seconds)) {
    return '—'
  }
  return `${(seconds * 1000).toFixed(3)} ms`
}

export interface CandidateStatusLabels {
  generation: string
  validation: string
  verification: string
  benchmark: string
  rank: string
}

export function classifyCandidateStatus(candidate: CandidateSummary): CandidateStatusLabels {
  const generation = candidate.generation_status === 'succeeded' ? 'Generated' : 'Generation Failed'

  const validation = candidate.is_duplicate
    ? 'Duplicate'
    : candidate.validation_status === 'valid'
      ? 'Syntax Valid'
      : candidate.validation_status === 'invalid_syntax'
        ? 'Syntax Invalid'
        : candidate.validation_status === 'invalid_signature'
          ? 'Signature Invalid'
          : candidate.validation_status === 'empty'
            ? 'Empty'
            : candidate.validation_status === 'malformed'
              ? 'Malformed'
              : 'Not Validated'

  const ev = candidate.evaluation
  const verification = !ev
    ? 'Verification Pending'
    : ev.verification_status === 'pass'
      ? 'Verification Passed'
      : ev.verification_status === 'fail'
        ? 'Verification Failed'
        : ev.verification_status === 'error'
          ? 'Verification Error'
          : 'Verification Not Run'

  const benchmark =
    isVerifiedPass(candidate) && ev?.candidate_median_seconds != null
      ? 'Benchmark Completed'
      : 'Benchmark Unavailable'

  const rank =
    isVerifiedPass(candidate) && ev?.rank != null ? `#${ev.rank}` : '—'

  return { generation, validation, verification, benchmark, rank }
}

export function validateBatchResponse(raw: unknown): CandidateBatchResponse {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Invalid candidate batch response from backend.')
  }
  const obj = raw as Record<string, unknown>
  if (typeof obj.batch_id !== 'string' || typeof obj.status !== 'string' || !Array.isArray(obj.candidates)) {
    throw new Error('Candidate batch response is missing required fields (batch_id, status, candidates).')
  }
  return raw as CandidateBatchResponse
}
