"""Système (v1.5) : programmes lancés au démarrage de la session."""
from __future__ import annotations

import os
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QFile, Qt
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...core import IS_MAC, IS_WINDOWS, Tool, ToolError, error, header, page_problem, panel, reveal, safe_name, unique_path
from .. import register
from ...i18n import tr

CAT = "Système"


@dataclass
class StartupEntry:
    name: str
    command: str
    enabled: bool
    source: str          # libellé affiché
    editable: bool       # activer / désactiver possible
    removable: bool      # supprimable (entrée de l'utilisateur)
    key: str             # identifiant interne (chemin du .desktop, nom de valeur du registre…)
    kind: str            # xdg-user, xdg-system, reg-user, reg-machine, folder


# --------------------------------------------------------------------------- Linux (XDG autostart)


def xdg_user_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart"


def xdg_system_dirs() -> list[Path]:
    dirs = os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg"
    return [Path(d) / "autostart" for d in dirs.split(":") if d]


def read_desktop(p: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    section = None
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("["):
                section = line
                continue
            if section == "[Desktop Entry]" and "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                vals.setdefault(k.strip(), v.strip())
    except OSError:
        pass
    return vals


def set_desktop_key(p: Path, key: str, value: str) -> None:
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    out, section, done = [], None, False
    for line in lines:
        s = line.strip()
        if s.startswith("["):
            if section == "[Desktop Entry]" and not done:
                out.append(f"{key}={value}")
                done = True
            section = s
        elif section == "[Desktop Entry]" and s.split("=", 1)[0].strip() == key:
            if not done:
                out.append(f"{key}={value}")
                done = True
            continue
        out.append(line)
    if not done:
        out.append(f"{key}={value}")
    p.write_text("\n".join(out) + "\n", encoding="utf-8")


def _desktop_enabled(v: dict) -> bool:
    return v.get("Hidden", "false").lower() != "true" and v.get("X-GNOME-Autostart-enabled", "true").lower() != "false"


def _desktop_name(v: dict, p: Path) -> str:
    lang = (os.environ.get("LANG") or "fr")[:2]
    return v.get(f"Name[{lang}]") or v.get("Name") or p.stem


def linux_entries() -> list[StartupEntry]:
    res: dict[str, StartupEntry] = {}
    for d in reversed(xdg_system_dirs()):
        for p in sorted(d.glob("*.desktop")):
            v = read_desktop(p)
            if v.get("Type", "Application") != "Application":
                continue
            res[p.name] = StartupEntry(_desktop_name(v, p), v.get("Exec", ""), _desktop_enabled(v), tr("Système"), True,
                                       False, str(p), "xdg-system")
    for p in sorted(xdg_user_dir().glob("*.desktop")):
        v = read_desktop(p)
        sys_entry = res.get(p.name)
        if sys_entry:  # copie utilisateur qui remplace une entrée système (souvent pour la désactiver)
            res[p.name] = StartupEntry(_desktop_name(v, p), v.get("Exec", "") or sys_entry.command, _desktop_enabled(v),
                                       tr("Système (réglé pour vous)"), True, False, str(p), "xdg-user")
        else:
            res[p.name] = StartupEntry(_desktop_name(v, p), v.get("Exec", ""), _desktop_enabled(v), "Vous", True, True,
                                       str(p), "xdg-user")
    return sorted(res.values(), key=lambda e: e.name.casefold())


def linux_toggle(e: StartupEntry, on: bool) -> None:
    p = Path(e.key)
    if e.kind == "xdg-system":  # on ne touche pas au fichier système : copie dans le dossier de l'utilisateur
        xdg_user_dir().mkdir(parents=True, exist_ok=True)
        dest = xdg_user_dir() / p.name
        shutil.copyfile(p, dest)
        p = dest
    set_desktop_key(p, "Hidden", "false" if on else "true")
    set_desktop_key(p, "X-GNOME-Autostart-enabled", "true" if on else "false")


def linux_add(name: str, command: str) -> Path:
    xdg_user_dir().mkdir(parents=True, exist_ok=True)
    dest = unique_path(xdg_user_dir() / f"{safe_name(name).replace(' ', '-').lower()}.desktop")
    dest.write_text(tr("[Desktop Entry]\nType=Application\nName={name}\nExec={command}\nX-GNOME-Autostart-enabled=true\nHidden=false\nComment=Ajouté avec OpenToolbox\n", name=name, command=command), encoding="utf-8")
    return dest


# --------------------------------------------------------------------------- Windows (registre + dossier Démarrage)

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"


def startup_folder() -> Path:
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _approved(root, sub: str, name: str) -> bool:
    """Le Gestionnaire des tâches note l'état dans StartupApproved : 1er octet pair = activé, impair = désactivé."""
    import winreg

    try:
        with winreg.OpenKey(root, f"{APPROVED}\\{sub}") as k:
            data, _ = winreg.QueryValueEx(k, name)
            return not (bytes(data)[:1] and bytes(data)[0] & 1)
    except OSError:
        return True


def windows_entries() -> list[StartupEntry]:
    import winreg

    res = []
    for root, label, kind in ((winreg.HKEY_CURRENT_USER, "Vous", "reg-user"),
                              (winreg.HKEY_LOCAL_MACHINE, tr("Tous les utilisateurs"), "reg-machine")):
        try:
            with winreg.OpenKey(root, RUN) as k:
                i = 0
                while True:
                    try:
                        name, cmd, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    res.append(StartupEntry(name, str(cmd), _approved(root, "Run", name), label, kind == "reg-user",
                                            kind == "reg-user", name, kind))
        except OSError:
            pass
    folder = startup_folder()
    if folder.is_dir():
        for p in sorted(folder.iterdir()):
            if p.name.lower() == "desktop.ini":
                continue
            res.append(StartupEntry(p.stem, str(p), _approved(winreg.HKEY_CURRENT_USER, "StartupFolder", p.name),
                                    tr("Dossier Démarrage"), True, True, str(p), "folder"))
    return sorted(res, key=lambda e: e.name.casefold())


def windows_toggle(e: StartupEntry, on: bool) -> None:
    import winreg

    sub, name = ("StartupFolder", Path(e.key).name) if e.kind == "folder" else ("Run", e.key)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{APPROVED}\\{sub}") as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, bytes([2 if on else 3]) + bytes(11))


def windows_add(name: str, command: str) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, command)


