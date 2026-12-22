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

export function isValidTemplate(value: unknown): value is JobTemplate {
  // TODO: implement strict validation
  return typeof value === "object" && value !== null;
}

export function loadJobTemplates(storage: StorageLike): JobTemplate[] {
  try {
    const raw = storage.getItem(TEMPLATES_KEY);
    if (!raw) return DEFAULT_TEMPLATES as JobTemplate[];  // BUG: leaks mutable references
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return DEFAULT_TEMPLATES as JobTemplate[];
    return parsed as JobTemplate[];  // BUG: does not validate items
  } catch {
    return DEFAULT_TEMPLATES as JobTemplate[];
  }
}

export function saveJobTemplates(storage: StorageLike, templates: JobTemplate[]): void {
  storage.setItem(TEMPLATES_KEY, JSON.stringify(templates));
}

export function upsertJobTemplate(storage: StorageLike, tpl: JobTemplate): JobTemplate[] {
  void storage;
  void tpl;
  throw new Error("not implemented");
}

export function mergeImportedTemplates(
  existing: readonly JobTemplate[],
  incoming: readonly unknown[],
  strategy: "skip" | "overwrite" | "rename"
): JobTemplate[] {
  void existing;
  void incoming;
  void strategy;
  throw new Error("not implemented");
}
