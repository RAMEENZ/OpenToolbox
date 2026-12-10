"""Vérifications rapides d'une version compilée (lancé par GitHub Actions) : python packaging/selftest.py dist/OpenToolbox"""
import subprocess
import sys
from pathlib import Path

dist = Path(sys.argv[1])
exe = ".exe" if sys.platform == "win32" else ""
ok = True
ff = dist / "bin" / f"ffmpeg{exe}"
out = subprocess.run([str(ff), "-hide_banner", "-filters"], capture_output=True, text=True).stdout
for flt in ("vidstabdetect", "rubberband", "drawtext", "loudnorm", "minterpolate", "xfade", "showwavespic",
            "silencedetect", "subtitles"):
    present = f" {flt} " in out
    ok &= present or flt in ("rubberband",)  # rubberband : un repli existe
    print(f"{'✔' if present else '✖'} ffmpeg {flt}")
sz = dist / "bin" / f"7z{exe}"
r = subprocess.run([str(sz), "i"], capture_output=True, text=True)
print(f"{'✔' if r.returncode == 0 and 'Rar' in r.stdout else '✖'} 7-Zip (RAR pris en charge)")
ok &= r.returncode == 0 and "Rar" in r.stdout
for lg in ("fra", "eng"):
    f = dist / "tessdata" / f"{lg}.traineddata"
    print(f"{'✔' if f.is_file() else '✖'} OCR {lg}")
    ok &= f.is_file()
import tempfile  # noqa: E402

rep = Path(tempfile.mkdtemp()) / "selftest.txt"
r = subprocess.run([str(dist / f"OpenToolbox{exe}"), "--selftest", str(rep)], timeout=180)
print(rep.read_text(encoding="utf-8") if rep.is_file() else "(pas de rapport)")
print(f"{'✔' if r.returncode == 0 else '✖'} application : outils et moteurs d'IA chargés")
ok &= r.returncode == 0
sys.exit(0 if ok else 1)
