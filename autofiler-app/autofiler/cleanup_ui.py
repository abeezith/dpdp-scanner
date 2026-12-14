"""Cleanup window: review what can go, move ticked items to the Cleanup bin, undo."""
from __future__ import annotations

import os
import sys
import threading
import uuid

from . import __version__, cleanup, index, mover
from .webui import _open, ui_dir


class CleanupApi:
    def __init__(self):
        self.con = index.connect()
        self.window = None
        self.found: list[cleanup.Finding] = []
        self.job = {"busy": False, "msg": "", "done": 0, "error": ""}
        self.folders = cleanup.default_folders()

    def init(self):
        return {"version": __version__, "folders": self.folders, "categories": cleanup.CATEGORIES}

    def pick_folder(self):
        import webview
        res = self.window.create_file_dialog(webview.FOLDER_DIALOG) if self.window else None
        return res[0] if res else ""

    def set_folders(self, folders: list[str]):
        self.folders = [f for f in folders if f]
        return self.folders

    def start_scan(self, include_temp: bool = True):
        if self.job["busy"]:
            return {"ok": False}
        self.job = {"busy": True, "msg": "", "done": 0, "error": ""}

        def work():
            try:
                def prog(d, n):
                    self.job["done"] = n
                    self.job["msg"] = d
                self.found = cleanup.scan(self.con, cleanup.Options(self.folders, include_temp), prog)
                total = sum(f.size for f in self.found)
                self.job["msg"] = f"{len(self.found)} items, {total / 1e9:.2f} GB could be freed"
            except Exception as exc:  # noqa: BLE001
                self.job["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                self.job["busy"] = False
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def status(self):
        return dict(self.job)

    def results(self):
        return {"items": [f.as_dict() for f in self.found], "summary": cleanup.summary(self.found)}

    def move_to_bin(self, paths: list[str]):
        batch = uuid.uuid4().hex[:10]
        want = set(paths)
        moved, freed, failed, done = 0, 0, [], set()
        # folders last, so files inside a ticked empty-folder parent are not affected
        for f in sorted([f for f in self.found if f.path in want], key=lambda f: f.is_dir):
            try:
                mover.move(self.con, f.path, cleanup.bin_dir(f.path), batch=batch, rank=-4,
                           make_folder=True, allow_dir=f.is_dir, allow_partial=True)
                moved += 1
                freed += f.size
                done.add(f.path)
            except (mover.MoveError, OSError) as exc:
                failed.append({"name": os.path.basename(f.path), "why": str(exc)})
        self.found = [f for f in self.found if f.path not in done]
        return {"moved": moved, "bytes": freed, "failed": failed, "batch": batch,
                "bin": cleanup.bin_dir(os.path.expanduser("~"))}

    def undo(self, batch: str | None = None):
        return mover.undo(self.con, None, batch)

    def open_path(self, path: str):
        target = path if os.path.exists(path) else os.path.dirname(path)
        if os.path.exists(target):
            _open(target)
            return True
        return False

    def open_bin(self):
        p = os.path.dirname(cleanup.bin_dir(os.path.expanduser("~")))
        os.makedirs(p, exist_ok=True)
        _open(p)
        return p


def main() -> int:
    if "--selftest" in sys.argv:
        out = sys.argv[sys.argv.index("--selftest") + 1]
        ok = os.path.exists(os.path.join(ui_dir(), "cleanup.html"))
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(f"cleanup {__version__}\nui: {'yes' if ok else 'no'}\n")
        return 0
    import webview
    api = CleanupApi()
    api.window = webview.create_window(f"PF Cleanup {__version__}", os.path.join(ui_dir(), "cleanup.html"),
                                       js_api=api, width=1180, height=780, min_size=(900, 600))
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
