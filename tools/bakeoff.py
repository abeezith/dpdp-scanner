"""Model bake-off on the human-labelled golden free-text set (epic E12, story S12.5).

Runs on the PF laptop only (the golden sheet holds real text). Prints and writes
COUNTS only, never text or values.

    pip install openpyxl transformers torch            # + gliner for the GLiNER model
    python tools/bakeoff.py golden_freetext_v1.xlsx --out bakeoff.csv

Golden sheet: one row per line; label columns PERSON, VILLAGE_ADDRESS, FACILITY,
HEALTH, DESIGNATION, ID. A cell holds the exact span(s) separated by "|", or
"y" when the labeller only marked presence. Scoring:
- span cells: a predicted span counts as TP when it matches a gold span
  (case and spacing ignored, or one contains the other); unmatched predictions
  are FP, unmatched gold spans FN;
- "y" cells: line-level presence (TP/FN), predictions on unlabelled lines FP.
The rules engine (current scanner) is scored the same way as a baseline.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time

LABELS = ("PERSON", "VILLAGE_ADDRESS", "FACILITY", "HEALTH", "DESIGNATION", "ID")

# Candidate models and how their tags map to our labels
MODELS = {
    "indic-pii-redactor-small": {
        "hf": "altslate/indic-pii-redactor-small", "kind": "token",
        "map": {"PERSON": "PERSON", "NAME": "PERSON", "PERSON_NAME": "PERSON", "ADDRESS": "VILLAGE_ADDRESS",
                "PINCODE": "VILLAGE_ADDRESS", "PIN_CODE": "VILLAGE_ADDRESS", "AADHAAR": "ID", "PAN": "ID",
                "PHONE": "ID", "BANK_ACCOUNT": "ID", "VOTER_ID": "ID", "PASSPORT": "ID", "EMAIL": "ID",
                "DOB": "ID", "UPI_ID": "ID", "DRIVING_LICENCE": "ID"},
    },
    "IndicNER": {
        "hf": "ai4bharat/IndicNER", "kind": "token",
        "map": {"PER": "PERSON", "LOC": "VILLAGE_ADDRESS", "ORG": "FACILITY"},
    },
    "gliner-multi-pii": {
        "hf": "urchade/gliner_multi_pii-v1", "kind": "gliner",
        "labels": {"person": "PERSON", "address": "VILLAGE_ADDRESS", "village": "VILLAGE_ADDRESS",
                   "hospital": "FACILITY", "medical condition": "HEALTH", "job title": "DESIGNATION",
                   "phone number": "ID", "id number": "ID"},
    },
}

RULES_MAP = {"Name": "PERSON", "Address": "VILLAGE_ADDRESS", "Health data": "HEALTH"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def load_golden(path):
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    rows = ws.iter_rows(values_only=True)
    head = [str(h or "").strip() for h in next(rows)]
    col = {h: i for i, h in enumerate(head)}
    out = []
    for r in rows:
        text = r[col["text"]] if "text" in col else None
        if not text:
            continue
        gold = {}
        labelled = False
        for lab in LABELS:
            v = r[col[lab]] if lab in col else None
            if v is None or str(v).strip() == "":
                continue
            labelled = True
            v = str(v).strip()
            gold[lab] = "y" if v.lower() in ("y", "yes", "1", "x", "true") else [norm(x) for x in v.split("|") if x.strip()]
        if "labelled_at" in col and r[col["labelled_at"]]:
            labelled = True
        out.append({"text": str(text), "gold": gold, "labelled": labelled})
    return out


def predictor(name):
    if name == "rules":
        sys.path.insert(0, ".")
        from dpdp_scanner.detectors import detect, CATEGORIES

        def run(t):
            res = []
            for m in detect(t):
                lab = RULES_MAP.get(m.pii_type) or ("ID" if CATEGORIES.get(m.pii_type) in ("Government ID", "Contact", "Health") else None)
                if lab:
                    res.append((lab, m.value))
            return res
        return run
    spec = MODELS[name]
    if spec["kind"] == "gliner":
        from gliner import GLiNER
        model = GLiNER.from_pretrained(spec["hf"])
        labs = list(spec["labels"])

        def run(t):
            return [(spec["labels"][e["label"]], e["text"]) for e in model.predict_entities(t, labs, threshold=0.5)]
        return run
    from transformers import pipeline
    nlp = pipeline("token-classification", model=spec["hf"], aggregation_strategy="simple")

    def run(t):
        res = []
        for e in nlp(t):
            tag = re.sub(r"^[BI]-", "", e.get("entity_group") or e.get("entity", "")).upper()
            lab = spec["map"].get(tag)
            if lab:
                res.append((lab, e["word"]))
        return res
    return run


def score(rows, run):
    c = {lab: {"TP": 0, "FP": 0, "FN": 0} for lab in LABELS}
    t0 = time.perf_counter()
    for row in rows:
        pred = {}
        for lab, v in run(row["text"]):
            pred.setdefault(lab, []).append(norm(v))
        for lab in LABELS:
            g, p = row["gold"].get(lab), pred.get(lab, [])
            if g == "y":
                c[lab]["TP" if p else "FN"] += 1
                continue
            g = list(g or [])
            for x in p:
                hit = next((y for y in g if x == y or (len(x) > 2 and (x in y or y in x))), None)
                if hit is not None:
                    c[lab]["TP"] += 1
                    g.remove(hit)
                else:
                    c[lab]["FP"] += 1
            c[lab]["FN"] += len(g)
    secs = time.perf_counter() - t0
    return c, secs


def prf(d):
    p = d["TP"] / (d["TP"] + d["FP"]) if d["TP"] + d["FP"] else 0.0
    r = d["TP"] / (d["TP"] + d["FN"]) if d["TP"] + d["FN"] else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("golden")
    ap.add_argument("--models", default="rules," + ",".join(MODELS))
    ap.add_argument("--out", default="bakeoff.csv")
    a = ap.parse_args(argv)
    rows = [r for r in load_golden(a.golden) if r["labelled"]]
    if not rows:
        sys.exit("No labelled rows yet: fill the label columns first.")
    print(f"{len(rows)} labelled lines")
    table = []
    for name in a.models.split(","):
        try:
            run = predictor(name)
        except Exception as e:  # missing package or model
            print(f"{name}: skipped ({type(e).__name__}: {str(e)[:80]})")
            continue
        c, secs = score(rows, run)
        for lab in LABELS:
            p, r, f = prf(c[lab])
            table.append({"model": name, "label": lab, **c[lab], "precision": round(p, 3), "recall": round(r, 3),
                          "f1": round(f, 3), "ms_per_line": round(1000 * secs / len(rows), 1)})
        tot = {k: sum(c[l][k] for l in LABELS) for k in ("TP", "FP", "FN")}
        p, r, f = prf(tot)
        print(f"{name}: P {p:.3f} R {r:.3f} F1 {f:.3f} · {1000 * secs / len(rows):.0f} ms/line")
    with open(a.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
