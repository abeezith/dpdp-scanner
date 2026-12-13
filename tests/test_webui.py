import time

from dpdp_scanner.webui import Api


def test_api_flow(sample_dir, tmp_path, monkeypatch):
    api = Api()
    api.cfg0["output_dir"] = str(tmp_path)
    info = api.init()
    assert info["version"] and isinstance(info["roots"], list)
    assert api.start_scan({"roots": [str(sample_dir)], "ocr": False, "max_file_mb": 100})["ok"]
    for _ in range(200):
        if not api.running():
            break
        time.sleep(0.05)
    s = api.state()
    assert s["started"] and not s["running"] and s["report_folder"]
    assert s["tiles"]["pii"] >= 8 and s["dbs"][0]["kind"] == "SQLite"
    first = s["results"][0]
    d = api.details(first["id"])
    assert d["findings"] and all("hint" in f for f in d["findings"])
    api.toggle_db(0)
    api.toggle_db(0)
    assert api.scan_dbs()["ok"]
    for _ in range(200):
        if not api.running():
            break
        time.sleep(0.05)
    assert any(r["name"] == "app.db" for r in api.state()["results"])
    assert api.clear() and api.state()["started"] is False
