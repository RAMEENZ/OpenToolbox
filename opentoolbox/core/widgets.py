"""Widgets partagés (Qt) : formulaire d'options, liste de fichiers, panneau d'exécution, page d'un outil."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox,
    QToolButton, QVBoxLayout, QWidget,
)

from .base import APP_NAME, IS_MAC, IS_WINDOWS, child_env, dated_output_dir, human_size, open_file, output_root, reveal
from .jobs import Job
from .model import BatchTool, Opt, Tool, run_batch
from ..i18n import N_, tr

if TYPE_CHECKING:
    from PySide6.QtWidgets import QFileIconProvider


class OptionsForm(QWidget):
    changed = Signal()

    def __init__(self, opts: Iterable[Opt], parent=None, memory_key: str | None = None):
        super().__init__(parent)
        self.opts = list(opts)
        self.memory_key = memory_key
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.getters: dict[str, Callable[[], Any]] = {}
        self.rows: dict[str, QWidget] = {}
        for o in self.opts:
            w, getter = self._build(o)
            if o.help:
                w.setToolTip(o.help)
            self.getters[o.key] = getter
            self.rows[o.key] = w
            self.form.addRow(o.label if o.kind != "bool" else "", w)
        if memory_key:  # restaure les derniers réglages utilisés (jamais les mots de passe)
            from ..theme import prefs

            saved = prefs().tool_options(memory_key)
            for o in self.opts:
                if o.kind != "password" and o.key in saved:
                    self.set_value(o.key, saved[o.key])
            prefs().options_reset.connect(self.reset_defaults)
        self._update_visibility()

    def _build(self, o: Opt):
        w: Any  # un type de widget par sorte d'option
        if o.kind == "bool":
            w = QCheckBox(o.label)
            w.setChecked(bool(o.default))
            w.toggled.connect(self._changed)
            return w, w.isChecked
        if o.kind == "int":
            w = QSpinBox()
            w.setRange(int(o.minimum), int(o.maximum))
            w.setSingleStep(int(o.step))
            w.setValue(int(o.default or 0))
            if o.suffix:
                w.setSuffix(o.suffix)
            w.valueChanged.connect(self._changed)
            return w, w.value
        if o.kind == "float":
            w = QDoubleSpinBox()
            w.setDecimals(2)
            w.setRange(o.minimum, o.maximum)
            w.setSingleStep(o.step)
            w.setValue(float(o.default or 0))
            if o.suffix:
                w.setSuffix(o.suffix)
            w.valueChanged.connect(self._changed)
            return w, w.value
        if o.kind == "choice":
            w = QComboBox()
            for c in o.choices or []:
                val, lab = c if isinstance(c, tuple) else (c, str(c))
                w.addItem(lab, val)
            if o.default is not None:
                i = w.findData(o.default)
                if i >= 0:
                    w.setCurrentIndex(i)
            w.currentIndexChanged.connect(self._changed)
            return w, w.currentData
        if o.kind in ("file", "folder"):
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            edit = QLineEdit(str(o.default or ""))
            edit.setPlaceholderText(o.placeholder)
            btn = QPushButton(tr("Choisir…"))

            def pick():
                if o.kind == "file":
                    p, _ = QFileDialog.getOpenFileName(self, o.label, "", o.file_filter)
                else:
                    p = QFileDialog.getExistingDirectory(self, o.label)
                if p:
                    edit.setText(p)

            btn.clicked.connect(pick)
            edit.textChanged.connect(self._changed)
            lay.addWidget(edit)
            lay.addWidget(btn)
            return box, lambda: edit.text().strip()
        w = QLineEdit(str(o.default or ""))
        w.setPlaceholderText(o.placeholder)
        if o.kind == "password":
            w.setEchoMode(QLineEdit.EchoMode.Password)
        w.textChanged.connect(self._changed)
        return w, w.text

    def set_value(self, key: str, value: Any) -> None:
        w = self.rows[key]
        try:
            if isinstance(w, QCheckBox):
                w.setChecked(bool(value))
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                w.setValue(value)
            elif isinstance(w, QComboBox):
                i = w.findData(value)
                if i >= 0:
                    w.setCurrentIndex(i)
            elif isinstance(w, QLineEdit):
                w.setText(str(value))
            else:
                edit = w.findChild(QLineEdit)
                if edit:
                    edit.setText(str(value))
        except (TypeError, ValueError):
            pass

    def reset_defaults(self) -> None:
        """Valeurs par défaut, sans les réenregistrer (Préférences › Effacer les réglages mémorisés)."""
        self._resetting = True
        try:
            for o in self.opts:
                v = o.default if o.default is not None else {"bool": False, "int": 0, "float": 0.0}.get(o.kind, "")
                self.set_value(o.key, v)
        finally:
            self._resetting = False
        if hasattr(self, "_save_timer"):
            self._save_timer.stop()

    def _changed(self, *_):
        self._update_visibility()
        if self.memory_key and not getattr(self, "_resetting", False):
            if not hasattr(self, "_save_timer"):
                from PySide6.QtCore import QTimer

                self._save_timer = QTimer(self, singleShot=True, interval=500)
                self._save_timer.timeout.connect(self._save)
                from PySide6.QtCore import QCoreApplication

                app = QCoreApplication.instance()
                if app is not None:  # fermeture dans la demi-seconde : réglage enregistré quand même
                    app.aboutToQuit.connect(self._flush)
            self._save_timer.start()
        self.changed.emit()

    def _flush(self):
        if self._save_timer.isActive():
            self._save()

    def _save(self):
        from ..theme import prefs

        assert self.memory_key  # le minuteur d'enregistrement ne part qu'avec une clé
        prefs().save_tool_options(self.memory_key, {o.key: v for o, v in zip(self.opts, self.values().values())
                                                    if o.kind != "password"})

    def _update_visibility(self):
        for o in self.opts:
            if o.visible_if:
                key, vals = o.visible_if
                self.form.setRowVisible(self.rows[o.key], self.getters[key]() in vals)

    def values(self) -> dict:
        return {k: g() for k, g in self.getters.items()}


# formats posés par les gestionnaires de mots de passe pour que les historiques de presse-papiers les ignorent
_WIN = 'application/x-qt-windows-mime;value="{}"'


SECRET_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore",
                  "x-kde-passwordManagerHint", "org.nspasteboard.ConcealedType", "org.nspasteboard.TransientType")


def copy_text(text: str, secret: bool = False) -> None:
    """Copie du texte ; secret=True : marqué comme mot de passe (ni historique de Windows Win+V, ni presse-papiers
    cloud, ni historique de KDE / macOS, ni celui d'OpenToolbox)."""
    from PySide6.QtCore import QMimeData

    md = QMimeData()
    md.setText(text)
    if secret:
        md.setData(_WIN.format("ExcludeClipboardContentFromMonitorProcessing"), b"\0\0\0\0")
        md.setData(_WIN.format("CanIncludeInClipboardHistory"), b"\0\0\0\0")
        md.setData(_WIN.format("CanUploadToCloudClipboard"), b"\0\0\0\0")
        md.setData("x-kde-passwordManagerHint", b"secret")
        md.setData("org.nspasteboard.ConcealedType", b"")
    QGuiApplication.clipboard().setMimeData(md)


def clipboard_is_secret(md) -> bool:
    """Le contenu du presse-papiers est-il marqué confidentiel (gestionnaire de mots de passe) ?"""
    if md is None:
        return False
    for f in md.formats():
        if any(k in f for k in SECRET_FORMATS):
            return True
        if "CanIncludeInClipboardHistory" in f and bytes(md.data(f))[:4] == b"\0\0\0\0":
            return True
    return False


def badge(tool: Tool, size: int = 44) -> QLabel:
    """Pastille colorée avec l'icône de l'outil."""
    from ..theme import CATEGORY_COLORS, tint
    from ..tools import icon_for

    lab = QLabel(icon_for(tool))
    lab.setFixedSize(size, size)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    color = CATEGORY_COLORS.get(tool.category, "#888888")
    lab.setStyleSheet(f"background: {tint(color, 0.16)}; border-radius: {size // 4}px; "
                      f"font-size: {int(size * 0.42)}px;")
    return lab


class StarButton(QPushButton):
    def __init__(self, tool: Tool):
        super().__init__()
        from ..theme import prefs

        self.tool = tool
        self.setObjectName("StarButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: prefs().toggle_favorite(tool.id))
        prefs().favorites_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        from ..theme import prefs

        fav = prefs().is_favorite(self.tool.id)
        self.setText("★" if fav else "☆")
        self.setToolTip(tr("Retirer des favoris") if fav else tr("Ajouter aux favoris"))


def header(tool: Tool) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 4, 0, 10)
    lay.setSpacing(14)
    lay.addWidget(badge(tool, 52), 0, Qt.AlignmentFlag.AlignTop)
    col = QVBoxLayout()
    col.setSpacing(2)
    title = QLabel(tool.name)
    title.setObjectName("PageTitle")
    desc = QLabel(tool.description)
    desc.setObjectName("PageDesc")
    desc.setWordWrap(True)
    col.addWidget(title)
    col.addWidget(desc)
    if tool.online:  # les autres outils fonctionnent sans Internet (tests/offline_test.py)
        chip = QLabel(f"🌐  {tr('Internet requis')} : {tr(tool.online)}")
        chip.setObjectName("OnlineChip")
        col.addSpacing(4)
        col.addWidget(chip, 0, Qt.AlignmentFlag.AlignLeft)
    lay.addLayout(col, 1)
    lay.addWidget(StarButton(tool), 0, Qt.AlignmentFlag.AlignTop)
    return w


def panel(title: str | None = None, content: QWidget | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Cadre arrondi (« carte ») avec un titre discret."""
    f = QFrame()
    f.setObjectName("Panel")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(8)
    if title:
        t = QLabel(title.upper())
        t.setObjectName("PanelTitle")
        lay.addWidget(t)
    if content is not None:
        lay.addWidget(content)
    return f, lay


def mono_font() -> QFont:
    f = QFont("monospace")
    f.setStyleHint(QFont.StyleHint.Monospace)
    return f


def info(parent, text: str) -> None:
    QMessageBox.information(parent, APP_NAME, text)


def error(parent, text: str) -> None:
    QMessageBox.warning(parent, APP_NAME, text)


def page_problem(page: QWidget, text: str = "") -> None:
    """Problème affiché dans la page, sous l'en-tête (texte vide : masqué). Pour un chargement automatique à
    l'ouverture : une boîte modale à chaque affichage de la page serait pénible (aucun Wi-Fi, droits…)."""
    lab = getattr(page, "_problem_label", None)
    if lab is None:
        if not text:
            return
        lab = QLabel()
        lab.setWordWrap(True)
        lab.setObjectName("Warn")
        lab.setStyleSheet("color: #d9822b; font-weight: 600;")
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        page.layout().insertWidget(1, lab)  # type: ignore[union-attr]
        page._problem_label = lab  # type: ignore[attr-defined]
    lab.setText(f"⚠ {text}" if text else "")
    lab.setVisible(bool(text))


def notify(title: str, message: str) -> None:
    """Notification du bureau (utilisée quand une longue tâche se termine en arrière-plan)."""
    if IS_MAC:
        try:  # texte passé en arguments, jamais inséré dans le script (pas d'injection AppleScript)
            subprocess.Popen(["/usr/bin/osascript", "-e", "on run argv", "-e",
                              "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run",
                              title, message], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    exe = None if IS_WINDOWS or IS_MAC else shutil.which("notify-send")
    if exe:
        try:
            subprocess.Popen([exe, "-a", APP_NAME, "-i", "opentoolbox", title, message],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=child_env())
            return
        except OSError:
            pass
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    if QSystemTrayIcon.isSystemTrayAvailable():
        app = QApplication.instance()
        tray = getattr(app, "_otb_tray", None)
        if tray is None:
            tray = QSystemTrayIcon(app.windowIcon(), app)  # type: ignore[union-attr]
            app._otb_tray = tray  # type: ignore[union-attr]
        tray.show()
        tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 6000)


# --------------------------------------------------------------------------- emplacement des résultats


def output_mode() -> str:
    from ..theme import prefs

    return prefs().get("output/mode", "dated")


def output_label() -> str:
    if output_mode() == "beside":
        return tr("à côté des fichiers d'origine")
    root = str(output_root())
    home = str(Path.home())
    if root.startswith(home):
        root = "~" + root[len(home):]
    return f"{root}{os.sep}<date> - {tr('<outil>')}"


# --------------------------------------------------------------------------- liste de fichiers

MAX_DIR_FILES = 5000  # un dossier déposé (C:\, le dossier personnel) n'est pas parcouru en entier
# le parcours se fait dans le fil de l'interface : borné aussi en entrées visitées et en durée, sinon déposer C:\ sur
# un outil qui n'accepte qu'un format rare parcourrait tout le disque, fenêtre figée
MAX_DIR_SCAN = 50_000
MAX_DIR_SECONDS = 3.0
THUMBS_PER_TICK = 12  # miniatures lues par passage de la boucle d'événements (la fenêtre reste réactive)

IMAGE_THUMB_EXT = {"png", "jpg", "jpeg", "jfif", "webp", "bmp", "gif", "tif", "tiff", "ico", "avif", "heic", "svg"}


class BoundedWalk:
    """Parcours récursif d'un dossier, arrêté après MAX_DIR_SCAN entrées ou MAX_DIR_SECONDS (truncated : arrêté)."""

    def __init__(self, root: Path, limit: int | None = None, seconds: float | None = None):
        self.it = root.rglob("*")
        self.left = MAX_DIR_SCAN if limit is None else limit
        self.deadline = time.monotonic() + (MAX_DIR_SECONDS if seconds is None else seconds)
        self.truncated = False

    def __iter__(self):
        return self

    def __next__(self) -> Path:
        if self.left <= 0 or time.monotonic() >= self.deadline:
            self.truncated = next(self.it, None) is not None
            raise StopIteration
        self.left -= 1
        return next(self.it)


def describe_extensions(exts: tuple[str, ...]) -> str:
    if not exts:
        return tr("Tous types de fichiers")
    shown = [e.upper() for e in exts[:6]]
    return ", ".join(shown) + ("…" if len(exts) > 6 else "")


class FileList(QWidget):
    changed = Signal()

    def __init__(self, extensions: tuple[str, ...] = (), accept_dirs: bool = False,
                 placeholder: str = N_("Déposez des fichiers ici"), parent=None):
        super().__init__(parent)
        self.extensions = tuple(e.lower().lstrip(".") for e in extensions)
        self.accept_dirs = accept_dirs
        self.placeholder = tr(placeholder)
        self._icons: QFileIconProvider | None = None
        self._thumbs: list[tuple[QListWidgetItem, Path]] = []  # miniatures restant à lire
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.list = _DropList(self)
        self.list.setObjectName("DropList")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setIconSize(QSize(40, 40))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.list.setMinimumHeight(150)
        self.list.setSpacing(1)
        lay.addWidget(self.list)
        btns = QHBoxLayout()
        btns.setSpacing(4)
        add = QPushButton(tr("＋  Ajouter des fichiers"))
        add.clicked.connect(self._add_dialog)
        btns.addWidget(add)
        if accept_dirs:
            addd = QPushButton(tr("＋  Dossier"))
            addd.clicked.connect(self._add_dir_dialog)
            btns.addWidget(addd)
        for label, fn, tip in ((tr("Retirer"), self._remove_selected, tr("Retirer la sélection (Suppr)")),
                               (tr("Tout retirer"), self.clear, tr("Vider la liste"))):
            b = QPushButton(label)
            b.setProperty("flat", True)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        self.count_label = QLabel()
        self.count_label.setObjectName("Muted")
        btns.addWidget(self.count_label)
        lay.addLayout(btns)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.list, activated=self._remove_selected,  # type: ignore[call-overload]
                  context=Qt.ShortcutContext.WidgetShortcut)
        self.list.model().rowsInserted.connect(self._emit)
        self.list.model().rowsRemoved.connect(self._emit)
        self._emit()

    def _emit(self, *_):
        if getattr(self, "_adding", False):
            return
        paths = self.paths()
        n = len(paths)
        total = 0
        for p in paths:
            try:
                total += p.stat().st_size if p.is_file() else 0
            except OSError:
                pass
        text = "" if n == 0 else tr("{n} élément{v} · {human_size_total}", n=n, v='s' if n > 1 else '', human_size_total=human_size(total))
        notice, self._notice = getattr(self, "_notice", ""), ""
        self.count_label.setText(" — ".join(x for x in (text, notice) if x))
        self.changed.emit()

    def _filter(self) -> str:
        if not self.extensions:
            return tr("Tous les fichiers (*)")
        pats = " ".join(f"*.{e} *.{e.upper()}" for e in self.extensions)
        return tr("Fichiers pris en charge ({pats});;Tous les fichiers (*)", pats=pats)

    def _add_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("Ajouter des fichiers"), "", self._filter())
        self.add_paths(files)

    def _add_dir_dialog(self):
        d = QFileDialog.getExistingDirectory(self, tr("Ajouter un dossier"))
        if d:
            self.add_paths([d])

    def accepts(self, p: Path) -> bool:
        return not self.extensions or p.suffix.lower().lstrip(".") in self.extensions

    def _icon(self, p: Path):
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QFileIconProvider

        if self._icons is None:
            self._icons = QFileIconProvider()
        return self._icons.icon(QFileInfo(str(p)))

    @staticmethod
    def _thumbnail(p: Path):
        from PySide6.QtGui import QIcon, QImageReader, QPixmap

        if not (p.is_file() and p.suffix.lower().lstrip(".") in IMAGE_THUMB_EXT and p.stat().st_size < 40 << 20):
            return None
        r = QImageReader(str(p))
        r.setAutoTransform(True)
        sz = r.size()
        if sz.isValid() and sz.width() > 0:
            sz.scale(80, 80, Qt.AspectRatioMode.KeepAspectRatio)
            r.setScaledSize(sz)
        img = r.read()
        return None if img.isNull() else QIcon(QPixmap.fromImage(img))

    def _load_thumbnails(self):
        """Miniatures des images, quelques-unes à la fois : l'icône générique s'affiche d'abord."""
        from PySide6.QtCore import QTimer

        batch, self._thumbs = self._thumbs[:THUMBS_PER_TICK], self._thumbs[THUMBS_PER_TICK:]
        for it, p in batch:
            try:
                if self.list.row(it) < 0:  # retiré de la liste entre-temps
                    continue
                icon = self._thumbnail(p)
                if icon is not None:
                    it.setIcon(icon)
            except (OSError, RuntimeError):  # fichier disparu ; élément détruit par « Tout retirer »
                pass
        if self._thumbs:
            QTimer.singleShot(0, self._load_thumbnails)

    def add_paths(self, paths: Iterable[str | Path]):
        self._adding = True
        try:
            self._add_paths(paths)
        finally:
            self._adding = False
        self._emit()

    def _add_paths(self, paths: Iterable[str | Path]):
        import itertools

        existing = set(self.paths())
        rejected = 0
        notices = []
        thumbs: list[tuple[QListWidgetItem, Path]] = []
        for raw in paths:
            p = Path(raw)
            cands: list[Path]
            if p.is_dir() and self.accept_dirs:
                cands = [p]
            elif p.is_dir():
                walk = BoundedWalk(p)
                found = (x for x in walk if x.is_file() and self.accepts(x))
                cands = sorted(itertools.islice(found, MAX_DIR_FILES + 1))
                if len(cands) > MAX_DIR_FILES:
                    cands = cands[:MAX_DIR_FILES]
                    notices.append(tr("« {name} » : seuls les {n} premiers fichiers trouvés sont ajoutés", name=p.name or str(p),
                                      n=MAX_DIR_FILES))
                elif walk.truncated:
                    notices.append(tr("« {name} » : dossier trop grand, parcours interrompu (déposez un sous-dossier)",
                                      name=p.name or str(p)))
            elif p.is_file() and self.accepts(p):
                cands = [p]
            else:
                cands = []
                rejected += p.is_file()
            for c in cands:
                if c in existing:
                    continue
                existing.add(c)
                try:
                    size = tr("dossier") if c.is_dir() else human_size(c.stat().st_size)
                except OSError:
                    size = "?"
                folder = str(c.parent)
                home = str(Path.home())
                if folder.startswith(home):
                    folder = "~" + folder[len(home):]
                if len(folder) > 48:
                    folder = "…" + folder[-47:]
                it = QListWidgetItem(f"{c.name}\n{size}  ·  {folder}")
                it.setData(Qt.ItemDataRole.UserRole, str(c))
                it.setToolTip(str(c))
                try:
                    it.setIcon(self._icon(c))
                except OSError:
                    pass
                self.list.addItem(it)
                if c.suffix.lower().lstrip(".") in IMAGE_THUMB_EXT:
                    thumbs.append((it, c))
        if rejected:
            notices.append(tr("{rejected} fichier(s) ignoré(s) : format non pris en charge", rejected=rejected))
        self._notice = " ; ".join(notices)
        if thumbs:
            pending = bool(self._thumbs)
            self._thumbs += thumbs
            if not pending:
                from PySide6.QtCore import QTimer

                QTimer.singleShot(0, self._load_thumbnails)

    def _remove_selected(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))

    def clear(self):
        self.list.clear()

    def paths(self) -> list[Path]:
        return [Path(self.list.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.list.count())]


