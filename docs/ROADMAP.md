# Roadmap

Nothing here is built. Items marked **wanted** were asked for; the design is a proposal.

## Companion: chat, memory, voice (wanted)

Make him feel like a someone, along the lines of Jarvis or Samantha in *Her*. He keeps the name Starling.

**Direction:** local-first, using a Strata-inspired tiered resource strategy (CPU topology + integrated
GPU where faster + bounded RAM + NVMe `mmap` and speculative drafting) with a `[resources]` profile
dial (`max` -> `balanced` -> `eco`) so we start at full safe throttle and dial back as we find
efficiencies. Users can still point `[companion]` at any remote OpenAI-compatible endpoint if they want.

See [LOCAL_COMPANION_PLAN.md](LOCAL_COMPANION_PLAN.md) for the full 5-step execution plan:

1. **Hardware probe & local inference benchmark** (`llama.cpp` CPU AVX2 vs Vulkan iGPU, P-core threading, speculative drafting)
2. **Resource governor & exclusive model slots** (`[resources]` profiles; avoid stacking Laya and the LLM in 8 GB RAM)
3. **Local companion brain, action bridge & memory** (managed `127.0.0.1` server, readable/erasable `~/.starling/memory/`, actions routed through existing `Plan` + risk check + `halt`)
4. **Local voice out & conversational loop** (offline TTS paired with `ears.py`, interruptible by `halt`)
5. **Local vision goals, Wayland hands & action planning** (`cortex.py` on the local engine, Wayland desktop portals)

## Murmur: our own portable action planner (wanted; design not approved)

An idea taken from [Next-Concept Modeling](https://github.com/HazyResearch/ncm) (MIT): encode a
sequence at several resolutions, then predict it coarse to fine, each level in one pass.

Applied to actions: predict the next 2 seconds of mouse and keys (40 ticks), rough movement
first, exact presses last, in place of one tick at a time. Meant as a separate package any
app can use to record, learn and play.

- **Why:** compounding drift is his measured weak spot.
- **Prior work:** [CARP](https://arxiv.org/abs/2412.06782) already does coarse-to-fine action
  prediction for robots. This would be a desktop version, not a new method.
- **Fair test:** same data and games, several seeds, against both the current network and
  plain action chunking (predict the next N ticks directly). If plain chunking does as well,
  the multi-level machinery is not worth keeping.
- **Unknown:** whether it trains well on a CPU, and how much data the action tokenizer needs.

### What was checked about NCM itself

- The TinyStories model (89M-parameter generator) runs on a laptop CPU: 128 tokens in about
  1 second with 8 threads, about 1.3 GB of memory.
- The released models cover stories, open text, summaries, translation and sudoku. None is a
  chat model, so NCM does not replace the conversation model above.
- The published 9 to 31x speedup is against diffusion baselines on an H100.

## Smaller items

- Put the catch teacher, coach and scoring script in `tools/` so results reproduce
- Hold out a recording during `train` and report it
- Measure and correct the recording delay
- Wayland support through desktop portals
