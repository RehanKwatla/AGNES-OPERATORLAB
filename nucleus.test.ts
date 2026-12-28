import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  formatBatchError,
  getNucleusOperatorSpec,
  isActiveBatchStatus,
  isCandidateVerified,
  isValidBatchResponse,
  summarizeBatchOutcome,
  verifiedSpeedup,
  type BatchCandidateLike,
  type BatchLike,
} from './src/nucleus.ts'

function cand(id: string, overrides: Partial<BatchCandidateLike> = {}): BatchCandidateLike {
  return {
    candidate_id: id,
    generation_status: 'succeeded',
    validation_status: 'valid',
    is_duplicate: false,
    evaluation: {
      execution_status: 'succeeded',
      verification_status: 'pass',
      speedup: 42.5,
      rank: 1,
    },
    ...overrides,
  }
}

describe('W-01 Nucleus Sampling frontend logic', () => {
  it('supports exactly the 8 backend-enabled operators and rejects radix-4-fft', () => {
    for (const op of [
      'sparse-gemm',
      'blocked-gemm',
      'dot-product',
      'layer-normalization',
      'tree-reduction',
      'prefix-scan',
      'fir-convolution',
      'finite-difference',
    ]) {
      assert.ok(getNucleusOperatorSpec(op), `expected ${op} to be supported`)
    }
    assert.equal(getNucleusOperatorSpec('radix-4-fft'), null)
    assert.equal(getNucleusOperatorSpec('unknown-op'), null)
  })

  it('summarizes a successful 5-candidate batch accurately', () => {
    const batch: BatchLike = {
      batch_id: 'b1',
      status: 'succeeded',
      requested_candidates: 5,
      generated_candidates: 5,
      unique_candidates: 5,
      failed_candidates: 0,
      candidates: [cand('c1'), cand('c2'), cand('c3'), cand('c4'), cand('c5')],
    }
    const summary = summarizeBatchOutcome(batch)
    assert.equal(summary.kind, 'succeeded')
    assert.equal(summary.passedCount, 5)
    assert.equal(summary.failedGenCount, 0)
  })

  it('handles partial batch completion and failed candidates (MSG-002)', () => {
    const batch: BatchLike = {
      batch_id: 'b2',
      status: 'partial',
      requested_candidates: 5,
      generated_candidates: 3,
      unique_candidates: 2,
      failed_candidates: 2,
      candidates: [
        cand('c1'),
        cand('c2', { generation_status: 'failed', validation_status: 'malformed', evaluation: null }),
        cand('c3', { is_duplicate: true, evaluation: { execution_status: 'skipped', verification_status: 'not_run', speedup: null, rank: null } }),
        cand('c4', { evaluation: { execution_status: 'succeeded', verification_status: 'fail', speedup: 999.0, rank: null } }),
        cand('c5', { generation_status: 'failed', validation_status: 'not_validated', evaluation: null }),
      ],
    }
    const summary = summarizeBatchOutcome(batch)
    assert.equal(summary.kind, 'partial')
    assert.equal(summary.passedCount, 1)
    assert.equal(summary.failedGenCount, 2)
    assert.equal(summary.failedEvalCount, 1)
    assert.equal(summary.duplicateCount, 1)
    // Correctness-first gate: never expose speedup on unverified candidate
    assert.equal(verifiedSpeedup(batch.candidates[3]), null)
    assert.equal(isCandidateVerified(batch.candidates[0]), true)
    assert.equal(verifiedSpeedup(batch.candidates[0]), 42.5)
  })

  it('handles failed, empty, and active batch states', () => {
    const failed: BatchLike = {
      batch_id: 'b3',
      status: 'failed',
      requested_candidates: 5,
      generated_candidates: 0,
      unique_candidates: 0,
      failed_candidates: 5,
      candidates: [cand('c1', { generation_status: 'failed', evaluation: null })],
    }
    assert.equal(summarizeBatchOutcome(failed).kind, 'failed')

    const empty: BatchLike = {
      batch_id: 'b4',
      status: 'succeeded',
      requested_candidates: 5,
      generated_candidates: 0,
      unique_candidates: 0,
      failed_candidates: 0,
      candidates: [],
    }
    assert.equal(summarizeBatchOutcome(empty).kind, 'empty')

    assert.equal(isActiveBatchStatus('queued'), true)
    assert.equal(isActiveBatchStatus('generating'), true)
    assert.equal(isActiveBatchStatus('verifying'), true)
    assert.equal(isActiveBatchStatus('succeeded'), false)
  })

  it('validates API response shape and formats API errors cleanly', () => {
    assert.equal(isValidBatchResponse(null), false)
    assert.equal(isValidBatchResponse({ batch_id: 'x' }), false)
    assert.equal(
      isValidBatchResponse({ batch_id: 'b1', status: 'queued', requested_candidates: 5, candidates: [] }),
      true,
    )
    assert.match(formatBatchError({ status: 409, code: 'batch_in_progress' }), /already running/i)
    assert.match(formatBatchError({ status: 429, code: 'rate_limited' }), /rate limit/i)
    assert.match(formatBatchError({ code: 'agnes_unconfigured' }), /AGNES_API_KEY/)
    assert.match(formatBatchError({ code: 'queue_unavailable' }), /Redis/)
  })
})
