"""Outils PDF (v1.5) : caviarder, tableaux vers Excel, remplir un formulaire, signets et découpe par signets."""
from __future__ import annotations

import csv
import io
import re
import statistics
from typing import Any
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, NameObject

from ...core import (
    REGEX_SLOW, REGEX_TIMEOUT,
    BatchTool, Opt, Tool, ToolError, csv_safe, error, header, info, make_output_dir, mono_font, out_path, panel, reveal,
    safe_name, unique_path,
)
from .. import register
from .essentiels import open_pdf, parse_ranges
from ...i18n import N_, tr

CAT = "PDF"


# --------------------------------------------------------------------------- texte positionné (PDFium)


def page_text(tp) -> tuple[str, int]:
    """Texte d'une page dont chaque caractère correspond à un index PDFium (pour retrouver sa position)."""
    n = tp.count_chars()
    if not n:
        return "", 0
    text = tp.get_text_range(0, n)
    if len(text) != n:  # rare (caractères hors BMP…) : on reconstruit caractère par caractère
        text = "".join((tp.get_text_range(i, 1) or " ")[:1] for i in range(n))
    return text, n


def luhn_ok(digits: str) -> bool:
    d = [int(c) for c in digits if c.isdecimal()]
    if not 13 <= len(d) <= 19:
        return False
    s = 0
    for i, x in enumerate(reversed(d)):
        if i % 2:
            x *= 2
            if x > 9:
                x -= 9
        s += x
    return s % 10 == 0


