"""Fenêtre principale : barre latérale, accueil en cartes, favoris, récents, préférences."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
    QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import core
from .core import (
    APP_NAME, APP_VERSION, BatchPage, BatchTool, Tool, badge, existing_dir, existing_file, output_root, reveal,
    set_output_root,
)
from .palette import STARTER, CommandPalette
from .search import matches, rank, score
from .theme import CATEGORY_COLORS, apply_theme, prefs, tint
from .tools import CATEGORIES, icon_for, load_all
from .i18n import LANGUAGES, N_, init_language, language, saved_language, tr

ROLE = Qt.ItemDataRole.UserRole


def resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    p = base / "assets" / name
    return p if p.exists() else Path(__file__).resolve().parent / "assets" / name


def dependency_status() -> list[tuple[str, bool, str]]:
    from .components import status
    from .tools.pdf.ocr import embedded

    from .tools.documents.office_bridge import office_apps

    res = [(c.name, ok, c.use) for c, ok, _ in status()]
    res.insert(2, ("OCR", bool(embedded()), tr("reconnaissance de texte (intégrée)")))
    if office_apps():
        res.append(("Microsoft Office", True, tr("détecté : utilisé en priorité pour Word, Excel et PowerPoint")))
    return res


class ComponentsDialog(QDialog):
    """Composants facultatifs : état et installation en un clic, dans le dossier de l'utilisateur."""

    def __init__(self, parent):
        super().__init__(parent)
        from .components import COMPONENTS, available_langs, data_dir
        from .tools.pdf.ocr import LANG_NAMES

        self.setWindowTitle(tr("Composants"))
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        where = str(data_dir())
        if where.startswith(str(Path.home())):
            where = "~" + where[len(str(Path.home())):]
        intro = QLabel(tr("Les outils téléchargent automatiquement ce dont ils ont besoin à la première utilisation. Vous pouvez aussi tout installer à l'avance ici. Rien n'est modifié sur le système : tout va dans « {where} ».", where=where))
        intro.setWordWrap(True)
        intro.setObjectName("Muted")
        lay.addWidget(intro)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        self.rows = {}
        for i, c in enumerate(COMPONENTS.values()):
            name = QLabel(f"<b>{c.name}</b><br><span style='color:gray'>{tr(c.use)}</span>")
            state = QLabel()
            btn = QPushButton(tr("Installer ({size})", size=c.size))
            btn.clicked.connect(lambda _=False, comp=c: self.install(comp))
            grid.addWidget(name, i, 0)
            grid.addWidget(state, i, 1)
            grid.addWidget(btn, i, 2)
            self.rows[c.key] = (state, btn)
        row = len(COMPONENTS)
        grid.addWidget(QLabel(tr("<b>Langues de l'OCR</b><br><span style='color:gray'>reconnaissance de texte</span>")),
                       row, 0)
        self.langs = QLabel()
        self.langs.setWordWrap(True)
        grid.addWidget(self.langs, row, 1)
        box = QHBoxLayout()
        self.lang = QComboBox()
        for k, v in sorted(LANG_NAMES.items(), key=lambda kv: tr(kv[1])):
            self.lang.addItem(tr(v), k)
        have = available_langs()
        self.lang.setCurrentIndex(next((i for i in range(self.lang.count()) if self.lang.itemData(i) not in have), 0))
        self.lang_btn = QPushButton(tr("Ajouter"))
        self.lang_btn.clicked.connect(self.add_lang)
        box.addWidget(self.lang)
        box.addWidget(self.lang_btn)
        grid.addLayout(box, row, 2)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        # modèles d'IA : téléchargés à la première utilisation, supprimables pour libérer de la place
        from .ai_models import MODELS

        lay.addWidget(QLabel(tr("<b>Modèles d'IA</b> <span style='color:gray'>— téléchargés à la première utilisation, "
                                "puis utilisés hors ligne</span>")))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        mgrid = QGridLayout(inner)
        mgrid.setHorizontalSpacing(14)
        mgrid.setContentsMargins(0, 0, 0, 0)
        self.model_rows = {}
        for i, m in enumerate(MODELS.values()):
            name = QLabel(f"<b>{m.name}</b><br><span style='color:gray'>{m.use}</span>")
            name.setToolTip(m.credit)
            state = QLabel()
            inst = QPushButton(tr("Installer ({size})", size=m.size))
            inst.clicked.connect(lambda _=False, mm=m: self.install(mm))
            rm = QPushButton(tr("Supprimer"))
            rm.setProperty("flat", True)
            rm.clicked.connect(lambda _=False, mm=m: self.remove_model(mm))
            mgrid.addWidget(name, i, 0)
            mgrid.addWidget(state, i, 1)
            mgrid.addWidget(inst, i, 2)
            mgrid.addWidget(rm, i, 3)
            self.model_rows[m.key] = (m, state, inst, rm)
        mgrid.setColumnStretch(1, 1)
        scroll.setWidget(inner)
        scroll.setMinimumHeight(220)
        lay.addWidget(scroll, 1)
        self.panel = core.RunPanel(tr("Installer"), show_log=True)
        self.panel.run_btn.hide()
        self.panel.open_btn.hide()
        lay.addWidget(self.panel)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._names = LANG_NAMES
        self._available = available_langs
        self.refresh()

    def refresh(self):
        from .components import status

        busy = bool(self.panel.job and self.panel.job.isRunning())
        for c, ok, where in status():
            state, btn = self.rows[c.key]
            state.setText(f"✅ {where}" if ok else tr("⚠️ non installé"))
            btn.setVisible(not ok)
            btn.setEnabled(not busy)
        from .core import human_size

        for m, state, inst, rm in self.model_rows.values():
            ok = m.installed()
            state.setText((tr("✅ intégré à OpenToolbox") if m.bundled else f"✅ {human_size(m.disk_size())}") if ok
                          else "—")
            inst.setVisible(not ok)
            rm.setVisible(ok and not m.bundled)
            inst.setEnabled(not busy)
            rm.setEnabled(not busy)
        langs = sorted(self._available())
        self.langs.setText(", ".join(tr(self._names.get(x, x)) for x in langs) or tr("français et anglais au premier usage"))
        self.lang_btn.setEnabled(not busy)
        if isinstance(self.parent(), MainWindow):
            self.parent().home.refresh_deps()

    def _run(self, fn):
        self.panel.start(fn, None, on_done=lambda _r: self.refresh())
        self.refresh()
        self.panel.job.finished.connect(self.refresh)

    def install(self, comp):
        def work(job):
            comp.installer(job)
            job.log(tr("✔ {name} installé.", name=comp.name))
            return []

        self._run(work)

    def remove_model(self, m):
        if QMessageBox.question(self, tr("Composants"), tr("Supprimer le modèle « {name} » ? Il sera de nouveau téléchargé si un outil en a besoin.", name=m.name)) == QMessageBox.StandardButton.Yes:
            try:
                m.remove()
            except Exception as e:  # noqa: BLE001 — fichier verrouillé, modèle intégré…
                QMessageBox.warning(self, tr("Composants"), str(e))
            self.refresh()

    def add_lang(self):
        from .components import prepare_tessdata

        code = self.lang.currentData()

        def work(job):
            prepare_tessdata(job, [code])
            job.log(tr("✔ Langue ajoutée : {get_code}.", get_code=tr(self._names.get(code, code))))
            return []

        self._run(work)

    def reject(self):
        if self.panel.job and self.panel.job.isRunning() and not self.panel.job.cancelled:
            if QMessageBox.question(self, tr("Composants"), tr("Une installation est en cours. L'annuler ?")) != \
                    QMessageBox.StandardButton.Yes:
                return
        if not self.panel.defer_close(self):
            super().reject()


