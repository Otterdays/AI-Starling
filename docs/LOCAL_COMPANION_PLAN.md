# Local Companion Plan

How to turn Starling into a local conversational agent (chat, memory, voice, and desktop actions)
that uses every available hardware resource on a constrained laptop first, then dials back cleanly
as we find efficiencies.

Nothing in this plan is built yet. Work through the steps in order and record real measurements in
[STATUS.md](STATUS.md) before locking in defaults.

## Design Philosophy: Strata-Style Resource Tiering

Inspired by [Niko1221/Strata](https://github.com/Niko1221/Strata), Starling should treat the whole
machine as one compute pool rather than leaving chips idle:

- **Why not Strata directly:** Strata's Intel SYCL backend targets discrete Intel Arc A/B cards and
  explicitly excludes integrated Intel UHD/Iris GPUs (`TROUBLESHOOTING.md`, `CAPABILITIES.md`). Its
  supported models also require 16–64+ GB RAM plus discrete/Apple GPU memory.
- **What we adopt from Strata:**
  1. **Use every tier available:** integrated GPU (Vulkan/OpenCL where faster), multi-core CPU with
     topology-aware threading (P-cores vs E-cores), system RAM with an explicit ceiling, and fast
     NVMe storage (`mmap` weights and cached KV/prompt state).
  2. **Guess, then check:** speculative decoding (`--model-draft` or prompt lookup) to speed up
     token generation without changing output quality.
  3. **Aggressive by default, throttleable later:** ship a resource profile dial (`max` -> `balanced`
     -> `eco`). Start at `max` so Starling gets all safe headroom; ease off once we measure what
     each workload actually needs.
  4. **Never claim a speedup without measuring it** on the target machine.

### Reference Target Hardware

Decisions here are grounded against a constrained laptop class (not hardcoded to it—always detect
hardware dynamically at runtime):

- **CPU:** 12-core / 16-thread hybrid x86-64 (4 P-cores + 8 E-cores, AVX2/FMA/F16C, no AVX-512)
- **GPU:** Integrated Intel Iris Xe (shared system RAM, no dedicated VRAM)
- **RAM:** ~7.5–8 GiB total (OS + user apps already consume several GiB; swap sits on NVMe)
- **Storage:** Fast NVMe SSD with large free capacity (cold tier for weights, caches, and memory)
- **OS:** Linux (including Wayland-only desktops) and Windows

Because RAM is the tightest ceiling (~4–5 GiB usable when active, often less with a browser open),
**exclusive model residency** matters more than raw peak flops: running Laya (~3 GiB) and a local
LLM (~3–4 GiB) simultaneously will thrash swap and stall the machine.

---

## Step-by-Step Plan

### Step 1: Hardware Probe & Inference Benchmark

**Goal:** Measure what actually runs fast on this machine before writing integration code.

1. Add a small probe/benchmark script under `tools/` (or extend `starling doctor`) that detects:
   - Physical vs logical cores, hybrid P-core / E-core topology (`lscpu` / frequency groups on Linux)
   - Total and currently available RAM, swap, and free disk space
   - Available GPU accelerators (CUDA, ROCm/HIP, Vulkan / Intel Iris Xe, Metal)
2. Test `llama-server` / `llama-bench` (`llama.cpp`) across:
   - **CPU-only (AVX2):** compare P-cores only vs physical cores vs all logical threads
   - **Vulkan iGPU offload (Intel Iris Xe):** prompt prefill and layer offload vs CPU-only
   - **Speculative decoding:** tiny draft model (`~0.5B`) or prompt lookup against a 3B–4B main model
   - **Candidate models fitting a <= 4 GiB resident budget:** e.g. quantized `Q4_K_M` 3B–4B dense
     models vs small sparse MoE models `mmap`'d from NVMe
3. Record prompt tok/s, decode tok/s, peak RSS, and swap delta in [STATUS.md](STATUS.md).

**Exit criteria:** Measured numbers on disk choosing the default engine backend, thread policy,
speculative-draft setting, and recommended starter model pack.

---

### Step 2: Resource Governor & Exclusive Model Slots

**Goal:** Give Starling a single place that owns hardware budgets, "gas pedal" profiles, and model
co-residency so he can push hard without freezing the OS.

1. Add `[resources]` to [starling/config.py](../starling/config.py):
   - `profile = "max"` (`"max"`, `"balanced"`, or `"eco"`)
   - `ram_ceiling_mb = 0` (`0` = auto: leave a safe OS reserve, never force heavy swap thrash)
   - `threads = 0` (`0` = auto from hardware probe and profile)
   - `gpu = "auto"` (`"auto"`, `"vulkan"`, `"cuda"`, `"cpu"`)
   - `cache_dir` under `~/.starling/cache` (NVMe tier for KV checkpoints and downloaded packs)
2. Create `starling/resources.py` to compute concrete runtime limits (threads, affinity, GPU layers,
   context cap, memory budget) from detected hardware + `profile`.
3. Add a **model slot coordinator** so heavy local models do not stack in RAM:
   - When the Companion LLM is active, Laya (`instinct`) stays unloaded (or is stopped first) so
     Starling reclaims ~3 GiB RAM immediately.
   - Idle unloading returns RAM to the OS automatically after configurable inactivity.
   - Use `[resources]` limits consistently across `instinct`, `companion`, `cortex`, and
     `apprentice` training/playback.

**Exit criteria:** Unit tests for profile calculation and slot coordination (`pytest`), plus a live
check verifying RAM stays inside the ceiling under `max`, `balanced`, and `eco`.

---

### Step 3: Local Companion Brain, Action Bridge & Memory

**Goal:** Give Starling real conversation, persistent local memory, and safe desktop actions—all
running locally on `127.0.0.1`.

1. **Managed local engine (`starling/companion/server.py`):**
   - Start, health-check, and idle-unload `llama-server` on `127.0.0.1` using settings from
     `starling/resources.py` (same process-isolation pattern as `starling/instinct/server.py`).
   - Expose OpenAI-compatible `/v1/chat/completions` so users can also point `[companion]` at any
     other local or hosted OpenAI-compatible server if they choose.
2. **Conversation + safe action bridge (`starling/companion/chat.py`, `starling/mind.py`):**
   - Route loose conversation through Companion when `[companion] enabled = true`.
   - When Companion proposes a computer action, parse and validate it into a `starling.mind.Plan`
     and pass it through the **exact same** `Mind.risky()`, `Mind.allowed()`, and `halt.check()`
     path as typed commands. Never execute shell strings from model output.
   - Support both CLI (`starling chat`) and the floating face window ([starling/face/window.py](../starling/face/window.py)).
3. **Local long-term memory (`starling/companion/memory.py`):**
   - Store memories under `~/.starling/memory/` in plain, human-readable, erasable files (Markdown
     or SQLite with plain-text export).
   - Retrieve only relevant memories per turn to keep context compact and fast on CPU.
   - Add CLI commands to inspect, search, and forget memories (`starling memory list|forget|clear`).

**Exit criteria:** Offline conversation works end to end in terminal and face window; memory
persists across restarts and can be wiped cleanly; every proposed action is tested against risk
rules and `halt` in `pytest`.

---

### Step 4: Local Voice Out & Conversational Loop

**Goal:** Complete the two-way spoken loop (`ears` in, `voice` out) offline.

1. Benchmark local CPU TTS options (e.g., **Piper** or **Kokoro-82M**) for time-to-first-audio,
   real-time factor, and RSS on CPU. Pick the lightest one that sounds natural.
2. Add `starling/body/voice.py` with interruptible playback tied directly to `starling/halt.py`
   (triggering the stop signal or speaking a barge-in cuts audio immediately).
3. Wire [starling/body/ears.py](../starling/body/ears.py) (wake word + local `faster-whisper`) ->
   Companion brain -> `voice.py`, respecting `[resources]` so Whisper + TTS + LLM fit in RAM.
4. Confirm chat, memory, and voice work on **Wayland** today without requiring X11 input hooks.

**Exit criteria:** Verified local wake-word -> reply -> spoken audio loop with measured latency and
RAM footprint; `Ctrl+Alt+X` / `halt` cuts speech cleanly.

---

### Step 5: Local Vision Goals, Wayland Hands & Action Planning

**Goal:** Bring full desktop agency up to parity with the Companion brain.

1. **Local vision for [starling/cortex.py](../starling/cortex.py):** Point `cortex` at the managed
   local engine (using a vision-capable GGUF / `mmproj` loaded via the slot coordinator and NVMe
   `mmap`), keeping step confirmation enabled by default.
2. **Wayland desktop control:** Investigate XDG Desktop Portal (ScreenCast + RemoteDesktop) so
   `body/eyes.py` and `body/hands.py` work natively on Wayland-only Linux releases without requiring
   an Xorg session.
3. **Skill learning improvements:** Add the missing `tools/` benchmark/coach scripts for
   `examples/catch.py` and a validation split in `train.py` before testing `Murmur` (see
   [ROADMAP.md](ROADMAP.md)).

**Exit criteria:** Each sub-item verified independently with reproducible tests and measurements in
[STATUS.md](STATUS.md).

---

## Invariants (Do Not Break)

These mirror [AGENTS.md](../AGENTS.md) and apply to every step above:

- **No shell execution from model or user text.** Actions go through `Plan` and `body/apps.py`.
- **Every action and audio path checks `halt.py`.** Keys, mouse buttons, and speech stop cleanly.
- **Local and offline by default.** Nothing phones home unless the user explicitly configures a
  remote endpoint or cloud STT.
- **Respect the RAM ceiling.** Never silently stack multiple multi-GB models on an 8 GiB machine.
- **Measure before claiming.** Update [STATUS.md](STATUS.md) with actual hardware, settings, and
  measured numbers for every new backend, model, or optimization.
