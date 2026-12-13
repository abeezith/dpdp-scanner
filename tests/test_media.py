import os

import pytest
from PIL import Image, ImageDraw

from dpdp_scanner import media
from dpdp_scanner.scanner import ScanConfig, Scanner


def _signature(path):
    img = Image.new("RGB", (600, 180), "white")
    d = ImageDraw.Draw(img)
    pts = [(40 + i * 9, 90 + int(35 * ((-1) ** i)) * ((i % 5) / 4)) for i in range(55)]
    d.line(pts, fill=(20, 30, 120), width=3)
    img.save(path)


def _gps_photo(path):
    img = Image.new("RGB", (400, 300), (120, 160, 90))
    exif = Image.Exif()
    gps = {1: "N", 2: (23.0, 15.0, 0.0), 3: "E", 4: (77.0, 24.0, 0.0)}
    exif[0x8825] = gps
    img.save(path, exif=exif)


def test_signature_heuristic(tmp_path):
    p = tmp_path / "scan1.png"
    _signature(p)
    with Image.open(p) as im:
        assert media.looks_like_signature(im)
    blank = Image.new("RGB", (600, 180), "white")
    assert not media.looks_like_signature(blank)
    photo = Image.new("RGB", (600, 400), (90, 120, 160))
    assert not media.looks_like_signature(photo)


def test_media_in_scan(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    _signature(d / "sig.png")
    _gps_photo(d / "field.jpg")
    (d / "left_thumb.wsq").write_bytes(b"\xff\xa0" + b"0" * 4000)
    st = Scanner(ScanConfig(roots=[str(d)], ocr=False)).run()
    got = {r.name: set(r.counts) for r in st.results}
    assert "Signature" in got["sig.png"]
    assert "Location (GPS in photo)" in got["field.jpg"]
    assert "Biometric" in got["left_thumb.wsq"]


def test_signature_in_docx(tmp_path):
    import docx
    from docx.shared import Inches
    sig = tmp_path / "s.png"
    _signature(sig)
    doc = docx.Document()
    doc.add_paragraph("Signed by the applicant")
    doc.add_picture(str(sig), width=Inches(2))
    d = tmp_path / "in"
    d.mkdir()
    doc.save(d / "form.docx")
    st = Scanner(ScanConfig(roots=[str(d)], ocr=False)).run()
    assert "Signature" in st.results[0].counts


@pytest.mark.skipif(not media.faces_available(), reason="OpenCV not installed")
def test_face_detector_loads_and_ignores_blank():
    assert media.count_faces(Image.new("RGB", (640, 480), "white")) == 0


FACE = os.environ.get("DPDP_TEST_FACE")  # optional local photo with one face


@pytest.mark.skipif(not (FACE and media.faces_available()), reason="no sample face photo")
def test_face_found():
    with Image.open(FACE) as im:
        assert media.count_faces(im) >= 1
