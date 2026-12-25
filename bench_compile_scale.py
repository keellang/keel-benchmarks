#!/usr/bin/env python3
"""19_compile_scale: Toolchain & Compiler Scaling Probe (Keel-Diagnostic Track).

Synthesizes isolated temporary Keel projects across:
  - module counts (e.g. 4 / 16 / 64)
  - generic instantiation counts (e.g. 8 / 32 / 128)
  - single-function size crossing ir_inline max_caller_instrs=1000 (e.g. 200 / 900 / 1200)

Measures clean build wall ms, compiler peak RSS (via run_bench.run_measured),
artifact size (KB), and output cold startup ms. Kept separate from runtime leaderboards.
"""
import argparse
import datetime
import json
import os
import pathlib
import platform
import tempfile

import run_bench

ROOT = pathlib.Path(__file__).resolve().parent
RESULTS = ROOT / "results"


def gen_modules_project(proj_dir: pathlib.Path, mod_count: int) -> None:
    src = proj_dir / "src"
    src.mkdir(parents=True, exist_ok=True)
    (proj_dir / "keel.toml").write_text(
        '[package]\nname = "scale_mods"\nversion = "0.1.0"\nentry = "main"\nsrc_dir = "src"\n\n'
        '[dependencies]\nstd = { builtin = "std" }\n',
        encoding="utf-8",
    )
    imports = []
    calls = []
    for i in range(mod_count):
        mname = f"m_{i:03d}"
        imports.append(f"import module {mname}")
        prev = f"m_{i-1:03d}.f_{i-1:03d}(x)" if i > 0 else "x"
        dep_imp = f"import module m_{i-1:03d}\n" if i > 0 else ""
        (src / f"{mname}.keel").write_text(
            f'package scale_mods version "0.1.0"\nmodule {mname}\n{dep_imp}\n'
            f"pub fn f_{i:03d}(x: Int) -> Int / {{}} =\n"
            f"  ({prev}).wrapping_mul({3 + (i % 7)}).wrapping_add({i + 1})\n",
            encoding="utf-8",
        )
        calls.append(f"  acc = acc.wrapping_add({mname}.f_{i:03d}(i + {i}))")
    (src / "main.keel").write_text(
        'package scale_mods version "0.1.0"\nmodule main\nimport package std\n'
        + "\n".join(imports)
        + "\n\nfn main() -> Result[Unit, String] / IO {\n  let mut acc = 0\n  let mut i = 0\n"
        + "  while i < 8 {\n"
        + "\n".join(calls)
        + '\n    i = i + 1\n  }\n  std.io.println("${acc}")?\n  .Ok(unit)\n}\n',
        encoding="utf-8",
    )


def gen_generics_project(proj_dir: pathlib.Path, inst_count: int) -> None:
    src = proj_dir / "src"
    src.mkdir(parents=True, exist_ok=True)
    (proj_dir / "keel.toml").write_text(
        '[package]\nname = "scale_generics"\nversion = "0.1.0"\nentry = "main"\nsrc_dir = "src"\n\n'
        '[dependencies]\nstd = { builtin = "std" }\n',
        encoding="utf-8",
    )
    decls = [
        "record BoxG[T](v: T, k: Int)",
        "fn fold_g[T](b: BoxG[T], f: fn(T) -> Int / {}) -> Int / {} = f(b.v).wrapping_add(b.k)",
    ]
    body = ["  let mut acc = 0"]
    for i in range(inst_count):
        decls.append(f"record W{i:03d}(a: Int, b: Int)")
        body.append(
            f"  acc = acc.wrapping_add(fold_g(BoxG(W{i:03d}({i}, {i+1}), {i}), w => w.a.wrapping_add(w.b)))"
        )
    (src / "main.keel").write_text(
        'package scale_generics version "0.1.0"\nmodule main\nimport package std\n\n'
        + "\n".join(decls)
        + "\n\nfn main() -> Result[Unit, String] / IO {\n"
        + "\n".join(body)
        + '\n  std.io.println("${acc}")?\n  .Ok(unit)\n}\n',
        encoding="utf-8",
    )


def gen_caller_size_project(proj_dir: pathlib.Path, stmt_count: int) -> None:
    src = proj_dir / "src"
    src.mkdir(parents=True, exist_ok=True)
    (proj_dir / "keel.toml").write_text(
        '[package]\nname = "scale_caller"\nversion = "0.1.0"\nentry = "main"\nsrc_dir = "src"\n\n'
        '[dependencies]\nstd = { builtin = "std" }\n',
        encoding="utf-8",
    )
    lines = ["fn big_fn(seed: Int) -> Int / {} {", "  let mut x = seed"]
    for i in range(stmt_count):
        lines.append(f"  x = x.wrapping_mul({3 + (i % 5)}).wrapping_add({i + 1})")
    lines.append("  x")
    lines.append("}")
    (src / "main.keel").write_text(
        'package scale_caller version "0.1.0"\nmodule main\nimport package std\n\n'
        + "\n".join(lines)
        + '\n\nfn main() -> Result[Unit, String] / IO {\n  std.io.println("${big_fn(7)}")?\n  .Ok(unit)\n}\n',
        encoding="utf-8",
    )


