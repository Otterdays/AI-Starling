import pytest

from starling import config, resources
from starling.resources import Hardware, SlotManager


def _laptop_hw() -> Hardware:
    return Hardware(
        physical_cores=12,
        logical_cpus=16,
        p_physical_cores=4,
        e_physical_cores=8,
        ram_total_mb=7655,
        ram_available_mb=2500,
        has_cuda=False,
        has_vulkan=True,
    )


def _workstation_hw() -> Hardware:
    return Hardware(
        physical_cores=16,
        logical_cpus=32,
        p_physical_cores=16,
        e_physical_cores=0,
        ram_total_mb=32768,
        ram_available_mb=24000,
        has_cuda=True,
        has_vulkan=True,
    )


def _settings(**overrides) -> dict:
    loaded = config.load()
    loaded["resources"].update(overrides)
    return loaded


def test_profiles_scale_threads_ram_and_context():
    hw = _laptop_hw()
    b_max = resources.plan(_settings(profile="max"), hw)
    b_bal = resources.plan(_settings(profile="balanced"), hw)
    b_eco = resources.plan(_settings(profile="eco"), hw)

    assert b_max.threads == 12
    assert b_bal.threads == 8
    assert b_eco.threads == 4

    assert b_max.ram_ceiling_mb > b_bal.ram_ceiling_mb > b_eco.ram_ceiling_mb >= 1024
    assert b_max.ram_ceiling_mb <= hw.ram_total_mb - 1536
    assert b_max.context_tokens > b_bal.context_tokens > b_eco.context_tokens
    assert b_max.idle_unload_seconds > b_bal.idle_unload_seconds > b_eco.idle_unload_seconds


def test_gpu_policy_prefers_cpu_on_integrated_vulkan_and_cuda_on_discrete():
    b_auto_igpu = resources.plan(_settings(gpu="auto"), _laptop_hw())
    assert b_auto_igpu.gpu_backend == "cpu" and b_auto_igpu.gpu_layers == 0

    b_opt_vulkan = resources.plan(_settings(gpu="vulkan"), _laptop_hw())
    assert b_opt_vulkan.gpu_backend == "vulkan" and b_opt_vulkan.gpu_layers == 99

    b_auto_cuda = resources.plan(_settings(gpu="auto"), _workstation_hw())
    assert b_auto_cuda.gpu_backend == "cuda" and b_auto_cuda.gpu_layers == 99
    assert b_auto_cuda.llama_args() == ["-t", "16", "-ngl", "99", "-c", "4096"]


def test_explicit_overrides_and_invalid_values(tmp_path):
    custom = resources.plan(
        _settings(threads=6, ram_ceiling_mb=3200, cache_dir=str(tmp_path / "nvme")),
        _laptop_hw(),
    )
    assert custom.threads == 6
    assert custom.ram_ceiling_mb == 3200
    assert custom.cache_dir == tmp_path / "nvme"

    with pytest.raises(ValueError, match="profile"):
        resources.plan(_settings(profile="turbo"), _laptop_hw())
    with pytest.raises(ValueError, match="gpu"):
        resources.plan(_settings(gpu="tpu"), _laptop_hw())


def test_slot_manager_coexists_under_ceiling_and_evicts_oldest_over_ceiling(tmp_path):
    mgr = SlotManager(ram_ceiling_mb=4600, path=tmp_path / "slots.json")
    stopped: list[str] = []

    assert mgr.acquire("companion", 2200, on_evict=lambda s: stopped.append(s.name)) == []
    assert mgr.acquire("ears", 400, on_evict=lambda s: stopped.append(s.name)) == []
    assert mgr.acquire("voice", 250, on_evict=lambda s: stopped.append(s.name)) == []
    assert mgr.used_mb() == 2850

    # Adding instinct (2800 MiB) would total 5650 > 4600; oldest slot ("companion") must be evicted.
    evicted = mgr.acquire("instinct", 2800, on_evict=lambda s: stopped.append(s.name))
    assert evicted == ["companion"]
    assert stopped == ["companion"]
    assert [s.name for s in mgr.active()] == ["ears", "voice", "instinct"]
    assert mgr.used_mb() == 3450


def test_slot_manager_exclusive_and_dead_pid_pruning(tmp_path):
    mgr = SlotManager(ram_ceiling_mb=8000, path=tmp_path / "slots.json")
    mgr.acquire("companion", 2200)
    mgr.acquire("ears", 400)

    evicted = mgr.acquire("vision", 3300, exclusive=True)
    assert set(evicted) == {"companion", "ears"}
    assert [s.name for s in mgr.active()] == ["vision"]

    assert mgr.release("vision") is True
    assert mgr.release("vision") is False

    # Dead PID is pruned automatically on next load.
    mgr.acquire("ghost", 2000, pid=999_999_999)
    assert mgr.active() == []
