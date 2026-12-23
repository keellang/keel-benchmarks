# Keel v1.2.0 Illustrated Benchmark Report (`keel-benchmarks v1.0.1`)

Comprehensive 11-workload cross-language performance and footprint report for **Keel v1.2.0** (`keellang/keel @ 400cb6c`, Native ABI v2 + 128-bit portable SIMD + Wave 1–4 4-target optimizations), derived directly from [`wave4_full_benchmark_report.html`](./wave4_full_benchmark_report.html) and [`wave4_full_all_langs.json`](./wave4_full_all_langs.json).

- **Verification Status**: **174/174 target rows `OK`**, **0 checksum mismatches** across 11 workloads (`01`–`11`).
- **Reference Host**: `AMD Ryzen 7 7800X3D 8-Core Processor` (16 logical threads, `Windows-11-10.0.26300-SP0`, quiet-host `--scale full`).
- **Interactive Views**: [`wave4_illustrated_report.html`](./wave4_illustrated_report.html) (standalone illustrated editorial HTML) · [`wave4_full_benchmark_report.html`](./wave4_full_benchmark_report.html) (sortable/filterable interactive dashboard) · [`dashboard.html`](./dashboard.html) (historical 3-OS archive).

![Keel v1.2.0 4-Target Pipeline](./figures/00_architecture_pipeline.svg)

---

## 1. Cross-Language Geomean Ranking (`01`–`11`)

![Cross-Language Geomean Ranking](./figures/00_geomean_ranking.svg)

Each workload is normalized to the fastest toolchain on that workload (`1.00×` = fastest), then aggregated via geometric mean so short sub-millisecond kernels (`08`) and multi-hundred-millisecond I/O workloads (`10`) carry equal proportional weight.

| Rank | Toolchain / Target | Category | All 11 (`× Fastest`) | Core `01–07` | Extended `08–11` | Geomean RAM (MB) | Geomean Artifact (KB) | Completed |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Rust WASM (Wasmtime) | `wasm` | **1.39×** | 1.39× | — | 8.9 | 440.1 | 6/11 |
| 2 | GraalVM 25 Native | `jvm` | **1.42×** | 1.41× | 1.44× | 22.9 | 13265.5 | 11/11 |
| 3 | Go | `native` | **1.55×** | 1.47× | 1.71× | 9.5 | 2633.6 | 11/11 |
| 4 | .NET 11 (NativeAOT) | `dotnet` | **1.60×** | 1.52× | 1.73× | 15.9 | 2457.5 | 11/11 |
| 5 | GraalVM 25 (JIT) | `jvm` | **1.60×** | 1.58× | 1.63× | 214.1 | 4.2 | 11/11 |
| 6 | C (Clang -O3) | `native` | **1.64×** | 1.60× | 1.72× | 4.7 | 154.4 | 11/11 |
| 7 | Java 25 (HotSpot JIT) | `jvm` | **1.67×** | 1.87× | 1.37× | 82.3 | 4.2 | 11/11 |
| 8 | Rust (-O3) | `native` | **1.91×** | 1.70× | 2.35× | 5.0 | 179.6 | 11/11 |
| 9 | .NET 11 (JIT) | `dotnet` | **2.42×** | 2.11× | 3.09× | 32.8 | 64.0 | 11/11 |
| 10 | **Keel Native** | `keel` | **2.81×** | 2.58× | 3.27× | 18.3 | 956.0 | 11/11 |
| 11 | **Keel CLR** | `dotnet` | **3.48×** | 2.76× | 5.24× | 67.9 | 716.7 | 11/11 |
| 12 | Haskell (GHC -O2) | `native` | **4.07×** | 4.53× | 3.38× | 49.1 | 4007.5 | 11/11 |
| 13 | **Keel JVM** | `jvm` | **4.72×** | 3.60× | 7.56× | 105.8 | 630.2 | 11/11 |
| 14 | OCaml 5.5 | `native` | **4.89×** | 4.36× | 5.97× | 14.1 | 5336.6 | 11/11 |
| 15 | Node V8 (JS) | `wasm` | **7.59×** | 5.36× | 13.9× | 71.9 | 34.7 | 11/11 |
| 16 | **Keel WASM (V8)** | `wasm` | **14.1×** | 10.3× | 24.2× | 96.4 | 543.1 | 11/11 |

### Key Cross-Language Findings

- **Keel Native (`2.81×` geomean across all 11 workloads; `2.58×` on `01–07`)** outperforms **Haskell GHC 9.14** (`4.07×`), **OCaml 5.5** (`4.89×`), and **Node V8 JS** (`7.59×`), while maintaining a 100% safe generational GC (`0` major GCs across all 11 tests) and a ~956 KB self-contained binary.
- **Keel CLR (`3.48×` overall; `2.76×` on `01–07`)** and **Keel JVM (`4.72×` overall; `3.60×` on `01–07`)** compile the exact same verified Keel SSA IR to `.NET 11` CIL and `JDK 21` classfiles (major 65), surpassing native-compiled **Haskell GHC** (`4.53×`) and **OCaml 5.5** (`4.36×`) on the `01–07` core suite.
- **Full 11/11 Workload Coverage on All 4 Keel Targets**: Unlike `Rust WASM (Wasmtime)` (limited to `6/11` workloads because WASI Preview 1 lacks multi-core shared-memory threads and async TCP sockets), `Keel WASM (V8)` completes all `11/11` workloads using `Wasm_abi` v3 + `worker_threads` + `node:net` (note: Keel WASM runs `0w/1r` including V8 Liftoff→TurboFan OSR compile time).

---

## 2. Four-Wave Optimization Trajectory (`Control` → `Wave 4`)

![Keel 4-Wave Evolution](./figures/00_wave_evolution.svg)

| Keel Target | Control (`4edb2f2`) | Wave 2 (`4d59d0a`) | Wave 3 (`1b6189c`) | Wave 4 (`400cb6c`) | Wave 3 → Wave 4 (All) | Control → Wave 4 (`01–07`) | Workloads `OK` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Keel Native** | 108.39 ms | 39.69 ms | 22.59 ms | **17.23 ms** | **1.19×** (11 tests) | **6.29×** | 11/11 |
| **Keel JVM** | 532.93 ms | 58.13 ms | 18.93 ms | **24.07 ms** | **1.38×** (9 tests) | **22.1×** | 11/11 |
| **Keel CLR** | 1,702.3 ms | 144.09 ms | 52.97 ms | **18.44 ms** | **5.02×** (9 tests) | **92.3×** | 11/11 |
| **Keel WASM (V8)** | 11,859.5 ms | 403.74 ms | 130.21 ms | **68.87 ms** | **3.31×** (9 tests) | **172.2×** | 11/11 |

### Wave 4 Architectural Evidence (`INV-081` .. `INV-084`)

#### JVM (JDK 21 / API 34) — `INV-081 · PR #34`
- **Headline shifts**: `08: 308.2ms → 4.24ms · 04: 13.10ms → 5.71ms · 09: 43.03ms → 31.50ms · 10/11 unlocked`
- **LoopKernel hoist_mux_lbl**: u3l lastore 33 → 17 (0 in 12-round loop; 192 redundant stores/blk removed), newarray 1 → 0, remI64 1 → 0
- **JDK 21 LTS & API 34**: classfile major 52 → 65, VarHandle LE views, slice Arrays.equals, Files/FileChannel, sealed KVariant
- **Owned local MutList unwrap**: 06 fannkuch: mutList 27 → 0, klistI64 0 → 27 (escape/alias proof, 64-bit OOB preserved)
- **I64x2/F64x2 SIMD + ForkJoinPool**: 08 ck: 392 → 205 bytecode lines, simdOp 15 → 0, newarray/anewarray 32 → 2
- **Kotlin-coroutine f<id> + NIO Selector**: Direct canCallDirectFast (219/219/232 sites), zero Ctrl allocs, singleton Cont, net_close waiter wakeup

