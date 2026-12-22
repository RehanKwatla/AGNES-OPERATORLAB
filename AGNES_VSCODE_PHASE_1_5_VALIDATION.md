# AGNES OperatorLab — Phase 1.5 VS Code Extension Integration Validation

**Date**: 2026-12-22  
**Extension**: `agnes-operatorlab` `v1.1.0` (`vscode-operatorlab/`)  
**Verdict**: **PARTIAL PASS**

---

## 1. Environment Details

- **Host OS**: Windows (PowerShell) + WSL2 Ubuntu 26.04 LTS
- **Node.js / npm**: `v24.16.0` / `11.13.0`
- **Editor CLI**: `code --version` → `3.33.38` (`a8bfc87b85413db79ee7568771c0de26b85f5150`, `x64`)
- **Packaging**: `@vscode/vsce` via `npx --yes @vscode/vsce package --no-dependencies`
- **Backend test env (WSL2)**: Python `3.14.4`, PostgreSQL `18.7`, Redis `8.0.5`, `mcp 2.4.0`

---

## 2. Extension Development Host & Activation Result

- **Status**: **NOT EXECUTED** (headless CLI environment; `@vscode/test-electron` was not installed or launched).
- No claims of live VS Code Extension Development Host launch, interactive QuickPick execution, or Electron Webview rendering are made.
- Static inspection of `src/extension.ts` confirms clean `activate(context)` / `deactivate()` lifecycle, `context.subscriptions.push(...)` registration for all 9 commands, OutputChannel, and MCP definition provider.

---

## 3. Authentication Results (Unit & Integration Verified)

- **SecretStorage persistence**: Verified via `AuthService` tests (`saveSession`, `getToken`, `getEmail`, `clearSession`, `isSignedIn`).
- **HTTPS enforcement**: `isSecureBackendUrl()` allows `https://` remote URLs and `http://localhost` / `http://127.0.0.1` only; rejects `http://remote.example.com` and malformed URLs.
- **Expired JWT / `401` handling**: `AgnesApiClient` triggers `onUnauthorized()` (which clears `SecretStorage`) and raises `ApiError(401, ...)`.
- **No secrets in Webview or settings**: `operatorlab.apiToken` removed from `package.json`; Webview HTML never receives tokens or `AGNES_API_KEY`.

---

## 4. Backend Integration & HTTP Error Matrix Results

Tested via `vscode-operatorlab/src/test/extension.test.ts` and new `src/test/integration.test.ts`:

- **Verified HTTP error mapping**: `401`, `403`, `404`, `409`, `422`, `429`, `500` all map cleanly to typed `ApiError`.
- **Verified transport failures**: Network unavailable (`TypeError: fetch failed` → `network_error`), request timeout (`AbortError` → `timeout`), and malformed JSON (`invalid_json`).
- **Verified request contract**: `POST /api/v1/experiments/{id}/candidates/generate` sends Bearer JWT header and validates `CandidateBatchResponse`.
- **Live Agnes generation**: **BLOCKED** (`AGNES_API_KEY` not configured on backend).

---

## 5. Webview Results (HTML/Security/Invariant Verified)

- **CSP**: Emits strict `default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-<random>';`.
- **Empty state**: Renders cleanly with `"Signed out"` badge and primary action buttons.
- **Mixed batch rendering**: Verified with passing, failing (`40.0x` raw speedup withheld), duplicate, and invalid-syntax candidates — `4.000×` displayed for verified pass; `40.000×` **never** appears for the failed candidate.
- **XSS escaping**: Verified untrusted `<script>evil()</script>` in candidate source and `<b>xss</b>` in user email are HTML-escaped in both dashboard and side-by-side comparison views.
- *Note*: Live Chromium script execution inside a VS Code Electron Webview pane remains unverified until launched in Extension Development Host.

---

## 6. Packaging Results (`.vsix`)

- **Command**: `npx --yes @vscode/vsce package --no-dependencies --out agnes-operatorlab-1.1.0.vsix`
- **Result**: **PASS** (`agnes-operatorlab-1.1.0.vsix`, **23 files, 32.88 KB**).
- **Contents verified**:
  - Included: `package.json`, `readme.md`, `changelog.md`, `dist/*.js` + `*.js.map`.
  - Excluded: `.env`, credentials, `src/**`, `node_modules/**`, `.vscode/**`, `tsconfig.json`.
  - Minor packaging notes:
    1. `vsce` warned `LICENSE, LICENSE.md, or LICENSE.txt not found`.
    2. `dist/test/*` (4 compiled test files) are included in the VSIX (harmless, can be added to `.vscodeignore`).
- Not published to the VS Code Marketplace.

---

## 7. Automated Test Results

### VS Code Extension (`npm test`)
- Command: `tsc -p ./ && node --test dist/test/extension.test.js dist/test/integration.test.js`
- Result: **23 passed, 0 failed, 0 skipped** (`6 suites`, `363.08ms`):
  - `AuthService & URL security`: 2/2
  - `analyzeLocalSelection`: 2/2
  - `candidateParser & correctness-first gate`: 3/3
  - `AgnesApiClient`: 4/4
  - `AgnesApiClient HTTP error matrix`: 9/9
  - `Webview rendering & correctness-first invariants`: 3/3

### Backend Regression Suite (`pytest -v` in WSL2 Ubuntu)
- Result: **44 passed, 0 failed, 0 skipped, 1 warning** (`85.57s`).
  - `test_agnes.py`: 6/6
  - `test_api.py`: 6/6
  - `test_candidate_api_and_jobs.py`: 5/5
  - `test_candidate_generation.py`: 6/6
  - `test_engine.py`: 17/17
  - `test_mcp.py`: 4/4

---

## 8. Remaining Blockers

1. **Interactive Extension Development Host test**: Run `code --extensionDevelopmentPath=d:\codered\vscode-operatorlab` (or `@vscode/test-electron`) in a GUI session to verify live activation, QuickPick UX, and Webview `postMessage` round-trips.
2. **Live Agnes provider smoke test**: Requires `AGNES_API_KEY`.
3. **Minor packaging cleanup**: Add `dist/test/**` to `.vscodeignore` and include a `LICENSE` file before any Marketplace publish.

---

## 9. Final Verdict

- **PARTIAL PASS** — All unit tests, HTTP error matrix (`401/403/404/409/422/429/500`/network/timeout), Webview CSP/escaping/correctness-first invariants, VSIX packaging (`32.88 KB`, zero secrets), and backend regression (`44/44`) passed. Only interactive Extension Development Host execution and live Agnes provider generation remain unverified.
