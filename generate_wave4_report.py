#!/usr/bin/env python3
"""Generate rich interactive HTML benchmark dashboard for Keel Wave 4.

Produces:
  1. Standalone browser HTML (default): self-contained CSS + light/dark toggle, zero external CDNs.
  2. Antigravity artifact HTML (--artifact-mode): uses Tailwind gstatic + semantic host CSS vars.
"""
import argparse
import html
import json
import math
import pathlib
import sys

KEEL_TARGETS = ["Keel Native", "Keel JVM", "Keel CLR", "Keel WASM (V8)"]

_RESULTS_DIR = pathlib.Path(__file__).resolve().parent / "results"
DEFAULT_HIST = {
    "control": str(_RESULTS_DIR / "control_baseline_main_4edb2f2.json"),
    "wave2": str(_RESULTS_DIR / "wave2_all4_final.json"),
    "wave3": str(_RESULTS_DIR / "wave3_all4_final.json"),
}

OPT_EVIDENCE = [
    {
        "target": "JVM (JDK 21 / API 34)",
        "inv": "INV-081 · PR #34",
        "headline": "08: 308.2ms → 4.24ms · 04: 13.10ms → 5.71ms · 09: 43.03ms → 31.50ms · 10/11 unlocked",
        "items": [
            ("LoopKernel hoist_mux_lbl", "u3l lastore 33 → 17 (0 in 12-round loop; 192 redundant stores/blk removed), newarray 1 → 0, remI64 1 → 0"),
            ("JDK 21 LTS & API 34", "classfile major 52 → 65, VarHandle LE views, slice Arrays.equals, Files/FileChannel, sealed KVariant"),
            ("Owned local MutList unwrap", "06 fannkuch: mutList 27 → 0, klistI64 0 → 27 (escape/alias proof, 64-bit OOB preserved)"),
            ("I64x2/F64x2 SIMD + ForkJoinPool", "08 ck: 392 → 205 bytecode lines, simdOp 15 → 0, newarray/anewarray 32 → 2"),
            ("Kotlin-coroutine f<id> + NIO Selector", "Direct canCallDirectFast (219/219/232 sites), zero Ctrl allocs, singleton Cont, net_close waiter wakeup"),
        ],
    },
    {
        "target": "CLR (.NET 11 CoreCLR / RyuJIT)",
        "inv": "INV-082 · PR #35",
        "headline": "08: 331.9ms → 1.30ms · 04: 89.78ms → 6.22ms · 03: 46.23ms → 10.61ms · 01: 37.65ms → 9.61ms",
        "items": [
            ("Modern Roslyn toolchain", "Dropped legacy .NET Framework 4.0 / C# 5; Roslyn csc.dll + QuickJit=false + CommandLineToArgvW rsp_quote"),
            ("aggressiveinlining & safe ldc.r8", "01 IL: aggressiveinlining 0 → 108, ldc.r8=7 (-0.0/NaN/Inf excluded), immutable CTBL2_=3, bounded localloc <= 64"),
            ("Owned FastListI64 & ByteBuf", "01 bimodal 60.8ms spikes eliminated; ClassData Unsafe.Add/As; ByteBufPushLit/PushI64 Utf8Formatter"),
            ("Vector128 SIMD + Parallel.For", "08 ck: 501 → 295 IL lines, SimdOpBoxed 15 → 0, deterministic lowest-index error reporting"),
            ("Coroutine Step_<id> + ValueTask Net", "CanCallFast=219, struct QueueItem + Fiber[], RandomAccess file I/O, ArrayPool + ValueTask sockets"),
        ],
    },
    {
        "target": "WASM (Wasm 1.0 MVP / Node V8)",
        "inv": "INV-084 · PR #36",
        "headline": "08: 3291ms → 14.02ms · 02: 1305ms → 159.4ms · 03: 550.6ms → 289.9ms · 10/11 unlocked",
        "items": [
            ("Strict Wasm_abi.version = 3", "Exact 7 imports / 4 exports, zero simd128, byte-identical runtime/ & playground/ host, allowNet=false default"),
            ("MVP SIMD + worker_threads", "Scalarized I64x2/F64x2 + lazy SharedArrayBuffer pool with persistent error/exit deopt handlers"),
            ("Dominator CFG stackifier", "Cooper-Harvey-Kennedy dominators + natural-loop RPO: 0 br_tables in 05/06/07/08"),
            ("Flat E|/C|/SB Layer B + WeakRef", "Trusted schema_types fail-closed checks; registerLiveEnumHandle guards nested handles across arena compaction"),
            ("Pooled ByteBuilder & libuv Net", "Copy <= 256B / ownership transfer > 256B; zero-copy fstatSync+readSync; async node:net TCP"),
        ],
    },
    {
        "target": "Native (LLVM -O3 / Windows IOCP)",
        "inv": "INV-083 · PR #37",
        "headline": "06: 44.90ms → 11.92ms · 02: 70.82ms → 40.54ms · 07: 20.42ms → 12.77ms · 10: 235.9ms → 194.6ms",
        "items": [
            ("Inline ticks_needed fast-check", "1-byte KeelRtHdr load (offset 16, _Static_asserted) removes 19 external @keel_rt_tick calls in fannkuch"),
            ("Disjoint TBAA + local MutList", "!7..!16 metadata + non-rejoining 64-bit OOB exits let LLVM -O3 hoist i64*/len into registers (3.77× on 06)"),
            ("fastcc retry + old-gen slab pool", "Caller-side 1-shot keel_fast_minor_gc_retry + per-KeelRt <= 256B slab pool (reserved2=0x51AB0001u)"),
            ("KEEL_GC_STRESS 256 KiB default", "Fixes 32 MiB × 50,760 = 1.62 TB memset poison timeout while keeping explicit override & full poison"),
            ("IOCP skip-on-success + direct FS", "FILE_SKIP_COMPLETION_PORT_ON_SUCCESS, KeelIocpOp freelist (inline 4 KiB), FILE_FLAG_SEQUENTIAL_SCAN ReadFile"),
        ],
    },
]


def load_json(path):
    p = pathlib.Path(path)
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def index_wave(data):
    out = {}
    if not data:
        return out
    for bid, bobj in data.get("benchmarks", {}).items():
        for r in bobj.get("rows", []):
            name = r.get("name")
            if name in KEEL_TARGETS and r.get("status") == "OK" and r.get("warm_median_ms") is not None:
                out.setdefault(bid, {})[name] = r["warm_median_ms"]
    return out


