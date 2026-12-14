"""Cleanup finder: temp files, old installers, already-unzipped archives, empty folders,
exact duplicates, near duplicates (versions of one file) and large old files.

Finds and explains only. Moving goes to a Cleanup bin folder via mover (undoable);
nothing is ever deleted by this program."""
from __future__ import annotations

import os
import re
import sqlite3
import tempfile
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable

from . import dupes
from .settings import SKIP_DIRS

DAY = 86400
TEMP_EXT = {".tmp", ".temp", ".bak", ".old", ".chk", ".dmp", ".crdownload", ".part", ".partial", ".download"}
INSTALLER_EXT = {".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle", ".iso"}
ARCHIVE_EXT = {".zip", ".rar", ".7z"}
NEVER_TOUCH = {"desktop.ini", "ntuser.dat", "pagefile.sys", "hiberfil.sys", "swapfile.sys"}
BIN_NAME = "PF Cleanup Bin"

CATEGORIES = {
    "temp": "Temporary and leftover files",
    "installer": "Old installers",
    "unzipped": "Archives already unzipped",
    "duplicate": "Exact duplicates (extra copies)",
    "version": "Older versions of the same file",
    "large": "Large files not touched for 6 months",
    "empty": "Empty folders",
}

_VER = re.compile(r"(\s*[\(\[]\d{1,2}[\)\]]|\s*-\s*copy(\s*\(\d+\))?|\s*copy(\s+of)?|[\s_-]+v\d+(\.\d+)*|[\s_-]+(final|draft|revised|latest|new|old|updated|edited)\b|[\s_-]+\d{1,2})+$", re.I)


@dataclass
class Finding:
    path: str
    category: str
    size: int
    mtime: float
    why: str
    keep: str = ""          # for duplicates/versions: the copy that stays
    group: str = ""
    selected: bool = True   # pre-ticked in the review window
    is_dir: bool = False

    def as_dict(self) -> dict:
        d = self.__dict__.copy()
        d["name"] = os.path.basename(self.path) or self.path
        d["age_days"] = int((time.time() - self.mtime) / DAY) if self.mtime else 0
        return d


@dataclass
class Options:
    folders: list[str] = field(default_factory=list)
    include_system_temp: bool = True
    installer_days: int = 30
    temp_days: int = 2
    large_mb: int = 200
    large_days: int = 180


def default_folders() -> list[str]:
    home = os.path.expanduser("~")
    return [p for p in (os.path.join(home, "Downloads"), os.path.join(home, "Desktop"),
                        os.path.join(home, "Documents")) if os.path.isdir(p)]


def version_key(name: str) -> str:
    stem, ext = os.path.splitext(name)
    base = _VER.sub("", stem).strip(" _-.").lower()
    return (base + ext.lower()) if len(base) >= 3 else ""


def _walk(root: str, progress, counter):
    """Yields (dirpath, files[(path, stat)], had_children)."""
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        files, subdirs = [], []
        for e in entries:
            try:
                if e.is_symlink():
                    continue
                if e.is_dir():
                    if e.name.lower() in SKIP_DIRS or e.name.startswith(".") or e.name == BIN_NAME:
                        continue
                    subdirs.append(e.path)
                elif e.is_file():
                    files.append((e.path, e.stat()))
            except OSError:
                continue
        counter[0] += len(files)
        if progress and counter[0] % 200 < len(files):
            progress(d, counter[0])
        stack.extend(subdirs)
        yield d, files, entries


