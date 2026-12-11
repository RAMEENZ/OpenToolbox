"""Mises à jour intégrées : vérifie la dernière version publiée sur GitHub, la télécharge, la vérifie (SHA-256)
et remplace le dossier de l'application au redémarrage, sans rien perdre (réglages et données sont ailleurs).

Seule la version compilée (dossier portable Linux ou Windows) se met à jour ainsi ; depuis les sources : git pull.
Aucune vérification n'est faite sans l'accord de l'utilisateur, ni jamais quand OpenToolbox est piloté par une IA.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .core import APP_NAME, APP_VERSION, IS_MAC, IS_WINDOWS, Job, ToolError, _popen_kwargs, bundle_root, data_dir

REPO = "RAMEENZ/OpenToolbox"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = ("OpenToolbox-windows.zip" if IS_WINDOWS else "OpenToolbox-macos-arm64.zip" if IS_MAC
         else "OpenToolbox-linux-x86_64.tar.gz")
EXE = "OpenToolbox.exe" if IS_WINDOWS else "Contents/MacOS/OpenToolbox" if IS_MAC else "OpenToolbox"
CHECK_EVERY = 24 * 3600  # vérification automatique : une fois par jour au plus


def parse_version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


@dataclass
class Release:
    version: str
    notes: str
    page: str
    url: str
    size: int
    sha256: str

    @property
    def newer(self) -> bool:
        return parse_version(self.version) > parse_version(APP_VERSION)


def can_self_update() -> str | None:
    """None si la mise à jour intégrée est possible, sinon la raison."""
    if not getattr(sys, "frozen", False):
        return "vous utilisez la version de développement : mettez-la à jour avec « git pull »."
    if not (IS_WINDOWS or IS_MAC or sys.platform.startswith("linux")):
        return "mise à jour intégrée disponible seulement sous Windows, macOS et Linux."
    # vrai essai d'écriture : sous Windows, os.access ignore les droits (ACL) et répond « oui » pour Program Files
    for d in (bundle_root().parent, bundle_root()):
        try:
            tempfile.TemporaryFile(dir=d).close()
        except OSError:
            return (f"le dossier d'installation ({bundle_root()}) est protégé en écriture : téléchargez la nouvelle "
                    "version depuis la page GitHub.")
    return None


def latest_release() -> Release:
    from .components import UA, check_online

    check_online("La vérification des mises à jour")
    req = urllib.request.Request(API, headers={**UA, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (adresse fixe, https)
            data = json.load(r)
    except OSError as e:
        raise ToolError(f"impossible de joindre GitHub : {e}. Vérifiez la connexion Internet.")
    asset = next((a for a in data.get("assets", []) if a.get("name") == ASSET), None)
    if asset is None:
        raise ToolError(f"la version {data.get('tag_name', '?')} ne contient pas de fichier pour ce système ({ASSET}).")
    url = str(asset.get("browser_download_url", ""))
    if not url.startswith("https://"):
        raise ToolError("adresse de téléchargement non sécurisée : mise à jour refusée.")
    digest = str(asset.get("digest") or "")
    version = str(data.get("tag_name", "")).lstrip("v")
    if not re.fullmatch(r"\d+(\.\d+){0,3}", version):  # sert aussi à nommer un dossier : rien d'autre que 1.2.3
        raise ToolError(f"numéro de version inattendu ({version[:40]!r}) : mise à jour refusée.")
    return Release(version=version, notes=str(data.get("body") or ""),
                   page=str(data.get("html_url") or f"https://github.com/{REPO}/releases"), url=url,
                   size=int(asset.get("size") or 0),
                   sha256=digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else "")


def updates_dir() -> Path:
    return data_dir() / "update"


def staging_path(version: str) -> Path:
    """Dossier de la nouvelle version, à côté de l'actuelle (même disque : remplacement instantané)."""
    return bundle_root().parent / f".{APP_NAME}-mise-a-jour-{version}"


