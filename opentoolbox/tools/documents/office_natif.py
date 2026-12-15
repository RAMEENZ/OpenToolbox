"""Conversions bureautiques intégrées, utilisées quand LibreOffice n'est pas installé.

Mise en page simplifiée mais aucune installation : Word (.docx) et Excel (.xlsx) vers PDF, CSV, texte,
Markdown et HTML vers PDF, et PDF vers Word.
"""
from __future__ import annotations

import html
import re
import tempfile
from typing import Any
from pathlib import Path

from ...core import ToolError
from ...i18n import tr

NATIVE_PDF = (".docx", ".xlsx", ".xlsm", ".csv", ".txt", ".md", ".markdown", ".html", ".htm")
PAGE_PX = 640  # largeur utile d'une page A4 (marges de 20 mm) en pixels CSS

CSS = """
body { font-family: 'Noto Sans','Segoe UI','DejaVu Sans',sans-serif; font-size: 11pt; line-height: 135%; }
h1 { font-size: 20pt; } h2 { font-size: 16pt; } h3 { font-size: 13pt; }
table { border-collapse: collapse; } td, th { border: 1px solid #b0b0b0; padding: 3px 5px; }
th { background-color: #eef0f4; }
"""


def _wrap(body: str, title: str = "") -> str:
    return (f"<html><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>{CSS}</style></head>"
            f"<body>{body}</body></html>")


def _table(rows: list[list], header: bool = True) -> str:
    out = ["<table width='100%' cellspacing='0'>"]
    for i, row in enumerate(rows):
        tag = "th" if header and i == 0 else "td"
        cells = []
        for v in row:
            num = isinstance(v, (int, float)) and not isinstance(v, bool)
            align = " align='right'" if num else ""
            cells.append(f"<{tag}{align}>{html.escape(_fmt(v))}</{tag}>")
        out.append("<tr>" + "".join(cells) + "</tr>")
    out.append("</table>")
    return "".join(out)


def _fmt(v) -> str:
    import datetime as dt

    if v is None:
        return ""
    if isinstance(v, bool):
        return "VRAI" if v else "FAUX"
    if isinstance(v, float):
        if abs(v) >= 1e15:
            return f"{v:g}".replace(".", ",")
        return f"{v:,.2f}".replace(",", " ").replace(".", ",").rstrip("0").rstrip(",")
    if isinstance(v, int):
        return f"{v:,}".replace(",", " ")
    if isinstance(v, dt.datetime):
        return v.strftime("%d/%m/%Y %H:%M") if (v.hour or v.minute) else v.strftime("%d/%m/%Y")
    if isinstance(v, dt.date):
        return v.strftime("%d/%m/%Y")
    return str(v)


def _trim(rows: list[list]) -> list[list]:
    """Retire les lignes et colonnes vides en fin de feuille."""
    rows = [list(r) for r in rows]
    while rows and all(v in (None, "") for v in rows[-1]):
        rows.pop()
    width = max((max((i + 1 for i, v in enumerate(r) if v not in (None, "")), default=0) for r in rows), default=0)
    return [r[:width] + [None] * (width - len(r[:width])) for r in rows]


def docx_html(path: Path, img_dir: Path) -> str:
    import mammoth
    from PIL import Image

    count = [0]

    def save_image(image):
        count[0] += 1
        ext = (image.content_type or "image/png").split("/")[-1].replace("jpeg", "jpg").replace("x-emf", "emf")
        f = img_dir / f"img{count[0]}.{ext}"
        with image.open() as src:
            f.write_bytes(src.read())
        attrs = {"src": f.name}
        try:
            with Image.open(f) as im:
                if im.width > PAGE_PX:
                    attrs["width"] = str(PAGE_PX)
        except OSError:
            return {}  # format non affichable (EMF/WMF) : ignoré
        return attrs

    with open(path, "rb") as fh:
        # external_file_access=False : une image « liée » ne peut pas faire lire un fichier de l'ordinateur
        # (CVE-2025-11849) ; seules les images contenues dans le document sont reprises
        res = mammoth.convert_to_html(fh, convert_image=mammoth.images.img_element(save_image),
                                      external_file_access=False,
                                      style_map="p[style-name='Title'] => h1.title:fresh\n"
                                                "p[style-name='Subtitle'] => h2:fresh")
    return res.value


def xlsx_html(path: Path) -> tuple[str, bool]:
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    parts, wide = [], False
    try:
        for ws in wb.worksheets:
            if getattr(ws, "sheet_state", "visible") != "visible":
                continue
            rows = _trim([list(r) for _, r in zip(range(20000), ws.iter_rows(values_only=True))])
            if not rows:
                continue
            wide |= len(rows[0]) > 6
            title = f"<h2>{html.escape(ws.title)}</h2>" if len(wb.worksheets) > 1 else ""
            parts.append(title + _table(rows))
    finally:
        wb.close()
    if not parts:
        raise ToolError(tr("classeur vide."))
    return "".join(parts), wide


def csv_rows(path: Path) -> list[list]:
    import csv
    import io

    from ..fichiers.dossiers import read_text_any

    text, _ = read_text_any(path)
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    csv.field_size_limit(2**31 - 1)  # cellules de plus de 128 Ko acceptées
    try:
        return [r for r in csv.reader(io.StringIO(text), dialect)]
    except csv.Error as e:
        raise ToolError(tr("CSV illisible ({name}) : {e}", name=path.name, e=e))


