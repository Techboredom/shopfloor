import test from "node:test";
import assert from "node:assert/strict";
import { loadJobTemplates, DEFAULT_TEMPLATES, type StorageLike } from "./templates.ts";

class MemStorage implements StorageLike {
  data = new Map<string, string>();
  getItem(k: string) { return this.data.get(k) ?? null; }
  setItem(k: string, v: string) { this.data.set(k, v); }
}

test("empty storage returns defaults", () => {
  const s = new MemStorage();
  const list = loadJobTemplates(s);
  assert.equal(list.length, DEFAULT_TEMPLATES.length);
});
