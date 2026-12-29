import { NucleusBatchPanel } from './components/NucleusBatchPanel'
import { currentSuggestion, latestBaseline } from './source-selection'
import { describeTrustState, deriveMeasurementTrustState, gateVerifiedSpeedup } from './measurement-trust'
import { classifyOperator, defaultSourceForOperator, isGenerationEnabled, validateSourceFile } from './operator-catalog'
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, Archive, ArrowDownRight, ArrowRight, CheckCircle2, Code2, Copy, Cpu,
  Edit3, FileCode2, Gauge, Layers3, Play, Plus, RotateCcw, Search, ShieldCheck, Trash2, Upload, XCircle, Zap
} from 'lucide-react'
import type { useLab } from './hooks/useLab'
import type { OnboardingTourStatus } from './onboarding/tourConfig'

type Lab = ReturnType<typeof useLab>
type SettingsTimezone = 'Asia/Kolkata' | 'UTC' | 'America/Los_Angeles'
type Page = 'Dashboard' | 'Projects' | 'Operator Workspace' | 'AI Analysis' | 'Optimization Workspace' | 'Execution Monitor' | 'Verification Center' | 'Benchmark Lab' | 'Experiment History' | 'Settings'
type Go = (page: Page) => void

function formatSpeed(value: number | null | undefined) {
  return value == null ? '—' : `${value.toFixed(3)}×`
}

function formatSeconds(value: number | null | undefined) {
  return value == null ? '—' : `${(value * 1000).toFixed(3)} ms`
}

function formatBytes(value: number | null | undefined) {
  if (value == null) return '—'
  if (value >= 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(2)} MB`
  if (value >= 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${value} B`
}

function statusTone(status: string | null | undefined) {
  if (status === 'pass' || status === 'succeeded') return 'good'
  if (status === 'fail' || status === 'failed') return 'warn'
  return 'blue'
}

