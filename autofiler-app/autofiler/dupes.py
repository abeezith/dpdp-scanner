"""Find exact duplicates (same bytes, any name). Only files of equal size are hashed,
and hashes are cached, so this stays fast."""
from __future__ import annotations

import hashlib
import os
import sqlite3
from collections import defaultdict


def _sha(con: sqlite3.Connection, path: str) -> str:
    try:
        st = os.stat(path)
    except OSError:
        return ""
    row = con.execute("SELECT size, mtime, sha FROM hashes WHERE path=?", (path,)).fetchone()
    if row and row[0] == st.st_size and abs(row[1] - st.st_mtime) < 1:
        return row[2]
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    sha = h.hexdigest()
    con.execute("INSERT OR REPLACE INTO hashes VALUES(?,?,?,?)", (path, st.st_size, st.st_mtime, sha))
    return sha


def find(con: sqlite3.Connection, inbox_paths: list[str], min_size: int = 1) -> dict[str, list[str]]:
    """For each inbox file, other paths (in project folders or the inbox) with identical content."""
    sizes: dict[int, list[str]] = defaultdict(list)
    for p in inbox_paths:
        try:
            s = os.path.getsize(p)
        except OSError:
            continue
        if s >= min_size:
            sizes[s].append(p)
    out: dict[str, list[str]] = {}
    for size, group in sizes.items():
        others = [r[0] for r in con.execute("SELECT path FROM files WHERE size=?", (size,))]
        cands = group + [o for o in others if o not in group]
        if len(cands) < 2:
            continue
        by_sha: dict[str, list[str]] = defaultdict(list)
        for p in cands:
            sha = _sha(con, p)
            if sha:
                by_sha[sha].append(p)
        for same in by_sha.values():
            if len(same) > 1:
                for p in same:
                    if p in group:
                        out[p] = [q for q in same if q != p]
    con.commit()
    return out


def keeper(paths: list[str]) -> str:
    """Of identical inbox copies, keep the one with the shortest name (no ' (1)')."""
    return sorted(paths, key=lambda p: (len(os.path.basename(p)), p))[0]
