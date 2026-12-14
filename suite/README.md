# PF Desktop Tools

One Setup file. Tick the tools you want: DPDP PII Scanner (optional Hindi + English OCR pack,
later Smart check), AutoFiler. Setup installs per user (no admin needed) and adds one Start-menu app
whose home screen opens each installed tool. Run Setup again to add or remove a tool.

Each tool stays its own program in `tools\<id>\` with its own settings and version, so the scanner
and AutoFiler release on their own schedule. Built by `.github/workflows/build-suite.yml`.
