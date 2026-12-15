"""Outils d'IA hors ligne : transcription (Whisper), détourage, agrandissement (Real-ESRGAN), traduction (Argos).

Les modèles sont téléchargés une fois (voir ai_models.py) ; les calculs se font ensuite sur l'ordinateur, sans envoi.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import textwrap
import threading
from pathlib import Path

from PIL import Image, ImageFilter
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from ..ai_models import LANGS, MODELS, model, require
from ..core import (
    FFMPEG_HINT, BatchTool, Opt, RunPanel, Tool, ToolError, _popen_kwargs, ffmpeg_safe, header, out_path,
    require_exe,
    unique_path,
)
from . import register
from .images.essentiels import open_image, save_image
from .media.essentiels import MEDIA_EXT
from ..i18n import tr

THREADS = max(1, min(8, (os.cpu_count() or 2) - 1))
_LOCK = threading.Lock()  # chargement des modèles (partagés entre les tâches)
_CACHE: dict = {}


def cached(key, factory, family: str | None = None):
    """Modèle chargé une fois. family : ne garder qu'un seul modèle de cette famille en mémoire (Whisper se charge
    une fois par langue et par tâche ; plusieurs exemplaires d'un modèle de 1 Go satureraient la mémoire)."""
    with _LOCK:
        if key not in _CACHE:
            if family:
                for k in [k for k in _CACHE if k[0] == family]:
                    del _CACHE[k]
            _CACHE[key] = factory()
        return _CACHE[key]


def forget(model_key: str) -> None:
    """Libère un modèle supprimé du disque."""
    with _LOCK:
        for k in [k for k in _CACHE if any(model_key in str(x) for x in k[1:])]:
            del _CACHE[k]


# --------------------------------------------------------------------------- transcription


def pcm_chunks(job, path: Path, rate: int = 16000, seconds: float = 5.0):
    """Décode l'audio (même d'une vidéo) en morceaux float32 mono, au fil de l'eau (pas tout en mémoire)."""
    import numpy as np

    exe = require_exe("ffmpeg", FFMPEG_HINT)
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(ffmpeg_safe([exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn",
                                             "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"]), stdout=subprocess.PIPE, stderr=err,
                                stdin=subprocess.DEVNULL, **_popen_kwargs())
        size = int(rate * seconds) * 4
        with job.track(proc):  # l'annulation arrête FFmpeg
            try:
                while True:
                    job.check()
                    data = proc.stdout.read(size)
                    if not data:
                        break
                    yield np.frombuffer(data[: len(data) // 4 * 4], dtype=np.float32)
            finally:
                if proc.poll() is None:
                    proc.kill()
                code = proc.wait()
        job.check()
        if code != 0:
            err.seek(0)
            raise ToolError(tr("lecture audio impossible : ") + err.read().decode("utf-8", "replace").strip()[-300:])


# hallucinations classiques de Whisper sur des passages sans parole
HALLUCINATIONS = re.compile(
    r"^\W*(sous-titr(es|age) (réalisés? )?(par|st).*|merci d'avoir regardé.*|thank you for watching.*|"
    r"subtitles by.*|amara\.org.*|\.+|…)\W*$", re.I)

WHISPER_LANGS = [("", "Détection automatique"), ("fr", "Français"), ("en", "Anglais"), ("es", "Espagnol"),
                 ("de", "Allemand"), ("it", "Italien"), ("pt", "Portugais"), ("nl", "Néerlandais"), ("ar", "Arabe"),
                 ("zh", "Chinois"), ("ja", "Japonais"), ("ru", "Russe"), ("pl", "Polonais"), ("tr", "Turc"),
                 ("uk", "Ukrainien")]


def transcribe(job, path: Path, model_key: str, lang: str, task: str, max_seg: float, total: float):
    """[(début s, fin s, texte)]"""
    import numpy as np
    import sherpa_onnx

    m = require(model_key)
    rec = cached(("whisper", model_key, lang, task), lambda: sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=m.file("encoder.onnx"), decoder=m.file("decoder.onnx"), tokens=m.file("tokens.txt"),
        language=lang, task=task, num_threads=THREADS), family="whisper")
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = m.file("silero_vad.onnx")
    cfg.silero_vad.min_silence_duration = 0.35
    cfg.silero_vad.min_speech_duration = 0.25
    cfg.silero_vad.max_speech_duration = max_seg
    cfg.sample_rate = 16000
    cfg.num_threads = 1
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=max(60, max_seg * 3))
    window = cfg.silero_vad.window_size
    segments = []

    def drain():
        while not vad.empty():
            job.check()
            seg = vad.front
            samples = np.asarray(seg.samples, dtype=np.float32)
            start = seg.start / 16000
            vad.pop()
            st = rec.create_stream()
            st.accept_waveform(16000, samples)
            rec.decode_stream(st)
            text = " ".join(st.result.text.split())
            if text and not HALLUCINATIONS.match(text):
                segments.append((start, start + len(samples) / 16000, text))
                job.log(f"[{_ts(start, ',')[:8]}] {text}")

    buf = np.zeros(0, dtype=np.float32)
    done = 0
    for chunk in pcm_chunks(job, path):
        buf = np.concatenate([buf, chunk])
        n = len(buf) // window * window
        for k in range(0, n, window):
            vad.accept_waveform(buf[k:k + window])
        buf = buf[n:]
        done += len(chunk)
        drain()
        if total:
            job.fraction(min(done / 16000 / total, 0.99))
    if len(buf):
        vad.accept_waveform(buf)
    vad.flush()
    drain()
    return segments


