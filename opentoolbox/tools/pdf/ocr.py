"""Reconnaissance de texte (OCR) avec Tesseract : PDF consultables et texte des images.

Le moteur est intégré (module tesserocr, qui embarque libtesseract) ; les langues sont téléchargées au premier
besoin. Le programme « tesseract » du système ne sert qu'en secours.
"""
from __future__ import annotations

import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from ...core import BatchTool, Opt, ToolError, _popen_kwargs, find_exe, out_path, unique_path
from .. import register
from ...i18n import N_, tr

TESSERACT_HINT = N_(
    "Tesseract (moteur de reconnaissance de texte) est introuvable.\n"
    "• Linux : installez « tesseract » et la langue française (tesseract-data-fra / tesseract-ocr-fra).\n"
    "• Windows : « winget install UB-Mannheim.TesseractOCR » (cochez la langue française)."
)
LANG_NAMES = {
    "fra": N_("Français"), "eng": N_("Anglais"), "deu": N_("Allemand"), "spa": N_("Espagnol"), "ita": N_("Italien"), "por": N_("Portugais"),
    "nld": N_("Néerlandais"), "pol": N_("Polonais"), "rus": N_("Russe"), "ara": N_("Arabe"), "chi_sim": N_("Chinois simplifié"),
    "chi_tra": N_("Chinois traditionnel"), "jpn": N_("Japonais"), "kor": N_("Coréen"), "tur": N_("Turc"), "ukr": N_("Ukrainien"),
    "afr": N_("Afrikaans"), "ces": N_("Tchèque"), "swe": N_("Suédois"), "dan": N_("Danois"), "nor": N_("Norvégien"), "fin": N_("Finnois"),
    "ell": N_("Grec"), "heb": N_("Hébreu"), "hin": N_("Hindi"), "vie": N_("Vietnamien"), "cat": N_("Catalan"), "ron": N_("Roumain"),
}


def embedded():
    try:
        import tesserocr

        return tesserocr
    except ImportError:
        return None


def tesseract() -> str:
    exe = find_exe("tesseract")
    if not exe:
        for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if Path(p).is_file():
                return p
        raise ToolError(tr(TESSERACT_HINT))
    return exe


@lru_cache(maxsize=1)
def installed_langs() -> tuple[str, ...]:
    if embedded():
        return ()  # toutes les langues sont proposées : elles se téléchargent au premier usage
    try:
        r = subprocess.run([tesseract(), "--list-langs"], capture_output=True, text=True, errors="replace", timeout=10, **_popen_kwargs())
    except (ToolError, OSError, subprocess.TimeoutExpired):
        return ()
    langs = [x.strip() for x in r.stdout.splitlines()[1:] if x.strip() and x.strip() not in ("osd", "equ")]
    return tuple(langs)


def lang_choices() -> list[tuple[str, str]]:
    langs = installed_langs()
    if not langs:
        rest = sorted(((k, v) for k, v in LANG_NAMES.items() if k not in ("fra", "eng")), key=lambda kv: kv[1])
        return [("fra", tr("Français")), ("fra+eng", tr("Français + anglais")), ("eng", "Anglais"), *rest]
    ch = [(lg, LANG_NAMES.get(lg, lg)) for lg in sorted(langs, key=lambda x: (x not in ("fra", "eng"), x))]
    if "fra" in langs and "eng" in langs:
        ch.insert(0, ("fra+eng", tr("Français + anglais")))
    return ch


def check_lang(lang: str) -> None:
    if embedded():
        return
    langs = installed_langs()
    missing = [x for x in lang.split("+") if langs and x not in langs]
    if missing:
        raise ToolError(tr("langue non installée pour Tesseract : {join_missing}.\n{TESSERACT_HINT}", join_missing=', '.join(missing), TESSERACT_HINT=tr(TESSERACT_HINT)))


LANG_OPT = Opt("lang", "Langue du texte", "choice", lang_choices()[0][0], lang_choices(),
               help="Les langues autres que le français et l'anglais se téléchargent automatiquement "
                    "à la première utilisation (1 à 15 Mo).")


