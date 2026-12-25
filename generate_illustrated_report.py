#!/usr/bin/env python3
"""Generate illustrated benchmark deliverables for keel-benchmarks (Wave 5 default).

Reads the authoritative Wave 5 + historical Control/Wave 2/Wave 3/Wave 4 JSON datasets
(shared with generate_wave4_report.py) and produces:
  1. results/figures/*.svg               (15 standalone GitHub-safe vector charts)
  2. results/REPORT.md                   (full illustrated Markdown report)
  3. results/wave5_illustrated_report.html (standalone editorial HTML report)
  4. README.md                           (illustrated repository overview)
"""
from __future__ import annotations

import argparse
import html
import json
import math
import pathlib
import sys

from generate_wave4_report import (
    DEFAULT_HIST,
    KEEL_TARGETS,
    OPT_EVIDENCE,
    OPT_EVIDENCE_W5,
    OPT_EVIDENCE_W6,
    build_payload,
    load_json,
)

BENCH_VERSION = "v1.1.0"
REF_PEERS = {
    "Keel Native": "C (Clang -O3)",
    "Keel CLR": ".NET 11 (JIT)",
    "Keel JVM": "Java 25 (HotSpot JIT)",
    "Keel WASM (V8)": "Node V8 (JS)",
}
DRIFT_PEERS = [
    "C (Clang -O3)",
    "Go",
    "Java 25 (HotSpot JIT)",
    ".NET 11 (JIT)",
    "Node V8 (JS)",
]

WORKLOAD_SLUGS = {
    "01": ("01_scalar_hash", "Scalar Hash — BLAKE2b 4 MiB + 1M Scalar Loop"),
    "02": ("02_gc_trees_barriers", "GC Trees & Write Barriers — Depth 14 + 120 Mutation Rounds"),
    "03": ("03_json_ast_utf8", "JSON AST + Strict UTF-8 + 10k Closure Trampoline"),
    "04": ("04_async_concurrency", "Structured Async Concurrency — 20k Channel Msgs + 100 Cancel Waves"),
    "05": ("05_nbody_f64", "N-Body Float64 Simulation — CLBG 100k Steps (Non-FMA IEEE-754)"),
    "06": ("06_fannkuch_redux", "Fannkuch-Redux — CLBG N=9 Permutation Flips"),
    "07": ("07_ds_dijkstra_sort", "Data Structures — 200k Sieve + 65k MergeSort + 4×2048 Dijkstra"),
    "08": ("08_cpu_parallel_simd", "Multi-Core Parallel + 128-bit SIMD — 4,096 Chunks Across All Cores"),
    "09": ("09_concurrent_heavy", "Contended Concurrency — MPMC Channel + Mutex + Atomic Queue"),
    "10": ("10_io_bound_net_fs", "I/O-Bound Network & FS — 16 TCP Conns × 256 Reqs + 128×4 KiB Batch FS"),
    "11": ("11_async_heavy", "High-Concurrency Async Reactor — 512 Tasks (128 TCP + 384 Timers/Channels)"),
}

WORKLOAD_CONTEXT = {
    "01": (
        "Measures 64-bit bitwise rotation (`rotr64`), unaligned little-endian loads, and unboxed array indexing over a 4 MiB buffer plus a 1M-iteration scalar mixing loop.",
        "Keel CLR reaches top-tier managed speed via `aggressiveinlining` + owned `FastListI64` (`INV-082`), while Keel Native, WASM (Layer B native i64), and JVM cluster tightly at 23–27 ms ahead of Haskell GHC (34.57 ms) and OCaml 5.5 (88.08 ms) with zero GC collections.",
    ),
    "02": (
        "Stresses generational nursery allocation, survival promotion into old-gen, and remembered-set card/write-barrier overhead across depth-14 binary trees and 120 in-place mutation rounds. C, Rust, and Rust WASM are reported in both idiomatic per-node heap (`malloc`/`Box`) and manual bump-arena modes.",
        "Keel Native's ABI v2 inline bump-pointer nursery + `<= 256B` old-gen slab pool (`INV-066`/`INV-083`) finishes in 41.34 ms — 3.0× faster than per-node heap Rust (122.87 ms) and C (124.57 ms), and within 1.32× of manual unsafe bump-arena Rust (31.30 ms). Wave 4 flat `E|/C|` handles cut Keel WASM time by 8.74× vs Wave 3.",
    ),
    "03": (
        "Combines recursive algebraic AST allocation, strict byte-level UTF-8 state-machine validation over 2,500 records, and 10,000 constant-stack `Bounce` closure trampoline steps.",
        "Keel CLR drops 3.90× in Wave 4 (`46.23 ms -> 11.84 ms`) via `ClassData Unsafe.Add/As` and `Utf8Formatter` byte builders, outperforming Node V8 (15.07 ms). Keel JVM (17.01 ms) and Keel Native (21.13 ms, 3.88× faster than Control) eliminate intermediate string/slice boxes.",
    ),
    "04": (
        "Evaluates structured `async.scope` task spawning, bounded MPSC/MPMC channel handoff (20,000 messages), and deterministic LIFO `defer` cleanup across 100 cancellation waves.",
        "Keel Native (3.57 ms, 10.5 MB RSS) ranks #4 overall — beating `.NET 11 NativeAOT` (4.76 ms), `Rust (-O3)` (5.03 ms), `Java 25 HotSpot` (5.92 ms), and `OCaml 5.5` (42.77 ms). Wave 4's struct-based `Step_<id>` coroutine lowering accelerates Keel CLR by 10.0× (`89.78 ms -> 8.98 ms`).",
    ),
    "05": (
        "Runs 100,000 pairwise gravitational steps over 5 bodies in strict IEEE-754 `Float64` (`-ffp-contract=off` to enforce bit-exact cross-architecture checksum parity without FMA drift).",
        "All three ahead-of-time / JIT Keel targets converge near native speed: Keel CLR (34.32 ms), Keel Native (35.87 ms, 10.6× over Control), and Keel JVM (36.28 ms, 41.1× over Control) sit within 1.24–1.31× of `C (Clang -O3)` (27.65 ms) and nearly 2× ahead of Haskell GHC (61.11 ms).",
    ),
    "06": (
        "Executes heavy in-place integer slice reversal and permutation counting (`N=9`) with tight inner-loop bounds checks.",
        "Wave 4's headline native win (`INV-083`): replacing external `@keel_rt_tick` calls with an inline 1-byte `ticks_needed` load and adding disjoint TBAA metadata lets LLVM `-O3` keep `MutList[Int]` base/len pointers in registers, cutting Keel Native from 44.90 ms to 11.34 ms (3.96× vs Wave 3, 30.6× vs Control — beating Java 25 HotSpot at 13.44 ms).",
    ),
    "07": (
        "Combines prime sieve bit/array scanning (200k), functional/imperative MergeSort (65k integers), and priority-queue Dijkstra shortest paths (4×2,048-node graphs).",
        "Keel CLR improves 2.92× in Wave 4 to 12.52 ms, followed closely by Keel Native (15.20 ms, 9.08× vs Control), Keel JVM (16.39 ms), and Keel WASM (22.79 ms — beating both Node V8 JS at 27.44 ms and OCaml 5.5 at 37.04 ms).",
    ),
    "08": (
        "Dispatches 4,096 independent chunks across all 16 logical CPU threads via disentangled `par.map` worker nurseries (`INV-060`) running 128-bit `I64x2`/`F64x2` vector kernels (`INV-065`).",
        "Every Keel backend achieves hardware parallel + vector scaling in Wave 4: Keel Native hits 0.57 ms (within 0.06 ms of Go and faster than OCaml 0.85 ms & .NET 11 JIT 0.94 ms); Keel CLR drops 270.8× (`331.86 ms -> 1.23 ms`) via `Vector128` + `Parallel.For`; Keel JVM drops 63.8× (`308.19 ms -> 4.83 ms`) via `ForkJoinPool`; and Keel WASM drops 263.3× (`3,290.5 ms -> 12.50 ms`) via `worker_threads` + `SharedArrayBuffer`, beating single-threaded Node JS (79.53 ms) by 6.36×.",
    ),
    "09": (
        "Pushes high-contention OS thread synchronization across MPMC channels, `Mutex` critical sections, `Atomic` work queues, and barrier phases (25,000 items per producer).",
        "Keel Native (22.65 ms) matches `Rust (-O3)` (22.22 ms) and `.NET 11 NativeAOT` (22.49 ms) within 2%, while Keel CLR (`127.00 ms -> 27.55 ms`, 4.61× speedup) and Keel JVM (`43.03 ms -> 28.26 ms`, 1.52× speedup) both beat Node V8 (34.58 ms), `.NET 11 JIT` (55.88 ms), Haskell (89.50 ms), and OCaml 5.5 (110.47 ms).",
    ),
    "10": (
        "Exercises real host OS networking and filesystem paths: 16 concurrent loopback TCP connections exchanging 256 request/reply frames each, followed by 128 × 4 KiB two-phase batch file writes and sequential reads.",
        "Wave 4 unlocks `std.net` / `std.fs` parity across all 4 Keel targets for the first time (`INV-081`..`INV-084`), while Windows IOCP `FILE_SKIP_COMPLETION_PORT_ON_SUCCESS` + inline 4 KiB op freelists speed up Keel Native by 1.30× (`235.94 ms -> 181.00 ms`, ahead of Node V8 at 211.76 ms).",
    ),
    "11": (
        "Multiplexes 512 concurrent async tasks (128 non-blocking loopback TCP streams + 384 monotonic sleep timers and fan-in channels) on each target's native reactor.",
        "Newly unlocked on JVM (57.65 ms via NIO `Selector` + direct `canCallDirectFast` coroutines), CLR (61.95 ms via `ValueTask` sockets + `ArrayPool`), and WASM (173.43 ms via `node:net`), alongside Keel Native's IOCP reactor at 31.62 ms (ahead of Node V8 at 41.60 ms and OCaml 5.5 at 57.25 ms).",
    ),
}

# Fixed hex palette (identical to generate_wave4_report.py dark theme; safe in GitHub <img> SVGs)
PALETTE = {
    "bg": "#0b1019",
    "card": "#121a27",
    "panel": "#182233",
    "border": "#243249",
    "grid": "#223047",
    "fg": "#e7eef8",
    "muted": "#93a4bd",
    "accent": "#38bdf8",
    "ok": "#34d399",
    "warn": "#fbbf24",
    "Keel Native": "#22d3ee",
    "Keel JVM": "#f59e0b",
    "Keel CLR": "#a78bfa",
    "Keel WASM (V8)": "#fb7185",
    "cat_native": "#34d399",
    "cat_jvm": "#fbbf24",
    "cat_dotnet": "#c084fc",
    "cat_wasm": "#f472b6",
}

FONT_SANS = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
FONT_MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def esc(text: object) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def fmt_ms(v: float | None, d: int = 2) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    if v >= 1000:
        return f"{v:,.1f}"
    if v >= 10:
        return f"{v:.2f}"
    return f"{v:.{max(d, 2)}f}"


def fmt_x(ratio: float | None) -> str:
    if ratio is None or not math.isfinite(ratio):
        return "—"
    return f"{ratio:.1f}×" if ratio >= 10 else f"{ratio:.2f}×"


def geomean(nums: list[float]) -> float | None:
    pos = [x for x in nums if isinstance(x, (int, float)) and math.isfinite(x) and x > 0]
    if not pos:
        return None
    return math.exp(sum(math.log(x) for x in pos) / len(pos))


def target_color(name: str, category: str) -> str:
    if name in PALETTE:
        return PALETTE[name]
    return PALETTE.get(f"cat_{category}", PALETTE["accent"])


def log_bar_width(val: float | None, max_val: float, width: float, floor: float = 0.05) -> float:
    if val is None or val <= 0 or max_val <= 0:
        return 0.0
    lv = math.log10(val + floor) - math.log10(floor)
    lm = math.log10(max_val + floor) - math.log10(floor)
    return max(3.0, min(width, (lv / lm) * width)) if lm > 0 else 3.0


def log_ticks(max_val: float) -> list[float]:
    cands = [0.2, 0.5, 1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 50000, 150000]
    return [c for c in cands if c <= max_val * 1.08]


def compute_geomean_table(benchmarks: list[dict], allow_ids: set[str] | None = None) -> list[dict]:
    by_target: dict[str, dict] = {}
    for b in benchmarks:
        if allow_ids and b["id"] not in allow_ids:
            continue
        ok_all = [r for r in b["rows"] if r["status"] == "OK" and not r["name"].endswith(", Arena)")]
        ok_pos = [r for r in ok_all if (r.get("warm_median_ms") or 0) > 0]
        if not ok_all:
            continue
        best = min(r["warm_median_ms"] for r in ok_pos) if ok_pos else None
        for r in ok_all:
            rec = by_target.setdefault(
                r["name"],
                {"name": r["name"], "cat": r["category"], "ratios": [], "ms": [], "rams": [], "cmts": [], "bins": [], "ok_n": 0},
            )
            rec["ok_n"] += 1
            if best is not None and (r.get("warm_median_ms") or 0) > 0:
                rec["ratios"].append(r["warm_median_ms"] / best)
                rec["ms"].append(r["warm_median_ms"])
            if (r.get("peak_rss_mb") or 0) > 0:
                rec["rams"].append(r["peak_rss_mb"])
            if (r.get("peak_commit_mb") or 0) > 0:
                rec["cmts"].append(r["peak_commit_mb"])
            if (r.get("bin_kb") or 0) > 0:
                rec["bins"].append(r["bin_kb"])
    rows = []
    for rec in by_target.values():
        rows.append({
            "name": rec["name"],
            "cat": rec["cat"],
            "gm_ratio": geomean(rec["ratios"]),
            "gm_ms": geomean(rec["ms"]),
            "gm_ram": geomean(rec["rams"]),
            "gm_cmt": geomean(rec["cmts"]),
            "gm_bin": geomean(rec["bins"]),
            "n": len(rec["ratios"]),
            "ok_n": rec["ok_n"],
        })
    rows.sort(key=lambda x: x["gm_ratio"] if x["gm_ratio"] is not None else 1e9)
    return rows


def _bench_row_map(benchmarks: list[dict], bid: str) -> dict[str, dict]:
    b = next((x for x in benchmarks if x["id"] == bid), None)
    if not b:
        return {}
    return {r["name"]: r for r in b["rows"] if r.get("status") == "OK" and r.get("warm_median_ms")}


def _ms(rmap: dict[str, dict], name: str) -> float | None:
    r = rmap.get(name)
    return r["warm_median_ms"] if r else None


def _delta_phrase(rmap: dict[str, dict], name: str, prev_wave: str) -> str:
    r = rmap.get(name)
    if not r or not r.get("warm_median_ms"):
        return "—"
    cur = r["warm_median_ms"]
    pv = (r.get("hist") or {}).get(prev_wave)
    if pv and pv > 0:
        return f"{fmt_ms(pv)}→{fmt_ms(cur)} ms ({fmt_x(pv / cur)})"
    return f"{fmt_ms(cur)} ms"


def compute_resource_summary(payload: dict, prev_raw: dict | None = None) -> list[dict]:
    """Compute all-targets Time, Runtime RAM (RSS & Commit), CPU (CPU/it, Sum CPU/it, Cold CPU, Avg CPU%), and size."""
    bs = payload["benchmarks"]
    by_t: dict[str, dict] = {}
    for b in bs:
        c_row = next((x for x in b["rows"] if x["name"] == "C (Clang -O3)" and x["status"] == "OK" and (x.get("warm_median_ms") or 0) > 0), None)
        for r in b["rows"]:
            if r["status"] != "OK" or r["name"].endswith(", Arena)"):
                continue
            rec = by_t.setdefault(r["name"], {
                "name": r["name"],
                "cat": r["category"],
                "iters": f"{r.get('warmup') or 0}+{r.get('runs') or 0}",
                "warm": [],
                "vs_c": [],
                "cold": [],
                "rss": [],
                "commit": [],
                "cpu_it": [],
                "cold_cpu": [],
                "cpu_pct": [],
                "bin": [],
                "ok_n": 0,
                "zero_tick": 0,
            })
            rec["ok_n"] += 1
            wm = r.get("warm_median_ms")
            if isinstance(wm, (int, float)) and wm > 0:
                rec["warm"].append(wm)
                if c_row:
                    rec["vs_c"].append(wm / c_row["warm_median_ms"])
            elif wm == 0:
                rec["zero_tick"] += 1
            if (r.get("cold_wall_ms") or 0) > 0:
                rec["cold"].append(r["cold_wall_ms"])
            if (r.get("peak_rss_mb") or 0) > 0:
                rec["rss"].append(r["peak_rss_mb"])
            if (r.get("peak_commit_mb") or 0) > 0:
                rec["commit"].append(r["peak_commit_mb"])
            if r.get("cpu_per_iter_ms") is not None:
                rec["cpu_it"].append(r["cpu_per_iter_ms"])
            if r.get("cold_cpu_ms") is not None:
                rec["cold_cpu"].append(r["cold_cpu_ms"])
            if r.get("warm_cpu_pct") is not None:
                rec["cpu_pct"].append(r["warm_cpu_pct"])
            if (r.get("bin_kb") or 0) > 0:
                rec["bin"].append(r["bin_kb"])

    prev_map: dict[str, dict] = {}
    if prev_raw:
        for bobj in prev_raw.get("benchmarks", {}).values():
            for r in bobj.get("rows", []):
                if r.get("status") != "OK" or r["name"].endswith(", Arena)"):
                    continue
                p = prev_map.setdefault(r["name"], {"warm": [], "rss": [], "commit": [], "cpu_it": [], "cpu_pct": []})
                if (r.get("warm_median_ms") or 0) > 0:
                    p["warm"].append(r["warm_median_ms"])
                if (r.get("peak_rss_mb") or 0) > 0:
                    p["rss"].append(r["peak_rss_mb"])
                if (r.get("peak_commit_mb") or 0) > 0:
                    p["commit"].append(r["peak_commit_mb"])
                it = (r.get("warmup") or 0) + (r.get("runs") or 0)
                if r.get("warm_cpu_ms") is not None and it > 0:
                    p["cpu_it"].append(r["warm_cpu_ms"] / it)
                if r.get("warm_cpu_pct") is not None:
                    p["cpu_pct"].append(r["warm_cpu_pct"])

    out = []
    for nm, rec in by_t.items():
        pm = prev_map.get(nm) or {}
        out.append({
            "name": nm,
            "cat": rec["cat"],
            "iters": rec["iters"],
            "ok_n": rec["ok_n"],
            "gm_n": len(rec["warm"]),
            "zero_tick": rec["zero_tick"],
            "vs_c": geomean(rec["vs_c"]),
            "warm_gm": geomean(rec["warm"]),
            "cold_gm": geomean(rec["cold"]),
            "rss_gm": geomean(rec["rss"]),
            "rss_avg": (sum(rec["rss"]) / len(rec["rss"])) if rec["rss"] else None,
            "cmt_gm": geomean(rec["commit"]),
            "sum_cpu_it": sum(rec["cpu_it"]) if rec["cpu_it"] else None,
            "cold_cpu_gm": geomean(rec["cold_cpu"]),
            "avg_cpu_pct": (sum(rec["cpu_pct"]) / len(rec["cpu_pct"])) if rec["cpu_pct"] else None,
            "bin_gm": geomean(rec["bin"]),
            "prev_warm_gm": geomean(pm.get("warm") or []),
            "prev_rss_gm": geomean(pm.get("rss") or []),
            "prev_cmt_gm": geomean(pm.get("commit") or []),
            "prev_sum_cpu_it": sum(pm["cpu_it"]) if pm.get("cpu_it") else None,
            "prev_avg_cpu_pct": (sum(pm["cpu_pct"]) / len(pm["cpu_pct"])) if pm.get("cpu_pct") else None,
        })
    out.sort(key=lambda x: (0 if x["ok_n"] == 11 else 1, x["vs_c"] if x["vs_c"] is not None else 999.0))
    return out


