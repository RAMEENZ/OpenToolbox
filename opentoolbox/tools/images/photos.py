"""Images (v1.5) : photo d'identité aux normes, flouter / pixeliser des zones."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)

from ...core import Tool, ToolError, error, header, info, make_output_dir, out_path, panel, reveal, unique_path
from .. import register
from .essentiels import open_image, save_image
from ...i18n import N_, tr

CAT = "Images"
IMAGE_FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.heic *.heif *.avif *.gif)"


def pil_to_qimage(im: Image.Image) -> QImage:
    im = im.convert("RGBA")
    data = im.tobytes("raw", "RGBA")
    q = QImage(data, im.width, im.height, im.width * 4, QImage.Format.Format_RGBA8888)
    return q.copy()  # détache des octets Python


class _ImagePage(QWidget):
    """Page avec une image courante (bouton Ouvrir + glisser-déposer)."""

    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.path: Path | None = None
        self.image: Image.Image | None = None
        self.setAcceptDrops(True)
        self.lay = QVBoxLayout(self)
        self.lay.addWidget(header(tool))
        row = QHBoxLayout()
        b = QPushButton(tr("📂  Ouvrir une image…"))
        b.clicked.connect(self.pick)
        self.file_label = QLabel(tr("Aucune image : ouvrez-en une ou déposez-la ici."))
        self.file_label.setObjectName("Muted")
        row.addWidget(b)
        row.addWidget(self.file_label, 1)
        self.lay.addLayout(row)

    def pick(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("Ouvrir une image"), "", IMAGE_FILTER)
        if p:
            self.open(Path(p))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.isLocalFile():
                self.open(Path(u.toLocalFile()))
                return

    def add_paths(self, paths):
        for p in paths:
            self.open(Path(p))
            return

    def open(self, path: Path):
        try:
            im = open_image(path)
        except ToolError as e:
            error(self, str(e))
            return
        self.path, self.image = path, im
        self.file_label.setText(tr("<b>{name}</b> — {width}×{height} px", name=path.name, width=im.width, height=im.height))
        self.loaded()

    def loaded(self):
        raise NotImplementedError


# --------------------------------------------------------------------------- photo d'identité

# (libellé, largeur mm, hauteur mm, haut de la tête mm depuis le haut, menton mm depuis le haut)
ID_FORMATS = {
    "fr": (N_("France / UE : carte d'identité, passeport, permis, titre de séjour (35 × 45 mm)"), 35, 45, 4, 38),
    "uk": (N_("Royaume-Uni (35 × 45 mm)"), 35, 45, 6, 38),
    "us": (N_("États-Unis, Inde : passeport, visa (2 × 2 pouces, 51 × 51 mm)"), 51, 51, 8, 38),
    "ca": (N_("Canada : passeport (50 × 70 mm)"), 50, 70, 17, 51),
    "cn": (N_("Chine : visa (33 × 48 mm)"), 33, 48, 5, 36),
}
DPI = 600


def mm_px(mm: float, dpi: int = DPI) -> int:
    return round(mm / 25.4 * dpi)


def contact_sheet(photo: Image.Image, wmm: float, hmm: float, sheet_mm: tuple[float, float], dpi: int = 300,
                  margin_mm: float = 4, gap_mm: float = 2) -> tuple[Image.Image, int]:
    """Planche : un maximum de photos, avec traits de coupe gris clair."""
    SW, SH = sheet_mm
    best = None
    for W, H in ((SW, SH), (SH, SW)):
        cols = int((W - 2 * margin_mm + gap_mm) // (wmm + gap_mm))
        rows = int((H - 2 * margin_mm + gap_mm) // (hmm + gap_mm))
        if best is None or cols * rows > best[0]:
            best = (cols * rows, W, H, cols, rows)
    n, W, H, cols, rows = best
    sheet = Image.new("RGB", (mm_px(W, dpi), mm_px(H, dpi)), "white")
    pw, ph = mm_px(wmm, dpi), mm_px(hmm, dpi)
    small = photo.resize((pw, ph), Image.Resampling.LANCZOS)
    x0 = (sheet.width - cols * pw - (cols - 1) * mm_px(gap_mm, dpi)) // 2
    y0 = (sheet.height - rows * ph - (rows - 1) * mm_px(gap_mm, dpi)) // 2
    d = ImageDraw.Draw(sheet)
    for r in range(rows):
        for c in range(cols):
            x = x0 + c * (pw + mm_px(gap_mm, dpi))
            y = y0 + r * (ph + mm_px(gap_mm, dpi))
            sheet.paste(small, (x, y))
            d.rectangle((x - 1, y - 1, x + pw, y + ph), outline=(200, 200, 200))
    return sheet, n


class IdCanvas(QWidget):
    """Cadre fixe aux proportions de la photo ; l'image se déplace (glisser) et se zoome (molette) dessous."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(420, 420)
        self.setMouseTracking(True)
        self.qimg: QImage | None = None
        self.fmt = ID_FORMATS["fr"]
        self.scale = 1.0  # pixels écran par pixel image
        self.off = QPointF(0, 0)  # position du coin haut-gauche de l'image, en coordonnées écran
        self.drag: QPointF | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def frame(self) -> QRectF:
        _, w, h, *_ = self.fmt
        avail_w, avail_h = self.width() - 40, self.height() - 40
        k = min(avail_w / w, avail_h / h)
        fw, fh = w * k, h * k
        return QRectF((self.width() - fw) / 2, (self.height() - fh) / 2, fw, fh)

    def set_image(self, q: QImage):
        self.qimg = q
        self.reset()

    def set_format(self, key: str):
        self.fmt = ID_FORMATS[key]
        self.reset()

    def reset(self):
        if not self.qimg:
            return
        f = self.frame()
        # cadrage initial : l'image remplit la largeur du cadre ; on vise un visage dans le tiers supérieur
        self.scale = max(f.width() / self.qimg.width(), f.height() / self.qimg.height())
        self.off = QPointF(f.center().x() - self.qimg.width() * self.scale / 2, f.top())
        self.update()
        self.changed.emit()

    def zoom(self, factor: float, at: QPointF | None = None):
        if not self.qimg:
            return
        at = at or self.frame().center()
        new = min(max(self.scale * factor, 0.02), 40)
        factor = new / self.scale
        self.off = at + (self.off - at) * factor
        self.scale = new
        self.update()
        self.changed.emit()

    def wheelEvent(self, e):
        self.zoom(1.1 if e.angleDelta().y() > 0 else 1 / 1.1, e.position())

    def mousePressEvent(self, e):
        self.drag = e.position()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.off += e.position() - self.drag
            self.drag = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.changed.emit()

    def resizeEvent(self, e):
        old = getattr(self, "_last_frame", None)
        super().resizeEvent(e)
        f = self.frame()
        if old and old.width() > 0 and self.qimg:  # garde le même cadrage quand la fenêtre change de taille
            k = f.width() / old.width()
            self.off = f.topLeft() + (self.off - old.topLeft()) * k
            self.scale *= k
        self._last_frame = f

    def crop_box(self) -> tuple[float, float, float, float]:
        """Zone de l'image (en pixels image) couverte par le cadre."""
        f = self.frame()
        x0 = (f.left() - self.off.x()) / self.scale
        y0 = (f.top() - self.off.y()) / self.scale
        return x0, y0, x0 + f.width() / self.scale, y0 + f.height() / self.scale

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), self.palette().window())
        f = self.frame()
        if self.qimg:
            p.drawImage(QRectF(self.off.x(), self.off.y(), self.qimg.width() * self.scale,
                               self.qimg.height() * self.scale), self.qimg)
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        inner = QPainterPath()
        inner.addRect(f)
        p.fillPath(outside.subtracted(inner), QColor(0, 0, 0, 150))
        p.setPen(QPen(QColor(255, 255, 255), 1.5))
        p.drawRect(f)
        _, w, h, top, chin = self.fmt
        k = f.height() / h
        guide = QPen(QColor(80, 200, 255), 1.4, Qt.PenStyle.DashLine)
        p.setPen(guide)
        for mm, label in ((top, tr("haut du crâne")), (chin, "menton")):
            y = f.top() + mm * k
            p.drawLine(QPointF(f.left(), y), QPointF(f.right(), y))
            p.drawText(QPointF(f.right() + 6, y + 4), label)
        p.drawLine(QPointF(f.center().x(), f.top()), QPointF(f.center().x(), f.bottom()))
        head_h = (chin - top) * k
        p.drawEllipse(QRectF(f.center().x() - head_h * 0.37, f.top() + top * k, head_h * 0.74, head_h))
        if not self.qimg:
            p.setPen(self.palette().text().color())
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Ouvrez une photo prise de face,\nsur fond clair et uni"))
        p.end()


