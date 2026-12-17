"""Hardware probe and local llama.cpp benchmark for Starling Step 1.

Usage:
    python tools/bench_local.py probe [--json]
    python tools/bench_local.py bench --model PATH [--draft PATH] [--llama-dir DIR] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from starling import config


@dataclass
class CpuInfo:
    model: str = "unknown"
    logical_cpus: int = 0
    physical_cores: int = 0
    p_core_cpus: list[int] = field(default_factory=list)
    e_core_cpus: list[int] = field(default_factory=list)
    p_physical_cores: int = 0
    e_physical_cores: int = 0
    flags: list[str] = field(default_factory=list)


@dataclass
class MemoryInfo:
    ram_total_mb: int = 0
    ram_available_mb: int = 0
    swap_total_mb: int = 0
    swap_used_mb: int = 0


@dataclass
class DiskInfo:
    path: str = ""
    free_gb: float = 0.0
    total_gb: float = 0.0


@dataclass
class HardwareReport:
    os_name: str
    arch: str
    cpu: CpuInfo
    memory: MemoryInfo
    disk: DiskInfo
    gpus: list[str] = field(default_factory=list)
    vulkan_icds: list[str] = field(default_factory=list)
    render_nodes_readable: list[str] = field(default_factory=list)
    llama_devices: list[str] = field(default_factory=list)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def probe_cpu() -> CpuInfo:
    info = CpuInfo(logical_cpus=os.cpu_count() or 1)
    wanted_flags = {"avx", "avx2", "avx512f", "fma", "f16c", "vnni", "avx_vnni"}

    cpuinfo = _read_text(Path("/proc/cpuinfo"))
    if cpuinfo:
        for line in cpuinfo.splitlines():
            if line.startswith("model name") and info.model == "unknown":
                info.model = line.split(":", 1)[1].strip()
            elif line.startswith("flags") and not info.flags:
                present = set(line.split(":", 1)[1].split())
                info.flags = sorted(present & wanted_flags)
    else:
        info.model = platform.processor() or "unknown"

    sys_cpu = Path("/sys/devices/system/cpu")
    core_freqs: dict[tuple[int, int], tuple[int, list[int]]] = {}
    if sys_cpu.exists():
        for entry in sorted(sys_cpu.glob("cpu[0-9]*"), key=lambda p: int(p.name[3:])):
            cpu_id = int(entry.name[3:])
            core_s = _read_text(entry / "topology/core_id")
            pkg_s = _read_text(entry / "topology/physical_package_id")
            freq_s = _read_text(entry / "cpufreq/cpuinfo_max_freq")
            if not core_s.isdigit():
                continue
            key = (int(pkg_s) if pkg_s.isdigit() else 0, int(core_s))
            freq = int(freq_s) if freq_s.isdigit() else 0
            prev_freq, cpus = core_freqs.get(key, (freq, []))
            cpus.append(cpu_id)
            core_freqs[key] = (max(prev_freq, freq), cpus)

    if core_freqs:
        info.physical_cores = len(core_freqs)
        max_freq = max(freq for freq, _ in core_freqs.values())
        min_freq = min(freq for freq, _ in core_freqs.values())
        hybrid = max_freq > 0 and min_freq > 0 and (max_freq - min_freq) >= 300_000
        for freq, cpus in core_freqs.values():
            if not hybrid or freq >= max_freq - 200_000:
                info.p_physical_cores += 1
                info.p_core_cpus.extend(cpus)
            else:
                info.e_physical_cores += 1
                info.e_core_cpus.extend(cpus)
        info.p_core_cpus.sort()
        info.e_core_cpus.sort()
    else:
        info.physical_cores = info.logical_cpus
        info.p_physical_cores = info.logical_cpus
        info.p_core_cpus = list(range(info.logical_cpus))

    return info


def probe_memory() -> MemoryInfo:
    mem = MemoryInfo()
    raw = _read_text(Path("/proc/meminfo"))
    if not raw:
        return mem
    kv: dict[str, int] = {}
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            kv[parts[0].rstrip(":")] = int(parts[1])  # KiB
    mem.ram_total_mb = kv.get("MemTotal", 0) // 1024
    mem.ram_available_mb = kv.get("MemAvailable", 0) // 1024
    mem.swap_total_mb = kv.get("SwapTotal", 0) // 1024
    swap_free_mb = kv.get("SwapFree", 0) // 1024
    mem.swap_used_mb = max(0, mem.swap_total_mb - swap_free_mb)
    return mem


def probe_disk(path: Path) -> DiskInfo:
    target = path if path.exists() else path.parent
    usage = shutil.disk_usage(target)
    return DiskInfo(
        path=str(path),
        free_gb=round(usage.free / (1024**3), 1),
        total_gb=round(usage.total / (1024**3), 1),
    )


def find_llama_bin(name: str, llama_dir: Path | None = None) -> Path | None:
    if llama_dir:
        for candidate in (llama_dir / name, *llama_dir.glob(f"*/{name}")):
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate
    cache_root = config.HOME / "cache" / "llama"
    if cache_root.exists():
        matches = sorted(cache_root.rglob(name), reverse=True)
        for candidate in matches:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate
    found = shutil.which(name)
    return Path(found) if found else None


def probe_hardware(llama_dir: Path | None = None) -> HardwareReport:
    gpus: list[str] = []
    if shutil.which("nvidia-smi"):
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0:
            gpus.extend(line.strip() for line in proc.stdout.splitlines() if line.strip())
    if not gpus and shutil.which("lspci"):
        proc = subprocess.run(["lspci"], capture_output=True, text=True, timeout=5)
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if re.search(r"VGA|3D|Display", line, re.I):
                    gpus.append(line.split(":", 2)[-1].strip())

    icds = (
        sorted(p.name for p in Path("/usr/share/vulkan/icd.d").glob("*.json"))
        if Path("/usr/share/vulkan/icd.d").exists()
        else []
    )
    render_nodes: list[str] = []
    dri = Path("/dev/dri")
    if dri.exists():
        for node in sorted(dri.glob("renderD*")):
            try:
                with node.open("rb"):
                    render_nodes.append(str(node))
            except OSError:
                pass

    llama_devices: list[str] = []
    bench_bin = find_llama_bin("llama-bench", llama_dir)
    if bench_bin:
        env = _llama_env(bench_bin)
        proc = subprocess.run(
            [str(bench_bin), "--list-devices"],
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        output = proc.stdout + "\n" + proc.stderr
        for line in output.splitlines():
            if re.match(r"^\s*(Vulkan\d+|CUDA\d+|ROCm\d+|Metal|SYCL\d+|OpenCL\d+|RPC)\b", line):
                llama_devices.append(line.strip())

    return HardwareReport(
        os_name=f"{platform.system()} {platform.release()}",
        arch=platform.machine(),
        cpu=probe_cpu(),
        memory=probe_memory(),
        disk=probe_disk(config.HOME),
        gpus=gpus,
        vulkan_icds=icds,
        render_nodes_readable=render_nodes,
        llama_devices=llama_devices,
    )


def _llama_env(binary: Path) -> dict[str, str]:
    env = dict(os.environ)
    lib_dir = str(binary.parent)
    existing = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = f"{lib_dir}:{existing}" if existing else lib_dir
    return env


def run_llama_bench(
    bench_bin: Path,
    model: Path,
    threads: int,
    ngl: int,
    prompt_tokens: int,
    gen_tokens: int,
    reps: int,
    pin_cpus: list[int] | None = None,
) -> dict:
    cmd = [
        str(bench_bin),
        "-m",
        str(model),
        "-t",
        str(threads),
        "-ngl",
        str(ngl),
        "-p",
        str(prompt_tokens),
        "-n",
        str(gen_tokens),
        "-r",
        str(reps),
        "-o",
        "json",
    ]
    if pin_cpus and shutil.which("taskset"):
        cpu_list = ",".join(str(c) for c in pin_cpus)
        cmd = ["taskset", "-c", cpu_list, *cmd]

    mem_before = probe_memory()
    time_bin = shutil.which("/usr/bin/time") or shutil.which("time")
    peak_rss_mb: int | None = None
    actual_cmd = cmd
    if time_bin == "/usr/bin/time":
        actual_cmd = ["/usr/bin/time", "-f", "MAXRSS_KB=%M", *cmd]

    t0 = time.perf_counter()
    proc = subprocess.run(actual_cmd, capture_output=True, text=True, env=_llama_env(bench_bin), timeout=600)
    elapsed = round(time.perf_counter() - t0, 2)
    mem_after = probe_memory()

    if proc.returncode != 0:
        return {
            "error": (proc.stderr or proc.stdout).strip()[-400:],
            "threads": threads,
            "ngl": ngl,
            "pinned": bool(pin_cpus),
        }

    m = re.search(r"MAXRSS_KB=(\d+)", proc.stderr)
    if m:
        peak_rss_mb = int(m.group(1)) // 1024

    rows = json.loads(proc.stdout)
    pp = next((r for r in rows if r.get("n_prompt", 0) > 0 and r.get("n_gen", 0) == 0), {})
    tg = next((r for r in rows if r.get("n_gen", 0) > 0 and r.get("n_prompt", 0) == 0), {})
    return {
        "model": model.name,
        "backend": "Vulkan" if ngl > 0 else "CPU",
        "ngl": ngl,
        "threads": threads,
        "pinned": bool(pin_cpus),
        "pp_tps": round(float(pp.get("avg_ts", 0.0)), 2),
        "tg_tps": round(float(tg.get("avg_ts", 0.0)), 2),
        "peak_rss_mb": peak_rss_mb,
        "swap_delta_mb": mem_after.swap_used_mb - mem_before.swap_used_mb,
        "elapsed_s": elapsed,
    }


SPEC_PROMPT = (
    "Explain step by step how a local desktop assistant can safely decide when to click, type, "
    "or ask the user for confirmation before taking an irreversible action."
)


def run_spec_bench(
    comp_bin: Path,
    model: Path,
    draft: Path | None,
    threads: int,
    ngl: int,
    gen_tokens: int,
) -> dict:
    cmd = [
        str(comp_bin),
        "-m",
        str(model),
        "-t",
        str(threads),
        "-ngl",
        str(ngl),
        "-n",
        str(gen_tokens),
        "--temp",
        "0",
        "-no-cnv",
        "--no-display-prompt",
        "-p",
        SPEC_PROMPT,
    ]
    if draft:
        cmd.extend(["-md", str(draft), "-ngld", str(ngl), "-td", str(threads)])

    mem_before = probe_memory()
    actual_cmd = ["/usr/bin/time", "-f", "MAXRSS_KB=%M", *cmd] if Path("/usr/bin/time").exists() else cmd
    t0 = time.perf_counter()
    proc = subprocess.run(
        actual_cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=_llama_env(comp_bin),
        timeout=300,
    )
    elapsed = round(time.perf_counter() - t0, 2)
    mem_after = probe_memory()
    if proc.returncode != 0:
        return {"error": (proc.stderr or proc.stdout).strip()[-400:], "threads": threads, "ngl": ngl}

    rss_match = re.search(r"MAXRSS_KB=(\d+)", proc.stderr)
    peak_rss_mb = int(rss_match.group(1)) // 1024 if rss_match else None
    pp_match = re.search(r"prompt eval time\s*=.*?(\d+\.\d+)\s+tokens per second", proc.stderr)
    tg_match = re.search(r"(?<!prompt )eval time\s*=.*?(\d+\.\d+)\s+tokens per second", proc.stderr)
    draft_match = re.search(r"draft acceptance.*?(\d+\.\d+)%", proc.stderr, re.I)
    return {
        "model": model.name,
        "draft": draft.name if draft else None,
        "backend": "Vulkan" if ngl > 0 else "CPU",
        "ngl": ngl,
        "threads": threads,
        "pp_tps": round(float(pp_match.group(1)), 2) if pp_match else 0.0,
        "tg_tps": round(float(tg_match.group(1)), 2) if tg_match else 0.0,
        "draft_accept_pct": float(draft_match.group(1)) if draft_match else None,
        "peak_rss_mb": peak_rss_mb,
        "swap_delta_mb": mem_after.swap_used_mb - mem_before.swap_used_mb,
        "elapsed_s": elapsed,
    }


def print_probe(report: HardwareReport) -> None:
    c = report.cpu
    m = report.memory
    print(f"OS:       {report.os_name} ({report.arch})")
    print(f"CPU:      {c.model}")
    print(
        f"Cores:    {c.physical_cores} physical / {c.logical_cpus} logical "
        f"(P-cores: {c.p_physical_cores} [{len(c.p_core_cpus)} threads], "
        f"E-cores: {c.e_physical_cores} [{len(c.e_core_cpus)} threads])"
    )
    print(f"ISA:      {', '.join(c.flags) or 'none detected'}")
    print(
        f"RAM:      {m.ram_total_mb} MiB total, {m.ram_available_mb} MiB available "
        f"(swap: {m.swap_used_mb}/{m.swap_total_mb} MiB used)"
    )
    print(f"Disk:     {report.disk.free_gb} GiB free / {report.disk.total_gb} GiB ({report.disk.path})")
    print(f"GPU:      {'; '.join(report.gpus) or 'none detected'}")
    print(f"Render:   {', '.join(report.render_nodes_readable) or 'none readable'}")
    print(f"Vulkan:   {len(report.vulkan_icds)} ICD(s) installed")
    print(f"llama:    {'; '.join(report.llama_devices) or 'no llama-bench GPU devices detected'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hardware probe and local llama.cpp benchmark for Starling.")
    sub = ap.add_subparsers(dest="cmd")

    p_probe = sub.add_parser("probe", help="inspect CPU topology, RAM, disk, and GPU accelerators")
    p_probe.add_argument("--llama-dir", type=Path, help="folder containing llama-bench")
    p_probe.add_argument("--json", action="store_true")

    p_bench = sub.add_parser("bench", help="run CPU vs Vulkan benchmark matrix on a GGUF model")
    p_bench.add_argument("--model", type=Path, required=True, help="path to GGUF model")
    p_bench.add_argument("--draft", type=Path, help="optional draft GGUF model for speculative decoding")
    p_bench.add_argument("--llama-dir", type=Path, help="folder containing llama-bench")
    p_bench.add_argument("--prompt", type=int, default=256, help="prompt length in tokens (default 256)")
    p_bench.add_argument("--gen", type=int, default=64, help="generated tokens (default 64)")
    p_bench.add_argument("--reps", type=int, default=2, help="repetitions per case (default 2)")
    p_bench.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    cmd = args.cmd or "probe"

    if cmd == "probe":
        report = probe_hardware(getattr(args, "llama_dir", None))
        if getattr(args, "json", False):
            print(json.dumps(asdict(report), indent=2))
        else:
            print_probe(report)
        return 0

    bench_bin = find_llama_bin("llama-bench", args.llama_dir)
    if not bench_bin:
        print(
            "llama-bench not found. Put llama.cpp binaries in ~/.starling/cache/llama/ or pass --llama-dir.",
            file=sys.stderr,
        )
        return 1
    if not args.model.is_file():
        print(f"Model not found: {args.model}", file=sys.stderr)
        return 1

    hw = probe_hardware(args.llama_dir)
    c = hw.cpu
    cases: list[tuple[str, int, int, list[int] | None]] = []
    if c.p_physical_cores > 0:
        p_phys_ids = [
            c.p_core_cpus[i] for i in range(0, len(c.p_core_cpus), max(1, len(c.p_core_cpus) // c.p_physical_cores))
        ][: c.p_physical_cores]
        cases.append(("CPU P-cores pinned", c.p_physical_cores, 0, p_phys_ids))
    if len(c.p_core_cpus) > c.p_physical_cores:
        cases.append(("CPU P-threads pinned", len(c.p_core_cpus), 0, c.p_core_cpus))
    if c.physical_cores not in {c.p_physical_cores, len(c.p_core_cpus)}:
        cases.append(("CPU physical cores", c.physical_cores, 0, None))
    if c.logical_cpus > c.physical_cores:
        cases.append(("CPU all logical", c.logical_cpus, 0, None))
    if any(d.startswith("Vulkan") for d in hw.llama_devices):
        t_gpu = c.p_physical_cores or 4
        cases.append(("Vulkan full offload", t_gpu, 99, None))

    results = []
    for label, threads, ngl, pin in cases:
        if not args.json:
            print(f"Running: {label} (t={threads}, ngl={ngl})...", flush=True)
        res = run_llama_bench(bench_bin, args.model, threads, ngl, args.prompt, args.gen, args.reps, pin)
        res["label"] = label
        results.append(res)

    spec_results = []
    if args.draft and args.draft.is_file():
        comp_bin = find_llama_bin("llama-completion", args.llama_dir)
        if comp_bin:
            best = max((r for r in results if "error" not in r), key=lambda r: r["tg_tps"], default=None)
            t_best = best["threads"] if best else (c.p_physical_cores or 4)
            ngl_best = best["ngl"] if best else 0
            for label, draft_path in (("Baseline (no draft)", None), (f"Speculative ({args.draft.name})", args.draft)):
                if not args.json:
                    print(f"Running spec: {label} (t={t_best}, ngl={ngl_best})...", flush=True)
                sr = run_spec_bench(comp_bin, args.model, draft_path, t_best, ngl_best, max(args.gen, 96))
                sr["label"] = label
                spec_results.append(sr)

    if args.json:
        print(json.dumps({"hardware": asdict(hw), "results": results, "speculative": spec_results}, indent=2))
    else:
        print("\n| Case | Backend | Threads | Prompt (tok/s) | Decode (tok/s) | Peak RSS (MiB) | Swap delta (MiB) |")
        print("| :--- | :--- | ---: | ---: | ---: | ---: | ---: |")
        for r in results:
            if "error" in r:
                print(f"| {r['label']} | err | {r['threads']} | - | - | - | {r['error'][:40]} |")
            else:
                rss = r["peak_rss_mb"] if r["peak_rss_mb"] is not None else "-"
                print(
                    f"| {r['label']} | {r['backend']} (ngl={r['ngl']}) | {r['threads']} | "
                    f"{r['pp_tps']:.2f} | {r['tg_tps']:.2f} | {rss} | {r['swap_delta_mb']:+d} |"
                )
        if spec_results:
            header = (
                "\n| Speculative Case | Backend | Threads | Prompt (tok/s) | Decode (tok/s) "
                "| Peak RSS (MiB) | Swap delta (MiB) |"
            )
            print(header)
            print("| :--- | :--- | ---: | ---: | ---: | ---: | ---: |")
            for r in spec_results:
                if "error" in r:
                    print(f"| {r['label']} | err | {r['threads']} | - | - | - | {r['error'][:40]} |")
                else:
                    rss = r["peak_rss_mb"] if r["peak_rss_mb"] is not None else "-"
                    print(
                        f"| {r['label']} | {r['backend']} (ngl={r['ngl']}) | {r['threads']} | "
                        f"{r['pp_tps']:.2f} | {r['tg_tps']:.2f} | {rss} | {r['swap_delta_mb']:+d} |"
                    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
