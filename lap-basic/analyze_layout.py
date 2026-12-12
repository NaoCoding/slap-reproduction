"""Summarize a run_layout.sh folder.

Usage: python analyze_layout.py results/layout_<date>

For every build (0..63 nops in front of the code) it prints the address of
the timed load of each experiment and the median time ratio to Random:
  S/R  = Striding / Random,  A/R = SA+RV / Random (A = artifact fill, Pp = paper fill)
A ratio well below 1 means that experiment was faster than Random.
Also writes layout_summary.csv in the folder.
"""

import csv
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

# Indexed 32-bit array load: otool on ARM64 (macOS) or objdump on x86-64 (Windows).
LOADS = (
    re.compile(r"^([0-9a-f]+)\s+ldr\s+w\d+, \[x\d+, x\d+, lsl #2\]"),
    # gcc turns min() in SA+RV into cmp + cmov, so the cmov load is the one counted
    re.compile(r"^\s*([0-9a-f]+):\s.*\s(?:mov|cmov\w+)\s+(?:0x[0-9a-f]+)?\(%\w+,%\w+,4\),%e\w+"),
)


def medians(path):
    v = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            v[(row["experiment"], int(row["iters"]))].append(int(row["value"]))
    return {k: statistics.median(x) for k, x in v.items()}


def timed_loads(path):
    # 6 loads in order: Random dry/timed, Striding dry/timed, SA+RV dry/timed
    addrs = [int(m.group(1), 16) for line in path.read_text(encoding="utf-8").splitlines()
             for pattern in LOADS if (m := pattern.match(line))]
    if len(addrs) != 6:
        return None
    return {"Random": addrs[1], "Striding": addrs[3], "SA+RV": addrs[5]}


def main():
    folder = Path(sys.argv[1])
    rows = []
    for p_csv in sorted(folder.glob("pad??_P.csv")):
        n = p_csv.name[3:5]
        disasm = [folder / f"pad{n}_{tool}.txt" for tool in ("otool", "objdump")]
        loads = next((timed_loads(d) for d in disasm if d.exists()), None)
        p = medians(folder / f"pad{n}_P.csv")
        pp = medians(folder / f"pad{n}_Ppaper.csv")
        e = medians(folder / f"pad{n}_E.csv")
        row = {"pad_nops": int(n)}
        for exp in ("Random", "Striding", "SA+RV"):
            row[f"pc_{exp}"] = hex(loads[exp]) if loads else ""
        for it in (1000, 3000):
            row[f"P_R_{it}"] = p[("Random", it)]
            row[f"P_S/R_{it}"] = p[("Striding", it)] / p[("Random", it)]
            row[f"P_A/R_{it}"] = p[("SA+RV", it)] / p[("Random", it)]
            row[f"P_Pp/R_{it}"] = pp[("SA+RV", it)] / pp[("Random", it)]
        row["E_S/R_1000"] = e[("Striding", 1000)] / e[("Random", 1000)]
        rows.append(row)

    keys = list(rows[0])
    with (folder / "layout_summary.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    print("pad  pc_Striding  S/R1000 S/R3000  A/R1000 A/R3000 Pp/R1000 Pp/R3000  E_S/R")
    for r in rows:
        print(f"{r['pad_nops']:3d}  {r['pc_Striding']:>11}  {r['P_S/R_1000']:.2f}    {r['P_S/R_3000']:.2f}"
              f"     {r['P_A/R_1000']:.2f}    {r['P_A/R_3000']:.2f}    {r['P_Pp/R_1000']:.2f}     {r['P_Pp/R_3000']:.2f}"
              f"     {r['E_S/R_1000']:.2f}")
    fast = [r for r in rows if r["P_S/R_1000"] < 0.5]
    print(f"\nStriding faster than Random (S/R < 0.5) at 1000 iters: {len(fast)} of {len(rows)} builds")
    for key in ("P_A/R_1000", "P_A/R_3000", "P_Pp/R_1000", "P_Pp/R_3000"):
        print(f"SA+RV faster than Random ({key} < 0.9): {sum(r[key] < 0.9 for r in rows)} of {len(rows)}")
    print(f"E-core Striding faster (S/R < 0.9): {sum(r['E_S/R_1000'] < 0.9 for r in rows)} of {len(rows)}")


if __name__ == "__main__":
    main()
