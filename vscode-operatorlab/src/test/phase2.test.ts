import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { analyzeLocalSelection } from '../analyzer'
import { AgnesApiClient } from '../apiClient'

describe('Phase 2 multi-operator detection', () => {
  it('detects all four executable operators cleanly', () => {
    const sparse = analyzeLocalSelection('def sparse_gemm(A, B):\n    return A @ B\n')
    assert.equal(sparse.operatorCode, 'sparse-gemm')
    assert.equal(sparse.compatibleWithBackend, true)

    const dense = analyzeLocalSelection('def dense_gemm(A, B):\n    return A @ B\n')
    assert.equal(dense.operatorCode, 'blocked-gemm')
    assert.equal(dense.executable, true)
    assert.equal(dense.compatibleWithBackend, false)

    const dot = analyzeLocalSelection('def dot_product(a, b):\n    return sum(a * b)\n')
    assert.equal(dot.operatorCode, 'dot-product')
    assert.equal(dot.executable, true)

    const ln = analyzeLocalSelection('def layer_norm(x, eps):\n    return x / eps\n')
    assert.equal(ln.operatorCode, 'layer-normalization')
    assert.equal(ln.executable, true)
  })
})

describe('Phase 2 API client integration', () => {
  it('calls POST /api/v1/analysis/code and POST /api/v1/experiments with auth', async () => {
    const seen: Array<{ url: string; auth: string }> = []
    const client = new AgnesApiClient({
      baseUrl: 'http://127.0.0.1:8000',
      getToken: async () => 'jwt-p2',
      fetchImpl: (async (url: RequestInfo | URL, init?: RequestInit) => {
        const u = String(url)
        seen.push({ url: u, auth: String((init?.headers as Record<string, string>)?.Authorization ?? '') })
        if (u.endsWith('/api/v1/analysis/code')) {
          return new Response(
            JSON.stringify({
              static: {
                detected_operator: 'Sparse GEMM',
                operator_code: 'sparse-gemm',
                executable: true,
                candidate_generation_supported: true,
                function_name: 'sparse_gemm',
                parameters: ['A', 'B'],
                data_structures: [],
                loop_nesting_depth: 0,
                complexity_estimate: 'SpGEMM',
                memory_pattern: 'CSR',
                findings: [],
                recommended_strategies: [],
                suggested_experiment: null,
              },
              ai_status: 'skipped',
              ai_summary: null,
              bottleneck_analysis: [],
              optimization_recommendations: [],
              trade_offs: [],
              uncertainty_note: null,
              model: null,
              prompt_version: null,
              measured: false,
              duration_ms: 2,
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          )
        }
        return new Response(JSON.stringify({ id: 'exp-123', name: 'Test Exp' }), {
          status: 201,
          headers: { 'Content-Type': 'application/json' },
        })
      }) as typeof fetch,
    })

    const analysis = await client.analyzeCode({ source_code: 'def sparse_gemm(A, B): return A @ B', use_ai: false })
    assert.equal(analysis.static.operator_code, 'sparse-gemm')
    assert.equal(analysis.measured, false)

    const exp = await client.createExperiment({
      project_id: 'p-1',
      operator_id: 'o-1',
      name: 'Test Exp',
      rows: 64,
      cols: 64,
      inner_dim: 64,
      density: 0.2,
    })
    assert.equal(exp.id, 'exp-123')
    assert.equal(seen[0].auth, 'Bearer jwt-p2')
    assert.equal(seen[1].auth, 'Bearer jwt-p2')
  })
})
