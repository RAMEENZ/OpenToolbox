"""Outils système : rester éveillé, tests d'écran/disque/réseau, batterie, presse-papiers, synthèse vocale."""
from __future__ import annotations

import datetime as dt
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QPainter
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPlainTextEdit, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from ...core import (
    APP_NAME, APP_VERSION, IS_MAC, IS_WINDOWS, Job, Opt, OptionsForm, RunPanel, Tool, ToolError, _popen_kwargs, error,
    header, human_size, mono_font,
)
from .. import register
from ...i18n import N_, tr

CAT = "Système"


# --------------------------------------------------------------------------- rester éveillé


class Inhibitor:
    """Empêche la mise en veille (et éventuellement l'extinction de l'écran)."""

    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.cookie = None
        self.dbus = None
        self.conn_name = None
        self.active = False

    def start(self, display: bool) -> str:
        self.stop()
        notes = []
        if IS_WINDOWS:
            import ctypes

            ES_CONTINUOUS, ES_SYSTEM, ES_DISPLAY = 0x80000000, 0x00000001, 0x00000002
            flags = ES_CONTINUOUS | ES_SYSTEM | (ES_DISPLAY if display else 0)
            if not ctypes.windll.kernel32.SetThreadExecutionState(flags):  # type: ignore[attr-defined]
                raise ToolError(tr("Windows a refusé la demande."))
        elif IS_MAC:  # caffeinate : -i bloque la mise en veille, -d garde l'écran allumé
            self.proc = subprocess.Popen(["/usr/bin/caffeinate", "-i"] + (["-d"] if display else []),
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            exe = shutil.which("systemd-inhibit")
            if exe:
                self.proc = subprocess.Popen([exe, "--what=sleep:idle", f"--who={APP_NAME}",
                                              "--why=Rester éveillé", "--mode=block", "sleep", "infinity"],
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_popen_kwargs())
            else:
                notes.append(tr("systemd-inhibit absent : la mise en veille système n'est pas bloquée."))
            if display:
                try:
                    from PySide6.QtDBus import QDBusConnection, QDBusInterface

                    # connexion dédiée : la fermer libère la demande, quel que soit le bureau
                    self.conn_name = f"otb-inhibit-{id(self)}"
                    conn = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, self.conn_name)
                    self.dbus = QDBusInterface("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
                                               "org.freedesktop.ScreenSaver", conn)
                    reply = self.dbus.call("Inhibit", APP_NAME, "Garder l'écran allumé")
                    args = reply.arguments()
                    self.cookie = args[0] if args else None
                    if self.cookie is None:
                        notes.append(tr("le bureau n'accepte pas la demande de garder l'écran allumé."))
                except ImportError:
                    notes.append(tr("QtDBus indisponible : l'écran peut s'éteindre."))
        self.active = True
        return " ".join(notes)

    def stop(self):
        if IS_WINDOWS and self.active:
            import ctypes

            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)  # type: ignore[attr-defined]
        if self.proc:
            self.proc.terminate()
            self.proc = None
        if self.dbus is not None and self.cookie is not None:
            self._uninhibit(int(self.cookie))
        if getattr(self, "conn_name", None):
            from PySide6.QtDBus import QDBusConnection

            self.dbus = None
            QDBusConnection.disconnectFromBus(self.conn_name)
            self.conn_name = None
        self.cookie = None
        self.active = False

    @staticmethod
    def _uninhibit(cookie: int) -> None:
        """UnInhibit attend un uint32 ; QtDBus (PySide) envoie un int32 que KDE/GNOME refusent.
        On passe donc par dbus-send / gdbus qui typent explicitement l'argument."""
        cmds = []
        if shutil.which("dbus-send"):
            cmds.append(["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.ScreenSaver",
                         "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver.UnInhibit", f"uint32:{cookie}"])
        if shutil.which("gdbus"):
            cmds.append(["gdbus", "call", "--session", "--dest", "org.freedesktop.ScreenSaver", "--object-path",
                         "/org/freedesktop/ScreenSaver", "--method", "org.freedesktop.ScreenSaver.UnInhibit",
                         f"uint32 {cookie}"])
        for cmd in cmds:
            try:
                if subprocess.run(cmd, capture_output=True, timeout=5, **_popen_kwargs()).returncode == 0:
                    return
            except (OSError, subprocess.TimeoutExpired):
                continue


INHIBITOR = Inhibitor()


