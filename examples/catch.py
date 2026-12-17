"""Catch: a tiny game for teaching Starling something in a few minutes.

Hold A and D to slide the tray under the falling star.

    python examples/catch.py                  play it yourself
    python examples/catch.py --teacher        a scripted player presses the keys
    python examples/catch.py --seconds 60     close after a minute

It prints how many stars were caught, so you can compare him with you.
"""

from __future__ import annotations

import argparse
import json
import random
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

TRAY, SIZE, STEP = 0.17, 0.045, 1 / 60


class Catch(QWidget):
    def __init__(self, teacher: bool, seconds: float, seed: int | None) -> None:
        super().__init__()
        self.setWindowTitle("Catch")
        self.random = random.Random(seed)
        self.x, self.held = 0.5, set()
        self.caught = self.missed = 0
        self.teacher = None
        if teacher:
            from starling.apprentice.fingers import Fingers

            self.teacher = Fingers()
        self.left = seconds
        self.drop()
        self.clock = QTimer(self, interval=round(STEP * 1000), timerType=Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        self.clock.start()

    def drop(self) -> None:
        self.star = [self.random.uniform(0.08, 0.92), -0.05]

    def tick(self) -> None:
        self.x += (("d" in self.held) - ("a" in self.held)) * 0.62 * STEP
        self.x = min(max(self.x, TRAY / 2), 1 - TRAY / 2)
        self.star[1] += 0.42 * STEP
        if self.star[1] > 0.88:
            if abs(self.star[0] - self.x) < TRAY / 2 + SIZE / 2:
                self.caught += 1
            else:
                self.missed += 1
            self.drop()
        if self.teacher:
            gap = self.star[0] - self.x
            self.teacher.hold({"d"} if gap > 0.03 else {"a"} if gap < -0.03 else set(), set())
        if self.left:
            self.left -= STEP
            if self.left <= 0:
                self.close()
        self.update()

    def keyPressEvent(self, event) -> None:
        self.held.add(event.text().lower())

    def keyReleaseEvent(self, event) -> None:
        if not event.isAutoRepeat():
            self.held.discard(event.text().lower())

    def closeEvent(self, event) -> None:
        self.clock.stop()
        if self.teacher:
            self.teacher.let_go()
        total = self.caught + self.missed
        print(json.dumps({"caught": self.caught, "stars": total, "rate": round(self.caught / max(1, total), 3)}))
        QApplication.quit()

    def paintEvent(self, _) -> None:
        p, w, h = QPainter(self), self.width(), self.height()
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#1d1740"))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2fc79a"))
        p.drawRoundedRect(QRectF((self.x - TRAY / 2) * w, 0.9 * h, TRAY * w, 0.045 * h), 8, 8)
        p.setBrush(QColor("#ffd36b"))
        r, at = SIZE * w, QPointF(self.star[0] * w, self.star[1] * h)
        p.drawPolygon(
            QPolygonF([at + QPointF(*d) * r for d in ((0, -1), (0.3, -0.3), (1, 0), (0.3, 0.3), (0, 1), (-0.3, 0.3),
                                                     (-1, 0), (-0.3, -0.3))])
        )  # fmt: skip
        p.setPen(QColor("#fff1d6"))
        p.setFont(QFont(self.font().family(), 22))
        p.drawText(24, 44, f"{self.caught} caught, {self.missed} missed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--teacher", action="store_true")
    ap.add_argument("--seconds", type=float, default=0)
    ap.add_argument("--seed", type=int)
    args = ap.parse_args()
    app = QApplication(sys.argv[:1])
    game = Catch(args.teacher, args.seconds, args.seed)
    game.showFullScreen()
    game.activateWindow()
    app.exec()


if __name__ == "__main__":
    main()
