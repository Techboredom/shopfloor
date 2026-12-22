// Adapted from BurlIDE/web/src/utils/templates.ts

export type AgentKind =
  | "claude-code"
  | "opencode"
  | "pi"
  | "antigravity"
  | "acp"
  | "native"
  | "custom-shell"
  | "plugin";

export const VALID_AGENTS: readonly AgentKind[] = [
  "claude-code",
  "opencode",
  "pi",
  "antigravity",
  "acp",
  "native",
  "custom-shell",
  "plugin",
];

export interface JobTemplate {
  id: string;
  name: string;
  description?: string | null;
  agent: AgentKind;
  prompt: string;
  model?: string | null;
  max_turns?: number | null;
  max_cost_usd?: number | null;
  require_approval?: boolean;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export const TEMPLATES_KEY = "burl_job_templates_v1";

export const DEFAULT_TEMPLATES: readonly JobTemplate[] = [
  {
    id: "tpl-review-diff",
    name: "Codebase Audit & Summary",
    agent: "native",
    prompt: "Inspect this repository's architecture and produce a concise summary.",
    max_turns: 12,
    max_cost_usd: 1.0,
    require_approval: false,
  },
  {
    id: "tpl-fix-tests",
    name: "Run & Fix Failing Tests",
    agent: "native",
    prompt: "Run the project test suite, diagnose failing tests, and apply minimal fixes.",
    max_turns: 20,
    max_cost_usd: 2.0,
    require_approval: true,
  },
];

function cloneDefaults(): JobTemplate[] {
  return DEFAULT_TEMPLATES.map((t) => ({ ...t }));
}

export function isValidTemplate(value: unknown): value is JobTemplate {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  if (typeof v.id !== "string" || v.id.trim().length === 0) return false;
  if (typeof v.name !== "string" || v.name.trim().length === 0) return false;
  if (typeof v.prompt !== "string" || v.prompt.trim().length === 0) return false;
  if (typeof v.agent !== "string" || !(VALID_AGENTS as readonly string[]).includes(v.agent)) {
    return false;
  }
  if (v.max_turns !== undefined && v.max_turns !== null) {
    if (typeof v.max_turns !== "number" || !Number.isInteger(v.max_turns) || v.max_turns <= 0) {
      return false;
    }
  }
  if (v.max_cost_usd !== undefined && v.max_cost_usd !== null) {
    if (typeof v.max_cost_usd !== "number" || !Number.isFinite(v.max_cost_usd) || v.max_cost_usd < 0) {
      return false;
    }
  }
  return true;
}

export function loadJobTemplates(storage: StorageLike): JobTemplate[] {
  try {
    const raw = storage.getItem(TEMPLATES_KEY);
    if (!raw) return cloneDefaults();
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return cloneDefaults();
    const valid = parsed.filter(isValidTemplate).map((t) => ({ ...t }));
    return valid.length > 0 ? valid : cloneDefaults();
  } catch {
    return cloneDefaults();
  }
}

export function saveJobTemplates(storage: StorageLike, templates: JobTemplate[]): void {
  storage.setItem(TEMPLATES_KEY, JSON.stringify(templates));
}

export function upsertJobTemplate(storage: StorageLike, tpl: JobTemplate): JobTemplate[] {
  if (!isValidTemplate(tpl)) {
    throw new Error("Invalid job template");
  }
  const current = loadJobTemplates(storage);
  const idx = current.findIndex((t) => t.id === tpl.id);
  const copy: JobTemplate = { ...tpl };
  if (idx >= 0) {
    current[idx] = copy;
  } else {
    current.push(copy);
  }
  saveJobTemplates(storage, current);
  return current;
}

export function mergeImportedTemplates(
  existing: readonly JobTemplate[],
  incoming: readonly unknown[],
  strategy: "skip" | "overwrite" | "rename"
): JobTemplate[] {
  const result: JobTemplate[] = existing.map((t) => ({ ...t }));
  const seenIds = new Set<string>(result.map((t) => t.id));

  for (const raw of incoming) {
    if (!isValidTemplate(raw)) continue;
    const copy: JobTemplate = { ...raw };
    if (!seenIds.has(copy.id)) {
      result.push(copy);
      seenIds.add(copy.id);
      continue;
    }
    if (strategy === "skip") {
      continue;
    }
    if (strategy === "overwrite") {
      const idx = result.findIndex((t) => t.id === copy.id);
      if (idx >= 0) {
        result[idx] = copy;
      }
      continue;
    }
    // strategy === "rename"
    let suffix = 2;
    let candidate = `${copy.id}-${suffix}`;
    while (seenIds.has(candidate)) {
      suffix += 1;
      candidate = `${copy.id}-${suffix}`;
    }
    copy.id = candidate;
    result.push(copy);
    seenIds.add(candidate);
  }
  return result;
}
