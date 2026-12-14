"""Dry-run report: where each inbox file would go. Moves nothing."""
from __future__ import annotations

import csv
import html
import os
import time
from collections import Counter

from . import __version__


def write(results: list[dict], out_dir: str, selftest: dict | None = None, census: dict | None = None) -> str:
    os.makedirs(out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M")
    csv_path = os.path.join(out_dir, f"autofiler-dryrun-{stamp}.csv")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "band", "confidence", "site", "choice 1", "why 1", "choice 2", "choice 3", "new folder idea", "duplicate of", "right folder (fill in)"])
        for r in results:
            s = r["suggestions"]
            w.writerow([r["name"], r["band"], r["confidence"], r["site"],
                        s[0]["folder"] if s else "", "; ".join(s[0]["reasons"]) if s else "",
                        s[1]["folder"] if len(s) > 1 else "", s[2]["folder"] if len(s) > 2 else "", r.get("group", {}).get("name", ""), " | ".join(r.get("duplicates", [])), ""])
    bands = Counter(r["band"] for r in results)
    e = html.escape
    rows = []
    for r in results:
        s = r["suggestions"]
        chips = "".join(
            f"<div class='sg'><b>{i + 1}. {e(x['rel'])}</b> <span class='sc'>{x['score']:.2f}</span>"
            f"<div class='why'>{e('; '.join(x['reasons']))}</div></div>" for i, x in enumerate(s)) or "<i>no match</i>"
        if r.get("group"):
            chips += f"<div class='sg'><b>New folder: {e(r['group']['name'])}</b> <span class='sc'>{r['group']['count']} files</span></div>"
        rows.append(f"<tr><td class='fn'>{e(r['name'])}<div class='why'>{e(r['site'] or '')}</div></td>"
                    f"<td><span class='band {r['band'].replace(' ', '')}'>{r['band']}</span></td><td>{chips}</td></tr>")
    groups = {}
    for r in results:
        if r.get("group"):
            groups[r["group"]["name"]] = r["group"]["count"]
    grp = ""
    if groups:
        grp = ("<div class='card'><h2>New project folders suggested</h2><p>" + ", ".join(
            f"<b>{e(k)}</b> ({v} files)" for k, v in sorted(groups.items(), key=lambda kv: -kv[1])) + "</p></div>")
    st_html = ""
    if selftest:
        st_html = (f"<div class='card'><h2>Self-test on your project folders</h2><p>{selftest['tested']} files hidden one at a time: "
                   f"right folder first <b>{selftest['top1']}%</b>, in top 3 <b>{selftest['top3']}%</b>.</p></div>")
    cen = ""
    if census:
        cen = (f"<div class='card'><h2>Inbox</h2><p>{census['files']} files, {census['with_site_pct']}% with a recorded download site, "
               f"{census['older_30d']} older than 30 days.</p></div>")
    page = f"""<!doctype html><meta charset='utf-8'><title>AutoFiler dry run</title>
<style>body{{font-family:Segoe UI,system-ui,sans-serif;margin:24px;color:#0B1F3A;background:#f6f8fa}}
h1{{font-size:20px}}.card{{background:#fff;border:1px solid #dde3ea;border-radius:8px;padding:12px 16px;margin:12px 0}}
table{{border-collapse:collapse;width:100%;background:#fff}}td,th{{border-bottom:1px solid #e6eaef;padding:8px;vertical-align:top;text-align:left;font-size:13px}}
.why{{color:#5b6b7f;font-size:12px}}.sc{{color:#5b6b7f}}.sg{{margin-bottom:4px}}.fn{{max-width:280px;word-break:break-all}}
.band{{padding:2px 8px;border-radius:10px;font-size:12px}}.Sure{{background:#d8f0ec;color:#0E8C7E}}.Maybe{{background:#fff3d6;color:#8a6100}}.Notsure{{background:#eceff3;color:#5b6b7f}}</style>
<h1>AutoFiler dry run, {time.strftime('%d %b %Y %H:%M')} (v{__version__})</h1>
<p>Nothing was moved. {len(results)} files: {bands['Sure']} sure, {bands['Maybe']} maybe, {bands['Not sure']} not sure.
The CSV next to this page has a blank column to mark the right folder, which becomes your golden set.</p>
{grp}{st_html}{cen}<table><tr><th>File</th><th>Band</th><th>Suggested folders</th></tr>{''.join(rows)}</table>"""
    html_path = os.path.join(out_dir, f"autofiler-dryrun-{stamp}.html")
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return html_path


def census(paths: list[str], sites: list[str]) -> dict:
    now = time.time()
    exts = Counter(os.path.splitext(p)[1].lower() or "(none)" for p in paths)
    ages = [now - os.path.getmtime(p) for p in paths if os.path.exists(p)]
    with_site = sum(1 for s in sites if s)
    return {"files": len(paths), "with_site_pct": round(100 * with_site / len(paths), 1) if paths else 0,
            "older_30d": sum(1 for a in ages if a > 30 * 86400),
            "types": exts.most_common(12), "sites": Counter(s for s in sites if s).most_common(12),
            "size_mb": round(sum(os.path.getsize(p) for p in paths if os.path.exists(p)) / 1e6, 1)}
