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
from ...i18n import N_, num, tr

CAT = "Utilitaires"

# --------------------------------------------------------------------------- unités
# facteur vers l'unité de base de chaque catégorie

UNITS: dict[str, list[tuple[str, str, float]]] = {
    N_("Longueur"): [("mm", N_("millimètre"), 1e-3), ("cm", N_("centimètre"), 1e-2), ("m", N_("mètre"), 1), ("km", N_("kilomètre"), 1e3),
                 ("in", N_("pouce"), 0.0254), ("ft", N_("pied"), 0.3048), ("yd", N_("yard"), 0.9144), ("mi", N_("mile"), 1609.344),
                 ("nmi", N_("mille marin"), 1852), ("µm", N_("micromètre"), 1e-6)],
    N_("Masse"): [("mg", N_("milligramme"), 1e-6), ("g", N_("gramme"), 1e-3), ("kg", N_("kilogramme"), 1), ("t", N_("tonne"), 1000),
              ("oz", N_("once"), 0.028349523125), ("lb", N_("livre (lb)"), 0.45359237), ("st", N_("stone"), 6.35029318)],
    N_("Température"): [("°C", N_("degré Celsius"), 0), ("°F", N_("degré Fahrenheit"), 0), ("K", N_("kelvin"), 0)],
    N_("Surface"): [("mm²", N_("millimètre carré"), 1e-6), ("cm²", N_("centimètre carré"), 1e-4), ("m²", N_("mètre carré"), 1),
                ("a", N_("are"), 100), ("ha", N_("hectare"), 1e4), ("km²", N_("kilomètre carré"), 1e6),
                ("ft²", N_("pied carré"), 0.09290304), ("ac", N_("acre"), 4046.8564224)],
    N_("Volume"): [("ml", N_("millilitre"), 1e-3), ("cl", N_("centilitre"), 1e-2), ("l", N_("litre"), 1), ("m³", N_("mètre cube"), 1000),
               (N_("cuillère à café"), N_("cuillère à café"), 0.005), (N_("cuillère à soupe"), N_("cuillère à soupe"), 0.015),
               (N_("tasse"), N_("tasse (US)"), 0.2365882365), ("fl oz", N_("once liquide (US)"), 0.0295735295625),
               ("gal", N_("gallon (US)"), 3.785411784), ("gal UK", N_("gallon (UK)"), 4.54609)],
    N_("Vitesse"): [("m/s", N_("mètre par seconde"), 1), ("km/h", N_("kilomètre par heure"), 1 / 3.6),
                ("mph", N_("mile par heure"), 0.44704), (N_("nœud"), N_("nœud"), 1852 / 3600)],
    N_("Temps"): [("ms", N_("milliseconde"), 1e-3), ("s", N_("seconde"), 1), ("min", N_("minute"), 60), ("h", N_("heure"), 3600),
              (N_("j"), N_("jour"), 86400), (N_("sem"), N_("semaine"), 604800), (N_("an"), N_("année (365,25 j)"), 31557600)],
    N_("Données"): [(N_("o"), N_("octet"), 1), ("bit", N_("bit"), 1 / 8), (N_("Ko"), N_("kilooctet (1000)"), 1e3), (N_("Mo"), N_("mégaoctet (10⁶)"), 1e6),
                (N_("Go"), N_("gigaoctet (10⁹)"), 1e9), (N_("To"), N_("téraoctet (10¹²)"), 1e12), (N_("Kio"), N_("kibioctet (1024)"), 1024),
                (N_("Mio"), N_("mébioctet (1024²)"), 1024 ** 2), (N_("Gio"), N_("gibioctet (1024³)"), 1024 ** 3),
                (N_("Tio"), N_("tébioctet (1024⁴)"), 1024 ** 4)],
    N_("Débit"): [("kb/s", N_("kilobit par seconde"), 1e3), ("Mb/s", N_("mégabit par seconde"), 1e6),
              ("Gb/s", N_("gigabit par seconde"), 1e9), (N_("Ko/s"), N_("kilooctet par seconde"), 8e3),
              (N_("Mo/s"), N_("mégaoctet par seconde"), 8e6)],
    N_("Énergie"): [("J", N_("joule"), 1), ("kJ", N_("kilojoule"), 1e3), ("cal", N_("calorie"), 4.184), ("kcal", N_("kilocalorie"), 4184),
                ("Wh", N_("wattheure"), 3600), ("kWh", N_("kilowattheure"), 3.6e6)],
    N_("Pression"): [("Pa", N_("pascal"), 1), ("hPa", N_("hectopascal"), 100), ("kPa", N_("kilopascal"), 1000), ("bar", N_("bar"), 1e5),
                 ("atm", N_("atmosphère"), 101325), ("psi", N_("psi"), 6894.757293168), ("mmHg", N_("millimètre de mercure"), 133.322387415)],
    N_("Angle"): [("°", N_("degré"), 1), ("rad", N_("radian"), 57.29577951308232), ("grad", N_("grade"), 0.9), (N_("tr"), N_("tour"), 360)],
    N_("Consommation"): [("l/100 km", N_("litres aux 100 km"), 0), ("km/l", N_("kilomètres par litre"), 0), ("mpg", N_("miles par gallon (US)"), 0)],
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
        return num(f"{x:.6g}")
    ent, _, dec = f"{x:,.10f}".rstrip("0").rstrip(".").partition(".")
    return num(ent + ("." + dec[:8] if dec else ""))


def n(x: float, dec: int = 2) -> str:
    """x arrondi à dec décimales, sans zéros inutiles, dans le format de la langue de l'interface."""
    return fmt_num(round(x, dec))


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
        box, bl = panel(tr("Conversion"))
        row = QHBoxLayout()
        self.cat = QComboBox()
        for c in UNITS:
            self.cat.addItem(tr(c), c)
        self.value = QLineEdit("1")
        self.value.setMinimumWidth(160)
        self.unit = QComboBox()
        row.addWidget(QLabel(tr("Catégorie")))
        row.addWidget(self.cat)
        row.addSpacing(16)
        row.addWidget(QLabel(tr("Valeur")))
        row.addWidget(self.value)
        row.addWidget(self.unit, 1)
        bl.addLayout(row)
        lay.addWidget(box)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Résultat"), tr("Unité"), ""])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setToolTip(tr("Double-cliquez sur une ligne pour copier la valeur"))
        self.table.cellDoubleClicked.connect(self.copy_row)
        lay.addWidget(self.table, 1)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        lay.addWidget(self.status)
        self.cat.currentIndexChanged.connect(lambda: self.load_units(self.cat.currentData()))
        self.unit.currentIndexChanged.connect(self.update)
        self.value.textChanged.connect(self.update)
        self.load_units(self.cat.currentData())

    def load_units(self, cat):
        self.unit.blockSignals(True)
        self.unit.clear()
        for u, name, _ in UNITS[cat]:
            self.unit.addItem(f"{tr(u)} — {tr(name)}", u)
        self.unit.blockSignals(False)
        self.update()

    def update(self):
        cat = self.cat.currentData()
        unit = self.unit.currentData()
        raw = self.value.text().strip().replace(" ", "").replace(",", ".")
        self.table.setRowCount(0)
        try:
            v = float(raw)
        except ValueError:
            self.status.setText(tr("Saisissez un nombre.") if raw else "")
            return
        try:
            base = to_base(cat, unit, v)
        except ZeroDivisionError:
            self.status.setText(tr("Valeur impossible (division par zéro)."))
            return
        self.status.setText(tr("Double-cliquez sur une ligne pour copier la valeur."))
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
            self.table.setItem(r, 1, QTableWidgetItem(tr(u)))
            self.table.setItem(r, 2, QTableWidgetItem(tr(name)))
        self.table.resizeColumnsToContents()

    def copy_row(self, r, _c):
        QGuiApplication.clipboard().setText(self.table.item(r, 0).text().replace(" ", ""))
        self.status.setText(tr("Copié : {text} {text2}", text=self.table.item(r, 0).text(), text2=self.table.item(r, 1).text()))


# --------------------------------------------------------------------------- dates

JOURS = [N_("lundi"), N_("mardi"), N_("mercredi"), N_("jeudi"), N_("vendredi"), N_("samedi"), N_("dimanche")]
MOIS = [N_("janvier"), N_("février"), N_("mars"), N_("avril"), N_("mai"), N_("juin"), N_("juillet"), N_("août"), N_("septembre"), N_("octobre"), N_("novembre"),
        N_("décembre")]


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
    return tr("{wd} {d} {month} {y}", wd=tr(JOURS[d.weekday()]), d=d.day, month=tr(MOIS[d.month - 1]), y=d.year)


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
        f1.addRow(tr("Du"), self.a)
        f1.addRow(tr("Au"), self.b)
        self.res1 = QLabel()
        self.res1.setWordWrap(True)
        self.res1.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f1.addRow("", self.res1)
        tabs.addTab(w1, tr("Écart entre deux dates"))

        # ajout
        w2 = QWidget()
        f2 = QFormLayout(w2)
        self.c = self._date()
        self.n = QSpinBox()
        self.n.setRange(-100000, 100000)
        self.n.setValue(30)
        self.unit = QComboBox()
        for v, lab in (("d", tr("jours")), ("bd", tr("jours ouvrés")), ("w", tr("semaines")), ("m", tr("mois")), ("y", tr("années"))):
            self.unit.addItem(lab, v)
        row = QHBoxLayout()
        row.addWidget(self.n)
        row.addWidget(self.unit, 1)
        f2.addRow(tr("Date de départ"), self.c)
        f2.addRow(tr("Ajouter (négatif = retirer)"), row)
        self.res2 = QLabel()
        self.res2.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f2.addRow("", self.res2)
        tabs.addTab(w2, tr("Ajouter / retirer des jours"))

        # âge
        w3 = QWidget()
        f3 = QFormLayout(w3)
        self.birth = self._date(QDate(1990, 1, 1))
        f3.addRow(tr("Date de naissance"), self.birth)
        self.res3 = QLabel()
        self.res3.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f3.addRow("", self.res3)
        tabs.addTab(w3, tr("Âge"))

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
        self.res1.setText(tr("⚠ date hors du calendrier (an 1 à 9999)."))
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
        parts = [tr("{y} an(s)", y=y)] * bool(y) + [tr("{m} mois", m=m)] * bool(m) + [tr("{rest} jour(s)", rest=rest)]
        self.res1.setText(
            tr("<b>{sign}{ad} jour(s)</b> — soit {sign}{join_parts}<br>{ad2} semaine(s) et {ad3} jour(s) • {ad4} heures<br>Jours ouvrés (lun.–ven.) : {business_days_a} • hors jours fériés français : {business_days_a2}", sign=sign, ad=ad, join_parts=', '.join(parts), ad2=ad // 7, ad3=ad % 7, ad4=ad * 24, business_days_a=business_days(a, b, False), business_days_a2=business_days(a, b, True)))

    def _update_add(self):
        self.res2.setText(tr("⚠ résultat hors du calendrier (an 1 à 9999)."))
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
        self.res2.setText(f"<b>{long_date(r)}</b>" + (tr(" (hors week-ends et jours fériés français)") if u == "bd" else ""))

    def _update_age(self):
        self.res3.setText(tr("⚠ date hors du calendrier (an 1 à 9999)."))
        bd, today = self.py(self.birth), dt.date.today()
        if bd > today:
            self.res3.setText(tr("⚠ la date de naissance est dans le futur."))
            return
        years = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
        nb = _add_months(bd, 12 * (years + 1))
        self.res3.setText(tr("<b>{years} ans</b> • né(e) un {JOURS} • {days} jours de vie<br>Prochain anniversaire : {long_date_nb}, dans {days2} jour(s)", years=years, JOURS=tr(JOURS[bd.weekday()]), days=(today - bd).days, long_date_nb=long_date(nb), days2=(nb - today).days))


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

    req = urllib.request.Request(url, headers={"User-Agent": "OpenToolbox"})  # noqa: S310 (http(s) vérifié par l'appelant)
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
    online = N_("interroge des serveurs (ping, DNS, ports, sites web)")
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
        box, bl = panel(tr("Test"))
        row = QHBoxLayout()
        self.target = QLineEdit()
        self.target.setPlaceholderText(tr("exemple.com, 192.168.1.1 ou https://site.fr"))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(443)
        self.port.setPrefix("port ")
        row.addWidget(self.target, 1)
        row.addWidget(self.port)
        bl.addLayout(row)
        btns = QHBoxLayout()
        for lab, fn in ((tr("Mes adresses IP"), self.my_ip), (tr("Résoudre (DNS)"), self.dns), (tr("Tester le port"), self.test_port),
                        (tr("Ping"), self.ping), (tr("Vérifier le site"), self.check_site)):
            b = QPushButton(lab)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch()
        bl.addLayout(btns)
        lay.addWidget(box)
        self.panel = RunPanel(tr("Mes adresses IP"))
        self.panel.run_btn.hide()
        self.panel.open_btn.hide()
        self.panel.log_toggle.hide()
        self.panel.logbox.setFont(mono_font())
        lay.addWidget(self.panel, 1)
        self.target.returnPressed.connect(self.check_site)

    def host(self) -> str | None:
        t = self.target.text().strip()
        if not t:
            self.panel.set_status(tr("Saisissez une adresse ou un nom de domaine."), "err")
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
            job.log(tr("Adresses locales :"))
            for line in local_ips() or [tr("(aucune)")]:
                job.log(f"  {line}")
            job.log(tr("\nAdresse publique (demandée au service api.ipify.org) :"))
            try:
                st, _, body, _ = http_get("https://api.ipify.org", 6)
                job.log(f"  {body.decode().strip()}" if st == 200 else tr("  indisponible (HTTP {st})", st=st))
            except OSError as e:
                job.log(tr("  indisponible ({e})", e=e))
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
                raise ToolError(tr("{h} : nom introuvable ({strerror}).", h=h, strerror=e.strerror))
            addrs = sorted({i[4][0] for i in infos})
            job.log(tr("{h} → résolu en {perf_counter:.0f} ms", h=h, perf_counter=(time.perf_counter() - t0) * 1000))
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
                    job.log(tr("✔ {h}:{port} est OUVERT (connexion en {perf_counter:.0f} ms)", h=h, port=port, perf_counter=(time.perf_counter() - t0) * 1000))
            except socket.timeout:
                job.log(tr("✖ {h}:{port} ne répond pas (délai dépassé : filtré par un pare-feu ?)", h=h, port=port))
            except ConnectionRefusedError:
                job.log(tr("✖ {h}:{port} est FERMÉ (connexion refusée)", h=h, port=port))
            except OSError as e:
                job.log(f"✖ {h}:{port} : {e}")
        self.go(work)

    def ping(self):
        h = self.host()
        if not h:
            return

        def work(job: Job):
            if h.startswith("-"):  # un nom d'hôte ne peut pas être une option de ping
                raise ToolError(tr("adresse invalide."))
            # délai d'attente : en secondes sous Linux, en millisecondes sous macOS
            args = (["ping", "-n", "4", h] if IS_WINDOWS else ["ping", "-c", "4", "-W", "3000", h] if IS_MAC
                    else ["ping", "-c", "4", "-W", "3", h])
            try:
                # ping.exe écrit dans la page de code OEM de la console (cp850 en français), pas en cp1252
                p = subprocess.run(args, capture_output=True, text=True, timeout=30, errors="replace",
                                   encoding="oem" if IS_WINDOWS else None, **_popen_kwargs())
            except FileNotFoundError:
                raise ToolError(tr("la commande ping est introuvable."))
            except subprocess.TimeoutExpired:
                raise ToolError(tr("pas de réponse."))
            job.log((p.stdout or p.stderr).strip())
        self.go(work)

    def check_site(self):
        t = self.target.text().strip()
        if not t:
            self.panel.set_status(tr("Saisissez une adresse de site."), "err")
            return
        url = t if "://" in t else f"https://{t}"
        if not url.lower().startswith(("http://", "https://")):  # urlopen lirait aussi file:// et ftp://
            self.panel.set_status(tr("Seules les adresses http:// et https:// sont acceptées."), "err")
            return

        def work(job: Job):
            import ssl

            try:
                st, hdrs, body, secs = http_get(url)
            except ssl.SSLError as e:
                raise ToolError(tr("certificat ou chiffrement invalide : {e}", e=e))
            except OSError as e:
                raise ToolError(tr("{url} est injoignable : {getattr_e}", url=url, getattr_e=getattr(e, 'reason', e)))
            ok = 200 <= st < 400
            job.log(tr("{v} {url} → HTTP {st} en {secs:.0f} ms", v='✔' if ok else '✖', url=url, st=st, secs=secs * 1000))
            for k in ("Server", "Content-Type", "Content-Length", "Last-Modified", "Strict-Transport-Security",
                      "Cache-Control"):
                v = next((v for kk, v in hdrs.items() if kk.lower() == k.lower()), None)
                if v:
                    job.log(f"  {k} : {v}")
            import re

            m = re.search(rb"<title[^>]*>(.*?)</title>", body, re.I | re.S)
            if m:
                job.log(tr("  Titre : {strip}", strip=m.group(1).decode('utf-8', 'replace').strip()[:150]))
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
                    left = (exp - dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)).days
                    issuer = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "?")
                    job.log(tr("  Certificat : émis par {issuer}, expire le {exp:%d/%m/%Y} (dans {left} jours)", issuer=issuer, exp=exp, left=left))
                except (OSError, ssl.SSLError, KeyError, ValueError) as e:
                    job.log(tr("  Certificat : non vérifié ({e})", e=e))
        self.go(work)


__all__ = ["Path", "QDoubleSpinBox", "QPlainTextEdit", "QTimer"]
