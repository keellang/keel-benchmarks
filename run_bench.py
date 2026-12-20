#!/usr/bin/env python3
"""Cross-platform Keel vs Multi-Language Benchmark & Corner-Case Runner.
Measures warm median ms, cold wall ms, user+sys CPU ms, CPU %, peak RAM (MB),
binary size, and Keel GC profile stats across Windows, Linux, and macOS.
"""
import argparse
import ctypes
import json
import os
import pathlib
import platform
import shutil
import statistics
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent
BUILD = ROOT / "build"
RESULTS = ROOT / "results"
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

# ==================== OS Process CPU & Peak RAM Measurement ====================

if IS_WIN:
    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_uint32),
            ("PageFaultCount", ctypes.c_uint32),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _psapi = ctypes.WinDLL("psapi", use_last_error=True)

    def _ft_to_ms(ft):
        val = (ft.dwHighDateTime << 32) | ft.dwLowDateTime
        return val / 10000.0  # 100-ns units -> ms

    def run_measured(cmd, env=None, timeout=180, cwd=None):
        e = os.environ.copy()
        if env:
            e.update(env)
        t0 = time.perf_counter()
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e, cwd=cwd)
        try:
            stdout, stderr = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            stdout, stderr = p.communicate()
            return {"rc": -9, "timeout": True, "stdout": stdout, "stderr": stderr, "wall_ms": (time.perf_counter() - t0) * 1000.0}
        wall_ms = (time.perf_counter() - t0) * 1000.0
        # Query process handle BEFORE Popen closes it
        h = int(p._handle)
        ct, et, kt, ut = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        ok_t = _kernel32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut))
        pmc = PROCESS_MEMORY_COUNTERS_EX()
        pmc.cb = ctypes.sizeof(pmc)
        ok_m = _psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
        cpu_user_ms = _ft_to_ms(ut) if ok_t else 0.0
        cpu_sys_ms = _ft_to_ms(kt) if ok_t else 0.0
        peak_rss_mb = (pmc.PeakWorkingSetSize / (1024.0 * 1024.0)) if ok_m else 0.0
        peak_commit_mb = (pmc.PeakPagefileUsage / (1024.0 * 1024.0)) if ok_m else 0.0
        return {
            "rc": p.returncode,
            "timeout": False,
            "stdout": stdout,
            "stderr": stderr,
            "wall_ms": wall_ms,
            "cpu_ms": cpu_user_ms + cpu_sys_ms,
            "cpu_user_ms": cpu_user_ms,
            "cpu_sys_ms": cpu_sys_ms,
            "cpu_pct": ((cpu_user_ms + cpu_sys_ms) / wall_ms * 100.0) if wall_ms > 0 else 0.0,
            "peak_rss_mb": peak_rss_mb,
            "peak_commit_mb": peak_commit_mb,
        }
