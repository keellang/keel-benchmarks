# Keel Wave 6.5 Benchmark Report (`keel 1.4.0 @ cc1a789` · 3-Platform · 19-Workload Suite)

- **Keel Commit**: `cc1a7899aa90c84f8a60c4a5870d7f5557797c6a` (`cc1a789`, Wave 6.5 PRs `#77`–`#86` merged)
- **Benchmark Suite**: `01`–`19` (`--scale full --keel-vm-reps jit --skip-native-image --include-compile-scale`, including Mac arm64 FMA & `RLIMIT_NOFILE` parity fixes)
- **Cross-Platform Parity**: **576 / 576 OK, 0 checksum mismatches** across Windows amd64 (`239/239`), Linux x86_64 (`151/151`), and macOS arm64 (`186/186`)
- **Raw Datasets**:
  - Windows 11 (Ryzen 7 7800X3D, 16T): [`wave6_5_windows_amd64_full.json`](wave6_5_windows_amd64_full.json) · [`compile_scale`](wave6_5_windows_amd64_full_compile_scale.json)
  - Linux x86_64 (Intel i7-12700H, 20T): [`wave6_5_linux_x86_64_full.json`](wave6_5_linux_x86_64_full.json) · [`compile_scale`](wave6_5_linux_x86_64_full_compile_scale.json)
  - macOS arm64 (Apple M4 Pro, 14T): [`wave6_5_darwin_arm64_full.json`](wave6_5_darwin_arm64_full.json) · [`compile_scale`](wave6_5_darwin_arm64_full_compile_scale.json)

---

## 1. Three-Platform Geomean Evolution (`eb52947` Pre-Wave 6.5 → `cc1a789` Wave 6.5)

All ratios are geometric mean warm median wall time relative to **C (`Clang -O3`)**:

| Platform | Backend | `01`–`11` vs C | `01`–`17` vs C | 17-WL Own GM Change |
| :--- | :--- | ---: | ---: | ---: |
| **Windows (7800X3D)** | **Keel Native** | `1.14×` → **`1.11×`** | `1.70×` → **`1.23×`** | **`-29.7%` (`1.42×` faster)** |
| **Windows (7800X3D)** | **Keel CLR** | `1.72×` → **`1.54×`** | `2.49×` → **`1.57×`** | **`-39.0%` (`1.64×` faster)** |
| **Windows (7800X3D)** | **Keel JVM** | `1.83×` → **`1.39×`** | `2.47×` → **`1.91×`** | **`-25.2%` (`1.34×` faster)** |
| **Windows (7800X3D)** | **Keel WASM (V8)** | `6.02×` → **`4.55×`** | `12.10×` → **`7.64×`** | **`-39.0%` (`1.64×` faster)** |
| **Linux (i7-12700H)** | **Keel Native** | `1.27×` → **`1.14×`** | `1.79×` → **`1.27×`** | **`-22.7%` (`1.29×` faster)** |
| **Linux (i7-12700H)** | **Keel JVM** | `1.55×` → **`1.41×`** | `2.15×` → **`1.99×`** | `+1.3%` |
| **macOS (M4 Pro)** | **Keel Native** | `1.01×` → **`0.98×`** | `1.38×` → **`1.14×`** | **`-18.8%` (`1.23×` faster)** |
| **macOS (M4 Pro)** | **Keel JVM** | `0.84×` → **`0.82×`** | `1.18×` → **`1.17×`** | `-3.1%` (`1.03×` faster) |
| **macOS (M4 Pro)** | **Keel WASM (V8)** | `2.83×` → `2.83×` | `5.56×` → **`4.69×`** | **`-17.6%` (`1.21×` faster)** |

---

## 2. Three-Platform Keel Native Breakdown (`eb52947 → cc1a789`, Warm Median ms)

