"""Perform a learned skill. Hold F9 to take over; F8 or the stop hotkey ends it.

What you do while holding F9 is saved as a correction for the next `train`.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import torch

from starling import halt
from starling.apprentice.brain import load
from starling.apprentice.fingers import Fingers
from starling.apprentice.recorder import HumanInput, save_session
from starling.apprentice.space import (
    FPS,
    FRAME_H,
    FRAME_W,
    KEYS,
    MOUSE_BINS,
    STOP_KEY,
    TAKEOVER_KEY,
    brain_file,
)
from starling.body.eyes import Eyes

SUBSTEPS = 5  # a look is spread over this many small moves


def decide(out: dict[str, torch.Tensor], temp: float) -> tuple[set[str], int, int, set[str]]:
    """Sample one tick of action. `temp` 0 always takes the likeliest choice."""
    last = {name: values[0, -1] for name, values in out.items()}
    if temp <= 0:
        pressed = last["keys"] > 0
        look = [last[axis].argmax() for axis in ("mx", "my")]
    else:
        pressed = torch.rand(len(KEYS)) < torch.sigmoid(last["keys"] / temp)
        look = [torch.multinomial(torch.softmax(last[axis] / temp, -1), 1) for axis in ("mx", "my")]
    keys = {name for name, down in zip(KEYS, pressed.tolist(), strict=True) if down}
    buttons = {name for name, value in zip(("left", "right"), last["btn"].tolist(), strict=True) if value > 0}
    return keys, MOUSE_BINS[int(look[0])], MOUSE_BINS[int(look[1])], buttons


def play(name: str, temp: float = 0.5, countdown: float = 3, seconds: float | None = None,
         say: Callable[[str], None] = print) -> int:  # fmt: skip
    """Returns how many corrected frames you gave him."""
    path = brain_file(name)
    if not path.exists():
        raise SystemExit(f"He has not learned {name!r} yet. Try: starling teach {name}")
    brain = load(path).eval()
    fingers, state = Fingers(), None
    frames, actions = [], []
    with HumanInput() as you:
        say(f"Starting {name}. Hold F9 to take over, F8 to stop.")
        halt.pause(countdown)
        eyes, began = Eyes(), time.perf_counter()
        try:
            while STOP_KEY not in you.special and not halt.halted():
                tick = time.perf_counter()
                if seconds and tick - began > seconds:
                    break
                frame = eyes.glance(FRAME_W, FRAME_H)
                with torch.inference_mode():  # memory keeps flowing during takeover too
                    out, state = brain(torch.as_tensor(frame)[None, None], state)
                dx = dy = 0
                taking_over = TAKEOVER_KEY in you.special
                if taking_over:
                    fingers.let_go()
                else:
                    keys, dx, dy, buttons = decide(out, temp)
                    fingers.hold(keys, buttons)
                for i in range(SUBSTEPS):
                    fingers.look(
                        round(dx * (i + 1) / SUBSTEPS) - round(dx * i / SUBSTEPS),
                        round(dy * (i + 1) / SUBSTEPS) - round(dy * i / SUBSTEPS),
                    )
                    time.sleep(max(0, 1 / FPS - (time.perf_counter() - tick)) / (SUBSTEPS - i))
                did = you.snapshot()
                if taking_over:
                    frames.append(frame)
                    actions.append(did)
        finally:
            fingers.let_go()
            eyes.close()
    save_session(name, frames, actions, "fix")
    return len(frames)
