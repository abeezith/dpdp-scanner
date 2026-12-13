"""Walk folders, run extractors + detectors, aggregate findings per file."""
from __future__ import annotations

import os
import string
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from . import databases
from .detectors import CATEGORIES, HIGH, LOW, MEDIUM, SUPPORTED_SCRIPTS, detect, script_counts
from . import media
from .extractors import ColumnHit, Options, Segment, SkipFile, file_type
from .media import DirectHit

MAX_DETAIL_PER_TYPE = 300

SKIP_DIRS = {
    "windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
    "system volume information", "$windows.~bt", "$windows.~ws", "recovery", "perflogs",
    "msocache", "intel", "amd", "nvidia", "drivers",
    "node_modules", ".git", ".svn", "__pycache__", "site-packages", ".venv", "venv",
    ".gradle", ".m2", ".nuget", ".cache", ".npm", ".cargo", ".rustup", "anaconda3", "miniconda3",
}
SKIP_APPDATA = {"appdata"}


@dataclass
class FindingRow:
    pii_type: str
    category: str
    confidence: str
    location: str
    masked: str
    count: int = 1
    group: str | None = None


@dataclass
class FileResult:
    path: str
    name: str
    ftype: str
    size: int
    modified: str
    findings: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    languages: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    status: str = "scanned"  # scanned | skipped | error | flagged

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def risk(self) -> str:
        if not self.counts:
            return "none"
        cats = {CATEGORIES.get(t, "") for t in self.counts}
        strong = any(f.confidence == HIGH for f in self.findings)
        if self.total >= 50 or (strong and cats & {"Government ID", "Health", "Financial", "Children",
                                                     "Photo / biometric"}):
            return "high"
        if strong or self.total >= 10:
            return "medium"
        return "low"


@dataclass
class ScanConfig:
    roots: list
    ocr: bool = True
    include_appdata: bool = False
    max_file_mb: int = 100
    max_rows: int = 200_000
    max_ocr_pages: int = 30
    report_empty: bool = False
    quick: bool = False  # stop reading a file at its first confident PII finding


# --------------------------------------------------------------------------
# Masking: never store raw values
# --------------------------------------------------------------------------

def mask(pii_type: str, value: str) -> str:
    v = " ".join(str(value).split())
    if not v:
        return ""
    if pii_type in ("Email", "UPI ID", "ABHA address"):
        user, _, dom = v.partition("@")
        return f"{user[:1]}***@{dom}"
    digits_only = "".join(ch for ch in v if ch.isdigit())
    if pii_type in ("Name",):
        return " ".join(w[:1] + "***" for w in v.split()[:4])
    if pii_type in ("Address",):
        return v[:4] + "***"
    if pii_type in ("Health data", "Gender", "Religion", "Caste", "Marital status", "Age", "Child (under 18)"):
        return "***"
    if pii_type == "Date of birth":
        return "**/**/" + (digits_only[-4:] if len(digits_only) >= 4 else "****")
    if len(digits_only) >= 6 and len(digits_only) >= len(v) * 0.6:
        return "X" * (len(digits_only) - 4) + digits_only[-4:]
    if len(v) > 4:
        return "X" * (len(v) - 4) + v[-4:]
    return "***"


# --------------------------------------------------------------------------
# File discovery
# --------------------------------------------------------------------------

def default_roots() -> list[str]:
    home = os.path.expanduser("~")
    return [home]


def all_drives() -> list[str]:
    if sys.platform != "win32":
        return ["/"]
    import ctypes
    mask_ = ctypes.windll.kernel32.GetLogicalDrives()
    drives = []
    for i, letter in enumerate(string.ascii_uppercase):
        if mask_ & (1 << i):
            root = f"{letter}:\\"
            # 3 = fixed disk; 2 = removable (USB). Skip network (4) and CD (5).
            if ctypes.windll.kernel32.GetDriveTypeW(root) in (2, 3):
                drives.append(root)
    return drives


