import * as vscode from 'vscode'
import { analyzeLocalSelection } from './analyzer'
import { AgnesApiClient } from './apiClient'
import { AuthService } from './auth'
import { classifyCandidateStatus, formatSpeedup } from './candidateParser'
import {
  ApiError,
  type BatchIntelligenceReport,
  type CandidateBatchResponse,
  type CandidateDetail,
  type LocalAnalysisResult,
} from './types'
import { renderDashboardHtml } from './webview'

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

  context.subscriptions.push(lmAny.registerMcpServerDefinitionProvider('operatorlab.mcp', provider))
}

export function activate(context: vscode.ExtensionContext) {
  const auth = new AuthService(context.secrets)
  const output = vscode.window.createOutputChannel('AGNES OperatorLab')
  context.subscriptions.push(output)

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

  registerMcpProvider(context, auth)

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.signIn', async () => {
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
      } catch (err) {
        handleError(err)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.signOut', async () => {
      await auth.clearSession()
      vscode.window.showInformationMessage('Signed out of AGNES OperatorLab.')
      await refreshPanel()
    }),
  )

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
}

export function deactivate() {}