def _sha256(path: Path, job: Job | None = None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            if job is not None:
                job.check()
            h.update(block)
    return h.hexdigest()


def _marker() -> Path:
    """Trace (dans le dossier de données de l'utilisateur) de la version préparée par l'application elle-même :
    un dossier « .OpenToolbox-mise-a-jour-* » simplement déposé à côté de l'application n'est jamais installé."""
    return updates_dir() / "preparee.json"


def _record_stage(stage: Path, version: str) -> None:
    _marker().write_text(json.dumps({"path": str(stage), "version": version, "exe": _sha256(stage / EXE)}),
                         encoding="utf-8")


def _extract(job: Job, archive: Path, dest: Path) -> Path:
    """Décompresse dans dest et renvoie le dossier qui contient l'exécutable."""
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            for n in z.namelist():
                if not (dest / n).resolve().is_relative_to(root):
                    raise ToolError(f"archive de mise à jour suspecte ({n}) : refusée.")
            if not IS_MAC:
                z.extractall(dest)
        if IS_MAC:  # ditto garde les liens symboliques, les droits et les signatures de l'application
            job.exec_cmd(["/usr/bin/ditto", "-x", "-k", archive, dest])
    else:
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")  # refuse les chemins hors du dossier et les liens dangereux
    job.check()
    if IS_MAC:
        found = [p for p in dest.rglob("*.app") if (p / EXE).is_file()]
    else:
        found = [p.parent for p in dest.rglob(EXE) if p.is_file() and (p.parent / "_internal").is_dir()]
    if len(found) != 1:
        raise ToolError("archive de mise à jour inattendue (application introuvable).")
    return found[0]


def download_and_prepare(job: Job, rel: Release) -> Path:
    """Télécharge, vérifie et décompresse la nouvelle version ; renvoie son dossier, prêt à remplacer l'actuel."""
    from .components import download

    reason = can_self_update()
    if reason:
        raise ToolError(reason)
    updates_dir().mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(bundle_root().parent).free
    if rel.size and free < rel.size * 3:  # archive + dossier décompressé
        raise ToolError("pas assez d'espace disque pour la mise à jour.")
    archive = updates_dir() / ASSET
    archive.unlink(missing_ok=True)
    job.segment(0, 1)
    if not rel.sha256:  # GitHub publie l'empreinte de chaque fichier : sans elle, on ne télécharge rien
        raise ToolError("aucune empreinte publiée pour cette version : mise à jour refusée par sécurité.")
    try:
        # l'empreinte publiée par GitHub est vérifiée pendant le téléchargement (fichier supprimé si elle diffère)
        download(job, rel.url, archive, f"{APP_NAME} {rel.version}", sha256=rel.sha256)
        if rel.size and archive.stat().st_size != rel.size:
            raise ToolError("téléchargement incomplet : réessayez.")
        stage = staging_path(rel.version)
        shutil.rmtree(stage, ignore_errors=True)
        job.log("Décompression…")
        # nom court : les chemins les plus longs de l'application frôlent la limite Windows de 260 caractères
        tmp = Path(tempfile.mkdtemp(prefix=".otb-x-", dir=bundle_root().parent))
        try:
            app = _extract(job, archive, tmp)
            app.rename(stage)
            _record_stage(stage, rel.version)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    finally:
        archive.unlink(missing_ok=True)
    job.log(f"✔ Version {rel.version} prête : elle sera installée au redémarrage.")
    return stage


# --------------------------------------------------------------------------- remplacement au redémarrage

LINUX_SCRIPT = r"""#!/bin/sh
# Mise à jour d'OpenToolbox : attend la fermeture, remplace le dossier, relance. Écrit par l'application.
PID={pid}; APP={app}; NEW={new}; OLD={app}.ancienne-version
i=0
while kill -0 "$PID" 2>/dev/null; do sleep 0.5; i=$((i+1)); [ $i -gt 240 ] && exit 1; done
rm -rf "$OLD"
if mv "$APP" "$OLD"; then
  if mv "$NEW" "$APP"; then rm -rf "$OLD"; else mv "$OLD" "$APP"; fi
fi
if [ {relaunch} = 1 ]; then cd "$HOME"; if [ -d "$APP/Contents" ]; then open "$APP"; else nohup "$APP/OpenToolbox" >/dev/null 2>&1 & fi; fi
rm -f "$0"
"""

WINDOWS_SCRIPT = r"""# Mise à jour d'OpenToolbox : attend la fermeture, remplace le dossier, relance. Écrit par l'application.
$ErrorActionPreference = 'SilentlyContinue'
$app = {app}; $new = {new}; $old = $app + '.ancienne-version'
Wait-Process -Id {pid} -Timeout 120
Start-Sleep -Milliseconds 800
Remove-Item -LiteralPath $old -Recurse -Force
$moved = $false
for ($i = 0; $i -lt 30 -and -not $moved; $i++) {{  # un antivirus peut verrouiller un fichier quelques secondes
  try {{ Move-Item -LiteralPath $app -Destination $old -ErrorAction Stop; $moved = $true }} catch {{ Start-Sleep 1 }}
}}
if ($moved) {{
  try {{ Move-Item -LiteralPath $new -Destination $app -ErrorAction Stop; Remove-Item -LiteralPath $old -Recurse -Force }}
  catch {{ Move-Item -LiteralPath $old -Destination $app }}
}}
if ({relaunch} -eq 1) {{ Start-Process -FilePath (Join-Path $app 'OpenToolbox.exe') -WorkingDirectory $app }}
Remove-Item -LiteralPath $PSCommandPath -Force
"""


def _sh(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def _ps(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def launch_installer(stage: Path, relaunch: bool = True) -> None:
    """Lance le script de remplacement, qui attend la fermeture de l'application ; à appeler juste avant de quitter."""
    updates_dir().mkdir(parents=True, exist_ok=True)
    app = bundle_root()
    if IS_WINDOWS:
        script = updates_dir() / "installer.ps1"
        script.write_text(WINDOWS_SCRIPT.format(pid=os.getpid(), app=_ps(str(app)), new=_ps(str(stage)),
                                               relaunch=int(relaunch)),
                          encoding="utf-8-sig")
        # cwd hors du dossier de l'application : sinon PowerShell le garde ouvert et ne peut pas le déplacer
        # (cas habituel : OpenToolbox.exe lancé d'un double-clic a son propre dossier comme dossier courant)
        powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        cmd = [str(powershell) if powershell.is_file() else "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
               "-WindowStyle", "Hidden", "-File", str(script)]
        # surtout pas DETACHED_PROCESS : sans console, powershell.exe quitte aussitôt (code 0) sans lancer le script,
        # et la mise à jour n'était jamais installée. CREATE_NO_WINDOW lui donne une console invisible.
        # BREAKAWAY_FROM_JOB : survivre à l'application si elle tourne dans un « job » Windows (refusé parfois)
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(cmd, close_fds=True, cwd=updates_dir(),
                             creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB)
        except OSError:
            subprocess.Popen(cmd, close_fds=True, cwd=updates_dir(), creationflags=flags)
    else:
        script = updates_dir() / "installer.sh"
        script.write_text(LINUX_SCRIPT.format(pid=os.getpid(), app=_sh(str(app)), new=_sh(str(stage)),
                                             relaunch=int(relaunch)),
                          encoding="utf-8")
        script.chmod(0o700)
        subprocess.Popen(["/bin/sh", str(script)], start_new_session=True, stdin=subprocess.DEVNULL, cwd=updates_dir(),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_popen_kwargs())


def pending_stage() -> Path | None:
    """Nouvelle version téléchargée et vérifiée par l'application (si l'utilisateur a choisi « plus tard »)."""
    try:
        info = json.loads(_marker().read_text(encoding="utf-8"))
        p, version = Path(info["path"]), str(info["version"])
        if (p != staging_path(version) or parse_version(version) <= parse_version(APP_VERSION)
                or not (p / EXE).is_file() or _sha256(p / EXE) != info["exe"]):
            return None
        return p
    except (OSError, ValueError, KeyError, TypeError):
        return None


def cleanup_old() -> None:
    """Supprime les restes : versions préparées dépassées, ancienne version laissée par un remplacement."""
    if not getattr(sys, "frozen", False):
        return
    parent = bundle_root().parent
    for p in parent.glob(f".{APP_NAME}-mise-a-jour-*"):
        if parse_version(p.name.rsplit("-", 1)[-1]) <= parse_version(APP_VERSION):
            shutil.rmtree(p, ignore_errors=True)
    if pending_stage() is None:
        _marker().unlink(missing_ok=True)
    for p in [*parent.glob(f".{APP_NAME}-extraction-*"), *parent.glob(".otb-x-*")]:
        try:
            if time.time() - p.stat().st_mtime > 3600:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass
    shutil.rmtree(Path(str(bundle_root()) + ".ancienne-version"), ignore_errors=True)
