#!/bin/sh
# Build lap_basic with 0..63 nops in front of the code (each nop = 4 bytes),
# so the loops sit at 64 different addresses, and run each build once.
#   P-core: 1000 and 3000 iterations, SA+RV filled both ways
#   E-core: 1000 iterations
# Run with:  sh run_layout.sh   (takes about 1-2 minutes)
set -e
cd "$(dirname "$0")"

OUT="results/layout_$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT/bin"

{
    echo "model=$(sysctl -n hw.model)"
    echo "chip=$(sysctl -n machdep.cpu.brand_string)"
    echo "macos=$(sw_vers -productVersion) ($(sw_vers -buildVersion))"
    echo "clang=$(clang --version | head -n 1)"
    echo "date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/machine.txt"

for PAD in $(seq 0 63); do
    N=$(printf "%02d" "$PAD")
    BIN="$OUT/bin/lap_pad$N"
    clang -O3 -DPAD="$PAD" -o "$BIN" lap_basic.c
    otool -tvV "$BIN" > "$OUT/pad${N}_otool.txt"
    "$BIN" -n 1000 -x 3000 -s 2000 P > "$OUT/pad${N}_P.csv" 2> "$OUT/pad${N}_P_info.txt"
    "$BIN" -n 1000 -x 3000 -s 2000 -f paper P > "$OUT/pad${N}_Ppaper.csv" 2> "$OUT/pad${N}_Ppaper_info.txt"
    "$BIN" -n 1000 -x 1000 E > "$OUT/pad${N}_E.csv" 2> "$OUT/pad${N}_E_info.txt"
    echo "pad $N done"
done

echo "Done. Results are in $OUT"