def windows_remove(e: StartupEntry) -> None:
    import winreg

    if e.kind == "reg-user":
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, e.key)
    elif e.kind == "folder":
        if not QFile.moveToTrash(e.key):
            raise ToolError(tr("impossible de mettre le raccourci à la corbeille : il n'a pas été supprimé."))


# --------------------------------------------------------------------------- macOS (LaunchAgents)


def mac_user_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def _launchctl(*args: str) -> str:
    import subprocess

    return subprocess.run(["/bin/launchctl", *args], capture_output=True, text=True, errors="replace", timeout=10).stdout


def mac_entries() -> list[StartupEntry]:
    import plistlib
    import re

    domain = f"gui/{os.getuid()}"
    disabled = {m.group(1) for m in re.finditer(r'"([^"]+)"\s*=>\s*(?:disabled|true)', _launchctl("print-disabled",
                                                                                                    domain))}
    res = []
    for folder, label, kind in ((mac_user_dir(), "Vous", "la-user"), (Path("/Library/LaunchAgents"),
                                                                       tr("Tous les utilisateurs"), "la-system")):
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.plist")):
            try:
                with open(f, "rb") as fh:
                    d = plistlib.load(fh)
            except Exception:  # noqa: BLE001 — affiché quand même : un élément de démarrage ne doit pas être caché
                res.append(StartupEntry(f.stem, tr("(fichier illisible : ouvrez-le pour vérifier ce qu'il lance)"), True,
                                        label, False, False, str(f), kind))
                continue
            lab = str(d.get("Label") or f.stem)
            args = d.get("ProgramArguments") or [d.get("Program", "")]
            on = not d.get("Disabled", False) and lab not in disabled
            res.append(StartupEntry(lab, shlex.join(str(a) for a in args), on, label, kind == "la-user",
                                    kind == "la-user", str(f), kind))
    return sorted(res, key=lambda e: e.name.casefold())


def mac_toggle(e: StartupEntry, on: bool) -> None:
    """« launchctl enable / disable » : réglage persistant, réversible, sans toucher au fichier."""
    _launchctl("enable" if on else "disable", f"gui/{os.getuid()}/{e.name}")


def mac_add(name: str, path: str) -> Path:
    import plistlib
    import re

    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower() or "programme"
    label = f"fr.opentoolbox.demarrage.{slug}"
    args = ["/usr/bin/open", "-a", path] if path.endswith(".app") else [path]
    dest = mac_user_dir() / f"{label}.plist"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as fh:
        plistlib.dump({"Label": label, "ProgramArguments": args, "RunAtLoad": True}, fh)
    return dest


# --------------------------------------------------------------------------- interface


def entries() -> list[StartupEntry]:
    return windows_entries() if IS_WINDOWS else mac_entries() if IS_MAC else linux_entries()


