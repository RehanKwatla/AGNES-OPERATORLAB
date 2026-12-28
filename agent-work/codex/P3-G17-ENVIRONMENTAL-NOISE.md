# P3 G17 — Environmental Noise and Reliability

## Scope and specification status

**Canonical G17 register definition:** not found. The policy below is a provisional interpretation of the supplied mission text. Shared baseline: `e546bbc690e2e2da0104330857c93776473a8ff4`. Implementation: `0ec35cf2ba34e9db747b3706d94872a14fbf5391`.

## Signals captured

The trusted runner records available 1/5/15 minute host load averages, host CPU count and effective CPU affinity count, `/proc/meminfo` available/total memory, `/proc/loadavg` runnable/total process counts, and CPU 0 scaling frequency when readable. Each optional observation has a nullable value and observation status; no fallback values are fabricated. These are host/container-visible observations, not per-job cgroup accounting. Thermal readings are not captured.

The API exposes observed data through `run.execution_environment` and the reliability object at `benchmark.reliability`. Raw samples remain in the existing sample fields.

## Provisional classification rule

`classify_reliability()` uses the already documented `UNSTABLE_CV = 0.5` as a dispersion signal. CV is sample standard deviation divided by median. Fewer than three samples for either side yields `insufficient_data` unless an observed adverse signal makes the result `noisy`. CV above 0.5, host load above one per effective CPU, or observed host available memory below five percent produces `noisy`; otherwise adequate low-dispersion samples produce `stable`. These thresholds are provisional and are returned with the reliability object.

Reliability is advisory. It does not rewrite raw samples, invalidate a measurement, alter `measurement_status`, numerical verification, speedup, or ranking. Load and memory observations are not proof of the candidate's individual resource pressure.

## Evidence and limitations

`backend/tests/test_p3_reliability.py` covers low-dispersion, high-dispersion/high-load, insufficient-data, and unavailable-environment cases. API tests check serialization and preservation of samples. Exact commands are in [P3 test evidence](P3-TEST-EVIDENCE.md).

**Mission-scope verdict:** implemented and locally verified under the provisional rule. Canonical thresholds are missing; host-level signals cannot establish thermal stability or isolate contention to a particular job. Treat the reliability label as an observability signal, not an acceptance proof.
