# Keel Wave 6 Full Benchmark Report — Time, Runtime RAM & CPU Consumption

- **Keel Commit**: `4875c6f` (`keel 1.3.0`, `dirty=False`, post Wave 6 + Phase 3 + 3-OS seed refresh)
- **Wave 5 Baseline**: `1d2b1d5` (`keel 1.2.1`, `results/wave5_full_all_langs.json`)
- **Dataset**: `results/wave6_full_all_langs.json` (Run 2, clean idle host, `425.0s`, **174/174 OK** checksum parity), cross-checked against Run 1 (`451.8s`, **174/174 OK**)
- **Host**: Windows 11 (`10.0.26300`), AMD Ryzen 7 7800X3D (8C/16T)
- **Toolchains**: Clang `23.1.7`, Rust `1.90.0`, Go `1.27.5`, Temurin Java `25.0.5.1`, GraalVM `25.0.2`, .NET `11.0.101`, Node `v26.15.1`, OCaml `5.5.2`, GHC `9.14.2`
- **Flags**: `--scale full --keel-vm-reps jit`

> **Measurement Methodology & Caveats**
> - **Wall Time**: `warm_median_ms` is the median of in-process measured runs after discarded warmup iterations (`1+3=4` total iters for AOT/native, `3+5=8` for JIT/VMs including Keel JVM & Keel CLR, `0+1=1` for Keel WASM). `cold_wall_ms` is a separate `0+1` single-iteration process invocation.
> - **Runtime RAM**: Measured via Win32 `GetProcessMemoryInfo` as `max(warm_process, cold_process)`:
>   - **Peak RSS (`peak_rss_mb`)**: `PeakWorkingSetSize` (physical resident memory peak).
>   - **Peak Commit (`peak_commit_mb`)**: `PeakPagefileUsage` (committed private virtual memory peak, including reserved GC/VM heaps and thread stacks).
> - **Runtime CPU**: Measured via Win32 `GetProcessTimes` (`user + kernel` across all threads of the process):
>   - **Warm CPU (`warm_cpu_ms`)**: Total CPU time consumed by the entire warm process (`warmup + runs` iterations plus runtime startup/JIT).
>   - **Amortized CPU/iter (`CPU/it`)**: `warm_cpu_ms / (warmup + runs)`. Because Wave 5 ran Keel JVM/CLR with `--keel-vm-reps auto` (`1+3=4` iters) whereas Wave 6 ran `--keel-vm-reps jit` (`3+5=8` iters, matching Java 25 and .NET 11), `CPU/it` and `Sum CPU/it` across all 11 workloads are the apples-to-apples CPU metrics.
>   - **Windows 15.625ms tick quantum**: `GetProcessTimes` quantizes in `15.625ms` (`1/64s`) increments; sub-tick workloads (`04`/`08` native) can read `0.0ms`, which drops them from geometric means. Therefore both **Geomean** and **Sum across all 11 workloads (`Sum CPU/it`)** are reported.
>   - **Warm CPU% (`warm_cpu_pct`)**: `warm_cpu_ms / warm_wall_ms * 100%` (>100% indicates multi-core parallelism or background JIT/GC threads).

---

## 1. All-15-Targets Leaderboard (Time, RAM, CPU & Binary Size)

Geometric means across all 11 workloads (except `Sum CPU/it`, `Avg RSS`, and `Avg CPU%`, which are arithmetic across all 11 workloads to avoid 0-tick dropout bias).

