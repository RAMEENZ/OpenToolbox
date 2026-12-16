"""Outils images supplémentaires."""
from __future__ import annotations

import base64
import html
import io
import math

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageOps

from ...core import BatchTool, Opt, ToolError, out_path, safe_name, unique_path
from .. import register
from .essentiels import IMG_EXT, _font, flatten, open_image, save_image
from ...i18n import language, tr

CAT = "Images"
LZ = Image.Resampling.LANCZOS


def color(value: str) -> tuple[int, int, int]:
    try:
        return ImageColor.getrgb(value)[:3]
    except ValueError:
        raise ToolError(tr("couleur invalide : {value}", value=value))


def keeps_alpha(im: Image.Image) -> bool:
    return "A" in im.getbands() or (im.mode == "P" and "transparency" in im.info)


@register
class AnimatedGif(BatchTool):
    id = "img-gif"
    name = "Créer un GIF animé"
    category = CAT
    description = "Assemble plusieurs images en GIF ou WebP animé (durée par image, boucle, taille)."
    keywords = "gif animé animation webp boucle images frames"
    extensions = IMG_EXT
    combine = True
    min_files = 2
    options = [
        Opt("fmt", "Format", "choice", "gif", [("gif", "GIF"), ("webp", "WebP animé (plus léger, meilleures couleurs)")]),
        Opt("delay", "Durée par image", "int", 500, minimum=20, maximum=10000, step=50, suffix=" ms"),
        Opt("width", "Largeur", "int", 600, minimum=16, maximum=4000, suffix=" px"),
        Opt("loop", "Boucle infinie", "bool", True),
        Opt("bounce", "Aller-retour (boomerang)", "bool", False),
        Opt("name", "Nom du fichier", "str", "Animation"),
    ]

    def process_all(self, job, paths, o, out):
        frames = []
        size = None
        for i, p in enumerate(paths):
            job.check()
            job.fraction(i / len(paths))
            im = open_image(p).convert("RGBA")
            if size is None:
                size = (o["width"], max(1, round(im.height * o["width"] / im.width)))
            frames.append(ImageOps.pad(im, size, LZ, color=(255, 255, 255, 0)))
        if o["bounce"] and len(frames) > 2:
            frames += frames[-2:0:-1]
        dest = unique_path(out / f"{safe_name(o['name'] or 'Animation')}.{o['fmt']}")
        kw = {"save_all": True, "append_images": frames[1:], "duration": o["delay"]}
        if o["loop"]:
            kw["loop"] = 0  # à l'infini
        elif o["fmt"] != "gif":
            kw["loop"] = 1  # WebP : une seule lecture (en GIF, l'absence de boucle suffit ; loop=1 la jouerait 2 fois)
        if o["fmt"] == "gif":
            pal = [f.convert("RGB").quantize(256, method=Image.Quantize.MEDIANCUT) for f in frames]
            pal[0].save(dest, **dict(kw, append_images=pal[1:]), optimize=True, disposal=2)
        else:
            frames[0].save(dest, **kw, quality=85)
        job.log(tr("{len_frames} images, {size}×{size2} px", len_frames=len(frames), size=size[0], size2=size[1]))
        return dest


