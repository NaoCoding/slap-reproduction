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
from .common import BENCHMARKS, COLUMNS, report_error, write_json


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


def run(output, id_file, repeats):
    metadata = collect(id_file)
    metadata["planned_repeats"] = repeats
    output.mkdir(parents=True)
    write_json(output / "metadata.json", metadata)
    failures = 0
    with (output / "raw.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for repeat in range(1, repeats + 1):
            for name, version in BENCHMARKS.items():
                duration, status, error = measure(name)
                writer.writerow([
                    metadata["session_id"], metadata["device_id"], metadata["source"],
                    name, version, repeat, duration, "ns", status, error,
                ])
                stream.flush()
                failures += bool(status)
    print(f"Saved {repeats * len(BENCHMARKS)} attempts ({failures} failed) to {output}")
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
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    return report_error(parser, lambda: run(args.output, args.id_file, args.repeats))


if __name__ == "__main__":
    raise SystemExit(main())

