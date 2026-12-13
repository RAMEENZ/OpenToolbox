"""Vidéo et audio (v1.5) : enregistreur d'écran, dictaphone, timelapse."""
from __future__ import annotations

import datetime as dt
import math
import struct
from pathlib import Path

from PySide6.QtCore import QFile, Qt, QTimer, QUrl
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem,
    QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from ...core import (
    BatchTool, Opt, Tool, error, header, human_size, make_output_dir, open_file, out_path, output_root,
    panel, reveal, safe_name, unique_path,
)
from .. import register
from .essentiels import CAT, QUALITY, VIDEO_EXT, duration, probe, run_ff, video_codec_args
from ...i18n import tr


def _stamp() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H.%M.%S")


def _fmt_ms(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def _media_format(kind: str):
    """QMediaFormat pour « mp4 » (vidéo H.264 + AAC) ou un format audio (m4a, mp3, wav, ogg, flac)."""
    from PySide6.QtMultimedia import QMediaFormat

    F, V, A = QMediaFormat.FileFormat, QMediaFormat.VideoCodec, QMediaFormat.AudioCodec
    spec = {
        "mp4": (F.MPEG4, V.H264, A.AAC), "mkv": (F.Matroska, V.H264, A.AAC), "webm": (F.WebM, V.VP9, A.Opus),
        "m4a": (F.Mpeg4Audio, None, A.AAC), "mp3": (F.MP3, None, A.MP3), "wav": (F.Wave, None, A.Wave),
        "ogg": (F.Ogg, None, A.Opus), "flac": (F.FLAC, None, A.FLAC),
    }[kind]
    fmt = QMediaFormat(spec[0])
    if spec[1] is not None:
        fmt.setVideoCodec(spec[1])
    fmt.setAudioCodec(spec[2])
    return fmt


def _supported(kind: str) -> bool:
    from PySide6.QtMultimedia import QMediaFormat

    fmt = _media_format(kind)
    return fmt.isSupported(QMediaFormat.ConversionMode.Encode)


class LevelMeter:
    """Niveau du micro (QAudioSource en parallèle de l'enregistrement) ; silencieux si le micro est indisponible."""

    def __init__(self, parent, bar: QProgressBar):
        self.parent, self.bar = parent, bar
        self.source = None
        self.io = None

    def start(self, device):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource

        self.stop()
        if device is None:
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        try:
            self.source = QAudioSource(device, fmt, self.parent)
            self.io = self.source.start()
        except Exception:  # noqa: BLE001
            self.source = self.io = None
            return
        if self.io is not None:
            self.io.readyRead.connect(self.read)

    def read(self):
        if not self.io:
            return
        data = bytes(self.io.readAll().data())
        n = len(data) // 2
        if not n:
            return
        samples = struct.unpack(f"<{n}h", data[: n * 2])
        rms = math.sqrt(sum(s * s for s in samples) / n)
        db = 20 * math.log10(max(rms, 1) / 32768)
        self.bar.setValue(int(max(0, min(100, (db + 60) / 60 * 100))))

    def stop(self):
        if self.source:
            self.source.stop()
        self.source = self.io = None
        self.bar.setValue(0)


# --------------------------------------------------------------------------- enregistreur d'écran


@register
class ScreenRecorder(Tool):
    id = "screen-record"
    name = "Enregistreur d'écran"
    category = CAT
    description = ("Filme l'écran ou une fenêtre, avec ou sans micro, en MP4 : tutoriels, démonstrations, bugs à "
                   "montrer. Pause, compte à rebours.")
    keywords = "enregistrer écran capture vidéo screencast filmer bureau tutoriel démo fenêtre micro"

    def create_widget(self):
        return ScreenRecorderPage(self)


class ScreenRecorderPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        from PySide6.QtMultimedia import QMediaDevices

        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Source"))
        form = QFormLayout()
        self.source = QComboBox()
        form.addRow(tr("Filmer"), self.source)
        self.mic = QComboBox()
        self.mic.addItem(tr("Pas de son"), None)
        for d in QMediaDevices.audioInputs():
            self.mic.addItem(f"🎙 {d.description()}", d)
        if self.mic.count() > 1:
            self.mic.setCurrentIndex(1)
        form.addRow(tr("Micro"), self.mic)
        self.fmt = QComboBox()
        for k, lab in (("mp4", tr("MP4 (H.264) — le plus compatible")), ("mkv", tr("MKV (H.264)")), ("webm", tr("WebM (VP9)"))):
            if _supported(k):
                self.fmt.addItem(lab, k)
        if not self.fmt.count():
            self.fmt.addItem(tr("Format par défaut"), "")
        form.addRow(tr("Format"), self.fmt)
        self.quality = QComboBox()
        from PySide6.QtMultimedia import QMediaRecorder

        for q, lab in ((QMediaRecorder.Quality.HighQuality, tr("Haute")), (QMediaRecorder.Quality.NormalQuality, tr("Normale")),
                       (QMediaRecorder.Quality.LowQuality, tr("Légère"))):
            self.quality.addItem(lab, q)
        self.quality.setCurrentIndex(1)
        form.addRow(tr("Qualité"), self.quality)
        self.countdown = QCheckBox(tr("Compte à rebours de 3 secondes"))
        self.countdown.setChecked(True)
        form.addRow("", self.countdown)
        bl.addLayout(form)
        refresh = QPushButton(tr("↻ Actualiser la liste des écrans et fenêtres"))
        refresh.setProperty("flat", True)
        refresh.clicked.connect(self.fill_sources)
        bl.addWidget(refresh)
        lay.addWidget(box)

        ctl, cl = panel(tr("Enregistrement"))
        row = QHBoxLayout()
        self.rec_btn = QPushButton(tr("⏺  Démarrer"))
        self.rec_btn.setProperty("primary", True)
        self.rec_btn.setMinimumHeight(40)
        self.rec_btn.clicked.connect(self.toggle)
        self.pause_btn = QPushButton(tr("⏸  Pause"))
        self.pause_btn.setEnabled(False)
        self.pause_btn.setMinimumHeight(40)
        self.pause_btn.clicked.connect(self.pause)
        self.clock = QLabel("00:00")
        self.clock.setStyleSheet("font-size: 26px; font-weight: 600; padding: 0 12px;")
        row.addWidget(self.rec_btn)
        row.addWidget(self.pause_btn)
        row.addWidget(self.clock)
        row.addStretch()
        cl.addLayout(row)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setMaximumHeight(8)
        cl.addWidget(self.level)
        self.status = QLabel(tr("Prêt."))
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        cl.addWidget(self.status)
        res = QHBoxLayout()
        self.open_btn = QPushButton(tr("▶  Ouvrir la vidéo"))
        self.folder_btn = QPushButton(tr("📂  Afficher dans le dossier"))
        for b in (self.open_btn, self.folder_btn):
            b.setEnabled(False)
            res.addWidget(b)
        res.addStretch()
        self.open_btn.clicked.connect(lambda: self.last and open_file(self.last))
        self.folder_btn.clicked.connect(lambda: self.last and reveal(self.last))
        cl.addLayout(res)
        lay.addWidget(ctl)
        note = QLabel(tr("Sous Linux avec Wayland, le système vous demande quel écran ou quelle fenêtre partager. "
                      "Le son de l'ordinateur (et non du micro) n'est pas enregistré."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch()

        self.session = None
        self.recorder = None
        self.capture = None
        self.last: Path | None = None
        self.meter = LevelMeter(self, self.level)
        self.count_left = 0
        self.count_timer = QTimer(self)
        self.count_timer.timeout.connect(self._tick)
        self.fill_sources()

    def fill_sources(self):
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtMultimedia import QWindowCapture

        self.source.clear()
        for i, s in enumerate(QGuiApplication.screens()):
            g = s.geometry()
            name = f" : {s.name()}" if s.name().strip() else ""
            self.source.addItem(tr("🖥  Écran {i}{name} ({width}×{height})", i=i + 1, name=name, width=g.width(), height=g.height()), ("screen", s))
        try:
            wins = QWindowCapture.capturableWindows()
        except Exception:  # noqa: BLE001
            wins = []
        for w in wins:
            if w.description().strip():
                self.source.addItem(f"🪟  {w.description()[:70]}", ("window", w))

    def toggle(self):
        if self.recorder is not None:
            self.stop()
        elif self.count_timer.isActive():
            self.count_timer.stop()
            self.rec_btn.setText(tr("⏺  Démarrer"))
            self.status.setText(tr("Annulé."))
        elif self.countdown.isChecked():
            self.count_left = 3
            self.rec_btn.setText(tr("✖  Annuler"))
            self._tick(first=True)
            self.count_timer.start(1000)
        else:
            self.start()

    def _tick(self, first=False):
        if not first:
            self.count_left -= 1
        if self.count_left <= 0:
            self.count_timer.stop()
            self.start()
            return
        self.status.setText(tr("Début dans {count_left}…", count_left=self.count_left))
        self.clock.setText(str(self.count_left))

    def start(self):
        from PySide6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaRecorder, QScreenCapture, QWindowCapture

        data = self.source.currentData()
        if not data:
            error(self, tr("Aucun écran disponible."))
            self.rec_btn.setText(tr("⏺  Démarrer"))
            return
        kind, obj = data
        self.session = QMediaCaptureSession(self)
        if kind == "screen":
            self.capture = QScreenCapture(self)
            self.capture.setScreen(obj)
            self.session.setScreenCapture(self.capture)
        else:
            self.capture = QWindowCapture(self)
            self.capture.setWindow(obj)
            self.session.setWindowCapture(self.capture)
        self.capture.errorOccurred.connect(lambda _e, msg: self.fail(tr("capture impossible : {msg}", msg=msg)))
        dev = self.mic.currentData()
        if dev is not None:
            self.audio_in = QAudioInput(dev, self)
            self.session.setAudioInput(self.audio_in)
        self.recorder = QMediaRecorder(self)
        self.session.setRecorder(self.recorder)
        ext = self.fmt.currentData() or "mp4"
        if self.fmt.currentData():
            self.recorder.setMediaFormat(_media_format(ext))
        self.recorder.setQuality(self.quality.currentData())
        self.recorder.setVideoFrameRate(30)
        dest = unique_path(make_output_dir(self.tool.name) / tr("Écran {stamp}.{ext}", stamp=_stamp(), ext=ext))
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(dest)))
        self.recorder.durationChanged.connect(lambda ms: self.clock.setText(_fmt_ms(ms)))
        self.recorder.errorOccurred.connect(lambda _e, msg: self.fail(msg))
        self.recorder.recorderStateChanged.connect(self._state)
        self.capture.setActive(True)
        self.recorder.record()
        self.meter.start(dev)
        self.rec_btn.setText(tr("⏹  Arrêter"))
        self.pause_btn.setEnabled(True)
        self.status.setText(tr("Enregistrement en cours…"))
        self.last = None

    def pause(self):
        from PySide6.QtMultimedia import QMediaRecorder

        if not self.recorder:
            return
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.PausedState:
            self.recorder.record()
            self.pause_btn.setText(tr("⏸  Pause"))
            self.status.setText(tr("Enregistrement en cours…"))
        else:
            self.recorder.pause()
            self.pause_btn.setText(tr("⏵  Reprendre"))
            self.status.setText(tr("En pause."))

    def stop(self):
        if self.recorder:
            self.recorder.stop()

    def _state(self, state):
        from PySide6.QtMultimedia import QMediaRecorder

        if state != QMediaRecorder.RecorderState.StoppedState or self.recorder is None:
            return
        loc = Path(self.recorder.actualLocation().toLocalFile())
        self.cleanup()
        if loc.is_file() and loc.stat().st_size > 0:
            self.last = loc
            self.status.setText(tr("✔ Enregistré : {name} ({human_size_st_size})", name=loc.name, human_size_st_size=human_size(loc.stat().st_size)))
            self.open_btn.setEnabled(True)
            self.folder_btn.setEnabled(True)

    def fail(self, msg: str):
        rec = self.recorder
        if rec is not None:  # la capture a échoué (fenêtre fermée…) : arrêter vraiment l'enregistreur
            try:
                rec.recorderStateChanged.disconnect(self._state)
            except (RuntimeError, TypeError):
                pass
            rec.stop()
        self.cleanup()
        self.status.setText(f"✖ {msg}")
        error(self, tr("L'enregistrement a échoué : {msg}\n\nSous macOS, autorisez OpenToolbox dans Réglages Système › Confidentialité et sécurité › Enregistrement de l'écran (puis relancez-le). Sous Linux, vérifiez que le portail de partage d'écran (xdg-desktop-portal) et PipeWire sont installés.", msg=msg))

    def cleanup(self):
        self.meter.stop()
        if self.capture:
            self.capture.setActive(False)
        for obj in (self.recorder, self.session, self.capture):
            if obj is not None:
                obj.deleteLater()  # sinon les objets restent attachés à la page à chaque enregistrement
        self.recorder = self.session = self.capture = None
        self.rec_btn.setText(tr("⏺  Démarrer"))
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText(tr("⏸  Pause"))

    def hideEvent(self, e):  # l'enregistrement continue si on change d'outil ; seul le compte à rebours s'arrête
        if self.count_timer.isActive():
            self.toggle()
        super().hideEvent(e)


# --------------------------------------------------------------------------- dictaphone


def recordings_dir() -> Path:
    d = output_root() / "Dictaphone"
    d.mkdir(parents=True, exist_ok=True)
    return d


AUDIO_REC_EXT = (".m4a", ".mp3", ".wav", ".ogg", ".flac")


@register
class Dictaphone(Tool):
    id = "dictaphone"
    name = "Dictaphone"
    category = CAT
    description = "Enregistre le micro (notes vocales, réunions, cours) en M4A, MP3 ou WAV, avec pause et liste des enregistrements."
    keywords = "dictaphone enregistrer micro voix audio note vocale mémo réunion cours enregistreur"

    def create_widget(self):
        return DictaphonePage(self)


class DictaphonePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

        self.tool = tool
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Enregistrer"))
        form = QFormLayout()
        self.mic = QComboBox()
        for d in QMediaDevices.audioInputs():
            self.mic.addItem(d.description(), d)
        if not self.mic.count():
            self.mic.addItem(tr("Aucun micro détecté"), None)
        self.fmt = QComboBox()
        for k, lab in (("m4a", tr("M4A (AAC) — léger, recommandé")), ("mp3", tr("MP3")), ("ogg", tr("Ogg Opus")),
                       ("flac", tr("FLAC (sans perte)")), ("wav", tr("WAV (non compressé)"))):
            if _supported(k):
                self.fmt.addItem(lab, k)
        form.addRow(tr("Micro"), self.mic)
        form.addRow(tr("Format"), self.fmt)
        bl.addLayout(form)
        row = QHBoxLayout()
        self.rec_btn = QPushButton(tr("⏺  Enregistrer"))
        self.rec_btn.setProperty("primary", True)
        self.rec_btn.setMinimumHeight(40)
        self.rec_btn.clicked.connect(self.toggle)
        self.pause_btn = QPushButton(tr("⏸  Pause"))
        self.pause_btn.setMinimumHeight(40)
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self.pause)
        self.clock = QLabel("00:00")
        self.clock.setStyleSheet("font-size: 26px; font-weight: 600; padding: 0 12px;")
        row.addWidget(self.rec_btn)
        row.addWidget(self.pause_btn)
        row.addWidget(self.clock)
        row.addStretch()
        bl.addLayout(row)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setMaximumHeight(10)
        bl.addWidget(self.level)
        lay.addWidget(box)

        lst, ll = panel(tr("Mes enregistrements"))
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda it: self.play(it))
        ll.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        for label, fn in ((tr("▶ Écouter / ⏹"), lambda: self.play(self.list.currentItem())), (tr("Renommer…"), self.rename),
                          (tr("Supprimer"), self.delete), (tr("📂 Dossier"), lambda: reveal(recordings_dir() / "x"))):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row2.addWidget(b)
        row2.addStretch()
        ll.addLayout(row2)
        lay.addWidget(lst, 1)

        self.session = self.recorder = None
        self.meter = LevelMeter(self, self.level)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(QAudioOutput(self))
        self.refresh_list()

    def refresh_list(self):
        self.list.clear()
        d = recordings_dir()
        files = sorted((p for p in d.iterdir() if p.suffix.lower() in AUDIO_REC_EXT), key=lambda p: p.stat().st_mtime,
                       reverse=True)
        for p in files:
            it = QListWidgetItem(f"{p.stem}    ·  {human_size(p.stat().st_size)}")
            it.setData(Qt.ItemDataRole.UserRole, str(p))
            self.list.addItem(it)

    def toggle(self):
        from PySide6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaRecorder

        if self.recorder is not None:
            self.recorder.stop()
            return
        dev = self.mic.currentData()
        if dev is None:
            error(self, tr("Aucun micro n'est disponible."))
            return
        self.session = QMediaCaptureSession(self)
        self.audio_in = QAudioInput(dev, self)
        self.session.setAudioInput(self.audio_in)
        self.recorder = QMediaRecorder(self)
        self.session.setRecorder(self.recorder)
        ext = self.fmt.currentData() or "m4a"
        self.recorder.setMediaFormat(_media_format(ext))
        self.recorder.setQuality(QMediaRecorder.Quality.HighQuality)
        dest = unique_path(recordings_dir() / tr("Note {stamp}.{ext}", stamp=_stamp(), ext=ext))
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(dest)))
        self.recorder.durationChanged.connect(lambda ms: self.clock.setText(_fmt_ms(ms)))
        self.recorder.errorOccurred.connect(lambda _e, msg: (self._abort(), error(self, tr("Enregistrement impossible : {msg}", msg=msg))))
        self.recorder.recorderStateChanged.connect(
            lambda s: s == QMediaRecorder.RecorderState.StoppedState and self._done())
        self.recorder.record()
        self.meter.start(dev)
        self.rec_btn.setText(tr("⏹  Arrêter"))
        self.pause_btn.setEnabled(True)

    def pause(self):
        from PySide6.QtMultimedia import QMediaRecorder

        if not self.recorder:
            return
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.PausedState:
            self.recorder.record()
            self.pause_btn.setText(tr("⏸  Pause"))
        else:
            self.recorder.pause()
            self.pause_btn.setText(tr("⏵  Reprendre"))

    def _abort(self):
        if self.recorder is not None and self.recorder.recorderState() != self.recorder.RecorderState.StoppedState:
            self.recorder.stop()  # le micro est libéré même si l'erreur n'a pas arrêté l'enregistreur
        self._done()

    def _done(self):
        if self.recorder is None:
            return
        for obj in (self.recorder, self.session):
            obj.deleteLater()
        self.recorder = self.session = None
        self.meter.stop()
        self.rec_btn.setText(tr("⏺  Enregistrer"))
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText(tr("⏸  Pause"))
        self.clock.setText("00:00")
        self.refresh_list()

    def _current(self) -> Path | None:
        it = self.list.currentItem()
        return Path(it.data(Qt.ItemDataRole.UserRole)) if it else None

    def play(self, it):
        from PySide6.QtMultimedia import QMediaPlayer

        if it is None:
            return
        p = Path(it.data(Qt.ItemDataRole.UserRole))
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and \
                self.player.source() == QUrl.fromLocalFile(str(p)):
            self.player.stop()
            return
        self.player.setSource(QUrl.fromLocalFile(str(p)))
        self.player.play()

    def rename(self):
        p = self._current()
        if not p:
            return
        name, ok = QInputDialog.getText(self, tr("Renommer"), tr("Nouveau nom :"), text=p.stem)
        if ok and name.strip() and name.strip() != p.stem:
            target = unique_path(p.with_name(safe_name(name.strip()) + p.suffix))
            self.player.stop()
            p.rename(target)
            self.refresh_list()

    def delete(self):
        p = self._current()
        if not p:
            return
        if QMessageBox.question(self, self.tool.name, tr("Mettre « {name} » à la corbeille ?", name=p.name)) != \
                QMessageBox.StandardButton.Yes:
            return
        self.player.stop()
        if not QFile.moveToTrash(str(p)):
            error(self, tr("Impossible de mettre « {name} » à la corbeille (pas de corbeille sur ce disque ?) : le fichier n'a pas été supprimé.", name=p.name))
        self.refresh_list()

    def showEvent(self, e):
        super().showEvent(e)
        if self.recorder is None:
            self.refresh_list()


