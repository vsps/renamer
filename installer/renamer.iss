; Inno Setup script for a per-user Windows installer (no admin/UAC).
; Built by .github/workflows/release.yml from the PyInstaller onedir
; output in dist\Renamer. Installs to %LOCALAPPDATA%\Programs\Renamer
; with a Start Menu shortcut and an entry in Apps & features.
;   iscc /DAppVersion=1.0.0 installer\renamer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E1B7C52-3F0A-4C9E-9B7D-2A6F4E8D1C35}
AppName=Renamer
AppVersion={#AppVersion}
AppPublisher=vsps
AppPublisherURL=https://github.com/vsps/renamer
DefaultDirName={autopf}\Renamer
DefaultGroupName=Renamer
DisableProgramGroupPage=yes
; Per-user install: never asks for admin, {autopf} = %LOCALAPPDATA%\Programs
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=Renamer-windows-x64-setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Renamer.exe
UninstallDisplayName=Renamer

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\Renamer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Renamer"; Filename: "{app}\Renamer.exe"
Name: "{autodesktop}\Renamer"; Filename: "{app}\Renamer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Renamer.exe"; Description: "{cm:LaunchProgram,Renamer}"; Flags: nowait postinstall skipifsilent
