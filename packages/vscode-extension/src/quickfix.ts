import * as vscode from "vscode";
import { Issue } from "./checker";

/** Offer edits only for exact, unchanged module names. */
export class QuickFix implements vscode.CodeActionProvider {
  /** Translate CLI replacements into native workspace edits. */
  provideCodeActions(doc: vscode.TextDocument, range: vscode.Range, context: vscode.CodeActionContext): vscode.CodeAction[] {
    const actions: vscode.CodeAction[] = [];
    for (const issue of context.diagnostics) {
      if (!(issue instanceof Issue)) continue;
      const {original, replacement} = issue.finding;
      if (!original || !replacement || doc.getText(issue.range) !== original) continue;
      const action = new vscode.CodeAction(issue.message, vscode.CodeActionKind.QuickFix);
      action.edit = new vscode.WorkspaceEdit();
      action.edit.replace(doc.uri, issue.range, replacement);
      action.diagnostics = [issue];
      actions.push(action);
    }
    return actions;
  }
}