@register
class IdPhoto(Tool):
    id = "id-photo"
    name = "Photo d'identité"
    category = CAT
    description = ("Recadre une photo aux normes (carte d'identité, passeport, visa…) avec des repères pour la tête, "
                   "puis crée une planche 10 × 15 cm à faire imprimer, ou une page A4.")
    keywords = "photo identité passeport carte visa permis ants 35x45 planche tirage 10x15 recadrer biométrique"

    def create_widget(self):
        return IdPhotoPage(self)


class IdPhotoPage(_ImagePage):
    def __init__(self, tool):
        super().__init__(tool)
        body = QHBoxLayout()
        self.canvas = IdCanvas()
        body.addWidget(self.canvas, 3)
        side, sl = panel(tr("Réglages"))
        side.setMaximumWidth(380)
        form = QFormLayout()
        self.fmt = QComboBox()
        for k, v in ID_FORMATS.items():
            self.fmt.addItem(tr(v[0]), k)
        self.fmt.currentIndexChanged.connect(lambda: self.canvas.set_format(self.fmt.currentData()))
        form.addRow(tr("Format"), self.fmt)
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(-100, 100)
        self.zoom.valueChanged.connect(self._zoom)
        self._zoom_last = 0
        form.addRow(tr("Zoom"), self.zoom)
        sl.addLayout(form)
        help_ = QLabel(tr("Faites glisser la photo et zoomez (molette) pour placer <b>le haut du crâne et le menton sur "
                       "les deux lignes</b>, le visage centré dans l'ovale. Repères indicatifs : vérifiez les règles "
                       "officielles (fond uni clair, expression neutre, sans lunettes ni couvre-chef)."))
        help_.setWordWrap(True)
        sl.addWidget(help_)
        self.sheet = QCheckBox(tr("Planche 10 × 15 cm (tirage photo)"))
        self.sheet.setChecked(True)
        self.a4 = QCheckBox(tr("Page A4 en PDF (imprimante)"))
        sl.addWidget(self.sheet)
        sl.addWidget(self.a4)
        sl.addStretch()
        row = QHBoxLayout()
        reset = QPushButton(tr("Recentrer"))
        reset.clicked.connect(lambda: (self.zoom.setValue(0), self.canvas.reset()))
        save = QPushButton(tr("💾  Créer les photos"))
        save.setProperty("primary", True)
        save.clicked.connect(self.export)
        row.addWidget(reset)
        row.addWidget(save, 1)
        sl.addLayout(row)
        body.addWidget(side, 1)
        self.lay.addLayout(body, 1)

    def _zoom(self, v):
        self.canvas.zoom(1.01 ** (v - self._zoom_last))
        self._zoom_last = v

    def loaded(self):
        self.zoom.blockSignals(True)
        self.zoom.setValue(0)
        self._zoom_last = 0
        self.zoom.blockSignals(False)
        self.canvas.set_image(pil_to_qimage(self.image))

    def render_photo(self) -> Image.Image:
        assert self.image is not None
        _, w, h, *_ = ID_FORMATS[self.fmt.currentData()]
        W, H = mm_px(w), mm_px(h)
        im = self.image.convert("RGB")
        return im.transform((W, H), Image.Transform.EXTENT, self.canvas.crop_box(), Image.Resampling.BICUBIC,
                            fillcolor="white")

    def export(self):
        if self.image is None:
            error(self, tr("Ouvrez d'abord une photo."))
            return
        x0, y0, x1, y1 = self.canvas.crop_box()
        if (x1 - x0) > self.image.width * 1.02 or (y1 - y0) > self.image.height * 1.02:
            error(self, tr("Le cadre dépasse de la photo : zoomez pour que la photo remplisse tout le cadre."))
            return
        tx, ty = (x1 - x0) * 0.01, (y1 - y0) * 0.01  # tolérance : 1 % du cadre
        if x0 < -tx or y0 < -ty or x1 > self.image.width + tx or y1 > self.image.height + ty:
            error(self, tr("La photo ne remplit pas tout le cadre (une bande blanche apparaîtrait) : déplacez-la pour "
                        "qu'elle couvre entièrement le cadre."))
            return
        key = self.fmt.currentData()
        _, w, h, *_ = ID_FORMATS[key]
        photo = self.render_photo()
        out = make_output_dir(self.tool.name)
        made = [save_image(photo, out_path(out, self.path, ".jpg", tr(" (identité {w}x{h})", w=w, h=h)), quality=95)]
        low = (x1 - x0) / (w / 25.4) < 300  # moins de 300 pixels par pouce à l'impression
        if self.sheet.isChecked():
            sheet, n = contact_sheet(photo, w, h, (152.4, 101.6), margin_mm=2, gap_mm=1)
            dest = unique_path(out / f"{self.path.stem} (planche 10x15, {n} photos).jpg")
            sheet.save(dest, "JPEG", quality=95, dpi=(300, 300))
            made.append(dest)
        if self.a4.isChecked():
            sheet, n = contact_sheet(photo, w, h, (210, 297), margin_mm=10)
            dest = unique_path(out / f"{self.path.stem} (A4, {n} photos).pdf")
            sheet.save(dest, "PDF", resolution=300)
            made.append(dest)
        msg = tr("Créé :\n") + "\n".join(f"• {p.name}" for p in made) + tr("\n\nImprimez la planche au format 10 × 15 cm, " \
              "sans ajustement à la page (taille réelle).")
        if low:
            msg += tr("\n\n⚠ La photo de départ est peu définie pour ce cadrage : l'impression risque d'être floue.")
        info(self, msg)
        reveal(made[0])


