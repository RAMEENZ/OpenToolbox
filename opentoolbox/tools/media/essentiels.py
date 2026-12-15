"""Outils vidéo et audio (FFmpeg) + téléchargement de vidéos (yt-dlp)."""
from __future__ import annotations

import json
import subprocess
from contextlib import nullcontext
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from ...core import (
    FFMPEG_HINT, BatchTool, Cancelled, Job, Opt, OptionsForm, RunPanel, Tool, ToolError, _popen_kwargs, error, ffmpeg_safe,
    current_job, require_exe,
    fmt_time, header, make_output_dir, panel, out_path, parse_time, safe_name, unique_path,
)
from .. import register
from ...core.model import _discard, _publish, _stage
from ...i18n import tr

CAT = "Vidéo et audio"
VIDEO_EXT = ("mp4", "mov", "mkv", "avi", "webm", "m4v", "flv", "wmv", "mpg", "mpeg", "ts", "mts", "m2ts", "3gp", "ogv")
AUDIO_EXT = ("mp3", "wav", "m4a", "aac", "flac", "ogg", "oga", "opus", "wma", "aiff", "aif", "amr", "ac3", "mka", "weba")
MEDIA_EXT = VIDEO_EXT + AUDIO_EXT

AUDIO_FORMATS = [("mp3", "MP3"), ("m4a", "AAC (M4A)"), ("opus", "Opus"), ("ogg", "Ogg Vorbis"),
                 ("flac", "FLAC (sans perte)"), ("wav", "WAV (non compressé)")]
AUDIO_ENC = {"mp3": ["-c:a", "libmp3lame"], "m4a": ["-c:a", "aac"], "opus": ["-c:a", "libopus"],
             "ogg": ["-c:a", "libvorbis"], "flac": ["-c:a", "flac"], "wav": ["-c:a", "pcm_s16le"]}
LOSSY = ("mp3", "m4a", "opus", "ogg")


# --------------------------------------------------------------------------- helpers


def ffmpeg() -> str:
    return require_exe("ffmpeg", FFMPEG_HINT)


PROBE_TIMEOUT = 120  # secondes : fichier piégé, lecteur réseau ou fichier en cours d'écriture


