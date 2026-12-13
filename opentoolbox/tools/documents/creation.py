"""Documents : factures / devis, texte → PDF, CSV → Excel, sous-titres, publipostage."""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

from PySide6.QtCore import QDate, QMarginsF, QSettings, Qt, QUrl
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (
    QDateEdit, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...core import BatchTool, Opt, Tool, ToolError, error, header, info, out_path, output_root, panel, reveal, safe_name, \
    unique_path
from .. import register
from .conversion import soffice_convert
from ...i18n import tr

CAT = "Documents"


def absolute_images(html_text: str, base: Path) -> str:
    """Remplace les chemins d'images relatifs par des URL file:// absolues."""
    import re
    from urllib.parse import unquote

    def fix(m):
        src = m.group(2).strip()
        low = src.replace("\\", "/").lower()
        # adresses web, partages réseau (« //serveur », « file://serveur/… ») : l'image est retirée
        if low.startswith("//") or (re.match(r"^[a-z][a-z0-9+.-]*:", low) and not low.startswith(("data:", "file:///"))):
            return f"{m.group(1)}{m.group(3)}"
        if re.match(r"^[a-z][a-z0-9+.-]*:", src, re.I) or src.startswith(("/", "\\")):
            return m.group(0)
        p = (base / unquote(src)).resolve()
        return f"{m.group(1)}{p.as_uri()}{m.group(3)}" if p.is_file() else m.group(0)

    return re.sub(r"""(<img\b[^>]*?\bsrc=["'])([^"']+)(["'])""", fix, html_text, flags=re.I)


def html_to_pdf(html_text: str, dest: Path, margin_mm: float = 15, landscape: bool = False, base: Path | None = None,
                title: str = "") -> Path:
    doc = QTextDocument()
    if base:
        doc.setBaseUrl(QUrl.fromLocalFile(str(base) + "/"))
        html_text = absolute_images(html_text, base)  # Qt ne résout pas les chemins relatifs à l'impression
    doc.setHtml(html_text)
    w = QPdfWriter(str(dest))
    w.setResolution(300)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                QPageLayout.Orientation.Landscape if landscape else QPageLayout.Orientation.Portrait,
                                QMarginsF(margin_mm, margin_mm, margin_mm, margin_mm), QPageLayout.Unit.Millimeter))
    w.setTitle(title or dest.stem)
    w.setCreator("OpenToolbox")
    doc.print_(w)
    return dest


def eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


# --------------------------------------------------------------------------- factures et devis


@register
class InvoiceMaker(Tool):
    id = "invoice"
    french_only = True  # page en français : barèmes et documents propres à la France
    name = "Créer une facture ou un devis"
    category = CAT
    description = "Remplissez vos coordonnées, le client et les lignes : OpenToolbox produit un PDF propre avec totaux HT, TVA et TTC."
    keywords = "facture devis pdf auto-entrepreneur freelance client tva ht ttc micro-entreprise"

    def create_widget(self):
        return InvoicePage(self)


class InvoicePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.s = QSettings()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        top = QHBoxLayout()
        box1, b1 = panel("Vous")
        self.me = QPlainTextEdit(self.s.value("invoice/me", "Votre nom / société\nAdresse\nCode postal Ville\nSIRET : \n"
                                              "E-mail / téléphone", type=str))
        self.me.setMaximumHeight(120)
        b1.addWidget(self.me)
        box2, b2 = panel("Client")
        self.client = QPlainTextEdit()
        self.client.setPlaceholderText("Nom du client\nAdresse\nCode postal Ville")
        self.client.setMaximumHeight(120)
        b2.addWidget(self.client)
        top.addWidget(box1)
        top.addWidget(box2)
        lay.addLayout(top)
        box3, b3 = panel("Document")
        g = QGridLayout()
        from PySide6.QtWidgets import QComboBox

        self.kind = QComboBox()
        self.kind.addItems(["Facture", "Devis", "Facture d'acompte", "Avoir"])
        self.number = QLineEdit(self.s.value("invoice/next", f"{dt.date.today():%Y}-001", type=str))
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.due = QLineEdit("À réception")
        self.vat = QComboBox()
        for lab, r in (("20 %", 20.0), ("10 %", 10.0), ("5,5 %", 5.5), ("2,1 %", 2.1),
                       ("Pas de TVA (micro-entreprise)", 0.0)):
            self.vat.addItem(lab, r)
        self.vat.setCurrentIndex(int(self.s.value("invoice/vat", 0, type=int)))
        for i, (lab, wd) in enumerate((("Type", self.kind), ("Numéro", self.number), ("Date", self.date),
                                       ("Échéance / validité", self.due), ("TVA", self.vat))):
            g.addWidget(QLabel(lab), i // 3, (i % 3) * 2)
            g.addWidget(wd, i // 3, (i % 3) * 2 + 1)
        b3.addLayout(g)
        lay.addWidget(box3)
        self.table = QTableWidget(3, 3)
        self.table.setHorizontalHeaderLabels(["Désignation", "Quantité", "Prix unitaire HT"])
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(0, self.table.horizontalHeader().ResizeMode.Stretch)
        self.table.setMinimumHeight(170)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        add = QPushButton("＋ Ligne")
        add.clicked.connect(lambda: self.table.insertRow(self.table.rowCount()))
        rm = QPushButton("− Ligne")
        rm.clicked.connect(lambda: self.table.removeRow(max(0, self.table.currentRow() if self.table.currentRow() >= 0
                                                             else self.table.rowCount() - 1)))
        self.total = QLabel()
        self.total.setStyleSheet("font-weight: 600;")
        row.addWidget(add)
        row.addWidget(rm)
        row.addStretch()
        row.addWidget(self.total)
        lay.addLayout(row)
        self.notes = QLineEdit(self.s.value("invoice/notes", "Paiement par virement — IBAN : ", type=str))
        self.notes.setPlaceholderText("Conditions de paiement, IBAN, mentions…")
        lay.addWidget(self.notes)
        gen = QPushButton("📄  Générer le PDF")
        gen.setProperty("primary", True)
        gen.clicked.connect(self.generate)
        lay.addWidget(gen, 0, Qt.AlignmentFlag.AlignRight)
        self.table.itemChanged.connect(self.update_total)
        self.vat.currentIndexChanged.connect(self.update_total)
        self.update_total()

    @staticmethod
    def num(t: str) -> float:
        t = (t or "").replace(" ", "").replace("€", "").replace(",", ".")
        return float(t) if t else 0.0

    def lines(self):
        out = []
        for r in range(self.table.rowCount()):
            cells = [self.table.item(r, c).text() if self.table.item(r, c) else "" for c in range(3)]
            if not any(x.strip() for x in cells):
                continue
            try:
                q = self.num(cells[1]) if cells[1].strip() else 1.0
                p = self.num(cells[2])
            except ValueError:
                raise ToolError(f"ligne {r + 1} : quantité ou prix invalide.")
            out.append((cells[0].strip(), q, p))
        return out

    def update_total(self):
        try:
            ht = sum(q * p for _, q, p in self.lines())
        except ToolError as e:
            self.total.setText(f"⚠ {e}")
            return
        rate = self.vat.currentData() / 100
        self.total.setText(f"Total HT {eur(ht)}   •   TVA {eur(ht * rate)}   •   TTC {eur(ht * (1 + rate))}")

    def generate(self):
        try:
            lines = self.lines()
        except ToolError as e:
            error(self, str(e))
            return
        if not lines:
            error(self, "Ajoutez au moins une ligne.")
            return
        rate = self.vat.currentData()
        ht = sum(q * p for _, q, p in lines)
        tva = ht * rate / 100
        esc = lambda t: html.escape(t).replace("\n", "<br>")  # noqa: E731
        rows = "".join(f"<tr><td>{esc(d)}</td><td align=right>{f'{q:g}'.replace('.', ',')}</td>"
                       f"<td align=right>{eur(p)}</td><td align=right>{eur(q * p)}</td></tr>" for d, q, p in lines)
        kind = self.kind.currentText()
        d = self.date.date()
        vat_line = (f"<tr><td>TVA {self.vat.currentText()}</td><td align=right>{eur(tva)}</td></tr>" if rate else
                    "<tr><td colspan=2><i>TVA non applicable, art. 293 B du CGI</i></td></tr>")
        due_label = "Validité" if kind == "Devis" else "Échéance"
        sign = ("<p style='margin-top:30px'>Bon pour accord (date, signature) :</p>" if kind == "Devis" else "")
        doc = f"""<html><body style="font-family:'Noto Sans','Segoe UI',sans-serif;font-size:10pt">
<table width=100%><tr><td valign=top>{esc(self.me.toPlainText())}</td>
<td valign=top align=right><span style="font-size:22pt;font-weight:bold;color:#4f46e5">{html.escape(kind.upper())}</span><br>
N° {html.escape(self.number.text())}<br>Date : {d.toString('dd/MM/yyyy')}<br>{due_label} : {html.escape(self.due.text())}</td></tr></table>
<br><table width=100%><tr><td width=55%></td><td style="background:#f3f4f6;padding:10px">
<b>Client</b><br>{esc(self.client.toPlainText())}</td></tr></table><br><br>
<table width=100% cellspacing=0 cellpadding=6 style="border-collapse:collapse">
<tr style="background:#4f46e5;color:white"><th align=left>Désignation</th><th align=right>Qté</th>
<th align=right>Prix unitaire HT</th><th align=right>Total HT</th></tr>{rows}</table><br>
<table width=100%><tr><td width=55%></td><td><table width=100% cellpadding=4>
<tr><td>Total HT</td><td align=right>{eur(ht)}</td></tr>{vat_line}
<tr style="font-size:12pt;font-weight:bold"><td>Total TTC</td><td align=right>{eur(ht + tva)}</td></tr></table></td></tr></table>
<br><br><p>{esc(self.notes.text())}</p>{sign}
<p style="color:#888;font-size:8pt">En cas de retard de paiement, indemnité forfaitaire pour frais de recouvrement : 40 €.</p>
</body></html>"""
        folder = output_root()
        folder.mkdir(parents=True, exist_ok=True)
        client = safe_name(self.client.toPlainText().strip().splitlines()[0]) if self.client.toPlainText().strip() else ""
        dest = unique_path(folder / f"{kind} {safe_name(self.number.text())}{' - ' + client if client else ''}.pdf")
        html_to_pdf(doc, dest, 15, title=f"{kind} {self.number.text()}")
        # mémorise les infos et propose le numéro suivant
        self.s.setValue("invoice/me", self.me.toPlainText())
        self.s.setValue("invoice/notes", self.notes.text())
        self.s.setValue("invoice/vat", self.vat.currentIndex())
        m = re.search(r"(\d+)(?!.*\d)", self.number.text())
        if m:
            nxt = self.number.text()[:m.start()] + str(int(m.group(1)) + 1).zfill(len(m.group(1))) + self.number.text()[m.end():]
            self.s.setValue("invoice/next", nxt)
            self.number.setText(nxt)
        info(self, f"PDF créé :\n{dest}")
        reveal(dest)


# --------------------------------------------------------------------------- conversions


@register
class TextToPdf(BatchTool):
    id = "text-to-pdf"
    name = "Texte ou page HTML en PDF"
    category = CAT
    description = "Met en page des fichiers .txt (code, notes, logs) ou .html simples en PDF, avec numéros de ligne en option."
    keywords = "txt html pdf imprimer code texte log convertir"
    extensions = ("txt", "log", "html", "htm", "py", "js", "ts", "json", "xml", "csv", "ini", "conf", "sh", "c", "cpp",
                  "java", "css", "sql", "yaml", "yml", "srt", "nfo", "rs", "go")
    options = [
        Opt("font", "Police (texte)", "choice", "mono", [("mono", "Chasse fixe (code)"), ("sans", "Normale")]),
        Opt("size", "Taille", "int", 9, minimum=5, maximum=24, suffix=" pt"),
        Opt("numbers", "Numéroter les lignes", "bool", False),
        Opt("landscape", "Paysage", "bool", False),
        Opt("title", "Nom du fichier en en-tête", "bool", True),
    ]

    def process(self, job, path, o, out):
        from ..fichiers.dossiers import read_text_any

        text, _ = read_text_any(path)
        dest = out_path(out, path, ".pdf")
        if path.suffix.lower() in (".html", ".htm"):
            return html_to_pdf(text, dest, 15, o["landscape"], path.parent, path.stem)
        family = "'DejaVu Sans Mono','Consolas','Courier New',monospace" if o["font"] == "mono" else "'Noto Sans','Segoe UI',sans-serif"
        lines = text.replace("\r\n", "\n").split("\n")
        width = len(str(len(lines)))
        body = "\n".join((f"<span style='color:#999'>{str(i + 1).rjust(width)}  </span>" if o["numbers"] else "")
                         + html.escape(line) for i, line in enumerate(lines))
        head = (f"<p style='font-family:sans-serif;font-size:9pt;color:#666;border-bottom:1px solid #ccc'>"
                f"{html.escape(path.name)}</p>") if o["title"] else ""
        doc = (f"<html><body>{head}<pre style=\"font-family:{family};font-size:{o['size']}pt;white-space:pre-wrap\">"
               f"{body}</pre></body></html>")
        return html_to_pdf(doc, dest, 12, o["landscape"], title=path.stem)


@register
class CsvToExcel(BatchTool):
    id = "csv-to-xlsx"
    name = "CSV en classeur Excel"
    category = CAT
    description = "Convertit des CSV en .xlsx (séparateur et accents détectés) ; plusieurs CSV peuvent devenir les feuilles d'un seul classeur."
    keywords = "csv excel xlsx tableur feuille convertir classeur"
    extensions = ("csv", "tsv", "txt")
    combine = True
    options = [Opt("merge", "Regrouper tous les CSV dans un seul classeur (une feuille chacun)", "bool", False),
               Opt("types", "Reconnaître les nombres et les dates", "bool", True)]

    def process_all(self, job, paths, o, out):
        """Écrit un XLSX minimal (Office Open XML) sans dépendance externe."""
        import zipfile
        from xml.sax.saxutils import escape

        from ..fichiers.dossiers import read_text_any
        from ..texte.essentiels import _sniff_rows

        def col(n):
            s = ""
            n += 1
            while n:
                n, r = divmod(n - 1, 26)
                s = chr(65 + r) + s
            return s

        def sheet_xml(rows):
            out_rows = []
            for r, row in enumerate(rows):
                cells = []
                for c, v in enumerate(row):
                    ref = f"{col(c)}{r + 1}"
                    t = v.strip()
                    if o["types"] and r > 0 and re.fullmatch(r"-?\d+([.,]\d+)?", t) and not (len(t) > 1 and t[0] == "0" and t[1].isdecimal()) \
                            and sum(ch.isdecimal() for ch in t) <= 15:  # au-delà, Excel perd des chiffres : texte
                        cells.append(f'<c r="{ref}"><v>{t.replace(",", ".")}</v></c>')
                    elif o["types"] and r > 0 and (m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", t)):
                        try:
                            d = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                            serial = (d - dt.date(1899, 12, 30)).days
                            cells.append(f'<c r="{ref}" s="1"><v>{serial}</v></c>')
                        except ValueError:
                            cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(v)}</t></is></c>')
                    elif v != "":
                        style = ' s="2"' if r == 0 else ""
                        cells.append(f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{escape(v)}</t></is></c>')
                out_rows.append(f'<row r="{r + 1}">{"".join(cells)}</row>')
            return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/'
                    'spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
                    'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetData>'
                    + "".join(out_rows) + "</sheetData></worksheet>")

        def write_xlsx(dest, sheets):
            names = []
            for name, _ in sheets:
                n = re.sub(r"[\[\]:*?/\\]", "_", name)[:31] or "Feuille"
                while n in names:
                    n = n[:28] + f"_{len(names)}"
                names.append(n)
            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("[Content_Types].xml",
                           '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
                           'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                           'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override '
                           'PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                           'spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/'
                           'vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                           + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.'
                                     f'openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(len(sheets)))
                           + "</Types>")
                z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.'
                           'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.'
                           'openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                           '</Relationships>')
                z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.'
                           'openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/'
                           'officeDocument/2006/relationships"><sheets>'
                           + "".join(f'<sheet name="{escape(n)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                                     for i, n in enumerate(names)) + "</sheets></workbook>")
                z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="'
                           'http://schemas.openxmlformats.org/package/2006/relationships">'
                           + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/'
                                     f'2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                                     for i in range(len(sheets)))
                           + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/'
                             f'officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
                z.writestr("xl/styles.xml", '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.'
                           'openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" '
                           'formatCode="dd/mm/yyyy"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/>'
                           '</font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill>'
                           '<patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                           '</fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
                           '<cellXfs count="3"><xf/><xf numFmtId="164" applyNumberFormat="1"/><xf fontId="1" '
                           'applyFont="1"/></cellXfs></styleSheet>')
                for i, (_, rows) in enumerate(sheets):
                    z.writestr(f"xl/worksheets/sheet{i + 1}.xml", sheet_xml(rows))

        sheets = []
        for p in paths:
            job.check()
            text, _ = read_text_any(p)
            rows, delim = _sniff_rows(text, "auto")
            rows = [r for r in rows if any(c.strip() for c in r)]
            sheets.append((p.stem, rows))
            job.log(tr("{name} : {len_rows} lignes, séparateur « {v} »", name=p.name, len_rows=len(rows), v=delim if delim != chr(9) else 'tabulation'))
        if o["merge"] and len(sheets) > 1:
            dest = unique_path(out / "Classeur.xlsx")
            write_xlsx(dest, sheets)
            return dest
        res = []
        for p, sh in zip(paths, sheets):
            dest = out_path(out, p, ".xlsx")
            write_xlsx(dest, [sh])
            res.append(dest)
        return res


@register
class DocumentsToText(BatchTool):
    id = "doc-to-text"
    name = "Extraire le texte de documents"
    category = CAT
    description = "Récupère le texte brut de fichiers Word, OpenDocument, PowerPoint, EPUB, RTF ou HTML (via LibreOffice pour les formats Office)."
    keywords = "texte brut extraire word docx odt epub pptx rtf html contenu"
    extensions = ("doc", "docx", "odt", "rtf", "pptx", "ppt", "odp", "epub", "html", "htm", "pages", "wpd")

    def needs_install(self, paths, opts):
        native = (".html", ".htm", ".epub", ".docx", ".pptx")
        return ["libreoffice"] if any(p.suffix.lower() not in native for p in paths) else []

    def process(self, job, path, o, out):
        ext = path.suffix.lower()
        if ext in (".html", ".htm", ".epub", ".docx", ".pptx"):
            text = self.native(path)
            if text is not None:
                dest = out_path(out, path, ".txt")
                dest.write_text(text, encoding="utf-8")
                job.log(tr("{name} : {len} mots", name=path.name, len=len(text.split())))
                return dest
        if ext in (".pptx", ".ppt", ".odp"):
            return self.via_pdf(job, path, out)
        return soffice_convert(job, path, "txt:Text (encoded):UTF8", out)

    def via_pdf(self, job, path, out):
        import tempfile

        from pypdf import PdfReader

        with tempfile.TemporaryDirectory(prefix="otb-txt-") as tmp:
            pdf = soffice_convert(job, path, "pdf", Path(tmp))
            text = "\n\n".join((pg.extract_text() or "") for pg in PdfReader(str(pdf)).pages)
        dest = out_path(out, path, ".txt")
        dest.write_text(text, encoding="utf-8")
        return dest

    @staticmethod
    def native(path: Path) -> str | None:
        import zipfile

        def strip(xml: str, para: str) -> str:
            xml = re.sub(rf"</{para}>", "\n", xml)
            xml = re.sub(r"<(w:tab|a:tab)/>", "\t", xml)
            xml = re.sub(r"<br\s*/?>|</p>|</h\d>|</li>|</div>", "\n", xml, flags=re.I)
            xml = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", xml, flags=re.S | re.I)
            return html.unescape(re.sub(r"<[^>]+>", "", xml))

        try:
            if path.suffix.lower() in (".html", ".htm"):
                from ..fichiers.dossiers import read_text_any

                return re.sub(r"\n{3,}", "\n\n", strip(read_text_any(path)[0], "p")).strip() + "\n"
            z = zipfile.ZipFile(path)
            names = z.namelist()
            if path.suffix.lower() == ".docx":
                return strip(z.read("word/document.xml").decode("utf-8"), "w:p").strip() + "\n"
            if path.suffix.lower() == ".pptx":
                slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                                key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()))
                return "\n\n".join(f"— Diapositive {i + 1} —\n" + strip(z.read(n).decode("utf-8"), "a:p").strip()
                                   for i, n in enumerate(slides)) + "\n"
            # EPUB : chapitres dans l'ordre du « spine »
            opf = next(n for n in names if n.endswith(".opf"))
            o = z.read(opf).decode("utf-8", "replace")
            base = opf.rsplit("/", 1)[0] + "/" if "/" in opf else ""
            items = dict(re.findall(r'<item[^>]*id="([^"]+)"[^>]*href="([^"]+)"', o))
            items.update({k: v for v, k in re.findall(r'<item[^>]*href="([^"]+)"[^>]*id="([^"]+)"', o)})
            order = re.findall(r'<itemref[^>]*idref="([^"]+)"', o)
            parts = []
            for idref in order:
                href = items.get(idref)
                if href and (base + href) in names:
                    parts.append(strip(z.read(base + href).decode("utf-8", "replace"), "p").strip())
            return re.sub(r"\n{3,}", "\n\n", "\n\n".join(parts)) + "\n"
        except (KeyError, StopIteration, zipfile.BadZipFile, UnicodeDecodeError):
            return None


SUB_EXT = ("srt", "vtt", "ass", "ssa", "sub")


def parse_ts(t: str) -> float:
    t = t.strip().replace(",", ".")
    parts = t.split(":")
    parts = [0.0] * (3 - len(parts)) + [float(x) for x in parts]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def fmt_ts(s: float, vtt=False) -> str:
    s = max(0.0, s)
    h, rem = divmod(round(s * 1000), 3600_000)
    m, rem = divmod(rem, 60_000)
    sec, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d}{'.' if vtt else ','}{ms:03d}"


