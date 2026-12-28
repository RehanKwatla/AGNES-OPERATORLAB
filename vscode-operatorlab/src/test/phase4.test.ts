import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { analyzeLocalSelection } from '../analyzer'

describe('Phase 4 Dot Product support in VS Code extension', () => {
  it('marks dot_product(a, b) compatible with backend candidate generation', () => {
    const res = analyzeLocalSelection('import numpy as np\ndef dot_product(a, b):\n    return np.dot(a, b)\n')
    assert.equal(res.operatorCode, 'dot-product')
    assert.equal(res.executable, true)
    assert.equal(res.compatibleWithBackend, true)
  })

  it('supports blocked-gemm and layer-normalization while excluding radix-4-fft', () => {
    const dense = analyzeLocalSelection('def dense_gemm(A, B):\n    return A @ B\n')
    assert.equal(dense.operatorCode, 'blocked-gemm')
    assert.equal(dense.compatibleWithBackend, true)

    const ln = analyzeLocalSelection('def layer_norm(x, eps):\n    return x / eps\n')
    assert.equal(ln.operatorCode, 'layer-normalization')
    assert.equal(ln.compatibleWithBackend, true)

    const fft = analyzeLocalSelection('def radix4_fft(values, _unused=None):\n    return values\n')
    assert.equal(fft.operatorCode, null)
    assert.equal(fft.compatibleWithBackend, false)
  })
})
