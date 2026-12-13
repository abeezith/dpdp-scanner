"""Offline OCR through a local Tesseract install (English + Hindi).

Looks for tesseract in this order: DPDP_TESSERACT env var, a ``tesseract``
folder next to the program (shipped in the "full" Windows zip), PATH, and
the default Windows install folder.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@lru_cache(maxsize=1)
def tesseract_path() -> str | None:
    exe = "tesseract.exe" if sys.platform == "win32" else "tesseract"
    cands = [
        os.environ.get("DPDP_TESSERACT"),
        os.path.join(_app_dir(), "tesseract", exe),
        shutil.which("tesseract"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def _env() -> dict:
    env = dict(os.environ)
    exe = tesseract_path()
    if exe:
        td = os.path.join(os.path.dirname(exe), "tessdata")
        if os.path.isdir(td):
            env["TESSDATA_PREFIX"] = td
    return env


@lru_cache(maxsize=1)
def languages() -> str:
    exe = tesseract_path()
    if not exe:
        return ""
    try:
        out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True,
                             timeout=20, env=_env(), creationflags=_NO_WINDOW).stdout
    except Exception:
        return "eng"
    have = {l.strip() for l in out.splitlines()[1:]}
    _HAVE_OSD[0] = "osd" in have
    langs = [l for l in ("eng", "hin") if l in have]
    return "+".join(langs) or "eng"


_HAVE_OSD = [False]


def available() -> bool:
    return tesseract_path() is not None


def image_to_text(path: str, timeout: int = 120) -> str:
    exe = tesseract_path()
    if not exe:
        return ""
    try:
        langs = languages()
        psm = "1" if _HAVE_OSD[0] else "3"  # 1 = detect page orientation first (rotated scans/tables)
        r = subprocess.run([exe, path, "stdout", "-l", langs, "--psm", psm],
                           capture_output=True, timeout=timeout, env=_env(),
                           creationflags=_NO_WINDOW)
        return r.stdout.decode("utf-8", "replace")
    except Exception:
        return ""


def image_bytes_to_text(data: bytes, suffix: str = ".png") -> str:
    fd, tmp = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return image_to_text(tmp)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def image_obj_to_text(img) -> str:
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        img.convert("L").save(tmp)
        return image_to_text(tmp)
    except Exception:
        return ""
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def render_pdf_page(pdf_path: str, page_index: int, dpi: int = 200):
    """Return a PIL image of one PDF page, or None."""
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_path)
        page = pdf[page_index]
        img = page.render(scale=dpi / 72).to_pil()
        page.close()
        pdf.close()
        return img
    except Exception:
        return None


def pdf_page_to_text(pdf_path: str, page_index: int, dpi: int = 200) -> str:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return ""
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        pdf = pdfium.PdfDocument(pdf_path)
        page = pdf[page_index]
        img = page.render(scale=dpi / 72).to_pil().convert("L")
        img.save(tmp)
        page.close()
        pdf.close()
        return image_to_text(tmp)
    except Exception:
        return ""
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
