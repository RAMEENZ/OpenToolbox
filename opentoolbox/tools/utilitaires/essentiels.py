"""Utilitaires : convertisseur d'unités, calculateur de dates, outils réseau."""
from __future__ import annotations

import datetime as dt
import socket
import subprocess
import time
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...core import IS_MAC, IS_WINDOWS, Job, RunPanel, Tool, ToolError, _popen_kwargs, header, mono_font, panel
from .. import register

CAT = "Utilitaires"

# --------------------------------------------------------------------------- unités
# facteur vers l'unité de base de chaque catégorie

UNITS: dict[str, list[tuple[str, str, float]]] = {
    "Longueur": [("mm", "millimètre", 1e-3), ("cm", "centimètre", 1e-2), ("m", "mètre", 1), ("km", "kilomètre", 1e3),
                 ("in", "pouce", 0.0254), ("ft", "pied", 0.3048), ("yd", "yard", 0.9144), ("mi", "mile", 1609.344),
                 ("nmi", "mille marin", 1852), ("µm", "micromètre", 1e-6)],
    "Masse": [("mg", "milligramme", 1e-6), ("g", "gramme", 1e-3), ("kg", "kilogramme", 1), ("t", "tonne", 1000),
              ("oz", "once", 0.028349523125), ("lb", "livre (lb)", 0.45359237), ("st", "stone", 6.35029318)],
    "Température": [("°C", "degré Celsius", 0), ("°F", "degré Fahrenheit", 0), ("K", "kelvin", 0)],
    "Surface": [("mm²", "millimètre carré", 1e-6), ("cm²", "centimètre carré", 1e-4), ("m²", "mètre carré", 1),
                ("a", "are", 100), ("ha", "hectare", 1e4), ("km²", "kilomètre carré", 1e6),
                ("ft²", "pied carré", 0.09290304), ("ac", "acre", 4046.8564224)],
    "Volume": [("ml", "millilitre", 1e-3), ("cl", "centilitre", 1e-2), ("l", "litre", 1), ("m³", "mètre cube", 1000),
               ("cuillère à café", "cuillère à café", 0.005), ("cuillère à soupe", "cuillère à soupe", 0.015),
               ("tasse", "tasse (US)", 0.2365882365), ("fl oz", "once liquide (US)", 0.0295735295625),
               ("gal", "gallon (US)", 3.785411784), ("gal UK", "gallon (UK)", 4.54609)],
    "Vitesse": [("m/s", "mètre par seconde", 1), ("km/h", "kilomètre par heure", 1 / 3.6),
                ("mph", "mile par heure", 0.44704), ("nœud", "nœud", 1852 / 3600)],
    "Temps": [("ms", "milliseconde", 1e-3), ("s", "seconde", 1), ("min", "minute", 60), ("h", "heure", 3600),
              ("j", "jour", 86400), ("sem", "semaine", 604800), ("an", "année (365,25 j)", 31557600)],
    "Données": [("o", "octet", 1), ("bit", "bit", 1 / 8), ("Ko", "kilooctet (1000)", 1e3), ("Mo", "mégaoctet (10⁶)", 1e6),
                ("Go", "gigaoctet (10⁹)", 1e9), ("To", "téraoctet (10¹²)", 1e12), ("Kio", "kibioctet (1024)", 1024),
                ("Mio", "mébioctet (1024²)", 1024 ** 2), ("Gio", "gibioctet (1024³)", 1024 ** 3),
                ("Tio", "tébioctet (1024⁴)", 1024 ** 4)],
    "Débit": [("kb/s", "kilobit par seconde", 1e3), ("Mb/s", "mégabit par seconde", 1e6),
              ("Gb/s", "gigabit par seconde", 1e9), ("Ko/s", "kilooctet par seconde", 8e3),
              ("Mo/s", "mégaoctet par seconde", 8e6)],
    "Énergie": [("J", "joule", 1), ("kJ", "kilojoule", 1e3), ("cal", "calorie", 4.184), ("kcal", "kilocalorie", 4184),
                ("Wh", "wattheure", 3600), ("kWh", "kilowattheure", 3.6e6)],
    "Pression": [("Pa", "pascal", 1), ("hPa", "hectopascal", 100), ("kPa", "kilopascal", 1000), ("bar", "bar", 1e5),
                 ("atm", "atmosphère", 101325), ("psi", "psi", 6894.757293168), ("mmHg", "millimètre de mercure", 133.322387415)],
    "Angle": [("°", "degré", 1), ("rad", "radian", 57.29577951308232), ("grad", "grade", 0.9), ("tr", "tour", 360)],
    "Consommation": [("l/100 km", "litres aux 100 km", 0), ("km/l", "kilomètres par litre", 0), ("mpg", "miles par gallon (US)", 0)],
}


