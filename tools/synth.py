"""Synthetic training data for Smart check (epic E12, story S12.6).

Makes labelled sentences from templates and FAKE values only (no PF data), so
it works under DPO option A. Output: JSONL, one {"text", "spans":[[start, end,
label], ...], "template", "lang", "noise"} per line.

    python tools/synth.py --n 20000 --out synth.jsonl [--villages lgd_bihar.csv] [--seed 1]

Labels: PERSON, VILLAGE_ADDRESS, FACILITY, HEALTH, DESIGNATION, ID. FACILITY and
DESIGNATION are "not PII" labels so the model learns to leave them alone.
Templates use {SLOT} markers; each slot's filler is recorded as a span.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dpdp_scanner import vocab  # noqa: E402
from dpdp_scanner.benchmark import Fake  # noqa: E402

VILLAGES = ["Pakdi", "Daraundha", "Barharia", "Lalpur", "Rampur Khurd", "Bhagwanpur", "Maharajganj",
            "Hasanpura", "Goriakothi", "Siswan", "Raghunathpur", "Andar", "Nautan", "Mairwa", "Ziradei",
            "बड़हरिया", "लालपुर", "भगवानपुर", "रघुनाथपुर", "हसनपुरा"]
DISTRICTS = ["Siwan", "Saran", "Gopalganj", "Patna", "Gaya", "सिवान", "सारण"]
FACILITY_PAT = ["APHC {v}", "PHC {v}", "HSC {v}", "HWC {v}", "Sadar Hospital {d}", "CHC {v}",
                "Referral Hospital {v}", "District Hospital {d}", "PMCH Patna", "AIIMS Patna",
                "सदर अस्पताल {d}", "प्राथमिक स्वास्थ्य केंद्र {v}"]
DESIGNATIONS = ["ASHA", "ANM", "CHO", "AWW", "BCM", "MOIC", "Sahiya", "ASHA Facilitator", "आशा", "एएनएम",
                "सीएचओ", "आंगनबाड़ी सेविका"]
HAMLETS = ["tola", "टोला", "purwa", "basti", "majra"]
CASTE_PREFIX = ["Ahir", "Noniya", "Musahar", "Dusadh", "Yadav", "Harijan", "Paswan"]

# {P} person, {P2} second person, {V} village/address, {F} facility, {H} health, {D} designation,
# {M} mobile, {A} aadhaar-like id, {R} RCH-like id
TEMPLATES = [
    ("en", "{P}, w/o {P2}, Vill. {V}, mobile {M}, Hb {H}, referred to {F}."),
    ("en", "Name: {P}  Village: {V}  RCH ID: {R}  Condition: {H}"),
    ("en", "{D} {P} visited {P2} at {V}; found {H} and referred to {F}."),
    ("en", "High risk mother {P} ({V}) has {H}. Contact {M}."),
    ("en", "Follow-up: {P} from {V} missed ANC; {D} to call {M}."),
    ("en", "Dear Sir, this is to inform that {P}, resident of {V}, was admitted at {F} with {H}."),
    ("en", "Minutes: {D} {P} reported 3 cases of {H} in {V}; MOIC {P2} to visit {F}."),
    ("en", "Beneficiary {P} Aadhaar {A} delivered at {F}, outcome {H}."),
    ("hinglish", "{P} ko {H} hai, {D} {P2} ne {F} refer kiya. Gaon {V}."),
    ("hinglish", "{V} ki {P} ka bp high hai, mobile {M}, {D} dekh rahi hai."),
    ("hinglish", "Didi {P} ({V}) ka bacha ulta hai, {F} bheja gaya."),
    ("hi", "{P} पत्नी {P2}, ग्राम {V}, मोबाइल {M}, {H}, {F} रेफर।"),
    ("hi", "{D} {P} ने बताया कि {V} की {P2} को {H} है।"),
    ("hi", "लाभार्थी {P}, आरसीएच आईडी {R}, {H}, ग्राम {V}।"),
    ("hi", "{P} का प्रसव {F} में हुआ, {H}।"),
]
# Hard negatives: look like PII but are not (only FACILITY / DESIGNATION labels, or none)
NEGATIVES = [
    ("en", "Training of {D}s on {H} management at {F} on 12 March."),
    ("en", "{F} reported 42 institutional deliveries this month."),
    ("en", "Block {d} report: Gram Panchayat meetings held in 14 villages."),
    ("en", "Indira Gandhi Hospital and Rajendra Prasad Road are closed for repair."),
    ("en", "Janani Suraksha Yojana and PMMVY payments pending for 120 cases."),
    ("en", "Ram Navami holiday; {D} meeting moved to Monday."),
    ("hi", "{F} में {D} का प्रशिक्षण, विषय: {H}।"),
    ("hinglish", "Sabhi {D} kal {F} par meeting me aayein."),
]
OCR_SUBS = {"i": "1", "l": "1", "o": "0", "O": "0", "a": "e", "e": "c", "n": "m", "S": "5", "B": "8", "ा": "", "ि": "ी"}


class Gen:
    def __init__(self, seed, villages):
        self.r = random.Random(seed)
        self.f = Fake(seed)
        self.v = villages

    def person(self):
        return self.f.name_hi() if self.r.random() < 0.3 else self.f.name()

    def village(self):
        v = self.r.choice(self.v)
        if self.r.random() < 0.2:
            return f"{self.r.choice(CASTE_PREFIX)} {self.r.choice(HAMLETS)}"
        return v

    def facility(self):
        return self.r.choice(FACILITY_PAT).format(v=self.r.choice(self.v), d=self.r.choice(DISTRICTS))

    def health(self):
        return self.r.choice(vocab.ALL_HEALTH + ("Hb 7.2", "BP 150/100", "anaemia", "TB", "eclampsia"))

    def fill(self, tpl):
        slots = {"P": ("PERSON", self.person), "P2": ("PERSON", self.person), "V": ("VILLAGE_ADDRESS", self.village),
                 "F": ("FACILITY", self.facility), "H": ("HEALTH", self.health),
                 "D": ("DESIGNATION", lambda: self.r.choice(DESIGNATIONS)),
                 "M": ("ID", self.f.mobile), "A": ("ID", self.f.aadhaar), "R": ("ID", lambda: self.f.digits(12)),
                 "d": (None, lambda: self.r.choice(DISTRICTS))}
        text, spans, pos = "", [], 0
        for m in re.finditer(r"\{(\w+)\}", tpl):
            text += tpl[pos:m.start()]
            lab, fn = slots[m.group(1)]
            val = str(fn())
            if lab:
                spans.append([len(text), len(text) + len(val), lab])
            text += val
            pos = m.end()
        text += tpl[pos:]
        return text, spans

    def noise(self, text, spans):
        """OCR-like character errors that keep span offsets (1:1 substitutions or deletions handled)."""
        out, shift, new = [], 0, [list(s) for s in spans]
        for i, ch in enumerate(text):
            sub = OCR_SUBS.get(ch) if self.r.random() < 0.05 else None
            if sub is None:
                out.append(ch)
                continue
            out.append(sub)
            if len(sub) != 1:
                d = len(sub) - 1
                for s in new:
                    if s[0] > i + shift:
                        s[0] += d
                    if s[1] > i + shift:
                        s[1] += d
                shift += d
        return "".join(out), new


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--out", default="synth.jsonl")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--villages", help="CSV with a village name column (e.g. LGD export)")
    ap.add_argument("--noise", type=float, default=0.15, help="share of lines with OCR-like errors")
    a = ap.parse_args(argv)
    villages = VILLAGES
    if a.villages:
        with open(a.villages, encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        col = next(c for c in rows[0] if "village" in c.lower() and "name" in c.lower())
        villages = sorted({r[col].strip() for r in rows if r[col].strip()})
    g = Gen(a.seed, villages)
    stats = {}
    with open(a.out, "w", encoding="utf-8") as fh:
        for i in range(a.n):
            neg = g.r.random() < 0.2
            lang, tpl = g.r.choice(NEGATIVES if neg else TEMPLATES)
            text, spans = g.fill(tpl)
            noisy = g.r.random() < a.noise
            if noisy:
                text, spans = g.noise(text, spans)
            for s in spans:
                stats[s[2]] = stats.get(s[2], 0) + 1
            fh.write(json.dumps({"text": text, "spans": spans, "template": tpl, "lang": lang,
                                 "negative": neg, "noise": noisy}, ensure_ascii=False) + "\n")
    print(f"wrote {a.n} lines to {a.out}; spans: {stats}")


if __name__ == "__main__":
    main()
