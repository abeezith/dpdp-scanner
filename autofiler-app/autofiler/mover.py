"""Safe moves with a full history. Never deletes, never overwrites."""
from __future__ import annotations

import csv
import os
import shutil
import sqlite3
import sys
import time
import uuid

from . import settings as st
from .index import PARTIAL_EXT
from .textutil import stem_key
from .source import download_source


class MoveError(Exception):
    pass


def free_name(folder: str, name: str) -> str:
    base, ext = os.path.splitext(name)
    cand, i = os.path.join(folder, name), 2
    while os.path.exists(cand):
        cand = os.path.join(folder, f"{base} ({i}){ext}")
        i += 1
    return cand


def check_movable(path: str, allow_dir: bool = False, allow_partial: bool = False) -> None:
    if allow_dir and os.path.isdir(path):
        return
    if not os.path.isfile(path):
        raise MoveError("file is gone")
    if not allow_partial and os.path.splitext(path)[1].lower() in PARTIAL_EXT:
        raise MoveError("still downloading")
    if sys.platform == "win32":
        try:
            with open(path, "r+b"):
                pass
        except PermissionError as exc:
            raise MoveError("open in another app; close it and try again") from exc
        except OSError:
            pass


def _log_csv(row: list) -> None:
    p = os.path.join(st.home(), "moves.csv")
    new = not os.path.exists(p)
    with open(p, "a", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["when", "action", "from", "to", "batch"])
        w.writerow(row)


def move(con: sqlite3.Connection, src: str, folder: str, batch: str | None = None, rank: int = 0,
         make_folder: bool = False, allow_dir: bool = False, allow_partial: bool = False) -> dict:
    check_movable(src, allow_dir, allow_partial)
    if make_folder:
        os.makedirs(folder, exist_ok=True)
    if not os.path.isdir(folder):
        raise MoveError("target folder not found")
    site, _ = download_source(src) if os.path.isfile(src) else ("", "")
    dst = free_name(folder, os.path.basename(src))
    shutil.move(src, dst)
    batch = batch or uuid.uuid4().hex[:10]
    cur = con.execute("INSERT INTO moves(batch, ts, src, dst, folder, stem, site, chosen_rank) VALUES(?,?,?,?,?,?,?,?)",
                      (batch, time.time(), src, dst, folder, stem_key(os.path.basename(src)), site, rank))
    con.commit()
    _log_csv([time.strftime("%Y-%m-%d %H:%M:%S"), "move", src, dst, batch])
    return {"id": cur.lastrowid, "batch": batch, "src": src, "dst": dst}


def undo(con: sqlite3.Connection, move_id: int | None = None, batch: str | None = None) -> list[dict]:
    if move_id is not None:
        rows = con.execute("SELECT id, src, dst, batch FROM moves WHERE id=? AND undone=0", (move_id,)).fetchall()
    elif batch:
        rows = con.execute("SELECT id, src, dst, batch FROM moves WHERE batch=? AND undone=0", (batch,)).fetchall()
    else:
        last = con.execute("SELECT batch FROM moves WHERE undone=0 ORDER BY id DESC LIMIT 1").fetchone()
        if not last:
            return []
        rows = con.execute("SELECT id, src, dst, batch FROM moves WHERE batch=? AND undone=0", (last[0],)).fetchall()
    done = []
    for mid, src, dst, b in rows:
        if not os.path.exists(dst):
            done.append({"id": mid, "ok": False, "why": "file no longer at " + dst})
            continue
        os.makedirs(os.path.dirname(src), exist_ok=True)
        back = src if not os.path.exists(src) else free_name(os.path.dirname(src), os.path.basename(src))
        shutil.move(dst, back)
        con.execute("UPDATE moves SET undone=1 WHERE id=?", (mid,))
        _log_csv([time.strftime("%Y-%m-%d %H:%M:%S"), "undo", dst, back, b])
        done.append({"id": mid, "ok": True, "to": back})
    con.commit()
    return done


def history(con: sqlite3.Connection, limit: int = 200) -> list[dict]:
    rows = con.execute("SELECT id, batch, ts, src, dst, chosen_rank, undone FROM moves ORDER BY id DESC LIMIT ?",
                       (limit,)).fetchall()
    return [{"id": r[0], "batch": r[1], "when": time.strftime("%d %b %H:%M", time.localtime(r[2])),
             "name": os.path.basename(r[4]), "src": r[3], "dst": r[4], "rank": r[5], "undone": bool(r[6])}
            for r in rows]
