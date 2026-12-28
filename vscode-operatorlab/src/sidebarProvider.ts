import * as crypto from 'node:crypto'
import * as vscode from 'vscode'
import {
  classifyBenchmarkOutcome,
  validateWorkload,
  type WorkbenchState,
} from './workflow'

function escapeHtml(value: unknown): string {
  return String(value ?? '')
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

function fmtBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return '—'
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${bytes} B`
}

export class OperatorLabSidebarProvider implements vscode.WebviewViewProvider {
  private view?: vscode.WebviewView
  private state: WorkbenchState

  constructor(
    initialState: WorkbenchState,
    private readonly onMessage: (msg: Record<string, unknown>) => Promise<void>,
  ) {
    this.state = initialState
  }

  resolveWebviewView(webviewView: vscode.WebviewView): void {
    this.view = webviewView
    webviewView.webview.options = { enableScripts: true }
    webviewView.webview.onDidReceiveMessage(async (msg: Record<string, unknown>) => {
      await this.onMessage(msg)
    })
    this.render()
  }

  updateState(next: WorkbenchState): void {
    this.state = next
    this.render()
  }

  reveal(): void {
    this.view?.show?.(true)
  }

  private render(): void {
    if (!this.view) return
    const s = this.state
    const nonce = crypto.randomBytes(16).toString('hex')
    const csp = `default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';`

    const selectedOp = s.operators.find(o => o.code === s.workload.operatorCode)
    const workloadErrors = validateWorkload(s.workload, s.operators)
    const isExecutable = selectedOp ? selectedOp.executable : s.workload.operatorCode === 'sparse-gemm'
    const benchClass = classifyBenchmarkOutcome(s.runResults)
    const ver = s.runResults?.verification
    const bench = s.runResults?.benchmark
    const verifiedPass = ver?.status === 'pass' && s.runResults?.run.status === 'succeeded'

    const baseMed = bench?.baseline_median_seconds ?? 0
    const candMed = bench?.candidate_median_seconds ?? 0
    const maxMed = Math.max(baseMed, candMed, 1e-12)
    const basePct = bench ? Math.max(8, Math.round((baseMed / maxMed) * 100)) : 0
    const candPct = bench ? Math.max(8, Math.round((candMed / maxMed) * 100)) : 0

    const firstCase = ver?.cases?.[0] as Record<string, unknown> | undefined
    const refShape = firstCase?.reference_output && typeof firstCase.reference_output === 'object'
      ? JSON.stringify((firstCase.reference_output as { shape?: unknown }).shape ?? '—')
      : '—'
    const candShape = firstCase?.candidate_output && typeof firstCase.candidate_output === 'object'
      ? JSON.stringify((firstCase.candidate_output as { shape?: unknown }).shape ?? '—')
      : '—'

    const opOptions = (s.operators.length > 0
      ? s.operators
      : [{ code: 'sparse-gemm', name: 'Sparse GEMM', category: 'Matrix', summary: '', complexity: 'SpGEMM', executable: true }]
    )
      .map(
        o =>
          `<option value="${escapeHtml(o.code)}" ${o.code === s.workload.operatorCode ? 'selected' : ''}>${escapeHtml(o.name)} (${o.executable ? 'executable' : 'catalog-only'})</option>`,
      )
      .join('')

    const projectOptions = s.projects.length > 0
      ? s.projects
          .map(
            p =>
              `<option value="${escapeHtml(p.id)}" ${p.id === s.workload.projectId ? 'selected' : ''}>${escapeHtml(p.name)}</option>`,
          )
          .join('')
      : '<option value="">No projects (sign in &amp; create one)</option>'

    const findingsHtml = s.analysis?.findings?.length
      ? s.analysis.findings
          .map(
            f =>
              `<div class="item">
                <div class="row"><b>[${escapeHtml(f.severity)}] ${escapeHtml(f.title)}</b><span class="tag">Not a measurement</span></div>
                <div class="muted">${escapeHtml(f.evidence)}</div>
                <div class="hint">Strategy: ${escapeHtml(f.action)}</div>
              </div>`,
          )
          .join('')
      : '<div class="muted">No AI findings yet.</div>'

    const historyHtml = s.history.length > 0
      ? s.history
          .slice(0, 12)
          .map(
            h =>
              `<div class="item">
                <div class="row"><b>${escapeHtml(h.name)}</b><span class="badge ${h.verification_status === 'pass' ? 'ok' : h.verification_status === 'fail' ? 'err' : ''}">${escapeHtml(h.verification_status ?? h.status)}</span></div>
                <div class="muted">${escapeHtml(h.operator_name)} · ${escapeHtml(h.experiment_id.slice(0, 8))} · Speedup: ${h.verification_status === 'pass' && h.speedup != null ? `${h.speedup.toFixed(2)}×` : '—'}</div>
                <button class="btn-sec btn-sm" data-action="loadHistory" data-id="${escapeHtml(h.experiment_id)}">Reopen</button>
              </div>`,
          )
          .join('')
      : '<div class="muted">No experiment history loaded.</div>'

    this.view.webview.html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta http-equiv="Content-Security-Policy" content="${csp}" />
<style>
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 8px;
    font-family: var(--vscode-font-family);
    font-size: var(--vscode-font-size, 12px);
    color: var(--vscode-foreground);
    background: var(--vscode-sideBar-background);
  }
  details {
    border: 1px solid var(--vscode-panel-border, rgba(128,128,128,0.25));
    border-radius: 4px;
    margin-bottom: 8px;
    background: var(--vscode-editor-background);
  }
  summary {
    cursor: pointer;
    padding: 6px 8px;
    font-weight: 600;
    display: flex;
    justify-content: space-between;
    align-items: center;
    user-select: none;
  }
  .body { padding: 8px; border-top: 1px solid var(--vscode-panel-border, rgba(128,128,128,0.2)); }
  .row { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 6px; }
  label { display: block; font-size: 11px; color: var(--vscode-descriptionForeground); margin-bottom: 2px; }
  input, select, textarea {
    width: 100%; padding: 4px 6px;
    background: var(--vscode-input-background);
    color: var(--vscode-input-foreground);
    border: 1px solid var(--vscode-input-border, rgba(128,128,128,0.35));
    border-radius: 3px;
    font-family: inherit; font-size: 12px;
  }
  textarea { font-family: var(--vscode-editor-font-family, monospace); min-height: 76px; resize: vertical; }
  button {
    width: 100%; margin-top: 6px; padding: 5px 8px; border: 0; border-radius: 3px;
    background: var(--vscode-button-background);
    color: var(--vscode-button-foreground);
    cursor: pointer; font-size: 12px; font-weight: 600;
  }
  button:hover:not(:disabled) { background: var(--vscode-button-hoverBackground); }
  button:disabled { opacity: 0.45; cursor: default; }
  .btn-sec {
    background: var(--vscode-button-secondaryBackground);
    color: var(--vscode-button-secondaryForeground);
  }
  .btn-sec:hover:not(:disabled) { background: var(--vscode-button-secondaryHoverBackground); }
  .btn-sm { width: auto; padding: 3px 8px; font-size: 11px; margin-top: 4px; }
  .btn-row { display: flex; gap: 6px; margin-top: 6px; }
  .btn-row > button { margin-top: 0; }
  .badge {
    font-size: 10px; padding: 1px 6px; border-radius: 10px;
    background: var(--vscode-badge-background); color: var(--vscode-badge-foreground);
  }
  .ok { background: #1e7e4f; color: #fff; }
  .err { background: #b4232c; color: #fff; }
  .warn { background: #9a6700; color: #fff; }
  .tag { font-size: 10px; color: var(--vscode-descriptionForeground); border: 1px solid var(--vscode-panel-border, rgba(128,128,128,0.35)); padding: 0 4px; border-radius: 3px; }
  .muted { color: var(--vscode-descriptionForeground); font-size: 11px; margin-top: 3px; }
  .hint { font-size: 11px; margin-top: 3px; }
  .alert { color: var(--vscode-errorForeground, #f48771); font-size: 11px; margin-top: 4px; }
  .item { padding: 6px 0; border-bottom: 1px solid var(--vscode-panel-border, rgba(128,128,128,0.18)); }
  .item:last-child { border-bottom: 0; }
  .bar-track { height: 7px; background: var(--vscode-input-background); border-radius: 3px; overflow: hidden; margin-top: 3px; }
  .bar-fill { height: 100%; background: var(--vscode-progressBar-background, #3b82f6); }
  .kv { display: flex; justify-content: space-between; font-size: 11px; padding: 2px 0; }
</style>
</head>
<body>
  ${s.lastError ? `<div class="alert" style="margin-bottom:8px;">${escapeHtml(s.lastError)}</div>` : ''}

  <details open>
    <summary>1. Connection Status <span class="badge ${s.connected ? 'ok' : 'err'}">${s.connected ? 'Connected' : 'Disconnected'}</span></summary>
    <div class="body">
      <div class="kv"><span>Backend</span><span>${escapeHtml(s.apiUrl)}</span></div>
      <div class="kv"><span>User</span><span>${escapeHtml(s.userEmail ?? 'Signed out')}</span></div>
      <div class="kv"><span>Agnes AI</span><span>${s.health?.agnes_configured ? 'Configured' : 'Not configured / Unknown'}</span></div>
      ${s.connectionError ? `<div class="alert">${escapeHtml(s.connectionError)}</div>` : ''}
      <div class="btn-row">
        <button class="btn-sec" data-action="checkConnection">Check</button>
        ${s.userEmail ? '<button class="btn-sec" data-action="signOut">Sign Out</button>' : '<button data-action="signIn">Sign In</button>'}
      </div>
    </div>
  </details>

  <details open>
    <summary>2. Selected Operator <span class="badge ${isExecutable ? 'ok' : 'warn'}">${isExecutable ? 'Executable' : 'Catalog-only'}</span></summary>
    <div class="body">
      <label for="op-code">Operator</label>
      <select id="op-code">${opOptions}</select>
      ${s.selection ? `<div class="muted">Captured: ${escapeHtml(s.selection.filename)} (L${s.selection.range.startLine + 1}–L${s.selection.range.endLine + 1}, v${s.selection.documentVersion})</div>` : '<div class="muted">Select Python code and run "AGNES: Analyze Selected Code".</div>'}
      <button class="btn-sec" data-action="captureSelection">Capture Active Selection</button>
    </div>
  </details>

  <details open>
    <summary>3. Workload Configuration <span class="badge">${s.workload.rows}×${s.workload.cols}</span></summary>
    <div class="body">
      <label for="wl-project">Project</label>
      <select id="wl-project">${projectOptions}</select>
      <div class="btn-row"><button class="btn-sec btn-sm" data-action="createProject">+ New Project</button></div>
      <label for="wl-name" style="margin-top:6px;">Experiment Name</label>
      <input id="wl-name" value="${escapeHtml(s.workload.name)}" />
      <div class="grid2">
        <div><label for="wl-rows">Rows</label><input id="wl-rows" type="number" min="1" max="512" value="${s.workload.rows}" /></div>
        <div><label for="wl-cols">Columns</label><input id="wl-cols" type="number" min="1" max="512" value="${s.workload.cols}" /></div>
        <div><label for="wl-inner">Inner Dim</label><input id="wl-inner" type="number" min="1" max="512" value="${s.workload.inner_dim}" /></div>
        <div><label for="wl-density">Density</label><input id="wl-density" type="number" step="0.05" min="0.01" max="1" value="${s.workload.density ?? ''}" /></div>
        <div><label for="wl-seed">Seed</label><input id="wl-seed" type="number" min="0" value="${s.workload.seed}" /></div>
        <div><label for="wl-atol">Abs Tol (atol)</label><input id="wl-atol" type="number" step="0.000001" value="${s.workload.atol}" /></div>
      </div>
      ${workloadErrors.map(e => `<div class="alert">${escapeHtml(e)}</div>`).join('')}
      <button data-action="saveWorkload" ${!s.userEmail || workloadErrors.length > 0 ? 'disabled' : ''}>${s.experiment ? 'Update Experiment' : 'Create Experiment'}</button>
    </div>
  </details>

  <details open>
    <summary>4. AI Analysis <span class="tag">Not a measurement</span></summary>
    <div class="body">
      ${s.analysisStatus === 'loading' ? '<div class="muted">Running Agnes AI analysis…</div>' : ''}
      ${s.analysisError ? `<div class="alert">${escapeHtml(s.analysisError)}</div>` : ''}
      ${s.analysis ? `<div class="hint"><b>Model:</b> ${escapeHtml(s.analysis.model)} · <i>Not a measurement</i></div><div class="muted">${escapeHtml(s.analysis.summary)}</div>` : ''}
      ${findingsHtml}
      <div class="btn-row">
        <button class="btn-sec" data-action="runAnalysis" ${!s.experiment || s.analysisStatus === 'loading' ? 'disabled' : ''}>${s.analysisError ? 'Retry Analysis' : 'Analyze with Agnes'}</button>
        <button data-action="suggestCandidate" ${!s.experiment ? 'disabled' : ''}>Suggest Candidate</button>
      </div>
    </div>
  </details>

  <details open>
    <summary>5. Optimization Review <span class="badge ${s.approvalState === 'approved' ? 'ok' : s.approvalState === 'rejected' ? 'err' : ''}">${escapeHtml(s.approvalState)}</span></summary>
    <div class="body">
      ${s.candidateModifiedSinceApproval ? '<div class="alert">Candidate was modified after approval — re-approve and re-verify required.</div>' : ''}
      <label for="cand-code">Candidate Source</label>
      <textarea id="cand-code" spellcheck="false">${escapeHtml(s.candidateCode)}</textarea>
      <div class="btn-row">
        <button class="btn-sec" data-action="openDiff" ${!s.candidateCode.trim() ? 'disabled' : ''}>View Native Diff</button>
        <button class="btn-sec" data-action="saveCandidateEdit" ${!s.experiment || !s.candidateCode.trim() ? 'disabled' : ''}>Save Candidate</button>
      </div>
      <div class="btn-row">
        <button data-action="approveCandidate" ${!s.candidateSourceId ? 'disabled' : ''}>Approve</button>
        <button class="btn-sec" data-action="rejectCandidate" ${!s.candidateSourceId ? 'disabled' : ''}>Reject</button>
      </div>
    </div>
  </details>

  <details open>
    <summary>6. Execution Monitor <span class="badge">${escapeHtml(s.executionLifecycle)}</span></summary>
    <div class="body">
      <div class="kv"><span>Experiment</span><span>${escapeHtml(s.experiment?.name ?? 'None')}</span></div>
      <div class="kv"><span>Run ID</span><span>${escapeHtml(s.activeRunId ? s.activeRunId.slice(0, 8) : '—')}</span></div>
      <div class="btn-row">
        <button data-action="runVerify" ${!s.experiment || !isExecutable || s.approvalState !== 'approved' || s.executionLifecycle === 'queued' || s.executionLifecycle === 'executing' ? 'disabled' : ''}>Run &amp; Verify</button>
        <button class="btn-sec" data-action="cancelRun" ${!s.activeRunId || (s.executionLifecycle !== 'queued' && s.executionLifecycle !== 'executing') ? 'disabled' : ''}>Cancel</button>
      </div>
    </div>
  </details>

  <details open>
    <summary>7. Verification Results <span class="badge ${ver?.status === 'pass' ? 'ok' : ver?.status === 'fail' || ver?.status === 'error' ? 'err' : ''}">${escapeHtml(ver?.status?.toUpperCase() ?? 'N/A')}</span></summary>
    <div class="body">
      <div class="kv"><span>Reference Shape</span><span>${escapeHtml(refShape)}</span></div>
      <div class="kv"><span>Candidate Shape</span><span>${escapeHtml(candShape)}</span></div>
      <div class="kv"><span>Max Abs Error</span><span>${escapeHtml(ver?.max_abs_error ?? '—')}</span></div>
      <div class="kv"><span>Configured atol</span><span>${escapeHtml(ver?.atol ?? s.workload.atol)}</span></div>
      ${s.runResults?.run.error_message ? `<div class="alert">${escapeHtml(s.runResults.run.error_message)}</div>` : ''}
      <div class="muted">Reference-based numerical testing is empirical verification, not a formal mathematical proof.</div>
    </div>
  </details>

  <details open>
    <summary>8. Benchmark Results <span class="badge ${verifiedPass ? 'ok' : ''}">${verifiedPass && bench?.speedup != null ? `${bench.speedup.toFixed(2)}×` : '—'}</span></summary>
    <div class="body">
      <div class="kv"><span>Outcome</span><span><b>${escapeHtml(benchClass)}</b></span></div>
      <div class="kv"><span>Baseline Median</span><span>${fmtMs(bench?.baseline_median_seconds)}</span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${basePct}%"></div></div>
      <div class="kv"><span>Candidate Median</span><span>${fmtMs(bench?.candidate_median_seconds)}</span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${candPct}%"></div></div>
      <div class="kv"><span>Speedup</span><span>${verifiedPass && bench?.speedup != null ? `${bench.speedup.toFixed(3)}×` : '—'}</span></div>
      <div class="kv"><span>Baseline Memory</span><span>${fmtBytes(bench?.baseline_peak_tracemalloc_bytes)}</span></div>
      <div class="kv"><span>Candidate Memory</span><span>${fmtBytes(bench?.candidate_peak_tracemalloc_bytes)}</span></div>
      <button data-action="applyVerified" ${!verifiedPass || s.approvalState !== 'approved' || s.candidateModifiedSinceApproval ? 'disabled' : ''}>Apply Verified Optimization</button>
    </div>
  </details>

  <details>
    <summary>9. Experiment History <span class="badge">${s.history.length}</span></summary>
    <div class="body">
      <button class="btn-sec btn-sm" data-action="refreshHistory" ${!s.userEmail ? 'disabled' : ''}>Refresh History</button>
      ${historyHtml}
    </div>
  </details>

<script nonce="${nonce}">
  const vscode = acquireVsCodeApi();
  function readWorkload() {
    const densRaw = document.getElementById('wl-density').value.trim();
    return {
      projectId: document.getElementById('wl-project').value,
      name: document.getElementById('wl-name').value,
      operatorCode: document.getElementById('op-code').value,
      rows: Number(document.getElementById('wl-rows').value),
      cols: Number(document.getElementById('wl-cols').value),
      inner_dim: Number(document.getElementById('wl-inner').value),
      density: densRaw === '' ? null : Number(densRaw),
      seed: Number(document.getElementById('wl-seed').value),
      atol: Number(document.getElementById('wl-atol').value),
    };
  }
  document.getElementById('op-code')?.addEventListener('change', () => {
    vscode.postMessage({ action: 'updateWorkload', workload: readWorkload() });
  });
  for (const id of ['wl-project','wl-name','wl-rows','wl-cols','wl-inner','wl-density','wl-seed','wl-atol']) {
    document.getElementById(id)?.addEventListener('change', () => {
      vscode.postMessage({ action: 'updateWorkload', workload: readWorkload() });
    });
  }
  document.getElementById('cand-code')?.addEventListener('input', (e) => {
    vscode.postMessage({ action: 'candidateEdited', code: e.target.value });
  });
  document.body.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-action]');
    if (!btn) return;
    const action = btn.getAttribute('data-action');
    const id = btn.getAttribute('data-id');
    vscode.postMessage({ action, id, workload: readWorkload(), code: document.getElementById('cand-code')?.value ?? '' });
  });
</script>
</body>
</html>`
  }
}