@register
class KeepAwake(Tool):
    id = "keep-awake"
    name = "Rester éveillé"
    category = CAT
    description = "Empêche l'ordinateur de se mettre en veille (et l'écran de s'éteindre) pendant une durée choisie."
    keywords = "caféine veille écran allumé insomnia amphetamine"

    def create_widget(self):
        return KeepAwakePage(self)


class KeepAwakePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        self.form = OptionsForm([
            Opt("dur", tr("Durée"), "choice", 0, [(0, tr("Jusqu'à ce que je l'arrête")), (15, tr("15 minutes")), (30, tr("30 minutes")),
                                              (60, tr("1 heure")), (120, tr("2 heures")), (240, tr("4 heures")), (480, tr("8 heures")),
                                              (-1, tr("Personnalisée"))]),
            Opt("custom", tr("Minutes"), "int", 90, minimum=1, maximum=10000, visible_if=("dur", (-1,))),
            Opt("display", tr("Garder aussi l'écran allumé"), "bool", True),
        ])
        lay.addWidget(self.form)
        self.btn = QPushButton(tr("Activer"))
        self.btn.setMinimumHeight(48)
        self.btn.clicked.connect(self.toggle)
        lay.addWidget(self.btn)
        self.status = QLabel(tr("Inactif."))
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        lay.addStretch()
        self.until: dt.datetime | None = None
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.tick)

    def toggle(self):
        if INHIBITOR.active:
            self.stop()
            return
        o = self.form.values()
        try:
            note = INHIBITOR.start(o["display"])
        except ToolError as e:
            error(self, str(e))
            return
        mins = o["custom"] if o["dur"] == -1 else o["dur"]
        self.until = dt.datetime.now() + dt.timedelta(minutes=mins) if mins else None
        self.btn.setText(tr("Arrêter"))
        self.note = note
        self.timer.start()
        self.tick()

    def tick(self):
        if self.until and dt.datetime.now() >= self.until:
            self.stop()
            return
        rest = f" — encore {str(self.until - dt.datetime.now()).split('.')[0]}" if self.until else tr(" — sans limite")
        self.status.setText(tr("☕ Votre ordinateur reste éveillé{rest}.\n{note}", rest=rest, note=self.note))

    def stop(self):
        INHIBITOR.stop()
        self.timer.stop()
        self.btn.setText(tr("Activer"))
        self.status.setText(tr("Inactif : la mise en veille fonctionne normalement."))


# --------------------------------------------------------------------------- tests d'écran et clavier


class FullScreenColors(QWidget):
    COLORS = ["#000000", "#ffffff", "#ff0000", "#00ff00", "#0000ff", "#808080", "#00ffff", "#ff00ff", "#ffff00"]

    def __init__(self):
        super().__init__()
        self.i = 0
        self.hint = True
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setCursor(Qt.CursorShape.BlankCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(self.COLORS[self.i]))
        if self.hint:
            p.setPen(QColor("#888888"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       tr("Clic, Espace ou → : couleur suivante  •  ← : précédente  •  Échap : quitter\n"
                       "Cherchez les points qui ne changent pas de couleur."))

    def step(self, d):
        self.hint = False
        self.i = (self.i + d) % len(self.COLORS)
        self.update()

    def mousePressEvent(self, e):
        self.step(-1 if e.button() == Qt.MouseButton.RightButton else 1)

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
        elif e.key() == Qt.Key.Key_Left:
            self.step(-1)
        else:
            self.step(1)


class KeyboardLock(QWidget):
    def __init__(self):
        super().__init__()
        self.count = 0
        self.clicks = 0
        self.setStyleSheet("background:#111; color:#eee;")
        lay = QVBoxLayout(self)
        lay.addStretch()
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        f = self.label.font()
        f.setPointSize(f.pointSize() + 8)
        self.label.setFont(f)
        lay.addWidget(self.label)
        self.btn = QPushButton(tr("Cliquez 3 fois ici pour déverrouiller"))
        self.btn.setStyleSheet("padding:16px; font-size:16px; background:#333; color:#fff;")
        self.btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn.clicked.connect(self.click)
        lay.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignCenter)
        lay.addStretch()
        self.refresh()

    def refresh(self):
        self.label.setText(tr("🧽 Clavier bloqué : vous pouvez le nettoyer.\n\nTouches ignorées : {count}", count=self.count))

    def click(self):
        self.clicks += 1
        if self.clicks >= 3:
            self.releaseKeyboard()
            self.close()
        else:
            self.btn.setText(tr("Encore {v} clic(s)", v=3 - self.clicks))

    def showEvent(self, e):
        super().showEvent(e)
        self.grabKeyboard()

    def keyPressEvent(self, e):
        self.count += 1
        self.refresh()

    def event(self, e):
        if e.type() == e.Type.ShortcutOverride:
            e.accept()
            return True
        return super().event(e)


