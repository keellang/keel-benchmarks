# keel-benchmarks

Cross-language 11-benchmark × 3-OS performance suite for [Keel](https://github.com/keellang/keel), comparing Keel Native, WASM, JVM, and CLR against C (native host OS facilities, zero `libuv`), Rust, Go, Java / GraalVM Native Image, C# (.NET JIT & NativeAOT), Node.js, OCaml, and Haskell across Windows x64, macOS arm64, and Linux x86_64.

## Workloads

- `01`–`07`: Scalar hash (BLAKE2b), GC trees & write barriers, JSON AST + UTF-8, async channels/cancel, N-Body F64, Fannkuch-Redux, Sieve + MergeSort + Dijkstra
- `08_cpu_parallel_simd`: CPU-bound multi-core `par.map` + 128-bit `I64x2`/`F64x2` SIMD kernel
- `09_concurrent_heavy`: Contended MPMC channel + `Mutex` + `Atomic` queue + barrier waves
- `10_io_bound_net_fs`: Loopback TCP echo burst + multi-file batch FS read/write
- `11_async_heavy`: High-concurrency reactor multiplexing (concurrent TCP + OS timers + channel fan-in; C uses native `epoll`/`kqueue`/`WSAPoll`)

## Reports

- Markdown report: [`results/REPORT.md`](results/REPORT.md)
- Interactive HTML dashboard: [`results/dashboard.html`](results/dashboard.html)
- Raw JSON datasets: `results/{windows_amd64,darwin_arm64,linux_x86_64}_full.json`

## Running Locally

```sh
python3 run_bench.py --keel-repo /path/to/keel-lang --scale full
python3 generate_report.py
```

Pass `--scale smoke` for a quick run or `--only 01,05` to select individual benchmarks.

## License

MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE).
