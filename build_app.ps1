# Source to dist\Tapglass Setup.exe. Needs an x64 Python (uv or plain python) and Inno Setup 6 (winget install JRSoftware.InnoSetup).
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "${env:ProgramFiles}\Inno Setup 6\ISCC.exe" |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 is missing: winget install JRSoftware.InnoSetup' }
$py = '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    if ($uv) { & $uv venv -q --python cpython-3.12-windows-x86_64 .venv } else { python -m venv .venv }
}
if ($uv) { & $uv pip install -q --python $py -r app\requirements.txt pyinstaller }
else { & $py -m pip install -q -r app\requirements.txt pyinstaller }
if ($LASTEXITCODE) { throw 'Getting the parts failed' }
& $py -m PyInstaller --noconfirm --log-level WARN tapglass.spec
if ($LASTEXITCODE) { throw 'PyInstaller failed' }
& $iscc /Qp installer.iss
if ($LASTEXITCODE) { throw 'Inno Setup failed' }
Get-Item 'dist\Tapglass Setup.exe' | Select-Object Name, Length