else:
    def _ensure_linux_rss_helper():
        if IS_MAC:
            return None
        helper = BUILD / "measure_rss"
        if helper.is_file():
            return str(helper)
        clang = shutil.which("clang") or shutil.which("cc")
        if not clang:
            return None
        BUILD.mkdir(parents=True, exist_ok=True)
        src = BUILD / "measure_rss.c"
        src.write_text(
            "#include <stdio.h>\n#include <stdlib.h>\n#include <unistd.h>\n#include <sys/wait.h>\n#include <sys/resource.h>\n"
            "int main(int argc, char **argv) {\n"
            "  if (argc < 3) return 2;\n"
            "  const char *out = argv[1];\n"
            "  pid_t pid = fork();\n"
            "  if (pid == 0) { execvp(argv[2], argv + 2); _exit(127); }\n"
            "  if (pid < 0) return 2;\n"
            "  int st = 0; struct rusage ru;\n"
            "  if (wait4(pid, &st, 0, &ru) < 0) return 2;\n"
            "  FILE *f = fopen(out, \"w\");\n"
            "  if (f) { fprintf(f, \"%ld\\n\", ru.ru_maxrss); fclose(f); }\n"
            "  return WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);\n"
            "}\n",
            encoding="utf-8",
        )
        r = subprocess.run([clang, "-O2", str(src), "-o", str(helper)], capture_output=True)
        return str(helper) if (r.returncode == 0 and helper.is_file()) else None

    def run_measured(cmd, env=None, timeout=180, cwd=None):
        import tempfile
        e = os.environ.copy()
        if env:
            e.update(env)
        rss_file = None
        actual_cmd = list(cmd)
        helper = _ensure_linux_rss_helper()
        if helper:
            fd, rss_file = tempfile.mkstemp(prefix="keel_rss_", suffix=".txt")
            os.close(fd)
            actual_cmd = [helper, rss_file] + actual_cmd
        try:
            with tempfile.TemporaryFile(mode="w+") as fout, tempfile.TemporaryFile(mode="w+") as ferr:
                t0 = time.perf_counter()
                p = subprocess.Popen(actual_cmd, stdout=fout, stderr=ferr, env=e, cwd=cwd)
                deadline = t0 + timeout
                rusage = None
                rc = None
                while True:
                    pid, status, ru = os.wait4(p.pid, os.WNOHANG)
                    if pid != 0:
                        rusage = ru
                        rc = os.waitstatus_to_exitcode(status)
                        break
                    if time.perf_counter() > deadline:
                        p.kill()
                        _, status, ru = os.wait4(p.pid, 0)
                        fout.seek(0); ferr.seek(0)
                        return {"rc": -9, "timeout": True, "stdout": fout.read(), "stderr": ferr.read(), "wall_ms": (time.perf_counter() - t0) * 1000.0}
                    time.sleep(0.002)
                wall_ms = (time.perf_counter() - t0) * 1000.0
                fout.seek(0); ferr.seek(0)
                stdout, stderr = fout.read(), ferr.read()
            cpu_user_ms = rusage.ru_utime * 1000.0
            cpu_sys_ms = rusage.ru_stime * 1000.0
            rss_bytes = rusage.ru_maxrss if IS_MAC else rusage.ru_maxrss * 1024
            if rss_file and pathlib.Path(rss_file).is_file():
                try:
                    raw = pathlib.Path(rss_file).read_text().strip().splitlines()
                    if raw:
                        rss_bytes = int(raw[-1].strip()) * 1024
                except Exception:
                    pass
            peak_rss_mb = rss_bytes / (1024.0 * 1024.0)
        finally:
            if rss_file:
                try:
                    os.unlink(rss_file)
                except OSError:
                    pass
        return {
            "rc": rc,
            "timeout": False,
            "stdout": stdout,
            "stderr": stderr,
            "wall_ms": wall_ms,
            "cpu_ms": cpu_user_ms + cpu_sys_ms,
            "cpu_user_ms": cpu_user_ms,
            "cpu_sys_ms": cpu_sys_ms,
            "cpu_pct": ((cpu_user_ms + cpu_sys_ms) / wall_ms * 100.0) if wall_ms > 0 else 0.0,
            "peak_rss_mb": peak_rss_mb,
            "peak_commit_mb": peak_rss_mb,
        }


# ==================== Toolchain Discovery ====================

def find_tool(candidates):
    for c in candidates:
        if not c:
            continue
        p = pathlib.Path(os.path.expandvars(os.path.expanduser(c)))
        if p.is_file():
            return str(p)
        w = shutil.which(c)
        if w:
            return w
    return None

