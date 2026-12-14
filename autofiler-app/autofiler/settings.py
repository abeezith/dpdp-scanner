"""Settings and data folder. Everything stays on this machine."""
from __future__ import annotations

import json
import os
import sys

DEFAULTS = {
    "inboxes": [],          # folders where downloads pile up (top-level files only)
    "roots": [],            # folders that hold project folders
    "exclude": [],          # folder paths never suggested or indexed
    "max_depth": 3,         # project folders up to this many levels below a root (1 to 6)
    "max_text_mb": 25,      # larger files are matched by name and source only
}

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "$recycle.bin",
             "system volume information", ".idea", ".vscode", "_claude_review",
             # system folders, so a whole drive (C:\\ or E:\\) can be a root
             "windows", "program files", "program files (x86)", "programdata", "appdata",
             "$windows.~bt", "$windows.~ws", "recovery", "msocache", "perflogs", "intel", "amd",
             "nvidia", "onedrivetemp", "config.msi", "duplicates (autofiler)"}


def home() -> str:
    env = os.environ.get("AUTOFILER_HOME")
    if env:
        base = env
    elif sys.platform == "win32":
        base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "AutoFiler")
    else:
        base = os.path.join(os.path.expanduser("~"), ".autofiler")
    os.makedirs(base, exist_ok=True)
    return base


def path() -> str:
    return os.path.join(home(), "settings.json")


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        with open(path(), encoding="utf-8") as fh:
            cfg.update(json.load(fh))
    except (OSError, ValueError):
        pass
    if not cfg["inboxes"]:
        dl = default_downloads()
        if dl:
            cfg["inboxes"] = [dl]
    return cfg


def save(cfg: dict) -> None:
    clean = {k: cfg.get(k, v) for k, v in DEFAULTS.items()}
    clean["inboxes"] = [os.path.normpath(p) for p in clean["inboxes"] if p]
    clean["roots"] = [os.path.normpath(p) for p in clean["roots"] if p]
    clean["exclude"] = [os.path.normpath(p) for p in clean["exclude"] if p]
    with open(path(), "w", encoding="utf-8") as fh:
        json.dump(clean, fh, indent=2, ensure_ascii=False)


def default_downloads() -> str | None:
    p = os.path.join(os.path.expanduser("~"), "Downloads")
    return p if os.path.isdir(p) else None


def norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))
