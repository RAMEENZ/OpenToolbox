"""Images (v1.6) : yeux rouges et horizon, kit favicon pour un site, gomme magique (IA), colorisation (IA)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QSlider, QWidget

from ...core import BatchTool, Job, Opt, Tool, ToolError, error, make_output_dir, out_path, panel, reveal, unique_path
from .. import register
from .essentiels import open_image, save_image
from .photos import _ImagePage, pil_to_qimage
from ...i18n import tr

CAT = "Images"
PHOTO_EXT = ("jpg", "jpeg", "jfif", "png", "webp", "bmp", "tif", "tiff", "heic", "heif")


# --------------------------------------------------------------------------- horizon


def tilt_angle(im: Image.Image, limit: float = 12.0) -> float | None:
    """Angle (degrés, à passer à Image.rotate) qui redresse les lignes dominantes presque horizontales ou
    verticales (horizon, bâtiments, cadres), ou None si la photo n'en a pas de nettes.

    Méthode par projection : on cherche l'angle pour lequel les points de contour s'alignent le mieux en lignes
    (les gradients locaux, eux, sont faussés par l'escalier des pixels sur les lignes peu inclinées)."""
    g = im.convert("L")
    g.thumbnail((900, 900))
    a = np.asarray(g.filter(ImageFilter.GaussianBlur(1)), dtype=np.float32)
    gx = np.zeros_like(a)
    gy = np.zeros_like(a)
    gx[1:-1, 1:-1] = (a[:-2, 2:] + 2 * a[1:-1, 2:] + a[2:, 2:]) - (a[:-2, :-2] + 2 * a[1:-1, :-2] + a[2:, :-2])
    gy[1:-1, 1:-1] = (a[2:, :-2] + 2 * a[2:, 1:-1] + a[2:, 2:]) - (a[:-2, :-2] + 2 * a[:-2, 1:-1] + a[:-2, 2:])
    mag = np.hypot(gx, gy)
    strong = mag > max(np.percentile(mag, 95), 20)
    if strong.sum() < 300:
        return None
    h, w = a.shape
    ys, xs = np.nonzero(strong)
    wgt = mag[ys, xs]
    xs = xs - w / 2
    ys = ys - h / 2
    horiz = np.abs(gy[strong]) > np.abs(gx[strong])
    angles = np.arange(-limit, limit + 0.001, 0.1)
    scores = np.zeros(len(angles))
    off = int(math.hypot(w, h)) + 2
    for k, t in enumerate(np.radians(angles)):
        sn, cs = math.sin(t), math.cos(t)
        for sel, coord in ((horiz, -xs * sn + ys * cs), (~horiz, xs * cs + ys * sn)):
            if sel.any():
                hist = np.bincount((coord[sel] + off).astype(np.int64), weights=wgt[sel], minlength=2 * off)
                scores[k] += float((hist ** 2).sum())
    best = int(scores.argmax())
    base = float(np.median(scores))
    if scores[best] < base * 1.25:
        return None  # pas d'alignement nettement meilleur qu'au hasard
    return float(angles[best])


def largest_inner_rect(w: int, h: int, deg: float) -> tuple[int, int]:
    """Plus grand rectangle droit contenu dans une image w×h tournée de deg degrés (sans coins noirs)."""
    a = math.radians(abs(deg))
    if w <= 0 or h <= 0:
        return 0, 0
    long_, short = max(w, h), min(w, h)
    sin, cos = math.sin(a), math.cos(a)
    if short <= 2 * sin * cos * long_ or abs(sin - cos) < 1e-10:
        x = 0.5 * short
        wr, hr = (x / sin, x / cos) if w >= h else (x / cos, x / sin)
    else:
        cos2 = cos * cos - sin * sin
        wr, hr = (w * cos - h * sin) / cos2, (h * cos - w * sin) / cos2
    return int(wr), int(hr)


def straighten_horizon(im: Image.Image, angle: float) -> Image.Image:
    rot = im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)
    cw, ch = largest_inner_rect(im.width, im.height, angle)
    left, top = (im.width - cw) // 2, (im.height - ch) // 2
    return rot.crop((left, top, left + cw, top + ch))


# --------------------------------------------------------------------------- yeux rouges


def _blobs(mask: np.ndarray, max_pixels: int) -> list[np.ndarray]:
    """Composantes connexes (4-voisinage) d'un masque booléen : listes d'indices (y, x)."""
    ys, xs = np.nonzero(mask)
    if len(ys) > max_pixels:
        return []
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    for y0, x0 in zip(ys, xs):
        if seen[y0, x0]:
            continue
        stack, pts = [(y0, x0)], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        out.append(np.array(pts))
    return out


