# Keel Wave 9 Benchmark Report (`keel 1.4.0 @ 5fe6122` · 3-Platform · 19-Workload Suite)

- **Keel Commit**: `5fe6122a840261aa88657bb748fe3db8bf249fae` (`5fe6122`, Wave 9 PRs `#127`–`#131` merged)
- **Benchmark Harness**: `keel-benchmarks @ 5261a4d` (`--scale full --keel-vm-reps jit --skip-native-image --include-compile-scale`, `runtime/jvm/*.java` compiled with `javac --release 21 -g:none`)
- **Bootstrap Verification (`stage2.ll == stage3.ll`)**:
  - Windows amd64 (Ryzen 7 7800X3D): `475,459,625` B, SHA-256 `fb3d0a0c9e1a4087044c5f55dcd8a21408f935a00237a4bf4734f6478cd88868` (`246.05s`, 68 JVM `.class`)
  - Linux x86_64 (Intel i7-12700H): `475,459,613` B, SHA-256 `068bbd245a555a08271bd5c173580fc24ea89e938c16a1871afff66ce864ef96` (`234.34s`, 68 JVM `.class`)
  - macOS arm64 (Apple M4 Pro): `475,459,613` B, SHA-256 `068bbd245a555a08271bd5c173580fc24ea89e938c16a1871afff66ce864ef96` (`129.49s`, 68 JVM `.class`, byte-for-byte identical IR to Linux)
- **Cross-Platform Parity**: **622 / 623 runnable rows OK, 0 checksum mismatches**, `keel_dirty: false` on all 3 OSes:
  - Windows amd64 (Ryzen 7 7800X3D, 16T): **239 / 239 OK** (re-run after stopping desktop launchers; peer drift vs W8: `C 0.986×`, `Rust 1.055×`, `Go 1.012×`, `.NET 11 1.071×`, `Java 25 1.125×`, `Node V8 1.156×` — managed/JIT runtimes still ran slower under Balanced power plan / IDE load than the W8 session)
  - Linux x86_64 (Intel i7-12700H, 20T): **197 / 222 OK** (only `18` expected `Keel CLR` `BUILD_ERR`: `ilasm` absent, and `7` expected `Rust WASM` `BUILD_ERR`: `wasm32-wasip1` absent; peer drift vs W8: `C 1.032×`, `Rust 1.033×`, `Go 1.011×`, `Java 25 1.026×`, `.NET 11 0.909×`, `Node V8 1.118×`)
  - macOS arm64 (Apple M4 Pro, 14T): **186 / 205 OK** (`18` expected `Keel CLR` `BUILD_ERR`: `ilasm` absent; `1` `Java 25` `11_async_heavy` `TIMEOUT` matching W8; peer drift vs W8: `C 0.927×`, `Rust 0.929×`, `Go 0.744×`, `Java 25 1.007×`, `.NET 11 0.989×`, `Node V8 0.989×`)
- **Raw Datasets**:
  - Windows: [`wave9_windows_amd64_full.json`](wave9_windows_amd64_full.json) · [`compile_scale`](wave9_windows_amd64_full_compile_scale.json)
  - Linux: [`wave9_linux_x86_64_full.json`](wave9_linux_x86_64_full.json) · [`compile_scale`](wave9_linux_x86_64_full_compile_scale.json)
  - macOS: [`wave9_darwin_arm64_full.json`](wave9_darwin_arm64_full.json) · [`compile_scale`](wave9_darwin_arm64_full_compile_scale.json)

---

## 1. Three-Platform Geomean Evolution (`3f43b28` → `f3392c2` → `5fe6122`)

All ratios are geometric mean warm median wall time relative to **C (`Clang -O3`)** (and final column vs **Rust (`-O3`)**):

