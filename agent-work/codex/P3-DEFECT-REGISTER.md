# P3 Defect and Blocker Register — G16/G17/G19

| Item | State | Evidence / blocker |
| --- | --- | --- |
| G16 baseline identity and selection | VERIFIED locally | Stored source id/hash, selection reason, run-pinned source, and validity checks are tested through run API integration. |
| G16 historical comparison | VERIFIED locally | Workload/environment fingerprints and prior-run comparability are exercised through two successive run results. Pre-migration historical metadata remains null and is reported `unknown`; no history is rewritten. |
| G16 baseline expiry policy | BLOCKED | No canonical policy exists in available P3 specifications. API explicitly says `no_expiry_policy_defined`; no auto-expiry or silent replacement is claimed. |
| G17 environment capture | VERIFIED locally for available signals | Host load, CPU counts, memory readings, process counts, and optional CPU frequency are nullable observations. No claim of per-job cgroup resource accounting or thermal monitoring. |
| G17 noise classification | IMPLEMENTED BUT UNVERIFIED against canonical criteria | Stable/noisy/insufficient-data tests pass using provisional thresholds (CV 0.5, load-per-CPU 1.0, host free memory 5%). Original G17 register definition is missing; thresholds require owner confirmation. |
| G19 request-level provider usage | VERIFIED locally with mocked provider | Request id/provider/model/candidate associations and provider counts persist and aggregate; absent counts remain null. Multi-choice counts are explicitly shared at request scope. |
| G19 retries/failures | VERIFIED locally for observed outcomes | Failed probes/fallbacks and fatal provider failures are represented with unavailable usage. Retry counts are recorded where known; attempted failed-retry token usage is unknown and totals are suppressed. |
| G19 live provider behavior | IMPLEMENTED BUT UNVERIFIED | No live provider was contacted; no credential or production-provider evidence was used. |
| P3 canonical definitions | BLOCKED | Repository search found no G16/G17/G19 requirement register entries. This work is a provisional interpretation of the mission text. |
| Independent Trae review | BLOCKED / PENDING | Trae must independently test code, schema/API and adversarial/missing-provider cases on exact implementation SHA `0ec35cf2ba34e9db747b3706d94872a14fbf5391`. |
| Production/deployment readiness | NOT CLAIMED | No deployment or production database was touched. Local test evidence is not production acceptance. |

Evidence commands, environment, counts and migration details are recorded in [P3 test evidence](P3-TEST-EVIDENCE.md). Overall G16/G17/G19 acceptance remains provisional until the canonical register and independent review are available.
