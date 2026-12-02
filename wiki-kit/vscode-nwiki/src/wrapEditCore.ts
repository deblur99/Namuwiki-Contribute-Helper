/** Pure wrap / insert helpers for nwiki editor shortcuts (testable). */

export type WrapKind = "linkExternal" | "box";

/** Leading spaces/tabs vs the rest of the line. */
export function splitLineIndent(lineText: string): {
  indent: string;
  content: string;
} {
  const m = /^[ \t]*/.exec(lineText);
  const indent = m ? m[0] : "";
  return { indent, content: lineText.slice(indent.length) };
}

/** Shortest leading indent among non-empty lines (spaces/tabs kept as-is). */
export function commonIndentOf(lines: string[]): string {
  let common: string | null = null;
  for (const line of lines) {
    if (line.length === 0) continue;
    const { indent } = splitLineIndent(line);
    if (common === null) {
      common = indent;
      continue;
    }
    let i = 0;
    while (
      i < common.length &&
      i < indent.length &&
      common[i] === indent[i]
    ) {
      i++;
    }
    common = common.slice(0, i);
    if (common.length === 0) return "";
  }
  return common ?? "";
}

/** Strip a shared indent prefix from each line (empty lines stay empty). */
export function stripCommonIndent(
  lines: string[],
  common: string
): string[] {
  if (!common) {
    return lines.map((l) => splitLineIndent(l).content);
  }
  return lines.map((l) => {
    if (l.length === 0) return "";
    return l.startsWith(common) ? l.slice(common.length) : splitLineIndent(l).content;
  });
}

/** Build wrapped markup; Link leaves empty toExternal for the snippet tabstop. */
export function wrapInner(kind: WrapKind, inner: string): string {
  if (kind === "linkExternal") {
    return `<Link toExternal="">${inner}</Link>`;
  }
  return `<Box>${inner}</Box>`;
}

/**
 * Block wrap owning all indentation (open/body/close).
 * Strips the selection's common indent, then re-applies wrapper indent + one unit.
 */
export function wrapBlock(
  kind: WrapKind,
  inner: string,
  indentUnit: string
): string {
  const rawLines = inner.split(/\r?\n/);
  while (rawLines.length > 1 && rawLines[rawLines.length - 1] === "") {
    rawLines.pop();
  }
  const baseIndent = commonIndentOf(rawLines);
  const contents = stripCommonIndent(rawLines, baseIndent);
  const body = contents.map((c) => `${baseIndent}${indentUnit}${c}`).join("\n");
  if (kind === "linkExternal") {
    return `${baseIndent}<Link toExternal="">\n${body}\n${baseIndent}</Link>`;
  }
  return `${baseIndent}<Box>\n${body}\n${baseIndent}</Box>`;
}

/** Footnote Comment insert; cursor belongs inside text="". */
export function commentInsertMarkup(): string {
  return `<Comment text="" />`;
}

/** Character offset of the empty text="" value (for cursor placement tests). */
export function commentTextCursorOffset(): number {
  return '<Comment text="'.length;
}
