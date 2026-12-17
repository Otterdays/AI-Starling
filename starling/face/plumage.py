"""Painting Starling. One function, vector only, used by the window and by the README art.

A real winter starling is near-black with an oil-slick sheen and pale flecks
down its breast. His flecks are also his status light: they drift when he is
idle, climb when he thinks, join into a constellation while he performs a
skill, and turn red when he is halted.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

WIDTH, HEIGHT = 220, 240  # logical size; scale the painter for anything else
INK = QColor("#0E0B1F")
CREAM = QColor("#FFF1D6")
BEAK, BEAK_DARK, BEAK_BASE = QColor("#F7B733"), QColor("#D98A1F"), QColor("#8FA3D9")
LEG = QColor("#E08A6B")
MOODS = {  # iris, fleck
    "idle": ("#E8A33D", "#FFF1D6"),
    "listening": ("#3FB7E8", "#C9F1FF"),
    "thinking": ("#A77BFF", "#E6DAFF"),
    "acting": ("#2FC79A", "#FFE3A1"),
    "halted": ("#E5484D", "#FF8A80"),
}


@dataclass
class Pose:
    t: float = 0.0  # seconds, drives every idle motion
    mood: str = "idle"
    look: tuple[float, float] = (0.0, 0.0)  # -1..1 on each axis
    blink: float = 0.0  # 1 is closed
    talk: float = 0.0  # 1 is beak wide open
    wave: float = 0.0  # 1 is wing fully raised


def _body() -> QPainterPath:
    path = QPainterPath(QPointF(110, 22))
    path.cubicTo(158, 22, 172, 62, 172, 98)
    path.cubicTo(172, 122, 186, 138, 184, 168)
    path.cubicTo(181, 204, 146, 218, 110, 218)
    path.cubicTo(74, 218, 39, 204, 36, 168)
    path.cubicTo(34, 138, 48, 122, 48, 98)
    path.cubicTo(48, 62, 62, 22, 110, 22)
    return path


def _flecks() -> list[tuple[float, float, float]]:
    """(x, y, size), smallest at the throat, staggered like real plumage."""
    spots = []
    for row in range(6):
        y = 128 + row * 14.8
        half = (18, 33, 44, 50, 46, 33)[row]
        count = (3, 4, 5, 6, 5, 4)[row]
        for i in range(count):
            x = 110 - half + 2 * half * i / (count - 1)
            sag = 7 * (1 - ((x - 110) / 60) ** 2)
            spots.append((x, y + sag, 2.5 + row * 0.42))
    return spots


BODY, FLECKS = _body(), _flecks()
CONSTELLATION = (7, 13, 20, 16, 11, 9, 7)  # a bird in flight


def _soft(x: float, y: float, r: float, color: str, alpha: float) -> QRadialGradient:
    glow = QRadialGradient(x, y, r)
    start, end = QColor(color), QColor(color)
    start.setAlphaF(alpha)
    end.setAlphaF(0)
    glow.setColorAt(0, start)
    glow.setColorAt(1, end)
    return glow


def _fleck(p: QPainter, x: float, y: float, size: float, color: QColor) -> None:
    """A feather tip: a small rounded chevron, point down."""
    path = QPainterPath(QPointF(x, y + size * 1.25))
    path.cubicTo(x - size * 1.1, y + size * 0.3, x - size, y - size, x - size * 0.35, y - size * 0.75)
    path.quadTo(x, y - size * 0.3, x + size * 0.35, y - size * 0.75)
    path.cubicTo(x + size, y - size, x + size * 1.1, y + size * 0.3, x, y + size * 1.25)
    p.fillPath(path, color)


def _wing(p: QPainter, side: int, raise_by: float, t: float) -> None:
    p.save()
    p.translate(110 + side * 61, 116)
    p.scale(side, 1)
    p.rotate(-raise_by * (104 + 16 * math.sin(t * 13)) + 2.5 * math.sin(t * 1.7))
    path = QPainterPath(QPointF(-12, -8))
    path.cubicTo(14, -14, 27, 22, 23, 50)
    path.cubicTo(21, 68, 12, 82, 2, 90)
    path.cubicTo(-2, 74, -14, 40, -12, -8)
    fill = QLinearGradient(0, -10, 6, 90)
    for at, color in ((0, "#2E5F7C"), (0.4, "#332A66"), (1, "#151031")):
        fill.setColorAt(at, QColor(color))
    p.fillPath(path, fill)
    p.setClipPath(path)
    p.setPen(QPen(QColor(232, 190, 120, 170), 1.5, Qt.SolidLine, Qt.RoundCap))
    for i in range(4):  # gold-edged flight feathers
        edge = QPainterPath(QPointF(-8 + i * 2, 26 + i * 13))
        edge.quadTo(10, 44 + i * 13, 26, 24 + i * 13)
        p.drawPath(edge)
    p.setClipping(False)
    p.setPen(QPen(QColor(190, 180, 255, 70), 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.restore()


def _eye(p: QPainter, x: float, pose: Pose, iris: QColor) -> None:
    y, r = 78.0, 18.0
    lid = min(1.0, pose.blink)
    if lid > 0.85:
        p.setPen(QPen(CREAM, 3.4, Qt.SolidLine, Qt.RoundCap))
        smile = QPainterPath(QPointF(x - 13, y + 1))
        smile.quadTo(x, y + 10, x + 13, y + 1)
        p.drawPath(smile)
        return
    p.save()
    p.translate(x, y)
    p.scale(1, 1 - lid * 0.9)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FFF8EA"))
    p.drawEllipse(QPointF(0, 0), r, r)
    px, py = pose.look[0] * 5.2, pose.look[1] * 5.2
    wide = 1.12 if pose.mood == "halted" else 1.0
    p.setBrush(iris)
    p.drawEllipse(QPointF(px, py), 12.6, 12.6)
    p.setBrush(INK)
    p.drawEllipse(QPointF(px, py), 9.0 / wide, 9.0 / wide)
    p.setBrush(QColor("white"))
    p.drawEllipse(QPointF(px - 4, py - 4.6), 3.7, 3.7)
    p.drawEllipse(QPointF(px + 4.2, py + 3.8), 1.7, 1.7)
    p.restore()


def _beak(p: QPainter, pose: Pose) -> None:
    x, y, gape = 110 + pose.look[0] * 2.2, 96 + pose.look[1] * 1.2, pose.talk * 8
    p.setPen(Qt.NoPen)
    lower = QPainterPath(QPointF(x - 10, y + 3))
    lower.quadTo(x, y + 30 + gape * 1.7, x + 10, y + 3)
    p.fillPath(lower, BEAK_DARK)
    if gape > 1:
        mouth = QPainterPath(QPointF(x - 7.5, y + 4))
        mouth.quadTo(x, y + 22 + gape * 1.5, x + 7.5, y + 4)
        p.fillPath(mouth, QColor("#8C2F39"))
    upper = QPainterPath(QPointF(x - 11.5, y + 2))
    upper.cubicTo(x - 8, y - 10, x + 8, y - 10, x + 11.5, y + 2)
    upper.quadTo(x + 4.5, y + 9, x, y + 24)
    upper.quadTo(x - 4.5, y + 9, x - 11.5, y + 2)
    fill = QLinearGradient(x, y - 8, x, y + 22)
    fill.setColorAt(0, BEAK_BASE)  # males in breeding color are blue at the base of the bill
    fill.setColorAt(0.3, BEAK)
    fill.setColorAt(1, QColor("#FFD36B"))
    p.fillPath(upper, fill)


def _fleck_glow(i: int, spot: tuple[float, float, float], pose: Pose) -> float:
    t = pose.t
    if pose.mood == "thinking":  # a wave of light climbing the breast
        return 0.3 + 0.7 * max(0.0, math.cos((spot[1] - 124) / 14 + t * 5)) ** 3
    if pose.mood == "listening":
        return 0.55 + 0.45 * math.sin(t * 4 - abs(spot[0] - 110) / 12)
    if pose.mood == "halted":
        return 0.75 + 0.25 * math.sin(t * 6)
    return 0.72 + 0.28 * math.sin(t * 1.3 + i * 2.4)


def paint(p: QPainter, pose: Pose) -> None:
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    iris, fleck = (QColor(c) for c in MOODS.get(pose.mood, MOODS["idle"]))
    breath = math.sin(pose.t * 2.1)

    p.setPen(Qt.NoPen)
    p.save()  # shadow on whatever he is standing on
    p.translate(110, 229)
    p.scale(1, 0.13)
    p.setBrush(QBrush(_soft(0, 0, 74, "#000000", 0.42)))
    p.drawEllipse(QPointF(0, 0), 74, 74)
    p.restore()

    p.setPen(QPen(LEG, 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for x in (88, 132):
        p.drawLine(QPointF(x, 208), QPointF(x, 226))
        for toe in (-10, 0, 10):
            p.drawLine(QPointF(x, 225), QPointF(x + toe, 230))

    p.translate(110, 218)
    p.scale(1 - breath * 0.006, 1 + breath * 0.012)
    p.translate(-110, -218)

    p.setBrush(QColor("#1C1640"))  # crown feathers
    p.setPen(QPen(QColor(190, 180, 255, 80), 1.2))
    sway = 2 * math.sin(pose.t * 1.9)
    for lean, tip in ((-15, 9), (0, 2), (14, 8)):
        tuft = QPainterPath(QPointF(102 + lean * 0.35, 30))
        tuft.quadTo(104 + lean * 0.8, 14 + tip, 108 + lean * 1.5 + sway, tip + 2)
        tuft.quadTo(117 + lean * 0.9, 18 + tip, 119 + lean * 0.35, 30)
        p.drawPath(tuft)

    base = QRadialGradient(92, 66, 180)
    for at, color in ((0, "#3A5F8A"), (0.28, "#352C72"), (0.62, "#1E1746"), (1, "#100B26")):
        base.setColorAt(at, QColor(color))
    p.setPen(Qt.NoPen)
    p.fillPath(BODY, base)
    p.save()
    p.setClipPath(BODY)  # the sheen moves as he breathes, like oil on water
    p.fillRect(QRectF(0, 0, 220, 240), _soft(66 + breath * 4, 128, 66, "#1FB89A", 0.50))
    p.fillRect(QRectF(0, 0, 220, 240), _soft(160 - breath * 4, 112, 62, "#C23FD0", 0.42))
    p.fillRect(QRectF(0, 0, 220, 240), _soft(112, 206, 64, "#2F7BE0", 0.40))
    p.fillRect(QRectF(0, 0, 220, 240), _soft(96, 34, 46, "#8FD8FF", 0.34))
    p.restore()

    if pose.mood == "acting":
        line = QColor("#FFD27A")
        line.setAlphaF(0.75)
        p.setPen(QPen(line, 1.5, Qt.SolidLine, Qt.RoundCap))
        points = [QPointF(*FLECKS[i][:2]) for i in CONSTELLATION]
        shown = (pose.t * 5) % (len(points) + 5)
        for i in range(len(points) - 1):
            part = min(1.0, max(0.0, shown - i))
            if part:
                p.drawLine(points[i], points[i] + (points[i + 1] - points[i]) * part)
        p.setPen(Qt.NoPen)
    for i, spot in enumerate(FLECKS):
        color = QColor(fleck)
        color.setAlphaF(max(0.15, min(1.0, _fleck_glow(i, spot, pose))))
        _fleck(p, *spot, color)

    p.setPen(QPen(QColor(196, 186, 255, 105), 1.6))  # rim light keeps him visible on dark wallpaper
    p.setBrush(Qt.NoBrush)
    p.drawPath(BODY)
    _wing(p, -1, 0.0, pose.t)
    _wing(p, 1, pose.wave, pose.t)
    _eye(p, 85, pose, iris)
    _eye(p, 135, pose, iris)
    _beak(p, pose)
    p.restore()
