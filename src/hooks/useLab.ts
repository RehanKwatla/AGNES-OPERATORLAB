import { useCallback, useEffect, useState } from 'react'
import { ApiError, api, type ActivityItem, type Analysis, type CompareRunsResult, type Experiment, type HistoryItem, type Operator, type Project, type RunResults, type Settings } from '../api/client'

const TOKEN_KEY = 'operatorlab-token'
const EXPERIMENT_KEY = 'operatorlab-experiment'
const DEMO_TOKEN = 'demo-session'

const DEMO_OPERATORS: Operator[] = [
  { id: 'op-sparse-gemm', code: 'sparse-gemm', name: 'Sparse GEMM', category: 'Matrix', summary: 'Sparse matrix multiplication · CSR', tag: 'SPARSE · CSR', symbol: '▤', executable: true },
  { id: 'op-blocked-gemm', code: 'blocked-gemm', name: 'Blocked GEMM', category: 'Matrix', summary: 'Cache-aware dense matrix multiplication', tag: 'MATRIX · O(n³)', symbol: '▦', executable: false },
  { id: 'op-batched-gemm', code: 'batched-gemm', name: 'Batched GEMM', category: 'Matrix', summary: 'Grouped matrix products across batches', tag: 'BATCH · GPU', symbol: '▧', executable: false },
  { id: 'op-tiled-attention', code: 'tiled-attention', name: 'Tiled attention', category: 'Neural', summary: 'Memory-efficient scaled dot product', tag: 'NEURAL · GPU', symbol: '◈', executable: false },
  { id: 'op-flash-attention', code: 'flash-attention', name: 'Flash attention', category: 'Neural', summary: 'Fused attention with tiled memory access', tag: 'NEURAL · FUSED', symbol: '◉', executable: false },
  { id: 'op-layer-normalization', code: 'layer-normalization', name: 'Layer normalization', category: 'Neural', summary: 'Stable normalization across feature axes', tag: 'NEURAL · VECTOR', symbol: '⊙', executable: false },
  { id: 'op-radix-4-fft', code: 'radix-4-fft', name: 'Radix-4 FFT', category: 'Signal', summary: 'Factorized fast Fourier transform', tag: 'SIGNAL · O(n log n)', symbol: '⌁', executable: false },
  { id: 'op-fft-2d', code: 'fft-2d', name: '2D FFT', category: 'Signal', summary: 'Separable transform for image workloads', tag: 'SIGNAL · 2D', symbol: '▦', executable: false },
  { id: 'op-fir-convolution', code: 'fir-convolution', name: 'FIR convolution', category: 'Signal', summary: 'Windowed finite impulse response filter', tag: 'SIGNAL · FIR', symbol: '∿', executable: false },
  { id: 'op-tree-reduction', code: 'tree-reduction', name: 'Tree reduction', category: 'Vector', summary: 'Parallel reduction with stable accumulation', tag: 'VECTOR · SIMD', symbol: '⊞', executable: false },
  { id: 'op-prefix-scan', code: 'prefix-scan', name: 'Prefix scan', category: 'Vector', summary: 'Parallel inclusive and exclusive scan', tag: 'VECTOR · SCAN', symbol: '⇶', executable: false },
  { id: 'op-dot-product', code: 'dot-product', name: 'Dot product', category: 'Vector', summary: 'Fused multiply and accumulate reduction', tag: 'VECTOR · FMA', symbol: '·', executable: false },
  { id: 'op-stencil-3d', code: 'stencil-3d', name: 'Stencil 3D', category: 'Stencil', summary: 'Local neighborhood updates on a grid', tag: 'STENCIL · 3D', symbol: '▧', executable: false },
  { id: 'op-finite-difference', code: 'finite-difference', name: 'Finite difference', category: 'Stencil', summary: 'Grid-based derivatives with fixed spacing', tag: 'STENCIL · PDE', symbol: '▥', executable: false },
  { id: 'op-laplacian-3d', code: 'laplacian-3d', name: 'Laplacian 3D', category: 'Stencil', summary: '3D second derivative over a voxel grid', tag: 'STENCIL · 3D', symbol: '▦', executable: false },
]

