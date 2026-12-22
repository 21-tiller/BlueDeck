; Inno Setup recipe. Installs for the current user only, so it never asks for an administrator.
#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{6B0B0C5E-5C0B-4F39-9D8B-6F6B6C1B7A52}
AppName=BlueDeck
AppVersion={#Version}
AppPublisher=BlueDeck contributors
DefaultDirName={localappdata}\Programs\BlueDeck
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=BlueDeck-{#Version}-setup
SetupIconFile=..\src\bluedeck\web\icon.ico
UninstallDisplayIcon={app}\BlueDeck.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
CloseApplications=force
WizardStyle=modern

[Files]
Source: "..\dist\BlueDeck\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{userprograms}\BlueDeck"; Filename: "{app}\BlueDeck.exe"
Name: "{userdesktop}\BlueDeck"; Filename: "{app}\BlueDeck.exe"; Tasks: desktopicon

[Tasks]
Name: desktopicon; Description: "Add a desktop icon"

[Run]
Filename: "{app}\BlueDeck.exe"; Description: "Open BlueDeck"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im BlueDeck.exe"; Flags: runhidden; RunOnceId: "stop"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "BlueDeck"; Flags: uninsdeletevalue dontcreatekey

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\BlueDeck"
