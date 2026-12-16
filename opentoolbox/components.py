"""Composants téléchargeables : OpenToolbox installe lui-même ce qui lui manque, sans droits administrateur.

Tout va dans le dossier de données de l'utilisateur (~/.local/share/OpenToolbox ou %LOCALAPPDATA%\\OpenToolbox).
Les versions publiées sur GitHub embarquent déjà FFmpeg, 7-Zip et l'OCR français/anglais : ce module
ne sert alors que pour LibreOffice, les autres langues d'OCR, ou une installation depuis les sources.
"""
from __future__ import annotations

import os
import shutil
import stat
import tarfile
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .checksums import SHA256, TESSDATA_COMMIT, TESSERACT_COMMIT, mirror_url
from .core import (
    APP_NAME, APP_VERSION, IS_MAC, IS_WINDOWS, Job, ToolError, app_dir, data_dir, find_exe, human_size, resources_dir,
)
from .i18n import N_, tr

UA = {"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
SEVEN_ZIP = "26.06"
# Compilation figée (celle de fin de mois, que BtbN conserve) : même FFmpeg à chaque construction, empreinte inscrite
# dans checksums.py. Sources exactes : commit 945159fc5b de FFmpeg (voir packaging/licenses/NOTICE.md).
FFMPEG_BUILD = "autobuild-2026-11-30-12-45"
FFMPEG_VERSION = "n8.1.3-1018-g945159fc5b"
FFMPEG_BASE = f"https://github.com/BtbN/FFmpeg-Builds/releases/download/{FFMPEG_BUILD}/"
# variante « shared » : ffmpeg et ffprobe partagent les mêmes bibliothèques (deux fois plus léger que « static »)
FFMPEG_FILE = (f"ffmpeg-{FFMPEG_VERSION}-win64-gpl-shared-8.1.zip" if IS_WINDOWS
               else f"ffmpeg-{FFMPEG_VERSION}-linux64-gpl-shared-8.1.tar.xz")
TESSDATA_URL = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{TESSDATA_COMMIT}/{{}}.traineddata"
PDF_TTF_URL = f"https://raw.githubusercontent.com/tesseract-ocr/tesseract/{TESSERACT_COMMIT}/tessdata/pdf.ttf"
# macOS (Apple Silicon) : FFmpeg statique signé de Martin Riedl, version figée
FFMPEG_MAC = "https://ffmpeg.martin-riedl.de/download/macos/arm64/1795207104_9.1/{}.zip"
LIBREOFFICE_VERSION = "26.8.3"
LIBREOFFICE_MAC = (f"https://download.documentfoundation.org/libreoffice/stable/{LIBREOFFICE_VERSION}/mac/aarch64/"
                   f"LibreOffice_{LIBREOFFICE_VERSION}_MacOS_aarch64.dmg")
LIBREOFFICE_WIN = (f"https://download.documentfoundation.org/libreoffice/stable/{LIBREOFFICE_VERSION}/win/x86_64/"
                   f"LibreOffice_{LIBREOFFICE_VERSION}_Win_x86-64.msi")
LIBREOFFICE_LINUX = (f"https://download.documentfoundation.org/libreoffice/stable/{LIBREOFFICE_VERSION}/deb/x86_64/"
                     f"LibreOffice_{LIBREOFFICE_VERSION}_Linux_x86-64_deb.tar.gz")
# paquets inutiles aux conversions sans fenêtre (dictionnaires, bases de données, intégration au bureau…)
LO_SKIP = ("-dict-", "debian-menus", "-integration", "onlineupdate", "librelogo", "postgresql", "firebird",
           "-base_", "report-builder", "nlpsolver", "mediawiki", "script-provider", "ogltrans", "libreofficekit")


def bin_dir() -> Path:
    return data_dir() / "bin"


def tessdata_dir() -> Path:
    return data_dir() / "tessdata"


def libreoffice_dir() -> Path:
    return data_dir() / "libreoffice"


# --------------------------------------------------------------------------- téléchargement


# Vrai quand OpenToolbox est piloté par une IA (serveur MCP) : aucune connexion à Internet, jamais.
OFFLINE = False


def check_online(what: str) -> None:
    if OFFLINE:
        raise ToolError(tr("{what} n'est pas installé, et OpenToolbox ne se connecte jamais à Internet quand il est piloté par une IA. Demandez à l'utilisateur de l'installer depuis l'application : Aide › Composants.", what=what))


def download(job: Job | None, url: str, dest: Path, label: str, sha256: str | None = None) -> Path:
    """Télécharge url vers dest (fichier .part puis renommage) avec progression et annulation.

    Sécurité : le fichier n'est gardé que si son empreinte SHA-256 est celle attendue (table checksums.py, ou
    sha256 fourni, ex. empreinte publiée par GitHub pour une mise à jour) ; un fichier sans empreinte est toujours
    refusé."""
    check_online(label)
    expected = SHA256.get(url, "") if sha256 is None else sha256
    if not expected:
        raise ToolError(tr("téléchargement refusé ({label}) : aucune empreinte de contrôle connue pour {url}.", label=label, url=url))
    if not url.startswith("https://"):
        raise ToolError(tr("téléchargement refusé ({label}) : adresse non sécurisée.", label=label))
    try:
        return _fetch(job, url, dest, label, expected)
    except ToolError as e:
        # adresse d'origine disparue (ex. LibreOffice retiré de « stable/ ») : copie conservée dans le dépôt, vérifiée
        # par la même empreinte. Seulement pour les composants de la table (jamais pour une mise à jour).
        if sha256 is not None or not getattr(e, "missing", False):
            raise
        if job:
            job.log(tr("⚠ {label} : adresse d'origine indisponible, copie de secours…", label=label))
        return _fetch(job, mirror_url(url, expected), dest, label, expected)


def _fetch(job: Job | None, url: str, dest: Path, label: str, expected: str) -> Path:
    import hashlib

    digest = hashlib.sha256()
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers=UA)  # noqa: S310 (adresses https figées)
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:  # noqa: S310 (https fixes)
            total = int(r.headers.get("Content-Length") or 0)
            if job:
                job.log(f"⇣ {label}" + (f" ({human_size(total)})" if total else "") + "…")
            done = 0
            while True:
                if job:
                    job.check()
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if job and total:
                    job.fraction(done / total)
    except BaseException as e:
        part.unlink(missing_ok=True)
        if isinstance(e, OSError):
            err = ToolError(tr("téléchargement impossible ({label}) : {e}.\nVérifiez la connexion Internet.", label=label, e=e))
            err.missing = isinstance(e, urllib.error.HTTPError) and e.code in (403, 404, 410)  # type: ignore[attr-defined]
            raise err
        raise
    if digest.hexdigest() != expected.lower():
        part.unlink(missing_ok=True)
        raise ToolError(tr("fichier téléchargé altéré ou inattendu ({label}) : empreinte incorrecte, fichier supprimé.", label=label))
    part.replace(dest)
    return dest


