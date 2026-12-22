import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { analyzeLocalSelection } from '../analyzer'
import { AgnesApiClient } from '../apiClient'
import { AuthService, isSecureBackendUrl, type SecretStoreLike } from '../auth'
import { classifyCandidateStatus, escapeHtml, formatSpeedup, isVerifiedPass } from '../candidateParser'
import { ApiError, type CandidateSummary } from '../types'
import { renderDashboardHtml } from '../webview'

function memorySecrets(): SecretStoreLike {
  const map = new Map<string, string>()
  return {
    async get(key: string) {
      return map.get(key)
    },
    async store(key: string, value: string) {
      map.set(key, value)
    },
    async delete(key: string) {
      map.delete(key)
    },
  }
}

function makeCandidate(overrides: Partial<CandidateSummary> = {}): CandidateSummary {
  return {
    candidate_id: '11111111-1111-1111-1111-111111111111',
    batch_id: '22222222-2222-2222-2222-222222222222',
    experiment_id: '33333333-3333-3333-3333-333333333333',
    content_sha256: 'abc',
    normalized_sha256: 'def',
    is_duplicate: false,
    duplicate_of_candidate_id: null,
    generation_status: 'succeeded',
    validation_status: 'valid',
    validation_error: null,
    model_name: 'agnes-2.5-flash',
    response_id: 'resp-1',
    prompt_tokens: 10,
    completion_tokens: 20,
    temperature: 0.7,
    top_p: 0.9,
    max_tokens: 1024,
    strategy_note: 'csr dot',
    error_code: null,
    error_message: null,
    evaluation: null,
    created_at: '2026-12-22T00:00:00Z',
    ...overrides,
  }
}

describe('AuthService & URL security', () => {
  it('allows HTTPS remote URLs and HTTP localhost only', () => {
    assert.equal(isSecureBackendUrl('https://agnes.example.com').ok, true)
    assert.equal(isSecureBackendUrl('http://127.0.0.1:8000').ok, true)
    assert.equal(isSecureBackendUrl('http://localhost:8000').ok, true)
    assert.equal(isSecureBackendUrl('http://remote.example.com').ok, false)
    assert.equal(isSecureBackendUrl('not-a-url').ok, false)
  })

  it('stores, retrieves, and clears JWT in SecretStorage', async () => {
    const auth = new AuthService(memorySecrets())
    assert.equal(await auth.isSignedIn(), false)
    await auth.saveSession('jwt-abc', 'dev@example.com')
    assert.equal(await auth.isSignedIn(), true)
    assert.equal(await auth.getToken(), 'jwt-abc')
    assert.equal(await auth.getEmail(), 'dev@example.com')
    await auth.clearSession()
    assert.equal(await auth.isSignedIn(), false)
  })
})

describe('analyzeLocalSelection', () => {
  it('detects compatible Sparse GEMM and nested-loop bottleneck', () => {
    const src = `
def sparse_gemm(A, B):
    for i in range(A.shape[0]):
        for j in range(B.shape[1]):
            pass
    return A @ B
`
    const res = analyzeLocalSelection(src)
    assert.equal(res.compatibleWithBackend, true)
    assert.equal(res.functionName, 'sparse_gemm')
    assert.deepEqual(res.parameters, ['A', 'B'])
    assert.ok(res.bottlenecks.some(b => b.includes('loop')))
  })

  it('flags non-sparse or wrong-signature code as incompatible', () => {
    const res = analyzeLocalSelection('def other_op(x): return x * 2')
    assert.equal(res.compatibleWithBackend, false)
    assert.equal(res.functionName, 'other_op')
  })
})

