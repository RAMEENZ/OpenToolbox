"""Résultats vérifiés : les outils les plus utilisés produisent le BON fichier, pas seulement « un » fichier.

    python tests/results_test.py

Le test de fumée vérifie qu'aucun outil ne plante ; ici on ouvre chaque résultat : nombre de pages, dimensions,
durée, contenu. Les vérifications qui demandent FFmpeg ou Tesseract sont ignorées s'ils manquent.
"""
from __future__ import annotations

import base64
import hashlib
import io
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from opentoolbox.core import headless_qt_env, headless_qt_fonts  # noqa: E402

headless_qt_env()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
headless_qt_fonts()

from PIL import Image  # noqa: E402
from pypdf import PdfReader, PdfWriter  # noqa: E402

from opentoolbox import core  # noqa: E402
from opentoolbox.core import Job, find_exe, run_batch  # noqa: E402
from opentoolbox.mcp_server import opt_default  # noqa: E402
from opentoolbox.tools import load_all  # noqa: E402

TOOLS = {t.id: t for t in load_all()}
failures: list[str] = []
skipped: list[str] = []
checked = 0
BASE = Path(tempfile.mkdtemp(prefix="otb-results-"))


def check(label: str, ok: bool, detail: object = "") -> None:
    global checked
    checked += 1
    if not ok:
        failures.append(f"{label} {detail}".strip())


LOG: list[str] = []


def run(tid: str, inputs: list[Path], **opts) -> list[Path]:
    """Lance un outil par lots avec ses réglages par défaut (sauf opts) ; renvoie ses résultats (journal : LOG)."""
    t = TOOLS[tid]
    o = {x.key: opt_default(x) for x in t.options} | opts
    out = Path(tempfile.mkdtemp(dir=BASE, prefix=tid + "-"))
    job = Job(lambda j: None)
    LOG.clear()
    job.logged.connect(LOG.append)
    core._CURRENT.job = job
    res = run_batch(job, t, inputs, o, out if t.writes_output else None)
    if job.unexpected:
        raise AssertionError(job.unexpected[0])
    return res


def make_pdf(path: Path, pages: int, size=(595, 842)) -> Path:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(*size)
    w.write(path)
    return path


def pages(p: Path) -> int:
    return len(PdfReader(str(p)).pages)


def guarded(label: str, fn) -> None:
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        failures.append(f"{label} : {type(e).__name__}: {e}")


src = BASE / "entrees"
src.mkdir()
a, b = make_pdf(src / "a.pdf", 2), make_pdf(src / "b.pdf", 3)
photo = src / "photo.jpg"
Image.effect_noise((1200, 800), 60).convert("RGB").save(photo, quality=95)
png = src / "image.png"
Image.new("RGBA", (300, 200), (10, 120, 200, 128)).save(png)


# --------------------------------------------------------------------------- PDF
def pdf_tests():
    (m,) = run("pdf-merge", [a, b])
    check("pdf-merge : 2 + 3 pages", pages(m) == 5, pages(m))
    parts = run("pdf-split", [b], mode="each")
    check("pdf-split : une page par fichier", len(parts) == 3 and all(pages(p) == 1 for p in parts), len(parts))
    (r,) = run("pdf-rotate", [a], angle=90)
    check("pdf-rotate : 90°", all(int(p.get("/Rotate", 0)) % 360 == 90 for p in PdfReader(str(r)).pages))
    imgs = run("pdf-to-images", [a], fmt="png", dpi=72)
    check("pdf-to-images : une image par page", len(imgs) == 2, len(imgs))
    with Image.open(imgs[0]) as im:
        check("pdf-to-images : A4 à 72 ppp", abs(im.width - 595) <= 2 and abs(im.height - 842) <= 2, im.size)
    (pdf,) = run("images-to-pdf", [photo, png])
    check("images-to-pdf : une page par image", pages(pdf) == 2, pages(pdf))
    (locked,) = run("pdf-protect", [a], pw="secret-42", pw2="secret-42")
    rd = PdfReader(str(locked))
    check("pdf-protect : chiffré", rd.is_encrypted)
    check("pdf-protect : s'ouvre avec le mot de passe", rd.decrypt("secret-42") != 0 and len(rd.pages) == 2)
    check("pdf-protect : original intact", not PdfReader(str(a)).is_encrypted)


# --------------------------------------------------------------------------- images
def image_tests():
    (small,) = run("img-resize", [photo], mode="long", size=600)
    with Image.open(small) as im:
        check("img-resize : grand côté 600, proportions gardées", im.size == (600, 400), im.size)
    (comp,) = run("img-compress", [photo], quality=60)
    check("img-compress : plus léger", comp.stat().st_size < photo.stat().st_size,
          (comp.stat().st_size, photo.stat().st_size))
    (conv,) = run("img-convert", [png], fmt="jpg")
    with Image.open(conv) as im:
        check("img-convert : JPEG", im.format == "JPEG" and conv.suffix.lower() in (".jpg", ".jpeg"), im.format)
    (rot,) = run("img-rotate", [photo], op="r90")
    with Image.open(rot) as im:
        check("img-rotate : largeur et hauteur échangées", im.size == (800, 1200), im.size)

    from opentoolbox.tools.workflow import run_chain

    dest = BASE / "chaine"
    steps = [(TOOLS[tid], {o.key: opt_default(o) for o in TOOLS[tid].options} | opts)
             for tid, opts in (("img-resize", {"size": 600}), ("img-convert", {"fmt": "png"}))]
    (result,) = run_chain(Job(lambda j: None), steps, [photo], dest)
    with Image.open(result) as im:
        check("chaîne : taille et format", im.size == (600, 400) and im.format == "PNG")
    check("chaîne : seul le résultat final est publié", list(dest.iterdir()) == [result])


