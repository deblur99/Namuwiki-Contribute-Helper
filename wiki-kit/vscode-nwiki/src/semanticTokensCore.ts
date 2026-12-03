/** Built-in value types / constructors (not import bindings). */
export const RESERVED_TYPES = new Set([
  "HexColor",
  "RgbaColor",
  "LayoutLength",
  "TextSize",
  "Spacing",
  "Border",
  "Shadow",
  "ColorStop",
  "LinearGradient",
  "RepeatingLinearGradient",
  "RadialGradient",
  "ConicGradient",
  "Date",
  "CommonFrame",
]);

const IMPORT_FROM_RE =
  /\bimport\s+([A-Za-z_][\w]*)\s+from\s+(?:"[^"]*"|'[^']*')/g;

/** Collect `import Name from "…"` bindings (json + nwiki + assets). */
export function collectImportBindings(text: string): Set<string> {
  const names = new Set<string>();
  IMPORT_FROM_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = IMPORT_FROM_RE.exec(text))) {
    names.add(m[1]);
  }
  return names;
}

export function rangesForWord(
  text: string,
  word: string
): { start: number; length: number }[] {
  const out: { start: number; length: number }[] = [];
  const re = new RegExp(
    `\\b${word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`,
    "g"
  );
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (inString(text, m.index) || inComment(text, m.index)) continue;
    out.push({ start: m.index, length: word.length });
  }
  return out;
}

/**
 * Whether offset is inside `"…"` or `'…'`.
 * Skips line/block/HTML comments while scanning.
 * Import path / attribute values must not get binding colors.
 */
export function inString(text: string, offset: number): boolean {
  let i = 0;
  let quote: '"' | "'" | null = null;
  while (i < offset) {
    const c = text[i];
    if (quote) {
      if (c === "\\" && i + 1 < text.length) {
        i += 2;
        continue;
      }
      if (c === quote) quote = null;
      i++;
      continue;
    }
    if (c === "/" && text[i + 1] === "/") {
      i += 2;
      while (i < offset && text[i] !== "\n") i++;
      continue;
    }
    if (c === "/" && text[i + 1] === "*") {
      i += 2;
      while (i < offset && !(text[i] === "*" && text[i + 1] === "/")) i++;
      if (i < offset) i += 2;
      continue;
    }
    if (c === "<" && text.startsWith("<!--", i)) {
      i += 4;
      while (i < offset && !text.startsWith("-->", i)) i++;
      if (i < offset) i += 3;
      continue;
    }
    if (c === '"' || c === "'") {
      quote = c;
      i++;
      continue;
    }
    i++;
  }
  return quote !== null;
}

/** Whether offset is inside a // or /* or <!-- comment (rough). */
export function inComment(text: string, offset: number): boolean {
  const before = text.slice(0, offset);
  if (/\/\/[^\n]*$/.test(before.split("\n").pop() ?? "")) return true;
  const lastBlock = before.lastIndexOf("/*");
  const lastBlockEnd = before.lastIndexOf("*/");
  if (lastBlock > lastBlockEnd) return true;
  const lastHtml = before.lastIndexOf("<!--");
  const lastHtmlEnd = before.lastIndexOf("-->");
  if (lastHtml > lastHtmlEnd) return true;
  return false;
}
