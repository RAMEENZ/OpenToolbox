"""Outils fichiers supplémentaires."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import os
import re
import shutil
from pathlib import Path

from ...core import (
    REGEX_SLOW, REGEX_TIMEOUT, BatchTool, Opt, ToolError, csv_safe, from_timestamp, human_size, out_path, safe_name,
    unique_path,
)
from .. import register
from ...i18n import N_, tr

CAT = "Fichiers"


def need_dir(p: Path) -> Path:
    if not p.is_dir():
        raise ToolError(tr("{name} n'est pas un dossier.", name=p.name))
    return p


def walk_files(root: Path, hidden: bool = False):
    """Même parcours que les autres outils de fichiers : attributs « caché » de Windows et macOS respectés, liens
    symboliques ignorés."""
    from .essentiels import walk_files as walk

    yield from walk(root, hidden)


@register
class CompareFolders(BatchTool):
    id = "folder-compare"
    name = "Comparer deux dossiers"
    category = CAT
    description = "Liste les fichiers présents d'un seul côté ou différents entre deux dossiers (sauvegarde, clé USB…), et peut copier les manquants."
    keywords = "comparer dossiers synchroniser sauvegarde différences manquants copie"
    accept_dirs = True
    combine = True
    min_files = 2
    writes_output = False
    drop_text = "Déposez les deux dossiers à comparer (la référence en premier)"
    run_label = "Comparer"
    modifies_inputs = ("copy",)  # écrit dans le 2e dossier : masqué pour une IA sauf autorisation
    options = [
        Opt("method", "Comparer le contenu", "choice", "size", [("size", "Taille et date (rapide)"),
                                                               ("hash", "Contenu exact (lent, sûr)")]),
        Opt("hidden", "Inclure les fichiers cachés", "bool", False),
        Opt("copy", "Copier dans le 2e dossier les fichiers qui lui manquent", "bool", False),
    ]

    @staticmethod
    def digest(p: Path) -> str:
        h = hashlib.blake2b(digest_size=20)
        with open(p, "rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
        return h.hexdigest()

    def process_all(self, job, paths, o, out):
        if len(paths) != 2:
            raise ToolError(tr("choisissez exactement deux dossiers."))
        a, b = (need_dir(p) for p in paths)
        ra, rb = a.resolve(), b.resolve()
        if ra == rb:
            raise ToolError(tr("c'est deux fois le même dossier."))
        if ra.is_relative_to(rb) or rb.is_relative_to(ra):
            # l'un contient l'autre : la comparaison mélangerait les deux et la copie recopierait le dossier en lui-même
            raise ToolError(tr("un des deux dossiers est à l'intérieur de l'autre : choisissez deux dossiers distincts."))
        job.log(tr("Analyse de {a} et {b}…", a=a, b=b))
        fa = {p.relative_to(a): p for p in walk_files(a, o["hidden"])}
        fb = {p.relative_to(b): p for p in walk_files(b, o["hidden"])}
        only_a = sorted(set(fa) - set(fb))
        only_b = sorted(set(fb) - set(fa))
        common = sorted(set(fa) & set(fb))
        diff = []
        for i, rel in enumerate(common):
            job.check()
            job.fraction(i / max(len(common), 1) * (0.8 if o["copy"] else 1))
            sa, sb = fa[rel].stat(), fb[rel].stat()
            if sa.st_size != sb.st_size:
                diff.append((rel, tr("taille {human_size_st_size} ≠ {human_size_st_size2}", human_size_st_size=human_size(sa.st_size), human_size_st_size2=human_size(sb.st_size))))
            elif o["method"] == "hash":
                if self.digest(fa[rel]) != self.digest(fb[rel]):
                    diff.append((rel, tr("contenu différent")))
            elif abs(sa.st_mtime - sb.st_mtime) > 2:
                newer = tr("plus récent dans le 1er") if sa.st_mtime > sb.st_mtime else tr("plus récent dans le 2e")
                diff.append((rel, tr("dates différentes ({newer})", newer=newer)))
        job.log(tr("\n✔ {len_common} fichier(s) identique(s)", len_common=len(common) - len(diff)))
        for title, items in ((tr("Seulement dans « {name} »", name=a.name), only_a), (tr("Seulement dans « {name} »", name=b.name), only_b)):
            job.log(f"\n{title} : {len(items)}")
            for rel in items[:500]:
                job.log(f"   {rel}")
            if len(items) > 500:
                job.log(tr("   … et {len_items} autres", len_items=len(items) - 500))
        job.log(tr("\nDifférents : {len_diff}", len_diff=len(diff)))
        for rel, why in diff[:500]:
            job.log(f"   {rel}  — {why}")
        if o["copy"] and only_a:
            copied = skipped = 0
            for i, rel in enumerate(only_a):
                job.check()
                job.fraction(0.8 + 0.2 * i / len(only_a))
                dest = b / rel
                # disque insensible à la casse ou aux accents (macOS, clé USB…) : « Photo.JPG » peut désigner un
                # « photo.jpg » existant ; on ne remplace jamais un fichier du 2e dossier
                if dest.exists():
                    skipped += 1
                    job.log(tr("   ⚠ non copié (un fichier de même nom existe déjà) : {rel}", rel=rel))
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fa[rel], dest)
                copied += 1
            job.log(tr("\n→ {copied} fichier(s) copié(s) dans {b}", copied=copied, b=b) + (tr(", {skipped} ignoré(s)", skipped=skipped) if skipped else ""))
        return []


@register
class EmptyFolders(BatchTool):
    id = "empty-folders"
    modifies_inputs = ("delete",)
    name = "Supprimer les dossiers vides"
    category = CAT
    description = "Trouve les dossiers vides (ou ne contenant que des fichiers système comme .DS_Store, Thumbs.db) et les met à la corbeille."
    keywords = "dossiers vides nettoyer supprimer ménage arborescence"
    accept_dirs = True
    writes_output = False
    drop_text = "Déposez un ou plusieurs dossiers"
    run_label = "Rechercher"
    options = [Opt("delete", "Mettre les dossiers vides à la corbeille", "bool", False),
               Opt("junk", "Considérer vides les dossiers qui ne contiennent que .DS_Store, Thumbs.db, desktop.ini", "bool", True)]
    JUNK = {".ds_store", "thumbs.db", "desktop.ini", "._.ds_store"}

    def process(self, job, path, o, out):
        root = need_dir(path)
        empty: set[Path] = set()
        for dirpath, dirnames, filenames in os.walk(root, topdown=False):
            d = Path(dirpath)
            files = [f for f in filenames if not (o["junk"] and f.lower() in self.JUNK)]
            if not files and all((d / x) in empty for x in dirnames) and d != root:
                empty.add(d)
        tops = sorted(p for p in empty if p.parent not in empty)
        job.log(tr("{root} : {len_empty} dossier(s) vide(s)", root=root, len_empty=len(empty)))
        for p in tops:
            job.log(f"   {p.relative_to(root)}")
        if o["delete"] and tops:
            from .essentiels import move_to_trash

            n, errs = move_to_trash(tops)
            job.log(tr("→ {n} dossier(s) mis à la corbeille", n=n) + (tr(" ; échecs : {join_errs}", join_errs=', '.join(errs)) if errs else ""))
        return []


@register
class FolderTree(BatchTool):
    id = "folder-tree"
    name = "Exporter la liste d'un dossier"
    category = CAT
    description = "Crée l'arborescence d'un dossier en texte (tree) ou un inventaire CSV/Excel avec tailles et dates."
    keywords = "arborescence tree liste inventaire contenu dossier csv excel catalogue"
    accept_dirs = True
    drop_text = "Déposez un ou plusieurs dossiers"
    options = [
        Opt("fmt", "Format", "choice", "tree", [("tree", "Arborescence texte"), ("csv", "Inventaire CSV (Excel)"),
                                                ("md", "Liste Markdown")]),
        Opt("depth", "Profondeur maximale", "int", 0, minimum=0, maximum=50, help="0 = illimitée"),
        Opt("sizes", "Afficher les tailles", "bool", True, visible_if=("fmt", ("tree", "md"))),
        Opt("hidden", "Inclure les éléments cachés", "bool", False),
    ]

    def process(self, job, path, o, out):
        root = need_dir(path)
        maxd = o["depth"] or 10 ** 6
        if o["fmt"] == "csv":
            dest = out_path(out, root, ".csv", tr(" (inventaire)"))
            n = 0
            with open(dest, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Chemin", tr("Nom"), "Extension", tr("Taille (octets)"), tr("Taille"), tr("Modifié le"), tr("Dossier")])
                for p in walk_files(root, o["hidden"]):
                    rel = p.relative_to(root)
                    if len(rel.parts) > maxd:
                        continue
                    try:
                        st = p.stat()
                    except OSError:
                        continue
                    w.writerow(csv_safe([str(rel), p.name, p.suffix.lower().lstrip("."), st.st_size,
                                         human_size(st.st_size),
                                         from_timestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M"),
                                         str(rel.parent)]))
                    n += 1
            job.log(tr("{name} : {n} fichier(s) listé(s)", name=root.name, n=n))
            return dest

        sizes: dict[Path, int] = {}
        if o["sizes"]:  # tailles de tous les dossiers en un seul parcours (au lieu d'un parcours par dossier)
            for f in walk_files(root, o["hidden"]):
                job.check()
                try:
                    n = f.stat().st_size
                except OSError:
                    continue
                for anc in f.parents:
                    sizes[anc] = sizes.get(anc, 0) + n
                    if anc == root:
                        break

        def size_of(d: Path) -> int:
            return sizes.get(d, 0)

        lines = [f"{root.name}/" + (f"  ({human_size(size_of(root))})" if o["sizes"] else "")]
        counts = [0, 0]

        def rec(d: Path, prefix: str, depth: int):
            job.check()
            try:
                items = sorted((x for x in d.iterdir() if o["hidden"] or not x.name.startswith(".")),
                               key=lambda x: (not x.is_dir(), x.name.lower()))
            except OSError:
                return
            for k, x in enumerate(items):
                last = k == len(items) - 1
                if o["fmt"] == "tree":
                    branch, nxt = ("└── " if last else "├── "), ("    " if last else "│   ")
                else:
                    branch, nxt = "- ", "  "
                if x.is_dir() and not x.is_symlink():
                    counts[0] += 1
                    sz = f"  ({human_size(size_of(x))})" if o["sizes"] and depth < 3 else ""
                    lines.append(f"{prefix}{branch}{'**' + x.name + '/**' if o['fmt'] == 'md' else x.name + '/'}{sz}")
                    if depth + 1 < maxd:
                        rec(x, prefix + nxt, depth + 1)
                else:
                    counts[1] += 1
                    try:
                        sz = f"  ({human_size(x.stat().st_size)})" if o["sizes"] else ""
                    except OSError:
                        sz = ""
                    lines.append(f"{prefix}{branch}{x.name}{sz}")

        rec(root, "", 0)
        lines.append(tr("\n{counts} dossier(s), {counts2} fichier(s)", counts=counts[0], counts2=counts[1]))
        dest = out_path(out, root, ".md" if o["fmt"] == "md" else ".txt", tr(" (arborescence)"))
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return dest


# (signature, décalage, type, extension)
MAGIC = [
    (b"%PDF", 0, N_("Document PDF"), "pdf"), (b"\x89PNG\r\n\x1a\n", 0, N_("Image PNG"), "png"),
    (b"\xff\xd8\xff", 0, N_("Image JPEG"), "jpg"), (b"GIF8", 0, N_("Image GIF"), "gif"), (b"BM", 0, N_("Image BMP"), "bmp"),
    (b"II*\x00", 0, N_("Image TIFF"), "tif"), (b"MM\x00*", 0, N_("Image TIFF"), "tif"),
    (b"RIFF", 0, None, None), (b"8BPS", 0, N_("Image Photoshop"), "psd"), (b"\x00\x00\x01\x00", 0, N_("Icône Windows"), "ico"),
    (b"PK\x03\x04", 0, None, None), (b"Rar!\x1a\x07", 0, N_("Archive RAR"), "rar"), (b"7z\xbc\xaf\x27\x1c", 0, N_("Archive 7-Zip"), "7z"),
    (b"\x1f\x8b", 0, N_("Archive GZip"), "gz"), (b"BZh", 0, N_("Archive BZip2"), "bz2"), (b"\xfd7zXZ\x00", 0, N_("Archive XZ"), "xz"),
    (b"ustar", 257, N_("Archive TAR"), "tar"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", 0, N_("Document Office ancien (doc/xls/ppt/msg)"), "doc"),
    (b"{\\rtf", 0, N_("Document RTF"), "rtf"), (b"ID3", 0, N_("Audio MP3"), "mp3"), (b"\xff\xfb", 0, N_("Audio MP3"), "mp3"),
    (b"\xff\xf3", 0, N_("Audio MP3"), "mp3"), (b"fLaC", 0, N_("Audio FLAC"), "flac"), (b"OggS", 0, N_("Audio/vidéo Ogg"), "ogg"),
    (b"\x1aE\xdf\xa3", 0, N_("Vidéo Matroska/WebM"), "mkv"), (b"ftyp", 4, None, None), (b"MZ", 0, N_("Programme Windows"), "exe"),
    (b"\x7fELF", 0, N_("Programme Linux (ELF)"), ""), (b"SQLite format 3", 0, N_("Base SQLite"), "sqlite"),
    (b"wOFF", 0, N_("Police WOFF"), "woff"), (b"wOF2", 0, N_("Police WOFF2"), "woff2"), (b"\x00\x01\x00\x00", 0, N_("Police TrueType"), "ttf"),
    (b"OTTO", 0, N_("Police OpenType"), "otf"), (b"<?xml", 0, "XML", "xml"), (b"<svg", 0, N_("Image SVG"), "svg"),
    (b"\xca\xfe\xba\xbe", 0, N_("Classe Java / binaire macOS"), ""), (b"OTBX\x01", 0, N_("Fichier chiffré OpenToolbox"), "otbx"),
    (b"BEGIN:VCARD", 0, N_("Contact vCard"), "vcf"), (b"BEGIN:VCALENDAR", 0, N_("Calendrier iCalendar"), "ics"),
    (b"\x25\x21PS", 0, "PostScript", "ps"), (b"Cr24", 0, N_("Extension Chrome"), "crx"), (b"dex\n", 0, "Android DEX", "dex"),
]
# Formats qui partagent une signature : leur extension est correcte même si le contenu « ressemble » à une autre
EQUIV = {"jpg": {"jpg", "jpeg", "jfif", "jpe"},
         # RAW d'appareils photo bâtis sur TIFF
         "tif": {"tif", "tiff", "nef", "nrw", "cr2", "arw", "srf", "sr2", "dng", "orf", "rw2", "pef", "srw", "3fr", "erf",
                 "kdc", "dcr", "mos", "iiq", "rwl", "mef", "fff"},
         "mkv": {"mkv", "webm", "mka", "mks"},
         "mp4": {"mp4", "m4v", "m4a", "m4b", "m4r", "mov", "3gp", "3g2", "f4v", "heic", "heif", "avif", "cr3"},
         "ogg": {"ogg", "oga", "ogv", "opus", "spx"},
         # OLE : Office ancien, installeurs MSI, Outlook, Publisher, Visio…
         "doc": {"doc", "dot", "xls", "xlt", "ppt", "pps", "pot", "msg", "msi", "msp", "pub", "vsd", "mpp", "db"},
         # exécutables Windows (« MZ »)
         "exe": {"exe", "dll", "sys", "ocx", "cpl", "scr", "drv", "efi", "mui", "com", "pyd", "node", "ax"},
         "zip": {"zip", "jar", "war", "ear", "cbz", "kmz", "xpi", "ipa", "whl", "nupkg", "vsix", "3mf", "idml",
                 "sketch", "appx", "msix", "odg", "odf", "ott", "ots", "otp", "xlsb"},
         "docx": {"docx", "docm", "dotx", "dotm"}, "xlsx": {"xlsx", "xlsm", "xltx", "xltm", "xlam"},
         "pptx": {"pptx", "pptm", "potx", "potm", "ppsx", "ppsm"}, "odt": {"odt", "ott"}, "ods": {"ods", "ots"},
         "odp": {"odp", "otp"}, "apk": {"apk", "aab", "xapk"},
         "xml": {"xml", "svg", "html", "xhtml", "plist", "kml", "gpx", "xaml", "csproj", "config", "resx"},
         "gz": {"gz", "tgz"}, "ico": {"ico", "cur"}, "mp3": {"mp3"},
         "txt": {"txt", "md", "csv", "json", "log", "py", "js", "html", "css", "ini", "yaml", "yml"}}
# Extensions que l'outil sait reconnaître : un fichier dont l'extension n'en fait pas partie n'est jamais renommé
KNOWN_EXT = {e for *_, e in MAGIC if e} | {e for s in EQUIV.values() for e in s} | {"webp", "wav", "avi"}


def identify(p: Path) -> tuple[str, str]:
    with open(p, "rb") as f:
        head = f.read(4096)
    for sig, off, name, ext in MAGIC:
        if head[off:off + len(sig)] != sig:
            continue
        # « BM » : un vrai BMP a une taille d'en-tête connue (sinon : texte commençant par « BM… »)
        if sig == b"BM" and int.from_bytes(head[14:18], "little") not in (12, 40, 52, 56, 64, 108, 124):
            continue
        if sig == b"RIFF":
            kind = head[8:12]
            return {b"WEBP": (N_("Image WebP"), "webp"), b"WAVE": (N_("Audio WAV"), "wav"), b"AVI ": (N_("Vidéo AVI"), "avi")}.get(
                kind, (N_("Fichier RIFF"), ""))
        if sig == b"ftyp":
            brand = head[8:12]
            if brand in (b"heic", b"heix", b"mif1", b"msf1"):
                return N_("Image HEIC"), "heic"
            if brand in (b"avif", b"avis"):
                return N_("Image AVIF"), "avif"
            if brand.startswith(b"qt"):
                return tr("Vidéo QuickTime"), "mov"
            if brand in (b"M4A ", b"M4B "):
                return N_("Audio M4A"), "m4a"
            return tr("Vidéo MP4"), "mp4"
        if sig == b"PK\x03\x04":
            try:
                import zipfile

                names = zipfile.ZipFile(p).namelist()
            except Exception:  # noqa: BLE001
                return N_("Archive ZIP"), "zip"
            if "word/document.xml" in names:
                return N_("Document Word"), "docx"
            if "xl/workbook.xml" in names:
                return N_("Classeur Excel"), "xlsx"
            if "ppt/presentation.xml" in names:
                return tr("Présentation PowerPoint"), "pptx"
            if "mimetype" in names:
                mt = zipfile.ZipFile(p).read("mimetype").decode(errors="ignore")
                for k, v in (("text", (N_("Document OpenDocument"), "odt")), ("spreadsheet", (N_("Classeur OpenDocument"), "ods")),
                             ("presentation", (tr("Présentation OpenDocument"), "odp")), ("epub", (N_("Livre EPUB"), "epub"))):
                    if k in mt:
                        return v
            if "AndroidManifest.xml" in names:
                return N_("Application Android"), "apk"
            return N_("Archive ZIP"), "zip"
        assert name is not None and ext is not None  # seuls RIFF, ZIP et ftyp n'ont pas de nom : traités ci-dessus
        return name, ext
    try:
        head.decode("utf-8")
        t = head.lstrip()
        if t.startswith((b"{", b"[")):
            return tr("Texte JSON"), "json"
        if t[:15].lower().startswith((b"<!doctype html", b"<html")):
            return N_("Page HTML"), "html"
        return tr("Texte"), "txt"
    except UnicodeDecodeError:
        return N_("Type inconnu (binaire)"), ""


@register
class FileType(BatchTool):
    id = "file-type"
    modifies_inputs = ("fix",)
    name = "Identifier le vrai type d'un fichier"
    category = CAT
    description = "Lit la signature interne des fichiers pour reconnaître leur vrai format, même sans extension ou avec une mauvaise extension, et peut la corriger."
    keywords = "type fichier extension inconnue format signature magic corriger ouvrir"
    writes_output = False
    run_label = "Analyser"
    options = [Opt("fix", "Corriger les extensions incorrectes ou manquantes (renomme les fichiers)", "bool", False)]

    def process(self, job, path, o, out):
        name, ext = identify(path)
        cur = path.suffix.lower().lstrip(".")
        ok = not ext or cur == ext or cur in EQUIV.get(ext, {ext}) or (ext == "txt" and cur) or \
            any(cur in s and ext in s for s in EQUIV.values())
        mark = "✔" if ok else "⚠"
        msg = f"{mark} {path.name} : {tr(name)}" + ("" if ok else tr(" — l'extension devrait être .{ext}", ext=ext))
        if not ok and o["fix"] and ext and cur and cur not in KNOWN_EXT:
            msg += tr(" (extension inconnue de l'outil : non renommé par prudence)")
        elif not ok and o["fix"] and ext:
            dest = unique_path(path.with_suffix("." + ext) if cur else path.with_name(path.name + "." + ext))
            path.rename(dest)
            msg += tr(" → renommé en {name}", name=dest.name)
        job.log(msg)
        return []


MEDIA_EXT = ("jpg", "jpeg", "png", "heic", "heif", "webp", "tif", "tiff", "dng", "cr2", "nef", "arw", "gif", "mp4", "mov",
             "m4v", "3gp", "avi", "mkv")


def taken_at(p: Path) -> tuple[dt.datetime, str]:
    """Date de prise de vue : EXIF si disponible, sinon date dans le nom (IMG_20240512_…), sinon date du fichier."""
    if p.suffix.lower()[1:] in ("jpg", "jpeg", "heic", "heif", "tif", "tiff", "webp", "png", "dng"):
        try:
            from PIL import Image

            if p.suffix.lower() in (".heic", ".heif"):
                try:
                    import pillow_heif

                    pillow_heif.register_heif_opener()
                except ImportError:
                    pass
            with Image.open(p) as im:
                ex = im.getexif()
                raw = ex.get_ifd(0x8769).get(36867) or ex.get(306)
            if raw:
                return dt.datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S"), "EXIF"
        except Exception:  # noqa: BLE001, S110
            pass
    m = re.search(r"(20\d{2}|19\d{2})[-_.]?(\d{2})[-_.]?(\d{2})[-_ T.]?(\d{2})?[-_.:]?(\d{2})?[-_.:]?(\d{2})?", p.stem)
    if m:
        try:
            y, mo, d, h, mi, s = (int(x) if x else 0 for x in m.groups())
            return dt.datetime(y, mo, d, h, mi, s), "nom"
        except ValueError:
            pass
    return from_timestamp(p.stat().st_mtime), "fichier"


@register
class PhotosByDate(BatchTool):
    id = "photos-by-date"
    modifies_inputs = ("move",)
    name = "Classer des photos par date"
    category = CAT
    description = "Renomme photos et vidéos d'après leur date de prise de vue (EXIF) et/ou les range par année et mois."
    keywords = "photos date exif classer trier renommer année mois album prise de vue téléphone"
    extensions = MEDIA_EXT
    combine = True
    options = [
        Opt("folders", "Ranger dans", "choice", "ym", [("ym", "Année / Mois (2026/05 - mai)"), ("y", "Année"),
                                                       ("day", "Jour (2026-05-12)"), ("none", "Un seul dossier")]),
        Opt("rename", "Renommer", "choice", "date", [("date", "Date et heure (2026-05-12 14.32.10)"),
                                                     ("datename", "Date + nom d'origine"), ("keep", "Garder le nom")]),
        Opt("move", "Déplacer au lieu de copier", "bool", False),
    ]
    MONTHS = [N_("janvier"), N_("février"), N_("mars"), N_("avril"), N_("mai"), N_("juin"), N_("juillet"), N_("août"),
              N_("septembre"), N_("octobre"), N_("novembre"), N_("décembre")]

    def process_all(self, job, paths, o, out):
        stats = {"EXIF": 0, "nom": 0, "fichier": 0}
        res = []
        for i, p in enumerate(paths):
            job.check()
            job.fraction(i / len(paths))
            when, src = taken_at(p)
            stats[src] += 1
            sub = {"ym": f"{when:%Y}/{when:%m} - {tr(self.MONTHS[when.month - 1])}", "y": f"{when:%Y}",
                   "day": f"{when:%Y-%m-%d}", "none": ""}[o["folders"]]
            folder = out / sub if sub else out
            folder.mkdir(parents=True, exist_ok=True)
            stamp = f"{when:%Y-%m-%d %H.%M.%S}"
            name = {"date": stamp + p.suffix.lower(), "datename": f"{stamp} {p.name}", "keep": p.name}[o["rename"]]
            dest = unique_path(folder / name)
            (shutil.move if o["move"] else shutil.copy2)(p, dest)
            res.append(dest)
        job.log(tr("{len_res} fichier(s) classé(s). Dates : {EXIF} EXIF, {nom} d'après le nom, {fichier} d'après la date du fichier.", len_res=len(res), EXIF=stats['EXIF'], nom=stats['nom'], fichier=stats['fichier']))
        # dossiers de premier niveau créés (2026, 2025…) ou fichiers, s'ils sont rangés directement
        return sorted({out / d.relative_to(out).parts[0] for d in res})


ENCODINGS = [("utf-8-sig", "UTF-8"), ("utf-16", "UTF-16"), ("cp1252", "Windows-1252"), ("latin-1", "ISO-8859-1")]


def read_text_any(p: Path) -> tuple[str, str]:
    data = p.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "UTF-16"
    for enc, lab in ENCODINGS:
        if enc == "utf-16":
            continue
        try:
            text = data.decode(enc)
            return text, lab + (tr(" (avec BOM)") if enc == "utf-8-sig" and data.startswith(b"\xef\xbb\xbf") else "")
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1"), "ISO-8859-1"


MOJIBAKE = re.compile("[ÂÃÅâ][\x80-\xbf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc"
                      "\u2013\u2014\u2018-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122 ]{1,2}")


def fix_mojibake(text: str) -> tuple[str, int]:
    """Répare le texte UTF-8 relu à tort en Windows-1252 (« CafÃ© » → « Café »). Renvoie (texte, nb de corrections)."""
    count = 0

    def rep(m):
        nonlocal count
        s = m.group(0)
        for k in (len(s), 2):
            try:
                fixed = s[:k].encode("cp1252").decode("utf-8") + s[k:]
                count += 1
                return fixed
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
        if s == "Ã  ":  # « à » dont l'espace insécable est devenue une espace normale
            count += 1
            return "à" + s[2:]
        return s

    return MOJIBAKE.sub(rep, text), count


TEXT_EXT = ("txt", "csv", "tsv", "md", "srt", "vtt", "ass", "json", "xml", "html", "htm", "css", "js", "ts", "py", "ini",
            "cfg", "conf", "log", "yaml", "yml", "sql", "sh", "bat", "ps1", "tex", "rtf", "nfo", "properties", "toml", "php",
            "java", "c", "h", "cpp", "rs", "go", "rb", "lua", "env")


@register
class TextEncoding(BatchTool):
    id = "text-encoding"
    name = "Convertir l'encodage de fichiers texte"
    category = CAT
    description = "Répare les accents cassés (Ã©, �) en convertissant en UTF-8, et uniformise les fins de ligne (Windows / Linux)."
    keywords = "encodage utf-8 accents cassés latin-1 ansi windows-1252 fins de ligne crlf lf sous-titres"
    extensions = TEXT_EXT
    options = [
        Opt("enc", "Encodage final", "choice", "utf-8", [("utf-8", "UTF-8 (recommandé)"), ("utf-8-sig", "UTF-8 avec BOM (Excel)"),
                                                          ("cp1252", "Windows-1252 (ANSI)"), ("utf-16", "UTF-16")]),
        Opt("eol", "Fins de ligne", "choice", "keep", [("keep", "Inchangées"), ("lf", "Linux / macOS (LF)"),
                                                       ("crlf", "Windows (CRLF)")]),
        Opt("fixmoji", "Réparer le « double encodage » (Ã© → é)", "bool", True),
        Opt("trim", "Supprimer les espaces en fin de ligne", "bool", False),
    ]

    def process(self, job, path, o, out):
        text, enc = read_text_any(path)
        fixed = 0
        if o["fixmoji"]:
            text, fixed = fix_mojibake(text)
        if o["trim"]:
            text = "\n".join(line.rstrip() for line in text.split("\n"))
        if o["eol"] != "keep":
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            if o["eol"] == "crlf":
                text = text.replace("\n", "\r\n")
        dest = out_path(out, path, path.suffix)
        try:
            dest.write_bytes(text.encode(o["enc"]))
        except UnicodeEncodeError as e:
            dest.unlink(missing_ok=True)
            raise ToolError(tr("caractère impossible à écrire en {enc} : « {text} ». Choisissez UTF-8.", enc=o['enc'], text=text[e.start]))
        job.log(f"{path.name} : {enc} → {o['enc'].upper()}" + (tr(" (accents réparés)") if fixed else ""))
        return dest


@register
class ReplaceInFiles(BatchTool):
    id = "replace-in-files"
    name = "Rechercher / remplacer dans des fichiers"
    category = CAT
    description = "Remplace un texte dans de nombreux fichiers d'un coup (code, sous-titres, CSV, configurations…)."
    keywords = "rechercher remplacer fichiers masse lot sed texte code"
    extensions = TEXT_EXT
    options = [
        Opt("find", "Rechercher", "str", ""),
        Opt("repl", "Remplacer par", "str", ""),
        Opt("regex", "Expression régulière", "bool", False),
        Opt("case", "Respecter la casse", "bool", True),
        Opt("dry", "Simulation : seulement compter les occurrences", "bool", False),
    ]

    def validate(self, o):
        if not o["find"]:
            return tr("Saisissez le texte à rechercher.")
        if o["regex"]:
            import regex

            try:
                regex.compile(o["find"])
            except regex.error as e:
                return tr("Expression invalide : {e}", e=e)
        return None

    def process(self, job, path, o, out):
        text, enc = read_text_any(path)
        import regex

        pat = regex.compile(o["find"] if o["regex"] else regex.escape(o["find"]), 0 if o["case"] else regex.I)
        repl = o["repl"] if o["regex"] else o["repl"].replace("\\", "\\\\")
        try:
            new, n = pat.subn(repl, text, timeout=REGEX_TIMEOUT)
        except TimeoutError:
            raise ToolError(tr(REGEX_SLOW)) from None
        except (regex.error, IndexError) as e:  # référence à un groupe absent (\3)
            raise ToolError(tr("remplacement invalide : {e}", e=e))
        job.log(tr("{name} : {n} occurrence(s)", name=path.name, n=n))
        if o["dry"] or not n:
            return []
        dest = out_path(out, path, path.suffix)
        enc_name = {"UTF-16": "utf-16", "Windows-1252": "cp1252", "ISO-8859-1": "latin-1"}.get(enc.split(" ")[0], "utf-8")
        if "BOM" in enc:
            enc_name = "utf-8-sig"
        with open(dest, "w", encoding=enc_name, newline="") as f:
            f.write(new)
        return dest


@register
class MergeTextFiles(BatchTool):
    id = "merge-text"
    name = "Fusionner des fichiers texte / CSV"
    category = CAT
    description = "Assemble plusieurs fichiers texte, CSV ou logs en un seul. Pour les CSV, l'en-tête n'est gardé qu'une fois."
    keywords = "fusionner concaténer csv texte combiner assembler logs exports"
    extensions = TEXT_EXT
    combine = True
    min_files = 2
    options = [
        Opt("csv", "Fichiers CSV avec en-tête (ne le garder qu'une fois)", "bool", True),
        Opt("sep", "Ajouter le nom de chaque fichier comme séparateur", "bool", False),
        Opt("name", "Nom du fichier", "str", "Fusion"),
    ]

    def process_all(self, job, paths, o, out):
        parts = []
        header = None
        for p in paths:
            job.check()
            text, _ = read_text_any(p)
            text = text.replace("\r\n", "\n").rstrip("\n")
            lines = text.split("\n")
            if o["csv"] and p.suffix.lower() in (".csv", ".tsv"):
                if header is None:
                    header = lines[0]
                    parts.append(header)
                elif lines and lines[0].strip() != header.strip():
                    job.log(tr("⚠ {name} : en-tête différent, conservé tel quel.", name=p.name))
                    parts.append(lines[0])
                lines = lines[1:]
            if o["sep"]:
                parts.append(f"===== {p.name} =====")
            parts.extend(lines)
        ext = paths[0].suffix.lower() if len({p.suffix.lower() for p in paths}) == 1 else ".txt"
        dest = unique_path(out / f"{safe_name(o['name'] or 'Fusion')}{ext}")
        dest.write_text("\n".join(parts) + "\n", encoding="utf-8")
        job.log(tr("{len_paths} fichiers, {len_parts} lignes", len_paths=len(paths), len_parts=len(parts)))
        return dest
