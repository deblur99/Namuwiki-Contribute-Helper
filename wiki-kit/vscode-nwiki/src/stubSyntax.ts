/** Pure stub-block helpers (no vscode) — diagnostics + Quick Fix. */

import { type PropInfo, parsePropsBody } from "./propsSyntax";

export interface StubBlockLoc {
  /** Index of `stub` keyword. */
  start: number;
  /** Index just past closing `}`. */
  end: number;
  /** Inner body between `{` and `}` (may include nested braces). */
  body: string;
  /** Index of opening `{`. */
  openBrace: number;
}

export interface PropsBlockLoc {
  start: number;
  end: number;
  body: string;
}

const TEMPLATE_RE = /<template\b[^>]*>[\s\S]*?<\/template>/gi;
const PROPS_HEAD_RE = /\bprops\s*\{/g;
const STUB_HEAD_RE = /\bstub\s*\{/g;
const PROPS_PATH_RE = /\bprops\.([A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*)/g;

function templateRanges(source: string): Array<[number, number]> {
  const ranges: Array<[number, number]> = [];
  TEMPLATE_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = TEMPLATE_RE.exec(source))) {
    ranges.push([m.index, m.index + m[0].length]);
  }
  return ranges;
}

function inRanges(pos: number, ranges: Array<[number, number]>): boolean {
  return ranges.some(([a, b]) => a <= pos && pos < b);
}

/** Match `{` at openBrace → index just past closing `}` (string-aware). */
export function matchBracedBlock(source: string, openBrace: number): number {
  if (source[openBrace] !== "{") {
    throw new Error("expected '{'");
  }
  let depth = 0;
  let inDq = false;
  let inSq = false;
  for (let i = openBrace; i < source.length; i++) {
    const ch = source[i]!;
    if (inDq) {
      if (ch === "\\" && i + 1 < source.length) {
        i += 1;
        continue;
      }
      if (ch === '"') inDq = false;
      continue;
    }
    if (inSq) {
      if (ch === "\\" && i + 1 < source.length) {
        i += 1;
        continue;
      }
      if (ch === "'") inSq = false;
      continue;
    }
    if (ch === '"') {
      inDq = true;
      continue;
    }
    if (ch === "'") {
      inSq = true;
      continue;
    }
    if (ch === "{") depth += 1;
    else if (ch === "}") {
      depth -= 1;
      if (depth === 0) return i + 1;
    }
  }
  throw new Error("unterminated { … }");
}

export function findPropsBlock(source: string): PropsBlockLoc | undefined {
  const blocked = templateRanges(source);
  PROPS_HEAD_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = PROPS_HEAD_RE.exec(source))) {
    if (inRanges(m.index, blocked)) continue;
    const openBrace = m.index + m[0].length - 1;
    let end: number;
    try {
      end = matchBracedBlock(source, openBrace);
    } catch {
      continue;
    }
    return {
      start: m.index,
      end,
      body: source.slice(openBrace + 1, end - 1),
    };
  }
  return undefined;
}

export function findStubBlock(source: string): StubBlockLoc | undefined {
  const blocked = templateRanges(source);
  STUB_HEAD_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  let last: StubBlockLoc | undefined;
  while ((m = STUB_HEAD_RE.exec(source))) {
    if (inRanges(m.index, blocked)) continue;
    const openBrace = m.index + m[0].length - 1;
    let end: number;
    try {
      end = matchBracedBlock(source, openBrace);
    } catch {
      continue;
    }
    last = {
      start: m.index,
      end,
      openBrace,
      body: source.slice(openBrace + 1, end - 1),
    };
  }
  return last;
}

export function findTemplateBody(source: string): string {
  TEMPLATE_RE.lastIndex = 0;
  const m = TEMPLATE_RE.exec(source);
  if (!m) return "";
  const full = m[0];
  const openEnd = full.indexOf(">");
  const close = full.lastIndexOf("</");
  if (openEnd < 0 || close < 0) return "";
  return full.slice(openEnd + 1, close);
}

/** Collect `props.a.b` paths from template text (deduped, order preserved). */
export function collectPropsPaths(templateBody: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  PROPS_PATH_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = PROPS_PATH_RE.exec(templateBody))) {
    const path = m[1]!;
    if (seen.has(path)) continue;
    seen.add(path);
    out.push(path);
  }
  return out;
}