def _ts(sec: float, sep: str) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def cues(segments, width: int = 42):
    """Découpe en sous-titres lisibles : 2 lignes de 42 caractères au plus, durée répartie selon le texte."""
    res = []
    for start, end, text in segments:
        parts = textwrap.wrap(text, width * 2, break_long_words=False) or [text]
        total = sum(len(p) for p in parts) or 1
        t = start
        for p in parts:
            d = (end - start) * len(p) / total
            res.append((t, t + d, "\n".join(textwrap.wrap(p, width, break_long_words=False)[:2])))
            t += d
    return res


def write_transcript(segments, dest_base: Path, fmt: str) -> list[Path]:
    """dest_base : dossier / nom sans extension (les points du nom d'origine sont conservés)."""

    def target(ext: str) -> Path:
        return unique_path(Path(str(dest_base) + ext))

    out = []
    if fmt in ("srt", "all"):
        p = target(".srt")
        p.write_text("\n".join(f"{i}\n{_ts(a, ',')} --> {_ts(b, ',')}\n{t}\n" for i, (a, b, t) in
                               enumerate(cues(segments), 1)), encoding="utf-8")
        out.append(p)
    if fmt in ("vtt", "all"):
        p = target(".vtt")
        p.write_text("WEBVTT\n\n" + "\n".join(f"{_ts(a, '.')} --> {_ts(b, '.')}\n{t}\n" for a, b, t in cues(segments)),
                     encoding="utf-8")
        out.append(p)
    if fmt in ("txt", "all"):
        paras, cur, last_end = [], [], None
        for a, b, t in segments:
            if cur and last_end is not None and a - last_end > 2.0:  # longue pause : nouveau paragraphe
                paras.append(" ".join(cur))
                cur = []
            cur.append(t)
            last_end = b
        if cur:
            paras.append(" ".join(cur))
        p = target(".txt")
        p.write_text("\n\n".join(paras) + "\n", encoding="utf-8")
        out.append(p)
    return out


