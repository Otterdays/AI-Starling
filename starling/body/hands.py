"""Hands: mouse and keyboard at human speed, and easy for a human to take back."""

from __future__ import annotations

import math
import random

from pynput import mouse

from starling import halt
from starling.body.keys import NAMED, Keyboard

GRAB_PIXELS = 24  # further than this from where he put the cursor means you moved it
ALIASES = {
    "control": "ctrl", "return": "enter", "escape": "esc", "del": "delete", "win": "super",
    "windows": "super", "cmd": "super", "page down": "pagedown", "page up": "pageup", "spacebar": "space",
}  # fmt: skip
BUTTONS = {"left": mouse.Button.left, "right": mouse.Button.right, "middle": mouse.Button.middle}


def parse_keys(text: str) -> list[str] | None:
    """'Ctrl + Shift + T' -> ['ctrl', 'shift', 't'], or None if any key is unknown."""
    names = []
    for part in text.lower().replace(" and ", "+").split("+"):
        part = part.strip()
        name = ALIASES.get(part, part)
        if name not in NAMED and len(name) != 1:
            return None
        names.append(name)
    return names or None


class Hands:
    def __init__(self, settings: dict, area: dict, corner_stop: bool = True) -> None:
        self.glide_seconds = settings["glide_seconds"]
        self.key_seconds = settings["key_seconds"]
        self.left, self.top = area["left"], area["top"]
        self.right, self.bottom = self.left + area["width"] - 1, self.top + area["height"] - 1
        self.corner_stop = corner_stop
        self._mouse = mouse.Controller()
        self._keys = Keyboard()

    def where(self) -> tuple[int, int]:
        x, y = self._mouse.position
        return int(x), int(y)

    def move(self, x: float, y: float) -> None:
        """Ease along a slight arc. Stops if you move the mouse yourself."""
        x, y = self._inside(x, y)
        start_x, start_y = self.where()
        self._check_corner(start_x, start_y)
        distance = math.hypot(x - start_x, y - start_y)
        if distance < 1:
            return
        low, high = self.glide_seconds
        seconds = low + (high - low) * min(1.0, distance / 1600) * random.uniform(0.8, 1.2)
        steps = max(2, int(seconds / 0.012))
        bow = random.uniform(-0.06, 0.06) * distance
        normal_x, normal_y = -(y - start_y) / distance, (x - start_x) / distance
        at = (start_x, start_y)
        for i in range(1, steps + 1):
            t = i / steps
            ease = t * t * (3 - 2 * t)
            arc = math.sin(math.pi * ease) * bow
            self._check_grab(at)  # again, so a late grab is never overwritten
            at = self._inside(
                start_x + (x - start_x) * ease + normal_x * arc,
                start_y + (y - start_y) * ease + normal_y * arc,
            )
            self._mouse.position = at
            halt.pause(seconds / steps)
            self._check_grab(at)

    def click(self, button: str = "left", count: int = 1) -> None:
        self._check_corner(*self.where())
        halt.pause(random.uniform(0.06, 0.16))
        self._mouse.click(BUTTONS[button], count)
        halt.pause(random.uniform(0.08, 0.2))

    def drag(self, x: float, y: float) -> None:
        halt.check()
        self._mouse.press(mouse.Button.left)
        try:
            halt.pause(0.08)
            self.move(x, y)
            halt.pause(0.08)
        finally:
            self._mouse.release(mouse.Button.left)

    def scroll(self, notches: int) -> None:
        """Positive scrolls up, one notch at a time."""
        for _ in range(abs(notches)):
            halt.check()
            self._mouse.scroll(0, 1 if notches > 0 else -1)
            halt.pause(random.uniform(0.03, 0.08))

    def type(self, text: str) -> None:
        for char in text:
            halt.pause(random.uniform(*self.key_seconds))
            if char == "\n":
                self.press(["enter"])
            else:
                self._keys.type(char)

    def press(self, names: list[str]) -> None:
        """Hold every key in order, then let go in reverse, even if halted midway."""
        halt.check()
        held = []
        try:
            for name in names:
                self._keys.press(name)
                held.append(name)
                halt.pause(0.02)
        finally:
            for name in reversed(held):
                self._keys.release(name)
        halt.pause(random.uniform(0.05, 0.12))

    def _inside(self, x: float, y: float) -> tuple[int, int]:
        return min(max(round(x), self.left), self.right), min(max(round(y), self.top), self.bottom)

    def _check_grab(self, expected: tuple[int, int]) -> None:
        """Halt if the cursor is not where he last put it."""
        now = self.where()
        if math.hypot(now[0] - expected[0], now[1] - expected[1]) > GRAB_PIXELS:
            halt.halt("you took the mouse")
        halt.check()

    def _check_corner(self, x: int, y: int) -> None:
        if self.corner_stop and x in (self.left, self.right) and y in (self.top, self.bottom):
            halt.halt("mouse in a screen corner")
            halt.check()
