"""PF Desktop Tools: home window with a tile for each tool installed by Setup.

Each tool is its own program in tools\\<id>\\. The launcher only finds and starts
them, so tools keep their own windows, settings and updates."""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys

__version__ = "1.1.0"

TOOLS = [
    {"id": "dpdp-scanner", "name": "DPDP PII Scanner", "exe": "DPDP-Scanner-v*.exe",
     "blurb": "Find personal data in files and local databases. Report only, files never changed.",
     "extra": {"pattern": os.path.join("tesseract", "tesseract.exe"), "label": "Hindi + English OCR"}},
    {"id": "autofiler", "name": "AutoFiler", "exe": "AutoFiler-v*.exe",
     "blurb": "Suggests the right project folder for each download; one click files it, every move can be undone."},
    {"id": "cleanup", "name": "PF Cleanup", "exe": "PF-Cleanup-v*.exe",
     "blurb": "Finds temp files, old installers, unzipped archives, duplicates and old versions. Moves them to a bin you empty; never deletes."},
]


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def ui_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)
    return os.path.join(base, "ui") if base else os.path.join(app_dir(), "ui")


def _ver(path: str) -> str:
    m = re.search(r"-v(\d+(?:\.\d+)+)\.exe$", path, re.IGNORECASE)
    return m.group(1) if m else ""


def find_tools(root: str | None = None) -> list[dict]:
    root = root or os.path.join(app_dir(), "tools")
    out = []
    for t in TOOLS:
        hits = sorted(glob.glob(os.path.join(root, t["id"], t["exe"])),
                      key=lambda p: tuple(int(x) for x in _ver(p).split(".") if x.isdigit()))
        exe = hits[-1] if hits else ""
        row = {k: v for k, v in t.items() if k != "extra"}
        row.update({"installed": bool(exe), "path": exe, "version": _ver(exe) if exe else ""})
        if t.get("extra"):
            row["extra_label"] = t["extra"]["label"]
            row["extra_on"] = bool(exe) and os.path.isfile(os.path.join(root, t["id"], t["extra"]["pattern"]))
        out.append(row)
    return out


class Api:
    def init(self):
        return {"version": __version__, "tools": find_tools()}

    def launch(self, tool_id: str):
        t = next((x for x in find_tools() if x["id"] == tool_id and x["installed"]), None)
        if not t:
            return {"ok": False, "why": "not installed"}
        subprocess.Popen([t["path"]], cwd=os.path.dirname(t["path"]),
                         creationflags=0x00000008 if sys.platform == "win32" else 0)  # DETACHED_PROCESS
        return {"ok": True}

    def modify(self):
        """Open Setup again (Windows 'Add or remove components')."""
        setups = glob.glob(os.path.join(app_dir(), "unins*.exe"))
        if sys.platform == "win32":
            os.startfile("ms-settings:appsfeatures")  # type: ignore[attr-defined]
        return {"ok": True, "uninstaller": bool(setups)}


def main() -> int:
    if "--selftest" in sys.argv:
        out = sys.argv[sys.argv.index("--selftest") + 1]
        lines = [f"launcher {__version__}", "ui: " + ("yes" if os.path.exists(os.path.join(ui_dir(), "index.html")) else "no")]
        lines += [f"{t['id']}: {'yes ' + t['version'] if t['installed'] else 'no'}" for t in find_tools()]
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        return 0
    import webview
    webview.create_window("PF Desktop Tools", os.path.join(ui_dir(), "index.html"), js_api=Api(),
                          width=820, height=680, min_size=(640, 460))
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
