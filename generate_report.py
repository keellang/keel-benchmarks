#!/usr/bin/env python3
"""Generate REPORT.md and self-contained interactive dashboard.html from 3-OS 11-benchmark JSON runs."""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"

OS_SPECS = [
    ("windows", "Windows x64 (Control Baseline)", "windows_amd64_full.json", "16 toolchains (incl. Keel Native ABI v2, WASM, JVM, CLR, GraalVM 25 Native, .NET 11 NativeAOT, OCaml 5.5, GHC)"),
    ("darwin", "macOS arm64 (v0.9 P3 Historical)", "darwin_arm64_full.json", "11 toolchains (Apple M4 Pro 48 GiB; historical v0.9 P3 / v1.0.0 baseline)"),
    ("linux", "Linux x86_64 (v0.9 P3 Historical)", "linux_x86_64_full.json", "8 toolchains (i7-12700H 62 GiB, true peak RSS via build/measure_rss; historical v0.9 P3 / v1.0.0 baseline)"),
]

# Verified pre-P3 (P2) Keel Native baseline warm medians (ms) recorded before PR #110
P2_BASELINE = {
    "windows": {"01": 3738.49, "02": 1572.15, "03": 152.84, "04": 8.85},
    "darwin":  {"01": 1564.42, "02": 481.93,  "03": 76.85,  "04": 8.74},
    "linux":   {"01": 2063.47, "02": 691.03,  "03": 113.72, "04": 5.38},
}


def fmt_ms(v):
    return "—" if v is None else f"{v:.2f}"


def fmt_1(v):
    return "—" if v is None else f"{v:.1f}"


def load_all():
    data = {}
    for key, label, fname, desc in OS_SPECS:
        p = RESULTS / fname
        if p.exists():
            data[key] = {
                "label": label,
                "file": fname,
                "desc": desc,
                "payload": json.loads(p.read_text(encoding="utf-8")),
            }
    return data


