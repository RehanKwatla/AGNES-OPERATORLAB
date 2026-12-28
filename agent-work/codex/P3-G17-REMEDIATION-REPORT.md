# P3 G17 Remediation Report

**Branch:** `p3-g16-g17-g19`  
**Pre-edit HEAD:** `2cc8b7495dfd344b6f712b2cae5f4a2b49e4fb6d`  
**Status:** Implementation in progress pending full regression gates and Trae re-audit.  
**Specification:** No canonical G17 register entry was found. This report applies provisional criteria from the supplied remediation mission.

## DEF-P3-G17-01 — Outlier misclassification

### Root cause

Reliability depended on coefficient of variation alone with a cutoff of 0.5. The observed 80% spike `[1.0, 1.8, 1.0]` yielded CV about 0.4619 and was called stable. Lowering the CV threshold would not distinguish a single spike from broad, repeated variance and would change the meaning of the existing dispersion signal.

### Change

Added an independent modified z-score/MAD outlier screen at 3.5. It detects isolated and repeated extreme values, including a zero-MAD baseline where most samples are identical. With fewer than three samples, outlier count is null. CV remains as a separate broad-dispersion signal. Both are advisory and preserve raw values.

The conventional 3.5 modified-z cutoff is a robust screening convention, not a calibrated false-positive rate for small benchmark samples. The zero-MAD fallback uses a scale-aware floating point tolerance; this is documented and should be reviewed against the eventual canonical specification.

## DEF-P3-G17-02 — Raw sample retention

### Root cause

`raw_samples_retained` was hardcoded `true`, including empty samples. The run metadata call also converted absent sample arrays to `[]`, erasing the difference between missing and present-empty data.

### Change

The classifier accepts absent (`None`) versus present arrays. Retention is true only if both arrays are present and non-empty. Added `raw_samples_status` values `populated`, `partial`, `empty`, and `missing`; counts use `null` for absent and zero for empty. Retention does not imply sample validity.

## DEF-P3-G17-03 — NaN/Inf sample handling

### Root cause

Coefficient of variation silently filtered non-finite values while the reliability sample count included the original array length. This allowed a statistic over a filtered subset to be presented beside a raw count and could classify `[1, NaN, 1]` as stable.

### Change

Reliability now reports raw, finite, and invalid counts separately. A non-finite or otherwise unconvertible element invalidates that side’s CV and outlier count and adds an explicit observed signal. `summarize()` raises on non-finite benchmark samples rather than silently persisting or filtering them. Counts retain the invalid entries.

## Files changed

- `backend/app/engine/benchmarking/reliability.py` — MAD outlier detection; nullable input and truthful retention; raw/finite/invalid counts; explicit invalid signals.
- `backend/app/engine/benchmarking/statistics.py` — strict CV behavior and explicit non-finite summary rejection.
- `backend/app/services/runs.py` — preserves missing sample arrays as missing instead of converting them to empty arrays.
- `backend/tests/test_p3_reliability.py` — spike, repeated outlier, high variance, stable, insufficient sample, empty/missing/partial retention, NaN/+Inf/-Inf tests.
- `src/api/client.ts` — nullable count and additive reliability API types.
- `src/live-panels.tsx` — renders baseline identity/validity/comparability and reliability/host observations.
- `docs/P3-OBSERVABILITY-API.md` — provisional contract.

## Test evidence

Focused command (executed locally from `backend/`; Windows Python 3.14):

```text
python -m pytest -p no:cacheprovider -o addopts='' -q tests/test_p3_reliability.py tests/test_candidate_generation.py
30 passed, 0 failed, 14 warnings, 2.88s
```

Fresh full backend execution used the disposable Docker test environment described in [P3 test evidence](P3-TEST-EVIDENCE.md): 314 passed, 0 failed in 260.64s. Frontend typecheck/build and 28 existing frontend tests passed. No migration was needed for these additive JSON response fields. Independent re-audit remains pending.

## Verdict

| Defect | Local implementation verdict | Acceptance verdict |
| --- | --- | --- |
| G17-01 | Implemented; focused and full backend tests cover the original 80% spike, repeated outliers, high variance, stable and insufficient samples. | PASS for supplied provisional mission tests; canonical criteria and independent review pending. |
| G17-02 | Implemented; missing, empty, one-sided, and populated arrays covered. | PASS for supplied provisional mission tests; canonical criteria and independent review pending. |
| G17-03 | Implemented; NaN, positive infinity, negative infinity, mixed arrays, strict CV and summary rejection covered. | PASS for supplied provisional mission tests; canonical criteria and independent review pending. |

Canonical G17 criteria are absent, and no claim of official G17 acceptance is made.
