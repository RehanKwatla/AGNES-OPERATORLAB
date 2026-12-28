import * as vscode from 'vscode'

export const DIFF_SCHEME = 'agnes-diff'

export class AgnesDiffContentProvider implements vscode.TextDocumentContentProvider {
  private readonly contents = new Map<string, string>()
  private readonly emitter = new vscode.EventEmitter<vscode.Uri>()

  readonly onDidChange = this.emitter.event

  setContent(uri: vscode.Uri, text: string): void {
    this.contents.set(uri.toString(), text)
    this.emitter.fire(uri)
  }

  provideTextDocumentContent(uri: vscode.Uri): string {
    return this.contents.get(uri.toString()) ?? ''
  }

  dispose(): void {
    this.emitter.dispose()
    this.contents.clear()
  }
}

export async function openNativeDiff(
  provider: AgnesDiffContentProvider,
  key: string,
  originalText: string,
  candidateText: string,
  title: string,
): Promise<void> {
  const leftUri = vscode.Uri.parse(`${DIFF_SCHEME}:/${key}-original.py`)
  const rightUri = vscode.Uri.parse(`${DIFF_SCHEME}:/${key}-candidate.py`)
  provider.setContent(leftUri, originalText)
  provider.setContent(rightUri, candidateText)
  await vscode.commands.executeCommand('vscode.diff', leftUri, rightUri, title)
}
