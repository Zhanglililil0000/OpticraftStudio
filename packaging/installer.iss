; Inno Setup 6 installer script for OpticraftStudio
#ifndef AppVersion
  #define AppVersion "0.2.0"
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
Uninstallable=not ExtractOnly

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "{#RepoRoot}\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"; Check: not ExtractOnly
Name: "{autodesktop}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon; Check: not ExtractOnly

Name: "{autoprograms}\OpticraftStudio DLC Editor"; Filename: "{app}\OpticraftDLCEditor.exe"; Check: not ExtractOnly
Name: "{autoprograms}\OpticraftStudio Examples"; Filename: "{app}\Test"; Check: not ExtractOnly
Name: "{autoprograms}\OpticraftStudio Quick Start"; Filename: "{app}\Getting-Started.txt"; Check: not ExtractOnly
Name: "{autodesktop}\OpticraftStudio DLC Editor"; Filename: "{app}\OpticraftDLCEditor.exe"; Tasks: desktopicon; Check: not ExtractOnly

[Registry]
Root: HKCU; Subkey: "Software\Classes\.opticraft"; ValueType: string; ValueName: ""; ValueData: "OpticraftStudio.Project"; Flags: uninsdeletevalue; Check: not ExtractOnly
Root: HKCU; Subkey: "Software\Classes\OpticraftStudio.Project"; ValueType: string; ValueName: ""; ValueData: "Opticraft Studio Project"; Flags: uninsdeletekey; Check: not ExtractOnly
Root: HKCU; Subkey: "Software\Classes\OpticraftStudio.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExeName},0"; Check: not ExtractOnly
Root: HKCU; Subkey: "Software\Classes\OpticraftStudio.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""; Check: not ExtractOnly

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppDisplayName}"; Flags: nowait postinstall skipifsilent; Check: not ExtractOnly

[Code]
function ExtractOnly: Boolean;
begin
  Result := ExpandConstant('{param:EXTRACTONLY|0}') = '1';
end;
