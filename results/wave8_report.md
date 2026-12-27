# Keel Wave 8 Benchmark Report (`keel 1.4.0 @ f3392c2` · 3-Platform · 19-Workload Suite)

- **Keel Commit**: `f3392c28de2852409998ca23aabe1989ad86f0ca` (`f3392c2`, Wave 8 PRs `#122`–`#126` merged)
- **Benchmark Harness**: `keel-benchmarks @ 5261a4d` (`--scale full --keel-vm-reps jit --skip-native-image --include-compile-scale`, `runtime/jvm/*.java` compiled with `javac --release 21 -g:none`)
- **Bootstrap Verification (`stage2.ll == stage3.ll`)**:
  - Windows amd64 (Ryzen 7 7800X3D): `472037573` B, SHA-256 `124e9b18ac5578d6d0558b1dada73fe76b5541857dd92cb32cd3e697b35a6369` (`246.62s`, 68 JVM `.class`)
  - Linux x86_64 (Intel i7-12700H): `472037561` B, SHA-256 `b50dd60ecf63b6e61606e4a646c2e6ba1d3f771f484d4ce050f74e83f8774050` (`240.75s`, 68 JVM `.class`, post-reboot thermals `51–54°C`)
  - macOS arm64 (Apple M4 Pro): `472037561` B, SHA-256 `b50dd60ecf63b6e61606e4a646c2e6ba1d3f771f484d4ce050f74e83f8774050` (`129.08s`, 68 JVM `.class`, byte-for-byte identical IR to Linux)
- **Cross-Platform Parity**: **622 / 623 runnable rows OK, 0 checksum mismatches**, `keel_dirty: false` on all 3 OSes:
  - Windows amd64 (Ryzen 7 7800X3D, 16T): **239 / 239 OK** (clean idle; peer drift vs W7.5: `C 1.033×`, `Rust 1.034×`, `Node V8 1.035×`, `Java 25 1.060×`, `.NET 11 1.059×`)
  - Linux x86_64 (Intel i7-12700H, 20T): **197 / 204 OK** (after XPS toolchain repair: `node v26.15.1`, `ghc 9.14.2`, `opam ocamlopt 5.5.2` all active; only `7` expected `Rust WASM` `BUILD_ERR`: `wasm32-wasip1` absent; peer drift vs W7.5: `C 1.121×`, `Rust 1.155×`, `Java 25 1.130×`)
  - macOS arm64 (Apple M4 Pro, 14T): **186 / 205 OK** (`18` expected `Keel CLR` `BUILD_ERR`: `ilasm` absent; `1` `Java 25` `11_async_heavy` `TIMEOUT` matching W6.5; peer drift vs W7.5: `C 1.027×`, `Go 0.997×`, `.NET 11 0.996×`, `Java 25 0.970×`, `Node V8 1.048×`)
- **Raw Datasets**:
  - Windows: [`wave8_windows_amd64_full.json`](wave8_windows_amd64_full.json) · [`compile_scale`](wave8_windows_amd64_full_compile_scale.json)
  - Linux: [`wave8_linux_x86_64_full.json`](wave8_linux_x86_64_full.json) · [`compile_scale`](wave8_linux_x86_64_full_compile_scale.json)
  - macOS: [`wave8_darwin_arm64_full.json`](wave8_darwin_arm64_full.json) · [`compile_scale`](wave8_darwin_arm64_full_compile_scale.json)

---

## 1. Three-Platform Geomean Evolution (`cc1a789` → `3f43b28` → `f3392c2`)

All ratios are geometric mean warm median wall time relative to **C (`Clang -O3`)** (and final column vs **Rust (`-O3`)**):