@register
class ScreenTests(Tool):
    id = "screen-tests"
    name = "Pixels morts et nettoyage du clavier"
    category = CAT
    description = ("Affiche des couleurs unies en plein écran pour repérer les pixels morts, ou bloque le clavier "
                   "le temps de le nettoyer.")
    keywords = "pixel mort écran test clavier nettoyer bloquer"

    def create_widget(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(header(self))
        b1 = QPushButton(tr("Lancer le test de pixels morts"))
        b2 = QPushButton(tr("Bloquer le clavier pour le nettoyer"))
        for b in (b1, b2):
            b.setMinimumHeight(44)
            lay.addWidget(b)
        note = QLabel(tr("Certains raccourcis système (Ctrl+Alt+Suppr, touche Windows/Super) restent actifs pendant "
                      "le nettoyage : leur blocage dépend du système."))
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch()
        self._win = None

        def open_full(cls):
            self._win = cls()
            self._win.showFullScreen()
            self._win.activateWindow()

        b1.clicked.connect(lambda: open_full(FullScreenColors))
        b2.clicked.connect(lambda: open_full(KeyboardLock))
        return w


# --------------------------------------------------------------------------- vitesse disque


def disk_speed(job: Job, folder: Path, size_mb: int) -> dict:
    block = os.urandom(8 << 20)
    n = max(size_mb // 8, 1)
    fd, name = tempfile.mkstemp(prefix=".otb-speedtest-", dir=folder)
    path = Path(name)
    try:
        job.log(tr("Écriture de {n} Mo…", n=n * 8))
        t0 = time.perf_counter()
        with os.fdopen(fd, "wb", buffering=0) as f:
            for i in range(n):
                job.check()
                f.write(block)
                job.fraction(i / n / 2)
            f.flush()
            os.fsync(f.fileno())
        write = n * 8 / (time.perf_counter() - t0)
        job.log(tr("Écriture : {write:.0f} Mo/s", write=write))
        rfd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        if hasattr(os, "posix_fadvise"):
            os.posix_fadvise(rfd, 0, 0, os.POSIX_FADV_DONTNEED)  # vide le cache pour mesurer le disque
        job.log(tr("Lecture…"))
        t0 = time.perf_counter()
        read_bytes = 0
        with os.fdopen(rfd, "rb", buffering=0) as f:
            while chunk := f.read(8 << 20):
                job.check()
                read_bytes += len(chunk)
                job.fraction(0.5 + read_bytes / (n * 8 << 20) / 2)
        read = read_bytes / (1 << 20) / (time.perf_counter() - t0)
        job.log(tr("Lecture : {read:.0f} Mo/s", read=read) + (tr(" (peut être surestimée par le cache de Windows)") if IS_WINDOWS else ""))
        return {"write": write, "read": read}
    finally:
        try:
            path.unlink()
        except OSError:
            pass


@register
class DiskSpeed(Tool):
    id = "disk-speed"
    name = "Test de vitesse du disque"
    category = CAT
    description = "Mesure la vitesse d'écriture et de lecture séquentielles d'un disque, d'une clé USB ou d'une carte SD."
    keywords = "ssd disque usb vitesse benchmark"

    def create_widget(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(header(self))
        form = OptionsForm([
            Opt("folder", tr("Dossier à tester"), "folder", str(Path.home())),
            Opt("size", tr("Taille du test"), "choice", 1024, [(256, tr("256 Mo")), (1024, tr("1 Go")), (4096, tr("4 Go"))]),
        ])
        lay.addWidget(form)
        panel = RunPanel(tr("Démarrer le test"))
        panel.open_btn.hide()
        lay.addWidget(panel, 1)

        def run():
            o = form.values()
            folder = Path(o["folder"])
            if not folder.is_dir():
                error(w, tr("Choisissez un dossier existant."))
                return
            if shutil.disk_usage(folder).free < (o["size"] + 200) << 20:
                error(w, tr("Pas assez d'espace libre pour ce test."))
                return
            panel.start(lambda job: disk_speed(job, folder, o["size"]), None,
                        lambda r: panel.log(tr("\n⬆ Écriture {write:.0f} Mo/s   ⬇ Lecture {read:.0f} Mo/s", write=r['write'], read=r['read'])))

        panel.run_btn.clicked.connect(run)
        return w


# --------------------------------------------------------------------------- vitesse réseau


def net_speed(job: Job) -> dict:
    import http.client
    import ssl
    import statistics

    host = "speed.cloudflare.com"
    ctx = ssl.create_default_context()
    hdrs = {"User-Agent": f"{APP_NAME}/{APP_VERSION}"}

    def conn():
        return http.client.HTTPSConnection(host, timeout=15, context=ctx)

    c = conn()
    lat = []
    job.log(tr("Latence…"))
    for _ in range(8):
        job.check()
        t0 = time.perf_counter()
        c.request("GET", "/__down?bytes=0", headers=hdrs)
        c.getresponse().read()
        lat.append((time.perf_counter() - t0) * 1000)
    ping = statistics.median(lat[1:])
    jitter = statistics.mean(abs(a - b) for a, b in zip(lat[1:], lat[2:]))
    job.log(tr("Latence : {ping:.0f} ms (gigue {jitter:.0f} ms)", ping=ping, jitter=jitter))
    job.fraction(0.1)

    job.log(tr("Téléchargement…"))
    total, t0 = 0, time.perf_counter()
    while time.perf_counter() - t0 < 8:
        job.check()
        c.request("GET", "/__down?bytes=25000000", headers=hdrs)
        r = c.getresponse()
        while chunk := r.read(1 << 16):
            total += len(chunk)
            el = time.perf_counter() - t0
            job.fraction(0.1 + min(el / 8, 1) * 0.45)
            if el > 10:
                break
            job.check()
        if time.perf_counter() - t0 > 10:
            c.close()
            c = conn()
            break
    down = total * 8 / (time.perf_counter() - t0) / 1e6
    job.log(tr("Téléchargement : {down:.1f} Mb/s", down=down))

    job.log(tr("Envoi…"))
    payload = os.urandom(4 << 20)
    total, t0 = 0, time.perf_counter()
    c = conn()
    while time.perf_counter() - t0 < 8:
        job.check()
        c.request("POST", "/__up", body=payload, headers={**hdrs, "Content-Type": "application/octet-stream"})
        c.getresponse().read()
        total += len(payload)
        job.fraction(0.55 + min((time.perf_counter() - t0) / 8, 1) * 0.45)
    up = total * 8 / (time.perf_counter() - t0) / 1e6
    job.log(tr("Envoi : {up:.1f} Mb/s", up=up))
    return {"ping": ping, "jitter": jitter, "down": down, "up": up}


@register
class NetworkSpeed(Tool):
    id = "net-speed"
    online = N_("mesure le débit de la connexion Internet")
    name = "Test de vitesse Internet"
    category = CAT
    description = "Mesure la latence, le débit descendant et montant (serveurs speed.cloudflare.com)."
    keywords = "internet wifi débit ping speedtest connexion"

    def create_widget(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(header(self))
        panel = RunPanel(tr("Démarrer le test"))
        panel.open_btn.hide()
        lay.addWidget(panel, 1)
        big = QLabel()
        f = big.font()
        f.setPointSize(f.pointSize() + 6)
        big.setFont(f)
        lay.addWidget(big)

        def done(r):
            big.setText(tr("⬇ {down:.1f} Mb/s    ⬆ {up:.1f} Mb/s    ⏱ {ping:.0f} ms", down=r['down'], up=r['up'], ping=r['ping']))

        panel.run_btn.clicked.connect(lambda: panel.start(net_speed, None, done))
        return w


# --------------------------------------------------------------------------- batterie et infos système


def battery_info() -> list[str]:
    lines = []
    try:
        import psutil

        b = psutil.sensors_battery()
    except (ImportError, AttributeError):
        b = None
    if IS_MAC:
        import re

        if b:
            lines.append(_charge(b))
        try:
            out = subprocess.run(["/usr/sbin/ioreg", "-r", "-c", "AppleSmartBattery"], capture_output=True, text=True, errors="replace",
                                 timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        vals = dict(re.findall(r'"(\w+)" = (\d+)', out))
        design = int(vals.get("DesignCapacity") or 0)
        full = int(vals.get("AppleRawMaxCapacity") or vals.get("NominalChargeCapacity") or 0)
        if design and full:
            lines += [tr("Capacité d'origine : {design} mAh", design=design), tr("Capacité actuelle maximale : {full} mAh", full=full),
                      tr("Santé : {full:.0f} %", full=full * 100 / design)]
        if vals.get("CycleCount"):
            lines.append(tr("Cycles de charge : {CycleCount}", CycleCount=vals['CycleCount']))
        return lines or [tr("Aucune batterie détectée.")]
    if IS_WINDOWS:
        if b:
            lines.append(_charge(b))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "battery.xml"
            try:
                r = subprocess.run(["powercfg", "/batteryreport", "/xml", "/output", str(out)], capture_output=True,
                                   timeout=30, **_popen_kwargs())
            except (OSError, subprocess.TimeoutExpired):
                r = None
            if r is not None and r.returncode == 0 and out.exists():
                import xml.etree.ElementTree as ET

                root = ET.parse(out).getroot()  # noqa: S314 (XML écrit par powercfg)
                for bat in root.iter():
                    if bat.tag.endswith("}Battery"):
                        vals = {c.tag.split("}")[-1]: (c.text or "") for c in bat}
                        design = int(vals.get("DesignCapacity") or 0)
                        full = int(vals.get("FullChargeCapacity") or 0)
                        lines += [tr("Batterie : {name}", name=f"{vals.get('Manufacturer', '')} {vals.get('Id', '')}".strip()),
                                  tr("Capacité d'origine : {design:.1f} Wh", design=design / 1000),
                                  tr("Capacité actuelle maximale : {full:.1f} Wh", full=full / 1000)]
                        if design:
                            lines.append(tr("Santé : {full:.0f} %", full=full * 100 / design))
                        if vals.get("CycleCount"):
                            lines.append(tr("Cycles de charge : {CycleCount}", CycleCount=vals['CycleCount']))
        return lines or [tr("Aucune batterie détectée.")]
    base = Path("/sys/class/power_supply")
    for bat in sorted(base.glob("BAT*")) if base.exists() else []:
        def rd(name):
            try:
                return (bat / name).read_text(encoding="utf-8", errors="replace").strip()  # noqa: B023 (appelée dans la même itération)
            except OSError:
                return ""

        full = rd("energy_full") or rd("charge_full")
        design = rd("energy_full_design") or rd("charge_full_design")
        unit = "Wh" if rd("energy_full") else "Ah"
        lines.append(f"■ {bat.name} : {rd('manufacturer')} {rd('model_name')} ({rd('technology')})")
        lines.append(tr("  Charge : {capacity} % — {status}", capacity=rd('capacity'), status=rd('status')))
        if full and design:
            lines.append(tr("  Capacité d'origine : {int_design:.1f} {unit}", int_design=int(design) / 1e6, unit=unit))
            lines.append(tr("  Capacité actuelle maximale : {int_full:.1f} {unit}", int_full=int(full) / 1e6, unit=unit))
            lines.append(tr("  Santé : {int_full:.0f} %", int_full=int(full) * 100 / int(design)))
        if rd("cycle_count") and rd("cycle_count") != "0":
            lines.append(tr("  Cycles de charge : {rd}", rd=rd('cycle_count')))
        if rd("power_now") and int(rd("power_now")):
            lines.append(tr("  Consommation instantanée : {int:.1f} W", int=int(rd('power_now')) / 1e6))
        if b and b.secsleft not in (None, -1, -2) and b.secsleft > 0:
            lines.append(tr("  Autonomie estimée : {secsleft} h {secsleft2:02d}", secsleft=b.secsleft // 3600, secsleft2=b.secsleft % 3600 // 60))
    return lines or [tr("Aucune batterie détectée.")]


def _charge(b) -> str:
    return tr("Charge : {p:.0f} % — {src}", p=b.percent, src=tr("sur secteur") if b.power_plugged else tr("sur batterie"))


def system_info() -> list[str]:
    lines = [tr("Système : {system} {release} ({version})", system=platform.system(), release=platform.release(), version=platform.version()),
             tr("Machine : {node} — {arch}", node=platform.node(), arch=platform.machine())]
    if IS_MAC:
        lines[0] = tr("Système : macOS {mac_ver}", mac_ver=platform.mac_ver()[0])
        try:
            cpu = subprocess.run(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                 text=True, errors="replace", timeout=5).stdout.strip()
            lines.append(tr("Processeur : {cpu}", cpu=cpu or platform.machine()))
        except (OSError, subprocess.TimeoutExpired):
            pass
    elif sys.platform.startswith("linux"):
        try:
            osr = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text(encoding="utf-8", errors="replace").splitlines() if "=" in line)
            lines.append(tr("Distribution : {name}", name=osr.get('PRETTY_NAME', '').strip(chr(34))))
        except OSError:
            pass
        try:
            cpu = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines()
                       if line.startswith("model name"))
            lines.append(tr("Processeur : {cpu}", cpu=cpu))
        except (OSError, StopIteration):
            pass
    else:
        lines.append(tr("Processeur : {cpu}", cpu=platform.processor()))
    try:
        import psutil

        lines.append(tr("Cœurs : {cpu_count} physiques / {cpu_count2} logiques", cpu_count=psutil.cpu_count(logical=False), cpu_count2=psutil.cpu_count()))
        vm = psutil.virtual_memory()
        lines.append(tr("Mémoire : {human_size_used} utilisés sur {human_size_total} ({percent:.0f} %)", human_size_used=human_size(vm.used), human_size_total=human_size(vm.total), percent=vm.percent))
        boot = dt.datetime.fromtimestamp(psutil.boot_time())
        up = dt.datetime.now() - boot
        lines.append(tr("Démarré depuis : {days} j {seconds} h {seconds2} min", days=up.days, seconds=up.seconds // 3600, seconds2=up.seconds % 3600 // 60))
        lines.append(tr("Disques :"))
        for part in psutil.disk_partitions(all=False):
            if "snap" in part.mountpoint or part.fstype in ("squashfs", "tmpfs"):
                continue
            try:
                u = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            lines.append(tr("  {mountpoint} ({fstype}) : {human_size_free} libres sur {human_size_total}", mountpoint=part.mountpoint, fstype=part.fstype, human_size_free=human_size(u.free), human_size_total=human_size(u.total)))
    except ImportError:
        pass
    scr = QGuiApplication.screens()
    for s in scr:
        g = s.geometry()
        lines.append(tr("Écran {name} : {width}×{height} @ {refreshRate:.0f} Hz, échelle {devicePixelRatio:g}", name=s.name(), width=g.width(), height=g.height(), refreshRate=s.refreshRate(), devicePixelRatio=s.devicePixelRatio()))
    lines.append(f"{APP_NAME} {APP_VERSION} — Python {platform.python_version()}")
    return lines


@register
class SystemInfo(Tool):
    id = "system-info"
    name = "Informations système et batterie"
    category = CAT
    description = "Résumé de la machine (processeur, mémoire, disques, écrans) et santé de la batterie."
    keywords = "batterie santé cycles ram cpu disque config"

    def create_widget(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(header(self))
        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        txt.setFont(mono_font())
        lay.addWidget(txt, 1)
        row = QHBoxLayout()
        ref = QPushButton(tr("Actualiser"))
        cp = QPushButton(tr("Copier"))
        row.addWidget(ref)
        row.addWidget(cp)
        row.addStretch()
        lay.addLayout(row)

        def refresh():
            # programmes externes (powercfg, ioreg…) : hors du thread de l'interface
            ref.setEnabled(False)
            job = Job(lambda j: "\n".join(system_info() + ["", tr("— Batterie —")] + battery_info()), w)
            job.succeeded.connect(txt.setPlainText)
            job.failed.connect(txt.setPlainText)
            job.finished.connect(lambda: ref.setEnabled(True))
            job.finished.connect(job.deleteLater)
            job.start()

        ref.clicked.connect(refresh)
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(txt.toPlainText()))
        QTimer.singleShot(0, refresh)
        return w


# --------------------------------------------------------------------------- presse-papiers


class ClipboardHistory:
    """Historique du presse-papiers (texte), en mémoire uniquement."""

    MAX = 200

    def __init__(self):
        self.items: list[dict] = []
        self.enabled = False
        self.listeners: list = []
        self._ignore = False
        QGuiApplication.clipboard().dataChanged.connect(self._changed)

    def set_enabled(self, on: bool):
        self.enabled = on
        QSettings().setValue("clipboard/enabled", on)

    def _changed(self):
        if not self.enabled or self._ignore:
            return
        from ...core import clipboard_is_secret

        if clipboard_is_secret(QGuiApplication.clipboard().mimeData()):
            return  # mot de passe copié depuis un gestionnaire (KeePass, Bitwarden…) : jamais mémorisé
        text = QGuiApplication.clipboard().text()
        if not text.strip():
            return
        existing = next((i for i in self.items if i["text"] == text), None)
        if existing:
            self.items.remove(existing)
            existing["time"] = dt.datetime.now()
            self.items.insert(0, existing)
        else:
            self.items.insert(0, {"text": text, "pinned": False, "time": dt.datetime.now()})
        unpinned = [i for i in self.items if not i["pinned"]]
        while len(unpinned) > self.MAX:
            self.items.remove(unpinned.pop())
        for cb in self.listeners:
            cb()

    def copy(self, text: str):
        self._ignore = True
        QGuiApplication.clipboard().setText(text)
        QTimer.singleShot(100, lambda: setattr(self, "_ignore", False))


_CLIP: ClipboardHistory | None = None


def clipboard_history() -> ClipboardHistory:
    global _CLIP
    if _CLIP is None:
        _CLIP = ClipboardHistory()
        _CLIP.enabled = QSettings().value("clipboard/enabled", False, type=bool)
    return _CLIP


@register
class ClipboardTool(Tool):
    id = "clipboard"
    name = "Historique du presse-papiers"
    category = CAT
    description = ("Garde les derniers textes copiés pour les retrouver et les recoller. L'historique reste en "
                   "mémoire et disparaît à la fermeture.")
    keywords = "copier coller historique clipboard"

    def create_widget(self):
        return ClipboardPage(self)


class ClipboardPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        self.hist = clipboard_history()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        row = QHBoxLayout()
        self.toggle = QPushButton()
        self.toggle.clicked.connect(self.flip)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Rechercher…"))
        self.search.textChanged.connect(self.refresh)
        clear = QPushButton(tr("Tout effacer (sauf épinglés)"))
        clear.clicked.connect(self.clear)
        row.addWidget(self.toggle)
        row.addWidget(self.search, 1)
        row.addWidget(clear)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.itemActivated.connect(self.use)
        self.list.itemDoubleClicked.connect(self.use)
        lay.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        pin = QPushButton(tr("Épingler / désépingler"))
        pin.clicked.connect(self.pin)
        rm = QPushButton(tr("Supprimer"))
        rm.clicked.connect(self.remove)
        row2.addWidget(QLabel(tr("Double-cliquez sur un élément pour le recopier.")))
        row2.addStretch()
        row2.addWidget(pin)
        row2.addWidget(rm)
        lay.addLayout(row2)
        if QGuiApplication.platformName() == "wayland":
            n = QLabel(tr("ℹ Sous Wayland, les copies ne sont détectées que lorsque OpenToolbox a le focus."))
            n.setWordWrap(True)
            lay.addWidget(n)
        self.hist.listeners.append(self.refresh)
        self.refresh()

    def flip(self):
        self.hist.set_enabled(not self.hist.enabled)
        self.refresh()

    def refresh(self):
        self.toggle.setText(tr("⏸ Mettre en pause") if self.hist.enabled else tr("▶ Activer l'historique"))
        q = self.search.text().casefold()
        self.list.clear()
        for item in sorted(self.hist.items, key=lambda i: not i["pinned"]):
            if q and q not in item["text"].casefold():
                continue
            preview = item["text"].strip().replace("\n", " ⏎ ")
            if len(preview) > 200:
                preview = preview[:200] + "…"
            it = QListWidgetItem(("📌 " if item["pinned"] else "") + f"{item['time']:%H:%M}  {preview}")
            it.setData(Qt.ItemDataRole.UserRole, item)
            it.setToolTip(item["text"][:2000])
            self.list.addItem(it)

    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def use(self, it):
        self.hist.copy(it.data(Qt.ItemDataRole.UserRole)["text"])

    def pin(self):
        c = self.current()
        if c:
            c["pinned"] = not c["pinned"]
            self.refresh()

    def remove(self):
        c = self.current()
        if c:
            self.hist.items = [i for i in self.hist.items if i is not c]
            self.refresh()

    def clear(self):
        self.hist.items = [i for i in self.hist.items if i["pinned"]]
        self.refresh()


# --------------------------------------------------------------------------- synthèse vocale


@register
class TextToSpeech(Tool):
    id = "tts"
    name = "Lire un texte à voix haute"
    category = CAT
    description = "Fait lire un texte par les voix installées sur l'ordinateur."
    keywords = "synthèse vocale voix tts lecture"

    def create_widget(self):
        return TtsPage(self)


class TtsPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        try:
            from PySide6.QtTextToSpeech import QTextToSpeech
        except ImportError:
            lay.addWidget(QLabel(tr("Le module QtTextToSpeech n'est pas disponible.")))
            lay.addStretch()
            return
        self.QTTS = QTextToSpeech
        engines = [e for e in QTextToSpeech.availableEngines() if e != "mock"]
        form = QFormLayout()
        self.engine = QComboBox()
        self.engine.addItems(engines or [tr("(aucun moteur)")])
        self.voice = QComboBox()
        self.rate = QSlider(Qt.Orientation.Horizontal)
        self.rate.setRange(-10, 10)
        self.pitch = QSlider(Qt.Orientation.Horizontal)
        self.pitch.setRange(-10, 10)
        form.addRow(tr("Moteur"), self.engine)
        form.addRow(tr("Voix"), self.voice)
        form.addRow(tr("Vitesse"), self.rate)
        form.addRow(tr("Hauteur"), self.pitch)
        lay.addLayout(form)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(tr("Texte à lire…"))
        lay.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.play = QPushButton(tr("▶ Lire"))
        self.pause = QPushButton(tr("⏸ Pause"))
        stop = QPushButton(tr("⏹ Arrêter"))
        self.save = QPushButton(tr("Enregistrer en WAV…"))
        for b in (self.play, self.pause, stop, self.save):
            row.addWidget(b)
        row.addStretch()
        self.status = QLabel()
        row.addWidget(self.status)
        lay.addLayout(row)
        if not engines:
            hint = (tr("Linux : installez speech-dispatcher et espeak-ng (ou une voix Piper/RHVoice).")
                    if not IS_WINDOWS else tr("Ajoutez des voix dans Paramètres › Heure et langue › Voix."))
            lay.addWidget(QLabel(tr("Aucun moteur de synthèse vocale trouvé. {hint}", hint=hint)))
        self.tts = None
        self.engine.currentTextChanged.connect(self.load_engine)
        self.play.clicked.connect(self.say)
        self.pause.clicked.connect(self.toggle_pause)
        stop.clicked.connect(lambda: self.tts and self.tts.stop())
        self.save.clicked.connect(self.save_wav)
        self.rate.valueChanged.connect(lambda v: self.tts and self.tts.setRate(v / 10))
        self.pitch.valueChanged.connect(lambda v: self.tts and self.tts.setPitch(v / 10))
        self.voice.currentIndexChanged.connect(self.set_voice)
        if engines:
            self.load_engine(engines[0])

    def load_engine(self, name):
        if name.startswith("("):
            return
        self.tts = self.QTTS(name, self)
        if self.tts.state() == self.QTTS.State.Error:
            self.status.setText(tr("⚠ Le moteur « {name} » n'a pas pu démarrer : {errorString}", name=name, errorString=self.tts.errorString()))
            self.play.setEnabled(False)
            self.save.setEnabled(False)
            return
        self.play.setEnabled(True)
        self.tts.stateChanged.connect(lambda s: self.status.setText(
            {0: "", 1: "Lecture…", 2: "En pause", 3: "Erreur", 4: "Synthèse…"}.get(int(s.value) if hasattr(s, "value") else int(s), "")))
        self.voices = self.tts.availableVoices()
        self.voice.blockSignals(True)
        self.voice.clear()
        loc = self.tts.locale().name()
        current = 0
        for i, v in enumerate(self.voices):
            self.voice.addItem(f"{v.name()} — {v.locale().nativeLanguageName() or v.locale().name()}")
            if v.locale().name() == loc and current == 0:
                current = i
        self.voice.blockSignals(False)
        if self.voices:
            self.voice.setCurrentIndex(current)
            self.set_voice(current)
        caps = self.tts.engineCapabilities()
        self.save.setEnabled(bool(caps & self.QTTS.Capability.Synthesize))

    def set_voice(self, i):
        if self.tts and 0 <= i < len(getattr(self, "voices", [])):
            self.tts.setVoice(self.voices[i])

    def say(self):
        if self.tts and self.text.toPlainText().strip():
            self.tts.say(self.text.toPlainText())

    def toggle_pause(self):
        if not self.tts:
            return
        if self.tts.state() == self.QTTS.State.Paused:
            self.tts.resume()
        else:
            self.tts.pause()

    def save_wav(self):
        if not self.tts or not self.text.toPlainText().strip():
            return
        p, _ = QFileDialog.getSaveFileName(self, tr("Enregistrer"), "lecture.wav", tr("WAV (*.wav)"))
        if not p:
            return
        chunks = []
        fmt_holder = {}

        def receive(fmt, data):
            fmt_holder["fmt"] = fmt
            chunks.append(bytes(data))

        def finished(state):
            st = int(state.value) if hasattr(state, "value") else int(state)
            if st == 0 and chunks:
                fmt = fmt_holder["fmt"]
                with wave.open(p, "wb") as wv:
                    wv.setnchannels(fmt.channelCount())
                    wv.setsampwidth(fmt.bytesPerSample())
                    wv.setframerate(fmt.sampleRate())
                    wv.writeframes(b"".join(chunks))
                self.status.setText(tr("✔ Fichier enregistré."))
                try:
                    self.tts.stateChanged.disconnect(finished)
                except (RuntimeError, TypeError):
                    pass

        self.tts.stateChanged.connect(finished)
        self.tts.synthesize(self.text.toPlainText(), receive)


__all__ = ["QApplication", "QSpinBox", "Signal", "clipboard_history"]