@register
class Transcribe(BatchTool):
    id = "transcribe"
    name = "Transcrire l'audio (IA)"
    category = "Vidéo et audio"
    description = ("Transforme la parole d'un fichier audio ou vidéo en texte ou en sous-titres (SRT, VTT) avec "
                   "Whisper, dans 99 langues, sans rien envoyer sur Internet.")
    keywords = "transcrire transcription parole texte sous-titres automatiques whisper dictée réunion interview ia srt"
    extensions = MEDIA_EXT
    options = [
        Opt("model", "Modèle", "choice", "base", [("base", "Rapide (inclus)"), ("tiny", "Très rapide (à télécharger, ≈ 100 Mo)"),
                                                  ("small", "Précis (à télécharger, ≈ 360 Mo)"),
                                                  ("turbo", "Très précis, lent (à télécharger, ≈ 1 Go)")]),
        Opt("lang", "Langue parlée", "choice", "", WHISPER_LANGS),
        Opt("fmt", "Résultat", "choice", "srt", [("srt", "Sous-titres SRT"), ("vtt", "Sous-titres WebVTT"),
                                                ("txt", "Texte"), ("all", "Les trois")]),
        Opt("task", "Traduire en anglais au lieu de transcrire", "bool", False),
    ]

    def needs_install(self, paths, o):
        return [f"whisper-{o['model']}"]

    def process(self, job, path, o, out):
        from .media.essentiels import duration, probe

        total = duration(probe(path))
        if total:
            job.log(tr("{name} : {total:.1f} min à transcrire…", name=path.name, total=total / 60))
        segs = transcribe(job, path, f"whisper-{o['model']}", o["lang"], "translate" if o["task"] else "transcribe",
                          8.0 if o["fmt"] in ("srt", "vtt") else 20.0, total)
        if not segs:
            raise ToolError(tr("aucune parole détectée."))
        return write_transcript(segs, out / path.stem, o["fmt"])


# --------------------------------------------------------------------------- détourage


def onnx_session(path: str):
    import onnxruntime as ort

    def make():
        so = ort.SessionOptions()
        so.intra_op_num_threads = THREADS
        so.log_severity_level = 3
        return ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])

    return cached(("onnx", path), make)


def subject_mask(im: Image.Image, model_key: str) -> Image.Image:
    import numpy as np

    m = require(model_key)
    sess = onnx_session(m.file("model.onnx"))
    isnet = model_key == "rembg-isnet"
    size = 1024 if isnet else 320
    mean, std = ((0.5, 0.5, 0.5), (1.0, 1.0, 1.0)) if isnet else ((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))
    x = np.asarray(im.convert("RGB").resize((size, size), Image.Resampling.LANCZOS), dtype=np.float32)
    x = x / max(float(x.max()), 1e-6)
    x = (x - np.array(mean, dtype=np.float32)) / np.array(std, dtype=np.float32)
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    pred = sess.run(None, {sess.get_inputs()[0].name: x})[0][:, 0, :, :][0]
    lo, hi = float(pred.min()), float(pred.max())
    pred = (pred - lo) / max(hi - lo, 1e-6)
    return Image.fromarray((pred * 255).clip(0, 255).astype("uint8"), "L").resize(im.size, Image.Resampling.LANCZOS)


def parse_color(s: str) -> tuple[int, int, int]:
    s = s.strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", s):
        s = "".join(c * 2 for c in s)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise ToolError(tr("couleur invalide : utilisez le format #RRGGBB (ex. #FFFFFF)."))
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


IMG_EXT = ("png", "jpg", "jpeg", "jfif", "webp", "bmp", "tif", "tiff", "heic", "heif", "avif")


@register
class RemoveBackground(BatchTool):
    id = "remove-bg"
    name = "Retirer l'arrière-plan (IA)"
    category = "Images"
    description = ("Détoure automatiquement le sujet d'une photo (personne, objet, animal) : fond transparent, "
                   "uni ou flouté façon « portrait ». Traitement local, sans envoi.")
    keywords = "détourer détourage supprimer fond arrière-plan transparent png produit portrait flou bokeh ia remove bg"
    extensions = IMG_EXT
    options = [
        Opt("model", "Modèle", "choice", "rembg-silueta", [("rembg-silueta", "Rapide (inclus)"),
                                                           ("rembg-isnet", "Précis (à télécharger, ≈ 170 Mo)")]),
        Opt("bg", "Nouveau fond", "choice", "transparent", [("transparent", "Transparent (PNG)"),
                                                            ("color", "Couleur unie"), ("blur", "Fond flouté")]),
        Opt("color", "Couleur", "str", "#FFFFFF", visible_if=("bg", ("color",))),
        Opt("crop", "Recadrer autour du sujet", "bool", False),
        Opt("soft", "Adoucir les contours", "bool", True),
    ]

    def needs_install(self, paths, o):
        return [o["model"]]

    def validate(self, o):
        if o["bg"] == "color":
            try:
                parse_color(o["color"])
            except ToolError as e:
                return str(e)
        return None

    def process(self, job, path, o, out):
        im = open_image(path)
        job.fraction(0.1)
        mask = subject_mask(im, o["model"])
        if o["soft"]:
            mask = mask.filter(ImageFilter.GaussianBlur(0.8))
        job.fraction(0.8)
        rgb = im.convert("RGB")
        if o["bg"] == "transparent":
            res = rgb.convert("RGBA")
            res.putalpha(mask)
            ext = ".png"
        else:
            back = (rgb.filter(ImageFilter.GaussianBlur(max(im.size) / 60)) if o["bg"] == "blur"
                    else Image.new("RGB", im.size, parse_color(o["color"])))
            res = Image.composite(rgb, back, mask)
            ext = ".png" if path.suffix.lower() == ".png" else ".jpg"
        if o["crop"]:
            box = mask.point(lambda v: 255 if v > 24 else 0).getbbox()
            if box:
                pad = int(max(im.size) * 0.02)
                res = res.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, im.width),
                                min(box[3] + pad, im.height)))
        return save_image(res, out_path(out, path, ext, tr(" (détouré)")), quality=93)


