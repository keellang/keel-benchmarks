# `keel 1.3.0` Wave 6 Illustrated Benchmark Report

11-workload cross-language **Time, Runtime RAM (`peak_rss_mb` / `peak_commit_mb`), and CPU (`warm_cpu_ms` / `CPU/it` / `Sum CPU/it` / `warm_cpu_pct`)** report for **`keel 1.3.0`** (`keellang/keel @ 4875c6f963c0d60ef7b85ccd3d47d5c829c8b093`, `keel_dirty: false`), derived directly from [`wave6_full_all_langs.json`](./wave6_full_all_langs.json) and historical same-host baselines.

- **Verification Status**: **174/174 target rows `OK`**, **0 checksum mismatches** across 11 workloads (`01`–`11`).
- **Reference Host**: `AMD Ryzen 7 7800X3D 8-Core Processor` (16 logical threads, `Windows-11-10.0.26300-SP0`, `--scale full --keel-vm-reps jit`).
- **Interactive Views**: [`wave6_illustrated_report.html`](./wave6_illustrated_report.html) (standalone illustrated editorial HTML) · [`wave6_full_benchmark_report.html`](./wave6_full_benchmark_report.html) (sortable/filterable interactive dashboard with RAM/CPU metric switcher) · **Concise Run 1/Run 2 Summary**: [`wave6_report.md`](./wave6_report.md) · **Historical Archives**: [`wave5_illustrated_report.html`](./wave5_illustrated_report.html) · [`wave5_full_benchmark_report.html`](./wave5_full_benchmark_report.html) · [`wave5_full_all_langs.json`](./wave5_full_all_langs.json) · [`wave4_illustrated_report.html`](./wave4_illustrated_report.html) · [`dashboard.html`](./dashboard.html) (historical 3-OS archive).

> **Measurement Methodology & Caveats (Wave 6 vs Wave 5)**
> - **In-process iterations (`3+5=8` vs `1+3=4`)**: Wave 6 ran **Keel JVM and Keel CLR** with `--keel-vm-reps jit` (**`3+5=8`** in-process iterations, matching Java 25 and .NET 11), whereas Wave 5 ran `auto` (`1+3=4`). That doubles HotSpot/CoreCLR in-process lifetime and expands G1GC working set on allocation-heavy workloads (`02`, `09`, `10`), and makes amortized **`CPU/it` = `warm_cpu_ms / (warmup + runs)`** and **`Sum CPU/it`** the apples-to-apples CPU metrics.
> - **Win32 `15.625 ms` CPU tick quantum**: `GetProcessTimes` quantizes `user + kernel` time in `15.625 ms` (`1/64 s`) increments; sub-tick workloads (`04`/`08` native) can read `0.0 ms`, dropping them from CPU geometric means. Both **`Sum CPU/it` (all 11 WLs)** and **`Cold CPU (GM)`** are reported to eliminate 0-tick dropout bias.
> - **Runtime RAM definitions**: Win32 `GetProcessMemoryInfo` taken as `max(warm_process, cold_process)` — **`peak_rss_mb`** (`PeakWorkingSetSize`, physical resident peak) and **`peak_commit_mb`** (`PeakPagefileUsage`, committed private virtual memory including reserved GC/VM heaps and worker arenas).
> - **Go `08` 0-tick wall quantization**: In Wave 6 Run 2, `Go` on `08_cpu_parallel_simd` quantized to `0.00 ms` (`warm_runs_ms: [0.0, 0.5188, 0.0]`, status `OK`, parity pass). It is excluded from Go's 10-WL geometric mean; `vs C` uses the **paired 10-WL ratio** (`0.877×`).
> - **Run 2 dataset + Run 1 repeatability**: `wave6_full_all_langs.json` holds clean Run 2 (`425.0s`, `174/174 OK`); Run 1 cross-check observations (`451.8s`, `174/174 OK`) are documented in [`wave6_report.md`](./wave6_report.md).

![keel 1.3.0 4-Target Pipeline](./figures/00_architecture_pipeline.svg)

---

## 1. All-15-Targets Leaderboard — Time, Runtime RAM, CPU & Binary Size

Geometric means across all 11 workloads (except `Sum CPU/it`, `Avg RSS`, and `Avg CPU%`, which are arithmetic across all 11 workloads to avoid 0-tick dropout bias). `vs C` is the paired geometric mean ratio on shared positive workloads.

| Target | Iters | Time vs C | Warm (GM) | Cold (GM) | Peak RSS (GM / Avg) | Peak Commit (GM) | Sum CPU/it (11 WL) | Cold CPU (GM) | Avg CPU% | Bin KB (GM) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GraalVM 25 (JIT) | `3+5` | 0.871× | 9.43 ms | 163.13 ms | 214.9 / 246.7 MB | 1,297.3 MB | 1,584.0 ms | 387.6 ms | 291% | 4.2 KB |
| Go | `1+3` | 0.877×* | 13.96 ms* | 23.30 ms | 10.3 / 11.4 MB | 16.9 MB | 445.3 ms | 43.0 ms | 120% | 2,633.6 KB |
| Java 25 (HotSpot JIT) | `3+5` | 0.878× | 9.50 ms | 137.90 ms | 80.5 / 113.0 MB | 1,153.4 MB | 1,375.0 ms | 253.0 ms | 298% | 4.2 KB |
| GraalVM 25 Native | `1+3` | 0.922× | 9.99 ms | 29.23 ms | 23.7 / 33.0 MB | 28.9 MB | 750.0 ms | 37.4 ms | 102% | 13,265.5 KB |
| .NET 11 (NativeAOT) | `1+3` | 0.985× | 10.67 ms | 29.97 ms | 16.5 / 21.0 MB | 8.8 MB | 648.4 ms | 42.4 ms | 188% | 2,457.5 KB |
| C (Clang -O3) | `1+3` | 1.000× | 10.83 ms | 24.84 ms | 5.1 / 5.2 MB | 1.3 MB | 539.1 ms | 46.5 ms | 101% | 154.4 KB |
| Rust (-O3) | `1+3` | 1.193× | 12.92 ms | 25.76 ms | 5.4 / 5.5 MB | 1.5 MB | 636.7 ms | 30.2 ms | 103% | 179.6 KB |
| **Keel Native** | `1+3` | 1.478× | 16.00 ms | 29.13 ms | 18.0 / 28.7 MB | 48.6 MB | **367.2 ms** | 31.1 ms | 36% | 940.6 KB |
| .NET 11 (JIT) | `3+5` | 1.510× | 16.35 ms | 94.84 ms | 33.5 / 37.2 MB | 16.4 MB | 1,117.2 ms | 113.6 ms | 248% | 64.0 KB |
| **Keel JVM** | `3+5` | 1.993× | 21.58 ms | 181.18 ms | 127.0 / 178.6 MB | 1,161.8 MB | **1,337.9 ms** | 389.7 ms | 216% | 633.1 KB |
| **Keel CLR** | `3+5` | 2.101× | 22.76 ms | 275.99 ms | 70.1 / 74.0 MB | 50.8 MB | **1,115.2 ms** | 283.4 ms | 110% | 711.8 KB |
| Haskell (GHC -O2) | `1+3` | 2.356× | 25.51 ms | 62.81 ms | 49.8 / 98.1 MB | 174.8 MB | 1,765.6 ms | 77.6 ms | 229% | 4,007.5 KB |
| OCaml 5.5 | `1+3` | 3.161× | 34.24 ms | 60.37 ms | 14.6 / 15.4 MB | 13.7 MB | 1,488.3 ms | 97.2 ms | 156% | 5,336.6 KB |
| Node V8 (JS) | `3+5` | 5.418× | 58.67 ms | 127.70 ms | 135.2 / 138.5 MB | 35.9 MB | 1,273.4 ms | 124.9 ms | 108% | 34.7 KB |
| **Keel WASM (V8)** | `0+1` | 7.447× | 80.65 ms | 183.57 ms | 160.0 / 162.7 MB | 115.5 MB | **3,703.1 ms** | 277.1 ms | 149% | 530.8 KB |

*`Go` `08_cpu_parallel_simd` median quantized to `0.00 ms` (`[0.0, 0.5188, 0.0]`, parity OK); excluded from 10-WL geometric mean (`vs C` paired over 10 positive WLs).

### Cross-Language Geomean Ranking (`× Fastest`, `01`–`11`)

![Cross-Language Geomean Ranking](./figures/00_geomean_ranking.svg)

| Rank | Toolchain / Target | Category | All 11 (`× Fastest`) | Core `01–07` | Extended `08–11` | Geomean RSS (MB) | Geomean Commit (MB) | Geomean Size (KB) | GM `n` |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | GraalVM 25 (JIT) | `jvm` | **1.39×** | 1.34× | 1.50× | 214.9 | 1,297.3 | 4.2 | 11/11 |
| 2 | Java 25 (HotSpot JIT) | `jvm` | **1.41×** | 1.42× | 1.38× | 80.5 | 1,153.4 | 4.2 | 11/11 |
| 3 | Go | `native` | **1.46×** | 1.46× | 1.46× | 10.3 | 16.9 | 2,633.6 | 10/11 |
| 4 | GraalVM 25 Native | `jvm` | **1.48×** | 1.58× | 1.31× | 23.7 | 28.9 | 13,265.5 | 11/11 |
| 5 | .NET 11 (NativeAOT) | `dotnet` | **1.58×** | 1.46× | 1.80× | 16.5 | 8.8 | 2,457.5 | 11/11 |
| 6 | C (Clang -O3) | `native` | **1.60×** | 1.61× | 1.58× | 5.1 | 1.3 | 154.4 | 11/11 |
| 7 | Rust WASM (Wasmtime) | `wasm` | **1.64×** | 1.64× | — | 10.3 | 1.7 | 440.1 | 6/11 |
| 8 | Rust (-O3) | `native` | **1.91×** | 1.72× | 2.29× | 5.4 | 1.5 | 179.6 | 11/11 |
| 9 | **Keel Native** | `keel` | **2.37×** | 2.12× | 2.87× | 18.0 | 48.6 | 940.6 | 11/11 |
| 10 | .NET 11 (JIT) | `dotnet` | **2.42×** | 2.10× | 3.10× | 33.5 | 16.4 | 64.0 | 11/11 |
| 11 | **Keel JVM** | `jvm` | **3.19×** | 2.28× | 5.75× | 127.0 | 1,161.8 | 633.1 | 11/11 |
| 12 | **Keel CLR** | `dotnet` | **3.36×** | 2.50× | 5.67× | 70.1 | 50.8 | 711.8 | 11/11 |
| 13 | Haskell (GHC -O2) | `native` | **3.77×** | 4.18× | 3.15× | 49.8 | 174.8 | 4,007.5 | 11/11 |
| 14 | OCaml 5.5 | `native` | **5.06×** | 4.63× | 5.91× | 14.6 | 13.7 | 5,336.6 | 11/11 |
| 15 | Node V8 (JS) | `wasm` | **8.68×** | 5.93× | 16.9× | 135.2 | 35.9 | 34.7 | 11/11 |
| 16 | **Keel WASM (V8)** | `wasm` | **11.9×** | 8.41× | 22.0× | 160.0 | 115.5 | 530.8 | 11/11 |

