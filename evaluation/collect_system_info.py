"""Collect allowlisted machine metadata and a locally assigned random device ID."""

import argparse
import platform
import re
import subprocess
from pathlib import Path
from uuid import uuid4

from .common import report_error, utc_now, valid_id, write_json


def probe(*command, cwd=None):
    try:
        result = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, errors="replace",
            check=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def device_id(path):
    try:
        with path.open("x", encoding="ascii") as stream:
            stream.write(uuid4().hex + "\n")
    except FileExistsError:
        pass
    value = path.read_text(encoding="ascii").strip()
    if not valid_id(value):
        raise ValueError(f"invalid anonymous ID in {path}")
    return value


def collect(id_file):
    os_name = platform.system()
    macos = os_name == "Darwin"
    sysctl = "/usr/sbin/sysctl"
    model = probe(sysctl, "-n", "hw.model") if macos else None
    chip = probe(sysctl, "-n", "machdep.cpu.brand_string") if macos else None
    ram = probe(sysctl, "-n", "hw.memsize") if macos else None
    clang = probe("clang", "--version")
    # Keep the compiler version and omit any installation path or build annotations.
    version = re.match(r"(?:Apple )?clang version [0-9.]+", clang or "")
    repo = Path(__file__).resolve().parents[1]
    return {
        "device_id": device_id(id_file),
        "session_id": uuid4().hex,
        "source": "measured",
        "os": os_name,
        "macbook_model": model if re.fullmatch(r"(?:MacBook\w*|Mac)\d+,\d+", model or "") else None,
        "apple_silicon_chip": chip if re.fullmatch(r"Apple M\d+(?: [A-Za-z]+)?", chip or "") else None,
        "cpu_architecture": platform.machine() or None,
        "ram_bytes": int(ram) if ram and ram.isascii() and ram.isdecimal() else None,
        "macos_version": (platform.mac_ver()[0] or None) if macos else None,
        "clang_version": version.group() if version else None,
        "python_version": platform.python_version(),
        "experiment_timestamp": utc_now(),
        "git_commit": probe("git", "rev-parse", "--verify", "HEAD", cwd=repo),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--id-file", type=Path, default=Path(".device-id"))
    args = parser.parse_args()
    report_error(parser, lambda: write_json(args.output, collect(args.id_file)))


if __name__ == "__main__":
    main()
