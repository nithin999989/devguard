import {execFile} from "node:child_process";
import * as vscode from "vscode";

interface Finding {
  line: number; column: number; severity: "error" | "warn" | "info";
  message: string; rule: string; original?: string; replacement?: string;
}

/** Keep replacement metadata tied to the exact diagnostic range. */
export class Issue extends vscode.Diagnostic {
  constructor(range: vscode.Range, public readonly finding: Finding) {
    super(range, finding.message, {error: vscode.DiagnosticSeverity.Error,
      warn: vscode.DiagnosticSeverity.Warning, info: vscode.DiagnosticSeverity.Information}[finding.severity]);
    this.code = finding.rule;
    this.source = "DevGuard";
  }
}

/** Scan a saved file without invoking a shell. */
export function check(doc: vscode.TextDocument): Promise<Issue[]> {
  const exe = vscode.workspace.getConfiguration("devguard").get<string>("executable", "devguard");
  return new Promise((resolve, reject) => {
    execFile(exe, ["check", doc.uri.fsPath, "--format", "json", "--fail-on", "never"],
      { timeout: 30000, windowsHide: true, maxBuffer: 8388608 }, (error, stdout, stderr) => {
        if (error) return reject(new Error(stderr || error.message));
        try {
          const rows: Finding[] = JSON.parse(stdout);
          resolve(rows.map(row => {
            const line = row.line - 1;
            const text = doc.lineAt(line).text;
            const start = Array.from(text).slice(0, row.column - 1).join("").length;
            const end = row.original ? start + row.original.length : text.length;
            return new Issue(new vscode.Range(line, start, line, end), row);
          }));
        } catch (err) { reject(err); }
      });
  });
}
