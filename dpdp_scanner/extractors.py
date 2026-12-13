"""Turn files into text segments with a location inside the file.

Each extractor yields ``Segment`` objects (text + a function that maps a
character offset back to a human-readable location) and ``ColumnHit``
objects for spreadsheet / database columns whose header names PII.
"""
from __future__ import annotations

import csv
import io
import os
import re
import zipfile
from bisect import bisect_right
from dataclasses import dataclass, field
from typing import Callable, Iterator
from xml.etree import ElementTree as ET

from . import media, ocr
from .media import DirectHit
from .detectors import (classify_header, is_minor, known_name_token, looks_like_header_row, norm_header,
                        implausible_age_date, possible_aadhaar, value_fits, weak_name_header)


class SkipFile(Exception):
    """Raised when a file cannot be read; message goes into the report."""


@dataclass
class Segment:
    text: str
    location: str
    group: str | None = None
    # optional mapping: sorted cell start offsets -> (location, group)
    cell_starts: list = field(default_factory=list)
    cell_meta: list = field(default_factory=list)
    line_based: bool = False
    prefix: str = ""

    def locate(self, offset: int) -> tuple[str, str | None]:
        if self.cell_starts:
            i = bisect_right(self.cell_starts, offset) - 1
            if i >= 0:
                return self.cell_meta[i]
        if self.line_based:
            line = self.text.count("\n", 0, offset)
            base = int(self.location.split()[-1])
            return f"{self.prefix}line {base + line}", None
        return self.location, self.group


@dataclass
class ColumnHit:
    pii_type: str
    location: str
    group: str
    count: int
    header: str


