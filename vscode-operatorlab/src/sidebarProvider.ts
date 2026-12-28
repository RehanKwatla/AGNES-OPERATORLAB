import * as vscode from 'vscode'
import {
  WorkbenchState,
  classifyBenchmarkOutcome,
  computeActiveStage,
  mapExecutionLifecycle,
} from './workflow'

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function fmtMs(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—'
  return `${(seconds * 1000).toFixed(3)} ms`
}

function fmtErr(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return v.toExponential(2)
}

function fmtBytesToMb(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return '—'
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export class OperatorLabSidebarProvider implements vscode.WebviewViewProvider {
  public static readonly viewType = 'operatorlab.workbench'
  private view?: vscode.WebviewView

  constructor(
    private state: WorkbenchState,
    private readonly onMessage: (msg: Record<string, unknown>) => Promise<void>,
  ) {}

  public resolveWebviewView(webviewView: vscode.WebviewView): void {
    this.view = webviewView
    webviewView.webview.options = { enableScripts: true }
    webviewView.webview.onDidReceiveMessage(async (msg: Record<string, unknown>) => {
      await this.onMessage(msg)
    })
    this.render()
  }

  public updateState(next: WorkbenchState): void {
    this.state = next
    this.render()
  }

  public reveal(): void {
    this.view?.show(true)
  }

  private render(): void {
    if (!this.view) return
    const s = this.state
    const activeOp = s.operators.find((o) => o.code === s.workload.operatorCode)
    const executable = activeOp?.executable ?? s.workload.operatorCode === 'sparse-gemm'
    const activeStage = computeActiveStage(s)
    const benchmark = classifyBenchmarkOutcome(s.runResults)
    const lifecycle =
      s.executionLifecycle === 'queued' || s.executionLifecycle === 'executing'
        ? s.executionLifecycle
        : mapExecutionLifecycle(s.runResults, s.approvalState)

    const isRunning = lifecycle === 'queued' || lifecycle === 'executing'
    const isAuthenticated = Boolean(s.userEmail)
    const connLabel = s.connected
      ? isAuthenticated
        ? s.userEmail || 'Connected'
        : 'Sign in required'
      : 'Disconnected'

    const connDotClass = s.connected
      ? isAuthenticated
        ? 'dot-ok'
        : 'dot-warn'
      : 'dot-err'

    const opOptions = (
      s.operators.length
        ? s.operators
        : [
            {
              code: 'sparse-gemm',
              name: 'Sparse GEMM',
              executable: true,
              category: 'Linear Algebra',
              summary: '',
              complexity: '',
            },
          ]
    )
      .map((op) => {
        const tag = op.executable ? 'Executable' : 'Catalog only'
        const sel = op.code === s.workload.operatorCode ? 'selected' : ''
        return `<option value="${escapeHtml(op.code)}" ${sel}>${escapeHtml(op.name)} (${tag})</option>`
      })
      .join('')

    const historyItems = s.history
      .slice(0, 12)
      .map((h) => {
        const verStatus = h.verification_status?.toUpperCase() || h.run_status || h.status
        const spd =
          h.verification_status === 'pass' && h.speedup != null
            ? ` · ${h.speedup.toFixed(2)}×`
            : ''
        return `<button type="button" class="hist-row" data-action="loadHistory" data-exp-id="${escapeHtml(h.experiment_id)}">
          <span class="hist-main">${escapeHtml(h.operator_name || h.name)}</span>
          <span class="hist-meta">${escapeHtml(verStatus)}${escapeHtml(spd)}</span>
        </button>`
      })
      .join('')

    const findingsHtml =
      s.analysis?.findings?.length
        ? s.analysis.findings
            .slice(0, 4)
            .map(
              (f) =>
                `<li>
                  <strong>${escapeHtml(f.title)}</strong> <span class="muted">(${escapeHtml(f.severity)})</span>
                  ${f.action ? ` — ${escapeHtml(f.action)}` : ''}
                  ${f.evidence ? `<div class="muted"><code>${escapeHtml(f.evidence)}</code></div>` : ''}
                </li>`,
            )
            .join('')
        : ''

    const latestSuggestion = s.experiment?.sources
      ? [...s.experiment.sources].reverse().find((src) => src.role === 'suggestion')
      : undefined
    const hasCandidate = Boolean(s.candidateCode.trim())

    const ver = s.runResults?.verification
    const bench = s.runResults?.benchmark
    const verifiedPass = ver?.status === 'pass' && s.runResults?.run.status === 'succeeded'

    const verifyBadgeClass =
      benchmark === 'Verified and faster' || benchmark === 'Verified with no meaningful improvement'
        ? 'badge-ok'
        : benchmark === 'Verified but slower'
          ? 'badge-warn'
          : benchmark === 'Verification failed' || benchmark === 'Execution failed'
            ? 'badge-err'
            : 'badge-muted'

    const baseSec = bench?.baseline_median_seconds
    const candSec = bench?.candidate_median_seconds
    const maxSec = Math.max(baseSec ?? 0, candSec ?? 0, 1e-9)
    const baseBarPct = baseSec != null ? Math.max(6, Math.round((baseSec / maxSec) * 100)) : 0
    const candBarPct = candSec != null ? Math.max(6, Math.round((candSec / maxSec) * 100)) : 0

    const env = s.runResults?.run.execution_environment ?? {}
    const exp = s.experiment
    const lineStart = s.selection ? s.selection.range.startLine + 1 : 0
    const lineEnd = s.selection ? s.selection.range.endLine + 1 : 0

    this.view.webview.html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  :root {
    --radius: 3px;
  }
  * { box-sizing: border-box; }
  body {
    font-family: var(--vscode-font-family);
    font-size: var(--vscode-font-size);
    color: var(--vscode-foreground);
    background: var(--vscode-sideBar-background);
    margin: 0;
    padding: 8px 10px 18px;
    line-height: 1.4;
  }
  .topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    padding-bottom: 8px;
    margin-bottom: 8px;
    border-bottom: 1px solid var(--vscode-panel-border);
  }
  .conn {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
    font-size: 11px;
    color: var(--vscode-descriptionForeground);
  }
  .conn span.text {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex: 0 0 auto;
  }
  .dot-ok { background: var(--vscode-testing-iconPassed, #2ea043); }
  .dot-warn { background: var(--vscode-editorWarning-foreground, #d29922); }
  .dot-err { background: var(--vscode-testing-iconFailed, #f85149); }
  .topbar-actions {
    display: flex;
    gap: 4px;
    flex: 0 0 auto;
  }
  .icon-btn {
    background: transparent;
    color: var(--vscode-foreground);
    border: 1px solid var(--vscode-panel-border);
    border-radius: var(--radius);
    padding: 2px 6px;
    font-size: 11px;
    cursor: pointer;
  }
  .icon-btn:hover { background: var(--vscode-list-hoverBackground); }
  .notice {
    padding: 6px 8px;
    margin-bottom: 8px;
    border-left: 2px solid var(--vscode-editorInfo-foreground, #3794ff);
    background: var(--vscode-textBlockQuote-background);
    font-size: 11px;
  }
  .notice.err { border-left-color: var(--vscode-testing-iconFailed, #f85149); }
  .notice.warn { border-left-color: var(--vscode-editorWarning-foreground, #d29922); }
  .drawer {
    border: 1px solid var(--vscode-panel-border);
    border-radius: var(--radius);
    padding: 8px;
    margin-bottom: 8px;
    background: var(--vscode-editor-background);
  }
  .stage {
    border-bottom: 1px solid var(--vscode-panel-border);
    padding: 8px 0;
  }
  .stage:last-of-type { border-bottom: none; }
  .stage > summary {
    cursor: pointer;
    list-style: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-weight: 600;
    font-size: 12px;
    padding: 2px 0;
  }
  .stage > summary::-webkit-details-marker { display: none; }
  .stage-body {
    padding-top: 8px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .stage-tag {
    font-size: 10px;
    font-weight: 500;
    color: var(--vscode-descriptionForeground);
  }
  .row {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    align-items: center;
  }
  .grid-2 {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
  }
  .grid-3 {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
  }
  label.field {
    display: flex;
    flex-direction: column;
    gap: 2px;
    font-size: 11px;
    color: var(--vscode-descriptionForeground);
  }
  input, select {
    width: 100%;
    background: var(--vscode-input-background);
    color: var(--vscode-input-foreground);
    border: 1px solid var(--vscode-input-border, var(--vscode-panel-border));
    border-radius: var(--radius);
    padding: 4px 6px;
    font-family: var(--vscode-font-family);
    font-size: 12px;
  }
  button.primary {
    background: var(--vscode-button-background);
    color: var(--vscode-button-foreground);
    border: none;
    border-radius: var(--radius);
    padding: 5px 10px;
    font-size: 12px;
    cursor: pointer;
  }
  button.primary:hover:not(:disabled) { background: var(--vscode-button-hoverBackground); }
  button.secondary {
    background: var(--vscode-button-secondaryBackground);
    color: var(--vscode-button-secondaryForeground);
    border: none;
    border-radius: var(--radius);
    padding: 5px 10px;
    font-size: 12px;
    cursor: pointer;
  }
  button.secondary:hover:not(:disabled) { background: var(--vscode-button-secondaryHoverBackground); }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  .meta-line {
    font-size: 11px;
    color: var(--vscode-descriptionForeground);
    word-break: break-word;
  }
  .meta-line strong { color: var(--vscode-foreground); font-weight: 600; }
  .label {
    font-size: 11px;
    font-weight: 600;
    color: var(--vscode-foreground);
    margin-bottom: 2px;
  }
  .muted { color: var(--vscode-descriptionForeground); font-size: 11px; }
  .subblock {
    padding-top: 6px;
    border-top: 1px solid var(--vscode-panel-border);
  }
  .compact-list {
    margin: 2px 0 0;
    padding-left: 16px;
    font-size: 11px;
  }
  .compact-list li { margin-bottom: 4px; }
  .badge {
    display: inline-block;
    padding: 1px 6px;
    border-radius: var(--radius);
    font-size: 10px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.03em;
  }
  .badge-ok { background: rgba(46, 160, 67, 0.16); color: var(--vscode-testing-iconPassed, #2ea043); }
  .badge-warn { background: rgba(210, 153, 34, 0.16); color: var(--vscode-editorWarning-foreground, #d29922); }
  .badge-err { background: rgba(248, 81, 73, 0.16); color: var(--vscode-testing-iconFailed, #f85149); }
  .badge-muted { background: var(--vscode-badge-background); color: var(--vscode-badge-foreground); }
  .kv-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
    padding: 6px;
    border: 1px solid var(--vscode-panel-border);
    border-radius: var(--radius);
    background: var(--vscode-editor-background);
  }
  .kv-item .k { font-size: 10px; color: var(--vscode-descriptionForeground); }
  .kv-item .v { font-size: 12px; font-weight: 600; font-family: var(--vscode-editor-font-family); }
  .bar-wrap { display: flex; flex-direction: column; gap: 4px; font-size: 11px; }
  .bar-row { display: grid; grid-template-columns: 62px 1fr 64px; align-items: center; gap: 6px; }
  .bar-track { height: 6px; background: var(--vscode-panel-border); border-radius: 2px; overflow: hidden; }
  .bar-fill-base { height: 100%; background: var(--vscode-descriptionForeground); }
  .bar-fill-cand { height: 100%; background: var(--vscode-textLink-foreground, #3794ff); }
  .hist-row {
    width: 100%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: transparent;
    color: var(--vscode-foreground);
    border: none;
    border-bottom: 1px solid var(--vscode-panel-border);
    padding: 5px 2px;
    font-size: 11px;
    cursor: pointer;
    text-align: left;
  }
  .hist-row:last-child { border-bottom: none; }
  .hist-row:hover { background: var(--vscode-list-hoverBackground); }
  .hist-meta { color: var(--vscode-descriptionForeground); }
  details.subdetails summary {
    cursor: pointer;
    font-size: 11px;
    color: var(--vscode-textLink-foreground);
    user-select: none;
  }
  code { font-family: var(--vscode-editor-font-family); font-size: 11px; }
</style>
</head>
<body>

<div class="topbar">
  <div class="conn" title="${escapeHtml(s.apiUrl)}">
    <span class="dot ${connDotClass}"></span>
    <span class="text">${escapeHtml(connLabel)}</span>
  </div>
  <div class="topbar-actions">
    <button type="button" class="icon-btn" data-action="toggleHistory" title="Toggle experiment history">History (${s.history.length})</button>
    <button type="button" class="icon-btn" data-action="${isAuthenticated ? 'signOut' : 'signIn'}">${isAuthenticated ? 'Sign Out' : 'Sign In'}</button>
    <button type="button" class="icon-btn" data-action="openSettings" title="Extension settings">Settings</button>
  </div>
</div>

${s.connectionError ? `<div class="notice err">${escapeHtml(s.connectionError)}</div>` : ''}
${s.lastError ? `<div class="notice err">${escapeHtml(s.lastError)}</div>` : ''}
${s.analysisError ? `<div class="notice err">${escapeHtml(s.analysisError)}</div>` : ''}
${!executable ? `<div class="notice warn">${escapeHtml(activeOp?.name || s.workload.operatorCode)} is catalog-only. Only Sparse GEMM executes in the numerical engine.</div>` : ''}

<div class="drawer" id="historyDrawer" style="display:none;">
  <div class="row" style="justify-content:space-between; margin-bottom:4px;">
    <span class="label">Recent Experiments</span>
    <button type="button" class="icon-btn" data-action="refreshHistory">Refresh</button>
  </div>
  ${historyItems || '<div class="muted">No recorded runs yet.</div>'}
</div>

<!-- 1. ANALYZE -->
<details class="stage" ${activeStage === 'analyze' || !s.analysis ? 'open' : ''}>
  <summary>
    <span>1. Analyze</span>
    <span class="stage-tag">${s.selection ? (s.selection.functionName || 'Selection ready') : 'No selection'}</span>
  </summary>
  <div class="stage-body">
    ${
      s.selection
        ? `<div class="meta-line">
            ${s.selection.functionName ? `<strong>${escapeHtml(s.selection.functionName)}</strong> · ` : ''}
            <code>${escapeHtml(s.selection.filename)}:${lineStart}–${lineEnd}</code>
          </div>`
        : `<div class="muted">Select a Python numerical function in the editor and right-click <strong>AGNES: Analyze Selected Code</strong>, or capture the active selection below.</div>`
    }

    <label class="field">
      Operator
      <select id="operatorSelect">${opOptions}</select>
    </label>

    <div class="row">
      <button type="button" class="secondary" data-action="captureSelection">Capture Selection</button>
      <button type="button" class="primary" data-action="runAnalysis" ${!isAuthenticated || s.analysisStatus === 'loading' ? 'disabled' : ''}>
        ${s.analysisStatus === 'loading' ? 'Analyzing…' : 'Analyze Function'}
      </button>
    </div>

    ${
      s.analysis
        ? `<div class="subblock">
            <div class="row" style="justify-content:space-between;">
              <span class="label">AI Findings</span>
              <span class="muted">Hypothesis · Not a measurement</span>
            </div>
            ${s.analysis.summary ? `<div class="muted" style="margin-bottom:4px;">${escapeHtml(s.analysis.summary)}</div>` : ''}
            ${findingsHtml ? `<ul class="compact-list">${findingsHtml}</ul>` : ''}
            ${
              s.analysis.model
                ? `<details class="subdetails" style="margin-top:4px;"><summary>Model metadata</summary><div class="muted">Model: ${escapeHtml(s.analysis.model)} · Prompt ${escapeHtml(s.analysis.prompt_version)}</div></details>`
                : ''
            }
          </div>`
        : ''
    }
  </div>
</details>

<!-- 2. EXPERIMENT -->
<details class="stage" ${activeStage === 'experiment' || activeStage === 'analyze' ? 'open' : ''}>
  <summary>
    <span>2. Experiment</span>
    <span class="stage-tag">${s.workload.rows}×${s.workload.inner_dim}×${s.workload.cols} · atol ${s.workload.atol.toExponential(0)}</span>
  </summary>
  <div class="stage-body">
    <div class="grid-3">
      <label class="field">Rows<input id="wlRows" type="number" min="1" max="512" value="${s.workload.rows}" /></label>
      <label class="field">Inner K<input id="wlInner" type="number" min="1" max="512" value="${s.workload.inner_dim}" /></label>
      <label class="field">Cols<input id="wlCols" type="number" min="1" max="512" value="${s.workload.cols}" /></label>
    </div>
    <div class="grid-2">
      <label class="field">Density (0–1]<input id="wlDensity" type="number" step="0.01" min="0.01" max="1" value="${s.workload.density ?? 0.25}" /></label>
      <label class="field">Tolerance (atol)<input id="wlAtol" type="number" step="1e-6" min="1e-12" max="1" value="${s.workload.atol}" /></label>
    </div>
    <details class="subdetails">
      <summary>Advanced settings (seed, experiment name)</summary>
      <div class="grid-2" style="margin-top:6px;">
        <label class="field">Seed<input id="wlSeed" type="number" min="0" value="${s.workload.seed}" /></label>
        <label class="field">Name<input id="wlName" type="text" value="${escapeHtml(s.workload.name)}" /></label>
      </div>
    </details>
    <div class="row">
      <button type="button" class="secondary" data-action="saveWorkload">Apply Workload</button>
    </div>
  </div>
</details>

<!-- 3. OPTIMIZE -->
<details class="stage" ${activeStage === 'optimize' || hasCandidate ? 'open' : ''}>
  <summary>
    <span>3. Optimize</span>
    <span class="stage-tag">${escapeHtml(s.approvalState)}</span>
  </summary>
  <div class="stage-body">
    <div class="row">
      <button type="button" class="secondary" data-action="suggestCandidate" ${!isAuthenticated ? 'disabled' : ''}>
        ${hasCandidate ? 'Regenerate Candidate' : 'Generate Optimization'}
      </button>
      <button type="button" class="secondary" data-action="openDiff" ${!hasCandidate ? 'disabled' : ''}>Review Changes</button>
      <button type="button" class="secondary" data-action="editCandidateInEditor" ${!hasCandidate && !s.selection ? 'disabled' : ''}>Edit in Editor</button>
    </div>

    ${
      hasCandidate
        ? `<div class="subblock">
            ${latestSuggestion?.model_name ? `<div class="muted" style="margin-bottom:4px;">Candidate generated by ${escapeHtml(latestSuggestion.model_name)}. Hypothesis — verify before trusting speedup.</div>` : ''}
            ${s.candidateModifiedSinceApproval ? `<div class="notice warn">Candidate modified since last approval. Re-approve before running.</div>` : ''}
            <div class="row">
              <button type="button" class="primary" data-action="approveAndRun" ${!executable || isRunning ? 'disabled' : ''}>
                ${isRunning ? escapeHtml(lifecycle) : 'Approve & Run'}
              </button>
              <button type="button" class="secondary" data-action="rejectCandidate" ${isRunning ? 'disabled' : ''}>Reject</button>
              ${s.approvalState === 'approved' ? `<button type="button" class="secondary" data-action="runVerify" ${!executable || isRunning ? 'disabled' : ''}>Run Only</button>` : ''}
            </div>
          </div>`
        : `<div class="muted">Generate a candidate optimization or open a candidate in the editor to review and verify.</div>`
    }
  </div>
</details>

<!-- 4. RESULTS -->
<details class="stage" ${activeStage === 'results' || s.runResults || isRunning ? 'open' : ''}>
  <summary>
    <span>4. Results</span>
    <span class="stage-tag">${escapeHtml(lifecycle)}</span>
  </summary>
  <div class="stage-body">
    ${
      isRunning
        ? `<div class="row" style="justify-content:space-between;">
            <span class="muted">Execution state: <strong>${escapeHtml(lifecycle)}</strong></span>
            <button type="button" class="secondary" data-action="cancelRun">Cancel</button>
          </div>`
        : ''
    }

    ${
      s.runResults
        ? `<div class="row" style="justify-content:space-between;">
            <span class="badge ${verifyBadgeClass}">${escapeHtml(benchmark)}</span>
            <span class="muted">Ref-based check · not formal proof</span>
          </div>

          <div class="kv-grid">
            <div class="kv-item">
              <div class="k">Verification</div>
              <div class="v">${ver?.status?.toUpperCase() || '—'}</div>
            </div>
            <div class="kv-item">
              <div class="k">Speedup</div>
              <div class="v">${verifiedPass && bench?.speedup != null ? `${bench.speedup.toFixed(2)}×` : 'Withheld'}</div>
            </div>
            <div class="kv-item">
              <div class="k">Max Abs Error</div>
              <div class="v">${fmtErr(ver?.max_abs_error)}</div>
            </div>
            <div class="kv-item">
              <div class="k">Tolerance (atol)</div>
              <div class="v">${fmtErr(ver?.atol ?? exp?.atol ?? s.workload.atol)}</div>
            </div>
            <div class="kv-item">
              <div class="k">Baseline Median</div>
              <div class="v">${fmtMs(baseSec)}</div>
            </div>
            <div class="kv-item">
              <div class="k">Candidate Median</div>
              <div class="v">${fmtMs(candSec)}</div>
            </div>
            ${
              bench
                ? `<div class="kv-item"><div class="k">Baseline Memory</div><div class="v">${fmtBytesToMb(bench.baseline_peak_tracemalloc_bytes)}</div></div>
                   <div class="kv-item"><div class="k">Candidate Memory</div><div class="v">${fmtBytesToMb(bench.candidate_peak_tracemalloc_bytes)}</div></div>`
                : ''
            }
          </div>

          ${
            baseSec != null && candSec != null && verifiedPass
              ? `<div class="bar-wrap">
                  <div class="bar-row">
                    <span class="muted">Baseline</span>
                    <div class="bar-track"><div class="bar-fill-base" style="width:${baseBarPct}%"></div></div>
                    <span class="muted">${fmtMs(baseSec)}</span>
                  </div>
                  <div class="bar-row">
                    <span class="muted">Candidate</span>
                    <div class="bar-track"><div class="bar-fill-cand" style="width:${candBarPct}%"></div></div>
                    <span class="muted">${fmtMs(candSec)}</span>
                  </div>
                </div>`
              : ''
          }

          ${s.runResults.run.error_message ? `<div class="notice err">${escapeHtml(s.runResults.run.error_message)}</div>` : ''}

          <div class="row">
            <button type="button" class="primary" data-action="applyVerified" ${!verifiedPass || s.approvalState !== 'approved' ? 'disabled' : ''}>Apply Verified Optimization</button>
            <button type="button" class="secondary" data-action="copyReport">Copy Report</button>
          </div>

          <details class="subdetails">
            <summary>Experiment report &amp; metadata</summary>
            <div class="meta-line" style="margin-top:6px;">
              <div><strong>Experiment:</strong> <code>${escapeHtml(exp?.id || '—')}</code></div>
              <div><strong>Run:</strong> <code>${escapeHtml(s.runResults.run.id)}</code></div>
              <div><strong>Operator:</strong> ${escapeHtml(exp?.operator_code || s.workload.operatorCode)}</div>
              <div><strong>Dimensions:</strong> ${exp?.rows ?? s.workload.rows}×${exp?.cols ?? s.workload.cols}×${exp?.inner_dim ?? s.workload.inner_dim} (density ${exp?.density ?? s.workload.density ?? '—'}, seed ${exp?.seed ?? s.workload.seed})</div>
              <div><strong>Repetitions:</strong> ${bench ? bench.candidate_sample_seconds.length : '—'}</div>
              <div><strong>Environment:</strong> Python ${escapeHtml(String(env.python ?? '—'))}, NumPy ${escapeHtml(String(env.numpy ?? '—'))}, SciPy ${escapeHtml(String(env.scipy ?? '—'))}</div>
              ${s.runResults.run.finished_at ? `<div><strong>Timestamp:</strong> ${escapeHtml(s.runResults.run.finished_at)}</div>` : ''}
            </div>
            <div class="row" style="margin-top:6px;">
              <button type="button" class="secondary" data-action="openReportDoc">Open Full Report</button>
            </div>
          </details>`
        : `<div class="muted">Run an approved candidate to inspect mathematical verification and measured runtime.</div>`
    }
  </div>
</details>

<script>
  const vscode = acquireVsCodeApi();
  const baseWorkload = ${JSON.stringify(s.workload)};
  function readWorkload() {
    const densityRaw = document.getElementById('wlDensity')?.value;
    return {
      ...baseWorkload,
      operatorCode: document.getElementById('operatorSelect')?.value || baseWorkload.operatorCode,
      rows: Number(document.getElementById('wlRows')?.value),
      inner_dim: Number(document.getElementById('wlInner')?.value),
      cols: Number(document.getElementById('wlCols')?.value),
      density: densityRaw === '' ? null : Number(densityRaw),
      atol: Number(document.getElementById('wlAtol')?.value),
      seed: Number(document.getElementById('wlSeed')?.value),
      name: document.getElementById('wlName')?.value || baseWorkload.name,
    };
  }
  document.getElementById('operatorSelect')?.addEventListener('change', () => {
    vscode.postMessage({ action: 'updateWorkload', workload: readWorkload() });
  });
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const action = btn.getAttribute('data-action');
    if (action === 'toggleHistory') {
      const el = document.getElementById('historyDrawer');
      if (el) el.style.display = el.style.display === 'none' ? 'block' : 'none';
      return;
    }
    if (action === 'saveWorkload') {
      vscode.postMessage({ action, workload: readWorkload() });
      return;
    }
    if (action === 'loadHistory') {
      vscode.postMessage({ action, id: btn.getAttribute('data-exp-id') });
      return;
    }
    vscode.postMessage({ action });
  });
</script>
</body>
</html>`
  }
}
