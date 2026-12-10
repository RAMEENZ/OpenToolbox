"""Conversion de documents (LibreOffice) et Markdown."""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from ..core import LIBREOFFICE_HINT, BatchTool, Opt, ToolError, find_exe, out_path, require_exe
from . import register

CAT = "Documents"
OFFICE_EXT = ("doc", "docx", "odt", "rtf", "txt", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp",
              "pages", "numbers", "key", "wpd", "vsd", "pub", "html", "htm", "epub", "md")


def soffice_convert(job, path: Path, target: str, out: Path, infilter: str | None = None) -> Path:
    exe = require_exe("soffice", LIBREOFFICE_HINT)
    with tempfile.TemporaryDirectory(prefix="otb-lo-") as profile, tempfile.TemporaryDirectory(prefix="otb-out-") as tmp:
        args = [exe, f"-env:UserInstallation={QUrl.fromLocalFile(profile).toString()}", "--headless",
                "--norestore", "--convert-to", target, "--outdir", tmp]
        if infilter:
            args.insert(3, f"--infilter={infilter}")
        job.exec_cmd([*args, str(path)])
        produced = list(Path(tmp).iterdir())
        if not produced:
            raise ToolError("LibreOffice n'a produit aucun fichier (format non pris en charge ?).")
        src = produced[0]
        dest = out_path(out, path, src.suffix)
        dest.write_bytes(src.read_bytes())
        return dest


@register
class OfficeToPdf(BatchTool):
    id = "doc-to-pdf"
    name = "Documents Office en PDF"
    category = CAT
    description = ("Convertit Word, Excel, PowerPoint, OpenDocument, RTF… en PDF. Word, Excel, CSV, texte et "
                   "Markdown sont convertis sans rien installer ; les autres formats utilisent LibreOffice.")
    keywords = "word excel powerpoint docx xlsx pptx odt convertir"
    extensions = OFFICE_EXT

    def needs_install(self, paths, opts):
        from .office_native import NATIVE_PDF

        return ["libreoffice"] if any(p.suffix.lower() not in NATIVE_PDF for p in paths) else []

    def process(self, job, path, o, out):
        from .office_native import NATIVE_PDF, native_pdf

        if not find_exe("soffice") and path.suffix.lower() in NATIVE_PDF:
            job.log(f"{path.name} : conversion intégrée (mise en page simplifiée ; LibreOffice, installable depuis "
                    "Aide › Composants, donne un rendu plus fidèle).")
            return native_pdf(job, path, out_path(out, path, ".pdf"))
        return soffice_convert(job, path, "pdf", out)


@register
class ConvertDocuments(BatchTool):
    id = "doc-convert"
    name = "Convertir des documents"
    category = CAT
    description = "Convertit entre formats bureautiques : DOCX, ODT, RTF, TXT, HTML, XLSX, ODS, CSV, PPTX, ODP (LibreOffice)."
    keywords = "word docx odt excel xlsx csv format"
    extensions = OFFICE_EXT
    options = [Opt("fmt", "Convertir en", "choice", "docx",
                   [("docx", "Word (DOCX)"), ("odt", "OpenDocument texte (ODT)"), ("rtf", "RTF"), ("txt", "Texte brut"),
                    ("html", "HTML"), ("epub", "EPUB"), ("xlsx", "Excel (XLSX)"), ("ods", "OpenDocument tableur (ODS)"),
                    ("csv", "CSV"), ("pptx", "PowerPoint (PPTX)"), ("odp", "OpenDocument présentation (ODP)")])]

    def needs_install(self, paths, opts):
        return ["libreoffice"]

    def process(self, job, path, o, out):
        target = {"txt": "txt:Text (encoded):UTF8", "csv": "csv:Text - txt - csv (StarCalc):44,34,76"}.get(o["fmt"], o["fmt"])
        return soffice_convert(job, path, target, out)