### Key Cross-Language Comparisons

- **Keel Native**: `1.478×` `C (Clang -O3)` wall geomean (`2.37×` vs fastest), **lowest total CPU of all 15 full-suite targets** (`367.2 ms` vs C `539.1 ms`, Go `445.3 ms`, Rust `636.7 ms`), `18.0 MB` peak RSS GM (`940.6 KB` binary, `10/11` zero-GC-pause workloads, `0` major GCs).
- **Keel JVM**: `2.271×` `Java 25 (HotSpot JIT)` (`1,337.9 ms` total CPU/iter, **below Java 25** `1,375.0 ms`), `127.0 MB` peak RSS GM (`1,161.8 MB` commit GM under `3+5=8` JIT iters).
- **Keel CLR**: `1.392×` `.NET 11 (JIT)` (`1,115.2 ms` total CPU/iter, **matching `.NET 11 JIT`** `1,117.2 ms` at `110%` vs `248%` avg CPU%), `70.1 MB` RSS GM (`50.8 MB` commit GM).
- **Keel WASM (V8)**: `1.374×` `Node V8 (JS)` (`3,703.1 ms` CPU, `0+1=1` incl. V8 Liftoff→TurboFan OSR compile), completing `11/11` workloads (vs `Rust WASM (Wasmtime)` `6/11` due to WASI Preview 1 lacking threads/sockets).

---

## 2. 6-Wave Optimization Trajectory (`Control` → `Wave 6`)

![Keel 6-Wave Evolution](./figures/00_wave_evolution.svg)

| Keel Target | Control (`4edb2f2`) | Wave 2 (`4d59d0a`) | Wave 3 (`1b6189c`) | Wave 4 (`400cb6c`) | Wave 5 (`1d2b1d5`) | Wave 6 (`4875c6f`) | W5 → W6 (All 11) | vs Ref Peer | Ctrl → W6 (`01–07`) | Workloads `OK` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Keel Native** | 108.39 ms | 39.69 ms | 22.59 ms | 17.23 ms | 13.55 ms | **15.96 ms** | **0.874×** (11 tests) | `1.478×` C (Clang -O3) | **6.79×** | 11/11 |
| **Keel JVM** | 532.93 ms | 58.13 ms | 18.93 ms | 24.07 ms | 24.64 ms | **17.18 ms** | **1.319×** (11 tests) | `2.271×` Java 25 (HotSpot JIT) | **31.0×** | 11/11 |
| **Keel CLR** | 1,702.3 ms | 144.09 ms | 52.97 ms | 18.44 ms | 16.72 ms | **18.82 ms** | **0.891×** (11 tests) | `1.392×` .NET 11 (JIT) | **90.4×** | 11/11 |
| **Keel WASM (V8)** | 11,859.5 ms | 403.74 ms | 130.21 ms | 68.87 ms | 59.06 ms | **63.35 ms** | **0.972×** (11 tests) | `1.374×` Node V8 (JS) | **187.2×** | 11/11 |

### Wave 5 → Wave 6 Resource Summary (All 4 Keel Backends)

| Backend | Wall GM (W5 → W6) | Peak RSS GM (W5 → W6) | Peak Commit GM (W5 → W6) | Sum CPU/it (W5 → W6) | Avg CPU% (W5 → W6) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Keel Native** | `13.98 → 16.00 ms` (+14.4%) | `18.1 → 18.0 MB` (-0.6%) | `48.4 → 48.6 MB` (+0.3%) | **`339.8 → 367.2 ms` (+8.0%)** | `37% → 36%` |
| **Keel JVM** | `28.46 → 21.58 ms` (-24.2%) | `103.0 → 127.0 MB` (+23.2%*) | `1,160.1 → 1,161.8 MB` (+0.1%) | **`1,964.8 → 1,337.9 ms` (-31.9%)** | `214% → 216%` |
| **Keel CLR** | `20.28 → 22.76 ms` (+12.2%) | `67.3 → 70.1 MB` (+4.2%*) | `48.1 → 50.8 MB` (+5.7%) | **`1,437.5 → 1,115.2 ms` (-22.4%)** | `107% → 110%` |
| **Keel WASM (V8)** | `78.42 → 80.65 ms` (+2.8%) | `159.2 → 160.0 MB` (+0.5%) | `114.9 → 115.5 MB` (+0.6%) | **`3,890.6 → 3,703.1 ms` (-4.8%)** | `159% → 149%` |

*`Keel JVM` and `Keel CLR` ran `3+5=8` in-process iterations in Wave 6 vs `1+3=4` in Wave 5 (`auto`).

### Per-Workload `W5` → `W6` Delta Matrix (Wins & Regressions)

Values show `W5 → W6 ms (W5/W6)`. Ratios `> 1.000×` are faster in Wave 6; ratios `< 1.000×` are slower (regressions reported directly alongside wins).

| Workload | Keel Native | Keel JVM | Keel CLR | Keel WASM (V8) |
| :---: | ---: | ---: | ---: | ---: |
| `01` | `7.79 → 10.94` (**0.713×**) | `20.64 → 18.07` (**1.143×**) | `9.55 → 13.09` (**0.730×**) | `25.62 → 36.79` (**0.696×**) |
| `02` | `39.28 → 56.83` (**0.691×**) | `41.71 → 38.58` (**1.081×**) | `56.73 → 79.81` (**0.711×**) | `130.93 → 141.11` (**0.928×**) |
| `03` | `20.58 → 28.21` (**0.730×**) | `19.18 → 13.31` (**1.441×**) | `11.51 → 11.87` (**0.970×**) | `301.82 → 325.51` (**0.927×**) |
| `04` | `2.83 → 4.36` (**0.649×**) | `21.04 → 6.45` (**3.260×**) | `7.34 → 7.27` (**1.009×**) | `73.72 → 84.69` (**0.871×**) |
| `05` | `35.06 → 34.21` (**1.025×**) | `39.82 → 37.36` (**1.066×**) | `35.71 → 37.97` (**0.940×**) | `35.84 → 33.09` (**1.083×**) |
| `06` | `10.92 → 11.57` (**0.944×**) | `17.74 → 17.67` (**1.004×**) | `21.37 → 19.32` (**1.106×**) | `35.94 → 32.15` (**1.118×**) |
| `07` | `12.27 → 8.73` (**1.406×**) | `22.44 → 11.16` (**2.010×**) | `10.46 → 12.66` (**0.826×**) | `26.08 → 26.88` (**0.970×**) |
| `08` | `0.31 → 0.30` (**1.055×**) | `4.00 → 3.88` (**1.031×**) | `1.35 → 1.43` (**0.940×**) | `13.23 → 12.61` (**1.049×**) |
| `09` | `24.32 → 31.03` (**0.784×**) | `25.30 → 22.53` (**1.123×**) | `31.29 → 49.43` (**0.633×**) | `232.08 → 242.13` (**0.958×**) |
| `10` | `175.06 → 196.86` (**0.889×**) | `297.00 → 258.15` (**1.150×**) | `233.12 → 226.96` (**1.027×**) | `486.90 → 464.60` (**1.048×**) |
| `11` | `35.91 → 36.91` (**0.973×**) | `59.89 → 47.54` (**1.260×**) | `66.58 → 62.93` (**1.058×**) | `184.03 → 161.63` (**1.139×**) |

### Reference Peer Baseline Drift (`W5` vs `W6` Session)

Unchanged peer toolchains also shifted between the Wave 5 and Wave 6 measurement runs. Factor this drift in when comparing cross-session ratios:

| Peer Toolchain | `W5/W6` Geomean | `01` | `02` | `09` | `10` | `11` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| C (Clang -O3) | `1.020×` (11 WL) | `0.862×` | `0.817×` | `1.093×` | `1.184×` | `1.056×` |
| Go | `0.970×` (10 WL) | `1.183×` | `0.878×` | `0.980×` | `0.884×` | `1.129×` |
| Java 25 (HotSpot JIT) | `1.108×` (11 WL) | `1.011×` | `1.011×` | `1.215×` | `1.191×` | `1.515×` |
| .NET 11 (JIT) | `0.950×` (11 WL) | `0.984×` | `0.869×` | `0.805×` | `1.135×` | `0.960×` |
| Node V8 (JS) | `0.814×` (11 WL) | `0.743×` | `0.719×` | `0.774×` | `0.846×` | `1.102×` |

### Wave 6 + Phase 3 Optimization Evidence (PRs `#54`–`#59`, `#61` · Seeds `786e52b`)

#### Shared IR & std.net — `PR #59 · Zero-Seed`
- **Headline**: `Zero-copy write_all, bounded buffer-helper inlining, and post-SROA / Mut opt rerun (keellang/keel 3fdf4a5)`
- **Zero-copy write_all (std/src/net.keel)**: Full-buffer off == 0 && step_end == total fast path passes data directly into AsyncIoOp("tcp_write")
- **Bounded buffer-helper inline (ir_inline.keel)**: Inlines TUnit helpers taking MutList[Int|Float] or scoped mut Bytes (ref_count <= 2, calls == 0) with alias/effect guards
- **Post-SROA optimize_mut_func (ir_opt.keel)**: Reruns / Mut local optimization after inline/SROA (disabling field forwarding/CFG simp on record .Copy for FIP safety)

#### Native (LLVM -O3 + C Runtime) — `PR #61 · Seeds 786e52b`
- **Headline**: `Lowest Sum CPU/it of all 15 targets: 367.2 ms (-31.9% vs C 539.1 ms) · 07: 12.27→8.73 ms (-28.9%, RSS -7.4%)`
- **LLVM passes (aecfea4)**: Dead-dst scalar pop, reverse-use-count DCE, non-escaping UTF-8 s.bytes() views, guarded mutable loop versioning, TBAA gating at -O0, parallel bootstrap_emit -j
- **C runtime (49f432f)**: CoW MutMap/MutSet snapshot(), ByteBuf 16→64, fast Win32 CreateFileW/ReadFile (PIPE fix), cached mutex guard, pooled task frames & 9 net continuations, IOCP trim
- **Consolidated 3-OS seeds (786e52b)**: Single refresh pinned at aecfea4 (stage2.ll == stage3.ll, SHA-256 166ec2cd…); confirmed W5→W6 regressions on 01 (+40.3%) and 09 (+27.6%) tracked for Wave 6.1

#### JVM (JDK 21 / HotSpot 25) — `PR #57 · Zero-Seed`
- **Headline**: `Wall GM -24.2% (28.46→21.58 ms, 2.575×→1.993× C) · Sum CPU/it -31.9% (1,964.8→1,337.9 ms, below Java 25)`
- **LongRing channel & NULL_MSG (KeelRt.java)**: Unboxed primitive FIFO ring across mixed Long/object sends plus null-message NPE fix
- **CoW KTable/KSet & popDiscard**: Copy-on-write snapshot(), dead-dst insert, and zero-alloc primitive KList.popDiscard() (65 recompiled major-65 .class)
- **UTF-8 views & parMapI64**: Non-escaping Utf8View byte views and lower-overhead parMapI64 dispatch; RSS grew under 3+5=8 JIT iters vs W5 1+3=4 (02: 661.3 MB)

