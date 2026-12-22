# AGNES OperatorLab — Phase 3: Advanced Optimization Intelligence & Candidate Diversity Report

**Date**: 2026-12-22  
**Scope**: AST-verified Sparse GEMM strategy taxonomy, structural candidate diversity, benchmark stability metrics, evidence-based candidate intelligence, API & thin MCP integration, and tests.

---

## 1. Architecture Changes

Added three modular backend intelligence services without rewriting the existing pipeline, database schema, or locked Nucleus Sampling parameters (`n=5`, `top_p=0.9`, `temperature=0.7`, `max_tokens=1024`, `sparse-gemm` only):

- `backend/app/ai/strategy_taxonomy.py` (new)
- `backend/app/ai/candidate_diversity.py` (new)
- `backend/app/ai/candidate_intelligence.py` (new)
- `backend/app/services/candidates.py` — added `get_candidate_batch_intelligence()`
- `backend/app/api/router.py` — added authenticated `GET /api/v1/candidates/batches/{batch_id}/intelligence`
- `backend/app/mcp_server.py` — added thin `api_get_batch_intelligence` tool
- `vscode-operatorlab/src/apiClient.ts` — added `getBatchIntelligence(batchId)`

---

## 2. Strategy Taxonomy (Phase 3.1)

`STRATEGY_TAXONOMY` defines 7 canonical Sparse GEMM categories:
1. `csr_direct_dispatch` — compiled SciPy/NumPy routines (`A @ B`, `A.dot(B)`)
2. `csr_traversal_opt` — explicit CSR `indptr` / `indices` / `data` traversal
3. `loop_restructuring` — restructured nested iteration
4. `memory_locality_blocking` — cache/row blocking or tiling
5. `reduced_allocations` — buffer preallocation without dense materialization
6. `vectorized_accumulation` — vectorized NumPy ops (`add`, `bincount`, `multiply`)
7. `hybrid_or_custom` — fallback when no canonical pattern dominates

`classify_candidate_strategy()` classifies strictly via **AST node inspection** (`evidence_source="ast_verified"`) and compares against any LLM-supplied `strategy_note` (`claim_matches_ast`) so unsupported LLM labels are never trusted blindly.

---

## 3. Diversity Methodology (Phase 3.2)

- Raw SHA-256 hash differences are **not** treated as proof of diversity.
- `ast_structural_bigrams()` extracts normalized `(parent_node_type -> child_node_type)` AST bigrams invariant to comments, whitespace, and variable renames.
- `ast_similarity()` computes multiset Jaccard similarity in `[0.0, 1.0]`.
- `analyze_batch_diversity()` reports exact duplicates, near-duplicate pairs (`ast_similarity >= 0.90`), strategy coverage counts, `distinct_strategies`, `mean_pairwise_similarity`, composite `diversity_score`, and human-readable diagnostics.

---

## 4. Candidate Evaluation Pipeline (Phase 3.3)

Preserves the existing multi-stage correctness-first pipeline:
`Generate (n=5, top_p=0.9)` → `Syntax / AST / Signature Validation` → `Exact AST Deduplication` → `Trusted Sandbox Verification` → `Benchmarking` → `Stability Evaluation` → `Evidence-Based Ranking`.

---

## 5. Benchmark Reliability Improvements (Phase 3.4)

`compute_benchmark_stability()` computes real sample-spread metrics from persisted `candidate_sample_seconds` (never fabricating values):
- `sample_count`, `median_seconds`, `min_seconds`, `max_seconds`, `iqr_seconds`, `cv` (coefficient of variation)
- Stability rating: `stable` (`cv < 0.05`), `moderate` (`cv < 0.15`), `noisy` (`cv >= 0.15`), or `insufficient_samples` (`< 2` samples).

---

## 6. Candidate Intelligence (Phase 3.5)

`summarize_batch_intelligence()` produces `BatchIntelligenceReport` (`measured_evidence_only=True`):
- AST-verified strategy classification & `claim_matches_ast` flag
- Real unified diff line counts (`diff_added_lines`, `diff_removed_lines`) vs baseline
- Evidence-backed `outcome_explanation` for every candidate (duplicate, invalid, pass, fail, or error)
- Withholds `speedup`, `rank`, and `stability` for any candidate that did not pass verification
- Explicit `"No valid winner..."` summary when no candidate passes.

---

## 7. UI & Client Changes (Phase 3.6)

- Added `AgnesApiClient.getBatchIntelligence(batchId)` in `vscode-operatorlab/src/apiClient.ts` to consume `GET /api/v1/candidates/batches/{batch_id}/intelligence` cleanly with existing JWT auth and error handling.

---

## 8. MCP Integration (Phase 3.7)

- Added thin `api_get_batch_intelligence(batch_id, token="")` tool in `backend/app/mcp_server.py`.
- Uses `_configured_api_base()` and `_require_auth_headers()` with full `try/except (httpx.HTTPError, ValueError)` handling. No business logic duplicated in MCP.

---

## 9. Security Considerations

- `GET /api/v1/candidates/batches/{batch_id}/intelligence` enforces `Depends(current_user)` and `owned_experiment()` (`404` for non-owners).
- Zero untrusted code execution in classification, diversity analysis, or VS Code extension.
- Existing sandbox limitations remain unchanged (do not expose untrusted execution publicly without OS-level containerization).

---

## 10. Test Results (Phase 3.8)

### Backend (`pytest -v` in WSL2 Ubuntu)
- **58 passed, 0 failed, 0 skipped, 1 warning** (`68.47s`):
  - `tests/test_agnes.py`: 6/6
  - `tests/test_analysis_quality.py`: 5/5
  - `tests/test_api.py`: 6/6
  - `tests/test_candidate_api_and_jobs.py`: 5/5
  - `tests/test_candidate_generation.py`: 6/6
  - `tests/test_engine.py`: 17/17
  - `tests/test_intelligent_analysis.py`: 4/4
  - `tests/test_mcp.py`: 4/4
  - `tests/test_phase3_intelligence.py`: 5/5 *(new)*

### VS Code Extension (`npm test`)
- **25 passed, 0 failed, 0 skipped** (`8 suites`, `305.53ms`).

---

## 11. Known Limitations

- Multi-candidate generation remains scoped to `sparse-gemm` (other 3 executable operators remain analysis/run-only).
- Live Agnes API smoke testing remains **BLOCKED** until `AGNES_API_KEY` is configured.
- Interactive VS Code Extension Development Host launch remains unverified in this CLI environment.

---

## 12. Recommended Next Phase

1. Configure `AGNES_API_KEY` to run controlled live multi-candidate diversity & stability evaluations.
2. Containerize `sandbox.py` workers (`--network=none`, cgroups, seccomp) before any public multi-tenant launch.
3. Expand Nucleus Sampling generation beyond `sparse-gemm` (e.g., `blocked-gemm`, `layer-normalization`, `dot-product`) with dedicated operator prompts and tests.
