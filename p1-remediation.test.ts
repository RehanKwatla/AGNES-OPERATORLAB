import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { describe, it } from 'node:test'

import {
  AUTHORITATIVE_OPERATOR_CATALOG,
  classifyOperator,
  defaultSourceForOperator,
  emptyReviewState,
  isGenerationEnabled,
  mapBackendReviewStatus,
  resolveDemoBaselineSource,
  validateSourceFile,
} from './src/operator-catalog.ts'

describe('W-03 operator catalogue synchronization', () => {
  it('matches the 15-operator backend catalog with 9 executable and 8 generation-enabled', () => {
    assert.equal(AUTHORITATIVE_OPERATOR_CATALOG.length, 15)
    const executable = AUTHORITATIVE_OPERATOR_CATALOG.filter(op => op.executable)
    const genEnabled = AUTHORITATIVE_OPERATOR_CATALOG.filter(isGenerationEnabled)
    assert.equal(executable.length, 9)
    assert.equal(genEnabled.length, 8)
  })

  it('keeps radix-4-fft executable with generation_enabled=false and clear disabled reason', () => {
    const fft = AUTHORITATIVE_OPERATOR_CATALOG.find(op => op.code === 'radix-4-fft')
    assert.ok(fft)
    assert.equal(fft.executable, true)
    assert.equal(fft.generation_enabled, false)
    assert.equal(isGenerationEnabled(fft), false)
    const cls = classifyOperator(fft)
    assert.equal(cls.tier, 'executable_only')
    assert.match(cls.reason, /disabled/i)
  })

  it('classifies catalog-only operators with explicit non-executable reasons', () => {
    const catalogOnly = AUTHORITATIVE_OPERATOR_CATALOG.filter(op => !op.executable)
    assert.equal(catalogOnly.length, 6)
    for (const op of catalogOnly) {
      const cls = classifyOperator(op)
      assert.equal(cls.tier, 'catalog_only')
      assert.equal(isGenerationEnabled(op), false)
      assert.ok(cls.reason.length > 0)
    }
  })

  it('respects authoritative backend generation_enabled flag over fallback list', () => {
    const backendDisabled = {
      code: 'sparse-gemm',
      name: 'Sparse GEMM',
      executable: true,
      generation_enabled: false,
      generation_disabled_reason: 'Disabled by backend policy.',
    }
    assert.equal(isGenerationEnabled(backendDisabled), false)
    assert.equal(classifyOperator(backendDisabled).tier, 'executable_only')
    assert.equal(classifyOperator(backendDisabled).reason, 'Disabled by backend policy.')
  })
})

describe('W-02 review-state hydration and persistence semantics', () => {
  it('maps valid backend approval to approved and preserves reviewer', () => {
    const state = mapBackendReviewStatus({
      source_id: 'src-1',
      decision: 'approved',
      approval_valid: true,
      invalidation_reason: null,
      approved_by_user_id: 'user-42',
    })
    assert.equal(state.decision, 'approved')
    assert.equal(state.source_id, 'src-1')
    assert.equal(state.reviewer, 'user-42')
    assert.equal(state.invalidationReason, null)
    assert.equal(state.loading, false)
    assert.equal(state.error, null)
  })

  it('never reports approved when approval_valid is false (stale)', () => {
    const state = mapBackendReviewStatus({
      source_id: 'src-2',
      decision: 'approved',
      approval_valid: false,
      invalidation_reason: 'Candidate source hash changed after approval.',
    })
    assert.equal(state.decision, 'stale')
    assert.equal(state.invalidationReason, 'Candidate source hash changed after approval.')
  })

  it('maps rejected and pending backend decisions accurately', () => {
    assert.equal(
      mapBackendReviewStatus({
        source_id: 'src-3',
        decision: 'rejected',
        approval_valid: false,
        invalidation_reason: null,
      }).decision,
      'rejected',
    )
    assert.equal(
      mapBackendReviewStatus({
        source_id: 'src-4',
        decision: 'pending',
        approval_valid: false,
        invalidation_reason: null,
      }).decision,
      'awaiting',
    )
  })

  it('emptyReviewState resets stale decision immediately during delayed API responses', () => {
    const cleared = emptyReviewState('src-next', true)
    assert.equal(cleared.source_id, 'src-next')
    assert.equal(cleared.decision, 'awaiting')
    assert.equal(cleared.loading, true)
    assert.equal(cleared.reviewer, null)
  })
})

