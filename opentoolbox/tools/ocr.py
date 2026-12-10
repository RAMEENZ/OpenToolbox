"""Reconnaissance de texte (OCR) avec Tesseract : PDF consultables et texte des images."""
from __future__ import annotations

import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from ..core import BatchTool, Opt, ToolError, _popen_kwargs, find_exe, out_path, unique_path
from . import register

TESSERACT_HINT = (
    "Tesseract (moteur de reconnaissance de texte) est introuvable.\n"
    "• Linux : installez « tesseract » et la langue française (tesseract-data-fra / tesseract-ocr-fra).\n"
    "• Windows : « winget install UB-Mannheim.TesseractOCR » (cochez la langue française)."
)
LANG_NAMES = {
    "fra": "Français", "eng": "Anglais", "deu": "Allemand", "spa": "Espagnol", "ita": "Italien", "por": "Portugais",
    "nld": "Néerlandais", "pol": "Polonais", "rus": "Russe", "ara": "Arabe", "chi_sim": "Chinois simplifié",
    "chi_tra": "Chinois traditionnel", "jpn": "Japonais", "kor": "Coréen", "tur": "Turc", "ukr": "Ukrainien",
    "afr": "Afrikaans", "ces": "Tchèque", "swe": "Suédois", "dan": "Danois", "nor": "Norvégien", "fin": "Finnois",
    "ell": "Grec", "heb": "Hébreu", "hin": "Hindi", "vie": "Vietnamien", "cat": "Catalan", "ron": "Roumain",
}


def tesseract() -> str:
    exe = find_exe("tesseract")
    if not exe:
        for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if Path(p).is_file():
                return p
        raise ToolError(TESSERACT_HINT)
    return exe


@lru_cache(maxsize=1)
def installed_langs() -> tuple[str, ...]:
    try:
        r = subprocess.run([tesseract(), "--list-langs"], capture_output=True, text=True, timeout=10, **_popen_kwargs())
    except (ToolError, OSError, subprocess.TimeoutExpired):
        return ()
    langs = [x.strip() for x in r.stdout.splitlines()[1:] if x.strip() and x.strip() not in ("osd", "equ")]
    return tuple(langs)


def lang_choices() -> list[tuple[str, str]]:
    langs = installed_langs()
    if not langs:
        return [("fra", "Français"), ("eng", "Anglais"), ("fra+eng", "Français + anglais")]
    ch = [(lg, LANG_NAMES.get(lg, lg)) for lg in sorted(langs, key=lambda x: (x not in ("fra", "eng"), x))]
    if "fra" in langs and "eng" in langs:
        ch.insert(0, ("fra+eng", "Français + anglais"))
    return ch


def check_lang(lang: str) -> None:
    langs = installed_langs()
    missing = [x for x in lang.split("+") if langs and x not in langs]
    if missing:
        raise ToolError(f"langue non installée pour Tesseract : {', '.join(missing)}.\n{TESSERACT_HINT}")


LANG_OPT = Opt("lang", "Langue du texte", "choice", lang_choices()[0][0], lang_choices(),
               help="Installez d'autres langues avec le paquet tesseract de votre système.")


