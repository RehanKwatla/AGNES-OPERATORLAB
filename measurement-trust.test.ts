import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

import {
  describeTrustState,
  deriveMeasurementTrustState,
  gateVerifiedSpeedup,
} from './src/measurement-trust.ts'
import { verifiedSpeedup } from './src/nucleus.ts'

describe('P1.3 Task I — frontend measurement trust-state policy', () => {
  it('returns MEASUREMENT_PENDING while run is queued or running', () => {
    assert.equal(deriveMeasurementTrustState({ runStatus: 'queued' }), 'MEASUREMENT_PENDING')
    assert.equal(deriveMeasurementTrustState({ runStatus: 'running', verificationStatus: 'pass', measurementVerified: true }), 'MEASUREMENT_PENDING')
  })

  it('fails closed to UNVERIFIED when trusted provenance flag is missing', () => {
    const state = deriveMeasurementTrustState({
      runStatus: 'succeeded',
      verificationStatus: 'pass',
    })
    assert.equal(state, 'UNVERIFIED')
    assert.equal(gateVerifiedSpeedup(2.5, state), null)
    assert.match(describeTrustState(state), /unverified/i)
  })

  it('returns MEASUREMENT_VERIFIED only when pass + explicit host_wall_process provenance', () => {
    const state = deriveMeasurementTrustState({
      runStatus: 'succeeded',
      verificationStatus: 'pass',
      measurementVerified: true,
      measurementMethod: 'host_wall_process',
    })
    assert.equal(state, 'MEASUREMENT_VERIFIED')
    assert.equal(gateVerifiedSpeedup(1.85, state), 1.85)
  })

  it('returns MEASUREMENT_VERIFIED when every case has verified host_wall_process provenance', () => {
    const state = deriveMeasurementTrustState({
      runStatus: 'succeeded',
      verificationStatus: 'pass',
      cases: [
        { measurement_verified: true, measurement_method: 'host_wall_process' },
        { measurement_verified: true, measurement_method: 'host_wall_process' },
      ],
    })
    assert.equal(state, 'MEASUREMENT_VERIFIED')
    assert.equal(gateVerifiedSpeedup(1.4, state), 1.4)
  })

  it('returns MEASUREMENT_FAILED when measurement_verified is false or method is untrusted', () => {
    assert.equal(
      deriveMeasurementTrustState({
        runStatus: 'succeeded',
        verificationStatus: 'pass',
        measurementVerified: false,
      }),
      'MEASUREMENT_FAILED',
    )
    assert.equal(
      deriveMeasurementTrustState({
        runStatus: 'succeeded',
        verificationStatus: 'pass',
        measurementVerified: true,
        measurementMethod: 'candidate_reported',
      }),
      'MEASUREMENT_FAILED',
    )
    assert.equal(
      deriveMeasurementTrustState({
        runStatus: 'succeeded',
        verificationStatus: 'pass',
        measurementTrustState: 'MEASUREMENT_VERIFIED',
        measurementVerified: false,
      }),
      'MEASUREMENT_FAILED',
    )
  })

  it('withholds invalid, non-finite, or non-positive speedup even when verified', () => {
    assert.equal(gateVerifiedSpeedup(null, 'MEASUREMENT_VERIFIED'), null)
    assert.equal(gateVerifiedSpeedup(Number.NaN, 'MEASUREMENT_VERIFIED'), null)
    assert.equal(gateVerifiedSpeedup(Number.POSITIVE_INFINITY, 'MEASUREMENT_VERIFIED'), null)
    assert.equal(gateVerifiedSpeedup(0, 'MEASUREMENT_VERIFIED'), null)
    assert.equal(gateVerifiedSpeedup(-1.2, 'MEASUREMENT_VERIFIED'), null)
  })

  it('gates Nucleus candidate verifiedSpeedup on measurement provenance flags when present', () => {
    const base = {
      candidate_id: 'cand-1',
      generation_status: 'succeeded',
      validation_status: 'valid',
      is_duplicate: false,
    }
    assert.equal(
      verifiedSpeedup({
        ...base,
        evaluation: { execution_status: 'succeeded', verification_status: 'pass', speedup: 3.0, rank: 1, measurement_verified: false },
      }),
      null,
    )
    assert.equal(
      verifiedSpeedup({
        ...base,
        evaluation: { execution_status: 'succeeded', verification_status: 'pass', speedup: 3.0, rank: 1, measurement_trust_state: 'UNVERIFIED' },
      }),
      null,
    )
    assert.equal(
      verifiedSpeedup({
        ...base,
        evaluation: { execution_status: 'succeeded', verification_status: 'pass', speedup: 3.0, rank: 1, measurement_verified: true, measurement_trust_state: 'MEASUREMENT_VERIFIED' },
      }),
      3.0,
    )
    assert.equal(
      verifiedSpeedup({
        ...base,
        evaluation: { execution_status: 'succeeded', verification_status: 'pass', speedup: 3.0, rank: 1, measurement_status: 'MEASUREMENT_FAILED' },
      }),
      null,
    )
    assert.equal(
      verifiedSpeedup({
        ...base,
        evaluation: { execution_status: 'succeeded', verification_status: 'pass', speedup: 3.0, rank: 1, measurement_verified: true, measurement_status: 'MEASUREMENT_VERIFIED' },
      }),
      3.0,
    )
  })

  it('honors backend b2492fc measurement_status and fails closed when status labels conflict', () => {
    assert.equal(
      deriveMeasurementTrustState({
        runStatus: 'succeeded',
        verificationStatus: 'pass',
        measurementStatus: 'MEASUREMENT_VERIFIED',
        measurementVerified: true,
      }),
      'MEASUREMENT_VERIFIED',
    )
    assert.equal(
      deriveMeasurementTrustState({
        runStatus: 'succeeded',
        verificationStatus: 'pass',
        measurementStatus: 'MEASUREMENT_FAILED',
        measurementVerified: true,
      }),
      'MEASUREMENT_FAILED',
    )
    assert.equal(
      deriveMeasurementTrustState({
        runStatus: 'succeeded',
        verificationStatus: 'pass',
        measurementStatus: 'MEASUREMENT_VERIFIED',
        measurementTrustState: 'UNVERIFIED',
        measurementVerified: true,
      }),
      'MEASUREMENT_FAILED',
    )
  })
})