# --------------------------------------------------------------------------- timelapse


@register
class Timelapse(BatchTool):
    id = "video-timelapse"
    name = "Timelapse (accéléré)"
    category = CAT
    description = "Accélère fortement une vidéo (×4 à ×1000) pour en faire un timelapse fluide, sans le son."
    keywords = "timelapse accéléré accélérer vitesse rapide hyperlapse chantier coucher soleil"
    extensions = VIDEO_EXT
    options = [
        Opt("factor", "Accélération", "int", 10, minimum=2, maximum=1000, suffix=" ×"),
        Opt("fps", "Images par seconde", "choice", 30, [(24, "24 (cinéma)"), (30, "30"), (60, "60 (très fluide)")]),
        Opt("blend", "Lisser le mouvement (fondu entre images)", "bool", False,
            help="Mélange les images voisines : mouvement plus doux, nuages et foules « filés »."),
        QUALITY,
    ]

    def process(self, job, path, o, out):
        info = probe(path)
        total = duration(info)
        f = o["factor"]
        vf = []
        if o["blend"] and f >= 4:
            vf.append(f"tmix=frames={min(f, 10)}")
        vf += [f"setpts=PTS/{f}", f"fps={o['fps']}"]
        dest = out_path(out, path, ".mp4", f" (timelapse x{f})")
        # -an : pas de piste audio (les réglages audio de video_codec_args sont alors ignorés)
        run_ff(job, ["-i", path, "-an", "-vf", ",".join(vf), *video_codec_args("mp4", o["quality"]), dest], total / f)
        if total:
            job.log(tr("{name} : {total:.0f} s → {total2:.1f} s", name=path.name, total=total, total2=total / f))
        return dest
