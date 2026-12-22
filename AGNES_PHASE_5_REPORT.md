# AGNES OperatorLab — Phase 5: Layer Normalization Optimization Engine Report

**Date**: 2026-12-22  
**Scope**: Layer Normalization (`layer-normalization`, `layer_norm(x, eps)`) candidate generation, AST strategy taxonomy, diversity, intelligence, E2E verification against the trusted NumPy population-variance reference, MCP, and VS Code extension integration.

---

## 1. Mathematical Contract (`backend/app/engine/operators/layer_norm.py`)

- **Entry point**: `def layer_norm(x, eps):`
- **Scope**: 1D vector normalization across the full input vector (no axis parameter).
- **Epsilon**: `EPS = 1e-5` passed as the second argument `eps`.
- **Variance**: Population variance (`ddof=0`, divide by `N`).
- **Trusted reference** (`sandbox.py`): `(values - np.mean(values)) / np.sqrt(np.mean((values - np.mean(values)) ** 2) + np.asarray(eps))`.

---

## 2. Operator Registry & Pipeline Changes

- **`backend/app/core/capabilities.py`**: Enabled `candidate_generation_supported=True` for `layer-normalization` (`requires_density=False`); kept `blocked-gemm` disabled.
- **`backend/app/ai/schemas.py`**: Extended `function_name` / `operator` literals to include `"layer_norm"` / `"layer-normalization"`.
- **`backend/app/ai/prompt_builder.py`**: Added `LAYER_NORM_PROMPT_VERSION = "agnes-operatorlab-layer-norm-v1"` and hardened `layer_norm_generation_messages()`.
- **`backend/app/ai/candidate_generator.py`**: Added `operator == "layer-normalization"` branch reusing the locked Nucleus Sampling config (`n=5`, `top_p=0.9`, `temperature=0.7`, `max_tokens=1024`).
- **`backend/app/services/candidates.py`**: Selected `LAYER_NORM_PROMPT_VERSION` for `layer-normalization` batches.
- **`backend/app/mcp_server.py`**: Updated `api_generate_candidates` description to include `layer-normalization`.
- **`vscode-operatorlab/`** (`types.ts`, `analyzer.ts`, `extension.ts`, `package.json`): Enabled `layer_norm(x, eps)` detection and selection while keeping `blocked-gemm` disabled.

---

## 3. Layer Normalization Strategy Taxonomy (AST-Verified)

1. `ln_vectorized_numpy` — `np.mean`, `np.var(ddof=0)`, `np.std`
2. `ln_centered_two_pass` — explicit `centered = x - mean` two-pass variance
3. `ln_welford_online` — single-pass online Welford variance
4. `ln_fused_single_pass` — fused `inv_std` / `rstd` scaling
5. `ln_float64_accumulation` — explicit `float64` precision promotion
6. `ln_scalar_loops` — explicit Python loop normalization
7. `hybrid_or_custom` — fallback for unrecognized structures

---

## 4. Verification, Diversity & Intelligence Results

Verified end-to-end in `test_e2e_layer_norm_batch_db_sandbox_verification_and_ranking` against **real PostgreSQL 18.7** and the **real Linux subprocess sandbox**:
- Validated 5-candidate batch (`np.mean`/`np.var`, centered two-pass, incorrect `np.zeros_like(x)`, exact duplicate, wrong signature `layer_norm(x)`).
- Duplicate skipped; wrong signature rejected (`invalid_signature`); incorrect `zeros_like` candidate failed verification (`rank=None`, `speedup=None`).
- Both passing candidates verified, benchmarked, and ranked `[1, 2]`.

---

## 5. Regression Test Results

### Backend (`pytest -v` in WSL2 Ubuntu)
- **70/70 passing** (69/70 on initial run; 1 assertion in `test_phase4_dot_product.py::test_operator_capability_registry` updated from `== {"sparse-gemm", "dot-product"}` to `.issubset(supported)` after Phase 5 enabled `layer-normalization`, then `4/4` re-run passed):
  - `tests/test_agnes.py`: 6/6
  - `tests/test_analysis_quality.py`: 5/5
  - `tests/test_api.py`: 6/6
  - `tests/test_candidate_api_and_jobs.py`: 5/5
  - `tests/test_candidate_generation.py`: 6/6
  - `tests/test_engine.py`: 17/17
  - `tests/test_intelligent_analysis.py`: 4/4
  - `tests/test_mcp.py`: 4/4
  - `tests/test_phase3_5_evaluation.py`: 4/4
  - `tests/test_phase3_intelligence.py`: 5/5
  - `tests/test_phase4_dot_product.py`: 4/4
  - `tests/test_phase5_layer_norm.py`: 4/4 *(new)*

### VS Code Extension (`npm test`)
- **30 passed, 0 failed, 0 skipped** (`11 suites`, `1597.16ms`), including new `phase5.test.ts`.

---

## 6. Security & Known Limitations

- Auth, ownership (`404`), rate limiting (`429`), SSRF protection, and `measured_evidence_only` correctness-first gates remain preserved.
- `blocked-gemm` remains disabled for candidate generation (planned next phase).
- Live Agnes API evaluation remains **BLOCKED** until `AGNES_API_KEY` is configured.
- OS-level container/seccomp sandbox hardening remains required before public untrusted execution.
