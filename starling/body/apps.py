"""Opening things: installed apps by name, and web addresses. Nothing else.

He never runs a raw command line. A name has to match your [apps] setting, a
built-in alias, or an app the operating system already lists in its menu.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

SITE = re.compile(r"^(https?://)?([a-z0-9-]+\.)+[a-z]{2,}(:\d+)?(/\S*)?$", re.I)
SITES = {
    "github": "https://github.com", "gmail": "https://mail.google.com",
    "google": "https://www.google.com", "wikipedia": "https://www.wikipedia.org",
    "youtube": "https://www.youtube.com",
}  # fmt: skip
BROWSER = {"browser", "web browser", "the internet", "internet"}
if sys.platform == "win32":
    ALIASES = {
        "calculator": ["calc.exe"], "editor": ["notepad.exe"], "files": ["explorer.exe"],
        "notepad": ["notepad.exe"], "settings": ["explorer.exe", "ms-settings:"], "terminal": ["wt.exe"],
    }  # fmt: skip
else:
    ALIASES = {
        "calculator": ["gnome-calculator"], "editor": ["gnome-text-editor"], "files": ["nautilus"],
        "notepad": ["gnome-text-editor"], "settings": ["gnome-control-center"],
        "terminal": ["x-terminal-emulator"],
    }  # fmt: skip


def _clean(name: str) -> str:
    name = re.sub(r"[.!?]+$", "", name.strip().lower())
    name = re.sub(r"^(up |the |my |a |an )+", "", name)
    return re.sub(r"( app| application| program| website| for me| please)+$", "", name).strip()


def installed() -> dict[str, Path]:
    """App names from the Start menu (Windows) or .desktop entries (Linux)."""
    found: dict[str, Path] = {}
    if sys.platform == "win32":
        for root in (os.environ.get("PROGRAMDATA"), os.environ.get("APPDATA")):
            if root:
                for link in (Path(root) / "Microsoft/Windows/Start Menu/Programs").rglob("*.lnk"):
                    found.setdefault(link.stem.lower(), link)
        return found
    data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    roots = [Path.home() / ".local/share", *map(Path, data.split(":"))]
    roots += [Path("/var/lib/flatpak/exports/share"), Path("/var/lib/snapd/desktop")]
    for root in roots:
        for entry in sorted((root / "applications").glob("*.desktop")):
            main = entry.read_text(encoding="utf-8", errors="ignore").split("\n[Desktop Action")[0]
            name = re.search(r"^Name=(.+)$", main, re.M)
            if name and not re.search(r"^NoDisplay=true", main, re.M):
                found.setdefault(name[1].strip().lower(), entry)
    return found


def match(name: str, names) -> str | None:
    """Exact name first, then the shortest one that contains it as whole words."""
    if name in names:
        return name
    hits = [n for n in names if re.search(rf"\b{re.escape(name)}\b", n)]
    return min(hits, key=len) if len(name) > 2 and hits else None


def match_in(text: str, names) -> str | None:
    """The longest known name that appears in the text as whole words."""
    hits = [n for n in names if len(n) > 2 and re.search(rf"\b{re.escape(n)}\b", text)]
    return max(hits, key=len, default=None)


def open_thing(name: str, extra: dict[str, str] | None = None) -> str | None:
    """Open it and return what was opened, or None if he does not know the name."""
    name = _clean(name)
    extra = {k.lower(): v for k, v in (extra or {}).items()}
    if name in extra:
        target = extra[name]
        if SITE.match(target):
            return _browse(target)
        return name if _run([target]) else None
    if name in BROWSER:
        return _browse("https://www.google.com") and "your browser"
    if name in ALIASES and _run(ALIASES[name]):
        return name
    apps = installed()
    hit = match(name, apps)
    if hit:
        _launch(apps[hit])
        return hit
    if name in SITES:
        return _browse(SITES[name]) and name
    return _browse(name) if SITE.match(name) else None


def _browse(address: str) -> str | None:
    url = address if address.startswith(("http://", "https://")) else f"https://{address}"
    return address if webbrowser.open(url) else None


def _run(command: list[str]) -> bool:
    program = shutil.which(command[0])
    if not program:
        return False
    quiet = subprocess.DEVNULL
    subprocess.Popen([program, *command[1:]], stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True)
    return True


def _launch(entry: Path) -> None:
    if sys.platform == "win32":
        os.startfile(entry)
    else:
        _run(["gtk-launch", entry.name]) or _run(["gio", "launch", str(entry)])
