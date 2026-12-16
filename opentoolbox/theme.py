"""Thème visuel (clair / sombre), couleurs des catégories et préférences de l'application."""
from __future__ import annotations

import json
from typing import cast

from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

CATEGORY_COLORS = {
    "PDF": "#e5484d",
    "Images": "#12a594",
    "Vidéo et audio": "#8e4ec6",
    "Documents": "#0b84f3",
    "Texte et développement": "#f76b15",
    "Fichiers": "#d6a100",
    "Système": "#5b5bd6",
    "Utilitaires": "#e93d82",
}

THEMES = {
    "light": {
        "bg": "#f4f5f9", "surface": "#ffffff", "surface2": "#f0f1f6", "border": "#e1e4ec", "text": "#1c1f2b",
        "muted": "#6b7280", "accent": "#4f46e5", "accent_hover": "#4338ca", "accent_text": "#ffffff",
        "accent_soft": "#e9e8fd", "sidebar": "#eceef5", "success": "#15803d", "danger": "#dc2626",
        "selection": "#dcdaf9", "input": "#ffffff",
    },
    "dark": {
        "bg": "#15171e", "surface": "#1d2029", "surface2": "#232733", "border": "#2e3340", "text": "#e7e9f0",
        "muted": "#9aa1b2", "accent": "#7c74f5", "accent_hover": "#948df8", "accent_text": "#ffffff",
        "accent_soft": "#2b2a4d", "sidebar": "#191b23", "success": "#4ade80", "danger": "#f87171",
        "selection": "#3a3770", "input": "#171a22",
    },
}


