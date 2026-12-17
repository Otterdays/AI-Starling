"""Starling on your desktop: a see-through window that stays on top.

Click him to talk. Drag to move. Double-click to tuck him into the screen edge.
Right-click for his menu. He works on his own thread, so he stays lively while
his hands are busy.
"""

from __future__ import annotations

import math
import queue
import random
import sys
import threading

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QWidget

from starling import config, halt
from starling.face.plumage import HEIGHT, MOODS, WIDTH, Pose, paint

WIN_W, WIN_H = 360, 470
TIPS = (
    "Click me and tell me what to do.",
    "Ctrl+Alt+X stops me, whatever I'm doing.",
    "Grab the mouse while I'm moving it and I let go.",
    "Show me something with “starling teach” and I can learn it.",
    "Double-click me if you want the corner of your screen back.",
)
STYLE = """
QLabel { color: #1b1730; background: transparent; }
QLineEdit { background: #fffaf0; color: #1b1730; border: 2px solid #7d6bd6; border-radius: 17px;
            padding: 3px 14px; selection-background-color: #7d6bd6; }
QPushButton { background: #efe6d2; color: #1b1730; border: 1px solid #cbbd9e; border-radius: 9px; padding: 5px 18px; }
QPushButton:hover, QPushButton:focus { border: 1px solid #4b3aa8; }
QPushButton#yes { background: #4b3aa8; color: white; border: 1px solid #4b3aa8; }
QPushButton#yes:hover, QPushButton#yes:focus { background: #5d4ac4; }
"""


