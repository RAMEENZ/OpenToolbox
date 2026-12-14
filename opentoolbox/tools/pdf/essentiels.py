"""Outils PDF : fusion, découpe, pages, rotation, compression, mot de passe, conversion."""
from __future__ import annotations

import io
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from ...core import BatchTool, Opt, ToolError, find_exe, out_path, safe_name, unique_path
from .. import register
from ...i18n import tr

CAT = "PDF"


def open_pdf(path: Path, password: str = "") -> PdfReader:
    try:
        r = PdfReader(str(path))
    except Exception as e:  # noqa: BLE001
        raise ToolError(tr("PDF illisible : {e}", e=e))
    if r.is_encrypted:
        if not r.decrypt(password or ""):
            raise ToolError(tr("ce PDF est protégé par un mot de passe (utilisez « Retirer le mot de passe »)."))
    return r


def parse_ranges(spec: str, n: int) -> list[int]:
    """« 1-3, 5, 8- » → indices 0-based dans l'ordre donné. Vide → toutes les pages."""
    spec = (spec or "").strip()
    if not spec:
        return list(range(n))
    pages: list[int] = []
    for part in spec.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                start = int(a) if a.strip() else 1
                end = int(b) if b.strip() else n
                step = 1 if end >= start else -1
                pages += list(range(start, end + step, step))
            else:
                pages.append(int(part))
        except ValueError:
            raise ToolError(tr("Plage de pages invalide : « {part} »", part=part))
    bad = [p for p in pages if p < 1 or p > n]
    if bad:
        raise ToolError(tr("Page(s) hors du document ({n} pages) : {join}", n=n, join=', '.join(map(str, bad[:5]))))
    return [p - 1 for p in pages]


def write_pages(reader: PdfReader, indices: list[int], dest: Path) -> Path:
    w = PdfWriter()
    for i in indices:
        w.add_page(reader.pages[i])
    w.write(str(dest))
    return dest


PAGES_HELP = "Exemples : « 1-3, 5, 8- ». L'ordre indiqué est respecté (« 3,1,2 » réordonne)."


@register
class MergePdf(BatchTool):
    id = "pdf-merge"
    name = "Fusionner des PDF"
    category = CAT
    description = "Assemble plusieurs PDF en un seul, dans l'ordre de la liste (glissez pour réordonner)."
    keywords = "merge combiner assembler joindre"
    extensions = ("pdf",)
    combine = True
    min_files = 2
    options = [Opt("name", "Nom du fichier", "str", "Fusion")]

    def process_all(self, job, paths, o, out):
        w = PdfWriter()
        for i, p in enumerate(paths):
            job.check()
            job.fraction(i / len(paths))
            r = open_pdf(p)
            w.append(r)
            job.log(tr("+ {name} ({len_pages} pages)", name=p.name, len_pages=len(r.pages)))
        dest = unique_path(out / f"{safe_name(o['name'] or 'Fusion')}.pdf")
        w.write(str(dest))
        return dest


@register
class SplitPdf(BatchTool):
    id = "pdf-split"
    name = "Découper un PDF"
    category = CAT
    description = "Sépare un PDF en plusieurs fichiers : chaque page, toutes les N pages, ou selon des plages."
    keywords = "split séparer diviser"
    extensions = ("pdf",)
    options = [
        Opt("mode", "Découper", "choice", "each",
            [("each", "Une page par fichier"), ("every", "Toutes les N pages"), ("ranges", "Selon des plages")]),
        Opt("n", "Pages par fichier", "int", 2, minimum=1, visible_if=("mode", ("every",))),
        Opt("ranges", "Plages", "str", "", placeholder="1-3, 4-10, 11-",
            help="Chaque plage séparée par une virgule devient un fichier.", visible_if=("mode", ("ranges",))),
    ]

    def process(self, job, path, o, out):
        r = open_pdf(path)
        n = len(r.pages)
        groups: list[list[int]]
        if o["mode"] == "each":
            groups = [[i] for i in range(n)]
        elif o["mode"] == "every":
            k = o["n"]
            groups = [list(range(i, min(i + k, n))) for i in range(0, n, k)]
        else:
            groups = [parse_ranges(part, n) for part in o["ranges"].split(",") if part.strip()]
            if not groups:
                raise ToolError(tr("indiquez au moins une plage."))
        sub = out / safe_name(path.stem)
        sub.mkdir(exist_ok=True)
        res = []
        for gi, g in enumerate(groups):
            job.check()
            job.fraction(gi / len(groups))
            label = f"{g[0] + 1}" if len(g) == 1 else f"{g[0] + 1}-{g[-1] + 1}"
            res.append(write_pages(r, g, unique_path(sub / f"{path.stem} - p{label}.pdf")))
        return res