#### CLR (.NET 11 CoreCLR / RyuJIT) — `INV-082 · PR #35`
- **Headline shifts**: `08: 331.9ms → 1.30ms · 04: 89.78ms → 6.22ms · 03: 46.23ms → 10.61ms · 01: 37.65ms → 9.61ms`
- **Modern Roslyn toolchain**: Dropped legacy .NET Framework 4.0 / C# 5; Roslyn csc.dll + QuickJit=false + CommandLineToArgvW rsp_quote
- **aggressiveinlining & safe ldc.r8**: 01 IL: aggressiveinlining 0 → 108, ldc.r8=7 (-0.0/NaN/Inf excluded), immutable CTBL2_=3, bounded localloc <= 64
- **Owned FastListI64 & ByteBuf**: 01 bimodal 60.8ms spikes eliminated; ClassData Unsafe.Add/As; ByteBufPushLit/PushI64 Utf8Formatter
- **Vector128 SIMD + Parallel.For**: 08 ck: 501 → 295 IL lines, SimdOpBoxed 15 → 0, deterministic lowest-index error reporting
- **Coroutine Step_<id> + ValueTask Net**: CanCallFast=219, struct QueueItem + Fiber[], RandomAccess file I/O, ArrayPool + ValueTask sockets

#### WASM (Wasm 1.0 MVP / Node V8) — `INV-084 · PR #36`
- **Headline shifts**: `08: 3291ms → 14.02ms · 02: 1305ms → 159.4ms · 03: 550.6ms → 289.9ms · 10/11 unlocked`
- **Strict Wasm_abi.version = 3**: Exact 7 imports / 4 exports, zero simd128, byte-identical runtime/ & playground/ host, allowNet=false default
- **MVP SIMD + worker_threads**: Scalarized I64x2/F64x2 + lazy SharedArrayBuffer pool with persistent error/exit deopt handlers
- **Dominator CFG stackifier**: Cooper-Harvey-Kennedy dominators + natural-loop RPO: 0 br_tables in 05/06/07/08
- **Flat E|/C|/SB Layer B + WeakRef**: Trusted schema_types fail-closed checks; registerLiveEnumHandle guards nested handles across arena compaction
- **Pooled ByteBuilder & libuv Net**: Copy <= 256B / ownership transfer > 256B; zero-copy fstatSync+readSync; async node:net TCP

#### Native (LLVM -O3 / Windows IOCP) — `INV-083 · PR #37`
- **Headline shifts**: `06: 44.90ms → 11.92ms · 02: 70.82ms → 40.54ms · 07: 20.42ms → 12.77ms · 10: 235.9ms → 194.6ms`
- **Inline ticks_needed fast-check**: 1-byte KeelRtHdr load (offset 16, _Static_asserted) removes 19 external @keel_rt_tick calls in fannkuch
- **Disjoint TBAA + local MutList**: !7..!16 metadata + non-rejoining 64-bit OOB exits let LLVM -O3 hoist i64*/len into registers (3.77× on 06)
- **fastcc retry + old-gen slab pool**: Caller-side 1-shot keel_fast_minor_gc_retry + per-KeelRt <= 256B slab pool (reserved2=0x51AB0001u)
- **KEEL_GC_STRESS 256 KiB default**: Fixes 32 MiB × 50,760 = 1.62 TB memset poison timeout while keeping explicit override & full poison
- **IOCP skip-on-success + direct FS**: FILE_SKIP_COMPLETION_PORT_ON_SUCCESS, KeelIocpOp freelist (inline 4 KiB), FILE_FLAG_SEQUENTIAL_SCAN ReadFile

---

## 3. Memory Footprint, Binary Size & Keel Native GC Telemetry

![Memory Footprint & Keel Native GC](./figures/00_footprint_ram_size.svg)

`KEEL_RT_PROFILE` executes in an isolated unmeasured pass after timed runs so `@keel_fast_call_ok` (`fastcc`) remains active during latency measurement.