def fix_red_eyes(im: Image.Image) -> tuple[Image.Image, int]:
    """Repère les pupilles rouges (taches rouges, rondes, petites et allant par paires) et les assombrit."""
    rgb = im.convert("RGB")
    a = np.asarray(rgb, dtype=np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    gb = np.maximum(g, b)
    cand = (r > 90) & (r > 1.8 * gb + 10) & (r - gb > 60)
    n = cand.size
    blobs = []
    for pts in _blobs(cand, max_pixels=int(n * 0.03)):
        area = len(pts)
        if not (n * 2e-6 <= area <= n * 2e-3) or area < 12:
            continue
        y0, x0 = pts.min(0)
        y1, x1 = pts.max(0)
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        if not (0.5 <= bw / bh <= 2.0) or area / (bw * bh) < 0.45:
            continue
        blobs.append({"pts": pts, "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2, "d": max(bw, bh), "area": area})
    keep: set[int] = set()
    for i, p in enumerate(blobs):  # deux yeux : tailles proches, presque à la même hauteur, ni trop près ni trop loin
        for j in range(i + 1, len(blobs)):
            q = blobs[j]
            d = (p["d"] + q["d"]) / 2
            dx, dy = abs(p["cx"] - q["cx"]), abs(p["cy"] - q["cy"])
            if max(p["area"], q["area"]) / min(p["area"], q["area"]) < 2.5 and dy < 1.5 * d and 2 * d < dx < 12 * d:
                keep |= {i, j}
    if not keep:
        return im, 0
    m = np.zeros(cand.shape, dtype=np.uint8)
    for i in keep:
        pts = blobs[i]["pts"]
        m[pts[:, 0], pts[:, 1]] = 255
    alpha = np.asarray(Image.fromarray(m).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.2)),
                       dtype=np.float32) / 255
    fixed = a.copy()
    dark = (g + b) / 2 * 0.85
    fixed[..., 0] = r * (1 - alpha) + dark * alpha
    fixed[..., 1] = g * (1 - alpha) + g * 0.85 * alpha
    fixed[..., 2] = b * (1 - alpha) + b * 0.85 * alpha
    out = Image.fromarray(np.clip(fixed, 0, 255).astype(np.uint8), "RGB")
    if im.mode == "RGBA":
        out.putalpha(im.getchannel("A"))
    return out, len(keep) // 2


@register
class AutoRetouch(BatchTool):
    id = "img-retouch"
    name = "Yeux rouges et horizon penché"
    category = CAT
    description = ("Corrige automatiquement les yeux rouges du flash et redresse les photos penchées (horizon, "
                   "bâtiments), en recadrant sans coins noirs.")
    keywords = "yeux rouges flash redresser horizon penché incliné droit rotation automatique retouche photo"
    extensions = PHOTO_EXT
    options = [
        Opt("redeye", "Corriger les yeux rouges", "bool", True),
        Opt("horizon", "Redresser l'horizon", "bool", True),
        Opt("max", "Correction d'inclinaison maximale", "int", 8, minimum=1, maximum=12, suffix=" °",
            visible_if=("horizon", (True,))),
    ]

    def validate(self, o):
        return None if o["redeye"] or o["horizon"] else tr("Cochez au moins une correction.")

    def process(self, job, path, o, out):
        im = open_image(path)
        src = im
        notes = []
        if o["redeye"]:
            im, n = fix_red_eyes(im)
            if n:
                notes.append(tr("{n} paire(s) d'yeux rouges corrigée(s)", n=n))
        job.fraction(0.5)
        if o["horizon"]:
            ang = tilt_angle(im, o["max"] + 1)
            if ang is not None and 0.3 <= abs(ang) <= o["max"]:
                im = straighten_horizon(im, ang)
                notes.append(tr("redressée de {ang:+.1f}°", ang=ang))
        if not notes:
            job.log(tr("{name} : rien à corriger.", name=path.name))
            return None
        job.log(f"{path.name} : " + ", ".join(notes) + ".")
        dest = out_path(out, path, tag=tr(" (retouchée)"))
        return save_image(im, dest, quality=93, keep_meta_from=src)


# --------------------------------------------------------------------------- kit favicon


def square_icon(im: Image.Image, size: int, pad: float, bg: tuple | None) -> Image.Image:
    im = im.convert("RGBA")
    inner = max(1, round(size * (1 - 2 * pad)))
    im.thumbnail((inner, inner), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), bg + (255,) if bg else (0, 0, 0, 0))
    canvas.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    return canvas