@dataclass
class Options:
    ocr: bool = True
    max_rows: int = 200_000
    max_ocr_pages: int = 30
    max_text_bytes: int = 50 * 1024 * 1024


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def col_letter(idx: int) -> str:  # 0 -> A
    s = ""
    idx += 1
    while idx:
        idx, r = divmod(idx - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if v.is_integer():
            v = int(v)
        else:
            return f"{v:.4f}".rstrip("0").rstrip(".")  # 41.67361234567891 -> 41.6736
    return str(v).strip()


_NAME_ID = re.compile(r"\(\s*[A-Za-z]{0,4}\d{4,}\s*\)\s*$")
ID_COLUMN_TYPES = {"Health ID", "Employee ID", "ABHA number"}  # not bank accounts: 12-digit accounts are common
IDENTIFYING = {"Name", "Mobile", "Email", "Aadhaar", "Aadhaar VID", "PAN", "Voter ID", "Passport",
               "Driving licence", "Ration card", "ABHA number", "ABHA address", "Health ID", "Employee ID",
               "Bank account", "UAN / PF", "ESIC", "Date of birth", "Card number", "UPI ID", "User ID"}
QUASI = {"Health data", "Age", "Gender", "Religion", "Caste", "Marital status", "Address", "PIN code"}


def _plain_header(cells: list) -> bool:
    """First multi-cell row made only of short labels, none of which names PII."""
    vals = [v.strip() for v in cells if v and v.strip()]
    if len(vals) < 2 or any(classify_header(v) for v in vals):
        return False
    if any(re.search(r"\d", v) or len(v) > 40 for v in vals):
        return False
    return not any(known_name_token(v) for v in vals)


def table_segments(name: str, rows: Iterator[list], ref: Callable[[int, int], str],
                   group_of: Callable[[int], str], max_rows: int,
                   col_label: Callable[[int, int, int], str] | None = None,
                   force_header: bool = False) -> Iterator:
    """Generic table handler used by spreadsheets, CSV, Word tables and DBs.

    *rows* yields lists of raw cell values; *ref(r, c)* gives a location for a
    cell (0-based r/c); *group_of(c)* gives a column group key.
    """
    header: list[str] | None = None
    header_types: dict[int, str] = {}
    col_counts: dict[int, int] = {}
    known: dict[int, int] = {}
    minors: dict[int, int] = {}
    embedded_ids: dict[int, int] = {}
    bad_cells: dict[int, int] = {}
    odd_dates: dict[int, int] = {}
    maybe_uid: dict[int, int] = {}
    first_row = last_row = None
    for r, row in enumerate(rows):
        if r >= max_rows:
            break
        cells = [_cell_str(v) for v in row]
        if not any(cells):
            continue
        if header is None and first_row is None and not force_header and _plain_header(cells):
            header = cells  # a header with no personal-data columns (e.g. "Dashboard Name");
            # still scanned as text below, in case it is really a data row
        if header is None and ((force_header and r == 0) or (r < 10 and looks_like_header_row(cells))):
            header = cells
            for c, h in enumerate(cells):
                t = classify_header(h) or ("Name" if weak_name_header(h) else None)
                if t:
                    header_types[c] = t
            continue
        if first_row is None:
            first_row = r
        last_row = r
        parts, starts, meta, pos = [], [], [], 0
        for c, v in enumerate(cells):
            if not v:
                continue
            if c in header_types and header_types[c] == "Mobile" and not value_fits("Mobile", v):
                bad_cells[c] = bad_cells.get(c, 0) + 1
            if c in header_types and header_types[c] in ID_COLUMN_TYPES and possible_aadhaar(v):
                maybe_uid[c] = maybe_uid.get(c, 0) + 1
            if c in header_types and value_fits(header_types[c], v):
                col_counts[c] = col_counts.get(c, 0) + 1
                if header_types[c] == "Name" and known_name_token(v):
                    known[c] = known.get(c, 0) + 1
                if header_types[c] == "Age" and implausible_age_date(v):
                    odd_dates[c] = odd_dates.get(c, 0) + 1  # a registration/LMP date typed into Age
                elif header_types[c] in ("Age", "Date of birth") and is_minor(header_types[c], v):
                    minors[c] = minors.get(c, 0) + 1
                if header_types[c] == "Name" and _NAME_ID.search(v):
                    embedded_ids[c] = embedded_ids.get(c, 0) + 1
            starts.append(pos)
            meta.append((ref(r, c), group_of(c)))
            parts.append(v)
            pos += len(v) + 1
        text = "\t".join(parts)
        yield Segment(text, ref(r, 0), group_of(0), starts, meta)
    # Health, age, village etc. are personal data only when the table also identifies people
    # (an aggregate HMIS sheet with "PW with age 15-19" or "Hb<7" columns is not).
    def _ident(c):
        if header_types[c] not in IDENTIFYING or not col_counts.get(c):
            return False
        if header_types[c] == "Name" and not classify_header(header[c]):
            return known.get(c, 0) / col_counts[c] >= 0.2
        return True
    has_person = any(_ident(c) for c in header_types)
    for c, n_odd in odd_dates.items():
        yield SkipFile(f"data quality: {n_odd} dates in column '{norm_header(header[c])}' would mean an age under 10; "
                       "probably another date typed in, not counted as children")
    for c, n_bad in bad_cells.items():
        yield SkipFile(f"data quality: {n_bad} cells in column '{norm_header(header[c])}' are not valid "
                       "mobile numbers (wrong length, #VALUE!, ####) and were not counted")
    for c, t in header_types.items():
        if t in QUASI and not has_person:
            continue
        n = col_counts.get(c, 0)
        generic = header and (norm_header(header[c]).lower().rstrip(":") in ("name", "names", "naam", "नाम")
                              or not classify_header(header[c]))
        if t == "Name" and generic and n and known.get(c, 0) / n < 0.2:
            continue  # a bare "Name" column of things, not people
        if n and first_row is not None:
            loc = (col_label(c, first_row, last_row) if col_label
                   else ref(first_row, c) if first_row == last_row
                   else f"{ref(first_row, c)} … {ref(last_row, c)}")
            yield ColumnHit(t, loc, group_of(c), n, header[c] if header else "")
            if minors.get(c):
                yield ColumnHit("Child (under 18)", loc, group_of(c), minors[c], header[c] if header else "")
            if maybe_uid.get(c):  # a 12-digit value passing the Aadhaar checksum inside another ID column
                yield ColumnHit("Possible Aadhaar", loc, f"{group_of(c)}#uid", maybe_uid[c], header[c] if header else "")
            if embedded_ids.get(c):  # "Beneficiary Name (ID)": the ID in brackets is personal data too
                h = norm_header(header[c]) if header else ""
                idt = "Health ID" if re.search(r"beneficiar|patient|pregnan|\bpw\b|mother|rch", h, re.I) \
                    else "Employee ID"
                yield ColumnHit(idt, loc, f"{group_of(c)}#id", embedded_ids[c], header[c] if header else "")


def _decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _lines_segments(text: str, chunk: int = 200) -> Iterator[Segment]:
    lines = text.splitlines()
    for i in range(0, len(lines), chunk):
        yield Segment("\n".join(lines[i:i + chunk]), f"line {i + 1}", line_based=True)


# --------------------------------------------------------------------------
# Extractors
# --------------------------------------------------------------------------

def ext_text(path: str, opt: Options):
    if os.path.getsize(path) > opt.max_text_bytes:
        raise SkipFile("text file larger than limit")
    with open(path, "rb") as f:
        text = _decode(f.read())
    yield from _lines_segments(text)


def ext_markup(path: str, opt: Options):
    with open(path, "rb") as f:
        text = _decode(f.read(opt.max_text_bytes))
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"<br\s*/?>|</p>|</tr>|</div>|</li>", "\n", text, flags=re.I)
    text = re.sub(r"</t[dh]>", "\t", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    import html
    yield from _lines_segments(html.unescape(text))


def ext_rtf(path: str, opt: Options):
    with open(path, "rb") as f:
        raw = f.read(opt.max_text_bytes).decode("latin-1")
    raw = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), raw)
    raw = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes([int(m.group(1), 16)]).decode("cp1252", "replace"), raw)
    raw = re.sub(r"\\par[d]?", "\n", raw)
    raw = re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", raw)
    yield from _lines_segments(raw)


