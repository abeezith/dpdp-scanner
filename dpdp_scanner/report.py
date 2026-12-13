"""Write the scan report: CSV (Excel-friendly), JSON and HTML. No raw values."""
from __future__ import annotations

import csv
import getpass
import html
import json
import os
import platform
import socket
from collections import Counter
from datetime import datetime

from . import __version__
from .detectors import CATEGORIES

ENC = "utf-8-sig"  # Excel opens Hindi correctly with a BOM


def _machine() -> dict:
    try:
        user = getpass.getuser()
    except Exception:
        user = ""
    ram_gb = None
    try:
        if platform.system() == "Windows":
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong),
                            ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
            ms = _MS()
            ms.l = ctypes.sizeof(_MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            ram_gb = round(ms.total / 2 ** 30, 1)
        else:
            ram_gb = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30, 1)
    except Exception:
        pass
    return {"hostname": socket.gethostname(), "user": user,
            "os": f"{platform.system()} {platform.release()}", "tool_version": __version__,
            "cpu": _cpu_name(), "cores": os.cpu_count(), "ram_gb": ram_gb}


def _cpu_name() -> str:
    if platform.system() == "Windows":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except Exception:
            pass
    try:
        for line in open("/proc/cpuinfo", encoding="utf-8"):
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or platform.machine()


def performance(state) -> dict:
    scan_s = max(state.elapsed - state.list_seconds, 0.0)
    return {
        "listing_seconds": round(state.list_seconds, 1),
        "scanning_seconds": round(scan_s, 1),
        "files_per_minute": round(state.files_scanned / scan_s * 60, 1) if scan_s > 0 else None,
        "by_file_type": {t: {"files": n, "seconds": round(sec, 1),
                             "avg_seconds": round(sec / n, 3) if n else None}
                         for t, (n, sec) in sorted(getattr(state, "time_by_type", {}).items(),
                                                   key=lambda kv: -kv[1][1])},
        "slowest_files": [{"path": p, "file_type": ft, "seconds": round(sec, 2)}
                          for sec, p, ft in getattr(state, "slowest", [])],
    }


def build(state, cfg) -> dict:
    totals = Counter()
    for r in state.results:
        totals.update(r.counts)
    files_with_pii = [r for r in state.results if r.counts]
    return {
        "meta": {**_machine(), "started": state.started, "finished": state.finished,
                 "roots": cfg.roots, "ocr": cfg.ocr,
                 "mode": "quick" if getattr(cfg, "quick", False) else "full", "stopped_early": state.stopped,
                 "files_found": state.files_total, "files_scanned": state.files_scanned,
                 "elapsed_seconds": round(state.elapsed, 1)},
        "performance": performance(state),
        "summary": {
            "files_with_pii": len(files_with_pii),
            "high_risk_files": sum(1 for r in files_with_pii if r.risk == "high"),
            "pii_by_type": dict(totals.most_common()),
            "pii_by_category": dict(Counter(
                {c: sum(n for t, n in totals.items() if CATEGORIES.get(t) == c)
                 for c in set(CATEGORIES.values())}).most_common()),
        },
        "files": [
            {"file_name": r.name, "file_type": r.ftype, "path": r.path, "size": r.size,
             "modified": r.modified, "status": r.status, "risk": r.risk, "total": r.total,
             "counts": r.counts, "languages": r.languages, "notes": r.notes,
             "findings": [{"pii_type": f.pii_type, "category": f.category,
                           "confidence": f.confidence, "location": f.location,
                           "masked": f.masked, "count": f.count} for f in r.findings]}
            for r in sorted(state.results, key=lambda r: (-r.total, r.path))
        ],
        "databases": [
            {"path": d.path, "kind": d.kind, "size": d.size, "scannable": d.scannable,
             "scanned": d.scanned, "note": d.note} for d in state.dbs
        ],
    }


