"""Optional, explicit upload of report.json to a central server set by IT.

This is the only network call the tool makes, and only when the person
presses "Send report".
"""
from __future__ import annotations

import json
import urllib.request


def send(report_json_path: str, url: str, token: str = "", timeout: int = 30) -> str:
    if not url.lower().startswith(("https://", "http://")):
        raise ValueError("server_url must start with https://")
    with open(report_json_path, "rb") as f:
        body = f.read()
    json.loads(body)  # sanity check
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return f"{r.status} {r.read(200).decode('utf-8', 'replace')}"