def to_base(cat: str, unit: str, v: float) -> float:
    if cat == "Température":
        return {"°C": v, "°F": (v - 32) * 5 / 9, "K": v - 273.15}[unit]
    if cat == "Consommation":  # base : l/100 km (relation inverse)
        if unit == "l/100 km":
            return v
        if v == 0:
            raise ZeroDivisionError
        return 100 / v if unit == "km/l" else 235.214583 / v
    return v * next(f for u, _, f in UNITS[cat] if u == unit)


def from_base(cat: str, unit: str, b: float) -> float:
    if cat == "Température":
        return {"°C": b, "°F": b * 9 / 5 + 32, "K": b + 273.15}[unit]
    if cat == "Consommation":
        if unit == "l/100 km":
            return b
        if b == 0:
            raise ZeroDivisionError
        return 100 / b if unit == "km/l" else 235.214583 / b
    return b / next(f for u, _, f in UNITS[cat] if u == unit)


def fmt_num(x: float) -> str:
    if x == 0:
        return "0"
    if abs(x) >= 1e12 or abs(x) < 1e-6:
        return f"{x:.6g}".replace(".", ",")
    s = f"{x:,.10f}".rstrip("0").rstrip(".")
    s = s.replace(",", " ").replace(".", ",")
    if "," in s:
        ent, dec = s.split(",")
        s = ent + "," + dec[:8]
    return s


@register
class UnitConverter(Tool):
    id = "units"
    name = "Convertisseur d'unités"
    category = CAT
    description = "Longueurs, masses, températures, volumes, vitesses, données (Mo/Mio), énergie, pression, angles…"
    keywords = "unités conversion mètre pouce kilo livre celsius fahrenheit litre mo gio"

    def create_widget(self):
        return UnitPage(self)


class UnitPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel("Conversion")
        row = QHBoxLayout()
        self.cat = QComboBox()
        self.cat.addItems(list(UNITS))
        self.value = QLineEdit("1")
        self.value.setMinimumWidth(160)
        self.unit = QComboBox()
        row.addWidget(QLabel("Catégorie"))
        row.addWidget(self.cat)
        row.addSpacing(16)
        row.addWidget(QLabel("Valeur"))
        row.addWidget(self.value)
        row.addWidget(self.unit, 1)
        bl.addLayout(row)
        lay.addWidget(box)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Résultat", "Unité", ""])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setToolTip("Double-cliquez sur une ligne pour copier la valeur")
        self.table.cellDoubleClicked.connect(self.copy_row)
        lay.addWidget(self.table, 1)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        lay.addWidget(self.status)
        self.cat.currentTextChanged.connect(self.load_units)
        self.unit.currentIndexChanged.connect(self.update)
        self.value.textChanged.connect(self.update)
        self.load_units(self.cat.currentText())

    def load_units(self, cat):
        self.unit.blockSignals(True)
        self.unit.clear()
        for u, name, _ in UNITS[cat]:
            self.unit.addItem(f"{u} — {name}", u)
        self.unit.blockSignals(False)
        self.update()

    def update(self):
        cat = self.cat.currentText()
        unit = self.unit.currentData()
        raw = self.value.text().strip().replace(" ", "").replace(",", ".")
        self.table.setRowCount(0)
        try:
            v = float(raw)
        except ValueError:
            self.status.setText("Saisissez un nombre." if raw else "")
            return
        try:
            base = to_base(cat, unit, v)
        except ZeroDivisionError:
            self.status.setText("Valeur impossible (division par zéro).")
            return
        self.status.setText("Double-cliquez sur une ligne pour copier la valeur.")
        for u, name, _ in UNITS[cat]:
            try:
                res = fmt_num(from_base(cat, u, base))
            except ZeroDivisionError:
                res = "∞"
            r = self.table.rowCount()
            self.table.insertRow(r)
            it = QTableWidgetItem(res)
            it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            f = it.font()
            f.setBold(u == unit)
            it.setFont(f)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(u))
            self.table.setItem(r, 2, QTableWidgetItem(name))
        self.table.resizeColumnsToContents()

    def copy_row(self, r, _c):
        QGuiApplication.clipboard().setText(self.table.item(r, 0).text().replace(" ", ""))
        self.status.setText(f"Copié : {self.table.item(r, 0).text()} {self.table.item(r, 1).text()}")