def write(state, cfg, out_dir: str, folder: str | None = None) -> dict:
    """Write all report files. Pass *folder* to overwrite an earlier report of the same scan."""
    data = build(state, cfg)
    host = data["meta"]["hostname"]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = folder or os.path.join(out_dir, f"DPDP_Scan_{host}_{stamp}")
    os.makedirs(folder, exist_ok=True)

    with open(os.path.join(folder, "findings.csv"), "w", newline="", encoding=ENC) as f:
        w = csv.writer(f)
        w.writerow(["File name", "File type", "Path", "Location in file", "PII type",
                    "Category", "Confidence", "Count", "Masked hint"])
        for fr in data["files"]:
            for x in fr["findings"]:
                w.writerow([fr["file_name"], fr["file_type"], fr["path"], x["location"],
                            x["pii_type"], x["category"], x["confidence"], x["count"], x["masked"]])

    types = list(data["summary"]["pii_by_type"].keys())
    with open(os.path.join(folder, "summary.csv"), "w", newline="", encoding=ENC) as f:
        w = csv.writer(f)
        w.writerow(["File name", "File type", "Path", "Status", "Risk", "Total PII",
                    *types, "Languages", "Notes", "Modified", "Size (bytes)"])
        for fr in data["files"]:
            w.writerow([fr["file_name"], fr["file_type"], fr["path"], fr["status"], fr["risk"],
                        fr["total"], *[fr["counts"].get(t, 0) for t in types],
                        ", ".join(fr["languages"]), "; ".join(fr["notes"]),
                        fr["modified"], fr["size"]])

    with open(os.path.join(folder, "databases.csv"), "w", newline="", encoding=ENC) as f:
        w = csv.writer(f)
        w.writerow(["Path", "Kind", "Size (bytes)", "Can scan", "Scanned", "Note"])
        for d in data["databases"]:
            w.writerow([d["path"], d["kind"], d["size"], "yes" if d["scannable"] else "no",
                        "yes" if d["scanned"] else "no", d["note"]])

    with open(os.path.join(folder, "report.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    with open(os.path.join(folder, "report.html"), "w", encoding="utf-8") as f:
        f.write(render_html(data))
    data["folder"] = folder
    return data


def _perf_html(d: dict) -> str:
    e = html.escape
    p, m = d.get("performance") or {}, d["meta"]
    if not p:
        return ""
    types = "".join(f"<tr><td>{e(t)}</td><td class=n>{v['files']}</td><td class=n>{v['seconds']}</td>"
                    f"<td class=n>{v['avg_seconds']}</td></tr>" for t, v in p["by_file_type"].items())
    slow = "".join(f"<tr><td>{e(x['path'])}</td><td>{e(x['file_type'])}</td><td class=n>{x['seconds']}</td></tr>"
                   for x in p["slowest_files"])
    return (f"<h2>Scan speed</h2><p>{e(str(m.get('cpu', '')))} · {m.get('cores')} cores · "
            f"{m.get('ram_gb')} GB RAM · listing {p['listing_seconds']} s · scanning {p['scanning_seconds']} s · "
            f"<b>{p['files_per_minute']} files per minute</b></p>"
            f"<table><tr><th>File type</th><th class=n>Files</th><th class=n>Seconds</th><th class=n>Average</th></tr>{types}</table>"
            f"<table><tr><th>Slowest files</th><th>Type</th><th class=n>Seconds</th></tr>{slow}</table>")


def render_html(d: dict) -> str:
    e = html.escape
    m, s = d["meta"], d["summary"]
    type_rows = "".join(f"<tr><td>{e(t)}</td><td>{e(CATEGORIES.get(t, ''))}</td><td class=n>{n}</td></tr>"
                        for t, n in s["pii_by_type"].items())
    file_rows = []
    for fr in d["files"]:
        top = ", ".join(f"{e(t)} {n}" for t, n in sorted(fr["counts"].items(), key=lambda x: -x[1])[:5])
        det = "".join(f"<tr><td>{e(x['location'])}</td><td>{e(x['pii_type'])}</td><td>{e(x['confidence'])}</td>"
                      f"<td class=n>{x['count']}</td><td>{e(x['masked'])}</td></tr>" for x in fr["findings"][:200])
        notes = f"<div class=note>{e('; '.join(fr['notes']))}</div>" if fr["notes"] else ""
        file_rows.append(
            f"<details><summary><span class='risk {fr['risk']}'>{fr['risk']}</span> "
            f"<b>{e(fr['file_name'])}</b> · {e(fr['file_type'])} · {fr['total']} PII · {top}"
            f"<div class=path>{e(fr['path'])}</div></summary>{notes}"
            f"<table><tr><th>Location</th><th>PII type</th><th>Confidence</th><th>Count</th><th>Hint</th></tr>{det}</table></details>")
    dbs = "".join(f"<tr><td>{e(x['path'])}</td><td>{e(x['kind'])}</td><td>{'yes' if x['scanned'] else 'no'}</td>"
                  f"<td>{e(x['note'])}</td></tr>" for x in d["databases"])
    return f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<title>DPDP PII scan · {e(m['hostname'])}</title>
<style>
body{{font:14px/1.5 'Segoe UI',system-ui,sans-serif;margin:0;color:#14213D;background:#F3F6FA}}
.top{{background:linear-gradient(90deg,#0B1F3A,#173A66);color:#fff;padding:22px 32px}} .top .meta{{color:#B9C7DD}}
main{{max-width:1140px;margin:0 auto;padding:8px 24px 40px}}
h1{{font-size:22px;margin:0}} h2{{font-size:17px;margin-top:28px}}
.meta{{color:#5b6475}} .cards{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
.card{{background:#fff;border:1px solid #E3E8EF;border-radius:12px;padding:12px 18px;min-width:160px;box-shadow:0 1px 2px rgba(16,41,77,.06)}}
.card b{{display:block;font-size:24px;color:#10294D}} table{{border-collapse:collapse;width:100%;margin:6px 0}}
td,th{{border-bottom:1px solid #eceff4;padding:4px 8px;text-align:left;vertical-align:top}}
.n{{text-align:right}} details{{background:#fff;border:1px solid #E3E8EF;border-radius:10px;margin:8px 0;padding:8px 12px}}
summary{{cursor:pointer}} .path{{color:#5b6475;font-size:12px;word-break:break-all;margin-left:4px}}
.risk{{display:inline-block;border-radius:4px;padding:0 6px;font-size:12px;color:#fff;background:#8a93a3}}
.risk.high{{background:#B42318}} .risk.medium{{background:#B54708}} .risk.low{{background:#175CD3}}
table{{background:#fff}} h2{{color:#10294D}}
.note{{color:#8a5a00;font-size:12px}}
</style></head><body>
<div class=top><h1>DPDP personal data scan</h1>
<div class=meta>Laptop <b>{e(m['hostname'])}</b> · user {e(m['user'])} · {e(m['started'])} to {e(m['finished'])} ·
folders: {e(', '.join(m['roots']))} · OCR {'on' if m['ocr'] else 'off'} · {'<b>Quick scan</b> (files with PII only; counts incomplete)' if m.get('mode') == 'quick' else 'Full scan'} · v{e(m['tool_version'])}
{' · <b>stopped early</b>' if m['stopped_early'] else ''}</div></div>
<main><div class=cards>
<div class=card><b>{m['files_scanned']}</b>files scanned</div>
<div class=card><b>{s['files_with_pii']}</b>files with PII</div>
<div class=card><b>{s['high_risk_files']}</b>high-risk files</div>
<div class=card><b>{sum(s['pii_by_type'].values())}</b>PII items</div>
<div class=card><b>{len(d['databases'])}</b>databases flagged</div>
</div>
<p class=meta>Values are masked; this report never contains the personal data itself.</p>
<h2>PII by type</h2><table><tr><th>Type</th><th>Category</th><th class=n>Count</th></tr>{type_rows}</table>
<h2>Files</h2>{''.join(file_rows) or '<p>No personal data found.</p>'}
<h2>Databases</h2><table><tr><th>Path</th><th>Kind</th><th>Scanned</th><th>Note</th></tr>{dbs}</table>
{_perf_html(d)}
</main></body></html>"""
