import http.server
import json
import threading

import pytest
from PIL import Image
from test_mind import make

from starling.cortex import read_step, to_plan
from starling.mind import Plan


def test_coordinates_scale_back_to_the_screen():
    step = {"skill": "click", "x": 100, "y": 50}
    assert to_plan(step, 0.5, (1280, 720)) == Plan("click", "left 200,100")


@pytest.mark.parametrize(
    "step",
    [
        {"skill": "click", "x": 5000, "y": 1},
        {"skill": "press", "text": "warp+9"},
        {"skill": "run_shell", "text": "ls"},
        {"skill": "type", "text": ""},
    ],
)
def test_bad_steps_are_refused(step):
    with pytest.raises(ValueError):
        to_plan(step, 1.0, (1280, 720))


def test_json_is_found_inside_chatter():
    assert read_step('Sure!\n```json\n{"skill": "done"}\n```') == {"skill": "done"}
    with pytest.raises(ValueError):
        read_step("I would click the button")


@pytest.fixture
def vision_model():
    """A stand-in endpoint that replays scripted replies and keeps the requests."""
    replies, requests = [], []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = json.dumps({"choices": [{"message": {"content": replies.pop(0)}}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port, replies, requests
    server.shutdown()


class FakeEyes:
    area = {"left": 0, "top": 0, "width": 2560, "height": 1440}

    def look(self):
        return Image.new("RGB", (2560, 1440), "white")


def goal_mind(port, answer):
    mind = make(answer=answer)
    mind._eyes = FakeEyes()
    mind.settings["cortex"].update(enabled=True, model="test", url=f"http://127.0.0.1:{port}/v1")
    return mind


def test_goal_loop_acts_until_done(vision_model):
    port, replies, requests = vision_model
    replies += [
        '{"skill": "click", "x": 640, "y": 360, "why": "focus the box"}',
        '{"skill": "levitate"}',
        '{"skill": "type", "text": "hello", "why": "fill it in"}',
        '{"skill": "done", "why": "it says hello"}',
    ]
    mind = goal_mind(port, answer=True)
    assert mind.hear("goal: say hello")
    assert mind.hands.did == [("move", 1280, 720), ("click", "left", 1), ("type", "hello")]
    assert len(mind.ui.asked) == 2  # asks before each real step by default
    assert "invalid step" in requests[2]["messages"][0]["content"][0]["text"]


def test_saying_no_ends_the_goal(vision_model):
    port, replies, _ = vision_model
    replies += ['{"skill": "click", "x": 1, "y": 1}']
    mind = goal_mind(port, answer=False)
    assert not mind.hear("goal: say hello")
    assert mind.hands.did == []