@register
class PdfToWord(BatchTool):
    id = "pdf-to-word"
    name = "PDF en Word"
    category = CAT
    description = ("Transforme un PDF en document Word modifiable (texte et images). Avec LibreOffice, la mise en "
                   "page est mieux conservée et l'ODT est disponible.")
    keywords = "docx modifier éditer convertir"
    extensions = ("pdf",)
    options = [Opt("fmt", "Format", "choice", "docx", [("docx", "Word (DOCX)"), ("odt", "OpenDocument (ODT)")])]

    def needs_install(self, paths, opts):
        return ["libreoffice"] if opts.get("fmt") == "odt" else []

    def process(self, job, path, o, out):
        if o["fmt"] == "docx" and not find_exe("soffice"):
            from .office_native import pdf_to_docx

            job.log(f"{path.name} : conversion intégrée (texte et images, mise en page simplifiée).")
            return pdf_to_docx(job, path, out_path(out, path, ".docx"))
        target = "docx:MS Word 2007 XML" if o["fmt"] == "docx" else "odt"
        return soffice_convert(job, path, target, out, infilter="writer_pdf_import")


CSS = """
body { font-family: 'Noto Sans','Segoe UI','DejaVu Sans',sans-serif; font-size: 11pt; line-height: 140%; }
h1 { font-size: 22pt; } h2 { font-size: 17pt; } h3 { font-size: 14pt; }
code, pre { font-family: 'DejaVu Sans Mono','Consolas',monospace; font-size: 9.5pt; background-color: #f3f3f3; }
blockquote { color: #555555; margin-left: 12px; }
table { border-collapse: collapse; } td, th { border: 1px solid #999999; padding: 4px; }
"""


def markdown_document(path: Path) -> QTextDocument:
    doc = QTextDocument()
    doc.setDefaultStyleSheet(CSS)
    from .files_extra import read_text_any

    text, _ = read_text_any(path)
    # Qt ignore les images sans texte alternatif (« ![](photo.png) ») : on leur en donne un, vide en apparence
    text = text.replace("![](", "![ ](")
    doc.setMarkdown(text)
    doc.setBaseUrl(QUrl.fromLocalFile(str(path.parent) + "/"))
    # repasse par le HTML pour que la feuille de style s'applique
    html = doc.toHtml()
    doc2 = QTextDocument()
    doc2.setDefaultStyleSheet(CSS)
    doc2.setBaseUrl(QUrl.fromLocalFile(str(path.parent) + "/"))
    doc2.setHtml(html)
    return doc2


@register
class MarkdownToPdf(BatchTool):
    id = "md-to-pdf"
    name = "Markdown en PDF / HTML"
    category = CAT
    description = "Met en page des fichiers Markdown (.md) en PDF ou en page HTML autonome."
    keywords = "md markdown readme notes"
    extensions = ("md", "markdown", "txt")
    options = [
        Opt("fmt", "Format", "choice", "pdf", [("pdf", "PDF"), ("html", "HTML")]),
        Opt("page", "Taille de page", "choice", "a4", [("a4", "A4"), ("letter", "US Letter")], visible_if=("fmt", ("pdf",))),
        Opt("margin", "Marges", "int", 18, minimum=0, maximum=50, suffix=" mm", visible_if=("fmt", ("pdf",))),
    ]

    def process(self, job, path, o, out):
        doc = markdown_document(path)
        if o["fmt"] == "html":
            dest = out_path(out, path, ".html")
            dest.write_text(doc.toHtml(), encoding="utf-8")
            return dest
        dest = out_path(out, path, ".pdf")
        w = QPdfWriter(str(dest))
        w.setResolution(300)
        size = QPageSize(QPageSize.PageSizeId.A4 if o["page"] == "a4" else QPageSize.PageSizeId.Letter)
        m = o["margin"]
        w.setPageLayout(QPageLayout(size, QPageLayout.Orientation.Portrait, QMarginsF(m, m, m, m),
                                    QPageLayout.Unit.Millimeter))
        w.setTitle(path.stem)
        w.setCreator("OpenToolbox")
        doc.print_(w)
        return dest
