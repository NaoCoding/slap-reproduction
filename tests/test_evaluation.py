import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from evaluation import collect_system_info, run_benchmarks
from evaluation.analyze import describe, summarize
from evaluation.common import BENCHMARKS, COLUMNS
from evaluation.plot import PLOTS, plot_sessions
from evaluation.validate_results import validate


@pytest.fixture
def synthetic_sessions(tmp_path):
    directories = []
    for number in (1, 2):
        directory = tmp_path / f"synthetic-{number}"
        directory.mkdir()
        metadata = {
            "device_id": f"{number:02x}" * 16, "session_id": f"{number + 2:02x}" * 16,
            "source": "synthetic", "os": "Darwin", "macbook_model": "Synthetic Mac",
            "apple_silicon_chip": "Synthetic chip", "cpu_architecture": "arm64",
            "ram_bytes": None, "macos_version": "0.0", "clang_version": None,
            "python_version": "3.12.0", "git_commit": None, "planned_repeats": 3,
            "experiment_timestamp": "2000-01-01T00:00:00+00:00",
        }
        (directory / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        with (directory / "raw.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(COLUMNS)
            for name, version in BENCHMARKS.items():
                for repeat in (1, 2, 3):
                    failed = number == 2 and repeat == 2
                    writer.writerow([
                        metadata["session_id"], metadata["device_id"], "synthetic",
                        name, version, repeat, number * repeat * 1_000_000,
                        "ns", int(failed), "Synthetic failure" if failed else "",
                    ])
        directories.append(directory)
    return directories


@pytest.mark.parametrize("os_name", ["Windows", "Darwin"])
def test_metadata(tmp_path, monkeypatch, os_name):
    answers = {
        "hw.model": "Mac14,2", "machdep.cpu.brand_string": "Apple M2",
        "hw.memsize": "8589934592", "--version": "Apple clang version 16.0.0 (build)",
    }
    calls = []

    def probe(*command, **kwargs):
        calls.append(command[-1])
        return answers.get(command[-1])

    monkeypatch.setattr(collect_system_info.platform, "system", lambda: os_name)
    monkeypatch.setattr(collect_system_info.platform, "mac_ver", lambda: ("15.0", (), ""))
    monkeypatch.setattr(collect_system_info, "probe", probe)
    identity = tmp_path / "device-id"
    first = collect_system_info.collect(identity)
    second = collect_system_info.collect(identity)
    assert first["device_id"] == second["device_id"]
    assert first["session_id"] != second["session_id"]
    assert first["clang_version"] == "Apple clang version 16.0.0"
    assert first["git_commit"] is None
    assert set(calls) <= set(answers) | {"HEAD"}
    assert first["macbook_model"] == ("Mac14,2" if os_name == "Darwin" else None)
    assert first["apple_silicon_chip"] == ("Apple M2" if os_name == "Darwin" else None)
    assert first["ram_bytes"] == (8589934592 if os_name == "Darwin" else None)
    assert first["macos_version"] == ("15.0" if os_name == "Darwin" else None)


@pytest.mark.parametrize(("column", "replacement", "message"), [
    ("duration_ns", "NaN", "invalid integer"),
    ("duration_ns", "", "invalid integer"),
    ("unit", "ms", "unit must be ns"),
    ("benchmark_version", "99", "unsupported version"),
    ("device_id", "bad", "differs from metadata"),
    ("repeat", "2", "duplicate benchmark repeat"),
    ("error", "unexpected error", "exit status and error disagree"),
])
def test_invalid_rows(synthetic_sessions, column, replacement, message):
    path = synthetic_sessions[0] / "raw.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    rows[1][COLUMNS.index(column)] = replacement
    with path.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows(rows)
    with pytest.raises(ValueError, match=message):
        validate(synthetic_sessions)


@pytest.mark.parametrize(("drop_header", "message"), [
    (True, "CSV header"),
    (False, "missing benchmark attempts"),
])
def test_incomplete_csv(synthetic_sessions, drop_header, message):
    path = synthetic_sessions[0] / "raw.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    remaining = lines[1:] if drop_header else lines[:-1]
    path.write_text("\n".join(remaining) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        validate(synthetic_sessions)


def test_device_consistency_and_source(synthetic_sessions):
    first, second = synthetic_sessions
    with pytest.raises(ValueError, match="duplicate session ID"):
        validate([first, first])
    path = second / "metadata.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["source"] = "measured"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="synthetic and measured"):
        validate(synthetic_sessions)
    metadata.update(source="synthetic", device_id="01" * 16, macbook_model="Different model")
    path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="device mismatch in macbook_model"):
        validate(synthetic_sessions)


def test_statistics(synthetic_sessions):
    rows, metadata = validate(synthetic_sessions)
    assert len(rows) == 18
    summary = list(summarize(rows, metadata))
    assert sum(row["failure_count"] for row in summary) == 3
    assert sorted(row["sample_count"] for row in summary) == [2, 2, 2, 3, 3, 3]
    stats = describe([1, 2, 3])
    assert stats == pytest.approx({
        "sample_count": 3, "mean": 2, "median": 2, "std_dev": 1,
        "min": 1, "max": 3, "iqr": 1, "cv_pct": 50,
        "mean_ci95_low": -0.4841377, "mean_ci95_high": 4.4841377,
    })
    assert describe([4])["mean_ci95_low"] is None
    assert describe([])["mean"] is None


def test_plot_outputs(synthetic_sessions, tmp_path):
    output = tmp_path / "figures"
    plot_sessions(synthetic_sessions, output)
    for name in BENCHMARKS:
        for kind in PLOTS:
            assert (output / f"{name}_{kind}.png").read_bytes().startswith(b"\x89PNG")
            assert b"SYNTHETIC" in (output / f"{name}_{kind}.svg").read_bytes()


def test_failed_worker_is_preserved(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stderr=b"Workload error: ValueError\n")

    metadata = collect_system_info.collect(tmp_path / "id")
    monkeypatch.setattr(run_benchmarks, "collect", lambda path: metadata)
    monkeypatch.setattr(run_benchmarks.subprocess, "run", fail)
    output = tmp_path / "session"
    assert run_benchmarks.run(output, tmp_path / "id", 1) == 1
    rows, _ = validate([output])
    assert all(row["exit_status"] == 1 and row["error"] == "Workload error: ValueError"
               for row in rows)


def test_worker_cli():
    root = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, "-m", "evaluation.run_benchmarks", "--worker", "sort_integers"],
        cwd=root, check=True,
    )


