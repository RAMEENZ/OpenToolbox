"""Recherche d'outils (opentoolbox/search.py) : classement, fautes de frappe, synonymes, rapidité.

    python tests/search_test.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from opentoolbox.palette import STARTER  # noqa: E402
from opentoolbox.search import quality, rank, score  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402

TOOLS = load_all()
BY_ID = {t.id: t for t in TOOLS}
errors: list[str] = []


def check(label: str, ok: bool) -> None:
    print(f"{'✔' if ok else '✖'} {label}")
    if not ok:
        errors.append(label)


# requête → outil attendu en tête des résultats
FIRST = {
    "compresser pdf": "pdf-compress",
    "conpresser pdf": "pdf-compress",  # faute de frappe
    "comprsser pdf": "pdf-compress",  # lettre oubliée
    "fusionner pdf": "pdf-merge",
    "combiner pdf": "pdf-merge",  # synonyme
    "enlever le fond": "remove-bg",  # synonyme + mot vide
    "supprimer pages": "pdf-delete",
    "heic": "img-convert",
    "transcrire": "transcribe",
    "renommer": "rename",
    "qr": "qrcode",
    "pdf word": "pdf-to-word",
}
for q, want in FIRST.items():
    got = [t.id for t in rank(TOOLS, q)[:3]]
    check(f"« {q} » → {want} en tête (obtenu {got})", got[:1] == [want])

check("vidéo = video (accents)", [t.id for t in rank(TOOLS, "vidéo")] == [t.id for t in rank(TOOLS, "video")])
check("VIDEO = video (casse)", [t.id for t in rank(TOOLS, "VIDEO")] == [t.id for t in rank(TOOLS, "video")])
check("rien pour « zzzzzz »", not rank(TOOLS, "zzzzzz"))
check("recherche vide : tous les outils, dans l'ordre", rank(TOOLS, "") == TOOLS)
check("caractères spéciaux sans erreur", all(isinstance(rank(TOOLS, q), list) for q in ("(", "\\", "*", "🎉", "x" * 500)))
check("une faute sur un mot court ne trouve pas n'importe quoi", quality("pdf", "pdg") == 0)
check("inversion de deux lettres tolérée", quality("vidoe", "video") > 0)

# chaque outil arrive dans les 3 premiers quand on tape son nom
missed = [t.id for t in TOOLS if t not in rank(TOOLS, t.name)[:3]]
check(f"chaque outil trouvé par son nom ({len(missed)} manqués : {missed[:8]})", not missed)
check("chaque outil correspond à son propre nom", all(score(t, t.name) > 0 for t in TOOLS))

# « Pour commencer » : 10 outils qui existent, sans doublon, aucun n'ayant besoin d'Internet
check(f"« Pour commencer » : 10 outils existants ({[i for i in STARTER if i not in BY_ID]} inconnus)",
      len(set(STARTER)) == 10 and all(i in BY_ID for i in STARTER))
check("« Pour commencer » : aucun outil en ligne", not any(BY_ID[i].online for i in STARTER if i in BY_ID))

# rapidité : chaque frappe relance la recherche (cache vide : premier passage compris)
queries = ["c", "co", "com", "comp", "compr", "compre", "compres", "compress", "compresse", "compresser",
           "compresser p", "compresser pd", "compresser pdf", "vidoe", "imagge", "enlever le fond"]
t0 = time.perf_counter()
for q in queries:
    rank(TOOLS, q)
per = (time.perf_counter() - t0) / len(queries) * 1000
check(f"rapidité : {per:.0f} ms par frappe (au plus 60 ms)", per < 60)

print(f"\n{len(errors)} ERREUR(S)")
sys.exit(1 if errors else 0)
