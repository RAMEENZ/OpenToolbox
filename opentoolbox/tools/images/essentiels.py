"""Outils images (Pillow)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

from ...core import BatchTool, Opt, ToolError, out_path
from .. import register
from ...i18n import tr

try:  # prise en charge HEIC/HEIF (photos d'iPhone) si pillow-heif est installé
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass

CAT = "Images"
IMG_EXT = ("png", "jpg", "jpeg", "jfif", "webp", "bmp", "tif", "tiff", "gif", "ico", "heic", "heif", "avif", "tga", "ppm")

FORMATS = {  # extension: (nom Pillow, libellé)
    "png": ("PNG", "PNG"),
    "jpg": ("JPEG", "JPEG"),
    "webp": ("WEBP", "WebP"),
    "avif": ("AVIF", "AVIF"),
    "gif": ("GIF", "GIF"),
    "bmp": ("BMP", "BMP"),
    "tiff": ("TIFF", "TIFF"),
    "ico": ("ICO", "Icône Windows (ICO)"),
    "heic": ("HEIF", "HEIC"),
}


def available_formats() -> list[tuple[str, str]]:
    Image.init()
    return [(ext, lab) for ext, (pil, lab) in FORMATS.items() if pil in Image.SAVE]


def open_image(path: Path) -> Image.Image:
    try:
        im = Image.open(path)
        im.load()
    except Exception as e:  # noqa: BLE001
        raise ToolError(tr("image illisible ({e}).", e=e))
    return ImageOps.exif_transpose(im) or im


def flatten(im: Image.Image, color="white") -> Image.Image:
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, color)
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert("RGB") if im.mode not in ("RGB", "L") else im


def save_image(im: Image.Image, dest: Path, quality: int = 90, keep_meta_from: Image.Image | None = None) -> Path:
    ext = dest.suffix.lower().lstrip(".")
    ext = {"jpeg": "jpg", "jfif": "jpg", "jpe": "jpg", "tif": "tiff"}.get(ext, ext)
    pil = FORMATS.get(ext, (ext.upper(),))[0]
    kw: dict = {}
    if keep_meta_from is not None:
        exif = keep_meta_from.info.get("exif")
        if exif and pil in ("JPEG", "WEBP", "PNG", "TIFF", "AVIF", "HEIF"):
            kw["exif"] = exif
    icc = (keep_meta_from or im).info.get("icc_profile")
    if icc and pil in ("JPEG", "WEBP", "PNG", "TIFF", "AVIF", "HEIF"):
        kw["icc_profile"] = icc
    if pil == "JPEG":
        im = flatten(im)
        kw.update(quality=quality, optimize=True, progressive=True)
    elif pil in ("WEBP", "AVIF", "HEIF"):
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
        kw.update(quality=quality)
        if pil == "WEBP":
            kw["method"] = 6
    elif pil == "PNG":
        kw["optimize"] = True
    elif pil == "BMP":
        im = flatten(im) if im.mode not in ("RGB", "L", "P") else im
    elif pil == "ICO":
        im = im.convert("RGBA")
        sizes = [s for s in (16, 24, 32, 48, 64, 128, 256) if s <= max(im.size)] or [16]
        kw["sizes"] = [(s, s) for s in sizes]
    elif pil == "GIF" and im.mode not in ("P", "L"):
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
    im.save(dest, pil, **kw)
    return dest


@register
class ConvertImages(BatchTool):
    id = "img-convert"
    name = "Convertir des images"
    category = CAT
    description = "Convertit vers PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF ou ICO (HEIC accepté en entrée)."
    keywords = "heic jpg png webp format"
    extensions = IMG_EXT
    options = [
        Opt("fmt", "Format", "choice", "jpg", available_formats()),
        Opt("quality", "Qualité", "int", 90, minimum=10, maximum=100, suffix=" %",
            visible_if=("fmt", ("jpg", "webp", "avif", "heic"))),
        Opt("meta", "Conserver les métadonnées (EXIF)", "bool", True),
    ]

    def process(self, job, path, o, out):
        im = open_image(path)
        return save_image(im, out_path(out, path, "." + o["fmt"]), o["quality"], im if o["meta"] else None)


@register
class ResizeImages(BatchTool):
    id = "img-resize"
    name = "Redimensionner des images"
    category = CAT
    description = "Change la taille des images en gardant leurs proportions."
    keywords = "taille réduire agrandir dimension"
    extensions = IMG_EXT
    options = [
        Opt("mode", "Redimensionner selon", "choice", "long",
            [("long", "Plus grand côté"), ("width", "Largeur"), ("height", "Hauteur"),
             ("percent", "Pourcentage"), ("exact", "Largeur × hauteur exactes")]),
        Opt("size", "Taille", "int", 1920, minimum=1, maximum=20000, suffix=" px",
            visible_if=("mode", ("long", "width", "height"))),
        Opt("percent", "Pourcentage", "int", 50, minimum=1, maximum=1000, suffix=" %", visible_if=("mode", ("percent",))),
        Opt("w", "Largeur", "int", 1920, minimum=1, maximum=20000, suffix=" px", visible_if=("mode", ("exact",))),
        Opt("h", "Hauteur", "int", 1080, minimum=1, maximum=20000, suffix=" px", visible_if=("mode", ("exact",))),
        Opt("fit", "Ajustement", "choice", "crop",
            [("crop", "Recadrer pour remplir"), ("pad", "Ajouter des bandes"), ("stretch", "Étirer")],
            visible_if=("mode", ("exact",))),
        Opt("upscale", "Agrandir les images plus petites", "bool", False),
    ]

    def process(self, job, path, o, out):
        im = open_image(path)
        W, H = im.size
        mode = o["mode"]
        LZ = Image.Resampling.LANCZOS
        if mode == "exact":
            size = (o["w"], o["h"])
            if o["fit"] == "crop":
                new = ImageOps.fit(im, size, LZ)
            elif o["fit"] == "pad":
                new = ImageOps.pad(im.convert("RGBA") if im.mode == "P" else im, size, LZ,
                                   color=(0, 0, 0, 0) if "A" in im.getbands() or im.mode == "P" else "black")
            else:
                new = im.resize(size, LZ)
        else:
            if mode == "percent":
                f = o["percent"] / 100
            elif mode == "long":
                f = o["size"] / max(W, H)
            elif mode == "width":
                f = o["size"] / W
            else:
                f = o["size"] / H
            if f > 1 and not o["upscale"]:
                f = 1
            new = im.resize((max(1, round(W * f)), max(1, round(H * f))), LZ) if f != 1 else im
        job.log(tr("{name} : {W}×{H} → {width}×{height}", name=path.name, W=W, H=H, width=new.width, height=new.height))
        return save_image(new, out_path(out, path), 92, im)


@register
class CompressImages(BatchTool):
    id = "img-compress"
    name = "Compresser des images"
    category = CAT
    description = "Réduit le poids des photos (JPEG/WebP) en limitant éventuellement leur taille."
    keywords = "réduire poids alléger optimiser"
    extensions = IMG_EXT
    options = [
        Opt("fmt", "Format de sortie", "choice", "same",
            [("same", "Identique (PNG → optimisé sans perte)"), ("jpg", "JPEG"), ("webp", "WebP")]),
        Opt("quality", "Qualité", "int", 75, minimum=10, maximum=100, suffix=" %"),
        Opt("max", "Plus grand côté maximal", "int", 0, minimum=0, maximum=20000, suffix=" px",
            help="0 = ne pas redimensionner"),
        Opt("meta", "Conserver les métadonnées (EXIF)", "bool", False),
    ]

    def process(self, job, path, o, out):
        im = open_image(path)
        new = im
        if o["max"] and max(im.size) > o["max"]:
            new = im.copy()
            new.thumbnail((o["max"], o["max"]), Image.Resampling.LANCZOS)
        ext = path.suffix if o["fmt"] == "same" else "." + o["fmt"]
        if ext.lower() in (".heic", ".heif", ".tif", ".tiff", ".bmp", ".tga", ".ppm"):
            ext = ".jpg"
        dest = save_image(new, out_path(out, path, ext), o["quality"], im if o["meta"] else None)
        before, after = path.stat().st_size, dest.stat().st_size
        job.log(tr("{name} : {before} Ko → {after} Ko ({after2:+d} %)", name=path.name, before=before // 1024, after=after // 1024, after2=(after - before) * 100 // max(before, 1)))
        return dest


@register
class RotateImages(BatchTool):
    id = "img-rotate"
    name = "Pivoter / retourner des images"
    category = CAT
    description = "Tourne ou retourne les images (miroir)."
    keywords = "rotation miroir flip"
    extensions = IMG_EXT
    options = [Opt("op", "Opération", "choice", "r90",
                   [("r90", "90° à droite"), ("l90", "90° à gauche"), ("180", "180°"),
                    ("fh", "Miroir horizontal"), ("fv", "Miroir vertical")])]

    def process(self, job, path, o, out):
        im = open_image(path)
        T = Image.Transpose
        op = {"r90": T.ROTATE_270, "l90": T.ROTATE_90, "180": T.ROTATE_180,
              "fh": T.FLIP_LEFT_RIGHT, "fv": T.FLIP_TOP_BOTTOM}[o["op"]]
        exif = im.getexif()
        exif.pop(0x0112, None)  # l'orientation est maintenant appliquée aux pixels
        new = im.transpose(op)
        new.info["exif"] = exif.tobytes()
        return save_image(new, out_path(out, path), 95, new)


@register
class StripImageMetadata(BatchTool):
    id = "img-metadata"
    name = "Supprimer les métadonnées d'images"
    category = CAT
    description = "Efface les données EXIF (position GPS, appareil, date…) avant de partager une photo."
    keywords = "exif gps vie privée confidentialité"
    extensions = IMG_EXT

    def process(self, job, path, o, out):
        with Image.open(path) as first:
            frames_n = getattr(first, "n_frames", 1)
            fmt = first.format
        if frames_n > 1 and fmt not in ("MPO", "JPEG"):  # MPO : JPEG de téléphone + aperçu/profondeur, on garde la photo
            return self._multi(job, path, out)
        im = open_image(path)
        exif = im.getexif()
        gps = bool(exif.get_ifd(0x8825)) if exif else False
        clean = Image.frombytes(im.mode, im.size, im.tobytes())
        if im.mode == "P" and im.getpalette():
            clean.putpalette(im.getpalette())
            if "transparency" in im.info:
                clean.info["transparency"] = im.info["transparency"]
        if exif:
            job.log(tr("{name} : {len_exif} champ(s) EXIF retiré(s)", name=path.name, len_exif=len(exif)) + (tr(" dont la position GPS") if gps else ""))
        return save_image(clean, out_path(out, path), 95)

    @staticmethod
    def _multi(job, path, out):
        """GIF / WebP animés, TIFF de plusieurs pages : chaque image est reconstruite sans métadonnées, avec ses
        durées et sa boucle (sinon seule la première image serait gardée)."""
        from PIL import ImageSequence

        with Image.open(path) as im:
            fmt, loop = im.format, im.info.get("loop", 0)
            frames, durations = [], []
            for fr in ImageSequence.Iterator(im):
                durations.append(fr.info.get("duration", 100))
                rgba = fr.convert("RGBA")
                frames.append(Image.frombytes("RGBA", rgba.size, rgba.tobytes()))
        dest = out_path(out, path)
        if fmt == "TIFF":
            frames[0].save(dest, save_all=True, append_images=frames[1:], compression="tiff_deflate")
        else:
            kw = {"disposal": 2} if fmt == "GIF" else {"quality": 92} if fmt == "WEBP" else {}
            frames[0].save(dest, save_all=True, append_images=frames[1:], duration=durations, loop=loop, **kw)
        job.log(tr("{name} : métadonnées retirées des {len_frames} images.", name=path.name, len_frames=len(frames)))
        return dest


@register
class GrayscaleImages(BatchTool):
    id = "img-adjust"
    name = "Ajuster des images"
    category = CAT
    description = "Noir et blanc, inversion des couleurs, contraste automatique ou ajout de bordure."
    keywords = "noir blanc gris inverser contraste bordure"
    extensions = IMG_EXT
    options = [
        Opt("op", "Effet", "choice", "gray",
            [("gray", "Niveaux de gris"), ("bw", "Noir et blanc (seuil)"), ("invert", "Inverser les couleurs"),
             ("contrast", "Contraste automatique"), ("border", "Ajouter une bordure")]),
        Opt("border", "Épaisseur de la bordure", "int", 20, minimum=1, maximum=2000, suffix=" px",
            visible_if=("op", ("border",))),
        Opt("color", "Couleur de la bordure", "str", "#ffffff", visible_if=("op", ("border",))),
    ]

    def process(self, job, path, o, out):
        im = open_image(path)
        op = o["op"]
        if op == "gray":
            new = im.convert("LA" if "A" in im.getbands() else "L")
        elif op == "bw":
            new = im.convert("L").point(lambda v: 255 if v > 127 else 0, "1")
        elif op == "invert":
            if "A" in im.getbands():
                rgb, a = im.convert("RGBA").convert("RGB"), im.convert("RGBA").split()[-1]
                new = ImageOps.invert(rgb)
                new.putalpha(a)
            else:
                new = ImageOps.invert(im.convert("RGB"))
        elif op == "contrast":
            new = ImageOps.autocontrast(flatten(im), cutoff=1)
        else:
            try:
                new = ImageOps.expand(im.convert("RGBA") if im.mode == "P" else im, o["border"], o["color"])
            except ValueError:
                raise ToolError(tr("couleur invalide : {color}", color=o['color']))
        return save_image(new, out_path(out, path), 92, im)


@register
class ImageInfo(BatchTool):
    id = "img-info"
    name = "Informations sur une image"
    category = CAT
    description = "Dimensions, format, profil de couleur et données EXIF (dont la position GPS)."
    keywords = "exif métadonnées gps"
    extensions = IMG_EXT
    writes_output = False
    run_label = "Analyser"

    def process(self, job, path, o, out):
        from PIL.ExifTags import GPSTAGS, TAGS

        with Image.open(path) as im:  # fichier refermé même en cas d'erreur de lecture
            lines = [f"■ {path.name}", f"  Format : {im.format}  •  {im.width}×{im.height} px  •  mode {im.mode}",
                     f"  Poids : {path.stat().st_size / 1024:.0f} Ko"]
            if dpi := im.info.get("dpi"):
                lines.append(tr("  Résolution : {round} ppp", round=round(dpi[0])))
            if im.info.get("icc_profile"):
                lines.append(tr("  Profil ICC : oui"))
            exif = im.getexif()
            for k, v in exif.items():
                lines.append(f"  {TAGS.get(k, k)} : {v}")
            for k, v in exif.get_ifd(0x8769).items():
                lines.append(f"  {TAGS.get(k, k)} : {v}")
            gps = exif.get_ifd(0x8825)
            if gps:
                g = {GPSTAGS.get(k, k): v for k, v in gps.items()}

                def deg(vals, ref):
                    d = float(vals[0]) + float(vals[1]) / 60 + float(vals[2]) / 3600
                    return -d if ref in ("S", "W") else d

                try:
                    lat = deg(g["GPSLatitude"], g.get("GPSLatitudeRef", "N"))
                    lon = deg(g["GPSLongitude"], g.get("GPSLongitudeRef", "E"))
                    lines.append(f"  📍 GPS : {lat:.6f}, {lon:.6f}  (https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f})")
                except (KeyError, ZeroDivisionError, TypeError, IndexError):
                    lines.append(f"  GPS : {g}")
        job.log("\n".join(lines))
        return None


# --------------------------------------------------------------------------- filigrane, collage, recadrage, icônes

ANCHORS = [("br", "En bas à droite"), ("bl", "En bas à gauche"), ("tr", "En haut à droite"), ("tl", "En haut à gauche"),
           ("c", "Au centre"), ("bc", "En bas au centre"), ("tile", "Répété sur toute l'image")]


def _place(anchor: str, W: int, H: int, w: int, h: int, margin: int) -> tuple[int, int]:
    x = {"l": margin, "r": W - w - margin}.get(anchor[-1], (W - w) // 2)
    y = {"t": margin, "b": H - h - margin}.get(anchor[0], (H - h) // 2)
    return x, y


FONT_CANDIDATES = [
    # Linux
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    # Windows / macOS
    "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


def _font_path() -> str | None:
    if not hasattr(_font_path, "cache"):
        found = next((f for f in FONT_CANDIDATES if Path(f).is_file()), None)
        if not found:
            try:  # police livrée avec python-barcode (accents inclus)
                import barcode

                cand = Path(barcode.__file__).parent / "fonts" / "DejaVuSansMono.ttf"
                found = str(cand) if cand.is_file() else None
            except ImportError:
                pass
        _font_path.cache = found
    return _font_path.cache


def _font(size: int):
    """Police avec accents (la police intégrée de Pillow n'a que l'ASCII)."""
    from PIL import ImageFont

    path = _font_path()
    if path:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


@register
class WatermarkImages(BatchTool):
    id = "img-watermark"
    name = "Filigrane sur des images"
    category = CAT
    description = "Ajoute un texte (© votre nom) ou votre logo sur des photos, en transparence."
    keywords = "filigrane watermark logo copyright signature protéger"
    extensions = IMG_EXT
    options = [
        Opt("kind", "Filigrane", "choice", "text", [("text", "Texte"), ("logo", "Image / logo")]),
        Opt("text", "Texte", "str", "© ", visible_if=("kind", ("text",))),
        Opt("color", "Couleur", "str", "#ffffff", visible_if=("kind", ("text",))),
        Opt("shadow", "Ombre portée (lisible sur fond clair)", "bool", True, visible_if=("kind", ("text",))),
        Opt("logo", "Logo (PNG transparent conseillé)", "file", file_filter="Images (*.png *.webp *.jpg *.jpeg *.svg)",
            visible_if=("kind", ("logo",))),
        Opt("anchor", "Position", "choice", "br", ANCHORS),
        Opt("scale", "Taille (en % de la largeur)", "int", 25, minimum=2, maximum=100, suffix=" %"),
        Opt("opacity", "Opacité", "int", 60, minimum=5, maximum=100, suffix=" %"),
    ]

    def validate(self, o):
        if o["kind"] == "text" and not o["text"].strip():
            return tr("Saisissez le texte du filigrane.")
        if o["kind"] == "logo" and not (o["logo"] and Path(o["logo"]).is_file()):
            return tr("Choisissez l'image du logo.")
        return None

    def _mark(self, o, W: int) -> Image.Image:
        from PIL import ImageColor, ImageDraw, ImageFilter

        target = max(8, int(W * o["scale"] / 100))
        if o["kind"] == "logo":
            logo = open_image(Path(o["logo"])).convert("RGBA")
            logo = logo.resize((target, max(1, round(logo.height * target / logo.width))), Image.Resampling.LANCZOS)
            return logo
        text = o["text"]
        size = 100
        font = _font(size)
        bbox = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=font)
        size = max(8, int(size * target / max(bbox[2] - bbox[0], 1)))
        font = _font(size)
        bbox = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=font)
        pad = max(2, size // 8)
        w, h = bbox[2] - bbox[0] + 2 * pad, bbox[3] - bbox[1] + 2 * pad
        try:
            color = ImageColor.getrgb(o["color"])
        except ValueError:
            raise ToolError(tr("couleur invalide : {color}", color=o['color']))
        mark = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if o["shadow"]:
            sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            ImageDraw.Draw(sh).text((pad - bbox[0] + 2, pad - bbox[1] + 2), text, font=font, fill=(0, 0, 0, 160))
            mark = Image.alpha_composite(mark, sh.filter(ImageFilter.GaussianBlur(max(1, size // 25))))
        ImageDraw.Draw(mark).text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=color[:3] + (255,))
        return mark

    def process(self, job, path, o, out):
        im = open_image(path)
        base = im.convert("RGBA")
        W, H = base.size
        mark = self._mark(o, W)
        alpha = mark.split()[-1].point(lambda a: int(a * o["opacity"] / 100))
        mark.putalpha(alpha)
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        margin = max(4, W // 40)
        if o["anchor"] == "tile":
            # calque agrandi d'une marque de chaque côté : toutes les positions sont valides, puis on recadre
            mw, mh = mark.size
            big = Image.new("RGBA", (W + 2 * mw, H + 2 * mh), (0, 0, 0, 0))
            sx, sy = max(int(mw * 1.6), 1), max(int(mh * 2.5), 1)
            for row, y in enumerate(range(0, H + mh, sy)):
                for x in range((sx // 2 if row % 2 else 0), W + mw, sx):
                    big.alpha_composite(mark, (x, y))
            layer = big.crop((mw // 2, mh // 2, mw // 2 + W, mh // 2 + H))
        else:
            layer.alpha_composite(mark, _place(o["anchor"], W, H, mark.width, mark.height, margin))
        res = Image.alpha_composite(base, layer)
        if "A" not in im.getbands() and not (im.mode == "P" and "transparency" in im.info):
            res = res.convert("RGB")
        return save_image(res, out_path(out, path, tag=tr(" (filigrane)")), 92, im)


@register
class CollageImages(BatchTool):
    id = "img-collage"
    name = "Assembler des images"
    category = CAT
    description = "Combine plusieurs images en une seule : grille (mosaïque), bande horizontale ou colonne verticale."
    keywords = "collage mosaïque grille assembler combiner montage bande côte à côte"
    extensions = IMG_EXT
    combine = True
    min_files = 2
    options = [
        Opt("layout", "Disposition", "choice", "grid", [("grid", "Grille"), ("h", "Côte à côte (horizontal)"),
                                                        ("v", "Les unes sous les autres (vertical)")]),
        Opt("cols", "Colonnes", "int", 0, minimum=0, maximum=20, help="0 = automatique", visible_if=("layout", ("grid",))),
        Opt("ratio", "Format des cases", "choice", "1:1", [("1:1", "Carré"), ("4:3", "4:3"), ("3:4", "3:4 (portrait)"),
                                                          ("16:9", "16:9"), ("fit", "Image entière (sans recadrage)")],
            visible_if=("layout", ("grid",))),
        Opt("cell", "Taille d'une case / d'une image", "int", 600, minimum=50, maximum=4000, suffix=" px"),
        Opt("gap", "Espacement", "int", 10, minimum=0, maximum=200, suffix=" px"),
        Opt("bg", "Couleur de fond", "str", "#ffffff"),
        Opt("fmt", "Format", "choice", "jpg", [("jpg", "JPEG"), ("png", "PNG")]),
        Opt("name", "Nom du fichier", "str", "Collage"),
    ]

    def process_all(self, job, paths, o, out):
        import math

        from ...core import safe_name, unique_path

        imgs = []
        for i, p in enumerate(paths):
            job.check()
            job.fraction(i / len(paths) / 2)
            imgs.append(open_image(p).convert("RGBA"))
        gap, S = o["gap"], o["cell"]
        try:
            bg = Image.new("RGBA", (1, 1), o["bg"]).getpixel((0, 0))
        except ValueError:
            raise ToolError(tr("couleur invalide : {bg}", bg=o['bg']))
        LZ = Image.Resampling.LANCZOS
        if o["layout"] == "h":
            row = [im.resize((max(1, round(im.width * S / im.height)), S), LZ) for im in imgs]
            canvas = Image.new("RGBA", (sum(i.width for i in row) + gap * (len(row) + 1), S + 2 * gap), bg)
            x = gap
            for im in row:
                canvas.alpha_composite(im, (x, gap))
                x += im.width + gap
        elif o["layout"] == "v":
            col = [im.resize((S, max(1, round(im.height * S / im.width))), LZ) for im in imgs]
            canvas = Image.new("RGBA", (S + 2 * gap, sum(i.height for i in col) + gap * (len(col) + 1)), bg)
            y = gap
            for im in col:
                canvas.alpha_composite(im, (gap, y))
                y += im.height + gap
        else:
            n = len(imgs)
            cols = o["cols"] or math.ceil(math.sqrt(n))
            rows = math.ceil(n / cols)
            if o["ratio"] == "fit":
                cw, ch = S, S
            else:
                a, b = map(int, o["ratio"].split(":"))
                cw, ch = S, round(S * b / a)
            canvas = Image.new("RGBA", (cols * cw + (cols + 1) * gap, rows * ch + (rows + 1) * gap), bg)
            for k, im in enumerate(imgs):
                job.fraction(0.5 + k / n / 2)
                if o["ratio"] == "fit":
                    t = im.copy()
                    t.thumbnail((cw, ch), LZ)
                    dx, dy = (cw - t.width) // 2, (ch - t.height) // 2
                else:
                    t = ImageOps.fit(im, (cw, ch), LZ)
                    dx = dy = 0
                r, c = divmod(k, cols)
                canvas.alpha_composite(t, (gap + c * (cw + gap) + dx, gap + r * (ch + gap) + dy))
        dest = unique_path(out / f"{safe_name(o['name'] or 'Collage')}.{o['fmt']}")
        job.log(tr("Collage de {len_imgs} images : {width}×{height} px", len_imgs=len(imgs), width=canvas.width, height=canvas.height))
        return save_image(canvas if o["fmt"] == "png" else canvas.convert("RGB"), dest, 92)


@register
class CropRatio(BatchTool):
    id = "img-crop"
    name = "Recadrer des images"
    category = CAT
    description = "Recadre au format voulu (carré, 4:5 Instagram, 16:9…) ou retire des marges, en gardant le sujet centré."
    keywords = "recadrer crop format carré instagram 16:9 rogner bordures"
    extensions = IMG_EXT
    options = [
        Opt("mode", "Recadrer", "choice", "ratio", [("ratio", "Au format"), ("trim", "Retirer les bords unis (rogner)")]),
        Opt("ratio", "Format", "choice", "1:1", [("1:1", "Carré 1:1"), ("4:5", "Portrait 4:5 (Instagram)"),
                                                 ("9:16", "Vertical 9:16 (stories)"), ("16:9", "Paysage 16:9"),
                                                 ("4:3", "4:3"), ("3:2", "3:2 (photo)"), ("2:3", "2:3"), ("custom", "Personnalisé")],
            visible_if=("mode", ("ratio",))),
        Opt("custom", "Format personnalisé", "str", "21:9", placeholder="L:H", visible_if=("ratio", ("custom",))),
        Opt("anchor", "Garder", "choice", "c", [("c", "Le centre"), ("t", "Le haut"), ("b", "Le bas"),
                                                ("l", "La gauche"), ("r", "La droite")], visible_if=("mode", ("ratio",))),
        Opt("tol", "Tolérance", "int", 12, minimum=0, maximum=128, visible_if=("mode", ("trim",))),
    ]

    def process(self, job, path, o, out):
        from PIL import ImageChops

        im = open_image(path)
        if o["mode"] == "trim":
            rgba = im.convert("RGBA")
            if rgba.getpixel((0, 0))[3] < 255:  # fond transparent : on rogne selon la transparence
                box = rgba.split()[-1].point(lambda v: 255 if v > o["tol"] else 0).getbbox()
            else:
                rgb = im.convert("RGB")
                bgc = rgb.getpixel((0, 0))
                diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, bgc)).convert("L")
                box = diff.point(lambda v: 255 if v > o["tol"] else 0).getbbox()
            if not box:
                raise ToolError(tr("image unie : rien à rogner."))
            res = im.crop(box)
        else:
            spec = o["custom"] if o["ratio"] == "custom" else o["ratio"]
            try:
                a, b = (float(x) for x in spec.replace("/", ":").split(":"))
                if a <= 0 or b <= 0:
                    raise ValueError
            except ValueError:
                raise ToolError(tr("format invalide : « {spec} » (ex. 21:9)", spec=spec))
            W, H = im.size
            if W / H > a / b:
                w, h = round(H * a / b), H
            else:
                w, h = W, round(W * b / a)
            x = {"l": 0, "r": W - w}.get(o["anchor"], (W - w) // 2)
            y = {"t": 0, "b": H - h}.get(o["anchor"], (H - h) // 2)
            res = im.crop((x, y, x + w, y + h))
        job.log(tr("{name} : {width}×{height} → {width2}×{height2}", name=path.name, width=im.width, height=im.height, width2=res.width, height2=res.height))
        return save_image(res, out_path(out, path, tag=tr(" (recadré)")), 95, im)


@register
class IconSet(BatchTool):
    id = "img-icons"
    name = "Créer des icônes d'application"
    category = CAT
    description = "À partir d'une image, génère favicon.ico, icône Windows (.ico), macOS (.icns) et PNG de 16 à 1024 px."
    keywords = "icône favicon ico icns logo application site web"
    extensions = IMG_EXT + ("svg",)
    options = [
        Opt("fit", "Image non carrée", "choice", "pad", [("pad", "Ajouter des bords transparents"), ("crop", "Recadrer au centre")]),
        Opt("radius", "Coins arrondis", "int", 0, minimum=0, maximum=50, suffix=" %", help="0 = coins carrés"),
    ]

    def process(self, job, path, o, out):
        from PIL import ImageDraw

        from ...core import safe_name

        if path.suffix.lower() == ".svg":
            from .retouche import render_svg

            im = render_svg(path, 1024)  # proportions du dessin conservées (« ajuster » / « recadrer » s'appliquent)
        else:
            im = open_image(path).convert("RGBA")
        S = max(im.size)
        if o["fit"] == "crop":
            side = min(im.size)
            sq = ImageOps.fit(im, (side, side), Image.Resampling.LANCZOS)
        else:
            sq = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            sq.paste(im, ((S - im.width) // 2, (S - im.height) // 2))
        sq = sq.resize((1024, 1024), Image.Resampling.LANCZOS)
        if o["radius"]:
            mask = Image.new("L", (1024, 1024), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, 1023, 1023), radius=int(512 * o["radius"] / 100), fill=255)
            sq.putalpha(Image.composite(sq.split()[-1], Image.new("L", sq.size, 0), mask))
        if min(im.size) < 256:
            job.log(tr("⚠ {name} : image petite ({width}×{height}), les grandes icônes seront floues.", name=path.name, width=im.width, height=im.height))
        d = out / tr("{stem} - icônes", stem=safe_name(path.stem))
        d.mkdir(exist_ok=True)
        res = []
        for s in (16, 32, 48, 64, 128, 256, 512, 1024):
            f = d / f"icon-{s}.png"
            sq.resize((s, s), Image.Resampling.LANCZOS).save(f, optimize=True)
            res.append(f)
        sq.save(d / "app.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
        sq.save(d / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
        sq.resize((180, 180), Image.Resampling.LANCZOS).save(d / "apple-touch-icon.png")
        if "ICNS" in Image.SAVE:
            sq.save(d / "app.icns")
        job.log(tr("{name} : {len} fichiers d'icônes", name=path.name, len=len(list(d.iterdir()))))
        return d
