# Keel Wave 10 — 3-OS Final Performance & Arena Verification Report

**Commit**: `keellang/keel @ 00850b9` (`keel_dirty: false` on all 3 hosts)  
**Merged PRs**:
- **PR #132 (Track A — Native Arena Policy + `INV-062` Phase 1b)**: Opt-in monotonic bump-chunk heap arena (`KEEL_GC_POLICY=arena`, optional soft cap `KEEL_GC_ARENA_MAX_BYTES`; default remains `generational`) + `scoped fn` stack-arena closure lowering (`keel_fast_closure_make_scoped` gated on `opt_fdisp`, zero ABI v2 / `keel_rt.h` / `proofs/` churn).
- **PR #133 (Track D — JVM `13_table_churn` Recovery)**: Split `KeelValOps.hashValue` / monomorphic `tableLookup{I64,Str,Obj}` & `KeelColOps.map*{I64,Str,Obj}` restoring HotSpot C2 inlining, fine-grained `KTable.sharedFlags` CoW (6.1× less CoW alloc on `Int->Int` overwrites), 0.50 max load factor (`cap << 1` buckets), per-`KeelRt` MRU nominal fn cache, and FNV-1a prime-power unrolling.
- **PR #134 (Track C — WASM `13_table_churn` + `03_json_ast_utf8`)**: Monomorphic `class Table` + non-shared flat primitive fast paths, direct non-primitive table ops, sync JIT Option SROA (`unboxedOpt`) + unboxed byte SMI tracking + `OP_BR_TAG`/`OP_BR_EQ_K` switch collapse + `s.runes().len` -> `countRunes` fusion + short ASCII/UTF-8 fast decode/encode.
- **PR #135 (Track B — Native `15_loop_matrix` `k_conditional` + `03_json_ast_utf8` `freeze_to_string`)**: Relaxed `ro_try_prove_bounds` for body blocks with `b.params`/`e.args` (**6/6 kernels, 11/11 hoisted loads proven**); intraprocedural `BuilderFreeze + to_string()` -> `freeze_to_string` / `freeze_to_string_unwrap` single-nursery-bump fusion (`-19.8%` young allocs on `03`).

---

## 1. 3-OS Bootstrap Convergence (`00850b9`)

All 3 hosts bootstrapped cleanly from archived Wave 5 seeds with bit-exact `stage2.ll == stage3.ll` and `68` compiled JVM `.class` files (`javac --release 21 -g:none`):

| Host | Target | `stage2.ll == stage3.ll` Size | SHA-256 | Total Time |
| --- | --- | ---: | --- | ---: |
| **Windows (7800X3D)** | `x86_64-windows` | `477,055,202 B` | `3a5ce112e8a44e0c0239d5094c707488acc5c32ed2b2f1165509dee49eabfdba` | `224.70s` |
| **Linux (i7-12700H)** | `x86_64-linux` | `477,055,190 B` | `5561c1cdb0dfd3c21e2457925a4497155fcb07ced23d76b21e6bea02f7297310` | `232.01s` |
| **macOS (M4 Pro)** | `arm64-macos` | `477,055,190 B` | `5561c1cdb0dfd3c21e2457925a4497155fcb07ced23d76b21e6bea02f7297310` | `129.93s` |

*(Linux and macOS produce byte-identical `stage2.ll` / `stage3.ll`.)*

---

## 2. Headline 3-OS Geomean Summary (`01–17`, Wave 8 → Wave 9 → Wave 10)

**Correctness**: `621/621` runnable rows OK (`239/239` Win, `197/197` runnable Linux, `185/187` runnable macOS where peer `Java 25` timed out and `Node V8` exited 1 on `11_async_heavy`), **0 checksum mismatches across all Keel backends on all 3 OSes**.

| Platform | Backend | `01–17` vs C (W8 → W9 → **W10**) | `01–17` vs Peer (W9 → **W10**) |
| --- | --- | --- | --- |
| **Windows (7800X3D)** | **Keel Native** | `0.967× → 0.982× →` **`0.950× C`** *(all-time low)* | vs Rust: `0.855× →` **`0.898×`** |
| **Windows (7800X3D)** | **Keel JVM** | `1.383× → 1.803× →` **`1.643× C`** | vs Java 25: `1.726× →` **`1.662×`** |
| **Windows (7800X3D)** | **Keel WASM (V8)** | `4.856× → 6.114× →` **`5.349× C`** | vs Node V8: `0.848× →` **`0.805×`** *(all-time low)* |
| **Windows (7800X3D)** | **Keel CLR** | `1.437× → 1.793× →` **`1.548× C`** | vs .NET 11: `1.118× →` **`1.027×`** |
| **Linux (i7-12700H)** | **Keel Native** | `0.939× → 0.925× →` **`0.919× C`** *(all-time low)* | vs Rust: `0.836× →` **`0.821×`** *(all-time low)* |
| **Linux (i7-12700H)** | **Keel JVM** | `1.478× → 1.431× →` **`1.485× C`** | vs Java 25: `1.437× →` **`1.449×`** |
| **Linux (i7-12700H)** | **Keel WASM (V8)** | `5.829× → 5.855× →` **`5.503× C`** | vs Node V8: `0.935× →` **`0.866×`** *(all-time low)* |
| **macOS (M4 Pro)** | **Keel Native** | `0.933× → 0.988× →` **`1.007× C`** | vs Rust: `0.936× →` **`0.926×`** |
| **macOS (M4 Pro)** | **Keel JVM** | `0.796× → 0.844× →` **`0.879× C`** | vs Java 25: `1.216× →` **`1.231×`** |
| **macOS (M4 Pro)** | **Keel WASM (V8)** | `2.875× → 2.971× →` **`2.971× C`** | vs Node V8: `0.863× →` **`0.778×`** *(all-time low)* |

