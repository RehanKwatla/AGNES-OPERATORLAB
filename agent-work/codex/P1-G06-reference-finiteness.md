# P1 G-06 — Reference NaN/Inf validation

## Root cause

The prior comparator calculated NaN/Inf flags only for candidate output. It did not independently reject an invalid trusted reference. This made validity depend on candidate values and left reference correctness implicit.

## Implementation

The comparator independently checks reference and candidate arrays before tolerance calculation or the empty-output path. Any reference NaN/Inf rejects the comparison, including when candidate has matching invalid values. Candidate NaN/Inf is rejected separately. Reference invalidity is included in `Comparison` and exposed in case reports as `reference_has_nan` and `reference_has_inf`; candidate flags remain separate.

## Files changed

- `backend/app/engine/verification/comparator.py`
- `backend/app/engine/runner.py`
- `backend/app/engine/schemas/__init__.py`
- `backend/tests/test_p1_output_reference_validation.py`

## Tests and evidence

Parameterized regressions cover NaN, positive infinity, and negative infinity independently in references and candidates. Tests prove matching invalid arrays never pass, finite candidates do not rescue invalid references, and large tolerances do not override finiteness checks. All passed in the 86-test focused run and the 263-test full backend run under default Docker restrictions.

## Deployment and limitations

No deployment change is needed. This change blocks correctness and speedup publication when the reference oracle returns non-finite values. Error magnitude is omitted for invalid numerical arrays.

## Verdict: PASS

Correctness cannot pass against a reference containing NaN or either sign of infinity.
