"""Ears: hear a wake word, then a command. Off by default.

`whisper` transcribes on this computer. `google` is lighter but sends every
utterance to Google, so you have to choose it yourself.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable

from starling import config


def after_wake_word(heard: str, wake_word: str) -> str | None:
    """'Hey Starling, open the browser.' -> 'open the browser.' None if not addressed."""
    found = re.search(rf"\b{re.escape(wake_word)}\b[\s,.!?:-]*(.*)", heard, re.I | re.S)
    return found[1].strip() if found else None


def transcribe(recognizer, audio, settings: dict) -> str:
    if settings["engine"] == "google":
        return recognizer.recognize_google(audio)
    return recognizer.recognize_faster_whisper(audio, model=settings["whisper_model"])


def listen(settings: dict, on_command: Callable[[str], None]) -> threading.Event | None:
    """Listen on a background thread. Set the returned event to stop."""
    log = config.logger()
    try:
        import speech_recognition as sr

        microphone, recognizer = sr.Microphone(), sr.Recognizer()
        with microphone as source:
            recognizer.adjust_for_ambient_noise(source, duration=1)
    except Exception as exc:
        log.error("ears unavailable: %s", exc)
        return None
    stop = threading.Event()

    def loop() -> None:
        while not stop.is_set():
            try:
                with microphone as source:
                    audio = recognizer.listen(source, timeout=5, phrase_time_limit=10)
                command = after_wake_word(transcribe(recognizer, audio, settings), settings["wake_word"])
                if command is not None and not stop.is_set():
                    on_command(command)
            except (sr.WaitTimeoutError, sr.UnknownValueError):
                continue
            except Exception as exc:
                log.error("ears: %s", exc)
                stop.wait(2)

    threading.Thread(target=loop, daemon=True, name="ears").start()
    return stop
