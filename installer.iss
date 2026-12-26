; Builds dist\Tapglass Setup.exe. Run it through build_app.ps1.
; No admin rights: installs for the current user, with a Start menu entry and an uninstaller.
#define Version Trim(FileRead(FileOpen("VERSION")))

[Setup]
AppId={{6E0B7F1C-52C5-4C0D-9A5E-7A1F6C2B9D41}
AppName=Tapglass
AppVersion={#Version}
AppVerName=Tapglass {#Version}
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\Tapglass
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0.19041
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=app\tapglass.ico
UninstallDisplayIcon={app}\Tapglass.exe
UninstallDisplayName=Tapglass
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir=dist
OutputBaseFilename=Tapglass Setup
AppMutex=Local\TapglassApp
CloseApplications=no

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Tapglass\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE-Tapglass-GPLv3.txt"; Flags: ignoreversion
Source: "THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "app\harness\LICENSE-phone-harness-MIT.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Tapglass"; Filename: "{app}\Tapglass.exe"; AppUserModelID: "Tapglass.App"
Name: "{userdesktop}\Tapglass"; Filename: "{app}\Tapglass.exe"; AppUserModelID: "Tapglass.App"

[Run]
Filename: "{app}\Tapglass.exe"; Description: "Open Tapglass"; Flags: nowait postinstall skipifsilent
