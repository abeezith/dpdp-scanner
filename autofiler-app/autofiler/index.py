"""SQLite index of project folders: names, download sites and words of every file."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from typing import Callable

from . import settings as st
from .reader import read_text
from .source import download_source
from .textutil import name_tokens, text_terms

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(
  path TEXT PRIMARY KEY, folder TEXT, name TEXT, ext TEXT, size INTEGER, mtime REAL,
  site TEXT, ref TEXT, name_toks TEXT, terms TEXT);
CREATE INDEX IF NOT EXISTS files_folder ON files(folder);
CREATE TABLE IF NOT EXISTS folders(
  path TEXT PRIMARY KEY, root TEXT, rel TEXT, depth INTEGER, mtime REAL);
CREATE TABLE IF NOT EXISTS moves(
  id INTEGER PRIMARY KEY AUTOINCREMENT, batch TEXT, ts REAL, src TEXT, dst TEXT, folder TEXT,
  stem TEXT, site TEXT, chosen_rank INTEGER, undone INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS hashes(path TEXT PRIMARY KEY, size INTEGER, mtime REAL, sha TEXT);
CREATE INDEX IF NOT EXISTS files_size ON files(size);
"""

SKIP_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
PARTIAL_EXT = {".crdownload", ".part", ".partial", ".download", ".tmp", ".opdownload"}


def connect(db_path: str | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(db_path or os.path.join(st.home(), "index.db"), check_same_thread=False)
    con.executescript(SCHEMA)
    return con


def skip_file(name: str) -> bool:
    low = name.lower()
    return (low in SKIP_FILES or low.startswith("~$") or low.startswith(".")
            or os.path.splitext(low)[1] in PARTIAL_EXT)


def _excluded(path_n: str, excl: list[str]) -> bool:
    return any(path_n == e or path_n.startswith(e + os.sep) for e in excl)


def build(con: sqlite3.Connection, cfg: dict, progress: Callable[[str, int], None] | None = None,
          read_contents: bool = True) -> dict:
    """Walk the project roots and refresh the index. Returns counts."""
    t0 = time.time()
    excl = [st.norm(p) for p in cfg.get("exclude", [])] + [st.norm(p) for p in cfg.get("inboxes", [])]
    max_depth = int(cfg.get("max_depth", 3))
    max_bytes = int(cfg.get("max_text_mb", 25)) * 1024 * 1024
    known = {row[0]: (row[1], row[2]) for row in con.execute("SELECT path, size, mtime FROM files")}
    seen_files: set[str] = set()
    folders: dict[str, tuple] = {}
    n_new = n_read = 0
    for root in cfg.get("roots", []):
        if not os.path.isdir(root):
            continue
        root_n = st.norm(root)
        for dirpath, dirnames, filenames in os.walk(root):
            dir_n = st.norm(dirpath)
            rel = os.path.relpath(dirpath, root)
            depth = 0 if rel == "." else rel.count(os.sep) + 1
            dirnames[:] = [d for d in dirnames if d.lower() not in st.SKIP_DIRS and not d.startswith(".")
                           and not _excluded(st.norm(os.path.join(dirpath, d)), excl)]
            if _excluded(dir_n, excl):
                dirnames[:] = []
                continue
            if 1 <= depth <= max_depth:
                try:
                    folders[dirpath] = (root, rel, depth, os.path.getmtime(dirpath))
                except OSError:
                    pass
            # files deeper than max_depth count for their ancestor at max_depth
            if depth == 0:
                owner = None
            elif depth <= max_depth:
                owner = dirpath
            else:
                owner = os.path.join(root, *rel.split(os.sep)[:max_depth])
            if owner is None:
                continue
            for fn in filenames:
                if skip_file(fn):
                    continue
                fp = os.path.join(dirpath, fn)
                try:
                    stt = os.stat(fp)
                except OSError:
                    continue
                seen_files.add(fp)
                old = known.get(fp)
                if old and old[0] == stt.st_size and abs(old[1] - stt.st_mtime) < 1:
                    con.execute("UPDATE files SET folder=? WHERE path=?", (owner, fp))
                    continue
                n_new += 1
                site, ref = download_source(fp)
                terms = {}
                if read_contents:
                    txt = read_text(fp, max_bytes)
                    if txt:
                        n_read += 1
                        terms = text_terms(txt)
                con.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (fp, owner, fn, os.path.splitext(fn)[1].lower(), stt.st_size, stt.st_mtime,
                             site, ref, json.dumps(name_tokens(fn), ensure_ascii=False),
                             json.dumps(terms, ensure_ascii=False)))
                if progress and n_new % 25 == 0:
                    progress(fp, n_new)
                if n_new % 500 == 0:
                    con.commit()
    gone = [p for p in known if p not in seen_files]
    con.executemany("DELETE FROM files WHERE path=?", [(p,) for p in gone])
    con.execute("DELETE FROM folders")
    con.executemany("INSERT INTO folders VALUES(?,?,?,?,?)",
                    [(p, *v) for p, v in folders.items()])
    con.execute("INSERT OR REPLACE INTO meta VALUES('indexed_at', ?)", (str(time.time()),))
    con.commit()
    return {"folders": len(folders), "files": len(seen_files), "changed": n_new, "read": n_read,
            "removed": len(gone), "seconds": round(time.time() - t0, 1)}


def inbox_files(cfg: dict) -> list[str]:
    out = []
    for box in cfg.get("inboxes", []):
        try:
            entries = list(os.scandir(box))
        except OSError:
            continue
        for e in entries:
            if e.is_file() and not skip_file(e.name) and not e.name.lower().endswith((".lnk", ".url")):
                out.append(e.path)
    out.sort(key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0, reverse=True)
    return out
