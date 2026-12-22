#!/usr/bin/env python3
"""shopfloor: self-contained multi-language coding benchmark."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

from harness.agent import run_agent_task
from harness.client import OpenAIClient
from harness.oneshot import run_oneshot_task
from harness.report import format_comparison, format_inspect, load_run_files, summarize_run
from harness.runner import load_tasks, validate_task

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def _slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", s).strip("_")


def cmd_list(args: argparse.Namespace) -> int:
    langs = args.lang.split(",") if args.lang else None
    tasks = load_tasks(languages=langs)
    print(f"{'TASK ID':<26} {'LANG':<11} {'DIFF':<7} {'REPO':<18} TITLE")
    print("-" * 100)
    for t in tasks:
        print(f"{t.id:<26} {t.language:<11} {t.difficulty:<7} {t.source_repo:<18} {t.title}")
    print(f"\nTotal: {len(tasks)} tasks")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    langs = args.lang.split(",") if args.lang else None
    tids = args.task.split(",") if args.task else None
    tasks = load_tasks(languages=langs, task_ids=tids)
    if not tasks:
        print("No matching tasks.", file=sys.stderr)
        return 1

    all_ok = True
    for t in tasks:
        res = validate_task(t)
        status = "OK" if res["ok"] else "BROKEN"
        print(
            f"[{status:6}] {t.id:<26} ({t.language:<10}) "
            f"starter_fails={res['starter_failed']} ref_pub={res['ref_public_passed']} "
            f"ref_grade={res['ref_grade_passed']} ({res['grade_elapsed_sec']:.2f}s)"
        )
        if not res["ok"]:
            all_ok = False
            for k in ("starter_output", "ref_public_output", "ref_grade_output"):
                if res[k]:
                    print(f"  --- {k} ---\n{res[k]}")
    return 0 if all_ok else 1


def _run_mode(
    client: OpenAIClient,
    tasks: list[Any],
    mode: str,
    args: argparse.Namespace,
) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    started_at = dt.datetime.now(dt.timezone.utc).isoformat()
    results = []
    passed_count = 0

    print(f"\n=== Running {len(tasks)} tasks | model={args.model} | mode={mode} ===")
    for i, task in enumerate(tasks, 1):
        print(f"[{i}/{len(tasks)}] {task.id} ({task.language}, {task.difficulty}) ... ", end="", flush=True)
        if mode == "agent":
            rec = run_agent_task(
                client,
                task,
                max_turns=args.max_turns,
                keep_transcript=not args.no_transcript,
            )
        else:
            rec = run_oneshot_task(
                client,
                task,
                keep_transcript=not args.no_transcript,
            )
        results.append(rec)
        if rec["passed"]:
            passed_count += 1
        mark = "PASS" if rec["passed"] else f"FAIL[{rec.get('failure_mode', 'fail')}]"
        sub_tot = int(rec.get("subtests_total") or 0)
        sub_str = f" sub={rec.get('subtests_passed', 0)}/{sub_tot}" if sub_tot > 0 else ""
        extra = f"turns={rec['turns']} tools={rec['tool_calls']} err={rec['tool_errors']}" if mode == "agent" else f"files={len(rec.get('extracted_files', []))}"
        print(f"{mark}{sub_str} | {rec['elapsed_sec']:.1f}s | {rec['tokens_per_sec']:.1f} t/s | {extra}")
        if not rec["passed"] and args.verbose:
            print("  " + (rec["grade_output"] or rec["error"]).replace("\n", "\n  ")[:800])

    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.label:
        label = args.label
    else:
        suffix_parts = []
        if args.thinking:
            suffix_parts.append(f"think={args.thinking}")
        if args.thinking_budget:
            suffix_parts.append(f"tbudget={args.thinking_budget}")
        label = f"{args.model}[{','.join(suffix_parts)}]" if suffix_parts else args.model
    out_path = RESULTS_DIR / f"{ts}_{_slug(label)}_{mode}.json"
    payload = {
        "schema_version": 2,
        "started_at": started_at,
        "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "label": label,
        "model": args.model,
        "base_url": args.base_url,
        "mode": mode,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "max_turns": args.max_turns if mode == "agent" else 1,
        "thinking": args.thinking,
        "thinking_budget": args.thinking_budget,
        "passed": passed_count,
        "total": len(results),
        "score_pct": round(100.0 * passed_count / max(1, len(results)), 2),
        "results": results,
    }
    summary = summarize_run(payload)
    payload["weighted_passed"] = summary["weighted_passed"]
    payload["weighted_total"] = summary["weighted_total"]
    payload["weighted_score_pct"] = round(summary["weighted_pct"], 2)
    payload["subtest_score_pct"] = round(summary["subtest_pct"], 2)
    payload["completion_tokens"] = summary["completion_tokens"]
    payload["tok_per_solved"] = round(summary["tok_per_solved"], 1)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nScore: {passed_count}/{len(results)} ({payload['score_pct']:.1f}%) "
        f"| Weighted: {payload['weighted_score_pct']:.1f}% "
        f"| Subtest: {payload['subtest_score_pct']:.1f}% -> {out_path}"
    )
    return out_path


def cmd_run(args: argparse.Namespace) -> int:
    langs = args.lang.split(",") if args.lang else None
    tids = args.task.split(",") if args.task else None
    tasks = load_tasks(languages=langs, task_ids=tids)
    if not tasks:
        print("No matching tasks.", file=sys.stderr)
        return 1

    extra_body: dict[str, Any] = json.loads(args.extra_body) if args.extra_body else {}
    if args.thinking:
        if args.thinking == "off":
            extra_body.setdefault("reasoning_effort", "none")
            ctk = dict(extra_body.get("chat_template_kwargs") or {})
            ctk.setdefault("enable_thinking", False)
            extra_body["chat_template_kwargs"] = ctk
        else:
            extra_body.setdefault("reasoning_effort", args.thinking)
    if args.thinking_budget is not None and args.thinking_budget > 0:
        extra_body.setdefault("thinking_token_budget", args.thinking_budget)

    client = OpenAIClient(
        base_url=args.base_url,
        model=args.model,
        api_key=args.api_key,
        timeout=args.timeout,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        extra_body=extra_body or None,
    )

    modes = ["oneshot", "agent"] if args.mode == "both" else [args.mode]
    out_paths = [_run_mode(client, tasks, m, args) for m in modes]

    if len(out_paths) > 0:
        print("\n" + format_comparison(load_run_files(out_paths), markdown=False))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    if args.files:
        paths = [Path(f) for f in args.files]
    else:
        paths = sorted(RESULTS_DIR.glob("*.json"))
    if not paths:
        print(f"No result JSON files found in {RESULTS_DIR}", file=sys.stderr)
        return 1
    runs = load_run_files(paths)
    print(format_comparison(runs, markdown=args.markdown))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    if args.files:
        paths = [Path(f) for f in args.files]
    else:
        paths = sorted(RESULTS_DIR.glob("*.json"))
    if not paths:
        print(f"No result JSON files found in {RESULTS_DIR}", file=sys.stderr)
        return 1
    runs = load_run_files(paths)
    for idx, run in enumerate(runs):
        if idx > 0:
            print("\n")
        print(format_inspect(run, include_passed=args.all))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="bench.py",
        description="Self-contained multi-language coding benchmark (Python, C++17, TypeScript, Rust).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List available benchmark tasks.")
    p_list.add_argument("--lang", help="Comma-separated languages (python,cpp,typescript,rust).")
    p_list.set_defaults(func=cmd_list)

    p_val = sub.add_parser("validate", help="Verify all tasks (starter fails, reference passes).")
    p_val.add_argument("--lang", help="Comma-separated languages to validate.")
    p_val.add_argument("--task", help="Comma-separated task IDs to validate.")
    p_val.set_defaults(func=cmd_validate)

    p_run = sub.add_parser("run", help="Run the benchmark against an OpenAI-compatible endpoint.")
    p_run.add_argument("--base-url", required=True, help="OpenAI-compatible base URL (e.g. http://localhost:8000/v1).")
    p_run.add_argument("--model", required=True, help="Model name sent in the API request.")
    p_run.add_argument("--label", help="Friendly label for leaderboard output (defaults to --model).")
    p_run.add_argument("--api-key", help="Bearer token (defaults to $OPENAI_API_KEY or EMPTY).")
    p_run.add_argument("--mode", choices=["agent", "oneshot", "both"], default="agent")
    p_run.add_argument("--lang", help="Comma-separated languages (python,cpp,typescript,rust).")
    p_run.add_argument("--task", help="Comma-separated task IDs to run.")
    p_run.add_argument("--max-turns", type=int, default=12, help="Max agent turns per task (default: 12).")
    p_run.add_argument("--temperature", type=float, default=0.0)
    p_run.add_argument("--max-tokens", type=int, default=0, help="Optional completion token cap per request (0 = no cap, omit max_tokens).")
    p_run.add_argument(
        "--thinking",
        choices=["off", "none", "minimal", "low", "medium", "high", "xhigh", "max"],
        default=None,
        help="Reasoning/thinking level: 'off' (reasoning_effort=none + enable_thinking=false), 'none', 'minimal', 'low', 'medium', 'high', 'xhigh', or 'max'.",
    )
    p_run.add_argument(
        "--thinking-budget",
        type=int,
        default=None,
        help="Optional vLLM thinking_token_budget cap for reasoning tokens.",
    )
    p_run.add_argument("--timeout", type=float, default=0.0, help="Optional per-request HTTP timeout in seconds (0 = no timeout).")
    p_run.add_argument("--extra-body", help="Optional JSON object merged into each chat completions request.")
    p_run.add_argument("--no-transcript", action="store_true", help="Omit full conversation transcripts from result JSON.")
    p_run.add_argument("-v", "--verbose", action="store_true", help="Print failure details inline.")
    p_run.set_defaults(func=cmd_run)

    p_cmp = sub.add_parser("compare", help="Compare saved benchmark result JSON files.")
    p_cmp.add_argument("files", nargs="*", help="Result JSON files (defaults to all files in results/).")
    p_cmp.add_argument("--markdown", action="store_true", help="Emit Markdown-friendly symbols.")
    p_cmp.set_defaults(func=cmd_compare)

    p_ins = sub.add_parser("inspect", help="Inspect failed tasks and diagnostics from saved run JSON files.")
    p_ins.add_argument("files", nargs="*", help="Result JSON files (defaults to all files in results/).")
    p_ins.add_argument("--all", action="store_true", help="Include passed tasks as well as failed tasks.")
    p_ins.set_defaults(func=cmd_inspect)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
