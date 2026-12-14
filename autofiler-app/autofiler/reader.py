"""Pull a few thousand characters of text from common office files.
Light on purpose: speed on an i3 matters more than reading every page."""
from __future__ import annotations

import html
import os
import re
import zipfile

MAX_CHARS = 6000
_TAG = re.compile(r"<[^>]+>")
_XML_TEXT = re.compile(r"<(?:a:t|w:t|t)(?:\s[^>]*)?>([^<]*)</(?:a:t|w:t|t)>")

TEXT_EXT = {".txt", ".csv", ".tsv", ".md", ".json", ".xml", ".log", ".ini", ".py", ".js", ".sql"}
HTML_EXT = {".html", ".htm"}
ZIP_DOCS = {".docx", ".pptx", ".xlsx", ".xlsm", ".odt", ".ods", ".odp"}


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="ignore")


def _zip_text(path: str, ext: str) -> str:
    parts: list[str] = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if ext == ".docx":
            members = [n for n in names if n.startswith("word/") and n.endswith(".xml")
                       and ("document" in n or "header" in n)]
        elif ext == ".pptx":
            members = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))[:15]
        elif ext in (".xlsx", ".xlsm"):
            members = [n for n in names if n in ("xl/sharedStrings.xml", "xl/workbook.xml")]
            if "xl/sharedStrings.xml" not in names:  # inline strings (e.g. files written by scripts)
                members += [n for n in names if n == "xl/worksheets/sheet1.xml"]
        else:
            members = [n for n in names if n == "content.xml"]
        for m in members:
            raw = z.read(m)[:2_000_000].decode("utf-8", errors="ignore")
            if m == "xl/workbook.xml":
                parts.extend(re.findall(r'<sheet [^>]*name="([^"]+)"', raw))
                continue
            found = _XML_TEXT.findall(raw) if ext != ".odt" and not m.endswith("content.xml") else []
            parts.append(" ".join(found) if found else _TAG.sub(" ", raw))
            if sum(len(p) for p in parts) > MAX_CHARS:
                break
    return html.unescape(" ".join(parts))


def _pdf_text(path: str) -> str:
    from pypdf import PdfReader  # imported late: optional and slow to load
    out = []
    reader = PdfReader(path)
    for page in reader.pages[:3]:
        try:
            out.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - broken PDFs are common
            continue
        if sum(len(t) for t in out) > MAX_CHARS:
            break
    return " ".join(out)


def _xls_text(path: str) -> str:
    import xlrd
    book = xlrd.open_workbook(path, on_demand=True)
    out = list(book.sheet_names())
    for sheet in book.sheets()[:3]:
        for r in range(min(sheet.nrows, 60)):
            out.extend(str(v) for v in sheet.row_values(r) if isinstance(v, str) and v)
    return " ".join(out)


def read_text(path: str, max_bytes: int = 25 * 1024 * 1024) -> str:
    ext = os.path.splitext(path)[1].lower()
    try:
        if os.path.getsize(path) > max_bytes:
            return ""
        if ext in TEXT_EXT:
            with open(path, "rb") as fh:
                return _decode(fh.read(MAX_CHARS * 2))[:MAX_CHARS]
        if ext in HTML_EXT:
            with open(path, "rb") as fh:
                return html.unescape(_TAG.sub(" ", _decode(fh.read(200_000))))[:MAX_CHARS]
        if ext in ZIP_DOCS:
            return _zip_text(path, ext)[:MAX_CHARS]
        if ext == ".pdf":
            return _pdf_text(path)[:MAX_CHARS]
        if ext == ".xls":
            return _xls_text(path)[:MAX_CHARS]
    except Exception:  # noqa: BLE001 - a bad file must never stop indexing
        return ""
    return ""
