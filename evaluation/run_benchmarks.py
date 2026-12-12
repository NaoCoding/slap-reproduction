"""Run fixed local Python workloads and write a session bundle."""

import argparse
import csv
import hashlib
import random
import subprocess
import sys
import zlib
from pathlib import Path
from time import perf_counter_ns

from .collect_system_info import collect
from .common import (
    COLUMNS, DEFAULT_SUITE, PROBE_ARGS, PROBE_SUITES, SUITES, report_error, write_json,
)

REPO = Path(__file__).resolve().parents[1]
DEFAULT_PROBE = REPO / "experiments" / "lap_probe" / "lap_probe"


def workload(name):
    if name == "sort_integers":
        rng = random.Random(0)
        sorted([rng.getrandbits(32) for _ in range(200_000)])
    elif name == "sha256_buffer":
        hashlib.sha256(bytes(range(256)) * 65_536).digest()
    elif name == "zlib_compress":
        zlib.compress(bytes(range(256)) * 32_768, level=6)
    else:
        raise ValueError("unknown benchmark")


def measure(name):
    start = perf_counter_ns()
    try:
        result = subprocess.run(
            [sys.executable, "-m", "evaluation.run_benchmarks", "--worker", name],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60,
            cwd=Path(__file__).resolve().parents[1],
        )
        status = result.returncode
        error = ""
        if status:
            message = result.stderr.strip()
            error = (
                message.decode("ascii")
                if message.startswith(b"Workload error: ") and message[16:].isalnum()
                else f"Worker exited with status {status}"
            )
    except subprocess.TimeoutExpired:
        status, error = 124, "Worker exceeded 60 seconds"
    except OSError as failure:
        status, error = 125, f"Worker launch failed ({type(failure).__name__})"
    return perf_counter_ns() - start, status, error


def measure_probe(binary, name):
    pattern = PROBE_ARGS.get(name, name)
    start = perf_counter_ns()
    try:
        result = subprocess.run(
            [str(binary), pattern],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180, cwd=REPO,
        )
    except subprocess.TimeoutExpired:
        return max(perf_counter_ns() - start, 1), 124, "Probe exceeded 180 seconds"
    except OSError as failure:
        return max(perf_counter_ns() - start, 1), 125, f"Probe launch failed ({type(failure).__name__})"
    wall = max(perf_counter_ns() - start, 1)
    if result.returncode:
        message = result.stderr.strip()
        error = (
            message.decode("ascii", "replace")
            if message.startswith(b"Probe error: ")
            else f"Probe exited with status {result.returncode}"
        )
        return wall, result.returncode, error
    reported = result.stdout.strip()
    if not reported.isdigit() or int(reported) <= 0:
        return wall, 126, "Probe produced no measurement"
    return int(reported), 0, ""


def run(output, id_file, repeats, suite=DEFAULT_SUITE, probe_bin=None):
    benchmarks = SUITES[suite]
    probe_bin = probe_bin or DEFAULT_PROBE
    metadata = collect(id_file)
    metadata["planned_repeats"] = repeats
    metadata["suite"] = suite
    output.mkdir(parents=True)
    write_json(output / "metadata.json", metadata)
    failures = 0
    with (output / "raw.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for repeat in range(1, repeats + 1):
            for name, version in benchmarks.items():
                if suite in PROBE_SUITES:
                    duration, status, error = measure_probe(probe_bin, name)
                else:
                    duration, status, error = measure(name)
                writer.writerow([
                    metadata["session_id"], metadata["device_id"], metadata["source"],
                    name, version, repeat, duration, "ns", status, error,
                ])
                stream.flush()
                failures += bool(status)
    print(f"Saved {repeats * len(benchmarks)} attempts ({failures} failed) to {output}")
    return int(bool(failures))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        try:
            workload(sys.argv[2])
        except Exception as error:
            print(f"Workload error: {type(error).__name__}", file=sys.stderr)
            return 1
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new session directory")
    parser.add_argument("--id-file", type=Path, default=Path(".device-id"))
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--suite", choices=sorted(SUITES), default=DEFAULT_SUITE,
                        help="benchmark suite to run (default: python)")
    parser.add_argument("--probe-bin", type=Path, default=None,
                        help="path to the compiled lap_probe binary")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    return report_error(
        parser,
        lambda: run(args.output, args.id_file, args.repeats, args.suite, args.probe_bin),
    )


if __name__ == "__main__":
    raise SystemExit(main())

