<div align="center">

<img src="./assets/hero-banner.png" alt="Starling, a round iridescent bird with a speckled breast, raising one wing beside his name" width="100%" />

**A desktop agent with a face, hands, a local decision model, and skills he picks up by watching you.**

[![Tests](https://img.shields.io/github/actions/workflow/status/Otterdays/AI-Starling/tests.yml?style=for-the-badge&labelColor=17123A&label=tests&logo=githubactions&logoColor=white)](https://github.com/Otterdays/AI-Starling/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2FC79A?style=for-the-badge&labelColor=17123A)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-7D6BD6?style=for-the-badge&labelColor=17123A&logo=python&logoColor=white)](https://www.python.org/)
[![Windows and Linux X11](https://img.shields.io/badge/Runs_on-Windows_%7C_Linux_X11-F7B733?style=for-the-badge&labelColor=17123A)](#requirements)

<p>
  <a href="#meet-him">Meet him</a> &nbsp;·&nbsp;
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="#talking-to-him">Talking to him</a> &nbsp;·&nbsp;
  <a href="#teaching-him">Teaching him</a> &nbsp;·&nbsp;
  <a href="#safety-and-privacy">Safety</a> &nbsp;·&nbsp;
  <a href="#how-it-works">How it works</a>
</p>

</div>

## Meet him

<img src="./assets/moods.gif" align="right" width="240" alt="Starling cycling through his idle, listening, thinking, acting and halted moods" />

Starlings are nature's mimics. One of them hears a phone ring a few times and rings like it.
This one watches your screen and your hands, then does what you did.

| Part | What he does with it |
| :--- | :--- |
| **Apprentice** | Records you doing something, trains a small network on it, then performs it. You correct him live. |
| **Face** | Lives on top of your desktop. His eyes follow the cursor and his speckles show what he is doing. |
| **Hands** | Moves the mouse in eased arcs, types at human speed, opens apps and web pages. |
| **Instinct** | A decision model on your own computer that reads loose phrasing and flags risky actions. |

He works without any account or API key. A vision model for multi-step goals is optional and off by default.

<br clear="right" />

## Quick start

### Requirements

- Windows, or Linux in an **Xorg** session. Wayland blocks programs from seeing the screen and pressing keys.
  Some new releases, including Ubuntu 26.10, ship Wayland only. Install an Xorg desktop such as Xfce
  (`sudo apt install xfce4 xorg`) and pick it on the login screen.
- Python 3.11 or newer.
- On Debian or Ubuntu: `sudo apt install python3-venv libxcb-cursor0`.
- For the instinct: about 3 GB of free memory and a model download of about 850 MB on first use.

### Install

Linux:

```bash
git clone https://github.com/Otterdays/AI-Starling
cd AI-Starling
python3 -m venv .venv
source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # skip if you have an NVIDIA GPU
pip install -e ".[instinct,apprentice]"
starling doctor    # says what works here, and how to fix what does not
starling           # wake him up
```

Windows (PowerShell):

```powershell
git clone https://github.com/Otterdays/AI-Starling
cd AI-Starling
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[instinct,apprentice]"
starling doctor
starling
```

`pip install -e .` alone gives you the face, hands and typed commands without the large downloads.

<details>
<summary><strong>Voice control</strong></summary>

Install with `pip install -e ".[ears]"` (on Linux, install `portaudio19-dev` first), then set
`enabled = true` under `[ears]` in `starling config`. Say "Starling, open the browser."
Speech is transcribed on your computer unless you choose `engine = "google"`.

</details>

## Talking to him

Click him and type, or use the terminal:

```bash
starling do "open the calculator"
starling do "open the editor then type hello then press ctrl+s"
starling do "scroll down 3"
starling do "take a screenshot"
```

| Say | He does |
| :--- | :--- |
| `open firefox`, `open youtube` | Opens an installed app or a web page |
| `type see you at noon` | Types exactly that |
| `press ctrl+shift+t`, `copy`, `save`, `undo` | Presses keys |
| `scroll up 3` | Scrolls |
| `click`, `double click 400, 300` | Clicks where the mouse is, or at a point |
| `take a screenshot` | Saves one under `~/.starling/screenshots` |
| `play mining` | Performs a skill you taught him |
| `stop` | Lets go of everything |

Phrase it another way and the instinct works out which of these you meant. If it is not sure enough,
he asks instead of guessing. It is a small model and it does miss; the phrases above never go through it.

The instinct is also a tool of its own, with a web page at `http://127.0.0.1:8765` and a
Jev-compatible `POST /v1/systemone` endpoint:

```bash
starling instinct start
starling judge "We were billed twice. Refund it today or we cancel." \
  --yes "Is this a refund request?" \
  --pick "Which team?" billing technical other \
  --score "How urgent is this?" low medium high
```

## Teaching him

```bash
starling teach catch    # do the thing yourself; F8 saves
starling train catch    # he learns from every recording of it
starling play catch     # he does it; hold F9 to take over, F8 to stop
```

What you do while holding **F9** is saved as a correction and counts three times as much in the next
`train`. Repeat `play` and `train` until he has it. If he stops improving, `starling train catch --grow 384`
widens his memory without changing anything he already does.

The repo includes a tiny game to practice on:

```bash
python examples/catch.py
```

Measured on that game, on a laptop CPU, with a script standing in for the player, each score from one
game of 36 stars he had not practiced:

| Stage | Stars caught |
| :--- | :--- |
| Untrained | 17% |
| Not moving at all | 28% |
| Trained on three minutes of play | 39% and 47% |
| After two rounds of F9 corrections | 72% and 83% |

**What to expect.** Each skill is a small network that learns one task from pictures of your screen.
It suits short, repetitive things that look the same every time. It does not understand the game, and
training without a graphics card takes minutes. Use it on your own games and your own servers. Nothing
here tries to hide from anti-cheat, and breaking a game's rules can get you banned.

## Big goals (optional)

Point him at a vision model behind an OpenAI-compatible endpoint, local or hosted, and he can work
toward a goal one step at a time:

```toml
# starling config
[cortex]
enabled = true
url = "http://127.0.0.1:11434/v1"
model = "your-vision-model"
```

```bash
starling do "goal: find the settings page and turn on dark mode"
```

He asks before every step unless you change `confirm`.

## Commands

| Command | What it does |
| :--- | :--- |
| `starling` | Puts him on your desktop (same as `starling wake`) |
| `starling config` | Creates the settings file and prints its path |
| `starling do "..."` | Carries out one command; `--yes` skips the questions |
| `starling doctor` | Checks what works on this computer |
| `starling instinct start`, `status`, `stop` | Runs the decision server |
| `starling judge TEXT` | Asks the model `--yes`, `--pick` or `--score` questions; `--json` for raw output |
| `starling play NAME` | Performs a skill; `--temp 0` is steadiest, `--seconds` sets a time limit |
| `starling skills` | Lists what he has been taught |
| `starling teach NAME` | Records you; `--seconds` sets a time limit |
| `starling train NAME` | Learns from the recordings; `--epochs` (default 30), `--grow` |

## Troubleshooting

| Problem | Fix |
| :--- | :--- |
| `doctor` fails on session or eyes | You are on Wayland. Log in to an Xorg desktop |
| Window does not open, error names `xcb-cursor0` | `sudo apt install libxcb-cursor0` |
| He will not open an app | Add your own name for it under `[apps]` in the settings |
| The model stays in memory after you quit | `starling instinct stop` (it also unloads after 15 idle minutes) |
| Something else went wrong | Read `starling.log` and `instinct.log` in `~/.starling` |

## Safety and privacy

He controls your real mouse and keyboard, so stopping him is easy:

1. **Ctrl+Alt+X** from anywhere.
2. **Grab the mouse** while he is moving it.
3. **Push the mouse into a screen corner.**

| Concern | What happens |
| :--- | :--- |
| Risky actions | Deleting, sending, buying, closing and the like need your yes |
| Shell commands | He never runs them; `open` only starts apps your system already lists |
| Recordings | Stay in `~/.starling/skills`. They contain pictures of your whole primary screen, so do not share them blindly |
| Network | Text stays on your computer. The models download once from Hugging Face |
| Screenshots sent elsewhere | Only to the vision model you configure, and only while a goal runs |

The risk check catches common cases, not every case. Watch him when something matters.

## Settings

`starling config` creates `~/.starling/config.toml` and prints its path.

| Section | Controls |
| :--- | :--- |
| `[apps]` | Your own names for things he can open |
| `[cortex]` | The optional vision model |
| `[ears]` | Voice and wake word |
| `[face]` | Size and idle tips |
| `[hands]` | Mouse and typing speed |
| `[instinct]` | Port, confidence bar, memory use |
| `[safety]` | Stop hotkey, when to ask, corner stop |

## How it works

```mermaid
flowchart LR
    you["You: click, type or speak"] --> mind{"Exact phrase?"}
    mind -- yes --> risk{"Risky?"}
    mind -- no --> instinct["Instinct: local model"] --> risk
    risk -- yes --> ask["Ask you first"] --> hands["Hands"]
    risk -- no --> hands
    watch["You, while teaching"] --> train["Train"] --> skill["Skill brain"] --> hands
    skill -. "F9 corrections" .-> train
```

```text
starling/
  apprentice/    record, train and perform skills
  body/          eyes, hands, keys, ears, opening apps
  face/          the bird and his window
  instinct/      decision model server, client and web page
  cli.py         the starling command
  config.py      settings and where things are kept
  cortex.py      optional vision-model goals
  halt.py        the one stop signal
  mind.py        words to actions
```

## Development

```bash
pip install -e ".[apprentice,dev]"
ruff check . && ruff format --check .
pytest                               # logic tests
STARLING_LIVE=1 pytest               # also uses your real mouse and keyboard
python tools/render_art.py           # redraw the README art
```

## Where he came from

Starling is three prototypes grown into one: a desktop companion with a face and hands, a local
decision server, and a gaming agent that learned by imitation.

The instinct runs [Laya](https://huggingface.co/convaiinnovations/laya), an Apache-2.0 decision model.

## License

[MIT](./LICENSE) · [Changelog](./CHANGELOG.md) · [Status](./docs/STATUS.md) · [Roadmap](./docs/ROADMAP.md)
