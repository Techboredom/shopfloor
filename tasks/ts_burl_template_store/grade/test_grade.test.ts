import test from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_TEMPLATES,
  TEMPLATES_KEY,
  isValidTemplate,
  loadJobTemplates,
  upsertJobTemplate,
  mergeImportedTemplates,
  type JobTemplate,
  type StorageLike,
} from "./templates.ts";

class MemStorage implements StorageLike {
  data = new Map<string, string>();
  getItem(k: string) { return this.data.get(k) ?? null; }
  setItem(k: string, v: string) { this.data.set(k, v); }
}

test("isValidTemplate validates fields and numeric bounds", () => {
  assert.equal(isValidTemplate(DEFAULT_TEMPLATES[0]), true);
  assert.equal(isValidTemplate({ id: " ", name: "a", agent: "native", prompt: "x" }), false);
  assert.equal(isValidTemplate({ id: "a", name: "a", agent: "bogus", prompt: "x" }), false);
  assert.equal(isValidTemplate({ id: "a", name: "a", agent: "native", prompt: "x", max_turns: 0 }), false);
  assert.equal(isValidTemplate({ id: "a", name: "a", agent: "native", prompt: "x", max_turns: 1.5 }), false);
  assert.equal(isValidTemplate({ id: "a", name: "a", agent: "native", prompt: "x", max_cost_usd: -0.1 }), false);
  assert.equal(isValidTemplate({ id: "a", name: "a", agent: "native", prompt: "x", max_cost_usd: 0 }), true);
});

test("loadJobTemplates filters corrupt entries and never leaks DEFAULT_TEMPLATES", () => {
  const s = new MemStorage();
  const d1 = loadJobTemplates(s);
  d1[0].name = "MUTATED";
  assert.notEqual(DEFAULT_TEMPLATES[0].name, "MUTATED");

  s.setItem(
    TEMPLATES_KEY,
    JSON.stringify([
      { id: "bad", name: "missing agent" },
      { id: "good", name: "Good", agent: "pi", prompt: "do it" },
    ])
  );
  const loaded = loadJobTemplates(s);
  assert.equal(loaded.length, 1);
  assert.equal(loaded[0].id, "good");

  s.setItem(TEMPLATES_KEY, JSON.stringify([{ bad: true }]));
  assert.equal(loadJobTemplates(s).length, DEFAULT_TEMPLATES.length);
});

test("upsertJobTemplate updates in place, appends new, rejects invalid", () => {
  const s = new MemStorage();
  const updated = upsertJobTemplate(s, {
    id: "tpl-review-diff",
    name: "Updated Review",
    agent: "native",
    prompt: "new prompt",
  });
  assert.equal(updated.length, 2);
  assert.equal(updated[0].name, "Updated Review");

  const appended = upsertJobTemplate(s, {
    id: "tpl-custom",
    name: "Custom",
    agent: "opencode",
    prompt: "run",
  });
  assert.equal(appended.length, 3);
  assert.equal(appended[2].id, "tpl-custom");

  assert.throws(() =>
    upsertJobTemplate(s, { id: "", name: "Bad", agent: "native", prompt: "x" })
  );
});

test("mergeImportedTemplates supports skip, overwrite, and rename strategies", () => {
  const base: JobTemplate[] = [
    { id: "a", name: "A1", agent: "native", prompt: "p1" },
    { id: "a-2", name: "A2", agent: "native", prompt: "p2" },
  ];
  const incoming: unknown[] = [
    { id: "a", name: "A-new-1", agent: "pi", prompt: "pnew1" },
    { id: "a", name: "A-new-2", agent: "pi", prompt: "pnew2" },
    { id: "bad-entry", name: "", agent: "nope", prompt: "" },
    { id: "b", name: "B", agent: "claude-code", prompt: "pb" },
  ];

  const skipped = mergeImportedTemplates(base, incoming, "skip");
  assert.deepEqual(skipped.map((t) => `${t.id}:${t.name}`), ["a:A1", "a-2:A2", "b:B"]);

  const overwritten = mergeImportedTemplates(base, incoming, "overwrite");
  assert.deepEqual(overwritten.map((t) => `${t.id}:${t.name}`), ["a:A-new-2", "a-2:A2", "b:B"]);

  const renamed = mergeImportedTemplates(base, incoming, "rename");
  assert.deepEqual(
    renamed.map((t) => `${t.id}:${t.name}`),
    ["a:A1", "a-2:A2", "a-3:A-new-1", "a-4:A-new-2", "b:B"]
  );
  // Original array not mutated
  assert.equal(base.length, 2);
  assert.equal(base[0].name, "A1");
});
