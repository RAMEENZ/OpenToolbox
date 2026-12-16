"""Calculs du quotidien : total des heures de pointage, recharge et coût d'une voiture électrique,
événement de calendrier (.ics).

Les calculs sont des fonctions pures, testées dans tests/calculs_test.py."""
from __future__ import annotations

import datetime as dt
import re
import uuid

from ...core import Opt, ToolError
from .. import register
from ..texte.essentiels import GeneratorTool, TransformTool
from .sciences import n
from ...i18n import tr

CAT = "Utilitaires"

# --------------------------------------------------------------------------- pointage

_T = r"(\d{1,2})(?:\s*[h:H](\d{2})?)?"  # 8, 8h, 8h30, 08:30 (pas d'espace avant les minutes : « 12h 13h30 »)
RANGE = re.compile(rf"(?<![\d/.-]){_T}\s*(?:-|–|—|à|>|→)\s*{_T}")


def _minutes(h: str, m: str | None) -> int:
    hh, mm = int(h), int(m or 0)
    if hh > 24 or mm > 59:
        raise ToolError(tr("heure invalide : {h}h{m:02d}", h=hh, m=mm))
    return hh * 60 + mm


def parse_timesheet(text: str) -> list[tuple[str, int]]:
    """Une ligne par jour : « Lundi 8h30-12h 13h30-17h45 » → [(« Lundi », 465)…] en minutes. Une plage qui finit
    avant de commencer passe minuit (22h-6h = 8 h). Les lignes sans plage horaire sont ignorées."""
    days: list[tuple[str, int]] = []
    for line in text.splitlines():
        ranges = list(RANGE.finditer(line))
        if not ranges:
            continue
        total = 0
        for r in ranges:
            start = _minutes(r[1], r[2])
            end = _minutes(r[3], r[4])
            total += (end - start) % (24 * 60)
        label = line[:ranges[0].start()].strip(" :\t-") or tr("Jour {i}", i=len(days) + 1)
        days.append((label, total))
    return days


def hm(minutes: int) -> str:
    sign = "−" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60} h {minutes % 60:02d}"


@register
class Timesheet(TransformTool):
    id = "timesheet"
    name = "Compter ses heures (pointage)"
    category = CAT
    description = ("Additionne les heures travaillées à partir des horaires de pointage (une ligne par jour, "
                   "plusieurs plages possibles) et les compare à la durée prévue : heures supplémentaires ou manquantes.")
    keywords = "heures pointage badge temps de travail heures supplémentaires total semaine 35 heures feuille de temps"
    placeholder = "Lundi 8h30-12h 13h30-17h45\nMardi 9:00 - 12:30, 14:00 - 18:00\n…"
    monospace = False
    options = [Opt("target", "Durée prévue sur la période", "float", 35, maximum=1000, step=0.5, suffix=" h")]

    def transform(self, text, o):
        days = parse_timesheet(text)
        if not days:
            return tr("Saisissez une ligne par jour avec des plages comme 8h30-12h ou 13:30 - 17:45.") if text.strip() else ""
        total = sum(m for _, m in days)
        width = max(len(d) for d, _ in days)
        lines = [f"{d.ljust(width)}  {hm(m):>9}  ({n(m / 60, 2)} h)" for d, m in days]
        diff = total - round(o["target"] * 60)
        lines += ["", tr("Total : {t}  ({d} h décimales)", t=hm(total), d=n(total / 60, 2)),
                  tr("Moyenne par jour : {t}", t=hm(round(total / len(days))))]
        if o["target"]:
            lines.append(tr("Heures supplémentaires : {t}", t=hm(diff)) if diff >= 0
                         else tr("Heures manquantes : {t}", t=hm(-diff)))
        return "\n".join(lines)


# --------------------------------------------------------------------------- voiture électrique


