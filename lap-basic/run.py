"""Build and run the lap-basic experiments on macOS or Windows.

Usage (from any folder):
  python run.py basic  --device a [--pad 40]   # Section 4.1-4.2, like run.sh
  python run.py layout --device a              # 64 builds, like run_layout.sh
  python run.py size   --device a              # array size sweep, like run_size.sh

On macOS, `sudo python3 run.py basic --device a` counts CPU cycles with kperf.
Results go to results/device-<device>/<kind>_<date>/ next to this file, so the
results of different devices never mix. The device letter can also come from
the LAP_DEVICE environment variable.

Compiler: $CC if set, otherwise clang, gcc or cc, whichever is found first
(Windows: MinGW-w64 gcc or clang; MSVC cl.exe is not supported).
"""

import argparse
import datetime as dt
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXE = ".exe" if os.name == "nt" else ""

S32_ITERS = [1000, 2000, 4000, 10000, 30000, 100000, 300000, 1000000]
S512_ITERS = [64, 125, 250, 1000, 3000, 10000, 30000, 100000]


def device_label(value):
    label = (value or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", label):
        raise argparse.ArgumentTypeError("device must be letters, digits or '-', for example a or b")
    return label


def output_dir(root, device, kind, pad, now):
    """Same folder names as the old shell scripts, one level below device-<x>."""
    stamp = f"{now:%Y%m%d-%H%M%S}"
    name = f"{stamp}_pad{pad}" if kind == "basic" else f"{kind}_{stamp}"
    return Path(root) / "results" / f"device-{device}" / name


def find_compiler(env=None, which=shutil.which):
    env = os.environ if env is None else env
    if env.get("CC"):
        return env["CC"]
    for name in ("clang", "gcc", "cc"):
        if which(name):
            return name
    sys.exit("No C compiler found. macOS: xcode-select --install. Windows: install MinGW-w64 "
             "(gcc) or LLVM (clang) and add it to PATH, or set CC.")


def command_output(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip()


def first_line(text):
    return text.splitlines()[0] if text else ""


def mac_info():
    def sysctl(key):
        return command_output(["sysctl", "-n", key])

    version = command_output(["sw_vers", "-productVersion"])
    build = command_output(["sw_vers", "-buildVersion"])
    return {
        "model": sysctl("hw.model"),
        "chip": sysctl("machdep.cpu.brand_string"),
        "p_cores": sysctl("hw.perflevel0.physicalcpu"),
        "e_cores": sysctl("hw.perflevel1.physicalcpu"),
        "p_l1d_bytes": sysctl("hw.perflevel0.l1dcachesize"),
        "e_l1d_bytes": sysctl("hw.perflevel1.l1dcachesize"),
        "p_l2_bytes": sysctl("hw.perflevel0.l2cachesize"),
        "e_l2_bytes": sysctl("hw.perflevel1.l2cachesize"),
        "cache_line_bytes": sysctl("hw.cachelinesize"),
        "macos": f"{version} ({build})",
    }


def windows_info():
    info = {"chip": platform.processor()}
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        info["chip"] = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except OSError:
        pass
    info["model"] = command_output(["powershell", "-NoProfile", "-Command",
                                    "(Get-CimInstance Win32_ComputerSystem).Model"])
    info["logical_cpus"] = str(os.cpu_count() or "")
    info["windows"] = f"{platform.release()} ({platform.version()})"
    return info


def machine_info(compiler, extra):
    if sys.platform == "darwin":
        info = mac_info()
    elif os.name == "nt":
        info = windows_info()
    else:
        info = {"chip": platform.processor(), "os": platform.platform()}
    info["arch"] = platform.machine()
    info["compiler"] = first_line(command_output([compiler, "--version"]))
    info.update(extra)
    info["date_utc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return info


def write_info(path, info):
    path.write_text("".join(f"{k}={v}\n" for k, v in info.items()), encoding="utf-8")


def build(compiler, source, binary, defines=()):
    cmd = [compiler, "-O3", *(f"-D{d}" for d in defines), "-o", str(binary), str(HERE / source)]
    subprocess.run(cmd, check=True)


def disassemble(binary, out_stem):
    """Save the disassembly (otool on macOS, objdump elsewhere). Optional."""
    if sys.platform == "darwin" and shutil.which("otool"):
        cmd, path = ["otool", "-tvV", str(binary)], Path(f"{out_stem}_otool.txt")
    elif shutil.which("objdump"):
        cmd, path = ["objdump", "-d", str(binary)], Path(f"{out_stem}_objdump.txt")
    else:
        return
    path.write_text(command_output(cmd) + "\n", encoding="utf-8")


def run_to(cmd, csv_path, info_path, append=False):
    mode = "a" if append else "w"
    with open(csv_path, mode, encoding="utf-8", newline="") as out, \
            open(info_path, mode, encoding="utf-8", newline="") as err:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=err, text=True, check=True)
        lines = result.stdout.splitlines(keepends=True)
        out.writelines(lines[1:] if append else lines)


def kind_basic(args, compiler, out):
    (out / "bin").mkdir()
    binary = out / "bin" / f"lap_basic{EXE}"
    build(compiler, "lap_basic.c", binary, [f"PAD={args.pad}"])
    write_info(out / "machine.txt", machine_info(compiler, {"device": args.device, "pad_nops": args.pad}))
    disassemble(binary, out / "lap_basic")
    for core in ("P", "E"):
        print(f"Running on {core}-cores...")
        run_to([str(binary), core], out / f"{core}.csv", out / f"{core}_info.txt")
    print((out / "P_info.txt").read_text(encoding="utf-8"))


def kind_layout(args, compiler, out):
    bins = out / "bin"
    bins.mkdir()
    write_info(out / "machine.txt", machine_info(compiler, {"device": args.device}))
    for pad in range(64):
        n = f"{pad:02d}"
        binary = bins / f"lap_pad{n}{EXE}"
        build(compiler, "lap_basic.c", binary, [f"PAD={pad}"])
        disassemble(binary, out / f"pad{n}")
        run_to([str(binary), "-n", "1000", "-x", "3000", "-s", "2000", "P"],
               out / f"pad{n}_P.csv", out / f"pad{n}_P_info.txt")
        run_to([str(binary), "-n", "1000", "-x", "3000", "-s", "2000", "-f", "paper", "P"],
               out / f"pad{n}_Ppaper.csv", out / f"pad{n}_Ppaper_info.txt")
        run_to([str(binary), "-n", "1000", "-x", "1000", "E"],
               out / f"pad{n}_E.csv", out / f"pad{n}_E_info.txt")
        print(f"pad {n} done")


def kind_size(args, compiler, out):
    bins = out / "bin"
    bins.mkdir()
    write_info(out / "machine.txt", machine_info(compiler, {"device": args.device}))
    builds = {
        "s32_pad00": ("lap_basic.c", ["PAD=0"]),
        "s32_pad01": ("lap_basic.c", ["PAD=1"]),
        "s512_pad00": ("lap_basic.c", ["PAD=0", "STRIDE=128"]),
        "lap_mem": ("lap_mem.c", []),
    }
    for name, (source, defines) in builds.items():
        build(compiler, source, bins / f"{name}{EXE}", defines)
        disassemble(bins / f"{name}{EXE}", out / name)
    header = "core,iters,experiment,rep,value\n"
    for core in ("P", "E"):
        for name in ("s32_pad00", "s32_pad01", "s512_pad00"):
            iters = S512_ITERS if name.startswith("s512") else S32_ITERS
            csv_path, info_path = out / f"{name}_{core}.csv", out / f"{name}_{core}_info.txt"
            csv_path.write_text(header, encoding="utf-8")
            info_path.write_text("", encoding="utf-8")
            for _ in range(3):
                for n in iters:
                    run_to([str(bins / f"{name}{EXE}"), "-n", str(n), "-x", str(n), core],
                           csv_path, info_path, append=True)
            print(f"{name} {core} done")
        csv_path, info_path = out / f"mem_{core}.csv", out / f"mem_{core}_info.txt"
        csv_path.write_text(header, encoding="utf-8")
        info_path.write_text("", encoding="utf-8")
        for _ in range(3):
            run_to([str(bins / f"lap_mem{EXE}"), "-r", "21", core, *map(str, S32_ITERS)],
                   csv_path, info_path, append=True)
        print(f"lap_mem {core} done")


KINDS = {"basic": kind_basic, "layout": kind_layout, "size": kind_size}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=KINDS)
    parser.add_argument("--device", type=device_label, default=os.environ.get("LAP_DEVICE"),
                        help="device letter, for example a (or set LAP_DEVICE)")
    parser.add_argument("--pad", type=int, default=int(os.environ.get("PAD", "0")),
                        help="nops in front of the code (basic only)")
    args = parser.parse_args(argv)
    if not args.device:
        parser.error("--device is required (for example --device a)")
    if not 0 <= args.pad <= 4096:
        parser.error("--pad must be between 0 and 4096")

    compiler = find_compiler()
    out = output_dir(HERE, args.device, args.kind, args.pad, dt.datetime.now())
    out.mkdir(parents=True)
    KINDS[args.kind](args, compiler, out)
    if os.environ.get("SUDO_USER") and hasattr(os, "chown"):
        subprocess.run(["chown", "-R", os.environ["SUDO_USER"], str(HERE / "results")], check=False)
    print(f"Done. Results are in {out}")


if __name__ == "__main__":
    main()
