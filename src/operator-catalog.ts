export type OperatorTier = 'generation_enabled' | 'executable_only' | 'catalog_only'

export interface OperatorCatalogEntry {
  id: string
  code: string
  name: string
  category: string
  summary: string
  tag: string
  symbol: string
  complexity: string
  executable: boolean
  generation_enabled: boolean
  generation_disabled_reason: string | null
}

/**
 * Fallback catalogue synchronized 1:1 with:
 * - backend/app/core/catalog.py (15 operators, 9 executable)
 * - backend/app/core/capabilities.py (8 generation-enabled; radix-4-fft excluded)
 *
 * When the live backend responds to GET /api/v1/operators, the API response
 * is the authoritative source of truth.
 */
export const AUTHORITATIVE_OPERATOR_CATALOG: OperatorCatalogEntry[] = [
  {
    id: 'op-blocked-gemm',
    code: 'blocked-gemm',
    name: 'Blocked GEMM',
    category: 'Matrix',
    summary: 'Cache-aware dense matrix multiplication',
    tag: 'MATRIX · O(n³)',
    symbol: '▦',
    complexity: 'O(n^3)',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-sparse-gemm',
    code: 'sparse-gemm',
    name: 'Sparse GEMM',
    category: 'Matrix',
    summary: 'Sparse matrix multiplication in CSR format',
    tag: 'SPARSE · CSR',
    symbol: '▤',
    complexity: 'SpGEMM',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-batched-gemm',
    code: 'batched-gemm',
    name: 'Batched GEMM',
    category: 'Matrix',
    summary: 'Grouped matrix products across batches',
    tag: 'BATCH · GPU',
    symbol: '▧',
    complexity: 'O(n^3)',
    executable: false,
    generation_enabled: false,
    generation_disabled_reason: 'Catalog only: no backend sandbox runner is registered for Batched GEMM.',
  },
  {
    id: 'op-tiled-attention',
    code: 'tiled-attention',
    name: 'Tiled attention',
    category: 'Neural',
    summary: 'Memory-efficient scaled dot product',
    tag: 'NEURAL · GPU',
    symbol: '◈',
    complexity: 'Attention',
    executable: false,
    generation_enabled: false,
    generation_disabled_reason: 'Catalog only: no backend sandbox runner is registered for Tiled attention.',
  },
  {
    id: 'op-flash-attention',
    code: 'flash-attention',
    name: 'Flash attention',
    category: 'Neural',
    summary: 'Fused attention with tiled memory access',
    tag: 'NEURAL · FUSED',
    symbol: '◉',
    complexity: 'Attention',
    executable: false,
    generation_enabled: false,
    generation_disabled_reason: 'Catalog only: no backend sandbox runner is registered for Flash attention.',
  },
  {
    id: 'op-layer-normalization',
    code: 'layer-normalization',
    name: 'Layer normalization',
    category: 'Neural',
    summary: 'Stable normalization across feature axes',
    tag: 'NEURAL · VECTOR',
    symbol: '⊙',
    complexity: 'O(n)',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-radix-4-fft',
    code: 'radix-4-fft',
    name: 'Radix-4 FFT',
    category: 'Signal',
    summary: 'Fast Fourier transform (arbitrary N vs numpy.fft.fft)',
    tag: 'SIGNAL · O(n log n)',
    symbol: '⌁',
    complexity: 'O(n log n)',
    executable: true,
    generation_enabled: false,
    generation_disabled_reason: 'Executable in sandbox, but AI candidate generation is intentionally disabled for radix-4-fft.',
  },
  {
    id: 'op-fft-2d',
    code: 'fft-2d',
    name: '2D FFT',
    category: 'Signal',
    summary: 'Separable transform for image workloads',
    tag: 'SIGNAL · 2D',
    symbol: '▦',
    complexity: 'O(n log n)',
    executable: false,
    generation_enabled: false,
    generation_disabled_reason: 'Catalog only: no backend sandbox runner is registered for 2D FFT.',
  },
  {
    id: 'op-fir-convolution',
    code: 'fir-convolution',
    name: 'FIR convolution',
    category: 'Signal',
    summary: 'Windowed finite impulse response filter',
    tag: 'SIGNAL · FIR',
    symbol: '∿',
    complexity: 'O(n)',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-tree-reduction',
    code: 'tree-reduction',
    name: 'Tree reduction',
    category: 'Vector',
    summary: 'Parallel reduction with stable accumulation',
    tag: 'VECTOR · SIMD',
    symbol: '⊞',
    complexity: 'O(n)',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-prefix-scan',
    code: 'prefix-scan',
    name: 'Prefix scan',
    category: 'Vector',
    summary: 'Parallel inclusive and exclusive scan',
    tag: 'VECTOR · SCAN',
    symbol: '⇶',
    complexity: 'O(n)',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-dot-product',
    code: 'dot-product',
    name: 'Dot product',
    category: 'Vector',
    summary: 'Fused multiply and accumulate reduction',
    tag: 'VECTOR · FMA',
    symbol: '·',
    complexity: 'O(n)',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-stencil-3d',
    code: 'stencil-3d',
    name: 'Stencil 3D',
    category: 'Stencil',
    summary: 'Local neighborhood updates on a grid',
    tag: 'STENCIL · 3D',
    symbol: '▧',
    complexity: 'O(n)',
    executable: false,
    generation_enabled: false,
    generation_disabled_reason: 'Catalog only: no backend sandbox runner is registered for Stencil 3D.',
  },
  {
    id: 'op-finite-difference',
    code: 'finite-difference',
    name: 'Finite difference',
    category: 'Stencil',
    summary: 'Grid-based derivatives with fixed spacing',
    tag: 'STENCIL · PDE',
    symbol: '▥',
    complexity: 'O(n)',
    executable: true,
    generation_enabled: true,
    generation_disabled_reason: null,
  },
  {
    id: 'op-laplacian-3d',
    code: 'laplacian-3d',
    name: 'Laplacian 3D',
    category: 'Stencil',
    summary: '3D second derivative over a voxel grid',
    tag: 'STENCIL · 3D',
    symbol: '▦',
    complexity: 'O(n)',
    executable: false,
    generation_enabled: false,
    generation_disabled_reason: 'Catalog only: no backend sandbox runner is registered for Laplacian 3D.',
  },
]

