"""Tests for lap-basic/run.py and the portable C probes (synthetic inputs only)."""

import csv
import datetime as dt
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LAP = Path(__file__).resolve().parents[1] / "lap-basic"
spec = importlib.util.spec_from_file_location("lap_run", LAP / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


def test_output_dir_keeps_old_folder_names_under_device(tmp_path):
    now = dt.datetime(2026, 12, 12, 20, 20, 57)
    assert run.output_dir(tmp_path, "a", "basic", 40, now) == \
        tmp_path / "results" / "device-a" / "20261212-202057_pad40"
    assert run.output_dir(tmp_path, "c", "layout", 0, now).name == "layout_20261212-202057"
    assert run.output_dir(tmp_path, "c", "size", 0, now).name == "size_20261212-202057"


@pytest.mark.parametrize("value", ["", "A!", "../x", "a b"])
def test_device_label_rejects_unsafe_names(value):
    with pytest.raises(Exception):
        run.device_label(value)


def test_device_label_is_lowercase():
    assert run.device_label(" B ") == "b"


def test_find_compiler_prefers_cc_then_clang():
    assert run.find_compiler({"CC": "my-cc"}, which=lambda _: None) == "my-cc"
    found = {"gcc"}
    assert run.find_compiler({}, which=lambda n: n if n in found else None) == "gcc"
    found.add("clang")
    assert run.find_compiler({}, which=lambda n: n if n in found else None) == "clang"


def test_run_to_appends_without_repeating_the_header(tmp_path):
    script = tmp_path / "fake_probe.py"
    script.write_text(
        "import sys\nprint('core,iters,experiment,rep,value')\nprint('P,10,Random,1,5')\n"
        "print('seed=1', file=sys.stderr)\n", encoding="utf-8")
    out, info = tmp_path / "x.csv", tmp_path / "x_info.txt"
    run.run_to([sys.executable, str(script)], out, info)
    run.run_to([sys.executable, str(script)], out, info, append=True)
    rows = list(csv.reader(out.open(encoding="utf-8")))
    assert rows == [["core", "iters", "experiment", "rep", "value"],
                    ["P", "10", "Random", "1", "5"], ["P", "10", "Random", "1", "5"]]
    assert info.read_text(encoding="utf-8").count("seed=1") == 2


def compiler():
    for name in ("clang", "gcc", "cc"):
        if shutil.which(name):
            return name
    return None


@pytest.mark.skipif(compiler() is None, reason="no C compiler on PATH")
def test_probes_build_and_print_the_expected_csv(tmp_path):
    cc = compiler()
    exe = ".exe" if sys.platform == "win32" else ""
    basic, mem = tmp_path / f"lap_basic{exe}", tmp_path / f"lap_mem{exe}"
    subprocess.run([cc, "-O3", "-DPAD=3", "-o", str(basic), str(LAP / "lap_basic.c")], check=True)
    subprocess.run([cc, "-O3", "-o", str(mem), str(LAP / "lap_mem.c")], check=True)

    out = subprocess.run([str(basic), "-n", "10", "-x", "20", "-s", "10", "-r", "3", "P"],
                         capture_output=True, text=True, check=True)
    rows = list(csv.DictReader(out.stdout.splitlines()))
    assert len(rows) == 2 * 3 * 3  # 2 iteration counts x 3 experiments x 3 reps
    assert {r["experiment"] for r in rows} == {"Random", "Striding", "SA+RV"}
    assert all(int(r["value"]) >= 0 for r in rows)
    info = dict(line.split("=", 1) for line in out.stderr.splitlines())
    assert info["pad_nops"] == "3" and info["stride_bytes"] == "32"
    assert float(info["ns_per_tick"]) > 0 and info["core_select"]

    out = subprocess.run([str(mem), "-r", "2", "E", "64"], capture_output=True, text=True, check=True)
    rows = list(csv.DictReader(out.stdout.splitlines()))
    assert [r["experiment"] for r in rows] == ["RandomCycle", "RandomCycle"]