class Face(QWidget):
    """Also the `Ui` the mind talks to. `say`, `mood` and `confirm` are thread-safe."""

    _said = Signal(str, str)
    _felt = Signal(str)
    _asked = Signal(str)
    _heard = Signal(str)

    def __init__(self, settings: dict) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Starling")
        self.setStyleSheet(STYLE)
        self.setMouseTracking(True)
        self.zoom = float(settings["face"]["scale"])
        self.resize(round(WIN_W * self.zoom), round(WIN_H * self.zoom))
        self.settings = settings
        self.pose = Pose()
        self.jobs: queue.Queue[str | None] = queue.Queue()
        self.busy = False
        self.tucked = False
        self._answer: queue.Queue[bool] = queue.Queue()
        self._bubble_left = self._wave_left = self._talk_left = 0.0
        self._next_blink, self._next_tip = 3.0, random.uniform(60, 120)
        self._press: QPoint | None = None
        self._dragged = False

        font = QFont(self.font())
        font.setPixelSize(round(15 * self.zoom))
        self.words = QLabel(self, wordWrap=True, textFormat=Qt.PlainText, font=font)
        self.words.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.words.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.prompt = QLineEdit(self, placeholderText="Tell Starling what to do", font=font)
        self.prompt.returnPressed.connect(self._send)
        self.choices = QWidget(self)
        row = QHBoxLayout(self.choices)
        row.setContentsMargins(0, 0, 0, 0)
        for text, name, value in (("Yes", "yes", True), ("No", "no", False)):
            button = QPushButton(text, self.choices, objectName=name, font=font)
            button.clicked.connect(lambda _=False, v=value: self._decide(v))
            row.addWidget(button)
        for widget in (self.words, self.prompt, self.choices):
            widget.hide()

        self._said.connect(self._on_say)
        self._felt.connect(lambda mood: setattr(self.pose, "mood", mood))
        self._asked.connect(self._on_confirm)
        self._heard.connect(self._enqueue)
        halt.on_halt(lambda _: self._felt.emit("halted"))
        self._clock = QTimer(self, interval=33)
        self._clock.timeout.connect(self._tick)
        self._clock.start()
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - 12, area.bottom() - self.height() - 8)

    # --- called from any thread ---

    def say(self, text: str, mood: str = "idle") -> None:
        self._said.emit(text, mood)

    def mood(self, mood: str) -> None:
        self._felt.emit(mood)

    def hear(self, text: str) -> None:
        self._heard.emit(text)

    def confirm(self, text: str) -> bool:
        """Ask in the bubble and wait. No answer within a minute means no."""
        while not self._answer.empty():
            self._answer.get_nowait()
        self._asked.emit(text)
        for _ in range(600):
            try:
                return self._answer.get(timeout=0.1)
            except queue.Empty:
                if halt.halted():
                    break
        self.say("I'll take that as a no.")
        return False

    # --- talking ---

    def _on_say(self, text: str, mood: str) -> None:
        self.choices.hide()
        self._show_words(text)
        self.pose.mood = mood
        self._bubble_left = 3.5 + len(text) * 0.055
        self._talk_left = min(2.5, 0.4 + len(text) * 0.03)

    def _on_confirm(self, text: str) -> None:
        if self.tucked:
            self.untuck()
        self.prompt.hide()
        self._show_words(text, buttons=True)
        self.pose.mood = "listening"
        self._bubble_left = 3600
        self._talk_left = 0.8

    def _decide(self, value: bool) -> None:
        self.choices.hide()
        self._bubble_left = 0
        self.pose.mood = "acting" if value else "idle"
        self._answer.put(value)

    def _show_words(self, text: str, buttons: bool = False) -> None:
        z = self.zoom
        self.words.setText(text)
        self.words.setFixedWidth(round(292 * z))
        height = min(self.words.heightForWidth(round(292 * z)), round(122 * z))
        bottom = round((196 if not buttons else 158) * z)
        self.words.setGeometry(round(34 * z), bottom - height - round(14 * z), round(292 * z), height)
        self.words.show()
        if buttons:
            self.choices.setGeometry(round(34 * z), round(150 * z), round(200 * z), round(36 * z))
            self.choices.show()
        self._reshape()

    def _enqueue(self, text: str) -> None:
        if not text.strip():
            self._open_prompt()
            return
        if self.busy:
            self.say("One thing at a time. Say stop if you want me to drop this one.", self.pose.mood)
            return
        self.busy = True
        self.pose.mood = "thinking"
        self.jobs.put(text)

    def _send(self) -> None:
        text = self.prompt.text().strip()
        self.prompt.clear()
        self.prompt.hide()
        self.clearFocus()
        self._reshape()
        if text.lower().strip(" .!") in ("stop", "halt", "cancel", "never mind") and self.busy:
            halt.halt("you said stop")
        elif text:
            self._heard.emit(text)

    def _open_prompt(self) -> None:
        z = self.zoom
        self.prompt.setGeometry(round(40 * z), round(428 * z), round(280 * z), round(36 * z))
        self.prompt.show()
        self.raise_()
        self.activateWindow()
        self.prompt.setFocus()
        self.pose.mood = "listening"
        self._reshape()

    # --- moving ---

    def tuck(self) -> None:
        area = self.screen().availableGeometry()
        self._home = self.pos()
        self.tucked = True
        self.prompt.hide()
        self.words.hide()
        self._bubble_left = 0
        right = self.geometry().center().x() >= area.center().x()
        edge = area.right() - round(118 * self.zoom) if right else area.left() - self.width() + round(118 * self.zoom)
        self.move(edge, self.y())
        self._reshape()

    def untuck(self) -> None:
        self.tucked = False
        self.move(self._home)
        self._wave_left = 1.2

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press, self._dragged = event.globalPosition().toPoint() - self.pos(), False

    def mouseMoveEvent(self, event) -> None:
        if self._press is None or self.tucked:
            return
        target = event.globalPosition().toPoint() - self._press
        if self._dragged or (target - self.pos()).manhattanLength() > 5:
            self._dragged = True
            self.move(target)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self._press is None:
            return
        self._press = None
        if self._dragged:
            return
        if self.tucked:
            self.untuck()
        elif self.prompt.isVisible():
            self.prompt.hide()
            self.pose.mood = "idle"
            self._reshape()
        elif not self.choices.isVisible():
            self._open_prompt()

    def mouseDoubleClickEvent(self, event) -> None:
        self._press = None
        if not self.tucked and event.button() == Qt.LeftButton:
            self.tuck()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        for text, action in (
            ("Tell me what to do", self._open_prompt),
            ("Stop", lambda: halt.halt("menu")),
            ("Come back" if self.tucked else "Tuck away", self.untuck if self.tucked else self.tuck),
            ("Quit", QApplication.quit),
        ):
            entry = QAction(text, menu)
            entry.triggered.connect(action)
            menu.addAction(entry)
        menu.exec(event.globalPos())

    # --- being alive ---

    def _tick(self) -> None:
        dt, pose = self._clock.interval() / 1000, self.pose
        pose.t += dt
        self._next_blink -= dt
        if self._next_blink < 0:
            self._next_blink = random.uniform(2.5, 6)
        pose.blink = max(0.0, 1 - abs(self._next_blink - 0.09) / 0.09)
        self._talk_left = max(0.0, self._talk_left - dt)
        pose.talk = abs(math.sin(pose.t * 14)) if self._talk_left else 0.0
        self._wave_left = max(0.0, self._wave_left - dt)
        pose.wave += ((1.0 if self._wave_left else 0.0) - pose.wave) * 0.25
        self._look_at_cursor()
        if self._bubble_left and not self.choices.isVisible():
            self._bubble_left = max(0.0, self._bubble_left - dt)
            if not self._bubble_left:
                self.words.hide()
                if not self.busy and not self.prompt.isVisible():
                    pose.mood = "idle"
                self._reshape()
        resting = not (self.busy or self.tucked or self.prompt.isVisible() or self._bubble_left)
        if resting and self.settings["face"]["idle_tips"]:
            self._next_tip -= dt
            if self._next_tip < 0:
                self._next_tip = random.uniform(240, 600)
                self.say(random.choice(TIPS))
        self.update()

    def _look_at_cursor(self) -> None:
        eyes = self._bird().topLeft() + QPointF(110, 78) * self.zoom
        away = QPointF(self.mapFromGlobal(QCursor.pos())) - eyes
        distance = max(1.0, math.hypot(away.x(), away.y()))
        reach = min(1.0, distance / 220)
        want = (away.x() / distance * reach, away.y() / distance * reach)
        now = self.pose.look
        self.pose.look = (now[0] + (want[0] - now[0]) * 0.3, now[1] + (want[1] - now[1]) * 0.3)

    def _bird(self) -> QRectF:
        z = self.zoom
        left = 0 if self.tucked and self.x() > 0 else (WIN_W - WIDTH if self.tucked else (WIN_W - WIDTH) / 2)
        return QRectF(left * z, 188 * z, WIDTH * z, HEIGHT * z)

    def _bubble(self) -> QRectF:
        z, words = self.zoom, QRectF(self.words.geometry())
        bottom = 196 * z
        return QRectF(18 * z, words.top() - 14 * z, 324 * z, bottom - words.top() + 14 * z)

    def _reshape(self) -> None:
        """On X11 only: let clicks through everywhere he is not."""
        if sys.platform == "win32" or QApplication.platformName() != "xcb":
            return
        region = QRegion(self._bird().toAlignedRect().adjusted(-30, 0, 45, 0))
        if self.words.isVisible():
            region += QRegion(self._bubble().toAlignedRect().adjusted(-4, -4, 4, 20))
        if self.prompt.isVisible():
            region += QRegion(QRect(self.prompt.geometry()))
        self.setMask(region & QRegion(self.rect()))

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.save()
        bird = self._bird()
        p.translate(bird.topLeft())
        p.scale(self.zoom, self.zoom)
        paint(p, self.pose)
        p.restore()
        if not self.words.isHidden():
            box, z = self._bubble(), self.zoom
            path = QPainterPath()
            path.addRoundedRect(box, 18 * z, 18 * z)
            tail = QPainterPath(QPointF(166 * z, box.bottom() - 2))
            tail.lineTo(178 * z, box.bottom() + 13 * z)
            tail.lineTo(194 * z, box.bottom() - 2)
            path = path.united(tail)
            p.fillPath(path, QColor("#FFFAF0"))
            p.setPen(QPen(QColor(MOODS[self.pose.mood][0]), 2 * z))
            p.drawPath(path)


