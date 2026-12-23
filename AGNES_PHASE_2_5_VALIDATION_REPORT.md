# AGNES OperatorLab — Phase 2.5 Validation & Quality Improvement Report

**Date**: 2026-12-22  
**Verdict**: **PARTIAL PASS**

---

## 1. Real VS Code Extension Development Host Results

- **Status**: **NOT EXECUTED** (headless CLI environment; `@vscode/test-electron` / GUI Extension Development Host was not launched).
- Static inspection confirms `operatorlab.explainBottleneck`, `operatorlab.suggestOptimization`, and `operatorlab.generateExperiment` are registered with `editor/context` menus (`editorLangId == python`), require explicit user QuickPick/InputBox confirmation before creating an experiment, and never overwrite user source files.

---

## 2. Static Analysis Quality & Improvements Made

### Bug Found & Fixed
- **File**: `backend/app/ai/static_analyzer.py`
- **Issue**: `_detect_operator()`, `_detect_data_structures()`, and `_complexity_and_memory()` previously used raw substring matching (`"csr_matrix" in source`, `".indptr" in source`, `".toarray(" in source`, `"np.zeros(" in source`), which could cause false-positive `sparse-gemm` detection and irrelevant findings when comments or docstrings mentioned those terms inside a dense kernel.
- **Fix**: Added `_ast_identifiers(tree)` to extract only real AST identifiers (`ast.Name`, `ast.Attribute`, `ast.alias`, `ast.ImportFrom`), ignoring comments and string literals completely.

### Verified Edge Cases (`backend/tests/test_analysis_quality.py`)
- Comments and docstrings containing `csr_matrix`, `.indptr`, `.toarray()`, `np.zeros()` inside `dense_gemm(A, B)` no longer trigger false-positive `sparse-gemm` detection or memory/data-structure findings.
- Missing arguments & nested helper functions accurately inspect the top-level entry point and flag `signature` mismatch.
- Strategy relevance verified: `sparse-csr-preservation` is never recommended for `blocked-gemm`, `dot-product`, or `layer-normalization`; `parallelization` is never recommended for 1D `dot-product` or `layer-normalization`.
- Syntax errors and unrecognized code degrade gracefully without executing user code.

---

## 3. AI Analysis Validation

- **Live Agnes API**: **BLOCKED** (`AGNES_API_KEY` not configured; no live calls made and no live results fabricated).
- **Mocked paths verified**:
  - Missing API key → `ai_status="unavailable"` with full static analysis (`measured: false`).
  - Malformed JSON → `ai_status="malformed"` with full static analysis (`measured: false`).
  - Valid JSON → `ai_status="completed"` with structured `summary`, `bottleneck_analysis`, `optimization_recommendations`, `trade_offs`, `uncertainty_note`, and `measured: false`.
  - Timeout (`httpx.ReadTimeout`) → raises `AppError(..., code="agnes_timeout")` after retries (`test_ai_timeout_propagates_cleanly`).

---

## 4. Analysis-to-Experiment Workflow

- `POST /api/v1/analysis/code` returns `suggested_experiment` only for executable operators and sets `candidate_generation_supported=True` **only** for `sparse-gemm`.
- VS Code `operatorlab.generateExperiment` requires explicit project QuickPick + experiment name InputBox before calling `POST /api/v1/experiments` and never modifies the active editor file.
- Correctness verification remains the mandatory gate before benchmarking or ranking.

---

## 5. Security Review

- **Prompt injection**: `<SOURCE_CODE>` delimiters and system instructions are in place, **and** delimiters alone are **not** treated as a complete defense — AI output is validated via JSON schema, constrained to `measured: false`, treated strictly as untrusted advisory text, and never executed or auto-applied.
- **Auth & rate limiting**: `POST /api/v1/analysis/code` requires `Depends(current_user)` and rate-limits AI-enabled calls (`30 / 600s` per user).
- **XSS / Webview**: All rendered strings and candidate source code are HTML-escaped with a nonce-scoped CSP.
- **Zero execution**: Neither backend AST analysis nor VS Code local analysis executes user source code.

---

## 6. Performance & Reliability

- **Static analysis latency**: Measured `< 500 ms` on a `> 60 KB` synthetic Python file (`2,500+` lines) inside `test_static_analysis_latency_on_large_source_file` (runs synchronously with no unnecessary background queue overhead).
- **AI timeout handling**: Bounded by `agnes_timeout_seconds` (`30s`) and retried with exponential backoff via `call_with_retries()`.

---

## 7. Regression Results

### Backend (`pytest -v` in WSL2 Ubuntu)
- **53 passed, 0 failed, 0 skipped, 1 warning** (`75.65s`):
  - `tests/test_agnes.py`: 6/6
  - `tests/test_analysis_quality.py`: 5/5 *(new)*
  - `tests/test_api.py`: 6/6
  - `tests/test_candidate_api_and_jobs.py`: 5/5
  - `tests/test_candidate_generation.py`: 6/6
  - `tests/test_engine.py`: 17/17
  - `tests/test_intelligent_analysis.py`: 4/4
  - `tests/test_mcp.py`: 4/4

### VS Code Extension (`npm test`)
- **25 passed, 0 failed, 0 skipped** (`8 suites`, `471.87ms`).

---

## 8. Remaining Blockers

1. **Interactive VS Code Extension Development Host launch**: Requires a GUI session to validate live QuickPick/OutputChannel/Webview UX end-to-end.
2. **Live Agnes AI analysis smoke test**: Requires `AGNES_API_KEY`.
3. **OS-level sandbox isolation** (pre-existing): Required before untrusted public execution.

---

## 9. Final Verdict

- **PARTIAL PASS** — Static analyzer AST hardening eliminated comment/string false positives, all 53 backend tests and 25 extension tests pass cleanly, and latency/error/security invariants are verified. Remains **PARTIAL PASS** strictly because interactive Extension Development Host launch and live Agnes API calls (`AGNES_API_KEY` absent) could not be executed in this environment.
