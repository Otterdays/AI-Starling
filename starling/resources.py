"""Resource governor and exclusive model-slot coordinator.

Computes safe CPU, RAM, GPU, and context budgets from detected hardware and
`[resources] profile` ("max", "balanced", "eco"), and coordinates heavy local
models so multi-GB servers do not stack past available RAM.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from starling import config

PROFILES = ("max", "balanced", "eco")
GPU_MODES = ("auto", "cpu", "vulkan", "cuda")


@dataclass(frozen=True)
class Hardware:
    physical_cores: int
    logical_cpus: int
    p_physical_cores: int
    e_physical_cores: int
    ram_total_mb: int
    ram_available_mb: int
    has_cuda: bool = False
    has_vulkan: bool = False


@dataclass(frozen=True)
class Budget:
    profile: str
    threads: int
    ram_ceiling_mb: int
    context_tokens: int
    gpu_backend: str
    gpu_layers: int
    idle_unload_seconds: int
    cache_dir: Path

    def llama_args(self) -> list[str]:
        return ["-t", str(self.threads), "-ngl", str(self.gpu_layers), "-c", str(self.context_tokens)]


@dataclass
class Slot:
    name: str
    est_ram_mb: int
    pid: int | None = None
    exclusive: bool = False
    started_at: float = 0.0


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _detect_cpu() -> tuple[int, int, int, int]:
    logical = os.cpu_count() or 1
    sys_cpu = Path("/sys/devices/system/cpu")
    core_freqs: dict[tuple[int, int], int] = {}
    if sys_cpu.exists():
        for entry in sys_cpu.glob("cpu[0-9]*"):
            core_s = _read_text(entry / "topology/core_id")
            pkg_s = _read_text(entry / "topology/physical_package_id")
            freq_s = _read_text(entry / "cpufreq/cpuinfo_max_freq")
            if not core_s.isdigit():
                continue
            key = (int(pkg_s) if pkg_s.isdigit() else 0, int(core_s))
            freq = int(freq_s) if freq_s.isdigit() else 0
            core_freqs[key] = max(core_freqs.get(key, 0), freq)

    if not core_freqs:
        return logical, logical, logical, 0

    physical = len(core_freqs)
    max_freq = max(core_freqs.values())
    min_freq = min(core_freqs.values())
    hybrid = max_freq > 0 and min_freq > 0 and (max_freq - min_freq) >= 300_000
    if not hybrid:
        return physical, logical, physical, 0
    p_cores = sum(1 for freq in core_freqs.values() if freq >= max_freq - 200_000)
    e_cores = physical - p_cores
    return physical, logical, p_cores, e_cores


def _detect_ram() -> tuple[int, int]:
    raw = _read_text(Path("/proc/meminfo"))
    if raw:
        kv: dict[str, int] = {}
        for line in raw.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                kv[parts[0].rstrip(":")] = int(parts[1])
        total = kv.get("MemTotal", 0) // 1024
        avail = kv.get("MemAvailable", total * 1024) // 1024
        if total > 0:
            return total, avail
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        total = int(pages * page_size // (1024 * 1024))
        return total, total // 2
    except (AttributeError, ValueError, OSError):
        return 8192, 4096


def _has_vulkan() -> bool:
    dri = Path("/dev/dri")
    icd_dir = Path("/usr/share/vulkan/icd.d")
    if not (dri.exists() and icd_dir.exists() and any(icd_dir.glob("*.json"))):
        return False
    for node in dri.glob("renderD*"):
        try:
            with node.open("rb"):
                return True
        except OSError:
            continue
    return False


def detect() -> Hardware:
    physical, logical, p_cores, e_cores = _detect_cpu()
    ram_total, ram_avail = _detect_ram()
    return Hardware(
        physical_cores=physical,
        logical_cpus=logical,
        p_physical_cores=p_cores,
        e_physical_cores=e_cores,
        ram_total_mb=ram_total,
        ram_available_mb=ram_avail,
        has_cuda=shutil.which("nvidia-smi") is not None,
        has_vulkan=_has_vulkan(),
    )


def plan(settings: dict | None = None, hw: Hardware | None = None) -> Budget:
    """Compute a concrete resource budget from `[resources]` and detected hardware."""
    cfg = (settings or config.load())["resources"]
    hw = hw or detect()

    profile = cfg["profile"]
    if profile not in PROFILES:
        raise ValueError(f"unknown resources.profile {profile!r}; expected one of {', '.join(PROFILES)}")
    gpu_mode = cfg["gpu"]
    if gpu_mode not in GPU_MODES:
        raise ValueError(f"unknown resources.gpu {gpu_mode!r}; expected one of {', '.join(GPU_MODES)}")

    # Measured in Step 1 on hybrid i5-1240P: physical cores beat hyperthreads on 3B decode,
    # and P-cores alone retain ~95% of peak speed while leaving E-cores idle.
    if cfg["threads"] > 0:
        threads = int(cfg["threads"])
    elif profile == "max":
        threads = max(1, hw.physical_cores)
    elif profile == "balanced":
        threads = max(2, round(hw.physical_cores * 0.65))
    else:
        threads = max(1, hw.p_physical_cores or (hw.physical_cores // 2) or 1)

    if cfg["ram_ceiling_mb"] > 0:
        ceiling = int(cfg["ram_ceiling_mb"])
    else:
        # Always reserve headroom for the OS so local models don't lock up the desktop.
        ratio = {"max": 0.75, "balanced": 0.60, "eco": 0.45}[profile]
        os_reserve = max(1536, round(hw.ram_total_mb * (1.0 - ratio)))
        ceiling = max(1024, hw.ram_total_mb - os_reserve)

    if profile == "max":
        ctx = 4096 if ceiling >= 3500 else 2048
        idle = 900
    elif profile == "balanced":
        ctx = 2048
        idle = 600
    else:
        ctx = 1024
        idle = 300

    # Measured in Step 1: discrete CUDA warrants full offload; integrated Vulkan (Iris Xe)
    # is faster on prompt prefill but slower on decode, so `auto` defaults to CPU decode unless
    # the user explicitly sets gpu = "vulkan".
    if gpu_mode == "cuda" or (gpu_mode == "auto" and hw.has_cuda):
        gpu_backend, gpu_layers = "cuda", 99
    elif gpu_mode == "vulkan" and hw.has_vulkan:
        gpu_backend, gpu_layers = "vulkan", 99
    else:
        gpu_backend, gpu_layers = "cpu", 0

    cache_dir = Path(cfg["cache_dir"]).expanduser() if cfg["cache_dir"] else config.CACHE
    return Budget(
        profile=profile,
        threads=threads,
        ram_ceiling_mb=ceiling,
        context_tokens=ctx,
        gpu_backend=gpu_backend,
        gpu_layers=gpu_layers,
        idle_unload_seconds=idle,
        cache_dir=cache_dir,
    )


def _pid_alive(pid: int | None) -> bool:
    if pid is None or pid <= 0:
        return True  # logical/in-process slot without an external PID
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _stop_pid(pid: int | None) -> None:
    if pid is None or pid <= 0:
        return
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass


class SlotManager:
    """Tracks resident heavy models and evicts older ones before crossing `ram_ceiling_mb`."""

    def __init__(self, ram_ceiling_mb: int, path: Path | None = None) -> None:
        self.ram_ceiling_mb = ram_ceiling_mb
        self.path = path or config.SLOTS

    def _load(self) -> list[Slot]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        slots = [Slot(**item) for item in raw if isinstance(item, dict) and "name" in item]
        live = [s for s in slots if _pid_alive(s.pid)]
        if len(live) != len(slots):
            self._save(live)
        return live

    def _save(self, slots: list[Slot]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(s) for s in slots], indent=2), encoding="utf-8")

    def active(self) -> list[Slot]:
        return self._load()

    def used_mb(self) -> int:
        return sum(s.est_ram_mb for s in self._load())

    def acquire(
        self,
        name: str,
        est_ram_mb: int,
        pid: int | None = None,
        exclusive: bool = False,
        on_evict: Callable[[Slot], None] | None = None,
    ) -> list[str]:
        """Register `name`, evicting oldest resident slots as needed to stay within ceiling."""
        slots = [s for s in self._load() if s.name != name]
        slots.sort(key=lambda s: s.started_at)
        evicted: list[str] = []

        def evict(slot: Slot) -> None:
            if on_evict is not None:
                on_evict(slot)
            else:
                _stop_pid(slot.pid)
            evicted.append(slot.name)

        kept: list[Slot] = []
        for slot in slots:
            if exclusive or slot.exclusive:
                evict(slot)
            else:
                kept.append(slot)

        while kept and (sum(s.est_ram_mb for s in kept) + est_ram_mb > self.ram_ceiling_mb):
            evict(kept.pop(0))

        kept.append(Slot(name=name, est_ram_mb=est_ram_mb, pid=pid, exclusive=exclusive, started_at=time.time()))
        self._save(kept)
        return evicted

    def release(self, name: str) -> bool:
        slots = self._load()
        kept = [s for s in slots if s.name != name]
        if len(kept) == len(slots):
            return False
        self._save(kept)
        return True
