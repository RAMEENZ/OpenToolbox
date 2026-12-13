"""Outils vidéo et audio supplémentaires (FFmpeg)."""
from __future__ import annotations

import re
import tempfile
from functools import lru_cache
from pathlib import Path

from ...core import BatchTool, Opt, ToolError, _popen_kwargs, out_path, parse_time, safe_name, unique_path
from .. import register
from .essentiels import (
    AAC_CONTAINERS, AUDIO_ENC, AUDIO_EXT, AUDIO_FORMATS, LOSSY, MEDIA_EXT, QUALITY, VIDEO_AUDIO_CODEC, VIDEO_EXT,
    duration, ffmpeg, probe, run_ff, streams, video_codec_args,
)
from ...i18n import tr

CAT = "Vidéo et audio"
IMG_EXT = ("png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff", "heic", "heif", "gif")


def audio_target(path: Path, out: Path, tag: str) -> tuple[Path, list]:
    """Fichier de sortie + encodeur pour un traitement audio : même format si possible, sinon MP3."""
    ext = path.suffix[1:].lower()
    fmt = ext if ext in AUDIO_ENC else ("m4a" if ext in ("aac",) else "mp3")
    args = list(AUDIO_ENC[fmt]) + (["-b:a", "192k"] if fmt in LOSSY else [])
    return out_path(out, path, "." + fmt, tag), args


def audio_filter_job(job, path: Path, out: Path, af: str, tag: str) -> Path:
    """Applique un filtre audio à un fichier audio ou à la bande son d'une vidéo (image copiée telle quelle)."""
    info = probe(path)
    if not streams(info, "audio"):
        raise ToolError(tr("ce fichier n'a pas de piste audio."))
    if streams(info, "video") and path.suffix[1:].lower() in VIDEO_EXT:
        ext = path.suffix[1:].lower()
        if ext not in AAC_CONTAINERS and ext not in VIDEO_AUDIO_CODEC:
            ext = "mkv"
        dest = out_path(out, path, "." + ext, tag)
        acodec = VIDEO_AUDIO_CODEC.get(ext, ["-c:a", "aac", "-b:a", "192k"])
        run_ff(job, ["-i", path, "-map", "0:v?", "-map", "0:a:0", "-c:v", "copy", "-af", af, *acodec, dest], duration(info))
        return dest
    dest, enc = audio_target(path, out, tag)
    run_ff(job, ["-i", path, "-map", "0:a:0", "-af", af, *enc, dest], duration(info))
    return dest


# --------------------------------------------------------------------------- vidéo


