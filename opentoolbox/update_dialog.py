"""Fenêtre « Mises à jour » et vérification automatique (avec l'accord de l'utilisateur)."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTextBrowser, QVBoxLayout,
)

from . import updater
from .core import APP_NAME, APP_VERSION, Job, RunPanel
from .theme import prefs


def auto_enabled() -> bool | None:
    """True / False selon le choix de l'utilisateur ; None s'il n'a pas encore été demandé."""
    v = prefs().get("update/auto", "", str)
    return None if v == "" else v == "1"


def set_auto(on: bool) -> None:
    prefs().set("update/auto", "1" if on else "0")


def notes_markdown(rel: updater.Release) -> str:
    text = rel.notes.strip() or "_Pas de notes de version._"
    # liens « Full Changelog » de GitHub : inutiles ici
    return "\n".join(ln for ln in text.splitlines() if not ln.startswith("**Full Changelog**")).strip() or \
        "_Pas de notes de version._"


class UpdateDialog(QDialog):
    def __init__(self, parent=None, release: updater.Release | None = None):
        super().__init__(parent)
        self.setWindowTitle("Mises à jour")
        self.setMinimumWidth(560)
        self.release = release
        self.stage: Path | None = updater.pending_stage()
        lay = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self.notes.setMinimumHeight(180)
        self.notes.hide()
        lay.addWidget(self.notes, 1)
        self.panel = RunPanel("Rechercher", show_log=True)
        self.panel.open_btn.hide()
        self.panel.run_btn.clicked.connect(self.primary)
        lay.addWidget(self.panel)
        self.auto = QCheckBox("Vérifier automatiquement au démarrage (une fois par jour)")
        self.auto.setToolTip("Seule la liste des versions publiées sur GitHub est consultée : aucune donnée "
                             "personnelle ni aucun fichier n'est envoyé.")
        self.auto.setChecked(bool(auto_enabled()))
        self.auto.toggled.connect(set_auto)
        lay.addWidget(self.auto)
        row = QHBoxLayout()
        self.page_btn = QPushButton("Page des versions")
        self.page_btn.setProperty("flat", True)
        self.page_btn.clicked.connect(self.open_page)
        row.addWidget(self.page_btn)
        row.addStretch()
        bb = QDialogButtonBox()
        bb.addButton("Fermer", QDialogButtonBox.ButtonRole.RejectRole)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        lay.addLayout(row)
        self.refresh()

    # ------------------------------------------------------------------ état

    def refresh(self):
        reason = updater.can_self_update()
        r = self.release
        btn = self.panel.run_btn
        if self.stage is not None:
            v = self.stage.name.rsplit("-", 1)[-1]
            self.title.setText(f"<h3>Version {v} prête à être installée</h3>"
                               f"Vous utilisez la version {APP_VERSION}. {APP_NAME} va se fermer, se mettre à jour "
                               "puis se rouvrir (quelques secondes). Vos réglages et vos fichiers sont conservés.")
            btn.setText("Redémarrer et mettre à jour")
        elif r is None:
            self.title.setText(f"<h3>{APP_NAME} {APP_VERSION}</h3>Recherchez si une nouvelle version est disponible.")
            btn.setText("Rechercher")
        elif not r.newer:
            self.title.setText(f"<h3>✅ {APP_NAME} est à jour</h3>Version {APP_VERSION} "
                               f"(dernière publiée : {r.version}).")
            btn.setText("Rechercher à nouveau")
        else:
            size = (f" ({r.size / 1e6:.0f} Mo" + (", composants déjà installés réutilisés" if r.light else "") + ")"
                    if r.size else "")
            extra = f"<br><br>⚠️ Mise à jour intégrée impossible : {reason}" if reason else ""
            self.title.setText(f"<h3>⬆️ Nouvelle version : {r.version}</h3>Vous utilisez la version {APP_VERSION}. "
                               f"Le téléchargement{size} est vérifié avant l'installation ; vos réglages et vos "
                               f"fichiers sont conservés.{extra}")
            self.notes.setMarkdown(notes_markdown(r))
            self.notes.show()
            btn.setText("Télécharger et installer")
            btn.setEnabled(reason is None)
            return
        btn.setEnabled(True)

    def primary(self):
        if self.stage is not None:
            self.restart()
        elif self.release is not None and self.release.newer:
            self.download()
        else:
            self.check()

    def check(self):
        def done(rel):
            if isinstance(rel, updater.Release):
                self.release = rel
                prefs().set("update/last_check", time.time())
                self.refresh()

        self.panel.start(lambda job: updater.latest_release(), None, on_done=done)

    def download(self):
        rel = self.release
        assert rel is not None

        def done(stage):
            if isinstance(stage, Path):
                self.stage = stage
                self.refresh()
                if QMessageBox.question(self, "Mises à jour", f"La version {rel.version} est prête. Redémarrer "
                                        f"{APP_NAME} maintenant pour l'installer ?\n\n(Sinon, elle sera installée à "
                                        "la fermeture de l'application.)") == QMessageBox.StandardButton.Yes:
                    self.restart()

        self.panel.start(lambda job: updater.download_and_prepare(job, rel), None, on_done=done)

    def restart(self):
        main = self.parent()
        if main is not None and hasattr(main, "running_panels") and [p for p in main.running_panels()
                                                                        if p is not self.panel]:
            QMessageBox.warning(self, "Mises à jour", "Un traitement est en cours : attendez qu'il se termine "
                                "avant de redémarrer.")
            return
        assert self.stage is not None
        updater.launch_installer(self.stage, relaunch=True)
        if main is not None:
            main.update_launched = True
            self.accept()
            main.quit_app()

    def open_page(self):
        url = self.release.page if self.release else f"https://github.com/{updater.REPO}/releases"
        QDesktopServices.openUrl(QUrl(url))

    def reject(self):
        if self.panel.job and self.panel.job.isRunning():
            self.panel.cancel()
            self.panel.job.wait(5000)
        super().reject()


