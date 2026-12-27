# Construit OpenToolbox pour Windows : dist\OpenToolbox\OpenToolbox.exe + dist\OpenToolbox-windows.zip
# À lancer dans PowerShell, sur Windows, avec Python 3.12+ installé (winget install Python.Python.3.12).
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1            (sans FFmpeg intégré)
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1 -WithFFmpeg (intègre FFmpeg, 7-Zip, l'OCR, LibreOffice et les modèles d'IA)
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
if ($LASTEXITCODE -ne 0) { throw "environnement Python" }
.\.venv\Scripts\python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "mise à jour de pip" }
# versions et empreintes figées (requirements.lock) : même résultat à chaque construction
.\.venv\Scripts\pip install --require-hashes -r requirements.lock
if ($LASTEXITCODE -ne 0) { throw "dépendances" }
.\.venv\Scripts\pip install --no-deps --no-build-isolation -e .
if ($LASTEXITCODE -ne 0) { throw "installation d'OpenToolbox" }
.\.venv\Scripts\pyinstaller --noconfirm --clean opentoolbox.spec
if ($LASTEXITCODE -ne 0) { throw "construction PyInstaller" }
if ($WithFFmpeg) {
  # intègre tous les composants (téléchargements vérifiés par empreinte SHA-256)
  .\.venv\Scripts\python packaging\vendor.py dist\OpenToolbox
  if ($LASTEXITCODE -ne 0) { throw "échec de l'intégration des composants" }
}
.\.venv\Scripts\python packaging\licenses.py dist\OpenToolbox  # licences des logiciels tiers
if ($LASTEXITCODE -ne 0) { throw "licences" }
if ($WithFFmpeg) {
  # archive complète + application seule (mises à jour légères) + inventaire des composants (refusées au-delà de
  # 2 Go, limite de GitHub) ; sans composants, archive légère de développement
  .\.venv\Scripts\python packaging\release_files.py dist\OpenToolbox OpenToolbox-windows
  if ($LASTEXITCODE -ne 0) { throw "archives" }
} else { Compress-Archive -Path dist\OpenToolbox -DestinationPath dist\OpenToolbox-windows.zip -Force }
Write-Host "OK : dist\OpenToolbox\OpenToolbox.exe"
