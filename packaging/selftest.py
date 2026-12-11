"""Vérifications rapides d'une version compilée (lancé par GitHub Actions) :
    python packaging/selftest.py dist/OpenToolbox        (Windows, Linux)
    python packaging/selftest.py dist/OpenToolbox.app    (macOS)
"""
import subprocess
import sys
from pathlib import Path

app = Path(sys.argv[1])
exe = ".exe" if sys.platform == "win32" else ""
mac = app.suffix == ".app"
dist = app / "Contents" / "Resources" if mac else app  # composants intégrés
main_exe = app / "Contents" / "MacOS" / "OpenToolbox" if mac else app / f"OpenToolbox{exe}"
ok = True
FALLBACK = ("rubberband", "vidstabdetect")  # repli : atempo (tonalité), deshake (stabilisation)
ff = dist / "bin" / f"ffmpeg{exe}"
out = subprocess.run([str(ff), "-hide_banner", "-filters"], capture_output=True, text=True).stdout
for flt in ("vidstabdetect", "rubberband", "drawtext", "loudnorm", "minterpolate", "xfade", "showwavespic",
            "silencedetect", "subtitles"):
    present = f" {flt} " in out
    ok &= present or flt in FALLBACK  # ces filtres ont un repli dans l'application
    print(f"{'✔' if present else '✖'} ffmpeg {flt}")
sz = dist / "bin" / f"7z{exe}"
r = subprocess.run([str(sz), "i"], capture_output=True, text=True)
print(f"{'✔' if r.returncode == 0 and 'Rar' in r.stdout else '✖'} 7-Zip (RAR pris en charge)")
ok &= r.returncode == 0 and "Rar" in r.stdout
for lg in ("fra", "eng"):
    f = dist / "tessdata" / f"{lg}.traineddata"
    print(f"{'✔' if f.is_file() else '✖'} OCR {lg}")
    ok &= f.is_file()
# composants intégrés : un seul téléchargement, tout fonctionne hors ligne
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from opentoolbox.ai_models import BUNDLED  # noqa: E402
from opentoolbox.tools.pdf.ocr import LANG_NAMES  # noqa: E402

langs = {f.stem for f in (dist / "tessdata").glob("*.traineddata")}
print(f"{'✔' if langs >= set(LANG_NAMES) else '✖'} OCR : {len(langs)} langues (attendu {len(LANG_NAMES)})")
ok &= langs >= set(LANG_NAMES)
soffice = list((dist / "libreoffice").rglob("soffice.exe" if exe else "soffice"))
print(f"{'✔' if soffice else '✖'} LibreOffice intégré")
ok &= bool(soffice)
for key in BUNDLED:
    present = (dist / "models" / key).is_dir() and any((dist / "models" / key).iterdir())
    print(f"{'✔' if present else '✖'} modèle {key}")
    ok &= present
import tempfile  # noqa: E402

rep = Path(tempfile.mkdtemp()) / "selftest.txt"
try:
    r = subprocess.run([str(main_exe), "--selftest", str(rep)], timeout=300)
except subprocess.TimeoutExpired:
    print("✖ l'application ne répond plus après 300 s (autotest bloqué)")
    sys.exit(1)
print(rep.read_text(encoding="utf-8") if rep.is_file() else "(pas de rapport)")
print(f"{'✔' if r.returncode == 0 else '✖'} application : outils et moteurs d'IA chargés")
ok &= r.returncode == 0
sys.exit(0 if ok else 1)
