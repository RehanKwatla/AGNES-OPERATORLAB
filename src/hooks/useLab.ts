import { currentSuggestion, latestBaseline } from '../source-selection'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api, type ActivityItem, type Analysis, type CandidateBatch, type CandidateDetail, type CompareRunsResponse, type Experiment, type HistoryItem, type Operator, type Project, type RunResults, type RunSummary, type ScalingSweepResponse, type Settings, type UsageSummary } from '../api/client'
import type { OnboardingTourStatus } from '../api/client'
import { DEMO_TOUR_STORAGE_KEY } from '../onboarding/tourConfig'
import { NUCLEUS_DEFAULTS, formatBatchError, getNucleusOperatorSpec, isActiveBatchStatus, isValidBatchResponse } from '../nucleus'
import {
  AUTHORITATIVE_OPERATOR_CATALOG,
  type HydratedReviewState,
  emptyReviewState,
  isGenerationEnabled,
  mapBackendReviewStatus,
  resolveDemoBaselineSource,
} from '../operator-catalog'

const TOKEN_KEY = 'operatorlab-token'
const EXPERIMENT_KEY = 'operatorlab-experiment'
const BATCH_KEY_PREFIX = 'operatorlab-batch-'
const DEMO_TOKEN = 'demo-session'
const DEMO_PROJECTS_KEY = 'operatorlab-demo-projects'

// Experiment responses already include the baseline's stored analysis.
function analysisFromExperiment(experiment: Experiment): Analysis | null {
  const baseline = [...experiment.sources].reverse().find(source => source.role === 'baseline')
  const value = baseline?.model_metadata?.analysis
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  const analysis = value as Partial<Analysis>
  return typeof analysis.summary === 'string' && Array.isArray(analysis.findings)
    && typeof analysis.prompt_version === 'string' && typeof analysis.model === 'string'
    ? analysis as Analysis : null
}

function readDemoProjects(): Project[] {
  try {
    const stored: unknown = JSON.parse(sessionStorage.getItem(DEMO_PROJECTS_KEY) ?? 'null')
    if (Array.isArray(stored) && stored.every(project =>
      project && typeof project.id === 'string' && typeof project.name === 'string' &&
      typeof project.description === 'string' && typeof project.status === 'string'
    )) return stored as Project[]
  } catch {
    // An invalid local demo cache can be replaced with the seed project.
  }
  return [createDemoState().project]
}

function saveDemoProjects(projects: Project[]): Project[] {
  sessionStorage.setItem(DEMO_PROJECTS_KEY, JSON.stringify(projects))
  return projects
}

const DEMO_OPERATORS: Operator[] = AUTHORITATIVE_OPERATOR_CATALOG

const DEMO_BASELINE = `def sparse_gemm(A, B):\n    return A @ B\n`
const DEMO_SUGGESTION = `def sparse_gemm(A, B):\n    # Ensure CSR format before SpGEMM\n    return A.tocsr() @ B.tocsr()\n`