#### CLR (.NET 11 CoreCLR / RyuJIT) — `PR #56 · Zero-Seed`
- **Headline**: `Sum CPU/it -22.4% (1,437.5→1,115.2 ms, matching .NET 11 JIT 1,117.2 ms at 110% vs 248% avg CPU%)`
- **Pooled async I/O & lazy CTS (KeelClrRt.cs)**: Pools >= 256B socket reads and allocates CancellationTokenSource only on truly asynchronous completion
- **CoW Table & dead-dst ops**: CoW Table.Clone()/Detach() sized from old.Count, zero-Option popDiscard/insert, primitive par.map, non-mutating SnapshotBoxedList()
- **UTF-8 views & regressions**: UTF-8 byte views in clr_w5_opt.keel; confirmed W5→W6 regressions on 01 (9.55→13.09 ms) and 07 (10.46→12.66 ms)

#### WASM (Wasm 1.0 MVP / Node V8) — `PR #58 · Wasm_abi v3`
- **Headline**: `Sum CPU -4.8% (3,890.6→3,703.1 ms) · 05: 35.84→33.09 ms · 06: 35.94→32.15 ms · 11: 184.03→161.63 ms`
- **Async fast paths & bounded turns**: Inline uncontended channel send/recv, sync with_lock guard cache, vmTicks = 4096 guarded by scheduler.noImplicitYield
- **CoW & Map._entries cache**: Caches immutable Map._entries, CoW snapshot(), dead-dst pop/insert (site.discard), non-escaping UTF-8 views
- **Same-block byte_len fold**: Post-verified single-use s.bytes().len folding in wasm_w5_opt.keel under strict Wasm_abi v3 (7 imports / 4 exports)

