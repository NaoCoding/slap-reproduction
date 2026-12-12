#!/bin/sh
# Build lap_basic, run it on P-cores and E-cores, save results.
# Run with:  sh run.sh        (timer = mach_absolute_time)
#      or:   sudo sh run.sh   (timer = kperf cycles, like the paper)
# PAD=40 sh run.sh  builds with 40 nops in front of the code (see README)
set -e
cd "$(dirname "$0")"

PAD=${PAD:-0}
clang -O3 -DPAD="$PAD" -o lap_basic lap_basic.c

OUT="results/$(date +%Y%m%d-%H%M%S)_pad$PAD"
mkdir -p "$OUT"

{
    echo "model=$(sysctl -n hw.model)"
    echo "chip=$(sysctl -n machdep.cpu.brand_string)"
    echo "p_cores=$(sysctl -n hw.perflevel0.physicalcpu 2>/dev/null)"
    echo "e_cores=$(sysctl -n hw.perflevel1.physicalcpu 2>/dev/null)"
    echo "p_l1d_bytes=$(sysctl -n hw.perflevel0.l1dcachesize 2>/dev/null)"
    echo "e_l1d_bytes=$(sysctl -n hw.perflevel1.l1dcachesize 2>/dev/null)"
    echo "cache_line_bytes=$(sysctl -n hw.cachelinesize)"
    echo "macos=$(sw_vers -productVersion) ($(sw_vers -buildVersion))"
    echo "clang=$(clang --version | head -n 1)"
    echo "pad_nops=$PAD"
    echo "date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/machine.txt"
otool -tvV lap_basic > "$OUT/otool.txt"

echo "Running on P-cores..."
./lap_basic P > "$OUT/P.csv" 2> "$OUT/P_info.txt"
echo "Running on E-cores..."
./lap_basic E > "$OUT/E.csv" 2> "$OUT/E_info.txt"

if [ -n "$SUDO_USER" ]; then
    chown -R "$SUDO_USER" results lap_basic
fi

echo "Done. Results are in $OUT"
cat "$OUT/P_info.txt"
