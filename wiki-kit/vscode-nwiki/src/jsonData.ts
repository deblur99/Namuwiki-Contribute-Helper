import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";

/** `import Name from "….json"` or legacy `import("….json")` */
const IMPORT_JSON_FROM_RE =
  /\bimport\s+([A-Za-z_][\w]*)\s+from\s+(?:"([^"]+\.json)"|'([^']+\.json)')/gi;
const IMPORT_JSON_CALL_RE =
  /\bimport\s*\(\s*(?:"([^"]+\.json)"|'([^']+\.json)')\s*\)/gi;

const DESIGN_STEMS = new Set([
  "DesignSystem",
  "design-system",
  "designSystem",
]);

/** Display string for completion detail. */
export type JsonTokenDisplay = string;

export type JsonNamespaceMap = Map<string, Record<string, JsonTokenDisplay>>;

const HEX_RE = /^#?[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$/;
/** Match engine `data_load._COLLECTION_MAX_DEPTH` (album trackInfo shapes). */
const COLLECTION_MAX_DEPTH = 5;

function isHexColorString(s: string): boolean {
  return HEX_RE.test(s.trim());
}

function isDesignNs(ns: string, fileStem?: string): boolean {
  return DESIGN_STEMS.has(ns) || (!!fileStem && DESIGN_STEMS.has(fileStem));
}

/** DesignSystem paint entry. */
export function validateDesignEntry(
  key: string,
  v: unknown
): { ok: true; display: string } | { ok: false; message: string } {
  if (typeof v === "string") {
    if (v.includes(",")) {
      return {
        ok: false,
        message: `value for "${key}" must not use CSV dual colors; use {"light","dark"}`,
      };
    }
    return { ok: true, display: v };
  }
  if (v && typeof v === "object" && !Array.isArray(v)) {
    const o = v as Record<string, unknown>;
    const keys = Object.keys(o);
    if (keys.length !== 2 || !("light" in o) || !("dark" in o)) {
      return {
        ok: false,
        message: `value for "${key}" color object must have only "light" and "dark"`,
      };
    }
    if (typeof o.light !== "string" || typeof o.dark !== "string") {
      return {
        ok: false,
        message: `value for "${key}": light/dark must be strings`,
      };
    }
    if (!isHexColorString(o.light) || !isHexColorString(o.dark)) {
      return {
        ok: false,
        message: `value for "${key}": light/dark must be #RGB or #RRGGBB`,
      };
    }
    return { ok: true, display: `light=${o.light} dark=${o.dark}` };
  }
  return {
    ok: false,
    message: `value for "${key}" must be string or {"light","dark"}`,
  };
}

/** Info / data JSON: string | list | object (depth ≤ 5). */
export function validateCollectionEntry(
  key: string,
  v: unknown,
  depth = 0
): { ok: true; display: string } | { ok: false; message: string } {
  if (depth > COLLECTION_MAX_DEPTH) {
    return {
      ok: false,
      message: `value for "${key}" nesting deeper than ${COLLECTION_MAX_DEPTH}`,
    };
  }
  if (typeof v === "string") {
    return { ok: true, display: v };
  }
  if (Array.isArray(v)) {
    for (let i = 0; i < v.length; i++) {
      const item = v[i];
      if (typeof item === "string") continue;
      if (item && typeof item === "object") {
        const r = validateCollectionEntry(`${key}[${i}]`, item, depth + 1);
        if (!r.ok) return r;
        continue;
      }
      return {
        ok: false,
        message: `value for "${key}[${i}]" must be string, list, or object`,
      };
    }
    return { ok: true, display: `list(${v.length})` };
  }
  if (v && typeof v === "object") {
    const o = v as Record<string, unknown>;
    for (const [k, child] of Object.entries(o)) {
      const r = validateCollectionEntry(`${key}.${k}`, child, depth + 1);
      if (!r.ok) return r;
    }
    return { ok: true, display: `map(${Object.keys(o).length})` };
  }
  return {
    ok: false,
    message: `value for "${key}" must be string, list, or object`,
  };
}

/** @deprecated use validateDesignEntry / validateCollectionEntry */
export function validateJsonEntry(
  key: string,
  v: unknown
): { ok: true; display: string } | { ok: false; message: string } {
  return validateDesignEntry(key, v);
}

function tryLoadJson(
  resolved: string,
  design: boolean
): Record<string, JsonTokenDisplay> | undefined {
  try {
    const raw = JSON.parse(fs.readFileSync(resolved, "utf8")) as unknown;
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return undefined;
    const out: Record<string, JsonTokenDisplay> = {};
    for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
      const r = design
        ? validateDesignEntry(k, v)
        : validateCollectionEntry(k, v);
      if (!r.ok) return undefined;
      out[k] = r.display;
    }
    return out;
  } catch {
    return undefined;
  }
}

