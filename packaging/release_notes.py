"""Notes d'une version : la section « ## X.Y.Z » de CHANGELOG.md (texte écrit à la main, pour l'utilisateur).

    python packaging/release_notes.py v1.2.3 > notes.md     # échoue si la section manque ou est vide
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"


def notes(version: str, text: str | None = None) -> str:
    version = version.removeprefix("v")
    text = CHANGELOG.read_text(encoding="utf-8") if text is None else text
    m = re.search(rf"(?ms)^## {re.escape(version)}[ \t]*\n(.*?)(?=^## |\Z)", text)
    body = m.group(1).strip() if m else ""
    if not body:
        raise SystemExit(f"CHANGELOG.md : section « ## {version} » absente ou vide (à écrire avant de publier).")
    return body + "\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    print(notes(sys.argv[1]), end="")
