"""Summarize successful durations per benchmark and device session."""

import argparse
import csv
from collections import defaultdict
from math import sqrt
from pathlib import Path
from statistics import mean, median, quantiles, stdev

from scipy.stats import t

from .common import report_error
from .validate_results import validate


def describe(values):
    n = len(values)
    average = mean(values) if n else None
    sd = stdev(values) if n > 1 else None
    q1, _, q3 = quantiles(values, n=4, method="inclusive") if n > 1 else (None,) * 3
    margin = float(t.ppf(.975, n - 1)) * sd / sqrt(n) if n > 1 else None
    return {
        "sample_count": n, "mean": average, "median": median(values) if n else None,
        "std_dev": sd, "min": min(values) if n else None, "max": max(values) if n else None,
        "iqr": q3 - q1 if n > 1 else None,
        "cv_pct": 100 * sd / average if sd is not None else None,
        "mean_ci95_low": average - margin if margin is not None else None,
        "mean_ci95_high": average + margin if margin is not None else None,
    }


def groups(rows):
    buckets = defaultdict(list)
    for row in rows:
        buckets[row["benchmark"], row["device_id"], row["session_id"]].append(row)
    return sorted(buckets.items())


def summarize(rows, sessions):
    for (benchmark, device, session), attempts in groups(rows):
        values = [row["duration_ns"] for row in attempts if row["exit_status"] == 0]
        metadata = sessions[session]
        yield {
            "benchmark": benchmark, "benchmark_version": attempts[0]["benchmark_version"],
            "device_id": device, "session_id": session, "source": metadata["source"],
            "macbook_model": metadata["macbook_model"], "macos_version": metadata["macos_version"],
            "unit": "ns", "attempt_count": len(attempts), "failure_count": len(attempts) - len(values),
            **describe(values),
        }


def analyze(directories, output):
    rows, sessions = validate(directories)
    summaries = list(summarize(rows, sessions))
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report_error(parser, lambda: analyze(args.sessions, args.output))


if __name__ == "__main__":
    main()
