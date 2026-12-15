"""Conversion de documents (LibreOffice) et Markdown."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from ...core import LIBREOFFICE_HINT, BatchTool, Opt, ToolError, find_exe, out_path, require_exe
from .. import register
from ...i18n import N_, tr

CAT = "Documents"
OFFICE_EXT = ("doc", "docx", "odt", "rtf", "txt", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp",
              "pages", "numbers", "key", "wpd", "vsd", "pub", "html", "htm", "epub", "md")


def _looks_binary(head: bytes) -> bool:
    """Octets de contrôle (hors tabulations et retours à la ligne) : pas du texte (HTML, CSV…)."""
    ctrl = sum(b < 32 and b not in (9, 10, 13, 12) for b in head)
    return b"\x00" in head or ctrl > len(head) // 20


ZIP_FORMATS = {"docx", "xlsx", "pptx", "docm", "xlsm", "pptm", "odt", "ods", "odp", "odg"}


def check_office_input(path: Path) -> None:
    """Refuse un fichier vide ou dont le contenu ne correspond pas à l'extension. Sans cela, Microsoft Word ouvre
    n'importe quoi comme du texte et « convertit » un fichier abîmé en document de charabia, sans erreur.
    Les anciens formats (.doc, .xls…) ne sont pas vérifiés : ils sont souvent du HTML ou du RTF renommé, que Word
    et LibreOffice ouvrent correctement."""
    try:
        with open(path, "rb") as f:
            head = f.read(1024)
    except OSError as e:
        raise ToolError(tr("lecture impossible : {e}", e=e)) from None
    if not head:
        raise ToolError(tr("le fichier est vide."))
    ext = path.suffix.lower().lstrip(".")
    if ext == "pdf" and b"%PDF-" not in head:
        raise ToolError(tr("ce fichier n'est pas un PDF valide (contenu abîmé ou autre format)."))
    # Un document protégé par mot de passe ou une étiquette de confidentialité est un conteneur OLE (CFB), pas un
    # zip ; un export HTML ou CSV nommé .xlsx est du texte : les deux s'ouvrent dans Office. Seul un contenu binaire
    # qui n'est ni l'un ni l'autre est refusé.
    if (ext in ZIP_FORMATS and not head.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0"))
            and _looks_binary(head)):
        raise ToolError(tr("ce fichier n'est pas un document .{ext} valide (contenu abîmé ou autre format renommé).", ext=ext))


def soffice_convert(job, path: Path, target: str, out: Path, infilter: str | None = None,
                    _cleaned: bool = False) -> Path:
    """Convertit avec Microsoft Office s'il est installé et sait le faire (rendu le plus fidèle), sinon avec
    LibreOffice. target : extension, éventuellement suivie du filtre LibreOffice (« txt:Text (encoded):UTF8 »).
    Hors ligne, les ressources distantes d'un HTML sont retirées AVANT de le confier à Word ou à LibreOffice."""
    from ... import components

    if not _cleaned:
        check_office_input(path)
    if components.OFFLINE and not _cleaned and path.suffix.lower() in (".html", ".htm", ".xhtml"):
        import re

        from ..fichiers.dossiers import read_text_any

        clean = re.sub(r"""(\b(?:src|href|background|data)\s*=\s*["']?)\s*(?:https?:|ftp:|//|\\\\)[^"'\s>]*""", r"\1",
                       read_text_any(path)[0], flags=re.I)
        clean = re.sub(r"""url\(\s*["']?\s*(?:https?:|//|\\\\)[^)]*\)""", "none", clean, flags=re.I)
        with tempfile.TemporaryDirectory(prefix="otb-html-") as tmp:
            safe = Path(tmp) / path.name
            safe.write_text(clean, encoding="utf-8")
            res = soffice_convert(job, safe, target, Path(tmp), infilter, _cleaned=True)
            return Path(shutil.copy2(res, out_path(out, path, res.suffix)))
    from .office_bridge import ms_office_convert, office_can, remote_resources

    ext = target.split(":")[0]
    if office_can(path, ext) and remote_resources(path):
        job.log(tr("{name} : le document charge des ressources extérieures (modèle, image liée…) : conversion avec "
                   "LibreOffice, qui ne les charge pas.", name=path.name))
    elif office_can(path, ext):
        try:
            return ms_office_convert(job, path, ext, out_path(out, path, "." + ext))
        except ToolError as e:
            if "mot de passe" in str(e) or not find_exe("soffice"):
                raise
            job.log(tr("{name} : {e} Nouvel essai avec LibreOffice…", name=path.name, e=e))
    exe = require_exe("soffice", LIBREOFFICE_HINT)
    with tempfile.TemporaryDirectory(prefix="otb-lo-") as profile, tempfile.TemporaryDirectory(prefix="otb-out-") as tmp:
        harden_profile(Path(profile))
        args = [exe, f"-env:UserInstallation={QUrl.fromLocalFile(profile).toString()}", "--headless",
                "--norestore", "--convert-to", target, "--outdir", tmp]
        if infilter:
            args.insert(3, f"--infilter={infilter}")
        job.exec_cmd([*args, str(path)])
        produced = list(Path(tmp).iterdir())
        if not produced:
            raise ToolError(tr("LibreOffice n'a produit aucun fichier (format non pris en charge ?)."))
        src = produced[0]
        dest = out_path(out, path, src.suffix)
        dest.write_bytes(src.read_bytes())
        return dest


