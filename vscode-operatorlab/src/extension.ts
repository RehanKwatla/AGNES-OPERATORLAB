import * as cp from 'node:child_process'
import * as fs from 'node:fs'
import * as path from 'node:path'
import * as vscode from 'vscode'

type OperatorItem = {
  code: string
  name: string
  category: string
  summary: string
  complexity: string
  executable: boolean
}

function getConfig() {
  const cfg = vscode.workspace.getConfiguration('operatorlab')
  return {
    mode: cfg.get<'remote' | 'local'>('mode', 'remote'),
    apiUrl: cfg.get<string>('apiUrl', 'http://127.0.0.1:8000').replace(/\/+$/, ''),
    apiToken: cfg.get<string>('apiToken', ''),
    pythonPath: cfg.get<string>('pythonPath', ''),
  }
}

function resolveLocalBackend(): { python: string; backendDir: string } | null {
  const { pythonPath } = getConfig()
  const folders = vscode.workspace.workspaceFolders ?? []
  for (const folder of folders) {
    const backendDir = path.join(folder.uri.fsPath, 'backend')
    const venvPython = path.join(backendDir, '.venv', 'bin', 'python')
    if (fs.existsSync(backendDir)) {
      if (pythonPath) return { python: pythonPath, backendDir }
      if (fs.existsSync(venvPython)) return { python: venvPython, backendDir }
      return { python: 'python3', backendDir }
    }
  }
  return null
}

function runLocalPythonJson(code: string, envExtra: Record<string, string> = {}): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const local = resolveLocalBackend()
    if (!local) {
      reject(new Error('No OperatorLab backend directory found in the current workspace.'))
      return
    }
    cp.execFile(
      local.python,
      ['-c', code],
      {
        cwd: local.backendDir,
        env: { ...process.env, PYTHONPATH: local.backendDir, ...envExtra },
        maxBuffer: 4 * 1024 * 1024,
      },
      (err, stdout, stderr) => {
        if (err) {
          reject(new Error(stderr.trim() || err.message))
          return
        }
        try {
          resolve(JSON.parse(stdout.trim()))
        } catch {
          reject(new Error(stdout.trim() || 'Invalid JSON from local Python runner.'))
        }
      },
    )
  })
}

async function fetchOperators(): Promise<OperatorItem[]> {
  const { mode, apiUrl } = getConfig()
  if (mode === 'remote') {
    try {
      const response = await fetch(`${apiUrl}/api/v1/operators?limit=100`)
      if (response.ok) {
        const data = (await response.json()) as { items?: OperatorItem[] }
        if (Array.isArray(data.items)) return data.items
      }
    } catch {
      // Fall back to local catalog if workspace has backend
    }
  }
  const result = (await runLocalPythonJson(
    'import json; from app.core.catalog import OPERATORS; print(json.dumps([dict(o) for o in OPERATORS]))',
  )) as OperatorItem[]
  return result
}

function registerMcpProvider(context: vscode.ExtensionContext) {
  const lmAny = vscode.lm as unknown as {
    registerMcpServerDefinitionProvider?: (
      id: string,
      provider: {
        provideMcpServerDefinitions: () => unknown[]
      },
    ) => vscode.Disposable
  }
  if (!lmAny?.registerMcpServerDefinitionProvider) return

  const vscodeAny = vscode as unknown as {
    McpHttpServerDefinition?: new (label: string, uri: vscode.Uri, headers?: Record<string, string>) => unknown
    McpStdioServerDefinition?: new (label: string, command: string, args: string[], env?: Record<string, string>) => unknown
  }

  const provider = {
    provideMcpServerDefinitions: () => {
      const { mode, apiUrl, apiToken } = getConfig()
      if (mode === 'remote' && vscodeAny.McpHttpServerDefinition) {
        const headers: Record<string, string> = apiToken ? { Authorization: `Bearer ${apiToken}` } : {}
        return [new vscodeAny.McpHttpServerDefinition('AGNES OperatorLab', vscode.Uri.parse(`${apiUrl}/mcp`), headers)]
      }
      const local = resolveLocalBackend()
      if (local && vscodeAny.McpStdioServerDefinition) {
        return [
          new vscodeAny.McpStdioServerDefinition(
            'AGNES OperatorLab (Local)',
            local.python,
            ['-m', 'app.mcp_server'],
            { PYTHONPATH: local.backendDir, OPERATORLAB_API_URL: apiUrl },
          ),
        ]
      }
      return []
    },
  }

  context.subscriptions.push(lmAny.registerMcpServerDefinitionProvider('operatorlab.mcp', provider))
}