def discover_tools(keel_bin_arg, keel_repo_arg):
    import glob
    home = os.environ.get("USERPROFILE" if IS_WIN else "HOME", "")
    keel_repo = pathlib.Path(keel_repo_arg)
    keel_bin = keel_bin_arg or str(keel_repo / "target/bootstrap" / ("keel.exe" if IS_WIN else "keel"))
    wasm_host = str(keel_repo / "runtime/keel_wasm_host.mjs")

    mac_graal_javas = sorted(glob.glob("/Library/Java/JavaVirtualMachines/*graal*/Contents/Home/bin/java")) if IS_MAC else []
    mac_graal_nis = sorted(glob.glob("/Library/Java/JavaVirtualMachines/*graal*/Contents/Home/bin/native-image")) if IS_MAC else []

    node_bin = find_tool(["node", "/opt/homebrew/bin/node" if IS_MAC else "", "/usr/bin/node", f"{home}/.local/bin/node"])
    if node_bin:
        try:
            if subprocess.run([node_bin, "--version"], capture_output=True, timeout=5).returncode != 0:
                node_bin = None
        except Exception:
            node_bin = None
    tools = {
        "keel": keel_bin if pathlib.Path(keel_bin).is_file() else None,
        "wasm_host": wasm_host if pathlib.Path(wasm_host).is_file() else None,
        "clang": find_tool(["clang"]),
        "rustc": find_tool(["rustc", f"{home}/.cargo/bin/rustc" + (".exe" if IS_WIN else "")]),
        "go": find_tool(["go", "/opt/homebrew/bin/go" if IS_MAC else ""]),
        "node": node_bin,
        "wasmtime": find_tool(["wasmtime", "/opt/homebrew/bin/wasmtime" if IS_MAC else ""]),
        "java25": find_tool([
            f"{home}/scoop/apps/temurin25-jdk/current/bin/java.exe" if IS_WIN else "",
            "/opt/homebrew/opt/openjdk@25/bin/java" if IS_MAC else "",
            "/usr/lib/jvm/java-25-openjdk/bin/java",
            "java",
        ]),
        "javac25": find_tool([
            f"{home}/scoop/apps/temurin25-jdk/current/bin/javac.exe" if IS_WIN else "",
            "/opt/homebrew/opt/openjdk@25/bin/javac" if IS_MAC else "",
            "/usr/lib/jvm/java-25-openjdk/bin/javac",
            "javac",
        ]),
        "graal_java": find_tool([
            f"{home}/scoop/apps/graalvm25-jdk/current/bin/java.exe" if IS_WIN else "",
        ] + mac_graal_javas),
        "native_image": find_tool([
            f"{home}/scoop/apps/graalvm25-jdk/current/bin/native-image.cmd" if IS_WIN else "",
            f"{home}/scoop/apps/graalvm25-jdk/current/bin/native-image.exe" if IS_WIN else "",
        ] + mac_graal_nis + ["native-image"]),
        "dotnet": find_tool([
            f"{home}/scoop/apps/dotnet-sdk/current/dotnet.exe" if IS_WIN else "",
            "/opt/homebrew/bin/dotnet" if IS_MAC else "",
            "/usr/local/share/dotnet/dotnet" if IS_MAC else "",
            "dotnet",
        ]),
        "opam": find_tool(["opam"]),
        "ocamlopt": find_tool(["ocamlopt", "/opt/homebrew/bin/ocamlopt" if IS_MAC else ""]),
        "ghc": find_tool([
            f"{home}/scoop/apps/haskell/current/lib/bin/ghc.exe" if IS_WIN else "",
            f"{home}/.ghcup/bin/ghc",
            "/opt/homebrew/bin/ghc" if IS_MAC else "",
            "ghc",
        ]),
    }
    return tools


def parse_output(text, is_wasm_host=False):
    if is_wasm_host:
        j = json.loads(text)
        text = "".join(item[1] for item in j.get("output", []) if item[0] == "stdout")
    runs = []
    checksum = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("RUN_MS="):
            runs.append(float(line.split("=", 1)[1]))
        elif line.startswith("CHECKSUM="):
            checksum = line.split("=", 1)[1].strip()
    return runs, checksum


