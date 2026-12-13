# Pilot kit (v0.5)

For the IT team running the first pilot on 5 laptops. Plan about 1 hour per laptop, most of it waiting.

## 1. Pick the laptops

| # | Why | Example |
|---|-----|---------|
| 1 | Oldest i3 in use (speed check) | i3, 4–8 GB RAM, HDD if possible |
| 2 | Programme staff with many Excel registers | district coordinator |
| 3 | Someone who works in Hindi | field or block staff |
| 4 | HR or finance (IDs, bank details) | admin / accounts |
| 5 | A laptop with a local database or app data | MIS or data team |

Tell each user beforehand: the tool only reads files, changes nothing, sends nothing unless IT presses **Send**, and the report never shows full values.

## 2. On each laptop

1. Copy the **full** zip (with OCR) to the laptop, unzip it anywhere (no install, no admin rights).
2. Open a command prompt in that folder and run:
   ```
   dpdp-scan-v<version>.exe selftest
   dpdp-scan-v<version>.exe benchmark
   ```
   `benchmark` makes 300 fake files, scans them and writes `DPDP_Benchmark_<time>\benchmark.html` in Documents\DPDP_Scans. Note **files per minute**, **recall** and **precision**.
3. Double-click **DPDP-Scanner-v<version>.exe** (for example DPDP-Scanner-v0.6.3.exe). Keep the user folder; leave OCR on. Note the time and press **Start scan**.
4. When it finishes, open the **Databases** tab, keep the ticks, press **Scan selected databases**.
5. Note the end time. Open the report; the **Scan speed** section at the bottom has the numbers.
6. With the user, open 10 files from the list (pick a mix of high, medium and low risk) and mark each finding right or wrong in the feedback sheet. Then ask the user to name 2–3 files they know hold personal data and check they are listed.
7. Copy the report folder (Documents\DPDP_Scans\DPDP_Scan_…) to the pilot share. It holds no full values.

## 3. Checklist per laptop

- [ ] selftest shows `faces: yes` and `ocr: yes`
- [ ] benchmark done; recall and precision noted
- [ ] full scan finished without the app closing
- [ ] databases listed and scanned (or none found)
- [ ] 10 files reviewed with the user
- [ ] known personal-data files checked
- [ ] report folder copied
- [ ] feedback sheet filled

## 4. Feedback sheet

Use `docs/pilot-feedback.csv` (opens in Excel). One row per laptop for the summary, one row per reviewed finding.

## 5. What we decide after the pilot

- Speed on i3 is acceptable? (target: a typical user folder in under 45 minutes with OCR off)
- Which false alarms or misses to fix first
- Whether OCR should be on by default
- Go / no-go for v0.6 (suggested fixes and risk score)
