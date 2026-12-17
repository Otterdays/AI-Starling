import pytest

from starling import config, halt
from starling.body import apps
from starling.body.ears import after_wake_word
from starling.body.hands import parse_keys
from starling.cli import parser
from starling.instinct.client import describe, yes_no


def test_settings_merge_and_reject_typos(tmp_path):
    file = tmp_path / "config.toml"
    file.write_text('[cortex]\nmodel = "x"\n[apps]\nnotes = "obsidian"\n')
    merged = config.load(file)
    assert merged["cortex"]["model"] == "x" and merged["cortex"]["enabled"] is False
    assert merged["apps"] == {"notes": "obsidian"}
    file.write_text("[safety]\nconfrim = 'never'\n")
    with pytest.raises(SystemExit, match="confrim"):
        config.load(file)


def test_private_and_cautious_by_default():
    settings = config.load()
    assert settings["safety"]["confirm"] == "risky"
    assert settings["cortex"]["enabled"] is False and settings["cortex"]["confirm"] == "always"
    assert settings["ears"]["enabled"] is False and settings["ears"]["engine"] == "whisper"


def test_keys():
    assert parse_keys("Control + Shift + T") == ["ctrl", "shift", "t"]
    assert parse_keys("page down") == ["pagedown"]
    assert parse_keys("the any key") is None


def test_app_names_match_whole_words():
    names = ["firefox web browser", "visual studio code", "firefox"]
    assert apps.match("firefox", names) == "firefox"
    assert apps.match("code", names) == "visual studio code"
    assert apps.match("cod", names) is None


def test_opening_never_runs_a_command_line(monkeypatch):
    ran = []
    monkeypatch.setattr(apps, "_run", lambda command: ran.append(command) or False)
    monkeypatch.setattr(apps, "installed", dict)
    for text in ("rm -rf /", "bash", "x.sh; reboot", "file:///etc/passwd", "javascript:alert(1)"):
        assert apps.open_thing(text) is None
    assert ran == []


def test_web_addresses_open(monkeypatch):
    opened = []
    monkeypatch.setattr(apps.webbrowser, "open", lambda url: opened.append(url) or True)
    monkeypatch.setattr(apps, "installed", dict)
    apps.open_thing("example.com/page")
    apps.open_thing("YouTube please")
    assert opened == ["https://example.com/page", "https://www.youtube.com"]


def test_wake_word():
    assert after_wake_word("Hey Starling, open the browser.", "starling") == "open the browser."
    assert after_wake_word("Starling?", "starling") == ""
    assert after_wake_word("open the browser", "starling") is None


def test_answers_read_as_plain_text():
    assert "yes (P(yes) = 91%)" in describe(yes_no("Refund?"), {"type": "noul", "noul": 0.91})


def test_every_command_parses():
    assert parser().parse_args(["train", "mining", "--grow", "384"]).grow == 384
    assert parser().parse_args(["do", "scroll", "down"]).words == ["scroll", "down"]


def test_echoed_keys_are_only_dropped_on_linux(monkeypatch):
    monkeypatch.setattr(halt.sys, "platform", "linux")
    assert halt._echo(True) and not halt._echo(False)
    monkeypatch.setattr(halt.sys, "platform", "win32")
    assert not halt._echo(True)
