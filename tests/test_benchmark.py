from dpdp_scanner import benchmark
from dpdp_scanner.detectors import detect
from dpdp_scanner.scanner import ScanConfig, scan_file


def test_golden_set_scores_perfectly(tmp_path):
    key = benchmark.generate(str(tmp_path), files=48, seed=7)
    res = benchmark.score(str(tmp_path), key)
    assert res["errors"] == [], res["errors"][:5]
    assert res["recall"] == 1.0 and res["precision"] == 1.0


def test_benchmark_run_writes_report(tmp_path):
    res, html = benchmark.run(str(tmp_path), files=12, seed=3)
    assert res["files"] == 12 and open(html, encoding="utf-8").read().startswith("<!DOCTYPE html>")


def test_upi_before_full_stop():
    assert [m.pii_type for m in detect("Pay by UPI asha12@oksbi.")] == ["UPI ID"]


def test_bare_91_reference_is_not_mobile():
    assert not [m for m in detect("Reference 919876543210 paid") if m.pii_type == "Mobile"]
    assert [m for m in detect("Mobile 919876543210") if m.pii_type == "Mobile"]


def test_plain_header_row_is_not_data(tmp_path):
    p = tmp_path / "d.csv"
    p.write_text("Dashboard Name,Indicator Name,Value\nTB tracker,ANC coverage,45\n", encoding="utf-8")
    r = scan_file(str(p), ScanConfig(roots=[]))
    assert not r.counts


def test_account_column_wins_over_aadhaar_checksum(tmp_path):
    f = benchmark.Fake(1)
    acct = f.aadhaar(spaced=False)  # 12 digits that pass the Aadhaar checksum
    p = tmp_path / "s.csv"
    p.write_text(f"Employee Name,Account No,IFSC\nAnil Sharma,{acct},SBIN0001234\n", encoding="utf-8")
    r = scan_file(str(p), ScanConfig(roots=[]))
    assert r.counts.get("Bank account") == 1 and "Aadhaar" not in r.counts


def test_decimals_are_not_ids():
    for t in ["Coverage 0.416736123456789 of target", "Value 4167.3612345678901234", "Ratio 12.234567890124"]:
        assert not [m for m in detect(t) if m.pii_type in ("Aadhaar", "Card number", "Bank account", "IMEI")], t


def test_ration_card_needs_digits():
    assert not [m for m in detect("Ration card Achieved") if m.pii_type == "Ration card"]
    assert [m for m in detect("Ration card: BR12345678") if m.pii_type == "Ration card"]


def test_aggregate_sheet_has_no_personal_columns(tmp_path):
    p = tmp_path / "hmis.csv"
    p.write_text("Block,PW with age 15-19 years,PW with Hb<7,Village\nSiwan,12,4,Rampur\n", encoding="utf-8")
    assert not scan_file(str(p), ScanConfig(roots=[])).counts


def test_name_with_id_in_cell(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("ASHA Name (ID),Block\nSunita Devi (123456),Siwan\nKamla Bai (234567),Siwan\n", encoding="utf-8")
    assert scan_file(str(p), ScanConfig(roots=[])).counts.get("Name") == 2