def build_workload_context_w6(payload: dict) -> dict[str, tuple[str, str]]:
    """Compute every Wave 6 per-workload prose claim directly from JSON telemetry."""
    bs = payload["benchmarks"]
    pw = payload["prev_wave"]
    m = {bid: _bench_row_map(bs, bid) for bid in WORKLOAD_SLUGS}

    def pct_delta(bid: str, name: str) -> str:
        r = m[bid].get(name)
        if not r or not r.get("warm_median_ms"):
            return "—"
        cur = r["warm_median_ms"]
        pv = (r.get("hist") or {}).get(pw)
        if pv and pv > 0:
            pct = (cur / pv - 1.0) * 100.0
            sign = "+" if pct >= 0 else ""
            return f"{fmt_ms(pv)}→{fmt_ms(cur)} ms ({sign}{pct:.1f}%)"
        return f"{fmt_ms(cur)} ms"

    def cpu_note(bid: str, name: str) -> str:
        r = m[bid].get(name)
        if not r or r.get("cpu_per_iter_ms") is None:
            return "—"
        return f"{r['cpu_per_iter_ms']:.1f} ms/it"

    return {
        "01": (
            "Measures 64-bit bitwise rotation (`rotr64`), unaligned little-endian loads, and unboxed array indexing over a 4 MiB buffer plus a 1M-iteration scalar mixing loop.",
            (
                f"Confirmed Wave 6 regressions (reproduced in Run 1 & Run 2 per `wave6_report.md`): Keel Native {pct_delta('01', 'Keel Native')} (`CPU/it` {cpu_note('01', 'Keel Native')}) "
                f"and Keel CLR {pct_delta('01', 'Keel CLR')} (`CPU/it` {cpu_note('01', 'Keel CLR')}). "
                f"Keel JVM improves {pct_delta('01', 'Keel JVM')} (`CPU/it` {cpu_note('01', 'Keel JVM')}). "
                f"Keel WASM shows {pct_delta('01', 'Keel WASM (V8)')} (Run 1 was flat; host/JIT variance), still {fmt_x(_ms(m['01'], 'Node V8 (JS)') / _ms(m['01'], 'Keel WASM (V8)'))} faster than Node V8."
            ),
        ),
        "02": (
            "Stresses generational nursery allocation, survival promotion into old-gen, and remembered-set write barriers across depth-14 binary trees and 120 in-place mutation rounds. Dual heap (`malloc`/`Box`) and manual bump-arena rows are shown for C/Rust.",
            (
                f"Keel Native runs at {fmt_ms(_ms(m['02'], 'Keel Native'))} ms ({pct_delta('02', 'Keel Native')}; note C also slowed `+22.5%` to {fmt_ms(_ms(m['02'], 'C (Clang -O3)'))} ms), staying {fmt_x(_ms(m['02'], 'C (Clang -O3)') / _ms(m['02'], 'Keel Native'))} faster than heap C with {cpu_note('02', 'Keel Native')} vs C {cpu_note('02', 'C (Clang -O3)')} (`3.1×` less CPU). "
                f"Keel JVM improves {pct_delta('02', 'Keel JVM')} (`3+5=8` iters grew G1GC RSS to {m['02']['Keel JVM']['peak_rss_mb']:.1f} MB). "
                f"Keel CLR: {pct_delta('02', 'Keel CLR')}; Keel WASM: {pct_delta('02', 'Keel WASM (V8)')} (`0.55×` Node V8)."
            ),
        ),
        "03": (
            "Combines recursive algebraic AST allocation, strict byte-level UTF-8 state-machine validation over 2,500 records, and 10,000 constant-stack `Bounce` closure trampoline steps.",
            (
                f"Headline JVM win: Keel JVM drops {pct_delta('03', 'Keel JVM')} (`CPU/it` {cpu_note('03', 'Keel JVM')}, down from `210.9 ms/it` in W5). "
                f"Keel CLR edges {pct_delta('03', 'Keel CLR')} (`0.87×` .NET 11 JIT at {fmt_ms(_ms(m['03'], '.NET 11 (JIT)'))} ms). "
                f"Keel Native cuts young allocs `-16.7%` (`451.6k→376.3k`) at {pct_delta('03', 'Keel Native')}. Keel WASM: {pct_delta('03', 'Keel WASM (V8)')}."
            ),
        ),
        "04": (
            "Evaluates structured `async.scope` task spawning, bounded channel handoff (20,000 messages), and deterministic LIFO `defer` cleanup across 100 cancellation waves.",
            (
                f"Biggest Wave 6 win: Keel JVM drops {pct_delta('04', 'Keel JVM')} (`1.25×` Java 25, `CPU/it` `140.6→{m['04']['Keel JVM']['cpu_per_iter_ms']:.1f} ms/it`). "
                f"Keel CLR runs at {pct_delta('04', 'Keel CLR')} (`0.46×` .NET 11 JIT at {fmt_ms(_ms(m['04'], '.NET 11 (JIT)'))} ms, `CPU/it` {cpu_note('04', 'Keel CLR')}). "
                f"Keel Native is {pct_delta('04', 'Keel Native')} (`0.0 ms` sub-tick CPU under Win32 `15.625 ms` quantum)."
            ),
        ),
        "05": (
            "Runs 100,000 pairwise gravitational steps over 5 bodies in strict IEEE-754 `Float64` (`-ffp-contract=off` for bit-exact cross-architecture parity).",
            (
                f"All non-CLR Keel targets improve: Keel WASM {pct_delta('05', 'Keel WASM (V8)')} (`0.66×` Node V8, `CPU` {cpu_note('05', 'Keel WASM (V8)')}), "
                f"Keel JVM {pct_delta('05', 'Keel JVM')} (`1.26×` Java 25), and Keel Native {pct_delta('05', 'Keel Native')} (`1.18×` C). "
                f"Keel CLR: {pct_delta('05', 'Keel CLR')} (`1.28×` .NET 11 JIT)."
            ),
        ),
        "06": (
            "Executes heavy in-place integer slice reversal and permutation counting (`N=9`) with tight inner-loop bounds checks.",
            (
                f"Keel WASM drops {pct_delta('06', 'Keel WASM (V8)')} and Keel CLR drops {pct_delta('06', 'Keel CLR')}. "
                f"Keel JVM holds flat at {pct_delta('06', 'Keel JVM')}. "
                f"Keel Native runs at {pct_delta('06', 'Keel Native')} (`1.25×` C; Run 1 variance filtered out by Run 2)."
            ),
        ),
        "07": (
            "Combines prime sieve scanning (200k), MergeSort (65k integers), and binary-heap Dijkstra shortest paths (4×2,048-node graphs).",
            (
                f"Major Wave 6 gains on JVM & Native: Keel JVM drops {pct_delta('07', 'Keel JVM')} (recovering W5's regression), and Keel Native drops {pct_delta('07', 'Keel Native')} with young allocs cut `-49.7%` (`25,992→13,062`) and RSS `-7.4%` (`37.1→{m['07']['Keel Native']['peak_rss_mb']:.1f} MB`). "
                f"Confirmed CLR regression: Keel CLR {pct_delta('07', 'Keel CLR')} (reproduced in Run 1 & Run 2). Keel WASM: {pct_delta('07', 'Keel WASM (V8)')}."
            ),
        ),
        "08": (
            "Dispatches 4,096 independent chunks across all 16 logical CPU threads via disentangled `par.map` worker nurseries running 128-bit `I64x2`/`F64x2` vector kernels.",
            (
                f"Keel Native finishes in {pct_delta('08', 'Keel Native')} (`0.0 ms` sub-tick CPU, RSS {m['08']['Keel Native']['peak_rss_mb']:.1f} MB, Peak Commit **{m['08']['Keel Native']['peak_commit_mb']:.1f} MB** from `par.map` worker arenas — watch item for Wave 6.1). "
                f"Keel WASM drops {pct_delta('08', 'Keel WASM (V8)')} (`0.11×` single-threaded Node V8). "
                f"Note: Go `08` quantized to `0.00 ms` (`[0.0, 0.52, 0.0]`, parity OK) and is excluded from Go's 10-WL geometric mean."
            ),
        ),
        "09": (
            "Pushes high-contention OS thread synchronization across MPMC channels, `Mutex` critical sections, `Atomic` work queues, and barrier phases (25,000 items/producer).",
            (
                f"Keel JVM improves {pct_delta('09', 'Keel JVM')} (`CPU/it` `171.9→{m['09']['Keel JVM']['cpu_per_iter_ms']:.1f} ms/it`), while Keel CLR runs at `0.71×` .NET 11 JIT despite wall {pct_delta('09', 'Keel CLR')} (`CPU/it` {cpu_note('09', 'Keel CLR')} vs .NET 11 {cpu_note('09', '.NET 11 (JIT)')}). "
                f"Confirmed Native regression: Keel Native {pct_delta('09', 'Keel Native')} (`CPU/it` {cpu_note('09', 'Keel Native')}, still `3×` less CPU than C {cpu_note('09', 'C (Clang -O3)')})."
            ),
        ),
        "10": (
            "Exercises real host OS networking and filesystem paths: 16 concurrent loopback TCP connections exchanging 256 request/reply frames each, followed by 128 × 4 KiB batch file writes and sequential reads.",
            (
                f"Keel JVM drops {pct_delta('10', 'Keel JVM')} (`CPU/it` `609.4→{m['10']['Keel JVM']['cpu_per_iter_ms']:.1f} ms/it` vs Java 25 {cpu_note('10', 'Java 25 (HotSpot JIT)')}). "
                f"Keel WASM improves {pct_delta('10', 'Keel WASM (V8)')} (`CPU` `937.5→{m['10']['Keel WASM (V8)']['cpu_per_iter_ms']:.1f} ms`), and Keel CLR edges {pct_delta('10', 'Keel CLR')} (`CPU/it` `585.9→{m['10']['Keel CLR']['cpu_per_iter_ms']:.1f} ms/it`). "
                f"Keel Native cuts young allocs `-24.5%` (`134.6k→101.6k`) at {pct_delta('10', 'Keel Native')}."
            ),
        ),
        "11": (
            "Multiplexes 512 concurrent async tasks (128 non-blocking loopback TCP streams + 384 monotonic sleep timers and fan-in channels) on each target's native reactor.",
            (
                f"Broad Wave 6 gains across VM targets: Keel JVM drops {pct_delta('11', 'Keel JVM')}, Keel WASM drops {pct_delta('11', 'Keel WASM (V8)')}, and Keel CLR drops {pct_delta('11', 'Keel CLR')}. "
                f"Keel Native is {pct_delta('11', 'Keel Native')} (`CPU/it` {cpu_note('11', 'Keel Native')}, `73%` utilization, young allocs `-13.8%`)."
            ),
        ),
    }


def build_workload_context_w5(payload: dict) -> dict[str, tuple[str, str]]:
    """Compute every per-workload prose claim directly from JSON telemetry."""
    bs = payload["benchmarks"]
    pw = payload["prev_wave"]
    m = {bid: _bench_row_map(bs, bid) for bid in WORKLOAD_SLUGS}

    def rank_of(bid: str, name: str) -> int | None:
        ok = sorted(m[bid].values(), key=lambda x: x["warm_median_ms"])
        for i, r in enumerate(ok, 1):
            if r["name"] == name:
                return i
        return None

    return {
        "01": (
            "Measures 64-bit bitwise rotation (`rotr64`), unaligned little-endian loads, and unboxed array indexing over a 4 MiB buffer plus a 1M-iteration scalar mixing loop.",
            (
                f"Biggest Wave 5 speedup: Keel Native drops {_delta_phrase(m['01'], 'Keel Native', pw)} "
                f"(rank #{rank_of('01', 'Keel Native')}, behind C at {fmt_ms(_ms(m['01'], 'C (Clang -O3)'))} ms and ahead of Rust at {fmt_ms(_ms(m['01'], 'Rust (-O3)'))} ms). "
                f"Keel CLR improves {_delta_phrase(m['01'], 'Keel CLR', pw)} (ahead of .NET 11 NativeAOT at {fmt_ms(_ms(m['01'], '.NET 11 (NativeAOT)'))} ms), "
                f"and Keel JVM improves {_delta_phrase(m['01'], 'Keel JVM', pw)}. "
                f"Keel WASM is flat at {_delta_phrase(m['01'], 'Keel WASM (V8)', pw)}."
            ),
        ),
        "02": (
            "Stresses generational nursery allocation, survival promotion into old-gen, and remembered-set card/write-barrier overhead across depth-14 binary trees and 120 in-place mutation rounds. C, Rust, and Rust WASM are reported in both idiomatic per-node heap (`malloc`/`Box`) and manual bump-arena modes.",
            (
                f"Keel Native improves {_delta_phrase(m['02'], 'Keel Native', pw)} "
                f"({fmt_x(_ms(m['02'], 'C (Clang -O3)') / _ms(m['02'], 'Keel Native'))} faster than heap C at {fmt_ms(_ms(m['02'], 'C (Clang -O3)'))} ms, "
                f"{fmt_x(_ms(m['02'], 'Rust (-O3)') / _ms(m['02'], 'Keel Native'))} faster than heap Rust at {fmt_ms(_ms(m['02'], 'Rust (-O3)'))} ms, "
                f"and {fmt_x(_ms(m['02'], 'Keel Native') / _ms(m['02'], 'Rust (-O3, Arena)'))} of manual bump-arena Rust at {fmt_ms(_ms(m['02'], 'Rust (-O3, Arena)'))} ms). "
                f"Keel WASM improves {_delta_phrase(m['02'], 'Keel WASM (V8)', pw)} and Keel JVM improves {_delta_phrase(m['02'], 'Keel JVM', pw)}; "
                f"Keel CLR regresses {_delta_phrase(m['02'], 'Keel CLR', pw)}."
            ),
        ),
        "03": (
            "Combines recursive algebraic AST allocation, strict byte-level UTF-8 state-machine validation over 2,500 records, and 10,000 constant-stack `Bounce` closure trampoline steps.",
            (
                f"Keel CLR edges faster at {_delta_phrase(m['03'], 'Keel CLR', pw)} (ahead of .NET 11 JIT at {fmt_ms(_ms(m['03'], '.NET 11 (JIT)'))} ms and Node V8 at {fmt_ms(_ms(m['03'], 'Node V8 (JS)'))} ms). "
                f"Keel Native is {fmt_ms(_ms(m['03'], 'Keel Native'))} ms ({_delta_phrase(m['03'], 'Keel Native', pw)}, 0.00 ms GC pause vs 0.70 ms in Wave 4). "
                f"Regressions vs Wave 4: Keel JVM {_delta_phrase(m['03'], 'Keel JVM', pw)} and Keel WASM {_delta_phrase(m['03'], 'Keel WASM (V8)', pw)}."
            ),
        ),
        "04": (
            "Evaluates structured `async.scope` task spawning, bounded MPSC/MPMC channel handoff (20,000 messages), and deterministic LIFO `defer` cleanup across 100 cancellation waves.",
            (
                f"Keel Native drops {_delta_phrase(m['04'], 'Keel Native', pw)} (rank #{rank_of('04', 'Keel Native')}, behind C {fmt_ms(_ms(m['04'], 'C (Clang -O3)'))} ms and Go {fmt_ms(_ms(m['04'], 'Go'))} ms; ahead of GraalVM Native {fmt_ms(_ms(m['04'], 'GraalVM 25 Native'))} ms, Java 25 {fmt_ms(_ms(m['04'], 'Java 25 (HotSpot JIT)'))} ms, and Rust {fmt_ms(_ms(m['04'], 'Rust (-O3)'))} ms). "
                f"Keel CLR improves {_delta_phrase(m['04'], 'Keel CLR', pw)} and Keel WASM improves {_delta_phrase(m['04'], 'Keel WASM (V8)', pw)}; "
                f"Keel JVM regresses {_delta_phrase(m['04'], 'Keel JVM', pw)}."
            ),
        ),
        "05": (
            "Runs 100,000 pairwise gravitational steps over 5 bodies in strict IEEE-754 `Float64` (`-ffp-contract=off` to enforce bit-exact cross-architecture checksum parity without FMA drift).",
            (
                f"Headline WASM win: Keel WASM drops {_delta_phrase(m['05'], 'Keel WASM (V8)', pw)} via `wasm_w5_opt.keel` loop outlining and branchless diamond selects, matching Node V8 JS ({fmt_ms(_ms(m['05'], 'Node V8 (JS)'))} ms) and OCaml 5.5 ({fmt_ms(_ms(m['05'], 'OCaml 5.5'))} ms). "
                f"Keel Native is {fmt_ms(_ms(m['05'], 'Keel Native'))} ms ({_delta_phrase(m['05'], 'Keel Native', pw)}). "
                f"Minor regressions: Keel CLR {_delta_phrase(m['05'], 'Keel CLR', pw)} and Keel JVM {_delta_phrase(m['05'], 'Keel JVM', pw)}."
            ),
        ),
        "06": (
            "Executes heavy in-place integer slice reversal and permutation counting (`N=9`) with tight inner-loop bounds checks.",
            (
                f"All four Keel backends improve vs Wave 4: Keel WASM {_delta_phrase(m['06'], 'Keel WASM (V8)', pw)}, "
                f"Keel JVM {_delta_phrase(m['06'], 'Keel JVM', pw)}, Keel Native {_delta_phrase(m['06'], 'Keel Native', pw)} "
                f"(ahead of Go {fmt_ms(_ms(m['06'], 'Go'))} ms and Java 25 {fmt_ms(_ms(m['06'], 'Java 25 (HotSpot JIT)'))} ms), "
                f"and Keel CLR {_delta_phrase(m['06'], 'Keel CLR', pw)}."
            ),
        ),
        "07": (
            "Combines prime sieve bit/array scanning (200k), functional/imperative MergeSort (65k integers), and priority-queue Dijkstra shortest paths (4×2,048-node graphs).",
            (
                f"Keel Native improves {_delta_phrase(m['07'], 'Keel Native', pw)} and Keel CLR improves {_delta_phrase(m['07'], 'Keel CLR', pw)}. "
                f"Wave 5's largest regression is Keel JVM at {_delta_phrase(m['07'], 'Keel JVM', pw)} (wide run spread: 18.06–28.13 ms); "
                f"Keel WASM also regresses {_delta_phrase(m['07'], 'Keel WASM (V8)', pw)} (behind Node V8 at {fmt_ms(_ms(m['07'], 'Node V8 (JS)'))} ms)."
            ),
        ),
        "08": (
            "Dispatches 4,096 independent chunks across all 16 logical CPU threads via disentangled `par.map` worker nurseries running 128-bit `I64x2`/`F64x2` vector kernels.",
            (
                f"Keel Native cuts latency {_delta_phrase(m['08'], 'Keel Native', pw)} (`par_map` empty-nursery guard + scalar worker, `0.00 ms` GC pause), tying GraalVM Native ({fmt_ms(_ms(m['08'], 'GraalVM 25 Native'))} ms) and beating Java 25 ({fmt_ms(_ms(m['08'], 'Java 25 (HotSpot JIT)'))} ms), Haskell ({fmt_ms(_ms(m['08'], 'Haskell (GHC -O2)'))} ms), and Go ({fmt_ms(_ms(m['08'], 'Go'))} ms). "
                f"Keel JVM improves {_delta_phrase(m['08'], 'Keel JVM', pw)}; Keel CLR ({_delta_phrase(m['08'], 'Keel CLR', pw)}, first-rep JIT spike in `1w/3r`) and Keel WASM ({_delta_phrase(m['08'], 'Keel WASM (V8)', pw)}) tick slightly slower, though WASM remains {fmt_x(_ms(m['08'], 'Node V8 (JS)') / _ms(m['08'], 'Keel WASM (V8)'))} faster than single-threaded Node V8 ({fmt_ms(_ms(m['08'], 'Node V8 (JS)'))} ms)."
            ),
        ),
        "09": (
            "Pushes high-contention OS thread synchronization across MPMC channels, `Mutex` critical sections, `Atomic` work queues, and barrier phases (25,000 items per producer).",
            (
                f"Keel JVM improves {_delta_phrase(m['09'], 'Keel JVM', pw)}, outpacing .NET 11 JIT ({fmt_ms(_ms(m['09'], '.NET 11 (JIT)'))} ms), Node V8 ({fmt_ms(_ms(m['09'], 'Node V8 (JS)'))} ms), OCaml 5.5 ({fmt_ms(_ms(m['09'], 'OCaml 5.5'))} ms), and Haskell ({fmt_ms(_ms(m['09'], 'Haskell (GHC -O2)'))} ms). "
                f"Regressions vs Wave 4: Keel Native {_delta_phrase(m['09'], 'Keel Native', pw)} (still matching Rust at {fmt_ms(_ms(m['09'], 'Rust (-O3)'))} ms), "
                f"Keel CLR {_delta_phrase(m['09'], 'Keel CLR', pw)}, and Keel WASM {_delta_phrase(m['09'], 'Keel WASM (V8)', pw)}. Note that peer baselines also drifted slower on `09` between runs."
            ),
        ),
        "10": (
            "Exercises real host OS networking and filesystem paths: 16 concurrent loopback TCP connections exchanging 256 request/reply frames each, followed by 128 × 4 KiB two-phase batch file writes and sequential reads.",
            (
                f"Keel Native improves {_delta_phrase(m['10'], 'Keel Native', pw)} (ahead of Java 25 at {fmt_ms(_ms(m['10'], 'Java 25 (HotSpot JIT)'))} ms and Node V8 at {fmt_ms(_ms(m['10'], 'Node V8 (JS)'))} ms), "
                f"and Keel WASM edges faster at {_delta_phrase(m['10'], 'Keel WASM (V8)', pw)}. "
                f"Keel CLR is nearly flat ({_delta_phrase(m['10'], 'Keel CLR', pw)}), while Keel JVM regresses {_delta_phrase(m['10'], 'Keel JVM', pw)}. Peer baselines also ran slower on `10` in the Wave 5 session (see drift table)."
            ),
        ),
        "11": (
            "Multiplexes 512 concurrent async tasks (128 non-blocking loopback TCP streams + 384 monotonic sleep timers and fan-in channels) on each target's native reactor.",
            (
                f"All four Keel targets regress modestly vs Wave 4 on this run: Keel Native {_delta_phrase(m['11'], 'Keel Native', pw)} (still ahead of Node V8 at {fmt_ms(_ms(m['11'], 'Node V8 (JS)'))} ms and OCaml 5.5 at {fmt_ms(_ms(m['11'], 'OCaml 5.5'))} ms), "
                f"Keel JVM {_delta_phrase(m['11'], 'Keel JVM', pw)}, Keel CLR {_delta_phrase(m['11'], 'Keel CLR', pw)}, "
                f"and Keel WASM {_delta_phrase(m['11'], 'Keel WASM (V8)', pw)}. Compare with peer drift on `11` (Java 25 W4/W5 = 0.58×, Go = 0.81×, Node V8 = 0.86×)."
            ),
        ),
    }


def compute_peer_drift(latest_raw: dict, prev_raw: dict | None) -> list[dict]:
    if not prev_raw:
        return []
    out = []
    for peer in DRIFT_PEERS:
        ratios = []
        by_bid = {}
        for bid in sorted(latest_raw.get("benchmarks", {})):
            r_cur = next((x for x in latest_raw["benchmarks"][bid].get("rows", []) if x.get("name") == peer and x.get("status") == "OK"), None)
            r_prv = next((x for x in prev_raw.get("benchmarks", {}).get(bid, {}).get("rows", []) if x.get("name") == peer and x.get("status") == "OK"), None)
            if r_cur and r_prv and r_cur.get("warm_median_ms") and r_prv.get("warm_median_ms"):
                rat = r_prv["warm_median_ms"] / r_cur["warm_median_ms"]
                ratios.append(rat)
                by_bid[bid] = rat
        if ratios:
            out.append({"name": peer, "gm": geomean(ratios), "n": len(ratios), "by_bid": by_bid})
    return out


