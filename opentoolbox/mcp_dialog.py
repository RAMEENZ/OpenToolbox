"""Fenêtre « Connecter à une IA (MCP) » : commande à copier dans un client MCP et réglages d'exposition."""
from __future__ import annotations

import json
import shlex
import subprocess

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QRadioButton, QVBoxLayout,
)

from .core import IS_WINDOWS, mono_font
from .mcp_server import launch_command
from .theme import prefs
from .tools import CATEGORIES

# catégories dont aucun outil n'est exposé (pages interactives uniquement)
NOT_EXPOSED = {"Système"}


def _join(cmd: list[str]) -> str:
    return subprocess.list2cmdline(cmd) if IS_WINDOWS else shlex.join(cmd)


class McpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Connecter à une IA (MCP)")
        self.setMinimumWidth(720)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "<b>Utilisez les outils d'OpenToolbox depuis un assistant IA</b> (Claude Code, Claude Desktop, Cursor, "
            "LM Studio… : tout client compatible <i>Model Context Protocol</i>).<br>L'assistant peut alors fusionner "
            "des PDF, convertir des vidéos ou des images, extraire du texte… <b>sur votre ordinateur</b> : "
            "OpenToolbox n'envoie rien sur Internet. Les fichiers d'origine ne sont pas modifiés : les résultats "
            "sont écrits dans de nouveaux fichiers.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        lay.addWidget(QLabel("<b>Mode</b>"))
        self.full = QRadioButton("Complet : chaque outil est visible par l'assistant (recommandé pour Claude Code)")
        self.compact = QRadioButton("Compact : 3 outils seulement (chercher, décrire, lancer)")
        self.compact.setToolTip("Pour les clients qui chargent tous les outils dans leur contexte : la liste complète "
                                "(≈ 150 outils) y occuperait beaucoup de place.")
        grp = QButtonGroup(self)
        for b in (self.full, self.compact):
            grp.addButton(b)
            lay.addWidget(b)
        (self.compact if prefs().get("mcp/compact", False, bool) else self.full).setChecked(True)
        grp.buttonToggled.connect(self.refresh)

        lay.addWidget(QLabel("<b>Claude Code</b> : à lancer une fois dans un terminal"))
        self.cc = self._line(lay)
        lay.addWidget(QLabel("<b>Autres clients</b> (Claude Desktop, Cursor…) : à ajouter à leur fichier de configuration"))
        self.json = QPlainTextEdit()
        self.json.setReadOnly(True)
        self.json.setFont(mono_font())
        self.json.setFixedHeight(170)
        row = QHBoxLayout()
        row.addWidget(self.json, 1)
        cp = QPushButton("Copier")
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.json.toPlainText()))
        row.addWidget(cp)
        lay.addLayout(row)

        lay.addWidget(QLabel("<b>Catégories accessibles à l'assistant</b>"))
        try:
            disabled = set(json.loads(prefs().get("mcp/disabled_categories", "[]") or "[]"))
        except ValueError:
            disabled = set()
        grid = QGridLayout()
        self.cats: dict[str, QCheckBox] = {}
        shown = [(n, ic) for n, ic in CATEGORIES if n not in NOT_EXPOSED]
        for i, (name, icon) in enumerate(shown):
            cb = QCheckBox(f"{icon}  {name}")
            cb.setChecked(name not in disabled)
            self.cats[name] = cb
            grid.addWidget(cb, i // 3, i % 3)
        lay.addLayout(grid)
        self.modify = QCheckBox("Autoriser les options qui modifient les fichiers d'origine")
        self.modify.setToolTip("Corriger les extensions, déplacer des photos au lieu de les copier, mettre les "
                               "dossiers vides à la corbeille.")
        self.modify.setChecked(prefs().get("mcp/allow_modify", False, bool))
        lay.addWidget(self.modify)
        note = QLabel("Les réglages s'appliquent au prochain démarrage du serveur par votre assistant "
                      "(redémarrez-le ou rechargez ses serveurs MCP).")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QDialogButtonBox()
        bb.addButton("Fermer", QDialogButtonBox.ButtonRole.RejectRole)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()
        self.resize(self.sizeHint().expandedTo(self.minimumSizeHint()))

    def _line(self, lay) -> QLineEdit:
        row = QHBoxLayout()
        e = QLineEdit()
        e.setReadOnly(True)
        e.setFont(mono_font())
        b = QPushButton("Copier")
        b.clicked.connect(lambda: QGuiApplication.clipboard().setText(e.text()))
        row.addWidget(e, 1)
        row.addWidget(b)
        lay.addLayout(row)
        return e

    def refresh(self, *_):
        cmd = launch_command(self.compact.isChecked())
        self.cc.setText(_join(["claude", "mcp", "add", "--scope", "user", "opentoolbox", "--", *cmd]))
        self.cc.setCursorPosition(0)
        self.json.setPlainText(json.dumps({"mcpServers": {"opentoolbox": {"command": cmd[0], "args": cmd[1:]}}},
                                          indent=2, ensure_ascii=False))

    def done(self, r):
        p = prefs()
        p.set("mcp/compact", self.compact.isChecked())
        p.set("mcp/allow_modify", self.modify.isChecked())
        p.set("mcp/disabled_categories", json.dumps([n for n, cb in self.cats.items() if not cb.isChecked()]))
        super().done(r)
