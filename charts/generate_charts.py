#!/usr/bin/env python3
"""Generate shareable dark-mode PNG leaderboard graphics for shopfloor results."""

import glob
import json
import os
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES_DIR = os.path.join(ROOT_DIR, "results")
OUT_DIR = os.path.join(ROOT_DIR, "charts")
os.makedirs(OUT_DIR, exist_ok=True)

# Dark theme palette (Tailwind Zinc + vibrant accents)
BG = "#09090b"
CARD_BG = "#111114"
BORDER = "#27272a"
GRID = "#1e1e24"
TEXT = "#f4f4f5"
MUTED = "#a1a1aa"
SUBTLE = "#71717a"
FAIL_COLOR = "#ef4444"
GOLD = "#facc15"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": BORDER,
    "axes.linewidth": 0.8,
    "text.color": TEXT,
    "xtick.color": MUTED,
    "ytick.color": TEXT,
    "figure.facecolor": BG,
    "axes.facecolor": CARD_BG,
})


def short_run_label(fn: str, d: dict) -> str:
    ts = fn[:16]
    lbl = d.get("label") or d.get("model") or fn
    tb = d.get("thinking_budget")
    if lbl.startswith("nemochonk-nano-95b-a7b"):
        if ts.startswith("20261220"):
            return "Nemochonk 95B (pre-m3)"
        if tb == 16384:
            return "Nemochonk 95B (tb=16k)"
        if tb == 32384:
            return "Nemochonk 95B (tb=32k)"
        return "Nemochonk 95B (uncapped)"
    if lbl.startswith("muse-glimmer-1.5-30b"):
        return "Muse Glimmer 30B"
    if lbl.startswith("qwen4-35b-a3b"):
        return "Qwen4 35B-A3B"
    if lbl.startswith("inkling-2-mini"):
        if tb == 4096:
            return "Inkling-2-Mini (tb=4k)"
        if tb == 8196:
            return "Inkling-2-Mini (tb=8k)"
        if tb == 16384:
            return "Inkling-2-Mini (tb=16k)"
        return "Inkling-2-Mini"
    return lbl


def run_color(short_lbl: str) -> str:
    if short_lbl.startswith("Qwen4"):
        return "#10b981"  # emerald
    if short_lbl.startswith("Muse Glimmer"):
        return "#a78bfa"  # violet
    if short_lbl == "Nemochonk 95B (tb=16k)":
        return "#f59e0b"  # amber-500
    if short_lbl == "Nemochonk 95B (tb=32k)":
        return "#fb923c"  # orange-400
    if short_lbl == "Nemochonk 95B (uncapped)":
        return "#fbbf24"  # amber-400
    if short_lbl == "Nemochonk 95B (pre-m3)":
        return "#92400e"  # amber-800
    if short_lbl == "Inkling-2-Mini (tb=16k)":
        return "#38bdf8"  # sky-400
    if short_lbl == "Inkling-2-Mini (tb=8k)":
        return "#0ea5e9"  # sky-500
    if short_lbl == "Inkling-2-Mini (tb=4k)":
        return "#0284c7"  # sky-600
    return "#94a3b8"


def fmt_time(sec: float) -> str:
    if sec < 60:
        return f"{sec:.1f}s"
    if sec < 600:
        return f"{sec / 60:.1f}m"
    return f"{sec / 60:.0f}m"


