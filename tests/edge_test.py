"""Cas limites : chaque outil reçoit des entrées hostiles ou inhabituelles.

    python tests/edge_test.py            (tous les outils)
    python tests/edge_test.py pdf-merge  (un seul)

Outils de fichiers : fichier vide, octets aléatoires, fichier tronqué de moitié (avec la bonne extension), nom de
fichier piège (tiret en tête, espaces, apostrophes, accents, crochets). Outils de texte : texte vide, blanc, très
long, binaire, très imbriqué, emoji et écriture de droite à gauche.

Attendu : un résultat ou un refus explicite (ToolError, fichier signalé abîmé) ; jamais d'exception inattendue,
même transformée en « fichier en échec » par le traitement par lots. Échoue (code 1) sinon. Les traitements de plus
de 20 s sont signalés (lenteur anormale), sans faire échouer le test.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import smoke_test as st  # noqa: E402  (crée l'application Qt hors écran et les fichiers d'essai)

from opentoolbox import core  # noqa: E402
from opentoolbox.components import get_component  # noqa: E402
from opentoolbox.core import BatchTool, Job, ToolError, run_batch  # noqa: E402
from opentoolbox.mcp_server import opt_default  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import TransformTool  # noqa: E402

TEXTS = {
    "vide": "",
    "blanc": " \n\t\n ",
    "long": ("Ligne de texte avec des mots, 12,5 % et 1 250,00 €. " * 40 + "\n") * 500,
    "binaire": "\x00\x01\x02�\x7f\x1b[31m\x00",
    "imbriqué": "[" * 3000 + "]" * 3000 + "{" * 3000 + "(" * 3000,
    "unicode": "🎉 Ça marche ! مرحبا بالعالم ‮evil‬ 𝔘𝔫𝔦𝔠𝔬𝔡𝔢 é ​﻿",
    "une ligne": "x" * 200_000,
}
TRAP_NAME = "-i 'piège' [1] été"
SLOW = 20.0


def hostile_files(d: Path, fixtures: list[Path], ext: str) -> dict[str, Path]:
    """Fichiers hostiles pour une extension (ext sans point, ou « » si l'outil accepte tout)."""
    sfx = f".{ext}" if ext else ".bin"
    out = {}
    (d / f"vide{sfx}").write_bytes(b"")
    out["vide"] = d / f"vide{sfx}"
    (d / f"aleatoire{sfx}").write_bytes(os.urandom(4096))
    out["aléatoire"] = d / f"aleatoire{sfx}"
    real = next((p for p in fixtures if p.suffix.lower() == sfx), None)
    if real:
        data = real.read_bytes()
        (d / f"tronque{sfx}").write_bytes(data[: max(1, len(data) // 2)])
        out["tronqué"] = d / f"tronque{sfx}"
        trap = d / f"{TRAP_NAME}{sfx}"
        shutil.copy(real, trap)
        out["nom piège"] = trap
    return out


def run_file(t: BatchTool, o: dict, inputs: list[Path], work: Path) -> None:
    if any(not get_component(k).installed() for k in t.needs_install(inputs, o)):
        raise LookupError("composant absent")
    job = Job(lambda j: None)
    core._CURRENT.job = job
    out = work / "sortie"
    out.mkdir(exist_ok=True)
    try:
        run_batch(job, t, inputs, o, out if t.writes_output else None)
    finally:
        if job.unexpected:
            raise AssertionError("exception inattendue dans le lot :\n" + job.unexpected[0])


def check_tool(t, fixtures: list[Path], base: Path, counts: dict, slow: list[str]) -> list[str]:
    """Textes hostiles et fichiers piégés pour un outil (main et tests/test_tools.py) ; renvoie les exceptions
    inattendues."""
    errors: list[str] = []

    def attempt(label: str, fn) -> None:
        t0 = time.monotonic()
        try:
            fn()
            counts["ok"] += 1
        except LookupError:
            counts["ignoré"] += 1
        except ToolError:
            counts["refus"] += 1
        except Exception:  # noqa: BLE001
            errors.append(f"{label}\n{traceback.format_exc()[-1500:]}")
            print(f"✖ {errors[-1]}", flush=True)
        dt = time.monotonic() - t0
        if dt > SLOW:
            slow.append(f"{label} : {dt:.0f} s")

    o = {x.key: opt_default(x) for x in getattr(t, "options", [])}
    if isinstance(t, TransformTool):
        for name, text in TEXTS.items():
            attempt(f"{t.id} [texte {name}]", lambda text=text: t.transform(text, o))
    elif isinstance(t, BatchTool):
        if t.validate(o):
            counts["ignoré"] += 1
            return errors
        exts = [e.lower() for e in t.extensions] or [""]
        # quelques extensions représentatives : la première, et celles des fichiers d'essai
        wanted = list(dict.fromkeys([exts[0]] + [e for e in exts if any(p.suffix[1:] == e for p in fixtures)]))[:4]
        for ext in wanted:
            work = Path(tempfile.mkdtemp(dir=base, prefix=f"{t.id}-"))
            src = work / "entree"
            src.mkdir()
            for name, f in hostile_files(src, fixtures, ext).items():
                n = max(t.min_files, 1)
                if n > 1:  # outils à plusieurs fichiers : le fichier hostile accompagné de fichiers sains
                    good = next((p for p in fixtures if p.suffix[1:].lower() == ext), None)
                    if good is None:
                        continue
                    inputs = [f] + [shutil.copy(good, src / f"sain{i}{good.suffix}") and src / f"sain{i}{good.suffix}"
                                    for i in range(n - 1)]
                else:
                    inputs = [f]
                attempt(f"{t.id} [.{ext or '*'} {name}]", lambda inputs=inputs, work=work: run_file(t, o, inputs, work))
    return errors


def main() -> int:
    only = set(sys.argv[1:])
    base = Path(tempfile.mkdtemp(prefix="otb-edge-"))
    (base / "entrees").mkdir()
    fixtures = st.make_fixtures(base / "entrees")
    errors: list[str] = []
    slow: list[str] = []
    counts = {"ok": 0, "refus": 0, "ignoré": 0}
    for t in load_all():
        if only and t.id not in only:
            continue
        errors += check_tool(t, fixtures, base, counts, slow)
        print(f"· {t.id}", flush=True)
    shutil.rmtree(base, ignore_errors=True)
    if slow:
        print("\nLENTS (à vérifier) :\n" + "\n".join(slow))
    print(f"\n{counts['ok']} réussis, {counts['refus']} refus, {counts['ignoré']} ignorés, {len(errors)} ERREUR(S)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
