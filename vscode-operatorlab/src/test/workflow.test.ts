import * as assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  canApplyVerifiedOptimization,
  classifyBenchmarkOutcome,
  computeActiveStage,
  createInitialWorkbenchState,
  formatExperimentReportMarkdown,
  invalidateOnCandidateEdit,
  invalidateOnWorkloadEdit,
  mapExecutionLifecycle,
  sha256Hex,
  validateWorkload,
} from '../workflow'
import type { OperatorItem, RunResultsResponse } from '../types'

const OPS: OperatorItem[] = [
  { id: '1', code: 'sparse-gemm', name: 'Sparse GEMM', category: 'Matrix', summary: '', complexity: 'SpGEMM', executable: true },
  { id: '2', code: 'flash-attention', name: 'Flash attention', category: 'Neural', summary: '', complexity: 'Attention', executable: false },
]

function makePassResult(speedup: number | null): RunResultsResponse {
  return {
    run: {
      id: 'run-1',
      experiment_id: 'exp-1',
      status: 'succeeded',
      error_code: null,
      error_message: null,
      config_snapshot: {},
      execution_environment: null,
      started_at: null,
      finished_at: null,
    },
    verification: {
      id: 'ver-1',
      run_id: 'run-1',
      oracle: 'scipy.sparse.csr_matrix',
      atol: 1e-6,
      status: 'pass',
      max_abs_error: 0,
      max_rel_error: 0,
      mean_abs_error: 0,
      execution_status: 'succeeded',
      cases: [],
      created_at: '',
    },
    benchmark: speedup === null ? null : {
      id: 'bench-1',
      run_id: 'run-1',
      baseline_kernel_id: 'baseline',
      candidate_kernel_id: 'candidate',
      timing_method: 'perf_counter',
      memory_method: 'tracemalloc',
      baseline_sample_seconds: [0.01],
      candidate_sample_seconds: [0.01 / speedup],
      baseline_median_seconds: 0.01,
      candidate_median_seconds: 0.01 / speedup,
      baseline_min_seconds: 0.01,
      candidate_min_seconds: 0.01 / speedup,
      baseline_peak_tracemalloc_bytes: 1024,
      candidate_peak_tracemalloc_bytes: 512,
      baseline_peak_rss_bytes: null,
      candidate_peak_rss_bytes: null,
      speedup,
      runtime_improvement_percent: null,
      memory_reduction_percent: null,
      created_at: '',
    },
  }
}