# --------------------------------------------------------------------------- agrandissement


def upscale_x4(job, im: Image.Image, model_key: str, tile: int = 192, pad: int = 12) -> Image.Image:
    import numpy as np

    m = require(model_key)
    sess = onnx_session(m.file("model.onnx"))
    name = sess.get_inputs()[0].name
    rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    H, W = rgb.shape[:2]
    out = np.zeros((H * 4, W * 4, 3), dtype=np.uint8)  # 8 bits par tuile : 4 fois moins de mémoire qu'en float32
    tiles = [(y, x) for y in range(0, H, tile) for x in range(0, W, tile)]
    for k, (y, x) in enumerate(tiles):
        job.check()
        job.fraction(k / len(tiles) * 0.95)
        y0, x0 = max(y - pad, 0), max(x - pad, 0)
        y1, x1 = min(y + tile + pad, H), min(x + tile + pad, W)
        patch = np.ascontiguousarray(rgb[y0:y1, x0:x1].transpose(2, 0, 1)[None])
        res = sess.run(None, {name: patch})[0][0].transpose(1, 2, 0)
        h, w = min(tile, H - y) * 4, min(tile, W - x) * 4
        iy, ix = (y - y0) * 4, (x - x0) * 4
        out[y * 4:y * 4 + h, x * 4:x * 4 + w] = (np.clip(res[iy:iy + h, ix:ix + w], 0, 1) * 255).round().astype("uint8")
    return Image.fromarray(out, "RGB")


@register
class Upscale(BatchTool):
    id = "upscale"
    name = "Agrandir une image (IA)"
    category = "Images"
    description = ("Agrandit une image ×2 ou ×4 en recréant les détails (Real-ESRGAN) : vieilles photos, images "
                   "trop petites, dessins. Plus net qu'un simple redimensionnement.")
    keywords = "agrandir upscale super résolution améliorer netteté qualité pixelisé esrgan ia zoom"
    extensions = IMG_EXT
    options = [
        Opt("model", "Type d'image", "choice", "esrgan-general", [
            ("esrgan-general", "Tout usage, rapide"), ("esrgan-photo", "Photo, haute qualité"),
            ("esrgan-anime", "Dessin, BD, manga")]),
        Opt("scale", "Agrandissement", "choice", 2, [(2, "× 2"), (4, "× 4")]),
    ]

    def needs_install(self, paths, o):
        return [o["model"]]

    def process(self, job, path, o, out):
        im = open_image(path)
        mp = im.width * im.height / 1e6
        if mp > 16:
            raise ToolError(tr("image trop grande ({width}×{height}) : l'agrandissement par IA est prévu pour des images de moins de 16 mégapixels.", width=im.width, height=im.height))
        if mp > 2:
            job.log(tr("{name} : grande image, cela peut prendre plusieurs minutes.", name=path.name))
        big = upscale_x4(job, im, o["model"])
        if o["scale"] == 2:
            big = big.resize((im.width * 2, im.height * 2), Image.Resampling.LANCZOS)
        if "A" in im.getbands():  # la transparence est agrandie classiquement
            big = big.convert("RGBA")
            big.putalpha(im.getchannel("A").resize(big.size, Image.Resampling.LANCZOS))
        ext = path.suffix.lower() if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
        dest = out_path(out, path, ext, f" (x{o['scale']})")
        job.log(tr("{name} : {width}×{height} → {width2}×{height2}", name=path.name, width=im.width, height=im.height, width2=big.width, height2=big.height))
        return save_image(big, dest, quality=95, keep_meta_from=im)


