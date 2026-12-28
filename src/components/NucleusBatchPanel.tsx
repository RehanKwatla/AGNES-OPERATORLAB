import { useState } from 'react'
import { RefreshCw, Sparkles, AlertTriangle, CheckCircle2, XCircle, Copy } from 'lucide-react'
import type { useLab } from '../hooks/useLab'

type Lab = ReturnType<typeof useLab>
import {
  NUCLEUS_DEFAULTS,
  getNucleusOperatorSpec,
  isCandidateVerified,
  summarizeBatchOutcome,
  verifiedSpeedup,
} from '../nucleus'

export function NucleusBatchPanel({ lab }: { lab: Lab }) {
  const [instructions, setInstructions] = useState('')
  const operator = lab.operators.find(item => item.id === lab.experiment?.operator_id)
  const spec = getNucleusOperatorSpec(operator?.code)
  const batch = lab.candidateBatch
  const summary = batch ? summarizeBatchOutcome(batch) : null

  const copyCode = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      /* ignore */
    }
  }

  return (
    <section className="panel" style={{ marginBottom: 14 }}>
      <div className="panel-heading">
        <div>
          <div className="section-kicker">NUCLEUS SAMPLING · BATCH GENERATION</div>
          <h2>Multi-candidate generation (n={NUCLEUS_DEFAULTS.num_candidates}, top_p={NUCLEUS_DEFAULTS.top_p}, T={NUCLEUS_DEFAULTS.temperature})</h2>
        </div>
        <div className="toolbar">
          {batch && (
            <button
              className="button button-secondary"
              disabled={lab.batchBusy || lab.busy}
              onClick={() => void lab.refreshCandidateBatch()}
            >
              <RefreshCw size={14} /> Refresh status
            </button>
          )}
          <button
            className="button button-primary"
            disabled={lab.batchBusy || lab.busy || !lab.experiment || !spec}
            onClick={() => void lab.generateCandidateBatch(instructions)}
          >
            <Sparkles size={14} /> {lab.batchBusy ? 'Generating / polling…' : 'Generate 5 candidates'}
          </button>
        </div>
      </div>

      {!spec && lab.experiment && (
        <div className="review-callout" style={{ marginTop: 10 }}>
          <div className="review-check"><AlertTriangle size={15} /></div>
          <div>
            <b>Operator not enabled for Nucleus Sampling</b>
            <span>{operator?.name ?? 'This operator'} is not in the 8 backend-supported generation operators.</span>
          </div>
        </div>
      )}

      {spec && (
        <div style={{ marginTop: 10 }}>
          <label className="small-label" htmlFor="nucleus-instructions">Optional optimization instructions ({spec.label} · <code>{spec.entryPoint}</code>)</label>
          <input
            id="nucleus-instructions"
            className="field-input"
            style={{ width: '100%', marginTop: 4 }}
            placeholder="e.g. Maximize cache locality and vectorize inner loops while preserving exact tolerance."
            value={instructions}
            onChange={e => setInstructions(e.target.value)}
            disabled={lab.batchBusy}
          />
        </div>
      )}

      {lab.batchError && (
        <div role="alert" style={{ marginTop: 12, padding: '10px 12px', borderRadius: 8, border: '1px solid #fca5a5', background: '#fef2f2', color: '#991b1b' }}>
          {lab.batchError}
        </div>
      )}

      {batch && summary && (
        <div style={{ marginTop: 14 }}>
          <div className="small-label" style={{ marginBottom: 8 }}>
            Execution isolation status: {lab.health ? 'reported by backend — do not assume OS isolation unless sandbox_isolation_verified=true' : 'unverified'}
          </div>
          {lab.batchIntelligence && (
            <div style={{ marginBottom: 10, padding: '8px 12px', borderRadius: 8, border: '1px solid #e5e7eb', background: '#f9fafb', fontSize: 13 }}>
              <b>Batch intelligence:</b>{' '}
              {typeof lab.batchIntelligence.diversity_summary === 'string'
                ? lab.batchIntelligence.diversity_summary
                : JSON.stringify(lab.batchIntelligence).slice(0, 180)}
            </div>
          )}
          <div
            style={{
              padding: '10px 12px',
              borderRadius: 8,
              border: summary.kind === 'failed' ? '1px solid #fca5a5' : summary.kind === 'partial' || summary.kind === 'empty' ? '1px solid #fcd34d' : '1px solid #e5e7eb',
              background: summary.kind === 'failed' ? '#fef2f2' : summary.kind === 'partial' || summary.kind === 'empty' ? '#fffbeb' : '#f9fafb',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12,
              flexWrap: 'wrap',
            }}
          >
            <div>
              <b>{summary.headline}</b>
              <div className="small-label" style={{ marginTop: 2 }}>
                Batch {batch.batch_id.slice(0, 8)} · status: {batch.status} · model: {batch.model_name}
                {batch.fallback_used ? ' · fallback used' : ''}
              </div>
              {batch.no_winner_reason && (
                <div style={{ marginTop: 4, fontSize: 13 }}>{batch.no_winner_reason}</div>
              )}
              {batch.error_message && (
                <div style={{ marginTop: 4, fontSize: 13, color: '#991b1b' }}>{batch.error_message}</div>
              )}
            </div>
            <span className="review-tag">{batch.status.toUpperCase()}</span>
          </div>

          {batch.candidates.length > 0 && (
            <div style={{ marginTop: 12, display: 'grid', gap: 8 }}>
              {batch.candidates.map((cand, idx) => {
                const verified = isCandidateVerified(cand)
                const sp = verifiedSpeedup(cand)
                const isWinner = batch.winner_candidate_id === cand.candidate_id
                const isSelected = lab.selectedCandidate?.candidate_id === cand.candidate_id
                return (
                  <div
                    key={cand.candidate_id}
                    style={{
                      padding: '10px 12px',
                      borderRadius: 8,
                      border: isSelected ? '2px solid #0b21e2' : '1px solid #e5e7eb',
                      background: '#ffffff',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 12,
                      flexWrap: 'wrap',
                    }}
                  >
                    <div style={{ minWidth: 220 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        {verified ? <CheckCircle2 size={14} color="#15803d" /> : <XCircle size={14} color={cand.is_duplicate ? '#6b7280' : '#b91c1c'} />}
                        <b>Candidate #{idx + 1}</b>
                        <span className="small-label">{cand.candidate_id.slice(0, 8)}</span>
                        {isWinner && <span className="review-tag">WINNER</span>}
                        {cand.is_duplicate && <span className="small-label">DUPLICATE</span>}
                      </div>
                      <div className="small-label" style={{ marginTop: 4 }}>
                        gen: {cand.generation_status} · ast: {cand.validation_status}
                        {cand.evaluation ? ` · exec: ${cand.evaluation.execution_status} · verify: ${cand.evaluation.verification_status}` : ''}
                        {sp !== null ? ` · speedup: ${sp.toFixed(2)}×` : ' · speedup: —'}
                        {verified && cand.evaluation?.rank ? ` · rank #${cand.evaluation.rank}` : ''}
                      </div>
                      {(cand.error_message || cand.validation_error || cand.evaluation?.rejection_reason) && (
                        <div style={{ fontSize: 12, color: '#991b1b', marginTop: 3 }}>
                          {cand.validation_error || cand.error_message || cand.evaluation?.rejection_reason}
                        </div>
                      )}
                    </div>
                    <div className="toolbar">
                      <button
                        className="button button-secondary"
                        disabled={cand.generation_status !== 'succeeded'}
                        onClick={() => void lab.selectCandidate(cand.candidate_id)}
                      >
                        Inspect
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          {lab.selectedCandidate && (() => {
            const selected = lab.selectedCandidate
            return (
              <div style={{ marginTop: 14, padding: 12, borderRadius: 8, border: '1px solid #d1d5db', background: '#f9fafb' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8, gap: 8, flexWrap: 'wrap' }}>
                  <div>
                    <b>Inspecting {selected.candidate_id.slice(0, 8)}</b>
                    <span className="small-label" style={{ marginLeft: 8 }}>
                      {selected.strategy_note || 'No strategy note'} · {selected.model_name}
                    </span>
                  </div>
                  <div className="toolbar">
                    <button className="icon-button" aria-label="Copy candidate source" onClick={() => void copyCode(selected.source_code)}>
                      <Copy size={14} />
                    </button>
                    <button
                      className="button button-primary"
                      disabled={lab.busy || !selected.source_code.trim()}
                      onClick={() => void lab.useCandidateForReview(selected.source_code)}
                    >
                      Use for review
                    </button>
                  </div>
                </div>
                <pre className="code-editor" style={{ margin: 0, padding: 10, border: '1px solid #e5e7eb', background: '#fff', overflowX: 'auto' }}>
                  {selected.source_code || '(empty candidate source)'}
                </pre>
              </div>
            )
          })()}
        </div>
      )}
    </section>
  )
}
