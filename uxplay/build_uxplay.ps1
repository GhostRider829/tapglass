# Builds uxplay.exe (x64) and the uxplay-bundle folder Tapglass ships. Needs internet; about 20 minutes first time.
# Everything goes under -Work (default ~\tapglass-build). Does not touch any other MSYS2 on the PC.
param([string]$Work = "$HOME\tapglass-build", [string]$Out = "$PSScriptRoot\..\uxplay-bundle")
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Work | Out-Null
$root = "$Work\msys64"
if (-not (Test-Path "$root\usr\bin\bash.exe")) {
    $exe = "$Work\msys2-installer.exe"
    Invoke-WebRequest -UseBasicParsing https://repo.msys2.org/distrib/msys2-x86_64-latest.exe -OutFile $exe
    & $exe in --confirm-command --accept-messages --root $root
}
$env:MSYSTEM = 'UCRT64'; $env:CHERE_INVOKING = '1'; $env:HOME = "$Work\home"
New-Item -ItemType Directory -Force $env:HOME | Out-Null
$sh = "$root\usr\bin\bash.exe"
& $sh -lc 'pacman-key --init; pacman-key --populate msys2; pacman -Syuu --noconfirm'
& $sh -lc 'pacman -S --noconfirm --needed git mingw-w64-ucrt-x86_64-{cmake,ninja,gcc,pkgconf,libplist,openssl,gstreamer,gst-plugins-base,gst-plugins-good,gst-plugins-bad,gst-libav}'
Copy-Item "$PSScriptRoot\build_uxplay.sh", "$PSScriptRoot\make_bundle.sh" $env:HOME -Force
& $sh -lc 'bash ~/build_uxplay.sh'
& $sh -lc "bash ~/make_bundle.sh '$((Resolve-Path (Split-Path $Out -Parent)).Path.Replace('\','/'))/uxplay-bundle'"
