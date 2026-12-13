# DPDP PII Scanner: short spec

**Version:** 0.1 · **Date:** 13 Dec 2026 · **Owner:** Dr. Abijeet V. Waghmare · **Target:** working build in 1 week

## 1. Problem
Organisation laptops hold Word files, spreadsheets, PDFs, slides, scanned images and small local databases that contain personal data of staff, beneficiaries and partners. Under the DPDP Act 2023 and DPDP Rules 2025 the organisation must know where personal data sits before it can protect, minimise or erase it. Nobody has that inventory today, and laptops are often offline.

## 2. Goals and non-goals
**Goals**
- Find personal data (PII) on a Windows laptop **fully offline**.
- Report *where* it is: file name, type, path, location inside the file, PII type, count. Nothing else.
- Run on i3-class laptops with 4-8 GB RAM. No model required in v0.1 (rules + checksums). Any future model stays under 1 GB.
- Simple UI that tech staff can run first, and non-technical staff later.
- English (Roman) and Hindi (Devanagari). Flag files in other Indian scripts for later rules.

**Non-goals (v0.1):** masking or redaction, deleting files, network shares, cloud drives, scanning server databases that need credentials (they are flagged only), legacy binary `.doc`/`.ppt` content (flagged).

## 3. Users
| User | Need | v0.1 |
|---|---|---|
| IT / tech staff | Scan a laptop, hand the report to the DPO | GUI or CLI, CSV/HTML/JSON report |
| Non-technical staff (later) | One click to scan and send | Same GUI, "Send report" button to a central server URL set by IT |
| DPO / privacy lead | Inventory across laptops | Collects reports (reference receiver in `server/`) |

## 4. What it scans
| Kind | Formats | Location reported as |
|---|---|---|
| Text | txt, csv, tsv, md, json, xml, html, log, rtf, eml | `line N` |
| Word / OpenDocument text | docx, docm, odt | `paragraph N`, `table T row R col C`, `header/footer` |
| Spreadsheets | xlsx, xlsm, xls, ods, csv | `Sheet!B7` |
| Slides | pptx, odp | `slide N` (shape / notes) |
| PDF | pdf (text layer; OCR for scanned pages if OCR is installed) | `page N` |
| Images | jpg, jpeg, png, bmp, tif, tiff, gif, webp (OCR, English + Hindi) | `image (OCR) line N` |
| Databases | **Flag first:** SQLite (.db .sqlite .sqlite3 .db3), Access (.mdb .accdb), dBase/FoxPro (.dbf), SQL Server (.mdf .ldf .ndf), MySQL (.ibd .frm .myd), PostgreSQL data folders, Firebird (.fdb), backups (.bak .sql dumps), plus running DB services. **Then scan** the ones the person ticks: SQLite and DBF fully; Access if the Microsoft Access driver is present; `.sql` dumps as text; servers flagged only. | `table.column row N` |
| Not read (flagged) | doc, ppt, zip/7z/rar, password-protected files, files over the size limit | `-` |

## 5. What it detects
| Group | Items | How |
|---|---|---|
| Government IDs | Aadhaar (Verhoeff checksum), Aadhaar VID, PAN, Voter ID (EPIC), passport, driving licence, ration card | Pattern + checksum + context words (English and Hindi) |
| Health | ABHA number, ABHA address, health IDs (UHID, Nikshay, RCH/MCTS, patient ID), health terms on the same line as an identifier | Format + labels |
| Contact | Mobile (+91, 6-9 start), email, PIN code (with label), address (label) | Pattern + labels |
| Financial | Bank account (with label or IFSC nearby), IFSC, debit/credit card (Luhn), UPI ID, UAN/PF, ESIC | Pattern + checksum + labels |
| Personal | Name (name lists for unlabelled First + Surname pairs; labels and honorifics: Name, Mr/Mrs/Smt/Shri, नाम, पिता का नाम, श्री, श्रीमती…), date of birth, age, gender, religion, caste, marital status | Labels in English and Hindi |
| Employment | Employee ID, salary/CTC | Labels |
| Children (DPDP s.9, Rule 10) | Age or date of birth under 18, in text or in Age/DOB columns | Value check; raises file risk to high |
| Business / bank | GSTIN (checksum), IFSC | Reported as asked; PAN inside a GSTIN is not double-counted |
| Online identifiers | IP address (public medium, private low), IPv6, MAC, IMEI (Luhn + label), device ID, user ID | Pattern + labels; version numbers ignored |
| Photos and biometrics | Faces in images, Word/PPT pictures and PDF images; signature-like images; signed PDFs; GPS in photo EXIF; fingerprint/iris template files | OpenCV YuNet face detector (offline); image heuristics; file types/names |
| Tables | Column headers such as Name, Mobile, Aadhaar, DOB, Address, नाम, मोबाइल mark the whole column | Header inference |
| Language | Devanagari = Hindi/Marathi (scanned); Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada, Malayalam, Urdu = **flagged** "other language" | Unicode script ranges |

Devanagari digits (०-९) are normalised before matching. Each finding has a confidence (high/medium/low).

## 6. Output
Report only, no redaction. Raw values are **never** written; a masked hint (e.g. `XXXX XXXX 1234`) helps reviewers.
- `findings.csv`: one row per finding: file name, file type, path, location, PII type, category, confidence, masked hint.
- `summary.csv`: one row per file: counts by PII type, total, risk level, languages.
- `report.html`: human-readable summary for the DPO.
- `report.json`: machine-readable, used by "Send report".
- `databases.csv`: databases found, whether scanned.

## 7. UI and flow
1. Choose folders (default: user profile; "All drives" option). Choose options (OCR on/off, max file size, skip system folders).
2. **Find databases** step lists DBs with tick boxes (all tickable ones ticked).
3. **Scan**: progress bar, live counts, Stop button.
4. **Results**: table of files with counts; Open report; Send report (only if IT set a server URL in `config.json`).

CLI for tech staff: `dpdp-scanner scan <paths> --out <dir> [--no-ocr] [--include-db]`.

## 8. Architecture
- Python 3.11, Tkinter UI (built into Python, light), single-file Windows `.exe` built by GitHub Actions with PyInstaller.
- Libraries: python-docx, openpyxl, xlrd, python-pptx, pypdf, pypdfium2 (page rendering for OCR), Pillow, dbfread. All offline.
- OCR: Tesseract (eng + hin) shipped next to the exe in the "full" zip; "lite" zip has no OCR (~25 MB).
- No network calls except the optional, explicit "Send report" to the configured server.

## 9. Plan (1 week)
| Day | Work |
|---|---|
| 1 | Spec, detectors, extractors, report, GUI, CLI, tests, Windows build (this PR) |
| 2 | Test on a real PF laptop; tune false positives; golden test set |
| 3 | OCR quality on scanned Aadhaar/forms; speed on i3 |
| 4 | Central receiver and Send report hardening (token, HTTPS) |
| 5-7 | Fixes, user guide for non-tech staff, release |

## 10. Known limits
- Names without a label or honorific are found only when both first name and surname are in the built-in Indian name lists (v0.2). An optional small model (GLiNER-class, <1 GB) is a later add-on.
- 10-digit numbers can look like mobiles; context words reduce this.
- OCR on i3 is slow (~2-5 s per page); it can be turned off.
- Server databases (SQL Server, MySQL, PostgreSQL) are flagged, not scanned.
