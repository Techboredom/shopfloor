import test from "node:test";
import assert from "node:assert/strict";
import { formatTokens, parseKeyValueLines, parseExtraArgs } from "./format.ts";

test("basic formatting and parsing", () => {
  assert.equal(formatTokens(1500), "1.5k");
  assert.deepEqual(parseKeyValueLines("A=1\nB=2"), { A: "1", B: "2" });
  assert.deepEqual(parseExtraArgs("--foo bar"), ["--foo", "bar"]);
});