def build_report_md(all_data):
    win_meta = (all_data.get("windows") or {}).get("payload", {}).get("meta", {})
    win_sha = win_meta.get("keel_short_sha") or "main"
    win_commit = win_meta.get("keel_commit") or win_sha
    win_cpu = win_meta.get("cpu") or "Windows AMD64"
    lines = []
    lines.append(f"# Keel Control-Case Benchmark Report (`main @ {win_sha}` · ABI v2 + SIMD + JVM + CLR)")
    lines.append("")
    lines.append(f"Updated **Windows x64** control baseline (`{win_cpu}`, `keellang/keel @ {win_commit}`) across **16 toolchains** including **Keel Native (ABI v2, `--release --opt`)**, **Keel WASM (V8)**, **Keel JVM (HotSpot 25)**, and **Keel CLR (.NET 11)** after Wave 1–3 optimizations, ABI v2 (`INV-066`), JVM (`INV-067`), CLR (`INV-068`), and `INV-069` executable-relative runtime discovery. macOS arm64 and Linux x86_64 datasets remain historical `v0.9 P3` / `v1.0.0` runs.")
    lines.append("")
    lines.append("## Platforms & Measurement Hygiene")
    lines.append("")
    for key, label, fname, desc in OS_SPECS:
        if key in all_data:
            lines.append(f"- **{label}** (`{fname}`): {desc}")
    lines.append("- **Unprofiled Keel timing**: `KEEL_RT_PROFILE` runs in a separate unmeasured 1-rep pass after warm/cold runs so `@keel_fast_call_ok` stays active during timed runs.")
    lines.append("- **Pinned runtimes & warmup model**: `run_bench.py` pins `KEEL_RUNTIME_DIR` and `KEEL_STD_DIR` explicitly; discarded warmup iterations execute in-process before measured iterations (`warmup_model: in_process`).")
    lines.append("- **Float64 cross-arch parity**: Clang compiled with `-ffp-contract=off` to match exact IEEE-754 non-FMA rounding across x86_64 and arm64. On macOS arm64 (historical), OCaml 5.5 emits hardware `fmadd` on `05_nbody_f64` (`401296e3ff33f989` vs `401296e3ff33a77e`).")
    lines.append("")

    # v1.0.0 vs main interleaved A/B table (if present)
    ab_path = RESULTS / "ab_v100_vs_main_windows.json"
    if ab_path.exists():
        ab = json.loads(ab_path.read_text(encoding="utf-8"))
        lines.append("## Keel v1.0.0 (`e059eaf`) vs Latest `main` Interleaved A/B (Windows x64, 10 timed runs each)")
        lines.append("")
        lines.append("| Benchmark | v1.0.0 Med (ms) | v1.0.0 GC (ms) | `main` Med (ms) | `main` GC (ms) | Speedup | Young Allocs (v1.0.0 → `main`) |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for bid in sorted(ab.get("results", {})):
            rec = ab["results"][bid]
            vm, mm = rec["v100_med"], rec["main_med"]
            vp, mp = rec.get("v100_prof", {}), rec.get("main_prof", {})
            vgc = ((vp.get("minor_gc_ns", 0) or 0) + (vp.get("major_gc_ns", 0) or 0)) / 1e6
            mgc = ((mp.get("minor_gc_ns", 0) or 0) + (mp.get("major_gc_ns", 0) or 0)) / 1e6
            va = (vp.get("gc") or {}).get("young_allocs", 0)
            ma = (mp.get("gc") or {}).get("young_allocs", 0)
            sp = f"**{vm / mm:.2f}×**" if mm > 0 else "—"
            lines.append(f"| {bid} {rec.get('name', '')} | {vm:.2f} | {vgc:.2f} | {mm:.2f} | {mgc:.2f} | {sp} | {va:,} → {ma:,} |")
        lines.append("")

    # P2 -> P3 Historical Speedup Table
    lines.append("## Historical Stage v0.9 P2 → P3 Keel Native Speedup")
    lines.append("")
    lines.append("| Benchmark | Windows P2 (ms) | Windows P3 (ms) | Win Speedup | macOS P2 (ms) | macOS P3 (ms) | Mac Speedup | Linux P2 (ms) | Linux P3 (ms) | Linux Speedup |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    bench_titles = {
        "01": "01_scalar_hash*",
        "02": "02_gc_trees_barriers",
        "03": "03_json_ast_utf8",
        "04": "04_async_concurrency",
    }
    for bid, bname in bench_titles.items():
        row_cells = [bname]
        for os_key in ("windows", "darwin", "linux"):
            p2 = P2_BASELINE[os_key][bid]
            p3 = None
            if os_key in all_data and bid in all_data[os_key]["payload"]["benchmarks"]:
                for r in all_data[os_key]["payload"]["benchmarks"][bid]["rows"]:
                    if r["name"] == "Keel Native":
                        p3 = r.get("warm_median_ms")
                        break
            sp = f"**{p2 / p3:.2f}×**" if (p3 and p3 > 0) else "—"
            row_cells.extend([fmt_ms(p2), fmt_ms(p3), sp])
        lines.append("| " + " | ".join(row_cells) + " |")
    lines.append("")
    lines.append("\\* `01_scalar_hash` P3 combines compiler/runtime P3 (`4.78×` on unmodified source on Windows) plus idiomatic `SIGMA[r % 10]` row indexing (eliminating 29.1M `Option[Int]` box allocations).")
    lines.append("")

    # Keel Native GC Profile Summary (Windows + Linux + Mac)
    lines.append("## Keel Native GC & Footprint Summary (P3, 2 MiB Nursery / 16 MiB Major Threshold)")
    lines.append("")
    lines.append("| Benchmark | Win Warm (ms) | Win RAM (MB) | Mac Warm (ms) | Mac RAM (MB) | Linux Warm (ms) | Linux RAM (MB) | Minor GCs | Major GCs | Young Allocs | Peak Old (MB) | GC Time (ms) |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    sample_os = "windows" if "windows" in all_data else next(iter(all_data))
    bkeys = sorted(all_data[sample_os]["payload"]["benchmarks"].keys())
    for bid in bkeys:
        title = all_data[sample_os]["payload"]["benchmarks"][bid]["title"]
        def get_keel(os_k):
            if os_k not in all_data:
                return None
            b = all_data[os_k]["payload"]["benchmarks"].get(bid)
            if not b:
                return None
            for r in b["rows"]:
                if r["name"] == "Keel Native":
                    return r
            return None
        kw, km, kl = get_keel("windows"), get_keel("darwin"), get_keel("linux")
        gp = (kw or kl or km or {}).get("gc_profile") or {}
        gc = gp.get("gc") or {}
        gc_ms = ((gp.get("minor_gc_ns", 0) or 0) + (gp.get("major_gc_ns", 0) or 0)) / 1e6
        peak_old_mb = (gc.get("peak_old_bytes", 0) or 0) / (1024 * 1024)
        lines.append(
            f"| {title} | {fmt_ms(kw['warm_median_ms'] if kw else None)} | {fmt_1(kw['peak_rss_mb'] if kw else None)} "
            f"| {fmt_ms(km['warm_median_ms'] if km else None)} | {fmt_1(km['peak_rss_mb'] if km else None)} "
            f"| {fmt_ms(kl['warm_median_ms'] if kl else None)} | {fmt_1(kl['peak_rss_mb'] if kl else None)} "
            f"| {gc.get('minor_gcs', '—')} | {gc.get('major_gcs', '—')} | {gc.get('young_allocs', 0):,} "
            f"| {peak_old_mb:.2f} | {gc_ms:.2f} |"
        )
    lines.append("")

    # Per-benchmark full tables
    for bid in bkeys:
        bmeta = all_data[sample_os]["payload"]["benchmarks"][bid]
        lines.append(f"## Benchmark {bmeta['title']} (Checksum `{bmeta['expected_checksum']}`)")
        lines.append("")
        for os_key, label, _, _ in OS_SPECS:
            if os_key not in all_data:
                continue
            b = all_data[os_key]["payload"]["benchmarks"].get(bid)
            if not b:
                continue
            lines.append(f"### {label}")
            lines.append("")
            lines.append("| Toolchain | Warm Med (ms) | Cold Wall (ms) | CPU (ms / %) | Peak RAM (MB) | Artifact (KB) | Parity |")
            lines.append("| --- | ---: | ---: | ---: | ---: | ---: | :---: |")
            for r in b["rows"]:
                status = r.get("status", "OK")
                has_timing = r.get("warm_median_ms") is not None
                if not has_timing:
                    warm_s = status
                    cold_s = "—"
                    cpu_s = "—"
                    ram_s = "—"
                    par_s = "—"
                else:
                    warm_s = fmt_ms(r.get("warm_median_ms"))
                    cold_s = fmt_ms(r.get("cold_wall_ms"))
                    cpu_ms = r.get("warm_cpu_ms")
                    cpu_pct = r.get("warm_cpu_pct")
                    cpu_s = f"{cpu_ms:.1f} ({cpu_pct:.0f}%)" if cpu_ms is not None and cpu_pct is not None else "—"
                    ram_s = fmt_1(r.get("peak_rss_mb"))
                    if r.get("parity_ok"):
                        par_s = "OK"
                    else:
                        ck = r.get("checksum", "?")
                        par_s = f"FMA (`{ck}`)" if (os_key == "darwin" and bid == "05" and "OCaml" in r["name"]) else f"MISMATCH (`{ck}`)"
                bin_s = fmt_1(r.get("bin_kb"))
                lines.append(f"| {r['name']} | {warm_s} | {cold_s} | {cpu_s} | {ram_s} | {bin_s} | {par_s} |")
            lines.append("")

    lines.append("## Key Engineering Takeaways & Remaining Optimization Headroom")
    lines.append("")
    lines.append("1. **ABI v2 + Unboxed SSA Delivered 7.18× on Pure Scalar Code (`01_scalar_hash`)**: Interleaved back-to-back A/B on Windows x64 (`v1.0.0 e059eaf` vs `main`) shows `01_scalar_hash` dropping from `535.82 ms` (`688,274` young allocs, `13` minor GCs) to `74.62 ms` (`88` young allocs, `0` minor GCs), beating Node V8 JS (`207 ms`) and OCaml 5.5 (`116 ms`).")
    lines.append("2. **Zero Regressions Across All 7 Benchmarks**: Interleaved A/B shows `05_nbody_f64` **1.59×** faster (`625.56 → 394.47 ms`, `1.70M → 700k` allocs), `07_ds_dijkstra_sort` **1.17×** (`peak_old 10.94 → 4.69 MB`), `03_json_ast_utf8` **1.15×**, `06_fannkuch_redux` **1.11×**, `02_gc_trees_barriers` **1.08×** (GC pause flat: `179.01 vs 179.35 ms`), and `04_async_concurrency` **1.02×** (`44k → 23k` allocs, `0` minor GCs).")
    lines.append("3. **Next Bottlenecks for Experimental Branches (Sessions 5+)**:")
    lines.append("   - `05_nbody_f64` (`700k` allocs), `06_fannkuch_redux` (`4.03M` allocs), and `07_ds_dijkstra_sort` (`350k` allocs) still allocate 40-byte heap `KEEL_OBJ_CELL` (`kind=19`) objects for `let mut` locals inside `/ Mut` functions because `INV-065` unboxed SSA currently only applies to pure `/ {}` functions.")
    lines.append("   - `Keel JVM` (`INV-067`) and `Keel CLR` (`INV-068`) achieve 100% bit-exact parity and run **2×–27× faster than `Keel WASM (V8)`**, though both still execute step-machine frames (`Keel CLR` calls `ExecOp` with string dispatch per instruction; `Keel JVM` runs boxed `Long`/`KFloat` with default HotSpot heap sizing).")
    lines.append("   - Fixed `INV-069`: `llvm_native.default_runtime_dir()` and `jvm_compile.default_runtime_dir()` now check `KEEL_{JVM_,}RUNTIME_DIR` -> `executable_path()` ancestors -> CWD fallback, preventing ambient-CWD runtime hijacking.")
    lines.append("")
    return "\n".join(lines) + "\n"


def build_dashboard_html(all_data):
    win_meta = (all_data.get("windows") or {}).get("payload", {}).get("meta", {})
    win_sha = win_meta.get("keel_short_sha") or "main"
    embedded = {
        "os_order": [k for k, _, _, _ in OS_SPECS if k in all_data],
        "os_meta": {
            k: {"label": label, "desc": desc}
            for k, label, _, desc in OS_SPECS if k in all_data
        },
        "p2_baseline": P2_BASELINE,
        "datasets": {k: all_data[k]["payload"] for k in all_data},
    }
    json_blob = json.dumps(embedded, separators=(",", ":"))

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Keel Control Baseline ({win_sha}) Cross-Language Benchmarks</title>
<style>
  :root {{
    --bg: #0b1020;
    --panel: #121933;
    --panel2: #172042;
    --border: rgba(148, 163, 184, 0.16);
    --text: #e2e8f0;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --keel: #22d3ee;
    --native: #34d399;
    --jvm: #fb923c;
    --dotnet: #a78bfa;
    --fp: #f472b6;
    --wasm: #facc15;
    --js: #cbd5e1;
    --good: #10b981;
    --warn: #f59e0b;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: radial-gradient(1200px 600px at 15% -10%, #172554 0%, var(--bg) 55%);
    color: var(--text);
    line-height: 1.5;
  }}
  .wrap {{ max-width: 1320px; margin: 0 auto; padding: 24px 20px 60px; }}
  header {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 16px;
    border-bottom: 1px solid var(--border); padding-bottom: 18px; margin-bottom: 22px;
  }}
  h1 {{ margin: 0; font-size: 1.7rem; letter-spacing: -0.02em; }}
  .subtitle {{ color: var(--muted); font-size: 0.92rem; margin-top: 6px; max-width: 820px; }}
  .badge-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }}
  .badge {{
    font-size: 0.76rem; padding: 3px 9px; border-radius: 999px;
    background: rgba(56, 189, 248, 0.12); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.28);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}
  .badge.green {{ background: rgba(16, 185, 129, 0.14); color: #6ee7b7; border-color: rgba(16, 185, 129, 0.3); }}
  .kpis {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 12px; margin-bottom: 22px;
  }}
  .kpi {{
    background: linear-gradient(180deg, var(--panel2), var(--panel));
    border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px;
  }}
  .kpi .lbl {{ font-size: 0.78rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi .val {{ font-size: 1.55rem; font-weight: 700; margin-top: 4px; color: #f8fafc; font-variant-numeric: tabular-nums; }}
  .kpi .sub {{ font-size: 0.8rem; color: #93c5fd; margin-top: 2px; }}
  .card {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
    padding: 18px 20px; margin-bottom: 20px;
  }}
  .card h2 {{ margin: 0 0 12px; font-size: 1.15rem; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }}
  .controls {{
    display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px;
  }}
  .seg {{
    display: inline-flex; background: #0c1226; border: 1px solid var(--border);
    border-radius: 10px; padding: 3px; gap: 2px; flex-wrap: wrap;
  }}
  .seg button {{
    border: 0; background: transparent; color: var(--muted); padding: 6px 12px;
    border-radius: 7px; cursor: pointer; font-size: 0.84rem; font-weight: 500;
    transition: all 0.14s ease;
  }}
  .seg button:hover {{ color: var(--text); }}
  .seg button.active {{ background: #1e3a8a; color: #fff; box-shadow: 0 1px 6px rgba(30,58,138,0.45); }}
  .chart-box {{ margin: 14px 0 18px; }}
  .bar-row {{
    display: grid; grid-template-columns: 185px 1fr 120px; align-items: center;
    gap: 10px; margin-bottom: 7px; font-size: 0.84rem;
  }}
  .bar-name {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-align: right; color: var(--text); }}
  .bar-name.is-keel {{ color: var(--keel); font-weight: 700; }}
  .bar-track {{
    background: rgba(15, 23, 42, 0.9); border-radius: 6px; height: 22px; position: relative;
    overflow: hidden; border: 1px solid rgba(148,163,184,0.1);
  }}
  .bar-fill {{
    height: 100%; border-radius: 5px; transition: width 0.25s ease;
    display: flex; align-items: center; padding-left: 8px; font-size: 0.74rem; color: #0b1020; font-weight: 700;
  }}
  .bar-val {{ font-variant-numeric: tabular-nums; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.82rem; color: var(--muted); }}
  .bar-val.is-keel {{ color: var(--keel); font-weight: 700; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 0.78rem; color: var(--muted); margin-bottom: 10px; }}
  .leg-item {{ display: inline-flex; align-items: center; gap: 6px; }}
  .dot {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; font-variant-numeric: tabular-nums; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: right; }}
  th {{ color: var(--muted); font-weight: 600; font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.04em; cursor: pointer; user-select: none; }}
  th:first-child, td:first-child {{ text-align: left; }}
  th:last-child, td:last-child {{ text-align: center; }}
  tr.keel-row {{ background: rgba(34, 211, 238, 0.08); }}
  tr.keel-row td:first-child {{ color: var(--keel); font-weight: 700; }}
  .ok {{ color: var(--good); font-weight: 600; }}
  .fma {{ color: var(--warn); font-weight: 600; }}
  .p2p3-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }}
  .sp-card {{
    background: #0e152b; border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px;
  }}
  .sp-title {{ font-size: 0.88rem; font-weight: 600; margin-bottom: 8px; color: #e2e8f0; }}
  .sp-line {{ display: flex; justify-content: space-between; align-items: center; font-size: 0.8rem; margin: 5px 0; }}
  .sp-pill {{
    background: rgba(16, 185, 129, 0.16); color: #6ee7b7; padding: 2px 7px; border-radius: 999px;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 700; font-size: 0.76rem;
  }}
  .gc-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; margin-top: 10px; }}
  .gc-stat {{ background: #0c1226; border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }}
  .gc-stat .k {{ font-size: 0.72rem; color: var(--muted); }}
  .gc-stat .v {{ font-size: 0.96rem; font-weight: 700; font-family: ui-monospace, monospace; margin-top: 2px; }}
  .note {{ font-size: 0.8rem; color: var(--muted); margin-top: 10px; }}
  @media (max-width: 720px) {{
    .bar-row {{ grid-template-columns: 125px 1fr 86px; }}
    th, td {{ padding: 6px 5px; font-size: 0.76rem; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Keel Control Baseline (<code>{win_sha}</code>) · Cross-Language Benchmark Dashboard</h1>
      <div class="subtitle">
        11 benchmarks (Core Hash, GC Trees/Barriers, JSON/UTF-8 AST, Async Concurrency, CLBG N-Body Float64, CLBG Fannkuch-Redux, Sieve+MergeSort+Dijkstra, Parallel SIMD, Concurrent Contention, Loopback TCP+FS I/O, Async Reactor Multiplexing). Windows x64 updated to ABI v2 + SIMD + JVM + CLR + INV-069 (16 toolchains); macOS arm64 &amp; Linux x86_64 are historical v0.9 P3 datasets.
      </div>
      <div class="badge-row">
        <span class="badge green">keellang/keel @ {win_sha} (ABI v2 + SIMD + JVM + CLR)</span>
        <span class="badge green">INV-069 Exe-Relative Runtime Fix</span>
        <span class="badge">Unprofiled Warm/Cold Timing + In-Process Warmup</span>
      </div>
    </div>
  </header>

  <section class="kpis" id="kpis"></section>

  <section class="card">
    <h2>Stage v0.9 P2 → P3 Keel Native Speedup (Before vs After PR #110)</h2>
    <div class="p2p3-grid" id="p2p3"></div>
    <div class="note">
      * <code>01_scalar_hash</code> includes P3 compiler/runtime (<code>4.78×</code> on unmodified source) plus idiomatic <code>SIGMA[r % 10]</code> indexing eliminating 29.1M Option boxes. P3 changes: 6-bucket Frame slab pool, bounded sync direct-call fast-path, 2 MiB nursery, inline Float64/div/edge moves, intraprocedural closure devirtualization, and bounded acyclic <code>fastcc</code> scalar companions guarded by <code>@keel_fast_call_ok</code>.
    </div>
  </section>

  <section class="card">
    <h2>
      <span>Interactive Cross-Language Comparison</span>
      <span id="cksum-badge" class="badge"></span>
    </h2>
    <div class="controls">
      <div class="seg" id="os-tabs"></div>
      <div class="seg" id="metric-tabs">
        <button data-metric="warm_median_ms" class="active">Warm Median (ms)</button>
        <button data-metric="cold_wall_ms">Cold Wall (ms)</button>
        <button data-metric="peak_rss_mb">Peak RAM (MB)</button>
        <button data-metric="warm_cpu_ms">CPU Time (ms)</button>
        <button data-metric="bin_kb">Artifact Size (KB)</button>
      </div>
      <div class="seg" id="scale-tabs">
        <button data-scale="log" class="active">Log Scale</button>
        <button data-scale="linear">Linear Scale</button>
      </div>
    </div>
    <div class="controls">
      <div class="seg" id="bench-tabs"></div>
    </div>
    <div class="legend">
      <span class="leg-item"><span class="dot" style="background:var(--keel)"></span>Keel Native</span>
      <span class="leg-item"><span class="dot" style="background:#06b6d4"></span>Keel JVM</span>
      <span class="leg-item"><span class="dot" style="background:#818cf8"></span>Keel CLR</span>
      <span class="leg-item"><span class="dot" style="background:var(--wasm)"></span>WASM (Keel V8 / Rust Wasmtime)</span>
      <span class="leg-item"><span class="dot" style="background:var(--native)"></span>Systems Native (C / Rust / Go)</span>
      <span class="leg-item"><span class="dot" style="background:var(--jvm)"></span>JVM (Java 25 / GraalVM)</span>
      <span class="leg-item"><span class="dot" style="background:var(--dotnet)"></span>.NET 11 (JIT / NativeAOT)</span>
      <span class="leg-item"><span class="dot" style="background:var(--fp)"></span>FP (OCaml 5.5 / Haskell GHC)</span>
      <span class="leg-item"><span class="dot" style="background:var(--js)"></span>Node V8 JS</span>
    </div>
    <div class="chart-box" id="chart"></div>
    <div style="overflow-x:auto">
      <table id="data-table">
        <thead>
          <tr>
            <th>Toolchain</th>
            <th>Warm Med (ms)</th>
            <th>Cold Wall (ms)</th>
            <th>CPU (ms / %)</th>
            <th>Peak RAM (MB)</th>
            <th>Artifact (KB)</th>
            <th>vs Fastest</th>
            <th>Parity</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
    <div id="gc-section" style="margin-top:16px"></div>
  </section>
</div>

<script>
const DATA = {json_blob};

const state = {{
  os: DATA.os_order[0] || "windows",
  bench: "01",
  metric: "warm_median_ms",
  scale: "log",
}};

const BENCH_SHORT = {{
  "01": "01 · Scalar Hash",
  "02": "02 · GC Trees",
  "03": "03 · JSON + UTF-8",
  "04": "04 · Async Concurrency",
  "05": "05 · N-Body f64",
  "06": "06 · Fannkuch N=9",
  "07": "07 · Sieve+Sort+Dijkstra",
  "08": "08 · Parallel SIMD",
  "09": "09 · Concurrent Heavy",
  "10": "10 · TCP + Batch FS",
  "11": "11 · Async Reactor",
}};

function colorFor(row) {{
  const n = row.name;
  if (n === "Keel Native") return "var(--keel)";
  if (n === "Keel JVM") return "#06b6d4";
  if (n === "Keel CLR") return "#818cf8";
  if (n.includes("WASM")) return "var(--wasm)";
  if (n.startsWith("C ") || n.startsWith("Rust") || n === "Go") return "var(--native)";
  if (n.includes("Java") || n.includes("GraalVM")) return "var(--jvm)";
  if (n.includes(".NET")) return "var(--dotnet)";
  if (n.includes("OCaml") || n.includes("Haskell")) return "var(--fp)";
  return "var(--js)";
}}

function renderKPIs() {{
  const w = DATA.datasets.windows?.benchmarks;
  const m = DATA.datasets.darwin?.benchmarks;
  const l = DATA.datasets.linux?.benchmarks;
  const getK = (ds, bid) => ds?.[bid]?.rows?.find(r => r.name === "Keel Native");

  const w01 = getK(w, "01")?.warm_median_ms;
  const sp01 = w01 ? (DATA.p2_baseline.windows["01"] / w01).toFixed(2) + "×" : "—";
  const w02 = getK(w, "02")?.warm_median_ms;
  const sp02 = w02 ? (DATA.p2_baseline.windows["02"] / w02).toFixed(2) + "×" : "—";
  const l04 = getK(l, "04");
  const m04 = getK(m, "04");

  let parOk = 0, parTot = 0;
  for (const osK of DATA.os_order) {{
    for (const b of Object.values(DATA.datasets[osK].benchmarks)) {{
      for (const r of b.rows) {{
        if (r.warm_median_ms != null) {{
          parTot++;
          if (r.parity_ok) parOk++;
        }}
      }}
    }}
  }}
  const items = [
    {{ lbl: "01 Scalar Hash Speedup", val: sp01, sub: `Win 3738ms → ${{w01?.toFixed(0)}}ms · Mac 5.13× · Linux 5.44×` }},
    {{ lbl: "02 GC Trees Speedup", val: sp02, sub: `Win 1572ms → ${{w02?.toFixed(0)}}ms · Mac 2.06× · Linux 2.21×` }},
    {{ lbl: "04 Async Concurrency", val: `${{l04?.warm_median_ms?.toFixed(2)}}ms / ${{l04?.peak_rss_mb?.toFixed(1)}}MB`, sub: `Linux XPS · Mac ${{m04?.warm_median_ms?.toFixed(2)}}ms / ${{m04?.peak_rss_mb?.toFixed(1)}}MB (beats Rust/JVM/.NET)` }},
    {{ lbl: "Cross-OS Checksum Parity", val: `${{parOk}} / ${{parTot}}*`, sub: "Bit-exact 64-bit hashes (*OCaml arm64 FMA on 05)" }},
  ];
  document.getElementById("kpis").innerHTML = items.map(x => `
    <div class="kpi"><div class="lbl">${{x.lbl}}</div><div class="val">${{x.val}}</div><div class="sub">${{x.sub}}</div></div>
  `).join("");
}}

function renderP2P3() {{
  const bids = ["01", "02", "03", "04"];
  const names = {{
    "01": "01_scalar_hash (BLAKE2b 4MiB)*",
    "02": "02_gc_trees_barriers (Depth 14)",
    "03": "03_json_ast_utf8 (250×10 + 10k)",
    "04": "04_async_concurrency (20k msgs)",
  }};
  const html = bids.map(bid => {{
    const lines = DATA.os_order.map(osKey => {{
      const p2 = DATA.p2_baseline[osKey][bid];
      const p3 = DATA.datasets[osKey]?.benchmarks?.[bid]?.rows?.find(r => r.name === "Keel Native")?.warm_median_ms;
      const ratio = p3 ? (p2 / p3).toFixed(2) + "×" : "—";
      const osLbl = osKey === "windows" ? "Win x64" : osKey === "darwin" ? "Mac M4" : "Linux XPS";
      return `<div class="sp-line"><span>${{osLbl}}: ${{p2.toFixed(1)}} → <b>${{p3?.toFixed(1)}} ms</b></span><span class="sp-pill">${{ratio}}</span></div>`;
    }}).join("");
    return `<div class="sp-card"><div class="sp-title">${{names[bid]}}</div>${{lines}}</div>`;
  }}).join("");
  document.getElementById("p2p3").innerHTML = html;
}}

function renderTabs() {{
  document.getElementById("os-tabs").innerHTML = DATA.os_order.map(k =>
    `<button data-os="${{k}}" class="${{state.os === k ? 'active' : ''}}">${{DATA.os_meta[k].label}}</button>`
  ).join("");
  const ds = DATA.datasets[state.os];
  const bkeys = Object.keys(ds.benchmarks).sort();
  if (!bkeys.includes(state.bench)) state.bench = bkeys[0];
  document.getElementById("bench-tabs").innerHTML = bkeys.map(b =>
    `<button data-bench="${{b}}" class="${{state.bench === b ? 'active' : ''}}">${{BENCH_SHORT[b] || b}}</button>`
  ).join("");
}}

function renderView() {{
  const ds = DATA.datasets[state.os];
  const bench = ds.benchmarks[state.bench];
  document.getElementById("cksum-badge").textContent = `Expected: ${{bench.expected_checksum}}`;

  const m = state.metric;
  const rows = [...bench.rows];
  const validRows = rows.filter(r => r.warm_median_ms != null && r[m] != null && r[m] > 0);
  const sorted = [...validRows].sort((a, b) => a[m] - b[m]);
  const failed = rows.filter(r => !(r.warm_median_ms != null && r[m] != null && r[m] > 0));

  const maxVal = sorted.length ? Math.max(...sorted.map(r => r[m])) : 1;
  const logMax = Math.log10(maxVal + 1);

  const unit = m === "peak_rss_mb" ? " MB" : m === "bin_kb" ? " KB" : " ms";
  document.getElementById("chart").innerHTML = [...sorted, ...failed].map(r => {{
    const isK = r.name === "Keel Native";
    if (r.warm_median_ms == null || r[m] == null) {{
      return `<div class="bar-row">
        <div class="bar-name ${{isK ? 'is-keel' : ''}}">${{r.name}}</div>
        <div class="bar-track"><div class="bar-fill" style="width:100%;background:rgba(239,68,68,0.25);color:#fca5a5">${{r.status}}</div></div>
        <div class="bar-val">—</div>
      </div>`;
    }}
    const v = r[m];
    const pct = state.scale === "log"
      ? Math.max(4, (Math.log10(v + 1) / logMax) * 100)
      : Math.max(2, (v / maxVal) * 100);
    const valStr = (m === "peak_rss_mb" || m === "bin_kb" ? v.toFixed(1) : v.toFixed(2)) + unit;
    return `<div class="bar-row">
      <div class="bar-name ${{isK ? 'is-keel' : ''}}">${{r.name}}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${{pct.toFixed(1)}}%;background:${{colorFor(r)}}"></div></div>
      <div class="bar-val ${{isK ? 'is-keel' : ''}}">${{valStr}}</div>
    </div>`;
  }}).join("");

  const fastestWarm = Math.min(...rows.filter(r => r.warm_median_ms != null && r.warm_median_ms > 0).map(r => r.warm_median_ms));
  const tbody = document.querySelector("#data-table tbody");
  tbody.innerHTML = [...sorted, ...failed].map(r => {{
    const isK = r.name === "Keel Native";
    const ok = r.warm_median_ms != null;
    const warm = ok && r.warm_median_ms != null ? r.warm_median_ms.toFixed(2) : r.status;
    const cold = ok && r.cold_wall_ms != null ? r.cold_wall_ms.toFixed(2) : "—";
    const cpu = ok && r.warm_cpu_ms != null ? `${{r.warm_cpu_ms.toFixed(1)}} (${{Math.round(r.warm_cpu_pct || 0)}}%)` : "—";
    const ram = ok && r.peak_rss_mb != null ? r.peak_rss_mb.toFixed(1) : "—";
    const bin = r.bin_kb != null ? r.bin_kb.toFixed(1) : "—";
    const ratio = ok && r.warm_median_ms != null && fastestWarm > 0 ? `${{(r.warm_median_ms / fastestWarm).toFixed(2)}}×` : "—";
    let par = "—";
    if (ok) {{
      if (r.parity_ok) par = `<span class="ok">OK</span>`;
      else if (state.os === "darwin" && state.bench === "05" && r.name.includes("OCaml")) par = `<span class="fma" title="${{r.checksum}}">arm64 FMA</span>`;
      else par = `<span class="fma">${{r.checksum}}</span>`;
    }}
    return `<tr class="${{isK ? 'keel-row' : ''}}">
      <td>${{r.name}}</td><td>${{warm}}</td><td>${{cold}}</td><td>${{cpu}}</td><td>${{ram}}</td><td>${{bin}}</td><td>${{ratio}}</td><td>${{par}}</td>
    </tr>`;
  }}).join("");

  const keelRow = rows.find(r => r.name === "Keel Native");
  const gp = keelRow?.gc_profile;
  const gcEl = document.getElementById("gc-section");
  if (gp && gp.gc) {{
    const gc = gp.gc;
    const gcMs = (((gp.minor_gc_ns || 0) + (gp.major_gc_ns || 0)) / 1e6).toFixed(2);
    const oldMb = ((gc.peak_old_bytes || 0) / (1024 * 1024)).toFixed(2);
    const nurMb = ((gc.peak_nursery_bytes || 0) / (1024 * 1024)).toFixed(2);
    gcEl.innerHTML = `
      <div style="font-size:0.86rem;font-weight:600;color:var(--keel)">Keel Native GC Profile (separate unmeasured pass)</div>
      <div class="gc-grid">
        <div class="gc-stat"><div class="k">Minor / Major GCs</div><div class="v">${{gc.minor_gcs}} / ${{gc.major_gcs}}</div></div>
        <div class="gc-stat"><div class="k">Total GC Pause</div><div class="v">${{gcMs}} ms</div></div>
        <div class="gc-stat"><div class="k">Young Allocs</div><div class="v">${{(gc.young_allocs || 0).toLocaleString()}}</div></div>
        <div class="gc-stat"><div class="k">Promoted Objects</div><div class="v">${{(gc.promoted_objs || 0).toLocaleString()}}</div></div>
        <div class="gc-stat"><div class="k">Peak Nursery / Old</div><div class="v">${{nurMb}} / ${{oldMb}} MB</div></div>
        <div class="gc-stat"><div class="k">Write Barriers</div><div class="v">${{(gc.write_barriers || 0).toLocaleString()}}</div></div>
      </div>
    `;
  }} else {{
    gcEl.innerHTML = "";
  }}
}}

document.addEventListener("click", (e) => {{
  const btn = e.target.closest("button");
  if (!btn) return;
  if (btn.dataset.os) {{
    state.os = btn.dataset.os;
    renderTabs();
    renderView();
  }} else if (btn.dataset.bench) {{
    state.bench = btn.dataset.bench;
    renderTabs();
    renderView();
  }} else if (btn.dataset.metric) {{
    state.metric = btn.dataset.metric;
    document.querySelectorAll("#metric-tabs button").forEach(b => b.classList.toggle("active", b === btn));
    renderView();
  }} else if (btn.dataset.scale) {{
    state.scale = btn.dataset.scale;
    document.querySelectorAll("#scale-tabs button").forEach(b => b.classList.toggle("active", b === btn));
    renderView();
  }}
}});

renderKPIs();
renderP2P3();
renderTabs();
renderView();
</script>
</body>
</html>
"""


def main():
    all_data = load_all()
    md = build_report_md(all_data)
    (RESULTS / "REPORT.md").write_text(md, encoding="utf-8")
    html = build_dashboard_html(all_data)
    (RESULTS / "dashboard.html").write_text(html, encoding="utf-8")
    print(f"Wrote {RESULTS / 'REPORT.md'} ({len(md)} bytes)")
    print(f"Wrote {RESULTS / 'dashboard.html'} ({len(html)} bytes)")


if __name__ == "__main__":
    main()
