"""Outils fichiers : renommage, doublons, archives, rangement, espace disque."""
from __future__ import annotations

import bz2
import datetime as dt
import gzip
import hashlib
import lzma
import os
import re
import shutil
import stat
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)
from PySide6.QtCore import QFile

from ...core import (
    existing_dir,
    from_timestamp,
    REGEX_SLOW, REGEX_TIMEOUT,
    IS_WINDOWS, BatchTool, FileList, Job, Opt, OptionsForm, RunPanel, Tool, ToolError, error, find_exe, header,
    final_dir, human_size, out_path, reveal, safe_name, unique_path,
)
from .. import register
from ...i18n import tr

CAT = "Fichiers"


def is_hidden(p: Path) -> bool:
    if p.name.startswith("."):
        return True
    try:
        if IS_WINDOWS:
            return bool(os.stat(p).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)  # type: ignore[attr-defined]
        if hasattr(stat, "UF_HIDDEN"):  # macOS : drapeau « caché » du Finder
            return bool(getattr(os.stat(p), "st_flags", 0) & stat.UF_HIDDEN)
    except (OSError, AttributeError):
        return False
    return False


def walk_files(root: Path, hidden: bool = False):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        if not hidden:
            dirnames[:] = [d for d in dirnames if not is_hidden(Path(dirpath) / d)]
        for f in filenames:
            p = Path(dirpath) / f
            if (hidden or not is_hidden(p)) and not p.is_symlink():
                yield p


def folder_row(label: str, default: str = "") -> tuple[QHBoxLayout, QLineEdit]:
    row = QHBoxLayout()
    edit = QLineEdit(default)
    btn = QPushButton(tr("Choisir…"))

    def pick():
        d = QFileDialog.getExistingDirectory(None, label, edit.text())
        if d:
            edit.setText(d)

    btn.clicked.connect(pick)
    row.addWidget(QLabel(label))
    row.addWidget(edit, 1)
    row.addWidget(btn)
    return row, edit


# --------------------------------------------------------------------------- renommage


@register
class BatchRename(Tool):
    id = "rename"
    name = "Renommer des fichiers par lot"
    category = CAT
    description = ("Renomme de nombreux fichiers d'un coup : modèle avec numérotation et date, rechercher/remplacer "
                   "(regex possible), casse. Aperçu avant de valider, et annulation possible.")
    keywords = "renommer batch rename numéroter"

    def create_widget(self):
        return RenamePage(self)


class RenamePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        self.files = FileList(placeholder=tr("Déposez les fichiers à renommer"))
        self.form = OptionsForm([
            Opt("pattern", tr("Modèle de nom"), "str", "{nom}",
                help=tr("{nom} nom d'origine • {n} numéro • {date} date de modification • {dossier} dossier parent • {ext} extension")),
            Opt("start", tr("Premier numéro"), "int", 1, minimum=0),
            Opt("digits", tr("Chiffres"), "int", 2, minimum=1, maximum=10),
            Opt("find", tr("Rechercher"), "str", ""),
            Opt("replace", tr("Remplacer par"), "str", ""),
            Opt("regex", tr("Expression régulière"), "bool", False),
            Opt("case", tr("Casse"), "choice", "keep", [("keep", tr("Inchangée")), ("lower", tr("minuscules")), ("upper", tr("MAJUSCULES")),
                                                    ("title", tr("Première Lettre En Majuscule"))]),
            Opt("ext", tr("Extension"), "choice", "keep", [("keep", tr("Inchangée")), ("lower", tr("en minuscules"))]),
            Opt("sort", tr("Ordre de numérotation"), "choice", "list", [("list", tr("Ordre de la liste")), ("name", tr("Nom")),
                                                                   ("date", tr("Date de modification"))]),
        ])
        top = QSplitter(Qt.Orientation.Horizontal)
        top.addWidget(self.files)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([tr("Nom actuel"), tr("Nouveau nom")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        top.addWidget(self.table)
        lay.addWidget(top, 1)
        lay.addWidget(self.form)
        row = QHBoxLayout()
        self.go = QPushButton(tr("Renommer"))
        self.go.clicked.connect(self.apply)
        self.undo_btn = QPushButton(tr("Annuler le dernier renommage"))
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self.undo)
        self.status = QLabel()
        row.addWidget(self.go)
        row.addWidget(self.undo_btn)
        row.addWidget(self.status, 1)
        lay.addLayout(row)
        self.history: list[tuple[Path, Path]] = []
        self.files.changed.connect(self.preview)
        self.form.changed.connect(self.preview)

    def plan(self) -> list[tuple[Path, Path]]:
        o = self.form.values()
        paths = self.files.paths()
        if o["sort"] == "name":
            paths.sort(key=lambda p: p.name.casefold())
        elif o["sort"] == "date":
            paths.sort(key=lambda p: _mtime(p, 0))
        res = []
        for i, p in enumerate(paths):
            stem, ext = p.stem, p.suffix
            if o["find"]:
                if o["regex"]:
                    import regex

                    try:
                        stem = regex.sub(o["find"], o["replace"], stem, timeout=REGEX_TIMEOUT)
                    except (regex.error, IndexError) as e:
                        raise ToolError(tr("Expression invalide : {e}", e=e))
                    except TimeoutError:
                        raise ToolError(tr(REGEX_SLOW)) from None
                else:
                    stem = stem.replace(o["find"], o["replace"])
            try:
                mtime = from_timestamp(p.stat().st_mtime).strftime("%Y-%m-%d")
            except OSError:
                mtime = ""
            name = (o["pattern"] or "{nom}")
            name = (name.replace("{nom}", stem).replace("{n}", str(o["start"] + i).zfill(o["digits"]))
                    .replace("{date}", mtime).replace("{dossier}", p.parent.name).replace("{ext}", ext.lstrip(".")))
            if o["case"] == "lower":
                name = name.lower()
            elif o["case"] == "upper":
                name = name.upper()
            elif o["case"] == "title":
                name = name.title()
            if o["ext"] == "lower":
                ext = ext.lower()
            res.append((p, p.with_name(safe_name(name) + ext)))
        return res

    def preview(self):
        try:
            plan = self.plan()
        except ToolError as e:
            self.status.setText(str(e))
            self.table.setRowCount(0)
            self.go.setEnabled(False)
            return
        self.table.setRowCount(len(plan))
        targets: defaultdict[str, int] = defaultdict(int)
        for _, b in plan:
            targets[str(b).casefold() if IS_WINDOWS else str(b)] += 1
        sources = {str(a) for a, _ in plan}
        conflicts = 0
        for r, (a, b) in enumerate(plan):
            self.table.setItem(r, 0, QTableWidgetItem(a.name))
            it = QTableWidgetItem(b.name)
            key = str(b).casefold() if IS_WINDOWS else str(b)
            if targets[key] > 1 or (os.path.lexists(b) and str(b) not in sources and b != a and not _same_file(a, b)):
                it.setForeground(QBrush(QColor("#d33")))
                it.setToolTip(tr("Conflit : ce nom existe déjà ou est utilisé deux fois."))
                conflicts += 1
            elif a.name != b.name:
                it.setForeground(QBrush(QColor("#2a2")))
            self.table.setItem(r, 1, it)
        changed = sum(a.name != b.name for a, b in plan)
        self.status.setText(tr("{changed} fichier(s) seront renommés", changed=changed) + (tr(" — ⚠ {conflicts} conflit(s)", conflicts=conflicts) if conflicts else ""))
        self.go.setEnabled(changed > 0 and conflicts == 0)

    def apply(self):
        try:
            # comparaison sur le nom : sous Windows, Path("A.JPG") == Path("a.jpg")
            plan = [(a, b) for a, b in self.plan() if a.name != b.name]
        except ToolError as e:
            error(self, str(e))
            return
        try:
            rename_pairs(plan)
        except OSError as e:
            error(self, tr("Renommage interrompu et annulé : {e}", e=e))
            return
        self.history = plan
        self.undo_btn.setEnabled(bool(plan))
        self.files.clear()
        self.files.add_paths(b for _, b in plan)
        self.status.setText(tr("✔ {len_plan} fichier(s) renommé(s).", len_plan=len(plan)))

    def undo(self):
        back = [(b, a) for a, b in self.history if b.exists()]
        try:
            rename_pairs(back)
        except OSError as e:
            error(self, tr("Annulation impossible : {e}", e=e))
            return
        self.files.clear()
        self.files.add_paths(a for a, _ in self.history)
        self.history = []
        self.undo_btn.setEnabled(False)
        self.status.setText(tr("↺ {len_back} renommage(s) annulé(s).", len_back=len(back)))


def _mtime(p: Path, missing: float) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return missing


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def rename_pairs(pairs: list[tuple[Path, Path]]) -> None:
    """Renomme a → b pour chaque paire, en deux passes (noms temporaires) pour permettre les chaînes et
    permutations (1→2, 2→3…) et les changements de casse seule. En cas d'erreur, tout est remis en place."""
    folders: dict[Path, Path] = {}
    tmp: list[tuple[Path, Path, Path]] = []
    done = 0
    try:
        for i, (a, b) in enumerate(pairs):
            # Un dossier privé par répertoire source, sur le même disque que les originaux.
            if a.parent not in folders:
                folders[a.parent] = Path(tempfile.mkdtemp(prefix=".otb-rename-", dir=a.parent))
            t = folders[a.parent] / str(i)
            a.rename(t)
            tmp.append((a, t, b))
        for _, t, b in tmp:
            if os.path.lexists(b):
                raise FileExistsError(tr("« {name} » existe déjà", name=b.name))
            t.rename(b)
            done += 1
    except OSError:
        # Revenir à la fin de la première passe avant de restaurer les noms (permutations).
        for _, t, b in reversed(tmp[:done]):
            b.rename(t)
        for a, t, _ in tmp:
            if not os.path.lexists(a):
                t.rename(a)
        raise
    finally:
        for folder in folders.values():
            # Ne jamais effacer les originaux si la restauration elle-même a échoué.
            if not any(folder.iterdir()):
                folder.rmdir()


# --------------------------------------------------------------------------- doublons


def find_duplicates(job: Job, roots: list[Path], min_size: int, hidden: bool) -> list[list[Path]]:
    by_size: dict[int, list[Path]] = defaultdict(list)
    job.log(tr("Inventaire des fichiers…"))
    n = 0
    for root in roots:
        for p in walk_files(root, hidden):
            job.check()
            try:
                s = p.stat().st_size
            except OSError:
                continue
            if s >= min_size:
                by_size[s].append(p)
                n += 1
    job.log(tr("{n} fichier(s) examiné(s).", n=n))
    cands = [g for g in by_size.values() if len(g) > 1]

    def digest(p: Path, limit: int | None) -> str | None:
        h = hashlib.blake2b(digest_size=20)
        try:
            with open(p, "rb") as f:
                if limit:
                    h.update(f.read(limit))
                else:
                    while chunk := f.read(4 << 20):
                        job.check()
                        h.update(chunk)
        except OSError:
            return None
        return h.hexdigest()

    groups: list[list[Path]] = []
    for i, g in enumerate(cands):
        job.check()
        job.fraction(i / max(len(cands), 1))
        partial: dict[str, list[Path]] = defaultdict(list)
        for p in g:
            d = digest(p, 64 * 1024)
            if d:
                partial[d].append(p)
        for pg in partial.values():
            if len(pg) < 2:
                continue
            full: dict[str, list[Path]] = defaultdict(list)
            for p in pg:
                d = digest(p, None)
                if d:
                    full[d].append(p)
            groups += [sorted(fg, key=lambda p: _mtime(p, 0)) for fg in full.values() if len(fg) > 1]

    def wasted(g: list[Path]) -> int:
        try:
            return g[0].stat().st_size * (len(g) - 1)
        except OSError:
            return 0

    groups.sort(key=lambda g: -wasted(g))
    return groups


@register
class FindDuplicates(Tool):
    id = "duplicates"
    name = "Trouver les doublons"
    category = CAT
    description = "Repère les fichiers identiques (même contenu, quel que soit le nom) et libère de la place."
    keywords = "doublons duplicates identiques espace nettoyer"

    def create_widget(self):
        return DuplicatesPage(self)


class DuplicatesPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row, self.folder = folder_row(tr("Dossier :"), str(Path.home()))
        lay.addLayout(row)
        self.form = OptionsForm([
            Opt("min", tr("Ignorer les fichiers de moins de"), "int", 100, minimum=0, maximum=10_000_000, suffix=tr(" Ko")),
            Opt("hidden", tr("Inclure les fichiers cachés"), "bool", False),
        ])
        lay.addWidget(self.form)
        self.panel = RunPanel(tr("Rechercher"))
        self.panel.logbox.setMaximumHeight(90)
        self.panel.open_btn.hide()
        lay.addWidget(self.panel)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Fichier"), tr("Taille"), tr("Modifié le")])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.itemDoubleClicked.connect(self._reveal_item)
        lay.addWidget(self.tree, 1)
        btns = QHBoxLayout()
        for lab, fn in ((tr("Garder le plus ancien"), lambda: self.auto_check("old")),
                        (tr("Garder le plus récent"), lambda: self.auto_check("new")),
                        (tr("Garder le chemin le plus court"), lambda: self.auto_check("short")),
                        (tr("Tout décocher"), lambda: self.auto_check("none"))):
            b = QPushButton(lab)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        self.trash_btn = QPushButton(tr("Mettre les fichiers cochés à la corbeille"))
        self.trash_btn.clicked.connect(self.do_trash)
        btns.addWidget(self.trash_btn)
        lay.addLayout(btns)
        self.panel.run_btn.clicked.connect(self.scan)

    def scan(self):
        root = existing_dir(self.folder.text())
        if root is None:
            error(self, tr("Choisissez un dossier existant."))
            return
        o = self.form.values()
        self.tree.clear()
        self.panel.start(lambda job: find_duplicates(job, [root], o["min"] * 1024, o["hidden"]), None, self.show_groups)

    def _reveal_item(self, it: QTreeWidgetItem, _col: int) -> None:
        if path := it.data(0, Qt.ItemDataRole.UserRole):
            reveal(path)

    def show_groups(self, groups):  # pas show() : ce serait remplacer QWidget.show
        self.tree.clear()
        waste = 0
        for g in groups:
            size = g[0].stat().st_size
            waste += size * (len(g) - 1)
            top = QTreeWidgetItem([tr("{len_g} copies de « {name} »", len_g=len(g), name=g[0].name), human_size(size), ""])
            top.setFirstColumnSpanned(False)
            for i, p in enumerate(g):
                st = p.stat()
                it = QTreeWidgetItem([str(p), human_size(st.st_size),
                                      from_timestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M")])
                it.setData(0, Qt.ItemDataRole.UserRole, str(p))
                it.setCheckState(0, Qt.CheckState.Unchecked if i == 0 else Qt.CheckState.Checked)
                top.addChild(it)
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        self.panel.log(tr("{len_groups} groupe(s) de doublons — {human_size_waste} récupérables.", len_groups=len(groups), human_size_waste=human_size(waste))
                       if groups else tr("Aucun doublon trouvé."))

    def auto_check(self, mode):
        for i in range(self.tree.topLevelItemCount()):
            kids = _kids(self.tree.topLevelItem(i))
            paths = [Path(k.data(0, Qt.ItemDataRole.UserRole)) for k in kids]
            if mode == "none":
                keep = None
            elif mode == "old":  # un fichier supprimé depuis l'analyse ne peut pas être celui qu'on garde
                keep = min(range(len(kids)), key=lambda k: _mtime(paths[k], float("inf")))
            elif mode == "new":
                keep = max(range(len(kids)), key=lambda k: _mtime(paths[k], float("-inf")))
            else:
                keep = min(range(len(kids)), key=lambda k: len(str(paths[k])))
            for k, it in enumerate(kids):
                it.setCheckState(0, Qt.CheckState.Unchecked if keep is None or k == keep else Qt.CheckState.Checked)

    def do_trash(self):
        sel = []
        for i in range(self.tree.topLevelItemCount()):
            kids = _kids(self.tree.topLevelItem(i))
            checked = [k for k in kids if k.checkState(0) == Qt.CheckState.Checked]
            if len(checked) == len(kids):
                error(self, tr("Tous les exemplaires de « {name} » sont cochés : gardez-en au moins un.", name=Path(kids[0].data(0, Qt.ItemDataRole.UserRole)).name))
                return
            sel += [Path(k.data(0, Qt.ItemDataRole.UserRole)) for k in checked]
        if not sel:
            return
        total = sum(p.stat().st_size for p in sel if p.exists())
        if QMessageBox.question(self, tr("Corbeille"), tr("Mettre {len_sel} fichier(s) ({human_size_total}) à la corbeille ?", len_sel=len(sel), human_size_total=human_size(total))) \
                != QMessageBox.StandardButton.Yes:
            return
        ok, errs = move_to_trash(sel)
        self.panel.log(tr("🗑 {ok} fichier(s) mis à la corbeille.", ok=ok) + (tr(" Échecs : {len_errs}", len_errs=len(errs)) if errs else ""))
        for i in reversed(range(self.tree.topLevelItemCount())):
            top = self.tree.topLevelItem(i)
            if top is None:
                continue
            for kid in _kids(top):
                if not Path(kid.data(0, Qt.ItemDataRole.UserRole)).exists():
                    top.removeChild(kid)
            if top.childCount() < 2:
                self.tree.takeTopLevelItem(i)


def glob_escape(name: str) -> str:
    import glob

    return glob.escape(name)


DISK_MARGIN = 256 << 20  # octets laissés libres après une extraction


def seven_zip_size(listing: str) -> int:
    """Taille totale décompressée d'après « 7z l -slt » (lignes « Size = N » de chaque élément)."""
    return sum(int(m) for m in re.findall(r"(?m)^Size = (\d+)\s*$", listing))


def _kids(top: QTreeWidgetItem | None) -> list[QTreeWidgetItem]:
    return [c for k in range(top.childCount()) if (c := top.child(k)) is not None] if top is not None else []


def _cell_data(table: QTableWidget, row: int) -> str:
    it = table.item(row, 0)
    return it.data(Qt.ItemDataRole.UserRole) if it is not None else ""


def check_room(size: int, dest: Path) -> None:
    """Refuse une extraction qui remplirait le disque (bombe de décompression : quelques Mo → des centaines de Go)."""
    free = shutil.disk_usage(dest if dest.exists() else dest.parent).free
    if size + DISK_MARGIN > free:
        raise ToolError(tr("extraction refusée : {size} une fois décompressé, pour {free} libres sur le disque.",
                           size=human_size(size), free=human_size(free)))


def move_to_trash(paths: list[Path]) -> tuple[int, list[str]]:
    ok, errs = 0, []
    for p in paths:
        res = QFile.moveToTrash(str(p))
        success = res[0] if isinstance(res, tuple) else bool(res)
        if success:
            ok += 1
        else:
            errs.append(str(p))
    return ok, errs


# --------------------------------------------------------------------------- archives


@register
class CreateZip(BatchTool):
    id = "zip"
    name = "Créer une archive ZIP"
    category = CAT
    description = "Compresse des fichiers et des dossiers dans un fichier ZIP."
    keywords = "zip compresser archive"
    accept_dirs = True
    combine = True
    drop_text = "Déposez des fichiers ou des dossiers"
    options = [
        Opt("name", "Nom de l'archive", "str", "Archive"),
        Opt("level", "Compression", "choice", 6, [(1, "Rapide"), (6, "Normale"), (9, "Maximale")]),
        Opt("hidden", "Inclure les fichiers cachés", "bool", False),
    ]

    def process_all(self, job, paths, o, out):
        entries: list[tuple[Path, str]] = []
        for p in paths:
            if p.is_dir():
                for f in walk_files(p, o["hidden"]):
                    entries.append((f, str(Path(p.name) / f.relative_to(p))))
            else:
                entries.append((p, p.name))
        name = o["name"] or (paths[0].stem if len(paths) == 1 else "Archive")
        dest = unique_path(out / f"{safe_name(name)}.zip")
        total = sum(f.stat().st_size for f, _ in entries) or 1
        done = 0
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=o["level"]) as z:
            for f, arc in entries:
                job.check()
                z.write(f, arc)
                done += f.stat().st_size
                job.fraction(done / total)
        job.log(tr("{len_entries} fichier(s) : {human_size_total} → {human_size_st_size}", len_entries=len(entries), human_size_total=human_size(total), human_size_st_size=human_size(dest.stat().st_size)))
        return dest


ARCHIVE_EXT = ("zip", "tar", "gz", "tgz", "bz2", "tbz2", "xz", "txz", "7z", "rar", "jar", "apk", "cbz", "epub")


def find_7z(job=None) -> str | None:
    """7-Zip ; pendant une tâche, il est téléchargé automatiquement (≈ 2 Mo) s'il manque."""
    exe = find_exe("7z") or find_exe("7zz") or find_exe("7za")
    if not exe and IS_WINDOWS:
        for p in (r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
            if Path(p).is_file():
                return p
    if not exe and job is not None:
        from ...components import ensure

        exe = ensure("7z", job)
    return exe


@register
class ExtractArchives(BatchTool):
    id = "unzip"
    name = "Extraire des archives"
    category = CAT
    description = "Décompresse ZIP, 7Z, RAR, TAR, GZ, BZ2, XZ…, chacune dans son propre dossier."
    keywords = "unzip décompresser extraire rar 7z tar"
    extensions = ARCHIVE_EXT
    options = [Opt("pw", "Mot de passe (si nécessaire)", "password")]

    def process(self, job, path, o, out):
        name = path.name
        for suf in (".tar.gz", ".tar.bz2", ".tar.xz"):
            if name.lower().endswith(suf):
                name = name[: -len(suf)]
                break
        else:
            name = path.stem
        dest = unique_path(out / safe_name(name))
        ext = path.suffix.lower()
        if ext in (".7z", ".rar") or (o["pw"] and ext == ".zip"):
            exe = find_7z(job)
            if not exe:
                if ext == ".zip":
                    return self._zip(path, dest, o["pw"])
                raise ToolError(tr("7-Zip n'a pas pu être installé automatiquement : vérifiez la connexion Internet, "
                                "ou installez-le depuis le menu Aide › Composants…"))
            # mot de passe sur l'entrée standard (7-Zip le demande) : jamais visible dans la liste des processus
            try:
                # taille décompressée annoncée par l'archive, avant d'écrire quoi que ce soit (bombe de décompression)
                listing = job.exec_cmd([exe, "l", "-slt", "-y", str(path)], stdin_text=o["pw"] + "\n")
                check_room(seven_zip_size(listing), out)
                job.exec_cmd([exe, "x", "-y", f"-o{dest}", str(path)], stdin_text=o["pw"] + "\n")
            except ToolError as e:
                if "password" in str(e).lower():
                    raise ToolError(tr("archive protégée : mot de passe manquant ou incorrect."))
                raise
            return dest
        single: dict[str, Callable[..., Any]] = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}
        if ext in single and not zipfile.is_zipfile(path):
            import tarfile

            if not tarfile.is_tarfile(path):  # fichier compressé seul (notes.txt.xz), pas une archive tar
                dest.mkdir(parents=True)
                target = dest / path.stem
                room = shutil.disk_usage(dest).free - DISK_MARGIN
                try:
                    with single[ext](path, "rb") as src, open(target, "wb") as dst:
                        while chunk := src.read(1 << 20):  # taille finale inconnue d'avance : comptée en copiant
                            room -= len(chunk)
                            if room < 0:
                                dst.close()
                                target.unlink()
                                raise ToolError(tr("extraction arrêtée : le fichier décompressé remplirait le disque."))
                            dst.write(chunk)
                            job.check()
                except (OSError, EOFError, lzma.LZMAError) as e:
                    raise ToolError(tr("fichier compressé illisible ({e}).", e=e))
                return dest
        if zipfile.is_zipfile(path):
            return self._zip(path, dest, o["pw"])
        import tarfile

        try:
            if tarfile.is_tarfile(path):  # compression détectée par le contenu, quelle que soit l'extension
                with tarfile.open(path) as t:
                    check_room(sum(m.size for m in t.getmembers()), out)
                    t.extractall(dest, filter="data")
            else:  # ni zip ni tar lisible (zip tronqué, extension trompeuse) : shutil n'en lirait pas davantage
                raise ToolError(tr("archive illisible ou format non pris en charge."))
        except tarfile.TarError as e:
            raise ToolError(tr("archive illisible ({e}).", e=e))
        except ValueError as e:
            raise ToolError(tr("format d'archive non reconnu ou dangereux ({e}).", e=e))
        return dest

    @staticmethod
    def _zip(path: Path, dest: Path, pw: str) -> Path:
        with zipfile.ZipFile(path) as z:
            check_room(sum(i.file_size for i in z.infolist()), dest.parent)  # tailles vérifiées à la lecture
            try:
                z.extractall(dest, pwd=pw.encode() if pw else None)  # noqa: S202 (zipfile retire « .. » et chemins absolus)
            except RuntimeError as e:
                raise ToolError(tr("archive protégée : mot de passe manquant ou incorrect.") if "password" in str(e).lower()
                                else str(e))
            except NotImplementedError:
                raise ToolError(tr("chiffrement AES non pris en charge sans 7-Zip."))
        return dest


# --------------------------------------------------------------------------- rangement


TYPE_FOLDERS = {
    "Images": ("jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "bmp", "tif", "tiff", "svg", "avif", "raw", "cr2", "nef", "arw", "dng", "psd", "ico"),
    "Vidéos": ("mp4", "mov", "mkv", "avi", "webm", "m4v", "wmv", "flv", "mpg", "mpeg", "3gp"),
    "Musique": ("mp3", "wav", "flac", "m4a", "aac", "ogg", "opus", "wma", "aiff"),
    "Documents": ("pdf", "doc", "docx", "odt", "rtf", "txt", "md", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp", "epub", "pages", "numbers", "key"),
    "Archives": ("zip", "rar", "7z", "tar", "gz", "bz2", "xz", "tgz", "iso", "dmg"),
    "Programmes": ("exe", "msi", "deb", "rpm", "appimage", "flatpakref", "apk", "sh", "bat", "ps1", "pkg", "run"),
    "Code": ("py", "js", "ts", "html", "css", "json", "xml", "yml", "yaml", "c", "cpp", "h", "java", "rs", "go", "sql", "ipynb"),
    "Polices": ("ttf", "otf", "woff", "woff2"),
    "Torrents": ("torrent",),
}


@register
class OrganizeFolder(Tool):
    id = "organize"
    name = "Ranger un dossier"
    category = CAT
    description = "Trie les fichiers d'un dossier (Téléchargements, Bureau…) dans des sous-dossiers par type, date ou extension."
    keywords = "ranger trier téléchargements organiser"

    def create_widget(self):
        return OrganizePage(self)


class OrganizePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        from ...core import downloads_dir

        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row, self.folder = folder_row(tr("Dossier :"), str(downloads_dir()))
        lay.addLayout(row)
        self.form = OptionsForm([
            Opt("mode", tr("Ranger par"), "choice", "type", [("type", tr("Type (Images, Documents…)")), ("month", tr("Mois (2026-12)")),
                                                         ("year", tr("Année")), ("ext", tr("Extension (PDF, JPG…)"))]),
            Opt("older", tr("Seulement les fichiers de plus de"), "int", 0, minimum=0, maximum=3650, suffix=tr(" jour(s)")),
        ])
        lay.addWidget(self.form)
        btns = QHBoxLayout()
        prev = QPushButton(tr("Aperçu"))
        prev.clicked.connect(self.preview)
        self.go = QPushButton(tr("Ranger"))
        self.go.clicked.connect(self.apply)
        self.undo_btn = QPushButton(tr("Annuler"))
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self.undo)
        for b in (prev, self.go, self.undo_btn):
            btns.addWidget(b)
        btns.addStretch()
        lay.addLayout(btns)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([tr("Fichier"), tr("Destination")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.table, 1)
        self.status = QLabel()
        lay.addWidget(self.status)
        self.history: list[tuple[Path, Path]] = []
        self.form.changed.connect(self.preview)
        self.folder.editingFinished.connect(self.preview)

    def plan(self) -> list[tuple[Path, Path]]:
        root = existing_dir(self.folder.text())
        if root is None:
            return []
        o = self.form.values()
        limit = dt.datetime.now().timestamp() - o["older"] * 86400
        res = []
        for p in sorted(root.iterdir(), key=lambda x: x.name.casefold()):
            if not p.is_file() or is_hidden(p) or p.suffix.lower() in (".part", ".crdownload", ".tmp"):
                continue
            st = p.stat()
            if o["older"] and st.st_mtime > limit:
                continue
            ext = p.suffix.lower().lstrip(".")
            d = from_timestamp(st.st_mtime)
            if o["mode"] == "type":
                sub = next((k for k, v in TYPE_FOLDERS.items() if ext in v), "Autres")
            elif o["mode"] == "month":
                sub = d.strftime("%Y-%m")
            elif o["mode"] == "year":
                sub = d.strftime("%Y")
            else:
                sub = ext.upper() or tr("Sans extension")
            res.append((p, root / sub / p.name))
        return res

    def preview(self):
        plan = self.plan()
        self.table.setRowCount(len(plan))
        for r, (a, b) in enumerate(plan):
            self.table.setItem(r, 0, QTableWidgetItem(a.name))
            self.table.setItem(r, 1, QTableWidgetItem(str(b.parent.relative_to(a.parent)) + os.sep))
        self.status.setText(tr("{len_plan} fichier(s) à ranger.", len_plan=len(plan)))
        self.go.setEnabled(bool(plan))

    def apply(self):
        plan = self.plan()
        moved = []
        errors = []
        for a, b in plan:
            try:
                if b.parent.exists() and not b.parent.is_dir():
                    raise OSError(tr("« {name} » existe déjà et n'est pas un dossier", name=b.parent.name))
                b.parent.mkdir(exist_ok=True)
                target = unique_path(b)
                shutil.move(str(a), str(target))
                moved.append((a, target))
            except OSError as e:
                errors.append(f"{a.name} : {e}")
        self.history = moved
        self.undo_btn.setEnabled(bool(moved))
        self.preview()
        msg = tr("✔ {len_moved} fichier(s) rangé(s).", len_moved=len(moved))
        if errors:
            msg += tr(" ⚠ {len_errors} non déplacé(s) — {errors}", len_errors=len(errors), errors=errors[0]) + (" …" if len(errors) > 1 else "")
        self.status.setText(msg)

    def undo(self):
        n = 0
        failed = []
        for a, b in reversed(self.history):
            if b.exists() and not a.exists():
                try:
                    shutil.move(str(b), str(a))
                except OSError:
                    failed.append(b.name)
                    continue
                n += 1
                try:
                    b.parent.rmdir()
                except OSError:
                    pass
        self.history = []
        self.undo_btn.setEnabled(False)
        self.preview()
        self.status.setText(tr("↺ {n} fichier(s) remis en place.", n=n)
                            + (tr(" Non déplacés (ouverts ailleurs ?) : {join}", join=', '.join(failed[:5])) if failed else ""))


# --------------------------------------------------------------------------- espace disque


def scan_sizes(job: Job, root: Path, hidden: bool):
    top_sizes: dict[str, int] = defaultdict(int)
    files: list[tuple[int, str]] = []
    count = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False, onerror=lambda e: None):
        job.check()
        if not hidden:
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        rel = Path(dirpath).relative_to(root).parts
        bucket = rel[0] if rel else tr("(fichiers à la racine)")
        for f in filenames:
            p = os.path.join(dirpath, f)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISLNK(st.st_mode):
                continue
            top_sizes[bucket] += st.st_size
            files.append((st.st_size, p))
            count += 1
            if count % 5000 == 0:
                job.log(tr("{count} fichiers…", count=count))
    files.sort(reverse=True)
    return sorted(top_sizes.items(), key=lambda kv: -kv[1]), files[:300], count


@register
class StorageExplorer(Tool):
    id = "storage"
    name = "Analyser l'espace disque"
    category = CAT
    description = "Montre quels dossiers et quels fichiers prennent le plus de place."
    keywords = "disque espace stockage gros fichiers taille dossier"

    def create_widget(self):
        return StoragePage(self)


class StoragePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row, self.folder = folder_row(tr("Dossier :"), str(Path.home()))
        lay.addLayout(row)
        self.form = OptionsForm([Opt("hidden", tr("Inclure les dossiers cachés"), "bool", True)])
        lay.addWidget(self.form)
        self.usage = QLabel()
        lay.addWidget(self.usage)
        self.panel = RunPanel(tr("Analyser"))
        self.panel.logbox.setMaximumHeight(70)
        self.panel.open_btn.hide()
        lay.addWidget(self.panel)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.dirs = QTableWidget(0, 3)
        self.dirs.setHorizontalHeaderLabels([tr("Dossier"), tr("Taille"), "%"])
        self.files = QTableWidget(0, 2)
        self.files.setHorizontalHeaderLabels([tr("Plus gros fichiers"), tr("Taille")])
        for t in (self.dirs, self.files):
            t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            split.addWidget(t)
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        lay.addWidget(split, 1)
        btns = QHBoxLayout()
        show = QPushButton(tr("Afficher dans le gestionnaire de fichiers"))
        show.clicked.connect(self.reveal_sel)
        trash = QPushButton(tr("Mettre les fichiers sélectionnés à la corbeille"))
        trash.clicked.connect(self.trash_sel)
        btns.addWidget(show)
        btns.addStretch()
        btns.addWidget(trash)
        lay.addLayout(btns)
        self.panel.run_btn.clicked.connect(self.scan)

    def scan(self):
        root = existing_dir(self.folder.text())
        if root is None:
            error(self, tr("Choisissez un dossier existant."))
            return
        du = shutil.disk_usage(root)
        self.usage.setText(tr("Disque : {human_size_used} utilisés sur {human_size_total} — {human_size_free} libres ({free} %)", human_size_used=human_size(du.used), human_size_total=human_size(du.total), human_size_free=human_size(du.free), free=du.free * 100 // du.total))
        hidden = self.form.values()["hidden"]
        self.root = root
        self.panel.start(lambda job: scan_sizes(job, root, hidden), None, self.show_sizes)

    def show_sizes(self, res):  # pas show() : ce serait remplacer QWidget.show
        dirs, files, count = res
        total = sum(s for _, s in dirs) or 1
        self.dirs.setRowCount(len(dirs))
        for r, (name, s) in enumerate(dirs):
            it = QTableWidgetItem(name)
            it.setData(Qt.ItemDataRole.UserRole, str(self.root / name) if not name.startswith("(") else str(self.root))
            self.dirs.setItem(r, 0, it)
            self.dirs.setItem(r, 1, QTableWidgetItem(human_size(s)))
            self.dirs.setItem(r, 2, QTableWidgetItem(f"{s * 100 / total:.1f}"))
        self.files.setRowCount(len(files))
        for r, (s, p) in enumerate(files):
            it = QTableWidgetItem(p)
            it.setData(Qt.ItemDataRole.UserRole, p)
            self.files.setItem(r, 0, it)
            self.files.setItem(r, 1, QTableWidgetItem(human_size(s)))
        self.panel.log(tr("{count} fichiers, {human_size_total} au total.", count=count, human_size_total=human_size(total)))

    def selected_files(self) -> list[Path]:
        rows = sorted({i.row() for i in self.files.selectedIndexes()})
        return [Path(_cell_data(self.files, r)) for r in rows]

    def reveal_sel(self):
        sel = self.selected_files()
        if sel:
            reveal(sel[0])
        else:
            rows = {i.row() for i in self.dirs.selectedIndexes()}
            for r in rows:
                reveal(Path(_cell_data(self.dirs, r)) / "x")

    def trash_sel(self):
        sel = self.selected_files()
        if not sel:
            return
        if QMessageBox.question(self, tr("Corbeille"), tr("Mettre {len_sel} fichier(s) à la corbeille ?", len_sel=len(sel))) \
                != QMessageBox.StandardButton.Yes:
            return
        ok, errs = move_to_trash(sel)
        for r in reversed(range(self.files.rowCount())):
            if not Path(_cell_data(self.files, r)).exists():
                self.files.removeRow(r)
        self.panel.log(tr("🗑 {ok} fichier(s) mis à la corbeille.", ok=ok) + (tr(" Échecs : {len_errs}", len_errs=len(errs)) if errs else ""))


__all__ = ["out_path"]


# --------------------------------------------------------------------------- chiffrement

ENC_MAGIC = b"OTBX\x01"
ENC_EXT = ".otbx"
ENC_CHUNK = 1 << 20  # 1 Mio


def _derive_key(password: str, salt: bytes, log_n: int) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    return Scrypt(salt=salt, length=32, n=1 << log_n, r=8, p=1).derive(password.encode("utf-8"))


def encrypt_file(job: Job, src: Path, dest: Path, password: str) -> None:
    """Format : MAGIC | log2(N) | sel (16) | préfixe de nonce (7) | blocs AES-256-GCM.
    Chaque bloc a son propre nonce (préfixe + compteur + drapeau « dernier bloc ») : on ne peut ni réordonner,
    ni tronquer, ni modifier le fichier sans que le déchiffrement échoue."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    log_n = 17  # OWASP : N = 2^17 ; la valeur est écrite dans le fichier, les anciens restent lisibles
    salt, prefix = os.urandom(16), os.urandom(7)
    header = ENC_MAGIC + bytes([log_n]) + salt + prefix
    aes = AESGCM(_derive_key(password, salt, log_n))
    size = src.stat().st_size or 1
    done = 0
    with open(src, "rb") as fi, open(dest, "wb") as fo:
        fo.write(header)
        chunk = fi.read(ENC_CHUNK)
        i = 0
        while True:
            job.check()
            nxt = fi.read(ENC_CHUNK)
            last = not nxt
            nonce = prefix + i.to_bytes(4, "big") + (b"\x01" if last else b"\x00")
            fo.write(aes.encrypt(nonce, chunk, header))
            done += len(chunk)
            job.fraction(done / size)
            if last:
                break
            chunk, i = nxt, i + 1


def decrypt_file(job: Job, src: Path, dest: Path, password: str) -> None:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    with open(src, "rb") as fi:
        head = fi.read(len(ENC_MAGIC) + 1 + 16 + 7)
        if not head.startswith(ENC_MAGIC) or len(head) < len(ENC_MAGIC) + 24:
            raise ToolError(tr("ce fichier n'a pas été chiffré par OpenToolbox."))
        log_n = head[len(ENC_MAGIC)]
        if not 10 <= log_n <= 22:
            raise ToolError(tr("en-tête de fichier invalide."))
        salt = head[len(ENC_MAGIC) + 1: len(ENC_MAGIC) + 17]
        prefix = head[len(ENC_MAGIC) + 17:]
        aes = AESGCM(_derive_key(password, salt, log_n))
        size = src.stat().st_size or 1
        block = ENC_CHUNK + 16
        try:
            with open(dest, "wb") as fo:
                chunk = fi.read(block)
                i = 0
                while True:
                    job.check()
                    nxt = fi.read(block)
                    last = not nxt
                    nonce = prefix + i.to_bytes(4, "big") + (b"\x01" if last else b"\x00")
                    try:
                        fo.write(aes.decrypt(nonce, chunk, head))
                    except InvalidTag:
                        raise ToolError(tr("mot de passe incorrect, ou fichier modifié / incomplet.") if i == 0
                                        else tr("fichier modifié ou incomplet : déchiffrement interrompu."))
                    job.fraction(fi.tell() / size)
                    if last:
                        break
                    chunk, i = nxt, i + 1
        except BaseException:
            dest.unlink(missing_ok=True)  # jamais de fichier partiellement déchiffré
            raise


@register
class EncryptFiles(BatchTool):
    id = "encrypt"
    name = "Chiffrer / déchiffrer des fichiers"
    category = CAT
    description = ("Protège n'importe quel fichier par mot de passe (AES-256). Sans le mot de passe, son contenu est "
                   "illisible. Les fichiers chiffrés portent l'extension .otbx.")
    keywords = "chiffrer crypter mot de passe sécurité confidentiel aes protéger coffre"
    modifies_inputs = ("delete",)  # met les originaux à la corbeille : masqué pour une IA sauf autorisation
    options = [
        Opt("mode", "Action", "choice", "enc", [("enc", "Chiffrer"), ("dec", "Déchiffrer (.otbx)")]),
        Opt("pw", "Mot de passe", "password"),
        Opt("pw2", "Confirmer le mot de passe", "password", visible_if=("mode", ("enc",))),
        Opt("delete", "Mettre les originaux à la corbeille après chiffrement", "bool", False, visible_if=("mode", ("enc",))),
    ]

    def validate(self, o):
        if not o["pw"]:
            return tr("Saisissez un mot de passe.")
        if o["mode"] == "enc":
            if o["pw"] != o["pw2"]:
                return tr("Les deux mots de passe ne correspondent pas.")
            if len(o["pw"]) < 8:
                return tr("Choisissez un mot de passe d'au moins 8 caractères.")
        return None

    def process(self, job, path, o, out):
        if o["mode"] == "enc":
            if path.suffix == ENC_EXT:
                raise ToolError(tr("fichier déjà chiffré."))
            dest = unique_path(out / (path.name + ENC_EXT))
            try:
                encrypt_file(job, path, dest, o["pw"])
            except BaseException:
                dest.unlink(missing_ok=True)
                raise
            if o["delete"]:
                n, errs = move_to_trash([path])
                if n and path.exists() is False:
                    job.log(tr("{name} : original mis à la corbeille.", name=path.name))
                else:
                    job.log(tr("⚠ {name} : impossible de mettre l'original à la corbeille ({v}). La version NON chiffrée est toujours présente : supprimez-la vous-même.", name=path.name, v=', '.join(errs) or 'corbeille indisponible'))
            return dest
        name = path.name[: -len(ENC_EXT)] if path.name.endswith(ENC_EXT) else path.name + ".dechiffre"
        dest = unique_path(out / name)
        decrypt_file(job, path, dest, o["pw"])
        return dest


# --------------------------------------------------------------------------- découper / recoller


@register
class SplitJoinFile(BatchTool):
    id = "split-file"
    name = "Découper / recoller un gros fichier"
    category = CAT
    description = ("Coupe un fichier trop gros (pour un e-mail, une clé FAT32…) en morceaux .001, .002…, "
                   "puis les rassemble à l'identique.")
    keywords = "découper morceaux split join recoller gros fichier fat32 email"
    options = [
        Opt("mode", "Action", "choice", "split", [("split", "Découper"), ("join", "Recoller (choisissez le .001)")]),
        Opt("size", "Taille des morceaux", "choice", 4000, [(10, "10 Mo (e-mail)"), (25, "25 Mo (e-mail)"),
                                                           (100, "100 Mo"), (700, "700 Mo"), (1000, "1 Go"),
                                                           (4000, "4 Go (limite FAT32)"), (0, "Personnalisée")],
            visible_if=("mode", ("split",))),
        Opt("custom", "Taille personnalisée", "int", 50, minimum=1, maximum=1_000_000, suffix=" Mo",
            visible_if=("size", (0,))),
    ]

    def process(self, job, path, o, out):
        buf = 8 << 20
        if o["mode"] == "split":
            part = (o["size"] or o["custom"]) * 1_000_000
            if o["size"] == 4000:
                part = (4 << 30) - (1 << 20)  # juste sous la limite FAT32 de 4 Gio
            total = path.stat().st_size
            if total <= part:
                raise ToolError(tr("le fichier est déjà plus petit qu'un morceau."))
            res = []
            if any(final_dir(out).glob(f"{glob_escape(path.name)}.[0-9][0-9][0-9]")):
                # des morceaux d'un découpage précédent sont déjà là : nouveau dossier pour ne pas les mélanger
                out = unique_path(out / f"{path.name} - morceaux")
                out.mkdir()
                job.log(tr("Morceaux déjà présents : les nouveaux vont dans « {name} ».", name=out.name))
            with open(path, "rb") as fi:
                k = 1
                while True:
                    job.check()
                    dest = out / f"{path.name}.{k:03d}"
                    written = 0
                    with open(dest, "wb") as fo:
                        while written < part:
                            data = fi.read(min(buf, part - written))
                            if not data:
                                break
                            fo.write(data)
                            written += len(data)
                            job.fraction(fi.tell() / total)
                    if not written:
                        dest.unlink()
                        break
                    res.append(dest)
                    k += 1
            job.log(tr("{name} : {len_res} morceaux. Pour recoller, choisissez « {name2} ».", name=path.name, len_res=len(res), name2=res[0].name))
            return res
        if not path.name.endswith(".001") or path.name[:-4] in ("", ".", ".."):
            raise ToolError(tr("choisissez le premier morceau (fichier se terminant par .001)."))
        base = path.name[:-4]
        # Vérifier toute la série avant d'écrire. Les numéros continuent après .999.
        parts = sorted((p for p in path.parent.glob(f"{glob_escape(base)}.*")
                        if re.fullmatch(r"[0-9]{3,}", p.name[len(base) + 1:])), key=lambda p: int(p.suffix[1:]))
        if len(parts) < 2:
            raise ToolError(tr("Il faut au moins deux morceaux pour reconstituer le fichier."))
        for k, p in enumerate(parts, 1):
            if p.suffix != f".{k:03d}" or p.is_symlink() or not p.is_file():
                raise ToolError(tr("Morceau manquant ou invalide : {name}", name=f"{base}.{k:03d}"))
        sizes = [p.stat().st_size for p in parts]
        if not all(sizes) or len(set(sizes[:-1])) > 1 or sizes[-1] > sizes[0]:
            raise ToolError(tr("les morceaux n'ont pas tous la même taille : ils proviennent sans doute de plusieurs "
                            "découpages différents. Gardez uniquement ceux du même découpage."))
        total = sum(sizes)
        dest = unique_path(out / base)
        done = 0
        with open(dest, "wb") as fo:
            for p in parts:
                with open(p, "rb") as fi:
                    while data := fi.read(buf):
                        job.check()
                        fo.write(data)
                        done += len(data)
                        job.fraction(done / total)
        job.log(tr("{len_parts} morceaux rassemblés dans {name}", len_parts=len(parts), name=dest.name))
        return dest