LO_HARDENING = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop></item>
</oor:items>
"""


def harden_profile(profile: Path) -> None:
    """Profil LibreOffice jetable : aucune macro, aucun lien suivi depuis un document non fiable. LibreOffice sans
    fenêtre ne charge déjà aucune ressource liée (vérifié par tests/office_links_test.py) : défense en profondeur."""
    (profile / "user").mkdir(parents=True, exist_ok=True)
    (profile / "user" / "registrymodifications.xcu").write_text(LO_HARDENING, encoding="utf-8")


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
        from .office_natif import NATIVE_PDF

        return ["libreoffice"] if any(p.suffix.lower() not in NATIVE_PDF for p in paths) else []

    def process(self, job, path, o, out):
        from .office_natif import NATIVE_PDF, native_pdf

        if not find_exe("soffice") and path.suffix.lower() in NATIVE_PDF:
            job.log(tr("{name} : conversion intégrée (mise en page simplifiée ; LibreOffice, installable depuis Aide › Composants, donne un rendu plus fidèle).", name=path.name))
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
        from .office_bridge import can_convert

        return [] if all(can_convert(p, opts["fmt"]) for p in paths) else ["libreoffice"]

    def process(self, job, path, o, out):
        src, dst = doc_family(path.suffix), DOC_FAMILY_OUT.get(o["fmt"])
        if src and dst and src != dst:
            raise ToolError(tr("un {FAMILY_LABEL} ne peut pas devenir un {FAMILY_LABEL2} : choisissez {join}.", FAMILY_LABEL=tr(FAMILY_LABEL[src]), FAMILY_LABEL2=tr(FAMILY_LABEL[dst]), join=', '.join(k.upper() for k, v in DOC_FAMILY_OUT.items() if v == src)))
        if path.suffix.lower() == ".md":  # LibreOffice ne lit pas le Markdown : on passe par une page HTML
            with tempfile.TemporaryDirectory(prefix="otb-md-") as tmp:
                html = Path(tmp) / f"{path.stem}.html"
                html.write_text(markdown_document(path).toHtml(), encoding="utf-8")
                res = self.process(job, html, o, out)
                return res
        target = {"txt": "txt:Text (encoded):UTF8", "csv": "csv:Text - txt - csv (StarCalc):44,34,76",
                  "docx": "docx:MS Word 2007 XML", "odt": "odt:writer8"}.get(o["fmt"], o["fmt"])
        infilter = "HTML (StarWriter)" if path.suffix.lower() in (".html", ".htm") else None
        return soffice_convert(job, path, target, out, infilter)


DOC_FAMILY_IN = {**{e: "text" for e in ("doc", "docx", "odt", "rtf", "txt", "html", "htm", "epub", "md", "wpd", "pages")},
                 **{e: "sheet" for e in ("xls", "xlsx", "ods", "csv", "numbers")},
                 **{e: "slides" for e in ("ppt", "pptx", "odp", "key")}}
DOC_FAMILY_OUT = {"docx": "text", "odt": "text", "rtf": "text", "txt": "text", "html": "text", "epub": "text",
                  "xlsx": "sheet", "ods": "sheet", "csv": "sheet", "pptx": "slides", "odp": "slides"}
FAMILY_LABEL = {"text": N_("document texte"), "sheet": N_("tableur"), "slides": N_("présentation")}


def doc_family(suffix: str) -> str | None:
    return DOC_FAMILY_IN.get(suffix.lower().lstrip("."))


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
            from .office_natif import pdf_to_docx

            job.log(tr("{name} : conversion intégrée (texte et images, mise en page simplifiée).", name=path.name))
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
    from ..fichiers.dossiers import read_text_any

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
