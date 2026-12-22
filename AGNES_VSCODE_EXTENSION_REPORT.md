# AGNES OperatorLab — VS Code Extension Phase 1 Report

**Date**: 2026-12-22  
**Location**: `vscode-operatorlab/`  
**Version**: `1.1.0` (`agnes-operatorlab`)

---

## 1. Summary

Upgraded the existing `vscode-operatorlab` TypeScript extension into a modular, backend-connected **Phase 1 AGNES OperatorLab** extension without modifying any validated backend code or duplicating candidate generation/verification logic.

---

## 2. Files Created & Modified

- **`vscode-operatorlab/package.json`** — Updated manifest (`v1.1.0`), registered all Phase 1 commands, removed plaintext `operatorlab.apiToken` setting, and added `npm test`.
- **`vscode-operatorlab/src/types.ts`** — Strongly typed interfaces matching the FastAPI backend (`TokenResponse`, `ExperimentItem`, `CandidateGenerationRequest`, `CandidateBatchResponse`, `CandidateSummary`, `CandidateDetail`, `CandidateEvaluation`, `LocalAnalysisResult`, `ApiError`).
- **`vscode-operatorlab/src/auth.ts`** — `AuthService` backed exclusively by VS Code `SecretStorage` (`agnes.operatorlab.jwt`, `agnes.operatorlab.userEmail`) and `isSecureBackendUrl()` enforcing HTTPS for remote URLs (HTTP allowed only for localhost/`127.0.0.1`/`::1`).
- **`vscode-operatorlab/src/apiClient.ts`** — Modular `AgnesApiClient` wrapping `fetch` with Bearer JWT headers, `AbortController` timeouts, FastAPI error extraction, `401` session expiration callback, `429` handling, and JSON/shape validation.
- **`vscode-operatorlab/src/analyzer.ts`** — Pure static `analyzeLocalSelection()` for Sparse GEMM (no code execution inside the extension host).
- **`vscode-operatorlab/src/candidateParser.ts`** — Response validation (`validateBatchResponse`), HTML escaping (`escapeHtml`), and correctness-first gate helpers (`isVerifiedPass`, `formatSpeedup`, `formatRuntimeMs`, `classifyCandidateStatus`).
- **`vscode-operatorlab/src/webview.ts`** — Dark developer workspace Webview renderer with strict CSP (`default-src 'none'`, nonce-scoped script), full HTML escaping, analysis panel, candidate results table (`Generated` / `Syntax Valid` / `Verification Passed/Failed` / `Benchmark Completed/Unavailable` / `Rank`), candidate detail view, and side-by-side comparison panel.
- **`vscode-operatorlab/src/extension.ts`** — Extension activation, command registry, Webview message bridge, batch polling, and MCP HTTP definition provider reading the JWT from `SecretStorage`.
- **`vscode-operatorlab/src/test/extension.test.ts`** — Automated unit tests using Node's built-in `node:test`.

---

## 3. Registered Commands

| Command ID | Title |
|---|---|
| `operatorlab.signIn` | `AGNES: Sign In` |
| `operatorlab.signOut` | `AGNES: Sign Out` |
| `operatorlab.analyzeCurrentFile` | `AGNES: Analyze Current File` |
| `operatorlab.generateCandidates` | `AGNES: Generate Optimization Candidates` |
| `operatorlab.verifyCandidate` | `AGNES: Verify Candidate` |
| `operatorlab.compareCandidates` | `AGNES: Compare Candidates` |
| `operatorlab.openDashboard` | `AGNES: Open AGNES Dashboard` |
| `operatorlab.refreshBatch` | `AGNES: Refresh Candidate Batch` |
| `operatorlab.listOperators` | `OperatorLab: List Operators` |

---

## 4. Security Measures

- **No plaintext secrets**: JWT stored strictly in VS Code `SecretStorage`; `operatorlab.apiToken` removed from settings.
- **No provider credentials**: Extension never receives or handles `AGNES_API_KEY`.
- **HTTPS enforcement**: `isSecureBackendUrl()` blocks non-localhost plaintext `http://` URLs.
- **No local execution**: Generated and user code is never executed inside the VS Code extension host; all verification/benchmarking stays on the FastAPI backend.
- **Webview hardening**: Nonce-based CSP and `escapeHtml()` on all dynamic strings.
- **Correctness-first display**: `formatSpeedup()` returns `"—"` and `classifyCandidateStatus()` reports `"Benchmark Unavailable"` / rank `"—"` whenever `verification_status !== "pass"` or `execution_status !== "succeeded"`.

---

## 5. Build & Test Results

Command: `npm test` (runs `tsc -p ./ && node --test dist/test/extension.test.js` in `vscode-operatorlab/`):

- **TypeScript Build**: **PASS** (0 errors)
- **Automated Tests**: **11 passed, 0 failed, 0 skipped** (`319.87ms`, 4 suites):
  - `AuthService & URL security`: 2/2 passed
  - `analyzeLocalSelection`: 2/2 passed
  - `candidateParser & correctness-first gate`: 3/3 passed
  - `AgnesApiClient`: 4/4 passed
- **Backend changes**: None — existing backend remains at **44/44 passing** from the WSL2 Linux validation pass.

---

## 6. Known Limitations

- Extension activation inside a full VS Code Extension Development Host window (`@vscode/test-electron`) was not run in this CLI environment; tests cover all modular logic directly via `node:test`.
- Phase 1 candidate generation targets **Sparse GEMM** (`def sparse_gemm(A, B):`) only, matching the backend.
- Backend live Agnes API testing remains **BLOCKED** until `AGNES_API_KEY` is configured.