def scan(con: sqlite3.Connection, opt: Options, progress: Callable[[str, int], None] | None = None) -> list[Finding]:
    now = time.time()
    found: list[Finding] = []
    seen: set[str] = set()
    all_files: list[tuple[str, os.stat_result]] = []
    empty_dirs: list[str] = []
    counter = [0]
    roots = list(dict.fromkeys(os.path.normpath(f) for f in opt.folders if os.path.isdir(f)))
    temp_root = os.path.normpath(tempfile.gettempdir())
    if opt.include_system_temp and os.path.isdir(temp_root):
        roots.append(temp_root)

    def add(f: Finding):
        if f.path not in seen:
            seen.add(f.path)
            found.append(f)

    for root in roots:
        in_temp = root == temp_root
        for d, files, entries in _walk(root, progress, counter):
            if not entries and d != root:
                try:
                    empty_dirs.append((d, os.path.getmtime(d)))
                except OSError:
                    pass
            names = {os.path.basename(p).lower() for p, _ in files} | {
                e.name.lower() for e in entries if e.is_dir()}
            for p, st in files:
                name = os.path.basename(p)
                low = name.lower()
                ext = os.path.splitext(low)[1]
                age = now - st.st_mtime
                if low in NEVER_TOUCH:
                    continue
                if in_temp:
                    if age > opt.temp_days * DAY:
                        add(Finding(p, "temp", st.st_size, st.st_mtime, f"in the Windows temp folder, {int(age / DAY)} days old"))
                    continue
                all_files.append((p, st))
                if low.startswith("~$") or ext in TEMP_EXT or low == "thumbs.db":
                    if age > opt.temp_days * DAY:
                        why = "Office lock file left behind" if low.startswith("~$") else (
                            "unfinished download" if ext in (".crdownload", ".part", ".partial", ".download") else "temporary or backup file")
                        add(Finding(p, "temp", st.st_size, st.st_mtime, why))
                    continue
                if ext in INSTALLER_EXT and age > opt.installer_days * DAY:
                    add(Finding(p, "installer", st.st_size, st.st_mtime,
                                f"setup file, {int(age / DAY)} days old; usually not needed once installed"))
                    continue
                if ext in ARCHIVE_EXT:
                    stem = os.path.splitext(low)[0]
                    if stem in names and stem != low:
                        add(Finding(p, "unzipped", st.st_size, st.st_mtime, f"folder \"{os.path.splitext(name)[0]}\" with its contents is right next to it"))
                        continue
                if st.st_size >= opt.large_mb * 1024 * 1024 and now - max(st.st_mtime, getattr(st, "st_atime", 0)) > opt.large_days * DAY:
                    add(Finding(p, "large", st.st_size, st.st_mtime, f"{st.st_size // (1024 * 1024)} MB, not changed or opened for {int(age / DAY)} days",
                                selected=False))
    # empty folders (only ones that stayed empty for a day)
    for d, mt in empty_dirs:
        if now - mt > DAY:
            add(Finding(d, "empty", 0, mt, "empty folder", is_dir=True))
    # exact duplicates: same size, then same SHA-256
    by_size: dict[int, list] = defaultdict(list)
    for p, st in all_files:
        if st.st_size > 0 and p not in seen:
            by_size[st.st_size].append((p, st))
    for size, group in by_size.items():
        if len(group) < 2:
            continue
        by_sha: dict[str, list] = defaultdict(list)
        for p, st in group:
            sha = dupes._sha(con, p)
            if sha:
                by_sha[sha].append((p, st))
        for sha, same in by_sha.items():
            if len(same) < 2:
                continue
            keep = _pick_keeper(same)
            for p, st in same:
                if p != keep:
                    add(Finding(p, "duplicate", st.st_size, st.st_mtime, "identical content to the copy that stays",
                                keep=keep, group=sha[:12]))
    con.commit()
    # near duplicates: same name apart from (1), copy, v2, final... in the same folder; newest stays
    by_key: dict[tuple, list] = defaultdict(list)
    for p, st in all_files:
        if p in seen:
            continue
        k = version_key(os.path.basename(p))
        if k:
            by_key[(os.path.dirname(p), k)].append((p, st))
    for (folder, k), group in by_key.items():
        if len(group) < 2:
            continue
        newest = max(group, key=lambda x: x[1].st_mtime)[0]
        for p, st in group:
            if p != newest:
                add(Finding(p, "version", st.st_size, st.st_mtime, "an older version; the newest one stays",
                            keep=newest, group=k, selected=False))
    return found


def _pick_keeper(same: list) -> str:
    """Keep the copy outside Downloads/Desktop if any, then the oldest, then the shortest name."""
    def rank(item):
        p, st = item
        low = p.lower()
        in_dump = any(s in low for s in (os.sep + "downloads" + os.sep, os.sep + "desktop" + os.sep))
        return (in_dump, st.st_mtime, len(os.path.basename(p)))
    return min(same, key=rank)[0]


def bin_dir(path: str) -> str:
    """Cleanup bin on the same drive as the file (fast move, no copying across drives)."""
    drive = os.path.splitdrive(os.path.abspath(path))[0]
    home = os.path.expanduser("~")
    if not drive or drive.lower() == os.path.splitdrive(home)[0].lower():
        base = os.path.join(home, BIN_NAME)
    else:
        base = os.path.join(drive + os.sep, BIN_NAME)
    return os.path.join(base, time.strftime("%Y-%m-%d"))


def summary(found: list[Finding]) -> list[dict]:
    out = []
    for key, label in CATEGORIES.items():
        items = [f for f in found if f.category == key]
        out.append({"key": key, "label": label, "count": len(items), "bytes": sum(f.size for f in items)})
    return out