def _make_exec(p: Path) -> None:
    if not IS_WINDOWS:
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


# --------------------------------------------------------------------------- installateurs


def install_ffmpeg(job: Job, root: Path | None = None) -> None:
    """Installe ffmpeg/ffprobe dans root/bin (+ root/lib sous Linux) ; root = dossier de données par défaut.
    Tout est d'abord écrit dans un dossier de travail, puis mis en place fichier par fichier (os.replace) : une
    coupure en cours de route ne laisse jamais un ffmpeg tronqué que find_exe trouverait ensuite."""
    root = root or data_dir()
    root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".otb-ffmpeg-", dir=root))
    try:
        _install_ffmpeg_into(job, work / "bin", work / "lib")
        for sub in ("bin", "lib"):
            if (work / sub).is_dir():
                (root / sub).mkdir(parents=True, exist_ok=True)
                for f in (work / sub).iterdir():
                    os.replace(f, root / sub / f.name)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _install_ffmpeg_into(job: Job, bin_: Path, lib: Path) -> None:
    import re

    bin_.mkdir(parents=True, exist_ok=True)
    if IS_MAC:  # deux binaires autonomes (déjà signés par leur auteur)
        with tempfile.TemporaryDirectory(prefix="otb-dl-") as tmp:
            for name in ("ffmpeg", "ffprobe"):
                arc = download(job, FFMPEG_MAC.format(name), Path(tmp) / f"{name}.zip", name)
                with zipfile.ZipFile(arc) as z:
                    member = next((n for n in z.namelist() if n.rsplit("/", 1)[-1] == name), None)
                    if member is None:
                        raise ToolError(tr("archive {name} inattendue.", name=name))
                    with z.open(member) as src, open(bin_ / name, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                _make_exec(bin_ / name)
        return
    exe = ".exe" if IS_WINDOWS else ""
    wanted = {f"ffmpeg{exe}", f"ffprobe{exe}"}
    found = set()
    with tempfile.TemporaryDirectory(prefix="otb-dl-") as tmp:
        arc = download(job, FFMPEG_BASE + FFMPEG_FILE, Path(tmp) / FFMPEG_FILE, "FFmpeg")  # empreinte : checksums.py
        job.log(tr("Décompression…"))
        if arc.suffix == ".zip":  # Windows : exécutables et DLL côte à côte dans bin/
            with zipfile.ZipFile(arc) as z:
                for n in z.namelist():
                    parts = n.split("/")
                    if len(parts) >= 2 and parts[-2] == "bin" and (parts[-1] in wanted or parts[-1].endswith(".dll")):
                        with z.open(n) as src, open(bin_ / parts[-1], "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        found.add(parts[-1])
        else:  # Linux : bin/ffmpeg, bin/ffprobe et lib/*.so.N (nom attendu par l'éditeur de liens)
            lib.mkdir(parents=True, exist_ok=True)
            with tarfile.open(arc) as t:
                members = {m.name: m for m in t.getmembers()}
                for m in members.values():
                    parts = m.name.split("/")
                    if len(parts) < 2:
                        continue
                    if parts[-2] == "bin" and parts[-1] in wanted and m.isfile():
                        with t.extractfile(m) as src, open(bin_ / parts[-1], "wb") as dst:  # type: ignore[union-attr]
                            shutil.copyfileobj(src, dst)
                        _make_exec(bin_ / parts[-1])
                        found.add(parts[-1])
                    elif parts[-2] == "lib" and re.fullmatch(r"lib\w+\.so\.\d+", parts[-1]):
                        real: tarfile.TarInfo | None = m
                        while real is not None and real.issym():  # libavcodec.so.62 -> libavcodec.so.62.28.104
                            real = members.get("/".join(parts[:-1] + [real.linkname]))
                        if real is None:
                            raise ToolError(tr("archive FFmpeg inattendue (lien de bibliothèque introuvable)."))
                        with t.extractfile(real) as src, open(lib / parts[-1], "wb") as dst:  # type: ignore[union-attr]
                            shutil.copyfileobj(src, dst)
    if not wanted <= found:
        raise ToolError(tr("archive FFmpeg inattendue : ffmpeg/ffprobe introuvables."))


def install_7zip(job: Job) -> None:
    v = SEVEN_ZIP.replace(".", "")
    base = f"https://github.com/ip7z/7zip/releases/download/{SEVEN_ZIP}/"
    bin_dir().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="otb-dl-") as tmp:
        if IS_WINDOWS:
            # 7zr.exe (autonome, format 7z seul) sert à extraire 7z.exe + 7z.dll de l'installateur officiel
            sevr = download(job, base + "7zr.exe", Path(tmp) / "7zr.exe", "7-Zip (extracteur)")
            inst = download(job, base + f"7z{v}-x64.exe", Path(tmp) / "7z-x64.exe", "7-Zip")
            job.exec_cmd([str(sevr), "x", "-y", f"-o{tmp}\\x", str(inst), "7z.exe", "7z.dll"])
            for n in ("7z.exe", "7z.dll"):
                shutil.copy2(Path(tmp) / "x" / n, bin_dir() / n)
        else:
            arc = download(job, base + (f"7z{v}-mac.tar.xz" if IS_MAC else f"7z{v}-linux-x64.tar.xz"),
                           Path(tmp) / "7z.tar.xz", "7-Zip")
            with tarfile.open(arc) as t:
                m = t.getmember("7zz")
                with t.extractfile(m) as src, open(bin_dir() / "7z", "wb") as dst:  # type: ignore[union-attr]
                    shutil.copyfileobj(src, dst)
            _make_exec(bin_dir() / "7z")


def install_libreoffice(job: Job) -> None:
    target = libreoffice_dir()
    with tempfile.TemporaryDirectory(prefix="otb-dl-", dir=data_dir()) as tmp:
        if IS_MAC:
            dmg = download(job, LIBREOFFICE_MAC, Path(tmp) / "LibreOffice.dmg", f"LibreOffice {LIBREOFFICE_VERSION}")
            job.log(tr("Installation dans votre dossier utilisateur (sans droits administrateur)…"))
            mnt, new = Path(tmp) / "volume", Path(tmp) / "lo"
            mnt.mkdir()
            new.mkdir()
            job.exec_cmd(["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint",
                          str(mnt), str(dmg)])
            try:  # ditto garde les liens symboliques et la signature de l'application
                job.exec_cmd(["/usr/bin/ditto", str(mnt / "LibreOffice.app"), str(new / "LibreOffice.app")])
            finally:
                job.exec_cmd(["/usr/bin/hdiutil", "detach", str(mnt), "-force"])
        elif IS_WINDOWS:
            v = LIBREOFFICE_VERSION
            msi = download(job, LIBREOFFICE_WIN, Path(tmp) / "LibreOffice.msi", f"LibreOffice {v}")
            job.log(tr("Installation dans votre dossier utilisateur (sans droits administrateur)…"))
            new = Path(tmp) / "lo"
            # installation « administrative » : simple extraction des fichiers, sans rien modifier au système
            job.exec_cmd(["msiexec", "/a", str(msi), "/qn", f"TARGETDIR={new}"])
        else:
            arc = download(job, LIBREOFFICE_LINUX, Path(tmp) / "LibreOffice.tar.gz", f"LibreOffice {LIBREOFFICE_VERSION}")
            job.log(tr("Installation dans votre dossier utilisateur (sans droits administrateur)…"))
            new = Path(tmp) / "lo"
            _extract_debs(job, arc, new)
            arc.unlink()
        if not _find_soffice(new):
            raise ToolError(tr("installation de LibreOffice incomplète (soffice introuvable)."))
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        new.rename(target)


def _extract_debs(job: Job, archive: Path, dest: Path) -> None:
    """Décompresse les paquets .deb officiels (format « ar » + data.tar.xz) sans dpkg ni droits administrateur."""
    import io

    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as t:
        debs = [m for m in t.getmembers() if m.name.endswith(".deb") and not any(k in m.name for k in LO_SKIP)]
        for i, m in enumerate(debs):
            job.check()
            job.fraction(i / len(debs))
            data = t.extractfile(m).read()  # type: ignore[union-attr]
            if data[:8] != b"!<arch>\n":
                raise ToolError(tr("paquet LibreOffice illisible : {name}", name=m.name))
            pos = 8
            while pos + 60 <= len(data):
                name = data[pos:pos + 16].decode("ascii", "replace").strip().rstrip("/")
                size = int(data[pos + 48:pos + 58].decode("ascii").strip())
                if name.startswith("data.tar"):
                    with tarfile.open(fileobj=io.BytesIO(data[pos + 60:pos + 60 + size])) as inner:
                        inner.extractall(dest, filter="data")  # refuse les chemins hors du dossier
                pos += 60 + size + (size & 1)


def _find_soffice(root: Path) -> str | None:
    if not root.is_dir():
        return None
    exe = "soffice.exe" if IS_WINDOWS else "soffice"
    for pattern in (f"program/{exe}", f"*/program/{exe}", f"opt/*/program/{exe}", f"*/*/program/{exe}",
                    "LibreOffice.app/Contents/MacOS/soffice"):
        for hit in root.glob(pattern):
            if hit.is_file():
                return str(hit)
    return None


def bundled_soffice() -> str | None:
    """LibreOffice livré avec l'application, sinon celui installé depuis Aide › Composants."""
    return _find_soffice(resources_dir() / "libreoffice") or _find_soffice(libreoffice_dir())


# --------------------------------------------------------------------------- catalogue


@dataclass
class Component:
    key: str
    name: str
    use: str
    size: str
    exes: tuple[str, ...]
    installer: Callable[[Job], None]
    auto: bool  # installation silencieuse au premier besoin (petite taille)

    def installed(self) -> bool:
        return all(find_exe(e) for e in self.exes)


COMPONENTS: dict[str, Component] = {
    "ffmpeg": Component("ffmpeg", "FFmpeg", N_("outils vidéo et audio"), "≈ 60 Mo" if not IS_WINDOWS else "≈ 190 Mo",
                        ("ffmpeg", "ffprobe"), install_ffmpeg, True),
    "7zip": Component("7zip", "7-Zip", N_("archives 7Z et RAR, ZIP protégés"), "≈ 2 Mo",
                      ("7z",), install_7zip, True),
    "libreoffice": Component("libreoffice", "LibreOffice", N_("Word, Excel, PowerPoint ↔ PDF"), "≈ 300 Mo",
                             ("soffice",), install_libreoffice, False),
}


def localize() -> None:
    """Usage et taille des composants dans la langue de l'interface (appelé une fois par tools.load_all)."""
    for c in COMPONENTS.values():
        c.use = tr(c.use)
        c.size = c.size.replace("Mo", tr("Mo"))


EXE_TO_COMPONENT = {"ffmpeg": "ffmpeg", "ffprobe": "ffmpeg", "7z": "7zip", "7zz": "7zip", "7za": "7zip",
                    "soffice": "libreoffice"}


def get_component(key: str):
    """Composant (programme) ou modèle d'IA, par sa clé (BatchTool.needs_install)."""
    if key in COMPONENTS:
        return COMPONENTS[key]
    from .ai_models import MODELS

    return MODELS[key]


_INSTALL_LOCK = threading.Lock()  # deux outils lancés coup sur coup n'installent pas le même composant ensemble


def ensure(name: str, job: Job | None) -> str | None:
    """Chemin de l'exécutable ; s'il manque et qu'un composant léger le fournit, l'installe pendant la tâche."""
    exe = find_exe(name)
    if exe or job is None:
        return exe
    comp = COMPONENTS.get(EXE_TO_COMPONENT.get(name, ""))
    if comp is None or not comp.auto or OFFLINE:
        return None
    with _INSTALL_LOCK:
        exe = find_exe(name)  # installé par une autre tâche pendant l'attente
        if exe:
            return exe
        return _auto_install(comp, name, job)


def _auto_install(comp: "Component", name: str, job: Job) -> str | None:
    job.log(tr("Première utilisation : installation automatique de {name} ({size}), une seule fois.", name=comp.name, size=comp.size))
    comp.installer(job)
    job.fraction(0)
    exe = find_exe(name)
    if exe:
        job.log(tr("✔ {name} installé.", name=comp.name))
    return exe


# --------------------------------------------------------------------------- langues d'OCR


def tessdata_dirs() -> list[Path]:
    dirs = [resources_dir() / "tessdata", tessdata_dir()]
    if env := os.environ.get("TESSDATA_PREFIX"):
        dirs.append(Path(env))
    dirs += [Path(p) for p in ("/usr/share/tessdata", "/usr/share/tesseract-ocr/5/tessdata",
                               "/usr/share/tesseract-ocr/4.00/tessdata", "/usr/local/share/tessdata",
                               r"C:\Program Files\Tesseract-OCR\tessdata")]
    return [d for d in dirs if d.is_dir()]


def available_langs() -> set[str]:
    return {p.stem for d in tessdata_dirs() for p in d.glob("*.traineddata")} - {"osd", "equ"}


def prepare_tessdata(job: Job | None, langs: list[str]) -> Path:
    """Dossier contenant toutes les langues demandées (+ pdf.ttf) ; télécharge ce qui manque (1 à 15 Mo/langue)."""
    for d in tessdata_dirs():
        if all((d / f"{lg}.traineddata").is_file() for lg in langs) and (d / "pdf.ttf").is_file():
            return d
    user = tessdata_dir()
    user.mkdir(parents=True, exist_ok=True)
    for lg in langs:
        dest = user / f"{lg}.traineddata"
        if dest.is_file():
            continue
        src = next((d / dest.name for d in tessdata_dirs() if (d / dest.name).is_file()), None)
        if src:
            shutil.copy2(src, dest)
        else:
            download(job, TESSDATA_URL.format(lg), dest, tr("langue d'OCR « {lg} »", lg=lg))
    if not (user / "pdf.ttf").is_file():
        src = next((d / "pdf.ttf" for d in tessdata_dirs() if (d / "pdf.ttf").is_file()), None)
        if src:
            shutil.copy2(src, user / "pdf.ttf")
        else:
            download(job, PDF_TTF_URL, user / "pdf.ttf", tr("police de l'OCR"))
    return user


def status() -> list[tuple[Component, bool, str]]:
    res = []
    for c in COMPONENTS.values():
        exe = find_exe(c.exes[0])
        where = ""
        if exe:
            p = Path(exe).resolve()
            ours = (data_dir().resolve(), app_dir().resolve(), resources_dir().resolve())
            where = tr("intégré à OpenToolbox") if any(d in p.parents for d in ours) else tr("installé sur le système")
        res.append((c, bool(exe) and c.installed(), where))
    return res

