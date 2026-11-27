import assert from "node:assert/strict";
import {
  RESERVED_TYPES,
  collectImportBindings,
  rangesForWord,
} from "../out/semanticTokensCore.js";

const text = `
import DesignSystem from "./data/design-system.json"
import Logo from "./assets/logo.png"
import ProfileTable from "./components/ProfileTable.nwiki"

<template>
  <Text color=HexColor(light="\${DesignSystem.white}" dark="#000") />
  <Image fileName=Logo />
  <ProfileTable name="ProfileTable" />
</template>
`;

const imports = collectImportBindings(text);
assert.ok(imports.has("DesignSystem"));
assert.ok(imports.has("Logo"));
assert.ok(imports.has("ProfileTable"));
assert.ok(RESERVED_TYPES.has("HexColor"));
assert.ok(!RESERVED_TYPES.has("DesignSystem"));

const pt = rangesForWord(text, "ProfileTable");
assert.equal(pt.length, 2, "import binding + tag only, not path/attr strings");
assert.ok(text.slice(pt[0].start, pt[0].start + pt[0].length) === "ProfileTable");
assert.ok(text[pt[0].start - 1] !== '"' && text[pt[0].start - 1] !== "'");
assert.ok(text.slice(pt[1].start - 1, pt[1].start + 12).startsWith("<ProfileTable"));

const hex = rangesForWord(text, "HexColor");
assert.equal(hex.length, 1);

console.log("test-semantic-tokens: ok");
