# Keel Control-Case Benchmark Report (`main @ 4edb2f2` · ABI v2 + SIMD + JVM + CLR)

Updated **Windows x64** control baseline (`AMD Ryzen 7 7800X3D 8-Core Processor`, `keellang/keel @ 4edb2f271d7bd148e7bfcdcd7e5688e1080e86d5`) across **16 toolchains** including **Keel Native (ABI v2, `--release --opt`)**, **Keel WASM (V8)**, **Keel JVM (HotSpot 25)**, and **Keel CLR (.NET 11)** after Wave 1–3 optimizations, ABI v2 (`INV-066`), JVM (`INV-067`), CLR (`INV-068`), and `INV-069` executable-relative runtime discovery. macOS arm64 and Linux x86_64 datasets remain historical `v0.9 P3` / `v1.0.0` runs.

## Platforms & Measurement Hygiene

- **Windows x64 (Control Baseline)** (`windows_amd64_full.json`): 16 toolchains (incl. Keel Native ABI v2, WASM, JVM, CLR, GraalVM 25 Native, .NET 11 NativeAOT, OCaml 5.5, GHC)
- **macOS arm64 (v0.9 P3 Historical)** (`darwin_arm64_full.json`): 11 toolchains (Apple M4 Pro 48 GiB; historical v0.9 P3 / v1.0.0 baseline)
- **Linux x86_64 (v0.9 P3 Historical)** (`linux_x86_64_full.json`): 8 toolchains (i7-12700H 62 GiB, true peak RSS via build/measure_rss; historical v0.9 P3 / v1.0.0 baseline)
- **Unprofiled Keel timing**: `KEEL_RT_PROFILE` runs in a separate unmeasured 1-rep pass after warm/cold runs so `@keel_fast_call_ok` stays active during timed runs.
- **Pinned runtimes & warmup model**: `run_bench.py` pins `KEEL_RUNTIME_DIR` and `KEEL_STD_DIR` explicitly; discarded warmup iterations execute in-process before measured iterations (`warmup_model: in_process`).
- **Float64 cross-arch parity**: Clang compiled with `-ffp-contract=off` to match exact IEEE-754 non-FMA rounding across x86_64 and arm64. On macOS arm64 (historical), OCaml 5.5 emits hardware `fmadd` on `05_nbody_f64` (`401296e3ff33f989` vs `401296e3ff33a77e`).

## Keel v1.0.0 (`e059eaf`) vs Latest `main` Interleaved A/B (Windows x64, 10 timed runs each)