def build_all(tools, skip_native_image=False):
    BUILD.mkdir(parents=True, exist_ok=True)
    exe_ext = ".exe" if IS_WIN else ""
    targets = {}  # bench_id -> list of target descriptors

    def add(bid, name, cmd, cold_args_fn, warm_args_fn, bin_path=None, env=None, is_wasm=False, category="native"):
        targets.setdefault(bid, []).append({
            "name": name, "cmd": cmd, "cold_args_fn": cold_args_fn, "warm_args_fn": warm_args_fn,
            "bin_path": bin_path, "env": env or {}, "is_wasm": is_wasm, "category": category,
        })

    # --- 1. Keel Native (--release --opt) & Keel WASM (Node V8) ---
    keel_benches = [
        ("01", "01_scalar_hash"),
        ("02", "02_gc_trees_barriers"),
        ("03", "03_json_ast_utf8"),
        ("04", "04_async_concurrency"),
        ("05", "08_nbody_f64"),
        ("06", "09_fannkuch_redux"),
        ("07", "10_ds_dijkstra_sort"),
    ]
    std_benches = [
        ("01", "01_scalar_hash"),
        ("02", "02_gc_trees_barriers"),
        ("03", "03_json_ast_utf8"),
        ("04", "04_async_concurrency"),
        ("05", "05_nbody_f64"),
        ("06", "06_fannkuch_redux"),
        ("07", "07_ds_dijkstra_sort"),
    ]
    c_benches = [
        ("01", "01_scalar_hash"),
        ("02", "02_gc_trees_barriers"),
        ("03", "03_json_ast_utf8"),
        ("05", "05_nbody_f64"),
        ("06", "06_fannkuch_redux"),
        ("07", "07_ds_dijkstra_sort"),
    ]
    if tools["keel"]:
        for bid, bname in keel_benches:
            proj = str(ROOT / "keel" / bname)
            out_dir = BUILD / "keel" / bname
            out_dir.mkdir(parents=True, exist_ok=True)
            exe = str(out_dir / f"{bname}_opt{exe_ext}")
            wasm = str(out_dir / f"{bname}.wasm")
            print(f"[build] Keel {bname} (native --release --opt + wasm)...", flush=True)
            r = subprocess.run([tools["keel"], "build", "--release", "--opt", "--no-cache", "-p", proj, "-o", exe], capture_output=True, text=True)
            if r.returncode == 0:
                add(bid, "Keel Native", [exe], lambda a: a, lambda a: a, bin_path=exe, category="keel")
            else:
                print(f"  WARN Keel native {bname} build failed: {r.stderr[:300]}", flush=True)
            rw = subprocess.run([tools["keel"], "--project", proj, "--opt", "--emit-wasm", wasm], capture_output=True, text=True)
            if rw.returncode == 0 and tools["node"] and tools["wasm_host"]:
                add(bid, "Keel WASM (V8)", [tools["node"], tools["wasm_host"], wasm],
                    lambda a: [], lambda a: [], bin_path=wasm, is_wasm=True, category="wasm")

    # --- 2. C (Clang -O3) ---
    if tools["clang"]:
        c_dir = BUILD / "c"
        c_dir.mkdir(parents=True, exist_ok=True)
        for bid, bname in c_benches:
            src = str(ROOT / "c" / f"{bname}.c")
            exe = str(c_dir / f"{bname}{exe_ext}")
            print(f"[build] C (clang -O3) {bname}...", flush=True)
            r = subprocess.run([tools["clang"], "-O3", "-ffp-contract=off", src, "-o", exe], capture_output=True, text=True)
            if r.returncode == 0:
                add(bid, "C (Clang -O3)", [exe], lambda a: a, lambda a: a, bin_path=exe, category="native")
            else:
                print(f"  WARN C {bname} failed: {r.stderr[:300]}", flush=True)

    # --- 3. Rust (Native + wasm32-wasip1 on Wasmtime) ---
    if tools["rustc"]:
        rs_dir = BUILD / "rust"
        rs_dir.mkdir(parents=True, exist_ok=True)
        for bid, bname in std_benches:
            src = str(ROOT / "rust" / f"{bname}.rs")
            exe = str(rs_dir / f"{bname}{exe_ext}")
            print(f"[build] Rust (-O3) {bname}...", flush=True)
            r = subprocess.run([tools["rustc"], "--edition", "2021", "-C", "opt-level=3", src, "-o", exe], capture_output=True, text=True)
            if r.returncode == 0:
                add(bid, "Rust (-O3)", [exe], lambda a: a, lambda a: a, bin_path=exe, category="native")
            else:
                print(f"  WARN Rust {bname} failed: {r.stderr[:300]}", flush=True)
            if bid in ("01", "02", "03", "05", "06", "07") and tools["wasmtime"]:
                wasm = str(rs_dir / f"{bname}.wasm")
                rw = subprocess.run([tools["rustc"], "--edition", "2021", "--target", "wasm32-wasip1", "-C", "opt-level=3", src, "-o", wasm], capture_output=True, text=True)
                if rw.returncode == 0:
                    add(bid, "Rust WASM (Wasmtime)", [tools["wasmtime"], wasm], lambda a: a, lambda a: a, bin_path=wasm, category="wasm")

    # --- 4. Go ---
    if tools["go"]:
        go_dir = BUILD / "go"
        go_dir.mkdir(parents=True, exist_ok=True)
        for bid, bname in std_benches:
            src = str(ROOT / "go" / bname / "main.go")
            exe = str(go_dir / f"{bname}{exe_ext}")
            print(f"[build] Go {bname}...", flush=True)
            r = subprocess.run([tools["go"], "build", "-o", exe, src], capture_output=True, text=True)
            if r.returncode == 0:
                add(bid, "Go", [exe], lambda a: a, lambda a: a, bin_path=exe, category="native")
            else:
                print(f"  WARN Go {bname} failed: {r.stderr[:300]}", flush=True)

    # --- 5. Java 25 LTS & GraalVM 25 (JIT + Native Image) ---
    java_classes = [
        ("01", "Bench01ScalarHash"),
        ("02", "Bench02GcTrees"),
        ("03", "Bench03JsonAst"),
        ("04", "Bench04Async"),
        ("05", "Bench05NBody"),
        ("06", "Bench06Fannkuch"),
        ("07", "Bench07DsDijkstra"),
    ]
    if tools["javac25"] and tools["java25"]:
        j_dir = BUILD / "java"
        j_dir.mkdir(parents=True, exist_ok=True)
        srcs = [str(ROOT / "java" / f"{cls}.java") for _, cls in java_classes]
        print("[build] Java 25 classes...", flush=True)
        r = subprocess.run([tools["javac25"], "-d", str(j_dir)] + srcs, capture_output=True, text=True)
        if r.returncode == 0:
            for bid, cls in java_classes:
                add(bid, "Java 25 (HotSpot JIT)", [tools["java25"], "-cp", str(j_dir), cls],
                    lambda a: a, lambda a: a, bin_path=str(j_dir / f"{cls}.class"), category="jvm")
                if tools["graal_java"]:
                    add(bid, "GraalVM 25 (JIT)", [tools["graal_java"], "-cp", str(j_dir), cls],
                        lambda a: a, lambda a: a, bin_path=str(j_dir / f"{cls}.class"), category="jvm")
                if tools["native_image"] and not skip_native_image:
                    ni_dir = BUILD / "graal_ni"
                    ni_dir.mkdir(parents=True, exist_ok=True)
                    out_bin = str(ni_dir / f"{cls}{exe_ext}")
                    print(f"[build] GraalVM 25 Native Image {cls}...", flush=True)
                    ni_cmd = [tools["native_image"], "-O2", "-cp", str(j_dir), cls, "-o", str(ni_dir / cls)]
                    # On Windows, native-image needs MSVC vcvars env if not already in PATH
                    if IS_WIN:
                        vcvars = find_vcvars64()
                        if vcvars:
                            rni = subprocess.run(f'cmd /c ""{vcvars}" >nul && "{tools["native_image"]}" -O2 -cp "{j_dir}" {cls} -o "{ni_dir / cls}""', shell=True, capture_output=True, text=True)
                        else:
                            rni = subprocess.run(ni_cmd, capture_output=True, text=True)
                    else:
                        rni = subprocess.run(ni_cmd, capture_output=True, text=True)
                    if rni.returncode == 0 and pathlib.Path(out_bin).is_file():
                        add(bid, "GraalVM 25 Native", [out_bin], lambda a: a, lambda a: a, bin_path=out_bin, category="jvm")
                    else:
                        print(f"  WARN GraalVM Native Image {cls} failed: {(rni.stderr or rni.stdout)[-400:]}", flush=True)
        else:
            print(f"  WARN javac25 failed: {r.stderr[:400]}", flush=True)

    # --- 6. C# (.NET 11 JIT + NativeAOT) ---
    if tools["dotnet"]:
        cs_proj = str(ROOT / "csharp/KeelBench.csproj")
        jit_dir = BUILD / "dotnet_jit"
        aot_dir = BUILD / "dotnet_aot"
        print("[build] .NET 11 JIT (Release)...", flush=True)
        r1 = subprocess.run([tools["dotnet"], "build", cs_proj, "-c", "Release", "-o", str(jit_dir), "--nologo"], capture_output=True, text=True)
        jit_dll = str(jit_dir / "KeelBench.dll")
        if r1.returncode == 0 and pathlib.Path(jit_dll).is_file():
            for bid, _ in keel_benches:
                add(bid, ".NET 11 (JIT)", [tools["dotnet"], jit_dll, bid], lambda a: a, lambda a: a, bin_path=jit_dll, category="dotnet")
        else:
            print(f"  WARN .NET JIT build failed: {(r1.stderr or r1.stdout)[-400:]}", flush=True)

        print("[build] .NET 11 NativeAOT...", flush=True)
        r2 = subprocess.run([tools["dotnet"], "publish", cs_proj, "-c", "Release", "-p:PublishAot=true", "-o", str(aot_dir), "--nologo"], capture_output=True, text=True)
        aot_exe = str(aot_dir / f"KeelBench{exe_ext}")
        if r2.returncode == 0 and pathlib.Path(aot_exe).is_file():
            for bid, _ in keel_benches:
                add(bid, ".NET 11 (NativeAOT)", [aot_exe, bid], lambda a: a, lambda a: a, bin_path=aot_exe, category="dotnet")
        else:
            print(f"  WARN .NET NativeAOT publish failed: {(r2.stderr or r2.stdout)[-400:]}", flush=True)

    # --- 7. OCaml 5.5 (ocamlopt -O2) ---
    if tools["opam"] or tools["ocamlopt"]:
        ml_dir = BUILD / "ocaml"
        ml_dir.mkdir(parents=True, exist_ok=True)
        ml_exe = str(ml_dir / f"bench{exe_ext}")
        ml_src = str(ROOT / "ocaml/bench.ml")
        print("[build] OCaml 5.5 (ocamlopt -O2)...", flush=True)
        cmd = ([tools["ocamlopt"]] if tools["ocamlopt"] else [tools["opam"], "exec", "--", "ocamlopt"]) + ["-O2", "-I", "+unix", "unix.cmxa", ml_src, "-o", ml_exe]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and pathlib.Path(ml_exe).is_file():
            for bid, _ in keel_benches:
                add(bid, "OCaml 5.5", [ml_exe, bid], lambda a: a, lambda a: a, bin_path=ml_exe, category="native")
        else:
            print(f"  WARN OCaml build failed: {r.stderr[:400]}", flush=True)

    # --- 8. Haskell (GHC -O2 -threaded) ---
    if tools["ghc"]:
        hs_dir = BUILD / "haskell"
        hs_dir.mkdir(parents=True, exist_ok=True)
        hs_exe = str(hs_dir / f"bench{exe_ext}")
        hs_src = str(ROOT / "haskell/Bench.hs")
        print("[build] Haskell (GHC -O2 -threaded)...", flush=True)
        r = subprocess.run([tools["ghc"], "-O2", "-threaded", "-rtsopts", "-with-rtsopts=-N", "-outputdir", str(hs_dir), hs_src, "-o", hs_exe], capture_output=True, text=True)
        if r.returncode == 0 and pathlib.Path(hs_exe).is_file():
            for bid, _ in keel_benches:
                add(bid, "Haskell (GHC -O2)", [hs_exe, bid], lambda a: a, lambda a: a, bin_path=hs_exe, category="native")
        else:
            print(f"  WARN Haskell build failed: {(r.stderr or r.stdout)[-400:]}", flush=True)

    # --- 9. Node V8 JS ---
    if tools["node"]:
        js_src = str(ROOT / "js/bench.mjs")
        for bid in ("01", "02", "03", "05", "06", "07"):
            add(bid, "Node V8 (JS)", [tools["node"], js_src, bid], lambda a: a, lambda a: a, bin_path=js_src, category="wasm")

    return targets