export function LiveDashboard({ lab, go }: { lab: Lab; go: Go }) {
  const verified = lab.history.filter(item => item.verification_status === 'pass').length
  const failed = lab.history.filter(item => item.verification_status === 'fail').length
  const samples = lab.run?.benchmark?.candidate_sample_seconds ?? []
  const maxSample = samples.length > 0 ? Math.max(...samples) : 0
  const stats = [
    ['Active projects', String(lab.projects.length).padStart(2, '0'), Layers3],
    ['Experiments run', String(lab.history.length).padStart(2, '0'), Activity],
    ['Verified passes', String(verified).padStart(2, '0'), ShieldCheck],
    ['Failed checks', String(failed).padStart(2, '0'), Zap],
  ] as const

  return <div className="dash-scope">
    <section className="dash-hero">
      <div className="dash-hero-inner">
        <div className="dash-hero-top">
          <div className="dash-eyebrow">
            <i className="live-dot"/> WORKSPACE OVERVIEW <span className="dash-sep">/</span> {lab.health === 'ok' ? 'API CONNECTED' : 'LOCAL SESSION'}
            {lab.agnesConfigured !== null && <><span className="dash-sep">/</span> {lab.agnesConfigured ? 'AGNES READY' : 'AGNES KEY UNSET'}</>}
          </div>
          <span className="dash-chip">
            {lab.experiment ? lab.experiment.name.toUpperCase() : 'NO ACTIVE EXPERIMENT'}
            {lab.usage ? ` · ${lab.usage.cpu_seconds.toFixed(3)}s CPU (${lab.usageWindow.toUpperCase()})` : ''}
          </span>
        </div>
        <div className="dash-hero-main">
          <div className="dash-hero-copy">
            <h1>Optimization workspace</h1>
            <p>Counts and timings come directly from the API. A failed verification never publishes a speedup.</p>
          </div>
          <div className="dash-hero-actions">
            <button className="dash-btn dash-btn-ghost" onClick={() => go('Projects')}><Layers3 size={15}/> Projects</button>
            <button className="dash-btn dash-btn-solid" onClick={() => go('Operator Workspace')}><Plus size={15}/> Configure workload</button>
          </div>
        </div>
      </div>
    </section>

    <div className="dash-stats">
      {stats.map(([label, value, Icon]) => (
        <div className="dash-stat" key={label}>
          <span>{label}</span>
          <b>{value}</b>
          <Icon size={15}/>
        </div>
      ))}
    </div>

    {lab.error && <p role="alert">{lab.error}</p>}

    <div className="dashboard-grid">
      <section className="panel performance-panel">
        <div className="panel-heading">
          <div>
            <div className="section-kicker">MEASURED TIMINGS</div>
            <h2>Latest candidate samples</h2>
          </div>
          <span className="small-label">{samples.length > 0 ? `${samples.length} SAMPLES` : 'AWAITING RUN'}</span>
        </div>
        {samples.length === 0 ? (
          <div className="empty-state">
            <Gauge size={20}/>
            <b>No measured samples yet</b>
            <span>Save and run a Sparse GEMM experiment to record candidate timings.</span>
          </div>
        ) : (
          <div className="bar-chart" style={{ marginTop: 18 }}>
            {samples.map((value, index) => {
              const pct = maxSample > 0 ? Math.max(12, Math.round((value / maxSample) * 100)) : 50
              return (
                <div className="bar-group" key={index}>
                  <div className="bars">
                    <i style={{ height: `${pct}%`, background: 'var(--blue)' }} title={formatSeconds(value)}/>
                  </div>
                  <span>#{index + 1} · {(value * 1000).toFixed(2)}ms</span>
                </div>
              )
            })}
          </div>
        )}
      </section>

      <section className="panel activity-panel">
        <div className="panel-heading">
          <div>
            <div className="section-kicker">WORKSPACE PULSE</div>
            <h2>Recent activity</h2>
          </div>
          <button className="text-link" onClick={() => go('Experiment History')}>View all <ArrowRight size={13}/></button>
        </div>
        <div className="activity-list">
          {lab.activity.length === 0 ? (
            <p>No activity recorded yet.</p>
          ) : (
            lab.activity.slice(0, 5).map(item => (
              <div className="activity-item" key={item.id}>
                <div className="activity-icon blue"><Activity size={14}/></div>
                <div className="activity-copy">
                  <b>{item.title}</b>
                  <span>{item.detail}</span>
                </div>
                <time>{new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time>
              </div>
            ))
          )}
        </div>
      </section>
    </div>

    {lab.usage && (
      <section className="panel" style={{ marginBottom: 16 }}>
        <div className="panel-heading">
          <div>
            <div className="section-kicker">TELEMETRY · {lab.usage.window.toUpperCase()}</div>
            <h2>Run throughput ({lab.usage.total_runs} runs · {lab.usage.verified_passes} passed)</h2>
          </div>
          <div className="segmented">
            {(['7d', '30d', '90d'] as const).map(w => (
              <button key={w} className={lab.usageWindow === w ? 'selected' : ''} disabled={lab.busy} onClick={() => void lab.loadUsage(w)}>
                {w.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        <div className="bar-chart" style={{ marginTop: 14 }}>
          {(() => {
            const slice = lab.usage.throughput.slice(-14)
            const maxRuns = Math.max(1, ...slice.map(d => d.runs))
            return slice.map(day => {
              const pct = day.runs > 0 ? Math.max(12, Math.round((day.runs / maxRuns) * 100)) : 4
              return (
                <div className="bar-group" key={day.date}>
                  <div className="bars">
                    <i style={{ height: `${pct}%`, background: day.runs > 0 ? 'var(--blue)' : '#e5e7eb' }} title={`${day.date}: ${day.runs} run(s)`}/>
                  </div>
                  <span>{day.date.slice(5)}</span>
                </div>
              )
            })
          })()}
        </div>
      </section>
    )}

    <section className="panel table-panel">
      <div className="panel-heading table-title">
        <div>
          <div className="section-kicker">LATEST RUNS <span className="tiny-count">{String(lab.history.length).padStart(2, '0')}</span></div>
          <h2>Recent experiments</h2>
        </div>
        <button className="text-link" onClick={() => go('Experiment History')}>Experiment history <ArrowRight size={13}/></button>
      </div>
      {lab.history.length === 0 ? (
        <div className="empty-state">
          <Code2 size={20}/>
          <b>No experiments yet</b>
          <span>Create a project and configure a Sparse GEMM workload.</span>
        </div>
      ) : (
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>EXPERIMENT</th><th>PROJECT</th><th>OPERATOR</th><th>VERIFICATION</th><th>SPEEDUP</th><th>UPDATED</th></tr></thead>
            <tbody>
              {lab.history.slice(0, 5).map((item, idx) => (
                <tr key={item.experiment_id} onClick={() => { void lab.selectExperiment(item.experiment_id).then(() => go('Verification Center')) }} tabIndex={0}>
                  <td><span className="experiment-name"><span className="row-marker">{String(idx + 1).padStart(2, '0')}</span>{item.name}</span></td>
                  <td>{item.project_name}</td>
                  <td><code className="operator-code">{item.operator_name}</code></td>
                  <td><span className={`status status-${statusTone(item.verification_status ?? item.status)}`}><i/>{item.verification_status ?? item.status}</span></td>
                  <td className="mono-value">{formatSpeed(item.speedup)}</td>
                  <td className="muted-cell">{new Date(item.updated_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>

    <div className="quick-grid">
      <button className="quick-action" onClick={() => go('Operator Workspace')}><div className="quick-icon blue-icon"><Code2 size={17}/></div><div><b>Start an optimization</b><span>Configure a numerical workload</span></div><ArrowRight size={15}/></button>
      <button className="quick-action" onClick={() => go('Benchmark Lab')}><div className="quick-icon black-icon"><Gauge size={17}/></div><div><b>Compare performance</b><span>Explore measured benchmark results</span></div><ArrowRight size={15}/></button>
      <button className="quick-action" onClick={() => go('Verification Center')}><div className="quick-icon light-icon"><ShieldCheck size={17}/></div><div><b>Verify a result</b><span>Review numerical accuracy</span></div><ArrowRight size={15}/></button>
    </div>
  </div>
}

export function LiveProjects({ lab, go: _go, onOpenProject }: { lab: Lab; go: Go; onOpenProject: (id: string) => void }) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [createAttempted, setCreateAttempted] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<'All' | 'active' | 'archived'>('All')
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editName, setEditName] = useState('')
  const [editDesc, setEditDesc] = useState('')

  const shown = useMemo(() => lab.projects.filter(project => {
    const matchesSearch = project.name.toLowerCase().includes(search.toLowerCase()) || project.description.toLowerCase().includes(search.toLowerCase())
    const matchesStatus = filter === 'All' || project.status === filter
    return matchesSearch && matchesStatus
  }), [lab.projects, search, filter])

  return <>
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>WORKSPACE / PROJECTS</div><h1>Projects</h1><p>Projects are loaded from your account and persist across sessions.</p></div>
    </div>

    <div className="toolbar">
      <label className="search-field">
        <Search size={15}/>
        <input aria-label="Search projects" placeholder="Search projects…" value={search} onChange={event => setSearch(event.target.value)}/>
      </label>
      <div className="segmented">
        {(['All', 'active', 'archived'] as const).map(status => (
          <button key={status} className={filter === status ? 'selected' : ''} onClick={() => setFilter(status)}>
            {status === 'All' ? 'All' : status === 'active' ? 'Active' : 'Archived'}
          </button>
        ))}
      </div>
    </div>

    <form className="panel" style={{ marginBottom: 16 }} onSubmit={async event => {
      event.preventDefault()
      if (!name.trim() || lab.busy) return
      setCreateAttempted(true)
      const created = await lab.createProject(name.trim(), description.trim())
      if (created) {
        setName('')
        setDescription('')
        setSearch('')
        setFilter('All')
        setCreateAttempted(false)
      }
    }}>
      <div className="section-kicker">NEW PROJECT</div>
      <div className="settings-form-grid" style={{ marginTop: 10 }}>
        <div>
          <label className="field-label" htmlFor="live-project">Project name</label>
          <input id="live-project" className="text-field" placeholder="e.g. Sparse Linear Algebra" maxLength={120} value={name} onChange={event => setName(event.target.value)}/>
        </div>
        <div>
          <label className="field-label" htmlFor="live-project-description">Description</label>
          <input id="live-project-description" className="text-field" placeholder="Optional workload summary" maxLength={4000} value={description} onChange={event => setDescription(event.target.value)}/>
        </div>
      </div>
      {createAttempted && lab.error && <p role="alert" className="field-hint">{lab.error}</p>}
      <button className="button button-primary" type="submit" disabled={lab.busy || !name.trim()} style={{ marginTop: 12 }}><Plus size={15}/> Create project</button>
    </form>

    <div className="project-grid">
      {shown.map((project, idx) => (
        <article className="project-card" key={project.id}>
          <div className="project-card-top">
            <span className={`project-glyph glyph-${idx % 4}`}><Layers3 size={18}/></span>
            <span className={`status status-${project.status === 'archived' ? 'warn' : 'good'}`}><i/>{project.status}</span>
          </div>
          <div className="project-card-main">
            {editingId === project.id ? (
              <div style={{ display: 'grid', gap: 6 }}>
                <input className="text-field" value={editName} onChange={event => setEditName(event.target.value)} aria-label="Edit project name"/>
                <input className="text-field" value={editDesc} onChange={event => setEditDesc(event.target.value)} aria-label="Edit project description" placeholder="Description"/>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button className="button button-primary" style={{ height: 28, padding: '0 10px' }} disabled={lab.busy || !editName.trim()} onClick={() => void lab.updateProject(project.id, { name: editName.trim(), description: editDesc.trim() }).then(() => setEditingId(null))}>Save</button>
                  <button className="button button-secondary" style={{ height: 28, padding: '0 10px' }} onClick={() => setEditingId(null)}>Cancel</button>
                </div>
              </div>
            ) : (
              <>
                <h3>{project.name}</h3>
                <p>{project.description || 'No description provided.'}</p>
              </>
            )}
          </div>
          <div className="project-card-meta">
            <div><span>EXPERIMENTS</span><b>{project.experiment_count}</b></div>
            <div><span>LAST RUN</span><b>{project.last_run_at ? new Date(project.last_run_at).toLocaleDateString() : 'Never'}</b></div>
            <button
              className="project-open"
              title="Rename project"
              aria-label={`Rename ${project.name}`}
              disabled={lab.busy}
              onClick={() => { setEditingId(project.id); setEditName(project.name); setEditDesc(project.description) }}
            >
              <Edit3 size={14}/>
            </button>
            <button
              className="project-open"
              title={project.status === 'archived' ? 'Restore project' : 'Archive project'}
              aria-label={project.status === 'archived' ? `Restore ${project.name}` : `Archive ${project.name}`}
              disabled={lab.busy}
              onClick={() => void lab.updateProject(project.id, { status: project.status === 'archived' ? 'active' : 'archived' })}
            >
              <Archive size={14}/>
            </button>
            <button
              className="project-open"
              title="Delete project"
              aria-label={`Delete ${project.name}`}
              onClick={() => void lab.deleteProject(project.id)}
            >
              <Trash2 size={14}/>
            </button>
            <button className="project-open" aria-label={`Open ${project.name}`} disabled={project.status === 'archived'} onClick={() => onOpenProject(project.id)}><ArrowRight size={16}/></button>
          </div>
        </article>
      ))}
    </div>
    {shown.length === 0 && <div className="empty-state"><Search size={20}/><b>No matching projects</b><span>Create a project above or adjust your filter.</span></div>}
  </>
}

function reviewerName(reviewer: string | null, userId: string | null, displayName: string) {
  if (!reviewer) return displayName
  if (userId && reviewer === userId) return displayName
  if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(reviewer)) return 'another reviewer'
  return reviewer
}

function runBlockedReason(lab: Lab): string | null {
  if (!lab.suggestion) return null
  if (lab.reviewState.decision === 'rejected') return 'The latest candidate suggestion was rejected. Save or generate a new candidate before running.'
  if (lab.reviewState.decision === 'stale') return lab.reviewState.invalidationReason ?? 'Approval is stale. Approve the candidate again before running.'
  return null
}

export function LiveWorkspace({
  lab,
  go,
  initialPrompt = '',
  initialOperatorName = '',
  initialProjectId = '',
  onClearInitial,
}: {
  lab: Lab
  go: Go
  initialPrompt?: string
  initialOperatorName?: string
  initialProjectId?: string
  onClearInitial?: () => void
}) {
  const [projectId, setProjectId] = useState(initialProjectId || lab.projects.find(item => item.status === 'active')?.id || '')
  const [operatorId, setOperatorId] = useState((lab.operators.find(item => item.code === 'sparse-gemm') ?? lab.operators.find(item => item.executable))?.id ?? '')
  const [name, setName] = useState(initialPrompt || 'Sparse multiply')
  const [rows, setRows] = useState(8)
  const [cols, setCols] = useState(8)
  const [inner, setInner] = useState(8)
  const [density, setDensity] = useState(0.25)
  const [seed, setSeed] = useState(11)
  const [atol, setAtol] = useState(1e-6)
  const [activeTab, setActiveTab] = useState<'candidate' | 'baseline'>('candidate')
  // G-08: independent state buffers for baseline and candidate editors so
  // upload/paste/edit/operator-switch never cross-contaminate each other.
  const [uploadedBaseline, setUploadedBaseline] = useState<{ filename: string; content: string; origin: 'upload' } | null>(null)
  const [uploadError, setUploadError] = useState('')
  const storedCandidate = currentSuggestion(lab.experiment?.sources ?? [])?.content
  const baselineSource = latestBaseline(lab.experiment?.sources ?? [])
  const [baselineDraft, setBaselineDraft] = useState(baselineSource?.content ?? '')
  const [baselineDirty, setBaselineDirty] = useState(false)
  const [candidate, setCandidate] = useState(storedCandidate ?? defaultSourceForOperator(lab.operators.find(item => item.id === operatorId)?.code))
  const [candidateDirty, setCandidateDirty] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const appliedInitialRef = useRef(false)
  const lastExperimentIdRef = useRef<string | null>(null)
  const uploadSeqRef = useRef(0)
  const explicitProjectRef = useRef(initialProjectId)

  useEffect(() => {
    if (!projectId) {
      const first = lab.projects.find(item => item.status === 'active')
      if (first) setProjectId(first.id)
    }
  }, [projectId, lab.projects])

  useEffect(() => {
    if (initialOperatorName && lab.operators.length > 0) {
      const matched = lab.operators.find(item => item.name.toLowerCase() === initialOperatorName.toLowerCase())
      if (matched) setOperatorId(matched.id)
      onClearInitial?.()
    } else if (!operatorId && lab.operators.length > 0) {
      const execOp = lab.operators.find(item => item.code === 'sparse-gemm') ?? lab.operators.find(item => item.executable) ?? lab.operators[0]
      setOperatorId(execOp.id)
    }
  }, [operatorId, lab.operators, initialOperatorName, onClearInitial])

  useEffect(() => {
    if (initialPrompt) {
      appliedInitialRef.current = true
      setName(initialPrompt.slice(0, 80))
      onClearInitial?.()
    }
  }, [initialPrompt, onClearInitial])

  useEffect(() => {
    if (!lab.experiment || appliedInitialRef.current) return
    const switchedExperiment = lastExperimentIdRef.current !== lab.experiment.id
    if (!explicitProjectRef.current) setProjectId(lab.experiment.project_id)
    setOperatorId(lab.experiment.operator_id)
    setName(lab.experiment.name)
    setRows(lab.experiment.rows)
    setCols(lab.experiment.cols)
    setInner(lab.experiment.inner_dim)
    setDensity(lab.experiment.density ?? 0.25)
    setSeed(lab.experiment.seed)
    setAtol(lab.experiment.atol)
    const expBaseline = latestBaseline(lab.experiment.sources)
    const expSuggestion = currentSuggestion(lab.experiment.sources)
    if (switchedExperiment) {
      lastExperimentIdRef.current = lab.experiment.id
      uploadSeqRef.current += 1
      setUploadedBaseline(null)
      setBaselineDraft(expBaseline?.content ?? '')
      setBaselineDirty(false)
      setCandidate(expSuggestion?.content ?? defaultSourceForOperator(lab.operators.find(item => item.id === lab.experiment?.operator_id)?.code))
      setCandidateDirty(false)
    } else {
      // Only hydrate buffers that the user has not edited locally.
      // Updating baseline must NEVER overwrite the candidate editor buffer.
      if (!baselineDirty && !uploadedBaseline && expBaseline) setBaselineDraft(expBaseline.content)
      if (!candidateDirty && expSuggestion) setCandidate(expSuggestion.content)
    }
  }, [lab.experiment, lab.operators, baselineDirty, uploadedBaseline, candidateDirty])

  useEffect(() => {
    if (!initialProjectId) return
    explicitProjectRef.current = initialProjectId
    setProjectId(initialProjectId)
    onClearInitial?.()
  }, [initialProjectId, onClearInitial])

  const selected = lab.operators.find(item => item.id === operatorId)
  const selectedClass = selected ? classifyOperator(selected) : null
  const activeMatches = Boolean(lab.experiment && lab.experiment.project_id === projectId && lab.experiment.operator_id === operatorId)
  const effectiveBaseline = uploadedBaseline
    ? uploadedBaseline
    : baselineDirty
      ? { filename: baselineSource?.filename ?? 'baseline.py', content: baselineDraft, origin: 'editor' as const }
      : null
  const workload = { project_id: projectId, operator_id: operatorId, name, rows, cols, inner_dim: inner, density, seed, atol, ...(effectiveBaseline ? { source: effectiveBaseline } : {}) }

  const handleUpload = async (file: File) => {
    setUploadError('')
    const seq = ++uploadSeqRef.current
    const startExpId = lab.experiment?.id ?? null
    const startOpId = operatorId
    try {
      const content = await file.text()
      // Ignore stale async reads if another file was selected or context switched.
      if (uploadSeqRef.current !== seq) return
      if ((lab.experiment?.id ?? null) !== startExpId || operatorId !== startOpId) return
      const check = validateSourceFile(file, content)
      if (!check.ok) { setUploadError(check.error); return }
      const source = { filename: file.name, content, origin: 'upload' as const }
      if (activeMatches && !(await lab.updateBaselineSource(file.name, content, 'upload'))) return
      if (uploadSeqRef.current !== seq) return
      // G-08: update ONLY the baseline buffer; never overwrite the candidate editor.
      setUploadedBaseline(source)
      setBaselineDraft(content)
      setBaselineDirty(false)
      setActiveTab('baseline')
    } catch {
      if (uploadSeqRef.current === seq) setUploadError('Could not read the source file.')
    }
  }

  const copySource = async () => {
    const text = activeTab === 'baseline' ? baselineDraft : candidate
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      // Clipboard unavailable in restricted contexts
    }
  }

  return <>
    <div className="page-heading workspace-heading">
      <div>
        <div className="eyebrow"><span className="eyebrow-pixel"/>OPTIMIZE / OPERATOR WORKSPACE</div>
        <h1>Configure workload</h1>
        <p>Operators and execution/generation capabilities are loaded from the backend catalogue. Baseline and candidate editor buffers are kept independent.</p>
      </div>
      <div className="heading-actions">
        <button className="button button-secondary" onClick={() => fileRef.current?.click()}><Upload size={15}/> Upload baseline</button>
      </div>
    </div>

    <input ref={fileRef} type="file" accept=".py,.txt" hidden onChange={event => {
      const file = event.target.files?.[0]
      if (file) void handleUpload(file)
      event.target.value = ''
    }}/>

    {lab.error && <p role="alert">{lab.error}</p>}
    {uploadError && <p role="alert">{uploadError}</p>}

    <div className="operator-layout">
      <div className="editor-column">
        <div className="panel editor-panel" data-tour="code-editor">
          <div className="editor-toolbar">
            <div className="editor-file">
              <FileCode2 size={15}/>
              <span>{activeTab === 'candidate' ? 'candidate.py' : (uploadedBaseline?.filename ?? baselineSource?.filename ?? 'baseline.py')}</span>
              {((activeTab === 'candidate' && candidateDirty) || (activeTab === 'baseline' && baselineDirty)) && <i className="unsaved-dot"/>}
            </div>
            <div className="editor-controls">
              <button className="icon-button" aria-label="Copy source" onClick={() => void copySource()}><Copy size={14}/></button>
            </div>
          </div>
          <div className="editor-tabs">
            <button className={activeTab === 'candidate' ? 'active' : ''} onClick={() => setActiveTab('candidate')}>Candidate</button>
            <button className={activeTab === 'baseline' ? 'active' : ''} onClick={() => setActiveTab('baseline')}>Baseline</button>
            <span className="editor-lang">PYTHON <i/></span>
          </div>
          {activeTab === 'candidate' ? (
            <textarea
              aria-label="Candidate source editor"
              className="code-editor"
              style={{ width: '100%', border: 'none', padding: 14, resize: 'vertical', fontFamily: 'var(--mono)' }}
              rows={12}
              value={candidate}
              onChange={event => { setCandidate(event.target.value); setCandidateDirty(true) }}
              spellCheck={false}
            />
          ) : (
            <textarea
              aria-label="Baseline source editor"
              className="code-editor"
              style={{ width: '100%', border: 'none', padding: 14, resize: 'vertical', fontFamily: 'var(--mono)' }}
              rows={12}
              value={baselineDraft}
              placeholder="Paste or upload baseline Python source. Editing here never alters the candidate buffer."
              onChange={event => { setBaselineDraft(event.target.value); setBaselineDirty(true); setUploadedBaseline(null) }}
              spellCheck={false}
            />
          )}
          <div className="editor-status">
            <span><i/> {lab.experiment ? `Active: ${lab.experiment.name}` : 'No experiment saved yet'}</span>
            <span>{activeTab === 'candidate' ? 'CANDIDATE BUFFER' : 'BASELINE BUFFER'} <i/> UTF-8</span>
          </div>
        </div>

        <div className="toolbar" style={{ marginTop: 12, flexWrap: 'wrap' }}>
          <button className="button button-secondary" disabled={lab.busy || !lab.experiment || !candidate.trim()} onClick={async () => {
            if (await lab.saveCandidate(candidate)) setCandidateDirty(false)
          }}>Save candidate</button>
          <button className="button button-secondary" disabled={lab.busy || !lab.experiment || !baselineDraft.trim()} onClick={async () => {
            const filename = uploadedBaseline?.filename ?? baselineSource?.filename ?? 'baseline.py'
            const origin = uploadedBaseline ? 'upload' : 'editor'
            if (await lab.updateBaselineSource(filename, baselineDraft, origin)) {
              setBaselineDirty(false)
              setUploadedBaseline(null)
            }
          }}>Update baseline</button>
          <button className="button button-secondary" disabled={lab.busy || !lab.experiment} onClick={() => { void lab.analyze(); go('AI Analysis') }}>Analyze with Agnes</button>
          <button className="button button-primary" disabled={lab.busy || !lab.experiment || runBlockedReason(lab) !== null} title={runBlockedReason(lab) ?? undefined} onClick={async () => {
            const saved = await lab.saveCandidate(candidate)
            if (!saved) return
            setCandidateDirty(false)
            go('Execution Monitor')
            await lab.startRun()
          }}><Play size={15}/> {lab.busy ? 'Saving / running…' : 'Run & verify'}</button>
        </div>
      </div>

      <aside className="config-column" data-tour="operator-config">
        <section className="panel config-panel">
          <div className="config-heading">
            <div><div className="section-kicker">01 / OPERATOR</div><h2>Workload &amp; kernel</h2></div>
          </div>
          <label className="field-label" htmlFor="ws-project">Project</label>
          <select id="ws-project" className="form-select" value={projectId} onChange={event => setProjectId(event.target.value)}>
            {!projectId && <option value="">Create a project first</option>}
            {lab.projects.filter(project => project.status === 'active').map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
          <button className="button button-quiet" onClick={() => go('Projects')}><Plus size={14}/> Manage or create projects</button>

          <label className="field-label" htmlFor="ws-operator">Operator</label>
          <select id="ws-operator" className="form-select" disabled={lab.operatorsLoading} value={operatorId} onChange={event => {
            const nextId = event.target.value
            setOperatorId(nextId)
            const next = lab.operators.find(item => item.id === nextId)
            // G-08: do not overwrite an edited candidate buffer when switching operators.
            if (!candidateDirty && !storedCandidate) setCandidate(defaultSourceForOperator(next?.code))
          }}>
            {lab.operatorsLoading && <option value="">Loading operator catalogue…</option>}
            {lab.operators.map(item => {
              const cls = classifyOperator(item)
              return <option key={item.id} value={item.id}>{item.symbol} {item.name}{cls.tier === 'generation_enabled' ? '' : ` · ${cls.label}`}</option>
            })}
          </select>
          {selected && <p className="field-hint">{selected.summary} · {selectedClass?.reason}</p>}

          <label className="field-label" htmlFor="ws-name">Experiment name</label>
          <input id="ws-name" className="text-field" value={name} onChange={event => setName(event.target.value)}/>

          <div className="divider"/>
          <div className="config-heading compact"><div><div className="section-kicker">02 / INPUT SHAPE</div><h2>Matrix &amp; sparsity</h2></div></div>
          <div className="dimension-row">
            <div><label className="field-label" htmlFor="ws-rows">Rows <code>m</code></label><input id="ws-rows" className="text-field mono-input" type="number" value={rows} onChange={event => setRows(Number(event.target.value))}/></div>
            <span className="dimension-x">×</span>
            <div><label className="field-label" htmlFor="ws-cols">Cols <code>n</code></label><input id="ws-cols" className="text-field mono-input" type="number" value={cols} onChange={event => setCols(Number(event.target.value))}/></div>
          </div>
          <div className="dimension-row" style={{ marginTop: 8 }}>
            <div><label className="field-label" htmlFor="ws-inner">Inner <code>k</code></label><input id="ws-inner" className="text-field mono-input" type="number" value={inner} onChange={event => setInner(Number(event.target.value))}/></div>
            <span className="dimension-x">·</span>
            <div><label className="field-label" htmlFor="ws-density">Density</label><input id="ws-density" className="text-field mono-input" type="number" step="0.05" value={density} onChange={event => setDensity(Number(event.target.value))}/></div>
          </div>

          <div className="divider"/>
          <div className="config-heading compact"><div><div className="section-kicker">03 / TOLERANCE</div><h2>Verification gate</h2></div></div>
          <div className="dimension-row">
            <div><label className="field-label" htmlFor="ws-seed">Seed</label><input id="ws-seed" className="text-field mono-input" type="number" value={seed} onChange={event => setSeed(Number(event.target.value))}/></div>
            <span className="dimension-x">·</span>
            <div><label className="field-label" htmlFor="ws-atol">Abs tol</label><input id="ws-atol" className="text-field mono-input" type="number" step="0.000001" value={atol} onChange={event => setAtol(Number(event.target.value))}/></div>
          </div>

          <button className="button button-primary analyze-full" disabled={lab.busy || !projectId || !operatorId} onClick={() => lab.createExperiment(workload)}>
            <Plus size={15}/> Save experiment
          </button>
          <p className="field-hint">Upload baseline to use your source file. The function must match the selected operator. Save the experiment before generating an Agnes candidate.</p>
          {lab.experiment && (
            <button className="button button-secondary analyze-full" style={{ marginTop: 8 }} disabled={lab.busy} onClick={() => lab.updateExperiment({ name, rows, cols, inner_dim: inner, density, seed, atol })}>
              Update active experiment
            </button>
          )}
        </section>
      </aside>
    </div>
  </>
}

export function LiveAnalysis({ lab, go }: { lab: Lab; go: Go }) {
  const baselineFile = latestBaseline(lab.experiment?.sources ?? [])?.filename ?? 'baseline.py'
  const activeOp = lab.operators.find(item => item.id === lab.experiment?.operator_id)
  const opClass = activeOp ? classifyOperator(activeOp) : null
  const canGenerate = isGenerationEnabled(activeOp)
  const tokensText = lab.analysis?.prompt_tokens != null || lab.analysis?.completion_tokens != null
    ? `${lab.analysis.prompt_tokens ?? 0} in / ${lab.analysis.completion_tokens ?? 0} out`
    : 'Not returned'

  return <>
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>AGNES / AI ANALYSIS</div><h1>Kernel analysis</h1><p>Findings come from the server-side Agnes call. Every observation is an AI hypothesis until measured by the execution backend.</p></div>
      <div className="heading-actions">
        <button className="button button-secondary" disabled={lab.busy || !lab.experiment || !canGenerate} title={!canGenerate ? opClass?.reason : undefined} onClick={() => { void lab.suggest() }}>{lab.busy ? 'Generating…' : 'Generate suggestion'}</button>
        <button className="button button-primary" disabled={lab.busy || !lab.experiment} onClick={() => { void lab.analyze() }}><Zap size={15}/> {lab.busy ? 'Analyzing…' : 'Request analysis'}</button>
      </div>
    </div>

    {lab.experiment && !canGenerate && opClass && (
      <section className="panel" role="status" style={{ marginBottom: 14, borderColor: '#f59e0b', background: '#fffbeb' }}>
        <p style={{ margin: 0 }}><b>AI generation disabled for {activeOp?.name ?? 'this operator'}:</b> {opClass.reason}</p>
      </section>
    )}

    {lab.error && <section className="panel" role="alert" style={{ marginBottom: 14 }}><p>{lab.error}</p></section>}
    {!lab.analysis && <section className="panel"><p>{lab.experiment ? 'No analysis stored for this session yet.' : 'Save an experiment before requesting analysis.'}</p></section>}

    {lab.analysis && <>
      {/* A. Analysis overview */}
      <div className="metric-grid" style={{ marginBottom: 14 }}>
        <div className="metric"><div className="metric-top"><span>Model</span></div><div className="metric-value" style={{ fontSize: 18 }}>{lab.analysis.model}</div></div>
        <div className="metric metric-blue"><div className="metric-top"><span>Status &amp; duration</span></div><div className="metric-value" style={{ fontSize: 18 }}>Completed · {lab.analysis.duration_ms} ms</div></div>
        <div className="metric"><div className="metric-top"><span>Tokens consumed</span></div><div className="metric-value" style={{ fontSize: 18 }}>{tokensText}</div></div>
        <div className="metric"><div className="metric-top"><span>Operator · Source</span></div><div className="metric-value" style={{ fontSize: 16 }}>{lab.experiment?.operator_name ?? 'No active operator'} · {baselineFile}</div></div>
      </div>

      <div className="analysis-banner">
        <div className="analysis-mark"><Activity size={18}/></div>
        <div>
          <div className="section-kicker">{lab.analysis.prompt_version.toUpperCase()} · RETRIES {lab.analysis.retry_count}</div>
          <h2>{lab.analysis.summary}</h2>
          <p>Generated from the submitted source. Findings below are AI hypotheses, not profiler measurements.</p>
        </div>
      </div>

      {/* B & C. Bottleneck detection & optimization recommendations */}
      <section className="panel">
        <div className="panel-heading"><div><div className="section-kicker">BOTTLENECKS &amp; RECOMMENDATIONS</div><h2>Structured findings</h2></div><span className="status status-warn"><i/>{lab.analysis.findings.length} findings</span></div>
        <div className="bottleneck-list">
          {lab.analysis.findings.map((finding, idx) => (
            <div className="bottleneck" key={finding.title}>
              <span className="finding-no">{String(idx + 1).padStart(2, '0')}</span>
              <div className="finding-body">
                <div className="finding-title">
                  <b>Finding {String(idx + 1).padStart(2, '0')} — {finding.title}</b>
                  <span className={`status status-${finding.severity === 'high' ? 'warn' : 'blue'}`}><i/>{finding.severity.toUpperCase()} · {finding.measured ? 'Measured' : 'AI hypothesis · Not a measurement'}</span>
                </div>
                <p><b>Observation / Evidence:</b> {finding.evidence}</p>
                <p><b>Recommendation:</b> {finding.action}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* D & E. Suggested candidate code preview & actions */}
      <section className="panel" style={{ marginTop: 14 }}>
        <div className="panel-heading">
          <div><div className="section-kicker">SUGGESTED CANDIDATE CODE</div><h2>{lab.suggestion ? 'Candidate ready for review' : 'No candidate generated yet'}</h2></div>
          <span className="small-label">HUMAN REVIEW REQUIRED BEFORE EXECUTION</span>
        </div>
        {lab.suggestion ? (
          <pre className="code-editor" style={{ margin: '10px 0 14px', padding: 12, border: '1px solid #e6e6e6' }}>{lab.suggestion.content}</pre>
        ) : (
          <p style={{ margin: '10px 0 14px' }}>Click <b>Generate suggestion</b> to create a proposed candidate from this analysis.</p>
        )}
        <div className="toolbar">
          <button className="button button-primary" disabled={!lab.suggestion} onClick={() => go('Optimization Workspace')}>View optimization &amp; compare with baseline <ArrowRight size={14}/></button>
          <button className="button button-secondary" disabled={lab.busy || !lab.experiment || !canGenerate} title={!canGenerate ? opClass?.reason : undefined} onClick={() => lab.suggest()}>Generate another suggestion</button>
        </div>
      </section>
    </>}
  </>
}

export function LiveOptimization({ lab, go }: { lab: Lab; go: Go }) {
  const baseline = latestBaseline(lab.experiment?.sources ?? [])?.content ?? ''
  const suggestion = lab.suggestion?.content ?? ''

  const diff = useMemo(() => {
    const baseArr = baseline ? baseline.split('\n') : []
    const sugArr = suggestion ? suggestion.split('\n') : []
    const baseSet = new Set(baseArr.map(l => l.trim()))
    const sugSet = new Set(sugArr.map(l => l.trim()))

    const baseDecorated = baseArr.map((line, i) => {
      const trimmed = line.trim()
      const samePos = sugArr[i]?.trim() === trimmed
      const inSug = sugSet.has(trimmed)
      const kind = !suggestion ? 'same' : samePos ? 'same' : !inSug && sugArr[i] !== undefined ? 'modified' : !inSug ? 'removed' : 'same'
      return { line, kind }
    })
    const sugDecorated = sugArr.map((line, i) => {
      const trimmed = line.trim()
      const samePos = baseArr[i]?.trim() === trimmed
      const inBase = baseSet.has(trimmed)
      const kind = !baseline ? 'same' : samePos ? 'same' : !inBase && baseArr[i] !== undefined ? 'modified' : !inBase ? 'added' : 'same'
      return { line, kind }
    })
    const addedCount = sugDecorated.filter(x => x.kind === 'added' || x.kind === 'modified').length
    const removedCount = baseDecorated.filter(x => x.kind === 'removed' || x.kind === 'modified').length
    const identical = Boolean(baseline && suggestion && baseline.trim() === suggestion.trim())
    return { baseDecorated, sugDecorated, addedCount, removedCount, identical }
  }, [baseline, suggestion])

  const isCurrentVersionReviewed = Boolean(lab.suggestion && lab.reviewState.source_id === lab.suggestion.source_id)
  const decision = isCurrentVersionReviewed ? lab.reviewState.decision : 'awaiting'
  const reviewLoading = isCurrentVersionReviewed && lab.reviewState.loading
  const reviewError = isCurrentVersionReviewed ? lab.reviewState.error : null
  const invalidationReason = isCurrentVersionReviewed ? lab.reviewState.invalidationReason : null

  let lifecycleLabel = 'Awaiting review'
  let lifecycleTone: 'blue' | 'good' | 'warn' = 'blue'
  if (lab.run?.verification?.status === 'pass') { lifecycleLabel = 'Verification passed'; lifecycleTone = 'good' }
  else if (lab.run?.verification?.status === 'fail') { lifecycleLabel = 'Verification failed'; lifecycleTone = 'warn' }
  else if (lab.busy) { lifecycleLabel = 'Execution started'; lifecycleTone = 'blue' }
  else if (reviewLoading) { lifecycleLabel = 'Checking review status…'; lifecycleTone = 'blue' }
  else if (decision === 'approved') { lifecycleLabel = 'Approved for execution'; lifecycleTone = 'good' }
  else if (decision === 'rejected') { lifecycleLabel = 'Rejected'; lifecycleTone = 'warn' }
  else if (decision === 'stale') { lifecycleLabel = 'Approval stale — re-review required'; lifecycleTone = 'warn' }
  else if (decision === 'unknown') { lifecycleLabel = 'Review status unavailable'; lifecycleTone = 'warn' }

  const copyText = async (text: string) => {
    try { await navigator.clipboard.writeText(text) } catch { /* ignore */ }
  }

  return <div data-tour="candidate-comparison">
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>OPTIMIZE / REVIEW</div><h1>Optimization review</h1><p>Approval authorizes execution; it does not establish correctness. Changing the candidate requires re-approval.</p></div>
      <div className="heading-actions">
        <span className={`status status-${lifecycleTone}`} style={{ alignSelf: 'center', marginRight: 6 }}><i/>{lifecycleLabel}</span>
        <button className="button button-secondary" disabled={!lab.suggestion || lab.busy || reviewLoading} onClick={() => lab.review('rejected')}>Reject suggestion</button>
        <button className="button button-primary" disabled={!lab.suggestion || lab.busy || reviewLoading} onClick={() => lab.review('approved')}>Approve for a run</button>
        {decision === 'approved' && !reviewLoading && !reviewError && (
          <button className="button button-primary" disabled={lab.busy || !lab.experiment} onClick={() => { void lab.startRun(); go('Execution Monitor') }}><Play size={15}/> Run approved</button>
        )}
      </div>
    </div>

    {lab.error && <section className="panel" role="alert" style={{ marginBottom: 14 }}><p>{lab.error}</p></section>}
    {diff.identical && (
      <section className="panel" role="alert" style={{ marginBottom: 14, borderColor: '#f59e0b', background: '#fffbeb' }}>
        <p style={{ margin: 0 }}><b>Identical code (+0 / −0):</b> The proposed candidate matches the baseline line for line. Generate a new optimization or edit the candidate before running. Also make sure your baseline defines the required operator function (e.g. <code>def sparse_gemm(A, B):</code>) with no interactive <code>input()</code> calls.</p>
      </section>
    )}

    <NucleusBatchPanel lab={lab} />

    {/* D & E. Human approval callout & status */}
    <div className="review-callout">
      <div className="review-check"><CheckCircle2 size={15}/></div>
      <div>
        <b>Candidate review · {lifecycleLabel}</b>
        <span>
          {reviewLoading && 'Checking persisted review status with the backend…'}
          {!reviewLoading && decision === 'approved' && `Approved by ${reviewerName(lab.reviewState.reviewer, lab.userId, lab.displayName)} for version ${lab.suggestion?.source_id.slice(0, 8)}. Ready for backend execution.`}
          {!reviewLoading && decision === 'rejected' && `Rejected by ${reviewerName(lab.reviewState.reviewer, lab.userId, lab.displayName)}. Execution is blocked until a new suggestion is generated and approved.`}
          {!reviewLoading && decision === 'stale' && `${invalidationReason ?? 'Approval invalidated.'} Approve again to authorize execution.`}
          {!reviewLoading && decision === 'unknown' && `Could not verify review status from the backend (${reviewError ?? 'request failed'}). Approval is withheld until confirmed.`}
          {!reviewLoading && decision === 'awaiting' && 'Inspect the line-level diff below and approve or reject before executing on the backend.'}
        </span>
      </div>
      <span className="review-tag">{decision.toUpperCase()}</span>
    </div>

    {/* A & B. Side-by-side code comparison with Green/Red/Yellow line-level diff */}
    <div className="code-compare">
      <section className="code-pane">
        <div className="code-pane-head">
          <span><i className="source-dot"/>Baseline (Original code)</span>
          <div><span className="change-count" style={{ color: '#b91c1c' }}>−{diff.removedCount}</span><button className="icon-button" aria-label="Copy baseline" onClick={() => void copyText(baseline)}><Copy size={14}/></button></div>
        </div>
        <div className="diff-code">
          {baseline ? diff.baseDecorated.map((item, i) => (
            <div className={`diff-line ${item.kind === 'removed' ? 'line-removed' : item.kind === 'modified' ? 'line-modified' : ''}`} key={i}>
              <span>{String(i + 1).padStart(2, '0')}</span>
              <code>{item.line || ' '}</code>
            </div>
          )) : <div className="diff-line"><span>01</span><code>No baseline loaded.</code></div>}
        </div>
      </section>

      <div className="compare-gutter"><span>↔</span></div>

      <section className="code-pane">
        <div className="code-pane-head">
          <span><i className="diff-dot"/>Candidate (Proposed)</span>
          <div><span className="change-count">+{diff.addedCount}</span><button className="icon-button" aria-label="Copy suggestion" onClick={() => void copyText(suggestion)}><Copy size={14}/></button></div>
        </div>
        <div className="diff-code">
          {suggestion ? diff.sugDecorated.map((item, i) => (
            <div className={`diff-line ${item.kind === 'added' ? 'line-added' : item.kind === 'modified' ? 'line-modified' : ''}`} key={i}>
              <span>{String(i + 1).padStart(2, '0')}</span>
              <code>{item.line || ' '}</code>
            </div>
          )) : <div className="diff-line"><span>01</span><code>No Agnes suggestion stored.</code></div>}
        </div>
      </section>
    </div>

    {/* C. Explanation of changes */}
    <div className="optimization-bottom">
      <section className="panel explain-panel">
        <div className="section-kicker">EXPLANATION OF CHANGES</div>
        <h2>Candidate changes</h2>
        <p><b>What changed:</b> {diff.addedCount} line(s) added/modified and {diff.removedCount} line(s) removed/modified compared to the stored baseline.</p>
        <p><b>Analysis:</b> {lab.analysis?.summary ?? 'No analysis stored for this baseline.'}</p>
        <p><b>Verification:</b> Candidate correctness depends on the selected operator and workload.</p>
      </section>
      <section className="panel change-panel">
        <div className="section-kicker">DIFF LEGEND &amp; AUDIT</div>
        <h2>Line-level color key</h2>
        <div className="change-stat"><span className="added-box">+{diff.addedCount}</span><span>Green: added lines · Yellow: modified lines</span></div>
        <div className="change-stat"><span className="removed-box">−{diff.removedCount}</span><span>Red: removed lines from baseline</span></div>
        <div className="change-stat"><span className="unchanged-box">~</span><span>Candidate version: {lab.suggestion?.source_id.slice(0, 12) ?? 'none'}</span></div>
      </section>
    </div>
    <NucleusBatchPanel lab={lab} />
  </div>
}

export function LiveExecution({ lab, go }: { lab: Lab; go: Go }) {
  const status = lab.run?.run.status
  const verificationStatus = lab.run?.verification?.status
  return <>
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>OPTIMIZE / EXECUTION MONITOR</div><h1>Run monitor</h1><p>{lab.busy ? 'Waiting for the backend worker.' : 'The status below is the stored run from the API.'}</p></div>
      <div className="heading-actions">
        {verificationStatus && <button className="button button-secondary" onClick={() => go('Verification Center')}><ShieldCheck size={15}/> View verification</button>}
        {(() => {
          const activeRunId = lab.run?.run.id
          return activeRunId && (status === 'queued' || status === 'running') ? (
            <button className="button button-secondary" disabled={lab.busy} onClick={() => void lab.cancelRun(activeRunId)}><XCircle size={15}/> Cancel run</button>
          ) : null
        })()}
        <button className="button button-primary" disabled={lab.busy || !lab.experiment || runBlockedReason(lab) !== null} title={runBlockedReason(lab) ?? undefined} onClick={() => { void lab.startRun() }}><Play size={15}/> {lab.busy ? 'Running…' : 'Run'}</button>
      </div>
    </div>

    <section className="panel run-overview">
      <div className="run-id">
        <div className="run-symbol"><Cpu size={20}/></div>
        <div>
          <div className="section-kicker">EXPERIMENT</div>
          <h2>{lab.experiment?.name ?? 'No experiment selected'}</h2>
          <span>{lab.experiment?.operator_name ?? '—'} {lab.experiment ? `· ${lab.experiment.rows}×${lab.experiment.cols}×${lab.experiment.inner_dim}` : ''}</span>
        </div>
      </div>
      <div className={`run-status ${status === 'succeeded' ? 'complete' : lab.busy ? 'inprogress' : ''}`}>
        <i/>{status ?? (lab.busy ? 'running' : 'not started')}
      </div>
    </section>

    <section className="panel" style={{ marginTop: 14 }}>
      <div className="section-kicker">RESULT SUMMARY</div>
      <p style={{ marginTop: 8 }}>Run status: <b>{status ?? (lab.busy ? 'running' : 'not started')}</b></p>
      <p>Verification: <b>{verificationStatus ?? 'not run'}</b></p>
      {runBlockedReason(lab) && <p role="alert">{runBlockedReason(lab)}</p>}
      {lab.run?.run.error_message && <p role="alert">{lab.run.run.error_message}</p>}
      {lab.error && <p role="alert">{lab.error}</p>}
    </section>

    {lab.run?.benchmark && (
      <section className="panel" style={{ marginTop: 14 }} aria-label="Benchmark observability">
        <div className="section-kicker">BASELINE &amp; ENVIRONMENT OBSERVABILITY</div>
        {lab.run.benchmark.baseline_metadata ? (
          <>
            <h2 style={{ marginTop: 6 }}>Baseline {lab.run.benchmark.baseline_metadata.source_id?.slice(0, 12) ?? 'identity unavailable'}</h2>
            <p>
              Validity: <b>{lab.run.benchmark.baseline_metadata.validity_status}</b> · selection: {lab.run.benchmark.baseline_metadata.selection_reason || 'unknown'}
            </p>
            <p>
              Comparability: <b>{lab.run.benchmark.baseline_metadata.previous_run_comparability}</b>
              {lab.run.benchmark.baseline_metadata.previous_run_id ? ` · previous run ${lab.run.benchmark.baseline_metadata.previous_run_id.slice(0, 12)}` : ''}
              {' · '}expiry: {lab.run.benchmark.baseline_metadata.expiry_status}
            </p>
            <p className="small-label">
              Source hash: {lab.run.benchmark.baseline_metadata.source_sha256 ?? 'unavailable'} · workload fingerprint: {lab.run.benchmark.baseline_metadata.workload_fingerprint || 'unavailable'}
            </p>
          </>
        ) : <p>Baseline metadata unavailable for this run.</p>}
        {lab.run.benchmark.reliability ? (
          <>
            <h3>Reliability: {lab.run.benchmark.reliability.status}</h3>
            <p>
              Samples baseline/candidate: {lab.run.benchmark.reliability.raw_sample_counts.baseline ?? 'missing'} / {lab.run.benchmark.reliability.raw_sample_counts.candidate ?? 'missing'} · raw retention: {String(lab.run.benchmark.reliability.raw_samples_retained)} · validity: {lab.run.benchmark.reliability.sample_validity_status}
            </p>
            <p>
              Dispersion CV baseline/candidate: {lab.run.benchmark.reliability.baseline_coefficient_of_variation?.toFixed(4) ?? 'unavailable'} / {lab.run.benchmark.reliability.candidate_coefficient_of_variation?.toFixed(4) ?? 'unavailable'} · outliers: {lab.run.benchmark.reliability.baseline_outlier_count ?? 'unknown'} / {lab.run.benchmark.reliability.candidate_outlier_count ?? 'unknown'}
            </p>
            <p className="small-label">Signals: {lab.run.benchmark.reliability.observed_signals.length ? lab.run.benchmark.reliability.observed_signals.join(', ') : 'none reported'}</p>
          </>
        ) : <p>Reliability observations unavailable for this run.</p>}
        {(() => {
          const env = lab.run?.run.execution_environment
          const keys = ['python', 'os', 'machine', 'processor', 'numpy', 'scipy', 'blas', 'timing_method', 'device', 'sandbox']
          const recorded = keys.filter(key => env?.[key] != null && env[key] !== '')
          return <div className="small-label">Environment: {recorded.length ? recorded.map(key => `${key}=${String(env?.[key])}`).join(' · ') : 'not recorded for this run'}</div>
        })()}
      </section>
    )}

    {lab.experimentRuns.length > 0 && (
      <section className="panel" style={{ marginTop: 14 }}>
        <div className="panel-heading"><div><div className="section-kicker">RUN TIMELINE</div><h2>Runs for active experiment</h2></div></div>
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>RUN ID</th><th>STATUS</th><th>CREATED</th><th>ACTION</th></tr></thead>
            <tbody>
              {lab.experimentRuns.map(item => (
                <tr key={item.id}>
                  <td className="mono-value">{item.id.slice(0, 8)}</td>
                  <td><span className={`status status-${statusTone(item.status)}`}><i/>{item.status}</span></td>
                  <td>{new Date(item.created_at).toLocaleString()}</td>
                  <td>
                    {(item.status === 'queued' || item.status === 'running') ? (
                      <button className="button button-secondary" style={{ height: 26, padding: '0 8px' }} disabled={lab.busy} onClick={() => void lab.cancelRun(item.id)}>Cancel</button>
                    ) : (
                      <button className="button button-secondary" style={{ height: 26, padding: '0 8px' }} disabled={lab.busy} onClick={() => void lab.rerun(item.id)}>Rerun</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    )}
  </>
}

export function LiveVerification({ lab, go }: { lab: Lab; go: Go }) {
  const verification = lab.run?.verification
  const passed = verification?.status === 'pass'
  const outputCase = verification?.cases.find(item => item.name === 'Configured input' && Array.isArray(item.candidate_output_preview))
    ?? verification?.cases.find(item => Array.isArray(item.candidate_output_preview))
  const outputPreview = Array.isArray(outputCase?.candidate_output_preview)
    ? outputCase.candidate_output_preview as Array<Array<number | null>>
    : []
  const outputMeta = outputCase?.candidate_output as { shape?: number[]; dtype?: string; nbytes?: number } | undefined
  return <div data-tour="numerical-verification">
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>VALIDATE / VERIFICATION CENTER</div><h1>Verification center</h1><p>Pass requires the numerical comparison against SciPy CSR. A finished process is not enough.</p></div>
      {verification && (
        <div className="heading-actions">
          {(() => {
            const activeRunId = lab.run?.run.id
            return activeRunId ? (
              <button className="button button-secondary" disabled={lab.busy} onClick={() => { void lab.rerun(activeRunId); go('Execution Monitor') }}>
                <RotateCcw size={15}/> Rerun
              </button>
            ) : null
          })()}
          <button className="button button-secondary" onClick={() => go('Benchmark Lab')}><Gauge size={15}/> View benchmarks</button>
        </div>
      )}
    </div>

    {!verification && <section className="panel"><p>No verification result for the current run.</p></section>}

    {verification && <>
      <div className="verify-summary">
        <div className="verify-seal"><ShieldCheck size={27}/><span>{passed ? 'PASSED' : verification.status.toUpperCase()}</span></div>
        <div className="verify-copy">
          <div className="section-kicker">EXECUTION · {String(verification.execution_status ?? lab.run?.run.status ?? '—').toUpperCase()}</div>
          <h2>{passed ? 'Candidate is within tolerance.' : 'Candidate failed numerical verification.'}</h2>
          <p>Max abs error: {verification.max_abs_error ?? '—'} · Max rel error: {verification.max_rel_error ?? '—'} · Mean abs error: {verification.mean_abs_error ?? '—'}</p>
        </div>
        <div className="verify-tolerance"><span>TOLERANCE</span><b>≤ {verification.atol}</b></div>
      </div>

      {outputPreview.length > 0 && <section className="panel" style={{ marginTop: 14 }}>
        <div className="panel-heading">
          <div><div className="section-kicker">CANDIDATE OUTPUT</div><h2>{String(outputCase?.name ?? 'Configured input')}</h2></div>
          <span className="small-label">{outputMeta?.shape?.join(' × ') ?? 'matrix'} · {outputMeta?.dtype ?? 'numeric'} · {outputMeta?.nbytes ?? '—'} bytes</span>
        </div>
        <p>First 8 × 8 values returned by the executed candidate.</p>
        <div className="table-scroll" style={{ marginTop: 10 }}>
          <table className="data-table" style={{ width: 'auto', minWidth: 0 }}>
            <tbody>{outputPreview.map((row, rowIndex) => <tr key={rowIndex}>
              <th scope="row">{rowIndex}</th>
              {row.map((value, colIndex) => <td className="mono-value" key={colIndex}>{value == null ? '—' : Number(value.toPrecision(6))}</td>)}
            </tr>)}</tbody>
          </table>
        </div>
      </section>}

      <section className="panel table-panel verification-table">
        <div className="panel-heading"><div><div className="section-kicker">TEST MATRIX</div><h2>Numerical test cases</h2></div></div>
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>CASE</th><th>ABS ERROR</th><th>REL ERROR</th><th>RESULT</th></tr></thead>
            <tbody>
              {verification.cases.map((item, index) => {
                const vStatus = String(item.verification_status ?? '')
                return (
                  <tr key={index}>
                    <td><span className="experiment-name"><span className="row-marker">{String(index + 1).padStart(2, '0')}</span>{String(item.name ?? `Case ${index + 1}`)}</span></td>
                    <td className="mono-value">{String(item.max_absolute_error ?? '—')}</td>
                    <td className="mono-value">{String(item.max_relative_error ?? '—')}</td>
                    <td><span className={`status status-${statusTone(vStatus)}`}><i/>{vStatus || '—'}</span></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
    </>}
  </div>
}

export function LiveBenchmark({ lab, go }: { lab: Lab; go: Go }) {
  const [tab, setTab] = useState<'Runtime' | 'Memory'>('Runtime')
  const runChoices = useMemo(() => lab.history.filter(item => Boolean(item.run_id)), [lab.history])
  const [leftRunId, setLeftRunId] = useState('')
  const [rightRunId, setRightRunId] = useState('')
  const activeLeft = leftRunId || runChoices[0]?.run_id || ''
  const activeRight = rightRunId || runChoices[1]?.run_id || runChoices[0]?.run_id || ''
  const benchmark = lab.run?.benchmark
  const trustState = deriveMeasurementTrustState({
    runStatus: lab.run?.run.status,
    verificationStatus: lab.run?.verification?.status,
    measurementVerified: benchmark?.measurement_verified,
    measurementStatus: benchmark?.measurement_status,
    measurementTrustState: benchmark?.measurement_trust_state,
    measurementMethod: benchmark?.measurement_method,
    cases: lab.run?.verification?.cases,
  })
  const trustedSpeedup = gateVerifiedSpeedup(benchmark?.speedup, trustState)
  const verified = trustState === 'MEASUREMENT_VERIFIED'

  const baseVal = tab === 'Runtime' ? (benchmark?.baseline_median_seconds ?? 0) : (benchmark?.baseline_peak_tracemalloc_bytes ?? 0)
  const candVal = tab === 'Runtime' ? (benchmark?.candidate_median_seconds ?? 0) : (benchmark?.candidate_peak_tracemalloc_bytes ?? 0)
  const maxVal = Math.max(baseVal, candVal, 1e-12)
  const basePct = Math.max(12, Math.round((baseVal / maxVal) * 100))
  const candPct = Math.max(12, Math.round((candVal / maxVal) * 100))

  return <div data-tour="benchmark-results">
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>VALIDATE / BENCHMARK LAB</div><h1>Performance benchmarks</h1><p>Speedup is shown only when verification passed. Samples are the recorded medians on CPU.</p></div>
      <div className="heading-actions">
        <button className="button button-primary" disabled={!lab.experiment || lab.busy} onClick={() => void lab.runScalingSweep([64, 128, 256, 512])}>
          <Gauge size={15}/> {lab.busy ? 'Running sweep…' : 'Run scaling sweep (64 → 512)'}
        </button>
      </div>
    </div>

    {!benchmark && !lab.scalingSweep && <section className="panel"><p>No benchmark samples for the current run. Run an experiment or trigger a scaling sweep (64 → 512).</p></section>}

    {benchmark && <>
      <div className="benchmark-metrics">
        <div className="bench-metric baseline">
          <span>BASELINE MEDIAN</span>
          <b>{formatSeconds(benchmark.baseline_median_seconds)}</b>
          <i>SCIPY CSR REFERENCE</i>
        </div>
        <div className="bench-arrow"><ArrowRight size={18}/></div>
        <div className="bench-metric optimized">
          <span>CANDIDATE MEDIAN</span>
          <b>{formatSeconds(benchmark.candidate_median_seconds)}</b>
          <i>CANDIDATE RESULT</i>
        </div>
        <div className="bench-speed">
          <span>SPEEDUP · {trustState}</span>
          <b>{verified ? formatSpeed(trustedSpeedup) : '—'}</b>
          <small>{verified ? (benchmark.runtime_improvement_percent != null ? `${benchmark.runtime_improvement_percent.toFixed(2)}% faster` : describeTrustState(trustState)) : describeTrustState(trustState)}</small>
        </div>
      </div>

      <div className="benchmark-grid">
        <section className="panel benchmark-chart">
          <div className="panel-heading">
            <div><div className="section-kicker">MEASURED COMPARISON</div><h2>{tab === 'Runtime' ? 'Median runtime' : 'Peak tracemalloc memory'}</h2></div>
            <div className="segmented">
              {(['Runtime', 'Memory'] as const).map(t => (
                <button key={t} className={tab === t ? 'selected' : ''} onClick={() => setTab(t)}>{t}</button>
              ))}
            </div>
          </div>
          <div className="bench-legend"><span><i className="legend-gray"/>Baseline</span><span><i className="legend-blue"/>Candidate</span></div>
          <div className="bar-chart">
            <div className="bar-group">
              <div className="bars">
                <i style={{ height: `${basePct}%` }} title={tab === 'Runtime' ? formatSeconds(baseVal) : formatBytes(baseVal)}/>
                <i style={{ height: `${candPct}%` }} title={tab === 'Runtime' ? formatSeconds(candVal) : formatBytes(candVal)}/>
              </div>
              <span>{tab === 'Runtime' ? `${formatSeconds(baseVal)} vs ${formatSeconds(candVal)}` : `${formatBytes(baseVal)} vs ${formatBytes(candVal)}`}</span>
            </div>
          </div>
        </section>

        <section className="panel benchmark-insight">
          <div className="section-kicker">MEMORY &amp; SAMPLES</div>
          <h2>Measured resource details</h2>
          <p>Resident set (RSS) baseline: <b>{formatBytes(benchmark.baseline_peak_rss_bytes)}</b>, candidate: <b>{formatBytes(benchmark.candidate_peak_rss_bytes)}</b>.</p>
          <p>tracemalloc baseline: <b>{formatBytes(benchmark.baseline_peak_tracemalloc_bytes)}</b>, candidate: <b>{formatBytes(benchmark.candidate_peak_tracemalloc_bytes)}</b>. RSS and tracemalloc are distinct measurements.</p>
          <p>Memory change: <b>{verified && benchmark.memory_reduction_percent != null ? `${benchmark.memory_reduction_percent.toFixed(2)}%` : '—'}</b></p>
          <p>Candidate samples: {(benchmark.candidate_sample_seconds ?? []).map(value => formatSeconds(value)).join(', ') || 'Withheld or unavailable'}</p>
          <button className="text-link" style={{ marginTop: 12 }} onClick={() => go('Experiment History')}>View experiment history <ArrowRight size={13}/></button>
        </section>
      </div>
    </>}

    {lab.scalingSweep && (() => {
      const points = lab.scalingSweep.points
      const sweepMax = Math.max(
        1e-12,
        ...points.map(p => tab === 'Runtime'
          ? Math.max(p.baseline_median_seconds ?? 0, p.candidate_median_seconds ?? 0)
          : Math.max(p.baseline_peak_tracemalloc_bytes ?? 0, p.candidate_peak_tracemalloc_bytes ?? 0)),
      )
      return (
        <section className="panel" style={{ marginTop: 18 }}>
          <div className="panel-heading">
            <div>
              <div className="section-kicker">MULTI-SIZE SCALING SWEEP</div>
              <h2>{tab === 'Runtime' ? 'Median runtime across matrix sizes (64 → 512)' : 'Peak tracemalloc memory across matrix sizes (64 → 512)'}</h2>
            </div>
            <div className="segmented">
              {(['Runtime', 'Memory'] as const).map(t => (
                <button key={t} className={tab === t ? 'selected' : ''} onClick={() => setTab(t)}>{t}</button>
              ))}
            </div>
          </div>

          <div className="bench-legend"><span><i className="legend-gray"/>Baseline</span><span><i className="legend-blue"/>Candidate</span></div>
          <div className="bar-chart" style={{ marginBottom: 18 }}>
            {points.map(p => {
              const bVal = tab === 'Runtime' ? (p.baseline_median_seconds ?? 0) : (p.baseline_peak_tracemalloc_bytes ?? 0)
              const cVal = tab === 'Runtime' ? (p.candidate_median_seconds ?? 0) : (p.candidate_peak_tracemalloc_bytes ?? 0)
              const bPct = Math.max(8, Math.round((bVal / sweepMax) * 100))
              const cPct = Math.max(8, Math.round((cVal / sweepMax) * 100))
              return (
                <div className="bar-group" key={p.size}>
                  <div className="bars">
                    <i style={{ height: `${bPct}%` }} title={tab === 'Runtime' ? formatSeconds(bVal) : formatBytes(bVal)}/>
                    <i style={{ height: `${cPct}%` }} title={tab === 'Runtime' ? formatSeconds(cVal) : formatBytes(cVal)}/>
                  </div>
                  <span>{p.size}×{p.size}</span>
                </div>
              )
            })}
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>SIZE</th>
                  <th>VERIFICATION</th>
                  <th>MAX ABS ERROR</th>
                  <th>BASELINE MEDIAN</th>
                  <th>CANDIDATE MEDIAN</th>
                  <th>CANDIDATE MEMORY</th>
                  <th>SPEEDUP</th>
                </tr>
              </thead>
              <tbody>
                {points.map(p => (
                  <tr key={p.size}>
                    <td><b>{p.size}×{p.size}</b></td>
                    <td><span className={`status ${p.verification_status === 'pass' ? 'status-pass' : 'status-fail'}`}>{p.verification_status.toUpperCase()}</span></td>
                    <td>{p.max_abs_error == null ? '—' : p.max_abs_error.toExponential(2)}</td>
                    <td>{formatSeconds(p.baseline_median_seconds)}</td>
                    <td>{formatSeconds(p.candidate_median_seconds)}</td>
                    <td>{formatBytes(p.candidate_peak_tracemalloc_bytes)}</td>
                    <td><b>{p.verification_status === 'pass' ? formatSpeed(p.speedup) : 'Withheld'}</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )
    })()}

    <section className="panel" style={{ marginTop: 18 }}>
      <div className="panel-heading">
        <div>
          <div className="section-kicker">SIDE-BY-SIDE COMPARISON</div>
          <h2>Compare any two recorded runs</h2>
        </div>
        <button
          className="button button-secondary"
          disabled={!activeLeft || !activeRight || lab.busy}
          onClick={() => void lab.compareRuns(activeLeft, activeRight)}
        >
          Compare runs
        </button>
      </div>

      {runChoices.length === 0 ? (
        <p>No completed runs available in history yet.</p>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginBottom: 14 }}>
          <label className="field">
            <span>LEFT RUN (BASELINE / A)</span>
            <select value={activeLeft} onChange={e => setLeftRunId(e.target.value)}>
              {runChoices.map(item => (
                <option key={`l-${item.run_id}`} value={item.run_id || ''}>
                  {item.name} · {item.verification_status ?? item.run_status ?? 'recorded'}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>RIGHT RUN (CANDIDATE / B)</span>
            <select value={activeRight} onChange={e => setRightRunId(e.target.value)}>
              {runChoices.map(item => (
                <option key={`r-${item.run_id}`} value={item.run_id || ''}>
                  {item.name} · {item.verification_status ?? item.run_status ?? 'recorded'}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {lab.comparison && (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>SIDE</th>
                <th>RUN ID</th>
                <th>VERIFICATION</th>
                <th>OPTIMIZATION VALID</th>
                <th>CANDIDATE MEDIAN</th>
                <th>MAX ABS ERROR</th>
                <th>SPEEDUP</th>
              </tr>
            </thead>
            <tbody>
              {[
                { label: 'Left (A)', data: lab.comparison.left },
                { label: 'Right (B)', data: lab.comparison.right },
              ].map(({ label, data }) => (
                <tr key={label}>
                  <td><b>{label}</b></td>
                  <td><code>{data.run_id.slice(0, 8)}</code></td>
                  <td>
                    <span className={`status ${data.verification_status === 'pass' ? 'status-pass' : 'status-fail'}`}>
                      {(data.verification_status || data.execution_status).toUpperCase()}
                    </span>
                  </td>
                  <td>{data.successful_optimization ? 'Yes' : 'No'}</td>
                  <td>{formatSeconds(data.candidate_median_seconds)}</td>
                  <td>{data.max_abs_error == null ? '—' : data.max_abs_error.toExponential(2)}</td>
                  <td><b>{data.successful_optimization ? formatSpeed(data.speedup) : 'Withheld'}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  </div>
}

export function LiveHistory({ lab, go }: { lab: Lab; go: Go }) {
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<'All' | 'pass' | 'fail'>('All')

  const filtered = useMemo(() => lab.history.filter(item => {
    const q = search.toLowerCase()
    const matchesSearch = !q || item.name.toLowerCase().includes(q) || item.project_name.toLowerCase().includes(q) || item.operator_name.toLowerCase().includes(q)
    const matchesFilter = filter === 'All' || item.verification_status === filter
    return matchesSearch && matchesFilter
  }), [lab.history, search, filter])

  return <>
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>VALIDATE / RUN ARCHIVE</div><h1>Experiment history</h1><p>Click any experiment row to load its verification and benchmark results.</p></div>
      <div className="heading-actions"><button className="button button-secondary" onClick={() => lab.exportHistory({ q: search.trim() || undefined, status: filter === 'All' ? undefined : filter })}><ArrowDownRight size={15}/> Export history</button></div>
    </div>

    <div className="toolbar history-toolbar">
      <label className="search-field">
        <Search size={15}/>
        <input aria-label="Search experiments" placeholder="Search by experiment, project, or operator…" value={search} onChange={event => setSearch(event.target.value)}/>
      </label>
      <div className="segmented">
        {(['All', 'pass', 'fail'] as const).map(status => (
          <button key={status} className={filter === status ? 'selected' : ''} onClick={() => setFilter(status)}>
            {status === 'All' ? 'All' : status === 'pass' ? 'Passed' : 'Failed'}
          </button>
        ))}
      </div>
    </div>

    <section className="panel history-table">
      <div className="table-scroll">
        <table className="data-table">
          <thead><tr><th>EXPERIMENT</th><th>PROJECT</th><th>OPERATOR</th><th>STATUS</th><th>VERIFICATION</th><th>SPEEDUP</th><th>ACTIONS</th></tr></thead>
          <tbody>
            {filtered.map((item, idx) => (
              <tr key={item.experiment_id} onClick={() => { void lab.selectExperiment(item.experiment_id).then(() => go('Verification Center')) }} tabIndex={0}>
                <td><span className="experiment-name"><span className="row-marker">{String(idx + 1).padStart(2, '0')}</span>{item.name}</span></td>
                <td>{item.project_name}</td>
                <td><code className="operator-code">{item.operator_name}</code></td>
                <td>{item.status}</td>
                <td><span className={`status status-${statusTone(item.verification_status)}`}><i/>{item.verification_status ?? '—'}</span></td>
                <td className="mono-value">{formatSpeed(item.speedup)}</td>
                <td onClick={event => event.stopPropagation()}>
                  <div style={{ display: 'flex', gap: 6 }}>
                    {(() => {
                      const rowRunId = item.run_id
                      return rowRunId ? (
                        <button className="button button-secondary" style={{ height: 28, padding: '0 8px' }} disabled={lab.busy} title="Rerun" aria-label={`Rerun ${item.name}`} onClick={() => { void lab.rerun(rowRunId); go('Execution Monitor') }}>
                          <RotateCcw size={13}/>
                        </button>
                      ) : null
                    })()}
                    <button className="button button-secondary" style={{ height: 28, padding: '0 8px' }} title="Delete experiment" aria-label={`Delete ${item.name}`} onClick={() => void lab.deleteExperiment(item.experiment_id)}>
                      <Trash2 size={13}/>
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {filtered.length === 0 && <div className="empty-state"><Search size={20}/><b>No matching experiments</b><span>Try adjusting your search or verification filter.</span></div>}
    </section>
  </>
}

export function LiveSettings({
  lab,
  onRestartTour,
  tourStatus,
}: {
  lab: Lab
  onRestartTour?: () => void
  tourStatus?: OnboardingTourStatus | null
}) {
  const settings = lab.settings
  const [name, setName] = useState(settings?.display_name ?? '')
  const [timezone, setTimezone] = useState<SettingsTimezone>(settings?.timezone ?? 'UTC')
  const [atol, setAtol] = useState(settings?.default_atol ?? 1e-6)
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  useEffect(() => {
    if (!settings) return
    setName(settings.display_name)
    setTimezone(settings.timezone as SettingsTimezone)
    setAtol(settings.default_atol)
  }, [settings])
  return <>
    <div className="page-heading workspace-heading">
      <div><div className="eyebrow"><span className="eyebrow-pixel"/>SYSTEM / PREFERENCES</div><h1>Settings</h1><p>Signed in as {settings?.email ?? '…'}</p></div>
      <div className="heading-actions">
        <button className="button button-secondary" type="button" onClick={() => lab.logout()}>Sign out</button>
        <button className="button button-primary" disabled={lab.busy} onClick={() => lab.saveSettings({ display_name: name, timezone, default_atol: atol })}><CheckCircle2 size={15}/> Save changes</button>
      </div>
    </div>
    <section className="panel settings-panel">
      <div className="settings-form-grid">
        <div>
          <label className="field-label" htmlFor="set-name">Display name</label>
          <input id="set-name" className="text-field" value={name} onChange={event => setName(event.target.value)}/>
        </div>
        <div>
          <label className="field-label" htmlFor="set-tz">Timezone</label>
          <select id="set-tz" className="form-select" value={timezone} onChange={event => setTimezone(event.target.value as SettingsTimezone)}>
            <option>Asia/Kolkata</option><option>UTC</option><option>America/Los_Angeles</option>
          </select>
        </div>
        <div>
          <label className="field-label" htmlFor="set-atol">Default absolute tolerance</label>
          <input id="set-atol" className="text-field" type="number" step="0.000001" value={atol} onChange={event => setAtol(Number(event.target.value))}/>
        </div>
      </div>
      <p className="field-hint" style={{ marginTop: 14 }}>Agnes credentials stay on the server. This page cannot set or read an API key.</p>
    </section>

    <form
      className="panel settings-panel"
      style={{ marginTop: 16 }}
      onSubmit={event => {
        event.preventDefault()
        if (!currentPassword || newPassword.length < 8 || newPassword !== confirmPassword) return
        void lab.changePassword(currentPassword, newPassword).then(ok => {
          if (ok) {
            setCurrentPassword('')
            setNewPassword('')
            setConfirmPassword('')
          }
        })
      }}
    >
      <div className="section-kicker">ACCOUNT SECURITY</div>
      <h2 style={{ margin: '6px 0 12px' }}>Change password</h2>
      <div className="settings-form-grid">
        <div>
          <label className="field-label" htmlFor="set-cur-pw">Current password</label>
          <input id="set-cur-pw" className="text-field" type="password" value={currentPassword} onChange={event => setCurrentPassword(event.target.value)}/>
        </div>
        <div>
          <label className="field-label" htmlFor="set-new-pw">New password (min 8 chars)</label>
          <input id="set-new-pw" className="text-field" type="password" value={newPassword} onChange={event => setNewPassword(event.target.value)}/>
        </div>
        <div>
          <label className="field-label" htmlFor="set-conf-pw">Confirm new password</label>
          <input id="set-conf-pw" className="text-field" type="password" value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)}/>
        </div>
      </div>
      {newPassword && confirmPassword && newPassword !== confirmPassword && (
        <p role="alert" style={{ marginTop: 8 }}>New passwords do not match.</p>
      )}
      <button
        className="button button-secondary"
        type="submit"
        style={{ marginTop: 12 }}
        disabled={lab.busy || !currentPassword || newPassword.length < 8 || newPassword !== confirmPassword}
      >
        Update password
      </button>
    </form>

    {onRestartTour && (
      <section className="panel settings-panel" style={{ marginTop: 16 }}>
        <div className="section-kicker">ONBOARDING</div>
        <h2 style={{ margin: '6px 0 4px' }}>Product tour</h2>
        <div className="onboarding-settings-row">
          <div className="onboarding-settings-copy">
            <b>
              Status:{' '}
              {tourStatus === 'completed'
                ? 'Completed'
                : tourStatus === 'dismissed'
                  ? 'Skipped'
                  : 'Not completed'}
              {lab.isDemoMode ? ' (Local demo)' : ''}
            </b>
            <span>
              Walk through Operator Workspace, Agnes AI Analysis, Candidate Comparison, Numerical Verification, and Benchmark Results without executing code or modifying approvals.
            </span>
          </div>
          <button
            className="button button-secondary"
            type="button"
            onClick={onRestartTour}
          >
            <RotateCcw size={14} /> Restart product tour
          </button>
        </div>
      </section>
    )}
  </>
}
