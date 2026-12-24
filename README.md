# keel-benchmarks (`keel 1.2.1 @ 1d2b1d5` · Wave 5)

Cross-language 11-workload performance & footprint suite for **[Keel](https://github.com/keellang/keel)**, evaluating **Keel Native (LLVM)**, **Keel CLR (.NET 11)**, **Keel JVM (JDK 21 / HotSpot 25)**, and **Keel WASM (Node V8)** against **C (Clang -O3)**, **Rust (-O3 & Wasmtime)**, **Go**, **Java 25 / GraalVM 25 (JIT & Native Image)**, **C# (.NET 11 JIT & NativeAOT)**, **OCaml 5.5**, **Haskell (GHC 9.14)**, and **Node.js V8**.

![keel 1.2.1 Single-IR 4-Target Pipeline](./results/figures/00_architecture_pipeline.svg)

## Report Views

- **Wave 5 Illustrated Markdown Report (SVG charts + per-workload analysis + regressions)**: [`results/REPORT.md`](results/REPORT.md)
- **Wave 5 Illustrated Narrative HTML Report (standalone Light/Dark edition)**: [`results/wave5_illustrated_report.html`](results/wave5_illustrated_report.html)
- **Wave 5 Interactive Benchmark Explorer (log/linear, metric switcher, sortable columns)**: [`results/wave5_full_benchmark_report.html`](results/wave5_full_benchmark_report.html)
- **Wave 5 Raw Telemetry**: [`results/wave5_full_all_langs.json`](results/wave5_full_all_langs.json)
- **Historical Archives**: [`results/wave4_illustrated_report.html`](results/wave4_illustrated_report.html) · [`results/wave4_full_benchmark_report.html`](results/wave4_full_benchmark_report.html) · [`results/wave4_full_all_langs.json`](results/wave4_full_all_langs.json) · [`results/dashboard.html`](results/dashboard.html) (`windows_amd64`, `darwin_arm64`, `linux_x86_64`)

## Headline Results (`keel 1.2.1 @ 1d2b1d5` · Ryzen 7 7800X3D · 174/174 OK · 0 Parity Mismatches)

![Cross-Language Geomean Ranking](./results/figures/00_geomean_ranking.svg)

![Keel 5-Wave Evolution](./results/figures/00_wave_evolution.svg)

| Keel Target | All 11 (`× Fastest`) | `W4→W5` (All 11) | vs Reference Peer | Core `01–07` (`Ctrl → W5`) | Geomean Peak RSS | Geomean Artifact | Parity |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **Keel Native** | **1.95×** | **1.212×** | `1.265×` C (Clang -O3) | `108.39 ms → 13.55 ms` (**8.00×**) | 18.1 MB | 938.9 KB | `11/11 OK` |
| **Keel JVM** | **3.97×** | **0.999×** | `2.703×` Java 25 (HotSpot JIT) | `532.93 ms → 24.64 ms` (**21.6×**) | 103.0 MB | 628.1 KB | `11/11 OK` |
| **Keel CLR** | **2.83×** | **1.036×** | `1.306×` .NET 11 (JIT) | `1,702.3 ms → 16.72 ms` (**101.8×**) | 67.3 MB | 708.1 KB | `11/11 OK` |
| **Keel WASM (V8)** | **10.9×** | **1.081×** | `1.642×` Node V8 (JS) | `11,859.5 ms → 59.06 ms` (**200.8×**) | 159.2 MB | 530.2 KB | `11/11 OK` |

**Notable Regressions (`W4 → W5`)**: Keel JVM regressed on `07` (16.39→22.44 ms (0.73×)) and `10` (266.36→297.00 ms (0.90×)); Keel Native regressed on `09` (22.65→24.32 ms (0.93×)) and `11` (31.62→35.91 ms (0.88×)); Keel CLR and Keel WASM also edged slower on `09` and `11`. Reference peer `W4/W5` geomean drift across runs: C `0.896×`, Go `0.933×`, Java 25 `0.955×`, .NET 11 `0.941×`, Node V8 `0.958×` (see [`results/REPORT.md`](results/REPORT.md)).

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
python run_bench.py --keel-repo /path/to/keel-lang --scale full

# 2. Regenerate the interactive Wave 5 HTML explorer
python generate_wave4_report.py --wave5 results/wave5_full_all_langs.json --out results/wave5_full_benchmark_report.html

# 3. Regenerate all 15 SVG charts, results/REPORT.md, README.md, and results/wave5_illustrated_report.html
python generate_illustrated_report.py
```

## License

MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE). Benchmarked on `AMD Ryzen 7 7800X3D 8-Core Processor` with `keel 1.2.1` (`1d2b1d5`).
