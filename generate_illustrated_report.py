#!/usr/bin/env python3
"""Generate illustrated benchmark deliverables for keel-benchmarks v1.0.1.

Reads the authoritative Wave 4 + historical Control/Wave 2/Wave 3 JSON datasets
(shared with generate_wave4_report.py) and produces:
  1. results/figures/*.svg               (15 standalone GitHub-safe vector charts)
  2. results/REPORT.md                   (full illustrated Markdown report)
  3. results/wave4_illustrated_report.html (standalone editorial HTML report)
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
    build_payload,
    load_json,
)

BENCH_VERSION = "v1.0.1"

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
        ok = [r for r in b["rows"] if r["status"] == "OK" and (r.get("warm_median_ms") or 0) > 0 and not r["name"].endswith(", Arena)")]
        if not ok:
            continue
        best = min(r["warm_median_ms"] for r in ok)
        for r in ok:
            rec = by_target.setdefault(
                r["name"],
                {"name": r["name"], "cat": r["category"], "ratios": [], "ms": [], "rams": [], "bins": []},
            )
            rec["ratios"].append(r["warm_median_ms"] / best)
            rec["ms"].append(r["warm_median_ms"])
            if (r.get("peak_rss_mb") or 0) > 0:
                rec["rams"].append(r["peak_rss_mb"])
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
            "gm_bin": geomean(rec["bins"]),
            "n": len(rec["ratios"]),
        })
    rows.sort(key=lambda x: x["gm_ratio"] if x["gm_ratio"] is not None else 1e9)
    return rows


def compute_wave_summary(benchmarks: list[dict]) -> list[dict]:
    core_ids = {"01", "02", "03", "04", "05", "06", "07"}
    waves = ("Control", "Wave 2", "Wave 3", "Wave 4")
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
        # All-available W3->W4 geomean (01..11 where both W3 and W4 exist)
        w3_ratios = []
        ctrl_ratios = []
        ok_count = 0
        for b in benchmarks:
            r = next((x for x in b["rows"] if x["name"] == kt and x["status"] == "OK"), None)
            if not r or not r.get("warm_median_ms"):
                continue
            ok_count += 1
            h = r.get("hist") or {}
            if (h.get("Wave 3") or 0) > 0:
                w3_ratios.append(h["Wave 3"] / r["warm_median_ms"])
            if (h.get("Control") or 0) > 0:
                ctrl_ratios.append(h["Control"] / r["warm_median_ms"])
        out.append({
            "target": kt,
            "core_pts": pts,
            "core_w3_w4": (pts["Wave 3"] / pts["Wave 4"]) if pts["Wave 3"] and pts["Wave 4"] else None,
            "core_ctrl_w4": (pts["Control"] / pts["Wave 4"]) if pts["Control"] and pts["Wave 4"] else None,
            "all_w3_w4": geomean(w3_ratios),
            "all_w3_n": len(w3_ratios),
            "all_ctrl_w4": geomean(ctrl_ratios),
            "ok_count": ok_count,
        })
    return out


def extract_native_gc(w4_raw: dict) -> list[dict]:
    rows = []
    for bid in sorted(w4_raw.get("benchmarks", {})):
        bobj = w4_raw["benchmarks"][bid]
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


def build_svg_architecture() -> str:
    W, H = 1080, 340
    boxes = [
        ("Keel Source (.keel)", "5-Axis Orthogonal Core", "Data ⊂ Sendable · / {IO, Async, Mut}", 28, 96, 215, 96, "#38bdf8"),
        ("Semantic Verified SSA IR", "Single Lowering + Z3 Hints", "opaque enum Verified · FV-4 (34/34)", 276, 96, 235, 96, "#34d399"),
    ]
    targets = [
        ("Keel Native (INV-083)", "LLVM -O3 · ABI v2 · Inline Ticks · TBAA · IOCP", "01-11: 11/11 OK · 06: 11.34ms · 08: 0.57ms", 552, 82, 500, 52, PALETTE["Keel Native"]),
        ("Keel CLR (INV-082)", ".NET 11 CoreCLR · Roslyn+CIL · Vector128 · ValueTask", "01-11: 11/11 OK · 08: 1.23ms (271×) · 01: 14.16ms", 552, 142, 500, 52, PALETTE["Keel CLR"]),
        ("Keel JVM (INV-081)", "JDK 21 / API 34 · Classfile 65 · ForkJoin · NIO", "01-11: 11/11 OK · 08: 4.83ms (64×) · 05: 36.28ms", 552, 202, 500, 52, PALETTE["Keel JVM"]),
        ("Keel WASM (INV-084)", "Wasm 1.0 MVP (V8) · Stackifier · worker_threads", "01-11: 11/11 OK · 08: 12.50ms (263×) · 07: 22.79ms", 552, 262, 500, 52, PALETTE["Keel WASM (V8)"]),
    ]
    parts = []
    for t, sub1, sub2, x, y, bw, bh, col in boxes:
        parts.append(f'  <rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="10" fill="{PALETTE["panel"]}" stroke="{col}" stroke-width="1.8"/>')
        parts.append(f'  <text x="{x + 14}" y="{y + 28}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13.5" font-weight="700">{esc(t)}</text>')
        parts.append(f'  <text x="{x + 14}" y="{y + 50}" fill="{col}" font-family="{FONT_SANS}" font-size="12" font-weight="600">{esc(sub1)}</text>')
        parts.append(f'  <text x="{x + 14}" y="{y + 72}" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{esc(sub2)}</text>')

    # Proof / seed box under source+IR
    parts.append(f'  <rect x="28" y="214" width="483" height="100" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}" stroke-width="1.5"/>')
    parts.append(f'  <text x="42" y="238" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Zero-OCaml Self-Hosted Fixed Point &amp; Mechanized Soundness</text>')
    parts.append(f'  <text x="42" y="260" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5">• 59 Rocq 9.1 / Iris 4.5 / CompCert / VST theorems (Admitted = 0) · ABI v2 2 MiB inline bump nursery</text>')
    parts.append(f'  <text x="42" y="280" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5">• Bit-exact checksum parity across all 11 workloads × 16 peer toolchains (174/174 rows OK, 0 mismatches)</text>')
    parts.append(f'  <text x="42" y="300" fill="{PALETTE["accent"]}" font-family="{FONT_MONO}" font-size="11">Host: Ryzen 7 7800X3D (16 threads, Windows 11) · keel 1.2.0 @ 400cb6c · --scale full</text>')

    # Arrows
    parts.append(f'  <line x1="243" y1="144" x2="274" y2="144" stroke="{PALETTE["accent"]}" stroke-width="2.2"/>')
    parts.append(f'  <polygon points="276,144 268,139 268,149" fill="{PALETTE["accent"]}"/>')

    for t, sub1, sub2, x, y, bw, bh, col in targets:
        cy = y + bh // 2
        parts.append(f'  <path d="M511,144 C532,144 530,{cy} 550,{cy}" fill="none" stroke="{col}" stroke-width="1.8"/>')
        parts.append(f'  <polygon points="{x},{cy} {x - 7},{cy - 4} {x - 7},{cy + 4}" fill="{col}"/>')
        parts.append(f'  <rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="9" fill="{PALETTE["panel"]}" stroke="{col}" stroke-width="1.6"/>')
        parts.append(f'  <text x="{x + 14}" y="{y + 20}" fill="{col}" font-family="{FONT_SANS}" font-size="13" font-weight="700">{esc(t)}</text>')
        parts.append(f'  <text x="{x + 185}" y="{y + 20}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11">{esc(sub2)}</text>')
        parts.append(f'  <text x="{x + 14}" y="{y + 39}" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11.5">{esc(sub1)}</text>')

    return svg_shell(
        W,
        H,
        "Keel v1.2.0 Single-IR 4-Target Compilation & Wave 1–4 Optimization Pipeline",
        "One verified SSA pipeline compiles unchanged Keel source to Native LLVM, .NET 11 CLR, JDK 21 JVM, and WebAssembly MVP",
        "\n".join(parts),
    )


def build_svg_geomean(all_gm: list[dict], core_gm: list[dict], ext_gm: list[dict]) -> str:
    core_map = {r["name"]: r["gm_ratio"] for r in core_gm}
    ext_map = {r["name"]: r["gm_ratio"] for r in ext_gm}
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
        "Cross-Language Geomean Ranking Across All 11 Workloads (keel 1.2.0 · Ryzen 7 7800X3D)",
        "Normalized to fastest toolchain on each workload (1.00× = best) · Includes Core 01–07, Extended 08–11, Geomean Peak RSS & Artifact Size",
        "\n".join(parts),
    )


def build_svg_wave_evolution(wave_summary: list[dict], hist_shas: dict[str, str]) -> str:
    W, H = 1080, 410
    waves = ["Control", "Wave 2", "Wave 3", "Wave 4"]
    # Left panel: 01-07 geomean line chart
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
        parts.append(f'  <text x="{cx:.1f}" y="{B + 18}" text-anchor="middle" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">{esc(wk)}</text>')
        parts.append(f'  <text x="{cx:.1f}" y="{B + 32}" text-anchor="middle" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="10">{esc(sha)}</text>')

    for s in wave_summary:
        col = target_color(s["target"], "keel")
        pts = [(i, s["core_pts"][w]) for i, w in enumerate(waves) if s["core_pts"].get(w)]
        d = " ".join(f'{"M" if k == 0 else "L"}{x_at(i):.1f},{y_at(v):.1f}' for k, (i, v) in enumerate(pts))
        parts.append(f'  <path d="{d}" fill="none" stroke="{col}" stroke-width="2.6" stroke-linejoin="round"/>')
        for i, v in pts:
            cx, cy = x_at(i), y_at(v)
            parts.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{col}" stroke="{PALETTE["panel"]}" stroke-width="1.5"/>')
            if i in (0, len(waves) - 1):
                anch = "start" if i == 0 else "end"
                dx = 6 if i == 0 else -6
                parts.append(f'  <text x="{cx + dx:.1f}" y="{cy - 7:.1f}" text-anchor="{anch}" fill="{col}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700">{fmt_ms(v, 1)}ms</text>')

    # Right panel: Summary speedup cards + headline Wave 4 breakthroughs
    parts.append(f'  <rect x="576" y="78" width="480" height="312" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="594" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Cumulative Ctrl → Wave 4 &amp; Wave 3 → Wave 4 Speedups</text>')

    headers = [("Target", 594, "start"), ("Ctrl", 760, "end"), ("Wave 4", 842, "end"), ("W3→W4", 936, "end"), ("Ctrl→W4", 1038, "end")]
    for lbl, hx, anch in headers:
        parts.append(f'  <text x="{hx}" y="122" text-anchor="{anch}" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11" font-weight="600">{lbl}</text>')
    parts.append(f'  <line x1="594" y1="128" x2="1040" y2="128" stroke="{PALETTE["border"]}"/>')

    for idx, s in enumerate(wave_summary):
        ry = 150 + idx * 30
        col = target_color(s["target"], "keel")
        p_ctrl = s["core_pts"]["Control"]
        p_w4 = s["core_pts"]["Wave 4"]
        parts.append(f'  <rect x="594" y="{ry - 10}" width="9" height="9" rx="2" fill="{col}"/>')
        parts.append(f'  <text x="610" y="{ry - 1}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="12" font-weight="700">{esc(s["target"])}</text>')
        parts.append(f'  <text x="760" y="{ry - 1}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11.5">{fmt_ms(p_ctrl, 1)}ms</text>')
        parts.append(f'  <text x="842" y="{ry - 1}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11.5" font-weight="700">{fmt_ms(p_w4, 1)}ms</text>')
        parts.append(f'  <text x="936" y="{ry - 1}" text-anchor="end" fill="{col}" font-family="{FONT_MONO}" font-size="11.5" font-weight="700">{fmt_x(s["all_w3_w4"])}</text>')
        parts.append(f'  <text x="1038" y="{ry - 1}" text-anchor="end" fill="{col}" font-family="{FONT_MONO}" font-size="12" font-weight="700">{fmt_x(s["core_ctrl_w4"])}</text>')

    highlights = [
        ("08 SIMD + Multi-Core", "CLR 331.9→1.23ms (270.8×) · WASM 3290.5→12.50ms (263.3×) · JVM 308.2→4.83ms (63.8×)", PALETTE["Keel CLR"]),
        ("06 Fannkuch TBAA+Ticks", "Keel Native 44.90→11.34ms (3.96× vs W3, 30.6× vs Ctrl) — beats HotSpot 25", PALETTE["Keel Native"]),
        ("04 / 09 Coroutine & MPMC", "Keel CLR 04: 89.78→8.98ms (10.0×), 09: 127.0→27.55ms (4.61×) via Step_<id>", PALETTE["Keel JVM"]),
        ("10 & 11 Full I/O Parity", "All 4 targets (Native IOCP, JVM NIO, CLR ValueTask, WASM node:net) 100% OK", PALETTE["Keel WASM (V8)"]),
    ]
    parts.append(f'  <line x1="594" y1="262" x2="1040" y2="262" stroke="{PALETTE["border"]}"/>')
    for idx, (hl_t, hl_s, col) in enumerate(highlights):
        hy = 282 + idx * 27
        parts.append(f'  <circle cx="600" cy="{hy - 4}" r="3.5" fill="{col}"/>')
        parts.append(f'  <text x="610" y="{hy}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="700">{esc(hl_t)}:</text>')
        parts.append(f'  <text x="758" y="{hy}" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11">{esc(hl_s)}</text>')

    ws_map = {s["target"]: s for s in wave_summary}
    return svg_shell(
        W,
        H,
        "Keel 4-Wave Performance Evolution (Control → Wave 2 → Wave 3 → Wave 4 / v1.2.0)",
        f"Core 01–07 geomean drops {fmt_x(ws_map['Keel Native']['core_ctrl_w4'])} on Native, {fmt_x(ws_map['Keel JVM']['core_ctrl_w4'])} on JVM, {fmt_x(ws_map['Keel CLR']['core_ctrl_w4'])} on CLR, and {fmt_x(ws_map['Keel WASM (V8)']['core_ctrl_w4'])} on WASM; Wave 4 unlocks 4-target 10/11 I/O",
        "\n".join(parts),
    )


def build_svg_footprint(all_gm: list[dict], gc_rows: list[dict]) -> str:
    W, H = 1080, 490
    ram_sorted = sorted([r for r in all_gm if r["gm_ram"]], key=lambda x: x["gm_ram"])
    max_ram = max(r["gm_ram"] for r in ram_sorted)

    parts = [
        f'  <rect x="24" y="78" width="510" height="392" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>',
        f'  <text x="40" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Geomean Peak RSS Across Workloads (MB, lower is leaner)</text>',
    ]
    lx, bw = 205, 235
    for idx, r in enumerate(ram_sorted):
        y = 116 + idx * 20
        is_k = r["name"] in KEEL_TARGETS
        col = target_color(r["name"], r["cat"])
        w = log_bar_width(r["gm_ram"], max_ram, bw, floor=1.0)
        parts.append(f'  <text x="{lx - 8}" y="{y + 12}" text-anchor="end" fill="{col if is_k else PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11" font-weight="{"700" if is_k else "400"}">{esc(r["name"])}</text>')
        parts.append(f'  <rect x="{lx}" y="{y + 2}" width="{w:.1f}" height="12" rx="3" fill="{col}" opacity="{"1.0" if is_k else "0.78"}"/>')
        parts.append(f'  <text x="{lx + w + 6:.1f}" y="{y + 12}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="10.5" font-weight="{"700" if is_k else "400"}">{r["gm_ram"]:.1f} MB</text>')

    # Right panel: Keel Native GC profile ledger across 01..11
    parts.append(f'  <rect x="550" y="78" width="506" height="392" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="566" y="99" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="13" font-weight="700">Keel Native Generational GC &amp; Binary Footprint (keel.profile.v1)</text>')
    cols = [("Bench", 566, "start"), ("Warm", 698, "end"), ("RSS", 760, "end"), ("Minor/Maj", 836, "end"), ("Young MB", 914, "end"), ("GC ms", 976, "end"), ("Exe KB", 1040, "end")]
    for lbl, cx, anch in cols:
        parts.append(f'  <text x="{cx}" y="122" text-anchor="{anch}" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.5" font-weight="600">{lbl}</text>')
    parts.append(f'  <line x1="566" y1="128" x2="1040" y2="128" stroke="{PALETTE["border"]}"/>')

    for idx, g in enumerate(gc_rows):
        y = 149 + idx * 27
        if idx % 2 == 1:
            parts.append(f'  <rect x="558" y="{y - 14}" width="490" height="24" rx="4" fill="{PALETTE["card"]}" opacity="0.45"/>')
        short_name = g["slug"][:16]
        gc_tag = f'{g["minor_gcs"]}/{g["major_gcs"]}'
        gc_col = PALETTE["ok"] if g["gc_ms"] == 0 else PALETTE["Keel Native"]
        parts.append(f'  <text x="566" y="{y}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11">{esc(short_name)}</text>')
        parts.append(f'  <text x="698" y="{y}" text-anchor="end" fill="{PALETTE["Keel Native"]}" font-family="{FONT_MONO}" font-size="11" font-weight="700">{fmt_ms(g["warm_ms"])}</text>')
        parts.append(f'  <text x="760" y="{y}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11">{g["ram_mb"]:.1f}M</text>')
        parts.append(f'  <text x="836" y="{y}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{gc_tag}</text>')
        parts.append(f'  <text x="914" y="{y}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{g["young_mb"]:.1f}M</text>')
        parts.append(f'  <text x="976" y="{y}" text-anchor="end" fill="{gc_col}" font-family="{FONT_MONO}" font-size="11" font-weight="600">{g["gc_ms"]:.2f}</text>')
        parts.append(f'  <text x="1040" y="{y}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{g["bin_kb"]:.0f}K</text>')

    parts.append(f'  <text x="566" y="454" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11">8 of 11 workloads incur 0.00 ms GC pause; major GC = 0 across all 11 workloads (919–1,011 KB standalone .exe).</text>')

    return svg_shell(
        W,
        H,
        "Memory Footprint (Peak RSS), Self-Contained Binary Size & Keel Native GC Telemetry",
        "Keel Native averages ~956 KB per standalone executable with zero major GCs across the entire 11-workload suite",
        "\n".join(parts),
    )


def build_svg_workload(b: dict) -> str:
    bid = b["id"]
    slug, nice_title = WORKLOAD_SLUGS[bid]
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
        f'  <text x="{lx}" y="94" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="11">Warm Median Latency (ms, log scale · C / 2 / 3 = Keel Control / W2 / W3)</text>',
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
            for wk, tag in (("Control", "C"), ("Wave 2", "2"), ("Wave 3", "3")):
                hv = r["hist"].get(wk)
                if isinstance(hv, (int, float)) and hv > 0:
                    hx = lx + log_bar_width(hv, max_v, bw)
                    parts.append(f'  <line x1="{hx:.1f}" y1="{y + 3}" x2="{hx:.1f}" y2="{y + 20}" stroke="{PALETTE["muted"]}" stroke-width="1.3" stroke-dasharray="2,2"/>')
        ratio = val / fastest if fastest > 0 else None
        parts.append(f'  <text x="{lx + w + 6:.1f}" y="{y + 16}" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11" font-weight="{"700" if is_k else "400"}">{fmt_ms(val)}ms ({fmt_x(ratio)})</text>')

    # Right panel: Keel 4-Wave trajectory mini-chart + 4-target telemetry box
    parts.append(f'  <rect x="686" y="76" width="370" height="{H - 94}" rx="10" fill="{PALETTE["panel"]}" stroke="{PALETTE["border"]}"/>')
    parts.append(f'  <text x="702" y="97" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="12.5" font-weight="700">Keel 4-Target Wave Trajectory</text>')

    waves = ["Control", "Wave 2", "Wave 3", "Wave 4"]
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
    parts.append(f'  <text x="702" y="304" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.5" font-weight="600">Keel Target</text>')
    parts.append(f'  <text x="848" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.5" font-weight="600">Wave 4</text>')
    parts.append(f'  <text x="920" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.5" font-weight="600">vs W3</text>')
    parts.append(f'  <text x="988" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.5" font-weight="600">vs Ctrl</text>')
    parts.append(f'  <text x="1040" y="304" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_SANS}" font-size="10.5" font-weight="600">RAM</text>')

    for idx, r in enumerate(k_rows):
        ky = 326 + idx * 26
        col = target_color(r["name"], "keel")
        w4v = r.get("warm_median_ms")
        h = r.get("hist") or {}
        w3g = fmt_x(h["Wave 3"] / w4v) if (h.get("Wave 3") and w4v) else ("NEW" if w4v else "—")
        cg = fmt_x(h["Control"] / w4v) if (h.get("Control") and w4v) else "—"
        ram_s = f'{r["peak_rss_mb"]:.0f}M' if r.get("peak_rss_mb") else "—"
        short_k = r["name"].replace("Keel ", "").replace(" (V8)", "")
        parts.append(f'  <rect x="702" y="{ky - 9}" width="8" height="8" rx="2" fill="{col}"/>')
        parts.append(f'  <text x="716" y="{ky}" fill="{PALETTE["fg"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">{esc(short_k)}</text>')
        parts.append(f'  <text x="848" y="{ky}" text-anchor="end" fill="{col}" font-family="{FONT_MONO}" font-size="11" font-weight="700">{fmt_ms(w4v)}ms</text>')
        parts.append(f'  <text x="920" y="{ky}" text-anchor="end" fill="{PALETTE["fg"]}" font-family="{FONT_MONO}" font-size="11">{w3g}</text>')
        parts.append(f'  <text x="988" y="{ky}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{cg}</text>')
        parts.append(f'  <text x="1040" y="{ky}" text-anchor="end" fill="{PALETTE["muted"]}" font-family="{FONT_MONO}" font-size="11">{ram_s}</text>')

    best_row = ok_rows[0] if ok_rows else None
    sub = f"Checksum {b.get('expected_checksum') or '—'} · {len(ok_rows)} OK toolchains · Fastest: {best_row['name']} ({fmt_ms(best_row['warm_median_ms'])} ms)" if best_row else ""
    return svg_shell(W, H, f"[{bid}] {nice_title}", sub, "\n".join(parts))


# ---------------------------------------------------------------------------
# Markdown Generators (results/REPORT.md & README.md)
# ---------------------------------------------------------------------------

def build_report_markdown(payload: dict, all_gm: list[dict], core_gm: list[dict], ext_gm: list[dict], wave_summary: list[dict], gc_rows: list[dict]) -> str:
    meta = payload["meta"]
    tv = meta.get("tool_versions", {})
    core_map = {r["name"]: r for r in core_gm}
    ext_map = {r["name"]: r for r in ext_gm}

    total_ok = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"] == "OK")
    total_exp = sum(1 for b in payload["benchmarks"] for r in b["rows"] if not r["status"].startswith("UNSUPPORTED"))
    mismatches = sum(1 for b in payload["benchmarks"] for r in b["rows"] if r["status"] == "OK" and not r["parity_ok"])

    lines = [
        f"# Keel v1.2.0 Illustrated Benchmark Report (`keel-benchmarks {BENCH_VERSION}`)",
        "",
        f"Comprehensive 11-workload cross-language performance and footprint report for **Keel v1.2.0** (`keellang/keel @ {meta.get('keel_short_sha', '400cb6c')}`, Native ABI v2 + 128-bit portable SIMD + Wave 1–4 4-target optimizations), derived directly from [`wave4_full_benchmark_report.html`](./wave4_full_benchmark_report.html) and [`wave4_full_all_langs.json`](./wave4_full_all_langs.json).",
        "",
        f"- **Verification Status**: **{total_ok}/{total_exp} target rows `OK`**, **{mismatches} checksum mismatches** across 11 workloads (`01`–`11`).",
        f"- **Reference Host**: `{meta.get('cpu')}` ({meta.get('cpu_count')} logical threads, `{meta.get('os_version')}`, quiet-host `--scale full`).",
        "- **Interactive Views**: [`wave4_illustrated_report.html`](./wave4_illustrated_report.html) (standalone illustrated editorial HTML) · [`wave4_full_benchmark_report.html`](./wave4_full_benchmark_report.html) (sortable/filterable interactive dashboard) · [`dashboard.html`](./dashboard.html) (historical 3-OS archive).",
        "",
        "![Keel v1.2.0 4-Target Pipeline](./figures/00_architecture_pipeline.svg)",
        "",
        "---",
        "",
        "## 1. Cross-Language Geomean Ranking (`01`–`11`)",
        "",
        "![Cross-Language Geomean Ranking](./figures/00_geomean_ranking.svg)",
        "",
        "Each workload is normalized to the fastest toolchain on that workload (`1.00×` = fastest), then aggregated via geometric mean so short sub-millisecond kernels (`08`) and multi-hundred-millisecond I/O workloads (`10`) carry equal proportional weight.",
        "",
        "| Rank | Toolchain / Target | Category | All 11 (`× Fastest`) | Core `01–07` | Extended `08–11` | Geomean RAM (MB) | Geomean Artifact (KB) | Completed |",
        "| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for idx, r in enumerate(all_gm, 1):
        is_k = r["name"] in KEEL_TARGETS
        nm = f"**{r['name']}**" if is_k else r["name"]
        c_gm = fmt_x((core_map.get(r["name"]) or {}).get("gm_ratio"))
        e_gm = fmt_x((ext_map.get(r["name"]) or {}).get("gm_ratio"))
        ram_s = f"{r['gm_ram']:.1f}" if r["gm_ram"] else "—"
        bin_s = f"{r['gm_bin']:.1f}" if r["gm_bin"] else "—"
        lines.append(f"| {idx} | {nm} | `{r['cat']}` | **{fmt_x(r['gm_ratio'])}** | {c_gm} | {e_gm} | {ram_s} | {bin_s} | {r['n']}/11 |")

    gm_map = {r["name"]: r for r in all_gm}
    kn_all = fmt_x(gm_map["Keel Native"]["gm_ratio"])
    kn_core = fmt_x(core_map["Keel Native"]["gm_ratio"])
    kclr_all = fmt_x(gm_map["Keel CLR"]["gm_ratio"])
    kclr_core = fmt_x(core_map["Keel CLR"]["gm_ratio"])
    kjvm_all = fmt_x(gm_map["Keel JVM"]["gm_ratio"])
    kjvm_core = fmt_x(core_map["Keel JVM"]["gm_ratio"])
    gh_all = fmt_x(gm_map["Haskell (GHC -O2)"]["gm_ratio"])
    gh_core = fmt_x(core_map["Haskell (GHC -O2)"]["gm_ratio"])
    oc_all = fmt_x(gm_map["OCaml 5.5"]["gm_ratio"])
    oc_core = fmt_x(core_map["OCaml 5.5"]["gm_ratio"])
    nd_all = fmt_x(gm_map["Node V8 (JS)"]["gm_ratio"])

    lines.extend([
        "",
        "### Key Cross-Language Findings",
        "",
        f"- **Keel Native (`{kn_all}` geomean across all 11 workloads; `{kn_core}` on `01–07`)** outperforms **Haskell GHC 9.14** (`{gh_all}`), **OCaml 5.5** (`{oc_all}`), and **Node V8 JS** (`{nd_all}`), while maintaining a 100% safe generational GC (`0` major GCs across all 11 tests) and a ~956 KB self-contained binary.",
        f"- **Keel CLR (`{kclr_all}` overall; `{kclr_core}` on `01–07`)** and **Keel JVM (`{kjvm_all}` overall; `{kjvm_core}` on `01–07`)** compile the exact same verified Keel SSA IR to `.NET 11` CIL and `JDK 21` classfiles (major 65), surpassing native-compiled **Haskell GHC** (`{gh_core}`) and **OCaml 5.5** (`{oc_core}`) on the `01–07` core suite.",
        "- **Full 11/11 Workload Coverage on All 4 Keel Targets**: Unlike `Rust WASM (Wasmtime)` (limited to `6/11` workloads because WASI Preview 1 lacks multi-core shared-memory threads and async TCP sockets), `Keel WASM (V8)` completes all `11/11` workloads using `Wasm_abi` v3 + `worker_threads` + `node:net` (note: Keel WASM runs `0w/1r` including V8 Liftoff→TurboFan OSR compile time).",
        "",
        "---",
        "",
        "## 2. Four-Wave Optimization Trajectory (`Control` → `Wave 4`)",
        "",
        "![Keel 4-Wave Evolution](./figures/00_wave_evolution.svg)",
        "",
        "| Keel Target | Control (`4edb2f2`) | Wave 2 (`4d59d0a`) | Wave 3 (`1b6189c`) | Wave 4 (`400cb6c`) | Wave 3 → Wave 4 (All) | Control → Wave 4 (`01–07`) | Workloads `OK` |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for s in wave_summary:
        p = s["core_pts"]
        lines.append(
            f"| **{s['target']}** | {fmt_ms(p['Control'], 1)} ms | {fmt_ms(p['Wave 2'], 1)} ms | {fmt_ms(p['Wave 3'], 1)} ms | **{fmt_ms(p['Wave 4'], 1)} ms** | **{fmt_x(s['all_w3_w4'])}** ({s['all_w3_n']} tests) | **{fmt_x(s['core_ctrl_w4'])}** | {s['ok_count']}/11 |"
        )

    lines.extend([
        "",
        "### Wave 4 Architectural Evidence (`INV-081` .. `INV-084`)",
        "",
    ])
    for ev in OPT_EVIDENCE:
        lines.append(f"#### {ev['target']} — `{ev['inv']}`")
        lines.append(f"- **Headline shifts**: `{ev['headline']}`")
        for k, v in ev["items"]:
            lines.append(f"- **{k}**: {v}")
        lines.append("")

    lines.extend([
        "---",
        "",
        "## 3. Memory Footprint, Binary Size & Keel Native GC Telemetry",
        "",
        "![Memory Footprint & Keel Native GC](./figures/00_footprint_ram_size.svg)",
        "",
        "`KEEL_RT_PROFILE` executes in an isolated unmeasured pass after timed runs so `@keel_fast_call_ok` (`fastcc`) remains active during latency measurement.",
        "",
        "| Workload | Warm Med (ms) | Cold Wall (ms) | Peak RSS (MB) | Binary (KB) | Minor GCs | Major GCs | Young Allocs | Young (MB) | Promoted Objs | Peak Old (MB) | Write Barriers | GC Pause (ms) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for g in gc_rows:
        lines.append(
            f"| `{g['slug']}` | **{fmt_ms(g['warm_ms'])}** | {fmt_ms(g['cold_ms'])} | {g['ram_mb']:.1f} | {g['bin_kb']:.1f} | {g['minor_gcs']} | {g['major_gcs']} | {g['young_allocs']:,} | {g['young_mb']:.2f} | {g['promoted_objs']:,} | {g['peak_old_mb']:.2f} | {g['barriers']:,} | **{g['gc_ms']:.2f}** |"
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
        what_txt, why_txt = WORKLOAD_CONTEXT[bid]
        ok_rows = sorted(
            [r for r in b["rows"] if r["status"] == "OK" and (r.get("warm_median_ms") or 0) > 0],
            key=lambda x: x["warm_median_ms"],
        )
        unsup_rows = [r for r in b["rows"] if r not in ok_rows]
        fastest = ok_rows[0]["warm_median_ms"] if ok_rows else 1.0

        lines.extend([
            f"### `{bid}` — {nice_title}",
            "",
            f"![{slug}](./figures/{slug}.svg)",
            "",
            f"- **Workload Profile**: {what_txt} Expected output checksum: `{b.get('expected_checksum')}`.",
            f"- **Wave 4 Analysis**: {why_txt}",
            "",
            "| # | Target / Toolchain | Cat | Warm Med (ms) | Min–Max (ms) | × Fastest | W3→W4 | Ctrl→W4 | Cold (ms) | CPU (ms / %) | RAM (MB) | Size (KB) | Parity |",
            "| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ])
        for idx, r in enumerate(ok_rows, 1):
            is_k = r["name"] in KEEL_TARGETS
            nm = f"**{r['name']}**" if is_k else r["name"]
            med = fmt_ms(r["warm_median_ms"])
            mm = f"{fmt_ms(r.get('warm_min_ms'))}–{fmt_ms(r.get('warm_max_ms'))}"
            rat = fmt_x(r["warm_median_ms"] / fastest)
            h = r.get("hist") or {}
            w3g = fmt_x(h["Wave 3"] / r["warm_median_ms"]) if (h.get("Wave 3") and r["warm_median_ms"]) else "—"
            cg = fmt_x(h["Control"] / r["warm_median_ms"]) if (h.get("Control") and r["warm_median_ms"]) else "—"
            cold = fmt_ms(r.get("cold_wall_ms"), 1)
            cpu = f"{r['warm_cpu_ms']:.0f} ({round(r.get('warm_cpu_pct') or 0)}%)" if r.get("warm_cpu_ms") is not None else "—"
            ram = f"{r['peak_rss_mb']:.1f}" if r.get("peak_rss_mb") is not None else "—"
            kb = f"{r['bin_kb']:.1f}" if r.get("bin_kb") is not None else "—"
            par = "`OK`" if r.get("parity_ok") else "`MISMATCH`"
            lines.append(f"| {idx} | {nm} | `{r['category']}` | **{med}** | {mm} | {rat} | {w3g} | {cg} | {cold} | {cpu} | {ram} | {kb} | {par} |")
        for r in unsup_rows:
            lines.append(f"| — | {r['name']} | `{r['category']}` | — | — | — | — | — | — | — | — | — | `{r['status']}` |")
        lines.append("")

    lines.extend([
        "---",
        "",
        "## 5. Toolchain Provenance & Methodology",
        "",
        f"- **Measurement Hygiene**: In-process warmup (`{meta.get('warmup_model')}`); AOT/Native targets run `1 warmup / 3 timed` reps, JIT targets (`HotSpot 25`, `GraalVM 25 JIT`, `.NET 11 JIT`, `Keel JVM`, `Keel CLR`, `Node V8`) run `3 warmup / 5 timed` reps, and `Keel WASM (V8)` runs `0 warmup / 1 timed` rep matching historical Control/Wave 2/Wave 3 baselines.",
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


def build_readme_markdown(all_gm: list[dict], wave_summary: list[dict], payload: dict) -> str:
    meta = payload["meta"]
    gm_map = {r["name"]: r for r in all_gm}
    lines = [
        f"# keel-benchmarks (`{BENCH_VERSION}` · Keel `v1.2.0`)",
        "",
        "Cross-language 11-workload performance & footprint suite for **[Keel](https://github.com/keellang/keel)**, evaluating **Keel Native (LLVM / ABI v2)**, **Keel CLR (.NET 11)**, **Keel JVM (JDK 21 / HotSpot 25)**, and **Keel WASM (Node V8)** against **C (Clang -O3)**, **Rust (-O3 & Wasmtime)**, **Go**, **Java 25 / GraalVM 25 (JIT & Native Image)**, **C# (.NET 11 JIT & NativeAOT)**, **OCaml 5.5**, **Haskell (GHC 9.14)**, and **Node.js V8**.",
        "",
        "![Keel v1.2.0 Single-IR 4-Target Pipeline](./results/figures/00_architecture_pipeline.svg)",
        "",
        "## Report Views",
        "",
        "- **Illustrated Markdown Report (GitHub-native SVG charts + per-workload analysis)**: [`results/REPORT.md`](results/REPORT.md)",
        "- **Illustrated Narrative HTML Report (standalone Light/Dark editorial edition)**: [`results/wave4_illustrated_report.html`](results/wave4_illustrated_report.html)",
        "- **Interactive Benchmark Explorer (log/linear, metric switcher, sortable columns)**: [`results/wave4_full_benchmark_report.html`](results/wave4_full_benchmark_report.html)",
        "- **Raw Telemetry & Historical 3-OS Archives**: [`results/wave4_full_all_langs.json`](results/wave4_full_all_langs.json) · [`results/dashboard.html`](results/dashboard.html) (`windows_amd64`, `darwin_arm64`, `linux_x86_64`)",
        "",
        "## Headline Results (`keel 1.2.0 @ 400cb6c` · Ryzen 7 7800X3D · 174/174 OK · 0 Parity Mismatches)",
        "",
        "![Cross-Language Geomean Ranking](./results/figures/00_geomean_ranking.svg)",
        "",
        "![Keel 4-Wave Evolution](./results/figures/00_wave_evolution.svg)",
        "",
        "| Keel Target | All 11 (`× Fastest`) | Core `01–07` Geomean (`Ctrl → W4`) | Cumulative Speedup | Geomean Peak RSS | Geomean Artifact | Parity |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]
    for s in wave_summary:
        kt = s["target"]
        g = gm_map[kt]
        p_c = s["core_pts"]["Control"]
        p_4 = s["core_pts"]["Wave 4"]
        lines.append(
            f"| **{kt}** | **{fmt_x(g['gm_ratio'])}** | `{fmt_ms(p_c, 1)} ms → {fmt_ms(p_4, 1)} ms` | **{fmt_x(s['core_ctrl_w4'])}** (`{fmt_x(s['all_w3_w4'])}` vs W3) | {g['gm_ram']:.1f} MB | {g['gm_bin']:.1f} KB | `{s['ok_count']}/11 OK` |"
        )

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
        "# 1. Run the full benchmark matrix (or --scale smoke --only 01,06)",
        "python3 run_bench.py --keel-repo /path/to/keel-lang --scale full",
        "",
        "# 2. Regenerate the interactive Wave 4 HTML explorer",
        "python3 generate_wave4_report.py --wave4 results/wave4_full_all_langs.json --out results/wave4_full_benchmark_report.html",
        "",
        "# 3. Regenerate all 15 SVG charts, results/REPORT.md, README.md, and results/wave4_illustrated_report.html",
        "python3 generate_illustrated_report.py",
        "```",
        "",
        "## License",
        "",
        f"MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`) — see [LICENSE](LICENSE). Benchmarked on `{meta.get('cpu')}` with `{meta.get('tool_versions', {}).get('keel', 'keel 1.2.0')}`.",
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
) -> str:
    meta = payload["meta"]
    gm_map = {r["name"]: r for r in all_gm}
    core_map = {r["name"]: r for r in core_gm}
    ext_map = {r["name"]: r for r in ext_gm}

    kpis = []
    for s in wave_summary:
        kt = s["target"]
        col = target_color(kt, "keel")
        g = gm_map[kt]
        kpis.append(f"""<div class="kpi">
          <div class="kpi-lbl"><span class="swatch" style="background:{col}"></span>{esc(kt)}</div>
          <div class="kpi-val">{fmt_x(s['core_ctrl_w4'])} <span class="muted" style="font-size:13px;font-weight:600">vs Ctrl</span></div>
          <div class="kpi-sub">All-11 rank: <strong>{fmt_x(g['gm_ratio'])}</strong> · W3→W4: <strong style="color:{col}">{fmt_x(s['all_w3_w4'])}</strong> · {s['ok_count']}/11 OK</div>
        </div>""")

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
          <td class="mono">{f"{r['gm_bin']:.1f} KB" if r['gm_bin'] else '—'}</td>
          <td class="mono">{r['n']}/11</td>
        </tr>""")

    ev_cards = []
    for ev in OPT_EVIDENCE:
        items_li = "".join(f"<li><strong>{esc(k)}:</strong> {esc(v)}</li>" for k, v in ev["items"])
        ev_cards.append(f"""<div class="ev-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>{esc(ev['target'])}</strong>
            <span class="badge mono">{esc(ev['inv'])}</span>
          </div>
          <div class="mono" style="font-size:12px;color:var(--accent);margin-top:4px">{esc(ev['headline'])}</div>
          <ul>{items_li}</ul>
        </div>""")

    gc_rows_html = []
    for g in gc_rows:
        gc_rows_html.append(f"""<tr>
          <td style="text-align:left" class="mono">{esc(g['slug'])}</td>
          <td style="text-align:left" class="muted">Keel Native</td>
          <td class="mono"><strong>{fmt_ms(g['warm_ms'])}</strong></td>
          <td class="mono">{fmt_ms(g['cold_ms'])}</td>
          <td class="mono">{g['ram_mb']:.1f}</td>
          <td class="mono">{g['bin_kb']:.1f}</td>
          <td class="mono">{g['minor_gcs']} / {g['major_gcs']}</td>
          <td class="mono">{g['young_allocs']:,}</td>
          <td class="mono">{g['young_mb']:.2f}</td>
          <td class="mono">{g['peak_old_mb']:.2f}</td>
          <td class="mono">{g['barriers']:,}</td>
          <td class="mono"><strong>{g['gc_ms']:.2f}</strong></td>
        </tr>""")

    toc_links = [
        ('<a href="#sec-overview">Overview &amp; Pipeline</a>'),
        ('<a href="#sec-geomean">1. Cross-Language Geomean</a>'),
        ('<a href="#sec-waves">2. 4-Wave Trajectory</a>'),
        ('<a href="#sec-footprint">3. RAM &amp; GC Footprint</a>'),
    ]
    workload_sections = []
    for b in payload["benchmarks"]:
        bid = b["id"]
        slug, nice_title = WORKLOAD_SLUGS[bid]
        what_txt, why_txt = WORKLOAD_CONTEXT[bid]
        toc_links.append(f'<a href="#sec-{bid}">{bid} · {esc(slug[3:])}</a>')
        ok_rows = sorted(
            [r for r in b["rows"] if r["status"] == "OK" and (r.get("warm_median_ms") or 0) > 0],
            key=lambda x: x["warm_median_ms"],
        )
        fastest = ok_rows[0]["warm_median_ms"] if ok_rows else 1.0
        t_rows = []
        for idx, r in enumerate(ok_rows, 1):
            is_k = r["name"] in KEEL_TARGETS
            col = target_color(r["name"], r["category"])
            h = r.get("hist") or {}
            w3g = fmt_x(h["Wave 3"] / r["warm_median_ms"]) if (h.get("Wave 3") and r["warm_median_ms"]) else "—"
            cg = fmt_x(h["Control"] / r["warm_median_ms"]) if (h.get("Control") and r["warm_median_ms"]) else "—"
            cpu_s = f"{r['warm_cpu_ms']:.0f} ({round(r.get('warm_cpu_pct') or 0)}%)" if r.get("warm_cpu_ms") is not None else "—"
            t_rows.append(f"""<tr class="{'keel-row' if is_k else ''}">
              <td class="mono">{idx}</td>
              <td><span class="swatch" style="background:{col}"></span>{'<strong>'+esc(r['name'])+'</strong>' if is_k else esc(r['name'])}</td>
              <td class="muted">{esc(r['category'])}</td>
              <td class="mono"><strong>{fmt_ms(r['warm_median_ms'])}</strong></td>
              <td class="mono">{fmt_ms(r.get('warm_min_ms'))}–{fmt_ms(r.get('warm_max_ms'))}</td>
              <td class="mono">{fmt_x(r['warm_median_ms'] / fastest)}</td>
              <td class="mono">{w3g}</td>
              <td class="mono">{cg}</td>
              <td class="mono">{fmt_ms(r.get('cold_wall_ms'), 1)}</td>
              <td class="mono">{cpu_s}</td>
              <td class="mono">{f"{r['peak_rss_mb']:.1f}" if r.get('peak_rss_mb') is not None else '—'}</td>
              <td class="mono">{f"{r['bin_kb']:.1f}" if r.get('bin_kb') is not None else '—'}</td>
            </tr>""")
        workload_sections.append(f"""<section id="sec-{bid}" class="card">
          <div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px">
            <h2><span class="badge mono" style="margin-right:8px">{bid}</span>{esc(nice_title)}</h2>
            <span class="badge badge-ok mono">cksum {esc(b.get('expected_checksum'))} · {len(ok_rows)} OK</span>
          </div>
          <div class="fig-wrap">{svgs[slug]}</div>
          <div class="callout-grid">
            <div class="callout"><strong>What It Measures</strong><p class="muted" style="margin:4px 0 0">{esc(what_txt)}</p></div>
            <div class="callout" style="border-left-color:var(--ok)"><strong>Wave 4 Engineering Analysis</strong><p class="muted" style="margin:4px 0 0">{esc(why_txt)}</p></div>
          </div>
          <details>
            <summary>View Full {len(ok_rows)}-Target Telemetry Table ({esc(slug)})</summary>
            <div class="tbl-wrap">
              <table>
                <thead><tr><th>#</th><th>Target</th><th>Cat</th><th>Warm Med (ms)</th><th>Min–Max</th><th>× Fastest</th><th>W3→W4</th><th>Ctrl→W4</th><th>Cold (ms)</th><th>CPU (ms/%)</th><th>RAM (MB)</th><th>Size (KB)</th></tr></thead>
                <tbody>{''.join(t_rows)}</tbody>
              </table>
            </div>
          </details>
        </section>""")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Keel v1.2.0 Illustrated Benchmark Report (keel-benchmarks {BENCH_VERSION})</title>
