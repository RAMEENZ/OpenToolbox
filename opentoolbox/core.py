"""Briques communes : outils, options, tâches en arrière-plan, widgets partagés."""
from __future__ import annotations

import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from PySide6.QtCore import QSize, QStandardPaths, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

APP_NAME = "OpenToolbox"
from . import __version__  # noqa: E402

APP_VERSION = __version__  # numéro de version : source unique dans opentoolbox/__init__.py
IS_WINDOWS = os.name == "nt"
IS_MAC = sys.platform == "darwin"


# --------------------------------------------------------------------------- erreurs


class ToolError(Exception):
    """Erreur destinée à l'utilisateur (message lisible, sans trace)."""


class Cancelled(Exception):
    pass


# --------------------------------------------------------------------------- chemins


def downloads_dir() -> Path:
    p = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    path = Path(p) if p else Path.home() / "Downloads"
    return path if path.exists() else Path.home()


_output_root: Path | None = None


def set_output_root(path: Path | None) -> None:
    global _output_root
    _output_root = path


def output_root() -> Path:
    return _output_root or downloads_dir() / APP_NAME


def safe_name(s: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", s).strip(" .")
    return s or "sans-nom"


def make_output_dir(tool_name: str) -> Path:
    stamp = datetime.date.today().isoformat()
    d = output_root() / f"{stamp} - {safe_name(tool_name)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def final_dir(p: Path) -> Path:
    """Emplacement définitif d'un chemin situé dans un dossier de travail de run_batch (sinon le chemin lui-même)."""
    p = Path(p)
    for anc in (p, *p.parents):
        if anc.name.startswith(STAGE_PREFIX):
            return anc.parent / p.relative_to(anc)
    return p


def unique_path(p: Path) -> Path:
    """Nom libre : ni dans le dossier de travail, ni à l'emplacement définitif où le résultat sera déplacé."""
    p = Path(p)

    def taken(c: Path) -> bool:
        return c.exists() or final_dir(c).exists()

    if not taken(p):
        return p
    i = 2
    while True:
        c = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not taken(c):
            return c
        i += 1


def reveal(path: Path | str) -> None:
    path = Path(path)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path if path.is_dir() else path.parent)))


def open_file(path: Path | str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def human_size(n: float) -> str:
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if abs(n) < 1024 or unit == "To":
            return f"{n:.0f} {unit}" if unit == "o" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} To"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def resources_dir() -> Path:
    """Composants livrés avec l'application (bin, tessdata, libreoffice, models) : à côté de l'exécutable, ou dans
    Contents/Resources de l'application macOS."""
    if IS_MAC and getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent / "Resources"
    return app_dir()


def bundle_root() -> Path:
    """Ce que la mise à jour remplace : le dossier de l'application, ou OpenToolbox.app sous macOS."""
    if IS_MAC and getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent.parent
    return app_dir()


# --------------------------------------------------------------------------- programmes externes

FFMPEG_HINT = (
    "FFmpeg est introuvable et n'a pas pu être installé automatiquement.\n"
    "Vérifiez la connexion Internet puis réessayez, ou installez-le depuis le menu Aide › Composants…"
)
LIBREOFFICE_HINT = (
    "Ce format a besoin de LibreOffice, qui n'est pas encore installé.\n"
    "Installez-le en un clic : menu Aide › Composants… (≈ 300 Mo, sans droits administrateur)."
)

_WINDOWS_EXTRA = {
    "soffice": [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ],
}
# une application lancée depuis le Finder ne reçoit pas le PATH du terminal (Homebrew, MacPorts)
_MAC_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin")
_MAC_EXTRA = {"soffice": ["/Applications/LibreOffice.app/Contents/MacOS/soffice"]}


def data_dir() -> Path:
    """Dossier de données de l'utilisateur (composants téléchargés, langues d'OCR). OPENTOOLBOX_DATA_DIR le remplace
    (construction et tests dans un dossier isolé)."""
    if os.environ.get("OPENTOOLBOX_DATA_DIR"):
        return Path(os.environ["OPENTOOLBOX_DATA_DIR"])
    if IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif IS_MAC:
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_NAME


def find_exe(name: str) -> str | None:
    exe = name + (".exe" if IS_WINDOWS else "")
    for d in (app_dir(), resources_dir() / "bin", data_dir() / "bin"):
        if (d / exe).is_file():
            return str(d / exe)
    w = shutil.which(name)
    if w:
        return w
    if name == "soffice":
        from .components import bundled_soffice

        if found := bundled_soffice():
            return found
    if IS_MAC:
        for p in [f"{d}/{name}" for d in _MAC_DIRS] + _MAC_EXTRA.get(name, []):
            if Path(p).is_file():
                return p
    if IS_WINDOWS:
        for p in _WINDOWS_EXTRA.get(name, []):
            if Path(p).is_file():
                return p
        if name in ("ffmpeg", "ffprobe"):
            # winget installe FFmpeg dans un dossier versionné
            base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
            for hit in base.glob(f"Gyan.FFmpeg*/**/bin/{exe}"):
                return str(hit)
    return None


_CURRENT = threading.local()


def current_job() -> "Job | None":
    return getattr(_CURRENT, "job", None)


def require_exe(name: str, hint: str) -> str:
    """Exécutable indispensable : installé automatiquement s'il est léger (FFmpeg, 7-Zip), sinon message clair."""
    from .components import ensure

    exe = ensure(name, current_job())
    if not exe:
        raise ToolError(hint)
    return exe


def child_env(env: dict | None = None) -> dict | None:
    """Environnement des programmes lancés : dans l'application compilée (Linux), PyInstaller fait pointer
    LD_LIBRARY_PATH vers ses propres bibliothèques (dont un libavutil de Qt) ; un FFmpeg du système les chargerait
    à tort (« undefined symbol »). On rend la valeur d'origine."""
    if IS_WINDOWS or not getattr(sys, "frozen", False):
        return env
    env = dict(os.environ if env is None else env)
    orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if orig:
        env["LD_LIBRARY_PATH"] = orig
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env


