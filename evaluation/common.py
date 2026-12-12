"""Shared definitions for session bundles."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

SUITES = {
    "python": {"sort_integers": "1", "sha256_buffer": "1", "zlib_compress": "1"},
    "lap_probe": {"chase_stride": "1", "chase_random": "1"},
    # Characterization of the same probe; see experiments/lap_probe/README.md.
    "lap_char": {
        **{f"l1_{dep}_{order}": "1" for dep in ("dep", "indep") for order in ("stride", "random")},
        **{f"train_k{k}": "1" for k in (1, 2, 4, 8, 16, 32, 64)},
        **{f"sweep_s{s}_{order}": "1" for s in (64, 1024, 4096, 16384, 65536)
           for order in ("stride", "random")},
    },
}
# Suites measured by the native probe rather than Python workers.
PROBE_SUITES = ("lap_probe", "lap_char")
# Benchmark name -> probe argument where they differ.
PROBE_ARGS = {"chase_stride": "stride", "chase_random": "random"}
# Backward-compatible alias: the original Python workload suite.
BENCHMARKS = SUITES["python"]
DEFAULT_SUITE = "python"
COLUMNS = (
    "session_id", "device_id", "source", "benchmark", "benchmark_version",
    "repeat", "duration_ns", "unit", "exit_status", "error",
)
HARDWARE = ("macbook_model", "apple_silicon_chip", "cpu_architecture", "ram_bytes")
TEXT_FIELDS = (*HARDWARE[:3], "macos_version", "clang_version")
METADATA_FIELDS = {
    *TEXT_FIELDS, "ram_bytes", "python_version", "experiment_timestamp",
    "git_commit", "os", "device_id", "session_id", "source",
}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, metadata):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(metadata, stream, indent=2)
        stream.write("\n")


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def suite_of(metadata):
    """Return the benchmark registry for a session's suite (default Python)."""
    return SUITES[metadata.get("suite", DEFAULT_SUITE)]


def report_error(parser, operation):
    try:
        return operation()
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")