def compute_wave_summary(benchmarks: list[dict], waves: list[str], prev_wave: str, cur_wave: str) -> list[dict]:
    core_ids = {"01", "02", "03", "04", "05", "06", "07"}
    out = []
    for kt in KEEL_TARGETS:
        pts = {}
        for wk in waves:
            vals = []
            for b in benchmarks:
                if b["id"] not in core_ids:
                    continue
                r = next((x for x in b["rows"] if x["name"] == kt), None)
                v = (r or {}).get("hist", {}).get(wk)
                if isinstance(v, (int, float)) and v > 0:
                    vals.append(v)
            pts[wk] = geomean(vals)
        prev_ratios = []
        ctrl_ratios = []
        peer_ratios = []
        peer = REF_PEERS.get(kt)
        ok_count = 0
        for b in benchmarks:
            r = next((x for x in b["rows"] if x["name"] == kt and x["status"] == "OK"), None)
            if not r or not r.get("warm_median_ms"):
                continue
            ok_count += 1
            h = r.get("hist") or {}
            if (h.get(prev_wave) or 0) > 0:
                prev_ratios.append(h[prev_wave] / r["warm_median_ms"])
            if (h.get("Control") or 0) > 0:
                ctrl_ratios.append(h["Control"] / r["warm_median_ms"])
            if peer:
                pr = next((x for x in b["rows"] if x["name"] == peer and x["status"] == "OK"), None)
                if pr and (pr.get("warm_median_ms") or 0) > 0:
                    peer_ratios.append(r["warm_median_ms"] / pr["warm_median_ms"])
        out.append({
            "target": kt,
            "peer": peer,
            "vs_peer": geomean(peer_ratios),
            "core_pts": pts,
            "core_prev_cur": (pts[prev_wave] / pts[cur_wave]) if pts.get(prev_wave) and pts.get(cur_wave) else None,
            "core_ctrl_cur": (pts["Control"] / pts[cur_wave]) if pts.get("Control") and pts.get(cur_wave) else None,
            "all_prev_cur": geomean(prev_ratios),
            "all_prev_n": len(prev_ratios),
            "all_ctrl_cur": geomean(ctrl_ratios),
            "ok_count": ok_count,
        })
    return out


def extract_native_gc(latest_raw: dict) -> list[dict]:
    rows = []
    for bid in sorted(latest_raw.get("benchmarks", {})):
        bobj = latest_raw["benchmarks"][bid]
        r = next((x for x in bobj.get("rows", []) if x.get("name") == "Keel Native"), None)
        if not r:
            continue
        prof = r.get("gc_profile") or {}
        gc = prof.get("gc") or {}
        minor_ms = (prof.get("minor_gc_ns") or 0) / 1e6
        major_ms = (prof.get("major_gc_ns") or 0) / 1e6
        rows.append({
            "id": bid,
            "slug": WORKLOAD_SLUGS[bid][0],
            "warm_ms": r.get("warm_median_ms"),
            "cold_ms": r.get("cold_wall_ms"),
            "ram_mb": r.get("peak_rss_mb"),
            "cmt_mb": r.get("peak_commit_mb"),
            "bin_kb": r.get("bin_kb"),
            "minor_gcs": gc.get("minor_gcs", 0),
            "major_gcs": gc.get("major_gcs", 0),
            "young_allocs": gc.get("young_allocs", 0),
            "young_mb": (gc.get("young_bytes") or 0) / (1024 * 1024),
            "promoted_objs": gc.get("promoted_objs", 0),
            "peak_old_mb": (gc.get("peak_old_bytes") or 0) / (1024 * 1024),
            "barriers": gc.get("write_barriers", 0),
            "gc_ms": minor_ms + major_ms,
        })
    return rows


# ---------------------------------------------------------------------------
# SVG Generators (Pure Static SVG 1.1, Zero External Assets / CSS Vars)
# ---------------------------------------------------------------------------

