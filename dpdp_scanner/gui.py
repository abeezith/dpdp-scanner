"""Simple Windows desktop UI (Tkinter, ships with Python)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__, config, ocr, report, upload
from .scanner import ScanConfig, Scanner, all_drives, default_roots

PAD = 8


def _open(path: str):
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg0 = config.load()
        self.title(f"DPDP PII Scanner {__version__}")
        self.geometry("980x680")
        self.minsize(820, 560)
        try:
            ttk.Style(self).theme_use("vista" if sys.platform == "win32" else "clam")
        except tk.TclError:
            pass
        self.scanner: Scanner | None = None
        self.worker: threading.Thread | None = None
        self.last_report: dict | None = None
        self._build()
        self.after(300, self._tick)

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = ttk.Frame(self, padding=PAD)
        top.pack(fill="x")
        ttk.Label(top, text="Find personal data on this laptop", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        ttk.Label(top, text="Runs fully offline. The report lists where personal data is; it never copies the data.",
                  foreground="#555").pack(anchor="w")

        # Step 1: folders + options
        f1 = ttk.LabelFrame(self, text="1. What to scan", padding=PAD)
        f1.pack(fill="x", padx=PAD, pady=(PAD, 0))
        self.roots = tk.Listbox(f1, height=3)
        self.roots.grid(row=0, column=0, rowspan=3, sticky="nsew")
        for r in default_roots():
            self.roots.insert("end", r)
        ttk.Button(f1, text="Add folder…", command=self.add_folder).grid(row=0, column=1, sticky="ew", padx=PAD)
        ttk.Button(f1, text="All drives", command=self.add_drives).grid(row=1, column=1, sticky="ew", padx=PAD)
        ttk.Button(f1, text="Remove", command=self.remove_root).grid(row=2, column=1, sticky="ew", padx=PAD)
        f1.columnconfigure(0, weight=1)
        opts = ttk.Frame(f1)
        opts.grid(row=3, column=0, columnspan=2, sticky="w", pady=(PAD, 0))
        have_ocr = ocr.available()
        self.v_ocr = tk.BooleanVar(value=self.cfg0["ocr"] and have_ocr)
        cb = ttk.Checkbutton(opts, text="Read images and scanned PDFs (OCR, slower)" +
                             ("" if have_ocr else " — OCR not installed"), variable=self.v_ocr)
        cb.pack(side="left")
        if not have_ocr:
            cb.state(["disabled"])
        self.v_appdata = tk.BooleanVar(value=self.cfg0["include_appdata"])
        ttk.Checkbutton(opts, text="Include AppData", variable=self.v_appdata).pack(side="left", padx=PAD)
        ttk.Label(opts, text="Skip files over (MB):").pack(side="left", padx=(PAD, 2))
        self.v_max = tk.IntVar(value=self.cfg0["max_file_mb"])
        ttk.Spinbox(opts, from_=1, to=2000, width=6, textvariable=self.v_max).pack(side="left")

        # Step 2: scan
        f2 = ttk.LabelFrame(self, text="2. Scan files", padding=PAD)
        f2.pack(fill="x", padx=PAD, pady=(PAD, 0))
        self.b_scan = ttk.Button(f2, text="Start scan", command=self.start_scan)
        self.b_scan.pack(side="left")
        self.b_stop = ttk.Button(f2, text="Stop", command=self.stop_scan, state="disabled")
        self.b_stop.pack(side="left", padx=PAD)
        self.pb = ttk.Progressbar(f2, mode="indeterminate", length=260)
        self.pb.pack(side="left", padx=PAD)
        self.status = ttk.Label(f2, text="Ready.", width=60)
        self.status.pack(side="left", fill="x", expand=True)

        # Step 3: report
        f3 = ttk.LabelFrame(self, text="3. Report", padding=PAD)
        f3.pack(side="bottom", fill="x", padx=PAD, pady=(0, PAD))
        self.b_open = ttk.Button(f3, text="Open report", command=self.open_report, state="disabled")
        self.b_open.pack(side="left")
        self.b_folder = ttk.Button(f3, text="Open report folder", command=self.open_folder, state="disabled")
        self.b_folder.pack(side="left", padx=PAD)
        self.b_send = ttk.Button(f3, text="Send report to central server", command=self.send_report,
                                 state="disabled")
        if self.cfg0["server_url"]:
            self.b_send.pack(side="left")
        self.rep_label = ttk.Label(f3, text=f"Saved to: {self.cfg0['output_dir']}", foreground="#555")
        self.rep_label.pack(side="left", padx=PAD)

        # Notebook: results + databases
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=PAD, pady=PAD)
        self.nb = nb

        rf = ttk.Frame(nb)
        nb.add(rf, text="Files with personal data")
        cols = ("risk", "total", "types", "type", "path")
        self.tree = ttk.Treeview(rf, columns=cols, show="headings")
        for c, w, t in (("risk", 70, "Risk"), ("total", 70, "PII"), ("types", 300, "Main types"),
                        ("type", 150, "File type"), ("path", 420, "Path")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w", stretch=c in ("types", "path"))
        self.tree.tag_configure("high", foreground="#b03a2e")
        self.tree.tag_configure("medium", foreground="#b9770e")
        sb = ttk.Scrollbar(rf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._open_selected)

        df = ttk.Frame(nb)
        nb.add(df, text="Databases (0)")
        self.df = df
        ttk.Label(df, text="Databases found while scanning are listed here first. Tick the ones to scan "
                           "(click a row), then press Scan selected databases.", foreground="#555"
                  ).pack(anchor="w", pady=(4, 4))
        dcols = ("sel", "kind", "scanned", "note", "path")
        self.dtree = ttk.Treeview(df, columns=dcols, show="headings", height=8)
        for c, w, t in (("sel", 50, "Scan"), ("kind", 170, "Kind"), ("scanned", 70, "Scanned"),
                        ("note", 260, "Note"), ("path", 420, "Path")):
            self.dtree.heading(c, text=t)
            self.dtree.column(c, width=w, anchor="w", stretch=c in ("note", "path"))
        self.dtree.pack(fill="both", expand=True)
        self.dtree.bind("<Button-1>", self._toggle_db)
        self.b_db = ttk.Button(df, text="Scan selected databases", command=self.start_db_scan, state="disabled")
        self.b_db.pack(anchor="w", pady=PAD)

    # -------------------------------------------------------------- actions
    def add_folder(self):
        d = filedialog.askdirectory()
        if d and d not in self.roots.get(0, "end"):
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
                          include_appdata=self.v_appdata.get(), max_file_mb=int(self.v_max.get() or 100))

    def _busy(self, busy: bool):
        self.b_scan.configure(state="disabled" if busy else "normal")
        self.b_stop.configure(state="normal" if busy else "disabled")
        self.b_db.configure(state="disabled" if busy or not self._scannable_dbs() else "normal")
        if busy:
            self.pb.configure(mode="indeterminate")
            self.pb.start(12)
        else:
            self.pb.stop()
            self.pb.configure(mode="determinate", maximum=1, value=1)

    def _scannable_dbs(self):
        return [d for d in (self.scanner.state.dbs if self.scanner else []) if d.scannable and not d.scanned]

    def start_scan(self):
        cfg = self._cfg()
        if not cfg.roots:
            messagebox.showinfo("Nothing to scan", "Add at least one folder.")
            return
        self.tree.delete(*self.tree.get_children())
        self.dtree.delete(*self.dtree.get_children())
        self.scanner = Scanner(cfg)
        self.last_report = None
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
            prev = self.last_report["folder"] if self.last_report and self.scanner.state.dbs and \
                any(d.scanned for d in self.scanner.state.dbs) else None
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
                                   f"Send the report (file names, paths and counts; no personal data values) to\n"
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
            if st.files_total and str(self.pb["mode"]) != "determinate" and running:
                self.pb.stop()
                self.pb.configure(mode="determinate", maximum=max(st.files_total, 1))
            if str(self.pb["mode"]) == "determinate":
                self.pb["value"] = st.files_scanned
            withpii = [r for r in st.results if r.counts]
            if running:
                cur = st.current if len(st.current) < 70 else "…" + st.current[-68:]
                if st.files_total:
                    self.status.configure(text=f"{st.files_scanned}/{st.files_total} files · "
                                               f"{len(withpii)} with PII · {cur}")
                else:
                    self.status.configure(text=f"Listing files… {st.files_seen} · {cur}")
            self._refresh_tables(st)
            if not running and str(self.b_stop["state"]) == "normal":
                self._busy(False)
                done = "Stopped" if st.stopped else "Done"
                self.status.configure(text=f"{done}. {st.files_scanned} files scanned, {len(withpii)} with "
                                           f"personal data, {len(st.dbs)} databases flagged.")
                if self.last_report:
                    for b in (self.b_open, self.b_folder, self.b_send):
                        b.configure(state="normal")
                    self.rep_label.configure(text=f"Saved to: {self.last_report['folder']}")
                if self._scannable_dbs():
                    self.nb.select(self.df)
        self.after(400, self._tick)

    def _refresh_tables(self, st):
        have = set(self.tree.get_children())
        for i, r in enumerate(st.results):
            iid = f"f{i}"
            if not r.counts:
                continue
            top = ", ".join(f"{t} {n}" for t, n in sorted(r.counts.items(), key=lambda x: -x[1])[:4])
            vals = (r.risk, r.total, top, r.ftype, r.path)
            if iid in have:
                if self.tree.item(iid, "values") != tuple(str(v) for v in vals):
                    self.tree.item(iid, values=vals, tags=(r.risk,))
            else:
                self.tree.insert("", "end", iid=iid, values=vals, tags=(r.risk,))
        dhave = set(self.dtree.get_children())
        for i, d in enumerate(st.dbs):
            iid = f"d{i}"
            vals = ("☑" if d.selected else ("☐" if d.scannable else "—"), d.kind,
                    "yes" if d.scanned else "no", d.note, d.path)
            if iid in dhave:
                self.dtree.item(iid, values=vals)
            else:
                self.dtree.insert("", "end", iid=iid, values=vals)
        self.nb.tab(self.df, text=f"Databases ({len(st.dbs)})")

    def _toggle_db(self, ev):
        iid = self.dtree.identify_row(ev.y)
        if not iid or not self.scanner:
            return
        d = self.scanner.state.dbs[int(iid[1:])]
        if d.scannable and not d.scanned:
            d.selected = not d.selected
            self._refresh_tables(self.scanner.state)

    def _open_selected(self, _ev):
        sel = self.tree.selection()
        if sel:
            path = self.tree.item(sel[0], "values")[4]
            folder = os.path.dirname(path)
            if os.path.isdir(folder):
                _open(folder)


def main() -> int:
    App().mainloop()
    return 0
