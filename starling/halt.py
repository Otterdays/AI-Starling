"""The one stop signal. Every moving part checks it; three things can raise it.

1. The hotkey (Ctrl+Alt+X by default), from anywhere.
2. Grabbing the mouse while Starling is moving it, or pushing it into a corner.
3. "Stop" from his menu, or telling him to stop.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable

from starling.config import logger


class Halted(Exception):
    """Raised inside an action when the stop signal is up."""


_event = threading.Event()
_callbacks: list[Callable[[str], None]] = []


def halt(reason: str) -> None:
    if _event.is_set():
        return
    _event.set()
    logger().warning("halted: %s", reason)
    for callback in list(_callbacks):
        callback(reason)


def clear() -> None:
    _event.clear()


def halted() -> bool:
    return _event.is_set()


def check() -> None:
    if _event.is_set():
        raise Halted


def pause(seconds: float) -> None:
    """Sleep that ends at once, by raising, if the stop signal goes up."""
    if _event.wait(max(0.0, seconds)):
        raise Halted


def on_halt(callback: Callable[[str], None]) -> None:
    _callbacks.append(callback)


def watch_hotkey(combo: str):
    """Start the global stop hotkey. Returns the listener, or None if unavailable."""
    try:
        from pynput import keyboard

        keys = "+".join(k if len(k) == 1 else f"<{k}>" for k in combo.lower().split("+"))
        hotkey = keyboard.HotKey(keyboard.HotKey.parse(keys), lambda: halt("stop hotkey"))

        # Not pynput's GlobalHotKeys: on Windows it ignores keys sent by software, and a
        # stop from remote desktop or an on-screen keyboard has to count.
        def press(key, injected=False) -> None:
            if not _echo(injected):
                hotkey.press(_plain(listener, key))

        def release(key, injected=False) -> None:
            if not _echo(injected):
                hotkey.release(_plain(listener, key))

        listener = keyboard.Listener(on_press=press, on_release=release)
        listener.start()
        listener.wait()
        return listener
    except Exception as exc:  # no display, or the OS refused the hook
        logger().error("stop hotkey unavailable: %s", exc)
        return None


def _echo(injected: bool) -> bool:
    """On X11 pynput also reports the keys he sends himself straight back to us, ahead
    of the real events. A release echoed early would hide the combination you are
    holding. The real events still arrive, so the echo is dropped."""
    return injected and sys.platform.startswith("linux")


def _plain(listener, key):
    """The key without its modifiers. Windows reports Ctrl+X as a control code."""
    char = getattr(key, "char", None)
    if char and len(char) == 1 and 1 <= ord(char) <= 26:
        return type(key).from_char(chr(ord(char) + 96))
    return listener.canonical(key) if key is not None else key
