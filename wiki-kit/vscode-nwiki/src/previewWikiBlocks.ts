/**
 * {{{ … }}} conversion for preview (no vscode dependency — unit-testable).
 */

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escapeAttr(s: string): string {
  return escapeHtml(s).replace(/'/g, "&#39;");
}

/**
 * Convert {{{ … }}} blocks using brace depth so nested wiki/size/color
 * do not stop at the first }}}. Innermost balanced blocks first.
 */
export function convertWikiBlocks(s: string): string {
  // One pass per innermost {{{…}}}; album grids can exceed a small fixed guard.
  const maxPasses = Math.max(500, (s.split("{{{").length - 1) * 2 + 8);
  let guard = 0;
  while (guard++ < maxPasses) {
    const block = findInnermostTripleBrace(s);
    if (!block) break;
    const rendered = renderTripleBraceInner(block.inner);
    s = s.slice(0, block.start) + rendered + s.slice(block.end);
  }
  return s;
}

/** Find the first {{{ … }}} whose body has no nested {{{ (innermost). */
export function findInnermostTripleBrace(
  s: string
): { start: number; end: number; inner: string } | null {
  let i = 0;
  while (i < s.length) {
    if (!s.startsWith("{{{", i)) {
      i += 1;
      continue;
    }
    const open = i;
    let j = i + 3;
    let depth = 1;
    let firstNested = -1;
    while (j < s.length && depth > 0) {
      if (s.startsWith("{{{", j)) {
        if (depth === 1 && firstNested < 0) firstNested = j;
        depth += 1;
        j += 3;
        continue;
      }
      if (s.startsWith("}}}", j)) {
        depth -= 1;
        j += 3;
        continue;
      }
      j += 1;
    }
    if (depth !== 0) {
      i += 1;
      continue;
    }
    if (firstNested < 0) {
      return {
        start: open,
        end: j,
        inner: s.slice(open + 3, j - 3),
      };
    }
    i = firstNested;
  }
  return null;
}

/**
 * namuwiki style may use `#l,#d` or `light-dark(#l, #d)`.
 * Preview expands dual paints to data-bg/bd + concrete color so setTheme
 * (and first paint) work; bare dual tokens are invalid in browser CSS.
 */
export function expandNamuwikiDualStyle(style: string): {
  style: string;
  classNames: string[];
  dataAttrs: Record<string, string>;
} {
  const classNames: string[] = [];
  const dataAttrs: Record<string, string> = {};
  let s = style;

  const dualHex =
    String.raw`(?:(#[0-9A-Fa-f]{3,8})\s*,\s*(#[0-9A-Fa-f]{3,8})|light-dark\(\s*(#[0-9A-Fa-f]{3,8})\s*,\s*(#[0-9A-Fa-f]{3,8})\s*\))`;

  const pickDual = (
    a?: string,
    b?: string,
    c?: string,
    d?: string
  ): { light: string; dark: string } => ({
    light: a ?? c ?? "",
    dark: b ?? d ?? "",
  });

  s = s.replace(
    new RegExp(
      String.raw`background(?:-color)?\s*:\s*${dualHex}\s*;?`,
      "gi"
    ),
    (_m, a: string, b: string, c: string, d: string) => {
      const { light, dark } = pickDual(a, b, c, d);
      classNames.push("wiki-dual-bg");
      dataAttrs["data-bg-light"] = light;
      dataAttrs["data-bg-dark"] = dark;
      // Concrete color for first paint; setTheme updates on theme toggle.
      return `background-color: ${light};`;
    }
  );

  s = s.replace(
    new RegExp(String.raw`border-color\s*:\s*${dualHex}\s*;?`, "gi"),
    (_m, a: string, b: string, c: string, d: string) => {
      const { light, dark } = pickDual(a, b, c, d);
      classNames.push("wiki-dual-bd");
      dataAttrs["data-bd-light"] = light;
      dataAttrs["data-bd-dark"] = dark;
      return `border-color: ${light};`;
    }
  );

  // `border: 1px solid #l,#d` / `light-dark(#l, #d)` (and border-top/…)
  s = s.replace(
    new RegExp(
      String.raw`border((?:-top|-right|-bottom|-left)?)\s*:\s*([^;]*?)\s+${dualHex}\s*;?`,
      "gi"
    ),
    (
      _m,
      side: string,
      prefix: string,
      a: string,
      b: string,
      c: string,
      d: string
    ) => {
      const { light, dark } = pickDual(a, b, c, d);
      classNames.push("wiki-dual-bd");
      dataAttrs["data-bd-light"] = light;
      dataAttrs["data-bd-dark"] = dark;
      return `border${side}: ${prefix.trim()} ${light};`;
    }
  );

  s = s.replace(
    new RegExp(String.raw`(^|;)\s*color\s*:\s*${dualHex}\s*;?`, "gi"),
    (_m, lead: string, a: string, b: string, c: string, d: string) => {
      const { light, dark } = pickDual(a, b, c, d);
      classNames.push("wiki-dual-fg");
      return (
        `${lead}--wiki-dual-fg-light:${light};--wiki-dual-fg-dark:${dark};`
      );
    }
  );

  s = s
    .replace(/;\s*;+/g, ";")
    .replace(/^\s*;\s*|\s*;\s*$/g, "")
    .trim();
  return {
    style: s,
    classNames: [...new Set(classNames)],
    dataAttrs,
  };
}

export function renderTripleBraceInner(inner: string): string {
  const wikiStyle = /^#!wiki\s+style="([^"]*)"\s*\n?([\s\S]*)$/.exec(inner);
  if (wikiStyle) {
    const { style, classNames, dataAttrs } = expandNamuwikiDualStyle(
      wikiStyle[1]
    );
    const body = wikiStyle[2].trim();
    const cls = ["wiki-box", ...classNames].join(" ");
    const data = Object.entries(dataAttrs)
      .map(([k, v]) => `${k}="${escapeAttr(v)}"`)
      .join(" ");
    // Text chips use display:inline — span avoids block margin from div.wiki-box.
    const inline = /display\s*:\s*inline(-block)?\b/i.test(style);
    const tag = inline ? "span" : "div";
    return (
      `<${tag} class="${cls}"` +
      (data ? ` ${data}` : "") +
      ` style="${escapeAttr(style)}">${body}</${tag}>`
    );
  }
  const wikiPlain = /^#!wiki\s*\n?([\s\S]*)$/.exec(inner);
  if (wikiPlain) {
    return `<div class="wiki-box">${wikiPlain[1].trim()}</div>`;
  }

  const folding = /^#!folding\s*([^\n]*)\n([\s\S]*)$/.exec(inner);
  if (folding) {
    const t = folding[1].trim() || "접기";
    return `<details class="fold"><summary>${escapeHtml(t)}</summary>${folding[2].trim()}</details>`;
  }

  const size = /^([+-]\d+)\s+([\s\S]*)$/.exec(inner);
  if (size) {
    const n = parseInt(size[1], 10);
    const cls = n >= 0 ? "size-up" : "size-down";
    return `<span class="${cls}">${size[2]}</span>`;
  }

  const color = /^(#[0-9A-Fa-f]{3,8}(?:,#[0-9A-Fa-f]{3,8})?)\s+([\s\S]*)$/.exec(
    inner
  );
  if (color) {
    return wikiColorSpan(color[1], color[2]);
  }

  return inner;
}

function wikiColorSpan(colorToken: string, body: string): string {
  const parts = colorToken.split(",").map((c) => c.trim());
  const light = parts[0] ?? colorToken;
  if (parts.length >= 2) {
    const dark = parts[1];
    // CSS vars only — inline `color:` would beat data-theme rules.
    return (
      `<span class="wiki-color" data-dark` +
      ` style="--wiki-color-light:${escapeAttr(light)};--wiki-color-dark:${escapeAttr(dark)}">` +
      `${body}</span>`
    );
  }
  return `<span class="wiki-color" style="color:${escapeAttr(light)}">${body}</span>`;
}
