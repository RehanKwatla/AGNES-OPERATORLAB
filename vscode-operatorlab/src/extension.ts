import * as vscode from 'vscode'
import { analyzeLocalSelection } from './analyzer'
import { AgnesApiClient } from './apiClient'
import { AuthService } from './auth'
import { classifyCandidateStatus, formatSpeedup } from './candidateParser'
import { AgnesDiffContentProvider, DIFF_SCHEME, openNativeDiff } from './diffProvider'
import { OperatorLabSidebarProvider } from './sidebarProvider'
import {
  ApiError,
  type BatchIntelligenceReport,
  type CandidateBatchResponse,
  type CandidateDetail,
  type LocalAnalysisResult,
} from './types'
import { renderDashboardHtml } from './webview'
import {
  canApplyVerifiedOptimization,
  classifyBenchmarkOutcome,
  createInitialWorkbenchState,
  formatExperimentReportMarkdown,
  invalidateOnCandidateEdit,
  invalidateOnWorkloadEdit,
  mapExecutionLifecycle,
  sha256Hex,
  validateWorkload,
  type WorkbenchState,
  type WorkloadConfig,
} from './workflow'

function getApiUrl(): string {
  const cfg = vscode.workspace.getConfiguration('operatorlab')
  return cfg.get<string>('apiUrl', 'http://127.0.0.1:8000').replace(/\/+$/, '')
}

function registerMcpProvider(context: vscode.ExtensionContext, auth: AuthService) {
  const lmAny = vscode.lm as unknown as {
    registerMcpServerDefinitionProvider?: (
      id: string,
      provider: { provideMcpServerDefinitions: () => Promise<unknown[]> },
    ) => vscode.Disposable
  }
  if (!lmAny?.registerMcpServerDefinitionProvider) return

  const vscodeAny = vscode as unknown as {
    McpHttpServerDefinition?: new (label: string, uri: vscode.Uri, headers?: Record<string, string>) => unknown
  }

  const provider = {
    provideMcpServerDefinitions: async () => {
      if (!vscodeAny.McpHttpServerDefinition) return []
      const apiUrl = getApiUrl()
      const token = await auth.getToken()
      const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {}
      return [new vscodeAny.McpHttpServerDefinition('AGNES OperatorLab', vscode.Uri.parse(`${apiUrl}/mcp`), headers)]
    },
  }

  try {
    context.subscriptions.push(lmAny.registerMcpServerDefinitionProvider('operatorlab.mcp', provider))
  } catch (err) {
    // Do not block extension activation if VS Code MCP provider registration is unsupported/undeclared
    console.warn('AGNES MCP provider registration skipped:', err)
  }
}

