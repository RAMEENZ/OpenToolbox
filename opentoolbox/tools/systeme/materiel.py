"""Outils système supplémentaires : processus, haut-parleurs, micro, webcam, clavier."""
from __future__ import annotations

import math
import struct
import tempfile
import time
import wave
from array import array
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QTimer, QUrl
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QSlider,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from ...core import Tool, error, header, human_size, panel, reveal
from .. import register
from ...i18n import tr

CAT = "Système"


# --------------------------------------------------------------------------- processus


@register
class ProcessManager(Tool):
    id = "processes"
    name = "Gestionnaire de processus"
    category = CAT
    description = "Programmes qui consomment le plus de processeur ou de mémoire, fermeture forcée, et ports réseau ouverts."
    keywords = "processus tâches gestionnaire cpu mémoire ram tuer fermer bloqué ports écoute"

    def create_widget(self):
        return ProcessPage(self)


class ProcessPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("Filtrer par nom…"))
        self.sort = QComboBox()
        self.sort.addItem(tr("Trier par processeur"), "cpu")
        self.sort.addItem(tr("Trier par mémoire"), "mem")
        self.sort.addItem(tr("Trier par nom"), "name")
        kill = QPushButton(tr("Fermer le programme"))
        kill.clicked.connect(lambda: self.kill(False))
        force = QPushButton(tr("Forcer l'arrêt"))
        force.clicked.connect(lambda: self.kill(True))
        row.addWidget(self.filter, 1)
        row.addWidget(self.sort)
        row.addWidget(kill)
        row.addWidget(force)
        v.addLayout(row)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([tr("Programme"), "PID", tr("Processeur"), tr("Mémoire"), tr("Utilisateur")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        v.addWidget(self.table, 1)
        self.summary = QLabel()
        self.summary.setObjectName("Muted")
        v.addWidget(self.summary)
        tabs.addTab(w, tr("Processus"))
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        self.ports = QTableWidget(0, 4)
        self.ports.setHorizontalHeaderLabels([tr("Port"), tr("Adresse"), tr("Programme"), "PID"])
        self.ports.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.ports.verticalHeader().hide()
        self.ports.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        v2.addWidget(QLabel(tr("Programmes en écoute sur un port réseau (serveurs, partages…) :")))
        v2.addWidget(self.ports, 1)
        refresh = QPushButton(tr("Actualiser"))
        refresh.clicked.connect(self.load_ports)
        v2.addWidget(refresh, 0, Qt.AlignmentFlag.AlignLeft)
        tabs.addTab(w2, tr("Ports ouverts"))
        tabs.currentChanged.connect(lambda i: i == 1 and self.load_ports())
        self.procs: dict = {}
        self.timer = QTimer(self, interval=2000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.filter.textChanged.connect(self.refresh)
        self.sort.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        if not self.isVisible() and self.table.rowCount():
            return
        import psutil

        rows = []
        alive = set()
        for p in psutil.process_iter(["pid", "name", "username", "memory_info"]):
            alive.add(p.pid)
            try:
                if p.pid not in self.procs:
                    self.procs[p.pid] = p
                    p.cpu_percent(None)
                    cpu = 0.0
                else:
                    cpu = self.procs[p.pid].cpu_percent(None)
                mem = p.info["memory_info"].rss if p.info["memory_info"] else 0
                rows.append((p.info["name"] or "?", p.pid, cpu, mem, (p.info["username"] or "").split("\\")[-1]))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        for pid in [k for k in self.procs if k not in alive]:  # processus terminés : oubliés
            del self.procs[pid]
        q = self.filter.text().strip().lower()
        if q:
            rows = [r for r in rows if q in r[0].lower() or q == str(r[1])]
        key = self.sort.currentData()
        rows.sort(key=lambda r: (-r[2], -r[3]) if key == "cpu" else (-r[3],) if key == "mem" else (r[0].lower(),))
        sel = self.selected_pid()
        ncpu = psutil.cpu_count() or 1
        self.table.setRowCount(min(len(rows), 300))
        for i, (name, pid, cpu, mem, user) in enumerate(rows[:300]):
            for c, val in enumerate((name, str(pid), f"{cpu / ncpu:.1f} %", human_size(mem), user)):
                it = QTableWidgetItem(val)
                if c in (1, 2, 3):
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, c, it)
            if pid == sel:
                self.table.selectRow(i)
        vm = psutil.virtual_memory()
        self.summary.setText(tr("{len_rows} processus • processeur {cpu_percent:.0f} % • mémoire {human_size_used} / {human_size_total} ({percent:.0f} %)", len_rows=len(rows), cpu_percent=psutil.cpu_percent(), human_size_used=human_size(vm.used), human_size_total=human_size(vm.total), percent=vm.percent))

    def selected_pid(self) -> int | None:
        r = self.table.currentRow()
        it = self.table.item(r, 1) if r >= 0 else None
        return int(it.text()) if it else None

    def kill(self, force: bool):
        import psutil

        import os

        pid = self.selected_pid()
        if pid is None:
            return
        name = self.table.item(self.table.currentRow(), 0).text()
        proc = self.procs.get(pid)  # objet mémorisé : il connaît l'heure de création du processus
        if pid == os.getpid():
            error(self, tr("C'est OpenToolbox lui-même : fermez-le normalement."))
            return
        if QMessageBox.question(self, tr("Fermer"), tr("{v} « {name} » (PID {pid}) ?\nLes données non enregistrées de ce programme seront perdues.", v='Forcer l’arrêt de' if force else 'Fermer', name=name, pid=pid)) \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            # numéro de processus réutilisé pendant que la question était affichée : on ne tue pas un autre programme
            if proc is None or not proc.is_running():
                error(self, tr("« {name} » s'est déjà arrêté.", name=name))
                return
            proc.kill() if force else proc.terminate()
        except psutil.AccessDenied:
            error(self, tr("Accès refusé : ce programme appartient à un autre utilisateur ou au système."))
        except psutil.NoSuchProcess:
            pass
        QTimer.singleShot(500, self.refresh)

    def load_ports(self):
        import psutil

        try:
            conns = psutil.net_connections(kind="inet")
        except psutil.AccessDenied:
            conns = []
        rows = set()
        for c in conns:
            if c.status == psutil.CONN_LISTEN or (c.type == 2 and not c.raddr):  # 2 = UDP
                name = "?"
                if c.pid:
                    try:
                        name = psutil.Process(c.pid).name()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                proto = "UDP" if c.type == 2 else "TCP"
                rows.add((c.laddr.port, f"{c.laddr.ip} ({proto})", name if c.pid else tr("(autre utilisateur / système)"),
                          str(c.pid or "")))
        rows = sorted(rows)
        self.ports.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for c, val in enumerate(r):
                self.ports.setItem(i, c, QTableWidgetItem(str(val)))
        self.ports.resizeColumnsToContents()


# --------------------------------------------------------------------------- son


def write_wav(path: Path, samples_l: list[float], samples_r: list[float] | None, rate: int = 44100) -> None:
    data = array("h")
    for i, a in enumerate(samples_l):
        b = samples_r[i] if samples_r is not None else a
        data.append(int(max(-1, min(1, a)) * 32000))
        data.append(int(max(-1, min(1, b)) * 32000))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())


def tone(freq: float, secs: float, rate: int = 44100, kind: str = "sine") -> list[float]:
    import random

    n = int(secs * rate)
    fade = int(0.02 * rate)
    out = []
    for i in range(n):
        if kind == "noise":
            s = random.uniform(-0.6, 0.6)  # noqa: S311 (bruit audio)
        elif kind == "square":
            s = 0.4 if math.sin(2 * math.pi * freq * i / rate) >= 0 else -0.4
        elif kind == "sweep":  # balayage exponentiel 20 Hz → 20 kHz
            s = 0.5 * math.sin(2 * math.pi * 20 * (n / rate) / math.log(1000) * (1000 ** (i / n) - 1))
        else:
            s = 0.5 * math.sin(2 * math.pi * freq * i / rate)
        env = min(1.0, i / fade, (n - i) / fade) if fade else 1.0
        out.append(s * env)
    return out


@register
class SpeakerTest(Tool):
    id = "speaker-test"
    name = "Test des haut-parleurs et générateur de son"
    category = CAT
    description = "Vérifie les canaux gauche / droit, joue une fréquence précise, un balayage grave → aigu ou un bruit blanc."
    keywords = "haut-parleur enceinte son gauche droite stéréo test fréquence tonalité bruit blanc casque audio"

    def create_widget(self):
        return SpeakerPage(self)


class SpeakerPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        from PySide6.QtMultimedia import QSoundEffect

        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        self.tmp = tempfile.TemporaryDirectory(prefix="otb-snd-")
        self.effect = QSoundEffect(self)
        box, bl = panel(tr("Stéréo"))
        row = QHBoxLayout()
        for lab, side in ((tr("◀  Gauche"), "l"), (tr("Les deux"), "b"), (tr("Droite  ▶"), "r")):
            b = QPushButton(lab)
            b.setMinimumHeight(48)
            b.clicked.connect(lambda _=False, s=side: self.play_side(s))
            row.addWidget(b)
        bl.addLayout(row)
        lay.addWidget(box)
        box2, bl2 = panel(tr("Générateur"))
        row2 = QHBoxLayout()
        self.kind = QComboBox()
        for v, lab in (("sine", tr("Sinusoïde")), ("square", tr("Carré")), ("sweep", tr("Balayage 20 Hz → 20 kHz")),
                       ("noise", tr("Bruit blanc"))):
            self.kind.addItem(lab, v)
        self.freq = QSlider(Qt.Orientation.Horizontal)
        self.freq.setRange(20, 20000)
        self.freq.setValue(440)
        self.freq_lab = QLabel(tr("440 Hz"))
        self.freq.valueChanged.connect(lambda v: self.freq_lab.setText(f"{v} Hz"))
        for lab, f in ((tr("La 440"), 440), (tr("100 Hz"), 100), (tr("1 kHz"), 1000), (tr("10 kHz"), 10000), (tr("15 kHz"), 15000)):
            b = QPushButton(lab)
            b.clicked.connect(lambda _=False, f=f: self.freq.setValue(f))
            row2.addWidget(b)
        bl2.addWidget(self.kind)
        bl2.addWidget(self.freq)
        bl2.addWidget(self.freq_lab)
        bl2.addLayout(row2)
        row3 = QHBoxLayout()
        play = QPushButton(tr("▶ Jouer (3 s)"))
        play.setProperty("primary", True)
        play.clicked.connect(self.play_gen)
        stop = QPushButton(tr("■ Arrêter"))
        stop.clicked.connect(self.effect.stop)
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(40)
        self.vol.valueChanged.connect(lambda v: self.effect.setVolume(v / 100))
        row3.addWidget(play)
        row3.addWidget(stop)
        row3.addWidget(QLabel(tr("Volume")))
        row3.addWidget(self.vol, 1)
        bl2.addLayout(row3)
        lay.addWidget(box2)
        note = QLabel(tr("⚠ Commencez avec un volume bas, surtout au casque. Les très hautes fréquences peuvent être inaudibles "
                      "selon l'âge et le matériel."))
        note.setWordWrap(True)
        note.setObjectName("Muted")
        lay.addWidget(note)
        lay.addStretch()
        self.effect.setVolume(0.4)
        self.n = 0

    def _play(self, left, right):
        self.n += 1
        p = Path(self.tmp.name) / f"s{self.n}.wav"
        write_wav(p, left, right)
        self.effect.stop()
        self.effect.setSource(QUrl.fromLocalFile(str(p)))
        self.effect.play()

    def play_side(self, side):
        t = tone(523.25 if side != "r" else 659.25, 1.2)
        silence = [0.0] * len(t)
        self._play(t if side in "lb" else silence, t if side in "rb" else silence)

    def play_gen(self):
        t = tone(self.freq.value(), 6.0 if self.kind.currentData() == "sweep" else 3.0, kind=self.kind.currentData())
        self._play(t, None)


@register
class MicTest(Tool):
    id = "mic-test"
    name = "Test du microphone"
    category = CAT
    description = "Affiche le niveau du micro en direct et permet de s'enregistrer quelques secondes pour se réécouter."
    keywords = "micro microphone test niveau enregistrer visio son entrée audio"

    def create_widget(self):
        return MicPage(self)


class MicPage(QWidget):
    RATE = 16000

    def __init__(self, tool):
        super().__init__()
        from PySide6.QtMultimedia import QMediaDevices, QSoundEffect

        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel(tr("Micro"))
        self.dev = QComboBox()
        for d in QMediaDevices.audioInputs():
            self.dev.addItem(d.description(), d)
        if not self.dev.count():
            self.dev.addItem(tr("Aucun micro détecté"), None)
        bl.addWidget(self.dev)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setMinimumHeight(28)
        bl.addWidget(self.level)
        self.peak = QLabel(tr("Niveau : —"))
        bl.addWidget(self.peak)
        row = QHBoxLayout()
        self.listen = QPushButton(tr("🎙 Écouter le niveau"))
        self.listen.setCheckable(True)
        self.listen.toggled.connect(self.toggle)
        self.rec = QPushButton(tr("⏺ S'enregistrer 5 s"))
        self.rec.clicked.connect(self.record)
        self.play = QPushButton(tr("▶ Réécouter"))
        self.play.setEnabled(False)
        self.play.clicked.connect(lambda: self.effect.play())
        for b in (self.listen, self.rec, self.play):
            row.addWidget(b)
        row.addStretch()
        bl.addLayout(row)
        lay.addWidget(box)
        lay.addStretch()
        self.source = None
        self.io = None
        self.buf = bytearray()
        self.recording_until = 0.0
        self.effect = QSoundEffect(self)
        self.tmp = tempfile.TemporaryDirectory(prefix="otb-mic-")
        self.dev.currentIndexChanged.connect(lambda: self.listen.isChecked() and (self.stop(), self.start()))

    def start(self):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource

        d = self.dev.currentData()
        if d is None:
            error(self, tr("Aucun micro n'est disponible."))
            self.listen.setChecked(False)
            return False
        fmt = QAudioFormat()
        fmt.setSampleRate(self.RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self.source = QAudioSource(d, fmt, self)
        self.io = self.source.start()
        if self.io is None:
            error(self, tr("Impossible d'ouvrir le micro (autorisation refusée ou micro occupé)."))
            self.listen.setChecked(False)
            return False
        self.io.readyRead.connect(self.read)
        return True

    def stop(self):
        if self.source:
            self.source.stop()
            self.source = None
            self.io = None
        self.level.setValue(0)
        if self.recording_until:  # enregistrement interrompu (page quittée, micro changé) : bouton rétabli
            self.recording_until = 0.0
            self.rec.setEnabled(True)
            self.rec.setText(tr("⏺ S'enregistrer 5 s"))

    def toggle(self, on):
        if on:
            self.start()
        else:
            self.stop()

    def read(self):
        if not self.io:
            return
        data = bytes(self.io.readAll().data())
        if not data:
            return
        n = len(data) // 2
        samples = struct.unpack(f"<{n}h", data[: n * 2])
        rms = math.sqrt(sum(s * s for s in samples) / max(n, 1))
        db = 20 * math.log10(max(rms, 1) / 32768)
        self.level.setValue(int(max(0, min(100, (db + 60) / 60 * 100))))
        self.peak.setText(tr("Niveau : {db:.0f} dBFS", db=db) + (tr("  — trop fort, ça sature !") if db > -3 else
                                                       tr("  — très faible") if db < -50 else ""))
        if self.recording_until:
            self.buf += data
            left = self.recording_until - time.monotonic()
            self.rec.setText(tr("⏺ Enregistrement… {max:.0f} s", max=max(0, left)))
            if left <= 0:
                self.finish_record()

    def record(self):
        if not self.listen.isChecked():
            self.listen.setChecked(True)
            if not self.source:
                return
        self.buf = bytearray()
        self.recording_until = time.monotonic() + 5
        self.rec.setEnabled(False)

    def finish_record(self):
        self.recording_until = 0.0
        self.rec.setEnabled(True)
        self.rec.setText(tr("⏺ S'enregistrer 5 s"))
        p = Path(self.tmp.name) / f"rec{int(time.time())}.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.RATE)
            w.writeframes(bytes(self.buf))
        self.effect.setSource(QUrl.fromLocalFile(str(p)))
        self.play.setEnabled(True)
        self.listen.setChecked(False)
        QTimer.singleShot(300, self.effect.play)

    def hideEvent(self, e):
        self.listen.setChecked(False)
        super().hideEvent(e)


@register
class WebcamTest(Tool):
    id = "webcam"
    name = "Test de la webcam"
    category = CAT
    description = "Affiche l'image de votre caméra pour vérifier cadrage et lumière avant une visio, et prend des photos."
    keywords = "webcam caméra test visio photo selfie image vidéo"

    def create_widget(self):
        return WebcamPage(self)


class WebcamPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        from PySide6.QtMultimedia import QMediaDevices
        from PySide6.QtMultimediaWidgets import QVideoWidget

        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row = QHBoxLayout()
        self.dev = QComboBox()
        for d in QMediaDevices.videoInputs():
            self.dev.addItem(d.description(), d)
        if not self.dev.count():
            self.dev.addItem(tr("Aucune caméra détectée"), None)
        self.on = QPushButton(tr("▶ Allumer la caméra"))
        self.on.setCheckable(True)
        self.on.toggled.connect(self.toggle)
        self.snap = QPushButton(tr("📸 Prendre une photo"))
        self.snap.setEnabled(False)
        self.snap.clicked.connect(self.capture)
        row.addWidget(self.dev, 1)
        row.addWidget(self.on)
        row.addWidget(self.snap)
        lay.addLayout(row)
        self.video = QVideoWidget()
        self.video.setMinimumHeight(360)
        lay.addWidget(self.video, 1)
        self.status = QLabel(tr("La caméra ne s'allume que lorsque vous cliquez sur le bouton."))
        self.status.setObjectName("Muted")
        lay.addWidget(self.status)
        self.camera = None
        self.session = None
        self.imgcap = None

    def toggle(self, on):
        from PySide6.QtMultimedia import QCamera, QImageCapture, QMediaCaptureSession

        if not on:
            if self.camera:
                self.camera.stop()
            self.camera = None
            self.snap.setEnabled(False)
            self.on.setText(tr("▶ Allumer la caméra"))
            return
        d = self.dev.currentData()
        if d is None:
            error(self, tr("Aucune caméra n'est disponible."))
            self.on.setChecked(False)
            return
        self.camera = QCamera(d)
        self.session = QMediaCaptureSession()
        self.session.setCamera(self.camera)
        self.session.setVideoOutput(self.video)
        self.imgcap = QImageCapture()
        self.session.setImageCapture(self.imgcap)
        self.imgcap.imageSaved.connect(lambda _id, path: (self.status.setText(tr("Photo enregistrée : {path}", path=path)), reveal(Path(path))))
        self.camera.errorOccurred.connect(lambda _e, msg: self.status.setText(tr("Erreur caméra : {msg}", msg=msg)))
        self.camera.start()
        fmt = self.camera.cameraFormat()
        res = fmt.resolution()
        self.status.setText(tr("Caméra active") + (f" — {res.width()}×{res.height()}" if res.width() > 0 else ""))
        self.snap.setEnabled(True)
        self.on.setText(tr("■ Éteindre"))

    def capture(self):
        from ...core import output_root

        import datetime as dt

        d = output_root()
        d.mkdir(parents=True, exist_ok=True)
        self.imgcap.captureToFile(str(d / f"Webcam {dt.datetime.now():%Y-%m-%d %H.%M.%S}.jpg"))

    def hideEvent(self, e):
        self.on.setChecked(False)
        super().hideEvent(e)


@register
class KeyboardTest(Tool):
    id = "keyboard-test"
    name = "Test du clavier"
    category = CAT
    description = "Affiche chaque touche pressée (nom, code, modificateurs) pour repérer une touche défectueuse ou identifier un raccourci."
    keywords = "clavier touche test défectueuse code raccourci keycode"

    def create_widget(self):
        return KeyboardPage(self)


class KeyCatcher(QLabel):
    def __init__(self, page):
        super().__init__(tr("Cliquez ici puis appuyez sur des touches"))
        self.page = page
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(180)
        self.setStyleSheet("font-size: 28px; border: 2px dashed palette(mid); border-radius: 12px;")

    def event(self, e):
        # intercepte aussi Tab et les flèches avant la navigation du formulaire
        if e.type() == e.Type.KeyPress:
            self.page.key(e)
            return True
        if e.type() == e.Type.KeyRelease:
            return True
        return super().event(e)

    def focusInEvent(self, e):
        self.setStyleSheet("font-size: 28px; border: 2px solid palette(highlight); border-radius: 12px;")
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.setStyleSheet("font-size: 28px; border: 2px dashed palette(mid); border-radius: 12px;")
        super().focusOutEvent(e)


class KeyboardPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        self.catch = KeyCatcher(self)
        lay.addWidget(self.catch)
        self.detail = QLabel()
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.detail)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Touche"), tr("Texte"), tr("Code Qt"), tr("Code matériel")])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.count = QLabel(tr("0 touche distincte testée"))
        clear = QPushButton(tr("Effacer"))
        clear.clicked.connect(self.clear)
        row.addWidget(self.count, 1)
        row.addWidget(clear)
        lay.addLayout(row)
        self.seen: set[int] = set()

    def key(self, e: QKeyEvent):
        from PySide6.QtGui import QKeySequence

        mods = []
        m = e.modifiers()
        for flag, name in ((Qt.KeyboardModifier.ControlModifier, "Ctrl"), (Qt.KeyboardModifier.AltModifier, "Alt"),
                           (Qt.KeyboardModifier.ShiftModifier, "Maj"), (Qt.KeyboardModifier.MetaModifier, "Super")):
            if m & flag:
                mods.append(name)
        name = QKeySequence(e.key()).toString() or {Qt.Key.Key_Shift: "Maj", Qt.Key.Key_Control: "Ctrl",
                                                     Qt.Key.Key_Alt: "Alt", Qt.Key.Key_Meta: "Super",
                                                     Qt.Key.Key_AltGr: "AltGr"}.get(Qt.Key(e.key()), f"#{e.key()}")
        text = e.text().replace("\r", "↵").replace("\t", "⇥").replace(" ", "␣") if e.text().isprintable() or e.text() in "\r\t" else ""
        combo = "+".join(mods + [name]) if name not in mods else "+".join(mods)
        self.catch.setText(combo)
        self.detail.setText(tr("Texte produit : « {text} » • code Qt {key} • code matériel {nativeScanCode} • code virtuel {nativeVirtualKey}", text=text, key=e.key(), nativeScanCode=e.nativeScanCode(), nativeVirtualKey=e.nativeVirtualKey()) + (tr(" • répétition") if e.isAutoRepeat() else ""))
        if e.isAutoRepeat():
            return
        self.table.insertRow(0)
        for c, val in enumerate((combo, text, str(e.key()), str(e.nativeScanCode()))):
            self.table.setItem(0, c, QTableWidgetItem(val))
        if self.table.rowCount() > 200:
            self.table.removeRow(200)
        self.seen.add(e.nativeScanCode() or e.key())
        self.count.setText(tr("{len_seen} touche(s) distincte(s) testée(s)", len_seen=len(self.seen)))

    def clear(self):
        self.table.setRowCount(0)
        self.seen.clear()
        self.count.setText(tr("0 touche distincte testée"))
        self.catch.setFocus()


__all__ = ["QByteArray"]