def walk(roots, include_appdata=False, stop: threading.Event | None = None):
    skip = SKIP_DIRS | (set() if include_appdata else SKIP_APPDATA)
    seen = set()
    stack = [os.path.abspath(r) for r in roots]
    while stack:
        if stop is not None and stop.is_set():
            return
        d = stack.pop()
        try:
            real = os.path.realpath(d)
        except OSError:
            continue
        if real in seen:
            continue
        seen.add(real)
        if os.path.isfile(d):
            yield d
            continue
        try:
            with os.scandir(d) as it:
                entries = list(it)
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_symlink():
                    continue
                if e.is_dir(follow_symlinks=False):
                    n = e.name.lower()
                    if n in skip or n.startswith("$"):
                        continue
                    if os.path.exists(os.path.join(e.path, "PG_VERSION")):
                        yield os.path.join(e.path, "PG_VERSION")
                        continue
                    stack.append(e.path)
                elif e.is_file(follow_symlinks=False):
                    yield e.path
            except OSError:
                continue


# --------------------------------------------------------------------------
# Per-file scan
# --------------------------------------------------------------------------

ID_TYPES = {"Aadhaar", "Aadhaar VID", "PAN", "Voter ID", "Passport", "Driving licence", "Ration card",
            "ABHA number", "Health ID", "Mobile", "Bank account", "Card number", "UAN / PF", "ESIC",
            "Employee ID", "IMEI", "Device ID", "User ID"}


QUICK_NOTE = "quick scan: stopped at the first PII found, so counts and locations are incomplete"


def analyse_segments(res: FileResult, items, quick: bool = False) -> None:
    """Run detectors over extractor output and fill *res*.

    With *quick*, reading stops at the first medium/high-confidence finding:
    the file is known to hold PII, and the rest of it (often images or OCR,
    which come last) is never read."""
    try:
        _analyse(res, items, quick)
    finally:
        close = getattr(items, "close", None)
        if close:
            close()