def build_payload(w4, ctrl, w2, w3):
    hist = {
        "Control": {"sha": (ctrl or {}).get("meta", {}).get("keel_short_sha", "4edb2f2"), "data": index_wave(ctrl)},
        "Wave 2": {"sha": (w2 or {}).get("meta", {}).get("keel_short_sha", "4d59d0a"), "data": index_wave(w2)},
        "Wave 3": {"sha": (w3 or {}).get("meta", {}).get("keel_short_sha", "1b6189c"), "data": index_wave(w3)},
        "Wave 4": {"sha": w4.get("meta", {}).get("keel_short_sha", "wave4"), "data": index_wave(w4)},
    }

    benches = []
    for bid in sorted(w4.get("benchmarks", {}).keys()):
        bobj = w4["benchmarks"][bid]
        rows = []
        for r in bobj.get("rows", []):
            name = r.get("name")
            w_runs = r.get("warm_runs_ms") or []
            entry = {
                "name": name,
                "category": r.get("category", "other"),
                "status": r.get("status", "UNKNOWN"),
                "parity_ok": bool(r.get("parity_ok")),
                "checksum": r.get("checksum"),
                "warm_median_ms": r.get("warm_median_ms"),
                "warm_min_ms": r.get("warm_min_ms"),
                "warm_max_ms": r.get("warm_max_ms"),
                "warm_runs_ms": w_runs,
                "cold_wall_ms": r.get("cold_wall_ms"),
                "warm_cpu_ms": r.get("warm_cpu_ms"),
                "warm_cpu_pct": r.get("warm_cpu_pct"),
                "peak_rss_mb": r.get("peak_rss_mb"),
                "bin_kb": r.get("bin_kb"),
                "warmup": r.get("warmup"),
                "runs": r.get("runs"),
                "stderr": (r.get("stderr") or "")[:200] if r.get("status") != "OK" else "",
            }
            if name in KEEL_TARGETS:
                entry["hist"] = {
                    wk: hist[wk]["data"].get(bid, {}).get(name)
                    for wk in ("Control", "Wave 2", "Wave 3", "Wave 4")
                }
            rows.append(entry)
        # Document expected unsupported Rust WASM cases cleanly on 04,08..11
        if bid in ("04", "08", "09", "10", "11") and not any(x["name"] == "Rust WASM (Wasmtime)" for x in rows):
            rows.append({
                "name": "Rust WASM (Wasmtime)",
                "category": "wasm",
                "status": "UNSUPPORTED (WASI Preview 1 lacks threads/sockets)",
                "parity_ok": False,
                "checksum": None,
                "warm_median_ms": None,
                "warm_min_ms": None,
                "warm_max_ms": None,
                "warm_runs_ms": [],
                "cold_wall_ms": None,
                "warm_cpu_ms": None,
                "warm_cpu_pct": None,
                "peak_rss_mb": None,
                "bin_kb": None,
                "warmup": 0,
                "runs": 0,
                "stderr": "",
            })
        benches.append({
            "id": bid,
            "title": bobj.get("title", f"Benchmark {bid}"),
            "expected_checksum": bobj.get("expected_checksum"),
            "rows": rows,
        })

    return {
        "meta": w4.get("meta", {}),
        "os": w4.get("os"),
        "arch": w4.get("arch"),
        "scale": w4.get("scale"),
        "hist_shas": {k: v["sha"] for k, v in hist.items()},
        "keel_targets": KEEL_TARGETS,
        "opt_evidence": OPT_EVIDENCE,
        "benchmarks": benches,
    }


STANDALONE_CSS = """
:root {
  color-scheme: dark;
  --bg: #0b1019;
  --surface: #121a27;
  --surface-2: #182233;
  --border: #243249;
  --fg: #e7eef8;
  --muted: #93a4bd;
  --accent: #38bdf8;
  --keel-native: #22d3ee;
  --keel-jvm: #f59e0b;
  --keel-clr: #a78bfa;
  --keel-wasm: #fb7185;
  --peer-native: #34d399;
  --peer-jvm: #fbbf24;
  --peer-dotnet: #c084fc;
  --peer-wasm: #f472b6;
  --ok: #34d399;
  --warn: #fbbf24;
  --err: #fb7185;
  --shadow: 0 8px 30px rgba(0, 0, 0, 0.28);
}
html.light {
  color-scheme: light;
  --bg: #f4f7fb;
  --surface: #ffffff;
  --surface-2: #eef3f9;
  --border: #d5dfec;
  --fg: #102033;
  --muted: #526680;
  --accent: #0284c7;
  --keel-native: #0891b2;
  --keel-jvm: #d97706;
  --keel-clr: #7c3aed;
  --keel-wasm: #e11d48;
  --peer-native: #059669;
  --peer-jvm: #b45309;
  --peer-dotnet: #6d28d9;
  --peer-wasm: #be185d;
  --ok: #059669;
  --warn: #b45309;
  --err: #be123c;
  --shadow: 0 4px 18px rgba(16, 32, 51, 0.08);
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: var(--bg); color: var(--fg); font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; font-size: 14px; line-height: 1.45; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.wrap { max-width: 1440px; margin: 0 auto; padding: 20px 24px 64px; }
.sticky-nav { position: sticky; top: 0; z-index: 40; background: color-mix(in srgb, var(--bg) 90%, transparent); backdrop-filter: blur(12px); border-bottom: 1px solid var(--border); padding: 10px 24px; }
.nav-inner { max-width: 1440px; margin: 0 auto; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
.pills { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px; }
.pill { padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface); color: var(--fg); font-size: 12px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.pill:hover, .pill.active { border-color: var(--accent); color: var(--accent); }
.btn { padding: 5px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); color: var(--fg); font-size: 12px; font-weight: 600; cursor: pointer; }
.btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }
select, input[type=search] { padding: 5px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); color: var(--fg); font-size: 12px; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px; box-shadow: var(--shadow); }
.grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.bench-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 0.65fr); gap: 16px; align-items: start; }
@media (max-width: 1024px) { .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); } .grid-2, .bench-grid { grid-template-columns: 1fr; } }
@media (max-width: 640px) { .grid-4 { grid-template-columns: 1fr; } .wrap { padding: 12px 12px 48px; } .sticky-nav { padding: 8px 12px; } }
.kpi-label { font-size: 12px; color: var(--muted); font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
.kpi-val { font-size: 26px; font-weight: 800; font-variant-numeric: tabular-nums; margin-top: 4px; }
.kpi-sub { font-size: 12px; color: var(--muted); margin-top: 4px; font-variant-numeric: tabular-nums; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }
.badge { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 700; border: 1px solid var(--border); background: var(--surface-2); }
.badge-ok { color: var(--ok); border-color: color-mix(in srgb, var(--ok) 45%, transparent); background: color-mix(in srgb, var(--ok) 12%, transparent); }
.badge-warn { color: var(--warn); border-color: color-mix(in srgb, var(--warn) 45%, transparent); background: color-mix(in srgb, var(--warn) 12%, transparent); }
.badge-err { color: var(--err); border-color: color-mix(in srgb, var(--err) 45%, transparent); background: color-mix(in srgb, var(--err) 12%, transparent); }
.section-title { font-size: 18px; font-weight: 700; margin: 0 0 4px; }
.muted { color: var(--muted); }
.tbl-wrap { overflow-x: auto; margin-top: 14px; border: 1px solid var(--border); border-radius: 10px; }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: right; white-space: nowrap; }
th:nth-child(2), td:nth-child(2) { text-align: left; }
th:nth-child(3), td:nth-child(3) { text-align: left; }
th:last-child, td:last-child { text-align: left; }
th { background: var(--surface-2); color: var(--muted); font-weight: 700; font-size: 12px; cursor: pointer; user-select: none; position: sticky; top: 0; }
th:hover { color: var(--accent); }
tr.keel-row { background: color-mix(in srgb, var(--accent) 6%, transparent); }
tr:last-child td { border-bottom: none; }
tr:hover td { background: color-mix(in srgb, var(--accent) 9%, transparent); }
.swatch { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 6px; vertical-align: middle; }
.tooltip { position: fixed; pointer-events: none; z-index: 99; background: var(--surface); border: 1px solid var(--accent); border-radius: 10px; padding: 10px 12px; font-size: 12px; box-shadow: var(--shadow); max-width: 340px; display: none; }
.ev-list { margin: 8px 0 0; padding-left: 18px; color: var(--muted); font-size: 12.5px; }
.ev-list li { margin-bottom: 5px; }
.ev-list strong { color: var(--fg); }
.controls-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.h1 { font-size: 26px; font-weight: 800; margin: 0; letter-spacing: -0.02em; }
.gap-top { margin-top: 20px; }
.bench-sec { scroll-margin-top: 72px; margin-top: 24px; }
.muted-box { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 12px; }
"""