def compatible_tools(tools: list[Tool], paths: list[Path]) -> list[Tool]:
    import itertools

    files: list[Path] = []
    for p in paths:  # 500 fichiers suffisent pour juger (déposer C:\ ne doit pas tout parcourir)
        files += list(itertools.islice((x for x in p.rglob("*") if x.is_file()), 500)) if p.is_dir() else [p]
    exts = {f.suffix.lower().lstrip(".") for f in files}
    has_dir = any(p.is_dir() for p in paths)
    res = []
    for t in tools:
        if not isinstance(t, BatchTool):
            continue
        if t.extensions:
            if exts and exts <= set(t.extensions):
                res.append(t)
        elif t.accept_dirs or (not has_dir and t.id in ("hash-files",)):
            res.append(t)
    return res


# --------------------------------------------------------------------------- cartes


class Card(QFrame):
    clicked = Signal()

    def __init__(self, tool: Tool):
        super().__init__()
        self.tool = tool
        self.setObjectName("Card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(94)
        self.setMinimumWidth(240)
        self.setToolTip(tool.description + (f"\n🌐 {tr('Internet requis')} : {tr(tool.online)}" if tool.online else ""))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(12)
        lay.addWidget(badge(tool, 42), 0, Qt.AlignmentFlag.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel(tool.name + ("  🌐" if tool.online else ""))
        title.setObjectName("CardTitle")
        desc = QLabel()
        desc.setObjectName("CardDesc")
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        desc.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        text = tool.description
        if len(text) > 82:
            text = text[:79].rsplit(" ", 1)[0] + "…"
        desc.setText(text)
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        col.addWidget(title)
        col.addWidget(desc, 1)
        lay.addLayout(col, 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class CardGrid(QWidget):
    """Grille de cartes dont le nombre de colonnes suit la largeur disponible."""

    MIN_W = 270

    def __init__(self, tools: list[Tool], open_tool):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        self.cards: list[Card] = []
        for t in tools:
            c = Card(t)
            c.clicked.connect(lambda t=t: open_tool(t))
            self.cards.append(c)
        self._order = list(self.cards)  # ordre d'origine, pour départager les égalités
        self._cols = 0
        self.relayout(force=True)

    def visible_cards(self):
        return [c for c in self.cards if not c.property("filtered")]

    def filter(self, query: str, ranked: bool = False) -> int:
        """Masque les cartes qui ne correspondent pas ; ranked : les autres sont classées par pertinence."""
        scores = {id(c): score(c.tool, query) if query else 1.0 for c in self.cards}
        for c in self.cards:
            c.setProperty("filtered", scores[id(c)] == 0)
        if ranked:
            order = {id(c): i for i, c in enumerate(self._order)}
            self.cards.sort(key=lambda c: (-scores[id(c)], order[id(c)]))
        self.relayout(force=True)
        return len(self.visible_cards())

    def relayout(self, force=False):
        cols = max(1, (self.width() + 10) // (self.MIN_W + 10)) if self.width() > 50 else 3
        if cols == self._cols and not force:
            return
        self._cols = cols
        while self.grid.count():
            self.grid.takeAt(0)
        for c in self.cards:
            c.hide()
        for i, c in enumerate(self.visible_cards()):
            self.grid.addWidget(c, i // cols, i % cols)
            c.show()
        for k in range(8):
            self.grid.setColumnStretch(k, 1 if k < cols else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()


def clear_layout(layout) -> None:
    """Vide un layout en masquant tout de suite les widgets (sinon ils restent peints jusqu'à leur destruction)."""
    while layout.count():
        w = layout.takeAt(0).widget()
        if w:
            w.hide()
            w.setParent(None)
            w.deleteLater()


def section_title(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Section")
    return lab


# --------------------------------------------------------------------------- accueil


STARTER_UNTIL = 5  # « Pour commencer » disparaît quand l'utilisateur a utilisé ou mis en favori 5 outils


class HomePage(QWidget):
    def __init__(self, tools: list[Tool], open_tool):
        super().__init__()
        self.tools = tools
        self.open_tool = open_tool
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(28, 22, 28, 28)
        self.lay.setSpacing(8)

        title = QLabel(tr("Que voulez-vous faire ?"))
        title.setObjectName("HeroTitle")
        self.lay.addWidget(title)
        sub = QLabel(tr("{len_tools} outils pour vos PDF, images, vidéos, documents, textes et fichiers — tout est traité sur votre ordinateur. Astuce : déposez des fichiers n'importe où dans la fenêtre.", len_tools=len(tools)))
        sub.setObjectName("HeroSub")
        sub.setWordWrap(True)
        self.lay.addWidget(sub)
        self.search = QLineEdit()
        self.search.setObjectName("HeroSearch")
        self.search.setPlaceholderText(tr("🔍  Rechercher un outil : compresser, pdf, mp3, renommer…   (Ctrl+K)"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.open_first)
        self.lay.addSpacing(6)
        self.lay.addWidget(self.search)
        self.deps = QHBoxLayout()
        self.deps.setSpacing(6)
        self.lay.addLayout(self.deps)
        self.refresh_deps()

        self.fav_box = QWidget()
        self.fav_lay = QVBoxLayout(self.fav_box)
        self.fav_lay.setContentsMargins(0, 0, 0, 0)
        self.lay.addWidget(self.fav_box)
        self.rec_box = QWidget()
        self.rec_lay = QVBoxLayout(self.rec_box)
        self.rec_lay.setContentsMargins(0, 0, 0, 0)
        self.lay.addWidget(self.rec_box)
        self.start_box = QWidget()  # « Pour commencer » : tant que l'utilisateur n'a pas ses habitudes
        self.start_lay = QVBoxLayout(self.start_box)
        self.start_lay.setContentsMargins(0, 0, 0, 0)
        self.lay.addWidget(self.start_box)

        # pendant une recherche : une seule grille, classée par pertinence
        self.results_title = section_title(tr("Résultats"))
        self.results = CardGrid(tools, open_tool)
        self.lay.addWidget(self.results_title)
        self.lay.addWidget(self.results)
        self.results_title.hide()
        self.results.hide()

        self.all_title = section_title(tr("📚  Tous les outils ({n}), par catégorie", n=len(tools)))
        self.all_title.setStyleSheet("font-size: 15pt; padding-top: 22px;")
        self.lay.addWidget(self.all_title)
        self.sections: list[tuple[QLabel, CardGrid]] = []
        for cat, icon in CATEGORIES:
            items = [t for t in tools if t.category == cat]
            if not items:
                continue
            color = CATEGORY_COLORS.get(cat, "#888")
            h = section_title(f"{icon}  {tr(cat)}")
            h.setStyleSheet(f"border-bottom: 2px solid {tint(color, 0.35)}; padding-bottom: 4px; margin-bottom: 4px;")
            g = CardGrid(items, open_tool)
            self.lay.addWidget(h)
            self.lay.addWidget(g)
            self.sections.append((h, g))
        self.empty = QLabel(tr("Aucun outil ne correspond à cette recherche."))
        self.empty.setObjectName("HeroSub")
        self.empty.hide()
        self.lay.addWidget(self.empty)
        self.lay.addStretch()
        prefs().favorites_changed.connect(self.rebuild_quick)
        prefs().recents_changed.connect(self.rebuild_quick)
        self.rebuild_quick()

    def _quick(self, layout: QVBoxLayout, title: str, ids: list[str]):
        clear_layout(layout)
        tools = [t for i in ids for t in self.tools if t.id == i]
        if tools:
            layout.addWidget(section_title(title))
            layout.addWidget(CardGrid(tools, self.open_tool))
        return bool(tools)

    def rebuild_quick(self):
        self._has_favs = self._quick(self.fav_lay, tr("⭐  Favoris"), prefs().favorites())
        favs = set(prefs().favorites())
        recents = [r for r in prefs().recents() if r not in favs][:6]
        self._has_recents = self._quick(self.rec_lay, tr("🕘  Récemment utilisés"), recents)
        used = set(favs) | set(prefs().recents())
        starters = [i for i in STARTER if i not in used] if len(used) < STARTER_UNTIL else []
        self._has_starters = self._quick(self.start_lay, tr("🚀  Pour commencer"), starters)
        self._show_quick()

    def _show_quick(self):
        q = self.search.text().strip()  # pendant une recherche, seuls les résultats s'affichent
        self.fav_box.setVisible(self._has_favs and not q)
        self.rec_box.setVisible(self._has_recents and not q)
        self.start_box.setVisible(self._has_starters and not q)

    def refresh_deps(self):
        clear_layout(self.deps)
        for name, ok, use in dependency_status():
            chip = QLabel(f"{'✅' if ok else '⚠️'}  {name}")
            chip.setObjectName("Chip")
            chip.setToolTip(f"{name} : {use}" + ("" if ok else tr(" — s'installe automatiquement au premier besoin")))
            self.deps.addWidget(chip)
        more = QPushButton(tr("Gérer…"))
        more.setFlat(True)
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.clicked.connect(lambda: self.window().show_deps())
        self.deps.addWidget(more)
        self.deps.addStretch()

    def filter(self, text: str):
        q = text.strip()
        total = self.results.filter(q, ranked=True) if q else 0
        self.results_title.setVisible(bool(q) and total > 0)
        self.results.setVisible(bool(q) and total > 0)
        self.all_title.setVisible(not q)
        for h, g in self.sections:
            h.setVisible(not q)
            g.setVisible(not q)
        self.empty.setVisible(bool(q) and total == 0)
        self._show_quick()  # sans reconstruire les grilles à chaque touche

    def open_first(self):
        found = rank(self.tools, self.search.text())
        if found:
            self.open_tool(found[0])


# --------------------------------------------------------------------------- dialogues


class DropDialog(QDialog):
    """Propose les outils compatibles avec des fichiers déposés sur la fenêtre."""

    def __init__(self, parent, tools: list[Tool], paths: list[Path]):
        super().__init__(parent)
        self.setWindowTitle(tr("Que faire avec ces fichiers ?"))
        self.resize(720, 520)
        self.chosen: Tool | None = None
        lay = QVBoxLayout(self)
        import html

        names = html.escape(", ".join(p.name for p in paths[:3]) + ("…" if len(paths) > 3 else ""))
        t = QLabel(tr("<b>{len_paths} élément(s)</b> : {names}", len_paths=len(paths), names=names))
        t.setWordWrap(True)
        lay.addWidget(t)
        cands = compatible_tools(tools, paths)
        if not cands:
            lay.addWidget(QLabel(tr("Aucun outil ne prend en charge ce type de fichier.")))
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            grid = CardGrid(cands, self.pick)
            scroll.setWidget(grid)
            lay.addWidget(scroll, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def pick(self, tool: Tool):
        self.chosen = tool
        self.accept()


class PrefsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Préférences"))
        self.setMinimumWidth(520)
        p = prefs()
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.theme = QComboBox()
        for v, lab in (("system", tr("Comme le système")), ("light", tr("Clair")), ("dark", tr("Sombre"))):
            self.theme.addItem(lab, v)
        self.theme.setCurrentIndex(max(0, self.theme.findData(p.get("theme", "system"))))
        form.addRow(tr("Apparence"), self.theme)
        self.lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(saved_language())))
        form.addRow(tr("Langue / Language"), self.lang)
        self.mode = QComboBox()
        self.mode.addItem(tr("Dans un dossier daté (un dossier par outil et par jour)"), "dated")
        self.mode.addItem(tr("À côté des fichiers d'origine"), "beside")
        self.mode.setCurrentIndex(max(0, self.mode.findData(p.get("output/mode", "dated"))))
        form.addRow(tr("Enregistrer les résultats"), self.mode)
        row = QHBoxLayout()
        self.root = QLineEdit(str(output_root()))
        btn = QPushButton(tr("Choisir…"))
        btn.clicked.connect(self.pick_root)
        row.addWidget(self.root, 1)
        row.addWidget(btn)
        self.root_row = QWidget()
        self.root_row.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        form.addRow(tr("Dossier des résultats"), self.root_row)
        self.open_done = QCheckBox(tr("Ouvrir le dossier des résultats à la fin d'un traitement"))
        self.open_done.setChecked(p.get("open_when_done", False, bool))
        form.addRow("", self.open_done)
        self.to_tray = QCheckBox(tr("Fermer la fenêtre garde OpenToolbox dans la zone de notification\n"
                                 "(historique du presse-papiers et « Rester éveillé » continuent)"))
        self.to_tray.setChecked(p.get("close_to_tray", False, bool))
        from PySide6.QtWidgets import QSystemTrayIcon

        self.to_tray.setEnabled(QSystemTrayIcon.isSystemTrayAvailable())
        form.addRow("", self.to_tray)
        lay.addLayout(form)
        reset = QPushButton(tr("Effacer les réglages mémorisés des outils"))
        reset.setProperty("flat", True)
        reset.clicked.connect(self.reset_options)
        lay.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.mode.currentIndexChanged.connect(lambda: self.root_row.setEnabled(self.mode.currentData() == "dated"))
        self.root_row.setEnabled(self.mode.currentData() == "dated")

    def pick_root(self):
        d = QFileDialog.getExistingDirectory(self, tr("Dossier des résultats"), self.root.text())
        if d:
            self.root.setText(d)

    def reset_options(self):
        prefs().reset_tool_options()  # les pages déjà ouvertes reprennent aussi leurs valeurs par défaut
        QMessageBox.information(self, APP_NAME, tr("Réglages effacés : les outils ont repris leurs valeurs par défaut."))

    def save(self):
        p = prefs()
        root = self.root.text().strip()
        if root:
            try:
                path = Path(root).expanduser()
                if not path.is_absolute():
                    raise OSError(tr("indiquez un chemin complet (par exemple C:\\Users\\vous\\Documents\\Résultats)."))
                path.mkdir(parents=True, exist_ok=True)
            except (OSError, ValueError, RuntimeError) as e:
                QMessageBox.warning(self, tr("Préférences"), tr("Dossier des résultats inutilisable : {e}", e=e))
                return
            set_output_root(path)
            p.set("output_root", str(path))
        p.set("output/mode", self.mode.currentData())
        p.set("open_when_done", self.open_done.isChecked())
        p.set("close_to_tray", self.to_tray.isChecked())
        if self.theme.currentData() != p.get("theme", "system"):
            p.set("theme", self.theme.currentData())
        if self.lang.currentData() != saved_language():
            p.set("language", self.lang.currentData())
            ask_restart(self)
        self.accept()


def ask_restart(parent) -> None:
    """Message dans la langue choisie (celle que l'utilisateur sait lire) : appliquée au prochain lancement."""
    from .i18n import load_catalog

    msg = load_catalog(saved_language()).get(_RESTART_MSG, _RESTART_MSG)
    QMessageBox.information(parent, APP_NAME, msg)


_RESTART_MSG = N_("La nouvelle langue s'appliquera au prochain lancement d'OpenToolbox.")


# --------------------------------------------------------------------------- fenêtre


def run_dialog(dlg: QDialog) -> int:
    """exec() puis destruction : sinon chaque ouverture laisse un dialogue (et ses widgets) attaché à la fenêtre."""
    try:
        return dlg.exec()
    finally:
        dlg.deleteLater()


def unavailable_page(tool: Tool, e: Exception) -> QWidget:
    """Page de remplacement quand un outil ne peut pas s'afficher (bibliothèque système absente…)."""
    from .core import header

    w = QWidget()
    lay = QVBoxLayout(w)
    lay.addWidget(header(tool))
    if isinstance(e, ImportError):
        msg = (tr("Cet outil a besoin des bibliothèques multimédia du système, introuvables ici")
               + (tr(" (sous Linux : installez les paquets « libva » et « gstreamer » de votre distribution)")
                  if sys.platform.startswith("linux") else "") + tr(".\n\nDétail : {e}", e=e))
    else:
        msg = tr("Cet outil n'a pas pu s'afficher : {__name__} : {e}", __name__=type(e).__name__, e=e)
    lab = QLabel(msg)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    lay.addWidget(lab)
    lay.addStretch()
    return w


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings()
        saved = self.settings.value("output_root", "", type=str)
        if saved:
            set_output_root(Path(saved))
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 840)
        self.setMinimumSize(900, 600)
        self.setAcceptDrops(True)
        self.tools = load_all()
        self.pages: dict[str, QWidget] = {}

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(290)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(10, 12, 10, 10)
        sl.setSpacing(6)
        brand_row = QHBoxLayout()
        logo = QLabel()
        icon = resource("icon.png")
        if icon.exists():
            logo.setPixmap(QIcon(str(icon)).pixmap(30, 30))
        brand = QLabel(APP_NAME)
        brand.setObjectName("Brand")
        brand_row.addWidget(logo)
        brand_row.addWidget(brand, 1)
        sl.addLayout(brand_row)
        self.update_btn = QPushButton()  # « nouvelle version disponible » (masqué sinon)
        self.update_btn.setObjectName("UpdateButton")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.setToolTip(tr("Voir les nouveautés et installer la mise à jour"))
        self.update_btn.hide()
        self._update_release = None
        self.update_btn.clicked.connect(lambda: self.show_updates(self._update_release))
        sl.addWidget(self.update_btn)
        self.home_btn = QPushButton(tr("🏠   Accueil"))
        self.home_btn.setObjectName("NavButton")
        self.home_btn.setCheckable(True)
        self.home_btn.clicked.connect(self.go_home)
        sl.addWidget(self.home_btn)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(tr("🔍  Filtrer la liste  (Ctrl+F)"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.open_first_match)
        sl.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(10)
        self.tree.setAnimated(True)
        self.tree.currentItemChanged.connect(self.on_select)
        self.tree.itemCollapsed.connect(self._save_collapsed)
        self.tree.itemExpanded.connect(self._save_collapsed)
        sl.addWidget(self.tree, 1)
        prefs_btn = QPushButton(tr("⚙️   Préférences"))
        prefs_btn.setObjectName("NavButton")
        prefs_btn.clicked.connect(self.open_prefs)
        sl.addWidget(prefs_btn)
        root.addWidget(side)

        self.stack = QStackedWidget()
        self.home = HomePage(self.tools, self.open_tool)
        self.stack.addWidget(self.home)
        root.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.build_tree()
        self.build_menu()
        self.build_tray()
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.show_palette)
        QShortcut(QKeySequence("Ctrl+P"), self, activated=self.show_palette)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.focus_search)
        QShortcut(QKeySequence("Alt+Home"), self, activated=self.go_home)
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self.toggle_current_favorite)
        prefs().favorites_changed.connect(self.build_tree)
        prefs().theme_changed.connect(lambda: apply_theme(QApplication.instance()))
        QApplication.styleHints().colorSchemeChanged.connect(
            lambda *_: prefs().get("theme", "system") == "system" and apply_theme(QApplication.instance()))
        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        self.go_home()

        from .tools.systeme.essentiels import clipboard_history

        clipboard_history()  # démarre l'écoute du presse-papiers si l'utilisateur l'a activée

    # ------------------------------------------------------------------ navigation

    def build_tree(self):
        current = self.current_tool_id()
        self.tree.blockSignals(True)
        self.tree.clear()
        self.items: dict[str, QTreeWidgetItem] = {}
        groups = []
        favs = [t for i in prefs().favorites() for t in self.tools if t.id == i]
        if favs:
            groups.append(("⭐", "Favoris", favs))
        for cat, icon in CATEGORIES:
            groups.append((icon, cat, [t for t in self.tools if t.category == cat]))
        collapsed = set(self.settings.value("collapsed", [], type=list) or [])
        for icon, name, tools in groups:
            top = QTreeWidgetItem([f"{icon}  {tr(name)}"])
            top.setFlags(Qt.ItemFlag.ItemIsEnabled)
            top.setData(0, ROLE + 1, name)
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            for t in tools:
                it = QTreeWidgetItem([f"{icon_for(t)}  {t.name}" + ("  🌐" if t.online else "")])
                it.setData(0, ROLE, t.id)
                it.setToolTip(0, t.description + (f"\n🌐 {tr('Internet requis')} : {tr(t.online)}" if t.online else ""))
                top.addChild(it)
                if name == "Favoris":
                    self.items.setdefault(t.id, it)
                else:
                    self.items[t.id] = it
            self.tree.addTopLevelItem(top)
            top.setExpanded(name not in collapsed)
        self.tree.blockSignals(False)
        if self.search.text():
            self.filter(self.search.text())
        if current and current in self.items:
            self.tree.blockSignals(True)
            self.tree.setCurrentItem(self.items[current])
            self.tree.blockSignals(False)

    def _save_collapsed(self, *_):
        names = [self.tree.topLevelItem(i).data(0, ROLE + 1) for i in range(self.tree.topLevelItemCount())
                 if not self.tree.topLevelItem(i).isExpanded()]
        self.settings.setValue("collapsed", names)

    def filter(self, text: str):
        q = text.strip()
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            visible = 0
            for k in range(top.childCount()):
                it = top.child(k)
                show = not q or matches(self.tool_by_id(it.data(0, ROLE)), q)
                it.setHidden(not show)
                visible += show
            top.setHidden(visible == 0)
            if q:
                top.setExpanded(True)

    def open_first_match(self):
        found = rank(self.tools, self.search.text())
        if found:
            self.open_tool(found[0])

    def show_palette(self):
        run_dialog(CommandPalette(self, self.tools, self.open_tool))

    def focus_search(self):
        if self.stack.currentWidget() is self.home:
            self.home.search.setFocus()
            self.home.search.selectAll()
        else:
            self.search.setFocus()
            self.search.selectAll()

    def tool_by_id(self, tid: str) -> Tool:
        return next(t for t in self.tools if t.id == tid)

    def current_tool_id(self) -> str | None:
        w = self.stack.currentWidget() if hasattr(self, "stack") else None
        return next((k for k, v in self.pages.items() if v is w), None)

    def on_select(self, cur, _prev):
        tid = cur.data(0, ROLE) if cur else None
        if tid:
            self.show_tool(self.tool_by_id(tid))

    def open_tool(self, tool: Tool):
        it = self.items.get(tool.id)
        if it is not None and self.tree.currentItem() is not it:
            self.tree.setCurrentItem(it)
        else:
            self.show_tool(tool)

    def show_tool(self, tool: Tool):
        self.ensure_page(tool)
        self.stack.setCurrentWidget(self.pages[tool.id])
        self.home_btn.setChecked(False)
        self.setWindowTitle(f"{tool.name} — {APP_NAME}")
        prefs().add_recent(tool.id)
        self.settings.setValue("last_tool", tool.id)

    def ensure_page(self, tool: Tool):
        if tool.id not in self.pages:
            try:
                page = tool.create_widget()
            except Exception as e:  # noqa: BLE001 — une page qui ne se construit pas ne doit pas fermer l'application
                if not isinstance(e, ImportError):
                    sys.excepthook(type(e), e, e.__traceback__)  # journal des erreurs (et détecté par les tests)
                page = unavailable_page(tool, e)
            page.setContentsMargins(18, 10, 18, 14)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(page)
            page.setMinimumHeight(560)
            scroll.inner = page  # type: ignore[attr-defined]
            self.pages[tool.id] = scroll
            self.stack.addWidget(scroll)

    def page_widget(self, tid: str) -> QWidget | None:
        s = self.pages.get(tid)
        return getattr(s, "inner", None) if s else None

    def go_home(self):
        self.tree.setCurrentItem(None)
        self.tree.scrollToTop()
        self.home.refresh_deps()
        self.stack.setCurrentWidget(self.home)
        self.home_btn.setChecked(True)
        self.setWindowTitle(APP_NAME)

    def toggle_current_favorite(self):
        tid = self.current_tool_id()
        if tid:
            prefs().toggle_favorite(tid)

    # ------------------------------------------------------------------ glisser-déposer global

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        paths = [p for p in paths if p.exists()]
        if not paths:
            return
        e.acceptProposedAction()
        # traité après la fin du glisser-déposer : une boîte de dialogue ouverte pendant le dépôt bloque
        # l'Explorateur / le Finder d'où viennent les fichiers jusqu'à sa fermeture
        QTimer.singleShot(0, lambda: self._dropped(paths))

    def _dropped(self, paths: list[Path]):
        tid = self.current_tool_id()
        page = self.page_widget(tid) if tid else None
        if isinstance(page, BatchPage):
            before = len(page.files.paths())
            page.files.add_paths(paths)
            if len(page.files.paths()) > before:
                return
        self.suggest(paths)

    def suggest(self, paths: list[Path]):
        dlg = DropDialog(self, self.tools, paths)
        chosen = dlg.chosen if run_dialog(dlg) else None
        if chosen:
            self.open_tool(chosen)
            page = self.page_widget(chosen.id)
            if isinstance(page, BatchPage):
                page.files.add_paths(paths)

    # ------------------------------------------------------------------ menus

    def build_menu(self):
        m = self.menuBar().addMenu(tr("&Fichier"))
        a = QAction(tr("Ouvrir des fichiers…"), self)
        a.setShortcut(QKeySequence("Ctrl+Shift+O"))
        a.triggered.connect(self.open_files)
        m.addAction(a)
        a = QAction(tr("Ouvrir le dossier des résultats"), self)
        a.triggered.connect(self.open_results)
        m.addAction(a)
        m.addSeparator()
        a = QAction(tr("Préférences…"), self)
        a.setShortcut(QKeySequence("Ctrl+,"))
        a.triggered.connect(self.open_prefs)
        m.addAction(a)
        m.addSeparator()
        a = QAction(tr("Quitter"), self)
        a.setShortcut(QKeySequence.StandardKey.Quit)
        a.triggered.connect(self.quit_app)
        m.addAction(a)
        v = self.menuBar().addMenu(tr("&Affichage"))
        for label, val in ((tr("Thème du système"), "system"), (tr("Thème clair"), "light"), (tr("Thème sombre"), "dark")):
            a = QAction(label, self)
            a.triggered.connect(lambda _=False, val=val: prefs().set("theme", val))
            v.addAction(a)
        h = self.menuBar().addMenu(tr("&Aide"))
        a = QAction(tr("Raccourcis clavier"), self)
        a.triggered.connect(self.show_shortcuts)
        h.addAction(a)
        a = QAction(tr("Composants…"), self)
        a.triggered.connect(self.show_deps)
        h.addAction(a)
        a = QAction(tr("Connecter à une IA (MCP)…"), self)
        a.triggered.connect(self.show_mcp)
        h.addAction(a)
        a = QAction(tr("Mises à jour…"), self)
        a.triggered.connect(lambda: self.show_updates())
        h.addAction(a)
        a = QAction(tr("Journal des erreurs"), self)
        a.triggered.connect(self.open_crash_log)
        h.addAction(a)
        a = QAction(tr("À propos d'{APP_NAME}", APP_NAME=APP_NAME), self)
        a.triggered.connect(lambda: QMessageBox.about(
            self, APP_NAME,
            tr("<h3>{APP_NAME} {APP_VERSION}</h3><p>Boîte à outils multiplateforme (Windows, macOS, Linux) : {len_tools} outils, tout est traité localement.</p><p>S'appuie sur Qt/PySide6, pypdf, PDFium, Pillow, FFmpeg, yt-dlp et LibreOffice.</p><p>Code sous licence MIT. Les logiciels et modèles tiers inclus gardent leur propre licence (GPL, LGPL, MPL, Apache…) : liste complète, textes et adresses des sources dans le dossier <b>THIRD_PARTY_LICENSES</b> de l'application.</p>", APP_NAME=APP_NAME, APP_VERSION=APP_VERSION, len_tools=len(self.tools))))
        h.addAction(a)

    # ------------------------------------------------------------------ mises à jour

    def startup_updates(self):
        from . import updater
        from .update_dialog import AutoChecker, ask_consent

        try:
            updater.cleanup_old()
        except OSError:
            pass
        ask_consent(self)
        stage = updater.pending_stage()
        if stage is not None:
            self.show_update_button(tr("⬆️  Installer la version {rsplit}", rsplit=stage.name.rsplit('-', 1)[-1]), None)
            return
        self._checker = AutoChecker(self)
        self._checker.found.connect(lambda rel: self.show_update_button(
            tr("⬆️  Version {version} disponible", version=rel.version), rel))
        self._checker.maybe_check()

    def show_update_button(self, text, release):
        self._update_release = release
        self.update_btn.setText(text)
        self.update_btn.show()

    def show_updates(self, release=None):
        from .update_dialog import UpdateDialog

        run_dialog(UpdateDialog(self, release))

    def show_mcp(self):
        from .mcp_dialog import McpDialog

        run_dialog(McpDialog(self))

    def open_crash_log(self):
        log = crash_log_path()
        if log.is_file() and log.stat().st_size:
            core.open_file(log)
        else:
            QMessageBox.information(self, APP_NAME, tr("Aucune erreur enregistrée."))

    def open_results(self):
        try:
            output_root().mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, tr("Dossier des résultats inaccessible : {e}", e=e))
            return
        reveal(output_root() / "x")

    def open_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("Ouvrir des fichiers"))
        if files:
            self.suggest([Path(f) for f in files])

    def open_prefs(self):
        run_dialog(PrefsDialog(self))
        for s in self.pages.values():
            page = getattr(s, "inner", None)
            if isinstance(page, BatchPage) and page.tool.writes_output:
                page._refresh_out_info()

    def show_shortcuts(self):
        QMessageBox.information(self, tr("Raccourcis clavier"), "\n".join([
            tr("Ctrl+K / Ctrl+P   Recherche rapide (outils et commandes)"),
            tr("Ctrl+F                 Filtrer la liste des outils"),
            tr("Entrée                 Ouvrir le meilleur résultat"),
            tr("Alt+Début            Accueil"),
            tr("Ctrl+O                 Ajouter des fichiers (outil ouvert)"),
            tr("Ctrl+Entrée         Lancer le traitement"),
            tr("Suppr                  Retirer les fichiers sélectionnés"),
            tr("Ctrl+D                 Ajouter / retirer des favoris"),
            tr("Ctrl+Maj+O         Ouvrir des fichiers et choisir un outil"),
            tr("Ctrl+,                  Préférences"),
        ]))

    def show_deps(self):
        run_dialog(ComponentsDialog(self))

    # ------------------------------------------------------------------ fermeture

    def running_jobs(self) -> list[core.Job]:
        # tous les Job de la fenêtre (pages, dialogues, vérification des mises à jour), pas seulement ceux d'un
        # RunPanel : détruire un QThread actif fait planter
        return [j for j in self.findChildren(core.Job) if j.isRunning()]

    # ------------------------------------------------------------------ zone de notification

    def build_tray(self):
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(QApplication.windowIcon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu(self)
        menu.aboutToShow.connect(lambda: self.fill_tray_menu(menu))
        self.fill_tray_menu(menu)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: r == QSystemTrayIcon.ActivationReason.Trigger and self.toggle_visible())
        self.tray.show()

    def fill_tray_menu(self, menu):
        from .tools.systeme.essentiels import INHIBITOR

        menu.clear()
        menu.addAction(tr("Afficher OpenToolbox"), self.bring_to_front)
        favs = [t for i in prefs().favorites() for t in self.tools if t.id == i]
        if favs:
            sub = menu.addMenu(tr("⭐  Favoris"))
            for t in favs:
                sub.addAction(f"{icon_for(t)}  {t.name}", lambda t=t: (self.bring_to_front(), self.open_tool(t)))
        menu.addSeparator()
        for tid in ("clipboard", "units", "password", "network"):
            t = next((t for t in self.tools if t.id == tid), None)
            if t:
                menu.addAction(f"{icon_for(t)}  {t.name}", lambda t=t: (self.bring_to_front(), self.open_tool(t)))
        menu.addSeparator()
        a = menu.addAction(tr("☕  Rester éveillé"))
        a.setCheckable(True)
        a.setChecked(INHIBITOR.active)
        a.triggered.connect(self.toggle_keep_awake)
        menu.addSeparator()
        menu.addAction(tr("Quitter"), self.quit_app)

    def toggle_keep_awake(self):
        t = self.tool_by_id("keep-awake")
        self.ensure_page(t)
        self.page_widget("keep-awake").toggle()
        from .tools.systeme.essentiels import INHIBITOR

        if self.tray:
            self.tray.showMessage(APP_NAME, tr("Votre ordinateur reste éveillé.") if INHIBITOR.active
                                  else tr("Mise en veille normale rétablie."), QApplication.windowIcon(), 3000)

    def bring_to_front(self):
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def toggle_visible(self):
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.bring_to_front()

    def quit_app(self):
        self._really_quit = True
        self.close()

    def closeEvent(self, e):
        if (self.tray and prefs().get("close_to_tray", False, bool) and not getattr(self, "_really_quit", False)
                and not getattr(self, "_closing", False)):
            self.settings.setValue("geometry", self.saveGeometry())
            self.hide()
            if not prefs().get("tray_hint_shown", False, bool):
                prefs().set("tray_hint_shown", True)
                self.tray.showMessage(APP_NAME, tr("OpenToolbox continue de fonctionner dans la zone de notification. "
                                      "Clic droit sur l'icône → Quitter pour le fermer."), QApplication.windowIcon(), 5000)
            e.ignore()
            return
        running = self.running_jobs()
        if running:
            # On ne détruit pas un QThread encore actif (plantage) : on annule, on masque la fenêtre
            # et on ferme réellement quand toutes les tâches se sont arrêtées.
            if not getattr(self, "_closing", False):
                self._closing = True
                self._close_deadline = time.monotonic() + 30
                self.settings.setValue("geometry", self.saveGeometry())
                for j in running:
                    j.cancel()
                self.hide()
                self._close_timer = QTimer(self, interval=200)
                self._close_timer.timeout.connect(self.close)
                self._close_timer.start()
            elif time.monotonic() > self._close_deadline:
                # une tâche ignore l'annulation depuis 30 s (calcul sans point d'arrêt) : sans arrêt forcé, le
                # processus resterait vivant, fenêtre masquée
                self.settings.sync()
                prefs().s.sync()
                os._exit(0)
            e.ignore()
            return
        if not getattr(self, "_closing", False):
            self.settings.setValue("geometry", self.saveGeometry())
        from .tools.systeme.essentiels import INHIBITOR

        INHIBITOR.stop()
        if not getattr(self, "update_launched", False):
            # une mise à jour téléchargée (« plus tard ») s'installe à la fermeture, sans relancer
            from . import updater

            stage = updater.pending_stage()
            if stage is not None and updater.can_self_update() is None:
                try:
                    updater.launch_installer(stage, relaunch=False)
                except OSError:
                    pass
        super().closeEvent(e)
        QApplication.quit()


def crash_log_path() -> Path:
    return core.data_dir() / "logs" / "erreurs.log"


def install_crash_log() -> None:
    """Version compilée sans console (sys.stderr vaut None) : sans ce journal, une exception levée dans un slot Qt
    disparaît sans laisser de trace. Erreurs Python (fil principal et autres fils) et plantages natifs (faulthandler)."""
    import datetime
    import faulthandler
    import threading
    import traceback

    log = crash_log_path()
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        if log.is_file() and log.stat().st_size > 1 << 20:  # 1 Mo : on repart d'un fichier neuf
            log.replace(log.with_suffix(".log.1"))
        f = open(log, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 (gardé ouvert : faulthandler écrit dedans)
    except OSError:
        return
    faulthandler.enable(f)
    shown = []

    def hook(t, e, tb):
        f.write(f"--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S} · {APP_NAME} {APP_VERSION} · {sys.platform}\n"
                + "".join(traceback.format_exception(t, e, tb)))
        if sys.stderr is not None:
            traceback.print_exception(t, e, tb)
        app = QApplication.instance()
        # une seule boîte par session, et seulement depuis le fil de l'interface
        if app is not None and app.thread() is QThread.currentThread() and not shown:
            shown.append(True)
            QMessageBox.warning(None, APP_NAME, tr("Une erreur inattendue s'est produite. Les détails sont dans le "
                                                   "journal (Aide › Journal des erreurs) :\n{log}", log=log))

    sys.excepthook = hook
    threading.excepthook = lambda a: hook(a.exc_type, a.exc_value, a.exc_traceback)


def install_translations(app: QApplication) -> None:
    """Boutons standard de Qt (Fermer, Oui, Annuler…) dans la langue de l'interface."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    qt = QTranslator(app)
    if language() != "fr":  # Qt est en anglais d'origine
        ok = language() != "en" and qt.load(f"qtbase_{language()}", path)
    else:
        ok = (QLocale().language() == QLocale.Language.French and qt.load(QLocale(), "qtbase", "_", path)) \
            or qt.load("qtbase_fr", path)
    if ok:
        app.installTranslator(qt)
        app._otb_translator = qt  # garde une référence


def _selftest_bundled(lines: list[str], res: Path) -> bool:
    """Version complète : les composants intégrés sont trouvés PAR L'APPLICATION et s'exécutent vraiment
    (après la signature macOS notamment), sans rien télécharger."""
    import os
    import subprocess
    import tempfile

    from .ai_models import BUNDLED, model
    from .components import bundled_soffice

    ok = True
    for name, args, check in (("ffmpeg", ["-hide_banner", "-version"], "ffmpeg version"), ("7z", ["i"], "Rar")):
        exe = core.find_exe(name)
        inside = bool(exe) and Path(exe).resolve().is_relative_to(res.resolve())
        try:
            out = subprocess.run([exe, *args], capture_output=True, text=True, errors="replace", timeout=60,
                                 **core._popen_kwargs()).stdout if exe else ""
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        good = inside and check in out
        ok &= good
        lines.append(tr("{v} {name} intégré exécuté ({v2})", v='✔' if good else '✖', name=name, v2=exe or 'introuvable'))
    missing = [k for k in BUNDLED if not model(k).bundled]
    ok &= not missing
    lines.append(tr("{v} modèles intégrés trouvés", v='✔' if not missing else '✖') + (f" (manquent : {missing})" if missing
                                                                            else ""))
    soffice = bundled_soffice()
    good = bool(soffice) and Path(soffice).resolve().is_relative_to(res.resolve())
    if good:  # vraie conversion par le LibreOffice intégré (Microsoft Office écarté pour ce test)
        os.environ["OPENTOOLBOX_NO_MSOFFICE"] = "1"
        from .tools.documents.conversion import soffice_convert

        with tempfile.TemporaryDirectory(prefix="otb-selftest-") as tmp:
            src = Path(tmp) / "essai.txt"
            src.write_text(tr("Essai de conversion : été, Noël, cœur.\n"), encoding="utf-8")
            try:
                pdf = soffice_convert(core.Job(lambda j: None), src, "pdf", Path(tmp))
                good = pdf.is_file() and pdf.stat().st_size > 1000
            except Exception as e:  # noqa: BLE001
                lines.append(f"  LibreOffice : {e}")
                good = False
    ok &= good
    lines.append(tr("{v} LibreOffice intégré : conversion en PDF", v='✔' if good else '✖'))
    return ok


def selftest() -> int:
    """Charge les outils et les moteurs d'IA, sans fenêtre ; écrit le rapport dans le fichier donné après l'option."""
    import traceback

    lines, ok = [], True
    try:
        core.headless_qt_env()
        app = QApplication([sys.argv[0], "-platform", "offscreen"])  # noqa: F841
        core.headless_qt_fonts()
        from .tools import load_all

        n = len(load_all())
        lines.append(f"outils : {n}")
        ok &= n > 150
        from .i18n import load_catalog

        n_en = len(load_catalog("en"))  # fichier de données : oublié par PyInstaller, l'anglais disparaîtrait sans erreur
        lines.append(f"traduction anglaise : {n_en} textes")
        ok &= n_en > 1000
        from PySide6.QtGui import QFont, QFontInfo

        fam = QFontInfo(QFont("Helvetica")).family()
        lines.append(tr("police sans fenêtre (Helvetica) : {v}", v=fam or 'aucune'))
        ok &= bool(fam)  # sinon tout texte dessiné hors interface (MCP) sortirait en carrés vides
        import ctranslate2
        import numpy
        import onnxruntime
        import sentencepiece  # noqa: F401
        import sherpa_onnx

        lines.append(f"numpy {numpy.__version__}, onnxruntime {onnxruntime.__version__}, "
                     f"sherpa-onnx {sherpa_onnx.__version__}, ctranslate2 {ctranslate2.__version__}")
        sherpa_onnx.VadModelConfig()  # bibliothèque native chargée
        from .tools.pdf.ocr import embedded

        ocr = embedded()
        ok &= ocr is not None  # libtesseract embarquée (DLL sous Windows)
        lines.append(f"OCR : {ocr.tesseract_version().splitlines()[0] if ocr else 'tesserocr introuvable'}")
        # données embarquées par PyInstaller : schémas Factur-X, tables de contrôle (SIRET, IBAN), signatures
        import asn1crypto  # noqa: F401
        import facturx
        import tokenizers  # noqa: F401
        from stdnum import iban

        xsd = Path(facturx.__file__).parent / "xsd_and_schematron"
        ok &= xsd.is_dir() and iban.is_valid("FR7630006000011234567890189")
        lines.append(tr("Factur-X {v}: schémas {v2}", v=facturx.__version__ if hasattr(facturx, '__version__') else '', v2='présents' if xsd.is_dir() else 'ABSENTS'))
        if getattr(sys, "frozen", False):  # logiciel hors ligne : pas de bibliothèques réseau inutilisées embarquées
            import importlib.util

            found = [m for m in ("huggingface_hub", "hf_xet", "httpx2", "fsspec") if importlib.util.find_spec(m)]
            ok &= not found
            lines.append(f"bibliothèques réseau inutilisées : {', '.join(found) or 'aucune'}")
        from . import updater

        lines.append(tr("mise à jour : {ASSET}, {v}", ASSET=updater.ASSET, v=updater.can_self_update() or 'possible'))
        res = core.resources_dir()
        if getattr(sys, "frozen", False) and (res / "libreoffice").is_dir():
            ok &= _selftest_bundled(lines, res)
    except Exception:  # noqa: BLE001
        ok = False
        lines.append(traceback.format_exc())
    args = sys.argv[sys.argv.index("--selftest") + 1:]
    report = "\n".join(lines) + "\n"
    if args:
        Path(args[0]).write_text(report, encoding="utf-8")
    else:
        sys.stderr.write(report)
    return 0 if ok else 1


def main() -> int:
    if "--mcp-preview" in sys.argv[1:]:  # ce que l'assistant reçoit, en JSON (sans lancer le serveur)
        from .mcp_server import preview_main

        return preview_main(sys.argv[sys.argv.index("--mcp-preview") + 1:])
    if "--mcp" in sys.argv[1:]:  # serveur MCP pour les assistants IA (stdio, sans fenêtre)
        from .mcp_server import serve

        return serve()
    if "--selftest" in sys.argv[1:]:  # vérification de la version compilée (GitHub Actions) : code 0 si tout va bien
        return selftest()
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        # L'utilisateur a autorisé OpenToolbox au premier lancement : on retire la « quarantaine » de son propre
        # dossier, sinon macOS bloquerait les programmes qu'il contient (FFmpeg, LibreOffice…) en les analysant un à un.
        import subprocess

        try:
            subprocess.Popen(["/usr/bin/xattr", "-dr", "com.apple.quarantine", str(core.bundle_root())],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OpenToolbox.App")  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setDesktopFileName("opentoolbox")
    init_language()  # avant toute page : chaque texte est traduit à sa création
    install_crash_log()
    install_translations(app)
    icon = resource("icon.png")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    apply_theme(app)
    w = MainWindow()
    w.show()
    QTimer.singleShot(2500, w.startup_updates)
    # fichiers passés en argument (« Ouvrir avec ») : proposer les outils compatibles
    args = [p for a in sys.argv[1:] if (p := existing_file(a) or existing_dir(a))]  # sans exception
    if args:
        QTimer.singleShot(200, lambda: w.suggest(args))
    return app.exec()
