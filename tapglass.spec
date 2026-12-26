# Builds dist/Tapglass/Tapglass.exe. Run it through build_app.ps1. Needs uxplay-bundle\ (see uxplay/build_uxplay.ps1).
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

VERSION = Path("VERSION").read_text().strip()
four = tuple(int(n) for n in (VERSION + ".0").split("."))
info = VSVersionInfo(ffi=FixedFileInfo(filevers=four, prodvers=four), kids=[
    StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in {
        "FileDescription": "Tapglass", "ProductName": "Tapglass", "InternalName": "Tapglass",
        "OriginalFilename": "Tapglass.exe", "FileVersion": VERSION, "ProductVersion": VERSION}.items()])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])])])

bundle = Path("uxplay-bundle")
if not (bundle / "uxplay.exe").is_file():
    raise SystemExit("uxplay-bundle\\uxplay.exe is missing: run uxplay\\build_uxplay.ps1 first")

a = Analysis(["app/tapglass.py"], pathex=["app", "app/harness"],
             datas=[("app/ui.html", "."), ("app/tapglass.ico", "."), (str(bundle), "uxplay"),
                    ("app/harness/LICENSE-phone-harness-MIT.txt", "harness")],
             hiddenimports=["receiver_host", "uxplay_feed", "rtp", "sound", "screen", "reports", "digitizer",
                            "gestures", "windows_ble", "phone_ops", "tool_access", "live", "navigation"]
             + collect_submodules("winrt"),
             excludes=["tkinter"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Tapglass", icon="app/tapglass.ico", version=info,
          console=False, upx=False)
COLLECT(exe, a.binaries, a.datas, name="Tapglass", upx=False)
