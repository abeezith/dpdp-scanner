"""Words from file names and file contents (English + Hindi)."""
from __future__ import annotations

import re
from collections import Counter

_WORD = re.compile(r"[a-z]+|[ऀ-ॣ०-ॿ]+")
_CAMEL = re.compile(r"([a-z])([A-Z])")

STOP = set("""
a an and are as at be by for from has have in is it its of on or that the this to was were will with
not no yes all any can our your you we they he she his her their them i me my mine us also than then
copy final new draft scan scanned img image photo pic document doc docx file files download downloads
pdf xls xlsx csv ppt pptx txt jpg jpeg png zip rar version ver rev v www http https com org gov nic in
page sheet untitled whatsapp screenshot attachment attached print printout signed edited updated latest
jan feb mar apr may jun jul aug sep sept oct nov dec january february march april june july august
september october november december mon tue wed thu fri sat sun am pm
total sr sl no s n na nil date dated name names
का की के है में और को से पर भी एक यह वह था थी थे हैं हो कि जो तो ही या लिए तथा द्वारा
""".split())


def words(text: str, min_len: int = 2) -> list[str]:
    text = _CAMEL.sub(r"\1 \2", text).lower()
    return [w for w in _WORD.findall(text) if len(w) >= min_len and w not in STOP]


def name_tokens(filename: str) -> list[str]:
    stem = filename.rsplit(".", 1)[0] if "." in filename else filename
    seen, out = set(), []
    for w in words(stem):
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def text_terms(text: str, keep: int = 150) -> dict[str, int]:
    c = Counter(w for w in words(text, 3))
    return dict(c.most_common(keep))


def stem_key(filename: str) -> str:
    """A pattern for 'files like this one', e.g. HMIS_Nov_2026.xlsx -> 'hmis'."""
    toks = name_tokens(filename)
    return " ".join(toks[:3])
