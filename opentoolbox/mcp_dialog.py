"""Fenêtre « Connecter à une IA (MCP) » : commande à copier dans un client MCP et réglages d'exposition."""
from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QRadioButton, QVBoxLayout,
)

from .core import IS_WINDOWS, mono_font
from .mcp_server import launch_command
from .theme import prefs
from .tools import CATEGORIES
from .i18n import N_, tr

# catégories dont aucun outil n'est exposé (pages interactives uniquement)
NOT_EXPOSED = {"Système"}


def _join(cmd: list[str]) -> str:
    return subprocess.list2cmdline(cmd) if IS_WINDOWS else shlex.join(cmd)


# Clients qui lancent OpenToolbox sur l'ordinateur (transport stdio). Les versions web (claude.ai, chatgpt.com,
# Le Chat) exigent un serveur joignable depuis Internet : volontairement non pris en charge.
CLIENTS = [
    ("claude-code", "Claude Code"),
    ("claude-desktop", N_("Claude Desktop (application de bureau)")),
    ("codex", N_("ChatGPT de bureau / Codex (OpenAI)")),
    ("vibe", N_("Mistral Vibe (application de bureau / ligne de commande)")),
    ("other", N_("Autre client MCP (Cursor, LM Studio, Jan…)")),
]


def client_config(client: str, cmd: list[str]) -> tuple[str, str]:
    """(texte à copier, explication) pour un client donné."""
    exe, args = cmd[0], cmd[1:]
    std_json = json.dumps({"mcpServers": {"opentoolbox": {"command": exe, "args": args}}}, indent=2,
                          ensure_ascii=False)
    if client == "claude-code":
        return (_join(["claude", "mcp", "add", "--scope", "user", "opentoolbox", "--", *cmd]),
                tr("À lancer une fois dans un terminal."))
    if client == "claude-desktop":
        return std_json, (tr("Claude Desktop › Réglages › Développeur › Modifier la configuration : ajoutez ce bloc au "
                          "fichier claude_desktop_config.json, puis redémarrez Claude."))
    if client == "codex":
        toml = "[mcp_servers.opentoolbox]\ncommand = " + json.dumps(exe) + "\nargs = [" + \
               ", ".join(json.dumps(a) for a in args) + "]\n"
        return (_join(["codex", "mcp", "add", "opentoolbox", "--", *cmd]) + tr("\n\n# ou dans ~/.codex/config.toml :\n")
                + toml, tr("La commande s'exécute dans un terminal ; l'application ChatGPT de bureau propose aussi "
                        "Réglages › Serveurs MCP › Ajouter (type « commande locale / STDIO »)."))
    if client == "vibe":
        vibe = ["vibe", "mcp", "add", "opentoolbox", "--transport", "stdio", "--command", exe]
        for a in args:
            vibe.append(f"--arg={a}")  # forme « = » : une valeur commençant par « -- » reste une valeur
        return _join(vibe), tr("À lancer une fois dans un terminal (Mistral Vibe), puis redémarrez Vibe.")
    return std_json, tr("Format « mcpServers » commun à la plupart des clients, à ajouter à leur fichier de configuration.")


class McpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Connecter à une IA (MCP)"))
        self.setMinimumWidth(720)
        lay = QVBoxLayout(self)
        intro = QLabel(
            tr("<b>Utilisez les outils d'OpenToolbox depuis un assistant IA</b> (Claude, ChatGPT, Mistral… : tout "
            "client compatible <i>Model Context Protocol</i>). L'assistant lance OpenToolbox <b>sur votre "
            "ordinateur</b> pour fusionner des PDF, convertir des vidéos, transcrire un enregistrement…<br>"
            "Piloté par une IA, OpenToolbox <b>ne se connecte jamais à Internet</b> (pas même pour télécharger un "
            "composant) et ne modifie pas vos fichiers d'origine : les résultats sont de nouveaux fichiers."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        privacy = QLabel(
            tr("⚠️ <b>À savoir :</b> l'assistant, lui, tourne chez son fournisseur (Anthropic, OpenAI, Mistral). "
            "Ce que les outils lui répondent (noms de fichiers, texte extrait, transcription, traduction…) lui est "
            "transmis comme le reste de la conversation. Les fichiers eux-mêmes ne sont pas envoyés par OpenToolbox. "
            "Pour que rien ne sorte, utilisez un modèle local (LM Studio, Jan, Ollama…) ou décochez des catégories "
            "ci-dessous."))
        privacy.setWordWrap(True)
        privacy.setObjectName("Muted")
        lay.addWidget(privacy)

        lay.addWidget(QLabel(tr("<b>Mode</b>")))
        self.full = QRadioButton(tr("Complet : chaque outil est visible par l'assistant (recommandé pour Claude Code)"))
        self.compact = QRadioButton(tr("Compact : 3 outils seulement (chercher, décrire, lancer)"))
        self.compact.setToolTip(tr("Pour les clients qui chargent tous les outils dans leur contexte : la liste complète "
                                "(≈ 150 outils) y occuperait beaucoup de place."))
        grp = QButtonGroup(self)
        for b in (self.full, self.compact):
            grp.addButton(b)
            lay.addWidget(b)
        (self.compact if prefs().get("mcp/compact", False, bool) else self.full).setChecked(True)
        grp.buttonToggled.connect(self.refresh)

        crow = QHBoxLayout()
        crow.addWidget(QLabel(tr("<b>Assistant</b>")))
        self.client = QComboBox()
        for key, label in CLIENTS:
            self.client.addItem(tr(label), key)
        i = self.client.findData(prefs().get("mcp/client", "claude-code"))
        self.client.setCurrentIndex(max(i, 0))
        self.client.currentIndexChanged.connect(self.refresh)
        crow.addWidget(self.client, 1)
        lay.addLayout(crow)
        self.how = QLabel()
        self.how.setWordWrap(True)
        lay.addWidget(self.how)
        self.snippet = QPlainTextEdit()
        self.snippet.setReadOnly(True)
        self.snippet.setFont(mono_font())
        self.snippet.setFixedHeight(150)
        row = QHBoxLayout()
        row.addWidget(self.snippet, 1)
        cp = QPushButton(tr("Copier"))
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.snippet.toPlainText()))
        row.addWidget(cp)
        lay.addLayout(row)
        web = QLabel(tr("Les versions web (claude.ai, chatgpt.com, Le Chat dans le navigateur) ne peuvent pas lancer "
                     "un programme sur votre ordinateur : utilisez l'application de bureau ou la ligne de commande."))
        web.setWordWrap(True)
        web.setObjectName("Muted")
        lay.addWidget(web)

        lay.addWidget(QLabel(tr("<b>Catégories accessibles à l'assistant</b>")))
        try:
            disabled = {str(c) for c in json.loads(prefs().get("mcp/disabled_categories", "[]") or "[]")}
        except (ValueError, TypeError):
            disabled = set()
        grid = QGridLayout()
        self.cats: dict[str, QCheckBox] = {}
        shown = [(n, ic) for n, ic in CATEGORIES if n not in NOT_EXPOSED]
        for i, (name, icon) in enumerate(shown):
            cb = QCheckBox(f"{icon}  {tr(name)}")
            cb.setChecked(name not in disabled)
            self.cats[name] = cb
            grid.addWidget(cb, i // 3, i % 3)
        lay.addLayout(grid)
        self.modify = QCheckBox(tr("Autoriser les options qui modifient les fichiers d'origine"))
        self.modify.setToolTip(tr("Corriger les extensions, déplacer des photos au lieu de les copier, mettre les "
                               "dossiers vides à la corbeille."))
        self.modify.setChecked(prefs().get("mcp/allow_modify", False, bool))
        lay.addWidget(self.modify)
        lay.addWidget(QLabel(tr("<b>Dossiers accessibles</b> (un par ligne ; vide : Documents, Bureau, Téléchargements, "
                                "Images, Vidéos, Musique et dossier des résultats)")))
        self.roots = QPlainTextEdit()
        self.roots.setPlaceholderText(tr("Ex. : ") + str(Path.home() / "Documents"))
        self.roots.setToolTip(tr("Si des dossiers sont indiqués, l'assistant ne peut lire et écrire que dans ces "
                              "dossiers (et leurs sous-dossiers)."))
        self.roots.setMaximumHeight(70)
        try:
            self.roots.setPlainText("\n".join(str(r) for r in json.loads(prefs().get("mcp/allowed_roots", "[]") or "[]")))
        except (ValueError, TypeError):
            pass
        lay.addWidget(self.roots)
        self.unrestricted = QCheckBox(tr("Aucune limite : l'assistant peut lire et écrire tous les fichiers de "
                                         "l'ordinateur"))
        self.unrestricted.setChecked(prefs().get("mcp/unrestricted", False, bool))
        self.unrestricted.toggled.connect(lambda on: self.roots.setEnabled(not on))
        self.roots.setEnabled(not self.unrestricted.isChecked())
        lay.addWidget(self.unrestricted)
        note = QLabel(tr("Les réglages s'appliquent au prochain démarrage du serveur par votre assistant "
                      "(redémarrez-le ou rechargez ses serveurs MCP)."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QDialogButtonBox()
        bb.addButton(tr("Fermer"), QDialogButtonBox.ButtonRole.RejectRole)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()
        self.resize(self.sizeHint().expandedTo(self.minimumSizeHint()))

    def refresh(self, *_):
        text, how = client_config(self.client.currentData(), launch_command(self.compact.isChecked()))
        self.snippet.setPlainText(text)
        self.how.setText(how)

    def done(self, r):
        p = prefs()
        p.set("mcp/compact", self.compact.isChecked())
        p.set("mcp/client", self.client.currentData())
        p.set("mcp/allow_modify", self.modify.isChecked())
        p.set("mcp/unrestricted", self.unrestricted.isChecked())
        p.set("mcp/disabled_categories", json.dumps([n for n, cb in self.cats.items() if not cb.isChecked()]))
        roots = [ln.strip() for ln in self.roots.toPlainText().splitlines() if ln.strip()]
        p.set("mcp/allowed_roots", json.dumps([r for r in roots if Path(r).expanduser().is_absolute()]))
        super().done(r)
