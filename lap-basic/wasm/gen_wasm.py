"""Write lap.wasm: the Random / Striding / SA+RV loops as WebAssembly.

Paper Section 4.2 (Table 1) runs the same experiments as WebAssembly in
Safari with one million iterations. No compiler is needed: this script
writes the wasm bytes directly.

Exports (memory is imported as env.mem, the array starts at address 0):
  chase_r(iters), chase_s(iters)  dep = array[dep]               (Random, Striding)
  sarv(iters)                     dep += min(array[dep], 8)      (SA+RV, S = 8 ints = 32 B)
  chase_r_rep(iters, reps), chase_s_rep(iters, reps), sarv_rep(iters, reps)
                                  the same loop run reps times, dep = 0 before each run
Random and Striding have their own copies so each has its own load address,
like the separate loops in lap_basic.c.

Usage: python gen_wasm.py   (writes lap.wasm next to this file)
"""

from pathlib import Path

S = 8  # stride in ints


def uleb(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def sleb(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if (n == 0 and not b & 0x40) or (n == -1 and b & 0x40):
            out.append(b)
            return bytes(out)
        out.append(b | 0x80)


def vec(items):
    return uleb(len(items)) + b"".join(items)


def section(sid, payload):
    return bytes([sid]) + uleb(len(payload)) + payload


def name(s):
    b = s.encode()
    return uleb(len(b)) + b


# opcodes
BLOCK, LOOP, END, BR_IF = b"\x02\x40", b"\x03\x40", b"\x0b", b"\x0d"
I32_EQZ, I32_ADD, I32_LT_S, I32_SHL, SELECT = b"\x45", b"\x6a", b"\x48", b"\x74", b"\x1b"


def get(i):
    return b"\x20" + uleb(i)


def set_(i):
    return b"\x21" + uleb(i)


def tee(i):
    return b"\x22" + uleb(i)


def const(v):
    return b"\x41" + sleb(v)


def load():
    return b"\x28" + uleb(2) + uleb(0)  # i32.load align=4 offset=0


def chase_step(dep):
    # dep = array[dep]
    return get(dep) + const(2) + I32_SHL + load() + set_(dep)


def sarv_step(dep, v):
    # dep = dep + (v < S ? v : S), v = array[dep]
    return (get(dep) + get(dep) + const(2) + I32_SHL + load() + tee(v)
            + const(S) + get(v) + const(S) + I32_LT_S + SELECT + I32_ADD + set_(dep))


def counted_loop(n, i, step):
    # for (i = 0; i < n; i++) step   (i must be 0 before)
    return (BLOCK + get(n) + I32_EQZ + BR_IF + uleb(0)
            + LOOP + step
            + get(i) + const(1) + I32_ADD + tee(i) + get(n) + I32_LT_S + BR_IF + uleb(0)
            + END + END)


def body(locals_, code):
    loc = vec([uleb(1) + b"\x7f" for _ in range(locals_)])
    payload = loc + code + END
    return uleb(len(payload)) + payload


def one_shot(kind):
    # params: iters(0); locals: dep(1) i(2) v(3)
    step = chase_step(1) if kind == "chase" else sarv_step(1, 3)
    return body(3, counted_loop(0, 2, step) + get(1))


def repeated(kind):
    # params: iters(0) reps(1); locals: dep(2) i(3) r(4) v(5)
    step = chase_step(2) if kind == "chase" else sarv_step(2, 5)
    inner = const(0) + set_(2) + const(0) + set_(3) + counted_loop(0, 3, step)
    return body(4, counted_loop(1, 4, inner) + get(2))


funcs = [
    ("chase_r", 0, one_shot("chase")),
    ("chase_s", 0, one_shot("chase")),
    ("sarv", 0, one_shot("sarv")),
    ("chase_r_rep", 1, repeated("chase")),
    ("chase_s_rep", 1, repeated("chase")),
    ("sarv_rep", 1, repeated("sarv")),
]

types = vec([b"\x60" + vec([b"\x7f"]) + vec([b"\x7f"]),
             b"\x60" + vec([b"\x7f", b"\x7f"]) + vec([b"\x7f"])])
imports = vec([name("env") + name("mem") + b"\x02" + b"\x00" + uleb(1)])
functions = vec([uleb(t) for _, t, _ in funcs])
exports = vec([name(n) + b"\x00" + uleb(i) for i, (n, _, _) in enumerate(funcs)])
code = vec([c for _, _, c in funcs])

wasm = (b"\x00asm\x01\x00\x00\x00" + section(1, types) + section(2, imports)
        + section(3, functions) + section(7, exports) + section(10, code))
out = Path(__file__).resolve().parent / "lap.wasm"
out.write_bytes(wasm)
print("wrote", out.name, len(wasm), "bytes")
