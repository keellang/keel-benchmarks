#!/usr/bin/env python3
"""Cross-platform Keel vs Multi-Language Benchmark & Corner-Case Runner.
Measures warm median ms, cold wall ms, user+sys CPU ms, CPU %, peak RAM (MB),
binary size, and Keel GC profile stats across Windows, Linux, and macOS.
"""
import argparse
import ctypes
import datetime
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
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=e, cwd=cwd)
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
        r = subprocess.run([clang, "-O2", str(src), "-o", str(helper)], capture_output=True, timeout=60)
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
                    raw = pathlib.Path(rss_file).read_text(encoding="utf-8").strip().splitlines()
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
        "ilasm": find_tool([
            "ilasm",
            os.path.join(os.environ.get("WINDIR", r"C:\Windows"), r"Microsoft.NET\Framework64\v4.0.30319\ilasm.exe") if IS_WIN else "",
        ]),
        "csc": find_tool([
            "csc",
            os.path.join(os.environ.get("WINDIR", r"C:\Windows"), r"Microsoft.NET\Framework64\v4.0.30319\csc.exe") if IS_WIN else "",
        ]),
        "jvm_runtime_dir": str(keel_repo / "runtime/jvm") if (keel_repo / "runtime/jvm/KeelRt.class").is_file() else None,
        "clr_runtime_dir": str(keel_repo / "runtime/clr") if (keel_repo / "runtime/clr/KeelClrRt.cs").is_file() else None,
        "opam": find_tool(["opam"]),
        "ocamlopt": find_tool(["ocamlopt", "/opt/homebrew/bin/ocamlopt" if IS_MAC else ""]),
        "ghc": find_tool([
            f"{home}/scoop/apps/haskell/current/bin/ghc.exe" if IS_WIN else "",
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
    phases = {}
    checksum = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("RUN_MS="):
            runs.append(float(line.split("=", 1)[1]))
        elif line.startswith("PHASE_MS=") and "=" in line[9:]:
            pname, pval = line[9:].split("=", 1)
            phases.setdefault(pname.strip(), []).append(float(pval))
        elif line.startswith("CHECKSUM="):
            checksum = line.split("=", 1)[1].strip()
    return runs, checksum, phases


def _win_power_plan():
    if not IS_WIN:
        return None
    return _cmd_first_line(["powercfg", "/getactivescheme"], timeout=5)


def _compute_stats(vals):
    if not vals:
        return {"cv_pct": 0.0, "iqr_ms": 0.0, "mad_ms": 0.0, "non_stationary": False, "non_stationary_reason": None}
    med = statistics.median(vals)
    mean = statistics.mean(vals)
    cv = (statistics.stdev(vals) / mean * 100.0) if (len(vals) >= 2 and mean > 0) else 0.0
    svals = sorted(vals)
    n = len(svals)
    if n >= 4:
        q1 = statistics.median(svals[: n // 2])
        q3 = statistics.median(svals[(n + 1) // 2 :])
        iqr = q3 - q1
    else:
        iqr = svals[-1] - svals[0]
    mad = statistics.median([abs(x - med) for x in vals])
    ns_reasons = []
    if len(vals) >= 4:
        mid = len(vals) // 2
        h1 = statistics.mean(vals[:mid])
        h2 = statistics.mean(vals[mid:])
        if h1 > 0 and h2 > 0:
            ratio = h1 / h2
            if ratio > 1.20 or ratio < (1.0 / 1.20):
                ns_reasons.append(f"half_drift={ratio:.2f}x")
    if len(vals) >= 2 and cv >= 20.0:
        ns_reasons.append(f"cv={cv:.1f}%")
    return {
        "cv_pct": round(cv, 3),
        "iqr_ms": round(iqr, 6),
        "mad_ms": round(mad, 6),
        "non_stationary": bool(ns_reasons),
        "non_stationary_reason": ",".join(ns_reasons) if ns_reasons else None,
    }


def _cmd_first_line(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        out = (r.stdout or r.stderr or "").strip().splitlines()
        return out[0].strip() if out else None
    except Exception:
        return None


def _cpu_name():
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                val, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                if val:
                    return str(val).strip()
        except Exception:
            pass
    elif IS_MAC:
        s = _cmd_first_line(["sysctl", "-n", "machdep.cpu.brand_string"])
        if s:
            return s
    else:
        p = pathlib.Path("/proc/cpuinfo")
        if p.is_file():
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    return platform.processor() or platform.machine()


def collect_metadata(tools, keel_repo_arg):
    keel_repo = pathlib.Path(keel_repo_arg)
    git_commit = _cmd_first_line(["git", "-C", str(keel_repo), "rev-parse", "HEAD"])
    git_short = _cmd_first_line(["git", "-C", str(keel_repo), "rev-parse", "--short", "HEAD"])
    git_dirty = False
    try:
        st = subprocess.run(["git", "-C", str(keel_repo), "status", "--porcelain"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        git_dirty = bool(st.stdout.strip())
    except Exception:
        pass
    tool_versions = {}
    ver_cmds = {
        "keel": [tools["keel"], "--version"] if tools.get("keel") else None,
        "clang": [tools["clang"], "--version"] if tools.get("clang") else None,
        "rustc": [tools["rustc"], "--version"] if tools.get("rustc") else None,
        "go": [tools["go"], "version"] if tools.get("go") else None,
        "node": [tools["node"], "--version"] if tools.get("node") else None,
        "wasmtime": [tools["wasmtime"], "--version"] if tools.get("wasmtime") else None,
        "java25": [tools["java25"], "-version"] if tools.get("java25") else None,
        "javac25": [tools["javac25"], "-version"] if tools.get("javac25") else None,
        "dotnet": [tools["dotnet"], "--version"] if tools.get("dotnet") else None,
        "graal_java": [tools["graal_java"], "-version"] if tools.get("graal_java") else None,
        "native_image": [tools["native_image"], "--version"] if tools.get("native_image") else None,
        "ocaml": ([tools["ocamlopt"], "-version"] if tools.get("ocamlopt") else ([tools["opam"], "exec", "--", "ocamlopt", "-version"] if tools.get("opam") else None)),
        "ghc": [tools["ghc"], "--version"] if tools.get("ghc") else None,
    }
    for k, cmd in ver_cmds.items():
        if cmd:
            v = _cmd_first_line(cmd)
            if v:
                tool_versions[k] = v
    return {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "keel_repo": str(keel_repo.resolve()),
        "keel_commit": git_commit,
        "keel_short_sha": git_short,
        "keel_dirty": git_dirty,
        "os_version": platform.platform(),
        "cpu": _cpu_name(),
        "cpu_count": os.cpu_count(),
        "power_plan": _win_power_plan(),
        "tool_versions": tool_versions,
        "keel_flags": {
            "Keel Native": "build --release --opt --no-cache -p <proj> -o <exe>",
            "Keel WASM (V8)": "--project <proj> --opt --emit-wasm <wasm>",
            "Keel JVM": "--project <proj> --opt --emit-jvm <jar> (run: java25 -jar <jar>, default JVM flags / no -Xmx)",
            "Keel CLR": "--project <proj> --opt --emit-clr <dll> (run: dotnet <dll>; DOTNET_gcServer=1 aligned with .NET 11 on 08-11,14,16)",
        },
        "warmup_model": "in_process (discarded warmup iterations execute inside the same process before measured iterations)",
    }


def _keel_base_env(keel_repo_arg):
    e = os.environ.copy()
    repo_root = pathlib.Path(keel_repo_arg).resolve()
    rt_nat = repo_root / "runtime/native"
    std_dir = repo_root / "std"
    if rt_nat.is_dir():
        e["KEEL_RUNTIME_DIR"] = str(rt_nat)
    if std_dir.is_dir():
        e["KEEL_STD_DIR"] = str(std_dir)
    return e


def _clr_build_env(tools, keel_repo_arg):
    e = _keel_base_env(keel_repo_arg)
    if tools.get("dotnet"):
        e["KEEL_DOTNET"] = tools["dotnet"]
    if tools.get("clr_runtime_dir"):
        e["KEEL_CLR_RUNTIME_DIR"] = tools["clr_runtime_dir"]
    if tools.get("ilasm"):
        e["KEEL_ILASM"] = tools["ilasm"]
    if tools.get("csc"):
        e["KEEL_CSC"] = tools["csc"]
    return e


def _jvm_build_env(tools, keel_repo_arg):
    e = _keel_base_env(keel_repo_arg)
    if tools.get("jvm_runtime_dir"):
        e["KEEL_JVM_RUNTIME_DIR"] = tools["jvm_runtime_dir"]
    return e


def build_all(tools, keel_repo_arg, skip_native_image=False, keel_only=False, only_ids=None, backends=None):
    BUILD.mkdir(parents=True, exist_ok=True)
    exe_ext = ".exe" if IS_WIN else ""
    targets = {}  # bench_id -> list of target descriptors
    build_errors = {}  # bench_id -> list of failed build rows

    def want_bid(bid):
        return only_ids is None or bid in only_ids

    def want_backend(tag):
        return backends is None or tag in backends

    def add(bid, name, cmd, cold_args_fn, warm_args_fn, bin_path=None, env=None, is_wasm=False, category="native", extra_bin_paths=None, build_time_ms=None):
        targets.setdefault(bid, []).append({
            "name": name, "cmd": cmd, "cold_args_fn": cold_args_fn, "warm_args_fn": warm_args_fn,
            "bin_path": bin_path, "extra_bin_paths": extra_bin_paths or [],
            "env": env or {}, "is_wasm": is_wasm, "category": category,
            "build_time_ms": build_time_ms,
        })

    def add_build_err(bid, name, category, detail):
        build_errors.setdefault(bid, []).append({
            "name": name,
            "category": category,
            "status": "BUILD_ERR",
            "warm_median_ms": None,
            "stderr": (detail or "")[:500],
        })

    gc_server_bids = {"08", "09", "10", "11", "14", "16"}

    # --- 1. Keel Native (--release --opt), WASM (V8), JVM (HotSpot 25), CLR (.NET 11) ---
    keel_benches = [
        ("01", "01_scalar_hash"),
        ("02", "02_gc_trees_barriers"),
        ("03", "03_json_ast_utf8"),
        ("04", "04_async_concurrency"),
        ("05", "05_nbody_f64"),
        ("06", "06_fannkuch_redux"),
        ("07", "07_ds_dijkstra_sort"),
        ("08", "08_cpu_parallel_simd"),
        ("09", "09_concurrent_heavy"),
        ("10", "10_io_bound_net_fs"),
        ("11", "11_async_heavy"),
        ("12", "12_gc_lifecycle"),
        ("13", "13_table_churn"),
        ("14", "14_async_pipeline"),
        ("15", "15_loop_matrix"),
        ("16", "16_parallel_skew"),
        ("17", "17_dispatch_cleanup"),
        ("18", "18_http_utf8_stream"),
    ]
    std_benches = [
        ("01", "01_scalar_hash"),
        ("02", "02_gc_trees_barriers"),
        ("03", "03_json_ast_utf8"),
        ("04", "04_async_concurrency"),
        ("05", "05_nbody_f64"),
        ("06", "06_fannkuch_redux"),
        ("07", "07_ds_dijkstra_sort"),
        ("08", "08_cpu_parallel_simd"),
        ("09", "09_concurrent_heavy"),
        ("10", "10_io_bound_net_fs"),
        ("11", "11_async_heavy"),
        ("12", "12_gc_lifecycle"),
        ("13", "13_table_churn"),
        ("14", "14_async_pipeline"),
        ("15", "15_loop_matrix"),
        ("16", "16_parallel_skew"),
        ("17", "17_dispatch_cleanup"),
    ]
    c_benches = list(std_benches)
    if tools["keel"]:
        nat_env = _keel_base_env(keel_repo_arg)
        jvm_env = _jvm_build_env(tools, keel_repo_arg)
        clr_env = _clr_build_env(tools, keel_repo_arg)
        for bid, bname in keel_benches:
            if not want_bid(bid):
                continue
            proj = str(ROOT / "keel" / bname)
            if not pathlib.Path(proj).is_dir():
                continue
            out_dir = BUILD / "keel" / bname
            out_dir.mkdir(parents=True, exist_ok=True)
            exe = str(out_dir / f"{bname}_opt{exe_ext}")
            wasm = str(out_dir / f"{bname}.wasm")
            jar = str(out_dir / f"{bname}.jar")
            clr_dir = out_dir / "clr"
            clr_dir.mkdir(parents=True, exist_ok=True)
            clr_dll = str(clr_dir / f"{bname}.dll")
            clr_rt_dll = str(clr_dir / "KeelClrRt.dll")

            if want_backend("keel-native"):
                print(f"[build] Keel Native {bname} (--release --opt --no-cache)...", flush=True)
                try:
                    tb0 = time.perf_counter()
                    r = subprocess.run([tools["keel"], "build", "--release", "--opt", "--no-cache", "-p", proj, "-o", exe], env=nat_env, cwd=str(out_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                    bms = (time.perf_counter() - tb0) * 1000.0
                    if r.returncode == 0 and pathlib.Path(exe).is_file():
                        add(bid, "Keel Native", [exe], lambda a: a, lambda a: a, bin_path=exe, category="keel", build_time_ms=round(bms, 2))
                    else:
                        msg = (r.stderr or r.stdout or f"exit {r.returncode}").strip()
                        print(f"  WARN Keel native {bname} build failed: {msg[:300]}", flush=True)
                        add_build_err(bid, "Keel Native", "keel", msg)
                except subprocess.TimeoutExpired:
                    print(f"  WARN Keel native {bname} build timed out", flush=True)
                    add_build_err(bid, "Keel Native", "keel", "build timeout (>180s)")

            # All 4 Keel targets run across 01..18.
            if want_backend("keel-wasm") and tools["node"] and tools["wasm_host"]:
                print(f"[build] Keel WASM {bname} (--opt --emit-wasm)...", flush=True)
                try:
                    tb0 = time.perf_counter()
                    rw = subprocess.run([tools["keel"], "--project", proj, "--opt", "--emit-wasm", wasm], env=nat_env, cwd=str(out_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                    bms = (time.perf_counter() - tb0) * 1000.0
                    if rw.returncode == 0 and pathlib.Path(wasm).is_file():
                        add(bid, "Keel WASM (V8)", [tools["node"], tools["wasm_host"], wasm],
                            lambda a: [], lambda a: [], bin_path=wasm, is_wasm=True, category="wasm", build_time_ms=round(bms, 2))
                    else:
                        msg = (rw.stderr or rw.stdout or f"exit {rw.returncode}").strip()
                        print(f"  WARN Keel WASM {bname} build failed: {msg[:300]}", flush=True)
                        add_build_err(bid, "Keel WASM (V8)", "wasm", msg)
                except subprocess.TimeoutExpired:
                    print(f"  WARN Keel WASM {bname} build timed out", flush=True)
                    add_build_err(bid, "Keel WASM (V8)", "wasm", "build timeout (>180s)")

            if want_backend("keel-jvm") and tools["java25"] and tools["jvm_runtime_dir"]:
                print(f"[build] Keel JVM {bname} (--opt --emit-jvm)...", flush=True)
                try:
                    tb0 = time.perf_counter()
                    rj = subprocess.run([tools["keel"], "--project", proj, "--opt", "--emit-jvm", jar], env=jvm_env, cwd=str(out_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                    bms = (time.perf_counter() - tb0) * 1000.0
                    if rj.returncode == 0 and pathlib.Path(jar).is_file():
                        add(bid, "Keel JVM", [tools["java25"], "-jar", jar],
                            lambda a: a, lambda a: a, bin_path=jar, category="jvm", build_time_ms=round(bms, 2))
                    else:
                        msg = (rj.stderr or rj.stdout or f"exit {rj.returncode}").strip()
                        print(f"  WARN Keel JVM {bname} build failed: {msg[:300]}", flush=True)
                        add_build_err(bid, "Keel JVM", "jvm", msg)
                except subprocess.TimeoutExpired:
                    print(f"  WARN Keel JVM {bname} build timed out", flush=True)
                    add_build_err(bid, "Keel JVM", "jvm", "build timeout (>180s)")

            if want_backend("keel-clr") and tools["dotnet"] and tools["clr_runtime_dir"]:
                print(f"[build] Keel CLR {bname} (--opt --emit-clr)...", flush=True)
                try:
                    tb0 = time.perf_counter()
                    rc = subprocess.run([tools["keel"], "--project", proj, "--opt", "--emit-clr", clr_dll], env=clr_env, cwd=str(out_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                    bms = (time.perf_counter() - tb0) * 1000.0
                    if rc.returncode == 0 and pathlib.Path(clr_dll).is_file():
                        clr_run_env = {"DOTNET_gcServer": "1"} if bid in gc_server_bids else {}
                        add(bid, "Keel CLR", [tools["dotnet"], clr_dll],
                            lambda a: a, lambda a: a, bin_path=clr_dll, env=clr_run_env,
                            extra_bin_paths=[clr_rt_dll] if pathlib.Path(clr_rt_dll).is_file() else [],
                            category="dotnet", build_time_ms=round(bms, 2))
                    else:
                        msg = (rc.stderr or rc.stdout or f"exit {rc.returncode}").strip()
                        print(f"  WARN Keel CLR {bname} build failed: {msg[:300]}", flush=True)
                        add_build_err(bid, "Keel CLR", "dotnet", msg)
                except subprocess.TimeoutExpired:
                    print(f"  WARN Keel CLR {bname} build timed out", flush=True)
                    add_build_err(bid, "Keel CLR", "dotnet", "build timeout (>180s)")

    if keel_only:
        return targets, build_errors

    # --- 2. C (Clang -O3, plus dual Per-Node Heap & Arena rows on 02) ---
    if tools["clang"] and want_backend("c"):
        c_dir = BUILD / "c"
        c_dir.mkdir(parents=True, exist_ok=True)
        for bid, bname in c_benches:
            if not want_bid(bid):
                continue
            src = str(ROOT / "c" / f"{bname}.c")
            if not pathlib.Path(src).is_file():
                continue
            c_variants = [("C (Clang -O3)", "", [])]
            if bid == "02":
                c_variants.append(("C (Clang -O3, Arena)", "_arena", ["-DUSE_ARENA=1"]))
            for disp_name, suf, extra_flags in c_variants:
                exe = str(c_dir / f"{bname}{suf}{exe_ext}")
                print(f"[build] {disp_name} {bname}...", flush=True)
                c_cmd = [tools["clang"], "-O3", "-ffp-contract=off"] + extra_flags + [src, "-o", exe]
                if bid in ("04", "08", "09", "10", "11", "14", "16"):
                    c_cmd += ["-lws2_32"] if (IS_WIN and bid in ("10", "11")) else ([] if IS_WIN else ["-pthread"])
                tb0 = time.perf_counter()
                r = subprocess.run(c_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                bms = (time.perf_counter() - tb0) * 1000.0
                if r.returncode == 0:
                    add(bid, disp_name, [exe], lambda a: a, lambda a: a, bin_path=exe, category="native", build_time_ms=round(bms, 2))
                else:
                    print(f"  WARN {disp_name} {bname} failed: {r.stderr[:300]}", flush=True)
                    add_build_err(bid, disp_name, "native", r.stderr)

    # --- 3. Rust (-O3 -C codegen-units=1 -C lto + wasm32-wasip1 on Wasmtime, dual Heap & Arena on 02) ---
    if tools["rustc"] and want_backend("rust"):
        rs_dir = BUILD / "rust"
        rs_dir.mkdir(parents=True, exist_ok=True)
        for bid, bname in std_benches:
            if not want_bid(bid):
                continue
            src = str(ROOT / "rust" / f"{bname}.rs")
            if not pathlib.Path(src).is_file():
                continue
            rs_variants = [("Rust (-O3)", "Rust WASM (Wasmtime)", "", [])]
            if bid == "02":
                rs_variants.append(("Rust (-O3, Arena)", "Rust WASM (Wasmtime, Arena)", "_arena", ["--cfg", "arena"]))
            for nat_name, wasm_name, suf, extra_flags in rs_variants:
                exe = str(rs_dir / f"{bname}{suf}{exe_ext}")
                print(f"[build] {nat_name} {bname}...", flush=True)
                tb0 = time.perf_counter()
                r = subprocess.run(
                    [tools["rustc"], "--edition", "2021", "-C", "opt-level=3", "-C", "codegen-units=1", "-C", "lto=thin", "-C", "panic=abort"]
                    + extra_flags + [src, "-o", exe],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                )
                bms = (time.perf_counter() - tb0) * 1000.0
                if r.returncode == 0:
                    add(bid, nat_name, [exe], lambda a: a, lambda a: a, bin_path=exe, category="native", build_time_ms=round(bms, 2))
                else:
                    print(f"  WARN {nat_name} {bname} failed: {r.stderr[:300]}", flush=True)
                    add_build_err(bid, nat_name, "native", r.stderr)
                if bid in ("01", "02", "03", "05", "06", "07") and tools["wasmtime"]:
                    wasm = str(rs_dir / f"{bname}{suf}.wasm")
                    rw = subprocess.run(
                        [tools["rustc"], "--edition", "2021", "--target", "wasm32-wasip1", "-C", "opt-level=3", "-C", "codegen-units=1", "-C", "lto=fat", "-C", "panic=abort"]
                        + extra_flags + [src, "-o", wasm],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                    )
                    if rw.returncode == 0:
                        add(bid, wasm_name, [tools["wasmtime"], wasm], lambda a: a, lambda a: a, bin_path=wasm, category="wasm")
                    else:
                        print(f"  WARN {wasm_name} {bname} failed: {rw.stderr[:300]}", flush=True)
                        add_build_err(bid, wasm_name, "wasm", rw.stderr)

    # --- 4. Go ---
    if tools["go"] and want_backend("go"):
        go_dir = BUILD / "go"
        go_dir.mkdir(parents=True, exist_ok=True)
        for bid, bname in std_benches:
            if not want_bid(bid):
                continue
            src = str(ROOT / "go" / bname / "main.go")
            if not pathlib.Path(src).is_file():
                continue
            exe = str(go_dir / f"{bname}{exe_ext}")
            print(f"[build] Go {bname}...", flush=True)
            tb0 = time.perf_counter()
            r = subprocess.run([tools["go"], "build", "-trimpath", "-o", exe, src], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
            bms = (time.perf_counter() - tb0) * 1000.0
            if r.returncode == 0:
                add(bid, "Go", [exe], lambda a: a, lambda a: a, bin_path=exe, category="native", build_time_ms=round(bms, 2))
            else:
                print(f"  WARN Go {bname} failed: {r.stderr[:300]}", flush=True)
                add_build_err(bid, "Go", "native", r.stderr)

    # --- 5. Java 25 LTS & GraalVM 25 (JIT + Native Image) ---
    java_classes = [
        ("01", "Bench01ScalarHash"),
        ("02", "Bench02GcTrees"),
        ("03", "Bench03JsonAst"),
        ("04", "Bench04Async"),
        ("05", "Bench05NBody"),
        ("06", "Bench06Fannkuch"),
        ("07", "Bench07DsDijkstra"),
        ("08", "Bench08CpuParallelSimd"),
        ("09", "Bench09ConcurrentHeavy"),
        ("10", "Bench10IoBoundNetFs"),
        ("11", "Bench11AsyncHeavy"),
        ("12", "Bench12GcLifecycle"),
        ("13", "Bench13TableChurn"),
        ("14", "Bench14AsyncPipeline"),
        ("15", "Bench15LoopMatrix"),
        ("16", "Bench16ParallelSkew"),
        ("17", "Bench17DispatchCleanup"),
    ]
    java_classes = [(bid, cls) for bid, cls in java_classes if (ROOT / "java" / f"{cls}.java").is_file()]
    if tools["javac25"] and tools["java25"] and want_backend("java"):
        j_dir = BUILD / "java"
        j_dir.mkdir(parents=True, exist_ok=True)
        srcs = [str(ROOT / "java" / f"{cls}.java") for _, cls in java_classes]
        print("[build] Java 25 classes (--release 25 --add-modules jdk.incubator.vector)...", flush=True)
        tb0 = time.perf_counter()
        r = subprocess.run([tools["javac25"], "--release", "25", "--add-modules", "jdk.incubator.vector", "-d", str(j_dir)] + srcs, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        j_bms = (time.perf_counter() - tb0) * 1000.0
        if r.returncode == 0:
            for bid, cls in java_classes:
                if not want_bid(bid):
                    continue
                jvm_mod_args = ["--add-modules", "jdk.incubator.vector"] if bid in ("08", "15") else []
                add(bid, "Java 25 (HotSpot JIT)", [tools["java25"]] + jvm_mod_args + ["-cp", str(j_dir), cls],
                    lambda a: a, lambda a: a, bin_path=str(j_dir / f"{cls}.class"), category="jvm", build_time_ms=round(j_bms, 2))
                if tools["graal_java"]:
                    add(bid, "GraalVM 25 (JIT)", [tools["graal_java"]] + jvm_mod_args + ["-cp", str(j_dir), cls],
                        lambda a: a, lambda a: a, bin_path=str(j_dir / f"{cls}.class"), category="jvm")
                if tools["native_image"] and not skip_native_image:
                    ni_dir = BUILD / "graal_ni"
                    ni_dir.mkdir(parents=True, exist_ok=True)
                    out_bin = str(ni_dir / f"{cls}{exe_ext}")
                    print(f"[build] GraalVM 25 Native Image {cls}...", flush=True)
                    ni_extra = ["--add-modules=jdk.incubator.vector"] if bid in ("08", "15") else []
                    ni_cmd = [tools["native_image"], "--no-fallback", "-O2"] + ni_extra + ["-cp", str(j_dir), cls, "-o", str(ni_dir / cls)]
                    if IS_WIN:
                        vcvars = find_vcvars64()
                        if vcvars:
                            extra_s = " ".join(ni_extra)
                            rni = subprocess.run(f'cmd /c ""{vcvars}" >nul && "{tools["native_image"]}" --no-fallback -O2 {extra_s} -cp "{j_dir}" {cls} -o "{ni_dir / cls}""', shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
                        else:
                            rni = subprocess.run(ni_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
                    else:
                        rni = subprocess.run(ni_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
                    if rni.returncode == 0 and pathlib.Path(out_bin).is_file():
                        add(bid, "GraalVM 25 Native", [out_bin], lambda a: a, lambda a: a, bin_path=out_bin, category="jvm")
                    else:
                        print(f"  WARN GraalVM Native Image {cls} failed: {(rni.stderr or rni.stdout)[-400:]}", flush=True)
                        add_build_err(bid, "GraalVM 25 Native", "jvm", rni.stderr or rni.stdout)
        else:
            print(f"  WARN javac25 failed: {r.stderr[:400]}", flush=True)
            for bid, _ in java_classes:
                if want_bid(bid):
                    add_build_err(bid, "Java 25 (HotSpot JIT)", "jvm", r.stderr)

    # --- 6. C# (.NET 11 JIT + NativeAOT) ---
    if tools["dotnet"] and want_backend("dotnet"):
        cs_proj = str(ROOT / "csharp/KeelBench.csproj")
        jit_dir = BUILD / "dotnet_jit"
        aot_dir = BUILD / "dotnet_aot"
        print("[build] .NET 11 JIT (Release)...", flush=True)
        r1 = subprocess.run([tools["dotnet"], "build", cs_proj, "-c", "Release", "-o", str(jit_dir), "--nologo"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        jit_dll = str(jit_dir / "KeelBench.dll")
        if r1.returncode == 0 and pathlib.Path(jit_dll).is_file():
            for bid, _ in std_benches:
                if want_bid(bid):
                    dn_env = {"DOTNET_gcServer": "1"} if bid in gc_server_bids else {}
                    add(bid, ".NET 11 (JIT)", [tools["dotnet"], jit_dll, bid], lambda a: a, lambda a: a, bin_path=jit_dll, env=dn_env, category="dotnet")
        else:
            print(f"  WARN .NET JIT build failed: {(r1.stderr or r1.stdout)[-400:]}", flush=True)
            for bid, _ in std_benches:
                if want_bid(bid):
                    add_build_err(bid, ".NET 11 (JIT)", "dotnet", r1.stderr or r1.stdout)

        print("[build] .NET 11 NativeAOT...", flush=True)
        aot_args = [
            tools["dotnet"], "publish", cs_proj, "-c", "Release",
            "-p:PublishAot=true", "-p:IlcOptimizationPreference=Speed",
            "-p:InvariantGlobalization=true", "-p:StripSymbols=true",
            "-o", str(aot_dir), "--nologo",
        ]
        r2 = subprocess.run(aot_args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        if r2.returncode != 0 and IS_WIN:
            vcvars = find_vcvars64()
            if vcvars:
                r2 = subprocess.run(
                    f'cmd /c ""{vcvars}" >nul && "{tools["dotnet"]}" publish "{cs_proj}" -c Release -p:PublishAot=true -p:IlcOptimizationPreference=Speed -p:InvariantGlobalization=true -p:StripSymbols=true -o "{aot_dir}" --nologo"',
                    shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                )
        aot_exe = str(aot_dir / f"KeelBench{exe_ext}")
        if r2.returncode == 0 and pathlib.Path(aot_exe).is_file():
            for bid, _ in std_benches:
                if want_bid(bid):
                    dn_env = {"DOTNET_gcServer": "1"} if bid in gc_server_bids else {}
                    add(bid, ".NET 11 (NativeAOT)", [aot_exe, bid], lambda a: a, lambda a: a, bin_path=aot_exe, env=dn_env, category="dotnet")
        else:
            print(f"  WARN .NET NativeAOT publish failed: {(r2.stderr or r2.stdout)[-400:]}", flush=True)

    # --- 7. OCaml 5.5 (ocamlopt -O3 Flambda probe + C monotonic/SIMD stub) ---
    if (tools["opam"] or tools["ocamlopt"]) and want_backend("ocaml"):
        ml_dir = BUILD / "ocaml"
        ml_dir.mkdir(parents=True, exist_ok=True)
        ml_exe = str(ml_dir / f"bench{exe_ext}")
        shutil.copy2(ROOT / "ocaml/bench.ml", ml_dir / "bench.ml")
        oc_prefix = [tools["ocamlopt"]] if tools["ocamlopt"] else [tools["opam"], "exec", "--", "ocamlopt"]
        probe_ml = ml_dir / "_probe_flambda.ml"
        probe_ml.write_text("let x = 1\n", encoding="utf-8")
        rp = subprocess.run(oc_prefix + ["-O3", "-c", "_probe_flambda.ml"], cwd=str(ml_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        oc_opt = ["-O3"] if rp.returncode == 0 else []
        print(f"[build] OCaml 5.5 (ocamlopt {' '.join(oc_opt) or 'default'})...", flush=True)
        ext_objs = []
        ext_c = ROOT / "ocaml/ocaml_ext.c"
        c_ok = True
        if ext_c.is_file():
            shutil.copy2(ext_c, ml_dir / "ocaml_ext.c")
            for stale in ("ocaml_ext.o", "ocaml_ext.obj"):
                if (ml_dir / stale).is_file():
                    (ml_dir / stale).unlink()
            rc_c = subprocess.run(oc_prefix + ["-c", "-ccopt", "-O3", "-ccopt", "-ffp-contract=off", "ocaml_ext.c"], cwd=str(ml_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            if rc_c.returncode != 0:
                c_ok = False
                r = rc_c
            else:
                ext_objs = ["ocaml_ext.o" if (ml_dir / "ocaml_ext.o").is_file() else "ocaml_ext.obj"]
        if c_ok:
            cmd = oc_prefix + oc_opt + ["-I", "+unix", "-I", "+threads", "unix.cmxa", "threads.cmxa"] + ext_objs + ["bench.ml", "-o", ml_exe]
            r = subprocess.run(cmd, cwd=str(ml_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        if r.returncode == 0 and pathlib.Path(ml_exe).is_file():
            for bid, _ in std_benches:
                if int(bid) <= 11 and want_bid(bid):
                    add(bid, "OCaml 5.5", [ml_exe, bid], lambda a: a, lambda a: a, bin_path=ml_exe, category="native")
        else:
            print(f"  WARN OCaml build failed: {(r.stderr or r.stdout)[:400]}", flush=True)
            for bid, _ in std_benches:
                if int(bid) <= 11 and want_bid(bid):
                    add_build_err(bid, "OCaml 5.5", "native", r.stderr or r.stdout)

    # --- 8. Haskell (GHC -O2 -optc-O3 -threaded + per-workload RTS) ---
    if tools["ghc"] and want_backend("haskell"):
        hs_dir = BUILD / "haskell"
        hs_dir.mkdir(parents=True, exist_ok=True)
        hs_exe = str(hs_dir / f"bench{exe_ext}")
        hs_src = str(ROOT / "haskell/Bench.hs")
        hs_net = str(ROOT / "haskell/hs_net.c")
        print("[build] Haskell (GHC -O2 -optc-O3 -optc-ffp-contract=off -threaded -rtsopts)...", flush=True)
        ghc_cmd = [tools["ghc"], "-O2", "-optc-O3", "-optc-ffp-contract=off", "-threaded", "-rtsopts", "-outputdir", str(hs_dir), hs_src]
        if pathlib.Path(hs_net).is_file():
            ghc_cmd.append(hs_net)
            if IS_WIN:
                ghc_cmd.append("-lws2_32")
        ghc_cmd += ["-o", hs_exe]
        r = subprocess.run(ghc_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        if r.returncode == 0 and pathlib.Path(hs_exe).is_file():
            for bid, _ in std_benches:
                if int(bid) <= 11 and want_bid(bid):
                    if bid == "02":
                        hs_env = {"GHCRTS": "-N1 -A64m"}
                    elif bid in ("01", "03", "05", "06", "07"):
                        hs_env = {"GHCRTS": "-N1 -A32m"}
                    else:
                        hs_env = {"GHCRTS": "-N -A32m"}
                    add(bid, "Haskell (GHC -O2)", [hs_exe, bid], lambda a: a, lambda a: a, bin_path=hs_exe, env=hs_env, category="native")
        else:
            print(f"  WARN Haskell build failed: {(r.stderr or r.stdout)[-400:]}", flush=True)
            for bid, _ in std_benches:
                if int(bid) <= 11 and want_bid(bid):
                    add_build_err(bid, "Haskell (GHC -O2)", "native", r.stderr or r.stdout)

    # --- 9. Node V8 JS ---
    if tools["node"] and want_backend("js"):
        js_src = str(ROOT / "js/bench.mjs")
        js_text = pathlib.Path(js_src).read_text(encoding="utf-8", errors="ignore")
        for bid in ("01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13", "14", "15", "16", "17"):
            if want_bid(bid) and (int(bid) <= 11 or f'bench === "{bid}"' in js_text):
                add(bid, "Node V8 (JS)", [tools["node"], js_src, bid], lambda a: a, lambda a: a, bin_path=js_src, category="wasm")

    return targets, build_errors


def find_vcvars64():
    for base in [
        r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat",
    ]:
        if pathlib.Path(base).is_file():
            return base
    return None


def _raise_nofile_limit():
    """Raise POSIX soft RLIMIT_NOFILE (macOS defaults to 256; 11_async_heavy needs 260+)."""
    if IS_WIN:
        return
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        for target in (65536, 10240, 4096):
            new_soft = min(target, hard) if hard != resource.RLIM_INFINITY else target
            if new_soft <= soft:
                return
            try:
                resource.setrlimit(resource.RLIMIT_NOFILE, (new_soft, hard))
                return
            except (ValueError, OSError):
                continue
    except Exception:
        pass


def main():
    _raise_nofile_limit()
    ap = argparse.ArgumentParser()
    ap.add_argument("--keel", default=None)
    ap.add_argument("--keel-repo", default=str(pathlib.Path.cwd().parent / "keel-lang"))
    ap.add_argument("--skip-native-image", action="store_true")
    ap.add_argument("--keel-only", action="store_true", help="Build and run only Keel targets (Native/WASM/JVM/CLR)")
    ap.add_argument("--backends", default=None, help="Comma-separated backend filter (keel-native,keel-wasm,keel-jvm,keel-clr,c,rust,go,java,dotnet,ocaml,haskell,js)")
    ap.add_argument("--scale", choices=["smoke", "full"], default="full")
    ap.add_argument("--only", default=None, help="Comma-separated benchmark IDs (e.g. 05,06,07,12,13)")
    ap.add_argument("--track", default=None, help="Comma-separated track filter (matched_semantics,recognizer_sentinel,architectural_comparison,keel_diagnostic)")
    ap.add_argument("--out", default=None, help="Custom output JSON path")
    ap.add_argument("--timeout", type=int, default=180, help="Warm run timeout in seconds for slow/VM targets")
    ap.add_argument("--keel-vm-reps", choices=["auto", "single", "jit"], default="auto",
                    help="Warmup/run schedule for Keel JVM/CLR (auto: 1/3, single: 0/1, jit: 3/5)")
    ap.add_argument("--processes", type=int, default=1, help="Number of fresh warm processes per target (default 1)")
    ap.add_argument("--interleave", action="store_true", help="Interleave target execution order across fresh processes to reduce thermal/order drift")
    ap.add_argument("--adaptive-warmup", action="store_true", help="Retry JIT/JS/VM warmup up to 3x if measured runs are non-stationary")
    ap.add_argument("--include-compile-scale", action="store_true", help="Also run 19_compile_scale (bench_compile_scale.py) into a sibling JSON")
    args = ap.parse_args()

    only_ids = {x.strip() for x in args.only.split(",") if x.strip()} if args.only else None
    track_filter = {x.strip() for x in args.track.split(",") if x.strip()} if args.track else None
    backends = {x.strip() for x in args.backends.split(",") if x.strip()} if args.backends else None

    tracks = {
        "01": "recognizer_sentinel",
        "02": "matched_semantics",
        "03": "matched_semantics",
        "04": "matched_semantics",
        "05": "matched_semantics",
        "06": "matched_semantics",
        "07": "matched_semantics",
        "08": "matched_semantics",
        "09": "architectural_comparison",
        "10": "matched_semantics",
        "11": "matched_semantics",
        "12": "matched_semantics",
        "13": "matched_semantics",
        "14": "matched_semantics",
        "15": "matched_semantics",
        "16": "matched_semantics",
        "17": "matched_semantics",
        "18": "keel_diagnostic",
    }

    tools = discover_tools(args.keel, args.keel_repo)
    meta = collect_metadata(tools, args.keel_repo)
    print("=== Discovered Toolchains ===", flush=True)
    for k, v in tools.items():
        print(f"  {k:16s}: {v}", flush=True)
    print(f"  keel_commit     : {meta['keel_commit']} (dirty={meta['keel_dirty']})", flush=True)
    print(f"  cpu             : {meta['cpu']} ({meta['cpu_count']} logical)", flush=True)
    if meta.get("power_plan"):
        print(f"  power_plan      : {meta['power_plan']}", flush=True)

    # Workload parameters: (id, title, params_native, params_wasm)
    if args.scale == "smoke":
        specs = [
            ("01", "01_scalar_hash (BLAKE2b + Int64/F64, recognizer sentinel)", ["2"], ["2"]),
            ("02", "02_gc_trees_barriers (Trees + Write Barriers)", ["12", "40"], ["12", "40"]),
            ("03", "03_json_ast_utf8 (JSON AST + UTF-8 + Trampoline)", ["5"], ["5"]),
            ("04", "04_async_concurrency (Channels + Mutex + Cancel)", ["2000", "40"], ["2000", "40"]),
            ("05", "05_nbody_f64 (CLBG N-Body Float64)", ["50000"], ["50000"]),
            ("06", "06_fannkuch_redux (CLBG Fannkuch-Redux)", ["8"], ["8"]),
            ("07", "07_ds_dijkstra_sort (Sieve + MergeSort + Min-Heap Dijkstra)", [], []),
            ("08", "08_cpu_parallel_simd (Multi-Core par.map + 128-bit SIMD)", ["128", "256"], ["128", "256"]),
            ("09", "09_concurrent_heavy (Arch Comparison: Coop vs Multi-Core MPMC)", ["1000"], ["1000"]),
            ("10", "10_io_bound_net_fs (Loopback TCP Echo + Batch File I/O)", ["4", "16", "16"], ["4", "16", "16"]),
            ("11", "11_async_heavy (Multiplexed TCP + Timers + Channel Fan-In)", ["64"], ["64"]),
            ("12", "12_gc_lifecycle (Survival Curve + Remset + Fat Handle + Major GC)", ["4", "128", "16384", "2048", "1", "32", "65536"], ["4", "128", "16384", "2048", "1", "32", "65536"]),
            ("13", "13_table_churn (Delete/Reinsert Churn + Miss + CoW + Nominal/Tuple)", ["1024", "2048", "8"], ["1024", "2048", "8"]),
            ("14", "14_async_pipeline (Credit Window Backpressure + Slow Cons + Cancel Storm)", ["2048", "64", "25"], ["2048", "64", "25"]),
            ("15", "15_loop_matrix (LoopGuard Variants + Streaming U8x16 SIMD)", ["16384", "4"], ["16384", "4"]),
            ("16", "16_parallel_skew (Equal-Work Uniform/Skew + Nested par.map)", ["128", "64"], ["128", "64"]),
            ("17", "17_dispatch_cleanup (Direct/Closure/Megamorphic/Defer/Mutual)", ["10000"], ["10000"]),
            ("18", "18_http_utf8_stream (Keel-Diagnostic: std.http + UTF-8 + stdlib)", ["16", "4", "8192"], ["16", "4", "8192"]),
        ]
        canonical_checksums = {
            "01": "1579b14c92067578",
            "02": "8d6eafa99a0abc88",
            "03": "f3662529538981f3",
            "04": "0fdd6a2b3437c1cc",
            "05": "4012fef28f28495d",
            "06": "0000001600000650",
            "07": "5a2aa0248781b8d7",
            "08": "7bedd28812ea0521",
            "09": "06c217be756cdeca",
            "10": "dfdca4fde10f76ee",
            "11": "7cf2ce8f939c8ae8",
            "12": "c15aa5e49defee12",
            "13": "5ea750bd23f99325",
            "14": "04086ccc46d6b3e3",
            "15": "f9a8d9723162f36b",
            "16": "e0a7af9b172cf730",
            "17": "23673c1685732d05",
            "18": "1f00a6e8c6b48afd",
        }
    else:
        specs = [
            ("01", "01_scalar_hash (BLAKE2b 4MiB + 1M scalar, recognizer sentinel)", ["4"], ["4"]),
            ("02", "02_gc_trees_barriers (Depth 14 + 120 barrier rounds)", ["14", "120"], ["14", "120"]),
            ("03", "03_json_ast_utf8 (250 records x 10 + 10k trampoline)", ["10"], ["10"]),
            ("04", "04_async_concurrency (20k msgs + 100 cancel waves)", ["5000", "100"], ["5000", "100"]),
            ("05", "05_nbody_f64 (CLBG N-Body Float64, 100k steps)", ["100000"], ["100000"]),
            ("06", "06_fannkuch_redux (CLBG Fannkuch-Redux, N=9)", ["9"], ["9"]),
            ("07", "07_ds_dijkstra_sort (200k Sieve + 65k MergeSort + 4x2048 Dijkstra)", [], []),
            ("08", "08_cpu_parallel_simd (Multi-Core par.map + 128-bit SIMD, 4096x2048)", ["4096", "2048"], ["4096", "2048"]),
            ("09", "09_concurrent_heavy (Arch Comparison: Coop vs Multi-Core MPMC, 25k/prod)", ["25000"], ["25000"]),
            ("10", "10_io_bound_net_fs (16 TCP Conns x 256 Reqs + 128x4KiB FS)", ["16", "256", "128"], ["16", "256", "128"]),
            ("11", "11_async_heavy (512 Concurrent Tasks: 128 TCP + 384 Timers/Channel)", ["512"], ["512"]),
            ("12", "12_gc_lifecycle (Survival 1/25/75% + Remset 32k + Major GC Waves >64MiB)", ["16", "256", "65536", "32768", "4", "288", "262144"], ["16", "256", "65536", "32768", "4", "288", "262144"]),
            ("13", "13_table_churn (N=16384 Churn + Miss + CoW + Nominal/Tuple)", ["16384", "16384", "16"], ["16384", "16384", "16"]),
            ("14", "14_async_pipeline (Credit Window=64, 16384 msgs + Cancel Storm 100x8)", ["16384", "64", "100"], ["16384", "64", "100"]),
            ("15", "15_loop_matrix (LoopGuard Matrix + Streaming U8x16, 65536x16)", ["65536", "16"], ["65536", "16"]),
            ("16", "16_parallel_skew (Equal-Work Uniform/Skew + Nested par.map, 1024x512)", ["1024", "512"], ["1024", "512"]),
            ("17", "17_dispatch_cleanup (Direct/Closure/Megamorphic/Defer/Mutual, 200k)", ["200000"], ["200000"]),
            ("18", "18_http_utf8_stream (Keel-Diagnostic: std.http + UTF-8 + stdlib)", ["64", "16", "65536"], ["64", "16", "65536"]),
        ]
        canonical_checksums = {
            "01": "5a608c385b7ae798",
            "02": "83ae29d65168059e",
            "03": "999fe9e0680cd451",
            "04": "411c1722ca400de8",
            "05": "401296e3ff33a77e",
            "06": "0000001e000021b5",
            "07": "5a2aa0248781b8d7",
            "08": "2368acda99a2c70b",
            "09": "c3da99b5a11c3c1b",
            "10": "38150853ec9246ac",
            "11": "874099979b69d662",
            "12": "57687a7bfcf8d62b",
            "13": "6c660357ea911673",
            "14": "e3bbcd977a296c61",
            "15": "72d494cf0157c487",
            "16": "b4805aefa33b43e5",
            "17": "a4c10d8fb1fbb215",
            "18": "c527a44f17e04e79",
        }
    if only_ids:
        specs = [s for s in specs if s[0] in only_ids]
    if track_filter:
        specs = [s for s in specs if tracks.get(s[0], "matched_semantics") in track_filter]
    effective_ids = {s[0] for s in specs}

    targets, build_errors = build_all(
        tools,
        args.keel_repo,
        skip_native_image=args.skip_native_image,
        keel_only=args.keel_only,
        only_ids=effective_ids,
        backends=backends,
    )

    RESULTS.mkdir(parents=True, exist_ok=True)
    os_tag = f"{platform.system().lower()}_{platform.machine().lower()}"
    report = {
        "os": platform.system(),
        "arch": platform.machine(),
        "scale": args.scale,
        "meta": meta,
        "tools": tools,
        "harness_opts": {
            "processes": args.processes,
            "interleave": args.interleave,
            "adaptive_warmup": args.adaptive_warmup,
            "keel_vm_reps": args.keel_vm_reps,
        },
        "benchmarks": {},
    }

    def _run_target_once(t, bid, params, wasm_params, warmup, runs, warm_timeout):
        is_keel_wasm = t["name"] == "Keel WASM (V8)"
        warm_argv = [str(warmup), str(runs)] + (wasm_params if is_keel_wasm else params)
        env = dict(t["env"])
        if t["is_wasm"]:
            env["KEEL_WASM_ARGS_JSON"] = json.dumps(warm_argv)
            cmd_warm = t["cmd"]
        else:
            cmd_warm = t["cmd"] + warm_argv
        return run_measured(cmd_warm, env=env, timeout=warm_timeout)

    for b_idx, (bid, title, params, wasm_params) in enumerate(specs):
        track = tracks.get(bid, "matched_semantics")
        print(f"\n==================== [{track}] {title} ====================", flush=True)
        bench_rows = list(build_errors.get(bid, []))
        expected_checksum = canonical_checksums.get(bid)
        tlist = list(targets.get(bid, []))
        if args.interleave and len(tlist) > 1:
            rot = b_idx % len(tlist)
            tlist = tlist[rot:] + tlist[:rot]

        n_procs = max(1, args.processes)
        state = {}
        for t in tlist:
            name = t["name"]
            is_keel_wasm = name == "Keel WASM (V8)"
            is_keel_jvm = name == "Keel JVM"
            is_keel_clr = name == "Keel CLR"
            is_keel_vm = is_keel_wasm or is_keel_jvm or is_keel_clr
            is_jit = t["category"] in ("jvm", "dotnet") and "Native" not in name and "NativeAOT" not in name
            is_js = name == "Node V8 (JS)"
            if is_keel_wasm:
                warmup, runs = 0, 1
            elif is_keel_jvm or is_keel_clr:
                if args.keel_vm_reps == "jit":
                    warmup, runs = 3, 5
                elif args.keel_vm_reps == "single":
                    warmup, runs = 0, 1
                else:
                    warmup, runs = 1, 3
            elif is_jit or is_js:
                warmup, runs = 3, 5
            else:
                warmup, runs = 1, 3
            state[name] = {
                "t": t, "warmup": warmup, "runs": runs,
                "is_keel_vm": is_keel_vm, "is_jit_like": is_jit or is_js or is_keel_vm,
                "proc_runs": [], "proc_medians": [], "phases": {},
                "cksums": [], "warm_cpu_ms": [], "warm_cpu_pct": [],
                "warm_rss_mb": 0.0, "warm_commit_mb": 0.0,
                "failed": None,
            }

        for p_idx in range(n_procs):
            order = tlist if (not args.interleave or p_idx % 2 == 0) else list(reversed(tlist))
            for t in order:
                st = state[t["name"]]
                if st["failed"] is not None:
                    continue
                warm_timeout = args.timeout if st["is_keel_vm"] else 90
                cur_warmup = st["warmup"]
                rw = _run_target_once(t, bid, params, wasm_params, cur_warmup, st["runs"], warm_timeout)
                if rw.get("timeout"):
                    st["failed"] = ("TIMEOUT", None, warm_timeout)
                    continue
                if rw["rc"] != 0:
                    st["failed"] = (f"ERR({rw['rc']})", (rw["stderr"] or rw["stdout"])[:500], None)
                    continue
                try:
                    run_ms_list, cksum, phases = parse_output(rw["stdout"], is_wasm_host=t["is_wasm"])
                except Exception as ex:
                    st["failed"] = ("PARSE_ERR", f"{ex}: {rw['stdout'][:300]}", None)
                    continue
                # Optional adaptive warmup retries for JIT/JS/VM targets when non-stationary
                if args.adaptive_warmup and st["is_jit_like"] and len(run_ms_list) >= 4:
                    tries = 0
                    while tries < 2 and _compute_stats(run_ms_list)["non_stationary"]:
                        cur_warmup = max(cur_warmup * 2, 4)
                        rw2 = _run_target_once(t, bid, params, wasm_params, cur_warmup, st["runs"], warm_timeout)
                        if rw2.get("timeout") or rw2["rc"] != 0:
                            break
                        try:
                            run_ms_list, cksum, phases = parse_output(rw2["stdout"], is_wasm_host=t["is_wasm"])
                            rw = rw2
                        except Exception:
                            break
                        tries += 1
                    st["warmup"] = cur_warmup
                st["proc_runs"].extend(run_ms_list)
                if run_ms_list:
                    st["proc_medians"].append(statistics.median(run_ms_list))
                for pk, pvs in phases.items():
                    st["phases"].setdefault(pk, []).extend(pvs)
                if cksum:
                    st["cksums"].append(cksum)
                st["warm_cpu_ms"].append(rw.get("cpu_ms", 0.0))
                st["warm_cpu_pct"].append(rw.get("cpu_pct", 0.0))
                st["warm_rss_mb"] = max(st["warm_rss_mb"], rw.get("peak_rss_mb", 0.0))
                st["warm_commit_mb"] = max(st["warm_commit_mb"], rw.get("peak_commit_mb", 0.0))

        for t in targets.get(bid, []):
            name = t["name"]
            st = state[name]
            app_bin_kb = (pathlib.Path(t["bin_path"]).stat().st_size / 1024.0) if (t["bin_path"] and pathlib.Path(t["bin_path"]).is_file()) else 0.0
            rt_bin_kb = sum(
                pathlib.Path(p).stat().st_size / 1024.0
                for p in t.get("extra_bin_paths", [])
                if p and pathlib.Path(p).is_file()
            )
            row = {
                "name": name,
                "category": t["category"],
                "bin_kb": app_bin_kb + rt_bin_kb,
                "app_bin_kb": app_bin_kb,
                "rt_bin_kb": rt_bin_kb,
                "build_time_ms": t.get("build_time_ms"),
                "env_flags": dict(t["env"]),
                "warmup": st["warmup"],
                "runs": st["runs"],
                "processes": n_procs,
            }
            if st["failed"] is not None:
                fstatus, fdetail, ftimeout = st["failed"]
                row["status"] = fstatus
                row["warm_median_ms"] = None
                if fdetail is not None:
                    row["stderr"] = fdetail
                if ftimeout is not None:
                    row["timeout_s"] = ftimeout
                print(f"  {name:24s}: {fstatus}", flush=True)
                bench_rows.append(row)
                continue

            run_ms_list = st["proc_runs"]
            cksum = st["cksums"][-1] if st["cksums"] else None
            cksum_consistent = len(set(st["cksums"])) <= 1
            if expected_checksum is None:
                validated = False
                parity_ok = None
                status = "UNVALIDATED" if cksum_consistent else f"NON_DETERMINISTIC({sorted(set(st['cksums']))})"
            else:
                validated = True
                parity_ok = bool(cksum and cksum_consistent and cksum == expected_checksum)
                status = "OK" if parity_ok else f"CHECKSUM_MISMATCH({cksum} != {expected_checksum})"

            # Cold single-run measurement (wall, CPU, peak RAM)
            is_keel_wasm = name == "Keel WASM (V8)"
            cold_argv = ["0", "1"] + (wasm_params if is_keel_wasm else params)
            env_cold = dict(t["env"])
            if t["is_wasm"]:
                env_cold["KEEL_WASM_ARGS_JSON"] = json.dumps(cold_argv)
                cmd_cold = t["cmd"]
            else:
                cmd_cold = t["cmd"] + cold_argv
            cold_timeout = max(45, args.timeout) if st["is_keel_vm"] else 45
            rcold = run_measured(cmd_cold, env=env_cold, timeout=cold_timeout)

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
            stats = _compute_stats(run_ms_list)
            cold_rss = rcold.get("peak_rss_mb", 0.0)
            cold_cmt = rcold.get("peak_commit_mb", 0.0)
            row.update({
                "status": status,
                "validated": validated,
                "checksum": cksum,
                "parity_ok": parity_ok,
                "warm_runs_ms": run_ms_list,
                "process_medians_ms": st["proc_medians"],
                "warm_median_ms": warm_med,
                "warm_min_ms": min(run_ms_list) if run_ms_list else None,
                "warm_max_ms": max(run_ms_list) if run_ms_list else None,
                "warm_cv_pct": stats["cv_pct"],
                "warm_iqr_ms": stats["iqr_ms"],
                "warm_mad_ms": stats["mad_ms"],
                "non_stationary": stats["non_stationary"],
                "non_stationary_reason": stats["non_stationary_reason"],
                "phases_median_ms": {pk: round(statistics.median(pv), 6) for pk, pv in st["phases"].items()},
                "warmup_model": "in_process",
                "cold_wall_ms": rcold["wall_ms"] if not rcold.get("timeout") else None,
                "cold_cpu_ms": rcold.get("cpu_ms"),
                "cold_cpu_pct": rcold.get("cpu_pct"),
                "warm_cpu_ms": statistics.median(st["warm_cpu_ms"]) if st["warm_cpu_ms"] else None,
                "warm_cpu_pct": statistics.median(st["warm_cpu_pct"]) if st["warm_cpu_pct"] else None,
                "cold_peak_rss_mb": cold_rss,
                "warm_peak_rss_mb": st["warm_rss_mb"],
                "cold_peak_commit_mb": cold_cmt,
                "warm_peak_commit_mb": st["warm_commit_mb"],
                "peak_rss_mb": max(st["warm_rss_mb"], cold_rss),
                "peak_commit_mb": max(st["warm_commit_mb"], cold_cmt),
                "gc_profile": gc_prof,
            })
            bench_rows.append(row)
            warm_s = f"{warm_med:8.2f}ms" if warm_med is not None else "    —     "
            cold_s = f"{row['cold_wall_ms']:8.2f}ms" if row["cold_wall_ms"] is not None else "  TIMEOUT "
            cpu_s = f"{row['warm_cpu_ms']:8.1f}ms ({row['warm_cpu_pct']:5.0f}%)" if row["warm_cpu_ms"] is not None else "—"
            ns_tag = f" [NS:{stats['non_stationary_reason']}]" if stats["non_stationary"] else ""
            print(
                f"  {name:24s}: warm={warm_s} cv={stats['cv_pct']:5.1f}% | cold={cold_s} | "
                f"cpu={cpu_s} | rss={row['warm_peak_rss_mb']:5.1f}/{row['cold_peak_rss_mb']:5.1f}MB | "
                f"cksum={cksum} ({status}){ns_tag}",
                flush=True,
            )
        report["benchmarks"][bid] = {
            "title": title,
            "track": track,
            "expected_checksum": expected_checksum,
            "rows": bench_rows,
        }

    out_json = pathlib.Path(args.out) if args.out else (RESULTS / f"{os_tag}_{args.scale}.json")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved JSON report -> {out_json}", flush=True)

    if args.include_compile_scale:
        cs_out = out_json.with_name(out_json.stem + "_compile_scale.json")
        cmd = [sys.executable, str(ROOT / "bench_compile_scale.py"), "--keel-repo", args.keel_repo, "--scale", args.scale, "--out", str(cs_out)]
        if args.keel:
            cmd += ["--keel", args.keel]
        print(f"\n=== Running 19_compile_scale -> {cs_out} ===", flush=True)
        subprocess.run(cmd, timeout=1800, check=False)


if __name__ == "__main__":
    main()