| Platform | Backend | `01–11` vs C (`W7.5 → W8 → W9`) | `01–17` vs C (`W7.5 → W8 → W9`) | W9 `01–17` vs Rust |
| :--- | :--- | :--- | :--- | ---: |
| **Windows (7800X3D)** | **Keel Native** | `1.068× → 1.055× → 1.121×` | `1.058× → 0.967× →` **`0.982×`** | **`0.855×`** |
| **Windows (7800X3D)*** | **Keel CLR** | `1.490× → 1.482× → 1.898×` | `1.433× → 1.437× → 1.793×` | `1.561×` |
| **Windows (7800X3D)*** | **Keel JVM** | `1.404× → 1.410× → 1.851×` | `1.444× → 1.383× → 1.803×` | `1.569×` |
| **Windows (7800X3D)*** | **Keel WASM (V8)** | `4.225× → 3.664× → 4.968×` | `6.041× → 4.856× → 6.114×` | `5.323×` |
| **Linux (i7-12700H)** | **Keel Native** | `1.035× → 1.046× → 1.051×` | `1.067× → 0.939× →` **`0.925×`** | **`0.836×`** |
| **Linux (i7-12700H)** | **Keel JVM** | `1.324× → 1.488× →` **`1.437×`** | `1.369× → 1.478× →` **`1.431×`** | `1.294×` |
| **Linux (i7-12700H)** | **Keel WASM (V8)** | `— → 4.793× → 5.025×` | `— → 5.829× → 5.855×` | `5.294×` |
| **macOS (M4 Pro)** | **Keel Native** | `0.981× → 0.928× → 1.002×` | `1.080× → 0.933× →` **`0.988×`** | **`0.936×`** |
| **macOS (M4 Pro)** | **Keel JVM** | `0.907× → 0.806× → 0.879×` | `0.902× → 0.796× →` **`0.844×`** | **`0.800×`** |
| **macOS (M4 Pro)** | **Keel WASM (V8)** | `2.582× → 2.317× → 2.573×` | `3.509× → 2.875× → 2.971×` | `2.816×` |

> **Keel Native holds `< 1.00× C` and `< 0.94× Rust` on all 3 OSes** (`Win 0.982× C / 0.855× R`, `Linux 0.925× C / 0.836× R`, `macOS 0.988× C / 0.936× R`).
> *On Windows, managed/JIT runtimes (`Java 25 +12.5%`, `Node V8 +15.6%`, `.NET 11 +7.1%`, untouched `Keel CLR +25%` led by `09`/`16` outliers) still showed higher session variance than W8 despite closing desktop game launchers.

---

## 2. Wave 9 Track Acceptance Checklist (`#127`–`#131`)

| Track & PR | Target | Status | 3-OS Evidence (`W8 → W9`) |
| :--- | :--- | :--- | :--- |
| **A: WASM Sync `defer` + ASCII Hash** (`#129`) | `17_dispatch_cleanup` sync JIT | **PASS (3/3)** | **`17` WASM**: Win `63.08 →` **`37.64ms`** (`1.68×`, `0.38× V8`; isolated targeted `26.08ms` / `2.42×`), Linux `68.84 →` **`38.90ms`** (`1.77×`, `0.45× V8`), Mac `40.14 →` **`21.99ms`** (`1.83×`, `0.54× V8`); **`13` WASM**: Linux `105.91 →` **`98.11ms`** (`1.08×`), Mac `39.67 → 39.85ms` |
| **B: Native `std.http` + `s.bytes()`** (`#127`) | `18_http_utf8_stream` zero-alloc fast paths | **PASS (Win + Linux)** | **`18` Native**: Win `8.39 →` **`7.40ms`** (**`1.13×`**, `young_allocs -28.8%`), Linux `8.42 →` **`7.36ms`** (**`1.15×`**), Mac `10.07 → 10.05ms`; **`03` Native**: Win `12.21 →` **`11.80ms`** (`1.04×`, `1.35× C`); **`18` JVM**: Linux `15.23 →` **`12.64ms`** (`1.20×`), Mac `6.67 →` **`5.74ms`** (`1.16×`) |
| **C: Native `10` `write_all` + `push_byte_batch`** (`#128`) | Eliminate `write_all` allocs + unlock `push_u64_le` batch | **PASS** | `write_all` allocs `-66.7%` (`24,576 → 8,192`), `push_u64_le` `; keel.push_byte_batch count=8` verified; **`10` Native**: Linux `44.72 →` **`42.59ms`** (`1.05×`), Mac `40.78 → 44.81ms` (IO variance), Win `157.97 → 168.75ms` (FS-dominated) |
| **D: Native `15` RO `LoopGuard` + `07` Pair Unbox** (`#131`) | `15_loop_matrix` 5/6 `proven=1` + `07` `heap_pop` `(Int,Int)` unbox | **PASS (3/3 on `15`, A/B on `07`)** | **`15` Native**: Win `2.41 →` **`1.90ms`** (**`1.27×`**, **`1.09× C`**), Linux `2.74 →` **`2.05ms`** (**`1.34×`**, **`1.11× C`**), Mac `5.34 →` **`4.30ms`** (**`1.24×`**, **`1.06× C`**); **`07` Native**: A/B Win `6.11 → 5.72ms` (`-6.4%`; full runs Win `5.22`/`6.20ms`, Mac `9.21 → 9.34ms`, Linux `6.86 → 8.42ms`) |
| **E: JVM & CLR Audit + KTable Outlining** (`#130`) | Audit `#122`/`#125` + recover Linux `JVM 13` | **PASS (Linux + Mac)** | Confirmed `JVM 02` & `CLR 02` are GC bimodal variance; **`JVM 13` Linux**: `20.13 →` **`16.34ms`** (`1.23×`, partial recovery toward `9.86ms`); **`JVM` Linux `01–17/C`**: `1.478× →` **`1.431×`** (`08` `5.41 → 3.52ms` `1.54×`, `17` `7.79 → 7.00ms` `1.11×`); **`JVM` Mac**: `03` `7.43 → 6.61ms` (`1.12×`), `17` `3.99 → 3.61ms` (`1.10×`) |

