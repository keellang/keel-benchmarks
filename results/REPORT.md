# `keel 1.2.1` Wave 5 Illustrated Benchmark Report

11-workload cross-language performance and footprint report for **`keel 1.2.1`** (`keellang/keel @ 1d2b1d51ebe36e996457254a0fb7a2f9fa04d516`, `keel_dirty: false`), derived directly from [`wave5_full_all_langs.json`](./wave5_full_all_langs.json) and historical same-host baselines.

- **Verification Status**: **174/174 target rows `OK`**, **0 checksum mismatches** across 11 workloads (`01`–`11`).
- **Reference Host**: `AMD Ryzen 7 7800X3D 8-Core Processor` (16 logical threads, `Windows-11-10.0.26300-SP0`, `--scale full`).
- **Interactive Views**: [`wave5_illustrated_report.html`](./wave5_illustrated_report.html) (standalone illustrated editorial HTML) · [`wave5_full_benchmark_report.html`](./wave5_full_benchmark_report.html) (sortable/filterable interactive dashboard) · **Historical Wave 4 Archive**: [`wave4_illustrated_report.html`](./wave4_illustrated_report.html) · [`wave4_full_benchmark_report.html`](./wave4_full_benchmark_report.html) · [`wave4_full_all_langs.json`](./wave4_full_all_langs.json) · [`dashboard.html`](./dashboard.html) (historical 3-OS archive).

![keel 1.2.1 4-Target Pipeline](./figures/00_architecture_pipeline.svg)

---

## 1. Cross-Language Geomean Ranking (`01`–`11`)

![Cross-Language Geomean Ranking](./figures/00_geomean_ranking.svg)

Each workload is normalized to the fastest toolchain on that workload (`1.00×` = fastest), then aggregated via geometric mean so sub-millisecond parallel kernels (`08`) and multi-hundred-millisecond I/O workloads (`10`) carry equal proportional weight.

| Rank | Toolchain / Target | Category | All 11 (`× Fastest`) | Core `01–07` | Extended `08–11` | Geomean RAM (MB) | Geomean Artifact (KB) | Completed |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Go | `native` | **1.40×** | 1.39× | 1.42× | 10.5 | 2633.6 | 11/11 |
| 2 | GraalVM 25 Native | `jvm` | **1.44×** | 1.53× | 1.31× | 23.6 | 13265.5 | 11/11 |
| 3 | Rust WASM (Wasmtime) | `wasm` | **1.45×** | 1.45× | — | 10.3 | 440.1 | 6/11 |
| 4 | Java 25 (HotSpot JIT) | `jvm` | **1.47×** | 1.48× | 1.44× | 83.5 | 4.2 | 11/11 |
| 5 | GraalVM 25 (JIT) | `jvm` | **1.49×** | 1.46× | 1.55× | 219.8 | 4.2 | 11/11 |
| 6 | .NET 11 (NativeAOT) | `dotnet` | **1.51×** | 1.52× | 1.50× | 16.4 | 2457.5 | 11/11 |
| 7 | C (Clang -O3) | `native` | **1.54×** | 1.55× | 1.52× | 5.1 | 154.4 | 11/11 |
| 8 | Rust (-O3) | `native` | **1.72×** | 1.63× | 1.89× | 5.4 | 179.6 | 11/11 |
| 9 | **Keel Native** | `keel` | **1.95×** | 1.79× | 2.28× | 18.1 | 938.9 | 11/11 |
| 10 | .NET 11 (JIT) | `dotnet` | **2.17×** | 1.98× | 2.53× | 33.3 | 64.0 | 11/11 |
| 11 | **Keel CLR** | `dotnet` | **2.83×** | 2.20× | 4.39× | 67.3 | 708.1 | 11/11 |
| 12 | Haskell (GHC -O2) | `native` | **3.70×** | 4.31× | 2.83× | 49.8 | 4007.5 | 11/11 |
| 13 | **Keel JVM** | `jvm` | **3.97×** | 3.25× | 5.65× | 103.0 | 628.1 | 11/11 |
| 14 | OCaml 5.5 | `native` | **4.74×** | 4.37× | 5.46× | 14.5 | 5336.6 | 11/11 |
| 15 | Node V8 (JS) | `wasm` | **6.66×** | 4.69× | 12.3× | 135.7 | 34.7 | 11/11 |
| 16 | **Keel WASM (V8)** | `wasm` | **10.9×** | 7.78× | 19.9× | 159.2 | 530.2 | 11/11 |

### Key Cross-Language Comparisons

- **Keel Native**: `1.265×` `C (Clang -O3)` across all 11 workloads (`1.95×` vs fastest overall; `1.79×` on `01–07`), ahead of **`.NET 11 (JIT)`** (`2.17×`), **Haskell GHC** (`3.70×`), **OCaml 5.5** (`4.74×`), and **Node V8** (`6.66×`). Geomean binary size: `938.9 KB` (`10/11` zero-GC-pause workloads, `0` major GCs).
- **Keel CLR**: `1.306×` `.NET 11 (JIT)` (`2.83×` vs fastest overall; `2.20×` on `01–07`), ahead of **Haskell GHC** (`3.70×`) and **OCaml 5.5** (`4.74×`).
- **Keel JVM**: `2.703×` `Java 25 (HotSpot JIT)` (`3.97×` vs fastest overall; `3.25×` on `01–07`), ahead of **OCaml 5.5** (`4.74×`) and **Node V8** (`6.66×`).
- **Keel WASM (V8)**: `1.642×` `Node V8 (JS)` (`10.9×` vs fastest overall), completing `11/11` workloads (whereas `Rust WASM (Wasmtime)` completes `6/11` because WASI Preview 1 lacks shared-memory threads and async TCP sockets). Note: Keel WASM runs `0w/1r` including V8 Liftoff→TurboFan OSR compile time.

---

## 2. 5-Wave Optimization Trajectory (`Control` → `Wave 5`)

![Keel 5-Wave Evolution](./figures/00_wave_evolution.svg)

| Keel Target | Control (`4edb2f2`) | Wave 2 (`4d59d0a`) | Wave 3 (`1b6189c`) | Wave 4 (`400cb6c`) | Wave 5 (`1d2b1d5`) | W4 → W5 (All 11) | vs Ref Peer | Ctrl → W5 (`01–07`) | Workloads `OK` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Keel Native** | 108.39 ms | 39.69 ms | 22.59 ms | 17.23 ms | **13.55 ms** | **1.212×** (11 tests) | `1.265×` C (Clang -O3) | **8.00×** | 11/11 |
| **Keel JVM** | 532.93 ms | 58.13 ms | 18.93 ms | 24.07 ms | **24.64 ms** | **0.999×** (11 tests) | `2.703×` Java 25 (HotSpot JIT) | **21.6×** | 11/11 |
| **Keel CLR** | 1,702.3 ms | 144.09 ms | 52.97 ms | 18.44 ms | **16.72 ms** | **1.036×** (11 tests) | `1.306×` .NET 11 (JIT) | **101.8×** | 11/11 |
| **Keel WASM (V8)** | 11,859.5 ms | 403.74 ms | 130.21 ms | 68.87 ms | **59.06 ms** | **1.081×** (11 tests) | `1.642×` Node V8 (JS) | **200.8×** | 11/11 |

### Per-Workload `W4` → `W5` Delta Matrix (Wins & Regressions)

Values show `W4 → W5 ms (W4/W5)`. Ratios `> 1.000×` are faster in Wave 5; ratios `< 1.000×` are slower (regressions reported directly alongside wins).

