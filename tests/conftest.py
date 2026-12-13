import os
import sqlite3

import pytest


@pytest.fixture(scope="session")
def sample_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("samples")
    # text
    (d / "notes.txt").write_text(
        "Meeting notes\nName: Ramesh Kumar\nAadhaar: 2345 6789 0124\nNothing here\n", encoding="utf-8")
    (d / "hindi.txt").write_text("नाम: रमेश कुमार\nमोबाइल: ९८७६५४३२१०\n", encoding="utf-8")
    (d / "tamil.txt").write_text("பெயர்: ரமேஷ் குமார் " * 5 + "\n", encoding="utf-8")
    (d / "clean.txt").write_text("Quarterly plan for the programme. No people here.\n", encoding="utf-8")
    # csv
    (d / "list.csv").write_text(
        "Beneficiary Name,Mobile No,Village,Age\nSunita Devi,9876543210,Rampur,34\n"
        "Kamla Bai,9123456780,Rampur,41\n", encoding="utf-8")
    # xlsx
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Staff"
    ws.append(["Employee Name", "PAN", "Account No", "IFSC", "District Name"])
    ws.append(["Anil Sharma", "ABCPE1234F", "12345678901", "SBIN0001234", "Indore"])
    ws.append(["Rekha Verma", "BCDPE2345G", "22345678901", "HDFC0001234", "Bhopal"])
    wb.save(d / "staff.xlsx")
    # docx
    import docx
    doc = docx.Document()
    doc.add_paragraph("Application form")
    doc.add_paragraph("Name of Applicant: SUNITA DEVI W/o Ram Lal")
    doc.add_paragraph("Mobile: +91 98765 43210, DOB: 01/02/1990")
    t = doc.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Name", "Aadhaar"
    t.cell(1, 0).text, t.cell(1, 1).text = "Kamla Bai", "2345 6789 0124"
    doc.save(d / "form.docx")
    # pptx
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Case study"
    tb = s.shapes.add_textbox(Inches(1), Inches(2), Inches(6), Inches(1))
    tb.text_frame.text = "Contact Smt. Sunita Devi, email sunita.d@example.org"
    prs.save(d / "deck.pptx")
    # pdf
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(d / "letter.pdf"))
    c.drawString(72, 750, "To: Mr. Anil Sharma")
    c.drawString(72, 730, "PAN: ABCPE1234F  Phone: 9876543210")
    c.showPage()
    c.drawString(72, 750, "Page two has nothing personal at all, only programme text.")
    c.save()
    # sqlite
    con = sqlite3.connect(d / "app.db")
    con.execute("create table patients (id integer, patient_name text, mobile text, diagnosis text)")
    con.executemany("insert into patients values (?,?,?,?)",
                    [(1, "Ravi", "9876543210", "TB"), (2, "Mohan", "9123456780", "Diabetes")])
    con.commit()
    con.close()
    # doc (flag only)
    (d / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0legacy")
    return d