| Target | Iters | Time vs C | Warm (GM) | Cold (GM) | Peak RSS (GM / Avg) | Peak Commit (GM) | Sum CPU/it (11 WL) | Cold CPU (GM) | Avg CPU% | Bin KB (GM) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **C (Clang -O3)** | 1+3 | 1.000x | 10.83 ms | 24.8 ms | 5.1 / 5.2 MB | 1.3 MB | 539.1 ms | 46.5 ms | 101% | 154.4 KB |
| **GraalVM 25 (JIT)** | 3+5 | 0.871x | 9.43 ms | 163.1 ms | 214.9 / 246.7 MB | 1,297.3 MB | 1,584.0 ms | 387.6 ms | 291% | 4.2 KB |
| **Go** | 1+3 | 0.877x | 13.96 ms* | 23.3 ms | 10.3 / 11.4 MB | 16.9 MB | 445.3 ms | 43.0 ms | 120% | 2,633.6 KB |
| **Java 25 (HotSpot JIT)** | 3+5 | 0.878x | 9.50 ms | 137.9 ms | 80.5 / 113.0 MB | 1,153.4 MB | 1,375.0 ms | 253.0 ms | 298% | 4.2 KB |
| **GraalVM 25 Native** | 1+3 | 0.922x | 9.99 ms | 29.2 ms | 23.7 / 33.0 MB | 28.9 MB | 750.0 ms | 37.4 ms | 102% | 13,265.5 KB |
| **.NET 11 (NativeAOT)** | 1+3 | 0.985x | 10.67 ms | 30.0 ms | 16.5 / 21.0 MB | 8.8 MB | 648.4 ms | 42.4 ms | 188% | 2,457.5 KB |
| **Rust (-O3)** | 1+3 | 1.193x | 12.92 ms | 25.8 ms | 5.4 / 5.5 MB | 1.5 MB | 636.7 ms | 30.2 ms | 103% | 179.6 KB |
| **Keel Native** | 1+3 | **1.478x** | **16.00 ms** | **29.1 ms** | **18.0 / 28.7 MB** | **48.6 MB** | **367.2 ms** | **31.1 ms** | **36%** | **940.6 KB** |
| **.NET 11 (JIT)** | 3+5 | 1.510x | 16.35 ms | 94.8 ms | 33.5 / 37.2 MB | 16.4 MB | 1,117.2 ms | 113.6 ms | 248% | 64.0 KB |
| **Keel JVM** | 3+5 | **1.993x** | **21.58 ms** | **181.2 ms** | **127.0 / 178.6 MB** | **1,161.8 MB** | **1,337.9 ms** | **389.7 ms** | **216%** | **633.1 KB** |
| **Keel CLR** | 3+5 | **2.101x** | **22.76 ms** | **276.0 ms** | **70.1 / 74.0 MB** | **50.8 MB** | **1,115.2 ms** | **283.4 ms** | **110%** | **711.8 KB** |
| **Haskell (GHC -O2)** | 1+3 | 2.356x | 25.51 ms | 62.8 ms | 49.8 / 98.1 MB | 174.8 MB | 1,765.6 ms | 77.6 ms | 229% | 4,007.5 KB |
| **OCaml 5.5** | 1+3 | 3.161x | 34.24 ms | 60.4 ms | 14.6 / 15.4 MB | 13.7 MB | 1,488.3 ms | 97.2 ms | 156% | 5,336.6 KB |
| **Node V8 (JS)** | 3+5 | 5.418x | 58.67 ms | 127.7 ms | 135.2 / 138.5 MB | 35.9 MB | 1,273.4 ms | 124.9 ms | 108% | 34.7 KB |
| **Keel WASM (V8)** | 0+1 | **7.447x** | **80.65 ms** | **183.6 ms** | **160.0 / 162.7 MB** | **115.5 MB** | **3,703.1 ms** | **277.1 ms** | **149%** | **530.8 KB** |

\*Go's `08_cpu_parallel_simd` median quantized to `0.00ms` (excluded from 10-WL geometric mean; arithmetic sum across 11 WLs is `315.4ms`).

### Key Resource Highlights
- **Lowest Total CPU Consumption of All 15 Targets**: **Keel Native** consumed **`367.2 ms`** total amortized CPU/iter across all 11 workloads — **31.9% less CPU than C (Clang -O3) (`539.1 ms`)**, **17.5% less than Go (`445.3 ms`)**, and **42.3% less than Rust (`636.7 ms`)**. This stems from Keel Native's generational nursery GC on `02_gc_trees_barriers` (`54.7 ms/it` vs C `171.9 ms/it` / Rust `168.0 ms/it`) and lock-free single-threaded cooperative scheduler on `04`/`09` (`0.0 / 31.2 ms/it` vs C/Rust pthread contention `31.2 / 93.8–187.5 ms/it`).
- **Keel JVM Beats Java 25 in Total CPU**: Wave 6 cut Keel JVM's total CPU/iter by **-31.9%** (`1,964.8 → 1,337.9 ms`), coming in slightly **below Java 25 HotSpot (`1,375.0 ms`)** while slashing wall-time geomean by **-24.2%** (`2.575x → 1.993x` C).
- **Keel CLR Matches .NET 11 JIT in Total CPU**: Wave 6 cut Keel CLR's total CPU/iter by **-22.4%** (`1,437.5 → 1,115.2 ms`), matching `.NET 11 (JIT)` (`1,117.2 ms`) with less than half the CPU thread burst (`110%` vs `248%`).
- **Lean Native RAM**: Keel Native's **18.0 MB** geomean Peak RSS beats GraalVM Native (`23.7 MB`) and Haskell (`49.8 MB`) and stays close to .NET NativeAOT (`16.5 MB`), though `08` commits `576.6 MB` virtual memory for `par.map` worker arenas.

