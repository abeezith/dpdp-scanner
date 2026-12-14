; PF Desktop Tools: one Setup, tick the tools you want.
; Built by .github/workflows/build-suite.yml (iscc /DScannerVer=.. /DAutoFilerVer=..)
#ifndef SuiteVer
  #define SuiteVer "1.1.0"
#endif
#ifndef ScannerVer
  #define ScannerVer "0.0.0"
#endif
#ifndef AutoFilerVer
  #define AutoFilerVer "0.0.0"
#endif
#define Stage "stage"

[Setup]
AppId={{7B1E4C1A-2F0D-4E6B-9C1E-PFDESKTOPTOOLS}
AppName=PF Desktop Tools
AppVersion={#SuiteVer}
AppPublisher=Piramal Foundation (internal)
DefaultDirName={autopf}\PF Desktop Tools
DefaultGroupName=PF Desktop Tools
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=out
OutputBaseFilename=PF-Desktop-Tools-Setup-{#SuiteVer}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\PF-Desktop-Tools.exe
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Types]
Name: "full"; Description: "All tools"
Name: "scanner"; Description: "DPDP PII Scanner only"
Name: "custom"; Description: "Choose tools"; Flags: iscustom

[Components]
Name: "launcher"; Description: "PF Desktop Tools home (always)"; Types: full scanner custom; Flags: fixed
Name: "scanner"; Description: "DPDP PII Scanner v{#ScannerVer}"; Types: full scanner
Name: "scanner\ocr"; Description: "Read scanned PDFs and photos (Hindi + English OCR, about 60 MB)"; Types: full scanner
#if DirExists(Stage + "\smartcheck")
Name: "scanner\smartcheck"; Description: "Smart check: AI name finder for free text (larger download)"; Types: full
#endif
Name: "autofiler"; Description: "AutoFiler v{#AutoFilerVer}: file downloads into project folders"; Types: full
Name: "cleanup"; Description: "PF Cleanup v{#AutoFilerVer}: find temp files, old installers, duplicates (moves to a bin, never deletes)"; Types: full

[InstallDelete]
; unticking a tool on a later run removes it
Type: filesandordirs; Name: "{app}\tools\dpdp-scanner"; Components: not scanner
Type: filesandordirs; Name: "{app}\tools\dpdp-scanner\tesseract"; Components: not scanner\ocr
Type: filesandordirs; Name: "{app}\tools\autofiler"; Components: not autofiler
Type: filesandordirs; Name: "{app}\tools\cleanup"; Components: not cleanup
Type: files; Name: "{app}\tools\cleanup\*.exe"; Components: cleanup
; old tool versions are replaced
Type: files; Name: "{app}\tools\dpdp-scanner\DPDP-Scanner-v*.exe"; Components: scanner
Type: files; Name: "{app}\tools\dpdp-scanner\dpdp-scan-v*.exe"; Components: scanner
Type: files; Name: "{app}\tools\autofiler\*.exe"; Components: autofiler

[Files]
Source: "{#Stage}\launcher\*"; DestDir: "{app}"; Components: launcher; Flags: ignoreversion recursesubdirs
Source: "{#Stage}\dpdp-scanner\*"; DestDir: "{app}\tools\dpdp-scanner"; Components: scanner; Flags: ignoreversion recursesubdirs
Source: "{#Stage}\ocr\*"; DestDir: "{app}\tools\dpdp-scanner\tesseract"; Components: scanner\ocr; Flags: ignoreversion recursesubdirs
#if DirExists(Stage + "\smartcheck")
Source: "{#Stage}\smartcheck\*"; DestDir: "{app}\tools\dpdp-scanner\models\smartcheck"; Components: scanner\smartcheck; Flags: ignoreversion recursesubdirs
#endif
Source: "{#Stage}\autofiler\*"; DestDir: "{app}\tools\autofiler"; Components: autofiler; Flags: ignoreversion recursesubdirs
Source: "{#Stage}\cleanup\*"; DestDir: "{app}\tools\cleanup"; Components: cleanup; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\PF Desktop Tools"; Filename: "{app}\PF-Desktop-Tools.exe"
Name: "{autodesktop}\PF Desktop Tools"; Filename: "{app}\PF-Desktop-Tools.exe"; Tasks: desktopicon
Name: "{autoprograms}\PF Desktop Tools\DPDP PII Scanner"; Filename: "{app}\tools\dpdp-scanner\DPDP-Scanner-v{#ScannerVer}.exe"; Components: scanner
Name: "{autoprograms}\PF Desktop Tools\AutoFiler"; Filename: "{app}\tools\autofiler\AutoFiler-v{#AutoFilerVer}.exe"; Components: autofiler
Name: "{autoprograms}\PF Desktop Tools\PF Cleanup"; Filename: "{app}\tools\cleanup\PF-Cleanup-v{#AutoFilerVer}.exe"; Components: cleanup

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\PF-Desktop-Tools.exe"; Description: "Open PF Desktop Tools"; Flags: nowait postinstall skipifsilent
