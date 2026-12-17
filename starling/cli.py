"""`starling` with no arguments wakes him up. Everything else is a subcommand."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys

from starling import __version__, config, halt


class Terminal:
    """A face for people who live in the terminal."""

    def say(self, text: str, mood: str = "idle") -> None:
        print(f"starling: {text}")

    def mood(self, mood: str) -> None:
        pass

    def confirm(self, text: str) -> bool:
        if not sys.stdin.isatty():
            print(f"starling: {text} Not without a yes, and there is no terminal to ask.")
            return False
        return input(f"starling: {text} [y/N] ").strip().lower() in ("y", "yes")


def wake(_) -> int:
    from starling.face.window import wake as show

    return show(config.load())


def do(args) -> int:
    from starling.mind import Mind

    settings = config.load()
    if args.yes:
        settings["safety"]["confirm"] = "never"
        settings["cortex"]["confirm"] = "never"
    halt.watch_hotkey(settings["safety"]["stop_hotkey"])
    return 0 if Mind(Terminal(), settings).hear(" ".join(args.words)) else 1


def judge(args) -> int:
    from starling.instinct.client import Instinct, describe, pick, score, yes_no

    questions = {f"yes{i}": yes_no(q) for i, q in enumerate(args.yes or [], 1)}
    for kind, build, given in (("pick", pick, args.pick), ("score", score, args.score)):
        for i, (question, *options) in enumerate(given or [], 1):
            if len(options) < 2:
                raise SystemExit(f"--{kind} needs a question and at least two options")
            questions[f"{kind}{i}"] = build(question, options)
    if not questions:
        raise SystemExit("Add at least one of --yes, --pick or --score")
    instinct = Instinct(config.load()["instinct"]["port"])
    if not instinct.up():
        print("Loading the model (up to a minute)...", file=sys.stderr)
        instinct.start()
    out = instinct.ask(sys.stdin.read() if args.text == "-" else args.text, questions)
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        for name, answer in out["answers"].items():
            print(describe(questions[name], answer))
    return 0


def instinct(args) -> int:
    from starling.instinct.client import Instinct

    server = Instinct(config.load()["instinct"]["port"])
    if args.what == "start":
        print("Loading the model (up to a minute)...")
        server.start()
        print(f"Ready: {server.url}")
    elif args.what == "stop":
        print("Stopped" if server.stop() else "Not running")
    else:
        print(f"Running: {server.url}" if server.up() else "Not running")
    return 0


def need_torch() -> None:
    if importlib.util.find_spec("torch") is None:
        raise SystemExit(f"Learned skills need PyTorch. Run: {config.install_hint('apprentice')}")


def teach(args) -> int:
    from starling.apprentice.recorder import record

    print(f"Recording {args.skill} in 3 seconds. Do it the way you want him to. F8 stops and saves.")
    print("This saves small pictures of your whole primary screen, plus your keys and mouse, on this computer.")
    path = record(args.skill, seconds=args.seconds)
    print(f"Saved {path}\nNext: starling train {args.skill}" if path else "Nothing recorded.")
    return 0 if path else 1


def train(args) -> int:
    need_torch()
    from starling.apprentice.train import train as fit

    fit(args.skill, args.epochs, args.grow)
    print(f"Next: starling play {args.skill}")
    return 0


def play(args) -> int:
    need_torch()
    from starling.apprentice.play import play as perform

    halt.watch_hotkey(config.load()["safety"]["stop_hotkey"])
    fixed = perform(args.skill, args.temp, seconds=args.seconds)
    if fixed:
        print(f"Saved {fixed} corrected frames. Next: starling train {args.skill}")
    return 0


def skills(_) -> int:
    from starling.apprentice.space import learned

    folders = sorted(p.name for p in config.SKILLS.glob("*") if p.is_dir())
    ready = learned()
    for name in folders:
        sessions = len(list((config.SKILLS / name).glob("*.npz")))
        print(f"{name:20} {sessions} recording{'s' * (sessions != 1)}, {'ready' if name in ready else 'not trained'}")
    if not folders:
        print("None yet. Show him something: starling teach NAME")
    return 0


def settings(_) -> int:
    print(config.write_template())
    return 0


def doctor(_) -> int:
    """Check what works on this computer, and say how to fix what does not."""
    bad = 0

    def report(ok: bool, name: str, note: str = "", required: bool = True) -> None:
        nonlocal bad
        bad += required and not ok
        print(f"{'ok  ' if ok else 'FAIL' if required else 'off '} {name}{': ' + note if note else ''}")

    def has(*modules: str) -> bool:
        return all(importlib.util.find_spec(m) for m in modules)

    loaded = config.load()
    wayland = sys.platform.startswith("linux") and bool(os.environ.get("WAYLAND_DISPLAY"))
    fix = "Wayland blocks screen and input access. Log in to an Xorg desktop, such as Xfce."
    report(not wayland, "session", fix if wayland else "")
    try:
        from starling.body.eyes import Eyes

        eyes = Eyes()
        picture = eyes.look()
        blank = picture.getextrema() == ((0, 0),) * 3
        report(not blank, "eyes", "the screenshot is all black" if blank else f"{picture.width}x{picture.height}")
    except Exception as exc:
        report(False, "eyes", str(exc))
    try:
        from pynput import mouse

        report(mouse.Controller().position is not None, "hands")
    except Exception as exc:
        report(False, "hands", str(exc))
    listener = halt.watch_hotkey(loaded["safety"]["stop_hotkey"])
    report(listener is not None, "stop hotkey", loaded["safety"]["stop_hotkey"])
    report(has("laya"), "instinct", "" if has("laya") else config.install_hint("instinct"), required=False)
    report(has("torch"), "apprentice", "" if has("torch") else config.install_hint("apprentice"), required=False)
    ears = has("speech_recognition", "faster_whisper", "pyaudio")
    report(ears, "ears", "" if ears else config.install_hint("ears"), required=False)
    report(loaded["cortex"]["enabled"], "cortex", loaded["cortex"]["model"] or "no vision model set", required=False)
    from starling import resources

    hw = resources.detect()
    budget = resources.plan(loaded, hw)
    active = resources.SlotManager(budget.ram_ceiling_mb).active()
    slot_note = ", ".join(f"{s.name} ({s.est_ram_mb} MiB)" for s in active) or "none"
    report(
        True,
        "resources",
        f"profile={budget.profile}, threads={budget.threads}/{hw.physical_cores}p, "
        f"ram_ceiling={budget.ram_ceiling_mb}/{hw.ram_total_mb} MiB, gpu={budget.gpu_backend}, slots={slot_note}",
        required=False,
    )
    return 1 if bad else 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="starling", description="A desktop agent who learns by watching you.")
    ap.add_argument("--version", action="version", version=__version__)
    ap.set_defaults(run=wake)
    sub = ap.add_subparsers(metavar="command")

    def add(name: str, run, text: str) -> argparse.ArgumentParser:
        command = sub.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        return command

    add("config", settings, "create the settings file if needed and print its path")
    p = add("do", do, "carry out one command without the face")
    p.add_argument("words", nargs="+", help='for example: "open the editor then type hello"')
    p.add_argument("--yes", action="store_true", help="never ask before acting")
    add("doctor", doctor, "check what works on this computer")
    p = add("instinct", instinct, "run the decision server and its web page")
    p.add_argument("what", choices=["start", "status", "stop"])
    p = add("judge", judge, "ask the decision model about a text")
    p.add_argument("text", help="text to judge, or - for stdin")
    p.add_argument("--yes", action="append", metavar="QUESTION", help="yes/no question")
    p.add_argument("--pick", action="append", nargs="+", metavar="ARG", help="question, then 2+ options")
    p.add_argument("--score", action="append", nargs="+", metavar="ARG", help="question, then levels low to high")
    p.add_argument("--json", action="store_true", help="print the raw response")
    p = add("play", play, "perform a learned skill")
    p.add_argument("skill")
    p.add_argument("--temp", type=float, default=0.5, help="0 is steady, 1 is loose (default 0.5)")
    p.add_argument("--seconds", type=float, help="stop by himself after this long")
    add("skills", skills, "list what he has been taught")
    p = add("teach", teach, "record yourself doing something")
    p.add_argument("skill", help="a short name, such as mining")
    p.add_argument("--seconds", type=float, help="stop by himself after this long")
    p = add("train", train, "learn from the recordings of a skill")
    p.add_argument("skill")
    p.add_argument("--epochs", type=int, default=30, help="passes over the recordings (default 30)")
    p.add_argument("--grow", type=int, default=0, metavar="UNITS", help="widen his memory first (it starts at 256)")
    add("wake", wake, "put him on your desktop (the default)")
    return ap


def main(argv: list[str] | None = None) -> None:
    from starling.instinct.client import InstinctError

    args = parser().parse_args(argv)
    try:
        raise SystemExit(args.run(args))
    except InstinctError as exc:
        raise SystemExit(str(exc)) from exc
    except (halt.Halted, KeyboardInterrupt):
        raise SystemExit("Stopped.") from None
