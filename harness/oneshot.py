"""Single-shot prompt builder and code extractor."""

from __future__ import annotations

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


ONESHOT_SYSTEM = """You are a senior software engineer. You will be given a coding task and the starter files from a repository.
Return the COMPLETE updated content of each target file you modify inside fenced code blocks tagged with `file:<relative_path>`, for example:

```file:src/module.py
# complete updated file contents
```

Rules:
- Output the full contents of each modified target file (not partial snippets or ellipses).
- Make sure every requirement and edge case in the prompt is handled cleanly.
- Do not modify test files."""


def _strip_think_blocks(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return re.sub(r"\[THINK\].*?\[/THINK\]", "", text, flags=re.DOTALL).strip()


def extract_files_from_response(text: str, target_files: list[str]) -> dict[str, str]:
    """Extract ```file:path ... ``` blocks, with fallback for single-target tasks."""
    cleaned = _strip_think_blocks(text)
    extracted: dict[str, str] = {}

    # Primary format: ```file:path/to/file.ext
    pattern = re.compile(r"```+[ \t]*file:([^\n\r`]+)\r?\n(.*?)```+", re.DOTALL)
    for match in pattern.finditer(cleaned):
        rel = match.group(1).strip().lstrip("./")
        extracted[rel] = match.group(2)

    if extracted:
        return extracted

    # Secondary format: ```lang:path or ```path where path matches a target file
    any_fence = re.compile(r"```+([^\n\r`]*)\r?\n(.*?)```+", re.DOTALL)
    blocks = list(any_fence.finditer(cleaned))
    for match in blocks:
        header = match.group(1).strip()
        for target in target_files:
            if header == target or header.endswith(":" + target) or header.endswith(" " + target):
                extracted[target] = match.group(2)
    if extracted:
        return extracted

    # Fallback when there is a single target file: take the last non-empty code fence
    if len(target_files) == 1 and blocks:
        extracted[target_files[0]] = blocks[-1].group(2)
    return extracted


def _build_oneshot_user_prompt(task: Task, workdir: Path) -> str:
    parts = [
        f"# Task: {task.title} ({task.language}, {task.difficulty})",
        f"Target file(s) to return: {', '.join(task.target_files)}",
        "",
        task.prompt,
        "",
        "## Workspace Files",
    ]
    for root, _dirs, files in os.walk(workdir):
        for fn in sorted(files):
            p = Path(root) / fn
            rel = str(p.relative_to(workdir))
            content = p.read_text(encoding="utf-8", errors="replace")
            parts.append(f"\n### `{rel}`\n```\n{content}\n```")
    return "\n".join(parts)


def run_oneshot_task(
    client: OpenAIClient,
    task: Task,
    keep_transcript: bool = True,
) -> dict[str, Any]:
    workdir = prepare_workspace(task)
    t0 = time.monotonic()
    user_prompt = _build_oneshot_user_prompt(task, workdir)
    messages = [
        {"role": "system", "content": ONESHOT_SYSTEM},
        {"role": "user", "content": user_prompt},
    ]

    error_msg = ""
    raw_content = ""
    reasoning = ""
    finish_reason = ""
    prompt_tokens = 0
    completion_tokens = 0
    llm_sec = 0.0
    extracted_paths: list[str] = []

    try:
        resp = client.chat(messages)
        raw_content = resp.content
        reasoning = resp.reasoning_content
        finish_reason = resp.finish_reason
        prompt_tokens = resp.prompt_tokens
        completion_tokens = resp.completion_tokens
        llm_sec = resp.elapsed_sec

        files = extract_files_from_response(raw_content, task.target_files)
        if not files:
            suffix = ""
            if finish_reason == "length":
                where = "during reasoning, empty content" if not raw_content.strip() else "in content"
                suffix = (
                    f" (response truncated {where}: finish_reason=length at "
                    f"{prompt_tokens + completion_tokens} prompt+completion tokens)"
                )
            error_msg = f"No file code blocks could be extracted from model response{suffix}."
            public_res = None
            grade = None
        else:
            resolved_root = workdir.resolve()
            for rel, content in files.items():
                dest = (resolved_root / rel).resolve()
                if dest != resolved_root and resolved_root not in dest.parents:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
                extracted_paths.append(rel)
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
    tok_s = (completion_tokens / llm_sec) if llm_sec > 0 else 0.0

    record: dict[str, Any] = {
        "task_id": task.id,
        "title": task.title,
        "language": task.language,
        "difficulty": task.difficulty,
        "category": task.category,
        "source_repo": task.source_repo,
        "mode": "oneshot",
        "passed": passed,
        "public_passed": public_passed,
        "subtests_passed": sub_passed,
        "subtests_total": sub_total,
        "turns": 1,
        "finish_reason": finish_reason,
        "finished_normally": (not bool(error_msg)) and finish_reason != "length",
        "tool_calls": 0,
        "tool_errors": 0,
        "extracted_files": extracted_paths,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "peak_request_tokens": prompt_tokens + completion_tokens,
        "reasoning_chars": len(reasoning),
        "llm_sec": round(llm_sec, 3),
        "elapsed_sec": round(elapsed, 3),
        "tokens_per_sec": round(tok_s, 2),
        "error": error_msg,
        "grade_returncode": grade.returncode if grade else -1,
        "grade_output": "" if passed else (grade.combined_output(3000) if grade else error_msg),
    }
    record["failure_mode"] = classify_failure_mode(record, run_max_tokens=client.max_tokens)
    if keep_transcript:
        record["response"] = raw_content
        if not passed and reasoning:
            # Tail of the reasoning, to tell runaway loops from slow progress.
            record["reasoning_tail"] = reasoning[-4000:]
    return record