---

## 3. Targeted Wave 10 Improvements (W9 → W10 Warm Median)

| Benchmark | Backend | Windows (7800X3D) | Linux (i7-12700H) | macOS (M4 Pro) |
| --- | --- | --- | --- | --- |
| **`03_json_ast_utf8`** | **Keel WASM (V8)** | `109.46 → 70.03 ms` (**1.56×**) | `96.84 → 69.91 ms` (**1.39×**, `3.80× V8`) | `49.96 → 33.10 ms` (**1.51×**) |
| **`13_table_churn`** | **Keel WASM (V8)** | `89.57 → 71.93 ms` (**1.25×**, `1.38× V8`) | `98.11 → 83.72 ms` (**1.17×**, `1.57× V8`) | `39.85 → 31.62 ms` (**1.26×**, `1.36× V8`) |
| **`13_table_churn`** | **Keel JVM** | `11.36 → 9.12 ms` (**1.25×**, **`1.07× Java`**) | `16.34 → 9.91 ms` (**1.65×**, **`1.21× Java`**) | `7.19 → 5.29 ms` (**1.36×**, **`1.21× Java`**) |
| **`17_dispatch_cleanup`** | **Keel WASM (V8)** | `37.64 → 32.70 ms` (**1.15×**, `0.36× V8`) | `38.90 → 37.26 ms` (**1.04×**, `0.44× V8`) | `21.99 → 21.10 ms` (**1.04×**, `0.49× V8`) |
| **`18_http_utf8_stream`** | **Keel WASM (V8)** | `108.62 → 93.76 ms` (**1.16×**) | `88.96 → 79.31 ms` (**1.12×**) | `48.13 → 42.16 ms` (**1.14×**) |
| **`12_gc_lifecycle`** | **Keel Native** | `76.61 → 73.70 ms` (**1.04×**, `0.80× C`) | `80.41 → 66.74 ms` (**1.20×**, `0.53× C`) | `35.31 → 35.94 ms` (`0.98×`) |
| **`17_dispatch_cleanup`** | **Keel Native** | `2.95 → 2.96 ms` | `4.72 → 5.24 ms` | `8.96 → 6.83 ms` (**1.31×**, `1.35× C`) |

### Isolated Micro-Benchmark & Telemetry Notes
- **Native `03_json_ast_utf8` (`freeze_to_string_unwrap`)**: Isolated 15-sample interleaved A/B measured `-18.1%` (`13.73 → 11.25 ms`, `-19.8%` young allocs / `-240K` allocs); full-suite warm medians showed `12.82 → 12.46 ms` on macOS, `12.78 → 13.05 ms` on Linux, and `11.80 → 14.35 ms` on Windows (short-run OS scheduler noise).
- **Native `15_loop_matrix` (`k_conditional` 6/6 `RoBounds`)**: Verified all 6/6 kernels (`11/11` hoisted loads) emit `proven=1` with `-12.6%` (`7.53 → 6.58 ms`) in 15-sample interleaved `reps=64` A/B; short `2–3 ms` full-suite runs exhibit higher OS timer jitter.
- **Linux `JVM 03_json_ast_utf8`**: Single-run warm median hit a transient HotSpot C2 tier-4 GC pause (`8.68 → 33.34 ms`); Windows (`11.96 → 10.86 ms`, `-9.2%`) and steady-state isolated OpenJDK 25 runs (`9.33 → 9.13 ms`) confirmed zero regression.
- **Opt-in `KEEL_GC_POLICY=arena`**: Eliminates `100%` of minor/major GCs (`0`/`0`) and dropped warm `03_json_ast_utf8` min latency `-25%` (`18.67 → 13.96 ms`); on `1+ GB` allocation churn (`02_gc_trees_barriers`), default `generational` remains faster due to 32 MiB L3 cache locality vs cold 64 MiB OS chunk page faults, validating keeping `generational` as default and `arena` as opt-in.

---

## 4. Artifact Links
- [wave10_windows_amd64_full.json](wave10_windows_amd64_full.json) & [compile_scale](wave10_windows_amd64_full_compile_scale.json)
- [wave10_linux_x86_64_full.json](wave10_linux_x86_64_full.json) & [compile_scale](wave10_linux_x86_64_full_compile_scale.json)
- [wave10_darwin_arm64_full.json](wave10_darwin_arm64_full.json) & [compile_scale](wave10_darwin_arm64_full_compile_scale.json)