def tint(hex_color: str, alpha: float) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def qss(t: dict) -> str:
    return f"""
* {{ outline: 0; }}
QWidget {{ color: {t['text']}; }}
QMainWindow, QDialog, QStackedWidget > QWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {t['bg']}; }}
QToolTip {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; border-radius: 6px; }}

/* --- barre latérale --- */
#Sidebar {{ background: {t['sidebar']}; border-right: 1px solid {t['border']}; }}
#Sidebar QTreeWidget {{ background: transparent; border: none; font-size: 10pt; show-decoration-selected: 0; }}
#Sidebar QTreeWidget::item {{ padding: 5px 6px; border-radius: 7px; margin: 1px 4px; }}
#Sidebar QTreeWidget::item:hover {{ background: {tint(t['accent'], 0.10)}; }}
#Sidebar QTreeWidget::item:selected {{ background: {t['accent']}; color: {t['accent_text']}; }}
#Sidebar QTreeWidget::branch {{ background: transparent; }}
#Sidebar QTreeWidget::branch:selected {{ background: transparent; }}
#Brand {{ font-size: 15pt; font-weight: 700; padding: 6px 4px 2px 4px; }}
#BrandSub {{ color: {t['muted']}; padding: 0 4px 6px 4px; }}
#NavButton {{ text-align: left; padding: 8px 10px; border: none; border-radius: 8px; background: transparent; font-weight: 600; }}
#NavButton:hover {{ background: {tint(t['accent'], 0.10)}; }}
#NavButton:checked {{ background: {t['accent_soft']}; color: {t['accent']}; }}
#UpdateButton {{ background: {t['accent']}; color: {t['accent_text']}; border: none; border-radius: 6px; padding: 7px 10px; text-align: left; font-weight: 600; }}
#UpdateButton:hover {{ background: {t['accent_hover']}; }}

/* --- champs --- */
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {t['input']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 5px 8px;
    selection-background-color: {t['selection']}; selection-color: {t['text']};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {t['accent']};
}}
#Search {{ padding: 8px 12px; border-radius: 10px; font-size: 10.5pt; }}
#HeroSearch {{ padding: 12px 16px; border-radius: 12px; font-size: 12pt; }}
QComboBox {{ padding-right: 24px; }}
QComboBox::drop-down {{ border: none; width: 24px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url({t['_down']}); width: 10px; height: 10px; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
    width: 20px; border: none; background: transparent; margin-top: 2px; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right;
    width: 20px; border: none; background: transparent; margin-bottom: 2px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover,
QDoubleSpinBox::down-button:hover {{ background: {tint(t['accent'], 0.12)}; border-radius: 4px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({t['_up']}); width: 9px; height: 9px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({t['_down']}); width: 9px; height: 9px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border']};
    selection-background-color: {t['accent_soft']}; selection-color: {t['text']}; padding: 4px; }}

/* --- boutons --- */
QPushButton, QToolButton {{
    background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px 14px;
}}
QPushButton:hover, QToolButton:hover {{ background: {t['surface2']}; border-color: {tint(t['accent'], 0.5)}; }}
QPushButton:pressed {{ background: {t['accent_soft']}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {t['muted']}; background: {t['surface2']}; border-color: {t['border']}; }}
QPushButton[primary="true"] {{ background: {t['accent']}; color: {t['accent_text']}; border: none; font-weight: 600; padding: 8px 20px; }}
QPushButton[primary="true"]:hover {{ background: {t['accent_hover']}; }}
QPushButton[primary="true"]:disabled {{ background: {tint(t['accent'], 0.35)}; color: {t['accent_text']}; }}
QPushButton[flat="true"], QToolButton[flat="true"] {{ background: transparent; border: none; padding: 4px 8px; }}
QPushButton[flat="true"]:hover, QToolButton[flat="true"]:hover {{ background: {tint(t['accent'], 0.10)}; }}
#StarButton {{ font-size: 16pt; border: none; background: transparent; padding: 2px 6px; color: #f5a524; }}
#StarButton:hover {{ background: {tint('#f5a524', 0.15)}; }}

/* --- cartes --- */
#Card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}
#Card:hover {{ border: 1px solid {t['accent']}; background: {t['surface']}; }}
#CardTitle {{ font-weight: 600; font-size: 10.5pt; background: transparent; }}
#CardDesc {{ color: {t['muted']}; font-size: 9pt; background: transparent; }}
#Section {{ font-size: 13pt; font-weight: 700; padding-top: 14px; }}
#HeroTitle {{ font-size: 24pt; font-weight: 800; }}
#HeroSub {{ color: {t['muted']}; font-size: 11pt; }}
#Chip {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 11px; padding: 3px 10px; font-size: 9pt; }}
#OnlineChip {{ background: {tint(t['accent'], 0.12)}; border: 1px solid {tint(t['accent'], 0.4)}; border-radius: 11px; padding: 3px 10px; font-size: 9pt; }}

/* --- palette de commandes (Ctrl+K) --- */
#Palette {{ background: {t['surface']}; border: 1px solid {t['accent']}; border-radius: 14px; }}
#PaletteSearch {{ padding: 10px 14px; border-radius: 10px; font-size: 12pt; }}
#PaletteList {{ background: transparent; border: none; font-size: 10.5pt; }}
#PaletteList::item {{ padding: 6px 8px; border-radius: 8px; }}
#PaletteList::item:selected {{ background: {t['accent_soft']}; color: {t['text']}; }}
#Palette #Hint {{ color: {t['muted']}; font-size: 9pt; }}

/* --- pages d'outil --- */
#PageTitle {{ font-size: 18pt; font-weight: 700; }}
#PageDesc {{ color: {t['muted']}; font-size: 10pt; }}
#Panel {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 12px; }}
#Panel QLabel {{ background: transparent; }}
#PanelTitle {{ font-weight: 700; color: {t['muted']}; font-size: 8.5pt; letter-spacing: 1px; }}
#DropList {{ background: {t['surface']}; border: 2px dashed {t['border']}; border-radius: 12px; padding: 6px; }}
#DropList[dragging="true"] {{ border: 2px dashed {t['accent']}; background: {t['accent_soft']}; }}
#DropList::item {{ padding: 4px; border-radius: 6px; }}
#DropList::item:selected {{ background: {t['accent_soft']}; color: {t['text']}; }}
#Muted {{ color: {t['muted']}; }}
#StatusOk {{ color: {t['success']}; font-weight: 600; }}
#StatusErr {{ color: {t['danger']}; font-weight: 600; }}
#Results {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px; }}
#Results::item {{ padding: 4px; }}
#Results::item:selected {{ background: {t['accent_soft']}; color: {t['text']}; }}

QProgressBar {{ background: {t['surface2']}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QTableWidget, QTreeWidget, QListWidget {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px;
    alternate-background-color: {t['surface2']}; }}
QTableWidget::item:selected, QTreeWidget::item:selected, QListWidget::item:selected {{ background: {t['accent_soft']}; color: {t['text']}; }}
QHeaderView::section {{ background: {t['surface2']}; border: none; border-bottom: 1px solid {t['border']}; padding: 6px; font-weight: 600; }}
QSplitter::handle {{ background: transparent; }}
QMenuBar {{ background: {t['bg']}; }}
QMenuBar::item:selected {{ background: {t['accent_soft']}; border-radius: 6px; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['accent_soft']}; color: {t['text']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {tint(t['muted'], 0.35)}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {tint(t['muted'], 0.6)}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {tint(t['muted'], 0.35)}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 6px; background: {t['surface2']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {t['accent']}; width: 16px; margin: -5px 0; border-radius: 8px; }}
"""


# --------------------------------------------------------------------------- préférences


