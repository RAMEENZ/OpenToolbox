"""Fichiers d'une version publiée, à partir de la version compilée (composants intégrés) :

    python packaging/release_files.py dist/OpenToolbox <nom>        (ex. OpenToolbox-windows, OpenToolbox-linux-x86_64)
    python packaging/release_files.py dist/OpenToolbox.app <nom> --manifest-only   (macOS, avant la signature)

Produit dans dist/ :
- <nom>.zip|.tar.gz : l'application complète (premier téléchargement) ;
- <nom>-app.zip|.tar.gz : l'application sans ses composants (Windows, Linux), pour les mises à jour légères ;
- <nom>-composants.json : inventaire exact des composants (empreinte de chaque dossier), aussi écrit dans
  l'application (components.json). Une mise à jour ne télécharge l'application seule que si cet inventaire est
  identique à celui de la version installée ; elle y relie alors les composants déjà présents.
"""
import hashlib
import json
import sys
import tarfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "opentoolbox"))

from checksums import COMPONENT_DIRS  # noqa: E402

LIMIT = 2_000_000_000  # GitHub refuse les fichiers de 2 Go ou plus dans une version publiée


def tree_digest(root: Path) -> str:
    """Empreinte d'un dossier : chemins, tailles, contenus et liens symboliques de tous ses fichiers."""
    h = hashlib.sha256()
    for f in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        rel = f.relative_to(root).as_posix()
        if f.is_symlink():
            h.update(f"L {rel} -> {f.readlink().as_posix()}\n".encode())
        elif f.is_file():
            fh = hashlib.sha256()
            with open(f, "rb") as fp:
                while block := fp.read(1 << 20):
                    fh.update(block)
            h.update(f"F {rel} {f.stat().st_size} {fh.hexdigest()}\n".encode())
    return h.hexdigest()


def manifest(res: Path) -> dict:
    return {"format": 1, "components": {d: tree_digest(res / d) for d in COMPONENT_DIRS if (res / d).is_dir()}}


def archive(src: Path, dest: Path, skip: set[str] = frozenset()) -> None:
    """Archive de src (son dossier compris) ; skip : dossiers de premier niveau à laisser de côté."""
    dest.unlink(missing_ok=True)
    if dest.name.endswith(".zip"):
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
            for f in sorted(src.rglob("*")):
                if f.relative_to(src).parts[0] in skip:
                    continue
                if f.is_file() and not f.is_symlink():
                    z.write(f, f.relative_to(src.parent).as_posix())
    else:
        with tarfile.open(dest, "w:gz", compresslevel=6) as t:
            t.add(src, arcname=src.name, filter=lambda ti: None if Path(ti.name).parts[1:2] and
                  Path(ti.name).parts[1] in skip else ti)
    n = dest.stat().st_size
    print(f"{dest.name} : {n / 1e9:.2f} Go", flush=True)
    if n >= LIMIT:
        sys.exit(f"archive trop grosse pour GitHub ({n / 1e9:.2f} Go ≥ 2 Go) : retirez un modèle de BUNDLED.")


def main() -> int:
    src, name = Path(sys.argv[1]).resolve(), sys.argv[2]
    out = src.parent
    res = src / "Contents" / "Resources" if src.suffix == ".app" else src
    m = manifest(res)
    text = json.dumps(m, indent=1, sort_keys=True) + "\n"
    (res / "components.json").write_text(text, encoding="utf-8")
    (out / f"{name}-composants.json").write_text(text, encoding="utf-8")
    print(f"{name}-composants.json : {', '.join(m['components'])}", flush=True)
    if "--manifest-only" in sys.argv:  # macOS : inventaire écrit AVANT la signature, archive faite ensuite
        return 0                       # (make_archive.py) ; pas de mise à jour légère (signature de l'app)
    ext = ".zip" if name.endswith("windows") else ".tar.gz"
    archive(src, out / f"{name}{ext}")
    archive(src, out / f"{name}-app{ext}", skip=set(COMPONENT_DIRS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