@register
class SplitImage(BatchTool):
    id = "img-split"
    name = "Découper une image en morceaux"
    category = CAT
    description = "Coupe une image en grille (carrousel Instagram, puzzle, impression en plusieurs feuilles)."
    keywords = "découper grille morceaux carrousel instagram puzzle tuiles panorama"
    extensions = IMG_EXT
    options = [
        Opt("cols", "Colonnes", "int", 3, minimum=1, maximum=20),
        Opt("rows", "Lignes", "int", 1, minimum=1, maximum=20),
        Opt("square", "Recadrer d'abord pour des morceaux carrés", "bool", False),
    ]

    def process(self, job, path, o, out):
        im = open_image(path)
        c, r = o["cols"], o["rows"]
        if c * r < 2:
            raise ToolError(tr("choisissez au moins 2 morceaux."))
        if o["square"]:
            side = min(im.width // c, im.height // r)
            im = ImageOps.fit(im, (side * c, side * r), LZ)
        tw, th = im.width / c, im.height / r
        folder = out / f"{safe_name(path.stem)} - morceaux"
        folder.mkdir(exist_ok=True)
        ext = path.suffix.lower() if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
        k = 0
        for y in range(r):
            for x in range(c):
                k += 1
                box = (round(x * tw), round(y * th), round((x + 1) * tw), round((y + 1) * th))
                save_image(im.crop(box), folder / f"{k:02d}{ext}", 95, im)
        job.log(tr("{name} : {k} morceaux de {round_tw}×{round_th} px", name=path.name, k=k, round_tw=round(tw), round_th=round(th)))
        return folder


@register
class Beautify(BatchTool):
    id = "img-beautify"
    name = "Embellir une capture d'écran"
    category = CAT
    description = "Ajoute un fond dégradé, des marges, des coins arrondis et une ombre : idéal pour présentations et réseaux."
    keywords = "capture écran embellir fond dégradé ombre coins arrondis mockup présentation"
    extensions = IMG_EXT
    options = [
        Opt("bg", "Fond", "choice", "indigo", [("indigo", "Dégradé indigo"), ("sunset", "Dégradé coucher de soleil"),
                                               ("ocean", "Dégradé océan"), ("mint", "Dégradé menthe"),
                                               ("gray", "Gris clair"), ("dark", "Sombre"), ("none", "Transparent")]),
        Opt("pad", "Marges", "int", 8, minimum=0, maximum=40, suffix=" %"),
        Opt("radius", "Coins arrondis", "int", 16, minimum=0, maximum=200, suffix=" px"),
        Opt("shadow", "Ombre portée", "bool", True),
        Opt("window", "Barre de fenêtre (3 boutons)", "bool", False),
        Opt("ratio", "Format final", "choice", "auto", [("auto", "Selon l'image"), ("16:9", "16:9"), ("1:1", "Carré"),
                                                        ("4:5", "4:5")]),
    ]
    GRADIENTS = {"indigo": ("#6366f1", "#a855f7"), "sunset": ("#f97316", "#ec4899"), "ocean": ("#0ea5e9", "#2563eb"),
                 "mint": ("#34d399", "#06b6d4"), "gray": ("#e5e7eb", "#d1d5db"), "dark": ("#1f2937", "#111827")}

    def process(self, job, path, o, out):
        im = open_image(path).convert("RGBA")
        if o["window"]:
            bar = max(24, im.width // 40)
            win = Image.new("RGBA", (im.width, im.height + bar), (236, 236, 240, 255))
            d = ImageDraw.Draw(win)
            r = bar // 4
            for k, col in enumerate(("#ff5f57", "#febc2e", "#28c840")):
                cx = bar // 2 + k * int(r * 3.2)
                d.ellipse((cx - r, bar // 2 - r, cx + r, bar // 2 + r), fill=col)
            win.paste(im, (0, bar))
            im = win
        rad = min(o["radius"], min(im.size) // 2)
        if rad:
            mask = Image.new("L", im.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), rad, fill=255)
            im.putalpha(ImageChops.multiply(im.split()[-1], mask))
        pad = int(max(im.size) * o["pad"] / 100)
        W, H = im.width + 2 * pad, im.height + 2 * pad
        if o["ratio"] != "auto":
            a, b = map(int, o["ratio"].split(":"))
            if W / H > a / b:
                H = round(W * b / a)
            else:
                W = round(H * a / b)
        if o["bg"] == "none":
            canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        else:
            c1, c2 = (color(c) for c in self.GRADIENTS[o["bg"]])
            small = Image.new("L", (64, 64))
            small.putdata([int(255 * (x + y) / 126) for y in range(64) for x in range(64)])
            diag = small.resize((W, H), Image.Resampling.BILINEAR)
            canvas = Image.composite(Image.new("RGBA", (W, H), c2 + (255,)), Image.new("RGBA", (W, H), c1 + (255,)), diag)
        x, y = (W - im.width) // 2, (H - im.height) // 2
        if o["shadow"]:
            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            alpha = im.split()[-1].point(lambda v: v * 0.45)
            sh.paste(Image.new("RGBA", im.size, (0, 0, 0, 255)), (x, y + max(4, pad // 8)), alpha)
            canvas = Image.alpha_composite(canvas, sh.filter(ImageFilter.GaussianBlur(max(6, pad // 4))))
        canvas.alpha_composite(im, (x, y))
        return save_image(canvas, out_path(out, path, ".png", tr(" (embelli)")))


@register
class SvgToPng(BatchTool):
    id = "img-svg"
    name = "Convertir un SVG en image"
    category = CAT
    description = "Rend des fichiers SVG (logos, icônes vectorielles) en PNG, JPEG ou WebP à la taille voulue."
    keywords = "svg vectoriel png rasteriser logo icône"
    extensions = ("svg", "svgz")
    options = [
        Opt("width", "Largeur", "int", 1024, minimum=8, maximum=16000, suffix=" px"),
        Opt("fmt", "Format", "choice", "png", [("png", "PNG (transparent)"), ("jpg", "JPEG (fond blanc)"), ("webp", "WebP")]),
    ]

    def process(self, job, path, o, out):
        from PySide6.QtCore import QBuffer, QIODevice, QRectF
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtSvg import QSvgRenderer

        r = QSvgRenderer(str(path))
        if not r.isValid():
            raise ToolError(tr("SVG illisible."))
        vb = r.viewBoxF()
        if vb.width() <= 0 or vb.height() <= 0:
            s = r.defaultSize()
            vb = QRectF(0, 0, max(s.width(), 1), max(s.height(), 1))
        W = o["width"]
        H = max(1, round(W * vb.height() / vb.width()))
        img = QImage(W, H, QImage.Format.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r.render(p, QRectF(0, 0, W, H))
        p.end()
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        im = Image.open(io.BytesIO(bytes(buf.data())))
        im.load()
        if o["fmt"] == "jpg":
            im = flatten(im)
        return save_image(im, out_path(out, path, "." + o["fmt"]), 92)


@register
class Filters(BatchTool):
    id = "img-filters"
    name = "Filtres photo"
    category = CAT
    description = "Sépia, vintage, flou, netteté, pixelisation, vignettage, dessin, posterisation, tons chauds ou froids…"
    keywords = "filtre sépia vintage flou net pixeliser vignette dessin effet rétro"
    extensions = IMG_EXT
    options = [
        Opt("f", "Filtre", "choice", "sepia", [("sepia", "Sépia"), ("vintage", "Vintage"), ("warm", "Tons chauds"),
                                               ("cool", "Tons froids"), ("blur", "Flou"), ("sharpen", "Netteté"),
                                               ("pixel", "Pixelisation"), ("vignette", "Vignettage"),
                                               ("sketch", "Dessin au crayon"), ("poster", "Posterisation"),
                                               ("emboss", "Relief"), ("duotone", "Bichromie")]),
        Opt("amount", "Intensité", "int", 50, minimum=1, maximum=100, suffix=" %"),
        Opt("c1", "Couleur sombre", "str", "#1e1b4b", visible_if=("f", ("duotone",))),
        Opt("c2", "Couleur claire", "str", "#fbbf24", visible_if=("f", ("duotone",))),
    ]

    def apply(self, im: Image.Image, o) -> Image.Image:
        a = o["amount"] / 100
        f = o["f"]
        rgb = im.convert("RGB")
        if f == "sepia":
            res = ImageOps.colorize(ImageOps.grayscale(rgb), "#2e1f0f", "#f3e3c3", mid="#a2795a")
        elif f == "vintage":
            res = ImageOps.colorize(ImageOps.grayscale(rgb), "#2b1d33", "#fff1d6", mid="#b08b6e")
            res = Image.blend(rgb, res, 0.6)
            res = ImageOps.autocontrast(res, cutoff=1).point(lambda v: int(20 + v * 0.85))
            res = self._vignette(res, 0.6)
        elif f in ("warm", "cool"):
            r, g, b = rgb.split()
            k = 1 + 0.25 * a
            if f == "warm":
                r, b = r.point(lambda v: min(255, int(v * k))), b.point(lambda v: int(v / k))
            else:
                r, b = r.point(lambda v: int(v / k)), b.point(lambda v: min(255, int(v * k)))
            return Image.merge("RGB", (r, g, b))
        elif f == "blur":
            return im.filter(ImageFilter.GaussianBlur(max(im.size) * a / 100))
        elif f == "sharpen":
            return im.filter(ImageFilter.UnsharpMask(radius=2, percent=int(100 + 200 * a), threshold=2))
        elif f == "pixel":
            n = max(2, int(max(im.size) / (8 + (1 - a) * 200)))
            small = im.resize((max(1, im.width // n), max(1, im.height // n)), Image.Resampling.BILINEAR)
            return small.resize(im.size, Image.Resampling.NEAREST)
        elif f == "vignette":
            return self._vignette(rgb, a)
        elif f == "sketch":
            g = ImageOps.grayscale(rgb)
            inv = ImageOps.invert(g).filter(ImageFilter.GaussianBlur(max(2, max(im.size) / 300 * (1 + a * 4))))
            # « color dodge » : base / (1 - calque)
            gd, idt = list(g.get_flattened_data()), list(inv.get_flattened_data())
            res = Image.new("L", g.size)
            res.putdata([255 if q >= 255 else min(255, p * 255 // (255 - q)) for p, q in zip(gd, idt)])
            return res
        elif f == "poster":
            return ImageOps.posterize(rgb, max(1, 8 - int(a * 6)))
        elif f == "emboss":
            res = rgb.filter(ImageFilter.EMBOSS)
        elif f == "duotone":
            res = ImageOps.colorize(ImageOps.grayscale(rgb), color(o["c1"]), color(o["c2"]))
            return Image.blend(rgb, res, max(0.2, a))
        else:
            raise ToolError(tr("filtre inconnu."))
        return Image.blend(rgb, res, a) if f not in ("vintage",) else res

    @staticmethod
    def _vignette(im: Image.Image, a: float) -> Image.Image:
        w, h = im.size
        small = Image.new("L", (256, 256))
        small.putdata([int(255 * max(0.0, 1 - a * (math.hypot(x - 128, y - 128) / 181) ** 2.2))
                       for y in range(256) for x in range(256)])
        mask = small.resize((w, h), Image.Resampling.BICUBIC)
        return Image.composite(im, Image.new("RGB", (w, h), "black"), mask)

    def process(self, job, path, o, out):
        im = open_image(path)
        alpha = im.convert("RGBA").split()[-1] if keeps_alpha(im) else None
        res = self.apply(im if im.mode in ("RGB", "L") else im.convert("RGB"), o)
        if alpha is not None:
            res = res.convert("RGBA")
            res.putalpha(alpha)
        elif res.mode not in ("RGB", "L"):
            res = res.convert("RGB")
        return save_image(res, out_path(out, path, tag=f" ({o['f']})"), 92, im)


@register
class RemoveBackground(BatchTool):
    id = "img-transparent"
    name = "Rendre un fond uni transparent"
    category = CAT
    description = "Supprime un fond de couleur unie (blanc, vert…) autour d'un logo, d'une signature ou d'un objet → PNG."
    keywords = "fond transparent détourer supprimer arrière-plan logo blanc png"
    extensions = IMG_EXT
    options = [
        Opt("mode", "Fond à retirer", "choice", "edges", [("edges", "Le fond qui touche les bords (garde l'intérieur)"),
                                                          ("all", "Cette couleur partout dans l'image")]),
        Opt("color", "Couleur du fond", "str", "auto", help="« auto » = couleur du coin en haut à gauche"),
        Opt("tol", "Tolérance", "int", 30, minimum=0, maximum=200),
        Opt("soft", "Adoucir les contours", "bool", True),
        Opt("trim", "Rogner au contenu", "bool", False),
    ]

    def process(self, job, path, o, out):
        im = open_image(path).convert("RGBA")
        rgb = im.convert("RGB")
        ref = rgb.getpixel((0, 0)) if o["color"].strip().lower() in ("", "auto") else color(o["color"])
        diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, ref))
        dist = diff.convert("L").point(lambda v: 255 if v * 3 > o["tol"] * 1.5 else 0)  # 255 = garder
        if o["mode"] == "edges":
            # remplissage depuis les bords : seul le fond connecté aux bords devient transparent
            flood = dist.copy()
            W, H = flood.size
            seeds = [(x, 0) for x in range(0, W, max(1, W // 50))] + [(x, H - 1) for x in range(0, W, max(1, W // 50))] + \
                    [(0, y) for y in range(0, H, max(1, H // 50))] + [(W - 1, y) for y in range(0, H, max(1, H // 50))]
            for s in seeds:
                if flood.getpixel(s) == 0:
                    ImageDraw.floodfill(flood, s, 128)
            keep = flood.point(lambda v: 0 if v == 128 else 255)
        else:
            keep = dist
        if o["soft"]:
            keep = keep.filter(ImageFilter.GaussianBlur(1.2))
        im.putalpha(ImageChops.multiply(im.split()[-1], keep))
        if o["trim"]:
            box = im.split()[-1].getbbox()
            if box:
                im = im.crop(box)
        return save_image(im, out_path(out, path, ".png", tr(" (transparent)")))


@register
class Caption(BatchTool):
    id = "img-caption"
    name = "Ajouter du texte sur une image"
    category = CAT
    description = "Écrit un texte en haut et/ou en bas (style mème), ou un bandeau de légende sous la photo."
    keywords = "texte légende mème titre bandeau écrire inscription"
    extensions = IMG_EXT
    options = [
        Opt("style", "Style", "choice", "meme", [("meme", "Texte contouré sur l'image"), ("band", "Bandeau sous l'image")]),
        Opt("top", "Texte du haut", "str", "", visible_if=("style", ("meme",))),
        Opt("bottom", "Texte du bas / légende", "str", ""),
        Opt("size", "Taille du texte", "int", 8, minimum=2, maximum=30, suffix=" % de la hauteur"),
        Opt("color", "Couleur du texte", "str", "#ffffff"),
        Opt("bandcolor", "Couleur du bandeau", "str", "#111111", visible_if=("style", ("band",))),
    ]

    def validate(self, o):
        return None if (o["top"].strip() or o["bottom"].strip()) else tr("Saisissez un texte.")

    @staticmethod
    def wrap(draw, text, font, max_w):
        lines = []
        for para in text.split("\\n"):
            cur = ""
            for word in para.split():
                t = f"{cur} {word}".strip()
                if draw.textlength(t, font=font) <= max_w or not cur:
                    cur = t
                else:
                    lines.append(cur)
                    cur = word
            lines.append(cur)
        return lines

    def process(self, job, path, o, out):
        im = open_image(path)
        base = im.convert("RGB")
        W, H = base.size
        size = max(10, int(min(W, H) * o["size"] / 100))
        font = _font(size)
        fill = color(o["color"])
        if o["style"] == "band":
            tmp = ImageDraw.Draw(base)
            lines = self.wrap(tmp, o["bottom"], font, W * 0.92)
            lh = int(size * 1.25)
            band = lh * len(lines) + size
            res = Image.new("RGB", (W, H + band), color(o["bandcolor"]))
            res.paste(base, (0, 0))
            d = ImageDraw.Draw(res)
            for k, line in enumerate(lines):
                d.text((W / 2, H + size / 2 + k * lh), line, font=font, fill=fill, anchor="ma")
        else:
            res = base.copy()
            d = ImageDraw.Draw(res)
            stroke = max(2, size // 12)
            lh = int(size * 1.15)
            for text, top in ((o["top"], True), (o["bottom"], False)):
                if not text.strip():
                    continue
                lines = self.wrap(d, text.upper(), font, W * 0.94)
                y0 = size // 3 if top else H - size // 3 - lh * len(lines)
                for k, line in enumerate(lines):
                    d.text((W / 2, y0 + k * lh), line, font=font, fill=fill, anchor="ma", stroke_width=stroke,
                           stroke_fill=(0, 0, 0))
        return save_image(res, out_path(out, path, tag=tr(" (texte)")), 92, im)


@register
class CompareImages(BatchTool):
    id = "img-compare"
    name = "Comparer deux images"
    category = CAT
    description = "Met en évidence les différences entre deux images (avant/après, versions d'une maquette) et les mesure."
    keywords = "comparer différences avant après diff pixels"
    extensions = IMG_EXT
    combine = True
    min_files = 2
    options = [Opt("mode", "Résultat", "choice", "highlight", [("highlight", "Différences surlignées en rouge"),
                                                              ("side", "Côte à côte + différences"),
                                                              ("diff", "Carte des différences")])]

    def process_all(self, job, paths, o, out):
        if len(paths) != 2:
            raise ToolError(tr("choisissez exactement deux images."))
        a = flatten(open_image(paths[0])).convert("RGB")
        b = flatten(open_image(paths[1])).convert("RGB")
        if a.size != b.size:
            job.log(tr("Tailles différentes ({width}×{height} et {width2}×{height2}) : la 2e est redimensionnée.", width=a.width, height=a.height, width2=b.width, height2=b.height))
            b = b.resize(a.size, LZ)
        diff = ImageChops.difference(a, b).convert("L")
        mask = diff.point(lambda v: 255 if v > 24 else 0)
        changed = sum(1 for v in mask.get_flattened_data() if v) / (a.width * a.height) * 100
        if o["mode"] == "diff":
            res = ImageOps.autocontrast(diff).convert("RGB")
        else:
            hl = Image.blend(b.convert("L").convert("RGB"), b, 0.35)
            red = Image.new("RGB", a.size, (255, 0, 60))
            res = Image.composite(red, hl, mask.filter(ImageFilter.MaxFilter(5)))
            box = mask.getbbox()
            if box:
                ImageDraw.Draw(res).rectangle(box, outline=(255, 0, 60), width=max(2, a.width // 400))
            if o["mode"] == "side":
                gap = 10
                full = Image.new("RGB", (a.width * 3 + gap * 2, a.height), "white")
                for k, im in enumerate((a, b, res)):
                    full.paste(im, (k * (a.width + gap), 0))
                res = full
        dest = unique_path(out / tr("Différences - {a} vs {b}.png", a=safe_name(paths[0].stem), b=safe_name(paths[1].stem)))
        res.save(dest)
        job.log(tr("{changed:.2f} % des pixels diffèrent", changed=changed) + (tr(" — images identiques") if changed == 0 else ""))
        return dest


@register
class AsciiArt(BatchTool):
    id = "img-ascii"
    name = "Image en art ASCII"
    category = CAT
    description = "Transforme une image en dessin fait de caractères (fichier texte et page HTML en couleur)."
    keywords = "ascii art texte caractères dessin terminal"
    extensions = IMG_EXT
    options = [
        Opt("cols", "Largeur (caractères)", "int", 100, minimum=20, maximum=400),
        Opt("charset", "Caractères", "choice", " .:-=+*#%@", [(" .:-=+*#%@", "Classique"), (" ░▒▓█", "Blocs"),
                                                              (" .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$",
                                                               "Détaillé")]),
        Opt("invert", "Pour fond clair (inverser)", "bool", False),
    ]

    def process(self, job, path, o, out):
        im = flatten(open_image(path)).convert("RGB")
        cols = o["cols"]
        rows = max(1, round(im.height / im.width * cols * 0.5))
        small = im.resize((cols, rows), LZ)
        gray = small.convert("L")
        cs = o["charset"][::-1] if o["invert"] else o["charset"]
        n = len(cs) - 1
        lines, hlines = [], []
        for y in range(rows):
            row, hrow = [], []
            for x in range(cols):
                ch = cs[gray.getpixel((x, y)) * n // 255]
                row.append(ch)
                r, g, b = small.getpixel((x, y))
                hrow.append(f'<span style="color:#{r:02x}{g:02x}{b:02x}">{html.escape(ch)}</span>')
            lines.append("".join(row).rstrip())
            hlines.append("".join(hrow))
        txt = out_path(out, path, ".txt", tr(" (ascii)"))
        txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
        page = out_path(out, path, ".html", tr(" (ascii)"))
        page.write_text("<!DOCTYPE html><meta charset=utf-8><body style='background:#000;margin:1em'>"
                        "<pre style='font:10px/1 monospace;letter-spacing:1px'>" + "\n".join(hlines) + "</pre>",
                        encoding="utf-8")
        return [txt, page]


@register
class ImageToBase64(BatchTool):
    id = "img-base64"
    name = "Image en Base64 (data URI)"
    category = CAT
    description = "Encode une image en data URI pour l'intégrer directement dans du HTML, du CSS ou un e-mail."
    keywords = "base64 data uri intégrer html css encoder"
    extensions = IMG_EXT + ("svg",)
    options = [Opt("fmt", "Sortie", "choice", "uri", [("uri", "data:image/…;base64,…"), ("html", "Balise <img>"),
                                                      ("css", "background-image CSS"), ("raw", "Base64 seul")])]

    MIME = {"jpg": "jpeg", "jpeg": "jpeg", "jfif": "jpeg", "png": "png", "gif": "gif", "webp": "webp", "svg": "svg+xml",
            "bmp": "bmp", "ico": "x-icon", "avif": "avif"}

    def process(self, job, path, o, out):
        data = path.read_bytes()
        if len(data) > 5_000_000:
            job.log(tr("⚠ {name} : image lourde, le texte fera {len_data} Mo.", name=path.name, len_data=len(data) * 4 // 3 // 1_000_000))
        b64 = base64.b64encode(data).decode()
        uri = f"data:image/{self.MIME.get(path.suffix[1:].lower(), 'png')};base64,{b64}"
        text = {"uri": uri, "raw": b64, "html": f'<img src="{uri}" alt="{html.escape(path.stem)}">',
                "css": f"background-image: url('{uri}');"}[o["fmt"]]
        dest = out_path(out, path, ".txt", tr(" (base64)"))
        dest.write_text(text, encoding="utf-8")
        return dest


@register
class WebGallery(BatchTool):
    id = "img-gallery"
    name = "Créer une galerie web"
    category = CAT
    description = "Fabrique une page HTML avec miniatures et visionneuse plein écran, à ouvrir ou mettre en ligne."
    keywords = "galerie html web album photos partager miniatures site"
    extensions = IMG_EXT
    combine = True
    options = [
        Opt("title", "Titre de la galerie", "str", "Mes photos"),
        Opt("max", "Taille des grandes images", "choice", 1920, [(1280, "1280 px"), (1920, "1920 px"), (2560, "2560 px"),
                                                                (0, "Originales")]),
        Opt("dark", "Fond sombre", "bool", True),
    ]

    def process_all(self, job, paths, o, out):
        folder = unique_path(out / safe_name(o["title"] or tr("Galerie")))
        (folder / "images").mkdir(parents=True)
        (folder / "miniatures").mkdir()
        items = []
        for i, p in enumerate(paths):
            job.check()
            job.fraction(i / len(paths))
            try:
                im = flatten(open_image(p)).convert("RGB")
            except ToolError as e:
                job.log(f"✖ {p.name} : {e}")
                continue
            name = f"{i + 1:04d}.jpg"
            big = im.copy()
            if o["max"]:
                big.thumbnail((o["max"], o["max"]), LZ)
            big.save(folder / "images" / name, quality=88, optimize=True)
            th = ImageOps.fit(im, (360, 360), LZ)
            th.save(folder / "miniatures" / name, quality=82)
            items.append((name, html.escape(p.stem)))
        bg, fg = ("#111", "#eee") if o["dark"] else ("#fafafa", "#222")
        thumbs = "\n".join(f'<a href="images/{n}" data-i="{k}"><img loading="lazy" src="miniatures/{n}" alt="{t}" '
                           f'title="{t}"></a>' for k, (n, t) in enumerate(items))
        page = f"""<!DOCTYPE html><html lang={language()}><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>{html.escape(o['title'])}</title><style>
body{{margin:0;background:{bg};color:{fg};font:16px system-ui,sans-serif}}h1{{font-weight:600;margin:24px}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px;padding:0 24px 24px}}
.g img{{width:100%;aspect-ratio:1;object-fit:cover;display:block;border-radius:6px;transition:.2s}}.g a:hover img{{opacity:.8}}
#v{{position:fixed;inset:0;background:rgba(0,0,0,.94);display:none;align-items:center;justify-content:center}}
#v img{{max-width:96vw;max-height:92vh}}#v span{{position:fixed;top:50%;font-size:48px;color:#fff;cursor:pointer;
user-select:none;padding:20px}}#p{{left:0}}#n{{right:0}}#c{{top:10px!important;right:10px}}
</style><h1>{html.escape(o['title'])} <small style=opacity:.5>({len(items)})</small></h1><div class=g>{thumbs}</div>
<div id=v><img><span id=p>‹</span><span id=n>›</span><span id=c>×</span></div><script>
const a=[...document.querySelectorAll('.g a')],v=document.getElementById('v'),im=v.querySelector('img');let i=0;
function s(k){{i=(k+a.length)%a.length;im.src=a[i].href;v.style.display='flex'}}
a.forEach((e,k)=>e.onclick=ev=>{{ev.preventDefault();s(k)}});p.onclick=()=>s(i-1);n.onclick=()=>s(i+1);
c.onclick=()=>v.style.display='none';v.onclick=e=>{{if(e.target===v)v.style.display='none'}};
onkeydown=e=>{{if(v.style.display!=='flex')return;if(e.key==='ArrowLeft')s(i-1);if(e.key==='ArrowRight')s(i+1);
if(e.key==='Escape')v.style.display='none'}};</script></html>"""
        dest = folder / "index.html"
        dest.write_text(page, encoding="utf-8")
        job.log(tr("Galerie de {len_items} photos : ouvrez index.html", len_items=len(items)))
        return dest
