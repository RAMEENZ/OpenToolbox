"""Licences des logiciels tiers livrés avec OpenToolbox : crée <dist>/THIRD_PARTY_LICENSES.

    python packaging/licenses.py dist/OpenToolbox          (Windows, Linux)
    python packaging/licenses.py dist/OpenToolbox.app      (macOS : dans Contents/Resources)

Contenu :
- README.md : chaque composant embarqué (version exacte, licence, où obtenir ses sources), généré à partir des
  constantes du code (components.py, ai_models.py) : il ne peut pas être en retard sur ce qui est réellement livré ;
- les textes de licence (packaging/licenses/*.txt) ;
- python/<paquet>/ : fichiers de licence de chaque bibliothèque Python embarquée, lus dans ses métadonnées.

Échoue si un modèle d'IA livré n'a pas de licence déclarée ci-dessous (MODEL_LICENSES), ou si une bibliothèque
Python embarquée est introuvable.
"""
from __future__ import annotations

import importlib.metadata as md
import re
import shutil
import sys
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from opentoolbox import __version__, components  # noqa: E402
from opentoolbox.ai_models import ARGOS_VERSIONS, BUNDLED, MODELS  # noqa: E402
from opentoolbox.checksums import TESSDATA_COMMIT  # noqa: E402

TEXTS = ROOT / "packaging" / "licenses"

# modèle livré → (licence, origine). « non précisée » : l'auteur ne publie pas de licence ; à signaler honnêtement.
MODEL_LICENSES = {
    "whisper": ("MIT (OpenAI Whisper) ; conversion ONNX sherpa-onnx : Apache-2.0",
                "https://github.com/openai/whisper"),
    "rembg-silueta": ("Apache-2.0 (U²-Net) ; rembg : MIT", "https://github.com/danielgatis/rembg"),
    "esrgan": ("BSD-3-Clause (Real-ESRGAN)", "https://github.com/xinntao/Real-ESRGAN"),
    "lama": ("Apache-2.0 (LaMa)", "https://github.com/advimman/lama"),
    "ddcolor": ("Apache-2.0 (DDColor, export Qualcomm AI Hub)", "https://huggingface.co/qualcomm/DDColor"),
    "qwen": ("Apache-2.0 (Qwen2.5 Instruct) ; conversion CTranslate2 : Apache-2.0",
             "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct"),
    # README.md des paquets .argosmodel : « The original OPUS model from which this packaged model is derived is
    # licensed CC-BY 4.0 » ; attribution demandée par les auteurs ci-dessous
    "argos": ("CC-BY-4.0 (CC-BY-4.0.txt) — modèle OPUS-MT de Jörg Tiedemann et Santhosh Thottingal, « OPUS-MT — "
              "Building open translation services for the World », EAMT 2020 ; empaqueté par Argos Translate (MIT). "
              "Fichiers du modèle livrés tels quels",
              "https://github.com/Helsinki-NLP/Opus-MT ; https://github.com/argosopentech/argos-translate"),
}


def model_license(key: str) -> tuple[str, str]:
    for prefix, lic in MODEL_LICENSES.items():
        if key == prefix or key.startswith(prefix + "-") or key.startswith(prefix):
            return lic
    # un modèle sans licence connue ne doit jamais être redistribué (ex. Kim_Vocal_2 : téléchargé à la demande)
    raise SystemExit(f"licence inconnue pour le modèle livré « {key} » : sans licence qui autorise la "
                     "redistribution, retirez-le de ai_models.BUNDLED.")


def runtime_distributions() -> list[md.Distribution]:
    """Bibliothèques Python réellement embarquées : dépendances d'OpenToolbox (+ extra heic), récursivement."""
    seen: dict[str, md.Distribution] = {}
    todo = [("opentoolbox", {"heic"})]
    while todo:
        name, extras = todo.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            continue
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            raise SystemExit(f"bibliothèque embarquée introuvable : {name}")
        seen[key] = dist
        for raw in dist.requires or []:
            req = Requirement(raw)
            env_ok = any(req.marker is None or req.marker.evaluate({"extra": e}) for e in (extras or {""}))
            if env_ok:
                todo.append((req.name, set(req.extras)))
    return sorted((d for k, d in seen.items() if k != "opentoolbox"), key=lambda d: d.metadata["Name"].lower())


def license_of(dist: md.Distribution) -> str:
    m = dist.metadata
    expr = m.get("License-Expression") or ""
    if not expr:
        lic = (m.get("License") or "").strip()
        expr = lic.splitlines()[0][:120] if lic and len(lic) < 200 else ""
    if not expr:
        expr = ", ".join(c.split(" :: ")[-1] for c in m.get_all("Classifier") or [] if c.startswith("License ::"))
    return expr or "voir les fichiers joints"