@register
class ExtractPages(BatchTool):
    id = "pdf-extract"
    name = "Extraire / réordonner des pages"
    category = CAT
    description = "Crée un nouveau PDF ne contenant que les pages choisies, dans l'ordre indiqué."
    keywords = "pages extraire réordonner organiser"
    extensions = ("pdf",)
    options = [Opt("pages", "Pages à garder", "str", "", placeholder="1-3, 5", help=PAGES_HELP)]

    def validate(self, o):
        return None if o["pages"].strip() else tr("Indiquez les pages à garder.")

    def process(self, job, path, o, out):
        r = open_pdf(path)
        return write_pages(r, parse_ranges(o["pages"], len(r.pages)), out_path(out, path, tag=tr(" (extrait)")))


@register
class DeletePages(BatchTool):
    id = "pdf-delete"
    name = "Supprimer des pages"
    category = CAT
    description = "Retire des pages d'un PDF."
    keywords = "pages supprimer enlever"
    extensions = ("pdf",)
    options = [Opt("pages", "Pages à supprimer", "str", "", placeholder="2, 7-9", help=PAGES_HELP)]

    def validate(self, o):
        return None if o["pages"].strip() else tr("Indiquez les pages à supprimer.")

    def process(self, job, path, o, out):
        r = open_pdf(path)
        drop = set(parse_ranges(o["pages"], len(r.pages)))
        keep = [i for i in range(len(r.pages)) if i not in drop]
        if not keep:
            raise ToolError(tr("toutes les pages seraient supprimées."))
        return write_pages(r, keep, out_path(out, path))


@register
class ReversePdf(BatchTool):
    id = "pdf-reverse"
    name = "Inverser l'ordre des pages"
    category = CAT
    description = "Met la dernière page en premier (pratique après une numérisation recto/verso)."
    extensions = ("pdf",)

    def process(self, job, path, o, out):
        r = open_pdf(path)
        return write_pages(r, list(range(len(r.pages)))[::-1], out_path(out, path, tag=tr(" (inversé)")))


@register
class RotatePdf(BatchTool):
    id = "pdf-rotate"
    name = "Faire pivoter un PDF"
    category = CAT
    description = "Tourne toutes les pages ou seulement certaines."
    keywords = "rotation tourner"
    extensions = ("pdf",)
    options = [
        Opt("angle", "Rotation", "choice", 90, [(90, "90° à droite"), (270, "90° à gauche"), (180, "180°")]),
        Opt("pages", "Pages", "str", "", placeholder="toutes", help=PAGES_HELP),
    ]

    def process(self, job, path, o, out):
        r = open_pdf(path)
        sel = set(parse_ranges(o["pages"], len(r.pages)))
        w = PdfWriter()
        for i, page in enumerate(r.pages):
            p = w.add_page(page)
            if i in sel:
                p.rotate(o["angle"])
        dest = out_path(out, path)
        w.write(str(dest))
        return dest


