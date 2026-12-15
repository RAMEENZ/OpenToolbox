"""Conversions bureautiques par Microsoft Office (Word, Excel, PowerPoint) quand il est installé sous Windows.

Rendu le plus fidèle pour les fichiers Office ; LibreOffice reste le moteur de secours (et le seul sous Linux).
Sécurité : macros désactivées de force, fichiers ouverts en lecture seule, mot de passe factice (un document
protégé échoue au lieu d'ouvrir une fenêtre bloquante), délai maximal avec arrêt de l'instance lancée, et jamais
de document qui charge des ressources extérieures (remote_resources : il passe par LibreOffice).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from functools import lru_cache
from pathlib import Path

from ...core import ToolError, _popen_kwargs
from ...i18n import tr

TIMEOUT = 300  # secondes par fichier

# extension d'entrée → application
APP_FOR = {**{e: "word" for e in ("doc", "docx", "docm", "dot", "dotx", "odt", "rtf", "txt", "html", "htm", "pdf",
                                   "xml", "wpd")},
           **{e: "excel" for e in ("xls", "xlsx", "xlsm", "xlsb", "ods", "csv")},
           **{e: "powerpoint" for e in ("ppt", "pptx", "pptm", "pps", "ppsx", "odp")}}
# (application, format cible) → code de format Office (pdf : export dédié)
FORMATS = {
    ("word", "pdf"): 17, ("word", "docx"): 16, ("word", "odt"): 23, ("word", "rtf"): 6, ("word", "txt"): 2,
    ("word", "html"): 10,
    ("excel", "pdf"): 0, ("excel", "xlsx"): 51, ("excel", "ods"): 60, ("excel", "csv"): 62,
    ("powerpoint", "pdf"): 32, ("powerpoint", "pptx"): 24, ("powerpoint", "odp"): 35,
}
PROGIDS = {"word": "Word.Application", "excel": "Excel.Application", "powerpoint": "PowerPoint.Application"}
PROCESS = {"word": "WINWORD", "excel": "EXCEL", "powerpoint": "POWERPNT"}
NAMES = {"word": "Word", "excel": "Excel", "powerpoint": "PowerPoint"}

SCRIPT = r"""param([string]$App, [string]$In, [string]$Out, [int]$Fmt, [string]$PidFile)
$ErrorActionPreference = 'Stop'
$pw = 'otb-pas-de-mot-de-passe'
$before = @(Get-Process -Name $PROC -ErrorAction SilentlyContinue | ForEach-Object Id)
$a = $null
try {
  $a = New-Object -ComObject $PROGID
  $new = @(Get-Process -Name $PROC -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } | ForEach-Object Id)
  Set-Content -LiteralPath $PidFile -Value ($new -join ',')
  $a.AutomationSecurity = 3   # msoAutomationSecurityForceDisable : aucune macro ne s'exécute
  if ($App -eq 'word') {
    $a.Visible = $false; $a.DisplayAlerts = 0
    # ConfirmConversions=faux, ReadOnly=vrai, AddToRecentFiles=faux, mots de passe factices
    $d = $a.Documents.Open($In, $false, $true, $false, $pw, $pw)
    if ($Fmt -eq 17) { $d.ExportAsFixedFormat($Out, 17) }
    elseif ($Fmt -eq 2) { $d.SaveAs2($Out, 2, $false, '', $false, '', $false, $false, $false, $false, $false, 65001) }
    else { $d.SaveAs2($Out, $Fmt) }
    $d.Close(0)
  } elseif ($App -eq 'excel') {
    $a.Visible = $false; $a.DisplayAlerts = $false; $a.AskToUpdateLinks = $false
    $w = $a.Workbooks.Open($In, 0, $true, [Type]::Missing, $pw)
    if ($Fmt -eq 0) { $w.ExportAsFixedFormat(0, $Out) } else { $w.SaveAs($Out, $Fmt) }
    $w.Close($false)
  } else {
    $p = $a.Presentations.Open($In + '::' + $pw + '::', -1, 0, 0)   # lecture seule, sans fenêtre
    $p.SaveAs($Out, $Fmt)
    $p.Close()
  }
} catch {
  [Console]::Error.WriteLine($_.Exception.Message)
  exit 1
} finally {
  if ($a -ne $null) {
    # PowerPoint n'a qu'une instance : on ne le ferme pas s'il était déjà ouvert par l'utilisateur
    if ($App -ne 'powerpoint' -or $before.Count -eq 0) { try { $a.Quit() } catch {} }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($a)
  }
}
exit 0
"""


@lru_cache(maxsize=1)
def office_apps() -> frozenset[str]:
    """Applications Microsoft Office pilotables sur cet ordinateur (vide hors Windows)."""
    # sys.platform plutôt que IS_WINDOWS : mypy vérifie alors aussi ce module depuis Linux (CI)
    if sys.platform != "win32" or os.environ.get("OPENTOOLBOX_NO_MSOFFICE"):
        return frozenset()
    import winreg

    found = set()
    for app, prog in PROGIDS.items():
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\CLSID") as k:
                clsid = winreg.QueryValue(k, None)
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"CLSID\{clsid}\LocalServer32") as k:
                server = winreg.QueryValue(k, None).split(" /")[0].strip('"')
            if Path(server).is_file():
                found.add(app)
        except OSError:
            continue
    return frozenset(found)


def office_can(path: Path, target: str) -> bool:
    """Office installé sait convertir ce format (sans regarder le contenu du fichier)."""
    app = APP_FOR.get(path.suffix.lower().lstrip("."))
    return bool(app and app in office_apps() and (app, target) in FORMATS)


def can_convert(path: Path, target: str) -> bool:
    return office_can(path, target) and not remote_resources(path)


# Vérifié avec Word 2016+ (macros désactivées, lecture seule) : un modèle distant (docx, rtf) et une image liée (docx)
# sont téléchargés à l'ouverture, par WebDAV : un chemin \\serveur\partage livrerait l'empreinte NTLM de la session.
# Un champ INCLUDEPICTURE bloque Word jusqu'au délai maximal. LibreOffice ne charge rien (tests/office_links_test.py).
FIELDS = re.compile(rb"\\\*\\template|includepicture|includetext|attachedtemplate|ddeauto", re.I)
REMOTE = re.compile(rb"(?:https?|ftp|file)://|\\\\\w", re.I)  # adresse ou chemin réseau \\serveur
LEGACY = {"doc", "dot", "xls", "ppt", "pps", "wpd"}  # binaires : pas d'analyse fine, toute adresse compte
MAX_SCAN = 64 << 20  # au-delà : non analysé, donc confié à LibreOffice


XLINK = "{http://www.w3.org/1999/xlink}href"
TEXT_A = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}a"  # lien hypertexte OpenDocument : jamais chargé


def remote_resources(path: Path) -> bool:
    """Word, Excel ou PowerPoint chargeraient-ils quelque chose hors du fichier (modèle, image ou objet liés, champ) ?"""
    import xml.etree.ElementTree as ET

    try:
        if zipfile.is_zipfile(path):  # OOXML et OpenDocument
            with zipfile.ZipFile(path) as z:
                budget = MAX_SCAN  # pour toute l'archive : des milliers de parties très compressées figeraient l'analyse
                for info in z.infolist():
                    if not info.filename.endswith((".rels", ".xml")):
                        continue
                    budget -= info.file_size
                    if budget < 0:
                        return True
                    data = z.read(info)
                    # vrai analyseur XML : guillemets simples, UTF-16, &#69; ne passent pas (une expression les ratait)
                    root = ET.fromstring(data)  # noqa: S314 (expat borne les expansions d'entités)
                    for el in root.iter():
                        if el.get("TargetMode") == "External" and not el.get("Type", "").endswith("/hyperlink"):
                            return True  # OOXML : cible hors du fichier
                        href = el.get(XLINK)
                        if href and el.tag != TEXT_A and REMOTE.match(href.strip().encode()):
                            return True  # OpenDocument : image ou objet liés
                    if FIELDS.search(data) or FIELDS.search(data.replace(b"\x00", b"")):
                        return True
            return False
        if path.stat().st_size > MAX_SCAN:
            return True
        data = path.read_bytes()
        if data.startswith(b"PK\x03\x04"):  # zip abîmé : Word le « répare » et lirait ses liens, que l'on n'a pas vus
            return True
        flat = data.replace(b"\x00", b"")  # textes UTF-16 des formats binaires
        if FIELDS.search(data) or FIELDS.search(flat):
            return True
        return path.suffix.lower().lstrip(".") in LEGACY and bool(REMOTE.search(data) or REMOTE.search(flat))
    except Exception:  # noqa: BLE001 — illisible (zip, XML, compression) : LibreOffice, qui refusera proprement
        return True


def _kill(pids: str) -> None:
    for pid in filter(None, pids.split(",")):
        subprocess.run(["taskkill", "/PID", pid.strip(), "/F", "/T"], capture_output=True, **_popen_kwargs())


def ms_office_convert(job, path: Path, target: str, dest: Path) -> Path:
    """Convertit path vers dest (format target : pdf, docx, xlsx…) avec Word, Excel ou PowerPoint."""
    app = APP_FOR[path.suffix.lower().lstrip(".")]
    fmt = FORMATS[(app, target)]
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    with tempfile.TemporaryDirectory(prefix="otb-office-") as tmp:
        script = Path(tmp) / "convertir.ps1"
        script.write_text(SCRIPT.replace("$PROGID", f"'{PROGIDS[app]}'").replace("$PROC", f"'{PROCESS[app]}'"),
                          encoding="utf-8-sig")
        pidfile = Path(tmp) / "pid.txt"
        out = Path(tmp) / f"resultat.{target}"
        args = [str(exe), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script),
                "-App", app, "-In", str(path.resolve()), "-Out", str(out), "-Fmt", str(fmt), "-PidFile", str(pidfile)]
        with tempfile.TemporaryFile() as err:
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=err, stdin=subprocess.DEVNULL,
                                    cwd=tmp, **_popen_kwargs())
            t0 = time.monotonic()
            while proc.poll() is None:
                if job is not None and job.cancelled or time.monotonic() - t0 > TIMEOUT:
                    proc.kill()
                    if pidfile.exists():
                        _kill(pidfile.read_text(encoding="utf-8-sig").strip())
                    if job is not None:
                        job.check()
                    raise ToolError(tr("{NAMES} ne répond plus (plus de {TIMEOUT} min) : conversion abandonnée.", NAMES=NAMES[app], TIMEOUT=TIMEOUT // 60))
                time.sleep(0.2)
            err.seek(0)
            msg = err.read().decode("utf-8", "replace").strip()
        if proc.returncode != 0 or not out.is_file():
            low = msg.lower()
            if "password" in low or "mot de passe" in low:
                raise ToolError(tr("document protégé par un mot de passe."))
            raise ToolError(tr("{NAMES} n'a pas pu convertir ce fichier : {v}", NAMES=NAMES[app], v=msg.splitlines()[-1] if msg else '?'))
        dest.write_bytes(out.read_bytes())
    if job is not None:
        job.log(tr("{name} : converti avec Microsoft {NAMES}.", name=path.name, NAMES=NAMES[app]))
    return dest
