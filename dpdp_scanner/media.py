"""Non-text personal data: faces in photos, GPS in photos, signature-like images,
biometric files. All offline.

Faces use OpenCV's YuNet detector (MIT, 230 KB model shipped in ``models/``).
If OpenCV is missing, face detection is skipped and everything else works.
"""
from __future__ import annotations

import io
import os
import re
import sys
from dataclasses import dataclass
from functools import lru_cache

MAX_SIDE = 960          # downscale before face detection (speed on i3)
MIN_SIDE = 80           # ignore icons and thumbnails
PHOTO_TOP8_MAX = 0.5    # 8 commonest colours cover half the image or more: not a photograph
                        # (measured on PF files: photos/collages 0.15-0.30, posters/cards/scans 0.54-0.96)
FACE_SCORE = 0.80

BIOMETRIC_EXT = {
    "wsq": "Fingerprint image (WSQ)", "ansi": "Biometric template (ANSI)", "fir": "Fingerprint template",
    "bir": "Biometric record (BIR)", "iso": None,  # .iso is usually a disk image; name check below
    "fmr": "Fingerprint minutiae template", "iri": "Iris template", "nist": "Biometric record (NIST)",
    "eft": "Biometric record (EFT)", "an2": "Biometric record (ANSI/NIST)",
}
BIOMETRIC_NAME = re.compile(
    r"finger ?print|thumb ?(?:impression|print)|\bbiometric|\biris\b|retina|palm ?print|face ?template|"
    r"अंगूठ|बायोमेट्रिक|फिंगरप्रिंट", re.I)
SIGNATURE_NAME = re.compile(r"(?<![a-z])(?:sign|signature|sig|e-?sign|हस्ताक्षर)(?![a-z])|signature", re.I)
PHOTO_NAME = re.compile(r"(?<![a-z])(?:photo|passport ?size|selfie|pp ?photo|फोटो|फ़ोटो)(?![a-z])", re.I)


@dataclass
class DirectHit:
    """A finding that is not tied to text (face, signature, GPS…)."""
    pii_type: str
    location: str
    count: int = 1
    confidence: str = "medium"
    note: str = ""


def _app_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


@lru_cache(maxsize=1)
def _face_detector():
    try:
        import cv2
    except Exception:
        return None
    for base in (_app_dir(), os.path.join(_app_dir(), "dpdp_scanner"), os.path.dirname(os.path.abspath(__file__))):
        p = os.path.join(base, "models", "face_detection_yunet_2023mar.onnx")
        if os.path.isfile(p):
            try:
                cv2.setLogLevel(0) if hasattr(cv2, "setLogLevel") else None
                return cv2.FaceDetectorYN.create(p, "", (320, 320), FACE_SCORE, 0.3, 50)
            except Exception:
                return None
    return None


def faces_available() -> bool:
    return _face_detector() is not None


