import type { LocalAnalysisResult } from './types'

/**
 * Pure static inspection of selected Python code.
 * Never executes user code inside the VS Code extension host.
 */
export function analyzeLocalSelection(source: string): LocalAnalysisResult {
  const trimmed = source.trim()
  if (!trimmed) {
    return {
      detectedOperator: 'Unknown',
      compatibleWithBackend: false,
      functionName: null,
      parameters: [],
      bottlenecks: ['No code selected.'],
      opportunities: [],
      summary: 'Select or open a Python kernel file containing `sparse_gemm(A, B)`.',
    }
  }

  const defMatch = trimmed.match(/^\s*def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*:/m)
  const functionName = defMatch ? defMatch[1] : null
  const parameters = defMatch
    ? defMatch[2]
        .split(',')
        .map(p => p.trim().split('=')[0].split(':')[0].trim())
        .filter(Boolean)
    : []

  const hasSparseHints =
    functionName === 'sparse_gemm' ||
    /\bcsr_matrix\b/.test(trimmed) ||
    /\.indptr\b/.test(trimmed) ||
    /\.indices\b/.test(trimmed)

  const operatorCode = hasSparseHints
    ? 'sparse-gemm'
    : functionName === 'dense_gemm'
      ? 'blocked-gemm'
      : functionName === 'dot_product'
        ? 'dot-product'
        : functionName === 'layer_norm'
          ? 'layer-normalization'
          : null

  const detectedOperator =
    operatorCode === 'sparse-gemm'
      ? 'Sparse GEMM (sparse-gemm)'
      : operatorCode === 'blocked-gemm'
        ? 'Blocked GEMM (blocked-gemm)'
        : operatorCode === 'dot-product'
          ? 'Dot product (dot-product)'
          : operatorCode === 'layer-normalization'
            ? 'Layer normalization (layer-normalization)'
            : 'Unrecognized numerical kernel'

  const executable = operatorCode !== null
  const compatibleWithBackend =
    (hasSparseHints && functionName === 'sparse_gemm' && parameters.length === 2) ||
    (operatorCode === 'dot-product' && functionName === 'dot_product' && parameters.length === 2) ||
    (operatorCode === 'layer-normalization' && functionName === 'layer_norm' && parameters.length === 2)

  const bottlenecks: string[] = []
  const opportunities: string[] = []

  const forLoops = (trimmed.match(/\bfor\s+\w+\s+in\b/g) || []).length
  if (forLoops >= 2) {
    bottlenecks.push(`Detected ${forLoops} Python loop constructs (likely interpreter-bound nested iteration).`)
    opportunities.push('Replace nested Python loops with compiled SciPy CSR matrix multiplication (`A @ B` or `A.dot(B)`).')
  }
  if (/\.toarray\s*\(/.test(trimmed)) {
    bottlenecks.push('Calls `.toarray()`, which may materialize dense matrices and spike memory on sparse inputs.')
    opportunities.push('Preserve CSR sparse representation end-to-end instead of converting to dense arrays.')
  }
  if (/np\.zeros\s*\(/.test(trimmed) && hasSparseHints) {
    bottlenecks.push('Allocates a dense `np.zeros` accumulator inside a sparse kernel.')
    opportunities.push('Use sparse accumulation or preallocated row-wise CSR buffers.')
  }
  if (!hasSparseHints) {
    opportunities.push('Phase 1 optimization generation supports Sparse GEMM with signature `def sparse_gemm(A, B):`.')
  } else if (!compatibleWithBackend) {
    bottlenecks.push('Function signature must be `def sparse_gemm(A, B):` (exact name, 2 positional arguments).')
  }

  return {
    detectedOperator,
    operatorCode,
    executable,
    compatibleWithBackend,
    functionName,
    parameters,
    bottlenecks: bottlenecks.length > 0 ? bottlenecks : ['No obvious static Python-loop bottlenecks detected.'],
    opportunities: opportunities.length > 0 ? opportunities : ['Submit to AGNES Nucleus Sampling to explore alternative CSR strategies.'],
    summary: compatibleWithBackend
      ? 'Compatible with AGNES OperatorLab Sparse GEMM Nucleus Sampling pipeline.'
      : 'Not yet compatible with Sparse GEMM generation (`def sparse_gemm(A, B):` required).',
  }
}
