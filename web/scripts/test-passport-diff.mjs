import assert from "node:assert/strict";
import { test } from "node:test";
import { diffPassportData, previewPassportValue } from "../lib/passport-diff.ts";

test("keeps exact key spelling and escapes JSON Pointer segments", () => {
  const result = diffPassportData({ Name: "old", "a/b~c": 1 }, { name: "new", "a/b~c": 2 });
  assert.deepEqual(result.changes, [
    { path: "/Name", kind: "removed", before: "old" },
    { path: "/a~1b~0c", kind: "modified", before: 1, after: 2 },
    { path: "/name", kind: "added", after: "new" },
  ]);
  assert.equal(result.truncated, false);
});
test("distinguishes missing fields, null, false, zero and empty text", () => {
  const result = diffPassportData({ nil: null, zero: 0, flag: false }, { zero: "", flag: false, added: null });
  assert.deepEqual(result.changes, [
    { path: "/added", kind: "added", after: null },
    { path: "/nil", kind: "removed", before: null },
    { path: "/zero", kind: "modified", before: 0, after: "" },
  ]);
});
test("compares array items by position, without matching material names", () => {
  const before = { materials: [{ name: "Wool" }, { name: "Cotton" }] };
  const after = { materials: [{ name: "Cotton" }, { name: "Wool" }, { name: "Linen" }] };
  assert.deepEqual(diffPassportData(before, after).changes, [
    { path: "/materials/0/name", kind: "modified", before: "Wool", after: "Cotton" },
    { path: "/materials/1/name", kind: "modified", before: "Cotton", after: "Wool" },
    { path: "/materials/2", kind: "added", after: { name: "Linen" } },
  ]);
  assert.deepEqual(diffPassportData([1, 2], [1]).changes, [{ path: "/1", kind: "removed", before: 2 }]);
});
test("reports root type changes and ignores object insertion order", () => {
  assert.deepEqual(diffPassportData({ x: 1 }, [1]).changes, [{ path: "", kind: "modified", before: { x: 1 }, after: [1] }]);
  assert.deepEqual(diffPassportData({ x: 1, y: [] }, { y: [], x: 1 }).changes, []);
  assert.deepEqual(diffPassportData({}, {}).changes, []);
});
test("handles deeply nested JSON without recursion overflow", () => {
  let before = 0, after = 1;
  for (let i = 0; i < 10000; i++) { before = { x: before }; after = { x: after }; }
  const result = diffPassportData(before, after);
  assert.equal(result.changes.length, 1);
  assert.equal(result.changes[0].path.length, 20000);
  assert.equal(result.truncated, false);
});
test("caps changes and inspected nodes and clearly marks partial results", () => {
  const result = diffPassportData([0, 0, 0, 0], [1, 1, 1, 1], { maxChanges: 2 });
  assert.equal(result.changes.length, 2);
  assert.equal(result.truncated, true);
  const bounded = diffPassportData([0, 0, 0], [0, 0, 1], { maxNodes: 2 });
  assert.equal(bounded.visited, 2);
  assert.equal(bounded.changes.length, 0);
  assert.equal(bounded.truncated, true);
});
test("previews remain JSON text and indicate clipping", () => {
  assert.equal(previewPassportValue(null), "null");
  assert.equal(previewPassportValue("<script>"), '"<script>"');
  assert.match(previewPassportValue("x".repeat(100), 20), /preview shortened/);
});
