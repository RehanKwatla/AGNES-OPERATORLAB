/**
 * Frontend benchmark trust-state policy (P1.3 Task I).
 *
 * Fail-closed speedup publication: a speedup is displayed as verified ONLY when
 * numerical verification passed AND parent-owned measurement provenance is
 * explicitly confirmed (`measurement_verified === true`).
 *
 * Missing or unconfirmed provenance is treated as UNVERIFIED and suppresses
 * speedup claims rather than falling back to untrusted timings.
 */

export type MeasurementTrustState =
  | 'UNVERIFIED'
  | 'MEASUREMENT_PENDING'
  | 'MEASUREMENT_VERIFIED'
  | 'MEASUREMENT_FAILED'

export interface BenchmarkTrustInput {
  runStatus?: string | null
  verificationStatus?: string | null
  measurementVerified?: boolean | null
  measurementStatus?: string | null
  measurementTrustState?: string | null
  measurementMethod?: string | null
  cases?: Array<Record<string, unknown>> | null
}

const VALID_TRUST_STATES = new Set<MeasurementTrustState>([
  'UNVERIFIED',
  'MEASUREMENT_PENDING',
  'MEASUREMENT_VERIFIED',
  'MEASUREMENT_FAILED',
])

export function deriveMeasurementTrustState(input: BenchmarkTrustInput): MeasurementTrustState {
  const runStatus = input.runStatus ?? null
  const verificationStatus = input.verificationStatus ?? null

  if (runStatus === 'queued' || runStatus === 'running') {
    return 'MEASUREMENT_PENDING'
  }

  const canonical = input.measurementStatus
  const legacy = input.measurementTrustState
  if (canonical != null && legacy != null && canonical !== legacy) return 'MEASUREMENT_FAILED'
  const explicitValue = canonical ?? legacy
  if (
    typeof explicitValue === 'string' &&
    VALID_TRUST_STATES.has(explicitValue as MeasurementTrustState)
  ) {
    const explicit = explicitValue as MeasurementTrustState
    if (explicit === 'MEASUREMENT_VERIFIED') {
      // Never honor an explicit verified label if verification failed or provenance flag contradicts it.
      if (verificationStatus !== 'pass' || input.measurementVerified === false) {
        return 'MEASUREMENT_FAILED'
      }
      return 'MEASUREMENT_VERIFIED'
    }
    return explicit
  }

  if (runStatus === 'failed' || verificationStatus === 'fail' || verificationStatus === 'error') {
    return 'MEASUREMENT_FAILED'
  }

  if (verificationStatus !== 'pass') {
    return 'UNVERIFIED'
  }

  if (input.measurementVerified === false) {
    return 'MEASUREMENT_FAILED'
  }

  const hasExplicitFlag = input.measurementVerified === true
  const cases = Array.isArray(input.cases) ? input.cases : []
  const allCasesVerified =
    cases.length > 0 &&
    cases.every(
      c => c.measurement_verified === true && c.measurement_method === 'host_wall_process',
    )

  if (hasExplicitFlag) {
    if (input.measurementMethod && input.measurementMethod !== 'host_wall_process') {
      return 'MEASUREMENT_FAILED'
    }
    return 'MEASUREMENT_VERIFIED'
  }

  if (allCasesVerified) {
    return 'MEASUREMENT_VERIFIED'
  }

  // Fail closed when the backend response omits trusted measurement provenance.
  return 'UNVERIFIED'
}

export function gateVerifiedSpeedup(
  speedup: number | null | undefined,
  trustState: MeasurementTrustState,
): number | null {
  if (trustState !== 'MEASUREMENT_VERIFIED') return null
  if (typeof speedup !== 'number' || !Number.isFinite(speedup) || speedup <= 0) return null
  return speedup
}

export function describeTrustState(trustState: MeasurementTrustState): string {
  switch (trustState) {
    case 'MEASUREMENT_VERIFIED':
      return 'Trusted parent measurement verified'
    case 'MEASUREMENT_PENDING':
      return 'Measurement pending'
    case 'MEASUREMENT_FAILED':
      return 'Withheld (measurement or verification failed)'
    case 'UNVERIFIED':
    default:
      return 'Withheld (trusted measurement provenance unverified)'
  }
}
