#!/bin/sh
# LAP vs prefetcher: same loops as lap_basic, but the array grows from
# "fits in L1" to "much bigger than every cache" (32 MB).
#   s32_pad00 : stride 32 B, build where P-core Striding gets the speedup
#   s32_pad01 : stride 32 B, build where P-core Striding gets no speedup
#   s512_pad00: stride 512 B, every load touches a new 128 B cache line
#   mem       : lap_mem.c, one random cycle through the whole array
#               (no prefetcher can help, shows the real memory latency)
# Each build runs on P-cores and E-cores. Every size runs 3 times (3 processes)
# and all reps go into one CSV, because the E-core clock sometimes jumps from
# 1.08 GHz to 1.4-2 GHz in the middle of a run (see ghz_start/ghz_end in the
# info files); the median of the 3 runs is not moved by one such run.
# Takes about 15 minutes.
set -e
cd "$(dirname "$0")"

OUT="results/size_$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT/bin"

{
    echo "model=$(sysctl -n hw.model)"
    echo "chip=$(sysctl -n machdep.cpu.brand_string)"
    echo "p_l1d_bytes=$(sysctl -n hw.perflevel0.l1dcachesize 2>/dev/null)"
    echo "e_l1d_bytes=$(sysctl -n hw.perflevel1.l1dcachesize 2>/dev/null)"
    echo "p_l2_bytes=$(sysctl -n hw.perflevel0.l2cachesize 2>/dev/null)"
    echo "e_l2_bytes=$(sysctl -n hw.perflevel1.l2cachesize 2>/dev/null)"
    echo "cache_line_bytes=$(sysctl -n hw.cachelinesize)"
    echo "macos=$(sw_vers -productVersion) ($(sw_vers -buildVersion))"
    echo "clang=$(clang --version | head -n 1)"
    echo "date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/machine.txt"

clang -O3 -DPAD=0 -o "$OUT/bin/s32_pad00" lap_basic.c
clang -O3 -DPAD=1 -o "$OUT/bin/s32_pad01" lap_basic.c
clang -O3 -DPAD=0 -DSTRIDE=128 -o "$OUT/bin/s512_pad00" lap_basic.c
clang -O3 -o "$OUT/bin/lap_mem" lap_mem.c
for B in s32_pad00 s32_pad01 s512_pad00 lap_mem; do
    otool -tvV "$OUT/bin/$B" > "$OUT/${B}_otool.txt"
done

# array size = iters * stride
S32_ITERS="1000 2000 4000 10000 30000 100000 300000 1000000"
S512_ITERS="64 125 250 1000 3000 10000 30000 100000"

for CORE in P E; do
    for B in s32_pad00 s32_pad01 s512_pad00; do
        case $B in s512*) LIST=$S512_ITERS ;; *) LIST=$S32_ITERS ;; esac
        echo "core,iters,experiment,rep,value" > "$OUT/${B}_$CORE.csv"
        : > "$OUT/${B}_${CORE}_info.txt"
        for K in 1 2 3; do
            for N in $LIST; do
                "$OUT/bin/$B" -n "$N" -x "$N" "$CORE" 2>> "$OUT/${B}_${CORE}_info.txt" | tail -n +2 >> "$OUT/${B}_$CORE.csv"
            done
        done
        echo "$B $CORE done"
    done
    echo "core,iters,experiment,rep,value" > "$OUT/mem_$CORE.csv"
    : > "$OUT/mem_${CORE}_info.txt"
    for K in 1 2 3; do
        "$OUT/bin/lap_mem" -r 21 "$CORE" $S32_ITERS 2>> "$OUT/mem_${CORE}_info.txt" | tail -n +2 >> "$OUT/mem_$CORE.csv"
    done
    echo "lap_mem $CORE done"
done

echo "Done. Results are in $OUT"
