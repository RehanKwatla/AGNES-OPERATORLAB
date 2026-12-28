export type TourPage =
  | 'Operator Workspace'
  | 'AI Analysis'
  | 'Optimization Workspace'
  | 'Verification Center'
  | 'Benchmark Lab'

export type TourPlacement = 'top' | 'bottom' | 'left' | 'right'

export type OnboardingTourStatus = 'pending' | 'completed' | 'dismissed'

export interface TourStep {
  id: string
  sectionLabel: string
  page: TourPage
  selectors: string[]
  title: string
  description: string
  placement: TourPlacement
  nextLabel?: string
}

export const DEMO_TOUR_STORAGE_KEY = 'operatorlab-onboarding-tour:demo'

export function userTourStorageKey(userId: string): string {
  return `operatorlab-onboarding-tour:user:${userId}`
}

export const ONBOARDING_TOUR_STEPS: readonly TourStep[] = [
  {
    id: 'operator-workspace',
    sectionLabel: 'Operator Workspace',
    page: 'Operator Workspace',
    selectors: ['[data-tour="operator-workspace"]', '.operator-layout'],
    title: 'Configure your numerical workload',
    description:
      'Upload or write your numerical code, select an operator, and configure input dimensions, sparsity and numerical tolerance.',
    placement: 'bottom',
  },
  {
    id: 'ai-analysis',
    sectionLabel: 'Agnes AI Analysis',
    page: 'AI Analysis',
    selectors: ['[data-tour="ai-analysis-controls"]', '.heading-actions'],
    title: 'Discover smarter implementations',
    description:
      'Agnes AI analyzes your code and generates alternative implementations with different optimization strategies.',
    placement: 'bottom',
  },
  {
    id: 'candidate-comparison',
    sectionLabel: 'Candidate Comparison',
    page: 'Optimization Workspace',
    selectors: ['[data-tour="candidate-comparison"]', '.code-compare'],
    title: 'Compare and approve',
    description:
      'Explore generated candidates, compare their implementation strategies and approve the code you want to evaluate.',
    placement: 'bottom',
  },
  {
    id: 'numerical-verification',
    sectionLabel: 'Numerical Verification',
    page: 'Verification Center',
    selectors: ['[data-tour="numerical-verification"]', '.verify-summary'],
    title: 'Verify before you trust',
    description:
      'Execute approved candidates and compare their outputs against trusted NumPy or SciPy references. Incorrect implementations cannot qualify as verified optimizations.',
    placement: 'bottom',
  },
  {
    id: 'benchmark-results',
    sectionLabel: 'Benchmark Results',
    page: 'Benchmark Lab',
    selectors: ['[data-tour="benchmark-results"]', '.benchmark-metrics'],
    title: 'Measure real performance',
    description:
      'Compare execution latency, numerical accuracy and memory usage to identify the fastest eligible verified implementation.',
    placement: 'bottom',
    nextLabel: 'Start optimizing',
  },
] as const