| Platform | Backend | `01–11` vs C (`6.5 → 7.5 → 8`) | `01–17` vs C (`6.5 → 7.5 → 8`) | W8 `01–17` vs Rust |
| :--- | :--- | :--- | :--- | ---: |
| **Windows (7800X3D)** | **Keel Native** | `1.108× → 1.068× → 1.055×` | `1.231× → 1.058× →` **`0.967×`** | **`0.900×`** |
| **Windows (7800X3D)** | **Keel CLR** | `1.535× → 1.490× → 1.482×` | `1.567× → 1.433× → 1.437×` | `1.338×` |
| **Windows (7800X3D)** | **Keel JVM** | `1.387× → 1.404× → 1.410×` | `1.906× → 1.444× →` **`1.383×`** | `1.288×` |
| **Windows (7800X3D)** | **Keel WASM (V8)** | `4.547× → 4.225× →` **`3.664×`** | `7.636× → 6.041× →` **`4.856×`** | `4.522×` |
| **Linux (i7-12700H)** | **Keel Native** | `1.137× → 1.035× → 1.046×` | `1.267× → 1.067× →` **`0.939×`** | **`0.850×`** |
| **Linux (i7-12700H)** | **Keel JVM** | `1.410× → 1.324× → 1.488×` | `1.992× → 1.369× → 1.478×` | `1.338×` |
| **Linux (i7-12700H)** | **Keel WASM (V8)** | `— → — →` **`4.793×`** | `— → — →` **`5.829×`** | `5.276×` |
| **macOS (M4 Pro)** | **Keel Native** | `1.006× → 0.981× →` **`0.928×`** | `1.147× → 1.080× →` **`0.933×`** | **`0.886×`** |
| **macOS (M4 Pro)** | **Keel JVM** | `0.862× → 0.907× →` **`0.806×`** | `1.184× → 0.902× →` **`0.796×`** | **`0.756×`** |
| **macOS (M4 Pro)** | **Keel WASM (V8)** | `2.937× → 2.582× →` **`2.317×`** | `4.656× → 3.509× →` **`2.875×`** | `2.732×` |

---

## 2. Wave 8 Acceptance Checklist