def fmt_tok(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def load_v2_runs():
    runs = []
    for p in sorted(glob.glob(os.path.join(RES_DIR, "*.json"))):
        fn = os.path.basename(p)
        with open(p) as f:
            d = json.load(f)
        if d.get("schema_version", 1) < 2:
            continue
        res = d.get("results", [])
        tot_el = sum(r.get("elapsed_sec", 0.0) for r in res)
        tot_out = sum(r.get("completion_tokens", 0) for r in res)
        avg_tps = sum(r.get("tokens_per_sec", 0.0) for r in res) / len(res) if res else 0.0
        slabel = short_run_label(fn, d)
        runs.append({
            "fn": fn,
            "mode": d.get("mode"),
            "label": slabel,
            "color": run_color(slabel),
            "passed": d.get("passed", 0),
            "total": d.get("total", 12),
            "weighted": d.get("weighted_score_pct", 0.0),
            "subtests": d.get("subtest_score_pct", 0.0),
            "elapsed": tot_el,
            "out_tokens": tot_out,
            "avg_tps": avg_tps,
            "results": res,
        })
    return runs


def make_overall_graphic(runs):
    fig = plt.figure(figsize=(18, 9.5), dpi=200)
    fig.patch.set_facecolor(BG)

    # Title banner
    fig.text(
        0.03, 0.945,
        "shopfloor · Overall Leaderboard (Time to Completion vs. Accuracy)",
        fontsize=20, fontweight="bold", color=TEXT
    )
    fig.text(
        0.03, 0.912,
        "12 real-world C++ / Python / Rust / TypeScript coding tasks · Schema v2 runs · Lower wall time & higher score is better",
        fontsize=11, color=MUTED
    )

    gs = fig.add_gridspec(1, 2, left=0.055, right=0.975, top=0.865, bottom=0.10, wspace=0.28, width_ratios=[1.05, 1.15])

    # --- Left Panel: Pareto Scatter (Total Time vs Weighted Score) ---
    ax1 = fig.add_subplot(gs[0, 0])
    ax1.set_facecolor(CARD_BG)
    ax1.grid(True, color=GRID, linestyle="--", linewidth=0.7, zorder=0)
    ax1.set_axisbelow(True)

    # Subtle 100% band
    ax1.axhspan(99.0, 101.2, color="#facc15", alpha=0.06, zorder=0)
    ax1.axhline(100.0, color=GOLD, linestyle=":", linewidth=1.0, alpha=0.45, zorder=1)

    # Custom label placements (tx, ty in data coords, ha) with clean leader lines where clustered
    placements = {
        # 100% cluster — cleanly fanned above and below with leader lines
        ("oneshot", "Muse Glimmer 30B"):         (24, 105.6, "left", True),
        ("oneshot", "Nemochonk 95B (tb=32k)"):   (96, 106.0, "left", True),
        ("agent",   "Nemochonk 95B (tb=16k)"):   (14, 96.4,  "left", True),
        ("agent",   "Nemochonk 95B (tb=32k)"):   (125, 102.6, "left", True),
        ("agent",   "Muse Glimmer 30B"):         (135, 98.2,  "left", True),
        # 96%
        ("agent",   "Nemochonk 95B (uncapped)"): (83, 95.6,  "left", False),
        # 92%
        ("oneshot", "Qwen4 35B-A3B"):            (10, 93.8,  "left", True),
        ("oneshot", "Nemochonk 95B (tb=16k)"):   (53, 91.9,  "left", False),
        ("agent",   "Nemochonk 95B (pre-m3)"):   (131, 92.2, "left", False),
        # 88%
        ("agent",   "Qwen4 35B-A3B"):            (19, 87.9,  "left", False),
        ("oneshot", "Nemochonk 95B (uncapped)"): (97, 88.0,  "left", False),
        ("oneshot", "Nemochonk 95B (pre-m3)"):   (145, 84.3, "right", True),
        ("oneshot", "Inkling-2-Mini (tb=16k)"):  (168, 86.2, "left", True),
        # <= 84%
        ("oneshot", "Inkling-2-Mini (tb=8k)"):   (40, 84.0,  "left", False),
        ("agent",   "Inkling-2-Mini (tb=16k)"):  (119, 80.0, "left", False),
        ("oneshot", "Inkling-2-Mini (tb=4k)"):   (32, 76.0,  "left", False),
        ("agent",   "Inkling-2-Mini (tb=4k)"):   (194, 74.6, "right", True),
    }

    for r in runs:
        x_min = r["elapsed"] / 60.0
        y_w = r["weighted"]
        marker = "o" if r["mode"] == "oneshot" else "s"
        is_perfect = (r["passed"] == r["total"])
        edge = GOLD if is_perfect else "#18181b"
        lw = 2.0 if is_perfect else 1.0
        size = 150 if is_perfect else 105
        ax1.scatter(
            x_min, y_w,
            s=size, c=r["color"], marker=marker,
            edgecolors=edge, linewidths=lw, zorder=4
        )
        tx, ty, ha, use_arrow = placements.get((r["mode"], r["label"]), (x_min + 6, y_w + 1, "left", False))
        tag = f"{r['label']} [{r['mode'][0].upper()}]"
        if is_perfect:
            tag = f"★ {tag}"
        arrow = dict(arrowstyle="-", color=GOLD if is_perfect else SUBTLE, lw=0.85, alpha=0.7, shrinkA=2, shrinkB=5) if use_arrow else None
        ax1.annotate(
            f"{tag}\n{r['passed']}/12 · {x_min:.0f}m",
            xy=(x_min, y_w),
            xytext=(tx, ty),
            textcoords="data",
            fontsize=7.6,
            fontweight="bold" if is_perfect else "normal",
            color=GOLD if is_perfect else TEXT,
            ha=ha,
            va="center",
            arrowprops=arrow,
            zorder=5,
        )

    ax1.set_title("Accuracy vs. Total Wall Time  (Top-Left = Best)", fontsize=12.5, fontweight="bold", pad=12, color=TEXT)
    ax1.set_xlabel("Total Suite Time (minutes, all 12 tasks)", fontsize=10, color=MUTED, labelpad=8)
    ax1.set_ylabel("Weighted Score (%)", fontsize=10, color=MUTED, labelpad=8)
    ax1.set_xlim(0, 224)
    ax1.set_ylim(68, 108.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    legend_handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=MUTED, markersize=8, label="Oneshot [O]"),
        Line2D([0], [0], marker="s", color="none", markerfacecolor=MUTED, markersize=8, label="Agent [A]"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=CARD_BG, markeredgecolor=GOLD, markeredgewidth=2, markersize=9, label="12/12 Perfect Sweep (★)"),
    ]
    ax1.legend(handles=legend_handles, loc="lower left", frameon=True, facecolor="#18181b", edgecolor=BORDER, fontsize=8.5, labelcolor=TEXT)

    # --- Right Panel: Ranked Suite Bar Chart (Split Oneshot & Agent, sorted by score desc then time asc) ---
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.set_facecolor(CARD_BG)
    ax2.grid(True, axis="x", color=GRID, linestyle="--", linewidth=0.7, zorder=0)
    ax2.set_axisbelow(True)

    # Order: Agent runs (best -> worst) then spacer then Oneshot runs (best -> worst)
    agent_runs = sorted([r for r in runs if r["mode"] == "agent"], key=lambda r: (-r["passed"], -r["weighted"], r["elapsed"]))
    oneshot_runs = sorted([r for r in runs if r["mode"] == "oneshot"], key=lambda r: (-r["passed"], -r["weighted"], r["elapsed"]))

    y_positions = []
    y_labels = []
    bar_items = []
    y = 0
    # Plot bottom-up so top of chart is Agent #1, then Oneshot #1
    ordered_groups = [("ONESHOT MODE", oneshot_runs), ("AGENT MODE", agent_runs)]
    group_headers = []
    for gname, gruns in ordered_groups:
        for r in reversed(gruns):
            y_positions.append(y)
            y_labels.append(r["label"])
            bar_items.append(r)
            y += 1
        group_headers.append((y - 0.15, gname))
        y += 0.9

    max_min = max(r["elapsed"] / 60.0 for r in runs)
    for yp, r in zip(y_positions, bar_items):
        mins = r["elapsed"] / 60.0
        is_perfect = (r["passed"] == r["total"])
        ax2.barh(
            yp, mins, height=0.66, color=r["color"],
            edgecolor=GOLD if is_perfect else "none",
            linewidth=1.5 if is_perfect else 0,
            alpha=0.92, zorder=3
        )
        star = "★ " if is_perfect else ""
        stat = f"{star}{r['passed']}/12 ({r['weighted']:.0f}%) · {mins:.1f}m · {r['avg_tps']:.0f} t/s"
        ax2.text(
            mins + 2.2, yp, stat,
            va="center", ha="left", fontsize=8.0,
            fontweight="bold" if is_perfect else "normal",
            color=GOLD if is_perfect else TEXT, zorder=4
        )

    for hy, gname in group_headers:
        ax2.text(
            0.5, hy + 0.18, gname,
            fontsize=8.5, fontweight="bold", color=MUTED, ha="left", va="bottom"
        )
        ax2.axhline(hy + 0.05, color=BORDER, linewidth=0.8, zorder=1)

    ax2.set_yticks(y_positions)
    ax2.set_yticklabels(y_labels, fontsize=8.5, color=TEXT)
    ax2.set_xlim(0, max_min * 1.46)
    ax2.set_ylim(-0.7, y - 0.1)
    ax2.set_xlabel("Total Suite Time (minutes)", fontsize=10, color=MUTED, labelpad=8)
    ax2.set_title("Suite Leaderboard (Ranked by Score, then Fastest Time)", fontsize=12.5, fontweight="bold", pad=12, color=TEXT)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    # Model family color legend at bottom
    family_patches = [
        mpatches.Patch(color="#10b981", label="Qwen4 35B-A3B"),
        mpatches.Patch(color="#f59e0b", label="Nemochonk 95B (tb=16k)"),
        mpatches.Patch(color="#fb923c", label="Nemochonk 95B (tb=32k)"),
        mpatches.Patch(color="#fbbf24", label="Nemochonk 95B (uncapped)"),
        mpatches.Patch(color="#92400e", label="Nemochonk 95B (pre-m3)"),
        mpatches.Patch(color="#a78bfa", label="Muse Glimmer 30B"),
        mpatches.Patch(color="#38bdf8", label="Inkling-2-Mini"),
    ]
    fig.legend(
        handles=family_patches, loc="lower center", ncol=7,
        frameon=False, fontsize=8.8, bbox_to_anchor=(0.5, 0.015),
        labelcolor=MUTED
    )

    out_path = os.path.join(OUT_DIR, "01_overall_suite_leaderboard.png")
    fig.savefig(out_path, dpi=200, facecolor=BG)
    plt.close(fig)
    return out_path


