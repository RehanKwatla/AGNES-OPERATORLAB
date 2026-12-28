import type { LocalAnalysisResult } from './types'

export type SupportedOperatorCode =
  | 'sparse-gemm'
  | 'blocked-gemm'
  | 'dot-product'
  | 'layer-normalization'
  | 'tree-reduction'
  | 'prefix-scan'
  | 'fir-convolution'
  | 'finite-difference'

export const SUPPORTED_OPERATOR_REGISTRY: Record<
  SupportedOperatorCode,
  {
    label: string
    functionName:
      | 'sparse_gemm'
      | 'dense_gemm'
      | 'dot_product'
      | 'layer_norm'
      | 'tree_reduction'
      | 'prefix_scan'
      | 'fir_convolution'
      | 'finite_difference'
    expectedArgs: number
  }
> = {
  'sparse-gemm': { label: 'Sparse GEMM (sparse-gemm)', functionName: 'sparse_gemm', expectedArgs: 2 },
  'blocked-gemm': { label: 'Blocked GEMM (blocked-gemm)', functionName: 'dense_gemm', expectedArgs: 2 },
  'dot-product': { label: 'Dot product (dot-product)', functionName: 'dot_product', expectedArgs: 2 },
  'layer-normalization': { label: 'Layer normalization (layer-normalization)', functionName: 'layer_norm', expectedArgs: 2 },
  'tree-reduction': { label: 'Tree reduction (tree-reduction)', functionName: 'tree_reduction', expectedArgs: 2 },
  'prefix-scan': { label: 'Prefix scan (prefix-scan)', functionName: 'prefix_scan', expectedArgs: 2 },
  'fir-convolution': { label: 'FIR convolution (fir-convolution)', functionName: 'fir_convolution', expectedArgs: 2 },
  'finite-difference': { label: 'Finite difference (finite-difference)', functionName: 'finite_difference', expectedArgs: 2 },
}

const FN_TO_OPERATOR: Record<string, SupportedOperatorCode> = {
  sparse_gemm: 'sparse-gemm',
  dense_gemm: 'blocked-gemm',
  dot_product: 'dot-product',
  layer_norm: 'layer-normalization',
  tree_reduction: 'tree-reduction',
  prefix_scan: 'prefix-scan',
  fir_convolution: 'fir-convolution',
  finite_difference: 'finite-difference',
}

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
      summary: 'Select or open a Python kernel file containing a supported operator function.',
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

  const operatorCode: SupportedOperatorCode | null = hasSparseHints
    ? 'sparse-gemm'
    : functionName && functionName in FN_TO_OPERATOR
      ? FN_TO_OPERATOR[functionName]
      : null

  const spec = operatorCode ? SUPPORTED_OPERATOR_REGISTRY[operatorCode] : null
  const detectedOperator = spec ? spec.label : 'Unrecognized numerical kernel'

  const executable = operatorCode !== null
  const compatibleWithBackend =
    spec !== null && functionName === spec.functionName && parameters.length === spec.expectedArgs

  const bottlenecks: string[] = []
  const opportunities: string[] = []

  const forLoops = (trimmed.match(/\bfor\s+\w+\s+in\b/g) || []).length
  if (forLoops >= 2) {
    bottlenecks.push(`Detected ${forLoops} Python loop constructs (likely interpreter-bound nested iteration).`)
    opportunities.push(
      hasSparseHints
        ? 'Replace nested Python loops with compiled SciPy CSR matrix multiplication (`A @ B` or `A.dot(B)`).'
        : 'Vectorize nested Python loops using compiled NumPy operations.',
    )
  }
  if (/\.toarray\s*\(/.test(trimmed)) {
    bottlenecks.push('Calls `.toarray()`, which may materialize dense matrices and spike memory on sparse inputs.')
    opportunities.push('Preserve CSR sparse representation end-to-end instead of converting to dense arrays.')
  }
  if (/np\.zeros\s*\(/.test(trimmed) && hasSparseHints) {
    bottlenecks.push('Allocates a dense `np.zeros` accumulator inside a sparse kernel.')
    opportunities.push('Use sparse accumulation or preallocated row-wise CSR buffers.')
  }
  if (!operatorCode) {
    opportunities.push('Supported operators: sparse-gemm, blocked-gemm, dot-product, layer-normalization, tree-reduction, prefix-scan, fir-convolution, finite-difference.')
  } else if (!compatibleWithBackend && spec) {
    bottlenecks.push(`Function signature must be \`def ${spec.functionName}(...):\` (${spec.expectedArgs} positional arguments).`)
  }

  return {
    detectedOperator,
    operatorCode,
    executable,
    compatibleWithBackend,
    functionName,
    parameters,
    bottlenecks: bottlenecks.length > 0 ? bottlenecks : ['No obvious static Python-loop bottlenecks detected.'],
    opportunities: opportunities.length > 0 ? opportunities : ['Submit to AGNES Nucleus Sampling to explore alternative optimization strategies.'],
    summary: compatibleWithBackend && spec
      ? `Compatible with AGNES OperatorLab ${spec.label} Nucleus Sampling pipeline.`
      : 'Not yet compatible with backend Nucleus Sampling generation.',
  }
}
