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

  it('keeps blocked-gemm disabled for generation', () => {
    const dense = analyzeLocalSelection('def dense_gemm(A, B):\n    return A @ B\n')
    assert.equal(dense.operatorCode, 'blocked-gemm')
    assert.equal(dense.compatibleWithBackend, false)
  })
})