class _DropList(QListWidget):
    def __init__(self, owner: FileList):
        super().__init__(owner)
        self.owner = owner
        self.setAcceptDrops(True)

    def _set_dragging(self, on: bool):
        from ..theme import repolish

        self.setProperty("dragging", on)
        repolish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            self._set_dragging(True)
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dragLeaveEvent(self, e):
        self._set_dragging(False)
        super().dragLeaveEvent(e)

    def dropEvent(self, e):
        self._set_dragging(False)
        if e.mimeData().hasUrls() and e.source() is not self:
            self.owner.add_paths(u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile())
            e.acceptProposedAction()
        else:
            super().dropEvent(e)

    def mousePressEvent(self, e):
        if self.count() == 0 and e.button() == Qt.MouseButton.LeftButton:
            self.owner._add_dialog()
            return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count() == 0:
            from PySide6.QtGui import QPainter

            p = QPainter(self.viewport())
            r = self.viewport().rect()
            f = p.font()
            big = QFont(f)
            big.setPointSizeF(f.pointSizeF() * 2.6)
            p.setFont(big)
            p.drawText(r.adjusted(0, -70, 0, -70), Qt.AlignmentFlag.AlignCenter, "📥")
            bold = QFont(f)
            bold.setBold(True)
            bold.setPointSizeF(f.pointSizeF() * 1.15)
            p.setFont(bold)
            p.drawText(r.adjusted(0, 0, 0, -6), Qt.AlignmentFlag.AlignCenter, self.owner.placeholder)
            p.setFont(f)
            p.setPen(self.palette().placeholderText().color())
            p.drawText(r.adjusted(0, 44, 0, 0), Qt.AlignmentFlag.AlignCenter,
                       tr("ou cliquez pour choisir  ·  {describe_extensions_extensions}", describe_extensions_extensions=describe_extensions(self.owner.extensions)))