def make_per_task_grid(runs, target_mode: str, filename: str):
    mode_runs = [r for r in runs if r["mode"] == target_mode]
    by_task = defaultdict(list)
    task_meta = {}
    for r in mode_runs:
        for t in r["results"]:
            tid = t["task_id"]
            task_meta[tid] = (t.get("language", ""), t.get("difficulty", ""))
            by_task[tid].append({
                "label": r["label"],
                "color": r["color"],
                "passed": bool(t.get("passed")),
                "elapsed": t.get("elapsed_sec", 0.0),
                "out": t.get("completion_tokens", 0),
                "tps": t.get("tokens_per_sec", 0.0),
                "turns": t.get("turns", 1),
                "fm": t.get("failure_mode") or t.get("finish_reason") or "fail",
            })

    task_ids = sorted(by_task.keys())
    fig, axes = plt.subplots(4, 3, figsize=(21, 18.5), dpi=200)
    fig.patch.set_facecolor(BG)

    mode_title = "ONESHOT" if target_mode == "oneshot" else "AGENT (Multi-Turn)"
    fig.text(
        0.025, 0.968,
        f"shopfloor · {mode_title} Per-Task Time-to-Completion Leaderboard",
        fontsize=22, fontweight="bold", color=TEXT
    )
    fig.text(
        0.025, 0.949,
        "Ranked per task: fastest PASS at top → slowest PASS → FAIL at bottom  ·  Labels show wall time + output tokens"
        + (" + turns" if target_mode == "agent" else "")
        + "  ·  Schema v2 runs",
        fontsize=11.5, color=MUTED
    )

    diff_colors = {"easy": "#34d399", "medium": "#fbbf24", "hard": "#f87171"}

    for idx, tid in enumerate(task_ids):
        ax = axes[idx // 3][idx % 3]
        ax.set_facecolor(CARD_BG)
        for sp in ax.spines.values():
            sp.set_color(BORDER)
            sp.set_linewidth(0.9)

        lang, diff = task_meta[tid]
        entries = sorted(by_task[tid], key=lambda e: (0 if e["passed"] else 1, e["elapsed"]))

        # Smart x-axis cap so a single huge outlier (e.g. 122m truncated fail) doesn't squash all passing bars
        pass_times = [e["elapsed"] for e in entries if e["passed"]]
        all_times = [e["elapsed"] for e in entries]
        ref_max = max(pass_times) if pass_times else max(all_times)
        # Allow up to 1.25x the slowest passing run before clipping extreme fail outliers
        clip_limit = max(ref_max * 1.15, 60.0)
        if max(all_times) <= ref_max * 1.5:
            clip_limit = max(all_times)

        n = len(entries)
        ys = list(range(n - 1, -1, -1))
        for y, e in zip(ys, entries):
            val = min(e["elapsed"], clip_limit)
            clipped = e["elapsed"] > clip_limit
            is_winner = (y == n - 1 and e["passed"])
            if e["passed"]:
                bar_col = e["color"]
                alpha = 0.95 if is_winner else 0.86
                hatch = None
                edge = GOLD if is_winner else "none"
                lw = 1.6 if is_winner else 0.0
            else:
                bar_col = FAIL_COLOR
                alpha = 0.35
                hatch = "///"
                edge = FAIL_COLOR
                lw = 0.8

            ax.barh(
                y, val, height=0.66, color=bar_col, alpha=alpha,
                hatch=hatch, edgecolor=edge, linewidth=lw, zorder=3
            )

            t_str = fmt_time(e["elapsed"])
            tok_str = fmt_tok(e["out"])
            if target_mode == "agent":
                meta = f"{t_str} · {tok_str} · {e['turns']}t"
            else:
                meta = f"{t_str} · {tok_str}"

            if not e["passed"]:
                fm_short = e["fm"].replace("_error", "").replace("_fail", "")
                label_txt = f"FAIL ({fm_short}) · {t_str}"
                if clipped:
                    label_txt = f"▶ {label_txt}"
                txt_col = "#fca5a5"
            else:
                label_txt = f"{'★ ' if is_winner else ''}{meta}"
                txt_col = GOLD if is_winner else TEXT

            ax.text(
                val + clip_limit * 0.022, y, label_txt,
                va="center", ha="left", fontsize=7.8,
                fontweight="bold" if is_winner else "normal",
                color=txt_col, zorder=5
            )

        ax.set_yticks(ys)
        ax.set_yticklabels([e["label"] for e in entries], fontsize=7.9, color=TEXT)
        ax.set_xlim(0, clip_limit * 1.56)
        ax.set_ylim(-0.65, n - 0.35)
        ax.grid(True, axis="x", color=GRID, linestyle="--", linewidth=0.6, zorder=0)
        ax.set_axisbelow(True)
        ax.tick_params(axis="x", labelsize=7.5, colors=SUBTLE)
        ax.tick_params(axis="y", length=0, pad=5)

        # Format x-axis ticks nicely in s or m
        if clip_limit >= 180:
            ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x/60:.0f}m" if x > 0 else "0"))
        else:
            ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.0f}s" if x > 0 else "0"))

        ax.set_title(
            f"{tid}",
            fontsize=10.8, fontweight="bold", loc="left", pad=8, color=TEXT
        )
        # Difficulty + language pill in top-right of panel title
        ax.text(
            1.0, 1.03, f"{lang.upper()} · {diff.upper()}",
            transform=ax.transAxes, ha="right", va="bottom",
            fontsize=8.0, fontweight="bold", color=diff_colors.get(diff, MUTED)
        )

    family_patches = [
        mpatches.Patch(color="#10b981", label="Qwen4 35B-A3B"),
        mpatches.Patch(color="#f59e0b", label="Nemochonk 95B (tb=16k)"),
        mpatches.Patch(color="#fb923c", label="Nemochonk 95B (tb=32k)"),
        mpatches.Patch(color="#fbbf24", label="Nemochonk 95B (uncapped)"),
        mpatches.Patch(color="#92400e", label="Nemochonk 95B (pre-m3)"),
        mpatches.Patch(color="#a78bfa", label="Muse Glimmer 30B"),
        mpatches.Patch(color="#38bdf8", label="Inkling-2-Mini"),
        mpatches.Patch(facecolor=FAIL_COLOR, alpha=0.4, hatch="///", edgecolor=FAIL_COLOR, label="FAIL (hatched)"),
    ]
    fig.legend(
        handles=family_patches, loc="lower center", ncol=8,
        frameon=False, fontsize=9.2, bbox_to_anchor=(0.5, 0.01),
        labelcolor=MUTED
    )

    plt.subplots_adjust(left=0.115, right=0.985, top=0.915, bottom=0.055, wspace=0.52, hspace=0.34)
    out_path = os.path.join(OUT_DIR, filename)
    fig.savefig(out_path, dpi=200, facecolor=BG)
    plt.close(fig)
    return out_path


if __name__ == "__main__":
    runs = load_v2_runs()
    p1 = make_overall_graphic(runs)
    p2 = make_per_task_grid(runs, "oneshot", "02_per_task_oneshot_leaderboard.png")
    p3 = make_per_task_grid(runs, "agent", "03_per_task_agent_leaderboard.png")
    for p in (p1, p2, p3):
        print("Wrote:", p, f"({os.path.getsize(p):,} bytes)")