def count_faces(img) -> int:
    """*img* is a PIL image. Returns the number of real (photographed) faces found."""
    w, h = img.size
    if image_stats(img)[1] >= PHOTO_TOP8_MAX:
        return 0  # poster, infographic, card or document photo: drawn faces, not people's photos
    n = _count_faces_once(img)
    if n == 0 and max(w, h) > 1400 and min(w, h) >= 2 * MIN_SIDE:
        # a photo collage: faces get too small after downscaling, so look at the four quarters too
        for box in ((0, 0, w // 2, h // 2), (w // 2, 0, w, h // 2), (0, h // 2, w // 2, h), (w // 2, h // 2, w, h)):
            n += _count_faces_once(img.crop(box))
    return n


def _photo_like(arr, f) -> bool:
    """Drawn faces (posters, icons) have flat colours; photographed skin has many shades."""
    import numpy as np
    x, y, fw, fh = (int(max(0, v)) for v in f[:4])
    crop = arr[y:y + fh, x:x + fw]
    if crop.size == 0:
        return False
    q = (crop[:: max(1, fh // 48), :: max(1, fw // 48)] // 16).reshape(-1, 3)
    colours = len(np.unique(q, axis=0))
    return colours >= 45


def _count_faces_once(img) -> int:
    det = _face_detector()
    if det is None:
        return 0
    import numpy as np
    w, h = img.size
    if min(w, h) < MIN_SIDE:
        return 0
    scale = min(1.0, MAX_SIDE / max(w, h))
    if scale < 1.0:
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))))
    arr = np.asarray(img.convert("RGB"))[:, :, ::-1].copy()  # RGB -> BGR
    det.setInputSize((arr.shape[1], arr.shape[0]))
    try:
        _, faces = det.detect(arr)
    except Exception:
        return 0
    if faces is None:
        return 0
    side = min(arr.shape[0], arr.shape[1])
    # ignore specks: a face must be at least 4% of the shorter side
    # small faces are fine once the whole image is a photo (collages); ignore specks below 1.2%
    return int(sum(1 for f in faces if min(f[2], f[3]) >= 0.012 * side))


def looks_like_signature(img) -> bool:
    """Wide, mostly-blank, near-monochrome image with thin dark strokes."""
    w, h = img.size
    if h < 25 or w < 80 or not (1.8 <= w / h <= 9) or w > 2500:
        return False
    g = img.convert("L")
    if max(w, h) > 600:
        g = g.resize((600, max(1, int(600 * h / w))))
    hist = g.histogram()
    total = sum(hist)
    dark = sum(hist[:110]) / total
    light = sum(hist[200:]) / total
    if not (0.008 <= dark <= 0.18 and light >= 0.70):
        return False
    rgb = img.convert("RGB")
    if max(w, h) > 300:
        rgb = rgb.resize((300, max(1, int(300 * h / w))))
    # ink is usually one colour (black/blue): little colour variety among dark pixels
    raw = rgb.tobytes()
    px = [(raw[i], raw[i + 1], raw[i + 2]) for i in range(0, len(raw), 3)
          if raw[i] + raw[i + 1] + raw[i + 2] < 330]
    if not px:
        return False
    hues = {(r // 64, gg // 64, b // 64) for r, gg, b in px}
    if len(hues) > 4:
        return False
    return _thin_strokes(g)


def _thin_strokes(g) -> bool:
    """Handwriting is thin lines; logos and printed text blocks are thick solid shapes."""
    import numpy as np
    a = np.asarray(g) < 110
    if a.sum() == 0:
        return False
    e = a.copy()
    for _ in range(2):  # erode the ink twice with a cross; thin pen strokes vanish
        e = e & np.roll(e, 1, 0) & np.roll(e, -1, 0) & np.roll(e, 1, 1) & np.roll(e, -1, 1)
    return e.sum() / a.sum() < 0.2


def gps_from_exif(img) -> bool:
    try:
        exif = img.getexif()
        gps = exif.get_ifd(0x8825) if hasattr(exif, "get_ifd") else None
        return bool(gps) and (2 in gps or 4 in gps)
    except Exception:
        return False


def analyse_image(img, where: str, name: str = "") -> list[DirectHit]:
    hits: list[DirectHit] = []
    try:
        n = count_faces(img)
    except Exception:
        n = 0
    if n:
        hits.append(DirectHit("Photo (face)", where, n, "high" if n >= 1 and PHOTO_NAME.search(name) else "medium",
                              f"{n} face(s)"))
    elif looks_like_signature(img) or (SIGNATURE_NAME.search(name) and img.size[0] >= img.size[1]):
        hits.append(DirectHit("Signature", where, 1, "medium" if SIGNATURE_NAME.search(name) else "low",
                              "signature-like image"))
    if gps_from_exif(img):
        hits.append(DirectHit("Location (GPS in photo)", where, 1, "high", "photo has GPS coordinates"))
    return hits


def analyse_image_path(path: str) -> list[DirectHit]:
    from PIL import Image
    try:
        with Image.open(path) as im:
            im.load()
            return analyse_image(im, "image", os.path.basename(path))
    except Exception:
        return []


def analyse_image_bytes(data: bytes, where: str, name: str = "") -> list[DirectHit]:
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            return analyse_image(im, where, name)
    except Exception:
        return []


def biometric_file(path: str) -> str | None:
    """Return a description if the file looks like biometric data."""
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    if ext in BIOMETRIC_EXT and BIOMETRIC_EXT[ext]:
        return BIOMETRIC_EXT[ext]
    if BIOMETRIC_NAME.search(name):
        return "File name suggests biometric data"
    return None


def image_stats(img) -> tuple[int, float]:
    """(unique colours, share of the 8 most common colours) on a small thumbnail.
    Posters and infographics: few colours, big flat areas. Photos: many colours, no dominant few."""
    import numpy as np
    t = img.convert("RGB").copy()
    t.thumbnail((256, 256))
    q = (np.asarray(t) // 16).reshape(-1, 3)
    _, counts = np.unique(q, axis=0, return_counts=True)
    counts.sort()
    return int(len(counts)), float(counts[-8:].sum() / counts.sum())


def diagnose(img, label: str) -> list[str]:
    """Numbers only (no pixels): what the face and signature checks see in one image."""
    import numpy as np
    out = []
    det = _face_detector()
    w, h = img.size
    uc, top8 = image_stats(img)
    line = f"{label}: {w}x{h} colours={uc} top8={top8:.2f}"
    if det is not None and min(w, h) >= MIN_SIDE:
        scale = min(1.0, MAX_SIDE / max(w, h))
        im = img.resize((max(1, int(w * scale)), max(1, int(h * scale)))) if scale < 1 else img
        arr = np.asarray(im.convert("RGB"))[:, :, ::-1].copy()
        det.setInputSize((arr.shape[1], arr.shape[0]))
        old = det.getScoreThreshold()
        det.setScoreThreshold(0.5)
        try:
            _, faces = det.detect(arr)
        finally:
            det.setScoreThreshold(old)
        side = min(arr.shape[:2])
        for f in (faces if faces is not None else []):
            x, y, fw, fh = (int(max(0, v)) for v in f[:4])
            crop = arr[y:y + fh, x:x + fw]
            q = (crop[:: max(1, fh // 48), :: max(1, fw // 48)] // 16).reshape(-1, 3) if crop.size else crop
            cols = len(np.unique(q, axis=0)) if crop.size else 0
            line += f" | face score={f[-1]:.2f} size={min(fw, fh) / side:.3f} colours={cols}"
    line += f" | counted faces={count_faces(img)} signature={looks_like_signature(img)}"
    out.append(line)
    return out
