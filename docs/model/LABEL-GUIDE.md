# Label guide: Smart check (epic E12)

Version 1 · 13 Dec 2026 · Used for the golden free-text set and for synthetic training data.

## Labels
| Label | Mark it when | Examples | Not this label |
|---|---|---|---|
| PERSON | A real person's name, including staff (ASHA, ANM, CHO, doctor) and family members | "Sunita Devi", "w/o Ramesh Kumar", "सुनीता देवी", "CHO Priya" (Priya only) | "ASHA", "Mahatma Gandhi Road", "Indira Gandhi Hospital", "Durga Puja" |
| VILLAGE_ADDRESS | A village, tola, ward, house address or PIN tied to a person | "ग्राम बड़हरिया", "Ward 7, Tola Musahari" | A district or block used as a heading ("Siwan block report") |
| FACILITY | A health facility or office name. **Not PII**; labelled so the model learns to leave it | "Sadar Hospital Siwan", "APHC Darauli", HFR codes | A person's home address |
| HEALTH | A condition, test result, care event or drug about a person | "Hb 7.2", "HRP", "referred for PPH", "खून की कमी", "IFA given" | The same term in a training slide with no person ("Anaemia: causes") |
| DESIGNATION | A role word. **Not PII** on its own | "ASHA", "ANM", "CHO", "BCM", "Sahiya" | The name after it (that is PERSON) |
| ID | Any identifier: Aadhaar, mobile, ABHA, RCH, MCTS, ASHWIN, account, PAN | "RCH ID 1234…", "9876…" | Rules already find these at about 100%; the model only confirms |

## Rules
1. Label the shortest span that is the thing itself ("Sunita Devi", not "Smt. Sunita Devi ji").
2. Health counts as personal only next to a PERSON or ID in the same line, row or paragraph. The scanner applies this rule; labellers still mark HEALTH everywhere.
3. OCR errors: label what was meant if a human can read it ("Sun1ta Dev1" = PERSON); skip unreadable text.
4. When unsure, write the case in `NOT_PII_NOTE` and add it to this guide before labelling continues.

## Privacy
- The golden set holds real text: it stays on the PF laptop (`_claude_review\golden_set\`), never in this repository, CI or a cloud service.
- Training uses synthetic or pseudonymised text only, after DPO sign-off.
