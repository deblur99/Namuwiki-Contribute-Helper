import assert from "node:assert/strict";
import { convertWikiBlocks } from "../out/previewWikiBlocks.js";
import { convertDoubleBracketLinks } from "../out/previewLinks.js";

const esc = (s) =>
  s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
const escA = (s) => esc(s).replace(/'/g, "&#39;");

// More than the old 80-iteration guard: sibling + nested wiki boxes
const cells = Array.from({ length: 40 }, (_, i) => {
  return (
    `{{{#!wiki style="display: inline-block"\n` +
    `{{{#!wiki style="display: flex"\n` +
    `{{{#fff {{{+1 ${i}}}}}}}\n` +
    `}}}\n` +
    `}}}`
  );
}).join("");

const raw =
  `{{{#!wiki style="display: flex; width: 100%"\n` +
  `{{{#!folding [ 정규 앨범 ]\n` +
  cells +
  `\n}}}\n` +
  `}}}`;

const html = convertWikiBlocks(raw);
assert.doesNotMatch(html, /\{\{\{/);
assert.doesNotMatch(html, /#!wiki/);
assert.doesNotMatch(html, /#!folding/);
assert.match(html, /<details class="fold">/);
assert.match(html, /정규 앨범/);

// Empty link with rich wiki label + footnote (Frame album card pattern)
const card =
  `[[|{{{#!wiki style="display: block; width: 100%; text-align: center"\n` +
  `{{{#222 {{{+1 1}}}}}}\n` +
  `}}}[* 테스트]]]`;
const afterBlocks = convertWikiBlocks(card);
assert.doesNotMatch(afterBlocks, /\{\{\{/);
const cardHtml = convertDoubleBracketLinks(afterBlocks, new Map(), esc, escA);
assert.match(cardHtml, /<a href="#">/);
assert.match(cardHtml, /class="footnote"/);
assert.doesNotMatch(cardHtml, /\[\[/);

// Dual theme text: CSS vars only (no inline color that blocks dark theme)
const dual = convertWikiBlocks("{{{#222,#ddd 번호}}}");
assert.match(
  dual,
  /class="wiki-color" data-dark style="--wiki-color-light:#222;--wiki-color-dark:#ddd"/
);
assert.doesNotMatch(dual, /style="color:#222;/);
assert.match(dual, /번호/);

// Text bgColor dual → data-bg-* + concrete background-color (setTheme / first paint)
const bg = convertWikiBlocks(
  '{{{#!wiki style="display: inline; background: light-dark(#87ceeb, #144e69)"\n' +
    "{{{#222,#ddd {{{+1 7}}}}}}\n" +
    "}}}"
);
assert.match(bg, /<span class="wiki-box wiki-dual-bg"/);
assert.match(bg, /data-bg-light="#87ceeb"/);
assert.match(bg, /data-bg-dark="#144e69"/);
assert.match(bg, /background-color: #87ceeb/);
assert.doesNotMatch(bg, /light-dark\(/);
assert.match(bg, /wiki-color" data-dark/);

console.log("test-preview-wiki-blocks: ok");