# --------------------------------------------------------------------------- dates

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]


def easter(y: int) -> dt.date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    lv = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * lv) // 451
    month = (h + lv - 7 * m + 114) // 31
    day = (h + lv - 7 * m + 114) % 31 + 1
    return dt.date(y, month, day)


@lru_cache(maxsize=64)
def french_holidays(y: int) -> frozenset[dt.date]:
    e = easter(y)
    return frozenset({dt.date(y, 1, 1), e + dt.timedelta(days=1), dt.date(y, 5, 1), dt.date(y, 5, 8),
            e + dt.timedelta(days=39), e + dt.timedelta(days=50), dt.date(y, 7, 14), dt.date(y, 8, 15),
            dt.date(y, 11, 1), dt.date(y, 11, 11), dt.date(y, 12, 25)})


def long_date(d: dt.date) -> str:
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"


def business_days(a: dt.date, b: dt.date, holidays: bool) -> int:
    """Jours du lundi au vendredi dans ]a, b] (moins les fériés français tombant en semaine si holidays).

    Calcul direct (5 jours par semaine complète) : instantané même sur des siècles."""
    if b < a:
        return -business_days(b, a, holidays)
    weeks, extra = divmod((b - a).days, 7)
    n = weeks * 5 + sum((a.weekday() + k) % 7 < 5 for k in range(1, extra + 1))
    if holidays:
        n -= sum(1 for y in range(a.year, b.year + 1) for h in french_holidays(y) if a < h <= b and h.weekday() < 5)
    return n


@register
class DateCalculator(Tool):
    id = "dates"
    name = "Calculateur de dates"
    category = CAT
    description = ("Écart entre deux dates (jours, semaines, jours ouvrés hors fériés français), ajout ou retrait de "
                   "jours, âge exact.")
    keywords = "date durée jours ouvrés fériés âge échéance délai calendrier"

    def create_widget(self):
        return DatePage(self)