def open_api(job, lang: str):
    """Moteur Tesseract intégré, prêt pour la langue demandée (téléchargée si besoin)."""
    from ...components import prepare_tessdata

    ts = embedded()
    path = prepare_tessdata(job, lang.split("+"))
    try:
        return ts.PyTessBaseAPI(path=str(path), lang=lang)
    except RuntimeError as e:
        raise ToolError(tr("moteur OCR indisponible pour « {lang} » ({e}).", lang=lang, e=e))


@register
class OcrPdf(BatchTool):
    id = "pdf-ocr"
    name = "Rendre un PDF consultable (OCR)"
    category = "PDF"
    description = ("Reconnaît le texte des PDF numérisés pour pouvoir le rechercher, le sélectionner et le copier "
                   "(moteur intégré, aucune installation).")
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

        from .essentiels import open_pdf

        api = open_api(job, o["lang"]) if embedded() else None
        try:
            return self._run(job, path, o, out, api, pdfium, PdfReader, PdfWriter, open_pdf)
        finally:
            if api:
                api.End()

    def _run(self, job, path, o, out, api, pdfium, PdfReader, PdfWriter, open_pdf):
        exe = None if api else tesseract()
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
                if api:
                    api.SetVariable("tessedit_create_pdf", "1")
                    api.SetVariable("user_defined_dpi", str(o["dpi"]))
                    if not api.ProcessPages(str(base), str(png)):
                        raise ToolError(tr("échec de la reconnaissance sur la page {i}.", i=i + 1))
                else:
                    job.exec_cmd([exe, png, base, "-l", o["lang"], "--dpi", str(o["dpi"]), "pdf"])
                page = PdfReader(str(base) + ".pdf").pages[0]
                # remet la page à la taille d'origine (Tesseract la dimensionne selon la résolution) : zone visible
                # (CropBox), dans le sens d'affichage (PDFium a rendu la page déjà tournée)
                box = src.pages[i].cropbox
                ow, oh = float(box.width), float(box.height)
                if src.pages[i].rotation % 180 == 90:
                    ow, oh = oh, ow
                pw, ph = float(page.mediabox.width), float(page.mediabox.height)
                page = w.add_page(page)  # transformée une fois dans le document (pypdf 7 l'exige)
                if pw and ph and (abs(pw - ow) > 1 or abs(ph - oh) > 1):
                    page.scale(ow / pw, oh / ph)
                done += 1
            dest = out_path(out, path, tag=tr(" (OCR)"))
            w.write(str(dest))
        doc.close()
        job.log(tr("{name} : {done} page(s) reconnue(s) sur {n}.", name=path.name, done=done, n=n))
        return dest


@register
class OcrImages(BatchTool):
    id = "img-ocr"
    name = "Lire le texte d'une image (OCR)"
    category = "Images"
    description = "Extrait le texte de photos, captures d'écran ou documents numérisés dans un fichier .txt."
    keywords = "ocr texte capture photo scan reconnaissance copier tesseract"
    extensions = ("png", "jpg", "jpeg", "jfif", "webp", "bmp", "tif", "tiff", "gif", "heic", "heif")
    options = [
        LANG_OPT,
        Opt("combine", "Regrouper tous les textes dans un seul fichier", "bool", False),
    ]
    combine = True

    def process_all(self, job, paths, o, out):

        api = open_api(job, o["lang"]) if embedded() else None
        try:
            return self._run(job, paths, o, out, api)
        finally:
            if api:
                api.End()

    def _run(self, job, paths, o, out, api):
        from ..images.essentiels import flatten, open_image

        exe = None if api else tesseract()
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
                    if api:
                        api.SetImage(im.convert("RGB"))
                        text = (api.GetUTF8Text() or "").strip()
                    else:
                        src = Path(tmp) / f"i{i}.png"
                        im.save(src)
                        text = job.exec_cmd([exe, src, "stdout", "-l", o["lang"]]).strip()
                except ToolError as e:
                    job.log(f"✖ {p.name} : {e}")
                    continue
                job.log(tr("{name} : {len} mot(s)", name=p.name, len=len(text.split())))
                if o["combine"]:
                    texts.append(f"=== {p.name} ===\n{text}\n")
                else:
                    dest = out_path(out, p, ".txt")
                    dest.write_text(text + "\n", encoding="utf-8")
                    results.append(dest)
        if o["combine"] and texts:
            dest = unique_path(out / tr("Texte reconnu.txt"))
            dest.write_text("\n".join(texts), encoding="utf-8")
            results.append(dest)
        return results