def probe(path: Path) -> dict:
    exe = require_exe("ffprobe", FFMPEG_HINT)
    job = current_job()
    with subprocess.Popen(ffmpeg_safe([exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                                       str(path)]),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                          encoding="utf-8", errors="replace", **_popen_kwargs()) as proc, \
            (job.track(proc) if job else nullcontext()):
        try:
            out, err = proc.communicate(timeout=PROBE_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise ToolError(tr("ffprobe ne répond pas (plus de {n} min) : fichier illisible ou inaccessible.",
                               n=PROBE_TIMEOUT // 60)) from None
    if job:
        job.check()  # annulé pendant l'analyse : ffprobe a été arrêté
    if proc.returncode != 0:
        raise ToolError(tr("fichier multimédia illisible : {strip}", strip=err.strip()[-300:]))
    return json.loads(out or "{}")


def streams(info: dict, kind: str) -> list[dict]:
    return [s for s in info.get("streams", []) if s.get("codec_type") == kind
            and not (kind == "video" and s.get("disposition", {}).get("attached_pic"))]


def duration(info: dict) -> float:
    try:
        return float(info.get("format", {}).get("duration") or 0)
    except ValueError:
        return 0.0


def run_ff(job: Job, args: list, total: float = 0.0, cwd: str | None = None) -> None:
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-progress", "pipe:1", "-nostats",
           *map(str, args)]

    def on_line(line: str):
        if total > 0 and line.startswith("out_time_us="):
            try:
                job.fraction(int(line.split("=", 1)[1]) / 1e6 / total)
            except ValueError:
                pass

    job.exec_cmd(cmd, on_line, cwd=cwd)


def audio_args(fmt: str, kbps: int = 192) -> list[str]:
    args = list(AUDIO_ENC[fmt])
    if fmt in LOSSY:
        args += ["-b:a", f"{kbps}k"]
    return args


def video_codec_args(container: str, quality: str = "medium") -> list[str]:
    crf264 = {"high": 18, "medium": 23, "low": 28}[quality]
    if container == "webm":
        crf = {"high": 30, "medium": 35, "low": 42}[quality]
        return ["-c:v", "libvpx-vp9", "-crf", str(crf), "-b:v", "0", "-row-mt", "1", "-c:a", "libopus", "-b:a", "128k"]
    if container == "avi":
        return ["-c:v", "mpeg4", "-q:v", {"high": "2", "medium": "5", "low": "9"}[quality], "-c:a", "libmp3lame", "-b:a", "192k"]
    args = ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf264), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k"]
    if container in ("mp4", "mov"):
        args += ["-movflags", "+faststart"]
    return args


# Codec audio compatible avec chaque conteneur vidéo (quand on réencode l'audio d'une vidéo)
VIDEO_AUDIO_CODEC = {
    "webm": ["-c:a", "libopus", "-b:a", "160k"], "ogv": ["-c:a", "libvorbis", "-b:a", "192k"],
    "mpg": ["-c:a", "mp2", "-b:a", "224k"], "mpeg": ["-c:a", "mp2", "-b:a", "224k"],
    "avi": ["-c:a", "libmp3lame", "-b:a", "192k"], "wmv": ["-c:a", "wmav2", "-b:a", "192k"],
}
AAC_CONTAINERS = ("mp4", "mov", "m4v", "mkv", "ts", "mts", "m2ts", "3gp", "flv")


def atempo_chain(f: float) -> str:
    parts = []
    while f > 2.0:
        parts.append("atempo=2.0")
        f /= 2.0
    while f < 0.5:
        parts.append("atempo=0.5")
        f /= 0.5
    parts.append(f"atempo={f:.6f}")
    return ",".join(parts)


QUALITY = Opt("quality", "Qualité", "choice", "medium",
              [("high", "Haute (fichier plus lourd)"), ("medium", "Bonne"), ("low", "Réduite (fichier léger)")])


# --------------------------------------------------------------------------- vidéo


@register
class ConvertVideo(BatchTool):
    id = "video-convert"
    name = "Convertir des vidéos"
    category = CAT
    description = "Convertit vers MP4, MKV, WebM, MOV ou AVI."
    keywords = "format mp4 mkv webm mov avi"
    extensions = VIDEO_EXT
    options = [
        Opt("fmt", "Format", "choice", "mp4", [("mp4", "MP4 (H.264)"), ("mkv", "MKV (H.264)"), ("webm", "WebM (VP9)"),
                                              ("mov", "MOV (H.264)"), ("avi", "AVI (MPEG-4)")]),
        QUALITY,
        Opt("copy", "Copier les flux sans réencoder si possible (très rapide)", "bool", False),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        dest = out_path(out, path, "." + o["fmt"])
        if o["copy"]:
            try:
                run_ff(job, ["-i", path, "-map", "0:v?", "-map", "0:a?", "-c", "copy", dest], duration(info))
                return dest
            except ToolError:
                job.log(tr("{name} : copie impossible, réencodage…", name=path.name))
        run_ff(job, ["-i", path, "-map", "0:v:0?", "-map", "0:a?", *video_codec_args(o["fmt"], o["quality"]), dest],
               duration(info))
        return dest


@register
class CompressVideo(BatchTool):
    id = "video-compress"
    name = "Compresser des vidéos"
    category = CAT
    description = "Réduit le poids d'une vidéo, avec une baisse de résolution possible."
    keywords = "réduire taille poids alléger"
    extensions = VIDEO_EXT
    options = [
        Opt("level", "Compression", "choice", "medium",
            [("light", "Légère"), ("medium", "Équilibrée"), ("strong", "Forte")]),
        Opt("height", "Résolution maximale", "choice", 0,
            [(0, "Identique"), (2160, "4K (2160p)"), (1080, "1080p"), (720, "720p"), (480, "480p")]),
        Opt("codec", "Codec", "choice", "h264",
            [("h264", "H.264 (compatible partout)"), ("h265", "H.265/HEVC (plus efficace, plus lent)")]),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        crf = {"h264": {"light": 23, "medium": 27, "strong": 31}, "h265": {"light": 26, "medium": 29, "strong": 33}}
        enc = ["-c:v", "libx264" if o["codec"] == "h264" else "libx265", "-preset", "medium",
               "-crf", crf[o["codec"]][o["level"]], "-pix_fmt", "yuv420p"]
        if o["codec"] == "h265":
            enc += ["-tag:v", "hvc1", "-x265-params", "log-level=error"]
        vf = ["-vf", f"scale=-2:'min(ih,{o['height']})'"] if o["height"] else []
        dest = out_path(out, path, ".mp4")
        run_ff(job, ["-i", path, "-map", "0:v:0", "-map", "0:a?", *vf, *enc, "-c:a", "aac", "-b:a", "128k",
                     "-movflags", "+faststart", dest], duration(info))
        b, a = path.stat().st_size, dest.stat().st_size
        job.log(tr("{name} : {b:.1f} Mo → {a:.1f} Mo ({a2:+d} %)", name=path.name, b=b / 1e6, a=a / 1e6, a2=(a - b) * 100 // max(b, 1)))
        return dest


@register
class TrimMedia(BatchTool):
    id = "media-trim"
    name = "Couper une vidéo ou un audio"
    category = CAT
    description = "Garde uniquement le passage entre un début et une fin."
    keywords = "trim découper raccourcir extrait"
    extensions = MEDIA_EXT
    options = [
        Opt("start", "Début", "str", "0:00", placeholder="0:00 ou 00:01:30.5"),
        Opt("end", "Fin", "str", "", placeholder="vide = jusqu'à la fin"),
        Opt("exact", "Coupe précise (réencode, plus lent)", "bool", True,
            help="Sans cette option la coupe est instantanée mais se cale sur l'image clé la plus proche."),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        dur = duration(info)
        start = parse_time(o["start"]) or 0.0
        end = parse_time(o["end"]) or dur
        if end <= start:
            raise ToolError(tr("la fin doit être après le début."))
        length = end - start
        dest = out_path(out, path, tag=tr(" (coupé)"))
        if o["exact"]:
            is_video = bool(streams(info, "video"))
            ext = path.suffix.lower().lstrip(".")
            if is_video:
                if ext not in ("mp4", "mov", "mkv", "webm", "m4v"):
                    ext, dest = "mp4", out_path(out, path, ".mp4", tr(" (coupé)"))
                codec = video_codec_args(ext, "high")  # -movflags seulement pour MP4/MOV
            else:
                fmt = {"aac": "m4a", "aif": "wav", "aiff": "wav", "wma": "mp3", "amr": "mp3", "ac3": "m4a",
                       "mka": "ogg", "oga": "ogg", "weba": "opus"}.get(ext, ext)
                if fmt not in AUDIO_ENC:
                    fmt = "m4a"
                dest = out_path(out, path, "." + fmt, tr(" (coupé)"))
                codec = audio_args(fmt, 192)
            run_ff(job, ["-ss", start, "-i", path, "-t", f"{length:.3f}", "-map", "0:v:0?", "-map", "0:a?",
                         *codec, dest], length)
        else:
            run_ff(job, ["-ss", start, "-i", path, "-t", f"{length:.3f}", "-map", "0", "-c", "copy",
                         "-avoid_negative_ts", "make_zero", dest], length)
        job.log(f"{path.name} : {fmt_time(start)} → {fmt_time(end)}")
        return dest


@register
class ExtractAudio(BatchTool):
    id = "video-extract-audio"
    name = "Extraire l'audio d'une vidéo"
    category = CAT
    description = "Récupère la bande son d'une vidéo en MP3, AAC, FLAC, WAV…"
    keywords = "son musique mp3 bande son"
    extensions = VIDEO_EXT
    options = [
        Opt("fmt", "Format", "choice", "mp3", [("copy", "Original (sans réencodage)")] + AUDIO_FORMATS),
        Opt("kbps", "Débit", "choice", 192, [(128, "128 kb/s"), (192, "192 kb/s"), (256, "256 kb/s"), (320, "320 kb/s")],
            visible_if=("fmt", LOSSY)),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        a = streams(info, "audio")
        if not a:
            raise ToolError(tr("cette vidéo n'a pas de piste audio."))
        if o["fmt"] == "copy":
            c = a[0].get("codec_name", "")
            ext = {"aac": "m4a", "mp3": "mp3", "opus": "opus", "vorbis": "ogg", "flac": "flac", "ac3": "ac3",
                   "eac3": "eac3", "alac": "m4a"}.get(c, "wav" if c.startswith("pcm") else "mka")
            dest = out_path(out, path, "." + ext)
            run_ff(job, ["-i", path, "-vn", "-map", "0:a:0", "-c:a", "copy", dest], duration(info))
        else:
            dest = out_path(out, path, "." + o["fmt"])
            run_ff(job, ["-i", path, "-vn", "-map", "0:a:0", *audio_args(o["fmt"], o["kbps"]), dest], duration(info))
        return dest


@register
class MuteVideo(BatchTool):
    id = "video-mute"
    name = "Retirer le son d'une vidéo"
    category = CAT
    description = "Supprime la piste audio sans réencoder l'image (instantané)."
    keywords = "muet silence audio supprimer"
    extensions = VIDEO_EXT

    def process(self, job, path, o, out):
        dest = out_path(out, path, tag=tr(" (muet)"))
        run_ff(job, ["-i", path, "-map", "0:v", "-c:v", "copy", "-an", dest], duration(probe(path)))
        return dest


@register
class ReplaceAudio(BatchTool):
    id = "video-replace-audio"
    name = "Remplacer la bande son"
    category = CAT
    description = "Met un autre fichier audio sur une vidéo (musique, doublage…)."
    keywords = "musique doublage audio"
    extensions = VIDEO_EXT
    options = [
        Opt("audio", "Fichier audio", "file", file_filter="Audio (" + " ".join(f"*.{e}" for e in AUDIO_EXT) + ")"),
        Opt("mix", "Mixer avec le son d'origine au lieu de le remplacer", "bool", False),
        Opt("shortest", "S'arrêter à la fin du plus court", "bool", True),
    ]

    def validate(self, o):
        return None if o["audio"] and Path(o["audio"]).is_file() else tr("Choisissez un fichier audio.")

    def process(self, job, path, o, out):
        info = probe(path)
        dest = out_path(out, path, ".mp4" if path.suffix.lower() not in (".mkv", ".mov") else path.suffix,
                        tr(" (nouvel audio)"))
        args = ["-i", path, "-i", o["audio"]]
        if o["mix"] and streams(info, "audio"):
            args += ["-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first[a]", "-map", "0:v", "-map", "[a]"]
        else:
            args += ["-map", "0:v", "-map", "1:a"]
        args += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
        if o["shortest"]:
            args.append("-shortest")
        run_ff(job, [*args, dest], duration(info))
        return dest


@register
class VideoToGif(BatchTool):
    id = "video-gif"
    name = "Vidéo en GIF"
    category = CAT
    description = "Transforme une vidéo (ou un passage) en GIF animé de bonne qualité."
    keywords = "gif animation meme"
    extensions = VIDEO_EXT
    options = [
        Opt("width", "Largeur", "int", 480, minimum=64, maximum=1920, step=10, suffix=" px"),
        Opt("fps", "Images par seconde", "int", 12, minimum=1, maximum=50),
        Opt("start", "Début", "str", "", placeholder="0:00"),
        Opt("dur", "Durée", "str", "", placeholder="vide = jusqu'à la fin"),
        Opt("loop", "Lecture en boucle", "bool", True),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        start = parse_time(o["start"]) or 0
        length = parse_time(o["dur"]) or max(duration(info) - start, 0)
        vf = (f"fps={o['fps']},scale={o['width']}:-1:flags=lanczos,split[s0][s1];"
              f"[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5")
        dest = out_path(out, path, ".gif")
        args = ["-ss", start, "-t", f"{length:.3f}", "-i", path, "-filter_complex", vf, "-loop", 0 if o["loop"] else -1, dest]
        run_ff(job, args, length)
        return dest


@register
class ResizeVideo(BatchTool):
    id = "video-resize"
    name = "Redimensionner une vidéo"
    category = CAT
    description = "Change la résolution d'une vidéo (1080p, 720p…)."
    keywords = "résolution taille 720p 1080p"
    extensions = VIDEO_EXT
    options = [
        Opt("height", "Hauteur", "choice", 720, [(2160, "2160p (4K)"), (1440, "1440p"), (1080, "1080p"), (720, "720p"),
                                                 (480, "480p"), (360, "360p"), (0, "Personnalisée")]),
        Opt("w", "Largeur", "int", 1280, minimum=16, maximum=8192, suffix=" px", visible_if=("height", (0,))),
        Opt("h", "Hauteur", "int", 720, minimum=16, maximum=8192, suffix=" px", visible_if=("height", (0,))),
        Opt("fit", "Ajustement", "choice", "pad", [("pad", "Ajouter des bandes noires"), ("crop", "Recadrer"),
                                                   ("stretch", "Étirer")], visible_if=("height", (0,))),
        QUALITY,
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        if o["height"]:
            vf = f"scale=-2:{o['height']}"
        else:
            w, h = o["w"] // 2 * 2, o["h"] // 2 * 2
            vf = {"pad": f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
                  "crop": f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
                  "stretch": f"scale={w}:{h}"}[o["fit"]]
        vf += ",setsar=1"
        dest = out_path(out, path, ".mp4", f" ({o['height'] or o['h']}p)")
        run_ff(job, ["-i", path, "-map", "0:v:0", "-map", "0:a?", "-vf", vf, *video_codec_args("mp4", o["quality"]), dest],
               duration(info))
        return dest


@register
class RotateVideo(BatchTool):
    id = "video-rotate"
    name = "Pivoter / recadrer une vidéo"
    category = CAT
    description = "Tourne, retourne ou recadre une vidéo au format carré, vertical (9:16) ou 16:9."
    keywords = "rotation miroir recadrer crop vertical carré"
    extensions = VIDEO_EXT
    options = [
        Opt("op", "Opération", "choice", "r90",
            [("r90", "90° à droite"), ("l90", "90° à gauche"), ("180", "180°"), ("fh", "Miroir horizontal"),
             ("fv", "Miroir vertical"), ("sq", "Recadrer en carré (1:1)"), ("v916", "Recadrer en vertical (9:16)"),
             ("h169", "Recadrer en 16:9")]),
        QUALITY,
    ]
    FILTERS = {"r90": "transpose=1", "l90": "transpose=2", "180": "transpose=1,transpose=1", "fh": "hflip",
               "fv": "vflip", "sq": "crop='min(iw,ih)':'min(iw,ih)'",
               "v916": "crop='min(iw,ih*9/16)':'min(ih,iw*16/9)'", "h169": "crop='min(iw,ih*16/9)':'min(ih,iw*9/16)'"}

    def process(self, job, path, o, out):
        info = probe(path)
        vf = self.FILTERS[o["op"]] + ",scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1"
        dest = out_path(out, path, ".mp4")
        run_ff(job, ["-i", path, "-map", "0:v:0", "-map", "0:a?", "-vf", vf, *video_codec_args("mp4", o["quality"]),
                     "-metadata:s:v:0", "rotate=0", dest], duration(info))
        return dest


@register
class ChangeSpeed(BatchTool):
    id = "media-speed"
    name = "Changer la vitesse"
    category = CAT
    description = "Accélère ou ralentit une vidéo ou un audio, sans changer la hauteur de la voix."
    keywords = "accélérer ralentir ralenti timelapse"
    extensions = MEDIA_EXT
    options = [Opt("speed", "Vitesse", "float", 1.5, minimum=0.1, maximum=16, step=0.25, suffix=" ×")]

    def process(self, job, path, o, out):
        info = probe(path)
        f = o["speed"]
        has_v, has_a = bool(streams(info, "video")), bool(streams(info, "audio"))
        args = ["-i", path]
        if has_v:
            args += ["-filter:v", f"setpts=PTS/{f}", "-map", "0:v:0"]
        if has_a:
            args += ["-filter:a", atempo_chain(f), "-map", "0:a:0"]
        if has_v:
            args += video_codec_args("mp4", "high")
            dest = out_path(out, path, ".mp4", f" (x{f:g})")
        else:
            fmt = path.suffix.lower().lstrip(".")
            fmt = fmt if fmt in AUDIO_ENC else "m4a"
            args += audio_args(fmt, 192)
            dest = out_path(out, path, "." + fmt, f" (x{f:g})")
        run_ff(job, [*args, dest], duration(info) / f)
        return dest


@register
class MergeVideos(BatchTool):
    id = "video-merge"
    name = "Fusionner des vidéos"
    category = CAT
    description = "Met des vidéos bout à bout dans l'ordre de la liste. La résolution de la première est utilisée."
    keywords = "assembler concaténer joindre montage"
    extensions = VIDEO_EXT
    combine = True
    min_files = 2
    options = [Opt("name", "Nom du fichier", "str", "Vidéo fusionnée"), QUALITY]

    def process_all(self, job, paths, o, out):
        infos = [probe(p) for p in paths]
        v0 = streams(infos[0], "video")
        if not v0:
            raise ToolError(tr("{name} ne contient pas de vidéo.", name=paths[0].name))
        W, H = int(v0[0]["width"]) // 2 * 2, int(v0[0]["height"]) // 2 * 2
        args: list = []
        for p in paths:
            args += ["-i", p]
        chains, labels = [], []
        for i, inf in enumerate(infos):
            if not streams(inf, "video"):
                raise ToolError(tr("{name} ne contient pas de vidéo.", name=paths[i].name))
            chains.append(f"[{i}:v:0]scale={W}:{H}:force_original_aspect_ratio=decrease,"
                          f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{i}]")
            if streams(inf, "audio"):
                chains.append(f"[{i}:a:0]aformat=sample_rates=48000:channel_layouts=stereo[a{i}]")
            else:
                chains.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{duration(inf):.3f}[a{i}]")
            labels.append(f"[v{i}][a{i}]")
        fc = ";".join(chains) + ";" + "".join(labels) + f"concat=n={len(paths)}:v=1:a=1[v][a]"
        dest = unique_path(out / f"{safe_name(o['name'] or 'Vidéo fusionnée')}.mp4")
        run_ff(job, [*args, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                     *video_codec_args("mp4", o["quality"]), dest], sum(duration(i) for i in infos))
        return dest


@register
class ExtractFrames(BatchTool):
    id = "video-frames"
    name = "Extraire des images d'une vidéo"
    category = CAT
    description = "Enregistre des images fixes à intervalle régulier, ou une seule image à un instant donné."
    keywords = "capture photo vignette miniature thumbnail"
    extensions = VIDEO_EXT
    options = [
        Opt("mode", "Extraire", "choice", "every",
            [("every", "Une image toutes les N secondes"), ("at", "Une image à un instant précis"), ("all", "Toutes les images")]),
        Opt("n", "Intervalle", "float", 5, minimum=0.1, maximum=3600, suffix=" s", visible_if=("mode", ("every",))),
        Opt("at", "Instant", "str", "0:01", visible_if=("mode", ("at",))),
        Opt("fmt", "Format", "choice", "jpg", [("jpg", "JPEG"), ("png", "PNG")]),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        q = ["-q:v", "2"] if o["fmt"] == "jpg" else []
        if o["mode"] == "at":
            dest = out_path(out, path, "." + o["fmt"])
            run_ff(job, ["-ss", parse_time(o["at"]) or 0, "-i", path, "-frames:v", 1, *q, dest])
            return dest
        sub = unique_path(out / safe_name(path.stem))
        sub.mkdir()
        vf = ["-vf", f"fps=1/{o['n']}"] if o["mode"] == "every" else []
        run_ff(job, ["-i", path, *vf, *q, sub / f"{safe_name(path.stem)}_%05d.{o['fmt']}"], duration(info))
        files = sorted(sub.iterdir())
        job.log(tr("{name} : {len_files} image(s)", name=path.name, len_files=len(files)))
        return sub


@register
class Subtitles(BatchTool):
    id = "video-subtitles"
    name = "Ajouter des sous-titres"
    category = CAT
    description = "Incruste des sous-titres (SRT, ASS, VTT) dans l'image, ou les ajoute comme piste activable."
    keywords = "srt sous-titres incruster burn"
    extensions = VIDEO_EXT
    options = [
        Opt("sub", "Fichier de sous-titres", "file", file_filter="Sous-titres (*.srt *.ass *.ssa *.vtt)"),
        Opt("mode", "Mode", "choice", "burn", [("burn", "Incruster dans l'image (toujours visibles)"),
                                               ("soft", "Piste de sous-titres (activable, instantané)")]),
        Opt("size", "Taille du texte", "int", 24, minimum=8, maximum=96, visible_if=("mode", ("burn",))),
        QUALITY,
    ]

    def validate(self, o):
        return None if o["sub"] and Path(o["sub"]).is_file() else tr("Choisissez un fichier de sous-titres.")

    def process(self, job, path, o, out):
        info = probe(path)
        sub = Path(o["sub"])
        if o["mode"] == "soft":
            dest = out_path(out, path, ".mkv" if path.suffix.lower() == ".mkv" else ".mp4", tr(" (sous-titré)"))
            sc = "mov_text" if dest.suffix == ".mp4" else "srt" if sub.suffix.lower() != ".ass" else "ass"
            run_ff(job, ["-i", path, "-i", sub, "-map", "0:v", "-map", "0:a?", "-map", "1:0", "-c:v", "copy",
                         "-c:a", "copy", "-c:s", sc, dest], duration(info))
        else:
            import shutil
            import tempfile

            dest = out_path(out, path, ".mp4", tr(" (sous-titré)"))
            style = f":force_style='Fontsize={o['size']}'" if sub.suffix.lower() in (".srt", ".vtt") else ""
            # Les chemins (apostrophes, « C: »…) sont pénibles à échapper dans un filtre FFmpeg :
            # on copie les sous-titres sous un nom neutre et FFmpeg les lit depuis son dossier de travail.
            with tempfile.TemporaryDirectory(prefix="otb-subs-") as tmp:
                local = "subs" + sub.suffix.lower()
                shutil.copyfile(sub, Path(tmp) / local)
                vf = f"subtitles={local}{style}"
                run_ff(job, ["-i", path.resolve(), "-map", "0:v:0", "-map", "0:a?", "-vf", vf,
                             *video_codec_args("mp4", o["quality"]), dest.resolve()], duration(info), cwd=tmp)
        return dest


@register
class ContactSheet(BatchTool):
    id = "video-contact-sheet"
    name = "Planche contact d'une vidéo"
    category = CAT
    description = "Crée une image en mosaïque de vignettes réparties sur toute la vidéo, pour en voir le contenu d'un coup d'œil."
    keywords = "vignettes aperçu mosaïque storyboard miniatures planche"
    extensions = VIDEO_EXT
    options = [
        Opt("cols", "Colonnes", "int", 4, minimum=1, maximum=12),
        Opt("rows", "Lignes", "int", 4, minimum=1, maximum=20),
        Opt("width", "Largeur de l'image", "int", 1920, minimum=400, maximum=8000, step=100, suffix=" px"),
        Opt("bg", "Fond", "choice", "white", [("white", "Blanc"), ("black", "Noir"), ("0x202020", "Gris foncé")]),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        if not streams(info, "video"):
            raise ToolError(tr("pas de piste vidéo."))
        dur = duration(info)
        if dur <= 0:
            raise ToolError(tr("durée inconnue."))
        n = o["cols"] * o["rows"]
        pad = 6
        tile_w = (o["width"] - pad * (o["cols"] + 1)) // o["cols"] // 2 * 2
        # une image au milieu de chaque tranche de la vidéo (évite l'image noire du tout début)
        step = dur / n
        vf = (f"select='isnan(prev_selected_t)*gte(t\\,{step / 2:.3f})+gte(t-prev_selected_t\\,{step:.3f})',"
              f"scale={tile_w}:-2,tile={o['cols']}x{o['rows']}:padding={pad}:margin={pad}:color={o['bg']}")
        dest = out_path(out, path, ".jpg", tr(" (planche)"))
        run_ff(job, ["-i", path, "-vf", vf, "-fps_mode", "vfr", "-frames:v", 1, "-q:v", 3, dest], dur)
        job.log(tr("{name} : {n} vignettes, une toutes les {step:.1f} s", name=path.name, n=n, step=step))
        return dest


# --------------------------------------------------------------------------- audio


@register
class ConvertAudio(BatchTool):
    id = "audio-convert"
    name = "Convertir de l'audio"
    category = CAT
    description = "Convertit entre MP3, AAC/M4A, Opus, Ogg, FLAC et WAV."
    keywords = "mp3 wav flac m4a format"
    extensions = AUDIO_EXT + VIDEO_EXT
    options = [
        Opt("fmt", "Format", "choice", "mp3", AUDIO_FORMATS),
        Opt("kbps", "Débit", "choice", 192, [(96, "96 kb/s"), (128, "128 kb/s"), (192, "192 kb/s"), (256, "256 kb/s"),
                                             (320, "320 kb/s")], visible_if=("fmt", LOSSY)),
        Opt("mono", "Convertir en mono", "bool", False),
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        if not streams(info, "audio"):
            raise ToolError(tr("aucune piste audio."))
        dest = out_path(out, path, "." + o["fmt"])
        mono = ["-ac", "1"] if o["mono"] else []
        run_ff(job, ["-i", path, "-vn", "-map", "0:a:0", *mono, *audio_args(o["fmt"], o["kbps"]), dest], duration(info))
        return dest


@register
class CleanAudio(BatchTool):
    id = "audio-clean"
    name = "Nettoyer l'audio"
    category = CAT
    description = "Réduit le bruit de fond, harmonise le volume et coupe les silences (audio ou vidéo)."
    keywords = "bruit volume normaliser silence débruiter podcast"
    extensions = AUDIO_EXT + VIDEO_EXT
    options = [
        Opt("denoise", "Réduire le souffle et le bruit de fond", "bool", True),
        Opt("rumble", "Couper les grondements (passe-haut 80 Hz)", "bool", True),
        Opt("loud", "Harmoniser le volume (−16 LUFS)", "bool", True),
        Opt("silence", "Supprimer les silences", "bool", False),
    ]

    def validate(self, o):
        return None if any(o.values()) else tr("Cochez au moins une option.")

    def process(self, job, path, o, out):
        info = probe(path)
        if not streams(info, "audio"):
            raise ToolError(tr("aucune piste audio."))
        f = []
        if o["rumble"]:
            f.append("highpass=f=80")
        if o["denoise"]:
            f.append("afftdn=nr=12:nf=-30")
        if o["silence"]:
            f.append("silenceremove=start_periods=1:stop_periods=-1:stop_duration=0.6:stop_threshold=-45dB")
        if o["loud"]:
            f.append("loudnorm=I=-16:TP=-1.5:LRA=11")
        f.append("aresample=48000")
        is_video = bool(streams(info, "video"))
        if is_video:
            if o["silence"]:
                raise ToolError(tr("la suppression des silences n'est possible que sur un fichier audio."))
            ext = path.suffix.lower().lstrip(".")
            if ext in VIDEO_AUDIO_CODEC:
                acodec = VIDEO_AUDIO_CODEC[ext]
                dest = out_path(out, path, tag=tr(" (nettoyé)"))
            else:
                acodec = ["-c:a", "aac", "-b:a", "192k"]
                dest = out_path(out, path, None if ext in AAC_CONTAINERS else ".mkv", tr(" (nettoyé)"))
            args = ["-i", path, "-map", "0:v", "-map", "0:a:0", "-c:v", "copy", "-af", ",".join(f), *acodec]
        else:
            fmt = path.suffix.lower().lstrip(".")
            fmt = fmt if fmt in AUDIO_ENC else "m4a"
            dest = out_path(out, path, "." + fmt, tr(" (nettoyé)"))
            args = ["-i", path, "-map", "0:a:0", "-af", ",".join(f), *audio_args(fmt, 192)]
        run_ff(job, [*args, dest], duration(info))
        return dest


@register
class MergeAudio(BatchTool):
    id = "audio-merge"
    name = "Fusionner des fichiers audio"
    category = CAT
    description = "Enchaîne plusieurs fichiers audio dans l'ordre de la liste."
    keywords = "assembler joindre concaténer"
    extensions = AUDIO_EXT
    combine = True
    min_files = 2
    options = [Opt("name", "Nom du fichier", "str", "Audio fusionné"),
               Opt("fmt", "Format", "choice", "mp3", AUDIO_FORMATS)]

    def process_all(self, job, paths, o, out):
        infos = [probe(p) for p in paths]
        args: list = []
        for p in paths:
            args += ["-i", p]
        fc = ";".join(f"[{i}:a:0]aformat=sample_rates=48000:channel_layouts=stereo[a{i}]" for i in range(len(paths)))
        fc += ";" + "".join(f"[a{i}]" for i in range(len(paths))) + f"concat=n={len(paths)}:v=0:a=1[a]"
        dest = unique_path(out / f"{safe_name(o['name'] or 'Audio fusionné')}.{o['fmt']}")
        run_ff(job, [*args, "-filter_complex", fc, "-map", "[a]", *audio_args(o["fmt"], 192), dest],
               sum(duration(i) for i in infos))
        return dest


@register
class MediaInfo(BatchTool):
    id = "media-info"
    name = "Informations multimédia"
    category = CAT
    description = "Durée, codecs, résolution, débit, pistes audio et sous-titres d'un fichier."
    keywords = "codec résolution fps bitrate ffprobe"
    extensions = MEDIA_EXT
    writes_output = False
    run_label = "Analyser"

    def process(self, job, path, o, out):
        info = probe(path)
        fmt = info.get("format", {})
        lines = [f"■ {path.name}", f"  Conteneur : {fmt.get('format_long_name', '?')}",
                 tr("  Durée : {fmt_time}  •  Poids : {st_size:.1f} Mo", fmt_time=fmt_time(duration(info)), st_size=path.stat().st_size / 1e6)]
        if fmt.get("bit_rate"):
            lines.append(tr("  Débit global : {int:.0f} kb/s", int=int(fmt['bit_rate']) / 1000))
        for s in info.get("streams", []):
            t = s.get("codec_type")
            lang = s.get("tags", {}).get("language", "")
            if t == "video":
                fr = s.get("avg_frame_rate", "0/1")
                try:
                    n, d = fr.split("/")
                    fps = f"{int(n) / int(d):.2f} i/s" if int(d) else ""
                except ValueError:
                    fps = ""
                hdr = " HDR" if s.get("color_transfer") in ("smpte2084", "arib-std-b67") else ""
                lines.append(tr("  🎞 Vidéo : {get} {get2} — {get3}×{get4} {fps}{hdr}", get=s.get('codec_long_name', s.get('codec_name')), get2=s.get('profile', ''), get3=s.get('width'), get4=s.get('height'), fps=fps, hdr=hdr))
            elif t == "audio":
                lines.append(f"  🔊 Audio : {s.get('codec_long_name', s.get('codec_name'))} — "
                             f"{s.get('sample_rate', '?')} Hz, {s.get('channels', '?')} canaux {lang}")
            elif t == "subtitle":
                lines.append(f"  💬 Sous-titres : {s.get('codec_name')} {lang}")
        for k, v in fmt.get("tags", {}).items():
            lines.append(f"  {k} : {v}")
        job.log("\n".join(lines))
        return None


# --------------------------------------------------------------------------- téléchargement


@register
class DownloadVideo(Tool):
    id = "video-download"
    name = "Télécharger une vidéo"
    category = CAT
    description = ("Télécharge des vidéos ou leur audio depuis YouTube, Vimeo, X, Instagram, TikTok et des "
                   "centaines d'autres sites (yt-dlp). Respectez les droits d'auteur.")
    keywords = "youtube yt-dlp télécharger mp3 vimeo tiktok"

    def create_widget(self):
        return DownloadPage(self)


def ytdlp_options(o: dict, dest: Path, ff: str | None) -> dict:
    """Réglages de yt-dlp pour les options de la page (sans les crochets de progression)."""
    h = o["height"]
    opts: dict = {
        "outtmpl": str(dest / "%(title).150B [%(id)s].%(ext)s"),
        "noplaylist": not o["playlist"],
        "windowsfilenames": True,
        "noprogress": True,
    }
    if ff:
        opts["ffmpeg_location"] = str(Path(ff).parent)
    if o["mode"] == "video":
        if ff:
            opts["format"] = f"bv*[height<={h}][vcodec^=avc1]+ba[ext=m4a]/bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b"
            opts["merge_output_format"] = "mp4"
        else:
            opts["format"] = f"b[height<={h}]/b"
        if o["subs"]:
            opts.update(writesubtitles=True, subtitleslangs=["fr", "en"], subtitlesformat="srt/best")
    elif o["mode"] == "mp3":
        if not ff:
            raise ToolError(tr(FFMPEG_HINT))
        opts["format"] = "ba/b"
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
    else:
        opts["format"] = "ba[ext=m4a]/ba/b"
    return opts


def is_partial_download(p: Path) -> bool:
    """Fichier temporaire de yt-dlp (téléchargement interrompu ou fragment) : jamais publié."""
    return ".part" in p.name or p.suffix == ".ytdl" or ".temp." in p.name


class _YtLogger:
    def __init__(self, job: Job):
        self.job = job

    def debug(self, msg):
        if msg.startswith("[download] Destination") or msg.startswith("[Merger]") or msg.startswith("[ExtractAudio]"):
            self.job.log(msg)

    def info(self, msg):
        pass

    def warning(self, msg):
        self.job.log(f"⚠ {msg}")

    def error(self, msg):
        self.job.log(f"✖ {msg}")


class DownloadPage(QWidget):
    def __init__(self, tool: Tool):
        super().__init__()
        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        lay.addWidget(QLabel(tr("Liens (un par ligne) :")))
        self.urls = QPlainTextEdit()
        self.urls.setPlaceholderText("https://…")
        self.urls.setMaximumHeight(120)
        lay.addWidget(self.urls)
        row = QHBoxLayout()
        paste = QPushButton(tr("Coller"))
        paste.clicked.connect(self.paste)
        row.addWidget(paste)
        row.addStretch()
        lay.addLayout(row)
        self.form = OptionsForm([
            Opt("mode", tr("Télécharger"), "choice", "video",
                [("video", tr("Vidéo (MP4)")), ("mp3", tr("Audio seul (MP3)")), ("m4a", tr("Audio seul (M4A, sans réencodage)"))]),
            Opt("height", tr("Qualité maximale"), "choice", 1080,
                [(4320, tr("Meilleure disponible")), (2160, "2160p (4K)"), (1440, "1440p"), (1080, "1080p"), (720, "720p"),
                 (480, "480p"), (360, "360p")], visible_if=("mode", ("video",))),
            Opt("subs", tr("Télécharger aussi les sous-titres (fr, en)"), "bool", False, visible_if=("mode", ("video",))),
            Opt("playlist", tr("Télécharger toute la playlist si le lien en contient une"), "bool", False),
        ], memory_key=tool.id)
        box, _ = panel(tr("Réglages"), self.form)
        lay.addWidget(box)
        self.panel = RunPanel(tr("Télécharger"))
        lay.addWidget(self.panel, 1)
        self.panel.run_btn.clicked.connect(self.run)

    def paste(self):
        t = QGuiApplication.clipboard().text().strip()
        if t:
            cur = self.urls.toPlainText().strip()
            self.urls.setPlainText((cur + "\n" if cur else "") + t)

    def run(self):
        urls = [u.strip() for u in self.urls.toPlainText().split() if u.strip().startswith(("http://", "https://"))]
        if not urls:
            error(self, tr("Collez au moins un lien http(s)."))
            return
        o = self.form.values()
        out = make_output_dir(self.tool.name)
        self.panel.log(tr("Dossier de résultats : {out}", out=out))

        def work(job: Job):
            try:
                import yt_dlp
            except ImportError:
                raise ToolError(tr("Le module yt-dlp n'est pas installé (pip install yt-dlp)."))
            from ...components import ensure

            try:
                ff = ensure("ffmpeg", job)  # facultatif ici : meilleure qualité (fusion audio + vidéo)
            except ToolError as e:
                job.log(f"⚠ {e}")
                ff = None
            done: list[str] = []

            def hook(d):
                if job.cancelled:
                    raise yt_dlp.utils.DownloadCancelled(tr("annulé"))
                if d["status"] == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate")
                    if total:
                        job.fraction(d.get("downloaded_bytes", 0) / total)
                elif d["status"] == "finished":
                    done.append(d.get("filename", ""))

            final: list[str] = []

            def post_hook(d):  # chemin définitif après fusion audio/vidéo ou conversion MP3
                if d.get("status") == "finished":
                    fp = (d.get("info_dict") or {}).get("filepath")
                    if fp:
                        final.append(fp)

            if o["mode"] == "video" and not ff:
                job.log(tr("⚠ FFmpeg absent : qualité limitée aux fichiers déjà assemblés par le site."))
            # dossier de travail, comme les traitements par lots : rien d'incomplet n'arrive dans les résultats
            stage = _stage(out)
            assert stage is not None
            ydl_opts = {**ytdlp_options(o, stage, ff), "progress_hooks": [hook], "postprocessor_hooks": [post_hook],
                        "logger": _YtLogger(job)}
            failures = 0
            try:
                for i, url in enumerate(urls):
                    job.check()
                    job.segment(i, len(urls))
                    job.log(f"⇣ {url}")
                    try:
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])
                    except yt_dlp.utils.DownloadCancelled:
                        raise Cancelled()
                    except Exception as e:  # noqa: BLE001
                        if job.cancelled:
                            raise Cancelled()
                        failures += 1
                        job.log(f"✖ {url} : {str(e)[-400:]}")
            except BaseException:
                _discard(stage, job)
                raise
            if failures:
                job.log(tr("{failures} lien(s) en échec.", failures=failures))
            for p in stage.rglob("*"):  # restes d'un lien en échec
                if p.is_file() and is_partial_download(p):
                    p.unlink(missing_ok=True)
            res, seen = [], set()
            for f in final + done:  # fichiers finaux d'abord, puis ceux sans post-traitement
                p = Path(f)
                if f and p.exists() and p not in seen:
                    seen.add(p)
                    res.append(p)
            return _publish(stage, out, res)

        self.panel.start(work, out)
