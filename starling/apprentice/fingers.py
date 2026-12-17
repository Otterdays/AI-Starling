"""Held keys and relative mouse movement, for skills that play in real time.

Windows uses SendInput with hardware scan codes, the path a USB keyboard takes,
because most games ignore virtual key events. Other systems use pynput.

Scope: your own games and your own servers. There is nothing here to hide from
anti-cheat, and there will not be.
"""

from __future__ import annotations

import sys

SCAN = {
    "w": 0x11, "a": 0x1E, "s": 0x1F, "d": 0x20, "space": 0x39, "shift": 0x2A, "ctrl": 0x1D, "e": 0x12,
    "q": 0x10, "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A,
}  # fmt: skip

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _MOUSE, _KEYBOARD = 0, 1
    _KEYUP, _SCANCODE, _MOVE = 0x0002, 0x0008, 0x0001
    _BUTTONS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010)}

    class _MouseInput(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]  # fmt: skip

    class _KeyInput(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]  # fmt: skip

    class _Union(ctypes.Union):
        _fields_ = [("mi", _MouseInput), ("ki", _KeyInput)]

    class _Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _Union)]

    def _send(event: _Input) -> None:
        if _user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_Input)) != 1:
            raise ctypes.WinError(ctypes.get_last_error())

    def _key(name: str, down: bool) -> None:
        flags = _SCANCODE | (0 if down else _KEYUP)
        _send(_Input(_KEYBOARD, _Union(ki=_KeyInput(0, SCAN[name], flags, 0, 0))))

    def _button(name: str, down: bool) -> None:
        _send(_Input(_MOUSE, _Union(mi=_MouseInput(0, 0, 0, _BUTTONS[name][0 if down else 1], 0, 0))))

    def _nudge(dx: int, dy: int) -> None:
        _send(_Input(_MOUSE, _Union(mi=_MouseInput(dx, dy, 0, _MOVE, 0, 0))))

else:
    from pynput import mouse

    from starling.body.keys import Keyboard

    _keys, _mouse = Keyboard(), mouse.Controller()

    def _key(name: str, down: bool) -> None:
        _keys.press(name) if down else _keys.release(name)

    def _button(name: str, down: bool) -> None:
        button = getattr(mouse.Button, name)
        _mouse.press(button) if down else _mouse.release(button)

    def _nudge(dx: int, dy: int) -> None:
        _mouse.move(dx, dy)


class Fingers:
    """Remembers what is held, so 'W is down' can be said every tick for free."""

    def __init__(self) -> None:
        self.held: set[str] = set()
        self.buttons: set[str] = set()

    def hold(self, keys: set[str], buttons: set[str]) -> None:
        for name in self.held - keys:
            _key(name, False)
        for name in keys - self.held:
            _key(name, True)
        for name in self.buttons - buttons:
            _button(name, False)
        for name in buttons - self.buttons:
            _button(name, True)
        self.held, self.buttons = set(keys), set(buttons)

    def look(self, dx: int, dy: int) -> None:
        if dx or dy:
            _nudge(dx, dy)

    def let_go(self) -> None:
        self.hold(set(), set())