ARTIFACT_CSS = """
.wrap { max-width: 100%; padding: 16px; }
.sticky-nav { position: sticky; top: 0; z-index: 40; background: var(--background); border-bottom: 1px solid var(--border); padding: 10px 16px; }
.nav-inner { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.pills { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px; }
.pill { padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--card); color: var(--foreground); font-size: 12px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.pill:hover, .pill.active { border-color: var(--primary); color: var(--primary); }
.btn { padding: 5px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--card); color: var(--foreground); font-size: 12px; font-weight: 600; cursor: pointer; }
.btn.active { background: var(--primary); border-color: var(--primary); color: var(--primary-foreground); }
select, input[type=search] { padding: 5px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--card); color: var(--foreground); font-size: 12px; }
.card { background: var(--card); border: 1px solid var(--card-border); border-radius: 12px; padding: 16px 18px; }
.grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.bench-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 0.65fr); gap: 14px; align-items: start; }
@media (max-width: 1024px) { .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); } .grid-2, .bench-grid { grid-template-columns: 1fr; } }
@media (max-width: 640px) { .grid-4 { grid-template-columns: 1fr; } }
.kpi-label { font-size: 12px; color: var(--muted-foreground); font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
.kpi-val { font-size: 24px; font-weight: 800; font-variant-numeric: tabular-nums; margin-top: 4px; color: var(--foreground); }
.kpi-sub { font-size: 12px; color: var(--muted-foreground); margin-top: 4px; font-variant-numeric: tabular-nums; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }
.badge { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; border: 1px solid var(--border); background: var(--content); color: var(--foreground); }
.badge-ok { color: var(--success); border-color: var(--success); }
.badge-warn { color: var(--warning); border-color: var(--warning); }
.badge-err { color: var(--error); border-color: var(--error); }
.section-title { font-size: 17px; font-weight: 700; margin: 0 0 4px; color: var(--foreground); }
.muted { color: var(--muted-foreground); }
.tbl-wrap { overflow-x: auto; margin-top: 12px; border: 1px solid var(--border); border-radius: 8px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; color: var(--foreground); }
th, td { padding: 7px 9px; border-bottom: 1px solid var(--border); text-align: right; white-space: nowrap; }
th:nth-child(2), td:nth-child(2), th:nth-child(3), td:nth-child(3), th:last-child, td:last-child { text-align: left; }
th { background: var(--content); color: var(--muted-foreground); font-weight: 700; font-size: 12px; cursor: pointer; user-select: none; }
tr.keel-row { background: var(--secondary); }
tr:last-child td { border-bottom: none; }
.swatch { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 6px; vertical-align: middle; }
.tooltip { position: fixed; pointer-events: none; z-index: 99; background: var(--card); border: 1px solid var(--primary); border-radius: 8px; padding: 10px 12px; font-size: 12px; color: var(--foreground); max-width: 340px; display: none; }
.ev-list { margin: 8px 0 0; padding-left: 18px; color: var(--muted-foreground); font-size: 12px; }
.ev-list li { margin-bottom: 5px; }
.ev-list strong { color: var(--foreground); }
.controls-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.h1 { font-size: 24px; font-weight: 800; margin: 0; color: var(--foreground); }
.gap-top { margin-top: 16px; }
.bench-sec { scroll-margin-top: 72px; margin-top: 20px; }
.muted-box { background: var(--content); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; }
"""