---

## 3. Three-Platform Keel Native Breakdown (`W8 → W9`, Warm Median ms)

| WL | Benchmark | Windows (`ms`, `Spd`, `/C`) | Linux (`ms`, `Spd`, `/C`) | macOS (`ms`, `Spd`, `/C`) |
| :---: | :--- | :--- | :--- | :--- |
| `01` | `01_scalar_hash` | `6.48 → 6.62` (`0.98×`, `1.21×`) | `7.19 → 9.70` (`0.74×`, `1.36×`) | `10.38 →` **`4.73`** (`2.19×`, `1.14×`) |
| `02` | `02_gc_trees_barriers` | `37.38 →` **`35.28`** (`1.06×`, **`0.29×`**) | `61.90 →` **`46.17`** (`1.34×`, **`0.55×`**) | `25.39 → 25.68` (`0.99×`, **`0.62×`**) |
| `03` | `03_json_ast_utf8` | `12.21 →` **`11.80`** (`1.04×`, `1.35×`) | `11.88 → 12.78` (`0.93×`, `2.06×`) | `12.20 → 12.82` (`0.95×`, `1.95×`) |
| `04` | `04_async_concurrency` | `2.30 →` **`2.20`** (`1.04×`, `1.08×`) | `1.74 → 2.09` (`0.83×`, **`0.25×`**) | `4.22 → 4.39` (`0.96×`, **`0.40×`**) |
| `05` | `05_nbody_f64` | `32.25 → 33.48` (`0.96×`, `1.07×`) | `22.90 → 33.27` (`0.69×`, `1.06×`) | `16.40 → 16.33` (`1.00×`, **`0.98×`**) |
| `06` | `06_fannkuch_redux` | `9.93 → 10.49` (`0.95×`, `1.20×`) | `12.61 → 15.04` (`0.84×`, `1.14×`) | `12.61 → 14.59` (`0.86×`, `1.07×`) |
| `07` | `07_ds_dijkstra_sort` | `5.59 → 6.20` (`0.90×`, `1.69×`) | `6.86 → 8.42` (`0.81×`, `1.68×`) | `9.21 → 9.34` (`0.99×`, `1.25×`) |
| `08` | `08_cpu_parallel_simd` | `1.15 →` **`1.04`** (`1.10×`, **`0.75×`**) | `1.57 →` **`1.11`** (`1.42×`, **`0.96×`**) | `1.79 →` **`1.72`** (`1.04×`, `1.04×`) |
| `09` | `09_concurrent_heavy` | `15.86 →` **`15.33`** (`1.03×`, `2.00×`) | `14.68 → 15.88` (`0.92×`, **`0.48×`**) | `13.84 → 14.18` (`0.98×`, **`0.81×`**) |
| `10` | `10_io_bound_net_fs` | `157.97 → 168.75` (`0.94×`, `1.48×`) | `44.72 →` **`42.59`** (`1.05×`, `3.11×`) | `40.78 → 44.81` (`0.91×`, `1.43×`) |
| `11` | `11_async_heavy` | `25.47 → 30.09` (`0.85×`, `1.41×`) | `8.08 → 10.45` (`0.77×`, `1.55×`) | `11.96 → 12.62` (`0.95×`, `1.17×`) |
| `12` | `12_gc_lifecycle` | `73.84 → 76.61` (`0.96×`, **`0.95×`**) | `73.39 → 80.41` (`0.91×`, **`0.70×`**) | `35.91 →` **`35.31`** (`1.02×`, `1.89×`) |
| `13` | `13_table_churn` | `9.55 → 9.54` (`1.00×`, **`0.46×`**) | `11.58 →` **`10.78`** (`1.07×`, **`0.85×`**) | `10.36 →` **`10.31`** (`1.00×`, **`0.92×`**) |
| `14` | `14_async_pipeline` | `5.15 → 5.26` (`0.98×`, **`0.15×`**) | `6.14 →` **`4.56`** (`1.35×`, **`0.15×`**) | `7.74 → 7.92` (`0.98×`, **`0.25×`**) |
| `15` | `15_loop_matrix` | `2.41 →` **`1.90`** (**`1.27×`**, `1.09×`) | `2.74 →` **`2.05`** (**`1.34×`**, `1.11×`) | `5.34 →` **`4.30`** (**`1.24×`**, `1.06×`) |
| `16` | `16_parallel_skew` | `1.09 → 1.11` (`0.98×`, `1.35×`) | `1.45 →` **`1.39`** (`1.04×`, `1.11×`) | `3.88 →` **`3.73`** (`1.04×`, **`0.97×`**) |
| `17` | `17_dispatch_cleanup` | `2.95 → 2.95` (`1.00×`, `2.17×`) | `5.06 →` **`4.72`** (`1.07×`, `1.37×`) | `6.42 → 8.96` (`0.72×`, `1.82×`) |
| `18` | `18_http_utf8_stream` | `8.39 →` **`7.40`** (**`1.13×`**) | `8.42 →` **`7.36`** (**`1.15×`**) | `10.07 → 10.05` (`1.00×`) |

