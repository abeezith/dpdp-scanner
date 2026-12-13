"""Modern desktop UI: HTML/CSS in a native window (Edge WebView2 via pywebview).

Falls back to the Tkinter UI (gui.py) when pywebview or WebView2 is missing.
The page talks to ``Api`` below; nothing leaves the machine except the
explicit "Send report" call.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading

from . import __version__, config, media, ocr, report, upload
from .scanner import ScanConfig, Scanner, all_drives, default_roots


def _open(path: str):
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


def _ui_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "dpdp_scanner", "ui")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


class Api:
    """Methods called from the page (window.pywebview.api.*). All return JSON-able data."""

    def __init__(self):
        self.cfg0 = config.load()
        self.scanner: Scanner | None = None
        self.worker: threading.Thread | None = None
        self.last_report: dict | None = None
        self.error = ""
        self.window = None  # set by main()

    # ---------------------------------------------------------- setup
    def init(self):
        return {
            "version": __version__,
            "roots": default_roots(),
            "ocr_available": ocr.available(),
            "faces_available": media.faces_available(),
            "ocr": bool(self.cfg0["ocr"] and ocr.available()),
            "include_appdata": bool(self.cfg0["include_appdata"]),
            "max_file_mb": int(self.cfg0["max_file_mb"]),
            "output_dir": self.cfg0["output_dir"],
            "can_send": bool(self.cfg0["server_url"]),
            "server_url": self.cfg0["server_url"],
        }

    def pick_folder(self):
        if self.window is None:
            return None
        import webview
        res = self.window.create_file_dialog(getattr(webview, "FOLDER_DIALOG", 20))
        if res:
            return os.path.normpath(res[0] if isinstance(res, (list, tuple)) else res)
        return None

    def all_drives(self):
        return all_drives()

    # ---------------------------------------------------------- scanning
    def running(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def start_scan(self, opts: dict):
        if self.running():
            return {"ok": False, "error": "A scan is already running."}
        roots = [r for r in (opts.get("roots") or []) if r]
        if not roots:
            return {"ok": False, "error": "Add at least one folder."}
        cfg = ScanConfig(roots=roots, ocr=bool(opts.get("ocr")), include_appdata=bool(opts.get("include_appdata")),
                         max_file_mb=int(opts.get("max_file_mb") or 100), quick=opts.get("mode") == "quick")
        self.clear()
        self.scanner = Scanner(cfg)

        def run():
            try:
                self.scanner.run()
                self._write_report()
            except Exception as e:  # pragma: no cover
                self.error = str(e)
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()
        return {"ok": True}

    def stop(self):
        if self.scanner:
            self.scanner.stop.set()
        return True

    def toggle_db(self, idx: int):
        if self.scanner and 0 <= idx < len(self.scanner.state.dbs):
            d = self.scanner.state.dbs[idx]
            if d.scannable and not d.scanned:
                d.selected = not d.selected
        return True

    def scan_dbs(self):
        if not self.scanner or self.running():
            return {"ok": False}
        self.scanner.stop.clear()

        def run():
            self.scanner.scan_selected_dbs()
            self._write_report()
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()
        return {"ok": True}

    def _write_report(self):
        try:
            prev = self.last_report["folder"] if self.last_report else None
            self.last_report = report.write(self.scanner.state, self.scanner.cfg, self.cfg0["output_dir"], prev)
        except OSError as e:
            self.error = f"Could not save the report: {e}"

    def clear(self):
        if self.running():
            return False
        self.scanner = None
        self.last_report = None
        self.error = ""
        return True

    # ---------------------------------------------------------- state
    def state(self):
        sc = self.scanner
        running = self.running()
        if sc is None:
            return {"running": False, "started": False, "results": [], "dbs": [], "tiles": None,
                    "report_folder": None, "error": self.error}
        st = sc.state
        withpii = [r for r in st.results if r.counts]
        results = []
        for i, r in enumerate(st.results):
            if not r.counts:
                continue
            results.append({
                "id": i, "risk": r.risk, "name": r.name, "ftype": r.ftype, "path": r.path,
                "count": r.total,
                "types": [[t, n] for t, n in sorted(r.counts.items(), key=lambda x: -x[1])],
            })
        dbs = [{"id": i, "kind": d.kind, "path": d.path, "note": d.note, "scannable": d.scannable,
                "selected": d.selected, "scanned": d.scanned} for i, d in enumerate(st.dbs)]
        return {
            "running": running, "started": True, "stopped": st.stopped,
            "phase": "scan" if st.files_total else "list",
            "files_seen": st.files_seen, "files_total": st.files_total, "files_scanned": st.files_scanned,
            "current": st.current,
            "tiles": {"scanned": st.files_scanned, "pii": len(withpii),
                      "high": sum(1 for r in withpii if r.risk == "high"),
                      "items": sum(r.total for r in withpii), "dbs": len(st.dbs)},
            "results": results, "dbs": dbs,
            "report_folder": self.last_report["folder"] if self.last_report and not running else None,
            "error": self.error,
        }

    def details(self, idx: int):
        if not self.scanner or not (0 <= idx < len(self.scanner.state.results)):
            return None
        r = self.scanner.state.results[idx]
        return {
            "name": r.name, "path": r.path, "ftype": r.ftype, "risk": r.risk, "count": r.total,
            "modified": r.modified, "size": r.size, "notes": r.notes, "languages": list(r.languages),
            "findings": [{"type": f.pii_type, "category": f.category, "confidence": f.confidence,
                          "location": f.location, "hint": f.masked, "count": f.count} for f in r.findings[:500]],
        }

    # ---------------------------------------------------------- report
    def open_report(self):
        if self.last_report:
            _open(os.path.join(self.last_report["folder"], "report.html"))

    def open_folder(self):
        if self.last_report:
            _open(self.last_report["folder"])

    def open_file_location(self, path: str):
        folder = os.path.dirname(path)
        if os.path.isdir(folder):
            if sys.platform == "win32" and os.path.exists(path):
                subprocess.run(["explorer", "/select,", path])
            else:
                _open(folder)

    def send_report(self):
        if not self.last_report:
            return {"ok": False, "message": "Run a scan first."}
        try:
            res = upload.send(os.path.join(self.last_report["folder"], "report.json"),
                              self.cfg0["server_url"], self.cfg0["server_token"])
            return {"ok": True, "message": f"Report sent. Server replied: {res}"}
        except Exception as e:
            return {"ok": False, "message": f"Could not send the report: {e}"}


def main() -> int:
    import webview
    api = Api()
    win = webview.create_window(
        f"DPDP PII Scanner {__version__}", url=os.path.join(_ui_dir(), "index.html"), js_api=api,
        width=1280, height=820, min_size=(1024, 680), background_color="#F4F7FB")
    api.window = win
    gui = "edgechromium" if sys.platform == "win32" else None
    webview.start(gui=gui, debug=bool(os.environ.get("DPDP_DEBUG")))
    return 0
