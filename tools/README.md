# Tools for Smart check (epic E12)

- `synth.py`: synthetic labelled sentences from templates and fake values (S12.6). No PF data. `python tools/synth.py --n 20000 --out synth.jsonl [--villages lgd.csv]`
- `bakeoff.py`: scores the rules and candidate models on the human-labelled golden sheet (S12.5). Runs on the PF laptop only; prints counts, never text. `python tools/bakeoff.py golden_freetext_v1.xlsx --out bakeoff.csv`

Shared detector vectors for the scanner and the Paste Guard extension: `tests/vectors/pii_vectors.json` (S13.4).
