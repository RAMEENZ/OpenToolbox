"""Outils et traitement par lots, sans interface : options déclaratives (Opt), Tool, BatchTool, run_batch."""
from __future__ import annotations

import shutil
import tempfile
import threading
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable


from .base import STAGE_PREFIX, Cancelled, ToolError, human_size, unique_path
from .jobs import Job
from ..i18n import tr

if TYPE_CHECKING:  # annotation seulement : ce module ne dépend pas des widgets
    from PySide6.QtWidgets import QWidget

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


# --------------------------------------------------------------------------- outils


class Tool:
    id: str = ""
    name: str = ""
    category: str = ""
    description: str = ""
    keywords: str = ""
    icon: str = ""  # emoji de l'outil (sinon tools.ICONS, puis l'icône de la catégorie)
    sensitive: bool = False  # résultat confidentiel (mot de passe) : copié sans entrer dans les historiques
    # pourquoi l'outil a besoin d'Internet (texte affiché, à entourer de N_) ; vide : fonctionne hors ligne,
    # ce que vérifie tests/offline_test.py avec le réseau coupé
    online: str = ""
    _translated: bool = False  # textes déjà traduits (tools.load_all)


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

    def process(self, job: Job, path: Path, opts: dict, out: Path | None):  # -> Path | list[Path] | None
        raise NotImplementedError

    def process_all(self, job: Job, paths: list[Path], opts: dict, out: Path | None):
        raise NotImplementedError

    def validate(self, opts: dict) -> str | None:
        return None

    def needs_install(self, paths: list[Path], opts: dict) -> list[str]:
        """Composants volumineux (clé de components.COMPONENTS) à installer avant de traiter ces fichiers."""
        return []

    def create_widget(self) -> QWidget:
        from .widgets import BatchPage  # seule dépendance à l'interface, au moment d'afficher l'outil

        return BatchPage(self)


# exceptions des bibliothèques qui signifient « fichier vide, tronqué ou abîmé » (pas un défaut de l'outil)
_CORRUPT = {"UnidentifiedImageError", "PdfReadError", "EmptyFileError", "PdfStreamError", "BadZipFile",
            "XMLSyntaxError", "DecompressionBombError", "EOFError", "PackageNotFoundError", "InvalidFileException"}


def corrupt_input(e: BaseException) -> bool:
    if isinstance(e, OSError) and "truncated" in str(e):  # Pillow : « image file is truncated »
        return True
    if type(e).__name__ == "PdfiumError":  # PDFium : seulement « format » (un mot de passe n'est pas un fichier abîmé)
        return "format" in str(e).lower()
    return any(c.__name__ in _CORRUPT for c in type(e).__mro__)


def run_batch(job: Job, tool: BatchTool, paths: list[Path], opts: dict, out: Path | None, beside: bool = False,
              install: list | None = None) -> list[Path]:
    """Traite paths avec tool (fichier par fichier ou d'un coup) ; utilisé par l'interface et le serveur MCP."""
    if len(paths) < tool.min_files:
        raise ToolError(tr("Ajoutez au moins {min_files} fichier{v}.", min_files=tool.min_files,
                           v="s" if tool.min_files > 1 else ""))

    def target(p: Path) -> Path | None:
        if not tool.writes_output:
            return None
        return p.parent if beside else out

    results: list[Path] = []
    failures = 0
    for comp in install or []:
        job.log(tr("Installation de {name} ({size}), une seule fois…", name=comp.name, size=comp.size))
        comp.installer(job)
        job.log(tr("✔ {name} installé.", name=comp.name))
    job.segment(0, 1)  # la progression repart de zéro pour le traitement
    # Un outil qui déplace ses fichiers d'entrée (ex. photos classées) : en cas d'échec, ce qui a déjà été déplacé
    # est gardé, sinon des originaux seraient perdus.
    keep_partial = any(opts.get(k) for k in tool.modifies_inputs)

    def discard(stage: Path | None, t: Path | None) -> None:
        if keep_partial:
            if stage is not None and any(stage.iterdir()):
                _publish(stage, t, [])
                job.log(tr("Résultats partiels conservés (des fichiers d'origine y ont été déplacés)."))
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
                raise ToolError(tr("un des fichiers est vide, incomplet ou abîmé ({e}).", e=e)) from e
            raise
        results += _publish(stage, t, _as_list(r))
    else:
        for i, p in enumerate(paths):
            job.check()
            job.segment(i, len(paths))
            done = _process_one(job, tool, p, opts, target(p), discard)
            if done is None:
                failures += 1
            else:
                results += done
    for r in results:
        size = f" ({human_size(r.stat().st_size)})" if r.is_file() else ""
        job.log(f"→ {r}{size}")
    if failures:
        job.log(tr("{failures} fichier(s) en échec.", failures=failures))
        if not results:
            raise ToolError(tr("Aucun fichier traité ({failures} échec{v}) — voir les détails.", failures=failures, v='s' if failures > 1 else ''))
    return results


def _process_one(job: Job, tool: BatchTool, p: Path, opts: dict, t: Path | None,
                 discard: Callable[[Path | None, Path | None], None]) -> list[Path] | None:
    """Un fichier d'un lot : ses résultats publiés, ou None s'il a échoué (l'erreur est dans le journal)."""
    stage = None
    try:
        stage = _stage(t)  # dossier en lecture seule (mode « à côté ») : échec de ce fichier seulement
        r = tool.process(job, p, opts, stage or t)
        return _publish(stage, t, _as_list(r))
    except (Cancelled, KeyboardInterrupt):
        discard(stage, t)
        raise
    except ToolError as e:
        discard(stage, t)
        job.log(f"✖ {p.name} : {e}")
    except Exception as e:  # noqa: BLE001
        discard(stage, t)
        if corrupt_input(e):
            job.log(tr("✖ {name} : fichier vide, incomplet ou abîmé ({e})", name=p.name, e=e))
        else:
            job.unexpected.append(f"{p.name} : {traceback.format_exc()}")
            job.log(f"✖ {p.name} : {type(e).__name__}: {e}")
    return None


_PUBLISH_LOCK = threading.Lock()


def _stage(d: Path | None) -> Path | None:
    if d is None:
        return None
    try:
        d.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=d))
    except (OSError, ValueError) as e:
        raise ToolError(tr("Dossier des résultats inutilisable : {e}", e=e)) from e


def _discard(stage: Path | None, job: Job) -> None:
    if stage is None:
        return
    try:
        if any(stage.iterdir()):
            job.log(tr("Fichiers incomplets supprimés."))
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