def ext_eml(path: str, opt: Options):
    import email
    from email import policy
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f, policy=policy.default)
    head = "\n".join(f"{k}: {msg.get(k, '')}" for k in ("From", "To", "Cc", "Subject"))
    yield Segment(head, "email header")
    body = msg.get_body(preferencelist=("plain", "html"))
    if body is not None:
        text = body.get_content()
        if body.get_content_type() == "text/html":
            text = re.sub(r"<[^>]+>", " ", text)
        for s in _lines_segments(text):
            s.prefix = "body "
            yield s


def ext_csv(path: str, opt: Options):
    with open(path, "rb") as f:
        text = _decode(f.read(opt.max_text_bytes))
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    yield from table_segments(
        "csv", reader, lambda r, c: f"row {r + 1} col {col_letter(c)}",
        lambda c: f"col {col_letter(c)}", opt.max_rows)


def ext_xlsx(path: str, opt: Options):
    import openpyxl
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:  # encrypted files are OLE, not zip
        raise SkipFile(f"cannot open workbook ({type(e).__name__}); may be password-protected")
    try:
        for ws in wb.worksheets:
            name = ws.title
            yield from table_segments(
                name, ws.iter_rows(values_only=True),
                lambda r, c, n=name: f"{n}!{col_letter(c)}{r + 1}",
                lambda c, n=name: f"{n}!{col_letter(c)}", opt.max_rows)
    finally:
        wb.close()


