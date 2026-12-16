"""Vidéo et audio (v1.6) : séparer voix et musique (IA), sous-titres automatiques (IA), chapitres par scènes,
préparer un podcast, compresser une vidéo pour une taille donnée."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from ...core import (
    FFMPEG_HINT, BatchTool, Opt, ToolError, _popen_kwargs, ffmpeg_safe, out_path,
    require_exe,
)
from .. import register
from .essentiels import MEDIA_EXT, VIDEO_EXT, audio_args, duration, ffmpeg, probe, run_ff, streams
from ...i18n import N_, tr

CAT = "Vidéo et audio"


# --------------------------------------------------------------------------- séparer voix et musique (IA)

# Paramètres officiels du modèle Kim Vocal 2 (table d'Ultimate Vocal Remover, indexée par empreinte du fichier)
MDX = {"n_fft": 7680, "hop": 1024, "dim_f": 3072, "dim_t": 256}
MDX_COMPENSATE = 1.009
RATE = 44100
MAX_SEPARATE = 30 * 60  # secondes : tout l'audio est décodé en mémoire (≈ 21 Mo par minute, plus le calcul)


def run_tracked(job, cmd: list[str], stdout=subprocess.PIPE) -> tuple[int, bytes, str]:
    """Lance FFmpeg comme Job.exec_cmd : « Annuler » l'arrête aussitôt. Renvoie (code, sortie, erreurs)."""
    with tempfile.TemporaryFile() as err:
        with subprocess.Popen(ffmpeg_safe(cmd), stdout=stdout, stderr=err, stdin=subprocess.DEVNULL,
                              **_popen_kwargs()) as proc, job.track(proc):
            out = proc.stdout.read() if proc.stdout else b""
            code = proc.wait()
        job.check()  # annulé : FFmpeg a été arrêté, on ne lit pas un résultat tronqué
        err.seek(0)
        msg = err.read().decode("utf-8", "replace")
    return code, out, msg