| WL | Benchmark | Windows Old → New (`Spd`, `/C`) | Linux x64 Old → New (`Spd`, `/C`) | macOS arm64 Old → New (`Spd`, `/C`) |
| :---: | :--- | :--- | :--- | :--- |
| `01` | `01_scalar_hash` | 7.36 → **6.64** (`1.11×`, `1.23×`) | 13.16 → **7.05** (`1.87×`, **`0.73×`**) | 10.24 → 10.48 (`0.98×`, `1.05×`) |
| `02` | `02_gc_trees_barriers` | 34.97 → **32.55** (`1.07×`, **`0.31×`**) | 46.25 → 46.36 (`1.00×`, **`0.67×`**) | 26.23 → **25.44** (`1.03×`, **`0.58×`**) |
| `03` | `03_json_ast_utf8` | 14.04 → **13.78** (`1.02×`, `1.60×`) | 13.24 → 13.22 (`1.00×`, `4.23×`) | 13.60 → 13.53 (`1.01×`, `2.16×`) |
| `04` | `04_async_concurrency` | 2.22 → 2.22 (`1.00×`, **`0.97×`**) | 1.73 → 2.32 (`0.74×`, **`0.20×`**) | 4.13 → 4.24 (`0.97×`, **`0.35×`**) |
| `05` | `05_nbody_f64` | 34.53 → **30.24** (`1.14×`, `1.04×`) | 22.11 → 22.30 (`0.99×`, `1.07×`) | 16.29 → 16.49 (`0.99×`, `1.01×`) |
| `06` | `06_fannkuch_redux` | 10.23 → 10.23 (`1.00×`, `1.27×`) | 11.52 → **11.39** (`1.01×`, `1.16×`) | 14.16 → 14.16 (`1.00×`, `1.08×`) |
| `07` | `07_ds_dijkstra_sort` | 5.24 → 5.38 (`0.97×`, `1.44×`) | 6.26 → 6.94 (`0.90×`, `1.61×`) | 9.44 → **8.97** (`1.05×`, `1.48×`) |
| `08` | `08_cpu_parallel_simd` | 1.20 → **1.03** (`1.17×`, `1.02×`) | 1.19 → 1.92 (`0.62×`, `1.98×`) | 1.98 → **1.49** (`1.33×`, **`0.87×`**) |
| `09` | `09_concurrent_heavy` | 16.89 → **14.76** (`1.14×`, `1.65×`) | 14.73 → **13.70** (`1.08×`, **`0.47×`**) | 14.59 → **14.19** (`1.03×`, **`0.82×`**) |
| `10` | `10_io_bound_net_fs` | 166.40 → 175.54 (`0.95×`, `1.24×`) | 39.79 → **35.91** (`1.11×`, `3.10×`) | 50.40 → **47.00** (`1.07×`, `1.51×`) |
| `11` | `11_async_heavy` | 31.13 → **27.31** (`1.14×`, `1.32×`) | 10.81 → **8.54** (`1.27×`, `1.69×`) | 14.45 → **12.66** (`1.14×`, `1.30×`) |
| `12` | `12_gc_lifecycle` | 526.85 → **168.89** (**`3.12×`**, `2.19×`) | 543.35 → **153.24** (**`3.55×`**, `1.54×`) | 279.57 → **87.45** (**`3.20×`**, `4.66×`) |
| `13` | `13_table_churn` | 21.05 → 22.40 (`0.94×`, `1.10×`) | 20.96 → **20.74** (`1.01×`, `2.12×`) | 15.05 → 15.08 (`1.00×`, `1.27×`) |
| `14` | `14_async_pipeline` | 5.70 → **5.21** (`1.09×`, **`0.15×`**) | 4.02 → 4.43 (`0.91×`, **`0.17×`**) | 8.21 → **7.80** (`1.05×`, **`0.26×`**) |
| `15` | `15_loop_matrix` | 15.18 → **3.88** (**`3.91×`**, `2.77×`) | 16.40 → **5.41** (**`3.03×`**, `4.30×`) | 14.88 → **9.13** (**`1.63×`**, `2.28×`) |
| `16` | `16_parallel_skew` | 3.75 → **1.18** (**`3.19×`**, `1.52×`) | 3.01 → **1.71** (**`1.76×`**, `1.72×`) | 7.75 → **3.90** (**`1.99×`**, `1.07×`) |
| `17` | `17_dispatch_cleanup` | 50.13 → **9.65** (**`5.20×`**, `7.32×`) | 38.27 → **9.68** (**`3.95×`**, `3.36×`) | 23.67 → **12.97** (**`1.82×`**, `2.53×`) |
| `18` | `18_http_utf8_stream` | 9.36 → **8.38** (`1.12×`) | 7.57 → 7.89 (`0.96×`) | 10.72 → 10.68 (`1.00×`) |

---