| Criterion | Status | 3-OS Evidence (`W6.5 → W7.5 → W8`) |
| :--- | :--- | :--- |
| **Keel Native `< 1.00× C` on all 3 OSes** | **PASS (3/3)** | Win **`0.967×`** (`0.900× R`), Linux **`0.939×`** (`0.850× R`), Mac **`0.933×`** (`0.886× R`) |
| **Native `12_gc_lifecycle` (#123)** | **PASS (`2.2×–2.6×`)** | Win `168.89 → 162.00 →` **`73.84ms`** (`0.98× C`, `2.19×` raw / `2.21×` rel); Linux `153.24 → 165.06 →` **`73.39ms`** (`0.64× C`, `0.74× R`, `2.25×` raw / `2.46×` rel); Mac `87.45 → 92.26 →` **`35.91ms`** (`1.90× C`, `0.75× R`, **`2.57×`** raw) |
| **Native `13_table_churn` (#124)** | **PASS (`1.4×–2.6×`)** | Win `22.40 → 19.78 →` **`9.55ms`** (`0.45× C`, `2.07×` raw / `2.24×` rel); Linux `20.74 → 19.57 →` **`11.58ms`** (`0.78× C`, `1.69×` raw / `2.59×` rel); Mac `15.08 → 14.02 →` **`10.36ms`** (`0.90× C`, `1.35×` raw) |
| **JVM `03_json_ast_utf8` (#122) recovery** | **PASS (3/3)** | Win `9.31 → 15.17 →` **`7.33ms`** (`0.89× C`, `1.65× Java 25`, **`2.07×`** vs W7.5); Linux `9.24 → 14.69 →` **`8.72ms`** (`2.13× Java 25`, `2.45× C`, **`1.68×`** raw); Mac `6.97 → 20.18 →` **`7.43ms`** (`1.04× C`, `1.92× Java 25`, **`2.72×`** raw) |
| **WASM `13_table_churn` (#126) `~4×`** | **PASS (`3.7×–4.0×`)** | Win `213.57 → 236.97 →` **`64.73ms`** (`3.66×` raw, **`4.00×`** vs Node V8 `7.34× → 1.84×`, **`3.96×`** vs C); Mac `150.92 → 148.36 →` **`39.67ms`** (**`3.74×`** raw, **`3.72×`** vs Node V8 `6.43× → 1.73×`); Linux baseline **`105.91ms`** (`2.37× Node V8`) |
| **WASM bonus wins (#126)** | **PASS** | `02_gc_trees`: Win **`1.82×`**, Mac **`1.91×`** (`37.22ms`, `0.85× C`, `0.41× V8`), Linux `79.40ms` (`0.51× V8`, `0.95× C`); `17_dispatch_cleanup`: Win **`1.89×`** (`0.81× V8`), Mac **`1.78×`** (`0.97× V8`), Linux `68.84ms` (`0.92× V8`) |
| **CLR Async/IO (#125)** | **PASS (Win)** | `11_async_heavy`: `47.93 →` **`37.75ms`** (`1.27×`); `10_io_bound_net_fs`: `181.88 →` **`168.01ms`** (`1.08×`); `01–17` GM steady at `1.437× C` |

---

## 3. Three-Platform Keel Native Breakdown (`W7.5 → W8`, Warm Median ms)

| WL | Benchmark | Windows (`ms`, `Spd`, `/C`) | Linux (`ms`, `Spd`, `/C`) | macOS (`ms`, `Spd`, `/C`) |
| :---: | :--- | :--- | :--- | :--- |
| `01` | `01_scalar_hash` | `6.46 → 6.48` (`1.00×`, `1.20×`) | `7.12 → 7.19` (`0.99×`, `1.18×`) | `10.25 → 10.38` (`0.99×`, `1.08×`) |
| `02` | `02_gc_trees_barriers` | `31.69 → 37.38` (`0.85×`, **`0.32×`**) | `48.01 → 61.90` (`0.78×`, **`0.74×`**) | `25.64 → 25.39` (`1.01×`, **`0.58×`**) |
| `03` | `03_json_ast_utf8` | `13.88 →` **`12.21`** (`1.14×`, `1.48×`) | `12.17 →` **`11.88`** (`1.02×`, `3.34×`) | `13.69 →` **`12.20`** (`1.12×`, `1.70×`) |
| `04` | `04_async_concurrency` | `2.11 → 2.30` (`0.92×`, **`0.82×`**) | `2.79 →` **`1.74`** (`1.60×`, **`0.22×`**) | `4.17 → 4.22` (`0.99×`, **`0.31×`**) |
| `05` | `05_nbody_f64` | `29.83 → 32.25` (`0.92×`, `1.20×`) | `24.04 →` **`22.90`** (`1.05×`, `1.08×`) | `16.55 → 16.40` (`1.01×`, `1.01×`) |
| `06` | `06_fannkuch_redux` | `10.06 →` **`9.93`** (`1.01×`, `1.01×`) | `11.90 → 12.61` (`0.94×`, `1.15×`) | `14.51 →` **`12.61`** (`1.15×`, **`0.92×`**) |
| `07` | `07_ds_dijkstra_sort` | `5.52 → 5.59` (`0.99×`, `1.53×`) | `6.93 →` **`6.86`** (`1.01×`, `1.57×`) | `9.22 → 9.21` (`1.00×`, `1.32×`) |
| `08` | `08_cpu_parallel_simd` | `1.08 → 1.15` (`0.94×`, **`0.82×`**) | `1.21 → 1.57` (`0.77×`, **`0.60×`**) | `1.74 → 1.79` (`0.97×`, `1.06×`) |
| `09` | `09_concurrent_heavy` | `14.88 → 15.86` (`0.94×`, `1.80×`) | `13.49 → 14.68` (`0.92×`, **`0.38×`**) | `13.47 → 13.84` (`0.97×`, **`0.78×`**) |
| `10` | `10_io_bound_net_fs` | `157.92 → 157.97` (`1.00×`, `1.09×`) | `36.27 → 44.72` (`0.81×`, `3.89×`) | `47.07 →` **`40.78`** (`1.15×`, `1.35×`) |
| `11` | `11_async_heavy` | `24.87 → 25.47` (`0.98×`, `1.29×`) | `7.93 → 8.08` (`0.98×`, `1.46×`) | `11.59 → 11.96` (`0.97×`, **`0.97×`**) |
| `12` | `12_gc_lifecycle` | `162.00 →` **`73.84`** (**`2.19×`**, **`0.98×`**) | `165.06 →` **`73.39`** (**`2.25×`**, **`0.64×`**) | `92.26 →` **`35.91`** (**`2.57×`**, `1.90×`) |
| `13` | `13_table_churn` | `19.78 →` **`9.55`** (**`2.07×`**, **`0.45×`**) | `19.57 →` **`11.58`** (**`1.69×`**, **`0.78×`**) | `14.02 →` **`10.36`** (**`1.35×`**, **`0.90×`**) |
| `14` | `14_async_pipeline` | `4.95 → 5.15` (`0.96×`, **`0.15×`**) | `3.81 → 6.14` (`0.62×`, **`0.17×`**) | `7.95 →` **`7.74`** (`1.03×`, **`0.25×`**) |
| `15` | `15_loop_matrix` | `2.15 → 2.41` (`0.89×`, `1.63×`) | `2.34 → 2.74` (`0.85×`, `1.34×`) | `5.61 →` **`5.34`** (`1.05×`, `1.37×`) |
| `16` | `16_parallel_skew` | `1.07 → 1.09` (`0.98×`, `1.31×`) | `1.57 →` **`1.45`** (`1.08×`, `1.23×`) | `4.62 →` **`3.88`** (`1.19×`, **`0.98×`**) |
| `17` | `17_dispatch_cleanup` | `2.91 → 2.95` (`0.98×`, `2.30×`) | `4.18 → 5.06` (`0.83×`, `1.48×`) | `8.07 →` **`6.42`** (**`1.26×`**, `1.23×`) |
| `18` | `18_http_utf8_stream` | `9.52 →` **`8.39`** (`1.14×`) | `8.01 → 8.42` (`0.95×`) | `10.53 →` **`10.07`** (`1.05×`) |

---

## 4. `19_compile_scale` Peak Cases (Wave 8)

| Platform | Case | Native (`ms / KB`) | JVM (`ms / KB`) | WASM (`ms / KB`) | CLR (`ms / KB`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Windows** | `modules=64` | `1680.2 / 467.5` | `794.4 / 427.4` | `838.0 / 736.9` | `1137.8 / 624.5` |
| **Windows** | `generics=128` | `1295.6 / 582.5` | `652.5 / 384.9` | `496.5 / 226.6` | `787.9 / 243.0` |
| **Windows** | `caller_stmts=1200` | `1176.1 / 429.0` | `965.6 / 441.7` | `847.7 / 519.7` | `1150.9 / 442.0` |
| **Linux** | `modules=64` | `1083.6 / 340.1` | `758.5 / 423.7` | `822.4 / 735.0` | `BUILD_ERR` (`ilasm`) |
| **Linux** | `generics=128` | `1215.0 / 472.9` | `587.2 / 384.4` | `452.4 / 226.5` | `BUILD_ERR` (`ilasm`) |
| **Linux** | `caller_stmts=1200` | `995.1 / 279.5` | `832.6 / 440.1` | `803.8 / 519.7` | `BUILD_ERR` (`ilasm`) |
| **macOS** | `modules=64` | `783.8 / 302.3` | `510.0 / 430.6` | `580.6 / 738.3` | `BUILD_ERR` (`ilasm`) |
| **macOS** | `generics=128` | `830.7 / 399.4` | `428.5 / 385.2` | `342.0 / 226.6` | `BUILD_ERR` (`ilasm`) |
| **macOS** | `caller_stmts=1200` | `686.0 / 265.4` | `594.0 / 442.2` | `576.2 / 519.7` | `BUILD_ERR` (`ilasm`) |

---

## 5. High-ROI Wave 8.5 / Wave 9 Tuning Roadmap (No FFI/Interop)

1. **WASM Sync `defer`/`recover` JIT** (`runtime/wasm_host/jit_compiler.mjs:274-281`): `Defer_push`/`Defer_run` unconditionally set `maySuspend = true`, forcing `17_dispatch_cleanup` (`63.1ms` Win / `68.8ms` Linux / `40.1ms` Mac) onto the async generator VM. Allow sync JIT when the deferred callback is `!canSuspend`.
2. **WASM `03_json_ast_utf8` (`7.04×–26.15× C`, `5.45×–8.07× V8`) & `13_table_churn` residual (`1.73×–2.37× V8`)**: reduce host string/variant alloc churn on `03`; bypass CoW overlay indirection on unshared tables in `13`.
3. **Native `03_json_ast_utf8` (`1.48× Win / 3.34× Linux / 1.70× Mac` vs C; `2.61×–4.94×` vs Rust)**: `360.6K` young allocs (`parse_value 31%`, `write_json 16%`, `parse_str 10%` / `120K` allocs) — fast ASCII string build / slice reuse.
4. **Native `10_io_bound_net_fs` (`1.09× Win / 3.89× Linux / 1.35× Mac` vs C)**: `std.net.TcpStream.write_all` (`29.8%`, `24,576` allocs for `8,192` calls) + `push_u64_le` (`8.8%`) — eliminate per-`write_all` heap allocations.
5. **Native `15_loop_matrix` (`1.34×–1.63× C`)**: extend `LoopGuard` in `compiler/llvm/llvm_loop_opt.keel` beyond single-block forward `i + 1` loops to cover decrement (`k_reverse`), in-loop branch (`k_conditional`), stride-2/offset, and affine 2D (`k_flat2d`).
6. **Native `07_ds_dijkstra_sort` (`1.32×–1.57× C`)**: `heap_pop` allocates `12,926` objects for `12,926` calls (boxed `Option[(Int,Int)]`) — unbox multi-word/`Option` returns in `llvm_unbox` + optimize `run_mergesort` (`39%`).
7. **Native `17_dispatch_cleanup` (`1.23×–2.30× C`) & `18_http_utf8_stream`**: `even_f`/`odd_f` capture-flattening / small mutual SCC inlining; zero-alloc no-op fast paths in `std.http` (`ascii_lower` / `percent_decode` / `bytes_slice`).
8. **CLR `02`/`04`/`11`/`14` (`1.437× C` Win)**: investigate `CLR 02` (`41.82 → 65.86ms`), `CLR 04` (`4.47 → 5.34ms`), and narrow `CLR 14` (`2.95× .NET 11`) / `11` (`1.92× C`).
9. **JVM `01`/`02`/`13`/`17` (`1.383× C` Win, `1.478× C` Linux, `0.796× C` Mac)**: check `JVM 02` (`22.20 → 29.23ms` Win / `1.63× Java 25` Linux), Linux `JVM 13` (`9.86 → 20.13ms`, `2.52× Java 25` vs Win `8.46ms` / Mac `6.73ms`), plus `JVM 17` (`1.97×–3.42× Java 25`) & `08` (`1.58×–2.47× Java 25`).

---

## 6. XPS Host Tooling Repairs Completed

- **Node**: Restored `~/.local/node/bin/node` (was corrupt 7 B `node =\n` from Dec 20 16:48) to official Linux x64 **`v26.15.1`** (`npm 11.21.3`), preserving `@jackwener/opencli 2.0.3`.
- **OCaml (`opam`)**: Reinstalled `ocaml-compiler 5.5.2` via `opam reinstall -y -j 8 ocaml-compiler`, replacing corrupt 11 B `ocamlopt.opt` (`ocamlopt =\n`) with clean ELF PIE `5.5.2`.
- **Haskell (`ghcup`)**: Set default `ghcup set ghc 9.14.2` to restore `~/.ghcup/bin/ghc -> ../ghc/9.14.2/bin/ghc-9.14.2`.
