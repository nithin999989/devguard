const vscode = require('vscode');
const assert = require('node:assert/strict');
const path = require('node:path');

/** Verify diagnostics and the offered replacement in an isolated extension host. */
exports.run = async function run() {
  const ext = vscode.extensions.getExtension("nithin999989.devguard");
  await ext.activate();
  const doc = await vscode.workspace.openTextDocument(path.resolve(__dirname,"../../examples/acme-corp/payments-service/src/index.js"));
  await vscode.window.showTextDocument(doc);
  for (let i=0; i<100; i++) {
    const rows=vscode.languages.getDiagnostics(doc.uri).filter(r=>r.source==="DevGuard");
    if (rows.length===3) {
      assert.equal(rows[0].severity,vscode.DiagnosticSeverity.Error);
      assert.equal(doc.getText(rows[0].range),"redis");
      const fixes=await vscode.commands.executeCommand("vscode.executeCodeActionProvider",doc.uri,rows[0].range);
      assert(fixes.some(x=>x.edit?.get(doc.uri)?.some(e=>e.newText==="@acme/redis-client")));
      require("node:fs").writeFileSync(path.resolve(__dirname,"../../.test-work/editor.txt"),"3 diagnostics, Redis quick fix verified");
      return;
    }
    await new Promise(resolve=>setTimeout(resolve,250));
  }
  throw Error("No DevGuard diagnostics");
};
