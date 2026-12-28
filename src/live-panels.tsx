import { useEffect, useState } from 'react'
import { Play, Plus, ShieldCheck } from 'lucide-react'
import { api, type RunResults } from './api/client'
import type { useLab } from './hooks/useLab'

type Lab = ReturnType<typeof useLab>
type SettingsTimezone = 'Asia/Kolkata' | 'UTC' | 'America/Los_Angeles'
type Go = (page: 'Dashboard' | 'Projects' | 'Operator Workspace' | 'AI Analysis' | 'Optimization Workspace' | 'Execution Monitor' | 'Verification Center' | 'Benchmark Lab' | 'Experiment History' | 'Settings') => void

function formatSpeed(value: number | null | undefined) {
  return value == null ? '—' : `${value.toFixed(3)}×`
}

function formatSeconds(value: number | null | undefined) {
  return value == null ? '—' : `${(value * 1000).toFixed(3)} ms`
}

function useDisplayedRun(lab: Lab) {
  const latestId = lab.history.find(item => item.run_id)?.run_id ?? null
  const [stored, setStored] = useState<RunResults | null>(null)
  const [storedId, setStoredId] = useState<string | null>(null)
  useEffect(() => {
    if (lab.run || !lab.token || !latestId) return
    let alive = true
    api.runResults(lab.token, latestId).then(result => {
      if (!alive) return
      setStored(result)
      setStoredId(latestId)
    }).catch(() => {
      if (alive) setStored(null)
    })
    return () => { alive = false }
  }, [lab.run, lab.token, latestId])
  if (lab.run) return { results: lab.run, source: 'session' as const }
  if (stored && storedId === latestId) return { results: stored, source: 'history' as const }
  return { results: null, source: 'none' as const }
}

function AxisChart({ caption, unit, series }: { caption: string; unit: string; series: { label: string; value: number; tone?: 'blue' | 'gray' }[] }) {
  if (series.length === 0) return null
  const width = 640
  const height = 210
  const pad = { l: 52, r: 10, t: 16, b: 36 }
  const max = Math.max(...series.map(item => item.value), 0)
  const yMax = max === 0 ? 1 : max
  const plotW = width - pad.l - pad.r
  const plotH = height - pad.t - pad.b
  const y = (value: number) => pad.t + (1 - value / yMax) * plotH
  const gap = plotW / series.length
  const barW = Math.min(36, gap * 0.55)
  const ticks = [yMax, yMax / 2, 0]
  const format = (value: number) => (value >= 100 ? value.toFixed(0) : value >= 10 ? value.toFixed(1) : value.toFixed(2))
  return <figure className="axis-chart"><figcaption>{caption}</figcaption><svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={caption}>
    {ticks.map(tick => <g key={tick}><line x1={pad.l} x2={width - pad.r} y1={y(tick)} y2={y(tick)} stroke="#e5e5e5"/><text x={pad.l - 8} y={y(tick) + 4} textAnchor="end" fill="#888" fontSize="11">{format(tick)}</text></g>)}
    {series.map((item, index) => {
      const x = pad.l + gap * index + (gap - barW) / 2
      const top = y(item.value)
      const base = y(0)
      return <g key={`${item.label}-${index}`}><rect x={x} y={top} width={barW} height={Math.max(base - top, 0)} fill={item.tone === 'gray' ? '#c5c7ce' : '#0b21e2'}/><text x={x + barW / 2} y={height - 12} textAnchor="middle" fill="#666" fontSize="11">{item.label}</text></g>
    })}
  </svg><p>{unit}</p></figure>
}

