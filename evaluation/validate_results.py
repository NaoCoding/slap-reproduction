"""Validate one or more session directories before analysis."""

import argparse
import csv
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .common import COLUMNS, HARDWARE, METADATA_FIELDS, SUITES, TEXT_FIELDS
from .common import report_error, suite_of, valid_id


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_metadata(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(data, dict) and METADATA_FIELDS <= data.keys(), "missing metadata fields")
    for key in ("device_id", "session_id"):
        require(valid_id(data[key]), f"invalid {key}")
    require(data["source"] in ("measured", "synthetic"), "invalid source")
    for key in (*TEXT_FIELDS, "os", "python_version", "experiment_timestamp"):
        value = data[key]
        require(
            (key in TEXT_FIELDS and value is None) or
            (isinstance(value, str) and bool(value.strip())), f"invalid {key}",
        )
    time = datetime.fromisoformat(data["experiment_timestamp"])
    require(time.utcoffset() == timedelta(0), "experiment timestamp must use UTC")
    ram = data["ram_bytes"]
    require(ram is None or (type(ram) is int and ram > 0), "invalid RAM")
    commit = data["git_commit"]
    require(
        commit is None or (isinstance(commit, str) and
                           re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", commit)),
        "invalid Git commit",
    )
    repeats = data.get("planned_repeats")
    require(type(repeats) is int and repeats > 0, "invalid planned_repeats")
    require(data.get("suite", "python") in SUITES, "unknown suite")
    return data


def read_rows(path, metadata):
    benchmarks = suite_of(metadata)
    seen = set()
    rows = []
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames
        require(fields and len(fields) == len(COLUMNS) and set(fields) == set(COLUMNS),
                "CSV header does not match the required columns")
        for row in reader:
            try:
                require(None not in row and None not in row.values(), "wrong number of fields")
                for key in ("session_id", "device_id", "source"):
                    require(row[key] == metadata[key], f"{key} differs from metadata")
                name = row["benchmark"]
                require(name in benchmarks and row["benchmark_version"] == benchmarks[name],
                        "unknown benchmark or unsupported version")
                require(row["unit"] == "ns", "unit must be ns")
                for key in ("repeat", "duration_ns", "exit_status"):
                    require(re.fullmatch(r"-?[0-9]+", row[key]), f"invalid integer {key}")
                    row[key] = int(row[key])
                require(1 <= row["repeat"] <= metadata["planned_repeats"], "repeat out of range")
                require(row["duration_ns"] > 0, "duration must be positive")
                require((row["exit_status"] != 0) == bool(row["error"].strip()),
                        "exit status and error disagree")
                key = (name, row["repeat"])
                require(key not in seen, "duplicate benchmark repeat")
                seen.add(key)
            except ValueError as error:
                raise ValueError(f"raw.csv line {reader.line_num}: {error}") from error
            rows.append(row)
    require(len(rows) == len(benchmarks) * metadata["planned_repeats"],
            "missing benchmark attempts")
    return rows


def validate(directories):
    rows = []
    sessions = {}
    hardware = {}
    sources = set()
    suites = set()
    for directory in directories:
        try:
            metadata = read_metadata(directory / "metadata.json")
            session = metadata["session_id"]
            require(session not in sessions, "duplicate session ID")
            source = metadata["source"]
            sources.add(source)
            require(len(sources) == 1, "analyze synthetic and measured sessions separately")
            suites.add(metadata.get("suite", "python"))
            require(len(suites) == 1, "analyze different benchmark suites separately")
            device = metadata["device_id"]
            known = hardware.setdefault(device, {})
            for key in (*HARDWARE, "os"):
                value = metadata[key]
                if value is not None:
                    require(known.setdefault(key, value) == value, f"device mismatch in {key}")
            rows.extend(read_rows(directory / "raw.csv", metadata))
            sessions[session] = metadata
        except (OSError, ValueError, csv.Error) as error:
            raise ValueError(f"{directory}: {error}") from error
    return rows, sessions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="+", type=Path)
    args = parser.parse_args()
    rows, sessions = report_error(parser, lambda: validate(args.sessions))
    failures = sum(row["exit_status"] != 0 for row in rows)
    print(f"Validated {len(rows)} attempts across {len(sessions)} sessions ({failures} failed).")


if __name__ == "__main__":
    main()
