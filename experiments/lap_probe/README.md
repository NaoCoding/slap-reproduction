# Dependent-load latency probe (`lap_probe`)

A small, benign user-space experiment related to
[SLAP](https://predictors.fail/) Section 4.1. It times a chain of dependent
pointer-chasing loads over a 64 MiB buffer in two address orders:

- `stride` — a constant stride the core can learn to predict;
- `random` — a single-cycle random permutation it cannot.

If the strided order is faster, the core is fetching ahead of a dependent load.

## What this is and is not

This probe measures **sensitivity to address predictability**, a precondition
for Load Address Prediction. It is **not** a reproduction of the paper and does
**not** prove LAP:

- A strided-faster result is also what an ordinary stride **prefetcher**
  produces. This probe cannot separate LAP from the prefetcher; the paper needs
  a patched kernel and a kext to do that.
- No difference does **not** prove a device is unaffected.

It runs entirely in user space: no privileged instructions, no cache-flush
instructions, no disabled SIP, no attack. It only reads its own memory.

## Characterization suite (`lap_char`)

`--suite lap_char` runs 21 modes of the same binary. Each mode times
4,194,304 loads, so **per-load ns = `duration_ns` / 4,194,304** for every
`lap_char` benchmark. Each test asks whether the timing has a shape that a load
address predictor would produce and an ordinary prefetcher would not.

| # | Benchmarks | What to compare | LAP-like pattern | Prefetcher / no-predictor pattern |
|---|---|---|---|---|
| 1 | `l1_dep_stride`, `l1_dep_random` | Per-load time for 16 KiB of data held in L1. `random` is the normal load-to-use latency. | `stride` clearly **below** `random`: the next address was ready before the previous load returned. | Equal. All data is already in L1, so there is nothing to prefetch. |
| 2 | `l1_indep_*` vs `l1_dep_*` | Dependent vs independent loads over the same addresses | Only the dependent stride chain speeds up, moving toward independent-load throughput. | Dependent chains stay at load-to-use latency in both orders. |
| 3 | `train_k1` … `train_k64` | Per-load time vs run length k (random jumps between runs of k sequential lines) | Speed-up appears only after some k threshold: the predictor needs to train. | Flat in k. |
| 4 | same `train_k*` series | Break penalty ≈ (T_k − T_stride) / (4,194,304 / k), with T_stride = `l1_dep_stride` | A roughly constant penalty per break once k is long enough. The smallest k where the speed-up returns is the re-training length. | No penalty: T_k ≈ T_stride. |
| 5 | `sweep_s{64…65536}_{stride,random}` | random/stride ratio per spacing. Same 1024 addresses in both orders, so cache-set and TLB effects cancel within a pair. | Ratio > 1 that **persists across 16 KiB page boundaries** (s ≥ 16384). | Stride prefetchers usually stop at page boundaries, so the ratio falls toward 1 there. |

Tests 3 and 4 share one series. The probe cannot time single loads reliably,
so recovery is inferred from how the total time changes with break frequency.

Even if every row matches the LAP column, the conclusion is only that the timing
is *consistent with* LAP and hard to explain with a stride prefetcher. Other
mechanisms can cause similar effects, and the paper's privileged artifact is
what actually confirms LAP. Compare devices descriptively: chip, macOS version
and compiler differ together. A pre-M2 device such as an M1 is the most useful
comparison point, because the paper reports that LAP appears from M2/A15 on.

The modes only read buffers the probe allocated itself. The probe never steers
the predictor toward memory it should not read; the data-speculation and
attack parts of the paper are deliberately out of scope.

## Build and run

```sh
make
./lap_probe stride
./lap_probe random
./lap_probe l1_dep_stride      # any lap_char benchmark name
```

Each run prints one line: the nanoseconds for the timed chain. Compare the two:
`random / stride` is how much the predictable order sped the chain up.

You normally do not run it by hand. The evaluation runner repeats it and writes
a standard session bundle; see the repository README, step 1b.

## Constants (`lap_probe.c`)

- `N` — buffer slots; 16M × 4 B = 64 MiB, sized to exceed the last-level cache.
- `STRIDE` — 17 elements (68 B), one line apart, odd so the walk is one cycle.
- `LOADS` / `WARMUP` — timed and untimed dependent loads per run.

Raise `N` if a device has a last-level cache near 64 MiB.