def _analyse(res: FileResult, items, quick: bool) -> None:
    grouped: dict = {}     # (type, group) -> FindingRow
    detail_n: dict = {}
    col_hits: list[ColumnHit] = []
    scripts: dict = {}
    for item in items:
        if isinstance(item, SkipFile):
            res.notes.append(str(item))
            continue
        if isinstance(item, ColumnHit):
            col_hits.append(item)
            continue
        if isinstance(item, DirectHit):
            res.counts[item.pii_type] = res.counts.get(item.pii_type, 0) + item.count
            res.findings.append(FindingRow(item.pii_type, CATEGORIES.get(item.pii_type, "Other"),
                                           item.confidence, item.location, item.note, item.count))
            if quick and item.confidence != LOW:
                break
            continue
        seg: Segment = item
        for k, v in script_counts(seg.text).items():
            scripts[k] = scripts.get(k, 0) + v
        enough = False
        for m in detect(seg.text):
            if quick and m.confidence != LOW:
                enough = True
            loc, grp = seg.locate(m.start)
            res.counts[m.pii_type] = res.counts.get(m.pii_type, 0) + 1
            if grp is not None:
                key = (m.pii_type, grp)
                fr = grouped.get(key)
                if fr is None:
                    fr = FindingRow(m.pii_type, m.category, m.confidence, loc, mask(m.pii_type, m.value), 1, grp)
                    fr._first = loc  # type: ignore[attr-defined]
                    grouped[key] = fr
                    res.findings.append(fr)
                else:
                    fr.count += 1
                    if m.confidence == HIGH:
                        fr.confidence = HIGH
                    fr.location = f"{fr._first} … {loc} ({fr.count} cells)"  # type: ignore[attr-defined]
                continue
            n = detail_n.get(m.pii_type, 0)
            detail_n[m.pii_type] = n + 1
            if n < MAX_DETAIL_PER_TYPE:
                res.findings.append(FindingRow(m.pii_type, m.category, m.confidence, loc,
                                               mask(m.pii_type, m.value)))
            elif n == MAX_DETAIL_PER_TYPE:
                res.notes.append(f"more than {MAX_DETAIL_PER_TYPE} {m.pii_type} findings; "
                                 "only the first are listed (counts are complete)")
        if enough:
            break
    # A column labelled as one ID type wins over value guesses of another ID type
    # (e.g. a 12-digit account number that happens to pass the Aadhaar checksum).
    for ch in col_hits:
        if ch.pii_type not in ID_TYPES:
            continue
        for (t, g), fr in list(grouped.items()):
            if g != ch.group or t == ch.pii_type or t not in ID_TYPES:
                continue
            res.counts[t] -= fr.count
            if not res.counts[t]:
                del res.counts[t]
            res.findings.remove(fr)
            del grouped[(t, g)]
            res.counts[ch.pii_type] = res.counts.get(ch.pii_type, 0) + fr.count
            tgt = grouped.get((ch.pii_type, g))
            if tgt is not None:
                tgt.count += fr.count
            else:
                fr.pii_type, fr.category = ch.pii_type, CATEGORIES.get(ch.pii_type, "Other")
                fr.masked = f"column '{ch.header}'"
                grouped[(ch.pii_type, g)] = fr
                res.findings.append(fr)
    # Columns whose header names PII but values weren't detected by rules
    for ch in col_hits:
        fr = grouped.get((ch.pii_type, ch.group))
        if fr is not None:
            fr.confidence = HIGH  # header agrees with values
            if ch.count > fr.count:  # the column holds more such values than the text rules saw
                res.counts[ch.pii_type] += ch.count - fr.count
                fr.count = ch.count
                fr.location = f"{ch.location} ({ch.count} cells)"
            continue
        res.counts[ch.pii_type] = res.counts.get(ch.pii_type, 0) + ch.count
        res.findings.append(FindingRow(ch.pii_type, CATEGORIES.get(ch.pii_type, "Other"), MEDIUM,
                                       f"{ch.location} ({ch.count} cells)",
                                       f"column '{ch.header}'", ch.count, ch.group))
    if quick and res.counts:
        res.notes.append(QUICK_NOTE)
    res.languages = {k: v for k, v in scripts.items() if v >= 20}
    for lang, n in res.languages.items():
        if lang == "English/Latin" or lang in SUPPORTED_SCRIPTS:
            continue
        res.counts["Other language"] = res.counts.get("Other language", 0) + 1
        res.findings.append(FindingRow("Other language", "Language", "low", "whole file",
                                       f"{lang} text ({n} characters) not checked for PII"))


