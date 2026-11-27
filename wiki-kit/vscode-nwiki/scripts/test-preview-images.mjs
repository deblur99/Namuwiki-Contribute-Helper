import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  buildPreviewImageSrcs,
  collectLocalImageFiles,
  wikiFileImgHtml,
  wikiOptToCssLength,
} from "../out/previewImages.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const logoSrc = path.resolve(__dirname, "../../examples/assets/logo.png");
assert.ok(fs.existsSync(logoSrc), "examples/assets/logo.png required");

assert.equal(wikiOptToCssLength("28"), "28px");
assert.equal(wikiOptToCssLength("100%"), "100%");

const esc = (s) =>
  s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
const escA = (s) => esc(s).replace(/'/g, "&#39;");

assert.match(
  wikiFileImgHtml("missing.png", "width=20", new Map(), esc, escA),
  /파일:missing\.png/
);
assert.doesNotMatch(
  wikiFileImgHtml("missing.png", "width=20", new Map(), esc, escA),
  /\[파일:/
);

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "nwiki-prev-img-"));
const nwikiPath = path.join(tmp, "doc.nwiki");
const assets = path.join(tmp, "assets");
fs.mkdirSync(assets);
const localLogo = path.join(assets, "logo.png");
fs.copyFileSync(logoSrc, localLogo);
fs.writeFileSync(
  nwikiPath,
  `import Logo from "./assets/logo.png"\n<template></template>\n`,
  "utf8"
);

const files = collectLocalImageFiles(nwikiPath);
assert.equal(files.get("logo.png"), localLogo);

const srcs = buildPreviewImageSrcs(nwikiPath);
const data = srcs.get("logo.png");
assert.ok(data?.startsWith("data:image/png;base64,"));

const img = wikiFileImgHtml("logo.png", "width=100%&height=28", srcs, esc, escA);
assert.match(img, /<img class="wiki-file" src="data:image\/png;base64,/);
assert.match(img, /style="width:100%;height:28px"/);
assert.doesNotMatch(img, /\[파일:/);

fs.rmSync(tmp, { recursive: true, force: true });
console.log("test-preview-images: ok");