def headless_qt_env() -> None:
    """À appeler avant QApplication en mode sans fenêtre (serveur MCP, autotest). Sous Windows, la plateforme
    « offscreen » de Qt ne connaît aucune police : tout texte dessiné (numéros de page, filigranes…) sortirait en
    carrés vides. On lui donne le dossier des polices de Windows."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if IS_WINDOWS:
        os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"))


def headless_qt_fonts() -> None:
    """À appeler après QApplication : équivalences de polices (sans elles, « Helvetica » devient une police
    décorative au hasard en mode sans fenêtre sous Windows)."""
    if not IS_WINDOWS:
        return
    from PySide6.QtWidgets import QApplication

    for fam, subs in {"Helvetica": ["Arial"], "Arial": ["Segoe UI"], "Sans Serif": ["Segoe UI", "Arial"],
                      "sans-serif": ["Segoe UI", "Arial"], "Noto Sans": ["Segoe UI"], "DejaVu Sans": ["Segoe UI"],
                      "monospace": ["Consolas", "Courier New"], "DejaVu Sans Mono": ["Consolas"],
                      "Courier": ["Courier New"], "serif": ["Times New Roman"], "Times": ["Times New Roman"]}.items():
        QFont.insertSubstitutions(fam, subs)
    QApplication.setFont(QFont("Segoe UI", 9))


def _popen_kwargs(env: dict | None = None) -> dict:
    if IS_WINDOWS:
        return {"creationflags": subprocess.CREATE_NO_WINDOW, "env": env}
    return {"env": child_env(env)}


_FF_NOT_FILES = {"lavfi", "dshow", "gdigrab", "avfoundation", "x11grab", "pulse", "alsa", "v4l2", "openal"}


def ffmpeg_safe(cmd: list) -> list[str]:
    """FFmpeg / ffprobe sur des fichiers non fiables : chaque entrée ne peut ouvrir que des fichiers locaux.
    Sans cela, un faux .mp4 qui est en réalité une liste de lecture (HLS, concat…) pourrait faire lire d'autres
    fichiers ou ouvrir des connexions. Les sources générées (-f lavfi…) et l'entrée standard ne sont pas touchées."""
    cmd = [str(c) for c in cmd]
    name = Path(cmd[0]).stem.lower() if cmd else ""
    if name not in ("ffmpeg", "ffprobe") or "-protocol_whitelist" in cmd:
        return cmd
    if name == "ffprobe":  # une seule entrée, en argument final
        return [cmd[0], "-protocol_whitelist", "file", *cmd[1:]]
    out: list[str] = []
    fmt = ""
    for i, a in enumerate(cmd):
        if a == "-f" and i + 1 < len(cmd):
            fmt = cmd[i + 1]
        if a == "-i" and i + 1 < len(cmd):
            src = cmd[i + 1]
            if fmt not in _FF_NOT_FILES and src != "-" and not src.startswith(("pipe:", "fd:")):
                out += ["-protocol_whitelist", "file"]
            fmt = ""  # « -f » ne vaut que pour l'entrée qui le suit
        out.append(a)
    return out


# --------------------------------------------------------------------------- tâches


class Job(QThread):
    """Exécute fn(job) dans un thread ; fn peut appeler job.log / job.fraction / job.check."""

    logged = Signal(str)
    progressed = Signal(int)  # 0..1000
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[["Job"], Any], parent=None):
        super().__init__(parent)
        self.fn = fn
        self.cancelled = False
        self._proc: subprocess.Popen | None = None
        self._base = 0.0
        self._span = 1.0

    # API utilisable par les outils
    def log(self, msg: str) -> None:
        self.logged.emit(str(msg))

    def segment(self, index: int, total: int) -> None:
        """Déclare qu'on travaille sur l'élément index/total (pour la barre globale)."""
        self._base = index / max(total, 1)
        self._span = 1 / max(total, 1)
        self.fraction(0)

    def fraction(self, f: float) -> None:
        f = min(max(f, 0.0), 1.0)
        self.progressed.emit(int((self._base + f * self._span) * 1000))

    def check(self) -> None:
        if self.cancelled:
            raise Cancelled()

    def cancel(self) -> None:
        self.cancelled = True
        proc = self._proc  # lu une seule fois : le fil de travail peut le remettre à None
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass

    def exec_cmd(self, args: list[str], on_line: Callable[[str], None] | None = None,
                 cwd: str | None = None, env: dict | None = None, stdin_text: str | None = None) -> str:
        """Lance une commande ; on_line reçoit la sortie standard ligne par ligne. stdin_text : envoyé sur l'entrée
        standard (un mot de passe, par exemple, qui n'apparaît alors pas dans la liste des processus)."""
        self.check()
        args = ffmpeg_safe(args)
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err:
            self._proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=err,
                stdin=subprocess.DEVNULL if stdin_text is None else subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", cwd=cwd, **_popen_kwargs(env),
            )
            if stdin_text is not None:
                try:
                    self._proc.stdin.write(stdin_text)
                    self._proc.stdin.close()
                except OSError:
                    pass
            out_lines = []
            assert self._proc.stdout
            try:
                for line in self._proc.stdout:
                    out_lines.append(line)
                    if on_line:
                        on_line(line.rstrip("\n"))
                    if self.cancelled:
                        self._proc.kill()
            except BaseException:  # erreur ou annulation pendant la lecture : le programme ne reste pas lancé
                self._proc.kill()
                self._proc.wait()
                self._proc = None
                raise
            code = self._proc.wait()
            self._proc = None
            self.check()
            if code != 0:
                err.seek(0)
                msg = err.read().strip().splitlines()
                tail = "\n".join(msg[-12:])
                raise ToolError(f"{Path(args[0]).stem} a échoué (code {code}) :\n{tail}")
            return "".join(out_lines)

    def run(self) -> None:  # QThread
        _CURRENT.job = self
        try:
            res = self.fn(self)
            self.progressed.emit(1000)
            self.succeeded.emit(res)
        except Cancelled:
            self.failed.emit("Opération annulée.")
        except ToolError as e:
            self.failed.emit(str(e))
        except Exception:  # noqa: BLE001
            self.failed.emit(traceback.format_exc())


