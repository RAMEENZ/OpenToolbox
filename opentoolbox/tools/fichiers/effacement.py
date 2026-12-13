"""Fichiers (v1.5) : effacement sécurisé."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from ...core import BatchTool, Opt, ToolError, human_size
from .. import register
from ...i18n import tr

CAT = "Fichiers"
CHUNK = 1 << 20


def _system_dirs() -> list[Path]:
    """Dossiers du système et des programmes installés : jamais effacés en bloc."""
    if os.name == "nt":
        raw = [os.environ.get(k) for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
                                           "ProgramData")]
    else:
        raw = ["/bin", "/boot", "/etc", "/lib", "/lib64", "/opt", "/sbin", "/usr", "/System", "/Library",
               "/Applications"]  # pas /var ni /private : les dossiers temporaires y sont (macOS)
    out = []
    for d in filter(None, raw):
        try:
            out.append(Path(d).resolve())
        except OSError:
            pass
    return out


def _protected(p: Path) -> bool:
    """Dossiers qu'on refuse d'effacer en bloc : racines, dossier personnel et ses dossiers standards."""
    try:
        r = p.resolve()
    except OSError:
        return True
    home = Path.home().resolve()
    if r == Path(r.anchor) or r == home or len(r.parts) <= 2:
        return True
    if any(r == s or r.is_relative_to(s) for s in _system_dirs()):  # ex. C:\Windows\System32, /usr/lib
        return True
    return r.parent == home and r.name in {"Documents", "Desktop", "Bureau", "Downloads", "Téléchargements", "Pictures",
                                           "Images", "Music", "Musique", "Videos", "Vidéos", ".config", ".local",
                                           "AppData", "OneDrive"}


def shred_file(job, p: Path, passes: int) -> int:
    size = p.stat().st_size
    if size:
        with open(p, "r+b", buffering=0) as f:
            for k in range(passes):
                f.seek(0)
                left = size
                zeros = passes > 1 and k == passes - 1  # dernière passe à zéro quand il y en a plusieurs
                while left > 0:
                    job.check()
                    n = min(CHUNK, left)
                    f.write(bytes(n) if zeros else secrets.token_bytes(n))
                    left -= n
                f.flush()
                os.fsync(f.fileno())
            f.truncate(0)
            os.fsync(f.fileno())
    # renommer avant de supprimer : le nom d'origine ne reste pas dans le répertoire
    tmp = p.with_name(secrets.token_hex(8))
    p.rename(tmp)
    tmp.unlink()
    return size


@register
class SecureDelete(BatchTool):
    id = "secure-delete"
    name = "Effacement sécurisé"
    category = CAT
    description = ("Supprime définitivement des fichiers en écrasant leur contenu avant suppression (sans passer par "
                   "la corbeille). Efficace sur disque dur et clé USB ; sur un SSD, préférez le chiffrement du disque.")
    keywords = "effacer définitivement supprimer sécurisé écraser shred broyer confidentiel destruction irrécupérable"
    accept_dirs = True
    writes_output = False
    mcp_exclude = True  # jamais proposé aux assistants IA : irréversible
    run_label = "Effacer définitivement"
    drop_text = "Déposez les fichiers ou dossiers à détruire"
    options = [
        Opt("passes", "Écrasement", "choice", 1, [(1, "1 passe aléatoire (suffisant sur les disques actuels)"),
                                                  (3, "3 passes (2 aléatoires + zéros)"), (7, "7 passes (très lent)")]),
        Opt("confirm", "Je comprends que ces fichiers seront détruits sans possibilité de les récupérer", "bool", False),
    ]

    def validate(self, o):
        if not o["confirm"]:
            return tr("Cochez la case de confirmation : l'effacement est irréversible.")
        return None

    def process(self, job, path, o, out):
        if path.is_symlink():
            path.unlink()  # on supprime le lien, jamais sa cible
            job.log(tr("Lien supprimé : {path}", path=path))
            return None
        if path.is_dir():
            if _protected(path):
                raise ToolError(tr("dossier protégé, effacement refusé : {path}", path=path))
            files = []
            for root, dirs, names in os.walk(path, followlinks=False):
                r = Path(root)
                # jonctions Windows et liens : on supprime le lien, jamais ce vers quoi il pointe
                links = [d for d in dirs if (r / d).is_symlink() or getattr(r / d, "is_junction", lambda: False)()]
                for d in links:
                    dirs.remove(d)
                    files.append(r / d)
                files += [r / n for n in names]
            total = sum(p.stat().st_size for p in files if p.is_file() and not p.is_symlink()) or 1
            done = 0
            for p in files:
                job.check()
                if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
                    os.unlink(p) if p.is_symlink() else os.rmdir(p)  # retire la jonction, pas son contenu
                    continue
                done += shred_file(job, p, o["passes"])
                job.fraction(done / total)
            for d in sorted((Path(r) / n for r, ds, _ in os.walk(path) for n in ds), key=lambda d: len(d.parts),
                            reverse=True):
                d.rmdir()
            path.rmdir()
            job.log(tr("✔ Dossier détruit : {path} ({len_files} fichier(s), {human_size_done})", path=path, len_files=len(files), human_size_done=human_size(done)))
            return None
        size = shred_file(job, path, o["passes"])
        job.log(tr("✔ Détruit : {path} ({human_size_size})", path=path, human_size_size=human_size(size)))
        return None