## 3. Windows 4-Backend Highlights (`eb52947 → cc1a789`, Warm Median ms)

| WL | Native (`/C`) | CLR (`/NET 11 JIT`) | JVM (`/Java 25`) | WASM (`/Node V8`) |
| :--- | :--- | :--- | :--- | :--- |
| `11_async_heavy` | 31.1 → **27.3 ms** (`1.14×`) | 62.4 → **47.2 ms** (`1.32×`) | 48.1 → **33.6 ms** (`1.43×`) | 142.8 → **98.7 ms** (`1.45×`) |
| `12_gc_lifecycle` | 526.8 → **168.9 ms** (**`3.12×`**, `2.19×`) | 749.5 → **118.6 ms** (**`6.32×`**, `1.55×`) | 401.0 → **324.8 ms** (`1.23×`) | 707.4 → **531.7 ms** (`1.33×`, **`0.48×`**) |
| `13_table_churn` | 21.0 → 22.4 ms (`1.10×`) | 88.9 → **11.0 ms** (**`8.08×`**, **`0.29×`**) | 48.9 → **35.2 ms** (`1.39×`) | 301.5 → **213.6 ms** (`1.41×`) |
| `15_loop_matrix` | 15.2 → **3.9 ms** (**`3.91×`**, `2.77×`) | 32.5 → **6.4 ms** (**`5.05×`**, `1.38×`) | 19.9 → **18.7 ms** (`1.06×`) | 1909.7 → **65.7 ms** (**`29.05×`**, `3.33×`) |
| `16_parallel_skew` | 3.8 → **1.2 ms** (**`3.19×`**, `1.52×`) | 2.3 → 2.5 ms (`1.19×`) | 3.2 → 3.2 ms (**`0.96×`**) | 55.2 → **41.5 ms** (`1.33×`, **`0.14×`**) |
| `17_dispatch_cleanup` | 50.1 → **9.6 ms** (**`5.20×`**, `7.32×`) | 15.9 → **4.4 ms** (**`3.64×`**, `1.67×`) | 19.2 → **14.6 ms** (`1.32×`) | 302.5 → **223.4 ms** (`1.35×`, `2.76×`) |
| `19_compile_scale` (`1200`) | 4618 → **3029 ms** (`-34.4%`) | 3301 → **2030 ms** (`-38.5%`) | **`BUILD_ERR` → `OK` (`1202 ms`)** | 2190 → **1141 ms** (`-47.9%`) |

---

## 4. Wave 6.5 Compiler & Runtime PRs (`keellang/keel` `#77`–`#86`)

- **#77** (`3b6535c`): Persistent `EPOLLET`/`EV_CLEAR` lazy socket registration in `keel_reactor.c`.
- **#78** (`351ab5d`): Admit mutual-recursion SCCs to LLVM `fastcc` tier (`17_dispatch_cleanup`).
- **#79** (`0889498`): Byte- and constant-pool-bounded helper splitting in `jvm_emit.keel` (`19_compile_scale` 65KB limit fix).
- **#80** (`6c533cb`): Adaptive `par.map` worker chunking + small-`n` item-0 probe in `keel_sched.c` (`16_parallel_skew` & `08`).
- **#81** (`7c8806f`): IR auto-transient copy-append `List.build` → local `MutList` (`11_async_heavy`, Rocq+Iris+VST `verify-proofs` PASS).
- **#82** (`12b406a`): Bounded old-gen large-block recycle pool + leaf-only pretenuring in `keel_gc.c` (`12_gc_lifecycle` GC `-94.5%`).
- **#83** (`460470e`): Unbox `MutList` host params with dirty-bit + MVP `u8x16` SWAR in WASM (`15_loop_matrix` `29×`).
- **#84** (`e8d042e`): Hoist read-only `MutList`/`List` data pointers across natural loops in LLVM (`15_loop_matrix`).
- **#85** (`cc1a789`): Batch consecutive `push_byte` ops into single bounds check + stores in LLVM (`12_gc_lifecycle` `3.1×`–`3.6×`).
- **#86** (`f267558`): CLR unboxed `U8x16`/`I32x4`, loop cloning, flat open-addressed `Table`, 8-byte `ByteBuf` push fusion, and unboxed `defer`/`recover`/indirect calls (`12` `6.3×`, `13` `8.1×`, `15` `5.1×`, `17` `3.6×`).
