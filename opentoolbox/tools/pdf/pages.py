"""Outils PDF supplémentaires : mise en page, signature, nettoyage."""
from __future__ import annotations

import io
import tempfile
from pathlib import Path

from PIL import ImageFilter
from pypdf import PageObject, PdfReader, PdfWriter, Transformation
from pypdf.generic import ArrayObject, FloatObject, NameObject, NumberObject

from ...core import BatchTool, Opt, ToolError, find_exe, out_path, safe_name, unique_path
from .. import register
from .essentiels import PAGES_HELP, apply_overlay, open_pdf, parse_ranges
from ...i18n import tr


def page_has_text(page) -> bool:
    """Vrai si la page PDFium contient au moins un caractère visible."""
    tp = page.get_textpage()
    try:
        n = tp.count_chars()
        return bool(n and tp.get_text_range(0, n).strip())
    finally:
        tp.close()

CAT = "PDF"
MM = 72 / 25.4
PAPER = {"a4": (595.276, 841.89), "a3": (841.89, 1190.551), "a5": (419.528, 595.276), "letter": (612, 792),
         "legal": (612, 1008)}
PAPER_CHOICES = [("a4", "A4"), ("a3", "A3"), ("a5", "A5"), ("letter", "Lettre US"), ("legal", "Legal US")]


def prepared_pages(path: Path) -> list[PageObject]:
    """Pages du PDF avec la rotation intégrée au contenu (pour les placer sur d'autres pages)."""
    w = PdfWriter(clone_from=open_pdf(path))
    for p in w.pages:
        if p.get("/Rotate", 0):
            p.transfer_rotation_to_content()
    return list(w.pages)


def place(sheet: PageObject, page: PageObject, x: float, y: float, w: float, h: float) -> None:
    """Place page dans le cadre (x, y, w, h) de sheet, réduite et centrée."""
    pw, ph = float(page.mediabox.width), float(page.mediabox.height)
    s = min(w / pw, h / ph)
    dx = x + (w - pw * s) / 2 - float(page.mediabox.left) * s
    dy = y + (h - ph * s) / 2 - float(page.mediabox.bottom) * s
    sheet.merge_transformed_page(page, Transformation().scale(s, s).translate(dx, dy))


@register
class PdfNup(BatchTool):
    id = "pdf-nup"
    name = "Plusieurs pages par feuille"
    category = CAT
    description = "Regroupe 2, 4, 6, 8 ou 9 pages par feuille pour imprimer moins (diapositives, polycopiés)."
    keywords = "pages par feuille imprimer n-up 2 4 économiser papier diapositives"
    extensions = ("pdf",)
    options = [
        Opt("n", "Pages par feuille", "choice", 2, [(2, "2"), (4, "4"), (6, "6"), (8, "8"), (9, "9"), (16, "16")]),
        Opt("paper", "Format de la feuille", "choice", "a4", PAPER_CHOICES),
        Opt("margin", "Marge", "int", 8, minimum=0, maximum=40, suffix=" mm"),
        Opt("border", "Encadrer chaque page", "bool", False),
    ]

    GRIDS = {2: (2, 1), 4: (2, 2), 6: (3, 2), 8: (4, 2), 9: (3, 3), 16: (4, 4)}

    def process(self, job, path, o, out):
        pages = prepared_pages(path)
        m = o["margin"] * MM
        pw, ph = float(pages[0].mediabox.width), float(pages[0].mediabox.height)
        a, b = self.GRIDS[o["n"]]
        P0, P1 = PAPER[o["paper"]]
        best = None  # orientation de la feuille et de la grille qui donnent les pages les plus grandes
        for W, H in ((P0, P1), (P1, P0)):
            for cols, rows in ((a, b), (b, a)):
                cw, ch = (W - m * (cols + 1)) / cols, (H - m * (rows + 1)) / rows
                sc = min(cw / pw, ch / ph)
                if best is None or sc > best[0] + 1e-6:
                    best = (sc, W, H, cols, rows, cw, ch)
        _, W, H, cols, rows, cw, ch = best
        w = PdfWriter()
        for k in range(0, len(pages), o["n"]):
            job.check()
            job.fraction(k / len(pages))
            sheet = w.add_blank_page(W, H)
            for j, page in enumerate(pages[k:k + o["n"]]):
                r, c = divmod(j, cols)
                x, y = m + c * (cw + m), H - (r + 1) * (ch + m)
                place(sheet, page, x, y, cw, ch)
        dest = out_path(out, path, tag=tr(" ({n} par feuille)", n=o['n']))
        w.write(str(dest))
        if o["border"]:
            self._borders(job, dest, cols, rows, m, cw, ch)
        return dest

    @staticmethod
    def _borders(job, dest, cols, rows, m, cw, ch):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QPen

        def draw(p, i, w, h):
            p.setPen(QPen(QColor(150, 150, 150), 0.6))
            for r in range(rows):
                for c in range(cols):
                    p.drawRect(QRectF(m + c * (cw + m), m + r * (ch + m), cw, ch))

        tmp = dest.with_suffix(".tmp.pdf")
        apply_overlay(job, dest, tmp, draw)
        tmp.replace(dest)


