"""The mind: turns what you said into something done, or into a question.

    words -> rules -> (instinct, if the rules do not know) -> risk check -> act

Exact phrases are handled by rules, so they always do the same thing. Loose
phrasing goes to the local decision model, which must clear a confidence bar
before anything moves. Risky actions need your yes either way.
"""

from __future__ import annotations

import importlib.util
import random
import re
from dataclasses import dataclass
from typing import Protocol

from starling import config, halt
from starling.apprentice.space import learned
from starling.body import apps
from starling.body.hands import parse_keys
from starling.instinct.client import Instinct, InstinctError

ROUTE_QUESTION = "What is the user asking the assistant to do?"
ROUTES = {
    "open": "open, launch or start an app or website",
    "type": "type or write some text with the keyboard",
    "press": "press a key or keyboard shortcut",
    "scroll": "scroll the page up or down",
    "click": "click the mouse",
    "look": "take a screenshot of the screen",
    "play": "play the game or perform a practiced routine",
    "stop": "stop, cancel or quit what you are doing",
    "chat": "small talk, a greeting or a question, nothing to do on the computer",
}
RISK_QUESTION = "What would this do?"
RISKS = {
    "safe": "look, open, scroll, play or type; nothing permanent",
    "delete": "delete, erase, wipe or uninstall",
    "send": "send, post, share or publish",
    "spend": "pay, buy, order or subscribe",
    "close": "close, quit or shut down",
}
RISKY_WORDS = re.compile(
    r"\b(delete|erase|wipe|format|uninstall|remove|empty|trash|shut ?down|reboot|restart|log ?out|sign ?out|send"
    r"|e-?mail|post|publish|tweet|share|submit|buy|order|pay|purchase|subscribe|check ?out|transfer|confirm)\b",
    re.I,
)
RISKY_TYPING = re.compile(
    r"\b(sudo|rm\s+-|mkfs|dd\s+if=|del\s+/|rd\s+/s|format\s+[a-z]:|shutdown|reboot|drop\s+(table|database)"
    r"|remove-item|curl\b.*\|\s*(ba)?sh)",
    re.I,
)
RISKY_KEYS = {"delete", "shift+delete", "alt+f4", "ctrl+w", "ctrl+q", "ctrl+alt+delete", "super+l", "ctrl+enter"}
SHORTCUTS = {
    "copy": "ctrl+c", "cut": "ctrl+x", "paste": "ctrl+v", "redo": "ctrl+shift+z", "save": "ctrl+s",
    "select all": "ctrl+a", "undo": "ctrl+z",
}  # fmt: skip
CHAT = (
    "I'm better with my hands than with small talk, but I like the company.",
    "Noted. Point me at something on the screen and I'll get to work.",
    "I'm here. Try: open the browser, scroll down, or take a screenshot.",
)
THEN = re.compile(r"""\s*(?:;|,?\s+(?:and\s+)?then)\s+(?=(?:[^"]*"[^"]*")*[^"]*$)""", re.I)
POLITE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)[ ,]+)?(?:starling\b[ ,:]*)?(?:(?:please|can you|could you|would you|now|and)\s+)*", re.I
)


@dataclass(frozen=True)
class Plan:
    skill: str
    arg: str = ""
    sure: float = 1.0

    def __str__(self) -> str:
        return f"{self.skill} {self.arg}".strip()


class Ui(Protocol):
    """The part of him you can see: the face window, or a terminal."""

    def say(self, text: str, mood: str = "idle") -> None: ...
    def confirm(self, text: str) -> bool: ...
    def mood(self, mood: str) -> None: ...


def split_steps(text: str) -> list[str]:
    """'open notes then type "now and then"' -> two steps. Quotes are left alone."""
    return [part.strip() for part in THEN.split(text) if part.strip()]