@register
class OcrPdf(BatchTool):
    id = "pdf-ocr"
    name = "Rendre un PDF consultable (OCR)"
    category = "PDF"
    description = ("Reconnaît le texte des PDF numérisés pour pouvoir le rechercher, le sélectionner et le copier "
                   "(nécessite Tesseract).")
    keywords = "ocr scan numérisé reconnaissance texte consultable recherche tesseract"
    extensions = ("pdf",)
    options = [
        LANG_OPT,
        Opt("dpi", "Résolution d'analyse", "choice", 300, [(200, "200 ppp (rapide)"), (300, "300 ppp (recommandé)"),
                                                           (400, "400 ppp (petits caractères)")]),
        Opt("skip", "Garder telles quelles les pages qui contiennent déjà du texte", "bool", True),
    ]

    def process(self, job, path, o, out):
        import pypdfium2 as pdfium
        from pypdf import PdfReader, PdfWriter

        from .pdf import open_pdf

        exe = tesseract()
        check_lang(o["lang"])
        src = open_pdf(path)
        doc = pdfium.PdfDocument(str(path))
        w = PdfWriter()
        n = len(doc)
        done = 0
        with tempfile.TemporaryDirectory(prefix="otb-ocr-") as tmp:
            for i in range(n):
                job.check()
                job.fraction(i / n)
                if o["skip"]:
                    try:
                        has_text = len((src.pages[i].extract_text() or "").strip()) > 20
                    except Exception:  # noqa: BLE001
                        has_text = False
                    if has_text:
                        w.add_page(src.pages[i])
                        continue
                img = doc[i].render(scale=o["dpi"] / 72).to_pil().convert("RGB")
                png = Path(tmp) / f"p{i}.jpg"
                img.save(png, quality=80, dpi=(o["dpi"], o["dpi"]))
                base = Path(tmp) / f"p{i}"
                job.exec_cmd([exe, png, base, "-l", o["lang"], "--dpi", str(o["dpi"]), "pdf"])
                page = PdfReader(str(base) + ".pdf").pages[0]
                # remet la page à la taille d'origine (Tesseract la dimensionne selon la résolution)
                ow, oh = float(src.pages[i].mediabox.width), float(src.pages[i].mediabox.height)
                pw, ph = float(page.mediabox.width), float(page.mediabox.height)
                if pw and ph and (abs(pw - ow) > 1 or abs(ph - oh) > 1):
                    page.scale(ow / pw, oh / ph)
                w.add_page(page)
                done += 1
            dest = out_path(out, path, tag=" (OCR)")
            w.write(str(dest))
        doc.close()
        job.log(f"{path.name} : {done} page(s) reconnue(s) sur {n}.")
        return dest


@register
class OcrImages(BatchTool):
    id = "img-ocr"
    name = "Lire le texte d'une image (OCR)"
    category = "Images"
    description = "Extrait le texte de photos, captures d'écran ou documents numérisés dans un fichier .txt (Tesseract)."
    keywords = "ocr texte capture photo scan reconnaissance copier tesseract"
    extensions = ("png", "jpg", "jpeg", "jfif", "webp", "bmp", "tif", "tiff", "gif", "heic", "heif")
    options = [
        LANG_OPT,
        Opt("combine", "Regrouper tous les textes dans un seul fichier", "bool", False),
    ]
    combine = True

    def process_all(self, job, paths, o, out):
        from .images import flatten, open_image

        exe = tesseract()
        check_lang(o["lang"])
        texts = []
        results = []
        with tempfile.TemporaryDirectory(prefix="otb-ocr-") as tmp:
            for i, p in enumerate(paths):
                job.check()
                job.fraction(i / len(paths))
                try:
                    im = flatten(open_image(p))
                    if max(im.size) < 1500:  # Tesseract lit mieux les petits textes agrandis
                        f = 1500 / max(im.size)
                        im = im.resize((int(im.width * f), int(im.height * f)))
                    src = Path(tmp) / f"i{i}.png"
                    im.save(src)
                    text = job.exec_cmd([exe, src, "stdout", "-l", o["lang"]]).strip()
                except ToolError as e:
                    job.log(f"✖ {p.name} : {e}")
                    continue
                job.log(f"{p.name} : {len(text.split())} mot(s)")
                if o["combine"]:
                    texts.append(f"=== {p.name} ===\n{text}\n")
                else:
                    dest = out_path(out, p, ".txt")
                    dest.write_text(text + "\n", encoding="utf-8")
                    results.append(dest)
        if o["combine"] and texts:
            dest = unique_path(out / "Texte reconnu.txt")
            dest.write_text("\n".join(texts), encoding="utf-8")
            results.append(dest)
        return results
