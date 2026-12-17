"""Draw the README art with the same painter that draws him on your desktop.

    python tools/render_art.py

Writes assets/hero-banner.png and assets/moods.gif.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QRadialGradient

from starling.face.plumage import MOODS, Pose, paint

ASSETS = Path(__file__).resolve().parent.parent / "assets"
CREAM, GOLD = "#FFF1D6", "#F7B733"


def canvas(width: int, height: int) -> tuple[QImage, QPainter]:
    image = QImage(width, height, QImage.Format_RGBA8888)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    sky = QLinearGradient(0, 0, width, height)
    for at, color in ((0, "#0C0A1C"), (0.55, "#17123A"), (1, "#2A1747")):
        sky.setColorAt(at, QColor(color))
    painter.fillRect(image.rect(), sky)
    return image, painter


def glow(painter: QPainter, x: float, y: float, radius: float, color: str, alpha: float) -> None:
    gradient = QRadialGradient(x, y, radius)
    inner, outer = QColor(color), QColor(color)
    inner.setAlphaF(alpha)
    outer.setAlphaF(0)
    gradient.setColorAt(0, inner)
    gradient.setColorAt(1, outer)
    painter.fillRect(QRectF(x - radius, y - radius, 2 * radius, 2 * radius), gradient)


def murmuration(painter: QPainter, width: int, height: int) -> None:
    """A flock as a ribbon of small wings, denser toward the middle of its sweep."""
    flock = random.Random(7)
    for _ in range(620):
        t = flock.random()
        spread = 16 + 46 * math.sin(math.pi * t)
        x = width * (0.34 + 0.66 * t) + flock.gauss(0, 14)
        y = height * (0.30 - 0.17 * math.sin(t * math.pi * 2.1)) + flock.gauss(0, spread * 0.5)
        size = flock.uniform(1.6, 4.6)
        color = QColor(flock.choice((CREAM, "#B9B0FF", "#7FE0C8", GOLD)))
        color.setAlphaF(flock.uniform(0.12, 0.55))
        pen = painter.pen()
        pen.setColor(color)
        pen.setWidthF(size * 0.42)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        tip = QPointF(x, y)
        painter.drawLine(tip, tip + QPointF(-size, -size * 0.8))
        painter.drawLine(tip, tip + QPointF(size, -size * 0.55))


def write(painter: QPainter, x: float, y: float, text: str, size: int, color: str, bold=False) -> None:
    font = QFont("Lato")
    font.setPixelSize(size)
    font.setWeight(QFont.Black if bold else QFont.Normal)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(QPointF(x, y), text)


def bird(painter: QPainter, x: float, y: float, scale: float, pose: Pose) -> None:
    painter.save()
    painter.translate(x, y)
    painter.scale(scale, scale)
    paint(painter, pose)
    painter.restore()


def hero() -> None:
    image, p = canvas(1600, 620)
    glow(p, 1220, 330, 420, "#5B4BD6", 0.45)
    glow(p, 1420, 520, 300, "#1FB89A", 0.20)
    glow(p, 180, 80, 420, "#2F7BE0", 0.16)
    murmuration(p, 1600, 620)
    write(p, 96, 292, "Starling", 168, CREAM, bold=True)
    write(p, 104, 366, "A desktop agent that learns by watching you.", 40, "#C9C2EC")
    x = 104
    for label, color in (("FACE", GOLD), ("HANDS", "#7FE0C8"), ("INSTINCT", "#B9B0FF"), ("APPRENTICE", "#7CC9FF")):
        write(p, x, 446, label, 25, color, bold=True)
        x += p.fontMetrics().horizontalAdvance(label) + 46
    bird(p, 1005, 68, 2.25, Pose(t=1.45, mood="acting", look=(-0.55, 0.15), talk=0.35, wave=0.95))
    p.end()
    image.save(str(ASSETS / "hero-banner.png"))


def moods() -> None:
    """One loop through every mood, with its name under him."""
    frames = []
    per_mood, fps = 16, 10
    for index, mood in enumerate(MOODS):
        for i in range(per_mood):
            t = (index * per_mood + i) / fps
            image, p = canvas(360, 380)
            glow(p, 180, 190, 190, MOODS[mood][0], 0.28)
            look = (math.sin(t * 1.7) * 0.6, math.cos(t * 1.1) * 0.3)
            pose = Pose(
                t=t,
                mood=mood,
                look=look,
                blink=1.0 if i in (6, 7) and mood in ("idle", "listening") else 0.0,
                talk=abs(math.sin(t * 14)) if mood == "listening" and i > 7 else 0.0,
                wave=min(1.0, i / 6) if mood == "acting" else 0.0,
            )
            bird(p, 62, 54, 1.08, pose)
            write(p, 24, 354, mood, 24, CREAM, bold=True)
            p.end()
            frame = Image.frombuffer("RGBA", (360, 380), bytes(image.constBits()), "raw", "RGBA", 0, 1)
            frames.append(frame.convert("RGB"))
    frames = [f.resize((300, 317), Image.Resampling.LANCZOS) for f in frames]
    frames[0].save(
        ASSETS / "moods.gif", save_all=True, optimize=True, append_images=frames[1:], duration=1000 // fps, loop=0
    )


if __name__ == "__main__":
    app = QGuiApplication(["render", "-platform", "offscreen"])
    ASSETS.mkdir(exist_ok=True)
    hero()
    moods()
    print("wrote", ASSETS / "hero-banner.png", "and", ASSETS / "moods.gif")
