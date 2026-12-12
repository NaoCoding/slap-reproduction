# Device D: x86 Windows `lap_char` reference session

**Role:** reference for how the probe behaves on a non-Apple x86 machine. It is
**not** a negative control for LAP. ISA, microarchitecture, OS, timer and
compiler all differ from the Apple Silicon devices, and we do not know whether
this CPU has its own address- or value-prediction features. Treat the
comparison with devices A–C as descriptive only.

## Provenance

| Field | Value |
|---|---|
| Files | `metadata-d-lap-char.json`, `raw-d-lap-char.csv` (session bundle as written by the runner), `summary-d-lap-char.csv` (`evaluation.analyze` output) |
| Origin | measured; 21 benchmarks × 30 repeats = 630 attempts, 0 failed |
| Session | `9f0f5dc4…`, 2026-12-12T03:39Z, repository commit `6164533` |
| OS / arch | Windows 10 Pro 19045, AMD64 |
| Compiler | MinGW-W64 gcc 8.1.0, `-O2 -Wall -Wextra -std=c11`. The metadata `clang_version` is null because the collector only looks for clang. |
| Not recorded | CPU model and RAM (the collector's hardware probes are macOS-only) |

Per-load ns = median `duration_ns` / 4,194,304.

## Observations (descriptive)

| Test | Result | Reading |
|---|---|---|
| 1 L1 dependent chain | stride 1.265 ns, random 1.265 ns | No difference: the reference "no effect" picture. |
| 2 independent loads | ≈ 0.355 ns in both orders, vs 1.265 ns dependent | The normal gap between independent and dependent loads. The stride chain does not move toward independent throughput. |
| 3/4 training series | k = 1…64 all 1.262–1.268 ns | Flat, so no break penalty and no training threshold. |
| 5 stride sweep | random/stride ≈ 2.9 (s=64), 3.3 (s=1024), 2.7 (s=4096), 1.6 (s=16384), 1.0 (s=65536) | Stride is faster up to 16 KiB spacing even though x86 pages are 4 KiB. See the caveat below. |

## Caveat for test 5

On this machine the 1024 sweep lines (64 KiB) do not fit in the L1 data cache,
so ordinary prefetchers and TLB/page-walk effects are active. The stride
advantage here is therefore **not** a LAP signal. It shows that test 5 alone does
not separate a predictor from a prefetcher. The page-boundary argument in the
probe README assumes 16 KiB macOS pages, and it is not a hard rule for every
prefetcher. Weight tests 1–3 more heavily when reading the Apple results.