def write_lap_bundle(directory, repeats=3, suite="lap_probe", session_id="cd" * 16):
    from evaluation.common import SUITES

    directory.mkdir()
    metadata = {
        "device_id": "ab" * 16, "session_id": session_id, "source": "synthetic",
        "os": "Darwin", "macbook_model": "Synthetic Mac", "apple_silicon_chip": "Synthetic chip",
        "cpu_architecture": "arm64", "ram_bytes": None, "macos_version": "0.0",
        "clang_version": None, "python_version": "3.12.0", "git_commit": None,
        "planned_repeats": repeats, "suite": suite,
        "experiment_timestamp": "2000-01-01T00:00:00+00:00",
    }
    (directory / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    with (directory / "raw.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for name, version in SUITES[suite].items():
            for repeat in range(1, repeats + 1):
                writer.writerow([
                    metadata["session_id"], metadata["device_id"], "synthetic",
                    name, version, repeat, 1_000_000, "ns", 0, "",
                ])
    return directory


def test_lap_suite_validates(tmp_path):
    directory = write_lap_bundle(tmp_path / "lap-1")
    rows, sessions = validate([directory])
    assert len(rows) == 6
    assert {row["benchmark"] for row in rows} == {"chase_stride", "chase_random"}


def test_mixed_suites_rejected(tmp_path, synthetic_sessions):
    lap = write_lap_bundle(tmp_path / "lap-2")
    with pytest.raises(ValueError, match="different benchmark suites"):
        validate([synthetic_sessions[0], lap])


def test_probe_failure_is_preserved(tmp_path, monkeypatch):
    metadata = collect_system_info.collect(tmp_path / "id")
    monkeypatch.setattr(run_benchmarks, "collect", lambda path: metadata)
    output = tmp_path / "lap-session"
    status = run_benchmarks.run(output, tmp_path / "id", 1, "lap_probe", tmp_path / "absent")
    assert status == 1
    rows, _ = validate([output])
    assert {row["benchmark"] for row in rows} == {"chase_stride", "chase_random"}
    assert all(row["exit_status"] != 0 and row["error"].strip() for row in rows)


def test_lap_char_suite_validates(tmp_path):
    from evaluation.common import SUITES

    directory = write_lap_bundle(tmp_path / "char-1", suite="lap_char")
    rows, _ = validate([directory])
    names = {row["benchmark"] for row in rows}
    assert names == set(SUITES["lap_char"])
    assert {"l1_dep_random", "l1_indep_stride", "train_k64", "sweep_s16384_stride"} <= names
    with pytest.raises(ValueError, match="different benchmark suites"):
        validate([directory, write_lap_bundle(tmp_path / "lap-3", session_id="ef" * 16)])


def test_lap_char_probe_arguments(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command[1])
        return subprocess.CompletedProcess(command, 0, b"1234\n", b"")

    monkeypatch.setattr(run_benchmarks.subprocess, "run", fake_run)
    assert run_benchmarks.measure_probe(tmp_path / "probe", "chase_random") == (1234, 0, "")
    assert run_benchmarks.measure_probe(tmp_path / "probe", "train_k8") == (1234, 0, "")
    assert calls == ["random", "train_k8"]