def find_vcvars64():
    for base in [
        r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
    ]:
        if pathlib.Path(base).is_file():
            return base
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keel", default=None)
    ap.add_argument("--keel-repo", default=str(pathlib.Path.cwd().parent / "keel-lang"))
    ap.add_argument("--skip-native-image", action="store_true")
    ap.add_argument("--scale", choices=["smoke", "full"], default="full")
    ap.add_argument("--only", default=None, help="Comma-separated benchmark IDs (e.g. 05,06,07)")
    args = ap.parse_args()

    tools = discover_tools(args.keel, args.keel_repo)
    print("=== Discovered Toolchains ===", flush=True)
    for k, v in tools.items():
        print(f"  {k:14s}: {v}", flush=True)

    targets = build_all(tools, skip_native_image=args.skip_native_image)

    # Workload parameters: (id, title, params_native, params_wasm)
    if args.scale == "smoke":
        specs = [
            ("01", "01_scalar_hash (BLAKE2b + Int64/F64)", ["2"], ["1"]),
            ("02", "02_gc_trees_barriers (Trees + Write Barriers)", ["12", "40"], ["10", "15"]),
            ("03", "03_json_ast_utf8 (JSON AST + UTF-8 + Trampoline)", ["5"], ["2"]),
            ("04", "04_async_concurrency (Channels + Mutex + Cancel)", ["2000", "40"], ["500", "20"]),
            ("05", "05_nbody_f64 (CLBG N-Body Float64)", ["50000"], ["50000"]),
            ("06", "06_fannkuch_redux (CLBG Fannkuch-Redux)", ["8"], ["8"]),
            ("07", "07_ds_dijkstra_sort (Sieve + MergeSort + Min-Heap Dijkstra)", [], []),
        ]
    else:
        specs = [
            ("01", "01_scalar_hash (BLAKE2b 4MiB + 1M scalar)", ["4"], ["4"]),
            ("02", "02_gc_trees_barriers (Depth 14 + 120 barrier rounds)", ["14", "120"], ["14", "120"]),
            ("03", "03_json_ast_utf8 (250 records x 10 + 10k trampoline)", ["10"], ["10"]),
            ("04", "04_async_concurrency (20k msgs + 100 cancel waves)", ["5000", "100"], ["5000", "100"]),
            ("05", "05_nbody_f64 (CLBG N-Body Float64, 100k steps)", ["100000"], ["100000"]),
            ("06", "06_fannkuch_redux (CLBG Fannkuch-Redux, N=9)", ["9"], ["9"]),
            ("07", "07_ds_dijkstra_sort (200k Sieve + 65k MergeSort + 4x2048 Dijkstra)", [], []),
        ]
    if args.only:
        only_ids = {x.strip() for x in args.only.split(",") if x.strip()}
        specs = [s for s in specs if s[0] in only_ids]

    RESULTS.mkdir(parents=True, exist_ok=True)
    os_tag = f"{platform.system().lower()}_{platform.machine().lower()}"
    report = {
        "os": platform.system(),
        "arch": platform.machine(),
        "scale": args.scale,
        "tools": tools,
        "benchmarks": {},
    }

    for bid, title, params, wasm_params in specs:
        print(f"\n==================== {title} ====================", flush=True)
        bench_rows = []
        expected_checksum = None

        for t in targets.get(bid, []):
            name = t["name"]
            is_jit = t["category"] in ("jvm", "dotnet") and "Native" not in name and "NativeAOT" not in name
            is_js = name == "Node V8 (JS)"
            is_keel_wasm = name == "Keel WASM (V8)"
            warmup = 3 if (is_jit or is_js) else (0 if is_keel_wasm else 1)
            runs = 5 if (is_jit or is_js) else (1 if is_keel_wasm else 3)

            # Warm / steady-state run (UNPROFILED for apples-to-apples timing!)
            warm_argv = [str(warmup), str(runs)] + (wasm_params if is_keel_wasm else params)
            env = dict(t["env"])
            if t["is_wasm"]:
                env["KEEL_WASM_ARGS_JSON"] = json.dumps(warm_argv)
                cmd_warm = t["cmd"]
            else:
                cmd_warm = t["cmd"] + warm_argv

            rw = run_measured(cmd_warm, env=env, timeout=90 if not is_keel_wasm else 45)
            row = {
                "name": name,
                "category": t["category"],
                "bin_kb": (pathlib.Path(t["bin_path"]).stat().st_size / 1024.0) if (t["bin_path"] and pathlib.Path(t["bin_path"]).is_file()) else 0.0,
            }
            if rw.get("timeout"):
                row["status"] = "TIMEOUT"
                row["warm_median_ms"] = None
                print(f"  {name:24s}: TIMEOUT (>45s)", flush=True)
                bench_rows.append(row)
                continue
            if rw["rc"] != 0:
                row["status"] = f"ERR({rw['rc']})"
                row["stderr"] = rw["stderr"][:300]
                print(f"  {name:24s}: FAILED rc={rw['rc']} {rw['stderr'][:200]}", flush=True)
                bench_rows.append(row)
                continue

            run_ms_list, cksum = parse_output(rw["stdout"], is_wasm_host=t["is_wasm"])
            if expected_checksum is None and cksum:
                expected_checksum = cksum
            parity_ok = (cksum == expected_checksum)

            # Cold single-run measurement (wall, CPU, peak RAM)
            cold_argv = ["0", "1"] + (wasm_params if is_keel_wasm else params)
            env_cold = dict(t["env"])
            if t["is_wasm"]:
                env_cold["KEEL_WASM_ARGS_JSON"] = json.dumps(cold_argv)
                cmd_cold = t["cmd"]
            else:
                cmd_cold = t["cmd"] + cold_argv
            rcold = run_measured(cmd_cold, env=env_cold, timeout=45)

            gc_prof = None
            if name == "Keel Native":
                prof_file = str(BUILD / f"prof_{bid}.json")
                env_prof = dict(t["env"])
                env_prof["KEEL_RT_PROFILE"] = prof_file
                env_prof["KEEL_RT_PROFILE_FORMAT"] = "summary"
                run_measured(t["cmd"] + ["0", "1"] + params, env=env_prof, timeout=60)
                if pathlib.Path(prof_file).is_file():
                    try:
                        gc_prof = json.loads(pathlib.Path(prof_file).read_text(encoding="utf-8"))
                    except Exception:
                        pass

            warm_med = statistics.median(run_ms_list) if run_ms_list else None
            row.update({
                "status": "OK" if parity_ok else f"CHECKSUM_MISMATCH({cksum} != {expected_checksum})",
                "checksum": cksum,
                "parity_ok": parity_ok,
                "warm_runs_ms": run_ms_list,
                "warm_median_ms": warm_med,
                "cold_wall_ms": rcold["wall_ms"] if not rcold.get("timeout") else None,
                "cold_cpu_ms": rcold.get("cpu_ms"),
                "cold_cpu_pct": rcold.get("cpu_pct"),
                "warm_cpu_ms": rw.get("cpu_ms"),
                "warm_cpu_pct": rw.get("cpu_pct"),
                "peak_rss_mb": max(rw.get("peak_rss_mb", 0.0), rcold.get("peak_rss_mb", 0.0)),
                "peak_commit_mb": max(rw.get("peak_commit_mb", 0.0), rcold.get("peak_commit_mb", 0.0)),
                "gc_profile": gc_prof,
            })
            bench_rows.append(row)
            print(
                f"  {name:24s}: warm={warm_med:8.2f}ms | cold={row['cold_wall_ms']:8.2f}ms | "
                f"cpu={row['warm_cpu_ms']:8.1f}ms ({row['warm_cpu_pct']:5.0f}%) | "
                f"ram={row['peak_rss_mb']:6.1f}MB | bin={row['bin_kb']:7.1f}KB | cksum={cksum} ({'OK' if parity_ok else 'MISMATCH!'})",
                flush=True
            )
        report["benchmarks"][bid] = {"title": title, "expected_checksum": expected_checksum, "rows": bench_rows}

    out_json = RESULTS / f"{os_tag}_{args.scale}.json"
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved JSON report -> {out_json}", flush=True)


if __name__ == "__main__":
    main()