def _work(face: Face, settings: dict) -> None:
    """His hands' thread: one command at a time, in order."""
    from starling.mind import Mind

    mind = Mind(face, settings)
    if mind.instinct.installed():
        try:
            mind.instinct.start()
        except Exception as exc:
            config.logger().error("instinct: %s", exc)
    while (text := face.jobs.get()) is not None:
        done = mind.hear(text)
        face.busy = False
        config.logger().info("command %s", "done" if done else "not done")


def wake(settings: dict) -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    face = Face(settings)
    hotkey = halt.watch_hotkey(settings["safety"]["stop_hotkey"])
    worker = threading.Thread(target=_work, args=(face, settings), daemon=True, name="hands")
    worker.start()
    ears = None
    if settings["ears"]["enabled"]:
        from starling.body.ears import listen

        ears = listen(settings["ears"], face.hear)
    face.show()
    face._wave_left = 1.6
    if hotkey is None:
        face.say("I'm awake, but I can't listen for the stop hotkey here. Use my menu to stop me.", "halted")
    elif settings["ears"]["enabled"] and ears is None:
        face.say("I'm awake, but I couldn't open the microphone. The log has the details.")
    else:
        face.say("Hi, I'm Starling. Click me and tell me what to do.")
    code = app.exec()
    halt.halt("quit")
    face.jobs.put(None)
    if ears:
        ears.set()
    worker.join(timeout=2)
    return code