# --------------------------------------------------------------------------- fichiers
def file_tests():
    (z,) = run("zip", [a, png])
    with zipfile.ZipFile(z) as zf:
        names = sorted(Path(n).name for n in zf.namelist())
        check("zip : les deux fichiers", names == ["a.pdf", "image.png"], names)
        check("zip : contenu identique", zf.read(next(n for n in zf.namelist() if n.endswith("a.pdf"))) == a.read_bytes())
    from opentoolbox.tools.fichiers.essentiels import decrypt_file, encrypt_file, rename_pairs

    job = Job(lambda j: None)
    enc, dec = BASE / "a.pdf.otbx", BASE / "a-dechiffre.pdf"
    encrypt_file(job, a, enc, "phrase de passe")
    decrypt_file(job, enc, dec, "phrase de passe")
    check("chiffrement : aller-retour identique", dec.read_bytes() == a.read_bytes())
    check("chiffrement : rien en clair", b"%PDF" not in enc.read_bytes())
    # renommage croisé (a ↔ b) : aucun fichier écrasé
    d = Path(tempfile.mkdtemp(dir=BASE))
    (d / "x.txt").write_text("x")
    (d / "y.txt").write_text("y")
    rename_pairs([(d / "x.txt", d / "y.txt"), (d / "y.txt", d / "x.txt")])
    check("renommage croisé", (d / "x.txt").read_text() == "y" and (d / "y.txt").read_text() == "x")
    other = Path(tempfile.mkdtemp(dir=BASE))
    (other / "x.txt").write_text("existant")
    run("folder-compare", [d, other], copy=True)
    check("comparaison : copie des manquants uniquement",
          (other / "x.txt").read_text() == "existant" and (other / "y.txt").read_text() == "x")


# --------------------------------------------------------------------------- texte
def text_tests():
    tr_ = TOOLS["base64"]
    o = {x.key: opt_default(x) for x in tr_.options}
    check("base64 : encodage", tr_.transform("é à ç", o).strip() == base64.b64encode("é à ç".encode()).decode())
    t = TOOLS["slug"]
    s = t.transform("Été à Paris : l'Œuvre !", {x.key: opt_default(x) for x in t.options}).strip()
    check("slug : sans accents ni ponctuation", s == "ete-a-paris-l-oeuvre", s)
    run("hash-files", [a], alg="sha256")  # n'écrit rien : l'empreinte est dans le journal
    want = hashlib.sha256(a.read_bytes()).hexdigest()
    check("hash-files : SHA-256 exact", any(want in line for line in LOG), LOG[:2])


# --------------------------------------------------------------------------- audio, vidéo, OCR
def media_tests():
    import subprocess

    from opentoolbox.tools.media.essentiels import duration, probe, streams

    ff = find_exe("ffmpeg")
    if not ff:
        skipped.append("vidéo et audio (FFmpeg absent)")
        return
    vid, wav = src / "video.mp4", src / "son.wav"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=4", "-f", "lavfi",
                    "-i", "sine=f=440:d=4", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(vid)], check=True)
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=330:d=4", str(wav)], check=True)
    (mp3,) = run("audio-convert", [wav], fmt="mp3")
    info = probe(mp3)
    check("audio-convert : MP3", mp3.suffix == ".mp3" and any(s.get("codec_name") == "mp3" for s in streams(info, "audio")))
    check("audio-convert : durée gardée", abs(duration(info) - 4) < 0.3, duration(info))
    (cut,) = run("media-trim", [vid], start="0:01", end="0:03")
    check("media-trim : 2 s", abs(duration(probe(cut)) - 2) < 0.3, duration(probe(cut)))
    (webm,) = run("video-convert", [vid], fmt="webm")
    info = probe(webm)
    check("video-convert : WebM, durée gardée", webm.suffix == ".webm" and abs(duration(info) - 4) < 0.3,
          duration(info))
    v = streams(info, "video")
    check("video-convert : dimensions gardées", bool(v) and (v[0].get("width"), v[0].get("height")) == (320, 240))


def ocr_tests():
    from opentoolbox.tools.pdf.ocr import installed_langs

    if not find_exe("tesseract") or "fra" not in installed_langs():
        skipped.append("OCR (Tesseract ou langue fra absents)")
        return
    from PIL import ImageDraw, ImageFont

    im = Image.new("RGB", (1240, 400), "white")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 64)
    except OSError:
        font = ImageFont.load_default(size=64)
    ImageDraw.Draw(im).text((60, 150), "FACTURE 2026 TOTAL", fill="black", font=font)
    buf = io.BytesIO()
    im.save(buf, "PDF", resolution=150)
    scan = src / "scan.pdf"
    scan.write_bytes(buf.getvalue())
    (ocr,) = run("pdf-ocr", [scan], lang="fra")
    text = " ".join(p.extract_text() or "" for p in PdfReader(str(ocr)).pages).upper()
    check("pdf-ocr : texte reconnu et cherchable", "FACTURE" in text and "TOTAL" in text, text[:80])


for name, fn in (("PDF", pdf_tests), ("images", image_tests), ("fichiers", file_tests), ("texte", text_tests),
                 ("vidéo et audio", media_tests), ("OCR", ocr_tests)):
    guarded(name, fn)

for s in skipped:
    print(f"– ignoré : {s}")
for f in failures:
    print(f"✖ {f}")
print(f"résultats : {checked} vérifications, " + ("OK" if not failures else f"{len(failures)} ERREUR(S)"))
sys.exit(1 if failures else 0)