class DatePage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        # écart
        w1 = QWidget()
        f1 = QFormLayout(w1)
        self.a, self.b = self._date(), self._date(QDate.currentDate().addMonths(1))
        f1.addRow("Du", self.a)
        f1.addRow("Au", self.b)
        self.res1 = QLabel()
        self.res1.setWordWrap(True)
        self.res1.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f1.addRow("", self.res1)
        tabs.addTab(w1, "Écart entre deux dates")

        # ajout
        w2 = QWidget()
        f2 = QFormLayout(w2)
        self.c = self._date()
        self.n = QSpinBox()
        self.n.setRange(-100000, 100000)
        self.n.setValue(30)
        self.unit = QComboBox()
        for v, lab in (("d", "jours"), ("bd", "jours ouvrés"), ("w", "semaines"), ("m", "mois"), ("y", "années")):
            self.unit.addItem(lab, v)
        row = QHBoxLayout()
        row.addWidget(self.n)
        row.addWidget(self.unit, 1)
        f2.addRow("Date de départ", self.c)
        f2.addRow("Ajouter (négatif = retirer)", row)
        self.res2 = QLabel()
        self.res2.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f2.addRow("", self.res2)
        tabs.addTab(w2, "Ajouter / retirer des jours")

        # âge
        w3 = QWidget()
        f3 = QFormLayout(w3)
        self.birth = self._date(QDate(1990, 1, 1))
        f3.addRow("Date de naissance", self.birth)
        self.res3 = QLabel()
        self.res3.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f3.addRow("", self.res3)
        tabs.addTab(w3, "Âge")

        for w in (self.a, self.b, self.c, self.birth):
            w.dateChanged.connect(self.update)
        self.n.valueChanged.connect(self.update)
        self.unit.currentIndexChanged.connect(self.update)
        self.update()

    def _date(self, d: QDate | None = None) -> QDateEdit:
        e = QDateEdit(d or QDate.currentDate())
        e.setCalendarPopup(True)
        e.setDisplayFormat("dddd d MMMM yyyy")
        return e

    @staticmethod
    def py(q: QDateEdit) -> dt.date:
        d = q.date()
        return dt.date(d.year(), d.month(), d.day())

    def update(self):
        # au bord du calendrier (an 1 à 9999), un ajout de mois ou de jours sort des dates représentables
        for part in (self._update_gap, self._update_add, self._update_age):
            try:
                part()
            except (OverflowError, ValueError):
                pass

    def _update_gap(self):
        self.res1.setText("⚠ date hors du calendrier (an 1 à 9999).")
        a, b = self.py(self.a), self.py(self.b)
        days = (b - a).days
        sign = "" if days >= 0 else "−"
        ad = abs(days)
        y, m = 0, 0
        lo, hi = min(a, b), max(a, b)
        while True:
            nxt = _add_months(lo, (y * 12 + m) + 1)
            if nxt <= hi:
                m += 1
                if m == 12:
                    y, m = y + 1, 0
            else:
                break
        rest = (hi - _add_months(lo, y * 12 + m)).days
        parts = [f"{y} an(s)"] * bool(y) + [f"{m} mois"] * bool(m) + [f"{rest} jour(s)"]
        self.res1.setText(
            f"<b>{sign}{ad} jour(s)</b> — soit {sign}{', '.join(parts)}<br>"
            f"{ad // 7} semaine(s) et {ad % 7} jour(s) • {ad * 24} heures<br>"
            f"Jours ouvrés (lun.–ven.) : {business_days(a, b, False)} • hors jours fériés français : "
            f"{business_days(a, b, True)}")

    def _update_add(self):
        self.res2.setText("⚠ résultat hors du calendrier (an 1 à 9999).")
        c, n, u = self.py(self.c), self.n.value(), self.unit.currentData()
        if u == "d":
            r = c + dt.timedelta(days=n)
        elif u == "w":
            r = c + dt.timedelta(weeks=n)
        elif u == "m":
            r = _add_months(c, n)
        elif u == "y":
            r = _add_months(c, 12 * n)
        else:
            r, step, left = c, (1 if n >= 0 else -1), abs(n)
            while left:
                r += dt.timedelta(days=step)
                if r.weekday() < 5 and r not in french_holidays(r.year):
                    left -= 1
        self.res2.setText(f"<b>{long_date(r)}</b>" + (" (hors week-ends et jours fériés français)" if u == "bd" else ""))

    def _update_age(self):
        self.res3.setText("⚠ date hors du calendrier (an 1 à 9999).")
        bd, today = self.py(self.birth), dt.date.today()
        if bd > today:
            self.res3.setText("⚠ la date de naissance est dans le futur.")
            return
        years = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
        nb = _add_months(bd, 12 * (years + 1))
        self.res3.setText(f"<b>{years} ans</b> • né(e) un {JOURS[bd.weekday()]} • {(today - bd).days} jours de vie<br>"
                          f"Prochain anniversaire : {long_date(nb)}, dans {(nb - today).days} jour(s)")


