"""Système et fichiers (v1.6) : nettoyer les fichiers temporaires, logiciels installés, tester une clé USB
(fausse capacité), santé des disques, mots de passe Wi-Fi enregistrés."""
from __future__ import annotations

import csv
import io
import json
import mmap
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...core import IS_MAC, IS_WINDOWS, Job, RunPanel, csv_safe, from_timestamp, Tool, ToolError, _popen_kwargs, error, header, human_size, page_problem, panel
from .. import register
from ...i18n import N_, tr

CAT_SYS = "Système"
CAT_FILES = "Fichiers"


# --------------------------------------------------------------------------- nettoyer les fichiers temporaires


@dataclass
class CleanTarget:
    key: str
    label: str
    dirs: list[Path]
    min_age_h: float = 0  # fichiers plus récents ignorés (peut-être encore utilisés)
    pattern: str = "*"
    default: bool = True
    files: list[Path] = field(default_factory=list)
    size: int = 0


def clean_targets() -> list[CleanTarget]:
    home = Path.home()
    t: list[CleanTarget] = []
    if IS_WINDOWS:
        local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local")
        roaming = Path(os.environ.get("APPDATA") or home / "AppData/Roaming")
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        t.append(CleanTarget("temp", tr("Fichiers temporaires de votre session"), [Path(tempfile.gettempdir())], 24))
        t.append(CleanTarget("wintemp", tr("Fichiers temporaires de Windows"), [windir / "Temp"], 24))
        browsers = []
        for base in ("Google/Chrome", "Microsoft/Edge", "BraveSoftware/Brave-Browser", "Vivaldi", "Chromium"):
            ud = local / base / "User Data"
            if ud.is_dir():
                for prof in ud.iterdir():
                    for c in ("Cache", "Code Cache", "GPUCache", "Service Worker/CacheStorage"):
                        if (prof / c).is_dir():
                            browsers.append(prof / c)
        ff = local / "Mozilla/Firefox/Profiles"
        if ff.is_dir():
            browsers += [p / "cache2" for p in ff.iterdir() if (p / "cache2").is_dir()]
        t.append(CleanTarget("browsers", tr("Caches des navigateurs (Chrome, Edge, Firefox…)"), browsers, 0))
        t.append(CleanTarget("thumbs", tr("Miniatures de l'Explorateur (recréées au besoin)"),
                             [local / "Microsoft/Windows/Explorer"], 0, "thumbcache_*.db"))
        t.append(CleanTarget("crash", tr("Rapports d'erreurs et vidages mémoire"),
                             [local / "CrashDumps", local / "Microsoft/Windows/WER",
                              Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft/Windows/WER"], 0))
        t.append(CleanTarget("recent", tr("Liste des documents récents (raccourcis)"),
                             [roaming / "Microsoft/Windows/Recent"], 0, "*.lnk", default=False))
    elif IS_MAC:
        lib = home / "Library"
        caches = lib / "Caches"
        browsers = [caches / n for n in ("Google/Chrome", "BraveSoftware", "Microsoft Edge", "com.operasoftware.Opera",
                                         "Vivaldi")]
        ff = caches / "Firefox/Profiles"
        if ff.is_dir():
            browsers += [d / "cache2" for d in ff.iterdir() if (d / "cache2").is_dir()]
        t.append(CleanTarget("temp", tr("Fichiers temporaires de votre session"), [Path(tempfile.gettempdir())], 24))
        t.append(CleanTarget("browsers", tr("Caches des navigateurs (Chrome, Firefox, Edge…)"), browsers, 0))
        t.append(CleanTarget("crash", tr("Rapports d'erreurs"), [lib / "Logs/DiagnosticReports"], 0))
        t.append(CleanTarget("apps", tr("Autres caches d'applications (~/Library/Caches)"), [caches], 0, default=False))
    else:
        cache = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache")
        t.append(CleanTarget("temp", tr("Fichiers temporaires (/tmp, les vôtres)"), [Path("/tmp"), Path("/var/tmp")], 24))  # noqa: S108 (nettoyage des dossiers temporaires du système)
        t.append(CleanTarget("browsers", tr("Caches des navigateurs"), [cache / n for n in (
            "google-chrome", "chromium", "mozilla", "BraveSoftware", "microsoft-edge", "vivaldi")], 0))
        t.append(CleanTarget("thumbs", tr("Miniatures"), [cache / "thumbnails"], 0))
        t.append(CleanTarget("apps", tr("Autres caches d'applications (~/.cache)"), [cache], 0, default=False))
    t.append(CleanTarget("otb", tr("Restes de traitements OpenToolbox interrompus"), [Path(tempfile.gettempdir())], 2,
                         "otb-*"))
    return t


def _real_dir(p: Path) -> bool:
    """Vrai dossier : ni lien symbolique ni jonction Windows (qui mèneraient hors du dossier à nettoyer)."""
    try:
        return p.is_dir() and not p.is_symlink() and not p.is_junction()
    except OSError:
        return False


def _walk_real(top: Path):
    """Fichiers d'un dossier, sans jamais entrer dans un lien symbolique ou une jonction."""
    for root, dirs, files in os.walk(top, onerror=lambda e: None):
        rp = Path(root)
        dirs[:] = [d for d in dirs if _real_dir(rp / d)]
        for f in files:
            yield rp / f


def scan_target(t: CleanTarget, job=None) -> None:
    uid = os.getuid() if hasattr(os, "getuid") else None
    now = time.time()
    files, size = [], 0
    seen: set[Path] = set()
    for d in t.dirs:
        if not d.is_dir():
            continue
        tops = d.glob(t.pattern) if t.pattern != "*" else d.iterdir()
        try:
            for top in tops:
                items = [top] if top.is_file() else _walk_real(top) if _real_dir(top) else []
                for f in items:
                    if job is not None:
                        job.check()
                    try:
                        if f in seen or f.is_symlink() or not f.is_file():
                            continue
                        st = f.stat()
                        if uid is not None and st.st_uid != uid:
                            continue  # sous Linux : jamais les fichiers des autres utilisateurs
                        if now - st.st_mtime < t.min_age_h * 3600:
                            continue
                    except OSError:
                        continue
                    seen.add(f)
                    files.append(f)
                    size += st.st_size
        except OSError:
            continue  # dossier protégé (Windows\Temp sans droits administrateur…)
    t.files, t.size = files, size


def delete_files(job, files: list[Path], roots: list[Path] = ()) -> tuple[int, int, int]:
    """(octets libérés, fichiers supprimés, fichiers ignorés car en cours d'utilisation ou protégés)."""
    freed = done = skipped = 0
    real_roots = [r.resolve() for r in roots]
    for i, f in enumerate(files):
        job.check()
        if i % 200 == 0:
            job.fraction(i / max(len(files), 1))
        try:
            # dernier contrôle : le fichier se trouve réellement dans un dossier à nettoyer (un dossier remplacé
            # par un lien entre l'analyse et le nettoyage ne doit rien faire supprimer ailleurs)
            if real_roots and not any(f.resolve().is_relative_to(r) for r in real_roots):
                skipped += 1
                continue
            n = f.stat().st_size
            f.unlink()
            freed += n
            done += 1
        except OSError:
            skipped += 1
    tops = {r.resolve() for r in roots}
    for f in files:  # dossiers vidés, sans jamais toucher aux dossiers nettoyés eux-mêmes ni au-dessus
        p = f.parent
        while tops and p.resolve() not in tops and any(t in p.resolve().parents for t in tops):
            try:
                p.rmdir()
            except OSError:
                break
            p = p.parent
    return freed, done, skipped


@register
class TempCleaner(Tool):
    id = "temp-cleaner"
    name = "Nettoyer les fichiers temporaires"
    category = CAT_SYS
    description = ("Libère de la place en supprimant fichiers temporaires, caches des navigateurs, miniatures et "
                   "rapports d'erreurs, après vous avoir montré ce qui sera effacé.")
    keywords = "nettoyer nettoyage temporaires cache espace disque libérer ccleaner tmp miniatures navigateur"

    def create_widget(self):
        return CleanerPage(self)


class CleanerPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Que nettoyer ?"))
        self.targets = clean_targets()
        self.checks: dict[str, tuple[QCheckBox, QLabel]] = {}
        for t in self.targets:
            row = QHBoxLayout()
            cb = QCheckBox(t.label)
            cb.setChecked(t.default)
            size = QLabel("—")
            size.setObjectName("Muted")
            row.addWidget(cb, 1)
            row.addWidget(size)
            bl.addLayout(row)
            self.checks[t.key] = (cb, size)
        note = QLabel(tr("Les fichiers récents (moins de 24 h) et ceux en cours d'utilisation sont laissés en place. "
                      "Fermez vos navigateurs pour vider entièrement leur cache."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        bl.addWidget(note)
        lay.addWidget(box)
        row = QHBoxLayout()
        self.scan_btn = QPushButton(tr("🔍  Analyser"))
        self.scan_btn.clicked.connect(self.scan)
        row.addWidget(self.scan_btn)
        row.addStretch()
        self.total = QLabel()
        self.total.setStyleSheet("font-weight:600")
        row.addWidget(self.total)
        lay.addLayout(row)
        self.panel = RunPanel(tr("Nettoyer"), show_log=True)
        self.panel.run_btn.clicked.connect(self.clean)
        self.panel.run_btn.setEnabled(False)
        self.panel.open_btn.hide()
        lay.addWidget(self.panel, 1)
        self.scanned = False

    def scan(self):
        targets = self.targets

        def work(job):
            for i, t in enumerate(targets):
                job.fraction(i / len(targets))
                scan_target(t, job)
            return []

        def done(_):
            for t in self.targets:
                self.checks[t.key][1].setText(tr("{human_size_size} · {len_files} fichier(s)", human_size_size=human_size(t.size), len_files=len(t.files)) if t.files else "vide")
            self.scanned = True
            self._update_total()
            self.panel.run_btn.setEnabled(True)

        for cb, _ in self.checks.values():
            cb.toggled.connect(self._update_total)
        self.panel.start(work, None, on_done=done)

    def _update_total(self, *_):
        if self.scanned:
            n = sum(t.size for t in self.targets if self.checks[t.key][0].isChecked())
            self.total.setText(tr("À libérer : {human_size_n}", human_size_n=human_size(n)))

    def clean(self):
        chosen = [t for t in self.targets if self.checks[t.key][0].isChecked() and t.files]
        if not chosen:
            error(self, tr("Rien à nettoyer : analysez d'abord, puis cochez au moins une catégorie non vide."))
            return
        total = sum(t.size for t in chosen)
        if QMessageBox.question(self, self.tool.name, tr("Supprimer définitivement {human_size_total} de fichiers temporaires ({sum} fichiers) ?", human_size_total=human_size(total), sum=sum(len(t.files) for t in chosen))) \
                != QMessageBox.StandardButton.Yes:
            return

        def work(job):
            freed = done = skipped = 0
            for i, t in enumerate(chosen):
                job.segment(i, len(chosen))
                f, d, s = delete_files(job, t.files, t.dirs)
                freed, done, skipped = freed + f, done + d, skipped + s
                job.log(tr("{label} : {human_size_f} libérés", label=t.label, human_size_f=human_size(f)) + (tr(" ({s} fichier(s) en cours d'utilisation, laissés)", s=s) if s else ""))
            job.log(tr("✔ Total : {human_size_freed} libérés, {done} fichier(s) supprimé(s).", human_size_freed=human_size(freed), done=done))
            return []

        self.panel.run_btn.setEnabled(False)
        self.scanned = False
        self.panel.start(work, None, on_done=lambda _: self.scan())


# --------------------------------------------------------------------------- logiciels installés


@dataclass
class App:
    name: str
    version: str = ""
    publisher: str = ""
    date: str = ""
    size: int = 0  # octets (estimation de l'installeur)
    uninstall: str = ""
    source: str = ""


def windows_apps() -> list[App]:
    import winreg

    out: dict[tuple[str, str], App] = {}
    roots = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", tr("Tous")),
             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall", tr("Tous (32 bits)")),
             (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "Vous")]
    for hive, path, src in roots:
        try:
            key = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    sub = winreg.OpenKey(key, winreg.EnumKey(key, i))
                except OSError:
                    continue
                with sub:
                    def val(n, default=""):
                        try:
                            return winreg.QueryValueEx(sub, n)[0]  # noqa: B023 (appelée dans la même itération)
                        except OSError:
                            return default
                    name = str(val("DisplayName")).strip()
                    if not name or val("SystemComponent", 0) == 1 or val("ParentKeyName") or val("ReleaseType") in (
                            "Update", "Hotfix", "Security Update"):
                        continue
                    d = str(val("InstallDate"))
                    date = f"{d[6:8]}/{d[4:6]}/{d[:4]}" if re.fullmatch(r"\d{8}", d) else ""
                    try:
                        size = int(val("EstimatedSize", 0) or 0) * 1024
                    except (TypeError, ValueError):
                        size = 0
                    app = App(name, str(val("DisplayVersion")), str(val("Publisher")), date, size,
                              # désinstalleur interactif : la version « silencieuse » supprimerait sans rien demander
                              str(val("UninstallString") or val("QuietUninstallString")), src)
                    out.setdefault((name.casefold(), app.version), app)
    return sorted(out.values(), key=lambda a: a.name.casefold())


def linux_apps() -> list[App]:
    apps: list[App] = []

    def run(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=60, **_popen_kwargs()).stdout
        except (OSError, subprocess.TimeoutExpired):
            return ""

    if shutil.which("dpkg-query"):
        for ln in run(["dpkg-query", "-W", "-f", "${Package}\t${Version}\t${Maintainer}\t${Installed-Size}\n"]).splitlines():
            p = ln.split("\t")
            if len(p) == 4:
                apps.append(App(p[0], p[1], p[2], "", int(p[3] or 0) * 1024, "", "deb"))
    elif shutil.which("rpm"):
        for ln in run(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}\t%{VENDOR}\t%{SIZE}\n"]).splitlines():
            p = ln.split("\t")
            if len(p) == 4:
                apps.append(App(p[0], p[1], p[2], "", int(p[3] or 0) if p[3].isdecimal() else 0, "", "rpm"))
    elif shutil.which("pacman"):
        for ln in run(["pacman", "-Q"]).splitlines():
            p = ln.split()
            if len(p) == 2:
                apps.append(App(p[0], p[1], "", "", 0, "", "pacman"))
    if shutil.which("flatpak"):
        for ln in run(["flatpak", "list", "--app", "--columns=name,version,origin,application"]).splitlines():
            p = ln.split("\t")
            if len(p) >= 4:
                apps.append(App(p[0], p[1], p[2], "", 0, f"flatpak uninstall {p[3]}", "flatpak"))
    if shutil.which("snap"):
        for ln in run(["snap", "list"]).splitlines()[1:]:
            p = ln.split()
            if len(p) >= 2:
                apps.append(App(p[0], p[1], p[4] if len(p) > 4 else "", "", 0, f"snap remove {p[0]}", "snap"))
    return sorted(apps, key=lambda a: a.name.casefold())


def mac_apps() -> list[App]:
    """Applications des dossiers Applications (celles de macOS lui-même, dans /System, ne sont pas listées)."""
    import plistlib

    apps = []
    for folder, src in ((Path("/Applications"), tr("Tous")), (Path("/Applications/Utilities"), tr("Tous")),
                        (Path.home() / "Applications", "Vous")):
        if not folder.is_dir():
            continue
        for app in sorted(folder.glob("*.app")):
            try:
                with open(app / "Contents/Info.plist", "rb") as fh:
                    info = plistlib.load(fh)
            except Exception:  # noqa: BLE001
                info = {}
            name = str(info.get("CFBundleDisplayName") or info.get("CFBundleName") or app.stem)
            bid = str(info.get("CFBundleIdentifier") or "")
            vendor = bid.split(".")[1].capitalize() if bid.count(".") >= 2 else ""
            try:
                date = from_timestamp(app.stat().st_mtime).strftime("%d/%m/%Y")
            except OSError:
                date = ""
            apps.append(App(name, str(info.get("CFBundleShortVersionString") or ""), vendor, date, 0, str(app), src))
    return sorted(apps, key=lambda a: a.name.casefold())


def installed_apps() -> list[App]:
    return windows_apps() if IS_WINDOWS else mac_apps() if IS_MAC else linux_apps()


def launch_uninstaller(cmd: str) -> None:
    """Lance le désinstalleur officiel du logiciel (il demande lui-même les droits administrateur si besoin)."""
    if IS_MAC:  # une application macOS se désinstalle en la mettant à la corbeille
        from PySide6.QtCore import QFile

        if not cmd.endswith(".app") or not QFile.moveToTrash(cmd):
            raise ToolError(tr("impossible de la mettre à la corbeille : faites-la glisser dans la corbeille depuis le "
                            "Finder (dossier Applications), macOS demandera votre mot de passe si besoin."))
        return
    if not IS_WINDOWS:
        raise ToolError(tr("sous Linux, utilisez votre gestionnaire de logiciels, ou en terminal : {v}", v=cmd or '(apt/dnf)'))
    import ctypes

    # « "C:\…\unins000.exe" /x », C:\Program Files\…\uninstall.exe /x (sans guillemets), MsiExec.exe /X{…}
    m = re.match(r'\s*"([^"]+)"\s*(.*)$', cmd) or re.match(r"\s*(.+?\.exe)(?:\s+(.*))?$", cmd, re.I) or \
        re.match(r"\s*(\S+)\s*(.*)$", cmd)
    if not m:
        raise ToolError(tr("commande de désinstallation introuvable."))
    exe, args = m.group(1), m.group(2) or ""
    if exe.lower() in ("msiexec", "msiexec.exe"):
        args = re.sub(r"(?i)^/I", "/X", args)  # certains logiciels déclarent « /I » (réparation) au lieu de « /X »
    r = ctypes.windll.shell32.ShellExecuteW(None, "open", exe, args or None, None, 1)  # type: ignore[attr-defined]
    if r <= 32:
        raise ToolError(tr("le désinstalleur n'a pas pu être lancé (code {r}).", r=r))


@register
class InstalledApps(Tool):
    id = "installed-apps"
    name = "Logiciels installés"
    category = CAT_SYS
    description = ("Liste les logiciels installés avec version, éditeur, date et taille ; exportez la liste ou "
                   "lancez la désinstallation d'un logiciel.")
    keywords = "logiciels installés programmes désinstaller inventaire liste applications version éditeur export"

    def create_widget(self):
        return AppsPage(self)


class AppsPage(QWidget):
    COLS = [N_("Nom"), "Version", N_("Éditeur"), N_("Installé le"), N_("Taille"), N_("Pour")]

    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Filtrer : nom ou éditeur…"))
        self.search.textChanged.connect(self.fill)
        self.count = QLabel()
        self.count.setObjectName("Muted")
        row.addWidget(self.search, 1)
        row.addWidget(self.count)
        lay.addLayout(row)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels([tr(c) for c in self.COLS])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, len(self.COLS)):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        for label, fn in ((tr("↻ Actualiser"), self.refresh), (tr("💾 Exporter (CSV)…"), self.export),
                          (tr("🗑 Désinstaller…"), self.uninstall)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.apps: list[App] = []
        self._loaded = False
        self.job: Job | None = None

    def showEvent(self, e):
        super().showEvent(e)
        if not self._loaded:
            self._loaded = True
            self.refresh()

    def refresh(self):
        if self.job is not None and self.job.isRunning():
            return

        def work(job):  # gestionnaires de paquets (dpkg, rpm, flatpak…) : hors du thread de l'interface
            try:
                return installed_apps()
            except Exception as e:  # noqa: BLE001
                raise ToolError(str(e)) from e

        if self.job is not None:
            self.job.deleteLater()  # le précédent est terminé
        self.job = Job(work, self)
        self.job.succeeded.connect(self.loaded)
        self.job.failed.connect(lambda e: page_problem(self, tr("Lecture impossible : {e}", e=e)))
        self.job.start()

    def loaded(self, apps):
        self.apps = apps
        page_problem(self)
        self.fill()

    def fill(self, *_):
        q = self.search.text().strip().casefold()
        rows = [a for a in self.apps if not q or q in a.name.casefold() or q in a.publisher.casefold()]
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for r, a in enumerate(rows):
            for c, v in enumerate((a.name, a.version, a.publisher, a.date, human_size(a.size) if a.size else "",
                                   a.source)):
                it = QTableWidgetItem(v)
                if c == 4:
                    it.setData(Qt.ItemDataRole.UserRole, a.size)
                if c == 0:
                    it.setData(Qt.ItemDataRole.UserRole, a)
                self.table.setItem(r, c, it)
        self.table.setSortingEnabled(True)
        total = sum(a.size for a in rows)
        self.count.setText(tr("{len_rows} logiciel(s)", len_rows=len(rows)) + (f" · {human_size(total)}" if total else ""))

    def selected(self) -> App | None:
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, tr("Exporter la liste"), str(Path.home() / tr("Logiciels installés.csv")),
                                           tr("CSV (*.csv)"))
        if not p:
            return
        with open(p, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow([tr(c) for c in self.COLS])
            for a in self.apps:
                w.writerow(csv_safe([a.name, a.version, a.publisher, a.date, a.size // 1024 or "", a.source]))
        self.count.setText(tr("Exporté : {name}", name=Path(p).name))

    def uninstall(self):
        a = self.selected()
        if a is None:
            error(self, tr("Sélectionnez d'abord un logiciel dans la liste."))
            return
        how = (tr("L'application sera mise à la corbeille (vous pourrez l'en sortir).") if IS_MAC else
               tr("C'est le programme de désinstallation du logiciel lui-même qui s'ouvre ; suivez ses instructions."))
        if QMessageBox.question(self, self.tool.name, tr("Désinstaller « {name} » ?\n\n{how}", name=a.name, how=how)) != \
                QMessageBox.StandardButton.Yes:
            return
        try:
            launch_uninstaller(a.uninstall)
        except ToolError as e:
            error(self, str(e))


# --------------------------------------------------------------------------- tester une clé USB


BLOCK = 1 << 20  # 1 Mio
FILE_BLOCKS = 1024  # fichiers de test de 1 Gio


def block_data(index: int) -> bytes:
    """Contenu unique et reproductible de chaque bloc (une fausse clé qui « boucle » renvoie un autre bloc)."""
    import numpy as np

    return np.random.Generator(np.random.PCG64(index)).integers(0, 2 ** 63, BLOCK // 8, dtype=np.int64).tobytes()


def removable_drives() -> list[tuple[str, str, int, int]]:
    """(point de montage, description, taille, libre) des supports amovibles."""
    import psutil

    out = []
    for p in psutil.disk_partitions(all=False):
        removable = ("removable" in p.opts if IS_WINDOWS else p.mountpoint.startswith("/Volumes/") if IS_MAC
                     else p.mountpoint.startswith(("/media/", "/run/media/", "/mnt/")))
        if not removable:
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
        except OSError:
            continue
        out.append((p.mountpoint, f"{p.mountpoint} ({p.fstype}, {human_size(u.total)}, {human_size(u.free)} libres)",
                    u.total, u.free))
    return out


class _UncachedReader:
    """Relit un fichier sans passer par le cache du système : sinon on vérifierait la mémoire, pas la clé."""

    def __init__(self, path: Path):
        self.path = path
        if IS_WINDOWS:
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
            k32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                     ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            self.k32 = k32
            # GENERIC_READ, partage lecture, OPEN_EXISTING, FILE_FLAG_NO_BUFFERING | FILE_FLAG_SEQUENTIAL_SCAN
            self.h = k32.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x20000000 | 0x08000000, None)
            if self.h in (None, ctypes.c_void_p(-1).value):
                raise OSError(ctypes.get_last_error(), "ouverture impossible", str(path))
            self.buf = mmap.mmap(-1, BLOCK)  # mémoire alignée sur une page, exigée sans cache
            self.addr = ctypes.addressof(ctypes.c_char.from_buffer(self.buf))
        else:
            self.f = open(path, "rb", buffering=0)
            if hasattr(os, "posix_fadvise"):
                os.posix_fadvise(self.f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            elif IS_MAC:  # lecture sans le cache de macOS
                import fcntl

                fcntl.fcntl(self.f.fileno(), getattr(fcntl, "F_NOCACHE", 48), 1)

    def read_block(self) -> bytes:
        if IS_WINDOWS:
            import ctypes
            from ctypes import wintypes

            n = wintypes.DWORD(0)
            if not self.k32.ReadFile(self.h, ctypes.c_void_p(self.addr), BLOCK, ctypes.byref(n), None):
                raise OSError(ctypes.get_last_error(), "lecture impossible", str(self.path))
            return bytes(self.buf[:n.value])
        return self.f.read(BLOCK)

    def close(self):
        if IS_WINDOWS:
            self.k32.CloseHandle(self.h)
            self.buf.close()
        else:
            self.f.close()


def usb_test(job, root: Path, size: int | None, keep: bool = False) -> dict:
    """Écrit des blocs uniques puis les relit : une clé contrefaite (capacité gonflée) perd ou mélange les données
    au-delà de sa vraie capacité. size=None : tout l'espace libre (test complet)."""
    free = shutil.disk_usage(root).free
    total_blocks = (min(size, free) if size else free) // BLOCK - 4  # petite marge pour le système de fichiers
    if total_blocks < 16:
        raise ToolError(tr("pas assez d'espace libre sur ce support pour le tester."))
    folder = Path(tempfile.mkdtemp(prefix="OpenToolbox-test-cle-", dir=root))  # jamais un dossier existant
    files: list[tuple[Path, int, int]] = []  # (fichier, premier bloc, nombre)
    t0 = time.monotonic()
    written = 0
    try:
        idx = 0
        while idx < total_blocks:
            n = min(FILE_BLOCKS, total_blocks - idx)
            f = folder / f"{len(files) + 1:04d}.bin"
            with open(f, "wb", buffering=0) as fh:
                for b in range(idx, idx + n):
                    job.check()
                    fh.write(block_data(b))
                    written += 1
                    if written % 16 == 0:
                        el = time.monotonic() - t0
                        job.fraction(written / total_blocks * 0.5)
                        if written % 512 == 0:
                            job.log(tr("écrit : {human_size} ({written:.1f} Mo/s)", human_size=human_size(written * BLOCK), written=written / max(el, 0.01)))
                fh.flush()
                os.fsync(fh.fileno())
            files.append((f, idx, n))
            idx += n
        w_speed = written / max(time.monotonic() - t0, 0.01)
        ok = bad = 0
        first_bad = None
        t1 = time.monotonic()
        for f, start, n in files:
            rd = _UncachedReader(f)
            try:
                for b in range(start, start + n):
                    job.check()
                    data = rd.read_block()
                    if data == block_data(b):
                        ok += 1
                    else:
                        bad += 1
                        if first_bad is None:
                            first_bad = b
                    done = ok + bad
                    if done % 16 == 0:
                        job.fraction(0.5 + done / total_blocks * 0.5)
            finally:
                rd.close()
        r_speed = (ok + bad) / max(time.monotonic() - t1, 0.01)
    finally:
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)
    return {"tested": written * BLOCK, "ok": ok * BLOCK, "bad": bad * BLOCK, "first_bad": first_bad,
            "write": w_speed, "read": r_speed}


@register
class UsbCheck(Tool):
    id = "usb-check"
    name = "Tester une clé USB ou carte SD"
    category = CAT_FILES
    description = ("Détecte les clés et cartes mémoire contrefaites (« 2 To » qui n'en font que 32) et les zones "
                   "défectueuses : écrit puis relit l'espace libre, sans toucher aux fichiers présents.")
    keywords = "clé usb carte sd fausse contrefaite capacité h2testw f3 tester vérifier vitesse défectueuse"

    def create_widget(self):
        return UsbPage(self)


class UsbPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Support à tester"))
        row = QHBoxLayout()
        self.drive = QComboBox()
        rf = QPushButton("↻")
        rf.setToolTip(tr("Actualiser la liste"))
        rf.clicked.connect(self.refresh)
        row.addWidget(self.drive, 1)
        row.addWidget(rf)
        bl.addLayout(row)
        self.mode = QComboBox()
        self.mode.addItem(tr("Rapide : 4 Go (quelques minutes)"), 4 << 30)
        self.mode.addItem(tr("Moyen : 16 Go"), 16 << 30)
        self.mode.addItem(tr("Complet : tout l'espace libre (recommandé pour une clé neuve, peut être long)"), 0)
        bl.addWidget(self.mode)
        note = QLabel(tr("Seuls les supports amovibles sont proposés. Les fichiers déjà présents ne sont pas modifiés ; "
                      "le test écrit dans un dossier temporaire supprimé à la fin. Une fausse clé ne peut être "
                      "démasquée qu'en remplissant au-delà de sa vraie capacité : préférez le test complet."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        bl.addWidget(note)
        lay.addWidget(box)
        self.panel = RunPanel(tr("Tester"), show_log=True)
        self.panel.run_btn.clicked.connect(self.run)
        self.panel.open_btn.hide()
        lay.addWidget(self.panel, 1)
        self.refresh()

    def refresh(self):
        self.drive.clear()
        for mp, desc, _total, _free in removable_drives():
            self.drive.addItem(desc, mp)
        if not self.drive.count():
            self.drive.addItem(tr("Aucune clé USB ni carte mémoire détectée"), None)

    def run(self):
        root = self.drive.currentData()
        if not root:
            error(self, tr("Branchez une clé USB ou une carte mémoire, puis cliquez sur ↻."))
            return
        size = self.mode.currentData() or None

        def work(job):
            r = usb_test(job, Path(root), size)
            gb = 1 << 30
            job.log(tr("Testé : {tested:.2f} Go — écriture {write:.1f} Mo/s, lecture {read:.1f} Mo/s", tested=r['tested'] / gb, write=r['write'], read=r['read']))
            if r["bad"]:
                job.log(tr("✖ {bad:.2f} Go de données PERDUES ou corrompues (à partir de {v:.2f} Go). Ce support est contrefait ou défectueux : sa capacité réelle est d'environ {v:.1f} Go. Ne lui confiez pas de données.", bad=r['bad'] / gb, v=(r['first_bad'] or 0) / 1024))
                raise ToolError(tr("support défaillant : {bad:.2f} Go illisibles sur {tested:.2f} Go.", bad=r['bad'] / gb, tested=r['tested'] / gb))
            job.log(tr("✔ Aucune erreur : les {tested:.2f} Go écrits ont été relus à l'identique.", tested=r['tested'] / gb))
            return []

        self.panel.start(work, None)


# --------------------------------------------------------------------------- santé des disques


def windows_disk_health() -> list[str]:
    ps = ("$ErrorActionPreference='SilentlyContinue';"
          "Get-PhysicalDisk | ForEach-Object { $r = $_ | Get-StorageReliabilityCounter; [pscustomobject]@{"
          "Name=$_.FriendlyName; Media=[string]$_.MediaType; Bus=[string]$_.BusType; Size=$_.Size; "
          "Health=[string]$_.HealthStatus; Status=[string]($_.OperationalStatus -join ','); "
          "Temp=$r.Temperature; TempMax=$r.TemperatureMax; Wear=$r.Wear; Hours=$r.PowerOnHours; "
          "ReadErr=$r.ReadErrorsUncorrected; WriteErr=$r.WriteErrorsUncorrected; Starts=$r.StartStopCycleCount } } "
          "| ConvertTo-Json -Depth 3")
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    p = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=90, **_popen_kwargs())
    try:
        data = json.loads(p.stdout or "[]")
    except ValueError:
        raise ToolError(tr("lecture de l'état des disques impossible."))
    if isinstance(data, dict):
        data = [data]
    health = {"Healthy": tr("✔ Bon état"), "Warning": tr("⚠ À surveiller"), "Unhealthy": tr("✖ DÉFAILLANT")}
    lines = []
    for d in data:
        lines.append(f"■ {d.get('Name') or 'Disque'} — {d.get('Media') or '?'} ({d.get('Bus') or '?'}), "
                     f"{human_size(d.get('Size') or 0)}")
        lines.append(tr("  État : {get}", get=health.get(d.get('Health'), d.get('Health') or '?')))
        details = []
        if d.get("Temp"):
            details.append(tr("température {Temp} °C", Temp=d['Temp']) + (f" (max {d['TempMax']} °C)" if d.get("TempMax") else ""))
        if d.get("Wear") is not None and d.get("Media") == "SSD":
            details.append(f"usure {d['Wear']} %")
        if d.get("Hours"):
            details.append(tr("{Hours} h de fonctionnement (≈ {Hours2:.1f} an(s))", Hours=d['Hours'], Hours2=d['Hours'] / 24 / 365))
        for k, lab in (("ReadErr", tr("erreurs de lecture")), ("WriteErr", tr("erreurs d'écriture"))):
            if d.get(k):
                details.append(tr("⚠ {d} {lab} non corrigées", d=d[k], lab=lab))
        if details:
            lines.append("  " + ", ".join(details))
        elif d.get("Health") == "Healthy":
            lines.append(tr("  (compteurs détaillés : relancez OpenToolbox en administrateur pour les voir)"))
    return lines


def smartctl_health() -> list[str]:
    from ...core import find_exe

    exe = find_exe("smartctl")
    if not exe:
        return []
    lines = []
    scan = subprocess.run([exe, "--scan-open", "-j"], capture_output=True, text=True, errors="replace", timeout=30, **_popen_kwargs())
    try:
        devs = json.loads(scan.stdout).get("devices", [])
    except ValueError:
        return []
    for d in devs:
        p = subprocess.run([exe, "-a", "-j", d["name"]], capture_output=True, text=True, errors="replace", timeout=60, **_popen_kwargs())
        try:
            j = json.loads(p.stdout)
        except ValueError:
            continue
        ok = (j.get("smart_status") or {}).get("passed")
        lines.append(f"■ {j.get('model_name', d['name'])} ({d['name']})")
        lines.append(tr("  Autotest SMART : {v}", v=tr("✔ réussi") if ok else tr("✖ ÉCHEC") if ok is False else tr("inconnu")))
        info = []
        if (t := (j.get("temperature") or {}).get("current")) is not None:
            info.append(tr("température {t} °C", t=t))
        if (h := (j.get("power_on_time") or {}).get("hours")) is not None:
            info.append(tr("{h} h de fonctionnement", h=h))
        nv = j.get("nvme_smart_health_information_log") or {}
        if "percentage_used" in nv:
            info.append(f"usure {nv['percentage_used']} %")
        for a in (j.get("ata_smart_attributes") or {}).get("table", []):
            if a.get("id") in (5, 197, 198) and (a.get("raw") or {}).get("value"):
                info.append(f"⚠ {a['name']} = {a['raw']['value']}")
        if info:
            lines.append("  " + ", ".join(info))
    return lines


def mac_disk_health() -> list[str]:
    """État SMART des disques physiques selon macOS (diskutil) ; détails complets avec smartctl (Homebrew)."""
    import plistlib

    def plist(*args):
        out = subprocess.run(["/usr/sbin/diskutil", *args, "-plist"], capture_output=True, timeout=30).stdout
        return plistlib.loads(out) if out else {}

    state = {"Verified": tr("✔ Bon état"), "Failing": tr("✖ DÉFAILLANT"), "Not Supported": tr("non communiqué par ce disque")}
    lines = []
    for d in plist("list", "physical").get("WholeDisks", []):
        info = plist("info", d)
        kind = "SSD" if info.get("SolidState") else tr("disque dur")
        size = human_size(info.get("TotalSize") or info.get("Size") or 0)
        lines.append(f"■ {info.get('MediaName') or d} — {kind}, {size}{' (interne)' if info.get('Internal') else ' (externe)'}")
        lines.append(tr("  État SMART : {get}", get=state.get(info.get('SMARTStatus'), info.get('SMARTStatus') or '?')))
    if lines:
        lines.append(tr("Détails (usure, température, heures) : installez smartmontools (brew install smartmontools)."))
    return lines or [tr("Aucun disque physique trouvé.")]


def disk_health() -> list[str]:
    lines = smartctl_health()
    if lines:
        return lines
    if IS_WINDOWS:
        return windows_disk_health()
    if IS_MAC:
        return mac_disk_health()
    raise ToolError(tr("installez « smartmontools » (sudo apt install smartmontools) ; la lecture SMART demande les "
                    "droits administrateur (lancez « sudo smartctl -a /dev/sda » en terminal)."))


@register
class DiskHealth(Tool):
    id = "disk-health"
    name = "Santé des disques (SMART)"
    category = CAT_SYS
    description = ("Indique si vos disques durs et SSD sont en bon état : alertes SMART, usure, température, heures "
                   "de fonctionnement et erreurs, pour anticiper une panne.")
    keywords = "smart santé disque dur ssd nvme usure panne température crystaldiskinfo état heures erreurs"

    def create_widget(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(header(self))
        rp = RunPanel(tr("Analyser"), show_log=True)
        rp.open_btn.hide()

        def work(job):
            for ln in disk_health():
                job.log(ln)
            return []

        rp.run_btn.clicked.connect(lambda: rp.start(work, None))
        lay.addWidget(rp, 1)
        return page


# --------------------------------------------------------------------------- mots de passe Wi-Fi


def wifi_profiles() -> list[tuple[str, str, str]]:
    """[(nom du réseau, sécurité, mot de passe)] des réseaux enregistrés sur cet ordinateur."""
    if IS_WINDOWS:
        import xml.etree.ElementTree as ET

        exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/netsh.exe"
        out = []
        with tempfile.TemporaryDirectory(prefix="otb-wifi-") as tmp:
            # export XML : indépendant de la langue de Windows (contrairement à « show profile »)
            subprocess.run([str(exe), "wlan", "export", "profile", "key=clear", f"folder={tmp}"],
                           capture_output=True, timeout=30, **_popen_kwargs())
            for f in sorted(Path(tmp).glob("*.xml")):
                try:
                    root = ET.parse(f).getroot()  # noqa: S314 (XML écrit par netsh)
                except ET.ParseError:
                    continue
                ns = {"w": root.tag.split("}")[0].strip("{")}
                name = root.findtext("w:SSIDConfig/w:SSID/w:name", "", ns) or root.findtext("w:name", "", ns)
                auth = root.findtext(".//w:authEncryption/w:authentication", "", ns)
                key = root.findtext(".//w:sharedKey/w:keyMaterial", "", ns)
                out.append((name, auth, key))
        return out
    if IS_MAC:
        return mac_wifi_networks()
    if not shutil.which("nmcli"):
        raise ToolError(tr("NetworkManager (nmcli) introuvable."))
    run = lambda *a: subprocess.run(["nmcli", *a], capture_output=True, text=True, errors="replace", timeout=30,  # noqa: E731
                                    **_popen_kwargs()).stdout
    out = []
    for ln in run("-t", "-f", "NAME,TYPE", "connection", "show").splitlines():
        name, _, typ = ln.rpartition(":")
        if typ != "802-11-wireless":
            continue
        name = name.replace("\\:", ":")
        vals = run("-s", "-g", "802-11-wireless.ssid,802-11-wireless-security.key-mgmt,"
                         "802-11-wireless-security.psk", "connection", "show", "id", name).splitlines()
        vals += ["", "", ""]
        out.append((vals[0] or name, vals[1], vals[2]))
    return out


def mac_wifi_networks() -> list[tuple[str, str, str]]:
    """Réseaux enregistrés (mot de passe lu à la demande : macOS demande alors votre accord, réseau par réseau)."""
    ports = subprocess.run(["/usr/sbin/networksetup", "-listallhardwareports"], capture_output=True, text=True, errors="replace",
                           timeout=15).stdout
    dev = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\s*\nDevice: (\S+)", ports)
    if not dev:
        raise ToolError(tr("aucune interface Wi-Fi trouvée."))
    out = subprocess.run(["/usr/sbin/networksetup", "-listpreferredwirelessnetworks", dev.group(1)],
                         capture_output=True, text=True, errors="replace", timeout=15).stdout
    return [(ln.strip(), "", "") for ln in out.splitlines()[1:] if ln.strip()]


def mac_wifi_password(ssid: str) -> str:
    """Mot de passe d'un réseau, depuis le trousseau : macOS affiche sa propre demande d'autorisation."""
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-D", "AirPort network password", "-a", ssid,
                        "-w"], capture_output=True, text=True, errors="replace", timeout=120)
    return r.stdout.strip()


def wifi_qr(ssid: str, auth: str, password: str) -> QPixmap:
    import qrcode

    def esc(s):
        return re.sub(r'([\\;,:"])', r"\\\1", s)

    kind = "nopass" if not password else "WEP" if auth.upper() == "WEP" else "WPA"
    img = qrcode.make(f"WIFI:T:{kind};S:{esc(ssid)};P:{esc(password)};;", box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    pm = QPixmap()
    pm.loadFromData(buf.getvalue())
    return pm


@register
class WifiPasswords(Tool):
    id = "wifi-passwords"
    name = "Mots de passe Wi-Fi enregistrés"
    category = CAT_SYS
    description = ("Retrouve le mot de passe des réseaux Wi-Fi déjà enregistrés sur cet ordinateur, et le partage "
                   "par QR code à scanner avec un téléphone.")
    keywords = "wifi wi-fi mot de passe clé réseau oublié retrouver qr code partager box invité wpa"

    def create_widget(self):
        return WifiPage(self)


class WifiPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        body = QHBoxLayout()
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Réseau"), tr("Sécurité"), tr("Mot de passe")])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.currentCellChanged.connect(self.show_qr)
        body.addWidget(self.table, 2)
        side, sl = panel(tr("Partager"))
        self.qr = QLabel(tr("Sélectionnez un réseau"))
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr.setMinimumSize(240, 240)
        sl.addWidget(self.qr)
        cap = QLabel(tr("Scannez avec l'appareil photo d'un téléphone pour se connecter sans taper le mot de passe."))
        cap.setWordWrap(True)
        cap.setObjectName("Muted")
        sl.addWidget(cap)
        sl.addStretch()
        body.addWidget(side, 1)
        lay.addLayout(body, 1)
        row = QHBoxLayout()
        self.reveal = QCheckBox(tr("Afficher les mots de passe"))
        self.reveal.toggled.connect(self.fill)
        copy = QPushButton(tr("📋 Copier le mot de passe"))
        copy.clicked.connect(self.copy)
        refresh = QPushButton(tr("↻ Actualiser"))
        refresh.clicked.connect(self.load)
        row.addWidget(self.reveal)
        row.addStretch()
        row.addWidget(copy)
        row.addWidget(refresh)
        lay.addLayout(row)
        self.items: list[tuple[str, str, str]] = []
        self._loaded = False
        self.job: Job | None = None

    def showEvent(self, e):
        super().showEvent(e)
        if not self._loaded:
            self._loaded = True
            self.load()

    def load(self):
        if self.job is not None and self.job.isRunning():
            return

        def work(job):  # netsh / nmcli (un appel par réseau) : hors du thread de l'interface
            try:
                return wifi_profiles()
            except (OSError, subprocess.SubprocessError) as e:
                raise ToolError(str(e)) from e

        if self.job is not None:
            self.job.deleteLater()  # le précédent est terminé
        self.job = Job(work, self)
        self.job.succeeded.connect(self.loaded)
        self.job.failed.connect(lambda e: page_problem(self, tr("Lecture impossible : {e}", e=e)))
        self.job.start()

    def loaded(self, items):
        self.items = items
        page_problem(self)
        self.fill()

    def fill(self, *_):
        self.table.setRowCount(len(self.items))
        for r, (ssid, auth, key) in enumerate(self.items):
            shown = key if self.reveal.isChecked() else ("•" * 10 if key else tr("(aucun / non lisible)"))
            for c, v in enumerate((ssid, auth, shown)):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def current(self, ask: bool = False):
        r = self.table.currentRow()
        if not 0 <= r < len(self.items):
            return None
        ssid, auth, key = self.items[r]
        if IS_MAC and not key and (ask or self.reveal.isChecked()):
            key = mac_wifi_password(ssid)  # sur demande seulement : macOS demande l'accord de l'utilisateur
            if key:
                self.items[r] = (ssid, auth, key)
                self.fill()
        return self.items[r]

    def show_qr(self, *_):
        it = self.current()
        if it and IS_MAC and not it[2]:  # sinon le QR code annoncerait un réseau sans mot de passe
            self.qr.setText(tr("Cochez « Afficher les mots de passe »\n(macOS demande votre accord)"))
        elif it:
            self.qr.setPixmap(wifi_qr(*it).scaled(240, 240, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.FastTransformation))

    def copy(self):
        it = self.current(ask=True)
        if it and it[2]:
            from ...core import copy_text

            copy_text(it[2], secret=True)