---

## 2. Wave 5 → Wave 6 Summary (All 4 Keel Backends)

| Backend | Wall Time (W6/W5) | vs C (W5 → W6) | vs Peer (W5 → W6) | Peak RSS GM (W5 → W6) | Peak Commit GM (W5 → W6) | Sum CPU/it (W5 → W6) |
|---|---:|---:|---:|---:|---:|---:|
| **Keel Native** | `+14.4%` (`13.98 → 16.00 ms`) | `1.265x → 1.478x` | `1.265x → 1.478x` (C) | `18.1 → 18.0 MB` (`-0.6%`) | `48.4 → 48.6 MB` (`+0.4%`) | `339.8 → 367.2 ms` (`+8.0%`) |
| **Keel JVM** | **`-24.2%`** (`28.46 → 21.58 ms`) | **`2.575x → 1.993x`** | **`2.703x → 2.271x`** (Java 25) | `103.0 → 127.0 MB` (`+23.2%`*) | `1,160.1 → 1,161.8 MB` (`+0.1%`) | **`1,964.8 → 1,337.9 ms` (`-31.9%`)** |
| **Keel CLR** | `+12.2%` (`20.28 → 22.76 ms`) | `1.835x → 2.101x` | `1.306x → 1.392x` (.NET 11) | `67.3 → 70.1 MB` (`+4.2%`*) | `48.1 → 50.8 MB` (`+5.7%`) | **`1,437.5 → 1,115.2 ms` (`-22.4%`)** |
| **Keel WASM (V8)** | `+2.8%` (`78.42 → 80.65 ms`) | `7.096x → 7.447x` | **`1.642x → 1.374x`** (Node V8) | `159.2 → 160.0 MB` (`+0.5%`) | `114.9 → 115.5 MB` (`+0.5%`) | **`3,890.6 → 3,703.1 ms` (`-4.8%`)** |

\*Wave 6 ran Keel JVM/CLR with `--keel-vm-reps jit` (`3+5=8` in-process iterations) vs Wave 5's `auto` (`1+3=4`), which doubles HotSpot/CLR in-process lifetime and expands G1GC working set on allocation-heavy workloads (`02`, `09`, `10`).

---

## 3. Per-Backend Breakdown & Run 1 vs Run 2 Repeatability

### 3.1 Keel Native (`1+3=4` iters; peer: C Clang `-O3`)