class AutoChecker(QObject):
    """Vérification discrète au démarrage ; émet found(release) si une nouvelle version existe."""

    found = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.job: Job | None = None

    def maybe_check(self):
        if auto_enabled() is not True or not _frozen():  # version de développement : git pull
            return
        last = prefs().get("update/last_check", 0.0, float)
        if time.time() - last < updater.CHECK_EVERY:
            return
        self.job = Job(lambda job: updater.latest_release(), self)
        self.job.succeeded.connect(self._done)
        self.job.start()

    def _done(self, rel):
        prefs().set("update/last_check", time.time())
        if isinstance(rel, updater.Release) and rel.newer and prefs().get("update/skip", "", str) != rel.version:
            self.found.emit(rel)


def _frozen() -> bool:
    import sys

    return bool(getattr(sys, "frozen", False))


def ask_consent(parent) -> None:
    """Une seule fois : demander si OpenToolbox peut vérifier les mises à jour tout seul."""
    if auto_enabled() is not None or not _frozen():
        return
    box = QMessageBox(parent)
    box.setWindowTitle("Mises à jour")
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(f"Voulez-vous qu'{APP_NAME} vérifie s'il existe une nouvelle version, une fois par jour au "
                "démarrage ?")
    box.setInformativeText("Seule la liste des versions publiées sur GitHub est consultée : aucun fichier ni aucune "
                           "donnée personnelle n'est envoyé. Rien n'est installé sans votre accord. Modifiable dans "
                           "Aide › Mises à jour.")
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.button(QMessageBox.StandardButton.Yes).setText("Oui, vérifier")
    box.button(QMessageBox.StandardButton.No).setText("Non merci")
    box.setWindowModality(Qt.WindowModality.WindowModal)
    set_auto(box.exec() == QMessageBox.StandardButton.Yes)
