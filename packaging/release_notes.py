"""Notes d'une version : la section « ## X.Y.Z » de CHANGELOG.md (texte écrit à la main, pour l'utilisateur).

    python packaging/release_notes.py v1.2.3 > notes.md     # échoue si la section manque ou est vide
    python packaging/release_notes.py --checksums SHA256SUMS.txt >> notes.md   # empreintes des archives

Les empreintes SHA-256 des archives à télécharger sont ajoutées aux notes : visibles sur la page de la version,
avec les commandes pour vérifier un téléchargement (README, « Vérifier le téléchargement »).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"


def notes(version: str, text: str | None = None) -> str:
    version = version.removeprefix("v")
    text = CHANGELOG.read_text(encoding="utf-8") if text is None else text
    m = re.search(rf"(?ms)^## {re.escape(version)}[ \t]*\n(.*?)(?=^## |\Z)", text)
    body = m.group(1).strip() if m else ""
    if not body:
        raise SystemExit(f"CHANGELOG.md : section « ## {version} » absente ou vide (à écrire avant de publier).")
    return body + "\n"


REPO = "RAMEENZ/OpenToolbox"


def readme_errors(version: str) -> list[str]:
    """La commande « Vérifier le téléchargement » des README cite la version publiée et la clé du projet."""
    import base64

    version = version.removeprefix("v")
    m = re.search(r'PUBLIC_KEY = "([^"]+)"', (ROOT / "opentoolbox" / "updater.py").read_text(encoding="utf-8"))
    pem = base64.b64encode(bytes.fromhex("302a300506032b6570032100") + base64.b64decode(m.group(1))).decode() if m else "?"
    errors = []
    for name in ("README.md", "README.en.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        if pem not in text:
            errors.append(f"{name} : clé publique absente ou différente de PUBLIC_KEY (opentoolbox/updater.py)")
        if not re.search(rf"; V={re.escape(version)} ", text):
            errors.append(f"{name} : « V={version} » attendu dans « Vérifier le téléchargement »")
    return errors


def checksums(sums: str) -> str:
    """Tableau des empreintes des archives à télécharger (pas les mises à jour légères ni les listes de composants)."""
    rows = []
    for line in sums.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            continue
        sha, name = parts[0], parts[1].lstrip("*")
        if name.endswith((".zip", ".tar.gz")) and "-app." not in name:
            rows.append(f"| `{name}` | `{sha}` |")
    if not rows:
        raise SystemExit("SHA256SUMS.txt : aucune archive trouvée")
    return "\n".join([
        "", "**Vérifier le téléchargement** (empreintes SHA-256, liste complète : `SHA256SUMS.txt`)", "",
        "| Fichier | SHA-256 |", "|---|---|", *rows, "",
        "Windows : `Get-FileHash OpenToolbox-windows.zip` · macOS : `shasum -a 256 OpenToolbox-macos-arm64.zip` · "
        "Linux : `sha256sum -c SHA256SUMS.txt --ignore-missing`. ",
        f"Plus sûr encore (protège aussi d'une page de version modifiée) : `gh attestation verify <fichier> -R {REPO}`, "
        "ou la signature Ed25519 (`.sig2`) : voir « Vérifier le téléchargement » dans le README.", ""])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    if sys.argv[1] == "--checksums":
        print(checksums(Path(sys.argv[2]).read_text(encoding="utf-8")), end="")
    else:
        if errs := readme_errors(sys.argv[1]):  # vérifié sur un tag, avant la compilation
            raise SystemExit("\n".join(errs))
        print(notes(sys.argv[1]), end="")
