# Smart check roadmap (epic E12)

One-week sprints, Monday to Sunday. Full stories, acceptance criteria and tests: the BRD/PRD/backlog page (section "Small-model plan").

| Sprint | Dates | Goal | Stories | Exit criteria |
|---|---|---|---|---|
| S0 | 14–20 Dec 2026 | Label rules and test set ready | S12.1, S12.2, S12.10 | LABEL-GUIDE, DATA-SOURCES committed; 300–500 line sheet on the laptop; DPO asked |
| S1 | 21–27 Dec | Vocabulary in the rules (v0.6.6); golden set labelled | S12.3, S12.4, S12.2 | Build green; benchmark 100%; laptop recall not lower |
| S2 | 28 Dec–3 Jan 2027 | Base model chosen on evidence | S12.5 | Bake-off table and decision |
| S3 | 4–10 Jan | Synthetic training data | S12.6 | 10–20k lines; QA ≥ 98% |
| S4 | 11–17 Jan | Trained, 8-bit ONNX model | S12.7 | Names recall ≥ 90%, precision ≥ 95%; ≤ 250 MB |
| S5 | 18–24 Jan | Smart check (beta) in the app | S12.8, S12.10 | Zip < 600 MB; < 1 s/page on i3; laptop accuracy report |
| S6 | 25–31 Jan (if needed) | Ultra-small option | S12.9 | ≤ 120 MB; ≥ 2× faster |

## Paste Guard mode (epic E13, after Smart check)
Decided 14 Dec 2026: Paste Guard becomes a scanner mode. Paste, redact with placeholders, restore; in memory only, no files written.

| Sprint | Dates | Goal | Stories | Exit criteria |
|---|---|---|---|---|
| P1 | 1–7 Feb 2027 | Redact and restore | S13.1, S13.2 | Engine ported; paste tab; tolerant restore |
| P2 | 8–14 Feb | Memory-only proof, shared tests | S13.3, S13.4 | CI proves no file/log/network; vectors.json passes in Python and JS |
| P3 | 15–21 Feb | Beta | S13.5, S13.6 | Smart check on pasted text; 3–5 staff try it |
