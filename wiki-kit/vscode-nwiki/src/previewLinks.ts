/**
 * Preview: convert namuwiki [[…]] with nesting (link label may contain [[파일:…]]).
 * Regex `[^\]]+` breaks on nested ] / multiline wiki-in-link labels.
 */

import { wikiFileImgHtml } from "./previewImages";

export type EscapeFn = (s: string) => string;

/** Index of matching `]]` for an opening `[[` at `openIdx` (`[[` starts at openIdx). */
export function findClosingDoubleBracket(
  s: string,
  openIdx: number
): number {
  if (!s.startsWith("[[", openIdx)) return -1;
  let depth = 1;
  let j = openIdx + 2;
  while (j < s.length - 1) {
    if (s[j] === "[" && s[j + 1] === "[") {
      depth += 1;
      j += 2;
      continue;
    }
    if (s[j] === "]" && s[j + 1] === "]") {
      // `[* note]]]` — footnote's `]` + link `]]` look like `]]` too early.
      // Prefer the final pair when three brackets close a depth-1 link.
      if (depth === 1 && s[j + 2] === "]") {
        j += 1;
        continue;
      }
      depth -= 1;
      if (depth === 0) return j;
      j += 2;
      continue;
    }
    j += 1;
  }
  return -1;
}

/**
 * Split link body on the first top-level `|` (not inside nested [[…]]).
 */
export function splitLinkTargetLabel(inner: string): {
  target: string;
  label?: string;
} {
  let depth = 0;
  for (let i = 0; i < inner.length; i++) {
    if (inner.startsWith("[[", i)) {
      depth += 1;
      i += 1;
      continue;
    }
    if (inner.startsWith("]]", i)) {
      depth = Math.max(0, depth - 1);
      i += 1;
      continue;
    }
    if (inner[i] === "|" && depth === 0) {
      return {
        target: inner.slice(0, i),
        label: inner.slice(i + 1),
      };
    }
  }
  return { target: inner };
}

export function convertDoubleBracketLinks(
  s: string,
  imageSrcByBasename: Map<string, string> | undefined,
  escapeHtml: EscapeFn,
  escapeAttr: EscapeFn
): string {
  let out = "";
  let i = 0;
  while (i < s.length) {
    if (s.startsWith("[[", i)) {
      const close = findClosingDoubleBracket(s, i);
      if (close < 0) {
        out += s[i];
        i += 1;
        continue;
      }
      const inner = s.slice(i + 2, close);
      out += renderOneLink(
        inner,
        imageSrcByBasename,
        escapeHtml,
        escapeAttr
      );
      i = close + 2;
      continue;
    }
    out += s[i];
    i += 1;
  }
  return out;
}

function renderOneLink(
  inner: string,
  imageSrcByBasename: Map<string, string> | undefined,
  escapeHtml: EscapeFn,
  escapeAttr: EscapeFn
): string {
  const trimmed = inner.trimStart();
  if (trimmed.startsWith("분류:")) {
    const name = trimmed.slice("분류:".length);
    return `<span class="cat">분류:${escapeHtml(name)}</span>`;
  }
  if (trimmed.startsWith("파일:")) {
    const body = trimmed.slice("파일:".length);
    const pipe = body.indexOf("|");
    const name = pipe < 0 ? body : body.slice(0, pipe);
    const opts = pipe < 0 ? undefined : body.slice(pipe + 1);
    return wikiFileImgHtml(
      name,
      opts,
      imageSrcByBasename,
      escapeHtml,
      escapeAttr
    );
  }

  const { target, label } = splitLinkTargetLabel(inner);
  const href = target.trim();
  let labelHtml: string;
  if (label !== undefined) {
    // Nested [[파일:…]] / links inside rich labels (incl. empty [[|label]])
    labelHtml = convertDoubleBracketLinks(
      label,
      imageSrcByBasename,
      escapeHtml,
      escapeAttr
    );
    // Footnotes often sit in link labels from nwiki Comment siblings
    labelHtml = labelHtml.replace(/\[\*\s*([^\]]*)\]/g, (_m, note) => {
      return `<span class="footnote" title="${escapeAttr(note)}">[*]</span>`;
    });
  } else {
    labelHtml = escapeHtml(href || "");
  }

  // Empty target ([[|label]]) — namuwiki still shows the label; preview mirrors that.
  if (!href) {
    return `<a href="#">${labelHtml}</a>`;
  }
  if (/^https?:\/\//.test(href)) {
    return `<a href="${escapeAttr(href)}">${labelHtml}</a>`;
  }
  return `<a href="#">${labelHtml}</a>`;
}
