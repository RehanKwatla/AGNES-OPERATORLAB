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
  const signedIn = Boolean(state.userEmail)
  const authBadge = signedIn
    ? `<span class="badge ok"><span class="dot"></span>${escapeHtml(state.userEmail ?? '')}</span>`
    : `<span class="badge warn"><span class="dot"></span>Signed out</span>`

  const step1Done = Boolean(state.analysis)
  const step2Done = Boolean(state.batch)
  const step3Done = Boolean(state.compareLeft && state.compareRight)
  const step1Cls = step1Done ? 'done' : 'active'
  const step2Cls = step2Done ? 'done' : step1Done ? 'active' : ''
  const step3Cls = step3Done ? 'done' : step2Done ? 'active' : ''

  const analysisHtml = state.analysis
    ? `<section class="card">
        <div class="card-head">
          <div>
            <h3>Current Analysis</h3>
            <p class="card-sub">Static check of your active Python kernel (not a benchmark measurement).</p>
          </div>
          <span class="badge ${state.analysis.compatibleWithBackend ? 'ok' : 'warn'}">
            ${state.analysis.compatibleWithBackend ? 'Backend compatible' : 'Check signature'}
          </span>
        </div>
        <div class="info-grid">
          <div class="info-tile">
            <span class="k">Detected Operator</span>
            <strong>${escapeHtml(state.analysis.detectedOperator)}</strong>
          </div>
          <div class="info-tile">
            <span class="k">Entry Point</span>
            <code>${escapeHtml(state.analysis.functionName ?? '—')}(${escapeHtml(state.analysis.parameters.join(', '))})</code>
          </div>
          <div class="info-tile">
            <span class="k">Compatible</span>
            <strong>${state.analysis.compatibleWithBackend ? 'Yes' : 'No'}</strong>
          </div>
        </div>
        ${
          state.analysis.bottlenecks.length || state.analysis.opportunities.length
            ? `<div class="split-notes">
                ${
                  state.analysis.bottlenecks.length
                    ? `<div class="note-box">
                        <div class="sub">Bottlenecks Detected</div>
                        <ul>${state.analysis.bottlenecks.map(b => `<li>${escapeHtml(b)}</li>`).join('')}</ul>
                      </div>`
                    : ''
                }
                ${
                  state.analysis.opportunities.length
                    ? `<div class="note-box">
                        <div class="sub">Optimization Insights</div>
                        <ul>${state.analysis.opportunities.map(o => `<li>${escapeHtml(o)}</li>`).join('')}</ul>
                      </div>`
                    : ''
                }
              </div>`
            : ''
        }
      </section>`
    : `<section class="card empty">
        <div class="empty-title">No kernel analyzed yet</div>
        <p class="meta">Open a Python file containing a supported numerical function (such as <code>sparse_gemm</code>, <code>dot_product</code>, or <code>layer_norm</code>) and run <strong>AGNES: Analyze Current File</strong>.</p>
        <button data-action="command" data-command="operatorlab.analyzeCurrentFile">Analyze Current File</button>
      </section>`

  const batchSummaryHtml = state.batch
    ? (() => {
        const verifiedCount = state.batch.candidates.filter(c => isVerifiedPass(c)).length
        const winner = state.batch.has_valid_winner
          ? state.batch.candidates.find(c => c.candidate_id === state.batch?.winner_candidate_id)
          : undefined
        const bestSpeedup = winner && isVerifiedPass(winner) ? formatSpeedup(winner) : '—'
        return `<div class="kpi-grid">
          <div class="kpi"><span class="k">Generated</span><span class="v">${state.batch.generated_candidates} / ${state.batch.requested_candidates}</span></div>
          <div class="kpi"><span class="k">Unique</span><span class="v">${state.batch.unique_candidates}</span></div>
          <div class="kpi"><span class="k">Verified Passed</span><span class="v ${verifiedCount > 0 ? 'ok-text' : ''}">${verifiedCount}</span></div>
          <div class="kpi"><span class="k">Best Verified Speedup</span><span class="v ${winner ? 'ok-text' : ''}">${escapeHtml(bestSpeedup)}</span></div>
        </div>`
      })()
    : ''

  const batchHtml = state.batch
    ? `<section class="card">
        <div class="card-head">
          <div>
            <h3>Candidate Results</h3>
            <p class="card-sub">Batch <code>${escapeHtml(state.batch.batch_id)}</code> · Failed or unverified candidates never display speedup.</p>
          </div>
          <span class="badge ${state.batch.status === 'succeeded' ? 'ok' : state.batch.status === 'failed' ? 'err' : ''}">${escapeHtml(state.batch.status.toUpperCase())}</span>
        </div>
        ${batchSummaryHtml}
        ${
          state.batch.has_valid_winner
            ? `<div class="callout ok"><strong>Verified Winner:</strong> <code>${escapeHtml(state.batch.winner_candidate_id ?? '')}</code></div>`
            : state.batch.no_winner_reason
              ? `<div class="callout warn">${escapeHtml(state.batch.no_winner_reason)}</div>`
              : ''
        }
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Candidate</th>
                <th>Generation</th>
                <th>Validation</th>
                <th>Verification</th>
                <th>Benchmark</th>
                <th>Speedup</th>
                <th>Rank</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              ${state.batch.candidates
                .map((c, idx) => {
                  const st = classifyCandidateStatus(c)
                  const vClass =
                    st.verification === 'Verification Passed'
                      ? 'ok-text'
                      : st.verification === 'Verification Failed'
                        ? 'err-text'
                        : 'muted'
                  const isWinner = state.batch?.winner_candidate_id === c.candidate_id
                  const winnerTag = isWinner ? ' <span class="badge ok">Winner</span>' : ''
                  return `<tr class="${isWinner ? 'winner-row' : ''}">
                    <td><code>#${idx + 1}</code> <span class="mono">${escapeHtml(c.candidate_id.slice(0, 8))}</span>${winnerTag}</td>
                    <td>${escapeHtml(st.generation)}</td>
                    <td>${escapeHtml(st.validation)}</td>
                    <td class="${vClass}">${escapeHtml(st.verification)}</td>
                    <td>${escapeHtml(st.benchmark)}</td>
                    <td class="mono">${escapeHtml(formatSpeedup(c))}</td>
                    <td class="mono">${escapeHtml(st.rank)}</td>
                    <td class="actions-cell"><button class="btn-ghost btn-sm" data-action="inspect" data-id="${escapeHtml(c.candidate_id)}">Inspect</button></td>
                  </tr>`
                })
                .join('')}
            </tbody>
          </table>
        </div>
      </section>`
    : `<section class="card empty">
        <div class="empty-title">No candidate batch yet</div>
        <p class="meta">Run <strong>AGNES: Generate Optimization Candidates</strong> to start a 5-candidate Nucleus Sampling batch, verify numerical accuracy, and benchmark real speedups.</p>
        <button data-action="command" data-command="operatorlab.generateCandidates" ${!signedIn ? 'class="btn-ghost"' : ''}>Generate Candidates</button>
      </section>`

  const detailHtml = state.selectedCandidate
    ? (() => {
        const c = state.selectedCandidate
        const verified = isVerifiedPass(c)
        const st = classifyCandidateStatus(c)
        return `<section class="card">
          <div class="card-head">
            <div>
              <h3>Candidate Details</h3>
              <p class="card-sub"><code>${escapeHtml(c.candidate_id)}</code></p>
            </div>
            <span class="badge ${verified ? 'ok' : st.verification === 'Verification Failed' ? 'err' : ''}">${escapeHtml(st.verification)}</span>
          </div>
          <div class="info-grid">
            <div class="info-tile"><span class="k">Status</span><strong>${escapeHtml(st.generation)} · ${escapeHtml(st.validation)}</strong></div>
            <div class="info-tile"><span class="k">Runtime (median)</span><code class="mono">${escapeHtml(formatRuntimeMs(c.evaluation?.candidate_median_seconds, verified))}</code></div>
            <div class="info-tile"><span class="k">Speedup (verified only)</span><code class="mono ${verified ? 'ok-text' : ''}">${escapeHtml(formatSpeedup(c))}</code></div>
            <div class="info-tile"><span class="k">Max Abs Error</span><code class="mono">${c.evaluation?.max_abs_error != null ? escapeHtml(String(c.evaluation.max_abs_error)) : '—'}</code></div>
          </div>
          <pre>${escapeHtml(c.source_code)}</pre>
        </section>`
      })()
    : ''

  const compareHtml =
    state.compareLeft && state.compareRight
      ? (() => {
          const L = state.compareLeft
          const R = state.compareRight
          const lv = isVerifiedPass(L)
          const rv = isVerifiedPass(R)
          return `<section class="card">
            <div class="card-head">
              <div>
                <h3>Candidate Comparison</h3>
                <p class="card-sub">Compare source code, verification status, and measured performance.</p>
              </div>
            </div>
            <div class="grid2">
              <div class="compare-pane">
                <div class="pane-head">
                  <strong><code>${escapeHtml(L.candidate_id.slice(0, 8))}</code></strong>
                  <span class="badge ${lv ? 'ok' : 'err'}">${escapeHtml(classifyCandidateStatus(L).verification)}</span>
                </div>
                <div class="meta">Rank: ${escapeHtml(classifyCandidateStatus(L).rank)} · Runtime: ${escapeHtml(formatRuntimeMs(L.evaluation?.candidate_median_seconds, lv))} · Speedup: ${escapeHtml(formatSpeedup(L))}</div>
                <pre>${escapeHtml(L.source_code)}</pre>
              </div>
              <div class="compare-pane">
                <div class="pane-head">
                  <strong><code>${escapeHtml(R.candidate_id.slice(0, 8))}</code></strong>
                  <span class="badge ${rv ? 'ok' : 'err'}">${escapeHtml(classifyCandidateStatus(R).verification)}</span>
                </div>
                <div class="meta">Rank: ${escapeHtml(classifyCandidateStatus(R).rank)} · Runtime: ${escapeHtml(formatRuntimeMs(R.evaluation?.candidate_median_seconds, rv))} · Speedup: ${escapeHtml(formatSpeedup(R))}</div>
                <pre>${escapeHtml(R.source_code)}</pre>
              </div>
            </div>
          </section>`
        })()
      : ''

  const intelHtml = state.intelligence
    ? (() => {
        const intel = state.intelligence
        const d = intel.diversity
        const coverageList = Object.entries(d.strategy_coverage)
          .map(([k, v]) => `<span class="chip">${escapeHtml(k)}: <strong>${v}</strong></span>`)
          .join(' ')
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
              <td>${escapeHtml(item.strategy.claimed_note ?? '—')} <span class="muted">(${escapeHtml(claimMatch)})</span></td>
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
        return `<section class="card">
          <div class="card-head">
            <div>
              <h3>Optimization Intelligence</h3>
              <p class="card-sub">${escapeHtml(intel.winner_summary)}</p>
            </div>
          </div>
          <div class="kpi-grid">
            <div class="kpi"><span class="k">Exact / Near Duplicates</span><span class="v">${d.exact_duplicates} / ${d.near_duplicate_pairs.length}</span></div>
            <div class="kpi"><span class="k">Distinct Strategies</span><span class="v">${d.distinct_strategies}</span></div>
            <div class="kpi"><span class="k">Diversity Score</span><span class="v">${fmtOptNum(d.diversity_score, 4)}</span></div>
            <div class="kpi"><span class="k">Mean AST Similarity</span><span class="v">${fmtOptNum(d.mean_pairwise_similarity, 4)}</span></div>
          </div>
          ${coverageList ? `<div class="chip-row">${coverageList}</div>` : ''}
          <div class="table-scroll">
            <table>
              <thead>
                <tr><th>ID</th><th>AST Strategy</th><th>LLM Claim (Match)</th><th>Diff</th><th>Stability</th><th>N</th><th>Median</th><th>Min / Max</th><th>IQR</th><th>CV</th><th>Outcome</th></tr>
              </thead>
              <tbody>${rows || '<tr><td colspan="11" class="muted">No candidates evaluated yet.</td></tr>'}</tbody>
            </table>
          </div>
        </section>`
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
      --bg: var(--vscode-editor-background, #0f1117);
      --card: var(--vscode-sideBar-background, #151923);
      --card-elev: var(--vscode-editorWidget-background, #1b202d);
      --border: var(--vscode-panel-border, #283044);
      --text: var(--vscode-foreground, #e6ebf5);
      --muted: var(--vscode-descriptionForeground, #8b95ad);
      --accent: var(--vscode-button-background, #0b21e2);
      --accent-hover: var(--vscode-button-hoverBackground, #2338f5);
      --accent-fg: var(--vscode-button-foreground, #ffffff);
      --ghost-bg: var(--vscode-button-secondaryBackground, transparent);
      --ghost-fg: var(--vscode-button-secondaryForeground, var(--text));
      --code-bg: var(--vscode-textCodeBlock-background, rgba(0,0,0,0.22));
      --ok: var(--vscode-testing-iconPassed, #2ea043);
      --warn: var(--vscode-editorWarning-foreground, #d29922);
      --err: var(--vscode-testing-iconFailed, #f85149);
      --mono: var(--vscode-editor-font-family, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace);
      --sans: var(--vscode-font-family, system-ui, -apple-system, Segoe UI, sans-serif);
      --radius: 6px;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 20px 22px 32px;
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      font-size: 13px;
      line-height: 1.45;
    }
    .shell { max-width: 1120px; margin: 0 auto; }

    /* Header */
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 14px;
      flex-wrap: wrap;
      padding-bottom: 14px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 16px;
    }
    .brand { display: flex; align-items: center; gap: 10px; }
    .brand-mark {
      width: 28px; height: 28px;
      border-radius: 5px;
      background: #0b21e2;
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 2px;
      padding: 5px;
      flex: 0 0 auto;
    }
    .brand-mark i { display: block; background: #fff; border-radius: 1px; }
    .brand-mark i.dim { opacity: 0.3; }
    h1 { margin: 0; font-size: 14px; font-weight: 700; letter-spacing: 0.04em; }
    h3 { margin: 0; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; }
    .card-sub { margin: 3px 0 0; font-size: 11.5px; color: var(--muted); }
    .header-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }

    /* Stepper */
    .steps {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 14px;
    }
    .step {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 8px 10px;
      border: 1px solid var(--border);
      border-radius: var(--radius);
      background: var(--card);
      font-size: 12px;
      color: var(--muted);
    }
    .step .num {
      width: 20px; height: 20px;
      border-radius: 50%;
      border: 1px solid var(--border);
      display: inline-grid;
      place-items: center;
      font: 600 10.5px var(--mono);
      flex: 0 0 auto;
    }
    .step.active { border-color: var(--accent); color: var(--text); }
    .step.active .num { background: var(--accent); border-color: var(--accent); color: var(--accent-fg); }
    .step.done { color: var(--text); }
    .step.done .num { background: rgba(46,160,67,0.18); border-color: var(--ok); color: var(--ok); }

    /* Toolbar */
    .toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
    button {
      background: var(--accent);
      color: var(--accent-fg);
      border: 1px solid transparent;
      border-radius: 5px;
      padding: 6px 12px;
      font-family: var(--sans);
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.15s ease, border-color 0.15s ease, opacity 0.15s ease;
    }
    button:hover { background: var(--accent-hover); }
    .btn-ghost {
      background: var(--ghost-bg);
      border-color: var(--border);
      color: var(--ghost-fg);
    }
    .btn-ghost:hover { border-color: var(--muted); opacity: 0.92; background: var(--ghost-bg); }
    .btn-sm { padding: 3px 9px; font-size: 11px; }

    /* Cards & Layout */
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px 16px;
      margin-bottom: 14px;
    }
    .card-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 10px;
      margin-bottom: 12px;
    }
    .empty {
      text-align: center;
      padding: 26px 18px;
      border-style: dashed;
    }
    .empty-title { font-weight: 600; font-size: 13px; margin-bottom: 4px; }
    .empty .meta { max-width: 480px; margin: 0 auto 12px; }

    /* KPI / Info tiles */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 12px;
    }
    .kpi, .info-tile {
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 9px 11px;
      background: var(--bg);
      display: flex;
      flex-direction: column;
      gap: 3px;
      min-width: 0;
    }
    .kpi .k, .info-tile .k { font: 500 10px var(--mono); color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
    .kpi .v { font: 600 15px var(--mono); }
    .info-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }
    .info-tile code, .info-tile strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }

    .split-notes {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 10px;
      margin-top: 4px;
    }
    .note-box {
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 10px 12px;
      background: var(--bg);
    }
    .sub { font: 600 10px var(--mono); color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 4px; }
    ul { margin: 0; padding-left: 16px; font-size: 12px; }
    li { margin-bottom: 4px; }

    /* Badges & Callouts */
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font: 600 10.5px var(--mono);
      padding: 2px 8px;
      border: 1px solid var(--border);
      border-radius: 999px;
      color: var(--muted);
      white-space: nowrap;
    }
    .badge .dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
    .badge.ok { border-color: var(--ok); color: var(--ok); background: rgba(46,160,67,0.12); }
    .badge.warn { border-color: var(--warn); color: var(--warn); background: rgba(210,153,34,0.12); }
    .badge.err { border-color: var(--err); color: var(--err); background: rgba(248,81,73,0.12); }

    .callout {
      padding: 8px 11px;
      border-radius: 5px;
      border-left: 3px solid var(--border);
      background: var(--bg);
      font-size: 12px;
      margin-bottom: 10px;
    }
    .callout.ok { border-left-color: var(--ok); color: var(--ok); }
    .callout.warn { border-left-color: var(--warn); color: var(--warn); }

    .chip-row { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
    .chip {
      font: 11px var(--mono);
      padding: 3px 8px;
      border: 1px solid var(--border);
      border-radius: 4px;
      background: var(--bg);
      color: var(--muted);
    }
    .chip strong { color: var(--text); }

    /* Tables */
    .table-scroll { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; min-width: 640px; }
    th, td { text-align: left; padding: 8px 8px; border-bottom: 1px solid var(--border); vertical-align: middle; }
    th { font: 600 10px var(--mono); color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
    tbody tr:last-child td { border-bottom: none; }
    tbody tr:hover { background: rgba(128,128,128,0.06); }
    .winner-row { background: rgba(46,160,67,0.06); }
    .actions-cell { text-align: right; white-space: nowrap; }

    /* Comparison */
    .grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .compare-pane {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 10px 12px;
      min-width: 0;
    }
    .pane-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 4px; }

    /* Text & Code */
    .mono, code, pre { font-family: var(--mono); }
    .meta { color: var(--muted); font-size: 11.5px; margin: 2px 0 6px; }
    .muted { color: var(--muted); }
    .ok-text { color: var(--ok); font-weight: 600; }
    .err-text { color: var(--err); font-weight: 600; }
    pre {
      background: var(--code-bg);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 10px 12px;
      overflow-x: auto;
      font-size: 11.5px;
      line-height: 1.5;
      margin: 8px 0 0;
    }

    @media (max-width: 720px) {
      body { padding: 12px; }
      .steps, .kpi-grid, .grid2 { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <header>
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <i></i><i class="dim"></i><i></i>
          <i class="dim"></i><i></i><i class="dim"></i>
          <i></i><i class="dim"></i><i></i>
        </div>
        <div>
          <h1>AGNES OPERATORLAB</h1>
          <div class="meta">Backend: <code>${escapeHtml(state.apiUrl)}</code></div>
        </div>
      </div>
      <div class="header-right">
        ${authBadge}
        <button data-action="command" data-command="${signedIn ? 'operatorlab.signOut' : 'operatorlab.signIn'}" class="btn-ghost btn-sm">
          ${signedIn ? 'Sign Out' : 'Sign In'}
        </button>
      </div>
    </header>

    <div class="steps" aria-label="Optimization workflow">
      <div class="step ${step1Cls}"><span class="num">1</span><span>Analyze kernel</span></div>
      <div class="step ${step2Cls}"><span class="num">2</span><span>Generate &amp; verify candidates</span></div>
      <div class="step ${step3Cls}"><span class="num">3</span><span>Compare &amp; inspect winner</span></div>
    </div>

    <div class="toolbar">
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
  </div>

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
