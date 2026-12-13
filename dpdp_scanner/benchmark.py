"""Golden test set and benchmark.

Creates synthetic PF-style files (fake people, valid-looking IDs) with an answer
key, scans them, and reports recall and precision per PII type plus speed.
No real personal data is used. Run on a pilot laptop:

    dpdp-scan benchmark            (300 files, report in Documents\\DPDP_Scans)
"""
from __future__ import annotations

import json
import os
import platform
import random
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from . import __version__, names
from .detectors import _GST_CHARS, _V_D, _V_P, possible_aadhaar
from .scanner import ScanConfig, scan_file

DEV = str.maketrans("0123456789", "०१२३४५६७८९")
VILLAGES = ["Rampur", "Kherwa", "Sonkatch", "Bamhori", "Lalpur", "Sirsi", "Dhamtari", "Pipariya"]
DISTRICTS = ["Sehore", "Dewas", "Raisen", "Vidisha", "Barwani", "Dhar"]
HEALTH = ["TB", "HIV", "diabetes", "anaemia", "hypertension"]
UPI_SUFFIX = ["oksbi", "ybl", "paytm", "okaxis"]


# ---------------------------------------------------------------- fake values
class Fake:
    def __init__(self, seed: int):
        self.r = random.Random(seed)
        self.first = sorted(w.title() for w in names.FIRST_NAMES if len(w) > 2)
        self.sur = sorted(w.title() for w in names.SURNAMES if len(w) > 2)
        self.first_hi = sorted(names.FIRST_NAMES_HI)
        self.sur_hi = sorted(names.SURNAMES_HI)

    def name(self):
        return f"{self.r.choice(self.first)} {self.r.choice(self.sur)}"

    def name_hi(self):
        return f"{self.r.choice(self.first_hi)} {self.r.choice(self.sur_hi)}"

    def digits(self, n, first="123456789"):
        return self.r.choice(first) + "".join(self.r.choice("0123456789") for _ in range(n - 1))

    def aadhaar(self, spaced=True):
        while True:
            base = self.digits(11, "23456789")
            for d in "0123456789":
                c = 0
                for i, ch in enumerate(reversed(base + d)):
                    c = _V_D[c][_V_P[i % 8][int(ch)]]
                if c == 0:
                    n = base + d
                    if len(set(n)) > 3:
                        return f"{n[:4]} {n[4:8]} {n[8:]}" if spaced else n

    def bad_aadhaar(self):
        n = self.aadhaar(False)
        return n[:-1] + str((int(n[-1]) + 1) % 10)

    def mobile(self):
        return self.digits(10, "6789")

    def pan(self):
        L = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        return ("".join(self.r.choice(L) for _ in range(3)) + "P" + self.r.choice(L)
                + self.digits(4) + self.r.choice(L))

    def gstin(self):
        body = f"{self.r.randint(1, 35):02d}" + self.pan()[:3] + "C" + self.pan()[4:] + "1Z"
        total = 0
        for i, ch in enumerate(body[:14]):
            v = _GST_CHARS.index(ch) * (2 if i % 2 else 1)
            total += v // 36 + v % 36
        return body + _GST_CHARS[(36 - total % 36) % 36]

    def ifsc(self):
        return self.r.choice(["SBIN", "HDFC", "ICIC", "PUNB", "BARB"]) + "0" + self.digits(6)

    def account(self):
        return self.digits(self.r.choice([11, 12, 14]))

    def email(self, name):
        return name.lower().replace(" ", ".") + "@example.org"

    def upi(self, name):
        return name.split()[0].lower() + str(self.r.randint(10, 99)) + "@" + self.r.choice(UPI_SUFFIX)

    def voter(self):
        return "".join(self.r.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(3)) + self.digits(7)

    def passport(self):
        return self.r.choice("JKLMNPRSTUVWZ") + self.digits(7)

    def ip(self):
        return f"{self.r.choice([49, 103, 117, 152, 182])}.{self.r.randint(1, 254)}.{self.r.randint(1, 254)}.{self.r.randint(1, 254)}"

    def dob(self, minor=False):
        years = self.r.randint(3, 15) if minor else self.r.randint(22, 60)
        d = date.today() - timedelta(days=years * 365 + self.r.randint(10, 300))
        return d.strftime("%d/%m/%Y")

    def address(self):
        return (f"House No {self.r.randint(1, 300)}, Ward {self.r.randint(1, 20)}, "
                f"{self.r.choice(VILLAGES)}, District {self.r.choice(DISTRICTS)}")


