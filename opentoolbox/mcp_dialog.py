"""Fenêtre « Connecter à une IA (MCP) » : commande à copier dans un client MCP et réglages d'exposition."""
from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QRadioButton, QTabWidget, QVBoxLayout,
)

from .core import IS_WINDOWS, error, mono_font
from .mcp_server import launch_command, preview, resolved_root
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
        see = bb.addButton(tr("👁  Voir ce que l'assistant reçoit…"), QDialogButtonBox.ButtonRole.ActionRole)
        see.setToolTip(tr("Les outils exacts que l'assistant pourra appeler, avec les réglages ci-dessus"))
        see.clicked.connect(self.show_preview)
        bb.addButton(tr("Fermer"), QDialogButtonBox.ButtonRole.RejectRole)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()
        self.resize(self.sizeHint().expandedTo(self.minimumSizeHint()))

    def refresh(self, *_):
        text, how = client_config(self.client.currentData(), launch_command(self.compact.isChecked()))
        self.snippet.setPlainText(text)
        self.how.setText(how)

    def show_preview(self):
        if not self.save():
            return
        dlg = PreviewDialog(self, preview(self.compact.isChecked()))
        try:
            dlg.exec()
        finally:
            dlg.deleteLater()

    def done(self, r):
        if self.save():
            super().done(r)

    def save(self) -> bool:
        roots = [ln.strip() for ln in self.roots.toPlainText().splitlines() if ln.strip()]
        if not self.unrestricted.isChecked() and any(resolved_root(r) is None for r in roots):
            error(self, tr("Dossiers accessibles : indiquez un chemin local absolu par ligne."))
            self.roots.setFocus()
            return False
        p = prefs()
        p.set("mcp/compact", self.compact.isChecked())
        p.set("mcp/client", self.client.currentData())
        p.set("mcp/allow_modify", self.modify.isChecked())
        p.set("mcp/unrestricted", self.unrestricted.isChecked())
        p.set("mcp/disabled_categories", json.dumps([n for n, cb in self.cats.items() if not cb.isChecked()]))
        p.set("mcp/allowed_roots", json.dumps(roots))
        return True


def preview_summary(p: dict) -> str:
    lim = p["limits"]
    folders = tr("aucune limite") if isinstance(lim["folders"], str) else tr("{n} dossiers", n=len(lim["folders"]))
    return tr("{n} outils appelables · dossiers : {folders} · fichiers d'origine : {orig} · réseau : bloqué",
              n=len(p["tools/list"]["tools"]), folders=folders,
              orig=tr("modifiables") if lim["modify_originals"] else tr("protégés"))


def preview_text(p: dict) -> str:
    """Version lisible : instructions, limites, puis chaque outil avec ses paramètres (* : obligatoire)."""
    lim = p["limits"]
    lines = [tr("Commande lancée par l'assistant :"), "  " + _join(p["command"]), "",
             tr("Instructions envoyées à l'assistant :"), "  " + p["initialize"].get("instructions", "").replace("\n", "\n  "),
             "", tr("Limites appliquées par OpenToolbox (l'assistant ne peut pas les changer) :")]
    if isinstance(lim["folders"], str):
        lines.append("  " + tr("Dossiers : aucune limite, tous les fichiers de l'ordinateur"))
    else:
        lines += ["  " + tr("Dossiers accessibles :")] + [f"    {f}" for f in lim["folders"]]
    lines.append("  " + tr("Réseau : bloqué, aucune connexion ni téléchargement"))
    lines.append("  " + (tr("Fichiers d'origine : modifiables par certaines options") if lim["modify_originals"]
                         else tr("Fichiers d'origine : jamais modifiés")))
    if lim["disabled_categories"]:
        lines.append("  " + tr("Catégories retirées : {c}", c=", ".join(tr(c) for c in lim["disabled_categories"])))
    tools = p["tools/list"]["tools"]
    lines += ["", tr("Outils que l'assistant peut appeler ({n}) :", n=len(tools)), ""]
    for t in tools:
        schema = t.get("inputSchema", {})
        req = set(schema.get("required", []))
        params = ", ".join(k + ("*" if k in req else "") for k in schema.get("properties", {}))
        lines += [f"• {t['name']} — {t.get('title', '')}", f"    {t.get('description', '')}",
                  "    " + tr("paramètres : {p}", p=params or "—"), ""]
    return "\n".join(lines)


class PreviewDialog(QDialog):
    """« Voir ce que l'assistant reçoit » : la liste exacte des outils, lisible ou en JSON brut."""

    def __init__(self, parent, data: dict):
        super().__init__(parent)
        self.setWindowTitle(tr("Ce que l'assistant reçoit"))
        self.resize(860, 640)
        lay = QVBoxLayout(self)
        head = QLabel("<b>" + preview_summary(data) + "</b>")
        head.setWordWrap(True)
        lay.addWidget(head)
        note = QLabel(tr("Réponses exactes du serveur MCP d'OpenToolbox à « initialize » et « tools/list », "
                         "calculées avec vos réglages actuels. Même chose en ligne de commande : "
                         "OpenToolbox --mcp-preview"))
        note.setWordWrap(True)
        note.setObjectName("Muted")
        lay.addWidget(note)
        tabs = QTabWidget()
        self.raw = json.dumps(data, ensure_ascii=False, indent=2)
        for title, text in ((tr("Lisible"), preview_text(data)), (tr("JSON brut"), self.raw)):
            ed = QPlainTextEdit(text)
            ed.setReadOnly(True)
            ed.setFont(mono_font())
            tabs.addTab(ed, title)
        lay.addWidget(tabs, 1)
        bb = QDialogButtonBox()
        cp = bb.addButton(tr("Copier le JSON"), QDialogButtonBox.ButtonRole.ActionRole)
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.raw))
        bb.addButton(tr("Fermer"), QDialogButtonBox.ButtonRole.RejectRole)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
