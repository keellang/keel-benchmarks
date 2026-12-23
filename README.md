# keel-benchmarks

Cross-language 11-benchmark × 3-OS performance suite for [Keel](https://github.com/keellang/keel), comparing Keel Native, WASM, JVM, and CLR against C (native host OS facilities, zero `libuv`), Rust, Go, Java / GraalVM Native Image, C# (.NET JIT & NativeAOT), Node.js, OCaml, and Haskell across Windows x64, macOS arm64, and Linux x86_64.

## Workloads

- `01`–`07`: Scalar hash (BLAKE2b), GC trees & write barriers (C and Rust report both per-node heap and manual bump-arena rows), JSON AST + strict UTF-8 byte validation + 10k `Bounce` closure trampoline, async channels/cancel, N-Body F64, Fannkuch-Redux, Sieve + MergeSort + Dijkstra
- `08_cpu_parallel_simd`: CPU-bound multi-core `par.map` + 128-bit `I64x2`/`F64x2` hardware SIMD kernel (`SSE2`/`NEON`, `.NET Vector128`, Java Vector API, Node WASM `v128` + `worker_threads`, OCaml/GHC C SIMD stubs) scaled across logical CPU cores
- `09_concurrent_heavy`: Contended MPMC channel + `Mutex` + `Atomic` queue + barrier waves
- `10_io_bound_net_fs`: Loopback TCP echo burst + two-phase multi-file batch FS write/read
- `11_async_heavy`: High-concurrency reactor multiplexing (concurrent non-blocking TCP + monotonic timers + concurrent channel fan-in across all targets)

## Reports

- Markdown report: [`results/REPORT.md`](results/REPORT.md)
- Interactive HTML dashboard: [`results/dashboard.html`](results/dashboard.html)
- Wave 4 4-target dashboard (workloads `01`–`11` incl. JVM/CLR/WASM `10`/`11`, measured on `keel 1.2.0` / `keellang/keel@400cb6c`): [`results/wave4_full_benchmark_report.html`](results/wave4_full_benchmark_report.html) · [`results/wave4_full_all_langs.json`](results/wave4_full_all_langs.json)
- Raw JSON datasets: `results/{windows_amd64,darwin_arm64,linux_x86_64}_full.json`

## Running Locally

```sh
python3 run_bench.py --keel-repo /path/to/keel-lang --scale full
python3 generate_report.py
python3 generate_wave4_report.py --wave4 results/wave4_full_all_langs.json --out results/wave4_full_benchmark_report.html
```

Pass `--scale smoke` for a quick run or `--only 01,05` to select individual benchmarks.

## License

MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE).
