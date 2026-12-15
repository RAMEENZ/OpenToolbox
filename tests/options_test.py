"""Test des options : chaque outil est relancé en changeant UNE option à la fois (chaque valeur d'une liste, chaque
case à cocher, le minimum des nombres), sur des fichiers d'essai générés.

    python tests/options_test.py            (tous les outils ; long : plusieurs dizaines de minutes)
    python tests/options_test.py pdf-merge  (un seul)

Échoue (code 1) si une combinaison lève une exception inattendue. Les refus explicites (ToolError) sont listés à part
pour relecture : un refus sur une combinaison pourtant valide est aussi un défaut.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_test import SAMPLE, make_fixtures  # noqa: E402  (crée aussi l'application Qt sans fenêtre)

from opentoolbox import core  # noqa: E402
from opentoolbox.components import get_component  # noqa: E402
from opentoolbox.core import BatchTool, Job, ToolError, run_batch  # noqa: E402
from opentoolbox.mcp_server import opt_default  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import GeneratorTool, TransformTool  # noqa: E402

FILL = {"password": "Motdepasse-123", "str": "Test"}


def base_options(t) -> dict:
    o = {x.key: opt_default(x) for x in getattr(t, "options", [])}
    # champs texte obligatoires restés vides : valeurs plausibles (sinon l'outil serait simplement ignoré)
    if isinstance(t, BatchTool) and t.validate(o):
        for x in t.options:
            if x.kind in FILL and not o[x.key]:
                o[x.key] = FILL[x.kind]
    return o


def variants(t, base: dict):
    for x in getattr(t, "options", []):
        if x.kind == "choice":
            vals = [c[0] if isinstance(c, tuple) else c for c in (x.choices or [])]
            for v in vals:
                if v != base[x.key]:
                    yield f"{x.key}={v!r}", {**base, x.key: v}
        elif x.kind == "bool":
            yield f"{x.key}={not base[x.key]}", {**base, x.key: not base[x.key]}
        elif x.kind in ("int", "float") and x.minimum != base[x.key]:
            v = int(x.minimum) if x.kind == "int" else float(x.minimum)
            yield f"{x.key}={v}", {**base, x.key: v}


def run_one(t, o, fixtures, base: Path) -> None:
    if isinstance(t, GeneratorTool):
        t.generate(o)
        return
    if isinstance(t, TransformTool):
        t.transform(SAMPLE, o)
        return
    exts = tuple(e.lower() for e in t.extensions)
    cands = [p for p in fixtures if not exts or p.suffix.lower().lstrip(".") in exts]
    if not cands:
        raise LookupError("pas de fichier d'essai")
    msg = t.validate(o)
    if msg:
        raise ToolError(f"réglage refusé : {msg}")
    work = Path(tempfile.mkdtemp(dir=base, prefix=t.id + "-"))
    src = work / "entree"
    src.mkdir()
    n = max(t.min_files, 1)
    inputs = []
    for i, p in enumerate((cands * n)[:n]):
        q = src / f"{i}-{p.name}"
        shutil.copy(p, q)
        inputs.append(q)
    if t.accept_dirs and not exts:
        inputs = [src]
    if any(not get_component(k).installed() for k in t.needs_install(inputs, o)):
        raise LookupError("composant absent")
    job = Job(lambda j: None)
    core._CURRENT.job = job
    out = work / "sortie"
    out.mkdir()
    try:
        run_batch(job, t, inputs, o, out if t.writes_output else None)
    finally:
        if job.unexpected:  # exception inattendue que le lot a transformée en « fichier en échec » : c'est un bug
            raise AssertionError("exception inattendue dans le lot :\n" + job.unexpected[0])


def tested(t) -> bool:
    return isinstance(t, (BatchTool, GeneratorTool, TransformTool))


def check_tool(t, fixtures, base: Path, counts: dict, refusals: list[str]) -> list[str]:
    """Toutes les variantes d'options d'un outil (main et tests/test_tools.py) ; renvoie les exceptions inattendues."""
    errors = []
    for label, o in variants(t, base_options(t)):
        try:
            run_one(t, o, fixtures, base)
            counts["ok"] += 1
        except LookupError:
            counts["ignoré"] += 1
        except ToolError as e:
            counts["refus"] += 1
            refusals.append(f"{t.id} [{label}] : {str(e).splitlines()[0][:160]}")
        except Exception:  # noqa: BLE001
            errors.append(f"{t.id} [{label}]\n{traceback.format_exc()[-1500:]}")
            print(f"✖ {errors[-1]}", flush=True)
    return errors


def main() -> int:
    only = set(sys.argv[1:])
    base = Path(tempfile.mkdtemp(prefix="otb-options-"))
    (base / "entrees").mkdir()
    fixtures = make_fixtures(base / "entrees")
    errors: list[str] = []
    refusals: list[str] = []
    counts = {"ok": 0, "refus": 0, "ignoré": 0}
    for t in load_all():
        if (only and t.id not in only) or not tested(t):
            continue
        errors += check_tool(t, fixtures, base, counts, refusals)
        print(f"· {t.id}", flush=True)
    shutil.rmtree(base, ignore_errors=True)
    print("\nREFUS EXPLICITES (à relire) :")
    print("\n".join(refusals) or "aucun")
    print(f"\n{counts['ok']} réussis, {counts['refus']} refus, {counts['ignoré']} ignorés, {len(errors)} ERREUR(S)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
