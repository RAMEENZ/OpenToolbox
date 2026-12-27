"""Test de fumée : chaque outil est lancé avec ses réglages par défaut sur des fichiers d'essai générés.

    python tests/smoke_test.py            (tous les outils)
    python tests/smoke_test.py pdf-merge  (un seul)

Échoue (code 1) si un outil lève une exception inattendue, ou refuse (ToolError) alors qu'il n'est pas dans
EXPECTED_REFUSALS avec la raison attendue : un refus n'est pas un succès. Les outils dont un composant ou un modèle
manque sont ignorés.
Lancé par GitHub Actions sous Windows, macOS et Linux.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import traceback
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env, headless_qt_fonts  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])  # déjà créée si importé par offline_test
headless_qt_fonts()

from opentoolbox import core  # noqa: E402
from opentoolbox.components import get_component  # noqa: E402
from opentoolbox.core import BatchTool, Job, ToolError, run_batch  # noqa: E402
from opentoolbox.mcp_server import opt_default  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402
from opentoolbox.tools.texte.essentiels import GeneratorTool, TransformTool  # noqa: E402

# Refus normaux sur les fichiers et le texte d'essai : outil → morceau du message attendu
EXPECTED_REFUSALS = {
    "json": "JSON invalide", "jwt": "3 parties", "timestamp": "format de date", "bases": "nombre invalide",
    "number-words": "nombre invalide", "chmod": "octaux", "subnet": "IPv4", "encrypt-text": "mot de passe",
    "htpasswd": "mot de passe", "cron": "5 champs", "split-expenses": "ligne incomprise",
    "punycode": "nom de domaine", "vcard": "au moins un nom", "stats": "pas un nombre",
    "pdf-extract-images": "aucune image", "pdf-blank": "aucune page blanche", "audio-split-silence": "aucun silence",
    "split-file": "plus petit qu'un morceau", "pdf-split-bookmarks": "pas de signets",
    "transcribe": "aucune parole", "video-auto-subtitles": "aucune parole",
    "ai-summarize": "trop court pour être résumé",  # modèle livré avec la version compilée (offline_test --app)
}

# réglages sans valeur par défaut (mot de passe, fichier, pages…) : sans eux, l'outil serait sauté.
# Un nom de fichier désigne un fichier d'essai (make_fixtures).
PW = "Motdepasse-123"
FILLED: dict[str, dict] = {
    "pdf-extract": {"pages": "1"}, "pdf-delete": {"pages": "1"}, "pdf-annotate": {"terms": "Total"},
    "pdf-protect": {"pw": PW, "pw2": PW}, "encrypt": {"pw": PW, "pw2": PW}, "pdf-sign": {"image": "image.png"},
    "img-caption": {"top": "Bonjour"}, "video-replace-audio": {"audio": "son.wav"},
    "video-subtitles": {"sub": "sous-titres.srt"}, "video-music": {"music": "son.wav"},
    "mail-merge": {"template": "notes.md"}, "replace-in-files": {"find": "Bonjour", "repl": "Salut"},
    "secure-delete": {"confirm": True},  # efface la copie de travail, jamais le fichier d'essai
}

SAMPLE = "Bonjour le monde ! Texte d'essai avec accents : é à ç ; lien https://exemple.fr?utm_source=x.\nLigne 2 : 42."


def make_fixtures(d: Path) -> list[Path]:
    from docx import Document
    from openpyxl import Workbook
    from PIL import Image, ImageDraw
    from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument

    doc = QTextDocument()
    doc.setHtml("<h1>Facture n° 12</h1><p>Total : 1 250,00 € — échéance le 31/12/2026.</p>"
                "<p style='page-break-after:always'>Texte é à ç.</p><h2>Annexe</h2><p>Deuxième page.</p>")
    w = QPdfWriter(str(d / "document.pdf"))
    w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    doc.print_(w)
    del w
    im = Image.new("RGB", (900, 600), (120, 170, 230))
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, 350, 900, 600), fill=(40, 90, 150))
    dr.ellipse((300, 150, 500, 350), fill=(230, 200, 60))
    im.save(d / "photo.jpg", quality=90)
    im.save(d / "image.png")
    dx = Document()
    dx.add_heading("Contrat", 0)
    dx.add_paragraph("Le loyer mensuel est de 850 euros.")
    dx.save(d / "contrat.docx")
    wb = Workbook()
    ws = wb.active
    ws.append(["Nom", "Âge", "Ville"])
    ws.append(["Alice", 30, "Paris"])
    wb.save(d / "tableau.xlsx")
    (d / "donnees.csv").write_text("nom;age\nAlice;30\nÉmile;41\n", encoding="utf-8")
    (d / "notes.txt").write_text(("Bonjour le monde. Accents : é à ç.\n" * 40), encoding="utf-8")
    (d / "notes.md").write_text("# Titre\n\nTexte **gras**.\n\n- un\n- deux\n", encoding="utf-8")
    (d / "page.html").write_text("<html><head><title>Article</title></head><body><nav>menu</nav><article><p>"
                                 + "Contenu principal de l'article. " * 30 + "</p></article></body></html>",
                                 encoding="utf-8")
    (d / "sous-titres.srt").write_text("1\n00:00:01,000 --> 00:00:03,000\nBonjour.\n", encoding="utf-8")
    (d / "logo.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
                                '<circle cx="5" cy="5" r="4" fill="#4f46e5"/></svg>', encoding="utf-8")
    with zipfile.ZipFile(d / "archive.zip", "w") as z:
        z.writestr("a.txt", "a")
    ff = core.find_exe("ffmpeg")
    if ff:
        import subprocess

        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=4", "-f", "lavfi",
                        "-i", "sine=f=440:d=4", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(d / "video.mp4")],
                       check=True)
        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=330:d=4", str(d / "son.wav")],
                       check=True)
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(d / "son.wav"), str(d / "son.mp3")], check=True)
    return sorted(p for p in d.iterdir() if p.is_file())


def batch_inputs(tool: BatchTool, candidates: list[Path], work: Path) -> list[Path]:
    """Copies indépendantes des fichiers d'essai, avec assez de dossiers pour comparer ou copier."""
    src = work / "entree"
    src.mkdir()
    n = max(1, tool.min_files)
    paths = [shutil.copy(p, src / f"{i}-{p.name}") for i, p in enumerate((candidates * n)[:n])]
    if tool.accept_dirs and not tool.extensions:
        return [src] + [Path(tempfile.mkdtemp(dir=work)) for _ in range(n - 1)]
    return [Path(p) for p in paths]


