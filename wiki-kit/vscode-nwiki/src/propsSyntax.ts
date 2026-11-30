/** Pure props-block helpers (no vscode) — used by formatCore + componentProps. */

export interface PropInfo {
  name: string;
  optional: boolean;
  kind?: "string" | "list" | "map";
}

/** Parse `props { name: required, albumList: map, age }` body (order preserved). */
export function parsePropsBody(body: string): PropInfo[] {
  const props: PropInfo[] = [];
  for (const raw of splitPropItems(body)) {
    const item = parsePropItem(raw);
    if (item) props.push(item);
  }
  return props;
}

function splitPropItems(inner: string): string[] {
  const items: string[] = [];
  let buf = "";
  for (let i = 0; i < inner.length; i++) {
    const ch = inner[i];
    if (ch === "," || ch === ";") {
      const t = buf.trim();
      if (t) items.push(t);
      buf = "";
      continue;
    }
    buf += ch;
  }
  const t = buf.trim();
  if (t) items.push(t);
  return items;
}

function parsePropItem(raw: string): PropInfo | undefined {
  const m = /^([A-Za-z_][\w]*)\s*(?::\s*([A-Za-z_][\w]*)(\?)?)?$/.exec(
    raw.trim()
  );
  if (!m) return undefined;
  const name = m[1];
  const marker = m[2];
  if (!marker) {
    return { name, optional: true, kind: "string" };
  }
  if (m[3]) return undefined;
  if (marker === "required") {
    return { name, optional: false, kind: "string" };
  }
  if (marker === "list" || marker === "map") {
    return { name, optional: false, kind: marker };
  }
  // Legacy / invalid — skip for IDE; parser diagnoses.
  return undefined;
}

/** Required entries first, then optional (stable within each group). */
export function sortPropsRequiredFirst(props: PropInfo[]): PropInfo[] {
  const required = props.filter((p) => !p.optional);
  const optional = props.filter((p) => p.optional);
  return [...required, ...optional];
}

export function formatPropItem(p: PropInfo): string {
  if (p.optional) return p.name;
  if (p.kind === "list" || p.kind === "map") return `${p.name}: ${p.kind}`;
  return `${p.name}: required`;
}
