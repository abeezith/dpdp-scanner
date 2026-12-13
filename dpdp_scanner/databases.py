"""Find local databases (flag first), then scan the ones the person ticks."""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from dataclasses import dataclass

from .extractors import ColumnHit, Segment, SkipFile, table_segments

DB_EXT = {
    "sqlite": "SQLite", "sqlite3": "SQLite", "db3": "SQLite", "s3db": "SQLite", "sl3": "SQLite",
    "db": "Database file (.db)",
    "mdb": "MS Access", "accdb": "MS Access",
    "dbf": "dBase / FoxPro",
    "mdf": "SQL Server data file", "ndf": "SQL Server data file", "ldf": "SQL Server log file",
    "ibd": "MySQL (InnoDB) table", "frm": "MySQL table definition", "myd": "MySQL (MyISAM) table",
    "fdb": "Firebird", "gdb": "Firebird/InterBase",
    "bak": "Database backup (.bak)",
    "dump": "Database dump",
    "kdbx": "KeePass password database",
    "realm": "Realm database",
}
SCANNABLE = {"SQLite", "MS Access", "dBase / FoxPro"}
DB_PROCESSES = {
    "sqlservr.exe": "SQL Server", "mysqld.exe": "MySQL / MariaDB", "postgres.exe": "PostgreSQL",
    "mongod.exe": "MongoDB", "oracle.exe": "Oracle", "tnslsnr.exe": "Oracle listener",
    "redis-server.exe": "Redis", "msaccess.exe": "MS Access (open)",
}


@dataclass
class DBItem:
    path: str
    kind: str
    size: int
    scannable: bool
    note: str = ""
    selected: bool = False
    scanned: bool = False


def is_sqlite(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def classify(path: str) -> DBItem | None:
    """Return a DBItem if *path* looks like a database file."""
    name = os.path.basename(path).lower()
    ext = os.path.splitext(name)[1].lstrip(".")
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    if name == "pg_version":
        return DBItem(os.path.dirname(path), "PostgreSQL data folder", size, False,
                      "server database; scan needs the DB running and credentials")
    if ext not in DB_EXT:
        # SQLite files often have odd extensions; check the magic header for small set
        if ext in ("", "dat", "data", "store") and size >= 512 and is_sqlite(path):
            return DBItem(path, "SQLite", size, True)
        return None
    kind = DB_EXT[ext]
    if kind == "Database file (.db)" or ext in ("sqlite", "sqlite3", "db3", "s3db", "sl3"):
        if size == 0:
            return None
        if is_sqlite(path):
            kind = "SQLite"
        elif ext == "db":
            if name == "thumbs.db":
                return None
            return DBItem(path, "Database file (.db, unknown format)", size, False, "unknown format")
    if ext == "bak" and size < 1024 * 1024:
        return None  # editor backups etc.
    scannable = kind in SCANNABLE
    note = ""
    if kind.startswith(("SQL Server", "MySQL", "Firebird")):
        note = "server database file; flagged only"
    if kind == "KeePass password database":
        note = "encrypted password store; flagged only"
    return DBItem(path, kind, size, scannable, note, selected=scannable)


def running_db_servers() -> list[DBItem]:
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=20, creationflags=0x08000000).stdout
    except Exception:
        return []
    found = {}
    for line in out.splitlines():
        exe = line.split(",")[0].strip('"').lower()
        if exe in DB_PROCESSES:
            found[exe] = DB_PROCESSES[exe]
    return [DBItem(f"(running process) {exe}", f"{kind} server", 0, False,
                   "database server running on this laptop; needs credentials to scan")
            for exe, kind in found.items()]


# --------------------------------------------------------------------------
# Scanning
# --------------------------------------------------------------------------

def scan_db(item: DBItem, max_rows: int):
    if item.kind == "SQLite":
        yield from _scan_sqlite(item.path, max_rows)
    elif item.kind == "dBase / FoxPro":
        yield from _scan_dbf(item.path, max_rows)
    elif item.kind == "MS Access":
        yield from _scan_access(item.path, max_rows)
    else:
        raise SkipFile("flagged only")


def _rows_with_header(cols, rows):
    yield list(cols)
    yield from rows


def _table(tname, cols, rows, max_rows):
    return table_segments(
        tname, _rows_with_header(cols, rows),
        lambda r, c: f"{tname}.{cols[c] if c < len(cols) else c} row {r}",
        lambda c: f"{tname}.{cols[c] if c < len(cols) else c}", max_rows + 1,
        col_label=lambda c, a, b: f"{tname}.{cols[c]} rows {a}-{b}", force_header=True)


def _scan_sqlite(path, max_rows):
    uri = "file:" + path.replace("\\", "/") + "?mode=ro&immutable=1"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=5)
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    except sqlite3.Error as e:
        raise SkipFile(f"cannot open SQLite ({e})")
    try:
        for t in tables:
            try:
                cur = con.execute(f'SELECT * FROM "{t.replace(chr(34), chr(34) * 2)}" LIMIT {int(max_rows)}')
            except sqlite3.Error:
                continue
            cols = [d[0] for d in cur.description]
            rows = ([v if not isinstance(v, bytes) else "" for v in row] for row in cur)
            yield from _table(t, cols, rows, max_rows)
    finally:
        con.close()


def _scan_dbf(path, max_rows):
    try:
        from dbfread import DBF
        tbl = DBF(path, load=False, char_decode_errors="replace")
        cols = tbl.field_names
    except Exception as e:
        raise SkipFile(f"cannot open DBF ({type(e).__name__})")
    name = os.path.splitext(os.path.basename(path))[0]
    rows = (list(rec.values()) for rec in tbl)
    yield from _table(name, cols, rows, max_rows)


def _scan_access(path, max_rows):
    try:
        import pyodbc
    except ImportError:
        raise SkipFile("Access scan needs pyodbc")
    drivers = [d for d in pyodbc.drivers() if "Access" in d]
    if not drivers:
        raise SkipFile("Microsoft Access driver not installed; flagged only")
    try:
        con = pyodbc.connect(f"DRIVER={{{drivers[0]}}};DBQ={path};ReadOnly=1;", autocommit=True)
    except Exception as e:
        raise SkipFile(f"cannot open Access DB ({type(e).__name__}); may be password-protected")
    try:
        cur = con.cursor()
        tables = [r.table_name for r in cur.tables(tableType="TABLE")]
        for t in tables:
            try:
                c2 = con.cursor().execute(f"SELECT TOP {int(max_rows)} * FROM [{t}]")
            except Exception:
                continue
            cols = [d[0] for d in c2.description]
            rows = ([v if not isinstance(v, (bytes, bytearray)) else "" for v in row] for row in c2)
            yield from _table(t, cols, rows, max_rows)
    finally:
        con.close()
