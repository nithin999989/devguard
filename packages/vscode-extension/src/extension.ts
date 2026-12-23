import * as vscode from "vscode";
import { check } from "./checker";
import { QuickFix } from "./quickfix";

/** Register diagnostics and native quick fixes in trusted workspaces. */
export function activate(context: vscode.ExtensionContext): void {
  const diagnostics = vscode.languages.createDiagnosticCollection("devguard");
  const log = vscode.window.createOutputChannel("DevGuard");
  const watcher = vscode.workspace.createFileSystemWatcher("**/devguard.yaml");
  const selector = {scheme: "file", pattern: "**/*.{py,js,mjs,cjs,jsx,ts,tsx,java,go}"};
  /** Discard results if the file changed while the scanner ran. */
  async function scan(doc: vscode.TextDocument): Promise<void> {
    if (!vscode.workspace.isTrusted || doc.isDirty || !vscode.languages.match(selector, doc)) return;
    const version = doc.version;
    try {
      const issues = await check(doc);
      if (!doc.isClosed && version === doc.version) diagnostics.set(doc.uri, issues);
    } catch (err) {
      diagnostics.delete(doc.uri);
      log.appendLine(String(err));
    }
  }
  /** Revalidate open documents on policy changes. */
  function refresh(): void { vscode.workspace.textDocuments.forEach(scan); }
  context.subscriptions.push(diagnostics, log, watcher,
    watcher.onDidChange(refresh), watcher.onDidCreate(refresh), watcher.onDidDelete(refresh),
    vscode.workspace.onDidOpenTextDocument(scan), vscode.workspace.onDidSaveTextDocument(scan),
    vscode.workspace.onDidCloseTextDocument(doc => diagnostics.delete(doc.uri)),
    vscode.languages.registerCodeActionsProvider(selector, new QuickFix()));
  refresh();
}