function createDemoState() {
  const project: Project = {
    id: 'demo-proj-1',
    name: 'Linear Algebra Core',
    description: 'Demo project for Sparse GEMM verification and benchmarking.',
    status: 'active',
    experiment_count: 0,
    last_run_at: null,
  }
  const experiment: Experiment = {
    id: 'demo-exp-1',
    project_id: project.id,
    operator_id: 'op-sparse-gemm',
    operator_name: 'Sparse GEMM',
    name: 'Sparse CSR multiply (8×8)',
    status: 'draft',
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
  const history: HistoryItem[] = []
  const activity: ActivityItem[] = []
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
  return { project, experiment, analysis, history, activity, settings }
}

export function useLab(notify: (message: string) => void) {
  const [token, setToken] = useState<string | null>(() => {
    const stored = sessionStorage.getItem(TOKEN_KEY)
    if (stored === DEMO_TOKEN) {
      sessionStorage.removeItem(TOKEN_KEY)
      sessionStorage.removeItem(EXPERIMENT_KEY)
      return null
    }
    return stored
  })
  const [displayName, setDisplayName] = useState('Signed out')
  const [userId, setUserId] = useState<string | null>(null)
  const [settingsLoaded, setSettingsLoaded] = useState(false)
  const [justRegistered, setJustRegistered] = useState(false)
  const [projects, setProjects] = useState<Project[]>([])
  const [operators, setOperators] = useState<Operator[]>([])
  const [operatorsLoading, setOperatorsLoading] = useState(true)
  const [operatorsError, setOperatorsError] = useState<string | null>(null)
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [activity, setActivity] = useState<ActivityItem[]>([])
  const [settings, setSettings] = useState<Settings | null>(null)
  const [experiment, setExperiment] = useState<Experiment | null>(null)
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [suggestion, setSuggestion] = useState<{ source_id: string; content: string } | null>(null)
  const [reviewState, setReviewState] = useState<HydratedReviewState>(() => emptyReviewState())
  const [candidateBatch, setCandidateBatch] = useState<CandidateBatch | null>(null)
  const [batchIntelligence, setBatchIntelligence] = useState<Record<string, unknown> | null>(null)
  const [selectedCandidate, setSelectedCandidate] = useState<CandidateDetail | null>(null)
  const [batchBusy, setBatchBusy] = useState(false)
  const [batchError, setBatchError] = useState<string | null>(null)
  const batchSeqRef = useRef(0)
  const selectSeqRef = useRef(0)
  const reviewSeqRef = useRef(0)
  const batchAbortRef = useRef<AbortController | null>(null)
  const [run, setRun] = useState<RunResults | null>(null)
  const [scalingSweep, setScalingSweep] = useState<ScalingSweepResponse | null>(null)
  const [comparison, setComparison] = useState<CompareRunsResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [health, setHealth] = useState<'checking' | 'ok' | 'offline'>('checking')
  const [agnesConfigured, setAgnesConfigured] = useState<boolean | null>(null)
  const [usage, setUsage] = useState<UsageSummary | null>(null)
  const [usageWindow, setUsageWindow] = useState<'7d' | '30d' | '90d'>('7d')
  const [experimentRuns, setExperimentRuns] = useState<RunSummary[]>([])

  const refresh = useCallback(async () => {
    if (!token) return
    if (token === DEMO_TOKEN) {
      const demo = createDemoState()
      setProjects(readDemoProjects())
      setOperators(prev => (prev.length > 0 ? prev : DEMO_OPERATORS))
      setHistory(demo.history)
      setActivity(demo.activity)
      setSettings(demo.settings)
      setUserId(null)
      setSettingsLoaded(true)
      setDisplayName(demo.settings.display_name)
      setExperiment(prev => prev ?? demo.experiment)
      setAnalysis(prev => prev ?? demo.analysis)
      setSuggestion(prev => prev ?? { source_id: 'src-sug-1', content: DEMO_SUGGESTION })
        setRun(null)
      return
    }
    const [projectPage, historyPage, activityPage, settingsRow, me, usageData] = await Promise.all([
      api.projects(token), api.history(token), api.activity(token), api.settings(token), api.me(token), api.usage(token, usageWindow),
    ])
    setProjects(projectPage.items)
    setHistory(historyPage.items)
    setActivity(activityPage.items)
    setSettings(settingsRow)
    setUserId(me.id ?? settingsRow.user_id ?? null)
    setSettingsLoaded(true)
    setDisplayName(me.display_name)
    setUsage(usageData)
    const experimentId = sessionStorage.getItem(EXPERIMENT_KEY)
    if (!experimentId) {
      setExperimentRuns([])
      return
    }
    try {
      const [restored, runsPage] = await Promise.all([
        api.experiment(token, experimentId),
        api.experimentRuns(token, experimentId),
      ])
      setExperiment(restored)
      setExperimentRuns(runsPage.items)
      const suggestionSource = currentSuggestion(restored.sources)
      setSuggestion(suggestionSource ? { source_id: suggestionSource.id, content: suggestionSource.content } : null)
      setAnalysis(analysisFromExperiment(restored))
      const previous = historyPage.items.find(item => item.experiment_id === experimentId && item.run_id)
      if (previous?.run_id) setRun(await api.runResults(token, previous.run_id))
    } catch {
      sessionStorage.removeItem(EXPERIMENT_KEY)
    }
  }, [token, usageWindow])

  useEffect(() => {
    let active = true
    setOperatorsLoading(true)
    setOperatorsError(null)
    api.operators()
      .then(page => {
        if (!active) return
        setOperators(page.items)
        setOperatorsError(null)
      })
      .catch(cause => {
        if (!active) return
        // DEF-P2-007: preserve demo fallback catalogue if the offline API request resolves after demo refresh().
        setOperators(prev => (sessionStorage.getItem(TOKEN_KEY) === DEMO_TOKEN && prev.length > 0 ? prev : []))
        setOperatorsError(cause instanceof Error ? cause.message : 'Could not load the backend operator catalogue.')
      })
      .finally(() => {
        if (active) setOperatorsLoading(false)
      })
    api.health().then(res => {
      if (!active) return
      setHealth('ok')
      setAgnesConfigured(typeof res.agnes_configured === 'boolean' ? res.agnes_configured : null)
    }).catch(() => {
      if (active) setHealth('offline')
    })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!token) return
    refresh().catch(cause => {
      if (cause instanceof ApiError && cause.status === 401) {
        sessionStorage.removeItem(TOKEN_KEY)
        sessionStorage.removeItem(EXPERIMENT_KEY)
        setToken(null)
        setUserId(null)
        setSettingsLoaded(false)
        setJustRegistered(false)
        setProjects([])
        setHistory([])
        setActivity([])
        setSettings(null)
        setExperiment(null)
        setAnalysis(null)
        setSuggestion(null)
        setReviewState(emptyReviewState())
        setRun(null)
        setError('Your session expired. Sign in again to continue.')
        return
      }
      setError(cause instanceof Error ? cause.message : 'Could not load the workspace.')
    })
  }, [token, refresh])

  const remember = (accessToken: string, name: string, id?: string) => {
    sessionStorage.setItem(TOKEN_KEY, accessToken)
    setSettingsLoaded(false)
    setUserId(id ?? null)
    setToken(accessToken)
    setDisplayName(name)
  }

  const guard = async (work: () => Promise<void>): Promise<boolean> => {
    setBusy(true)
    setError('')
    try {
      await work()
      return true
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'Request failed.'
      setError(message)
      notify(message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const pollCandidateBatch = useCallback(async (authToken: string, batchId: string, seq: number) => {
    for (let attempt = 0; attempt < 90; attempt += 1) {
      const next = await api.candidateBatch(authToken, batchId)
      if (batchSeqRef.current !== seq) return
      if (!isValidBatchResponse(next)) {
        setBatchError('Received an unexpected batch response from the backend.')
        return
      }
      setCandidateBatch(next)
      if (!isActiveBatchStatus(next.status)) {
        try {
          const intel = await api.candidateBatchIntelligence(authToken, batchId)
          if (batchSeqRef.current === seq) setBatchIntelligence(intel)
        } catch {
          // Intelligence enrichment is optional; do not fail batch rendering if unavailable.
        }
        return
      }
      await new Promise(resolve => window.setTimeout(resolve, 1500))
      if (batchSeqRef.current !== seq) return
    }
    setBatchError('Batch polling timed out while waiting for the backend worker. Click Refresh status to check again.')
  }, [])

  const runExperiment = async (accessToken: string, experimentId: string) => {
    const created = await api.createRun(accessToken, experimentId)
    let status = created.status
    for (let attempt = 0; attempt < 90 && (status === 'queued' || status === 'running'); attempt += 1) {
      await new Promise(resolve => window.setTimeout(resolve, 1000))
      status = (await api.runStatus(accessToken, created.id)).status
    }
    setRun(await api.runResults(accessToken, created.id))
    await refresh().catch(() => {})
    notify(status === 'failed' ? 'Run failed. See Execution Monitor for details.' : status === 'succeeded' ? 'Run finished' : 'Run is still in progress')
  }

  // W-02: hydrate human approval state from backend whenever active suggestion changes (survives page reload).
  useEffect(() => {
    const sourceId = suggestion?.source_id ?? ''
    if (!token || token === DEMO_TOKEN || !sourceId) {
      reviewSeqRef.current += 1
      setReviewState(emptyReviewState(sourceId, false))
      return
    }
    const seq = ++reviewSeqRef.current
    // Clear any stale decision immediately so a delayed response cannot display a previous candidate's approval.
    setReviewState(emptyReviewState(sourceId, true))
    void api.reviewStatus(token, sourceId)
      .then(status => {
        if (reviewSeqRef.current !== seq) return
        setReviewState(mapBackendReviewStatus(status))
      })
      .catch(err => {
        if (reviewSeqRef.current !== seq) return
        setReviewState({
          source_id: sourceId,
          decision: 'unknown',
          reviewer: null,
          invalidationReason: null,
          loading: false,
          error: err instanceof Error ? err.message : 'Could not verify review status from the backend.',
        })
      })
  }, [token, suggestion?.source_id])

  // Restore last Nucleus Sampling batch for the active experiment across page refreshes (MSG-003).
  const activeExperimentId = experiment?.id ?? null
  useEffect(() => {
    batchAbortRef.current?.abort()
    batchAbortRef.current = new AbortController()
    selectSeqRef.current += 1
    if (!token || token === DEMO_TOKEN || !activeExperimentId) {
      setCandidateBatch(null)
      setBatchIntelligence(null)
      setSelectedCandidate(null)
      setBatchError(null)
      return
    }
    const savedBatchId = sessionStorage.getItem(`${BATCH_KEY_PREFIX}${activeExperimentId}`)
    if (!savedBatchId) {
      setCandidateBatch(null)
      setBatchIntelligence(null)
      setSelectedCandidate(null)
      return
    }
    const seq = ++batchSeqRef.current
    setBatchBusy(true)
    setBatchError(null)
    void pollCandidateBatch(token, savedBatchId, seq)
      .catch(err => {
        if (batchSeqRef.current === seq) setBatchError(formatBatchError(err))
      })
      .finally(() => {
        if (batchSeqRef.current === seq) setBatchBusy(false)
      })
    return () => {
      batchSeqRef.current += 1
      batchAbortRef.current?.abort()
    }
  }, [token, activeExperimentId, pollCandidateBatch])

  return {
    token, userId, isDemoMode: token === DEMO_TOKEN, settingsLoaded, justRegistered,
    consumeJustRegistered: useCallback(() => setJustRegistered(false), []),
    displayName, projects, operators, operatorsLoading, operatorsError, history, activity, settings, experiment, analysis, suggestion, reviewState, run, scalingSweep, comparison, busy, error, health, agnesConfigured, usage, usageWindow, experimentRuns,
    candidateBatch, batchIntelligence, selectedCandidate, batchBusy, batchError,
    loadUsage: (window: '7d' | '30d' | '90d') => guard(async () => {
      setUsageWindow(window)
      if (!token || token === DEMO_TOKEN) return
      setUsage(await api.usage(token, window))
    }),
    demoLogin: () => guard(async () => {
      const result = await api.login({ email: 'rehan.khan@atlas-research.dev', password: 'operatorlab-local-demo' })
      setJustRegistered(false)
      remember(result.access_token, result.user.display_name, result.user.id)
      notify('Signed in with demo account')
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
      const suggestionSource = currentSuggestion(restored.sources)
      setSuggestion(suggestionSource ? { source_id: suggestionSource.id, content: suggestionSource.content } : null)
      setAnalysis(analysisFromExperiment(restored))
      const previous = history.find(item => item.experiment_id === experimentId && item.run_id)
      if (previous?.run_id) setRun(await api.runResults(token, previous.run_id))
      else setRun(null)
      setScalingSweep(null)
    }),
    runScalingSweep: (sizes: number[] = [64, 128, 256, 512]) => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        notify('Connect the live backend API to run a multi-size subprocess scaling sweep.')
        return
      }
      const sweep = await api.runScalingSweep(token, experiment.id, sizes)
      setScalingSweep(sweep)
      notify(`Completed scaling sweep (${sizes.join(', ')})`)
    }),
    compareRuns: (leftRunId: string, rightRunId: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        notify('Connect the live backend API to compare persisted runs.')
        return
      }
      const res = await api.compareRuns(token, leftRunId, rightRunId)
      setComparison(res)
      notify('Loaded side-by-side run comparison')
    }),
    login: (email: string, password: string) => guard(async () => {
      const result = await api.login({ email, password })
      setJustRegistered(false)
      remember(result.access_token, result.user.display_name, result.user.id)
      notify('Signed in')
    }),
    register: (email: string, password: string, displayNameValue: string) => guard(async () => {
      const result = await api.register({ email, password, display_name: displayNameValue })
      setJustRegistered(true)
      remember(result.access_token, result.user.display_name, result.user.id)
      notify('Account created')
    }),
    logout: () => { sessionStorage.removeItem(TOKEN_KEY); sessionStorage.removeItem(EXPERIMENT_KEY); sessionStorage.removeItem(DEMO_PROJECTS_KEY); setToken(null); setProjects([]); setHistory([]); setActivity([]); setExperiment(null); setAnalysis(null); setSuggestion(null); setReviewState(emptyReviewState()); setRun(null) },
    createProject: (name: string, description: string) => guard(async () => {
      if (!token) throw new Error('Sign in to create a project.')
      if (token === DEMO_TOKEN) {
        const created: Project = { id: `demo-proj-${Date.now()}`, name, description, status: 'active', experiment_count: 0, last_run_at: null }
        setProjects(prev => saveDemoProjects([created, ...prev]))
        notify('Project created (demo)')
        return
      }
      const created = await api.createProject(token, name, description)
      setProjects(prev => [created, ...prev.filter(project => project.id !== created.id)])
      notify('Project created')
      // Activity is independent of project creation. A failed refresh must not
      // make a committed project appear to have failed.
      void api.activity(token).then(page => setActivity(page.items)).catch(() => {})
    }),
    updateProject: (projectId: string, body: { name?: string; description?: string; status?: 'active' | 'archived' }) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        setProjects(prev => saveDemoProjects(prev.map(p => (p.id === projectId ? { ...p, ...body } : p))))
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
        setProjects(prev => saveDemoProjects(prev.filter(p => p.id !== projectId)))
        if (experiment?.project_id === projectId) {
          setExperiment(null)
          setAnalysis(null)
          setSuggestion(null)
          setRun(null)
        }
        notify('Project deleted (demo)')
        return
      }
      let snapshot: Project[] = []
      setProjects(prev => {
        snapshot = prev
        return prev.filter(project => project.id !== projectId)
      })
      try {
        await api.deleteProject(token, projectId)
      } catch (err) {
        setProjects(snapshot)
        throw err
      }
      if (experiment?.project_id === projectId) {
        sessionStorage.removeItem(EXPERIMENT_KEY)
        setExperiment(null)
        setAnalysis(null)
        setSuggestion(null)
        setRun(null)
      }
      notify('Project deleted')
      void refresh().catch(() => {})
    }),
    createExperiment: (body: Record<string, unknown>) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        const op = operators.find(item => item.id === body.operator_id)
        const baselineSeed = resolveDemoBaselineSource(op?.code, body.source)
        const created: Experiment = {
          id: `demo-exp-${Date.now()}`,
          project_id: String(body.project_id ?? 'demo-proj-1'),
          operator_id: String(body.operator_id ?? 'op-sparse-gemm'),
          operator_name: op?.name ?? 'Sparse GEMM',
          name: String(body.name ?? op?.name ?? 'Experiment'),
          status: 'draft',
          rows: Number(body.rows ?? 8),
          cols: Number(body.cols ?? 8),
          inner_dim: Number(body.inner_dim ?? 8),
          density: Number(body.density ?? 0.25),
          seed: Number(body.seed ?? 11),
          atol: Number(body.atol ?? 1e-6),
          sources: [{ id: `src-${Date.now()}`, role: 'baseline', filename: baselineSeed.filename, content: baselineSeed.content, origin: baselineSeed.origin, model_name: null, model_metadata: null }],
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
      await refresh().catch(() => {})
      notify('Experiment saved')
    }),
    createExperimentAndRun: (body: Record<string, unknown>) => guard(async () => {
      if (!token || token === DEMO_TOKEN) throw new Error('Sign in to the live workspace to run an experiment.')
      const created = await api.createExperiment(token, body)
      sessionStorage.setItem(EXPERIMENT_KEY, created.id)
      setExperiment(created)
      setAnalysis(null)
      setSuggestion(null)
      setRun(null)
      await runExperiment(token, created.id)
    }),
    updateExperiment: (body: Record<string, unknown>) => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        setExperiment({ ...experiment, ...body } as Experiment)
        notify('Experiment updated (demo)')
        return
      }
      const updated = await api.updateExperiment(token, experiment.id, body)
      setExperiment(updated)
      await refresh()
      notify('Experiment updated')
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
      let snapshot: HistoryItem[] = []
      setHistory(prev => {
        snapshot = prev
        return prev.filter(item => item.experiment_id !== experimentId)
      })
      try {
        await api.deleteExperiment(token, experimentId)
      } catch (err) {
        setHistory(snapshot)
        throw err
      }
      if (experiment?.id === experimentId) {
        sessionStorage.removeItem(EXPERIMENT_KEY)
        setExperiment(null)
        setAnalysis(null)
        setSuggestion(null)
        setRun(null)
      }
      notify('Experiment deleted')
      void refresh().catch(() => {})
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
      setAnalysis(null)
      setSuggestion(null)
      setReviewState(emptyReviewState())
      setRun(null)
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
      const saved = currentSuggestion(updated.sources)
      setSuggestion(saved ? { source_id: saved.id, content: saved.content } : null)
      setReviewState(emptyReviewState(saved?.id ?? '', Boolean(saved?.id)))
      setRun(null)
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
      const activeOp = (operators.length > 0 ? operators : DEMO_OPERATORS).find(item => item.id === experiment.operator_id)
      if (!activeOp || !isGenerationEnabled(activeOp)) {
        const reason = activeOp?.generation_disabled_reason ?? 'This operator is not enabled for AI candidate generation.'
        throw new ApiError(422, 'unsupported_operator', reason)
      }
      if (token === DEMO_TOKEN) {
        throw new Error('Sign in to the live backend API to generate AI suggestions for the selected operator.')
      }
      const nextSuggestion = await api.suggest(token, experiment.id)
      setSuggestion(nextSuggestion)
      setReviewState(emptyReviewState(nextSuggestion.source_id, true))
      await refresh()
      notify('Suggestion stored. Approval is not a correctness result.')
    }),
    generateCandidateBatch: async (instructions = '') => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        setBatchError('Sign in to the live backend API to run Nucleus Sampling batch generation.')
        return
      }
      const op = operators.find(item => item.id === experiment.operator_id)
      const spec = getNucleusOperatorSpec(op?.code)
      if (!spec) {
        setBatchError(`Operator "${op?.name ?? 'unknown'}" is not enabled for Nucleus Sampling batch generation.`)
        return
      }
      const baseline = latestBaseline(experiment.sources)?.content?.trim() ?? ''
      if (!baseline) {
        setBatchError('Add a baseline kernel source before generating optimization candidates.')
        return
      }
      const seq = ++batchSeqRef.current
      setBatchBusy(true)
      setBatchError(null)
      setSelectedCandidate(null)
      try {
        const started = await api.generateCandidates(token, experiment.id, {
          source_code: baseline,
          function_name: spec.entryPoint,
          language: 'Python',
          instructions,
          ...NUCLEUS_DEFAULTS,
        })
        if (batchSeqRef.current !== seq) return
        if (!isValidBatchResponse(started)) {
          setBatchError('Received an unexpected response when starting Nucleus Sampling.')
          return
        }
        sessionStorage.setItem(`${BATCH_KEY_PREFIX}${experiment.id}`, started.batch_id)
        setCandidateBatch(started)
        if (isActiveBatchStatus(started.status)) {
          await pollCandidateBatch(token, started.batch_id, seq)
        }
        notify('Nucleus Sampling batch updated.')
      } catch (err) {
        if (batchSeqRef.current === seq) setBatchError(formatBatchError(err))
      } finally {
        if (batchSeqRef.current === seq) setBatchBusy(false)
      }
    },
    refreshCandidateBatch: async () => {
      if (!token || token === DEMO_TOKEN || !candidateBatch) return
      const seq = ++batchSeqRef.current
      setBatchBusy(true)
      setBatchError(null)
      try {
        await pollCandidateBatch(token, candidateBatch.batch_id, seq)
      } catch (err) {
        if (batchSeqRef.current === seq) setBatchError(formatBatchError(err))
      } finally {
        if (batchSeqRef.current === seq) setBatchBusy(false)
      }
    },
    selectCandidate: async (candidateId: string) => {
      if (!token || token === DEMO_TOKEN) return
      const seq = ++selectSeqRef.current
      setBatchError(null)
      try {
        const detail = await api.candidateDetail(token, candidateId)
        if (selectSeqRef.current !== seq) return
        setSelectedCandidate(detail)
      } catch (err) {
        if (selectSeqRef.current === seq) setBatchError(formatBatchError(err))
      }
    },
    useCandidateForReview: async (sourceCode: string) => {
      if (!token || !experiment || !sourceCode.trim()) return
      const updated = await api.saveCandidate(token, experiment.id, sourceCode)
      setExperiment(updated)
      const saved = currentSuggestion(updated.sources)
      setSuggestion(saved ? { source_id: saved.id, content: saved.content } : null)
      setReviewState(emptyReviewState(saved?.id ?? '', Boolean(saved?.id)))
      setRun(null)
      notify('Candidate loaded for human review. It is not verified until you run it.')
    },
    review: (decision: 'approved' | 'rejected') => guard(async () => {
      if (!token || !suggestion) return
      if (token === DEMO_TOKEN) {
        setReviewState({ source_id: suggestion.source_id, decision, reviewer: displayName, invalidationReason: null, loading: false, error: null })
        notify(decision === 'approved' ? 'Suggestion approved for a run (demo).' : 'Suggestion rejected (demo)')
        return
      }
      const seq = ++reviewSeqRef.current
      await api.review(token, suggestion.source_id, decision)
      // W-02: re-hydrate from backend persistence rather than trusting optimistic client state.
      const verified = await api.reviewStatus(token, suggestion.source_id)
      if (reviewSeqRef.current !== seq) return
      setReviewState(mapBackendReviewStatus(verified))
      notify(
        verified.decision === 'approved' && verified.approval_valid
          ? 'Suggestion approved for a run. Approval is not a correctness result.'
          : verified.decision === 'rejected'
            ? 'Suggestion rejected'
            : 'Review state updated from backend.',
      )
    }),
    startRun: () => guard(async () => {
      if (!token || !experiment) return
      if (token === DEMO_TOKEN) {
        const op = (operators.length > 0 ? operators : DEMO_OPERATORS).find(item => item.id === experiment.operator_id)
        if (op && !op.executable) {
          const execNames = (operators.length > 0 ? operators : DEMO_OPERATORS).filter(item => item.executable).map(item => item.name).join(', ')
          throw new ApiError(422, 'operator_not_executable', `${op.name} is catalog-only. Executable operators: ${execNames}.`)
        }
        throw new Error('This local demo session cannot execute Python source. Sign in to the backend demo account to run the candidate in the sandbox.')
      }
      await runExperiment(token, experiment.id)
    }),
    rerun: (runId: string) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        notify('Connect the live backend API to rerun persisted runs.')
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
    saveSettings: (body: Partial<Settings>) => guard(async () => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        setSettings(prev => (prev ? { ...prev, ...body } : prev))
        if (body.display_name) setDisplayName(body.display_name)
        notify('Settings saved (demo)')
        return
      }
      const saved = await api.saveSettings(token, body)
      setSettings(saved)
      if (saved.display_name) setDisplayName(saved.display_name)
      notify('Settings saved')
    }),
    saveOnboardingStatus: async (status: OnboardingTourStatus) => {
      if (!token) return
      if (token === DEMO_TOKEN) {
        try {
          window.localStorage.setItem(DEMO_TOUR_STORAGE_KEY, status)
        } catch {
          // Storage unavailable
        }
        setSettings(prev => (prev ? { ...prev, onboarding_tour_status: status } : prev))
        return
      }
      setSettings(prev => (prev ? { ...prev, onboarding_tour_status: status } : prev))
      try {
        const updated = await api.saveSettings(token, { onboarding_tour_status: status })
        setSettings(updated)
      } catch {
        // Older backends without onboarding_tour_status remain compatible via
        // the per-user localStorage cache maintained by useOnboardingTour.
      }
    },
    changePassword: (currentPassword: string, newPassword: string) => guard(async () => {
      if (!token || token === DEMO_TOKEN) return
      await api.changePassword(token, currentPassword, newPassword)
      notify('Password updated')
    }),
    exportHistory: (params?: { q?: string; status?: string }) => guard(async () => {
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
      const csv = await api.historyCsv(token, params)
      const blob = new Blob([csv], { type: 'text/csv' })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = 'operatorlab-history.csv'
      link.click()
      URL.revokeObjectURL(link.href)
    }),
  }
}