export function activate(context: vscode.ExtensionContext) {
  const output = vscode.window.createOutputChannel('AGNES OperatorLab')
  context.subscriptions.push(output)

  registerMcpProvider(context)

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.listOperators', async () => {
      try {
        const items = await fetchOperators()
        const pick = await vscode.window.showQuickPick(
          items.map(op => ({
            label: `${op.executable ? '$(check)' : '$(circle-slash)'} ${op.name}`,
            description: `${op.code} · ${op.category} · ${op.complexity}`,
            detail: op.summary,
          })),
          { placeHolder: 'AGNES OperatorLab Catalog (15 operators)' },
        )
        if (pick) vscode.window.showInformationMessage(`${pick.label} — ${pick.description}`)
      } catch (err) {
        vscode.window.showErrorMessage(`OperatorLab: ${err instanceof Error ? err.message : String(err)}`)
      }
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.verifyActiveKernel', async () => {
      const editor = vscode.window.activeTextEditor
      if (!editor) {
        vscode.window.showWarningMessage('Open a Python kernel file first.')
        return
      }
      const operator = await vscode.window.showQuickPick(
        [
          { label: 'sparse-gemm', description: 'Sparse GEMM (CSR)' },
          { label: 'blocked-gemm', description: 'Blocked GEMM (Dense)' },
        ],
        { placeHolder: 'Select executable operator' },
      )
      if (!operator) return

      const sizeText = await vscode.window.showInputBox({
        prompt: 'Matrix dimension (1..512, square m=n=k)',
        value: '32',
        validateInput: v => {
          const n = Number(v)
          return Number.isInteger(n) && n >= 1 && n <= 512 ? null : 'Enter an integer from 1 to 512'
        },
      })
      if (!sizeText) return
      const size = Number(sizeText)
      const source = editor.document.getText()

      await vscode.window.withProgress(
        { location: vscode.ProgressLocation.Notification, title: `OperatorLab: Verifying ${operator.label} (${size}x${size})...` },
        async () => {
          try {
            const payload = (await runLocalPythonJson(
              [
                'import json, os',
                'from app.mcp_server import verify_and_benchmark_kernel',
                `res = verify_and_benchmark_kernel(operator=${JSON.stringify(operator.label)}, candidate_source=os.environ['OL_CANDIDATE'], rows=${size}, cols=${size}, inner=${size}, samples=2, warmup=1)`,
                'print(json.dumps(res.structured_content))',
              ].join('; '),
              { OL_CANDIDATE: source },
            )) as Record<string, unknown>

            output.clear()
            output.appendLine(`AGNES OperatorLab Verification Report`)
            output.appendLine(`Operator: ${operator.label} (${size}x${size})`)
            output.appendLine(`Execution: ${String(payload.execution_status)}`)
            output.appendLine(`Verification: ${String(payload.verification_status)}`)
            output.appendLine(`Max Abs Error: ${String(payload.max_absolute_error ?? '—')}`)
            output.appendLine(`Baseline Median: ${String(payload.baseline_median_seconds ?? '—')} s`)
            output.appendLine(`Candidate Median: ${String(payload.candidate_median_seconds ?? '—')} s`)
            output.appendLine(`Speedup: ${payload.speedup != null ? `${Number(payload.speedup).toFixed(3)}x` : '—'}`)
            output.show(true)

            const status = String(payload.verification_status)
            if (status === 'pass') {
              vscode.window.showInformationMessage(`OperatorLab PASS · Speedup: ${payload.speedup != null ? `${Number(payload.speedup).toFixed(2)}x` : '—'}`)
            } else {
              vscode.window.showWarningMessage(`OperatorLab ${status.toUpperCase()} · Check Output panel for details.`)
            }
          } catch (err) {
            vscode.window.showErrorMessage(`OperatorLab: ${err instanceof Error ? err.message : String(err)}`)
          }
        },
      )
    }),
  )

  context.subscriptions.push(
    vscode.commands.registerCommand('operatorlab.openWorkbench', async () => {
      const panel = vscode.window.createWebviewPanel('operatorlabWorkbench', 'AGNES OperatorLab', vscode.ViewColumn.Beside, {
        enableScripts: true,
      })
      const { apiUrl } = getConfig()
      let operators: OperatorItem[] = []
      try {
        operators = await fetchOperators()
      } catch {
        operators = []
      }
      const rowsHtml = operators
        .map(
          op =>
            `<tr><td><code>${op.code}</code></td><td>${op.name}</td><td>${op.category}</td><td>${op.executable ? 'executable' : 'catalog-only'}</td></tr>`,
        )
        .join('')
      panel.webview.html = `<!doctype html>
<html><body style="font-family:var(--vscode-font-family);padding:16px;color:var(--vscode-foreground);">
  <h2>AGNES OperatorLab</h2>
  <p>Backend URL: <code>${apiUrl}</code> · MCP endpoint: <code>${apiUrl}/mcp</code></p>
  <table style="width:100%;border-collapse:collapse;margin-top:12px;">
    <thead><tr><th align="left">Code</th><th align="left">Name</th><th align="left">Category</th><th align="left">Status</th></tr></thead>
    <tbody>${rowsHtml || '<tr><td colspan="4">Start the OperatorLab backend or open the workspace to load operators.</td></tr>'}</tbody>
  </table>
</body></html>`
    }),
  )
}

export function deactivate() {}
