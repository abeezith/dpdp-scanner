"""Desktop window (Edge WebView2 via pywebview). The page calls Api methods."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import uuid

from . import __version__, dupes, index, mover, report
from . import settings as st
from .model import Item, Model, new_folder_ideas


def _open(path: str):
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


def ui_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "autofiler", "ui")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


class Api:
    def __init__(self):
        self.cfg = st.load()
        self.con = index.connect()
        self.model: Model | None = None
        self.window = None
        self.job = {"busy": False, "kind": "", "msg": "", "done": 0, "total": 0, "error": ""}
        self.results: list[dict] = []
        self.selftest: dict | None = None
        self.lock = threading.Lock()

    # ------------------------------------------------------------ helpers
    def _model(self) -> Model:
        if self.model is None:
            self.model = Model(self.con)
        return self.model

    def _run(self, kind: str, fn):
        if self.job["busy"]:
            return {"ok": False, "why": "busy"}
        self.job = {"busy": True, "kind": kind, "msg": "", "done": 0, "total": 0, "error": ""}

        def wrap():
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - shown in the window
                self.job["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                self.job["busy"] = False
        threading.Thread(target=wrap, daemon=True).start()
        return {"ok": True}

    # ------------------------------------------------------------ page API
    def init(self):
        row = self.con.execute("SELECT v FROM meta WHERE k='indexed_at'").fetchone()
        nf = self.con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        nd = self.con.execute("SELECT COUNT(*) FROM folders").fetchone()[0]
        return {"version": __version__, "settings": self.cfg, "home": st.home(),
                "indexed_at": time.strftime("%d %b %H:%M", time.localtime(float(row[0]))) if row else "",
                "indexed_files": nf, "indexed_folders": nd}

    def pick_folder(self):
        import webview
        res = self.window.create_file_dialog(webview.FOLDER_DIALOG) if self.window else None
        return res[0] if res else ""

    def save_settings(self, cfg: dict):
        merged = dict(self.cfg)
        merged.update({k: cfg[k] for k in ("inboxes", "roots", "exclude", "max_depth") if k in cfg})
        st.save(merged)
        self.cfg = st.load()
        return self.init()

    def start_index(self):
        def work():
            def prog(path, n):
                self.job["done"] = n
                self.job["msg"] = os.path.basename(path)
            res = index.build(self.con, self.cfg, progress=prog)
            with self.lock:
                self.model = Model(self.con)
            self.job["msg"] = (f"Indexed {res['files']} files in {res['folders']} folders "
                               f"({res['changed']} new or changed) in {res['seconds']} s")
        return self._run("index", work)

    def start_suggest(self):
        def work():
            paths = index.inbox_files(self.cfg)
            self.job["total"] = len(paths)
            m = self._model()
            out = []
            for n, p in enumerate(paths, 1):
                r = m.score(Item.from_path(p))
                r["size_kb"] = round(os.path.getsize(p) / 1024) if os.path.exists(p) else 0
                r["age_days"] = int((time.time() - os.path.getmtime(p)) / 86400) if os.path.exists(p) else 0
                out.append(r)
                self.job["done"] = n
                self.job["msg"] = os.path.basename(p)
            new_folder_ideas(out, m)
            self.job["msg"] = "checking for duplicates"
            dup = dupes.find(self.con, paths)
            for r in out:
                if r["path"] in dup:
                    copies = dup[r["path"]]
                    inbox_copies = [q for q in copies if q in dup]
                    r["duplicates"] = copies
                    # among identical inbox copies one stays; elsewhere-filed copies mean this one is spare
                    r["spare"] = (len(copies) > len(inbox_copies)) or dupes.keeper([r["path"]] + inbox_copies) != r["path"]
            self.results = out
            self.job["msg"] = f"{len(out)} files in your inbox"
        return self._run("suggest", work)

    def start_selftest(self):
        def work():
            self.selftest = self._model().self_test(300)
            s = self.selftest
            self.job["msg"] = f"Self-test: right folder first {s['top1']}%, in top 3 {s['top3']}% ({s['tested']} files)"
        return self._run("selftest", work)

    def status(self):
        return dict(self.job)

    def results_list(self):
        return self.results

    def accept(self, path: str, folder: str, rank: int = 0, batch: str | None = None):
        try:
            res = mover.move(self.con, path, folder, batch=batch, rank=rank)
        except (mover.MoveError, OSError) as exc:
            return {"ok": False, "why": str(exc)}
        m = self._model()
        m.learn(Item.from_path(res["dst"], read_contents=False), folder)
        self.results = [r for r in self.results if r["path"] != path]
        return {"ok": True, **res}

    def accept_sure(self):
        batch = uuid.uuid4().hex[:10]
        done, failed = 0, []
        for r in [r for r in self.results if r["band"] == "Sure" and r["suggestions"]]:
            res = self.accept(r["path"], r["suggestions"][0]["folder"], 0, batch)
            if res["ok"]:
                done += 1
            else:
                failed.append({"name": r["name"], "why": res["why"]})
        return {"moved": done, "failed": failed, "batch": batch}

    def other_folder(self, path: str):
        folder = self.pick_folder()
        if not folder:
            return {"ok": False, "why": "cancelled"}
        return self.accept(path, folder, rank=-1)

    def create_group(self, name: str, parent: str | None = None):
        """Make a new project folder and file every inbox file of that group into it."""
        parent = parent or self.pick_folder()
        if not parent:
            return {"ok": False, "why": "cancelled"}
        safe = "".join(c for c in name if c not in '<>:"/\\|?*').strip() or "New project"
        folder = os.path.join(parent, safe)
        os.makedirs(folder, exist_ok=True)
        return self._move_group(name, folder)

    def apply_group(self, name: str, folder: str | None = None):
        """File every inbox file of a group into an EXISTING folder (picked, or given)."""
        folder = folder or self.pick_folder()
        if not folder:
            return {"ok": False, "why": "cancelled"}
        return self._move_group(name, folder)

    def group_left(self, name: str) -> int:
        return sum(1 for r in self.results if r.get("group", {}).get("name") == name)

    def move_spares(self):
        """Move spare duplicate copies into a 'Duplicates (AutoFiler)' folder in their inbox. Nothing is deleted."""
        batch = uuid.uuid4().hex[:10]
        moved, failed = 0, []
        for r in [r for r in self.results if r.get("spare")]:
            box = os.path.join(os.path.dirname(r["path"]), "Duplicates (AutoFiler)")
            os.makedirs(box, exist_ok=True)
            try:
                res = mover.move(self.con, r["path"], box, batch=batch, rank=-3)
            except (mover.MoveError, OSError):
                res = None
            if res:
                moved += 1
                self.results = [x for x in self.results if x["path"] != r["path"]]
            else:
                failed.append(r["name"])
        return {"ok": True, "moved": moved, "failed": failed, "batch": batch}

    def _move_group(self, name: str, folder: str):
        batch = uuid.uuid4().hex[:10]
        moved, failed = 0, []
        for r in [r for r in self.results if r.get("group", {}).get("name") == name]:
            res = self.accept(r["path"], folder, -2, batch)
            if res["ok"]:
                moved += 1
            else:
                failed.append({"name": r["name"], "why": res["why"]})
        return {"ok": True, "folder": folder, "moved": moved, "failed": failed, "batch": batch}

    def skip(self, path: str):
        self.results = [r for r in self.results if r["path"] != path]
        return {"ok": True}

    def history(self):
        return mover.history(self.con)

    def undo(self, move_id: int | None = None, batch: str | None = None):
        res = mover.undo(self.con, move_id, batch)
        with self.lock:
            self.model = None
        return res

    def open_path(self, path: str):
        if os.path.exists(path):
            _open(path)
            return True
        return False

    def open_report(self):
        paths = [r["path"] for r in self.results]
        out = report.write(self.results, os.path.join(st.home(), "reports"), self.selftest,
                           report.census(paths, [r["site"] for r in self.results]))
        _open(out)
        return out


def main() -> int:
    if "--selftest" in sys.argv:  # used by the build to check the exe has its parts
        out = sys.argv[sys.argv.index("--selftest") + 1]
        lines = [f"autofiler {__version__}"]
        try:
            import webview  # noqa: F401
            lines.append("webview: yes")
        except ImportError:
            lines.append("webview: no")
        lines.append("ui: " + ("yes" if os.path.exists(os.path.join(ui_dir(), "index.html")) else "no"))
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        return 0
    import webview
    api = Api()
    win = webview.create_window(f"AutoFiler {__version__}", os.path.join(ui_dir(), "index.html"),
                                js_api=api, width=1180, height=780, min_size=(900, 600))
    api.window = win
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