def main() -> int:
    counts, failures, _ = run(set(sys.argv[1:]))
    print(f"{counts['ok']} réussis, {counts['refus']} refus explicites, {counts['ignoré']} ignorés, "
          f"{len(failures)} ERREUR(S)")
    return 1 if failures else 0


def run(only: set[str] = frozenset(), skip: set[str] = frozenset(), on_tool=None):  # type: ignore[assignment]
    """Lance chaque outil. Renvoie (compteurs, [(outil, erreur)], {outil ignoré: raison})."""
    base = Path(tempfile.mkdtemp(prefix="otb-smoke-"))
    (base / "entrees").mkdir()
    fixtures = make_fixtures(base / "entrees")
    failures, counts = [], {"ok": 0, "refus": 0, "ignoré": 0}
    ignored: dict[str, str] = {}
    for t in load_all():
        if (only and t.id not in only) or t.id in skip:
            continue
        if on_tool:
            on_tool(t.id)
        o = {x.key: opt_default(x) for x in getattr(t, "options", [])}
        kinds = {x.key: x.kind for x in getattr(t, "options", [])}
        for k, v in FILLED.get(t.id, {}).items():
            o[k] = str(base / "entrees" / v) if kinds.get(k) == "file" else v
        errors: list[str] = []
        try:
            if isinstance(t, GeneratorTool):
                t.generate(o)
            elif isinstance(t, TransformTool):
                t.transform(SAMPLE, o)
            elif isinstance(t, BatchTool):
                exts = tuple(e.lower() for e in t.extensions)
                cands = [p for p in fixtures if not exts or p.suffix.lower().lstrip(".") in exts]
                if not cands or t.validate(o):
                    counts["ignoré"] += 1
                    ignored[t.id] = "pas de fichier d'essai adapté" if not cands else f"réglages : {t.validate(o)}"
                    continue
                work = Path(tempfile.mkdtemp(dir=base, prefix=t.id + "-"))
                inputs = batch_inputs(t, cands, work)
                missing = [k for k in t.needs_install(inputs, o) if not get_component(k).installed()]
                if missing:
                    counts["ignoré"] += 1
                    ignored[t.id] = "composant absent : " + ", ".join(missing)
                    continue
                job = Job(lambda j: None)
                job.logged.connect(lambda m: m.startswith("✖") and errors.append(m))  # raison d'un fichier en échec
                core._CURRENT.job = job
                out = work / "sortie"
                out.mkdir()
                try:
                    run_batch(job, t, inputs, o, out if t.writes_output else None)
                finally:
                    if job.unexpected:  # exception inattendue transformée en « fichier en échec » : un bug
                        raise AssertionError("exception inattendue dans le lot :\n" + job.unexpected[0])
            else:
                continue
            counts["ok"] += 1
        except ToolError as e:
            why = " | ".join([str(e)] + errors)
            if EXPECTED_REFUSALS.get(t.id, "\0") in why:
                counts["refus"] += 1
            else:
                failures.append((t.id, f"refus inattendu : {why}"))
                print(f"✖ {t.id} : refus inattendu : {why}", flush=True)
        except Exception:  # noqa: BLE001
            failures.append((t.id, traceback.format_exc()[-1200:]))
            print(f"✖ {t.id}\n{failures[-1][1]}", flush=True)
    shutil.rmtree(base, ignore_errors=True)
    return counts, failures, ignored


if __name__ == "__main__":
    sys.exit(main())