def ext_xls(path: str, opt: Options):
    import xlrd
    try:
        wb = xlrd.open_workbook(path, on_demand=True)
    except Exception as e:
        raise SkipFile(f"cannot open .xls ({type(e).__name__})")
    for sh in wb.sheets():
        name = sh.name
        rows = (sh.row_values(i) for i in range(sh.nrows))
        yield from table_segments(
            name, rows, lambda r, c, n=name: f"{n}!{col_letter(c)}{r + 1}",
            lambda c, n=name: f"{n}!{col_letter(c)}", opt.max_rows)


def ext_docx(path: str, opt: Options):
    import docx
    try:
        d = docx.Document(path)
    except Exception as e:
        raise SkipFile(f"cannot open document ({type(e).__name__}); may be password-protected")
    buf, start_p = [], 1
    for i, p in enumerate(d.paragraphs, 1):
        if p.text.strip():
            # each paragraph is its own segment so locations stay exact
            yield Segment(p.text, f"paragraph {i}")
    for ti, t in enumerate(d.tables, 1):
        def rows(t=t):
            for row in t.rows:
                try:
                    yield [c.text for c in row.cells]
                except Exception:
                    yield []
        yield from table_segments(
            f"table {ti}", rows(), lambda r, c, ti=ti: f"table {ti} row {r + 1} col {c + 1}",
            lambda c, ti=ti: f"table {ti} col {c + 1}", opt.max_rows)
    for si, sec in enumerate(d.sections, 1):
        for kind, part in (("header", sec.header), ("footer", sec.footer)):
            try:
                txt = "\n".join(p.text for p in part.paragraphs if p.text.strip())
            except Exception:
                txt = ""
            if txt:
                yield Segment(txt, f"section {si} {kind}")
    yield from _embedded_images(path, "word/media/", opt)


def ext_pptx(path: str, opt: Options):
    from pptx import Presentation
    try:
        prs = Presentation(path)
    except Exception as e:
        raise SkipFile(f"cannot open presentation ({type(e).__name__})")
    for si, slide in enumerate(prs.slides, 1):
        texts = []
        for shape in slide.shapes:
            texts.extend(_shape_texts(shape, si, opt))
        for item in texts:
            if isinstance(item, str):
                if item.strip():
                    yield Segment(item, f"slide {si}")
            else:
                yield item
        if slide.has_notes_slide:
            n = slide.notes_slide.notes_text_frame.text if slide.notes_slide.notes_text_frame else ""
            if n.strip():
                yield Segment(n, f"slide {si} notes")
    yield from _embedded_images(path, "ppt/media/", opt)


def _shape_texts(shape, si, opt):
    out = []
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        out.append(shape.text_frame.text)
    if getattr(shape, "has_table", False) and shape.has_table:
        tbl = shape.table
        rows = ([c.text for c in row.cells] for row in tbl.rows)
        out.extend(table_segments(
            f"slide {si} table", rows, lambda r, c: f"slide {si} table row {r + 1} col {c + 1}",
            lambda c: f"slide {si} table col {c + 1}", opt.max_rows))
    if shape.shape_type == 6:  # group
        for s in shape.shapes:
            out.extend(_shape_texts(s, si, opt))
    return out


def _embedded_images(path: str, prefix: str, opt: Options):
    """Faces / signatures / GPS in pictures inside Word and PowerPoint files, plus OCR."""
    do_ocr = opt.ocr and ocr.available()
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.startswith(prefix)
                     and n.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp"))]
            for n in names[:400]:  # decks often hold 100+ pictures
                info = z.getinfo(n)
                if info.file_size < 800 or info.file_size > 40_000_000:
                    continue
                data = z.read(n)
                where = f"embedded image {os.path.basename(n)}"
                yield from media.analyse_image_bytes(data, where, os.path.basename(n))
                if do_ocr and info.file_size >= 20_000:
                    text = ocr.image_bytes_to_text(data, os.path.splitext(n)[1])
                    if text.strip():
                        yield from _ocr_segments(text, where)
    except zipfile.BadZipFile:
        return