| Workload | Keel Native | Keel JVM | Keel CLR | Keel WASM (V8) |
| :---: | ---: | ---: | ---: | ---: |
| `01` | `23.32 → 7.79` (**2.992×**) | `27.34 → 20.64` (**1.324×**) | `14.16 → 9.55` (**1.482×**) | `25.36 → 25.62` (**0.990×**) |
| `02` | `41.34 → 39.28` (**1.053×**) | `44.09 → 41.71` (**1.057×**) | `51.35 → 56.73` (**0.905×**) | `149.26 → 130.93` (**1.140×**) |
| `03` | `21.13 → 20.58` (**1.027×**) | `17.01 → 19.18` (**0.887×**) | `11.84 → 11.51` (**1.029×**) | `288.50 → 301.82` (**0.956×**) |
| `04` | `3.57 → 2.83` (**1.262×**) | `18.47 → 21.04` (**0.877×**) | `8.98 → 7.34` (**1.223×**) | `75.24 → 73.72` (**1.021×**) |
| `05` | `35.87 → 35.06` (**1.023×**) | `36.28 → 39.82` (**0.911×**) | `34.32 → 35.71` (**0.961×**) | `87.90 → 35.84` (**2.453×**) |
| `06` | `11.34 → 10.92` (**1.039×**) | `20.83 → 17.74` (**1.174×**) | `21.81 → 21.37` (**1.021×**) | `44.68 → 35.94` (**1.243×**) |
| `07` | `15.20 → 12.27` (**1.239×**) | `16.39 → 22.44` (**0.730×**) | `12.52 → 10.46` (**1.197×**) | `22.79 → 26.08` (**0.874×**) |
| `08` | `0.57 → 0.31` (**1.824×**) | `4.83 → 4.00` (**1.208×**) | `1.23 → 1.35` (**0.909×**) | `12.50 → 13.23` (**0.944×**) |
| `09` | `22.65 → 24.32` (**0.931×**) | `28.26 → 25.30` (**1.117×**) | `27.55 → 31.29` (**0.881×**) | `206.52 → 232.08` (**0.890×**) |
| `10` | `181.00 → 175.06` (**1.034×**) | `266.36 → 297.00` (**0.897×**) | `231.84 → 233.12` (**0.994×**) | `495.65 → 486.90` (**1.018×**) |
| `11` | `31.62 → 35.91` (**0.881×**) | `57.65 → 59.89` (**0.963×**) | `61.95 → 66.58` (**0.930×**) | `173.43 → 184.03` (**0.942×**) |

### Reference Peer Baseline Drift (`W4` vs `W5` Session)

Unchanged peer toolchains also shifted between the Wave 4 and Wave 5 measurement runs (especially on contended concurrency `09` and I/O `10`/`11`). Include this drift when interpreting small regressions:

| Peer Toolchain | `W4/W5` Geomean (All 11) | `09` | `10` | `11` |
| :--- | ---: | ---: | ---: | ---: |
| C (Clang -O3) | `0.896×` | `0.969×` | `0.731×` | `0.926×` |
| Go | `0.933×` | `0.956×` | `0.963×` | `0.807×` |
| Java 25 (HotSpot JIT) | `0.955×` | `0.710×` | `0.762×` | `0.584×` |
| .NET 11 (JIT) | `0.941×` | `0.992×` | `0.787×` | `0.992×` |
| Node V8 (JS) | `0.958×` | `0.806×` | `0.910×` | `0.861×` |

### Wave 5 Optimization Evidence (`INV-087`, `keellang/keel 8652a39..f5f64c2` + `1d2b1d5`)