# --------------------------------------------------------------------------- options déclaratives


@dataclass
class Opt:
    key: str
    label: str
    kind: str = "str"  # str, int, float, bool, choice, password, file, folder
    default: Any = None
    choices: list | None = None  # valeurs ou (valeur, libellé)
    minimum: float = 0
    maximum: float = 1_000_000
    step: float = 1
    suffix: str = ""
    file_filter: str = ""
    placeholder: str = ""
    help: str = ""
    visible_if: tuple[str, tuple] | None = None  # (clé, valeurs pour lesquelles l'option est visible)


class OptionsForm(QWidget):
    changed = Signal()

    def __init__(self, opts: Iterable[Opt], parent=None, memory_key: str | None = None):
        super().__init__(parent)
        self.opts = list(opts)
        self.memory_key = memory_key
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.getters: dict[str, Callable[[], Any]] = {}
        self.rows: dict[str, QWidget] = {}
        for o in self.opts:
            w, getter = self._build(o)
            if o.help:
                w.setToolTip(o.help)
            self.getters[o.key] = getter
            self.rows[o.key] = w
            self.form.addRow(o.label if o.kind != "bool" else "", w)
        if memory_key:  # restaure les derniers réglages utilisés (jamais les mots de passe)
            from .theme import prefs

            saved = prefs().tool_options(memory_key)
            for o in self.opts:
                if o.kind != "password" and o.key in saved:
                    self.set_value(o.key, saved[o.key])
        self._update_visibility()

    def _build(self, o: Opt):
        if o.kind == "bool":
            w = QCheckBox(o.label)
            w.setChecked(bool(o.default))
            w.toggled.connect(self._changed)
            return w, w.isChecked
        if o.kind == "int":
            w = QSpinBox()
            w.setRange(int(o.minimum), int(o.maximum))
            w.setSingleStep(int(o.step))
            w.setValue(int(o.default or 0))
            if o.suffix:
                w.setSuffix(o.suffix)
            w.valueChanged.connect(self._changed)
            return w, w.value
        if o.kind == "float":
            w = QDoubleSpinBox()
            w.setDecimals(2)
            w.setRange(o.minimum, o.maximum)
            w.setSingleStep(o.step)
            w.setValue(float(o.default or 0))
            if o.suffix:
                w.setSuffix(o.suffix)
            w.valueChanged.connect(self._changed)
            return w, w.value
        if o.kind == "choice":
            w = QComboBox()
            for c in o.choices or []:
                val, lab = c if isinstance(c, tuple) else (c, str(c))
                w.addItem(lab, val)
            if o.default is not None:
                i = w.findData(o.default)
                if i >= 0:
                    w.setCurrentIndex(i)
            w.currentIndexChanged.connect(self._changed)
            return w, w.currentData
        if o.kind in ("file", "folder"):
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            edit = QLineEdit(str(o.default or ""))
            edit.setPlaceholderText(o.placeholder)
            btn = QPushButton("Choisir…")

            def pick():
                if o.kind == "file":
                    p, _ = QFileDialog.getOpenFileName(self, o.label, "", o.file_filter)
                else:
                    p = QFileDialog.getExistingDirectory(self, o.label)
                if p:
                    edit.setText(p)

            btn.clicked.connect(pick)
            edit.textChanged.connect(self._changed)
            lay.addWidget(edit)
            lay.addWidget(btn)
            return box, lambda: edit.text().strip()
        w = QLineEdit(str(o.default or ""))
        w.setPlaceholderText(o.placeholder)
        if o.kind == "password":
            w.setEchoMode(QLineEdit.EchoMode.Password)
        w.textChanged.connect(self._changed)
        return w, w.text

    def set_value(self, key: str, value: Any) -> None:
        w = self.rows[key]
        try:
            if isinstance(w, QCheckBox):
                w.setChecked(bool(value))
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                w.setValue(value)
            elif isinstance(w, QComboBox):
                i = w.findData(value)
                if i >= 0:
                    w.setCurrentIndex(i)
            elif isinstance(w, QLineEdit):
                w.setText(str(value))
            else:
                edit = w.findChild(QLineEdit)
                if edit:
                    edit.setText(str(value))
        except (TypeError, ValueError):
            pass

    def _changed(self, *_):
        self._update_visibility()
        if self.memory_key:
            if not hasattr(self, "_save_timer"):
                from PySide6.QtCore import QTimer

                self._save_timer = QTimer(self, singleShot=True, interval=500)
                self._save_timer.timeout.connect(self._save)
                from PySide6.QtCore import QCoreApplication

                app = QCoreApplication.instance()
                if app is not None:  # fermeture dans la demi-seconde : réglage enregistré quand même
                    app.aboutToQuit.connect(lambda: self._save_timer.isActive() and self._save())
            self._save_timer.start()
        self.changed.emit()

    def _save(self):
        from .theme import prefs

        prefs().save_tool_options(self.memory_key, {o.key: v for o, v in zip(self.opts, self.values().values())
                                                    if o.kind != "password"})

    def _update_visibility(self):
        for o in self.opts:
            if o.visible_if:
                key, vals = o.visible_if
                self.form.setRowVisible(self.rows[o.key], self.getters[key]() in vals)

    def values(self) -> dict:
        return {k: g() for k, g in self.getters.items()}


# --------------------------------------------------------------------------- outils


class Tool:
    id: str = ""
    name: str = ""
    category: str = ""
    description: str = ""
    keywords: str = ""
    sensitive: bool = False  # résultat confidentiel (mot de passe) : copié sans entrer dans les historiques


# formats posés par les gestionnaires de mots de passe pour que les historiques de presse-papiers les ignorent
_WIN = 'application/x-qt-windows-mime;value="{}"'
SECRET_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore",
                  "x-kde-passwordManagerHint", "org.nspasteboard.ConcealedType", "org.nspasteboard.TransientType")


