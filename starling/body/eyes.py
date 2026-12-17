"""Eyes: what is on the primary screen, at full size or at the size a skill sees."""

from __future__ import annotations

import time
from pathlib import Path

import mss
import numpy as np
from PIL import Image

from starling.config import SHOTS


class Eyes:
    """Create it on the thread that uses it: mss handles are not shared safely."""

    def __init__(self) -> None:
        self._mss = mss.MSS()
        self.area = self._mss.monitors[1]

    def look(self) -> Image.Image:
        shot = self._mss.grab(self.area)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def glance(self, width: int, height: int) -> np.ndarray:
        """Small BGR frame, the order Jeff's recordings have always used."""
        small = self.look().resize((width, height), Image.Resampling.BOX)
        return np.asarray(small)[:, :, ::-1].copy()

    def save(self) -> Path:
        SHOTS.mkdir(parents=True, exist_ok=True)
        path = SHOTS / f"{time.strftime('%Y-%m-%d_%H-%M-%S')}.png"
        self.look().save(path)
        return path

    def close(self) -> None:
        self._mss.close()
