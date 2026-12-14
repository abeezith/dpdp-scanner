# Builds the scanner's GUI and CLI executables. Shared by build-windows.yml and the suite installer
# workflow (build-suite.yml), so PyInstaller flags live in one place.
# Usage (repo root):  ./scripts/build_exe.ps1 [-Version 0.6.6] [-Dist dist]
param(
  [string]$Version = "",
  [string]$Dist = "dist"
)
$ErrorActionPreference = "Stop"
if (-not $Version) { $Version = (python -c "import dpdp_scanner; print(dpdp_scanner.__version__)").Trim() }
$common = @("--noconfirm", "--onefile", "--distpath", $Dist, "--collect-data", "docx", "--collect-data", "pptx",
            "--add-data", "dpdp_scanner/models;dpdp_scanner/models")
pyinstaller @common --windowed --name "DPDP-Scanner-v$Version" --collect-data sv_ttk --collect-all webview `
  --add-data "dpdp_scanner/ui;dpdp_scanner/ui" run_gui.py
if ($LASTEXITCODE -ne 0) { throw "GUI build failed" }
pyinstaller @common --console --name "dpdp-scan-v$Version" run_cli.py
if ($LASTEXITCODE -ne 0) { throw "CLI build failed" }
Write-Output "built $Dist/DPDP-Scanner-v$Version.exe and $Dist/dpdp-scan-v$Version.exe"