def render_svg(path: Path, size: int) -> Image.Image:
    from PySide6.QtSvg import QSvgRenderer

    r = QSvgRenderer(str(path))
    if not r.isValid():
        raise ToolError(tr("SVG illisible."))
    vb = r.viewBoxF()
    vw, vh = vb.width(), vb.height()
    if vw <= 0 or vh <= 0:  # ni viewBox ni largeur/hauteur exploitables
        ds = r.defaultSize()
        vw, vh = (ds.width(), ds.height()) if ds.width() > 0 and ds.height() > 0 else (1, 1)
    k = size / max(vw, vh)
    w, h = max(1, round(vw * k)), max(1, round(vh * k))
    q = QImage(w, h, QImage.Format.Format_ARGB32)
    q.fill(0)
    p = QPainter(q)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    q = q.convertToFormat(QImage.Format.Format_RGBA8888)
    return Image.frombytes("RGBA", (w, h), bytes(q.constBits()), "raw", "RGBA", q.bytesPerLine())


def _hex(c: str) -> tuple[int, int, int]:
    from PySide6.QtGui import QColor as QC

    q = QC(c)
    if not q.isValid():
        raise ToolError(tr("couleur invalide : {c}", c=c))
    return q.red(), q.green(), q.blue()


@register
class FaviconKit(BatchTool):
    id = "favicon"
    name = "Kit favicon pour un site web"
    category = CAT
    description = ("Crée toutes les icônes d'un site à partir d'un logo : favicon.ico, icônes Apple et Android, "
                   "manifeste et le code HTML à coller.")
    keywords = "favicon ico site web icône onglet apple touch android manifest pwa logo webmanifest"
    extensions = ("png", "svg", "jpg", "jpeg", "webp")
    options = [
        Opt("name", "Nom du site", "str", "", placeholder="nom du fichier"),
        Opt("pad", "Marge autour du logo", "int", 8, minimum=0, maximum=30, suffix=" %"),
        Opt("bg", "Fond des icônes de téléphone", "str", "#ffffff",
            help="Apple et Android n'acceptent pas la transparence pour l'icône d'écran d'accueil."),
        Opt("theme", "Couleur du thème (barre du navigateur mobile)", "str", "#ffffff"),
    ]

    def validate(self, o):
        try:
            _hex(o["bg"])
            _hex(o["theme"])
        except ToolError as e:
            return str(e)
        return None

    def process(self, job, path, o, out):
        svg = path.suffix.lower() == ".svg"
        src = render_svg(path, 1024) if svg else open_image(path)
        if min(src.size) < 192:
            job.log(tr("⚠ {name} : image petite ({width}×{height}) ; les grandes icônes seront floues.", name=path.name, width=src.width, height=src.height))
        folder = unique_path(out / f"{path.stem} - favicon")
        folder.mkdir(parents=True)
        pad, bg = o["pad"] / 100, _hex(o["bg"])
        ico = [square_icon(src, s, pad, None) for s in (16, 32, 48)]
        ico[-1].save(folder / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=ico[:-1])
        files = {"favicon-16x16.png": (16, None), "favicon-32x32.png": (32, None),
                 "apple-touch-icon.png": (180, bg), "android-chrome-192x192.png": (192, bg),
                 "android-chrome-512x512.png": (512, bg)}
        for name, (size, back) in files.items():
            ic = square_icon(src, size, pad if back is None else max(pad, 0.1), back)
            (ic.convert("RGB") if back else ic).save(folder / name)
        if svg:
            (folder / "favicon.svg").write_bytes(path.read_bytes())
        title = o["name"].strip() or path.stem
        manifest = {"name": title, "short_name": title[:12], "icons": [
            {"src": "/android-chrome-192x192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/android-chrome-512x512.png", "sizes": "512x512", "type": "image/png"}],
            "theme_color": o["theme"], "background_color": o["bg"], "display": "standalone"}
        (folder / "site.webmanifest").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        head = ['<link rel="icon" href="/favicon.ico" sizes="48x48">']
        if svg:
            head.append('<link rel="icon" href="/favicon.svg" type="image/svg+xml">')
        head += ['<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png">',
                 '<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png">',
                 '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
                 '<link rel="manifest" href="/site.webmanifest">',
                 f'<meta name="theme-color" content="{o["theme"]}">']
        (folder / tr("à coller dans head.html")).write_text(
            tr("<!-- Copiez ces fichiers à la racine du site, puis collez ces lignes dans <head> : -->") + "\n"
            + "\n".join(head) + "\n", encoding="utf-8")
        job.log(tr("{name} : {len} fichiers dans « {name2} ».", name=path.name, len=len(list(folder.iterdir())), name2=folder.name))
        return folder


