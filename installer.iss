[Setup]
AppName=Thesis Book Renamer
AppVersion=1.1.0
DefaultDirName={localappdata}\Programs\ThesisBookRenamer
DefaultGroupName=Thesis Book Renamer
SetupIconFile=D:\ThesisBookRenamer\src\desktop\app.ico
Uninstallable=yes
UninstallDisplayName=Thesis Book Renamer
UninstallDisplayIcon={app}\ThesisBookRenamer.Desktop.exe
OutputDir=D:\ThesisBookRenamer\dist
OutputBaseFilename=ThesisBookRenamer-Setup-v1.1.0
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern

[Files]
Source: "D:\ThesisBookRenamer\dist\ThesisBookRenamer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Thesis Book Renamer"; Filename: "{app}\ThesisBookRenamer.Desktop.exe"
Name: "{group}\Uninstall Thesis Book Renamer"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Thesis Book Renamer"; Filename: "{app}\ThesisBookRenamer.Desktop.exe"

[Run]
Filename: "{app}\ThesisBookRenamer.Desktop.exe"; Description: "Launch Thesis Book Renamer"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\.env"
Type: filesandordirs; Name: "{app}\src"