def charge(battery_kwh: float, soc_from: float, soc_to: float, power_kw: float, efficiency_pct: float,
           price_kwh: float) -> tuple[float, float, float]:
    """Énergie tirée du réseau (kWh), durée (h) et coût d'une recharge de soc_from à soc_to %. Durée moyenne : au-delà
    de 80 % la puissance baisse sur une borne rapide, la charge réelle est plus longue."""
    if soc_to <= soc_from:
        raise ToolError(tr("le niveau d'arrivée doit dépasser le niveau de départ."))
    if not power_kw or not efficiency_pct:
        raise ToolError(tr("indiquez la puissance de charge et le rendement."))
    grid = battery_kwh * (soc_to - soc_from) / 100 / (efficiency_pct / 100)
    return grid, grid / power_kw, grid * price_kwh


def cost_per_100(ev_kwh_100: float, price_kwh: float, ice_l_100: float, price_l: float) -> tuple[float, float]:
    return ev_kwh_100 * price_kwh, ice_l_100 * price_l


@register
class EvCost(GeneratorTool):
    id = "ev-cost"
    name = "Voiture électrique : recharge et coût"
    category = CAT
    description = ("Temps et coût d'une recharge selon la batterie et la borne, et comparaison du coût au kilomètre "
                   "avec une voiture essence ou diesel.")
    keywords = "voiture électrique recharge borne wallbox temps de charge kwh batterie coût essence diesel comparaison ve"
    options = [
        Opt("battery", "Capacité utile de la batterie", "float", 60, minimum=1, maximum=300, suffix=" kWh"),
        Opt("soc_from", "Niveau de départ", "int", 20, maximum=99, suffix=" %"),
        Opt("soc_to", "Niveau d'arrivée", "int", 80, minimum=1, maximum=100, suffix=" %"),
        Opt("power", "Puissance de charge", "float", 7.4, minimum=1, maximum=400, step=0.1, suffix=" kW",
            help="Prise domestique : 2,3 ; prise renforcée : 3,7 ; wallbox : 7,4 ou 11 ; borne rapide : 50 à 350."),
        Opt("efficiency", "Rendement de la charge", "int", 90, minimum=50, maximum=100, suffix=" %"),
        Opt("price_kwh", "Prix du kWh", "float", 0.25, maximum=5, step=0.01, suffix=" €"),
        Opt("ev_cons", "Consommation électrique", "float", 17, minimum=5, maximum=60, step=0.5, suffix=" kWh/100 km"),
        Opt("ice_cons", "Consommation essence ou diesel", "float", 6.5, minimum=1, maximum=30, step=0.1,
            suffix=" l/100 km"),
        Opt("price_l", "Prix du litre", "float", 1.80, maximum=5, step=0.01, suffix=" €"),
        Opt("km", "Kilomètres par an", "int", 15000, maximum=200_000, step=1000, suffix=" km"),
    ]

    def generate(self, o):
        grid, hours, cost = charge(o["battery"], o["soc_from"], o["soc_to"], o["power"], o["efficiency"],
                                   o["price_kwh"])
        ev100, ice100 = cost_per_100(o["ev_cons"], o["price_kwh"], o["ice_cons"], o["price_l"])
        added_km = o["battery"] * (o["soc_to"] - o["soc_from"]) / 100 / o["ev_cons"] * 100
        year = o["km"] / 100
        return "\n".join([
            tr("Recharge de {a} à {b} %", a=o["soc_from"], b=o["soc_to"]),
            tr("  Durée : {t}", t=hm(round(hours * 60))),
            tr("  Énergie prise au réseau : {e} kWh", e=n(grid, 1)),
            tr("  Coût : {c} €  (≈ {km} km d'autonomie ajoutés)", c=n(cost, 2), km=n(added_km, 0)),
            "",
            tr("Coût aux 100 km : {ev} € en électrique, {ice} € en thermique", ev=n(ev100, 2), ice=n(ice100, 2)),
            tr("Sur {km} km par an : {ev} € contre {ice} €, soit {d} € d'écart", km=n(o["km"], 0), ev=n(ev100 * year, 0),
               ice=n(ice100 * year, 0), d=n((ice100 - ev100) * year, 0)),
            "",
            tr("Énergie seulement (sans entretien, assurance ni achat). Sur borne rapide, la charge ralentit "
               "au-delà de 80 % : comptez plus long."),
        ])


# --------------------------------------------------------------------------- événement de calendrier (.ics)

_ICS_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d", "%d/%m/%Y")