PRESETS = {  # motifs compilés par redaction_patterns (module regex : délai maximal)
    "emails": (N_("adresses e-mail"), r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", None),
    "phones": (N_("téléphones"), r"(?<!\d)(?:\+33\s?\(?0?\)?\s?|0033\s?|0)[1-9](?:[\s.-]?\d{2}){4}(?!\d)", None),
    "iban": ("IBAN", r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b", None),
    "nir": (N_("n° de sécurité sociale"),
            r"\b[12][ ]?\d{2}[ ]?(?:0[1-9]|1[0-2]|[2-9]\d)[ ]?(?:\d{2}|2[AB])[ ]?\d{3}[ ]?\d{3}(?:[ ]?\d{2})?\b",
            None),
    "cards": (N_("cartes bancaires"), r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)", luhn_ok),
}


def find_all(rx, text: str):
    """Correspondances de rx (module regex) dans text, en temps borné : une expression de l'utilisateur ne bloque pas."""
    try:
        return list(rx.finditer(text, timeout=REGEX_TIMEOUT))
    except TimeoutError:
        raise ToolError(tr(REGEX_SLOW)) from None


def merge_line_rects(rects: list[tuple]) -> list[tuple]:
    """Réunit les rectangles d'une même ligne en une barre continue (pas de jour entre les mots)."""
    out: list[list[float]] = []
    for l, b, r, t in sorted(rects, key=lambda x: (-(x[1] + x[3]) / 2, x[0])):
        if out:
            pl, pb, pr, pt = out[-1]
            h = max(t - b, pt - pb)
            if abs((b + t) / 2 - (pb + pt) / 2) < 0.5 * h and l - pr < 1.5 * h:
                out[-1] = [min(pl, l), min(pb, b), max(pr, r), max(pt, t)]
                continue
        out.append([l, b, r, t])
    return [tuple(x) for x in out]


def redaction_patterns(o: dict) -> list[tuple[str, Any, object]]:
    """[(type, motif du module regex, vérification)] : chercher avec find_all, qui borne la durée."""
    import regex

    pats = []
    terms = [t.strip() for t in re.split(r"[,;\n]", o.get("terms", "")) if t.strip()]
    for t in terms:
        # espaces souples : « Jean Dupont » trouve aussi « Jean  Dupont » ou un retour à la ligne
        pats.append((f"« {t} »", regex.compile(r"\s+".join(map(regex.escape, t.split())), regex.I), None))
    for key, (label, rx, check) in PRESETS.items():
        if o.get(key):
            pats.append((tr(label), regex.compile(rx), check))
    if o.get("regex"):
        try:
            pats.append((tr("expression"), regex.compile(o["regex"]), None))
        except regex.error as e:
            raise ToolError(tr("expression régulière invalide : {e}", e=e))
    return pats


def _to_device(pdfium_c, page, size, x: float, y: float) -> tuple[int, int]:
    """Coordonnées PDF → pixels de l'image rendue (rotation de la page comprise)."""
    import ctypes

    dx, dy = ctypes.c_int(), ctypes.c_int()
    pdfium_c.FPDF_PageToDevice(page.raw, 0, 0, size[0], size[1], 0, x, y, ctypes.byref(dx), ctypes.byref(dy))
    return dx.value, dy.value


def annotation_hits(page, pats, unreadable: list | None = None) -> list[tuple[str, list[float] | None]]:
    """Données sensibles dans les annotations d'une page (valeurs des champs de formulaire, commentaires) : absentes
    du texte de la page, elles doivent être cherchées à part. Renvoie (type, rectangle du champ ou None).
    unreadable : reçoit les annotations impossibles à lire (donc à vérifier : elles ne sont jamais gardées)."""
    found = []
    for pos, a in enumerate(page.get("/Annots") or []):
        try:
            a = a.get_object()
            texts = []
            for key in ("/V", "/Contents", "/RC"):
                v = a.get(key)
                if v is None and key == "/V" and "/Parent" in a:
                    v = a["/Parent"].get_object().get("/V")
                v = v.get_object() if hasattr(v, "get_object") else v
                if isinstance(v, (list, tuple)):
                    texts += [str(x) for x in v]
                elif isinstance(v, str):
                    texts.append(str(v))
            rect = [float(x) for x in a["/Rect"]] if a.get("/Subtype") == "/Widget" and "/Rect" in a else None
        except Exception:  # noqa: BLE001 — annotation mal formée : contenu inconnu, elle sera retirée
            if unreadable is not None:
                unreadable.append(pos)  # position dans /Annots (gardée par la copie de la page)
            continue
        for t in texts:
            for label, rx, check in pats:
                for m in find_all(rx, t):
                    if not check or check(m.group(0)):
                        found.append((label, rect))
    return found


@register
class PdfRedact(BatchTool):
    id = "pdf-redact"
    name = "Caviarder un PDF"
    category = CAT
    description = ("Masque définitivement des noms, IBAN, e-mails, téléphones, n° de sécurité sociale… sous des "
                   "rectangles noirs. Le texte caché est réellement supprimé : les pages concernées sont converties "
                   "en image.")
    keywords = "caviarder masquer anonymiser censurer rgpd iban email téléphone nom confidentiel noircir redact"
    extensions = ("pdf",)
    options = [
        Opt("terms", "Mots ou expressions à masquer", "str", "", placeholder="Jean Dupont, 12 rue des Lilas",
            help="Séparés par des virgules ; la casse est ignorée."),
        Opt("emails", "Adresses e-mail", "bool", False),
        Opt("phones", "Numéros de téléphone", "bool", False),
        Opt("iban", "IBAN", "bool", True),
        Opt("nir", "Numéros de sécurité sociale", "bool", False),
        Opt("cards", "Numéros de carte bancaire", "bool", False),
        Opt("regex", "Expression régulière (avancé)", "str", "", placeholder=r"ex. \bDOS-\d{6}\b"),
        Opt("color", "Couleur des caches", "choice", "black", [("black", "Noir"), ("white", "Blanc (invisible)")]),
        Opt("dpi", "Résolution des pages caviardées", "choice", 200, [(150, "150 ppp"), (200, "200 ppp"),
                                                                      (300, "300 ppp (impression)")]),
    ]

    def validate(self, o):
        if not redaction_patterns(o):
            return tr("Indiquez au moins un mot à masquer ou cochez un type de donnée.")
        return None

    def process(self, job, path, o, out):
        import pypdfium2 as pdfium
        import pypdfium2.raw as pdfium_c

        pats = redaction_patterns(o)
        src = open_pdf(path)  # message clair si le PDF est protégé
        doc = pdfium.PdfDocument(str(path))
        masks: dict[int, list[list[float]]] = {}  # champs de formulaire à noircir sur l'image de la page
        unread: dict[int, list] = {}  # annotations illisibles, par page : jamais recopiées sans vérification
        rgb = (0, 0, 0) if o["color"] == "black" else (255, 255, 255)
        hits: dict[int, list[str]] = {}
        chars_total = 0
        for i in range(len(doc)):
            job.check()
            job.fraction(i / len(doc) * 0.5)
            page = doc[i]
            tp = page.get_textpage()
            text, n = page_text(tp)
            chars_total += n
            rects = []
            for label, rx, check in pats:
                for m in find_all(rx, text):
                    if check and not check(m.group(0)):
                        continue
                    hits.setdefault(i, []).append(label)
                    rects += merge_line_rects([tp.get_rect(k) for k in
                                               range(tp.count_rects(m.start(), m.end() - m.start()))])
            for l, b, r, t in rects:
                pad = max((t - b) * 0.12, 0.6)
                obj = pdfium_c.FPDFPageObj_CreateNewRect(l - pad, b - pad, r - l + 2 * pad, t - b + 2 * pad)
                pdfium_c.FPDFPageObj_SetFillColor(obj, *rgb, 255)
                pdfium_c.FPDFPath_SetDrawMode(obj, pdfium_c.FPDF_FILLMODE_WINDING, False)
                pdfium_c.FPDFPage_InsertObject(page.raw, obj)
            if rects:
                page.gen_content()
            tp.close()
            bad: list = []
            for label, rect in annotation_hits(src.pages[i], pats, bad):
                hits.setdefault(i, []).append(label)  # la page devient une image : commentaires et champs supprimés
                if rect:
                    masks.setdefault(i, []).append(rect)
            if bad:
                unread[i] = bad
        if not chars_total and not hits:
            doc.close()
            raise ToolError(tr("ce PDF ne contient pas de texte (document scanné ?) : passez-le d'abord dans "
                            "« OCR d'un PDF », puis caviardez le résultat."))
        if not hits and not unread:
            doc.close()
            job.log(tr("{name} : rien à masquer.", name=path.name))
            return None
        # pages concernées : rendues en image avec les caches (le texte d'origine disparaît vraiment)
        w = PdfWriter()
        for i in range(len(doc)):
            job.check()
            job.fraction(0.5 + i / len(doc) * 0.5)
            if i not in hits:
                pg = w.add_page(src.pages[i])
                if i in unread:  # contenu impossible à vérifier : retiré plutôt que livré tel quel
                    keep = [x for k, x in enumerate(pg.get("/Annots") or []) if k not in unread[i]]
                    if keep:
                        pg[NameObject("/Annots")] = ArrayObject(keep)
                    elif "/Annots" in pg:
                        del pg[NameObject("/Annots")]
                    job.log(tr("⚠ {name} p. {i} : {len} annotation(s) illisible(s) retirée(s) (leur contenu n'a pas pu être vérifié).", name=path.name, i=i + 1, len=len(unread[i])))
                continue
            im = doc[i].render(scale=o["dpi"] / 72, may_draw_forms=True).to_pil().convert("RGB")
            if masks.get(i):  # les champs de formulaire sont dessinés par-dessus le contenu : on les noircit sur l'image
                from PIL import ImageDraw

                draw = ImageDraw.Draw(im)
                for x0, y0, x1, y1 in masks[i]:
                    pts = [_to_device(pdfium_c, doc[i], im.size, x, y) for x, y in ((x0, y0), (x1, y1))]
                    xs, ys = sorted(p[0] for p in pts), sorted(p[1] for p in pts)
                    draw.rectangle((xs[0] - 2, ys[0] - 2, xs[1] + 2, ys[1] + 2), fill=rgb)
            buf = io.BytesIO()
            im.save(buf, "PDF", resolution=o["dpi"])
            pg = w.add_page(PdfReader(buf).pages[0])
            pg.scale_to(im.width * 72 / o["dpi"], im.height * 72 / o["dpi"])
        doc.close()
        w.add_metadata({"/Producer": "OpenToolbox"})
        w.compress_identical_objects()
        for i, labels in sorted(hits.items()):
            counts = {lab: labels.count(lab) for lab in dict.fromkeys(labels)}
            job.log(f"{path.name} p. {i + 1} : " + ", ".join(f"{c} × {lab}" for lab, c in counts.items()))
        dest = out_path(out, path, tag=tr(" (caviardé)"))
        w.write(str(dest))
        job.log(tr("{name} : {sum} élément(s) masqué(s) sur {len_hits} page(s).", name=path.name, sum=sum(len(v) for v in hits.values()), len_hits=len(hits)))
        return dest


# --------------------------------------------------------------------------- tableaux vers Excel


def page_words(tp) -> list[tuple[float, float, float, float, str]]:
    """Mots (x0, y0, x1, y1, texte) d'une page, découpés aux espaces et aux grands écarts."""
    text, n = page_text(tp)
    words = []
    cur: list = []

    def flush():
        if cur:
            words.append((min(c[0] for c in cur), min(c[1] for c in cur), max(c[2] for c in cur),
                          max(c[3] for c in cur), "".join(c[4] for c in cur)))
            cur.clear()

    for i in range(n):
        ch = text[i]
        if ch.isspace() or ch == "\x00":
            flush()
            continue
        l, b, r, t = tp.get_charbox(i, loose=True)  # boîte de la police : écarts entre lettres réguliers
        if r - l <= 0 and t - b <= 0:
            flush()
            continue
        if cur:
            pl, pb, pr, pt = cur[-1][:4]
            h = max(pt - pb, t - b, 1)
            if l - pr > 0.2 * h or abs((b + t) / 2 - (pb + pt) / 2) > 0.5 * h or l < pl - 0.5 * h:
                flush()
        cur.append((l, b, r, t, ch))
    flush()
    return words


def table_rows(words) -> list[list[str]]:
    if not words:
        return []
    hs = [w[3] - w[1] for w in words if w[3] > w[1]]
    h = statistics.median(hs) if hs else 10
    # lignes : mots dont le centre vertical est proche, de haut en bas
    lines: list[list] = []
    for w in sorted(words, key=lambda w: -(w[1] + w[3]) / 2):
        cy = (w[1] + w[3]) / 2
        if lines and abs(lines[-1][0] - cy) < 0.45 * h:
            lines[-1][1].append(w)
        else:
            lines.append([cy, [w]])
    # cellules : mots proches sur une même ligne
    rows_cells = []
    for _, ws in lines:
        ws.sort(key=lambda w: w[0])
        cells = []
        for w in ws:
            if cells and w[0] - cells[-1][1] < 0.55 * h:  # ≈ deux espaces
                cells[-1] = [cells[-1][0], w[2], cells[-1][2] + " " + w[4]]
            else:
                cells.append([w[0], w[2], w[4]])
        rows_cells.append(cells)
    # colonnes : réunion des étendues des cellules des lignes « tabulaires » (au moins 2 cellules)
    spans = sorted((c[0], c[1]) for cells in rows_cells if len(cells) >= 2 for c in cells)
    cols: list[list[float]] = []
    for a, b in spans:
        if cols and a <= cols[-1][1] + 0.3 * h:
            cols[-1][1] = max(cols[-1][1], b)
        else:
            cols.append([a, b])
    if len(cols) < 2:
        return [[" ".join(c[2] for c in cells)] for cells in rows_cells]
    rows = []
    for cells in rows_cells:
        row = [""] * len(cols)
        for a, b, txt in cells:
            best = max(range(len(cols)), key=lambda k: min(b, cols[k][1]) - max(a, cols[k][0]))
            if min(b, cols[best][1]) - max(a, cols[best][0]) <= 0:  # aucune colonne ne chevauche : la plus proche
                best = min(range(len(cols)), key=lambda k: abs((a + b) / 2 - (cols[k][0] + cols[k][1]) / 2))
            row[best] = (row[best] + " " + txt).strip()
        rows.append(row)
    return rows


NUMBER = re.compile(r"^[-−+]?\d{1,3}(?:[ \u202f .]\d{3})*(?:,\d+)?$|^[-−+]?\d+(?:[.,]\d+)?$")


def to_value(s: str):
    t = s.strip()
    unit = ""
    if t.endswith(("€", "%")):
        unit, t = t[-1], t[:-1].strip()
    digits = re.sub(r"\D", "", t)
    if (re.fullmatch(r"[+-]?0\d+", t.replace(" ", "")) or len(digits) > 15) and "," not in t:
        return s, None  # code postal, téléphone, n° de compte… : zéros en tête ou trop long pour Excel
    if NUMBER.match(t):
        raw = t.replace("−", "-").replace(" ", "").replace("\u202f", "").replace(" ", "")
        if "," in raw:  # 1 234,56 ou 1.234,56
            raw = raw.replace(".", "").replace(",", ".")
        elif raw.count(".") > 1:  # 1.234.567
            raw = raw.replace(".", "")
        try:
            v = float(raw)
        except ValueError:
            return s, None
        if unit == "%":
            return v / 100, "0.00%"
        return (int(v) if v.is_integer() and "." not in raw else v), ("#,##0.00 €" if unit == "€" else None)
    return s, None


@register
class PdfToExcel(BatchTool):
    id = "pdf-to-excel"
    name = "Tableaux PDF vers Excel"
    category = CAT
    description = ("Extrait les tableaux d'un PDF (relevés, factures, listes) vers un classeur Excel ou un CSV, "
                   "en reconnaissant les colonnes et les nombres. PDF avec du texte (sinon, faites d'abord l'OCR).")
    keywords = "pdf excel xlsx csv tableau extraire relevé bancaire facture colonnes tableur convertir"
    extensions = ("pdf",)
    options = [
        Opt("pages", "Pages", "str", "", placeholder="toutes (ex. 1-3, 5)"),
        Opt("fmt", "Format", "choice", "xlsx", [("xlsx", "Excel (.xlsx)"), ("csv", "CSV (point-virgule)")]),
        Opt("layout", "Disposition", "choice", "sheets", [("sheets", "Une feuille par page"),
                                                          ("single", "Tout sur une seule feuille")],
            visible_if=("fmt", ("xlsx",))),
        Opt("numbers", "Convertir les nombres (1 234,56 → nombre)", "bool", True, visible_if=("fmt", ("xlsx",))),
    ]

    def process(self, job, path, o, out):
        import pypdfium2 as pdfium

        open_pdf(path)
        doc = pdfium.PdfDocument(str(path))
        pages = parse_ranges(o["pages"], len(doc))
        tables = []
        for k, i in enumerate(pages):
            job.check()
            job.fraction(k / len(pages) * 0.8)
            tp = doc[i].get_textpage()
            rows = table_rows(page_words(tp))
            tp.close()
            if rows:
                tables.append((i + 1, rows))
        doc.close()
        if not tables:
            raise ToolError(tr("aucun texte trouvé (PDF scanné ?) : faites d'abord « OCR d'un PDF »."))
        if o["fmt"] == "csv":
            dest = out_path(out, path, ".csv")
            with open(dest, "w", encoding="utf-8-sig", newline="") as f:
                wr = csv.writer(f, delimiter=";")
                for n, (_pg, rows) in enumerate(tables):
                    if n:
                        wr.writerow([])
                    wr.writerows(csv_safe(r) for r in rows)
            return dest
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        wb.remove(wb.active)
        groups = [(tr("Page {pg}", pg=pg), rows) for pg, rows in tables] if o["layout"] == "sheets" else \
            [(tr("Tableau"), [r for _, rows in tables for r in rows + [[]]])]
        for title, rows in groups:
            ws = wb.create_sheet(title[:31])
            widths: dict[int, int] = {}
            for r, row in enumerate(rows, 1):
                for c, txt in enumerate(row, 1):
                    if not txt:
                        continue
                    val, fmt = to_value(txt) if o["numbers"] else (txt, None)
                    cell = ws.cell(r, c, val)
                    if isinstance(val, str) and val.startswith("="):
                        cell.data_type = "s"  # texte, pas une formule
                    if fmt:
                        cell.number_format = fmt
                    if r == 1:
                        cell.font = Font(bold=True)
                    widths[c] = max(widths.get(c, 0), len(txt))
            for c, wd in widths.items():
                ws.column_dimensions[get_column_letter(c)].width = min(max(wd + 2, 8), 60)
            ws.freeze_panes = "A2"
        dest = out_path(out, path, ".xlsx")
        wb.save(dest)
        job.log(tr("{name} : {sum} ligne(s) sur {len_tables} page(s).", name=path.name, sum=sum(len(r) for _, r in tables), len_tables=len(tables)))
        return dest


# --------------------------------------------------------------------------- signets


def read_outline(reader: PdfReader) -> list[tuple[int, str, int | None]]:
    """[(niveau, titre, page 1-based)]"""
    res: list[tuple[int, str, int | None]] = []

    def walk(items, level):
        for it in items:
            if isinstance(it, list):
                walk(it, level + 1)
                continue
            try:
                pg = reader.get_destination_page_number(it) + 1
            except Exception:  # noqa: BLE001
                pg = None
            res.append((level, str(getattr(it, "title", "") or "").strip(), pg))

    try:
        walk(reader.outline, 0)
    except Exception as e:  # noqa: BLE001
        # une liste partielle ferait croire à « pas de signets » ou les perdrait à l'enregistrement
        raise ToolError(f"signets de ce PDF illisibles ({e}).") from e
    return res


def outline_to_text(items) -> str:
    return "\n".join(f"{'    ' * lvl}{title} | {pg if pg else '?'}" for lvl, title, pg in items)


def parse_outline_text(text: str, n_pages: int) -> list[tuple[int, str, int]]:
    items = []
    prev = -1
    for no, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        expanded = raw.replace("\t", "    ")
        level = (len(expanded) - len(expanded.lstrip(" "))) // 4
        line = expanded.strip()
        m = re.match(r"^(.*?)\s*[|=]\s*(\d+)\s*$", line) or re.match(r"^(.*?)\s*\.{2,}\s*(\d+)\s*$", line) or \
            re.match(r"^(.*\S)\s+(\d+)$", line)
        if not m:
            raise ToolError(tr("ligne {no} : indiquez le numéro de page après une barre, ex. « Introduction | 3 ».", no=no))
        title, pg = m.group(1).strip(), int(m.group(2))
        if not 1 <= pg <= n_pages:
            raise ToolError(tr("ligne {no} : la page {pg} n'existe pas (le document a {n_pages} pages).", no=no, pg=pg, n_pages=n_pages))
        level = min(level, prev + 1)  # pas de saut de deux niveaux
        items.append((level, title or tr("Page {pg}", pg=pg), pg))
        prev = level
    return items


def write_outline(src: Path, items, dest: Path) -> Path:
    r = open_pdf(src)
    w = PdfWriter(clone_from=r)
    root = w.root_object
    if NameObject("/Outlines") in root:
        del root[NameObject("/Outlines")]
    parents: list = []
    for level, title, pg in items:
        parents = parents[:level]
        parent = parents[-1] if parents else None
        parents.append(w.add_outline_item(title, pg - 1, parent=parent))
    if items:
        w.page_mode = "/UseOutlines"
    w.write(str(dest))
    return dest


def split_by_outline(job, path: Path, out: Path, level: int = 0) -> list[Path]:
    r = open_pdf(path)
    n = len(r.pages)
    marks = sorted({(pg, title) for lvl, title, pg in read_outline(r) if lvl <= level and pg}, key=lambda x: x[0])
    starts: list[tuple[int, str]] = []
    for pg, title in marks:  # un seul segment par page de départ
        if not starts or starts[-1][0] != pg:
            starts.append((pg, title))
    if not starts:
        raise ToolError(tr("ce PDF n'a pas de signets (utilisez « Signets d'un PDF » pour en créer, ou « Découper un PDF »)."))
    if starts[0][0] > 1:
        starts.insert(0, (1, tr("Début")))
    res = []
    for k, (pg, title) in enumerate(starts):
        job.check()
        job.fraction(k / len(starts))
        end = starts[k + 1][0] - 1 if k + 1 < len(starts) else n
        w = PdfWriter()
        for i in range(pg - 1, end):
            w.add_page(r.pages[i])
        dest = unique_path(out / f"{k + 1:02d} - {safe_name(title)[:80]}.pdf")
        w.write(str(dest))
        res.append(dest)
    return res


@register
class PdfSplitBookmarks(BatchTool):
    id = "pdf-split-bookmarks"
    name = "Découper selon les signets"
    category = CAT
    description = "Crée un PDF par chapitre en suivant les signets (table des matières) du document."
    keywords = "découper signets chapitres table des matières séparer sections bookmarks"
    extensions = ("pdf",)
    options = [Opt("level", "Niveau des signets", "choice", 0, [(0, "Chapitres (1er niveau)"),
                                                               (1, "Chapitres et sections (2 niveaux)")])]

    def process(self, job, path, o, out):
        sub = out / safe_name(path.stem)
        sub.mkdir(parents=True, exist_ok=True)
        res = split_by_outline(job, path, sub, o["level"])
        job.log(tr("{name} : {len_res} fichier(s).", name=path.name, len_res=len(res)))
        return sub


class _PdfPage(QWidget):
    """Page avec un PDF courant (bouton Ouvrir + glisser-déposer)."""

    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.path: Path | None = None
        self.setAcceptDrops(True)
        self.lay = QVBoxLayout(self)
        self.lay.addWidget(header(tool))
        row = QHBoxLayout()
        b = QPushButton(tr("📂  Ouvrir un PDF…"))
        b.clicked.connect(self.pick)
        self.file_label = QLabel(tr("Aucun fichier : ouvrez un PDF ou déposez-le ici."))
        self.file_label.setObjectName("Muted")
        row.addWidget(b)
        row.addWidget(self.file_label, 1)
        self.lay.addLayout(row)

    def pick(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("Ouvrir un PDF"), "", tr("PDF (*.pdf *.PDF)"))
        if p:
            self.open(Path(p))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.isLocalFile() and u.toLocalFile().lower().endswith(".pdf"):
                self.open(Path(u.toLocalFile()))
                return

    def open(self, path: Path):
        try:
            self.load(path)
        except ToolError as e:
            error(self, str(e))
            return
        self.path = path
        self.file_label.setText(f"<b>{path.name}</b> — {path.parent}")

    def load(self, path: Path):
        raise NotImplementedError

    def add_paths(self, paths):  # « Ouvrir avec » depuis l'accueil
        for p in paths:
            if Path(p).suffix.lower() == ".pdf":
                self.open(Path(p))
                return

    def save_target(self, tag: str) -> Path | None:
        assert self.path
        default = str(out_path(make_output_dir(self.tool.name), self.path, tag=tag))
        p, _ = QFileDialog.getSaveFileName(self, tr("Enregistrer sous"), default, tr("PDF (*.pdf)"))
        return Path(p) if p else None


@register
class PdfBookmarks(Tool):
    id = "pdf-bookmarks"
    name = "Signets d'un PDF"
    category = CAT
    description = "Affiche, crée ou modifie la table des matières (signets) d'un PDF, et découpe le document par chapitre."
    keywords = "signets bookmarks table des matières sommaire chapitres outline navigation"

    def create_widget(self):
        return BookmarksPage(self)


class BookmarksPage(_PdfPage):
    def __init__(self, tool):
        super().__init__(tool)
        self.n_pages = 0
        box, bl = panel(tr("Signets"))
        hint = QLabel(tr("Une ligne par signet : <b>titre | page</b>. Indentez de 4 espaces (ou une tabulation) pour "
                      "un sous-niveau."))
        hint.setWordWrap(True)
        bl.addWidget(hint)
        self.edit = QPlainTextEdit()
        self.edit.setFont(mono_font())
        self.edit.setPlaceholderText(tr("Introduction | 1\nChapitre 1 | 3\n    Partie A | 4\n    Partie B | 9\nAnnexes | 20"))
        bl.addWidget(self.edit, 1)
        self.lay.addWidget(box, 1)
        row = QHBoxLayout()
        for label, fn in ((tr("↺ Recharger depuis le PDF"), self.reload), (tr("Une entrée par page"), self.per_page),
                          (tr("✂ Découper par chapitre"), self.split)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        save = QPushButton(tr("💾  Enregistrer le PDF avec ces signets"))
        save.setProperty("primary", True)
        save.clicked.connect(self.save)
        row.addWidget(save)
        self.lay.addLayout(row)

    def load(self, path):
        r = open_pdf(path)
        self.n_pages = len(r.pages)
        items = read_outline(r)
        self.edit.setPlainText(outline_to_text(items))
        if not items:
            self.edit.setPlaceholderText(tr("Ce PDF ({n_pages} pages) n'a pas encore de signets. Exemple :\n\nIntroduction | 1\nChapitre 1 | 3\n    Partie A | 4", n_pages=self.n_pages))

    def reload(self):
        if self.path:
            self.open(self.path)

    def per_page(self):
        if self.path:
            self.edit.setPlainText("\n".join(f"Page {i} | {i}" for i in range(1, self.n_pages + 1)))

    def _need(self) -> bool:
        if not self.path:
            error(self, tr("Ouvrez d'abord un PDF."))
            return False
        return True

    def save(self):
        if not self._need():
            return
        try:
            items = parse_outline_text(self.edit.toPlainText(), self.n_pages)
        except ToolError as e:
            error(self, str(e))
            return
        dest = self.save_target(" (signets)")
        if not dest:
            return
        write_outline(self.path, items, dest)
        info(self, tr("{len_items} signet(s) enregistré(s) dans :\n{dest}", len_items=len(items), dest=dest))
        reveal(dest)

    def split(self):
        if not self._need():
            return
        try:  # découpe selon le texte affiché (pas forcément encore enregistré)
            items = parse_outline_text(self.edit.toPlainText(), self.n_pages)
        except ToolError as e:
            error(self, str(e))
            return
        if not items:
            error(self, tr("Ajoutez au moins un signet."))
            return
        import tempfile

        out = make_output_dir(self.tool.name) / safe_name(self.path.stem)
        out.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="otb-") as tmp:
            tmp_pdf = write_outline(self.path, items, Path(tmp) / "x.pdf")

            class _J:
                def check(self): ...

                def fraction(self, f): ...

            res = split_by_outline(_J(), tmp_pdf, out, 0)
        info(self, tr("{len_res} fichier(s) créé(s) dans :\n{out}", len_res=len(res), out=out))
        reveal(res[0])


# --------------------------------------------------------------------------- formulaires


RADIO, PUSH, COMBO, EDIT = 1 << 15, 1 << 16, 1 << 17, 1 << 18


def form_fields(reader: PdfReader) -> list[dict]:
    fields = reader.get_fields() or {}
    res = []
    for name, f in fields.items():
        ft = f.get("/FT")
        if ft is None:
            continue
        flags = int(f.get("/Ff", 0) or 0)
        value = f.get("/V")
        d = {"name": name, "label": str(f.get("/TU") or name), "value": "" if value is None else str(value)}
        if ft == "/Tx":
            d["kind"] = "text"
            d["multiline"] = bool(flags & (1 << 12))
        elif ft == "/Btn":
            if flags & PUSH:
                continue
            states = [str(s) for s in (f.get("/_States_") or []) if str(s) != "/Off"]
            d["kind"] = "radio" if flags & RADIO else "check"
            d["states"] = states or ["/Yes"]
        elif ft == "/Ch":
            opts = []  # (valeur exportée, libellé affiché) : /Opt peut contenir des paires [export, affichage]
            for x in f.get("/Opt") or []:
                x = x.get_object() if hasattr(x, "get_object") else x
                if not isinstance(x, str) and hasattr(x, "__getitem__") and len(x) >= 1:
                    opts.append((str(x[0]), str(x[1]) if len(x) > 1 else str(x[0])))
                else:
                    opts.append((str(x), str(x)))
            d["kind"] = "choice"
            d["options"] = opts
            d["editable"] = bool(flags & EDIT)
        else:
            continue  # signatures
        res.append(d)
    return res


def fill_pdf(src: Path, values: dict[str, str], dest: Path, flatten: bool) -> Path:
    r = open_pdf(src)
    w = PdfWriter(clone_from=r)
    w.set_need_appearances_writer(True)
    if values:
        w.update_page_form_field_values(None, values, auto_regenerate=False, flatten=flatten)
    if flatten:  # retire aussi les champs vides et le formulaire, pour un document figé
        for page in w.pages:
            annots = page.get("/Annots")
            if annots:
                keep = [a for a in annots if a.get_object().get("/Subtype") != "/Widget"]
                page[NameObject("/Annots")] = type(annots)(keep)
        if NameObject("/AcroForm") in w.root_object:
            del w.root_object[NameObject("/AcroForm")]
    w.write(str(dest))
    return dest


@register
class PdfFormFill(Tool):
    id = "pdf-form"
    name = "Remplir un formulaire PDF"
    category = CAT
    description = ("Remplit les champs d'un formulaire PDF (Cerfa, dossiers d'inscription…), puis l'enregistre, "
                   "figé ou non. Remplissage en série depuis un tableur CSV : un PDF par ligne.")
    keywords = "formulaire pdf remplir champs cerfa acroform saisir cocher série csv publipostage figer"

    def create_widget(self):
        return FormPage(self)


class FormPage(_PdfPage):
    def __init__(self, tool):
        super().__init__(tool)
        self.fields: list[dict] = []
        self.editors: list = []
        box, bl = panel(tr("Champs"))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([tr("Champ"), tr("Valeur")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 300)
        self.table.verticalHeader().hide()
        bl.addWidget(self.table, 1)
        self.lay.addWidget(box, 1)
        row = QHBoxLayout()
        self.flatten = QCheckBox(tr("Figer le formulaire (non modifiable)"))
        row.addWidget(self.flatten)
        row.addStretch()
        exp = QPushButton(tr("Exporter les champs (CSV)…"))
        exp.setToolTip(tr("Crée un modèle de tableur : une colonne par champ, à remplir pour le remplissage en série."))
        exp.clicked.connect(self.export_csv)
        ser = QPushButton(tr("Remplir en série depuis un CSV…"))
        ser.clicked.connect(self.fill_series)
        save = QPushButton(tr("💾  Enregistrer le PDF rempli"))
        save.setProperty("primary", True)
        save.clicked.connect(self.save)
        for b in (exp, ser, save):
            row.addWidget(b)
        self.lay.addLayout(row)

    def load(self, path):
        r = open_pdf(path)
        fields = form_fields(r)
        if not fields:
            xfa = "/XFA" in (r.trailer["/Root"].get("/AcroForm") or {})
            raise ToolError(tr("ce PDF n'a pas de champs à remplir.") + (
                tr(" Il utilise un formulaire XFA (Adobe LiveCycle), non pris en charge.") if xfa else
                tr(" Pour écrire sur un PDF non interactif, utilisez « Signer un PDF » ou « Filigrane ».")))
        self.fields = fields
        self.editors = []
        self.table.setRowCount(len(fields))
        for i, f in enumerate(fields):
            it = QTableWidgetItem(f["label"] if f["label"] == f["name"] else f"{f['label']}  ({f['name']})")
            it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it.setToolTip(f["name"])
            self.table.setItem(i, 0, it)
            if f["kind"] == "text":
                ed = QLineEdit(f["value"])
            elif f["kind"] == "check":
                ed = QCheckBox()
                ed.setChecked(f["value"] not in ("", "/Off"))
            elif f["kind"] == "radio":
                ed = QComboBox()
                ed.addItem(tr("(aucun)"), "/Off")
                for s in f["states"]:
                    ed.addItem(s.lstrip("/"), s)
                k = ed.findData(f["value"])
                ed.setCurrentIndex(max(k, 0))
            else:
                ed = QComboBox()
                ed.setEditable(f.get("editable", False))
                ed.addItem("", "")
                for export, shown in f["options"]:
                    ed.addItem(shown, export)
                k = ed.findData(f["value"]) if f["value"] else 0
                if k < 0:
                    k = ed.findText(f["value"])
                if k >= 0:
                    ed.setCurrentIndex(k)
                elif f["value"] and ed.isEditable():
                    ed.setEditText(f["value"])
            self.table.setCellWidget(i, 1, ed)
            self.editors.append(ed)

    def values(self) -> dict[str, str]:
        vals = {}
        for f, ed in zip(self.fields, self.editors):
            if f["kind"] == "text":
                vals[f["name"]] = ed.text()
            elif f["kind"] == "check":
                vals[f["name"]] = f["states"][0] if ed.isChecked() else "/Off"
            elif f["kind"] == "radio":
                vals[f["name"]] = ed.currentData()
            else:  # valeur exportée de l'élément choisi ; texte libre si la liste est modifiable et a été saisie
                i = ed.currentIndex()
                typed = ed.currentText()
                vals[f["name"]] = ed.itemData(i) if i >= 0 and typed == ed.itemText(i) else typed
        return vals

    def _need(self) -> bool:
        if not self.path or not self.fields:
            error(self, tr("Ouvrez d'abord un formulaire PDF."))
            return False
        return True

    def save(self):
        if not self._need():
            return
        dest = self.save_target(" (rempli)")
        if not dest:
            return
        fill_pdf(self.path, self.values(), dest, self.flatten.isChecked())
        info(self, tr("Formulaire enregistré :\n{dest}", dest=dest))
        reveal(dest)

    def export_csv(self):
        if not self._need():
            return
        default = str(out_path(make_output_dir(self.tool.name), self.path, ".csv", tr(" (champs)")))
        p, _ = QFileDialog.getSaveFileName(self, tr("Modèle CSV"), default, tr("CSV (*.csv)"))
        if not p:
            return
        vals = self.values()
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            wr = csv.writer(f, delimiter=";")
            wr.writerow(csv_safe([x["name"] for x in self.fields]))
            wr.writerow(csv_safe([("oui" if vals[x["name"]] not in ("/Off", "") else "non") if x["kind"] == "check"
                         else vals[x["name"]].lstrip("/") if x["kind"] == "radio" else vals[x["name"]]
                         for x in self.fields]))
        info(self, tr("Modèle enregistré : une colonne par champ. Remplissez une ligne par document, puis utilisez "
                   "« Remplir en série depuis un CSV ».\n\n") + p)

    def fill_series(self):
        if not self._need():
            return
        p, _ = QFileDialog.getOpenFileName(self, tr("Tableur CSV"), "", tr("CSV (*.csv *.txt)"))
        if not p:
            return
        from ..documents.office_natif import csv_rows

        try:
            rows = csv_rows(Path(p))
        except Exception as e:  # noqa: BLE001
            error(self, tr("CSV illisible : {e}", e=e))
            return
        if len(rows) < 2:
            error(self, tr("Le CSV doit avoir une ligne d'en-têtes (noms des champs) et au moins une ligne de données."))
            return
        def unquote(c: str) -> str:  # apostrophe de protection ajoutée à l'export (csv_safe)
            c = c.strip()
            return c[1:] if c[:1] == "'" and c[1:2] in ("=", "+", "-", "@", "\t", "\r") else c

        rows = [[unquote(c) for c in r] for r in rows]
        head = [h.strip() for h in rows[0]]
        by_name = {f["name"]: f for f in self.fields}
        unknown = [h for h in head if h and h not in by_name]
        known = [h for h in head if h in by_name]
        if not known:
            error(self, tr("Aucune colonne ne correspond aux champs du formulaire. Utilisez « Exporter les champs (CSV) » "
                        "pour obtenir un modèle."))
            return
        if unknown and QMessageBox.question(
                self, self.tool.name, tr("Colonnes ignorées (pas de champ de ce nom) : {join}.\nContinuer ?", join=', '.join(unknown[:8]))) != QMessageBox.StandardButton.Yes:
            return
        out = make_output_dir(self.tool.name)
        made = []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for n, row in enumerate(rows[1:], 1):
                if not any(c.strip() for c in row):
                    continue
                vals = {}
                for h, v in zip(head, row):
                    f = by_name.get(h)
                    if not f:
                        continue
                    v = v.strip()
                    if f["kind"] == "check":
                        vals[h] = f["states"][0] if v.lower() in ("1", "oui", "x", "yes", "vrai", "true", "on") else "/Off"
                    elif f["kind"] == "radio":
                        vals[h] = ("/" + v.lstrip("/")) if v else "/Off"
                    elif f["kind"] == "choice":  # libellé affiché accepté aussi : converti en valeur exportée
                        vals[h] = next((e for e, shown in f["options"] if v in (e, shown)), v)
                    else:
                        vals[h] = v
                first = next((c for c in row if c.strip()), str(n))
                dest = unique_path(out / f"{n:03d} - {safe_name(first)[:60]}.pdf")
                fill_pdf(self.path, vals, dest, self.flatten.isChecked())
                made.append(dest)
        finally:
            QApplication.restoreOverrideCursor()
        info(self, tr("{len_made} PDF créé(s) dans :\n{out}", len_made=len(made), out=out))
        if made:
            reveal(made[0])
