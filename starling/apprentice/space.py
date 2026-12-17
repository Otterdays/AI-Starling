"""What a learned skill sees and does. Recorder, brain and player must agree on this."""

from __future__ import annotations

import re
from pathlib import Path

from starling import config

FRAME_W, FRAME_H = 128, 72  # the downscaled screen a skill sees
FPS = 20  # decisions per second
KEYS = ["w", "a", "s", "d", "space", "shift", "ctrl", "e", "q",
        "1", "2", "3", "4", "5", "6", "7", "8", "9"]  # fmt: skip
MOUSE_BINS = [-60, -25, -8, -2, 0, 2, 8, 25, 60]  # look movement per tick, in pixels
STOP_KEY = "f8"
TAKEOVER_KEY = "f9"


def skill_dir(name: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", name):
        raise SystemExit(f"Skill names use a-z, 0-9, - and _ (got {name!r})")
    return config.SKILLS / name


def brain_file(name: str) -> Path:
    return skill_dir(name) / "brain.pt"


def learned() -> list[str]:
    """Skills with a trained brain, ready to perform."""
    return sorted(p.parent.name for p in config.SKILLS.glob("*/brain.pt"))


def quantize(value: float) -> int:
    return min(range(len(MOUSE_BINS)), key=lambda i: abs(value - MOUSE_BINS[i]))