# --------------------------------------------------------------------------- colorisation (IA)

_M = np.array([[0.412453, 0.357580, 0.180423], [0.212671, 0.715160, 0.072169], [0.019334, 0.119193, 0.950227]])
_WP = np.array([0.950456, 1.0, 1.088754])


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0..1) → Lab (L 0..100, a et b ±128), mêmes conventions qu'OpenCV en flottant."""
    c = np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    xyz = c @ _M.T / _WP
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_rgb(lab: np.ndarray) -> np.ndarray:
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * _WP
    c = xyz @ np.linalg.inv(_M).T
    return np.clip(np.where(c > 0.0031308, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055, 12.92 * c), 0, 1)


def colorize(im: Image.Image, strength: float) -> Image.Image:
    """DDColor : prédit les couleurs (a, b) d'une version 256×256, appliquées à la luminance d'origine."""
    from ...ai_models import require
    from ..ai import onnx_session

    m = require("ddcolor")
    sess = onnx_session(m.file("ddcolor.onnx"))
    rgb = im.convert("RGB")
    lab = rgb_to_lab(np.asarray(rgb, dtype=np.float32) / 255)
    small = np.asarray(rgb.resize((256, 256), Image.Resampling.BICUBIC), dtype=np.float32) / 255
    gl = rgb_to_lab(small)
    gl[..., 1:] = 0
    inp = lab_to_rgb(gl).transpose(2, 0, 1)[None].astype(np.float32)
    ab = sess.run(None, {sess.get_inputs()[0].name: inp})[0][0]
    ab = np.stack([np.asarray(Image.fromarray(c.astype(np.float32)).resize(rgb.size, Image.Resampling.BICUBIC))
                   for c in ab], -1) * strength
    out = lab_to_rgb(np.concatenate([lab[..., :1], ab], -1))
    res = Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGB")
    if im.mode == "RGBA":
        res.putalpha(im.getchannel("A"))
    return res


@register
class Colorize(BatchTool):
    id = "img-colorize"
    name = "Coloriser une photo (IA)"
    category = CAT
    description = ("Redonne des couleurs aux vieilles photos en noir et blanc, sur votre ordinateur (modèle DDColor "
                   "téléchargé une fois, ≈ 210 Mo).")
    keywords = "coloriser colorisation noir et blanc vieille photo ancienne couleur ia restaurer sépia"
    extensions = PHOTO_EXT
    options = [
        Opt("strength", "Intensité des couleurs", "int", 100, minimum=40, maximum=160, suffix=" %"),
        Opt("fmt", "Format", "choice", "jpg", [("jpg", "JPEG"), ("png", "PNG")]),
    ]

    def needs_install(self, paths, o):
        return ["ddcolor"]

    def process(self, job, path, o, out):
        im = open_image(path)
        res = colorize(im, o["strength"] / 100)
        job.log(tr("{name} : colorisée.", name=path.name))
        return save_image(res, out_path(out, path, "." + o["fmt"], tr(" (colorisée)")), quality=93, keep_meta_from=im)


# --------------------------------------------------------------------------- gomme magique (IA)


