# Construit OpenToolbox pour Windows : dist\OpenToolbox\OpenToolbox.exe + dist\OpenToolbox-windows.zip
# À lancer dans PowerShell, sur Windows, avec Python 3.10+ installé (winget install Python.Python.3.12).
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1            (sans FFmpeg intégré)
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1 -WithFFmpeg (télécharge et intègre FFmpeg)
param([switch]$WithFFmpeg)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { py -3 -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -e ".[build,heic]"
.\.venv\Scripts\pyinstaller --noconfirm --clean opentoolbox.spec
if ($WithFFmpeg) {
  $tmp = Join-Path $env:TEMP "otb-ffmpeg"
  New-Item -ItemType Directory -Force $tmp | Out-Null
  Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile "$tmp\ff.zip"
  Expand-Archive "$tmp\ff.zip" -DestinationPath $tmp -Force
  $bin = Get-ChildItem $tmp -Recurse -Filter ffmpeg.exe | Select-Object -First 1
  New-Item -ItemType Directory -Force dist\OpenToolbox\bin | Out-Null
  Copy-Item $bin.FullName, (Join-Path $bin.DirectoryName "ffprobe.exe") dist\OpenToolbox\bin\
}
Compress-Archive -Path dist\OpenToolbox -DestinationPath dist\OpenToolbox-windows.zip -Force
Write-Host "OK : dist\OpenToolbox\OpenToolbox.exe"