<style>{ILLUSTRATED_CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">
      <span>Keel v1.2.0 Illustrated Benchmark Report</span>
      <span class="badge mono">keel-benchmarks {BENCH_VERSION}</span>
      <span class="badge badge-ok">174/174 OK · 0 Mismatches</span>
    </div>
    <div style="display:flex;gap:8px;align-items:center">
      <a class="btn" href="./wave4_full_benchmark_report.html">Open Interactive Explorer ↗</a>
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
      <h1>Keel v1.2.0 Cross-Language Benchmark Report</h1>
      <p class="muted">Measured on <code>{esc(meta.get('cpu'))}</code> ({meta.get('cpu_count')} threads, <code>{esc(meta.get('os_version'))}</code>) · <code>keellang/keel @ {esc(meta.get('keel_short_sha'))}</code> · 11 workloads × 16 toolchains (174 rows, bit-exact checksum parity).</p>
      <div class="kpi-grid">{''.join(kpis)}</div>
      <div class="fig-wrap">{svgs['00_architecture_pipeline']}</div>
    </section>

    <section id="sec-geomean" class="card">
      <h2>1. Cross-Language Geomean Ranking (All 11 Workloads)</h2>
      <p class="muted">Geometric mean of each target’s latency ratio relative to the fastest target per workload (<code>1.00×</code> = fastest). Lower is better.</p>
      <div class="fig-wrap">{svgs['00_geomean_ranking']}</div>
      <div class="callout-grid">
        <div class="callout"><strong>Native &amp; Managed Parity</strong><p class="muted" style="margin:4px 0 0"><strong>Keel Native ({fmt_x(gm_map['Keel Native']['gm_ratio'])})</strong> beats Haskell GHC 9.14 ({fmt_x(gm_map['Haskell (GHC -O2)']['gm_ratio'])}), OCaml 5.5 ({fmt_x(gm_map['OCaml 5.5']['gm_ratio'])}), and Node V8 ({fmt_x(gm_map['Node V8 (JS)']['gm_ratio'])}) across the full 11-workload matrix while shipping ~956 KB standalone binaries with a formally verified generational GC.</p></div>
        <div class="callout" style="border-left-color:var(--keel-clr)"><strong>Multi-Target Portability</strong><p class="muted" style="margin:4px 0 0"><strong>Keel CLR ({fmt_x(gm_map['Keel CLR']['gm_ratio'])})</strong>, <strong>Keel JVM ({fmt_x(gm_map['Keel JVM']['gm_ratio'])})</strong>, and <strong>Keel WASM ({fmt_x(gm_map['Keel WASM (V8)']['gm_ratio'])}, 11/11 OK)</strong> compile the exact same language and stdlib — unlocking full TCP + batch FS + 512-task async workloads (<code>10</code> &amp; <code>11</code>) where WASI Preview 1 targets cannot run.</p></div>
      </div>
      <details>
        <summary>View Cross-Workload Geomean Summary Table</summary>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>#</th><th>Toolchain</th><th>Cat</th><th>All 11</th><th>Core 01–07</th><th>Ext 08–11</th><th>Geomean RAM</th><th>Geomean Size</th><th>Done</th></tr></thead>
            <tbody>{''.join(gm_rows_html)}</tbody>
          </table>
        </div>
      </details>
    </section>

    <section id="sec-waves" class="card">
      <h2>2. Four-Wave Optimization Trajectory (Control → Wave 4)</h2>
      <p class="muted">Tracking identical Keel benchmark sources across Control (<code>4edb2f2</code>), Wave 2 (<code>4d59d0a</code>), Wave 3 (<code>1b6189c</code>), and Wave 4 (<code>400cb6c</code> / <code>v1.2.0</code>).</p>
      <div class="fig-wrap">{svgs['00_wave_evolution']}</div>
      <div class="ev-grid">{''.join(ev_cards)}</div>
    </section>

    <section id="sec-footprint" class="card">
      <h2>3. Memory Footprint, Binary Size &amp; Keel Native GC Telemetry</h2>
      <p class="muted">Unprofiled wall-clock timing paired with post-run <code>keel.profile.v1</code> generational nursery/old-gen counters.</p>
      <div class="fig-wrap">{svgs['00_footprint_ram_size']}</div>
      <details>
        <summary>View Keel Native GC Telemetry Across All 11 Workloads</summary>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>Workload</th><th>Target</th><th>Warm (ms)</th><th>Cold (ms)</th><th>RSS (MB)</th><th>Exe (KB)</th><th>Minor/Maj GC</th><th>Young Allocs</th><th>Young (MB)</th><th>Peak Old (MB)</th><th>Barriers</th><th>GC Pause (ms)</th></tr></thead>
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
    ap.add_argument("--wave4", default=str(res_dir / "wave4_full_all_langs.json"))
    ap.add_argument("--control", default=DEFAULT_HIST["control"])
    ap.add_argument("--wave2", default=DEFAULT_HIST["wave2"])
    ap.add_argument("--wave3", default=DEFAULT_HIST["wave3"])
    args = ap.parse_args()

    w4_raw = load_json(args.wave4)
    if not w4_raw:
        print(f"ERROR: missing Wave 4 dataset: {args.wave4}", file=sys.stderr)
        return 1
    payload = build_payload(w4_raw, load_json(args.control), load_json(args.wave2), load_json(args.wave3))

    all_gm = compute_geomean_table(payload["benchmarks"])
    core_gm = compute_geomean_table(payload["benchmarks"], {"01", "02", "03", "04", "05", "06", "07"})
    ext_gm = compute_geomean_table(payload["benchmarks"], {"08", "09", "10", "11"})
    wave_summary = compute_wave_summary(payload["benchmarks"])
    gc_rows = extract_native_gc(w4_raw)

    fig_dir.mkdir(parents=True, exist_ok=True)
    svgs: dict[str, str] = {
        "00_architecture_pipeline": build_svg_architecture(),
        "00_geomean_ranking": build_svg_geomean(all_gm, core_gm, ext_gm),
        "00_wave_evolution": build_svg_wave_evolution(wave_summary, payload["hist_shas"]),
        "00_footprint_ram_size": build_svg_footprint(all_gm, gc_rows),
    }
    for b in payload["benchmarks"]:
        slug = WORKLOAD_SLUGS[b["id"]][0]
        svgs[slug] = build_svg_workload(b)

    for name, content in sorted(svgs.items()):
        (fig_dir / f"{name}.svg").write_text(content, encoding="utf-8", newline="\n")

    report_md = build_report_markdown(payload, all_gm, core_gm, ext_gm, wave_summary, gc_rows)
    (res_dir / "REPORT.md").write_text(report_md, encoding="utf-8", newline="\n")

    readme_md = build_readme_markdown(all_gm, wave_summary, payload)
    (root / "README.md").write_text(readme_md, encoding="utf-8", newline="\n")

    illus_html = build_illustrated_html(payload, svgs, all_gm, core_gm, ext_gm, wave_summary, gc_rows)
    (res_dir / "wave4_illustrated_report.html").write_text(illus_html, encoding="utf-8", newline="\n")

    print(f"Wrote {len(svgs)} SVG figures -> {fig_dir}")
    print(f"Wrote Markdown report     -> {res_dir / 'REPORT.md'} ({len(report_md):,} bytes)")
    print(f"Wrote README              -> {root / 'README.md'} ({len(readme_md):,} bytes)")
    print(f"Wrote Illustrated HTML    -> {res_dir / 'wave4_illustrated_report.html'} ({len(illus_html):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
