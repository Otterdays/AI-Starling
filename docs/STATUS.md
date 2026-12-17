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
