"""Fichiers (v1.5) : effacement sécurisé."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from ..core import BatchTool, Opt, ToolError, human_size
from . import register

CAT = "Fichiers"
CHUNK = 1 << 20


def _protected(p: Path) -> bool:
    """Dossiers qu'on refuse d'effacer en bloc : racines, dossier personnel et ses dossiers standards."""
    try:
        r = p.resolve()
    except OSError:
        return True
    home = Path.home().resolve()
    if r == Path(r.anchor) or r == home or len(r.parts) <= 2:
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
            return "Cochez la case de confirmation : l'effacement est irréversible."
        return None

    def process(self, job, path, o, out):
        if path.is_symlink():
            path.unlink()  # on supprime le lien, jamais sa cible
            job.log(f"Lien supprimé : {path}")
            return None
        if path.is_dir():
            if _protected(path):
                raise ToolError(f"dossier protégé, effacement refusé : {path}")
            files = [p for p in path.rglob("*") if p.is_file() or p.is_symlink()]
            total = sum(p.stat().st_size for p in files if p.is_file() and not p.is_symlink()) or 1
            done = 0
            for p in files:
                job.check()
                if p.is_symlink():
                    p.unlink()
                    continue
                done += shred_file(job, p, o["passes"])
                job.fraction(done / total)
            for d in sorted((d for d in path.rglob("*") if d.is_dir()), key=lambda d: len(d.parts), reverse=True):
                d.rmdir()
            path.rmdir()
            job.log(f"✔ Dossier détruit : {path} ({len(files)} fichier(s), {human_size(done)})")
            return None
        size = shred_file(job, path, o["passes"])
        job.log(f"✔ Détruit : {path} ({human_size(size)})")
        return None
