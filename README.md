# keel-benchmarks (`v1.0.1` · Keel `v1.2.0`)

Cross-language 11-workload performance & footprint suite for **[Keel](https://github.com/keellang/keel)**, evaluating **Keel Native (LLVM / ABI v2)**, **Keel CLR (.NET 11)**, **Keel JVM (JDK 21 / HotSpot 25)**, and **Keel WASM (Node V8)** against **C (Clang -O3)**, **Rust (-O3 & Wasmtime)**, **Go**, **Java 25 / GraalVM 25 (JIT & Native Image)**, **C# (.NET 11 JIT & NativeAOT)**, **OCaml 5.5**, **Haskell (GHC 9.14)**, and **Node.js V8**.

![Keel v1.2.0 Single-IR 4-Target Pipeline](./results/figures/00_architecture_pipeline.svg)

## Report Views

- **Illustrated Markdown Report (GitHub-native SVG charts + per-workload analysis)**: [`results/REPORT.md`](results/REPORT.md)
- **Illustrated Narrative HTML Report (standalone Light/Dark editorial edition)**: [`results/wave4_illustrated_report.html`](results/wave4_illustrated_report.html)
- **Interactive Benchmark Explorer (log/linear, metric switcher, sortable columns)**: [`results/wave4_full_benchmark_report.html`](results/wave4_full_benchmark_report.html)
- **Raw Telemetry & Historical 3-OS Archives**: [`results/wave4_full_all_langs.json`](results/wave4_full_all_langs.json) · [`results/dashboard.html`](results/dashboard.html) (`windows_amd64`, `darwin_arm64`, `linux_x86_64`)

## Headline Results (`keel 1.2.0 @ 400cb6c` · Ryzen 7 7800X3D · 174/174 OK · 0 Parity Mismatches)

![Cross-Language Geomean Ranking](./results/figures/00_geomean_ranking.svg)

![Keel 4-Wave Evolution](./results/figures/00_wave_evolution.svg)

| Keel Target | All 11 (`× Fastest`) | Core `01–07` Geomean (`Ctrl → W4`) | Cumulative Speedup | Geomean Peak RSS | Geomean Artifact | Parity |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| **Keel Native** | **2.81×** | `108.39 ms → 17.23 ms` | **6.29×** (`1.19×` vs W3) | 18.3 MB | 956.0 KB | `11/11 OK` |
| **Keel JVM** | **4.72×** | `532.93 ms → 24.07 ms` | **22.1×** (`1.38×` vs W3) | 105.8 MB | 630.2 KB | `11/11 OK` |
| **Keel CLR** | **3.48×** | `1,702.3 ms → 18.44 ms` | **92.3×** (`5.02×` vs W3) | 67.9 MB | 716.7 KB | `11/11 OK` |
| **Keel WASM (V8)** | **14.1×** | `11,859.5 ms → 68.87 ms` | **172.2×** (`3.31×` vs W3) | 96.4 MB | 543.1 KB | `11/11 OK` |

## Workload Suite (`01`–`11`)

| ID | Workload | What It Exercises |
| :---: | :--- | :--- |
| `01` | `01_scalar_hash` | BLAKE2b-256 over 4 MiB + 1M scalar 64-bit mixing iterations (`rotr64`, unboxed byte/i64 views) |
| `02` | `02_gc_trees_barriers` | Depth-14 binary trees + 120 mutation rounds (dual heap `malloc`/`Box` vs bump-arena rows for C/Rust) |
| `03` | `03_json_ast_utf8` | Recursive JSON AST construction, strict UTF-8 byte DFA validation, 10k `Bounce` closure trampoline |
| `04` | `04_async_concurrency` | Structured `async.scope`, 20k channel messages, 100 LIFO `defer` cancellation waves |
| `05` | `05_nbody_f64` | CLBG 5-body gravitational simulation, 100k steps in strict non-FMA IEEE-754 `Float64` |
| `06` | `06_fannkuch_redux` | CLBG `N=9` in-place slice permutation flips & tight bounds-checked integer loops |
| `07` | `07_ds_dijkstra_sort` | 200k Sieve + 65k MergeSort + 4×2,048-node binary-heap Dijkstra shortest paths |
| `08` | `08_cpu_parallel_simd` | Multi-core `par.map` + 128-bit `I64x2`/`F64x2` SIMD (`SSE2`/`NEON`, `Vector128`, ForkJoin, WASM `worker_threads`) |
| `09` | `09_concurrent_heavy` | Contended MPMC channel + `Mutex` + `Atomic` work queue + barrier waves (25k items/producer) |
| `10` | `10_io_bound_net_fs` | 16 loopback TCP connections × 256 echo frames + 128×4 KiB two-phase batch filesystem write/read |
| `11` | `11_async_heavy` | 512 concurrent async tasks (128 non-blocking TCP streams + 384 timers & fan-in channels) |

## Reproducing Reports & Benchmarks

```sh
# 1. Run the full benchmark matrix (or --scale smoke --only 01,06)
python3 run_bench.py --keel-repo /path/to/keel-lang --scale full

# 2. Regenerate the interactive Wave 4 HTML explorer
python3 generate_wave4_report.py --wave4 results/wave4_full_all_langs.json --out results/wave4_full_benchmark_report.html

# 3. Regenerate all 15 SVG charts, results/REPORT.md, README.md, and results/wave4_illustrated_report.html
python3 generate_illustrated_report.py
```

## License

MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE). Benchmarked on `AMD Ryzen 7 7800X3D 8-Core Processor` with `keel 1.2.0`.