export function activate(context: vscode.ExtensionContext) {
  const auth = new AuthService(context.secrets)
  const output = vscode.window.createOutputChannel('AGNES OperatorLab')
  const diffProvider = new AgnesDiffContentProvider()
  context.subscriptions.push(
    output,
    diffProvider,
    vscode.workspace.registerTextDocumentContentProvider(DIFF_SCHEME, diffProvider),
  )

  let wb: WorkbenchState = createInitialWorkbenchState(getApiUrl())
  const savedWorkload = context.workspaceState.get<Partial<WorkloadConfig>>('operatorlab.lastWorkload')
  if (savedWorkload && typeof savedWorkload.operatorCode === 'string') {
    wb = { ...wb, workload: { ...wb.workload, ...savedWorkload } }
  }
  let sidebar: OperatorLabSidebarProvider
  let candidateDocUri: string | null = null

  context.subscriptions.push(
    vscode.workspace.onDidChangeTextDocument((event) => {
      if (candidateDocUri && event.document.uri.toString() === candidateDocUri) {
        syncSidebar(invalidateOnCandidateEdit(wb, event.document.getText()))
      }
    }),
  )

  const syncSidebar = (patch?: Partial<WorkbenchState>) => {
    if (patch) wb = { ...wb, ...patch }
    sidebar.updateState(wb)
  }

  const refreshConnectionAndCatalog = async () => {
    const apiUrl = getApiUrl()
    const email = await auth.getEmail()
    try {
      const client = new AgnesApiClient({ baseUrl: apiUrl, getToken: () => auth.getToken() })
      const [health, operators] = await Promise.all([client.health(), client.listOperators()])
      let projects = wb.projects
      let history = wb.history
      if (email) {
        try {
          ;[projects, history] = await Promise.all([client.listProjects(), client.listHistory()])
        } catch {
          // Keep existing if token expired
        }
      }
      const nextProjectId = wb.workload.projectId || projects[0]?.id || ''
      syncSidebar({
        apiUrl,
        connected: health.status === 'ok',
        health,
        connectionError: null,
        userEmail: email,
        operators,
        projects,
        history,
        workload: { ...wb.workload, projectId: nextProjectId },
        lastError: null,
      })
    } catch (err) {
      syncSidebar({
        apiUrl,
        connected: false,
        health: null,
        connectionError: err instanceof Error ? err.message : String(err),
        userEmail: email,
      })
    }
  }

  const captureActiveSelection = async (): Promise<boolean> => {
    const editor = vscode.window.activeTextEditor
    if (!editor || editor.document.languageId !== 'python') {
      vscode.window.showWarningMessage('Open a Python file and select a numerical function first.')
      return false
    }
    const selection = editor.selection
    const isFullDocument = selection.isEmpty
    const source = isFullDocument ? editor.document.getText() : editor.document.getText(selection)
    if (!source.trim()) {
      vscode.window.showWarningMessage('Selected Python code is empty.')
      return false
    }
    const local = analyzeLocalSelection(source)
    const filename = editor.document.fileName.split(/[\\/]/).pop() || 'kernel.py'
    const detectedCode = local.operatorCode || wb.workload.operatorCode
    syncSidebar({
      selection: {
        uri: editor.document.uri.toString(),
        filename,
        functionName: local.functionName ?? undefined,
        range: {
          startLine: isFullDocument ? 0 : selection.start.line,
          startCharacter: isFullDocument ? 0 : selection.start.character,
          endLine: isFullDocument ? Math.max(0, editor.document.lineCount - 1) : selection.end.line,
          endCharacter: isFullDocument
            ? editor.document.lineAt(Math.max(0, editor.document.lineCount - 1)).text.length
            : selection.end.character,
        },
        documentVersion: editor.document.version,
        originalCode: source,
        isFullDocument,
      },
      workload: {
        ...wb.workload,
        operatorCode: detectedCode,
        name: `${local.detectedOperator || detectedCode} — ${filename}`,
      },
      lastError: null,
    })
    return true
  }

  const saveOrUpdateExperiment = async (): Promise<boolean> => {
    const errors = validateWorkload(wb.workload, wb.operators)
    if (errors.length > 0) {
      syncSidebar({ lastError: errors.join(' ') })
      return false
    }
    const op = wb.operators.find(o => o.code === wb.workload.operatorCode)
    if (!op?.id) {
      syncSidebar({ lastError: `Operator '${wb.workload.operatorCode}' is not available on the backend.` })
      return false
    }
    const client = makeClient()
    if (!wb.workload.projectId) {
      try {
        let projects = await client.listProjects()
        let projectId = projects[0]?.id ?? ''
        if (!projectId) {
          const created = await client.createProject(
            'VS Code Experiments',
            'Created automatically from AGNES OperatorLab VS Code extension',
          )
          projectId = created.id
          projects = await client.listProjects()
        }
        wb = { ...wb, projects, workload: { ...wb.workload, projectId } }
        syncSidebar({ projects, workload: wb.workload })
      } catch (err) {
        syncSidebar({ lastError: `Could not resolve project: ${err instanceof Error ? err.message : String(err)}` })
        return false
      }
    }
    if (wb.experiment) {
      const updated = await client.updateExperiment(wb.experiment.id, {
        name: wb.workload.name,
        rows: wb.workload.rows,
        cols: wb.workload.cols,
        inner_dim: wb.workload.inner_dim,
        density: wb.workload.density ?? undefined,
        seed: wb.workload.seed,
        atol: wb.workload.atol,
      })
      if (wb.selection) {
        await client.updateBaselineSource(updated.id, wb.selection.filename, wb.selection.originalCode)
      }
      syncSidebar({ experiment: updated, runResults: null, verifiedCandidateSha256: null, lastError: null })
      return true
    }
    const created = await client.createExperiment({
      project_id: wb.workload.projectId,
      operator_id: op.id,
      name: wb.workload.name,
      rows: wb.workload.rows,
      cols: wb.workload.cols,
      inner_dim: wb.workload.inner_dim,
      density: wb.workload.density,
      dtype: 'float64',
      atol: wb.workload.atol,
      source: wb.selection
        ? { filename: wb.selection.filename, content: wb.selection.originalCode, origin: 'editor' }
        : undefined,
    })
    const detail = await client.getExperiment(created.id)
    syncSidebar({
      experiment: detail,
      analysis: null,
      analysisError: null,
      candidateSourceId: null,
      candidateCode: '',
      approvalState: 'none',
      executionLifecycle: 'idle',
      runResults: null,
      verifiedCandidateSha256: null,
      lastError: null,
    })
    return true
  }

  const runAgnesAnalysis = async () => {
    if (!wb.experiment) return
    syncSidebar({ analysisStatus: 'loading', analysisError: null, lastError: null })
    try {
      const analysis = await makeClient().analyzeExperiment(wb.experiment.id)
      syncSidebar({ analysis, analysisStatus: 'succeeded', analysisError: null })
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err)
      syncSidebar({ analysisStatus: 'failed', analysisError: msg })
    }
  }

  const runSuggestCandidate = async () => {
    if (!wb.experiment) return
    try {
      const sug = await makeClient().suggestCandidate(wb.experiment.id)
      syncSidebar({
        candidateSourceId: sug.source_id,
        candidateCode: sug.content,
        candidateModifiedSinceApproval: false,
        approvalState: 'awaiting',
        executionLifecycle: 'awaiting_approval',
        runResults: null,
        verifiedCandidateSha256: null,
        lastError: null,
      })
    } catch (err) {
      syncSidebar({ lastError: err instanceof Error ? err.message : String(err) })
    }
  }

  const saveCandidateEdit = async (): Promise<boolean> => {
    if (!wb.experiment || !wb.candidateCode.trim()) return false
    const detail = await makeClient().saveCandidate(
      wb.experiment.id,
      wb.selection ? `opt_${wb.selection.filename}` : 'candidate.py',
      wb.candidateCode,
    )
    const latestSug = [...detail.sources].reverse().find(s => s.role === 'suggestion')
    syncSidebar({
      experiment: detail,
      candidateSourceId: latestSug?.id ?? wb.candidateSourceId,
      candidateModifiedSinceApproval: false,
      approvalState: 'awaiting',
      executionLifecycle: 'awaiting_approval',
      runResults: null,
      verifiedCandidateSha256: null,
      lastError: null,
    })
    return true
  }

  const reviewCandidate = async (decision: 'approved' | 'rejected') => {
    if (!wb.experiment) return
    if (wb.candidateModifiedSinceApproval || !wb.candidateSourceId) {
      const saved = await saveCandidateEdit()
      if (!saved) return
    }
    if (!wb.candidateSourceId) return
    await makeClient().reviewSource(wb.candidateSourceId, decision, 'Reviewed in VS Code')
    syncSidebar({
      approvalState: decision,
      candidateModifiedSinceApproval: false,
      executionLifecycle: decision === 'approved' ? 'idle' : 'awaiting_approval',
      lastError: null,
    })
  }

  const executeAndVerify = async () => {
    if (!wb.experiment) {
      vscode.window.showWarningMessage('Create or load an experiment first.')
      return
    }
    const op = wb.operators.find(o => o.code === wb.workload.operatorCode)
    if (op && !op.executable) {
      const msg = `${op.name} (${op.code}) is catalog-only and has no executable kernel.`
      syncSidebar({ lastError: msg })
      vscode.window.showWarningMessage(msg)
      return
    }
    if (wb.approvalState !== 'approved' || wb.candidateModifiedSinceApproval) {
      const msg = 'Approve the current candidate before executing.'
      syncSidebar({ lastError: msg })
      vscode.window.showWarningMessage(msg)
      return
    }
    const client = makeClient()
    const created = await client.triggerRun(wb.experiment.id)
    syncSidebar({
      activeRunId: created.id,
      executionLifecycle: created.status === 'running' ? 'executing' : 'queued',
      runResults: null,
      lastError: null,
    })
    let status = created.status
    for (let i = 0; i < 60 && status !== 'succeeded' && status !== 'failed'; i++) {
      await new Promise(resolve => setTimeout(resolve, 1000))
      const st = await client.getRunStatus(created.id)
      status = st.status
      syncSidebar({ executionLifecycle: status === 'running' ? 'executing' : status === 'queued' ? 'queued' : wb.executionLifecycle })
    }
    const results = await client.getRunResults(created.id)
    const passed = results.run.status === 'succeeded' && results.verification?.status === 'pass'
    const history = await client.listHistory().catch(() => wb.history)
    syncSidebar({
      runResults: results,
      executionLifecycle: mapExecutionLifecycle(results, wb.approvalState),
      verifiedCandidateSha256: passed ? sha256Hex(wb.candidateCode) : null,
      verifiedExperimentId: passed ? wb.experiment.id : null,
      history,
      lastError: null,
    })
    const benchLabel = classifyBenchmarkOutcome(results)
    if (passed) {
      vscode.window.showInformationMessage(
        `AGNES Verification PASS · ${benchLabel}${results.benchmark?.speedup != null ? ` (${results.benchmark.speedup.toFixed(2)}×)` : ''}`,
      )
    } else {
      vscode.window.showWarningMessage(`AGNES ${benchLabel} — Speedup withheld.`)
    }
  }

  const applyVerified = async () => {
    const editor = vscode.window.activeTextEditor
    const docUri = editor?.document.uri.toString() ?? wb.selection?.uri ?? ''
    const docVer = editor?.document.version ?? -1
    const gate = canApplyVerifiedOptimization(wb, docUri, docVer)
    if (!gate.ok) {
      syncSidebar({ lastError: gate.reason })
      vscode.window.showWarningMessage(gate.reason)
      return
    }
    if (!editor || !wb.selection) return
    await openNativeDiff(
      diffProvider,
      `apply-${wb.experiment?.id ?? 'final'}`,
      wb.selection.originalCode,
      wb.candidateCode,
      `AGNES Final Apply Diff — ${wb.selection.filename}`,
    )
    const choice = await vscode.window.showInformationMessage(
      `Apply verified optimization to ${wb.selection.filename}? (You can undo with Cmd+Z.)`,
      { modal: true },
      'Apply Optimization',
    )
    if (choice !== 'Apply Optimization') return

    const edit = new vscode.WorkspaceEdit()
    const range = new vscode.Range(
      wb.selection.range.startLine,
      wb.selection.range.startCharacter,
      wb.selection.range.endLine,
      wb.selection.range.endCharacter,
    )
    edit.replace(editor.document.uri, range, wb.candidateCode)
    const applied = await vscode.workspace.applyEdit(edit)
    if (applied) {
      syncSidebar({
        selection: {
          ...wb.selection,
          documentVersion: editor.document.version,
          originalCode: wb.candidateCode,
        },
      })
      vscode.window.showInformationMessage(`Applied verified optimization to ${wb.selection.filename}.`)
    }
  }

  sidebar = new OperatorLabSidebarProvider(wb, async msg => {
    const action = String(msg.action ?? '')
    try {
      if (action === 'updateWorkload' && msg.workload) {
        const nextWl = msg.workload as WorkbenchState['workload']
        syncSidebar(invalidateOnWorkloadEdit(wb, nextWl))
        if (validateWorkload(nextWl, wb.operators).length === 0) {
          await context.workspaceState.update('operatorlab.lastWorkload', nextWl)
        }
      } else if (action === 'candidateEdited') {
        syncSidebar(invalidateOnCandidateEdit(wb, String(msg.code ?? '')))
      } else if (action === 'checkConnection') {
        await refreshConnectionAndCatalog()
      } else if (action === 'signIn') {
        await runSignIn()
      } else if (action === 'signOut') {
        await runSignOut()
      } else if (action === 'openSettings') {
        await vscode.commands.executeCommand('workbench.action.openSettings', 'operatorlab')
      } else if (action === 'captureSelection') {
        await captureActiveSelection()
      } else if (action === 'createProject') {
        const name = await vscode.window.showInputBox({ prompt: 'New OperatorLab project name' })
        if (!name?.trim()) return
        const created = await makeClient().createProject(name.trim(), 'Created from VS Code')
        const projects = await makeClient().listProjects()
        syncSidebar({ projects, workload: { ...wb.workload, projectId: created.id } })
      } else if (action === 'saveWorkload') {
        if (msg.workload) {
          const nextWl = msg.workload as WorkbenchState['workload']
          wb = { ...wb, workload: nextWl }
          if (validateWorkload(nextWl, wb.operators).length === 0) {
            await context.workspaceState.update('operatorlab.lastWorkload', nextWl)
          }
        }
        await saveOrUpdateExperiment()
      } else if (action === 'runAnalysis') {
        await runAgnesAnalysis()
      } else if (action === 'suggestCandidate') {
        await runSuggestCandidate()
      } else if (action === 'openDiff') {
        await openNativeDiff(
          diffProvider,
          `review-${wb.experiment?.id ?? 'draft'}`,
          wb.selection?.originalCode ?? wb.experiment?.sources.find(s => s.role === 'baseline')?.content ?? '',
          wb.candidateCode,
          `AGNES Optimization Review — ${wb.workload.name}`,
        )
      } else if (action === 'editCandidateInEditor') {
        const initialCode = wb.candidateCode || wb.selection?.originalCode || ''
        const doc = await vscode.workspace.openTextDocument({ content: initialCode, language: 'python' })
        candidateDocUri = doc.uri.toString()
        await vscode.window.showTextDocument(doc, vscode.ViewColumn.Beside)
      } else if (action === 'saveCandidateEdit') {
        await saveCandidateEdit()
      } else if (action === 'approveCandidate') {
        await reviewCandidate('approved')
      } else if (action === 'approveAndRun') {
        await reviewCandidate('approved')
        if (wb.approvalState === 'approved') {
          await executeAndVerify()
        }
      } else if (action === 'rejectCandidate') {
        await reviewCandidate('rejected')
      } else if (action === 'runVerify') {
        await executeAndVerify()
      } else if (action === 'cancelRun' && wb.activeRunId) {
        await makeClient().cancelRun(wb.activeRunId)
        syncSidebar({ executionLifecycle: 'failed', lastError: 'Run cancelled.' })
      } else if (action === 'applyVerified') {
        await applyVerified()
      } else if (action === 'copyReport') {
        await vscode.env.clipboard.writeText(formatExperimentReportMarkdown(wb))
        vscode.window.showInformationMessage('Experiment report copied to clipboard.')
      } else if (action === 'openReportDoc') {
        const doc = await vscode.workspace.openTextDocument({
          content: formatExperimentReportMarkdown(wb),
          language: 'markdown',
        })
        await vscode.window.showTextDocument(doc, vscode.ViewColumn.Beside)
      } else if (action === 'refreshHistory') {
        const history = await makeClient().listHistory()
        syncSidebar({ history })
      } else if (action === 'loadHistory' && typeof msg.id === 'string') {
        const client = makeClient()
        const detail = await client.getExperiment(msg.id)
        const latestSug = [...detail.sources].reverse().find(s => s.role === 'suggestion')
        const histItem = wb.history.find(h => h.experiment_id === msg.id)
        const results = histItem?.run_id ? await client.getRunResults(histItem.run_id) : null
        syncSidebar({
          experiment: detail,
          workload: {
            projectId: detail.project_id,
            name: detail.name,
            operatorCode: detail.operator_code,
            rows: detail.rows,
            cols: detail.cols,
            inner_dim: detail.inner_dim,
            density: detail.density,
            seed: detail.seed,
            atol: detail.atol,
          },
          candidateSourceId: latestSug?.id ?? null,
          candidateCode: latestSug?.content ?? '',
          approvalState: latestSug ? 'approved' : 'none',
          runResults: results,
          executionLifecycle: mapExecutionLifecycle(results, latestSug ? 'approved' : 'none'),
        })
      }
    } catch (err) {
      syncSidebar({ lastError: err instanceof Error ? err.message : String(err) })
    }
  })

  if (typeof vscode.window.registerWebviewViewProvider === 'function') {
    context.subscriptions.push(vscode.window.registerWebviewViewProvider('operatorlab.workbench', sidebar))
  }
  void refreshConnectionAndCatalog()

  let panel: vscode.WebviewPanel | undefined
  let currentAnalysis: LocalAnalysisResult | undefined
  let currentBatch: CandidateBatchResponse | undefined
  let currentIntelligence: BatchIntelligenceReport | undefined
  let selectedCandidate: CandidateDetail | undefined
  let compareLeft: CandidateDetail | undefined
  let compareRight: CandidateDetail | undefined

  const makeClient = () =>
    new AgnesApiClient({
      baseUrl: getApiUrl(),
      getToken: () => auth.getToken(),
      onUnauthorized: async () => {
        await auth.clearSession()
        vscode.window.showWarningMessage('AGNES session expired. Please run "AGNES: Sign In".')
      },
    })

  const refreshPanel = async () => {
    if (!panel) return
    const email = await auth.getEmail()
    panel.webview.html = renderDashboardHtml({
      apiUrl: getApiUrl(),
      userEmail: email,
      analysis: currentAnalysis,
      batch: currentBatch,
      intelligence: currentIntelligence,
      selectedCandidate,
      compareLeft,
      compareRight,
    })
  }

  const ensurePanel = async () => {
    if (panel) {
      panel.reveal(vscode.ViewColumn.Beside)
      await refreshPanel()
      return
    }
    panel = vscode.window.createWebviewPanel('operatorlabDashboard', 'AGNES OperatorLab', vscode.ViewColumn.Beside, {
      enableScripts: true,
    })
    panel.onDidDispose(() => {
      panel = undefined
    })
    panel.webview.onDidReceiveMessage(async (msg: { type?: string; command?: string; candidateId?: string }) => {
      if (msg.type === 'command' && msg.command) {
        await vscode.commands.executeCommand(msg.command)
      } else if (msg.type === 'inspect' && msg.candidateId) {
        try {
          selectedCandidate = await makeClient().getCandidateDetail(msg.candidateId)
          await refreshPanel()
        } catch (err) {
          vscode.window.showErrorMessage(`AGNES: ${err instanceof Error ? err.message : String(err)}`)
        }
      }
    })
    await refreshPanel()
  }

  const handleError = (err: unknown) => {
    if (err instanceof ApiError) {
      vscode.window.showErrorMessage(`AGNES (${err.code}): ${err.message}`)
    } else {
      vscode.window.showErrorMessage(`AGNES: ${err instanceof Error ? err.message : String(err)}`)
    }
  }

  const runSignIn = async () => {
    const email = await vscode.window.showInputBox({
      prompt: 'AGNES OperatorLab email',
      ignoreFocusOut: true,
    })
    if (!email) return
    const password = await vscode.window.showInputBox({
      prompt: 'AGNES OperatorLab password',
      password: true,
      ignoreFocusOut: true,
    })
    if (!password) return
    try {
      const res = await makeClient().login(email.trim(), password)
      await auth.saveSession(res.access_token, res.user.email)
      vscode.window.showInformationMessage(`Signed in to AGNES OperatorLab as ${res.user.email}.`)
      await refreshPanel()
      await refreshConnectionAndCatalog()
    } catch (err) {
      handleError(err)
      syncSidebar({ lastError: err instanceof Error ? err.message : String(err) })
    }
  }

  const runSignOut = async () => {
    await auth.clearSession()
    vscode.window.showInformationMessage('Signed out of AGNES OperatorLab.')
    await refreshPanel()
    syncSidebar({ userEmail: undefined, projects: [], history: [], experiment: null })
  }

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.signIn', runSignIn),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.signOut', runSignOut),
  )

  registerMcpProvider(context, auth)

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.analyzeCurrentFile', async () => {
      const editor = vscode.window.activeTextEditor
      if (!editor) {
        vscode.window.showWarningMessage('Open a Python file first.')
        return
      }
      const selection = editor.selection
      const source = selection.isEmpty ? editor.document.getText() : editor.document.getText(selection)
      currentAnalysis = analyzeLocalSelection(source)

      output.clear()
      output.appendLine('AGNES OperatorLab — Static Analysis')
      output.appendLine(`Detected Operator: ${currentAnalysis.detectedOperator}`)
      output.appendLine(`Entry Point: ${currentAnalysis.functionName ?? '—'}(${currentAnalysis.parameters.join(', ')})`)
      output.appendLine(`Sparse GEMM Compatible: ${currentAnalysis.compatibleWithBackend ? 'Yes' : 'No'}`)
      output.appendLine('Bottlenecks:')
      currentAnalysis.bottlenecks.forEach(b => output.appendLine(`  - ${b}`))
      output.appendLine('Optimization Opportunities:')
      currentAnalysis.opportunities.forEach(o => output.appendLine(`  - ${o}`))
      output.show(true)
      await ensurePanel()
    }),
  )

  const runIntelligentAnalysis = async (title: string, useAi: boolean) => {
    const editor = vscode.window.activeTextEditor
    if (!editor) {
      vscode.window.showWarningMessage('Open a Python file first.')
      return undefined
    }
    const source = editor.selection.isEmpty ? editor.document.getText() : editor.document.getText(editor.selection)
    try {
      const res = await makeClient().analyzeCode({ source_code: source, use_ai: useAi })
      output.clear()
      output.appendLine(`AGNES OperatorLab — ${title}`)
      output.appendLine(`Operator: ${res.static.detected_operator} (${res.static.operator_code ?? 'unrecognized'})`)
      output.appendLine(`Executable: ${res.static.executable ? 'Yes' : 'No'} · Nucleus Sampling Supported: ${res.static.candidate_generation_supported ? 'Yes' : 'No'}`)
      output.appendLine(`Complexity: ${res.static.complexity_estimate} · Memory: ${res.static.memory_pattern}`)
      output.appendLine(`AI Status: ${res.ai_status} (measured: false — unverified hypotheses)`)
      if (res.ai_summary) output.appendLine(`Summary: ${res.ai_summary}`)
      if (res.static.findings.length > 0) {
        output.appendLine('Static Findings:')
        res.static.findings.forEach(f => output.appendLine(`  [${f.severity}] ${f.title}: ${f.evidence}`))
      }
      if (res.bottleneck_analysis.length > 0) {
        output.appendLine('Bottleneck Analysis (Hypothesis):')
        res.bottleneck_analysis.forEach(b => output.appendLine(`  - ${b}`))
      }
      if (res.static.recommended_strategies.length > 0) {
        output.appendLine('Recommended Strategies:')
        res.static.recommended_strategies.forEach(s => output.appendLine(`  - ${s.name}: ${s.rationale} (Trade-off: ${s.trade_offs})`))
      }
      if (res.optimization_recommendations.length > 0) {
        output.appendLine('AI Recommendations (Hypothesis):')
        res.optimization_recommendations.forEach(r => output.appendLine(`  - ${r}`))
      }
      output.show(true)
      return { res, source, filename: editor.document.fileName.split(/[\\/]/).pop() || 'kernel.py' }
    } catch (err) {
      handleError(err)
      return undefined
    }
  }

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.explainBottleneck', async () => {
      await runIntelligentAnalysis('Performance Bottleneck Explanation', true)
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.suggestOptimization', async () => {
      await runIntelligentAnalysis('Optimization Suggestions', true)
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.generateExperiment', async () => {
      const analyzed = await runIntelligentAnalysis('Prepare Optimization Experiment', false)
      if (!analyzed) return
      const suggested = analyzed.res.static.suggested_experiment
      if (!suggested || !suggested.operator_code) {
        vscode.window.showWarningMessage('Detected code does not match an executable OperatorLab operator.')
        return
      }
      try {
        const client = makeClient()
        const [projects, operators] = await Promise.all([client.listProjects(), client.listOperators()])
        if (projects.length === 0) {
          vscode.window.showWarningMessage('Create a project in the AGNES dashboard first.')
          return
        }
        const op = operators.find(o => o.code === suggested.operator_code && o.id)
        if (!op || !op.id) {
          vscode.window.showWarningMessage(`Operator '${suggested.operator_code}' not found on backend.`)
          return
        }
        const pick = await vscode.window.showQuickPick(
          projects.map(p => ({ label: p.name, description: p.status, projectId: p.id })),
          { placeHolder: `Create ${op.name} experiment in project` },
        )
        if (!pick) return
        const name = await vscode.window.showInputBox({
          prompt: 'Experiment name',
          value: `${op.name} — ${analyzed.filename}`,
        })
        if (!name) return
        const created = await client.createExperiment({
          project_id: pick.projectId,
          operator_id: op.id,
          name: name.trim(),
          rows: suggested.rows,
          cols: suggested.cols,
          inner_dim: suggested.inner_dim,
          density: suggested.density,
          dtype: 'float64',
          atol: suggested.atol,
          source: { filename: analyzed.filename, content: analyzed.source, origin: 'editor' },
        })
        vscode.window.showInformationMessage(`Created AGNES experiment "${created.name}" (${created.id.slice(0, 8)}).`)
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.generateCandidates', async () => {
      const editor = vscode.window.activeTextEditor
      if (!editor) {
        vscode.window.showWarningMessage('Open a Python Sparse GEMM file first.')
        return
      }
      const source = editor.selection.isEmpty ? editor.document.getText() : editor.document.getText(editor.selection)
      currentAnalysis = analyzeLocalSelection(source)
      if (!currentAnalysis.compatibleWithBackend) {
        vscode.window.showWarningMessage(
          'Phase 1 candidate generation requires `def sparse_gemm(A, B):`. Check the Output panel.',
        )
        await ensurePanel()
        return
      }

      try {
        const client = makeClient()
        const experiments = await client.listExperiments()
        const supportedExps = experiments.filter(
          e =>
            e.operator_code === currentAnalysis?.operatorCode &&
            ['sparse-gemm', 'dot-product', 'layer-normalization'].includes(e.operator_code),
        )
        if (supportedExps.length === 0) {
          vscode.window.showWarningMessage(
            `No ${currentAnalysis.detectedOperator} experiments found. Create one in the AGNES dashboard first.`,
          )
          return
        }
        const targetFn: 'sparse_gemm' | 'dot_product' | 'layer_norm' =
          currentAnalysis.operatorCode === 'dot-product'
            ? 'dot_product'
            : currentAnalysis.operatorCode === 'layer-normalization'
              ? 'layer_norm'
              : 'sparse_gemm'
        const pick = await vscode.window.showQuickPick(
          supportedExps.map(e => ({
            label: e.name,
            description: `${e.operator_code} · ${e.rows}x${e.cols} · ${e.status}`,
            experimentId: e.id,
          })),
          { placeHolder: `Select ${currentAnalysis.detectedOperator} experiment for 5-candidate Nucleus Sampling` },
        )
        if (!pick) return

        const instructions =
          (await vscode.window.showInputBox({
            prompt: 'Optional optimization instructions for AGNES',
            value: `Optimize ${currentAnalysis.detectedOperator} runtime while preserving numerical equivalence.`,
          })) ?? ''

        await vscode.window.withProgress(
          {
            location: vscode.ProgressLocation.Notification,
            title: `AGNES: Generating & verifying 5 ${currentAnalysis.detectedOperator} candidates...`,
          },
          async () => {
            currentBatch = await client.generateCandidates(pick.experimentId, {
              source_code: source,
              function_name: targetFn,
              language: 'Python',
              instructions,
              top_p: 0.9,
              temperature: 0.7,
              max_tokens: 1024,
              num_candidates: 5,
            })
            await ensurePanel()

            // Poll briefly if batch is queued/running on RQ
            for (let i = 0; i < 20; i++) {
              if (!['queued', 'generating', 'verifying'].includes(currentBatch.status)) break
              await new Promise(resolve => setTimeout(resolve, 1500))
              currentBatch = await client.getCandidateBatch(currentBatch.batch_id)
              await refreshPanel()
            }
          },
        )
        vscode.window.showInformationMessage(
          `AGNES batch ${currentBatch?.batch_id.slice(0, 8)}: ${currentBatch?.status} (${currentBatch?.generated_candidates ?? 0}/${currentBatch?.requested_candidates ?? 5} generated).`,
        )
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.refreshBatch', async () => {
      if (!currentBatch) {
        vscode.window.showInformationMessage('No active batch. Run "AGNES: Generate Optimization Candidates" first.')
        return
      }
      try {
        const client = makeClient()
        currentBatch = await client.getCandidateBatch(currentBatch.batch_id)
        try {
          currentIntelligence = await client.getBatchIntelligence(currentBatch.batch_id)
        } catch {
          currentIntelligence = undefined
        }
        await refreshPanel()
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.verifyCandidate', async () => {
      if (!currentBatch || currentBatch.candidates.length === 0) {
        const batchId = await vscode.window.showInputBox({ prompt: 'Enter AGNES candidate batch ID' })
        if (!batchId) return
        try {
          currentBatch = await makeClient().getCandidateBatch(batchId.trim())
        } catch (err) {
          handleError(err)
          return
        }
      }
      const pick = await vscode.window.showQuickPick(
        currentBatch.candidates.map((c, idx) => {
          const st = classifyCandidateStatus(c)
          return {
            label: `Candidate #${idx + 1} (${c.candidate_id.slice(0, 8)})`,
            description: `${st.validation} · ${st.verification} · Speedup: ${formatSpeedup(c)}`,
            candidateId: c.candidate_id,
          }
        }),
        { placeHolder: 'Inspect backend verification & benchmark status for a candidate' },
      )
      if (!pick) return
      try {
        selectedCandidate = await makeClient().getCandidateDetail(pick.candidateId)
        await ensurePanel()
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.compareCandidates', async () => {
      if (!currentBatch || currentBatch.candidates.length < 2) {
        vscode.window.showWarningMessage('Need at least 2 candidates in the current batch to compare.')
        return
      }
      const items = currentBatch.candidates.map((c, idx) => {
        const st = classifyCandidateStatus(c)
        return {
          label: `Candidate #${idx + 1} (${c.candidate_id.slice(0, 8)})`,
          description: `${st.verification} · Rank ${st.rank} · Speedup: ${formatSpeedup(c)}`,
          candidateId: c.candidate_id,
        }
      })
      const leftPick = await vscode.window.showQuickPick(items, { placeHolder: 'Select left candidate' })
      if (!leftPick) return
      const rightPick = await vscode.window.showQuickPick(
        items.filter(i => i.candidateId !== leftPick.candidateId),
        { placeHolder: 'Select right candidate' },
      )
      if (!rightPick) return
      try {
        const client = makeClient()
        const [left, right] = await Promise.all([
          client.getCandidateDetail(leftPick.candidateId),
          client.getCandidateDetail(rightPick.candidateId),
        ])
        compareLeft = left
        compareRight = right
        await ensurePanel()
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.listOperators', async () => {
      try {
        const items = await makeClient().listOperators()
        const pick = await vscode.window.showQuickPick(
          items.map(op => ({
            label: `${op.executable ? '$(check)' : '$(circle-slash)'} ${op.name}`,
            description: `${op.code} · ${op.category} · ${op.complexity}`,
            detail: op.summary,
          })),
          { placeHolder: 'AGNES OperatorLab Catalog' },
        )
        if (pick) vscode.window.showInformationMessage(`${pick.label} — ${pick.description}`)
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(vscode.commands.registerCommand('operatorlab.openDashboard', ensurePanel))
  context.subscriptions.push(vscode.commands.registerCommand('operatorlab.openWorkbench', ensurePanel))

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.openOperatorLab', async () => {
      await vscode.commands.executeCommand('workbench.view.extension.operatorlab')
      sidebar.reveal()
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.checkBackendConnection', async () => {
      await refreshConnectionAndCatalog()
      if (wb.connected) {
        vscode.window.showInformationMessage(`AGNES OperatorLab connected (${wb.apiUrl}).`)
      } else {
        vscode.window.showWarningMessage(`AGNES OperatorLab disconnected: ${wb.connectionError ?? 'Check backend URL.'}`)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.analyzeSelectedCode', async () => {
      const captured = await captureActiveSelection()
      if (!captured) return
      await vscode.commands.executeCommand('workbench.view.extension.operatorlab')
      sidebar.reveal()
      if (wb.userEmail && wb.workload.projectId) {
        const ok = await saveOrUpdateExperiment().catch(() => false)
        if (ok) await runAgnesAnalysis()
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.configureWorkload', async () => {
      await vscode.commands.executeCommand('workbench.view.extension.operatorlab')
      sidebar.reveal()
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.reviewOptimization', async () => {
      if (!wb.candidateCode.trim()) {
        vscode.window.showInformationMessage('No candidate source loaded. Suggest or save a candidate first.')
        return
      }
      await openNativeDiff(
        diffProvider,
        `review-${wb.experiment?.id ?? 'draft'}`,
        wb.selection?.originalCode ?? wb.experiment?.sources.find(s => s.role === 'baseline')?.content ?? '',
        wb.candidateCode,
        `AGNES Optimization Review — ${wb.workload.name}`,
      )
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.runAndVerify', async () => {
      try {
        await executeAndVerify()
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.viewBenchmarkResults', async () => {
      await vscode.commands.executeCommand('workbench.view.extension.operatorlab')
      sidebar.reveal()
      if (wb.runResults) {
        const b = wb.runResults.benchmark
        const cls = classifyBenchmarkOutcome(wb.runResults)
        vscode.window.showInformationMessage(
          `AGNES Benchmark: ${cls}${b?.speedup != null ? ` · Speedup ${b.speedup.toFixed(2)}×` : ''}`,
        )
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.applyVerifiedOptimization', async () => {
      await applyVerified()
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.experimentHistory', async () => {
      try {
        const history = await makeClient().listHistory()
        syncSidebar({ history })
        await vscode.commands.executeCommand('workbench.view.extension.operatorlab')
        sidebar.reveal()
      } catch (err) {
        handleError(err)
      }
    }),
  )
}

export function deactivate() {}
