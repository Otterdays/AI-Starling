# Status (2026-12-17)

Version 1.0.0. Built from three earlier prototypes: a desktop companion, a local decision
server and an imitation-learning game agent.

## Verified

| What | How |
| :--- | :--- |
| Logic: grammar, risk rules, settings, goal loop, learning, stop signal | `pytest`; the goal loop uses a fake model server |
| Real mouse, keyboard, stop hotkey, screen, window | `STARLING_LIVE=1 pytest` in CI (Windows, Linux Xvfb) |
| Decision model end to end | `starling do` and `starling judge` with the real model on Linux |
| Window, speech bubble, confirm buttons | Screenshots on a virtual X display |
| Learning, record to train to play to correct | `examples/catch.py` on a virtual X display |

## Not tried

- Any person using it on Windows, or typing the README's Windows steps
- The face or voice on Wayland (screen capture and input are blocked there)
- Voice input with a real microphone
- The goal loop with a real vision model
- A real game

## Learning results

One game of 36 stars per score, on star patterns not trained on. A script played the
teacher and, through F9, the coach. Treat these as indications, not statistics.

| Stage | Stars caught |
| :--- | :--- |
| No input at all | 28% |
| After 3 minutes of demonstrations (1,236 frames x 3) | 39%, 47% |
| After two correction rounds (394 more frames) | 72%, 83% |

The 39% game and the first 47% run used sampling temperature 0.5; the corrected scores used 0.
The game behind 47% scored the same at 0. An untrained score was only taken with the old network
(17%), so it is left out.

The coaching script is not in the repository, so these cannot yet be reproduced from a clone.

The prototype's network (convolutions, average pool to 3x4, GRU) could not even memorize
eight clips of this game, although the pictures carried the answer: a rule reading star and
tray positions from the recorded frames scored F1 0.84 against the teacher's keys. Replacing
the pooling with a spatial softmax fixed it.

## Local inference benchmarks (Step 1)

Measured with `python tools/bench_local.py` using `llama.cpp` `b13435` (Ubuntu x64 Vulkan build) on an
Intel Core i5-1240P (4 P-cores / 8 E-cores, 16 logical threads, `avx2, avx_vnni, f16c, fma`),
Intel Iris Xe integrated GPU (Vulkan), 7.5 GiB RAM, NVMe SSD, Linux.

### `Qwen2.5-3B-Instruct` (`Q4_K_M`, 2.0 GiB) — `pp256` / `tg64` (2 reps)

| Case | Backend | Threads | Prompt (tok/s) | Decode (tok/s) |
| :--- | :--- | ---: | ---: | ---: |
| CPU P-cores pinned | CPU (`ngl=0`) | 4 | 131.60 | 15.28 |
| CPU P-threads pinned | CPU (`ngl=0`) | 8 | 141.55 | 15.56 |
| CPU physical cores | CPU (`ngl=0`) | 12 | 129.11 | **16.11** |
| CPU all logical | CPU (`ngl=0`) | 16 | 132.32 | 12.85 |
| Vulkan full offload (Iris Xe) | Vulkan (`ngl=99`) | 4 | **149.97** | 8.88 |

### `Qwen2.5-0.5B-Instruct` (`Q4_K_M`, 469 MiB) — `pp256` / `tg64` (2 reps)

| Case | Backend | Threads | Prompt (tok/s) | Decode (tok/s) |
| :--- | :--- | ---: | ---: | ---: |
| CPU P-cores pinned | CPU (`ngl=0`) | 4 | 768.63 | **58.65** |
| CPU P-threads pinned | CPU (`ngl=0`) | 8 | 747.30 | 48.83 |
| CPU physical cores | CPU (`ngl=0`) | 12 | 655.15 | 41.65 |
| CPU all logical | CPU (`ngl=0`) | 16 | 633.80 | 36.57 |
| Vulkan full offload (Iris Xe) | Vulkan (`ngl=99`) | 4 | **1032.68** | 33.86 |

### Speculative decoding via `llama-server` (`Qwen2.5-3B`, CPU `t=12`, 128 tokens)

| Case | Prompt (tok/s) | Decode (tok/s) |
| :--- | ---: | ---: |
| Baseline (no draft) | 40.01 | **15.70** |
| Draft `Qwen2.5-0.5B` (`td=4`) | 50.87 | 14.42 |
| `ngram-mod` (no extra RAM) | 47.75 | 15.19 |

**Takeaways for Step 2 defaults on this hardware class:**
- **CPU decode beats Iris Xe Vulkan decode** on 0.5B–3B models (16.11 vs 8.88 tok/s on 3B); Vulkan
  wins prompt prefill (+16% on 3B, +34% on 0.5B). Default `[resources]` should keep decode on CPU
  physical cores (`t = physical_cores`, never all logical threads—16 threads dropped 3B decode by 20%).
- **Skip draft-model speculative decoding for <=3B models on CPU:** the 0.5B draft model slowed 3B
  decode from 15.70 to 14.42 tok/s while adding ~470 MiB of RAM pressure.

### Resource governor profiles (Step 2) — live `llama-server` (`Qwen2.5-3B Q4_K_M`, 64-token reply)

| Profile | Threads | Context | RAM ceiling (MiB) | Startup (s) | Prompt (tok/s) | Decode (tok/s) | Peak RSS (MiB) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `max` | 12 | 4096 | 5741 | 2.36 | 42.21 | **18.01** | 332 |
| `balanced` | 8 | 2048 | 4593 | 2.42 | 42.52 | 16.91 | 260 |
| `eco` | 4 | 1024 | 3445 | 2.61 | 39.89 | 15.27 | 224 |

Verified live slot eviction under `eco` (3445 MiB ceiling): acquiring a 2600 MiB `vision` slot while
`companion` (2200 MiB) was running cleanly sent `SIGTERM` to `llama-server` (exit code 0) before
exceeding the ceiling. Peak RSS reflects anonymous/KV memory while `mmap`'d weights stay in OS page cache.

## Weak spots worth a second look

- **Timing.** In the recordings the teacher's keys match the picture best about 3 frames
  later than when they were pressed. Play adds its own delay. Nothing compensates for either.
- **Drift.** On a practiced game he reached only 61% before corrections. Errors compound.
- **No validation split.** `train` reports training loss only, which says little about play.
- **Recorder releases.** Presses marked as injected are ignored but releases are not, so on
  X11 his own echoed release could drop a key you are holding at the start of a takeover.
- **Risk check.** A word list plus a small model. Plain `press enter` is only flagged when the
  model is running or the words around it look risky. In the goal loop the words are the
  vision model's own reason, so text on screen could steer it. The loop asks before every
  step by default; `confirm = "risky"` weakens that.
- **Routing accuracy.** The decision model got 12 of 16 loose phrasings right in a small test.
  The fixed grammar covers some of the misses.
- **Dependency age.** Laya is pinned to 0.4.24; newer releases exist and are untested here.

## Fixed during the build

- The stop hotkey missed about 1 time in 10 on Linux while he was sending keys, because
  pynput echoes a process's own keys ahead of the real events (`starling/halt.py`).
- A mouse grab landing between two of his movement steps could be overwritten.
- Letters sent through pynput's default X11 path can be ignored by some programs
  (`starling/body/keys.py` sends them as hardware-level events).
