# Data-source and licence register (epic E12)

Version 1 · 13 Dec 2026 · Licences to be confirmed before each item ships (status column).

| Source | Gives | Label | Ships in exe? | Licence / status |
|---|---|---|---|---|
| LGD (Local Government Directory) | Villages, panchayats, blocks, districts (English, Hindi) | VILLAGE_ADDRESS | Trimmed list, if small | Government open data; confirm terms |
| NIN / HFR facility registries | Facility names and codes | FACILITY (not PII) | Trimmed list | Government data; confirm terms |
| Naamapadam (AI4Bharat) | Labelled Indian names in 11 languages | PERSON | No (training only) | Open dataset; confirm licence |
| names.py (this repo) | Indian first names and surnames | PERSON | Yes (already) | Ours |
| ICD-10 / ICD-11 (WHO) | Conditions and diagnoses | HEALTH | Common-term subset | ICD-11 free to use with attribution, no derivatives; check ICD-10 |
| SNOMED CT (via NRCeS, C-DAC Pune) | Findings, procedures, body sites | HEALTH | **No** (training only) | India is a member; free affiliate licence; no redistribution |
| LOINC | Lab tests (Hb, HBsAg, VDRL, sugar) | HEALTH | Common-term subset | Free with registration and attribution |
| HMIS / RCH portal / MCP card fields | Programme field words | HEALTH, ID | Yes | Public programme documents |
| NLEM, Jan Aushadhi lists | Drug names | HEALTH | Subset | Government lists; confirm terms |
| Hindi/Hinglish field-term list | Everyday care words ("खून की कमी", "BP high") | HEALTH | Yes | Ours; reviewed by field staff |
| ABDM FHIR R4 profiles (NRCeS) | Label schema and document types for templates | all | No | Public specification |
| IndicXlit (AI4Bharat) | Script and spelling variants | PERSON, VILLAGE | No (tool) | Open source; confirm licence |
| Candidate models: indic-pii-redactor-small, IndicNER, GLiNER multi PII | Base model | all | One, after bake-off | Apache-2.0 / check each |

Rule: a source marked "No" is used only to make training data on a machine we control; it is never bundled or published.
