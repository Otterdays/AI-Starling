# Starling: agent notes

A desktop agent: face, hands, a local decision model, and skills learned by imitation.
Read [docs/STATUS.md](docs/STATUS.md) for what is verified and where it is weak,
[docs/ROADMAP.md](docs/ROADMAP.md) for proposed work, and
[docs/LOCAL_COMPANION_PLAN.md](docs/LOCAL_COMPANION_PLAN.md) for the step-by-step plan to build
Starling's local companion brain, resource governor, memory, and voice. The README is the user guide.

## Commands

```bash
pip install -e ".[instinct,apprentice,dev]"
ruff check . && ruff format --check .
pytest                    # no real input; test_live.py is skipped
STARLING_LIVE=1 pytest    # takes over the mouse and keyboard; use a spare or virtual display
python tools/render_art.py
```

CI runs the live tests on Windows and on Linux under Xvfb, Python 3.11 and 3.13.

## Where things are

| Path | Holds |
| :--- | :--- |
| `starling/mind.py` | Words to plan to action: fixed grammar, model fallback, risk check |
| `starling/halt.py` | The one stop signal and the global hotkey |
| `starling/body/` | Screen capture, mouse, keyboard, app launching, voice input |
| `starling/apprentice/` | Recorder, network, training, playback with F9 corrections |
| `starling/instinct/` | Server and client for the Laya decision model |
| `starling/cortex.py` | Optional vision-model goal loop |
| `starling/face/` | The character painter and the desktop window |
| `examples/catch.py` | The small game used to measure learning |

## Rules

- Nothing runs a shell command built from user or model text. `body/apps.py` only opens known apps and web addresses.
- Every action path checks the stop signal. Keys and buttons are released even when halted.
- Model output is checked and turned into a `Plan`, then passes the same risk check as typed commands.
- Network use stays off by default. Voice transcribes locally unless the user picks otherwise.
- Do not claim a learning or speed improvement without a measured result on target hardware or held-out games.
- For companion, local LLM, voice, and resource-utilization work, follow [docs/LOCAL_COMPANION_PLAN.md](docs/LOCAL_COMPANION_PLAN.md) in order: benchmark before locking in defaults, and coordinate model slots so multi-GB models do not stack past available RAM.
