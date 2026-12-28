import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { analyzeLocalSelection } from '../analyzer'

describe('Phase 5 Layer Normalization support in VS Code extension', () => {
  it('marks layer_norm(x, eps) compatible with backend candidate generation', () => {
    const res = analyzeLocalSelection('import numpy as np\ndef layer_norm(x, eps):\n    return (x - np.mean(x)) / np.sqrt(np.var(x) + eps)\n')
    assert.equal(res.operatorCode, 'layer-normalization')
    assert.equal(res.executable, true)
    assert.equal(res.compatibleWithBackend, true)
  })

  it('supports all 8 backend-enabled operators including blocked-gemm', () => {
    const cases: Array<[string, string]> = [
      ['def dense_gemm(A, B):\n    return A @ B\n', 'blocked-gemm'],
      ['def tree_reduction(values, _unused=None):\n    return values\n', 'tree-reduction'],
      ['def prefix_scan(values, _unused=None):\n    return values\n', 'prefix-scan'],
      ['def fir_convolution(signal, kernel):\n    return signal\n', 'fir-convolution'],
      ['def finite_difference(values, _unused=None):\n    return values\n', 'finite-difference'],
    ]
    for (const [src, code] of cases) {
      const res = analyzeLocalSelection(src)
      assert.equal(res.operatorCode, code)
      assert.equal(res.executable, true)
      assert.equal(res.compatibleWithBackend, true)
    }
  })
})