SIGNOFF_RX = re.compile(
    r"yours (?:sincerely|faithfully|truly)|sincerely yours|\bsd/-|\(signature\)|signature of|authori[sz]ed signatory|"
    r"copy to|copy forwarded|विश्वास ?भाजन|विश्वासभा|भवदीय|हस्ताक्षर|प्रतिलिपि|ह०|ह\./", re.I)


def _signoff(text: str, where: str):
    """A scanned letter or form with a sign-off line almost always carries a handwritten signature."""
    if SIGNOFF_RX.search(text or ""):
        yield media.DirectHit("Signature", where, 1, "low", "sign-off line on a scanned page; likely signed by hand")


def _ocr_segments(text: str, where: str):
    yield from _signoff(text, where)
    for s in _lines_segments(text):
        s.prefix = f"{where} (OCR) "
        yield s


def ext_pdf(path: str, opt: Options):
    from pypdf import PdfReader
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise SkipFile("password-protected PDF")
            except SkipFile:
                raise
            except Exception:
                raise SkipFile("password-protected PDF")
        pages = reader.pages
        n = len(pages)
    except SkipFile:
        raise
    except Exception as e:
        raise SkipFile(f"cannot open PDF ({type(e).__name__})")
    yield from _pdf_signatures(reader)
    ocr_pages = []
    for i in range(n):
        try:
            text = pages[i].extract_text() or ""
        except Exception:
            text = ""
        if len(text.strip()) < 25:
            ocr_pages.append(i)
            continue
        yield Segment(text, f"page {i + 1}")
    # Images and OCR are slow, so they come after the text layer (a quick scan
    # usually stops before reaching them).
    yield from _pdf_images(reader, n)
    if ocr_pages and opt.ocr and ocr.available():
        for i in ocr_pages[:opt.max_ocr_pages]:
            img = ocr.render_pdf_page(path, i, dpi=300)  # small print in scanned tables
            if img is None:
                continue
            text = ocr.image_obj_to_text(img)
            if text.strip():
                yield Segment(text, f"page {i + 1} (OCR)")
                yield from _signoff(text, f"page {i + 1} (scanned)")
        if len(ocr_pages) > opt.max_ocr_pages:
            yield SkipFile(f"{len(ocr_pages) - opt.max_ocr_pages} scanned pages not OCR'd (limit)")
    elif ocr_pages and len(ocr_pages) == n:
        yield SkipFile("scanned PDF with no text layer; OCR off or not installed")


def _pdf_signatures(reader):
    try:
        fields = reader.get_fields() or {}
    except Exception:
        return
    signed = [k for k, f in fields.items() if f.get("/FT") == "/Sig" and f.get("/V") is not None]
    if signed:
        yield DirectHit("Signature", "digital signature field", len(signed), "high",
                        f"signed PDF ({len(signed)} signature(s); certificate names the signer)")


def _pdf_images(reader, n_pages: int, max_images: int = 40):
    """Faces / signatures in pictures embedded in PDF pages (e.g. ID card photos)."""
    seen = 0
    for i in range(min(n_pages, 200)):
        try:
            imgs = reader.pages[i].images
            names = list(imgs.keys()) if hasattr(imgs, "keys") else [im.name for im in imgs]
        except Exception:
            continue
        for name in names:
            if seen >= max_images:
                return
            try:
                im = imgs[name]
                data = im.data
            except Exception:
                continue
            if len(data) < 800:
                continue
            seen += 1
            yield from media.analyse_image_bytes(data, f"page {i + 1} image", name)


def ext_image(path: str, opt: Options):
    yield from media.analyse_image_path(path)
    if opt.ocr and ocr.available():
        text = ocr.image_to_text(path)
        yield from _ocr_segments(text, "image")
    elif not media.faces_available():
        raise SkipFile("image; OCR and face detection not available")


# --- OpenDocument (odt / ods / odp) ---------------------------------------

_NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
}


def _odf_text(el) -> str:
    return "".join(el.itertext())