export function LiveDashboard({ lab, go }: { lab: Lab; go: Go }) {
  const verified = lab.history.filter(item => item.verification_status === 'pass').length
  const failed = lab.history.filter(item => item.verification_status === 'fail').length
  const samples = lab.run?.benchmark?.candidate_sample_seconds ?? []
  const speedups = lab.history.filter(item => item.verification_status === 'pass' && item.speedup != null).slice(0, 8).reverse()
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>WORKSPACE</div><h1>Workspace</h1><p>Counts and samples come from the API. A failed verification is not shown as a speedup.</p></div></div>
    {lab.error && <p role="alert">{lab.error}</p>}
    <div className="metric-grid">
      <div className="metric"><div className="metric-top"><span>Projects</span></div><div className="metric-value">{lab.projects.length}</div></div>
      <div className="metric"><div className="metric-top"><span>Experiments</span></div><div className="metric-value">{lab.history.length}</div></div>
      <div className="metric metric-blue"><div className="metric-top"><span>Verified runs</span></div><div className="metric-value">{verified}</div></div>
      <div className="metric"><div className="metric-top"><span>Failed checks</span></div><div className="metric-value">{failed}</div></div>
    </div>
    <section className="panel">
      {speedups.length === 0 ? <><h2>No measured samples yet</h2><p>Run a sparse matrix experiment to record candidate timings.</p></> : <AxisChart caption="VERIFIED SPEEDUP" unit="Axis runs from 0 to the largest verified speedup in this set. Failed checks are omitted." series={speedups.map(item => ({ label: item.name.slice(0, 10), value: item.speedup ?? 0 }))}/>}
      {samples.length > 0 && <p>Latest candidate samples: {samples.map(value => `${(value * 1000).toFixed(3)} ms`).join(' · ')}</p>}
    </section>
    <section className="panel"><h2>Recent activity</h2>{lab.activity.length === 0 ? <p>No activity yet.</p> : lab.activity.map(item => <div className="activity-item" key={item.id}><div className="activity-copy"><b>{item.title}</b><span>{item.detail}</span></div><time>{new Date(item.created_at).toLocaleString()}</time></div>)}</section>
    <button className="button button-primary" onClick={() => go('Operator Workspace')}><Plus size={15}/> New experiment</button>
  </>
}

export function LiveProjects({ lab }: { lab: Lab }) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>WORKSPACE</div><h1>Projects</h1><p>Projects are loaded from your account.</p></div></div>
    <form className="panel" onSubmit={event => { event.preventDefault(); if (name.trim()) void lab.createProject(name.trim(), description) }}>
      <label className="field-label" htmlFor="live-project">Project name</label>
      <input id="live-project" className="text-field" value={name} onChange={event => setName(event.target.value)}/>
      <label className="field-label" htmlFor="live-project-description">Description</label>
      <input id="live-project-description" className="text-field" value={description} onChange={event => setDescription(event.target.value)}/>
      <button className="button button-primary" type="submit" disabled={lab.busy || !name.trim()}>Create project</button>
    </form>
    <div className="project-grid">{lab.projects.map(project => <article className="project-card" key={project.id}><h2>{project.name}</h2><p>{project.description || 'No description'}</p><span className={`status status-${project.status === 'archived' ? 'warn' : 'good'}`}><i/>{project.status}</span><span>{project.experiment_count} experiments</span></article>)}</div>
    {lab.projects.length === 0 && <p>No projects yet.</p>}
  </>
}