| Workload | Warm Med (ms) | Cold Wall (ms) | Peak RSS (MB) | Binary (KB) | Minor GCs | Major GCs | Young Allocs | Young (MB) | Promoted Objs | Peak Old (MB) | Write Barriers | GC Pause (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `01_scalar_hash` | **23.32** | 36.17 | 6.8 | 997.5 | 0 | 0 | 87 | 2.00 | 0 | 0.00 | 10 | **0.00** |
| `02_gc_trees_barriers` | **41.34** | 48.74 | 102.7 | 945.5 | 9 | 0 | 3,953,362 | 296.57 | 314,785 | 23.85 | 4,098 | **13.20** |
| `03_json_ast_utf8` | **21.13** | 33.59 | 43.3 | 1011.0 | 1 | 0 | 555,833 | 36.63 | 15,007 | 1.26 | 11 | **0.70** |
| `04_async_concurrency` | **3.57** | 10.39 | 10.5 | 939.0 | 0 | 0 | 22,984 | 1.39 | 0 | 0.04 | 210 | **0.00** |
| `05_nbody_f64` | **35.87** | 46.53 | 5.2 | 935.5 | 0 | 0 | 47 | 0.00 | 0 | 0.00 | 4 | **0.00** |
| `06_fannkuch_redux` | **11.34** | 20.69 | 5.2 | 919.5 | 0 | 0 | 49 | 0.00 | 0 | 0.00 | 1 | **0.00** |
| `07_ds_dijkstra_sort` | **15.20** | 20.62 | 37.2 | 961.0 | 0 | 0 | 38,924 | 8.97 | 0 | 0.00 | 3 | **0.00** |
| `08_cpu_parallel_simd` | **0.57** | 8.77 | 6.4 | 927.5 | 7 | 0 | 5,271,605 | 241.50 | 94 | 0.10 | 2 | **0.05** |
| `09_concurrent_heavy` | **22.65** | 37.19 | 37.1 | 944.5 | 0 | 0 | 153,120 | 8.64 | 0 | 0.07 | 510 | **0.00** |
| `10_io_bound_net_fs` | **181.00** | 177.10 | 37.8 | 971.0 | 0 | 0 | 135,409 | 10.14 | 0 | 0.01 | 34 | **0.00** |
| `11_async_heavy` | **31.62** | 50.22 | 27.2 | 968.5 | 0 | 0 | 22,506 | 5.07 | 0 | 0.10 | 643 | **0.00** |

---

## 4. Per-Workload Illustrated Deep Dives (`01`–`11`)

### `01` — Scalar Hash — BLAKE2b 4 MiB + 1M Scalar Loop

![01_scalar_hash](./figures/01_scalar_hash.svg)

- **Workload Profile**: Measures 64-bit bitwise rotation (`rotr64`), unaligned little-endian loads, and unboxed array indexing over a 4 MiB buffer plus a 1M-iteration scalar mixing loop. Expected output checksum: `5a608c385b7ae798`.
- **Wave 4 Analysis**: Keel CLR reaches top-tier managed speed via `aggressiveinlining` + owned `FastListI64` (`INV-082`), while Keel Native, WASM (Layer B native i64), and JVM cluster tightly at 23–27 ms ahead of Haskell GHC (34.57 ms) and OCaml 5.5 (88.08 ms) with zero GC collections.

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Rust (-O3) | `native` | **5.98** | 5.59–6.51 | 1.00× | — | — | 15.25 | 31 (28%) | 4.8 | 168.5 | `OK` |
| 2 | C (Clang -O3) | `native` | **6.87** | 6.38–7.56 | 1.15× | — | — | 12.37 | 31 (26%) | 4.4 | 151.5 | `OK` |
| 3 | Rust WASM (Wasmtime) | `wasm` | **7.40** | 7.15–7.60 | 1.24× | — | — | 39.70 | 0 (0%) | 8.9 | 433.1 | `OK` |
| 4 | .NET 11 (NativeAOT) | `dotnet` | **7.43** | 7.37–8.41 | 1.24× | — | — | 18.45 | 47 (73%) | 10.2 | 2457.5 | `OK` |
| 5 | GraalVM 25 Native | `jvm` | **7.51** | 7.42–7.70 | 1.26× | — | — | 18.85 | 47 (80%) | 10.3 | 13144.0 | `OK` |
| 6 | .NET 11 (JIT) | `dotnet` | **7.70** | 7.36–8.07 | 1.29× | — | — | 51.94 | 78 (48%) | 23.9 | 64.0 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | **7.79** | 7.59–22.02 | 1.30× | — | — | 171.03 | 578 (202%) | 147.6 | 5.9 | `OK` |
| 8 | Go | `native` | **9.53** | 8.90–10.42 | 1.59× | — | — | 17.37 | 47 (99%) | 6.9 | 2467.5 | `OK` |
| 9 | **Keel CLR** | `dotnet` | **14.16** | 10.69–14.31 | 2.37× | 2.66× | 991.0× | 203.67 | 250 (101%) | 50.9 | 772.5 | `OK` |
| 10 | Java 25 (HotSpot JIT) | `jvm` | **15.30** | 13.23–18.42 | 2.56× | — | — | 141.92 | 516 (169%) | 51.7 | 5.9 | `OK` |
| 11 | **Keel Native** | `keel` | **23.32** | 20.93–23.62 | 3.90× | 0.67× | 3.56× | 36.17 | 94 (38%) | 6.8 | 997.5 | `OK` |
| 12 | **Keel WASM (V8)** | `wasm` | **25.36** | 25.36–25.36 | 4.24× | 1.10× | 4345.0× | 99.31 | 109 (115%) | 74.9 | 611.7 | `OK` |
| 13 | **Keel JVM** | `jvm` | **27.34** | 20.06–46.96 | 4.57× | 0.62× | 398.1× | 210.47 | 484 (151%) | 61.7 | 666.0 | `OK` |
| 14 | Haskell (GHC -O2) | `native` | **34.57** | 33.77–45.24 | 5.78× | — | — | 52.54 | 156 (71%) | 21.9 | 4007.5 | `OK` |
| 15 | OCaml 5.5 | `native` | **88.08** | 87.06–102.18 | 14.7× | — | — | 111.61 | 391 (79%) | 12.9 | 5336.6 | `OK` |
| 16 | Node V8 (JS) | `wasm` | **195.96** | 191.99–214.98 | 32.8× | — | — | 274.52 | 1672 (99%) | 60.9 | 34.7 | `OK` |

### `02` — GC Trees & Write Barriers — Depth 14 + 120 Mutation Rounds

![02_gc_trees_barriers](./figures/02_gc_trees_barriers.svg)

- **Workload Profile**: Stresses generational nursery allocation, survival promotion into old-gen, and remembered-set card/write-barrier overhead across depth-14 binary trees and 120 in-place mutation rounds. C, Rust, and Rust WASM are reported in both idiomatic per-node heap (`malloc`/`Box`) and manual bump-arena modes. Expected output checksum: `83ae29d65168059e`.
- **Wave 4 Analysis**: Keel Native's ABI v2 inline bump-pointer nursery + `<= 256B` old-gen slab pool (`INV-066`/`INV-083`) finishes in 41.34 ms — 3.0× faster than per-node heap Rust (122.87 ms) and C (124.57 ms), and within 1.32× of manual unsafe bump-arena Rust (31.30 ms). Wave 4 flat `E|/C|` handles cut Keel WASM time by 8.74× vs Wave 3.

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Java 25 (HotSpot JIT) | `jvm` | **20.78** | 15.03–28.74 | 1.00× | — | — | 93.95 | 516 (188%) | 546.7 | 3.0 | `OK` |
| 2 | GraalVM 25 Native | `jvm` | **22.11** | 20.28–22.59 | 1.06× | — | — | 39.19 | 94 (73%) | 95.2 | 13128.0 | `OK` |
| 3 | GraalVM 25 (JIT) | `jvm` | **24.29** | 21.31–31.21 | 1.17× | — | — | 121.99 | 625 (192%) | 669.3 | 3.0 | `OK` |
| 4 | Rust WASM (Wasmtime, Arena) | `wasm` | **29.34** | 25.61–31.40 | 1.41× | — | — | 58.26 | 16 (10%) | 8.9 | 445.2 | `OK` |
| 5 | Rust (-O3, Arena) | `native` | **31.30** | 29.14–37.81 | 1.51× | — | — | 35.71 | 125 (49%) | 7.1 | 166.5 | `OK` |
| 6 | C (Clang -O3, Arena) | `native` | **32.90** | 32.85–33.64 | 1.58× | — | — | 45.97 | 125 (47%) | 6.9 | 154.0 | `OK` |
| 7 | **Keel Native** | `keel` | **41.34** | 33.67–46.60 | 1.99× | 1.71× | 9.41× | 48.74 | 156 (40%) | 102.7 | 945.5 | `OK` |
| 8 | **Keel JVM** | `jvm` | **44.09** | 42.73–53.96 | 2.12× | 0.63× | 19.9× | 147.70 | 547 (181%) | 500.3 | 613.4 | `OK` |
| 9 | .NET 11 (JIT) | `dotnet` | **48.07** | 44.14–55.94 | 2.31× | — | — | 119.59 | 422 (93%) | 81.9 | 64.0 | `OK` |
| 10 | Haskell (GHC -O2) | `native` | **48.85** | 16.62–54.14 | 2.35× | — | — | 68.05 | 172 (87%) | 207.6 | 4007.5 | `OK` |
| 11 | **Keel CLR** | `dotnet` | **51.35** | 44.58–54.62 | 2.47× | 1.20× | 55.3× | 214.17 | 375 (100%) | 99.6 | 691.0 | `OK` |
| 12 | .NET 11 (NativeAOT) | `dotnet` | **53.37** | 52.26–55.78 | 2.57× | — | — | 75.12 | 234 (99%) | 66.9 | 2457.5 | `OK` |
| 13 | Go | `native` | **55.40** | 53.33–56.85 | 2.67× | — | — | 63.54 | 250 (105%) | 14.7 | 2470.0 | `OK` |
| 14 | Rust WASM (Wasmtime) | `wasm` | **71.97** | 63.25–84.67 | 3.46× | — | — | 99.99 | 16 (5%) | 8.9 | 444.0 | `OK` |
| 15 | OCaml 5.5 | `native` | **78.43** | 72.01–86.96 | 3.77× | — | — | 95.14 | 344 (102%) | 20.5 | 5336.6 | `OK` |
| 16 | Rust (-O3) | `native` | **122.87** | 119.70–125.10 | 5.91× | — | — | 121.20 | 484 (81%) | 7.0 | 165.0 | `OK` |
| 17 | C (Clang -O3) | `native` | **124.57** | 123.83–129.94 | 5.99× | — | — | 135.71 | 516 (83%) | 6.6 | 154.0 | `OK` |
| 18 | **Keel WASM (V8)** | `wasm` | **149.26** | 149.26–149.26 | 7.18× | 8.74× | 118.1× | 218.07 | 453 (215%) | 181.4 | 514.7 | `OK` |
| 19 | Node V8 (JS) | `wasm` | **184.80** | 176.59–191.18 | 8.89× | — | — | 280.56 | 1969 (122%) | 185.8 | 34.7 | `OK` |

### `03` — JSON AST + Strict UTF-8 + 10k Closure Trampoline

![03_json_ast_utf8](./figures/03_json_ast_utf8.svg)

- **Workload Profile**: Combines recursive algebraic AST allocation, strict byte-level UTF-8 state-machine validation over 2,500 records, and 10,000 constant-stack `Bounce` closure trampoline steps. Expected output checksum: `999fe9e0680cd451`.
- **Wave 4 Analysis**: Keel CLR drops 3.90× in Wave 4 (`46.23 ms -> 11.84 ms`) via `ClassData Unsafe.Add/As` and `Utf8Formatter` byte builders, outperforming Node V8 (15.07 ms). Keel JVM (17.01 ms) and Keel Native (21.13 ms, 3.88× faster than Control) eliminate intermediate string/slice boxes.

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Rust WASM (Wasmtime) | `wasm` | **2.56** | 2.54–2.76 | 1.00× | — | — | 33.61 | 16 (32%) | 8.9 | 462.6 | `OK` |
| 2 | Go | `native` | **4.19** | 4.13–4.63 | 1.64× | — | — | 12.95 | 16 (56%) | 12.0 | 2482.0 | `OK` |
| 3 | OCaml 5.5 | `native` | **4.95** | 4.87–5.15 | 1.93× | — | — | 16.29 | 31 (96%) | 12.6 | 5336.6 | `OK` |
| 4 | Rust (-O3) | `native` | **5.22** | 4.96–5.95 | 2.04× | — | — | 12.69 | 16 (11%) | 4.7 | 180.5 | `OK` |
| 5 | .NET 11 (NativeAOT) | `dotnet` | **5.32** | 4.50–5.50 | 2.08× | — | — | 17.11 | 31 (93%) | 39.0 | 2457.5 | `OK` |
| 6 | GraalVM 25 (JIT) | `jvm` | **5.91** | 3.84–7.59 | 2.31× | — | — | 129.22 | 844 (454%) | 303.8 | 9.0 | `OK` |
| 7 | Java 25 (HotSpot JIT) | `jvm` | **7.17** | 3.66–8.31 | 2.81× | — | — | 113.49 | 609 (379%) | 112.0 | 9.0 | `OK` |
| 8 | GraalVM 25 Native | `jvm` | **7.36** | 6.82–7.43 | 2.88× | — | — | 18.23 | 47 (81%) | 57.6 | 13152.0 | `OK` |
| 9 | C (Clang -O3) | `native` | **8.05** | 7.97–8.15 | 3.15× | — | — | 20.40 | 31 (41%) | 4.9 | 160.0 | `OK` |
| 10 | Haskell (GHC -O2) | `native` | **8.87** | 7.12–15.57 | 3.47× | — | — | 46.05 | 78 (96%) | 95.4 | 4007.5 | `OK` |
| 11 | .NET 11 (JIT) | `dotnet` | **10.24** | 8.38–11.12 | 4.00× | — | — | 68.24 | 141 (99%) | 70.5 | 64.0 | `OK` |
| 12 | **Keel CLR** | `dotnet` | **11.84** | 11.27–13.57 | 4.63× | 3.90× | 40.5× | 225.50 | 250 (96%) | 90.6 | 756.0 | `OK` |
| 13 | Node V8 (JS) | `wasm` | **15.07** | 14.18–19.93 | 5.89× | — | — | 62.47 | 219 (114%) | 75.9 | 34.7 | `OK` |
| 14 | **Keel JVM** | `jvm` | **17.01** | 12.36–19.07 | 6.65× | 0.70× | 9.14× | 165.24 | 859 (401%) | 123.9 | 666.4 | `OK` |
| 15 | **Keel Native** | `keel` | **21.13** | 20.68–22.41 | 8.26× | 1.06× | 3.88× | 33.59 | 94 (25%) | 43.3 | 1011.0 | `OK` |
| 16 | **Keel WASM (V8)** | `wasm` | **288.50** | 288.50–288.50 | 112.8× | 1.91× | 13.1× | 364.38 | 688 (193%) | 107.5 | 573.1 | `OK` |

### `04` — Structured Async Concurrency — 20k Channel Msgs + 100 Cancel Waves

![04_async_concurrency](./figures/04_async_concurrency.svg)

- **Workload Profile**: Evaluates structured `async.scope` task spawning, bounded MPSC/MPMC channel handoff (20,000 messages), and deterministic LIFO `defer` cleanup across 100 cancellation waves. Expected output checksum: `411c1722ca400de8`.
- **Wave 4 Analysis**: Keel Native (3.57 ms, 10.5 MB RSS) ranks #4 overall — beating `.NET 11 NativeAOT` (4.76 ms), `Rust (-O3)` (5.03 ms), `Java 25 HotSpot` (5.92 ms), and `OCaml 5.5` (42.77 ms). Wave 4's struct-based `Step_<id>` coroutine lowering accelerates Keel CLR by 10.0× (`89.78 ms -> 8.98 ms`).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | **2.30** | 2.26–2.50 | 1.00× | — | — | 9.29 | 16 (41%) | 4.3 | 152.5 | `OK` |
| 2 | Go | `native` | **2.59** | 2.08–2.59 | 1.13× | — | — | 9.55 | 31 (167%) | 7.0 | 2645.5 | `OK` |
| 3 | GraalVM 25 Native | `jvm` | **3.41** | 3.38–3.71 | 1.48× | — | — | 15.95 | 94 (215%) | 21.0 | 13232.0 | `OK` |
| 4 | **Keel Native** | `keel` | **3.57** | 3.48–3.58 | 1.55× | 1.00× | 1.01× | 10.39 | 16 (8%) | 10.5 | 939.0 | `OK` |
| 5 | .NET 11 (NativeAOT) | `dotnet` | **4.76** | 4.68–5.38 | 2.07× | — | — | 16.11 | 47 (145%) | 11.3 | 2457.5 | `OK` |
| 6 | Rust (-O3) | `native` | **5.03** | 4.83–5.09 | 2.19× | — | — | 11.64 | 125 (263%) | 4.4 | 188.5 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | **5.31** | 5.07–8.13 | 2.31× | — | — | 118.10 | 922 (548%) | 266.4 | 4.7 | `OK` |
| 8 | Java 25 (HotSpot JIT) | `jvm` | **5.92** | 4.59–6.76 | 2.58× | — | — | 90.10 | 672 (461%) | 69.7 | 4.7 | `OK` |
| 9 | **Keel CLR** | `dotnet` | **8.98** | 7.41–9.59 | 3.91× | 10.00× | 7.44× | 238.59 | 250 (95%) | 81.0 | 698.0 | `OK` |
| 10 | .NET 11 (JIT) | `dotnet` | **12.68** | 12.27–13.12 | 5.52× | — | — | 77.53 | 609 (378%) | 39.7 | 64.0 | `OK` |
| 11 | Node V8 (JS) | `wasm` | **14.02** | 9.53–21.92 | 6.10× | — | — | 51.03 | 172 (111%) | 62.4 | 34.7 | `OK` |
| 12 | **Keel JVM** | `jvm` | **18.47** | 7.98–21.30 | 8.03× | 0.71× | 0.99× | 125.30 | 375 (212%) | 105.6 | 615.9 | `OK` |
| 13 | OCaml 5.5 | `native` | **42.77** | 42.53–44.20 | 18.6× | — | — | 56.38 | 656 (354%) | 11.8 | 5336.6 | `OK` |
| 14 | **Keel WASM (V8)** | `wasm` | **75.24** | 75.24–75.24 | 32.7× | 1.52× | 4.30× | 134.36 | 234 (166%) | 85.9 | 521.5 | `OK` |
| 15 | Haskell (GHC -O2) | `native` | **141.01** | 137.59–141.77 | 61.4× | — | — | 163.05 | 1031 (177%) | 49.4 | 4007.5 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `05` — N-Body Float64 Simulation — CLBG 100k Steps (Non-FMA IEEE-754)

![05_nbody_f64](./figures/05_nbody_f64.svg)

- **Workload Profile**: Runs 100,000 pairwise gravitational steps over 5 bodies in strict IEEE-754 `Float64` (`-ffp-contract=off` to enforce bit-exact cross-architecture checksum parity without FMA drift). Expected output checksum: `401296e3ff33a77e`.
- **Wave 4 Analysis**: All three ahead-of-time / JIT Keel targets converge near native speed: Keel CLR (34.32 ms), Keel Native (35.87 ms, 10.6× over Control), and Keel JVM (36.28 ms, 41.1× over Control) sit within 1.24–1.31× of `C (Clang -O3)` (27.65 ms) and nearly 2× ahead of Haskell GHC (61.11 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | **27.65** | 26.84–27.94 | 1.00× | — | — | 34.21 | 125 (91%) | 3.9 | 151.0 | `OK` |
| 2 | Rust (-O3) | `native` | **28.05** | 27.29–31.62 | 1.01× | — | — | 37.23 | 125 (90%) | 4.3 | 165.5 | `OK` |
| 3 | .NET 11 (NativeAOT) | `dotnet` | **28.27** | 28.22–28.99 | 1.02× | — | — | 43.14 | 125 (97%) | 8.5 | 2457.5 | `OK` |
| 4 | .NET 11 (JIT) | `dotnet` | **28.48** | 28.00–31.38 | 1.03× | — | — | 131.12 | 391 (96%) | 22.0 | 64.0 | `OK` |
| 5 | Java 25 (HotSpot JIT) | `jvm` | **30.01** | 29.19–31.00 | 1.09× | — | — | 102.36 | 344 (110%) | 46.3 | 3.1 | `OK` |
| 6 | Rust WASM (Wasmtime) | `wasm` | **30.15** | 29.71–30.49 | 1.09× | — | — | 63.57 | 16 (10%) | 8.9 | 432.1 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | **30.91** | 30.22–34.19 | 1.12× | — | — | 127.67 | 500 (147%) | 121.2 | 3.1 | `OK` |
| 8 | OCaml 5.5 | `native` | **31.66** | 31.20–32.06 | 1.14× | — | — | 46.20 | 141 (100%) | 11.1 | 5336.6 | `OK` |
| 9 | Go | `native` | **31.88** | 29.70–31.93 | 1.15× | — | — | 38.16 | 141 (106%) | 6.0 | 2464.5 | `OK` |
| 10 | GraalVM 25 Native | `jvm` | **32.12** | 30.54–32.48 | 1.16× | — | — | 41.39 | 141 (92%) | 9.3 | 13132.0 | `OK` |
| 11 | Node V8 (JS) | `wasm` | **32.53** | 31.52–43.71 | 1.18× | — | — | 69.02 | 312 (99%) | 58.3 | 34.7 | `OK` |
| 12 | **Keel CLR** | `dotnet` | **34.32** | 33.35–35.76 | 1.24× | 1.67× | 143.5× | 188.73 | 281 (96%) | 47.8 | 710.0 | `OK` |
| 13 | **Keel Native** | `keel` | **35.87** | 35.16–36.51 | 1.30× | 1.04× | 10.6× | 46.53 | 156 (86%) | 5.2 | 935.5 | `OK` |
| 14 | **Keel JVM** | `jvm` | **36.28** | 33.80–36.51 | 1.31× | 1.00× | 41.1× | 146.25 | 266 (106%) | 55.0 | 620.7 | `OK` |
| 15 | Haskell (GHC -O2) | `native` | **61.11** | 60.57–61.32 | 2.21× | — | — | 74.23 | 250 (97%) | 10.6 | 4007.5 | `OK` |
| 16 | **Keel WASM (V8)** | `wasm` | **87.90** | 87.90–87.90 | 3.18× | 1.20× | 508.0× | 142.67 | 203 (137%) | 79.2 | 534.8 | `OK` |

### `06` — Fannkuch-Redux — CLBG N=9 Permutation Flips

![06_fannkuch_redux](./figures/06_fannkuch_redux.svg)

- **Workload Profile**: Executes heavy in-place integer slice reversal and permutation counting (`N=9`) with tight inner-loop bounds checks. Expected output checksum: `0000001e000021b5`.
- **Wave 4 Analysis**: Wave 4's headline native win (`INV-083`): replacing external `@keel_rt_tick` calls with an inline 1-byte `ticks_needed` load and adding disjoint TBAA metadata lets LLVM `-O3` keep `MutList[Int]` base/len pointers in registers, cutting Keel Native from 44.90 ms to 11.34 ms (3.96× vs Wave 3, 30.6× vs Control — beating Java 25 HotSpot at 13.44 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | .NET 11 (NativeAOT) | `dotnet` | **7.95** | 7.62–9.41 | 1.00× | — | — | 21.85 | 31 (70%) | 8.5 | 2457.5 | `OK` |
| 2 | GraalVM 25 Native | `jvm` | **8.80** | 8.70–8.97 | 1.11× | — | — | 19.09 | 47 (73%) | 9.3 | 13124.0 | `OK` |
| 3 | Rust WASM (Wasmtime) | `wasm` | **9.07** | 9.04–10.39 | 1.14× | — | — | 38.80 | 16 (22%) | 8.9 | 434.6 | `OK` |
| 4 | .NET 11 (JIT) | `dotnet` | **9.40** | 9.01–10.34 | 1.18× | — | — | 50.52 | 109 (96%) | 21.6 | 64.0 | `OK` |
| 5 | Rust (-O3) | `native` | **9.54** | 7.96–9.90 | 1.20× | — | — | 15.22 | 31 (24%) | 4.3 | 172.5 | `OK` |
| 6 | C (Clang -O3) | `native` | **9.79** | 8.76–9.99 | 1.23× | — | — | 14.58 | 47 (37%) | 3.9 | 149.0 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | **9.91** | 8.85–10.23 | 1.25× | — | — | 108.23 | 406 (185%) | 122.5 | 1.6 | `OK` |
| 8 | OCaml 5.5 | `native` | **10.38** | 10.04–10.66 | 1.30× | — | — | 21.60 | 47 (83%) | 9.0 | 5336.6 | `OK` |
| 9 | Go | `native` | **10.41** | 9.39–10.45 | 1.31× | — | — | 16.62 | 47 (93%) | 5.9 | 2461.0 | `OK` |
| 10 | Node V8 (JS) | `wasm` | **11.11** | 10.55–19.57 | 1.40× | — | — | 48.78 | 141 (97%) | 56.8 | 34.7 | `OK` |
| 11 | **Keel Native** | `keel` | **11.34** | 11.26–11.69 | 1.43× | 3.96× | 30.6× | 20.69 | 47 (24%) | 5.2 | 919.5 | `OK` |
| 12 | Java 25 (HotSpot JIT) | `jvm` | **13.44** | 10.09–16.47 | 1.69× | — | — | 84.17 | 234 (131%) | 46.4 | 1.6 | `OK` |
| 13 | **Keel JVM** | `jvm` | **20.83** | 19.17–26.83 | 2.62× | 1.00× | 39.1× | 154.35 | 328 (159%) | 55.1 | 610.5 | `OK` |
| 14 | **Keel CLR** | `dotnet` | **21.81** | 19.97–24.29 | 2.74× | 2.66× | 158.3× | 167.04 | 219 (93%) | 46.3 | 685.5 | `OK` |
| 15 | Haskell (GHC -O2) | `native` | **26.11** | 24.38–31.29 | 3.28× | — | — | 38.45 | 125 (103%) | 42.6 | 4007.5 | `OK` |
| 16 | **Keel WASM (V8)** | `wasm` | **44.68** | 44.68–44.68 | 5.62× | 1.75× | 616.5× | 102.03 | 109 (106%) | 72.1 | 512.3 | `OK` |

### `07` — Data Structures — 200k Sieve + 65k MergeSort + 4×2048 Dijkstra

![07_ds_dijkstra_sort](./figures/07_ds_dijkstra_sort.svg)

- **Workload Profile**: Combines prime sieve bit/array scanning (200k), functional/imperative MergeSort (65k integers), and priority-queue Dijkstra shortest paths (4×2,048-node graphs). Expected output checksum: `5a2aa0248781b8d7`.
- **Wave 4 Analysis**: Keel CLR improves 2.92× in Wave 4 to 12.52 ms, followed closely by Keel Native (15.20 ms, 9.08× vs Control), Keel JVM (16.39 ms), and Keel WASM (22.79 ms — beating both Node V8 JS at 27.44 ms and OCaml 5.5 at 37.04 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | **3.72** | 3.70–4.64 | 1.00× | — | — | 9.61 | 16 (12%) | 4.9 | 152.0 | `OK` |
| 2 | Go | `native` | **4.66** | 4.61–5.19 | 1.25× | — | — | 12.81 | 16 (53%) | 10.6 | 2467.0 | `OK` |
| 3 | Rust (-O3) | `native` | **4.71** | 4.45–4.79 | 1.27× | — | — | 11.26 | 16 (11%) | 5.2 | 168.5 | `OK` |
| 4 | Rust WASM (Wasmtime) | `wasm` | **5.00** | 4.71–5.07 | 1.35× | — | — | 40.03 | 16 (27%) | 8.9 | 435.0 | `OK` |
| 5 | .NET 11 (NativeAOT) | `dotnet` | **5.01** | 4.73–5.36 | 1.35× | — | — | 18.05 | 31 (101%) | 12.2 | 2457.5 | `OK` |
| 6 | GraalVM 25 Native | `jvm` | **5.73** | 5.08–7.30 | 1.54× | — | — | 15.45 | 31 (57%) | 14.9 | 13132.0 | `OK` |
| 7 | Haskell (GHC -O2) | `native` | **6.88** | 6.58–7.03 | 1.85× | — | — | 18.38 | 47 (118%) | 19.2 | 4007.5 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | **7.95** | 6.44–14.26 | 2.14× | — | — | 106.26 | 375 (214%) | 132.2 | 3.2 | `OK` |
| 9 | Java 25 (HotSpot JIT) | `jvm` | **8.60** | 7.94–11.00 | 2.31× | — | — | 85.09 | 312 (199%) | 63.0 | 3.2 | `OK` |
| 10 | .NET 11 (JIT) | `dotnet` | **8.63** | 6.53–8.84 | 2.32× | — | — | 58.33 | 94 (88%) | 27.0 | 64.0 | `OK` |
| 11 | **Keel CLR** | `dotnet` | **12.52** | 12.45–13.79 | 3.37× | 2.92× | 152.5× | 169.22 | 188 (89%) | 52.7 | 720.0 | `OK` |
| 12 | **Keel Native** | `keel` | **15.20** | 14.82–15.46 | 4.09× | 1.34× | 9.08× | 20.62 | 62 (28%) | 37.2 | 961.0 | `OK` |
| 13 | **Keel JVM** | `jvm` | **16.39** | 14.10–18.05 | 4.41× | 0.95× | 22.6× | 171.03 | 438 (171%) | 89.0 | 638.5 | `OK` |
| 14 | **Keel WASM (V8)** | `wasm` | **22.79** | 22.79–22.79 | 6.13× | 1.47× | 496.1× | 82.58 | 141 (173%) | 72.3 | 553.0 | `OK` |
| 15 | Node V8 (JS) | `wasm` | **27.44** | 21.41–28.62 | 7.38× | — | — | 78.04 | 359 (129%) | 68.7 | 34.7 | `OK` |
| 16 | OCaml 5.5 | `native` | **37.04** | 36.03–39.91 | 9.97× | — | — | 59.72 | 156 (90%) | 14.9 | 5336.6 | `OK` |

### `08` — Multi-Core Parallel + 128-bit SIMD — 4,096 Chunks Across All Cores

![08_cpu_parallel_simd](./figures/08_cpu_parallel_simd.svg)

- **Workload Profile**: Dispatches 4,096 independent chunks across all 16 logical CPU threads via disentangled `par.map` worker nurseries (`INV-060`) running 128-bit `I64x2`/`F64x2` vector kernels (`INV-065`). Expected output checksum: `552a587ebbf5e3d0`.
- **Wave 4 Analysis**: Every Keel backend achieves hardware parallel + vector scaling in Wave 4: Keel Native hits 0.57 ms (within 0.06 ms of Go and faster than OCaml 0.85 ms & .NET 11 JIT 0.94 ms); Keel CLR drops 270.8× (`331.86 ms -> 1.23 ms`) via `Vector128` + `Parallel.For`; Keel JVM drops 63.8× (`308.19 ms -> 4.83 ms`) via `ForkJoinPool`; and Keel WASM drops 263.3× (`3,290.5 ms -> 12.50 ms`) via `worker_threads` + `SharedArrayBuffer`, beating single-threaded Node JS (79.53 ms) by 6.36×.

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | GraalVM 25 Native | `jvm` | **0.21** | 0.20–0.23 | 1.00× | — | — | 13.07 | 16 (51%) | 9.8 | 13136.0 | `OK` |
| 2 | C (Clang -O3) | `native` | **0.24** | 0.23–0.24 | 1.12× | — | — | 7.36 | 0 (0%) | 4.3 | 152.0 | `OK` |
| 3 | .NET 11 (NativeAOT) | `dotnet` | **0.25** | 0.23–0.28 | 1.18× | — | — | 10.55 | 16 (126%) | 9.1 | 2457.5 | `OK` |
| 4 | Rust (-O3) | `native` | **0.26** | 0.26–0.28 | 1.26× | — | — | 6.94 | 16 (62%) | 4.9 | 183.5 | `OK` |
| 5 | Java 25 (HotSpot JIT) | `jvm` | **0.31** | 0.27–0.35 | 1.48× | — | — | 87.68 | 188 (218%) | 48.7 | 3.1 | `OK` |
| 6 | GraalVM 25 (JIT) | `jvm` | **0.38** | 0.30–0.42 | 1.79× | — | — | 97.30 | 172 (176%) | 123.8 | 3.1 | `OK` |
| 7 | Haskell (GHC -O2) | `native` | **0.46** | 0.46–0.51 | 2.21× | — | — | 18.51 | 31 (150%) | 18.6 | 4007.5 | `OK` |
| 8 | Go | `native` | **0.51** | 0.00–0.52 | 2.43× | — | — | 7.87 | 16 (137%) | 6.8 | 2472.0 | `OK` |
| 9 | **Keel Native** | `keel` | **0.57** | 0.46–0.58 | 2.71× | 0.77× | — | 8.77 | 0 (0%) | 6.4 | 927.5 | `OK` |
| 10 | OCaml 5.5 | `native` | **0.85** | 0.84–0.88 | 4.02× | — | — | 12.76 | 0 (0%) | 9.4 | 5336.6 | `OK` |
| 11 | .NET 11 (JIT) | `dotnet` | **0.94** | 0.73–1.01 | 4.49× | — | — | 50.37 | 62 (102%) | 24.2 | 64.0 | `OK` |
| 12 | **Keel CLR** | `dotnet` | **1.23** | 1.17–5.13 | 5.83× | 270.8× | — | 175.71 | 172 (94%) | 50.7 | 684.5 | `OK` |
| 13 | **Keel JVM** | `jvm` | **4.83** | 4.80–5.37 | 23.0× | 63.8× | — | 114.19 | 375 (298%) | 66.0 | 605.9 | `OK` |
| 14 | **Keel WASM (V8)** | `wasm` | **12.50** | 12.50–12.50 | 59.4× | 263.3× | — | 92.30 | 188 (188%) | 119.1 | 508.1 | `OK` |
| 15 | Node V8 (JS) | `wasm` | **79.53** | 73.97–120.06 | 378.2× | — | — | 112.74 | 734 (97%) | 59.1 | 34.7 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `09` — Contended Concurrency — MPMC Channel + Mutex + Atomic Queue

![09_concurrent_heavy](./figures/09_concurrent_heavy.svg)

- **Workload Profile**: Pushes high-contention OS thread synchronization across MPMC channels, `Mutex` critical sections, `Atomic` work queues, and barrier phases (25,000 items per producer). Expected output checksum: `c3da99b5a11c3c1b`.
- **Wave 4 Analysis**: Keel Native (22.65 ms) matches `Rust (-O3)` (22.22 ms) and `.NET 11 NativeAOT` (22.49 ms) within 2%, while Keel CLR (`127.00 ms -> 27.55 ms`, 4.61× speedup) and Keel JVM (`43.03 ms -> 28.26 ms`, 1.52× speedup) both beat Node V8 (34.58 ms), `.NET 11 JIT` (55.88 ms), Haskell (89.50 ms), and OCaml 5.5 (110.47 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Java 25 (HotSpot JIT) | `jvm` | **5.36** | 5.05–10.15 | 1.00× | — | — | 102.30 | 1047 (663%) | 70.2 | 4.1 | `OK` |
| 2 | GraalVM 25 (JIT) | `jvm` | **6.89** | 5.54–8.03 | 1.29× | — | — | 131.38 | 1203 (642%) | 264.2 | 4.1 | `OK` |
| 3 | Go | `native` | **9.08** | 8.83–9.87 | 1.69× | — | — | 17.05 | 94 (196%) | 7.5 | 2476.5 | `OK` |
| 4 | C (Clang -O3) | `native` | **9.20** | 9.18–9.76 | 1.71× | — | — | 15.77 | 266 (397%) | 4.3 | 153.5 | `OK` |
| 5 | GraalVM 25 Native | `jvm` | **9.54** | 9.18–9.85 | 1.78× | — | — | 23.43 | 203 (287%) | 45.2 | 13232.0 | `OK` |
| 6 | Rust (-O3) | `native` | **22.22** | 21.64–22.64 | 4.14× | — | — | 32.02 | 750 (635%) | 4.9 | 190.0 | `OK` |
| 7 | .NET 11 (NativeAOT) | `dotnet` | **22.49** | 20.47–31.85 | 4.19× | — | — | 51.77 | 250 (215%) | 27.8 | 2457.5 | `OK` |
| 8 | **Keel Native** | `keel` | **22.65** | 22.33–23.65 | 4.22× | 1.04× | — | 37.19 | 94 (32%) | 37.1 | 944.5 | `OK` |
| 9 | **Keel CLR** | `dotnet` | **27.55** | 26.30–28.78 | 5.14× | 4.61× | — | 277.76 | 344 (96%) | 89.7 | 705.5 | `OK` |
| 10 | **Keel JVM** | `jvm` | **28.26** | 25.53–57.96 | 5.27× | 1.52× | — | 155.07 | 750 (272%) | 158.2 | 619.9 | `OK` |
| 11 | Node V8 (JS) | `wasm` | **34.58** | 33.64–42.61 | 6.45× | — | — | 81.89 | 391 (105%) | 60.7 | 34.7 | `OK` |
| 12 | .NET 11 (JIT) | `dotnet` | **55.88** | 44.01–63.50 | 10.4× | — | — | 130.02 | 2578 (513%) | 28.9 | 64.0 | `OK` |
| 13 | Haskell (GHC -O2) | `native` | **89.50** | 83.53–112.32 | 16.7× | — | — | 120.93 | 2766 (685%) | 496.1 | 4007.5 | `OK` |
| 14 | OCaml 5.5 | `native` | **110.47** | 108.64–111.60 | 20.6× | — | — | 126.43 | 2125 (468%) | 18.3 | 5336.6 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | **206.52** | 206.52–206.52 | 38.5× | 2.11× | — | 274.25 | 375 (139%) | 84.5 | 530.0 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `10` — I/O-Bound Network & FS — 16 TCP Conns × 256 Reqs + 128×4 KiB Batch FS

![10_io_bound_net_fs](./figures/10_io_bound_net_fs.svg)

- **Workload Profile**: Exercises real host OS networking and filesystem paths: 16 concurrent loopback TCP connections exchanging 256 request/reply frames each, followed by 128 × 4 KiB two-phase batch file writes and sequential reads. Expected output checksum: `38150853ec9246ac`.
- **Wave 4 Analysis**: Wave 4 unlocks `std.net` / `std.fs` parity across all 4 Keel targets for the first time (`INV-081`..`INV-084`), while Windows IOCP `FILE_SKIP_COMPLETION_PORT_ON_SUCCESS` + inline 4 KiB op freelists speed up Keel Native by 1.30× (`235.94 ms -> 181.00 ms`, ahead of Node V8 at 211.76 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | .NET 11 (NativeAOT) | `dotnet` | **67.30** | 66.79–73.33 | 1.00× | — | — | 87.88 | 1109 (376%) | 18.2 | 2457.5 | `OK` |
| 2 | .NET 11 (JIT) | `dotnet` | **72.00** | 70.72–76.10 | 1.07× | — | — | 146.91 | 2219 (336%) | 30.9 | 64.0 | `OK` |
| 3 | GraalVM 25 Native | `jvm` | **88.75** | 80.14–89.90 | 1.32× | — | — | 96.58 | 1578 (426%) | 60.9 | 13836.0 | `OK` |
| 4 | C (Clang -O3) | `native` | **107.28** | 95.93–143.26 | 1.59× | — | — | 153.96 | 1047 (124%) | 5.7 | 170.5 | `OK` |
| 5 | Haskell (GHC -O2) | `native` | **130.69** | 125.20–301.55 | 1.94× | — | — | 147.12 | 969 (135%) | 86.1 | 4007.5 | `OK` |
| 6 | Go | `native` | **138.14** | 136.23–151.30 | 2.05× | — | — | 143.73 | 656 (112%) | 17.0 | 3401.0 | `OK` |
| 7 | Java 25 (HotSpot JIT) | `jvm` | **140.53** | 139.65–160.86 | 2.09× | — | — | 587.63 | 4781 (295%) | 132.9 | 7.5 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | **147.71** | 136.89–158.97 | 2.19× | — | — | 616.57 | 5531 (331%) | 297.6 | 7.5 | `OK` |
| 9 | Rust (-O3) | `native` | **149.74** | 146.28–186.10 | 2.23× | — | — | 141.99 | 703 (111%) | 5.9 | 211.5 | `OK` |
| 10 | OCaml 5.5 | `native` | **153.17** | 145.84–159.44 | 2.28× | — | — | 162.24 | 1094 (184%) | 15.2 | 5336.6 | `OK` |
| 11 | **Keel Native** | `keel` | **181.00** | 179.21–184.65 | 2.69× | 1.30× | — | 177.10 | 516 (45%) | 37.8 | 971.0 | `OK` |
| 12 | Node V8 (JS) | `wasm` | **211.76** | 207.83–233.53 | 3.15× | — | — | 308.03 | 1750 (86%) | 79.8 | 34.7 | `OK` |
| 13 | **Keel CLR** | `dotnet` | **231.84** | 218.85–233.82 | 3.45× | — | — | 586.94 | 2453 (186%) | 96.2 | 734.5 | `OK` |
| 14 | **Keel JVM** | `jvm` | **266.36** | 256.11–274.46 | 3.96× | — | — | 545.85 | 2391 (133%) | 165.8 | 639.9 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | **495.65** | 495.65–495.65 | 7.37× | — | — | 563.62 | 828 (146%) | 116.9 | 563.0 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `11` — High-Concurrency Async Reactor — 512 Tasks (128 TCP + 384 Timers/Channels)

![11_async_heavy](./figures/11_async_heavy.svg)

- **Workload Profile**: Multiplexes 512 concurrent async tasks (128 non-blocking loopback TCP streams + 384 monotonic sleep timers and fan-in channels) on each target's native reactor. Expected output checksum: `874099979b69d662`.
- **Wave 4 Analysis**: Newly unlocked on JVM (57.65 ms via NIO `Selector` + direct `canCallDirectFast` coroutines), CLR (61.95 ms via `ValueTask` sockets + `ArrayPool`), and WASM (173.43 ms via `node:net`), alongside Keel Native's IOCP reactor at 31.62 ms (ahead of Node V8 at 41.60 ms and OCaml 5.5 at 57.25 ms).

| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Go | `native` | **8.47** | 8.46–9.12 | 1.00× | — | — | 20.93 | 266 (549%) | 20.1 | 3390.0 | `OK` |
| 2 | Java 25 (HotSpot JIT) | `jvm` | **9.65** | 7.67–10.43 | 1.14× | — | — | 402.41 | 1625 (339%) | 86.5 | 6.3 | `OK` |
| 3 | GraalVM 25 (JIT) | `jvm` | **11.88** | 11.75–13.07 | 1.40× | — | — | 426.89 | 1828 (354%) | 284.3 | 6.3 | `OK` |
| 4 | .NET 11 (JIT) | `dotnet` | **15.38** | 14.09–15.46 | 1.82× | — | — | 70.39 | 438 (254%) | 31.6 | 64.0 | `OK` |
| 5 | .NET 11 (NativeAOT) | `dotnet` | **15.49** | 13.74–18.97 | 1.83× | — | — | 26.28 | 188 (269%) | 13.5 | 2457.5 | `OK` |
| 6 | Haskell (GHC -O2) | `native` | **15.53** | 15.32–16.04 | 1.83× | — | — | 32.34 | 203 (222%) | 27.0 | 4007.5 | `OK` |
| 7 | GraalVM 25 Native | `jvm` | **15.68** | 14.56–15.92 | 1.85× | — | — | 32.30 | 234 (275%) | 22.2 | 13696.0 | `OK` |
| 8 | Rust (-O3) | `native` | **22.35** | 20.35–24.66 | 2.64× | — | — | 28.48 | 94 (74%) | 5.5 | 186.5 | `OK` |
| 9 | C (Clang -O3) | `native` | **24.20** | 23.19–27.52 | 2.86× | — | — | 30.91 | 109 (83%) | 5.4 | 153.5 | `OK` |
| 10 | **Keel Native** | `keel` | **31.62** | 31.19–43.75 | 3.73× | 0.98× | — | 50.22 | 141 (72%) | 27.2 | 968.5 | `OK` |
| 11 | Node V8 (JS) | `wasm` | **41.60** | 39.19–48.35 | 4.91× | — | — | 115.54 | 438 (103%) | 76.4 | 34.7 | `OK` |
| 12 | OCaml 5.5 | `native` | **57.25** | 55.95–58.28 | 6.76× | — | — | 73.28 | 609 (251%) | 29.8 | 5336.6 | `OK` |
| 13 | **Keel JVM** | `jvm` | **57.65** | 52.53–61.90 | 6.81× | — | — | 247.52 | 1156 (278%) | 98.6 | 638.9 | `OK` |
| 14 | **Keel CLR** | `dotnet` | **61.95** | 61.51–67.38 | 7.32× | — | — | 415.82 | 781 (126%) | 75.0 | 732.5 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | **173.43** | 173.43–173.43 | 20.5× | — | — | 240.66 | 406 (170%) | 109.8 | 560.8 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

---

## 5. Toolchain Provenance & Methodology

- **Measurement Hygiene**: In-process warmup (`in_process (discarded warmup iterations execute inside the same process before measured iterations)`); AOT/Native targets run `1 warmup / 3 timed` reps, JIT targets (`HotSpot 25`, `GraalVM 25 JIT`, `.NET 11 JIT`, `Keel JVM`, `Keel CLR`, `Node V8`) run `3 warmup / 5 timed` reps, and `Keel WASM (V8)` runs `0 warmup / 1 timed` rep matching historical Control/Wave 2/Wave 3 baselines.
- **Historical 3-OS Datasets**: Earlier macOS arm64 (`Apple M4 Pro`, `darwin_arm64_full.json`) and Linux x86_64 (`i7-12700H`, `linux_x86_64_full.json`) runs remain archived under `results/` alongside [`dashboard.html`](./dashboard.html).

| Key | Version / Flag |
| :--- | :--- |
| `keel` | `keel 1.2.0` |
| `clang` | `clang version 23.1.7 (https://github.com/llvm/llvm-project 6532c21545b74e8dbc62183785d397da73e2442e)` |
| `rustc` | `rustc 1.90.0 (1159e78c4 2025-09-14)` |
| `go` | `go version go1.27.5 windows/amd64` |
| `node` | `v26.15.1` |
| `wasmtime` | `wasmtime 52.0.0 (78604e5c0 2026-12-21)` |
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
