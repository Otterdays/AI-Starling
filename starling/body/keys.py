"""One keyboard, pressed the way a real one is.

On X11, pynput delivers letters as synthetic window messages that terminals,
browsers and games may ignore. Naming the key by its keysym makes it go through
XTest instead, which no program can tell from hardware. Characters the layout
cannot produce still fall back to pynput's own method.
"""

from __future__ import annotations

import functools
import sys

from pynput import keyboard

Key, KeyCode = keyboard.Key, keyboard.KeyCode
NAMED = {
    "alt": Key.alt, "backspace": Key.backspace, "ctrl": Key.ctrl, "delete": Key.delete, "down": Key.down,
    "end": Key.end, "enter": Key.enter, "esc": Key.esc, "home": Key.home, "left": Key.left,
    "pagedown": Key.page_down, "pageup": Key.page_up, "right": Key.right, "shift": Key.shift,
    "space": Key.space, "super": Key.cmd, "tab": Key.tab, "up": Key.up,
    **{f"f{n}": getattr(Key, f"f{n}") for n in range(1, 13)},
}  # fmt: skip


@functools.cache
def _layout(char: str) -> tuple[KeyCode, bool] | None:
    """(key, needs shift) on this X11 keyboard layout, or None."""
    if sys.platform == "win32" or sys.platform == "darwin":
        return None
    from Xlib.display import Display

    keysym = ord(char) if ord(char) < 0x100 else 0x01000000 | ord(char)
    display = Display()
    try:
        keycode = display.keysym_to_keycode(keysym)
        if keycode:
            for level in (0, 1):
                if display.keycode_to_keysym(keycode, level) == keysym:
                    return KeyCode.from_vk(keysym), level == 1
    finally:
        display.close()
    return None


class Keyboard:
    def __init__(self) -> None:
        self._keys = keyboard.Controller()

    def press(self, name: str) -> None:
        self._keys.press(self._find(name))

    def release(self, name: str) -> None:
        self._keys.release(self._find(name))

    def type(self, char: str) -> None:
        found = _layout(char)
        if not found:
            self._keys.type(char)
        elif found[1]:
            with self._keys.pressed(Key.shift):
                self._keys.tap(found[0])
        else:
            self._keys.tap(found[0])

    @staticmethod
    def _find(name: str):
        found = NAMED.get(name) or _layout(name)
        return found[0] if isinstance(found, tuple) else found or name