def parse_subs(text: str) -> list[tuple[float, float, str]]:
    text = text.replace("\r\n", "\n").lstrip("﻿")
    cues = []
    if re.search(r"^\[Events\]", text, re.M):  # ASS / SSA
        for line in text.splitlines():
            if line.startswith("Dialogue:"):
                f = line.split(",", 9)
                if len(f) == 10:
                    txt = re.sub(r"\{[^}]*\}", "", f[9]).replace("\\N", "\n").replace("\\n", "\n")
                    cues.append((parse_ts(f[1]), parse_ts(f[2]), txt))
        return cues
    for block in re.split(r"\n\s*\n", text):
        m = re.search(r"(\d*:?\d+:\d+[.,]\d+)\s*-->\s*(\d*:?\d+:\d+[.,]\d+)[^\n]*\n(.*)", block, re.S)
        if m:
            cues.append((parse_ts(m.group(1)), parse_ts(m.group(2)), m.group(3).strip()))
    return cues


@register
class SubtitleTool(BatchTool):
    id = "subtitles-edit"
    name = "Décaler / convertir des sous-titres"
    category = CAT
    description = "Resynchronise des sous-titres en avance ou en retard, change la vitesse (23,976 ↔ 25 i/s) et convertit SRT ↔ VTT ↔ texte."
    keywords = "sous-titres srt vtt ass décaler synchroniser retard avance convertir film série"
    extensions = SUB_EXT
    options = [
        Opt("shift", "Décalage", "float", 0.0, minimum=-36000, maximum=36000, step=0.1, suffix=" s",
            help="Positif = les sous-titres apparaissent plus tard"),
        Opt("fps", "Vitesse", "choice", "1", [("1", "Inchangée"), ("25/23.976", "23,976 → 25 images/s"),
                                              ("23.976/25", "25 → 23,976 images/s"), ("25/24", "24 → 25 images/s"),
                                              ("24/25", "25 → 24 images/s")]),
        Opt("fmt", "Format de sortie", "choice", "same", [("same", "Identique (SRT si ASS)"), ("srt", "SRT"), ("vtt", "WebVTT"),
                                                          ("txt", "Texte seul (transcription)")]),
    ]

    def process(self, job, path, o, out):
        from ..fichiers.dossiers import read_text_any

        cues = parse_subs(read_text_any(path)[0])
        if not cues:
            raise ToolError(tr("aucun sous-titre reconnu dans ce fichier."))
        a, _, b = o["fps"].partition("/")
        k = float(b) / float(a) if b else 1.0  # facteur sur les horodatages
        cues = [((s * k) + o["shift"], (e * k) + o["shift"], t) for s, e, t in cues]
        neg = sum(1 for s, e, _ in cues if e <= 0)
        cues = [(max(0.0, s), e, t) for s, e, t in cues if e > 0]
        fmt = o["fmt"] if o["fmt"] != "same" else ("vtt" if path.suffix.lower() == ".vtt" else "srt")
        if fmt == "txt":
            body = "\n".join(re.sub(r"<[^>]+>", "", t) for _, _, t in cues)
        elif fmt == "vtt":
            body = "WEBVTT\n\n" + "\n\n".join(f"{fmt_ts(s, True)} --> {fmt_ts(e, True)}\n{t}" for s, e, t in cues)
        else:
            body = "\n\n".join(f"{i}\n{fmt_ts(s)} --> {fmt_ts(e)}\n{t}" for i, (s, e, t) in enumerate(cues, 1))
        tag = f" ({o['shift']:+g} s)".replace(".", ",") if o["shift"] else ""
        dest = out_path(out, path, "." + fmt, tag)
        dest.write_text(body + "\n", encoding="utf-8")
        job.log(tr("{name} : {len_cues} sous-titres", name=path.name, len_cues=len(cues)) + (tr(", {neg} supprimé(s) (avant le début)", neg=neg) if neg else ""))
        return dest


