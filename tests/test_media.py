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


def test_logo_is_not_a_signature():
    from PIL import Image, ImageDraw
    from dpdp_scanner.media import looks_like_signature
    logo = Image.new("RGB", (400, 120), "white")
    d = ImageDraw.Draw(logo)
    d.rectangle((20, 30, 120, 90), fill=(20, 40, 120))     # solid mark
    d.rectangle((150, 45, 380, 75), fill=(20, 40, 120))    # thick word block
    assert not looks_like_signature(logo)
    sig = Image.new("RGB", (400, 120), "white")
    d = ImageDraw.Draw(sig)
    pts = [(20 + i * 6, 60 + int(25 * ((-1) ** i) * (i % 5) / 5)) for i in range(60)]
    d.line(pts, fill=(10, 10, 60), width=2)
    assert looks_like_signature(sig)


def test_flat_poster_has_no_photo_faces():
    from PIL import Image, ImageDraw
    from dpdp_scanner.media import count_faces, image_stats
    p = Image.new("RGB", (800, 1000), (250, 230, 200))
    d = ImageDraw.Draw(p)
    d.ellipse((200, 200, 600, 600), fill=(240, 190, 150))
    assert image_stats(p)[1] >= 0.5 and count_faces(p) == 0


def test_ocr_reads_rotated_scan():
    import pytest
    from PIL import Image, ImageDraw, ImageFont
    from dpdp_scanner import ocr
    if not ocr.available():
        pytest.skip("no tesseract")
    import glob
    f = glob.glob("/usr/share/fonts/**/DejaVuSans.ttf", recursive=True)
    font = ImageFont.truetype(f[0], 28) if f else None
    im = Image.new("L", (1200, 500), 255)
    d = ImageDraw.Draw(im)
    for i, t in enumerate(["ASHA Name ASHWIN ID", "Sunita Devi A18123456", "Kamla Bai A18654321",
                           "Rekha Kumari F18765432"]):
        d.text((40, 40 + i * 60), t, fill=0, font=font)
    assert "A18123456" in ocr.image_obj_to_text(im.rotate(90, expand=True))