def scan_file(path: str, cfg: ScanConfig) -> FileResult | None:
    ftype, fn = file_type(path)
    bio = media.biometric_file(path)
    if bio and not ftype:
        try:
            st = os.stat(path)
        except OSError:
            return None
        res = FileResult(path, os.path.basename(path), "Biometric data file", st.st_size,
                         datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"), status="flagged")
        res.counts["Biometric"] = 1
        res.findings.append(FindingRow("Biometric", CATEGORIES["Biometric"], "medium", "whole file", bio))
        return res
    if not ftype:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    res = FileResult(path, os.path.basename(path), ftype, st.st_size,
                     datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"))
    if fn is None:
        res.status = "flagged"
        res.notes.append(ftype)
        return res
    if os.path.basename(path).startswith("~$"):
        return None
    if st.st_size > cfg.max_file_mb * 1024 * 1024:
        res.status = "skipped"
        res.notes.append(f"larger than {cfg.max_file_mb} MB")
        return res
    if st.st_size == 0:
        return None
    opt = Options(ocr=cfg.ocr, max_rows=cfg.max_rows, max_ocr_pages=cfg.max_ocr_pages)
    if bio:
        res.counts["Biometric"] = 1
        res.findings.append(FindingRow("Biometric", CATEGORIES["Biometric"], "low", "file name", bio))
    try:
        analyse_segments(res, fn(path, opt), cfg.quick)
    except SkipFile as e:
        res.status = "skipped"
        res.notes.append(str(e))
    except (MemoryError, RecursionError):
        res.status = "error"
        res.notes.append("file too complex to read")
    except Exception as e:  # never let one bad file stop the scan
        res.status = "error"
        res.notes.append(f"could not read ({type(e).__name__}: {str(e)[:120]})")
    return res


def scan_database(item: databases.DBItem, cfg: ScanConfig) -> FileResult:
    try:
        st = os.stat(item.path)
        mod = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        mod = ""
    res = FileResult(item.path, os.path.basename(item.path), f"Database ({item.kind})", item.size, mod)
    try:
        analyse_segments(res, databases.scan_db(item, cfg.max_rows), cfg.quick)
        item.scanned = True
    except SkipFile as e:
        res.status = "skipped"
        res.notes.append(str(e))
    except Exception as e:
        res.status = "error"
        res.notes.append(f"could not read ({type(e).__name__}: {str(e)[:120]})")
    return res


# --------------------------------------------------------------------------
# Whole scan
# --------------------------------------------------------------------------

@dataclass
class ScanState:
    started: str = ""
    finished: str = ""
    files_seen: int = 0
    files_total: int = 0
    files_scanned: int = 0
    current: str = ""
    results: list = field(default_factory=list)
    dbs: list = field(default_factory=list)
    stopped: bool = False
    elapsed: float = 0.0
    list_seconds: float = 0.0
    slowest: list = field(default_factory=list)   # [(seconds, path, file type)], top 10
    time_by_type: dict = field(default_factory=dict)  # file type -> [files, seconds]


class Scanner:
    def __init__(self, cfg: ScanConfig, on_progress=None):
        self.cfg = cfg
        self.on_progress = on_progress or (lambda s: None)
        self.stop = threading.Event()
        self.state = ScanState()

    def discover(self) -> list[str]:
        """Phase 1: list files and flag databases."""
        files = []
        for p in walk(self.cfg.roots, self.cfg.include_appdata, self.stop):
            db = databases.classify(p)
            if db is not None:
                self.state.dbs.append(db)
                continue
            if file_type(p)[0] or media.biometric_file(p):
                files.append(p)
            self.state.files_seen += 1
            if self.state.files_seen % 500 == 0:
                self.state.current = os.path.dirname(p)
                self.on_progress(self.state)
        self.state.dbs.extend(databases.running_db_servers())
        return files

    def run(self) -> ScanState:
        t0 = time.time()
        self.state.started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        files = self.discover()
        self.state.list_seconds = time.time() - t0
        self.state.files_total = len(files)
        self.on_progress(self.state)
        for p in files:
            if self.stop.is_set():
                self.state.stopped = True
                break
            self.state.current = p
            t1 = time.perf_counter()
            r = scan_file(p, self.cfg)
            self._timed(p, r, time.perf_counter() - t1)
            self.state.files_scanned += 1
            if r is not None and (r.counts or r.status != "scanned" or self.cfg.report_empty):
                self.state.results.append(r)
            self.on_progress(self.state)
        self.state.elapsed = time.time() - t0
        self.state.finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return self.state

    def _timed(self, path: str, r, secs: float) -> None:
        ft = r.ftype if r is not None else "other"
        tb = self.state.time_by_type.setdefault(ft, [0, 0.0])
        tb[0] += 1
        tb[1] += secs
        sl = self.state.slowest
        if len(sl) < 10 or secs > sl[-1][0]:
            sl.append((secs, path, ft))
            sl.sort(reverse=True)
            del sl[10:]

    def scan_selected_dbs(self) -> ScanState:
        for db in self.state.dbs:
            if self.stop.is_set():
                break
            if db.selected and db.scannable and not db.scanned:
                self.state.current = db.path
                self.on_progress(self.state)
                r = scan_database(db, self.cfg)
                self.state.results = [x for x in self.state.results if x.path != db.path]
                self.state.results.append(r)
        self.state.finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.on_progress(self.state)
        return self.state
