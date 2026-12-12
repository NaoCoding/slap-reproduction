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

## Build and run

```sh
make
./lap_probe stride
./lap_probe random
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