def _add_months(d: dt.date, n: int) -> dt.date:
    import calendar

    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


# --------------------------------------------------------------------------- réseau


def local_ips() -> list[str]:
    lines = []
    try:
        import psutil

        for name, addrs in psutil.net_if_addrs().items():
            for a in addrs:
                if a.family == socket.AF_INET and not a.address.startswith("127."):
                    lines.append(f"{name} : {a.address}")
                elif a.family == socket.AF_INET6 and not a.address.startswith(("::1", "fe80")):
                    lines.append(f"{name} : {a.address.split('%')[0]}")
    except ImportError:
        pass
    return lines


def http_get(url: str, timeout: float = 8) -> tuple[int, dict, bytes, float]:
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "OpenToolbox"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL saisie par l'utilisateur)
            body = r.read(200_000)
            return r.status, dict(r.headers), body, time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), b"", time.perf_counter() - t0


@register
class NetworkTools(Tool):
    id = "network"
    name = "Outils réseau"
    category = "Système"
    description = "Adresses IP (locale et publique), résolution DNS, test d'un port, ping et vérification d'un site web."
    keywords = "ip publique dns ping port réseau site en ligne http adresse"

    def create_widget(self):
        return NetworkPage(self)


class NetworkPage(QWidget):
    def __init__(self, tool):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header(tool))
        box, bl = panel("Test")
        row = QHBoxLayout()
        self.target = QLineEdit()
        self.target.setPlaceholderText("exemple.com, 192.168.1.1 ou https://site.fr")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(443)
        self.port.setPrefix("port ")
        row.addWidget(self.target, 1)
        row.addWidget(self.port)
        bl.addLayout(row)
        btns = QHBoxLayout()
        for lab, fn in (("Mes adresses IP", self.my_ip), ("Résoudre (DNS)", self.dns), ("Tester le port", self.test_port),
                        ("Ping", self.ping), ("Vérifier le site", self.check_site)):
            b = QPushButton(lab)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        bl.addLayout(btns)
        lay.addWidget(box)
        self.panel = RunPanel("Mes adresses IP")
        self.panel.run_btn.hide()
        self.panel.open_btn.hide()
        self.panel.log_toggle.hide()
        self.panel.logbox.setFont(mono_font())
        lay.addWidget(self.panel, 1)
        self.target.returnPressed.connect(self.check_site)

    def host(self) -> str | None:
        t = self.target.text().strip()
        if not t:
            self.panel.set_status("Saisissez une adresse ou un nom de domaine.", "err")
            return None
        if "://" in t:
            import urllib.parse

            t = urllib.parse.urlsplit(t).hostname or t
        return t.split("/")[0]

    def go(self, fn):
        self.panel.logbox.clear()
        self.panel.start(fn)

    def my_ip(self):
        def work(job: Job):
            job.log("Adresses locales :")
            for line in local_ips() or ["(aucune)"]:
                job.log(f"  {line}")
            job.log("\nAdresse publique (demandée au service api.ipify.org) :")
            try:
                st, _, body, _ = http_get("https://api.ipify.org", 6)
                job.log(f"  {body.decode().strip()}" if st == 200 else f"  indisponible (HTTP {st})")
            except OSError as e:
                job.log(f"  indisponible ({e})")
        self.go(work)

    def dns(self):
        h = self.host()
        if not h:
            return

        def work(job: Job):
            t0 = time.perf_counter()
            try:
                infos = socket.getaddrinfo(h, None)
            except socket.gaierror as e:
                raise ToolError(f"{h} : nom introuvable ({e.strerror}).")
            addrs = sorted({i[4][0] for i in infos})
            job.log(f"{h} → résolu en {(time.perf_counter() - t0) * 1000:.0f} ms")
            for a in addrs:
                try:
                    rev = socket.gethostbyaddr(a)[0]
                except OSError:
                    rev = ""
                job.log(f"  {a}" + (f"   ({rev})" if rev else ""))
        self.go(work)

    def test_port(self):
        h, port = self.host(), self.port.value()
        if not h:
            return

        def work(job: Job):
            t0 = time.perf_counter()
            try:
                with socket.create_connection((h, port), timeout=5):
                    job.log(f"✔ {h}:{port} est OUVERT (connexion en {(time.perf_counter() - t0) * 1000:.0f} ms)")
            except socket.timeout:
                job.log(f"✖ {h}:{port} ne répond pas (délai dépassé : filtré par un pare-feu ?)")
            except ConnectionRefusedError:
                job.log(f"✖ {h}:{port} est FERMÉ (connexion refusée)")
            except OSError as e:
                job.log(f"✖ {h}:{port} : {e}")
        self.go(work)

    def ping(self):
        h = self.host()
        if not h:
            return

        def work(job: Job):
            if h.startswith("-"):  # un nom d'hôte ne peut pas être une option de ping
                raise ToolError("adresse invalide.")
            # délai d'attente : en secondes sous Linux, en millisecondes sous macOS
            args = (["ping", "-n", "4", h] if IS_WINDOWS else ["ping", "-c", "4", "-W", "3000", h] if IS_MAC
                    else ["ping", "-c", "4", "-W", "3", h])
            try:
                # ping.exe écrit dans la page de code OEM de la console (cp850 en français), pas en cp1252
                p = subprocess.run(args, capture_output=True, text=True, timeout=30, errors="replace",
                                   encoding="oem" if IS_WINDOWS else None, **_popen_kwargs())
            except FileNotFoundError:
                raise ToolError("la commande ping est introuvable.")
            except subprocess.TimeoutExpired:
                raise ToolError("pas de réponse.")
            job.log((p.stdout or p.stderr).strip())
        self.go(work)

    def check_site(self):
        t = self.target.text().strip()
        if not t:
            self.panel.set_status("Saisissez une adresse de site.", "err")
            return
        url = t if "://" in t else f"https://{t}"

        def work(job: Job):
            import ssl

            try:
                st, hdrs, body, secs = http_get(url)
            except ssl.SSLError as e:
                raise ToolError(f"certificat ou chiffrement invalide : {e}")
            except OSError as e:
                raise ToolError(f"{url} est injoignable : {getattr(e, 'reason', e)}")
            ok = 200 <= st < 400
            job.log(f"{'✔' if ok else '✖'} {url} → HTTP {st} en {secs * 1000:.0f} ms")
            for k in ("Server", "Content-Type", "Content-Length", "Last-Modified", "Strict-Transport-Security",
                      "Cache-Control"):
                v = next((v for kk, v in hdrs.items() if kk.lower() == k.lower()), None)
                if v:
                    job.log(f"  {k} : {v}")
            import re

            m = re.search(rb"<title[^>]*>(.*?)</title>", body, re.I | re.S)
            if m:
                job.log(f"  Titre : {m.group(1).decode('utf-8', 'replace').strip()[:150]}")
            if url.startswith("https://"):
                try:
                    import urllib.parse

                    parts = urllib.parse.urlsplit(url)
                    host = parts.hostname
                    ctx = ssl.create_default_context()
                    with socket.create_connection((host, parts.port or 443), timeout=6) as s, \
                            ctx.wrap_socket(s, server_hostname=host) as ss:
                        cert = ss.getpeercert()
                    exp = dt.datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
                    left = (exp - dt.datetime.utcnow()).days
                    issuer = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "?")
                    job.log(f"  Certificat : émis par {issuer}, expire le {exp:%d/%m/%Y} (dans {left} jours)")
                except (OSError, ssl.SSLError, KeyError, ValueError) as e:
                    job.log(f"  Certificat : non vérifié ({e})")
        self.go(work)


__all__ = ["Path", "QDoubleSpinBox", "QPlainTextEdit", "QTimer"]