@register
class PdfBooklet(BatchTool):
    id = "pdf-booklet"
    name = "Créer un livret à plier"
    category = CAT
    description = ("Réorganise les pages pour imprimer un livret : imprimez en recto verso (bord court), pliez au "
                   "milieu, c'est dans l'ordre.")
    keywords = "livret brochure plier imposition recto verso fanzine"
    extensions = ("pdf",)
    options = [Opt("paper", "Format de la feuille (à plat)", "choice", "a4", PAPER_CHOICES)]

    def process(self, job, path, o, out):
        pages = prepared_pages(path)
        n = len(pages)
        total = (n + 3) // 4 * 4
        pw, ph = float(pages[0].mediabox.width), float(pages[0].mediabox.height)
        blank = PageObject.create_blank_page(width=pw, height=ph)
        pages += [blank] * (total - n)
        W, H = PAPER[o["paper"]]
        W, H = max(W, H), min(W, H)  # feuille en paysage, deux pages côte à côte
        w = PdfWriter()
        lo, hi = 0, total - 1
        side = 0
        while lo < hi:
            job.check()
            left, right = (pages[hi], pages[lo]) if side % 2 == 0 else (pages[lo], pages[hi])
            sheet = w.add_blank_page(W, H)
            place(sheet, left, 0, 0, W / 2, H)
            place(sheet, right, W / 2, 0, W / 2, H)
            lo, hi, side = lo + 1, hi - 1, side + 1
            job.fraction(lo / (total / 2))
        dest = out_path(out, path, tag=tr(" (livret)"))
        w.write(str(dest))
        job.log(tr("{name} : {total} feuille(s) recto verso", name=path.name, total=total // 4)
                + (tr(", {total} page(s) blanche(s) ajoutée(s)", total=total - n) if total > n else ""))
        return dest


@register
class PdfResize(BatchTool):
    id = "pdf-resize"
    name = "Uniformiser le format des pages"
    category = CAT
    description = "Met toutes les pages au même format (A4, Lettre…) en les réduisant ou agrandissant proportionnellement."
    keywords = "a4 format taille pages uniformiser redimensionner lettre"
    extensions = ("pdf",)
    options = [
        Opt("paper", "Format", "choice", "a4", PAPER_CHOICES),
        Opt("orient", "Orientation", "choice", "auto", [("auto", "Selon chaque page"), ("p", "Portrait"), ("l", "Paysage")]),
        Opt("margin", "Marge", "int", 0, minimum=0, maximum=40, suffix=" mm"),
    ]

    def process(self, job, path, o, out):
        pages = prepared_pages(path)
        W0, H0 = PAPER[o["paper"]]
        m = o["margin"] * MM
        w = PdfWriter()
        for i, page in enumerate(pages):
            job.check()
            land = (float(page.mediabox.width) > float(page.mediabox.height)) if o["orient"] == "auto" else o["orient"] == "l"
            W, H = (max(W0, H0), min(W0, H0)) if land else (W0, H0)
            sheet = w.add_blank_page(W, H)
            place(sheet, page, m, m, W - 2 * m, H - 2 * m)
            job.fraction(i / len(pages))
        dest = out_path(out, path, tag=f" ({dict(PAPER_CHOICES)[o['paper']]})")
        w.write(str(dest))
        return dest


@register
class PdfSign(BatchTool):
    id = "pdf-sign"
    name = "Signer un PDF (image de signature)"
    category = CAT
    description = ("Appose l'image de votre signature (ou un tampon) sur une page, à l'endroit choisi. "
                   "Astuce : photographiez votre signature sur fond blanc, le fond est retiré automatiquement.")
    keywords = "signer signature tampon parapher contrat paraphe"
    extensions = ("pdf",)
    options = [
        Opt("image", "Image de la signature", "file", file_filter="Images (*.png *.jpg *.jpeg *.webp)"),
        Opt("page", "Page(s)", "str", "-1", placeholder="-1 = dernière", help="-1 = dernière page ; " + PAGES_HELP),
        Opt("pos", "Position", "choice", "br", [("br", "En bas à droite"), ("bl", "En bas à gauche"),
                                                ("bc", "En bas au centre"), ("tr", "En haut à droite"),
                                                ("tl", "En haut à gauche"), ("custom", "Coordonnées précises")]),
        Opt("x", "Depuis la gauche", "int", 120, minimum=0, maximum=1000, suffix=" mm", visible_if=("pos", ("custom",))),
        Opt("y", "Depuis le haut", "int", 230, minimum=0, maximum=1000, suffix=" mm", visible_if=("pos", ("custom",))),
        Opt("width", "Largeur de la signature", "int", 50, minimum=5, maximum=300, suffix=" mm"),
        Opt("whiten", "Rendre le fond blanc transparent", "bool", True),
        Opt("date", "Ajouter « Le jj/mm/aaaa » sous la signature", "bool", False),
    ]

    def validate(self, o):
        return None if o["image"] and Path(o["image"]).is_file() else tr("Choisissez l'image de la signature.")

    def process(self, job, path, o, out):
        import datetime as dt

        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QImage

        from ..images.essentiels import open_image

        im = open_image(Path(o["image"])).convert("RGBA")
        if o["whiten"]:
            px = im.getdata()
            im.putdata([(r, g, b, 0) if r > 200 and g > 200 and b > 200 else (r, g, b, a) for r, g, b, a in px])
            box = im.getbbox()
            if box:
                im = im.crop(box)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        qimg = QImage.fromData(buf.getvalue())
        n = len(open_pdf(path).pages)
        spec = o["page"].strip()
        sel = {n - 1} if spec in ("-1", "") else set(parse_ranges(spec, n))
        sw = o["width"] * MM
        sh = sw * im.height / max(im.width, 1)
        stamp = tr("Le {d:%d/%m/%Y}", d=dt.date.today())

        def draw(p, i, w, h):
            m = 15 * MM
            extra = 16 if o["date"] else 0
            pos = o["pos"]
            if pos == "custom":
                x, y = o["x"] * MM, o["y"] * MM
            else:
                x = {"l": m, "r": w - m - sw}.get(pos[1], (w - sw) / 2)
                y = m if pos[0] == "t" else h - m - sh - extra
            p.setRenderHint(p.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(x, y, sw, sh), qimg)
            if o["date"]:
                f = QFont("Helvetica")
                f.setPointSizeF(9)
                p.setFont(f)
                p.setPen(QColor(40, 40, 40))
                p.drawText(QRectF(x - 20, y + sh + 2, sw + 40, 14), Qt.AlignmentFlag.AlignHCenter, stamp)

        return apply_overlay(job, path, out_path(out, path, tag=tr(" (signé)")), draw, sel)


@register
class PdfExtractImages(BatchTool):
    id = "pdf-extract-images"
    name = "Extraire les images d'un PDF"
    category = CAT
    description = "Récupère toutes les photos et illustrations contenues dans un PDF, dans leur qualité d'origine."
    keywords = "extraire images photos pdf récupérer illustrations"
    extensions = ("pdf",)
    options = [Opt("min", "Ignorer les images de moins de", "int", 32, minimum=0, maximum=2000, suffix=" px",
                   help="Évite les petits logos et puces")]

    def process(self, job, path, o, out):
        r = open_pdf(path)
        folder = out / f"{safe_name(path.stem)} - images"
        folder.mkdir(exist_ok=True)
        seen, count = set(), 0
        for i, page in enumerate(r.pages):
            job.check()
            job.fraction(i / len(r.pages))
            try:
                imgs = list(page.images)
            except Exception as e:  # noqa: BLE001
                job.log(tr("page {i} : {e}", i=i + 1, e=e))
                continue
            for k, img in enumerate(imgs):
                data = img.data
                key = hash(data)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    pil = img.image
                    if pil is not None and min(pil.size) < o["min"]:
                        continue
                except Exception:  # noqa: BLE001
                    pil = None
                ext = Path(img.name).suffix or ".png"
                dest = unique_path(folder / f"page{i + 1:03d}-{k + 1}{ext}")
                dest.write_bytes(data)
                count += 1
        if not count:
            if not any(folder.iterdir()):
                folder.rmdir()
            raise ToolError(tr("aucune image trouvée dans ce PDF."))
        job.log(tr("{name} : {count} image(s)", name=path.name, count=count))
        return folder


@register
class PdfEditMeta(BatchTool):
    id = "pdf-edit-meta"
    name = "Modifier titre et auteur d'un PDF"
    category = CAT
    description = "Change le titre, l'auteur, le sujet et les mots-clés affichés par les lecteurs PDF et les moteurs de recherche."
    keywords = "titre auteur propriétés métadonnées sujet mots-clés"
    extensions = ("pdf",)
    options = [
        Opt("title", "Titre", "str", "", placeholder="inchangé ; {nom} = nom du fichier"),
        Opt("author", "Auteur", "str", "", placeholder="inchangé"),
        Opt("subject", "Sujet", "str", "", placeholder="inchangé"),
        Opt("keywords", "Mots-clés", "str", "", placeholder="inchangé"),
        Opt("creator", "Logiciel de création", "str", "", placeholder="inchangé"),
    ]

    def process(self, job, path, o, out):
        w = PdfWriter(clone_from=open_pdf(path))
        meta = dict(w.metadata or {})
        for k, key in (("title", "/Title"), ("author", "/Author"), ("subject", "/Subject"), ("keywords", "/Keywords"),
                       ("creator", "/Creator")):
            if o[k].strip():
                meta[key] = o[k].strip().replace("{nom}", path.stem)
        w.add_metadata(meta)
        if "/Title" in meta:
            from pypdf.generic import BooleanObject, DictionaryObject, NameObject

            prefs = w._root_object.get("/ViewerPreferences") or DictionaryObject()
            prefs[NameObject("/DisplayDocTitle")] = BooleanObject(True)
            w._root_object[NameObject("/ViewerPreferences")] = prefs
        dest = out_path(out, path)
        w.write(str(dest))
        return dest


def _device_to_page(page, size, x: int, y: int) -> tuple[float, float]:
    """Pixel d'un rendu PDFium (taille size, sans rotation supplémentaire) → coordonnées PDF de la page."""
    import ctypes

    import pypdfium2.raw as pdfium_c

    px, py = ctypes.c_double(), ctypes.c_double()
    pdfium_c.FPDF_DeviceToPage(page.raw, 0, 0, size[0], size[1], 0, x, y, ctypes.byref(px), ctypes.byref(py))
    return px.value, py.value


@register
class PdfCrop(BatchTool):
    id = "pdf-crop"
    name = "Rogner les marges d'un PDF"
    category = CAT
    description = "Supprime les marges blanches (détection automatique) ou rogne d'une valeur fixe : idéal pour lire sur liseuse."
    keywords = "rogner marges crop blanc liseuse recadrer"
    extensions = ("pdf",)
    options = [
        Opt("mode", "Rogner", "choice", "auto", [("auto", "Automatiquement (marges blanches)"), ("fixed", "D'une valeur fixe")]),
        Opt("keep", "Marge à conserver", "int", 5, minimum=0, maximum=50, suffix=" mm", visible_if=("mode", ("auto",))),
        Opt("same", "Même rognage sur toutes les pages", "bool", True, visible_if=("mode", ("auto",))),
        Opt("top", "Haut", "int", 15, minimum=0, maximum=200, suffix=" mm", visible_if=("mode", ("fixed",))),
        Opt("bottom", "Bas", "int", 15, minimum=0, maximum=200, suffix=" mm", visible_if=("mode", ("fixed",))),
        Opt("left", "Gauche", "int", 15, minimum=0, maximum=200, suffix=" mm", visible_if=("mode", ("fixed",))),
        Opt("right", "Droite", "int", 15, minimum=0, maximum=200, suffix=" mm", visible_if=("mode", ("fixed",))),
    ]

    def process(self, job, path, o, out):
        import pypdfium2 as pdfium
        from PIL import ImageOps

        w = PdfWriter(clone_from=open_pdf(path))
        boxes = []
        if o["mode"] == "auto":
            doc = pdfium.PdfDocument(str(path))
            for i in range(len(doc)):
                job.check()
                job.fraction(i / len(doc) / 2)
                pg = doc[i]
                scale = 0.5
                im = pg.render(scale=scale, rotation=0).to_pil().convert("L")
                bbox = ImageOps.invert(im).point(lambda v: 255 if v > 12 else 0).getbbox()
                if not bbox:
                    boxes.append(None)
                    continue
                # pixels → coordonnées PDF de la page, par PDFium lui-même : CropBox décalée et /Rotate compris
                pts = [_device_to_page(pg, im.size, x, y) for x, y in ((bbox[0], bbox[1]), (bbox[2], bbox[3]))]
                xs, ys = sorted(q[0] for q in pts), sorted(q[1] for q in pts)
                boxes.append((xs[0], ys[0], xs[1], ys[1]))
            doc.close()
            valid = [b for b in boxes if b]
            if not valid:
                raise ToolError(tr("pages vides : rien à rogner."))
            if o["same"]:
                u = (min(b[0] for b in valid), min(b[1] for b in valid), max(b[2] for b in valid), max(b[3] for b in valid))
                boxes = [u if b else None for b in boxes]
        k = o["keep"] * MM
        for i, page in enumerate(w.pages):
            job.fraction(0.5 + i / len(w.pages) / 2)
            if o["mode"] == "fixed" and page.get("/Rotate", 0):
                page.transfer_rotation_to_content()  # haut/bas/gauche/droite tels qu'affichés
            mb, cb = page.mediabox, page.cropbox  # zone visible : intersection des deux
            L, B = max(float(mb.left), float(cb.left)), max(float(mb.bottom), float(cb.bottom))
            R, T = min(float(mb.right), float(cb.right)), min(float(mb.top), float(cb.top))
            if o["mode"] == "fixed":
                nl, nb = L + o["left"] * MM, B + o["bottom"] * MM
                nr, nt = R - o["right"] * MM, T - o["top"] * MM
            else:
                if not boxes[i]:
                    continue
                x0, y0, x1, y1 = boxes[i]  # déjà en coordonnées de la page (non tournée)
                nl, nr = max(L, x0 - k), min(R, x1 + k)
                nb, nt = max(B, y0 - k), min(T, y1 + k)
            if nr - nl < 20 or nt - nb < 20:
                raise ToolError(tr("page {i} : rognage trop important.", i=i + 1))
            page.mediabox.lower_left = (nl, nb)
            page.mediabox.upper_right = (nr, nt)
            page.cropbox.lower_left = (nl, nb)
            page.cropbox.upper_right = (nr, nt)
        dest = out_path(out, path, tag=tr(" (rogné)"))
        w.write(str(dest))
        return dest


@register
class PdfBlankPages(BatchTool):
    id = "pdf-blank"
    name = "Pages blanches : supprimer ou insérer"
    category = CAT
    description = ("Retire les pages blanches d'un document numérisé, ou insère une page blanche après chaque page "
                   "(prise de notes) ou à la fin (impression recto verso).")
    keywords = "page blanche vide supprimer insérer scan recto verso notes"
    extensions = ("pdf",)
    options = [
        Opt("mode", "Action", "choice", "remove", [("remove", "Supprimer les pages blanches"),
                                                   ("after", "Insérer une page blanche après chaque page"),
                                                   ("even", "Compléter pour avoir un nombre pair de pages")]),
        Opt("tol", "Sensibilité", "choice", 0.3, [(0.1, "Stricte (vraiment vide)"), (0.3, "Normale"),
                                                  (1.0, "Tolérante (scan avec poussières)")],
            visible_if=("mode", ("remove",))),
    ]

    def process(self, job, path, o, out):
        r = open_pdf(path)
        w = PdfWriter()
        n = len(r.pages)
        if o["mode"] == "remove":
            import pypdfium2 as pdfium

            doc = pdfium.PdfDocument(str(path))
            removed = []
            for i in range(n):
                job.check()
                job.fraction(i / n)
                if page_has_text(doc[i]):  # un seul mot suffit : la page n'est pas blanche
                    w.add_page(r.pages[i])
                    continue
                # scan : les poussières isolées (1-2 px) sont effacées par le filtre médian, pas les traits d'écriture
                import numpy as np

                im = doc[i].render(scale=1.0).to_pil().convert("L").filter(ImageFilter.MedianFilter(3))
                ink = int((np.asarray(im) < 180).sum())  # pixels d'encre à 72 ppp (une ligne de texte : > 50)
                if ink < {0.1: 5, 0.3: 20, 1.0: 120}.get(o["tol"], 20):
                    removed.append(i + 1)
                else:
                    w.add_page(r.pages[i])
            doc.close()
            if not removed:
                raise ToolError(tr("aucune page blanche détectée."))
            if len(removed) == n:
                raise ToolError(tr("toutes les pages semblent blanches : choisissez une sensibilité plus stricte."))
            job.log(tr("{name} : page(s) supprimée(s) : {join}", name=path.name, join=', '.join(map(str, removed))))
        else:
            for i, page in enumerate(r.pages):
                w.add_page(page)
                if o["mode"] == "after":
                    w.add_blank_page(float(page.mediabox.width), float(page.mediabox.height))
            if o["mode"] == "even":
                if n % 2 == 0:
                    raise ToolError(tr("le document a déjà un nombre pair de pages."))
                last = r.pages[-1]
                w.add_blank_page(float(last.mediabox.width), float(last.mediabox.height))
        dest = out_path(out, path, tag=tr(" (pages blanches)"))
        w.write(str(dest))
        return dest


@register
class PdfGrayscale(BatchTool):
    id = "pdf-grayscale"
    name = "Convertir un PDF en noir et blanc"
    category = CAT
    description = ("Passe tout le document en niveaux de gris, pour économiser l'encre couleur. "
                   "Le texte reste sélectionnable.")
    keywords = "noir blanc gris niveaux encre imprimer couleur"
    extensions = ("pdf",)

    def process(self, job, path, o, out):
        dest = out_path(out, path, tag=" (N&B)")
        gs = find_exe("gs") or find_exe("gswin64c") or find_exe("gswin32c")
        if gs:  # Ghostscript, s'il est là, gère aussi les dégradés et motifs
            try:
                job.exec_cmd([gs, "-sDEVICE=pdfwrite", "-sColorConversionStrategy=Gray",
                              "-dProcessColorModel=/DeviceGray", "-dCompatibilityLevel=1.6", "-dNOPAUSE", "-dQUIET",
                              "-dBATCH", f"-sOutputFile={dest}", str(path)])
                return dest
            except ToolError as e:
                job.log(tr("Ghostscript : {e} — conversion intégrée.", e=e))
        grayscale_pdf(job, path, dest)
        return dest


def _lum(r: float, g: float, b: float) -> float:
    return round(max(0.0, min(1.0, 0.299 * r + 0.587 * g + 0.114 * b)), 4)


def _cmyk_lum(c: float, m: float, y: float, k: float) -> float:
    return _lum((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))


def _cs_components(name, resources) -> int | None:
    """Nombre de composantes d'un espace colorimétrique convertible (3 = RVB, 4 = CMJN), sinon None."""
    direct = {"/DeviceRGB": 3, "/CalRGB": 3, "/DeviceCMYK": 4, "/RGB": 3, "/CMYK": 4}
    if name in direct:
        return direct[name]
    try:
        cs = resources["/ColorSpace"][name].get_object()
    except (KeyError, TypeError, AttributeError):
        return None
    if isinstance(cs, ArrayObject) and cs:
        kind = cs[0]
        if kind == "/ICCBased":
            n = int(cs[1].get_object().get("/N", 0))
            return n if n in (3, 4) else None
        if kind == "/CalRGB":
            return 3
    elif cs in direct:
        return direct[cs]
    return None


def _gray_ops(operations: list, resources) -> list:
    """Réécrit les opérateurs de couleur d'un flux de contenu en niveaux de gris."""
    fill = stroke = None  # composantes de l'espace courant converti en gris
    stack = []
    out = []
    num = (int, float, FloatObject, NumberObject)
    for operands, op in operations:
        if op == b"q":
            stack.append((fill, stroke))
        elif op == b"Q" and stack:
            fill, stroke = stack.pop()
        if op in (b"rg", b"RG") and len(operands) == 3:
            out.append(([FloatObject(_lum(*map(float, operands)))], b"g" if op == b"rg" else b"G"))
            fill, stroke = (None, stroke) if op == b"rg" else (fill, None)
            continue
        if op in (b"k", b"K") and len(operands) == 4:
            out.append(([FloatObject(_cmyk_lum(*map(float, operands)))], b"g" if op == b"k" else b"G"))
            fill, stroke = (None, stroke) if op == b"k" else (fill, None)
            continue
        if op in (b"cs", b"CS") and operands:
            n = _cs_components(operands[0], resources)
            if op == b"cs":
                fill = n
            else:
                stroke = n
            if n:
                out.append(([NameObject("/DeviceGray")], op))
                continue
        if op in (b"sc", b"scn", b"SC", b"SCN"):
            n = fill if op in (b"sc", b"scn") else stroke
            if n and len(operands) == n and all(isinstance(x, num) for x in operands):
                vals = list(map(float, operands))
                out.append(([FloatObject(_lum(*vals) if n == 3 else _cmyk_lum(*vals))], op))
                continue
        out.append((operands, op))
    return out


def grayscale_pdf(job, path: Path, dest: Path) -> None:
    """Niveaux de gris sans Ghostscript : couleurs vectorielles (texte, traits, aplats) et images."""
    from pypdf.generic import ContentStream

    w = PdfWriter(clone_from=open_pdf(path))
    done_forms: set = set()

    def convert_forms(resources):
        xobjs = resources.get("/XObject") if resources else None
        if not xobjs:
            return
        for key in list(xobjs.keys()):
            ref = xobjs.raw_get(key)
            xo = xobjs[key].get_object()
            ident = getattr(ref, "idnum", id(xo))
            if xo.get("/Subtype") != "/Form" or ident in done_forms:
                continue
            done_forms.add(ident)
            res = xo.get("/Resources") or resources
            res = res.get_object() if res else res
            cs = ContentStream(xo, w)
            cs.operations = _gray_ops(cs.operations, res)
            xo.set_data(cs.get_data())
            convert_forms(res)

    n = len(w.pages)
    imgs = 0
    for i, page in enumerate(w.pages):
        job.check()
        job.fraction(i / n)
        res = page.get("/Resources")
        res = res.get_object() if res else {}
        contents = page.get_contents()
        if contents is not None:
            cs = ContentStream(contents, w)
            cs.operations = _gray_ops(cs.operations, res)
            page.replace_contents(cs)
        convert_forms(res)
        for img in page.images:
            try:
                im = img.image
                if im is None or im.mode in ("L", "1", "LA", "I", "I;16"):
                    continue
                g = im.convert("LA") if "A" in im.getbands() else im.convert("L")
                img.replace(g, quality=85)
                imgs += 1
            except Exception as e:  # noqa: BLE001
                job.log(tr("page {i} : image laissée en couleur ({e})", i=i + 1, e=e))
    w.compress_identical_objects()
    w.write(str(dest))
    job.log(tr("{name} : {n} page(s), {imgs} image(s) converties.", name=path.name, n=n, imgs=imgs))


@register
class PdfFlatten(BatchTool):
    id = "pdf-flatten"
    name = "Aplatir un PDF (en images)"
    category = CAT
    description = ("Transforme chaque page en image : formulaires, annotations et calques figés, texte non "
                   "sélectionnable. Utile avant d'envoyer un document rempli ou caviardé.")
    keywords = "aplatir flatten formulaire figer rasteriser caviarder annotations"
    extensions = ("pdf",)
    options = [Opt("dpi", "Résolution", "choice", 150, [(100, "100 ppp (léger)"), (150, "150 ppp"), (200, "200 ppp"),
                                                        (300, "300 ppp (impression)")]),
               Opt("gray", "Niveaux de gris", "bool", False)]

    def process(self, job, path, o, out):
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(str(path))
        imgs = []
        w = PdfWriter()
        for i in range(len(doc)):
            job.check()
            job.fraction(i / len(doc))
            pg = doc[i]
            W, H = pg.get_width(), pg.get_height()
            im = pg.render(scale=o["dpi"] / 72, may_draw_forms=True).to_pil()
            im = im.convert("L" if o["gray"] else "RGB")
            buf = io.BytesIO()
            im.save(buf, "PDF", resolution=o["dpi"])
            page = w.add_page(PdfReader(buf).pages[0])
            page.scale_to(W, H)
            imgs.append(buf)
        doc.close()
        w.compress_identical_objects()
        dest = out_path(out, path, tag=tr(" (aplati)"))
        w.write(str(dest))
        return dest


@register
class PdfRepair(BatchTool):
    id = "pdf-repair"
    name = "Réparer un PDF"
    category = CAT
    description = "Tente de réparer un PDF abîmé ou qui s'ouvre mal en reconstruisant sa structure."
    keywords = "réparer corrompu abîmé cassé récupérer erreur ouverture"
    extensions = ("pdf",)

    def process(self, job, path, o, out):
        dest = out_path(out, path, tag=tr(" (réparé)"))
        gs = find_exe("gs") or find_exe("gswin64c") or find_exe("gswin32c")
        errors = []
        if gs:
            try:
                job.exec_cmd([gs, "-o", str(dest), "-sDEVICE=pdfwrite", "-dPDFSETTINGS=/prepress", "-dQUIET", str(path)])
                PdfReader(str(dest))
                job.log(tr("{name} : reconstruit avec Ghostscript.", name=path.name))
                return dest
            except Exception as e:  # noqa: BLE001
                errors.append(f"Ghostscript : {e}")
        try:  # PDFium (moteur de Chrome) relit très bien les fichiers abîmés et réécrit une structure propre
            import pypdfium2 as pdfium

            src = pdfium.PdfDocument(str(path))
            new = pdfium.PdfDocument.new()
            new.import_pages(src)
            n = len(new)
            new.save(str(dest))
            new.close()
            src.close()
            if n and len(PdfReader(str(dest)).pages) == n:
                job.log(tr("{name} : {n} page(s) reconstruite(s).", name=path.name, n=n))
                return dest
            errors.append(tr("PDFium : aucune page lisible"))
        except Exception as e:  # noqa: BLE001
            errors.append(f"PDFium : {e}")
        try:
            r = PdfReader(str(path), strict=False)
            w = PdfWriter()
            ok = 0
            for i, page in enumerate(r.pages):
                try:
                    w.add_page(page)
                    ok += 1
                except Exception as e:  # noqa: BLE001
                    job.log(tr("page {i} irrécupérable : {e}", i=i + 1, e=e))
            if not ok:
                raise ToolError(tr("aucune page récupérable."))
            w.write(str(dest))
            job.log(tr("{name} : {ok}/{len_pages} page(s) récupérée(s).", name=path.name, ok=ok, len_pages=len(r.pages)))
            return dest
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
        raise ToolError(tr("réparation impossible.\n") + "\n".join(errors))


@register
class PdfCompare(BatchTool):
    id = "pdf-compare"
    name = "Comparer deux PDF"
    category = CAT
    description = "Repère les différences de texte entre deux versions d'un document (contrat, devis…), page par page."
    keywords = "comparer différences versions contrat diff modifications"
    extensions = ("pdf",)
    combine = True
    min_files = 2
    drop_text = "Déposez les deux versions du PDF (l'ancienne en premier)"

    def process_all(self, job, paths, o, out):
        import difflib
        import html

        if len(paths) != 2:
            raise ToolError(tr("choisissez exactement deux PDF : l'ancienne version puis la nouvelle."))
        texts = []
        for p in paths:
            r = open_pdf(p)
            lines = []
            for i, pg in enumerate(r.pages):
                job.check()
                for line in (pg.extract_text() or "").splitlines():
                    if line.strip():
                        lines.append((i + 1, " ".join(line.split())))
            texts.append(lines)
        a, b = texts
        sm = difflib.SequenceMatcher(None, [x[1] for x in a], [x[1] for x in b], autojunk=False)
        rows, changes = [], 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            changes += 1
            for k in range(i1, i2):
                rows.append(f"<tr class=del><td>p.{a[k][0]}</td><td>−</td><td>{html.escape(a[k][1])}</td></tr>")
            for k in range(j1, j2):
                rows.append(f"<tr class=add><td>p.{b[k][0]}</td><td>+</td><td>{html.escape(b[k][1])}</td></tr>")
            rows.append("<tr class=sep><td colspan=3></td></tr>")
        ratio = sm.ratio() * 100
        body = "".join(rows) or tr("<tr><td colspan=3>Aucune différence de texte.</td></tr>")
        title = tr("Comparaison de « {a} » et « {b} »", a=html.escape(paths[0].name), b=html.escape(paths[1].name))
        summary = tr("{changes} zone(s) modifiée(s) — textes identiques à {ratio:.1f} %.", changes=changes, ratio=ratio)
        doc = f"""<!DOCTYPE html><meta charset=utf-8><title>{tr("Comparaison")}</title>
<style>body{{font:14px system-ui,sans-serif;margin:2em;color:#222}}table{{border-collapse:collapse;width:100%}}
td{{padding:3px 8px;vertical-align:top}}td:first-child{{color:#888;white-space:nowrap}}.del{{background:#fde8e8}}
.add{{background:#e6f6e9}}.sep td{{height:10px}}</style>
<h2>{title}</h2>
<p>{summary} <span style=background:#fde8e8>− {tr("supprimé")}</span>
<span style=background:#e6f6e9>+ {tr("ajouté")}</span></p><table>{body}</table>"""
        dest = unique_path(out / tr("Comparaison - {stem}.html", stem=safe_name(paths[0].stem)))
        dest.write_text(doc, encoding="utf-8")
        job.log(tr("{changes} zone(s) modifiée(s), {ratio:.1f} % identique", changes=changes, ratio=ratio))
        return dest


__all__ = ["tempfile"]