def measure_case(tools, keel_repo, case_name, param, gen_fn, backends, timeout):
    exe_ext = ".exe" if run_bench.IS_WIN else ""
    nat_env = run_bench._keel_base_env(keel_repo)
    jvm_env = run_bench._jvm_build_env(tools, keel_repo)
    clr_env = run_bench._clr_build_env(tools, keel_repo)
    rows = []
    with tempfile.TemporaryDirectory(prefix=f"keel_cscale_{case_name}_") as td:
        td_path = pathlib.Path(td)
        proj = td_path / "proj"
        out = td_path / "out"
        out.mkdir(parents=True, exist_ok=True)
        gen_fn(proj, param)

        specs = []
        if "keel-native" in backends:
            art = out / f"{case_name}{exe_ext}"
            specs.append((
                "Keel Native",
                [tools["keel"], "build", "--release", "--opt", "--no-cache", "-p", str(proj), "-o", str(art)],
                nat_env, art, [str(art)], None,
            ))
        if "keel-wasm" in backends and tools.get("node") and tools.get("wasm_host"):
            art = out / f"{case_name}.wasm"
            specs.append((
                "Keel WASM (V8)",
                [tools["keel"], "--project", str(proj), "--opt", "--emit-wasm", str(art)],
                nat_env, art, [tools["node"], tools["wasm_host"], str(art)], {"KEEL_WASM_ARGS_JSON": "[]"},
            ))
        if "keel-jvm" in backends and tools.get("java25") and tools.get("jvm_runtime_dir"):
            art = out / f"{case_name}.jar"
            specs.append((
                "Keel JVM",
                [tools["keel"], "--project", str(proj), "--opt", "--emit-jvm", str(art)],
                jvm_env, art, [tools["java25"], "-jar", str(art)], None,
            ))
        if "keel-clr" in backends and tools.get("dotnet") and tools.get("clr_runtime_dir"):
            clr_dir = out / "clr"
            clr_dir.mkdir(parents=True, exist_ok=True)
            art = clr_dir / f"{case_name}.dll"
            specs.append((
                "Keel CLR",
                [tools["keel"], "--project", str(proj), "--opt", "--emit-clr", str(art)],
                clr_env, art, [tools["dotnet"], str(art)], None,
            ))

        for label, build_cmd, env, art, run_cmd, run_env in specs:
            br = run_bench.run_measured(build_cmd, env=env, timeout=timeout, cwd=str(out))
            row = {
                "case": case_name,
                "param": param,
                "backend": label,
                "status": "OK" if (not br.get("timeout") and br["rc"] == 0 and art.is_file()) else (
                    "TIMEOUT" if br.get("timeout") else f"BUILD_ERR({br['rc']})"
                ),
                "build_wall_ms": br.get("wall_ms"),
                "build_cpu_ms": br.get("cpu_ms"),
                "build_peak_rss_mb": br.get("peak_rss_mb"),
                "build_peak_commit_mb": br.get("peak_commit_mb"),
                "artifact_kb": (art.stat().st_size / 1024.0) if art.is_file() else 0.0,
            }
            if row["status"] == "OK":
                rr = run_bench.run_measured(run_cmd, env=run_env, timeout=60, cwd=str(out))
                row["cold_startup_ms"] = rr.get("wall_ms") if (not rr.get("timeout") and rr["rc"] == 0) else None
                row["run_rc"] = rr.get("rc")
            else:
                row["stderr"] = (br.get("stderr") or br.get("stdout") or "")[:400]
            rows.append(row)
            print(
                f"  [{case_name}={param:4d}] {label:16s}: {row['status']:12s} "
                f"build={row['build_wall_ms'] or 0:8.1f}ms rss={row['build_peak_rss_mb'] or 0:6.1f}MB "
                f"size={row['artifact_kb']:7.1f}KB startup={row.get('cold_startup_ms') or 0:6.1f}ms",
                flush=True,
            )
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keel", default=None)
    ap.add_argument("--keel-repo", default=str(ROOT.parent / "keel-lang"))
    ap.add_argument("--scale", choices=["smoke", "full"], default="smoke")
    ap.add_argument("--backends", default="keel-native,keel-wasm,keel-jvm,keel-clr")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    tools = run_bench.discover_tools(args.keel, args.keel_repo)
    if not tools.get("keel"):
        raise SystemExit("Keel binary not found")
    backends = {x.strip() for x in args.backends.split(",") if x.strip()}

    if args.scale == "smoke":
        matrix = [
            ("modules", [4, 16], gen_modules_project),
            ("generics", [8, 32], gen_generics_project),
            ("caller_stmts", [200, 900], gen_caller_size_project),
        ]
    else:
        matrix = [
            ("modules", [4, 16, 64], gen_modules_project),
            ("generics", [8, 32, 128], gen_generics_project),
            ("caller_stmts", [200, 900, 1200], gen_caller_size_project),
        ]

    all_rows = []
    for name, params, fn in matrix:
        print(f"\n=== 19_compile_scale: {name} ===", flush=True)
        for p in params:
            all_rows.extend(measure_case(tools, args.keel_repo, name, p, fn, backends, args.timeout))

    report = {
        "track": "toolchain",
        "benchmark": "19_compile_scale",
        "scale": args.scale,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "os": platform.platform(),
        "meta": run_bench.collect_metadata(tools, args.keel_repo),
        "rows": all_rows,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    out_path = pathlib.Path(args.out) if args.out else (RESULTS / f"compile_scale_{args.scale}.json")
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved compile-scale report -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
