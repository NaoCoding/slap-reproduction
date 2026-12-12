// Quick check of lap.wasm outside the browser: node test_node.js
const fs = require("fs");
const path = require("path");
const { runLap } = require("./lap.js");

const bytes = fs.readFileSync(path.join(__dirname, "lap.wasm"));
(async () => {
  // correctness: Striding visits 0, 8, 16, ... and SA+RV adds 8 each step
  const mem = new WebAssembly.Memory({ initial: 640 });
  const { instance } = await WebAssembly.instantiate(bytes, { env: { mem } });
  const a = new Int32Array(mem.buffer);
  for (let i = 0; i + 8 < 8192; i += 8) a[i] = i + 8;
  console.log("chase_s(100) =", instance.exports.chase_s(100), "(expect 800)");
  for (let i = 0; i < 8192; i++) a[i] = 8 + Math.floor(Math.random() * 8000);
  console.log("sarv(100) =", instance.exports.sarv(100), "(expect 800)");
  console.log("sarv_rep(100, 5) =", instance.exports.sarv_rep(100, 5), "(expect 800)");
  await runLap(bytes, console.log);
})();