# --------------------------------------------------------------------------- traduction


def route(src: str, dst: str) -> list[str]:
    """Modèles à enchaîner (passage par l'anglais si pas de modèle direct)."""
    if src == dst:
        raise ToolError(tr("choisissez deux langues différentes."))
    direct = f"argos-{src}-{dst}"
    if direct in MODELS:
        return [direct]
    keys = [f"argos-{src}-en", f"argos-en-{dst}"]
    for k in keys:
        if k not in MODELS:
            raise ToolError(tr("traduction {get_src} → {get_dst} non disponible.", get_src=tr(LANGS.get(src, src)), get_dst=tr(LANGS.get(dst, dst))))
    return keys


def _engine(key: str):
    import ctranslate2
    import sentencepiece

    m = require(key)
    return cached(("argos", key), lambda: (
        ctranslate2.Translator(m.file("model"), device="cpu", inter_threads=1, intra_threads=THREADS),
        sentencepiece.SentencePieceProcessor(model_file=m.file("sentencepiece.model"))))


def translate_sentences(job, sents: list[str], src: str, dst: str) -> list[str]:
    for key in route(src, dst):
        tr, sp = _engine(key)
        res: list[str] = []
        for k in range(0, len(sents), 32):
            if job:
                job.check()
                job.fraction(k / max(len(sents), 1))
            batch = [sp.encode(s, out_type=str) for s in sents[k:k + 32]]
            out = tr.translate_batch(batch, beam_size=2, max_decoding_length=512)
            # « ▁ » marque une espace dans SentencePiece (le décodage du modèle ne le retire pas toujours)
            res += ["".join(o.hypotheses[0]).replace("\u2581", " ").strip() for o in out]
        sents = res
    return sents


SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+(?=[«\"“(\[¿¡A-ZÀ-ÖØ-Þ0-9])")
MD_PREFIX = re.compile(r"^(\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s?)*)")
SUB_SKIP = re.compile(r"^\s*(\d+|WEBVTT.*|NOTE.*|[\d:.,]+\s*-->\s*[\d:.,]+.*)\s*$")


def translate_text(job, text: str, src: str, dst: str, kind: str = "txt") -> str:
    """Traduit en gardant la structure : lignes, puces et titres Markdown, numéros et minutages des sous-titres."""
    lines = text.splitlines()
    plan = []  # (préfixe, [phrases]) ou None pour une ligne gardée telle quelle
    in_code = False
    for line in lines:
        if kind == "md" and line.strip().startswith("```"):
            in_code = not in_code
            plan.append((line, None))
            continue
        if in_code or not re.search(r"[^\W\d_]", line) or (kind in ("srt", "vtt") and SUB_SKIP.match(line)):
            plan.append((line, None))
            continue
        prefix = MD_PREFIX.match(line).group(1) if kind == "md" else re.match(r"^\s*", line).group(0)
        body = line[len(prefix):]
        plan.append((prefix, [s for s in SENT_SPLIT.split(body.strip()) if s]))
    flat = [s for _, ss in plan if ss for s in ss]
    done = iter(translate_sentences(job, flat, src, dst)) if flat else iter(())
    out = []
    for prefix, ss in plan:
        out.append(prefix if ss is None else prefix + " ".join(next(done) for _ in ss))
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


LANG_CHOICES = list(LANGS.items())


@register
class TranslateFiles(BatchTool):
    id = "translate-files"
    name = "Traduire des fichiers (IA)"
    category = "Documents"
    description = ("Traduit des textes, des notes Markdown et des sous-titres (SRT, VTT) entre le français, l'anglais, "
                   "l'espagnol, l'allemand, l'italien, le portugais et le néerlandais, hors ligne.")
    keywords = "traduire traduction sous-titres srt anglais français espagnol allemand texte markdown hors ligne ia"
    extensions = ("txt", "md", "markdown", "srt", "vtt")
    options = [Opt("src", "Langue d'origine", "choice", "en", LANG_CHOICES),
               Opt("dst", "Traduire en", "choice", "fr", LANG_CHOICES)]

    def validate(self, o):
        try:
            route(o["src"], o["dst"])
        except ToolError as e:
            return str(e)
        return None

    def needs_install(self, paths, o):
        return route(o["src"], o["dst"])

    def process(self, job, path, o, out):
        from .fichiers.dossiers import read_text_any

        text, _ = read_text_any(path)
        ext = path.suffix.lower().lstrip(".")
        kind = {"markdown": "md"}.get(ext, ext)
        res = translate_text(job, text, o["src"], o["dst"], kind)
        dest = out_path(out, path, path.suffix, f" ({o['dst']})")
        dest.write_text(res, encoding="utf-8")
        return dest


@register
class TranslateText(Tool):
    id = "translate"
    name = "Traduire un texte (IA)"
    category = "Texte et développement"
    description = "Traduit un texte entre 7 langues européennes, entièrement hors ligne : rien n'est envoyé sur Internet."
    keywords = "traduire traduction traducteur anglais français espagnol allemand italien hors ligne deepl ia"

    def create_widget(self):
        return TranslatePage(self)


class TranslatePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row = QHBoxLayout()
        self.src, self.dst = QComboBox(), QComboBox()
        for code, name in LANG_CHOICES:
            self.src.addItem(tr(name).capitalize(), code)
            self.dst.addItem(tr(name).capitalize(), code)
        self.src.setCurrentIndex(self.src.findData("fr"))
        self.dst.setCurrentIndex(self.dst.findData("en"))
        swap = QPushButton("⇄")
        swap.setToolTip(tr("Inverser les langues"))
        swap.clicked.connect(self.swap)
        row.addWidget(self.src)
        row.addWidget(swap)
        row.addWidget(self.dst)
        row.addStretch()
        lay.addLayout(row)
        split = QSplitter()
        self.inp = QPlainTextEdit()
        self.inp.setPlaceholderText(tr("Saisissez ou collez le texte à traduire…"))
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        split.addWidget(self.inp)
        split.addWidget(self.out)
        lay.addWidget(split, 1)
        btns = QHBoxLayout()
        cp = QPushButton(tr("📋 Copier la traduction"))
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.out.toPlainText()))
        btns.addStretch()
        btns.addWidget(cp)
        lay.addLayout(btns)
        self.panel = RunPanel(tr("Traduire"), show_log=False)
        self.panel.open_btn.hide()
        self.panel.log_toggle.hide()
        self.panel.run_btn.clicked.connect(self.run)
        lay.addWidget(self.panel)
        note = QLabel(tr("Première utilisation d'une langue : le modèle (≈ 100 Mo) est téléchargé une fois. Pour d'autres "
                      "paires que celles avec l'anglais, la traduction passe par l'anglais."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)

    def swap(self):
        a, b = self.src.currentIndex(), self.dst.currentIndex()
        self.src.setCurrentIndex(b)
        self.dst.setCurrentIndex(a)
        if self.out.toPlainText().strip():
            self.inp.setPlainText(self.out.toPlainText())
            self.out.clear()

    def run(self):
        text = self.inp.toPlainText()
        src, dst = self.src.currentData(), self.dst.currentData()
        if not text.strip():
            return
        try:
            keys = route(src, dst)
        except ToolError as e:
            self.panel.set_status(f"✖ {e}", "err")
            return
        missing = [model(k) for k in keys if not model(k).installed()]
        if missing and QMessageBox.question(
                self, self.tool.name, tr("Modèles à télécharger une seule fois :\n") +
                "\n".join(f"• {m.name} ({m.size})" for m in missing) + tr("\n\nContinuer ?")) != \
                QMessageBox.StandardButton.Yes:
            return

        def work(job):
            for m in missing:
                job.log(tr("Téléchargement : {name}…", name=m.name))
                m.installer(job)
            job.segment(0, 1)
            return translate_text(job, text, src, dst)

        self.panel.start(work, None, on_done=lambda res: isinstance(res, str) and self.out.setPlainText(res))