const GENERATION_ENABLED_CODES = new Set(
  AUTHORITATIVE_OPERATOR_CATALOG.filter(op => op.generation_enabled).map(op => op.code),
)

export interface OperatorLike {
  code: string
  name: string
  executable: boolean
  generation_enabled?: boolean
  generation_disabled_reason?: string | null
}

export function isGenerationEnabled(op: OperatorLike | null | undefined): boolean {
  if (!op) return false
  if (typeof op.generation_enabled === 'boolean') return op.executable && op.generation_enabled
  return op.executable && GENERATION_ENABLED_CODES.has(op.code)
}

export function classifyOperator(op: OperatorLike): {
  tier: OperatorTier
  label: string
  reason: string
} {
  if (!op.executable) {
    return {
      tier: 'catalog_only',
      label: 'catalog only',
      reason:
        op.generation_disabled_reason ??
        `Catalog only: no backend sandbox runner is registered for ${op.name}.`,
    }
  }
  if (isGenerationEnabled(op)) {
    return {
      tier: 'generation_enabled',
      label: 'executable · AI enabled',
      reason: 'Executable in the backend sandbox and enabled for AI candidate generation.',
    }
  }
  return {
    tier: 'executable_only',
    label: 'executable · gen disabled',
    reason:
      op.generation_disabled_reason ??
      `Executable in the backend sandbox, but AI candidate generation is disabled for ${op.code}.`,
  }
}

export function defaultSourceForOperator(code: string | undefined): string {
  switch (code) {
    case 'blocked-gemm':
      return 'def dense_gemm(A, B):\n    return A @ B\n'
    case 'dot-product':
      return 'import numpy as np\n\ndef dot_product(a, b):\n    return np.dot(a, b)\n'
    case 'layer-normalization':
      return 'import numpy as np\n\ndef layer_norm(x, eps):\n    mean = np.mean(x)\n    variance = np.mean((x - mean) ** 2)\n    return (x - mean) / np.sqrt(variance + eps)\n'
    case 'tree-reduction':
      return 'import numpy as np\n\ndef tree_reduction(values, _unused=None):\n    return np.sum(values)\n'
    case 'prefix-scan':
      return 'import numpy as np\n\ndef prefix_scan(values, _unused=None):\n    return np.cumsum(values)\n'
    case 'fir-convolution':
      return "import numpy as np\n\ndef fir_convolution(signal, kernel):\n    return np.convolve(signal, kernel, mode='same')\n"
    case 'finite-difference':
      return 'import numpy as np\n\ndef finite_difference(values, _unused=None):\n    arr = np.asarray(values)\n    return (arr[2:] - arr[:-2]) * 0.5\n'
    case 'radix-4-fft':
      return 'import numpy as np\n\ndef radix4_fft(values, _unused=None):\n    return np.fft.fft(values)\n'
    case 'sparse-gemm':
      return 'def sparse_gemm(A, B):\n    return A @ B\n'
    default:
      return ''
  }
}

