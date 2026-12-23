import { classifyCandidateStatus, escapeHtml, formatRuntimeMs, formatSpeedup, isVerifiedPass } from './candidateParser'
import type { BatchIntelligenceReport, CandidateBatchResponse, CandidateDetail, LocalAnalysisResult } from './types'

export interface DashboardState {
  apiUrl: string
  userEmail?: string
  analysis?: LocalAnalysisResult
  batch?: CandidateBatchResponse
  intelligence?: BatchIntelligenceReport
  selectedCandidate?: CandidateDetail
  compareLeft?: CandidateDetail
  compareRight?: CandidateDetail
}

function fmtOptNum(value: number | null | undefined, digits = 3, suffix = ''): string {
  if (value == null || !Number.isFinite(value)) return '—'
  return `${value.toFixed(digits)}${suffix}`
}

function fmtOptMs(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return '—'
  return `${(seconds * 1000).toFixed(3)} ms`
}

function makeNonce(): string {
  const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
  let out = ''
  for (let i = 0; i < 24; i++) {
    out += chars[Math.floor(Math.random() * chars.length)]
  }
  return out
}

export function renderDashboardHtml(state: DashboardState): string {
  const nonce = makeNonce()
  const authBadge = state.userEmail
    ? `<span class="badge ok">Signed in · ${escapeHtml(state.userEmail)}</span>`
    : `<span class="badge warn">Signed out</span>`

  const analysisHtml = state.analysis
    ? `<div class="card">
        <h3>Current Analysis</h3>
        <div class="kv"><span>Detected Operator</span><strong>${escapeHtml(state.analysis.detectedOperator)}</strong></div>
        <div class="kv"><span>Entry Point</span><code>${escapeHtml(state.analysis.functionName ?? '—')}(${escapeHtml(state.analysis.parameters.join(', '))})</code></div>
        <div class="kv"><span>Sparse GEMM Compatible</span><strong>${state.analysis.compatibleWithBackend ? 'Yes' : 'No'}</strong></div>
        <div class="sub">Bottlenecks</div>
        <ul>${state.analysis.bottlenecks.map(b => `<li>${escapeHtml(b)}</li>`).join('')}</ul>
        <div class="sub">Optimization Insights</div>
        <ul>${state.analysis.opportunities.map(o => `<li>${escapeHtml(o)}</li>`).join('')}</ul>
      </div>`
    : `<div class="card muted"><h3>Current Analysis</h3><p>Run <strong>AGNES: Analyze Current File</strong> to inspect a Sparse GEMM kernel.</p></div>`

  const batchHtml = state.batch
    ? `<div class="card">
        <div class="row-between">
          <h3>Candidate Results</h3>
          <span class="badge">${escapeHtml(state.batch.status.toUpperCase())}</span>
        </div>
        <p class="meta">Batch <code>${escapeHtml(state.batch.batch_id)}</code> · Requested ${state.batch.requested_candidates} · Generated ${state.batch.generated_candidates} · Unique ${state.batch.unique_candidates} · Failed ${state.batch.failed_candidates}</p>
        ${state.batch.has_valid_winner ? `<p class="winner">Winner: <code>${escapeHtml(state.batch.winner_candidate_id ?? '')}</code></p>` : state.batch.no_winner_reason ? `<p class="warn-text">${escapeHtml(state.batch.no_winner_reason)}</p>` : ''}
        <table>
          <thead>
            <tr><th>Candidate</th><th>Generation</th><th>Validation</th><th>Verification</th><th>Benchmark</th><th>Speedup</th><th>Rank</th><th></th></tr>
          </thead>
          <tbody>
            ${state.batch.candidates
              .map((c, idx) => {
                const st = classifyCandidateStatus(c)
                const vClass = st.verification === 'Verification Passed' ? 'ok-text' : st.verification === 'Verification Failed' ? 'err-text' : ''
                const winnerTag = state.batch?.winner_candidate_id === c.candidate_id ? ' <span class="badge ok">Winner</span>' : ''
                return `<tr>
                  <td><code>#${idx + 1}</code> ${escapeHtml(c.candidate_id.slice(0, 8))}${winnerTag}</td>
                  <td>${escapeHtml(st.generation)}</td>
                  <td>${escapeHtml(st.validation)}</td>
                  <td class="${vClass}">${escapeHtml(st.verification)}</td>
                  <td>${escapeHtml(st.benchmark)}</td>
                  <td class="mono">${escapeHtml(formatSpeedup(c))}</td>
                  <td class="mono">${escapeHtml(st.rank)}</td>
                  <td><button class="btn-sm" data-action="inspect" data-id="${escapeHtml(c.candidate_id)}">Inspect</button></td>
                </tr>`
              })
              .join('')}
          </tbody>
        </table>
      </div>`
    : `<div class="card muted"><h3>Candidate Results</h3><p>Run <strong>AGNES: Generate Optimization Candidates</strong> to start a 5-candidate Nucleus Sampling batch.</p></div>`

  const detailHtml = state.selectedCandidate
    ? (() => {
        const c = state.selectedCandidate
        const verified = isVerifiedPass(c)
        const st = classifyCandidateStatus(c)
        return `<div class="card">
          <h3>Candidate Details · <code>${escapeHtml(c.candidate_id)}</code></h3>
          <div class="kv"><span>Status</span><span>${escapeHtml(st.generation)} · ${escapeHtml(st.validation)} · ${escapeHtml(st.verification)}</span></div>
          <div class="kv"><span>Runtime (median)</span><span class="mono">${escapeHtml(formatRuntimeMs(c.evaluation?.candidate_median_seconds, verified))}</span></div>
          <div class="kv"><span>Speedup (verified only)</span><span class="mono">${escapeHtml(formatSpeedup(c))}</span></div>
          <div class="kv"><span>Max Abs Error</span><span class="mono">${c.evaluation?.max_abs_error != null ? escapeHtml(String(c.evaluation.max_abs_error)) : '—'}</span></div>
          <pre>${escapeHtml(c.source_code)}</pre>
        </div>`
      })()
    : ''

  const compareHtml =
    state.compareLeft && state.compareRight
      ? (() => {
          const L = state.compareLeft
          const R = state.compareRight
          const lv = isVerifiedPass(L)
          const rv = isVerifiedPass(R)
          return `<div class="card">
            <h3>Candidate Comparison</h3>
            <div class="grid2">
              <div class="panel">
                <h4>${escapeHtml(L.candidate_id.slice(0, 8))} (${escapeHtml(classifyCandidateStatus(L).verification)})</h4>
                <div class="meta">Rank: ${escapeHtml(classifyCandidateStatus(L).rank)} · Runtime: ${escapeHtml(formatRuntimeMs(L.evaluation?.candidate_median_seconds, lv))} · Speedup: ${escapeHtml(formatSpeedup(L))}</div>
                <pre>${escapeHtml(L.source_code)}</pre>
              </div>
              <div class="panel">
                <h4>${escapeHtml(R.candidate_id.slice(0, 8))} (${escapeHtml(classifyCandidateStatus(R).verification)})</h4>
                <div class="meta">Rank: ${escapeHtml(classifyCandidateStatus(R).rank)} · Runtime: ${escapeHtml(formatRuntimeMs(R.evaluation?.candidate_median_seconds, rv))} · Speedup: ${escapeHtml(formatSpeedup(R))}</div>
                <pre>${escapeHtml(R.source_code)}</pre>
              </div>
            </div>
          </div>`
        })()
      : ''

  const intelHtml = state.intelligence
    ? (() => {
        const intel = state.intelligence
        const d = intel.diversity
        const coverageList = Object.entries(d.strategy_coverage)
          .map(([k, v]) => `${escapeHtml(k)}: ${v}`)
          .join(', ')
        const rows = intel.candidates
          .map(item => {
            const s = item.stability
            const claimMatch =
              item.strategy.claim_matches_ast === true
                ? 'Yes'
                : item.strategy.claim_matches_ast === false
                  ? 'Mismatch'
                  : '—'
            return `<tr>
              <td><code>${escapeHtml(item.candidate_id.slice(0, 8))}</code></td>
              <td>${escapeHtml(item.strategy.name)} <span class="badge">${escapeHtml(item.strategy.evidence_source)}</span></td>
              <td>${escapeHtml(item.strategy.claimed_note ?? '—')} (${escapeHtml(claimMatch)})</td>
              <td class="mono">+${item.diff_added_lines} / -${item.diff_removed_lines}</td>
              <td>${escapeHtml(s ? s.rating : '—')}</td>
              <td class="mono">${s ? s.sample_count : '—'}</td>
              <td class="mono">${fmtOptMs(s?.median_seconds)}</td>
              <td class="mono">${fmtOptMs(s?.min_seconds)} / ${fmtOptMs(s?.max_seconds)}</td>
              <td class="mono">${fmtOptMs(s?.iqr_seconds)}</td>
              <td class="mono">${fmtOptNum(s?.cv, 4)}</td>
              <td>${escapeHtml(item.outcome_explanation)}</td>
            </tr>`
          })
          .join('')
        return `<div class="card">
          <h3>Optimization Intelligence</h3>
          <p class="meta">${escapeHtml(intel.winner_summary)}</p>
          <div class="kv"><span>Exact Duplicates / Near-Duplicates</span><strong>${d.exact_duplicates} / ${d.near_duplicate_pairs.length}</strong></div>
          <div class="kv"><span>Distinct Strategies / Diversity Score</span><strong>${d.distinct_strategies} / ${fmtOptNum(d.diversity_score, 4)}</strong></div>
          <div class="kv"><span>Mean Pairwise AST Similarity</span><strong>${fmtOptNum(d.mean_pairwise_similarity, 4)}</strong></div>
          <div class="kv"><span>Strategy Coverage</span><span>${coverageList || '—'}</span></div>
          <table>
            <thead>
              <tr><th>ID</th><th>AST Strategy</th><th>LLM Claim (Match)</th><th>Diff</th><th>Stability</th><th>N</th><th>Median</th><th>Min / Max</th><th>IQR</th><th>CV</th><th>Outcome</th></tr>
            </thead>
            <tbody>${rows || '<tr><td colspan="11">No candidates evaluated yet.</td></tr>'}</tbody>
          </table>
        </div>`
      })()
    : ''

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AGNES OperatorLab</title>
  <style>
    :root {
      --bg: #0b0d14;
      --card: #121622;
      --border: #242b3d;
      --text: #e6ebf5;
      --muted: #8b95ad;
      --accent: #3b5bfd;
      --ok: #18a96b;
      --warn: #d99b26;
      --err: #e05260;
      --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      --sans: system-ui, -apple-system, Segoe UI, sans-serif;
    }
    * { box-sizing: border-box; }
    body { margin: 0; padding: 16px; background: var(--bg); color: var(--text); font-family: var(--sans); font-size: 13px; }
    header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 10px; margin-bottom: 14px; }
    h1 { margin: 0; font-size: 15px; letter-spacing: 0.5px; }
    h3 { margin: 0 0 8px 0; font-size: 13px; text-transform: uppercase; letter-spacing: 0.6px; color: var(--muted); }
    h4 { margin: 0 0 6px 0; font-size: 12px; }
    .toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }
    button { background: var(--accent); color: #fff; border: 0; border-radius: 5px; padding: 6px 11px; font-size: 12px; font-weight: 600; cursor: pointer; }
    .btn-ghost { background: transparent; border: 1px solid var(--border); color: var(--text); }
    .btn-sm { padding: 3px 8px; font-size: 11px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 12px; margin-bottom: 12px; }
    .muted { color: var(--muted); }
    .badge { font: 11px var(--mono); padding: 2px 7px; border: 1px solid var(--border); border-radius: 4px; color: var(--muted); }
    .badge.ok { border-color: var(--ok); color: var(--ok); }
    .badge.warn { border-color: var(--warn); color: var(--warn); }
    .row-between { display: flex; justify-content: space-between; align-items: center; }
    .kv { display: flex; justify-content: space-between; padding: 4px 0; border-bottom: 1px solid rgba(255,255,255,0.04); }
    .sub { margin-top: 8px; font: 11px var(--mono); color: var(--muted); text-transform: uppercase; }
    ul { margin: 4px 0 0 18px; padding: 0; }
    li { margin-bottom: 3px; }
    table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }
    th, td { text-align: left; padding: 6px; border-bottom: 1px solid var(--border); }
    th { font: 10px var(--mono); color: var(--muted); text-transform: uppercase; }
    .mono, code, pre { font-family: var(--mono); }
    .meta { color: var(--muted); font-size: 11px; margin: 4px 0 8px 0; }
    .ok-text, .winner { color: var(--ok); font-weight: 600; }
    .warn-text { color: var(--warn); }
    .err-text { color: var(--err); font-weight: 600; }
    pre { background: #090b10; border: 1px solid var(--border); border-radius: 4px; padding: 8px; overflow-x: auto; font-size: 11px; margin: 6px 0 0 0; }
    .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .panel { background: #0e121c; border: 1px solid var(--border); border-radius: 5px; padding: 8px; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>AGNES OPERATORLAB</h1>
      <div class="meta">Backend: <code>${escapeHtml(state.apiUrl)}</code></div>
    </div>
    ${authBadge}
  </header>

  <div class="toolbar">
    <button data-action="command" data-command="operatorlab.signIn" class="btn-ghost">Sign In</button>
    <button data-action="command" data-command="operatorlab.analyzeCurrentFile">Analyze Code</button>
    <button data-action="command" data-command="operatorlab.generateCandidates">Generate Candidates</button>
    <button data-action="command" data-command="operatorlab.compareCandidates" class="btn-ghost">Compare</button>
    <button data-action="command" data-command="operatorlab.refreshBatch" class="btn-ghost">Refresh</button>
  </div>

  ${analysisHtml}
  ${batchHtml}
  ${intelHtml}
  ${detailHtml}
  ${compareHtml}

  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    document.addEventListener('click', (e) => {
      const btn = e.target.closest('button[data-action]');
      if (!btn) return;
      const action = btn.getAttribute('data-action');
      if (action === 'command') {
        vscode.postMessage({ type: 'command', command: btn.getAttribute('data-command') });
      } else if (action === 'inspect') {
        vscode.postMessage({ type: 'inspect', candidateId: btn.getAttribute('data-id') });
      }
    });
  </script>
</body>
</html>`
}