/** Paths that appear as `in=props.…` (ForEach collections → stub `[]`). */
export function collectInPropsPaths(templateBody: string): Set<string> {
  const set = new Set<string>();
  const re = /\bin\s*=\s*props\.([A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(templateBody))) {
    set.add(m[1]!);
  }
  return set;
}

type StubValue = string | number | boolean | StubValue[] | { [k: string]: StubValue };

function skipWs(s: string, i: number): number {
  while (i < s.length && /\s/.test(s[i]!)) i += 1;
  return i;
}

function parseStubValue(
  s: string,
  i: number
): { value: StubValue; next: number } | undefined {
  i = skipWs(s, i);
  if (i >= s.length) return undefined;
  const ch = s[i]!;
  if (ch === '"' || ch === "'") {
    const quote = ch;
    i += 1;
    let out = "";
    while (i < s.length && s[i] !== quote) {
      if (s[i] === "\\" && i + 1 < s.length) {
        out += s[i + 1];
        i += 2;
        continue;
      }
      out += s[i];
      i += 1;
    }
    if (i >= s.length) return undefined;
    return { value: out, next: i + 1 };
  }
  if (ch === "[") {
    i += 1;
    const items: StubValue[] = [];
    i = skipWs(s, i);
    if (i < s.length && s[i] === "]") {
      return { value: items, next: i + 1 };
    }
    while (true) {
      const got = parseStubValue(s, i);
      if (!got) return undefined;
      items.push(got.value);
      i = skipWs(s, got.next);
      if (i < s.length && s[i] === ",") {
        i += 1;
        continue;
      }
      if (i < s.length && s[i] === "]") {
        return { value: items, next: i + 1 };
      }
      return undefined;
    }
  }
  if (ch === "{") {
    const obj = parseStubObjectBody(s, i + 1);
    if (!obj) return undefined;
    return obj;
  }
  if (/[+-]?\d/.test(ch)) {
    const m = /^[+-]?\d+(?:\.\d+)?/.exec(s.slice(i));
    if (!m) return undefined;
    const raw = m[0];
    const num = raw.includes(".") ? Number.parseFloat(raw) : Number.parseInt(raw, 10);
    return { value: num, next: i + raw.length };
  }
  if (s.startsWith("true", i) && !/[A-Za-z0-9_]/.test(s[i + 4] ?? "")) {
    return { value: true, next: i + 4 };
  }
  if (s.startsWith("false", i) && !/[A-Za-z0-9_]/.test(s[i + 5] ?? "")) {
    return { value: false, next: i + 5 };
  }
  return undefined;
}

function parseStubObjectBody(
  s: string,
  i: number
): { value: { [k: string]: StubValue }; next: number } | undefined {
  const out: { [k: string]: StubValue } = {};
  i = skipWs(s, i);
  if (i < s.length && s[i] === "}") {
    return { value: out, next: i + 1 };
  }
  while (true) {
    i = skipWs(s, i);
    const km = /^[A-Za-z_][\w]*/.exec(s.slice(i));
    if (!km) return undefined;
    const key = km[0];
    i += key.length;
    i = skipWs(s, i);
    if (s[i] !== ":") return undefined;
    i += 1;
    const got = parseStubValue(s, i);
    if (!got) return undefined;
    out[key] = got.value;
    i = skipWs(s, got.next);
    if (i < s.length && s[i] === ",") {
      i += 1;
      continue;
    }
    if (i < s.length && s[i] === "}") {
      return { value: out, next: i + 1 };
    }
    return undefined;
  }
}

/** Parse stub inner body into a plain object (best-effort). */
export function parseStubBody(body: string): Record<string, StubValue> | undefined {
  const wrapped = `{${body}}`;
  const got = parseStubValue(wrapped, 0);
  if (!got || typeof got.value !== "object" || Array.isArray(got.value)) {
    return undefined;
  }
  return got.value as Record<string, StubValue>;
}