# --------------------------------------------------------------------------- flouter des zones


def apply_zone(im: Image.Image, box: tuple[int, int, int, int], mode: str, strength: int) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w < 2 or h < 2:
        return
    region = im.crop(box)
    if mode == "pixel":
        k = max(2, int(max(w, h) * (0.02 + strength / 100 * 0.18)))
        region = region.resize((max(1, w // k), max(1, h // k)), Image.Resampling.BILINEAR)
        region = region.resize((w, h), Image.Resampling.NEAREST)
    elif mode == "blur":
        r = max(2, max(w, h) * (0.02 + strength / 100 * 0.2))
        # flou calculé sur une zone élargie : pas de bord net qui laisserait deviner le contenu
        pad = int(r * 2)
        big = im.crop((max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, im.width), min(y1 + pad, im.height)))
        big = big.filter(ImageFilter.GaussianBlur(r))
        region = big.crop((x0 - max(x0 - pad, 0), y0 - max(y0 - pad, 0), x0 - max(x0 - pad, 0) + w,
                           y0 - max(y0 - pad, 0) + h))
    else:
        region = Image.new(im.mode, (w, h), (0, 0, 0, 255) if im.mode == "RGBA" else 0)
    im.paste(region, (x0, y0))


class ZoneCanvas(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(420, 360)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.qimg: QImage | None = None
        self.size_px = (1, 1)
        self.zones: list[tuple[int, int, int, int]] = []
        self.start: QPointF | None = None
        self.current: QRectF | None = None

    def set_image(self, q: QImage, size: tuple[int, int]):
        self.qimg, self.size_px = q, size
        self.update()

    def target(self) -> QRectF:
        if not self.qimg:
            return QRectF()
        W, H = self.size_px
        k = min(self.width() / W, self.height() / H)
        return QRectF((self.width() - W * k) / 2, (self.height() - H * k) / 2, W * k, H * k)

    def to_image(self, r: QRectF) -> tuple[int, int, int, int]:
        t = self.target()
        k = t.width() / self.size_px[0]
        W, H = self.size_px
        x0 = int(min(max((r.left() - t.left()) / k, 0), W))
        y0 = int(min(max((r.top() - t.top()) / k, 0), H))
        x1 = int(min(max((r.right() - t.left()) / k, 0), W))
        y1 = int(min(max((r.bottom() - t.top()) / k, 0), H))
        return x0, y0, x1, y1

    def mousePressEvent(self, e):
        if not self.qimg:
            return
        if e.button() == Qt.MouseButton.RightButton:  # clic droit : retire la zone sous la souris
            t = self.target()
            k = t.width() / self.size_px[0]
            x, y = (e.position().x() - t.left()) / k, (e.position().y() - t.top()) / k
            for z in reversed(self.zones):
                if z[0] <= x <= z[2] and z[1] <= y <= z[3]:
                    self.zones.remove(z)
                    self.changed.emit()
                    break
            return
        self.start = e.position()
        self.current = QRectF(self.start, self.start)

    def mouseMoveEvent(self, e):
        if self.start is not None:
            self.current = QRectF(self.start, e.position()).normalized()
            self.update()

    def mouseReleaseEvent(self, e):
        if self.start is not None and self.current is not None:
            box = self.to_image(self.current)
            if box[2] - box[0] > 3 and box[3] - box[1] > 3:
                self.zones.append(box)
                self.changed.emit()
        self.start = self.current = None
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), self.palette().window())
        if not self.qimg:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Ouvrez une image, puis tracez des rectangles\n"
                       "sur les zones à masquer (clic droit pour en retirer une)"))
            return
        t = self.target()
        p.drawImage(t, self.qimg)
        k = t.width() / self.size_px[0]
        p.setPen(QPen(QColor(255, 80, 80), 1.5, Qt.PenStyle.DashLine))
        for x0, y0, x1, y1 in self.zones:
            p.drawRect(QRectF(t.left() + x0 * k, t.top() + y0 * k, (x1 - x0) * k, (y1 - y0) * k))
        if self.current is not None:
            p.setPen(QPen(QColor(80, 200, 255), 1.5))
            p.drawRect(self.current)
        p.end()