def inpaint(im: Image.Image, mask: Image.Image) -> Image.Image:
    """LaMa travaille en 512×512 : on découpe une zone carrée autour de ce qu'il faut effacer (avec du contexte),
    on la reconstruit, puis on ne recolle que la partie masquée, en fondu."""
    from ...ai_models import require
    from ..ai import onnx_session

    sess = onnx_session(require("lama").file("lama.onnx"))
    rgb = im.convert("RGB")
    box = mask.getbbox()
    if box is None:
        return im
    x0, y0, x1, y1 = box
    side = int(max(x1 - x0, y1 - y0) * 2.2)
    side = min(max(side, 384), max(rgb.size))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    left = min(max(cx - side // 2, 0), max(rgb.width - side, 0))
    top = min(max(cy - side // 2, 0), max(rgb.height - side, 0))
    crop_box = (left, top, min(left + side, rgb.width), min(top + side, rgb.height))
    crop = rgb.crop(crop_box)
    mcrop = mask.crop(crop_box).filter(ImageFilter.MaxFilter(5))
    a = np.asarray(crop.resize((512, 512), Image.Resampling.BICUBIC), dtype=np.float32) / 255
    m = (np.asarray(mcrop.resize((512, 512), Image.Resampling.NEAREST), dtype=np.float32) > 127).astype(np.float32)
    out = sess.run(None, {"image": a.transpose(2, 0, 1)[None], "mask": m[None, None]})[0][0]
    if out.max() <= 2:  # selon la conversion, sortie 0..1 ou 0..255
        out = out * 255
    filled = Image.fromarray(np.clip(out.transpose(1, 2, 0), 0, 255).astype(np.uint8)).resize(crop.size,
                                                                                               Image.Resampling.BICUBIC)
    alpha = mcrop.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(3))
    crop.paste(filled, (0, 0), alpha)
    res = rgb.copy()
    res.paste(crop, crop_box[:2])
    if im.mode == "RGBA":
        res.putalpha(im.getchannel("A"))
    return res


class BrushCanvas(QWidget):
    """Image + pinceau : on peint en rouge ce qu'il faut effacer (masque à la taille de l'aperçu)."""

    stroked = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(420, 360)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.qimg: QImage | None = None
        self.mask: QImage | None = None
        self.brush = 30
        self.last: QPointF | None = None
        self.hover: QPointF | None = None

    def set_image(self, q: QImage):
        self.qimg = q
        self.mask = QImage(q.size(), QImage.Format.Format_Grayscale8)
        self.mask.fill(0)
        self.update()

    def clear_mask(self):
        if self.mask is not None:
            self.mask.fill(0)
            self.update()

    def target(self) -> QRectF:
        if not self.qimg:
            return QRectF()
        W, H = self.qimg.width(), self.qimg.height()
        k = min(self.width() / W, self.height() / H)
        return QRectF((self.width() - W * k) / 2, (self.height() - H * k) / 2, W * k, H * k)

    def _to_img(self, pos: QPointF) -> QPointF:
        t = self.target()
        k = t.width() / self.qimg.width()
        return QPointF((pos.x() - t.left()) / k, (pos.y() - t.top()) / k)

    def _paint(self, a: QPointF, b: QPointF):
        p = QPainter(self.mask)
        t = self.target()
        width = self.brush * self.qimg.width() / max(t.width(), 1)
        p.setPen(QPen(QColor(255, 255, 255), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawLine(a, b)
        p.end()
        self.update()

    def mousePressEvent(self, e):
        if self.qimg is not None and e.button() == Qt.MouseButton.LeftButton:
            self.last = self._to_img(e.position())
            self._paint(self.last, self.last)

    def mouseMoveEvent(self, e):
        self.hover = e.position()
        if self.last is not None:
            cur = self._to_img(e.position())
            self._paint(self.last, cur)
            self.last = cur
        else:
            self.update()

    def mouseReleaseEvent(self, e):
        if self.last is not None:
            self.last = None
            self.stroked.emit()

    def has_mask(self) -> bool:
        if self.mask is None:
            return False
        ptr = self.mask.constBits()
        return any(bytes(ptr))

    def mask_pil(self, size: tuple[int, int]) -> Image.Image:
        m = self.mask
        im = Image.frombytes("L", (m.width(), m.height()), bytes(m.constBits()), "raw", "L", m.bytesPerLine())
        return im.resize(size, Image.Resampling.BILINEAR).point(lambda v: 255 if v > 64 else 0)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), self.palette().window())
        if not self.qimg:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Ouvrez une photo, puis peignez sur l'objet ou la "
                                                                   "personne à faire disparaître"))
            return
        t = self.target()
        p.drawImage(t, self.qimg)
        overlay = QImage(self.mask.size(), QImage.Format.Format_ARGB32)
        overlay.fill(QColor(255, 40, 40, 140))
        overlay.setAlphaChannel(self.mask.convertToFormat(QImage.Format.Format_Grayscale8))
        p.setOpacity(0.55)
        p.drawImage(t, overlay)
        p.setOpacity(1)
        if self.hover is not None and self.rect().contains(self.hover.toPoint()):
            p.setPen(QPen(QColor(255, 255, 255), 1.2))
            p.drawEllipse(self.hover, self.brush / 2, self.brush / 2)
        p.end()


@register
class MagicEraser(Tool):
    id = "img-erase"
    name = "Gomme magique (IA)"
    category = CAT
    description = ("Fait disparaître d'une photo un objet, une personne, un fil électrique ou un texte : peignez "
                   "dessus, l'IA reconstitue le décor (hors ligne).")
    keywords = "gomme magique effacer supprimer objet personne retirer photo ia inpainting retouche nettoyer"

    def create_widget(self):
        return EraserPage(self)


class EraserPage(_ImagePage):
    PREVIEW_MAX = 1400

    def __init__(self, tool):
        super().__init__(tool)
        body = QHBoxLayout()
        self.canvas = BrushCanvas()
        body.addWidget(self.canvas, 3)
        side, sl = panel(tr("Pinceau"))
        side.setMaximumWidth(320)
        self.size = QSlider(Qt.Orientation.Horizontal)
        self.size.setRange(6, 120)
        self.size.setValue(30)
        self.size.valueChanged.connect(lambda v: setattr(self.canvas, "brush", v))
        sl.addWidget(QLabel(tr("Taille")))
        sl.addWidget(self.size)
        tip = QLabel(tr("Peignez largement sur ce qu'il faut effacer (ombre comprise), puis « Effacer ». Recommencez "
                     "autant de fois que nécessaire."))
        tip.setWordWrap(True)
        tip.setObjectName("Muted")
        sl.addWidget(tip)
        self.status = QLabel()
        self.status.setWordWrap(True)
        sl.addWidget(self.status)
        sl.addStretch()
        self.go = QPushButton(tr("✨  Effacer"))
        self.go.setProperty("primary", True)
        self.go.clicked.connect(self.erase)
        clear = QPushButton(tr("Retirer le coup de pinceau"))
        clear.clicked.connect(self.canvas.clear_mask)
        self.undo_btn = QPushButton(tr("↶ Annuler le dernier effacement"))
        self.undo_btn.clicked.connect(self.undo)
        save = QPushButton(tr("💾  Enregistrer l'image"))
        save.clicked.connect(self.save)
        for b in (self.go, clear, self.undo_btn, save):
            sl.addWidget(b)
        body.addWidget(side, 1)
        self.lay.addLayout(body, 1)
        self.history: list[Image.Image] = []
        self.job: Job | None = None

    def loaded(self):
        self.history = []
        self.show_current()

    def show_current(self):
        im = self.image
        k = min(1.0, self.PREVIEW_MAX / max(im.width, im.height))
        prev = im.convert("RGBA").resize((max(1, int(im.width * k)), max(1, int(im.height * k))))
        self.canvas.set_image(pil_to_qimage(prev))
        self.undo_btn.setEnabled(bool(self.history))

    def erase(self):
        from ...ai_models import model

        if self.image is None:
            error(self, tr("Ouvrez d'abord une photo."))
            return
        if not self.canvas.has_mask():
            error(self, tr("Peignez d'abord sur ce qu'il faut effacer."))
            return
        if self.job and self.job.isRunning():
            return
        m = model("lama")
        if not m.installed() and QMessageBox.question(
                self, self.tool.name, tr("La gomme magique a besoin du modèle « {name} » ({size}), téléchargé une seule fois puis utilisé hors ligne. Le télécharger maintenant ?", name=m.name, size=m.size)) \
                != QMessageBox.StandardButton.Yes:
            return
        mask = self.canvas.mask_pil(self.image.size)
        src = self.image

        def work(job):
            if not m.installed():
                m.installer(job)
            return inpaint(src, mask)

        self.go.setEnabled(False)
        self.status.setText(tr("Effacement en cours…"))
        if self.job is not None:
            self.job.deleteLater()  # le précédent est terminé
        self.job = Job(work, self)
        self.job.logged.connect(self.status.setText)
        self.job.succeeded.connect(self._done)
        self.job.failed.connect(self._failed)
        self.job.start()

    def _done(self, res):
        self.history.append(self.image)
        self.image = res
        self.go.setEnabled(True)
        self.status.setText(tr("✔ Effacé. Repeignez pour retoucher encore."))
        self.show_current()

    def _failed(self, msg):
        self.go.setEnabled(True)
        self.status.setText("")
        error(self, msg)

    def undo(self):
        if self.history:
            self.image = self.history.pop()
            self.show_current()

    def save(self):
        if self.image is None or not self.history:
            error(self, tr("Effacez d'abord quelque chose."))
            return
        ext = self.path.suffix.lower() if self.path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
        dest = out_path(make_output_dir(self.tool.name), self.path, ext, tr(" (retouchée)"))
        save_image(self.image, dest, quality=93)
        reveal(dest)
        self.status.setText(tr("Enregistrée : {name}", name=dest.name))

