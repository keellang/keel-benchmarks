# keel-benchmarks (Wave 10 · 3-Platform 19-Workload Suite)

Cross-language **Time, Runtime RAM & CPU** suite for **[Keel](https://github.com/keellang/keel)**, evaluating **Keel Native (LLVM)**, **Keel CLR (.NET 11)**, **Keel JVM (JDK 21 / HotSpot 25)**, and **Keel WASM (Node V8)** against **C (Clang -O3)**, **Rust (-O3 & Wasmtime)**, **Go**, **Java 25 / GraalVM 25 (JIT & Native Image)**, **C# (.NET 11 JIT & NativeAOT)**, **OCaml 5.5 (`01`–`11`)**, **Haskell (GHC 9.14, `01`–`11`)**, and **Node.js V8**.

![keel 1.3.0 Single-IR 4-Target Pipeline](./results/figures/00_architecture_pipeline.svg)

## Report Views

- **Wave 10 3-Platform 19-Workload Report (`keel 1.4.0 @ 00850b9`, 621/623 runnable OK, 0 Keel failures, 0 Mismatches)**: [`results/wave10_report.md`](results/wave10_report.md) · Raw JSON: [`Windows`](results/wave10_windows_amd64_full.json) ([`compile_scale`](results/wave10_windows_amd64_full_compile_scale.json)) · [`Linux x64`](results/wave10_linux_x86_64_full.json) ([`compile_scale`](results/wave10_linux_x86_64_full_compile_scale.json)) · [`macOS arm64`](results/wave10_darwin_arm64_full.json) ([`compile_scale`](results/wave10_darwin_arm64_full_compile_scale.json))
- **Wave 9 3-Platform 19-Workload Report (`keel 1.4.0 @ 5fe6122`, 622/622 runnable OK, 0 Mismatches)**: [`results/wave9_report.md`](results/wave9_report.md) · Raw JSON: [`Windows`](results/wave9_windows_amd64_full.json) ([`compile_scale`](results/wave9_windows_amd64_full_compile_scale.json)) · [`Linux x64`](results/wave9_linux_x86_64_full.json) ([`compile_scale`](results/wave9_linux_x86_64_full_compile_scale.json)) · [`macOS arm64`](results/wave9_darwin_arm64_full.json) ([`compile_scale`](results/wave9_darwin_arm64_full_compile_scale.json))
- **Wave 8 3-Platform 19-Workload Report (`keel 1.4.0 @ f3392c2`, 622/622 runnable OK, 0 Mismatches)**: [`results/wave8_report.md`](results/wave8_report.md) · Raw JSON: [`Windows`](results/wave8_windows_amd64_full.json) ([`compile_scale`](results/wave8_windows_amd64_full_compile_scale.json)) · [`Linux x64`](results/wave8_linux_x86_64_full.json) ([`compile_scale`](results/wave8_linux_x86_64_full_compile_scale.json)) · [`macOS arm64`](results/wave8_darwin_arm64_full.json) ([`compile_scale`](results/wave8_darwin_arm64_full_compile_scale.json))
- **Wave 7.5 Raw 3-Platform Datasets (`keel 1.4.0 @ 3f43b28`, 0 Mismatches, no standalone `.md`)**: [`Windows`](results/wave7_5_windows_amd64_full.json) ([`compile_scale`](results/wave7_5_windows_amd64_full_compile_scale.json), [`jvm`](results/wave7_5_windows_amd64_jvm.json), [`jvm_compile_scale`](results/wave7_5_windows_amd64_jvm_compile_scale.json)) · [`Linux x64`](results/wave7_5_linux_x86_64_full.json) ([`compile_scale`](results/wave7_5_linux_x86_64_full_compile_scale.json)) · [`macOS arm64`](results/wave7_5_darwin_arm64_full.json) ([`compile_scale`](results/wave7_5_darwin_arm64_full_compile_scale.json), [`jvm`](results/wave7_5_darwin_arm64_jvm.json))
- **Wave 6.5 3-Platform 19-Workload Report (`keel 1.4.0 @ cc1a789`, 576/576 OK, 0 Mismatches)**: [`results/wave6_5_report.md`](results/wave6_5_report.md) · Raw JSON: [`Windows`](results/wave6_5_windows_amd64_full.json) · [`Linux x64`](results/wave6_5_linux_x86_64_full.json) · [`macOS arm64`](results/wave6_5_darwin_arm64_full.json)
- **Wave 6 Illustrated Markdown Report (16 SVGs + Time, RAM, Commit & CPU matrices)**: [`results/REPORT.md`](results/REPORT.md)
- **Wave 6 Concise Run 1/Run 2 Summary**: [`results/wave6_report.md`](results/wave6_report.md)
- **Wave 6 Illustrated Narrative HTML Report (standalone Light/Dark edition)**: [`results/wave6_illustrated_report.html`](results/wave6_illustrated_report.html)
- **Wave 6 Interactive Benchmark Explorer (log/linear, RAM/Commit/CPU metric switcher, sortable)**: [`results/wave6_full_benchmark_report.html`](results/wave6_full_benchmark_report.html)
- **Wave 6 Raw Telemetry (Run 2)**: [`results/wave6_full_all_langs.json`](results/wave6_full_all_langs.json)
- **Historical Archives**: [`results/wave5_illustrated_report.html`](results/wave5_illustrated_report.html) · [`results/wave5_full_benchmark_report.html`](results/wave5_full_benchmark_report.html) · [`results/wave5_full_all_langs.json`](results/wave5_full_all_langs.json) · [`results/wave4_illustrated_report.html`](results/wave4_illustrated_report.html) · [`results/dashboard.html`](results/dashboard.html) (`windows_amd64`, `darwin_arm64`, `linux_x86_64`)

## Wave 10 Headline Results (`keel 1.4.0 @ 00850b9` · 3 Platforms · 0 Keel Failures · 0 Parity Mismatches)

Geometric mean warm median wall time across `01`–`17` (**Native `0.919×–1.007× C`**, **WASM `0.778×–0.866× V8`**):

| Platform | Backend | `01`–`11` vs C | `01`–`17` vs C | `01`–`17` vs Peer |
| :--- | :--- | ---: | ---: | ---: |
| **Windows (7800X3D, 16T)** | **Keel Native** | `1.071×` | **`0.950×`** | **`0.898×` Rust** |
| **Windows (7800X3D, 16T)** | **Keel CLR** | `1.649×` | **`1.548×`** | **`1.027×` .NET 11** |
| **Windows (7800X3D, 16T)** | **Keel JVM** | `1.747×` | **`1.643×`** | `1.662×` Java 25 |
| **Windows (7800X3D, 16T)** | **Keel WASM (V8)** | `4.281×` | `5.349×` | **`0.805×` Node V8** |
| **Linux (i7-12700H, 20T)** | **Keel Native** | `1.018×` | **`0.919×`** | **`0.821×` Rust** |
| **Linux (i7-12700H, 20T)** | **Keel JVM** | `1.649×` | **`1.485×`** | `1.449×` Java 25 |
| **Linux (i7-12700H, 20T)** | **Keel WASM (V8)** | `4.650×` | `5.503×` | **`0.866×` Node V8** |
| **macOS (M4 Pro, 14T)** | **Keel Native** | `1.036×` | **`1.007×`** | **`0.926×` Rust** |
| **macOS (M4 Pro, 14T)** | **Keel JVM** | `0.959×` | **`0.879×`** | `1.231×` Java 25 *(16 WLs)* |
| **macOS (M4 Pro, 14T)** | **Keel WASM (V8)** | `2.620×` | `2.971×` | **`0.778×` Node V8** *(16 WLs)* |

### 3-OS Progression (`01`–`17` vs C, Wave 6.5 → Wave 10)

| Platform | Backend | W6.5 (`cc1a789`) | W7.5 (`3f43b28`) | W8 (`f3392c2`) | W9 (`5fe6122`) | W10 (`00850b9`) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **Windows** | **Keel Native** | `1.231×` | `1.058×` | `0.967×` | `0.982×` | **`0.950×`** |
| **Windows** | **Keel CLR** | `1.567×` | `1.433×` | `1.437×` | `1.793×` | `1.548×` |
| **Windows** | **Keel JVM** | `1.906×` | `1.444×` | `1.383×` | `1.803×` | `1.643×` |
| **Windows** | **Keel WASM (V8)** | `7.636×` | `6.041×` | `4.856×` | `6.114×` | `5.349×` |
| **Linux** | **Keel Native** | `1.267×` | `1.067×` | `0.939×` | `0.925×` | **`0.919×`** |
| **Linux** | **Keel JVM** | `1.992×` | `1.369×` | `1.478×` | `1.431×` | `1.485×` |
| **Linux** | **Keel WASM (V8)** | `—` | `—` | `5.829×` | `5.855×` | `5.503×` |
| **macOS** | **Keel Native** | `1.147×` | `1.080×` | `0.933×` | `0.988×` | **`1.007×`** |
| **macOS** | **Keel JVM** | `1.184×` | `0.902×` | `0.796×` | `0.844×` | `0.879×` |
| **macOS** | **Keel WASM (V8)** | `4.656×` | `3.509×` | `2.875×` | `2.971×` | `2.971×` |

See [`results/wave10_report.md`](results/wave10_report.md), [`results/wave9_report.md`](results/wave9_report.md), and [`results/wave8_report.md`](results/wave8_report.md) for per-workload breakdowns, bootstrap SHA-256 verification, and `19_compile_scale` results.

## Historical Archive: Wave 6.5 Headline Results (`keel 1.4.0 @ cc1a789` · 3 Platforms · 576/576 OK · 0 Parity Mismatches)

| Platform | Backend | `01`–`11` vs C | `01`–`17` vs C | Pre-W6.5 (`eb52947`) → W6.5 (`cc1a789`) |
| :--- | :--- | ---: | ---: | ---: |
| **Windows (7800X3D, 16T)** | **Keel Native** | **`1.11×`** | **`1.23×`** | **`-29.7%` (`1.42×` faster)** |
| **Windows (7800X3D, 16T)** | **Keel CLR** | **`1.54×`** | **`1.57×`** | **`-39.0%` (`1.64×` faster)** |
| **Windows (7800X3D, 16T)** | **Keel JVM** | **`1.39×`** | **`1.91×`** | **`-25.2%` (`1.34×` faster)** |
| **Windows (7800X3D, 16T)** | **Keel WASM (V8)** | **`4.55×`** | **`7.64×`** | **`-39.0%` (`1.64×` faster)** |
| **Linux (i7-12700H, 20T)** | **Keel Native** | **`1.14×`** | **`1.27×`** | **`-22.7%` (`1.29×` faster)** |
| **macOS (M4 Pro, 14T)** | **Keel Native** | **`0.98×`** | **`1.14×`** | **`-18.8%` (`1.23×` faster)** |
| **macOS (M4 Pro, 14T)** | **Keel JVM** | **`0.82×`** | **`1.17×`** | **`-3.1%` (`1.03×` faster)** |

See [`results/wave6_5_report.md`](results/wave6_5_report.md) for the full `01`–`19` 3-platform breakdown (including `19_compile_scale` 36/36 PASS on Windows).

## Historical Archive: Wave 6 (`keel 1.3.0 @ 4875c6f` · Ryzen 7 7800X3D · 174/174 OK · 0 Parity Mismatches)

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

## Workload Suite (`01`–`19`)

Workloads are grouped by **track** so sentinel/diagnostic/architectural probes never skew the `matched_semantics` cross-language leaderboard:
- `matched_semantics`: `02`–`08`, `10`–`17`
- `recognizer_sentinel`: `01`
- `architectural_comparison`: `09` (coop scheduler vs multi-core MPMC)
- `keel_diagnostic`: `18` (`std.http` + UTF-8 + stdlib across the 4 Keel backends)
- `toolchain`: `19` (`bench_compile_scale.py`, clean build time/RSS/size/cold startup)

| ID | Workload | Track | What It Exercises |
| :---: | :--- | :--- | :--- |
| `01` | `01_scalar_hash` | `recognizer_sentinel` | BLAKE2b-256 over 4 MiB + 1M scalar 64-bit mixing iterations (`rotr64`, unboxed byte/i64 views) |
| `02` | `02_gc_trees_barriers` | `matched_semantics` | Depth-14 binary trees + 120 mutation rounds (dual heap `malloc`/`Box` vs bump-arena rows for C/Rust) |
| `03` | `03_json_ast_utf8` | `matched_semantics` | Recursive JSON AST construction, strict UTF-8 byte DFA validation, 10k `Bounce` closure trampoline |
| `04` | `04_async_concurrency` | `matched_semantics` | Structured `async.scope`, 20k channel messages, 100 LIFO `defer` cancellation waves |
| `05` | `05_nbody_f64` | `matched_semantics` | CLBG 5-body gravitational simulation, 100k steps in strict non-FMA IEEE-754 `Float64` (renamed from `keel/08_nbody_f64`) |
| `06` | `06_fannkuch_redux` | `matched_semantics` | CLBG `N=9` in-place slice permutation flips & tight bounds-checked integer loops (renamed from `keel/09_fannkuch_redux`) |
| `07` | `07_ds_dijkstra_sort` | `matched_semantics` | 200k Sieve + 65k MergeSort + 4×2,048-node binary-heap Dijkstra shortest paths (renamed from `keel/10_ds_dijkstra_sort`) |
| `08` | `08_cpu_parallel_simd` | `matched_semantics` | Multi-core `par.map` + 128-bit SIMD with tunable `rounds` (`4096×2048` full; Java `jdk.incubator.vector`, C# `Vector128`, Go persistent worker pool) |
| `09` | `09_concurrent_heavy` | `architectural_comparison` | Contended MPMC channel + `Mutex` + `Atomic` work queue + barrier waves (25k items/producer; `DOTNET_gcServer=1` aligned on Keel CLR & .NET 11) |
| `10` | `10_io_bound_net_fs` | `matched_semantics` | 16 loopback TCP connections × 256 echo frames + 128×4 KiB two-phase batch filesystem write/read (sync FS `defer` cleanup) |
| `11` | `11_async_heavy` | `matched_semantics` | 512 concurrent async tasks (128 non-blocking TCP streams + 384 timers & fan-in channels) |
| `12` | `12_gc_lifecycle` | `matched_semantics` | 1%/25%/75% survival curves, remembered-set write barriers, fat-handle `with_slice` closures, and >64 MiB major-GC waves |
| `13` | `13_table_churn` | `matched_semantics` | Insertion-ordered delete/reinsert churn, hit/miss string lookup, `snapshot()` CoW, and tuple + nominal `Eq, Hashable` keys |
| `14` | `14_async_pipeline` | `matched_semantics` | Credit-window backpressure pipeline (balanced & slow-consumer), non-XOR count+sum+sum² parity, and `async.scope` cancel storm |
| `15` | `15_loop_matrix` | `matched_semantics` | Forward/reverse/stride-2/offset/conditional/flat-2D LoopGuard matrix + streaming `U8x16` saturating-add SIMD reduction |
| `16` | `16_parallel_skew` | `matched_semantics` | Equal-work uniform / moderate-skew / heavy-skew `par.map` + nested `par.map` (`g_par_pool.busy` serialization probe) |
| `17` | `17_dispatch_cleanup` | `matched_semantics` | Direct call, escaping closure, 8-way megamorphic table, `defer`+`recover` cleanup, and mutual recursion |
| `18` | `18_http_utf8_stream` | `keel_diagnostic` | `std.http` parse/serialize/query/header/json + UTF-8 emoji/split-codepoint validation + `std.path`/`std.cli` |
| `19` | `19_compile_scale` | `toolchain` | Synthetic module count, generic instantiation count, and `max_caller_instrs` scaling via `bench_compile_scale.py` |

## Harness Alignment & Controls (`run_bench.py`)

- **`DOTNET_gcServer=1` parity**: Applied identically to **Keel CLR**, **.NET 11 (JIT)**, and **.NET 11 (NativeAOT)** on `08`, `09`, `10`, `11`, `14`, and `16`.
- **No silent checksum fallback**: Benchmarks without a pinned `canonical_checksums` entry report `UNVALIDATED` (or `NON_DETERMINISTIC`), never adopting the first target's hash.
- **Split memory & phase telemetry**: Records `cold_peak_rss_mb`, `warm_peak_rss_mb`, `cold_peak_commit_mb`, `warm_peak_commit_mb`, `build_time_ms`, `env_flags`, `process_medians_ms`, `phases_median_ms` (`PHASE_MS=`), and stationarity flags (`warm_cv_pct`, `warm_iqr_ms`, `warm_mad_ms`, `non_stationary`, `non_stationary_reason`).
- **New CLI flags**: `--track`, `--processes N`, `--interleave`, `--adaptive-warmup`, `--include-compile-scale`.

## Reproducing Reports & Benchmarks

```sh
# 1. Run smoke verification on the matched_semantics track (with interleaved multi-process sampling)
python run_bench.py --keel-repo /path/to/keel-lang --scale smoke --track matched_semantics --processes 2 --interleave --adaptive-warmup --out build/smoke.json

# 2. Run the full benchmark matrix (separate output from historical Wave 6 archive)
python run_bench.py --keel-repo /path/to/keel-lang --scale full --keel-vm-reps jit --include-compile-scale --out results/wave64_full_all_langs.json

# 3. Run 19_compile_scale standalone
python bench_compile_scale.py --keel-repo /path/to/keel-lang --scale full --out results/compile_scale_full.json

# 4. Regenerate historical Wave 6 reports from the archived JSON
python generate_wave4_report.py --wave6 results/wave6_full_all_langs.json --out results/wave6_full_benchmark_report.html
python generate_illustrated_report.py --wave6 results/wave6_full_all_langs.json
```

## License

MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE). Latest published suite: Wave 10 (`keel 1.4.0 @ 00850b9`) across Windows (`AMD Ryzen 7 7800X3D`), Linux (`Intel Core i7-12700H`), and macOS (`Apple M4 Pro`).
