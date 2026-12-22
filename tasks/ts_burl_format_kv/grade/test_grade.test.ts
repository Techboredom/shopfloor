import test from "node:test";
import assert from "node:assert/strict";
import { formatTokens, parseKeyValueLines, parseExtraArgs } from "./format.ts";

test("parseKeyValueLines handles CRLF, inner =, comments, and outer quotes", () => {
  const raw = [
    "  # comment",
    "",
    'DATABASE_URL="postgres://u:p@host/db?sslmode=require"',
    "SINGLE='hello world'",
    "UNQUOTED=a=b=c",
    "MISMATCH=\"abc'",
  ].join("\r\n");
  assert.deepEqual(parseKeyValueLines(raw), {
    DATABASE_URL: "postgres://u:p@host/db?sslmode=require",
    SINGLE: "hello world",
    UNQUOTED: "a=b=c",
    MISMATCH: "\"abc'",
  });
});

test("parseExtraArgs handles shell-like single/double quotes, escapes, and adjacent segments", () => {
  const cmd = `--quantization-config='{"targets": {"*.experts": "int4"}}' --msg "hello \\"world\\"" --path a\\ b`;
  assert.deepEqual(parseExtraArgs(cmd), [
    '--quantization-config={"targets": {"*.experts": "int4"}}',
    "--msg",
    'hello "world"',
    "--path",
    "a b",
  ]);
  assert.deepEqual(parseExtraArgs('   --empty ""  '), ["--empty", ""]);
  assert.throws(() => parseExtraArgs('--unclosed "hello'), Error);
  assert.throws(() => parseExtraArgs("--unclosed 'hello"), Error);
});

test("formatTokens handles negative numbers and non-finite inputs", () => {
  assert.equal(formatTokens(0), "0");
  assert.equal(formatTokens(-2500), "-2.5k");
  assert.equal(formatTokens(-1_500_000), "-1.50M");
  assert.equal(formatTokens(Number.NaN), "0");
  assert.equal(formatTokens(Number.POSITIVE_INFINITY), "0");
});
