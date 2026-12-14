"""Where a download came from. Windows keeps the site address in a hidden
stream (Zone.Identifier) next to every file a browser or mail app saved."""
from __future__ import annotations

import sys
from urllib.parse import urlparse

_BLANK = {"", "about:blank", "about:internet"}


def read_zone(path: str) -> dict:
    if sys.platform != "win32":
        return {}
    try:
        with open(path + ":Zone.Identifier", encoding="utf-8", errors="ignore") as fh:
            raw = fh.read(4096)
    except OSError:
        return {}
    out = {}
    for line in raw.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def domain_of(url: str) -> str:
    if not url or url.lower() in _BLANK:
        return ""
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return ""
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def download_source(path: str) -> tuple[str, str]:
    """(site, referring site) as bare host names, '' when unknown."""
    z = read_zone(path)
    return domain_of(z.get("HostUrl", "")), domain_of(z.get("ReferrerUrl", ""))
