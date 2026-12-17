"""Ask the local decision model yes/no, pick-one and score questions about text."""

from __future__ import annotations

import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

from starling import config, resources

INSTINCT_EST_RAM_MB = 2800


class InstinctError(RuntimeError):
    pass


def yes_no(question: str) -> dict:
    return {"type": "noul", "instructions": question}


def pick(question: str, options: dict[str, str] | list[str]) -> dict:
    criteria = options if isinstance(options, dict) else {o: o for o in options}
    return {"type": "choice", "instructions": question, "criteria": criteria}


def score(question: str, levels: list[str]) -> dict:
    return {"type": "score", "instructions": question, "criteria": levels}


class Instinct:
    def __init__(self, port: int) -> None:
        self.url = f"http://127.0.0.1:{port}"
        self.pid_file = config.HOME / "instinct.pid"
        self.log_file = config.HOME / "instinct.log"

    @staticmethod
    def installed() -> bool:
        return importlib.util.find_spec("laya") is not None

    def up(self) -> bool:
        try:
            with urllib.request.urlopen(self.url + "/health", timeout=2) as reply:
                return reply.status == 200
        except OSError:
            return False

    def start(self, wait: float = 180) -> None:
        if self.up():
            return
        if not self.installed():
            raise InstinctError(f"The decision model is not installed. Run: {config.install_hint('instinct')}")
        config.HOME.mkdir(parents=True, exist_ok=True)
        slots = resources.SlotManager(resources.plan().ram_ceiling_mb)
        slots.acquire("instinct", INSTINCT_EST_RAM_MB)
        with open(self.log_file, "ab") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "starling.instinct.server"],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
            )  # fmt: skip
        self.pid_file.write_text(str(process.pid))
        slots.acquire("instinct", INSTINCT_EST_RAM_MB, pid=process.pid)
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if self.up():
                return
            if process.poll() is not None:
                break
            time.sleep(0.5)
        slots.release("instinct")
        raise InstinctError(f"The decision server did not start. See {self.log_file}")

    def stop(self) -> bool:
        """Stop the server we started. False if it was not running."""
        resources.SlotManager(resources.plan().ram_ceiling_mb).release("instinct")
        if not self.pid_file.exists():
            return False
        pid = int(self.pid_file.read_text())
        self.pid_file.unlink()
        if not self.up():  # stale file: that pid may belong to another program now
            return False
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return False
        return True

    def ask(self, text: str, questions: dict[str, dict], timeout: float = 120) -> dict:
        """Full response: {"answers": {name: {...}}, ...}."""
        body = json.dumps({"state": text, "questions": questions}).encode()
        request = urllib.request.Request(self.url + "/v1/systemone", body, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as exc:
            raise InstinctError(f"{exc.code}: {exc.read().decode(errors='replace')}") from exc
        except OSError as exc:
            raise InstinctError(f"The decision server is not answering: {exc}") from exc

    def choose(self, text: str, question: str, options: dict[str, str] | list[str]) -> tuple[str, float]:
        answer = self.ask(text, {"q": pick(question, options)})["answers"]["q"]
        return answer["choice"], answer["probabilities"][answer["choice"]]


def describe(question: dict, answer: dict) -> str:
    """One answer as plain text for the terminal."""
    title = question["instructions"]
    if answer["type"] == "noul":
        return f"{title}\n  {'yes' if answer['noul'] >= 0.5 else 'no'} (P(yes) = {answer['noul']:.0%})"
    odds = answer["probabilities"]
    if answer["type"] == "choice":
        return f"{title}\n  {answer['choice']} ({odds[answer['choice']]:.0%})"
    top = max(odds, key=odds.get)
    return f"{title}\n  {answer['legend'][top]} ({odds[top]:.0%}, score {answer['score']:.2f})"
