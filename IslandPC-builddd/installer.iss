[Setup]
AppName=IslandPC
AppVersion=1.0.0
DefaultDirName={autopf}\IslandPC
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=IslandPC-Setup
UninstallDisplayIcon={app}\IslandPC.exe
Compression=lzma2
SolidCompression=yes

[Files]
Source: "dist\IslandPC\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le bureau"; Flags: unchecked

[Icons]
Name: "{autoprograms}\IslandPC"; Filename: "{app}\IslandPC.exe"
Name: "{autodesktop}\IslandPC"; Filename: "{app}\IslandPC.exe"; Tasks: desktopicon

[Registry]
; removes the "Start with Windows" entry on uninstall
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "IslandPC"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\IslandPC.exe"; Description: "Lancer IslandPC"; Flags: nowait postinstall skipifsilent