@register
class CompressPdf(BatchTool):
    id = "pdf-compress"
    name = "Compresser un PDF"
    category = CAT
    description = ("Réduit la taille d'un PDF en recompressant les images. Utilise Ghostscript s'il est "
                   "installé (meilleur résultat), sinon un moteur intégré.")
    keywords = "réduire taille alléger compress"
    extensions = ("pdf",)
    options = [
        Opt("level", "Compression", "choice", "medium",
            [("light", "Légère (haute qualité)"), ("medium", "Équilibrée"), ("strong", "Forte (petite taille)")]),
    ]
    LEVELS = {"light": ("/printer", 85, 2400), "medium": ("/ebook", 70, 1600), "strong": ("/screen", 50, 1000)}

    def process(self, job, path, o, out):
        import tempfile

        gs_setting, quality, max_px = self.LEVELS[o["level"]]
        dest = out_path(out, path)
        before = path.stat().st_size
        best, best_size = None, before
        with tempfile.TemporaryDirectory(prefix="otb-pdf-") as tmp:
            gs = find_exe("gs") or find_exe("gswin64c") or find_exe("gswin32c")
            candidates = []
            if gs:
                c = Path(tmp) / "gs.pdf"
                try:
                    job.exec_cmd([gs, "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.6", f"-dPDFSETTINGS={gs_setting}",
                                  "-dNOPAUSE", "-dQUIET", "-dBATCH", "-dDetectDuplicateImages=true",
                                  f"-sOutputFile={c}", str(path)])
                    candidates.append(c)
                except ToolError as e:
                    job.log(tr("Ghostscript : {e}", e=e))
            if not candidates or candidates[0].stat().st_size >= before * 0.9:
                c = Path(tmp) / "builtin.pdf"
                self._builtin(job, path, c, quality, max_px)
                candidates.append(c)
            for c in candidates:
                if c.stat().st_size < best_size:
                    best, best_size = c, c.stat().st_size
            dest.write_bytes((best or path).read_bytes())
        if best is None:
            job.log(tr("{name} : déjà optimisé, original conservé.", name=path.name))
        else:
            job.log(tr("{name} : {before} Ko → {best_size} Ko (−{v} %)", name=path.name, before=before // 1024, best_size=best_size // 1024, v=100 - best_size * 100 // before))
        return dest

    @staticmethod
    def _builtin(job, path: Path, dest: Path, quality: int, max_px: int) -> None:
        r = open_pdf(path)
        w = PdfWriter(clone_from=r)
        n = len(w.pages)
        for i, page in enumerate(w.pages):
            job.check()
            job.fraction(i / max(n, 1))
            try:
                imgs = list(page.images)
            except Exception:  # noqa: BLE001
                imgs = []
            for img in imgs:
                try:
                    im = img.image
                    if im is None or im.mode not in ("RGB", "L", "CMYK"):
                        continue
                    if max(im.size) > max_px:
                        im = im.copy()
                        im.thumbnail((max_px, max_px))
                    if im.mode == "CMYK":
                        im = im.convert("RGB")
                    img.replace(im, quality=quality)
                except Exception:  # noqa: BLE001, S112 (image non prise en charge : on la laisse)
                    continue
            page.compress_content_streams()
        w.compress_identical_objects()  # par défaut : supprime doublons et objets orphelins
        w.write(str(dest))


@register
class ProtectPdf(BatchTool):
    id = "pdf-protect"
    name = "Protéger par mot de passe"
    category = CAT
    description = "Chiffre un PDF (AES-256) : le mot de passe sera demandé à l'ouverture."
    keywords = "chiffrer verrouiller sécurité password"
    extensions = ("pdf",)
    options = [
        Opt("pw", "Mot de passe", "password"),
        Opt("pw2", "Confirmer", "password"),
        Opt("print", "Autoriser l'impression", "bool", True),
        Opt("copy", "Autoriser la copie de texte", "bool", True),
    ]

    def validate(self, o):
        if not o["pw"]:
            return tr("Saisissez un mot de passe.")
        if o["pw"] != o["pw2"]:
            return tr("Les deux mots de passe ne correspondent pas.")
        return None

    def process(self, job, path, o, out):
        from pypdf.constants import UserAccessPermissions as P

        r = open_pdf(path)
        w = PdfWriter(clone_from=r)
        perms = P.MODIFY | P.ADD_OR_MODIFY | P.FILL_FORM_FIELDS | P.ASSEMBLE_DOC
        if o["print"]:
            perms |= P.PRINT | P.PRINT_TO_REPRESENTATION
        if o["copy"]:
            perms |= P.EXTRACT | P.EXTRACT_TEXT_AND_GRAPHICS
        import secrets

        w.encrypt(user_password=o["pw"], owner_password=secrets.token_urlsafe(24),
                  algorithm="AES-256", permissions_flag=perms)
        dest = out_path(out, path, tag=tr(" (protégé)"))
        w.write(str(dest))
        return dest


@register
class UnlockPdf(BatchTool):
    id = "pdf-unlock"
    name = "Retirer le mot de passe"
    category = CAT
    description = "Enregistre une copie non protégée d'un PDF dont vous connaissez le mot de passe."
    keywords = "déverrouiller déchiffrer unlock"
    extensions = ("pdf",)
    options = [Opt("pw", "Mot de passe", "password", help="Laissez vide si le PDF ne s'ouvre qu'avec des restrictions.")]

    def process(self, job, path, o, out):
        r = PdfReader(str(path))
        if r.is_encrypted and not r.decrypt(o["pw"]):
            raise ToolError(tr("mot de passe incorrect."))
        w = PdfWriter(clone_from=r)
        dest = out_path(out, path, tag=tr(" (déverrouillé)"))
        w.write(str(dest))
        return dest


@register
class PdfToImages(BatchTool):
    id = "pdf-to-images"
    name = "PDF en images"
    category = CAT
    description = "Convertit chaque page d'un PDF en image PNG ou JPEG."
    keywords = "convertir png jpg export"
    extensions = ("pdf",)
    options = [
        Opt("fmt", "Format", "choice", "png", [("png", "PNG"), ("jpg", "JPEG"), ("webp", "WebP")]),
        Opt("dpi", "Résolution", "int", 150, minimum=36, maximum=600, step=25, suffix=" ppp"),
        Opt("pages", "Pages", "str", "", placeholder="toutes", help=PAGES_HELP),
        Opt("pw", "Mot de passe (si protégé)", "password"),
    ]

    def process(self, job, path, o, out):
        import pypdfium2 as pdfium

        try:
            doc = pdfium.PdfDocument(str(path), password=o["pw"] or None)
        except pdfium.PdfiumError as e:
            raise ToolError(tr("impossible d'ouvrir le PDF ({e}).", e=e))
        try:
            idx = parse_ranges(o["pages"], len(doc))
            sub = out / safe_name(path.stem)
            sub.mkdir(exist_ok=True)
            res = []
            width = len(str(len(doc)))
            for k, i in enumerate(idx):
                job.check()
                job.fraction(k / len(idx))
                im = doc[i].render(scale=o["dpi"] / 72).to_pil()
                dest = unique_path(sub / f"{path.stem} - {str(i + 1).zfill(width)}.{o['fmt']}")
                if o["fmt"] == "jpg":
                    im.convert("RGB").save(dest, quality=90, dpi=(o["dpi"], o["dpi"]))
                else:
                    im.save(dest, dpi=(o["dpi"], o["dpi"]))
                res.append(dest)
            return res
        finally:
            doc.close()


@register
class ImagesToPdf(BatchTool):
    id = "images-to-pdf"
    name = "Images en PDF"
    category = CAT
    description = "Rassemble des images dans un PDF, une image par page, dans l'ordre de la liste."
    keywords = "jpg png convertir scanner"
    extensions = ("png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff", "gif", "heic", "heif", "avif")
    combine = True
    options = [
        Opt("page", "Taille de page", "choice", "a4",
            [("image", "Taille de l'image"), ("a4", "A4"), ("letter", "US Letter")]),
        Opt("margin", "Marges", "int", 10, minimum=0, maximum=50, suffix=" mm", visible_if=("page", ("a4", "letter"))),
        Opt("name", "Nom du fichier", "str", "Images"),
    ]
    SIZES_MM = {"a4": (210, 297), "letter": (215.9, 279.4)}

    def process_all(self, job, paths, o, out):
        from PIL import Image

        from ..images.essentiels import open_image

        dpi = 150
        pages = []
        for i, p in enumerate(paths):
            job.check()
            job.fraction(i / len(paths))
            im = open_image(p)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, "white")
                im = im.convert("RGBA")
                bg.paste(im, mask=im.split()[-1])
                im = bg
            else:
                im = im.convert("RGB")
            if o["page"] != "image":
                wmm, hmm = self.SIZES_MM[o["page"]]
                if im.width > im.height:
                    wmm, hmm = hmm, wmm
                W, H = int(wmm / 25.4 * dpi), int(hmm / 25.4 * dpi)
                m = int(o["margin"] / 25.4 * dpi)
                fit = im.copy()
                fit.thumbnail((W - 2 * m, H - 2 * m), Image.Resampling.LANCZOS)
                canvas = Image.new("RGB", (W, H), "white")
                canvas.paste(fit, ((W - fit.width) // 2, (H - fit.height) // 2))
                im = canvas
            pages.append(im)
        dest = unique_path(out / f"{safe_name(o['name'] or 'Images')}.pdf")
        pages[0].save(dest, save_all=True, append_images=pages[1:], resolution=dpi)
        return dest


@register
class PdfExtractText(BatchTool):
    id = "pdf-text"
    name = "Extraire le texte d'un PDF"
    category = CAT
    description = "Enregistre le texte d'un PDF dans un fichier .txt (les PDF numérisés n'en contiennent pas)."
    keywords = "texte txt copier"
    extensions = ("pdf",)
    options = [Opt("layout", "Conserver la mise en page", "bool", False)]

    def process(self, job, path, o, out):
        r = open_pdf(path)
        parts = []
        for i, page in enumerate(r.pages):
            job.check()
            job.fraction(i / len(r.pages))
            try:
                t = page.extract_text(extraction_mode="layout" if o["layout"] else "plain")
            except Exception:  # noqa: BLE001
                t = ""
            parts.append(f"--- Page {i + 1} ---\n{t.strip()}\n")
        text = "\n".join(parts)
        if not any(p.split("\n", 1)[1].strip() for p in parts):
            job.log(tr("{name} : aucun texte trouvé (PDF numérisé ?).", name=path.name))
        dest = out_path(out, path, ".txt")
        dest.write_text(text, encoding="utf-8")
        return dest


@register
class PdfRemoveMetadata(BatchTool):
    id = "pdf-metadata"
    name = "Supprimer les métadonnées d'un PDF"
    category = CAT
    description = "Retire l'auteur, le logiciel, les dates et les métadonnées XMP d'un PDF."
    keywords = "confidentialité auteur vie privée"
    extensions = ("pdf",)

    def process(self, job, path, o, out):

        r = open_pdf(path)
        before = dict(r.metadata or {})
        w = PdfWriter(clone_from=r)
        w.metadata = None
        root = w._root_object  # noqa: SLF001
        for key in ("/Metadata", "/PieceInfo"):
            if key in root:
                del root[key]

        def strip(obj, depth=0):  # pages, images et formulaires : XMP et données d'applications (InDesign…)
            obj = obj.get_object()
            for key in ("/Metadata", "/PieceInfo"):
                if key in obj:
                    del obj[key]
            res = obj.get("/Resources")
            if res is not None and depth < 6:
                for x in (res.get_object().get("/XObject") or {}).values():
                    strip(x, depth + 1)

        for page in w.pages:
            strip(page)
        if before:
            job.log(tr("{name} : retiré ", name=path.name) + ", ".join(k.lstrip("/") for k in before))
        dest = out_path(out, path)
        w.write(str(dest))
        return dest


@register
class PdfInfo(BatchTool):
    id = "pdf-info"
    name = "Informations sur un PDF"
    category = CAT
    description = "Affiche le nombre de pages, le format, la protection et les métadonnées."
    extensions = ("pdf",)
    writes_output = False
    run_label = "Analyser"

    def process(self, job, path, o, out):
        r = PdfReader(str(path))
        lines = [f"■ {path.name}", tr("  Taille : {st_size:.0f} Ko", st_size=path.stat().st_size / 1024)]
        lines.append(tr("  Chiffré : {v}", v='oui' if r.is_encrypted else 'non'))
        if r.is_encrypted and not r.decrypt(""):
            job.log("\n".join(lines + ["  (mot de passe requis pour en savoir plus)"]))
            return None
        lines.append(tr("  Pages : {n}", n=len(r.pages)))
        if r.pages:
            b = r.pages[0].mediabox
            lines.append(tr("  Format page 1 : {w:.0f} × {h:.0f} mm", w=float(b.width) / 72 * 25.4,
                            h=float(b.height) / 72 * 25.4))
        lines.append(tr("  Version : {v}", v=r.pdf_header))
        lines.append(tr("  Formulaire : {v}", v=tr("oui") if r.get_fields() else tr("non")))
        for k, v in (r.metadata or {}).items():
            lines.append(f"  {k.lstrip('/')} : {v}")
        job.log("\n".join(lines))
        return None


__all__ = ["open_pdf", "parse_ranges", "io"]


# --------------------------------------------------------------------------- calques (numéros, filigrane)


def overlay_pdf(sizes: list[tuple[float, float]], draw) -> PdfReader:
    """Crée un PDF de calques (une page par taille donnée, en points) dessiné avec QPainter."""
    import tempfile

    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmp.close()
    try:
        return _overlay_pdf(tmp.name, sizes, draw)
    finally:
        Path(tmp.name).unlink(missing_ok=True)  # aussi si draw() échoue


def _overlay_pdf(name: str, sizes, draw) -> PdfReader:
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter

    w = QPdfWriter(name)
    w.setResolution(72)  # 1 unité = 1 point

    def layout(size):
        return QPageLayout(QPageSize(QSizeF(*size), QPageSize.Unit.Point, "", QPageSize.SizeMatchPolicy.ExactMatch),
                           QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Point)

    w.setPageLayout(layout(sizes[0]))
    p = QPainter(w)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    try:
        for i, (pw, ph) in enumerate(sizes):
            if i:
                w.setPageLayout(layout((pw, ph)))
                w.newPage()
            p.save()
            draw(p, i, pw, ph)
            p.restore()
    finally:
        p.end()  # libère le fichier (sinon suppression impossible sous Windows)
    return PdfReader(io.BytesIO(Path(name).read_bytes()))


def apply_overlay(job, path: Path, dest: Path, draw, pages: set[int] | None = None) -> Path:
    from pypdf import Transformation

    r = open_pdf(path)
    w = PdfWriter(clone_from=r)
    for page in w.pages:
        if page.get("/Rotate", 0):
            page.transfer_rotation_to_content()
    # on dessine dans la zone visible (CropBox), souvent plus petite que la MediaBox sur les scans
    sizes = [(float(pg.cropbox.width), float(pg.cropbox.height)) for pg in w.pages]
    ov = overlay_pdf(sizes, draw)
    for i, page in enumerate(w.pages):
        job.check()
        job.fraction(i / len(w.pages))
        if pages is not None and i not in pages:
            continue
        x0, y0 = float(page.cropbox.left), float(page.cropbox.bottom)
        page.merge_transformed_page(ov.pages[i], Transformation().translate(x0, y0))
    w.write(str(dest))
    return dest


POSITIONS = [("bc", "En bas, au centre"), ("br", "En bas, à droite"), ("bl", "En bas, à gauche"),
             ("tc", "En haut, au centre"), ("tr", "En haut, à droite"), ("tl", "En haut, à gauche")]


@register
class PdfPageNumbers(BatchTool):
    id = "pdf-numbers"
    name = "Numéroter les pages"
    category = CAT
    description = "Ajoute les numéros de page (« 3 », « 3 / 12 », « Page 3 sur 12 »…) à la position de votre choix."
    keywords = "numéro pagination numéroter pages"
    extensions = ("pdf",)
    options = [
        Opt("fmt", "Format", "choice", "{n} / {total}",
            [("{n}", "3"), ("{n} / {total}", "3 / 12"), ("Page {n}", "Page 3"), ("Page {n} sur {total}", "Page 3 sur 12"),
             ("- {n} -", "- 3 -")]),
        Opt("pos", "Position", "choice", "bc", POSITIONS),
        Opt("start", "Premier numéro", "int", 1, minimum=0, maximum=100000),
        Opt("skip", "Ne pas numéroter les N premières pages", "int", 0, minimum=0, maximum=10000,
            help="Par exemple 1 pour laisser la couverture sans numéro."),
        Opt("size", "Taille du texte", "int", 10, minimum=5, maximum=48, suffix=" pt"),
        Opt("margin", "Marge", "int", 12, minimum=2, maximum=60, suffix=" mm"),
    ]

    def process(self, job, path, o, out):
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont

        total = len(open_pdf(path).pages)
        shown_total = total - o["skip"]
        m = o["margin"] / 25.4 * 72

        def draw(p, i, w, h):
            if i < o["skip"]:
                return
            n = o["start"] + i - o["skip"]
            text = o["fmt"].format(n=n, total=shown_total + o["start"] - 1)
            f = QFont("Helvetica")
            f.setStyleHint(QFont.StyleHint.SansSerif)
            f.setPointSizeF(o["size"])
            p.setFont(f)
            p.setPen(QColor(60, 60, 60))
            pos = o["pos"]
            box_h = o["size"] * 2
            y = m - o["size"] * 0.5 if pos[0] == "t" else h - m - box_h + o["size"] * 0.5
            rect = QRectF(m, y, w - 2 * m, box_h)
            align = {"c": Qt.AlignmentFlag.AlignHCenter, "r": Qt.AlignmentFlag.AlignRight,
                     "l": Qt.AlignmentFlag.AlignLeft}[pos[1]] | Qt.AlignmentFlag.AlignVCenter
            p.drawText(rect, align, text)

        return apply_overlay(job, path, out_path(out, path, tag=tr(" (numéroté)")), draw)


@register
class PdfWatermark(BatchTool):
    id = "pdf-watermark"
    name = "Ajouter un filigrane (PDF)"
    category = CAT
    description = "Inscrit un texte (CONFIDENTIEL, COPIE, votre nom…) en transparence sur les pages d'un PDF."
    keywords = "filigrane watermark confidentiel tampon brouillon"
    extensions = ("pdf",)
    options = [
        Opt("text", "Texte", "str", "CONFIDENTIEL"),
        Opt("layout", "Disposition", "choice", "diag", [("diag", "En diagonale, au centre"), ("center", "Horizontal, au centre"),
                                                        ("tile", "Répété sur toute la page")]),
        Opt("color", "Couleur", "str", "#d32f2f"),
        Opt("opacity", "Opacité", "int", 18, minimum=3, maximum=100, suffix=" %"),
        Opt("size", "Taille", "int", 0, minimum=0, maximum=300, suffix=" pt", help="0 = taille automatique"),
        Opt("pages", "Pages", "str", "", placeholder="toutes", help=PAGES_HELP),
    ]

    def validate(self, o):
        from PySide6.QtGui import QColor

        if not o["text"].strip():
            return tr("Saisissez le texte du filigrane.")
        if not QColor(o["color"]).isValid():
            return tr("Couleur invalide : {color}", color=o['color'])
        return None

    def process(self, job, path, o, out):
        import math

        from PySide6.QtCore import QPointF, QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QFontMetricsF

        total = len(open_pdf(path).pages)
        sel = set(parse_ranges(o["pages"], total))
        text = o["text"].strip()

        def draw(p, i, w, h):
            f = QFont("Helvetica")
            f.setStyleHint(QFont.StyleHint.SansSerif)
            f.setBold(True)
            diag = math.hypot(w, h)
            if o["size"]:
                f.setPointSizeF(o["size"])
            else:  # taille auto : le texte occupe ~70 % de la diagonale (ou de la largeur)
                f.setPointSizeF(100)
                tw = QFontMetricsF(f).horizontalAdvance(text)
                target = (diag if o["layout"] == "diag" else w) * (0.7 if o["layout"] != "tile" else 0.3)
                f.setPointSizeF(max(8.0, min(200.0, 100 * target / max(tw, 1))))
            p.setFont(f)
            p.setOpacity(o["opacity"] / 100)
            p.setPen(QColor(o["color"]))
            fm = QFontMetricsF(f)
            tw, th = fm.horizontalAdvance(text), fm.height()
            if o["layout"] == "tile":
                p.translate(w / 2, h / 2)
                p.rotate(-math.degrees(math.atan2(h, w)))
                step_x, step_y = tw * 1.6, th * 3
                rng = int(diag / min(step_x, step_y)) + 2
                for gy in range(-rng, rng + 1):
                    for gx in range(-rng, rng + 1):
                        off = step_x / 2 if gy % 2 else 0
                        p.drawText(QPointF(gx * step_x + off - tw / 2, gy * step_y), text)
                return
            p.translate(w / 2, h / 2)
            if o["layout"] == "diag":
                p.rotate(-math.degrees(math.atan2(h, w)))
            p.drawText(QRectF(-tw, -th, 2 * tw, 2 * th), Qt.AlignmentFlag.AlignCenter, text)

        return apply_overlay(job, path, out_path(out, path, tag=tr(" (filigrane)")), draw, sel)
