"""Reference receiver for "Send report" (central server, run by IT).

    python receiver.py --port 8443 --token SECRET --store ./reports

Saves each report.json as <hostname>_<time>.json and appends one line per
laptop to index.csv. Put it behind HTTPS (reverse proxy) in production.
Uses only the Python standard library.
"""
import argparse
import csv
import json
import os
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 50 * 1024 * 1024


def make_handler(token: str, store: str):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            if token and self.headers.get("Authorization") != f"Bearer {token}":
                return self._reply(401, "unauthorised")
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._reply(413, "bad size")
            try:
                data = json.loads(self.rfile.read(n))
                meta, summ = data["meta"], data["summary"]
            except (ValueError, KeyError):
                return self._reply(400, "not a scanner report")
            host = re.sub(r"[^A-Za-z0-9_-]", "_", str(meta.get("hostname", "unknown")))[:60]
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            with open(os.path.join(store, f"{host}_{stamp}.json"), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            idx = os.path.join(store, "index.csv")
            new = not os.path.exists(idx)
            with open(idx, "a", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["received", "hostname", "user", "scan_finished", "files_scanned",
                                "files_with_pii", "high_risk_files", "databases", "pii_by_type"])
                w.writerow([stamp, host, meta.get("user"), meta.get("finished"), meta.get("files_scanned"),
                            summ.get("files_with_pii"), summ.get("high_risk_files"),
                            len(data.get("databases", [])), json.dumps(summ.get("pii_by_type"))])
            self._reply(200, "stored")

        def _reply(self, code, msg):
            self.send_response(code)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(msg.encode())

    return H


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--token", default=os.environ.get("DPDP_TOKEN", ""))
    ap.add_argument("--store", default="reports")
    a = ap.parse_args()
    os.makedirs(a.store, exist_ok=True)
    print(f"Listening on {a.host}:{a.port}, saving to {a.store}")
    ThreadingHTTPServer((a.host, a.port), make_handler(a.token, a.store)).serve_forever()
