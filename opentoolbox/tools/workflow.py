"""Chaîne d'actions : enchaîner plusieurs outils sur les mêmes fichiers (ex. redimensionner → filigrane → compresser)."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QVBoxLayout, QWidget,
)

from ..core import (
    BatchTool, FileList, Job, OptionsForm, RunPanel, Tool, ToolError, error, header, make_output_dir, panel, run_batch,
)
from . import REGISTRY, icon_for, register
from ..i18n import tr

CAT = "Fichiers"
PREF_KEY = "workflow/chains"


def chain_tools() -> list[BatchTool]:
    """Outils utilisables comme étape : traitements de fichiers qui produisent des fichiers."""
    return [t for t in REGISTRY if isinstance(t, BatchTool) and t.writes_output and not t.accept_dirs
            and not t.modifies_inputs and t.id != "pdf-split-bookmarks"]


def load_chains() -> dict[str, list[dict]]:
    from ..theme import prefs

    try:
        data = json.loads(prefs().get(PREF_KEY, "{}") or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def save_chains(chains: dict) -> None:
    from ..theme import prefs

    prefs().set(PREF_KEY, json.dumps(chains, ensure_ascii=False))


def accepts(tool: BatchTool, p: Path) -> bool:
    return not tool.extensions or p.suffix.lower().lstrip(".") in tool.extensions


def missing_components(steps: list[tuple[BatchTool, dict]], paths: list[Path]) -> list:
    """Composants et modèles manquants pour la chaîne (estimés avec les fichiers de départ)."""
    from ..components import get_component

    res, seen = [], set()
    for tool, opts in steps:
        try:
            keys = tool.needs_install(paths, opts)
        except Exception:  # noqa: BLE001 (estimation : l'étape revérifie avec ses vrais fichiers)
            keys = []
        for k in keys:
            c = get_component(k)
            if k not in seen and not c.installed():
                seen.add(k)
                res.append(c)
    return res


def run_chain(job: Job, steps: list[tuple[BatchTool, dict]], paths: list[Path], final_out: Path,
              approved: frozenset[str] = frozenset()) -> list[Path]:
    """approved : clés des composants que l'utilisateur a accepté d'installer."""
    from ..components import get_component

    current = list(paths)
    with tempfile.TemporaryDirectory(prefix="otb-chain-") as tmp:
        for k, (tool, opts) in enumerate(steps, 1):
            job.check()
            last = k == len(steps)
            files = [p for p in current if accepts(tool, p)]
            skipped = len(current) - len(files)
            if not files:
                exts = ", ".join(sorted({p.suffix.lower() or "(sans extension)" for p in current}))
                raise ToolError(tr("étape {k} « {name} » : aucun fichier compatible (les fichiers à ce stade sont : {exts}). Changez l'ordre des étapes ou ajoutez une conversion.", k=k, name=tool.name, exts=exts))
            if skipped:
                job.log(tr("Étape {k} : {skipped} fichier(s) non compatibles ignorés.", k=k, skipped=skipped))
            if len(files) < tool.min_files:
                raise ToolError(tr("étape {k} « {name} » : il faut au moins {min_files} fichiers.", k=k, name=tool.name, min_files=tool.min_files))
            msg = tool.validate(opts)
            if msg:
                raise ToolError(tr("étape {k} « {name} » : {msg}", k=k, name=tool.name, msg=msg))
            out = final_out if last else Path(tmp) / f"etape{k}"
            out.mkdir(parents=True, exist_ok=True)
            job.log(tr("— Étape {k}/{len_steps} : {name} ({len_files} fichier(s))", k=k, len_steps=len(steps), name=tool.name, len_files=len(files)))
            install = [c for c in map(get_component, tool.needs_install(files, opts)) if not c.installed()]
            refused = [c for c in install if c.key not in approved]
            if refused:
                raise ToolError(tr("étape {k} « {name} » : il faut d'abord installer ", k=k, name=tool.name)
                                + ", ".join(f"{c.name} ({c.size})" for c in refused) + tr(" (Aide › Composants)."))
            results = run_batch(job, tool, files, opts, out, install=install)
            # un outil peut produire un dossier (ex. découpe) : on en prend les fichiers
            expanded: list[Path] = []
            for r in results:
                expanded += sorted(x for x in r.rglob("*") if x.is_file()) if r.is_dir() else [r]
            if not expanded:
                raise ToolError(tr("étape {k} « {name} » n'a produit aucun fichier.", k=k, name=tool.name))
            current = expanded
    return current


class StepItem(QListWidgetItem):
    def __init__(self, tool: BatchTool, opts: dict):
        super().__init__()
        self.tool, self.opts = tool, opts
        self.refresh_text()

    def refresh_text(self):
        self.setText(f"{icon_for(self.tool)}  {self.tool.name}")
        self.setToolTip(self.tool.description)


@register
class Workflow(Tool):
    id = "workflow"
    name = "Chaîne d'actions"
    category = CAT
    description = ("Enchaîne plusieurs outils sur les mêmes fichiers en une fois (ex. redimensionner → filigrane → "
                   "compresser) et mémorise vos chaînes pour les réutiliser.")
    keywords = "chaîne actions enchaîner automatiser macro recette lot plusieurs étapes workflow pipeline"

    def create_widget(self):
        return WorkflowPage(self)


class WorkflowPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("Chaîne :")))
        self.chain_combo = QComboBox()
        self.chain_combo.setMinimumWidth(260)
        self.chain_combo.activated.connect(self.load_selected)
        top.addWidget(self.chain_combo)
        for label, fn in ((tr("💾 Enregistrer"), self.save_chain), (tr("Supprimer"), self.delete_chain)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            top.addWidget(b)
        top.addStretch()
        lay.addLayout(top)

        body = QHBoxLayout()
        self.files = FileList((), False, tr("Déposez les fichiers à traiter"))
        body.addWidget(self.files, 3)
        steps_box, sl = panel(tr("Étapes"))
        add_row = QHBoxLayout()
        self.picker = QComboBox()
        for t in sorted(chain_tools(), key=lambda t: (t.category, t.name)):
            self.picker.addItem(f"{icon_for(t)}  {t.name}   — {tr(t.category)}", t.id)
        add = QPushButton(tr("＋ Ajouter"))
        add.clicked.connect(self.add_step)
        add_row.addWidget(self.picker, 1)
        add_row.addWidget(add)
        sl.addLayout(add_row)
        self.steps = QListWidget()
        self.steps.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.steps.currentItemChanged.connect(self.show_options)
        sl.addWidget(self.steps, 1)
        mv = QHBoxLayout()
        for label, fn in (("↑", lambda: self.move_step(-1)), ("↓", lambda: self.move_step(1)), (tr("Retirer"), self.remove_step)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            mv.addWidget(b)
        mv.addStretch()
        sl.addLayout(mv)
        steps_box.setMinimumWidth(300)
        body.addWidget(steps_box, 2)
        self.opt_box, self.opt_lay = panel(tr("Réglages de l'étape"))
        self.opt_box.setMinimumWidth(300)
        self.opt_box.setMaximumWidth(420)
        self.form: OptionsForm | None = None
        self.opt_hint = QLabel(tr("Sélectionnez une étape pour régler ses options."))
        self.opt_hint.setObjectName("Muted")
        self.opt_hint.setWordWrap(True)
        self.opt_lay.addWidget(self.opt_hint)
        self.opt_lay.addStretch()
        body.addWidget(self.opt_box, 2)
        lay.addLayout(body, 3)
        self.panel = RunPanel(tr("Lancer la chaîne"), show_log=True)
        self.panel.run_btn.clicked.connect(self.run)
        lay.addWidget(self.panel, 2)
        QShortcut(QKeySequence("Ctrl+Return"), self).activated.connect(self.run)
        delete = QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.steps)
        delete.setContext(Qt.ShortcutContext.WidgetShortcut)
        delete.activated.connect(self.remove_step)
        self.refresh_chains()

    # étapes
    def tool_by_id(self, tid: str) -> BatchTool | None:
        return next((t for t in chain_tools() if t.id == tid), None)

    def add_step(self, tid: str | None = None, opts: dict | None = None):
        t = self.tool_by_id(tid or self.picker.currentData())
        if not t:
            return
        if t.options:  # valeurs passées par le formulaire : une valeur périmée ou invalide reprend sa valeur par défaut
            form = OptionsForm(t.options)
            for k, v in (opts or {}).items():
                if k in form.rows:
                    form.set_value(k, v)
            opts = form.values()
            form.deleteLater()
        it = StepItem(t, dict(opts or {}))
        self.steps.addItem(it)
        self.steps.setCurrentItem(it)

    def remove_step(self):
        r = self.steps.currentRow()
        if r >= 0:
            self.steps.takeItem(r)

    def move_step(self, d: int):  # move() est déjà QWidget.move (position de la fenêtre)
        r = self.steps.currentRow()
        if r < 0 or not 0 <= r + d < self.steps.count():
            return
        it = self.steps.takeItem(r)
        self.steps.insertItem(r + d, it)
        self.steps.setCurrentRow(r + d)

    def show_options(self, cur, _prev=None):
        if self.form is not None:
            self.form.setParent(None)
            self.form.deleteLater()
            self.form = None
        if not isinstance(cur, StepItem):
            self.opt_hint.setText(tr("Sélectionnez une étape pour régler ses options."))
            return
        if not cur.tool.options:
            self.opt_hint.setText(tr("« {name} » n'a pas de réglage.", name=cur.tool.name))
            return
        self.opt_hint.setText(cur.tool.description)
        form = OptionsForm(cur.tool.options)
        form.form.setRowWrapPolicy(form.form.RowWrapPolicy.WrapLongRows)  # libellés lisibles dans un panneau étroit
        for k, v in cur.opts.items():
            if k in form.rows:
                form.set_value(k, v)
        form.changed.connect(lambda: cur.opts.update(form.values()))
        cur.opts.update(form.values())
        self.opt_lay.insertWidget(1, form)
        self.form = form

    def current_steps(self) -> list[tuple[BatchTool, dict]]:
        res = []
        for i in range(self.steps.count()):
            it = self.steps.item(i)
            if isinstance(it, StepItem):
                res.append((it.tool, dict(it.opts)))
        return res

    # chaînes enregistrées
    def refresh_chains(self, select: str | None = None):
        self.chain_combo.clear()
        self.chain_combo.addItem(tr("(nouvelle chaîne)"), None)
        examples: dict[str, list[tuple[str, dict]]] = {
            tr("Photos pour le web"): [("img-resize", {"mode": "long", "size": 1600}), ("img-metadata", {}),
                                   ("img-compress", {})],
            tr("Scans vers PDF léger"): [("images-to-pdf", {}), ("pdf-ocr", {}), ("pdf-compress", {})],
        }
        chains = load_chains()
        if not chains:  # exemples proposés au premier lancement
            chains = {k: [{"tool": t, "opts": o} for t, o in v] for k, v in examples.items()
                      if all(self.tool_by_id(t) for t, _ in v)}
            save_chains(chains)
        for name in sorted(chains):
            self.chain_combo.addItem(name, name)
        if select:
            i = self.chain_combo.findData(select)
            if i >= 0:
                self.chain_combo.setCurrentIndex(i)

    def load_selected(self):
        name = self.chain_combo.currentData()
        self.steps.clear()
        if not name:
            return
        for step in load_chains().get(name, []):
            if not isinstance(step, dict):
                continue
            t = self.tool_by_id(str(step.get("tool", "")))
            if t is None:
                continue
            opts = step.get("opts")
            self.add_step(t.id, opts if isinstance(opts, dict) else {})
        if self.steps.count():
            self.steps.setCurrentRow(0)

    def save_chain(self):
        steps = self.current_steps()
        if not steps:
            error(self, tr("Ajoutez au moins une étape."))
            return
        cur = self.chain_combo.currentData() or ""
        name, ok = QInputDialog.getText(self, self.tool.name, tr("Nom de la chaîne :"), text=cur)
        if not ok or not name.strip():
            return
        chains = load_chains()
        chains[name.strip()] = [{"tool": t.id, "opts": {k: v for k, v in o.items()
                                                        if not any(x.key == k and x.kind == "password"
                                                                   for x in t.options)}}
                                for t, o in steps]
        save_chains(chains)
        self.refresh_chains(name.strip())

    def delete_chain(self):
        name = self.chain_combo.currentData()
        if not name:
            return
        if QMessageBox.question(self, self.tool.name, tr("Supprimer la chaîne « {name} » ?", name=name)) != \
                QMessageBox.StandardButton.Yes:
            return
        chains = load_chains()
        chains.pop(name, None)
        save_chains(chains)
        self.refresh_chains()
        self.steps.clear()

    # exécution
    def run(self):
        if self.panel.job and self.panel.job.isRunning():
            return
        paths = self.files.paths()
        steps = self.current_steps()
        if not paths:
            error(self, tr("Ajoutez des fichiers."))
            return
        if not steps:
            error(self, tr("Ajoutez au moins une étape."))
            return
        first = steps[0][0]
        if not any(accepts(first, p) for p in paths):
            error(self, tr("La première étape (« {name} ») n'accepte aucun des fichiers ajoutés.", name=first.name))
            return
        missing = missing_components(steps, paths)
        if missing and QMessageBox.question(
                self, self.tool.name, tr("Cette chaîne a besoin de :\n") + "\n".join(f"• {c.name} ({c.size})" for c in missing)
                + tr("\n\nLe télécharger et l'installer maintenant ? C'est fait une seule fois, dans votre dossier "
                "utilisateur.")) != QMessageBox.StandardButton.Yes:
            return
        approved = frozenset(c.key for c in missing)
        label = self.chain_combo.currentData() or tr("Chaîne d'actions")
        out = make_output_dir(label if label.startswith("Chaîne") else tr("Chaîne - {label}", label=label))
        self.panel.log(tr("Dossier de résultats : {out}", out=out))
        self.panel.start(lambda job: run_chain(job, steps, paths, out, approved), out)
