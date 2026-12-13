"""Desktop UI (Tkinter + Sun Valley theme for a Windows 11 look)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__, config, ocr, report, upload
from .scanner import ScanConfig, Scanner, all_drives, default_roots

PAD = 10
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
ACCENT = "#1f5fbf"
RISK_COLORS = {"high": "#c0392b", "medium": "#b9770e", "low": "#2e6da4", "none": "#6b7280"}


def _open(path: str):
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


def _apply_theme(root: tk.Tk) -> ttk.Style:
    try:
        import sv_ttk
        sv_ttk.set_theme("light")
    except Exception:
        try:
            ttk.Style(root).theme_use("vista" if sys.platform == "win32" else "clam")
        except tk.TclError:
            pass
    st = ttk.Style(root)
    st.configure(".", font=(FONT, 10))
    st.configure("Title.TLabel", font=(FONT, 18, "bold"))
    st.configure("Sub.TLabel", font=(FONT, 10), foreground="#5b6475")
    st.configure("TileNum.TLabel", font=(FONT, 20, "bold"))
    st.configure("TileText.TLabel", font=(FONT, 9), foreground="#5b6475")
    st.configure("Treeview", rowheight=28, font=(FONT, 10))
    st.configure("Treeview.Heading", font=(FONT, 10, "bold"))
    return st


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg0 = config.load()
        self.title(f"DPDP PII Scanner {__version__}")
        self.geometry("1120x780")
        self.minsize(900, 640)
        self.style = _apply_theme(self)
        self.scanner: Scanner | None = None
        self.worker: threading.Thread | None = None
        self.last_report: dict | None = None
        self._sort_state = ("count", True)
        self._build()
        self.after(300, self._tick)

    # ------------------------------------------------------------------ UI
    def _build(self):
        outer = ttk.Frame(self, padding=(PAD * 2, PAD * 1.5))
        outer.pack(fill="both", expand=True)

        head = ttk.Frame(outer)
        head.pack(fill="x")
        ttk.Label(head, text="DPDP PII Scanner", style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="Finds personal data on this laptop. Works offline. "
                             "The report shows where data is and never copies it.",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 0))

        # ---- What to scan
        card = ttk.LabelFrame(outer, text=" What to scan ", padding=PAD)
        card.pack(fill="x", pady=(PAD * 1.5, 0))
        left = ttk.Frame(card)
        left.pack(side="left", fill="both", expand=True)
        self.roots = tk.Listbox(left, height=3, relief="flat", borderwidth=0, highlightthickness=1,
                                highlightcolor=ACCENT, highlightbackground="#d0d5dd",
                                font=(FONT, 10), activestyle="none", selectbackground="#dbe7fb",
                                selectforeground="#111")
        self.roots.pack(fill="both", expand=True)
        for r in default_roots():
            self.roots.insert("end", r)
        opts = ttk.Frame(left)
        opts.pack(fill="x", pady=(PAD, 0))
        have_ocr = ocr.available()
        self.v_ocr = tk.BooleanVar(value=self.cfg0["ocr"] and have_ocr)
        cb = ttk.Checkbutton(opts, text="Read images and scanned PDFs (OCR)" +
                             ("" if have_ocr else " – not installed"), variable=self.v_ocr)
        cb.pack(side="left")
        if not have_ocr:
            cb.state(["disabled"])
        self.v_quick = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Quick scan (files with PII only)", variable=self.v_quick).pack(side="left", padx=PAD * 2)
        self.v_appdata = tk.BooleanVar(value=self.cfg0["include_appdata"])
        ttk.Checkbutton(opts, text="Include AppData", variable=self.v_appdata).pack(side="left", padx=PAD * 2)
        ttk.Label(opts, text="Skip files over").pack(side="left")
        self.v_max = tk.IntVar(value=self.cfg0["max_file_mb"])
        ttk.Spinbox(opts, from_=1, to=2000, width=5, textvariable=self.v_max).pack(side="left", padx=4)
        ttk.Label(opts, text="MB").pack(side="left")
        btns = ttk.Frame(card)
        btns.pack(side="right", fill="y", padx=(PAD, 0))
        for text, cmd in (("Add folder…", self.add_folder), ("All drives", self.add_drives),
                          ("Remove", self.remove_root)):
            ttk.Button(btns, text=text, command=cmd, width=14).pack(fill="x", pady=2)

        # ---- Actions + progress
        bar = ttk.Frame(outer)
        bar.pack(fill="x", pady=(PAD * 1.5, 0))
        self.b_scan = ttk.Button(bar, text="Start scan", style="Accent.TButton", command=self.start_scan, width=14)
        self.b_scan.pack(side="left")
        self.b_stop = ttk.Button(bar, text="Stop", command=self.stop_scan, state="disabled", width=10)
        self.b_stop.pack(side="left", padx=(PAD, 0))
        self.b_clear = ttk.Button(bar, text="Clear results", command=self.clear_results, width=14)
        self.b_clear.pack(side="left", padx=(PAD, 0))
        self.pb = ttk.Progressbar(bar, mode="determinate", length=240)
        self.pb.pack(side="left", padx=PAD * 2)
        self.status = ttk.Label(bar, text="Ready.", style="Sub.TLabel")
        self.status.pack(side="left", fill="x", expand=True)

        # ---- Summary tiles
        tiles = ttk.Frame(outer)
        tiles.pack(fill="x", pady=(PAD * 1.5, 0))
        self.tiles = {}
        for key, label in (("scanned", "files scanned"), ("pii", "files with personal data"),
                           ("high", "high-risk files"), ("items", "PII items found"),
                           ("dbs", "databases found")):
            t = ttk.LabelFrame(tiles, padding=(PAD * 1.5, 6))
            t.pack(side="left", fill="x", expand=True, padx=(0 if not self.tiles else PAD, 0))
            n = ttk.Label(t, text="0", style="TileNum.TLabel")
            n.pack(anchor="w")
            ttk.Label(t, text=label, style="TileText.TLabel").pack(anchor="w")
            self.tiles[key] = n

        # ---- Report buttons (bottom)
        rep = ttk.Frame(outer)
        rep.pack(side="bottom", fill="x", pady=(PAD, 0))
        self.b_open = ttk.Button(rep, text="Open report", command=self.open_report, state="disabled")
        self.b_open.pack(side="left")
        self.b_folder = ttk.Button(rep, text="Open report folder", command=self.open_folder, state="disabled")
        self.b_folder.pack(side="left", padx=PAD)
        self.b_send = ttk.Button(rep, text="Send report to central server", command=self.send_report,
                                 state="disabled")
        if self.cfg0["server_url"]:
            self.b_send.pack(side="left")
        self.rep_label = ttk.Label(rep, text=f"Reports are saved in {self.cfg0['output_dir']}", style="Sub.TLabel")
        self.rep_label.pack(side="left", padx=PAD)

        # ---- Results notebook
        nb = ttk.Notebook(outer)
        nb.pack(fill="both", expand=True, pady=(PAD * 1.5, 0))
        self.nb = nb

        rf = ttk.Frame(nb, padding=4)
        nb.add(rf, text="  Files with personal data  ")
        cols = ("risk", "name", "types", "count", "ftype", "path")
        self.tree = ttk.Treeview(rf, columns=cols, show="headings", selectmode="browse")
        for c, w, t, anchor in (("risk", 80, "Risk", "w"), ("name", 220, "File name", "w"),
                                ("types", 300, "PII Type", "w"), ("count", 100, "PII Count", "center"),
                                ("ftype", 160, "File type", "w"), ("path", 360, "Path", "w")):
            self.tree.heading(c, text=t, anchor=anchor, command=lambda c=c: self._sort(c))
            self.tree.column(c, width=w, minwidth=60, anchor=anchor, stretch=c in ("types", "path", "name"))
        for risk, color in RISK_COLORS.items():
            self.tree.tag_configure(risk, foreground=color)
        sb = ttk.Scrollbar(rf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._open_selected)

        df = ttk.Frame(nb, padding=4)
        nb.add(df, text="  Databases (0)  ")
        self.df = df
        ttk.Label(df, text="Databases found while scanning are listed here first. Click a row to tick or "
                           "untick it, then press Scan selected databases.", style="Sub.TLabel"
                  ).pack(anchor="w", pady=(4, 6))
        dcols = ("sel", "kind", "scanned", "note", "path")
        self.dtree = ttk.Treeview(df, columns=dcols, show="headings", height=8)
        for c, w, t in (("sel", 60, "Scan"), ("kind", 190, "Kind"), ("scanned", 80, "Scanned"),
                        ("note", 280, "Note"), ("path", 420, "Path")):
            self.dtree.heading(c, text=t, anchor="w")
            self.dtree.column(c, width=w, anchor="w", stretch=c in ("note", "path"))
        self.dtree.pack(fill="both", expand=True)
        self.dtree.bind("<Button-1>", self._toggle_db)
        self.b_db = ttk.Button(df, text="Scan selected databases", style="Accent.TButton",
                               command=self.start_db_scan, state="disabled")
        self.b_db.pack(anchor="w", pady=PAD)

    # -------------------------------------------------------------- actions
    def add_folder(self):
        d = filedialog.askdirectory()
        if d and os.path.normpath(d) not in self.roots.get(0, "end"):
            self.roots.insert("end", os.path.normpath(d))

    def add_drives(self):
        self.roots.delete(0, "end")
        for d in all_drives():
            self.roots.insert("end", d)

    def remove_root(self):
        for i in reversed(self.roots.curselection()):
            self.roots.delete(i)

    def _cfg(self) -> ScanConfig:
        return ScanConfig(roots=list(self.roots.get(0, "end")), ocr=self.v_ocr.get(),
                          include_appdata=self.v_appdata.get(), max_file_mb=int(self.v_max.get() or 100),
                          quick=self.v_quick.get())

    def _busy(self, busy: bool):
        self.b_scan.configure(state="disabled" if busy else "normal")
        self.b_clear.configure(state="disabled" if busy else "normal")
        self.b_stop.configure(state="normal" if busy else "disabled")
        self.b_db.configure(state="disabled" if busy or not self._scannable_dbs() else "normal")
        if busy:
            self.pb.configure(mode="indeterminate")
            self.pb.start(12)
        else:
            self.pb.stop()
            self.pb.configure(mode="determinate", maximum=1, value=1 if self.scanner else 0)

    def _scannable_dbs(self):
        return [d for d in (self.scanner.state.dbs if self.scanner else []) if d.scannable and not d.scanned]

    def clear_results(self):
        """Forget the last scan on screen (saved report files stay on disk)."""
        if self.worker is not None and self.worker.is_alive():
            return
        self.scanner = None
        self.last_report = None
        self.tree.delete(*self.tree.get_children())
        self.dtree.delete(*self.dtree.get_children())
        self.nb.tab(self.df, text="  Databases (0)  ")
        for n in self.tiles.values():
            n.configure(text="0")
        for b in (self.b_open, self.b_folder, self.b_send, self.b_db):
            b.configure(state="disabled")
        self.pb.configure(mode="determinate", value=0)
        self.status.configure(text="Ready.")
        self.rep_label.configure(text=f"Reports are saved in {self.cfg0['output_dir']}")
        self.nb.select(0)

    def start_scan(self):
        cfg = self._cfg()
        if not cfg.roots:
            messagebox.showinfo("Nothing to scan", "Add at least one folder.")
            return
        self.clear_results()
        self.scanner = Scanner(cfg)
        self._busy(True)
        self.worker = threading.Thread(target=self._run, daemon=True)
        self.worker.start()

    def _run(self):
        try:
            self.scanner.run()
            self._write_report()
        except Exception as e:  # pragma: no cover
            self.after(0, lambda: messagebox.showerror("Scan failed", str(e)))

    def start_db_scan(self):
        if not self.scanner:
            return
        self._busy(True)
        self.scanner.stop.clear()

        def run():
            self.scanner.scan_selected_dbs()
            self._write_report()
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def _write_report(self):
        try:
            prev = self.last_report["folder"] if self.last_report else None
            self.last_report = report.write(self.scanner.state, self.scanner.cfg, self.cfg0["output_dir"], prev)
        except OSError as e:
            self.after(0, lambda: messagebox.showerror("Could not save report", str(e)))

    def stop_scan(self):
        if self.scanner:
            self.scanner.stop.set()
            self.status.configure(text="Stopping…")

    def open_report(self):
        if self.last_report:
            _open(os.path.join(self.last_report["folder"], "report.html"))

    def open_folder(self):
        if self.last_report:
            _open(self.last_report["folder"])

    def send_report(self):
        if not self.last_report:
            return
        if not messagebox.askyesno("Send report",
                                   "Send the report (file names, paths and counts; no personal data values) to\n"
                                   f"{self.cfg0['server_url']} ?"):
            return
        try:
            res = upload.send(os.path.join(self.last_report["folder"], "report.json"),
                              self.cfg0["server_url"], self.cfg0["server_token"])
            messagebox.showinfo("Sent", f"Report sent. Server replied: {res}")
        except Exception as e:
            messagebox.showerror("Not sent", f"Could not send the report: {e}")

    # ---------------------------------------------------------- live update
    def _tick(self):
        sc = self.scanner
        if sc is not None:
            st = sc.state
            running = self.worker is not None and self.worker.is_alive()
            if running and st.files_total and str(self.pb["mode"]) != "determinate":
                self.pb.stop()
                self.pb.configure(mode="determinate", maximum=max(st.files_total, 1))
            if running and str(self.pb["mode"]) == "determinate":
                self.pb["value"] = st.files_scanned
            withpii = [r for r in st.results if r.counts]
            if running:
                cur = st.current if len(st.current) < 60 else "…" + st.current[-58:]
                if st.files_total:
                    self.status.configure(text=f"{st.files_scanned:,} of {st.files_total:,} files · {cur}")
                else:
                    self.status.configure(text=f"Listing files… {st.files_seen:,} · {cur}")
            self._refresh(st)
            if not running and str(self.b_stop["state"]) == "normal":
                self._busy(False)
                done = "Stopped" if st.stopped else "Done"
                self.status.configure(text=f"{done}. {st.files_scanned:,} files scanned, "
                                           f"{len(withpii):,} with personal data.")
                if self.last_report:
                    for b in (self.b_open, self.b_folder, self.b_send):
                        b.configure(state="normal")
                    self.rep_label.configure(text=f"Saved to {self.last_report['folder']}")
                self._sort(self._sort_state[0], keep=True)
                if self._scannable_dbs():
                    self.nb.select(self.df)
        self.after(400, self._tick)

    def _refresh(self, st):
        withpii = [r for r in st.results if r.counts]
        self.tiles["scanned"].configure(text=f"{st.files_scanned:,}")
        self.tiles["pii"].configure(text=f"{len(withpii):,}")
        self.tiles["high"].configure(text=f"{sum(1 for r in withpii if r.risk == 'high'):,}")
        self.tiles["items"].configure(text=f"{sum(r.total for r in withpii):,}")
        self.tiles["dbs"].configure(text=f"{len(st.dbs):,}")

        have = set(self.tree.get_children())
        for i, r in enumerate(st.results):
            iid = f"f{i}"
            if not r.counts:
                continue
            types = ", ".join(f"{t} ({n})" for t, n in sorted(r.counts.items(), key=lambda x: -x[1])[:4])
            vals = (r.risk.capitalize(), r.name, types, r.total, r.ftype, r.path)
            if iid in have:
                if self.tree.item(iid, "values") != tuple(str(v) for v in vals):
                    self.tree.item(iid, values=vals, tags=(r.risk,))
            else:
                self.tree.insert("", "end", iid=iid, values=vals, tags=(r.risk,))
        dhave = set(self.dtree.get_children())
        for i, d in enumerate(st.dbs):
            iid = f"d{i}"
            vals = ("☑" if d.selected else ("☐" if d.scannable else "—"), d.kind,
                    "Yes" if d.scanned else "No", d.note, d.path)
            if iid in dhave:
                self.dtree.item(iid, values=vals)
            else:
                self.dtree.insert("", "end", iid=iid, values=vals)
        self.nb.tab(self.df, text=f"  Databases ({len(st.dbs)})  ")

    def _sort(self, col, keep=False):
        prev_col, desc = self._sort_state
        if not keep:
            desc = (not desc) if col == prev_col else col in ("count", "risk")
        self._sort_state = (col, desc)
        order = {"High": 3, "Medium": 2, "Low": 1, "None": 0}

        def key(iid):
            v = self.tree.set(iid, col)
            if col == "count":
                return int(v or 0)
            if col == "risk":
                return (order.get(v, 0), int(self.tree.set(iid, "count") or 0))
            return v.lower()
        for i, iid in enumerate(sorted(self.tree.get_children(), key=key, reverse=desc)):
            self.tree.move(iid, "", i)

    def _toggle_db(self, ev):
        iid = self.dtree.identify_row(ev.y)
        if not iid or not self.scanner:
            return
        d = self.scanner.state.dbs[int(iid[1:])]
        if d.scannable and not d.scanned:
            d.selected = not d.selected
            self._refresh(self.scanner.state)

    def _open_selected(self, _ev):
        sel = self.tree.selection()
        if sel:
            folder = os.path.dirname(self.tree.set(sel[0], "path"))
            if os.path.isdir(folder):
                _open(folder)


def main() -> int:
    App().mainloop()
    return 0