def ext_odf(path: str, opt: Options):
    try:
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("content.xml"))
    except Exception as e:
        raise SkipFile(f"cannot open OpenDocument file ({type(e).__name__})")
    body = root.find("office:body", _NS)
    if body is None:
        return
    T = "{%s}" % _NS["table"]
    for ti, tbl in enumerate(body.iter(T + "table"), 1):
        name = tbl.get(T + "name") or f"table {ti}"

        def rows(tbl=tbl):
            for row in tbl.iter(T + "table-row"):
                rep = min(int(row.get(T + "number-rows-repeated", "1")), 1)
                cells = []
                for cell in row:
                    if not cell.tag.endswith("table-cell"):
                        continue
                    n = min(int(cell.get(T + "number-columns-repeated", "1")), 200)
                    cells.extend([_odf_text(cell)] * n)
                for _ in range(rep):
                    yield cells
        yield from table_segments(
            name, rows(), lambda r, c, n=name: f"{n}!{col_letter(c)}{r + 1}",
            lambda c, n=name: f"{n}!{col_letter(c)}", opt.max_rows)
    TX = "{%s}" % _NS["text"]
    DR = "{%s}" % _NS["draw"]
    pages = list(body.iter(DR + "page"))
    if pages:  # presentation
        for pi, page in enumerate(pages, 1):
            txt = "\n".join(_odf_text(p) for p in page.iter(TX + "p"))
            if txt.strip():
                yield Segment(txt, f"slide {pi}")
    else:
        for i, p in enumerate((p for p in body.iter() if p.tag in (TX + "p", TX + "h")), 1):
            # skip paragraphs inside tables (already handled)
            t = _odf_text(p)
            if t.strip():
                yield Segment(t, f"paragraph {i}")


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------

EXTRACTORS: dict[str, tuple[str, Callable]] = {}
for _e in ("txt", "md", "log", "json", "ini", "cfg", "yaml", "yml", "tex", "sql", "vcf"):
    EXTRACTORS[_e] = ("Text", ext_text)
for _e in ("html", "htm", "xml"):
    EXTRACTORS[_e] = ("Text (markup)", ext_markup)
EXTRACTORS.update({
    "rtf": ("Rich text", ext_rtf),
    "eml": ("Email", ext_eml),
    "csv": ("Spreadsheet (CSV)", ext_csv),
    "tsv": ("Spreadsheet (TSV)", ext_csv),
    "xlsx": ("Spreadsheet (Excel)", ext_xlsx),
    "xlsm": ("Spreadsheet (Excel)", ext_xlsx),
    "xls": ("Spreadsheet (Excel 97)", ext_xls),
    "ods": ("Spreadsheet (OpenDocument)", ext_odf),
    "docx": ("Word document", ext_docx),
    "docm": ("Word document", ext_docx),
    "odt": ("Text document (OpenDocument)", ext_odf),
    "pptx": ("Presentation (PowerPoint)", ext_pptx),
    "odp": ("Presentation (OpenDocument)", ext_odf),
    "pdf": ("PDF", ext_pdf),
})
for _e in ("jpg", "jpeg", "png", "bmp", "tif", "tiff", "gif", "webp"):
    EXTRACTORS[_e] = ("Image", ext_image)

# Known but not read in v0.1: flagged so the person knows they exist.
FLAG_ONLY = {
    "doc": "Word 97-2003 document (not read in v0.1; save as .docx)",
    "ppt": "PowerPoint 97-2003 (not read in v0.1; save as .pptx)",
    "zip": "Archive (not opened)", "7z": "Archive (not opened)", "rar": "Archive (not opened)",
    "msg": "Outlook message (not read in v0.1)", "pst": "Outlook data file (not read)",
    "ost": "Outlook data file (not read)",
}


def file_type(path: str) -> tuple[str, Callable | None]:
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext in EXTRACTORS:
        return EXTRACTORS[ext]
    if ext in FLAG_ONLY:
        return FLAG_ONLY[ext], None
    return "", None