def native_pdf(job, path: Path, dest: Path) -> Path:
    """Convertit en PDF avec les moyens intégrés. Lève ToolError si le format n'est pas pris en charge."""
    from .creation import html_to_pdf
    from ..fichiers.dossiers import read_text_any

    ext = path.suffix.lower()
    with tempfile.TemporaryDirectory(prefix="otb-doc-") as tmp:
        base, landscape = Path(tmp), False
        if ext == ".docx":
            body = docx_html(path, base)
        elif ext in (".xlsx", ".xlsm"):
            body, landscape = xlsx_html(path)
        elif ext == ".csv":
            rows = _trim(csv_rows(path))
            landscape = bool(rows) and len(rows[0]) > 6
            body = _table(rows)
        elif ext in (".md", ".markdown"):
            from PySide6.QtGui import QTextDocument

            d = QTextDocument()
            d.setMarkdown(read_text_any(path)[0])
            return html_to_pdf(_wrap(d.toHtml(), path.stem), dest, 20, False, path.parent, path.stem)
        elif ext in (".html", ".htm"):
            return html_to_pdf(read_text_any(path)[0], dest, 15, False, path.parent, path.stem)
        elif ext == ".txt":
            body = f"<pre style='white-space:pre-wrap;font-family:sans-serif'>{html.escape(read_text_any(path)[0])}</pre>"
        else:
            raise ToolError(tr("format non pris en charge sans LibreOffice."))
        return html_to_pdf(_wrap(body, path.stem), dest, 20 if not landscape else 12, landscape, base, path.stem)


def _page_blocks(page) -> list[tuple[int, str]]:
    """Paragraphes d'une page PDF, d'après l'écart entre lignes et la taille des caractères :
    liste de (niveau de titre ou 0, texte)."""
    import pypdfium2.raw as raw

    tp = page.get_textpage()
    n = tp.count_chars()
    text = tp.get_text_range(0, n) if n else ""
    lines: list[dict] = []
    cur: dict[str, Any] = {"chars": [], "top": None, "bottom": None, "sizes": [], "right": None}
    for i in range(min(n, len(text))):
        ch = text[i]
        if ch in "\r\n":
            if ch == "\n" and cur["chars"]:
                lines.append(cur)
                cur = {"chars": [], "top": None, "bottom": None, "sizes": [], "right": None}
            continue
        cur["chars"].append(ch)
        if ch.strip():
            _l, b, rt, t = tp.get_charbox(i)
            cur["right"] = rt if cur["right"] is None else max(cur["right"], rt)
            cur["top"] = t if cur["top"] is None else max(cur["top"], t)
            cur["bottom"] = b if cur["bottom"] is None else min(cur["bottom"], b)
            cur["sizes"].append(raw.FPDFText_GetFontSize(tp.raw, i))
    if cur["chars"]:
        lines.append(cur)
    tp.close()
    lines = [ln for ln in lines if ln["sizes"]]
    if not lines:
        return []
    all_sizes = sorted(x for ln in lines for x in ln["sizes"])
    body = all_sizes[len(all_sizes) // 2] or 1  # taille du texte courant (unités propres au PDF : ratios seulement)
    heights = sorted(ln["top"] - ln["bottom"] for ln in lines)
    em = heights[len(heights) // 2] or 1  # hauteur d'une ligne courante, en points de la page
    margin_right = max(ln["right"] for ln in lines)
    blocks: list[list] = []
    prev = None
    for ln in lines:
        txt = "".join(ln["chars"]).strip()
        size = sorted(ln["sizes"])[len(ln["sizes"]) // 2]
        level = 1 if size >= body * 1.5 else 2 if size >= body * 1.2 else 0
        gap = (prev["bottom"] - ln["top"]) if prev else 0
        new = (prev is None or level or prev["level"] or gap > em * 0.9 or gap < -em
               or abs(size - prev["size"]) > body * 0.15
               or prev["right"] < margin_right - 4 * em)  # la ligne précédente s'arrêtait tôt : fin de paragraphe
        if new:
            blocks.append([level, txt])
        else:
            last = blocks[-1][1]
            cut = re.search(r"\w-$", last) is not None  # mot coupé en fin de ligne
            blocks[-1][1] = (last[:-1] if cut else last + " ") + txt
        prev = {"bottom": ln["bottom"], "level": level, "size": size, "right": ln["right"]}
    return [(lv, t) for lv, t in blocks if not re.fullmatch(r"\d{1,4}", t)]  # sans les numéros de page


def pdf_to_docx(job, path: Path, dest: Path) -> Path:
    import io

    import pypdfium2 as pdfium
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.shared import Cm
    from pypdf import PdfReader

    pdf = pdfium.PdfDocument(str(path))
    reader = PdfReader(str(path))
    doc = Document()
    n = len(pdf)
    words = 0
    lost = 0  # pages dont des images n'ont pas pu être reprises
    for i in range(n):
        job.check()
        job.fraction(i / n)
        for level, para in _page_blocks(pdf[i]):
            if level:
                doc.add_heading(para, level)
            else:
                doc.add_paragraph(para)
            words += len(para.split())
        try:
            for img in reader.pages[i].images:
                im = img.image
                if im is None or min(im.size) < 40:
                    continue
                buf = io.BytesIO()
                im.convert("RGB").save(buf, "JPEG", quality=88)
                buf.seek(0)
                doc.add_picture(buf, width=Cm(min(16, im.width / 96 * 2.54)))
        except Exception:  # noqa: BLE001 (une image illisible n'empêche pas la conversion)
            lost += 1
        if i < n - 1:
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    pdf.close()
    if not words:
        job.log(tr("⚠ aucun texte trouvé : PDF numérisé ? Passez-le d'abord dans « Rendre un PDF consultable (OCR) »."))
    if lost:
        job.log(tr("⚠ {name} : des images n'ont pas pu être reprises sur {lost} page(s) (format non pris en charge).", name=path.name, lost=lost))
    doc.save(str(dest))
    return dest