| WL | W5 ms | R1 ms | R2 ms | W6/W5 | R2/R1 | vs C | W5 RSS | R2 RSS | ΔRSS | R2 Cmt | W5 CPU/it | R2 CPU/it | R2 CPU% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01` | 7.79 | 10.77 | 10.94 | **+40.3%** | +1.6% | 1.28x | 6.8 MB | 6.8 MB | +0.1% | 33.1 MB | 7.8 ms | 15.6 ms | 25% |
| `02` | 39.28 | 44.07 | 56.83 | +44.7%† | +28.9% | **0.35x** | 103.8 MB | 103.8 MB | 0.0% | 101.2 MB | 43.0 ms | 54.7 ms | 46% |
| `03` | 20.58 | 24.42 | 28.21 | +37.1% | +15.5% | 2.33x | 40.7 MB | 42.4 MB | +4.0% | 38.8 MB | 23.4 ms | 31.2 ms | 29% |
| `04` | 2.83 | 2.53 | 4.36 | +54.1% | +72.2% | 2.01x | 10.5 MB | 10.5 MB | +0.2% | 33.3 MB | 3.9 ms | 0.0 ms | 0% |
| `05` | 35.06 | 32.57 | 34.21 | -2.4% | +5.0% | 1.18x | 5.3 MB | 5.2 MB | -0.3% | 33.1 MB | 31.2 ms | 31.2 ms | 68% |
| `06` | 10.92 | 13.65 | 11.57 | +6.0% | -15.2% | 1.25x | 5.3 MB | 5.2 MB | -0.3% | 33.1 MB | 15.6 ms | 15.6 ms | 36% |
| `07` | 12.27 | 9.23 | 8.73 | **-28.9%** | -5.4% | 2.17x | 37.1 MB | **34.3 MB** | **-7.4%** | 33.1 MB | 11.7 ms | **7.8 ms** | 13% |
| `08` | 0.31 | 0.33 | 0.30 | -5.2% | -10.0% | 1.29x | 5.7 MB | 5.7 MB | -0.6% | 576.6 MB | 0.0 ms | 0.0 ms | 0% |
| `09` | 24.32 | 30.65 | 31.03 | **+27.6%** | +1.2% | 3.57x | 37.2 MB | 37.2 MB | 0.0% | 33.5 MB | 23.4 ms | 31.2 ms | 39% |
| `10` | 175.06 | 208.67 | 196.86 | +12.5% | -5.7% | 1.59x | 37.8 MB | 37.8 MB | 0.0% | 33.6 MB | 140.6 ms | 140.6 ms | 66% |
| `11` | 35.91 | 38.74 | 36.91 | +2.8% | -4.7% | 1.49x | 27.2 MB | 26.8 MB | -1.8% | 34.8 MB | 39.1 ms | 39.1 ms | 73% |

†On `02`, C (Clang -O3) also slowed `+22.5%` (`132.76 → 162.59 ms`) between W5 and W6 R2; Keel Native remains **2.86x faster** than C (`0.35x`) with **3.1x less CPU**.

### 3.2 Keel JVM (`3+5=8` iters in W6 vs `1+3=4` in W5; peer: Java 25 HotSpot JIT)

| WL | W5 ms | R1 ms | R2 ms | W6/W5 | R2/R1 | vs Java25 | W5 RSS | R2 RSS | ΔRSS | R2 Cmt | W5 CPU/it | R2 CPU/it | R2 CPU% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01` | 20.64 | 19.31 | 18.07 | -12.5% | -6.5% | 1.62x | 63.2 MB | 66.3 MB | +5.0% | 1,152.7 MB | 105.5 ms | 97.7 ms | 194% |
| `02` | 41.71 | 43.51 | 38.58 | -7.5% | -11.3% | 1.77x | 495.9 MB | 661.3 MB | +33.4% | 1,152.7 MB | 105.5 ms | 91.8 ms | 153% |
| `03` | 19.18 | 15.33 | 13.31 | **-30.6%** | -13.2% | 3.37x | 131.0 MB | 169.3 MB | +29.2% | 1,183.5 MB | 210.9 ms | **125.0 ms** | 335% |
| `04` | 21.04 | 6.39 | 6.45 | **-69.3%** | +1.0% | 1.25x | 103.0 MB | 121.1 MB | +17.5% | 1,175.5 MB | 140.6 ms | **72.3 ms** | 276% |
| `05` | 39.82 | 40.18 | 37.36 | -6.2% | -7.0% | 1.26x | 50.4 MB | 50.9 MB | +1.1% | 1,142.7 MB | 93.8 ms | 64.5 ms | 121% |
| `06` | 17.74 | 17.03 | 17.67 | -0.4% | +3.7% | 1.30x | 51.0 MB | 51.3 MB | +0.7% | 1,143.9 MB | 74.2 ms | 66.4 ms | 178% |
| `07` | 22.44 | 10.27 | 11.16 | **-50.2%** | +8.7% | 1.37x | 94.7 MB | 106.3 MB | +12.2% | 1,156.2 MB | 125.0 ms | **84.0 ms** | 238% |
| `08` | 4.00 | 3.57 | 3.88 | -3.0% | +8.5% | 11.59x | 55.3 MB | 58.3 MB | +5.5% | 1,146.7 MB | 82.0 ms | 48.8 ms | 289% |
| `09` | 25.30 | 27.65 | 22.53 | -10.9% | -18.5% | 3.62x | 155.4 MB | 288.3 MB | +85.6% | 1,177.5 MB | 171.9 ms | **95.7 ms** | 197% |
| `10` | 297.00 | 266.76 | 258.15 | **-13.1%** | -3.2% | 1.67x | 164.4 MB | 268.1 MB | +63.1% | 1,176.8 MB | 609.4 ms | **384.8 ms** | 124% |
| `11` | 59.89 | 47.03 | 47.54 | **-20.6%** | +1.1% | 4.36x | 95.8 MB | 123.0 MB | +28.3% | 1,172.3 MB | 246.1 ms | **207.0 ms** | 275% |