def main() -> int:
    dist_dir = Path(sys.argv[1]).resolve()
    if dist_dir.suffix == ".app":
        dist_dir = dist_dir / "Contents" / "Resources"
    out = dist_dir / "THIRD_PARTY_LICENSES"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for f in TEXTS.glob("*.txt"):
        shutil.copy2(f, out / f.name)
    shutil.copy2(ROOT / "LICENSE", out / "OpenToolbox-MIT.txt")

    ff = components
    lo = components.LIBREOFFICE_VERSION
    rows = [
        ("FFmpeg (Windows, Linux)", f"{ff.FFMPEG_VERSION}, compilation BtbN {ff.FFMPEG_BUILD}", "GPL-3.0-or-later",
         "GPL-3.0.txt", f"Sources exactes : https://github.com/FFmpeg/FFmpeg/tree/{ff.FFMPEG_VERSION.rsplit('-g', 1)[-1]} "
         f"; scripts de compilation et versions des bibliothèques incluses : "
         f"https://github.com/BtbN/FFmpeg-Builds/tree/{ff.FFMPEG_BUILD}"),
        ("FFmpeg (macOS)", ff.FFMPEG_MAC.split("/")[-2], "GPL-3.0-or-later", "GPL-3.0.txt",
         "Compilation de Martin Riedl : https://ffmpeg.martin-riedl.de (sources et scripts : "
         "https://gitlab.com/martinr92/ffmpeg) ; sources FFmpeg : https://ffmpeg.org/download.html"),
        ("7-Zip", components.SEVEN_ZIP, "LGPL-2.1-or-later + restriction unRAR + BSD", "7-Zip.txt, LGPL-2.1.txt",
         f"https://github.com/ip7z/7zip/releases/tag/{components.SEVEN_ZIP}"),
        ("LibreOffice", lo, "MPL-2.0 (et licences de ses composants, fichiers fournis dans son dossier)",
         "MPL-2.0.txt", f"https://download.documentfoundation.org/libreoffice/src/{lo.rsplit('.', 1)[0]}/"),
        ("Tesseract OCR (via tesserocr) et Leptonica", "voir python/tesserocr", "Apache-2.0 ; Leptonica : BSD-2",
         "Apache-2.0.txt", "https://github.com/tesseract-ocr/tesseract"),
        ("Données d'OCR tessdata_fast", TESSDATA_COMMIT[:12], "Apache-2.0", "Apache-2.0.txt",
         f"https://github.com/tesseract-ocr/tessdata_fast/tree/{TESSDATA_COMMIT}"),
        ("Qt (via PySide6)", md.version("PySide6"), "LGPL-3.0-only", "LGPL-3.0.txt, GPL-3.0.txt",
         "https://download.qt.io/official_releases/qt/ — bibliothèques Qt fournies en fichiers séparés "
         "(dossier _internal), remplaçables par l'utilisateur"),
        ("PyInstaller (chargeur de l'exécutable)", md.version("pyinstaller") if _has("pyinstaller") else "—",
         "GPL-2.0-or-later avec exception de distribution", "PyInstaller.txt", "https://github.com/pyinstaller/pyinstaller"),
    ]
    lines = [f"# Logiciels tiers livrés avec OpenToolbox {__version__}", "",
             "Le code d'OpenToolbox est sous licence MIT (OpenToolbox-MIT.txt). Les composants ci-dessous gardent leur "
             "propre licence ; leurs textes sont dans ce dossier. Pour les composants sous GPL ou LGPL, les sources "
             "correspondant exactement aux fichiers livrés sont aux adresses indiquées ; si l'une d'elles n'est plus "
             "disponible, ouvrez une *issue* sur https://github.com/RAMEENZ/OpenToolbox : les sources vous seront "
             "fournies (offre valable trois ans après la publication de cette version).", "",
             "## Programmes et bibliothèques", "", "| Composant | Version | Licence | Texte | Sources |",
             "|---|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} | {e} |" for a, b, c, d, e in rows]
    lines += ["", "## Modèles d'IA livrés", "", "| Modèle | Licence | Origine |", "|---|---|---|"]
    for key in BUNDLED:
        lic, url = model_license(key)
        name = MODELS[key].name
        if key.startswith("argos-"):
            s, d = key.split("-")[1:3]
            name += f" (version {ARGOS_VERSIONS[(s, d)].replace('_', '.')})"
        lines.append(f"| {name} (`{key}`) | {lic} | {url} |")
    lines += ["", "## Bibliothèques Python", "", "Fichiers de licence de chaque bibliothèque : dossier `python/`.", "",
              "| Bibliothèque | Version | Licence |", "|---|---|---|"]
    for dist in runtime_distributions():
        name = dist.metadata["Name"]
        lines.append(f"| {name} | {dist.version} | {license_of(dist)} |")
        dest = out / "python" / re.sub(r"[^\w.-]", "_", name)
        files = [f for f in dist.files or [] if re.search(r"licen[cs]e|copying|notice|authors", f.name, re.I)]
        for f in files:
            src = Path(dist.locate_file(f))
            if src.is_file():
                target = dest / str(f).replace("\\", "/").split(".dist-info/")[-1]
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
        if not files:  # licence déclarée seulement dans les métadonnées : on la recopie telle quelle
            dest.mkdir(parents=True, exist_ok=True)
            text = dist.metadata.get("License") or license_of(dist)
            home = dist.metadata.get("Home-page") or ", ".join(dist.metadata.get_all("Project-URL") or [])
            (dest / "LICENSE-metadata.txt").write_text(f"{name} {dist.version}\nLicence : {text}\n{home}\n",
                                                       encoding="utf-8")
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    n = sum(1 for _ in (out / "python").iterdir())
    print(f"+ THIRD_PARTY_LICENSES/ ({n} bibliothèques Python, {len(BUNDLED)} modèles)", flush=True)
    return 0


def _has(name: str) -> bool:
    try:
        md.distribution(name)
        return True
    except md.PackageNotFoundError:
        return False


if __name__ == "__main__":
    sys.exit(main())
