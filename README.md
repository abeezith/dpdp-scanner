# DPDP PII Scanner

Find personal data (as defined under India's **Digital Personal Data Protection Act 2023**) on a Windows laptop, **fully offline**. It lists where personal data sits (file, type, path, location inside the file, PII type and count) and never copies or redacts anything.

- **Files:** Word (docx), Excel (xlsx/xls/csv), PowerPoint (pptx), PDF (text and scanned), images (OCR), OpenDocument, text/HTML/RTF/email. Legacy `.doc`/`.ppt`, archives and Outlook files are flagged.
- **Databases:** flagged first (SQLite, Access, dBase/FoxPro, SQL Server/MySQL/PostgreSQL/Firebird files, running DB servers), then the ones you tick are scanned (SQLite, DBF, Access).
- **PII:** Aadhaar (Verhoeff), VID, PAN, Voter ID, passport, driving licence, ration card, ABHA number/address, health IDs (UHID, Nikshay, RCH), health terms linked to a person, mobile, email, address, PIN, bank account, IFSC, card (Luhn), UPI, UAN/PF, ESIC, salary, employee ID, name, DOB, age, gender, religion, caste, marital status, vehicle number, **children's data** (age or DOB under 18; DPDP s.9 / Rule 10), GSTIN, IFSC, **online IDs** (IP, MAC, IMEI, device ID, user ID), **photos with faces** (OpenCV YuNet, 230 KB model), **signatures** (signed PDFs, signature-like images), **GPS location in photos** and **biometric files** (fingerprint/iris templates such as .wsq, or file names like *thumb impression*). Spreadsheet/DB columns are also classified from their headers.
- **Languages:** English and Hindi (Devanagari, including Devanagari digits and Hindi OCR). Other Indian scripts are flagged for later rules.
- **Output:** `report.html`, `findings.csv`, `summary.csv`, `databases.csv`, `report.json`. Values are masked.
- **Light:** rules and checksums only, no AI model. Lite build ≈ 30 MB; full build with OCR is larger because it ships Tesseract.

See [docs/SPEC.md](docs/SPEC.md) for the spec, [docs/USER-GUIDE.md](docs/USER-GUIDE.md) for how to run it and [docs/PILOT.md](docs/PILOT.md) for the pilot kit.

## Accuracy and speed check
`dpdp-scan benchmark` creates a golden test set of 300 synthetic PF-style files (registers, staff bank lists, case notes, letters, Hindi registers, slides, ID sheets, school forms, plus decoys such as dashboards, logs and reference-number lists) with an answer key, scans them and writes `benchmark.html` with recall and precision per PII type and files per minute. No real personal data is used. Every report now also has a **Scan speed** section (CPU, RAM, files per minute by file type, slowest files).

## Download
File names carry the version number (exe and zip). GitHub Actions builds two zips on every push (Actions → *Build Windows app* → artifacts) and attaches them to releases for `v*` tags:
- `DPDP-Scanner-v<version>-lite-win64.zip` (e.g. v0.6.3): GUI + CLI, no OCR
- `DPDP-Scanner-v<version>-full-win64.zip`: plus Tesseract with English + Hindi OCR

## Develop
```
pip install -r requirements-dev.txt
python -m pytest -q
python -m dpdp_scanner            # GUI
python -m dpdp_scanner scan PATH  # CLI
```

## Layout
| Path | What |
|---|---|
| `dpdp_scanner/detectors.py` | PII rules, checksums, Hindi labels, column-header rules, script detection |
| `dpdp_scanner/extractors.py` | File readers that report location inside the file |
| `dpdp_scanner/databases.py` | Database discovery and scanning |
| `dpdp_scanner/scanner.py` | Folder walk, aggregation, masking |
| `dpdp_scanner/report.py` | CSV/JSON/HTML report, scan speed |
| `dpdp_scanner/benchmark.py` | Golden test set generator and scorer |
| `dpdp_scanner/gui.py`, `cli.py` | Tkinter UI and command line |
| `server/receiver.py` | Reference central receiver for "Send report" |

## Limits (v0.5)
Names are found with a label ("Name:", "नाम:"), an honorific (Mr, Smt, श्री, श्रीमती), or, without either, when a known Indian first name is followed by a known surname (lists in `dpdp_scanner/names.py`, English and Hindi; add local names there). Rare names in free text are still missed; there is no AI name model yet. Hindi PDFs made with legacy fonts (Kruti Dev etc.) extract as garbled text and are missed unless OCR'd. Server databases are flagged, not scanned.