# --------------------------------------------------------------------------- panneau d'exécution


class RunPanel(QWidget):
    """Lancer/Annuler, progression, état, résultats cliquables et journal repliable."""

    def __init__(self, run_label: str = N_("Lancer"), parent=None, show_log: bool = True):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        row = QHBoxLayout()
        self.run_btn = QPushButton(f"▶  {tr(run_label)}")
        self.run_btn.setProperty("primary", True)
        self.run_btn.setDefault(True)
        self.run_btn.setMinimumWidth(170)
        self.run_btn.setMinimumHeight(38)
        self.run_btn.setToolTip(tr("Ctrl+Entrée"))
        self.cancel_btn = QPushButton(tr("Annuler"))
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setMinimumHeight(38)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        self.log_toggle = QToolButton()
        self.log_toggle.setText(tr("Détails"))
        self.log_toggle.setCheckable(True)
        self.log_toggle.setProperty("flat", True)
        self.open_btn = QPushButton(tr("📂  Dossier de résultats"))
        self.open_btn.setEnabled(False)
        row.addWidget(self.run_btn)
        row.addWidget(self.cancel_btn)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(self.status)
        col.addWidget(self.bar)
        row.addLayout(col, 1)
        row.addWidget(self.log_toggle)
        row.addWidget(self.open_btn)
        lay.addLayout(row)
        self.results = QListWidget()
        self.results.setObjectName("Results")
        self.results.setIconSize(QSize(28, 28))
        self.results.setMaximumHeight(170)
        self.results.setToolTip(tr("Double-cliquez pour ouvrir le fichier"))
        self.results.itemDoubleClicked.connect(lambda it: open_file(it.data(Qt.ItemDataRole.UserRole)))
        self.results.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.results.customContextMenuRequested.connect(self._results_menu)
        self.results.hide()
        lay.addWidget(self.results)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(5000)
        self.logbox.setPlaceholderText(tr("Le journal des opérations s'affichera ici."))
        lay.addWidget(self.logbox, 1)
        self.log_toggle.toggled.connect(self.logbox.setVisible)
        self.log_toggle.setChecked(show_log)
        self.logbox.setVisible(show_log)
        self.job: Job | None = None
        self.out_dir: Path | None = None
        self.cancel_btn.clicked.connect(self.cancel)
        self.open_btn.clicked.connect(lambda: self.out_dir and reveal(self.out_dir / "x"))
        self.set_status(tr("Prêt."))

    def set_status(self, text: str, kind: str = "muted"):
        self.status.setText(text)
        self.status.setObjectName({"ok": "StatusOk", "err": "StatusErr"}.get(kind, "Muted"))
        from ..theme import repolish

        repolish(self.status)

    def log(self, msg: str):
        self.logbox.appendPlainText(msg)

    def _results_menu(self, pos):
        from PySide6.QtWidgets import QMenu

        it = self.results.itemAt(pos)
        if not it:
            return
        path = Path(it.data(Qt.ItemDataRole.UserRole))
        m = QMenu(self)
        m.addAction(tr("Ouvrir"), lambda: open_file(path))
        m.addAction(tr("Afficher dans le dossier"), lambda: reveal(path if path.is_dir() else path))
        m.addAction(tr("Copier le chemin"), lambda: QGuiApplication.clipboard().setText(str(path)))
        m.exec(self.results.mapToGlobal(pos))

    def show_results(self, paths: list[Path]):
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QFileIconProvider

        self.results.clear()
        prov = QFileIconProvider()
        for p in paths:
            if not p.exists():
                continue
            size = "" if p.is_dir() else f"  ·  {human_size(p.stat().st_size)}"
            it = QListWidgetItem(prov.icon(QFileInfo(str(p))), f"{p.name}{size}")
            it.setData(Qt.ItemDataRole.UserRole, str(p))
            it.setToolTip(str(p))
            self.results.addItem(it)
        self.results.setVisible(self.results.count() > 0)

    def start(self, fn: Callable[[Job], Any], out_dir: Path | None = None,
              on_done: Callable[[Any], None] | None = None):
        if self.job and self.job.isRunning():
            return
        self.out_dir = out_dir
        self.bar.setValue(0)
        self.results.clear()
        self.results.hide()
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.open_btn.setEnabled(False)
        self.set_status(tr("En cours…"))
        if self.job is not None:
            self.job.deleteLater()  # le précédent est terminé (isRunning() vérifié plus haut)
        self.job = Job(fn, self)
        self.job.logged.connect(self.log)
        self.job.progressed.connect(self._progress)
        t0 = time.monotonic()

        def finish(ok: bool, payload):
            elapsed = time.monotonic() - t0
            self.run_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            self.open_btn.setEnabled(bool(self.out_dir and self.out_dir.exists()))
            if ok:
                paths = [Path(x) for x in payload] if isinstance(payload, list) and all(
                    isinstance(x, (str, Path)) for x in payload) else []
                paths = [p for p in paths if p.exists()]
                self.show_results(paths)
                n = len(paths)
                msg = tr("✔ Terminé en {elapsed:.1f} s", elapsed=elapsed) + (tr(" — {n} résultat{v}", n=n, v='s' if n > 1 else '') if n else "")
                self.set_status(msg, "ok")
                self.log(msg)
                from ..theme import prefs

                if self.out_dir and n and prefs().get("open_when_done", False, bool):
                    reveal(self.out_dir / "x")
                if on_done:
                    on_done(payload)
            else:
                self.bar.setValue(0)
                first = str(payload).strip().splitlines()[0] if str(payload).strip() else tr("Erreur")
                self.set_status(f"✖ {first[:160]}", "err")
                self.log(f"✖ {payload}")
                if "Traceback" in str(payload) or len(str(payload).splitlines()) > 1:
                    self.log_toggle.setChecked(True)
            win = self.window()
            if elapsed > 8 and not win.isActiveWindow():
                from PySide6.QtWidgets import QApplication

                QApplication.alert(win)
                notify(APP_NAME, ("✔ " if ok else "✖ ") + (self.status.text().lstrip("✔✖ ")))

        self.job.succeeded.connect(lambda r: finish(True, r))
        self.job.failed.connect(lambda m: finish(False, m))
        self.job.start()

    def _progress(self, v: int):
        self.bar.setValue(v)
        if 0 < v < 1000:
            self.set_status(tr("En cours… {v} %", v=v // 10))

    def cancel(self):
        if self.job:
            self.job.cancel()

    def defer_close(self, dialog: QDialog) -> bool:
        """Annuler sans bloquer Qt. Détruire le dialogue détruirait aussi son QThread encore actif."""
        job = self.job
        if not job or not job.isRunning():
            return False
        if dialog.isEnabled():
            dialog.setEnabled(False)
            job.finished.connect(dialog.reject)
            job.cancel()
        return job.isRunning()  # le travail peut s'être terminé juste avant la connexion du signal


class BatchPage(QWidget):
    def __init__(self, tool: BatchTool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(header(tool))
        body = QHBoxLayout()
        body.setSpacing(12)
        self.files = FileList(tool.extensions, tool.accept_dirs, tool.drop_text)
        body.addWidget(self.files, 3)
        side, side_lay = panel(tr("Réglages"))
        side.setMinimumWidth(300)
        side.setMaximumWidth(440)
        self.form = OptionsForm(tool.options, memory_key=tool.id) if tool.options else None
        if self.form:
            side_lay.addWidget(self.form)
        else:
            none = QLabel(tr("Aucun réglage nécessaire :\najoutez vos fichiers et lancez."))
            none.setObjectName("Muted")
            side_lay.addWidget(none)
        side_lay.addStretch()
        if tool.writes_output:
            self.out_info = QLabel()
            self.out_info.setObjectName("Muted")
            self.out_info.setWordWrap(True)
            side_lay.addWidget(self.out_info)
            self._refresh_out_info()
        body.addWidget(side, 2)
        lay.addLayout(body, 3)
        self.panel = RunPanel(tool.run_label, show_log=not tool.writes_output)
        lay.addWidget(self.panel, 2 if not tool.writes_output else 0)
        self.panel.run_btn.clicked.connect(self.run)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.run)  # type: ignore[call-overload]
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.files._add_dialog)  # type: ignore[call-overload]

    def _refresh_out_info(self):
        self.out_info.setText(tr("📁 Résultats : {output_label}", output_label=output_label()))

    def showEvent(self, e):
        super().showEvent(e)
        if self.tool.writes_output:
            self._refresh_out_info()

    def run(self):
        if self.panel.job and self.panel.job.isRunning():
            return
        paths = self.files.paths()
        if len(paths) < self.tool.min_files:
            error(self, tr("Ajoutez au moins {min_files} fichier{v}.", min_files=self.tool.min_files, v='s' if self.tool.min_files > 1 else ''))
            return
        opts = self.form.values() if self.form else {}
        msg = self.tool.validate(opts)
        if msg:
            error(self, msg)
            return
        from ..components import get_component

        install = [c for c in map(get_component, self.tool.needs_install(paths, opts)) if not c.installed()]
        if install:
            names = ", ".join(f"{c.name} ({c.size})" for c in install)
            if QMessageBox.question(
                    self, APP_NAME, tr("Pour ces fichiers, « {name} » a besoin de {names}.\n\nLe télécharger et l'installer maintenant ? C'est fait une seule fois, sans droits administrateur, dans votre dossier utilisateur.", name=self.tool.name, names=names)) != QMessageBox.StandardButton.Yes:
                return
        beside = output_mode() == "beside"
        if not self.tool.writes_output:
            out = None
        elif beside:
            out = paths[0].parent
        else:
            out = dated_output_dir(self.tool.name)  # création dans run_batch, hors du fil de l'interface
        tool = self.tool

        def work(job: Job):
            return run_batch(job, tool, paths, opts, out, beside, install)

        if out:
            self.panel.log(tr("Dossier de résultats : {out}", out=out))
        self.panel.start(work, out)