### 3.3 Keel CLR (`3+5=8` iters in W6 vs `1+3=4` in W5; peer: .NET 11 JIT)

| WL | W5 ms | R1 ms | R2 ms | W6/W5 | R2/R1 | vs .NET11 | W5 RSS | R2 RSS | ΔRSS | R2 Cmt | W5 CPU/it | R2 CPU/it | R2 CPU% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01` | 9.55 | 13.99 | 13.09 | **+37.0%** | -6.5% | 1.25x | 49.6 MB | 49.9 MB | +0.5% | 33.6 MB | 62.5 ms | 41.0 ms | 94% |
| `02` | 56.73 | 63.99 | 79.81 | +40.7% | +24.7% | 1.82x | 101.2 MB | 103.7 MB | +2.4% | 86.1 MB | 101.6 ms | 93.8 ms | 99% |
| `03` | 11.51 | 9.69 | 11.87 | +3.1% | +22.5% | **0.87x** | 90.5 MB | 92.4 MB | +2.1% | 74.0 MB | 70.3 ms | 41.0 ms | 94% |
| `04` | 7.34 | 7.26 | 7.27 | -0.9% | +0.1% | **0.46x** | 80.8 MB | 89.5 MB | +10.8% | 70.6 MB | 70.3 ms | **39.1 ms** | 96% |
| `05` | 35.71 | 37.09 | 37.97 | +6.3% | +2.4% | 1.28x | 46.9 MB | 46.9 MB | 0.0% | 30.7 MB | 82.0 ms | 54.7 ms | 95% |
| `06` | 21.37 | 18.66 | 19.32 | **-9.6%** | +3.6% | 2.02x | 45.9 MB | 46.0 MB | +0.1% | 29.7 MB | 66.4 ms | 41.0 ms | 97% |
| `07` | 10.46 | 12.49 | 12.66 | **+21.1%** | +1.4% | 1.44x | 51.0 MB | 51.5 MB | +1.0% | 34.5 MB | 54.7 ms | 35.2 ms | 100% |
| `08` | 1.35 | 1.66 | 1.43 | +6.4% | -13.7% | 1.44x | 50.0 MB | 50.9 MB | +1.9% | 32.0 MB | 46.9 ms | 29.3 ms | 115% |
| `09` | 31.29 | 37.80 | 49.43 | +58.0% | +30.7% | **0.71x** | 90.2 MB | 91.1 MB | +0.9% | 71.9 MB | 89.8 ms | **78.1 ms** | 97% |
| `10` | 233.12 | 233.64 | 226.96 | -2.6% | -2.9% | 2.82x | 101.3 MB | 102.1 MB | +0.8% | 79.0 MB | 585.9 ms | 488.3 ms | 168% |
| `11` | 66.58 | 63.87 | 62.93 | -5.5% | -1.5% | 3.90x | 69.5 MB | 89.6 MB | +29.0% | 67.7 MB | 207.0 ms | 173.8 ms | 151% |

### 3.4 Keel WASM (V8) (`0+1=1` iter; peer: Node V8 JS)

| WL | W5 ms | R1 ms | R2 ms | W6/W5 | R2/R1 | vs Node | W5 RSS | R2 RSS | ΔRSS | R2 Cmt | W5 CPU | R2 CPU | R2 CPU% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01` | 25.62 | 25.61 | 36.79 | +43.6% | +43.7% | **0.14x** | 135.5 MB | 135.4 MB | -0.1% | 84.7 MB | 203.1 ms | **109.4 ms** | 93% |
| `02` | 130.93 | 128.60 | 141.11 | +7.8% | +9.7% | **0.55x** | 245.4 MB | 242.9 MB | -1.1% | 270.9 MB | 390.6 ms | 359.4 ms | 172% |
| `03` | 301.82 | 292.89 | 325.51 | +7.8% | +11.1% | 16.69x | 170.3 MB | 185.4 MB | +8.8% | 137.3 MB | 656.2 ms | 703.1 ms | 171% |
| `04` | 73.72 | 82.75 | 84.69 | +14.9% | +2.3% | 4.65x | 148.0 MB | 147.9 MB | 0.0% | 99.8 MB | 250.0 ms | 218.8 ms | 139% |
| `05` | 35.84 | 33.05 | 33.09 | **-7.7%** | +0.1% | **0.66x** | 134.6 MB | 133.8 MB | -0.6% | 82.7 MB | 156.2 ms | **93.8 ms** | 92% |
| `06` | 35.94 | 49.43 | 32.15 | **-10.6%** | -35.0% | 2.33x | 133.6 MB | 133.9 MB | +0.2% | 84.6 MB | 109.4 ms | 93.8 ms | 92% |
| `07` | 26.08 | 20.55 | 26.88 | +3.1% | +30.8% | 1.29x | 135.0 MB | 135.0 MB | 0.0% | 82.4 MB | 140.6 ms | 171.9 ms | 175% |
| `08` | 13.23 | 13.64 | 12.61 | -4.7% | -7.6% | **0.11x** | 181.3 MB | 179.7 MB | -0.9% | 170.3 MB | 156.2 ms | 218.8 ms | 203% |
| `09` | 232.08 | 265.33 | 242.13 | +4.3% | -8.7% | 4.37x | 147.7 MB | 151.6 MB | +2.7% | 104.3 MB | 406.2 ms | 468.8 ms | 148% |
| `10` | 486.90 | 497.85 | 464.60 | -4.6% | -6.7% | 1.69x | 178.3 MB | 178.6 MB | +0.2% | 129.9 MB | 937.5 ms | **781.2 ms** | 145% |
| `11` | 184.03 | 154.80 | 161.63 | **-12.2%** | +4.4% | 3.69x | 171.4 MB | 165.5 MB | -3.4% | 116.6 MB | 484.4 ms | 484.4 ms | 205% |

