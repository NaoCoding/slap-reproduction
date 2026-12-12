"""Plot lap_basic results like Figure 3 and Figure 5 of the SLAP paper.

Usage:
  python plot.py results/<run>
      makes fig_4_1.png (Striding vs Random, P and E) and
      fig_4_2.png (SA+RV vs Random, P) in that folder
  python plot.py results/<run A> results/<run B>
      also makes fig_compare.png in run B: P-core Striding and Random
      of the two runs side by side (for example two builds)

The y axis is time in ns. With kperf the cycles are divided by the measured GHz.
"""

import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Colors that color-blind people can tell apart, plus different line styles.
STYLE = {
    "Random": dict(color="#E69F00", linestyle=":", linewidth=2.2),
    "Striding": dict(color="#0072B2", linestyle="-", linewidth=2.2),
    "SA+RV": dict(color="#009E73", linestyle="--", linewidth=2.2),
}


def read_info(path):
    info = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            info[key.strip()] = value.strip()
    return info


def load(folder, core):
    info = read_info(folder / f"{core}_info.txt")
    overhead = int(info["timer_overhead_median"])
    if info["unit"] == "cycles":
        to_ns = 1.0 / float(info["ghz_start"])
    else:
        to_ns = float(info["ns_per_tick"])
    values = defaultdict(list)
    with (folder / f"{core}.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            values[(row["experiment"], int(row["iters"]))].append(int(row["value"]))
    medians = defaultdict(dict)
    for (exp, iters), v in values.items():
        medians[exp][iters] = (statistics.median(v) - overhead) * to_ns
    return info, medians


def draw(ax, medians, experiments, title):
    for exp in experiments:
        xs = sorted(medians[exp])
        ax.plot(xs, [medians[exp][x] for x in xs], label=exp, **STYLE[exp])
    ax.set_title(title)
    ax.set_xlabel("Iterations")
    ax.set_ylabel("Time (ns)")
    ax.set_xlim(0, max(max(medians[e]) for e in experiments))
    ax.set_ylim(bottom=0)
    ax.grid(alpha=0.3)
    ax.legend()


def main():
    folder = Path(sys.argv[1])
    chip = read_info(folder / "machine.txt").get("chip", "")
    data = {core: load(folder, core) for core in ("P", "E")}

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, core in zip(axes, ("P", "E")):
        draw(ax, data[core][1], ["Striding", "Random"], f"{chip} ({core}-core)")
    fig.tight_layout()
    fig.savefig(folder / "fig_4_1.png", dpi=200)

    fig, ax = plt.subplots(figsize=(5.5, 4))
    draw(ax, data["P"][1], ["SA+RV", "Random"], f"{chip} (P-core)")
    fig.tight_layout()
    fig.savefig(folder / "fig_4_2.png", dpi=200)

    for core in ("P", "E"):
        info, medians = data[core]
        print(f"[{core}] timer={info['timer']} ghz={info['ghz_start']}/{info['ghz_end']}")
        for iters in (100, 200, 300, 500, 700, 1000):
            row = "  ".join(f"{e}={medians[e][iters]:.0f}ns" for e in ("Random", "Striding", "SA+RV"))
            print(f"  iters={iters:4d}  {row}")

    if len(sys.argv) > 2:
        other = Path(sys.argv[2])
        fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
        for ax, run in zip(axes, (folder, other)):
            draw(ax, load(run, "P")[1], ["Striding", "Random"], f"{run.name.split('_')[-1]} (P-core)")
        fig.tight_layout()
        fig.savefig(other / "fig_compare.png", dpi=200)


if __name__ == "__main__":
    main()