describe('Phase 4-9 Workbench Workflow & Invariants', () => {
  it('validates workload bounds matching backend schemas', () => {
    const base = createInitialWorkbenchState('http://127.0.0.1:8000').workload
    assert.deepEqual(validateWorkload(base, OPS), [])

    const invalid = { ...base, rows: 0, cols: 1024, density: 0, atol: -1, seed: -5 }
    const errs = validateWorkload(invalid, OPS)
    assert.ok(errs.some(e => e.includes('Rows')))
    assert.ok(errs.some(e => e.includes('Columns')))
    assert.ok(errs.some(e => e.includes('Density')))
    assert.ok(errs.some(e => e.includes('Absolute tolerance')))
    assert.ok(errs.some(e => e.includes('Random seed')))
  })

  it('Test F: invalidates approval and verification when candidate is edited', () => {
    let state = createInitialWorkbenchState('http://127.0.0.1:8000')
    state = {
      ...state,
      candidateCode: 'def sparse_gemm(A, B):\n    return A @ B\n',
      approvalState: 'approved',
      verifiedCandidateSha256: sha256Hex('def sparse_gemm(A, B):\n    return A @ B\n'),
      runResults: makePassResult(2.5),
    }
    const edited = invalidateOnCandidateEdit(state, 'def sparse_gemm(A, B):\n    return (A @ B) * 2\n')
    assert.equal(edited.approvalState, 'awaiting')
    assert.equal(edited.candidateModifiedSinceApproval, true)
    assert.equal(edited.runResults, null)
    assert.equal(edited.verifiedCandidateSha256, null)
  })

  it('Test B & C: classifies benchmark outcomes and blocks apply on failure', () => {
    assert.equal(classifyBenchmarkOutcome(makePassResult(2.0)), 'Verified and faster')
    assert.equal(classifyBenchmarkOutcome(makePassResult(0.5)), 'Verified but slower')
    assert.equal(classifyBenchmarkOutcome(makePassResult(1.0)), 'Verified with no meaningful improvement')

    const verFail = makePassResult(null)
    verFail.verification!.status = 'fail'
    assert.equal(classifyBenchmarkOutcome(verFail), 'Verification failed')

    const execFail = makePassResult(null)
    execFail.run.status = 'failed'
    execFail.run.error_message = 'Worker timed out'
    assert.equal(classifyBenchmarkOutcome(execFail), 'Execution failed')
    assert.equal(mapExecutionLifecycle(execFail, 'approved'), 'timed_out')
  })

  it('Test E: blocks applying verified optimization when original document changed', () => {
    const cand = 'def sparse_gemm(A, B):\n    return A @ B\n'
    const state = {
      ...createInitialWorkbenchState('http://127.0.0.1:8000'),
      selection: {
        uri: 'file:///kernel.py',
        filename: 'kernel.py',
        range: { startLine: 0, startCharacter: 0, endLine: 2, endCharacter: 0 },
        documentVersion: 3,
        originalCode: 'def sparse_gemm(A, B): pass',
        isFullDocument: true,
      },
      experiment: {
        id: 'exp-1',
        operator_code: 'sparse-gemm',
        rows: 64,
        cols: 64,
        inner_dim: 64,
        density: 0.25,
        seed: 1,
        atol: 1e-6,
      } as never,
      candidateCode: cand,
      approvalState: 'approved' as const,
      verifiedCandidateSha256: sha256Hex(cand),
      verifiedExperimentId: 'exp-1',
      runResults: makePassResult(2.0),
    }

    assert.equal(canApplyVerifiedOptimization(state, 'file:///kernel.py', 3).ok, true)
    const stale = canApplyVerifiedOptimization(state, 'file:///kernel.py', 4)
    assert.equal(stale.ok, false)

    // Workload modified after verification
    const fullState = {
      ...state,
      experiment: {
        id: 'exp-1',
        operator_code: 'sparse-gemm',
        rows: 64,
        cols: 64,
        inner_dim: 64,
        density: 0.25,
        seed: 1,
        atol: 1e-6,
      } as never,
    }
    assert.equal(canApplyVerifiedOptimization(fullState, 'file:///kernel.py', 3).ok, true)
    const modWl = invalidateOnWorkloadEdit(fullState, { ...fullState.workload, rows: 128 })
    assert.equal(modWl.runResults, null)
    assert.equal(modWl.verifiedCandidateSha256, null)
    assert.equal(canApplyVerifiedOptimization(modWl, 'file:///kernel.py', 3).ok, false)
  })

  it('computes progressive workflow stages without bypassing approvals', () => {
    const initial = createInitialWorkbenchState('http://127.0.0.1:8000')
    assert.equal(computeActiveStage(initial), 'analyze')

    const withAnalysis = {
      ...initial,
      analysis: {
        summary: 'Loop bound',
        findings: [],
        model: 'agnes-2.5-flash',
        prompt_version: 'v1',
        prompt_tokens: 10,
        completion_tokens: 20,
        duration_ms: 100,
        retry_count: 0,
      },
    }
    assert.equal(computeActiveStage(withAnalysis), 'experiment')

    const withCandidate = { ...withAnalysis, candidateCode: 'def sparse_gemm(A, B): return A @ B' }
    assert.equal(computeActiveStage(withCandidate), 'optimize')

    const withResults = { ...withCandidate, runResults: makePassResult(2.0) }
    assert.equal(computeActiveStage(withResults), 'results')
  })

  it('formats scientific experiment report and withholds speedup on failed verification', () => {
    const base = createInitialWorkbenchState('http://127.0.0.1:8000')
    const failRes = makePassResult(3.2)
    failRes.verification!.status = 'fail'
    const reportFail = formatExperimentReportMarkdown({
      ...base,
      candidateCode: 'def sparse_gemm(A, B): return 0',
      runResults: failRes,
    })
    assert.ok(reportFail.includes('Status:** FAIL'))
    assert.ok(reportFail.includes('withheld unless verified'))
    assert.ok(!reportFail.includes('3.200×'))

    const passRes = makePassResult(2.5)
    const reportPass = formatExperimentReportMarkdown({
      ...base,
      candidateCode: 'def sparse_gemm(A, B): return A @ B',
      runResults: passRes,
    })
    assert.ok(reportPass.includes('Status:** PASS'))
    assert.ok(reportPass.includes('2.500×'))
  })
})