#### Shared SSA IR (All 4 Backends) — `INV-087 · PR #46 / #49 / #50`
- **Headline**: `Single-IR Wave 5 passes feeding Native, CLR, WASM, and JVM (keellang/keel 8652a39..f5f64c2 + 1d2b1d5)`
- **/ Mut local opt (ir_opt_mut.keel)**: Local optimization over mutable bindings and cell updates before backend lowering
- **Safe dominator LICM (ir_licm.keel)**: Hoists loop-invariant pure computations guarded by dominator safety proofs
- **Canonical IV & ranges (ir_ranges.keel)**: Canonical induction-variable wrapping_add lowering and InBoundsHint propagation
- **Inductive SMT (ir_smt_induct.keel)**: Inductive solver proofs eliminate provably redundant loop bounds and overflow checks
- **Scoped inlining & SROA (ir_inline.keel, ir_sroa.keel)**: Scoped closure/helper inlining + scalar cell promotion with cross-target guard (1d2b1d5, PR #50); Tuple/Option/List get/pop SROA

#### Native (LLVM -O3 / keel-obj-v15) — `INV-087 · PR #48 / #50`
- **Headline**: `01: 23.32→7.79 ms (2.99×) · 08: 0.57→0.31 ms (1.82×) · 04: 3.57→2.83 ms · 07: 15.20→12.27 ms`
- **Const tables & switch-to-select**: llvm_const_tbl.keel const tables, dense switch-to-select, and immortal string constants
- **Fastcc & cold attributes**: Preflight / Mut fastcc, cold panic/deopt attrs, push_int_str, and alwaysinline_ir_limit = 90
- **Runtime freelists & QPC timer**: Wait-token/node freelists and QPC/hires timer path (note: 09 and 11 regressed vs W4; see delta table)
- **par_map guards & scalar worker**: Empty-nursery par_map guard and par_map scalar worker under keel-obj-v15

#### CLR (.NET 11 CoreCLR / RyuJIT) — `INV-087 · PR #47`
- **Headline**: `01: 14.16→9.55 ms (1.48×) · 04: 8.98→7.34 ms (1.22×) · 07: 12.52→10.46 ms (1.20×)`
- **Cross-call FastListI64**: clr_w5_opt.keel preserves FastListI64 across helper boundaries without re-boxing
- **Dominator BCE & overflow proofs**: Removes proven-safe array bounds and checked-arithmetic guards inside hot loops
- **Enum tag switch & async I/O**: Direct enum tag switch lowering and zero-ContinueWith async I/O in KeelClrRt.cs (02/08/09/11 slower vs W4)

#### WASM (Wasm 1.0 MVP / Node V8) — `INV-087 · PR #45`
- **Headline**: `05: 87.90→35.84 ms (2.45×) · 06: 44.68→35.94 ms (1.24×) · 02: 149.26→130.93 ms (1.14×)`
- **Loop outlining & diamond select**: wasm_w5_opt.keel outlines hot loops for V8 TurboFan and emits branchless pure diamond selects
- **UTF-8/String Layer B**: Tighter Layer B UTF-8/String handling across runtime and keel_wasm_host.mjs
- **Specialized array loops**: Removes generic dispatch inside typed array loops (03/07/08/09/11 regressed vs W4)

#### JVM (JDK 21 / HotSpot 25) — `INV-087 · PR #44`
- **Headline**: `01: 27.34→20.64 ms (1.32×) · 06: 20.83→17.74 ms (1.17×) · 08: 4.83→4.00 ms · 09: 28.26→25.30 ms`
- **Const table flattening & inline mux**: jvm_w5_opt.keel flattens constant lookup tables and inlines loop mux patterns
- **Hoisted primitive lists**: Keeps primitive list backing storage hoisted out of tight loops
- **parMapI64/F64 & timer heap**: Specialized primitive parallel maps and timer heap in KeelRt.java (07: 16.39→22.44 ms, 10: 266.36→297.00 ms)

---

## 3. Memory Footprint, Binary Size & Keel Native GC Telemetry

![Memory Footprint & Keel Native GC](./figures/00_footprint_ram_size.svg)

`KEEL_RT_PROFILE` executes in an isolated unmeasured pass after timed runs so `@keel_fast_call_ok` (`fastcc`) remains active during latency measurement.

| Workload | Warm Med (ms) | Cold Wall (ms) | Peak RSS (MB) | Binary (KB) | Minor GCs | Major GCs | Young Allocs | Young (MB) | Promoted Objs | Peak Old (MB) | Write Barriers | GC Pause (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `01_scalar_hash` | **7.79** | 17.68 | 6.8 | 1008.0 | 0 | 0 | 80 | 2.00 | 0 | 0.00 | 10 | **0.00** |
| `02_gc_trees_barriers` | **39.28** | 58.32 | 103.8 | 924.5 | 9 | 0 | 3,885,770 | 293.60 | 316,687 | 23.99 | 4,038 | **16.31** |
| `03_json_ast_utf8` | **20.58** | 34.39 | 40.7 | 984.5 | 0 | 0 | 451,554 | 30.75 | 0 | 0.00 | 1 | **0.00** |
| `04_async_concurrency` | **2.83** | 11.64 | 10.5 | 921.0 | 0 | 0 | 22,856 | 1.39 | 0 | 0.04 | 210 | **0.00** |
| `05_nbody_f64` | **35.06** | 46.30 | 5.3 | 918.5 | 0 | 0 | 40 | 0.00 | 0 | 0.00 | 4 | **0.00** |
| `06_fannkuch_redux` | **10.92** | 21.42 | 5.3 | 901.5 | 0 | 0 | 42 | 0.00 | 0 | 0.00 | 1 | **0.00** |
| `07_ds_dijkstra_sort` | **12.27** | 21.22 | 37.1 | 942.0 | 0 | 0 | 25,992 | 8.18 | 0 | 0.00 | 3 | **0.00** |
| `08_cpu_parallel_simd` | **0.31** | 9.72 | 5.7 | 905.5 | 0 | 0 | 46 | 0.13 | 0 | 0.00 | 1 | **0.00** |
| `09_concurrent_heavy` | **24.32** | 28.89 | 37.2 | 927.5 | 0 | 0 | 153,113 | 8.64 | 0 | 0.07 | 510 | **0.00** |
| `10_io_bound_net_fs` | **175.06** | 204.56 | 37.8 | 951.0 | 0 | 0 | 134,613 | 10.11 | 0 | 0.01 | 34 | **0.00** |
| `11_async_heavy` | **35.91** | 46.09 | 27.2 | 949.0 | 0 | 0 | 22,370 | 5.07 | 0 | 0.10 | 643 | **0.00** |

---

## 4. Per-Workload Illustrated Deep Dives (`01`–`11`)

### `01` — Scalar Hash — BLAKE2b 4 MiB + 1M Scalar Loop

![01_scalar_hash](./figures/01_scalar_hash.svg)

- **Workload Profile**: Measures 64-bit bitwise rotation (`rotr64`), unaligned little-endian loads, and unboxed array indexing over a 4 MiB buffer plus a 1M-iteration scalar mixing loop. Expected output checksum: `5a608c385b7ae798`.
- **Wave 5 Analysis**: Biggest Wave 5 speedup: Keel Native drops 23.32→7.79 ms (2.99×) (rank #2, behind C at 7.36 ms and ahead of Rust at 8.03 ms). Keel CLR improves 14.16→9.55 ms (1.48×) (ahead of .NET 11 NativeAOT at 9.78 ms), and Keel JVM improves 27.34→20.64 ms (1.32×). Keel WASM is flat at 25.36→25.62 ms (0.99×).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | **7.36** | 7.03–7.72 | 1.00× | — | — | 16.21 | 31 (24%) | 5.0 | 151.5 | `OK` |
| 2 | **Keel Native** | `keel` | **7.79** | 7.45–7.84 | 1.06× | 2.99× | 10.7× | 17.68 | 31 (15%) | 6.8 | 1008.0 | `OK` |
| 3 | Rust (-O3) | `native` | **8.03** | 7.47–8.65 | 1.09× | — | — | 16.16 | 47 (35%) | 5.4 | 168.5 | `OK` |
| 4 | **Keel CLR** | `dotnet` | **9.55** | 9.37–12.02 | 1.30× | 1.48× | 1469.2× | 235.31 | 250 (100%) | 49.6 | 764.0 | `OK` |
| 5 | .NET 11 (NativeAOT) | `dotnet` | **9.78** | 9.60–11.15 | 1.33× | — | — | 25.64 | 47 (59%) | 10.1 | 2457.5 | `OK` |
| 6 | .NET 11 (JIT) | `dotnet` | **10.32** | 9.54–11.25 | 1.40× | — | — | 70.03 | 125 (61%) | 24.2 | 64.0 | `OK` |
| 7 | GraalVM 25 Native | `jvm` | **10.34** | 10.10–10.64 | 1.40× | — | — | 27.04 | 62 (81%) | 10.9 | 13144.0 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | **10.36** | 9.07–10.78 | 1.41× | — | — | 176.78 | 469 (173%) | 146.9 | 5.9 | `OK` |
| 9 | Rust WASM (Wasmtime) | `wasm` | **10.53** | 10.11–10.56 | 1.43× | — | — | 50.74 | 31 (35%) | 10.3 | 433.1 | `OK` |
| 10 | Go | `native` | **11.01** | 10.54–12.01 | 1.50× | — | — | 21.27 | 78 (94%) | 7.5 | 2467.5 | `OK` |
| 11 | Java 25 (HotSpot JIT) | `jvm` | **11.25** | 9.18–19.86 | 1.53× | — | — | 151.54 | 484 (166%) | 52.1 | 5.9 | `OK` |
| 12 | **Keel JVM** | `jvm` | **20.64** | 17.73–22.33 | 2.80× | 1.32× | 527.2× | 210.14 | 422 (168%) | 63.2 | 662.4 | `OK` |
| 13 | **Keel WASM (V8)** | `wasm` | **25.62** | 25.62–25.62 | 3.48× | 0.99× | 4300.5× | 102.11 | 203 (190%) | 135.5 | 600.2 | `OK` |
| 14 | Haskell (GHC -O2) | `native` | **40.09** | 32.97–40.95 | 5.44× | — | — | 53.95 | 156 (69%) | 22.4 | 4007.5 | `OK` |
| 15 | OCaml 5.5 | `native` | **121.88** | 118.63–126.13 | 16.6× | — | — | 116.50 | 484 (75%) | 13.4 | 5336.6 | `OK` |
| 16 | Node V8 (JS) | `wasm` | **202.19** | 197.03–211.04 | 27.5× | — | — | 276.84 | 1703 (99%) | 122.8 | 34.7 | `OK` |

### `02` — GC Trees & Write Barriers — Depth 14 + 120 Mutation Rounds

![02_gc_trees_barriers](./figures/02_gc_trees_barriers.svg)

- **Workload Profile**: Stresses generational nursery allocation, survival promotion into old-gen, and remembered-set card/write-barrier overhead across depth-14 binary trees and 120 in-place mutation rounds. C, Rust, and Rust WASM are reported in both idiomatic per-node heap (`malloc`/`Box`) and manual bump-arena modes. Expected output checksum: `83ae29d65168059e`.
- **Wave 5 Analysis**: Keel Native improves 41.34→39.28 ms (1.05×) (3.38× faster than heap C at 132.76 ms, 3.17× faster than heap Rust at 124.40 ms, and 1.30× of manual bump-arena Rust at 30.27 ms). Keel WASM improves 149.26→130.93 ms (1.14×) and Keel JVM improves 44.09→41.71 ms (1.06×); Keel CLR regresses 51.35→56.73 ms (0.91×).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | GraalVM 25 (JIT) | `jvm` | **21.33** | 19.46–38.16 | 1.00× | — | — | 141.78 | 719 (209%) | 669.4 | 3.0 | `OK` |
| 2 | Java 25 (HotSpot JIT) | `jvm` | **22.05** | 18.15–28.57 | 1.03× | — | — | 109.09 | 469 (160%) | 547.1 | 3.0 | `OK` |
| 3 | GraalVM 25 Native | `jvm` | **27.98** | 27.62–31.59 | 1.31× | — | — | 50.36 | 156 (96%) | 95.7 | 13128.0 | `OK` |
| 4 | Rust WASM (Wasmtime, Arena) | `wasm` | **28.68** | 28.37–30.36 | 1.34× | — | — | 65.64 | 16 (10%) | 10.3 | 445.2 | `OK` |
| 5 | Rust (-O3, Arena) | `native` | **30.27** | 29.98–36.12 | 1.42× | — | — | 38.72 | 125 (48%) | 7.6 | 166.5 | `OK` |
| 6 | C (Clang -O3, Arena) | `native` | **37.79** | 33.21–41.04 | 1.77× | — | — | 41.33 | 141 (49%) | 7.5 | 154.0 | `OK` |
| 7 | .NET 11 (JIT) | `dotnet` | **38.07** | 36.04–42.89 | 1.78× | — | — | 119.05 | 438 (99%) | 82.8 | 64.0 | `OK` |
| 8 | **Keel Native** | `keel` | **39.28** | 30.13–40.82 | 1.84× | 1.05× | 9.90× | 58.32 | 172 (42%) | 103.8 | 924.5 | `OK` |
| 9 | **Keel JVM** | `jvm` | **41.71** | 37.90–45.39 | 1.96× | 1.06× | 21.1× | 161.63 | 422 (143%) | 495.9 | 611.1 | `OK` |
| 10 | .NET 11 (NativeAOT) | `dotnet` | **48.02** | 47.12–48.78 | 2.25× | — | — | 64.00 | 203 (94%) | 67.2 | 2457.5 | `OK` |
| 11 | Haskell (GHC -O2) | `native` | **48.87** | 15.90–49.33 | 2.29× | — | — | 82.23 | 172 (88%) | 208.1 | 4007.5 | `OK` |
| 12 | **Keel CLR** | `dotnet` | **56.73** | 51.04–57.55 | 2.66× | 0.91× | 50.1× | 257.53 | 406 (99%) | 101.2 | 683.0 | `OK` |
| 13 | Go | `native` | **59.10** | 56.69–70.28 | 2.77× | — | — | 69.18 | 578 (201%) | 24.8 | 2470.0 | `OK` |
| 14 | OCaml 5.5 | `native` | **68.11** | 63.62–69.99 | 3.19× | — | — | 79.02 | 297 (102%) | 21.1 | 5336.6 | `OK` |
| 15 | Rust WASM (Wasmtime) | `wasm` | **74.81** | 71.97–84.08 | 3.51× | — | — | 107.22 | 0 (0%) | 10.3 | 444.0 | `OK` |
| 16 | Rust (-O3) | `native` | **124.40** | 123.45–131.71 | 5.83× | — | — | 137.07 | 516 (83%) | 7.6 | 165.0 | `OK` |
| 17 | **Keel WASM (V8)** | `wasm` | **130.93** | 130.93–130.93 | 6.14× | 1.14× | 134.7× | 206.51 | 391 (190%) | 245.4 | 502.5 | `OK` |
| 18 | C (Clang -O3) | `native` | **132.76** | 116.91–133.74 | 6.22× | — | — | 135.44 | 500 (81%) | 7.1 | 154.0 | `OK` |
| 19 | Node V8 (JS) | `wasm` | **184.69** | 174.60–189.53 | 8.66× | — | — | 289.26 | 1594 (102%) | 244.4 | 34.7 | `OK` |

### `03` — JSON AST + Strict UTF-8 + 10k Closure Trampoline

![03_json_ast_utf8](./figures/03_json_ast_utf8.svg)

- **Workload Profile**: Combines recursive algebraic AST allocation, strict byte-level UTF-8 state-machine validation over 2,500 records, and 10,000 constant-stack `Bounce` closure trampoline steps. Expected output checksum: `999fe9e0680cd451`.
- **Wave 5 Analysis**: Keel CLR edges faster at 11.84→11.51 ms (1.03×) (ahead of .NET 11 JIT at 13.53 ms and Node V8 at 16.46 ms). Keel Native is 20.58 ms (21.13→20.58 ms (1.03×), 0.00 ms GC pause vs 0.70 ms in Wave 4). Regressions vs Wave 4: Keel JVM 17.01→19.18 ms (0.89×) and Keel WASM 288.50→301.82 ms (0.96×).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Rust WASM (Wasmtime) | `wasm` | **3.51** | 3.33–3.89 | 1.00× | — | — | 39.80 | 16 (28%) | 10.3 | 462.6 | `OK` |
| 2 | Go | `native` | **4.50** | 4.50–6.50 | 1.28× | — | — | 16.07 | 31 (89%) | 12.5 | 2482.0 | `OK` |
| 3 | OCaml 5.5 | `native` | **5.14** | 4.72–5.54 | 1.46× | — | — | 20.95 | 16 (39%) | 13.1 | 5336.6 | `OK` |
| 4 | Rust (-O3) | `native` | **5.30** | 5.10–5.89 | 1.51× | — | — | 14.56 | 31 (21%) | 5.3 | 180.5 | `OK` |
| 5 | Java 25 (HotSpot JIT) | `jvm` | **5.86** | 4.25–8.24 | 1.67× | — | — | 116.15 | 500 (301%) | 116.0 | 9.0 | `OK` |
| 6 | GraalVM 25 (JIT) | `jvm` | **6.21** | 4.49–7.77 | 1.77× | — | — | 145.89 | 672 (338%) | 301.3 | 9.0 | `OK` |
| 7 | .NET 11 (NativeAOT) | `dotnet` | **6.35** | 5.68–6.92 | 1.81× | — | — | 21.12 | 47 (119%) | 39.8 | 2457.5 | `OK` |
| 8 | Haskell (GHC -O2) | `native` | **9.11** | 8.80–15.45 | 2.60× | — | — | 57.45 | 94 (103%) | 95.9 | 4007.5 | `OK` |
| 9 | GraalVM 25 Native | `jvm` | **10.35** | 8.40–10.59 | 2.95× | — | — | 22.18 | 47 (63%) | 58.2 | 13152.0 | `OK` |
| 10 | **Keel CLR** | `dotnet` | **11.51** | 9.72–17.39 | 3.28× | 1.03× | 41.6× | 232.85 | 281 (97%) | 90.5 | 742.5 | `OK` |
| 11 | C (Clang -O3) | `native` | **11.94** | 10.53–13.12 | 3.40× | — | — | 18.35 | 47 (49%) | 5.5 | 160.0 | `OK` |
| 12 | .NET 11 (JIT) | `dotnet` | **13.53** | 8.47–15.54 | 3.86× | — | — | 67.67 | 172 (109%) | 71.1 | 64.0 | `OK` |
| 13 | Node V8 (JS) | `wasm` | **16.46** | 14.70–21.08 | 4.69× | — | — | 71.73 | 203 (101%) | 138.3 | 34.7 | `OK` |
| 14 | **Keel JVM** | `jvm` | **19.18** | 16.50–19.82 | 5.47× | 0.89× | 8.11× | 164.40 | 844 (371%) | 131.0 | 658.1 | `OK` |
| 15 | **Keel Native** | `keel` | **20.58** | 19.85–20.59 | 5.86× | 1.03× | 3.98× | 34.39 | 94 (28%) | 40.7 | 984.5 | `OK` |
| 16 | **Keel WASM (V8)** | `wasm` | **301.82** | 301.82–301.82 | 86.0× | 0.96× | 12.5× | 375.63 | 656 (174%) | 170.3 | 556.2 | `OK` |

### `04` — Structured Async Concurrency — 20k Channel Msgs + 100 Cancel Waves

![04_async_concurrency](./figures/04_async_concurrency.svg)

- **Workload Profile**: Evaluates structured `async.scope` task spawning, bounded MPSC/MPMC channel handoff (20,000 messages), and deterministic LIFO `defer` cleanup across 100 cancellation waves. Expected output checksum: `411c1722ca400de8`.
- **Wave 5 Analysis**: Keel Native drops 3.57→2.83 ms (1.26×) (rank #3, behind C 2.31 ms and Go 2.50 ms; ahead of GraalVM Native 4.02 ms, Java 25 4.82 ms, and Rust 5.24 ms). Keel CLR improves 8.98→7.34 ms (1.22×) and Keel WASM improves 75.24→73.72 ms (1.02×); Keel JVM regresses 18.47→21.04 ms (0.88×).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | **2.31** | 2.18–2.43 | 1.00× | — | — | 10.47 | 31 (76%) | 4.5 | 152.5 | `OK` |
| 2 | Go | `native` | **2.50** | 2.00–2.50 | 1.08× | — | — | 12.13 | 16 (73%) | 7.5 | 2645.5 | `OK` |
| 3 | **Keel Native** | `keel` | **2.83** | 2.74–3.51 | 1.22× | 1.26× | 1.28× | 11.64 | 16 (7%) | 10.5 | 921.0 | `OK` |
| 4 | GraalVM 25 Native | `jvm` | **4.02** | 3.92–4.21 | 1.74× | — | — | 18.57 | 125 (244%) | 21.4 | 13232.0 | `OK` |
| 5 | Java 25 (HotSpot JIT) | `jvm` | **4.82** | 4.43–7.95 | 2.09× | — | — | 102.98 | 719 (457%) | 67.4 | 4.7 | `OK` |
| 6 | .NET 11 (NativeAOT) | `dotnet` | **5.00** | 4.80–5.12 | 2.16× | — | — | 21.60 | 94 (281%) | 11.2 | 2457.5 | `OK` |
| 7 | Rust (-O3) | `native` | **5.24** | 5.08–5.33 | 2.27× | — | — | 14.50 | 109 (213%) | 4.9 | 188.5 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | **5.70** | 4.27–8.36 | 2.47× | — | — | 123.28 | 922 (510%) | 251.1 | 4.7 | `OK` |
| 9 | **Keel CLR** | `dotnet` | **7.34** | 7.04–7.37 | 3.17× | 1.22× | 9.11× | 253.31 | 281 (98%) | 80.8 | 689.5 | `OK` |
| 10 | Node V8 (JS) | `wasm` | **11.86** | 10.50–19.25 | 5.13× | — | — | 56.55 | 156 (89%) | 125.5 | 34.7 | `OK` |
| 11 | .NET 11 (JIT) | `dotnet` | **14.45** | 9.76–15.64 | 6.25× | — | — | 75.04 | 531 (327%) | 38.4 | 64.0 | `OK` |
| 12 | **Keel JVM** | `jvm` | **21.04** | 10.71–21.37 | 9.10× | 0.88× | 0.87× | 125.08 | 562 (313%) | 103.0 | 614.3 | `OK` |
| 13 | OCaml 5.5 | `native` | **48.39** | 46.78–50.26 | 20.9× | — | — | 65.60 | 734 (348%) | 12.3 | 5336.6 | `OK` |
| 14 | **Keel WASM (V8)** | `wasm` | **73.72** | 73.72–73.72 | 31.9× | 1.02× | 4.39× | 141.95 | 250 (172%) | 148.0 | 508.8 | `OK` |
| 15 | Haskell (GHC -O2) | `native` | **137.64** | 137.18–137.77 | 59.5× | — | — | 160.53 | 1172 (204%) | 48.5 | 4007.5 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `05` — N-Body Float64 Simulation — CLBG 100k Steps (Non-FMA IEEE-754)

![05_nbody_f64](./figures/05_nbody_f64.svg)

- **Workload Profile**: Runs 100,000 pairwise gravitational steps over 5 bodies in strict IEEE-754 `Float64` (`-ffp-contract=off` to enforce bit-exact cross-architecture checksum parity without FMA drift). Expected output checksum: `401296e3ff33a77e`.
- **Wave 5 Analysis**: Headline WASM win: Keel WASM drops 87.90→35.84 ms (2.45×) via `wasm_w5_opt.keel` loop outlining and branchless diamond selects, matching Node V8 JS (35.72 ms) and OCaml 5.5 (36.17 ms). Keel Native is 35.06 ms (35.87→35.06 ms (1.02×)). Minor regressions: Keel CLR 34.32→35.71 ms (0.96×) and Keel JVM 36.28→39.82 ms (0.91×).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | GraalVM 25 Native | `jvm` | **30.30** | 30.21–31.01 | 1.00× | — | — | 46.01 | 141 (90%) | 9.8 | 13132.0 | `OK` |
| 2 | Rust (-O3) | `native` | **31.02** | 29.68–32.29 | 1.02× | — | — | 40.26 | 125 (81%) | 4.9 | 165.5 | `OK` |
| 3 | C (Clang -O3) | `native` | **31.45** | 30.93–31.71 | 1.04× | — | — | 40.77 | 141 (81%) | 4.4 | 151.0 | `OK` |
| 4 | Go | `native` | **32.63** | 32.59–33.61 | 1.08× | — | — | 43.28 | 125 (87%) | 6.6 | 2464.5 | `OK` |
| 5 | .NET 11 (JIT) | `dotnet` | **32.86** | 31.79–33.84 | 1.08× | — | — | 140.79 | 422 (95%) | 22.5 | 64.0 | `OK` |
| 6 | .NET 11 (NativeAOT) | `dotnet` | **33.64** | 33.19–33.93 | 1.11× | — | — | 46.63 | 141 (95%) | 9.1 | 2457.5 | `OK` |
| 7 | Rust WASM (Wasmtime) | `wasm` | **34.03** | 33.83–35.18 | 1.12× | — | — | 71.16 | 0 (0%) | 10.3 | 432.1 | `OK` |
| 8 | Java 25 (HotSpot JIT) | `jvm` | **34.46** | 31.52–35.62 | 1.14× | — | — | 114.40 | 391 (110%) | 46.6 | 3.1 | `OK` |
| 9 | **Keel Native** | `keel` | **35.06** | 33.31–37.03 | 1.16× | 1.02× | 10.9× | 46.30 | 125 (70%) | 5.3 | 918.5 | `OK` |
| 10 | **Keel CLR** | `dotnet` | **35.71** | 35.40–35.72 | 1.18× | 0.96× | 138.0× | 210.72 | 328 (105%) | 46.9 | 698.5 | `OK` |
| 11 | Node V8 (JS) | `wasm` | **35.72** | 34.36–40.35 | 1.18× | — | — | 87.99 | 359 (103%) | 120.7 | 34.7 | `OK` |
| 12 | **Keel WASM (V8)** | `wasm` | **35.84** | 35.84–35.84 | 1.18× | 2.45× | 1246.0× | 98.49 | 156 (150%) | 134.6 | 519.0 | `OK` |
| 13 | GraalVM 25 (JIT) | `jvm` | **36.13** | 33.48–36.97 | 1.19× | — | — | 125.95 | 547 (145%) | 133.5 | 3.1 | `OK` |
| 14 | OCaml 5.5 | `native` | **36.17** | 34.07–36.43 | 1.19× | — | — | 49.87 | 156 (99%) | 11.6 | 5336.6 | `OK` |
| 15 | **Keel JVM** | `jvm` | **39.82** | 36.27–40.23 | 1.31× | 0.91× | 37.4× | 150.56 | 375 (139%) | 50.4 | 618.0 | `OK` |
| 16 | Haskell (GHC -O2) | `native` | **66.03** | 64.96–66.20 | 2.18× | — | — | 79.20 | 281 (102%) | 11.1 | 4007.5 | `OK` |

### `06` — Fannkuch-Redux — CLBG N=9 Permutation Flips

![06_fannkuch_redux](./figures/06_fannkuch_redux.svg)

- **Workload Profile**: Executes heavy in-place integer slice reversal and permutation counting (`N=9`) with tight inner-loop bounds checks. Expected output checksum: `0000001e000021b5`.
- **Wave 5 Analysis**: All four Keel backends improve vs Wave 4: Keel WASM 44.68→35.94 ms (1.24×), Keel JVM 20.83→17.74 ms (1.17×), Keel Native 11.34→10.92 ms (1.04×) (ahead of Go 11.02 ms and Java 25 12.95 ms), and Keel CLR 21.81→21.37 ms (1.02×).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | **9.61** | 9.55–10.03 | 1.00× | — | — | 17.95 | 31 (22%) | 4.4 | 149.0 | `OK` |
| 2 | Rust (-O3) | `native` | **9.81** | 9.43–10.30 | 1.02× | — | — | 19.06 | 31 (22%) | 4.9 | 172.5 | `OK` |
| 3 | GraalVM 25 (JIT) | `jvm` | **9.92** | 9.49–10.45 | 1.03× | — | — | 114.90 | 328 (156%) | 140.2 | 1.6 | `OK` |
| 4 | .NET 11 (NativeAOT) | `dotnet` | **10.25** | 9.04–10.27 | 1.07× | — | — | 24.54 | 47 (86%) | 9.1 | 2457.5 | `OK` |
| 5 | .NET 11 (JIT) | `dotnet` | **10.29** | 9.56–10.68 | 1.07× | — | — | 64.12 | 125 (94%) | 22.4 | 64.0 | `OK` |
| 6 | **Keel Native** | `keel` | **10.92** | 10.53–12.06 | 1.14× | 1.04× | 31.8× | 21.42 | 62 (42%) | 5.3 | 901.5 | `OK` |
| 7 | Go | `native` | **11.02** | 10.50–12.02 | 1.15× | — | — | 20.25 | 47 (80%) | 6.4 | 2461.0 | `OK` |
| 8 | Rust WASM (Wasmtime) | `wasm` | **11.11** | 10.53–11.47 | 1.16× | — | — | 50.17 | 16 (18%) | 10.3 | 434.6 | `OK` |
| 9 | GraalVM 25 Native | `jvm` | **11.21** | 11.07–11.56 | 1.17× | — | — | 27.12 | 78 (98%) | 9.8 | 13124.0 | `OK` |
| 10 | Node V8 (JS) | `wasm` | **12.33** | 11.58–21.79 | 1.28× | — | — | 63.59 | 156 (90%) | 119.0 | 34.7 | `OK` |
| 11 | Java 25 (HotSpot JIT) | `jvm` | **12.95** | 11.93–13.75 | 1.35× | — | — | 102.70 | 250 (127%) | 47.1 | 1.6 | `OK` |
| 12 | OCaml 5.5 | `native` | **14.08** | 13.93–14.59 | 1.47× | — | — | 27.23 | 62 (87%) | 9.6 | 5336.6 | `OK` |
| 13 | **Keel JVM** | `jvm` | **17.74** | 15.81–42.45 | 1.85× | 1.17× | 45.9× | 136.37 | 297 (142%) | 51.0 | 608.8 | `OK` |
| 14 | **Keel CLR** | `dotnet` | **21.37** | 19.46–21.42 | 2.22× | 1.02× | 161.5× | 208.33 | 266 (100%) | 45.9 | 676.5 | `OK` |
| 15 | Haskell (GHC -O2) | `native` | **29.59** | 28.98–31.05 | 3.08× | — | — | 49.51 | 141 (101%) | 43.1 | 4007.5 | `OK` |
| 16 | **Keel WASM (V8)** | `wasm` | **35.94** | 35.94–35.94 | 3.74× | 1.24× | 766.3× | 104.33 | 109 (108%) | 133.6 | 499.4 | `OK` |

### `07` — Data Structures — 200k Sieve + 65k MergeSort + 4×2048 Dijkstra

![07_ds_dijkstra_sort](./figures/07_ds_dijkstra_sort.svg)

- **Workload Profile**: Combines prime sieve bit/array scanning (200k), functional/imperative MergeSort (65k integers), and priority-queue Dijkstra shortest paths (4×2,048-node graphs). Expected output checksum: `5a2aa0248781b8d7`.
- **Wave 5 Analysis**: Keel Native improves 15.20→12.27 ms (1.24×) and Keel CLR improves 12.52→10.46 ms (1.20×). Wave 5's largest regression is Keel JVM at 16.39→22.44 ms (0.73×) (wide run spread: 18.06–28.13 ms); Keel WASM also regresses 22.79→26.08 ms (0.87×) (behind Node V8 at 22.38 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | **3.91** | 3.89–3.98 | 1.00× | — | — | 12.70 | 16 (11%) | 5.5 | 152.0 | `OK` |
| 2 | Rust (-O3) | `native` | **5.34** | 4.83–5.47 | 1.37× | — | — | 13.46 | 31 (19%) | 5.8 | 168.5 | `OK` |
| 3 | .NET 11 (NativeAOT) | `dotnet` | **5.40** | 5.14–5.59 | 1.38× | — | — | 18.84 | 31 (88%) | 12.5 | 2457.5 | `OK` |
| 4 | Go | `native` | **5.50** | 5.03–29.53 | 1.41× | — | — | 15.21 | 31 (55%) | 11.7 | 2467.0 | `OK` |
| 5 | Rust WASM (Wasmtime) | `wasm` | **5.55** | 4.98–5.68 | 1.42× | — | — | 46.07 | 16 (25%) | 10.3 | 435.0 | `OK` |
| 6 | .NET 11 (JIT) | `dotnet` | **6.70** | 6.37–7.52 | 1.71× | — | — | 67.61 | 109 (100%) | 27.5 | 64.0 | `OK` |
| 7 | GraalVM 25 Native | `jvm` | **6.85** | 6.55–7.16 | 1.75× | — | — | 23.00 | 47 (80%) | 15.5 | 13132.0 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | **7.19** | 6.77–7.43 | 1.84× | — | — | 116.96 | 406 (209%) | 155.3 | 3.2 | `OK` |
| 9 | Java 25 (HotSpot JIT) | `jvm` | **7.32** | 6.29–9.60 | 1.87× | — | — | 86.65 | 328 (231%) | 63.4 | 3.2 | `OK` |
| 10 | Haskell (GHC -O2) | `native` | **8.31** | 8.16–8.61 | 2.13× | — | — | 21.40 | 47 (96%) | 19.7 | 4007.5 | `OK` |
| 11 | **Keel CLR** | `dotnet` | **10.46** | 10.18–12.57 | 2.68× | 1.20× | 182.5× | 172.90 | 219 (97%) | 51.0 | 717.0 | `OK` |
| 12 | **Keel Native** | `keel` | **12.27** | 11.54–12.96 | 3.14× | 1.24× | 11.3× | 21.22 | 47 (20%) | 37.1 | 942.0 | `OK` |
| 13 | Node V8 (JS) | `wasm` | **22.38** | 18.73–29.04 | 5.73× | — | — | 81.56 | 375 (134%) | 131.1 | 34.7 | `OK` |
| 14 | **Keel JVM** | `jvm` | **22.44** | 18.06–28.13 | 5.74× | 0.73× | 16.5× | 166.30 | 500 (201%) | 94.7 | 639.8 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | **26.08** | 26.08–26.08 | 6.68× | 0.87× | 433.4× | 111.52 | 141 (136%) | 135.0 | 546.4 | `OK` |
| 16 | OCaml 5.5 | `native` | **42.23** | 36.68–45.53 | 10.8× | — | — | 55.47 | 172 (94%) | 15.4 | 5336.6 | `OK` |

### `08` — Multi-Core Parallel + 128-bit SIMD — 4,096 Chunks Across All Cores

![08_cpu_parallel_simd](./figures/08_cpu_parallel_simd.svg)

- **Workload Profile**: Dispatches 4,096 independent chunks across all 16 logical CPU threads via disentangled `par.map` worker nurseries running 128-bit `I64x2`/`F64x2` vector kernels. Expected output checksum: `552a587ebbf5e3d0`.
- **Wave 5 Analysis**: Keel Native cuts latency 0.57→0.31 ms (1.82×) (`par_map` empty-nursery guard + scalar worker, `0.00 ms` GC pause), tying GraalVM Native (0.31 ms) and beating Java 25 (0.33 ms), Haskell (0.42 ms), and Go (0.50 ms). Keel JVM improves 4.83→4.00 ms (1.21×); Keel CLR (1.23→1.35 ms (0.91×), first-rep JIT spike in `1w/3r`) and Keel WASM (12.50→13.23 ms (0.94×)) tick slightly slower, though WASM remains 6.43× faster than single-threaded Node V8 (85.11 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Rust (-O3) | `native` | **0.25** | 0.25–0.30 | 1.00× | — | — | 9.64 | 16 (58%) | 5.0 | 183.5 | `OK` |
| 2 | C (Clang -O3) | `native` | **0.26** | 0.25–0.28 | 1.05× | — | — | 8.55 | 16 (53%) | 4.5 | 152.0 | `OK` |
| 3 | .NET 11 (NativeAOT) | `dotnet` | **0.26** | 0.26–0.34 | 1.06× | — | — | 12.40 | 16 (105%) | 9.6 | 2457.5 | `OK` |
| 4 | GraalVM 25 Native | `jvm` | **0.31** | 0.30–0.32 | 1.26× | — | — | 13.74 | 16 (47%) | 10.4 | 13136.0 | `OK` |
| 5 | **Keel Native** | `keel` | **0.31** | 0.31–0.39 | 1.27× | 1.82× | — | 9.72 | 0 (0%) | 5.7 | 905.5 | `OK` |
| 6 | Java 25 (HotSpot JIT) | `jvm` | **0.33** | 0.30–0.38 | 1.36× | — | — | 92.96 | 312 (346%) | 48.9 | 3.1 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | **0.35** | 0.30–0.46 | 1.44× | — | — | 110.13 | 406 (379%) | 119.1 | 3.1 | `OK` |
| 8 | Haskell (GHC -O2) | `native` | **0.42** | 0.42–0.44 | 1.71× | — | — | 21.99 | 16 (62%) | 19.1 | 4007.5 | `OK` |
| 9 | Go | `native` | **0.50** | 0.00–0.50 | 2.04× | — | — | 9.77 | 0 (0%) | 7.4 | 2472.0 | `OK` |
| 10 | .NET 11 (JIT) | `dotnet` | **0.91** | 0.87–1.13 | 3.70× | — | — | 69.86 | 266 (375%) | 24.9 | 64.0 | `OK` |
| 11 | OCaml 5.5 | `native` | **1.21** | 0.90–1.25 | 4.93× | — | — | 16.26 | 47 (249%) | 10.0 | 5336.6 | `OK` |
| 12 | **Keel CLR** | `dotnet` | **1.35** | 1.27–4.28 | 5.49× | 0.91× | — | 194.57 | 188 (97%) | 50.0 | 678.0 | `OK` |
| 13 | **Keel JVM** | `jvm` | **4.00** | 2.26–4.12 | 16.3× | 1.21× | — | 114.84 | 328 (265%) | 55.3 | 605.0 | `OK` |
| 14 | **Keel WASM (V8)** | `wasm` | **13.23** | 13.23–13.23 | 53.9× | 0.94× | — | 101.30 | 156 (142%) | 181.3 | 497.5 | `OK` |
| 15 | Node V8 (JS) | `wasm` | **85.11** | 77.70–129.52 | 346.6× | — | — | 125.58 | 781 (101%) | 121.2 | 34.7 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `09` — Contended Concurrency — MPMC Channel + Mutex + Atomic Queue

![09_concurrent_heavy](./figures/09_concurrent_heavy.svg)

- **Workload Profile**: Pushes high-contention OS thread synchronization across MPMC channels, `Mutex` critical sections, `Atomic` work queues, and barrier phases (25,000 items per producer). Expected output checksum: `c3da99b5a11c3c1b`.
- **Wave 5 Analysis**: Keel JVM improves 28.26→25.30 ms (1.12×), outpacing .NET 11 JIT (56.31 ms), Node V8 (42.90 ms), OCaml 5.5 (122.07 ms), and Haskell (127.36 ms). Regressions vs Wave 4: Keel Native 22.65→24.32 ms (0.93×) (still matching Rust at 24.87 ms), Keel CLR 27.55→31.29 ms (0.88×), and Keel WASM 206.52→232.08 ms (0.89×). Note that peer baselines also drifted slower on `09` between runs.

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Java 25 (HotSpot JIT) | `jvm` | **7.56** | 7.13–8.66 | 1.00× | — | — | 109.18 | 922 (538%) | 69.2 | 4.1 | `OK` |
| 2 | GraalVM 25 (JIT) | `jvm` | **9.35** | 6.15–11.54 | 1.24× | — | — | 140.15 | 1359 (621%) | 244.2 | 4.1 | `OK` |
| 3 | C (Clang -O3) | `native` | **9.50** | 9.19–10.11 | 1.26× | — | — | 19.22 | 266 (370%) | 4.5 | 153.5 | `OK` |
| 4 | Go | `native` | **9.50** | 8.50–9.58 | 1.26× | — | — | 18.63 | 125 (251%) | 8.2 | 2476.5 | `OK` |
| 5 | GraalVM 25 Native | `jvm` | **9.63** | 9.30–9.75 | 1.27× | — | — | 25.21 | 203 (271%) | 45.7 | 13232.0 | `OK` |
| 6 | .NET 11 (NativeAOT) | `dotnet` | **24.11** | 18.56–30.00 | 3.19× | — | — | 52.29 | 188 (157%) | 28.2 | 2457.5 | `OK` |
| 7 | **Keel Native** | `keel` | **24.32** | 23.45–24.91 | 3.22× | 0.93× | — | 28.89 | 94 (32%) | 37.2 | 927.5 | `OK` |
| 8 | Rust (-O3) | `native` | **24.87** | 23.32–25.43 | 3.29× | — | — | 34.87 | 750 (565%) | 4.9 | 190.0 | `OK` |
| 9 | **Keel JVM** | `jvm` | **25.30** | 23.53–63.20 | 3.35× | 1.12× | — | 163.81 | 688 (252%) | 155.4 | 618.9 | `OK` |
| 10 | **Keel CLR** | `dotnet` | **31.29** | 30.94–31.93 | 4.14× | 0.88× | — | 293.95 | 359 (89%) | 90.2 | 697.0 | `OK` |
| 11 | Node V8 (JS) | `wasm` | **42.90** | 37.73–47.65 | 5.67× | — | — | 108.10 | 391 (93%) | 122.9 | 34.7 | `OK` |
| 12 | .NET 11 (JIT) | `dotnet` | **56.31** | 36.58–67.44 | 7.45× | — | — | 149.55 | 1781 (370%) | 29.4 | 64.0 | `OK` |
| 13 | OCaml 5.5 | `native` | **122.07** | 120.44–124.92 | 16.1× | — | — | 142.79 | 2328 (464%) | 18.5 | 5336.6 | `OK` |
| 14 | Haskell (GHC -O2) | `native` | **127.36** | 107.76–160.19 | 16.8× | — | — | 145.95 | 3953 (729%) | 502.4 | 4007.5 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | **232.08** | 232.08–232.08 | 30.7× | 0.89× | — | 279.76 | 406 (132%) | 147.7 | 516.6 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `10` — I/O-Bound Network & FS — 16 TCP Conns × 256 Reqs + 128×4 KiB Batch FS

![10_io_bound_net_fs](./figures/10_io_bound_net_fs.svg)

- **Workload Profile**: Exercises real host OS networking and filesystem paths: 16 concurrent loopback TCP connections exchanging 256 request/reply frames each, followed by 128 × 4 KiB two-phase batch file writes and sequential reads. Expected output checksum: `38150853ec9246ac`.
- **Wave 5 Analysis**: Keel Native improves 181.00→175.06 ms (1.03×) (ahead of Java 25 at 184.48 ms and Node V8 at 232.59 ms), and Keel WASM edges faster at 495.65→486.90 ms (1.02×). Keel CLR is nearly flat (231.84→233.12 ms (0.99×)), while Keel JVM regresses 266.36→297.00 ms (0.90×). Peer baselines also ran slower on `10` in the Wave 5 session (see drift table).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | .NET 11 (NativeAOT) | `dotnet` | **90.76** | 90.09–91.94 | 1.00× | — | — | 105.82 | 844 (223%) | 18.7 | 2457.5 | `OK` |
| 2 | .NET 11 (JIT) | `dotnet` | **91.44** | 87.70–102.37 | 1.01× | — | — | 174.52 | 2125 (252%) | 31.4 | 64.0 | `OK` |
| 3 | GraalVM 25 Native | `jvm` | **111.55** | 111.39–116.06 | 1.23× | — | — | 122.03 | 1688 (345%) | 61.5 | 13836.0 | `OK` |
| 4 | Haskell (GHC -O2) | `native` | **132.84** | 108.22–145.28 | 1.46× | — | — | 154.72 | 953 (173%) | 86.9 | 4007.5 | `OK` |
| 5 | Rust (-O3) | `native` | **139.31** | 121.10–167.29 | 1.53× | — | — | 143.29 | 578 (99%) | 5.9 | 211.5 | `OK` |
| 6 | Go | `native` | **143.49** | 133.52–154.17 | 1.58× | — | — | 104.54 | 703 (114%) | 16.0 | 3401.0 | `OK` |
| 7 | C (Clang -O3) | `native` | **146.72** | 109.04–377.17 | 1.62× | — | — | 167.79 | 750 (100%) | 5.8 | 170.5 | `OK` |
| 8 | OCaml 5.5 | `native` | **161.70** | 141.07–213.06 | 1.78× | — | — | 200.14 | 1297 (173%) | 14.2 | 5336.6 | `OK` |
| 9 | **Keel Native** | `keel` | **175.06** | 174.86–175.86 | 1.93× | 1.03× | — | 204.56 | 562 (69%) | 37.8 | 951.0 | `OK` |
| 10 | GraalVM 25 (JIT) | `jvm` | **179.25** | 175.45–286.12 | 1.97× | — | — | 682.27 | 5812 (220%) | 332.0 | 7.5 | `OK` |
| 11 | Java 25 (HotSpot JIT) | `jvm` | **184.48** | 177.18–243.03 | 2.03× | — | — | 630.70 | 5781 (263%) | 131.4 | 7.5 | `OK` |
| 12 | Node V8 (JS) | `wasm` | **232.59** | 216.84–343.25 | 2.56× | — | — | 332.47 | 1875 (83%) | 141.6 | 34.7 | `OK` |
| 13 | **Keel CLR** | `dotnet` | **233.12** | 231.30–241.81 | 2.57× | 0.99× | — | 638.39 | 2344 (177%) | 101.3 | 725.5 | `OK` |
| 14 | **Keel JVM** | `jvm` | **297.00** | 283.60–297.08 | 3.27× | 0.90× | — | 606.39 | 2438 (137%) | 164.4 | 638.4 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | **486.90** | 486.90–486.90 | 5.36× | 1.02× | — | 529.89 | 938 (167%) | 178.3 | 549.7 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `11` — High-Concurrency Async Reactor — 512 Tasks (128 TCP + 384 Timers/Channels)

![11_async_heavy](./figures/11_async_heavy.svg)

- **Workload Profile**: Multiplexes 512 concurrent async tasks (128 non-blocking loopback TCP streams + 384 monotonic sleep timers and fan-in channels) on each target's native reactor. Expected output checksum: `874099979b69d662`.
- **Wave 5 Analysis**: All four Keel targets regress modestly vs Wave 4 on this run: Keel Native 31.62→35.91 ms (0.88×) (still ahead of Node V8 at 48.29 ms and OCaml 5.5 at 65.75 ms), Keel JVM 57.65→59.89 ms (0.96×), Keel CLR 61.95→66.58 ms (0.93×), and Keel WASM 173.43→184.03 ms (0.94×). Compare with peer drift on `11` (Java 25 W4/W5 = 0.58×, Go = 0.81×, Node V8 = 0.86×).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W4→W5 | Ctrl→W5 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Go | `native` | **10.50** | 9.50–11.50 | 1.00× | — | — | 26.12 | 266 (352%) | 21.4 | 3390.0 | `OK` |
| 2 | .NET 11 (NativeAOT) | `dotnet` | **15.50** | 12.01–15.51 | 1.48× | — | — | 30.86 | 375 (525%) | 14.2 | 2457.5 | `OK` |
| 3 | .NET 11 (JIT) | `dotnet` | **15.51** | 13.62–15.54 | 1.48× | — | — | 90.18 | 1188 (610%) | 32.1 | 64.0 | `OK` |
| 4 | GraalVM 25 Native | `jvm` | **15.54** | 14.49–15.83 | 1.48× | — | — | 30.93 | 516 (517%) | 22.7 | 13696.0 | `OK` |
| 5 | Haskell (GHC -O2) | `native` | **15.88** | 15.55–16.04 | 1.51× | — | — | 52.03 | 359 (295%) | 27.2 | 4007.5 | `OK` |
| 6 | Java 25 (HotSpot JIT) | `jvm` | **16.52** | 12.27–19.85 | 1.57× | — | — | 425.54 | 1766 (332%) | 100.0 | 6.3 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | **17.46** | 15.25–21.45 | 1.66× | — | — | 449.82 | 2031 (340%) | 277.1 | 6.3 | `OK` |
| 8 | C (Clang -O3) | `native` | **26.14** | 24.68–28.53 | 2.49× | — | — | 39.95 | 125 (88%) | 5.5 | 153.5 | `OK` |
| 9 | Rust (-O3) | `native` | **26.62** | 22.04–26.65 | 2.54× | — | — | 33.06 | 109 (79%) | 5.6 | 186.5 | `OK` |
| 10 | **Keel Native** | `keel` | **35.91** | 31.89–38.28 | 3.42× | 0.88× | — | 46.09 | 156 (81%) | 27.2 | 949.0 | `OK` |
| 11 | Node V8 (JS) | `wasm` | **48.29** | 44.08–51.31 | 4.60× | — | — | 120.57 | 453 (97%) | 138.9 | 34.7 | `OK` |
| 12 | **Keel JVM** | `jvm` | **59.89** | 51.73–68.94 | 5.70× | 0.96× | — | 267.29 | 984 (224%) | 95.8 | 637.6 | `OK` |
| 13 | OCaml 5.5 | `native` | **65.75** | 63.11–66.50 | 6.26× | — | — | 85.28 | 656 (236%) | 30.2 | 5336.6 | `OK` |
| 14 | **Keel CLR** | `dotnet` | **66.58** | 62.10–70.57 | 6.34× | 0.93× | — | 468.99 | 828 (123%) | 69.5 | 723.0 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | **184.03** | 184.03–184.03 | 17.5× | 0.94× | — | 255.01 | 484 (187%) | 171.4 | 545.3 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

---

## 5. Toolchain Provenance & Methodology

- **Measurement Hygiene**: In-process warmup (`in_process (discarded warmup iterations execute inside the same process before measured iterations)`); AOT/Native peers and `Keel Native` / `Keel CLR` / `Keel JVM` run `1 warmup / 3 timed` reps, peer JITs (`HotSpot 25`, `GraalVM 25 JIT`, `.NET 11 JIT`, `Node V8`) run `3 warmup / 5 timed` reps, and `Keel WASM (V8)` runs `0 warmup / 1 timed` rep matching prior baselines (includes V8 Liftoff→TurboFan OSR compile time).
- **Historical 3-OS Datasets**: Earlier macOS arm64 (`Apple M4 Pro`, `darwin_arm64_full.json`) and Linux x86_64 (`i7-12700H`, `linux_x86_64_full.json`) runs remain archived under `results/` alongside [`dashboard.html`](./dashboard.html).

| Key | Version / Flag |
| :--- | :--- |
| `keel` | `keel 1.2.1` |
| `clang` | `clang version 23.1.7 (https://github.com/llvm/llvm-project 6532c21545b74e8dbc62183785d397da73e2442e)` |
| `rustc` | `rustc 1.90.0 (1159e78c4 2025-09-14)` |
| `go` | `go version go1.27.5 windows/amd64` |
| `node` | `v26.15.1` |
| `wasmtime` | `wasmtime 52.0.1 (f2806c6e8 2026-12-22)` |
| `java25` | `openjdk version "25.0.5.1" 2026-11-17 LTS` |
| `javac25` | `javac 25.0.5.1` |
| `dotnet` | `11.0.101` |
| `graal_java` | `openjdk version "25.0.2" 2026-01-20` |
| `native_image` | `native-image 25.0.2 2026-01-20` |
| `ocaml` | `5.5.2` |
| `ghc` | `The Glorious Glasgow Haskell Compilation System, version 9.14.2` |
| `Keel Native flags` | `build --release --opt --no-cache -p <proj> -o <exe>` |
| `Keel WASM (V8) flags` | `--project <proj> --opt --emit-wasm <wasm>` |
| `Keel JVM flags` | `--project <proj> --opt --emit-jvm <jar> (run: java25 -jar <jar>, default JVM flags / no -Xmx)` |
| `Keel CLR flags` | `--project <proj> --opt --emit-clr <dll> (run: dotnet <dll>, default CLR flags)` |
