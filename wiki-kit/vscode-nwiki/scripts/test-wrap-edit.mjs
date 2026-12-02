import assert from "node:assert/strict";
import {
  commentInsertMarkup,
  commentTextCursorOffset,
  commonIndentOf,
  splitLineIndent,
  stripCommonIndent,
  wrapBlock,
  wrapInner,
} from "../out/wrapEditCore.js";

assert.equal(
  wrapInner("linkExternal", "라벨"),
  '<Link toExternal="">라벨</Link>'
);
assert.equal(wrapInner("box", "<Text text=\"x\" />"), "<Box><Text text=\"x\" /></Box>");
assert.equal(commentInsertMarkup(), '<Comment text="" />');
assert.equal(
  commentInsertMarkup().slice(0, commentTextCursorOffset()),
  '<Comment text="'
);

assert.deepEqual(splitLineIndent(""), { indent: "", content: "" });
assert.deepEqual(splitLineIndent("                  "), {
  indent: "                  ",
  content: "",
});
assert.deepEqual(splitLineIndent("\t\tfoo"), { indent: "\t\t", content: "foo" });
assert.equal(
  splitLineIndent("    ").indent + wrapInner("box", splitLineIndent("    ").content),
  "    <Box></Box>"
);

const nested = [
  "                  <Text text=\"${item}\" />",
  "                  <Text text=\"2025.05.06 발매\" />",
];
assert.equal(commonIndentOf(nested), "                  ");
assert.deepEqual(stripCommonIndent(nested, "                  "), [
  '<Text text="${item}" />',
  '<Text text="2025.05.06 발매" />',
]);

assert.equal(
  wrapBlock("linkExternal", nested.join("\n"), "  "),
  [
    '                  <Link toExternal="">',
    '                    <Text text="${item}" />',
    '                    <Text text="2025.05.06 발매" />',
    "                  </Link>",
  ].join("\n")
);

assert.equal(
  wrapBlock("box", "  <Text text=\"x\" />", "  "),
  ["  <Box>", "    <Text text=\"x\" />", "  </Box>"].join("\n")
);

console.log("test-wrap-edit: ok");