export function stubHasPath(
  data: Record<string, StubValue> | undefined,
  path: string
): boolean {
  if (!data) return false;
  const parts = path.split(".");
  let cur: StubValue | undefined = data;
  for (const p of parts) {
    if (cur === null || cur === undefined || typeof cur !== "object" || Array.isArray(cur)) {
      return false;
    }
    if (!(p in cur)) return false;
    cur = (cur as Record<string, StubValue>)[p];
  }
  return true;
}

function setPath(
  root: Record<string, StubValue>,
  parts: string[],
  value: StubValue
): void {
  let cur: Record<string, StubValue> = root;
  for (let i = 0; i < parts.length - 1; i++) {
    const p = parts[i]!;
    const next = cur[p];
    if (
      next === undefined ||
      typeof next !== "object" ||
      next === null ||
      Array.isArray(next)
    ) {
      const obj: Record<string, StubValue> = {};
      cur[p] = obj;
      cur = obj;
    } else {
      cur = next as Record<string, StubValue>;
    }
  }
  const leaf = parts[parts.length - 1]!;
  if (!(leaf in cur)) {
    cur[leaf] = value;
  }
}

/** Build stub object from prop decls + scraped paths. */
export function buildStubSkeleton(
  props: PropInfo[],
  paths: string[],
  inPaths: Set<string>
): Record<string, StubValue> {
  const root: Record<string, StubValue> = {};
  const byName = new Map(props.map((p) => [p.name, p]));

  for (const p of props) {
    if (p.kind === "list") root[p.name] = [];
    else if (p.kind === "map") root[p.name] = {};
    else root[p.name] = "";
  }

  for (const path of paths) {
    const parts = path.split(".");
    const top = parts[0]!;
    if (!byName.has(top) && !(top in root)) {
      root[top] = parts.length > 1 ? {} : "";
    }
    if (parts.length === 1) continue;
    const leafVal: StubValue = inPaths.has(path) ? [] : "";
    // Intermediate nodes: if a prefix is an in-path, prefer [] only as leaf.
    setPath(root, parts, leafVal);
  }

  // Promote empty objects that are pure ForEach targets to [] when exact path is in=
  for (const ip of inPaths) {
    const parts = ip.split(".");
    let cur: StubValue | undefined = root;
    for (let i = 0; i < parts.length - 1; i++) {
      if (!cur || typeof cur !== "object" || Array.isArray(cur)) {
        cur = undefined;
        break;
      }
      cur = (cur as Record<string, StubValue>)[parts[i]!];
    }
    if (!cur || typeof cur !== "object" || Array.isArray(cur)) continue;
    const leaf = parts[parts.length - 1]!;
    const v = (cur as Record<string, StubValue>)[leaf];
    if (
      v !== undefined &&
      typeof v === "object" &&
      !Array.isArray(v) &&
      Object.keys(v).length === 0
    ) {
      (cur as Record<string, StubValue>)[leaf] = [];
    }
  }

  return root;
}

/** Merge missing path into existing stub data (does not overwrite). */
export function ensureStubPath(
  data: Record<string, StubValue>,
  path: string,
  asList = false
): Record<string, StubValue> {
  const clone = structuredClone(data) as Record<string, StubValue>;
  setPath(clone, path.split("."), asList ? [] : "");
  return clone;
}

export function formatStubValue(value: StubValue, indent: number): string {
  const pad = "  ".repeat(indent);
  const padIn = "  ".repeat(indent + 1);
  if (typeof value === "string") {
    const esc = value.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    return `"${esc}"`;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return "[]";
    const items = value.map((v) => `${padIn}${formatStubValue(v, indent + 1)}`);
    return `[\n${items.join(",\n")}\n${pad}]`;
  }
  const keys = Object.keys(value);
  if (keys.length === 0) return "{}";
  const lines = keys.map(
    (k) => `${padIn}${k}: ${formatStubValue(value[k]!, indent + 1)}`
  );
  return `{\n${lines.join(",\n")}\n${pad}}`;
}

export function formatStubBlock(data: Record<string, StubValue>): string {
  const inner = formatStubValue(data, 0);
  // formatStubValue for object already wraps with braces
  if (inner.startsWith("{")) {
    return `stub ${inner}\n`;
  }
  return `stub {\n${inner}\n}\n`;
}

export function parseDocumentProps(source: string): PropInfo[] {
  const block = findPropsBlock(source);
  if (!block) return [];
  return parsePropsBody(block.body);
}