@register
class VideoWatermark(BatchTool):
    id = "video-watermark"
    name = "Filigrane / logo sur une vidéo"
    category = CAT
    description = "Incruste votre logo ou un texte (© nom, @compte) dans un coin de la vidéo, en transparence."
    keywords = "logo filigrane watermark incruster signature chaîne"
    extensions = VIDEO_EXT
    options = [
        Opt("kind", "Filigrane", "choice", "text", [("text", "Texte"), ("logo", "Image / logo")]),
        Opt("text", "Texte", "str", "© ", visible_if=("kind", ("text",))),
        Opt("color", "Couleur", "str", "#ffffff", visible_if=("kind", ("text",))),
        Opt("logo", "Logo (PNG transparent conseillé)", "file", file_filter="Images (*.png *.webp *.jpg *.jpeg)",
            visible_if=("kind", ("logo",))),
        Opt("anchor", "Position", "choice", "br", [("br", "En bas à droite"), ("bl", "En bas à gauche"),
                                                   ("tr", "En haut à droite"), ("tl", "En haut à gauche"), ("c", "Au centre")]),
        Opt("scale", "Taille (en % de la largeur)", "int", 18, minimum=2, maximum=100, suffix=" %"),
        Opt("opacity", "Opacité", "int", 70, minimum=5, maximum=100, suffix=" %"),
        QUALITY,
    ]

    def validate(self, o):
        if o["kind"] == "text" and not o["text"].strip():
            return tr("Saisissez le texte.")
        if o["kind"] == "logo" and not (o["logo"] and Path(o["logo"]).is_file()):
            return tr("Choisissez l'image du logo.")
        return None

    def process(self, job, path, o, out):
        from ..images.essentiels import WatermarkImages

        info = probe(path)
        v = streams(info, "video")
        if not v:
            raise ToolError(tr("pas de piste vidéo."))
        W = int(v[0].get("width") or 1280)
        opts = dict(o, shadow=True)
        mark = WatermarkImages()._mark(opts, W)
        mark.putalpha(mark.split()[-1].point(lambda a: int(a * o["opacity"] / 100)))
        m = max(8, W // 40)
        pos = {"br": f"W-w-{m}:H-h-{m}", "bl": f"{m}:H-h-{m}", "tr": f"W-w-{m}:{m}", "tl": f"{m}:{m}",
               "c": "(W-w)/2:(H-h)/2"}[o["anchor"]]
        with tempfile.TemporaryDirectory(prefix="otb-wm-") as tmp:
            png = Path(tmp) / "mark.png"
            mark.save(png)
            dest = out_path(out, path, ".mp4", tr(" (filigrane)"))
            run_ff(job, ["-i", path, "-i", png, "-filter_complex",
                         f"[0:v][1:v]overlay={pos},scale=trunc(iw/2)*2:trunc(ih/2)*2[v]", "-map", "[v]", "-map", "0:a?",
                         *video_codec_args("mp4", o["quality"]), dest], duration(info))
        return dest


@register
class ReverseVideo(BatchTool):
    id = "video-reverse"
    name = "Inverser une vidéo (lecture à l'envers)"
    category = CAT
    description = "Lit la vidéo (et le son) à l'envers. Conseillé pour des clips courts : tout est chargé en mémoire."
    keywords = "envers rembobiner inverser reverse marche arrière"
    extensions = VIDEO_EXT
    options = [Opt("audio", "Inverser aussi le son", "bool", True), QUALITY]

    def process(self, job, path, o, out):
        info = probe(path)
        d = duration(info)
        if d > 300:
            raise ToolError(tr("vidéo trop longue (plus de 5 minutes) : coupez-la d'abord avec « Couper une vidéo »."))
        dest = out_path(out, path, ".mp4", tr(" (inversée)"))
        args = ["-i", path, "-vf", "reverse,scale=trunc(iw/2)*2:trunc(ih/2)*2", "-map", "0:v:0"]
        if streams(info, "audio"):
            args += ["-map", "0:a:0"] + (["-af", "areverse"] if o["audio"] else [])
        run_ff(job, [*args, *video_codec_args("mp4", o["quality"]), dest], d)
        return dest


@register
class LoopVideo(BatchTool):
    id = "video-loop"
    name = "Répéter une vidéo en boucle"
    category = CAT
    description = "Enchaîne la même vidéo plusieurs fois (boucle), ou jusqu'à atteindre une durée donnée."
    keywords = "boucle loop répéter répétition"
    extensions = MEDIA_EXT
    options = [
        Opt("mode", "Répéter", "choice", "times", [("times", "Un nombre de fois"), ("dur", "Jusqu'à une durée")]),
        Opt("times", "Nombre de lectures", "int", 3, minimum=2, maximum=500, visible_if=("mode", ("times",))),
        Opt("dur", "Durée totale", "str", "1:00", placeholder="mm:ss", visible_if=("mode", ("dur",))),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        d = duration(info)
        if d <= 0:
            raise ToolError(tr("durée inconnue."))
        if o["mode"] == "times":
            loops, total = o["times"] - 1, d * o["times"]
            limit = []
        else:
            total = parse_time(o["dur"]) or 0
            if total <= 0:
                raise ToolError(tr("durée invalide."))
            loops = int(total // d) + 1
            limit = ["-t", f"{total:.3f}"]
        dest = out_path(out, path, path.suffix, tr(" (boucle)"))
        run_ff(job, ["-stream_loop", loops, "-i", path, *limit, "-map", "0", "-c", "copy", dest], total)
        return dest


@register
class StabilizeVideo(BatchTool):
    id = "video-stabilize"
    name = "Stabiliser une vidéo"
    category = CAT
    description = "Réduit les tremblements d'une vidéo filmée à la main (analyse en deux passes)."
    keywords = "stabiliser tremblement flou bougé stabilisation"
    extensions = VIDEO_EXT
    options = [
        Opt("strength", "Intensité", "choice", 15, [(8, "Légère"), (15, "Normale"), (30, "Forte")]),
        QUALITY,
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        d = duration(info)
        dest = out_path(out, path, ".mp4", tr(" (stabilisée)"))
        with tempfile.TemporaryDirectory(prefix="otb-stab-") as tmp:
            try:
                job.log(tr("{name} : analyse des mouvements…", name=path.name))
                run_ff(job, ["-i", path, "-vf", "vidstabdetect=shakiness=6:result=t.trf", "-f", "null", "-"], d, cwd=tmp)
                vf = f"vidstabtransform=input=t.trf:smoothing={o['strength']}:zoom=1,unsharp=5:5:0.6:3:3:0.3"
            except ToolError:
                job.log(tr("vid.stab indisponible : stabilisation simple (deshake)."))
                vf = "deshake"
            run_ff(job, ["-i", path.resolve(), "-vf", vf + ",scale=trunc(iw/2)*2:trunc(ih/2)*2", "-map", "0:v:0",
                         "-map", "0:a?", *video_codec_args("mp4", o["quality"]), dest.resolve()], d, cwd=tmp)
        return dest


@register
class DenoiseVideo(BatchTool):
    id = "video-denoise"
    name = "Réduire le grain d'une vidéo"
    category = CAT
    description = "Atténue le bruit numérique (grain) des vidéos tournées en faible lumière."
    keywords = "grain bruit débruiter nuit sombre denoise qualité"
    extensions = VIDEO_EXT
    options = [Opt("level", "Intensité", "choice", "4:3:6:4.5", [("2:1.5:3:2.25", "Légère"), ("4:3:6:4.5", "Normale"),
                                                                ("8:6:12:9", "Forte")]), QUALITY]

    def process(self, job, path, o, out):
        info = probe(path)
        dest = out_path(out, path, ".mp4", tr(" (débruitée)"))
        run_ff(job, ["-i", path, "-vf", f"hqdn3d={o['level']},scale=trunc(iw/2)*2:trunc(ih/2)*2", "-map", "0:v:0",
                     "-map", "0:a?", *video_codec_args("mp4", o["quality"]), dest], duration(info))
        return dest


@register
class FrameRate(BatchTool):
    id = "video-fps"
    name = "Changer la fréquence d'images"
    category = CAT
    description = "Passe une vidéo à 24, 30 ou 60 images/s, avec option de fluidification (interpolation de mouvement)."
    keywords = "fps images par seconde fluide 60fps interpolation cadence"
    extensions = VIDEO_EXT
    options = [
        Opt("fps", "Images par seconde", "choice", 30, [(15, "15"), (24, "24 (cinéma)"), (25, "25"), (30, "30"),
                                                        (50, "50"), (60, "60")]),
        Opt("smooth", "Fluidifier (interpolation, très lent)", "bool", False),
        QUALITY,
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        vf = f"minterpolate=fps={o['fps']}:mi_mode=mci" if o["smooth"] else f"fps={o['fps']}"
        dest = out_path(out, path, ".mp4", f" ({o['fps']} ips)")
        run_ff(job, ["-i", path, "-vf", vf + ",scale=trunc(iw/2)*2:trunc(ih/2)*2", "-map", "0:v:0", "-map", "0:a?",
                     *video_codec_args("mp4", o["quality"]), dest], duration(info))
        return dest


@register
class FadeVideo(BatchTool):
    id = "video-fade"
    name = "Fondu d'ouverture / de fermeture"
    category = CAT
    description = "Ajoute un fondu au noir (et un fondu du son) au début et/ou à la fin d'une vidéo."
    keywords = "fondu noir transition début fin fade"
    extensions = VIDEO_EXT
    options = [
        Opt("fin", "Fondu d'ouverture", "float", 1.0, minimum=0, maximum=30, step=0.5, suffix=" s"),
        Opt("fout", "Fondu de fermeture", "float", 1.5, minimum=0, maximum=30, step=0.5, suffix=" s"),
        Opt("color", "Couleur", "choice", "black", [("black", "Noir"), ("white", "Blanc")]),
        QUALITY,
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        d = duration(info)
        if o["fin"] + o["fout"] <= 0:
            raise ToolError(tr("choisissez au moins une durée de fondu."))
        if o["fin"] + o["fout"] > d:
            raise ToolError(tr("les fondus sont plus longs que la vidéo."))
        vf, af = [], []
        if o["fin"]:
            vf.append(f"fade=t=in:st=0:d={o['fin']}:color={o['color']}")
            af.append(f"afade=t=in:st=0:d={o['fin']}")
        if o["fout"]:
            st = max(0.0, d - o["fout"])
            vf.append(f"fade=t=out:st={st:.3f}:d={o['fout']}:color={o['color']}")
            af.append(f"afade=t=out:st={st:.3f}:d={o['fout']}")
        args = ["-i", path, "-vf", ",".join(vf + ["scale=trunc(iw/2)*2:trunc(ih/2)*2"]), "-map", "0:v:0"]
        if streams(info, "audio"):
            args += ["-af", ",".join(af), "-map", "0:a:0"]
        dest = out_path(out, path, ".mp4", tr(" (fondu)"))
        run_ff(job, [*args, *video_codec_args("mp4", o["quality"]), dest], d)
        return dest


@register
class BackgroundMusic(BatchTool):
    id = "video-music"
    name = "Ajouter une musique de fond"
    category = CAT
    description = "Mélange une musique à la vidéo en gardant le son d'origine (voix), avec un volume réglable."
    keywords = "musique fond mixer ambiance son bande sonore vlog"
    extensions = VIDEO_EXT
    options = [
        Opt("music", "Musique", "file", file_filter="Audio (*.mp3 *.m4a *.wav *.ogg *.opus *.flac *.aac)"),
        Opt("vol", "Volume de la musique", "int", 25, minimum=1, maximum=200, suffix=" %"),
        Opt("orig", "Volume du son d'origine", "int", 100, minimum=0, maximum=200, suffix=" %"),
        Opt("loop", "Répéter la musique si elle est plus courte", "bool", True),
        Opt("fade", "Fondu de fin de la musique", "float", 2.0, minimum=0, maximum=20, step=0.5, suffix=" s"),
    ]

    def validate(self, o):
        return None if o["music"] and Path(o["music"]).is_file() else tr("Choisissez le fichier de musique.")

    def process(self, job, path, o, out):
        info = probe(path)
        d = duration(info)
        music = ["-stream_loop", "-1"] if o["loop"] else []
        mfade = f",afade=t=out:st={max(0, d - o['fade']):.3f}:d={o['fade']}" if o["fade"] else ""
        mus = f"[1:a]volume={o['vol'] / 100},atrim=0:{d:.3f}{mfade}[m]"
        if streams(info, "audio") and o["orig"] > 0:
            fc = f"{mus};[0:a:0]volume={o['orig'] / 100}[o];[o][m]amix=inputs=2:duration=first:normalize=0[a]"
        else:
            fc = mus.replace("[m]", "[a]")
        ext = path.suffix[1:].lower()
        if ext not in AAC_CONTAINERS and ext not in VIDEO_AUDIO_CODEC:
            ext = "mp4"
        acodec = VIDEO_AUDIO_CODEC.get(ext, ["-c:a", "aac", "-b:a", "192k"])
        dest = out_path(out, path, "." + ext, tr(" (musique)"))
        run_ff(job, ["-i", path, *music, "-i", o["music"], "-filter_complex", fc, "-map", "0:v:0", "-map", "[a]",
                     "-c:v", "copy", *acodec, "-t", f"{d:.3f}", dest], d)
        return dest


@register
class Slideshow(BatchTool):
    id = "video-slideshow"
    name = "Diaporama vidéo (photos → vidéo)"
    category = CAT
    description = "Transforme une série de photos en vidéo MP4, avec durée par photo, fondus et musique facultative."
    keywords = "diaporama slideshow photos vidéo montage souvenirs"
    extensions = IMG_EXT
    combine = True
    options = [
        Opt("secs", "Durée par photo", "float", 3.0, minimum=0.2, maximum=60, step=0.5, suffix=" s"),
        Opt("fade", "Fondu enchaîné", "float", 0.5, minimum=0, maximum=5, step=0.25, suffix=" s"),
        Opt("size", "Format", "choice", "1920x1080", [("1920x1080", "1080p paysage"), ("1280x720", "720p paysage"),
                                                      ("1080x1920", "1080p vertical (stories)"), ("1080x1080", "Carré")]),
        Opt("fit", "Photos", "choice", "pad", [("pad", "Entières (bandes noires)"), ("crop", "Remplir (recadrées)")]),
        Opt("music", "Musique (facultatif)", "file", file_filter="Audio (*.mp3 *.m4a *.wav *.ogg *.opus *.flac)"),
        Opt("name", "Nom du fichier", "str", "Diaporama"),
    ]

    def process_all(self, job, paths, o, out):
        from ..images.essentiels import flatten, open_image

        W, H = map(int, o["size"].split("x"))
        secs, fade = o["secs"], min(o["fade"], o["secs"] / 2)
        n = len(paths)
        with tempfile.TemporaryDirectory(prefix="otb-slides-") as tmp:
            from PIL import Image, ImageOps

            for i, p in enumerate(paths):
                job.check()
                im = flatten(open_image(p)).convert("RGB")
                if o["fit"] == "crop":
                    im = ImageOps.fit(im, (W, H), Image.Resampling.LANCZOS)
                else:
                    im.thumbnail((W, H), Image.Resampling.LANCZOS)
                    bg = Image.new("RGB", (W, H), "black")
                    bg.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
                    im = bg
                im.save(Path(tmp) / f"{i:05d}.jpg", quality=92)
                job.fraction(i / n * 0.2)
            total = n * secs
            args = []
            for i in range(n):
                args += ["-loop", "1", "-t", f"{secs:.3f}", "-framerate", "30", "-i", f"{i:05d}.jpg"]
            if fade > 0 and n > 1:
                chains, last = [], "[0:v]"
                for i in range(1, n):
                    off = i * (secs - fade)
                    lab = f"[x{i}]"
                    chains.append(f"{last}[{i}:v]xfade=transition=fade:duration={fade}:offset={off:.3f}{lab}")
                    last = lab
                total = n * secs - (n - 1) * fade
                fc = ";".join(chains) + f";{last}format=yuv420p[v]"
            else:
                fc = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0,format=yuv420p[v]"
            music = []
            if o["music"]:
                if not Path(o["music"]).is_file():
                    raise ToolError(tr("fichier de musique introuvable."))
                music = ["-stream_loop", "-1", "-i", str(Path(o["music"]).resolve())]
                fc += f";[{n}:a]afade=t=out:st={max(0, total - 2):.3f}:d=2[a]"
            dest = unique_path(out / f"{safe_name(o['name'] or 'Diaporama')}.mp4")
            run_ff(job, [*args, *music, "-filter_complex", fc, "-map", "[v]", *(["-map", "[a]"] if music else []),
                         "-c:v", "libx264", "-crf", "21", "-preset", "medium", "-r", "30",
                         *(["-c:a", "aac", "-b:a", "192k"] if music else []), "-t", f"{total:.3f}",
                         "-movflags", "+faststart", dest.resolve()], total, cwd=tmp)
        job.log(tr("Diaporama de {n} photos, {total:.0f} s", n=n, total=total))
        return dest


# --------------------------------------------------------------------------- audio


@register
class AudioVolume(BatchTool):
    id = "audio-volume"
    name = "Volume : normaliser ou amplifier"
    category = CAT
    description = ("Harmonise le volume (norme de diffusion EBU R128 : podcasts, YouTube) ou augmente / baisse le "
                   "son d'un audio ou d'une vidéo.")
    keywords = "volume normaliser amplifier fort faible gain loudness son trop bas"
    extensions = MEDIA_EXT
    options = [
        Opt("mode", "Action", "choice", "norm", [("norm", "Normaliser (volume homogène)"), ("gain", "Changer le volume")]),
        Opt("target", "Niveau cible", "choice", -16, [(-14, "-14 LUFS (Spotify, YouTube)"), (-16, "-16 LUFS (podcast)"),
                                                      (-23, "-23 LUFS (télévision)")], visible_if=("mode", ("norm",))),
        Opt("db", "Gain", "float", 6.0, minimum=-40, maximum=40, step=1, suffix=" dB", visible_if=("mode", ("gain",)),
            help="+6 dB ≈ deux fois plus fort, -6 dB ≈ deux fois moins fort"),
    ]

    def process(self, job, path, o, out):
        af = (f"loudnorm=I={o['target']}:TP=-1.5:LRA=11" if o["mode"] == "norm"
              else f"volume={o['db']}dB,alimiter=limit=0.97")
        return audio_filter_job(job, path, out, af, " (volume)")


@register
class AudioFade(BatchTool):
    id = "audio-fade"
    name = "Fondu audio (entrée / sortie)"
    category = CAT
    description = "Fait monter progressivement le son au début et/ou le fait descendre à la fin."
    keywords = "fondu fade in out progressif musique"
    extensions = AUDIO_EXT
    options = [
        Opt("fin", "Fondu d'entrée", "float", 2.0, minimum=0, maximum=60, step=0.5, suffix=" s"),
        Opt("fout", "Fondu de sortie", "float", 3.0, minimum=0, maximum=60, step=0.5, suffix=" s"),
    ]

    def process(self, job, path, o, out):
        d = duration(probe(path))
        f = []
        if o["fin"]:
            f.append(f"afade=t=in:st=0:d={o['fin']}")
        if o["fout"]:
            f.append(f"afade=t=out:st={max(0, d - o['fout']):.3f}:d={o['fout']}")
        if not f:
            raise ToolError(tr("choisissez au moins une durée de fondu."))
        return audio_filter_job(job, path, out, ",".join(f), " (fondu)")


@register
class AudioPitch(BatchTool):
    id = "audio-pitch"
    name = "Changer la tonalité"
    category = CAT
    description = "Monte ou descend la hauteur du son (en demi-tons) sans changer la vitesse : transposer un morceau."
    keywords = "tonalité pitch demi-ton transposer voix aiguë grave karaoké"
    extensions = MEDIA_EXT
    options = [Opt("semi", "Demi-tons", "int", 2, minimum=-12, maximum=12, help="+12 = une octave plus haut")]

    def process(self, job, path, o, out):
        if not o["semi"]:
            raise ToolError(tr("choisissez un décalage différent de 0."))
        ratio = 2 ** (o["semi"] / 12)
        if has_filter("rubberband"):
            flt = f"rubberband=pitch={ratio:.6f}:formant=preserved"
        else:  # repli : rééchantillonnage (hauteur) puis correction du tempo
            audio = streams(probe(path), "audio")
            if not audio:
                raise ToolError(tr("ce fichier n'a pas de piste audio."))
            rate = int(audio[0].get("sample_rate") or 44100)
            tempo = 1 / ratio
            chain = []
            while tempo < 0.5 or tempo > 2:  # atempo accepte 0,5 à 2 par étage
                step = 0.5 if tempo < 0.5 else 2.0
                chain.append(f"atempo={step}")
                tempo /= step
            chain.append(f"atempo={tempo:.6f}")
            flt = f"asetrate={rate * ratio:.0f},aresample={rate}," + ",".join(chain)
        return audio_filter_job(job, path, out, flt, f" ({o['semi']:+d} demi-tons)")


@lru_cache(maxsize=64)
def has_filter(name: str) -> bool:
    import subprocess

    try:
        r = subprocess.run([ffmpeg(), "-hide_banner", "-filters"], capture_output=True, text=True, errors="replace", timeout=20,
                           **_popen_kwargs())
    except (OSError, subprocess.TimeoutExpired):
        return False
    return f" {name} " in r.stdout


@register
class AudioReverse(BatchTool):
    id = "audio-reverse"
    name = "Inverser un audio"
    category = CAT
    description = "Lit un fichier audio à l'envers."
    keywords = "envers reverse inverser son à rebours"
    extensions = AUDIO_EXT

    def process(self, job, path, o, out):
        if duration(probe(path)) > 1800:
            raise ToolError(tr("fichier trop long (plus de 30 minutes)."))
        return audio_filter_job(job, path, out, "areverse", tr(" (inversé)"))


@register
class Ringtone(BatchTool):
    id = "ringtone"
    name = "Créer une sonnerie"
    category = CAT
    description = "Extrait un passage d'une musique avec fondus, au format sonnerie Android (MP3/OGG) ou iPhone (M4R)."
    keywords = "sonnerie téléphone iphone m4r android alarme notification"
    extensions = MEDIA_EXT
    options = [
        Opt("start", "Début", "str", "0:30", placeholder="mm:ss"),
        Opt("len", "Durée", "int", 30, minimum=3, maximum=40, suffix=" s", help="iPhone : 40 s maximum"),
        Opt("fmt", "Téléphone", "choice", "mp3", [("mp3", "Android (MP3)"), ("ogg", "Android (OGG)"), ("m4r", "iPhone (M4R)")]),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        if not streams(info, "audio"):
            raise ToolError(tr("ce fichier n'a pas de piste audio."))
        st, ln = parse_time(o["start"]) or 0.0, o["len"]
        d = duration(info)
        if d > 0 and st >= d:  # fichier court (mémo vocal…) : le début par défaut (0:30) n'existe pas
            job.log(tr("{name} : le début ({start}) dépasse la durée du fichier : sonnerie prise depuis le début.", name=path.name, start=o['start']))
            st = 0.0
        if d > 0:  # durée inconnue (0) : on garde la durée demandée
            ln = min(ln, d - st)
        af = f"afade=t=in:st=0:d=1,afade=t=out:st={max(0, ln - 2):.3f}:d=2,loudnorm=I=-14:TP=-1"
        enc = {"mp3": ["-c:a", "libmp3lame", "-b:a", "192k"], "ogg": ["-c:a", "libvorbis", "-q:a", "6"],
               "m4r": ["-c:a", "aac", "-b:a", "192k", "-f", "ipod"]}[o["fmt"]]
        dest = out_path(out, path, "." + o["fmt"], tr(" (sonnerie)"))
        run_ff(job, ["-ss", f"{st:.3f}", "-i", path, "-t", f"{ln:.3f}", "-map", "0:a:0", "-vn", "-af", af, *enc, dest], ln)
        if d <= 0:  # durée inconnue (WebM de navigateur…) : le début demandé peut dépasser la fin du fichier
            try:
                got = duration(probe(dest))
            except ToolError:
                got = 0.0
            if got < 1:
                dest.unlink(missing_ok=True)
                raise ToolError(tr("sonnerie vide : le début ({start}) dépasse sans doute la durée du fichier.", start=o['start']))
        return dest


@register
class Waveform(BatchTool):
    id = "audio-waveform"
    name = "Image de forme d'onde / spectrogramme"
    category = CAT
    description = "Dessine la forme d'onde ou le spectrogramme d'un son dans une image PNG."
    keywords = "forme onde waveform spectrogramme spectre visualiser fréquences"
    extensions = MEDIA_EXT
    options = [
        Opt("kind", "Image", "choice", "wave", [("wave", "Forme d'onde"), ("spec", "Spectrogramme")]),
        Opt("size", "Taille", "choice", "1920x400", [("1920x400", "1920×400"), ("1280x240", "1280×240"),
                                                     ("3840x800", "3840×800"), ("1024x1024", "1024×1024")]),
        Opt("color", "Couleur de l'onde", "str", "#4f46e5", visible_if=("kind", ("wave",))),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        if not streams(info, "audio"):
            raise ToolError(tr("pas de piste audio."))
        if o["kind"] == "wave":
            col = o["color"].lstrip("#")
            if not re.fullmatch(r"[0-9a-fA-F]{6}", col):
                raise ToolError(tr("couleur invalide (format #rrggbb)."))
            fc = f"[0:a:0]aformat=channel_layouts=mono,showwavespic=s={o['size']}:colors=0x{col}:split_channels=0[v]"
        else:
            fc = f"[0:a:0]showspectrumpic=s={o['size']}:legend=1:color=intensity[v]"
        dest = out_path(out, path, ".png", " (onde)" if o["kind"] == "wave" else " (spectre)")
        run_ff(job, ["-i", path, "-filter_complex", fc, "-map", "[v]", "-frames:v", 1, dest], duration(info))
        return dest


@register
class AudioTags(BatchTool):
    id = "audio-tags"
    name = "Modifier les tags d'une musique"
    category = CAT
    description = "Titre, artiste, album, année, genre, n° de piste et pochette, sans réencoder le son."
    keywords = "tags id3 métadonnées artiste album pochette cover titre mp3"
    extensions = ("mp3", "m4a", "flac", "ogg", "opus")
    options = [
        Opt("title", "Titre", "str", "", placeholder="inchangé"),
        Opt("artist", "Artiste", "str", "", placeholder="inchangé"),
        Opt("album", "Album", "str", "", placeholder="inchangé"),
        Opt("album_artist", "Artiste de l'album", "str", "", placeholder="inchangé"),
        Opt("date", "Année", "str", "", placeholder="inchangé"),
        Opt("genre", "Genre", "str", "", placeholder="inchangé"),
        Opt("track", "N° de piste", "choice", "keep", [("keep", "Inchangé"), ("auto", "Numéroter dans l'ordre de la liste")]),
        Opt("cover", "Pochette (facultatif)", "file", file_filter="Images (*.jpg *.jpeg *.png)"),
        Opt("clear", "Effacer d'abord tous les tags existants", "bool", False),
    ]
    combine = True

    def process_all(self, job, paths, o, out):
        res = []
        for i, path in enumerate(paths):
            job.check()
            job.segment(i, len(paths))
            ext = path.suffix[1:].lower()
            dest = out_path(out, path, path.suffix)
            meta = []
            for k in ("title", "artist", "album", "album_artist", "date", "genre"):
                if o[k].strip():
                    meta += ["-metadata", f"{k}={o[k].strip()}"]
            if o["track"] == "auto":
                meta += ["-metadata", f"track={i + 1}/{len(paths)}"]
            args = ["-i", path]
            cover = o["cover"] and Path(o["cover"]).is_file() and ext in ("mp3", "m4a", "flac")
            if cover:
                args += ["-i", o["cover"], "-map", "0:a", "-map", "1:0", "-c:v", "copy" if ext != "m4a" else "mjpeg",
                         "-disposition:v:0", "attached_pic"]
                if ext == "mp3":
                    args += ["-id3v2_version", "3", "-metadata:s:v", "title=Album cover",
                             "-metadata:s:v", "comment=Cover (front)"]
            else:
                args += ["-map", "0"]
            if o["clear"]:
                args += ["-map_metadata", "-1"]
            try:
                run_ff(job, [*args, "-c:a", "copy", *meta, dest])
            except ToolError as e:
                job.log(f"✖ {path.name} : {e}")
                continue
            res.append(dest)
        if not res:
            raise ToolError(tr("aucun fichier n'a pu être modifié."))
        return res


@register
class SplitSilence(BatchTool):
    id = "audio-split-silence"
    name = "Découper aux silences"
    category = CAT
    description = "Sépare un enregistrement en plusieurs pistes à chaque silence (vinyle numérisé, dictée, album entier)."
    keywords = "découper silence pistes séparer album vinyle cassette"
    extensions = AUDIO_EXT
    options = [
        Opt("noise", "Seuil de silence", "int", -40, minimum=-80, maximum=-10, suffix=" dB"),
        Opt("min", "Durée minimale d'un silence", "float", 1.5, minimum=0.2, maximum=30, step=0.5, suffix=" s"),
        Opt("minpart", "Ignorer les morceaux de moins de", "float", 2.0, minimum=0, maximum=600, step=1, suffix=" s"),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        d = duration(info)
        log: list[str] = []
        job.log(tr("{name} : recherche des silences…", name=path.name))
        cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(path), "-af",
               f"silencedetect=noise={o['noise']}dB:d={o['min']},ametadata=mode=print:file=-", "-f", "null", "-"]
        job.exec_cmd(cmd, log.append)
        starts = [float(m.group(1)) for line in log if (m := re.search(r"silence_start=([\d.]+)", line))]
        ends = [float(m.group(1)) for line in log if (m := re.search(r"silence_end=([\d.]+)", line))]
        cuts, pos = [], 0.0
        for s, e in zip(starts, ends + [d] * (len(starts) - len(ends))):
            if s - pos >= o["minpart"]:
                cuts.append((pos, s))
            pos = e
        if d - pos >= o["minpart"]:
            cuts.append((pos, d))
        if len(cuts) < 2:
            raise ToolError(tr("aucun silence trouvé : baissez la durée minimale ou montez le seuil."))
        folder = out / f"{safe_name(path.stem)} - pistes"
        folder.mkdir(exist_ok=True)
        res = []
        for k, (a, b) in enumerate(cuts, 1):
            job.check()
            dest = folder / f"{k:02d} - {safe_name(path.stem)}{path.suffix.lower()}"
            run_ff(job, ["-ss", f"{a:.3f}", "-i", path, "-t", f"{b - a:.3f}", "-map", "0:a:0", "-c", "copy", dest])
            job.fraction(k / len(cuts))
            res.append(dest)
        job.log(tr("{name} : {len_res} pistes", name=path.name, len_res=len(res)))
        return folder


__all__ = ["AUDIO_FORMATS"]