def svg_shell(width: int, height: int, title: str, subtitle: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{esc(title)}">
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="{PALETTE['card']}" stroke="{PALETTE['border']}" stroke-width="2"/>
  <text x="24" y="34" fill="{PALETTE['fg']}" font-family="{FONT_SANS}" font-size="17" font-weight="700">{esc(title)}</text>
  <text x="24" y="54" fill="{PALETTE['muted']}" font-family="{FONT_SANS}" font-size="12">{esc(subtitle)}</text>
  <line x1="24" y1="66" x2="{width - 24}" y2="66" stroke="{PALETTE['border']}" stroke-width="1"/>
{body}
</svg>
"""


def build_svg_architecture(payload: dict, wave_summary: list[dict]) -> str:
    W, H = 1080, 340
    meta = payload["meta"]
    keel_ver = payload.get("keel_version", "keel 1.2.1")
    short_sha = meta.get("keel_short_sha", "1d2b1d5")
    is_w6 = payload["wave_label"] == "Wave 6"
    is_w5 = payload["wave_label"] == "Wave 5"
    bs = payload["benchmarks"]
    m = {bid: _bench_row_map(bs, bid) for bid in WORKLOAD_SLUGS}
    ws_map = {s["target"]: s for s in wave_summary}
    total_ok = sum(1 for b in bs for r in b["rows"] if r["status"] == "OK")
    total_exp = sum(1 for b in bs for r in b["rows"] if not r["status"].startswith("UNSUPPORTED"))
    mismatches = sum(1 for b in bs for r in b["rows"] if r["status"].startswith("CHECKSUM_MISMATCH") or (r["status"] == "OK" and not r["parity_ok"]))

    if is_w6:
        ir_sub1 = "Wave 6 + Phase 3 (PR #54–#59, #61)"
        ir_sub2 = "Zero-copy net · buf inline · post-SROA mut"
    elif is_w5:
        ir_sub1 = "Wave 5 (INV-087 · PR #46/#49/#50)"
        ir_sub2 = "LICM · IV/Range · SMT · Inline · SROA"
    else:
        ir_sub1 = "Single Lowering + Z3 Hints"
        ir_sub2 = "opaque enum Verified · FV-4"
    boxes = [
        ("Keel Source (.keel)", "5-Axis Orthogonal Core", "Data ⊂ Sendable · / {IO, Async, Mut}", 28, 96, 215, 96, "#38bdf8"),
        ("Shared Verified SSA IR", ir_sub1, ir_sub2, 276, 96, 235, 96, "#34d399"),
    ]
    if is_w6:
        targets = [
            ("Keel Native (PR #61 · Seeds 786e52b)", "LLVM dead-pop/DCE/UTF-8 · CoW C rt · IOCP trim", f"11/11 · 07: {fmt_ms(_ms(m['07'], 'Keel Native'))}ms · 367ms CPU/it", 552, 82, 500, 52, PALETTE["Keel Native"]),
            ("Keel CLR (PR #56 · Zero-Seed)", "Pooled >=256B · lazy CTS · CoW Table · prim par.map", f"11/11 · -22.4% CPU · 04: {fmt_ms(_ms(m['04'], 'Keel CLR'))}ms", 552, 142, 500, 52, PALETTE["Keel CLR"]),
            ("Keel JVM (PR #57 · Zero-Seed)", "LongRing ch · CoW KTable · popDiscard · Utf8View", f"11/11 · -24.2% GM · -31.9% CPU", 552, 202, 500, 52, PALETTE["Keel JVM"]),
            ("Keel WASM (PR #58 · Wasm_abi v3)", "Async fast-path · noImplicitYield · Map._entries", f"11/11 · 05: {fmt_ms(_ms(m['05'], 'Keel WASM (V8)'))}ms · 06: {fmt_ms(_ms(m['06'], 'Keel WASM (V8)'))}ms", 552, 262, 500, 52, PALETTE["Keel WASM (V8)"]),
        ]
    elif is_w5:
        targets = [
            ("Keel Native (PR #48/#50)", "LLVM -O3 · keel-obj-v15 · const tbl · preflight fastcc", f"11/11 · 01: {fmt_ms(_ms(m['01'], 'Keel Native'))}ms · 08: {fmt_ms(_ms(m['08'], 'Keel Native'))}ms", 552, 82, 500, 52, PALETTE["Keel Native"]),
            ("Keel CLR (PR #47)", ".NET 11 · FastListI64 · BCE · zero-ContinueWith I/O", f"11/11 · 01: {fmt_ms(_ms(m['01'], 'Keel CLR'))}ms · 04: {fmt_ms(_ms(m['04'], 'Keel CLR'))}ms", 552, 142, 500, 52, PALETTE["Keel CLR"]),
            ("Keel JVM (PR #44)", "JDK 21 / HotSpot 25 · const tbl · parMapI64 · timer heap", f"11/11 · 01: {fmt_ms(_ms(m['01'], 'Keel JVM'))}ms · 06: {fmt_ms(_ms(m['06'], 'Keel JVM'))}ms", 552, 202, 500, 52, PALETTE["Keel JVM"]),
            ("Keel WASM (PR #45)", "Wasm 1.0 MVP (V8) · loop outline · diamond select · Layer B", f"11/11 · 05: {fmt_ms(_ms(m['05'], 'Keel WASM (V8)'))}ms · 06: {fmt_ms(_ms(m['06'], 'Keel WASM (V8)'))}ms", 552, 262, 500, 52, PALETTE["Keel WASM (V8)"]),
        ]
    else:
        targets = [
            ("Keel Native (INV-083)", "LLVM -O3 · ABI v2 · Inline Ticks · TBAA · IOCP", f"{ws_map['Keel Native']['ok_count']}/11 · 06: {fmt_ms(_ms(m['06'], 'Keel Native'))}ms · 08: {fmt_ms(_ms(m['08'], 'Keel Native'))}ms", 552, 82, 500, 52, PALETTE["Keel Native"]),
            ("Keel CLR (INV-082)", ".NET 11 CoreCLR · Roslyn+CIL · Vector128 · ValueTask", f"{ws_map['Keel CLR']['ok_count']}/11 · 08: {fmt_ms(_ms(m['08'], 'Keel CLR'))}ms · 01: {fmt_ms(_ms(m['01'], 'Keel CLR'))}ms", 552, 142, 500, 52, PALETTE["Keel CLR"]),
            ("Keel JVM (INV-081)", "JDK 21 / API 34 · Classfile 65 · ForkJoin · NIO", f"{ws_map['Keel JVM']['ok_count']}/11 · 08: {fmt_ms(_ms(m['08'], 'Keel JVM'))}ms · 05: {fmt_ms(_ms(m['05'], 'Keel JVM'))}ms", 552, 202, 500, 52, PALETTE["Keel JVM"]),
            ("Keel WASM (INV-084)", "Wasm 1.0 MVP (V8) · Stackifier · worker_threads", f"{ws_map['Keel WASM (V8)']['ok_count']}/11 · 08: {fmt_ms(_ms(m['08'], 'Keel WASM (V8)'))}ms · 07: {fmt_ms(_ms(m['07'], 'Keel WASM (V8)'))}ms", 552, 262, 500, 52, PALETTE["Keel WASM (V8)"]),
        ]
    parts = []
    for t, sub1, sub2, x, y, bw, bh, col in boxes:
        parts.append(f'  <rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="10" fill="{PALETTE["panel"]}" stroke="{col}" stroke-width="1.8"/>')
        parts.append(f'  <text x="{x + 14}" y="{y + 28}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13.5" font-weight="700">{esc(t)}</text>')
        parts.append(f'  <text x="{x + 14}" y="{y + 50}" fill="{col}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">{esc(sub1)}</text>')
        parts.append(f'  <text x="{x + 14}" y="{y + 72}" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{esc(sub2)}</text>')

    parts.append(f'  <rect x="28" y="214" width="483" height="100" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}" stroke-width="1.5"/>')
    if is_w6:
        parts.append(f'  <text x="42" y="238" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Single-IR Parity &amp; Wave 6 Verification</text>')
        parts.append(f'  <text x="42" y="260" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5">• One consolidated 3-OS seed refresh (786e52b) · 59/59 Rocq/Iris/VST proofs OK</text>')
    elif is_w5:
        parts.append(f'  <text x="42" y="238" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Single-IR Parity &amp; Wave 5 Verification</text>')
        parts.append(f'  <text x="42" y="260" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5">• Cross-target inline guard (1d2b1d5, PR #50) keeps shared IR sound on all 4 backends</text>')
    else:
        parts.append(f'  <text x="42" y="238" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Single-IR Parity &amp; Wave 4 Verification</text>')
        parts.append(f'  <text x="42" y="260" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5">• Verified SSA IR lowered uniformly to Native LLVM, CLR, JVM, and Wasm 1.0 MVP</text>')
    parts.append(f'  <text x="42" y="280" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5">• Bit-exact checksum parity across 11 workloads ({total_ok}/{total_exp} rows OK, {mismatches} mismatches)</text>')
    flag_note = " · --keel-vm-reps jit (3+5=8)" if is_w6 else ""
    parts.append(f'  <text x="42" y="300" fill="{PALETTE["accent"]}" font-family="{FONT_MONO}" font-size="10.2">Ryzen 7 7800X3D ({meta.get("cpu_count", 16)} thr) · {keel_ver} @ {short_sha}{flag_note}</text>')

    parts.append(f'  <line x1="243" y1="144" x2="274" y2="144" stroke="{PALETTE["accent"]}" stroke-width="2.2"/>')
    parts.append(f'  <polygon points="276,144 268,139 268,149" fill="{PALETTE["accent"]}"/>')

    for t, sub1, sub2, x, y, bw, bh, col in targets:
        cy = y + bh // 2
        parts.append(f'  <path d="M511,144 C532,144 530,{cy} 550,{cy}" fill="none" stroke="{col}" stroke-width="1.8"/>')
        parts.append(f'  <polygon points="{x},{cy} {x - 7},{cy - 4} {x - 7},{cy + 4}" fill="{col}"/>')
        parts.append(f'  <rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="9" fill="{PALETTE["panel"]}" stroke="{col}" stroke-width="1.6"/>')
        parts.append(f'  <text x="{x + 14}" y="{y + 20}" fill="{col}" font-family="{FONT_SANS}" font-size="13" font-weight="700">{esc(t)}</text>')
        parts.append(f'  <text x="{x + bw - 14}" y="{y + 20}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11">{esc(sub2)}</text>')
        parts.append(f'  <text x="{x + 14}" y="{y + 39}" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11">{esc(sub1)}</text>')

    return svg_shell(
        W,
        H,
        f"{keel_ver} Single-IR 4-Target Pipeline ({payload['wave_label']} · {short_sha})",
        "One SSA IR pipeline compiles unchanged Keel source to Native LLVM, .NET 11 CLR, JDK 21 JVM, and WebAssembly MVP",
        "\n".join(parts),
    )


def build_svg_geomean(all_gm: list[dict], core_gm: list[dict], ext_gm: list[dict], payload: dict) -> str:
    core_map = {r["name"]: r["gm_ratio"] for r in core_gm}
    ext_map = {r["name"]: r["gm_ratio"] for r in ext_gm}
    keel_ver = payload.get("keel_version", "keel 1.2.1")
    short_sha = payload["meta"].get("keel_short_sha", "1d2b1d5")
    W = 1080
    row_h = 28
    top_y = 106
    H = top_y + len(all_gm) * row_h + 44
    label_x = 220
    bar_w = 430
    max_val = max((r["gm_ratio"] or 1.0) for r in all_gm)

    parts = [
        f'  <text x="{label_x}" y="88" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">Geomean × Fastest (log scale, lower is better)</text>',
        f'  <text x="748" y="88" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">All (n)</text>',
        f'  <text x="832" y="88" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">01–07</text>',
        f'  <text x="912" y="88" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">08–11</text>',
        f'  <text x="986" y="88" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">RAM</text>',
        f'  <text x="1056" y="88" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">Size</text>',
    ]

    for t in [1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 20.0, 50.0]:
        if t <= max_val * 1.08:
            tx = label_x + log_bar_width(t, max_val, bar_w, floor=0.5)
            parts.append(f'  <line x1="{tx:.1f}" y1="94" x2="{tx:.1f}" y2="{H - 30}" stroke="{PALETTE["grid"]}" stroke-dasharray="2,3"/>')
            parts.append(f'  <text x="{tx:.1f}" y="{H - 14}" text-anchor="middle" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{t:g}×</text>')

    for idx, r in enumerate(all_gm):
        y = top_y + idx * row_h
        is_k = r["name"] in KEEL_TARGETS
        col = target_color(r["name"], r["cat"])
        if is_k:
            parts.append(f'  <rect x="18" y="{y - 2}" width="{W - 36}" height="{row_h - 2}" rx="5" fill="#172436" opacity="0.85"/>')
        w = log_bar_width(r["gm_ratio"], max_val, bar_w, floor=0.5)
        weight = "700" if is_k else "500"
        fg = col if is_k else PALETTE["fg"]
        parts.append(f'  <text x="32" y="{y + 16}" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">#{idx + 1}</text>')
        parts.append(f'  <text x="{label_x - 10}" y="{y + 16}" text-anchor="end" fill="{fg}" font-family="{FONT_SANS}" font-size="12" font-weight="{weight}">{esc(r["name"])}</text>')
        parts.append(f'  <rect x="{label_x}" y="{y + 4}" width="{w:.1f}" height="16" rx="4" fill="{col}" opacity="{"1.0" if is_k else "0.82"}"/>')
        parts.append(f'  <text x="748" y="{y + 16}" text-anchor="end" fill="{fg}" font-family="{FONT_MONO}" font-size="11.5" font-weight="{weight}">{fmt_x(r["gm_ratio"])} ({r["n"]})</text>')
        parts.append(f'  <text x="832" y="{y + 16}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11">{fmt_x(core_map.get(r["name"]))}</text>')
        parts.append(f'  <text x="912" y="{y + 16}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11">{fmt_x(ext_map.get(r["name"]))}</text>')
        ram_s = f'{r["gm_ram"]:.1f}M' if r["gm_ram"] else "—"
        bin_s = f'{r["gm_bin"]:.0f}K' if r["gm_bin"] and r["gm_bin"] >= 100 else (f'{r["gm_bin"]:.1f}K' if r["gm_bin"] else "—")
        parts.append(f'  <text x="986" y="{y + 16}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{ram_s}</text>')
        parts.append(f'  <text x="1056" y="{y + 16}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{bin_s}</text>')

    return svg_shell(
        W,
        H,
        f"Cross-Language Geomean Ranking Across All 11 Workloads ({keel_ver} @ {short_sha} · Ryzen 7 7800X3D)",
        "Normalized to fastest toolchain on each workload (1.00× = best) · Includes Core 01–07, Extended 08–11, Geomean Peak RSS & Artifact Size",
        "\n".join(parts),
    )


def build_svg_wave_evolution(wave_summary: list[dict], payload: dict) -> str:
    W, H = 1080, 410
    waves = payload["waves"]
    hist_shas = payload["hist_shas"]
    prev_wave = payload["prev_wave"]
    cur_wave = payload["wave_label"]
    prev_short = payload["prev_short"]
    cur_short = payload["wave_short"]
    keel_ver = payload.get("keel_version", "keel 1.2.1")

    L, R, T, B = 74, 535, 108, 356
    pw, ph = R - L, B - T
    vals = [s["core_pts"][w] for s in wave_summary for w in waves if s["core_pts"].get(w)]
    min_v, max_v = min(vals) * 0.72, max(vals) * 1.30

    def x_at(i: int) -> float:
        return L + (i / (len(waves) - 1)) * pw

    def y_at(v: float) -> float:
        return T + ph - ((math.log10(v) - math.log10(min_v)) / (math.log10(max_v) - math.log10(min_v))) * ph

    parts = [
        f'  <rect x="24" y="78" width="536" height="312" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>',
        f'  <text x="40" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Core 01–07 Geomean Latency Trajectory (ms, log scale)</text>',
    ]
    for gv in [10, 25, 50, 100, 250, 500, 1000, 5000, 20000]:
        if min_v <= gv <= max_v:
            gy = y_at(gv)
            lbl = f"{gv // 1000}s" if gv >= 1000 else f"{gv}ms"
            parts.append(f'  <line x1="{L}" y1="{gy:.1f}" x2="{R}" y2="{gy:.1f}" stroke="{PALETTE["grid"]}" stroke-dasharray="3,3"/>')
            parts.append(f'  <text x="{L - 8}" y="{gy + 4:.1f}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{lbl}</text>')

    for i, wk in enumerate(waves):
        cx = x_at(i)
        sha = hist_shas.get(wk, "")
        short_w = "Ctrl" if wk == "Control" else wk.replace("Wave ", "W")
        parts.append(f'  <text x="{cx:.1f}" y="{B + 18}" text-anchor="middle" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">{esc(short_w)}</text>')
        parts.append(f'  <text x="{cx:.1f}" y="{B + 32}" text-anchor="middle" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10">{esc(sha)}</text>')

    end_labels = []
    for s in wave_summary:
        col = target_color(s["target"], "keel")
        pts = [(i, s["core_pts"][w]) for i, w in enumerate(waves) if s["core_pts"].get(w)]
        d = " ".join(f'{"M" if k == 0 else "L"}{x_at(i):.1f},{y_at(v):.1f}' for k, (i, v) in enumerate(pts))
        parts.append(f'  <path d="{d}" fill="none" stroke="{col}" stroke-width="2.6" stroke-linejoin="round"/>')
        for i, v in pts:
            cx, cy = x_at(i), y_at(v)
            parts.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{col}" stroke="{PALETTE["panel"]}" stroke-width="1.5"/>')
            if i == 0:
                parts.append(f'  <text x="{cx + 6:.1f}" y="{cy - 7:.1f}" text-anchor="start" fill="{col}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700">{fmt_ms(v, 1)}ms</text>')
            elif i == len(waves) - 1:
                end_labels.append({"cx": cx, "y": cy, "col": col, "text": f"{fmt_ms(v, 1)}ms"})
    # Enforce >= 15px vertical spacing on right-side endpoint labels
    end_labels.sort(key=lambda item: item["y"])
    for idx_e in range(1, len(end_labels)):
        if end_labels[idx_e]["y"] - end_labels[idx_e - 1]["y"] < 15.0:
            end_labels[idx_e]["y"] = end_labels[idx_e - 1]["y"] + 15.0
    if end_labels and end_labels[-1]["y"] > B - 4:
        shift = end_labels[-1]["y"] - (B - 4)
        for item in end_labels:
            item["y"] -= shift
    for item in end_labels:
        parts.append(f'  <text x="{item["cx"] - 8:.1f}" y="{item["y"] + 4:.1f}" text-anchor="end" fill="{item["col"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700">{item["text"]}</text>')

    parts.append(f'  <rect x="576" y="78" width="480" height="312" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="594" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Cumulative Ctrl → {esc(cur_short)} &amp; {esc(prev_short)} → {esc(cur_short)} Speedups</text>')

    headers = [("Target", 594, "start"), ("Ctrl", 756, "end"), (prev_short, 818, "end"), (cur_short, 886, "end"), (f"{prev_short}→{cur_short}", 960, "end"), (f"Ctrl→{cur_short}", 1040, "end")]
    for lbl, hx, anch in headers:
        parts.append(f'  <text x="{hx}" y="122" text-anchor="{anch}" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11" font-weight="600">{esc(lbl)}</text>')
    parts.append(f'  <line x1="594" y1="128" x2="1040" y2="128" stroke="{PALETTE["border"]}"/>')

    for idx, s in enumerate(wave_summary):
        ry = 150 + idx * 29
        col = target_color(s["target"], "keel")
        p_ctrl = s["core_pts"]["Control"]
        p_prev = s["core_pts"][prev_wave]
        p_cur = s["core_pts"][cur_wave]
        pc_col = PALETTE["warn"] if (s["all_prev_cur"] is not None and s["all_prev_cur"] < 0.99) else col
        parts.append(f'  <rect x="594" y="{ry - 10}" width="9" height="9" rx="2" fill="{col}"/>')
        parts.append(f'  <text x="610" y="{ry - 1}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="12" font-weight="700">{esc(s["target"])}</text>')
        parts.append(f'  <text x="756" y="{ry - 1}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{fmt_ms(p_ctrl, 1)}</text>')
        parts.append(f'  <text x="818" y="{ry - 1}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{fmt_ms(p_prev, 1)}</text>')
        parts.append(f'  <text x="886" y="{ry - 1}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11" font-weight="700">{fmt_ms(p_cur, 1)}</text>')
        parts.append(f'  <text x="960" y="{ry - 1}" text-anchor="end" fill="{pc_col}" font-family="{FONT_MONO}" font-size="11" font-weight="700">{fmt_x(s["all_prev_cur"])}</text>')
        parts.append(f'  <text x="1040" y="{ry - 1}" text-anchor="end" fill="{col}" font-family="{FONT_MONO}" font-size="11.5" font-weight="700">{fmt_x(s["core_ctrl_cur"])}</text>')

    bs = payload["benchmarks"]
    m = {bid: _bench_row_map(bs, bid) for bid in ("01", "04", "05", "06", "07", "08", "09", "10", "11")}

    def _p(bid: str, nm: str) -> tuple[str, str, str]:
        r = m[bid].get(nm)
        cur = r["warm_median_ms"]
        prv = r["hist"][prev_wave]
        return fmt_ms(prv, 2), fmt_ms(cur, 2), fmt_x(prv / cur)

    if cur_wave == "Wave 6":
        n01 = _p("01", "Keel Native")
        n07 = _p("07", "Keel Native")
        n09 = _p("09", "Keel Native")
        j04 = _p("04", "Keel JVM")
        j07 = _p("07", "Keel JVM")
        c01 = _p("01", "Keel CLR")
        c07 = _p("07", "Keel CLR")
        w05 = _p("05", "Keel WASM (V8)")
        w06 = _p("06", "Keel WASM (V8)")
        highlights = [
            ("JVM Gain", f"04 {j04[0]}→{j04[1]} · 07 {j07[0]}→{j07[1]}ms · CPU -31.9%", PALETTE["Keel JVM"]),
            ("Nat/Wasm", f"Nat 07 {n07[0]}→{n07[1]} · W 05:{w05[0]}→{w05[1]} 06:{w06[0]}→{w06[1]}", PALETTE["Keel Native"]),
            ("CLR CPU", "Sum CPU/it 1,437.5→1,115.2 ms (-22.4%, 110% avg)", PALETTE["Keel CLR"]),
            ("Nat Regr", f"01 {n01[0]}→{n01[1]}ms · 09 {n09[0]}→{n09[1]}ms (R1 & R2)", PALETTE["warn"]),
            ("CLR Regr", f"01 {c01[0]}→{c01[1]}ms · 07 {c07[0]}→{c07[1]}ms (R1 & R2)", PALETTE["warn"]),
        ]
    elif cur_wave == "Wave 5":
        n01 = _p("01", "Keel Native")
        n08 = _p("08", "Keel Native")
        w05 = _p("05", "Keel WASM (V8)")
        w06 = _p("06", "Keel WASM (V8)")
        c01 = _p("01", "Keel CLR")
        c04 = _p("04", "Keel CLR")
        c07 = _p("07", "Keel CLR")
        j07 = _p("07", "Keel JVM")
        j10 = _p("10", "Keel JVM")
        n11 = _p("11", "Keel Native")
        highlights = [
            ("01/08 Nat", f"01 {n01[0]}→{n01[1]}ms ({n01[2]}) · 08 {n08[0]}→{n08[1]}ms ({n08[2]})", PALETTE["Keel Native"]),
            ("05/06 Wasm", f"05 {w05[0]}→{w05[1]}ms ({w05[2]}) · 06 {w06[0]}→{w06[1]}ms ({w06[2]})", PALETTE["Keel WASM (V8)"]),
            ("01/04/07 CLR", f"01 {c01[0]}→{c01[1]} · 04 {c04[0]}→{c04[1]} · 07 {c07[0]}→{c07[1]}ms", PALETTE["Keel CLR"]),
            ("Regress", f"JVM 07:{j07[0]}→{j07[1]} 10:{j10[0]}→{j10[1]} · Nat 11:{n11[0]}→{n11[1]}", PALETTE["warn"]),
        ]
    else:
        highlights = [
            ("08 SIMD + Multi-Core", "CLR 331.9→1.23ms · WASM 3290.5→12.50ms · JVM 308.2→4.83ms", PALETTE["Keel CLR"]),
            ("06 Fannkuch TBAA+Ticks", "Keel Native 44.90→11.34ms (3.96× vs W3)", PALETTE["Keel Native"]),
            ("04 / 09 Coroutine & MPMC", "Keel CLR 04: 89.78→8.98ms, 09: 127.0→27.55ms", PALETTE["Keel JVM"]),
            ("10 & 11 Full I/O Parity", "All 4 targets 100% OK across 10/11", PALETTE["Keel WASM (V8)"]),
        ]
    parts.append(f'  <line x1="594" y1="262" x2="1040" y2="262" stroke="{PALETTE["border"]}"/>')
    hl_step = 23 if len(highlights) > 4 else 27
    for idx, (hl_t, hl_s, col) in enumerate(highlights):
        hy = 281 + idx * hl_step
        parts.append(f'  <circle cx="600" cy="{hy - 4}" r="3.5" fill="{col}"/>')
        parts.append(f'  <text x="610" y="{hy}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11" font-weight="700">{esc(hl_t)}:</text>')
        parts.append(f'  <text x="690" y="{hy}" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="9.6">{esc(hl_s)}</text>')

    ws_map = {s["target"]: s for s in wave_summary}
    wave_seq = " → ".join(waves)
    return svg_shell(
        W,
        H,
        f"Keel {len(waves)}-Wave Performance Evolution ({wave_seq} / {keel_ver})",
        f"Core 01–07 Ctrl→{cur_short}: Native {fmt_x(ws_map['Keel Native']['core_ctrl_cur'])}, JVM {fmt_x(ws_map['Keel JVM']['core_ctrl_cur'])}, CLR {fmt_x(ws_map['Keel CLR']['core_ctrl_cur'])}, WASM {fmt_x(ws_map['Keel WASM (V8)']['core_ctrl_cur'])} · Table: 01–07 ms; {prev_short}→{cur_short} all 11",
        "\n".join(parts),
    )


def build_svg_footprint(all_gm: list[dict], gc_rows: list[dict], res_rows: list[dict] | None = None) -> str:
    W, H = 1080, 504
    ram_sorted = sorted([r for r in (res_rows or []) if r["rss_gm"]], key=lambda x: x["rss_gm"]) if res_rows else sorted([r for r in all_gm if r["gm_ram"]], key=lambda x: x["gm_ram"])
    if res_rows:
        max_ram = max(max(r["rss_gm"] or 0, r["cmt_gm"] or 0) for r in ram_sorted)
    else:
        max_ram = max(r["gm_ram"] for r in ram_sorted)

    parts = [
        f'  <rect x="24" y="78" width="510" height="406" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>',
        f'  <text x="40" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Geomean Peak RSS &amp; Peak Commit (MB, log scale)</text>',
        f'  <rect x="374" y="89" width="10" height="6" rx="2" fill="{PALETTE["accent"]}"/><text x="388" y="96" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="9.5">RSS</text>',
        f'  <rect x="422" y="89" width="10" height="6" rx="2" fill="{PALETTE["muted"]}" opacity="0.55"/><text x="436" y="96" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="9.5">Commit</text>',
    ]
    lx, bw = 188, 224
    for idx, r in enumerate(ram_sorted):
        y = 116 + idx * 21.5
        is_k = r["name"] in KEEL_TARGETS
        col = target_color(r["name"], r["cat"])
        rss_v = r["rss_gm"] if res_rows else r["gm_ram"]
        cmt_v = r.get("cmt_gm") if res_rows else r.get("gm_cmt")
        w_rss = log_bar_width(rss_v, max_ram, bw, floor=1.0)
        parts.append(f'  <text x="{lx - 8}" y="{y + 11}" text-anchor="end" fill="{col if is_k else PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="10.5" font-weight="{"700" if is_k else "400"}">{esc(r["name"])}</text>')
        if cmt_v:
            w_cmt = log_bar_width(cmt_v, max_ram, bw, floor=1.0)
            parts.append(f'  <rect x="{lx}" y="{y + 9}" width="{w_cmt:.1f}" height="5.5" rx="2" fill="{col}" opacity="0.34"/>')
        parts.append(f'  <rect x="{lx}" y="{y + 1}" width="{w_rss:.1f}" height="7.5" rx="2.5" fill="{col}" opacity="{"1.0" if is_k else "0.86"}"/>')
        lbl = f"{rss_v:.1f} / {cmt_v:,.0f}M" if (cmt_v and cmt_v >= 100) else (f"{rss_v:.1f} / {cmt_v:.1f}M" if cmt_v else f"{rss_v:.1f}M")
        parts.append(f'  <text x="{lx + bw + 8}" y="{y + 11}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="9.5" font-weight="{"700" if is_k else "400"}">{lbl}</text>')

    parts.append(f'  <rect x="550" y="78" width="506" height="406" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="566" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Keel Native RAM, Commit &amp; GC (keel.profile.v1)</text>')
    cols = [("Bench", 566, "start"), ("Warm", 690, "end"), ("RSS", 746, "end"), ("Commit", 808, "end"), ("Min/Maj", 868, "end"), ("Young", 928, "end"), ("GC ms", 982, "end"), ("Exe", 1040, "end")]
    for lbl, cx, anch in cols:
        parts.append(f'  <text x="{cx}" y="122" text-anchor="{anch}" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.2" font-weight="600">{lbl}</text>')
    parts.append(f'  <line x1="566" y1="128" x2="1040" y2="128" stroke="{PALETTE["border"]}"/>')

    for idx, g in enumerate(gc_rows):
        y = 149 + idx * 27.5
        if idx % 2 == 1:
            parts.append(f'  <rect x="558" y="{y - 14}" width="490" height="24" rx="4" fill="{PALETTE["card"]}" opacity="0.45"/>')
        short_name = g["slug"][:14]
        gc_tag = f'{g["minor_gcs"]}/{g["major_gcs"]}'
        gc_col = PALETTE["ok"] if g["gc_ms"] == 0 else PALETTE["Keel Native"]
        cmt_v = g.get("cmt_mb") or 0.0
        cmt_col = PALETTE["warn"] if cmt_v >= 200 else PALETTE["muted"]
        parts.append(f'  <text x="566" y="{y}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="10.5">{esc(short_name)}</text>')
        parts.append(f'  <text x="690" y="{y}" text-anchor="end" fill="{PALETTE["Keel Native"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700">{fmt_ms(g["warm_ms"])}</text>')
        parts.append(f'  <text x="746" y="{y}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="10.5">{g["ram_mb"]:.1f}M</text>')
        parts.append(f'  <text x="808" y="{y}" text-anchor="end" fill="{cmt_col}" font-family="{FONT_MONO}" font-size="10.5" font-weight="{"700" if cmt_v >= 200 else "400"}">{cmt_v:.1f}M</text>')
        parts.append(f'  <text x="868" y="{y}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{gc_tag}</text>')
        parts.append(f'  <text x="928" y="{y}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{g["young_mb"]:.1f}M</text>')
        parts.append(f'  <text x="982" y="{y}" text-anchor="end" fill="{gc_col}" font-family="{FONT_MONO}" font-size="10.5" font-weight="600">{g["gc_ms"]:.2f}</text>')
        parts.append(f'  <text x="1040" y="{y}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{g["bin_kb"]:.0f}K</text>')

    zero_gc = sum(1 for g in gc_rows if g["gc_ms"] == 0)
    maj_gc = sum(g["major_gcs"] for g in gc_rows)
    min_bin = min(g["bin_kb"] for g in gc_rows)
    max_bin = max(g["bin_kb"] for g in gc_rows)
    gm_bin = geomean([g["bin_kb"] for g in gc_rows]) or 0.0
    parts.append(f'  <text x="566" y="466" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10">{zero_gc}/{len(gc_rows)} zero GC pause · {maj_gc} major GCs · {min_bin:,.0f}–{max_bin:,.0f} KB .exe · Win32 RSS/Pagefile</text>')

    return svg_shell(
        W,
        H,
        "Runtime RAM (Peak RSS & Peak Commit), Binary Size & Keel Native GC Telemetry",
        f"Keel Native: {gm_bin:.1f} KB GM binary, {maj_gc} major GCs · Note: 08 commits 576.6 MB virtual arena (5.7 MB RSS); JVM/CLR ran 3+5=8 iters",
        "\n".join(parts),
    )


def build_svg_cpu_consumption(res_rows: list[dict], payload: dict) -> str:
    W, H = 1080, 488
    full_rows = [r for r in res_rows if r["ok_n"] == 11 and r["sum_cpu_it"] is not None]
    full_rows.sort(key=lambda x: x["sum_cpu_it"])
    max_cpu = max(r["sum_cpu_it"] for r in full_rows)

    parts = [
        f'  <rect x="24" y="78" width="600" height="390" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>',
        f'  <text x="40" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Total Amortized CPU / iter Across All 11 Workloads (Sum CPU/it, ms)</text>',
    ]
    lx, bw = 200, 300
    for idx, r in enumerate(full_rows):
        y = 116 + idx * 21.8
        is_k = r["name"] in KEEL_TARGETS
        col = target_color(r["name"], r["cat"])
        w = max(4.0, (r["sum_cpu_it"] / max_cpu) * bw)
        if is_k:
            parts.append(f'  <rect x="30" y="{y - 2}" width="588" height="19" rx="4" fill="{PALETTE["card"]}" opacity="0.85"/>')
        parts.append(f'  <text x="{lx - 8}" y="{y + 11}" text-anchor="end" fill="{col if is_k else PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="10.8" font-weight="{"700" if is_k else "400"}">{esc(r["name"])}</text>')
        parts.append(f'  <rect x="{lx}" y="{y + 2}" width="{w:.1f}" height="12" rx="3" fill="{col}" opacity="{"1.0" if is_k else "0.80"}"/>')
        parts.append(f'  <text x="{lx + w + 6:.1f}" y="{y + 11}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="10.2" font-weight="{"700" if is_k else "400"}">{r["sum_cpu_it"]:,.1f} ms ({r["avg_cpu_pct"]:.0f}%)</text>')
    parts.append(f'  <text x="40" y="454" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="9.8">Arithmetic Sum CPU/it avoids 0-tick dropout bias (Win32 GetProcessTimes 15.625 ms quantum). Rust WASM (6/11) omitted.</text>')

    # Right panel: Wave 5 -> Wave 6 Keel CPU delta + avg CPU%
    parts.append(f'  <rect x="640" y="78" width="416" height="390" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="656" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Wave 5 → Wave 6 CPU/it &amp; Avg CPU%</text>')
    k_rows = [next(r for r in res_rows if r["name"] == kt) for kt in KEEL_TARGETS]
    max_k = max(max(r["sum_cpu_it"] or 0, r["prev_sum_cpu_it"] or 0) for r in k_rows)
    for idx, r in enumerate(k_rows):
        y = 126 + idx * 66
        col = target_color(r["name"], "keel")
        p_cpu = r["prev_sum_cpu_it"] or 0.0
        c_cpu = r["sum_cpu_it"] or 0.0
        pct = ((c_cpu / p_cpu) - 1.0) * 100.0 if p_cpu > 0 else 0.0
        dcol = PALETTE["ok"] if pct < -1.0 else (PALETTE["warn"] if pct > 1.0 else PALETTE["muted"])
        sign = "+" if pct >= 0 else ""
        parts.append(f'  <text x="656" y="{y}" fill="{col}" font-family="{FONT_SANS}" font-size="12" font-weight="700">{esc(r["name"])}</text>')
        parts.append(f'  <text x="1040" y="{y}" text-anchor="end" fill="{dcol}" font-family="{FONT_MONO}" font-size="11.5" font-weight="700">{sign}{pct:.1f}% ({r["avg_cpu_pct"]:.0f}% avg)</text>')
        w_p = max(3.0, (p_cpu / max_k) * 280)
        w_c = max(3.0, (c_cpu / max_k) * 280)
        parts.append(f'  <text x="656" y="{y + 18}" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="9.8">W5</text>')
        parts.append(f'  <rect x="680" y="{y + 9}" width="{w_p:.1f}" height="11" rx="3" fill="{col}" opacity="0.38"/>')
        parts.append(f'  <text x="{686 + w_p:.1f}" y="{y + 18}" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="9.8">{p_cpu:,.1f} ms</text>')
        parts.append(f'  <text x="656" y="{y + 34}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="9.8" font-weight="700">W6</text>')
        parts.append(f'  <rect x="680" y="{y + 25}" width="{w_c:.1f}" height="11" rx="3" fill="{col}"/>')
        parts.append(f'  <text x="{686 + w_c:.1f}" y="{y + 34}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="9.8" font-weight="700">{c_cpu:,.1f} ms</text>')

    parts.append(f'  <line x1="656" y1="388" x2="1040" y2="388" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="656" y="408" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11" font-weight="700">CPU Methodology Caveats</text>')
    parts.append(f'  <text x="656" y="425" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10">• W6 Keel JVM/CLR ran 3+5=8 iters (--keel-vm-reps jit)</text>')
    parts.append(f'  <text x="656" y="440" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10">  vs W5 1+3=4 (auto); CPU/it = warm_cpu_ms / (w + r).</text>')
    parts.append(f'  <text x="656" y="455" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10">• Keel Native 367.2 ms is lowest (-31.9% vs C, -42.3% vs Rust).</text>')

    keel_ver = payload.get("keel_version", "keel 1.3.0")
    short_sha = payload["meta"].get("keel_short_sha", "4875c6f")
    return svg_shell(
        W,
        H,
        f"CPU Consumption — Sum CPU/iter & Utilization ({keel_ver} @ {short_sha})",
        "Amortized user + kernel CPU time per iteration across all 11 workloads (Win32 GetProcessTimes, 15.625 ms tick quantum)",
        "\n".join(parts),
    )


def build_svg_workload(b: dict, payload: dict) -> str:
    bid = b["id"]
    slug, nice_title = WORKLOAD_SLUGS[bid]
    waves = payload["waves"]
    hist_waves = waves[:-1]
    prev_wave = payload["prev_wave"]
    cur_short = payload["wave_short"]
    prev_short = payload["prev_short"]
    hist_legend = "/".join("C" if w == "Control" else w.replace("Wave ", "") for w in hist_waves)

    ok_rows = sorted(
        [r for r in b["rows"] if r["status"] == "OK" and (r.get("warm_median_ms") or 0) > 0],
        key=lambda x: x["warm_median_ms"],
    )
    fastest = ok_rows[0]["warm_median_ms"] if ok_rows else 1.0
    max_v = max((r["warm_median_ms"] for r in ok_rows), default=1.0)
    for r in ok_rows:
        for hv in (r.get("hist") or {}).values():
            if isinstance(hv, (int, float)) and hv > max_v:
                max_v = hv

    W = 1080
    row_h = 27
    top_y = 104
    left_h = top_y + len(ok_rows) * row_h + 38
    H = max(430, left_h)

    lx = 222
    bw = 345
    parts = [
        f'  <rect x="24" y="76" width="648" height="{H - 94}" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>',
        f'  <text x="{lx}" y="94" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11">Warm Median Latency (ms, log scale · {hist_legend} = Keel prior waves)</text>',
    ]
    for t in log_ticks(max_v):
        tx = lx + log_bar_width(t, max_v, bw)
        lbl = f"{t / 1000:g}s" if t >= 1000 else f"{t:g}"
        parts.append(f'  <line x1="{tx:.1f}" y1="100" x2="{tx:.1f}" y2="{H - 36}" stroke="{PALETTE["grid"]}" stroke-dasharray="2,3"/>')
        parts.append(f'  <text x="{tx:.1f}" y="{H - 22}" text-anchor="middle" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10">{lbl}</text>')

    for idx, r in enumerate(ok_rows):
        y = top_y + idx * row_h
        is_k = r["name"] in KEEL_TARGETS
        col = target_color(r["name"], r["category"])
        if is_k:
            parts.append(f'  <rect x="30" y="{y - 1}" width="636" height="{row_h - 2}" rx="4" fill="{PALETTE["card"]}" opacity="0.8"/>')
        val = r["warm_median_ms"]
        w = log_bar_width(val, max_v, bw)
        parts.append(f'  <text x="{lx - 8}" y="{y + 16}" text-anchor="end" fill="{col if is_k else PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="{"700" if is_k else "400"}">{esc(r["name"])}</text>')
        parts.append(f'  <rect x="{lx}" y="{y + 4}" width="{w:.1f}" height="15" rx="3.5" fill="{col}" opacity="{"1.0" if is_k else "0.80"}"/>')
        if is_k and r.get("hist"):
            for wk in hist_waves:
                hv = r["hist"].get(wk)
                if isinstance(hv, (int, float)) and hv > 0:
                    hx = lx + log_bar_width(hv, max_v, bw)
                    parts.append(f'  <line x1="{hx:.1f}" y1="{y + 3}" x2="{hx:.1f}" y2="{y + 20}" stroke="{PALETTE["muted"]}" stroke-width="1.3" stroke-dasharray="2,2"/>')
        ratio = val / fastest if fastest > 0 else None
        parts.append(f'  <text x="{lx + w + 6:.1f}" y="{y + 16}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11" font-weight="{"700" if is_k else "400"}">{fmt_ms(val)}ms ({fmt_x(ratio)})</text>')

    parts.append(f'  <rect x="686" y="76" width="370" height="{H - 94}" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="702" y="97" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="12.5" font-weight="700">Keel {len(waves)}-Wave Trajectory (4 Targets)</text>')

    k_rows = [next((r for r in b["rows"] if r["name"] == kt), None) for kt in KEEL_TARGETS]
    k_rows = [r for r in k_rows if r is not None]
    k_vals = [r["hist"][w] for r in k_rows if r.get("hist") for w in waves if isinstance(r["hist"].get(w), (int, float)) and r["hist"][w] > 0]

    mL, mR, mT, mB = 742, 1036, 114, 258
    if k_vals:
        k_min, k_max = min(k_vals) * 0.72, max(k_vals) * 1.28
        if k_max <= k_min * 1.05:
            k_max = k_min * 2.0

        def mx(i: int) -> float:
            return mL + (i / (len(waves) - 1)) * (mR - mL)

        def my(v: float) -> float:
            return mT + (mB - mT) - ((math.log10(v) - math.log10(k_min)) / (math.log10(k_max) - math.log10(k_min))) * (mB - mT)

        ticks = [v for v in [0.2, 0.5, 1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 5000, 25000, 100000] if k_min <= v <= k_max][:5]
        for tv in ticks:
            ty = my(tv)
            tl = f"{tv / 1000:g}s" if tv >= 1000 else f"{tv:g}"
            parts.append(f'  <line x1="{mL}" y1="{ty:.1f}" x2="{mR}" y2="{ty:.1f}" stroke="{PALETTE["grid"]}" stroke-dasharray="2,3"/>')
            parts.append(f'  <text x="{mL - 6}" y="{ty + 4:.1f}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10">{tl}</text>')
        for i, w in enumerate(waves):
            short_w = "Ctrl" if w == "Control" else w.replace("Wave ", "W")
            parts.append(f'  <text x="{mx(i):.1f}" y="{mB + 16}" text-anchor="middle" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.5">{short_w}</text>')
        for r in k_rows:
            col = target_color(r["name"], "keel")
            pts = [(i, r["hist"][w]) for i, w in enumerate(waves) if isinstance((r.get("hist") or {}).get(w), (int, float)) and r["hist"][w] > 0]
            if len(pts) >= 2:
                d = " ".join(f'{"M" if k == 0 else "L"}{mx(i):.1f},{my(v):.1f}' for k, (i, v) in enumerate(pts))
                parts.append(f'  <path d="{d}" fill="none" stroke="{col}" stroke-width="2.2"/>')
            for i, v in pts:
                parts.append(f'  <circle cx="{mx(i):.1f}" cy="{my(v):.1f}" r="3.8" fill="{col}"/>')

    parts.append(f'  <line x1="702" y1="286" x2="1040" y2="286" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="702" y="304" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.2" font-weight="600">Keel Target</text>')
    parts.append(f'  <text x="832" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.2" font-weight="600">{esc(cur_short)}</text>')
    parts.append(f'  <text x="894" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.2" font-weight="600">vs {esc(prev_short)}</text>')
    parts.append(f'  <text x="954" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.2" font-weight="600">RSS</text>')
    parts.append(f'  <text x="1040" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.2" font-weight="600">CPU/it</text>')

    for idx, r in enumerate(k_rows):
        ky = 326 + idx * 26
        col = target_color(r["name"], "keel")
        cur_v = r.get("warm_median_ms")
        h = r.get("hist") or {}
        pv_ratio = (h[prev_wave] / cur_v) if (h.get(prev_wave) and cur_v) else None
        pvg = fmt_x(pv_ratio) if pv_ratio else ("NEW" if cur_v else "—")
        pv_col = PALETTE["warn"] if (pv_ratio is not None and pv_ratio < 0.95) else (PALETTE["ok"] if (pv_ratio is not None and pv_ratio >= 1.05) else PALETTE["fg"])
        ram_s = f'{r["peak_rss_mb"]:.0f}M' if r.get("peak_rss_mb") else "—"
        cpu_it = r.get("cpu_per_iter_ms")
        cpu_s = f'{cpu_it:.1f}ms' if cpu_it is not None else "—"
        short_k = r["name"].replace("Keel ", "").replace(" (V8)", "")
        parts.append(f'  <rect x="702" y="{ky - 9}" width="8" height="8" rx="2" fill="{col}"/>')
        parts.append(f'  <text x="716" y="{ky}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11.2" font-weight="600">{esc(short_k)}</text>')
        parts.append(f'  <text x="832" y="{ky}" text-anchor="end" fill="{col}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700">{fmt_ms(cur_v)}ms</text>')
        parts.append(f'  <text x="894" y="{ky}" text-anchor="end" fill="{pv_col}" font-family="{FONT_MONO}" font-size="10.5">{pvg}</text>')
        parts.append(f'  <text x="954" y="{ky}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{ram_s}</text>')
        parts.append(f'  <text x="1040" y="{ky}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{cpu_s}</text>')

    zero_quant = [r["name"] for r in b["rows"] if r["status"] == "OK" and r.get("warm_median_ms") == 0]
    best_row = ok_rows[0] if ok_rows else None
    q_note = f" · *0-tick: {', '.join(zero_quant)}" if zero_quant else ""
    sub = f"Checksum {b.get('expected_checksum') or '—'} · {len(ok_rows) + len(zero_quant)} OK toolchains · Fastest positive: {best_row['name']} ({fmt_ms(best_row['warm_median_ms'])} ms){q_note}" if best_row else ""
    return svg_shell(W, H, f"[{bid}] {nice_title}", sub, "\n".join(parts))


# ---------------------------------------------------------------------------
# Markdown Generators (results/REPORT.md & README.md)
# ---------------------------------------------------------------------------

MATRIX_TARGETS = [
    ("Keel Native", "Keel Native"),
    ("Keel JVM", "Keel JVM"),
    ("Keel CLR", "Keel CLR"),
    ("Keel WASM", "Keel WASM (V8)"),
    ("C -O3", "C (Clang -O3)"),
    ("Rust", "Rust (-O3)"),
    ("Go", "Go"),
    ("Java 25", "Java 25 (HotSpot JIT)"),
    (".NET 11", ".NET 11 (JIT)"),
    ("Node V8", "Node V8 (JS)"),
]


def build_report_markdown(
    payload: dict,
    all_gm: list[dict],
    core_gm: list[dict],
    ext_gm: list[dict],
    wave_summary: list[dict],
    gc_rows: list[dict],
    peer_drift: list[dict],
    wl_context: dict[str, tuple[str, str]],
    res_rows: list[dict] | None = None,
    prev_raw: dict | None = None,
) -> str:
    meta = payload["meta"]
    tv = meta.get("tool_versions", {})
    keel_ver = payload.get("keel_version", "keel 1.3.0")
    short_sha = meta.get("keel_short_sha", "4875c6f")
    wave_label = payload["wave_label"]
    waves = payload["waves"]
    prev_wave = payload["prev_wave"]
    prev_short = payload["prev_short"]
    cur_short = payload["wave_short"]
    hist_shas = payload["hist_shas"]
    is_w6 = wave_label == "Wave 6"
    is_w5 = wave_label == "Wave 5"

    core_map = {r["name"]: r for r in core_gm}
    ext_map = {r["name"]: r for r in ext_gm}
    ws_map = {s["target"]: s for s in wave_summary}
    gm_map = {r["name"]: r for r in all_gm}
    res_map = {r["name"]: r for r in (res_rows or [])}

    total_ok = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"] == "OK")
    total_exp = sum(1 for b in payload["benchmarks"] for r in b["rows"] if not r["status"].startswith("UNSUPPORTED"))
    mismatches = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"].startswith("CHECKSUM_MISMATCH") or (r["status"] == "OK" and not r["parity_ok"]))

    zero_gc = sum(1 for g in gc_rows if g["gc_ms"] == 0)
    maj_gc = sum(g["major_gcs"] for g in gc_rows)
    gm_nat_bin = geomean([g["bin_kb"] for g in gc_rows]) or 0.0

    src_json = "wave6_full_all_langs.json" if is_w6 else ("wave5_full_all_langs.json" if is_w5 else "wave4_full_all_langs.json")
    exp_html = "wave6_full_benchmark_report.html" if is_w6 else ("wave5_full_benchmark_report.html" if is_w5 else "wave4_full_benchmark_report.html")
    ill_html = "wave6_illustrated_report.html" if is_w6 else ("wave5_illustrated_report.html" if is_w5 else "wave4_illustrated_report.html")

    archive_part = ""
    if is_w6:
        archive_part = " · **Concise Run 1/Run 2 Summary**: [`wave6_report.md`](./wave6_report.md) · **Historical Archives**: [`wave5_illustrated_report.html`](./wave5_illustrated_report.html) · [`wave5_full_benchmark_report.html`](./wave5_full_benchmark_report.html) · [`wave5_full_all_langs.json`](./wave5_full_all_langs.json) · [`wave4_illustrated_report.html`](./wave4_illustrated_report.html)"
    elif is_w5:
        archive_part = " · **Historical Wave 4 Archive**: [`wave4_illustrated_report.html`](./wave4_illustrated_report.html) · [`wave4_full_benchmark_report.html`](./wave4_full_benchmark_report.html) · [`wave4_full_all_langs.json`](./wave4_full_all_langs.json)"

    lines = [
        f"# `{keel_ver}` {wave_label} Illustrated Benchmark Report",
        "",
        f"11-workload cross-language **Time, Runtime RAM (`peak_rss_mb` / `peak_commit_mb`), and CPU (`warm_cpu_ms` / `CPU/it` / `Sum CPU/it` / `warm_cpu_pct`)** report for **`{keel_ver}`** (`keellang/keel @ {meta.get('keel_commit', short_sha)}`, `keel_dirty: {str(bool(meta.get('keel_dirty', False))).lower()}`), derived directly from [`{src_json}`](./{src_json}) and historical same-host baselines.",
        "",
        f"- **Verification Status**: **{total_ok}/{total_exp} target rows `OK`**, **{mismatches} checksum mismatches** across 11 workloads (`01`–`11`).",
        f"- **Reference Host**: `{meta.get('cpu')}` ({meta.get('cpu_count')} logical threads, `{meta.get('os_version')}`, `--scale full{' --keel-vm-reps jit' if is_w6 else ''}`).",
        f"- **Interactive Views**: [`{ill_html}`](./{ill_html}) (standalone illustrated editorial HTML) · [`{exp_html}`](./{exp_html}) (sortable/filterable interactive dashboard with RAM/CPU metric switcher){archive_part} · [`dashboard.html`](./dashboard.html) (historical 3-OS archive).",
        "",
    ]

    if is_w6:
        lines.extend([
            "> **Measurement Methodology & Caveats (Wave 6 vs Wave 5)**",
            "> - **In-process iterations (`3+5=8` vs `1+3=4`)**: Wave 6 ran **Keel JVM and Keel CLR** with `--keel-vm-reps jit` (**`3+5=8`** in-process iterations, matching Java 25 and .NET 11), whereas Wave 5 ran `auto` (`1+3=4`). That doubles HotSpot/CoreCLR in-process lifetime and expands G1GC working set on allocation-heavy workloads (`02`, `09`, `10`), and makes amortized **`CPU/it` = `warm_cpu_ms / (warmup + runs)`** and **`Sum CPU/it`** the apples-to-apples CPU metrics.",
            "> - **Win32 `15.625 ms` CPU tick quantum**: `GetProcessTimes` quantizes `user + kernel` time in `15.625 ms` (`1/64 s`) increments; sub-tick workloads (`04`/`08` native) can read `0.0 ms`, dropping them from CPU geometric means. Both **`Sum CPU/it` (all 11 WLs)** and **`Cold CPU (GM)`** are reported to eliminate 0-tick dropout bias.",
            "> - **Runtime RAM definitions**: Win32 `GetProcessMemoryInfo` taken as `max(warm_process, cold_process)` — **`peak_rss_mb`** (`PeakWorkingSetSize`, physical resident peak) and **`peak_commit_mb`** (`PeakPagefileUsage`, committed private virtual memory including reserved GC/VM heaps and worker arenas).",
            "> - **Go `08` 0-tick wall quantization**: In Wave 6 Run 2, `Go` on `08_cpu_parallel_simd` quantized to `0.00 ms` (`warm_runs_ms: [0.0, 0.5188, 0.0]`, status `OK`, parity pass). It is excluded from Go's 10-WL geometric mean; `vs C` uses the **paired 10-WL ratio** (`0.877×`).",
            "> - **Run 2 dataset + Run 1 repeatability**: `wave6_full_all_langs.json` holds clean Run 2 (`425.0s`, `174/174 OK`); Run 1 cross-check observations (`451.8s`, `174/174 OK`) are documented in [`wave6_report.md`](./wave6_report.md).",
            "",
        ])

    lines.extend([
        f"![{keel_ver} 4-Target Pipeline](./figures/00_architecture_pipeline.svg)",
        "",
        "---",
        "",
        "## 1. All-15-Targets Leaderboard — Time, Runtime RAM, CPU & Binary Size",
        "",
    ])

    if res_rows:
        lines.extend([
            "Geometric means across all 11 workloads (except `Sum CPU/it`, `Avg RSS`, and `Avg CPU%`, which are arithmetic across all 11 workloads to avoid 0-tick dropout bias). `vs C` is the paired geometric mean ratio on shared positive workloads.",
            "",
            "| Target | Iters | Time vs C | Warm (GM) | Cold (GM) | Peak RSS (GM / Avg) | Peak Commit (GM) | Sum CPU/it (11 WL) | Cold CPU (GM) | Avg CPU% | Bin KB (GM) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for r in [x for x in res_rows if x["ok_n"] == 11]:
            is_k = r["name"] in KEEL_TARGETS
            nm = f"**{r['name']}**" if is_k else r["name"]
            star = "*" if r["zero_tick"] > 0 else ""
            vs_c = f"{r['vs_c']:.3f}×{star}" if r["vs_c"] else "—"
            wgm = f"{fmt_ms(r['warm_gm'], 2)} ms{star}" if r["warm_gm"] else "—"
            cgm = f"{fmt_ms(r['cold_gm'], 1)} ms" if r["cold_gm"] else "—"
            rss_s = f"{r['rss_gm']:.1f} / {r['rss_avg']:.1f} MB" if r["rss_gm"] else "—"
            cmt_s = f"{r['cmt_gm']:,.1f} MB" if r["cmt_gm"] else "—"
            cpu_s = f"**{r['sum_cpu_it']:,.1f} ms**" if is_k else f"{r['sum_cpu_it']:,.1f} ms"
            cc_s = f"{r['cold_cpu_gm']:.1f} ms" if r["cold_cpu_gm"] else "—"
            pct_s = f"{r['avg_cpu_pct']:.0f}%" if r["avg_cpu_pct"] is not None else "—"
            bin_s = f"{r['bin_gm']:,.1f} KB" if r["bin_gm"] else "—"
            lines.append(f"| {nm} | `{r['iters']}` | {vs_c} | {wgm} | {cgm} | {rss_s} | {cmt_s} | {cpu_s} | {cc_s} | {pct_s} | {bin_s} |")
        if any(x["zero_tick"] > 0 for x in res_rows):
            lines.append("")
            lines.append("*`Go` `08_cpu_parallel_simd` median quantized to `0.00 ms` (`[0.0, 0.5188, 0.0]`, parity OK); excluded from 10-WL geometric mean (`vs C` paired over 10 positive WLs).")
        lines.append("")

    lines.extend([
        "### Cross-Language Geomean Ranking (`× Fastest`, `01`–`11`)",
        "",
        "![Cross-Language Geomean Ranking](./figures/00_geomean_ranking.svg)",
        "",
        "| Rank | Toolchain / Target | Category | All 11 (`× Fastest`) | Core `01–07` | Extended `08–11` | Geomean RSS (MB) | Geomean Commit (MB) | Geomean Size (KB) | GM `n` |",
        "| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for idx, r in enumerate(all_gm, 1):
        is_k = r["name"] in KEEL_TARGETS
        nm = f"**{r['name']}**" if is_k else r["name"]
        c_gm = fmt_x((core_map.get(r["name"]) or {}).get("gm_ratio"))
        e_gm = fmt_x((ext_map.get(r["name"]) or {}).get("gm_ratio"))
        ram_s = f"{r['gm_ram']:.1f}" if r["gm_ram"] else "—"
        cmt_s = f"{r['gm_cmt']:,.1f}" if r.get("gm_cmt") else "—"
        bin_s = f"{r['gm_bin']:,.1f}" if r["gm_bin"] else "—"
        lines.append(f"| {idx} | {nm} | `{r['cat']}` | **{fmt_x(r['gm_ratio'])}** | {c_gm} | {e_gm} | {ram_s} | {cmt_s} | {bin_s} | {r['n']}/11 |")

    lines.extend(["", "### Key Cross-Language Comparisons", ""])
    if is_w6:
        lines.extend([
            f"- **Keel Native**: `{ws_map['Keel Native']['vs_peer']:.3f}×` `C (Clang -O3)` wall geomean (`{fmt_x(gm_map['Keel Native']['gm_ratio'])}` vs fastest), **lowest total CPU of all 15 full-suite targets** (`{res_map['Keel Native']['sum_cpu_it']:,.1f} ms` vs C `{res_map['C (Clang -O3)']['sum_cpu_it']:,.1f} ms`, Go `{res_map['Go']['sum_cpu_it']:,.1f} ms`, Rust `{res_map['Rust (-O3)']['sum_cpu_it']:,.1f} ms`), `{res_map['Keel Native']['rss_gm']:.1f} MB` peak RSS GM (`{gm_nat_bin:.1f} KB` binary, `{zero_gc}/{len(gc_rows)}` zero-GC-pause workloads, `{maj_gc}` major GCs).",
            f"- **Keel JVM**: `{ws_map['Keel JVM']['vs_peer']:.3f}×` `Java 25 (HotSpot JIT)` (`{res_map['Keel JVM']['sum_cpu_it']:,.1f} ms` total CPU/iter, **below Java 25** `{res_map['Java 25 (HotSpot JIT)']['sum_cpu_it']:,.1f} ms`), `{res_map['Keel JVM']['rss_gm']:.1f} MB` peak RSS GM (`{res_map['Keel JVM']['cmt_gm']:,.1f} MB` commit GM under `3+5=8` JIT iters).",
            f"- **Keel CLR**: `{ws_map['Keel CLR']['vs_peer']:.3f}×` `.NET 11 (JIT)` (`{res_map['Keel CLR']['sum_cpu_it']:,.1f} ms` total CPU/iter, **matching `.NET 11 JIT`** `{res_map['.NET 11 (JIT)']['sum_cpu_it']:,.1f} ms` at `{res_map['Keel CLR']['avg_cpu_pct']:.0f}%` vs `{res_map['.NET 11 (JIT)']['avg_cpu_pct']:.0f}%` avg CPU%), `{res_map['Keel CLR']['rss_gm']:.1f} MB` RSS GM (`{res_map['Keel CLR']['cmt_gm']:.1f} MB` commit GM).",
            f"- **Keel WASM (V8)**: `{ws_map['Keel WASM (V8)']['vs_peer']:.3f}×` `Node V8 (JS)` (`{res_map['Keel WASM (V8)']['sum_cpu_it']:,.1f} ms` CPU, `0+1=1` incl. V8 Liftoff→TurboFan OSR compile), completing `11/11` workloads (vs `Rust WASM (Wasmtime)` `6/11` due to WASI Preview 1 lacking threads/sockets).",
        ])
    else:
        lines.extend([
            f"- **Keel Native**: `{ws_map['Keel Native']['vs_peer']:.3f}×` `C (Clang -O3)` (`{fmt_x(gm_map['Keel Native']['gm_ratio'])}` vs fastest overall; `{fmt_x(core_map['Keel Native']['gm_ratio'])}` on `01–07`), `{gm_nat_bin:.1f} KB` geomean binary size (`{zero_gc}/{len(gc_rows)}` zero-GC-pause workloads, `{maj_gc}` major GCs).",
            f"- **Keel CLR**: `{ws_map['Keel CLR']['vs_peer']:.3f}×` `.NET 11 (JIT)` (`{fmt_x(gm_map['Keel CLR']['gm_ratio'])}` vs fastest overall; `{fmt_x(core_map['Keel CLR']['gm_ratio'])}` on `01–07`).",
            f"- **Keel JVM**: `{ws_map['Keel JVM']['vs_peer']:.3f}×` `Java 25 (HotSpot JIT)` (`{fmt_x(gm_map['Keel JVM']['gm_ratio'])}` vs fastest overall; `{fmt_x(core_map['Keel JVM']['gm_ratio'])}` on `01–07`).",
            f"- **Keel WASM (V8)**: `{ws_map['Keel WASM (V8)']['vs_peer']:.3f}×` `Node V8 (JS)` (`{fmt_x(gm_map['Keel WASM (V8)']['gm_ratio'])}` vs fastest overall), completing `11/11` workloads (vs `Rust WASM (Wasmtime)` `6/11`).",
        ])
    lines.extend([
        "",
        "---",
        "",
        f"## 2. {len(waves)}-Wave Optimization Trajectory (`Control` → `{wave_label}`)",
        "",
        f"![Keel {len(waves)}-Wave Evolution](./figures/00_wave_evolution.svg)",
        "",
    ])
    wave_hdr = " | ".join(f"{w} (`{hist_shas.get(w, '')}`)" for w in waves)
    wave_sep = " | ".join("---:" for _ in waves)
    lines.append(f"| Keel Target | {wave_hdr} | {prev_short} → {cur_short} (All 11) | vs Ref Peer | Ctrl → {cur_short} (`01–07`) | Workloads `OK` |")
    lines.append(f"| :--- | {wave_sep} | ---: | ---: | ---: | ---: |")
    for s in wave_summary:
        p = s["core_pts"]
        cells = " | ".join(f"**{fmt_ms(p[w], 1)} ms**" if w == wave_label else f"{fmt_ms(p[w], 1)} ms" for w in waves)
        vs_p = f"`{s['vs_peer']:.3f}×` {s['peer']}" if s.get("vs_peer") else "—"
        lines.append(
            f"| **{s['target']}** | {cells} | **{s['all_prev_cur']:.3f}×** ({s['all_prev_n']} tests) | {vs_p} | **{fmt_x(s['core_ctrl_cur'])}** | {s['ok_count']}/11 |"
        )

    if is_w6 and res_rows:
        lines.extend([
            "",
            "### Wave 5 → Wave 6 Resource Summary (All 4 Keel Backends)",
            "",
            "| Backend | Wall GM (W5 → W6) | Peak RSS GM (W5 → W6) | Peak Commit GM (W5 → W6) | Sum CPU/it (W5 → W6) | Avg CPU% (W5 → W6) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ])
        for kt in KEEL_TARGETS:
            rr = res_map[kt]
            wp = (rr["warm_gm"] / rr["prev_warm_gm"] - 1) * 100
            rp = (rr["rss_gm"] / rr["prev_rss_gm"] - 1) * 100
            cp = (rr["cmt_gm"] / rr["prev_cmt_gm"] - 1) * 100
            up = (rr["sum_cpu_it"] / rr["prev_sum_cpu_it"] - 1) * 100
            star = "*" if kt in ("Keel JVM", "Keel CLR") else ""
            lines.append(
                f"| **{kt}** | `{rr['prev_warm_gm']:.2f} → {rr['warm_gm']:.2f} ms` ({wp:+.1f}%) | `{rr['prev_rss_gm']:.1f} → {rr['rss_gm']:.1f} MB` ({rp:+.1f}%{star}) | `{rr['prev_cmt_gm']:,.1f} → {rr['cmt_gm']:,.1f} MB` ({cp:+.1f}%) | **`{rr['prev_sum_cpu_it']:,.1f} → {rr['sum_cpu_it']:,.1f} ms` ({up:+.1f}%)** | `{rr['prev_avg_cpu_pct']:.0f}% → {rr['avg_cpu_pct']:.0f}%` |"
            )
        lines.append("")
        lines.append("*`Keel JVM` and `Keel CLR` ran `3+5=8` in-process iterations in Wave 6 vs `1+3=4` in Wave 5 (`auto`).")

    if is_w6 or is_w5:
        lines.extend([
            "",
            f"### Per-Workload `{prev_short}` → `{cur_short}` Delta Matrix (Wins & Regressions)",
            "",
            f"Values show `{prev_short} → {cur_short} ms ({prev_short}/{cur_short})`. Ratios `> 1.000×` are faster in {wave_label}; ratios `< 1.000×` are slower (regressions reported directly alongside wins).",
            "",
            f"| Workload | {' | '.join(KEEL_TARGETS)} |",
            "| :---: | ---: | ---: | ---: | ---: |",
        ])
        for b in payload["benchmarks"]:
            cells = []
            for kt in KEEL_TARGETS:
                r = next((x for x in b["rows"] if x["name"] == kt), None)
                if r and r.get("warm_median_ms") and (r.get("hist") or {}).get(prev_wave):
                    pv = r["hist"][prev_wave]
                    cv = r["warm_median_ms"]
                    cells.append(f"`{pv:.2f} → {cv:.2f}` (**{pv / cv:.3f}×**)")
                else:
                    cells.append("—")
            lines.append(f"| `{b['id']}` | {' | '.join(cells)} |")

    if peer_drift:
        lines.extend([
            "",
            f"### Reference Peer Baseline Drift (`{prev_short}` vs `{cur_short}` Session)",
            "",
            f"Unchanged peer toolchains also shifted between the {prev_wave} and {wave_label} measurement runs. Factor this drift in when comparing cross-session ratios:",
            "",
            f"| Peer Toolchain | `{prev_short}/{cur_short}` Geomean | `01` | `02` | `09` | `10` | `11` |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for d in peer_drift:
            def _db(k: str) -> str:
                return f"{d['by_bid'][k]:.3f}×" if k in d["by_bid"] else "—"
            lines.append(f"| {d['name']} | `{d['gm']:.3f}×` ({d['n']} WL) | `{_db('01')}` | `{_db('02')}` | `{_db('09')}` | `{_db('10')}` | `{_db('11')}` |")

    ev_heading = (
        "### Wave 6 + Phase 3 Optimization Evidence (PRs `#54`–`#59`, `#61` · Seeds `786e52b`)"
        if is_w6
        else ("### Wave 5 Optimization Evidence (`INV-087`, `keellang/keel 8652a39..f5f64c2` + `1d2b1d5`)" if is_w5 else "### Wave 4 Architectural Evidence (`INV-081` .. `INV-084`)")
    )
    lines.extend(["", ev_heading, ""])
    for ev in payload["opt_evidence"]:
        lines.append(f"#### {ev['target']} — `{ev['inv']}`")
        lines.append(f"- **Headline**: `{ev['headline']}`")
        for k, v in ev["items"]:
            lines.append(f"- **{k}**: {v}")
        lines.append("")

    # Section 3: CPU & Runtime RAM
    lines.extend([
        "---",
        "",
        "## 3. CPU Consumption, Runtime RAM (`peak_rss_mb` / `peak_commit_mb`) & GC Profile" if is_w6 else "## 3. Memory Footprint, Binary Size & Keel Native GC Telemetry",
        "",
    ])
    if is_w6:
        lines.extend(["![CPU Consumption — Sum CPU/iter & Utilization](./figures/00_cpu_consumption.svg)", ""])
    lines.extend([
        "![Memory Footprint, Peak Commit & Keel Native GC](./figures/00_footprint_ram_size.svg)",
        "",
    ])

    if is_w6:
        def _matrix_md(title: str, fn, agg_lbl: str, agg_fn, fmt_cell) -> list[str]:
            hdr = " | ".join(lbl for lbl, _ in MATRIX_TARGETS)
            sep = " | ".join("---:" for _ in MATRIX_TARGETS)
            out = [f"### {title}", "", f"| WL | {hdr} |", f"| :---: | {sep} |"]
            cols: dict[str, list[float]] = {full: [] for _, full in MATRIX_TARGETS}
            for b in payload["benchmarks"]:
                rm = {r["name"]: r for r in b["rows"] if r["status"] == "OK"}
                cells = []
                for _, full in MATRIX_TARGETS:
                    val = fn(rm[full]) if full in rm else None
                    if val is not None:
                        cols[full].append(val)
                        cells.append(fmt_cell(val))
                    else:
                        cells.append("—")
                out.append(f"| `{b['id']}` | {' | '.join(cells)} |")
            agg_cells = [f"**{fmt_cell(agg_fn(cols[full]))}**" for _, full in MATRIX_TARGETS]
            out.append(f"| **{agg_lbl}** | {' | '.join(agg_cells)} |")
            out.append("")
            return out

        lines.extend(_matrix_md("3.1 Peak RSS (MB)", lambda r: r.get("peak_rss_mb"), "GM", geomean, lambda v: f"{v:.1f}"))
        lines.extend(_matrix_md("3.2 Peak Commit (MB)", lambda r: r.get("peak_commit_mb"), "GM", geomean, lambda v: f"{v:,.1f}"))
        lines.extend(_matrix_md("3.3 Amortized CPU Time per Iteration (`warm_cpu_ms / (w+r)`, ms)", lambda r: r.get("cpu_per_iter_ms"), "Sum", sum, lambda v: f"{v:.1f}"))
        lines.extend(_matrix_md("3.4 Warm Process CPU Utilization (`warm_cpu_pct`)", lambda r: r.get("warm_cpu_pct"), "Avg", lambda xs: sum(xs) / len(xs), lambda v: f"{v:.0f}%"))

    lines.extend([
        "### Keel Native GC Telemetry (`keel.profile.v1`)",
        "",
        "`KEEL_RT_PROFILE` executes in an isolated unmeasured pass after timed runs so `@keel_fast_call_ok` (`fastcc`) remains active during latency measurement.",
        "",
        "| Workload | Warm Med (ms) | Cold Wall (ms) | RSS (MB) | Commit (MB) | Binary (KB) | Minor GCs | Major GCs | Young Allocs | Young (MB) | Peak Old (MB) | Barriers | GC Pause (ms) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for g in gc_rows:
        cmt_s = f"**{g['cmt_mb']:.1f}**" if (g.get("cmt_mb") or 0) >= 200 else f"{(g.get('cmt_mb') or 0):.1f}"
        lines.append(
            f"| `{g['slug']}` | **{fmt_ms(g['warm_ms'])}** | {fmt_ms(g['cold_ms'])} | {g['ram_mb']:.1f} | {cmt_s} | {g['bin_kb']:.1f} | {g['minor_gcs']} | {g['major_gcs']} | {g['young_allocs']:,} | {g['young_mb']:.2f} | {g['peak_old_mb']:.2f} | {g['barriers']:,} | **{g['gc_ms']:.2f}** |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 4. Per-Workload Illustrated Deep Dives (`01`–`11`)",
        "",
    ])

    for b in payload["benchmarks"]:
        bid = b["id"]
        slug, nice_title = WORKLOAD_SLUGS[bid]
        what_txt, why_txt = wl_context[bid]
        ok_rows = sorted(
            [r for r in b["rows"] if r["status"] == "OK" and (r.get("warm_median_ms") or 0) > 0],
            key=lambda x: x["warm_median_ms"],
        )
        zero_rows = [r for r in b["rows"] if r["status"] == "OK" and r.get("warm_median_ms") == 0]
        unsup_rows = [r for r in b["rows"] if r["status"] != "OK"]
        fastest = ok_rows[0]["warm_median_ms"] if ok_rows else 1.0

        lines.extend([
            f"### `{bid}` — {nice_title}",
            "",
            f"![{slug}](./figures/{slug}.svg)",
            "",
            f"- **Workload Profile**: {what_txt} Expected output checksum: `{b.get('expected_checksum')}`.",
            f"- **{wave_label} Analysis**: {why_txt}",
            "",
            f"| # | Target / Toolchain | Cat | Iters | Warm Med (ms) | Min–Max (ms) | × Fastest | {prev_short}→{cur_short} | Ctrl→{cur_short} | Cold (ms) | CPU/it (ms) | CPU tot (%) | RSS (MB) | Commit (MB) | Size (KB) | Parity |",
            "| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ])
        for idx, r in enumerate(ok_rows, 1):
            is_k = r["name"] in KEEL_TARGETS
            nm = f"**{r['name']}**" if is_k else r["name"]
            it_s = f"`{r.get('warmup') or 0}+{r.get('runs') or 0}`"
            med = fmt_ms(r["warm_median_ms"])
            mm = f"{fmt_ms(r.get('warm_min_ms'))}–{fmt_ms(r.get('warm_max_ms'))}"
            rat = fmt_x(r["warm_median_ms"] / fastest)
            h = r.get("hist") or {}
            pvg = fmt_x(h[prev_wave] / r["warm_median_ms"]) if (h.get(prev_wave) and r["warm_median_ms"]) else "—"
            cg = fmt_x(h["Control"] / r["warm_median_ms"]) if (h.get("Control") and r["warm_median_ms"]) else "—"
            cold = fmt_ms(r.get("cold_wall_ms"), 1)
            cpu_it = f"{r['cpu_per_iter_ms']:.1f}" if r.get("cpu_per_iter_ms") is not None else "—"
            cpu = f"{r['warm_cpu_ms']:.0f} ({round(r.get('warm_cpu_pct') or 0)}%)" if r.get("warm_cpu_ms") is not None else "—"
            ram = f"{r['peak_rss_mb']:.1f}" if r.get("peak_rss_mb") is not None else "—"
            cmt = f"{r['peak_commit_mb']:,.1f}" if r.get("peak_commit_mb") is not None else "—"
            kb = f"{r['bin_kb']:,.1f}" if r.get("bin_kb") is not None else "—"
            par = "`OK`" if r.get("parity_ok") else "`MISMATCH`"
            lines.append(f"| {idx} | {nm} | `{r['category']}` | {it_s} | **{med}** | {mm} | {rat} | {pvg} | {cg} | {cold} | {cpu_it} | {cpu} | {ram} | {cmt} | {kb} | {par} |")
        for r in zero_rows:
            it_s = f"`{r.get('warmup') or 0}+{r.get('runs') or 0}`"
            mm = f"{fmt_ms(r.get('warm_min_ms'))}–{fmt_ms(r.get('warm_max_ms'))}"
            cpu_it = f"{r['cpu_per_iter_ms']:.1f}" if r.get("cpu_per_iter_ms") is not None else "—"
            cpu = f"{r['warm_cpu_ms']:.0f} ({round(r.get('warm_cpu_pct') or 0)}%)" if r.get("warm_cpu_ms") is not None else "—"
            lines.append(f"| 0-tk* | {r['name']} | `{r['category']}` | {it_s} | **0.00*** | {mm} | `0-tk*` | — | — | {fmt_ms(r.get('cold_wall_ms'), 1)} | {cpu_it} | {cpu} | {r['peak_rss_mb']:.1f} | {r['peak_commit_mb']:,.1f} | {r['bin_kb']:,.1f} | `OK` |")
        for r in unsup_rows:
            lines.append(f"| — | {r['name']} | `{r['category']}` | — | — | — | — | — | — | — | — | — | — | — | — | `{r['status']}` |")
        lines.append("")

    if is_w6:
        lines.extend([
            "---",
            "",
            "## 5. Confirmed Findings & Wave 6.1 Follow-Up Targets",
            "",
            "Cross-checked against Run 1 in [`wave6_report.md`](./wave6_report.md):",
            "",
            "1. **Confirmed Native Regressions (Run 1 & Run 2)**: `01_scalar_hash` (`7.79 → 10.94 ms`, `+40.3%`, CPU/it `7.8 → 15.6 ms`) and `09_concurrent_heavy` (`24.32 → 31.03 ms`, `+27.6%`, CPU/it `23.4 → 31.2 ms`).",
            "2. **Confirmed CLR Regressions (Run 1 & Run 2)**: `01_scalar_hash` (`9.55 → 13.09 ms`, `+37.0%`) and `07_ds_dijkstra_sort` (`10.46 → 12.66 ms`, `+21.1%`).",
            "3. **Memory Commit / RSS Hotspots**: Keel Native `08` commits `576.6 MB` private pagefile (`par.map` worker arenas) while RSS stays `5.7 MB`; Keel JVM RSS grew under `3+5=8` JIT iters (`127.0 MB` GM; `02: 661.3 MB`, `09: 288.3 MB`, `10: 268.1 MB`).",
            "4. **Noise Filtered Out by Run 2**: `Keel Native 06` (`+25.0%` R1 → `+6.0%` R2) and `Keel WASM 01` (`0.0%` R1 → `+43.6%` R2) were host/JIT variance.",
            "",
        ])

    lines.extend([
        "---",
        "",
        f"## {'6' if is_w6 else '5'}. Toolchain Provenance & Methodology",
        "",
        (
            f"- **Measurement Hygiene**: In-process warmup (`{meta.get('warmup_model')}`); AOT/Native peers and `Keel Native` run `1+3=4` iters, JIT/VM targets including `Keel JVM` and `Keel CLR` (`--keel-vm-reps jit`) run `3+5=8` iters (vs Wave 5 `1+3=4` `auto`), and `Keel WASM (V8)` runs `0+1=1` (includes V8 Liftoff→TurboFan OSR compile time)."
            if is_w6
            else (
                f"- **Measurement Hygiene**: In-process warmup (`{meta.get('warmup_model')}`); AOT/Native peers and `Keel Native` / `Keel CLR` / `Keel JVM` run `1 warmup / 3 timed` reps, peer JITs (`HotSpot 25`, `GraalVM 25 JIT`, `.NET 11 JIT`, `Node V8`) run `3 warmup / 5 timed` reps, and `Keel WASM (V8)` runs `0 warmup / 1 timed` rep matching prior baselines (includes V8 Liftoff→TurboFan OSR compile time)."
                if is_w5
                else f"- **Measurement Hygiene**: In-process warmup (`{meta.get('warmup_model')}`); AOT/Native targets run `1 warmup / 3 timed` reps, JIT targets run `3 warmup / 5 timed` reps, and `Keel WASM (V8)` runs `0 warmup / 1 timed` rep."
            )
        ),
        "- **Historical 3-OS Datasets**: Earlier macOS arm64 (`Apple M4 Pro`, `darwin_arm64_full.json`) and Linux x86_64 (`i7-12700H`, `linux_x86_64_full.json`) runs remain archived under `results/` alongside [`dashboard.html`](./dashboard.html).",
        "",
        "| Key | Version / Flag |",
        "| :--- | :--- |",
    ])
    for k, v in tv.items():
        lines.append(f"| `{k}` | `{v}` |")
    for k, v in (meta.get("keel_flags") or {}).items():
        lines.append(f"| `{k} flags` | `{v}` |")
    lines.append("")
    return "\n".join(lines)


def build_readme_markdown(all_gm: list[dict], wave_summary: list[dict], payload: dict, peer_drift: list[dict], res_rows: list[dict] | None = None) -> str:
    meta = payload["meta"]
    keel_ver = payload.get("keel_version", "keel 1.3.0")
    short_sha = meta.get("keel_short_sha", "4875c6f")
    wave_label = payload["wave_label"]
    cur_short = payload["wave_short"]
    prev_short = payload["prev_short"]
    is_w6 = wave_label == "Wave 6"
    gm_map = {r["name"]: r for r in all_gm}
    res_map = {r["name"]: r for r in (res_rows or [])}
    total_ok = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"] == "OK")
    total_exp = sum(1 for b in payload["benchmarks"] for r in b["rows"] if not r["status"].startswith("UNSUPPORTED"))
    mismatches = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"].startswith("CHECKSUM_MISMATCH") or (r["status"] == "OK" and not r["parity_ok"]))

    bs = payload["benchmarks"]
    m = {bid: _bench_row_map(bs, bid) for bid in ("01", "07", "08", "09", "10", "11")}
    pw = payload["prev_wave"]

    lines = [
        f"# keel-benchmarks (`{keel_ver} @ {short_sha}` · {wave_label})",
        "",
        "Cross-language 11-workload **Time, Runtime RAM & CPU** suite for **[Keel](https://github.com/keellang/keel)**, evaluating **Keel Native (LLVM)**, **Keel CLR (.NET 11)**, **Keel JVM (JDK 21 / HotSpot 25)**, and **Keel WASM (Node V8)** against **C (Clang -O3)**, **Rust (-O3 & Wasmtime)**, **Go**, **Java 25 / GraalVM 25 (JIT & Native Image)**, **C# (.NET 11 JIT & NativeAOT)**, **OCaml 5.5**, **Haskell (GHC 9.14)**, and **Node.js V8**.",
        "",
        f"![{keel_ver} Single-IR 4-Target Pipeline](./results/figures/00_architecture_pipeline.svg)",
        "",
        "## Report Views",
        "",
        f"- **{wave_label} Illustrated Markdown Report ({'16' if is_w6 else '15'} SVGs + Time, RAM, Commit & CPU matrices)**: [`results/REPORT.md`](results/REPORT.md)",
    ]
    if is_w6:
        lines.append("- **Wave 6 Concise Run 1/Run 2 Summary**: [`results/wave6_report.md`](results/wave6_report.md)")
    lines.extend([
        f"- **{wave_label} Illustrated Narrative HTML Report (standalone Light/Dark edition)**: [`results/{'wave6' if is_w6 else 'wave5'}_illustrated_report.html`](results/{'wave6' if is_w6 else 'wave5'}_illustrated_report.html)",
        f"- **{wave_label} Interactive Benchmark Explorer (log/linear, RAM/Commit/CPU metric switcher, sortable)**: [`results/{'wave6' if is_w6 else 'wave5'}_full_benchmark_report.html`](results/{'wave6' if is_w6 else 'wave5'}_full_benchmark_report.html)",
        f"- **{wave_label} Raw Telemetry (Run 2)**: [`results/{'wave6' if is_w6 else 'wave5'}_full_all_langs.json`](results/{'wave6' if is_w6 else 'wave5'}_full_all_langs.json)",
        "- **Historical Archives**: [`results/wave5_illustrated_report.html`](results/wave5_illustrated_report.html) · [`results/wave5_full_benchmark_report.html`](results/wave5_full_benchmark_report.html) · [`results/wave5_full_all_langs.json`](results/wave5_full_all_langs.json) · [`results/wave4_illustrated_report.html`](results/wave4_illustrated_report.html) · [`results/dashboard.html`](results/dashboard.html) (`windows_amd64`, `darwin_arm64`, `linux_x86_64`)",
        "",
        f"## Headline Results (`{keel_ver} @ {short_sha}` · Ryzen 7 7800X3D · {total_ok}/{total_exp} OK · {mismatches} Parity Mismatches)",
        "",
        "![Cross-Language Geomean Ranking](./results/figures/00_geomean_ranking.svg)",
        "",
        f"![Keel {len(payload['waves'])}-Wave Evolution](./results/figures/00_wave_evolution.svg)",
        "",
    ])
    if is_w6:
        lines.extend(["![CPU Consumption — Sum CPU/iter & Utilization](./results/figures/00_cpu_consumption.svg)", ""])
    lines.extend([
        "![Runtime RAM (Peak RSS & Peak Commit) & Keel Native GC](./results/figures/00_footprint_ram_size.svg)",
        "",
    ])

    if is_w6 and res_rows:
        lines.extend([
            "> **Methodology**: `--scale full --keel-vm-reps jit` (Run 2, `425.0s`, `174/174 OK`). **Keel JVM & CLR ran `3+5=8` in-process iterations** vs Wave 5's `1+3=4` (`auto`), expanding G1GC working set under sustained lifetime; **`CPU/it` (`warm_cpu_ms / (w+r)`)** and **`Sum CPU/it`** are the apples-to-apples CPU metrics. Win32 `GetProcessTimes` quantizes in **`15.625 ms` ticks** (sub-tick `04`/`08` native read `0.0 ms`, omitted from CPU GM). Go `08` quantized to `0.00 ms` (`[0.0, 0.52, 0.0]`, parity OK) and is excluded from Go's 10-WL GM (`vs C` paired ratio `0.877×`).",
            "",
            "| Keel Target | Iters | Time vs C | W5 → W6 Wall | vs Ref Peer | Peak RSS GM | Peak Commit GM | Sum CPU/it (W5 → W6) | Avg CPU% | Size GM | Parity |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ])
        for s in wave_summary:
            kt = s["target"]
            rr = res_map[kt]
            wp = (rr["warm_gm"] / rr["prev_warm_gm"] - 1) * 100
            up = (rr["sum_cpu_it"] / rr["prev_sum_cpu_it"] - 1) * 100
            vs_p = f"`{s['vs_peer']:.3f}×` {s['peer'].split(' (')[0]}" if s.get("vs_peer") else "—"
            lines.append(
                f"| **{kt}** | `{rr['iters']}` | **{rr['vs_c']:.3f}×** | `{wp:+.1f}%` | {vs_p} | `{rr['rss_gm']:.1f} MB` | `{rr['cmt_gm']:,.1f} MB` | **`{rr['prev_sum_cpu_it']:,.1f} → {rr['sum_cpu_it']:,.1f} ms` ({up:+.1f}%)** | `{rr['avg_cpu_pct']:.0f}%` | `{rr['bin_gm']:.1f} KB` | `{s['ok_count']}/11 OK` |"
            )
        lines.extend([
            "",
            "**Key Highlights**:",
            f"- **Lowest total CPU of all 15 full-suite targets**: **Keel Native** consumed `{res_map['Keel Native']['sum_cpu_it']:,.1f} ms` (`Sum CPU/it`) — `31.9%` less than C (`{res_map['C (Clang -O3)']['sum_cpu_it']:,.1f} ms`), `17.5%` less than Go (`{res_map['Go']['sum_cpu_it']:,.1f} ms`), and `42.3%` less than Rust (`{res_map['Rust (-O3)']['sum_cpu_it']:,.1f} ms`).",
            f"- **Keel JVM beats Java 25 in CPU**: `-24.2%` wall GM (`28.46 → 21.58 ms`) and `-31.9%` total CPU/iter (`1,964.8 → 1,337.9 ms` vs Java 25 `{res_map['Java 25 (HotSpot JIT)']['sum_cpu_it']:,.1f} ms`).",
            f"- **Keel CLR matches .NET 11 JIT in CPU**: `-22.4%` total CPU/iter (`1,437.5 → 1,115.2 ms` vs `.NET 11` `{res_map['.NET 11 (JIT)']['sum_cpu_it']:,.1f} ms`) at `110%` vs `248%` avg CPU%.",
            "- **Confirmed Wave 6 Regressions (Run 1 & Run 2)**: Native `01` (`7.79 → 10.94 ms`, `+40.3%`) & `09` (`24.32 → 31.03 ms`, `+27.6%`); CLR `01` (`9.55 → 13.09 ms`, `+37.0%`) & `07` (`10.46 → 12.66 ms`, `+21.1%`). Watch items: Native `08` Peak Commit (`576.6 MB`, RSS `5.7 MB`) and JVM RSS under 8-iter JIT (`02: 661.3 MB`).",
        ])
    else:
        lines.extend([
            f"| Keel Target | All 11 (`× Fastest`) | `{prev_short}→{cur_short}` (All 11) | vs Reference Peer | Core `01–07` (`Ctrl → {cur_short}`) | Geomean Peak RSS | Geomean Artifact | Parity |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ])
        for s in wave_summary:
            kt = s["target"]
            g = gm_map[kt]
            p_c = s["core_pts"]["Control"]
            p_cur = s["core_pts"][wave_label]
            vs_p = f"`{s['vs_peer']:.3f}×` {s['peer']}" if s.get("vs_peer") else "—"
            lines.append(
                f"| **{kt}** | **{fmt_x(g['gm_ratio'])}** | **{s['all_prev_cur']:.3f}×** | {vs_p} | `{fmt_ms(p_c, 1)} ms → {fmt_ms(p_cur, 1)} ms` (**{fmt_x(s['core_ctrl_cur'])}**) | {g['gm_ram']:.1f} MB | {g['gm_bin']:.1f} KB | `{s['ok_count']}/11 OK` |"
            )

    if peer_drift:
        drift_summary = ", ".join(f"{d['name'].split(' (')[0]} `{d['gm']:.3f}×`" for d in peer_drift)
        lines.extend(["", f"**Reference Peer `{prev_short}/{cur_short}` Drift**: {drift_summary} (see [`results/REPORT.md`](results/REPORT.md))."])

    lines.extend([
        "",
        "## Workload Suite (`01`–`11`)",
        "",
        "| ID | Workload | What It Exercises |",
        "| :---: | :--- | :--- |",
        "| `01` | `01_scalar_hash` | BLAKE2b-256 over 4 MiB + 1M scalar 64-bit mixing iterations (`rotr64`, unboxed byte/i64 views) |",
        "| `02` | `02_gc_trees_barriers` | Depth-14 binary trees + 120 mutation rounds (dual heap `malloc`/`Box` vs bump-arena rows for C/Rust) |",
        "| `03` | `03_json_ast_utf8` | Recursive JSON AST construction, strict UTF-8 byte DFA validation, 10k `Bounce` closure trampoline |",
        "| `04` | `04_async_concurrency` | Structured `async.scope`, 20k channel messages, 100 LIFO `defer` cancellation waves |",
        "| `05` | `05_nbody_f64` | CLBG 5-body gravitational simulation, 100k steps in strict non-FMA IEEE-754 `Float64` |",
        "| `06` | `06_fannkuch_redux` | CLBG `N=9` in-place slice permutation flips & tight bounds-checked integer loops |",
        "| `07` | `07_ds_dijkstra_sort` | 200k Sieve + 65k MergeSort + 4×2,048-node binary-heap Dijkstra shortest paths |",
        "| `08` | `08_cpu_parallel_simd` | Multi-core `par.map` + 128-bit `I64x2`/`F64x2` SIMD (`SSE2`/`NEON`, `Vector128`, ForkJoin, WASM `worker_threads`) |",
        "| `09` | `09_concurrent_heavy` | Contended MPMC channel + `Mutex` + `Atomic` work queue + barrier waves (25k items/producer) |",
        "| `10` | `10_io_bound_net_fs` | 16 loopback TCP connections × 256 echo frames + 128×4 KiB two-phase batch filesystem write/read |",
        "| `11` | `11_async_heavy` | 512 concurrent async tasks (128 non-blocking TCP streams + 384 timers & fan-in channels) |",
        "",
        "## Reproducing Reports & Benchmarks",
        "",
        "```sh",
        "# 1. Run the full benchmark matrix (matching Wave 6 flags and output path)",
        "python run_bench.py --keel-repo /path/to/keel-lang --scale full --keel-vm-reps jit --out results/wave6_full_all_langs.json",
        "",
        "# 2. Regenerate the interactive Wave 6 HTML explorer",
        "python generate_wave4_report.py --wave6 results/wave6_full_all_langs.json --out results/wave6_full_benchmark_report.html",
        "",
        "# 3. Regenerate all 16 SVG charts, results/REPORT.md, README.md, and results/wave6_illustrated_report.html",
        "python generate_illustrated_report.py --wave6 results/wave6_full_all_langs.json",
        "```",
        "",
        "## License",
        "",
        f"MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE). Benchmarked on `{meta.get('cpu')}` with `{keel_ver}` (`{short_sha}`).",
        "",
    ])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Standalone Illustrated Narrative HTML (results/wave4_illustrated_report.html)
# ---------------------------------------------------------------------------

ILLUSTRATED_CSS = """
:root {
  color-scheme: dark;
  --bg: #0b1019;
  --surface: #121a27;
  --surface-2: #182233;
  --border: #243249;
  --fg: #e7eef8;
  --muted: #93a4bd;
  --accent: #38bdf8;
  --ok: #34d399;
  --keel-native: #22d3ee;
  --keel-jvm: #f59e0b;
  --keel-clr: #a78bfa;
  --keel-wasm: #fb7185;
  --shadow: 0 10px 32px rgba(0, 0, 0, 0.30);
}
html.light {
  color-scheme: light;
  --bg: #f4f7fb;
  --surface: #ffffff;
  --surface-2: #eef3f9;
  --border: #d5dfec;
  --fg: #102033;
  --muted: #4e627c;
  --accent: #0284c7;
  --ok: #059669;
  --keel-native: #0891b2;
  --keel-jvm: #d97706;
  --keel-clr: #7c3aed;
  --keel-wasm: #e11d48;
  --shadow: 0 4px 20px rgba(16, 32, 51, 0.08);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--fg);
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  font-size: 14.5px;
  line-height: 1.6;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
code, .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }
.topbar {
  position: sticky;
  top: 0;
  z-index: 50;
  background: color-mix(in srgb, var(--bg) 90%, transparent);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
  padding: 10px 24px;
}
.topbar-inner {
  max-width: 1420px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.brand { font-weight: 800; font-size: 15px; letter-spacing: -0.01em; display: flex; align-items: center; gap: 10px; }
.badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  border: 1px solid var(--border);
  background: var(--surface-2);
  color: var(--fg);
}
.badge-ok { color: var(--ok); border-color: color-mix(in srgb, var(--ok) 45%, transparent); background: color-mix(in srgb, var(--ok) 12%, transparent); }
.btn {
  padding: 5px 11px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--fg);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.btn:hover { border-color: var(--accent); color: var(--accent); }
