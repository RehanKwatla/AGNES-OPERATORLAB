# AGNES OperatorLab — Phase 3.5 Candidate Intelligence Integration & Evaluation Report

**Date**: 2026-12-22  
**Scope**: Full VS Code Optimization Intelligence UI integration, evaluation of all 7 strategy categories, labelled structural diversity dataset, benchmark stability edge cases, API/MCP validation, and regression testing.

---

## 1. VS Code Intelligence UI Integration

- **`vscode-operatorlab/src/types.ts`**: Added `StrategyClassification`, `BatchDiversityReport`, `BenchmarkStability`, `CandidateIntelligenceItem`, and `BatchIntelligenceReport`.
- **`vscode-operatorlab/src/apiClient.ts`**: Typed `getBatchIntelligence(batchId)` to return `Promise<BatchIntelligenceReport>`.
- **`vscode-operatorlab/src/extension.ts`**: Fetches batch intelligence automatically on `refreshBatch` (degrading gracefully to `undefined` if unavailable) and passes it to `renderDashboardHtml()`.
- **`vscode-operatorlab/src/webview.ts`**: Added **Optimization Intelligence** panel rendering:
  - Winner summary (`measured_evidence_only`)
  - Exact duplicates / near-duplicates, distinct strategies, diversity score, mean pairwise AST similarity, strategy coverage
  - Per-candidate AST-verified strategy, `ast_verified` badge, LLM claim + match/mismatch indicator, diff (`+added / -removed`), stability rating, sample count `N`, median, min/max, IQR, CV, and outcome explanation
  - Unavailable values render strictly as `"—"` (never `"0"`), and all dynamic strings are HTML-escaped.

---

## 2. Structural Diversity Evaluation (`test_labelled_structural_diversity_dataset`)

| Pair Type | Observed `ast_similarity()` | Assessment |
|---|---:|---|
| Exact duplicate | `1.0` | Correctly detected as identical |
| Formatting-only variation | `1.0` | Invariant to whitespace/newlines |
| Variable-renamed (`A,B` → `left,right`) | `1.0` | Invariant to identifier renames |
| Minor structural variation (`out = A @ B; return out`) | `(0.5, 1.0)` | Distinguished below `1.0` |
| Different optimization strategy (CSR loops + `np.empty`) | `< 0.5` | Clearly separated |

*Limitation*: AST bigram Jaccard similarity measures syntactic structure, not semantic equivalence. Numerical correctness verification remains strictly independent of diversity scoring.

---

## 3. Strategy Classification Quality (`test_all_seven_canonical_strategy_categories`)

All 7 canonical Sparse GEMM categories verified with `evidence_source="ast_verified"`:
- `csr_direct_dispatch`
- `csr_traversal_opt`
- `loop_restructuring`
- `memory_locality_blocking`
- `reduced_allocations`
- `vectorized_accumulation`
- `hybrid_or_custom`

LLM claim mismatches (`claim_matches_ast=False`) and syntax errors continue to be handled safely without influencing numerical verification.

---

## 4. Benchmark Stability Validation (`test_benchmark_stability_edge_cases`)

- `None` / `[]` / `[0.01]` → `insufficient_samples`
- `[nan, -1.0, inf]` → filtered cleanly (`sample_count == 0`)
- `[0.0, 0.0, 0.0]` → `cv == 0.0`, `rating == "stable"`
- Outlier `[0.01, 0.01, 0.01, 0.10]` → `rating == "noisy"`, `cv > 0.15`, `iqr_seconds` computed accurately.

*Limitation*: Fixed CV thresholds (`0.05` / `0.15`) are heuristic guidelines; very small runtimes (`< 1 ms`) are naturally more sensitive to OS jitter and should be interpreted alongside sample count.

---

## 5. API & MCP Integration Validation

- `GET /api/v1/candidates/batches/{batch_id}/intelligence`:
  - Unauthenticated → `401`
  - Unknown UUID → `404`
  - Malformed ID (`not-a-uuid`) → `422`
- MCP `api_get_batch_intelligence` verified via mocked `httpx` in `test_phase3_intelligence.py` with no duplicated business logic.

---

## 6. Live Evaluation Status

- **BLOCKED**: `AGNES_API_KEY` is not configured. No live 5-candidate generation call was made and no live results were fabricated.

---

## 7. Regression Results

### Backend (`pytest -v` in WSL2 Ubuntu)
- **62 passed, 0 failed, 0 skipped, 1 warning** (`67.76s`):
  - `tests/test_agnes.py`: 6/6
  - `tests/test_analysis_quality.py`: 5/5
  - `tests/test_api.py`: 6/6
  - `tests/test_candidate_api_and_jobs.py`: 5/5
  - `tests/test_candidate_generation.py`: 6/6
  - `tests/test_engine.py`: 17/17
  - `tests/test_intelligent_analysis.py`: 4/4
  - `tests/test_mcp.py`: 4/4
  - `tests/test_phase3_5_evaluation.py`: 4/4 *(new)*
  - `tests/test_phase3_intelligence.py`: 5/5

### VS Code Extension (`npm test`)
- **26 passed, 0 failed, 0 skipped** (`9 suites`, `439.92ms`), including new `phase3_5.test.ts`.

---

## 8. Remaining Limitations

- Live Agnes API evaluation requires `AGNES_API_KEY`.
- Interactive VS Code Extension Development Host launch remains unverified in this CLI environment.
- `sandbox.py` OS-level container/seccomp isolation remains required before untrusted public execution.
