import test from "node:test";
import assert from "node:assert/strict";
import { parseUnifiedDiff, buildSplitRows, formatReviewMarkdown } from "./diff_utils.ts";

test("deleted file keeps original filename instead of /dev/null and handles CRLF", () => {
  const raw = [
    "diff --git a/old/dead.ts b/old/dead.ts",
    "deleted file mode 100644",
    "--- a/old/dead.ts",
    "+++ /dev/null",
    "@@ -1,2 +0,0 @@",
    "-line1",
    "-line2",
    "\\ No newline at end of file",
  ].join("\r\n");

  const parsed = parseUnifiedDiff(raw);
  const dels = parsed.filter((l) => l.kind === "del");
  assert.equal(dels.length, 2);
  assert.equal(dels[0].file, "old/dead.ts");
  assert.equal(dels[0].text, "line1");
  assert.equal(dels[0].oldNum, 1);
  assert.equal(dels[1].oldNum, 2);
  const noNl = parsed[parsed.length - 1];
  assert.equal(noNl.kind, "meta");
  assert.equal(noNl.file, "old/dead.ts");
});

test("new file ignores --- /dev/null and tracks b/ path + split rows preserve file", () => {
  const raw = [
    "diff --git a/new/file.ts b/new/file.ts",
    "new file mode 100644",
    "--- /dev/null",
    "+++ b/new/file.ts",
    "@@ -0,0 +1,2 @@",
    "+alpha",
    "+beta",
  ].join("\n");
  const parsed = parseUnifiedDiff(raw);
  const adds = parsed.filter((l) => l.kind === "add");
  assert.equal(adds[0].file, "new/file.ts");
  assert.equal(adds[0].newNum, 1);
  assert.equal(adds[1].newNum, 2);

  const rows = buildSplitRows(parsed);
  const hunkRow = rows.find((r) => r.kind === "hunk");
  assert.equal(hunkRow?.file, "new/file.ts");
  const pairs = rows.filter((r) => r.kind === "pair");
  assert.equal(pairs.length, 2);
  assert.equal(pairs[0].left, undefined);
  assert.equal(pairs[0].right?.text, "alpha");
});

test("formatReviewMarkdown sorts old before new on tie and uses dynamic backtick fence", () => {
  const md = formatReviewMarkdown(
    [
      {
        id: "1",
        file: "doc.md",
        line: 10,
        side: "new",
        codeLine: "````ts\nconst a = 1;\n````",
        note: "Check fence.",
      },
      {
        id: "2",
        file: "doc.md",
        line: 10,
        side: "old",
        codeLine: "old line",
        note: "Why removed?",
      },
    ],
    "Summary here"
  );
  const oldIdx = md.indexOf("(removed/old)");
  const newIdx = md.indexOf("(new)");
  assert.ok(oldIdx > 0 && newIdx > oldIdx, "old must appear before new on same line");
  assert.ok(md.includes("  `````"), "must use 5 backticks when codeLine contains 4 backticks");
});
