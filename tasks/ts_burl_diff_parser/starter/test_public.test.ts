import test from "node:test";
import assert from "node:assert/strict";
import { parseUnifiedDiff, buildSplitRows } from "./diff_utils.ts";

test("parses basic unified diff hunk", () => {
  const raw = [
    "diff --git a/src/a.ts b/src/a.ts",
    "--- a/src/a.ts",
    "+++ b/src/a.ts",
    "@@ -1,2 +1,2 @@",
    " const x = 1;",
    "-const y = 2;",
    "+const y = 3;",
  ].join("\n");
  const lines = parseUnifiedDiff(raw);
  const add = lines.find((l) => l.kind === "add");
  assert.equal(add?.newNum, 2);
  assert.equal(add?.file, "src/a.ts");
  const rows = buildSplitRows(lines);
  assert.ok(rows.some((r) => r.kind === "pair" && r.left?.kind === "del" && r.right?.kind === "add"));
});
