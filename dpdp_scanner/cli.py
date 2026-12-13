"""Command line for tech staff.

    dpdp-scan scan C:\\Users\\me\\Documents D:\\ --out D:\\reports --include-db
"""
from __future__ import annotations

import argparse
import sys

from . import __version__, config, report
from .scanner import ScanConfig, Scanner, all_drives, default_roots


def main(argv=None) -> int:
    cfg0 = config.load()
    ap = argparse.ArgumentParser(prog="dpdp-scan", description="Find personal data (DPDP) offline.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="scan folders or files")
    s.add_argument("paths", nargs="*", help="folders/files (default: your user folder)")
    s.add_argument("--all-drives", action="store_true", help="scan all fixed and USB drives")
    s.add_argument("--out", default=cfg0["output_dir"], help="report folder")
    s.add_argument("--no-ocr", action="store_true", help="skip images and scanned PDFs")
    s.add_argument("--quick", action="store_true",
                   help="only find which files hold PII (stops at the first find in each file; faster)")
    s.add_argument("--include-db", action="store_true", help="also scan SQLite/DBF/Access databases found")
    s.add_argument("--include-appdata", action="store_true")
    s.add_argument("--max-file-mb", type=int, default=cfg0["max_file_mb"])
    s.add_argument("--send", action="store_true", help="send report.json to server_url in config.json")
    sub.add_parser("selftest", help="show which engines are available")
    b = sub.add_parser("benchmark", help="accuracy and speed on a synthetic golden test set")
    b.add_argument("--files", type=int, default=300)
    b.add_argument("--seed", type=int, default=2026)
    b.add_argument("--out", default=cfg0["output_dir"], help="where to write the golden set and results")
    dg = sub.add_parser("diagnose-images", help="numbers the face/signature checks see (no image content)")
    dg.add_argument("paths", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "diagnose-images":
        import io
        import os
        import zipfile
        from PIL import Image
        from . import media
        for p in a.paths:
            ext = os.path.splitext(p)[1].lower()
            try:
                if ext in (".docx", ".pptx", ".xlsx"):
                    with zipfile.ZipFile(p) as z:
                        for n in z.namelist():
                            if "/media/" in n and n.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp")):
                                for line in media.diagnose(Image.open(io.BytesIO(z.read(n))), f"{os.path.basename(p)}:{os.path.basename(n)}"):
                                    print(line)
                elif ext == ".pdf":
                    from . import extractors
                    import pypdfium2 as pdfium
                    doc = pdfium.PdfDocument(p)
                    for i in range(len(doc)):
                        img = doc[i].render(scale=2).to_pil()
                        for line in media.diagnose(img, f"{os.path.basename(p)}:page {i + 1}"):
                            print(line)
                else:
                    for line in media.diagnose(Image.open(p), os.path.basename(p)):
                        print(line)
            except Exception as e:
                print(f"{os.path.basename(p)}: error {type(e).__name__}: {e}")
        return 0
    if a.cmd == "benchmark":
        import os
        from datetime import datetime
        from . import benchmark
        out = os.path.join(a.out, "DPDP_Benchmark_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
        res, html_path = benchmark.run(out, a.files, a.seed)
        pct = lambda x: "-" if x is None else f"{x * 100:.1f}%"
        print(f"files: {res['files']}  time: {res['seconds']} s  files/min: {res['files_per_minute']}")
        print(f"recall: {pct(res['recall'])}  precision: {pct(res['precision'])}")
        for t, v in res["per_type"].items():
            if v["fp"] or v["fn"]:
                print(f"  {t}: missed {v['fn']}, false alarms {v['fp']}")
        print(f"Report: {html_path}")
        return 0
    if a.cmd == "selftest":
        from . import media, ocr
        print(f"version: {__version__}")
        print(f"faces: {'yes' if media.faces_available() else 'no'}")
        print(f"ocr: {'yes (' + ocr.languages() + ')' if ocr.available() else 'no'}")
        return 0

    roots = all_drives() if a.all_drives else (a.paths or default_roots())
    cfg = ScanConfig(roots=roots, ocr=not a.no_ocr and cfg0["ocr"],
                     include_appdata=a.include_appdata, max_file_mb=a.max_file_mb, quick=a.quick)

    def progress(st):
        if st.files_total:
            sys.stderr.write(f"\r{st.files_scanned}/{st.files_total} files · "
                             f"{len([r for r in st.results if r.counts])} with PII   ")
        else:
            sys.stderr.write(f"\rlisting files… {st.files_seen}   ")
        sys.stderr.flush()

    sc = Scanner(cfg, progress)
    try:
        st = sc.run()
        if a.include_db:
            st = sc.scan_selected_dbs()
    except KeyboardInterrupt:
        sc.stop.set()
        st = sc.state
        st.stopped = True
    sys.stderr.write("\n")
    data = report.write(st, cfg, a.out)
    s_ = data["summary"]
    print(f"Files with PII: {s_['files_with_pii']} (high risk {s_['high_risk_files']}); "
          f"databases flagged: {len(data['databases'])}")
    for t, n in list(s_["pii_by_type"].items())[:12]:
        print(f"  {t:<18}{n}")
    print(f"Report: {data['folder']}")
    if a.send:
        from . import upload
        import os
        if not cfg0["server_url"]:
            print("No server_url in config.json; not sent.")
            return 1
        print("Sent:", upload.send(os.path.join(data["folder"], "report.json"),
                                   cfg0["server_url"], cfg0["server_token"]))
    return 0
