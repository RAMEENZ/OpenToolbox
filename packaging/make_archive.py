"""Archive de publication (unique téléchargement) : python packaging/make_archive.py dist/OpenToolbox dist/<nom>.zip|.tar.gz

Refuse une archive de 2 Go ou plus : GitHub n'accepte pas de fichier plus gros dans une version publiée.
"""
import sys
import tarfile
import zipfile
from pathlib import Path

LIMIT = 2_000_000_000
src, dest = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
dest.unlink(missing_ok=True)
if src.suffix == ".app":  # macOS : ditto garde les liens symboliques, les droits et les signatures
    import subprocess

    if not dest.name.endswith(".zip"):
        sys.exit("une application macOS s'archive en .zip (ditto).")

    subprocess.run(["/usr/bin/ditto", "-c", "-k", "--keepParent", str(src), str(dest)], check=True)
elif dest.name.endswith(".zip"):
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for f in sorted(src.rglob("*")):
            if f.is_file() and not f.is_symlink():
                z.write(f, f.relative_to(src.parent).as_posix())
else:
    with tarfile.open(dest, "w:gz", compresslevel=6) as t:
        t.add(src, arcname=src.name)
n = dest.stat().st_size
print(f"{dest.name} : {n / 1e9:.2f} Go")
if n >= LIMIT:
    sys.exit(f"archive trop grosse pour GitHub ({n / 1e9:.2f} Go ≥ 2 Go) : retirez un modèle de BUNDLED.")
