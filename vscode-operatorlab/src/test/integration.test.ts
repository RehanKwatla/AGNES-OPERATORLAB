import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { AgnesApiClient } from '../apiClient'
import { classifyCandidateStatus, formatSpeedup } from '../candidateParser'
import { ApiError, type CandidateBatchResponse, type CandidateDetail, type CandidateSummary } from '../types'
import { renderDashboardHtml } from '../webview'

function sampleCandidate(id: string, overrides: Partial<CandidateSummary> = {}): CandidateSummary {
  return {
    candidate_id: id,
    batch_id: 'batch-1',
    experiment_id: 'exp-1',
    content_sha256: 'sha-' + id,
    normalized_sha256: 'norm-' + id,
    is_duplicate: false,
    duplicate_of_candidate_id: null,
    generation_status: 'succeeded',
    validation_status: 'valid',
    validation_error: null,
    model_name: 'agnes-2.5-flash',
    response_id: 'resp-' + id,
    prompt_tokens: 15,
    completion_tokens: 30,
    temperature: 0.7,
    top_p: 0.9,
    max_tokens: 1024,
    strategy_note: 'strategy',
    error_code: null,
    error_message: null,
    evaluation: null,
    created_at: '2026-12-22T00:00:00Z',
    ...overrides,
  }
}

describe('AgnesApiClient HTTP error matrix', () => {
  const statusCodes = [401, 403, 404, 409, 422, 429, 500]
  for (const status of statusCodes) {
    it(`maps HTTP ${status} cleanly to ApiError`, async () => {
      const client = new AgnesApiClient({
        baseUrl: 'http://127.0.0.1:8000',
        getToken: async () => 'valid-jwt',
        fetchImpl: (async () =>
          new Response(
            JSON.stringify({ error: { code: `err_${status}`, message: `Failure ${status}` } }),
            { status, headers: { 'Content-Type': 'application/json' } },
          )) as typeof fetch,
      })
      await assert.rejects(
        () => client.getCandidateBatch('batch-1'),
        (err: unknown) => err instanceof ApiError && err.status === status && err.code === `err_${status}`,
      )
    })
  }

  it('handles network unavailable errors cleanly', async () => {
    const client = new AgnesApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      getToken: async () => 'valid-jwt',
      fetchImpl: (async () => {
        throw new TypeError('fetch failed')
      }) as typeof fetch,
    })
    await assert.rejects(
      () => client.listExperiments(),
      (err: unknown) => err instanceof ApiError && err.code === 'network_error',
    )
  })

  it('handles request timeout via AbortError', async () => {
    const client = new AgnesApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      getToken: async () => 'valid-jwt',
      timeoutMs: 25,
      fetchImpl: (async (_url: RequestInfo | URL, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            const abortErr = new Error('aborted')
            abortErr.name = 'AbortError'
            reject(abortErr)
          })
        })) as typeof fetch,
    })
    await assert.rejects(
      () => client.listExperiments(),
      (err: unknown) => err instanceof ApiError && err.code === 'timeout',
    )
  })
})

describe('Webview rendering & correctness-first invariants', () => {
  it('renders empty state cleanly with strict CSP and nonce', () => {
    const html = renderDashboardHtml({ apiUrl: 'http://127.0.0.1:8000' })
    assert.ok(html.includes('default-src \'none\''))
    assert.ok(html.includes('Signed out'))
    assert.ok(html.includes('AGNES: Analyze Current File'))
    assert.ok(html.includes('AGNES: Generate Optimization Candidates'))
  })

  it('renders mixed batch (pass, fail, dup, syntax invalid) without leaking speedup on unverified', () => {
    const passCand = sampleCandidate('cand-pass-1', {
      evaluation: {
        execution_status: 'succeeded',
        verification_status: 'pass',
        rejection_reason: null,
        oracle: 'scipy',
        atol: 1e-6,
        max_abs_error: 1e-12,
        max_rel_error: 1e-12,
        mean_abs_error: 1e-13,
        baseline_median_seconds: 0.02,
        candidate_median_seconds: 0.005,
        baseline_min_seconds: 0.019,
        candidate_min_seconds: 0.004,
        speedup: 4.0,
        runtime_improvement_percent: 75,
        rank: 1,
      },
    })
    const failCand = sampleCandidate('cand-fail-2', {
      evaluation: {
        execution_status: 'succeeded',
        verification_status: 'fail',
        rejection_reason: 'max_abs_error exceeded',
        oracle: 'scipy',
        atol: 1e-6,
        max_abs_error: 0.5,
        max_rel_error: 0.5,
        mean_abs_error: 0.1,
        baseline_median_seconds: 0.02,
        candidate_median_seconds: 0.0005,
        baseline_min_seconds: 0.02,
        candidate_min_seconds: 0.0005,
        speedup: 40.0,
        runtime_improvement_percent: 97.5,
        rank: 1,
      },
    })
    const dupCand = sampleCandidate('cand-dup-3', { is_duplicate: true, duplicate_of_candidate_id: 'cand-pass-1' })
    const badSynCand = sampleCandidate('cand-syn-4', { validation_status: 'invalid_syntax', validation_error: 'SyntaxError' })

    const batch: CandidateBatchResponse = {
      batch_id: 'batch-mix',
      experiment_id: 'exp-1',
      operator_code: 'sparse-gemm',
      function_name: 'sparse_gemm',
      prompt_version: 'v2',
      model_name: 'agnes-2.5-flash',
      status: 'partial',
      requested_candidates: 4,
      generated_candidates: 4,
      unique_candidates: 2,
      failed_candidates: 0,
      fallback_used: false,
      fallback_reason: null,
      has_valid_winner: true,
      winner_candidate_id: 'cand-pass-1',
      no_winner_reason: null,
      error_code: null,
      error_message: null,
      rq_job_id: 'rq-1',
      candidates: [passCand, failCand, dupCand, badSynCand],
    }

    assert.equal(formatSpeedup(passCand), '4.000×')
    assert.equal(formatSpeedup(failCand), '—')
    assert.equal(classifyCandidateStatus(dupCand).validation, 'Duplicate')
    assert.equal(classifyCandidateStatus(badSynCand).validation, 'Syntax Invalid')

    const html = renderDashboardHtml({
      apiUrl: 'https://api.operatorlab.example',
      userEmail: 'dev@operatorlab.example',
      batch,
    })
    assert.ok(html.includes('4.000×'))
    assert.ok(!html.includes('40.000×'))
    assert.ok(html.includes('Verification Failed'))
    assert.ok(html.includes('Duplicate'))
    assert.ok(html.includes('Syntax Invalid'))
  })

  it('escapes untrusted source code in side-by-side comparison view', () => {
    const left: CandidateDetail = {
      ...sampleCandidate('left-1'),
      source_code: 'def sparse_gemm(A, B): return "<script>evil()</script>"',
      cases: [],
    }
    const right: CandidateDetail = {
      ...sampleCandidate('right-2'),
      source_code: 'def sparse_gemm(A, B): return A.dot(B)',
      cases: [],
    }
    const html = renderDashboardHtml({
      apiUrl: 'http://127.0.0.1:8000',
      compareLeft: left,
      compareRight: right,
    })
    assert.ok(html.includes('Candidate Comparison'))
    assert.ok(!html.includes('<script>evil()</script>'))
    assert.ok(html.includes('&lt;script&gt;evil()&lt;/script&gt;'))
  })
})
