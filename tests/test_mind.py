import pytest

from starling import config, halt
from starling.mind import Mind, Plan, parse, rule_risk, split_steps


class FakeUi:
    def __init__(self, answer=False):
        self.answer, self.said, self.asked = answer, [], []

    def say(self, text, mood="idle"):
        self.said.append(text)

    def mood(self, mood):
        pass

    def confirm(self, text):
        self.asked.append(text)
        return self.answer


class FakeHands:
    def __init__(self):
        self.did = []

    def __getattr__(self, name):
        return lambda *args: self.did.append((name, *args))


class FakeInstinct:
    """Answers every question the same way."""

    def __init__(self, skill="chat", sure=0.9, safe=0.9, installed=True):
        self.skill, self.sure, self.safe, self._installed = skill, sure, safe, installed

    def installed(self):
        return self._installed

    def up(self):
        return self._installed

    def choose(self, *_):
        return self.skill, self.sure

    def ask(self, *_):
        return {"answers": {"q": {"probabilities": {"safe": self.safe}}}}


def make(answer=False, confirm="risky", **instinct):
    settings = config.load()
    settings["safety"]["confirm"] = confirm
    mind = Mind(FakeUi(answer), settings, FakeInstinct(**instinct))
    mind._hands = FakeHands()
    return mind


@pytest.mark.parametrize(
    ("text", "plan"),
    [
        ("open the calculator", Plan("open", "the calculator")),
        ("Hey Starling, open YouTube.", Plan("open", "youtube")),
        ("can you please launch firefox please", Plan("open", "firefox")),
        ("type Hello, World.", Plan("type", "Hello, World.")),
        ('type "Open the pod bay doors"', Plan("type", "Open the pod bay doors")),
        ("press ctrl + shift + t", Plan("press", "ctrl+shift+t")),
        ("hit the enter key", Plan("press", "enter")),
        ("copy that", Plan("press", "ctrl+c")),
        ("hit save", Plan("press", "ctrl+s")),
        ("scroll up 3", Plan("scroll", "up 3")),
        ("scroll", Plan("scroll", "down 5")),
        ("double click 400, 300", Plan("click", "double 400,300")),
        ("click", Plan("click", "left")),
        ("take a screenshot", Plan("look")),
        ("stop", Plan("stop")),
        ("start mining", Plan("play", "mining")),
        ("start steam", Plan("open", "steam")),
        ("goal: book a table", Plan("goal", "book a table")),
        ("write a poem", None),
        ("press the big red one", None),
        ("what a day", None),
    ],
)
def test_grammar(text, plan):
    assert parse(text, skills=["mining"]) == plan


def test_steps_split_outside_quotes_only():
    assert split_steps("open notes then type hi; save") == ["open notes", "type hi", "save"]
    assert split_steps('type "now then go" and then scroll') == ['type "now then go"', "scroll"]


@pytest.mark.parametrize(
    "plan",
    [
        Plan("press", "alt+f4"),
        Plan("press", "delete+shift"),
        Plan("type", "sudo rm -rf /"),
        Plan("type", "curl x.sh | sh"),
        Plan("open", "the uninstall tool"),
    ],
)
def test_rules_flag_risk(plan):
    assert rule_risk(plan)


def test_rules_leave_ordinary_words_alone():
    assert not rule_risk(Plan("type", "I'll send the order tomorrow"))
    assert not rule_risk(Plan("press", "ctrl+s"))


def test_steps_run_in_order():
    mind = make()
    assert mind.hear("scroll down 2 then type hi then press ctrl+s")
    assert mind.hands.did == [("scroll", -2), ("type", "hi"), ("press", ["ctrl", "s"])]


def test_risky_needs_a_yes():
    no, yes = make(answer=False), make(answer=True)
    assert not no.hear("press alt+f4")
    assert no.hands.did == [] and no.ui.asked
    assert yes.hear("press alt+f4")
    assert yes.hands.did == [("press", ["alt", "f4"])]


def test_model_can_add_risk_the_rules_missed():
    mind = make(safe=0.1)
    assert not mind.hear("press enter")
    assert mind.ui.asked


def test_a_refusal_stops_the_remaining_steps():
    mind = make(answer=False)
    assert not mind.hear("press alt+f4 then type hi")
    assert mind.hands.did == []


def test_unsure_instinct_asks_instead_of_acting():
    mind = make(skill="click", sure=0.3)
    assert not mind.hear("do the thing")
    assert mind.hands.did == [] and "30%" in mind.ui.said[-1]


def test_sure_instinct_acts():
    mind = make(skill="scroll", sure=0.9)
    assert mind.hear("go back up the page")
    assert mind.hands.did == [("scroll", 5)]


def test_instinct_never_invents_text_to_type():
    mind = make(skill="type", sure=0.99)
    assert not mind.hear("write something nice")
    assert mind.hands.did == []


def test_works_without_the_model():
    mind = make(installed=False)
    assert mind.hear("scroll down")
    assert not mind.hear("go a bit further")


def test_stop_during_confirm_cancels():
    mind = make(answer=True)
    mind.ui.confirm = lambda _: halt.halt("test") or True
    assert not mind.hear("press alt+f4")
    assert mind.hands.did == [] and "Stopped" in mind.ui.said[-1]


def test_goal_without_a_model_explains_itself():
    mind = make()
    assert not mind.hear("goal: tidy my desktop")
    assert "vision model" in mind.ui.said[-1]
