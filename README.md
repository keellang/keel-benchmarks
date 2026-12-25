# keel-benchmarks (`keel 1.3.0 @ 4875c6f` · Wave 6)

Cross-language 11-workload **Time, Runtime RAM & CPU** suite for **[Keel](https://github.com/keellang/keel)**, evaluating **Keel Native (LLVM)**, **Keel CLR (.NET 11)**, **Keel JVM (JDK 21 / HotSpot 25)**, and **Keel WASM (Node V8)** against **C (Clang -O3)**, **Rust (-O3 & Wasmtime)**, **Go**, **Java 25 / GraalVM 25 (JIT & Native Image)**, **C# (.NET 11 JIT & NativeAOT)**, **OCaml 5.5**, **Haskell (GHC 9.14)**, and **Node.js V8**.

![keel 1.3.0 Single-IR 4-Target Pipeline](./results/figures/00_architecture_pipeline.svg)

## Report Views

- **Wave 6 Illustrated Markdown Report (16 SVGs + Time, RAM, Commit & CPU matrices)**: [`results/REPORT.md`](results/REPORT.md)
- **Wave 6 Concise Run 1/Run 2 Summary**: [`results/wave6_report.md`](results/wave6_report.md)
- **Wave 6 Illustrated Narrative HTML Report (standalone Light/Dark edition)**: [`results/wave6_illustrated_report.html`](results/wave6_illustrated_report.html)
- **Wave 6 Interactive Benchmark Explorer (log/linear, RAM/Commit/CPU metric switcher, sortable)**: [`results/wave6_full_benchmark_report.html`](results/wave6_full_benchmark_report.html)
- **Wave 6 Raw Telemetry (Run 2)**: [`results/wave6_full_all_langs.json`](results/wave6_full_all_langs.json)
- **Historical Archives**: [`results/wave5_illustrated_report.html`](results/wave5_illustrated_report.html) · [`results/wave5_full_benchmark_report.html`](results/wave5_full_benchmark_report.html) · [`results/wave5_full_all_langs.json`](results/wave5_full_all_langs.json) · [`results/wave4_illustrated_report.html`](results/wave4_illustrated_report.html) · [`results/dashboard.html`](results/dashboard.html) (`windows_amd64`, `darwin_arm64`, `linux_x86_64`)

## Headline Results (`keel 1.3.0 @ 4875c6f` · Ryzen 7 7800X3D · 174/174 OK · 0 Parity Mismatches)

![Cross-Language Geomean Ranking](./results/figures/00_geomean_ranking.svg)

![Keel 6-Wave Evolution](./results/figures/00_wave_evolution.svg)

![CPU Consumption — Sum CPU/iter & Utilization](./results/figures/00_cpu_consumption.svg)

![Runtime RAM (Peak RSS & Peak Commit) & Keel Native GC](./results/figures/00_footprint_ram_size.svg)

> **Methodology**: `--scale full --keel-vm-reps jit` (Run 2, `425.0s`, `174/174 OK`). **Keel JVM & CLR ran `3+5=8` in-process iterations** vs Wave 5's `1+3=4` (`auto`), expanding G1GC working set under sustained lifetime; **`CPU/it` (`warm_cpu_ms / (w+r)`)** and **`Sum CPU/it`** are the apples-to-apples CPU metrics. Win32 `GetProcessTimes` quantizes in **`15.625 ms` ticks** (sub-tick `04`/`08` native read `0.0 ms`, omitted from CPU GM). Go `08` quantized to `0.00 ms` (`[0.0, 0.52, 0.0]`, parity OK) and is excluded from Go's 10-WL GM (`vs C` paired ratio `0.877×`).

| Keel Target | Iters | Time vs C | W5 → W6 Wall | vs Ref Peer | Peak RSS GM | Peak Commit GM | Sum CPU/it (W5 → W6) | Avg CPU% | Size GM | Parity |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **Keel Native** | `1+3` | **1.478×** | `+14.4%` | `1.478×` C | `18.0 MB` | `48.6 MB` | **`339.8 → 367.2 ms` (+8.0%)** | `36%` | `940.6 KB` | `11/11 OK` |
| **Keel JVM** | `3+5` | **1.993×** | `-24.2%` | `2.271×` Java 25 | `127.0 MB` | `1,161.8 MB` | **`1,964.8 → 1,337.9 ms` (-31.9%)** | `216%` | `633.1 KB` | `11/11 OK` |
| **Keel CLR** | `3+5` | **2.101×** | `+12.2%` | `1.392×` .NET 11 | `70.1 MB` | `50.8 MB` | **`1,437.5 → 1,115.2 ms` (-22.4%)** | `110%` | `711.8 KB` | `11/11 OK` |
| **Keel WASM (V8)** | `0+1` | **7.447×** | `+2.8%` | `1.374×` Node V8 | `160.0 MB` | `115.5 MB` | **`3,890.6 → 3,703.1 ms` (-4.8%)** | `149%` | `530.8 KB` | `11/11 OK` |

**Key Highlights**:
- **Lowest total CPU of all 15 full-suite targets**: **Keel Native** consumed `367.2 ms` (`Sum CPU/it`) — `31.9%` less than C (`539.1 ms`), `17.5%` less than Go (`445.3 ms`), and `42.3%` less than Rust (`636.7 ms`).
- **Keel JVM beats Java 25 in CPU**: `-24.2%` wall GM (`28.46 → 21.58 ms`) and `-31.9%` total CPU/iter (`1,964.8 → 1,337.9 ms` vs Java 25 `1,375.0 ms`).
- **Keel CLR matches .NET 11 JIT in CPU**: `-22.4%` total CPU/iter (`1,437.5 → 1,115.2 ms` vs `.NET 11` `1,117.2 ms`) at `110%` vs `248%` avg CPU%.
- **Confirmed Wave 6 Regressions (Run 1 & Run 2)**: Native `01` (`7.79 → 10.94 ms`, `+40.3%`) & `09` (`24.32 → 31.03 ms`, `+27.6%`); CLR `01` (`9.55 → 13.09 ms`, `+37.0%`) & `07` (`10.46 → 12.66 ms`, `+21.1%`). Watch items: Native `08` Peak Commit (`576.6 MB`, RSS `5.7 MB`) and JVM RSS under 8-iter JIT (`02: 661.3 MB`).

**Reference Peer `W5/W6` Drift**: C `1.020×`, Go `0.970×`, Java 25 `1.108×`, .NET 11 `0.950×`, Node V8 `0.814×` (see [`results/REPORT.md`](results/REPORT.md)).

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
# 1. Run the full benchmark matrix (matching Wave 6 flags and output path)
python run_bench.py --keel-repo /path/to/keel-lang --scale full --keel-vm-reps jit --out results/wave6_full_all_langs.json

# 2. Regenerate the interactive Wave 6 HTML explorer
python generate_wave4_report.py --wave6 results/wave6_full_all_langs.json --out results/wave6_full_benchmark_report.html

# 3. Regenerate all 16 SVG charts, results/REPORT.md, README.md, and results/wave6_illustrated_report.html
python generate_illustrated_report.py --wave6 results/wave6_full_all_langs.json
```

## License

MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE). Benchmarked on `AMD Ryzen 7 7800X3D 8-Core Processor` with `keel 1.3.0` (`4875c6f`).
