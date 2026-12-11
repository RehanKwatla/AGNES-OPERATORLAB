import { useCallback, useEffect, useState } from 'react'
import { ApiError, api, type ActivityItem, type Analysis, type Experiment, type HistoryItem, type Operator, type Project, type RunResults, type Settings } from '../api/client'

const TOKEN_KEY = 'operatorlab-token'
const EXPERIMENT_KEY = 'operatorlab-experiment'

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
  const [run, setRun] = useState<RunResults | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [health, setHealth] = useState<'checking' | 'ok' | 'offline'>('checking')

  const refresh = useCallback(async () => {
    if (!token) return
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
    token, displayName, projects, operators, history, activity, settings, experiment, analysis, suggestion, run, busy, error, health,
    selectExperiment: (experimentId: string) => guard(async () => {
      if (!token) return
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
      await api.createProject(token, name, description)
      await refresh()
      notify('Project created')
    }),
    createExperiment: (body: Record<string, unknown>) => guard(async () => {
      if (!token) return
      const created = await api.createExperiment(token, body)
      sessionStorage.setItem(EXPERIMENT_KEY, created.id)
      setExperiment(created)
      setAnalysis(null)
      setSuggestion(null)
      setRun(null)
      await refresh()
      notify('Experiment saved')
    }),
    saveCandidate: (content: string) => guard(async () => {
      if (!token || !experiment) return
      const updated = await api.saveCandidate(token, experiment.id, content)
      setExperiment(updated)
      notify('Candidate saved. It is not verified until you run it.')
    }),
    analyze: () => guard(async () => {
      if (!token || !experiment) return
      setAnalysis(await api.analyze(token, experiment.id))
      notify('Analysis stored')
    }),
    suggest: () => guard(async () => {
      if (!token || !experiment) return
      setSuggestion(await api.suggest(token, experiment.id))
      await refresh()
      notify('Suggestion stored. Approval is not a correctness result.')
    }),
    review: (decision: 'approved' | 'rejected') => guard(async () => {
      if (!token || !suggestion) return
      await api.review(token, suggestion.source_id, decision)
      notify(decision === 'approved' ? 'Suggestion approved for a run. Approval is not a correctness result.' : 'Suggestion rejected')
    }),
    startRun: () => guard(async () => {
      if (!token || !experiment) return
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
    saveSettings: (body: Partial<Settings>) => guard(async () => {
      if (!token) return
      setSettings(await api.saveSettings(token, body))
      notify('Settings saved')
    }),
    exportHistory: () => guard(async () => {
      if (!token) return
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
