# AGNES OperatorLab — Nucleus Sampling (Top-p) Implementation Audit & Validation Report

**Audit Date:** 2026-12-28  
**Role:** Senior AI/ML Engineer, LLM Research Engineer & Software Architect  
**Target Configuration:** `n = 5`, `top_p = 0.9`, `temperature = 0.7`, `max_tokens = 1024`  
**Environment:** Windows (Python 3.14, pytest), no live `AGNES_API_KEY`, PostgreSQL `localhost:5432` auth rejected.

---

## 1. Executive Summary

**Critical Architectural Finding:** AGNES OperatorLab **does not implement a local token-logit Nucleus Sampler**. A full repository search (`git grep -i "softmax\|logits\|cumsum\|top_k\|seed"`) confirmed zero local probability/logit sampling code; the only `seed` reference in the candidate pipeline is `experiment.seed` for deterministic matrix input generation. Instead, AGNES OperatorLab delegates token-level Nucleus Sampling to an external OpenAI-compatible HTTP provider (`/chat/completions`) via [agnes_client.py](file:///d:/codered/backend/app/ai/agnes_client.py), passing `temperature`, `top_p`, `max_tokens`, and `n` in the JSON payload.

Consequently:
- **Client-side orchestration, parameter validation, fallback, AST validation, deduplication, correctness-first ranking, and operator propagation:** **AUDITED, FIXED, & PASS (67/67 non-DB/non-POSIX tests passing)**.
- **Server-side token-level math (stable softmax, descending sort, cumsum, threshold retention, renormalization, seeded sampling):** **NOT VERIFIABLE CLIENT-SIDE** because raw logits and sampling RNG state are opaque behind the external HTTP API.
- **Overall Release Readiness Verdict:** **`READY WITH RISKS` (Client-side logic hardened; requires live Agnes API smoke test + Linux/Postgres E2E run before final evaluation).**

---

## 2. Existing Implementation Analysis

| Layer | File | Responsibility |
|---|---|---|
| Provider HTTP Client | [agnes_client.py](file:///d:/codered/backend/app/ai/agnes_client.py) | Validates sampling params, sends `/chat/completions` payload with `temperature`, `top_p`, `max_tokens`, `n`, implements controlled fallback when `n` is rejected or under-delivered. |
| Retry / Error Handling | [error_handler.py](file:///d:/codered/backend/app/ai/error_handler.py) | Retries `httpx.TimeoutException`, HTTP `429`, and HTTP `5xx` (3 attempts with exponential backoff + jitter). |
| Candidate Orchestrator | [candidate_generator.py](file:///d:/codered/backend/app/ai/candidate_generator.py) | Checks capability support, selects operator prompt, invokes `generate_completions()`, parses responses, runs AST validation & deduplication, builds `CandidateBatch`. |
| Parser & Validator | [response_parser.py](file:///d:/codered/backend/app/ai/response_parser.py) | Extracts JSON/fenced Python payload, validates syntax + function name + arity via `ast.parse()`, computes raw & AST-normalized SHA-256 hashes. |
| Request/Response Schemas | [schemas.py](file:///d:/codered/backend/app/ai/schemas.py) | Locks `num_candidates: Literal[5]`, defaults `top_p=0.9`, `temperature=0.7`, `max_tokens=1024`, `extra="forbid"`. |
| Capability Registry | [capabilities.py](file:///d:/codered/backend/app/core/capabilities.py) | Enables Nucleus Sampling for 4 operators: `sparse-gemm`, `blocked-gemm`, `dot-product`, `layer-normalization`. |
| Batch Service & Gate | [candidates.py](file:///d:/codered/backend/app/services/candidates.py) | Enforces feature flag, execution policy, `409 batch_in_progress` lock, sandbox evaluation, and strict correctness-first ranking. |

---

## 3. Mathematical Correctness Assessment

Because token sampling executes **inside the external Agnes LLM API**, this repository cannot inspect or enforce the provider's internal math:

| Step | Requirement | Status in AGNES OperatorLab |
|---|---|---|
| 1 | Temperature-scaled stable softmax (`z - max(z)` before `exp`) | **Server-side opaque** (cannot verify without provider logits/source) |
| 2 | Sort candidate tokens by descending probability | **Server-side opaque** |
| 3 | Calculate cumulative probability | **Server-side opaque** |
| 4 | Retain smallest set reaching/exceeding `top_p` (including threshold-crossing token) | **Server-side opaque** |
| 5 | Renormalize retained probabilities to sum to 1 | **Server-side opaque** |
| 6 | Sample from resulting distribution (with optional RNG seed) | **Server-side opaque** (no `seed` field sent to `/chat/completions`) |

**What IS mathematically/structurally verified client-side:**
- `temperature` and `top_p` are strictly finite real numbers (`math.isfinite`) within valid domains (`[0.0, 2.0]` and `(0.0, 1.0]`).
- Exact parameter values (`temperature=0.7`, `top_p=0.9`, `max_tokens=1024`, `n=5`) are serialized without rounding/mutation into the HTTP JSON request.
- AST-normalized deduplication guarantees structurally identical candidates (comments/whitespace only) are never double-counted or benchmarked twice.
- Correctness-first ranking strictly orders passing candidates by `(candidate_median_seconds, max_abs_error)` and withholds `speedup`/`rank` on any unverified or failing candidate.

---

## 4. Configuration Validation

| Parameter | Schema Default (`CandidateGenerationRequest`) | Runtime Guard (`validate_sampling_params`) | Result |
|---|---|---|---|
| `n` / `num_candidates` | `Literal[5]` (default `5`) | `int`, not `bool`, `1 <= n <= 10` | **PASS** |
| `top_p` | `0.9` (`0.0 < top_p <= 1.0`) | `int\|float`, not `bool`, `math.isfinite`, `0.0 < top_p <= 1.0` | **PASS** |
| `temperature` | `0.7` (`0.0 <= temperature <= 2.0`) | `int\|float`, not `bool`, `math.isfinite`, `0.0 <= temperature <= 2.0` | **PASS** |
| `max_tokens` | `1024` (`64 <= max_tokens <= 4096`) | `int`, not `bool`, `1 <= max_tokens <= 8192` | **PASS** |
| Extra unknown fields | `ConfigDict(extra="forbid")` | N/A | **PASS** |

*Note:* Minor intentional range mismatch: `CandidateGenerationRequest` enforces tighter API bounds (`max_tokens ∈ [64, 4096]`, `n == 5`) while lower-level `validate_sampling_params()` allows broader internal calls (`max_tokens ∈ [1, 8192]`, `n ∈ [1, 10]`).

---

## 5. Edge-Case Testing Results

Executed in [test_nucleus_sampling_audit.py](file:///d:/codered/backend/tests/test_nucleus_sampling_audit.py):

- **Valid boundaries:** `(0.7, 0.9, 1024, 5)`, `(0.0, 1.0, 1024, 5)`, `(0.0, 1e-6, 1, 1)`, `(2.0, 1.0, 8192, 10)` → **PASS**
- **Invalid/extreme values rejected with `422 invalid_sampling_params`:**
  - `temperature`: `-0.01`, `2.01`, `NaN`, `+inf`, `-inf`, `True`, `None`, `"0.7"` → **PASS**
  - `top_p`: `0.0`, `-0.5`, `1.01`, `NaN`, `+inf`, `False`, `None` → **PASS**
  - `max_tokens`: `0`, `8193`, `True`, `1024.5` → **PASS**
  - `n`: `0`, `11`, `True` → **PASS**
- **Schema rejections:** extra unexpected field, `top_p=NaN`, `temperature=inf` → **PASS**
- **Partial choice count fallback (`2` choices returned for `n=5`):** triggers 3 top-up fallback calls, `fallback_used=True`, total `5` choices → **PASS** *(bug fixed in this audit)*
- **Unsupported `n` HTTP 400 fallback:** triggers 5 single requests after 1 rejected probe, `fallback_used=True`, total `5` choices → **PASS**
- **Logit-level edge cases** (equal probabilities, single token, zero/negative probs, NaN/Inf logits, empty distribution, seeded RNG reproducibility): **NOT APPLICABLE / UNVERIFIABLE** client-side (no local logit sampler exists).

---

## 6. Integration Testing Results

- **All 4 supported operators verified through `generate_candidates()`** (`sparse-gemm`, `blocked-gemm`, `dot-product`, `layer-normalization`):
  - Exact entry point matching (`sparse_gemm`, `dense_gemm`, `dot_product`, `layer_norm`) → **PASS**
  - Payload propagation of `n=5, top_p=0.9, temperature=0.7, max_tokens=1024` → **PASS**
  - `generation_status == "succeeded"`, `unique_candidates == 5` → **PASS**
- **Full-stack DB + POSIX sandbox E2E tests:** **BLOCKED on native Windows** (details in Section 10).

---

## 7. Performance Analysis

Measured client-side overhead (`generate_candidates` including dispatch, JSON parsing, AST validation, and SHA-256/AST deduplication for `n=5` over mocked HTTP transport, `warmup=1`, `iters=20`, Python 3.14):

- **Median latency:** `2.666 ms`
- **Min / Max latency:** `2.231 ms` / `3.864 ms`
- **Peak traced memory (`tracemalloc`):** `245.8 KB`

*Note:* Real end-to-end latency in production will be dominated by external LLM HTTP inference time (typically seconds), not client-side processing.

---

## 8. Bugs Identified

| # | Severity | Location | Description | Status |
|---|---|---|---|---|
| 1 | **Medium** | [agnes_client.py](file:///d:/codered/backend/app/ai/agnes_client.py#L203-L206) | If provider returned `2`, `3`, or `4` choices for `n=5` (`1 < len(choices) < n`), no fallback ran and batch silently returned fewer than 5 choices with `fallback_used=False`. | **Fixed** |
| 2 | **Medium** | [agnes_client.py](file:///d:/codered/backend/app/ai/agnes_client.py#L39-L63) | `validate_sampling_params()` lacked explicit `isinstance(..., (int, float))` and `math.isfinite()` checks, causing `TypeError` on `None`/string inputs instead of `AppError(422)`. | **Fixed** |
| 3 | **Medium** | [candidates.py](file:///d:/codered/backend/app/services/candidates.py#L200-L206) | Unsupported-operator error message was hardcoded as `"Supported: sparse-gemm, dot-product."` despite 4 enabled operators. | **Fixed** |
| 4 | **Medium** | [candidates.py](file:///d:/codered/backend/app/services/candidates.py#L415) | Default oracle fallback string was hardcoded as `"scipy.sparse.csr_matrix multiplication"` even for non-sparse operators. | **Fixed** |
| 5 | **Low** | [candidates.py](file:///d:/codered/backend/app/services/candidates.py#L308) | `run_candidate_batch_pipeline()` hardcoded `num_candidates=5` instead of reading `cfg.get("num_candidates", 5)`. | **Fixed** |
| 6 | **Low** | [candidate_generator.py](file:///d:/codered/backend/app/ai/candidate_generator.py#L139-L140) | `completion_tokens` is intentionally `None` on all candidates when `len(choices) > 1` to avoid fabricating per-choice counts (leaves batch total unpersisted). | Documented (by design) |
| 7 | **Low** | [capabilities.py](file:///d:/codered/backend/app/core/capabilities.py) | Incoming remote commits bring executable backend operators to 9, while Nucleus Sampling supports 4. | Open (scope gap) |

---

## 9. Fixes Implemented

Exact files modified/added:
1. [backend/app/ai/agnes_client.py](file:///d:/codered/backend/app/ai/agnes_client.py) — added `math.isfinite` + `isinstance(..., (int, float))` checks in `validate_sampling_params()`; changed `if len(choices) == 1:` to `if 0 < len(choices) < n:` with `remaining = n - len(choices)`.
2. [backend/app/services/candidates.py](file:///d:/codered/backend/app/services/candidates.py) — dynamic `generation_supported_operators()` in error message; dynamic `get_capability(batch.operator_code).reference_description` oracle fallback; read `int(cfg.get("num_candidates", 5))`.
3. [backend/tests/test_nucleus_sampling_audit.py](file:///d:/codered/backend/tests/test_nucleus_sampling_audit.py) *(new)* — comprehensive unit, boundary, edge-case, fallback regression, operator propagation, and overhead tests.

---

## 10. Regression Test Results

Commands executed and actual results:

1. **`python -m pytest -q`** *(full baseline on native Windows)*
   - **Interrupted during collection (4 errors):** `tests/test_api.py`, `tests/test_candidate_api_and_jobs.py`, `tests/test_engine.py`, `tests/test_mcp.py` failed with `ModuleNotFoundError: No module named 'resource'` (POSIX-only import in `backend/app/engine/sandbox.py:3`).
2. **`python -m pytest -q tests/test_nucleus_sampling_audit.py tests/test_candidate_generation.py tests/test_agnes.py tests/test_analysis_quality.py`**
   - **51 passed, 0 failed.**
3. **`python -m pytest -q tests/test_intelligent_analysis.py tests/test_phase3_5_evaluation.py tests/test_phase3_intelligence.py tests/test_phase4_dot_product.py tests/test_phase5_layer_norm.py -k "not api and not e2e"`**
   - **16 passed, 0 failed.**
4. **Skipped / Environment-blocked DB tests (5 errors on initial run):**
   - `test_analysis_code_api_requires_auth_and_works`
   - `test_intelligence_api_invalid_and_non_owner_ids`
   - `test_intelligence_api_auth_and_mcp_tool`
   - `test_e2e_dot_product_batch_db_sandbox_verification_and_intelligence`
   - `test_e2e_layer_norm_batch_db_sandbox_verification_and_ranking`
   - Cause: `psycopg.OperationalError: FATAL: password authentication failed for user "operatorlab"` on `localhost:5432`.
5. **Non-blocking environment warnings:** `PytestDeprecationWarning` (`asyncio_default_fixture_loop_scope` unset), `PytestRemovedIn10Warning` (`anyio` / `CallSpec2`), and `DeprecationWarning` (`langsmith` / `asyncio.iscoroutinefunction`). None are defects in AGNES OperatorLab code.

---

## 11. Remaining Risks

1. **Live Agnes API unverified (`AGNES_API_KEY` unset):** Must execute at least one live `n=5, top_p=0.9, temperature=0.7` batch to confirm real provider support for `n`, `top_p`, JSON adherence, and `usage` fields.
2. **External sampling opacity:** Token-level softmax stability, nucleus truncation, renormalization, and RNG seed reproducibility are owned by the upstream LLM provider, not this repo.
3. **No Linux/PostgreSQL E2E run in this Windows session:** Run the full `pytest` suite inside Docker or WSL2 Ubuntu (with a running Postgres/Redis) before final-round demo.
4. **Catalog lag:** Only 4 of 9 backend executable operators (after pulling Sarthak's commits) are enabled for Nucleus Sampling.

---

## 12. Final Release Readiness Assessment

**Verdict: `READY WITH RISKS` (Client-side Nucleus Sampling pipeline PASS)**

- All verified client-side defects have been fixed with minimal, targeted changes and backed by **67/67 passing tests**.
- To reach full `READY` status before final evaluation:
  1. Run a single live `AGNES_API_KEY` smoke test against the real provider.
  2. Run the full `python -m pytest -q` suite inside Linux/Docker with PostgreSQL & Redis running.
  3. Pull Sarthak's commits and verify the combined test suite passes.
