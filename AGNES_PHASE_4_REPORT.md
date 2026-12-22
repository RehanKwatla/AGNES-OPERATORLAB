# AGNES OperatorLab — Phase 4: Multi-Operator Optimization Engine Report

**Date**: 2026-12-22  
**Scope**: Centralized Operator Capability Registry + Dot Product (`dot-product`) Nucleus Sampling candidate generation, AST strategy taxonomy, diversity, intelligence, E2E verification against `numpy.dot`, MCP, and VS Code extension integration.

---

## 1. Architecture Changes

Generalized the existing Nucleus Sampling pipeline without rewriting or regressing `sparse-gemm`:
- **`backend/app/core/capabilities.py`** (new) — Centralized `OperatorCapability` registry (`OPERATOR_CAPABILITIES`, `get_capability()`, `generation_supported_operators()`).
- **`backend/app/ai/schemas.py`** — Extended `CandidateGenerationRequest.function_name` and `CandidateBatch.{operator,function_name}` to `Literal["sparse_gemm", "dot_product"]` / `Literal["sparse-gemm", "dot-product"]`.
- **`backend/app/ai/prompt_builder.py`** — Added `DOT_PRODUCT_PROMPT_VERSION = "agnes-operatorlab-dot-product-v1"` and hardened `dot_product_generation_messages()`.
- **`backend/app/ai/candidate_generator.py`** — Generalized `generate_candidates(..., operator="sparse-gemm")` to resolve entry point, prompt builder, and validation signature from `get_capability(operator)`.
- **`backend/app/ai/strategy_taxonomy.py`** — Added 5 Dot Product AST strategy categories while preserving all 7 Sparse GEMM categories.
- **`backend/app/ai/candidate_diversity.py`** & **`candidate_intelligence.py`** — Forwarded `operator_code` through diversity and intelligence reporting.
- **`backend/app/ai/static_analyzer.py`** — Dynamically derives `candidate_generation_supported` from `generation_supported_operators()`.
- **`backend/app/services/candidates.py`** — Enables both `sparse-gemm` and `dot-product`; enforces `density` only when `capability.requires_density` is `True`.
- **`backend/app/mcp_server.py`** — Added `function_name: str = "sparse_gemm"` to `api_generate_candidates`.
- **`vscode-operatorlab/`** (`types.ts`, `analyzer.ts`, `extension.ts`, `package.json`) — Enabled `dot_product(a, b)` detection and generation selection while keeping `blocked-gemm` and `layer-normalization` disabled.

---

## 2. Operator Capability Registry

| Operator | Entry Point | Executable | Candidate Generation | Requires Density | Reference Oracle |
|---|---|---|---|---|---|
| `sparse-gemm` | `sparse_gemm(A, B)` | Yes | **Yes** | Yes | `scipy.sparse.csr_matrix` `A @ B` |
| `dot-product` | `dot_product(a, b)` | Yes | **Yes** | No | `numpy.dot(a, b)` |
| `blocked-gemm` | `dense_gemm(A, B)` | Yes | No *(planned)* | No | `numpy.matmul(A, B)` |
| `layer-normalization` | `layer_norm(x, eps)` | Yes | No *(planned)* | No | NumPy mean & population variance (`eps=1e-5`) |

---

## 3. Dot Product Strategy Taxonomy (AST-Verified)

1. `dot_numpy_blas` — `np.dot`, `a @ b`, `np.inner`, `np.vdot`
2. `dot_vectorized_sum` — `np.sum(a * b)`, `np.einsum`
3. `dot_scalar_loop` — explicit Python elementwise loop
4. `dot_builtin_sum` — built-in `sum(...)` reduction
5. `dot_compensated_or_blocked` — chunked/blocked or Kahan-style accumulation
6. `hybrid_or_custom` — fallback for unrecognized structures

Locked Nucleus Sampling parameters remain unchanged: `n=5`, `top_p=0.9`, `temperature=0.7`, `max_tokens=1024`.

---

## 4. Verification, Diversity & Intelligence Results

Verified end-to-end in `test_e2e_dot_product_batch_db_sandbox_verification_and_intelligence` against real PostgreSQL 18.7 and the real Linux subprocess sandbox (`numpy.dot` oracle):
- Validated 5-candidate batch (`np.dot`, `np.sum(a * b)`, incorrect `0.0`, exact duplicate, wrong signature `dot_product(a)`).
- Exact duplicate skipped; wrong signature rejected (`invalid_signature`); incorrect `0.0` candidate failed verification (`rank=None`, `speedup=None`).
- Both passing candidates verified, benchmarked, and ranked `[1, 2]`.
- `GET /api/v1/candidates/batches/{batch_id}/intelligence` returned `measured_evidence_only: true` and `distinct_strategies >= 2`.

---

## 5. Regression Test Results

### Backend (`pytest -v` in WSL2 Ubuntu)
- **66 passed, 0 failed, 0 skipped, 1 warning** (`60.46s`):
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
  - `tests/test_phase4_dot_product.py`: 4/4 *(new)*

### VS Code Extension (`npm test`)
- **28 passed, 0 failed, 0 skipped** (`10 suites`, `900.14ms`), including new `phase4.test.ts`.

---

## 6. Future Operator Preparation (Not Enabled Yet)

- **Layer Normalization (`layer-normalization`, `layer_norm(x, eps)`)**:
  - Needs dedicated prompt preserving population variance (`ddof=0`) and `eps=1e-5`, AST strategies (Welford single-pass, centered vectorized, `np.var` vs manual variance, float64 accumulation), and dedicated verification/generation tests.
- **Blocked GEMM (`blocked-gemm`, `dense_gemm(A, B)`)**:
  - Needs dedicated prompt for cache-aware tiling/BLAS dispatch, AST strategies (`matmul`/BLAS, `np.einsum`, i-k-j loop reordering, fixed-block tiling), and multi-shape dense verification tests.

---

## 7. Security & Remaining Limitations

- All auth, ownership (`404`), rate limiting (`429`), SSRF protection, and `measured_evidence_only` correctness-first gates remain preserved.
- Live Agnes API smoke testing remains **BLOCKED** until `AGNES_API_KEY` is configured.
- OS-level container/seccomp sandbox hardening remains required before public untrusted execution.
- Interactive VS Code Extension Development Host launch remains unverified in this CLI environment.
