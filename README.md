# keel-benchmarks

Cross-language 7-benchmark × 3-OS performance suite for [Keel](https://github.com/phillui-37/keel-lang), comparing Keel Native & WASM against C, Rust, Go, Java / GraalVM Native Image, C# (.NET JIT & NativeAOT), Node.js, OCaml, and Haskell across Windows x64, macOS arm64, and Linux x86_64.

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

MIT — see [LICENSE](LICENSE).
