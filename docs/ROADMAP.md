# Roadmap

Nothing here is built. Items marked **wanted** were asked for; the design is a proposal.

## Companion: chat, memory, voice (wanted)

Make him feel like a someone, along the lines of Samantha in *Her*. He keeps the name Starling.

- Conversation through any OpenAI-compatible endpoint
- Long-term memory stored on the user's computer, readable and erasable
- A spoken voice, and a summon word that brings him forward and listens
- Actions he proposes must pass the existing grammar and risk check

**Open decision:** which language model. A hosted one is far better but sends conversations
and memories to a provider. A local one on an 8 GB laptop without a GPU is small and slow.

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