@register
class StartupPrograms(Tool):
    id = "startup"
    name = "Programmes au démarrage"
    category = CAT
    description = ("Liste les programmes lancés à l'ouverture de session, les active ou désactive en un clic, en "
                   "ajoute ou en retire : démarrage plus rapide.")
    keywords = "démarrage startup autostart ouverture session lancement automatique accélérer boot programmes"

    def create_widget(self):
        return StartupPage(self)


class StartupPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Lancés à l'ouverture de session"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Actif"), tr("Programme"), tr("Commande"), tr("Origine")])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(1, 220)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        bl.addWidget(self.table, 1)
        lay.addWidget(box, 1)
        row = QHBoxLayout()
        for label, fn in ((tr("＋ Ajouter un programme…"), self.add), (tr("Retirer"), self.remove),
                          (tr("📂 Ouvrir le dossier"), self.open_folder), (tr("↻ Actualiser"), self.refresh)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        note = QLabel(tr("Les changements prennent effet à la prochaine ouverture de session. Désactiver ne supprime "
                      "rien : vous pouvez réactiver à tout moment.") + (
                          tr(" Les entrées « Tous les utilisateurs » se modifient en administrateur.") if IS_WINDOWS else ""))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.items: list[StartupEntry] = []

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def refresh(self):
        try:
            self.items = entries()
            page_problem(self)
        except Exception as e:  # noqa: BLE001
            page_problem(self, tr("Lecture impossible : {e}", e=e))
            self.items = []
        self.table.setRowCount(len(self.items))
        for i, it in enumerate(self.items):
            cb = QCheckBox()
            cb.setChecked(it.enabled)
            cb.setEnabled(it.editable)
            cb.toggled.connect(lambda on, it=it: self.toggle(it, on))
            cell = QWidget()
            cl = QHBoxLayout(cell)
            cl.setContentsMargins(8, 0, 8, 0)
            cl.addWidget(cb, 0, Qt.AlignmentFlag.AlignCenter)
            self.table.setCellWidget(i, 0, cell)
            for c, txt in ((1, it.name), (2, it.command), (3, it.source)):
                item = QTableWidgetItem(txt)
                item.setToolTip(it.key if c == 3 else txt)
                self.table.setItem(i, c, item)
        if not self.items:
            self.table.setRowCount(0)

    def toggle(self, it: StartupEntry, on: bool):
        try:
            (windows_toggle if IS_WINDOWS else mac_toggle if IS_MAC else linux_toggle)(it, on)
        except Exception as e:  # noqa: BLE001
            error(self, tr("Modification impossible : {e}", e=e))
        self.refresh()

    def selected(self) -> StartupEntry | None:
        r = self.table.currentRow()
        return self.items[r] if 0 <= r < len(self.items) else None

    def add(self):
        flt = tr("Programmes (*.exe *.bat *.cmd *.lnk);;Tous les fichiers (*)") if IS_WINDOWS else tr("Tous les fichiers (*)")
        p, _ = QFileDialog.getOpenFileName(self, tr("Programme à lancer au démarrage"), "", flt)
        if not p:
            return
        name, ok = QInputDialog.getText(self, self.tool.name, tr("Nom affiché :"), text=Path(p).stem)
        if not ok or not name.strip():
            return
        try:
            if IS_WINDOWS:
                windows_add(name.strip(), f'"{p}"')
            elif IS_MAC:
                mac_add(name.strip(), p)
            else:
                linux_add(name.strip(), shlex.quote(p))
        except Exception as e:  # noqa: BLE001
            error(self, tr("Ajout impossible : {e}", e=e))
        self.refresh()

    def remove(self):
        it = self.selected()
        if not it:
            error(self, tr("Sélectionnez une ligne."))
            return
        if not it.removable:
            error(self, tr("Cette entrée appartient au système : désactivez-la plutôt (décochez « Actif »)."))
            return
        if QMessageBox.question(self, self.tool.name, tr("Retirer « {name} » du démarrage ?", name=it.name)) != \
                QMessageBox.StandardButton.Yes:
            return
        try:
            if IS_WINDOWS:
                windows_remove(it)
            elif not QFile.moveToTrash(it.key):
                raise ToolError(tr("impossible de mettre l'entrée à la corbeille : elle n'a pas été supprimée."))
        except Exception as e:  # noqa: BLE001
            error(self, tr("Suppression impossible : {e}", e=e))
        self.refresh()

    def open_folder(self):
        d = startup_folder() if IS_WINDOWS else mac_user_dir() if IS_MAC else xdg_user_dir()
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise ToolError(str(e))
        reveal(d / "x")
