"""Copies de secours des composants téléchargés par OpenToolbox, dans la release « composants » du dépôt.

    python packaging/mirror_components.py <dossier>      (lancé par .github/workflows/mirror.yml)

Télécharge chaque fichier de checksums.SHA256 hébergé par un site qui peut le retirer (LibreOffice, compilations
de FFmpeg, 7-Zip, modèles Argos…), vérifie son empreinte et l'enregistre sous le nom attendu par
checksums.mirror_url(). Sont exclus : Hugging Face et raw.githubusercontent.com (adresses figées sur une révision,
qui ne disparaissent pas) et tout fichier dont la licence n'autorise pas la redistribution.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "opentoolbox"))

from checksums import SHA256, mirror_url  # noqa: E402  (module sans dépendance : pas besoin d'installer Qt)

UA = {"User-Agent": "OpenToolbox-mirror"}

STABLE_HOSTS = ("https://huggingface.co/", "https://raw.githubusercontent.com/")
NOT_REDISTRIBUTABLE = ("Kim_Vocal_2",)  # aucune licence publiée : jamais recopié (voir packaging/licenses.py)


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for url, sha in SHA256.items():
        if url.startswith(STABLE_HOSTS) or any(n in url for n in NOT_REDISTRIBUTABLE):
            continue
        dest = out / mirror_url(url, sha).rsplit("/", 1)[-1]
        if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == sha:
            continue
        h = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, \
                open(dest, "wb") as f:  # noqa: S310
            while chunk := r.read(1 << 20):
                h.update(chunk)
                f.write(chunk)
        if h.hexdigest() != sha:
            dest.unlink()
            print(f"✖ empreinte incorrecte : {url}", flush=True)
            return 1
        print(f"+ {dest.name} ({dest.stat().st_size / 1e6:.0f} Mo)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