APP_JS = r"""
const DATA = __DATA_JSON__;
const IS_ARTIFACT = __IS_ARTIFACT__;

const state = {
  scale: "log",
  metric: "warm_median_ms",
  cat: "all",
  showHist: true,
  geomeanSuite: "all",
  search: "",
  sortBy: {},
};

const METRIC_LABELS = {
  warm_median_ms: "Warm Median (ms)",
  warm_min_ms: "Warm Min (ms)",
  cold_wall_ms: "Cold Wall (ms)",
  warm_cpu_ms: "Warm CPU (ms)",
  peak_rss_mb: "Peak RAM (MB)",
  bin_kb: "Artifact Size (KB)",
};

const COLOR_MAP_STANDALONE = {
  "Keel Native": "var(--keel-native)",
  "Keel JVM": "var(--keel-jvm)",
  "Keel CLR": "var(--keel-clr)",
  "Keel WASM (V8)": "var(--keel-wasm)",
};
const CAT_COLOR_STANDALONE = {
  keel: "var(--keel-native)",
  native: "var(--peer-native)",
  jvm: "var(--peer-jvm)",
  dotnet: "var(--peer-dotnet)",
  wasm: "var(--peer-wasm)",
};
const COLOR_MAP_ARTIFACT = {
  "Keel Native": "var(--chart-1)",
  "Keel JVM": "var(--chart-2)",
  "Keel CLR": "var(--chart-3)",
  "Keel WASM (V8)": "var(--chart-4)",
};
const CAT_COLOR_ARTIFACT = {
  keel: "var(--chart-1)",
  native: "var(--chart-5)",
  jvm: "var(--chart-2)",
  dotnet: "var(--chart-3)",
  wasm: "var(--chart-6)",
};

function targetColor(name, cat) {
  const cm = IS_ARTIFACT ? COLOR_MAP_ARTIFACT : COLOR_MAP_STANDALONE;
  const cc = IS_ARTIFACT ? CAT_COLOR_ARTIFACT : CAT_COLOR_STANDALONE;
  return cm[name] || cc[cat] || (IS_ARTIFACT ? "var(--chart-5)" : "var(--accent)");
}
function textColor() { return IS_ARTIFACT ? "var(--foreground)" : "var(--fg)"; }
function mutedColor() { return IS_ARTIFACT ? "var(--muted-foreground)" : "var(--muted)"; }
function borderColor() { return "var(--border)"; }
function fmt(v, d = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  if (v >= 1000) return v.toFixed(1);
  if (v >= 10) return v.toFixed(2);
  return v.toFixed(Math.max(d, 2));
}
function fmtX(ratio) {
  if (ratio === null || ratio === undefined || !Number.isFinite(ratio)) return "—";
  return ratio.toFixed(ratio >= 10 ? 1 : 2) + "×";
}
function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function geomean(nums) {
  const pos = nums.filter(x => typeof x === "number" && Number.isFinite(x) && x > 0);
  if (!pos.length) return null;
  const s = pos.reduce((a, b) => a + Math.log(b), 0);
  return Math.exp(s / pos.length);
}

const tipEl = document.getElementById("tooltip");
function showTip(ev, html) {
  tipEl.innerHTML = html;
  tipEl.style.display = "block";
  const x = Math.min(window.innerWidth - 360, ev.clientX + 14);
  const y = Math.min(window.innerHeight - 200, ev.clientY + 14);
  tipEl.style.left = Math.max(8, x) + "px";
  tipEl.style.top = Math.max(8, y) + "px";
}
function hideTip() { tipEl.style.display = "none"; }

function metricVal(row, key) {
  const v = row[key];
  return (typeof v === "number" && Number.isFinite(v) && v >= 0) ? v : null;
}

function rowVisible(row) {
  if (state.cat !== "all") {
    if (state.cat === "keel" && !DATA.keel_targets.includes(row.name)) return false;
    if (state.cat !== "keel" && row.category !== state.cat) return false;
  }
  if (state.search && !row.name.toLowerCase().includes(state.search)) return false;
  return true;
}

function svgBarScale(val, maxVal, width) {
  if (val === null || maxVal <= 0) return 0;
  if (state.scale === "log") {
    const lo = Math.max(0.1, Math.min(val, 0.25));
    const lv = Math.log10(Math.max(val, lo) + 0.05) - Math.log10(0.05);
    const lm = Math.log10(maxVal + 0.05) - Math.log10(0.05);
    return lm > 0 ? Math.max(2, (lv / lm) * width) : 2;
  }
  return Math.max(2, (val / maxVal) * width);
}

function svgTicks(maxVal) {
  if (maxVal <= 0) return [0];
  if (state.scale === "log") {
    const cands = [0.2, 0.5, 1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 50000, 150000];
    return cands.filter(c => c <= maxVal * 1.05);
  }
  const step = maxVal / 4;
  return [0, step, step * 2, step * 3, maxVal];
}

function renderKPIs() {
  const host = document.getElementById("kpi-row");
  let totalOk = 0, totalExpected = 0, totalMismatch = 0;
  for (const b of DATA.benchmarks) {
    for (const r of b.rows) {
      if (r.status === "OK") { totalOk++; totalExpected++; if (!r.parity_ok) totalMismatch++; }
      else if (!r.status.startsWith("UNSUPPORTED")) totalExpected++;
    }
  }
  const cards = DATA.keel_targets.map(kt => {
    const sC = [], s3 = [];
    let fastestW = 0;
    for (const b of DATA.benchmarks) {
      const okRows = b.rows.filter(r => r.status === "OK" && r.warm_median_ms > 0);
      const minMs = okRows.length ? Math.min(...okRows.map(r => r.warm_median_ms)) : null;
      const r = b.rows.find(x => x.name === kt && x.status === "OK" && x.warm_median_ms > 0);
      if (!r) continue;
      if (minMs !== null && r.warm_median_ms <= minMs * 1.001) fastestW++;
      if (r.hist?.Control > 0) sC.push(r.hist.Control / r.warm_median_ms);
      if (r.hist?.["Wave 3"] > 0) s3.push(r.hist["Wave 3"] / r.warm_median_ms);
    }
    const gC = geomean(sC), g3 = geomean(s3);
    const col = targetColor(kt, "keel");
    return `<div class="card">
      <div class="kpi-label"><span class="swatch" style="background:${col}"></span>${esc(kt)}</div>
      <div class="kpi-val">${gC ? fmtX(gC) : "—"} <span class="muted" style="font-size:13px;font-weight:600">vs Ctrl</span></div>
      <div class="kpi-sub">W3→W4 geomean: <strong style="color:${col}">${g3 ? fmtX(g3) : "—"}</strong> · ${s3.length} tests · #1 wins: ${fastestW}</div>
    </div>`;
  });
  host.innerHTML = cards.join("");
  document.getElementById("parity-badge").textContent = `${totalOk}/${totalExpected} OK · ${totalMismatch} mismatches`;
  document.getElementById("parity-badge").className = "badge " + (totalMismatch === 0 ? "badge-ok" : "badge-err");
}

function renderGeomean() {
  const scope = state.geomeanSuite;
  const allowIds = scope === "01-07" ? new Set(["01","02","03","04","05","06","07"])
                 : scope === "08-11" ? new Set(["08","09","10","11"])
                 : null;
  const rel = {};
  const counts = {};
  for (const b of DATA.benchmarks) {
    if (allowIds && !allowIds.has(b.id)) continue;
    const ok = b.rows.filter(r => r.status === "OK" && r.warm_median_ms > 0);
    if (!ok.length) continue;
    const best = Math.min(...ok.map(r => r.warm_median_ms));
    for (const r of ok) {
      rel[r.name] = rel[r.name] || { ratios: [], cat: r.category };
      rel[r.name].ratios.push(r.warm_median_ms / best);
      counts[r.name] = (counts[r.name] || 0) + 1;
    }
  }
  const items = Object.entries(rel)
    .map(([name, obj]) => ({ name, cat: obj.cat, gm: geomean(obj.ratios), n: counts[name] }))
    .filter(x => x.gm !== null)
    .sort((a, b) => a.gm - b.gm);
  const maxVal = Math.max(...items.map(x => x.gm), 1);
  const labelW = 195, barW = 460, padR = 88, rowH = 26, topP = 20;
  const H = topP + items.length * rowH + 24;
  const W = labelW + barW + padR;
  let bars = "";
  items.forEach((it, idx) => {
    const y = topP + idx * rowH;
    const w = svgBarScale(it.gm, maxVal, barW);
    const col = targetColor(it.name, it.cat);
    const bold = DATA.keel_targets.includes(it.name) ? 'font-weight="700"' : '';
    bars += `<g class="bar-g" data-name="${esc(it.name)}" data-gm="${it.gm.toFixed(3)}" data-n="${it.n}">
      <text x="${labelW - 8}" y="${y + 16}" text-anchor="end" font-size="12" fill="${textColor()}" ${bold}>${esc(it.name)}</text>
      <rect x="${labelW}" y="${y + 4}" width="${w.toFixed(1)}" height="16" rx="4" fill="${col}" opacity="${DATA.keel_targets.includes(it.name) ? 1 : 0.85}"></rect>
      <text x="${labelW + w + 6}" y="${y + 16}" font-size="12" fill="${textColor()}" ${bold}>${fmtX(it.gm)} <tspan fill="${mutedColor()}">(${it.n})</tspan></text>
    </g>`;
  });
  const el = document.getElementById("geomean-chart");
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px;display:block">
    <text x="${labelW}" y="12" font-size="12" fill="${mutedColor()}">Geomean × Fastest (lower is better · n = workloads completed)</text>
    ${bars}
  </svg>`;
  el.querySelectorAll(".bar-g").forEach(g => {
    g.addEventListener("mousemove", ev => showTip(ev, `<strong>${esc(g.dataset.name)}</strong><br/>Geomean vs Fastest: <span class="mono">${Number(g.dataset.gm).toFixed(2)}×</span><br/>Workloads: ${g.dataset.n}`));
    g.addEventListener("mouseleave", hideTip);
  });
}

function renderWaveEvolution() {
  const waves = ["Control", "Wave 2", "Wave 3", "Wave 4"];
  const common01_07 = ["01","02","03","04","05","06","07"];
  const series = DATA.keel_targets.map(kt => {
    const pts = waves.map(wk => {
      const vals = [];
      for (const bid of common01_07) {
        const b = DATA.benchmarks.find(x => x.id === bid);
        const r = b?.rows.find(x => x.name === kt);
        const v = r?.hist?.[wk];
        if (typeof v === "number" && v > 0) vals.push(v);
      }
      return { wk, gm: geomean(vals), n: vals.length };
    });
    return { kt, pts };
  });
  const allVals = series.flatMap(s => s.pts.map(p => p.gm).filter(Boolean));
  const maxV = Math.max(...allVals, 1);
  const minV = Math.min(...allVals, 1);
  const W = 620, H = 290, L = 58, R = 24, T = 26, B = 42;
  const pw = W - L - R, ph = H - T - B;
  const logY = v => T + ph - ((Math.log10(v) - Math.log10(minV * 0.7)) / (Math.log10(maxV * 1.25) - Math.log10(minV * 0.7))) * ph;
  const xAt = i => L + (i / (waves.length - 1)) * pw;
  let grid = "";
  [1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 10000].filter(v => v >= minV * 0.7 && v <= maxV * 1.25).forEach(v => {
    const y = logY(v);
    grid += `<line x1="${L}" y1="${y.toFixed(1)}" x2="${W - R}" y2="${y.toFixed(1)}" stroke="${borderColor()}" stroke-dasharray="3,3"/>
             <text x="${L - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="12" fill="${mutedColor()}">${v >= 1000 ? (v/1000)+'s' : v+'ms'}</text>`;
  });
  let paths = "";
  series.forEach(s => {
    const col = targetColor(s.kt, "keel");
    const valid = s.pts.map((p, i) => ({ ...p, i })).filter(p => p.gm !== null);
    if (!valid.length) return;
    const d = valid.map((p, k) => `${k === 0 ? "M" : "L"}${xAt(p.i).toFixed(1)},${logY(p.gm).toFixed(1)}`).join(" ");
    paths += `<path d="${d}" fill="none" stroke="${col}" stroke-width="2.5" stroke-linejoin="round"/>`;
    valid.forEach(p => {
      const cx = xAt(p.i), cy = logY(p.gm);
      paths += `<circle class="evo-pt" data-t="${esc(s.kt)}" data-w="${esc(p.wk)}" data-v="${p.gm.toFixed(2)}" data-n="${p.n}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="4.5" fill="${col}" stroke="${IS_ARTIFACT ? "var(--card)" : "var(--surface)"}" stroke-width="1.5"/>`;
      if (p.i === 0 || p.i === waves.length - 1) {
        paths += `<text x="${cx.toFixed(1)}" y="${(cy - 8).toFixed(1)}" text-anchor="${p.i===0?'start':'end'}" font-size="12" font-weight="600" fill="${col}">${fmt(p.gm, 1)}</text>`;
      }
    });
  });
  const xLabels = waves.map((w, i) => `<text x="${xAt(i).toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="12" fill="${mutedColor()}">${esc(w)} (${esc(DATA.hist_shas[w] || "")})</text>`).join("");
  const legend = series.map(s => `<span style="margin-right:12px;font-size:12px"><span class="swatch" style="background:${targetColor(s.kt, "keel")}"></span>${esc(s.kt)}</span>`).join("");
  const el = document.getElementById("evolution-chart");
  el.innerHTML = `<div style="margin-bottom:6px">${legend}</div>
    <svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px;display:block">
      ${grid}${paths}${xLabels}
    </svg>`;
  el.querySelectorAll(".evo-pt").forEach(c => {
    c.addEventListener("mousemove", ev => showTip(ev, `<strong>${esc(c.dataset.t)} · ${esc(c.dataset.w)}</strong><br/>01–07 geomean: <span class="mono">${c.dataset.v} ms</span> (${c.dataset.n} tests)`));
    c.addEventListener("mouseleave", hideTip);
  });
  // Wave summary table
  const tb = document.getElementById("evolution-table");
  tb.innerHTML = series.map(s => {
    const [pC, p2, p3, p4] = s.pts.map(p => p.gm);
    return `<tr class="keel-row">
      <td><span class="swatch" style="background:${targetColor(s.kt, "keel")}"></span><strong>${esc(s.kt)}</strong></td>
      <td class="mono">${fmt(pC, 1)}</td>
      <td class="mono">${fmt(p2, 1)}</td>
      <td class="mono">${fmt(p3, 1)}</td>
      <td class="mono"><strong>${fmt(p4, 1)}</strong></td>
      <td class="mono" style="color:${targetColor(s.kt, "keel")}"><strong>${p3 && p4 ? fmtX(p3/p4) : "—"}</strong></td>
      <td class="mono" style="color:${targetColor(s.kt, "keel")}"><strong>${pC && p4 ? fmtX(pC/p4) : "—"}</strong></td>
    </tr>`;
  }).join("");
}

function renderEvidence() {
  document.getElementById("evidence-grid").innerHTML = DATA.opt_evidence.map(ev => `
    <div class="muted-box">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
        <strong style="font-size:13.5px">${esc(ev.target)}</strong>
        <span class="badge">${esc(ev.inv)}</span>
      </div>
      <div class="mono" style="font-size:12px;margin-top:4px;color:${IS_ARTIFACT ? "var(--primary)" : "var(--accent)"}">${esc(ev.headline)}</div>
      <ul class="ev-list">${ev.items.map(([k, v]) => `<li><strong>${esc(k)}:</strong> ${esc(v)}</li>`).join("")}</ul>
    </div>`).join("");
}

function renderBenchSection(b) {
  const sec = document.getElementById(`bench-${b.id}`);
  const mKey = state.metric;
  const sortCfg = state.sortBy[b.id] || { col: mKey, dir: 1 };
  const okWarm = b.rows.filter(r => r.status === "OK" && r.warm_median_ms > 0);
  const fastestWarm = okWarm.length ? Math.min(...okWarm.map(r => r.warm_median_ms)) : null;
  const rankMap = new Map();
  [...okWarm].sort((a, z) => a.warm_median_ms - z.warm_median_ms).forEach((r, idx) => rankMap.set(r.name, idx + 1));

  const visible = b.rows.filter(rowVisible);
  const sorted = [...visible].sort((a, z) => {
    const get = r => {
      if (sortCfg.col === "rank") return rankMap.has(r.name) ? rankMap.get(r.name) : Infinity;
      if (sortCfg.col === "name") return r.name;
      if (sortCfg.col === "category") return r.category;
      if (sortCfg.col === "ratio") return (fastestWarm && r.warm_median_ms) ? r.warm_median_ms / fastestWarm : Infinity;
      if (sortCfg.col === "w3_gain") return (r.hist?.["Wave 3"] && r.warm_median_ms) ? r.hist["Wave 3"] / r.warm_median_ms : -1;
      if (sortCfg.col === "ctrl_gain") return (r.hist?.Control && r.warm_median_ms) ? r.hist.Control / r.warm_median_ms : -1;
      const v = metricVal(r, sortCfg.col);
      return v === null ? Infinity : v;
    };
    const av = get(a), zv = get(z);
    if (typeof av === "string") return sortCfg.dir * av.localeCompare(zv);
    if (av === zv) return 0;
    return sortCfg.dir * (av < zv ? -1 : 1);
  });

  // Main bar chart
  const chartRows = sorted.filter(r => metricVal(r, mKey) !== null);
  let maxV = Math.max(...chartRows.map(r => metricVal(r, mKey)), 0.1);
  if (state.showHist && mKey === "warm_median_ms") {
    for (const r of chartRows) {
      if (r.hist) {
        ["Control", "Wave 2", "Wave 3"].forEach(wk => {
          if (typeof r.hist[wk] === "number" && r.hist[wk] > maxV) maxV = r.hist[wk];
        });
      }
    }
  }
  const labelW = 195, barW = 420, padR = 96, rowH = 33, topP = 28;
  const H = Math.max(90, topP + chartRows.length * rowH + 26);
  const W = labelW + barW + padR;
  let ticks = "";
  svgTicks(maxV).forEach(t => {
    const x = labelW + svgBarScale(t, maxV, barW);
    ticks += `<line x1="${x.toFixed(1)}" y1="${topP - 4}" x2="${x.toFixed(1)}" y2="${H - 22}" stroke="${borderColor()}" stroke-dasharray="2,3"/>
              <text x="${x.toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="12" fill="${mutedColor()}">${t >= 1000 ? (t/1000)+'k' : Number(t.toFixed(1))}</text>`;
  });
  let bars = "";
  chartRows.forEach((r, i) => {
    const val = metricVal(r, mKey);
    const y = topP + i * rowH;
    const w = svgBarScale(val, maxV, barW);
    const col = targetColor(r.name, r.category);
    const isK = DATA.keel_targets.includes(r.name);
    let histMarks = "";
    if (state.showHist && mKey === "warm_median_ms" && r.hist) {
      [["Control", "C"], ["Wave 2", "2"], ["Wave 3", "3"]].forEach(([wk, tag]) => {
        const hv = r.hist[wk];
        if (typeof hv === "number" && hv > 0) {
          const hx = labelW + svgBarScale(hv, maxV, barW);
          histMarks += `<line x1="${hx.toFixed(1)}" y1="${y + 6}" x2="${hx.toFixed(1)}" y2="${y + 24}" stroke="${mutedColor()}" stroke-width="1.5" stroke-dasharray="2,2"/>
                        <text x="${hx.toFixed(1)}" y="${y + 4}" text-anchor="middle" font-size="12" fill="${mutedColor()}">${tag}</text>`;
        }
      });
    }
    const unit = mKey === "peak_rss_mb" ? "MB" : mKey === "bin_kb" ? "KB" : "ms";
    bars += `<g class="b-bar" data-name="${esc(r.name)}" data-val="${fmt(val)} ${unit}"
      data-ratio="${fastestWarm && r.warm_median_ms ? fmtX(r.warm_median_ms / fastestWarm) : '—'}"
      data-minmax="${r.warm_min_ms !== null ? fmt(r.warm_min_ms) + '–' + fmt(r.warm_max_ms) + ' ms' : '—'}"
      data-cpu="${r.warm_cpu_ms !== null ? fmt(r.warm_cpu_ms,1)+' ms ('+Math.round(r.warm_cpu_pct||0)+'%)' : '—'}"
      data-ram="${r.peak_rss_mb !== null ? fmt(r.peak_rss_mb,1)+' MB' : '—'}"
      data-bin="${r.bin_kb !== null ? fmt(r.bin_kb,1)+' KB' : '—'}"
      data-reps="${r.warmup ?? 0}w/${r.runs ?? 0}r"
      data-ck="${esc(r.checksum || '—')}">
      <text x="${labelW - 8}" y="${y + 20}" text-anchor="end" font-size="12" fill="${textColor()}" ${isK ? 'font-weight="700"' : ''}>${esc(r.name)}</text>
      <rect x="${labelW}" y="${y + 8}" width="${w.toFixed(1)}" height="16" rx="4" fill="${col}" opacity="${isK ? 1 : 0.82}"></rect>
      ${histMarks}
      <text x="${labelW + w + 6}" y="${y + 20}" font-size="12" fill="${textColor()}" ${isK ? 'font-weight="700"' : ''}>${fmt(val)} ${unit}</text>
    </g>`;
  });

  // Mini Keel 4-wave chart for this benchmark
  const waves = ["Control", "Wave 2", "Wave 3", "Wave 4"];
  const mW = 380, mH = 210, mL = 50, mR = 16, mT = 24, mB = 34;
  const kRows = b.rows.filter(r => DATA.keel_targets.includes(r.name) && r.hist);
  const kVals = kRows.flatMap(r => waves.map(w => r.hist[w]).filter(v => typeof v === "number" && v > 0));
  let miniSvg = `<div class="muted" style="font-size:12px;padding:12px">No Keel history rows.</div>`;
  if (kVals.length) {
    const kMin = Math.min(...kVals) * 0.7, kMax = Math.max(...kVals) * 1.2;
    const xAt = i => mL + (i / (waves.length - 1)) * (mW - mL - mR);
    const yAt = v => mT + (mH - mT - mB) - ((Math.log10(v) - Math.log10(kMin)) / Math.max(0.01, Math.log10(kMax) - Math.log10(kMin))) * (mH - mT - mB);
    let mGrid = "";
    [0.2, 0.5, 1, 5, 10, 25, 50, 100, 250, 500, 1000, 5000, 20000, 100000].filter(v => v >= kMin && v <= kMax).slice(0, 6).forEach(v => {
      const y = yAt(v);
      mGrid += `<line x1="${mL}" y1="${y.toFixed(1)}" x2="${mW - mR}" y2="${y.toFixed(1)}" stroke="${borderColor()}" stroke-dasharray="2,3"/>
                <text x="${mL - 6}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="12" fill="${mutedColor()}">${v >= 1000 ? (v/1000)+'s' : v}</text>`;
    });
    let mPaths = "";
    kRows.forEach(r => {
      const col = targetColor(r.name, "keel");
      const pts = waves.map((w, i) => ({ w, i, v: r.hist[w] })).filter(p => typeof p.v === "number" && p.v > 0);
      if (!pts.length) return;
      const d = pts.map((p, k) => `${k===0?"M":"L"}${xAt(p.i).toFixed(1)},${yAt(p.v).toFixed(1)}`).join(" ");
      mPaths += `<path d="${d}" fill="none" stroke="${col}" stroke-width="2.2"/>`;
      pts.forEach(p => {
        mPaths += `<circle class="mini-pt" data-t="${esc(r.name)}" data-w="${esc(p.w)}" data-v="${fmt(p.v)} ms" cx="${xAt(p.i).toFixed(1)}" cy="${yAt(p.v).toFixed(1)}" r="3.8" fill="${col}"/>`;
      });
    });
    const mX = waves.map((w, i) => `<text x="${xAt(i).toFixed(1)}" y="${mH - 10}" text-anchor="middle" font-size="12" fill="${mutedColor()}">${w === "Control" ? "Ctrl" : w.replace("Wave ","W")}</text>`).join("");
    miniSvg = `<svg viewBox="0 0 ${mW} ${mH}" width="100%" style="max-width:${mW}px;display:block">
      <text x="${mL}" y="14" font-size="12" fill="${mutedColor()}">Keel Wave Trajectory (ms, log)</text>
      ${mGrid}${mPaths}${mX}
    </svg>`;
  }

  // Keel wave table mini-summary
  const kMiniTbl = kRows.map(r => {
    const c = r.hist?.Control, w3 = r.hist?.["Wave 3"], w4 = r.warm_median_ms;
    return `<div style="display:flex;justify-content:space-between;font-size:12px;padding:4px 0;border-bottom:1px solid ${borderColor()}">
      <span><span class="swatch" style="background:${targetColor(r.name, "keel")}"></span>${esc(r.name.replace("Keel ",""))}</span>
      <span class="mono">${w4 ? fmt(w4)+'ms' : '—'} · <strong style="color:${targetColor(r.name,"keel")}">${w3 && w4 ? fmtX(w3/w4) : 'NEW'}</strong> vs W3 · ${c && w4 ? fmtX(c/w4) : '—'} vs C</span>
    </div>`;
  }).join("");

  // Sortable table rows
  const cols = [
    ["rank", "#"],
    ["name", "Target / Language"],
    ["category", "Cat"],
    ["warm_median_ms", "Warm Med (ms)"],
    ["warm_min_ms", "Warm Min (ms)"],
    ["warm_max_ms", "Warm Max (ms)"],
    ["ratio", "× Fastest"],
    ["w3_gain", "W3→W4"],
    ["ctrl_gain", "Ctrl→W4"],
    ["cold_wall_ms", "Cold (ms)"],
    ["warm_cpu_ms", "CPU (ms / %)"],
    ["peak_rss_mb", "RAM (MB)"],
    ["bin_kb", "Size (KB)"],
    ["status", "Parity"],
  ];
  const thead = cols.map(([k, lbl]) => {
    const arr = sortCfg.col === k ? (sortCfg.dir === 1 ? " ▲" : " ▼") : "";
    return `<th data-bid="${b.id}" data-col="${k}">${esc(lbl)}${arr}</th>`;
  }).join("");

  const tbody = sorted.map((r, i) => {
    const isK = DATA.keel_targets.includes(r.name);
    const ratio = (fastestWarm && r.warm_median_ms) ? r.warm_median_ms / fastestWarm : null;
    const w3g = (r.hist?.["Wave 3"] && r.warm_median_ms) ? r.hist["Wave 3"] / r.warm_median_ms : null;
    const cg = (r.hist?.Control && r.warm_median_ms) ? r.hist.Control / r.warm_median_ms : null;
    const badge = r.status === "OK" && r.parity_ok
      ? `<span class="badge badge-ok">OK</span>`
      : r.status.startsWith("UNSUPPORTED")
        ? `<span class="badge badge-warn">UNSUP</span>`
        : `<span class="badge badge-err">${esc(r.status.slice(0, 22))}</span>`;
    return `<tr class="${isK ? 'keel-row' : ''}">
      <td class="mono">${rankMap.has(r.name) ? rankMap.get(r.name) : '—'}</td>
      <td><span class="swatch" style="background:${targetColor(r.name, r.category)}"></span>${isK ? `<strong>${esc(r.name)}</strong>` : esc(r.name)}</td>
      <td class="muted">${esc(r.category)}</td>
      <td class="mono"><strong>${fmt(r.warm_median_ms)}</strong></td>
      <td class="mono">${fmt(r.warm_min_ms)}</td>
      <td class="mono">${fmt(r.warm_max_ms)}</td>
      <td class="mono">${fmtX(ratio)}</td>
      <td class="mono">${w3g ? fmtX(w3g) : '—'}</td>
      <td class="mono">${cg ? fmtX(cg) : '—'}</td>
      <td class="mono">${fmt(r.cold_wall_ms, 1)}</td>
      <td class="mono">${r.warm_cpu_ms !== null ? `${fmt(r.warm_cpu_ms, 0)} (${Math.round(r.warm_cpu_pct||0)}%)` : '—'}</td>
      <td class="mono">${fmt(r.peak_rss_mb, 1)}</td>
      <td class="mono">${fmt(r.bin_kb, 1)}</td>
      <td>${badge}</td>
    </tr>`;
  }).join("");

  sec.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px;margin-bottom:12px">
      <div>
        <h2 class="section-title"><span class="badge" style="margin-right:8px">${esc(b.id)}</span>${esc(b.title)}</h2>
        <div class="muted" style="font-size:12px">Expected checksum: <span class="mono">${esc(b.expected_checksum || "—")}</span> · ${okWarm.length} OK targets · Metric: ${esc(METRIC_LABELS[mKey])} (${state.scale.toUpperCase()} scale)</div>
      </div>
      ${fastestWarm !== null ? `<div class="badge badge-ok">Fastest: ${esc(okWarm.find(r => r.warm_median_ms === fastestWarm)?.name || "")} · ${fmt(fastestWarm)} ms</div>` : ""}
    </div>
    <div class="bench-grid">
      <div class="muted-box" style="overflow-x:auto">
        <svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px;display:block">
          <text x="${labelW}" y="15" font-size="12" fill="${mutedColor()}">${esc(METRIC_LABELS[mKey])} · ${state.scale.toUpperCase()}${state.showHist && mKey === "warm_median_ms" ? " (C/2/3 = Keel Control/W2/W3)" : ""}</text>
          ${ticks}${bars}
        </svg>
      </div>
      <div class="muted-box">
        ${miniSvg}
        <div style="margin-top:8px">${kMiniTbl}</div>
      </div>
    </div>
    <div class="tbl-wrap">
      <table><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table>
    </div>`;

  sec.querySelectorAll(".b-bar").forEach(g => {
    g.addEventListener("mousemove", ev => showTip(ev, `<strong>${esc(g.dataset.name)}</strong><br/>${esc(METRIC_LABELS[mKey])}: <span class="mono">${esc(g.dataset.val)}</span><br/>Ratio vs Fastest: <span class="mono">${esc(g.dataset.ratio)}</span><br/>Min–Max: <span class="mono">${esc(g.dataset.minmax)}</span> · Reps: <span class="mono">${esc(g.dataset.reps)}</span><br/>CPU: <span class="mono">${esc(g.dataset.cpu)}</span> · RAM: <span class="mono">${esc(g.dataset.ram)}</span><br/>Artifact: <span class="mono">${esc(g.dataset.bin)}</span> · cksum: <span class="mono">${esc(g.dataset.ck)}</span>`));
    g.addEventListener("mouseleave", hideTip);
  });
  sec.querySelectorAll(".mini-pt").forEach(c => {
    c.addEventListener("mousemove", ev => showTip(ev, `<strong>${esc(c.dataset.t)} · ${esc(c.dataset.w)}</strong><br/><span class="mono">${esc(c.dataset.v)}</span>`));
    c.addEventListener("mouseleave", hideTip);
  });
  sec.querySelectorAll("th[data-col]").forEach(th => {
    th.addEventListener("click", () => {
      const bid = th.dataset.bid, col = th.dataset.col;
      const prev = state.sortBy[bid] || { col: state.metric, dir: 1 };
      state.sortBy[bid] = { col, dir: prev.col === col ? -prev.dir : (col === "w3_gain" || col === "ctrl_gain" ? -1 : 1) };
      renderBenchSection(b);
    });
  });
}

function renderAll() {
  renderKPIs();
  renderGeomean();
  renderWaveEvolution();
  renderEvidence();
  DATA.benchmarks.forEach(renderBenchSection);
}

function init() {
  // Nav pills
  const pills = document.getElementById("nav-pills");
  pills.innerHTML = `<a class="pill" href="#overview">Overview</a>` +
    DATA.benchmarks.map(b => `<a class="pill" href="#bench-${b.id}">${b.id}</a>`).join("");

  // Bench containers
  const host = document.getElementById("bench-sections");
  host.innerHTML = DATA.benchmarks.map(b => `<section id="bench-${b.id}" class="card bench-sec"></section>`).join("");

  // Meta provenance
  const m = DATA.meta || {};
  const tv = m.tool_versions || {};
  document.getElementById("meta-line").textContent =
    `${DATA.os} ${DATA.arch} · ${m.cpu || ""} (${m.cpu_count || ""} threads) · Keel ${m.keel_short_sha || "wave4"} · scale=${DATA.scale} · ${m.timestamp_utc || ""}`;
  document.getElementById("toolchain-pills").innerHTML = Object.entries(tv)
    .map(([k, v]) => `<span class="badge mono">${esc(k)}: ${esc(String(v).slice(0, 42))}</span>`).join(" ");

  // Controls
  document.getElementById("btn-log").addEventListener("click", () => { state.scale = "log"; syncBtns(); renderAll(); });
  document.getElementById("btn-lin").addEventListener("click", () => { state.scale = "linear"; syncBtns(); renderAll(); });
  document.getElementById("btn-hist").addEventListener("click", () => { state.showHist = !state.showHist; syncBtns(); renderAll(); });
  document.getElementById("sel-metric").addEventListener("change", e => { state.metric = e.target.value; renderAll(); });
  document.getElementById("sel-cat").addEventListener("change", e => { state.cat = e.target.value; renderAll(); });
  document.getElementById("sel-gm").addEventListener("change", e => { state.geomeanSuite = e.target.value; renderGeomean(); });
  document.getElementById("inp-search").addEventListener("input", e => { state.search = e.target.value.trim().toLowerCase(); DATA.benchmarks.forEach(renderBenchSection); });

  const themeBtn = document.getElementById("btn-theme");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      document.documentElement.classList.toggle("light");
      themeBtn.textContent = document.documentElement.classList.contains("light") ? "Dark" : "Light";
    });
  }
  window.addEventListener("themechange", renderAll);

  function syncBtns() {
    document.getElementById("btn-log").classList.toggle("active", state.scale === "log");
    document.getElementById("btn-lin").classList.toggle("active", state.scale === "linear");
    document.getElementById("btn-hist").classList.toggle("active", state.showHist);
  }
  syncBtns();
  renderAll();
}

init();
"""


