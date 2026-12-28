# P1 G-05 — Candidate output and dtype validation

## Root cause

The comparator’s empty-output fast path returned success without incorporating `dtype_ok`. Its dtype logic also allowed either float32 or float64 regardless of the configured output contract, and shape was checked only by comparing candidate to reference. That allowed empty wrong-dtype results and could accept matching but operator-invalid shapes.

## Implementation

The comparator now requires exact expected dtype and shape before the empty-output success path. The runner derives an output contract from trusted inputs: matrix multiplication output dimensions, the serialized one-element shape for scalar dot/reduction results, input-shaped operators, FIR output length, finite-difference output length, and complex128 FFT output. Baseline and candidate both pass through the same comparator and contract. Object, structured, integer, boolean, and otherwise unsupported dtypes cannot pass a floating/complex output contract. Malformed or trailing worker output remains rejected by the NPY loader.

## Files changed

- `backend/app/engine/verification/comparator.py`
- `backend/app/engine/runner.py`
- `backend/app/engine/schemas/__init__.py` (reference invalidity flags in case reports)
- `backend/tests/test_p1_output_reference_validation.py`

## Tests and evidence

The new regression module passed 16 tests covering valid empty output; empty wrong dtype; non-empty wrong dtype; object dtype; operator shape mismatch; malformed output; operator-specific FFT dtype/shape; and reference/candidate NaN, positive infinity, and negative infinity.

The full focused command passed 86 tests and the complete backend suite passed 263 tests in the default Docker security profile.

## Deployment and limitations

No deployment configuration change is required. Existing callers that intentionally return a dtype different from the configured operator contract will now fail verification; this is intentional. FFT remains complex128 per the trusted NumPy reference contract.

## Verdict: PASS

Empty outputs no longer bypass dtype checks, and both baseline and candidate outputs use the same exact operator output contract.
