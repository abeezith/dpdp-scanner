# DPDP PII Scanner: user guide

The scanner finds personal data on this laptop and lists **where** it is. It works without internet and never copies, changes or deletes your files. The report hides the actual values (for example `XXXXXXXX0124`).

## Run it
1. Unzip the folder anywhere (for example `C:\DPDP-Scanner`). Keep the `tesseract` folder next to the program if you have the full version; it reads images and scanned PDFs.
2. Double-click **DPDP-Scanner-v<version>.exe** (for example DPDP-Scanner-v0.6.3.exe). If Windows SmartScreen warns, choose *More info → Run anyway* (the program is not code-signed yet).
3. **What to scan**: your user folder is already listed. Use *Add folder…* or *All drives* to change it.
4. **Scan type** (under Options): **Full** lists every PII item and where it is. **Quick** only finds *which files* hold PII: it stops reading each file at the first PII it finds, so it is faster on big sheets, slides and scanned PDFs, but counts and locations in the report are incomplete. Files without PII are still read fully.
5. Press **Start scan**. You can keep working; press *Stop* any time (a report of what was scanned is still saved).
6. When it finishes, open the **Databases** tab. Databases found on the laptop are listed there first. Tick the ones to scan and press **Scan selected databases**.
7. Press **Open report**. The report is also saved in `Documents\DPDP_Scans\DPDP_Scan_<laptop>_<time>\`:
   - `report.html`: summary to read
   - `findings.csv`: one row per finding (file, type, path, location, PII type)
   - `summary.csv`: one row per file with counts by PII type
   - `databases.csv`: databases found
   - `report.json`: for the central server
8. If IT has set it up, press **Send report to central server**.

## Command line (tech staff)
```
dpdp-scan scan                         # your user folder
dpdp-scan scan D:\Data E:\ --include-db
dpdp-scan scan --all-drives --no-ocr --out D:\reports
dpdp-scan scan D:\Data --quick           # only which files hold PII (faster)
dpdp-scan scan --send                  # also send to server_url
```

## Settings for IT (`config.json` next to the exe)
Copy `config.example.json` to `config.json` and set:
- `server_url`: where "Send report" posts `report.json` (leave empty to hide the button)
- `server_token`: shared secret, sent as `Authorization: Bearer …`
- `output_dir`, `ocr`, `max_file_mb`, `include_appdata`

A reference receiver is in `server/receiver.py` in the source repository.

## How long does it take?
Not yet measured on an i3 laptop. On a test machine, 1,500 text files took 11 seconds with OCR off; Word, Excel and PDF files are slower. OCR adds 2-5 seconds per image or scanned page; switch it off for a first quick pass.