@register
class MailMerge(BatchTool):
    id = "mail-merge"
    name = "Publipostage (documents personnalisés)"
    category = CAT
    description = ("Génère un document par ligne d'un tableau CSV à partir d'un modèle texte, HTML ou Markdown contenant "
                   "des champs {{nom}}, {{adresse}}… : attestations, courriers, badges, diplômes.")
    keywords = "publipostage modèle csv champs lettre courrier attestation diplôme badge personnalisé fusion"
    extensions = ("csv", "tsv")
    combine = True
    drop_text = "Déposez le fichier CSV des destinataires"
    options = [
        Opt("template", "Modèle", "file", file_filter="Modèles (*.txt *.html *.htm *.md)"),
        Opt("fmt", "Produire", "choice", "pdf", [("pdf", "Un PDF par ligne"), ("onepdf", "Un seul PDF (une page par ligne)"),
                                                 ("txt", "Fichiers texte")]),
        Opt("name", "Nom des fichiers", "str", "{{nom}}", help="Peut contenir des champs, ex. « Attestation {{nom}} »"),
    ]

    def validate(self, o):
        return None if o["template"] and Path(o["template"]).is_file() else tr("Choisissez le fichier modèle.")

    def process_all(self, job, paths, o, out):
        from ..fichiers.dossiers import read_text_any
        from ..texte.essentiels import _sniff_rows

        tpl_path = Path(o["template"])
        tpl, _ = read_text_any(tpl_path)
        is_html = tpl_path.suffix.lower() in (".html", ".htm")
        is_md = tpl_path.suffix.lower() == ".md"
        rows, _ = _sniff_rows(read_text_any(paths[0])[0], "auto")
        rows = [r for r in rows if any(c.strip() for c in r)]
        if len(rows) < 2:
            raise ToolError(tr("le CSV doit contenir une ligne d'en-tête et au moins une ligne de données."))
        head = [h.strip() for h in rows[0]]
        fields = set(re.findall(r"\{\{\s*([^}]+?)\s*\}\}", tpl))
        missing = [f for f in fields if f not in head]
        if missing:
            job.log(tr("⚠ Champs du modèle absents du CSV : {join_missing} (colonnes : {join_head})", join_missing=', '.join(missing), join_head=', '.join(head)))

        def fill(text, rec, escape_html):
            def rep(m):
                v = rec.get(m.group(1).strip(), m.group(0))
                return html.escape(v) if escape_html else v
            return re.sub(r"\{\{\s*([^}]+?)\s*\}\}", rep, text)

        def to_html(text):
            if is_html:
                return text
            if is_md:
                d = QTextDocument()
                d.setMarkdown(text)
                return d.toHtml()
            return f"<pre style=\"font-family:'Noto Sans',sans-serif;font-size:11pt;white-space:pre-wrap\">{html.escape(text)}</pre>"

        res, pages = [], []
        records = [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in rows[1:]]
        for i, rec in enumerate(records):
            job.check()
            job.fraction(i / len(records))
            body = fill(tpl, rec, is_html)
            fname = safe_name(fill(o["name"], rec, False).strip() or f"Document {i + 1}")
            if o["fmt"] == "txt":
                dest = unique_path(out / f"{fname}{tpl_path.suffix if not is_html else '.html'}")
                dest.write_text(body, encoding="utf-8")
                res.append(dest)
            elif o["fmt"] == "pdf":
                dest = unique_path(out / f"{fname}.pdf")
                html_to_pdf(to_html(body), dest, 18, base=tpl_path.parent)
                res.append(dest)
            else:
                pages.append(to_html(body))
        if o["fmt"] == "onepdf":
            dest = unique_path(out / f"{safe_name(tpl_path.stem)} - publipostage.pdf")
            joined = "<div style='page-break-after:always'></div>".join(
                re.sub(r"(?is)^.*?<body[^>]*>|</body>.*$", "", p) for p in pages)
            html_to_pdf(f"<html><body>{joined}</body></html>", dest, 18, base=tpl_path.parent)
            res.append(dest)
        job.log(tr("{len_records} document(s) générés", len_records=len(records)))
        return res


__all__ = ["QDoubleSpinBox", "QFormLayout", "QTableWidgetItem", "QWidget", "json"]
