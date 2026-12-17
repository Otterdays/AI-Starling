"""Settings and the one folder where Starling keeps everything he owns.

Defaults live here. `config.toml` in STARLING_HOME (default `~/.starling`)
overrides any of them, one key at a time.
"""

from __future__ import annotations

import logging
import os
import tomllib
from pathlib import Path

HOME = Path(os.environ.get("STARLING_HOME", Path.home() / ".starling"))
CONFIG = HOME / "config.toml"
SKILLS = HOME / "skills"
SHOTS = HOME / "screenshots"
CACHE = HOME / "cache"
SLOTS = HOME / "slots.json"
LOG_FILE = HOME / "starling.log"

TEMPLATE = """\
# Starling's settings. Delete any line to go back to its default.

[safety]
stop_hotkey = "ctrl+alt+x"   # halts everything he is doing
confirm = "risky"            # "always", "risky" or "never" for commands you give him
corner_stop = true           # push the mouse into a screen corner to halt

[hands]
glide_seconds = [0.15, 0.7]  # shortest and longest mouse move
key_seconds = [0.02, 0.09]   # pause between typed characters

[instinct]
port = 8765
confidence = 0.5             # below this he asks instead of acting
idle_unload_seconds = 900    # give the model's memory back after this long unused
threads = 0                  # 0 = use [resources] profile

[ears]
enabled = false
engine = "whisper"           # "whisper" runs locally. "google" sends audio to Google.
whisper_model = "tiny.en"
wake_word = "starling"

[cortex]
enabled = false              # multi-step goals with a vision model you choose
url = "http://127.0.0.1:11434/v1"
model = ""
key_env = "STARLING_CORTEX_KEY"
max_steps = 12
confirm = "always"           # he asks before every step unless you change this

[face]
idle_tips = true
scale = 1.0

[resources]
profile = "max"              # "max", "balanced" or "eco"
ram_ceiling_mb = 0           # 0 = auto from system RAM, leaving headroom for the OS
threads = 0                  # 0 = auto from CPU topology and profile
gpu = "auto"                 # "auto", "cpu", "vulkan" or "cuda"
cache_dir = ""               # blank = ~/.starling/cache (NVMe/disk tier)

[apps]                       # extra names he can open, e.g. notes = "obsidian"
"""

DEFAULTS = tomllib.loads(TEMPLATE)


def load(path: Path | None = None) -> dict:
    """Defaults with the user's file merged on top. Unknown keys are an error."""
    path = path or CONFIG
    merged = {section: dict(values) for section, values in DEFAULTS.items()}
    if not path.exists():
        return merged
    for section, values in tomllib.loads(path.read_text(encoding="utf-8")).items():
        if section not in merged or not isinstance(values, dict):
            raise SystemExit(f"{path}: unknown section [{section}]")
        unknown = set(values) - set(DEFAULTS[section])
        if unknown and section != "apps":
            raise SystemExit(f"{path}: unknown setting {section}.{sorted(unknown)[0]}")
        merged[section].update(values)
    return merged


def write_template() -> Path:
    HOME.mkdir(parents=True, exist_ok=True)
    if not CONFIG.exists():
        CONFIG.write_text(TEMPLATE, encoding="utf-8")
    return CONFIG


def install_hint(extra: str) -> str:
    return f'pip install "ai-starling[{extra}] @ git+https://github.com/Otterdays/AI-Starling"'


def logger() -> logging.Logger:
    log = logging.getLogger("starling")
    if not log.handlers:
        HOME.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
    return log