export function LiveWorkspace({ lab, go }: { lab: Lab; go: Go }) {
  const [projectId, setProjectId] = useState(lab.projects[0]?.id ?? '')
  const [operatorId, setOperatorId] = useState(lab.operators.find(item => item.code === 'sparse-gemm')?.id ?? lab.operators.find(item => item.executable)?.id ?? '')
  useEffect(() => {
    if (lab.projects.length === 0) return
    if (lab.projects.some(item => item.id === projectId)) return
    setProjectId(lab.projects[0].id)
  }, [lab.projects, projectId])
  useEffect(() => {
    if (lab.operators.length === 0) return
    if (lab.operators.some(item => item.id === operatorId)) return
    const sparse = lab.operators.find(item => item.code === 'sparse-gemm') ?? lab.operators.find(item => item.executable) ?? lab.operators[0]
    setOperatorId(sparse.id)
  }, [lab.operators, operatorId])
  const [name, setName] = useState('Sparse multiply')
  const [rows, setRows] = useState(8)
  const [cols, setCols] = useState(8)
  const [inner, setInner] = useState(8)
  const [density, setDensity] = useState(0.25)
  const [seed, setSeed] = useState(11)
  const [atol, setAtol] = useState(1e-6)
  const storedCandidate = [...(lab.experiment?.sources ?? [])].reverse().find(source => source.role === 'suggestion')?.content
  const [candidate, setCandidate] = useState(storedCandidate ?? 'def sparse_gemm(A, B):\n    return A @ B\n')
  const selected = lab.operators.find(item => item.id === operatorId)
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>OPTIMIZE</div><h1>Configure workload</h1><p>Only Sparse GEMM runs. Other catalogue entries stay visible and refuse execution.</p></div></div>
    {lab.error && <p role="alert">{lab.error}</p>}
    <section className="panel">
      <label className="field-label">Project</label>
      <select className="text-field" value={projectId} onChange={event => setProjectId(event.target.value)}>{lab.projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select>
      <label className="field-label">Operator</label>
      <select className="text-field" value={operatorId} onChange={event => setOperatorId(event.target.value)}>{lab.operators.map(item => <option key={item.id} value={item.id}>{item.symbol} {item.name}{item.executable ? '' : ' · not executable'}</option>)}</select>
      <p>{selected?.summary}</p>
      <label className="field-label">Name</label>
      <input className="text-field" value={name} onChange={event => setName(event.target.value)}/>
      <div className="shape-fields">
        <div><label className="field-label" htmlFor="shape-rows">Rows</label><input id="shape-rows" className="text-field" type="number" value={rows} onChange={event => setRows(Number(event.target.value))}/></div>
        <div><label className="field-label" htmlFor="shape-cols">Columns</label><input id="shape-cols" className="text-field" type="number" value={cols} onChange={event => setCols(Number(event.target.value))}/></div>
        <div><label className="field-label" htmlFor="shape-inner">Inner</label><input id="shape-inner" className="text-field" type="number" value={inner} onChange={event => setInner(Number(event.target.value))}/></div>
        <div><label className="field-label" htmlFor="shape-density">Density</label><input id="shape-density" className="text-field" type="number" step="0.05" value={density} onChange={event => setDensity(Number(event.target.value))}/></div>
        <div><label className="field-label" htmlFor="shape-seed">Seed</label><input id="shape-seed" className="text-field" type="number" value={seed} onChange={event => setSeed(Number(event.target.value))}/></div>
        <div><label className="field-label" htmlFor="shape-atol">Tolerance</label><input id="shape-atol" className="text-field" type="number" step="0.000001" value={atol} onChange={event => setAtol(Number(event.target.value))}/></div>
      </div>
      <button className="button button-primary" disabled={lab.busy || !projectId || !operatorId} onClick={() => lab.createExperiment({ project_id: projectId, operator_id: operatorId, name, rows, cols, inner_dim: inner, density, seed, atol })}>Save experiment</button>
    </section>
    <section className="panel">
      <h2>Candidate source</h2>
      <textarea className="text-field" rows={8} value={candidate} onChange={event => setCandidate(event.target.value)} spellCheck={false}/>
      <button className="button button-secondary" disabled={lab.busy || !lab.experiment} onClick={() => lab.saveCandidate(candidate)}>Save candidate</button>
      <button className="button button-secondary" disabled={lab.busy || !lab.experiment} onClick={() => { lab.analyze(); go('AI Analysis') }}>Analyze</button>
      <button className="button button-primary" disabled={lab.busy || !lab.experiment} onClick={() => { lab.startRun(); go('Execution Monitor') }}><Play size={15}/> Run</button>
    </section>
  </>
}

export function LiveAnalysis({ lab }: { lab: Lab }) {
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>AGNES</div><h1>Kernel analysis</h1><p>Findings come from the server-side Agnes call. No measured bottleneck is claimed without profiler samples.</p></div><button className="button button-primary" disabled={lab.busy || !lab.experiment} onClick={() => lab.analyze()}>Request analysis</button></div>
    {!lab.analysis && <section className="panel"><p>{lab.experiment ? 'No analysis stored for this session yet.' : 'Save an experiment before requesting analysis.'}</p>{lab.error && <p role="alert">{lab.error}</p>}</section>}
    {lab.analysis && <section className="panel"><h2>{lab.analysis.summary}</h2><p>{lab.analysis.model} · {lab.analysis.prompt_version} · {lab.analysis.duration_ms} ms · retries {lab.analysis.retry_count}</p><p>Tokens: {lab.analysis.prompt_tokens ?? 'not returned'} in / {lab.analysis.completion_tokens ?? 'not returned'} out</p>{lab.analysis.findings.map(finding => <article key={finding.title}><b>{finding.severity}: {finding.title}</b><p>{finding.evidence}</p><p>{finding.action}</p><span>{finding.measured ? 'Measured' : 'Not a measurement'}</span></article>)}</section>}
    <button className="button button-secondary" disabled={lab.busy || !lab.experiment} onClick={() => lab.suggest()}>Generate suggestion</button>
  </>
}

export function LiveOptimization({ lab }: { lab: Lab }) {
  const baseline = lab.experiment?.sources.find(source => source.role === 'baseline')?.content ?? ''
  return <div className="review-page">
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>REVIEW</div><h1>Optimization review</h1><p>The original baseline stays stored. Approving a suggestion does not mark it correct.</p></div></div>
    <div className="code-compare">
      <section className="code-pane"><div className="code-pane-head"><span>Baseline</span></div><pre>{baseline || 'No baseline loaded.'}</pre></section>
      <section className="code-pane"><div className="code-pane-head"><span>Suggestion</span></div><pre>{lab.suggestion?.content || 'No Agnes suggestion stored.'}</pre></section>
    </div>
    <div className="review-actions">
      <button className="button button-secondary" disabled={!lab.suggestion || lab.busy} onClick={() => lab.review('rejected')}>Reject</button>
      <button className="button button-primary" disabled={!lab.suggestion || lab.busy} onClick={() => lab.review('approved')}>Approve for a run</button>
    </div>
  </div>
}

export function LiveExecution({ lab }: { lab: Lab }) {
  const displayed = useDisplayedRun(lab)
  const status = displayed.results?.run.status
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>RUN</div><h1>Run monitor</h1><p>{lab.busy ? 'Waiting for the worker.' : 'The status below is the stored run, not a timer.'}</p></div><button className="button button-primary" disabled={lab.busy || !lab.experiment} onClick={() => lab.startRun()}><Play size={15}/> Run</button></div>
    <section className="panel">
      <p className="run-source">{displayed.source === 'history' ? 'Latest stored run' : displayed.source === 'session' ? 'This session' : 'No run loaded'}</p>
      <p>Run status: {status ?? (lab.busy ? 'running' : 'not started')}</p>
      <p>Verification: {displayed.results?.verification?.status ?? 'not run'}</p>
      {displayed.results?.run.error_message && <p role="alert">{displayed.results.run.error_message}</p>}
    </section>
  </>
}

export function LiveVerification({ lab }: { lab: Lab }) {
  const displayed = useDisplayedRun(lab)
  const verification = displayed.results?.verification
  const passed = verification?.status === 'pass'
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>VERIFICATION</div><h1>Verification center</h1><p>Pass requires the numerical comparison. A finished process is not enough.</p></div></div>
    {displayed.source === 'history' && <p className="run-source">Showing the latest stored run.</p>}
    {!verification && <section className="panel"><p>No verification result for the current run.</p></section>}
    {verification && <section className="panel"><div className="verify-seal"><ShieldCheck size={27}/><span>{passed ? 'PASSED' : verification.status.toUpperCase()}</span></div><p>Execution {verification.execution_status ?? displayed.results?.run.status}. Maximum absolute error {verification.max_abs_error ?? '—'}. Maximum relative error {verification.max_rel_error ?? '—'}. Mean absolute error {verification.mean_abs_error ?? '—'}.</p><p>Tolerance {verification.atol}.</p>{verification.cases.map((item, index) => <div key={index}><b>{String(item.name ?? `Case ${index + 1}`)}</b> · {String(item.verification_status ?? '')} · abs {String(item.max_absolute_error ?? '—')}</div>)}</section>}
  </>
}

export function LiveBenchmark({ lab }: { lab: Lab }) {
  const displayed = useDisplayedRun(lab)
  const benchmark = displayed.results?.benchmark
  const verified = displayed.results?.verification?.status === 'pass'
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>BENCHMARK</div><h1>Performance benchmarks</h1><p>Speedup is shown only when verification passed. Samples are the recorded medians, on CPU.</p></div></div>
    {displayed.source === 'history' && <p className="run-source">Showing the latest stored run.</p>}
    {!benchmark && <section className="panel"><p>No benchmark samples for the current run.</p></section>}
    {benchmark && <section className="panel">
      <AxisChart caption="MEDIAN RUNTIME" unit="Milliseconds. Both bars share one axis, from 0 to the slower median." series={[
        { label: 'Baseline', value: benchmark.baseline_median_seconds * 1000, tone: 'gray' },
        { label: 'Candidate', value: benchmark.candidate_median_seconds * 1000 },
      ]}/>
      <p>Baseline median {formatSeconds(benchmark.baseline_median_seconds)}</p>
      <p>Candidate median {formatSeconds(benchmark.candidate_median_seconds)}</p>
      <p>Speedup {verified ? formatSpeed(benchmark.speedup) : 'withheld — verification did not pass'}</p>
      <p>Runtime change {verified && benchmark.runtime_improvement_percent != null ? `${benchmark.runtime_improvement_percent.toFixed(2)}%` : '—'}</p>
      <p>Memory change {verified && benchmark.memory_reduction_percent != null ? `${benchmark.memory_reduction_percent.toFixed(2)}%` : '—'}</p>
      <p>Resident set baseline {benchmark.baseline_peak_rss_bytes ?? '—'} bytes, candidate {benchmark.candidate_peak_rss_bytes ?? '—'} bytes.</p>
      <p>tracemalloc baseline {benchmark.baseline_peak_tracemalloc_bytes} bytes, candidate {benchmark.candidate_peak_tracemalloc_bytes} bytes. These are not the same measurement.</p>
      <p>Candidate samples: {benchmark.candidate_sample_seconds.map(value => formatSeconds(value)).join(', ')}</p>
    </section>}
  </>
}

export function LiveHistory({ lab }: { lab: Lab }) {
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>HISTORY</div><h1>Experiment history</h1></div><button className="button button-secondary" onClick={() => lab.exportHistory()}>Export history</button></div>
    <div className="table-scroll"><table className="data-table"><thead><tr><th>Experiment</th><th>Project</th><th>Operator</th><th>Status</th><th>Verification</th><th>Speedup</th></tr></thead><tbody>
      {lab.history.map(item => <tr key={item.experiment_id}><td>{item.name}</td><td>{item.project_name}</td><td>{item.operator_name}</td><td>{item.status}</td><td>{item.verification_status ?? '—'}</td><td>{formatSpeed(item.speedup)}</td></tr>)}
    </tbody></table></div>
    {lab.history.length === 0 && <p>No experiments yet.</p>}
  </>
}

export function LiveSettings({ lab }: { lab: Lab }) {
  const settings = lab.settings
  const [name, setName] = useState(settings?.display_name ?? '')
  const [timezone, setTimezone] = useState<SettingsTimezone>(settings?.timezone ?? 'UTC')
  const [atol, setAtol] = useState(settings?.default_atol ?? 1e-6)
  useEffect(() => {
    if (!settings) return
    setName(settings.display_name)
    setTimezone(settings.timezone as SettingsTimezone)
    setAtol(settings.default_atol)
  }, [settings])
  return <>
    <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-pixel"/>SETTINGS</div><h1>Settings</h1><p>Signed in as {settings?.email ?? '…'}</p></div><button className="button button-primary" disabled={lab.busy} onClick={() => lab.saveSettings({ display_name: name, timezone, default_atol: atol })}>Save changes</button></div>
    <section className="panel">
      <label className="field-label">Display name</label>
      <input className="text-field" value={name} onChange={event => setName(event.target.value)}/>
      <label className="field-label">Timezone</label>
      <select className="text-field" value={timezone} onChange={event => setTimezone(event.target.value as SettingsTimezone)}>
        <option>Asia/Kolkata</option><option>UTC</option><option>America/Los_Angeles</option>
      </select>
      <label className="field-label">Default absolute tolerance</label>
      <input className="text-field" type="number" step="0.000001" value={atol} onChange={event => setAtol(Number(event.target.value))}/>
      <p>Agnes credentials stay on the server. This page cannot set an API key.</p>
    </section>
  </>
}
