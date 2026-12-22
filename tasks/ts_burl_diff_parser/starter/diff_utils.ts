// Adapted from BurlIDE/web/src/components/GitDiffPane.tsx

export interface DiffReviewComment {
  id: string;
  file: string;
  line: number;
  side: "new" | "old";
  codeLine: string;
  note: string;
}

export interface DiffLine {
  kind: "meta" | "hunk" | "add" | "del" | "ctx";
  text: string;
  oldNum?: number;
  newNum?: number;
  file?: string;
}

export interface SplitRow {
  kind: "meta" | "hunk" | "pair";
  header?: string;
  file?: string;
  left?: DiffLine;
  right?: DiffLine;
}

export function formatReviewMarkdown(comments: DiffReviewComment[], summary: string): string {
  const lines: string[] = ["## Code Review Feedback", ""];
  const cleanSummary = summary.trim();
  if (cleanSummary) {
    lines.push(cleanSummary, "");
  }
  lines.push(
    "Please address the following inline diff review comments in the workspace:",
    ""
  );

  const byFile = new Map<string, DiffReviewComment[]>();
  for (const c of comments) {
    const list = byFile.get(c.file) ?? [];
    list.push(c);
    byFile.set(c.file, list);
  }

  for (const [file, items] of byFile.entries()) {
    lines.push(`### \`${file}\``);
    // BUG: does not tie-break "old" before "new" on equal line numbers
    const sorted = [...items].sort((a, b) => a.line - b.line);
    for (const item of sorted) {
      const sideLabel = item.side === "old" ? "removed/old" : "new";
      lines.push(`- **Line ${item.line}** (${sideLabel}):`);
      const trimmedCode = item.codeLine.trimEnd();
      if (trimmedCode.length > 0) {
        // BUG: only checks for 3 backticks; breaks on 4+ backticks!
        const fence = trimmedCode.includes("```") ? "````" : "```";
        lines.push(`  ${fence}`);
        lines.push(`  ${trimmedCode}`);
        lines.push(`  ${fence}`);
      }
      for (const noteLine of item.note.trim().split("\n")) {
        lines.push(`  ${noteLine}`);
      }
    }
    lines.push("");
  }

  return lines.join("\n").trim();
}

export function parseUnifiedDiff(raw: string, fallbackFile?: string | null): DiffLine[] {
  // BUG: does not normalize \r\n
  const lines = raw.split("\n");
  const out: DiffLine[] = [];
  let oldNum = 0;
  let newNum = 0;
  let currentFile: string | undefined = fallbackFile ?? undefined;

  for (const line of lines) {
    if (line.startsWith("diff --git ")) {
      const m = /^diff --git a\/(.+?) b\/(.+)$/.exec(line);
      if (m) {
        currentFile = m[2];
      }
      out.push({ kind: "meta", text: line, file: currentFile });
    } else if (line.startsWith("--- ")) {
      const pathPart = line.slice(4).trim();
      if (pathPart.startsWith("a/")) {
        currentFile = pathPart.slice(2);
      } else {
        currentFile = pathPart;  // BUG: sets "/dev/null" on new files
      }
      out.push({ kind: "meta", text: line, file: currentFile });
    } else if (line.startsWith("+++ ")) {
      const pathPart = line.slice(4).trim();
      if (pathPart.startsWith("b/")) {
        currentFile = pathPart.slice(2);
      } else if (pathPart.length > 0) {
        currentFile = pathPart;  // BUG: overwrites deleted file name with "/dev/null"
      }
      out.push({ kind: "meta", text: line, file: currentFile });
    } else if (
      line.startsWith("index ") ||
      line.startsWith("new file") ||
      line.startsWith("deleted file")
    ) {
      out.push({ kind: "meta", text: line, file: currentFile });
    } else if (line.startsWith("@@")) {
      const m = /@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      if (m) {
        oldNum = parseInt(m[1], 10);
        newNum = parseInt(m[2], 10);
      }
      out.push({ kind: "hunk", text: line, file: currentFile });
    } else if (line.startsWith("+")) {
      out.push({ kind: "add", text: line.slice(1), newNum, file: currentFile });
      newNum += 1;
    } else if (line.startsWith("-")) {
      out.push({ kind: "del", text: line.slice(1), oldNum, file: currentFile });
      oldNum += 1;
    } else if (line.startsWith(" ")) {
      out.push({ kind: "ctx", text: line.slice(1), oldNum, newNum, file: currentFile });
      oldNum += 1;
      newNum += 1;
    } else if (line.length > 0) {
      out.push({ kind: "meta", text: line, file: currentFile });
    }
  }
  return out;
}

export function buildSplitRows(parsed: DiffLine[]): SplitRow[] {
  const rows: SplitRow[] = [];
  let i = 0;
  while (i < parsed.length) {
    const line = parsed[i];
    if (line.kind === "meta" || line.kind === "hunk") {
      // BUG: drops line.file
      rows.push({ kind: line.kind, header: line.text });
      i += 1;
      continue;
    }
    if (line.kind === "ctx") {
      rows.push({ kind: "pair", left: line, right: line });
      i += 1;
      continue;
    }
    const dels: DiffLine[] = [];
    const adds: DiffLine[] = [];
    while (i < parsed.length && parsed[i].kind === "del") {
      dels.push(parsed[i]);
      i += 1;
    }
    while (i < parsed.length && parsed[i].kind === "add") {
      adds.push(parsed[i]);
      i += 1;
    }
    const max = Math.max(dels.length, adds.length);
    for (let k = 0; k < max; k++) {
      rows.push({ kind: "pair", left: dels[k], right: adds[k] });
    }
  }
  return rows;
}