def parse(text: str, skills: list[str] | None = None) -> Plan | None:
    """The fixed grammar. None means: not one of mine, ask the instinct."""
    skills = learned() if skills is None else skills
    text = POLITE.sub("", text.strip(), count=1)
    plain = re.sub(r"[.!?\s]+$", "", text).lower()
    plain = re.sub(r"\s+please$", "", plain)
    if re.fullmatch(r"(stop|halt|cancel|freeze|never ?mind|hands off)( it| that| now)?", plain):
        return Plan("stop")
    if found := re.fullmatch(r"type\s*:?\s+(.+)", text, re.I | re.S) or re.fullmatch(
        r"""write\s*:?\s+(["'].+["'])""", text, re.I | re.S
    ):
        return Plan("type", _unquote(found[1]))
    if found := re.fullmatch(r"(?:goal|work on|figure out)\s*:?\s+(.+)", text, re.I | re.S):
        return Plan("goal", found[1])
    bare = re.sub(r"^(press|hit) ", "", re.sub(r" (this|that|it)$", "", plain))
    if bare in SHORTCUTS:
        return Plan("press", SHORTCUTS[bare])
    if found := re.fullmatch(r"(?:press|hit) (?:the )?(.+?)(?: key| button)?", plain):
        keys = parse_keys(found[1])
        return Plan("press", "+".join(keys)) if keys else None
    if found := re.fullmatch(r"scroll(?: (up|down))?(?: (?:by )?(\d{1,2}))?(?: (?:a bit|notch(?:es)?|times))?", plain):
        return Plan("scroll", f"{found[1] or 'down'} {found[2] or 5}")
    if found := re.fullmatch(r"(?:(double|right)[ -]?)?click(?: here)?(?: (?:at )?(\d+)\s*[, ]\s*(\d+))?", plain):
        where = f"{found[2]},{found[3]}" if found[2] else ""
        return Plan("click", f"{found[1] or 'left'} {where}".strip())
    if re.fullmatch(r"(take |grab )?(a )?(screenshot|screen ?shot|picture of (my|the) screen)", plain):
        return Plan("look")
    if found := re.fullmatch(r"(?:play|perform|practice|do|start|run) (?:the )?(.+)", plain):
        name = re.sub(r"\s+", "-", found[1])
        if name in skills:
            return Plan("play", name)
    if found := re.fullmatch(r"(?:open|launch|start|fire up|go to|pull up) (.+)", plain):
        return Plan("open", found[1])
    return None


def fill_in(skill: str, text: str, sure: float, skills: list[str]) -> Plan | None:
    """The instinct picked the skill; find its details in the words, or give up."""
    low = text.lower()
    if skill in ("look", "stop", "chat"):
        return Plan(skill, sure=sure)
    if skill == "click":
        return Plan("click", "right" if "right" in low.split() else "left", sure)
    if skill == "scroll":
        up = re.search(r"\b(up|back|top|higher|above)\b", low)
        return Plan("scroll", f"{'up' if up else 'down'} 5", sure)
    if skill == "type":
        quoted = re.search(r'"(.+?)"', text)
        return Plan("type", quoted[1], sure) if quoted else None
    if skill == "press":
        hit = apps.match_in(low, SHORTCUTS)
        return Plan("press", SHORTCUTS[hit], sure) if hit else None
    if skill == "open":
        names = [*apps.ALIASES, *apps.BROWSER, *apps.SITES, *apps.installed()]
        hit = apps.match_in(low, names)
        return Plan("open", hit, sure) if hit else None
    if skill == "play":
        hit = next((s for s in skills if re.search(rf"\b{re.escape(s)}\b", low.replace(" ", "-"))), None)
        hit = hit or (skills[0] if len(skills) == 1 else None)
        return Plan("play", hit, sure) if hit else None
    return None


def rule_risk(plan: Plan) -> bool:
    """The floor under the model: these always count as risky."""
    if plan.skill == "type":
        return bool(RISKY_TYPING.search(plan.arg))
    if plan.skill == "press":
        return "+".join(sorted(plan.arg.split("+"))) in {"+".join(sorted(k.split("+"))) for k in RISKY_KEYS}
    return bool(RISKY_WORDS.search(plan.arg))


def _unquote(text: str) -> str:
    text = text.strip()
    return text[1:-1] if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'" else text