def copy_text(text: str, secret: bool = False) -> None:
    """Copie du texte ; secret=True : marqué comme mot de passe (ni historique de Windows Win+V, ni presse-papiers
    cloud, ni historique de KDE / macOS, ni celui d'OpenToolbox)."""
    from PySide6.QtCore import QMimeData

    md = QMimeData()
    md.setText(text)
    if secret:
        md.setData(_WIN.format("ExcludeClipboardContentFromMonitorProcessing"), b"\0\0\0\0")
        md.setData(_WIN.format("CanIncludeInClipboardHistory"), b"\0\0\0\0")
        md.setData(_WIN.format("CanUploadToCloudClipboard"), b"\0\0\0\0")
        md.setData("x-kde-passwordManagerHint", b"secret")
        md.setData("org.nspasteboard.ConcealedType", b"")
    QGuiApplication.clipboard().setMimeData(md)


def clipboard_is_secret(md) -> bool:
    """Le contenu du presse-papiers est-il marqué confidentiel (gestionnaire de mots de passe) ?"""
    if md is None:
        return False
    for f in md.formats():
        if any(k in f for k in SECRET_FORMATS):
            return True
        if "CanIncludeInClipboardHistory" in f and bytes(md.data(f))[:4] == b"\0\0\0\0":
            return True
    return False

    def create_widget(self) -> QWidget:
        raise NotImplementedError


def badge(tool: Tool, size: int = 44) -> QLabel:
    """Pastille colorée avec l'icône de l'outil."""
    from .theme import CATEGORY_COLORS, tint
    from .tools import icon_for

    lab = QLabel(icon_for(tool))
    lab.setFixedSize(size, size)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    color = CATEGORY_COLORS.get(tool.category, "#888888")
    lab.setStyleSheet(f"background: {tint(color, 0.16)}; border-radius: {size // 4}px; "
                      f"font-size: {int(size * 0.42)}px;")
    return lab


class StarButton(QPushButton):
    def __init__(self, tool: Tool):
        super().__init__()
        from .theme import prefs

        self.tool = tool
        self.setObjectName("StarButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: prefs().toggle_favorite(tool.id))
        prefs().favorites_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        from .theme import prefs

        fav = prefs().is_favorite(self.tool.id)
        self.setText("★" if fav else "☆")
        self.setToolTip("Retirer des favoris" if fav else "Ajouter aux favoris")


def header(tool: Tool) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 4, 0, 10)
    lay.setSpacing(14)
    lay.addWidget(badge(tool, 52), 0, Qt.AlignmentFlag.AlignTop)
    col = QVBoxLayout()
    col.setSpacing(2)
    title = QLabel(tool.name)
    title.setObjectName("PageTitle")
    desc = QLabel(tool.description)
    desc.setObjectName("PageDesc")
    desc.setWordWrap(True)
    col.addWidget(title)
    col.addWidget(desc)
    lay.addLayout(col, 1)
    lay.addWidget(StarButton(tool), 0, Qt.AlignmentFlag.AlignTop)
    return w