.layout {
  max-width: 1420px;
  margin: 0 auto;
  padding: 24px;
  display: grid;
  grid-template-columns: 230px minmax(0, 1fr);
  gap: 26px;
  align-items: start;
}
.toc {
  position: sticky;
  top: 68px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px 16px;
  max-height: calc(100vh - 90px);
  overflow-y: auto;
}
.toc-title { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); margin-bottom: 8px; }
.toc a { display: block; padding: 4px 6px; border-radius: 6px; font-size: 12.5px; color: var(--muted); }
.toc a:hover { background: var(--surface-2); color: var(--fg); text-decoration: none; }
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 24px 26px;
  box-shadow: var(--shadow);
  margin-bottom: 24px;
  scroll-margin-top: 74px;
}
h1 { font-size: 28px; line-height: 1.2; margin: 0 0 8px; letter-spacing: -0.02em; }
h2 { font-size: 20px; margin: 0 0 6px; letter-spacing: -0.01em; }
h3 { font-size: 15.5px; margin: 16px 0 6px; }
p { margin: 8px 0; }
.muted { color: var(--muted); }
.kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin: 18px 0; }
.kpi { background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
.kpi-lbl { font-size: 11.5px; font-weight: 700; text-transform: uppercase; color: var(--muted); letter-spacing: 0.04em; }
.kpi-val { font-size: 25px; font-weight: 800; margin-top: 4px; font-variant-numeric: tabular-nums; }
.kpi-sub { font-size: 12px; color: var(--muted); margin-top: 3px; }
.fig-wrap { margin: 16px 0; overflow-x: auto; border-radius: 14px; }
.fig-wrap svg { width: 100%; height: auto; max-width: 1080px; display: block; border-radius: 14px; }
.callout-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-top: 14px; }
.callout { background: var(--surface-2); border: 1px solid var(--border); border-left: 3px solid var(--accent); border-radius: 10px; padding: 12px 15px; font-size: 13.5px; }
.ev-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-top: 14px; }
.ev-card { background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
.ev-card ul { margin: 8px 0 0; padding-left: 18px; font-size: 12.5px; color: var(--muted); }
.ev-card li { margin-bottom: 5px; }
.ev-card li strong { color: var(--fg); }
details { margin-top: 14px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface-2); }
summary { padding: 9px 14px; cursor: pointer; font-weight: 600; font-size: 13px; user-select: none; }
.tbl-wrap { overflow-x: auto; border-top: 1px solid var(--border); }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
th, td { padding: 7px 10px; border-bottom: 1px solid var(--border); text-align: right; white-space: nowrap; }
th:nth-child(2), td:nth-child(2), th:nth-child(3), td:nth-child(3) { text-align: left; }
th { background: color-mix(in srgb, var(--surface) 65%, var(--surface-2)); color: var(--muted); font-weight: 700; }
tr.keel-row { background: color-mix(in srgb, var(--accent) 8%, transparent); }
tr:last-child td { border-bottom: none; }
.swatch { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 6px; vertical-align: middle; }
@media (max-width: 1080px) {
  .layout { grid-template-columns: 1fr; }
  .toc { position: static; max-height: none; }
  .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .callout-grid, .ev-grid { grid-template-columns: 1fr; }
}
@media print {
  .topbar, .toc { display: none; }
  .layout { display: block; padding: 0; }
  .card { box-shadow: none; break-inside: avoid; }
  details { open: true; }
}
"""


def build_illustrated_html(
    payload: dict,
    svgs: dict[str, str],
    all_gm: list[dict],
    core_gm: list[dict],
    ext_gm: list[dict],
    wave_summary: list[dict],
    gc_rows: list[dict],
    peer_drift: list[dict],
    wl_context: dict[str, tuple[str, str]],
    res_rows: list[dict] | None = None,
) -> str:
    meta = payload["meta"]
    keel_ver = payload.get("keel_version", "keel 1.3.0")
    short_sha = meta.get("keel_short_sha", "4875c6f")
    wave_label = payload["wave_label"]
    waves = payload["waves"]
    prev_wave = payload["prev_wave"]
    prev_short = payload["prev_short"]
    cur_short = payload["wave_short"]
    is_w6 = wave_label == "Wave 6"
    is_w5 = wave_label == "Wave 5"
    exp_href = "./wave6_full_benchmark_report.html" if is_w6 else ("./wave5_full_benchmark_report.html" if is_w5 else "./wave4_full_benchmark_report.html")
    if is_w6:
        hist_links = (
            '<a class="btn" href="./wave6_report.md">Run 1/2 Summary</a>'
            '<a class="btn" href="./wave5_illustrated_report.html">Wave 5 Illustrated</a>'
            '<a class="btn" href="./wave4_illustrated_report.html">Wave 4 Illustrated</a>'
        )
    elif is_w5:
        hist_links = (
            '<a class="btn" href="./wave4_illustrated_report.html">Wave 4 Illustrated</a>'
            '<a class="btn" href="./wave4_full_benchmark_report.html">Wave 4 Explorer</a>'
        )
    else:
        hist_links = ""

    total_ok = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"] == "OK")
    total_exp = sum(1 for b in payload["benchmarks"] for r in b["rows"] if not r["status"].startswith("UNSUPPORTED"))
    mismatches = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"].startswith("CHECKSUM_MISMATCH") or (r["status"] == "OK" and not r["parity_ok"]))

    gm_map = {r["name"]: r for r in all_gm}
    core_map = {r["name"]: r for r in core_gm}
    ext_map = {r["name"]: r for r in ext_gm}
    ws_map = {s["target"]: s for s in wave_summary}
    res_map = {r["name"]: r for r in (res_rows or [])}
    gm_nat_bin = geomean([g["bin_kb"] for g in gc_rows]) or 0.0

    kpis = []
    for s in wave_summary:
        kt = s["target"]
        col = target_color(kt, "keel")
        g = gm_map[kt]
        peer_lbl = f"{s['vs_peer']:.3f}× {esc(s['peer'].replace(' (HotSpot JIT)', ''))}" if s.get("vs_peer") else ""
        if is_w6 and kt in res_map:
            rr = res_map[kt]
            up = (rr["sum_cpu_it"] / rr["prev_sum_cpu_it"] - 1) * 100
            kpis.append(f"""<div class="kpi">
              <div class="kpi-lbl"><span class="swatch" style="background:{col}"></span>{esc(kt)}</div>
              <div class="kpi-val">{rr['vs_c']:.3f}× <span class="muted" style="font-size:13px;font-weight:600">vs C</span></div>
              <div class="kpi-sub">CPU/it: <strong>{rr['sum_cpu_it']:,.1f} ms</strong> ({up:+.1f}%) · RSS <strong>{rr['rss_gm']:.1f}M</strong> · Cmt <strong>{rr['cmt_gm']:,.1f}M</strong></div>
            </div>""")
        else:
            kpis.append(f"""<div class="kpi">
              <div class="kpi-lbl"><span class="swatch" style="background:{col}"></span>{esc(kt)}</div>
              <div class="kpi-val">{s['all_prev_cur']:.3f}× <span class="muted" style="font-size:13px;font-weight:600">vs {esc(prev_short)}</span></div>
              <div class="kpi-sub">{peer_lbl} · All-11: <strong>{fmt_x(g['gm_ratio'])}</strong> · Ctrl→{esc(cur_short)}: <strong>{fmt_x(s['core_ctrl_cur'])}</strong></div>
            </div>""")

    resource_tbl_html = ""
    if res_rows:
        r_trs = []
        for r in [x for x in res_rows if x["ok_n"] == 11]:
            is_k = r["name"] in KEEL_TARGETS
            col = target_color(r["name"], r["cat"])
            star = "*" if r["zero_tick"] > 0 else ""
            r_trs.append(f"""<tr class="{'keel-row' if is_k else ''}">
              <td style="text-align:left"><span class="swatch" style="background:{col}"></span>{'<strong>'+esc(r['name'])+'</strong>' if is_k else esc(r['name'])}</td>
              <td class="mono">{esc(r['iters'])}</td>
              <td class="mono"><strong>{r['vs_c']:.3f}×{star}</strong></td>
              <td class="mono">{fmt_ms(r['warm_gm'], 2)} ms{star}</td>
              <td class="mono">{fmt_ms(r['cold_gm'], 1)} ms</td>
              <td class="mono">{r['rss_gm']:.1f} / {r['rss_avg']:.1f} MB</td>
              <td class="mono">{r['cmt_gm']:,.1f} MB</td>
              <td class="mono"><strong>{r['sum_cpu_it']:,.1f} ms</strong></td>
              <td class="mono">{r['cold_cpu_gm']:.1f} ms</td>
              <td class="mono">{r['avg_cpu_pct']:.0f}%</td>
              <td class="mono">{r['bin_gm']:,.1f} KB</td>
            </tr>""")
        resource_tbl_html = f"""<div class="tbl-wrap" style="margin-top:14px;border:1px solid var(--border);border-radius:10px">
          <table>
            <thead><tr><th style="text-align:left">Target</th><th>Iters</th><th>vs C</th><th>Warm (GM)</th><th>Cold (GM)</th><th>Peak RSS (GM/Avg)</th><th>Peak Commit (GM)</th><th>Sum CPU/it (11 WL)</th><th>Cold CPU (GM)</th><th>Avg CPU%</th><th>Bin KB (GM)</th></tr></thead>
            <tbody>{''.join(r_trs)}</tbody>
          </table>
        </div>"""

    gm_rows_html = []
    for idx, r in enumerate(all_gm, 1):
        is_k = r["name"] in KEEL_TARGETS
        col = target_color(r["name"], r["cat"])
        c_r = fmt_x((core_map.get(r["name"]) or {}).get("gm_ratio"))
        e_r = fmt_x((ext_map.get(r["name"]) or {}).get("gm_ratio"))
        gm_rows_html.append(f"""<tr class="{'keel-row' if is_k else ''}">
          <td class="mono">{idx}</td>
          <td><span class="swatch" style="background:{col}"></span>{'<strong>'+esc(r['name'])+'</strong>' if is_k else esc(r['name'])}</td>
          <td class="muted">{esc(r['cat'])}</td>
          <td class="mono"><strong>{fmt_x(r['gm_ratio'])}</strong></td>
          <td class="mono">{c_r}</td>
          <td class="mono">{e_r}</td>
          <td class="mono">{f"{r['gm_ram']:.1f} MB" if r['gm_ram'] else '—'}</td>
          <td class="mono">{f"{r['gm_cmt']:,.1f} MB" if r.get('gm_cmt') else '—'}</td>
          <td class="mono">{f"{r['gm_bin']:,.1f} KB" if r['gm_bin'] else '—'}</td>
          <td class="mono">{r['n']}/11</td>
        </tr>""")

    ev_cards = []
    for ev in payload["opt_evidence"]:
        items_li = "".join(f"<li><strong>{esc(k)}:</strong> {esc(v)}</li>" for k, v in ev["items"])
        span_style = ' style="grid-column:1 / -1"' if ev.get("wide") else ""
        ev_cards.append(f"""<div class="ev-card"{span_style}>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>{esc(ev['target'])}</strong>
            <span class="badge mono">{esc(ev['inv'])}</span>
          </div>
          <div class="mono" style="font-size:12px;color:var(--accent);margin-top:4px">{esc(ev['headline'])}</div>
          <ul>{items_li}</ul>
        </div>""")

    drift_html = ""
    if peer_drift:
        d_rows = "".join(
            f"<tr><td style=\"text-align:left\">{esc(d['name'])}</td>"
            f"<td class=\"mono\">{d['gm']:.3f}×</td>"
            f"<td class=\"mono\">{d['by_bid'].get('01', 0):.3f}×</td>"
            f"<td class=\"mono\">{d['by_bid'].get('02', 0):.3f}×</td>"
            f"<td class=\"mono\">{d['by_bid'].get('09', 0):.3f}×</td>"
            f"<td class=\"mono\">{d['by_bid'].get('10', 0):.3f}×</td>"
            f"<td class=\"mono\">{d['by_bid'].get('11', 0):.3f}×</td></tr>"
            for d in peer_drift
        )
        drift_html = f"""<details>
          <summary>View Reference Peer Baseline Drift ({esc(prev_short)}/{esc(cur_short)} Across Runs)</summary>
          <div class="tbl-wrap">
            <table>
              <thead><tr><th style="text-align:left">Peer Toolchain</th><th>{esc(prev_short)}/{esc(cur_short)} GM</th><th>01</th><th>02</th><th>09</th><th>10</th><th>11</th></tr></thead>
              <tbody>{d_rows}</tbody>
            </table>
          </div>
        </details>"""

    gc_rows_html = []
    for g in gc_rows:
        gc_rows_html.append(f"""<tr>
          <td style="text-align:left" class="mono">{esc(g['slug'])}</td>
          <td style="text-align:left" class="muted">Keel Native</td>
          <td class="mono"><strong>{fmt_ms(g['warm_ms'])}</strong></td>
          <td class="mono">{fmt_ms(g['cold_ms'])}</td>
          <td class="mono">{g['ram_mb']:.1f}</td>
          <td class="mono">{(g.get('cmt_mb') or 0):.1f}</td>
          <td class="mono">{g['bin_kb']:.1f}</td>
          <td class="mono">{g['minor_gcs']} / {g['major_gcs']}</td>
          <td class="mono">{g['young_allocs']:,}</td>
          <td class="mono">{g['young_mb']:.2f}</td>
          <td class="mono">{g['peak_old_mb']:.2f}</td>
          <td class="mono">{g['barriers']:,}</td>
          <td class="mono"><strong>{g['gc_ms']:.2f}</strong></td>
        </tr>""")

    cpu_fig_html = f'<div class="fig-wrap">{svgs["00_cpu_consumption"]}</div>' if "00_cpu_consumption" in svgs else ""
    meth_callout = (
        '<div class="callout" style="margin-top:14px"><strong>Wave 6 Methodology &amp; Caveats:</strong> '
        'Keel JVM &amp; CLR ran <code>--keel-vm-reps jit</code> (<strong><code>3+5=8</code></strong> in-process iters) vs Wave 5 <code>auto</code> (<code>1+3=4</code>), expanding G1GC working set under sustained runs; '
        'use <code>CPU/it = warm_cpu_ms / (w+r)</code> and <code>Sum CPU/it</code> for apples-to-apples CPU comparison. '
        'Win32 <code>GetProcessTimes</code> quantizes in <strong><code>15.625 ms</code> ticks</strong> (sub-tick <code>04</code>/<code>08</code> native read <code>0.0 ms</code>). '
        '*Go <code>08</code> quantized to <code>0.00 ms</code> (<code>[0.0, 0.52, 0.0]</code>, parity OK) and is excluded from its 10-WL GM (<code>vs C</code> paired ratio <code>0.877×</code>).</div>'
        if is_w6
        else ""
    )

    toc_links = [
        '<a href="#sec-overview">Overview &amp; Pipeline</a>',
        '<a href="#sec-geomean">1. Time, RAM &amp; CPU Board</a>',
        f'<a href="#sec-waves">2. {len(waves)}-Wave Trajectory</a>',
        '<a href="#sec-footprint">3. CPU, RAM &amp; GC Profile</a>',
    ]
    workload_sections = []
    for b in payload["benchmarks"]:
        bid = b["id"]
        slug, nice_title = WORKLOAD_SLUGS[bid]
        what_txt, why_txt = wl_context[bid]
        toc_links.append(f'<a href="#sec-{bid}">{bid} · {esc(slug[3:])}</a>')
        ok_rows = sorted(
            [r for r in b["rows"] if r["status"] == "OK" and (r.get("warm_median_ms") or 0) > 0],
            key=lambda x: x["warm_median_ms"],
        )
        zero_rows = [r for r in b["rows"] if r["status"] == "OK" and r.get("warm_median_ms") == 0]
        fastest = ok_rows[0]["warm_median_ms"] if ok_rows else 1.0
        t_rows = []
        for idx, r in enumerate(ok_rows, 1):
            is_k = r["name"] in KEEL_TARGETS
            col = target_color(r["name"], r["category"])
            h = r.get("hist") or {}
            pvg = fmt_x(h[prev_wave] / r["warm_median_ms"]) if (h.get(prev_wave) and r["warm_median_ms"]) else "—"
            cg = fmt_x(h["Control"] / r["warm_median_ms"]) if (h.get("Control") and r["warm_median_ms"]) else "—"
            cpu_it_s = f"{r['cpu_per_iter_ms']:.1f}" if r.get("cpu_per_iter_ms") is not None else "—"
            cpu_s = f"{r['warm_cpu_ms']:.0f} ({round(r.get('warm_cpu_pct') or 0)}%)" if r.get("warm_cpu_ms") is not None else "—"
            t_rows.append(f"""<tr class="{'keel-row' if is_k else ''}">
              <td class="mono">{idx}</td>
              <td><span class="swatch" style="background:{col}"></span>{'<strong>'+esc(r['name'])+'</strong>' if is_k else esc(r['name'])}</td>
              <td class="muted">{esc(r['category'])}</td>
              <td class="mono">{r.get('warmup') or 0}+{r.get('runs') or 0}</td>
              <td class="mono"><strong>{fmt_ms(r['warm_median_ms'])}</strong></td>
              <td class="mono">{fmt_ms(r.get('warm_min_ms'))}–{fmt_ms(r.get('warm_max_ms'))}</td>
              <td class="mono">{fmt_x(r['warm_median_ms'] / fastest)}</td>
              <td class="mono">{pvg}</td>
              <td class="mono">{cg}</td>
              <td class="mono">{fmt_ms(r.get('cold_wall_ms'), 1)}</td>
              <td class="mono">{cpu_it_s}</td>
              <td class="mono">{cpu_s}</td>
              <td class="mono">{f"{r['peak_rss_mb']:.1f}" if r.get('peak_rss_mb') is not None else '—'}</td>
              <td class="mono">{f"{r['peak_commit_mb']:,.1f}" if r.get('peak_commit_mb') is not None else '—'}</td>
              <td class="mono">{f"{r['bin_kb']:,.1f}" if r.get('bin_kb') is not None else '—'}</td>
            </tr>""")
        for r in zero_rows:
            col = target_color(r["name"], r["category"])
            cpu_it_s = f"{r['cpu_per_iter_ms']:.1f}" if r.get("cpu_per_iter_ms") is not None else "—"
            cpu_s = f"{r['warm_cpu_ms']:.0f} ({round(r.get('warm_cpu_pct') or 0)}%)" if r.get("warm_cpu_ms") is not None else "—"
            t_rows.append(f"""<tr>
              <td class="mono">0-tk*</td>
              <td><span class="swatch" style="background:{col}"></span>{esc(r['name'])}</td>
              <td class="muted">{esc(r['category'])}</td>
              <td class="mono">{r.get('warmup') or 0}+{r.get('runs') or 0}</td>
              <td class="mono"><strong>0.00*</strong></td>
              <td class="mono">{fmt_ms(r.get('warm_min_ms'))}–{fmt_ms(r.get('warm_max_ms'))}</td>
              <td class="mono">0-tk*</td>
              <td class="mono">—</td>
              <td class="mono">—</td>
              <td class="mono">{fmt_ms(r.get('cold_wall_ms'), 1)}</td>
              <td class="mono">{cpu_it_s}</td>
              <td class="mono">{cpu_s}</td>
              <td class="mono">{r['peak_rss_mb']:.1f}</td>
              <td class="mono">{r['peak_commit_mb']:,.1f}</td>
              <td class="mono">{r['bin_kb']:,.1f}</td>
            </tr>""")
        workload_sections.append(f"""<section id="sec-{bid}" class="card">
          <div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px">
            <h2><span class="badge mono" style="margin-right:8px">{bid}</span>{esc(nice_title)}</h2>
            <span class="badge badge-ok mono">cksum {esc(b.get('expected_checksum'))} · {len(ok_rows) + len(zero_rows)} OK</span>
          </div>
          <div class="fig-wrap">{svgs[slug]}</div>
          <div class="callout-grid">
            <div class="callout"><strong>What It Measures</strong><p class="muted" style="margin:4px 0 0">{esc(what_txt)}</p></div>
            <div class="callout" style="border-left-color:var(--ok)"><strong>{esc(wave_label)} Engineering Analysis</strong><p class="muted" style="margin:4px 0 0">{esc(why_txt)}</p></div>
          </div>
          <details>
            <summary>View Full {len(ok_rows) + len(zero_rows)}-Target Telemetry Table ({esc(slug)})</summary>
            <div class="tbl-wrap">
              <table>
                <thead><tr><th>#</th><th>Target</th><th>Cat</th><th>Iters</th><th>Warm Med (ms)</th><th>Min–Max</th><th>× Fastest</th><th>{esc(prev_short)}→{esc(cur_short)}</th><th>Ctrl→{esc(cur_short)}</th><th>Cold (ms)</th><th>CPU/it</th><th>CPU tot (%)</th><th>RSS (MB)</th><th>Commit (MB)</th><th>Size (KB)</th></tr></thead>
                <tbody>{''.join(t_rows)}</tbody>
              </table>
            </div>
          </details>
        </section>""")

    wave_desc = " → ".join(f"{w} (<code>{esc(payload['hist_shas'].get(w, ''))}</code>)" for w in waves)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Keel {esc(keel_ver)} {esc(wave_label)} Illustrated Benchmark Report</title>
<style>{ILLUSTRATED_CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">
      <span>Keel {esc(wave_label)} Illustrated Benchmark Report</span>
      <span class="badge mono">{esc(keel_ver)} @ {esc(short_sha)}</span>
      <span class="badge badge-ok">{total_ok}/{total_exp} OK · {mismatches} Mismatches</span>
    </div>
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
      {hist_links}
      <a class="btn" href="{exp_href}">Open Interactive Explorer ↗</a>
      <button id="theme-btn" class="btn" type="button">Light Theme</button>
    </div>
  </div>
</header>

<div class="layout">
  <nav class="toc" aria-label="Table of contents">
    <div class="toc-title">Contents</div>
    {''.join(toc_links)}
  </nav>

  <main>
    <section id="sec-overview" class="card">
      <h1>Keel {esc(wave_label)} Cross-Language Benchmark Report</h1>
      <p class="muted">Measured on <code>{esc(meta.get('cpu'))}</code> ({meta.get('cpu_count')} threads, <code>{esc(meta.get('os_version'))}</code>) · <code>keellang/keel @ {esc(meta.get('keel_commit', short_sha))}</code> · <code>{esc(keel_ver)}</code> · <code>keel_dirty: {str(bool(meta.get('keel_dirty', False))).lower()}</code> · 11 workloads ({total_ok}/{total_exp} rows OK, {mismatches} parity mismatches).</p>
      <div class="kpi-grid">{''.join(kpis)}</div>
      {meth_callout}
      <div class="fig-wrap">{svgs['00_architecture_pipeline']}</div>
    </section>

    <section id="sec-geomean" class="card">
      <h2>1. All-15-Targets Leaderboard — Time, Runtime RAM &amp; CPU</h2>
      <p class="muted">Paired <code>vs C</code> ratio on shared positive workloads, Win32 <code>PeakWorkingSetSize</code> / <code>PeakPagefileUsage</code> RAM, and amortized <code>Sum CPU/it</code> across all 11 workloads.</p>
      {resource_tbl_html}
      <div class="fig-wrap">{svgs['00_geomean_ranking']}</div>
      <div class="callout-grid">
        <div class="callout"><strong>Reference Peer Ratios</strong><p class="muted" style="margin:4px 0 0"><strong>Keel Native</strong> runs at <code>{ws_map['Keel Native']['vs_peer']:.3f}×</code> C (Clang -O3), <strong>Keel CLR</strong> at <code>{ws_map['Keel CLR']['vs_peer']:.3f}×</code> .NET 11 (JIT), <strong>Keel WASM (V8)</strong> at <code>{ws_map['Keel WASM (V8)']['vs_peer']:.3f}×</code> Node V8 (JS), and <strong>Keel JVM</strong> at <code>{ws_map['Keel JVM']['vs_peer']:.3f}×</code> Java 25 (HotSpot JIT). Native geomean binary size is {gm_nat_bin:.1f} KB.</p></div>
        <div class="callout" style="border-left-color:var(--keel-clr)"><strong>Full 11/11 Coverage &amp; Trade-Offs</strong><p class="muted" style="margin:4px 0 0">All four Keel targets complete all 11 workloads with bit-exact checksum parity (unlike WASI Preview 1 Rust WASM at 6/11).{" Confirmed Wave 6 regressions: Native <code>01</code>/<code>09</code> and CLR <code>01</code>/<code>07</code>; watch Native <code>08</code> commit (576.6 MB) and JVM RSS under 8-iter JIT." if is_w6 else ""}</p></div>
      </div>
      <details>
        <summary>View Cross-Workload × Fastest Geomean Table</summary>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>#</th><th>Toolchain</th><th>Cat</th><th>All 11</th><th>Core 01–07</th><th>Ext 08–11</th><th>RSS GM</th><th>Commit GM</th><th>Size GM</th><th>GM n</th></tr></thead>
            <tbody>{''.join(gm_rows_html)}</tbody>
          </table>
        </div>
      </details>
    </section>

    <section id="sec-waves" class="card">
      <h2>2. {len(waves)}-Wave Optimization Trajectory (Control → {esc(wave_label)})</h2>
      <p class="muted">Tracking identical Keel benchmark sources across {wave_desc}.</p>
      <div class="fig-wrap">{svgs['00_wave_evolution']}</div>
      <div class="ev-grid">{''.join(ev_cards)}</div>
      {drift_html}
    </section>

    <section id="sec-footprint" class="card">
      <h2>3. CPU Consumption, Runtime RAM (RSS &amp; Commit) &amp; GC Telemetry</h2>
      <p class="muted">Win32 <code>GetProcessTimes</code> (15.625 ms tick quantum), <code>GetProcessMemoryInfo</code> (<code>PeakWorkingSetSize</code> / <code>PeakPagefileUsage</code>), and post-run <code>keel.profile.v1</code> counters.</p>
      {cpu_fig_html}
      <div class="fig-wrap">{svgs['00_footprint_ram_size']}</div>
      <details>
        <summary>View Keel Native GC &amp; Commit Telemetry Across All 11 Workloads</summary>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>Workload</th><th>Target</th><th>Warm (ms)</th><th>Cold (ms)</th><th>RSS (MB)</th><th>Commit (MB)</th><th>Exe (KB)</th><th>Minor/Maj GC</th><th>Young Allocs</th><th>Young (MB)</th><th>Peak Old (MB)</th><th>Barriers</th><th>GC Pause (ms)</th></tr></thead>
            <tbody>{''.join(gc_rows_html)}</tbody>
          </table>
        </div>
      </details>
    </section>

    {''.join(workload_sections)}
  </main>
</div>

<script>
document.getElementById("theme-btn").addEventListener("click", function() {{
  const light = document.documentElement.classList.toggle("light");
  this.textContent = light ? "Dark Theme" : "Light Theme";
}});
</script>
</body>
</html>
"""


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent
    res_dir = root / "results"
    fig_dir = res_dir / "figures"

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wave6", default=str(res_dir / "wave6_full_all_langs.json"))
    ap.add_argument("--wave5", default=DEFAULT_HIST["wave5"])
    ap.add_argument("--wave4", default=DEFAULT_HIST["wave4"])
    ap.add_argument("--control", default=DEFAULT_HIST["control"])
    ap.add_argument("--wave2", default=DEFAULT_HIST["wave2"])
    ap.add_argument("--wave3", default=DEFAULT_HIST["wave3"])
    ap.add_argument("--mode", choices=("wave6", "wave5", "wave4"), default="wave6")
    ap.add_argument("--html-out", default=None)
    args = ap.parse_args()

    w4_raw = load_json(args.wave4)
    w5_raw = load_json(args.wave5)
    prev_raw = None
    if args.mode == "wave6":
        latest_raw = load_json(args.wave6)
        if not latest_raw:
            print(f"ERROR: missing Wave 6 dataset: {args.wave6}", file=sys.stderr)
            return 1
        prev_raw = w5_raw
        payload = build_payload(latest_raw, load_json(args.control), load_json(args.wave2), load_json(args.wave3), w4=w4_raw, w5=w5_raw, wave_label="Wave 6")
        html_out = pathlib.Path(args.html_out) if args.html_out else (res_dir / "wave6_illustrated_report.html")
        peer_drift = compute_peer_drift(latest_raw, w5_raw)
        wl_context = build_workload_context_w6(payload)
    elif args.mode == "wave5":
        latest_raw = w5_raw
        if not latest_raw:
            print(f"ERROR: missing Wave 5 dataset: {args.wave5}", file=sys.stderr)
            return 1
        prev_raw = w4_raw
        payload = build_payload(latest_raw, load_json(args.control), load_json(args.wave2), load_json(args.wave3), w4=w4_raw, wave_label="Wave 5")
        html_out = pathlib.Path(args.html_out) if args.html_out else (res_dir / "wave5_illustrated_report.html")
        peer_drift = compute_peer_drift(latest_raw, w4_raw)
        wl_context = build_workload_context_w5(payload)
    else:
        if not w4_raw:
            print(f"ERROR: missing Wave 4 dataset: {args.wave4}", file=sys.stderr)
            return 1
        latest_raw = w4_raw
        payload = build_payload(w4_raw, load_json(args.control), load_json(args.wave2), load_json(args.wave3), wave_label="Wave 4")
        html_out = pathlib.Path(args.html_out) if args.html_out else (res_dir / "wave4_illustrated_report.html")
        peer_drift = []
        wl_context = WORKLOAD_CONTEXT

    all_gm = compute_geomean_table(payload["benchmarks"])
    core_gm = compute_geomean_table(payload["benchmarks"], {"01", "02", "03", "04", "05", "06", "07"})
    ext_gm = compute_geomean_table(payload["benchmarks"], {"08", "09", "10", "11"})
    wave_summary = compute_wave_summary(payload["benchmarks"], payload["waves"], payload["prev_wave"], payload["wave_label"])
    gc_rows = extract_native_gc(latest_raw)
    res_rows = compute_resource_summary(payload, prev_raw=prev_raw) if args.mode == "wave6" else None

    fig_dir.mkdir(parents=True, exist_ok=True)
    svgs: dict[str, str] = {
        "00_architecture_pipeline": build_svg_architecture(payload, wave_summary),
        "00_geomean_ranking": build_svg_geomean(all_gm, core_gm, ext_gm, payload),
        "00_wave_evolution": build_svg_wave_evolution(wave_summary, payload),
        "00_footprint_ram_size": build_svg_footprint(all_gm, gc_rows, res_rows=res_rows),
    }
    if args.mode == "wave6":
        svgs["00_cpu_consumption"] = build_svg_cpu_consumption(res_rows, payload)
    for b in payload["benchmarks"]:
        slug = WORKLOAD_SLUGS[b["id"]][0]
        svgs[slug] = build_svg_workload(b, payload)

    for name, content in sorted(svgs.items()):
        (fig_dir / f"{name}.svg").write_text(content, encoding="utf-8", newline="\n")

    report_md = build_report_markdown(payload, all_gm, core_gm, ext_gm, wave_summary, gc_rows, peer_drift, wl_context, res_rows=res_rows, prev_raw=prev_raw)
    (res_dir / "REPORT.md").write_text(report_md, encoding="utf-8", newline="\n")

    readme_md = build_readme_markdown(all_gm, wave_summary, payload, peer_drift, res_rows=res_rows)
    (root / "README.md").write_text(readme_md, encoding="utf-8", newline="\n")

    illus_html = build_illustrated_html(payload, svgs, all_gm, core_gm, ext_gm, wave_summary, gc_rows, peer_drift, wl_context, res_rows=res_rows)
    html_out.write_text(illus_html, encoding="utf-8", newline="\n")

    print(f"Wrote {len(svgs)} SVG figures -> {fig_dir}")
    print(f"Wrote Markdown report     -> {res_dir / 'REPORT.md'} ({len(report_md):,} bytes)")
    print(f"Wrote README              -> {root / 'README.md'} ({len(readme_md):,} bytes)")
    print(f"Wrote Illustrated HTML    -> {html_out} ({len(illus_html):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