class Mind:
    """Use from one thread. `ui` may hand work back to another."""

    def __init__(self, ui: Ui, settings: dict | None = None, instinct: Instinct | None = None) -> None:
        self.ui = ui
        self.settings = settings or config.load()
        self.instinct = instinct or Instinct(self.settings["instinct"]["port"])
        self._eyes = self._hands = None

    @property
    def eyes(self):
        if self._eyes is None:
            from starling.body.eyes import Eyes

            self._eyes = Eyes()
        return self._eyes

    @property
    def hands(self):
        if self._hands is None:
            from starling.body.hands import Hands

            self._hands = Hands(self.settings["hands"], self.eyes.area, self.settings["safety"]["corner_stop"])
        return self._hands

    def hear(self, text: str) -> bool:
        """Do what was said. True if every step got done."""
        halt.clear()
        steps = split_steps(text)
        try:
            for i, step in enumerate(steps):
                self.ui.mood("thinking")
                plan = self.plan(step)
                if plan is None or not self.act(plan, words=step):
                    return False
                if plan.skill == "open" and i + 1 < len(steps):
                    halt.pause(2.0)  # let the window arrive before using it
            return bool(steps)
        except halt.Halted:
            self.ui.say("Stopped. Hands off.", "halted")
        except InstinctError as exc:
            self.ui.say(str(exc), "halted")
        except Exception as exc:
            config.logger().exception("failed: %s", text)
            self.ui.say(f"That didn't work: {exc}", "halted")
        return False

    def plan(self, text: str) -> Plan | None:
        skills = learned()
        plan = parse(text, skills)
        if plan:
            return plan
        if not self.instinct.installed():
            self.ui.say("I don't know that one. Try: open, type, press, scroll, click, or take a screenshot.")
            return None
        if not self.instinct.up():
            self.ui.say("Waking my instincts. This takes up to a minute.", "thinking")
            self.instinct.start()
        skill, sure = self.instinct.choose(text, ROUTE_QUESTION, ROUTES)
        config.logger().info("instinct: %r -> %s %.2f", text, skill, sure)
        if sure < self.settings["instinct"]["confidence"]:
            self.ui.say(f"My best guess is “{skill}”, but I'm only {sure:.0%} sure. Could you say it more plainly?")
            return None
        plan = fill_in(skill, text, sure, skills)
        if plan is None:
            ask = {
                "open": "Open what, exactly?",
                "type": 'Tell me the exact words, like: type "see you at noon".',
                "press": "Which keys? For example: press ctrl+s.",
                "play": "Which skill? I know: " + (", ".join(skills) or "none yet. Teach me one first") + ".",
            }
            self.ui.say(ask[skill])
        return plan

    def risky(self, plan: Plan, words: str = "") -> bool:
        if plan.skill in ("scroll", "look", "chat", "stop"):
            return False
        if rule_risk(plan) or (plan.skill in ("click", "press") and RISKY_WORDS.search(words)):
            return True
        if plan.skill in ("click", "press") and words and self.instinct.up():
            answer = self.instinct.ask(
                words, {"q": {"type": "choice", "instructions": RISK_QUESTION, "criteria": RISKS}}
            )
            return answer["answers"]["q"]["probabilities"]["safe"] < 0.5
        return False

    def allowed(self, plan: Plan, words: str = "", policy: str | None = None) -> bool:
        policy = policy or self.settings["safety"]["confirm"]
        if policy == "never" or plan.skill in ("stop", "chat", "look"):
            return True
        if policy == "risky" and not self.risky(plan, words):
            return True
        ok = self.ui.confirm(f"{describe(plan)}?")
        halt.check()
        if not ok:
            self.ui.say("Okay, I left it alone.")
        return ok

    def act(self, plan: Plan, words: str = "", policy: str | None = None) -> bool:
        if plan.skill == "goal":
            from starling.cortex import pursue

            return pursue(self, plan.arg)
        if not self.allowed(plan, words, policy):
            return False
        halt.check()
        config.logger().info("act: %s", plan.skill if plan.skill == "type" else plan)
        self.ui.mood("acting")
        return getattr(self, f"_do_{plan.skill}")(plan.arg)

    # One method per skill. Each returns True when it is done.

    def _do_open(self, arg: str) -> bool:
        opened = apps.open_thing(arg, self.settings["apps"])
        self.ui.say(f"Opening {opened}." if opened else f"I couldn't find “{arg}” on this computer.")
        return opened is not None

    def _do_type(self, arg: str) -> bool:
        self.hands.type(arg)
        self.ui.say("Typed.")
        return True

    def _do_press(self, arg: str) -> bool:
        self.hands.press(arg.split("+"))
        self.ui.say(f"Pressed {arg}.")
        return True

    def _do_scroll(self, arg: str) -> bool:
        way, notches = arg.split()
        self.hands.scroll(int(notches) if way == "up" else -int(notches))
        self.ui.say(f"Scrolled {way}.")
        return True

    def _do_click(self, arg: str) -> bool:
        kind, _, where = arg.partition(" ")
        if where:
            x, y = map(int, where.split(","))
            self.hands.move(self.eyes.area["left"] + x, self.eyes.area["top"] + y)
        self.hands.click("right" if kind == "right" else "left", 2 if kind == "double" else 1)
        self.ui.say("Clicked.")
        return True

    def _do_look(self, _: str) -> bool:
        self.ui.say(f"Saved to {self.eyes.save()}")
        return True

    def _do_play(self, arg: str) -> bool:
        if importlib.util.find_spec("torch") is None:
            self.ui.say(f"Learned skills need PyTorch. Run: {config.install_hint('apprentice')}")
            return False
        from starling.apprentice.play import play

        self.ui.say(f"Watch this. Performing {arg}: hold F9 to correct me, F8 to stop.", "acting")
        fixed = play(arg, say=lambda line: None)
        halt.check()
        self.ui.say(f"I kept {fixed} corrected frames. Train me on them when you like." if fixed else "Done.")
        return True

    def _do_stop(self, _: str) -> bool:
        self.ui.say("Hands off.")
        return True

    def _do_chat(self, _: str) -> bool:
        self.ui.say(random.choice(CHAT))
        return True


def describe(plan: Plan) -> str:
    """A plain question stem: 'Type “hello”'."""
    if plan.skill == "type":
        return f"Type “{plan.arg}”"
    if plan.skill == "click":
        kind, _, where = plan.arg.partition(" ")
        verb = {"left": "Click", "right": "Right-click", "double": "Double-click"}[kind]
        return f"{verb} at {where}" if where else f"{verb} where the mouse is"
    return str(plan).capitalize()