def render_html(payload, artifact_mode=False):
    data_json = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    head_extra = (
        '<script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>\n'
        f"<style>{ARTIFACT_CSS}</style>"
        if artifact_mode
        else f"<style>{STANDALONE_CSS}</style>"
    )
    body_cls = 'class="bg-[var(--background)] text-[var(--foreground)] antialiased m-0 p-0"' if artifact_mode else ""
    theme_btn = "" if artifact_mode else '<button id="btn-theme" class="btn" title="Toggle theme">Light</button>'
    js = APP_JS.replace("__DATA_JSON__", data_json).replace("__IS_ARTIFACT__", "true" if artifact_mode else "false")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Keel Wave 4 Benchmarks</title>
{head_extra}
</head>
<body {body_cls}>
<div class="sticky-nav">
  <div class="nav-inner">
    <div class="pills" id="nav-pills"></div>
    <div class="controls-row">
      <button id="btn-log" class="btn active">Log</button>
      <button id="btn-lin" class="btn">Linear</button>
      <button id="btn-hist" class="btn active">Keel History</button>
      <select id="sel-metric" title="Metric">
        <option value="warm_median_ms">Warm Median (ms)</option>
        <option value="warm_min_ms">Warm Min (ms)</option>
        <option value="cold_wall_ms">Cold Wall (ms)</option>
        <option value="warm_cpu_ms">Warm CPU (ms)</option>
        <option value="peak_rss_mb">Peak RAM (MB)</option>
        <option value="bin_kb">Artifact Size (KB)</option>
      </select>
      <select id="sel-cat" title="Category">
        <option value="all">All Categories</option>
        <option value="keel">Keel Only</option>
        <option value="native">Native Peers</option>
        <option value="jvm">JVM</option>
        <option value="dotnet">CLR / .NET</option>
        <option value="wasm">WASM / JS</option>
      </select>
      <input id="inp-search" type="search" placeholder="Filter target..."/>
      {theme_btn}
    </div>
  </div>
