import * as path from "path";
import * as vscode from "vscode";
import { reorderPropsBlockText } from "./diagnostics";
import {
  buildStubSkeleton,
  collectInPropsPaths,
  collectPropsPaths,
  ensureStubPath,
  findStubBlock,
  findTemplateBody,
  formatStubBlock,
  parseDocumentProps,
  parseStubBody,
} from "./stubSyntax";

/** Extract import path from `cannot load import from "…": file not found`. */
function importPathFromMessage(message: string): string | undefined {
  const m = /cannot load import from "([^"]+)": file not found/.exec(message);
  return m?.[1];
}

function resolveImportPath(
  document: vscode.TextDocument,
  rel: string
): string {
  const trimmed = rel.trim();
  if (path.isAbsolute(trimmed)) return trimmed;
  return path.resolve(path.dirname(document.uri.fsPath), trimmed);
}

export class NwikiQuickFixProvider implements vscode.CodeActionProvider {
  static readonly providedCodeActionKinds = [
    vscode.CodeActionKind.QuickFix,
  ];

  provideCodeActions(
    document: vscode.TextDocument,
    _range: vscode.Range,
    context: vscode.CodeActionContext
  ): vscode.CodeAction[] {
    const actions: vscode.CodeAction[] = [];
    for (const diag of context.diagnostics) {
      if (diag.source !== "nwiki") continue;
      const code = String(diag.code ?? "");

      if (code.startsWith("unknown-tag:")) {
        const hint = code.slice("unknown-tag:".length);
        const action = new vscode.CodeAction(
          `Replace with <${hint}>`,
          vscode.CodeActionKind.QuickFix
        );
        action.diagnostics = [diag];
        action.isPreferred = true;
        const edit = new vscode.WorkspaceEdit();
        edit.replace(document.uri, diag.range, hint);
        action.edit = edit;
        actions.push(action);
      }

      if (code === "typo-delimiter") {
        const action = new vscode.CodeAction(
          "Replace 'delimeter' with 'delimiter'",
          vscode.CodeActionKind.QuickFix
        );
        action.diagnostics = [diag];
        action.isPreferred = true;
        const edit = new vscode.WorkspaceEdit();
        edit.replace(document.uri, diag.range, "delimiter");
        action.edit = edit;
        actions.push(action);
      }

      if (code === "props-order") {
        const current = document.getText(diag.range);
        const next = reorderPropsBlockText(current);
        if (next) {
          const action = new vscode.CodeAction(
            "Move required props before optional",
            vscode.CodeActionKind.QuickFix
          );
          action.diagnostics = [diag];
          action.isPreferred = true;
          const edit = new vscode.WorkspaceEdit();
          edit.replace(document.uri, diag.range, next);
          action.edit = edit;
          actions.push(action);
        }
      }

      if (code === "parse-error" || code === "unknown-tag") {
        const help = new vscode.CodeAction(
          "Show nwiki grammar help",
          vscode.CodeActionKind.QuickFix
        );
        help.diagnostics = [diag];
        help.command = {
          command: "nwiki.showDiagnosticHelp",
          title: "Show help",
          arguments: [diag.message],
        };
        actions.push(help);
      }

      if (code === "import-missing-json") {
        const rel = importPathFromMessage(diag.message);
        if (rel) {
          const abs = resolveImportPath(document, rel);
          const action = new vscode.CodeAction(
            "Create missing JSON file",
            vscode.CodeActionKind.QuickFix
          );
          action.diagnostics = [diag];
          action.isPreferred = true;
          action.command = {
            command: "nwiki.createMissingJson",
            title: "Create missing JSON file",
            arguments: [abs],
          };
          actions.push(action);
        }
      }

      if (code === "import-missing-nwiki") {
        const rel = importPathFromMessage(diag.message);
        if (rel) {
          const abs = resolveImportPath(document, rel);
          const action = new vscode.CodeAction(
            "Create missing component",
            vscode.CodeActionKind.QuickFix
          );
          action.diagnostics = [diag];
          action.isPreferred = true;
          action.command = {
            command: "nwiki.newComponent",
            title: "Create missing component",
            arguments: [abs],
          };
          actions.push(action);
        }
      }

      if (code === "stub-missing") {
        const text = document.getText();
        const props = parseDocumentProps(text);
        const templateBody = findTemplateBody(text);
        const paths = collectPropsPaths(templateBody);
        const inPaths = collectInPropsPaths(templateBody);
        const data = buildStubSkeleton(props, paths, inPaths);
        const block = formatStubBlock(data);
        const insertAt = stubInsertOffset(text);
        const action = new vscode.CodeAction(
          "Create stub { } test data",
          vscode.CodeActionKind.QuickFix
        );
        action.diagnostics = [diag];
        action.isPreferred = true;
        const edit = new vscode.WorkspaceEdit();
        const prefix =
          insertAt > 0 && text[insertAt - 1] !== "\n" ? "\n\n" : "\n";
        edit.insert(document.uri, document.positionAt(insertAt), prefix + block);
        action.edit = edit;
        actions.push(action);
      }

      if (code.startsWith("stub-field-missing:")) {
        const rest = code.slice("stub-field-missing:".length);
        const asList = rest.endsWith(":list");
        const fieldPath = asList ? rest.slice(0, -":list".length) : rest;
        const text = document.getText();
        const stub = findStubBlock(text);
        if (stub && fieldPath) {
          const parsed = parseStubBody(stub.body) ?? {};
          const next = ensureStubPath(parsed, fieldPath, asList);
          const block = formatStubBlock(next).replace(/\n$/, "");
          const action = new vscode.CodeAction(
            `Add stub field ${fieldPath}`,
            vscode.CodeActionKind.QuickFix
          );
          action.diagnostics = [diag];
          action.isPreferred = true;
          const edit = new vscode.WorkspaceEdit();
          edit.replace(
            document.uri,
            new vscode.Range(
              document.positionAt(stub.start),
              document.positionAt(stub.end)
            ),
            block
          );
          action.edit = edit;
          actions.push(action);
        }
      }

      // Wrap suggestion when message mentions TableColumn
      if (/TableColumn/i.test(diag.message) || /TableRow/i.test(diag.message)) {
        const wrap = new vscode.CodeAction(
          "Wrap selection in <TableColumn>",
          vscode.CodeActionKind.QuickFix
        );
        wrap.diagnostics = [diag];
        const line = document.lineAt(diag.range.start.line);
        const edit = new vscode.WorkspaceEdit();
        const indent = line.text.match(/^\s*/)?.[0] ?? "";
        const content = line.text.trim();
        edit.replace(
          document.uri,
          line.range,
          `${indent}<TableColumn>\n${indent}\t${content}\n${indent}</TableColumn>`
        );
        wrap.edit = edit;
        actions.push(wrap);
      }
    }
    return actions;
  }
}

/** Insert stub after `</template>` when present; otherwise append. */
function stubInsertOffset(text: string): number {
  const m = /<\/template>/i.exec(text);
  if (m) return m.index + m[0].length;
  return text.length;
}
