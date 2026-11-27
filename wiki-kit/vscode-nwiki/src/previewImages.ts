/**
 * Preview-only: map wiki [[파일:basename]] to local image src (data URI).
 * Build output stays namuwiki markup; embedding is for the webview frame.
 */

import * as fs from "fs";
import * as path from "path";

const ASSET_EXTS = new Set([
  ".png",
  ".jpg",
  ".jpeg",
  ".gif",
  ".svg",
  ".webp",
]);

const IMPORT_ASSET_RE =
  /\bimport\s+[A-Za-z_][\w]*\s+from\s+(?:"([^"]+)"|'([^']+)')/gi;

const MIME: Record<string, string> = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".svg": "image/svg+xml",
  ".webp": "image/webp",
};

export function isAssetPath(p: string): boolean {
  return ASSET_EXTS.has(path.extname(p).toLowerCase());
}

/** basename → absolute filesystem path (imports win over directory scan). */
export function collectLocalImageFiles(nwikiFilePath: string): Map<string, string> {
  const out = new Map<string, string>();
  const baseDir = path.dirname(nwikiFilePath);
  let text = "";
  try {
    text = fs.readFileSync(nwikiFilePath, "utf8");
  } catch {
    return out;
  }

  IMPORT_ASSET_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = IMPORT_ASSET_RE.exec(text))) {
    const rel = m[1] || m[2];
    if (!rel || !isAssetPath(rel)) continue;
    const resolved = path.isAbsolute(rel) ? rel : path.resolve(baseDir, rel);
    if (!fs.existsSync(resolved) || !fs.statSync(resolved).isFile()) continue;
    out.set(path.basename(resolved), resolved);
  }

  const dirs = [
    baseDir,
    path.join(baseDir, "assets"),
    path.join(baseDir, "..", "assets"),
  ];
  for (const dir of dirs) {
    if (!fs.existsSync(dir) || !fs.statSync(dir).isDirectory()) continue;
    let entries: string[];
    try {
      entries = fs.readdirSync(dir);
    } catch {
      continue;
    }
    for (const name of entries) {
      if (!isAssetPath(name) || out.has(name)) continue;
      const full = path.join(dir, name);
      try {
        if (!fs.statSync(full).isFile()) continue;
      } catch {
        continue;
      }
      out.set(name, full);
    }
  }
  return out;
}

export function fileToDataUri(absPath: string): string | undefined {
  const ext = path.extname(absPath).toLowerCase();
  const mime = MIME[ext];
  if (!mime) return undefined;
  try {
    const buf = fs.readFileSync(absPath);
    return `data:${mime};base64,${buf.toString("base64")}`;
  } catch {
    return undefined;
  }
}

/** basename → data URI for webview img-src data: */
export function buildPreviewImageSrcs(
  nwikiFilePath: string
): Map<string, string> {
  const srcs = new Map<string, string>();
  for (const [base, abs] of collectLocalImageFiles(nwikiFilePath)) {
    const uri = fileToDataUri(abs);
    if (uri) srcs.set(base, uri);
  }
  return srcs;
}

/** Wiki width=28 → CSS 28px; width=100% stays percent. */
export function wikiOptToCssLength(raw: string): string {
  const v = raw.trim();
  if (!v) return v;
  if (/%$/.test(v) || /px$/i.test(v) || /em$/i.test(v)) return v;
  if (/^[\d.]+$/.test(v)) return `${v}px`;
  return v;
}

export function wikiFileImgHtml(
  fileName: string,
  opts: string | undefined,
  srcByBasename: Map<string, string> | undefined,
  escapeHtml: (s: string) => string,
  escapeAttr: (s: string) => string
): string {
  const name = fileName.trim();
  const src = srcByBasename?.get(name);
  if (!src) {
    // No `]` — avoids breaking naive [[doc|label]] regexes if any remain.
    return `<span class="cat">파일:${escapeHtml(name)}</span>`;
  }
  const styles: string[] = [];
  if (opts) {
    const w = /(?:^|&)width=([^&]+)/i.exec(opts);
    const h = /(?:^|&)height=([^&]+)/i.exec(opts);
    if (w) styles.push(`width:${wikiOptToCssLength(w[1])}`);
    if (h) styles.push(`height:${wikiOptToCssLength(h[1])}`);
  }
  const styleAttr = styles.length
    ? ` style="${escapeAttr(styles.join(";"))}"`
    : "";
  return `<img class="wiki-file" src="${escapeAttr(src)}" alt="${escapeAttr(name)}"${styleAttr} />`;
}