</div>

<div class="wrap">
  <section id="overview" class="card">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px">
      <div>
        <h1 class="h1">Keel Wave 4 — Full Benchmark Report (All Languages × 01..11)</h1>
        <div id="meta-line" class="muted mono" style="font-size:12px;margin-top:6px"></div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <span id="parity-badge" class="badge badge-ok">Parity</span>
        <span class="badge">keel-benchmarks c94e975</span>
      </div>
    </div>
    <div id="toolchain-pills" style="display:flex;flex-wrap:wrap;gap:6px;margin-top:12px"></div>
    <div class="muted" style="font-size:12px;margin-top:10px">Methodology: quiet-host Ryzen 7 7800X3D · <code>--scale full --keel-vm-reps jit</code> · AOT/Native targets <code>1w/3r</code>, HotSpot/CoreCLR/Keel JVM/Keel CLR/Node JS <code>3w/5r</code>, Keel WASM (V8) <code>0w/1r</code> (matching historical Control/W2/W3; includes Liftoff→TurboFan OSR compile time). Dual Heap + Arena rows shown on <code>02</code> for C, Rust, and Rust WASM. Historical Keel Control/W2/W3 baselines loaded from prior same-host JSON runs.</div>
  </section>

  <div id="kpi-row" class="grid-4 gap-top"></div>

  <div class="grid-2 gap-top">
    <section class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <h2 class="section-title" style="margin:0">Cross-Workload Geomean Ranking</h2>
        <select id="sel-gm">
          <option value="all">All 11 Tests (01..11)</option>
          <option value="01-07">Core 7 Tests (01..07)</option>
          <option value="08-11">Extended 4 Tests (08..11)</option>
        </select>
      </div>
      <div id="geomean-chart" style="overflow-x:auto"></div>
    </section>

    <section class="card">
      <h2 class="section-title">Keel 4-Wave Evolution (01–07 Geomean, ms)</h2>
      <div id="evolution-chart" style="overflow-x:auto"></div>
      <div class="tbl-wrap">
        <table>
          <thead><tr><th>Target</th><th>Ctrl</th><th>W2</th><th>W3</th><th>W4</th><th>W3→W4</th><th>Ctrl→W4</th></tr></thead>
          <tbody id="evolution-table"></tbody>
        </table>
      </div>
    </section>
  </div>

  <section class="card gap-top">
    <h2 class="section-title">Wave 4 Bytecode / CIL / IR / I/O Optimization Evidence</h2>
    <div id="evidence-grid" class="grid-2" style="margin-top:10px"></div>
  </section>

  <div id="bench-sections"></div>
</div>

<div id="tooltip" class="tooltip"></div>
<script>{js}</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wave4", required=True)
    ap.add_argument("--control", default=DEFAULT_HIST["control"])
    ap.add_argument("--wave2", default=DEFAULT_HIST["wave2"])
    ap.add_argument("--wave3", default=DEFAULT_HIST["wave3"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--artifact-out", default=None)
    args = ap.parse_args()

    w4 = load_json(args.wave4)
    if not w4:
        print(f"ERROR: missing wave4 JSON {args.wave4}", file=sys.stderr)
        return 1
    payload = build_payload(w4, load_json(args.control), load_json(args.wave2), load_json(args.wave3))
    out_p = pathlib.Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(render_html(payload, artifact_mode=False), encoding="utf-8")
    print(f"Wrote standalone HTML -> {out_p} ({out_p.stat().st_size} bytes)")
    if args.artifact_out:
        art_p = pathlib.Path(args.artifact_out)
        art_p.parent.mkdir(parents=True, exist_ok=True)
        art_p.write_text(render_html(payload, artifact_mode=True), encoding="utf-8")
        print(f"Wrote artifact HTML   -> {art_p} ({art_p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