def decode_stereo(job, path: Path) -> np.ndarray:
    """Audio en float32 stéréo 44,1 kHz, forme (2, n)."""
    exe = require_exe("ffmpeg", FFMPEG_HINT)
    length = duration(probe(path))
    if length > MAX_SEPARATE:
        raise ToolError(tr("morceau trop long ({n} min) : {m} min au plus. Découpez-le d'abord "
                           "(outil « Couper une vidéo ou un audio »).",
                           n=round(length / 60), m=MAX_SEPARATE // 60))
    code, out, msg = run_tracked(job, [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn",
                                       "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"])
    if code != 0:
        raise ToolError(tr("audio illisible : {strip}", strip=msg.strip()[-300:]))
    a = np.frombuffer(out, dtype=np.float32)
    if a.size < RATE:
        raise ToolError(tr("audio trop court ou vide."))
    return a[: a.size // 2 * 2].reshape(-1, 2).T.copy()


def _stft(x: np.ndarray, n_fft: int, hop: int, win: np.ndarray) -> np.ndarray:
    """Comme torch.stft(center=True, pad_mode='reflect') : (canaux, n_fft//2+1, trames) complexe."""
    pad = n_fft // 2
    xp = np.pad(x, ((0, 0), (pad, pad)), mode="reflect")
    n = 1 + (xp.shape[1] - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    frames = xp[:, idx] * win
    return np.fft.rfft(frames, axis=-1).transpose(0, 2, 1)


def _istft(spec: np.ndarray, n_fft: int, hop: int, win: np.ndarray, length: int) -> np.ndarray:
    frames = np.fft.irfft(spec.transpose(0, 2, 1), n=n_fft, axis=-1) * win
    ch, n, _ = frames.shape
    total = n_fft + hop * (n - 1)
    out = np.zeros((ch, total))
    norm = np.zeros(total)
    for t in range(n):
        out[:, t * hop:t * hop + n_fft] += frames[:, t]
        norm[t * hop:t * hop + n_fft] += win ** 2
    out /= np.where(norm > 1e-10, norm, 1)
    pad = n_fft // 2
    return out[:, pad:pad + length]


def separate_vocals(job, mix: np.ndarray) -> np.ndarray:
    """Voix isolée par le modèle MDX-Net (la musique = mélange − voix)."""
    from ...ai_models import require
    from ..ai import onnx_session

    sess = onnx_session(require("mdx-vocals").file("model.onnx"))
    n_fft, hop, dim_f, dim_t = MDX["n_fft"], MDX["hop"], MDX["dim_f"], MDX["dim_t"]
    n_bins = n_fft // 2 + 1
    chunk = hop * (dim_t - 1)
    trim = n_fft // 2
    gen = chunk - 2 * trim
    win = np.hanning(n_fft + 1)[:-1]  # fenêtre de Hann « périodique », comme torch.hann_window
    n = mix.shape[1]
    pad = gen - n % gen
    mp = np.concatenate([np.zeros((2, trim)), mix, np.zeros((2, pad)), np.zeros((2, trim))], 1)
    parts = []
    starts = range(0, mp.shape[1] - 2 * trim - 1, gen)
    for k, i in enumerate(starts):
        job.check()
        job.fraction(0.05 + 0.85 * k / len(starts))
        spec = _stft(mp[:, i:i + chunk], n_fft, hop, win)  # (2, n_bins, dim_t)
        x = np.stack([spec[0].real, spec[0].imag, spec[1].real, spec[1].imag])[:, :dim_f][None].astype(np.float32)
        y = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
        full = np.zeros((4, n_bins, dim_t), dtype=np.float32)
        full[:, :dim_f] = y
        pred = np.stack([full[0] + 1j * full[1], full[2] + 1j * full[3]])
        wave = _istft(pred, n_fft, hop, win, chunk)
        parts.append(wave[:, trim:-trim])
    vocals = np.concatenate(parts, 1)[:, :n] * MDX_COMPENSATE
    return vocals.astype(np.float32)


def encode_audio(job, data: np.ndarray, dest: Path, fmt: str) -> Path:
    """(2, n) float32 → fichier, via FFmpeg (entrée brute sur l'entrée standard)."""
    exe = ffmpeg()
    enc = {"wav": ["-c:a", "pcm_s16le"], "flac": ["-c:a", "flac"], "mp3": audio_args("mp3", 256)}[fmt]
    with tempfile.TemporaryDirectory(prefix="otb-sep-") as tmp:
        raw = Path(tmp) / "a.f32"
        np.clip(data.T, -1, 1).astype(np.float32).tofile(raw)
        job.exec_cmd([exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(RATE),
                      "-ac", "2", "-i", raw, *enc, dest])
    return dest


@register
class SeparateVoice(BatchTool):
    id = "audio-separate"
    online = N_("télécharge son modèle d'IA (non redistribuable) au premier usage")
    name = "Séparer la voix et la musique (IA)"
    category = CAT
    description = ("Isole la voix d'une chanson ou d'un enregistrement (karaoké, remix, interview dans un lieu "
                   "bruyant) et/ou la musique seule, sur votre ordinateur.")
    keywords = "séparer voix musique karaoké instrumental chant vocal isoler stems acapella remix ia uvr"
    extensions = MEDIA_EXT
    options = [
        Opt("what", "Résultat", "choice", "both", [("both", "Voix et musique (2 fichiers)"), ("vocals", "Voix seule"),
                                                   ("music", "Musique seule (karaoké)")]),
        Opt("fmt", "Format", "choice", "mp3", [("mp3", "MP3"), ("wav", "WAV"), ("flac", "FLAC")]),
    ]

    def needs_install(self, paths, o):
        return ["mdx-vocals"]

    def process(self, job, path, o, out):
        mix = decode_stereo(job, path)
        mins = mix.shape[1] / RATE / 60
        job.log(tr("{name} : {mins:.1f} min à analyser…", name=path.name, mins=mins))
        voc = separate_vocals(job, mix)
        res = []
        if o["what"] in ("both", "vocals"):
            res.append(encode_audio(job, voc, out_path(out, path, "." + o["fmt"], tr(" (voix)")), o["fmt"]))
        if o["what"] in ("both", "music"):
            res.append(encode_audio(job, mix - voc, out_path(out, path, "." + o["fmt"], tr(" (musique)")), o["fmt"]))
        return res


# --------------------------------------------------------------------------- sous-titres automatiques (IA)


@register
class AutoSubtitles(BatchTool):
    id = "video-auto-subtitles"
    name = "Sous-titres automatiques (IA)"
    category = CAT
    description = ("Transcrit la parole d'une vidéo, la traduit si besoin, puis ajoute les sous-titres : incrustés "
                   "dans l'image ou en piste activable. Tout se fait hors ligne.")
    keywords = "sous-titres automatiques sous-titrer vidéo traduire whisper srt incruster accessibilité réseaux ia"
    extensions = VIDEO_EXT
    options = [
        Opt("model", "Modèle de reconnaissance", "choice", "base",
            [("base", "Rapide (inclus)"), ("small", "Précis (à télécharger, ≈ 360 Mo)"),
             ("turbo", "Très précis, lent (à télécharger, ≈ 1 Go)")]),
        Opt("lang", "Langue parlée", "choice", "fr", [("fr", "Français"), ("en", "Anglais"), ("es", "Espagnol"),
                                                       ("de", "Allemand"), ("it", "Italien"), ("pt", "Portugais"),
                                                       ("nl", "Néerlandais")]),
        Opt("to", "Sous-titres en", "choice", "", [("", "Même langue"), ("fr", "Français"), ("en", "Anglais"),
                                                     ("es", "Espagnol"), ("de", "Allemand"), ("it", "Italien"),
                                                     ("pt", "Portugais"), ("nl", "Néerlandais")]),
        Opt("mode", "Ajout à la vidéo", "choice", "burn", [("burn", "Incrustés dans l'image (réseaux sociaux)"),
                                                           ("soft", "Piste activable (rapide, sans perte)"),
                                                           ("none", "Fichier SRT seulement")]),
        Opt("size", "Taille du texte", "int", 22, minimum=10, maximum=60, visible_if=("mode", ("burn",))),
    ]

    def needs_install(self, paths, o):
        from ..ai import route

        keys = [f"whisper-{o['model']}"]
        if o["to"] and o["to"] != o["lang"]:
            keys += route(o["lang"], o["to"])
        return keys

    def process(self, job, path, o, out):
        from ..ai import _ts, cues, transcribe, translate_sentences
        from .essentiels import Subtitles

        total = duration(probe(path))
        job.log(tr("{name} : transcription de {total:.1f} min…", name=path.name, total=total / 60))
        job.segment(0, 3)
        segs = transcribe(job, path, f"whisper-{o['model']}", o["lang"], "transcribe", 6.0, total)
        if not segs:
            raise ToolError(tr("aucune parole détectée."))
        dst = o["to"] if o["to"] and o["to"] != o["lang"] else ""
        if dst:  # phrases entières traduites, puis découpées en sous-titres (le contexte est gardé)
            job.segment(1, 3)
            job.log(tr("Traduction…"))
            texts = translate_sentences(job, [t for _, _, t in segs], o["lang"], dst)
            segs = [(a, b, t) for (a, b, _), t in zip(segs, texts, strict=True)]
        items = cues(segs)
        srt = out_path(out, path, f".{dst or o['lang']}.srt")
        srt.write_text("\n".join(f"{i}\n{_ts(a, ',')} --> {_ts(b, ',')}\n{t}\n" for i, (a, b, t) in
                                 enumerate(items, 1)), encoding="utf-8")
        job.log(tr("{len_items} sous-titre(s).", len_items=len(items)))
        if o["mode"] == "none":
            return srt
        job.segment(2, 3)
        video = Subtitles().process(job, path, {"sub": str(srt), "mode": o["mode"], "size": o["size"],
                                                "quality": "high"}, out)
        return [video, srt]


# --------------------------------------------------------------------------- chapitres par scènes


def scene_times(job, path: Path, threshold: float, total: float) -> list[float]:
    """Instants (s) des changements de plan détectés par FFmpeg."""
    times: list[float] = []

    def on_line(line: str):
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            times.append(float(m.group(1)))
            if total:
                job.fraction(min(times[-1] / total, 0.99))

    job.exec_cmd([ffmpeg(), "-nostdin", "-hide_banner", "-loglevel", "error", "-i", path, "-an", "-sn",
                  "-vf", f"scale=320:-2,select='gt(scene,{threshold})',metadata=mode=print:file=-", "-f", "null", "-"],
                 on_line)
    return times


def chapter_starts(cuts: list[float], total: float, min_len: float, max_count: int) -> list[float]:
    starts = [0.0]
    for t in cuts:
        if t - starts[-1] >= min_len and total - t >= min_len / 2:
            starts.append(t)
    while len(starts) > max_count:  # on fusionne les chapitres les plus courts
        lens = [(starts[i + 1] if i + 1 < len(starts) else total) - starts[i] for i in range(len(starts))]
        i = min(range(1, len(starts)), key=lambda k: lens[k] + lens[k - 1])
        del starts[i]
    return starts


def yt_time(sec: float) -> str:
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


@register
class SceneChapters(BatchTool):
    id = "video-chapters"
    name = "Chapitres automatiques (changements de scène)"
    category = CAT
    description = ("Repère les changements de scène d'une vidéo et crée des chapitres : intégrés à la vidéo "
                   "(navigation dans le lecteur) et en liste prête pour YouTube.")
    keywords = "chapitres scènes plans découpage navigation youtube marqueurs timestamps vidéo sommaire"
    extensions = VIDEO_EXT
    options = [
        Opt("sens", "Sensibilité", "choice", 0.35, [(0.25, "Élevée (beaucoup de plans)"), (0.35, "Normale"),
                                                     (0.5, "Faible (changements francs seulement)")]),
        Opt("min", "Durée minimale d'un chapitre", "int", 30, minimum=5, maximum=1800, suffix=" s"),
        Opt("max", "Nombre maximal de chapitres", "int", 20, minimum=2, maximum=200),
        Opt("embed", "Intégrer les chapitres dans une copie de la vidéo", "bool", True),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        total = duration(info)
        if total <= 0:
            raise ToolError(tr("durée de la vidéo inconnue."))
        cuts = scene_times(job, path, o["sens"], total)
        starts = chapter_starts(cuts, total, o["min"], o["max"])
        job.log(tr("{name} : {len_cuts} changement(s) de plan → {len_starts} chapitre(s).", name=path.name, len_cuts=len(cuts), len_starts=len(starts)))
        txt = out_path(out, path, ".chapitres.txt")
        txt.write_text("\n".join(f"{yt_time(t)} Chapitre {i}" for i, t in enumerate(starts, 1)) + "\n",
                       encoding="utf-8")
        res = [txt]
        if o["embed"] and len(starts) > 1:
            meta = [";FFMETADATA1"]
            for i, t in enumerate(starts):
                end = starts[i + 1] if i + 1 < len(starts) else total
                meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(t * 1000)}", f"END={int(end * 1000)}",
                         f"title=Chapitre {i + 1}"]
            ext = path.suffix.lower() if path.suffix.lower() in (".mp4", ".mkv", ".mov", ".m4v") else ".mkv"
            dest = out_path(out, path, ext, tr(" (chapitres)"))
            with tempfile.TemporaryDirectory(prefix="otb-chap-") as tmp:
                mf = Path(tmp) / "chapitres.txt"
                mf.write_text("\n".join(meta) + "\n", encoding="utf-8")
                run_ff(job, ["-i", path, "-i", mf, "-map", "0", "-map_metadata", "0", "-map_chapters", "1",
                             "-c", "copy", dest], total)
            res.insert(0, dest)
        return res


# --------------------------------------------------------------------------- podcast


def loudness(job, path: Path, target: float, tp: float = -1.5, lra: float = 11) -> dict:
    """Première passe de loudnorm (mesure) : renvoie les valeurs à donner à la seconde passe."""
    exe = ffmpeg()
    job.check()
    code, _out, msg = run_tracked(job, [exe, "-nostdin", "-hide_banner", "-i", str(path), "-vn", "-af",
                                        f"loudnorm=I={target}:TP={tp}:LRA={lra}:print_format=json", "-f", "null", "-"],
                                  stdout=subprocess.DEVNULL)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", msg)
    if code != 0 or not m:
        raise ToolError(tr("mesure du volume impossible : ") + msg.strip()[-300:])
    return json.loads(m.group(0))


@register
class Podcast(BatchTool):
    id = "audio-podcast"
    name = "Préparer un épisode de podcast"
    category = CAT
    description = ("Met un enregistrement aux normes des plateformes de podcast : volume normalisé (−16 LUFS), "
                   "MP3 léger, titre, auteur, numéro d'épisode et pochette.")
    keywords = "podcast épisode normaliser lufs ebu r128 loudnorm mp3 tags pochette spotify apple deezer émission"
    extensions = MEDIA_EXT
    options = [
        Opt("title", "Titre de l'épisode", "str", "", placeholder="nom du fichier"),
        Opt("show", "Nom du podcast", "str", ""),
        Opt("author", "Auteur", "str", ""),
        Opt("episode", "Numéro d'épisode", "int", 0, minimum=0, maximum=100000, help="0 = non renseigné"),
        Opt("cover", "Pochette (image carrée, facultatif)", "file", "", file_filter="Images (*.jpg *.jpeg *.png)"),
        Opt("target", "Volume cible", "choice", -16.0, [(-16.0, "−16 LUFS (Spotify, Apple, Deezer)"),
                                                        (-19.0, "−19 LUFS (voix mono)"),
                                                        (-23.0, "−23 LUFS (radio, EBU R128)")]),
        Opt("mono", "Mono (recommandé pour la voix seule)", "bool", True),
        Opt("kbps", "Débit", "choice", 96, [(64, "64 kb/s (voix, très léger)"), (96, "96 kb/s (voix)"),
                                             (128, "128 kb/s (voix et musique)"), (192, "192 kb/s")]),
    ]

    def validate(self, o):
        if o["cover"] and not Path(o["cover"]).is_file():
            return tr("Pochette introuvable.")
        return None

    def process(self, job, path, o, out):
        total = duration(probe(path))
        job.segment(0, 2)
        m = loudness(job, path, o["target"])
        job.log(tr("{name} : volume mesuré {input_i} LUFS → {target:g} LUFS.", name=path.name, input_i=m['input_i'], target=o['target']))
        af = (f"highpass=f=60,loudnorm=I={o['target']}:TP=-1.5:LRA=11:measured_I={m['input_i']}:"
              f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
              f"offset={m['target_offset']}:linear=true")
        title = o["title"].strip() or path.stem
        dest = out_path(out, path, ".mp3", "" if path.suffix.lower() != ".mp3" else " (podcast)")
        args = ["-i", path]
        if o["cover"]:
            args += ["-i", o["cover"], "-map", "0:a:0", "-map", "1:v:0", "-c:v", "mjpeg", "-disposition:v",
                     "attached_pic", "-metadata:s:v", "title=Album cover", "-metadata:s:v", "comment=Cover (front)"]
        else:
            args += ["-map", "0:a:0"]
        args += ["-af", af, "-ar", "44100", "-ac", "1" if o["mono"] else "2", "-c:a", "libmp3lame",
                 "-b:a", f"{o['kbps']}k", "-id3v2_version", "3", "-metadata", f"title={title}",
                 "-metadata", "genre=Podcast"]
        for key, val in (("artist", o["author"]), ("album", o["show"]), ("album_artist", o["author"] or o["show"])):
            if val.strip():
                args += ["-metadata", f"{key}={val.strip()}"]
        if o["episode"]:
            args += ["-metadata", f"track={o['episode']}"]
        job.segment(1, 2)
        run_ff(job, [*args, dest], total)
        return dest


# --------------------------------------------------------------------------- compresser pour une taille


@register
class CompressToSize(BatchTool):
    id = "video-target-size"
    name = "Compresser une vidéo pour une taille donnée"
    category = CAT
    description = ("Réduit une vidéo pour qu'elle tienne sous une taille précise (8 Mo, 25 Mo pour un e-mail ou "
                   "Discord…) : débit calculé, encodage en deux passes, résolution adaptée.")
    keywords = "compresser taille mo discord whatsapp email pièce jointe limite réduire poids vidéo 25 mo 8 mo"
    extensions = VIDEO_EXT
    options = [
        Opt("size", "Taille maximale", "choice", 25, [(8, "8 Mo (Discord gratuit)"), (10, "10 Mo"),
                                                      (16, "16 Mo (WhatsApp)"), (25, "25 Mo (e-mail, Discord)"),
                                                      (50, "50 Mo"), (100, "100 Mo"), (0, "Autre…")]),
        Opt("custom", "Taille (Mo)", "float", 20, minimum=1, maximum=4000, visible_if=("size", (0,))),
        Opt("audio", "Garder le son", "bool", True),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        total = duration(info)
        if total <= 0:
            raise ToolError(tr("durée de la vidéo inconnue."))
        mb = o["custom"] if o["size"] == 0 else o["size"]
        if path.stat().st_size <= mb * 1_000_000:
            job.log(tr("{name} : déjà sous {mb:g} Mo, copie telle quelle.", name=path.name, mb=mb))
            dest = out_path(out, path)
            shutil.copy2(path, dest)
            return dest
        has_audio = o["audio"] and bool(streams(info, "audio"))
        budget = mb * 1_000_000 * 8 * 0.96 / total / 1000  # kb/s, 4 % de marge pour le conteneur
        akbps = 0 if not has_audio else (128 if budget > 2000 else 96 if budget > 600 else 64 if budget > 250 else 32)
        vkbps = int(budget - akbps)
        if vkbps < 60:
            raise ToolError(tr("{mb:g} Mo est trop petit pour {total:.0f} min de vidéo (il faudrait au moins {total2:.0f} Mo). Coupez la vidéo d'abord.", mb=mb, total=total / 60, total2=total * (60 + akbps) / 8 / 0.96 / 1000))
        v = streams(info, "video")
        h = int(v[0].get("height") or 1080) if v else 1080
        cap = 1080 if vkbps > 2500 else 720 if vkbps > 1200 else 480 if vkbps > 500 else 360
        vf = ["-vf", f"scale=-2:{cap}"] if h > cap else []
        dest = out_path(out, path, ".mp4", f" ({mb:g} Mo)")
        enc = ["-c:v", "libx264", "-preset", "medium", "-b:v", f"{vkbps}k", "-pix_fmt", "yuv420p"]
        job.log(tr("{name} : vidéo {vkbps} kb/s", name=path.name, vkbps=vkbps) + (tr(", son {akbps} kb/s", akbps=akbps) if akbps else tr(", sans son"))
                + (tr(", réduite à {cap}p", cap=cap) if vf else "") + ".")
        with tempfile.TemporaryDirectory(prefix="otb-2pass-") as tmp:
            log = str(Path(tmp) / "passe")
            job.segment(0, 2)
            run_ff(job, ["-i", path.resolve(), "-map", "0:v:0", *vf, *enc, "-pass", "1", "-passlogfile", log, "-an",
                         "-f", "null", "-"], total, cwd=tmp)
            job.segment(1, 2)
            aud = ["-map", "0:a:0", "-c:a", "aac", "-b:a", f"{akbps}k"] if akbps else ["-an"]
            run_ff(job, ["-i", path.resolve(), "-map", "0:v:0", *vf, *enc, "-pass", "2", "-passlogfile", log, *aud,
                         "-movflags", "+faststart", dest.resolve()], total, cwd=tmp)
        got = dest.stat().st_size / 1_000_000
        job.log(tr("→ {got:.1f} Mo", got=got) + ("" if got <= mb else tr(" (⚠ au-dessus de {mb:g} Mo : réessayez avec une taille un peu plus petite)", mb=mb)))
        return dest