def parse_when(s: str) -> dt.datetime:
    """« 2026-06-21 14:30 », « 21/06/2026 14h30 » ou une date seule (minuit)."""
    s = re.sub(r"(\d)h(\d{2})?$", lambda m: f"{m[1]}:{m[2] or '00'}", s.strip())
    for f in _ICS_FORMATS:
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            pass
    raise ToolError(tr("date attendue au format AAAA-MM-JJ HH:MM ou JJ/MM/AAAA HH:MM, par exemple 2026-06-21 14:30."))


def _ics_text(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")


def _ics_fold(line: str) -> list[str]:
    """Lignes de 75 octets au plus (RFC 5545), sans couper un caractère UTF-8 ; la suite commence par une espace."""
    out: list[str] = []
    cur = ""
    for ch in line:
        if len((cur + ch).encode()) > (74 if out else 75):
            out.append(cur)
            cur = ""
        cur += ch
    out.append(cur)
    return [out[0], *(" " + x for x in out[1:])]


def ics_event(title: str, start: dt.datetime, end: dt.datetime, all_day: bool, location: str, description: str,
              alarm_min: int, uid: str, stamp: dt.datetime) -> str:
    """Fichier iCalendar d'un événement. Heures « flottantes » (sans fuseau) : l'agenda les lit à l'heure locale.
    Journée entière : la fin est le lendemain du dernier jour (règle de l'iCalendar)."""
    if all_day:
        d0, d1 = start.date(), end.date() + dt.timedelta(days=1)
        ok = d1 > d0
        when = [f"DTSTART;VALUE=DATE:{d0:%Y%m%d}", f"DTEND;VALUE=DATE:{d1:%Y%m%d}"]
    else:
        ok = end > start
        when = [f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}"]
    if not ok:
        raise ToolError(tr("la fin doit être après le début."))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//OpenToolbox//FR", "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
             f"UID:{uid}", f"DTSTAMP:{stamp:%Y%m%dT%H%M%SZ}", *when, f"SUMMARY:{_ics_text(title)}"]
    if location:
        lines.append(f"LOCATION:{_ics_text(location)}")
    if description:
        lines.append(f"DESCRIPTION:{_ics_text(description)}")
    if alarm_min:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_text(title)}",
                  f"TRIGGER:-PT{alarm_min}M", "END:VALARM"]
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(x for line in lines for x in _ics_fold(line)) + "\r\n"


@register
class CalendarEvent(GeneratorTool):
    id = "ics-event"
    name = "Événement de calendrier (.ics)"
    icon = "🗓️"
    category = CAT
    description = ("Crée un fichier d'événement .ics à ouvrir ou à envoyer pour l'ajouter à Google Agenda, "
                   "Outlook ou Apple Calendrier.")
    keywords = "ics icalendar agenda calendrier rendez-vous rdv invitation réunion événement vevent outlook google"
    options = [
        Opt("title", "Titre", "str", "Rendez-vous"),
        Opt("start", "Début", "str", "", placeholder="AAAA-MM-JJ HH:MM (vide : demain 9 h)"),
        Opt("end", "Fin", "str", "", placeholder="AAAA-MM-JJ HH:MM (vide : une heure après)"),
        Opt("all_day", "Toute la journée", "bool", False),
        Opt("location", "Lieu", "str", ""),
        Opt("description", "Description", "str", ""),
        Opt("alarm", "Rappel", "choice", 0, [(0, "Aucun"), (15, "15 minutes avant"), (60, "1 heure avant"),
                                              (1440, "1 jour avant")]),
    ]

    def generate(self, o):
        tomorrow9 = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.time(9))
        start = parse_when(o["start"]) if o["start"].strip() else tomorrow9
        end = parse_when(o["end"]) if o["end"].strip() else start + dt.timedelta(hours=1)
        if o["all_day"] and not o["end"].strip():
            end = start
        text = ics_event(o["title"].strip() or tr("Événement"), start, end, o["all_day"], o["location"].strip(),
                         o["description"].strip(), o["alarm"], f"{uuid.uuid4()}@opentoolbox",
                         dt.datetime.now(dt.timezone.utc))
        return text.replace("\r\n", "\n")  # la zone de texte ne garde pas les CRLF ; les agendas lisent aussi LF
