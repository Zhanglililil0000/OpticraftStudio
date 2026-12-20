; Inno Setup 6 installer script for OpticraftStudio
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "OpticraftStudio"
#define AppDisplayName "Opticraft Studio"
#define AppExeName "OpticraftStudio.exe"
#define AppPublisher "Westlake CraftStudio"
#define RepoRoot ".."

[Setup]
AppId={{C47E2A91-3B60-4E85-9A1F-72D8C1E0F412}
AppName={#AppDisplayName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppDisplayName}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#RepoRoot}\release
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
SetupIconFile={#RepoRoot}\build\{#AppName}.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "{#RepoRoot}\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\.opticraft"; ValueType: string; ValueName: ""; ValueData: "OpticraftStudio.Project"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\OpticraftStudio.Project"; ValueType: string; ValueName: ""; ValueData: "Opticraft Studio Project"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\OpticraftStudio.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExeName},0"
Root: HKCU; Subkey: "Software\Classes\OpticraftStudio.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppDisplayName}"; Flags: nowait postinstall skipifsilent