class Prefs(QObject):
    """Préférences persistantes (QSettings) avec notifications de changement."""

    favorites_changed = Signal()
    recents_changed = Signal()
    theme_changed = Signal()
    options_reset = Signal()  # réglages mémorisés effacés : les formulaires ouverts reprennent leurs valeurs par défaut

    def __init__(self):
        super().__init__()
        self.s = QSettings()

    # favoris / récents
    def favorites(self) -> list[str]:
        return list(cast(list, self.s.value("favorites", [], type=list)) or [])

    def is_favorite(self, tid: str) -> bool:
        return tid in self.favorites()

    def toggle_favorite(self, tid: str) -> bool:
        fav = self.favorites()
        if tid in fav:
            fav.remove(tid)
        else:
            fav.append(tid)
        self.s.setValue("favorites", fav)
        self.favorites_changed.emit()
        return tid in fav

    def recents(self) -> list[str]:
        return list(cast(list, self.s.value("recents", [], type=list)) or [])

    def add_recent(self, tid: str) -> None:
        r = [x for x in self.recents() if x != tid]
        r.insert(0, tid)
        self.s.setValue("recents", r[:8])
        self.recents_changed.emit()

    # options mémorisées par outil
    def tool_options(self, tid: str) -> dict:
        raw = str(self.s.value(f"options/{tid}", "", type=str) or "")
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}  # réglage abîmé : valeurs par défaut

    def save_tool_options(self, tid: str, values: dict) -> None:
        self.s.setValue(f"options/{tid}", json.dumps(values))

    def reset_tool_options(self) -> None:
        self.s.beginGroup("options")
        self.s.remove("")
        self.s.endGroup()
        self.options_reset.emit()

    # réglages
    def get(self, key: str, default=None, typ=str):
        return self.s.value(key, default, type=typ)

    def set(self, key: str, value) -> None:
        self.s.setValue(key, value)
        if key == "theme":
            self.theme_changed.emit()


_PREFS: Prefs | None = None


def prefs() -> Prefs:
    global _PREFS
    if _PREFS is None:
        _PREFS = Prefs()
    return _PREFS


# --------------------------------------------------------------------------- application du thème

_current: dict = THEMES["light"]


def colors() -> dict:
    return _current


def is_dark() -> bool:
    mode = prefs().get("theme", "system")
    if mode == "dark":
        return True
    if mode == "light":
        return False
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


_THEME_DIR = None


def _arrow_images(name: str, color: str) -> tuple[str, str]:
    """Dessine les flèches (listes déroulantes, champs numériques) dans la couleur du thème."""
    import tempfile
    from pathlib import Path

    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage, QPainter, QPen

    global _THEME_DIR
    if _THEME_DIR is None:  # dossier privé (0700) propre à ce lancement, supprimé à la fermeture
        _THEME_DIR = tempfile.TemporaryDirectory(prefix="opentoolbox-theme-")
    d = Path(_THEME_DIR.name) / name
    d.mkdir(exist_ok=True)
    out = []
    for kind, pts in (("up", [(2, 8), (6, 4), (10, 8)]), ("down", [(2, 4), (6, 8), (10, 4)])):
        img = QImage(24, 24, QImage.Format.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), 3.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline([QPointF(x * 2, y * 2 + 0.5) for x, y in pts])
        p.end()
        f = d / f"{kind}.png"
        img.save(str(f))
        out.append(f.as_posix())
    return out[0], out[1]


def apply_theme(app: QApplication) -> None:
    global _current
    name = "dark" if is_dark() else "light"
    _current = dict(THEMES[name])
    t = _current
    t["_up"], t["_down"] = _arrow_images(name, t["muted"])
    app.setStyle("Fusion")
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: t["bg"], QPalette.ColorRole.WindowText: t["text"],
        QPalette.ColorRole.Base: t["input"], QPalette.ColorRole.AlternateBase: t["surface2"],
        QPalette.ColorRole.Text: t["text"], QPalette.ColorRole.Button: t["surface"],
        QPalette.ColorRole.ButtonText: t["text"], QPalette.ColorRole.Highlight: t["accent"],
        QPalette.ColorRole.HighlightedText: t["accent_text"], QPalette.ColorRole.ToolTipBase: t["surface"],
        QPalette.ColorRole.ToolTipText: t["text"], QPalette.ColorRole.PlaceholderText: t["muted"],
        QPalette.ColorRole.Link: t["accent"],
    }
    for role, c in roles.items():
        pal.setColor(role, QColor(c))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(t["muted"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(t["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(qss(t))


def repolish(w) -> None:
    """À appeler après avoir changé une propriété dynamique utilisée par la feuille de style."""
    w.style().unpolish(w)
    w.style().polish(w)
