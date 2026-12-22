# AGNES OperatorLab — Phase 2: Intelligent Numerical Code Analysis Report

**Date**: 2026-12-22  
**Scope**: Backend AST/AI intelligent analysis service + FastAPI endpoint + VS Code extension Phase 2 commands

---

## 1. Summary

Implemented **Phase 2: Intelligent Numerical Code Analysis** without rewriting the validated backend architecture, removing Sparse GEMM support, or introducing local code execution.

All 4 executable operators from `backend/app/core/catalog.py` & `registry.py` are now supported for static AST analysis, strategy selection, and experiment preparation:
- `sparse-gemm` (`sparse_gemm(A, B)`) — `executable=True`, `candidate_generation_supported=True`
- `blocked-gemm` (`dense_gemm(A, B)`) — `executable=True`, `candidate_generation_supported=False`
- `dot-product` (`dot_product(a, b)`) — `executable=True`, `candidate_generation_supported=False`
- `layer-normalization` (`layer_norm(x, eps)`) — `executable=True`, `candidate_generation_supported=False`

---

## 2. Files Created & Modified

### Backend
- **`backend/app/ai/analysis_schemas.py`** (new) — Pydantic schemas: `StaticFinding`, `OptimizationStrategy`, `SuggestedExperimentConfig`, `StaticAnalysisResult`, `IntelligentAnalysisRequest`, `IntelligentAnalysisResponse` (with `measured: Literal[False] = False` enforced).
- **`backend/app/ai/static_analyzer.py`** (new) — Pure AST static analyzer (`analyze_code_static()`, never executes user code) + `STRATEGIES` registry covering loop optimization, memory locality, vectorization, blocking/tiling, sparse CSR preservation, and parallelization.
- **`backend/app/ai/intelligent_analyzer.py`** (new) — `analyze_code_intelligent()` combining static AST analysis with optional Agnes AI hypotheses (`<SOURCE_CODE>` anti-injection delimiters, graceful `unavailable` fallback when `AGNES_API_KEY` is missing, `malformed` fallback on invalid JSON).
- **`backend/app/api/router.py`** — Added authenticated, rate-limited `POST /api/v1/analysis/code`.
- **`backend/tests/test_intelligent_analysis.py`** (new) — 4 tests covering all 4 operators, syntax errors/unknown code, AI fallback/malformed/success responses, and `/api/v1/analysis/code` JWT auth.

### VS Code Extension (`vscode-operatorlab/`)
- **`src/types.ts`** — Added `IntelligentAnalysisRequest`, `IntelligentAnalysisResponse`, `ExperimentCreateRequest`.
- **`src/analyzer.ts`** — Extended local static detection to all 4 executable operators (`sparse-gemm`, `blocked-gemm`, `dot-product`, `layer-normalization`).
- **`src/apiClient.ts`** — Added `analyzeCode()` and `createExperiment()`.
- **`src/extension.ts`** & **`package.json`** — Registered new commands & editor context menu items (never overwriting user files):
  - `operatorlab.explainBottleneck` (`AGNES: Explain Performance Bottleneck`)
  - `operatorlab.suggestOptimization` (`AGNES: Suggest Optimization`)
  - `operatorlab.generateExperiment` (`AGNES: Generate Optimization Experiment`)
- **`src/test/phase2.test.ts`** (new) — Multi-operator detection and API client tests.

---

## 3. Security & Correctness Guarantees

- **Zero code execution during analysis**: Both backend (`ast.parse`) and VS Code extension (`analyzer.ts`) use pure static inspection.
- **No fabricated measurements**: Every static finding and AI response carries `measured: false` and explicitly labels AI outputs as unverified hypotheses.
- **Authentication & rate limiting**: `POST /api/v1/analysis/code` requires `Depends(current_user)` and rate-limits AI-enabled analysis calls (`30 / 600s` per user via existing Redis+fallback limiter).
- **Prompt injection defense**: User source code is wrapped in `<SOURCE_CODE>...</SOURCE_CODE>` delimiters with system instructions to treat it strictly as untrusted data.
- **No automatic file edits**: Extension outputs insights to the Output panel and creates backend experiments only after explicit user confirmation.

---

## 4. Test Results

- **Backend (`pytest -v` in WSL2 Ubuntu)**: **48 passed, 0 failed, 0 skipped, 1 warning** (`50.47s`):
  - `tests/test_agnes.py`: 6/6 passed
  - `tests/test_api.py`: 6/6 passed
  - `tests/test_candidate_api_and_jobs.py`: 5/5 passed
  - `tests/test_candidate_generation.py`: 6/6 passed
  - `tests/test_engine.py`: 17/17 passed
  - `tests/test_intelligent_analysis.py`: 4/4 passed
  - `tests/test_mcp.py`: 4/4 passed
- **VS Code Extension (`npm test`)**: **25 passed, 0 failed, 0 skipped** (`8 suites`, `504.37ms`).

---

## 5. Known Limitations

- Live Agnes AI analysis remains unverified until `AGNES_API_KEY` is configured (graceful `ai_status="unavailable"` fallback verified).
- Nucleus Sampling multi-candidate generation remains scoped to `sparse-gemm` (`candidate_generation_supported=True`), matching locked Phase 1 requirements.
- Interactive VS Code Extension Development Host launch was not run in this CLI environment.
