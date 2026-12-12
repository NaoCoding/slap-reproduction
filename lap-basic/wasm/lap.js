// Random / Striding / SA+RV in WebAssembly (SLAP paper Section 4.2, Table 1).
// Used by index.html (Safari) and test_node.js.
//
// big:   one run of ITERS loads, the array grows with ITERS (1,000,000 loads
//        -> 32 MB array, much bigger than the caches). This is what the
//        paper describes for Table 1.
// small: 1000 loads over a 32 KB array (fits in L1), run 1000 times in a row,
//        so the total is also 1,000,000 loads.
// small10: the same as small but 10000 times (10,000,000 loads), because
//        Safari's timer only counts whole milliseconds.
// Each experiment: fill the array, one dry run, then TIMES timed runs.

const S = 8;            // stride in ints = 32 bytes
const PAGE_INTS = 4096; // 16 KB page, same buffer size rule as lap_basic.c
const TIMES = 11;

function writeMax(iters) {
  const pages = 1 + Math.floor((iters * S * 4) / (PAGE_INTS * 4));
  return pages * PAGE_INTS;
}

function fill(a, wm, kind) {
  a.fill(0, 0, wm);
  if (kind === "Random") {
    for (let i = 0; i < wm; i++) a[i] = Math.floor(Math.random() * wm);
  } else if (kind === "Striding") {
    for (let i = 0; i + S < wm; i += S) a[i] = i + S;
  } else {
    // SA+RV, filled like raw-loop.c: random in [S, wm)
    for (let i = 0; i < wm; i++) a[i] = S + Math.floor(Math.random() * (wm - S));
  }
}

function median(xs) {
  const s = [...xs].sort((x, y) => x - y);
  return s[Math.floor(s.length / 2)];
}

async function runLap(wasmBytes, log) {
  const mem = new WebAssembly.Memory({ initial: 640 }); // 40 MB
  const { instance } = await WebAssembly.instantiate(wasmBytes, { env: { mem } });
  const f = instance.exports;
  const a = new Int32Array(mem.buffer);
  const fn = {
    big: { Random: (n) => f.chase_r(n), Striding: (n) => f.chase_s(n), "SA+RV": (n) => f.sarv(n) },
    small: {
      Random: (n) => f.chase_r_rep(n, 1000),
      Striding: (n) => f.chase_s_rep(n, 1000),
      "SA+RV": (n) => f.sarv_rep(n, 1000),
    },
    small10: {
      Random: (n) => f.chase_r_rep(n, 10000),
      Striding: (n) => f.chase_s_rep(n, 10000),
      "SA+RV": (n) => f.sarv_rep(n, 10000),
    },
  };
  const total = { big: 1000000, small: 1000000, small10: 10000000 };
  const plan = [["big", 1000000], ["small", 1000], ["small10", 1000]];
  const results = [];
  for (const [mode, iters] of plan) {
    const wm = writeMax(iters);
    for (const kind of ["Random", "Striding", "SA+RV"]) {
      fill(a, wm, kind);
      let sink = fn[mode][kind](iters); // dry run
      const ms = [];
      for (let t = 0; t < TIMES; t++) {
        const t0 = performance.now();
        sink ^= fn[mode][kind](iters);
        ms.push(performance.now() - t0);
      }
      const r = { mode, iters, total_loads: total[mode], experiment: kind, median_ms: median(ms), ms, sink };
      results.push(r);
      log(`${mode} ${kind}: median ${r.median_ms.toFixed(2)} ms  [${ms.map((x) => x.toFixed(1)).join(", ")}]`);
    }
  }
  return results;
}

if (typeof module !== "undefined") module.exports = { runLap };
