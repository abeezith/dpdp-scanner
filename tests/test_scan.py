import json
import os

from dpdp_scanner import report
from dpdp_scanner.scanner import ScanConfig, Scanner, mask


def run(sample_dir, tmp_path, dbs=False):
    cfg = ScanConfig(roots=[str(sample_dir)], ocr=False)
    sc = Scanner(cfg)
    st = sc.run()
    if dbs:
        st = sc.scan_selected_dbs()
    return st, report.write(st, cfg, str(tmp_path))


def by_name(st):
    return {r.name: r for r in st.results}


def test_scan_files(sample_dir, tmp_path):
    st, data = run(sample_dir, tmp_path)
    r = by_name(st)
    assert {"Name", "Aadhaar"} <= set(r["notes.txt"].counts)
    assert {"Name", "Mobile"} <= set(r["hindi.txt"].counts)
    assert "Other language" in r["tamil.txt"].counts
    assert "clean.txt" not in r
    assert r["list.csv"].counts["Mobile"] == 2 and r["list.csv"].counts["Name"] == 2
    assert {"PAN", "Bank account", "Name"} <= set(r["staff.xlsx"].counts)
    assert any(f.location.startswith("Staff!B2") for f in r["staff.xlsx"].findings)
    assert {"Name", "Mobile", "Date of birth", "Aadhaar"} <= set(r["form.docx"].counts)
    assert {"Name", "Email"} <= set(r["deck.pptx"].counts)
    assert {"PAN", "Mobile", "Name"} <= set(r["letter.pdf"].counts)
    assert all(f.location == "page 1" for f in r["letter.pdf"].findings)
    assert r["old.doc"].status == "flagged"
    # database flagged, not scanned yet
    assert [d.kind for d in st.dbs] == ["SQLite"]
    assert "app.db" not in r


def test_scan_db(sample_dir, tmp_path):
    st, data = run(sample_dir, tmp_path, dbs=True)
    r = by_name(st)["app.db"]
    assert r.counts["Mobile"] == 2 and r.counts["Name"] == 2 and r.counts["Health data"] == 2
    assert st.dbs[0].scanned


def test_report_has_no_raw_values(sample_dir, tmp_path):
    st, data = run(sample_dir, tmp_path, dbs=True)
    folder = data["folder"]
    for f in ("findings.csv", "summary.csv", "databases.csv", "report.json", "report.html"):
        assert os.path.isfile(os.path.join(folder, f))
    blob = "".join(open(os.path.join(folder, f), encoding="utf-8-sig").read()
                   for f in ("findings.csv", "report.json", "report.html"))
    for raw in ("2345 6789 0124", "ABCPE1234F", "9876543210", "Ramesh Kumar", "sunita.d@example.org"):
        assert raw not in blob
    j = json.load(open(os.path.join(folder, "report.json"), encoding="utf-8"))
    assert j["summary"]["files_with_pii"] >= 8


def test_mask():
    assert mask("Aadhaar", "2345 6789 0124") == "XXXXXXXX0124"
    assert mask("Email", "ramesh@gmail.com") == "r***@gmail.com"
    assert mask("Name", "Ramesh Kumar") == "R*** K***"


def test_column_false_positives(tmp_path):
    import openpyxl
    d = tmp_path / "in"
    d.mkdir()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Dashboard Name", "Name", "Owner Name", "Age", "Mobile"])
    ws.append(["Sales Overview", "Q1 Review", "Anil Sharma", "NA", "-"])
    ws.append(["Field Tracker", "Budget Plan", "Rekha Verma", "", ""])
    wb.save(d / "dash.xlsx")
    st = Scanner(ScanConfig(roots=[str(d)], ocr=False)).run()
    counts = st.results[0].counts
    assert counts == {"Name": 2}, counts


def test_child_column(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    (d / "kids.csv").write_text("Student Name,Age,Mobile\nRavi Kumar,9,9876543210\nSita Devi,17,9123456780\nAnil Sharma,25,9988776655\n")
    st = Scanner(ScanConfig(roots=[str(d)], ocr=False)).run()
    assert st.results[0].counts.get("Child (under 18)") == 2
    assert st.results[0].risk == "high"


def test_quick_scan_stops_at_first_pii(tmp_path):
    rows = ["Name,Mobile,PAN"] + [f"Person {i},98765432{i:02d},ABCPE{1000 + i}F" for i in range(50)]
    (tmp_path / "staff.csv").write_text("\n".join(rows), encoding="utf-8")
    (tmp_path / "notes.txt").write_text("nothing personal here\n" * 20, encoding="utf-8")
    full = Scanner(ScanConfig(roots=[str(tmp_path)], ocr=False)).run()
    quick = Scanner(ScanConfig(roots=[str(tmp_path)], ocr=False, quick=True)).run()
    f = {r.name: r for r in full.results if r.counts}
    q = {r.name: r for r in quick.results if r.counts}
    assert set(f) == set(q) == {"staff.csv"}
    assert q["staff.csv"].total < f["staff.csv"].total
    assert any("quick scan" in n for n in q["staff.csv"].notes)