/** Collect JSON import namespaces (binding name or stem). */
export function loadJsonNamespaces(
  document: vscode.TextDocument
): JsonNamespaceMap {
  const text = document.getText();
  const baseDir = path.dirname(document.uri.fsPath);
  const out: JsonNamespaceMap = new Map();

  const add = (ns: string, rel: string) => {
    if (out.has(ns)) return;
    const resolved = path.isAbsolute(rel) ? rel : path.resolve(baseDir, rel);
    const stem = path.basename(resolved, path.extname(resolved));
    const design = isDesignNs(ns, stem);
    const flat = tryLoadJson(resolved, design);
    if (flat) out.set(ns, flat);
  };

  let m: RegExpExecArray | null;
  IMPORT_JSON_FROM_RE.lastIndex = 0;
  while ((m = IMPORT_JSON_FROM_RE.exec(text))) {
    const ns = m[1];
    const rel = m[2] || m[3];
    if (ns && rel) add(ns, rel);
  }
  IMPORT_JSON_CALL_RE.lastIndex = 0;
  while ((m = IMPORT_JSON_CALL_RE.exec(text))) {
    const rel = m[1] || m[2];
    if (!rel) continue;
    const resolved = path.isAbsolute(rel) ? rel : path.resolve(baseDir, rel);
    add(path.basename(resolved, path.extname(resolved)), rel);
  }

  const ds =
    out.get("DesignSystem") ||
    out.get("design-system") ||
    out.get("designSystem");
  if (ds) {
    out.set("DesignSystem", ds);
    out.set("design-system", ds);
    out.set("designSystem", ds);
  }

  return out;
}

/** Failed JSON import ranges for diagnostics. */
export function jsonImportDiagnostics(
  document: vscode.TextDocument
): vscode.Diagnostic[] {
  const text = document.getText();
  const baseDir = path.dirname(document.uri.fsPath);
  const diags: vscode.Diagnostic[] = [];

  const check = (
    rel: string,
    index: number,
    length: number,
    nsHint?: string
  ) => {
    const resolved = path.isAbsolute(rel) ? rel : path.resolve(baseDir, rel);
    if (!fs.existsSync(resolved)) return;
    const stem = path.basename(resolved, path.extname(resolved));
    const design = isDesignNs(nsHint || stem, stem);
    let message: string | undefined;
    try {
      const raw = JSON.parse(fs.readFileSync(resolved, "utf8")) as unknown;
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
        message = `import from "${rel}": JSON root must be an object`;
      } else {
        for (const [k, v] of Object.entries(
          raw as Record<string, unknown>
        )) {
          const r = design
            ? validateDesignEntry(k, v)
            : validateCollectionEntry(k, v);
          if (!r.ok) {
            message = `import from "${rel}": ${r.message}`;
            break;
          }
        }
      }
    } catch (e) {
      message = `cannot load import from "${rel}": ${
        e instanceof Error ? e.message : String(e)
      }`;
    }
    if (!message) return;
    const d = new vscode.Diagnostic(
      new vscode.Range(
        document.positionAt(index),
        document.positionAt(index + length)
      ),
      message,
      vscode.DiagnosticSeverity.Error
    );
    d.source = "nwiki";
    d.code = "json-import";
    diags.push(d);
  };

  let m: RegExpExecArray | null;
  IMPORT_JSON_FROM_RE.lastIndex = 0;
  while ((m = IMPORT_JSON_FROM_RE.exec(text))) {
    const ns = m[1];
    const rel = m[2] || m[3];
    if (rel) check(rel, m.index, m[0].length, ns);
  }
  IMPORT_JSON_CALL_RE.lastIndex = 0;
  while ((m = IMPORT_JSON_CALL_RE.exec(text))) {
    const rel = m[1] || m[2];
    if (rel) check(rel, m.index, m[0].length);
  }
  return diags;
}

/** Completion items for `ns.` / `${ns.` when namespace loaded. */
export function jsonKeyCompletions(
  namespaces: JsonNamespaceMap,
  ns: string
): vscode.CompletionItem[] {
  const data = namespaces.get(ns);
  if (!data) return [];
  return Object.keys(data).map((key) => {
    const item = new vscode.CompletionItem(
      key,
      vscode.CompletionItemKind.Field
    );
    item.detail = data[key];
    item.insertText = key;
    item.documentation = new vscode.MarkdownString(
      `\`${ns}.${key}\` = \`${data[key]}\``
    );
    return item;
  });
}

/** Paint-related attribute names that accept DesignSystem / HexColor. */
export const PAINT_ATTRS = new Set([
  "color",
  "bgColor",
  "borderColor",
  "colColor",
  "colBgColor",
  "background",
  "dividerColor",
]);
