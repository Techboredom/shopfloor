"""Leaderboard, failure-mode breakdown, subtest scoring, and run inspection."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from .runner import classify_failure_mode, difficulty_weight, parse_subtests


FAILURE_SHORT_TAGS: dict[str, str] = {
    "passed": "ok",
    "truncated": "trunc",
    "compile_error": "compile",
    "extract_error": "extract",
    "public_fail": "public",
    "hidden_fail": "hidden",
    "max_turns": "turns",
    "timeout": "timeout",
    "api_error": "api",
}

FAILURE_COLUMNS: list[tuple[str, str]] = [
    ("hidden_fail", "Hidden"),
    ("public_fail", "Public"),
    ("compile_error", "Compile"),
    ("truncated", "Trunc"),
    ("max_turns", "MaxTurns"),
    ("extract_error", "Extract"),
    ("timeout", "Timeout"),
    ("api_error", "API"),
]


def load_run_files(paths: list[Path]) -> list[dict[str, Any]]:
    runs = []
    for p in paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        data["_file"] = p.name
        runs.append(data)
    return runs


def _fmt_ratio(passed: int, total: int) -> str:
    if total == 0:
        return "—"
    return f"{passed}/{total}"


def _fmt_tokens(n: float) -> str:
    if n <= 0:
        return "—"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(int(round(n)))


def _task_subtests(rec: dict[str, Any]) -> tuple[int, int]:
    """Return (subtests_passed, subtests_total), backfilling older JSON runs."""
    if "subtests_passed" in rec and "subtests_total" in rec:
        return int(rec["subtests_passed"]), int(rec["subtests_total"])
    return parse_subtests(
        str(rec.get("language") or ""),
        str(rec.get("grade_output") or ""),
        bool(rec.get("passed")),
    )


def _task_subtest_ratio(rec: dict[str, Any]) -> float:
    if rec.get("passed"):
        return 1.0
    ok, tot = _task_subtests(rec)
    if tot > 0:
        return ok / tot
    return 0.0


def _task_failure_mode(rec: dict[str, Any], run: dict[str, Any]) -> str:
    if rec.get("failure_mode"):
        return str(rec["failure_mode"])
    return classify_failure_mode(
        rec,
        run_max_tokens=run.get("max_tokens"),
        run_max_turns=run.get("max_turns"),
    )


def summarize_run(run: dict[str, Any]) -> dict[str, Any]:
    """Compute aggregate scoring metrics for a single benchmark run."""
    results = run.get("results", [])
    total = len(results)
    passed = sum(1 for r in results if r.get("passed"))
    score_pct = (100.0 * passed / total) if total else 0.0

    w_passed = sum(difficulty_weight(r.get("difficulty", "easy")) for r in results if r.get("passed"))
    w_total = sum(difficulty_weight(r.get("difficulty", "easy")) for r in results)
    weighted_pct = (100.0 * w_passed / w_total) if w_total else 0.0

    sub_ratios = [_task_subtest_ratio(r) for r in results]
    subtest_pct = (100.0 * sum(sub_ratios) / len(sub_ratios)) if sub_ratios else 0.0

    comp_tokens = sum(int(r.get("completion_tokens") or 0) for r in results)
    prompt_tokens = sum(int(r.get("prompt_tokens") or 0) for r in results)
    tok_per_solved = (comp_tokens / passed) if passed > 0 else 0.0

    tok_vals = [float(r["tokens_per_sec"]) for r in results if float(r.get("tokens_per_sec") or 0) > 0]
    avg_tps = (sum(tok_vals) / len(tok_vals)) if tok_vals else 0.0
    total_sec = sum(float(r.get("elapsed_sec") or 0) for r in results)
    avg_sec = (total_sec / total) if total else 0.0
    avg_turns = (sum(int(r.get("turns") or 0) for r in results) / total) if total else 0.0
    tool_errs = sum(int(r.get("tool_errors") or 0) for r in results)

    failures: Counter[str] = Counter()
    for r in results:
        fm = _task_failure_mode(r, run)
        if fm != "passed":
            failures[fm] += 1

    return {
        "passed": passed,
        "total": total,
        "score_pct": score_pct,
        "weighted_passed": w_passed,
        "weighted_total": w_total,
        "weighted_pct": weighted_pct,
        "subtest_pct": subtest_pct,
        "completion_tokens": comp_tokens,
        "prompt_tokens": prompt_tokens,
        "tok_per_solved": tok_per_solved,
        "avg_tps": avg_tps,
        "avg_sec": avg_sec,
        "total_sec": total_sec,
        "avg_turns": avg_turns,
        "tool_errs": tool_errs,
        "failures": failures,
    }


def format_comparison(runs: list[dict[str, Any]], markdown: bool = False) -> str:
    if not runs:
        return "No benchmark result files found."

    summaries = [summarize_run(run) for run in runs]
    paired = list(zip(runs, summaries))
    paired.sort(
        key=lambda item: (
            item[1]["score_pct"],
            item[1]["weighted_pct"],
            item[1]["subtest_pct"],
            -item[1]["total_sec"],
        ),
        reverse=True,
    )
    runs_sorted = [p[0] for p in paired]
    sums_sorted = [p[1] for p in paired]

    # 1. Summary Leaderboard
    headers = [
        "Model",
        "Mode",
        "Pass",
        "Pass%",
        "Weighted",
        "Subtest%",
        "E/M/H",
        "Py/C++/TS/Rs",
        "Avg t/s",
        "Avg sec",
        "Tok/Pass",
        "Turns",
        "ToolErr",
    ]
    rows: list[list[str]] = []
    for run, s in zip(runs_sorted, sums_sorted):
        results = run.get("results", [])

        def _slice(key: str, val: str) -> str:
            sub = [r for r in results if str(r.get(key) or "").lower() == val]
            return _fmt_ratio(sum(1 for r in sub if r.get("passed")), len(sub))

        emh = f"{_slice('difficulty', 'easy')} {_slice('difficulty', 'medium')} {_slice('difficulty', 'hard')}"
        langs = " ".join([
            _slice("language", "python"),
            _slice("language", "cpp"),
            _slice("language", "typescript"),
            _slice("language", "rust"),
        ])
        label = run.get("label") or run.get("model") or run.get("_file")
        rows.append([
            str(label),
            str(run.get("mode", "?")),
            f"{s['passed']}/{s['total']}",
            f"{s['score_pct']:.1f}%",
            f"{s['weighted_pct']:.1f}% ({s['weighted_passed']}/{s['weighted_total']})",
            f"{s['subtest_pct']:.1f}%",
            emh,
            langs,
            f"{s['avg_tps']:.1f}",
            f"{s['avg_sec']:.1f}s",
            _fmt_tokens(s["tok_per_solved"]),
            f"{s['avg_turns']:.1f}",
            str(s["tool_errs"]),
        ])

    out = ["## Summary Leaderboard\n", _render_table(headers, rows, markdown)]

    # 2. Failure-Mode Breakdown
    fm_headers = ["Model", "Mode", "Failed"] + [col_title for _, col_title in FAILURE_COLUMNS] + ["Out Tokens"]
    fm_rows: list[list[str]] = []
    for run, s in zip(runs_sorted, sums_sorted):
        label = run.get("label") or run.get("model") or run.get("_file")
        failed_total = s["total"] - s["passed"]
        counts = [str(s["failures"].get(key, 0)) for key, _ in FAILURE_COLUMNS]
        fm_rows.append([
            str(label),
            str(run.get("mode", "?")),
            str(failed_total),
            *counts,
            _fmt_tokens(s["completion_tokens"]),
        ])
    out.append("\n## Failure Modes & Token Efficiency\n")
    out.append(_render_table(fm_headers, fm_rows, markdown))

    # 3. Per-Task Matrix (with failure mode + subtest score)
    all_task_ids: list[str] = []
    task_meta: dict[str, tuple[str, str]] = {}
    for run in runs_sorted:
        for r in run.get("results", []):
            tid = r["task_id"]
            if tid not in task_meta:
                all_task_ids.append(tid)
                task_meta[tid] = (r.get("language", ""), r.get("difficulty", ""))

    col_labels = [
        f"{r.get('label') or r.get('model')} ({r.get('mode')})" for r in runs_sorted
    ]
    m_headers = ["Task", "Lang", "Diff"] + col_labels
    m_rows: list[list[str]] = []
    for tid in all_task_ids:
        lang, diff = task_meta[tid]
        row = [tid, lang, diff]
        for run in runs_sorted:
            match = next((r for r in run.get("results", []) if r["task_id"] == tid), None)
            if match is None:
                row.append("—")
            elif match.get("passed"):
                mark = "PASS" if not markdown else "✅"
                row.append(f"{mark} ({match.get('elapsed_sec', 0):.1f}s)")
            else:
                mark = "FAIL" if not markdown else "❌"
                fm = _task_failure_mode(match, run)
                tag = FAILURE_SHORT_TAGS.get(fm, fm)
                ok, tot = _task_subtests(match)
                sub_txt = f" {ok}/{tot}" if tot > 0 else ""
                row.append(f"{mark}[{tag}{sub_txt}] ({match.get('elapsed_sec', 0):.1f}s)")
        m_rows.append(row)

    out.append("\n## Per-Task Matrix\n")
    out.append(_render_table(m_headers, m_rows, markdown))
    return "\n".join(out)


def format_inspect(run: dict[str, Any], include_passed: bool = False) -> str:
    """Format a concise diagnostic report of failed (or all) tasks in a run."""
    s = summarize_run(run)
    label = run.get("label") or run.get("model") or run.get("_file")
    lines = [
        f"=== Inspect: {label} ({run.get('mode')}) | {run.get('_file', '')} ===",
        (
            f"Pass: {s['passed']}/{s['total']} ({s['score_pct']:.1f}%) | "
            f"Weighted: {s['weighted_pct']:.1f}% ({s['weighted_passed']}/{s['weighted_total']}) | "
            f"Subtest: {s['subtest_pct']:.1f}% | "
            f"Tok/Pass: {_fmt_tokens(s['tok_per_solved'])} | "
            f"Avg t/s: {s['avg_tps']:.1f}"
        ),
        "",
    ]
    for r in run.get("results", []):
        passed = bool(r.get("passed"))
        if passed and not include_passed:
            continue
        fm = _task_failure_mode(r, run)
        ok, tot = _task_subtests(r)
        sub_str = f"{ok}/{tot}" if tot > 0 else "0/?"
        status = "PASS" if passed else f"FAIL ({fm}, subtests={sub_str})"
        lines.append(
            f"- {r['task_id']} [{r.get('language')}, {r.get('difficulty')}] -> {status} "
            f"| {r.get('elapsed_sec', 0):.1f}s | {r.get('completion_tokens', 0)} out tok "
            f"| turns={r.get('turns', 1)}"
            + (f" | peak_ctx={r['peak_request_tokens']}" if r.get("peak_request_tokens") else "")
            + (f" | trunc_turns={r['truncated_turns']}" if r.get("truncated_turns") else "")
        )
        if not passed:
            detail = (r.get("grade_output") or r.get("error") or "").strip()
            if detail:
                snippet = "\n".join("    " + ln for ln in detail.splitlines()[:14])
                lines.append(snippet)
            lines.append("")
    return "\n".join(lines).rstrip()


def _render_table(headers: list[str], rows: list[list[str]], markdown: bool) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt_row(cols: list[str]) -> str:
        padded = [cols[i].ljust(widths[i]) for i in range(len(cols))]
        return "| " + " | ".join(padded) + " |"

    sep = "| " + " | ".join("-" * w for w in widths) + " |"
    lines = [fmt_row(headers), sep] + [fmt_row(r) for r in rows]
    return "\n".join(lines)
