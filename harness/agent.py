"""Multi-turn tool-calling agent evaluator."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any

from .client import OpenAIClient
from .runner import (
    Task,
    classify_failure_mode,
    grade_workspace,
    parse_subtests,
    prepare_workspace,
    run_in_workspace,
)


AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List all files in the task workspace.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file from the task workspace with 1-based line numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path inside the workspace."},
                    "start_line": {"type": "integer", "description": "Optional 1-based start line."},
                    "end_line": {"type": "integer", "description": "Optional 1-based end line (inclusive)."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace an exact substring in an existing file. old_text must match uniquely.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path inside the workspace."},
                    "old_text": {"type": "string", "description": "Exact existing text to replace."},
                    "new_text": {"type": "string", "description": "Replacement text."},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write full contents to a file inside the workspace (creates or overwrites).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path inside the workspace."},
                    "content": {"type": "string", "description": "Full file content."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a regex or literal string across files in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Regular expression or text to search for."},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_tests",
            "description": "Run the public test suite for this task and inspect output.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Call when all required fixes/features are implemented and verified.",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "Brief summary of changes made."},
                },
                "required": ["summary"],
            },
        },
    },
]


SYSTEM_PROMPT = """You are a senior software engineer solving a coding task in an isolated workspace.
Use the provided tools to inspect the codebase, edit the target file(s), and run the public tests.
Requirements:
- Read the existing code carefully before editing.
- Make clean, minimal, idiomatic edits that satisfy every requirement in the prompt (including edge cases not covered by the public smoke tests).
- Run `run_tests` to verify your changes compile and pass before calling `finish`.
- Do not modify test files to bypass assertions; only fix/implement the target source files."""


def _safe_path(workdir: Path, rel_path: str) -> Path:
    resolved_root = workdir.resolve()
    target = (resolved_root / rel_path).resolve()
    if target != resolved_root and resolved_root not in target.parents:
        raise ValueError(f"path escapes workspace: {rel_path}")
    return target


def _execute_tool(task: Task, workdir: Path, name: str, args: dict[str, Any]) -> tuple[str, bool, bool]:
    """Returns (tool_output, is_error, should_finish)."""
    try:
        if name == "list_files":
            rels = []
            for root, _dirs, files in os.walk(workdir):
                for fn in sorted(files):
                    p = Path(root) / fn
                    rels.append(str(p.relative_to(workdir)))
            return "\n".join(sorted(rels)) or "(empty)", False, False

        if name == "read_file":
            p = _safe_path(workdir, str(args["path"]))
            if not p.is_file():
                return f"ERROR: file not found: {args['path']}", True, False
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            start = max(1, int(args.get("start_line") or 1))
            end = min(len(lines), int(args.get("end_line") or len(lines)))
            numbered = [f"{i}: {lines[i - 1]}" for i in range(start, end + 1)]
            out = "\n".join(numbered)
            if len(out) > 24000:
                out = out[:24000] + "\n... [truncated]"
            return out, False, False

        if name == "edit_file":
            p = _safe_path(workdir, str(args["path"]))
            if not p.is_file():
                return f"ERROR: file not found: {args['path']}", True, False
            old_text = str(args["old_text"])
            new_text = str(args["new_text"])
            src = p.read_text(encoding="utf-8")
            count = src.count(old_text)
            if count == 0:
                return f"ERROR: old_text not found in {args['path']}", True, False
            if count > 1:
                return f"ERROR: old_text matched {count} times in {args['path']}; include more context.", True, False
            p.write_text(src.replace(old_text, new_text, 1), encoding="utf-8")
            return f"OK: edited {args['path']}", False, False

        if name == "write_file":
            p = _safe_path(workdir, str(args["path"]))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(args["content"]), encoding="utf-8")
            return f"OK: wrote {args['path']} ({len(str(args['content']))} chars)", False, False

        if name == "search_files":
            pat = re.compile(str(args["pattern"]))
            hits: list[str] = []
            for root, _dirs, files in os.walk(workdir):
                for fn in sorted(files):
                    p = Path(root) / fn
                    rel = p.relative_to(workdir)
                    try:
                        for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                            if pat.search(line):
                                hits.append(f"{rel}:{lineno}: {line}")
                                if len(hits) >= 80:
                                    break
                    except Exception:
                        continue
            return "\n".join(hits) if hits else "(no matches)", False, False

        if name == "run_tests":
            res = run_in_workspace(task, workdir, task.public_test_cmd)
            status = "PASSED" if res.passed else f"FAILED (exit {res.returncode})"
            return f"{status} in {res.elapsed_sec:.2f}s\n{res.combined_output(6000)}", False, False

        if name == "finish":
            return f"Finished: {args.get('summary', '')}", False, True

        return f"ERROR: unknown tool '{name}'", True, False
    except Exception as exc:
        return f"ERROR: {type(exc).__name__}: {exc}", True, False


def run_agent_task(
    client: OpenAIClient,
    task: Task,
    max_turns: int = 12,
    keep_transcript: bool = True,
) -> dict[str, Any]:
    workdir = prepare_workspace(task)
    t0 = time.monotonic()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Task: {task.title} ({task.language}, {task.difficulty})\n"
                f"Target file(s): {', '.join(task.target_files)}\n\n"
                f"{task.prompt}"
            ),
        },
    ]

    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_llm_sec = 0.0
    turns = 0
    tool_calls_total = 0
    tool_errors = 0
    error_msg = ""
    finished_normally = False
    finish_reasons: list[str] = []
    truncated_turns = 0
    peak_request_tokens = 0
    reasoning_chars = 0

    try:
        for turn in range(1, max_turns + 1):
            turns = turn
            resp = client.chat(messages, tools=AGENT_TOOLS, tool_choice="auto")
            total_prompt_tokens += resp.prompt_tokens
            total_completion_tokens += resp.completion_tokens
            total_llm_sec += resp.elapsed_sec
            finish_reasons.append(resp.finish_reason)
            peak_request_tokens = max(peak_request_tokens, resp.total_tokens)
            reasoning_chars += len(resp.reasoning_content)
            truncated = resp.finish_reason == "length"
            if truncated:
                truncated_turns += 1

            assistant_msg: dict[str, Any] = {"role": "assistant", "content": resp.content}
            if resp.tool_calls:
                assistant_msg["tool_calls"] = resp.tool_calls
            messages.append(assistant_msg)

            if not resp.tool_calls:
                # A turn cut off by max_tokens / the context limit (often still
                # inside reasoning) is not the model choosing to stop.
                finished_normally = not truncated
                break

            done = False
            for tc in resp.tool_calls:
                tool_calls_total += 1
                fn = tc.get("function") or {}
                name = fn.get("name") or ""
                raw_args = fn.get("arguments") or "{}"
                tc_id = tc.get("id") or f"call_{turn}_{tool_calls_total}"
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    if not isinstance(parsed_args, dict):
                        raise ValueError("tool arguments must be a JSON object")
                except Exception as exc:
                    tool_errors += 1
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": f"ERROR: invalid JSON arguments for {name}: {exc}",
                    })
                    continue

                out, is_err, should_finish = _execute_tool(task, workdir, name, parsed_args)
                if is_err:
                    tool_errors += 1
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "content": out,
                })
                if should_finish:
                    done = True
                    finished_normally = True
            if done:
                break

        public_res = run_in_workspace(task, workdir, task.public_test_cmd)
        grade = grade_workspace(task, workdir)
    except Exception as exc:
        error_msg = f"{type(exc).__name__}: {exc}"
        public_res = None
        grade = None
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    elapsed = time.monotonic() - t0
    passed = bool(grade and grade.passed)
    public_passed = bool(public_res and public_res.passed) if public_res is not None else None
    raw_grade_out = grade.combined_output(6000) if grade else error_msg
    sub_passed, sub_total = parse_subtests(task.language, raw_grade_out, passed)
    tok_s = (total_completion_tokens / total_llm_sec) if total_llm_sec > 0 else 0.0

    record: dict[str, Any] = {
        "task_id": task.id,
        "title": task.title,
        "language": task.language,
        "difficulty": task.difficulty,
        "category": task.category,
        "source_repo": task.source_repo,
        "mode": "agent",
        "passed": passed,
        "public_passed": public_passed,
        "subtests_passed": sub_passed,
        "subtests_total": sub_total,
        "turns": turns,
        "finish_reason": finish_reasons[-1] if finish_reasons else "",
        "finish_reasons": finish_reasons,
        "truncated_turns": truncated_turns,
        "peak_request_tokens": peak_request_tokens,
        "reasoning_chars": reasoning_chars,
        "finished_normally": finished_normally,
        "tool_calls": tool_calls_total,
        "tool_errors": tool_errors,
        "prompt_tokens": total_prompt_tokens,
        "completion_tokens": total_completion_tokens,
        "llm_sec": round(total_llm_sec, 3),
        "elapsed_sec": round(elapsed, 3),
        "tokens_per_sec": round(tok_s, 2),
        "error": error_msg,
        "grade_returncode": grade.returncode if grade else -1,
        "grade_output": "" if passed else (grade.combined_output(3000) if grade else error_msg),
    }
    record["failure_mode"] = classify_failure_mode(record, run_max_turns=max_turns)
    if keep_transcript:
        record["messages"] = messages
    return record