const DEMO_BASELINE = `def sparse_gemm(A, B):\n    return A @ B\n`
const DEMO_SUGGESTION = `def sparse_gemm(A, B):\n    # Ensure CSR format before SpGEMM\n    return A.tocsr() @ B.tocsr()\n`

function createDemoState() {
  const project: Project = {
    id: 'demo-proj-1',
    name: 'Linear Algebra Core',
    description: 'Demo project for Sparse GEMM verification and benchmarking.',
    status: 'active',
    experiment_count: 1,
    last_run_at: new Date().toISOString(),
  }
  const experiment: Experiment = {
    id: 'demo-exp-1',
    project_id: project.id,
    operator_id: 'op-sparse-gemm',
    operator_name: 'Sparse GEMM',
    name: 'Sparse CSR multiply (8×8)',
    status: 'completed',
    rows: 8,
    cols: 8,
    inner_dim: 8,
    density: 0.25,
    seed: 11,
    atol: 1e-6,
    sources: [
      { id: 'src-base-1', role: 'baseline', filename: 'baseline.py', content: DEMO_BASELINE, origin: 'builtin', model_name: null, model_metadata: null },
      { id: 'src-sug-1', role: 'suggestion', filename: 'suggestion.py', content: DEMO_SUGGESTION, origin: 'agnes', model_name: 'agnes-2.5-flash', model_metadata: null },
    ],
  }
  const analysis: Analysis = {
    summary: 'Demo preview: baseline delegates directly to SciPy CSR @ operator.',
    findings: [
      { severity: 'info', title: 'Format guard', evidence: 'Inputs are assumed to be CSR matrices.', action: 'Ensure .tocsr() conversion before multiply.', measured: false },
      { severity: 'low', title: 'Small matrix overhead', evidence: '8×8 sparse multiply is dominated by Python dispatch.', action: 'Benchmark larger shapes (e.g. 256×256) to observe cache effects.', measured: false },
    ],
    model: 'demo-preview',
    prompt_version: 'agnes-operatorlab-v1',
    prompt_tokens: 184,
    completion_tokens: 96,
    duration_ms: 420,
    retry_count: 0,
  }
  const run: RunResults = {
    run: { id: 'demo-run-1', status: 'succeeded', error_message: null, execution_environment: { mode: 'demo-preview' } },
    verification: {
      status: 'pass',
      max_abs_error: 0,
      max_rel_error: 0,
      mean_abs_error: 0,
      execution_status: 'succeeded',
      atol: 1e-6,
      cases: [
        { name: 'Seed 11 CSR 8×8', verification_status: 'pass', max_absolute_error: 0, max_relative_error: 0 },
        { name: 'Identity CSR 8×8', verification_status: 'pass', max_absolute_error: 0, max_relative_error: 0 },
      ],
    },
    benchmark: {
      baseline_median_seconds: 0.00042,
      candidate_median_seconds: 0.00038,
      baseline_sample_seconds: [0.00044, 0.00042, 0.00041],
      candidate_sample_seconds: [0.00039, 0.00038, 0.00037],
      speedup: 1.105,
      runtime_improvement_percent: 9.52,
      memory_reduction_percent: 0,
      baseline_peak_rss_bytes: 48 * 1024 * 1024,
      candidate_peak_rss_bytes: 48 * 1024 * 1024,
      baseline_peak_tracemalloc_bytes: 16384,
      candidate_peak_tracemalloc_bytes: 16384,
    },
  }
  const history: HistoryItem[] = [
    {
      experiment_id: experiment.id,
      name: experiment.name,
      project_name: project.name,
      operator_name: 'Sparse GEMM',
      status: 'completed',
      run_id: 'demo-run-1',
      run_status: 'succeeded',
      verification_status: 'pass',
      speedup: 1.105,
      updated_at: new Date().toISOString(),
    },
  ]
  const activity: ActivityItem[] = [
    { id: 'act-1', title: 'Demo verification passed', detail: 'Sparse CSR multiply (8×8) · max abs error 0', created_at: new Date().toISOString() },
  ]
  const settings: Settings = {
    email: 'rehan.khan@atlas-research.dev',
    display_name: 'Rehan Khan (Demo)',
    role: 'Research engineer',
    timezone: 'Asia/Kolkata',
    default_language: 'Python',
    default_objective: 'Minimize execution time',
    default_atol: 1e-6,
    require_verification: true,
    reduced_motion: false,
  }
  return { project, experiment, analysis, run, history, activity, settings }
}

