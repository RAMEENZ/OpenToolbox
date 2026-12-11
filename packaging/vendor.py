"""Intègre tous les composants dans une version compilée, pour un téléchargement unique qui fonctionne hors ligne :
FFmpeg, 7-Zip, l'OCR (28 langues), LibreOffice et les modèles d'IA inclus.

    python packaging/vendor.py dist/OpenToolbox                              (Windows, Linux)
    python packaging/vendor.py dist/OpenToolbox.app                          (macOS)

Réutilise les installateurs de l'application (opentoolbox/components.py, ai_models.py), qui vérifient l'empreinte
SHA-256 de chaque fichier téléchargé, dans un dossier temporaire ; puis copie le résultat dans <dist>/bin, lib,
tessdata, libreoffice et models, où OpenToolbox les cherche en premier.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

dist = Path(sys.argv[1]).resolve()
if dist.suffix == ".app":  # macOS : les composants vont dans Contents/Resources
    dist = dist / "Contents" / "Resources"
tmp = Path(tempfile.mkdtemp(prefix="otb-vendor-"))
os.environ["OPENTOOLBOX_DATA_DIR"] = str(tmp / "OpenToolbox")  # dossier de données isolé, sur tous les systèmes
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox import components  # noqa: E402
from opentoolbox.ai_models import BUNDLED, MODELS  # noqa: E402
from opentoolbox.core import Job  # noqa: E402
from opentoolbox.tools.pdf.ocr import LANG_NAMES  # noqa: E402

job = Job(lambda j: None)
job.logged.connect(lambda m: print(m, flush=True))


def size(p: Path) -> str:
    n = sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size
    return f"{n / 2**20:.0f} Mo"


components.install_ffmpeg(job)
components.install_7zip(job)
components.prepare_tessdata(job, sorted(LANG_NAMES))
for sub in ("bin", "lib", "tessdata"):  # lib : bibliothèques de FFmpeg sous Linux
    src = components.data_dir() / sub
    if not src.is_dir():
        continue
    dst = dist / sub
    dst.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        shutil.copy2(f, dst / f.name)
    print(f"+ {sub}/ ({size(dst)})", flush=True)

components.install_libreoffice(job)
lo = components.libreoffice_dir()
# inutiles aux conversions sans fenêtre : aide, dictionnaires d'orthographe (≈ 460 Mo), thèmes d'icônes
for junk in list(lo.rglob("help")) + list(lo.rglob("extensions/dict-*")):  # share/… ou Contents/Resources/…
    shutil.rmtree(junk, ignore_errors=True)
for icons in lo.rglob("config/images_*.zip"):
    if icons.name != "images_colibre.zip":
        icons.unlink()
shutil.move(str(lo), str(dist / "libreoffice"))  # liens symboliques gardés
print(f"+ libreoffice/ ({size(dist / 'libreoffice')})", flush=True)

for key in BUNDLED:
    m = MODELS[key]
    m.installer(job)
    (dist / "models").mkdir(exist_ok=True)
    shutil.move(str(m.path()), str(dist / "models" / key))
    print(f"+ models/{key} ({size(dist / 'models' / key)})", flush=True)

print(f"Total intégré : {size(dist)}", flush=True)
shutil.rmtree(tmp, ignore_errors=True)
