"""Watch you do something: small screen frames, your keys and your mouse."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np
from pynput import keyboard, mouse

from starling import halt
from starling.apprentice.space import FPS, FRAME_H, FRAME_W, KEYS, STOP_KEY, quantize, skill_dir
from starling.body.eyes import Eyes

SHIFTED = dict(zip("!@#$%^&*(", "123456789", strict=True))


def key_name(key) -> str | None:
    """'w', '1', 'space', 'f8'... whatever modifiers are held with it."""
    if isinstance(key, keyboard.KeyCode):
        char = key.char
        if not char:
            return None
        if len(char) == 1 and 1 <= ord(char) <= 26:  # Ctrl turns letters into control codes
            char = chr(ord(char) + 96)
        return SHIFTED.get(char, char.lower())
    return {"shift_l": "shift", "shift_r": "shift", "ctrl_l": "ctrl", "ctrl_r": "ctrl"}.get(key.name, key.name)


class HumanInput:
    """Live view of what your hands are doing, shared by recording and takeover.

    Events that Starling sends himself are ignored where the OS marks them.
    """

    def __init__(self) -> None:
        self.keys: set[str] = set()
        self.special: set[str] = set()
        self.left = self.right = False
        self._dx = self._dy = 0
        self._last: tuple[int, int] | None = None
        self._lock = threading.Lock()
        self._listeners = [
            keyboard.Listener(on_press=self._press, on_release=self._release),
            mouse.Listener(on_move=self._move, on_click=self._click),
        ]

    def __enter__(self) -> HumanInput:
        for listener in self._listeners:
            listener.start()
            listener.wait()
        return self

    def __exit__(self, *_) -> None:
        for listener in self._listeners:
            listener.stop()

    def _press(self, key, injected: bool = False) -> None:
        name = key_name(key)
        if name and not injected:
            with self._lock:
                (self.keys if name in KEYS else self.special).add(name)

    def _release(self, key, injected: bool = False) -> None:
        name = key_name(key)
        with self._lock:
            self.keys.discard(name)
            self.special.discard(name)

    def _move(self, x: int, y: int, injected: bool = False) -> None:
        # A game that locks the cursor can make these read near zero. If a skill
        # learns keys but never looks around, that is why.
        with self._lock:
            if self._last and not injected:
                self._dx += x - self._last[0]
                self._dy += y - self._last[1]
            self._last = (x, y)

    def _click(self, x: int, y: int, button, pressed: bool, injected: bool = False) -> None:
        if injected and pressed:
            return
        with self._lock:
            if button == mouse.Button.left:
                self.left = pressed
            elif button == mouse.Button.right:
                self.right = pressed

    def snapshot(self) -> tuple[np.ndarray, int, int, int, int]:
        """(held keys, look x bin, look y bin, left, right), then reset the look."""
        with self._lock:
            held = np.array([k in self.keys for k in KEYS], dtype=np.uint8)
            look = quantize(self._dx), quantize(self._dy)
            self._dx = self._dy = 0
            return held, *look, int(self.left), int(self.right)


def save_session(name: str, frames: list, actions: list, tag: str) -> Path | None:
    if not frames:
        return None
    folder = skill_dir(name)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{tag}_{time.time_ns() // 1_000_000}.npz"
    keys, mx, my, lmb, rmb = zip(*actions, strict=True)
    np.savez_compressed(path, frames=np.stack(frames), keys=np.stack(keys),
                        mx=np.array(mx), my=np.array(my), lmb=np.array(lmb), rmb=np.array(rmb))  # fmt: skip
    return path


def record(name: str, countdown: float = 3, seconds: float | None = None) -> Path | None:
    """Record until F8, the stop hotkey, or `seconds`. Returns the saved file."""
    skill_dir(name)
    frames, actions = [], []
    with HumanInput() as you:
        halt.pause(countdown)
        eyes, began = Eyes(), time.perf_counter()
        while STOP_KEY not in you.special and not halt.halted():
            tick = time.perf_counter()
            if seconds and tick - began > seconds:
                break
            frames.append(eyes.glance(FRAME_W, FRAME_H))
            time.sleep(max(0, 1 / FPS - (time.perf_counter() - tick)))
            actions.append(you.snapshot())  # what you did while looking at that frame
        eyes.close()
    return save_session(name, frames, actions, "human")
