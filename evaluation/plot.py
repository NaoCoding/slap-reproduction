"""Plot validated durations in PNG and SVG."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .analyze import groups, summarize
from .common import report_error
from .validate_results import validate

PLOTS = ("box", "distribution", "median", "variability", "confidence_interval")


def plot_sessions(directories, output):
    rows, sessions = validate(directories)
    buckets = groups(rows)
    summaries = list(summarize(rows, sessions))
    output.mkdir(parents=True)
    for benchmark in sorted({row["benchmark"] for row in rows}):
        attempts = [items for key, items in buckets if key[0] == benchmark]
        stats = [item for item in summaries if item["benchmark"] == benchmark]
        source = stats[0]["source"]
        labels = [f"{item['device_id'][:8]} / {item['session_id'][:8]}" for item in stats]
        values = [
            [row["duration_ns"] / 1e6 for row in items if row["exit_status"] == 0]
            for items in attempts
        ]
        for kind in PLOTS:
            fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
            try:
                draw(ax, kind, labels, values, attempts, stats)
                ax.set_title(f"{source.upper()} | {benchmark} | {kind.replace('_', ' ')}")
                for extension in ("png", "svg"):
                    fig.savefig(output / f"{benchmark}_{kind}.{extension}", dpi=150)
            finally:
                plt.close(fig)


def draw(ax, kind, labels, values, attempts, stats):
    successes = [index for index, vals in enumerate(values) if vals]
    if kind == "distribution":
        ax.set(xlabel="Duration (ms)", ylabel="Attempt count")
        if successes:
            ax.hist([values[i] for i in successes], bins=12, histtype="step",
                    label=[labels[i] for i in successes])
            ax.legend()
    elif kind == "variability":
        ax.set(xlabel="Repeat", ylabel="Duration (ms)")
        for label, items in zip(labels, attempts):
            ordered = sorted(items, key=lambda row: row["repeat"])
            ax.plot(
                [row["repeat"] for row in ordered],
                [row["duration_ns"] / 1e6 if row["exit_status"] == 0 else float("nan")
                 for row in ordered],
                marker="o", label=label,
            )
        ax.legend()
    else:
        ax.set(ylabel="Duration (ms)", xlabel="Device ID / session ID (prefixes)")
        ax.set_xticks(range(len(labels)), labels, rotation=20, ha="right")
        if kind == "box" and successes:
            ax.boxplot([values[i] for i in successes], positions=successes, manage_ticks=False)
        elif kind == "median":
            ax.bar(successes, [stats[i]["median"] / 1e6 for i in successes])
        elif kind == "confidence_interval":
            for index in successes:
                record = stats[index]
                average = record["mean"]
                low = record["mean_ci95_low"]
                interval = (average - low) / 1e6 if low is not None else None
                ax.errorbar(index, average / 1e6, yerr=interval, fmt="o")
            ax.set_ylabel("Mean duration (ms), 95% t interval where available")
    if not successes:
        ax.text(.5, .5, "No successful attempts", transform=ax.transAxes, ha="center")
    ax.grid(axis="y", alpha=.25)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report_error(parser, lambda: plot_sessions(args.sessions, args.output))


if __name__ == "__main__":
    main()