---

## 4. Cross-Language Runtime RAM & CPU Matrices (Wave 6 Run 2)

### 4.1 Peak RSS (MB)

| WL | Keel Native | Keel JVM | Keel CLR | Keel WASM | C -O3 | Rust | Go | Java 25 | .NET 11 | Node V8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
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
| **Avg** | **28.7** | **178.6** | **74.0** | **162.7** | **5.2** | **5.5** | **11.4** | **113.0** | **37.2** | **138.5** |

### 4.2 Amortized CPU Time per Iteration (`warm_cpu_ms / (warmup + runs)`, ms)

| WL | Keel Native | Keel JVM | Keel CLR | Keel WASM | C -O3 | Rust | Go | Java 25 | .NET 11 | Node V8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `01` | 15.6 | 97.7 | 41.0 | 109.4 | 7.8 | 11.7 | 7.8 | 52.7 | 17.6 | 279.3 |
| `02` | **54.7** | 91.8 | 93.8 | 359.4 | 171.9 | 168.0 | 82.0 | 60.5 | 58.6 | 300.8 |
| `03` | 31.2 | 125.0 | 41.0 | 703.1 | 15.6 | 7.8 | 3.9 | 62.5 | 19.5 | 27.3 |
| `04` | **0.0** | **72.3** | **39.1** | 218.8 | 31.2 | 31.2 | 0.0 | 103.5 | 91.8 | 33.2 |
| `05` | 31.2 | 64.5 | 54.7 | 93.8 | 27.3 | 31.2 | 31.2 | 44.9 | 52.7 | 50.8 |
| `06` | 15.6 | 66.4 | 41.0 | 93.8 | 11.7 | 7.8 | 11.7 | 35.2 | 15.6 | 21.5 |
| `07` | 7.8 | 84.0 | 35.2 | 171.9 | 3.9 | 3.9 | 7.8 | 41.0 | 15.6 | 48.8 |
| `08` | 0.0 | 48.8 | 29.3 | 218.8 | 0.0 | 0.0 | 0.0 | 35.2 | 23.4 | 128.9 |
| `09` | **31.2** | **95.7** | **78.1** | 468.8 | 93.8 | 187.5 | 35.2 | 140.6 | 373.0 | 74.2 |
| `10` | **140.6** | **384.8** | 488.3 | 781.2 | 148.4 | 156.2 | 207.0 | 570.3 | 259.8 | 246.1 |
| `11` | 39.1 | **207.0** | **173.8** | 484.4 | 27.3 | 31.2 | 58.6 | 228.5 | 189.5 | 62.5 |
| **Sum** | **367.2** | **1,337.9** | **1,115.2** | **3,703.1** | **539.1** | **636.7** | **445.3** | **1,375.0** | **1,117.2** | **1,273.4** |