#### Phase 3 Build, Test & Z3 — `PR #54 / #55 · Zero-Seed`
- **Headline**: `Warm tests/self_hosted 65.17s → 22.93s (2.84×) · Sharded -O0 Stage 1 & batched Z3`
- **Bootstrap & harness (PR #54)**: Sharded -O0 Stage 1 link with monotonic timeout= forwarding, exact Condition CPU permit pool, sharded ll1 & FV-4 fallback
- **Prewarm, stamp v3 & batched Z3 (PR #55)**: Fixed cold test DAG overlay prewarm, early_bin_key v2, content-derived keel-stamp-v3, deferred test staging, file-batched Z3 with binary bisect

---

## 3. CPU Consumption, Runtime RAM (`peak_rss_mb` / `peak_commit_mb`) & GC Profile

![CPU Consumption — Sum CPU/iter & Utilization](./figures/00_cpu_consumption.svg)

![Memory Footprint, Peak Commit & Keel Native GC](./figures/00_footprint_ram_size.svg)

### 3.1 Peak RSS (MB)

| WL | Keel Native | Keel JVM | Keel CLR | Keel WASM | C -O3 | Rust | Go | Java 25 | .NET 11 | Node V8 |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `01` | 6.8 | 66.3 | 49.9 | 135.4 | 5.0 | 5.4 | 7.5 | 51.0 | 24.5 | 122.6 |
| `02` | 103.8 | 661.3 | 103.7 | 242.9 | 7.2 | 7.6 | 21.7 | 546.9 | 82.8 | 247.4 |
| `03` | 42.4 | 169.3 | 92.4 | 185.4 | 5.5 | 5.3 | 12.2 | 112.8 | 71.1 | 137.8 |
| `04` | 10.5 | 121.1 | 89.5 | 147.9 | 4.5 | 4.9 | 7.7 | 71.2 | 40.7 | 124.5 |
| `05` | 5.2 | 50.9 | 46.9 | 133.8 | 4.4 | 4.8 | 6.5 | 46.5 | 22.3 | 120.3 |
| `06` | 5.2 | 51.3 | 46.0 | 133.9 | 4.4 | 4.8 | 6.5 | 48.4 | 22.4 | 118.8 |
| `07` | 34.3 | 106.3 | 51.5 | 135.0 | 5.5 | 5.7 | 11.3 | 62.6 | 27.2 | 128.1 |
| `08` | 5.7 | 58.3 | 50.9 | 179.7 | 4.5 | 5.0 | 7.3 | 48.8 | 24.7 | 121.0 |
| `09` | 37.2 | 288.3 | 91.1 | 151.6 | 4.5 | 5.0 | 8.0 | 69.4 | 29.5 | 122.7 |
| `10` | 37.8 | 268.1 | 102.1 | 178.6 | 5.8 | 6.0 | 15.4 | 93.8 | 31.4 | 141.4 |
| `11` | 26.8 | 123.0 | 89.6 | 165.5 | 5.5 | 5.6 | 21.5 | 91.2 | 32.3 | 138.5 |
| **GM** | **18.0** | **127.0** | **70.1** | **160.0** | **5.1** | **5.4** | **10.3** | **80.5** | **33.5** | **135.2** |

### 3.2 Peak Commit (MB)

| WL | Keel Native | Keel JVM | Keel CLR | Keel WASM | C -O3 | Rust | Go | Java 25 | .NET 11 | Node V8 |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `01` | 33.1 | 1,152.7 | 33.6 | 84.7 | 1.5 | 1.7 | 12.9 | 1,144.0 | 7.9 | 25.1 |
| `02` | 101.2 | 1,152.7 | 86.1 | 270.9 | 4.0 | 4.3 | 29.0 | 1,151.3 | 65.9 | 153.6 |
| `03` | 38.8 | 1,183.5 | 74.0 | 137.3 | 2.3 | 1.4 | 18.5 | 1,164.9 | 54.4 | 40.9 |
| `04` | 33.3 | 1,175.5 | 70.6 | 99.8 | 0.8 | 1.2 | 14.2 | 1,162.3 | 23.2 | 28.2 |
| `05` | 33.1 | 1,142.7 | 30.7 | 82.7 | 0.6 | 0.7 | 12.0 | 1,139.5 | 6.0 | 23.0 |
| `06` | 33.1 | 1,143.9 | 29.7 | 84.6 | 0.6 | 0.7 | 12.0 | 1,142.0 | 6.1 | 21.8 |
| `07` | 33.1 | 1,156.2 | 34.5 | 82.4 | 2.2 | 2.3 | 17.3 | 1,142.6 | 11.0 | 30.9 |
| `08` | 576.6 | 1,146.7 | 32.0 | 170.3 | 1.0 | 1.4 | 13.6 | 1,140.3 | 13.2 | 23.6 |
| `09` | 33.5 | 1,177.5 | 71.9 | 104.3 | 0.9 | 1.3 | 15.1 | 1,159.9 | 18.0 | 25.4 |
| `10` | 33.6 | 1,176.8 | 79.0 | 129.9 | 2.0 | 2.5 | 21.5 | 1,180.9 | 18.7 | 76.0 |
| `11` | 34.8 | 1,172.3 | 67.7 | 116.6 | 0.9 | 0.9 | 29.3 | 1,160.1 | 19.6 | 41.1 |
| **GM** | **48.6** | **1,161.8** | **50.8** | **115.5** | **1.3** | **1.5** | **16.9** | **1,153.4** | **16.4** | **35.9** |

### 3.3 Amortized CPU Time per Iteration (`warm_cpu_ms / (w+r)`, ms)

| WL | Keel Native | Keel JVM | Keel CLR | Keel WASM | C -O3 | Rust | Go | Java 25 | .NET 11 | Node V8 |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `01` | 15.6 | 97.7 | 41.0 | 109.4 | 7.8 | 11.7 | 7.8 | 52.7 | 17.6 | 279.3 |
| `02` | 54.7 | 91.8 | 93.8 | 359.4 | 171.9 | 168.0 | 82.0 | 60.5 | 58.6 | 300.8 |
| `03` | 31.2 | 125.0 | 41.0 | 703.1 | 15.6 | 7.8 | 3.9 | 62.5 | 19.5 | 27.3 |
| `04` | 0.0 | 72.3 | 39.1 | 218.8 | 31.2 | 31.2 | 0.0 | 103.5 | 91.8 | 33.2 |
| `05` | 31.2 | 64.5 | 54.7 | 93.8 | 27.3 | 31.2 | 31.2 | 44.9 | 52.7 | 50.8 |
| `06` | 15.6 | 66.4 | 41.0 | 93.8 | 11.7 | 7.8 | 11.7 | 35.2 | 15.6 | 21.5 |
| `07` | 7.8 | 84.0 | 35.2 | 171.9 | 3.9 | 3.9 | 7.8 | 41.0 | 15.6 | 48.8 |
| `08` | 0.0 | 48.8 | 29.3 | 218.8 | 0.0 | 0.0 | 0.0 | 35.2 | 23.4 | 128.9 |
| `09` | 31.2 | 95.7 | 78.1 | 468.8 | 93.8 | 187.5 | 35.2 | 140.6 | 373.0 | 74.2 |
| `10` | 140.6 | 384.8 | 488.3 | 781.2 | 148.4 | 156.2 | 207.0 | 570.3 | 259.8 | 246.1 |
| `11` | 39.1 | 207.0 | 173.8 | 484.4 | 27.3 | 31.2 | 58.6 | 228.5 | 189.5 | 62.5 |
| **Sum** | **367.2** | **1337.9** | **1115.2** | **3703.1** | **539.1** | **636.7** | **445.3** | **1375.0** | **1117.2** | **1273.4** |

### 3.4 Warm Process CPU Utilization (`warm_cpu_pct`)

| WL | Keel Native | Keel JVM | Keel CLR | Keel WASM | C -O3 | Rust | Go | Java 25 | .NET 11 | Node V8 |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `01` | 25% | 194% | 94% | 93% | 21% | 29% | 65% | 162% | 68% | 101% |
| `02` | 46% | 153% | 99% | 172% | 85% | 83% | 116% | 176% | 97% | 116% |
| `03` | 29% | 335% | 94% | 171% | 62% | 20% | 45% | 321% | 89% | 101% |
| `04` | 0% | 276% | 96% | 139% | 203% | 172% | 0% | 547% | 397% | 139% |
| `05` | 68% | 121% | 95% | 92% | 68% | 80% | 88% | 109% | 99% | 98% |
| `06` | 36% | 178% | 97% | 92% | 30% | 22% | 74% | 148% | 99% | 96% |
| `07` | 13% | 238% | 100% | 175% | 10% | 9% | 86% | 200% | 96% | 137% |
| `08` | 0% | 289% | 115% | 203% | 0% | 0% | 0% | 304% | 222% | 99% |
| `09` | 39% | 197% | 97% | 148% | 456% | 560% | 283% | 678% | 531% | 115% |
| `10` | 66% | 124% | 168% | 145% | 108% | 85% | 134% | 264% | 282% | 76% |
| `11` | 73% | 275% | 151% | 205% | 70% | 77% | 427% | 366% | 742% | 112% |
| **Avg** | **36%** | **216%** | **110%** | **149%** | **101%** | **103%** | **120%** | **298%** | **248%** | **108%** |

### Keel Native GC Telemetry (`keel.profile.v1`)

`KEEL_RT_PROFILE` executes in an isolated unmeasured pass after timed runs so `@keel_fast_call_ok` (`fastcc`) remains active during latency measurement.

| Workload | Warm Med (ms) | Cold Wall (ms) | RSS (MB) | Commit (MB) | Binary (KB) | Minor GCs | Major GCs | Young Allocs | Young (MB) | Peak Old (MB) | Barriers | GC Pause (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `01_scalar_hash` | **10.94** | 15.75 | 6.8 | 33.1 | 1009.5 | 0 | 0 | 72 | 2.00 | 0.00 | 10 | **0.00** |
| `02_gc_trees_barriers` | **56.83** | 58.16 | 103.8 | 101.2 | 925.0 | 9 | 0 | 3,881,666 | 293.42 | 23.99 | 4,038 | **16.16** |
| `03_json_ast_utf8` | **28.21** | 39.88 | 42.4 | 38.8 | 985.0 | 0 | 0 | 376,318 | 26.64 | 0.00 | 1 | **0.00** |
| `04_async_concurrency` | **4.36** | 12.51 | 10.5 | 33.3 | 922.5 | 0 | 0 | 22,848 | 1.39 | 0.04 | 210 | **0.00** |
| `05_nbody_f64` | **34.21** | 41.59 | 5.2 | 33.1 | 920.0 | 0 | 0 | 34 | 0.00 | 0.00 | 4 | **0.00** |
| `06_fannkuch_redux` | **11.57** | 17.37 | 5.2 | 33.1 | 903.5 | 0 | 0 | 36 | 0.00 | 0.00 | 1 | **0.00** |
| `07_ds_dijkstra_sort` | **8.73** | 16.58 | 34.3 | 33.1 | 944.0 | 0 | 0 | 13,062 | 7.39 | 0.00 | 3 | **0.00** |
| `08_cpu_parallel_simd` | **0.30** | 8.10 | 5.7 | **576.6** | 906.5 | 0 | 0 | 40 | 0.13 | 0.00 | 1 | **0.00** |
| `09_concurrent_heavy` | **31.03** | 31.81 | 37.2 | 33.5 | 929.0 | 0 | 0 | 153,107 | 8.64 | 0.07 | 510 | **0.00** |
| `10_io_bound_net_fs` | **196.86** | 185.30 | 37.8 | 33.6 | 953.0 | 0 | 0 | 101,579 | 8.47 | 0.01 | 34 | **0.00** |
| `11_async_heavy` | **36.91** | 49.01 | 26.8 | 34.8 | 954.0 | 0 | 0 | 19,292 | 4.96 | 0.10 | 643 | **0.00** |

---

## 4. Per-Workload Illustrated Deep Dives (`01`–`11`)

### `01` — Scalar Hash — BLAKE2b 4 MiB + 1M Scalar Loop

![01_scalar_hash](./figures/01_scalar_hash.svg)

- **Workload Profile**: Measures 64-bit bitwise rotation (`rotr64`), unaligned little-endian loads, and unboxed array indexing over a 4 MiB buffer plus a 1M-iteration scalar mixing loop. Expected output checksum: `5a608c385b7ae798`.
- **Wave 6 Analysis**: Confirmed Wave 6 regressions (reproduced in Run 1 & Run 2 per `wave6_report.md`): Keel Native 7.79→10.94 ms (+40.3%) (`CPU/it` 15.6 ms/it) and Keel CLR 9.55→13.09 ms (+37.0%) (`CPU/it` 41.0 ms/it). Keel JVM improves 20.64→18.07 ms (-12.5%) (`CPU/it` 97.7 ms/it). Keel WASM shows 25.62→36.79 ms (+43.6%) (Run 1 was flat; host/JIT variance), still 7.39× faster than Node V8.

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | GraalVM 25 (JIT) | `jvm` | `3+5` | **8.41** | 7.75–11.63 | 1.00× | — | — | 172.46 | 54.7 | 438 (164%) | 145.0 | 1,248.1 | 5.9 | `OK` |
| 2 | C (Clang -O3) | `native` | `1+3` | **8.54** | 8.51–8.58 | 1.02× | — | — | 15.82 | 7.8 | 31 (21%) | 5.0 | 1.5 | 151.5 | `OK` |
| 3 | Rust (-O3) | `native` | `1+3` | **8.90** | 8.64–9.71 | 1.06× | — | — | 13.68 | 11.7 | 47 (29%) | 5.4 | 1.7 | 168.5 | `OK` |
| 4 | Go | `native` | `1+3` | **9.31** | 8.34–10.23 | 1.11× | — | — | 20.00 | 7.8 | 31 (65%) | 7.5 | 12.9 | 2,467.5 | `OK` |
| 5 | .NET 11 (JIT) | `dotnet` | `3+5` | **10.49** | 8.58–11.23 | 1.25× | — | — | 57.17 | 17.6 | 141 (68%) | 24.5 | 7.9 | 64.0 | `OK` |
| 6 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **10.80** | 8.45–11.06 | 1.28× | — | — | 19.63 | 11.7 | 47 (41%) | 10.1 | 4.2 | 2,457.5 | `OK` |
| 7 | **Keel Native** | `keel` | `1+3` | **10.94** | 10.84–11.00 | 1.30× | 0.71× | 7.60× | 15.75 | 15.6 | 62 (25%) | 6.8 | 33.1 | 1,009.5 | `OK` |
| 8 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **11.13** | 10.68–11.13 | 1.32× | — | — | 140.07 | 52.7 | 422 (162%) | 51.0 | 1,144.0 | 5.9 | `OK` |
| 9 | GraalVM 25 Native | `jvm` | `1+3` | **11.56** | 11.39–11.67 | 1.38× | — | — | 22.64 | 27.3 | 109 (68%) | 10.9 | 15.8 | 13,144.0 | `OK` |
| 10 | Rust WASM (Wasmtime) | `wasm` | `1+3` | **11.63** | 8.52–12.50 | 1.38× | — | — | 49.44 | 3.9 | 16 (19%) | 10.3 | 1.7 | 433.1 | `OK` |
| 11 | **Keel CLR** | `dotnet` | `3+5` | **13.09** | 12.30–13.61 | 1.56× | 0.73× | 1072.0× | 226.27 | 41.0 | 328 (94%) | 49.9 | 33.6 | 767.5 | `OK` |
| 12 | **Keel JVM** | `jvm` | `3+5` | **18.07** | 16.55–26.57 | 2.15× | 1.14× | 602.4× | 223.79 | 97.7 | 781 (194%) | 66.3 | 1,152.7 | 667.5 | `OK` |
| 13 | **Keel WASM (V8)** | `wasm` | `0+1` | **36.79** | 36.79–36.79 | 4.38× | 0.70× | 2994.6× | 114.78 | 109.4 | 109 (93%) | 135.4 | 84.7 | 600.5 | `OK` |
| 14 | Haskell (GHC -O2) | `native` | `1+3` | **42.49** | 39.53–47.97 | 5.05× | — | — | 68.72 | 46.9 | 188 (65%) | 22.4 | 43.1 | 4,007.5 | `OK` |
| 15 | OCaml 5.5 | `native` | `1+3` | **112.28** | 110.29–124.58 | 13.4× | — | — | 131.56 | 117.2 | 469 (78%) | 13.4 | 7.7 | 5,336.6 | `OK` |
| 16 | Node V8 (JS) | `wasm` | `3+5` | **271.96** | 239.95–276.98 | 32.4× | — | — | 347.04 | 279.3 | 2234 (101%) | 122.6 | 25.1 | 34.7 | `OK` |

### `02` — GC Trees & Write Barriers — Depth 14 + 120 Mutation Rounds

![02_gc_trees_barriers](./figures/02_gc_trees_barriers.svg)

- **Workload Profile**: Stresses generational nursery allocation, survival promotion into old-gen, and remembered-set write barriers across depth-14 binary trees and 120 in-place mutation rounds. Dual heap (`malloc`/`Box`) and manual bump-arena rows are shown for C/Rust. Expected output checksum: `83ae29d65168059e`.
- **Wave 6 Analysis**: Keel Native runs at 56.83 ms (39.28→56.83 ms (+44.7%); note C also slowed `+22.5%` to 162.59 ms), staying 2.86× faster than heap C with 54.7 ms/it vs C 171.9 ms/it (`3.1×` less CPU). Keel JVM improves 41.71→38.58 ms (-7.5%) (`3+5=8` iters grew G1GC RSS to 661.3 MB). Keel CLR: 56.73→79.81 ms (+40.7%); Keel WASM: 130.93→141.11 ms (+7.8%) (`0.55×` Node V8).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | GraalVM 25 (JIT) | `jvm` | `3+5` | **20.13** | 14.45–30.98 | 1.00× | — | — | 132.84 | 64.5 | 516 (167%) | 667.2 | 1,279.6 | 3.0 | `OK` |
| 2 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **21.81** | 14.30–25.60 | 1.08× | — | — | 108.57 | 60.5 | 484 (176%) | 546.9 | 1,151.3 | 3.0 | `OK` |
| 3 | Rust WASM (Wasmtime, Arena) | `wasm` | `1+3` | **32.50** | 29.95–45.82 | 1.61× | — | — | 83.20 | 3.9 | 16 (8%) | 10.3 | 1.7 | 445.2 | `OK` |
| 4 | GraalVM 25 Native | `jvm` | `1+3` | **36.78** | 31.23–38.82 | 1.83× | — | — | 53.13 | 43.0 | 172 (51%) | 95.7 | 99.4 | 13,128.0 | `OK` |
| 5 | **Keel JVM** | `jvm` | `3+5` | **38.58** | 25.80–51.03 | 1.92× | 1.08× | 22.8× | 155.08 | 91.8 | 734 (153%) | 661.3 | 1,152.7 | 616.0 | `OK` |
| 6 | .NET 11 (JIT) | `dotnet` | `3+5` | **43.80** | 42.60–44.43 | 2.18× | — | — | 131.53 | 58.6 | 469 (97%) | 82.8 | 65.9 | 64.0 | `OK` |
| 7 | Rust (-O3, Arena) | `native` | `1+3` | **47.86** | 30.05–47.94 | 2.38× | — | — | 43.83 | 43.0 | 172 (52%) | 7.6 | 4.1 | 166.5 | `OK` |
| 8 | C (Clang -O3, Arena) | `native` | `1+3` | **49.50** | 47.54–49.63 | 2.46× | — | — | 59.13 | 46.9 | 188 (56%) | 7.5 | 4.9 | 154.0 | `OK` |
| 9 | Haskell (GHC -O2) | `native` | `1+3` | **54.99** | 15.04–57.80 | 2.73× | — | — | 89.44 | 46.9 | 188 (88%) | 208.1 | 205.4 | 4,007.5 | `OK` |
| 10 | **Keel Native** | `keel` | `1+3` | **56.83** | 47.18–60.99 | 2.82× | 0.69× | 6.85× | 58.16 | 54.7 | 219 (46%) | 103.8 | 101.2 | 925.0 | `OK` |
| 11 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **64.41** | 63.82–65.02 | 3.20× | — | — | 75.68 | 66.4 | 266 (96%) | 67.5 | 60.6 | 2,457.5 | `OK` |
| 12 | Go | `native` | `1+3` | **67.33** | 61.03–75.50 | 3.34× | — | — | 71.25 | 82.0 | 328 (116%) | 21.7 | 29.0 | 2,470.0 | `OK` |
| 13 | **Keel CLR** | `dotnet` | `3+5` | **79.81** | 55.11–88.47 | 3.96× | 0.71× | 35.6× | 268.32 | 93.8 | 750 (99%) | 103.7 | 86.1 | 686.0 | `OK` |
| 14 | OCaml 5.5 | `native` | `1+3` | **86.93** | 84.85–93.69 | 4.32× | — | — | 100.40 | 93.8 | 375 (101%) | 21.1 | 15.3 | 5,336.6 | `OK` |
| 15 | Rust WASM (Wasmtime) | `wasm` | `1+3` | **101.46** | 95.34–116.54 | 5.04× | — | — | 115.26 | 3.9 | 16 (4%) | 10.3 | 1.7 | 444.0 | `OK` |
| 16 | **Keel WASM (V8)** | `wasm` | `0+1` | **141.11** | 141.11–141.11 | 7.01× | 0.93× | 125.0× | 205.16 | 359.4 | 359 (172%) | 242.9 | 270.9 | 501.8 | `OK` |
| 17 | C (Clang -O3) | `native` | `1+3` | **162.59** | 131.09–198.30 | 8.08× | — | — | 196.35 | 171.9 | 688 (85%) | 7.2 | 4.0 | 154.0 | `OK` |
| 18 | Rust (-O3) | `native` | `1+3` | **168.23** | 154.89–183.32 | 8.36× | — | — | 176.52 | 168.0 | 672 (83%) | 7.6 | 4.3 | 165.0 | `OK` |
| 19 | Node V8 (JS) | `wasm` | `3+5` | **256.72** | 202.75–262.35 | 12.8× | — | — | 329.35 | 300.8 | 2406 (116%) | 247.4 | 153.6 | 34.7 | `OK` |

### `03` — JSON AST + Strict UTF-8 + 10k Closure Trampoline

![03_json_ast_utf8](./figures/03_json_ast_utf8.svg)

- **Workload Profile**: Combines recursive algebraic AST allocation, strict byte-level UTF-8 state-machine validation over 2,500 records, and 10,000 constant-stack `Bounce` closure trampoline steps. Expected output checksum: `999fe9e0680cd451`.
- **Wave 6 Analysis**: Headline JVM win: Keel JVM drops 19.18→13.31 ms (-30.6%) (`CPU/it` 125.0 ms/it, down from `210.9 ms/it` in W5). Keel CLR edges 11.51→11.87 ms (+3.1%) (`0.87×` .NET 11 JIT at 13.58 ms). Keel Native cuts young allocs `-16.7%` (`451.6k→376.3k`) at 20.58→28.21 ms (+37.1%). Keel WASM: 301.82→325.51 ms (+7.8%).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **3.95** | 3.07–8.47 | 1.00× | — | — | 108.64 | 62.5 | 500 (321%) | 112.8 | 1,164.9 | 9.0 | `OK` |
| 2 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **4.61** | 4.42–4.65 | 1.17× | — | — | 18.97 | 7.8 | 31 (93%) | 39.9 | 34.0 | 2,457.5 | `OK` |
| 3 | Rust WASM (Wasmtime) | `wasm` | `1+3` | **4.82** | 4.79–4.91 | 1.22× | — | — | 36.45 | 3.9 | 16 (26%) | 10.3 | 1.7 | 462.6 | `OK` |
| 4 | GraalVM 25 (JIT) | `jvm` | `3+5` | **5.15** | 3.91–8.08 | 1.30× | — | — | 140.00 | 80.1 | 641 (333%) | 296.8 | 1,356.7 | 9.0 | `OK` |
| 5 | Go | `native` | `1+3` | **5.25** | 4.73–5.72 | 1.33× | — | — | 15.64 | 3.9 | 16 (45%) | 12.2 | 18.5 | 2,482.0 | `OK` |
| 6 | Rust (-O3) | `native` | `1+3` | **5.70** | 5.36–5.92 | 1.44× | — | — | 12.40 | 7.8 | 31 (20%) | 5.3 | 1.4 | 180.5 | `OK` |
| 7 | OCaml 5.5 | `native` | `1+3` | **5.89** | 4.63–6.74 | 1.49× | — | — | 19.82 | 7.8 | 31 (78%) | 13.1 | 7.4 | 5,336.6 | `OK` |
| 8 | Haskell (GHC -O2) | `native` | `1+3` | **7.51** | 6.50–18.34 | 1.90× | — | — | 53.51 | 27.3 | 109 (119%) | 95.9 | 105.2 | 4,007.5 | `OK` |
| 9 | GraalVM 25 Native | `jvm` | `1+3` | **7.70** | 6.51–13.83 | 1.95× | — | — | 23.47 | 23.4 | 94 (58%) | 58.1 | 60.3 | 13,152.0 | `OK` |
| 10 | **Keel CLR** | `dotnet` | `3+5` | **11.87** | 9.81–16.10 | 3.01× | 0.97× | 40.4× | 244.71 | 41.0 | 328 (94%) | 92.4 | 74.0 | 745.5 | `OK` |
| 11 | C (Clang -O3) | `native` | `1+3` | **12.09** | 10.55–12.31 | 3.06× | — | — | 19.06 | 15.6 | 62 (62%) | 5.5 | 2.3 | 160.0 | `OK` |
| 12 | **Keel JVM** | `jvm` | `3+5` | **13.31** | 9.69–30.05 | 3.37× | 1.44× | 11.7× | 169.34 | 125.0 | 1000 (335%) | 169.3 | 1,183.5 | 663.1 | `OK` |
| 13 | .NET 11 (JIT) | `dotnet` | `3+5` | **13.58** | 11.17–15.77 | 3.44× | — | — | 69.05 | 19.5 | 156 (89%) | 71.1 | 54.4 | 64.0 | `OK` |
| 14 | Node V8 (JS) | `wasm` | `3+5` | **19.50** | 15.93–21.09 | 4.94× | — | — | 73.60 | 27.3 | 219 (101%) | 137.8 | 40.9 | 34.7 | `OK` |
| 15 | **Keel Native** | `keel` | `1+3` | **28.21** | 27.75–28.57 | 7.14× | 0.73× | 2.91× | 39.88 | 31.2 | 125 (29%) | 42.4 | 38.8 | 985.0 | `OK` |
| 16 | **Keel WASM (V8)** | `wasm` | `0+1` | **325.51** | 325.51–325.51 | 82.4× | 0.93× | 11.6× | 376.61 | 703.1 | 703 (171%) | 185.4 | 137.3 | 555.6 | `OK` |

### `04` — Structured Async Concurrency — 20k Channel Msgs + 100 Cancel Waves

![04_async_concurrency](./figures/04_async_concurrency.svg)

- **Workload Profile**: Evaluates structured `async.scope` task spawning, bounded channel handoff (20,000 messages), and deterministic LIFO `defer` cleanup across 100 cancellation waves. Expected output checksum: `411c1722ca400de8`.
- **Wave 6 Analysis**: Biggest Wave 6 win: Keel JVM drops 21.04→6.45 ms (-69.3%) (`1.25×` Java 25, `CPU/it` `140.6→72.3 ms/it`). Keel CLR runs at 7.34→7.27 ms (-0.9%) (`0.46×` .NET 11 JIT at 15.74 ms, `CPU/it` 39.1 ms/it). Keel Native is 2.83→4.36 ms (+54.1%) (`0.0 ms` sub-tick CPU under Win32 `15.625 ms` quantum).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | `1+3` | **2.17** | 2.08–2.49 | 1.00× | — | — | 8.76 | 31.2 | 125 (203%) | 4.5 | 0.8 | 152.5 | `OK` |
| 2 | Go | `native` | `1+3` | **2.58** | 2.07–2.59 | 1.19× | — | — | 9.75 | 0.0 | 0 (0%) | 7.7 | 14.2 | 2,645.5 | `OK` |
| 3 | GraalVM 25 Native | `jvm` | `1+3` | **4.05** | 4.05–4.18 | 1.87× | — | — | 17.91 | 15.6 | 62 (53%) | 21.7 | 23.9 | 13,232.0 | `OK` |
| 4 | **Keel Native** | `keel` | `1+3` | **4.36** | 3.78–4.46 | 2.01× | 0.65× | 0.83× | 12.51 | 0.0 | 0 (0%) | 10.5 | 33.3 | 922.5 | `OK` |
| 5 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **4.78** | 4.71–6.26 | 2.20× | — | — | 19.07 | 19.5 | 78 (230%) | 11.8 | 5.6 | 2,457.5 | `OK` |
| 6 | Rust (-O3) | `native` | `1+3` | **4.96** | 4.94–5.45 | 2.28× | — | — | 12.91 | 31.2 | 125 (172%) | 4.9 | 1.2 | 188.5 | `OK` |
| 7 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **5.15** | 4.61–7.54 | 2.37× | — | — | 97.79 | 103.5 | 828 (547%) | 71.2 | 1,162.3 | 4.7 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | `3+5` | **5.60** | 4.48–8.54 | 2.58× | — | — | 119.77 | 109.4 | 875 (495%) | 262.4 | 1,366.5 | 4.7 | `OK` |
| 9 | **Keel JVM** | `jvm` | `3+5` | **6.45** | 3.55–10.76 | 2.97× | 3.26× | 2.82× | 127.38 | 72.3 | 578 (276%) | 121.1 | 1,175.5 | 619.7 | `OK` |
| 10 | **Keel CLR** | `dotnet` | `3+5` | **7.27** | 4.74–8.74 | 3.35× | 1.01× | 9.19× | 281.10 | 39.1 | 312 (96%) | 89.5 | 70.6 | 693.5 | `OK` |
| 11 | .NET 11 (JIT) | `dotnet` | `3+5` | **15.74** | 8.92–16.69 | 7.24× | — | — | 76.48 | 91.8 | 734 (397%) | 40.7 | 23.2 | 64.0 | `OK` |
| 12 | Node V8 (JS) | `wasm` | `3+5` | **18.20** | 11.73–25.27 | 8.38× | — | — | 59.24 | 33.2 | 266 (139%) | 124.5 | 28.2 | 34.7 | `OK` |
| 13 | OCaml 5.5 | `native` | `1+3` | **47.13** | 46.92–49.44 | 21.7× | — | — | 65.97 | 148.4 | 594 (286%) | 12.3 | 33.6 | 5,336.6 | `OK` |
| 14 | **Keel WASM (V8)** | `wasm` | `0+1` | **84.69** | 84.69–84.69 | 39.0× | 0.87× | 3.82× | 148.60 | 218.8 | 219 (139%) | 147.9 | 99.8 | 509.1 | `OK` |
| 15 | Haskell (GHC -O2) | `native` | `1+3` | **135.46** | 130.60–137.94 | 62.4× | — | — | 155.74 | 277.3 | 1109 (196%) | 48.6 | 566.0 | 4,007.5 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `05` — N-Body Float64 Simulation — CLBG 100k Steps (Non-FMA IEEE-754)

![05_nbody_f64](./figures/05_nbody_f64.svg)

- **Workload Profile**: Runs 100,000 pairwise gravitational steps over 5 bodies in strict IEEE-754 `Float64` (`-ffp-contract=off` for bit-exact cross-architecture parity). Expected output checksum: `401296e3ff33a77e`.
- **Wave 6 Analysis**: All non-CLR Keel targets improve: Keel WASM 35.84→33.09 ms (-7.7%) (`0.66×` Node V8, `CPU` 93.8 ms/it), Keel JVM 39.82→37.36 ms (-6.2%) (`1.26×` Java 25), and Keel Native 35.06→34.21 ms (-2.4%) (`1.18×` C). Keel CLR: 35.71→37.97 ms (+6.3%) (`1.28×` .NET 11 JIT).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Rust (-O3) | `native` | `1+3` | **27.62** | 27.60–29.44 | 1.00× | — | — | 35.42 | 31.2 | 125 (80%) | 4.8 | 0.7 | 165.5 | `OK` |
| 2 | C (Clang -O3) | `native` | `1+3` | **28.89** | 27.79–29.64 | 1.05× | — | — | 39.81 | 27.3 | 109 (68%) | 4.4 | 0.6 | 151.0 | `OK` |
| 3 | GraalVM 25 Native | `jvm` | `1+3` | **29.12** | 28.72–31.73 | 1.05× | — | — | 42.30 | 31.2 | 125 (59%) | 9.8 | 15.8 | 13,132.0 | `OK` |
| 4 | Rust WASM (Wasmtime) | `wasm` | `1+3` | **29.24** | 29.20–29.32 | 1.06× | — | — | 64.98 | 3.9 | 16 (10%) | 10.3 | 1.7 | 432.1 | `OK` |
| 5 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **29.71** | 29.03–32.72 | 1.08× | — | — | 113.08 | 44.9 | 359 (109%) | 46.5 | 1,139.5 | 3.1 | `OK` |
| 6 | .NET 11 (JIT) | `dotnet` | `3+5` | **29.74** | 28.97–33.03 | 1.08× | — | — | 148.04 | 52.7 | 422 (99%) | 22.3 | 6.0 | 64.0 | `OK` |
| 7 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **30.38** | 29.91–30.80 | 1.10× | — | — | 42.15 | 31.2 | 125 (93%) | 9.1 | 3.2 | 2,457.5 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | `3+5` | **30.49** | 30.49–30.98 | 1.10× | — | — | 123.41 | 56.6 | 453 (133%) | 123.6 | 1,228.3 | 3.1 | `OK` |
| 9 | Go | `native` | `1+3` | **32.17** | 31.64–32.77 | 1.16× | — | — | 42.37 | 31.2 | 125 (88%) | 6.5 | 12.0 | 2,464.5 | `OK` |
| 10 | **Keel WASM (V8)** | `wasm` | `0+1` | **33.09** | 33.09–33.09 | 1.20× | 1.08× | 1349.5× | 99.68 | 93.8 | 94 (92%) | 133.8 | 82.7 | 518.6 | `OK` |
| 11 | **Keel Native** | `keel` | `1+3` | **34.21** | 32.75–34.21 | 1.24× | 1.03× | 11.2× | 41.59 | 31.2 | 125 (68%) | 5.2 | 33.1 | 920.0 | `OK` |
| 12 | OCaml 5.5 | `native` | `1+3` | **35.90** | 34.09–37.28 | 1.30× | — | — | 52.26 | 39.1 | 156 (97%) | 11.6 | 5.9 | 5,336.6 | `OK` |
| 13 | **Keel JVM** | `jvm` | `3+5` | **37.36** | 35.40–40.22 | 1.35× | 1.07× | 39.9× | 148.38 | 64.5 | 516 (121%) | 50.9 | 1,142.7 | 623.0 | `OK` |
| 14 | **Keel CLR** | `dotnet` | `3+5` | **37.97** | 34.27–38.82 | 1.37× | 0.94× | 129.7× | 225.31 | 54.7 | 438 (95%) | 46.9 | 30.7 | 702.0 | `OK` |
| 15 | Node V8 (JS) | `wasm` | `3+5` | **50.08** | 44.09–50.38 | 1.81× | — | — | 88.64 | 50.8 | 406 (98%) | 120.3 | 23.0 | 34.7 | `OK` |
| 16 | Haskell (GHC -O2) | `native` | `1+3` | **58.83** | 58.75–59.38 | 2.13× | — | — | 73.67 | 62.5 | 250 (99%) | 11.1 | 40.1 | 4,007.5 | `OK` |

### `06` — Fannkuch-Redux — CLBG N=9 Permutation Flips

![06_fannkuch_redux](./figures/06_fannkuch_redux.svg)

- **Workload Profile**: Executes heavy in-place integer slice reversal and permutation counting (`N=9`) with tight inner-loop bounds checks. Expected output checksum: `0000001e000021b5`.
- **Wave 6 Analysis**: Keel WASM drops 35.94→32.15 ms (-10.6%) and Keel CLR drops 21.37→19.32 ms (-9.6%). Keel JVM holds flat at 17.74→17.67 ms (-0.4%). Keel Native runs at 10.92→11.57 ms (+6.0%) (`1.25×` C; Run 1 variance filtered out by Run 2).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **8.55** | 8.13–10.38 | 1.00× | — | — | 20.90 | 11.7 | 47 (93%) | 9.1 | 3.2 | 2,457.5 | `OK` |
| 2 | Rust (-O3) | `native` | `1+3` | **9.06** | 8.36–10.16 | 1.06× | — | — | 15.99 | 7.8 | 31 (22%) | 4.8 | 0.7 | 172.5 | `OK` |
| 3 | C (Clang -O3) | `native` | `1+3` | **9.28** | 8.66–9.30 | 1.09× | — | — | 16.34 | 11.7 | 47 (30%) | 4.4 | 0.6 | 149.0 | `OK` |
| 4 | .NET 11 (JIT) | `dotnet` | `3+5` | **9.59** | 8.38–10.35 | 1.12× | — | — | 59.73 | 15.6 | 125 (99%) | 22.4 | 6.1 | 64.0 | `OK` |
| 5 | GraalVM 25 (JIT) | `jvm` | `3+5` | **9.69** | 8.58–10.47 | 1.13× | — | — | 105.34 | 52.7 | 422 (206%) | 142.6 | 1,247.7 | 1.6 | `OK` |
| 6 | Go | `native` | `1+3` | **11.07** | 10.32–11.37 | 1.30× | — | — | 20.50 | 11.7 | 47 (74%) | 6.5 | 12.0 | 2,461.0 | `OK` |
| 7 | Rust WASM (Wasmtime) | `wasm` | `1+3` | **11.38** | 11.18–11.40 | 1.33× | — | — | 45.47 | 0.0 | 0 (0%) | 10.3 | 1.7 | 434.6 | `OK` |
| 8 | **Keel Native** | `keel` | `1+3` | **11.57** | 11.10–13.86 | 1.35× | 0.94× | 30.0× | 17.37 | 15.6 | 62 (36%) | 5.2 | 33.1 | 903.5 | `OK` |
| 9 | GraalVM 25 Native | `jvm` | `1+3` | **11.79** | 8.94–12.27 | 1.38× | — | — | 26.05 | 15.6 | 62 (31%) | 9.8 | 15.8 | 13,124.0 | `OK` |
| 10 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **13.63** | 10.31–18.22 | 1.60× | — | — | 88.38 | 35.2 | 281 (148%) | 48.4 | 1,142.0 | 1.6 | `OK` |
| 11 | Node V8 (JS) | `wasm` | `3+5` | **13.81** | 11.49–22.52 | 1.62× | — | — | 59.82 | 21.5 | 172 (96%) | 118.8 | 21.8 | 34.7 | `OK` |
| 12 | OCaml 5.5 | `native` | `1+3` | **14.55** | 14.44–14.67 | 1.70× | — | — | 26.17 | 19.5 | 78 (109%) | 9.6 | 5.5 | 5,336.6 | `OK` |
| 13 | **Keel JVM** | `jvm` | `3+5` | **17.67** | 14.28–19.26 | 2.07× | 1.00× | 46.1× | 133.89 | 66.4 | 531 (178%) | 51.3 | 1,143.9 | 613.8 | `OK` |
| 14 | **Keel CLR** | `dotnet` | `3+5` | **19.32** | 17.41–21.61 | 2.26× | 1.11× | 178.6× | 182.31 | 41.0 | 328 (97%) | 46.0 | 29.7 | 680.0 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | `0+1` | **32.15** | 32.15–32.15 | 3.76× | 1.12× | 856.8× | 122.54 | 93.8 | 94 (92%) | 133.9 | 84.6 | 499.0 | `OK` |
| 16 | Haskell (GHC -O2) | `native` | `1+3` | **32.26** | 28.30–33.62 | 3.78× | — | — | 50.32 | 39.1 | 156 (107%) | 43.1 | 40.1 | 4,007.5 | `OK` |

### `07` — Data Structures — 200k Sieve + 65k MergeSort + 4×2048 Dijkstra

![07_ds_dijkstra_sort](./figures/07_ds_dijkstra_sort.svg)

- **Workload Profile**: Combines prime sieve scanning (200k), MergeSort (65k integers), and binary-heap Dijkstra shortest paths (4×2,048-node graphs). Expected output checksum: `5a2aa0248781b8d7`.
- **Wave 6 Analysis**: Major Wave 6 gains on JVM & Native: Keel JVM drops 22.44→11.16 ms (-50.2%) (recovering W5's regression), and Keel Native drops 12.27→8.73 ms (-28.9%) with young allocs cut `-49.7%` (`25,992→13,062`) and RSS `-7.4%` (`37.1→34.3 MB`). Confirmed CLR regression: Keel CLR 10.46→12.66 ms (+21.1%) (reproduced in Run 1 & Run 2). Keel WASM: 26.08→26.88 ms (+3.1%).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | C (Clang -O3) | `native` | `1+3` | **4.03** | 3.85–4.45 | 1.00× | — | — | 10.68 | 3.9 | 16 (10%) | 5.5 | 2.2 | 152.0 | `OK` |
| 2 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **5.02** | 4.96–5.18 | 1.25× | — | — | 18.33 | 11.7 | 47 (145%) | 12.8 | 6.8 | 2,457.5 | `OK` |
| 3 | Rust (-O3) | `native` | `1+3` | **5.83** | 5.68–5.86 | 1.45× | — | — | 12.05 | 3.9 | 16 (9%) | 5.7 | 2.3 | 168.5 | `OK` |
| 4 | Go | `native` | `1+3` | **6.36** | 5.79–6.78 | 1.58× | — | — | 14.41 | 7.8 | 31 (86%) | 11.3 | 17.3 | 2,467.0 | `OK` |
| 5 | Rust WASM (Wasmtime) | `wasm` | `1+3` | **6.60** | 6.58–6.65 | 1.64× | — | — | 37.08 | 15.6 | 62 (97%) | 10.3 | 1.7 | 435.0 | `OK` |
| 6 | Haskell (GHC -O2) | `native` | `1+3` | **6.83** | 6.50–8.95 | 1.70× | — | — | 22.61 | 11.7 | 47 (102%) | 19.9 | 48.1 | 4,007.5 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | `3+5` | **7.40** | 5.32–9.63 | 1.84× | — | — | 114.30 | 48.8 | 391 (213%) | 155.3 | 1,248.9 | 3.2 | `OK` |
| 8 | GraalVM 25 Native | `jvm` | `1+3` | **7.54** | 7.52–7.61 | 1.87× | — | — | 20.24 | 7.8 | 31 (20%) | 15.4 | 17.5 | 13,132.0 | `OK` |
| 9 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **8.13** | 7.04–9.18 | 2.02× | — | — | 88.73 | 41.0 | 328 (200%) | 62.6 | 1,142.6 | 3.2 | `OK` |
| 10 | **Keel Native** | `keel` | `1+3` | **8.73** | 8.26–8.76 | 2.17× | 1.41× | 15.8× | 16.58 | 7.8 | 31 (13%) | 34.3 | 33.1 | 944.0 | `OK` |
| 11 | .NET 11 (JIT) | `dotnet` | `3+5` | **8.81** | 8.73–9.14 | 2.19× | — | — | 67.75 | 15.6 | 125 (96%) | 27.2 | 11.0 | 64.0 | `OK` |
| 12 | **Keel JVM** | `jvm` | `3+5` | **11.16** | 7.40–25.22 | 2.77× | 2.01× | 33.2× | 181.72 | 84.0 | 672 (238%) | 106.3 | 1,156.2 | 642.2 | `OK` |
| 13 | **Keel CLR** | `dotnet` | `3+5` | **12.66** | 10.67–12.93 | 3.14× | 0.83× | 150.8× | 202.07 | 35.2 | 281 (100%) | 51.5 | 34.5 | 719.0 | `OK` |
| 14 | Node V8 (JS) | `wasm` | `3+5` | **20.79** | 17.78–31.58 | 5.16× | — | — | 90.38 | 48.8 | 391 (137%) | 128.1 | 30.9 | 34.7 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | `0+1` | **26.88** | 26.88–26.88 | 6.67× | 0.97× | 420.5× | 93.05 | 171.9 | 172 (175%) | 135.0 | 82.4 | 545.6 | `OK` |
| 16 | OCaml 5.5 | `native` | `1+3` | **44.81** | 38.16–57.29 | 11.1× | — | — | 71.07 | 46.9 | 188 (94%) | 15.4 | 10.3 | 5,336.6 | `OK` |

### `08` — Multi-Core Parallel + 128-bit SIMD — 4,096 Chunks Across All Cores

![08_cpu_parallel_simd](./figures/08_cpu_parallel_simd.svg)

- **Workload Profile**: Dispatches 4,096 independent chunks across all 16 logical CPU threads via disentangled `par.map` worker nurseries running 128-bit `I64x2`/`F64x2` vector kernels. Expected output checksum: `552a587ebbf5e3d0`.
- **Wave 6 Analysis**: Keel Native finishes in 0.31→0.30 ms (-5.2%) (`0.0 ms` sub-tick CPU, RSS 5.7 MB, Peak Commit **576.6 MB** from `par.map` worker arenas — watch item for Wave 6.1). Keel WASM drops 13.23→12.61 ms (-4.7%) (`0.11×` single-threaded Node V8). Note: Go `08` quantized to `0.00 ms` (`[0.0, 0.52, 0.0]`, parity OK) and is excluded from Go's 10-WL geometric mean.

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | GraalVM 25 Native | `jvm` | `1+3` | **0.21** | 0.21–0.21 | 1.00× | — | — | 13.09 | 7.8 | 31 (23%) | 10.4 | 15.8 | 13,136.0 | `OK` |
| 2 | C (Clang -O3) | `native` | `1+3` | **0.23** | 0.22–0.26 | 1.09× | — | — | 7.25 | 0.0 | 0 (0%) | 4.5 | 1.0 | 152.0 | `OK` |
| 3 | Rust (-O3) | `native` | `1+3` | **0.25** | 0.25–0.27 | 1.19× | — | — | 7.91 | 0.0 | 0 (0%) | 5.0 | 1.4 | 183.5 | `OK` |
| 4 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **0.27** | 0.27–0.29 | 1.29× | — | — | 12.79 | 3.9 | 16 (108%) | 9.4 | 3.5 | 2,457.5 | `OK` |
| 5 | **Keel Native** | `keel` | `1+3` | **0.30** | 0.29–0.30 | 1.41× | 1.05× | — | 8.10 | 0.0 | 0 (0%) | 5.7 | 576.6 | 906.5 | `OK` |
| 6 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **0.33** | 0.29–0.41 | 1.59× | — | — | 90.44 | 35.2 | 281 (304%) | 48.8 | 1,140.3 | 3.1 | `OK` |
| 7 | GraalVM 25 (JIT) | `jvm` | `3+5` | **0.36** | 0.35–0.42 | 1.72× | — | — | 104.24 | 27.3 | 219 (202%) | 118.2 | 1,223.5 | 3.1 | `OK` |
| 8 | Haskell (GHC -O2) | `native` | `1+3` | **0.44** | 0.42–0.50 | 2.09× | — | — | 19.81 | 7.8 | 31 (137%) | 19.1 | 560.9 | 4,007.5 | `OK` |
| 9 | .NET 11 (JIT) | `dotnet` | `3+5` | **0.99** | 0.93–1.16 | 4.73× | — | — | 83.20 | 23.4 | 188 (222%) | 24.7 | 13.2 | 64.0 | `OK` |
| 10 | OCaml 5.5 | `native` | `1+3` | **1.03** | 0.95–1.09 | 4.89× | — | — | 13.98 | 0.0 | 0 (0%) | 10.0 | 19.5 | 5,336.6 | `OK` |
| 11 | **Keel CLR** | `dotnet` | `3+5` | **1.43** | 1.27–4.15 | 6.82× | 0.94× | — | 211.00 | 29.3 | 234 (115%) | 50.9 | 32.0 | 681.0 | `OK` |
| 12 | **Keel JVM** | `jvm` | `3+5` | **3.88** | 3.21–4.89 | 18.4× | 1.03× | — | 111.81 | 48.8 | 391 (289%) | 58.3 | 1,146.7 | 609.9 | `OK` |
| 13 | **Keel WASM (V8)** | `wasm` | `0+1` | **12.61** | 12.61–12.61 | 60.0× | 1.05× | — | 106.15 | 218.8 | 219 (203%) | 179.7 | 170.3 | 497.0 | `OK` |
| 14 | Node V8 (JS) | `wasm` | `3+5` | **119.15** | 92.70–178.68 | 566.8× | — | — | 136.86 | 128.9 | 1031 (99%) | 121.0 | 23.6 | 34.7 | `OK` |
| 0-tk* | Go | `native` | `1+3` | **0.00*** | 0.00–0.52 | `0-tk*` | — | — | 8.48 | 0.0 | 0 (0%) | 7.3 | 13.6 | 2,472.0 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `09` — Contended Concurrency — MPMC Channel + Mutex + Atomic Queue

![09_concurrent_heavy](./figures/09_concurrent_heavy.svg)

- **Workload Profile**: Pushes high-contention OS thread synchronization across MPMC channels, `Mutex` critical sections, `Atomic` work queues, and barrier phases (25,000 items/producer). Expected output checksum: `c3da99b5a11c3c1b`.
- **Wave 6 Analysis**: Keel JVM improves 25.30→22.53 ms (-10.9%) (`CPU/it` `171.9→95.7 ms/it`), while Keel CLR runs at `0.71×` .NET 11 JIT despite wall 31.29→49.43 ms (+58.0%) (`CPU/it` 78.1 ms/it vs .NET 11 373.0 ms/it). Confirmed Native regression: Keel Native 24.32→31.03 ms (+27.6%) (`CPU/it` 31.2 ms/it, still `3×` less CPU than C 93.8 ms/it).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **6.22** | 5.38–7.16 | 1.00× | — | — | 105.66 | 140.6 | 1125 (678%) | 69.4 | 1,159.9 | 4.1 | `OK` |
| 2 | GraalVM 25 (JIT) | `jvm` | `3+5` | **7.26** | 6.96–9.94 | 1.17× | — | — | 130.86 | 144.5 | 1156 (582%) | 241.9 | 1,343.4 | 4.1 | `OK` |
| 3 | C (Clang -O3) | `native` | `1+3` | **8.69** | 8.61–9.98 | 1.40× | — | — | 15.46 | 93.8 | 375 (456%) | 4.5 | 0.9 | 153.5 | `OK` |
| 4 | Go | `native` | `1+3` | **9.69** | 9.31–9.87 | 1.56× | — | — | 17.46 | 35.2 | 141 (283%) | 8.0 | 15.1 | 2,476.5 | `OK` |
| 5 | GraalVM 25 Native | `jvm` | `1+3` | **9.86** | 9.52–9.99 | 1.58× | — | — | 23.90 | 43.0 | 172 (110%) | 47.4 | 50.0 | 13,232.0 | `OK` |
| 6 | **Keel JVM** | `jvm` | `3+5` | **22.53** | 20.00–28.33 | 3.62× | 1.12× | — | 173.24 | 95.7 | 766 (197%) | 288.3 | 1,177.5 | 624.0 | `OK` |
| 7 | Rust (-O3) | `native` | `1+3` | **22.83** | 21.88–23.56 | 3.67× | — | — | 32.22 | 187.5 | 750 (560%) | 5.0 | 1.3 | 190.0 | `OK` |
| 8 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **29.28** | 22.68–36.26 | 4.71× | — | — | 53.23 | 74.2 | 297 (232%) | 27.9 | 22.0 | 2,457.5 | `OK` |
| 9 | **Keel Native** | `keel` | `1+3` | **31.03** | 29.11–31.16 | 4.99× | 0.78× | — | 31.81 | 31.2 | 125 (39%) | 37.2 | 33.5 | 929.0 | `OK` |
| 10 | **Keel CLR** | `dotnet` | `3+5` | **49.43** | 37.62–52.23 | 7.94× | 0.63× | — | 296.99 | 78.1 | 625 (97%) | 91.1 | 71.9 | 700.5 | `OK` |
| 11 | Node V8 (JS) | `wasm` | `3+5` | **55.44** | 53.39–57.93 | 8.91× | — | — | 105.81 | 74.2 | 594 (115%) | 122.7 | 25.4 | 34.7 | `OK` |
| 12 | .NET 11 (JIT) | `dotnet` | `3+5` | **69.91** | 41.74–70.56 | 11.2× | — | — | 178.29 | 373.0 | 2984 (531%) | 29.5 | 18.0 | 64.0 | `OK` |
| 13 | Haskell (GHC -O2) | `native` | `1+3` | **112.29** | 105.19–134.99 | 18.0× | — | — | 133.80 | 902.3 | 3609 (743%) | 496.0 | 562.0 | 4,007.5 | `OK` |
| 14 | OCaml 5.5 | `native` | `1+3` | **121.48** | 117.98–122.29 | 19.5× | — | — | 132.89 | 488.3 | 1953 (398%) | 18.8 | 33.5 | 5,336.6 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | `0+1` | **242.13** | 242.13–242.13 | 38.9× | 0.96× | — | 371.41 | 468.8 | 469 (148%) | 151.6 | 104.3 | 516.9 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `10` — I/O-Bound Network & FS — 16 TCP Conns × 256 Reqs + 128×4 KiB Batch FS

![10_io_bound_net_fs](./figures/10_io_bound_net_fs.svg)

- **Workload Profile**: Exercises real host OS networking and filesystem paths: 16 concurrent loopback TCP connections exchanging 256 request/reply frames each, followed by 128 × 4 KiB batch file writes and sequential reads. Expected output checksum: `38150853ec9246ac`.
- **Wave 6 Analysis**: Keel JVM drops 297.00→258.15 ms (-13.1%) (`CPU/it` `609.4→384.8 ms/it` vs Java 25 570.3 ms/it). Keel WASM improves 486.90→464.60 ms (-4.6%) (`CPU` `937.5→781.2 ms`), and Keel CLR edges 233.12→226.96 ms (-2.6%) (`CPU/it` `585.9→488.3 ms/it`). Keel Native cuts young allocs `-24.5%` (`134.6k→101.6k`) at 175.06→196.86 ms (+12.5%).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | .NET 11 (JIT) | `dotnet` | `3+5` | **80.56** | 78.49–86.22 | 1.00× | — | — | 178.57 | 259.8 | 2078 (282%) | 31.4 | 18.7 | 64.0 | `OK` |
| 2 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **83.09** | 78.23–93.31 | 1.03× | — | — | 94.45 | 289.1 | 1156 (331%) | 19.4 | 13.2 | 2,457.5 | `OK` |
| 3 | GraalVM 25 Native | `jvm` | `1+3` | **95.68** | 95.14–97.91 | 1.19× | — | — | 116.94 | 367.2 | 1469 (288%) | 61.5 | 62.0 | 13,836.0 | `OK` |
| 4 | C (Clang -O3) | `native` | `1+3` | **123.94** | 120.62–142.32 | 1.54× | — | — | 142.51 | 148.4 | 594 (108%) | 5.8 | 2.0 | 170.5 | `OK` |
| 5 | Haskell (GHC -O2) | `native` | `1+3` | **126.21** | 113.76–142.89 | 1.57× | — | — | 151.57 | 195.3 | 781 (149%) | 87.1 | 624.0 | 4,007.5 | `OK` |
| 6 | OCaml 5.5 | `native` | `1+3` | **154.11** | 153.12–242.71 | 1.91× | — | — | 161.43 | 347.7 | 1391 (196%) | 14.1 | 10.3 | 5,336.6 | `OK` |
| 7 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **154.86** | 152.21–157.19 | 1.92× | — | — | 606.79 | 570.3 | 4562 (264%) | 93.8 | 1,180.9 | 7.5 | `OK` |
| 8 | GraalVM 25 (JIT) | `jvm` | `3+5` | **154.99** | 153.47–161.32 | 1.92× | — | — | 632.41 | 683.6 | 5469 (312%) | 325.2 | 1,425.6 | 7.5 | `OK` |
| 9 | Go | `native` | `1+3` | **162.30** | 144.13–169.83 | 2.01× | — | — | 130.78 | 207.0 | 828 (134%) | 15.4 | 21.5 | 3,401.0 | `OK` |
| 10 | Rust (-O3) | `native` | `1+3` | **162.47** | 160.35–229.14 | 2.02× | — | — | 125.58 | 156.2 | 625 (85%) | 6.0 | 2.5 | 211.5 | `OK` |
| 11 | **Keel Native** | `keel` | `1+3` | **196.86** | 177.68–208.09 | 2.44× | 0.89× | — | 185.30 | 140.6 | 562 (66%) | 37.8 | 33.6 | 953.0 | `OK` |
| 12 | **Keel CLR** | `dotnet` | `3+5` | **226.96** | 217.96–304.84 | 2.82× | 1.03× | — | 672.65 | 488.3 | 3906 (168%) | 102.1 | 79.0 | 729.5 | `OK` |
| 13 | **Keel JVM** | `jvm` | `3+5` | **258.15** | 249.88–266.55 | 3.20× | 1.15× | — | 536.89 | 384.8 | 3078 (124%) | 268.1 | 1,176.8 | 643.5 | `OK` |
| 14 | Node V8 (JS) | `wasm` | `3+5` | **274.93** | 232.69–618.65 | 3.41× | — | — | 338.00 | 246.1 | 1969 (76%) | 141.4 | 76.0 | 34.7 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | `0+1` | **464.60** | 464.60–464.60 | 5.77× | 1.05× | — | 569.02 | 781.2 | 781 (145%) | 178.6 | 129.9 | 550.0 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

### `11` — High-Concurrency Async Reactor — 512 Tasks (128 TCP + 384 Timers/Channels)

![11_async_heavy](./figures/11_async_heavy.svg)

- **Workload Profile**: Multiplexes 512 concurrent async tasks (128 non-blocking loopback TCP streams + 384 monotonic sleep timers and fan-in channels) on each target's native reactor. Expected output checksum: `874099979b69d662`.
- **Wave 6 Analysis**: Broad Wave 6 gains across VM targets: Keel JVM drops 59.89→47.54 ms (-20.6%), Keel WASM drops 184.03→161.63 ms (-12.2%), and Keel CLR drops 66.58→62.93 ms (-5.5%). Keel Native is 35.91→36.91 ms (+2.8%) (`CPU/it` 39.1 ms/it, `73%` utilization, young allocs `-13.8%`).

| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | W5→W6 | Ctrl→W6 | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 1 | Go | `native` | `1+3` | **9.30** | 8.04–11.56 | 1.00× | — | — | 20.88 | 58.6 | 234 (427%) | 21.5 | 29.3 | 3,390.0 | `OK` |
| 2 | Java 25 (HotSpot JIT) | `jvm` | `3+5` | **10.90** | 9.34–13.56 | 1.17× | — | — | 412.77 | 228.5 | 1828 (366%) | 91.2 | 1,160.1 | 6.3 | `OK` |
| 3 | GraalVM 25 (JIT) | `jvm` | `3+5` | **12.07** | 11.80–12.84 | 1.30× | — | — | 442.26 | 261.7 | 2094 (395%) | 235.1 | 1,318.7 | 6.3 | `OK` |
| 4 | GraalVM 25 Native | `jvm` | `1+3` | **14.50** | 14.25–15.10 | 1.56× | — | — | 32.27 | 168.0 | 672 (358%) | 22.7 | 23.7 | 13,696.0 | `OK` |
| 5 | .NET 11 (NativeAOT) | `dotnet` | `1+3` | **15.48** | 15.02–15.94 | 1.66× | — | — | 31.43 | 121.1 | 484 (605%) | 14.0 | 7.8 | 2,457.5 | `OK` |
| 6 | Haskell (GHC -O2) | `native` | `1+3` | **15.52** | 15.51–15.72 | 1.67× | — | — | 34.84 | 148.4 | 594 (712%) | 27.3 | 582.5 | 4,007.5 | `OK` |
| 7 | .NET 11 (JIT) | `dotnet` | `3+5` | **16.15** | 11.21–28.69 | 1.74× | — | — | 88.55 | 189.5 | 1516 (742%) | 32.3 | 19.6 | 64.0 | `OK` |
| 8 | C (Clang -O3) | `native` | `1+3` | **24.75** | 23.70–27.72 | 2.66× | — | — | 38.53 | 27.3 | 109 (70%) | 5.5 | 0.9 | 153.5 | `OK` |
| 9 | Rust (-O3) | `native` | `1+3` | **29.27** | 28.75–29.63 | 3.15× | — | — | 39.33 | 31.2 | 125 (77%) | 5.6 | 0.9 | 186.5 | `OK` |
| 10 | **Keel Native** | `keel` | `1+3` | **36.91** | 35.89–39.43 | 3.97× | 0.97× | — | 49.01 | 39.1 | 156 (73%) | 26.8 | 34.8 | 954.0 | `OK` |
| 11 | Node V8 (JS) | `wasm` | `3+5` | **43.83** | 43.12–48.81 | 4.71× | — | — | 125.97 | 62.5 | 500 (112%) | 138.5 | 41.1 | 34.7 | `OK` |
| 12 | **Keel JVM** | `jvm` | `3+5` | **47.54** | 45.28–51.08 | 5.11× | 1.26× | — | 245.73 | 207.0 | 1656 (275%) | 123.0 | 1,172.3 | 644.9 | `OK` |
| 13 | OCaml 5.5 | `native` | `1+3` | **62.15** | 61.19–63.34 | 6.68× | — | — | 77.09 | 179.7 | 719 (274%) | 30.3 | 49.1 | 5,336.6 | `OK` |
| 14 | **Keel CLR** | `dotnet` | `3+5` | **62.93** | 61.78–66.98 | 6.76× | 1.06× | — | 484.37 | 173.8 | 1391 (151%) | 89.6 | 67.7 | 730.5 | `OK` |
| 15 | **Keel WASM (V8)** | `wasm` | `0+1` | **161.63** | 161.63–161.63 | 17.4× | 1.14× | — | 237.45 | 484.4 | 484 (205%) | 165.5 | 116.6 | 554.3 | `OK` |
| — | Rust WASM (Wasmtime) | `wasm` | — | — | — | — | — | — | — | — | — | — | — | — | `UNSUPPORTED (WASI Preview 1 lacks threads/sockets)` |

---

## 5. Confirmed Findings & Wave 6.1 Follow-Up Targets

Cross-checked against Run 1 in [`wave6_report.md`](./wave6_report.md):

1. **Confirmed Native Regressions (Run 1 & Run 2)**: `01_scalar_hash` (`7.79 → 10.94 ms`, `+40.3%`, CPU/it `7.8 → 15.6 ms`) and `09_concurrent_heavy` (`24.32 → 31.03 ms`, `+27.6%`, CPU/it `23.4 → 31.2 ms`).
2. **Confirmed CLR Regressions (Run 1 & Run 2)**: `01_scalar_hash` (`9.55 → 13.09 ms`, `+37.0%`) and `07_ds_dijkstra_sort` (`10.46 → 12.66 ms`, `+21.1%`).
3. **Memory Commit / RSS Hotspots**: Keel Native `08` commits `576.6 MB` private pagefile (`par.map` worker arenas) while RSS stays `5.7 MB`; Keel JVM RSS grew under `3+5=8` JIT iters (`127.0 MB` GM; `02: 661.3 MB`, `09: 288.3 MB`, `10: 268.1 MB`).
4. **Noise Filtered Out by Run 2**: `Keel Native 06` (`+25.0%` R1 → `+6.0%` R2) and `Keel WASM 01` (`0.0%` R1 → `+43.6%` R2) were host/JIT variance.

---

## 6. Toolchain Provenance & Methodology

- **Measurement Hygiene**: In-process warmup (`in_process (discarded warmup iterations execute inside the same process before measured iterations)`); AOT/Native peers and `Keel Native` run `1+3=4` iters, JIT/VM targets including `Keel JVM` and `Keel CLR` (`--keel-vm-reps jit`) run `3+5=8` iters (vs Wave 5 `1+3=4` `auto`), and `Keel WASM (V8)` runs `0+1=1` (includes V8 Liftoff→TurboFan OSR compile time).
- **Historical 3-OS Datasets**: Earlier macOS arm64 (`Apple M4 Pro`, `darwin_arm64_full.json`) and Linux x86_64 (`i7-12700H`, `linux_x86_64_full.json`) runs remain archived under `results/` alongside [`dashboard.html`](./dashboard.html).

| Key | Version / Flag |
| :--- | :--- |
| `keel` | `keel 1.3.0` |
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