| Benchmark | v1.0.0 Med (ms) | v1.0.0 GC (ms) | `main` Med (ms) | `main` GC (ms) | Speedup | Young Allocs (v1.0.0 → `main`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 01_scalar_hash | 535.82 | 0.14 | 74.62 | 0.00 | **7.18×** | 688,274 → 88 |
| 02 02_gc_trees_barriers | 512.20 | 179.01 | 472.54 | 179.35 | **1.08×** | 3,986,284 → 3,986,271 |
| 03 03_json_ast_utf8 | 109.87 | 11.21 | 95.42 | 15.79 | **1.15×** | 790,569 → 707,927 |
| 04 04_async_concurrency | 5.84 | 0.01 | 5.71 | 0.00 | **1.02×** | 44,277 → 22,994 |
| 05 05_nbody_f64 | 625.56 | 0.09 | 394.47 | 0.04 | **1.59×** | 1,700,097 → 700,054 |
| 06 06_fannkuch_redux | 429.83 | 0.35 | 385.51 | 0.42 | **1.11×** | 4,030,896 → 4,030,887 |
| 07 07_ds_dijkstra_sort | 167.99 | 0.44 | 143.49 | 0.40 | **1.17×** | 440,291 → 350,175 |

## Historical Stage v0.9 P2 → P3 Keel Native Speedup

| Benchmark | Windows P2 (ms) | Windows P3 (ms) | Win Speedup | macOS P2 (ms) | macOS P3 (ms) | Mac Speedup | Linux P2 (ms) | Linux P3 (ms) | Linux Speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01_scalar_hash* | 3738.49 | 83.10 | **44.99×** | 1564.42 | 304.69 | **5.13×** | 2063.47 | 379.29 | **5.44×** |
| 02_gc_trees_barriers | 1572.15 | 389.03 | **4.04×** | 481.93 | 233.48 | **2.06×** | 691.03 | 312.89 | **2.21×** |
| 03_json_ast_utf8 | 152.84 | 82.00 | **1.86×** | 76.85 | 52.64 | **1.46×** | 113.72 | 77.82 | **1.46×** |
| 04_async_concurrency | 8.85 | 3.62 | **2.45×** | 8.74 | 6.37 | **1.37×** | 5.38 | 3.20 | **1.68×** |

\* `01_scalar_hash` P3 combines compiler/runtime P3 (`4.78×` on unmodified source on Windows) plus idiomatic `SIGMA[r % 10]` row indexing (eliminating 29.1M `Option[Int]` box allocations).

## Keel Native GC & Footprint Summary (P3, 2 MiB Nursery / 16 MiB Major Threshold)

| Benchmark | Win Warm (ms) | Win RAM (MB) | Mac Warm (ms) | Mac RAM (MB) | Linux Warm (ms) | Linux RAM (MB) | Minor GCs | Major GCs | Young Allocs | Peak Old (MB) | GC Time (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01_scalar_hash (BLAKE2b 4MiB + 1M scalar) | 83.10 | 6.8 | 304.69 | 5.4 | 379.29 | 6.0 | 0 | 0 | 88 | 1.00 | 0.00 |
| 02_gc_trees_barriers (Depth 14 + 120 barrier rounds) | 389.03 | 46.4 | 233.48 | 37.4 | 312.89 | 43.8 | 148 | 8 | 3,986,271 | 32.07 | 135.55 |
| 03_json_ast_utf8 (250 records x 10 + 10k trampoline) | 82.00 | 26.7 | 52.64 | 22.7 | 77.82 | 23.5 | 22 | 0 | 707,927 | 11.81 | 9.88 |
| 04_async_concurrency (20k msgs + 100 cancel waves) | 3.62 | 7.1 | 6.37 | 4.5 | 3.20 | 5.1 | 0 | 0 | 22,994 | 0.04 | 0.00 |
| 05_nbody_f64 (CLBG N-Body Float64, 100k steps) | 381.66 | 6.8 | 403.57 | 4.1 | 511.40 | 4.8 | 13 | 0 | 700,054 | 0.00 | 0.03 |
| 06_fannkuch_redux (CLBG Fannkuch-Redux, N=9) | 347.67 | 6.9 | 223.62 | 4.2 | 411.03 | 5.0 | 76 | 0 | 4,030,887 | 0.03 | 0.19 |
| 07_ds_dijkstra_sort (200k Sieve + 65k MergeSort + 4x2048 Dijkstra) | 138.10 | 22.5 | 81.20 | 26.7 | 137.23 | 22.4 | 9 | 0 | 350,175 | 4.69 | 0.39 |

## Benchmark 01_scalar_hash (BLAKE2b 4MiB + 1M scalar) (Checksum `5a608c385b7ae798`)

### Windows x64 (Control Baseline)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 83.10 | 114.11 | 359.4 (55%) | 6.8 | 818.0 | OK |
| Keel WASM (V8) | 110175.15 | 112239.70 | 114281.2 (101%) | 207.2 | 595.1 | OK |
| Keel JVM | 10883.05 | 11071.08 | 87546.9 (99%) | 680.9 | 460.0 | OK |
| Keel CLR | 14028.77 | 16687.74 | 114421.9 (100%) | 95.3 | 639.0 | OK |
| C (Clang -O3) | 7.87 | 15.26 | 31.2 (21%) | 5.0 | 151.5 | OK |
| Rust (-O3) | 5.59 | 12.23 | 31.2 (22%) | 5.3 | 173.0 | OK |
| Rust WASM (Wasmtime) | 10.37 | 45.22 | 15.6 (18%) | 10.3 | 1770.5 | OK |
| Go | 7.83 | 15.94 | 31.2 (74%) | 7.5 | 2477.0 | OK |
| Java 25 (HotSpot JIT) | 9.08 | 142.97 | 421.9 (172%) | 52.4 | 5.1 | OK |
| GraalVM 25 (JIT) | 11.59 | 168.82 | 437.5 (130%) | 146.5 | 5.1 | OK |
| GraalVM 25 Native | 6.99 | 20.28 | 31.2 (20%) | 10.8 | 13128.0 | OK |
| .NET 11 (JIT) | 7.91 | 71.51 | 109.4 (68%) | 26.1 | 39.5 | OK |
| .NET 11 (NativeAOT) | 7.57 | 24.96 | 31.2 (29%) | 11.6 | 1927.5 | OK |
| OCaml 5.5 | 98.61 | 116.89 | 406.2 (74%) | 13.4 | 5224.5 | OK |
| Haskell (GHC -O2) | 34.33 | 63.96 | 156.2 (96%) | 20.4 | 3487.0 | OK |
| Node V8 (JS) | 202.51 | 276.96 | 1703.1 (101%) | 87.3 | 18.5 | OK |

### macOS arm64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 304.69 | 320.38 | 1260.2 (83%) | 5.4 | 538.5 | OK |
| Keel WASM (V8) | TIMEOUT | — | — | — | 589.1 | — |
| C (Clang -O3) | 9.27 | 10.94 | 53.2 (18%) | 2.7 | 33.1 | OK |
| Rust (-O3) | 8.30 | 10.49 | 41.2 (31%) | 3.0 | 501.1 | OK |
| Rust WASM (Wasmtime) | 5.33 | 13.06 | 33.4 (98%) | 10.8 | 2188.4 | OK |
| Go | 7.29 | 9.83 | 32.0 (46%) | 5.4 | 2389.9 | OK |
| Java 25 (HotSpot JIT) | 5.57 | 64.40 | 206.6 (158%) | 50.7 | 5.1 | OK |
| .NET 11 (JIT) | 4.96 | 31.19 | 62.7 (93%) | 42.5 | 39.5 | OK |
| OCaml 5.5 | 59.42 | 64.23 | 249.2 (71%) | 7.0 | 1492.2 | OK |
| Haskell (GHC -O2) | 26.17 | 51.36 | 118.4 (93%) | 85.0 | 21303.0 | OK |
| Node V8 (JS) | 111.75 | 169.73 | 974.7 (101%) | 48.4 | 18.5 | OK |

### Linux x86_64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 379.29 | 417.44 | 1547.2 (100%) | 6.0 | 706.0 | OK |
| C (Clang -O3) | 7.98 | 8.92 | 34.6 (99%) | 2.9 | 16.0 | OK |
| Rust (-O3) | 5.44 | 8.72 | 23.4 (98%) | 3.1 | 475.2 | OK |
| Go | 7.26 | 15.23 | 36.3 (99%) | 5.6 | 2388.0 | OK |
| Java 25 (HotSpot JIT) | 7.30 | 82.85 | 275.1 (182%) | 56.4 | 5.1 | OK |
| .NET 11 (JIT) | 7.38 | 36.33 | 84.9 (90%) | 32.2 | 39.5 | OK |
| .NET 11 (NativeAOT) | 7.67 | 13.14 | 43.6 (82%) | 13.8 | 2060.5 | OK |
| OCaml 5.5 | 59.76 | 80.34 | 244.1 (95%) | 7.4 | 1729.6 | OK |

## Benchmark 02_gc_trees_barriers (Depth 14 + 120 barrier rounds) (Checksum `83ae29d65168059e`)

### Windows x64 (Control Baseline)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 389.03 | 410.79 | 1593.8 (87%) | 46.4 | 763.5 | OK |
| Keel WASM (V8) | 17635.21 | 17535.28 | 21140.6 (119%) | 345.7 | 507.5 | OK |
| Keel JVM | 878.24 | 1112.46 | 8671.9 (116%) | 1432.8 | 416.6 | OK |
| Keel CLR | 2840.85 | 3175.71 | 22343.8 (98%) | 183.7 | 566.0 | OK |
| C (Clang -O3) | 34.27 | 38.55 | 156.2 (53%) | 7.5 | 155.0 | OK |
| Rust (-O3) | 29.10 | 49.31 | 109.4 (43%) | 7.6 | 175.0 | OK |
| Rust WASM (Wasmtime) | 28.04 | 81.25 | 15.6 (10%) | 10.3 | 1773.5 | OK |
| Go | 57.01 | 65.23 | 484.4 (195%) | 16.8 | 2480.0 | OK |
| Java 25 (HotSpot JIT) | 23.18 | 91.66 | 437.5 (155%) | 547.2 | 3.0 | OK |
| GraalVM 25 (JIT) | 24.41 | 124.31 | 640.6 (195%) | 671.8 | 3.0 | OK |
| GraalVM 25 Native | 22.18 | 41.26 | 140.6 (65%) | 94.1 | 13128.0 | OK |
| .NET 11 (JIT) | 47.03 | 118.93 | 453.1 (98%) | 84.0 | 39.5 | OK |
| .NET 11 (NativeAOT) | 38.55 | 72.44 | 218.8 (112%) | 68.7 | 1927.5 | OK |
| OCaml 5.5 | 73.48 | 82.74 | 296.9 (103%) | 21.0 | 5224.5 | OK |
| Haskell (GHC -O2) | 23.65 | 45.16 | 281.2 (249%) | 29.2 | 3487.0 | OK |
| Node V8 (JS) | 189.35 | 290.37 | 2125.0 (132%) | 210.9 | 18.5 | OK |

### macOS arm64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 233.48 | 241.96 | 981.0 (80%) | 37.4 | 504.2 | OK |
| Keel WASM (V8) | 10825.41 | 10794.73 | 12770.7 (117%) | 301.7 | 501.5 | OK |
| C (Clang -O3) | 16.73 | 19.18 | 74.4 (48%) | 6.1 | 33.3 | OK |
| Rust (-O3) | 16.04 | 19.02 | 73.2 (45%) | 5.2 | 503.3 | OK |
| Rust WASM (Wasmtime) | 29.00 | 37.22 | 123.7 (99%) | 12.8 | 2191.6 | OK |
| Go | 31.88 | 36.99 | 234.4 (138%) | 13.7 | 2389.9 | OK |
| Java 25 (HotSpot JIT) | 10.45 | 51.40 | 230.8 (158%) | 431.7 | 3.0 | OK |
| .NET 11 (JIT) | 38.13 | 67.56 | 328.7 (98%) | 72.8 | 39.5 | OK |
| OCaml 5.5 | 46.00 | 52.27 | 184.8 (98%) | 14.6 | 1492.2 | OK |
| Haskell (GHC -O2) | 19.32 | 29.89 | 205.1 (211%) | 92.2 | 21303.0 | OK |
| Node V8 (JS) | 90.85 | 158.36 | 931.7 (117%) | 173.5 | 18.5 | OK |

### Linux x86_64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 312.89 | 328.52 | 1247.7 (100%) | 43.8 | 640.7 | OK |
| C (Clang -O3) | 23.36 | 36.84 | 95.4 (98%) | 5.0 | 16.2 | OK |
| Rust (-O3) | 25.70 | 26.17 | 106.1 (99%) | 5.3 | 480.3 | OK |
| Go | 84.45 | 125.00 | 589.8 (173%) | 12.6 | 2391.4 | OK |
| Java 25 (HotSpot JIT) | 16.01 | 61.77 | 385.6 (190%) | 552.2 | 3.0 | OK |
| .NET 11 (JIT) | 50.40 | 74.70 | 423.0 (100%) | 66.2 | 39.5 | OK |
| .NET 11 (NativeAOT) | 33.35 | 48.44 | 146.9 (99%) | 39.0 | 2060.5 | OK |
| OCaml 5.5 | 59.94 | 64.00 | 257.1 (99%) | 15.0 | 1729.6 | OK |

## Benchmark 03_json_ast_utf8 (250 records x 10 + 10k trampoline) (Checksum `999fe9e0680cd451`)

### Windows x64 (Control Baseline)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 82.00 | 108.50 | 328.1 (47%) | 26.7 | 802.0 | OK |
| Keel WASM (V8) | 3774.39 | 3957.03 | 4328.1 (112%) | 218.0 | 563.6 | OK |
| Keel JVM | 155.54 | 426.78 | 2515.6 (170%) | 696.4 | 450.5 | OK |
| Keel CLR | 479.08 | 1528.53 | 5203.1 (104%) | 110.8 | 620.0 | OK |
| C (Clang -O3) | 11.27 | 14.78 | 46.9 (42%) | 5.4 | 160.0 | OK |
| Rust (-O3) | 6.71 | 15.44 | 31.2 (19%) | 5.3 | 189.5 | OK |
| Rust WASM (Wasmtime) | 3.39 | 34.50 | 15.6 (31%) | 10.3 | 1794.0 | OK |
| Go | 3.62 | 14.69 | 31.2 (115%) | 12.5 | 2489.5 | OK |
| Java 25 (HotSpot JIT) | 6.67 | 105.86 | 484.4 (305%) | 114.1 | 8.0 | OK |
| GraalVM 25 (JIT) | 4.51 | 133.64 | 671.9 (380%) | 297.2 | 8.0 | OK |
| GraalVM 25 Native | 7.26 | 18.53 | 62.5 (48%) | 58.7 | 13148.0 | OK |
| .NET 11 (JIT) | 13.30 | 62.06 | 156.2 (101%) | 72.5 | 39.5 | OK |
| .NET 11 (NativeAOT) | 4.80 | 20.82 | 31.2 (86%) | 38.3 | 1927.5 | OK |
| OCaml 5.5 | 8.00 | 20.91 | 15.6 (34%) | 13.2 | 5224.5 | OK |
| Haskell (GHC -O2) | 11.45 | 28.34 | 93.8 (144%) | 26.4 | 3487.0 | OK |
| Node V8 (JS) | 14.37 | 65.07 | 203.1 (106%) | 103.2 | 18.5 | OK |

### macOS arm64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 52.64 | 58.44 | 257.9 (51%) | 22.7 | 539.0 | OK |
| Keel WASM (V8) | 2243.26 | 2325.78 | 2523.4 (109%) | 191.8 | 557.5 | OK |
| C (Clang -O3) | 3.40 | 7.38 | 16.4 (17%) | 3.0 | 33.5 | OK |
| Rust (-O3) | 4.06 | 10.80 | 21.2 (19%) | 2.7 | 527.0 | OK |
| Rust WASM (Wasmtime) | 3.26 | 13.10 | 27.9 (100%) | 10.8 | 2216.2 | OK |
| Go | 3.34 | 7.11 | 20.2 (37%) | 10.5 | 2390.3 | OK |
| Java 25 (HotSpot JIT) | 3.56 | 49.57 | 226.8 (287%) | 105.4 | 8.0 | OK |
| .NET 11 (JIT) | 8.52 | 37.10 | 93.6 (96%) | 53.7 | 39.5 | OK |
| OCaml 5.5 | 3.37 | 6.93 | 15.1 (93%) | 6.9 | 1492.2 | OK |
| Haskell (GHC -O2) | 10.07 | 32.22 | 100.7 (181%) | 90.3 | 21303.0 | OK |
| Node V8 (JS) | 7.13 | 55.54 | 125.3 (115%) | 65.4 | 18.5 | OK |

### Linux x86_64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 77.82 | 79.13 | 313.0 (100%) | 23.5 | 690.2 | OK |
| C (Clang -O3) | 3.08 | 9.11 | 15.6 (98%) | 2.9 | 20.4 | OK |
| Rust (-O3) | 2.67 | 6.89 | 14.4 (91%) | 2.9 | 509.3 | OK |
| Go | 9.24 | 15.23 | 46.7 (127%) | 12.0 | 2403.8 | OK |
| Java 25 (HotSpot JIT) | 4.69 | 50.56 | 454.8 (465%) | 122.7 | 8.0 | OK |
| .NET 11 (JIT) | 11.66 | 37.58 | 131.4 (99%) | 47.2 | 39.5 | OK |
| .NET 11 (NativeAOT) | 3.85 | 9.22 | 25.1 (98%) | 25.6 | 2060.5 | OK |
| OCaml 5.5 | 3.80 | 8.93 | 23.5 (97%) | 7.2 | 1729.6 | OK |

## Benchmark 04_async_concurrency (20k msgs + 100 cancel waves) (Checksum `411c1722ca400de8`)

### Windows x64 (Control Baseline)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 3.62 | 11.97 | 15.6 (4%) | 7.1 | 768.0 | OK |
| Keel WASM (V8) | 323.62 | 378.21 | 484.4 (129%) | 111.3 | 515.1 | OK |
| Keel JVM | 18.22 | 134.69 | 875.0 (269%) | 356.8 | 423.8 | OK |
| Keel CLR | 66.83 | 231.94 | 1078.1 (97%) | 78.9 | 576.0 | OK |
| Rust (-O3) | 13.52 | 20.87 | 109.4 (112%) | 5.0 | 258.5 | OK |
| Go | 2.54 | 9.40 | 46.9 (224%) | 7.6 | 2655.5 | OK |
| Java 25 (HotSpot JIT) | 4.86 | 92.27 | 812.5 (567%) | 70.9 | 4.9 | OK |
| GraalVM 25 (JIT) | 5.22 | 113.18 | 1031.2 (607%) | 263.5 | 4.9 | OK |
| GraalVM 25 Native | 3.96 | 15.74 | 62.5 (22%) | 25.8 | 13244.0 | OK |
| .NET 11 (JIT) | 7.12 | 78.30 | 468.8 (390%) | 29.4 | 39.5 | OK |
| .NET 11 (NativeAOT) | 5.03 | 23.52 | 171.9 (455%) | 11.9 | 1927.5 | OK |
| OCaml 5.5 | 37.82 | 48.72 | 640.6 (391%) | 12.2 | 5224.5 | OK |
| Haskell (GHC -O2) | 135.39 | 148.72 | 1156.2 (209%) | 40.9 | 3487.0 | OK |

### macOS arm64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 6.37 | 11.31 | 41.7 (14%) | 4.5 | 505.8 | OK |
| Keel WASM (V8) | 207.40 | 262.97 | 336.4 (123%) | 78.6 | 509.1 | OK |
| Rust (-O3) | 17.28 | 19.05 | 239.1 (146%) | 2.3 | 604.0 | OK |
| Go | 0.99 | 6.14 | 12.0 (37%) | 5.3 | 2459.5 | OK |
| Java 25 (HotSpot JIT) | 6.17 | 54.12 | 503.7 (424%) | 67.6 | 4.9 | OK |
| .NET 11 (JIT) | 14.34 | 46.26 | 833.1 (560%) | 45.8 | 39.5 | OK |
| OCaml 5.5 | 22.45 | 25.17 | 372.8 (394%) | 8.0 | 1492.2 | OK |
| Haskell (GHC -O2) | 77.57 | 66.80 | 650.1 (225%) | 80.2 | 21303.0 | OK |

### Linux x86_64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 3.20 | 6.95 | 18.1 (89%) | 5.1 | 649.7 | OK |
| Rust (-O3) | 17.97 | 16.74 | 265.7 (362%) | 2.5 | 580.2 | OK |
| Go | 1.77 | 4.29 | 18.5 (176%) | 7.7 | 2564.8 | OK |
| Java 25 (HotSpot JIT) | 7.52 | 67.13 | 1252.0 (950%) | 90.9 | 4.9 | OK |
| .NET 11 (JIT) | 18.18 | 47.30 | 1255.7 (652%) | 36.9 | 39.5 | OK |
| .NET 11 (NativeAOT) | 8.90 | 14.96 | 277.1 (626%) | 13.4 | 2060.5 | OK |
| OCaml 5.5 | 35.34 | 52.56 | 564.1 (373%) | 22.8 | 1729.6 | OK |

## Benchmark 05_nbody_f64 (CLBG N-Body Float64, 100k steps) (Checksum `401296e3ff33a77e`)

### Windows x64 (Control Baseline)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 381.66 | 334.83 | 1546.9 (87%) | 6.8 | 768.5 | OK |
| Keel WASM (V8) | 44656.73 | 45096.53 | 46859.4 (105%) | 200.9 | 526.2 | OK |
| Keel JVM | 1491.03 | 1748.38 | 12421.9 (103%) | 672.6 | 424.7 | OK |
| Keel CLR | 4926.69 | 5905.76 | 40000.0 (100%) | 91.2 | 579.0 | OK |
| C (Clang -O3) | 31.78 | 37.02 | 125.0 (42%) | 4.4 | 151.0 | OK |
| Rust (-O3) | 30.90 | 37.38 | 125.0 (75%) | 4.9 | 170.0 | OK |
| Rust WASM (Wasmtime) | 34.58 | 68.63 | 15.6 (9%) | 10.3 | 1769.0 | OK |
| Go | 33.54 | 41.47 | 140.6 (96%) | 6.5 | 2474.5 | OK |
| Java 25 (HotSpot JIT) | 32.79 | 105.98 | 375.0 (113%) | 46.9 | 3.1 | OK |
| GraalVM 25 (JIT) | 33.88 | 121.23 | 531.2 (150%) | 137.8 | 3.1 | OK |
| GraalVM 25 Native | 34.54 | 45.18 | 140.6 (44%) | 9.8 | 13132.0 | OK |
| .NET 11 (JIT) | 31.01 | 147.56 | 468.8 (107%) | 24.2 | 39.5 | OK |
| .NET 11 (NativeAOT) | 35.00 | 50.73 | 156.2 (100%) | 10.6 | 1927.5 | OK |
| OCaml 5.5 | 31.64 | 46.94 | 140.6 (98%) | 11.6 | 5224.5 | OK |
| Haskell (GHC -O2) | 63.05 | 81.97 | 265.6 (99%) | 11.8 | 3487.0 | OK |
| Node V8 (JS) | 34.67 | 69.56 | 359.4 (104%) | 85.2 | 18.5 | OK |

### macOS arm64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 403.57 | 440.82 | 1666.1 (87%) | 4.1 | 504.8 | OK |
| Keel WASM (V8) | 26187.97 | 26017.10 | 27198.1 (104%) | 167.4 | 520.1 | OK |
| C (Clang -O3) | 16.23 | 16.75 | 100.0 (29%) | 1.7 | 32.9 | OK |
| Rust (-O3) | 12.83 | 16.07 | 59.7 (40%) | 1.9 | 501.1 | OK |
| Rust WASM (Wasmtime) | 12.36 | 22.11 | 57.9 (100%) | 10.4 | 2187.9 | OK |
| Go | 12.20 | 17.46 | 53.1 (58%) | 4.4 | 2390.5 | OK |
| Java 25 (HotSpot JIT) | 12.64 | 49.28 | 161.7 (119%) | 45.4 | 3.1 | OK |
| .NET 11 (JIT) | 63.58 | 88.23 | 456.0 (99%) | 42.0 | 39.5 | OK |
| OCaml 5.5 | 16.28 | 19.00 | 66.7 (96%) | 5.2 | 1492.2 | FMA (`401296e3ff33f989`) |
| Haskell (GHC -O2) | 15.08 | 34.29 | 68.6 (87%) | 80.0 | 21303.0 | OK |
| Node V8 (JS) | 16.03 | 61.16 | 176.0 (100%) | 45.8 | 18.5 | OK |

### Linux x86_64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 511.40 | 516.10 | 2045.2 (100%) | 4.8 | 649.1 | OK |
| C (Clang -O3) | 20.83 | 26.08 | 86.5 (97%) | 1.8 | 15.8 | OK |
| Rust (-O3) | 20.92 | 24.12 | 91.1 (98%) | 2.1 | 473.6 | OK |
| Go | 20.78 | 28.46 | 89.2 (98%) | 5.5 | 2390.8 | OK |
| Java 25 (HotSpot JIT) | 20.44 | 58.80 | 255.8 (125%) | 50.2 | 3.1 | OK |
| .NET 11 (JIT) | 20.47 | 114.10 | 337.4 (100%) | 29.6 | 39.5 | OK |
| .NET 11 (NativeAOT) | 20.92 | 26.20 | 86.8 (99%) | 12.9 | 2060.5 | OK |
| OCaml 5.5 | 22.65 | 28.25 | 97.6 (98%) | 5.6 | 1729.6 | OK |

## Benchmark 06_fannkuch_redux (CLBG Fannkuch-Redux, N=9) (Checksum `0000001e000021b5`)

### Windows x64 (Control Baseline)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 347.67 | 352.56 | 1328.1 (82%) | 6.9 | 758.5 | OK |
| Keel WASM (V8) | 27544.30 | 27158.24 | 27890.6 (101%) | 156.8 | 502.9 | OK |
| Keel JVM | 814.88 | 973.96 | 7093.8 (105%) | 674.5 | 414.0 | OK |
| Keel CLR | 3452.20 | 4002.03 | 28078.1 (100%) | 97.4 | 562.5 | OK |
| C (Clang -O3) | 8.86 | 14.55 | 31.2 (21%) | 4.4 | 149.0 | OK |
| Rust (-O3) | 8.23 | 14.74 | 31.2 (23%) | 4.9 | 177.0 | OK |
| Rust WASM (Wasmtime) | 9.72 | 43.39 | 15.6 (20%) | 10.3 | 1771.7 | OK |
| Go | 9.84 | 16.70 | 46.9 (88%) | 6.4 | 2471.0 | OK |
| Java 25 (HotSpot JIT) | 12.64 | 83.38 | 234.4 (128%) | 47.2 | 1.6 | OK |
| GraalVM 25 (JIT) | 7.86 | 102.39 | 250.0 (138%) | 134.7 | 1.6 | OK |
| GraalVM 25 Native | 8.68 | 21.70 | 31.2 (23%) | 9.8 | 13124.0 | OK |
| .NET 11 (JIT) | 7.85 | 56.53 | 125.0 (98%) | 24.0 | 39.5 | OK |
| .NET 11 (NativeAOT) | 7.76 | 31.67 | 46.9 (90%) | 10.6 | 1927.5 | OK |
| OCaml 5.5 | 10.10 | 21.72 | 46.9 (88%) | 9.6 | 5224.5 | OK |
| Haskell (GHC -O2) | 26.65 | 40.89 | 171.9 (145%) | 16.1 | 3487.0 | OK |
| Node V8 (JS) | 12.30 | 49.00 | 156.2 (103%) | 83.9 | 18.5 | OK |

### macOS arm64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 223.62 | 323.67 | 946.8 (79%) | 4.2 | 503.6 | OK |
| Keel WASM (V8) | 18127.52 | 18008.21 | 18335.0 (101%) | 125.4 | 496.8 | OK |
| C (Clang -O3) | 13.83 | 13.89 | 68.4 (22%) | 1.7 | 33.0 | OK |
| Rust (-O3) | 14.19 | 13.92 | 65.3 (21%) | 2.0 | 501.1 | OK |
| Rust WASM (Wasmtime) | 6.94 | 16.02 | 39.1 (97%) | 10.4 | 2188.8 | OK |
| Go | 7.15 | 9.96 | 32.5 (44%) | 4.3 | 2389.8 | OK |
| Java 25 (HotSpot JIT) | 8.49 | 40.49 | 143.2 (138%) | 45.0 | 1.6 | OK |
| .NET 11 (JIT) | 7.64 | 34.19 | 81.6 (95%) | 42.0 | 39.5 | OK |
| OCaml 5.5 | 9.14 | 12.93 | 38.4 (95%) | 3.0 | 1492.2 | OK |
| Haskell (GHC -O2) | 19.35 | 31.17 | 107.5 (108%) | 80.1 | 21303.0 | OK |
| Node V8 (JS) | 9.31 | 54.71 | 131.8 (103%) | 44.1 | 18.5 | OK |

### Linux x86_64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 411.03 | 408.58 | 1647.4 (100%) | 5.0 | 636.4 | OK |
| C (Clang -O3) | 9.66 | 17.74 | 45.9 (96%) | 1.8 | 15.9 | OK |
| Rust (-O3) | 9.49 | 13.53 | 42.3 (97%) | 2.1 | 475.5 | OK |
| Go | 9.74 | 13.22 | 45.7 (100%) | 5.5 | 2380.4 | OK |
| Java 25 (HotSpot JIT) | 11.62 | 45.19 | 200.8 (150%) | 51.0 | 1.6 | OK |
| .NET 11 (JIT) | 9.82 | 30.48 | 100.5 (99%) | 29.8 | 39.5 | OK |
| .NET 11 (NativeAOT) | 9.47 | 15.32 | 42.2 (97%) | 12.8 | 2060.5 | OK |
| OCaml 5.5 | 12.14 | 17.73 | 55.5 (98%) | 5.7 | 1729.6 | OK |

## Benchmark 07_ds_dijkstra_sort (200k Sieve + 65k MergeSort + 4x2048 Dijkstra) (Checksum `5a2aa0248781b8d7`)

### Windows x64 (Control Baseline)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 138.10 | 122.82 | 562.5 (70%) | 22.5 | 780.0 | OK |
| Keel WASM (V8) | 11303.39 | 12297.15 | 11765.6 (104%) | 190.1 | 536.6 | OK |
| Keel JVM | 371.06 | 834.31 | 4906.2 (138%) | 694.3 | 433.0 | OK |
| Keel CLR | 1908.72 | 2392.77 | 16000.0 (100%) | 166.1 | 594.0 | OK |
| C (Clang -O3) | 4.04 | 10.64 | 15.6 (9%) | 5.5 | 152.0 | OK |
| Rust (-O3) | 4.79 | 12.21 | 15.6 (9%) | 5.8 | 173.0 | OK |
| Rust WASM (Wasmtime) | 5.50 | 40.97 | 15.6 (27%) | 10.3 | 1773.0 | OK |
| Go | 5.17 | 14.28 | 31.2 (93%) | 11.6 | 2476.5 | OK |
| Java 25 (HotSpot JIT) | 7.51 | 88.28 | 234.4 (167%) | 61.5 | 3.2 | OK |
| GraalVM 25 (JIT) | 7.73 | 111.36 | 484.4 (284%) | 157.5 | 3.2 | OK |
| GraalVM 25 Native | 6.86 | 16.67 | 31.2 (26%) | 15.4 | 13132.0 | OK |
| .NET 11 (JIT) | 8.25 | 74.63 | 109.4 (90%) | 28.8 | 39.5 | OK |
| .NET 11 (NativeAOT) | 5.58 | 23.35 | 46.9 (114%) | 14.1 | 1927.5 | OK |
| OCaml 5.5 | 42.34 | 50.15 | 187.5 (102%) | 15.4 | 5224.5 | OK |
| Haskell (GHC -O2) | 8.02 | 21.86 | 46.9 (97%) | 17.7 | 3487.0 | OK |
| Node V8 (JS) | 21.54 | 77.76 | 328.1 (121%) | 92.6 | 18.5 | OK |

### macOS arm64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 81.20 | 88.36 | 371.6 (59%) | 26.7 | 521.3 | OK |
| Keel WASM (V8) | 7246.95 | 7257.87 | 7496.3 (103%) | 158.3 | 530.6 | OK |
| C (Clang -O3) | 7.37 | 14.51 | 37.7 (13%) | 3.9 | 33.1 | OK |
| Rust (-O3) | 7.76 | 14.32 | 41.6 (14%) | 3.3 | 501.4 | OK |
| Rust WASM (Wasmtime) | 6.04 | 16.20 | 41.2 (101%) | 10.8 | 2190.8 | OK |
| Go | 4.90 | 8.75 | 21.9 (36%) | 9.2 | 2389.9 | OK |
| Java 25 (HotSpot JIT) | 5.28 | 40.38 | 156.4 (197%) | 61.0 | 3.2 | OK |
| .NET 11 (JIT) | 5.78 | 34.24 | 71.5 (93%) | 45.2 | 39.5 | OK |
| OCaml 5.5 | 16.08 | 19.11 | 66.2 (98%) | 10.2 | 1492.2 | OK |
| Haskell (GHC -O2) | 5.91 | 21.02 | 32.6 (91%) | 87.0 | 21303.0 | OK |
| Node V8 (JS) | 11.76 | 67.46 | 218.0 (127%) | 56.3 | 18.5 | OK |

### Linux x86_64 (v0.9 P3 Historical)

| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Keel Native | 137.23 | 141.80 | 564.4 (100%) | 22.4 | 661.3 | OK |
| C (Clang -O3) | 4.54 | 8.92 | 21.2 (97%) | 2.7 | 16.1 | OK |
| Rust (-O3) | 5.00 | 8.90 | 26.2 (92%) | 3.2 | 477.1 | OK |
| Go | 5.41 | 11.01 | 26.0 (99%) | 9.7 | 2388.9 | OK |
| Java 25 (HotSpot JIT) | 6.76 | 39.18 | 212.6 (206%) | 68.6 | 3.2 | OK |
| .NET 11 (JIT) | 7.29 | 30.59 | 82.2 (97%) | 35.0 | 39.5 | OK |
| .NET 11 (NativeAOT) | 6.02 | 11.18 | 29.1 (96%) | 16.6 | 2060.5 | OK |
| OCaml 5.5 | 19.36 | 19.80 | 85.4 (99%) | 10.3 | 1729.6 | OK |

## Key Engineering Takeaways & Remaining Optimization Headroom

1. **ABI v2 + Unboxed SSA Delivered 7.18× on Pure Scalar Code (`01_scalar_hash`)**: Interleaved back-to-back A/B on Windows x64 (`v1.0.0 e059eaf` vs `main`) shows `01_scalar_hash` dropping from `535.82 ms` (`688,274` young allocs, `13` minor GCs) to `74.62 ms` (`88` young allocs, `0` minor GCs), beating Node V8 JS (`207 ms`) and OCaml 5.5 (`116 ms`).
2. **Zero Regressions Across All 7 Benchmarks**: Interleaved A/B shows `05_nbody_f64` **1.59×** faster (`625.56 → 394.47 ms`, `1.70M → 700k` allocs), `07_ds_dijkstra_sort` **1.17×** (`peak_old 10.94 → 4.69 MB`), `03_json_ast_utf8` **1.15×**, `06_fannkuch_redux` **1.11×**, `02_gc_trees_barriers` **1.08×** (GC pause flat: `179.01 vs 179.35 ms`), and `04_async_concurrency` **1.02×** (`44k → 23k` allocs, `0` minor GCs).
3. **Next Bottlenecks for Experimental Branches (Sessions 5+)**:
   - `05_nbody_f64` (`700k` allocs), `06_fannkuch_redux` (`4.03M` allocs), and `07_ds_dijkstra_sort` (`350k` allocs) still allocate 40-byte heap `KEEL_OBJ_CELL` (`kind=19`) objects for `let mut` locals inside `/ Mut` functions because `INV-065` unboxed SSA currently only applies to pure `/ {}` functions.
   - `Keel JVM` (`INV-067`) and `Keel CLR` (`INV-068`) achieve 100% bit-exact parity and run **2×–27× faster than `Keel WASM (V8)`**, though both still execute step-machine frames (`Keel CLR` calls `ExecOp` with string dispatch per instruction; `Keel JVM` runs boxed `Long`/`KFloat` with default HotSpot heap sizing).
   - Fixed `INV-069`: `llvm_native.default_runtime_dir()` and `jvm_compile.default_runtime_dir()` now check `KEEL_{JVM_,}RUNTIME_DIR` -> `executable_path()` ancestors -> CWD fallback, preventing ambient-CWD runtime hijacking.

