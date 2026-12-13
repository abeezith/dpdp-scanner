# Request for DPO sign-off: training data for the scanner's Smart check model

To: Data Protection Officer · From: Product owner, DPDP PII Scanner · Date: 14 Dec 2026 · Needed by: 3 Jan 2027 (before Sprint 3)

## What we plan
The DPDP PII Scanner (offline Windows tool, report-only) will add an optional small model ("Smart check", about 150–250 MB) that finds names, villages and care details in letters, notes and scanned text. It runs only on the laptop and sends nothing out.

## What we ask you to approve
Please tick one option for the **training data**:

- [ ] **A. Synthetic only (recommended).** Training text is generated from public lists (LGD villages, NIN facilities, open name datasets, ICD/LOINC terms) and made-up values. No PF personal data is used for training.
- [ ] **B. Synthetic + pseudonymised PF text.** As A, plus PF free text in which every real name, number, village and ID is replaced by a fake one before training. The real text never leaves PF devices; the pseudonymised file is encrypted and deleted after training.
- [ ] **C. Not approved.** The model is not trained; the scanner keeps its rules only.

And please confirm the **test set** handling:

- [ ] A person at PF labels about 455 real free-text lines from one programme folder, on a PF laptop, to measure accuracy. The file stays on that laptop, is never used for training, never enters the code repository or any cloud service, and is deleted when the project ends.

## Safeguards already in place
- Reports never contain raw values (masked hints only); the tool never changes or copies files.
- Nothing is sent anywhere except an explicit "Send report" to a PF server.
- Training-only vocabularies (e.g. SNOMED CT) are not bundled in the app; licences are tracked in docs/model/DATA-SOURCES.md.
- A model card will state data sources, what the model detects, its scores and its limits.

## Why it matters under DPDP
Training a model on personal data is a new purpose beyond why programme data was collected (s.4–6), and models can memorise names. Options A and B avoid both.

Signature / date: ____________________
