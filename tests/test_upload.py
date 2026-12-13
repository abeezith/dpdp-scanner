import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from receiver import make_handler  # noqa: E402

from dpdp_scanner import upload  # noqa: E402


def test_send_roundtrip(tmp_path):
    store = tmp_path / "store"
    store.mkdir()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler("tok", str(store)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    rep = tmp_path / "report.json"
    rep.write_text(json.dumps({"meta": {"hostname": "PF-LAP-01"}, "summary": {"files_with_pii": 3},
                               "databases": []}))
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    assert upload.send(str(rep), url, "tok").startswith("200")
    files = os.listdir(store)
    assert "index.csv" in files and any(f.startswith("PF-LAP-01_") for f in files)
    try:
        upload.send(str(rep), url, "wrong")
        assert False
    except Exception as e:
        assert "401" in str(e)
    srv.shutdown()
