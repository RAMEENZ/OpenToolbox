# Construit OpenToolbox pour Windows : dist\OpenToolbox\OpenToolbox.exe + dist\OpenToolbox-windows.zip
# À lancer dans PowerShell, sur Windows, avec Python 3.10+ installé (winget install Python.Python.3.12).
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1            (sans FFmpeg intégré)
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1 -WithFFmpeg (intègre FFmpeg, 7-Zip et l'OCR)
param([switch]$WithFFmpeg)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
  # GitHub Actions : le Python installé par setup-python ; sinon Python 3.12 (les moteurs d'IA n'existent pas
  # forcément pour la toute dernière version de Python), à défaut le Python 3 par défaut
  if ($env:pythonLocation) { & (Join-Path $env:pythonLocation "python.exe") -m venv .venv }
  else { py -3.12 -m venv .venv; if ($LASTEXITCODE -ne 0) { py -3 -m venv .venv } }
}
.\.venv\Scripts\python --version
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -e ".[build,heic]"
.\.venv\Scripts\pyinstaller --noconfirm --clean opentoolbox.spec
if ($WithFFmpeg) {
  # intègre FFmpeg, 7-Zip et l'OCR français/anglais
  .\.venv\Scripts\python packaging\vendor.py dist\OpenToolbox
  if ($LASTEXITCODE -ne 0) { throw "échec de l'intégration des composants" }
}
Compress-Archive -Path dist\OpenToolbox -DestinationPath dist\OpenToolbox-windows.zip -Force
Write-Host "OK : dist\OpenToolbox\OpenToolbox.exe"
