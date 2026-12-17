"""Real mouse, keyboard, screen and window. Needs a desktop it may take over for
a few seconds, so it only runs when STARLING_LIVE=1 (CI does this on Windows and
on a virtual Linux display)."""

import os
import threading
import time

import pytest

if os.environ.get("STARLING_LIVE") != "1":
    pytest.skip("set STARLING_LIVE=1 to let the tests use your mouse and keyboard", allow_module_level=True)

from pynput import keyboard, mouse
from PySide6.QtCore import QPoint
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from starling import config, halt
from starling.apprentice.fingers import Fingers
from starling.apprentice.recorder import HumanInput
from starling.body.eyes import Eyes
from starling.body.hands import Hands
from starling.body.keys import Keyboard


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def hands():
    hands = Hands(config.load()["hands"], Eyes().area)
    mouse.Controller().position = (300, 300)
    time.sleep(0.1)
    return hands


def until(condition, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not condition():
        app = QApplication.instance()
        if app:
            app.processEvents()
        time.sleep(0.01)
    return condition()


def in_background(job):
    """Run while this thread keeps the windows alive. Returns what it raised."""
    caught = []

    def run():
        try:
            job()
        except BaseException as exc:
            caught.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    until(lambda: not worker.is_alive(), 20)
    return caught


def test_eyes_see_the_screen():
    eyes = Eyes()
    assert eyes.look().size == (eyes.area["width"], eyes.area["height"])
    assert eyes.glance(128, 72).shape == (72, 128, 3)


def test_the_mouse_arrives(hands):
    hands.move(520, 410)
    x, y = hands.where()
    assert abs(x - 520) <= 1 and abs(y - 410) <= 1


def test_grabbing_the_mouse_stops_him(hands):
    hands.glide_seconds = [1.5, 1.5]
    done = threading.Event()

    def your_hand():  # a real grab keeps pulling; one jump can fall between two of his steps
        time.sleep(0.4)
        yours = mouse.Controller()
        for i in range(40):
            if done.wait(0.02):
                return
            yours.position = (320 + i, 600)

    puller = threading.Thread(target=your_hand)
    puller.start()
    try:
        with pytest.raises(halt.Halted):
            hands.move(900, 300)
    finally:
        done.set()
        puller.join()


def test_a_screen_corner_stops_him(hands):
    mouse.Controller().position = (0, 0)
    time.sleep(0.1)
    with pytest.raises(halt.Halted):
        hands.click()


def test_the_stop_hotkey_works():
    listener = halt.watch_hotkey("ctrl+alt+x")
    assert listener
    keys = Keyboard()
    for name in ("ctrl", "alt", "x"):
        keys.press(name)
    for name in ("x", "alt", "ctrl"):
        keys.release(name)
    try:
        assert until(halt.halted)
    finally:
        listener.stop()


def test_he_clicks_a_box_and_types_in_it(app, hands):
    box = QLineEdit()
    box.setGeometry(350, 300, 300, 40)
    box.show()
    assert QTest.qWaitForWindowExposed(box)
    box.raise_()
    box.activateWindow()
    ratio = box.devicePixelRatio()
    center = box.mapToGlobal(QPoint(150, 20)) * ratio

    def job():
        hands.move(center.x(), center.y())
        hands.click()
        hands.type("Hello, Wörld 42!")

    assert in_background(job) == []
    assert until(lambda: box.text() == "Hello, Wörld 42!"), box.text()
    box.close()


def test_held_keys_reach_the_desktop_and_are_let_go():
    heard = []
    listener = keyboard.Listener(
        on_press=lambda k: heard.append(("down", getattr(k, "char", None))),
        on_release=lambda k: heard.append(("up", getattr(k, "char", None))),
    )
    listener.start()
    listener.wait()
    time.sleep(0.5)  # Windows reports "ready" slightly before the hook hears anything
    fingers = Fingers()
    fingers.hold({"w"}, set())
    time.sleep(0.2)
    fingers.let_go()
    assert until(lambda: ("down", "w") in heard and ("up", "w") in heard), heard
    listener.stop()


def test_looking_moves_the_mouse():
    mouse.Controller().position = (400, 400)
    time.sleep(0.1)
    Fingers().look(40, 0)
    time.sleep(0.1)
    assert mouse.Controller().position[0] > 400


def test_watching_you_sees_the_mouse():
    with HumanInput() as you:
        mouse.Controller().position = (400, 400)
        time.sleep(0.2)
        you.snapshot()
    assert you.keys == set()


def test_his_face_appears_and_answers(app):
    from starling.face.window import Face

    face = Face(config.load())
    face.show()
    assert QTest.qWaitForWindowExposed(face)
    face.say("Hello there.")
    assert until(lambda: face.words.isVisible() and face.words.text() == "Hello there.")
    assert not face.grab().toImage().isNull()

    answers = []
    worker = threading.Thread(target=lambda: answers.append(face.confirm("Press alt+f4?")))
    worker.start()
    assert until(face.choices.isVisible)
    face.choices.findChild(object, "yes").click()
    worker.join(5)
    assert answers == [True]

    face.hear("scroll down")
    assert until(lambda: not face.jobs.empty()) and face.jobs.get() == "scroll down"
    face.tuck()
    face.untuck()
    face.close()
    assert QGuiApplication.primaryScreen() is not None
