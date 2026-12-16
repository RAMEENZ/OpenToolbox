"""Palette de commandes (Ctrl+K) : on tape quelques lettres, flèches pour choisir, Entrée pour ouvrir.

Recherche vide : favoris, outils récents, puis la sélection « Pour commencer ». Sinon, les outils classés par
pertinence (search.rank), suivis des commandes des menus qui correspondent (Préférences, Composants…).
"""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from .core import Tool, fold
from .i18n import tr
from .search import rank, words
from .theme import prefs
from .tools import icon_for

MAX_RESULTS = 40
ROLE = Qt.ItemDataRole.UserRole

# « Pour commencer » : les outils les plus demandés, montrés à l'accueil et dans la palette tant que
# l'utilisateur n'a pas ses propres habitudes (tests/search_test.py vérifie que ces identifiants existent)
STARTER = ("pdf-merge", "pdf-compress", "doc-to-pdf", "pdf-to-word", "img-convert", "img-compress", "remove-bg",
           "video-compress", "transcribe", "rename")


def menu_actions(widget: QWidget) -> list[QAction]:
    """Actions des menus de la fenêtre (sous-menus compris), sans les séparateurs."""
    out: list[QAction] = []

    def walk(actions):
        for a in actions:
            if a.menu():
                walk(a.menu().actions())
            elif not a.isSeparator() and a.text() and a.isEnabled():
                out.append(a)

    walk(widget.menuBar().actions())  # type: ignore[attr-defined]
    return out


def action_label(a: QAction) -> str:
    return a.text().replace("&", "").rstrip("…").strip()


class CommandPalette(QDialog):
    def __init__(self, parent: QWidget, tools: list[Tool], open_tool: Callable[[Tool], None]):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("Palette")
        self.tools = tools
        self.open_tool = open_tool
        self.actions_ = menu_actions(parent)
        self._was_active = False
        self.setMinimumWidth(640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setObjectName("PaletteSearch")
        self.edit.setPlaceholderText(tr("Rechercher un outil ou une commande…"))
        self.edit.textChanged.connect(self.refresh)
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit)
        self.list = QListWidget()
        self.list.setObjectName("PaletteList")
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # le curseur reste dans la zone de saisie
        self.list.itemActivated.connect(self.activate)
        self.list.itemClicked.connect(self.activate)
        self.list.setMinimumHeight(380)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        lay.addWidget(self.list)
        hint = QLabel(tr("↑ ↓ pour choisir · Entrée pour ouvrir · Échap pour fermer"))
        hint.setObjectName("Hint")
        lay.addWidget(hint)
        self.refresh("")
        if parent is not None:
            g = parent.geometry()
            self.adjustSize()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 90)

    # ------------------------------------------------------------------ contenu

    def _header(self, text: str) -> None:
        it = QListWidgetItem(text)
        it.setFlags(Qt.ItemFlag.NoItemFlags)
        f = it.font()
        f.setBold(True)
        it.setFont(f)
        self.list.addItem(it)

    def _tool(self, t: Tool) -> None:
        net = "   🌐" if t.online else ""
        desc = t.description if len(t.description) <= 80 else t.description[:77].rsplit(" ", 1)[0] + "…"
        it = QListWidgetItem(f"{icon_for(t)}   {t.name}{net}\n        {desc}")
        it.setData(ROLE, ("tool", t))
        it.setToolTip(t.description + (f"\n🌐 {tr('Internet requis')} : {tr(t.online)}" if t.online else ""))
        self.list.addItem(it)

    def _action(self, a: QAction) -> None:
        keys = a.shortcut().toString()
        it = QListWidgetItem(f"⚙️   {action_label(a)}" + (f"      ({keys})" if keys else ""))
        it.setData(ROLE, ("action", a))
        self.list.addItem(it)

    def refresh(self, text: str) -> None:
        self.list.clear()
        q = text.strip()
        by_id = {t.id: t for t in self.tools}
        if not q:
            seen: set[str] = set()
            favs = [i for i in prefs().favorites() if i in by_id]
            recents = [i for i in prefs().recents() if i in by_id and i not in favs][:6]
            starters = [i for i in STARTER if i in by_id and i not in favs and i not in recents]
            for title, ids in ((tr("⭐  Favoris"), favs), (tr("🕘  Récemment utilisés"), recents),
                               (tr("🚀  Pour commencer"), starters)):
                if ids:
                    self._header(title)
                    for i in ids:
                        if i not in seen:
                            seen.add(i)
                            self._tool(by_id[i])
        else:
            found = rank(self.tools, q)[:MAX_RESULTS]
            for t in found:
                self._tool(t)
            qw = words(q)
            acts = [a for a in self.actions_ if all(w in fold(action_label(a)) for w in qw)]
            if acts:
                self._header(tr("Commandes"))
                for a in acts:
                    self._action(a)
            if not found and not acts:
                self._header(tr("Aucun outil ne correspond à cette recherche."))
        self._select(0, 1)

    def _select(self, start: int, step: int) -> None:
        """Sélectionne la première ligne choisissable à partir de start, dans le sens step."""
        n = self.list.count()
        i = start
        while 0 <= i < n:
            if self.list.item(i).flags() & Qt.ItemFlag.ItemIsEnabled:
                self.list.setCurrentRow(i)
                return
            i += step

    # ------------------------------------------------------------------ clavier

    def eventFilter(self, obj, e):
        if obj is self.edit and e.type() == QEvent.Type.KeyPress:
            key = e.key()
            row = self.list.currentRow()
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                step = 1 if key == Qt.Key.Key_Down else -1
                self._select(row + step, step)
                return True
            if key in (Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                step = 1 if key == Qt.Key.Key_PageDown else -1
                self._select(max(0, min(self.list.count() - 1, row + 8 * step)), step)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                it = self.list.currentItem()
                if it is not None:
                    self.activate(it)
                return True
        return super().eventFilter(obj, e)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.ActivationChange:
            if self.isActiveWindow():
                self._was_active = True
            elif self._was_active and self.isVisible():
                self.reject()  # clic ailleurs : la palette se ferme

    def activate(self, it: QListWidgetItem) -> None:
        data = it.data(ROLE)
        if not data:
            return
        kind, target = data
        self.accept()
        # après la fermeture : une commande peut ouvrir sa propre fenêtre (Préférences…)
        QTimer.singleShot(0, (lambda: self.open_tool(target)) if kind == "tool" else target.trigger)