@register
class BlurZones(Tool):
    id = "img-blur"
    name = "Flouter ou masquer des zones"
    category = CAT
    description = ("Floute, pixelise ou noircit des zones d'une image : visages, plaques d'immatriculation, "
                   "adresses ou informations personnelles sur une capture d'écran.")
    keywords = "flouter flou pixeliser masquer cacher visage plaque anonymiser capture écran confidentiel censurer"

    def create_widget(self):
        return BlurPage(self)


class BlurPage(_ImagePage):
    PREVIEW_MAX = 1600

    def __init__(self, tool):
        super().__init__(tool)
        body = QHBoxLayout()
        self.canvas = ZoneCanvas()
        self.canvas.changed.connect(self.refresh)
        body.addWidget(self.canvas, 3)
        side, sl = panel(tr("Réglages"))
        side.setMaximumWidth(340)
        form = QFormLayout()
        self.mode = QComboBox()
        for v, lab in (("blur", tr("Flou")), ("pixel", tr("Pixelisation")), ("black", tr("Rectangle noir"))):
            self.mode.addItem(lab, v)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.strength = QSlider(Qt.Orientation.Horizontal)
        self.strength.setRange(0, 100)
        self.strength.setValue(50)
        self.strength.sliderReleased.connect(self.refresh)
        form.addRow(tr("Effet"), self.mode)
        form.addRow(tr("Intensité"), self.strength)
        sl.addLayout(form)
        tip = QLabel(tr("Tracez des rectangles à la souris. Clic droit sur une zone pour la retirer.\nPour un secret "
                     "(mot de passe, n° de carte), préférez le rectangle noir : un flou léger peut parfois être "
                     "inversé."))
        tip.setWordWrap(True)
        tip.setObjectName("Muted")
        sl.addWidget(tip)
        self.count = QLabel()
        sl.addWidget(self.count)
        sl.addStretch()
        undo = QPushButton(tr("↶ Annuler la dernière zone"))
        undo.clicked.connect(self.undo)
        clear = QPushButton(tr("Tout effacer"))
        clear.clicked.connect(self.clear)
        save = QPushButton(tr("💾  Enregistrer l'image"))
        save.setProperty("primary", True)
        save.clicked.connect(self.save)
        for b in (undo, clear, save):
            sl.addWidget(b)
        body.addWidget(side, 1)
        self.lay.addLayout(body, 1)
        self.preview_base: Image.Image | None = None
        self.k = 1.0

    def loaded(self):
        im = self.image
        self.k = min(1.0, self.PREVIEW_MAX / max(im.width, im.height))
        self.preview_base = im.convert("RGBA").resize((max(1, int(im.width * self.k)), max(1, int(im.height * self.k))))
        self.canvas.zones = []
        self.refresh()

    def processed(self, im: Image.Image, k: float) -> Image.Image:
        im = im.copy()
        for z in self.canvas.zones:
            apply_zone(im, tuple(int(c * k) for c in z), self.mode.currentData(), self.strength.value())
        return im

    def refresh(self, *_):
        if self.preview_base is None:
            return
        prev = self.processed(self.preview_base, self.k)
        self.canvas.set_image(pil_to_qimage(prev), self.image.size)
        n = len(self.canvas.zones)
        self.count.setText(f"{n} zone{'s' if n > 1 else ''}")

    def undo(self):
        if self.canvas.zones:
            self.canvas.zones.pop()
            self.refresh()

    def clear(self):
        self.canvas.zones = []
        self.refresh()

    def save(self):
        if self.image is None:
            error(self, tr("Ouvrez d'abord une image."))
            return
        if not self.canvas.zones:
            error(self, tr("Tracez au moins une zone à masquer."))
            return
        im = self.image
        if im.mode not in ("RGB", "RGBA", "L"):
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        res = self.processed(im, 1.0)
        ext = self.path.suffix.lower() if self.path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
        dest = out_path(make_output_dir(self.tool.name), self.path, ext, tr(" (masqué)"))
        save_image(res, dest, quality=92)  # sans métadonnées : rien ne subsiste de l'original
        info(self, tr("Image enregistrée :\n{dest}", dest=dest))
        reveal(dest)
