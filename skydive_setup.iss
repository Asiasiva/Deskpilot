[Setup]
AppName=DeskPilot
AppVersion=1.0
AppPublisher=Siva
DefaultDirName={autopf}\DeskPilot
DefaultGroupName=DeskPilot
OutputDir=F:\skydive1\installer
OutputBaseFilename=DeskPilot_Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\DeskPilot.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "F:\skydive1\dist\DeskPilot.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "F:\skydive1\model\*"; DestDir: "{app}\model"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\DeskPilot"; Filename: "{app}\DeskPilot.exe"
Name: "{autodesktop}\DeskPilot"; Filename: "{app}\DeskPilot.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DeskPilot.exe"; Description: "Launch DeskPilot"; Flags: nowait postinstall skipifsilent