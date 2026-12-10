"""Intègre les composants dans une version compilée : FFmpeg, 7-Zip et l'OCR (français, anglais).

    python packaging/vendor.py dist/OpenToolbox

Réutilise les installateurs de l'application (opentoolbox/components.py) dans un dossier temporaire, puis copie
le résultat dans <dist>/bin, <dist>/lib et <dist>/tessdata, où OpenToolbox les cherche en premier.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

dist = Path(sys.argv[1]).resolve()
tmp = Path(tempfile.mkdtemp(prefix="otb-vendor-"))
os.environ["XDG_DATA_HOME"] = os.environ["LOCALAPPDATA"] = str(tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox import components  # noqa: E402
from opentoolbox.core import Job  # noqa: E402

job = Job(lambda j: None)
job.logged.connect(lambda m: print(m, flush=True))
components.install_ffmpeg(job)
components.install_7zip(job)
components.prepare_tessdata(job, ["fra", "eng"])
for sub in ("bin", "lib", "tessdata"):  # lib : bibliothèques de FFmpeg sous Linux
    src = components.data_dir() / sub
    if not src.is_dir():
        continue
    dst = dist / sub
    dst.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        shutil.copy2(f, dst / f.name)
        print(f"+ {sub}/{f.name} ({f.stat().st_size // 1024} Ko)")
shutil.rmtree(tmp, ignore_errors=True)
