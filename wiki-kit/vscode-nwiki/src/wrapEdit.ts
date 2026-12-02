import * as vscode from "vscode";
import {
  commonIndentOf,
  splitLineIndent,
  stripCommonIndent,
  WrapKind,
} from "./wrapEditCore";

export {
  commentInsertMarkup,
  commonIndentOf,
  splitLineIndent,
  stripCommonIndent,
  wrapBlock,
  wrapInner,
} from "./wrapEditCore";

function indentUnitOf(editor: vscode.TextEditor): string {
  if (editor.options.insertSpaces === false) return "\t";
  const n =
    typeof editor.options.tabSize === "number" ? editor.options.tabSize : 2;
  return " ".repeat(n);
}

type Target = {
  range: vscode.Range;
  inner: string;
  block: boolean;
};

/**
 * Non-empty selection: expand to column 0 on the first line so the wrap
 * owns indentation (avoids leaving indent left of the open tag AND
 * re-adding it on body lines).
 */
function targetRangeAndInner(editor: vscode.TextEditor): Target {
  const sel = editor.selections[0] ?? editor.selection;

  if (!sel.isEmpty) {
    const range = new vscode.Range(
      sel.start.line,
      0,
      sel.end.line,
      sel.end.character
    );
    const inner = editor.document.getText(range);
    return { range, inner, block: inner.trim().length > 0 };
  }

  const line = editor.document.lineAt(sel.active.line);
  const { indent, content } = splitLineIndent(line.text);
  return {
    range: new vscode.Range(
      line.lineNumber,
      indent.length,
      line.lineNumber,
      line.text.length
    ),
    inner: content,
    block: false,
  };
}

export async function wrapWithLinkExternal(
  editor: vscode.TextEditor
): Promise<void> {
  return wrapSelection(editor, "linkExternal");
}

export async function wrapWithBox(editor: vscode.TextEditor): Promise<void> {
  return wrapSelection(editor, "box");
}

async function wrapSelection(
  editor: vscode.TextEditor,
  kind: WrapKind
): Promise<void> {
  const { range, inner, block } = targetRangeAndInner(editor);
  const unit = indentUnitOf(editor);
  const snip = new vscode.SnippetString();

  if (block) {
    const rawLines = inner.split(/\r?\n/);
    while (rawLines.length > 1 && rawLines[rawLines.length - 1] === "") {
      rawLines.pop();
    }
    const baseIndent = commonIndentOf(rawLines);
    const contents = stripCommonIndent(rawLines, baseIndent);
    const body = contents.map((c) => `${baseIndent}${unit}${c}`).join("\n");

    if (kind === "linkExternal") {
      snip.appendText(`${baseIndent}<Link toExternal="`);
      snip.appendPlaceholder("");
      snip.appendText('">\n');
      snip.appendText(body);
      snip.appendText(`\n${baseIndent}</Link>`);
    } else {
      snip.appendText(`${baseIndent}<Box>\n`);
      snip.appendTabstop(0);
      snip.appendText(body);
      snip.appendText(`\n${baseIndent}</Box>`);
    }
  } else if (kind === "linkExternal") {
    snip.appendText('<Link toExternal="');
    snip.appendPlaceholder("");
    snip.appendText('">');
    snip.appendText(inner);
    snip.appendText("</Link>");
  } else {
    snip.appendText("<Box>");
    snip.appendTabstop(0);
    snip.appendText(inner);
    snip.appendText("</Box>");
  }
  await editor.insertSnippet(snip, range);
}

export async function insertComment(editor: vscode.TextEditor): Promise<void> {
  const snip = new vscode.SnippetString();
  snip.appendText('<Comment text="');
  snip.appendTabstop(0);
  snip.appendText('" />');
  await editor.insertSnippet(snip, editor.selection.active);
}

export function registerWrapEditCommands(
  context: vscode.ExtensionContext
): void {
  context.subscriptions.push(
    vscode.commands.registerTextEditorCommand(
      "nwiki.wrapLinkExternal",
      (editor) => {
        if (editor.document.languageId !== "nwiki") return;
        return wrapWithLinkExternal(editor);
      }
    ),
    vscode.commands.registerTextEditorCommand("nwiki.wrapBox", (editor) => {
      if (editor.document.languageId !== "nwiki") return;
      return wrapWithBox(editor);
    }),
    vscode.commands.registerTextEditorCommand(
      "nwiki.insertComment",
      (editor) => {
        if (editor.document.languageId !== "nwiki") return;
        return insertComment(editor);
      }
    )
  );
}