def panel(title: str | None = None, content: QWidget | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Cadre arrondi (« carte ») avec un titre discret."""
    f = QFrame()
    f.setObjectName("Panel")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(8)
    if title:
        t = QLabel(title.upper())
        t.setObjectName("PanelTitle")
        lay.addWidget(t)
    if content is not None:
        lay.addWidget(content)
    return f, lay


def mono_font() -> QFont:
    f = QFont("monospace")
    f.setStyleHint(QFont.StyleHint.Monospace)
    return f


def info(parent, text: str) -> None:
    QMessageBox.information(parent, APP_NAME, text)


def error(parent, text: str) -> None:
    QMessageBox.warning(parent, APP_NAME, text)


def notify(title: str, message: str) -> None:
    """Notification du bureau (utilisée quand une longue tâche se termine en arrière-plan)."""
    if IS_MAC:
        try:  # texte passé en arguments, jamais inséré dans le script (pas d'injection AppleScript)
            subprocess.Popen(["/usr/bin/osascript", "-e", "on run argv", "-e",
                              "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run",
                              title, message], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    exe = None if IS_WINDOWS or IS_MAC else shutil.which("notify-send")
    if exe:
        try:
            subprocess.Popen([exe, "-a", APP_NAME, "-i", "opentoolbox", title, message],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=child_env())
            return
        except OSError:
            pass
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    if QSystemTrayIcon.isSystemTrayAvailable():
        app = QApplication.instance()
        tray = getattr(app, "_otb_tray", None)
        if tray is None:
            tray = QSystemTrayIcon(app.windowIcon(), app)
            app._otb_tray = tray  # type: ignore[attr-defined]
        tray.show()
        tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 6000)


# --------------------------------------------------------------------------- emplacement des résultats


def output_mode() -> str:
    from .theme import prefs

    return prefs().get("output/mode", "dated")


def output_label() -> str:
    if output_mode() == "beside":
        return "à côté des fichiers d'origine"
    root = str(output_root())
    home = str(Path.home())
    if root.startswith(home):
        root = "~" + root[len(home):]
    return f"{root}{os.sep}<date> - <outil>"


# --------------------------------------------------------------------------- liste de fichiers

IMAGE_THUMB_EXT = {"png", "jpg", "jpeg", "jfif", "webp", "bmp", "gif", "tif", "tiff", "ico", "avif", "heic", "svg"}


def describe_extensions(exts: tuple[str, ...]) -> str:
    if not exts:
        return "Tous types de fichiers"
    shown = [e.upper() for e in exts[:6]]
    return ", ".join(shown) + ("…" if len(exts) > 6 else "")


class FileList(QWidget):
    changed = Signal()

    def __init__(self, extensions: tuple[str, ...] = (), accept_dirs: bool = False,
                 placeholder: str = "Déposez des fichiers ici", parent=None):
        super().__init__(parent)
        self.extensions = tuple(e.lower().lstrip(".") for e in extensions)
        self.accept_dirs = accept_dirs
        self.placeholder = placeholder
        self._icons = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.list = _DropList(self)
        self.list.setObjectName("DropList")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setIconSize(QSize(40, 40))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.list.setMinimumHeight(150)
        self.list.setSpacing(1)
        lay.addWidget(self.list)
        btns = QHBoxLayout()
        btns.setSpacing(4)
        add = QPushButton("＋  Ajouter des fichiers")
        add.clicked.connect(self._add_dialog)
        btns.addWidget(add)
        if accept_dirs:
            addd = QPushButton("＋  Dossier")
            addd.clicked.connect(self._add_dir_dialog)
            btns.addWidget(addd)
        for label, fn, tip in (("Retirer", self._remove_selected, "Retirer la sélection (Suppr)"),
                               ("Tout retirer", self.clear, "Vider la liste")):
            b = QPushButton(label)
            b.setProperty("flat", True)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        self.count_label = QLabel()
        self.count_label.setObjectName("Muted")
        btns.addWidget(self.count_label)
        lay.addLayout(btns)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.list, activated=self._remove_selected,
                  context=Qt.ShortcutContext.WidgetShortcut)
        self.list.model().rowsInserted.connect(self._emit)
        self.list.model().rowsRemoved.connect(self._emit)
        self._emit()

    def _emit(self, *_):
        if getattr(self, "_adding", False):
            return
        paths = self.paths()
        n = len(paths)
        total = 0
        for p in paths:
            try:
                total += p.stat().st_size if p.is_file() else 0
            except OSError:
                pass
        self.count_label.setText("" if n == 0 else f"{n} élément{'s' if n > 1 else ''} · {human_size(total)}")
        self.changed.emit()

    def _filter(self) -> str:
        if not self.extensions:
            return "Tous les fichiers (*)"
        pats = " ".join(f"*.{e} *.{e.upper()}" for e in self.extensions)
        return f"Fichiers pris en charge ({pats});;Tous les fichiers (*)"

    def _add_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Ajouter des fichiers", "", self._filter())
        self.add_paths(files)

    def _add_dir_dialog(self):
        d = QFileDialog.getExistingDirectory(self, "Ajouter un dossier")
        if d:
            self.add_paths([d])

    def accepts(self, p: Path) -> bool:
        return not self.extensions or p.suffix.lower().lstrip(".") in self.extensions

    def _icon(self, p: Path):
        from PySide6.QtCore import QFileInfo
        from PySide6.QtGui import QIcon, QImageReader, QPixmap
        from PySide6.QtWidgets import QFileIconProvider

        if p.is_file() and p.suffix.lower().lstrip(".") in IMAGE_THUMB_EXT and p.stat().st_size < 40 << 20:
            r = QImageReader(str(p))
            r.setAutoTransform(True)
            sz = r.size()
            if sz.isValid() and sz.width() > 0:
                sz.scale(80, 80, Qt.AspectRatioMode.KeepAspectRatio)
                r.setScaledSize(sz)
            img = r.read()
            if not img.isNull():
                return QIcon(QPixmap.fromImage(img))
        if self._icons is None:
            self._icons = QFileIconProvider()
        return self._icons.icon(QFileInfo(str(p)))

    def add_paths(self, paths: Iterable[str | Path]):
        self._adding = True
        try:
            self._add_paths(paths)
        finally:
            self._adding = False
        self._emit()

    def _add_paths(self, paths: Iterable[str | Path]):
        existing = set(self.paths())
        rejected = 0
        for raw in paths:
            p = Path(raw)
            cands: list[Path]
            if p.is_dir() and self.accept_dirs:
                cands = [p]
            elif p.is_dir():
                cands = sorted(x for x in p.rglob("*") if x.is_file() and self.accepts(x))
            elif p.is_file() and self.accepts(p):
                cands = [p]
            else:
                cands = []
                rejected += p.is_file()
            for c in cands:
                if c in existing:
                    continue
                existing.add(c)
                try:
                    size = "dossier" if c.is_dir() else human_size(c.stat().st_size)
                except OSError:
                    size = "?"
                folder = str(c.parent)
                home = str(Path.home())
                if folder.startswith(home):
                    folder = "~" + folder[len(home):]
                if len(folder) > 48:
                    folder = "…" + folder[-47:]
                it = QListWidgetItem(f"{c.name}\n{size}  ·  {folder}")
                it.setData(Qt.ItemDataRole.UserRole, str(c))
                it.setToolTip(str(c))
                try:
                    it.setIcon(self._icon(c))
                except OSError:
                    pass
                self.list.addItem(it)
        if rejected:
            self.count_label.setText(f"{rejected} fichier(s) ignoré(s) : format non pris en charge")

    def _remove_selected(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))

    def clear(self):
        self.list.clear()

    def paths(self) -> list[Path]:
        return [Path(self.list.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.list.count())]


class _DropList(QListWidget):
    def __init__(self, owner: FileList):
        super().__init__(owner)
        self.owner = owner
        self.setAcceptDrops(True)

    def _set_dragging(self, on: bool):
        from .theme import repolish

        self.setProperty("dragging", on)
        repolish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            self._set_dragging(True)
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dragLeaveEvent(self, e):
        self._set_dragging(False)
        super().dragLeaveEvent(e)

    def dropEvent(self, e):
        self._set_dragging(False)
        if e.mimeData().hasUrls() and e.source() is not self:
            self.owner.add_paths(u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile())
            e.acceptProposedAction()
        else:
            super().dropEvent(e)

    def mousePressEvent(self, e):
        if self.count() == 0 and e.button() == Qt.MouseButton.LeftButton:
            self.owner._add_dialog()
            return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count() == 0:
            from PySide6.QtGui import QPainter

            p = QPainter(self.viewport())
            r = self.viewport().rect()
            f = p.font()
            big = QFont(f)
            big.setPointSizeF(f.pointSizeF() * 2.6)
            p.setFont(big)
            p.drawText(r.adjusted(0, -70, 0, -70), Qt.AlignmentFlag.AlignCenter, "📥")
            bold = QFont(f)
            bold.setBold(True)
            bold.setPointSizeF(f.pointSizeF() * 1.15)
            p.setFont(bold)
            p.drawText(r.adjusted(0, 0, 0, -6), Qt.AlignmentFlag.AlignCenter, self.owner.placeholder)
            p.setFont(f)
            p.setPen(self.palette().placeholderText().color())
            p.drawText(r.adjusted(0, 44, 0, 0), Qt.AlignmentFlag.AlignCenter,
                       f"ou cliquez pour choisir  ·  {describe_extensions(self.owner.extensions)}")


# --------------------------------------------------------------------------- panneau d'exécution


class RunPanel(QWidget):
    """Lancer/Annuler, progression, état, résultats cliquables et journal repliable."""

    def __init__(self, run_label: str = "Lancer", parent=None, show_log: bool = True):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        row = QHBoxLayout()
        self.run_btn = QPushButton(f"▶  {run_label}")
        self.run_btn.setProperty("primary", True)
        self.run_btn.setDefault(True)
        self.run_btn.setMinimumWidth(170)
        self.run_btn.setMinimumHeight(38)
        self.run_btn.setToolTip("Ctrl+Entrée")
        self.cancel_btn = QPushButton("Annuler")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setMinimumHeight(38)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        self.log_toggle = QToolButton()
        self.log_toggle.setText("Détails")
        self.log_toggle.setCheckable(True)
        self.log_toggle.setProperty("flat", True)
        self.open_btn = QPushButton("📂  Dossier de résultats")
        self.open_btn.setEnabled(False)
        row.addWidget(self.run_btn)
        row.addWidget(self.cancel_btn)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(self.status)
        col.addWidget(self.bar)
        row.addLayout(col, 1)
        row.addWidget(self.log_toggle)
        row.addWidget(self.open_btn)
        lay.addLayout(row)
        self.results = QListWidget()
        self.results.setObjectName("Results")
        self.results.setIconSize(QSize(28, 28))
        self.results.setMaximumHeight(170)
        self.results.setToolTip("Double-cliquez pour ouvrir le fichier")
        self.results.itemDoubleClicked.connect(lambda it: open_file(it.data(Qt.ItemDataRole.UserRole)))
        self.results.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.results.customContextMenuRequested.connect(self._results_menu)
        self.results.hide()
        lay.addWidget(self.results)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(5000)
        self.logbox.setPlaceholderText("Le journal des opérations s'affichera ici.")
        lay.addWidget(self.logbox, 1)
        self.log_toggle.toggled.connect(self.logbox.setVisible)
        self.log_toggle.setChecked(show_log)
        self.logbox.setVisible(show_log)
        self.job: Job | None = None
        self.out_dir: Path | None = None
        self.cancel_btn.clicked.connect(self.cancel)
        self.open_btn.clicked.connect(lambda: self.out_dir and reveal(self.out_dir / "x"))
        self.set_status("Prêt.")

    def set_status(self, text: str, kind: str = "muted"):
        self.status.setText(text)
        self.status.setObjectName({"ok": "StatusOk", "err": "StatusErr"}.get(kind, "Muted"))
        from .theme import repolish

        repolish(self.status)

    def log(self, msg: str):
        self.logbox.appendPlainText(msg)

    def _results_menu(self, pos):
        from PySide6.QtWidgets import QMenu

        it = self.results.itemAt(pos)
        if not it:
            return
        path = Path(it.data(Qt.ItemDataRole.UserRole))
        m = QMenu(self)
        m.addAction("Ouvrir", lambda: open_file(path))
        m.addAction("Afficher dans le dossier", lambda: reveal(path if path.is_dir() else path))
        m.addAction("Copier le chemin", lambda: QGuiApplication.clipboard().setText(str(path)))
        m.exec(self.results.mapToGlobal(pos))

    def show_results(self, paths: list[Path]):
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QFileIconProvider

        self.results.clear()
        prov = QFileIconProvider()
        for p in paths:
            if not p.exists():
                continue
            size = "" if p.is_dir() else f"  ·  {human_size(p.stat().st_size)}"
            it = QListWidgetItem(prov.icon(QFileInfo(str(p))), f"{p.name}{size}")
            it.setData(Qt.ItemDataRole.UserRole, str(p))
            it.setToolTip(str(p))
            self.results.addItem(it)
        self.results.setVisible(self.results.count() > 0)

    def start(self, fn: Callable[[Job], Any], out_dir: Path | None = None,
              on_done: Callable[[Any], None] | None = None):
        if self.job and self.job.isRunning():
            return
        self.out_dir = out_dir
        self.bar.setValue(0)
        self.results.clear()
        self.results.hide()
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.open_btn.setEnabled(False)
        self.set_status("En cours…")
        self.job = Job(fn, self)
        self.job.logged.connect(self.log)
        self.job.progressed.connect(self._progress)
        t0 = time.monotonic()

        def finish(ok: bool, payload):
            elapsed = time.monotonic() - t0
            self.run_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            self.open_btn.setEnabled(bool(self.out_dir and self.out_dir.exists()))
            if ok:
                paths = [Path(x) for x in payload] if isinstance(payload, list) and all(
                    isinstance(x, (str, Path)) for x in payload) else []
                paths = [p for p in paths if p.exists()]
                self.show_results(paths)
                n = len(paths)
                msg = f"✔ Terminé en {elapsed:.1f} s" + (f" — {n} résultat{'s' if n > 1 else ''}" if n else "")
                self.set_status(msg, "ok")
                self.log(msg)
                from .theme import prefs

                if self.out_dir and n and prefs().get("open_when_done", False, bool):
                    reveal(self.out_dir / "x")
                if on_done:
                    on_done(payload)
            else:
                self.bar.setValue(0)
                first = str(payload).strip().splitlines()[0] if str(payload).strip() else "Erreur"
                self.set_status(f"✖ {first[:160]}", "err")
                self.log(f"✖ {payload}")
                if "Traceback" in str(payload) or len(str(payload).splitlines()) > 1:
                    self.log_toggle.setChecked(True)
            win = self.window()
            if elapsed > 8 and not win.isActiveWindow():
                from PySide6.QtWidgets import QApplication

                QApplication.alert(win)
                notify(APP_NAME, ("✔ " if ok else "✖ ") + (self.status.text().lstrip("✔✖ ")))

        self.job.succeeded.connect(lambda r: finish(True, r))
        self.job.failed.connect(lambda m: finish(False, m))
        self.job.start()

    def _progress(self, v: int):
        self.bar.setValue(v)
        if 0 < v < 1000:
            self.set_status(f"En cours… {v // 10} %")

    def cancel(self):
        if self.job:
            self.job.cancel()


# --------------------------------------------------------------------------- outil « lot de fichiers »


class BatchTool(Tool):
    """Outil qui traite une liste de fichiers avec des options et écrit des résultats."""

    extensions: tuple[str, ...] = ()
    accept_dirs = False
    options: list[Opt] = []
    combine = False  # True : process_all reçoit tous les fichiers d'un coup
    min_files = 1
    run_label = "Lancer"
    writes_output = True
    drop_text = "Glissez-déposez vos fichiers ici"
    # options qui modifient ou suppriment les fichiers d'origine (désactivées par défaut via MCP)
    modifies_inputs: tuple[str, ...] = ()

    def process(self, job: Job, path: Path, opts: dict, out: Path):  # -> Path | list[Path] | None
        raise NotImplementedError

    def process_all(self, job: Job, paths: list[Path], opts: dict, out: Path):
        raise NotImplementedError

    def validate(self, opts: dict) -> str | None:
        return None

    def needs_install(self, paths: list[Path], opts: dict) -> list[str]:
        """Composants volumineux (clé de components.COMPONENTS) à installer avant de traiter ces fichiers."""
        return []

    def create_widget(self) -> QWidget:
        return BatchPage(self)


class BatchPage(QWidget):
    def __init__(self, tool: BatchTool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(header(tool))
        body = QHBoxLayout()
        body.setSpacing(12)
        self.files = FileList(tool.extensions, tool.accept_dirs, tool.drop_text)
        body.addWidget(self.files, 3)
        side, side_lay = panel("Réglages")
        side.setMinimumWidth(300)
        side.setMaximumWidth(440)
        self.form = OptionsForm(tool.options, memory_key=tool.id) if tool.options else None
        if self.form:
            side_lay.addWidget(self.form)
        else:
            none = QLabel("Aucun réglage nécessaire :\najoutez vos fichiers et lancez.")
            none.setObjectName("Muted")
            side_lay.addWidget(none)
        side_lay.addStretch()
        if tool.writes_output:
            self.out_info = QLabel()
            self.out_info.setObjectName("Muted")
            self.out_info.setWordWrap(True)
            side_lay.addWidget(self.out_info)
            self._refresh_out_info()
        body.addWidget(side, 2)
        lay.addLayout(body, 3)
        self.panel = RunPanel(tool.run_label, show_log=not tool.writes_output)
        lay.addWidget(self.panel, 2 if not tool.writes_output else 0)
        self.panel.run_btn.clicked.connect(self.run)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.run)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.files._add_dialog)

    def _refresh_out_info(self):
        self.out_info.setText(f"📁 Résultats : {output_label()}")

    def showEvent(self, e):
        super().showEvent(e)
        if self.tool.writes_output:
            self._refresh_out_info()

    def run(self):
        if self.panel.job and self.panel.job.isRunning():
            return
        paths = self.files.paths()
        if len(paths) < self.tool.min_files:
            error(self, f"Ajoutez au moins {self.tool.min_files} fichier{'s' if self.tool.min_files > 1 else ''}.")
            return
        opts = self.form.values() if self.form else {}
        msg = self.tool.validate(opts)
        if msg:
            error(self, msg)
            return
        from .components import get_component

        install = [c for c in map(get_component, self.tool.needs_install(paths, opts)) if not c.installed()]
        if install:
            names = ", ".join(f"{c.name} ({c.size})" for c in install)
            if QMessageBox.question(
                    self, APP_NAME, f"Pour ces fichiers, « {self.tool.name} » a besoin de {names}.\n\n"
                    "Le télécharger et l'installer maintenant ? C'est fait une seule fois, sans droits administrateur, "
                    "dans votre dossier utilisateur.") != QMessageBox.StandardButton.Yes:
                return
        beside = output_mode() == "beside"
        if not self.tool.writes_output:
            out = None
        elif beside:
            out = paths[0].parent
        else:
            out = make_output_dir(self.tool.name)
        tool = self.tool

        def work(job: Job):
            return run_batch(job, tool, paths, opts, out, beside, install)

        if out:
            self.panel.log(f"Dossier de résultats : {out}")
        self.panel.start(work, out)


# exceptions des bibliothèques qui signifient « fichier vide, tronqué ou abîmé » (pas un défaut de l'outil)
_CORRUPT = {"UnidentifiedImageError", "PdfReadError", "EmptyFileError", "PdfStreamError", "BadZipFile",
            "XMLSyntaxError", "DecompressionBombError", "EOFError", "PackageNotFoundError", "InvalidFileException"}


def corrupt_input(e: BaseException) -> bool:
    if type(e).__name__ == "PdfiumError":  # PDFium : seulement « format » (un mot de passe n'est pas un fichier abîmé)
        return "format" in str(e).lower()
    return any(c.__name__ in _CORRUPT for c in type(e).__mro__)


def run_batch(job: Job, tool: BatchTool, paths: list[Path], opts: dict, out: Path | None, beside: bool = False,
              install: list | None = None) -> list[Path]:
    """Traite paths avec tool (fichier par fichier ou d'un coup) ; utilisé par l'interface et le serveur MCP."""

    def target(p: Path) -> Path | None:
        if not tool.writes_output:
            return None
        return p.parent if beside else out

    results: list[Path] = []
    failures = 0
    for comp in install or []:
        job.log(f"Installation de {comp.name} ({comp.size}), une seule fois…")
        comp.installer(job)
        job.log(f"✔ {comp.name} installé.")
    job.segment(0, 1)  # la progression repart de zéro pour le traitement
    # Un outil qui déplace ses fichiers d'entrée (ex. photos classées) : en cas d'échec, ce qui a déjà été déplacé
    # est gardé, sinon des originaux seraient perdus.
    keep_partial = any(opts.get(k) for k in tool.modifies_inputs)

    def discard(stage: Path | None, t: Path | None) -> None:
        if keep_partial:
            if stage is not None and any(stage.iterdir()):
                _publish(stage, t, [])
                job.log("Résultats partiels conservés (des fichiers d'origine y ont été déplacés).")
            elif stage is not None:
                shutil.rmtree(stage, ignore_errors=True)
        else:
            _discard(stage, job)

    if tool.combine:
        t = target(paths[0])
        stage = _stage(t)
        try:
            r = tool.process_all(job, paths, opts, stage or t)
        except BaseException as e:
            discard(stage, t)
            if isinstance(e, Exception) and corrupt_input(e):
                raise ToolError(f"un des fichiers est vide, incomplet ou abîmé ({e}).") from e
            raise
        results += _publish(stage, t, _as_list(r))
    else:
        for i, p in enumerate(paths):
            job.check()
            job.segment(i, len(paths))
            t = target(p)
            stage = None
            try:
                stage = _stage(t)  # dossier en lecture seule (mode « à côté ») : échec de ce fichier seulement
                r = tool.process(job, p, opts, stage or t)
                results += _publish(stage, t, _as_list(r))
            except (Cancelled, KeyboardInterrupt):
                discard(stage, t)
                raise
            except ToolError as e:
                discard(stage, t)
                failures += 1
                job.log(f"✖ {p.name} : {e}")
            except Exception as e:  # noqa: BLE001
                discard(stage, t)
                failures += 1
                if corrupt_input(e):
                    job.log(f"✖ {p.name} : fichier vide, incomplet ou abîmé ({e})")
                else:
                    job.log(f"✖ {p.name} : {type(e).__name__}: {e}")
    for r in results:
        size = f" ({human_size(r.stat().st_size)})" if r.is_file() else ""
        job.log(f"→ {r}{size}")
    if failures:
        job.log(f"{failures} fichier(s) en échec.")
        if not results:
            raise ToolError(f"Aucun fichier traité ({failures} échec{'s' if failures > 1 else ''}) — "
                            "voir les détails.")
    return results


# Chaque traitement écrit dans son propre dossier caché, à l'intérieur du dossier de sortie (même disque : les
# déplacements sont instantanés). Réussite : les résultats rejoignent le dossier de sortie. Échec ou annulation :
# seul ce dossier est supprimé ; un fichier que l'outil n'a pas créé n'est jamais touché, même si plusieurs
# traitements (ou un navigateur…) écrivent au même endroit en même temps.
STAGE_PREFIX = ".opentoolbox-en-cours-"
_PUBLISH_LOCK = threading.Lock()


def _stage(d: Path | None) -> Path | None:
    if d is None:
        return None
    d.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=d))


def _discard(stage: Path | None, job: Job) -> None:
    if stage is None:
        return
    try:
        if any(stage.iterdir()):
            job.log("Fichiers incomplets supprimés.")
    except OSError:
        pass
    shutil.rmtree(stage, ignore_errors=True)


def _publish(stage: Path | None, d: Path | None, results: list[Path]) -> list[Path]:
    """Déplace le contenu de stage dans d (sans rien écraser) et renvoie les chemins finaux des résultats."""
    if stage is None or d is None:
        return results
    moved: dict[Path, Path] = {}

    def merge(src: Path, dst: Path) -> None:
        for e in sorted(src.iterdir()):
            t = dst / e.name
            if e.is_dir() and not e.is_symlink() and t.is_dir() and not t.is_symlink():
                moved[e] = t
                merge(e, t)  # ex. Photos/2024/… : on complète les dossiers existants
            else:
                t = unique_path(t)
                e.rename(t)
                moved[e] = t

    with _PUBLISH_LOCK:
        merge(stage, d)  # en cas d'erreur, rien n'est supprimé : le dossier de travail garde ce qui n'a pas été publié
    shutil.rmtree(stage, ignore_errors=True)

    def final(r: Path) -> Path:
        for anc in (r, *r.parents):
            if anc in moved:
                return moved[anc] / r.relative_to(anc)
            if anc == stage:
                break
        return r  # hors du dossier de travail (fichier modifié sur place…)

    return [final(Path(r)) for r in results]


def _as_list(r) -> list[Path]:
    if r is None:
        return []
    if isinstance(r, (list, tuple)):
        return [Path(x) for x in r]
    return [Path(r)]


def csv_safe(row) -> list:
    """Neutralise l'injection de formules dans un CSV ouvert par Excel/LibreOffice : une cellule de texte qui commence
    par = + - @ (ou tabulation / retour chariot) est préfixée d'une apostrophe. Les vrais nombres (-12,50) sont gardés."""
    out = []
    for v in row:
        if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") \
                and not re.fullmatch(r"[+-]?[\d\s\u00a0\u202f.,]*\d[\d\s\u00a0\u202f.,]*\s*[€%]?", v):
            v = "'" + v
        out.append(v)
    return out


def out_path(out: Path, src: Path, suffix: str | None = None, tag: str = "") -> Path:
    """Chemin de sortie unique basé sur le fichier source."""
    ext = suffix if suffix is not None else src.suffix
    if ext and not ext.startswith("."):
        ext = "." + ext
    return unique_path(out / f"{src.stem}{tag}{ext}")


def parse_time(s: str) -> float | None:
    """« 90 », « 1:30 », « 00:01:30.5 » → secondes."""
    s = (s or "").strip().replace(",", ".")
    if not s:
        return None
    try:
        parts = [float(x) for x in s.split(":")]
    except ValueError:
        raise ToolError(f"Temps invalide : « {s} » (ex. 1:30 ou 00:01:30.5)")
    total = 0.0
    for x in parts:
        total = total * 60 + x
    return total


def fmt_time(sec: float) -> str:
    h, rem = divmod(max(sec, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


__all__ = [n for n in dir() if not n.startswith("_")] + ["field"]
