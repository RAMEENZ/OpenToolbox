"""Caviardage : rien de ce qui n'a pas pu être vérifié ne doit rester dans le PDF produit.

    python tests/redact_test.py

PDF d'essai : page 1 avec un IBAN dans le texte ; page 2 sans donnée sensible dans le texte, mais avec une annotation
mal formée (illisible) qui contient un IBAN. Échoue (code 1) si l'IBAN reste lisible quelque part dans le résultat.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["OPENTOOLBOX_DATA_DIR"] = tempfile.mkdtemp(prefix="otb-redact-data-")

from opentoolbox.core import headless_qt_env, headless_qt_fonts  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
headless_qt_fonts()

from pypdf import PdfReader, PdfWriter  # noqa: E402
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject  # noqa: E402

from opentoolbox.core import Job, run_batch  # noqa: E402
from opentoolbox.mcp_server import opt_default  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402

IBAN = "FR76 3000 6000 0112 3456 7890 189"


def make_pdf(path: Path) -> None:
    from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument

    doc = QTextDocument()
    doc.setHtml(f"<p>Virement sur le compte {IBAN}.</p><p style='page-break-after:always'>Fin.</p>"
                "<p>Deuxième page sans donnée sensible.</p>")
    w = QPdfWriter(str(path))
    w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    doc.print_(w)
    del w
    r = PdfReader(path)
    out = PdfWriter(clone_from=r)
    bad = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
        NameObject("/Rect"): ArrayObject([NameObject("/x"), NameObject("/y"), NameObject("/z"), NameObject("/t")]),
        NameObject("/Contents"): TextStringObject(f"IBAN caché {IBAN}"),
    })
    out.pages[1][NameObject("/Annots")] = ArrayObject([out._add_object(bad)])
    out.write(path)


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="otb-redact-"))
    src = work / "releve.pdf"
    make_pdf(src)
    tool = next(t for t in load_all() if t.id == "pdf-redact")
    opts = {o.key: opt_default(o) for o in tool.options}
    opts["iban"] = True
    out = work / "sortie"
    out.mkdir()
    job = Job(lambda j: None)
    lines: list[str] = []
    job.log = lines.append  # type: ignore[method-assign]
    res = run_batch(job, tool, [src], opts, out)
    failures = []
    if len(res) != 1:
        failures.append(f"un PDF caviardé attendu, obtenu : {res}")
    else:
        compact = IBAN.replace(" ", "")
        raw = res[0].read_bytes()
        r = PdfReader(res[0])
        text = " ".join((p.extract_text() or "") for p in r.pages)
        annots = " ".join(str(a.get_object().get("/Contents", "")) for p in r.pages for a in p.get("/Annots") or [])
        for where, hay in (("texte", text), ("annotations", annots), ("fichier brut", raw.decode("latin-1"))):
            if compact in hay.replace(" ", "") or "3456 7890" in hay:
                failures.append(f"IBAN encore présent ({where})")
        if not any("illisible" in ln for ln in lines):
            failures.append("aucun avertissement pour l'annotation illisible")
    for f in failures:
        print(f"✖ {f}")
    print("caviardage : " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
