import assert from "node:assert/strict";
import {
  convertDoubleBracketLinks,
  findClosingDoubleBracket,
  splitLinkTargetLabel,
} from "../out/previewLinks.js";

const esc = (s) =>
  s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
const escA = (s) => esc(s).replace(/'/g, "&#39;");

const frameLike = `'''[[김마리(가수)|<div class="wiki-box" style="display: flex">
[[파일:마도리_로고.png|width=100]]<div>김마리</div>
</div>]]'''`;

assert.equal(findClosingDoubleBracket("[[a]]", 0), 3);
assert.equal(
  findClosingDoubleBracket("[[a|[[파일:x.png]]]]", 0),
  "[[a|[[파일:x.png]]".length
);

const split = splitLinkTargetLabel(
  '김마리(가수)|<div>[[파일:x.png|width=100]]</div>'
);
assert.equal(split.target, "김마리(가수)");
assert.ok(split.label?.includes("[[파일:x.png"));

const html = convertDoubleBracketLinks(frameLike, new Map(), esc, escA);
assert.match(html, /<a href="#">/);
assert.doesNotMatch(html, /\[\[김마리/);
assert.doesNotMatch(html, /\]\]'''/);
assert.match(html, /파일:마도리_로고\.png/);
assert.match(html, /'''<a href="#">/);

const nested = convertDoubleBracketLinks(
  "[[doc|see [[파일:a.png]] here]]",
  new Map(),
  esc,
  escA
);
assert.equal(
  nested,
  '<a href="#">see <span class="cat">파일:a.png</span> here</a>'
);

// Empty target [[|label]] — namuwiki still shows the label
const emptyT = convertDoubleBracketLinks(
  "[[|<div>hi</div>[* note]]]",
  new Map(),
  esc,
  escA
);
assert.match(emptyT, /<a href="#">/);
assert.match(emptyT, /<div>hi<\/div>/);
assert.match(emptyT, /class="footnote"/);
assert.doesNotMatch(emptyT, /\[\[/);

console.log("test-preview-links: ok");