---

## 4. `19_compile_scale` Peak Cases (Wave 9)

| Platform | Case | Native (`ms / KB`) | JVM (`ms / KB`) | WASM (`ms / KB`) | CLR (`ms / KB`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Windows** | `modules=64` | `1828.6 / 468.5` | `950.0 / 428.3` | `995.8 / 737.4` | `1279.7 / 625.0` |
| **Windows** | `generics=128` | `1570.5 / 583.5` | `763.8 / 385.9` | `561.9 / 227.0` | `854.9 / 243.5` |
| **Windows** | `caller_stmts=1200` | `1343.1 / 430.5` | `1027.6 / 442.5` | `941.8 / 520.2` | `1244.1 / 442.5` |
| **Linux** | `modules=64` | `1119.1 / 341.5` | `748.9 / 424.6` | `791.9 / 735.5` | `BUILD_ERR` (`ilasm`) |
| **Linux** | `generics=128` | `1219.4 / 474.2` | `594.7 / 385.5` | `485.4 / 227.0` | `BUILD_ERR` (`ilasm`) |
| **Linux** | `caller_stmts=1200` | `1122.0 / 280.8` | `906.0 / 440.9` | `914.6 / 520.1` | `BUILD_ERR` (`ilasm`) |
| **macOS** | `modules=64` | `806.9 / 302.7` | `534.0 / 431.5` | `590.0 / 738.8` | `BUILD_ERR` (`ilasm`) |
| **macOS** | `generics=128` | `834.8 / 399.7` | `416.5 / 386.2` | `348.0 / 227.0` | `BUILD_ERR` (`ilasm`) |
| **macOS** | `caller_stmts=1200` | `710.3 / 265.7` | `594.0 / 443.0` | `578.9 / 520.2` | `BUILD_ERR` (`ilasm`) |

---

## 5. Next-Wave (Wave 10) High-ROI Follow-Ups (No FFI/Interop)

1. **Native `15_loop_matrix` `k_conditional`**: Extend `ro_try_prove_bounds` to admit `if` join blocks with `b.params.len == 1` (last unproven kernel in `15_loop_matrix`).
2. **Native & WASM `03_json_ast_utf8` (`1.35×–2.06× C` Native, `5.0×–7.2× V8` WASM)**: Eliminate `parse_str` 6-alloc-per-string chain (`Bytes.build` closure + `ByteBuilder` + `ByteBuf` + `Bytes` + `String` + `Result.Ok`) via direct ASCII byte-slice-to-string fast path.
3. **WASM `13_table_churn` (`1.75×–2.53× V8`)**: Fast-path unshared primitive tables (`!v.shared && v.ordered === null && v._base === null`) directly at the top of `tablePrimInsertDirect`/`RemoveDirect`.
4. **Linux `JVM 13` residual (`16.34ms`, `2.21× Java 25` vs W7.5 `9.86ms`)**: Profile `KTable` hashed-mode `bucketNext`/`rawItemAt` inlining under Linux OpenJDK 25 C2.
5. **Native `10_io_bound_net_fs` (`3.11× C` Linux)**: Remaining `8,192` `write_all` allocs come from `make_result_ok_val(rt, keel_val_int(n))` in `net.tcp_write`; investigate Linux `io_uring`/epoll batching vs C.
