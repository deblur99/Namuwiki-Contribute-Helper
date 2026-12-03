import assert from "node:assert/strict";
import {
  buildStubSkeleton,
  collectInPropsPaths,
  collectPropsPaths,
  ensureStubPath,
  findStubBlock,
  formatStubBlock,
  parseStubBody,
  stubHasPath,
} from "../out/stubSyntax.js";

const src = `props {
  album: map
}

<template>
  <Text text="\${props.album.title}" />
  <ForEach in=props.album.tracks item=track>
    <Text text="\${track.name}" />
  </ForEach>
</template>
`;

assert.equal(findStubBlock(src), undefined);
const paths = collectPropsPaths(
  `<Text text="\${props.album.title}" /><ForEach in=props.album.tracks`
);
assert.deepEqual(paths, ["album.title", "album.tracks"]);
const inPaths = collectInPropsPaths(`in=props.album.tracks`);
assert.ok(inPaths.has("album.tracks"));

const skel = buildStubSkeleton(
  [{ name: "album", optional: false, kind: "map" }],
  paths,
  inPaths
);
assert.equal(typeof skel.album, "object");
assert.equal(skel.album.title, "");
assert.deepEqual(skel.album.tracks, []);

const block = formatStubBlock(skel);
assert.match(block, /^stub \{/);
assert.match(block, /title: ""/);

const withStub =
  src +
  `stub {
  album: {
    title: "A",
    cover: "C"
  }
}
`;
const loc = findStubBlock(withStub);
assert.ok(loc);
const data = parseStubBody(loc.body);
assert.equal(data.album.title, "A");
assert.equal(stubHasPath(data, "album.title"), true);
assert.equal(stubHasPath(data, "album.tracks"), false);

const patched = ensureStubPath(data, "album.tracks", true);
assert.deepEqual(patched.album.tracks, []);
assert.equal(stubHasPath(patched, "album.tracks"), true);

console.log("test-stub-syntax: ok");