export function resolveDemoBaselineSource(
  operatorCode: string | undefined,
  submitted?: unknown,
): { filename: string; content: string; origin: 'upload' | 'editor' | 'builtin' } {
  if (submitted && typeof submitted === 'object') {
    const candidate = submitted as { filename?: unknown; content?: unknown; origin?: unknown }
    if (typeof candidate.content === 'string' && candidate.content.trim()) {
      const origin = candidate.origin === 'upload' || candidate.origin === 'editor' ? candidate.origin : 'editor'
      const filename = typeof candidate.filename === 'string' && candidate.filename.trim() ? candidate.filename : 'baseline.py'
      return { filename, content: candidate.content, origin }
    }
  }
  return {
    filename: 'baseline.py',
    content: defaultSourceForOperator(operatorCode),
    origin: 'builtin',
  }
}

export const ALLOWED_SOURCE_EXTENSIONS = ['.py', '.txt'] as const
export const MAX_SOURCE_LENGTH = 200_000

export function validateSourceFile(
  file: { name: string; size?: number },
  content: string,
): { ok: true } | { ok: false; error: string } {
  const lower = file.name.trim().toLowerCase()
  if (!ALLOWED_SOURCE_EXTENSIONS.some(ext => lower.endsWith(ext))) {
    return { ok: false, error: 'Only .py and .txt source files are accepted.' }
  }
  if (typeof file.size === 'number' && file.size > MAX_SOURCE_LENGTH * 4) {
    return { ok: false, error: 'Source file exceeds the maximum allowed upload size.' }
  }
  if (content.includes('\0')) {
    return { ok: false, error: 'Binary files cannot be uploaded as Python source.' }
  }
  if (!content.trim()) {
    return { ok: false, error: 'The source file is empty.' }
  }
  if (content.length > MAX_SOURCE_LENGTH) {
    return { ok: false, error: 'Source files must be at most 200,000 characters.' }
  }
  return { ok: true }
}

export type HydratedReviewDecision = 'awaiting' | 'approved' | 'rejected' | 'stale' | 'unknown'

export interface BackendReviewStatus {
  source_id: string
  decision: 'pending' | 'approved' | 'rejected' | 'stale'
  approval_valid: boolean
  invalidation_reason: string | null
  approved_by_user_id?: string | null
  approved_at?: string | null
}

export interface HydratedReviewState {
  source_id: string
  decision: HydratedReviewDecision
  reviewer: string | null
  invalidationReason: string | null
  loading: boolean
  error: string | null
}

export function mapBackendReviewStatus(status: BackendReviewStatus): HydratedReviewState {
  if (status.decision === 'approved' && status.approval_valid) {
    return {
      source_id: status.source_id,
      decision: 'approved',
      reviewer: status.approved_by_user_id ?? null,
      invalidationReason: null,
      loading: false,
      error: null,
    }
  }
  if (status.decision === 'rejected') {
    return {
      source_id: status.source_id,
      decision: 'rejected',
      reviewer: status.approved_by_user_id ?? null,
      invalidationReason: null,
      loading: false,
      error: null,
    }
  }
  if (status.decision === 'stale' || (status.decision === 'approved' && !status.approval_valid)) {
    return {
      source_id: status.source_id,
      decision: 'stale',
      reviewer: status.approved_by_user_id ?? null,
      invalidationReason:
        status.invalidation_reason ?? 'Approval is no longer valid and must be reviewed again.',
      loading: false,
      error: null,
    }
  }
  return {
    source_id: status.source_id,
    decision: 'awaiting',
    reviewer: null,
    invalidationReason: null,
    loading: false,
    error: null,
  }
}

export function emptyReviewState(sourceId = '', loading = false): HydratedReviewState {
  return {
    source_id: sourceId,
    decision: 'awaiting',
    reviewer: null,
    invalidationReason: null,
    loading,
    error: null,
  }
}
