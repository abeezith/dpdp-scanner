"""Settings from config.json next to the program (set by IT)."""
from __future__ import annotations

import json
import os
import sys

DEFAULTS = {
    "server_url": "",        # e.g. https://dpo.example.org/api/reports ; empty hides "Send report"
    "server_token": "",      # shared secret sent as Bearer token
    "output_dir": "",        # default: Documents\DPDP_Scans
    "ocr": True,
    "max_file_mb": 100,
    "include_appdata": False,
}


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load() -> dict:
    cfg = dict(DEFAULTS)
    p = os.path.join(app_dir(), "config.json")
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
    if not cfg["output_dir"]:
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        cfg["output_dir"] = os.path.join(docs if os.path.isdir(docs) else os.path.expanduser("~"), "DPDP_Scans")
    return cfg