export function useLab(notify: (message: string) => void) {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_KEY))
  const [displayName, setDisplayName] = useState('Signed out')
  const [projects, setProjects] = useState<Project[]>([])
  const [operators, setOperators] = useState<Operator[]>([])
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [activity, setActivity] = useState<ActivityItem[]>([])
  const [settings, setSettings] = useState<Settings | null>(null)
  const [experiment, setExperiment] = useState<Experiment | null>(null)
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [suggestion, setSuggestion] = useState<{ source_id: string; content: string } | null>(null)
  const [reviewState, setReviewState] = useState<{ source_id: string; decision: 'awaiting' | 'approved' | 'rejected'; reviewer: string | null }>({ source_id: '', decision: 'awaiting', reviewer: null })
  const [run, setRun] = useState<RunResults | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [health, setHealth] = useState<'checking' | 'ok' | 'offline'>('checking')

  const refresh = useCallback(async () => {
    if (!token) return
    if (token === DEMO_TOKEN) {
      const demo = createDemoState()
      setProjects([demo.project])
      setOperators(prev => (prev.length > 0 ? prev : DEMO_OPERATORS))
      setHistory(demo.history)
      setActivity(demo.activity)
      setSettings(demo.settings)
      setDisplayName(demo.settings.display_name)
      setExperiment(prev => prev ?? demo.experiment)
      setAnalysis(prev => prev ?? demo.analysis)
      setSuggestion(prev => prev ?? { source_id: 'src-sug-1', content: DEMO_SUGGESTION })
      setRun(prev => prev ?? demo.run)
      return
    }
    const [projectPage, historyPage, activityPage, settingsRow, me] = await Promise.all([
      api.projects(token), api.history(token), api.activity(token), api.settings(token), api.me(token),
    ])
    setProjects(projectPage.items)
    setHistory(historyPage.items)
    setActivity(activityPage.items)
    setSettings(settingsRow)
    setDisplayName(me.display_name)
    const experimentId = sessionStorage.getItem(EXPERIMENT_KEY)
    if (!experimentId) return
    try {
      const restored = await api.experiment(token, experimentId)
      setExperiment(restored)
      const suggestionSource = [...restored.sources].reverse().find(source => source.role === 'suggestion')
      setSuggestion(suggestionSource ? { source_id: suggestionSource.id, content: suggestionSource.content } : null)
      try {
        setAnalysis(await api.storedAnalysis(token, experimentId))
      } catch (cause) {
        if (!(cause instanceof ApiError) || cause.status !== 404) throw cause
        setAnalysis(null)
      }
      const previous = historyPage.items.find(item => item.experiment_id === experimentId && item.run_id)
      if (previous?.run_id) setRun(await api.runResults(token, previous.run_id))
    } catch {
      sessionStorage.removeItem(EXPERIMENT_KEY)
    }
  }, [token])

  useEffect(() => {
    api.operators().then(page => setOperators(page.items)).catch(() => setOperators([]))
    api.health().then(() => setHealth('ok')).catch(() => setHealth('offline'))
  }, [])

  useEffect(() => {
    if (!token) return
    refresh().catch(cause => setError(cause instanceof Error ? cause.message : 'Could not load the workspace.'))
  }, [token, refresh])

  const remember = (accessToken: string, name: string) => {
    sessionStorage.setItem(TOKEN_KEY, accessToken)
    setToken(accessToken)
    setDisplayName(name)
  }

  const guard = async (work: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'Request failed.'
      setError(message)
      notify(message)
    } finally {
      setBusy(false)
    }
  }

  return {
    token, displayName, projects, operators, history, activity, settings, experiment, analysis, suggestion, reviewState, run, busy, error, health,
    demoLogin: () => guard(async () => {
      if (health === 'ok') {
        try {
          const result = await api.login({ email: 'rehan.khan@atlas-research.dev', password: 'operatorlab-local-demo' })
          remember(result.access_token, result.user.display_name)
          notify('Signed in with demo account')
          return
        } catch {
          // Fall back to local demo session if seeded account is unavailable
        }
      }
      remember(DEMO_TOKEN, 'Rehan Khan (Demo)')
      notify('Signed in with local demo session')
    }),
    selectExperiment: (experimentId: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        notify('Loaded demo experiment')
        return
      }
      sessionStorage.setItem(EXPERIMENT_KEY, experimentId)
      const restored = await api.experiment(token, experimentId)
      setExperiment(restored)
      const suggestionSource = [...restored.sources].reverse().find(source => source.role === 'suggestion')
      setSuggestion(suggestionSource ? { source_id: suggestionSource.id, content: suggestionSource.content } : null)
      try {
        setAnalysis(await api.storedAnalysis(token, experimentId))
      } catch (cause) {
        if (!(cause instanceof ApiError) || cause.status !== 404) throw cause
        setAnalysis(null)
      }
      const previous = history.find(item => item.experiment_id === experimentId && item.run_id)
      if (previous?.run_id) setRun(await api.runResults(token, previous.run_id))
      else setRun(null)
    }),
    login: (email: string, password: string) => guard(async () => {
      const result = await api.login({ email, password })
      remember(result.access_token, result.user.display_name)
      notify('Signed in')
    }),
    register: (email: string, password: string, displayNameValue: string) => guard(async () => {
      const result = await api.register({ email, password, display_name: displayNameValue })
      remember(result.access_token, result.user.display_name)
      notify('Account created')
    }),
    logout: () => { sessionStorage.removeItem(TOKEN_KEY); sessionStorage.removeItem(EXPERIMENT_KEY); setToken(null); setProjects([]); setHistory([]); setExperiment(null); setAnalysis(null); setSuggestion(null); setRun(null) },
    createProject: (name: string, description: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        const created: Project = { id: `demo-proj-${Date.now()}`, name, description, status: 'active', experiment_count: 0, last_run_at: null }
        setProjects(prev => [created, ...prev])
        notify('Project created (demo)')
        return
      }
      await api.createProject(token, name, description)
      await refresh()
      notify('Project created')
    }),
    updateProject: (projectId: string, body: { name?: string; description?: string; status?: 'active' | 'archived' }) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        setProjects(prev => prev.map(p => (p.id === projectId ? { ...p, ...body } : p)))
        notify('Project updated (demo)')
        return
      }
      await api.updateProject(token, projectId, body)
      await refresh()
      notify('Project updated')
    }),
    deleteProject: (projectId: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        setProjects(prev => prev.filter(p => p.id !== projectId))
        if (experiment?.project_id === projectId) {
          setExperiment(null)
          setAnalysis(null)
          setSuggestion(null)
          setRun(null)
        }
        notify('Project deleted (demo)')
        return
      }
      await api.deleteProject(token, projectId)
      if (experiment?.project_id === projectId) {
        sessionStorage.removeItem(EXPERIMENT_KEY)
        setExperiment(null)
        setAnalysis(null)
        setSuggestion(null)
        setRun(null)
      }
      await refresh()
      notify('Project deleted')
    }),
    createExperiment: (body: Record<string, unknown>) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        const op = operators.find(item => item.id === body.operator_id)
        const created: Experiment = {
          id: `demo-exp-${Date.now()}`,
          project_id: String(body.project_id ?? 'demo-proj-1'),
          operator_id: String(body.operator_id ?? 'op-sparse-gemm'),
          operator_name: op?.name ?? 'Sparse GEMM',
          name: String(body.name ?? 'Sparse multiply'),
          status: 'draft',
          rows: Number(body.rows ?? 8),
          cols: Number(body.cols ?? 8),
          inner_dim: Number(body.inner_dim ?? 8),
          density: Number(body.density ?? 0.25),
          seed: Number(body.seed ?? 11),
          atol: Number(body.atol ?? 1e-6),
          sources: [{ id: `src-${Date.now()}`, role: 'baseline', filename: 'baseline.py', content: DEMO_BASELINE, origin: 'builtin', model_name: null, model_metadata: null }],
        }
        setExperiment(created)
        setAnalysis(null)
        setSuggestion(null)
        setRun(null)
        notify('Experiment saved (demo)')
        return
      }
      const created = await api.createExperiment(token, body)
      sessionStorage.setItem(EXPERIMENT_KEY, created.id)
      setExperiment(created)
      setAnalysis(null)
      setSuggestion(null)
      setRun(null)
      await refresh()
      notify('Experiment saved')
    }),
    deleteExperiment: (experimentId: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        setHistory(prev => prev.filter(h => h.experiment_id !== experimentId))
        if (experiment?.id === experimentId) {
          setExperiment(null)
          setAnalysis(null)
          setSuggestion(null)
          setRun(null)
        }
        notify('Experiment deleted (demo)')
        return
      }
      await api.deleteExperiment(token, experimentId)
      if (experiment?.id === experimentId) {
        sessionStorage.removeItem(EXPERIMENT_KEY)
        setExperiment(null)
        setAnalysis(null)
        setSuggestion(null)
        setRun(null)
      }
      await refresh()
      notify('Experiment deleted')
    }),
    updateBaselineSource: (filename: string, content: string, origin: 'upload' | 'editor' = 'editor') => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        setExperiment({
          ...experiment,
          sources: [
            ...experiment.sources.filter(s => s.role !== 'baseline'),
            { id: `src-base-${Date.now()}`, role: 'baseline', filename, content, origin, model_name: null, model_metadata: null },
          ],
        })
        notify('Baseline source updated (demo)')
        return
      }
      const updated = await api.updateBaselineSource(token, experiment.id, filename, content, origin)
      setExperiment(updated)
      notify('Baseline source updated')
    }),
    saveCandidate: (content: string) => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        setExperiment({ ...experiment, sources: [...experiment.sources.filter(s => s.role !== 'suggestion'), { id: `src-cand-${Date.now()}`, role: 'suggestion', filename: 'candidate.py', content, origin: 'editor', model_name: null, model_metadata: null }] })
        notify('Candidate saved (demo). It is not verified until you run it.')
        return
      }
      const updated = await api.saveCandidate(token, experiment.id, content)
      setExperiment(updated)
      notify('Candidate saved. It is not verified until you run it.')
    }),
    analyze: () => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        setAnalysis(createDemoState().analysis)
        notify('Analysis stored (demo)')
        return
      }
      setAnalysis(await api.analyze(token, experiment.id))
      notify('Analysis stored')
    }),
    suggest: () => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        setSuggestion({ source_id: `src-sug-${Date.now()}`, content: DEMO_SUGGESTION })
        setReviewState({ source_id: '', decision: 'awaiting', reviewer: null })
        notify('Suggestion stored (demo). Approval is not a correctness result.')
        return
      }
      const nextSuggestion = await api.suggest(token, experiment.id)
      setSuggestion(nextSuggestion)
      setReviewState({ source_id: nextSuggestion.source_id, decision: 'awaiting', reviewer: null })
      await refresh()
      notify('Suggestion stored. Approval is not a correctness result.')
    }),
    review: (decision: 'approved' | 'rejected') => guard(async () => {
      if (!token || !suggestion) return
      if (token === DEMO_TOKEN) {
        setReviewState({ source_id: suggestion.source_id, decision, reviewer: displayName })
        notify(decision === 'approved' ? 'Suggestion approved for a run (demo).' : 'Suggestion rejected (demo)')
        return
      }
      await api.review(token, suggestion.source_id, decision)
      setReviewState({ source_id: suggestion.source_id, decision, reviewer: displayName })
      notify(decision === 'approved' ? 'Suggestion approved for a run. Approval is not a correctness result.' : 'Suggestion rejected')
    }),
    startRun: () => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        const op = (operators.length > 0 ? operators : DEMO_OPERATORS).find(item => item.id === experiment.operator_id)
        if (op && !op.executable) {
          throw new ApiError(422, 'operator_not_executable', `${op.name} is catalog-only. Only Sparse GEMM is executable.`)
        }
        const latestSource = [...experiment.sources].reverse().find(s => s.role === 'suggestion' || s.role === 'baseline')?.content ?? ''
        const fails = latestSource.includes('* 0') || latestSource.includes('zeros')
        const demoRun = createDemoState().run
        const nextRun: RunResults = fails
          ? {
              ...demoRun,
              verification: {
                status: 'fail',
                max_abs_error: 1.42,
                max_rel_error: 1.0,
                mean_abs_error: 0.35,
                execution_status: 'succeeded',
                atol: experiment.atol,
                cases: [{ name: `Seed ${experiment.seed} CSR`, verification_status: 'fail', max_absolute_error: 1.42, max_relative_error: 1.0 }],
              },
              benchmark: demoRun.benchmark ? { ...demoRun.benchmark, speedup: null, runtime_improvement_percent: null } : null,
            }
          : demoRun
        setRun(nextRun)
        setHistory(prev => [{
          experiment_id: experiment.id,
          name: experiment.name,
          project_name: projects.find(p => p.id === experiment.project_id)?.name ?? 'Linear Algebra Core',
          operator_name: experiment.operator_name,
          status: 'completed',
          run_id: `demo-run-${Date.now()}`,
          run_status: 'succeeded',
          verification_status: fails ? 'fail' : 'pass',
          speedup: fails ? null : 1.105,
          updated_at: new Date().toISOString(),
        }, ...prev.filter(item => item.experiment_id !== experiment.id)])
        notify(fails ? 'Verification failed (demo)' : 'Run finished (demo)')
        return
      }
      const created = await api.createRun(token, experiment.id)
      let status = created.status
      for (let attempt = 0; attempt < 90 && status !== 'succeeded' && status !== 'failed'; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 1000))
        status = (await api.runStatus(token, created.id)).status
      }
      setRun(await api.runResults(token, created.id))
      await refresh()
      notify(status === 'failed' ? 'Run failed' : 'Run finished')
    }),
    rerun: (runId: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        const demoRun = createDemoState().run
        setRun(demoRun)
        notify('Rerun finished (demo)')
        return
      }
      const created = await api.rerun(token, runId)
      let status = created.status
      for (let attempt = 0; attempt < 90 && status !== 'succeeded' && status !== 'failed'; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 1000))
        status = (await api.runStatus(token, created.id)).status
      }
      setRun(await api.runResults(token, created.id))
      await refresh()
      notify(status === 'failed' ? 'Rerun failed' : 'Rerun finished')
    }),
    cancelRun: (runId: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        notify('Run cancelled (demo)')
        return
      }
      await api.cancelRun(token, runId)
      await refresh()
      notify('Run cancelled')
    }),
    compareRuns: async (leftRunId: string, rightRunId: string): Promise<CompareRunsResult | null> => {
      if (!token) return null
      if (token === DEMO_TOKEN) {
        const leftItem = history.find(h => h.run_id === leftRunId)
        const rightItem = history.find(h => h.run_id === rightRunId)
        return {
          left: {
            run_id: leftRunId,
            execution_status: leftItem?.run_status ?? 'succeeded',
            verification_status: leftItem?.verification_status ?? 'pass',
            successful_optimization: leftItem?.verification_status === 'pass',
            speedup: leftItem?.speedup ?? null,
            candidate_median_seconds: 0.00038,
            max_abs_error: 0,
          },
          right: {
            run_id: rightRunId,
            execution_status: rightItem?.run_status ?? 'succeeded',
            verification_status: rightItem?.verification_status ?? 'pass',
            successful_optimization: rightItem?.verification_status === 'pass',
            speedup: rightItem?.speedup ?? null,
            candidate_median_seconds: 0.00042,
            max_abs_error: 0,
          },
        }
      }
      return api.compareRuns(token, leftRunId, rightRunId)
    },
    saveSettings: (body: Partial<Settings>) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        setSettings(prev => (prev ? { ...prev, ...body } : prev))
        if (body.display_name) setDisplayName(body.display_name)
        notify('Settings saved (demo)')
        return
      }
      setSettings(await api.saveSettings(token, body))
      notify('Settings saved')
    }),
    exportHistory: () => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        const csv = 'Experiment,Project,Operator,Verification,Speedup\n' + history.map(h => `"${h.name}","${h.project_name}","${h.operator_name}","${h.verification_status ?? ''}","${h.speedup ?? ''}"`).join('\n')
        const blob = new Blob([csv], { type: 'text/csv' })
        const link = document.createElement('a')
        link.href = URL.createObjectURL(blob)
        link.download = 'operatorlab-demo-history.csv'
        link.click()
        URL.revokeObjectURL(link.href)
        return
      }
      const csv = await api.historyCsv(token)
      const blob = new Blob([csv], { type: 'text/csv' })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = 'operatorlab-history.csv'
      link.click()
      URL.revokeObjectURL(link.href)
    }),
  }
}