describe('W-08 multi-operator source defaults', () => {
  it('provides operator-specific signatures for all 8 generation-enabled operators', () => {
    const expected: Record<string, string> = {
      'sparse-gemm': 'def sparse_gemm(A, B):',
      'blocked-gemm': 'def dense_gemm(A, B):',
      'dot-product': 'def dot_product(a, b):',
      'layer-normalization': 'def layer_norm(x, eps):',
      'tree-reduction': 'def tree_reduction(values, _unused=None):',
      'prefix-scan': 'def prefix_scan(values, _unused=None):',
      'fir-convolution': 'def fir_convolution(signal, kernel):',
      'finite-difference': 'def finite_difference(values, _unused=None):',
    }
    for (const [code, sig] of Object.entries(expected)) {
      assert.ok(defaultSourceForOperator(code).includes(sig), `${code} missing ${sig}`)
    }
  })
})

describe('G-08 baseline upload validation', () => {
  it('accepts valid .py and .txt source files', () => {
    assert.deepEqual(validateSourceFile({ name: 'kernel.py', size: 64 }, 'def dot_product(a, b):\n    return a @ b\n'), { ok: true })
    assert.deepEqual(validateSourceFile({ name: 'kernel.txt', size: 64 }, 'def dot_product(a, b):\n    return a @ b\n'), { ok: true })
  })

  it('rejects unsupported extensions, empty files, binary content, and oversized files', () => {
    assert.equal(validateSourceFile({ name: 'kernel.exe' }, 'abc').ok, false)
    assert.equal(validateSourceFile({ name: 'kernel.py' }, '   \n\t ').ok, false)
    assert.equal(validateSourceFile({ name: 'kernel.py' }, 'abc\0def').ok, false)
    assert.equal(validateSourceFile({ name: 'kernel.py' }, 'x'.repeat(200_001)).ok, false)
  })
})

describe('G-08 demo baseline seed resolution (P1.1 Task A)', () => {
  it('seeds radix-4-fft with its own FFT baseline and never sparse_gemm', () => {
    const seed = resolveDemoBaselineSource('radix-4-fft')
    assert.equal(seed.filename, 'baseline.py')
    assert.equal(seed.origin, 'builtin')
    assert.match(seed.content, /def radix4_fft\(values, _unused=None\):/)
    assert.doesNotMatch(seed.content, /sparse_gemm/)
  })

  it('seeds every executable operator with its own matching baseline signature', () => {
    const expected: Record<string, string> = {
      'sparse-gemm': 'def sparse_gemm(A, B):',
      'blocked-gemm': 'def dense_gemm(A, B):',
      'dot-product': 'def dot_product(a, b):',
      'layer-normalization': 'def layer_norm(x, eps):',
      'tree-reduction': 'def tree_reduction(values, _unused=None):',
      'prefix-scan': 'def prefix_scan(values, _unused=None):',
      'fir-convolution': 'def fir_convolution(signal, kernel):',
      'finite-difference': 'def finite_difference(values, _unused=None):',
      'radix-4-fft': 'def radix4_fft(values, _unused=None):',
    }
    for (const [code, signature] of Object.entries(expected)) {
      const seed = resolveDemoBaselineSource(code)
      assert.ok(seed.content.includes(signature), `${code} missing ${signature}`)
      if (code !== 'sparse-gemm') {
        assert.doesNotMatch(seed.content, /sparse_gemm/, `${code} leaked sparse_gemm`)
      }
    }
  })

  it('does not fall back to sparse_gemm for catalog-only or unknown operators', () => {
    for (const code of ['batched-gemm', 'tiled-attention', 'unknown-op', undefined]) {
      const seed = resolveDemoBaselineSource(code)
      assert.equal(seed.content, '')
      assert.doesNotMatch(seed.content, /sparse_gemm/)
    }
  })

  it('preserves submitted uploaded or pasted baseline source during demo creation', () => {
    const uploaded = resolveDemoBaselineSource('radix-4-fft', {
      filename: 'custom_fft.py',
      content: 'def radix4_fft(values, _unused=None):\n    return values\n',
      origin: 'upload',
    })
    assert.deepEqual(uploaded, {
      filename: 'custom_fft.py',
      content: 'def radix4_fft(values, _unused=None):\n    return values\n',
      origin: 'upload',
    })
  })
})

describe('DEF-G15-002 NucleusBatchPanel mount guard', () => {
  it('renders <NucleusBatchPanel /> whenever imported in src/live-panels.tsx', () => {
    const source = readFileSync(new URL('./src/live-panels.tsx', import.meta.url), 'utf8')
    const importsPanel = /import\s+\{[^}]*\bNucleusBatchPanel\b[^}]*\}\s+from\s+['"].*NucleusBatchPanel['"]/.test(source)
    const rendersPanel = /<NucleusBatchPanel\b/.test(source)
    assert.equal(importsPanel, true, 'expected src/live-panels.tsx to import NucleusBatchPanel')
    assert.equal(rendersPanel, true, 'NucleusBatchPanel is imported but never rendered in src/live-panels.tsx (DEF-G15-002 regression)')
  })
})
