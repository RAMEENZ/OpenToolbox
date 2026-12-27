"""Fondations sans interface : erreurs, constantes, chemins, programmes externes, petits utilitaires."""
from __future__ import annotations

import datetime
import math
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices, QFont

from .. import __version__
from ..i18n import N_, tr

if TYPE_CHECKING:  # annotation seulement : pas d'import circulaire avec jobs
    from .jobs import Job

APP_NAME = "OpenToolbox"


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


def dated_output_dir(tool_name: str) -> Path:
    """Calcule le chemin sans le créer, notamment avant le contrôle des dossiers autorisés par MCP."""
    stamp = datetime.date.today().isoformat()
    return output_root() / f"{stamp} - {safe_name(tool_name)}"


def make_output_dir(tool_name: str) -> Path:
    d = dated_output_dir(tool_name)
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
        # Un lien dont la cible a disparu occupe toujours son nom.
        return os.path.lexists(c) or os.path.lexists(final_dir(c))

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


def utc_from_timestamp(ts: float) -> datetime.datetime:
    """Date UTC d'un horodatage Unix, de l'an 1 à 9999 sur toutes les plateformes (fromtimestamp refuse les dates
    avant 1970 sous Windows). Lève OverflowError hors de ces années."""
    epoch = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
    try:
        return epoch + datetime.timedelta(seconds=ts)
    except (OverflowError, ValueError) as e:
        raise OverflowError(tr("horodatage hors des années 1 à 9999 : {ts}", ts=ts)) from e


def existing_dir(text: str) -> Path | None:
    """Dossier saisi par l'utilisateur, s'il existe. Jamais d'exception : un nom trop long (Linux, macOS),
    un octet nul ou un lecteur absent donnent simplement None."""
    return _existing(text, Path.is_dir)


def existing_file(text: str) -> Path | None:
    """Fichier saisi par l'utilisateur, s'il existe (mêmes garanties qu'existing_dir)."""
    return _existing(text, Path.is_file)


def _existing(text: str, test) -> Path | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        p = Path(text).expanduser()
        return p if test(p) else None
    except (OSError, ValueError, RuntimeError):
        return None


def from_timestamp(ts: float) -> datetime.datetime:
    """Date locale d'un horodatage (date de modification d'un fichier…), sans jamais lever d'erreur : avant 1970
    sous Windows, la date UTC ; hors des années 1 à 9999, le 1er janvier 1970."""
    try:
        return datetime.datetime.fromtimestamp(ts)
    except (OSError, OverflowError, ValueError):
        try:
            return utc_from_timestamp(ts).replace(tzinfo=None)
        except OverflowError:
            return datetime.datetime(1970, 1, 1)


def fold(s: str) -> str:
    """Texte comparable pour une recherche : sans casse ni accents (« Vidéo » → « video »)."""
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", s.casefold()) if unicodedata.category(c) != "Mn")


def human_size(n: float) -> str:
    for unit in (N_("o"), N_("Ko"), N_("Mo"), N_("Go"), N_("To")):
        if abs(n) < 1024 or unit == "To":
            return f"{n:.0f} {tr(unit)}" if unit == "o" else f"{n:.1f} {tr(unit)}"
        n /= 1024
    return f"{n:.1f} {tr('To')}"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def resources_dir() -> Path:
    """Composants livrés avec l'application (bin, tessdata, libreoffice, models) : à côté de l'exécutable, ou dans
    Contents/Resources de l'application macOS."""
    if IS_MAC and getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent / "Resources"
    # depuis les sources seulement : composants d'une version compilée (tests/offline_test.py --app)
    if not getattr(sys, "frozen", False) and (d := os.environ.get("OPENTOOLBOX_RESOURCES")):
        return Path(d)
    return app_dir()


def bundle_root() -> Path:
    """Ce que la mise à jour remplace : le dossier de l'application, ou OpenToolbox.app sous macOS."""
    if IS_MAC and getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent.parent
    return app_dir()


# --------------------------------------------------------------------------- programmes externes

FFMPEG_HINT = N_(
    "FFmpeg est introuvable et n'a pas pu être installé automatiquement.\n"
    "Vérifiez la connexion Internet puis réessayez, ou installez-le depuis le menu Aide › Composants…"
)


LIBREOFFICE_HINT = N_(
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
    if name == "soffice":  # la copie fournie (durcie, version connue) avant celle du système
        from ..components import bundled_soffice

        if found := bundled_soffice():
            return found
    # PATH explicite, sans « . » ni entrée vide : shutil.which chercherait sinon aussi dans le dossier courant
    # (sous Windows), donc un ffmpeg.exe déposé dans le dossier ouvert passerait pour l'exécutable du système
    path = os.pathsep.join(d for d in os.environ.get("PATH", "").split(os.pathsep) if d.strip() not in ("", "."))
    w = shutil.which(name, path=path)
    if w:
        return w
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

# Expressions saisies par l'utilisateur : module « regex » (syntaxe de re) avec timeout=REGEX_TIMEOUT à chaque
# recherche, car re peut revenir en arrière pendant des heures, (a|aa)+$ par exemple, sans pouvoir être interrompu.
REGEX_TIMEOUT = 2.0  # secondes
REGEX_SLOW = N_("expression trop coûteuse (plus de 2 s) : simplifiez-la, en évitant par exemple les répétitions "
                "imbriquées comme (a|aa)+.")


def current_job() -> "Job | None":
    return getattr(_CURRENT, "job", None)


def require_exe(name: str, hint: str) -> str:
    """Exécutable indispensable : installé automatiquement s'il est léger (FFmpeg, 7-Zip), sinon message clair."""
    from ..components import ensure

    exe = ensure(name, current_job())
    if not exe:
        raise ToolError(tr(hint))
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
        return {"creationflags": subprocess.CREATE_NO_WINDOW, "env": env}  # type: ignore[attr-defined]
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


# Chaque traitement écrit dans son propre dossier caché, à l'intérieur du dossier de sortie (même disque : les
# déplacements sont instantanés). Réussite : les résultats rejoignent le dossier de sortie. Échec ou annulation :
# seul ce dossier est supprimé ; un fichier que l'outil n'a pas créé n'est jamais touché, même si plusieurs
# traitements (ou un navigateur…) écrivent au même endroit en même temps.
STAGE_PREFIX = ".opentoolbox-en-cours-"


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
        if len(parts) > 3 or any(x < 0 or x >= 60 for x in parts[1:]) or parts[0] < 0:
            raise ValueError
        if not all(x.is_integer() for x in parts[:-1]):
            raise ValueError
        total = 0.0
        for x in parts:
            total = total * 60 + x
        if not math.isfinite(total):
            raise ValueError
    except ValueError:
        raise ToolError(tr("Temps invalide : « {s} » (ex. 1:30 ou 00:01:30.5)", s=s)) from None
    return total


def fmt_time(sec: float) -> str:
    h, rem = divmod(max(sec, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"