# ---------------------------------------------------------------- file writers
def _pdf(path, lines):
    """Tiny one-page text PDF without extra libraries."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    body = "BT /F1 11 Tf 72 760 Td 14 TL " + " ".join(f"({esc(t)}) Tj T*" for t in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            "/Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(body)} >>\nstream\n{body}\nendstream",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offs).encode()
    out += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(path, "wb") as f:
        f.write(out)


def _xlsx(path, sheet, rows):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    for r in rows:
        ws.append(r)
    wb.save(path)


def _docx(path, paras):
    import docx
    d = docx.Document()
    for p in paras:
        d.add_paragraph(p)
    d.save(path)


def _pptx(path, title, text):
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = title
    s.shapes.add_textbox(Inches(1), Inches(2), Inches(8), Inches(2)).text_frame.text = text
    prs.save(path)


# ---------------------------------------------------------------- templates
# Each returns (filename, expected {type: count}). Types not listed must not appear,
# except those in OPTIONAL (side findings that are acceptable).
OPTIONAL = {"Other language"}


def t_register(f: Fake, d, i):
    n = f.r.randint(5, 15)
    rows = [["Beneficiary Name", "Mobile No", "Aadhaar No", "Age", "Village"]]
    minors = 0
    for k in range(n):
        age = f.r.randint(8, 17) if k == 0 else f.r.randint(20, 70)
        minors += age < 18
        rows.append([f.name(), f.mobile(), f.aadhaar(), age, f.r.choice(VILLAGES)])
    p = os.path.join(d, f"beneficiary_register_{i}.xlsx")
    _xlsx(p, "Register", rows)
    return p, {"Name": n, "Mobile": n, "Aadhaar": n, "Age": n, "Child (under 18)": minors, "Address": n}


def t_staff(f: Fake, d, i):
    n = f.r.randint(4, 12)
    lines = ["Employee Name,PAN,Account No,IFSC,Email"]
    for _ in range(n):
        nm = f.name()
        lines.append(f"{nm},{f.pan()},{f.account()},{f.ifsc()},{f.email(nm)}")
    p = os.path.join(d, f"staff_bank_{i}.csv")
    open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return p, {"Name": n, "PAN": n, "Bank account": n, "IFSC": n, "Email": n}


def t_casenote(f: Fake, d, i):
    nm, asha = f.name(), f.name()
    paras = ["Field visit note",
             f"Today {nm} came to the sub-centre with her son. She has {f.r.choice(HEALTH)} and needs follow-up.",
             f"Her mobile number is {f.mobile()}.",
             f"Name of ASHA: {asha}",
             "Next visit planned after two weeks."]
    p = os.path.join(d, f"case_note_{i}.docx")
    _docx(p, paras)
    return p, {"Name": 2, "Mobile": 1, "Health data": 1}


def t_letter(f: Fake, d, i):
    lines = [f"To: Mr. {f.name()}", f"PAN: {f.pan()}", f"Address: {f.address()}",
             f"Phone: {f.mobile()}", "Subject: Honorarium for the training programme"]
    p = os.path.join(d, f"letter_{i}.pdf")
    _pdf(p, lines)
    return p, {"Name": 1, "PAN": 1, "Address": 1, "Mobile": 1}


def t_hindi(f: Fake, d, i):
    age = f.r.randint(22, 60)
    txt = (f"नाम: {f.name_hi()}\nपिता का नाम: {f.name_hi()}\n"
           f"मोबाइल: {f.mobile().translate(DEV)}\n"
           f"आधार संख्या: {f.aadhaar().translate(DEV)}\n"
           f"उम्र: {str(age).translate(DEV)} वर्ष\n")
    p = os.path.join(d, f"hindi_register_{i}.txt")
    open(p, "w", encoding="utf-8").write(txt)
    return p, {"Name": 2, "Mobile": 1, "Aadhaar": 1, "Age": 1}


def t_deck(f: Fake, d, i):
    nm = f.name()
    p = os.path.join(d, f"case_study_{i}.pptx")
    _pptx(p, "Case study", f"Smt. {nm} runs a self-help group. Email {f.email(nm)}, UPI {f.upi(nm)}.")
    return p, {"Name": 1, "Email": 1, "UPI ID": 1}


def t_ids(f: Fake, d, i):
    txt = (f"Voter ID: {f.voter()}\nPassport No: {f.passport()}\nGSTIN: {f.gstin()}\n"
           f"Login from IP {f.ip()}\nDevice ID: a{f.digits(15)}\n")
    p = os.path.join(d, f"verification_{i}.txt")
    open(p, "w", encoding="utf-8").write(txt)
    return p, {"Voter ID": 1, "Passport": 1, "GSTIN": 1, "IP address": 1, "Device ID": 1}


def t_child(f: Fake, d, i):
    p = os.path.join(d, f"school_admission_{i}.docx")
    _docx(p, ["Admission form", f"Student Name: {f.name()}", f"DOB: {f.dob(minor=True)}"])
    return p, {"Name": 1, "Date of birth": 1, "Child (under 18)": 1}


def t_pw_tracker(f: Fake, d, i):
    n = f.r.randint(6, 14)
    rows = [["S.No", "Name of\nPregnant women", "Husband_Name", "Mobile No.", "Village", "Age",
             "RCH ID", "ABHA No", "LMP Date", "EDD", "Hb", "BP", "HRP Type", "Name of ASHA"]]
    minors = hrp_n = uid = 0
    for k in range(n):
        age = f.r.randint(16, 17) if k == 0 else f.r.randint(19, 38)
        hrp = f.r.choice(["Severe anaemia", "None", "PIH", "Previous C-section"])
        hrp_n += hrp != "None"  # "None" = no high-risk condition; not counted
        minors += age < 18
        lmp = date.today() - timedelta(days=f.r.randint(30, 250))
        rch = f.digits(12)
        uid += possible_aadhaar(rch)  # some 12-digit IDs pass the Aadhaar checksum by chance
        mob = "#VALUE!" if k == 1 else int(f.mobile())  # Excel junk: a data-quality note, not a mobile
        dob_or_age = (date.today() - timedelta(days=age * 365 + 40)) if k == 2 else age
        rows.append([k + 1, f.name(), f.name(), mob, f.r.choice(VILLAGES), dob_or_age,
                     int(rch), int("91" + f.digits(12)), lmp, lmp + timedelta(days=280),
                     round(f.r.uniform(7, 13), 1), f"{f.r.randint(100, 140)}/{f.r.randint(60, 90)}",
                     hrp, f.name()])
    p = os.path.join(d, f"PW_tracker_{i}.xlsx")
    _xlsx(p, "PW Tracker", rows)
    return p, {"Name": 3 * n, "Mobile": n - 1, "Address": n, "Age": n, "Child (under 18)": minors,
               "Health ID": n, "ABHA number": n, "Health data": 4 * n + hrp_n, "Possible Aadhaar": uid}


def t_masha(f: Fake, d, i):
    n = f.r.randint(5, 12)
    rows = [["Block", "Facility HFR ID", "ASHA / U-ASHA Name", "ASHWIN Id", "DUHC / ASHA Facilitator ID",
             "Beneficiary Name (ID)", "Village"]]
    for _ in range(n):
        rows.append([f.r.choice(DISTRICTS), "IN" + f.digits(10), f.name(), "A18" + f.digits(6),
                     "F18" + f.digits(6), f"{f.name()}  ({f.digits(11)})", f.r.choice(VILLAGES)])
    p = os.path.join(d, f"m_ASHA_{i}.xlsx")
    _xlsx(p, "m-ASHA", rows)
    return p, {"Name": 2 * n, "Employee ID": 2 * n, "Health ID": n, "Address": n}


def t_hmis(f: Fake, d, i):
    rows = [["Indicator", "PW with age 15-19 years", "PW with Hb<7", "Ach%", "PW Registration",
             "ELA vs PW Registration", "Increment%", "Status"]]
    for _ in range(f.r.randint(5, 10)):
        rows.append([f"Out of total number of NEW Pregnant Women registered with age 15-19 years",
                     f.r.randint(1, 90), f.r.randint(1, 40), f.r.random() * 100, f.r.randint(10, 900),
                     f.r.choice([">60% to <80%", ">80% to <100%", "<50%"]), f.r.random() * 3,
                     f.r.choice(["Achieved", "Not achieved"])])
    p = os.path.join(d, f"HMIS_summary_{i}.xlsx")
    _xlsx(p, "Summary", rows)
    return p, {}


def t_dashboard(f: Fake, d, i):
    rows = [["Dashboard Name", "Indicator Name", "District Name", "Value"]]
    for _ in range(f.r.randint(5, 12)):
        rows.append([f.r.choice(["MCH review", "TB tracker", "Nutrition"]),
                     f.r.choice(["ANC coverage", "Immunisation", "Stunting"]),
                     f.r.choice(DISTRICTS), f.r.randint(10, 99)])
    p = os.path.join(d, f"dashboard_{i}.xlsx")
    _xlsx(p, "Indicators", rows)
    return p, {}


def t_techlog(f: Fake, d, i):
    txt = (f"Build version 1.{f.r.randint(2, 9)}.3.{f.r.randint(1, 9)}\n"
           f"Order no {f.mobile()} dispatched at 12:30:45\n"
           f"Invoice {f.bad_aadhaar()} paid\nServer 127.0.0.1 restarted\nPython 3.11.9.1 build ok\n")
    p = os.path.join(d, f"system_log_{i}.txt")
    open(p, "w", encoding="utf-8").write(txt)
    return p, {}


def t_places(f: Fake, d, i):
    p = os.path.join(d, f"programme_update_{i}.docx")
    _docx(p, ["Programme update",
              "The camp at Indira Gandhi Hospital on Mahatma Gandhi Road was held after Durga Puja.",
              f"Coverage rose to {f.r.randint(60, 95)}% in {f.r.choice(DISTRICTS)} district.",
              "Search and architecture reviews are complete; see email address list in annex."])
    return p, {}


def t_refnos(f: Fake, d, i):
    lines = ["Reference No,Amount,Status"]
    for _ in range(f.r.randint(5, 10)):
        lines.append(f"{f.bad_aadhaar()},{f.r.randint(100, 9999)},Paid")
    p = os.path.join(d, f"payments_ref_{i}.csv")
    open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return p, {}


TEMPLATES = [t_register, t_staff, t_casenote, t_letter, t_hindi, t_deck, t_ids, t_child,
             t_pw_tracker, t_masha, t_dashboard, t_techlog, t_places, t_refnos, t_hmis]


def generate(folder: str, files: int = 300, seed: int = 2026) -> dict:
    os.makedirs(folder, exist_ok=True)
    f = Fake(seed)
    key = {}
    for i in range(files):
        t = TEMPLATES[i % len(TEMPLATES)]
        p, exp = t(f, folder, i // len(TEMPLATES) + 1)
        key[os.path.basename(p)] = {k: v for k, v in exp.items() if v}
    with open(os.path.join(folder, "answer_key.json"), "w", encoding="utf-8") as fh:
        json.dump(key, fh, indent=1)
    return key


# ---------------------------------------------------------------- scoring
def score(folder: str, key: dict | None = None, ocr: bool = False) -> dict:
    if key is None:
        key = json.load(open(os.path.join(folder, "answer_key.json"), encoding="utf-8"))
    cfg = ScanConfig(roots=[folder], ocr=ocr)
    tp, fp, fn = Counter(), Counter(), Counter()
    errors, times = [], []
    t0 = time.perf_counter()
    for fname, exp in key.items():
        p = os.path.join(folder, fname)
        s = time.perf_counter()
        r = scan_file(p, cfg)
        times.append((time.perf_counter() - s, fname))
        got = dict(r.counts) if r else {}
        for t in set(exp) | set(got):
            if t in OPTIONAL and t not in exp:
                continue
            e, g = exp.get(t, 0), got.get(t, 0)
            tp[t] += min(e, g)
            if g > e:
                fp[t] += g - e
            if e > g:
                fn[t] += e - g
            if e != g:
                errors.append({"file": fname, "type": t, "expected": e, "found": g})
    elapsed = time.perf_counter() - t0
    per_type = {}
    for t in sorted(set(tp) | set(fp) | set(fn)):
        rec = tp[t] / (tp[t] + fn[t]) if tp[t] + fn[t] else None
        prec = tp[t] / (tp[t] + fp[t]) if tp[t] + fp[t] else None
        per_type[t] = {"tp": tp[t], "fp": fp[t], "fn": fn[t], "recall": rec, "precision": prec}
    T, P, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    times.sort(reverse=True)
    return {
        "version": __version__, "when": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "machine": {"os": platform.platform(), "cpu": platform.processor() or platform.machine(),
                    "cores": os.cpu_count()},
        "files": len(key), "seconds": round(elapsed, 2),
        "files_per_minute": round(len(key) / elapsed * 60, 1) if elapsed else None,
        "recall": T / (T + N) if T + N else None, "precision": T / (T + P) if T + P else None,
        "per_type": per_type, "errors": errors[:200],
        "slowest": [{"file": n, "seconds": round(s, 3)} for s, n in times[:10]],
    }


def _pct(x):
    return "–" if x is None else f"{x * 100:.1f}%"


def render_html(res: dict) -> str:
    from html import escape as e
    rows = "".join(
        f"<tr><td>{e(t)}</td><td>{v['tp']}</td><td>{v['fp']}</td><td>{v['fn']}</td>"
        f"<td>{_pct(v['recall'])}</td><td>{_pct(v['precision'])}</td></tr>"
        for t, v in res["per_type"].items())
    errs = "".join(f"<tr><td>{e(x['file'])}</td><td>{e(x['type'])}</td><td>{x['expected']}</td>"
                   f"<td>{x['found']}</td></tr>" for x in res["errors"]) or "<tr><td colspan=4>None</td></tr>"
    m = res["machine"]
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>DPDP Scanner benchmark</title>
<style>body{{font:15px/1.5 'Segoe UI',system-ui,sans-serif;margin:0;color:#14213d;background:#f3f6fa}}
header{{background:#0b1f3a;color:#fff;padding:22px 32px}}main{{padding:20px 32px;max-width:1000px}}
.k{{display:flex;gap:14px;flex-wrap:wrap}}.k div{{background:#fff;border:1px solid #e3e8ef;border-radius:10px;padding:12px 16px;min-width:150px}}
.k b{{display:block;font-size:26px;color:#0e8c7e}}table{{border-collapse:collapse;background:#fff;width:100%;margin:10px 0 24px}}
th,td{{border-bottom:1px solid #e3e8ef;padding:6px 10px;text-align:left}}th{{background:#f4f7fb}}</style></head><body>
<header><h1 style="margin:0">Benchmark on the golden test set</h1><div>Synthetic data only · v{e(res['version'])} · {e(res['when'])}</div></header><main>
<div class="k"><div><b>{_pct(res['recall'])}</b>recall (found / expected)</div><div><b>{_pct(res['precision'])}</b>precision (correct / found)</div>
<div><b>{res['files_per_minute']}</b>files per minute</div><div><b>{res['files']}</b>files in {res['seconds']} s</div></div>
<p>Machine: {e(m['os'])} · {e(str(m['cpu']))} · {m['cores']} cores</p>
<h2>By PII type</h2><table><tr><th>PII type</th><th>Correct</th><th>False alarms</th><th>Missed</th><th>Recall</th><th>Precision</th></tr>{rows}</table>
<h2>Differences from the answer key</h2><table><tr><th>File</th><th>PII type</th><th>Expected</th><th>Found</th></tr>{errs}</table>
</main></body></html>"""


def run(out_dir: str, files: int = 300, seed: int = 2026, ocr: bool = False) -> tuple[dict, str]:
    folder = os.path.join(out_dir, "golden_set")
    key = generate(folder, files, seed)
    res = score(folder, key, ocr)
    with open(os.path.join(out_dir, "benchmark.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    html = os.path.join(out_dir, "benchmark.html")
    with open(html, "w", encoding="utf-8") as fh:
        fh.write(render_html(res))
    return res, html