describe('candidateParser & correctness-first gate', () => {
  it('never displays speedup for failed or unverified candidates', () => {
    const failed = makeCandidate({
      evaluation: {
        execution_status: 'succeeded',
        verification_status: 'fail',
        rejection_reason: 'exceeded atol',
        oracle: 'scipy',
        atol: 1e-6,
        max_abs_error: 0.5,
        max_rel_error: 0.5,
        mean_abs_error: 0.1,
        baseline_median_seconds: 0.01,
        candidate_median_seconds: 0.001,
        baseline_min_seconds: 0.01,
        candidate_min_seconds: 0.001,
        speedup: 10.0,
        runtime_improvement_percent: 90,
        rank: 1,
      },
    })
    assert.equal(isVerifiedPass(failed), false)
    assert.equal(formatSpeedup(failed), '—')
    const st = classifyCandidateStatus(failed)
    assert.equal(st.verification, 'Verification Failed')
    assert.equal(st.benchmark, 'Benchmark Unavailable')
    assert.equal(st.rank, '—')
  })

  it('formats speedup and rank for verified passing candidates', () => {
    const passed = makeCandidate({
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
    assert.equal(isVerifiedPass(passed), true)
    assert.equal(formatSpeedup(passed), '4.000×')
    const st = classifyCandidateStatus(passed)
    assert.equal(st.generation, 'Generated')
    assert.equal(st.validation, 'Syntax Valid')
    assert.equal(st.verification, 'Verification Passed')
    assert.equal(st.benchmark, 'Benchmark Completed')
    assert.equal(st.rank, '#1')
  })

  it('escapes HTML safely in Webview rendering', () => {
    assert.equal(escapeHtml('<script>alert("x")</script>'), '&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;')
    const html = renderDashboardHtml({
      apiUrl: 'http://127.0.0.1:8000',
      userEmail: '<b>xss</b>',
    })
    assert.ok(!html.includes('<b>xss</b>'))
    assert.ok(html.includes('&lt;b&gt;xss&lt;/b&gt;'))
  })
})

describe('AgnesApiClient', () => {
  it('rejects insecure remote http URLs', () => {
    assert.throws(
      () =>
        new AgnesApiClient({
          baseUrl: 'http://evil.example.com',
          getToken: async () => 'tok',
        }),
      (err: unknown) => err instanceof ApiError && err.code === 'insecure_url',
    )
  })

  it('generates candidates and attaches Bearer token', async () => {
    let seenAuth = ''
    let seenUrl = ''
    const client = new AgnesApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      getToken: async () => 'jwt-secret-token',
      fetchImpl: (async (url: RequestInfo | URL, init?: RequestInit) => {
        seenUrl = String(url)
        seenAuth = String((init?.headers as Record<string, string>)?.Authorization ?? '')
        return new Response(
          JSON.stringify({
            batch_id: 'b-1',
            experiment_id: 'e-1',
            operator_code: 'sparse-gemm',
            function_name: 'sparse_gemm',
            prompt_version: 'v2',
            model_name: 'agnes-2.5-flash',
            status: 'queued',
            requested_candidates: 5,
            generated_candidates: 0,
            unique_candidates: 0,
            failed_candidates: 0,
            fallback_used: false,
            fallback_reason: null,
            has_valid_winner: false,
            winner_candidate_id: null,
            no_winner_reason: null,
            error_code: null,
            error_message: null,
            rq_job_id: 'rq-1',
            candidates: [],
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
        )
      }) as typeof fetch,
    })

    const batch = await client.generateCandidates('e-1', {
      source_code: 'def sparse_gemm(A, B): return A @ B',
      function_name: 'sparse_gemm',
      language: 'Python',
    })
    assert.equal(seenUrl, 'http://127.0.0.1:8000/api/v1/experiments/e-1/candidates/generate')
    assert.equal(seenAuth, 'Bearer jwt-secret-token')
    assert.equal(batch.batch_id, 'b-1')
  })

  it('handles 401 by triggering onUnauthorized callback', async () => {
    let cleared = false
    const client = new AgnesApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      getToken: async () => 'expired-jwt',
      onUnauthorized: () => {
        cleared = true
      },
      fetchImpl: (async () =>
        new Response(JSON.stringify({ error: { code: 'unauthorized', message: 'Expired' } }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        })) as typeof fetch,
    })

    await assert.rejects(
      () => client.getCandidateBatch('b-1'),
      (err: unknown) => err instanceof ApiError && err.status === 401 && err.code === 'unauthorized',
    )
    assert.equal(cleared, true)
  })

  it('handles 429 rate limiting and invalid JSON cleanly', async () => {
    const rateLimited = new AgnesApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      getToken: async () => 'jwt',
      fetchImpl: (async () =>
        new Response(JSON.stringify({ error: { code: 'rate_limited', message: 'Too many requests' } }), {
          status: 429,
          headers: { 'Content-Type': 'application/json' },
        })) as typeof fetch,
    })
    await assert.rejects(
      () => rateLimited.getCandidateBatch('b-1'),
      (err: unknown) => err instanceof ApiError && err.status === 429 && err.code === 'rate_limited',
    )

    const badJson = new AgnesApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      getToken: async () => 'jwt',
      fetchImpl: (async () => new Response('<html>oops</html>', { status: 200 })) as typeof fetch,
    })
    await assert.rejects(
      () => badJson.getCandidateDetail('c-1'),
      (err: unknown) => err instanceof ApiError && err.code === 'invalid_json',
    )
  })
})