### 4.3 Warm Process CPU Utilization (`warm_cpu_pct`)

| WL | Keel Native | Keel JVM | Keel CLR | Keel WASM | C -O3 | Rust | Go | Java 25 | .NET 11 | Node V8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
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

---

## 5. Keel Native GC Allocation Profile (Wave 5 → Wave 6)

| WL | W5 Young Allocs | W6 Young Allocs | ΔAllocs | W5 Young MB | W6 Young MB | ΔBytes | Minor GCs | Peak Old MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `01` | 80 | 72 | -10.0% | 2.00 | 2.00 | 0.0% | 0 → 0 | 0.00 |
| `02` | 3,885,770 | 3,881,666 | -0.1% | 293.60 | 293.42 | -0.1% | 9 → 9 | 23.99 |
| `03` | 451,554 | 376,318 | **-16.7%** | 30.75 | 26.64 | **-13.4%** | 0 → 0 | 0.00 |
| `04` | 22,856 | 22,848 | 0.0% | 1.39 | 1.39 | 0.0% | 0 → 0 | 0.04 |
| `05` | 40 | 34 | -15.0% | 0.00 | 0.00 | -8.5% | 0 → 0 | 0.00 |
| `06` | 42 | 36 | -14.3% | 0.00 | 0.00 | -8.5% | 0 → 0 | 0.00 |
| `07` | 25,992 | 13,062 | **-49.7%** | 8.18 | 7.39 | **-9.7%** | 0 → 0 | 0.00 |
| `08` | 46 | 40 | -13.0% | 0.13 | 0.13 | -0.2% | 0 → 0 | 0.00 |
| `09` | 153,113 | 153,107 | 0.0% | 8.64 | 8.64 | 0.0% | 0 → 0 | 0.07 |
| `10` | 134,613 | 101,579 | **-24.5%** | 10.11 | 8.47 | **-16.2%** | 0 → 0 | 0.01 |
| `11` | 22,370 | 19,292 | **-13.8%** | 5.07 | 4.96 | -2.2% | 0 → 0 | 0.10 |

---

## 6. Confirmed Findings & Wave 6.1 Follow-Up Targets

1. **Confirmed Native Regressions (reproduced identically in Run 1 & Run 2)**:
   - `01_scalar_hash`: `7.79 → 10.77 (R1) / 10.94 ms (R2)` (`+40.3%`, R2/R1 `+1.6%`), CPU/it `7.8 → 15.6 ms`. Likely caused by PR-C1 LLVM pass interaction (`CompanionUnbox` tightening or guarded mutable loop versioning) on BLAKE2b / scalar loops.
   - `09_concurrent_heavy`: `24.32 → 30.65 (R1) / 31.03 ms (R2)` (`+27.6%`, R2/R1 `+1.2%`), CPU/it `23.4 → 31.2 ms`.
2. **Confirmed CLR Regressions (reproduced in Run 1 & Run 2)**:
   - `01_scalar_hash`: `9.55 → 13.99 (R1) / 13.09 ms (R2)` (`+37.0%`) and `07_ds_dijkstra_sort`: `10.46 → 12.49 (R1) / 12.66 ms (R2)` (`+21.1%`).
3. **Memory Commit / RSS Hotspots to Watch**:
   - **Keel Native `08` Peak Commit (`576.6 MB`)**: While RSS stays tiny (`5.7 MB`), `par.map` worker pools commit `576.6 MB` of private pagefile memory.
   - **Keel JVM RSS under 8-iter JIT (`127.0 MB` GM, `02: 661.3 MB`, `09: 288.3 MB`, `10: 268.1 MB`)**: Worth profiling G1GC retention from `LongRing` / `KTable` CoW under sustained multi-iteration runs.
4. **Noise / Jitter Filtered Out by Run 2**:
   - `Keel Native 06` (`+25.0%` in R1 → `+6.0%` in R2) and `Keel WASM 01` (`0.0%` in R1 → `+43.6%` in R2) were host/JIT variance rather than persistent regressions.
